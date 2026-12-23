#!/usr/bin/env python3
"""A/B whisper large-v3-turbo against NeMo parakeet/canary, Qwen3-ASR and Cohere Transcribe 2
on the SAME episodes.

Why this exists
---------------
Every candidate that beats large-v3-turbo on the Open ASR Leaderboard (parakeet v3,
canary-1b-v2, canary-qwen, Qwen3-ASR) lives in NVIDIA NeMo or Alibaba's qwen_asr
package, not faster-whisper/CTranslate2 -- so ``tools/model_bakeoff.py`` cannot judge
them: it speaks CT2 only. This tool loads all three stacks side by side and scores them
by the pipeline's own standard (same judge rules as model_bakeoff), on the pipeline's
own audio path: ``eng_audio_index`` and ``extract_wav`` below are command-for-command
copies of ``generate.eng_audio_index`` / ``generate.extract_wav`` (a test compares the
argv), kept here because importing ``generate`` pulls in faster_whisper, and a
non-whisper venv (the Cohere one: transformers>=5.27) must run without it.

Design constraints, inherited from model_bakeoff.py
---------------------------------------------------
* Models are loaded STRICTLY SEQUENTIALLY with a full offload between them -- the second
  entrant gets the whole card. VRAM is recorded before/after each load and per episode,
  which is what makes "it was fully offloaded" an observation rather than an assumption.
* A failed load IS the result for that entrant, not an error to retry: a smaller batch or
  compute type is a different model than the one being judged. Per-episode failures
  (no dub track, extraction error) are recorded on that episode and the entrant keeps
  going, so one bad mkv does not throw away an expensive model load.
* No reference transcript exists for dub audio, so this is a direct A/B, not a score
  against a labelled set. The pipeline's own judge -- blocklist hits, nsp/logprob where
  the stack provides them -- is applied to BOTH models, so the two are judged by the same
  bar the production gate uses.
* The report-shaping half (WER math, verdicts, defensive parsers) imports NO
  faster_whisper, NO nemo, NO qwen_asr and NO transformers, so it stays importable and
  testable on a machine with no CUDA stack. GPU libs are imported lazily, inside the
  functions that need them, and ``generate`` is imported only when a whisper entrant runs.

The precision mismatch this cannot paper over
-----------------------------------------------
Production whisper runs int8 (``generate.py``'s default ``COMPUTE_TYPE`` -- chosen
specifically because it is Pascal-friendly and fits 6GB). Neither NeMo nor qwen_asr has
an equivalent: no ``compute_type`` flag, and no supported quantized inference path for
either -- getting int8 out of a NeMo model needs a separate TensorRT Model Optimizer PTQ
export, not a flag on ``transcribe()`` (the standard ``torch.quantization`` route is a
known-broken compatibility dead end against these architectures); qwen_asr has no such
export path documented at all. So every NeMo/Qwen entrant here runs fp16, the best
available without a multi-day export pipeline, while whisper entrants can run at
whatever ``--compute-type`` is asked for. A report mixing "large-v3-turbo (int8)"
against "nvidia/parakeet... (fp16)" or "Qwen/Qwen3-ASR... (fp16)" is comparing two
different precision floors, not just two models -- read VRAM numbers with that in mind,
not as apples-to-apples. The report's "model" label always carries the precision (see
run_entrant) so this is visible in the data, not just in this docstring.

Usage:
  python3 tools/asr_bakeoff.py /path/to/ep1.mkv /path/to/ep2.mkv \
      --models large-v3-turbo,nvidia/parakeet-tdt-0.6b-v3,Qwen/Qwen3-ASR-1.7B \
      --out asr_bakeoff.json

  python3 tools/asr_bakeoff.py --report-only --out asr_bakeoff.json   # re-print a saved run

  # merge reports written by different venvs; agreement is recomputed across all of them
  python3 tools/asr_bakeoff.py --report-only --out whisper.json --out cohere.json
"""

from __future__ import annotations

import argparse
import gc
import json
import os
import re
import statistics
import subprocess
import sys
import tempfile
import time
import unicodedata
from urllib.error import URLError

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import hallucination  # noqa: E402
import reflow  # noqa: E402

# generate is imported LAZILY inside the functions that transcribe: it pulls in
# faster_whisper at module scope, and the report-shaping half of this tool must stay
# importable (and testable) on a machine with no CUDA stack. Same fencepost as
# tools/model_bakeoff.py and tools/timing_compare.py.


# The same judge thresholds model_bakeoff.py carries, kept here rather than re-adding
# them to hallucination.py (ADR 0002 removed the nsp/logprob rules from the gate; this
# tool measures whether a candidate decoder would have fired them -- exactly the
# measurement that justified the deletion, and the one to repeat per future decoder).
HIST_NSP_DROP = 0.95
HIST_LP_DROP = -2.0
HIST_NSP_FLAG = 0.5

# Turbo's known nsp collapse: verified across two CT2 conversions in the VAD design
# (§5.3, and model_bakeoff's docstring). Used as the nsp_alive_frac floor here too.
NSP_ALIVE_FLOOR = 1e-6


# ----------------------------------------------------------------------------- utils


def vram_used_mib() -> int | None:
    """Currently used VRAM, or None where nvidia-smi is unavailable (dev machines)."""
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=15,
        )
        return int(out.stdout.strip().split("\n")[0])
    except Exception:
        return None


# Distribution names version-read for the report's env block (issue #124): what the
# 09-04 reports never said, so homelab re-runs could not confirm they matched.
ENV_PACKAGES = (
    "torch",
    "torchaudio",
    "transformers",
    "crisperwhisper",
    "nemo_toolkit",
    "qwen-asr",
    "faster-whisper",
    "ctranslate2",
    "demucs",
    "pysubs2",
    "jellyfish",
    "numpy",
)

NVIDIA_SMI_TIMEOUT_S = 10  # the env probe must stay a probe, never a hang


def _nvidia_smi_gpu() -> dict | None:
    """The first GPU (name, VRAM, driver) from nvidia-smi, or None where it is missing, slow or unreadable."""
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader"],
            capture_output=True,
            text=True,
            timeout=NVIDIA_SMI_TIMEOUT_S,
        )
        name, mem, driver = [p.strip() for p in out.stdout.strip().splitlines()[0].split(",")]
        return {"name": name, "memory_total": mem, "driver_version": driver}
    except Exception as e:  # absent binary, timeout, or an unreadable row: logged, never fatal
        print(f"environment_record: nvidia-smi unavailable ({type(e).__name__}), gpu=null", flush=True)
        return None


def environment_record() -> dict:
    """The run's own environment for the report's ``env`` block: python, OS, one package
    version per venv entrant (``"not installed"`` where it is absent), CUDA, and GPU.

    Never imports torch: ``cuda`` reads ``torch.version.cuda`` only when an entrant
    already imported it, and is None otherwise. Records no environment variables,
    hostnames, usernames or paths -- only versions and device names."""
    import importlib.metadata
    import platform

    gpu = _nvidia_smi_gpu()
    torch_mod = sys.modules.get("torch")
    if torch_mod is None:
        cuda = None
    else:
        # torch exposes no driver version (no torch.cuda.get_driver_version), so the
        # driver is the nvidia-smi one, or null where nvidia-smi is unavailable.
        cuda = {
            "runtime": getattr(getattr(torch_mod, "version", None), "cuda", None),
            "driver": gpu["driver_version"] if gpu is not None else None,
        }

    packages = {}
    for dist in ENV_PACKAGES:
        try:
            packages[dist] = importlib.metadata.version(dist)
        except Exception:
            packages[dist] = "not installed"
    return {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "packages": packages,
        "cuda": cuda,
        "gpu": gpu,
    }


def env_mismatch_line(envs: list) -> str | None:
    """One line naming every package whose version differs across merged reports, else None.

    Same version everywhere is agreement, not news; reports without an env block
    (written before #124) are skipped, not counted as a mismatch."""
    versions: dict[str, set[str]] = {}
    for env in envs:
        if isinstance(env, dict):
            for pkg, ver in (env.get("packages") or {}).items():
                versions.setdefault(pkg, set()).add(str(ver))
    parts = [f"{pkg} ({' vs '.join(sorted(v))})" for pkg, v in sorted(versions.items()) if len(v) > 1]
    return f"ENV MISMATCH across merged reports: {'; '.join(parts)}" if parts else None


def env_summary_lines(envs: list, names: list[str]) -> list[str]:
    """One short line per merged input: file name, python, torch, GPU, and the
    non-torch packages whose version differs from the first input's env.

    Reports written before #124 carry no env (None): named, not counted as a
    mismatch. The full envs stay in the merged dict; this is only the CLI view."""
    base_pkgs: dict = {}
    for env in envs:
        if isinstance(env, dict):
            base_pkgs = env.get("packages") or {}
            break
    lines = []
    for name, env in zip(names, envs, strict=False):
        if not isinstance(env, dict):
            lines.append(f"{name}: no env record")
            continue
        pkgs = env.get("packages") or {}
        gpu = env.get("gpu") or {}
        gpu_name = gpu.get("name") if isinstance(gpu, dict) else None
        diffs = sorted(f"{pkg}={pkgs[pkg]}" for pkg in pkgs if pkg != "torch" and str(pkgs[pkg]) != str(base_pkgs.get(pkg)))
        line = f"{name}: python {env.get('python', '?')}, torch {pkgs.get('torch', '?')}, gpu {gpu_name or 'none'}"
        if diffs:
            line += f", differs: {', '.join(diffs)}"
        lines.append(line)
    return lines


FATAL_CUDA_MARKERS = (
    "illegal memory access",
    "cudaerrorillegaladdress",
    "device-side assert",
    "cudaerrorassert",
    "cublas_status_execution_failed",
    "cudnn_status_execution_failed",
    "cudaerrorlaunchfailure",
    "cudaerrorillegalinstruction",
    "cudaerroraddressing",
    "cudaerrormisalignedaddress",
    "misaligned address",
    "unspecified launch failure",
    "acceleratorerror",
)


def is_fatal_cuda_error(exc: BaseException) -> bool:
    """True when ``exc`` is a sticky CUDA failure: after one, the process's CUDA context is unusable, so no further GPU
    entrant can run here. Matches the marker strings in FATAL_CUDA_MARKERS (case-insensitive) against the exception type
    name and message, walking the cause/context chain."""
    markers = FATAL_CUDA_MARKERS
    seen: set[int] = set()
    cur: BaseException | None = exc
    while cur is not None and id(cur) not in seen:
        seen.add(id(cur))
        text = f"{type(cur).__name__}: {cur}".lower()
        if any(m in text for m in markers):
            return True
        cur = cur.__cause__ or cur.__context__
    return False


class FatalCudaError(RuntimeError):
    """A sticky CUDA failure, carrying the partially completed run for the per-entrant report."""

    def __init__(self, cause: BaseException, run: object):
        super().__init__(f"{type(cause).__name__}: {cause}")
        self.cause = cause
        self.run = run


def _reraise_if_fatal_cuda(exc: BaseException, run: object) -> None:
    if isinstance(exc, FatalCudaError):
        raise exc  # already wrapped by an inner catch: re-raise unchanged, never double-wrap
    if is_fatal_cuda_error(exc):
        raise FatalCudaError(exc, run) from exc


# ------------------------------------------------------------------- shared shaping


def strip_scoring_tags(text: str) -> str:
    """Remove the balanced ``<|...|>``, ``[...]`` and ``(...)`` tag spans from ``text``.

    Also removes CrisperWhisper's prompt markers (``<htx>``, ``<ehtx>``, ``<vtx>``,
    ``<evtx>``, ``<ctx>``, ``<ectx>``, ``<sot>``, ``<eot>``) so those never score as
    words. Shared by WER normalisation and the Fish entrant's word parsing so a speaker
    marker or audio-event cue is never scored as a word; only balanced spans are
    stripped, so an unbalanced opener keeps the words after it."""
    text = re.sub(r"<\|[^|]*\|>", " ", text)
    text = re.sub(r"</?(?:htx|ehtx|vtx|evtx|ctx|ectx|sot|eot)>", " ", text)
    text = re.sub(r"\[[^\]]*\]", " ", text)
    text = re.sub(r"\([^)]*\)", " ", text)
    return text


def normalise_words(text: str) -> list[str]:
    """Lowercase, strip punctuation, keep numeral-containing tokens ("2.5").

    Speaker and sound-cue spans (``<|...|>``, ``[...]``, ``(...)``) are removed
    before tokenising, so tags api entrants emit never count as insertions; only
    balanced spans are stripped, so an unbalanced opener keeps the words after it.
    The same normalisation every published WER number applies (leaderboards strip
    punctuation and case), so this tool's WERs are comparable to the leaderboard's."""
    text = strip_scoring_tags(text)
    return re.findall(r"[a-z0-9']+", text.lower(), flags=re.ASCII)


def edit_distance(a: list[str], b: list[str]) -> int:
    """Word-level edit distance -- the edit count WER is defined over.

    difflib's block-matching, not a Levenshtein DP: a full 24-min episode's word list
    is thousands of tokens, and cross_wer joins a whole episode SET (a movie included
    pushed one entrant past 19,000 words) -- an O(n*m) pure-Python DP over that is
    ~350M cells, a multi-minute hang per pair, times 6 pairs for 4 entrants. difflib's
    matcher is C-accelerated and near-linear in practice; verified against this file's
    hand-checked cases below, it matches exact Levenshtein on every one of them, but is
    not guaranteed identical on arbitrary realignments -- an approximation, not the
    definition, which is the right trade for an agreement SIGNAL over exact distance."""
    import difflib

    dist = 0
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag != "equal":
            dist += max(i2 - i1, j2 - j1)
    return dist


def wer(ref: str, hyp: str) -> float | None:
    """Word error rate between a reference and a hypothesis, or None for empty refs."""
    r, h = normalise_words(ref), normalise_words(hyp)
    if not r:
        return None
    return edit_distance(r, h) / len(r)


def load_srt_reference(srt_path: str) -> str:
    """A cue-track's spoken text, joined into one string -- for real WER, not agreement.

    Most dub audio has no ground truth (see cross_wer), but an SRT sometimes IS one: a
    track mislabelled "SDH" that is actually the professional dub script rather than
    sound-only captions. SDH mixes real dialogue with bracketed sound cues
    ("[dramatic music plays]") and speaker tags ("[narrator] text") -- bracket content
    is stripped from every cue (dropping cue-level, not the whole file: a cue that is
    pure sound-effect vanishes, one with a speaker tag keeps its dialogue)."""
    import pysubs2

    lines = []
    for ev in pysubs2.load(srt_path):
        t = re.sub(r"\[[^\]]*\]", "", ev.plaintext).strip()
        if t:
            lines.append(t)
    return " ".join(lines)


def cross_wer(a_texts: list[str], b_texts: list[str]) -> float | None:
    """WER of one model's transcript against the other's, joined over the episode set.

    A "reference" does not exist for dub audio; the honest substitute is agreement --
    the WER of model B read against model A on the same audio. Low means the two stacks
    heard the same thing. Pairs with the per-entrant blocklist/nsp judge below: agreement
    tells you they match each other, the judge tells you whether what they agree on is
    sane. Only meaningful when BOTH entrants transcribed the same episode set without
    per-episode errors; the caller passes ``agreement_eligible`` accordingly."""
    if not a_texts or not b_texts:
        return None
    return wer(" ".join(a_texts), " ".join(b_texts))


def _good_episodes(entry: dict) -> list[dict]:
    return [ep for ep in entry["episodes"] if "error" not in ep]


def _agreement_texts(a: dict, b: dict) -> tuple[list[str], list[str]] | None:
    """The two entrants' transcripts, paired episode by episode, or None when they cannot be paired safely.

    Joined per episode BY NAME (in sorted name order for both), never in run order: across a merge the two reports come from
    separate command lines, so the same episodes can sit in a different order, and joining each side's texts as run would
    line up different episodes and give a wrong WER. A report whose episodes lack their own text (hand-made, or written by
    an older version) is joined in run order only when both sides list the episodes in the same order; otherwise there is
    nothing safe to compare and the answer is None."""
    a_eps, b_eps = _good_episodes(a), _good_episodes(b)
    a_names, b_names = [ep["episode"] for ep in a_eps], [ep["episode"] for ep in b_eps]
    if not a_names or set(a_names) != set(b_names):
        return None
    if all("text" in ep for ep in a_eps + b_eps) and len(set(a_names)) == len(a_names) and len(set(b_names)) == len(b_names):
        a_by, b_by = {ep["episode"]: ep["text"] for ep in a_eps}, {ep["episode"]: ep["text"] for ep in b_eps}
        names = sorted(a_by)
        return (
            [crisper_scoring_text(a, a_by[n]) for n in names],
            [crisper_scoring_text(b, b_by[n]) for n in names],
        )
    if a_names == b_names:
        return (
            [crisper_scoring_text(a, t) for t in a["texts"]],
            [crisper_scoring_text(b, t) for t in b["texts"]],
        )
    return None


def pairwise_agreement(entries: list[dict]) -> dict:
    """Agreement WER for every pair of entrants that loaded and share an episode set.

    With N entrants (this tool now routes 4: turbo, large-v3, parakeet, canary) a single
    "agreement_wer" scalar can only describe one pair; a doc comparing them all needs
    every pair, keyed "model-a|model-b" so each cell in a results table has a source."""
    oks = [e for e in entries if e.get("verdict") == "ok"]
    out: dict[str, float | None] = {}
    for i, a in enumerate(oks):
        for b in oks[i + 1 :]:
            key = f"{a['model']}|{b['model']}"
            pair = _agreement_texts(a, b)
            out[key] = cross_wer(*pair) if pair else None
    return out


def summarise(nsps: list[float], lps: list[float], texts: list[str]) -> dict:
    """Collapse one model's per-segment output into the numbers the decision needs.

    Same contract as model_bakeoff.summarise -- and nsp_alive_frac is the whole point
    there: the fraction of segments whose no_speech_prob clears the floor a collapsed
    decoder can never clear. Parakeet/canary expose no nsp/logprob at all (CTC/transducer
    decoders), so for NeMo entrants the acoustic-confidence half of this judge is empty
    and only blocklist hits remain."""
    blocklist_hits = sum(1 for t in texts if hallucination.BLOCKLIST.search(t))
    both = sum(1 for nsp, lp in zip(nsps, lps, strict=False) if nsp > HIST_NSP_DROP and lp < HIST_LP_DROP)
    silence = sum(1 for n in nsps if n > HIST_NSP_FLAG)

    def median(v: list[float]) -> float | None:
        return round(statistics.median(v), 6) if v else None

    def p05(v: list[float]) -> float | None:
        if not v:
            return None
        return round(statistics.quantiles(v, n=100)[4], 6) if len(v) > 1 else round(v[0], 6)

    return {
        "music_rule_would_fire": both,
        "maybe_silence_would_fire": silence,
        "segments": len(texts),
        "nsp_min": round(min(nsps), 12) if nsps else None,
        "nsp_median": median(nsps),
        "nsp_max": round(max(nsps), 6) if nsps else None,
        "nsp_alive_frac": round(sum(1 for n in nsps if n > NSP_ALIVE_FLOOR) / len(nsps), 4) if nsps else None,
        "nsp_over_0_5": sum(1 for n in nsps if n > 0.5),
        "nsp_over_0_95": sum(1 for n in nsps if n > 0.95),
        "logprob_median": median(lps),
        "logprob_p05": p05(lps),
        "blocklist_hits": blocklist_hits,
    }


# --------------------------------------------------------------- results containers


class WhisperRun:
    """Result record for one faster-whisper entrant.

    ``segments`` is the raw per-segment list (the judge's input shape, with the
    no_speech_prob / avg_logprob parakeet-and-friends do not produce); ``words`` is the
    flat word list, the shape production's reflow consumes."""

    family = "faster-whisper"

    def __init__(self, name: str):
        self.name = name
        self.segments: list[dict] = []  # {start, end, text, no_speech_prob, avg_logprob}
        self.words: list[dict] = []  # {text, start, end, prob}
        self.episodes: list[dict] = []  # {episode, wall_s} or {episode, error}
        self.peak_vram_mib: int | None = None
        self.load_s: float | None = None
        self.error: str | None = None  # load failure only; episode errors live in episodes

    @property
    def ok(self) -> bool:
        return self.error is None

    def texts(self) -> list[str]:
        return [s["text"] for s in self.segments]

    def clean_episodes(self) -> list[dict]:
        return [e for e in self.episodes if "error" not in e]


class NemoRun:
    """Result record for one NeMo entrant.

    NeMo returns Hypothesis objects whose shape moves between versions (single, list, or
    a (hypotheses, alignment) tuple; word- or token-level ``timestamp`` dicts), so
    parse_transcript() accepts whatever arrives and records what it got. Parakeet TDT
    emits word timestamps natively; canary models may need their decoding strategy
    restored on load before timestamps appear."""

    family = "nemo"

    def __init__(self, name: str):
        self.name = name
        self.words: list[dict] = []  # {text, start, end} -- empty when no timestamps
        self.segments: list[dict] = []  # text-only; NeMo gives no per-segment confidences
        self.episodes: list[dict] = []
        self.has_timestamps: bool = False
        self.peak_vram_mib: int | None = None
        self.load_s: float | None = None
        self.error: str | None = None

    @property
    def ok(self) -> bool:
        return self.error is None

    def texts(self) -> list[str]:
        return [s["text"] for s in self.segments]

    def clean_episodes(self) -> list[dict]:
        return [e for e in self.episodes if "error" not in e]


def parse_transcript(raw: object) -> tuple[list[str], list[dict]]:
    """One NeMo transcribe() return -> ([segment texts], [word dicts with start/end]).

    Defensive on purpose: NeMo's return type moves between versions, so accept any of
    the observed shapes and degrade gracefully. Timestamps land in the word list only
    when the model actually produced them; a shape this tool does not know yields an
    empty result that the run records as an explicit finding, not a guess."""

    def flatten(x: object) -> list[object]:
        # Unwrap (hypotheses, alignment) tuples and nested per-file lists down to a
        # flat sequence of hypothesis-like objects.
        if isinstance(x, tuple) and len(x) == 2 and isinstance(x[0], (list, tuple)):
            return flatten(x[0])
        if isinstance(x, (list, tuple)):
            out: list[object] = []
            for item in x:
                out.extend(flatten(item))
            return out
        return [x]

    def take_text(hyp: object) -> str:
        t = getattr(hyp, "text", None)
        return t.strip() if isinstance(t, str) else ""

    def take_words(hyp: object) -> list:
        ts = getattr(hyp, "timestamp", None)
        if not isinstance(ts, dict):
            return []
        for key in ("word", "token", "segment"):
            segs = ts.get(key)
            if isinstance(segs, list) and segs:
                return segs
        return []

    texts: list[str] = []
    words: list[dict] = []
    for h in flatten(raw):
        txt = take_text(h)
        if txt:
            texts.append(txt)
        for w in take_words(h):
            get = w.get if isinstance(w, dict) else (lambda k, _w=w: getattr(_w, k, None))
            # token-level timestamp entries carry the text under "token"; word-level
            # under "word". A missing text key yields None and the entry is dropped.
            wt = get("word") or get("token")
            start, end = get("start"), get("end")
            if wt and start is not None and end is not None:
                words.append({"text": str(wt), "start": float(start), "end": float(end)})

    if words:
        words.sort(key=lambda d: (d["start"], d["end"]))
    return texts, words


def segment_from_words(words: list[dict], max_gap: float = 2.0) -> list[dict]:
    """Group a flat word list into pseudo-segments split on implausible gaps.

    Only relevant if a NeMo entrant yields words but no usable per-hypothesis text
    chunks: the blocklist rule consumes per-card text, and a 24-minute wall of one
    string is a worse blocklist target than sentence-ish chunks. 2.0s matches the gap
    reflow treats as implausible within an utterance."""
    segments: list[dict] = []
    cur: list[dict] = []
    for w in words:
        if cur and w["start"] - cur[-1]["end"] > max_gap:
            segments.append({"text": " ".join(x["text"] for x in cur), "start": cur[0]["start"], "end": cur[-1]["end"]})
            cur = []
        cur.append(w)
    if cur:
        segments.append({"text": " ".join(x["text"] for x in cur), "start": cur[0]["start"], "end": cur[-1]["end"]})
    return segments


# ------------------------------------------------------------------- transcribers

# NeMo's transcribe() runs full (non-windowed) self-attention over the WHOLE clip in
# one pass -- unlike faster-whisper, which windows internally. On a 6GB Pascal card
# even a single 24-minute episode OOMs (observed: a ~2GB single allocation fails with
# under 2GB free after the model's own weights+activations). Chunking bounds peak VRAM
# to one chunk's worth regardless of episode/movie length, at the cost of losing any
# cross-chunk context the decoder might have used (irrelevant here: these are direct
# ASR entrants, not judged on continuity, and faster-whisper's own condition_on_previous
# _text is already off for the same reason -- see generate.py).
NEMO_CHUNK_S = 300.0

# Canary (EncDecMultiTaskModel) is a different decoder family from parakeet (RNNT/TDT):
# it generates autoregressively up to a fixed token budget (~512 tokens) per transcribe()
# call, not a streaming decode. A 300s chunk of dense dialogue needs well over that many
# tokens -- observed as repetition-collapse ("itsssss...", "It's awesome." x40), not a
# clean truncation, which is the classic failure mode of an AED decoder run past its
# generation-length cap. NeMo's own chunked-inference script for canary defaults to
# chunk_len_in_secs=40.0; matching that here instead of NEMO_CHUNK_S is the fix, not a
# guess -- https://github.com/NVIDIA-NeMo/NeMo/blob/main/examples/asr/
# asr_chunked_inference/aed/speech_to_text_aed_chunked_infer.py
NEMO_CANARY_CHUNK_S = 40.0


def _quietest_cut_frame(
    src, *, search_start: int, search_end: int, rate: int, channels: int, sampwidth: int, gap_s: float
) -> int:
    """The centre of the quietest ``gap_s`` window in [search_start, search_end), as an absolute frame index."""
    import array

    if search_end <= search_start or sampwidth != 2:
        return search_end
    src.setpos(search_start)
    raw = src.readframes(search_end - search_start)
    vals = array.array("h")
    vals.frombytes(raw)
    if sys.byteorder == "big":
        vals.byteswap()
    if channels > 1:
        vals = array.array("h", vals[0::channels])
    gap_frames = max(1, int(round(gap_s * rate)))
    step_frames = max(1, int(round(0.05 * rate)))
    if len(vals) <= gap_frames or len(vals) < step_frames:
        return search_end
    n_blocks = len(vals) // step_frames
    energies = []
    for i in range(n_blocks):
        block = vals[i * step_frames : (i + 1) * step_frames]
        energies.append(sum(x * x for x in block))
    gap_blocks = max(1, int(round(gap_frames / step_frames)))
    if len(energies) < gap_blocks:
        return search_end
    window = sum(energies[:gap_blocks])
    best, best_i = window, 0
    for i in range(1, len(energies) - gap_blocks + 1):
        window += energies[i + gap_blocks - 1] - energies[i - 1]
        if window < best:
            best, best_i = window, i
    cut = search_start + best_i * step_frames + gap_frames // 2
    return max(search_start, min(search_end, cut))


def _silence_chunk_wav(wav_path: str, chunk_s: float, out_dir: str, min_s: float, gap_s: float) -> list[tuple[float, str]]:
    """Split a wav at the quietest gap in each [min_s, chunk_s] window (chunk_s is the maximum)."""
    import wave

    chunks: list[tuple[float, str]] = []
    with wave.open(wav_path, "rb") as src:
        rate, channels, sampwidth, nframes = (
            src.getframerate(),
            src.getnchannels(),
            src.getsampwidth(),
            src.getnframes(),
        )
        max_frames = max(1, int(round(chunk_s * rate)))
        min_frames = max(0, int(round(min_s * rate)))
        if min_frames >= max_frames:
            min_frames = int(max_frames * 0.8)
        start, i = 0, 0
        while start < nframes:
            if nframes - start <= max_frames:
                end = nframes
            else:
                search_start, search_end = start + min_frames, start + max_frames
                end = _quietest_cut_frame(
                    src,
                    search_start=search_start,
                    search_end=search_end,
                    rate=rate,
                    channels=channels,
                    sampwidth=sampwidth,
                    gap_s=gap_s,
                )
                if end <= start:
                    end = min(nframes, start + max_frames)
            src.setpos(start)
            frames = src.readframes(end - start)
            out_path = os.path.join(out_dir, f"chunk_{i:03d}.wav")
            with wave.open(out_path, "wb") as dst:
                dst.setnchannels(channels)
                dst.setsampwidth(sampwidth)
                dst.setframerate(rate)
                dst.writeframes(frames)
            chunks.append((start / rate, out_path))
            start, i = end, i + 1
    return chunks


def _chunk_end_s(offset: float, chunk_path: str) -> float:
    """The chunk's end on the episode timeline: its start offset plus the number of frames in the chunk wav."""
    import wave

    with wave.open(chunk_path, "rb") as w:
        return offset + w.getnframes() / w.getframerate()


def chunk_wav(
    wav_path: str, chunk_s: float, out_dir: str, *, min_s: float | None = None, gap_s: float = 0.5
) -> list[tuple[float, str]]:
    """Split a wav into pieces, returning (offset_s, chunk_path) pairs.

    Without ``min_s`` this is the fixed-length split: every chunk is ``chunk_s`` seconds except the last. With ``min_s``
    it is the shared silence-cut mode: each chunk is cut at the centre of the quietest ``gap_s`` window inside
    [``min_s``, ``chunk_s``] (the maximum), which catches a quiet eyecatch instead of slicing mid-dialogue.

    stdlib ``wave``, not ffmpeg: the input is always this pipeline's own 16k mono PCM
    extraction, so a chunk is a frame-range copy that needs no decoder and no subprocess.
    That also retires an ffmpeg trap this function was first written around -- with
    ``-c copy``, input seeking (``-ss`` before ``-i``) silently produced a 0-byte file with
    rc=0 at every offset tried, so the arguments had to be ordered for output seeking."""
    if min_s is not None:
        return _silence_chunk_wav(wav_path, chunk_s, out_dir, min_s, gap_s)
    import wave

    chunks: list[tuple[float, str]] = []
    with wave.open(wav_path, "rb") as src:
        rate = src.getframerate()
        per_chunk = max(1, int(round(chunk_s * rate)))
        i = 0
        while True:
            frames = src.readframes(per_chunk)
            if not frames:
                break
            out_path = os.path.join(out_dir, f"chunk_{i:03d}.wav")
            with wave.open(out_path, "wb") as dst:
                dst.setnchannels(src.getnchannels())
                dst.setsampwidth(src.getsampwidth())
                dst.setframerate(rate)
                dst.writeframes(frames)
            chunks.append((i * per_chunk / rate, out_path))
            i += 1
    return chunks


# The pipeline's audio path, copied from generate.py (generate.py:115-123, :217-251,
# :340-370) so this tool never imports generate -- and therefore faster_whisper -- for a
# non-whisper entrant. test_local_audio_path_matches_generate_command_for_command pins the
# ffprobe/ffmpeg argv to generate's own; change both together.
AUDIO_FILTER = os.environ.get(
    "WHISPER_AUDIO_FILTER", "highpass=f=80,compand=attacks=0.001:decays=0.2:points=-80/-80|-30/-15|0/-3|20/-3"
)
FFMPEG_TIMEOUT = int(os.environ.get("FFMPEG_TIMEOUT", "1800"))
FFPROBE_TIMEOUT = int(os.environ.get("FFPROBE_TIMEOUT", "60"))


def eng_audio_index(video: str) -> int | None:
    """The English audio stream's index (generate.eng_audio_index), or None."""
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
        print("ffprobe failed", video, e, flush=True)
        return None
    eng = [s for s in streams if ((s.get("tags") or {}).get("language", "").lower() in ("eng", "en"))]
    if eng:
        return eng[0]["index"]
    # No English-tagged audio: a sub-only release. Never fall back to stream 0 (that
    # transcribes the Japanese audio as English) unless REQUIRE_ENG=0, as in generate.
    if os.environ.get("REQUIRE_ENG", "1") == "1":
        return None
    return streams[0]["index"] if streams else None


def extract_wav(video: str, idx: int, wav: str) -> bool:
    """16 kHz mono PCM of stream ``idx`` (generate.extract_wav), True when usable."""
    cmd = ["ffmpeg", "-nostdin", "-y", "-v", "error", "-i", video, "-map", f"0:{idx}"]
    cmd += ["-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le"]
    if AUDIO_FILTER:  # "" = no filter, as WHISPER_AUDIO_FILTER="" does in generate
        cmd += ["-af", AUDIO_FILTER]
    cmd.append(wav)
    r = subprocess.run(cmd, capture_output=True, timeout=FFMPEG_TIMEOUT, stdin=subprocess.DEVNULL)
    if r.returncode != 0:
        try:  # a failed ffmpeg can leave a truncated wav behind
            os.remove(wav)
        except OSError:
            pass
        return False
    return os.path.exists(wav) and os.path.getsize(wav) > 1000


def _extract_dub_wav(video: str, td: str) -> str | None:
    """The pipeline's own audio path: pick the eng dub track, extract 16k mono wav.

    Returns the wav path, or None with the reason recorded by the caller's ep dict."""
    idx = eng_audio_index(video)
    if idx is None:
        return None
    wav = os.path.join(td, "a.wav")
    return wav if extract_wav(video, idx, wav) else None


def run_whisper(name: str, videos: list[str], compute_type: str, model_dir: str) -> WhisperRun:
    """Transcribe every episode with one faster-whisper model, then unload it completely."""
    from faster_whisper import WhisperModel  # lazy: GPU stack

    import generate  # lazy: for INITIAL_PROMPT (whisper entrants only)

    run = WhisperRun(name)
    t_load = time.monotonic()
    try:
        wm = WhisperModel(name, device="cuda", compute_type=compute_type, download_root=model_dir)
    except Exception as e:  # OOM or missing model IS the result for this entrant
        _reraise_if_fatal_cuda(e, run)
        run.error = f"{type(e).__name__}: {e}"
        print(f"  {name}: LOAD FAILED: {run.error[:150]}", flush=True)
        return run
    run.load_s = round(time.monotonic() - t_load, 1)

    peak = vram_used_mib() or 0
    beam = int(os.environ.get("WHISPER_BEAM_SIZE", "7"))

    for v in videos:
        ep: dict = {"episode": os.path.basename(v)}
        t0 = time.monotonic()
        try:
            with tempfile.TemporaryDirectory() as td:
                wav = _extract_dub_wav(v, td)
                if wav is None:
                    ep["error"] = "no-eng-dub-or-extract-failed"
                else:
                    segs, _info = wm.transcribe(
                        wav,
                        language="en",
                        task="transcribe",
                        beam_size=beam,
                        best_of=beam,
                        word_timestamps=True,
                        vad_filter=False,
                        condition_on_previous_text=False,
                        no_speech_threshold=0.9,
                        log_prob_threshold=-2.0,
                        initial_prompt=generate.INITIAL_PROMPT,
                    )
                    n = 0
                    ep_texts: list[str] = []
                    for s in segs:  # the generator is lazy: consume it while the wav lives
                        run.segments.append(
                            {
                                "start": float(s.start),
                                "end": float(s.end),
                                "text": s.text,
                                "no_speech_prob": float(s.no_speech_prob),
                                "avg_logprob": float(s.avg_logprob),
                            }
                        )
                        ep_texts.append(s.text)
                        for w in s.words or []:
                            run.words.append(
                                {
                                    "text": w.word,
                                    "start": float(w.start),
                                    "end": float(w.end),
                                    "prob": float(w.probability or 1.0),
                                }
                            )
                        n += 1
                    ep["segments"] = n
                    # kept per episode (not just accumulated into run.segments) so a
                    # single-episode reference (e.g. a mislabelled-SDH dub script) can
                    # be scored against exactly the audio it actually covers.
                    ep["text"] = " ".join(ep_texts)
        except Exception as e:
            _reraise_if_fatal_cuda(e, run)
            ep["error"] = f"{type(e).__name__}: {e}"
        ep["wall_s"] = round(time.monotonic() - t0, 1)
        peak = max(peak, vram_used_mib() or 0)
        run.episodes.append(ep)
        status = f"ERROR: {ep['error'][:80]}" if "error" in ep else "ok"
        print(f"  {name}: {ep['episode'][:50]} {ep['wall_s']}s [{status}]", flush=True)

    run.peak_vram_mib = peak
    # Full offload, then PROVE it: the next entrant must get the whole card.
    del wm
    gc.collect()
    time.sleep(3)
    run.peak_vram_mib = max(run.peak_vram_mib or 0, peak)
    return run


def run_nemo(model_name: str, videos: list[str], device: str) -> NemoRun:
    """Transcribe every episode with one NeMo model, then unload it completely.

    batch_size=1: a 24-minute episode must be bounded by GPU RAM alone, not multiplied
    by a batch of 24-minute clips."""
    import nemo.collections.asr as nemo_asr  # lazy: heavy, pulls torch/cuda
    import torch  # lazy: arrives with nemo

    run = NemoRun(model_name)
    t_load = time.monotonic()
    try:
        model = nemo_asr.models.ASRModel.from_pretrained(model_name, map_location=device)
        if device == "cuda":
            # from_pretrained defaults to fp32 -- faster-whisper gets an explicit
            # compute_type, so NeMo entrants need the same explicit precision choice
            # rather than silently taking 2x the VRAM of every other entrant here.
            model = model.half()
    except Exception as e:  # OOM, offline, or missing model IS the result for this entrant
        _reraise_if_fatal_cuda(e, run)
        run.error = f"{type(e).__name__}: {e}"
        print(f"  {model_name}: LOAD FAILED: {run.error[:150]}", flush=True)
        return run
    run.load_s = round(time.monotonic() - t_load, 1)

    is_canary = "canary" in model_name.lower()
    chunk_s = NEMO_CANARY_CHUNK_S if is_canary else NEMO_CHUNK_S

    peak = vram_used_mib() or 0
    for v in videos:
        ep: dict = {"episode": os.path.basename(v)}
        t0 = time.monotonic()
        try:
            with tempfile.TemporaryDirectory() as td:
                wav = _extract_dub_wav(v, td)
                if wav is None:
                    ep["error"] = "no-eng-dub-or-extract-failed"
                else:
                    kwargs: dict = {"batch_size": 1, "timestamps": True}
                    if device == "cuda":
                        kwargs["num_workers"] = 0
                    if is_canary:
                        # EncDecMultiTaskModel needs its task specified explicitly --
                        # without it there is no guarantee it even runs plain ASR.
                        kwargs["source_lang"] = "en"
                        kwargs["target_lang"] = "en"
                        kwargs["pnc"] = "yes"  # NeMo's Modality check wants a string, not a bool
                    ep_texts: list[str] = []
                    ep_words: list[dict] = []
                    for offset, chunk_path in chunk_wav(wav, chunk_s, td):
                        out = model.transcribe([chunk_path], **kwargs)
                        c_texts, c_words = parse_transcript(out)
                        ep_texts.extend(c_texts)
                        for w in c_words:
                            ep_words.append({**w, "start": w["start"] + offset, "end": w["end"] + offset})
                        if device == "cuda":
                            # bound peak VRAM to one chunk's worth, not the whole episode.
                            # gc.collect() deliberately NOT called here: forcing a
                            # synchronous Python GC sweep right after CUDA async ops is a
                            # known race with pinned-memory deallocation -- reproduced as
                            # a fatal "illegal memory access" in the pinned allocator's
                            # free() on an 8GB Turing card (torch 2.14+cu130), always on
                            # the second transcribe() call. Not observed on the 6GB
                            # Pascal card (torch 2.6+cu124) this was written against.
                            torch.cuda.empty_cache()
                    run.has_timestamps = run.has_timestamps or bool(ep_words)
                    if ep_words and not ep_texts:
                        # shape this NeMo version only reaches via timestamps
                        ep_texts = [s["text"] for s in segment_from_words(ep_words)]
                    run.words.extend(ep_words)
                    for t in ep_texts:
                        run.segments.append({"text": t})
                    ep["segments"] = len(ep_texts)
                    ep["text"] = " ".join(ep_texts)
                    if not ep_texts:
                        ep["error"] = "empty-transcript"
        except Exception as e:
            _reraise_if_fatal_cuda(e, run)
            ep["error"] = f"{type(e).__name__}: {e}"
        ep["wall_s"] = round(time.monotonic() - t0, 1)
        if device == "cuda":
            # A failed (OOM'd) call can leave tensors pinned until the next allocation
            # forces a collect; clearing here, not just at entrant teardown, is what
            # stops one bad episode from starving every episode after it. No explicit
            # gc.collect() -- see the per-chunk clear above for why.
            torch.cuda.empty_cache()
        peak = max(peak, vram_used_mib() or 0)
        run.episodes.append(ep)
        status = f"ERROR: {ep['error'][:80]}" if "error" in ep else "ok"
        print(f"  {model_name}: {ep['episode'][:50]} {ep['wall_s']}s [{status}]", flush=True)

    run.peak_vram_mib = peak
    # Full offload, then PROVE it: the next entrant must get the whole card.
    del model
    gc.collect()
    if device == "cuda":
        torch.cuda.empty_cache()
    time.sleep(3)
    return run


class QwenRun(NemoRun):
    """Result record for one Qwen3-ASR entrant -- identical shape to NemoRun (a
    non-whisper decoder with no per-segment nsp/logprob and word-level timestamps
    merged from a separate forced-aligner pass), so only the family label differs."""

    family = "qwen3-asr"


# Qwen3-ASR's own package DOES chunk internally (up to 20min per plain-ASR pass, 3min
# per forced-align pass -- qwen_asr.inference.utils.MAX_ASR_INPUT_SECONDS /
# MAX_FORCE_ALIGN_INPUT_SECONDS, read from the package source), but that 20-minute cap
# is still one non-windowed attention pass over the whole chunk -- reproduced as a real
# OOM on a 6GB card (model load: 1.9GB; a single transcribe() call on a ~24min episode
# then tried to allocate another 5.4GB). The library's internal chunking bounds RAM for
# a big card, not a 6GB one; pre-chunking externally with chunk_wav() (like run_nemo
# does for canary) is the fix an earlier version of this comment assumed was
# unnecessary -- corrected here against that OOM, not left as a stale claim.
QWEN_CHUNK_S = 60.0

QWEN_FORCED_ALIGNER = "Qwen/Qwen3-ForcedAligner-0.6B"

# qwen_asr.Qwen3ASRModel.from_pretrained() defaults max_new_tokens to 512, applied as a
# hard per-generate() cap regardless of chunk length -- and an ASR chunk can run up to
# 1200s (20 minutes) of dense dialogue. That is the exact failure shape that broke NeMo
# canary here (repetition-collapse past a fixed generation cap -- see NEMO_CANARY_CHUNK_S
# above): verified by reading qwen_asr's own source (qwen3_asr.py, from_pretrained's
# signature and the model.generate() call), not assumed. Override explicitly.
QWEN_MAX_NEW_TOKENS = 4096

# Qwen3-ASR is genuinely multilingual and, left unconstrained, drifts into transcribing
# background music/vocals in Chinese mid-episode -- reproduced directly: an English dub
# episode came back with a long run of Chinese-language hallucinated lyrics during a
# song, dragging the word count to ~1/7th of turbo's on the same audio. Passing
# language="English" (an exact SUPPORTED_LANGUAGES value, not a locale code -- see
# qwen_asr.inference.utils) forces text-only English output per the package's own
# transcribe() docstring. Pinned here since production is English-dub-only; a future
# non-English use of this harness would need this constant configurable.
QWEN_LANGUAGE = "English"

# Per-show context for the Qwen entrant (--qwen-context). How Qwen3-ASR takes it, from the package source
# (qwen_asr/inference/qwen3_asr.py, Qwen3ASRModel.transcribe) and its API reference: ``transcribe(audio, context="",
# language=None, return_time_stamps=False)``. ``context`` is ONE free-text string (a list is per audio, a scalar is
# broadcast); it becomes the SYSTEM message of the chat template (``_build_messages``), ahead of the audio. There is no
# separate hotword argument: hotwords are terms written into that string. The forced aligner takes no context.
# The documented bound is the text model's ``max_position_embeddings`` (65536 positions, from the model
# config), shared with the audio and the ``max_new_tokens`` below; neither the README nor the model card
# states a limit on the context string itself. QWEN_CONTEXT_MAX_CHARS is therefore this harness's own,
# deliberately small budget (about 400 tokens), far from that bound so the context cannot crowd out a 60 s
# chunk; it is the one judgement in this feature.
QWEN_CONTEXT_MODES = ("none", "glossary", "glossary+baseline")
QWEN_CONTEXT_DEFAULT = "none"
QWEN_CONTEXT_MAX_CHARS = 1500
QWEN_BASELINE_PREFIX = "Names and terms used in this episode: "


def fit_qwen_context(glossary_text: str, baseline_terms: list[str], max_chars: int = QWEN_CONTEXT_MAX_CHARS) -> tuple[str, dict]:
    """The context string for one episode, within ``max_chars``, and what was dropped to fit.

    The glossary text (production's ``glossary.prompt_for``) comes first and is kept whole when it fits. Baseline terms
    (``verbatim_terms``, most frequent first) follow as one line; they are dropped from the END, so the least frequent go
    first. A glossary text that alone exceeds the budget is cut at the last word boundary within it. Deterministic: the
    same inputs always give the same string."""
    info = {"glossary_chars": len(glossary_text), "baseline_terms": len(baseline_terms), "baseline_kept": 0, "truncated": False}
    text = glossary_text
    if len(text) > max_chars:
        cut = text[:max_chars]
        text = cut[: cut.rfind(" ")] if " " in cut else cut
        info["truncated"] = True
        info["baseline_kept"] = 0
        info["chars"] = len(text)
        return text, info
    kept = list(baseline_terms)
    while kept and len(text) + 1 + len(QWEN_BASELINE_PREFIX) + len(", ".join(kept)) > max_chars:
        kept.pop()
    if kept:
        text = f"{text} {QWEN_BASELINE_PREFIX}{', '.join(kept)}"
    info["baseline_kept"] = len(kept)
    info["truncated"] = len(kept) < len(baseline_terms)
    info["chars"] = len(text)
    return text, info


def _glossary_bakeoff():
    """tools/glossary_asr_bakeoff, imported on first use: it needs the production modules (common, mine_glossary, pysubs2)
    that a non-glossary run of this tool must not require. Its glossary lookup and term extractor are reused, not copied."""
    from tools import glossary_asr_bakeoff

    return glossary_asr_bakeoff


def make_qwen_context_fn(mode: str, gloss_dir: str | None):
    """A per-episode context builder for ``mode``, or None for ``none`` (no context argument is passed at all, so an earlier
    run is reproduced exactly). ``glossary``: the show's glossary prompt as ``glossary.prompt_for`` hands it to whisper (the
    stored prompt, else the neutral sentence). ``glossary+baseline``: that, plus the episode's own fansub-track terms
    (``verbatim_terms``). A show with no glossary gets an empty context and a log line, not a guess."""
    if mode == "none":
        return None
    if mode not in QWEN_CONTEXT_MODES:
        raise ValueError(f"--qwen-context {mode!r}: expected one of {QWEN_CONTEXT_MODES}")
    if not gloss_dir:
        raise ValueError(f"--qwen-context {mode} needs --glossaries DIR (a directory of <show>.json glossaries)")
    gab = _glossary_bakeoff()

    def context_for(video: str) -> str:
        import glossary

        found = gab.find_glossary(video, gloss_dir)
        if found is None:
            print(f"  qwen context: no glossary for {os.path.basename(video)} in {gloss_dir}, sending no context", flush=True)
            return ""
        show, path = found
        with open(path, encoding="utf-8") as f:
            gloss = glossary.load_dict(json.load(f))
        terms: list[str] = []
        if mode == "glossary+baseline":
            import mine_glossary

            ref = mine_glossary.eng_sub_text(video)
            terms = gab.verbatim_terms(ref) if ref else []
        text, info = fit_qwen_context(glossary.prompt_for(gloss, show), terms)
        note = f" TRUNCATED to {QWEN_CONTEXT_MAX_CHARS} chars" if info["truncated"] else ""
        print(
            f"  qwen context ({mode}): {os.path.basename(video)}: show={show!r} {info['chars']} chars, "
            f"baseline terms {info['baseline_kept']}/{info['baseline_terms']}{note}",
            flush=True,
        )
        return text

    return context_for


def qwen_label(label: str, mode: str) -> str:
    """The report label with the context mode, so runs with and without context sit side by side in a merged report:
    ``Qwen/Qwen3-ASR-1.7B (fp16)`` -> ``Qwen/Qwen3-ASR-1.7B (fp16, ctx=glossary)``. ``none`` leaves it unchanged."""
    if mode == "none":
        return label
    if label.endswith(")"):
        return f"{label[:-1]}, ctx={mode})"
    return f"{label} (ctx={mode})"


def run_qwen(model_name: str, videos: list[str], device: str, context_for=None) -> QwenRun:
    """Transcribe every episode with one Qwen3-ASR model + its forced aligner, then unload.

    Pre-chunked with chunk_wav() at QWEN_CHUNK_S (see its comment for why) -- one
    ASRTranscription per chunk, merged into one segment/word list per episode, offsets
    added back onto word timestamps the same way run_nemo does.

    ``context_for(video) -> str`` (see make_qwen_context_fn) supplies the per-episode ``context`` argument; None, or an empty
    string, passes no context at all, exactly the call earlier runs made."""
    import torch  # lazy: arrives with qwen_asr
    from qwen_asr import Qwen3ASRModel  # lazy: heavy, pulls torch/transformers

    run = QwenRun(model_name)
    t_load = time.monotonic()
    try:
        model = Qwen3ASRModel.from_pretrained(
            model_name,
            forced_aligner=QWEN_FORCED_ALIGNER,
            device_map=device,
            dtype=torch.float16 if device == "cuda" else torch.float32,
            max_new_tokens=QWEN_MAX_NEW_TOKENS,
        )
    except Exception as e:  # OOM, offline, or missing model IS the result for this entrant
        _reraise_if_fatal_cuda(e, run)
        run.error = f"{type(e).__name__}: {e}"
        print(f"  {model_name}: LOAD FAILED: {run.error[:150]}", flush=True)
        return run
    run.load_s = round(time.monotonic() - t_load, 1)

    peak = vram_used_mib() or 0
    for v in videos:
        ep: dict = {"episode": os.path.basename(v)}
        t0 = time.monotonic()
        try:
            with tempfile.TemporaryDirectory() as td:
                wav = _extract_dub_wav(v, td)
                if wav is None:
                    ep["error"] = "no-eng-dub-or-extract-failed"
                else:
                    ep_texts: list[str] = []
                    ep_words: list[dict] = []
                    ctx = context_for(v) if context_for else ""
                    kwargs = {"context": ctx} if ctx else {}
                    if ctx:
                        ep["context_chars"] = len(ctx)
                    for offset, chunk_path in chunk_wav(wav, QWEN_CHUNK_S, td):
                        result = model.transcribe(chunk_path, language=QWEN_LANGUAGE, return_time_stamps=True, **kwargs)[0]
                        text = result.text or ""
                        if text:
                            ep_texts.append(text)
                        if result.time_stamps is not None:
                            for item in result.time_stamps:
                                ep_words.append(
                                    {
                                        "text": item.text,
                                        "start": float(item.start_time) + offset,
                                        "end": float(item.end_time) + offset,
                                    }
                                )
                        if device == "cuda":
                            torch.cuda.empty_cache()
                    run.has_timestamps = run.has_timestamps or bool(ep_words)
                    run.words.extend(ep_words)
                    for t in ep_texts:
                        run.segments.append({"text": t})
                    ep["segments"] = len(ep_texts)
                    ep["text"] = " ".join(ep_texts)
                    if not ep_texts:
                        ep["error"] = "empty-transcript"
        except Exception as e:
            _reraise_if_fatal_cuda(e, run)
            ep["error"] = f"{type(e).__name__}: {e}"
        ep["wall_s"] = round(time.monotonic() - t0, 1)
        if device == "cuda":
            torch.cuda.empty_cache()
        peak = max(peak, vram_used_mib() or 0)
        run.episodes.append(ep)
        status = f"ERROR: {ep['error'][:80]}" if "error" in ep else "ok"
        print(f"  {model_name}: {ep['episode'][:50]} {ep['wall_s']}s [{status}]", flush=True)

    run.peak_vram_mib = peak
    # Full offload, then PROVE it: the next entrant must get the whole card.
    del model
    gc.collect()
    if device == "cuda":
        torch.cuda.empty_cache()
    time.sleep(3)
    return run


class CohereRun(NemoRun):
    """Result record for one Cohere Transcribe 2 entrant: the NemoRun shape (words with
    timestamps, text-only segments, no nsp/logprob), plus a per-episode count of words the
    aligner could not time (``ep["unaligned_words"]``) -- those cannot become cues."""

    family = "cohere-transcribe"


# Every value below is a deliberate choice for this harness; the doc behind them is
# docs/asr-bakeoff/cohere-transcribe-2.md section 4. API: transformers >= 5.27,
# model_doc/cohere_asr_v2 (AutoProcessor.apply_transcription_request, generate with
# return_alignment_logits=True, processor.decode with audio_chunk_index,
# processor.align_word_timestamps).
#
# Pre-chunked, like run_qwen: the processor already splits audio longer than its
# max_audio_clip_s (35 s, processor_config.json) at quiet points, but the harness learned
# with Qwen that a library's own chunking can still hold a whole episode's features at
# once and OOM a 6 GB card. A 35 s chunk is never split again: the feature extractor keeps
# audio whole when `total_samples <= chunk_size` (transformers v5.27.1,
# models/cohere_asr/feature_extraction_cohere_asr.py:135).
COHERE_CHUNK_S_DEFAULT = 35.0
COHERE_LANGUAGE = "en"  # never None: auto-detect drifts on short clips (model card)
# "clean" drops fillers ("uh") and repetitions; "verbatim", the model's default, keeps them.
# Neither whisper's output nor a dub script carries fillers, so verbatim would add
# insertions to Cohere's WER against the reference. --cohere-transcript-mode overrides it.
COHERE_TRANSCRIPT_MODES = ("clean", "verbatim")
COHERE_TRANSCRIPT_MODE_DEFAULT = "clean"
# generation_config.json sets max_length 512 (prompt included); 35 s of dense dialogue is
# ~150 tokens. Explicit so a future config change cannot silently cut chunks short, the
# failure shape that broke canary here (NEMO_CANARY_CHUNK_S above).
COHERE_MAX_NEW_TOKENS = 448


# The two knobs are CLI flags, not environment variables: every env read in this repo is a
# pipeline setting in settings_registry (tests/test_settings_registry_scan.py), and these
# belong to the harness alone.
def cohere_chunk_s(value: float | None) -> float:
    """--cohere-chunk-s, or the default -- saying so when it falls back."""
    if value is None:
        print(f"  --cohere-chunk-s unset: using the default {COHERE_CHUNK_S_DEFAULT:g} s", flush=True)
        return COHERE_CHUNK_S_DEFAULT
    return float(value)


def cohere_transcript_mode(value: str | None) -> str:
    """--cohere-transcript-mode, or the default -- saying so when it falls back."""
    if value is None:
        print(f"  --cohere-transcript-mode unset: using the default {COHERE_TRANSCRIPT_MODE_DEFAULT!r}", flush=True)
        return COHERE_TRANSCRIPT_MODE_DEFAULT
    return value


def wav_to_float32(path: str):
    """A 16-bit PCM wav (this pipeline's own extraction) as a float32 array in [-1, 1).

    Cohere's processor takes "a numpy array sampled at 16 kHz"; handing it a path instead makes
    transformers decode the file itself with torchcodec or soundfile (audio_utils.load_audio,
    backend "auto"), a choice requirements-cohere.txt would have to pin. numpy arrives with
    transformers, and is imported here, lazily, like every GPU-side dependency."""
    import wave

    import numpy as np  # lazy: a transformers dependency, absent from the whisper-only path

    with wave.open(path, "rb") as w:
        frames = w.readframes(w.getnframes())
    return np.frombuffer(frames, dtype="<i2").astype(np.float32) / 32768.0


def parse_cohere_words(aligned: object, offset: float) -> tuple[list[dict], int]:
    """One chunk's ``align_word_timestamps`` result -> (harness words, unaligned count).

    ``aligned`` is the dict for one audio, or the one-element list a batch call returns.
    Words are ``{'text', 'timestamp': (start, end)}``; a word without a usable timestamp is
    dropped and counted with ``unaligned_words``, because it cannot become a cue."""
    if isinstance(aligned, list):
        aligned = aligned[0] if aligned else None
    if not isinstance(aligned, dict):
        return [], 0
    words: list[dict] = []
    unaligned = len(aligned.get("unaligned_words") or [])
    for c in aligned.get("chunks") or []:
        ts = c.get("timestamp") if isinstance(c, dict) else None
        if not ts or len(ts) != 2 or ts[0] is None or ts[1] is None:
            unaligned += 1
            continue
        words.append({"text": c.get("text", ""), "start": float(ts[0]) + offset, "end": float(ts[1]) + offset})
    return words, unaligned


def _cohere_ctc_vocab_size(model) -> int | None:
    """The CTC class count of the model's alignment head, from config.alignment_head_config.vocab_size (the attribute
    CohereAsrV2AlignmentHead passes to its word_timestamp_head at modeling_cohere_asr_v2.py:1254-1266; default 14965 in
    configuration_cohere_asr_v2.py:153-155,172)."""
    config = getattr(getattr(model, "config", None), "alignment_head_config", None)
    if isinstance(config, dict):
        return config.get("vocab_size")
    size = getattr(config, "vocab_size", None)
    if size is not None:
        return size
    head_config = getattr(getattr(model, "alignment_head", None), "config", None)
    if isinstance(head_config, dict):
        return head_config.get("vocab_size")
    return getattr(head_config, "vocab_size", None)


def _cohere_aligner_mismatch(processor, model, tokenizer=None) -> str:
    """Empty when the alignment tokenizer matches the CTC head; otherwise a description of the mismatch.

    The alignment tokenizer's blank token must be the last CTC class (blank id == classes - 1) and no other label may
    reach it. This catches the transformers fallback where the root 16384-token tokenizer (blank 13764) is used with the
    14965-class CTC head (transformers v5.27.1 processing_utils.py:2044-2058)."""
    classes = _cohere_ctc_vocab_size(model)
    if classes is None:
        # Fail closed: with no class count the blank id cannot be verified, so a
        # wrong root tokenizer would only surface as per-chunk aligner errors.
        return "alignment tokenizer mismatch (class count could not be read; cannot verify the blank id)"
    tokenizer = tokenizer if tokenizer is not None else getattr(processor, "alignment_tokenizer", None)
    try:
        if tokenizer is None:
            raise ValueError("no alignment_tokenizer")
        blank_id = tokenizer.convert_tokens_to_ids(getattr(processor, "word_start_token", "▁"))
        vocab = tokenizer.get_vocab() if hasattr(tokenizer, "get_vocab") else None
        max_label = max(vocab.values()) if isinstance(vocab, dict) and vocab else len(tokenizer) - 1
        if blank_id == classes - 1 and max_label <= blank_id:
            return ""
        return f"alignment tokenizer mismatch ({blank_id} vs {classes}; tokenizer len {len(tokenizer)})"
    except Exception:
        return f"alignment tokenizer mismatch (unreadable vs {classes})"


def run_cohere(
    model_name: str, videos: list[str], device: str, chunk_s: float | None = None, transcript_mode: str | None = None
) -> CohereRun:
    """Transcribe every episode with one Cohere Transcribe 2 model, then unload it.

    fp16 on cuda: the weights ship bf16, which neither Pascal nor Turing runs natively, so
    the cast is the only path on the homelab cards (quality at fp16 is what the A/B checks).
    Greedy decoding: word timestamps require one greedy/sampled sequence per input, so
    beam search is not available alongside them -- unlike whisper's beam 7."""
    import torch  # lazy: arrives with transformers[torch]
    from transformers import AutoModelForSpeechSeq2Seq, AutoProcessor, PreTrainedTokenizerFast  # lazy: needs >= 5.27

    run = CohereRun(model_name)
    run.aligner_error = ""
    t_load = time.monotonic()
    try:
        processor = AutoProcessor.from_pretrained(model_name)
        model = AutoModelForSpeechSeq2Seq.from_pretrained(
            model_name, dtype=torch.float16 if device == "cuda" else torch.float32, device_map=device
        )
    except Exception as e:  # OOM, offline, or missing model IS the result for this entrant
        _reraise_if_fatal_cuda(e, run)
        run.error = f"{type(e).__name__}: {e}"
        print(f"  {model_name}: LOAD FAILED: {run.error[:150]}", flush=True)
        return run
    run.load_s = round(time.monotonic() - t_load, 1)
    mismatch = _cohere_aligner_mismatch(processor, model)
    if mismatch:
        try:
            tokenizer = PreTrainedTokenizerFast.from_pretrained(model_name, subfolder="alignment_tokenizer")
        except Exception:
            tokenizer = None
        fixed = "" if tokenizer is None else _cohere_aligner_mismatch(processor, model, tokenizer=tokenizer)
        if tokenizer is not None and not fixed:
            processor.alignment_tokenizer = tokenizer
            print(f"  {model_name}: {mismatch}; loaded subfolder alignment_tokenizer", flush=True)
        else:
            run.aligner_error = f"aligner-disabled: {fixed or mismatch}"
            print(
                f"  {model_name}: {run.aligner_error}; transcribing without word timings (WER keeps the text)",
                flush=True,
            )
    chunk_s = cohere_chunk_s(chunk_s)
    transcript_mode = cohere_transcript_mode(transcript_mode)
    print(f"  {model_name}: language={COHERE_LANGUAGE} transcript_mode={transcript_mode} chunk={chunk_s:g}s", flush=True)

    peak = vram_used_mib() or 0
    for v in videos:
        ep: dict = {"episode": os.path.basename(v)}
        t0 = time.monotonic()
        align_errors = 0
        first_align_error: str | None = None
        try:
            with tempfile.TemporaryDirectory() as td:
                wav = _extract_dub_wav(v, td)
                if wav is None:
                    ep["error"] = "no-eng-dub-or-extract-failed"
                else:
                    ep_texts: list[str] = []
                    ep_words: list[dict] = []
                    unaligned = 0
                    for chunk_index, (offset, chunk_path) in enumerate(chunk_wav(wav, chunk_s, td)):
                        inputs = processor.apply_transcription_request(
                            wav_to_float32(chunk_path), language=COHERE_LANGUAGE, transcript_mode=transcript_mode
                        ).to(model.device, dtype=model.dtype)
                        with torch.inference_mode():
                            out = model.generate(
                                **inputs, return_alignment_logits=True, num_beams=1, max_new_tokens=COHERE_MAX_NEW_TOKENS
                            )
                        # decode() with audio_chunk_index returns one text per audio, and
                        # align_word_timestamps() accepts one text per audio with it (transformers
                        # v5.27.1, models/cohere_asr_v2/processing_cohere_asr_v2.py:261-284, :472-490).
                        texts = processor.decode(
                            out.sequences, skip_special_tokens=True, audio_chunk_index=inputs.audio_chunk_index
                        )
                        text = (texts[0] if texts else "").strip()
                        if text:
                            ep_texts.append(text)
                        if run.aligner_error:
                            unaligned += len(normalise_words(text))
                        else:
                            try:
                                aligned = processor.align_word_timestamps(
                                    texts,
                                    out.alignment_logits,
                                    inputs.attention_mask,
                                    language=COHERE_LANGUAGE,
                                    audio_chunk_index=inputs.audio_chunk_index,
                                )
                            except Exception as e:
                                _reraise_if_fatal_cuda(e, run)
                                align_errors += 1
                                first_align_error = first_align_error or f"{type(e).__name__}: {e}"
                                chunk_words = len(normalise_words(text))
                                unaligned += chunk_words
                                print(
                                    f"  {model_name}: {ep['episode']} chunk {chunk_index}: aligner failed "
                                    f"({type(e).__name__}: {e}); chunk text len={len(text)}, "
                                    f"non-ascii={sorted({c for c in text if ord(c) > 127})!r}; "
                                    f"{chunk_words} words unaligned",
                                    flush=True,
                                )
                            else:
                                c_words, c_unaligned = parse_cohere_words(aligned, offset)
                                ep_words.extend(c_words)
                                unaligned += c_unaligned
                        if device == "cuda":
                            torch.cuda.empty_cache()  # bound peak VRAM to one chunk's worth
                    run.has_timestamps = run.has_timestamps or bool(ep_words)
                    run.words.extend(ep_words)
                    for t in ep_texts:
                        run.segments.append({"text": t})
                    ep["segments"] = len(ep_texts)
                    ep["text"] = " ".join(ep_texts)
                    ep["unaligned_words"] = unaligned
                    if align_errors:
                        ep["align_errors"] = {"count": align_errors, "first": first_align_error}
                    if not ep_texts:
                        ep["error"] = "empty-transcript"
        except Exception as e:
            _reraise_if_fatal_cuda(e, run)
            ep["error"] = f"{type(e).__name__}: {e}"
        ep["wall_s"] = round(time.monotonic() - t0, 1)
        if device == "cuda":
            torch.cuda.empty_cache()
        peak = max(peak, vram_used_mib() or 0)
        run.episodes.append(ep)
        status = f"ERROR: {ep['error'][:80]}" if "error" in ep else "ok"
        print(f"  {model_name}: {ep['episode'][:50]} {ep['wall_s']}s [{status}]", flush=True)

    run.peak_vram_mib = peak
    # Full offload, then PROVE it: the next entrant must get the whole card.
    del model, processor
    gc.collect()
    if device == "cuda":
        torch.cuda.empty_cache()
    time.sleep(3)
    return run


# ------------------------------------------------------------------- IBM Granite Speech
#
# Model card read 2026-12-15: https://huggingface.co/ibm-granite/granite-speech-4.1-2b-plus
#   - supported natively in transformers>=5.8; AutoProcessor / AutoModelForSpeechSeq2Seq,
#     tokenizer.apply_chat_template, processor(prompt_text, audio, device=..., return_tensors="pt"),
#     model.generate(..., max_new_tokens, do_sample=False, num_beams=1, repetition_penalty=2.0),
#     tokenizer.decode(new_tokens, add_special_tokens=False, skip_special_tokens=True).
#   - fixed plus system prompt and "<|audio|> " user content.
#   - SAA prompt: "Speaker attribution: Transcribe and denote who is speaking by adding
#     [Speaker 1]: and [Speaker 2]: tags before speaker turns." Tags are [Speaker N]:.
#   - timestamps prompt: "Timestamps: Transcribe the speech. After each word, add a timestamp tag
#     showing the end time in centiseconds, e.g. hello [T:45] world [T:82]". [T:N] is end
#     centiseconds modulo 1000 (10 s rollover); silences are written as _.
#   - "works well with audio segments up to 9 minutes long for ASR and SAA, and up to 3.5 minutes
#     for timestamps." Chunk at 3.5 min so both prompt modes stay in their evaluated range.
#   - "the plus model doesn't provide punctuation and capitalization" -> scored through the
#     harness's normalise_words (WER/agreement strip case and punctuation).
#   - KWB: append "Keywords: a, b, ..." to the prompt instruction. The docs give no numeric cap;
#     the harness caps at GRANITE_KEYWORDS_MAX and logs truncation.
#   - https://github.com/ibm-granite/granite-speech/blob/main/granite_speech/prompts.py and
#     plus_output.py confirm the prompt strings, the rollover conversion and that the two rich
#     modes are separate prompt modes (the model card shows no combined SAA+timestamps prompt),
#     so one chunk runs both documented prompts and this harness aligns the SAA turns to the
#     timestamp words.
GRANITE_SYSTEM_PROMPT = (
    "Knowledge Cutoff Date: April 2024.\n"
    "Today's Date: December 19, 2024.\n"
    "You are Granite, developed by IBM. You are a helpful AI assistant"
)
GRANITE_SAA_INSTRUCTION = (
    "Speaker attribution: Transcribe and denote who is speaking by adding [Speaker 1]: "
    "and [Speaker 2]: tags before speaker turns."
)
GRANITE_TIMESTAMP_INSTRUCTION = (
    "Timestamps: Transcribe the speech. After each word, add a timestamp tag showing "
    "the end time in centiseconds, e.g. hello [T:45] world [T:82]"
)
GRANITE_CHUNK_S = 210.0  # 3.5 min, the model card's timestamp-mode segment limit (SAA supports 9 min)
GRANITE_SAMPLE_RATE = 16000
GRANITE_TS_TOKENS_PER_S = 48  # model-card recommendation for timestamp output
GRANITE_SAA_TOKENS_PER_S = 16  # model-card recommendation for SAA output
GRANITE_REPETITION_PENALTY = 2.0
GRANITE_BIAS_MODES = ("none", "glossary")
GRANITE_BIAS_DEFAULT = "none"
GRANITE_KEYWORDS_MAX = 60  # harness cap: the docs state no numeric KWL limit
_GRANITE_SPEAKER_TAG = re.compile(r"\[Speaker\s+([^\]\s:\n]+)\s*(?:\]\s*:?|:)\s*", re.IGNORECASE)
_GRANITE_TS_TAG = re.compile(r"\[T:\s*([+-]?\d+(?:\.\d+)?)\s*\]", re.IGNORECASE)


class GraniteRun(NemoRun):
    """Result record for an IBM Granite Speech entrant (NemoRun shape plus per-episode speaker turns and chunk spans)."""

    family = "granite-speech"


def granite_prompt_content(instruction: str, keywords=()) -> str:
    """The model-card prompt content: ``<|audio|> <instruction>`` with optional KWB keywords."""
    content = instruction.rstrip()
    terms = [str(k).strip() for k in (keywords or ()) if str(k).strip()]
    if terms:
        sep = " " if content.endswith((".", "!", "?")) else ". "
        content = f"{content}{sep}Keywords: {', '.join(terms)}"
    return f"<|audio|> {content}"


def granite_chat_prompt(tokenizer, instruction: str, keywords=()) -> str:
    """Apply the Granite Plus chat template (fixed system prompt + user prompt)."""
    chat = [
        {"role": "system", "content": GRANITE_SYSTEM_PROMPT},
        {"role": "user", "content": granite_prompt_content(instruction, keywords)},
    ]
    return tokenizer.apply_chat_template(chat, tokenize=False, add_generation_prompt=True)


def parse_granite_timestamps(text: str, offset: float = 0.0) -> dict:
    """Parse timestamp-mode output into ``{"text", "words", "timing"}`` (word times unwrapped).

    Follows the model card's rollover rule (``N = round(t*100) % 1000``; add 10 s whenever the
    relative time falls behind the previous end). ``_`` silence tokens are dropped from words and
    text; a response with no timestamp tags keeps its cleaned text and reports ``timing: text``."""
    parts = _GRANITE_TS_TAG.split(text)
    words: list[dict] = []
    last_end = 0.0
    rollover = 0.0
    previous_end = 0.0
    for word_part, ts_part in zip(parts[::2], parts[1::2], strict=False):
        try:
            relative_end = float(ts_part) / 100.0
        except ValueError:
            continue
        while relative_end + rollover < last_end:
            rollover += 10.0
        end = relative_end + rollover
        last_end = max(last_end, end)
        cleaned = re.sub(r"<[^>]+>|\{[^}]*\}", "", word_part).strip()
        if cleaned:
            for token in cleaned.split():
                if token == "_":
                    continue
                start = min(previous_end, end)
                words.append({"text": token, "start": round(offset + start, 3), "end": round(offset + end, 3)})
        previous_end = max(previous_end, end)
    if words:
        return {"text": " ".join(w["text"] for w in words), "words": words, "timing": "word"}
    cleaned = re.sub(r"<[^>]+>|\{[^}]*\}", "", _GRANITE_TS_TAG.sub(" ", text))
    cleaned = " ".join(token for token in cleaned.split() if token != "_")
    return {"text": cleaned, "words": [], "timing": "text"}


def parse_granite_speakers(text: str) -> dict:
    """Parse SAA-mode output into ``{"text", "turns", "speakers"}`` turns keyed by ``[Speaker N]:``.

    A missing tag leaves one turn with ``speaker=None`` and no speaker ids. Inline tags split
    turns; trailing text belongs to the last tag. An unclosed tag with its colon
    (``[Speaker 1: ...``) is recovered as a tag; a bare unclosed tag stays literal text."""
    matches = list(_GRANITE_SPEAKER_TAG.finditer(text))
    turns: list[dict] = []

    def add(speaker, chunk):
        cleaned = " ".join(re.sub(r"<[^>]+>|\{[^}]*\}", "", chunk).split())
        if cleaned:
            turns.append({"speaker": speaker, "text": cleaned})

    if not matches:
        add(None, text)
    else:
        add(None, text[: matches[0].start()])
        for index, match in enumerate(matches):
            end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
            add(f"Speaker {match.group(1).strip()}", text[match.end() : end])
    ids: list[str] = []
    for turn in turns:
        if turn["speaker"] and turn["speaker"] not in ids:
            ids.append(turn["speaker"])
    return {"text": " ".join(t["text"] for t in turns), "turns": turns, "speakers": ids}


def assign_granite_speakers(words: list[dict], speaker_turns: list[dict]) -> list[str | None]:
    """Best-effort per-word speaker ids by aligning SAA turn words to the timestamp-pass words.

    The two prompts are separate model passes, so their tokenisations can differ slightly; a
    SequenceMatcher aligns matches and unmatched timestamp words inherit the neighbours' speaker."""
    if not speaker_turns or not any(t.get("speaker") for t in speaker_turns):
        return [None] * len(words)
    sp_tokens: list[str] = []
    sp_speakers: list[str | None] = []
    for turn in speaker_turns:
        for token in normalise_words(turn.get("text", "")):
            sp_tokens.append(token)
            sp_speakers.append(turn.get("speaker"))
    ts_tokens = []
    for word in words:
        tokens = normalise_words(word.get("text", ""))
        ts_tokens.append(tokens[0] if tokens else "")
    assigned: list[str | None] = [None] * len(words)
    import difflib

    for a, b, size in difflib.SequenceMatcher(None, ts_tokens, sp_tokens, autojunk=False).get_matching_blocks():
        for k in range(size):
            if sp_speakers[b + k] is not None:
                assigned[a + k] = sp_speakers[b + k]
    last = None
    for i, speaker in enumerate(assigned):
        if speaker is not None:
            last = speaker
        elif last is not None:
            assigned[i] = last
    nxt = None
    for i in range(len(assigned) - 1, -1, -1):
        if assigned[i] is not None:
            nxt = assigned[i]
        elif nxt is not None:
            assigned[i] = nxt
    return assigned


def granite_speaker_turns(
    words: list[dict], speakers: list[str | None], *, chunk: int, chunk_start: float, chunk_end: float
) -> list[dict]:
    """Group consecutive words with one speaker into timed turns tagged with their model chunk."""
    turns: list[dict] = []
    previous_index = None
    for index, (word, speaker) in enumerate(zip(words, speakers, strict=False)):
        if speaker is None:
            continue
        if turns and previous_index == index - 1 and turns[-1]["speaker"] == speaker:
            turns[-1]["end"] = word["end"]
            turns[-1]["text"] = f"{turns[-1]['text']} {word['text']}".strip()
        else:
            turns.append(
                {
                    "speaker": speaker,
                    "start": word["start"],
                    "end": word["end"],
                    "text": word["text"],
                    "chunk": chunk,
                    "chunk_start": round(chunk_start, 3),
                    "chunk_end": round(chunk_end, 3),
                }
            )
        previous_index = index
    return turns


def _hosted_arm_label(label: str, field: str, value: str) -> str:
    """Append a hosted arm field to a report label, keeping any existing parenthesised precision suffix."""
    suffix = f"{field}={value}"
    return f"{label[:-1]}, {suffix})" if label.endswith(")") else f"{label} ({suffix})"


def _fit_hosted_terms(
    terms,
    *,
    max_terms: int,
    max_total_chars: int | None = None,
    unicode_key: bool = True,
    reject_line_breaks: bool = False,
    validate=None,
) -> dict:
    """Shared dedup/filter/cap core for the hosted entrants' glossary term lists."""
    unique: list[str] = []
    seen: set[str] = set()
    invalid: list[str] = []
    for term in terms or ():
        if not isinstance(term, str):
            continue
        cleaned = " ".join(term.split())
        if not cleaned:
            continue
        key = unicodedata.normalize("NFKC", cleaned).casefold() if unicode_key else cleaned.casefold()
        if key in seen:
            continue
        seen.add(key)
        if (reject_line_breaks and ("\n" in term or "\r" in term)) or (validate is not None and not validate(cleaned)):
            invalid.append(cleaned)
            continue
        unique.append(cleaned)
    kept: list[str] = []
    total_chars = 0
    over_chars: list[str] = []
    over_limit: list[str] = []
    for term in unique:
        if len(kept) >= max_terms:
            over_limit.append(term)
            continue
        if max_total_chars is not None and total_chars + len(term) > max_total_chars:
            over_chars.append(term)
            continue
        kept.append(term)
        total_chars += len(term)
    return {
        "unique": unique,
        "invalid": invalid,
        "kept": kept,
        "over_limit": over_limit,
        "over_chars": over_chars,
        "dropped": invalid + over_chars + over_limit,
        "total_chars": total_chars,
    }


def _hosted_dropped_note(info: dict, *, with_over_chars: bool = False) -> str:
    if not info.get("dropped"):
        return ""
    sample = ", ".join(info.get("dropped_sample", []))
    extra = f", over chars {info.get('dropped_over_chars', 0)}" if with_over_chars else ""
    return (
        f" DROPPED {info['dropped']} (invalid {info['dropped_invalid']}, "
        f"over limit {info['dropped_over_limit']}{extra}; first: {sample})"
    )


def _make_hosted_terms_fn(
    mode: str | None,
    gloss_dir: str | None,
    *,
    flag: str,
    arms,
    fit,
    log_label: str,
    noun: str,
    info_line,
):
    """Shared glossary lookup/inventory + logging builder for the Granite, Fish and GCP arm runners."""
    if mode == "none":
        return None
    if mode not in arms:
        raise ValueError(f"{flag} {mode!r}: expected one of {arms}")
    if not gloss_dir:
        raise ValueError(f"{flag} {mode} needs --glossaries DIR (a directory of <show>.json glossaries)")
    gab = _glossary_bakeoff()

    def terms_for(video: str) -> list[str]:
        import glossary

        found = gab.find_glossary(video, gloss_dir)
        if found is None:
            print(f"  {log_label}: no glossary for {os.path.basename(video)} in {gloss_dir}, no {noun}", flush=True)
            return []
        show, path = found
        with open(path, encoding="utf-8") as f:
            cfg = json.load(f)
        terms = gab.inventory_of(glossary.load_dict(cfg), cfg)
        kept, info = fit(terms)
        print(
            f"  {log_label} (glossary): {os.path.basename(video)}: show={show!r} {info_line(info)}",
            flush=True,
        )
        return kept

    return terms_for


def fit_granite_keywords(terms, max_terms: int = GRANITE_KEYWORDS_MAX) -> tuple[list[str], dict]:
    """Deduplicate glossary terms and keep the first ``max_terms``; return (kept, info)."""
    result = _fit_hosted_terms(terms, max_terms=max_terms, unicode_key=False)
    kept = result["kept"]
    return kept, {"terms": len(result["unique"]), "kept": len(kept), "truncated": len(result["unique"]) > len(kept)}


def make_granite_keywords_fn(mode: str, gloss_dir: str | None):
    """Per-episode keyword list for ``--granite-biasing glossary``, reusing the glossary lookup and inventory."""
    return _make_hosted_terms_fn(
        mode,
        gloss_dir,
        flag="--granite-biasing",
        arms=GRANITE_BIAS_MODES,
        fit=lambda terms: fit_granite_keywords(terms, max_terms=GRANITE_KEYWORDS_MAX),
        log_label="granite biasing",
        noun="keywords",
        info_line=lambda info: (
            f"keywords {info['kept']}/{info['terms']}" + (f" TRUNCATED to {GRANITE_KEYWORDS_MAX}" if info["truncated"] else "")
        ),
    )


def granite_label(label: str, bias: str) -> str:
    """The report label with the Granite biasing arm, so the arms stay distinct in a merged report."""
    return _hosted_arm_label(label, "bias", bias)


def _granite_generate(processor, model, tokenizer, audio, instruction, keywords, tokens_per_second, device, torch):
    prompt = granite_chat_prompt(tokenizer, instruction, keywords)
    inputs = processor(prompt, audio, device=device, return_tensors="pt")
    if hasattr(inputs, "to"):
        inputs = inputs.to(device)
    input_ids = inputs["input_ids"]
    try:
        prompt_len = int(input_ids.shape[-1])
    except AttributeError:
        prompt_len = len(input_ids[0]) if input_ids and isinstance(input_ids[0], (list, tuple)) else len(input_ids)
    duration = len(audio) / GRANITE_SAMPLE_RATE if hasattr(audio, "__len__") else 0.0
    max_new_tokens = max(256, int(tokens_per_second * duration))
    with torch.inference_mode():
        outputs = model.generate(
            **inputs,
            max_new_tokens=max_new_tokens,
            do_sample=False,
            num_beams=1,
            repetition_penalty=GRANITE_REPETITION_PENALTY,
        )
    new_tokens = outputs[0, prompt_len:]
    return tokenizer.decode(new_tokens, add_special_tokens=False, skip_special_tokens=True)


def run_granite(
    model_name: str, videos: list[str], device: str, keywords_for=None, bias_mode: str = GRANITE_BIAS_DEFAULT
) -> GraniteRun:
    """Transcribe every episode with IBM Granite Speech (Plus) and unload it.

    The model card documents SAA and word timestamps as two separate prompt modes, so each 3.5 min
    chunk runs both documented prompts (timestamp pass for words/times, SAA pass for inline speaker
    tags) and the speaker turns are aligned onto the timestamp words. The model emits no punctuation
    or casing; the harness's normalise_words handles the scoring. fp16 on cuda follows the other
    entrants (the homelab Pascal/Turing cards do not run the card's bf16 weights natively)."""
    import torch  # lazy: GPU stack
    from transformers import AutoModelForSpeechSeq2Seq, AutoProcessor  # lazy: transformers >= 5.8

    run = GraniteRun(model_name)
    run.label = granite_label(f"{model_name} (fp16)" if device == "cuda" else model_name, bias_mode)
    run.text_style = "no punctuation or casing (model output; WER/agreement normalise case and punctuation)"
    run.granite_bias = bias_mode
    t_load = time.monotonic()
    try:
        processor = AutoProcessor.from_pretrained(model_name)
        tokenizer = processor.tokenizer
        model = AutoModelForSpeechSeq2Seq.from_pretrained(
            model_name, dtype=torch.float16 if device == "cuda" else torch.float32, device_map=device
        )
        if hasattr(model, "eval"):
            model.eval()
    except Exception as e:
        _reraise_if_fatal_cuda(e, run)
        run.error = f"{type(e).__name__}: {e}"
        print(f"  {model_name}: LOAD FAILED: {run.error[:150]}", flush=True)
        return run
    run.load_s = round(time.monotonic() - t_load, 1)
    print(f"  {model_name}: bias={bias_mode} chunk={GRANITE_CHUNK_S:g}s two-pass=(timestamps+speakers)", flush=True)

    peak = vram_used_mib() or 0
    for v in videos:
        ep: dict = {"episode": os.path.basename(v)}
        t0 = time.monotonic()
        try:
            with tempfile.TemporaryDirectory() as td:
                wav = _extract_dub_wav(v, td)
                if wav is None:
                    ep["error"] = "no-eng-dub-or-extract-failed"
                else:
                    keywords = keywords_for(v) if keywords_for else []
                    ep_texts: list[str] = []
                    ep_words: list[dict] = []
                    ep_speakers: list[dict] = []
                    ep_chunks: list[dict] = []
                    for chunk_index, (offset, chunk_path) in enumerate(chunk_wav(wav, GRANITE_CHUNK_S, td)):
                        audio = wav_to_float32(chunk_path)
                        duration = len(audio) / GRANITE_SAMPLE_RATE if hasattr(audio, "__len__") else 0.0
                        ts_raw = _granite_generate(
                            processor,
                            model,
                            tokenizer,
                            audio,
                            GRANITE_TIMESTAMP_INSTRUCTION,
                            keywords,
                            GRANITE_TS_TOKENS_PER_S,
                            device,
                            torch,
                        )
                        saa_raw = _granite_generate(
                            processor,
                            model,
                            tokenizer,
                            audio,
                            GRANITE_SAA_INSTRUCTION,
                            keywords,
                            GRANITE_SAA_TOKENS_PER_S,
                            device,
                            torch,
                        )
                        ts_info = parse_granite_timestamps(ts_raw, offset=offset)
                        saa_info = parse_granite_speakers(saa_raw)
                        chunk_words = ts_info["words"]
                        speakers = assign_granite_speakers(chunk_words, saa_info["turns"])
                        for word, speaker in zip(chunk_words, speakers, strict=False):
                            record = dict(word)
                            if speaker is not None:
                                record["speaker"] = speaker
                            ep_words.append(record)
                        ep_speakers.extend(
                            granite_speaker_turns(
                                chunk_words,
                                speakers,
                                chunk=chunk_index,
                                chunk_start=offset,
                                chunk_end=offset + duration,
                            )
                        )
                        ep_chunks.append({"start": round(offset, 3), "end": round(offset + duration, 3)})
                        chunk_text = ts_info["text"] or saa_info["text"]
                        if chunk_text:
                            ep_texts.append(chunk_text)
                        if device == "cuda":
                            torch.cuda.empty_cache()
                    run.has_timestamps = run.has_timestamps or bool(ep_words)
                    run.words.extend(ep_words)
                    for t in ep_texts:
                        run.segments.append({"text": t})
                    ep["segments"] = len(ep_texts)
                    ep["text"] = " ".join(ep_texts)
                    ep["timing"] = "word" if ep_words else "text"
                    ep["chunks"] = ep_chunks
                    ep["speakers"] = ep_speakers
                    if not ep_texts:
                        ep["error"] = "empty-transcript"
        except Exception as e:
            _reraise_if_fatal_cuda(e, run)
            ep["error"] = f"{type(e).__name__}: {e}"
        ep["wall_s"] = round(time.monotonic() - t0, 1)
        if device == "cuda":
            torch.cuda.empty_cache()
        peak = max(peak, vram_used_mib() or 0)
        run.episodes.append(ep)
        status = f"ERROR: {ep['error'][:80]}" if "error" in ep else f"ok, {ep.get('timing', 'text')} timings"
        print(f"  {model_name}: {ep['episode'][:50]} {ep['wall_s']}s [{status}]", flush=True)

    run.peak_vram_mib = peak
    del model, processor
    gc.collect()
    if device == "cuda":
        torch.cuda.empty_cache()
    time.sleep(3)
    return run


# ---------------------------------------------------------- CrisperWhisper 2.0 entrant
#
# Docs read 2026-12-21:
#   https://github.com/nyrahealth/CrisperWhisper/blob/main/DOCS.md
#     nyralabs/CrisperWhisper2.0_{large,turbo,medium,small} (Pro weights commercial only);
#     `CrisperWhisperModel(model, backend="transformers", compute_type=..., device=...)`;
#     `model.transcribe(audio, language="en", mode="verbatim"|"intended", hotwords=..., sr=...,
#     longform_strategy="continuation", word_timestamps=True, word_confidence=True)`;
#     `mode` is only the decoder prompt prefix (verbatim keeps fillers [UM]/[UH], intended is clean);
#     hotwords are Pro-only and warn or degrade on standard models; word_confidence attaches
#     WordTimestamp.probability (mean token probability) and implies timestamps; the package
#     longform path slices >30 s audio into overlapping 30 s windows (26 s stride) and continues
#     each chunk with context words, mapping timestamps to original audio; WordTimestamp fields
#     are word/start/end plus probability/tokens with word_confidence and timing_confidence/kind/
#     phones with forced_aligner only; result.words is None/empty without timestamps.
#   https://huggingface.co/nyralabs/CrisperWhisper2.0_large/raw/main/LICENSE.md
#     inference code MIT; model weights and every output under the nyra health Non-Commercial
#     Research License, commercial use requires a separate licence.
#   https://raw.githubusercontent.com/nyrahealth/CrisperWhisper/main/crisperwhisper/prompt.py
#     prompt markers [verbatim_N], [intended_N], <htx>..<ehtx>, <vtx>..<evtx>, <ctx>..<ectx>,
#     <sot>..<eot>; strip_prompt_artifacts removes them from decoded output, and WER normalisation
#     strips them too so no marker can score as a word.
CRISPER_ORG_PREFIX = "nyralabs/"
CRISPER_MODES = ("verbatim", "intended")
CRISPER_MODE_DEFAULT = "intended"
CRISPER_LANGUAGE = "en"
CRISPER_SAMPLE_RATE = 16000
_CRISPER_CUTOFF_TOKEN = re.compile(r"(?<!\S)[^\s-]\S*-+(?=\s|$)")


def crisper_scoring_text(entry: dict, text: str) -> str:
    """Scoring-only hypothesis text for one entry: drop CrisperWhisper verbatim cut-off tokens.

    The shared ``strip_scoring_tags``/``normalise_words`` stay unchanged for references and every
    other entrant (a trailing hyphen there marks interrupted speech). Only a CrisperWhisper
    verbatim hypothesis loses a trailing-hyphen token such as ``th-`` before WER; the report keeps
    its raw text untouched."""
    if entry.get("family") != CrisperRun.family:
        return text
    if str(entry.get("crisper_mode", "")).lower() != "verbatim":
        return text
    return _CRISPER_CUTOFF_TOKEN.sub(" ", text)


class CrisperRun(NemoRun):
    """Result record for one CrisperWhisper 2.0 entrant (mode plus confidence source/missing fields)."""

    family = "crisperwhisper"

    def __init__(self, name: str):
        super().__init__(name)
        self.crisper_mode = CRISPER_MODE_DEFAULT
        self.confidence_source = "none"
        self.confidence_missing_fields = ["avg_logprob", "no_speech_prob", "prob"]


def is_crisper_name(name: str) -> bool:
    """Route a ``nyralabs/...`` CrisperWhisper id to the transformers runner (checked before is_whisper_name)."""
    return name.lower().startswith(CRISPER_ORG_PREFIX)


def crisper_label(label: str, mode: str) -> str:
    """The report label with the decoder mode, so verbatim and intended runs never merge as one entrant."""
    suffix = f"mode={mode}"
    return f"{label[:-1]}, {suffix})" if label.endswith(")") else f"{label} ({suffix})"


def crisper_mode(value: str | None) -> str:
    """--crisper-mode, or the default -- saying so when it falls back."""
    if value is None:
        print(f"  --crisper-mode unset: using the default {CRISPER_MODE_DEFAULT!r}", flush=True)
        return CRISPER_MODE_DEFAULT
    return value


def crisper_confidence(words: list[dict]) -> tuple[str, list[str]]:
    """0.4.5 confidence source and missing fields for CrisperWhisper's per-word probabilities.

    The package has no segment avg_logprob or no_speech_prob, so complete per-word probabilities
    are ``partial`` and anything missing is ``none``/partial with the missing field named."""
    any_prob = any(word.get("prob") is not None for word in words)
    all_prob = bool(words) and all(word.get("prob") is not None for word in words)
    source = "partial" if any_prob else "none"
    missing = ["avg_logprob", "no_speech_prob"]
    if not all_prob:
        missing.append("prob")
    return source, missing


def crisper_words_from_result(result: object) -> tuple[list[dict], int]:
    """One CrisperWhisper result -> (harness words, unaligned count).

    Carries a real per-word probability as ``prob`` (never coerces a missing one to 0.0/1.0), drops
    tag-only words so fillers and prompt markers never count as words, and counts words without
    usable timings as unaligned."""
    words: list[dict] = []
    unaligned = 0
    for entry in getattr(result, "words", None) or []:
        raw = getattr(entry, "word", None)
        if not isinstance(raw, str):
            raw = getattr(entry, "text", "")
        cleaned = strip_scoring_tags(str(raw or "")).strip()
        if not cleaned:
            continue
        start, end = getattr(entry, "start", None), getattr(entry, "end", None)
        if not isinstance(start, (int, float)) or not isinstance(end, (int, float)):
            unaligned += 1
            continue
        prob = getattr(entry, "probability", None)
        prob_value = float(prob) if isinstance(prob, (int, float)) and not isinstance(prob, bool) else None
        words.append({"text": cleaned, "start": float(start), "end": float(end), "prob": prob_value})
    return words, unaligned


def run_crisper(model_name: str, videos: list[str], device: str, mode: str | None = None) -> CrisperRun:
    """Transcribe every episode with one CrisperWhisper 2.0 model on the transformers backend, then unload it.

    The package is imported lazily here (its own venv; the [ct2] extra conflicts with faster-whisper).
    Audio longer than 30 s is passed whole to the package's longform continuation path; hotwords are
    never passed (Pro-only, they warn or degrade the standard models)."""
    run = CrisperRun(model_name)
    eff_mode = crisper_mode(mode)
    run.crisper_mode = eff_mode
    run.label = crisper_label(f"{model_name} (fp16)" if device == "cuda" else model_name, eff_mode)
    if eff_mode not in CRISPER_MODES:
        run.error = f"--crisper-mode {eff_mode!r}: expected one of {CRISPER_MODES}"
        print(f"  {model_name}: NOT RUN: {run.error}", flush=True)
        return run
    if model_name.rstrip("/").lower().endswith("_pro"):
        run.error = (
            f"{model_name} is a Pro weights id (commercial licence only); the nyra health "
            "Non-Commercial Research License does not cover Pro weights, refusing to load"
        )
        print(f"  {model_name}: NOT RUN: {run.error}", flush=True)
        return run
    try:
        from crisperwhisper import CrisperWhisperModel  # lazy: own venv, transformers extra
    except ImportError as e:
        run.error = (
            f"crisperwhisper is not installed ({type(e).__name__}: {e}); install crisperwhisper[transformers] in its own venv"
        )
        print(f"  {model_name}: NOT RUN: {run.error}", flush=True)
        return run
    try:
        import torch  # lazy: GPU stack
    except ImportError as e:
        run.error = (
            f"crisperwhisper transformers backend needs torch ({type(e).__name__}: {e}); "
            "install crisperwhisper[transformers] in its own venv"
        )
        print(f"  {model_name}: NOT RUN: {run.error}", flush=True)
        return run
    t_load = time.monotonic()
    try:
        model = CrisperWhisperModel(
            model_name,
            backend="transformers",
            compute_type="float16" if device == "cuda" else "float32",
            device=device,
        )
    except Exception as e:
        _reraise_if_fatal_cuda(e, run)
        run.error = f"{type(e).__name__}: {e}"
        print(f"  {model_name}: LOAD FAILED: {run.error[:150]}", flush=True)
        return run
    run.load_s = round(time.monotonic() - t_load, 1)
    print(f"  {model_name}: mode={eff_mode} backend=transformers longform=continuation", flush=True)
    peak = vram_used_mib() or 0
    for v in videos:
        ep: dict = {"episode": os.path.basename(v), "confidence_source": "none"}
        t0 = time.monotonic()
        try:
            with tempfile.TemporaryDirectory() as td:
                wav = _extract_dub_wav(v, td)
                if wav is None:
                    ep["error"] = "no-eng-dub-or-extract-failed"
                else:
                    result = model.transcribe(
                        wav_to_float32(wav),
                        sr=CRISPER_SAMPLE_RATE,
                        language=CRISPER_LANGUAGE,
                        mode=eff_mode,
                        longform_strategy="continuation",
                        word_timestamps=True,
                        word_confidence=True,
                    )
                    text = str(getattr(result, "text", "") or "").strip()
                    ep_words, unaligned = crisper_words_from_result(result)
                    if not text and ep_words:
                        text = " ".join(word["text"] for word in ep_words)
                    ep_conf, _ep_missing = crisper_confidence(ep_words)
                    ep["confidence_source"] = ep_conf
                    ep["timing"] = "word" if ep_words else "text"
                    ep["segments"] = 1 if text else 0
                    ep["text"] = text
                    ep["unaligned_words"] = unaligned
                    run.has_timestamps = run.has_timestamps or bool(ep_words)
                    run.words.extend(ep_words)
                    if text:
                        run.segments.append({"text": text})
                    else:
                        ep["error"] = "empty-transcript"
        except Exception as e:
            _reraise_if_fatal_cuda(e, run)
            ep["error"] = f"{type(e).__name__}: {e}"
        ep["wall_s"] = round(time.monotonic() - t0, 1)
        if device == "cuda":
            torch.cuda.empty_cache()
        peak = max(peak, vram_used_mib() or 0)
        run.episodes.append(ep)
        status = f"ERROR: {ep['error'][:80]}" if "error" in ep else f"ok, {ep.get('timing', 'text')} timings"
        print(f"  {model_name}: {ep['episode'][:50]} {ep['wall_s']}s [{status}]", flush=True)
    run.peak_vram_mib = peak
    run.confidence_source, run.confidence_missing_fields = crisper_confidence(run.words)
    # Full offload, then prove it: the next entrant must get the whole card.
    del model
    gc.collect()
    if device == "cuda":
        torch.cuda.empty_cache()
    time.sleep(3)
    return run


# ------------------------------------------------------ OpenAI-compatible transcription API entrant
#
# `--models api:<model>` sends each chunk of the episode's audio to an OpenAI-compatible
# POST <base>/audio/transcriptions endpoint (OpenRouter by default). Stdlib HTTP only (urllib), so the harness stays
# import-light. Sources, read 2026-12-14:
#   OpenRouter STT guide  https://openrouter.ai/docs/guides/overview/multimodal/stt  ("OpenAI-Compatible Multipart
#     Requests": fields file, model, language, response_format json|verbose_json, timestamp_granularities[]; multipart
#     uploads "limited to 25 MB, the same cap OpenAI enforces"; "upstream providers time out after 60 seconds per request";
#     verbose_json gives `segments` [start, end, text] and, with timestamp_granularities[]=word, `words` [word, start, end];
#     "Providers that do not return structured output reject verbose_json with a 400").
#   OpenRouter limits     https://openrouter.ai/docs/api_reference/limits  (`:free`: 20 requests/minute, 50/day, or
#     1000/day with at least 10 credits purchased; on 429, "Retry with exponential backoff ... Honor the Retry-After header").
#   OpenAI reference      https://developers.openai.com/api/reference/resources/audio/subresources/transcriptions/methods/create
#     (multipart file + model; timestamp_granularities needs response_format=verbose_json).
API_PREFIX = "api:"
API_BASE_DEFAULT = "https://openrouter.ai/api/v1"
API_KEY_ENV_DEFAULT = "OPENROUTER_API_KEY"
API_LANGUAGE = "en"  # the pipeline only ever transcribes the English dub, as COHERE_LANGUAGE
API_MULTIPART_MAX_BYTES = 25_000_000  # "25 MB", read as the smaller decimal megabyte
_WAV_BYTES_PER_S = 16000 * 2  # the harness's own 16 kHz mono s16le extraction
_MULTIPART_HEADROOM = 64 * 1024  # wav header, form fields and boundaries
API_MAX_CHUNK_S = float((API_MULTIPART_MAX_BYTES - _MULTIPART_HEADROOM) // _WAV_BYTES_PER_S)  # 779 s
# 300 s: 9.6 MB, well under the 25 MB cap, and the request count per episode stays inside a free daily quota for a few
# episodes (a 24-minute episode is 5 requests, a 142-minute film 29). Whether a provider finishes 300 s of audio inside
# its 60 s upstream timeout is not documented: a timeout is retried, and a model that keeps timing out needs a smaller
# --api-chunk-s.
API_CHUNK_S_DEFAULT = 300.0
API_TIMEOUT_S = 180  # our own socket timeout; the upstream one is 60 s, plus upload time
API_MAX_RETRIES = 5
API_BACKOFF_BASE_S = 2.0
API_BACKOFF_CAP_S = 120.0
API_RETRY_AFTER_MAX_S = 300.0  # a longer Retry-After is a quota, not a blip: fail now rather than block for hours
_TIMING_RANK = {"word": 0, "segment": 1, "text": 2}  # coarsest wins when an episode's chunks differ


class ApiRun(NemoRun):
    """Result record for one OpenAI-compatible API entrant: the NemoRun shape, plus per-episode ``timing`` (word,
    segment or text), ``unaligned_words``, ``retries`` and ``wait_s`` (backoff sleeps, which ``wall_s`` includes)."""

    family = "openai-compatible-api"


class ApiError(Exception):
    """A request that did not produce a transcript; ``status`` is the last HTTP status (None for a network error)."""

    def __init__(self, message: str, status: int | None = None, retries: int = 0, waited: float = 0.0):
        super().__init__(message)
        self.status, self.retries, self.waited = status, retries, waited


class ApiVerboseRejected(ApiError):
    """A 400 to a verbose_json request: the model may only return text."""


class ApiAuthError(ApiError):
    """401/402/403: every further request would fail the same way, so the entrant stops."""


class ApiRateLimited(ApiError):
    """A 429 that outlasted the retries or asked to wait past API_RETRY_AFTER_MAX_S: the entrant stops, so the rest of the
    quota is not spent on episodes that would fail the same way."""


class ApiIncompleteResponse(ApiError):
    """A 200 response whose candidate finished without STOP (truncated, blocked or missing finishReason): the chunk is not
    a complete transcript, so it must not be cached and a rerun retries it."""


class GeminiRepetitionLoop(ApiIncompleteResponse):
    """A Gemini chunk response that degenerated into a line-repetition loop (issue #140): every line twice, then one word
    repeated to the end, finishing MAX_TOKENS after only 792 output tokens of a 262144 cap. A subclass of
    ApiIncompleteResponse, so the failed-chunk capture and the stop-the-run handling stay exactly today's."""


def is_api_name(name: str) -> bool:
    """An ``api:<model>`` entry. Checked before every router but moss: ``api:openai/whisper-large-v3`` would otherwise go to
    faster-whisper and ``api:cohere/transcribe-2`` to NeMo."""
    return name.startswith(API_PREFIX)


def api_model(name: str) -> str:
    """The provider's model id: the entry without its ``api:`` prefix (``fish-audio/transcribe-2-pro:free`` keeps ``:free``)."""
    return name[len(API_PREFIX) :]


def _api_default(value, default, flag: str, unit: str = ""):
    if value is None:
        print(
            f"  {flag} unset: using the default {default:g}{unit}"
            if isinstance(default, float)
            else f"  {flag} unset: using the default {default}",
            flush=True,
        )
        return default
    return value


def retry_after_s(value: str | None, now: float | None = None) -> float | None:
    """Retry-After as seconds: delta-seconds or an HTTP-date (RFC 9110 10.2.3). None when absent or unreadable."""
    if not value:
        return None
    value = value.strip()
    if value.isdigit():
        return float(value)
    try:
        import email.utils

        when = email.utils.parsedate_to_datetime(value)
    except (TypeError, ValueError, IndexError):
        return None
    if when is None:
        return None
    return max(0.0, when.timestamp() - (time.time() if now is None else now))


def _multipart(fields: list[tuple[str, str]], filename: str, data: bytes, file_field: str = "file") -> tuple[bytes, str]:
    """A multipart/form-data body: the text fields in order, then the audio under ``file_field``."""
    import uuid

    boundary = "dubtitlerr-" + uuid.uuid4().hex
    out = bytearray()
    for name, value in fields:
        out += f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode()
    out += (
        f'--{boundary}\r\nContent-Disposition: form-data; name="{file_field}"; '
        f'filename="{filename}"\r\nContent-Type: audio/wav\r\n\r\n'
    ).encode()
    out += data + f"\r\n--{boundary}--\r\n".encode()
    return bytes(out), f"multipart/form-data; boundary={boundary}"


def urllib_transport(url: str, headers: dict, body: bytes, timeout: float) -> tuple[int, dict, bytes]:
    """POST with the stdlib. An HTTP error status is returned, not raised; a network error or timeout raises.
    Redirects are never followed: urllib would replay the request at the Location host, Authorization included."""
    import urllib.error
    import urllib.request

    class _NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            return None

    opener = urllib.request.build_opener(_NoRedirect)
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with opener.open(req, timeout=timeout) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers or {}), e.read() or b""


def _redact(text: str, key: str) -> str:
    return text.replace(key, "***") if key else text


def _error_text(body: bytes, key: str) -> str:
    """The provider's error message or the raw body, cut short and key-free.

    Handles OpenRouter's ``{"error": {"message"}}`` and Fish's ``{"message", "code"}`` shape."""
    try:
        doc = json.loads(body)
    except ValueError:
        doc = None
    msg = None
    if isinstance(doc, dict):
        err = doc.get("error")
        if isinstance(err, dict):
            msg = err.get("message")
        elif isinstance(err, str):
            msg = err
        if not isinstance(msg, str) or not msg:
            raw_msg = doc.get("message")
            if isinstance(raw_msg, str) and raw_msg:
                code = doc.get("code")
                msg = f"{raw_msg} ({code})" if isinstance(code, str) and code else raw_msg
    text = msg if isinstance(msg, str) else body.decode("utf-8", "replace")
    return _redact(text.strip(), key)[:200]


def _hosted_retry_delay_s(attempt: int, rng, retry_after: float | None = None) -> float:
    """Shared hosted-entrant retry delay: Retry-After when given, else exponential backoff with full jitter [step/2, step]."""
    if retry_after is not None:
        return retry_after
    step = min(API_BACKOFF_CAP_S, API_BACKOFF_BASE_S * 2**attempt)
    return step * (0.5 + rng.random() / 2)


def _request_json(
    url: str,
    headers: dict,
    body: bytes,
    *,
    key: str,
    transport,
    sleep,
    rng,
    log,
    verbose_json_on_400: bool = False,
    timeout: float = API_TIMEOUT_S,
    ambiguous_timeout_retries: int | None = 1,
) -> tuple[dict, int, float]:
    """POST a prepared body and parse a 200 JSON response, shared by the API and Gemini entrants.

    Retries 429, 5xx and pre-send connection errors with exponential backoff and full-range jitter in [step/2, step],
    honouring Retry-After; raises an ApiError subclass otherwise. Redirects are refused (urllib_transport never follows
    one; a 3xx returned by an injected transport is a non-retried ApiError). URLError (DNS, connect refused, connect
    timeout) is pre-send and keeps the normal retry count. Any other OSError or TimeoutError is a read timeout or a
    connection drop after upload (bytes already sent, so a re-send may be billed twice): with
    ``ambiguous_timeout_retries`` set, at most that many re-sends are made across both classes and each is logged at
    WARNING."""
    retries, waited = 0, 0.0
    ambiguous_left = ambiguous_timeout_retries
    while True:
        status, hdrs, data, reason = None, {}, b"", ""
        try:
            status, hdrs, data = transport(url, headers, body, timeout)
        except URLError as e:  # DNS, connect refused or connect timeout: nothing was sent
            reason = _redact(f"{type(e).__name__}: {e}", key)[:200]
        except OSError as e:  # TimeoutError, RemoteDisconnected, ConnectionResetError, ...
            reason = _redact(f"{type(e).__name__}: {e}", key)[:200]
            if ambiguous_left is not None:
                if ambiguous_left <= 0:
                    raise ApiError(
                        f"connection lost or timed out after upload (possible double charge; re-send already used): {reason}",
                        None,
                        retries,
                        waited,
                    ) from None
                ambiguous_left -= 1
                retries += 1
                log(f"WARNING: connection lost or timed out after upload (possible double charge); re-sending once ({reason})")
                continue
        if status == 200:
            try:
                return json.loads(data), retries, waited
            except ValueError as e:
                raise ApiError(f"HTTP 200 with a body that is not JSON: {e}", 200, retries, waited) from None
        if status is not None:
            if 300 <= status < 400:
                raise ApiError(f"HTTP {status}: redirect refused", status, retries, waited)
            reason = f"HTTP {status}: {_error_text(data, key)}"
            if status == 400 and verbose_json_on_400 and "keyterms" not in reason.casefold():
                # Fish strict validation returns 400 naming keyterms on a parameter error; that is not a
                # refusal of verbose_json, so fail the chunk rather than downgrading later requests to json.
                raise ApiVerboseRejected(reason, status, retries, waited)
            if status in (401, 402, 403):
                raise ApiAuthError(reason, status, retries, waited)
            if status != 429 and status < 500:
                raise ApiError(reason, status, retries, waited)
        headers_lc = {k.lower(): v for k, v in (hdrs or {}).items()}
        hint = retry_after_s(headers_lc.get("retry-after"))
        if hint is not None and hint > API_RETRY_AFTER_MAX_S:
            raise ApiRateLimited(
                f"{reason} (Retry-After {hint:.0f}s exceeds {API_RETRY_AFTER_MAX_S:.0f}s)", status, retries, waited
            )
        if retries >= API_MAX_RETRIES:
            kind = ApiRateLimited if status == 429 else ApiError
            raise kind(f"{reason} (gave up after {retries} retries)", status, retries, waited)
        delay = _hosted_retry_delay_s(retries, rng, hint)
        retries += 1
        log(f"retry {retries}/{API_MAX_RETRIES} in {delay:.1f}s ({reason})")
        sleep(delay)
        waited += delay


def api_request_chunk(
    url: str,
    model: str,
    key_env: str,
    wav_path: str,
    response_format: str,
    *,
    transport,
    sleep,
    rng,
    log,
    timeout: float = API_TIMEOUT_S,
) -> tuple[dict, int, float]:
    """One multipart chunk request -> (response JSON, retries, seconds waited).

    The key is read from ``key_env`` here, where the Authorization header is built, so the secret value never leaves
    this call: the shared runner passes only the variable name."""
    key = os.environ.get(key_env, "")
    fields = [("model", model), ("language", API_LANGUAGE), ("response_format", response_format)]
    if response_format == "verbose_json":
        fields += [("timestamp_granularities[]", "word"), ("timestamp_granularities[]", "segment")]
    with open(wav_path, "rb") as f:
        body, ctype = _multipart(fields, os.path.basename(wav_path), f.read())
    if len(body) > API_MULTIPART_MAX_BYTES:
        raise ApiError(f"request of {len(body)} bytes exceeds the 25 MB multipart cap")
    headers = {"Authorization": f"Bearer {key}", "Content-Type": ctype, "Accept": "application/json"}
    return _request_json(
        url,
        headers,
        body,
        key=key,
        transport=transport,
        sleep=sleep,
        rng=rng,
        log=log,
        verbose_json_on_400=response_format == "verbose_json",
        timeout=timeout,
    )


def parse_api_response(doc: dict, offset: float) -> dict:
    """One chunk's response -> {text, words, segments, timing, unaligned} on the episode timeline.

    ``words`` keeps only words with both times (the harness's ``text`` key, OpenAI's ``word``); a word without them is
    counted in ``unaligned``, as the Cohere entrant counts its aligner's misses. Without words, timed ``segments`` set the
    timing. With neither, every word of the text is unaligned: it cannot become a cue."""
    text = str(doc.get("text") or "").strip()
    words, unaligned = [], 0
    for w in doc.get("words") or []:
        st, en = (w.get("start"), w.get("end")) if isinstance(w, dict) else (None, None)
        if not isinstance(st, (int, float)) or not isinstance(en, (int, float)):
            unaligned += 1
            continue
        words.append({"text": str(w.get("word", "")).strip(), "start": float(st) + offset, "end": float(en) + offset})
    segments = []
    for sg in doc.get("segments") or []:
        if isinstance(sg, dict) and isinstance(sg.get("start"), (int, float)) and isinstance(sg.get("end"), (int, float)):
            seg_text = str(sg.get("text") or "").strip()
            if seg_text:
                segments.append({"text": seg_text, "start": float(sg["start"]) + offset, "end": float(sg["end"]) + offset})
    if words:
        timing = "word"
    elif segments:
        timing = "segment"
    else:
        timing = "text"
        unaligned = len(normalise_words(text))
    if not segments and text:
        segments = [{"text": text}]
    return {"text": text, "words": words, "segments": segments, "timing": timing, "unaligned": unaligned}


class _ApiCache:
    """Append-only JSONL beside --out (the house idiom, unresolved.py): one line per finished chunk and per finished
    episode, so a run cut off by a quota resumes without re-sending what already landed. Keyed by the input file's
    absolute-path hash, base URL, chunking mode/window and chunk length too, because a basename can repeat across folders,
    a chunk index means nothing under another length, and fixed-chunk offsets must never be reused by a silence-cut run.
    Each chunk record also carries its start and end offsets; a record whose offsets differ from the current plan is a
    miss, so a changed silence plan never mixes old-offset chunks with new ones. In fixed mode only, an offset-less
    record written by origin/main is a hit: fixed chunking implies its offsets from the index."""

    def __init__(self, out_path: str, name: str, base: str, chunk_s: float, *, allow_legacy_offsets: bool = False):
        slug = re.sub(r"[^A-Za-z0-9._-]+", "_", name)
        self.path = f"{out_path}.{slug}.jsonl"
        self.base, self.chunk_s = base, chunk_s
        self.allow_legacy_offsets = allow_legacy_offsets
        self.chunks: dict[tuple[str, int], dict] = {}
        self.episodes: dict[str, dict] = {}
        self.pending: dict[tuple[str, int], dict] = {}
        try:
            with open(self.path, encoding="utf-8") as f:
                for line in f:
                    try:
                        rec = json.loads(line)
                    except ValueError:
                        continue  # a torn last line from a killed run
                    if rec.get("base") != base or rec.get("chunk_s") != chunk_s:
                        continue
                    input_key = rec.get("input")
                    if not isinstance(input_key, str):
                        continue
                    if rec.get("kind") == "chunk":
                        if isinstance(rec.get("result"), dict) and "index" in rec:
                            self.chunks[(input_key, rec["index"])] = rec
                    elif rec.get("kind") == "episode":
                        self.episodes[input_key] = rec
                    elif rec.get("kind") == "pending":
                        if "index" in rec:
                            if rec.get("cleared"):
                                self.pending.pop((input_key, rec["index"]), None)
                            else:
                                self.pending[(input_key, rec["index"])] = rec
        except OSError:
            pass

    def _append(self, rec: dict) -> None:
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps({"base": self.base, "chunk_s": self.chunk_s, **rec}) + "\n")

    def get_chunk(self, input_key: str, index: int, start: float, end: float) -> dict | None:
        rec = self.chunks.get((input_key, index))
        if rec is None:
            return None
        rec_start, rec_end = rec.get("start"), rec.get("end")
        if rec_start is None and rec_end is None and self.allow_legacy_offsets:
            return rec["result"]
        if not isinstance(rec_start, (int, float)) or not isinstance(rec_end, (int, float)):
            return None
        if abs(float(rec_start) - start) > 1e-6 or abs(float(rec_end) - end) > 1e-6:
            return None
        return rec["result"]

    def put_chunk(self, input_key: str, index: int, result: dict, start: float, end: float) -> None:
        rec = {"kind": "chunk", "input": input_key, "index": index, "start": start, "end": end, "result": result}
        self.chunks[(input_key, index)] = rec
        self._append(rec)

    def get_pending(self, input_key: str, index: int, start: float, end: float) -> dict | None:
        rec = self.pending.get((input_key, index))
        if rec is None:
            return None
        rec_start, rec_end = rec.get("start"), rec.get("end")
        if not isinstance(rec_start, (int, float)) or not isinstance(rec_end, (int, float)):
            return None
        if abs(float(rec_start) - start) > 1e-6 or abs(float(rec_end) - end) > 1e-6:
            return None
        return rec

    def put_pending(
        self,
        input_key: str,
        index: int,
        start: float,
        end: float,
        *,
        operation: str,
        uri: str,
        object_name: str,
    ) -> None:
        rec = {
            "kind": "pending",
            "input": input_key,
            "index": index,
            "start": start,
            "end": end,
            "operation": operation or "",
            "uri": uri,
            "object_name": object_name,
        }
        self.pending[(input_key, index)] = rec
        self._append(rec)

    def clear_pending(self, input_key: str, index: int) -> None:
        self.pending.pop((input_key, index), None)
        self._append({"kind": "pending", "input": input_key, "index": index, "cleared": True})

    def put_episode(self, input_key: str, ep: dict, words: list, segments: list) -> None:
        self._append({"kind": "episode", "input": input_key, "ep": ep, "words": words, "segments": segments})


def _api_auth_stop(run, ep: dict, e: ApiAuthError, at_chunk: int | None, log) -> str | None:
    """Record an auth failure's episode row; return None when the entrant must fail, else the stop reason.

    A prior episode row (even an error row) counts as a run to report, so only an auth failure with no rows at all marks
    the entrant ``did not load``; after any row the entrant reports ok with its error rows, like the rate-limit path.
    The error text arrives already key-free: the request layer scrubs the secret before an ApiError is raised, so this
    runner (which never holds the key value) logs and reports it unchanged."""
    ep["retries"] += e.retries
    ep["wait_s"] += e.waited
    red = str(e)
    ep["error"] = red if at_chunk is None else f"chunk {at_chunk}: {red}"
    if not run.episodes:
        run.error = red
        log(f"STOPPED: {run.error}")
        return None
    stopped = f"auth failed at {ep['episode']} ({red[:120]})"
    log(f"STOPPED: {stopped}")
    return stopped


def _run_chunked_api(
    name: str,
    videos: list[str],
    *,
    run_class,
    model: str,
    base: str | None,
    base_default: str,
    base_flag: str,
    key_env: str | None,
    key_env_default: str,
    key_flag: str,
    key_optional: bool,
    chunk_s: float | None,
    chunk_default: float,
    chunk_flag: str,
    chunk_max: float,
    out_path: str = "",
    silence_chunks: bool = False,
    cache_suffix: str = "",
    request_fn,
    request_kwargs: dict | None = None,
    parse_fn,
    fallback_note: str,
    speaker_turns: bool = False,
    timeout_s: float | None = None,
    endpoint_path: str = "/audio/transcriptions",
    episode_kwargs_fn=None,
    episode_key_fn=None,
    transport=None,
    sleep=None,
    rng=None,
):
    """One chunk loop for every OpenAI-shaped or Fish entrant (api:, moss:, fish:).

    The retry/backoff/auth-stop/resume machinery lives here once: each entrant only supplies its defaults, its request
    builder and its response parser. ``parse_fn`` takes (doc, offset, log); ``request_fn`` takes (url, model, key_env,
    wav_path, response_format, *, transport, sleep, rng, log, timeout, **request_kwargs) -- the env var NAME, never the
    value: the builder reads the secret where the Authorization header is built, so no variable holding it reaches a
    print, an error row or the report. ``episode_kwargs_fn(video)`` supplies per-episode request kwargs (Fish keyterms)
    and ``episode_key_fn(video, kwargs)`` appends a cache-key salt when those kwargs change the output."""
    import hashlib
    import random

    transport = transport or urllib_transport
    sleep = sleep or time.sleep
    rng = rng or random.Random()
    request_kwargs = dict(request_kwargs or {})
    run = run_class(name)
    base = _api_default(base, base_default, base_flag).rstrip("/")
    key_env = _api_default(key_env, key_env_default, key_flag)
    chunk_s = float(_api_default(chunk_s, chunk_default, chunk_flag, " s"))
    timeout_s = API_TIMEOUT_S if timeout_s is None else float(timeout_s)
    run.api_base = base
    # The secret value never lives in this runner: presence is a bool, and request_fn gets only the env var NAME and
    # reads the value where the Authorization header is built. Nothing this scope prints, stores or reports can carry it.
    has_key = bool(os.environ.get(key_env, ""))
    if not has_key and not key_optional:
        # Fixed wording naming the CLI flag, never the env var NAME: interpolating key_env here would carry the
        # configured secret name into the NOT-RUN print, the entrant error and the verdict report (CodeQL
        # clear-text logging of sensitive information). The NAME is read only where the key itself is read.
        if key_flag == "--moss-key-env":
            run.error = "the API key environment variable named by --moss-key-env is unset or empty"
        else:
            run.error = "the API key environment variable named by --api-key-env is unset or empty"
    elif not 1.0 <= chunk_s <= chunk_max:
        run.error = f"{chunk_flag} {chunk_s:g} is outside 1..{chunk_max:g} s (the 25 MB multipart cap on 16 kHz wav)"
    if run.error:
        print(f"  {name}: NOT RUN: {run.error}", flush=True)
        return run
    url = f"{base}{endpoint_path}"
    silence_min_s = chunk_s * 0.8
    # Fixed mode keeps the exact pre-chunking-mode base, so caches written before the silence
    # flag existed still match and resume; only a silence-cut run (or a parser suffix) changes it.
    cache_base = base
    if silence_chunks:
        cache_base += f"|chunking=silence|min={silence_min_s:g}|max={chunk_s:g}"
    if cache_suffix:
        cache_base += f"|{cache_suffix}"
    cache = _ApiCache(out_path, name, cache_base, chunk_s, allow_legacy_offsets=not silence_chunks) if out_path else None
    auth_note = "key from environment" if has_key else "no key"
    print(
        f"  {name}: POST {url} model={model} {auth_note} language={API_LANGUAGE} chunk={chunk_s:g}s "
        f"mode={'silence' if silence_chunks else 'fixed'} "
        + (f"results -> {cache.path}" if cache else "no --out: results are not persisted per episode"),
        flush=True,
    )
    response_format = "verbose_json"
    stopped = ""

    def log(msg: str) -> None:
        # No redaction here on purpose: every message reaching this log is built from constants or from request-layer
        # errors the request builder already scrubbed, and the secret value is not in scope to leak.
        print(f"  {name}: {msg}", flush=True)

    for v in videos:
        response_format = "verbose_json"  # a verbose_json fallback never leaks into the next episode
        ep: dict = {"episode": os.path.basename(v)}
        episode_kwargs = dict(request_kwargs)
        if episode_kwargs_fn is not None:
            episode_kwargs.update(episode_kwargs_fn(v) or {})
        input_key = hashlib.sha256(os.path.abspath(v).encode("utf-8")).hexdigest()
        if episode_key_fn is not None:
            salt = episode_key_fn(v, episode_kwargs)
            if salt:
                input_key = f"{input_key}:{salt}"
        done = cache.episodes.get(input_key) if cache else None
        if done and "error" not in done["ep"]:
            ep = {**done["ep"], "resumed": True}
            run.words.extend(done["words"])
            run.segments.extend(done["segments"])
            run.episodes.append(ep)
            log(f"{ep['episode'][:50]} resumed from {cache.path}")
            continue
        if stopped:  # the same fields as every episode row, so print_verdict and --report-only read it
            ep.update(error=f"not-run: {stopped}", wall_s=0.0, retries=0, wait_s=0.0)
            run.episodes.append(ep)
            continue
        t0 = time.monotonic()
        ep.update(retries=0, wait_s=0.0)
        results: list[dict] = []
        bounds: list[tuple[float, float]] = []  # per-chunk (start, end) on the episode timeline, for speaker turns
        at_chunk: int | None = None  # which chunk an error row names
        try:
            with tempfile.TemporaryDirectory() as td:
                wav = _extract_dub_wav(v, td)
                if wav is None:
                    raise ApiError("no-eng-dub-or-extract-failed")
                chunk_kwargs = {"min_s": silence_min_s} if silence_chunks else {}
                for index, (offset, chunk_path) in enumerate(chunk_wav(wav, chunk_s, td, **chunk_kwargs)):
                    at_chunk = index
                    end = _chunk_end_s(offset, chunk_path)
                    cached = cache.get_chunk(input_key, index, offset, end) if cache else None
                    if cached is not None:
                        results.append(cached)
                        bounds.append((offset, end))
                        continue
                    while True:
                        try:
                            doc, retries, waited = request_fn(
                                url,
                                model,
                                key_env,
                                chunk_path,
                                response_format,
                                transport=transport,
                                sleep=sleep,
                                rng=rng,
                                log=log,
                                timeout=timeout_s,
                                **episode_kwargs,
                            )
                            break
                        except ApiVerboseRejected as e:
                            ep["retries"] += e.retries
                            ep["wait_s"] += e.waited
                            log(f"verbose_json refused ({e}); {fallback_note} from here on")
                            response_format = "json"
                    ep["retries"] += retries
                    ep["wait_s"] += waited
                    result = parse_fn(doc, offset, log)
                    results.append(result)
                    bounds.append((offset, end))
                    if cache:
                        cache.put_chunk(input_key, index, result, offset, end)
        except ApiAuthError as e:
            stopped_auth = _api_auth_stop(run, ep, e, at_chunk, log)
            if stopped_auth is None:
                return run
            stopped = stopped_auth
        except ApiError as e:
            ep["retries"] += e.retries
            ep["wait_s"] += e.waited
            ep["error"] = str(e) if at_chunk is None else f"chunk {at_chunk}: {str(e)}"
            if isinstance(e, ApiRateLimited):
                stopped = f"rate limited at {ep['episode']} ({str(e)[:120]})"
        except Exception as e:
            ep["error"] = f"{type(e).__name__}: {e}"
        ep["wall_s"] = round(time.monotonic() - t0, 1)
        ep["wait_s"] = round(ep["wait_s"], 1)
        ep_words = [w for r in results for w in r["words"]]
        ep_segments = [s for r in results for s in r["segments"]]
        if speaker_turns:
            # Speaker ids are per chunk (each server request is labelled on its own), so turns use the
            # granite turn shape per chunk, and the chunk spans ride alongside for #134. Both keys land on
            # every episode: a response with no speaker ids still gives the chunk spans, with no turns.
            ep_speakers: list[dict] = []
            ep_chunks: list[dict] = []
            for index, ((start, end), r) in enumerate(zip(bounds, results, strict=False)):
                raw_turns = r.get("speaker_turns") or []
                if raw_turns:
                    for turn in raw_turns:
                        if not isinstance(turn, dict):
                            continue
                        speaker = turn.get("speaker")
                        if not isinstance(speaker, str) or not speaker:
                            continue  # match granite_speaker_turns: a speakerless turn is never emitted
                        t_start, t_end, t_text = turn.get("start"), turn.get("end"), turn.get("text")
                        if not (isinstance(t_start, (int, float)) and isinstance(t_end, (int, float)) and t_text):
                            continue
                        ep_speakers.append(
                            {
                                "speaker": speaker,
                                "start": t_start,
                                "end": t_end,
                                "text": t_text,
                                "chunk": index,
                                "chunk_start": round(start, 3),
                                "chunk_end": round(end, 3),
                            }
                        )
                else:
                    timed = [
                        s
                        for s in r["segments"]
                        if isinstance(s.get("start"), (int, float)) and isinstance(s.get("end"), (int, float)) and s.get("text")
                    ]
                    ep_speakers.extend(
                        granite_speaker_turns(
                            [{"text": s["text"], "start": s["start"], "end": s["end"]} for s in timed],
                            [s.get("speaker") for s in timed],
                            chunk=index,
                            chunk_start=start,
                            chunk_end=end,
                        )
                    )
                ep_chunks.append({"start": round(start, 3), "end": round(end, 3)})
            ep["speakers"] = ep_speakers
            ep["chunks"] = ep_chunks
        if "error" not in ep:
            text = " ".join(r["text"] for r in results if r["text"])
            ep["text"] = text
            ep["segments"] = len(ep_segments)
            ep["unaligned_words"] = sum(r["unaligned"] for r in results)
            if any("unreadable" in r for r in results):
                ep["unreadable_lines"] = sum(r.get("unreadable", 0) for r in results)
            ep["timing"] = max((r["timing"] for r in results), key=_TIMING_RANK.__getitem__, default="text")
            if not text:
                ep["error"] = "empty-transcript"
            else:
                run.words.extend(ep_words)
                run.segments.extend(ep_segments)
                run.has_timestamps = run.has_timestamps or bool(ep_words)
        if cache:
            cache.put_episode(input_key, ep, ep_words if "error" not in ep else [], ep_segments if "error" not in ep else [])
        run.episodes.append(ep)
        status = f"ERROR: {ep['error'][:80]}" if "error" in ep else f"ok, {ep['timing']} timings"
        log(f"{ep['episode'][:50]} {ep['wall_s']}s ({ep['retries']} retries, {ep['wait_s']}s waiting) [{status}]")
    return run


def run_api(
    name: str,
    videos: list[str],
    api_base: str | None = None,
    api_key_env: str | None = None,
    chunk_s: float | None = None,
    out_path: str = "",
    silence_chunks: bool = False,
    transport=None,
    sleep=None,
    rng=None,
) -> ApiRun:
    """Transcribe every episode through an OpenAI-compatible transcription endpoint, chunk by chunk.

    The key is read from the environment variable named by --api-key-env inside the request builder, where the
    Authorization header is built: the shared runner only ever sees the variable name, never the value, so no log
    line, error row or cached record can carry it (request-layer errors are scrubbed of the secret before raising)."""
    return _run_chunked_api(
        name,
        videos,
        run_class=ApiRun,
        model=api_model(name),
        base=api_base,
        base_default=API_BASE_DEFAULT,
        base_flag="--api-base",
        key_env=api_key_env,
        key_env_default=API_KEY_ENV_DEFAULT,
        key_flag="--api-key-env",
        key_optional=False,
        chunk_s=chunk_s,
        chunk_default=API_CHUNK_S_DEFAULT,
        chunk_flag="--api-chunk-s",
        chunk_max=API_MAX_CHUNK_S,
        out_path=out_path,
        silence_chunks=silence_chunks,
        request_fn=api_request_chunk,
        parse_fn=lambda doc, offset, log: parse_api_response(doc, offset),
        fallback_note="asking for plain json (text, no timings)",
        transport=transport,
        sleep=sleep,
        rng=rng,
    )


# ---------------------------------------------------------- MOSS-Transcribe-Diarize entrant
#
# `--models moss:<model>` transcribes through an operator-run MOSS-Transcribe-Diarize server
# (SGLang or vLLM) exposing the OpenAI-compatible /v1/audio/transcriptions endpoint. Docs read 2026-12-15:
#   Model card  https://huggingface.co/OpenMOSS-Team/MOSS-Transcribe-Diarize
#     a 0.9B joint ASR+diarization model, Apache-2.0, 50+ languages; a single pass handles up
#     to 90 minutes of audio; each span prints as [start][Sxx]text[end], with the speaker ids
#     (S01, S02, ...) assigned relative to that input only.
#   Serving  https://github.com/OpenMOSS/MOSS-Transcribe-Diarize
#     SGLang (recommended) and a pinned vLLM nightly; SGLang's omni endpoint returns parsed
#     speaker segments under response_format=verbose_json, while response_format=json returns
#     the plain canonical text; the long-audio curl example passes a 65536 generation budget.
MOSS_PREFIX = "moss:"
MOSS_BASE_DEFAULT = "http://localhost:8000"
MOSS_KEY_ENV_DEFAULT = "MOSS_API_KEY"
# 600 s: far inside the model's own 90-minute single-pass window, so chunking here only bounds per-request
# latency/memory; the hard cap stays the 25 MB multipart one the endpoint shape shares with api:.
MOSS_CHUNK_S_DEFAULT = 600.0
MOSS_MAX_NEW_TOKENS_DEFAULT = 65536  # the card's long-audio curl example generation budget


class MossRun(ApiRun):
    """Result record for one MOSS-Transcribe-Diarize entrant: the ApiRun shape, plus the server-side generation
    budget; speaker ids are per chunk (each server request is labelled on its own -- see the print_verdict CAVEAT)."""

    family = "moss-transcribe-diarize"

    def __init__(self, name: str):
        super().__init__(name)
        self.moss_chunk_s: float = 0.0
        self.moss_max_new_tokens: int = 0


def is_moss_name(name: str) -> bool:
    """Route a ``moss:<model>`` entry to the MOSS-Transcribe-Diarize runner. Checked before every other router:
    a moss: model id can look like any other family (``moss:openai/whisper-large-v3``)."""
    return name.startswith(MOSS_PREFIX)


def moss_model(name: str) -> str:
    """The model id the server loads: the entry without its ``moss:`` prefix."""
    return name[len(MOSS_PREFIX) :]


def moss_label(name: str, chunk_s: float, max_new_tokens: int) -> str:
    """The report label: the entrant plus the two settings that change its output."""
    return f"{name} (chunk={chunk_s:g}s, max_new_tokens={max_new_tokens})"


_MOSS_OPEN = re.compile(r"\s*\[(\d+(?:\.\d+)?)\](?:\[S(\d+)\])?\s*")
_MOSS_END = re.compile(r"\[(\d+(?:\.\d+)?)\](?=\s*(?:\[|$))")


def _parse_moss_spans(text: str, log) -> tuple[list[dict], int, int]:
    """One canonical-text response -> (segments, unaligned words, unreadable lines).

    Spans print as ``[start][Sxx]text[end]`` (the model card's own format); several spans may share one line. A span
    without ``[Sxx]`` keeps its times but no speaker key; one without an end marker, or with an end before its start,
    keeps its text untimed and its words count as unaligned. Anything else on a line is unreadable: counted, logged,
    never silently dropped."""
    segments: list[dict] = []
    unaligned, unreadable = 0, 0
    for lineno, line in enumerate(text.splitlines()):
        rest = line.strip()
        if not rest:
            continue
        while rest:
            opened = _MOSS_OPEN.match(rest)
            if not opened:
                unreadable += 1
                unaligned += len(normalise_words(rest))
                log(f"line {lineno}: unreadable, skipping: {rest[:80]}")
                break
            start, speaker = float(opened.group(1)), opened.group(2)
            after = rest[opened.end() :]
            closed = _MOSS_END.search(after)
            if closed is None:
                body = after.strip()
                if not body:
                    unreadable += 1
                    log(f"line {lineno}: empty span, skipping: {rest[:80]}")
                else:
                    seg: dict = {"text": body}
                    if speaker is not None:
                        seg["speaker"] = f"S{speaker}"
                    segments.append(seg)
                    unaligned += len(normalise_words(body))
                    log(f"line {lineno}: no end timestamp (unclosed span), keeping text untimed: {body[:80]}")
                break
            end = float(closed.group(1))
            body = after[: closed.start()].strip()
            rest = after[closed.end() :]
            if not body:
                unreadable += 1
                log(f"line {lineno}: empty span, skipping")
                continue
            if end < start:
                seg = {"text": body}
                if speaker is not None:
                    seg["speaker"] = f"S{speaker}"
                segments.append(seg)
                unaligned += len(normalise_words(body))
                log(f"line {lineno}: end {end:g} < start {start:g} (backwards), keeping text untimed: {body[:80]}")
                continue
            seg = {"text": body, "start": start, "end": end}
            if speaker is not None:
                seg["speaker"] = f"S{speaker}"
            segments.append(seg)
    return segments, unaligned, unreadable


def parse_moss_response(doc: dict, offset: float, log=None) -> dict:
    """One chunk response -> the parse_api_response shape, with per-segment speaker ids kept.

    A server that returns parsed speaker segments (SGLang's omni endpoint under response_format=verbose_json) lands
    here with times and ``speaker`` keys; anything else falls back to the canonical ``[start][Sxx]text[end]`` spans."""
    if log is None:
        log = lambda msg: print(msg, flush=True)  # noqa: E731
    text = str(doc.get("text") or "").strip()
    raw_segments = doc.get("segments") if isinstance(doc.get("segments"), list) else []
    if any(
        isinstance(s, dict) and isinstance(s.get("start"), (int, float)) and isinstance(s.get("end"), (int, float))
        for s in raw_segments
    ):
        words, unaligned, unreadable = [], 0, 0
        for w in doc.get("words") or []:
            st, en = (w.get("start"), w.get("end")) if isinstance(w, dict) else (None, None)
            if not isinstance(st, (int, float)) or not isinstance(en, (int, float)):
                unaligned += 1
                continue
            words.append({"text": str(w.get("word", "")).strip(), "start": float(st) + offset, "end": float(en) + offset})
        segments = []
        for sg in raw_segments:
            if not isinstance(sg, dict):
                unreadable += 1
                log(f"unreadable segment entry, skipping: {str(sg)[:80]}")
                continue
            seg_text = str(sg.get("text") or "").strip()
            if not seg_text:
                unreadable += 1
                log("segment entry without text, skipping")
                continue
            st, en = sg.get("start"), sg.get("end")
            if isinstance(st, (int, float)) and isinstance(en, (int, float)):
                seg = {"text": seg_text, "start": float(st) + offset, "end": float(en) + offset}
            else:
                seg = {"text": seg_text}
                unaligned += len(normalise_words(seg_text))
            speaker = sg.get("speaker")
            if isinstance(speaker, str) and speaker:
                seg["speaker"] = speaker
            segments.append(seg)
        if words:
            timing = "word"
        elif any("start" in s for s in segments):
            timing = "segment"
        else:
            timing = "text"
            unaligned = len(normalise_words(text))
        if not segments and text:
            segments = [{"text": text}]
        return {
            "text": text,
            "words": words,
            "segments": segments,
            "timing": timing,
            "unaligned": unaligned,
            "unreadable": unreadable,
        }
    spans, span_unaligned, unreadable = _parse_moss_spans(text, log)
    segments = []
    for sp in spans:
        seg = {"text": sp["text"]}
        if "start" in sp:
            seg["start"], seg["end"] = sp["start"] + offset, sp["end"] + offset
        if "speaker" in sp:
            seg["speaker"] = sp["speaker"]
        segments.append(seg)
    if spans:
        # The response text IS the spans (tags, timestamps and all): the report text is the bare words they carry,
        # so tags and timestamps never reach scoring, wer_vs_ref or the hand-read transcript.
        text = " ".join(sp["text"] for sp in spans)
        timing = "segment" if any("start" in s for s in segments) else "text"
        unaligned = span_unaligned if timing == "segment" else len(normalise_words(text))
    else:
        # No valid span: the raw text is only unreadable lines -- never let it reach WER or the report text.
        text = ""
        timing = "text"
        unaligned = span_unaligned
    return {"text": text, "words": [], "segments": segments, "timing": timing, "unaligned": unaligned, "unreadable": unreadable}


def moss_request_chunk(
    url: str,
    model: str,
    key_env: str,
    wav_path: str,
    response_format: str,
    *,
    max_new_tokens: int,
    transport,
    sleep,
    rng,
    log,
    timeout: float,
) -> tuple[dict, int, float]:
    """One multipart chunk request -> (response JSON, retries, seconds waited).

    The same /v1/audio/transcriptions shape as api_request_chunk, plus the server-side generation budget (a form
    field; a server that does not take it ignores unknown fields) and an optional key: an operator-run server on
    localhost usually takes none, so no Authorization header is sent when the key is empty. The key is read from
    ``key_env`` here, where the header is built, so the secret value never leaves this call."""
    key = os.environ.get(key_env, "")
    fields = [
        ("model", model),
        ("language", API_LANGUAGE),
        ("response_format", response_format),
        ("max_new_tokens", str(max_new_tokens)),
    ]
    if response_format == "verbose_json":
        fields += [("timestamp_granularities[]", "word"), ("timestamp_granularities[]", "segment")]
    with open(wav_path, "rb") as f:
        body, ctype = _multipart(fields, os.path.basename(wav_path), f.read())
    if len(body) > API_MULTIPART_MAX_BYTES:
        raise ApiError(f"request of {len(body)} bytes exceeds the 25 MB multipart cap")
    headers = {"Content-Type": ctype, "Accept": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    return _request_json(
        url,
        headers,
        body,
        key=key,
        transport=transport,
        sleep=sleep,
        rng=rng,
        log=log,
        verbose_json_on_400=response_format == "verbose_json",
        timeout=timeout,
    )


def run_moss(
    name: str,
    videos: list[str],
    moss_base: str | None = None,
    moss_key_env: str | None = None,
    chunk_s: float | None = None,
    max_new_tokens: int | None = None,
    out_path: str = "",
    transport=None,
    sleep=None,
    rng=None,
) -> MossRun:
    """Transcribe every episode through an operator-run MOSS-Transcribe-Diarize server, chunk by chunk.

    The key (when the server takes one) is read from the environment variable named by --moss-key-env inside the
    request builder and goes only into the Authorization header; the runner never holds the value. A local server
    usually takes none, so an empty key sends no header at all."""
    max_new_tokens = int(_api_default(max_new_tokens, MOSS_MAX_NEW_TOKENS_DEFAULT, "--moss-max-new-tokens"))
    try:
        eff_chunk = MOSS_CHUNK_S_DEFAULT if chunk_s is None else float(chunk_s)
    except (TypeError, ValueError):
        eff_chunk = MOSS_CHUNK_S_DEFAULT
    if max_new_tokens <= 0:
        run = MossRun(name)
        run.error = f"--moss-max-new-tokens {max_new_tokens} must be positive"
        print(f"  {name}: NOT RUN: {run.error}", flush=True)
        return run
    # A local server transcribes the whole chunk before responding, so the socket timeout must cover the chunk itself:
    # three times the audio duration, floored at the api: default. A judgement, logged per request by the transport.
    run = _run_chunked_api(
        name,
        videos,
        run_class=MossRun,
        model=moss_model(name),
        base=moss_base,
        base_default=MOSS_BASE_DEFAULT,
        base_flag="--moss-base",
        key_env=moss_key_env,
        key_env_default=MOSS_KEY_ENV_DEFAULT,
        key_flag="--moss-key-env",
        key_optional=True,
        chunk_s=chunk_s,
        chunk_default=MOSS_CHUNK_S_DEFAULT,
        chunk_flag="--moss-chunk-s",
        chunk_max=API_MAX_CHUNK_S,
        out_path=out_path,
        cache_suffix=f"parser=moss|max_new_tokens={max_new_tokens}",
        request_fn=moss_request_chunk,
        request_kwargs={"max_new_tokens": max_new_tokens},
        parse_fn=parse_moss_response,
        fallback_note="asking for plain text spans (timings only where the server prints them)",
        speaker_turns=True,
        timeout_s=max(API_TIMEOUT_S, 3.0 * eff_chunk),
        transport=transport,
        sleep=sleep,
        rng=rng,
    )
    run.moss_chunk_s = MOSS_CHUNK_S_DEFAULT if chunk_s is None else eff_chunk
    run.moss_max_new_tokens = max_new_tokens
    return run


# ---------------------------------------------------------- Fish Transcribe 2 Pro entrant
#
# Docs read 2026-12-21:
#   Speech-to-text guide  https://docs.fish.audio/features/speech-to-text
#     POST https://api.fish.audio/v1/asr, multipart, model header "model: transcribe-2-pro"
#     (exact lowercase; a model body field is ignored), audio field "audio", language hint,
#     ignore_timestamps=false for word-level segments and speaker_turns, tag_audio_events
#     default true (bracketed emotion/vocal-event cues, any language), diarize auto/true/false,
#     keyterms repeated once per term (up to 128 terms; each at most 50 characters and 8 words;
#     1024 tokens across all terms; ASCII comma, \ < > [ ] { } and control/invisible characters
#     disallowed; style:/format:/verbatim:/tags:/language hint:/glossary: prefixes disallowed),
#     recordings up to 60 minutes, 429 and 5xx retried with exponential backoff (429 has no
#     Retry-After), Pro errors JSON {status, message, code, request_id}.
#     Response: {text (inline <|speaker:N|> markers and [cue] tags), duration, segments
#     [{text,start,end}] (word-level), speaker_turns [{speaker,text,start,end}], language,
#     language_code, request_id}; no per-word or per-segment confidence field.
#   API reference  https://docs.fish.audio/api-reference/endpoint/openapi-v1/speech-to-text
#     confirms the same request/response fields, the 1024-token total keyterms limit, strict
#     multipart validation (repeated keyterms, other fields once), and the 60-minute limit.
#   OpenRouter route  https://openrouter.ai/fish-audio/transcribe-2-pro:free/llms.txt
#     model fish-audio/transcribe-2-pro:free on POST https://openrouter.ai/api/v1/audio/transcriptions,
#     OpenAI-compatible multipart; fields response_format (verbose_json), timestamp_granularities
#     (word/segment), prompt. Probes on 2026-12-22: json returns text/usage; verbose_json with
#     timestamp_granularities[]=word and segment returns word start/end times; adding diarize=true
#     returns 400 "model does not support diarize"; keyterms[] returns 400 "The selected model does
#     not support keyterms." The request therefore sends neither diarize nor keyterms; speaker
#     markers arrive inline in text as <|speaker:N|>. Free-variant limits 20 requests/minute and
#     1,000/day with at least 10 credits purchased (was 9 before the page was re-read), 50/day below.
#   Terms  https://fish.audio/terms/  non-commercial use on the free tier.
FISH_PREFIX = "fish:"
FISH_DIRECT_BASE_DEFAULT = "https://api.fish.audio/v1"
FISH_DIRECT_KEY_ENV_DEFAULT = "FISH_API_KEY"
FISH_DIRECT_MODELS = ("transcribe-2-pro",)  # exact model header; a near match is silently served as transcribe-1
FISH_ARMS = ("none", "glossary")
FISH_ARM_DEFAULT = "none"
FISH_KEYTERMS_MAX = 128
FISH_KEYTERM_MAX_CHARS = 50
FISH_KEYTERM_MAX_WORDS = 8
FISH_KEYTERM_FORBIDDEN = frozenset(",\\<>[]{}")
FISH_KEYTERM_PREFIXES = ("style:", "format:", "verbatim:", "tags:", "language hint:", "glossary:")


class FishRun(ApiRun):
    """Result record for one Fish Transcribe 2 Pro entrant: the ApiRun shape plus the arm, route and unknown confidence.

    Fish documents no per-word or per-segment confidence, so ``confidence_source`` is ``none`` on
    the run and on every episode record (the 0.4.5 contract: unknown, never clean)."""

    family = "fish-transcribe"

    def __init__(self, name: str):
        super().__init__(name)
        self.fish_arm = FISH_ARM_DEFAULT
        self.fish_route = ""
        self.confidence_source = "none"


def is_fish_name(name: str) -> bool:
    """Route a ``fish:<model>`` entry to the Fish Transcribe 2 Pro runner (checked before whisper/Nemo)."""
    return name.startswith(FISH_PREFIX)


def fish_model(name: str) -> str:
    """The provider model id: the entry without its ``fish:`` prefix."""
    return name[len(FISH_PREFIX) :]


def fish_is_direct(model: str) -> bool:
    """Fish's own API serves bare model ids (``transcribe-2-pro``); OpenRouter ids carry an org prefix."""
    return "/" not in model


def fish_label(name: str, arm: str) -> str:
    """The report label with the keyterms arm, so the two arms stay distinct in a merged report."""
    return _hosted_arm_label(name, "arm", arm)


def _fish_keyterm_valid(term: str, max_chars: int = FISH_KEYTERM_MAX_CHARS, max_words: int = FISH_KEYTERM_MAX_WORDS) -> bool:
    if not term or len(term) > max_chars or len(term.split()) > max_words:
        return False
    lower = term.casefold()
    if any(lower.startswith(prefix) for prefix in FISH_KEYTERM_PREFIXES):
        return False
    for ch in term:
        if ch in FISH_KEYTERM_FORBIDDEN:
            return False
        if ch in "\u200c\u200d":  # zero-width non-joiner/joiner are the documented exceptions
            continue
        if unicodedata.category(ch) in ("Cc", "Cf", "Zl", "Zp"):
            return False
    return True


def fit_fish_keyterms(
    terms,
    max_terms: int = FISH_KEYTERMS_MAX,
    max_chars: int = FISH_KEYTERM_MAX_CHARS,
    max_words: int = FISH_KEYTERM_MAX_WORDS,
) -> tuple[list[str], dict]:
    """Deduplicate and fit glossary terms to Fish's documented keyterms limits; return (kept, info).

    Whitespace is collapsed, case/width duplicates (NFKC + casefold) are listed once, terms that
    break a per-term rule are dropped, and the remaining list is capped at ``max_terms``. The
    1024-token total is enforced by the server (no Fish tokenizer here); a 400 names the offending
    keyterms[position]. Everything dropped is counted and sampled in ``info`` for the caller to log."""
    result = _fit_hosted_terms(
        terms,
        max_terms=max_terms,
        unicode_key=True,
        reject_line_breaks=True,
        validate=lambda term: _fish_keyterm_valid(term, max_chars, max_words),
    )
    unique, invalid, kept, over = result["unique"], result["invalid"], result["kept"], result["over_limit"]
    dropped = invalid + over
    info = {
        "terms": len(invalid) + len(unique),
        "kept": len(kept),
        "dropped": len(dropped),
        "dropped_invalid": len(invalid),
        "dropped_over_limit": len(over),
        "dropped_sample": dropped[:5],
        "truncated": bool(over),
    }
    return kept, info


def make_fish_keyterms_fn(arm: str, gloss_dir: str | None):
    """Per-episode keyterms list for ``--fish-arm glossary``, reusing the Granite glossary lookup and inventory."""
    return _make_hosted_terms_fn(
        arm,
        gloss_dir,
        flag="--fish-arm",
        arms=FISH_ARMS,
        fit=fit_fish_keyterms,
        log_label="fish keyterms",
        noun="keyterms",
        info_line=lambda info: f"keyterms {info['kept']}/{info['terms']}{_hosted_dropped_note(info)}",
    )


def fish_openrouter_request_chunk(
    url: str,
    model: str,
    key_env: str,
    wav_path: str,
    response_format: str,
    *,
    transport,
    sleep,
    rng,
    log,
    timeout: float = API_TIMEOUT_S,
) -> tuple[dict, int, float]:
    """One multipart chunk to the OpenAI-shaped OpenRouter route: no diarize or keyterms, both rejected there."""
    key = os.environ.get(key_env, "")
    fields = [("model", model), ("language", API_LANGUAGE), ("response_format", response_format)]
    if response_format == "verbose_json":
        fields += [
            ("timestamp_granularities[]", "word"),
            ("timestamp_granularities[]", "segment"),
        ]
    with open(wav_path, "rb") as f:
        body, ctype = _multipart(fields, os.path.basename(wav_path), f.read())
    if len(body) > API_MULTIPART_MAX_BYTES:
        raise ApiError(f"request of {len(body)} bytes exceeds the 25 MB multipart cap")
    headers = {"Authorization": f"Bearer {key}", "Content-Type": ctype, "Accept": "application/json"}
    return _request_json(
        url,
        headers,
        body,
        key=key,
        transport=transport,
        sleep=sleep,
        rng=rng,
        log=log,
        verbose_json_on_400=response_format == "verbose_json",
        timeout=timeout,
    )


def fish_direct_request_chunk(
    url: str,
    model: str,
    key_env: str,
    wav_path: str,
    response_format: str,
    *,
    keyterms=(),
    transport,
    sleep,
    rng,
    log,
    timeout: float = API_TIMEOUT_S,
) -> tuple[dict, int, float]:
    """One multipart chunk to Fish's own ``POST /v1/asr``: model in the header, audio under ``audio``."""
    key = os.environ.get(key_env, "")
    fields = [
        ("ignore_timestamps", "false"),
        ("language", API_LANGUAGE),
        ("tag_audio_events", "true"),
        ("diarize", "auto"),
    ]
    for term in keyterms or ():
        fields.append(("keyterms", term))
    with open(wav_path, "rb") as f:
        body, ctype = _multipart(fields, os.path.basename(wav_path), f.read(), file_field="audio")
    headers = {
        "Authorization": f"Bearer {key}",
        "model": model,
        "Content-Type": ctype,
        "Accept": "application/json",
    }
    return _request_json(
        url,
        headers,
        body,
        key=key,
        transport=transport,
        sleep=sleep,
        rng=rng,
        log=log,
        verbose_json_on_400=False,
        timeout=timeout,
    )


def _fish_clean_word(text: object) -> str:
    return strip_scoring_tags(str(text or "")).strip()


def _fish_parse_turns(raw_turns: object, offset: float) -> list[dict]:
    turns: list[dict] = []
    if not isinstance(raw_turns, list):
        return turns
    for turn in raw_turns:
        if not isinstance(turn, dict):
            continue
        st, en = turn.get("start"), turn.get("end")
        if not isinstance(st, (int, float)) or not isinstance(en, (int, float)):
            continue
        speaker = turn.get("speaker")
        turns.append(
            {
                "speaker": speaker if isinstance(speaker, str) and speaker else None,
                "text": str(turn.get("text") or "").strip(),
                "start": float(st) + offset,
                "end": float(en) + offset,
            }
        )
    return turns


def _fish_turns_from_words(words: list[dict]) -> list[dict]:
    """Group consecutive same-speaker timed words into turns when a route supplies only word speaker labels."""
    turns: list[dict] = []
    for word in words:
        speaker = word.get("speaker")
        if not speaker:
            continue
        if turns and turns[-1]["speaker"] == speaker:
            turns[-1]["end"] = word["end"]
            turns[-1]["text"] = f"{turns[-1]['text']} {word['text']}".strip()
        else:
            turns.append({"speaker": speaker, "text": word["text"], "start": word["start"], "end": word["end"]})
    return turns


def _fish_assign_word_speakers(words: list[dict], turns: list[dict]) -> None:
    """Copy a turn's speaker onto each word inside its span (open interval tolerance for boundary words)."""
    for word in words:
        for turn in turns:
            if turn["speaker"] and turn["start"] - 1e-6 <= word["start"] <= turn["end"] + 1e-6:
                word["speaker"] = turn["speaker"]
                break


def parse_fish_direct_response(doc: dict, offset: float, log=None) -> dict:
    """One Fish ``/v1/asr`` response -> the shared parse_api_response shape plus raw speaker turns.

    ``segments`` are word-level ``{text, start, end}``; ``speaker_turns`` carries the timed turns.
    Raw tagged ``text`` is kept untouched for the report, while words are stripped of ``<|speaker:N|>``,
    ``[...]`` and ``(...)`` tags so a tag never counts as a word."""
    raw_text = str(doc.get("text") or "").strip()
    turns = _fish_parse_turns(doc.get("speaker_turns"), offset)
    words: list[dict] = []
    unaligned = 0
    for entry in doc.get("segments") or []:
        if not isinstance(entry, dict):
            continue
        st, en = entry.get("start"), entry.get("end")
        wtxt = _fish_clean_word(entry.get("text"))
        if not isinstance(st, (int, float)) or not isinstance(en, (int, float)):
            if wtxt:
                unaligned += len(normalise_words(wtxt))
            continue
        if not wtxt:
            continue
        words.append({"text": wtxt, "start": float(st) + offset, "end": float(en) + offset})
    _fish_assign_word_speakers(words, turns)
    if turns:
        segments = []
        for turn in turns:
            seg = {"text": turn["text"], "start": turn["start"], "end": turn["end"]}
            if turn.get("speaker"):
                seg["speaker"] = turn["speaker"]
            segments.append(seg)
    elif words:
        segments = segment_from_words(words)
    elif raw_text:
        segments = [{"text": raw_text}]
    else:
        segments = []
    if words:
        timing = "word"
    elif turns:
        timing = "segment"
    else:
        timing = "text"
        unaligned = len(normalise_words(raw_text))
    return {
        "text": raw_text,
        "words": words,
        "segments": segments,
        "timing": timing,
        "unaligned": unaligned,
        "speaker_turns": turns,
    }


def parse_fish_openrouter_response(doc: dict, offset: float, log=None) -> dict:
    """One OpenRouter verbose_json response for Fish -> the shared parse_api_response shape plus raw speaker turns.

    Keeps the raw tagged ``text``, strips tags from word entries (never scored as words), and preserves
    speaker labels on words/segments and any ``speaker_turns`` the provider returns."""
    raw_text = str(doc.get("text") or "").strip()
    words: list[dict] = []
    unaligned = 0
    for entry in doc.get("words") or []:
        if not isinstance(entry, dict):
            continue
        st, en = entry.get("start"), entry.get("end")
        wtxt = _fish_clean_word(entry.get("word", entry.get("text", "")))
        if not isinstance(st, (int, float)) or not isinstance(en, (int, float)):
            if wtxt:
                unaligned += 1
            continue
        if not wtxt:
            continue
        word = {"text": wtxt, "start": float(st) + offset, "end": float(en) + offset}
        speaker = entry.get("speaker") or entry.get("speakerLabel") or entry.get("speaker_label")
        if isinstance(speaker, str) and speaker:
            word["speaker"] = speaker
        words.append(word)
    segments: list[dict] = []
    for entry in doc.get("segments") or []:
        if not isinstance(entry, dict):
            continue
        st, en = entry.get("start"), entry.get("end")
        seg_text = str(entry.get("text") or "").strip()
        if not isinstance(st, (int, float)) or not isinstance(en, (int, float)):
            if seg_text:
                unaligned += len(normalise_words(seg_text))
            continue
        if not seg_text:
            continue
        segment = {"text": seg_text, "start": float(st) + offset, "end": float(en) + offset}
        speaker = entry.get("speaker") or entry.get("speakerLabel") or entry.get("speaker_label")
        if isinstance(speaker, str) and speaker:
            segment["speaker"] = speaker
        segments.append(segment)
    if words and segments:
        for segment in segments:
            if segment.get("speaker"):
                continue
            speakers = {
                word["speaker"]
                for word in words
                if word.get("speaker") and segment["start"] - 1e-6 <= word["start"] <= segment["end"] + 1e-6
            }
            if len(speakers) == 1:
                segment["speaker"] = next(iter(speakers))
    turns = _fish_parse_turns(doc.get("speaker_turns"), offset)
    if not turns and any(word.get("speaker") for word in words):
        turns = _fish_turns_from_words(words)
    if words:
        timing = "word"
    elif segments:
        timing = "segment"
    else:
        timing = "text"
        unaligned = len(normalise_words(raw_text))
    if not segments and raw_text:
        segments = [{"text": raw_text}]
    return {
        "text": raw_text,
        "words": words,
        "segments": segments,
        "timing": timing,
        "unaligned": unaligned,
        "speaker_turns": turns,
    }


def run_fish(
    name: str,
    videos: list[str],
    api_base: str | None = None,
    api_key_env: str | None = None,
    chunk_s: float | None = None,
    out_path: str = "",
    silence_chunks: bool = False,
    arm: str | None = None,
    keyterms_for=None,
    transport=None,
    sleep=None,
    rng=None,
) -> FishRun:
    """Transcribe every episode with Fish Transcribe 2 Pro, chunk by chunk.

    A namespaced model (``fish:fish-audio/transcribe-2-pro:free``) uses the OpenAI-shaped OpenRouter
    route through the shared api transport; a bare model (``fish:transcribe-2-pro``) uses Fish's own
    ``POST /v1/asr`` shape. The base URL and key environment variable NAME come from the existing
    ``--api-base`` / ``--api-key-env`` flags; the key is read only where the Authorization header is
    built. Fish reports no confidence, so the run and every episode record carry confidence_source=none."""
    import hashlib

    model = fish_model(name)
    direct = fish_is_direct(model)
    route = "direct" if direct else "openrouter"
    eff_arm = _api_default(arm, FISH_ARM_DEFAULT, "--fish-arm")
    run = FishRun(name)
    run.fish_arm = eff_arm
    run.fish_route = route
    if direct and model not in FISH_DIRECT_MODELS:
        run.error = (
            f"Fish direct route requires the exact model header {FISH_DIRECT_MODELS[0]!r}; "
            f"got {model!r} (use fish:fish-audio/... for the OpenRouter route)"
        )
        print(f"  {name}: NOT RUN: {run.error}", flush=True)
        return run
    if eff_arm not in FISH_ARMS:
        run.error = f"--fish-arm {eff_arm!r}: expected one of {FISH_ARMS}"
        print(f"  {name}: NOT RUN: {run.error}", flush=True)
        return run
    if not direct and eff_arm == "glossary":
        run.error = (
            "--fish-arm glossary: the OpenRouter route refuses keyterms; "
            f"use the bare direct id {FISH_PREFIX}{FISH_DIRECT_MODELS[0]}"
        )
        print(f"  {name}: NOT RUN: {run.error}", flush=True)
        return run
    if eff_arm == "glossary" and keyterms_for is None:
        run.error = "--fish-arm glossary needs --glossaries DIR (a directory of <show>.json glossaries)"
        print(f"  {name}: NOT RUN: {run.error}", flush=True)
        return run
    print(f"  {name}: fish route={route} arm={eff_arm} word_timestamps=on", flush=True)

    def episode_kwargs(video: str) -> dict:
        if not direct:
            return {}
        terms = keyterms_for(video) if (eff_arm == "glossary" and keyterms_for is not None) else []
        return {"keyterms": terms}

    def episode_key(video: str, kwargs: dict) -> str:
        terms = kwargs.get("keyterms") or []
        if not terms:
            return ""
        return hashlib.sha256(json.dumps(terms, ensure_ascii=False).encode("utf-8")).hexdigest()[:12]

    if direct:
        base_default, key_env_default, endpoint_path = (
            FISH_DIRECT_BASE_DEFAULT,
            FISH_DIRECT_KEY_ENV_DEFAULT,
            "/asr",
        )
        request_fn, parse_fn = fish_direct_request_chunk, parse_fish_direct_response
        fallback_note = "Fish /v1/asr always returns timings and speaker turns"
    else:
        base_default, key_env_default, endpoint_path = (
            API_BASE_DEFAULT,
            API_KEY_ENV_DEFAULT,
            "/audio/transcriptions",
        )
        request_fn, parse_fn = fish_openrouter_request_chunk, parse_fish_openrouter_response
        fallback_note = "asking for plain json (text, no timings)"
    try:
        eff_chunk = API_CHUNK_S_DEFAULT if chunk_s is None else float(chunk_s)
    except (TypeError, ValueError):
        eff_chunk = API_CHUNK_S_DEFAULT
    run = _run_chunked_api(
        name,
        videos,
        run_class=FishRun,
        model=model,
        base=api_base,
        base_default=base_default,
        base_flag="--api-base",
        key_env=api_key_env,
        key_env_default=key_env_default,
        key_flag="--api-key-env",
        key_optional=False,
        chunk_s=chunk_s,
        chunk_default=API_CHUNK_S_DEFAULT,
        chunk_flag="--api-chunk-s",
        chunk_max=API_MAX_CHUNK_S,
        out_path=out_path,
        silence_chunks=silence_chunks,
        cache_suffix=(f"parser=fish|route={route}|arm={eff_arm}" + ("" if direct else "|shape=no-diarize-v1")),
        request_fn=request_fn,
        parse_fn=parse_fn,
        fallback_note=fallback_note,
        speaker_turns=True,
        timeout_s=max(API_TIMEOUT_S, 3.0 * eff_chunk),
        endpoint_path=endpoint_path,
        episode_kwargs_fn=episode_kwargs,
        episode_key_fn=episode_key,
        transport=transport,
        sleep=sleep,
        rng=rng,
    )
    run.fish_arm = eff_arm
    run.fish_route = route
    run.confidence_source = "none"
    for ep in run.episodes:
        ep["confidence_source"] = "none"
    return run


# ---------------------------------------------------------- Google Cloud Speech-to-Text V2 entrant
#
# Docs read 2026-12-22:
#   Chirp 2        https://docs.cloud.google.com/speech-to-text/docs/models/chirp-2
#     BatchRecognize handles long audio (1 min to 8 hrs); regional endpoints only (not global):
#     us-central1, europe-west4, asia-southeast1. Supports automatic punctuation, speech
#     adaptation and word timestamps; word-level confidence is returned but "isn't truly a
#     confidence score" (diarization and language detection unsupported).
#   Chirp 3        https://docs.cloud.google.com/speech-to-text/docs/models/chirp-3
#     Regional or multi-regional endpoint only, e.g. us-speech.googleapis.com; not available
#     on global. BatchRecognize: 1 hour in general, up to 20 minutes with word-level timestamp
#     enabled. Supports automatic punctuation, speech adaptation (prompt-based, boost ignored,
#     up to 1,000 biasing phrases per request) and word timestamps; word-level confidence is
#     not a true confidence score.
#   Supported locs https://docs.cloud.google.com/speech-to-text/docs/speech-to-text-supported-languages
#     The current Chirp 3 model page lists only the us and eu multi-regions; other overrides
#     (including global, us-central1 and retired preview regions) are NOT RUN before upload.
#     Users can query the Locations API for the live availability.
#   BatchRecognize https://docs.cloud.google.com/speech-to-text/docs/batch-recognize
#     Audio must be in Cloud Storage. Output can be inline for a single-file request
#     (InlineOutputConfig). Dynamic batching is shown with chirp_3 and is cheaper/longer
#     turnaround; this entrant uses standard batch.
#   Quotas         https://docs.cloud.google.com/speech-to-text/docs/quotas
#     Batch files up to 8 hrs (chirp_3: 1 hr, 20 min with word offsets); Speech adaptation:
#     1,200 phrases per PhraseSet, 5,000 per request, 100 chars per phrase, 100,000 chars per
#     request; chirp_3 max 1,000 phrases per request.
#   Adaptation     https://docs.cloud.google.com/speech-to-text/docs/model-adaptation
#     Inline PhraseSet in SpeechAdaptation; chirp_3 supports up to 1,000 phrases per request.
#   Pricing        https://cloud.google.com/speech-to-text/pricing
#     Standard Speech-to-Text V2 recognition $0.016/min (first 500k min; per audio channel,
#     per-second increments); dynamic batch $0.003/min. Mono 16 kHz FLAC is uploaded, so
#     channels = 1.
GCP_PREFIX = "gcp:"
GCP_MODELS = ("chirp_2", "chirp_3")
GCP_DEFAULT_LOCATIONS = {"chirp_2": "us-central1", "chirp_3": "us"}
GCP_CHIRP2_LOCATIONS = frozenset(("us-central1", "europe-west4", "asia-southeast1"))
GCP_CHIRP3_LOCATIONS = frozenset(("us", "eu"))
GCP_ARMS = ("none", "glossary")
GCP_ARM_DEFAULT = "none"
GCP_LANGUAGE = "en-US"
GCP_MAX_PHRASES = 1000  # chirp_3 documented limit; also inside chirp_2's 1,200 PhraseSet limit
GCP_PHRASE_MAX_CHARS = 100
GCP_MAX_PHRASE_CHARS_TOTAL = 100_000
GCP_CHIRP3_LIMIT_S = 20 * 60.0  # word-level timestamps cap document for chirp_3; quiet-gap split above
GCP_PRICE_PER_MIN = 0.016  # standard Speech-to-Text V2 recognition, first tier
GCP_MAX_USD_DEFAULT = 10.0
GCP_OPERATION_TIMEOUT_S = 3600.0
GCP_OBJECT_PREFIX = "dubtitlerr-stt-tests/"
# Tool-only environment inputs, not pipeline settings (the scan sees literal names in os.environ.get;
# the harness reads fixed variable names through constants like the hosted API key env names).
GCP_CREDENTIALS_ENV = "GOOGLE_APPLICATION_CREDENTIALS"
GCP_PROJECT_ENV = "GCP_PROJECT_ID"
GCP_LOCATION_ENV = "GCP_STT_LOCATION"
GCP_BUCKET_ENV = "GCS_BUCKET"
GCP_PACKAGES_HINT = (
    "install google-cloud-speech and google-cloud-storage in a separate venv "
    "(see docs/asr-bakeoff/README.md); the pipeline does not depend on them"
)


class GcpRun(ApiRun):
    """Result record for one Google Cloud Speech-to-Text V2 entrant."""

    family = "google-cloud-speech"

    def __init__(self, name: str):
        super().__init__(name)
        self.gcp_arm = GCP_ARM_DEFAULT
        self.gcp_model = ""
        self.gcp_location = ""
        self.confidence_source = "none"
        self.estimated_usd: float | None = None
        self.estimated_minutes: float | None = None
        self.cue_count = 0


class GcpBudget:
    """Invocation-wide --gcp-max-usd budget shared by every gcp: entrant and arm in the run."""

    def __init__(self, max_usd: float | None = None):
        self.max_usd = GCP_MAX_USD_DEFAULT if max_usd is None else float(max_usd)
        self.spent_usd = 0.0
        self.spent_minutes = 0.0

    def check(self, minutes: float, usd: float) -> tuple[bool, float]:
        total = self.spent_usd + usd
        return total <= self.max_usd + 1e-9, total

    def commit(self, minutes: float, usd: float) -> None:
        self.spent_minutes += minutes
        self.spent_usd += usd


class GcpError(ApiError):
    """A Google Cloud Speech-to-Text request or result error."""


class GcpFileError(GcpError):
    """A per-file error reported inside a completed BatchRecognize response."""


def is_gcp_name(name: str) -> bool:
    return name.startswith(GCP_PREFIX)


def gcp_model(name: str) -> str:
    return name[len(GCP_PREFIX) :]


def gcp_default_location(model: str) -> str:
    return GCP_DEFAULT_LOCATIONS.get(model, "")


def gcp_endpoint(location: str) -> str:
    return f"{location}-speech.googleapis.com"


def gcp_label(name: str, arm: str) -> str:
    return _hosted_arm_label(name, "arm", arm)


def gcp_location_problem(model: str, location: str) -> str:
    if model == "chirp_2":
        if location not in GCP_CHIRP2_LOCATIONS:
            return f"GCP_STT_LOCATION {location!r} is not a supported chirp_2 region (us-central1, europe-west4, asia-southeast1)"
        return ""
    if model == "chirp_3":
        if location not in GCP_CHIRP3_LOCATIONS:
            supported = ", ".join(sorted(GCP_CHIRP3_LOCATIONS))
            return f"GCP_STT_LOCATION {location!r} is not a supported chirp_3 location ({supported})"
        return ""
    return f"unknown GCP model {model!r}; expected one of {', '.join(GCP_MODELS)}"


def _gcp_phrase_valid(term: str) -> bool:
    return len(term) <= GCP_PHRASE_MAX_CHARS and not any(unicodedata.category(ch) in ("Cc", "Cf", "Zl", "Zp") for ch in term)


def fit_gcp_phrases(terms, max_terms: int = GCP_MAX_PHRASES) -> tuple[list[str], dict]:
    """Normalize and fit glossary terms to the documented Speech adaptation phrase limits."""
    result = _fit_hosted_terms(
        terms,
        max_terms=max_terms,
        max_total_chars=GCP_MAX_PHRASE_CHARS_TOTAL,
        unicode_key=True,
        reject_line_breaks=True,
        validate=_gcp_phrase_valid,
    )
    invalid, unique, kept = result["invalid"], result["unique"], result["kept"]
    over_limit, over_chars = result["over_limit"], result["over_chars"]
    info = {
        "terms": len(invalid) + len(unique),
        "kept": len(kept),
        "dropped": len(result["dropped"]),
        "dropped_invalid": len(invalid),
        "dropped_over_limit": len(over_limit),
        "dropped_over_chars": len(over_chars),
        "dropped_sample": result["dropped"][:5],
        "truncated": bool(over_chars or over_limit),
    }
    return kept, info


def make_gcp_phrases_fn(arm: str, gloss_dir: str | None):
    """Per-episode phrase hints for ``--gcp-arm glossary``, reusing the Granite/Fish glossary lookup and inventory."""
    return _make_hosted_terms_fn(
        arm,
        gloss_dir,
        flag="--gcp-arm",
        arms=GCP_ARMS,
        fit=fit_gcp_phrases,
        log_label="gcp phrases",
        noun="phrases",
        info_line=lambda info: f"phrases {info['kept']}/{info['terms']}{_hosted_dropped_note(info, with_over_chars=True)}",
    )


def _gcp_load_sdk():
    """Import the two optional Google packages only when a gcp: entrant actually runs."""
    from google.api_core.client_options import ClientOptions
    from google.cloud import storage
    from google.cloud.speech_v2 import SpeechClient
    from google.cloud.speech_v2.types import cloud_speech

    return {
        "SpeechClient": SpeechClient,
        "ClientOptions": ClientOptions,
        "storage": storage,
        "cloud_speech": cloud_speech,
    }


def _sdk_get(sdk, key):
    return sdk[key] if isinstance(sdk, dict) else getattr(sdk, key)


def _gcp_redact(text, secrets) -> str:
    out = str(text)
    for secret in secrets:
        if secret:
            out = out.replace(str(secret), "***")
    return out


def _gcp_get(obj, name, default=None):
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def _gcp_code(value):
    if value is None:
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, tuple) and value and isinstance(value[0], int):
        return value[0]
    inner = getattr(value, "value", None)
    if isinstance(inner, tuple) and inner and isinstance(inner[0], int):
        return inner[0]
    if isinstance(inner, int) and not isinstance(inner, bool):
        return inner
    name = getattr(value, "name", None)
    if isinstance(name, str):
        return {
            "OK": 0,
            "CANCELLED": 1,
            "INVALID_ARGUMENT": 3,
            "DEADLINE_EXCEEDED": 4,
            "NOT_FOUND": 5,
            "PERMISSION_DENIED": 7,
            "RESOURCE_EXHAUSTED": 8,
            "ABORTED": 10,
            "INTERNAL": 13,
            "UNAVAILABLE": 14,
            "UNAUTHENTICATED": 16,
        }.get(name.upper())
    try:
        return int(str(value))
    except (TypeError, ValueError):
        return None


def _gcp_status_code(exc):
    code = getattr(exc, "code", None)
    if callable(code):
        try:
            code = code()
        except Exception:
            code = None
    if code is None:
        code = getattr(exc, "status_code", None)
    if code is None:
        response = getattr(exc, "response", None)
        code = getattr(response, "status_code", None)
    return _gcp_code(code)


def _gcp_retryable(exc) -> bool:
    if isinstance(exc, (KeyboardInterrupt, SystemExit)):
        return False
    code = _gcp_status_code(exc)
    if code is not None:
        return code in (4, 8, 10, 13, 14, 408, 429, 500, 502, 503, 504)
    return isinstance(exc, (TimeoutError, ConnectionError, OSError))


# Only rejections that prove the request was refused before execution may clear a pending marker.
# Anything else (including gRPC CANCELLED 1 and HTTP 499) is ambiguous and must not resubmit the audio.
GCP_DEFINITE_REJECTION_CODES = frozenset({3, 5, 7, 16, 400, 401, 403, 404})


def _gcp_definite_rejection(exc) -> bool:
    return _gcp_status_code(exc) in GCP_DEFINITE_REJECTION_CODES


def _gcp_status_error(err) -> bool:
    """True when an error field carries an actual status (non-zero code or non-empty message)."""
    code = _gcp_code(_gcp_get(err, "code", None))
    message = str(_gcp_get(err, "message", "") or "").strip()
    return code not in (None, 0) or bool(message)


def _gcp_operation_error_status(operation) -> bool | None:
    """True for done-with-error, False for done-with-response, None when not done or unknown."""
    if operation is None:
        return None
    for obj in (getattr(operation, "_operation", None), getattr(operation, "operation", None), operation):
        if obj is None:
            continue
        presence_checked = False
        has_field = getattr(obj, "HasField", None)
        if callable(has_field):
            try:
                if has_field("error"):
                    return True
                if has_field("response"):
                    return False
                presence_checked = True
            except Exception:
                pass
        if not presence_checked:
            err = getattr(obj, "error", None)
            if err is not None and not callable(err) and _gcp_status_error(err):
                return True
        has_error = getattr(obj, "has_error", None)
        if isinstance(has_error, bool):
            return has_error
        if presence_checked:
            return None
    return None


def _gcp_operation_terminal(operation, exc=None) -> bool:
    """Only an operation reported done with an error status is terminal; done-without-error or unknown is not."""
    return _gcp_operation_error_status(operation) is True


def _gcp_retry_call(fn, *, label: str, log, sleep, rng, redact, max_retries: int = API_MAX_RETRIES, retry_if=None):
    retries, waited = 0, 0.0
    while True:
        try:
            return fn(), retries, waited
        except Exception as exc:
            code = _gcp_status_code(exc)
            if retry_if is not None and not retry_if(exc):
                raise GcpError(redact(str(exc)), code, retries, waited) from None
            if not _gcp_retryable(exc):
                raise GcpError(redact(str(exc)), code, retries, waited) from None
            if retries >= max_retries:
                raise GcpError(f"{redact(str(exc))} (gave up after {retries} retries)", code, retries, waited) from None
            delay = _hosted_retry_delay_s(retries, rng)
            retries += 1
            log(f"retry {retries}/{max_retries} in {delay:.1f}s ({label}: {redact(str(exc))})")
            sleep(delay)
            waited += delay


def _gcp_duration_s(value):
    if value is None:
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    total = getattr(value, "total_seconds", None)
    if callable(total):
        try:
            return float(total())
        except Exception:
            pass
    seconds = getattr(value, "seconds", None)
    nanos = getattr(value, "nanos", 0)
    if isinstance(seconds, (int, float)) and not isinstance(seconds, bool):
        return float(seconds) + float(nanos or 0) / 1e9
    if isinstance(value, dict):
        if isinstance(value.get("seconds"), (int, float)):
            return float(value["seconds"]) + float(value.get("nanos", 0) or 0) / 1e9
    return None


def parse_gcp_transcript(transcript: object, offset: float = 0.0) -> dict:
    """One inline BatchRecognizeResults -> the shared {text, words, segments, timing, unaligned} shape on the
    episode timeline. Word confidence is ignored: the docs say it is not a true confidence score."""
    results = _gcp_get(transcript, "results", []) or []
    words: list[dict] = []
    segments: list[dict] = []
    text_parts: list[str] = []
    unaligned = 0
    last_end = offset
    for result in results:
        alternatives = _gcp_get(result, "alternatives", []) or []
        top = alternatives[0] if alternatives else None
        raw_text = str(_gcp_get(top, "transcript", "") or "").strip()
        raw_words = _gcp_get(top, "words", []) or []
        seg_idx = len(segments)
        seg_words: list[dict] = []
        for raw_word in raw_words:
            wtxt = str(_gcp_get(raw_word, "word", "") or "").strip()
            st = _gcp_duration_s(_gcp_get(raw_word, "start_offset", None))
            en = _gcp_duration_s(_gcp_get(raw_word, "end_offset", None))
            if st is None or en is None:
                unaligned += 1
                continue
            if not wtxt:
                continue
            seg_words.append({"text": wtxt, "start": st + offset, "end": en + offset, "seg": seg_idx})
        result_text = raw_text or " ".join(w["text"] for w in seg_words).strip()
        if result_text:
            text_parts.append(result_text)
        if not raw_words and raw_text:
            unaligned += len(normalise_words(raw_text))
        if result_text or seg_words:
            if seg_words:
                seg_start = seg_words[0]["start"]
                seg_end = seg_words[-1]["end"]
            else:
                result_end = _gcp_duration_s(_gcp_get(result, "result_end_offset", None))
                seg_start = last_end
                seg_end = (result_end + offset) if result_end is not None else last_end
            segments.append({"text": result_text, "start": seg_start, "end": seg_end})
            words.extend(seg_words)
            if seg_end is not None:
                last_end = max(last_end, seg_end)
    text = " ".join(text_parts).strip()
    if not text and words:
        text = " ".join(w["text"] for w in words).strip()
    if words:
        timing = "word"
    elif segments:
        timing = "segment"
    else:
        timing = "text"
        if not unaligned:
            unaligned = len(normalise_words(text))
    return {"text": text, "words": words, "segments": segments, "timing": timing, "unaligned": unaligned}


def _gcp_error_text(status, redact) -> str:
    if status is None:
        return "recognition failed"
    message = _gcp_get(status, "message", "") or str(status)
    code = _gcp_code(_gcp_get(status, "code", None))
    text = redact(str(message))
    if code is not None and str(code) not in text:
        text = f"{text} (code {code})"
    return text


def _gcp_file_transcript(response, uri: str, redact) -> object:
    results = _gcp_get(response, "results", {}) or {}
    file_result = None
    if hasattr(results, "get"):
        file_result = results.get(uri)
        if file_result is None:
            try:
                if len(results) == 1:
                    file_result = next(iter(results.values()))
            except TypeError:
                file_result = None
    if file_result is None:
        raise GcpError("no result returned for the uploaded file")
    err = _gcp_get(file_result, "error", None)
    if err is not None:
        code = _gcp_code(_gcp_get(err, "code", None))
        message = _gcp_get(err, "message", None)
        if code not in (None, 0) or message:
            raise GcpFileError(_gcp_error_text(err, redact), code)
    inline = _gcp_get(file_result, "inline_result", None)
    inline_transcript = _gcp_get(inline, "transcript", None) if inline is not None else None
    deprecated_transcript = _gcp_get(file_result, "transcript", None)
    # New responses populate inline_result.transcript; older/tutorial responses read the deprecated
    # transcript field. Prefer whichever actually carries results (proto default messages exist as empty).
    for transcript in (inline_transcript, deprecated_transcript):
        if transcript is not None and (_gcp_get(transcript, "results", None) or []):
            return transcript
    if inline_transcript is not None:
        return inline_transcript
    if deprecated_transcript is not None:
        return deprecated_transcript
    raise GcpError("no inline transcript returned")


def _gcp_operation_name(operation) -> str:
    name = getattr(operation, "name", None)
    if isinstance(name, str) and name:
        return name
    inner = getattr(operation, "operation", None)
    name = getattr(inner, "name", None)
    return name if isinstance(name, str) else ""


def _gcp_resume_operation(speech_client, cloud_speech, op_name: str):
    """Fetch and wrap a pending long-running operation so operation.result() polls it without resubmitting audio."""
    getter = getattr(speech_client, "get_operation", None)
    if not callable(getter):
        raise GcpError("speech client cannot fetch a pending operation (get_operation unavailable)")
    try:
        raw = getter(request={"name": op_name})
    except Exception as exc:
        raise GcpError(f"could not fetch pending operation: {exc}") from None
    if callable(getattr(raw, "result", None)):
        return raw
    try:
        from google.api_core import operation as gapic_operation

        operations_client = speech_client._transport.operations_client
        result_type = cloud_speech.BatchRecognizeResponse
        metadata_type = getattr(cloud_speech, "OperationMetadata", None)
        if metadata_type is not None:
            return gapic_operation.from_gapic(raw, operations_client, result_type, metadata_type=metadata_type)
        return gapic_operation.from_gapic(raw, operations_client, result_type)
    except Exception as exc:
        raise GcpError(f"could not rebuild pending operation: {exc}") from None


def gcp_build_request(cloud_speech, *, project: str, location: str, model: str, uri: str, phrases=None, dynamic: bool = False):
    """Build one BatchRecognizeRequest with inline output, word offsets, punctuation and auto decoding."""
    config_kwargs = {
        "auto_decoding_config": cloud_speech.AutoDetectDecodingConfig(),
        "language_codes": [GCP_LANGUAGE],
        "model": model,
        "features": cloud_speech.RecognitionFeatures(
            enable_word_time_offsets=True,
            enable_automatic_punctuation=True,
        ),
    }
    if phrases:
        config_kwargs["adaptation"] = cloud_speech.SpeechAdaptation(
            phrase_sets=[
                cloud_speech.SpeechAdaptation.AdaptationPhraseSet(
                    inline_phrase_set=cloud_speech.PhraseSet(
                        phrases=[cloud_speech.PhraseSet.Phrase(value=term) for term in phrases]
                    )
                )
            ]
        )
    config = cloud_speech.RecognitionConfig(**config_kwargs)
    kwargs = {
        "recognizer": f"projects/{project}/locations/{location}/recognizers/_",
        "config": config,
        "files": [cloud_speech.BatchRecognizeFileMetadata(uri=uri)],
        "recognition_output_config": cloud_speech.RecognitionOutputConfig(
            inline_response_config=cloud_speech.InlineOutputConfig()
        ),
    }
    if dynamic:
        kwargs["processing_strategy"] = cloud_speech.BatchRecognizeRequest.ProcessingStrategy.DYNAMIC_BATCHING
    return cloud_speech.BatchRecognizeRequest(**kwargs)


def gcp_encode_flac(wav_path: str, flac_path: str) -> bool:
    """Encode a local wav as mono 16 kHz FLAC with the exact flags required for upload."""
    cmd = [
        "ffmpeg",
        "-nostdin",
        "-y",
        "-v",
        "error",
        "-i",
        wav_path,
        "-vn",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-c:a",
        "flac",
        flac_path,
    ]
    r = subprocess.run(cmd, capture_output=True, timeout=FFMPEG_TIMEOUT, stdin=subprocess.DEVNULL)
    if r.returncode != 0:
        try:
            os.remove(flac_path)
        except OSError:
            pass
        return False
    return os.path.exists(flac_path) and os.path.getsize(flac_path) > 0


def _gcp_wav_duration_s(path: str) -> float:
    import wave

    with wave.open(path, "rb") as src:
        return src.getnframes() / src.getframerate()


def gcp_media_duration_s(video: str) -> float | None:
    """The media duration in seconds via ffprobe; None when unavailable."""
    try:
        r = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=nw=1:nk=1",
                video,
            ],
            capture_output=True,
            text=True,
            timeout=FFPROBE_TIMEOUT,
            stdin=subprocess.DEVNULL,
        )
        value = float(r.stdout.strip().splitlines()[0])
        return value if value >= 0 else None
    except Exception:
        return None


def gcp_audio_chunks(wav_path: str, model: str, out_dir: str, *, limit_s: float | None = None):
    """(offset_s, path, end_s) pieces to upload: chirp_2 takes the whole file; chirp_3 is quiet-gap split at its limit."""
    duration = _gcp_wav_duration_s(wav_path)
    if model != "chirp_3":
        return [(0.0, wav_path, duration)]
    limit = GCP_CHIRP3_LIMIT_S if limit_s is None else float(limit_s)
    if duration <= limit + 1e-6:
        return [(0.0, wav_path, duration)]
    chunk_dir = os.path.join(out_dir, "gcp_chunks")
    os.makedirs(chunk_dir, exist_ok=True)
    pieces = chunk_wav(wav_path, limit, chunk_dir, min_s=limit * 0.8)
    out = []
    for offset, path in pieces:
        out.append((offset, path, offset + _gcp_wav_duration_s(path)))
    return out


def _gcp_safename(video: str) -> str:
    name = re.sub(r"[^A-Za-z0-9._-]+", "_", os.path.basename(video)).strip("._") or "episode"
    return name[:80]


def _gcp_srt_timestamp(seconds: float) -> str:
    if seconds < 0:
        seconds = 0
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = seconds % 60
    return f"{h:02d}:{m:02d}:{s:06.3f}".replace(".", ",")


def _gcp_cards(words: list[dict], segments: list[dict], audio_duration: float | None):
    """Run the repository's reflow once and report any profile rule it could not satisfy."""
    try:
        cards = reflow.reflow(words, segments, audio_duration=audio_duration)
    except reflow.CascadeInfeasible as exc:
        raise GcpError(f"reflow could not meet the 0.83 s minimum-duration/non-overlap rules: {exc}") from None
    faults: set[str] = set()
    for card in cards:
        duration = card["end"] - card["start"]
        faults.update(reflow.layout_faults(card["text"], duration))
        if duration > reflow.MAX_DUR + reflow.EPS:
            faults.add("over_max_duration")
        if reflow.is_short(duration):
            faults.add("under_min_duration")
    return cards, sorted(faults)


def _gcp_write_srt(srt_dir: str | None, video: str, model: str, cards: list[dict]) -> None:
    if not srt_dir:
        return
    os.makedirs(srt_dir, exist_ok=True)
    stem = os.path.splitext(os.path.basename(video))[0]
    path = os.path.join(srt_dir, f"{stem}.gcp-{model}.srt")
    fd, tmp = tempfile.mkstemp(prefix="." + os.path.basename(path) + ".", suffix=".tmp", dir=srt_dir)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            for index, card in enumerate(cards, 1):
                f.write(f"{index}\n{_gcp_srt_timestamp(card['start'])} --> {_gcp_srt_timestamp(card['end'])}\n{card['text']}\n\n")
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def run_gcp(
    name: str,
    videos: list[str],
    *,
    arm: str | None = None,
    phrases_for=None,
    max_usd: float | None = None,
    budget: GcpBudget | None = None,
    out_path: str = "",
    srt_dir: str | None = None,
    cleanup: bool = False,
    sdk=None,
    sleep=None,
    rng=None,
    duration_fn=None,
    timeout_s: float | None = None,
) -> GcpRun:
    """Transcribe episodes through Google Cloud Speech-to-Text V2 BatchRecognize from Cloud Storage."""
    import hashlib
    import random

    sleep = sleep or time.sleep
    rng = rng or random.Random()
    model = gcp_model(name)
    run = GcpRun(name)
    run.gcp_model = model
    eff_arm = _api_default(arm, GCP_ARM_DEFAULT, "--gcp-arm")
    run.gcp_arm = eff_arm
    if model not in GCP_MODELS:
        run.error = f"unknown GCP model {model!r}; expected one of {', '.join(GCP_MODELS)}"
        print(f"  {name}: NOT RUN: {run.error}", flush=True)
        return run
    if eff_arm not in GCP_ARMS:
        run.error = f"--gcp-arm {eff_arm!r}: expected one of {GCP_ARMS}"
        print(f"  {name}: NOT RUN: {run.error}", flush=True)
        return run
    if eff_arm == "glossary" and phrases_for is None:
        run.error = "--gcp-arm glossary needs --glossaries DIR (a directory of <show>.json glossaries)"
        print(f"  {name}: NOT RUN: {run.error}", flush=True)
        return run
    budget = budget if budget is not None else GcpBudget(max_usd)
    requested_max = budget.max_usd

    cred = os.environ.get(GCP_CREDENTIALS_ENV, "")
    project = os.environ.get(GCP_PROJECT_ENV, "")
    bucket_raw = os.environ.get(GCP_BUCKET_ENV, "")
    missing = []
    if not cred:
        missing.append(GCP_CREDENTIALS_ENV)
    if not project:
        missing.append(GCP_PROJECT_ENV)
    if not bucket_raw:
        missing.append(GCP_BUCKET_ENV)
    if missing:
        run.error = "missing required environment variable(s): " + ", ".join(missing)
        print(f"  {name}: NOT RUN: {run.error}", flush=True)
        return run
    bucket = bucket_raw.removeprefix("gs://").rstrip("/")
    if not bucket or "/" in bucket:
        run.error = "GCS_BUCKET is not a valid bucket name"
        print(f"  {name}: NOT RUN: {run.error}", flush=True)
        return run
    location = os.environ.get(GCP_LOCATION_ENV, "").strip() or gcp_default_location(model)
    problem = gcp_location_problem(model, location)
    if problem:
        run.error = problem
        print(f"  {name}: NOT RUN: {run.error}", flush=True)
        return run
    run.gcp_location = location
    run.api_base = f"https://{gcp_endpoint(location)}"

    if sdk is None:
        try:
            sdk = _gcp_load_sdk()
        except ImportError:
            run.error = f"missing Google Cloud packages: {GCP_PACKAGES_HINT}"
            print(f"  {name}: NOT RUN: {run.error}", flush=True)
            return run
    cloud_speech = _sdk_get(sdk, "cloud_speech")
    secrets = [project, bucket, cred]
    location_env = os.environ.get(GCP_LOCATION_ENV, "")
    if location_env:
        secrets.append(location_env)

    def safe(text) -> str:
        return _gcp_redact(text, secrets)

    def log(msg: str) -> None:
        print(f"  {name}: {msg}", flush=True)

    cache_base = f"parser=gcp|model={model}|location={location}|arm={eff_arm}"
    cache_chunk_s = GCP_CHIRP3_LIMIT_S if model == "chirp_3" else 0.0
    cache = _ApiCache(out_path, name, cache_base, cache_chunk_s) if out_path else None

    plans = []
    total_seconds = 0.0
    for video in videos:
        phrases = phrases_for(video) if (eff_arm == "glossary" and phrases_for is not None) else []
        input_key = hashlib.sha256(os.path.abspath(video).encode("utf-8")).hexdigest()
        if phrases:
            input_key += ":phrases=" + hashlib.sha256(json.dumps(phrases, ensure_ascii=False).encode()).hexdigest()[:12]
        done = cache.episodes.get(input_key) if cache else None
        if done and "error" not in done["ep"]:
            plans.append({"video": video, "phrases": phrases, "input_key": input_key, "cached": done})
            continue
        duration = duration_fn(video) if duration_fn is not None else gcp_media_duration_s(video)
        if duration is not None and duration >= 0:
            total_seconds += float(duration)
        plans.append({"video": video, "phrases": phrases, "input_key": input_key, "duration_s": duration})

    loc_note = "" if os.environ.get(GCP_LOCATION_ENV) else " (default)"
    print(
        f"  {name}: gcp model={model} location={location}{loc_note} endpoint={gcp_endpoint(location)} arm={eff_arm}",
        flush=True,
    )
    total_minutes = total_seconds / 60.0
    estimate_usd = total_minutes * GCP_PRICE_PER_MIN
    run.estimated_minutes = round(total_minutes, 2)
    run.estimated_usd = round(estimate_usd, 4)
    allowed, invocation_usd = budget.check(total_minutes, estimate_usd)
    print(
        f"  {name}: estimated {total_minutes:.2f} min, ${estimate_usd:.2f} at ${GCP_PRICE_PER_MIN:.3f}/min "
        f"standard batch; invocation total ${invocation_usd:.2f} / max ${requested_max:g}",
        flush=True,
    )
    if not allowed:
        run.error = (
            f"invocation estimate ${invocation_usd:.2f} (this entrant ${estimate_usd:.2f}) "
            f"exceeds --gcp-max-usd ${requested_max:g}"
        )
        print(f"  {name}: NOT RUN: {run.error}", flush=True)
        return run
    try:
        ClientOptions = _sdk_get(sdk, "ClientOptions")
        SpeechClient = _sdk_get(sdk, "SpeechClient")
        speech_client = SpeechClient(client_options=ClientOptions(api_endpoint=gcp_endpoint(location)))
        storage_mod = _sdk_get(sdk, "storage")
        storage_client = storage_mod.Client()
    except Exception as exc:
        run.error = f"Google Cloud client setup failed: {safe(exc)}"
        print(f"  {name}: NOT RUN: {run.error}", flush=True)
        return run
    budget.commit(total_minutes, estimate_usd)

    effective_timeout = GCP_OPERATION_TIMEOUT_S if timeout_s is None else float(timeout_s)
    for plan in plans:
        video, phrases, input_key = plan["video"], plan["phrases"], plan["input_key"]
        ep = {"episode": os.path.basename(video)}
        done = plan.get("cached")
        if done:
            ep = {**done["ep"], "resumed": True}
            ep_words = done["words"]
            ep_segments = done["segments"]
            try:
                cards, faults = _gcp_cards(ep_words, ep_segments, ep.get("duration_s"))
                ep["cue_count"] = len(cards)
                if faults:
                    ep["cue_profile_faults"] = faults
                else:
                    ep.pop("cue_profile_faults", None)
                _gcp_write_srt(srt_dir, video, model, cards)
            except Exception as exc:
                ep["error"] = safe(exc)
            if "error" not in ep:
                run.words.extend({k: v for k, v in w.items() if k != "seg"} for w in ep_words)
                run.segments.extend(ep_segments)
                run.has_timestamps = run.has_timestamps or bool(ep_words)
                run.cue_count += ep.get("cue_count", 0)
            run.episodes.append(ep)
            log(f"{ep['episode'][:50]} resumed from {cache.path}")
            continue

        t0 = time.monotonic()
        ep.update(retries=0, wait_s=0.0, confidence_source="none")
        at_chunk: int | None = None
        uploaded: list[str] = []
        pending_objects: set[str] = set()
        chunk_texts: list[str] = []
        chunk_timings: list[str] = []
        chunk_unaligned = 0
        ep_words: list[dict] = []
        ep_segments: list[dict] = []
        cards: list[dict] = []
        try:
            if plan.get("duration_s") is None:
                raise GcpError("could not determine audio duration")
            with tempfile.TemporaryDirectory() as td:
                wav = _extract_dub_wav(video, td)
                if wav is None:
                    raise GcpError("no-eng-dub-or-extract-failed")
                duration = _gcp_wav_duration_s(wav)
                ep["duration_s"] = round(duration, 3)
                chunks = gcp_audio_chunks(wav, model, td)
                segment_base = 0
                for index, (offset, chunk_path, end) in enumerate(chunks):
                    at_chunk = index
                    cached_chunk = cache.get_chunk(input_key, index, offset, end) if cache else None
                    pending = None
                    if cached_chunk is None and cache:
                        pending = cache.get_pending(input_key, index, offset, end)
                    if cached_chunk is not None:
                        result = cached_chunk
                    elif pending is not None:
                        op_name = pending.get("operation") or ""
                        pending_uri = pending.get("uri") or ""
                        pending_object = pending.get("object_name") or ""
                        if pending_object:
                            uploaded.append(pending_object)
                            pending_objects.add(pending_object)
                        if not op_name:
                            raise GcpError(
                                "a previous BatchRecognize request for this audio is pending with an unknown operation; "
                                "not resubmitting (inspect Google Cloud operations or clear this cache record)"
                            )
                        log(f"pending operation {safe(op_name)}: resuming polling")
                        operation = None
                        try:
                            operation = _gcp_resume_operation(speech_client, cloud_speech, op_name)
                            response, rp, wp = _gcp_retry_call(
                                lambda operation=operation: operation.result(timeout=effective_timeout),
                                label="operation.result",
                                log=log,
                                sleep=sleep,
                                rng=rng,
                                redact=safe,
                                retry_if=lambda exc, operation=operation: not _gcp_operation_terminal(operation, exc),
                            )
                        except Exception as exc:
                            if _gcp_operation_terminal(operation, exc):
                                if pending_object:
                                    pending_objects.discard(pending_object)
                                if cache:
                                    cache.clear_pending(input_key, index)
                                raise GcpError(
                                    f"operation {safe(op_name)} finished with an error: {safe(exc)}",
                                    _gcp_status_code(exc),
                                    getattr(exc, "retries", 0),
                                    getattr(exc, "waited", 0.0),
                                ) from None
                            raise GcpError(
                                f"pending operation {safe(op_name)}: {safe(exc)}",
                                _gcp_status_code(exc),
                                getattr(exc, "retries", 0),
                                getattr(exc, "waited", 0.0),
                            ) from None
                        ep["retries"] += rp
                        ep["wait_s"] += wp
                        try:
                            transcript = _gcp_file_transcript(response, pending_uri, safe)
                        except GcpFileError as exc:
                            if pending_object:
                                pending_objects.discard(pending_object)
                            if cache:
                                cache.clear_pending(input_key, index)
                            raise GcpError(
                                f"operation {safe(op_name)} finished with an error: {safe(exc)}",
                                _gcp_status_code(exc),
                                0,
                                0.0,
                            ) from None
                        except Exception as exc:
                            raise GcpError(
                                f"pending operation {safe(op_name)}: {safe(exc)}",
                                _gcp_status_code(exc),
                                0,
                                0.0,
                            ) from None
                        try:
                            result = parse_gcp_transcript(transcript, offset=offset)
                            if cache:
                                cache.put_chunk(input_key, index, result, offset, end)
                                cache.clear_pending(input_key, index)
                        except Exception as exc:
                            raise GcpError(
                                f"pending operation {safe(op_name)}: {safe(exc)}",
                                _gcp_status_code(exc),
                                0,
                                0.0,
                            ) from None
                        if pending_object:
                            pending_objects.discard(pending_object)
                    else:
                        flac_path = os.path.join(td, f"gcp_{index:03d}.flac")
                        if not gcp_encode_flac(chunk_path, flac_path):
                            raise GcpError("ffmpeg could not encode mono 16 kHz FLAC")
                        salt = hashlib.sha256(f"{os.path.abspath(video)}|{name}|{eff_arm}".encode()).hexdigest()[:16]
                        object_name = f"{GCP_OBJECT_PREFIX}{salt}-{_gcp_safename(video)}-chunk{index:03d}.flac"
                        uri = f"gs://{bucket}/{object_name}"
                        uploaded.append(object_name)
                        bucket_handle = storage_client.bucket(bucket)
                        _, r0, w0 = _gcp_retry_call(
                            lambda bucket_handle=bucket_handle, object_name=object_name, flac_path=flac_path: bucket_handle.blob(
                                object_name
                            ).upload_from_filename(flac_path),
                            label="upload",
                            log=log,
                            sleep=sleep,
                            rng=rng,
                            redact=safe,
                        )
                        ep["retries"] += r0
                        ep["wait_s"] += w0
                        request = gcp_build_request(
                            cloud_speech,
                            project=project,
                            location=location,
                            model=model,
                            uri=uri,
                            phrases=phrases,
                        )
                        if cache:
                            # Record the attempt BEFORE sending: an interrupt or ambiguous failure during the
                            # call must leave a pending marker, never a cache that looks safe to submit again.
                            cache.put_pending(
                                input_key,
                                index,
                                offset,
                                end,
                                operation="",
                                uri=uri,
                                object_name=object_name,
                            )
                        pending_objects.add(object_name)
                        try:
                            operation = speech_client.batch_recognize(request=request, retry=None)
                        except KeyboardInterrupt:
                            raise
                        except Exception as exc:
                            code = _gcp_status_code(exc)
                            message = safe(exc)
                            ambiguous = not _gcp_definite_rejection(exc)
                            if not ambiguous:
                                pending_objects.discard(object_name)
                                if cache:
                                    cache.clear_pending(input_key, index)
                                raise GcpError(message, code, 0, 0.0) from None
                            raise GcpError(
                                f"BatchRecognize outcome unknown after a possible billable request; not resubmitting: {message}",
                                code,
                                0,
                                0.0,
                            ) from None
                        op_name = _gcp_operation_name(operation)
                        if cache:
                            cache.put_pending(
                                input_key,
                                index,
                                offset,
                                end,
                                operation=op_name,
                                uri=uri,
                                object_name=object_name,
                            )
                        label = f"operation {safe(op_name)}" if op_name else "operation"
                        try:
                            response, ro, wo = _gcp_retry_call(
                                lambda operation=operation: operation.result(timeout=effective_timeout),
                                label="operation.result",
                                log=log,
                                sleep=sleep,
                                rng=rng,
                                redact=safe,
                                retry_if=lambda exc, operation=operation: not _gcp_operation_terminal(operation, exc),
                            )
                        except Exception as exc:
                            if _gcp_operation_terminal(operation, exc):
                                pending_objects.discard(object_name)
                                if cache:
                                    cache.clear_pending(input_key, index)
                                raise GcpError(
                                    f"{label} finished with an error: {safe(exc)}",
                                    _gcp_status_code(exc),
                                    getattr(exc, "retries", 0),
                                    getattr(exc, "waited", 0.0),
                                ) from None
                            if op_name:
                                raise GcpError(
                                    f"pending operation {safe(op_name)}: {safe(exc)}",
                                    _gcp_status_code(exc),
                                    getattr(exc, "retries", 0),
                                    getattr(exc, "waited", 0.0),
                                ) from None
                            raise
                        ep["retries"] += ro
                        ep["wait_s"] += wo
                        try:
                            transcript = _gcp_file_transcript(response, uri, safe)
                        except GcpFileError as exc:
                            pending_objects.discard(object_name)
                            if cache:
                                cache.clear_pending(input_key, index)
                            raise GcpError(
                                f"{label} finished with an error: {safe(exc)}",
                                _gcp_status_code(exc),
                                0,
                                0.0,
                            ) from None
                        except Exception as exc:
                            if op_name:
                                raise GcpError(
                                    f"pending operation {safe(op_name)}: {safe(exc)}",
                                    _gcp_status_code(exc),
                                    0,
                                    0.0,
                                ) from None
                            raise
                        try:
                            result = parse_gcp_transcript(transcript, offset=offset)
                            if cache:
                                cache.put_chunk(input_key, index, result, offset, end)
                                cache.clear_pending(input_key, index)
                        except Exception as exc:
                            if op_name:
                                raise GcpError(
                                    f"pending operation {safe(op_name)}: {safe(exc)}",
                                    _gcp_status_code(exc),
                                    0,
                                    0.0,
                                ) from None
                            raise
                        pending_objects.discard(object_name)
                    result_words = [{**word, "seg": word.get("seg", 0) + segment_base} for word in result.get("words", [])]
                    ep_words.extend(result_words)
                    ep_segments.extend(result.get("segments", []))
                    segment_base += len(result.get("segments", []))
                    chunk_texts.append(result.get("text", ""))
                    chunk_timings.append(result.get("timing", "text"))
                    chunk_unaligned += result.get("unaligned", 0)
                text = " ".join(t for t in chunk_texts if t).strip()
                ep["text"] = text
                ep["segments"] = len(ep_segments)
                ep["unaligned_words"] = chunk_unaligned
                ep["timing"] = max(chunk_timings, key=_TIMING_RANK.__getitem__, default="text")
                if not text:
                    ep["error"] = "empty-transcript"
                else:
                    cards, faults = _gcp_cards(ep_words, ep_segments, duration)
                    ep["cue_count"] = len(cards)
                    if faults:
                        ep["cue_profile_faults"] = faults
                    _gcp_write_srt(srt_dir, video, model, cards)
        except KeyboardInterrupt:
            raise
        except GcpError as exc:
            ep["retries"] += getattr(exc, "retries", 0)
            ep["wait_s"] += getattr(exc, "waited", 0.0)
            message = safe(exc)
            ep["error"] = message if at_chunk is None else f"chunk {at_chunk}: {message}"
        except Exception as exc:
            message = safe(f"{type(exc).__name__}: {exc}")
            ep["error"] = message if at_chunk is None else f"chunk {at_chunk}: {message}"
        finally:
            if cleanup:
                for object_name in uploaded:
                    if object_name in pending_objects:
                        log("cleanup deferred: uploaded object belongs to a pending BatchRecognize operation; keeping it")
                        continue
                    try:
                        storage_client.bucket(bucket).blob(object_name).delete()
                    except Exception as exc:
                        log(f"cleanup failed for an uploaded object: {safe(exc)}")
        ep["wall_s"] = round(time.monotonic() - t0, 1)
        ep["wait_s"] = round(ep["wait_s"], 1)
        if "error" not in ep:
            run.words.extend({k: v for k, v in w.items() if k != "seg"} for w in ep_words)
            run.segments.extend(ep_segments)
            run.has_timestamps = run.has_timestamps or bool(ep_words)
            run.cue_count += ep.get("cue_count", 0)
        if cache:
            if "error" in ep:
                cache.put_episode(input_key, ep, [], [])
            else:
                cache.put_episode(input_key, ep, ep_words, ep_segments)
        run.episodes.append(ep)
        status = f"ERROR: {ep['error'][:80]}" if "error" in ep else f"ok, {ep.get('timing', 'text')} timings"
        log(f"{ep['episode'][:50]} {ep['wall_s']}s ({ep['retries']} retries, {ep['wait_s']}s waiting) [{status}]")
    return run


# ---------------------------------------------------------- Gemini transcription entrant
#
# `--models gemini:<model>` transcribes through Gemini's batch GenerateContent endpoint. Docs read 2026-12-15:
#   Gemini 3.5 Transcribe guide  https://ai.google.dev/gemini-api/docs/generate-content/transcribe
#     POST https://generativelanguage.googleapis.com/v1beta/models/<model>:generateContent, header x-goog-api-key;
#     parts[].inlineData {mimeType, data} (base64) or fileData {fileUri, mimeType}; inline request cap 20 MB total
#     (https://ai.google.dev/gemini-api/docs/audio); supported formats include FLAC audio/flac, MP3 audio/mp3, WAV;
#     generationConfig.audioTranscriptionConfig {languageCodes, wordTimestamp, diarization, customVocabulary, mode};
#     response candidates[0].content.parts[].audioTranscription {speakerLabel, words: [{word, startOffset, endOffset}]};
#     unary audio up to 1 hour, 30 minutes with diarization or word-level timestamps; customVocabulary cap 1000,
#     incompatible with diarization/timestamps; diarization up to 8 speakers; SMART incompatible with timestamps/diarization.
#   Gemini Transcribe 1 model doc  https://docs.cloud.google.com/gemini/platform/models/gemini/transcribe-1
#     up to 8 hours transcription and word-level timestamps; up to 15 minutes with speaker diarization (including when
#     combined with word-level timestamps); force-aligned word timestamps; custom vocabulary up to 1000; VERBATIM/SMART.
#   Gemini API pricing/terms      https://ai.google.dev/gemini-api/docs/pricing and .../logs-policy
#     free tier "Used to improve our products: Yes"; unpaid services data may be read by human reviewers.
#   Rate limits                   https://ai.google.dev/gemini-api/docs/rate-limits (RPM, TPM, RPD dimensions).
GEMINI_PREFIX = "gemini:"
GEMINI_BASE = "https://generativelanguage.googleapis.com/v1beta"
GEMINI_KEY_ENV_DEFAULT = "GEMINI_API_KEY"
GEMINI_ARMS = ("timing", "vocab")
GEMINI_ARM_DEFAULT = "timing"
GEMINI_LANGUAGE = "en-US"
GEMINI_VOCAB_MAX_TERMS = 1000
GEMINI_HONORIFICS = ("-san", "-kun", "-sama", "-senpai", "-chan")
GEMINI_INLINE_MAX_BYTES = 20_000_000  # docs: maximum request size is 20 MB, inline data included
GEMINI_CHUNK_MIN_S_DEFAULT = 600.0  # 10 min: catches an anime eyecatch around 11-12 min
GEMINI_CHUNK_MAX_S_DEFAULT = 840.0  # 14 min: inside every model/arm limit
GEMINI_LIMITS_S = {
    ("gemini-transcribe-1", "timing"): 15 * 60.0 - 1.0,  # docs: up to 15 min with diarization; stay below
    ("gemini-transcribe-1", "vocab"): 8 * 60 * 60.0,
    ("gemini-3.5-transcribe", "timing"): 30 * 60.0,
    ("gemini-3.5-transcribe", "vocab"): 60 * 60.0,
}
GEMINI_UNKNOWN_LIMIT_S = 15 * 60.0 - 1.0
GEMINI_CODECS = (("flac", None, "audio/flac"), ("mp3", 96, "audio/mp3"), ("mp3", 64, "audio/mp3"))
# 600 s for a 15-30 min chunk: well above the 180 s sized for the OpenAI-compatible endpoint, and enough headroom over
# upload plus batch transcription of a 30-min chunk without risking hours on a wedged socket.
GEMINI_TIMEOUT_S_DEFAULT = 600.0
# Documented ceiling for gemini-transcribe-1 output tokens (AI Studio model page, "Token and audio limits").
GEMINI_MAX_OUTPUT_TOKENS_DEFAULT = 262144

# A run of the same trimmed line repeated this many times in a row is a degenerate
# repetition loop, not speech: the #140 failure emitted every line twice (a run of 2
# is benign duplication), then one word about ten times to the end. 6 is three times
# the benign baseline and below the observed ~10, so it names the failure without
# flagging doubled lines; a genuine chorus rarely repeats one identical line 6 times
# in a row inside a single chunk.
GEMINI_LOOP_MIN_REPEAT = 6

# How far earlier a looping chunk's retry starts: small against the 600-840 s chunks,
# but enough to move the cut off the boundary that triggered the loop. No temperature
# knob instead: the documented generationConfig.audioTranscriptionConfig for this
# shape is {languageCodes, wordTimestamp, diarization, customVocabulary, mode} (see
# the docs comment above GEMINI_PREFIX, read 2026-12-15) -- the Transcribe guides
# document no sampling/temperature field for transcription, so the retry varies the
# audio boundary, never an undocumented request field.
GEMINI_LOOP_RETRY_SHIFT_S = 5.0


def _positive_int_flag(text: str) -> int:
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"invalid int value: {text!r}") from None
    if value <= 0:
        raise argparse.ArgumentTypeError(f"must be positive, got {value}")
    return value


class GeminiRun(ApiRun):
    """Result record for one Gemini transcription entrant (model, arm and codec in the report label)."""

    family = "gemini-transcribe"

    def __init__(self, name: str):
        super().__init__(name)
        self.gemini_arm = ""
        self.codec = ""
        self.codecs: set[str] = set()
        self.incomplete = ""
        self.max_output_tokens: int | None = None
        self.max_output_tokens_source = ""


def is_gemini_name(name: str) -> bool:
    return name.startswith(GEMINI_PREFIX)


def gemini_model(name: str) -> str:
    return name[len(GEMINI_PREFIX) :]


def gemini_label(name: str, arm: str, codec: str) -> str:
    return f"{name} (arm={arm}, codec={codec or 'none'})"


def gemini_chunk_limit_s(model: str, arm: str) -> float:
    return GEMINI_LIMITS_S.get((model, arm), GEMINI_UNKNOWN_LIMIT_S)


def gemini_chunk_window(model: str, arm: str, min_s: float, max_s: float, log=None) -> tuple[float, float]:
    """Clamp the requested [min, max] window to the documented per-model/arm duration limit."""
    limit = gemini_chunk_limit_s(model, arm)
    eff_max = min(float(max_s), limit)
    if eff_max < max_s and log:
        log(f"chunk max {max_s:g}s clamped to {eff_max:g}s ({model} {arm} limit)")
    eff_min = float(min_s)
    if eff_min >= eff_max:
        eff_min = eff_max * 0.8
        if log:
            log(f"chunk min {min_s:g}s >= max {eff_max:g}s; using {eff_min:.1f}s")
    return eff_min, eff_max


def _gemini_duration_s(value) -> float | None:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    if isinstance(value, str):
        text = value.strip()
        if text.endswith("s"):
            text = text[:-1]
        try:
            return float(text)
        except ValueError:
            return None
    return None


def find_gemini_repetition(text: str) -> tuple[str, int] | None:
    """The longest run of the same trimmed non-empty line repeated consecutively, if it reaches GEMINI_LOOP_MIN_REPEAT.

    Pure shape check on the chunk's response text: blank lines are skipped, not counted. Returns (line, count), longest
    run first-wins on ties, else None."""
    best: tuple[str, int] | None = None
    cur_line: str | None = None
    cur_n = 0

    def flush() -> None:
        nonlocal best
        if cur_line is not None and cur_n >= GEMINI_LOOP_MIN_REPEAT:
            if best is None or cur_n > best[1]:
                best = (cur_line, cur_n)

    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line == cur_line:
            cur_n += 1
        else:
            flush()
            cur_line, cur_n = line, 1
    flush()
    return best


def _gemini_loop_message(doc: dict, loop: tuple[str, int]) -> str:
    """The loop failure message: the repeated line (truncated), its count, finishReason and output tokens."""
    line, count = loop
    short = line if len(line) <= 80 else line[:77] + "..."
    reason = "STOP"
    for cand in doc.get("candidates") or []:
        finish = cand.get("finishReason") if isinstance(cand, dict) else None
        if finish != "STOP":
            reason = finish if isinstance(finish, str) and finish else "missing"
            break
    usage = doc.get("usageMetadata") if isinstance(doc, dict) else None
    tokens = None
    if isinstance(usage, dict):
        tokens = usage.get("candidatesTokenCount", usage.get("totalTokenCount"))
    tok_str = f"{tokens}" if isinstance(tokens, (int, float)) and not isinstance(tokens, bool) else "unknown"
    return f"repetition loop: {short} repeated {count} times (finishReason {reason}, {tok_str} output tokens)"


def _trim_gemini_retry_to_chunk(result: dict, offset: float) -> dict:
    """Drop a shifted retry's overlap: keep only words starting at or after the original chunk start.

    Absolute timestamps (the retry was parsed with the shifted start as its offset) decide, and a word is kept when
    its start is >= offset. Each timed segment is rebuilt from its kept words (start/end from the first/last kept
    word, text from their words, speaker id kept) and dropped when no word survives, so text, words and segments
    stay in step even for one segment covering the whole retry audio; untimed segments are kept since they cannot
    be placed, and the text is rebuilt from the clipped segments so the merged episode holds the previous chunk's
    tail once, not twice."""
    kept_words = [w for w in result.get("words", []) if w.get("start", offset) >= offset]
    used = [False] * len(kept_words)
    segments: list[dict] = []
    for seg in result.get("segments", []):
        seg_start = seg.get("start")
        seg_end = seg.get("end")
        if not isinstance(seg_start, (int, float)) or not isinstance(seg_end, (int, float)):
            segments.append(seg)
            continue
        picked: list[dict] = []
        for i, w in enumerate(kept_words):
            if used[i]:
                continue
            w_start = w.get("start")
            if not isinstance(w_start, (int, float)):
                continue
            if seg_start - 1e-6 <= w_start <= seg_end + 1e-6:
                used[i] = True
                picked.append(w)
        if not picked:
            continue
        clipped = {
            "text": " ".join(str(w.get("text", "")) for w in picked if w.get("text")),
            "start": min(w["start"] for w in picked),
            "end": max(w.get("end", w["start"]) for w in picked),
        }
        if seg.get("speaker") is not None:
            clipped["speaker"] = seg["speaker"]
        segments.append(clipped)
    result["words"] = kept_words
    result["segments"] = segments
    result["text"] = " ".join(s["text"] for s in segments if s.get("text"))
    return result


def _slice_wav_range(src_path: str, dst_path: str, start_s: float, end_s: float) -> None:
    """Copy the [start_s, end_s) frame range of a wav to a new wav, carrying the source params."""
    import wave

    with wave.open(src_path, "rb") as src:
        rate = src.getframerate()
        params = src.getparams()
        nframes = src.getnframes()
        start_f = max(0, int(round(start_s * rate)))
        end_f = max(start_f, min(nframes, int(round(end_s * rate))))
        src.setpos(start_f)
        frames = src.readframes(end_f - start_f)
    with wave.open(dst_path, "wb") as dst:
        dst.setparams(params)
        dst.writeframes(frames)


def parse_gemini_response(doc: dict, offset: float, arm: str = "timing") -> dict:
    """One chunk response -> the parse_api_response shape, with per-word/per-segment speaker ids kept.

    Gemini returns candidates[0].content.parts[]; each part may carry audioTranscription.speakerLabel and words with
    startOffset/endOffset strings like "0.100s" (word_timestamp/diarization), or plain text (vocab arm)."""
    cands = doc.get("candidates") or []
    if not cands:
        err = doc.get("error")
        msg = err.get("message") if isinstance(err, dict) else (str(err) if err else "no candidates")
        raise ValueError(f"Gemini response has no candidates: {msg}")
    parts = ((cands[0].get("content") or {}).get("parts") or []) if isinstance(cands[0], dict) else []
    words: list[dict] = []
    segments: list[dict] = []
    texts: list[str] = []
    unaligned = 0
    for part in parts:
        if not isinstance(part, dict):
            continue
        tx = part.get("audioTranscription") or part.get("audio_transcription") or {}
        if not isinstance(tx, dict):
            tx = {}
        speaker = tx.get("speakerLabel") or tx.get("speaker_label") or part.get("speakerLabel") or part.get("speaker_label")
        raw_words = tx.get("words") or []
        part_words: list[dict] = []
        for w in raw_words:
            if not isinstance(w, dict):
                continue
            wt = str(w.get("word", "")).strip()
            st = _gemini_duration_s(w.get("startOffset", w.get("start_offset")))
            en = _gemini_duration_s(w.get("endOffset", w.get("end_offset")))
            wsp = w.get("speakerLabel") or w.get("speaker_label") or speaker
            if st is None or en is None:
                unaligned += 1
                continue
            wd = {"text": wt, "start": st + offset, "end": en + offset}
            if wsp:
                wd["speaker"] = str(wsp)
            words.append(wd)
            part_words.append(wd)
        part_text = str(part.get("text") or tx.get("text") or "").strip()
        if not part_text:
            part_text = " ".join(str(w.get("word", "")).strip() for w in raw_words if isinstance(w, dict)).strip()
        if part_text:
            texts.append(part_text)
        if part_words:
            seg = {
                "text": part_text,
                "start": min(w["start"] for w in part_words),
                "end": max(w["end"] for w in part_words),
            }
            if speaker:
                seg["speaker"] = str(speaker)
            if seg["text"]:
                segments.append(seg)
        elif part_text and speaker:
            segments.append({"text": part_text, "speaker": str(speaker)})
    text = " ".join(t for t in texts if t).strip()
    unfinished: str | None = None
    for cand in cands:
        finish = cand.get("finishReason") if isinstance(cand, dict) else None
        if finish != "STOP":
            unfinished = finish if isinstance(finish, str) and finish else "missing"
            break
    if unfinished is not None:
        # Only a response that finished WITHOUT STOP can be a loop: a STOP response
        # that repeats a line is a chant in the audio, not a degenerate decode.
        loop = find_gemini_repetition(text)
        if loop is not None:
            raise GeminiRepetitionLoop(_gemini_loop_message(doc, loop))
        raise ApiIncompleteResponse(f"Gemini finishReason {unfinished}: chunk is incomplete")
    timed_segments = any(isinstance(s.get("start"), (int, float)) and isinstance(s.get("end"), (int, float)) for s in segments)
    if words:
        timing = "word"
    elif timed_segments:
        timing = "segment"
    else:
        timing = "text"
        unaligned = len(normalise_words(text))
    if not segments and text:
        segments = [{"text": text}]
    return {"text": text, "words": words, "segments": segments, "timing": timing, "unaligned": unaligned}


def _glossary_bakeoff():
    from tools import glossary_asr_bakeoff

    return glossary_asr_bakeoff


def _gemini_prompt_terms(prompt: str) -> list[str]:
    """Terms after 'Spell names correctly:', split at sentence boundaries and commas, with labels stripped."""
    marker = "Spell names correctly:"
    if marker not in prompt:
        return []
    out = []
    for sentence in re.split(r"(?<=[.!?;])\s+|\n+", prompt.split(marker, 1)[1].strip()):
        sentence = sentence.strip().rstrip(".")
        if not sentence:
            continue
        if ":" in sentence:
            label, rest = sentence.rsplit(":", 1)
            if label.strip() and rest.strip():
                sentence = rest.strip()
        for item in sentence.split(","):
            item = item.strip().strip(".").strip()
            if item:
                out.append(item)
    return out


def build_gemini_vocabulary(
    gloss: dict, cfg: dict | None = None, show: str = "", max_terms: int = GEMINI_VOCAB_MAX_TERMS
) -> tuple[list[str], dict]:
    """Glossary names, phrases, hard-fix values and prompt terms plus reserved Japanese honorifics, capped and deduplicated."""
    import glossary

    terms: list[str] = []
    seen: set[str] = set()

    def add(value) -> None:
        if not isinstance(value, str):
            return
        text = value.strip()
        if text and text.lower() not in seen:
            seen.add(text.lower())
            terms.append(text)

    for n in gloss.get("names") or []:
        add(n)
    for p in gloss.get("phrases") or []:
        add(p)
    for v in (gloss.get("token_fixes") or {}).values():
        add(v)
    for v in (gloss.get("phrase_fixes") or {}).values():
        add(v)
    for v in ((cfg or {}).get("hard_fixes") or {}).values():
        add(v)
    for item in _gemini_prompt_terms(glossary.prompt_for(gloss, show)):
        add(item)
    honorific_set = {h.lower() for h in GEMINI_HONORIFICS}
    glossary_terms = [t for t in terms if t.lower() not in honorific_set]
    reserved = list(GEMINI_HONORIFICS)[:max_terms]
    budget = max(0, max_terms - len(reserved))
    kept = glossary_terms[:budget] + reserved
    dropped = glossary_terms[budget:]
    info = {
        "total": len(glossary_terms) + len(reserved),
        "kept": len(kept),
        "truncated": bool(dropped) or len(reserved) < len(GEMINI_HONORIFICS),
        "dropped": len(dropped),
        "dropped_sample": dropped[:5],
    }
    return kept, info


def make_gemini_vocab_fn(gloss_dir: str | None):
    """Per-episode custom_vocabulary builder: glossary lookup via tools.glossary_asr_bakeoff.find_glossary + prompt_for."""
    if not gloss_dir:
        raise ValueError("--gemini-arm vocab needs --glossaries DIR (a directory of <show>.json glossaries)")

    def vocab_for(video: str) -> list[str]:
        import glossary

        found = _glossary_bakeoff().find_glossary(video, gloss_dir)
        if found is None:
            vocab, _ = build_gemini_vocabulary(glossary.load_dict({}), None, "")
            print(
                f"  gemini vocab: no glossary for {os.path.basename(video)} in {gloss_dir}; using honorifics only",
                flush=True,
            )
            return vocab
        show, path = found
        try:
            with open(path, encoding="utf-8") as f:
                raw = json.load(f)
            if not isinstance(raw, dict):
                raise ValueError("not a JSON object")
        except Exception as e:
            vocab, _ = build_gemini_vocabulary(glossary.load_dict({}), None, "")
            print(
                f"  gemini vocab: {os.path.basename(video)}: glossary {path} unreadable ({e}); using honorifics only",
                flush=True,
            )
            return vocab
        gloss = glossary.load_dict(raw)
        vocab, info = build_gemini_vocabulary(gloss, raw, show)
        if info["truncated"]:
            sample = ", ".join(info["dropped_sample"])
            note = f" TRUNCATED: dropped {info['dropped']} term(s) over {GEMINI_VOCAB_MAX_TERMS} (first: {sample})"
        else:
            note = ""
        print(
            f"  gemini vocab: {os.path.basename(video)}: show={show!r} {info['kept']}/{info['total']} terms{note}",
            flush=True,
        )
        return vocab

    return vocab_for


def encode_gemini_audio(wav_path: str, codec: str, bitrate: int | None = None) -> bytes:
    """Encode a chunk as 16 kHz mono FLAC, or MP3 at ``bitrate`` kbps, through ffmpeg."""
    suffix = ".flac" if codec == "flac" else ".mp3"
    fd, out_path = tempfile.mkstemp(prefix="gemini-chunk-", suffix=suffix)
    os.close(fd)
    cmd = ["ffmpeg", "-nostdin", "-y", "-v", "error", "-i", wav_path, "-ac", "1", "-ar", "16000"]
    if codec == "flac":
        cmd += ["-c:a", "flac"]
    else:
        bitrate = 64 if bitrate is None else int(bitrate)
        cmd += ["-c:a", "libmp3lame", "-b:a", f"{bitrate}k"]
    cmd.append(out_path)
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=FFMPEG_TIMEOUT, stdin=subprocess.DEVNULL)
        if r.returncode != 0:
            err = r.stderr.decode("utf-8", "replace")[:200] if isinstance(r.stderr, bytes) else str(r.stderr)[:200]
            raise ApiError(f"{codec} encode failed: {err}")
        with open(out_path, "rb") as f:
            return f.read()
    finally:
        try:
            os.remove(out_path)
        except OSError:
            pass


def _gemini_body(audio: bytes, mime_type: str, config: dict, max_output_tokens: int = GEMINI_MAX_OUTPUT_TOKENS_DEFAULT) -> bytes:
    import base64

    doc = {
        "contents": [{"parts": [{"inlineData": {"mimeType": mime_type, "data": base64.b64encode(audio).decode("ascii")}}]}],
        "generationConfig": {
            "maxOutputTokens": max_output_tokens,
            "audioTranscriptionConfig": config,
        },
    }
    return json.dumps(doc).encode("utf-8")


def gemini_chunk_body(
    wav_path: str, config: dict, encode=None, max_output_tokens: int = GEMINI_MAX_OUTPUT_TOKENS_DEFAULT
) -> tuple[bytes, str]:
    """Encode one chunk, preferring FLAC and falling back to MP3 96/64 kbps until the request fits the 20 MB cap."""
    encoder = encode or encode_gemini_audio
    last_size = 0
    for codec, bitrate, mime in GEMINI_CODECS:
        audio = encoder(wav_path, codec, bitrate)
        body = _gemini_body(audio, mime, config, max_output_tokens=max_output_tokens)
        if len(body) <= GEMINI_INLINE_MAX_BYTES:
            label = "flac" if codec == "flac" else f"mp3-{bitrate}k"
            return body, label
        last_size = len(body)
    raise ApiError(
        f"chunk request ({last_size} bytes) exceeds the {GEMINI_INLINE_MAX_BYTES} byte inline cap; reduce --gemini-chunk-max-s"
    )


def _gemini_failed_record(doc: dict) -> dict:
    """The minimal failed-chunk record: finishReason, usageMetadata and the response text only."""
    candidates = doc.get("candidates") if isinstance(doc, dict) else None
    candidates = candidates if isinstance(candidates, list) else []
    finish_reason = "missing"
    for candidate in candidates:
        if isinstance(candidate, dict) and candidate.get("finishReason") != "STOP":
            value = candidate.get("finishReason")
            finish_reason = value if isinstance(value, str) and value else "missing"
            break
    texts: list[str] = []
    if candidates and isinstance(candidates[0], dict):
        content = candidates[0].get("content") or {}
        parts = content.get("parts") if isinstance(content, dict) else None
        for part in parts or []:
            if not isinstance(part, dict):
                continue
            text = part.get("text")
            if isinstance(text, str) and text:
                texts.append(text)
            tx = part.get("audioTranscription") or part.get("audio_transcription")
            if isinstance(tx, dict):
                tx_text = tx.get("text")
                if isinstance(tx_text, str) and tx_text:
                    texts.append(tx_text)
                elif isinstance(tx.get("words"), list):
                    words = [str(w.get("word", "")) for w in tx["words"] if isinstance(w, dict) and w.get("word")]
                    if words:
                        texts.append(" ".join(words))
    return {
        "finishReason": finish_reason,
        "usageMetadata": doc.get("usageMetadata") if isinstance(doc, dict) else None,
        "text": "\n".join(texts),
    }


def _write_failed_gemini_response(cache, episode: str, chunk_index: int | None, doc: dict, log) -> None:
    """Save an incomplete Gemini response under <cache dir>/failed/ without ever masking the original error."""
    if cache is None:
        log(f"chunk {chunk_index}: incomplete response not saved: no cache directory (--out unset)")
        return
    import datetime

    cache_dir = os.path.dirname(os.path.abspath(cache.path))
    failed_dir = os.path.join(cache_dir, "failed")
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = os.path.join(failed_dir, f"{episode}-chunk{chunk_index}-{stamp}.json")
    try:
        os.makedirs(failed_dir, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(_gemini_failed_record(doc), f, indent=2)
        log(f"chunk {chunk_index}: failed response saved -> {path}")
    except Exception as e:
        log(f"WARNING: could not write failed response for {episode} chunk {chunk_index}: {type(e).__name__}: {e}")


def run_gemini(
    name: str,
    videos: list[str],
    gemini_key_env: str | None = None,
    arm: str | None = None,
    chunk_min_s: float | None = None,
    chunk_max_s: float | None = None,
    glossaries: str | None = None,
    out_path: str = "",
    timeout_s: float | None = None,
    max_output_tokens: int | None = None,
    transport=None,
    sleep=None,
    rng=None,
) -> GeminiRun:
    """Transcribe every episode through Gemini's batch generateContent endpoint, chunk by chunk."""
    import hashlib
    import random

    transport = transport or urllib_transport
    sleep = sleep or time.sleep
    rng = rng or random.Random()
    run = GeminiRun(name)
    model = gemini_model(name)
    key_env = _api_default(gemini_key_env, GEMINI_KEY_ENV_DEFAULT, "--gemini-key-env")
    arm = _api_default(arm, GEMINI_ARM_DEFAULT, "--gemini-arm")
    chunk_min_s = float(_api_default(chunk_min_s, GEMINI_CHUNK_MIN_S_DEFAULT, "--gemini-chunk-min-s", " s"))
    chunk_max_s = float(_api_default(chunk_max_s, GEMINI_CHUNK_MAX_S_DEFAULT, "--gemini-chunk-max-s", " s"))
    timeout_s = float(_api_default(timeout_s, GEMINI_TIMEOUT_S_DEFAULT, "--gemini-timeout-s", " s"))
    max_output_tokens_default = max_output_tokens is None
    max_output_tokens = int(_api_default(max_output_tokens, GEMINI_MAX_OUTPUT_TOKENS_DEFAULT, "--gemini-max-output-tokens"))
    run.gemini_arm = arm
    run.max_output_tokens = max_output_tokens
    run.max_output_tokens_source = "default" if max_output_tokens_default else "flag"
    run.api_base = GEMINI_BASE
    if arm not in GEMINI_ARMS:
        run.error = f"--gemini-arm {arm!r}: expected one of {GEMINI_ARMS}"
    elif "-live" in model:
        run.error = f"{model} is a live model; gemini: entrants use batch GenerateContent models only"
    elif chunk_min_s <= 0 or chunk_max_s <= 0:
        run.error = f"chunk window {chunk_min_s:g}-{chunk_max_s:g}s must be positive"
    elif timeout_s <= 0:
        run.error = f"--gemini-timeout-s {timeout_s:g} must be positive"
    elif max_output_tokens <= 0:
        run.error = f"--gemini-max-output-tokens {max_output_tokens} must be positive"
    key = os.environ.get(key_env, "")
    if not run.error and not key:
        run.error = "the API key environment variable named by --gemini-key-env is unset or empty"
    if run.error:
        print(f"  {name}: NOT RUN: {run.error}", flush=True)
        return run

    def log(msg: str) -> None:
        print(f"  {name}: {_redact(msg, key)}", flush=True)

    if (model, arm) not in GEMINI_LIMITS_S:
        log(f"unknown model {model} arm {arm}: using conservative {gemini_chunk_limit_s(model, arm):g}s chunk limit")
    min_s, max_s = gemini_chunk_window(model, arm, chunk_min_s, chunk_max_s, log=log)
    vocab_for = None
    if arm == "vocab":
        try:
            vocab_for = make_gemini_vocab_fn(glossaries)
        except ValueError as e:
            run.error = str(e)
            print(f"  {name}: NOT RUN: {run.error}", flush=True)
            return run
    url = f"{GEMINI_BASE}/models/{model}:generateContent"
    cache_base = f"{url}|arm={arm}|chunking=silence|min={min_s:g}|max={max_s:g}"
    cache = _ApiCache(out_path, f"{name}@{arm}", cache_base, max_s) if out_path else None
    print(
        f"  {name} arm={arm}: POST {url} model={model} key from environment language={GEMINI_LANGUAGE} "
        f"maxOutputTokens={max_output_tokens}{' (default)' if max_output_tokens_default else ''} "
        f"chunk={min_s:g}-{max_s:g}s silence-codec=flac|mp3-96k|64k "
        + (f"results -> {cache.path}" if cache else "no --out: results are not persisted per episode"),
        flush=True,
    )
    stopped = ""
    headers = {"x-goog-api-key": key, "Content-Type": "application/json", "Accept": "application/json"}
    for v in videos:
        ep: dict = {"episode": os.path.basename(v)}
        vocab = vocab_for(v) if vocab_for else None
        path_hash = hashlib.sha256(os.path.abspath(v).encode("utf-8")).hexdigest()
        input_key = path_hash
        if vocab is not None:
            vocab_hash = hashlib.sha256(json.dumps(vocab, ensure_ascii=False).encode("utf-8")).hexdigest()[:12]
            input_key = f"{path_hash}:{vocab_hash}"
        done = cache.episodes.get(input_key) if cache else None
        if done and "error" not in done["ep"]:
            ep = {**done["ep"], "resumed": True}
            run.words.extend(done["words"])
            run.segments.extend(done["segments"])
            run.episodes.append(ep)
            for codec in str(ep.get("codec", "")).split("+"):
                if codec:
                    run.codecs.add(codec)
            log(f"{ep['episode'][:50]} resumed from {cache.path}")
            continue
        if stopped:
            ep.update(error=f"not-run: {stopped}", wall_s=0.0, retries=0, wait_s=0.0)
            run.episodes.append(ep)
            continue
        config = {"mode": "VERBATIM", "languageCodes": [GEMINI_LANGUAGE]}
        if arm == "timing":
            config.update({"wordTimestamp": True, "diarization": True})
        else:
            config["customVocabulary"] = list(vocab or [])
        t0 = time.monotonic()
        ep.update(retries=0, wait_s=0.0)
        results: list[dict] = []
        ep_codecs: set[str] = set()
        at_chunk: int | None = None
        cacheable = True
        loop_capture_saved = False
        raw_doc: dict | None = None
        try:
            with tempfile.TemporaryDirectory() as td:
                wav = _extract_dub_wav(v, td)
                if wav is None:
                    raise ApiError("no-eng-dub-or-extract-failed")
                for index, (offset, chunk_path) in enumerate(chunk_wav(wav, max_s, td, min_s=min_s)):
                    at_chunk = index
                    loop_capture_saved = False
                    end = _chunk_end_s(offset, chunk_path)
                    cached = cache.get_chunk(input_key, index, offset, end) if cache else None
                    if cached is not None:
                        results.append(cached)
                        if cached.get("codec"):
                            ep_codecs.add(str(cached["codec"]))
                        continue
                    body, codec_label = gemini_chunk_body(chunk_path, config, max_output_tokens=max_output_tokens)
                    raw_doc = None
                    doc, retries, waited = _request_json(
                        url,
                        headers,
                        body,
                        key=key,
                        transport=transport,
                        sleep=sleep,
                        rng=rng,
                        log=log,
                        verbose_json_on_400=False,
                        timeout=timeout_s,
                        ambiguous_timeout_retries=1,
                    )
                    raw_doc = doc
                    ep["retries"] += retries
                    ep["wait_s"] += waited
                    if isinstance(doc, dict) and doc.get("error"):
                        raise ApiError(
                            f"HTTP 200 error: {_error_text(json.dumps(doc).encode('utf-8'), key)}", 200, retries, waited
                        )
                    try:
                        result = parse_gemini_response(doc, offset, arm)
                    except GeminiRepetitionLoop as loop_err:
                        # The original looping response is captured before retrying, so a
                        # successful retry still leaves the evidence (the outer handler
                        # skips its own save for this chunk via loop_capture_saved).
                        _write_failed_gemini_response(cache, ep["episode"], index, doc, log)
                        loop_capture_saved = True
                        if arm == "vocab":
                            # The text-only arm has no timestamps, so a shifted retry's
                            # overlap could not be trimmed; and the Transcribe guides
                            # document no sampling knob for this request shape (parameter
                            # reference lists only language_codes, custom_vocabulary,
                            # word_timestamp, diarization, mode -- https://ai.google.dev/gemini-api/docs/generate-content/transcribe
                            # and https://docs.cloud.google.com/gemini/platform/models/gemini/transcribe-1),
                            # so there is no other documented request change to retry with.
                            log(f"chunk {index}: {loop_err} -- no retry on the vocab arm")
                            raise
                        # One visible retry with a different request: the chunk re-cut
                        # GEMINI_LOOP_RETRY_SHIFT_S earlier. The shifted start/end differ from
                        # the failed boundary, so this neither uses nor poisons that boundary's
                        # cache entry; the retry lands under its own shifted offsets.
                        retry_start = max(0.0, offset - GEMINI_LOOP_RETRY_SHIFT_S)
                        if retry_start >= offset:
                            log(f"chunk {index}: {loop_err} -- at the episode start, no earlier audio to retry from")
                            raise
                        log(f"chunk {index}: {loop_err} -- retrying once from {retry_start:.1f}s")
                        retry_hit = cache.get_chunk(input_key, index, retry_start, end) if cache else None
                        if retry_hit is not None:
                            result = retry_hit
                            if result.get("codec"):
                                ep_codecs.add(str(result["codec"]))
                            results.append(result)
                            log(f"chunk {index}: retry reused the shifted cache entry")
                        else:
                            retry_path = os.path.join(td, f"chunk_{index:03d}_retry.wav")
                            _slice_wav_range(wav, retry_path, retry_start, end)
                            retry_body, retry_codec = gemini_chunk_body(retry_path, config, max_output_tokens=max_output_tokens)
                            retry_doc, retry_retries, retry_waited = _request_json(
                                url,
                                headers,
                                retry_body,
                                key=key,
                                transport=transport,
                                sleep=sleep,
                                rng=rng,
                                log=log,
                                verbose_json_on_400=False,
                                timeout=timeout_s,
                                ambiguous_timeout_retries=1,
                            )
                            raw_doc = retry_doc
                            ep["retries"] += retry_retries
                            ep["wait_s"] += retry_waited
                            if isinstance(retry_doc, dict) and retry_doc.get("error"):
                                raise ApiError(
                                    f"HTTP 200 error: {_error_text(json.dumps(retry_doc).encode('utf-8'), key)}",
                                    200,
                                    retry_retries,
                                    retry_waited,
                                ) from None  # a new error on the retry, not caused by the loop
                            result = parse_gemini_response(retry_doc, retry_start, arm)
                            if result.get("timing") == "text":
                                # No absolute times: the overlap cannot be trimmed, so the
                                # retry must not merge (it would double the transcript).
                                log(f"chunk {index}: retry has no timestamps to trim the overlap -- keeping the loop error")
                                raise loop_err
                            result = _trim_gemini_retry_to_chunk(result, offset)
                            if not result.get("words") and not result.get("text"):
                                log(f"chunk {index}: retry holds only already-transcribed audio -- keeping the loop error")
                                raise loop_err
                            result["codec"] = retry_codec
                            results.append(result)
                            ep_codecs.add(retry_codec)
                            if cache:
                                cache.put_chunk(input_key, index, result, retry_start, end)
                            log(f"chunk {index}: retry from {retry_start:.1f}s ok")
                    else:
                        result["codec"] = codec_label
                        results.append(result)
                        ep_codecs.add(codec_label)
                        if cache:
                            cache.put_chunk(input_key, index, result, offset, end)
        except ApiAuthError as e:
            stopped_auth = _api_auth_stop(run, ep, e, at_chunk, log)
            if stopped_auth is None:
                return run
            stopped = stopped_auth
        except ApiError as e:
            ep["retries"] += e.retries
            ep["wait_s"] += e.waited
            ep["error"] = _redact(str(e), key) if at_chunk is None else f"chunk {at_chunk}: {_redact(str(e), key)}"
            if isinstance(e, ApiIncompleteResponse):
                if not loop_capture_saved:
                    # The loop path saves the original response before retrying;
                    # only save here when that did not already happen for this chunk.
                    raw = raw_doc if isinstance(raw_doc, dict) else {}
                    _write_failed_gemini_response(cache, ep["episode"], at_chunk, raw, log)
                cacheable = False
                stopped = f"incomplete response at {ep['episode']} chunk {at_chunk}: {_redact(str(e), key)}"
                run.incomplete = stopped
                log(f"STOPPED: {stopped}")
            if isinstance(e, ApiRateLimited):
                stopped = f"rate limited at {ep['episode']} ({_redact(str(e), key)[:120]})"
        except Exception as e:
            ep["error"] = _redact(f"{type(e).__name__}: {e}", key)
        ep["wall_s"] = round(time.monotonic() - t0, 1)
        ep["wait_s"] = round(ep["wait_s"], 1)
        ep_words = [w for r in results for w in r["words"]]
        ep_segments = [s for r in results for s in r["segments"]]
        if ep_codecs:
            ep["codec"] = "+".join(sorted(ep_codecs))
            run.codecs.update(ep_codecs)
        if "error" not in ep:
            text = " ".join(r["text"] for r in results if r["text"])
            ep["text"] = text
            ep["segments"] = len(ep_segments)
            ep["unaligned_words"] = sum(r["unaligned"] for r in results)
            ep["timing"] = max((r["timing"] for r in results), key=_TIMING_RANK.__getitem__, default="text")
            if not text:
                ep["error"] = "empty-transcript"
            else:
                run.words.extend(ep_words)
                run.segments.extend(ep_segments)
                run.has_timestamps = run.has_timestamps or bool(ep_words)
        if cache and cacheable:
            cache.put_episode(input_key, ep, ep_words if "error" not in ep else [], ep_segments if "error" not in ep else [])
        run.episodes.append(ep)
        status = f"ERROR: {ep['error'][:80]}" if "error" in ep else f"ok, {ep['timing']} timings"
        log(f"{ep['episode'][:50]} {ep['wall_s']}s ({ep['retries']} retries, {ep['wait_s']}s waiting) [{status}]")
    run.codec = "+".join(sorted(run.codecs))
    return run


# --------------------------------------------------------------------- entrant list


WHISPER_FAMILY = ("whisper", "large-v3", "large-v2", "distil", "medium", "small", "base", "tiny")


def is_whisper_name(name: str) -> bool:
    """Route an --models entry to the faster-whisper runner.

    Anything that looks like a HF NeMo id (org/name) whose model name does NOT contain a
    whisper-family token is NeMo (or Qwen -- see is_qwen_name, checked first in
    run_entrant). ``nvidia/parakeet-tdt-0.6b-v3``, ``nvidia/canary-1b-v2`` -> NeMo;
    ``large-v3-turbo``, ``deepdml/faster-distil-whisper-large-v3`` -> faster-whisper."""
    stem = name.rsplit("/", 1)[-1].lower()
    return any(tok in stem for tok in WHISPER_FAMILY)


def is_qwen_name(name: str) -> bool:
    """Route an --models entry to the Qwen3-ASR runner.

    Checked on the HF org prefix ("qwen/...") rather than a substring match on the
    model name: NeMo's own ``nvidia/canary-qwen-2.5b`` contains "qwen" in its name (it
    uses a Qwen LLM as its decoder) but needs the NeMo backend, not this one -- an "in"
    check would misroute it."""
    return name.lower().startswith("qwen/")


def is_cohere_name(name: str) -> bool:
    """Route an --models entry to the Cohere Transcribe 2 runner.

    On the HF org prefix ("coherelabs/", case-insensitive), the same reasoning as
    is_qwen_name: a third-party repack under another org (a GGUF build, say) needs another
    backend. Without this check a CohereLabs id falls through to run_nemo and fails."""
    return name.lower().startswith("coherelabs/")


def is_granite_name(name: str) -> bool:
    """Route an --models entry to the IBM Granite Speech runner (HF org prefix, case-insensitive)."""
    return name.lower().startswith("ibm-granite/")


def _entrant_label(name: str, run, *, device: str, compute_type: str, qwen_context: str, granite_biasing: str) -> str:
    """The normal report label for an entrant, shared by the success path and the fatal-CUDA path.

    The order matches the run_entrant dispatch: a moss: or api: id can look like
    another family, so those routers come first. _fatal_cuda_entry prefers the
    partial run's label, so stamping this there keeps a later fresh-process report
    for the same model on the same label (merge's duplicate-label refusal)."""
    if is_moss_name(name):
        return moss_label(
            name,
            getattr(run, "moss_chunk_s", 0) or MOSS_CHUNK_S_DEFAULT,
            getattr(run, "moss_max_new_tokens", 0) or MOSS_MAX_NEW_TOKENS_DEFAULT,
        )
    if is_gemini_name(name):
        return gemini_label(name, getattr(run, "gemini_arm", "") or GEMINI_ARM_DEFAULT, getattr(run, "codec", ""))
    if is_api_name(name):
        return name
    if is_fish_name(name):
        return fish_label(name, getattr(run, "fish_arm", "") or FISH_ARM_DEFAULT)
    if is_gcp_name(name):
        return gcp_label(name, getattr(run, "gcp_arm", "") or GCP_ARM_DEFAULT)
    if is_crisper_name(name):
        return crisper_label(
            f"{name} (fp16)" if device == "cuda" else name,
            getattr(run, "crisper_mode", "") or CRISPER_MODE_DEFAULT,
        )
    if is_whisper_name(name):
        return f"{name} ({compute_type})"
    if is_qwen_name(name):
        return qwen_label(f"{name} (fp16)" if device == "cuda" else name, qwen_context)
    if is_cohere_name(name):
        return f"{name} (fp16)" if device == "cuda" else name
    if is_granite_name(name):
        return granite_label(f"{name} (fp16)" if device == "cuda" else name, granite_biasing)
    return f"{name} (fp16)" if device == "cuda" else name


def run_entrant(
    name: str,
    videos: list[str],
    compute_type: str,
    model_dir: str,
    device: str,
    cohere_chunk_s: float | None = None,
    cohere_transcript_mode: str | None = None,
    qwen_context: str = QWEN_CONTEXT_DEFAULT,
    qwen_context_for=None,
    api_base: str | None = None,
    api_key_env: str | None = None,
    api_chunk_s: float | None = None,
    api_silence_chunks: bool = False,
    moss_base: str | None = None,
    moss_key_env: str | None = None,
    moss_chunk_s: float | None = None,
    moss_max_new_tokens: int | None = None,
    gemini_key_env: str | None = None,
    gemini_arm: str | None = None,
    gemini_chunk_min_s: float | None = None,
    gemini_chunk_max_s: float | None = None,
    gemini_timeout_s: float | None = None,
    gemini_max_output_tokens: int | None = None,
    gemini_glossaries: str | None = None,
    out_path: str = "",
    granite_biasing: str = GRANITE_BIAS_DEFAULT,
    granite_keywords_for=None,
    fish_arm: str = FISH_ARM_DEFAULT,
    fish_keyterms_for=None,
    gcp_arm: str = GCP_ARM_DEFAULT,
    gcp_phrases_for=None,
    gcp_max_usd: float | None = None,
    gcp_budget: GcpBudget | None = None,
    gcp_srt_dir: str | None = None,
    cleanup: bool = False,
    crisper_mode: str | None = None,
) -> dict:
    """Dispatch one --models entry to its runner, then shape its report entry.

    The report's "model" label carries the precision alongside the name: whisper
    entrants can run at any --compute-type, NeMo/Qwen entrants are always cast to fp16
    on cuda (neither has an int8 inference path -- see the module docstring), so two
    runs of the "same" model at different precision need distinct labels or they
    collide as one entrant in the pairwise-agreement table."""
    run: WhisperRun | NemoRun | QwenRun | CohereRun | ApiRun | GeminiRun | GraniteRun | MossRun | FishRun | GcpRun | CrisperRun
    try:
        if is_moss_name(name):  # first: a moss: model id can look like any other family
            run = run_moss(
                name,
                videos,
                moss_base=moss_base,
                moss_key_env=moss_key_env,
                chunk_s=moss_chunk_s,
                max_new_tokens=moss_max_new_tokens,
                out_path=out_path,
            )
        elif is_gemini_name(name):
            run = run_gemini(
                name,
                videos,
                gemini_key_env=gemini_key_env,
                arm=gemini_arm,
                chunk_min_s=gemini_chunk_min_s,
                chunk_max_s=gemini_chunk_max_s,
                glossaries=gemini_glossaries,
                out_path=out_path,
                timeout_s=gemini_timeout_s,
                max_output_tokens=gemini_max_output_tokens,
            )
        elif is_api_name(name):  # after moss and gemini: an api: name can look like any other family
            run = run_api(
                name,
                videos,
                api_base=api_base,
                api_key_env=api_key_env,
                chunk_s=api_chunk_s,
                out_path=out_path,
                silence_chunks=api_silence_chunks,
            )
        elif is_fish_name(name):
            run = run_fish(
                name,
                videos,
                api_base=api_base,
                api_key_env=api_key_env,
                chunk_s=api_chunk_s,
                out_path=out_path,
                silence_chunks=api_silence_chunks,
                arm=fish_arm,
                keyterms_for=fish_keyterms_for,
            )
        elif is_gcp_name(name):
            run = run_gcp(
                name,
                videos,
                arm=gcp_arm,
                phrases_for=gcp_phrases_for,
                max_usd=gcp_max_usd,
                budget=gcp_budget,
                out_path=out_path,
                srt_dir=gcp_srt_dir,
                cleanup=cleanup,
            )
        elif is_crisper_name(name):
            run = run_crisper(name, videos, device, mode=crisper_mode)
        elif is_whisper_name(name):
            run = run_whisper(name, videos, compute_type, model_dir)
        elif is_qwen_name(name):
            run = run_qwen(name, videos, device, context_for=qwen_context_for)
        elif is_cohere_name(name):
            run = run_cohere(name, videos, device, chunk_s=cohere_chunk_s, transcript_mode=cohere_transcript_mode)
        elif is_granite_name(name):
            run = run_granite(name, videos, device, keywords_for=granite_keywords_for, bias_mode=granite_biasing)
        else:
            run = run_nemo(name, videos, device)
    except FatalCudaError as e:
        # Stamp the normal report label on the partial run so the fatal entry
        # merges with a later fresh-process report for the same model and dtype.
        e.run.label = getattr(e.run, "label", None) or _entrant_label(
            name, e.run, device=device, compute_type=compute_type, qwen_context=qwen_context, granite_biasing=granite_biasing
        )
        raise
    label = getattr(run, "label", None) or _entrant_label(
        name, run, device=device, compute_type=compute_type, qwen_context=qwen_context, granite_biasing=granite_biasing
    )

    entry: dict = {
        "model": label,
        "family": run.family,
        "load_s": run.load_s,
        "peak_vram_mib": run.peak_vram_mib,
        "has_word_timestamps": bool(run.words),
        "episodes": run.episodes,
    }
    if isinstance(run, ApiRun):
        entry["api_base"] = getattr(run, "api_base", None)
        timings = [ep["timing"] for ep in run.episodes if "timing" in ep and "error" not in ep]
        entry["timing_source"] = max(timings, key=_TIMING_RANK.__getitem__) if timings else None
    if isinstance(run, GraniteRun):
        entry["text_style"] = getattr(
            run, "text_style", "no punctuation or casing (model output; WER/agreement normalise case and punctuation)"
        )
        entry["granite_bias"] = getattr(run, "granite_bias", granite_biasing)
        timings = [ep["timing"] for ep in run.episodes if "timing" in ep and "error" not in ep]
        entry["timing_source"] = max(timings, key=_TIMING_RANK.__getitem__) if timings else None
    if getattr(run, "aligner_error", ""):
        entry["aligner_error"] = run.aligner_error
    if isinstance(run, GeminiRun):
        entry["gemini_arm"] = run.gemini_arm
        entry["gemini_codec"] = run.codec
        entry["gemini_max_output_tokens"] = run.max_output_tokens
        entry["gemini_max_output_tokens_source"] = run.max_output_tokens_source
        entry["segment_rows"] = run.segments
        if getattr(run, "incomplete", ""):
            entry["incomplete"] = run.incomplete
    if isinstance(run, MossRun):
        entry["moss_chunk_s"] = run.moss_chunk_s
        entry["moss_max_new_tokens"] = run.moss_max_new_tokens
        entry["speaker_id_scope"] = "per-chunk"
    if isinstance(run, FishRun):
        entry["fish_arm"] = run.fish_arm
        entry["fish_route"] = run.fish_route
        entry["speaker_id_scope"] = "per-chunk"
        entry["confidence_source"] = "none"
        entry["confidence_missing_fields"] = ["avg_logprob", "no_speech_prob", "prob"]
        entry["segment_rows"] = run.segments
    if isinstance(run, GcpRun):
        entry["gcp_model"] = run.gcp_model or gcp_model(name)
        entry["gcp_location"] = run.gcp_location
        entry["gcp_arm"] = run.gcp_arm
        entry["confidence_source"] = "none"
        entry["confidence_missing_fields"] = ["avg_logprob", "no_speech_prob", "prob"]
        entry["segment_rows"] = run.segments
        entry["cue_count"] = sum(ep.get("cue_count", 0) for ep in run.episodes)
        entry["runtime_s"] = round(sum(ep.get("wall_s", 0.0) for ep in run.episodes), 1)
        if run.estimated_usd is not None:
            entry["gcp_estimated_usd"] = run.estimated_usd
        if run.estimated_minutes is not None:
            entry["gcp_estimated_minutes"] = run.estimated_minutes
    if isinstance(run, CrisperRun):
        entry["crisper_mode"] = run.crisper_mode
        entry["confidence_source"] = getattr(run, "confidence_source", "none")
        entry["confidence_missing_fields"] = list(
            getattr(run, "confidence_missing_fields", ["avg_logprob", "no_speech_prob", "prob"])
        )
        timings = [ep["timing"] for ep in run.episodes if "timing" in ep and "error" not in ep]
        entry["timing_source"] = max(timings, key=_TIMING_RANK.__getitem__) if timings else ("word" if run.words else "text")
    if not run.ok:
        entry["error"] = run.error
        entry["verdict"] = "did not load"
        return entry

    entry.update(
        summarise(
            [s["no_speech_prob"] for s in run.segments if "no_speech_prob" in s],
            [s["avg_logprob"] for s in run.segments if "avg_logprob" in s],
            run.texts(),
        )
    )
    entry["word_count"] = len(run.words)
    if any("unaligned_words" in ep for ep in run.episodes):
        entry["unaligned_words"] = sum(ep.get("unaligned_words", 0) for ep in run.episodes)
    if any("unreadable_lines" in ep for ep in run.episodes):
        entry["unreadable_lines"] = sum(ep.get("unreadable_lines", 0) for ep in run.episodes)
    align_errors = [ep["align_errors"] for ep in run.episodes if "align_errors" in ep]
    if align_errors:
        entry["align_errors"] = {
            "count": sum(ae["count"] for ae in align_errors),
            "first": next((ae["first"] for ae in align_errors if ae.get("first")), align_errors[0].get("first")),
        }
    # Full transcripts stay in the report on purpose: the verdict line tells you to
    # hand-read them, and the noisiest episode is exactly where blocklist/agreement
    # metrics cannot see wrong-but-plausible words.
    entry["texts"] = run.texts()
    entry["words"] = run.words
    entry["verdict"] = "ok"
    return entry


def score_against_references(entries: list[dict], refs: dict[str, str]) -> None:
    """Attach wer_vs_ref to every episode whose basename has a loaded reference.

    Mutates entries in place: run_whisper/run_nemo already keep per-episode text
    (``ep["text"]``), so this is a pure post-pass over already-collected data -- no
    re-transcription, and it runs the same whether refs came from --report-only's saved
    JSON or a live run."""
    for e in entries:
        for ep in e.get("episodes", []):
            ref = refs.get(ep["episode"])
            if ref and "text" in ep:
                ep["wer_vs_ref"] = wer(ref, crisper_scoring_text(e, ep["text"]))


def shape_report(entries: list[dict], agreement: dict) -> dict:
    """Assemble the JSON report dict the CLI writes (also the unit-test target)."""
    return {"entrants": entries, "agreement_wer": agreement, "scoring_strips_tags": True, "env": environment_record()}


def merge_reports(reports: list[dict]) -> dict:
    """Join saved reports into one, recomputing agreement across ALL their entrants.

    Each report's own ``agreement_wer`` only covers pairs inside it, and a Cohere run and a
    whisper run come from different venvs, so they never share a report. A model label in
    two reports is refused: merged, the pair table would key two runs as one entrant."""
    entrants: list[dict] = []
    seen: set[str] = set()
    for r in reports:
        for e in r.get("entrants", []):
            if e["model"] in seen:
                raise ValueError(f"model {e['model']!r} appears in more than one report; merge one run per model")
            seen.add(e["model"])
            entrants.append(e)
    report = shape_report(entrants, pairwise_agreement(entrants))
    report["envs"] = [r.get("env") for r in reports]
    return report


def print_verdict(report: dict, env_names: list[str] | None = None) -> None:
    """Print the human-readable verdict table to stdout."""
    print("\n" + "=" * 72)
    for e in report["entrants"]:
        name = e["model"]
        if e.get("verdict") != "ok":
            print(f"{name:<36} {e.get('verdict', '?')}: {str(e.get('error', ''))[:60]}")
            continue
        failed = [ep for ep in e["episodes"] if "error" in ep]
        ts = "words" if e.get("has_word_timestamps") else "NO word timestamps"
        if e.get("timing_source"):
            ts = {"word": "words", "segment": "segment timings", "text": "text only"}.get(e["timing_source"], ts)
        mins = sum(ep["wall_s"] for ep in e["episodes"]) / 60
        print(
            f"{name:<36} load {e.get('load_s') or '?':>6}s   peak {e.get('peak_vram_mib') or '?':>6} MiB   "
            f"segs {e.get('segments', '?'):>5}   words {e.get('word_count', '?'):>6}   "
            f"{ts:<20} blocklist {e.get('blocklist_hits', '?')}   {mins:.1f} min total"
            + (f"   unaligned {e['unaligned_words']}" if "unaligned_words" in e else "")
            + (f"   aligner errors {e['align_errors']['count']}" if e.get("align_errors") else "")
            + (f"   EPISODE ERRORS: {len(failed)}" if failed else "")
        )
        for ep in failed:
            print(f"    {ep['episode'][:60]}: {ep['error']}")
        if e.get("aligner_error"):
            print(f"    aligner: {e['aligner_error']}")
        for ep in e["episodes"]:
            if ep.get("wer_vs_ref") is not None:
                print(f"    {ep['episode'][:50]}: WER vs reference = {ep['wer_vs_ref']:.2%}")
    agreement = report.get("agreement_wer") or {}
    if agreement:
        print("\nagreement WER (low = the two stacks heard the same thing):")
        for pair, w in agreement.items():
            a, b = pair.split("|", 1)
            print(f"  {a} <-> {b}: {'n/a (different episode sets)' if w is None else f'{w:.2%}'}")
    envs = report.get("envs")
    if envs is None and env_names:
        envs = [report.get("env")]  # a single --report-only input: still worth one line, even pre-#124
    if envs is not None:
        names = list(env_names) if env_names else [f"report {i + 1}" for i in range(len(envs))]
        for line in env_summary_lines(envs, names):
            print(line)
        if len(envs) > 1:
            missing = [name for name, e in zip(names, envs, strict=False) if not isinstance(e, dict)]
            if missing:
                print(f"env comparison incomplete: {len(missing)} of {len(envs)} inputs have no env record: {', '.join(missing)}")
            mismatch = env_mismatch_line(envs)
            if mismatch:
                print(mismatch)
            elif not missing:
                print("envs match")
    models = [e["model"] for e in report["entrants"]]
    if any("(fp16)" in m for m in models) and any("(int8)" in m for m in models):
        print(
            "\nCAVEAT: this report mixes int8 whisper entrants with fp16 NeMo/Qwen/Cohere entrants -- "
            "none of those has a supported int8 inference path here (see this file's module docstring; "
            "Cohere's weights ship bf16 and are cast to fp16). "
            "VRAM/speed comparisons across that boundary are not apples-to-apples."
        )
    if any(e.get("family") == "cohere-transcribe" for e in report["entrants"]):
        print(
            "\nCAVEAT: Cohere entrants decode greedily -- its word timestamps need one greedy sequence "
            "per input -- while whisper runs beam search. 'unaligned' counts words the aligner could not "
            "time; they cannot become subtitle cues."
        )
    if any(e.get("family") in ("openai-compatible-api", "gemini-transcribe") for e in report["entrants"]):
        print(
            "\nCAVEAT: api: and gemini: entrants sent the episode audio to a third-party provider. Their wall time includes "
            "upload, queueing and backoff (each episode's wait_s), so it is not comparable with a local GPU's; 'text only' "
            "means no timings came back and every word counts as unaligned."
        )
    if any(e.get("family") == "granite-speech" for e in report["entrants"]):
        print(
            "\nCAVEAT: Granite Speech Plus emits no punctuation or casing, so WER/agreement normalise case and "
            "punctuation; its speaker-attributed and word-timestamp prompts are separate passes per chunk, with "
            "speakers aligned onto the timestamp words; speaker ids reset per chunk."
        )
    if any(e.get("family") == "moss-transcribe-diarize" for e in report["entrants"]):
        print(
            "\nCAVEAT: moss: entrants send each chunk to an operator-run MOSS-Transcribe-Diarize server, not a third-party "
            "provider; its speaker ids are per chunk (S01 in chunk 0 is not S01 in chunk 1); 'text only' "
            "means no timings came back and every word counts as unaligned."
        )
    if any(e.get("family") == "fish-transcribe" for e in report["entrants"]):
        print(
            "\nCAVEAT: fish: entrants report confidence_source=none (Fish documents no per-word or per-segment "
            "confidence); speaker ids are per chunk/response and the raw tagged text and speaker turns stay in "
            "the report for later speaker scoring."
        )
    if any(e.get("family") == "google-cloud-speech" for e in report["entrants"]):
        print(
            "\nCAVEAT: gcp: entrants send the episode audio to Google Cloud Speech-to-Text and report "
            "confidence_source=none (the Chirp docs say word confidence is not a true confidence score); "
            "cues come from reflow.py, and wall time includes upload, batch wait and backoff."
        )
    if any(e.get("family") == "crisperwhisper" for e in report["entrants"]):
        print(
            "\nCAVEAT: CrisperWhisper 2.0 runs verbatim or intended mode and never receives hotwords; its "
            "per-word probabilities are reported as confidence_source=partial when present (segment logprob and "
            "no_speech fields are absent); long audio uses the package longform continuation path."
        )
    print("\nNext: hand-read the transcripts on your noisiest episode. Blocklist and")
    print("agreement numbers cannot see wrong-but-plausible words.")


def _is_non_gpu_entrant(name: str) -> bool:
    return is_api_name(name) or is_moss_name(name) or name.startswith("gemini:") or is_fish_name(name) or is_gcp_name(name)


def _entrant_family(name: str) -> str:
    if is_moss_name(name):  # first: a moss: model id can look like any other family
        return MossRun.family
    if is_api_name(name):
        return ApiRun.family
    if name.startswith("gemini:"):
        return "gemini"
    if is_fish_name(name):
        return FishRun.family
    if is_gcp_name(name):
        return GcpRun.family
    if is_crisper_name(name):
        return CrisperRun.family
    if is_whisper_name(name):
        return WhisperRun.family
    if is_qwen_name(name):
        return QwenRun.family
    if is_cohere_name(name):
        return CohereRun.family
    if is_granite_name(name):
        return GraniteRun.family
    return NemoRun.family


def _fatal_cuda_entry(name: str, exc: BaseException) -> dict:
    cause = getattr(exc, "cause", exc)
    partial = getattr(exc, "run", None) or getattr(exc, "_bakeoff_partial_run", None)
    if partial is not None:
        episodes = list(getattr(partial, "episodes", []))
        model = getattr(partial, "label", None) or getattr(partial, "name", name)
        family = getattr(partial, "family", _entrant_family(name))
        words = list(getattr(partial, "words", []))
        segments = list(getattr(partial, "segments", []))
        entry = {
            "model": model,
            "family": family,
            "load_s": getattr(partial, "load_s", None),
            "peak_vram_mib": getattr(partial, "peak_vram_mib", None),
            "has_word_timestamps": bool(words),
            "episodes": episodes,
            "words": words,
            "word_count": len(words),
            "texts": [s.get("text", "") for s in segments],
            "segments": len(segments),
        }
        if getattr(partial, "text_style", None):
            entry["text_style"] = partial.text_style
        if getattr(partial, "granite_bias", None) is not None:
            entry["granite_bias"] = partial.granite_bias
    else:
        episodes = list(getattr(exc, "episodes", []) or [])
        entry = {
            "model": name,
            "family": _entrant_family(name),
            "episodes": episodes,
            "has_word_timestamps": False,
            "words": [],
            "word_count": 0,
            "texts": [],
            "segments": 0,
        }
    entry["error"] = f"cuda-fatal: {type(cause).__name__}: {cause}"
    entry["verdict"] = "error"
    return entry


def _not_run_cuda_entry(name: str) -> dict:
    return {
        "model": name,
        "family": _entrant_family(name),
        "episodes": [],
        "verdict": "not-run",
        "error": "not-run: cuda-fatal earlier",
    }


def _write_live_report(out_path: str, entries: list[dict], refs: dict[str, str]) -> dict:
    score_against_references(entries, refs)
    report = shape_report(entries, pairwise_agreement(entries))
    if out_path:
        target = os.path.abspath(out_path)
        fd, tmp = tempfile.mkstemp(prefix="." + os.path.basename(target) + ".", suffix=".tmp", dir=os.path.dirname(target) or ".")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(report, f, indent=2)
            os.replace(tmp, target)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise
    return report


# ------------------------------------------------------------------------------ main


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("videos", nargs="*", help="episodes to transcribe with every --models entry")
    ap.add_argument(
        "--models",
        default="large-v3-turbo,nvidia/parakeet-tdt-0.6b-v3",
        help="comma-separated; whisper-family names -> faster-whisper, qwen/... -> qwen_asr, "
        "coherelabs/... -> transformers (Cohere Transcribe 2), ibm-granite/... -> transformers (Granite Speech), "
        "api:<model> -> an OpenAI-compatible transcription API, "
        "moss:<model> -> an operator-run MOSS-Transcribe-Diarize server, "
        "gemini:<model> -> Gemini batch transcription, "
        "fish:<model> -> Fish Transcribe 2 Pro (OpenRouter or Fish /v1/asr), "
        "gcp:<model> -> Google Cloud Speech-to-Text V2 BatchRecognize, "
        "nyralabs/... -> CrisperWhisper 2.0 (transformers backend), everything else -> NeMo",
    )
    ap.add_argument("--compute-type", default=os.environ.get("COMPUTE_TYPE", "int8"))
    ap.add_argument("--model-dir", default=os.environ.get("MODEL_DIR", "/models"))
    ap.add_argument("--device", default=os.environ.get("ASR_DEVICE", "cuda"), help="device for the NeMo side")
    ap.add_argument(
        "--out",
        action="append",
        default=[],
        help="write the JSON report here; with --report-only, repeat it to merge saved reports "
        "(agreement is recomputed across them)",
    )
    ap.add_argument("--report-only", action="store_true", help="re-print saved --out report(s), no GPU")
    ap.add_argument(
        "--cohere-chunk-s",
        type=float,
        default=None,
        help=f"Cohere entrants: seconds of audio per transcribe call (default {COHERE_CHUNK_S_DEFAULT:g}, logged when used)",
    )
    ap.add_argument(
        "--cohere-transcript-mode",
        choices=COHERE_TRANSCRIPT_MODES,
        default=None,
        help=f"Cohere entrants: drop fillers (clean) or keep them (verbatim); default {COHERE_TRANSCRIPT_MODE_DEFAULT}, logged",
    )
    ap.add_argument(
        "--crisper-mode",
        choices=CRISPER_MODES,
        default=None,
        help="CrisperWhisper entrants: decoder prompt mode, verbatim (fillers and disfluencies) or intended (clean); "
        f"default {CRISPER_MODE_DEFAULT!r}, logged when used",
    )
    ap.add_argument(
        "--qwen-context",
        choices=QWEN_CONTEXT_MODES,
        default=None,
        help="Qwen entrants: per-show context (the system message): glossary = the show's glossary prompt, "
        f"glossary+baseline = plus the episode's fansub-track terms; default {QWEN_CONTEXT_DEFAULT}, logged. "
        "The two context modes need --glossaries",
    )
    ap.add_argument(
        "--glossaries",
        default=None,
        metavar="DIR",
        help="glossary directory for --qwen-context, --gemini-arm vocab, --granite-biasing and --fish-arm glossary",
    )
    ap.add_argument(
        "--granite-biasing",
        choices=GRANITE_BIAS_MODES,
        default=None,
        help="Granite entrants: keyword-biasing arm: none = no keywords, glossary = the show's glossary vocabulary "
        f"as prompt Keywords; default {GRANITE_BIAS_DEFAULT}, logged. glossary needs --glossaries",
    )
    ap.add_argument(
        "--fish-arm",
        choices=FISH_ARMS,
        default=None,
        help="fish: entrants: keyterms arm: none = no keyterms, glossary = the show's glossary vocabulary as keyterms; "
        f"default {FISH_ARM_DEFAULT}, logged. glossary needs --glossaries",
    )
    ap.add_argument(
        "--gcp-arm",
        choices=GCP_ARMS,
        default=None,
        help="gcp: entrants: speech-adaptation arm: none = no phrase hints, glossary = the show's glossary terms "
        f"as an inline PhraseSet; default {GCP_ARM_DEFAULT}, logged. glossary needs --glossaries",
    )
    ap.add_argument(
        "--gcp-max-usd",
        type=float,
        default=None,
        help=f"gcp: entrants: invocation-wide ceiling (all gcp: entrants and arms together) on the estimated "
        f"standard batch cost in USD (default {GCP_MAX_USD_DEFAULT:g}, logged)",
    )
    ap.add_argument(
        "--gcp-srt-dir",
        default=None,
        metavar="DIR",
        help="gcp: entrants: write each episode's reflow cues as <stem>.gcp-<model>.srt in this directory",
    )
    ap.add_argument(
        "--cleanup",
        action="store_true",
        help="gcp: entrants: delete the uploaded Cloud Storage object after each episode finishes or fails definitely; "
        "deletion is deferred (and logged) while a BatchRecognize operation is still pending, such as after an "
        "ambiguous submit error, an interrupt during the call, or a status-unknown polling failure; local temp files "
        "are always removed",
    )
    ap.add_argument(
        "--api-base",
        default=None,
        help=f"api: and fish: entrants: base URL (api: default {API_BASE_DEFAULT}; fish: OpenRouter {API_BASE_DEFAULT} or "
        f"Fish {FISH_DIRECT_BASE_DEFAULT}, logged when used)",
    )
    ap.add_argument(
        "--api-key-env",
        default=None,
        help=f"api:/fish: entrants: NAME of the environment variable holding the key (api: default {API_KEY_ENV_DEFAULT}; "
        f"fish: OpenRouter {API_KEY_ENV_DEFAULT} or Fish {FISH_DIRECT_KEY_ENV_DEFAULT}); the key itself is never a flag",
    )
    ap.add_argument(
        "--api-chunk-s",
        type=float,
        default=None,
        help=f"api:/fish: entrants: seconds of audio per request, at most {API_MAX_CHUNK_S:g} "
        f"(default {API_CHUNK_S_DEFAULT:g}, logged when used)",
    )
    ap.add_argument(
        "--api-silence-chunks",
        action="store_true",
        help="api:/fish: entrants: cut at the quietest gap in each [0.8*chunk, chunk] window instead of fixed lengths",
    )
    ap.add_argument(
        "--moss-base",
        default=None,
        help=f"moss: entrants: base URL of the operator-run MOSS server (default {MOSS_BASE_DEFAULT}, logged when used)",
    )
    ap.add_argument(
        "--moss-key-env",
        default=None,
        help=f"moss: entrants: NAME of the environment variable holding the key (default {MOSS_KEY_ENV_DEFAULT}); "
        "empty or unset sends no Authorization header, for a keyless local server",
    )
    ap.add_argument(
        "--moss-chunk-s",
        type=float,
        default=None,
        help=f"moss: entrants: seconds of audio per request, at most {API_MAX_CHUNK_S:g} "
        f"(default {MOSS_CHUNK_S_DEFAULT:g}, logged when used)",
    )
    ap.add_argument(
        "--moss-max-new-tokens",
        type=int,
        default=None,
        help=f"moss: entrants: server-side generation budget per request (default {MOSS_MAX_NEW_TOKENS_DEFAULT}, logged)",
    )
    ap.add_argument(
        "--gemini-key-env",
        default=None,
        help=f"gemini: entrants: NAME of the environment variable holding the key (default {GEMINI_KEY_ENV_DEFAULT}); "
        "sent in the x-goog-api-key header, never in the URL",
    )
    ap.add_argument(
        "--gemini-arm",
        choices=GEMINI_ARMS,
        default=None,
        help=f"gemini: entrants: timing (word timestamps + diarization, VERBATIM) or vocab (custom_vocabulary); "
        f"default {GEMINI_ARM_DEFAULT}, logged when used",
    )
    ap.add_argument(
        "--gemini-chunk-min-s",
        type=float,
        default=None,
        help=f"gemini: entrants: quietest-gap search window start in seconds (default {GEMINI_CHUNK_MIN_S_DEFAULT:g}, logged)",
    )
    ap.add_argument(
        "--gemini-chunk-max-s",
        type=float,
        default=None,
        help=f"gemini: entrants: maximum chunk length in seconds, clamped to the model/arm limit "
        f"(default {GEMINI_CHUNK_MAX_S_DEFAULT:g}, logged)",
    )
    ap.add_argument(
        "--gemini-timeout-s",
        type=float,
        default=None,
        help=f"gemini: entrants: HTTP request timeout in seconds, sized for a 15-30 min audio chunk "
        f"(default {GEMINI_TIMEOUT_S_DEFAULT:g}, logged when used)",
    )
    ap.add_argument(
        "--gemini-max-output-tokens",
        type=_positive_int_flag,
        default=None,
        help=f"gemini: entrants: generationConfig.maxOutputTokens (positive; default {GEMINI_MAX_OUTPUT_TOKENS_DEFAULT}, "
        "the documented ceiling for gemini-transcribe-1, logged when used)",
    )
    ap.add_argument(
        "--ref",
        action="append",
        default=[],
        metavar="EPISODE_BASENAME=SRT_PATH",
        help="score one episode against a real reference transcript (e.g. a mislabelled-SDH dub script); repeatable",
    )
    args = ap.parse_args(argv)
    refs = {base: load_srt_reference(path) for base, _, path in (item.partition("=") for item in args.ref)}

    if args.report_only:
        if not args.out:
            ap.error("--report-only needs --out")
        reports = []
        for path in args.out:
            with open(path) as f:
                reports.append(json.load(f))
        if len(reports) == 1:
            report = reports[0]
        else:
            try:
                report = merge_reports(reports)
            except ValueError as e:
                ap.error(str(e))
        score_against_references(report["entrants"], refs)
        print_verdict(report, env_names=[os.path.basename(p) for p in args.out])
        return 0

    if not args.videos:
        ap.error("give at least one episode (or --report-only)")
    if len(args.out) > 1:
        ap.error("a live run writes one report: give --out once (merge saved reports with --report-only)")
    out_path = args.out[0] if args.out else ""

    names = [n.strip() for n in args.models.split(",") if n.strip()]
    if any(is_gemini_name(n) for n in names) and args.gemini_arm == "vocab" and not args.glossaries:
        ap.error("--gemini-arm vocab needs --glossaries DIR")
    qwen_context = args.qwen_context
    if qwen_context is None:
        qwen_context = QWEN_CONTEXT_DEFAULT
        if any(is_qwen_name(n) for n in names):
            print(f"--qwen-context not given: using the default, {QWEN_CONTEXT_DEFAULT} (no context sent)", flush=True)
    try:
        qwen_context_for = make_qwen_context_fn(qwen_context, args.glossaries) if any(is_qwen_name(n) for n in names) else None
    except ValueError as e:
        ap.error(str(e))
    granite_biasing = args.granite_biasing
    if granite_biasing is None:
        granite_biasing = GRANITE_BIAS_DEFAULT
        if any(is_granite_name(n) for n in names):
            print(f"--granite-biasing not given: using the default, {GRANITE_BIAS_DEFAULT}", flush=True)
    try:
        granite_keywords_for = (
            make_granite_keywords_fn(granite_biasing, args.glossaries) if any(is_granite_name(n) for n in names) else None
        )
    except ValueError as e:
        ap.error(str(e))
    fish_arm = args.fish_arm
    if fish_arm is None:
        fish_arm = FISH_ARM_DEFAULT
        if any(is_fish_name(n) for n in names):
            print(f"--fish-arm not given: using the default, {FISH_ARM_DEFAULT}", flush=True)
    try:
        fish_keyterms_for = (
            make_fish_keyterms_fn(fish_arm, args.glossaries)
            if any(is_fish_name(n) and fish_is_direct(fish_model(n)) for n in names)
            else None
        )
    except ValueError as e:
        ap.error(str(e))
    gcp_arm = args.gcp_arm
    if gcp_arm is None:
        gcp_arm = GCP_ARM_DEFAULT
        if any(is_gcp_name(n) for n in names):
            print(f"--gcp-arm not given: using the default, {GCP_ARM_DEFAULT}", flush=True)
    try:
        gcp_phrases_for = make_gcp_phrases_fn(gcp_arm, args.glossaries) if any(is_gcp_name(n) for n in names) else None
    except ValueError as e:
        ap.error(str(e))
    gcp_max_usd = args.gcp_max_usd
    if gcp_max_usd is None:
        gcp_max_usd = GCP_MAX_USD_DEFAULT
        if any(is_gcp_name(n) for n in names):
            print(f"--gcp-max-usd not given: using the default {GCP_MAX_USD_DEFAULT:g}", flush=True)
    gcp_budget = GcpBudget(gcp_max_usd) if any(is_gcp_name(n) for n in names) else None
    if args.moss_base is None and any(is_moss_name(n) for n in names):
        print(f"--moss-base not given: using the default, {MOSS_BASE_DEFAULT} (a local server takes no key)", flush=True)
    if any(
        is_whisper_name(n)
        and not is_api_name(n)
        and not is_moss_name(n)
        and not is_gemini_name(n)
        and not is_fish_name(n)
        and not is_crisper_name(n)
        for n in names
    ):
        # Only whisper entrants need generate: it pulls in faster_whisper at module scope,
        # which a non-whisper venv (the Cohere one) does not install. The glossary sets
        # generate.INITIAL_PROMPT, which run_whisper passes as initial_prompt.
        import generate  # lazy

        generate.load_glossary()

    # Transcribe ALL videos per entrant (not one video per pair of loads): model loads
    # are the expensive part, and sequential-per-model is what lets the second entrant
    # start from a proven-empty card.
    entries: list[dict] = []
    fatal_cuda: BaseException | None = None
    fatal_name = ""
    for name in names:
        print(f"== {name} ==", flush=True)
        if fatal_cuda is not None and not _is_non_gpu_entrant(name):
            entries.append(_not_run_cuda_entry(name))
            _write_live_report(out_path, entries, refs)
            continue
        try:
            entry = run_entrant(
                name,
                args.videos,
                args.compute_type,
                args.model_dir,
                args.device,
                cohere_chunk_s=args.cohere_chunk_s,
                cohere_transcript_mode=args.cohere_transcript_mode,
                qwen_context=qwen_context,
                qwen_context_for=qwen_context_for,
                api_base=args.api_base,
                api_key_env=args.api_key_env,
                api_chunk_s=args.api_chunk_s,
                api_silence_chunks=args.api_silence_chunks,
                moss_base=args.moss_base,
                moss_key_env=args.moss_key_env,
                moss_chunk_s=args.moss_chunk_s,
                moss_max_new_tokens=args.moss_max_new_tokens,
                gemini_key_env=args.gemini_key_env,
                gemini_arm=args.gemini_arm,
                gemini_chunk_min_s=args.gemini_chunk_min_s,
                gemini_chunk_max_s=args.gemini_chunk_max_s,
                gemini_timeout_s=args.gemini_timeout_s,
                gemini_max_output_tokens=args.gemini_max_output_tokens,
                gemini_glossaries=args.glossaries,
                out_path=out_path,
                granite_biasing=granite_biasing,
                granite_keywords_for=granite_keywords_for,
                fish_arm=fish_arm,
                fish_keyterms_for=fish_keyterms_for,
                gcp_arm=gcp_arm,
                gcp_phrases_for=gcp_phrases_for,
                gcp_max_usd=gcp_max_usd,
                gcp_budget=gcp_budget,
                gcp_srt_dir=args.gcp_srt_dir,
                cleanup=args.cleanup,
                crisper_mode=args.crisper_mode,
            )
        except Exception as e:
            if not is_fatal_cuda_error(e):
                raise
            fatal_cuda, fatal_name = e, name
            entries.append(_fatal_cuda_entry(name, e))
            _write_live_report(out_path, entries, refs)
        else:
            entries.append(entry)
            _write_live_report(out_path, entries, refs)

    # Agreement WER for every pair of entrants that completed the same episode set -- a
    # one-sided or error-punctuated join would score a mismatch the models never both saw.
    report = _write_live_report(out_path, entries, refs)
    if out_path:
        print("report ->", out_path)
    print_verdict(report)
    incomplete = [e["incomplete"] for e in entries if e.get("incomplete")]
    for msg in incomplete:
        print(f"STOPPED: {msg}", file=sys.stderr, flush=True)
    if fatal_cuda is not None:
        cause = getattr(fatal_cuda, "cause", fatal_cuda)
        print(
            f"CUDA fatal error in {fatal_name}: {type(cause).__name__}: {cause}. "
            "This process's CUDA context is unusable; re-run the remaining entrants in a fresh process.",
            flush=True,
        )
        return 1
    return 1 if incomplete else 0


if __name__ == "__main__":
    raise SystemExit(main())
