#!/usr/bin/env python3
"""Gold dubtitle GENERATION — transcribe an anime's English-dub audio into a
time-coded subtitle, biased toward correct franchise spellings and with per-segment
confidence captured for a downstream repair pass.

Runs in the subgen CUDA image (mccloud/subgen:2026.06.2) so it inherits the exact
faster-whisper 1.2.1 / ctranslate2 4.8.0 stack that already works on the 1060
(Pascal) + driver 550 — no new CUDA surface. Only extra dep is none (uses ffmpeg +
faster_whisper already present).

Per video:
  1. pick the English audio stream (by language tag) and extract 16k mono wav,
  2. faster-whisper (large-v3-turbo, or large-v3 on 6GB+ cards -- see WHISPER_MODEL below),
     task=transcribe (English dub -> English text),
     word_timestamps + vad_filter + initial_prompt glossary,
  3. conservative name-correction sweep against the franchise glossary,
  4. write <stem>.eng.dubtitles.srt + <stem>.dubtitles.conf.json (segment
     confidences: start,end,avg_logprob,no_speech_prob) for the repair stage.

Usage:
  python3 generate.py /media/.../Episode.mkv [more.mkv ...]   # explicit files
  python3 generate.py --root "/media/Anime Library/One Pace/Season 15"  # walk dir

Env:
  WHISPER_MODEL   default large-v3-turbo  (in the container this is set FOR you by the image --
                  Dockerfile.builder bakes a model and exports its name as this var, so the
                  default below only applies to a bare checkout. See the MODEL comment.)
  ASR_BACKEND     default unset (faster-whisper); audiocpp, audio.cpp or cohere selects
                  asr_audiocpp.AudioCppModel (experimental)
  AUDIOCPP_MODEL  path to the GGUF model for the audio.cpp backend
                  (default: MODEL_DIR/cohere-transcribe-2.gguf)
  AUDIOCPP_BATCH_SIZE  default 4 (min 1): episodes per audiocpp_cli batch call; 1 disables batching
  COMPUTE_TYPE    default int8  (Pascal-friendly, fits 6GB; try float16 for max quality, and use float16
                  on a card whose cuBLAS has no int8 path, e.g. Blackwell: int8 types and auto then log a hint and exit 78)
  MODEL_DIR       default /subgen/models  (reuse subgen's downloaded model)
  WHISPER_AUDIO_FILTER  default highpass=f=80,compand=... (V2 A8; "" disables it, the
                  pre-A8 ffmpeg command)
  FFMPEG_TIMEOUT  default 1800  (seconds; the wav decode in extract_wav. Raised from
                  600 -- a 556 MB episode failed at 600s on the measured NAS read
                  rate. Raise it further on a slower mount; a timeout here fails
                  the episode)
  FFPROBE_TIMEOUT default 60   (seconds; both ffprobe calls -- audio-stream pick and
                  duration. The stream pick reads the same remote file as the decode)
  MEDIA_UID/GID   default 1000/100
  GLOSSARY_DIR    default /config/glossaries  (V2 C1: where <show>.lastrun.json is written,
                  same dir mine_glossary.py/repair.py use for the show's glossary itself)
Built with help of Claude (Anthropic).
"""

import concurrent.futures
import hashlib
import json
import math
import os
import re
import struct
import subprocess
import sys
import tempfile
import time
import wave

from faster_whisper import WhisperModel

import asr_provider
import asr_result
import common
import glossary
import hallucination
import ordering
import punctuation
import qc
import reflow
import spend_ledger
from common import (
    DELIVERED_COPY_SUFFIX,
    STAMP_SUFFIX,
    TRANSCRIBE_VERSION,
    VIDEO_EXTS,
    WORDS_SCHEMA_VERSION,
    WORDS_SUFFIX,
    atomic_write,
    load_extras,
    out_for,
    read_stamp,
    read_words,
    stale_tiers,
    stamp_valid,
    superseded_stamp,
    ts_srt,
)
from common import (
    resolve_ssh_remote as _resolve_ssh_remote,
)

EXTRA_DIRS = load_extras()  # data/extras.txt is the source (see common.load_extras)
# V2 C1: where per-show run summaries (<show>.lastrun.json) live -- same GLOSSARY_DIR
# convention as mine_glossary.py/repair.py, not the per-run GLOSSARY_FILE.
GLOSS_DIR = os.environ.get("GLOSSARY_DIR", "/config/glossaries")

# V2 A9 resolved, and the answer is per-GPU rather than global -- so this is a fallback,
# not really "the" model. Dockerfile.builder's WHISPER_MODEL build-arg bakes one model and
# exports the same name as a container ENV, which wins over this default; the value here
# only decides what a bare checkout (or a container run with the ENV cleared) loads.
#
# large-v3-turbo is the fallback because it fits EVERY card this runs on at the default
# beam_size=7, and because it is what the production image has been built with since the
# 1050ti swap -- the default now names the artifact that actually ships. large-v3 does not
# fit the 3500g node's 4GB 1050ti: benched on a real episode it OOM'd at beam 7 and only
# fit forced down to greedy, where it came out WORSE (flagged=76, over_cps=111) than turbo
# at the full beam (flagged=35, over_cps=98, peak 1405 MiB). It still fits the 6GB 1060 at
# beam 7, which is what the build-arg is for. Turbo is safe to default to because its known
# quality regression is on *translation*, and REQUIRE_ENG=1 means this pipeline only ever
# transcribes English audio to English text -- it never translates.
#
# NOT a TRANSCRIBE_VERSION bump. common.py names the whisper model as decoder-affecting and
# says nothing detects it mechanically -- but the library's 576 v4 stamps were produced by
# THIS decoder (the image has been turbo-built since the swap), so they are transcribe-fresh
# already. Bumping would burn ~2 GPU-days to record a bookkeeping change, which is the exact
# trade common.py's 4/7 adoption note declines. A downstream install that built with the old
# large-v3 default and then rebuilds DOES change decoder without a bump; the drift test in
# tests/test_dockerfile_copy.py cannot see that, and it is recorded here as the known gap.
MODEL = os.environ.get("WHISPER_MODEL", "large-v3-turbo")
COMPUTE = os.environ.get("COMPUTE_TYPE", "int8")
# cuda is what the image ships for; cpu and auto exist so a card-less test box can run the same code (settings: ASR_DEVICE).
ASR_DEVICE = os.environ.get("ASR_DEVICE", "cuda")
MODEL_DIR = os.environ.get("MODEL_DIR", "/subgen/models")
AUDIOCPP_BACKENDS = ("audiocpp", "audio.cpp", "cohere")
LOCAL_FASTER_WHISPER_BACKENDS = ("faster-whisper", "whisper")
AUDIOCPP_DEFAULT_MODEL = "cohere-transcribe-2.gguf"
AUDIOCPP_BATCH_DEFAULT = 4
AUDIOCPP_BATCH_MAX = 64


def _batch_size() -> int:
    """AUDIOCPP_BATCH_SIZE: episodes per audiocpp_cli batch call, validated against the registry's 1..64."""
    raw = os.environ.get("AUDIOCPP_BATCH_SIZE", "").strip()
    if not raw:
        return AUDIOCPP_BATCH_DEFAULT
    try:
        value = int(raw)
    except ValueError:
        raise ValueError(f"AUDIOCPP_BATCH_SIZE must be a whole number between 1 and {AUDIOCPP_BATCH_MAX} (got {raw!r})") from None
    if not 1 <= value <= AUDIOCPP_BATCH_MAX:
        raise ValueError(f"AUDIOCPP_BATCH_SIZE must be between 1 and {AUDIOCPP_BATCH_MAX} (got {value})")
    return value


def _asr_backend() -> str:
    """The selected ASR backend: empty (faster-whisper) unless ASR_BACKEND selects audio.cpp."""
    return os.environ.get("ASR_BACKEND", "").strip().lower()


def _provider_name() -> str | None:
    """The selected hosted ASR provider name, or None for the built-in local backends.

    An unregistered or mistyped non-empty value raises ASRProviderError instead of
    silently falling back to local faster-whisper."""
    backend = _asr_backend()
    if not backend or backend in AUDIOCPP_BACKENDS or backend in LOCAL_FASTER_WHISPER_BACKENDS:
        return None
    if asr_provider.is_registered(backend):
        return asr_provider.normalize_provider_name(backend)
    raise asr_provider.ASRProviderError(
        f"unknown ASR_BACKEND {backend!r}: unregistered or mistyped backend; it is not a built-in local "
        "backend (faster-whisper, whisper, audiocpp, audio.cpp, cohere) and no hosted ASR provider is "
        "registered under that name; refusing to fall back to faster-whisper"
    )


def _backend_name() -> str:
    """Canonical backend name for logs and decoder identity."""
    if _asr_backend() in AUDIOCPP_BACKENDS:
        return "audiocpp"
    provider = _provider_name()
    return provider if provider else "faster-whisper"


def _model_identity_value() -> str:
    """The model label stored in decoder identity, words.json and lastrun.json."""
    provider = _provider_name()
    return f"provider:{provider}" if provider else MODEL


def _audiocpp_model_path() -> tuple[str, str]:
    """(model path, where it came from) for the audio.cpp backend: AUDIOCPP_MODEL, or the default beside the other models."""
    env_model = os.environ.get("AUDIOCPP_MODEL", "").strip()
    if env_model:
        return env_model, "env AUDIOCPP_MODEL"
    return os.path.join(MODEL_DIR, AUDIOCPP_DEFAULT_MODEL), "default"


ASR_BACKEND = _asr_backend()
if ASR_BACKEND in AUDIOCPP_BACKENDS:
    # The backend is part of the decoder identity (words.json cache key and lastrun model), so switching backends
    # cannot reuse the other backend's transcript.
    MODEL = f"audiocpp:{_audiocpp_model_path()[0]}"
# V2 A8: optional pre-transcription audio cleanup (default highpass + dynamic-range
# compand, tuned for noisy/quiet anime dub tracks). Empty string ("") disables it
# entirely (the old, pre-A8 ffmpeg command) -- set WHISPER_AUDIO_FILTER="" to opt out.
AUDIO_FILTER = os.environ.get(
    "WHISPER_AUDIO_FILTER", "highpass=f=80,compand=attacks=0.001:decays=0.2:points=-80/-80|-30/-15|0/-3|20/-3"
)
# ffmpeg/ffprobe wall-clock limits. Both were literals until a full decode timed out
# on a slow NFS mount with no way to raise the ceiling short of editing this file. The
# probe budget is the tighter of the two and reads the SAME remote file the decode does,
# so it is overridable for the same reason.
FFMPEG_TIMEOUT = int(os.environ.get("FFMPEG_TIMEOUT", "1800"))
FFPROBE_TIMEOUT = int(os.environ.get("FFPROBE_TIMEOUT", "60"))
AUDIO_START_THRESHOLD = 0.05  # ignore codec pre-skip and sub-frame timestamp noise
UID = int(os.environ.get("MEDIA_UID", "1000"))
GID = int(os.environ.get("MEDIA_GID", "100"))
SUFFIX = ".eng.dubtitles.srt"
WMODEL = None  # the WhisperModel, lazily loaded in main() once there's work to do

# --- Per-show glossary (optional) ---------------------------------------------------
# Name correction is OPT-IN per show (GLOSSARY_FILE), so One Piece's spellings can never
# leak onto another show. The tiered correction itself lives in glossary.py (C1). With no
# file, GLOSS is empty (correct() is a no-op) and the prompt is a neutral one from SHOW_NAME.
GLOSS = glossary.load("")
INITIAL_PROMPT = ""


def load_glossary():
    global GLOSS, INITIAL_PROMPT
    show = os.environ.get("SHOW_NAME", "")
    GLOSS = glossary.load(os.environ.get("GLOSSARY_FILE", ""))
    show = show or GLOSS.get("show", "")
    # ONE derivation, in glossary.prompt_for: the text tier compares a stored prompt
    # against it to decide whether a glossary edit needs the GPU. A second copy here
    # would drift, and the drift would read as "the prompt changed" on every episode.
    INITIAL_PROMPT = glossary.prompt_for(GLOSS, show)
    print(
        f"glossary: show={show!r} names={len(GLOSS['names'])} "
        f"fixes={len(GLOSS['token_fixes']) + len(GLOSS['phrase_fixes'])} "
        f"prompt={'custom' if GLOSS['initial_prompt'] else 'neutral'}",
        flush=True,
    )


def decoder_identity() -> dict:
    """What today's process would use to transcribe, including the backend.

    The default faster-whisper identity keeps its original four fields and adds
    ``backend``; audio.cpp also records its model path and family, so switching
    backends or audio.cpp models invalidates cached words instead of reusing another
    decoder's transcript. Old faster-whisper words.json files lack ``backend`` and are
    treated by common.read_words as unknown-field, not as a mismatch, so they stay valid."""
    ident = {
        "model": _model_identity_value(),
        "initial_prompt": INITIAL_PROMPT,
        "compute_type": COMPUTE,
        "beam_size": int(os.environ.get("WHISPER_BEAM_SIZE", "7")),
        "backend": _backend_name(),
    }
    if _asr_backend() in AUDIOCPP_BACKENDS:
        ident["audiocpp_model"] = _audiocpp_model_path()[0]
        ident["audiocpp_family"] = os.environ.get("AUDIOCPP_FAMILY", "cohere_asr2").strip() or "cohere_asr2"
    return ident


# Plex "local extras" subfolders + creditless/scene clips — never real episodes, often
# mismatched junk from the scraper, and a frequent source of malformed-clip crashes. The
# --root walk prunes these so a library run only ever transcribes actual episodes.
SKIP_FILE_RE = re.compile(r"\bNCED\b|\bNCOP\b|\bNCBD\b|-\s*scene\b|creditless", re.I)


def log(*a):
    print(*a, flush=True)


# V2 C1: per-show run summary. process() updates this in place on its "ok" (success)
# path only; main() reads it right after each call to accumulate per-show totals for
# glossaries/<show>.lastrun.json. A module-level accumulator (rather than widening
# process()'s return type) keeps every existing "process() returns a status string"
# call site/test unchanged -- see WMODEL above for the same lazy-module-global pattern.
_LAST_STATS: dict = {}
# Sibling accumulator for the three words_* qc.Recorder counters (words_missing,
# words_version_mismatch, words_reused). Populated on EVERY episode process()/
# process_text() touches, not only the "ok" ones _LAST_STATS covers, because a
# words.json write failure or a config mismatch matters to the operator even when
# the episode itself completes.
_LAST_WORDS_STATS: dict = {}
_WORDS_COUNTER_KEYS = ("words_missing", "words_version_mismatch", "words_reused")
# Per-episode snapshots of _LAST_STATS taken right after each batch commit. process_batch()
# commits several episodes before main() sees the statuses, so _LAST_STATS would otherwise
# only describe the last one when the show totals are summed.
_BATCH_STATS: dict = {}
# The same per-episode snapshot for the words_* counters, because process_batch() touches
# several episodes before main() can read _LAST_WORDS_STATS.
_BATCH_WORDS_STATS: dict = {}
# Non-empty once process() has handed a WAV to the model: main() reads it to count only episodes that were transcribed.
_ASR_STARTED: list = []


def _note_words_stats(rec):
    """Snapshot this episode's words_* counters so main() can add them into
    lastrun.json regardless of the episode's overall status."""
    _LAST_WORDS_STATS.clear()
    _LAST_WORDS_STATS.update({k: rec.counters.get(k, 0) for k in _WORDS_COUNTER_KEYS})


def _empty_words_totals():
    return {k: 0 for k in _WORDS_COUNTER_KEYS}


def _add_words_totals(totals, stats):
    for key in _WORDS_COUNTER_KEYS:
        totals[key] = totals.get(key, 0) + stats.get(key, 0)


def _routed_words_stats(video):
    """The words_* counters for why this video would be transcribed, not replayed.

    Call before preflight or transcription parks or overwrites words.json, and add the result only if transcription ran.
    A stale-version cache always counts; a missing or unreadable one counts only if a cache was expected (the file exists,
    or the stamp says the transcript is current), so a first transcription reports nothing."""
    stem = os.path.splitext(video)[0]
    rec = qc.Recorder()
    read_words(stem, rec=rec, expect=decoder_identity())
    stale = stale_tiers(read_stamp(stem + STAMP_SUFFIX), video)
    expected = os.path.exists(out_for(stem + WORDS_SUFFIX)) or "transcribe" not in stale
    return {
        "words_version_mismatch": rec.counters.get("words_version_mismatch", 0),
        "words_missing": rec.counters.get("words_missing", 0) if expected else 0,
    }


def _model_version() -> str:
    """The selected ASR backend's version, for the lastrun.json audit trail. faster-whisper's is read from the
    already-imported module (real or the tests' stub); audio.cpp's module is imported lazily only when selected."""
    if _provider_name():
        return "provider"
    if _asr_backend() in AUDIOCPP_BACKENDS:
        import asr_audiocpp

        return getattr(asr_audiocpp, "__version__", "audio.cpp")
    fw = sys.modules.get("faster_whisper")
    return getattr(fw, "__version__", "unknown") if fw is not None else "unknown"


FALLBACK_TO_LOCAL_ENV = "ASR_FALLBACK_TO_LOCAL"
_BOOL_TRUE = ("1", "true", "yes", "on")
_LOCAL_FALLBACK_CACHE: dict = {}


def _fallback_to_local_enabled() -> bool:
    """Whether ASR_FALLBACK_TO_LOCAL asks for a local faster-whisper fallback (default off)."""
    return os.environ.get(FALLBACK_TO_LOCAL_ENV, "").strip().lower() in _BOOL_TRUE


def _hosted_fallback_enabled() -> bool:
    """True only when a hosted provider is selected and the fallback setting is on.

    Local backends (faster-whisper, audio.cpp) never enter the fallback path."""
    if not _fallback_to_local_enabled():
        return False
    try:
        return _provider_name() is not None
    except asr_provider.ASRProviderError:
        return False


def _fallback_info(provider_name: str, error: BaseException) -> dict:
    """The fallback record written into words.json, the QC sidecar and logs."""
    return {
        "used": True,
        "provider": provider_name,
        "backend": "faster-whisper",
        "model": MODEL,
        "reason": str(error),
        "exc_type": type(error).__name__,
        "at": time.time(),
    }


def _load_local_fallback_model():
    """Load (and reuse) the local faster-whisper model for a hosted-service fallback.

    Uses the configured WHISPER_MODEL (default large-v3-turbo), ASR_DEVICE, COMPUTE_TYPE and MODEL_DIR,
    exactly like the local faster-whisper backend."""
    key = (MODEL, ASR_DEVICE, COMPUTE, MODEL_DIR, WhisperModel)
    model = _LOCAL_FALLBACK_CACHE.get(key)
    if model is None:
        model = WhisperModel(MODEL, device=ASR_DEVICE, compute_type=COMPUTE, download_root=MODEL_DIR)
        _LOCAL_FALLBACK_CACHE[key] = model
    return model


class _FallbackLocalModel:
    """Local faster-whisper model used when the hosted provider failed during setup.

    Carries the fallback record so process() can write it into the episode's output metadata."""

    def __init__(self, model, fallback_info):
        self.model = model
        self.fallback_info = fallback_info

    def transcribe(self, audio_path, **kwargs):
        kwargs.pop("duration_seconds", None)
        return self.model.transcribe(audio_path, **kwargs)


PROVIDER_CHECK_CACHE_FILE = ".asr_provider_check.json"


def _provider_check_cache_path() -> str:
    """The provider test-clip pass cache lives under CONFIG_DIR, not GLOSSARY_DIR.

    GLOSSARY_DIR's *.json files are listed as glossaries by the review server; a cache
    file there would appear as a fake show. CONFIG_DIR is the shared config volume."""
    config_dir = os.environ.get("CONFIG_DIR", "/config").strip() or "/config"
    return os.path.join(config_dir, PROVIDER_CHECK_CACHE_FILE)


def _provider_check_key(provider_name: str, clip_path: str) -> str | None:
    """Cache key: provider, test-clip content hash, and the decoder identity.

    The per-show initial prompt is deliberately excluded: the clip check runs with the
    provider's default request, so including a show's glossary prompt would miss the cache
    for every show in every sweep."""
    try:
        digest = hashlib.sha256()
        with open(clip_path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                digest.update(chunk)
    except OSError:
        return None
    identity = {k: v for k, v in decoder_identity().items() if k != "initial_prompt"}
    return json.dumps(
        {"provider": provider_name, "clip_sha256": digest.hexdigest(), "identity": identity},
        sort_keys=True,
    )


def _read_provider_check_cache() -> set:
    try:
        with open(_provider_check_cache_path(), encoding="utf-8") as f:
            doc = json.load(f)
    except (OSError, ValueError):
        return set()
    passed = doc.get("passed") if isinstance(doc, dict) else None
    if not isinstance(passed, list):
        return set()
    return {key for key in passed if isinstance(key, str)}


def _write_provider_check_cache(passed: set) -> None:
    path = _provider_check_cache_path()
    try:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        common.write_json_atomic(path, {"passed": sorted(passed)}, indent=2, trailing_newline=True)
    except OSError as e:
        log("provider check cache write failed:", e)


def _invalidate_provider_check_cache(provider_name: str | None = None, clip_path: str | None = None) -> None:
    """Drop the cached test-clip pass for the current provider/clip/identity."""
    if provider_name is None:
        try:
            provider_name = _provider_name()
        except asr_provider.ASRProviderError:
            provider_name = None
    if not provider_name:
        return
    if clip_path is None:
        clip_path = os.environ.get("ASR_PROVIDER_TEST_CLIP", "").strip()
    cache_key = _provider_check_key(provider_name, clip_path)
    if not cache_key:
        return
    passed = _read_provider_check_cache()
    if cache_key in passed:
        passed.discard(cache_key)
        _write_provider_check_cache(passed)


def _log_asr_sweep_estimate(provider, videos) -> None:
    """Log the sweep's estimated hosted spend and how many episodes fit under the monthly limit."""
    estimates = []
    for video in videos:
        try:
            duration = media_duration(str(video))
        except Exception:  # noqa: BLE001 - an unreadable file means unknown duration, never a crash before the sweep
            duration = None
        try:
            estimates.append(provider.estimate_cost(asr_provider.ASRRequest(audio_path=str(video), duration_seconds=duration)))
        except Exception:  # noqa: BLE001 - an estimation failure means unknown price, not a crash before the sweep
            estimates.append(None)
    report = spend_ledger.estimate_sweep(estimates)
    label = provider.label()
    episodes = report["episodes"]
    limit = report["limit_usd"]
    spent = report["spent_usd"]
    if not report["known_price"]:
        if report["limit_enabled"]:
            log(
                f"hosted ASR sweep estimate for {label!r}: {episodes} episode(s), estimated cost unknown; "
                f"spent ${spent:.2f} of ${limit:.2f} limit; provider {label!r} has no known price so the "
                f"monthly spending limit cannot enforce it; the limit cannot be enforced for this service — "
                f"set {spend_ledger.MONTHLY_LIMIT_ENV}=0 to turn the limit off; 0 of {episodes} episodes fit under the limit"
            )
        else:
            log(
                f"hosted ASR sweep estimate for {label!r}: {episodes} episode(s), estimated cost unknown; "
                f"monthly spending limit is off; all {episodes} episode(s) fit"
            )
        return
    total = report["estimated_cost_usd"]
    if not report["limit_enabled"]:
        log(
            f"hosted ASR sweep estimate for {label!r}: {episodes} episode(s), estimated cost ${total:.2f}; "
            f"monthly spending limit is off; all {episodes} episode(s) fit"
        )
        return
    log(
        f"hosted ASR sweep estimate for {label!r}: {episodes} episode(s), estimated cost ${total:.2f}; "
        f"spent ${spent:.2f} of ${limit:.2f} limit; {report['fits']} of {episodes} episodes fit under the limit"
    )


_ACTIVE_MODEL_LOADER = None


def _ensure_model_loaded():
    """Run main()'s lazy decoder loader once a file has passed preflight."""
    loader = _ACTIVE_MODEL_LOADER
    if loader is not None:
        loader()


def _load_model(provider=None):
    """Build the selected backend's model: faster-whisper by default, asr_audiocpp.AudioCppModel when selected,
    or a registered hosted provider's adapter after its test clip proves it returns word timestamps.

    With ASR_FALLBACK_TO_LOCAL on, a hosted provider that fails its setup check falls back to the local
    faster-whisper model, wrapped so the episodes record that the fallback was used."""
    provider_name = _provider_name()
    if provider_name:
        try:
            if provider is None:
                provider = asr_provider.create_provider(provider_name)
            clip_path = os.environ.get("ASR_PROVIDER_TEST_CLIP", "").strip()
            cache_key = _provider_check_key(provider_name, clip_path)
            passed = _read_provider_check_cache() if cache_key else set()
            if cache_key and cache_key in passed:
                return asr_provider.ProviderModel(provider)
            provider.check_word_timestamps(clip_path)
            if cache_key:
                passed.add(cache_key)
                _write_provider_check_cache(passed)
            return asr_provider.ProviderModel(provider)
        except asr_provider.ASRProviderError as e:
            if not _hosted_fallback_enabled():
                raise
            if isinstance(e, asr_provider.ASRWordTimestampsError):
                _invalidate_provider_check_cache()
            info = _fallback_info(provider_name, e)
            log(
                f"asr fallback: hosted provider {provider_name!r} failed during setup "
                f"({type(e).__name__}: {e}); using local faster-whisper model={MODEL}"
            )
            return _FallbackLocalModel(_load_local_fallback_model(), info)
    if _asr_backend() in AUDIOCPP_BACKENDS:
        import asr_audiocpp

        env_model = os.environ.get("AUDIOCPP_MODEL", "").strip()
        return asr_audiocpp.AudioCppModel(
            env_model or AUDIOCPP_DEFAULT_MODEL, device=ASR_DEVICE, compute_type=COMPUTE, download_root=MODEL_DIR
        )
    return WhisperModel(MODEL, device=ASR_DEVICE, compute_type=COMPUTE, download_root=MODEL_DIR)


def _glossary_version() -> str:
    """Short content hash of the active GLOSSARY_FILE (so lastrun.json records exactly
    which glossary revision produced a run) -- 'none' if no glossary file is configured."""
    path = os.environ.get("GLOSSARY_FILE", "")
    if not path or not os.path.exists(path):
        return "none"
    try:
        with open(path, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()[:12]
    except OSError:
        return "none"


def eng_audio_index(video):
    try:
        r = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "a",
                "-show_entries",
                "stream=index:stream_tags=language",
                "-of",
                "json",
                video,
            ],
            capture_output=True,
            text=True,
            timeout=FFPROBE_TIMEOUT,
            stdin=subprocess.DEVNULL,
        )
        streams = json.loads(r.stdout).get("streams", [])
    except Exception as e:
        log("ffprobe failed", video, e)
        return None
    eng = [s for s in streams if ((s.get("tags") or {}).get("language", "").lower() in ("eng", "en"))]
    if eng:
        return eng[0]["index"]
    # No English-tagged audio. On a library-wide run this means a sub-only release —
    # do NOT fall back to stream 0 (that would transcribe the Japanese audio AS English
    # and produce garbage). Skip it. Set REQUIRE_ENG=0 only for pre-filtered single-audio
    # English collections (e.g. the One Pace mover already guarantees English audio).
    if os.environ.get("REQUIRE_ENG", "1") == "1":
        return None
    return streams[0]["index"] if streams else None


def media_duration(path):
    """Duration of ``path`` in seconds via ffprobe, or None when it cannot be measured.
    None means "unbounded" to reflow.time_cards(): a probe failure must never fail an
    episode, and unbounded is exactly the pre-existing behavior. Called on the EXTRACTED
    WAV, not the container -- whisper's timestamps come out on the wav's timeline, and that
    is the timeline time_cards()'s end-of-audio guard has to compare against.

    When the audio stream is delayed, _apply_audio_start_offset moves the words AND this
    duration onto the video timeline together, so the two stay comparable."""
    try:
        r = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", path],
            capture_output=True,
            text=True,
            timeout=FFPROBE_TIMEOUT,
            stdin=subprocess.DEVNULL,
        )
        dur = float(json.loads(r.stdout)["format"]["duration"])
    except Exception as e:
        log("ffprobe duration failed", path, e)
        return None
    return dur if dur > 0 else None


def audio_start_time(video, idx):
    """Start time of the selected audio stream in the container timeline, or None.

    ``idx`` is the global stream index returned by ``eng_audio_index``. Filtering the
    probe result by that index is important when a file contains multiple audio tracks:
    the stream that is probed must be the stream that ``extract_wav`` maps.
    """
    try:
        r = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "a",
                "-show_entries",
                "stream=index,start_time",
                "-of",
                "json",
                video,
            ],
            capture_output=True,
            text=True,
            timeout=FFPROBE_TIMEOUT,
            stdin=subprocess.DEVNULL,
        )
        streams = json.loads(r.stdout).get("streams", [])
        stream = next((s for s in streams if s.get("index") == idx), None)
        if stream is None:
            return None
        return float(stream["start_time"])
    except Exception as e:
        log("ffprobe audio start failed", video, e)
        return None


def _apply_audio_start_offset(words, segments, audio_duration, offset):
    """Move Whisper's audio-relative timestamps onto the video timeline.

    Only a POSITIVE offset is applied. A negative container start means the audio begins
    before video zero, so correcting would shift cues below zero -- and ts_srt has no guard
    for that: ts_srt(-0.5) renders "-1:59:59,500", which corrupts the file silently rather
    than failing. Correcting buys nothing there either, since a cue before the video starts
    cannot be rendered however it is written. The measured population already contains
    negative starts (SAO S01E02-E24 at -7ms); those sit below the threshold and never reach
    this branch, but nothing guarantees the next release will."""
    if offset is None or abs(offset) <= AUDIO_START_THRESHOLD:
        return audio_duration
    if offset < 0:
        log(f"audio start offset: branch=refused-negative offset={offset:+.3f}s (would shift cues before video zero)")
        return audio_duration
    for item in words:
        item["start"] += offset
        item["end"] += offset
    for segment in segments:
        segment["start"] += offset
        segment["end"] += offset
    if audio_duration is not None:
        audio_duration += offset
    log(f"audio start offset: branch=corrected offset={offset:+.3f}s")
    return audio_duration


def _extract_wav_ssh(ssh_host: str, remote_video: str, idx: int, wav: str) -> bool:
    """Run `ffmpeg` on the remote SSH host, stream raw PCM to a headerless sibling
    temp file, then write `wav` with the WAV header and the true PCM length."""
    remote_cmd = [
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-i",
        remote_video,
        "-map",
        f"0:{idx}",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-c:a",
        "pcm_s16le",
    ]
    if AUDIO_FILTER:
        remote_cmd += ["-af", AUDIO_FILTER]
    remote_cmd += ["-f", "s16le", "pipe:1"]

    raw = wav + ".pcm"

    def _drop() -> None:
        for path in (wav, raw):
            try:
                os.remove(path)
            except OSError:
                pass

    rc, tail = common.run_ssh_to_file(
        common.ssh_command(ssh_host, remote_cmd),
        raw,
        timeout=FFMPEG_TIMEOUT,
    )
    if rc != 0:
        _drop()
        common.note_ssh_fallback(ssh_host, rc, tail, remote_video)
        return False
    try:
        size = os.path.getsize(raw)
    except OSError:
        _drop()
        common.note_ssh_fallback(ssh_host, "empty output", tail, remote_video)
        return False
    if size % 2:
        size -= 1
    if size <= 1000:
        _drop()
        common.note_ssh_fallback(ssh_host, "empty output", tail, remote_video)
        return False
    try:
        header = struct.pack(
            "<4sI4s4sIHHIIHH4sI",
            b"RIFF",
            36 + size,
            b"WAVE",
            b"fmt ",
            16,
            1,
            1,
            16000,
            32000,
            2,
            16,
            b"data",
            size,
        )
        with open(raw, "rb") as src, open(wav, "wb") as dst:
            dst.write(header)
            remaining = size
            while remaining > 0:
                chunk = src.read(min(1 << 20, remaining))
                if not chunk:
                    raise OSError("short read from raw PCM file")
                dst.write(chunk)
                remaining -= len(chunk)
        os.remove(raw)
    except OSError:
        _drop()
        common.note_ssh_fallback(ssh_host, "header write failed", tail, remote_video)
        return False
    return os.path.exists(wav) and os.path.getsize(wav) > 1000


def extract_wav(video, idx, wav):
    remote = _resolve_ssh_remote(video)
    if remote is not None:
        ssh_host, remote_video = remote
        common.log_ssh_use(video, ssh_host)
        if _extract_wav_ssh(ssh_host, remote_video, idx, wav):
            return True

    cmd = [
        "ffmpeg",
        "-nostdin",
        "-y",
        "-v",
        "error",
        "-i",
        video,
        "-map",
        f"0:{idx}",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-c:a",
        "pcm_s16le",
    ]
    if AUDIO_FILTER:  # V2 A8: empty WHISPER_AUDIO_FILTER = no filter (pre-A8 behavior)
        cmd += ["-af", AUDIO_FILTER]
    cmd.append(wav)
    r = subprocess.run(cmd, capture_output=True, timeout=FFMPEG_TIMEOUT, stdin=subprocess.DEVNULL)
    if r.returncode != 0:
        # A failing ffmpeg can leave a wav well past the size check below, cut off partway:
        # transcribing it would ship a subtitle for only part of the audio.
        try:
            os.remove(wav)
        except OSError:
            pass
        return False
    return os.path.exists(wav) and os.path.getsize(wav) > 1000


def _round_opt(value):
    return None if value is None else round(value, 3)


def _card_word_probs(card, words, rec=None):
    """Per-word linear probabilities for one card (V2 A6), joined by time overlap
    against the full per-episode word list built in process()'s transcribe loop.
    reflow.Card doesn't retain which whisper words it was built from, so this
    re-derives the association here rather than threading it through reflow.py.

    Joined on the SOURCE window (C6), never the display one. A forward steal moves
    display timing -- starts later, ends past the old cap -- so a displaced card's
    display window can be entirely disjoint from its own audio while covering its
    neighbour's. Joining on display timing therefore hands repair.has_low_prob_word()
    the wrong card's confidences: a false negative on the card holding the mis-heard
    word and a false positive on the runt that stole the time. Same repoint, and the
    same pre-C6 fallback, as repair.overlap_ref(). The audio a card describes never moves.

    Must be called with the card's PRE-collapse boundaries (i.e. inside the per-card
    loop below, before hallucination.collapse_runs()): a later run-collapse keeps
    run[0]'s text verbatim, so computing word_probs against that same card's own
    source window -- rather than re-querying after the merge widens the window to
    cover the whole repeated run -- keeps the list aligned with the text it
    actually describes."""
    # S-6: a 1-2 word card whose source span exceeds MAX_DUR carries a whisper
    # timestamp already proven wrong, and a window that wide inherits the NEIGHBOURS'
    # probabilities -- measured at 20 of 401 gated cards, one of which would have been
    # flagged for repair purely on borrowed evidence. Return nothing rather than
    # substituting the display window: on 99% of gated cards display == source exactly,
    # so a fallback reproduces the window just declared implausible.
    if hallucination.bad_source_window(card, rec=rec):
        return []
    a = card.get("source_start", card["start"])
    b = card.get("source_end", card["end"])
    return [None if w.get("prob") is None else round(w["prob"], 3) for w in words if w["end"] > a and w["start"] < b]


QC_SUFFIX = ".dubtitles.qc.json"
STALE_SUFFIX = ".stale"  # parked, not deleted -- see park_stale_sidecars
# WORDS_SUFFIX is parked with the rest: a words.json left behind by a superseded
# pipeline would otherwise be READ by the cached text-tier path, replaying an older
# run's transcript into a current-version episode.
SIDECAR_SUFFIXES = (
    ".eng.dubtitles.ass",
    ".eng.dubtitles.srt",
    ".dubtitles.conf.json",
    QC_SUFFIX,
    WORDS_SUFFIX,
    DELIVERED_COPY_SUFFIX,
)


def write_words(
    stem,
    words,
    segments,
    audio_duration,
    initial_prompt="",
    *,
    confidence_source=None,
    confidence_missing_fields=None,
    backend=None,
    fallback=None,
    video=None,
    video_identity=None,
):
    """Persist the word list so a TEXT-tier change can re-run without the GPU.

    ``video`` is the episode file these words were decoded from; its size and mtime are
    recorded as ``video_size``/``video_mtime`` so a later rebuild refuses to replay words
    from a replaced video. Production passes the exact video; direct callers may omit it
    and the current episode video is found by name (legacy docs with no identity stay
    usable, see common.read_words, so an upgrade causes no bulk re-transcription).

    ``fallback`` (optional) records that a hosted provider failed and the transcript came from the local
    faster-whisper model. A fallback transcript carries the LOCAL model and backend identity, not the
    hosted provider's, so the cache and QC judge it as the local model that actually produced it; the
    fallback object keeps the original hosted provider and reason as metadata.

    Written at exactly one point: AFTER punctuation.restore() has mutated word["text"]
    in place, and BEFORE reflow splits anything. That is what makes a replay free of the
    punctuation LLM call while still reproducing the same cards.

    ``segments`` is persisted alongside, and is NOT redundant: card_confidence() reads
    each card's no_speech_prob from the SEGMENT list (reflow.py), and that value exists
    nowhere on a word. A sidecar without it would replay every card at nsp 0.0, silently
    disabling the music drop rule and the maybe_silence flag on the cheap path.
    ``audio_duration`` likewise -- time_cards() clamps the tail against it and degrades
    a card whose steal cannot fit inside it; it is measured from the wav, which is long
    gone by replay.

    ``initial_prompt`` is stored as the STRING, not as a hash of the glossary file: the
    prompt is the only glossary-derived input the decoder ever sees, so comparing it is
    what distinguishes a glossary edit that needs the GPU from one that does not.

    The words are stored as generate holds them -- pre-reflow-transform. reflow's
    _normalize/_clamp_to_segments/_dejitter are pure and cost microseconds, and
    _card_word_probs() joins against this same untransformed list, so storing the
    post-transform words would make the replay diverge from the original run for no gain."""
    if confidence_source not in asr_result.CONFIDENCE_SOURCES:
        confidence_source, inferred_missing = asr_result.confidence_from_dicts(words, segments)
    else:
        inferred_missing = []
    if confidence_missing_fields is None:
        confidence_missing_fields = inferred_missing
    if fallback:
        identity = {
            "model": fallback.get("model") or MODEL,
            "backend": fallback.get("backend") or "faster-whisper",
        }
    else:
        identity = decoder_identity()
    doc = {
        "schema_version": WORDS_SCHEMA_VERSION,
        "transcribe_version": TRANSCRIBE_VERSION,
        "model": identity.get("model", MODEL),
        "initial_prompt": initial_prompt,
        "compute_type": COMPUTE,
        "beam_size": int(os.environ.get("WHISPER_BEAM_SIZE", "7")),
        "backend": identity.get("backend") or backend or _backend_name(),
    }
    for key in ("audiocpp_model", "audiocpp_family"):
        if key in identity:
            doc[key] = identity[key]
    captured = video_identity
    if captured is None:
        target = video if video is not None else common.find_video(stem)
        if target is not None:
            try:
                st = os.stat(target)
            except OSError:
                st = None
            if st is not None:
                captured = (st.st_size, st.st_mtime)
    if captured is not None:
        doc["video_size"] = captured[0]
        doc["video_mtime"] = captured[1]
    doc.update(
        {
            "confidence_source": confidence_source,
            "confidence_missing_fields": list(confidence_missing_fields),
            "audio_duration": audio_duration,
            "segments": segments,
            "words": words,
        }
    )
    if fallback:
        doc["fallback"] = fallback
    _atomic_write(out_for(stem + WORDS_SUFFIX), lambda f: json.dump(doc, f))


def _sidecar_paths(stem, suffixes=None):
    """Where each pipeline sidecar is parked, found and dropped: the writer's path (common.out_path: all of
    SIDECAR_SUFFIXES are written through out_for), then the raw path where it differs. park_stale_sidecars,
    and drop_parked_sidecars both use this one list, so parking and restoring cannot disagree under
    OUTPUT_ROOT."""
    written = [stem + s for s in suffixes or SIDECAR_SUFFIXES]
    at_writer = [common.out_path(p) for p in written]
    return at_writer + [p for p in written if p not in at_writer]


def park_stale_sidecars(stem, suffixes=None):
    """Move the sidecars LEFT BEHIND by a superseded pipeline version (see
    common.superseded_stamp) out of the way. They are last version's output, not
    pending work: left in place they'd make the skips in process() return
    "already-ass"/"already-srt" forever while mux re-embedded that same old subtitle and
    stamped it as current -- and a leftover qc.json would aggregate as this version's
    measurement.

    They are RENAMED to <name>.stale, not deleted. This ran before the already-srt guard
    and before transcription, so on a version bump under the DEFAULT SKIP_IF_SRT=1 the
    previous srt and conf were destroyed and only THEN could reflow fail -- leaving no
    srt, no conf and a permanent .fail marker that retires the episode until an operator
    clears it by hand. Deleting output before knowing a replacement exists is the
    destructive half of a swap done in the wrong order. Parked files are invisible to
    every consumer (mux, the assemble pass and the stall detector all match on exact
    suffixes), so nothing muxes last version's content
    while they sit there, and a failed replacement is one rename from being undone.
    drop_parked_sidecars() clears them once this run has written its own.

    Ownership is the pending-delivery marker, not file age: a sidecar with a marker
    matching this exact video is fresh work (returned untouched), and every other one in
    scope is a leftover to park. A re-transcribed sidecar carrying its marker therefore
    sits beside a still-stale stamp safely for the whole MERGE_INTERVAL, while an old
    leftover that merely happens to be newer than the stamp is still parked.

    ``suffixes`` narrows what is parked (default: all of SIDECAR_SUFFIXES). The text-tier replay passes the .ass alone: it
    rebuilds the srt and conf itself, but it does not run the signs stage, and an old .ass beside the new srt would be the
    artifact mux picks (it prefers .ass), so the new srt could never be delivered.

    Each sidecar is parked where its WRITER put it. All of SIDECAR_SUFFIXES are written through out_for(), so under
    OUTPUT_ROOT that is common.out_path(), not ``stem + suffix`` (issue #48 follow-up: mux reads qc.json at out_path, so a
    superseded qc left there would be read as this run's ``restore_runs_sent``). The raw path is parked too when it differs:
    a copy written before OUTPUT_ROOT was set is as stale, and on a mergerfs pool where both paths are the same file the
    second rename finds nothing. The stamp and the delivered file stay raw on both sides, as do the mux backup, the
    recovery marker and ``.dubtitles.fail``, none of which is parked here."""
    video = common.find_video(stem)
    if video is not None and common.pending_matches(stem, video):
        return []  # fresh work for this exact video: merge pass owns it
    # Also the file a sidecar delivery left under OUTPUT_SUFFIX (whatever that is by now): it is last version's output, or was
    # built for a video that has been replaced, and is as stale as the pipeline's own copy. Never narrowed by ``suffixes``.
    delivered = common.delivered_sidecar_paths(stem, read_stamp(stem + STAMP_SUFFIX))
    parked = []
    for p in _sidecar_paths(stem, suffixes) + delivered:
        try:
            os.replace(p, p + STALE_SUFFIX)
            parked.append(p)
            log("  parked stale-version sidecar", os.path.basename(p))
        except OSError:
            pass
    return parked


def restore_parked_sidecars(stem, parked):
    """Put back sidecars a failed replacement attempt parked out of the way.

    Parking is the destructive half of a swap done in the wrong order; a run that did
    not produce a complete replacement (extract/ASR/text failure, a replaced video)
    must leave last version's working subtitle in place, not only a .stale copy.
    ``parked`` is the list park_stale_sidecars moved for this attempt. Best effort:
    an I/O error restores nothing silently over a live file."""
    for p in parked or ():
        try:
            os.replace(p + STALE_SUFFIX, p)
            log("  restored previous sidecar", os.path.basename(p))
        except OSError:
            pass


def drop_parked_sidecars(stem):
    """Called once this run has written its own srt and conf: the parked copies were
    insurance against a failed replacement, and the replacement landed."""
    # the delivered file by its recorded NAME: what is parked is no longer the file at that name, so nothing else could match
    recorded = common.recorded_sidecar_path(stem, read_stamp(stem + STAMP_SUFFIX))
    for p in _sidecar_paths(stem) + ([recorded] if recorded else []):
        try:
            os.remove(p + STALE_SUFFIX)
        except OSError:
            pass


def _card_faults(text, dur):
    """Every profile breach of one finished card, or [] when it is clean. B2 + C4a:
    THE single predicate behind both the sidecar's `violations` counter and the console
    line's `violations=` -- those were two independent implementations, and the console
    one (hardcoded 7.001/2/42, no floor, no EPS on cps) is the check that was supposed
    to catch 730 short cards and structurally could not.

    Layout comes from reflow.layout_faults, the single definition of the display
    profile. The duration floor and ceiling are TIMING, not layout, so they are added
    here rather than pushed into a profile that repair.py also consumes: repair may not
    change a card's duration, so a duration fault is not something it can be judged on."""
    faults = reflow.layout_faults(text, dur)
    if reflow.is_short(dur):
        faults.append("under_min_dur")
    if dur > reflow.MAX_DUR + reflow.EPS:
        faults.append("over_max_dur")
    return faults


def _record_before(rec, cards, merges):
    """The "before" half of the sidecar's before/after pairs, measured on reflow's
    output plus its merge log -- i.e. on the state the timing passes were handed.

    ``cards_before`` is the GROUP count the timing layer saw: every merge record absorbs
    exactly one group, so len(cards) + len(merges) reconstructs it. ``cards_after``
    counts what shipped, so the pair spans every pass that can change the card count --
    and a retired episode's sidecar is no longer indistinguishable from a flawless one.

    ``ordinary_under_min_dur_before`` counts the runts the timing layer had to fix, in
    three disjoint parts: every ABSORBED group (short by definition -- _merge_fits gates
    on is_short and an orphan never merges backward); every merge TARGET that was itself
    short before it grew (`target_was_short`, captured at merge time because a merged
    span covers both groups and nothing downstream can recover it); and every surviving
    card whose SOURCE span -- the spoken duration, which no display pass moves -- is
    still short. Omitting the middle term undercounted by ~10% and always downward,
    which flatters exactly the before/after comparison this metric exists to support."""
    rec.count("cards_before", len(cards) + len(merges))
    # merge_runts() counts the original short non-orphan groups at entry and stamps the
    # total on every record; with no merges nothing moved, so the survivors' SOURCE spans
    # (which no display pass touches) are the same population.
    rec.count(
        "ordinary_under_min_dur_before",
        merges[0]["short_groups_before"]
        if merges
        else sum(1 for c in cards if not c.get("orphan") and reflow.is_short(c["source_end"] - c["source_start"])),
    )


def _record_qc(rec, cards):
    """Fold the finished cards into the QC recorder. Validates every FLOOR as well as
    every ceiling -- the omission that hid 730 short cards.

    Takes the CARDS, not (start, end, text) rows: the rows discard the orphan flag, and
    a quarantined orphan that stays short must land in its own counter rather than
    breaking the ordinary_under_min_dur_after == 0 acceptance assertion it is exempt
    from. Muxing a short orphan is an explicit decision; muxing a short ordinary card
    is the defect."""
    rec.record_duration_flags(cards)
    for c in cards:
        a, b, t = c["start"], c["end"], c["text"]
        dur = b - a
        rec.observe("cps", reflow.card_cps(t, dur))
        # required_extension = how much longer this card would have to be displayed to
        # read at MAX_CPS. Signed and observed for EVERY card, so the quantiles describe
        # the whole population (negative == reading slack): this is the quantity the
        # deferred cps-stealing decision consumes, and a bare over_cps count cannot
        # supply it. Zero would be indistinguishable from "no card needed extension".
        rec.observe("required_extension", len(t.replace("\n", " ")) / reflow.MAX_CPS - dur)
        faults = _card_faults(t, dur)
        if "under_min_dur" in faults:
            rec.count("orphan_under_min_dur_after" if c.get("orphan") else "ordinary_under_min_dur_after")
        if "over_cps" in faults:
            rec.count("over_cps")
        if "over_line_len" in faults:
            rec.count("over_line_len")
        # over_chars: two LEGAL 42-char lines can still exceed MAX_CHARS, so this fault
        # passes every per-line check and had no counter behind its event at all.
        if "over_chars" in faults:
            rec.count("over_chars")

        if faults:
            rec.count("violations")


def _layout_faults(text, dur):
    """Which profile constraints ``text`` violates at ``dur`` seconds; an empty list means valid.
    Line lengths are integer character counts, so only the cps comparison needs EPS."""
    return reflow.layout_faults(text, dur)


def _revalidate_after_correction(rec, cards):
    """C7: re-wrap each card's corrected text through reflow.wrap_balance -- the SAME
    function reflow() already used, so generation has exactly one wrapping algorithm --
    then validate the whole profile (line count, line length, and cps at the card's
    actual duration) on the RESULT. Mutates cards in place.

    Order matters: this runs after collapse_runs (which moves a collapsed card's end,
    hence its cps) and before srt/conf are written, so the text validated is the text
    written. Correcting per line preserved the pre-correction break; nothing re-checked
    the profile afterwards.

    The trigger is MEASURED invalidity, never a growth proxy. Wrapping feasibility
    depends on where word boundaries fall, not on total length: a length-neutral
    substitution can redistribute characters until no split satisfies both lines (an
    84-char card whose boundaries land at 20/40/60 has none), and +2 characters on a
    0.83s card adds ~2.4 cps, enough to cross 17 cps by itself.

    An invalid card KEEPS its correction -- the right name beats the layout profile --
    and records a layout_exception event. No splitter is built: splitting needs
    re-timing, which would put layout downstream of timing and give two layout
    algorithms that can disagree.

    Roughly 1% of cards are unwrappable with no correction involved (82-84 chars with no
    word boundary near the midpoint, so wrap_balance falls through to its over-long
    fallback). Those are reported as events with caused_by_correction=False, and are
    already counted by _record_qc's over_line_len/over_cps; the layout_exceptions COUNTER
    is C7's revisit trigger (post_glossary_layout_invalid) and counts only what the
    correction broke."""
    for c in cards:
        dur = c["end"] - c["start"]
        c["text"] = text = reflow.wrap_balance(c["text"].replace("\n", " "))
        reasons = _layout_faults(text, dur)
        if not reasons:
            continue
        before = c.get("pre_correction_text", text)
        pre = _layout_faults(reflow.wrap_balance(before.replace("\n", " ")), dur)
        caused = bool(set(reasons) - set(pre))
        if caused:
            rec.count("layout_exceptions")
        lines = text.split("\n")
        flat = text.replace("\n", " ")
        # priority: a correction-introduced fault exists in no counter and cannot be
        # reconstructed, so it must survive the event cap. Pre-existing faults are
        # already counted losslessly by _record_qc and described by the cps quantiles.
        rec.event(
            priority=caused,
            reason="layout_exception",
            start=round(c["start"], 3),
            end=round(c["end"], 3),
            text=flat,
            layout_exception_reason=reasons,
            pre_existing_reason=pre,
            caused_by_correction=caused,
            line_count=len(lines),
            line_lengths=[len(ln) for ln in lines],
            max_line_length=max(len(ln) for ln in lines),
            visible_chars=len(flat),
            cps=round(reflow.card_cps(text, dur), 2),
        )


# The implementation lives in common.atomic_write (stamp and repair writes use it too); this
# name stays so existing callers and tests keep working.
_atomic_write = atomic_write


def _write_qc(rec, stem):
    """Build and write the sidecar. Observability only: a write failure is logged, never
    fatal (see qc.write's docstring), so this is safe on the failure path too."""
    show = os.environ.get("SHOW_NAME", "") or GLOSS.get("show", "") or "unknown_show"
    doc = rec.build(
        show=show, episode=os.path.basename(stem), stem=stem, glossary_sha=_glossary_version(), pipeline_version=_model_version()
    )
    qcp = out_for(stem + QC_SUFFIX)
    if not qc.write(qcp, doc):
        log(f"  qc sidecar write failed for {qcp}")
        return
    # Match every other sidecar's ownership. This one exists to be read library-wide
    # later; root-owned it is unreadable over the share by whoever aggregates it.
    try:
        os.chown(qcp, UID, GID)
    except OSError:
        pass


MAX_CASCADE_EVENTS = 25  # per episode: the worst displacements, not one per moved card


def _record_cascades(rec, cards, cascades):
    """Fold time_cards()'s per-cascade records into the recorder. The records are
    positional over the PRE-filter card list -- reflow() emits exactly one card per group
    -- so a displaced/shortened index there addresses cards[i] here. Counters count CARDS
    (B1), so overlapping cascades (one can reach into the next one's span) are unioned
    rather than summed; cascade_depth is per CASCADE, one observation each.

    B1 promises three answers: "counters answer how many; quantiles answer how bad;
    events answer which ones". The third one needs an event per affected card, because
    neither a count of 431 nor a p99 displacement can name a card anyone can go and look
    at. ONE event per card carrying an effect LIST, never one per effect: the counters
    keep displaced and shortened_by_neighbour deliberately separate, and the same cascade
    routinely does both to the same card."""
    displaced, shortened = set(), set()
    hops, dur_before = {}, {}
    for r in cascades:
        if r["unfixable"]:  # the tail clamp or a degraded forward steal: nothing left to steal from
            rec.count("unfixable_runts")
            if r.get("degraded"):
                rec.count("cascade_infeasible")
                rec.event(
                    priority=True,
                    reason="cascade_infeasible",
                    card_index=r["index"],
                    degraded=True,
                    requested_shift=round(r["requested_shift"], 3),
                    applied_shift=0.0,
                    residual_shift=round(r["residual_shift"], 3),
                    blocked_index=r.get("blocked_index"),
                    audio_duration=r.get("audio_duration"),
                )
                log(
                    f"  warning: card {r['index']} cannot be retimed before {r.get('audio_duration')}s "
                    f"({r['requested_shift']:.3f}s steal will not fit) -- degraded card, episode kept"
                )
            continue
        rec.count("stolen")  # the runt at r["index"] took the time
        rec.observe("cascade_depth", r["hops"])
        displaced.update(r["displaced"])
        shortened.update(r["shortened"])
        for i in r["displaced"]:  # first cascade to touch a card saw its true
            dur_before.setdefault(i, r["dur_before"].get(i))  # "before"; cascades run in order
            hops[i] = max(hops.get(i, 0), r["hops"])
    rec.count("displaced", len(displaced))
    rec.count("shortened_by_neighbour", len(shortened))
    moved = {i for i in displaced | shortened if i < len(cards)}
    disp = {i: cards[i]["start"] - cards[i]["source_start"] for i in moved}
    for i in sorted(displaced & moved):
        rec.observe("displacement", disp[i])
    # WORST N ONLY. qc.MAX_EVENTS is 500 and Recorder.event() keeps the FIRST ones, so an
    # event per moved card (431 on a measured episode) would evict the rare classes that
    # exist in no counter at all. The quantiles above already carry the whole
    # distribution; the events only have to name the offenders. Not priority=True either:
    # that tier is reserved for correction-introduced layout exceptions.
    for i in sorted(moved, key=lambda i: (-disp[i], i))[:MAX_CASCADE_EVENTS]:
        c, d0 = cards[i], dur_before.get(i)
        rec.event(
            reason="cascade_shift",
            card_index=i,
            effects=(["displaced"] if i in displaced else []) + (["shortened"] if i in shortened else []),
            start=round(c["start"], 3),
            end=round(c["end"], 3),
            # the audio window is the durable identity: card_index is positional
            # over the pre-filter list, and hallucination dropping renumbers it.
            source_start=round(c["source_start"], 3),
            source_end=round(c["source_end"], 3),
            displacement=round(disp[i], 3),
            hops=hops.get(i, 0),
            dur_before=None if d0 is None else round(d0, 3),
            dur_after=round(c["end"] - c["start"], 3),
        )


def text_stages(
    stem,
    words,
    segments,
    audio_duration,
    rec,
    fail,
    *,
    confidence_source=None,
    confidence_missing_fields=None,
    backend=None,
    fallback=None,
):
    """Everything downstream of the word list: reflow, glossary correction, the
    hallucination gate, layout re-validation, and the srt/conf write.

    Extracted so a CACHED re-run and a fresh transcription execute the SAME code. Two
    copies would drift, and the drift would be a replay that quietly produces different
    cards than the run it claims to reproduce -- undetectable without comparing two full
    runs of the same episode. Everything above this line is the transcribe tier; this is
    the text tier, and it costs CPU minutes."""
    inferred_source, inferred_missing = asr_result.confidence_from_dicts(words, segments)
    if confidence_source not in asr_result.CONFIDENCE_SOURCES:
        confidence_source = inferred_source
    if confidence_missing_fields is None:
        confidence_missing_fields = inferred_missing
    backend = backend or _backend_name()
    if fallback:
        rec.count("asr_fallback", 1)
        rec.event(
            priority=True,
            reason="asr_fallback",
            provider=fallback.get("provider"),
            backend=fallback.get("backend"),
            model=fallback.get("model"),
            detail=fallback.get("reason"),
        )
    if confidence_source != "whisper":
        missing = ",".join(confidence_missing_fields) or "none"
        log(f"  confidence: backend={backend} source={confidence_source} missing={missing}")
    # A1: reflow whisper's words into clean, well-timed cards. C1: name-correct each card.
    # B1: drop near-certain hallucinations, flag the suspect, collapse runaway repeat runs.
    merge_log, cascade_log = [], []
    cards = reflow.reflow(words, segments, merge_log=merge_log, audio_duration=audio_duration, cascade_log=cascade_log)
    kept, fixes, dropped = [], 0, 0
    # a word looped across many short cards is invisible to the per-card rules; glossary names and phrases are exempt
    loops, trims = hallucination.repeat_loops(cards, known=[*GLOSS["names"], *GLOSS.get("phrases", [])])
    for idx, c in enumerate(cards):
        if idx in trims:
            c = {**c, "text": trims[idx]}  # a real sentence that ends in the loop word keeps its real words
        if idx in loops or hallucination.drop_reason(c, rec=rec):  # repeat-loop / blocklist / repetition -> drop
            dropped += 1
            continue
        lines, n = [], 0
        for ln in c["text"].split("\n"):  # correct per line so the wrap is preserved
            fixed, k = glossary.correct(ln, GLOSS)
            lines.append(glossary.strip_override_syntax(fixed))
            n += k
        fixes += n
        kc = dict(c)
        kc["text"] = "\n".join(lines)
        kc["pre_correction_text"] = c["text"]  # C7 tells a broken layout from an inherited one
        kc["flag"] = hallucination.flag_reason(c, rec=rec)  # weaker single signal -> kept but marked
        kc["word_probs"] = _card_word_probs(c, words, rec=rec)  # V2 A6: per-word confidence for repair
        kept.append(kc)
    collapsed = hallucination.collapse_runs(kept)
    # C7: layout was decided before the glossary rewrote the text -- re-wrap and
    # re-validate the corrected cards before anything is written. (`rec` was opened before
    # the restoration pass so its counters land in this same sidecar.)
    _revalidate_after_correction(rec, collapsed)
    rows = [(c["start"], c["end"], c["text"]) for c in collapsed]
    if not rows:
        log("  no cues produced -- failing the text stage")
        return "failed"
    conf = []
    for c in collapsed:
        row = {
            "start": round(c["start"], 3),
            "end": round(c["end"], 3),
            # C6: the audio evidence window, kept separate from the display timing a
            # forward steal may have moved. repair.py selects its fansub reference on
            # THIS pair; sidecars written before C6 simply lack it and fall back.
            "source_start": round(c["source_start"], 3),
            "source_end": round(c["source_end"], 3),
            "avg_logprob": _round_opt(c["avg_logprob"]),
            "no_speech_prob": _round_opt(c["no_speech_prob"]),
            "text": c["text"].replace("\n", " "),
        }
        if c.get("flag"):
            row["flag"] = c["flag"]
        if c.get("word_probs"):
            row["word_probs"] = c["word_probs"]  # optional/backward-compat (V2 A6/A7)
        conf.append(row)
    srt = out_for(stem + SUFFIX)
    confp = out_for(stem + ".dubtitles.conf.json")

    def _render_srt(f):
        for i, (a, b, t) in enumerate(rows, 1):
            f.write(f"{i}\n{ts_srt(a)} --> {ts_srt(b)}\n{glossary.strip_override_syntax(t)}\n\n")

    _atomic_write(srt, _render_srt)  # both atomic: the in-flight marker is
    _atomic_write(confp, lambda f: json.dump(conf, f))  # already gone by here (see helper)
    common.write_text_build(stem)  # which TEXT_VERSION built these cards; read by write_stamp
    for p in (srt, confp):  # the qc sidecar is chowned in _write_qc, after it
        try:
            os.chown(p, UID, GID)  # exists
        except OSError as e:
            log(f"chown failed for {p}: {e}")
    # QC sidecar: observability only -- a write failure is logged, never fatal, since the
    # episode already generated correctly (see qc.write's docstring).
    _record_qc(rec, collapsed)
    rec.count("cards_after", len(rows))
    _record_before(rec, cards, merge_log)
    # Deferred from Task 5: orphan candidates are quarantined, not fixed -- count them
    # separately from merges, and never bump orphan_candidates_fixed (nothing here fixes
    # one). merged_backward comes from merge_runts()'s own records, not re-derived.
    rec.count("orphan_candidates", sum(1 for c in cards if c.get("orphan")))
    rec.count("merged_backward", len(merge_log))
    _record_cascades(rec, cards, cascade_log)
    low = sum(
        1
        for c in conf
        if (c["avg_logprob"] is not None and c["avg_logprob"] < -0.8)
        or (c["no_speech_prob"] is not None and c["no_speech_prob"] > 0.6)
    )
    unknown_conf = sum(1 for c in conf if c["avg_logprob"] is None or c["no_speech_prob"] is None)
    flagged = sum(1 for c in conf if c.get("flag"))
    rec.count("low_conf", low)
    rec.count("unknown_conf", unknown_conf)
    rec.count("flagged", flagged)  # both were logged and
    _write_qc(rec, stem)  # then thrown away
    # Only now is the replacement COMPLETE -- srt, conf AND sidecar. Dropping the parked
    # copies before the sidecar exists would leave a window where neither generation's
    # qc.json is on disk.
    drop_parked_sidecars(stem)
    max_dur = max((b - a for a, b, _ in rows), default=0.0)
    faults = [_card_faults(t, b - a) for a, b, t in rows]  # B2: the SAME predicate the
    over_cps = sum(1 for f in faults if "over_cps" in f)  # sidecar counts, so the number
    bad = sum(1 for f in faults if f)  # an operator reads cannot differ
    collapsed_n = len(kept) - len(collapsed)
    known_lp = [c["avg_logprob"] for c in conf if c["avg_logprob"] is not None]
    meanlp = f"{sum(known_lp) / len(known_lp):.2f}" if known_lp else "n/a"
    log(
        f"  cards={len(rows)} name-fixes={fixes} dropped-hallucination={dropped} "
        f"collapsed={collapsed_n} flagged={flagged} low-conf={low} unknown-conf={unknown_conf} "
        f"max_dur={max_dur:.1f}s over_cps={over_cps} violations={bad} "
        f"meanlp={meanlp}"
    )
    _LAST_STATS.clear()  # V2 C1: this episode's contribution to the show's lastrun.json
    _LAST_STATS.update(
        {
            "cards_written": len(rows),
            "dropped_hallucination": dropped,
            "collapsed_runs": collapsed_n,
            "flagged": flagged,
            "unknown_conf": unknown_conf,
        }
    )
    return "ok"


def _has_sidecar(stem, stamp=None):
    """Whether this episode already has a subtitle: built under OUTPUT_ROOT or delivered beside the video.

    The delivered sidecar stays beside the video at sidecar_target(), so asking only about the built names (or only
    about the output tree) makes a delivered library look untouched and re-transcribes it."""
    if stamp is None:
        stamp = read_stamp(stem + STAMP_SUFFIX)
    return common.has_subtitle_sidecar(stem, stamp)


def _stored_words_state(stem):
    """Why stored words can/cannot feed a replay: usable, mismatch (recorded for another video), or unusable."""
    rec = qc.Recorder()
    doc = read_words(stem, rec=rec, expect=decoder_identity())
    if doc is not None:
        return "usable"
    if rec.counters.get("words_video_mismatch"):
        return "mismatch"
    return "unusable"


def _marker_for_another_video(stem, video):
    """True when a pending marker exists but names a different video than this one."""
    return common.read_pending(stem) is not None and not common.pending_matches(stem, video)


def _tier_for_file(v):
    stem = os.path.splitext(v)[0]
    if os.path.exists(stem + ".dubtitles.fail"):
        return None  # poison marker wins, exactly as in needs_work()
    stamp = read_stamp(stem + STAMP_SUFFIX)
    stale = stale_tiers(stamp, v)
    if not stale:
        return None
    if _has_sidecar(stem, stamp) and common.pending_matches(stem, v):
        return None  # fresh work proven by the marker: merge pass delivers it, not generate
    words_state = _stored_words_state(stem)
    old_marker = _marker_for_another_video(stem, v)
    if _has_sidecar(stem, stamp) and not superseded_stamp(stamp, v):
        # Upgrade gap: a sidecar with no stamp and no pending marker is NOT proven fresh. A mismatch in the words'
        # recorded video identity, or an old marker for another video, is positive evidence this episode changed:
        # re-transcribe this one episode. Legacy words (no recorded identity) and words for this video replay on CPU;
        # SKIP_IF_SRT=0 forces a fresh transcription. Otherwise it stays held (see main's log).
        if os.environ.get("SKIP_IF_SRT", "1") != "1":
            return "transcribe"
        if words_state == "mismatch" or old_marker:
            return "transcribe"
        return "text" if words_state == "usable" else None
    if "transcribe" in stale:
        return "transcribe"
    if words_state == "usable" and not old_marker:
        return "text"
    return "transcribe"


def _held_unverified_reason(video):
    """Why an unstamped, unmarked sidecar is held without being transcribed, or None when it is not."""
    stem = os.path.splitext(video)[0]
    stamp = read_stamp(stem + STAMP_SUFFIX)
    if not _has_sidecar(stem, stamp):
        return None
    if stamp_valid(stamp, video) or superseded_stamp(stamp, video):
        return None
    if common.pending_matches(stem, video):
        return None
    if os.path.exists(stem + ".dubtitles.fail") or _hosted_retry_capped(stem, video):
        return None
    words_state = _stored_words_state(stem)
    if words_state in ("usable", "mismatch") or _marker_for_another_video(stem, video):
        return None
    if common.delivery_state(stem) != "awaiting-regeneration":
        return None
    return "sidecar has no stamp or pending marker and no usable words cache; remove the sidecar to re-transcribe"


def _log_held_unverified(files):
    for v in files:
        reason = _held_unverified_reason(v)
        if reason:
            log(f"  HELD {os.path.basename(v)}: {reason}")


def partition_todo(files):
    """Split outstanding work by TIER: ``(transcribe_todo, text_todo)``.

    An episode whose transcript is current and whose words.json is usable needs only the
    text stages, which cost CPU minutes. Without this split a TEXT_VERSION bump sends
    every one of those episodes back through the decoder -- for the live library that is
    576 episodes and roughly two GPU-days, which is precisely the cost the tier split
    exists to remove.

    An episode that is text-stale but has NO usable words.json goes to the transcribe
    queue: it transcribes once and gains a sidecar. That is a migration, not a bump, and
    it is far better than being skipped forever for want of a cache."""
    transcribe_todo, text_todo = [], []
    for v in files:
        tier = _tier_for_file(v)
        if tier == "transcribe":
            transcribe_todo.append(v)
        elif tier == "text":
            text_todo.append(v)
    return transcribe_todo, text_todo


def process_text(video):
    """Re-run the TEXT tier from the persisted word list -- no GPU, no punctuation LLM.

    Runs the identical text_stages() a fresh transcription runs, so a replay cannot
    quietly diverge from the run it claims to reproduce. Writes a new srt and conf;
    merge_pass then re-muxes the episode, because its stamp is text-stale."""
    _LAST_WORDS_STATS.clear()
    stem = os.path.splitext(video)[0]
    rec = qc.Recorder()
    if _marker_for_another_video(stem, video):
        _note_words_stats(rec)
        return "no-words"
    doc = read_words(stem, rec=rec, expect=decoder_identity())
    if doc is None:
        _note_words_stats(rec)
        return "no-words"
    _note_words_stats(rec)
    parked = park_stale_sidecars(stem, (".eng.dubtitles.ass",))  # no-op when a pending marker proves this is fresh work
    try:
        words = doc["words"]
        segments = doc.get("segments") or []
        source = doc.get("confidence_source")
        missing = doc.get("confidence_missing_fields")
        model = str(doc.get("model") or "")
        backend = doc.get("backend") or _backend_name()
        # Pre-change audio.cpp caches stored the adapter's old neutral placeholders
        # (prob 1.0, no_speech_prob 0.0) and had no confidence metadata. They are not real
        # confidence: strip those values at load so the replay is treated as unknown
        # (logged and counted) while the transcript itself stays usable. Whisper caches
        # without metadata keep their real numeric confidence.
        legacy_audiocpp = source not in asr_result.CONFIDENCE_SOURCES and (
            model.startswith("audiocpp:") or doc.get("backend") == "audiocpp"
        )
        if legacy_audiocpp:
            words = [{**w, "prob": None} for w in words]
            segments = [{**s, "no_speech_prob": None, **({"avg_logprob": None} if "avg_logprob" in s else {})} for s in segments]
            source = "none"
            missing = list(asr_result.CONFIDENCE_FIELDS)
            backend = "audiocpp"
        elif source not in asr_result.CONFIDENCE_SOURCES or missing is None:
            inferred_source, inferred_missing = asr_result.confidence_from_dicts(words, segments)
            if source not in asr_result.CONFIDENCE_SOURCES:
                source = inferred_source
            if missing is None:
                missing = inferred_missing
        stage_kwargs = {
            "confidence_source": source,
            "confidence_missing_fields": missing,
            "backend": backend,
        }
        fallback = doc.get("fallback")
        if fallback is not None:
            stage_kwargs["fallback"] = fallback
        status = text_stages(stem, words, segments, doc.get("audio_duration"), rec, stem + ".dubtitles.fail", **stage_kwargs)
    except BaseException:
        restore_parked_sidecars(stem, parked)
        raise
    if status == "ok":
        common.write_pending(stem, video)
    else:
        restore_parked_sidecars(stem, parked)
    return status


def _preflight_video(video):
    """The stat/ffprobe-only checks every episode passes before WAV extraction.

    Returns a final status string when the episode is skipped, otherwise the
    ``(stem, audio_index, fail_marker, parked)`` tuple the extraction/commit steps need."""
    stem = os.path.splitext(video)[0]
    # The version-aware stamp (common.stamp_valid) is the ONLY "already muxed" guard.
    # The old SKIP_IF_MUXED ffprobe backstop is retired: an embedded Dubtitles track no
    # longer means "done", because mux.py now drops-and-replaces that track, so a
    # version bump must be able to regenerate an already-dubbed episode.
    stamp = read_stamp(stem + STAMP_SUFFIX)
    if stamp_valid(stamp, video):  # muxed, current version -> skip
        common.clear_pending(stem)
        return "already-muxed"
    fail = stem + ".dubtitles.fail"
    # Our own superseded output -> its leftover sidecars are stale too. Skipped for a
    # poison-marked file: that one is never transcribed, so discarding its sidecars would
    # be pure destruction (mux would then have nothing to embed until the marker is
    # cleared by hand).
    # Also when the stamp describes a video that has since been replaced, or the sidecar's
    # words/marker were recorded for a different video: that sidecar was built for the OLD file.
    superseded = superseded_stamp(stamp, video)
    same_file_stale = superseded and common._stamp_matches_file(stamp, video)
    needs_park = superseded
    has_sidecar = _has_sidecar(stem, stamp)
    if not needs_park and has_sidecar:
        needs_park = _marker_for_another_video(stem, video) or _stored_words_state(stem) == "mismatch"
    fresh_pending = has_sidecar and common.pending_matches(stem, video)

    # "Is there a build?" counts built artifacts (writer path + raw legacy) and ownership-vouched deliveries only.
    # An unvouched file at the current OUTPUT_SUFFIX may be Bazarr/hand-made, and a pre-#280 sidecar stamp cannot vouch
    # its file: treating those as already-ass/already-srt deadlocked regeneration after a version bump.
    def existing_skip():
        sidecars = common.built_subtitle_paths(stem) + common.delivered_sidecar_paths(stem, stamp)
        if any(p.endswith(".ass") and os.path.exists(p) for p in sidecars):  # assembled already -> skip (idempotent)
            return "already-ass"
        if os.environ.get("SKIP_IF_SRT", "1") == "1" and any(p.endswith(".srt") and os.path.exists(p) for p in sidecars):
            return "already-srt"  # generated, awaiting (a retry of) assemble
        return None

    if os.path.exists(fail):  # a previous attempt hard-crashed on this
        # A poison marker is never transcribed, so its sidecars are not discarded. Keep the
        # old order: an existing subtitle reports already-ass/srt, else skip-prior-crash.
        skip = existing_skip()
        return skip or "skip-prior-crash"
    # A sidecar left by an OLD video (or carrying words/marker for another video) is not
    # this episode's working subtitle; park it before the skip guards so the stale-version
    # skip does not read it as done. A same-file version bump keeps its working subtitle
    # in place until the replacement is actually ready to be written (past preflight).
    parked_early = []
    if needs_park and not same_file_stale:
        parked_early = park_stale_sidecars(stem) or []
    if not needs_park or fresh_pending:
        # Current version, or fresh work proven by its marker: ordinary skip guards.
        skip = existing_skip()
        if skip:
            return skip
    if _hosted_retry_capped(stem, video):
        return "hosted-retry-capped"  # three billed failures -> rm the crash record to retry
    idx = eng_audio_index(video)
    if idx is None:
        return "no-eng-dub"  # sub-only release (or no audio) -> skip
    parked = parked_early
    if needs_park and same_file_stale:
        # Park only after preflight passed: a no-eng-dub or capped episode must leave its
        # working sidecars untouched, not turn them into .stale copies.
        parked = park_stale_sidecars(stem) or []
    if parked:
        skip = existing_skip()
        if skip:  # a rename failed and a live sidecar remains: do not overwrite it
            restore_parked_sidecars(stem, parked)
            return skip
    return stem, idx, fail, parked


def _coerce_asr_result(segs):
    if isinstance(segs, asr_result.ASRResult):
        return segs
    if _asr_backend() in AUDIOCPP_BACKENDS:
        return asr_result.from_audiocpp(segs)
    return asr_result.from_faster_whisper(segs)


def _segs_to_words(segs):
    """Adapt an ASRResult (or raw Whisper-shaped segments) to the dicts reflow expects.

    Unknown confidence is preserved as ``None`` -- the old neutral defaults
    (prob 1.0 / no_speech_prob 0.0) silently disabled confidence-gated behaviour."""
    result = _coerce_asr_result(segs)
    words, segments = [], []
    for si, s in enumerate(result.segments):
        segments.append({"start": s.start, "end": s.end, "no_speech_prob": s.no_speech_prob})
        if s.words:
            for w in s.words:
                words.append({"text": w.word, "start": w.start, "end": w.end, "prob": w.prob, "seg": si})
        else:  # no word timestamps -> whole segment as one "word"
            prob = None if s.avg_logprob is None else min(1.0, math.exp(s.avg_logprob))
            words.append({"text": s.text, "start": s.start, "end": s.end, "prob": prob, "seg": si})
    return words, segments


# issue #441: faster-whisper can advance a whole window after one short segment, and the
# skipped stretch varies run to run (a 31.72 s gap on 2026-12-29). Every wordless stretch long
# enough to hide dialogue is checked with the Silero speech detector on the same filtered wav,
# and re-transcribed only when the detector hears speech, with no limit on count or length.
# Threshold evidence (2026-12-29): 10 s is below the smallest old-signature gap in the library
# scan (11.12 s) and covers wider seeks. Detector threshold 0.3 (the library default is 0.5) was
# chosen on stretches captured from 7 episodes.
SKIP_WINDOW_MIN_GAP_SECONDS = 10.0
SKIP_WINDOW_VAD_THRESHOLD = 0.3
SKIP_WINDOW_MAX_SECONDS_PER_WORD = 2.5
# Strict confidence gates for recovered slices only: faster-whisper's default no_speech threshold
# (0.6), half the decode log_prob threshold (0.9 margin above the measured real recovered lines at
# -0.36 to -0.42), and whisper's default compression_ratio_threshold (2.4).
SKIP_WINDOW_MAX_NO_SPEECH_PROB = 0.6
SKIP_WINDOW_MIN_AVG_LOGPROB = -1.0
SKIP_WINDOW_MAX_COMPRESSION_RATIO = 2.4
SKIP_WINDOW_FILLER_WORDS = frozenset(
    {
        "ah",
        "aah",
        "uh",
        "uhh",
        "oh",
        "ooh",
        "eh",
        "ehh",
        "er",
        "erm",
        "um",
        "umm",
        "hm",
        "hmm",
        "hr",
        "hrm",
        "m",
        "mm",
        "ugh",
        "urgh",
        "argh",
        "gah",
        "hah",
        "ha",
        "heh",
        "huh",
        "hmph",
        "pfft",
        "pff",
        "tch",
        "tsk",
        "shh",
        "sh",
        "psst",
        "ow",
        "ouch",
        "oof",
        "meh",
        "ew",
        "brr",
        "grr",
        "ngh",
    }
)
# Whole-segment stock phrases whisper emits over silence or music, rejected in recovered slices only.
# Offline replay (2026-12-29, 7 captured episodes, every stretch): 19 of the 24 non-speech segments
# that passed the other gates were one of these, and no speech segment was. avg_logprob did not
# separate them (-0.24 to -0.99), so tightening it lost unsure dialogue first.
SKIP_WINDOW_STOCK_PHRASES = frozenset({"thank you", "you", "the end"})
_SKIP_WINDOW_EPS = 1e-6
# A recovered line starting (or ending) this close to its neighbour with the neighbour's own words
# is the slice hearing that line twice (2026-12-29 holdout: an identical line touching the last).
SKIP_WINDOW_ECHO_SECONDS = 0.1
_SKIP_WINDOW_STATS: dict[str, dict] = {}


def _empty_skip_window_stats():
    return dict.fromkeys(("checked", "redone", "skipped", "recovered", "empty", "failed", "detect_failed"), 0)


def _skip_window_recovery_applies(model, raw_is_result=False):
    """True only for a local faster-whisper model result (not a hosted provider or audio.cpp)."""
    if raw_is_result or isinstance(model, asr_provider.ProviderModel):
        return False
    if _asr_backend() in AUDIOCPP_BACKENDS:
        return False
    return hasattr(model, "transcribe")


def _seg_bounds(seg):
    if isinstance(seg, dict):
        start, end = seg.get("start"), seg.get("end")
    else:
        start, end = getattr(seg, "start", None), getattr(seg, "end", None)
    if isinstance(start, bool) or isinstance(end, bool):
        return None
    if not isinstance(start, (int, float)) or not isinstance(end, (int, float)):
        return None
    if not math.isfinite(start) or not math.isfinite(end):
        return None
    return float(start), float(end)


def _speech_intervals(segments):
    """Timed spans of the decoded segments, in time order."""
    intervals = [b for seg in segments or [] for b in [_seg_bounds(seg)] if b is not None and b[1] > b[0]]
    intervals.sort()
    return intervals


def skipped_window_gaps(segments, audio_duration=None):
    """Return the (gap_start, gap_end) stretches with no words that can hide dialogue.

    Every stretch at least SKIP_WINDOW_MIN_GAP_SECONDS long is flagged, whatever length
    faster-whisper skipped: before the first segment, between consecutive segments, and
    after the last segment to the end of audio when that duration is known.
    """
    intervals = _speech_intervals(segments)
    gaps = []
    known_duration = isinstance(audio_duration, (int, float)) and not isinstance(audio_duration, bool) and audio_duration > 0
    if not intervals:
        return [(0.0, float(audio_duration))] if known_duration and audio_duration >= SKIP_WINDOW_MIN_GAP_SECONDS else []
    if intervals[0][0] >= SKIP_WINDOW_MIN_GAP_SECONDS:
        gaps.append((0.0, intervals[0][0]))
    for (_s_start, s_end), (n_start, _n_end) in zip(intervals, intervals[1:], strict=False):
        if n_start - s_end >= SKIP_WINDOW_MIN_GAP_SECONDS:
            gaps.append((s_end, n_start))
    if known_duration:
        _s_start, s_end = intervals[-1]
        if float(audio_duration) - s_end >= SKIP_WINDOW_MIN_GAP_SECONDS:
            gaps.append((s_end, float(audio_duration)))
    return gaps


def _recovered_segment_text(seg):
    joined = " ".join(t for w in (getattr(seg, "words", None) or []) for t in [(getattr(w, "word", "") or "").strip()] if t)
    return joined or (getattr(seg, "text", "") or "").strip()


def _filler_token(token):
    return re.sub(r"(.)\1+", r"\1", token) in SKIP_WINDOW_FILLER_WORDS


def _skip_window_confidence_rejects(seg):
    """Strict confidence gates for a recovered segment (unknown values do not fire)."""

    def known(value):
        return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)

    nsp = getattr(seg, "no_speech_prob", None)
    if known(nsp) and nsp > SKIP_WINDOW_MAX_NO_SPEECH_PROB:
        return True
    lp = getattr(seg, "avg_logprob", None)
    if known(lp) and lp < SKIP_WINDOW_MIN_AVG_LOGPROB:
        return True
    cr = getattr(seg, "compression_ratio", None)
    return known(cr) and cr > SKIP_WINDOW_MAX_COMPRESSION_RATIO


def _skip_window_show_name():
    return os.environ.get("SHOW_NAME", "") or GLOSS.get("show", "")


def _recovered_segment_usable(seg, show_name=None):
    """Strict gates for one recovered segment: real words, plausible timing, the normal
    hallucination drop rules (blocklist, CJK in the English dub, repetition), plus the strict
    recovery-only gates: stock phrases, confidence limits, credits, foreign script, repeated filler,
    title line."""
    text = _recovered_segment_text(seg)
    tokens = re.findall(r"[a-z0-9']+", text.lower())
    if not tokens or all(_filler_token(t) for t in tokens):
        return False
    if " ".join(tokens) in SKIP_WINDOW_STOCK_PHRASES:
        return False
    if hallucination.drop_reason({"text": text}):
        return False
    if hallucination.is_credit_line(text) or hallucination.has_foreign_script(text):
        return False
    if hallucination.is_repeated_filler(text) or hallucination.is_show_title_line(text, show_name):
        return False
    if _skip_window_confidence_rejects(seg):
        return False
    word_bounds = [b for w in (getattr(seg, "words", None) or []) for b in [_seg_bounds(w)] if b is not None]
    if word_bounds:
        span = max(e for _s, e in word_bounds) - min(s for s, _e in word_bounds)
    else:
        bounds = _seg_bounds(seg)
        if bounds is None:
            return False
        span = bounds[1] - bounds[0]
    return span > 0 and span / len(tokens) <= SKIP_WINDOW_MAX_SECONDS_PER_WORD


def _admitted_span(item, gap_start, gap_end, taken):
    """A recovered word's or segment's bounds clamped into the stretch, or None when they are
    unusable, outside it, or overlap a span already taken."""
    bounds = _seg_bounds(item)
    if bounds is None:
        return None
    s, e = bounds
    if e <= s or e <= gap_start + _SKIP_WINDOW_EPS or s >= gap_end - _SKIP_WINDOW_EPS:
        return None
    if any(s < be - _SKIP_WINDOW_EPS and e > bs + _SKIP_WINDOW_EPS for bs, be in taken):
        return None
    cs, ce = max(s, gap_start), min(e, gap_end)
    return (cs, ce) if ce > cs else None


def _admitted_segment(seg, gap_start, gap_end, taken):
    """``seg`` reduced to what fits the stretch without overlap, or None when nothing does."""
    if not seg.words:
        span = _admitted_span(seg, gap_start, gap_end, taken) if (seg.text or "").strip() else None
        if span is None:
            return None
        start, end, text, kept = *span, seg.text, []
    else:
        kept, spans = [], []
        for w in seg.words:
            span = _admitted_span(w, gap_start, gap_end, [*taken, *spans]) if (w.word or "").strip() else None
            if span is not None:
                kept.append(asr_result.ASRWord(word=w.word, start=span[0], end=span[1], prob=w.prob))
                spans.append(span)
        if not kept:
            return None
        start, end = min(w.start for w in kept), max(w.end for w in kept)
        text = seg.text if len(kept) == len(seg.words) else "".join(w.word for w in kept)
    return asr_result.ASRSegment(
        start=start,
        end=end,
        text=text,
        avg_logprob=seg.avg_logprob,
        no_speech_prob=seg.no_speech_prob,
        words=kept,
        compression_ratio=seg.compression_ratio,
    )


def _text_tokens(seg):
    return re.findall(r"[a-z0-9']+", _recovered_segment_text(seg).lower())


def _is_edge_echo(seg, neighbours):
    """True when ``seg`` touches a neighbouring line and only repeats that line's adjacent words."""
    tokens = _text_tokens(seg)
    if not tokens:
        return False
    for other in neighbours:
        bounds = _seg_bounds(other)
        if bounds is None:
            continue
        if abs(seg.start - bounds[1]) <= SKIP_WINDOW_ECHO_SECONDS and _text_tokens(other)[-len(tokens) :] == tokens:
            return True
        if abs(bounds[0] - seg.end) <= SKIP_WINDOW_ECHO_SECONDS and _text_tokens(other)[: len(tokens)] == tokens:
            return True
    return False


def _merge_recovered_segments(existing_segments, recovered, gap_start, gap_end, show_name=None):
    """Merge usable recovered segments into the episode result without overlap or duplicates."""
    taken = _speech_intervals(existing_segments)
    added = []
    for seg in recovered.segments:
        if not _recovered_segment_usable(seg, show_name):
            continue
        kept = _admitted_segment(seg, gap_start, gap_end, taken)
        if kept is None or _is_edge_echo(kept, existing_segments):
            continue
        added.append(kept)
        taken.extend([(w.start, w.end) for w in kept.words] or [(kept.start, kept.end)])
    if not added:
        return list(existing_segments), False
    merged = sorted(
        [*existing_segments, *added],
        key=lambda s: (s.start if isinstance(s.start, (int, float)) else 0.0, s.end if isinstance(s.end, (int, float)) else 0.0),
    )
    return merged, True


def _stretch_has_speech(wav, start, end):
    """True when the Silero detector hears speech in ``start``-``end`` of the extracted wav."""
    import numpy
    from faster_whisper.vad import VadOptions, get_speech_timestamps

    with wave.open(wav, "rb") as f:
        rate = f.getframerate()
        if (rate, f.getnchannels(), f.getsampwidth()) != (16000, 1, 2):
            raise ValueError("expected a 16 kHz mono 16-bit wav")
        first = min(int(start * rate), f.getnframes())
        f.setpos(first)
        pcm = f.readframes(int(end * rate) - first)
    audio = numpy.frombuffer(pcm, dtype="<i2").astype(numpy.float32) / 32768.0
    return bool(get_speech_timestamps(audio, VadOptions(threshold=SKIP_WINDOW_VAD_THRESHOLD), sampling_rate=rate))


def _recover_skipped_windows(result, wav, audio_duration, model):
    """Re-transcribe each long wordless stretch the speech detector hears speech in; one
    attempt per stretch, no recursion."""
    stats = _empty_skip_window_stats()
    segments = list(result.segments)
    show_name = _skip_window_show_name()
    for gap_start, gap_end in skipped_window_gaps(segments, audio_duration):
        stats["checked"] += 1
        try:
            speech = _stretch_has_speech(wav, gap_start, gap_end)
        except Exception as e:  # noqa: BLE001 - an optional recovery must not fail the episode
            stats["detect_failed"] += 1
            log(f"  skip window: speech detector failed at {gap_start:.2f}-{gap_end:.2f}s ({type(e).__name__})")
            continue
        if not speech:
            stats["skipped"] += 1
            continue
        stats["redone"] += 1
        try:
            recovered = _transcribe_skip_slice(model, wav, gap_start, gap_end)
        except Exception as e:  # noqa: BLE001 - as above
            stats["failed"] += 1
            log(f"  skip window: recovery failed at {gap_start:.2f}-{gap_end:.2f}s ({type(e).__name__})")
            continue
        segments, added = _merge_recovered_segments(segments, recovered, gap_start, gap_end, show_name)
        stats["recovered" if added else "empty"] += 1
    if stats["checked"]:
        log(
            f"  skip window: checked {stats['checked']} stretch(es), redone {stats['redone']}, "
            f"skipped {stats['skipped']}, recovered {stats['recovered']}"
        )
    if stats["recovered"]:
        confidence_source = result.confidence_source
        # An empty main pass reports "none" only because it had no records to judge.
        if confidence_source == "whisper" or not result.segments:
            confidence_source = asr_result.detect_confidence_source(segments)
        result = asr_result.ASRResult(
            segments=segments,
            confidence_source=confidence_source,
            cost_usd=result.cost_usd,
        )
    _SKIP_WINDOW_STATS[os.path.abspath(wav)] = stats
    return result


def _pop_recovery_stats(wav):
    return _SKIP_WINDOW_STATS.pop(os.path.abspath(wav), None)


def _transcribe_wav(wav, duration_seconds=None):
    """Run the configured ASR model over one extracted WAV and return real segments."""
    beam_size = int(os.environ.get("WHISPER_BEAM_SIZE", "7"))
    try:
        if duration_seconds is None or not isinstance(WMODEL, asr_provider.ProviderModel):
            raw = WMODEL.transcribe(
                wav,
                language="en",
                task="transcribe",
                beam_size=beam_size,
                best_of=beam_size,
                word_timestamps=True,
                vad_filter=False,
                condition_on_previous_text=False,
                no_speech_threshold=0.9,
                log_prob_threshold=-2.0,  # max coverage: VAD was removing
                initial_prompt=INITIAL_PROMPT,
            )
        else:
            raw = WMODEL.transcribe(
                wav,
                language="en",
                task="transcribe",
                beam_size=beam_size,
                best_of=beam_size,
                word_timestamps=True,
                vad_filter=False,
                condition_on_previous_text=False,
                no_speech_threshold=0.9,
                log_prob_threshold=-2.0,  # max coverage: VAD was removing
                initial_prompt=INITIAL_PROMPT,
                duration_seconds=duration_seconds,
            )
    except asr_provider.ASRWordTimestampsError:
        _invalidate_provider_check_cache()
        raise
    # music-masked dialogue (the 18-20min
    # Buster Call scene) before whisper saw it -> big gaps. VAD off + loose thresholds keep it;
    # B1 + the LLM repair clean the resulting silence/music hallucinations (tuning deferred).
    # condition_on_previous_text=False is now also FORCED BY VRAM, not only by the
    # collapse below. Measured 2026-08-20 on this box (1060, 6GB, large-v3, beam 7):
    # True OOMs -- "CUDA failed with error out of memory" -- in a fresh process with the
    # GPU otherwise idle at 121MiB. True grows the decoder prompt with the previous
    # segment's text, and there is no headroom for it here. Fitting it would mean
    # beam_size=1 or large-v3-turbo, both of which cost accuracy elsewhere.
    # Consequence: Whisper decodes each segment cold, so segments that begin mid-sentence
    # come back lowercase and unpunctuated -- 73% punctuated / 14% lowercase-start at the
    # segment level on S30E06. punctuation.restore() puts that back BEFORE reflow splits
    # the words (it sees the whole run in both directions -- more context than this flag
    # would have given whisper); repair.py is too late, the cards are cut by then.
    # condition_on_previous_text=False: with True, hard/music-masked stretches collapse into
    # one mega-segment (e.g. a 139s "segment" over the 18-20min mark of One Pace S19E16) that
    # reflow then renders as a long gap — real dialogue lost. False keeps segments discrete and
    # recovers that dialogue (faster-whisper's recommended anti-collapse setting). The glossary
    # initial_prompt still biases names; C1 correction + the LLM repair restore cross-line context.
    # (hallucination_silence_threshold also removed — it skipped real speech.)
    # Consume the (lazy) generator while the wav still exists, then adapt it to the
    # shared ASRResult shape (unknown confidence stays None). A hosted provider adapter
    # already returns an ASRResult directly.
    if isinstance(raw, asr_result.ASRResult):
        return raw
    segs, _info = raw
    result = _coerce_asr_result(list(segs))
    if _skip_window_recovery_applies(WMODEL):
        result = _recover_skipped_windows(result, wav, duration_seconds, WMODEL)
    return result


def _transcribe_local_wav(model, wav, duration_seconds=None):
    """Transcribe one WAV with a local faster-whisper model (never a provider-only keyword)."""
    beam_size = int(os.environ.get("WHISPER_BEAM_SIZE", "7"))
    raw = model.transcribe(
        wav,
        language="en",
        task="transcribe",
        beam_size=beam_size,
        best_of=beam_size,
        word_timestamps=True,
        vad_filter=False,
        condition_on_previous_text=False,
        no_speech_threshold=0.9,
        log_prob_threshold=-2.0,
        initial_prompt=INITIAL_PROMPT,
    )
    if isinstance(raw, asr_result.ASRResult):
        return raw
    segs, _info = raw
    result = _coerce_asr_result(list(segs))
    if _skip_window_recovery_applies(model):
        result = _recover_skipped_windows(result, wav, duration_seconds, model)
    return result


def _transcribe_with_fallback(wav, duration_seconds=None):
    """Run the configured model, falling back to local faster-whisper only when the setting is on.

    Returns ``(segments, fallback_info_or_None)``. A hosted failure with the setting off re-raises
    unchanged; local backends never reach the fallback branch."""
    try:
        return _transcribe_wav(wav, duration_seconds=duration_seconds), None
    except asr_provider.ASRProviderError as e:
        if not _hosted_fallback_enabled():
            raise
        try:
            provider_name = _provider_name()
        except asr_provider.ASRProviderError:
            provider_name = "hosted"
        info = _fallback_info(provider_name or "hosted", e)
        log(
            f"asr fallback: hosted provider {info['provider']!r} failed ({type(e).__name__}: {e}); "
            f"transcribing with local faster-whisper model={MODEL} for the rest of this run"
        )
        local = _load_local_fallback_model()
        # A hosted failure (no word timestamps, auth/out-of-credit, spending limit, ...) is not an
        # episode-specific hiccup: switch the run's model to local so later episodes are neither sent
        # to the failing provider nor billed again. The wrapper carries the fallback record for them.
        globals()["WMODEL"] = _FallbackLocalModel(local, info)
        return _transcribe_local_wav(local, wav, duration_seconds=duration_seconds), info


def _transcribe_batch_wavs(wavs, durations):
    """Run the configured ASR model over several extracted WAVs in one batch call."""
    beam_size = int(os.environ.get("WHISPER_BEAM_SIZE", "7"))
    batch = WMODEL.transcribe_batch(
        wavs,
        language="en",
        task="transcribe",
        beam_size=beam_size,
        best_of=beam_size,
        word_timestamps=True,
        vad_filter=False,
        condition_on_previous_text=False,
        no_speech_threshold=0.9,
        log_prob_threshold=-2.0,
        initial_prompt=INITIAL_PROMPT,
    )
    out = []
    for i, item in enumerate(batch):
        segs = item[0] if isinstance(item, tuple) else item
        result = _coerce_asr_result(segs)
        if i < len(wavs) and _skip_window_recovery_applies(WMODEL, raw_is_result=isinstance(segs, asr_result.ASRResult)):
            result = _recover_skipped_windows(result, wavs[i], durations[i], WMODEL)
        out.append(result)
    return out


def _transcribe_skip_slice(model, wav, gap_start, gap_end):
    """Transcribe one skipped slice from the same wav with the same whisper options."""
    beam_size = int(os.environ.get("WHISPER_BEAM_SIZE", "7"))
    raw = model.transcribe(
        wav,
        language="en",
        task="transcribe",
        beam_size=beam_size,
        best_of=beam_size,
        word_timestamps=True,
        vad_filter=False,
        condition_on_previous_text=False,
        no_speech_threshold=0.9,
        log_prob_threshold=-2.0,
        initial_prompt=INITIAL_PROMPT,
        clip_timestamps=f"{gap_start:.3f},{gap_end:.3f}",
    )
    if isinstance(raw, asr_result.ASRResult):
        return raw
    segs, _info = raw
    return _coerce_asr_result(list(segs))


def _commit_transcription(video, stem, idx, fail, segs, audio_duration, fallback=None, identity=None, recovery=None):
    """Persist one episode's transcription: words.json first, then every text stage."""
    result = _coerce_asr_result(segs)
    words, segments = _segs_to_words(result)
    missing_fields = asr_result.missing_confidence_fields(result)
    backend = (fallback or {}).get("backend") or _backend_name()
    audio_duration = _apply_audio_start_offset(words, segments, audio_duration, audio_start_time(video, idx))
    try:
        os.remove(fail)  # transcription finished -> clear in-flight mark
    except OSError:
        pass
    try:
        common.clear_stage(stem, "transcribe")  # a successful (or fallback) transcription clears an earlier failure
    except (OSError, ValueError):
        pass
    # A0: restore sentence punctuation to the WORD LIST before anything splits it. This has
    # to happen here and not in repair.py: repair edits card text, but by then the cards are
    # already split and timed, so the text would read better while the boundaries stayed
    # wrong (reflow has nothing to split on in an unpunctuated run and cuts on character
    # balance instead -- mid-phrase, across speaker changes). Any failure is a no-op; see
    # punctuation.restore's docstring.
    rec = qc.Recorder()
    if recovery:
        for key, value in recovery.items():
            rec.count(f"skip_window_{key}", value)
    try:
        punctuation.restore(words, segments, rec, stem=stem)
        if identity is not None and not _video_identity_matches(video, identity):
            log("  video changed during transcription; discarding the result")
            return "video-changed"
        # S-2: persist the word list HERE -- after restore() has mutated word["text"] in
        # place, before reflow splits anything -- so a text-tier re-run replays these exact
        # inputs with no GPU and no punctuation LLM call. Never fatal: the transcription
        # output is already committed by this point, so a failed sidecar write costs the
        # episode its cheap path, not its run. It is COUNTED, because an uncacheable episode
        # that says nothing looks identical to one that simply needed transcribing. A zero-cue
        # result writes no empty words cache.
        words_kwargs = {
            "initial_prompt": INITIAL_PROMPT,
            "confidence_source": result.confidence_source,
            "confidence_missing_fields": missing_fields,
            "backend": backend,
        }
        stage_kwargs = {
            "confidence_source": result.confidence_source,
            "confidence_missing_fields": missing_fields,
            "backend": backend,
        }
        if fallback is not None:
            words_kwargs["fallback"] = fallback
            stage_kwargs["fallback"] = fallback
        if words:
            try:
                write_words(stem, words, segments, audio_duration, video=video, video_identity=identity, **words_kwargs)
            except Exception as e:
                rec.count("words_missing")
                log("words.json write failed (episode stays GPU-only):", stem, e)
        try:
            status = text_stages(stem, words, segments, audio_duration, rec, fail, **stage_kwargs)
        except Exception as e:
            # The hosted request already billed and these words are committed, so the next sweep
            # would re-bill the whole episode: mark the failure so it counts as a strike.
            if _result_billed(result, fallback):
                try:
                    setattr(e, HOSTED_BILLED_COMMIT_ATTR, True)
                except (AttributeError, TypeError):
                    pass
            raise
        if status == "ok":
            if identity is not None:
                common.write_pending(stem, stamp={"size": identity[0], "mtime": identity[1]})
            else:
                common.write_pending(stem, video)
            _clear_hosted_retry_record(stem)
        elif status == "failed" and _result_billed(result, fallback):
            _record_hosted_empty_strike(stem, video)
        return status
    finally:
        _note_words_stats(rec)


def _video_identity(video):
    """(size, mtime) of the video as it was when transcription began, or None."""
    try:
        st = os.stat(video)
    except OSError:
        return None
    return st.st_size, st.st_mtime


def _video_identity_matches(video, before):
    """True when the file still has the identity recorded before extraction.

    Same size+mtime tolerance as stamps and words identity. A missing file or a changed
    size/mtime means the transcript was made from bytes that are no longer this video."""
    after = _video_identity(video)
    if before is None or after is None:
        return before is None and after is None
    return before[0] == after[0] and abs(before[1] - after[1]) < 1.0


def process(video, prepared=None):
    _LAST_WORDS_STATS.clear()
    _ASR_STARTED.clear()
    if prepared is None:
        pre = _preflight_video(video)
        if isinstance(pre, str):
            return pre
        stem, idx, fail = pre[:3]
        parked = list(pre[3]) if len(pre) > 3 else []
    else:
        video, stem, idx, fail, wav, audio_duration, parked, identity = prepared[:8]
        parked = list(parked or [])
    try:
        _ensure_model_loaded()
        if prepared is None:
            identity = _video_identity(video)
            with tempfile.TemporaryDirectory() as td:
                wav = os.path.join(td, "a.wav")
                if not extract_wav(video, idx, wav):
                    restore_parked_sidecars(stem, parked)
                    return "extract-failed"
                audio_duration = media_duration(wav)  # measured while the wav still exists
                try:
                    open(fail, "w").close()  # mark in-flight (a segfault here leaves the
                except OSError:
                    pass  # marker, so a resume skips this poison file)
                _ASR_STARTED.append(video)
                segs, fallback = _transcribe_with_fallback(wav, duration_seconds=audio_duration)
        else:
            try:
                open(fail, "w").close()
            except OSError:
                pass
            _ASR_STARTED.append(video)
            segs, fallback = _transcribe_with_fallback(wav, duration_seconds=audio_duration)
        recovery = _pop_recovery_stats(wav)  # popped on every outcome, a discarded result too
        if identity is not None and not _video_identity_matches(video, identity):
            log("  video changed during transcription; discarding the result")
            try:
                os.remove(fail)
            except OSError:
                pass
            restore_parked_sidecars(stem, parked)
            return "video-changed"
        if fallback is None:
            fallback = getattr(WMODEL, "fallback_info", None)
        if fallback is None:
            status = _commit_transcription(video, stem, idx, fail, segs, audio_duration, identity=identity, recovery=recovery)
        else:
            status = _commit_transcription(
                video, stem, idx, fail, segs, audio_duration, fallback=fallback, identity=identity, recovery=recovery
            )
    except BaseException:
        restore_parked_sidecars(stem, parked)
        raise
    if status != "ok":
        restore_parked_sidecars(stem, parked)
    return status


def _prepare_batch(videos):
    """Extract every batch episode's WAV up front so one thread can overlap the next batch
    with the current GPU call. Returns ``(tempdir, statuses, ready)``; the caller owns
    ``tempdir`` and must clean it on every path."""
    td = tempfile.TemporaryDirectory(prefix="dubtitles_batch_")
    results = {}
    ready = []
    current_stem = None
    current_parked = []
    try:
        for i, video in enumerate(videos):
            current_stem = None
            current_parked = []
            try:
                pre = _preflight_video(video)
                if isinstance(pre, str):
                    results[video] = pre
                    continue
                current_stem, idx, fail = pre[:3]
                current_parked = list(pre[3]) if len(pre) > 3 else []
                wav = os.path.join(td.name, f"{i:04d}.wav")
                identity = _video_identity(video)
                if not extract_wav(video, idx, wav):
                    restore_parked_sidecars(current_stem, current_parked)
                    current_stem = None
                    current_parked = []
                    results[video] = "extract-failed"
                    continue
                audio_duration = media_duration(wav)
                ready.append((video, current_stem, idx, fail, wav, audio_duration, current_parked, identity))
                current_stem = None
                current_parked = []
            except RuntimeError:
                raise
            except Exception as e:
                if current_stem is not None:
                    restore_parked_sidecars(current_stem, current_parked)
                log("  ERROR", type(e).__name__, e)
                _record_episode_failure(video, e)
                results[video] = "error"
                current_stem = None
                current_parked = []
    except BaseException:
        for item in ready:
            restore_parked_sidecars(item[1], item[6] if len(item) > 6 else [])
        if current_stem is not None:
            restore_parked_sidecars(current_stem, current_parked)
        td.cleanup()
        raise
    return td, results, ready


def _commit_batch_item(item, segs, results, fallback=None):
    video, stem, idx, fail, wav, audio_duration = item[:6]
    parked = item[6] if len(item) > 6 else []
    identity = item[7] if len(item) > 7 else None
    recovery = _pop_recovery_stats(wav) if wav else None
    _LAST_WORDS_STATS.clear()
    try:
        if identity is not None and not _video_identity_matches(video, identity):
            log("  video changed during transcription; discarding the result")
            try:
                os.remove(fail)
            except OSError:
                pass
            restore_parked_sidecars(stem, parked)
            results[video] = "video-changed"
            return
        try:
            if fallback is None:
                status = _commit_transcription(video, stem, idx, fail, segs, audio_duration, identity=identity, recovery=recovery)
            else:
                status = _commit_transcription(
                    video, stem, idx, fail, segs, audio_duration, fallback=fallback, identity=identity, recovery=recovery
                )
        except RuntimeError:
            restore_parked_sidecars(stem, parked)
            raise
        except Exception as e:
            restore_parked_sidecars(stem, parked)
            log("  ERROR", type(e).__name__, e)
            _record_episode_failure(video, e)
            results[video] = "error"
            return
        if status != "ok":
            restore_parked_sidecars(stem, parked)
        results[video] = status
        if status == "ok":
            _BATCH_STATS[video] = dict(_LAST_STATS)
    finally:
        _BATCH_WORDS_STATS[video] = dict(_LAST_WORDS_STATS)


def _transcribe_one_batch_item(item, results):
    video, stem, _idx, _fail, wav, audio_duration = item[:6]
    parked = item[6] if len(item) > 6 else []
    _LAST_WORDS_STATS.clear()
    _BATCH_WORDS_STATS[video] = dict(_LAST_WORDS_STATS)
    try:
        open(_fail, "w").close()  # mark in-flight: a hard crash leaves it, so a resume skips this file
    except OSError:
        pass
    try:
        segs, fallback = _transcribe_with_fallback(wav, duration_seconds=audio_duration)
    except (RuntimeError, asr_provider.ASRSpendLimitError):
        restore_parked_sidecars(stem, parked)
        raise
    except Exception as e:
        restore_parked_sidecars(stem, parked)
        log("  ERROR", type(e).__name__, e)
        _record_episode_failure(video, e)
        results[video] = "error"
        return
    if fallback is None:
        fallback = getattr(WMODEL, "fallback_info", None)
    if fallback is None:
        _commit_batch_item(item, segs, results)
    else:
        _commit_batch_item(item, segs, results, fallback=fallback)


def _retry_batch_one_by_one(ready, results):
    for item in ready:
        try:
            os.remove(item[3])
        except OSError:
            pass
    for item in ready:
        _transcribe_one_batch_item(item, results)


def process_batch(videos, *, prepared=None):
    """Transcribe a batch of episodes, committing each as soon as its result is available.

    Returns ``{video: status}``. Extraction failures never reach the model; a whole-call
    GPU error (RuntimeError) is re-raised for the main loop's single-path exit handling,
    while any other transcription failure falls back to one episode at a time so the
    healthy episodes in the batch still commit."""
    td, results, ready = prepared if prepared is not None else _prepare_batch(videos)
    _BATCH_STATS.clear()
    _BATCH_WORDS_STATS.clear()
    try:
        for item in ready:
            try:
                open(item[3], "w").close()
            except OSError:
                pass
        if not ready:
            return results
        try:
            batch_out = list(_transcribe_batch_wavs([item[4] for item in ready], [item[5] for item in ready]))
        except RuntimeError:
            raise
        except asr_provider.ASRSpendLimitError as e:
            if not _hosted_fallback_enabled():
                raise
            log(f"  batch transcription failed ({type(e).__name__}); retrying one episode at a time")
            _retry_batch_one_by_one(ready, results)
            return results
        except Exception as e:
            log(f"  batch transcription failed ({type(e).__name__}); retrying one episode at a time")
            _retry_batch_one_by_one(ready, results)
            return results
        for item, out in zip(ready, batch_out, strict=False):
            segs = out[0] if isinstance(out, tuple) else out
            _commit_batch_item(item, segs, results)
        for item in ready[len(batch_out) :]:
            video = item[0]
            e = ValueError("transcribe_batch returned no result for this episode")
            log("  ERROR", type(e).__name__, e)
            _record_episode_failure(video, e)
            results[video] = "error"
        return results
    finally:
        for item in ready:
            if results.get(item[0]) != "ok":
                restore_parked_sidecars(item[1], item[6] if len(item) > 6 else [])
        td.cleanup()


def build_lastrun(show, elapsed_s, episodes_total, transcribed, totals, census, words_totals=None):
    """The per-show run summary written to glossaries/<show>.lastrun.json.

    One builder rather than a dict literal plus a parallel list of field names: the
    per-tier staleness counts only earn their keep if something actually reports them,
    and two declarations of "what lastrun contains" would drift until one of them lied.
    Tests assert against this function, so the file and the assertion cannot disagree."""
    words_totals = words_totals or {}
    return {
        "show": show,
        "elapsed_s": elapsed_s,
        "episodes_total": episodes_total,
        "episodes_transcribed": transcribed,
        "cards_written": totals["cards_written"],
        "dropped_hallucination": totals["dropped_hallucination"],
        "collapsed_runs": totals["collapsed_runs"],
        "flagged": totals["flagged"],
        "unknown_conf": totals.get("unknown_conf", 0),
        # GPU-hours vs CPU-minutes: reported separately or the split means nothing.
        "transcribe_stale": census["transcribe_stale"],
        "text_stale": census["text_stale"],
        "words_missing": words_totals.get("words_missing", 0),
        "words_version_mismatch": words_totals.get("words_version_mismatch", 0),
        "words_reused": words_totals.get("words_reused", 0),
        "model": _model_identity_value(),
        "model_version": _model_version(),
        "glossary_version": _glossary_version(),
    }


def _staleness_census(files):
    """How many of ``files`` are behind in each tier, counted independently.

    Separate counts because the two costs are not comparable: transcribe-stale is
    GPU-hours, text-stale is CPU-minutes. A single combined "stale" number would hide
    exactly the distinction the tier split exists to expose. A transcribe-stale episode
    is text-stale too (new words invalidate everything derived from them), so text_stale
    is always >= transcribe_stale.

    Never raises: a corrupt or hand-edited stamp counts as fully stale, because this runs
    over a whole library and one bad sidecar must not abort the sweep."""
    census = {"transcribe_stale": 0, "text_stale": 0}
    for v in files:
        stem = os.path.splitext(v)[0]
        stale = stale_tiers(read_stamp(stem + STAMP_SUFFIX), v)
        if "transcribe" in stale:
            census["transcribe_stale"] += 1
        if "text" in stale:
            census["text_stale"] += 1
    return census


def filter_only_re(files, pattern):
    """Filter files whose basename matches regex pattern. Fail closed on invalid regex."""
    if not pattern:
        return files
    try:
        rx = re.compile(pattern)
    except re.error as e:
        log(f"invalid GENERATE_ONLY_RE regex {pattern!r}: {e}")
        sys.exit(2)
    total = len(files)
    kept = [f for f in files if rx.search(os.path.basename(f))]
    log(f"GENERATE_ONLY_RE: kept {len(kept)} of {total} files")
    return kept


# Exit code for a configuration error (the one mux.py uses too): gen_loop.sh stops starting shows and requests for the pass on it.
EXIT_GPU_CONFIG = 78
CUBLAS_INT8_HINT = "This GPU has no int8 path. Set COMPUTE_TYPE=float16 in Settings and restart."


def _is_int8ish(compute):
    """An int8 compute type, or "auto", which ctranslate2 can resolve to int8_float16 on such a card ("default" is left alone)."""
    c = str(compute).lower()
    return "int8" in c or c == "auto"


def cublas_int8_hint(exc, compute):
    """The plain fix line when `exc` is ctranslate2's cuBLAS failure and the compute type is an int8 one, else None.

    Newer cards (Blackwell) are listed by ctranslate2 as supporting int8, then die in the first matmul with a bare
    RuntimeError ("cuBLAS failed with status CUBLAS_STATUS_NOT_SUPPORTED"). There is no cheap way to ask up front, so the
    message is matched after the fact, the way Verbatim's pipeline/transcribe.py does (`"CUBLAS"` in the upper-cased message
    and `"int8"` in the compute type; MIT, (c) 2026 wastedpadre; the idea only, no code copied)."""
    if "CUBLAS" in str(exc).upper() and _is_int8ish(compute):
        return CUBLAS_INT8_HINT
    return None


def _run_status(video, sweep):
    """The generate loop's "Now running" line: this show, this episode. Only when gen_loop.sh drives the run (it passes
    --sweep-started-at); a hand-run generate.py leaves the status file alone. Never raises."""
    if sweep:
        common.heartbeat_main([f"alive_at={int(time.time())}"])  # the builder is alive: /healthz reads this
        common.run_status_main(
            ["gen", "generate", os.environ.get("SHOW_NAME", ""), os.path.splitext(os.path.basename(video))[0], sweep]
        )


HOSTED_RETRY_LIMIT = 3
HOSTED_RETRY_CRASH_SUFFIX = ".dubtitles.crash.json"


def _read_hosted_retry_record(stem):
    """The crash sidecar, which also holds the hosted retry count and its key."""
    try:
        with open(common.out_path(stem + HOSTED_RETRY_CRASH_SUFFIX), encoding="utf-8") as f:
            doc = json.load(f)
    except (OSError, ValueError):
        return None
    return doc if isinstance(doc, dict) else None


def _provider_model_label(provider):
    """The provider's model string, or '' when it has none."""
    value = getattr(provider, "model", None)
    return value.strip() if isinstance(value, str) and value.strip() else ""


def _registered_provider_model(provider_name):
    """Resolve a registered provider's model without needing WMODEL or a live request.

    Instances and classes are read directly from the registry, so a capped episode does
    not instantiate a provider just to check its retry key. A bare factory that does not
    expose ``model`` is instantiated only as a fallback."""
    registry = getattr(asr_provider, "_PROVIDERS", None)
    entry = registry.get(provider_name) if isinstance(registry, dict) else None
    if entry is None:
        return ""
    if isinstance(entry, asr_provider.ASRProvider):
        return _provider_model_label(entry)
    if isinstance(entry, type):
        return _provider_model_label(entry)
    model = _provider_model_label(entry)
    if model:
        return model
    try:
        resolved = asr_provider.create_provider(provider_name)
    except asr_provider.ASRProviderError:
        return ""
    return _provider_model_label(resolved)


def _hosted_provider_model(provider_name):
    model = ""
    provider = getattr(WMODEL, "provider", None)
    if isinstance(provider, asr_provider.ASRProvider):
        name = (getattr(provider, "name", "") or "").strip().lower()
        if not name or name == provider_name:
            model = _provider_model_label(provider)
    if not model:
        model = _registered_provider_model(provider_name)
    if provider_name == "gemini":
        try:
            import asr_gemini

            module_model = getattr(asr_gemini, "MODEL", "")
            if isinstance(module_model, str) and module_model.strip() and module_model.strip() != model:
                return f"{model}|{module_model.strip()}" if model else module_model.strip()
        except Exception:  # noqa: BLE001 - a provider import/attribute failure must not break failure recording
            pass
    return model


def _hosted_retry_key(video):
    """Identity of one hosted attempt: the video and the speech settings that produced it.

    A changed video or changed speech settings changes this key, so the failure count
    starts over instead of carrying a stale cap onto a new attempt."""
    try:
        provider_name = _provider_name()
    except asr_provider.ASRProviderError:
        return None
    if not provider_name:
        return None
    try:
        st = os.stat(video)
    except OSError:
        return None
    settings = {
        "provider": provider_name,
        "provider_model": _hosted_provider_model(provider_name),
        "model": MODEL,
        "initial_prompt": INITIAL_PROMPT,
        "audio_filter": AUDIO_FILTER,
        "whisper_audio_filter_env": os.environ.get("WHISPER_AUDIO_FILTER"),
        "compute_type": COMPUTE,
        "beam_size": os.environ.get("WHISPER_BEAM_SIZE", "7"),
        "api_key_env": os.environ.get("ASR_API_KEY_ENV", "").strip(),
    }
    identity = {"video_size": int(st.st_size), "video_mtime_ns": int(st.st_mtime_ns), "speech": settings}
    return hashlib.sha256(json.dumps(identity, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def _hosted_retry_count(record, key):
    if not isinstance(record, dict) or key is None or record.get("retry_key") != key:
        return 0
    count = record.get("consecutive_failures")
    if isinstance(count, bool) or not isinstance(count, int) or count < 0:
        return 0
    return count


def _hosted_retry_capped(stem, video):
    """True after HOSTED_RETRY_LIMIT billed failures of the same video and speech settings."""
    key = _hosted_retry_key(video)
    if key is None:
        return False
    return _hosted_retry_count(_read_hosted_retry_record(stem), key) >= HOSTED_RETRY_LIMIT


# Set on an exception raised after a billed hosted transcription committed its words: the
# episode would be re-billed on the next sweep, so the failure must count as a strike.
HOSTED_BILLED_COMMIT_ATTR = "_dubtitles_billed_commit"


def _result_billed(result, fallback=None):
    """Whether a transcription result reports a billed cost (a hosted request that ran).

    A positive cost is billed and an explicit 0.0 is not. A hosted result whose provider
    reported no cost (cost_usd=None) kept its estimated spend reservation, so it counts
    as billed too -- unless the episode fell back to local transcription (fallback set)."""
    cost = getattr(result, "cost_usd", None)
    if cost is None:
        if fallback is not None:
            return False
        try:
            return _provider_name() is not None
        except asr_provider.ASRProviderError:
            return False
    return isinstance(cost, (int, float)) and not isinstance(cost, bool) and math.isfinite(cost) and cost > 0


def _hosted_failure_billed(e):
    """Whether a hosted failure may have billed and therefore counts as a strike.

    The classification lives with the provider layer so the strike count and the spending
    reservation release make the same decision."""
    return asr_provider.failure_may_be_billed(e)


def _clear_hosted_retry_record(stem):
    """Drop the crash sidecar that holds the hosted retry count: the episode committed."""
    for crash_path in {common.out_path(stem + HOSTED_RETRY_CRASH_SUFFIX), out_for(stem + HOSTED_RETRY_CRASH_SUFFIX)}:
        try:
            os.remove(crash_path)
        except OSError:
            pass


def _bump_hosted_retry_state(stem, video, msg, *, increment):
    """The crash fields and dashboard detail for a hosted strike (or a preserved count).

    Deleting the crash record clears the count and lets the next sweep retry the
    episode, because the count and key live in that record."""
    key = _hosted_retry_key(video)
    if key is None:
        return {}, msg
    record = _read_hosted_retry_record(stem)
    count = _hosted_retry_count(record, key) + (1 if increment else 0)
    if count >= HOSTED_RETRY_LIMIT:
        detail = (
            f"Hosted speech failed {count} times in a row; paused until retried. "
            f"Delete {os.path.basename(stem)}{HOSTED_RETRY_CRASH_SUFFIX} to retry. Last error: {msg}"
        )
    else:
        detail = msg
    return {"consecutive_failures": count, "retry_key": key}, detail


def _record_hosted_empty_strike(stem, video):
    """Count a billed hosted transcription that produced no cues as a strike.

    Zero cues fails the text stage instead of shipping an empty subtitle, and the hosted
    request was billed: without a strike the next sweep re-sends and re-bills it forever."""
    msg = "hosted provider returned an empty transcript (no cues)"
    extra, detail = _bump_hosted_retry_state(stem, video, msg, increment=True)
    try:
        common.write_stage(stem, "transcribe", "backend-unreachable", detail)
    except (OSError, ValueError):
        pass
    try:
        doc = {"path": video, "exc_type": "EmptyTranscript", "msg": msg, "time": time.time()}
        doc.update(extra)
        common.write_json_atomic(out_for(stem + HOSTED_RETRY_CRASH_SUFFIX), doc)
    except OSError:
        pass


def _record_hosted_failure_retry_state(stem, video, e, msg):
    return _bump_hosted_retry_state(stem, video, msg, increment=_hosted_failure_billed(e))


def _record_episode_failure(video, e):
    """Non-GPU failure path shared by the single and batch loops: clear the in-flight
    marker so the next sweep retries the episode and persist the crash record and a
    failed transcribe stage record so the dashboard shows the episode and its reason.

    Hosted-provider failures also count billed strikes; after three the episode stays
    paused (with the reason naming the crash record to delete) until the user retries."""
    stem = os.path.splitext(video)[0]
    try:
        os.remove(stem + ".dubtitles.fail")
    except OSError:
        pass
    msg = str(e)
    extra = {}
    detail = msg
    stage_outcome = None
    if isinstance(e, asr_provider.ASRProviderError):
        try:
            hosted = _provider_name() is not None
        except asr_provider.ASRProviderError:
            hosted = False
        if hosted:
            extra, detail = _record_hosted_failure_retry_state(stem, video, e, msg)
            stage_outcome = "backend-unreachable"
    elif getattr(e, HOSTED_BILLED_COMMIT_ATTR, False):
        # A billed hosted transcription committed its words, then the text stage crashed;
        # the next sweep would re-bill the whole episode, so this counts as a strike.
        extra, detail = _bump_hosted_retry_state(stem, video, msg, increment=True)
        stage_outcome = "crashed"
    if stage_outcome is not None:
        try:
            common.write_stage(stem, "transcribe", stage_outcome, detail)
        except (OSError, ValueError):
            pass
    try:
        doc = {"path": video, "exc_type": type(e).__name__, "msg": msg, "time": time.time()}
        doc.update(extra)
        common.write_json_atomic(out_for(stem + HOSTED_RETRY_CRASH_SUFFIX), doc)
    except OSError:
        pass


def _cleanup_prepared(future):
    """Discard a prefetched batch's temp WAVs, whether it finished or never ran."""
    if future is None:
        return
    try:
        td, _results, ready = future.result()
    except BaseException:
        return
    for item in ready:
        restore_parked_sidecars(item[1], item[6] if len(item) > 6 else [])
    td.cleanup()


def _abort_batch_gpu_error(e, batch):
    """Mirror the single path's RuntimeError handling for a batch: the int8 cuBLAS hint
    exits as a configuration error (dropping the batch's markers so the retry is not
    blocked by a setting that is about to change), any other GPU error exits 3 so the
    relauncher rebuilds the context (markers of attempted episodes stay)."""
    hint = cublas_int8_hint(e, COMPUTE)
    if hint:
        for v in batch:
            try:
                os.remove(os.path.splitext(v)[0] + ".dubtitles.fail")
            except OSError:
                pass
        log("  " + hint)
        sys.exit(EXIT_GPU_CONFIG)
    log("  CUDA/GPU error (RuntimeError) -> exiting to rebuild a clean GPU context (show resumes on restart)")
    sys.exit(3)


def _batch_transcribe(videos, batch_size, sweep, words_totals=None):
    """The batched transcribe loop: slices ``transcribe_todo`` in order, prefetches the next
    batch's WAVs on one worker thread, and commits each episode before the next batch."""
    transcribed = 0
    totals = {"cards_written": 0, "dropped_hallucination": 0, "collapsed_runs": 0, "flagged": 0, "unknown_conf": 0}
    words = {} if words_totals is None else words_totals
    _BATCH_WORDS_STATS.clear()  # a video this run skips must not re-add an earlier run's counters
    batches = [videos[i : i + batch_size] for i in range(0, len(videos), batch_size)]
    # Read before the first prefetch: preflight parks a superseded words.json.
    routed = {v: _routed_words_stats(v) for v in videos}
    pool = concurrent.futures.ThreadPoolExecutor(max_workers=1)
    next_future = None
    try:
        next_future = pool.submit(_prepare_batch, batches[0])
        for bi, batch in enumerate(batches):
            if common.stop_requested():
                log("stop requested: not starting", os.path.basename(batch[0]))
                _cleanup_prepared(next_future)
                next_future = None
                break
            try:
                prepared = next_future.result()
            except Exception as e:
                next_future = None
                log("  ERROR", type(e).__name__, e)
                if isinstance(e, RuntimeError):
                    _abort_batch_gpu_error(e, batch)
                for v in batch:
                    _record_episode_failure(v, e)
                continue
            next_future = None
            if bi + 1 < len(batches) and not common.stop_requested():
                next_future = pool.submit(_prepare_batch, batches[bi + 1])
            td_prep, results_pre, ready_pre = prepared
            for v in batch:
                log("→", os.path.basename(v))
                _run_status(v, sweep)
                if v not in results_pre:  # checked now: process_batch adds every status to this dict
                    _add_words_totals(words, routed[v])
            if ready_pre:
                try:
                    _ensure_model_loaded()
                except BaseException:
                    for item in ready_pre:
                        restore_parked_sidecars(item[1], item[6] if len(item) > 6 else [])
                    td_prep.cleanup()
                    raise
            try:
                if ready_pre and not hasattr(WMODEL, "transcribe_batch"):
                    results = dict(results_pre)
                    try:
                        if hasattr(WMODEL, "transcribe"):
                            for item in ready_pre:
                                _transcribe_one_batch_item(item, results)
                        else:
                            # Cannot transcribe with the loaded model at all: fall back to the
                            # single-episode path, which uses a test seam or reports the failure,
                            # reusing the WAVs _prepare_batch already extracted (no second extraction).
                            prepared_by_video = {item[0]: item for item in ready_pre}
                            for v in batch:
                                if v in results:
                                    continue
                                item = prepared_by_video.get(v)
                                _LAST_WORDS_STATS.clear()
                                try:
                                    results[v] = process(v, prepared=item) if item is not None else process(v)
                                except (RuntimeError, asr_provider.ASRSpendLimitError):
                                    raise  # the handlers below exit 3 and 2
                                except Exception as e:
                                    log("  ERROR", type(e).__name__, e)
                                    _record_episode_failure(v, e)
                                    results[v] = "error"
                                finally:
                                    _BATCH_WORDS_STATS[v] = dict(_LAST_WORDS_STATS)
                    finally:
                        # Successes already dropped their parked files; failures and any
                        # unprocessed item get the previous working sidecars back.
                        for item in ready_pre:
                            if results.get(item[0]) != "ok":
                                restore_parked_sidecars(item[1], item[6] if len(item) > 6 else [])
                        td_prep.cleanup()
                else:
                    results = process_batch(batch, prepared=prepared)
            except asr_provider.ASRSpendLimitError as e:
                _cleanup_prepared(next_future)
                next_future = None
                for v in batch:
                    try:
                        os.remove(os.path.splitext(v)[0] + ".dubtitles.fail")
                    except OSError:
                        pass
                log(f"FATAL: {e}")
                sys.exit(2)
            except Exception as e:
                _cleanup_prepared(next_future)
                next_future = None
                log("  ERROR", type(e).__name__, e)
                if isinstance(e, RuntimeError):
                    _abort_batch_gpu_error(e, batch)
                for v in batch:
                    _record_episode_failure(v, e)
                continue
            for v in batch:
                status = results.get(v, "unknown")
                log("  ", status)
                if status == "ok":
                    transcribed += 1
                    stats = _BATCH_STATS.get(v, _LAST_STATS)
                    for k in totals:
                        totals[k] += stats.get(k, 0)
                _add_words_totals(words, _BATCH_WORDS_STATS.get(v, {}))
    finally:
        _cleanup_prepared(next_future)
        pool.shutdown(wait=True)
    return transcribed, totals


def main():
    global _ACTIVE_MODEL_LOADER
    args = sys.argv[1:]
    sweep = ""  # --sweep-started-at SECONDS: set by gen_loop.sh, which also owns the status file this run adds episodes to
    if "--sweep-started-at" in args:
        i = args.index("--sweep-started-at")
        sweep = args[i + 1] if i + 1 < len(args) else ""
        del args[i : i + 2]
    files = []
    if args and args[0] == "--root":
        for dp, dns, fs in os.walk(args[1]):
            dns[:] = [d for d in dns if d.lower() not in EXTRA_DIRS]  # prune extras dirs
            for fn in fs:
                if fn.lower().endswith(VIDEO_EXTS) and not SKIP_FILE_RE.search(fn):
                    files.append(os.path.join(dp, fn))
        only_re = os.environ.get("GENERATE_ONLY_RE", "")
        if only_re:
            files = filter_only_re(files, only_re)
        # Watch-order priority: process seasons >= a per-show start season first (the arc
        # the viewer is about to watch), then earlier ones. Absent config -> plain sort.
        files = ordering.order_files(files, ordering.read_start(os.environ.get("SHOW_NAME", "")))
    else:
        files = args
    try:
        provider_name = _provider_name()
    except asr_provider.ASRProviderError as e:
        log(f"FATAL: {e}")
        sys.exit(2)
    load_glossary()

    # Cheap pre-filter (stat only, no ffprobe/model): drop files already done so a perpetual
    # re-scan doesn't pay the ~40s model load when there's nothing new to transcribe.
    def needs_work(v):
        stem = os.path.splitext(v)[0]
        stamp = read_stamp(stem + STAMP_SUFFIX)
        if stamp_valid(stamp, v):
            common.clear_pending(stem)  # a valid stamp wins over any leftover marker
            return False  # muxed at the current version -> done
        if os.path.exists(stem + ".dubtitles.fail"):
            return False  # poison marker wins
        if _hosted_retry_capped(stem, v):
            return False  # three billed hosted failures -> wait until the crash record is deleted
        if _has_sidecar(stem, stamp) and common.pending_matches(stem, v):
            return False  # fresh work proven by its marker: merge_pass delivers it, not generate
        # Superseded output: its leftover sidecars are stale, so the checks below must not
        # read them as "done" -- process() discards them and re-transcribes.
        if superseded_stamp(stamp, v):
            return True
        if _has_sidecar(stem, stamp):
            # No matching stamp/marker for this sidecar: never treat it as done. A words/video
            # mismatch or an old marker forces a re-transcription of this one episode; usable
            # (or legacy) words replay; SKIP_IF_SRT=0 forces fresh; otherwise hold.
            if _marker_for_another_video(stem, v):
                return True
            if os.environ.get("SKIP_IF_SRT", "1") != "1":
                return True
            return _stored_words_state(stem) != "unusable"
        return True

    todo = [v for v in files if needs_work(v)]
    # Split what needs doing by TIER. needs_work() stays the gate (it also honours the
    # pending-sidecar and poison-marker skips); this only decides which queue the
    # survivors land in.
    transcribe_todo, text_todo = partition_todo(todo)
    _log_held_unverified(files)
    # Counted over EVERY file, not just todo: the question this answers is "how far
    # behind is the part of the library I am not watching", and that is invisible if it
    # only counts what is already queued.
    census = _staleness_census(files)
    batch_size = 1
    if _asr_backend() in AUDIOCPP_BACKENDS:
        acpp_path, acpp_source = _audiocpp_model_path()
        log(f"asr backend=audiocpp model={acpp_path} source={acpp_source}")
        try:
            batch_size = _batch_size()
        except ValueError as e:
            log(f"FATAL: {e}")
            sys.exit(2)
        batch_source = "env AUDIOCPP_BATCH_SIZE" if os.environ.get("AUDIOCPP_BATCH_SIZE", "").strip() else "default"
        log(f"asr batch size={batch_size} source={batch_source}")
    elif provider_name:
        log(f"asr backend={provider_name} model={_model_identity_value()} source=registered provider")
    log(
        f"model={_model_identity_value()} compute={COMPUTE} require_eng={os.environ.get('REQUIRE_ENG', '1')} "
        f"files={len(files)} todo={len(todo)} "
        f"transcribe={len(transcribe_todo)} text={len(text_todo)} "
        f"transcribe_stale={census['transcribe_stale']} text_stale={census['text_stale']}"
    )
    if not todo:
        log("nothing to transcribe (all done) — skipping model load")
        return
    # The model is loaded ONLY when something actually needs the decoder. A text-only
    # sweep otherwise paid a ~40s GPU model load to perform zero transcription, which
    # would have made the cheap tier quietly not cheap.
    provider = None
    setup_fallback = None
    prev_loader = _ACTIVE_MODEL_LOADER
    model_loaded = False

    def load_model_now():
        """Load the decoder (and hosted provider) the first time a file actually passes preflight.

        needs_work() is stat-only; a sub-only episode reaches preflight and returns
        no-eng-dub without ever needing the ~40s GPU model load or a hosted provider
        setup / sweep estimate. Deferring both to the first passing file keeps a sweep
        of such files from paying them every time."""
        nonlocal model_loaded, setup_fallback, provider
        if model_loaded:
            return
        model_loaded = True
        try:
            if provider_name and transcribe_todo and setup_fallback is None:
                try:
                    provider = asr_provider.create_provider(provider_name)
                    _log_asr_sweep_estimate(provider, transcribe_todo)
                except (asr_provider.ASRProviderError, spend_ledger.SpendLimitError) as e:
                    if _fallback_to_local_enabled():
                        setup_fallback = _fallback_info(provider_name, e)
                        log(
                            f"asr fallback: hosted provider {provider_name!r} failed during setup "
                            f"({type(e).__name__}: {e}); using local faster-whisper model={MODEL}"
                        )
                        provider = None
                    else:
                        log(f"FATAL: {e}")
                        sys.exit(2)
            if setup_fallback is not None:
                globals()["WMODEL"] = _FallbackLocalModel(_load_local_fallback_model(), setup_fallback)
            else:
                globals()["WMODEL"] = _load_model(provider) if provider is not None else _load_model()
        except asr_provider.ASRProviderError as e:
            if provider_name and _fallback_to_local_enabled() and setup_fallback is None:
                if isinstance(e, asr_provider.ASRWordTimestampsError):
                    _invalidate_provider_check_cache()
                setup_fallback = _fallback_info(provider_name, e)
                log(
                    f"asr fallback: hosted provider {provider_name!r} failed during setup "
                    f"({type(e).__name__}: {e}); using local faster-whisper model={MODEL}"
                )
                globals()["WMODEL"] = _FallbackLocalModel(_load_local_fallback_model(), setup_fallback)
            else:
                log(f"FATAL: {e}")
                sys.exit(2)

    if transcribe_todo and common.stop_requested():
        # the loops below break on their first check; do not pay the load for nothing
        log("stop requested: not loading the model")
        _ACTIVE_MODEL_LOADER = None
    elif transcribe_todo:
        globals()["WMODEL"] = None
        _ACTIVE_MODEL_LOADER = load_model_now
    else:
        _ACTIVE_MODEL_LOADER = None
        log("text-tier work only — skipping the model load")
    try:
        t0 = time.monotonic()  # V2 C1: per-show run summary
        transcribed = 0
        totals = {"cards_written": 0, "dropped_hallucination": 0, "collapsed_runs": 0, "flagged": 0, "unknown_conf": 0}
        words_totals = _empty_words_totals()
        # Text tier first: it is CPU-minutes per episode, so the cheap wins land before the
        # GPU queue starts consuming the night.
        for v in text_todo:
            if common.stop_requested():
                log("stop requested: not starting", os.path.basename(v))
                break
            log("→", os.path.basename(v), "(text)")
            _run_status(v, sweep)
            try:
                log("  ", process_text(v))
            except Exception as e:
                log("  ERROR", type(e).__name__, e)  # one bad sidecar must not abort the show
            finally:
                _add_words_totals(words_totals, _LAST_WORDS_STATS)
        supports_batch = hasattr(WMODEL, "transcribe_batch") if WMODEL is not None else _asr_backend() in AUDIOCPP_BACKENDS
        use_batch = batch_size > 1 and len(transcribe_todo) > 1 and supports_batch
        if use_batch:
            transcribed, totals = _batch_transcribe(transcribe_todo, batch_size, sweep, words_totals)
        else:
            for v in transcribe_todo:
                if common.stop_requested():
                    log("stop requested: not starting", os.path.basename(v))
                    break
                log("→", os.path.basename(v))
                _run_status(v, sweep)
                routed = _routed_words_stats(v)  # read before preflight can park words.json
                _ASR_STARTED.clear()
                _LAST_WORDS_STATS.clear()
                try:
                    status = process(v)  # one bad episode must not abort the show
                    log("  ", status)
                    if status == "ok":
                        transcribed += 1
                        for k in totals:
                            totals[k] += _LAST_STATS.get(k, 0)
                except Exception as e:
                    if isinstance(e, asr_provider.ASRSpendLimitError):
                        # The monthly limit is reached: stop the sweep so later cheaper
                        # episodes cannot still spend, remove the in-flight marker and do not
                        # record a failed episode or crash file.
                        try:
                            os.remove(os.path.splitext(v)[0] + ".dubtitles.fail")
                        except OSError:
                            pass
                        log(f"FATAL: {e}")
                        sys.exit(2)
                    if isinstance(e, asr_provider.ASRWordTimestampsError):
                        # A cached clip pass hid a provider that stopped returning timed words:
                        # drop the pass, record the billed strike for this episode and stop the
                        # show instead of re-billing episodes forever.
                        _invalidate_provider_check_cache()
                        _record_episode_failure(v, e)
                        log(f"FATAL: {e}")
                        sys.exit(2)
                    log("  ERROR", type(e).__name__, e)
                    # V2 C15: gate on the exception TYPE, not a substring match on "cuda" in the
                    # message/stacktrace. faster-whisper/ctranslate2 raise RuntimeError for real
                    # GPU errors (OOM, device ordinal, cuBLAS) -- the old `"cuda" in str(e).lower()`
                    # check also fired on a plain ValueError/ZeroDivisionError that merely mentions
                    # "cuda" somewhere in its text, which would falsely poison (and exit-3) on a bug
                    # that has nothing to do with the GPU context.
                    if isinstance(e, RuntimeError):
                        # A CUDA OOM/device error poisons the context — every later file would also
                        # fail and get falsely marked. Exit so the loop relauncher restarts with a
                        # fresh context; the OOM'd file keeps its .fail (skipped on resume), the rest
                        # transcribe cleanly. (Usually means another process grabbed the GPU.)
                        hint = cublas_int8_hint(e, COMPUTE)
                        if hint:
                            # Not the episode's fault, and every restart would fail the same way: drop
                            # its .fail marker so it is tried again once COMPUTE_TYPE is fixed, say how
                            # to fix it, and exit as a configuration error (the loop stops).
                            try:
                                os.remove(os.path.splitext(v)[0] + ".dubtitles.fail")
                            except OSError:
                                pass
                            log("  " + hint)
                            sys.exit(EXIT_GPU_CONFIG)
                        log("  CUDA/GPU error (RuntimeError) -> exiting to rebuild a clean GPU context (show resumes on restart)")
                        sys.exit(3)
                    # Non-RuntimeError: NOT a GPU error -> don't poison the episode. Clear the .fail
                    # marker so the next sweep retries it, and persist a small JSON record of what
                    # happened (V2 C15's retry log) for later triage.
                    _record_episode_failure(v, e)
                finally:
                    if _ASR_STARTED:  # a skipped or unextractable episode was never transcribed
                        _add_words_totals(words_totals, routed)
                    _add_words_totals(words_totals, _LAST_WORDS_STATS)
        # V2 C1: per-show run summary (glossaries/<show>.lastrun.json) -- one file per --root
        # invocation, since SHOW_NAME/GLOSSARY_FILE are per-run env (see load_glossary()).
        show = os.environ.get("SHOW_NAME", "") or GLOSS.get("show", "") or "unknown_show"
        lastrun = build_lastrun(show, round(time.monotonic() - t0, 1), len(todo), transcribed, totals, census, words_totals)
        try:
            os.makedirs(GLOSS_DIR, exist_ok=True)
            common.write_json_atomic(os.path.join(GLOSS_DIR, show + ".lastrun.json"), lastrun, indent=2)
        except OSError as e:
            log("  lastrun.json write failed:", e)
    finally:
        _ACTIVE_MODEL_LOADER = prev_loader


if __name__ == "__main__":
    main()
