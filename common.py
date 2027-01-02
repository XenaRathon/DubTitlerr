#!/usr/bin/env python3
"""Shared stdlib-only helpers for the DubTitlerr pipeline stages (generate.py, mux.py,
repair.py, dub_signs_merge.py, mine_glossary.py, recreate_srt.py).

Single source of truth for the helpers that used to be duplicated per-module (see
specs/v1-polish/spec.md, Phase 1 — Foundation). Stdlib + pysubs2: no imports from other
project modules, so any pipeline stage can import this without dragging in the rest
of the pipeline (and without risking a circular import).
"""

import hashlib
import http.client
import json
import math
import os
import re
import shlex
import subprocess
import sys
import tempfile
import time
import urllib.parse
import uuid

import pysubs2

MEDIA_UID = int(os.environ.get("MEDIA_UID", "1000"))
MEDIA_GID = int(os.environ.get("MEDIA_GID", "100"))

# Sidecars must be GROUP-WRITABLE. 2026-08-21: every sidecar shipped 0644, so only the
# creating uid could ever overwrite one. That is invisible while the container runs as root
# (root bypasses the check) and breaks the moment any other member of the media group writes
# -- the 3200g node reaches the library over CIFS as r520smb (uid 1001, gid 100 users), hit
# "Permission denied" re-writing an existing .dubtitles.done, and re-muxed the same episode
# on every sweep because the stamp could never land. 8,701 sidecars library-wide were 0644.
#
# umask 002 covers the plain open(path, "w") sites (write_stamp, the .fail marker,
# crash/lastrun json, repair's srt + summary, mux.log). It is set at import because every
# pipeline module imports common, so there is exactly one place to get this right. Sites that
# chmod EXPLICITLY override umask and must use SIDECAR_MODE instead -- see _atomic_write in
# generate.py and qc.write (qc.py is deliberately standalone and hardcodes the same value;
# test_qc_mode_matches_common pins the two together).
SIDECAR_MODE = 0o664
os.umask(0o002)

HEARTBEAT_PATH = os.environ.get("HEARTBEAT_PATH", "/config/heartbeat.json")


def heartbeat(**fields):
    """Write a heartbeat JSON document atomically to HEARTBEAT_PATH, merging with existing fields.

    Temp file in the same directory, then os.replace; mode 0644 so the review container (which reads it for /healthz) can
    read it whatever uid it runs as; the temp file is removed when anything fails, so a failed write leaves the previous
    document and no stray file."""
    try:
        with open(HEARTBEAT_PATH) as existing:
            data = json.load(existing)
        if not isinstance(data, dict):
            data = {}
    except (OSError, ValueError):
        data = {}
    data.update(fields)
    fd, temp_path = tempfile.mkstemp(dir=os.path.dirname(HEARTBEAT_PATH), prefix="heartbeat.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(data, f)
        os.chmod(temp_path, 0o644)  # mkstemp makes 0600
        os.replace(temp_path, HEARTBEAT_PATH)
    except BaseException:
        try:
            os.unlink(temp_path)
        except OSError:
            pass
        raise


def read_heartbeat():
    """Read the heartbeat JSON document, returning a dict or None if missing/invalid."""
    try:
        with open(HEARTBEAT_PATH) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _heartbeat_value(text):
    """One KEY=VALUE value from a shell caller: true/false become booleans, digits an int, anything else stays text."""
    if text in ("true", "false"):
        return text == "true"
    return int(text) if text.isascii() and text.isdigit() else text


def heartbeat_main(argv):
    """Shell entry point (`python3 -c "import common,sys; common.heartbeat_main(sys.argv[1:])" KEY=VALUE ...`) for gen_loop.sh.
    Never raises: a heartbeat that cannot be written must not stop the loop, so a failure is one stderr line and False."""
    try:
        fields = {}
        for arg in argv:
            key, sep, value = arg.partition("=")
            if not sep or not key:
                raise ValueError(f"not KEY=VALUE: {arg!r}")
            fields[key] = _heartbeat_value(value)
        heartbeat(**fields)
        return True
    except Exception as exc:  # the loop must go on whatever this is
        print(f"heartbeat write failed ({type(exc).__name__}: {exc}); continuing", file=sys.stderr)
        return False


# --- run status (the Runs page's "Now running") -------------------------------------------------------------------------
# One small JSON file per loop, next to the heartbeat (HEARTBEAT_PATH's directory: /config, shared with the review container).
# Each file has ONE writer, its own loop, and is rewritten whole every time (no read-merge): a reader sees the last complete
# document or the one before it, never a mix. Kept apart from the heartbeat, which /healthz judges on its own terms.
RUN_STATUS_STAGES = {
    "gen": ("mine", "acquire", "verify", "generate"),
    "merge": ("repair", "signs", "mux"),
}


def run_status_path(loop):
    """The status file of one loop ("gen" or "merge"), in the directory of HEARTBEAT_PATH."""
    if loop not in RUN_STATUS_STAGES:
        raise ValueError(f"unknown loop {loop!r}")
    return os.path.join(os.path.dirname(HEARTBEAT_PATH), f"run-status-{loop}.json")


def _write_json_whole(path, doc):
    """Write doc as the whole content of path: temp file in the same directory, then os.replace (atomic on one filesystem).
    No locking, by design (AGENTS.md: nothing locks across workers). The temp file is removed if anything fails."""
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".run-status.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(doc, f)
        os.chmod(tmp, 0o644)  # mkstemp makes 0600; the review container reads this file and may not be the same uid
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def write_run_status(loop, stage, show=None, episode=None, sweep_started_at=None):
    """Record what a loop is doing now. gen: {show, episode, stage, started_at, updated_at, sweep_started_at}; merge:
    {episode, stage, started_at, updated_at}. started_at is when THIS write happens: a stage or an episode starts a new status.
    Never raises (a status that cannot be written must not stop a loop): one stderr line and False on failure."""
    try:
        if stage not in RUN_STATUS_STAGES.get(loop, ()):
            raise ValueError(f"stage {stage!r} is not a {loop} stage")
        now = int(time.time())
        if loop == "gen":
            doc = {
                "show": show,
                "episode": episode,
                "stage": stage,
                "started_at": now,
                "updated_at": now,
                "sweep_started_at": sweep_started_at,
            }
        else:
            doc = {"episode": episode, "stage": stage, "started_at": now, "updated_at": now}
        _write_json_whole(run_status_path(loop), doc)
        return True
    except Exception as exc:
        print(f"run status write failed ({type(exc).__name__}: {exc}); continuing", file=sys.stderr)
        return False


def write_run_idle(loop):
    """Record that a loop is between passes: {state: "idle", updated_at}. Never raises."""
    try:
        _write_json_whole(run_status_path(loop), {"state": "idle", "updated_at": int(time.time())})
        return True
    except Exception as exc:
        print(f"run status write failed ({type(exc).__name__}: {exc}); continuing", file=sys.stderr)
        return False


def run_status_main(argv):
    """Shell entry point: `python3 -c "import common,sys; common.run_status_main(sys.argv[1:])" LOOP STAGE SHOW EPISODE SWEEP`.
    STAGE "idle" writes the idle row; empty SHOW, EPISODE and SWEEP mean none."""
    argv = list(argv) + [""] * (5 - len(argv))
    loop, stage, show, episode, sweep = argv[:5]
    if stage == "idle":
        return write_run_idle(loop)
    return write_run_status(
        loop,
        stage,
        show=show or None,
        episode=episode or None,
        sweep_started_at=int(sweep) if sweep.isascii() and sweep.isdigit() else None,
    )


def read_run_status(loop):
    """One loop's status document as a dict, or None when the file is missing, unreadable or not a JSON object."""
    try:
        with open(run_status_path(loop)) as f:
            doc = json.load(f)
    except (OSError, ValueError):
        return None
    return doc if isinstance(doc, dict) else None


# OUTPUT_ROOT: write sidecars/output files to this branch path instead of next to the
# source media, so writes land on a disk with space (mergerfs unifies branches, so the
# file still shows next to the source in the pool view). READS still use MEDIA_ROOT.
# Empty OUTPUT_ROOT = write in place.
MEDIA_ROOT = os.environ.get("MEDIA_ROOT", "/media")
OUTPUT_ROOT = os.environ.get("OUTPUT_ROOT", "")

VIDEO_EXTS = (".mkv", ".mp4", ".m4v")

# SUB_LANGS: accepted embedded-sub languages for dialogue_intervals()'s default (all-stream)
# path -- same env var/default repair.py has always read (T1 hoist: single source of truth).
SUB_LANGS = set(os.environ.get("SUB_LANGS", "eng,en,und,").split(","))

# Dialogue-vs-sign/karaoke predicate (hoisted verbatim from repair.py's pre-refactor
# dialogue_intervals -- do not tweak without checking dub_signs_merge.py's classifier too,
# which uses a related but NOT identical KEEP_STYLE/DROP_STYLE pair for its own purpose).
KARAOKE = re.compile(r"\\[kK][fo]?\d")
POSITIONED = re.compile(r"\\(?:pos|move)\(|\\an[134567 89]")
DROP_STYLE = re.compile(r"warning", re.I)  # junk, never a dialogue reference
DIALOGUE_EXCLUDE_STYLE = re.compile(r"karaoke|translat|sign|song|caption|title|credit|note|lyric|romaji|kashi|insert", re.I)


def load_extras(path="data/extras.txt"):
    """Load the EXTRA_DIRS set (Plex "local extras" subfolders + creditless/scene clips --
    never real episodes, often mismatched junk from the scraper -- pruned from library
    walks) from the single-source-of-truth data file (see specs/v2-models-ops/spec.md,
    "EXTRA_DIRS consolidation"). Falls back to the pre-consolidation hardcoded set if the
    file is missing/unreadable, so the pipeline still runs correctly without it (e.g. a
    dev checkout, or an image built before the data file existed)."""
    try:
        with open(path) as f:
            return {ln.strip().lower() for ln in f if ln.strip() and not ln.startswith("#")}
    except OSError:
        return {
            "behind the scenes",
            "deleted scenes",
            "featurettes",
            "interviews",
            "scenes",
            "shorts",
            "trailers",
            "other",
            "extras",
        }


# Plex "local extras" subfolders + creditless/scene clips — never real episodes, often
# mismatched junk from the scraper. Pruned from library walks.
EXTRA_DIRS = load_extras()

# Recycle and system folders whose names do not start with a dot (#521). merge_pass.sh lists the same names.
SYSTEM_DIRS = frozenset({"#recycle", "@eadir", "$recycle.bin", "lost+found"})
_TVDB_TAG = re.compile(r"\{tvdb-\d+\}")


def skipped_dir(name: str) -> bool:
    """A folder no library walk enters: extras, recycle and system folders, and a hidden one unless its {tvdb-N} tag says
    it is a show. Only folders found by a walk are asked about, never the one a walk was given."""
    low = name.lower()
    if low in EXTRA_DIRS or low in SYSTEM_DIRS:
        return True
    return name.startswith(".") and not _TVDB_TAG.search(name)


_reported_skips: set = set()


def report_skipped(path: str) -> None:
    """Say once that a walk left a folder out, so review work stored in it does not drop from sight silently (#525).
    Not for @eaDir: Synology puts one of thumbnails in every folder."""
    if os.path.basename(path).lower() != "@eadir" and path not in _reported_skips:
        _reported_skips.add(path)
        log(f"skipped folder {path}: extras, recycle or hidden, so no episode or review work in it is listed or applied")


def walk_library(top: str, on_skip=None):
    """os.walk(top) without the folders `skipped_dir` names; ``on_skip`` is told the path of each one left out."""
    for dirpath, dirnames, filenames in os.walk(top):
        kept = []
        for d in dirnames:
            if not skipped_dir(d):
                kept.append(d)
            elif on_skip:
                on_skip(os.path.join(dirpath, d))
        dirnames[:] = kept
        yield dirpath, dirnames, filenames


STAMP_SUFFIX = ".dubtitles.done"

# OUTPUT_MODE: how a finished episode is DELIVERED. "sidecar" (the default) leaves the assembled subtitle beside the video as
# <stem><OUTPUT_SUFFIX>.<ass|srt> and never opens the video for writing. "mux" embeds it as the Dubtitles track (the video is
# rewritten, so mux.py keeps a backup of the original). Any other spelling is a configuration error, not a fallback: the
# fallback would be the mode that rewrites videos. OUTPUT_SUFFIX names the sidecar file; the extension follows the artifact.
# Written beside conf.json by the text stage: the TEXT_VERSION in force when those cards were built. write_stamp records THIS
# version, not the code's current one, so delivering an older build after a bump leaves the stamp text-stale and the bump's
# re-derive is not silently swallowed (fork 0ac5f0b, issue #160: 206 episodes delivered from pre-bump builds read "current").
TEXT_BUILD_SUFFIX = ".dubtitles.text-build"
# Written beside conf.json when a sidecar is freshly built or deliberately reworked, before it is delivered. It records the
# size+mtime of the video the sidecar belongs to, so delivery never mistakes an old leftover for fresh work when the stamp is
# missing or superseded. Consumed when mux writes the stamp; a valid stamp wins over any leftover marker.
PENDING_SUFFIX = ".dubtitles.pending.json"
OUTPUT_MODES = ("sidecar", "mux")
DEFAULT_OUTPUT_MODE = "sidecar"
DEFAULT_OUTPUT_SUFFIX = ".eng.dubtitles"  # the one place the default name lives; the homelab test may change it
# empty, or a dot first: the delivered name <stem><suffix>.<ext> must read as "<stem>." + more, which is how a recorded
# delivery is recognised as this episode's (delivered_sidecar_paths); "_en" would give "ep_en.srt", which no reader ties to "ep"
OUTPUT_SUFFIX_RE = re.compile(r"(?:\.[.A-Za-z0-9_-]{0,63})?")


def output_mode() -> str:
    """OUTPUT_MODE, read when called so a stage sees what its pass exported. Unset or empty is the default (sidecar).
    Raises ValueError for anything else."""
    mode = os.environ.get("OUTPUT_MODE", "") or DEFAULT_OUTPUT_MODE
    if mode not in OUTPUT_MODES:
        raise ValueError(f"OUTPUT_MODE={mode!r} is not one of: {', '.join(OUTPUT_MODES)}")
    return mode


def output_suffix() -> str:
    """OUTPUT_SUFFIX: unset gives the default; anything but empty or a dot plus up to 63 of [.A-Za-z0-9_-] raises ValueError."""
    suffix = os.environ.get("OUTPUT_SUFFIX", DEFAULT_OUTPUT_SUFFIX)
    if not OUTPUT_SUFFIX_RE.fullmatch(suffix):
        raise ValueError(f"OUTPUT_SUFFIX={suffix!r} is not empty or a dot followed by up to 63 characters from [.A-Za-z0-9_-]")
    return suffix


def sidecar_target(stem: str, src: str) -> str:
    """Where sidecar mode leaves the subtitle built at ``src``: <stem><OUTPUT_SUFFIX>.ass or .srt, following src."""
    return stem + output_suffix() + (".ass" if src.endswith(".ass") else ".srt")


BUILT_SUBTITLE_SUFFIXES = (".eng.dubtitles.ass", ".eng.dubtitles.srt")


def built_subtitle_paths(stem: str) -> list[str]:
    """Where a built subtitle can sit: the writer's path (out_path), then the raw path when it differs."""
    paths = []
    for suffix in BUILT_SUBTITLE_SUFFIXES:
        raw = stem + suffix
        written = out_path(raw)
        paths.append(written)
        if written != raw:
            paths.append(raw)
    return paths


def subtitle_sidecar_paths(stem: str, stamp: dict | None = None) -> list[str]:
    """Paths that prove this episode has our subtitle: built paths plus the delivered path the stamp claims it shipped.

    A file that merely matches the current OUTPUT_SUFFIX is NOT included: that name may belong to Bazarr or a hand-made
    subtitle (especially with OUTPUT_SUFFIX empty or a player suffix). Use delivered_sidecar_paths to vouch a recorded
    delivery by size+mtime; use built_subtitle_paths to ask only whether a build exists."""
    paths = built_subtitle_paths(stem)
    recorded = recorded_sidecar_path(stem, stamp)
    if recorded and recorded not in paths:
        paths.append(recorded)
    return paths


def existing_subtitle_sidecar(stem: str, stamp: dict | None = None) -> str | None:
    """The first existing subtitle path for this episode (built, or the delivered path the stamp claims), or None."""
    for p in subtitle_sidecar_paths(stem, stamp):
        if os.path.exists(p):
            return p
    return None


def has_subtitle_sidecar(stem: str, stamp: dict | None = None) -> bool:
    """Whether this episode already has a subtitle: built under OUTPUT_ROOT/legacy, or delivered as the stamp records."""
    return existing_subtitle_sidecar(stem, stamp) is not None


# TRACK_NAME: the mkv subtitle-track name mux.py stamps on our own generated dubtitle.
# It is self-authored and used nowhere else, so it doubles as the marker that keeps the
# pipeline from reading its OWN previous output as if it were the human fansub -- every
# context reader (eng_sub_streams below, mine_glossary.py's selector) excludes it, and
# mux.keep_sub() drops it so a re-mux replaces rather than duplicates it.
TRACK_NAME = "Dubtitles"

# The output versions recorded in each .dubtitles.done stamp. A file whose stamp is
# behind in either tier reads as STALE and is regenerated in place. Bumping either is a
# deliberate operator action -- the only thing that triggers a global regeneration.
# History below is the bump manual: every entry says what changed in the OUTPUT and why
# only a regeneration puts it into the files. Entries v2-v4 predate the tier split and
# were single-version bumps; read them as transcribe-tier bumps.
# v2 (2026-07-27): every v1 dubtitle has broken signs. The merge deduplicated events on
# their PLAINTEXT, which collapsed each stacked typeset composition to its black backing
# layer and threw away the white top layer, so credits/captions/titles rendered solid
# black; and it lifted signs from every English track at once, rendering them two or
# three times over. Both are fixed, and only a regeneration puts the corrected signs into
# the files.
# v3 (2026-08-20): three changes that alter the OUTPUT, so only a regeneration puts them
# into the files. (a) Cards below MIN_DUR are fixed -- 1,542 of them in one 22-episode
# season -- by merging a runt back into the sentence it was split from, or stealing time
# forward; 9 overlapping card pairs are repaired at the same time. (b) repair.py rewrites
# the srt from conf.json, which stores text FLATTENED, and never re-wrapped it: ZERO
# multi-line cues existed anywhere in the library and 25-32% of cues ran past 42
# characters. (c) Sentence punctuation is restored before cards are split -- Whisper
# decodes each segment cold (condition_on_previous_text=False, forced by both segment
# collapse and VRAM), so 27% of cards arrived with no terminal punctuation and
# _split_sentences had nothing to split on.
# v4 (2026-08-21): two output-changing fixes that must be applied universally, plus the
# observability work that makes a stale rule visible. (a) reflow._text() joined whisper's
# word tokens with spaces, so every hyphenated word shipped with a space in it -- "Gas -Gas"
# for Caesar's Devil Fruit, "Gum -gum" for Luffy's attack. Not merely cosmetic: glossary
# phrase fixes match on \b<escaped>\b, so the mangled form silently failed to correct, and
# the two bugs compounded into one wrong line. (b) The One Pace glossary gained 9 hard_fixes
# (Gum-Gum and its mishearings, Gas-Gas, Tashigi, guinea pigs) chosen from a 22-episode scan.
# The 183 episodes stamped v3 were produced BEFORE both and carry the artefacts, so v3 is not
# a state worth keeping -- hence a bump rather than a targeted stamp deletion.
# v5 (2026-08-24): the single version becomes TWO, because one number made a glossary
# fix cost the same as a decoder change -- a full re-transcribe of the library. See
# .procoder/adr/0001-idempotency-is-keyed-on-two-tiers-not-one-version.md.
# v6 (2026-08-26): repair.py gained the phonetic name guard -- it rejects an LLM repair
# that substitutes a proper noun found in neither the glossary nor the original
# (Syrahose -> Shyarros, Hirohoshi -> Hihohi). Text produced before it can carry names
# the guard would now refuse, so the whole text tier is stale.
#
# TRANSCRIBE_VERSION covers audio -> words. Bump it for ANY decoder-affecting change:
#   the whisper model, WHISPER_BEAM_SIZE, the compute type, whisper's own thresholds,
#   vad settings, or the initial_prompt (which the glossary feeds -- generate.py:112).
#   NOTHING DETECTS THESE MECHANICALLY. A change to any of them that does not carry a
#   bump leaves the library silently stale, and this comment is the only guard.
# TEXT_VERSION covers everything downstream of the word list: punctuation, reflow,
#   glossary correction, repair, the merge, the mux.
#
# v7 (2026-08-26): the phonetic name guard widens from substitutions to any GAINED name.
# A fabrication conjured from nothing was invisible to it -- measured on the hotwords spike,
# where `jester` became `Dester` and neither direction fired. See
# docs/Adversarial Reviews/RESULTS-2026-08-26-ab-prompt-comparison.md.
#
# v8 (2026-08-29): two reflow character-welding fixes. `_text` joined every token starting
# ",N"/".N" onto the previous one with a space that was never in the audio, breaking every
# thousands separator it saw (4 for 4, measured on SAO E02-E04, fixed in c2be862); and that
# fix then welded a decimal onto an ordinary WORD -- "It weighs .5 kilos" -> "It weighs.5
# kilos" -- because it checked the joining token and not the one joined onto (R5,
# REVIEW-2026-08-29). Text tier only: re-derives from words.json, no GPU.
#
# v9 (2026-09-02): the hallucination gate drops a card carrying Japanese script. The dub
# track is English by construction, so kana/kanji is whisper falling back to the Japanese it
# heard under a song it could not transcribe -- not a low-confidence English line. Measured
# across the production library: 1,240 of 395,671 cards (0.31%) in 24 shows, every sampled
# one an OP/ED lyric, many with GOOD avg_logprob (-0.02 to -0.11) so no confidence threshold
# would have found them. This is the ONLY tier that reaches releases which caption no song
# lyrics at all -- the signs-track song-span drop cannot help those, having nothing to
# derive a span from. Text tier only: re-derives from words.json, no GPU.
#
# v10 (2026-09-06): unanchored repair enabled library-wide (REPAIR_UNANCHORED=1 in this
# host's compose), so repair now rewrites cards carrying no fansub anchor -- every one of
# which was previously refused and shipped as raw ASR. The gate is CONFIGURATION, not code,
# and nothing downstream detects a configuration change, so this bump is the only thing that
# makes the 860 already-stamped episodes re-derive against it. NOT text-tier-only in
# practice, unlike v8 and v9: only 366 of those stamps carry a words.json to replay from, so
# the other 494 fall through generate.py's tier split to the transcribe queue and cost GPU
# (~4 nightly windows). That cost was measured and stated before the bump, and accepted.
#
# v11 (2026-09-06): the merged .ass now DECLARES its coordinate space. A signs track with no
# PlayRes produced a script with none, so renderers fell back to 384x288 while the dialogue
# style had been sized for an invented 720 -- a PlayResY/288 = 3.75x blow-up. Measured on
# I Parry Everything S01E01 (two-line card over a third of the frame, fontsize 42 rendering
# at ~157px); One Pace was never affected because its signs track declares 1440x1080, which
# is why this survived to here. Shows that already declare a canvas render byte-identically
# (pinned by test_dubtitle_renders_the_same_size_whatever_canvas_is_declared). Text tier
# only: re-derives from words.json where one exists, no GPU.
#
# Adoption is 4/11, NOT 11/11. The 576 stamps live at v4 were produced by the current
# decoder, so they are transcribe-fresh and only text-stale: they migrate at
# watch-gated pace instead of burning ~2 GPU-days to record a bookkeeping change.
#
# v12 (2026-12-12): a signs track that loads but keeps no sign event no longer becomes an .ass holding only the
# Dubtitles. build() reports "no-signs" and the episode delivers its dialogue-only .srt. Output changes for every episode
# that keeps no sign, so the stamped ones re-derive. Text tier only: re-derives from words.json where one exists, no GPU.
TRANSCRIBE_VERSION = 4
TEXT_VERSION = 12
# GRANDFATHER_VERSION: fixed constant, never changes. The version assumed for a stamp
# written before versioning existed (no "version" key). At introduction it equalled
# the pipeline version, so that rollout regenerated nothing.
GRANDFATHER_VERSION = 1


def log(*a):
    print(*a, flush=True)


def _swap_root(p, src, dst):
    """Swap a leading root prefix lexically, refusing a partial-name match (/media vs /media2)."""
    src = src.rstrip(os.sep) or os.sep
    dst = dst.rstrip(os.sep) or os.sep
    if src == os.sep:
        if not p.startswith(os.sep):
            return p
        rest = p[1:]
    else:
        if p != src and not p.startswith(src + os.sep):
            return p
        rest = p[len(src) :].lstrip(os.sep)
    if not rest:
        return dst
    return (dst if dst == os.sep else dst + os.sep) + rest


def out_path(p):
    """Where out_for() puts ``p``, without creating anything: the path a READER of an out_for()-written sidecar opens.
    A reader that opens the bare path instead misses the file whenever OUTPUT_ROOT is set (issue #48)."""
    if OUTPUT_ROOT and MEDIA_ROOT:
        return _swap_root(p, MEDIA_ROOT, OUTPUT_ROOT)
    return p


def media_path(p):
    """Map a path written under OUTPUT_ROOT back to its MEDIA_ROOT spelling; identity otherwise.

    The stem derived from a file found under OUTPUT_ROOT must be the media path before the video and the stamp are
    looked up: those stay beside the video, not under OUTPUT_ROOT."""
    if OUTPUT_ROOT and MEDIA_ROOT:
        return _swap_root(p, OUTPUT_ROOT, MEDIA_ROOT)
    return p


def out_for(p):
    """Redirect a write path onto OUTPUT_ROOT (if configured) so writes land on a disk
    with space; creates intermediate directories (safe superset of the non-creating
    variant, out_path — callers that write to an already-existing dir are unaffected)."""
    q = out_path(p)
    if q != p:
        os.makedirs(os.path.dirname(q), exist_ok=True)
    return q


REPAIR_SUMMARY_SUFFIX = ".dubtitles.repair-summary.json"
# Byte-exact copy of the subtitle a sidecar delivery shipped, written beside conf.json under out_path. It is what a
# deleted delivered sidecar is restored from, so human verdicts, model repairs and signs all come back exactly as shipped.
DELIVERED_COPY_SUFFIX = ".dubtitles.delivered"


def repair_summary_path(stem: str, create: bool = False) -> str:
    """Repair's per-episode summary, for its writer (create=True: out_for, which makes the directory) and every reader
    (out_path, which creates nothing), so the two cannot disagree under OUTPUT_ROOT."""
    return (out_for if create else out_path)(stem + REPAIR_SUMMARY_SUFFIX)


def delivered_copy_path(stem: str, create: bool = False) -> str:
    """The shipped-sidecar copy, for its writer (create=True: out_for) and readers (out_path, which creates nothing)."""
    return (out_for if create else out_path)(stem + DELIVERED_COPY_SUFFIX)


def ts_srt(t):
    """Format a float number-of-seconds as an SRT timestamp (HH:MM:SS,mmm)."""
    if t < 0:
        t = 0
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = t % 60
    return f"{h:02d}:{m:02d}:{s:06.3f}".replace(".", ",")


WORDS_SUFFIX = ".dubtitles.words.json"
WORDS_SCHEMA_VERSION = 2  # schema 2: add decoder identity (model, initial_prompt, compute_type, beam_size)


def read_words(stem, rec=None, expect: dict | None = None, video: str | None = None):
    """The persisted word list, or None when it cannot be used -- never an exception.

    Every unusable state is COUNTED rather than swallowed, because the failure mode this
    guards is silent: a sidecar that is never found looks exactly like an episode that
    simply needs transcribing, and would re-transcribe forever while reporting healthy.
    Read through out_for() to match write_words -- following one convention on write and
    the other on read is precisely that silent miss.

    "expect"", when given, is generate.decoder_identity() -- what today's process would
    use to transcribe. A stored field that IS RECORDED and DIFFERS invalidates the whole
    doc (words_config_mismatch): replaying it would serve a transcript decoded under
    different settings. A field the sidecar does not carry at all -- every schema-1
    file, or "model" written from an unset WHISPER_MODEL env as "" -- is UNKNOWN, not a
    mismatch (words_config_unknown), and the doc is still returned: the 366 live
    sidecars predate this check and must keep being served.

    The words also record the size and mtime of the video they were decoded from
    (``video_size``/``video_mtime``) when ``write_words`` can stat it. A recorded pair that
    differs from the current video (``video`` or ``find_video(stem)``, same 1 s mtime
    tolerance as the stamp) invalidates the doc (words_video_mismatch) so a rebuild never
    replays a previous video's transcript. Words written before this field existed, or
    with only one half of the pair, are LEGACY UNKNOWN (words_video_unknown) and stay
    usable: rejecting them would re-transcribe every words cache in an upgraded library.
    The first fresh transcription of such an episode writes the identity. The video path is
    contained lexically under the episode's directory before it is statted (symlinks keep
    their in-folder spelling); an out-of-folder or dot-segment path is a mismatch, not a stat."""
    path = out_for(stem + WORDS_SUFFIX)
    try:
        with open(path) as f:
            doc = json.load(f)
    except (OSError, ValueError):
        if rec:
            rec.count("words_missing")
        return None
    try:
        version = int(doc.get("transcribe_version"))
    except (TypeError, ValueError):
        version = None
    if version is None or version != TRANSCRIBE_VERSION:
        # A crash between transcription and stamping leaves a sidecar from the previous
        # transcribe tier. Serving it would replay an older decoder's transcript.
        if rec:
            rec.count("words_version_mismatch")
        return None
    if not doc.get("words"):
        if rec:
            rec.count("words_missing")
        return None
    if expect:
        mismatched = False
        unknown = False
        for field, want in expect.items():
            got = doc.get(field)
            if got is None or got == "":
                unknown = True
            elif got != want:
                mismatched = True
        if unknown and rec:
            rec.count("words_config_unknown")
        if mismatched:
            if rec:
                rec.count("words_config_mismatch")
            return None
    target = video if video is not None else find_video(stem)
    if target is not None:
        recorded = _words_video_identity(doc)
        if recorded is None:
            if rec:
                rec.count("words_video_unknown")
        else:
            try:
                target = contain_under(os.path.dirname(os.path.abspath(stem)), target)
            except ValueError:
                if rec:
                    rec.count("words_video_mismatch")
                return None
            try:
                st = os.stat(target)
            except OSError:
                st = None
            if st is not None and (recorded[0] != st.st_size or abs(recorded[1] - st.st_mtime) >= 1.0):
                if rec:
                    rec.count("words_video_mismatch")
                return None
    if rec:
        rec.count("words_reused")
    return doc


def _words_video_identity(doc: dict) -> tuple[int, float] | None:
    """The complete recorded video identity (video_size, video_mtime), or None for legacy/partial docs."""
    size = doc.get("video_size")
    mtime = doc.get("video_mtime")
    if not isinstance(size, int) or isinstance(size, bool):
        return None
    if not isinstance(mtime, (int, float)) or isinstance(mtime, bool):
        return None
    m = float(mtime)
    if not math.isfinite(m):
        return None
    return size, m


def adopt_words_video_identity(stem, previous_size: int, previous_mtime: float, new_video: str) -> bool:
    """Move a words cache's recorded video identity from the file we rewrote to its replacement.

    Called after OUR OWN video rewrite (mux): the decoder ran on the pre-mux file, so the words
    carry that file's size/mtime even though the delivered video now has a new one. Without this
    every TEXT_VERSION bump would see a words_video_mismatch on the whole mux-mode library and
    send it back through the GPU instead of the CPU text replay.

    Only a COMPLETE recorded identity that matches the file we just replaced is retargeted:
    legacy words without an identity stay legacy (usable, no identity added), and words that
    already named another video keep their old identity so a foreign replacement is still
    refused. Never raises: a cache bookkeeping failure is a warning, never a failed delivery."""
    try:
        path = out_for(stem + WORDS_SUFFIX)
        with open(path) as f:
            doc = json.load(f)
    except FileNotFoundError:
        return False
    except (OSError, ValueError) as e:
        log(f"  WARNING: could not read {os.path.basename(stem + WORDS_SUFFIX)} to update its video identity ({e})")
        return False
    if not isinstance(doc, dict):
        return False
    recorded = _words_video_identity(doc)
    if recorded is None:
        return False
    if recorded[0] != previous_size or abs(recorded[1] - previous_mtime) >= 1.0:
        return False
    try:
        st = os.stat(new_video)
    except OSError as e:
        log(f"  WARNING: could not stat {os.path.basename(new_video)} to update the words video identity ({e})")
        return False
    doc["video_size"] = st.st_size
    doc["video_mtime"] = st.st_mtime
    try:
        atomic_write(path, lambda f: json.dump(doc, f))
    except (OSError, TypeError, ValueError) as e:
        log(f"  WARNING: could not update the words video identity in {os.path.basename(path)} ({e})")
        return False
    return True


_PROCESS_BOOT_ID = uuid.uuid4().hex


def boot_id():
    """Changes on every container start. container_run.sh exports DT_CONTAINER_BOOT_ID once at start, so a review server that
    crashed and was restarted by the supervisor keeps the id; a server started by hand falls back to an id of its own process."""
    return os.environ.get("DT_CONTAINER_BOOT_ID") or _PROCESS_BOOT_ID


def stop_requested():
    """True once the soft-stop flag file exists (container_run.sh touches $STOP_FLAG on
    SIGTERM). Callers check it BEFORE starting a unit of work, never inside one. With
    STOP_FLAG unset (manual runs, tests) nothing ever stops."""
    flag = os.environ.get("STOP_FLAG")
    return bool(flag) and os.path.exists(flag)


def atomic_write(path, render, mode=SIDECAR_MODE, newline=None):
    """Write ``path`` through a temp file in the same directory plus os.replace -- the
    discipline qc.write and glossary_acquire._write_json already follow.

    process() clears the in-flight .dubtitles.fail marker as soon as transcription
    finishes, BEFORE the srt and conf are written, so a plain open(path, "w") that dies
    mid-loop leaves a TRUNCATED file with no marker behind it: the default SKIP_IF_SRT=1
    already-srt guard reads that as a finished episode on the next sweep and mux embeds a
    cut-off subtitle. Same rule as the stale-sidecar parking fix one function away --
    never drop known-good output before the replacement exists. os.replace either swaps
    or does nothing, and a failure leaves neither a partial target nor a temp file.

    The exception is deliberately NOT swallowed (unlike qc.write's): the srt and conf are
    the episode's product, not observability, and a run that lost them must not report ok.

    ``newline`` is passed to the file object (csv output needs ``newline=""``).

    ``mode`` defaults to common.SIDECAR_MODE (0664); mkstemp creates 0600, which would strip
    group/other read from every file we ship. It must stay GROUP-WRITABLE -- 0644 meant only
    the creating uid could ever overwrite a sidecar, which broke every non-root writer (see
    the SIDECAR_MODE comment above)."""
    d = os.path.dirname(path) or "."
    tmp = None
    try:
        fd, tmp = tempfile.mkstemp(dir=d, prefix=os.path.basename(path) + ".", suffix=".tmp")
        with os.fdopen(fd, "w", newline=newline) as f:
            render(f)
        os.chmod(tmp, mode)
        os.replace(tmp, path)
        tmp = None
    finally:
        if tmp is not None:
            try:
                os.unlink(tmp)
            except OSError:
                pass


def write_json_atomic(path, obj, *, mode=None, trailing_newline=False, **dump_kwargs):
    """Write ``obj`` to ``path`` as JSON so a reader (or a crash) never sees a half-written file.

    A unique temp file in the target's directory (two writers never share a temp name), then flush, fsync, close and
    os.replace. If anything fails (serialising included) the temp file is removed and the old file is left exactly as it was.
    ``dump_kwargs`` go to json.dump unchanged, so each caller keeps its own formatting (indent, ensure_ascii, sort_keys) and the
    bytes written are the ones its old in-place dump wrote. The file is UTF-8, which equals the old
    default for every caller whose output is ASCII (json's default) and is what the ensure_ascii=False callers already used.

    ``trailing_newline`` ends the file with "\n" (a glossary: prettier flags one without it). ``mode`` is the permission of the
    new file; when None the target's current permission is kept, and a file that does not exist yet gets 0644 (mkstemp makes
    0600, which would strip read access from the review container). Raises what os/json raise; the caller decides whether a
    failed write matters (a cache that cannot be written costs a refetch)."""
    d = os.path.dirname(path) or "."
    if mode is None:
        try:
            mode = os.stat(path).st_mode & 0o777
        except OSError:
            mode = 0o644
    tmp = None
    try:
        fd, tmp = tempfile.mkstemp(dir=d, prefix=os.path.basename(path) + ".", suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(obj, f, **dump_kwargs)
            if trailing_newline:
                f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, path)
        tmp = None
    finally:
        if tmp is not None:
            try:
                os.unlink(tmp)
            except OSError:
                pass


def write_text_build(stem: str) -> None:
    """Record, beside the conf the text stage just wrote, which TEXT_VERSION built it."""
    atomic_write(
        out_for(stem + TEXT_BUILD_SUFFIX), lambda f: json.dump({"text_version": TEXT_VERSION, "at": round(time.time(), 3)}, f)
    )


def read_text_build_version(stem: str) -> int | None:
    """The TEXT_VERSION that built this episode's cards, or None when no marker exists (every build before the marker) or it is
    unreadable. Never raises: a marker must not block a delivery."""
    written = out_path(stem + TEXT_BUILD_SUFFIX)
    candidates = [written] + ([stem + TEXT_BUILD_SUFFIX] if written != stem + TEXT_BUILD_SUFFIX else [])
    for path in candidates:
        doc = read_stamp(path)  # where write_text_build put it, then a pre-OUTPUT_ROOT copy beside the video
        v = doc.get("text_version") if isinstance(doc, dict) else None
        if isinstance(v, int) and not isinstance(v, bool) and 0 < v <= TEXT_VERSION:
            return v
    return None


def _pending_paths(stem: str) -> list[str]:
    """The writer's path (under OUTPUT_ROOT) and the raw path, in that order."""
    raw = stem + PENDING_SUFFIX
    written = out_path(raw)
    return [written] + ([raw] if written != raw else [])


def _pending_identity(stamp: dict | None) -> tuple[int, float] | None:
    if not isinstance(stamp, dict):
        return None
    size = stamp.get("size")
    mtime = stamp.get("mtime")
    if not isinstance(size, int) or isinstance(size, bool):
        return None
    if not isinstance(mtime, (int, float)) or isinstance(mtime, bool):
        return None
    m = float(mtime)
    if not math.isfinite(m):
        return None
    return size, m


def write_pending(stem: str, video: str | None = None, stamp: dict | None = None) -> bool:
    """Record that a freshly built/reworked sidecar belongs to a specific video's size+mtime.

    An explicit ``video`` is the generate path (the video just transcribed) and is never inferred. Otherwise a marker
    that already matches the current video wins (so a rework tool carrying an old stamp cannot overwrite generate's
    fresh marker for a replacement), then the old stamp's identity, then any existing marker's identity (so a second
    Apply after a replacement cannot rebind old cards to the new video). With no identity it writes nothing and logs,
    leaving the episode held for generate to rebuild from words or report visibly. Video paths
    are contained lexically under the episode's directory before statting (symlinks keep their
    in-folder spelling). Never raises."""
    identity = None
    if video is not None:
        try:
            st = os.stat(video)
            identity = (st.st_size, st.st_mtime)
        except OSError:
            identity = None
    else:
        existing = _pending_identity(read_pending(stem))
        stamp_identity = _pending_identity(stamp)
        if existing is not None:
            target = find_video(stem)
            if target is not None:
                try:
                    target = contain_under(os.path.dirname(os.path.abspath(stem)), target)
                except ValueError:
                    target = None
            st = None
            if target is not None:
                try:
                    st = os.stat(target)
                except OSError:
                    st = None
            if st is not None and existing[0] == st.st_size and abs(existing[1] - st.st_mtime) < 1.0:
                identity = existing
        if identity is None and stamp_identity is not None:
            identity = stamp_identity
        if identity is None:
            identity = existing
    if identity is None:
        log(f"  WARNING: no video identity for the pending-delivery marker of {os.path.basename(stem)}; not written")
        return False
    doc = {"size": identity[0], "mtime": identity[1], "at": round(time.time(), 3)}
    try:
        atomic_write(out_for(stem + PENDING_SUFFIX), lambda f: json.dump(doc, f))
        return True
    except OSError as e:
        log(f"  WARNING: could not write the pending-delivery marker for {os.path.basename(stem)} ({e})")
        return False


def read_pending(stem: str) -> dict | None:
    """Read the pending-delivery marker from where write_pending put it (falling back to the raw path)."""
    for p in _pending_paths(stem):
        doc = read_stamp(p)
        if isinstance(doc, dict):
            return doc
    return None


def pending_matches(stem: str, video: str | None) -> bool:
    """True only when the pending marker names this exact video (size and mtime, same 1 s tolerance as a stamp).
    Missing, unreadable, malformed or mismatched markers return False and never raise."""
    if not video:
        return False
    doc = read_pending(stem)
    if not isinstance(doc, dict):
        return False
    size, mtime = doc.get("size"), doc.get("mtime")
    if not isinstance(size, int) or isinstance(size, bool):
        return False
    if not isinstance(mtime, (int, float)) or isinstance(mtime, bool) or not math.isfinite(float(mtime)):
        return False
    try:
        st = os.stat(video)
    except OSError:
        return False
    return size == st.st_size and abs(float(mtime) - st.st_mtime) < 1.0


def clear_pending(stem: str) -> None:
    """Best-effort removal of the pending marker at both writer/raw spellings. Never raises."""
    for p in _pending_paths(stem):
        try:
            os.remove(p)
        except OSError:
            pass


def write_stamp(path: str, video: str, stages: dict | None = None, mode: str | None = None, sidecar: str | None = None) -> None:
    """Write the .dubtitles.done idempotency stamp recording the delivered video's size+mtime
    and the tier versions that produced it (stamp_valid rejects a stamp behind either
    tier, so a version bump marks every prior-version file stale).

    ``stages`` optionally records WHICH stages actually ran, e.g.
    ``{"repair": False, "signs_merge": True, "punctuation": True}``. The stamp used to say
    an episode was done without saying what "done" meant: merge_pass.sh has no ``set -e``
    and checks no exit status, so a stage that died still reached mux and still stamped, and
    "repair never ran" was indistinguishable from "repair ran and found nothing".

    ADDITIVE AND OPTIONAL, and stamp_valid ignores it. That is the whole constraint: if an
    older stamp stopped validating, every episode in the library would read as unprocessed
    and be fully re-transcribed -- roughly 12 GPU-hours to add a bookkeeping field. Omitted
    entirely when the caller does not know, rather than guessed.

    ``text_version`` (and ``version``) record the version of the BUILD this stamp delivers: the text stage's marker
    (write_text_build) when it left one, else the current TEXT_VERSION.

    ``sidecar`` is the BASENAME of the file a sidecar delivery left beside the video (<stem><OUTPUT_SUFFIX>.<ass|srt>). It is
    how a later run finds that file again whatever OUTPUT_SUFFIX is by then: to park it when the video is replaced or the
    episode is rebuilt, and to remove it when the episode is re-delivered with another extension or muxed
    (delivered_sidecar_paths).

    ``mode`` records HOW the episode was delivered ("sidecar" or "mux"); a caller that does not say gets the current
    OUTPUT_MODE. A stamp without one, as every stamp written before OUTPUT_MODE existed, reads as "mux" (stamp_mode): it
    meant an embedded track. "muxed" stays True for a sidecar too: it is the key older readers take to mean "done"."""
    build_version = read_text_build_version(path[: -len(STAMP_SUFFIX)]) if path.endswith(STAMP_SUFFIX) else None
    if build_version is None:
        build_version = TEXT_VERSION  # no marker: a build from before the marker existed keeps the old behaviour
    elif build_version != TEXT_VERSION:
        log(f"  stamp records text version {build_version}, the version that built these cards (current is {TEXT_VERSION})")
    st = os.stat(video)
    doc = {
        "size": st.st_size,
        "mtime": st.st_mtime,
        "muxed": True,
        # "version" is written for backward compatibility ONLY: older builds of this
        # pipeline read it. A stamp without it reads to them as pre-versioning
        # (GRANDFATHER_VERSION) and therefore stale, which would re-transcribe the
        # library. TEXT_VERSION is the right value: it is the version of the OUTPUT,
        # which is what those readers are asking about.
        "version": build_version,
        "transcribe_version": TRANSCRIBE_VERSION,
        "text_version": build_version,
    }
    if stages:
        doc["stages"] = stages
    mode = mode or current_output_mode()
    if mode:
        doc["mode"] = mode
    if sidecar:
        doc["sidecar"] = sidecar
        # What the file was when we delivered it. A file at this name that no longer matches was rewritten by somebody else
        # (Bazarr writes the same names), and is not ours to overwrite or delete (delivered_sidecar_paths).
        sidecar_path = os.path.join(os.path.dirname(path), sidecar)
        try:
            sst = os.stat(sidecar_path)
            doc["sidecar_size"], doc["sidecar_mtime"] = sst.st_size, sst.st_mtime
            h = hashlib.sha256()
            with open(sidecar_path, "rb") as f:
                for chunk in iter(lambda: f.read(1 << 20), b""):
                    h.update(chunk)
            doc["sidecar_sha256"] = h.hexdigest()
        except OSError:
            pass
    atomic_write(path, lambda f: json.dump(doc, f))


def recorded_sidecar_path(stem: str, stamp: dict | None) -> str | None:
    """The path of the file this stamp says a sidecar delivery left beside the video, whatever that file is now. None when the
    stamp records none, or the name has a path part or is not this episode's."""
    name = stamp.get("sidecar") if isinstance(stamp, dict) and stamp_mode(stamp) == "sidecar" else None
    if not isinstance(name, str) or os.path.basename(name) != name or not name.startswith(os.path.basename(stem) + "."):
        return None
    return os.path.join(os.path.dirname(stem), name)


def delivered_sidecar_paths(stem: str, stamp: dict | None) -> list[str]:
    """The file this stamp's sidecar delivery left beside the video, as a list: empty when there is none to find, or when the
    file at the recorded name is no longer the one we delivered. Ownership is the name AND the size and mtime the stamp
    recorded: a file that merely has the CURRENT suffix may be somebody else's (Bazarr, a hand-made .srt), and so may a file
    Bazarr has since rewritten at our recorded name. The recorded name stays right after OUTPUT_SUFFIX is changed. A stamp
    from before size and mtime were recorded names a file we cannot vouch for: it is not ours."""
    path = recorded_sidecar_path(stem, stamp)
    if path is None or not isinstance(stamp, dict):
        return []
    try:
        st = os.stat(path)
    except OSError:
        return []
    if stamp.get("sidecar_size") != st.st_size or stamp.get("sidecar_mtime") != st.st_mtime:
        return []
    return [path]


def vouched_path(path: str, stem: str, stamp: dict | None) -> bool:
    """True when the stamp owns this exact file (media or OUTPUT_ROOT spelling), including recorded bytes if hashed."""
    recorded = recorded_sidecar_path(stem, stamp)
    if recorded is None:
        return False
    accepted = {os.path.abspath(recorded), os.path.abspath(out_path(recorded))}
    if os.path.abspath(path) not in accepted:
        return False
    sha = stamp.get("sidecar_sha256") if isinstance(stamp, dict) else None
    if isinstance(sha, str) and sha:
        digest = hashlib.sha256()
        try:
            with open(path, "rb") as f:
                for chunk in iter(lambda: f.read(1 << 20), b""):
                    digest.update(chunk)
        except OSError:
            return False
        return digest.hexdigest() == sha
    matches = delivered_sidecar_paths(stem, stamp)
    if matches:
        if any(os.path.abspath(candidate) == os.path.abspath(path) for candidate in matches):
            return True
        try:
            with open(path, "rb") as f:
                candidate_bytes = f.read()
            with open(matches[0], "rb") as f:
                delivered_bytes = f.read()
        except OSError:
            return False
        return candidate_bytes == delivered_bytes
    try:
        st = os.stat(path)
    except OSError:
        return False
    return stamp.get("sidecar_size") == st.st_size and stamp.get("sidecar_mtime") == st.st_mtime


def remove_own_delivered_sidecar(stem: str, stamp: dict | None) -> list[str]:
    """Remove the delivered sidecar a stamp proves we shipped, before dropping the stamp to reopen the episode.

    Only a file delivered_sidecar_paths vouches for (recorded name plus recorded size and mtime) is removed; a file
    somebody else rewrote, or one no stamp names, is left alone for the next delivery to keep as .bak. Removing our
    own old file here is what keeps mux from mistaking it for a foreign subtitle once the stamp is gone."""
    removed = []
    for path in delivered_sidecar_paths(stem, stamp):
        try:
            os.remove(path)
            removed.append(path)
        except OSError:
            pass
    return removed


def read_stamp(path: str) -> dict | None:
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def stamp_mode(stamp: dict | None) -> str:
    """How a stamped episode was delivered. A missing or blank mode reads as "mux": every stamp written before OUTPUT_MODE
    existed meant an embedded track. Never raises on a malformed stamp; the value is compared, not trusted."""
    mode = (stamp or {}).get("mode") if isinstance(stamp, dict) else None
    return (mode.strip().lower() if isinstance(mode, str) else "") or "mux"


_warned_bad_mode = False


def current_output_mode() -> str | None:
    """OUTPUT_MODE for a reader of stamps. Delivery stages refuse an invalid value; a reader (generate's census, the review
    server) must not crash on one, so it skips the mode check and says so once."""
    global _warned_bad_mode
    try:
        return output_mode()
    except ValueError as e:
        if not _warned_bad_mode:
            _warned_bad_mode = True
            log(f"WARNING: {e}; stamps are read without the mode check")
        return None


def _tier_version(stamp: dict, key: str) -> int | None:
    """One tier's version out of a stamp, falling back to the legacy single "version"
    key for the 813 stamps written before tiers existed. ``None`` for a value that
    cannot be read as an integer -- callers treat that as stale, never as an exception,
    because this runs outside mux's try/except and one bad sidecar must not abort a
    whole sweep."""
    raw = stamp.get(key, stamp.get("version", GRANDFATHER_VERSION))
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


def stale_tiers(stamp: dict | None, video: str) -> set[str]:
    """Which of {"transcribe", "text"} this stamp is behind on, empty when it is current.

    A missing stamp, an unmuxed one, or one describing a DIFFERENT file (size+mtime)
    is stale in both tiers: there is nothing to reuse. Otherwise each tier is compared
    independently, so a TEXT_VERSION bump costs CPU minutes instead of GPU hours.

    Assumes size+mtime is a reliable proxy for content: a same-size, same-mtime
    replacement of the source video is treated as the unchanged file it appears to be.
    This is an accepted default, not upgraded to a content hash (owner decision,
    confirmed at sprint 010 open)."""
    if not stamp or not stamp.get("muxed") or not _stamp_matches_file(stamp, video):
        return {"transcribe", "text"}
    stale = set()
    # A stamp written for the other delivery mode does not count as done: the episode is delivered again in this mode. It is
    # the text tier that is stale, because that is where the subtitle is rebuilt; the words are still good.
    mode = current_output_mode()
    if mode is not None and stamp_mode(stamp) != mode:
        stale.add("text")
    tv = _tier_version(stamp, "transcribe_version")
    if tv is None or tv < TRANSCRIBE_VERSION:
        stale.add("transcribe")
        stale.add("text")  # new words invalidate everything derived from them
    xv = _tier_version(stamp, "text_version")
    if xv is None or xv < TEXT_VERSION:
        stale.add("text")
    return stale


def _stamp_matches_file(stamp: dict, video: str) -> bool:
    """True if the stamp describes THIS exact file (size + mtime), ignoring version."""
    try:
        st = os.stat(video)
    except OSError:
        return False
    return stamp.get("size") == st.st_size and abs(stamp.get("mtime", 0) - st.st_mtime) < 1.0


def stamp_valid(stamp: dict | None, video: str) -> bool:
    """True if the stamp matches the current file (size+mtime) AND is current in BOTH
    tiers — i.e. still muxed, not replaced, and not stale output. Unchanged in meaning
    and signature, so no caller had to move when the single version became two."""
    return not stale_tiers(stamp, video)


# Stage-status sidecar protocol --------------------------------------------------
#
# Every pipeline stage writes its outcome to a single JSON sidecar per episode:
#   <stem>.dubtitles.stages.json
#   {"repair": {"outcome": "ok", "detail": "..."}, "signs": {...}, "mux": {...}}
# Outcomes are restricted to STAGE_OUTCOMES so downstream consumers can branch
# deterministically. A stage writes its record immediately on return (success or
# failure) — no batching, no end-of-run flush. A run that dies mid-stage leaves a
# "crashed" record via merge_pass.sh, so the next sweep sees exactly where it stopped.
#
# The "passed" set for failed_stage() is intentionally narrow: only "ok" and the two
# skip codes ("no-reference" — repair had no fansub anchor; "no-video" — no media file)
# are non-failures. Everything else (llm-empty, backend-unreachable, extract-error,
# build-error, timeout, crashed, unwritable, refused) is a genuine failure that blocks mux.
# "refused" is repair declining to overwrite already-shipped repairs: the srt on disk is raw
# ASR, so it must never be muxed. "stopped" is repair honouring a soft stop mid-episode: the srt
# was left unrewritten, so the episode is held back (no assemble, no mux) and retried next pass.
# Records are never reset on their own; merge_pass.sh calls clear_stage() before it re-runs a stage
# so a stale record cannot stand in for a new one.
STAGES_SUFFIX = ".dubtitles.stages.json"
STAGE_ORDER = ("repair", "signs", "mux")

STAGE_OUTCOMES = (
    "ok",
    "no-reference",
    "llm-empty",
    "backend-unreachable",
    "extract-error",
    "build-error",
    "no-video",
    "timeout",
    "crashed",
    "unwritable",
    "refused",
    "stopped",
)

# "no-reference" is LEGACY: nothing writes it any more (repair's refusal is "refused"), but
# records from older runs still sit on disk and must keep reading as passed.
_PASSED_OUTCOMES = {"ok", "no-reference", "no-video"}


def _stages_path(stem: str, create: bool = True) -> str:
    """Path to the stage-status sidecar for a given stem: out_for() for the writers (it makes the directory), out_path()
    for the readers (create=False), so a read never creates a directory under OUTPUT_ROOT."""
    return (out_for if create else out_path)(stem + STAGES_SUFFIX)


def write_stage(stem: str, stage: str, outcome: str, detail: str = "") -> None:
    """Write/replace one stage's record in the sidecar.

    Uses atomic write (temp + os.replace) so a reader never sees a partial file.
    The sidecar is created if it doesn't exist; existing stages are preserved so
    the full history of the episode is always available."""
    if outcome not in STAGE_OUTCOMES:
        raise ValueError(f"unknown outcome {outcome!r} for stage {stage!r}")
    path = _stages_path(stem)
    try:
        with open(path) as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = {}
    data[stage] = {"outcome": outcome, "at": time.time()}
    if detail:
        data[stage]["detail"] = detail
    write_json_atomic(path, data, mode=SIDECAR_MODE)


def read_stages(stem: str) -> dict:
    """Read the stage-status sidecar, returning {} if missing or unreadable."""
    try:
        with open(_stages_path(stem, create=False)) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def clear_stage(stem: str, *stages: str) -> None:
    """Remove these stages' records from the sidecar (atomic: temp + os.replace).

    A no-op when the sidecar or a key is missing; never creates a sidecar, nor (under OUTPUT_ROOT) its directory: the
    path is resolved with out_path, since a sidecar that exists already has its directory."""
    path = _stages_path(stem, create=False)
    try:
        with open(path) as f:
            data = json.load(f)
    except (OSError, ValueError):
        return
    if not any(st in data for st in stages):
        return
    for st in stages:
        data.pop(st, None)
    write_json_atomic(path, data, mode=SIDECAR_MODE)


def failed_stage(stem: str, only=None) -> str | None:
    """First stage whose outcome is not in _PASSED_OUTCOMES, or None if all pass.

    Stages are read in pipeline order (STAGE_ORDER: repair -> signs -> mux), then any
    other keys, so the first failure wins deterministically whatever order the sidecar was
    written in. `only` (an iterable of stage names) limits the check to those stages."""
    recs = read_stages(stem)
    # A record that is not a dict (or a sidecar that is not a dict at all) records no outcome, so it is no failure.
    recs = {k: v for k, v in recs.items() if isinstance(v, dict)} if isinstance(recs, dict) else {}
    names = [st for st in STAGE_ORDER if st in recs] + [st for st in recs if st not in STAGE_ORDER]
    if only is not None:
        only = set(only)
        names = [st for st in names if st in only]
    for stage in names:
        if recs[stage].get("outcome") not in _PASSED_OUTCOMES:
            return stage
    return None


def superseded_stamp(stamp: dict | None, video: str) -> bool:
    """Our stamp for this episode that no longer describes it: the video was replaced (size or mtime moved), or a version tier
    or the delivery mode is behind."""
    return bool(stamp and stamp.get("muxed")) and not stamp_valid(stamp, video)


def missing_delivered_sidecar(stem: str, stamp: dict | None) -> str | None:
    """The delivered sidecar path a current sidecar stamp names when that file is gone, else None.

    For the review page's on-request "make it again" action, never an automatic merge-pass re-delivery. Only a named
    delivery is considered: a stamp from before the stamp recorded its sidecar (or a hand-written stamp without one) is
    not treated as missing, which would offer a whole legacy library. A file that still exists is left alone here even
    when somebody else rewrote it -- delivered_sidecar_paths already refuses to own it."""
    if not isinstance(stamp, dict) or stamp_mode(stamp) != "sidecar":
        return None
    path = recorded_sidecar_path(stem, stamp)
    if path is None or os.path.exists(path):
        return None
    return path


def delivery_state(stem: str) -> str:
    """What the merge pass should do with an episode whose subtitle sits beside it.

    "delivered": a stamp that is current for the video, in both tiers and in the running OUTPUT_MODE. Nothing to do. Sidecar
    mode makes this the common case: the delivered file keeps the pipeline's own name at the default OUTPUT_SUFFIX, so the
    finder sees it on every pass, and without this answer each pass would run repair (LLM calls), signs and mux over it
    again. A valid stamp also clears any leftover pending marker so a later stamp removal cannot republish the subtitle.
    A deleted delivered sidecar still reads "delivered": it is made again only when asked for on the review page.

    "awaiting-regeneration": a sidecar exists (the .ass, else the .srt) but neither a valid stamp nor a pending marker bound
    to the current video proves it is fresh work. That covers a missing/removed stamp, a version bump, a mode switch, a
    replaced video, and an old leftover that happens to be newer than its stale stamp. Assembling it would deliver last
    version's subtitle, or one built for the OLD video, and stamp it current; the episode waits for generate, which rebuilds
    from stored words when possible (or holds it with a visible reason when it cannot).

    "work": no valid sidecar artifact (or no video, as before); merge pass only loops stems with a sidecar and mux returns
    no-sub without a source."""
    video = find_video(stem)
    if video is None:
        return "work"
    stamp = read_stamp(stem + STAMP_SUFFIX)
    if stamp_valid(stamp, video):
        clear_pending(stem)
        return "delivered"
    if existing_subtitle_sidecar(stem, stamp) is not None:
        if pending_matches(stem, video):
            return "work"
        return "awaiting-regeneration"
    return "work"


def delivery_hold_reason(stem: str) -> str | None:
    """Why delivery_state holds this episode (and what the operator/generate will do), or None when it is not held."""
    video = find_video(stem)
    if video is None:
        return None
    stamp = read_stamp(stem + STAMP_SUFFIX)
    if stamp_valid(stamp, video):
        return None
    if existing_subtitle_sidecar(stem, stamp) is None or pending_matches(stem, video):
        return None
    if not superseded_stamp(stamp, video):
        return (
            "the sidecar has no valid stamp or pending-delivery marker; generate rebuilds it from stored words when possible, "
            "otherwise remove the sidecar to re-transcribe"
        )
    if stamp and not _stamp_matches_file(stamp, video):
        return "the video changed since the stamp; generate parks this sidecar and re-transcribes the episode"
    return (
        "the stamp is behind the current pipeline version or delivery mode; "
        "generate rebuilds the subtitle from stored words when possible"
    )


def contain_under(root, path):
    """Resolve `path` lexically with abspath and require it to stay strictly inside `root`.

    The containment guard CodeQL's py/path-injection query recognises: normalization
    through abspath, then a controlled-prefix check before the normalized path is used.
    Symlinks are deliberately not resolved, so debrid/rclone/*arr libraries whose videos
    and season folders link to another mount keep their in-folder spelling. Dot segments
    are refused lexically (except a leading "./", which decays to the same directory) so
    traversal cannot rewrite an in-tree spelling. Returns the normalized absolute path;
    raises ValueError when the path is empty, has dot segments, is invalid, or resolves
    lexically outside `root`."""
    if not isinstance(path, str) or not path:
        raise ValueError("refusing an empty local path under the library root")
    lexical = path.replace("\\", "/")
    while lexical.startswith("./"):
        lexical = lexical[2:]
    if any(part in (".", "..") for part in lexical.split("/")):
        raise ValueError("refusing a local path with dot segments under the library root")
    try:
        abs_root = os.path.abspath(root)
        abs_path = os.path.abspath(path)
    except (OSError, ValueError, UnicodeError) as exc:
        raise ValueError(f"refusing an invalid local path under the library root: {exc}") from exc
    prefix = abs_root if abs_root.endswith(os.sep) else abs_root + os.sep
    if not abs_path.startswith(prefix):
        raise ValueError("refusing a local path outside the library root")
    return abs_path


def find_video(stem, root=None):
    """Find the video at `stem` with any known extension, ignoring extension case.

    The lowercase spelling is tried first so an existing library keeps its exact answer;
    otherwise the directory is scanned for one exact stem plus a case-insensitive
    VIDEO_EXTS suffix and the actual on-disk name (including its case) is returned.
    A name whose target is missing (a dangling symlink) is skipped, matching the
    lower-case os.path.exists probes.

    Every path expression is normalized and contained lexically with contain_under before
    use, so a stem with dot segments or a path outside an explicit `root` is refused
    instead of read, while symlinked videos and season folders keep working. The
    caller-visible spelling is preserved."""
    stem = os.fspath(stem)
    directory = os.path.dirname(stem)
    base = os.path.basename(stem)
    scan_dir = directory or "."
    abs_scan_dir = os.path.abspath(scan_dir)
    scan_parent = os.path.dirname(abs_scan_dir)
    if scan_parent == abs_scan_dir:
        return None
    try:
        safe_scan_dir = contain_under(scan_parent, abs_scan_dir)
    except ValueError:
        return None
    search_root = root if root is not None else safe_scan_dir
    try:
        contain_under(search_root, stem)
    except ValueError:
        return None
    for e in VIDEO_EXTS:
        candidate = stem + e
        try:
            safe_candidate = contain_under(search_root, candidate)
        except ValueError:
            continue
        if os.path.exists(safe_candidate):
            return candidate
    try:
        names = os.listdir(safe_scan_dir)
    except OSError:
        return None
    matches = {}
    for name in names:
        root_name, ext = os.path.splitext(name)
        lower = ext.lower()
        if root_name == base and lower in VIDEO_EXTS:
            full = os.path.join(directory, name) if directory else name
            try:
                safe_full = contain_under(search_root, full)
            except ValueError:
                continue
            if os.path.exists(safe_full):
                matches.setdefault(lower, []).append(name)
    for e in VIDEO_EXTS:
        candidates = sorted(matches.get(e, ()))
        if candidates:
            return os.path.join(directory, candidates[0]) if directory else candidates[0]
    return None


def stream_title(st: dict) -> str:
    """An ffprobe stream's title tag, normalized (missing/null tags -> "")."""
    return ((st.get("tags") or {}).get("title", "") or "").strip()


def is_our_track(name: str | None) -> bool:
    """True if a track name marks it as OUR generated dubtitle. One predicate for both
    shapes the pipeline sees — ffprobe's ``tags.title`` (via stream_title) and mkvmerge's
    ``properties.track_name`` — so the "is this ours?" test can't drift between the stage
    that EXCLUDES the track from context and the stage that DROPS it at mux. A drift there
    is silent: exclude-but-keep yields a duplicate track, keep-but-drop loses the fansub."""
    return (name or "").strip() == TRACK_NAME


def eng_sub_streams(video, sub_langs):
    """Indices of ASS/SSA subtitle streams in an accepted language, EXCLUDING our own
    previously-muxed dubtitle (title == TRACK_NAME). ``sub_langs`` is a set of lowercased
    language codes (each consumer keeps its own SUB_LANGS env-derived set — not unified
    here, since the two current callers already read the same env var to the same default
    and there's no behavior change from passing it explicitly).

    The exclusion lives here because this is the single chokepoint for every stage that
    reads an embedded sub as CONTEXT (repair.py's semantic reference, timing_compare's
    timing reference, dub_signs_merge's signs/songs source) — our old dubtitle is
    codec=ass/language=eng and would otherwise be picked up as if it were the fansub,
    so a regeneration would repair/align/mine against last version's own mistakes.
    There is deliberately NO fallback: an episode whose only English sub is our old
    dubtitle yields [] and the pipeline runs reference-free."""
    return [idx for idx, _title in eng_sub_tracks(video, sub_langs)]


class SubtitleProbeError(RuntimeError):
    """ffprobe could not read the video's subtitle streams (a failure, not an empty list)."""


def eng_sub_tracks(video, sub_langs):
    """``(index, title)`` for each usable English ASS/SSA stream — the shared probe behind
    eng_sub_streams() and signs_sub_streams(). Only the latter needs the title, but both
    must apply the same is_our_track() exclusion, so the filtering lives in one place.

    Raises SubtitleProbeError when ffprobe fails or times out: an empty list means the probe
    succeeded and the video has no usable streams."""
    try:
        r = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "s",
                "-show_entries",
                "stream=index,codec_name:stream_tags=language,title",
                "-of",
                "json",
                video,
            ],
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
            timeout=90,
        )
        if getattr(r, "returncode", 0):
            raise RuntimeError(f"ffprobe exited {r.returncode}: {getattr(r, 'stderr', '') or ''}".strip())
        payload = json.loads(r.stdout)
        streams = payload.get("streams", []) if isinstance(payload, dict) else None
        if not isinstance(streams, list) or not all(isinstance(st, dict) for st in streams):
            raise ValueError("ffprobe returned malformed streams")
    except Exception as e:
        log("ffprobe failed:", video, e)
        raise SubtitleProbeError(f"ffprobe failed for {video}: {e}") from e
    out = []
    for st in streams:
        if st.get("codec_name") not in ("ass", "ssa"):
            continue
        if is_our_track(stream_title(st)):  # our own old output — never context
            continue
        if ((st.get("tags") or {}).get("language", "") or "").lower() in sub_langs:
            out.append((st["index"], stream_title(st)))
    return out


# A track whose title says it carries the signs/songs. Covers the spellings actually
# present in the library: "Signs & Songs", "S&S", "Signs/Songs", "English[Signs]",
# "Songs + Signs", "Signs and Songs(Hydes)". "Forced" counts too — a forced track is
# signs plus foreign-dialogue captions, and releases that ship ['Forced', ''] mean it
# as the signs track. Deliberately NOT "karaoke": "Karaoke / English / ASS / FLE" is a
# single mixed dialogue+karaoke track, not a signs-only one.
SIGNS_TITLE = re.compile(r"\bs\s*&\s*s\b|sign|\bforced\b|songs?\b", re.I)

# The same problem one level down: a dialogue TRACK still carries signs, previews, in-game
# UI and song lyrics, each under its own ASS style. Measured on Sword Art Online E01's
# Coalgirls script -- 655 events, only 322 of them dialogue:
#
#     SAO1 321 · Prev2 129 · Prev1 31 · msg 81 · Signs 68 · SAO-rom 13 · SAO-eng 11 · SAO2 1
#
# Mined whole, that admitted 607 glossary "names": `Incident` out of a headline ("Online
# Game Incident Claims Numerous Victims"), `Remaining` out of a song lyric. Title-cased
# furniture read as a cast list.
#
# Style names are a fansub CONVENTION, not a standard, so this is a heuristic and is written
# as one. Conservative by design -- an unrecognised style counts as dialogue, because a miss
# costs a real name while a false positive costs only noise the count floor may catch anyway.
# `eng` is deliberately absent: it names the English half of a rom/eng lyric pair here, and
# just as often names the dialogue track itself.
NON_DIALOGUE_STYLE = re.compile(
    r"sign|song|karaoke|lyric|caption|title|credit|insert|typeset|"
    r"prev|next|msg|message|note|news|menu|screen|staff|opening|ending|romaji|\brom\b",
    re.I,
)


def signs_sub_streams(video, sub_langs):
    """Stream indices to lift signs/songs from.

    Releases routinely ship the SAME signs typeset into several English tracks — a full
    dialogue track, a signs/songs track, sometimes a CC track (39 of this library's 79
    releases have more than one). Merging all of them renders every sign two or three
    times, a few pixels apart. So when any track names itself as the signs track, that
    one is the release's own curated signs list and the only one we read; if several do
    (rival groups' typesetting of the same signs), the first wins.

    Releases that name nothing usefully fall back to the historic behaviour — every
    track, classified per event by keep_event() — which is how a single mixed
    dialogue+signs track has always been handled."""
    tracks = eng_sub_tracks(video, sub_langs)
    signs = [idx for idx, title in tracks if SIGNS_TITLE.search(title or "")]
    return [signs[0]] if signs else [idx for idx, _ in tracks]


SSH_DEFAULT_CONNECT_TIMEOUT = 15
SSH_CONNECT_TIMEOUT_MAX = 300
SSH_FALLBACK_COUNT = 0
_SSH_LOGGED: set[str] = set()


def ssh_enabled() -> bool:
    """FFMPEG_SSH is an explicit opt-in: unset or false-like is off, 1/true/yes/on is on."""
    raw = os.environ.get("FFMPEG_SSH")
    if raw is None or not raw.strip():
        return False
    value = raw.strip().lower()
    if value in ("0", "false", "no", "off"):
        return False
    if value in ("1", "true", "yes", "on"):
        return True
    raise ValueError(f"FFMPEG_SSH must be 1 or 0 (true/false, yes/no, on/off), got {raw!r}")


def ssh_connect_timeout() -> int:
    raw = os.environ.get("FFMPEG_SSH_CONNECT_TIMEOUT", "").strip()
    if not raw:
        return SSH_DEFAULT_CONNECT_TIMEOUT
    try:
        value = int(raw)
    except ValueError:
        raise ValueError(
            f"FFMPEG_SSH_CONNECT_TIMEOUT must be a whole number between 1 and {SSH_CONNECT_TIMEOUT_MAX} (got {raw!r})"
        ) from None
    if not 1 <= value <= SSH_CONNECT_TIMEOUT_MAX:
        raise ValueError(f"FFMPEG_SSH_CONNECT_TIMEOUT must be between 1 and {SSH_CONNECT_TIMEOUT_MAX} (got {value})")
    return value


def _safe_ssh_host(host: str) -> bool:
    if not host or host.startswith("-"):
        return False
    return not any(ch.isspace() or ord(ch) < 0x20 or 0x7F <= ord(ch) <= 0x9F for ch in host)


def _require_ssh_host(host: str, source: str) -> str:
    if not _safe_ssh_host(host):
        raise ValueError(f"{source} is not a safe ssh host: must not start with '-' or contain whitespace or control characters")
    return host


def ssh_command(host: str, remote_cmd: list[str], *, timeout: int | None = None) -> list[str]:
    """Build the ssh argv: BatchMode, a configurable ConnectTimeout, `--`, the validated host,
    then the shell-quoted remote command. Host-key checking stays the user's ssh config."""
    _require_ssh_host(host, "ssh host")
    if timeout is None:
        timeout = ssh_connect_timeout()
    return ["ssh", "-o", "BatchMode=yes", "-o", f"ConnectTimeout={timeout}", "--", host, shlex.join(remote_cmd)]


def _short_ssh_tail(stderr, remote_video: str = "") -> str:
    if isinstance(stderr, bytes):
        text = stderr.decode("utf-8", "replace")
    else:
        text = str(stderr or "")
    if remote_video:
        text = text.replace(remote_video, os.path.basename(remote_video) or "video")
    text = " ".join(text.split())
    return text if len(text) <= 200 else "..." + text[-200:]


def log_ssh_use(video: str, host: str) -> None:
    key = os.path.realpath(video)
    if key in _SSH_LOGGED:
        return
    _SSH_LOGGED.add(key)
    log(f"ffmpeg over ssh on {host}")


def note_ssh_fallback(host: str, reason, stderr=b"", remote_video: str = "") -> None:
    global SSH_FALLBACK_COUNT
    SSH_FALLBACK_COUNT += 1
    why = f"exit {reason}" if isinstance(reason, int) else str(reason)
    tail = _short_ssh_tail(stderr, remote_video)
    detail = f": {tail}" if tail else ""
    log(f"ffmpeg ssh fallback on {host} ({why}){detail}; falling back to local ffmpeg (fallbacks={SSH_FALLBACK_COUNT})")


def _unescape_mount_field(s: str) -> str:
    return re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), s)


def _remote_join(remote_root: str, rel: str) -> str:
    root = remote_root.rstrip("/")
    if rel == ".":
        return root or "/"
    if root:
        return root + "/" + rel
    return ("/" + rel) if remote_root.startswith("/") else rel


def _prefix_relative(real: str, local_prefix: str) -> str | None:
    lp = os.path.realpath(local_prefix)
    if real == lp or real.startswith(lp.rstrip("/") + "/"):
        return os.path.relpath(real, lp)
    return None


def resolve_ssh_remote(video: str, *, mounts_path: str = "/proc/mounts") -> tuple[str, str] | None:
    """Map a local path to ``(ssh_host, remote_path)`` when FFMPEG_SSH is on.

    The three mapping methods (FFMPEG_SSH_MAP, FFMPEG_SSH_HOST + prefixes, sshfs mounts)
    are all considered and the longest matching local prefix wins. Unsafe hosts are
    rejected (env settings raise naming the variable; /proc/mounts entries are skipped)."""
    if not ssh_enabled():
        return None
    real = os.path.realpath(video)
    candidates: list[tuple[int, int, str, str]] = []

    def add(local_prefix: str, host: str, remote_root: str, priority: int) -> None:
        rel = _prefix_relative(real, local_prefix)
        if rel is None:
            return
        candidates.append((len(os.path.realpath(local_prefix)), priority, host, _remote_join(remote_root, rel)))

    ssh_map = os.environ.get("FFMPEG_SSH_MAP", "")
    if ssh_map.strip():
        for raw_entry in ssh_map.split(","):
            entry = raw_entry.strip()
            if not entry:
                continue
            if "=" not in entry:
                raise ValueError("FFMPEG_SSH_MAP entry must be local_prefix=host:remote_path")
            local_prefix, target = entry.split("=", 1)
            if ":" not in target:
                raise ValueError("FFMPEG_SSH_MAP entry must be local_prefix=host:remote_path")
            host, remote_root = target.split(":", 1)
            _require_ssh_host(host, "FFMPEG_SSH_MAP")
            local_prefix = local_prefix.strip()
            if not local_prefix:
                raise ValueError("FFMPEG_SSH_MAP entry must have a non-empty local prefix")
            add(local_prefix, host, remote_root, 2)

    raw_host = os.environ.get("FFMPEG_SSH_HOST")
    if raw_host:
        _require_ssh_host(raw_host, "FFMPEG_SSH_HOST")
        local_prefix = os.environ.get("FFMPEG_SSH_LOCAL_PREFIX") or "/"
        remote_prefix = os.environ.get("FFMPEG_SSH_REMOTE_PREFIX") or "/"
        add(local_prefix, raw_host, remote_prefix, 1)

    try:
        with open(mounts_path, encoding="utf-8") as f:
            lines = f.read().splitlines()
    except OSError:
        lines = []
    for line in lines:
        parts = line.split()
        if len(parts) < 3:
            continue
        src, mnt, fstype = _unescape_mount_field(parts[0]), _unescape_mount_field(parts[1]), parts[2]
        if fstype != "fuse.sshfs" or ":" not in src:
            continue
        host, remote_root = src.split(":", 1)
        if not _safe_ssh_host(host):
            continue
        mnt_norm = mnt.rstrip("/") or "/"
        add(mnt_norm, host, remote_root, 0)

    if not candidates:
        return None
    best = max(candidates, key=lambda c: (c[0], c[1]))
    return best[2], best[3]


def _stderr_tail(err_file) -> bytes:
    err_file.seek(0, os.SEEK_END)
    size = err_file.tell()
    err_file.seek(max(0, size - 2000))
    return err_file.read()


def run_ssh_to_file(cmd: list[str], out_path: str, *, timeout: int) -> tuple[int | str, bytes]:
    """Run an ssh command with stdout streamed straight to ``out_path`` and stderr captured
    in a temp file; returns ``(returncode or failure label, stderr tail)``."""
    err = tempfile.TemporaryFile()
    try:
        try:
            with open(out_path, "wb") as fh:
                proc = subprocess.run(cmd, stdout=fh, stderr=err, stdin=subprocess.DEVNULL, timeout=timeout)
        except subprocess.TimeoutExpired:
            return "timeout", _stderr_tail(err)
        except OSError as e:
            return f"start failed: {type(e).__name__}", b""
        return proc.returncode, _stderr_tail(err)
    finally:
        err.close()


def _extract_sub_ssh_attempt(
    ssh_host: str, remote_video: str, idx: int, out: str, *, copy: bool = True, timeout: int = 180
) -> tuple[bool, int | str, bytes]:
    fmt = os.path.splitext(out)[1].lstrip(".").lower() or "ass"
    remote_cmd = ["ffmpeg", "-nostdin", "-v", "error", "-i", remote_video, "-map", f"0:{idx}"]
    if copy:
        remote_cmd += ["-c:s", "copy"]
    remote_cmd += ["-f", fmt, "pipe:1"]
    rc, tail = run_ssh_to_file(ssh_command(ssh_host, remote_cmd), out, timeout=timeout)
    ok = rc == 0 and os.path.exists(out) and os.path.getsize(out) > 0
    if not ok:
        try:
            os.remove(out)
        except OSError:
            pass
        if rc == 0:
            rc = "empty output"
    return ok, rc, tail


def extract_sub_ssh(
    ssh_host: str,
    remote_video: str,
    idx: int,
    out: str,
    *,
    copy: bool = True,
    timeout: int = 180,
) -> bool:
    """Run `ffmpeg` on `ssh_host` to extract subtitle stream `idx` over SSH into `out`."""
    ok, _rc, _tail = _extract_sub_ssh_attempt(ssh_host, remote_video, idx, out, copy=copy, timeout=timeout)
    return ok


def extract_sub(video, idx, out):
    remote = resolve_ssh_remote(video)
    if remote is not None:
        ssh_host, remote_video = remote
        log_ssh_use(video, ssh_host)
        last_rc, last_tail = 0, b""
        for copy in (True, False):
            ok, last_rc, last_tail = _extract_sub_ssh_attempt(ssh_host, remote_video, idx, out, copy=copy)
            if ok:
                return True
        note_ssh_fallback(ssh_host, last_rc, last_tail, remote_video)

    def _run_extract(cmd):
        def drop_out():
            try:
                os.remove(out)
            except OSError:
                pass

        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                stdin=subprocess.DEVNULL,
                timeout=180,
            )
        except Exception as e:
            log("ffmpeg extract failed:", video, idx, e)
            drop_out()
            return "error"
        rc = getattr(proc, "returncode", 0)
        if rc:
            log("ffmpeg extract failed:", video, idx, f"ffmpeg exited {rc}")
            drop_out()
            return "failed"
        if not (os.path.exists(out) and os.path.getsize(out) > 0):
            drop_out()
            return "empty"
        return "ok"

    copy_result = _run_extract(["ffmpeg", "-nostdin", "-y", "-v", "error", "-i", video, "-map", f"0:{idx}", "-c:s", "copy", out])
    if copy_result == "ok":
        return True
    if copy_result == "error":
        return False
    return _run_extract(["ffmpeg", "-nostdin", "-y", "-v", "error", "-i", video, "-map", f"0:{idx}", out]) == "ok"


def is_dialogue_event(ev: "pysubs2.SSAEvent", txt: str | None = None) -> bool:
    """True if a pysubs2 event is a *plain dialogue* line -- not a comment, not a
    positioned/animated sign, not karaoke, and not on an excluded (sign/song/karaoke/etc.)
    style -- and has non-empty rendered text. This is the exact predicate T1 hoisted out of
    repair.py's pre-refactor dialogue_intervals(); reused by dialogue_intervals(),
    and the pure dialogue_density_score() scorer below.

    ``txt``, if given, is the caller's already-computed ``ev.plaintext.strip()`` -- lets a
    caller that also needs the stripped text (dialogue_intervals) avoid recomputing it here.
    Default (None) computes it internally, so every other call site is unaffected."""
    if ev.is_comment:
        return False
    t = ev.text
    if KARAOKE.search(t) or POSITIONED.search(t):  # sign/song, not dialogue
        return False
    style = ev.style or ""
    if DIALOGUE_EXCLUDE_STYLE.search(style) or DROP_STYLE.search(style):
        return False
    return bool(txt if txt is not None else ev.plaintext.strip())


def _load_stream_events(video, idx):
    """Extract subtitle stream ``idx`` to a scratch .ass and return its pysubs2 events, or
    ``[]`` on any extraction/parse failure (never raises) -- matches the original
    repair.dialogue_intervals try/except-and-skip behavior exactly."""
    with tempfile.TemporaryDirectory() as td:
        ex = os.path.join(td, "s.ass")
        if not extract_sub(video, idx, ex):
            return []
        try:
            return pysubs2.load(ex).events
        except Exception:
            return []


def dialogue_intervals(video, stream_indices=None):
    """Embedded DIALOGUE lines (the translation track) as (start_s, end_s, text), sorted.

    ``stream_indices=None`` (default) reproduces the exact pre-hoist repair.py behavior:
    every English subtitle stream (``eng_sub_streams(video, SUB_LANGS)``) is scanned and
    the results merged/sorted together. Pass an explicit iterable of stream indices to
    score/scan just those streams (e.g. one candidate track at a time, for per-track
    density scoring) -- the byte-identical default path is what repair.py's live callers
    (``process``/``overlap_ref``) depend on."""
    indices = eng_sub_streams(video, SUB_LANGS) if stream_indices is None else stream_indices
    ivals = []
    for idx in indices:
        for ev in _load_stream_events(video, idx):
            txt = ev.plaintext.strip()
            if is_dialogue_event(ev, txt):
                ivals.append((ev.start / 1000.0, ev.end / 1000.0, txt))
    ivals.sort()
    return ivals


def dialogue_density_score(events: list) -> tuple:
    """Pure scorer over a pre-loaded list of pysubs2.SSAEvent (no I/O): returns
    ``(dialogue_cue_count, plain_event_share)`` where ``dialogue_cue_count`` is the number
    of plain-dialogue events (is_dialogue_event) and ``plain_event_share`` is that count
    divided by the number of non-comment events on the track -- i.e. how much of the track
    is dialogue versus signs/karaoke/songs. ``(0, 0.0)`` for an empty or all-comment track."""
    non_comment = [ev for ev in events if not ev.is_comment]
    if not non_comment:
        return (0, 0.0)
    dialogue_count = sum(1 for ev in non_comment if is_dialogue_event(ev))
    return (dialogue_count, dialogue_count / len(non_comment))


# --- shared LLM client --------------------------------------------------------
#
# The ollama/llamacpp dispatch used to live only in repair.py, so glossary_verify.py had
# no way to reach anything but Ollama and the pipeline could not be consolidated onto a
# single model. Both stages now call llm_chat().

LLM_TIMEOUT_CONNECT = float(os.environ.get("LLM_TIMEOUT_CONNECT", "10"))
LLM_TIMEOUT_READ = float(os.environ.get("LLM_TIMEOUT_READ", "120"))
MAX_JSON_DEPTH = 64
_JSON_STRUCT_RE = re.compile(r'"(?:\\.|[^"\\])*"|([{\[])|([}\]])', re.DOTALL)


def json_exceeds_depth(text: str, max_depth: int = MAX_JSON_DEPTH) -> bool:
    """Return True if JSON container nesting in ``text`` exceeds ``max_depth``."""
    depth = 0
    for match in _JSON_STRUCT_RE.finditer(text):
        if match.group(1):
            depth += 1
            if depth > max_depth:
                return True
        elif match.group(2) and depth:
            depth -= 1
    return False


def _post_json(url, body, timeout=None):
    """POST ``body`` as JSON with SEPARATE connect and read timeouts.

    urlopen() exposes one timeout covering connect plus every read, so a server that
    accepts the connection and then streams nothing is indistinguishable from an
    unreachable host. Going one layer lower via http.client lets the connect timeout stay
    short while a slow model still gets its full read budget."""
    parsed = urllib.parse.urlsplit(url)
    cls = http.client.HTTPSConnection if parsed.scheme == "https" else http.client.HTTPConnection
    conn = cls(parsed.hostname, parsed.port, timeout=LLM_TIMEOUT_CONNECT)
    try:
        conn.connect()
        conn.sock.settimeout(timeout or LLM_TIMEOUT_READ)
        path = (parsed.path or "/") + (("?" + parsed.query) if parsed.query else "")
        conn.request("POST", path, body=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        resp = conn.getresponse()
        data = resp.read()
        if resp.status >= 400:
            raise RuntimeError(f"HTTP {resp.status}: {data[:200]!r}")
        return json.loads(data)
    finally:
        conn.close()


LEGACY_BACKENDS = ("llamacpp", "ollama")  # the local servers a stage may inherit from REPAIR_BACKEND


def inherit_repair_backend(repair_value, stage, fix, default="ollama"):
    """(backend, problem): what a stage that has no backend variable of its own inherits from REPAIR_BACKEND.

    Only the two legacy values are inherited (unset: ``default``). REPAIR_BACKEND=openai describes repair's chat-completions
    client; handing it to a stage that speaks Ollama's or llama.cpp's request shape sent the wrong request, so anything else
    is refused with ``stage`` and ``fix`` in the message. One rule for every stage that follows REPAIR_BACKEND."""
    value = (repair_value or "").strip()
    if not value or value in LEGACY_BACKENDS:
        return value or default, ""
    return "", f"REPAIR_BACKEND={value!r} cannot be inherited by {stage} (it is not llamacpp or ollama): {fix}"


OPENAI_RETRIES = 2  # extra tries after HTTP 429 / 5xx on the glossary stages' openai backend (not configurable: YAGNI)


def openai_endpoint_problem(url):
    """Why ``url`` may not carry an API key, or "" when it may: an http(s) URL without userinfo, and https unless it is
    loopback (a key must never travel in clear text to another machine)."""
    parts = urllib.parse.urlsplit(url or "")
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return "the URL must be http(s) with a host"
    if "@" in parts.netloc:
        return "the URL must not carry credentials"
    if parts.scheme != "https" and parts.hostname not in ("127.0.0.1", "localhost", "::1"):
        return "a key may only be sent over https (plain http is for loopback only)"
    return ""


def _llm_chat_openai(prompt, *, url, key_env, extra_body, model, max_tokens, first_line):
    """The glossary stages' hosted-text-model branch of llm_chat: any OpenAI-compatible chat API.

    Same contract as the other branches: the reply text, or "" for no answer / any failure (never raises). Only
    choices[0].message.content is read (a reasoning monologue in ``reasoning_content`` is ignored). The key is looked up by
    NAME at call time; only the name, an HTTP status or an exception class is ever logged -- a provider may echo the key in
    an error body and http.client quotes a bad header value. Transport is repair's hardened helper (connect/read timeouts and
    a wall-clock request deadline); 429 and 5xx get OPENAI_RETRIES retries, Retry-After honoured and capped."""
    import repair  # at call time: repair imports this module

    key_name = key_env or "VERIFY_OPENAI_KEY_ENV"
    raw_key = os.environ.get(key_env, "") if key_env else ""
    if not url or not model or not raw_key.strip():
        log("  llm fail: the openai backend is not configured for this stage (URL, model or key missing)")
        return ""
    problem = openai_endpoint_problem(url)
    if problem:
        log(f"  llm fail: the openai endpoint is refused: {problem}")
        return ""
    key = repair.clean_api_key(raw_key)
    if key is None:
        log(f"  llm fail: the key in env var {key_name} contains spaces or control characters (CRLF .env?)")
        return ""
    try:
        extra = repair._parse_extra_body(extra_body or "")
    except ValueError:
        log("  llm fail: VERIFY_OPENAI_EXTRA_BODY is not a valid JSON object")  # the name only, never the content
        return ""
    body = {
        "temperature": 0,
        "max_tokens": max_tokens,
        **extra,
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
    }
    headers = {"Authorization": f"Bearer {key}", "User-Agent": "DubTitlerr/glossary"}
    for attempt in range(OPENAI_RETRIES + 1):
        try:
            choice = repair._post_json(url, body, headers=headers)["choices"][0]
            out = (choice["message"].get("content") or "").strip()
        except repair._HttpError as e:
            if (e.status == 429 or e.status >= 500) and attempt < OPENAI_RETRIES and not stop_requested():
                log(f"  llm retry {attempt + 1}/{OPENAI_RETRIES} after HTTP {e.status}")
                time.sleep(repair._retry_wait(e.retry_after, attempt))
                continue
            log(f"  llm fail: HTTP {e.status}")
            return ""
        except Exception as e:  # noqa: BLE001 -- the class only: the text may quote a header
            log(f"  llm fail: {type(e).__name__}")
            return ""
        if not out:
            return ""
        return out.splitlines()[0].strip().strip('"').strip() if first_line else out
    return ""


def llm_chat(
    prompt,
    *,
    backend="ollama",
    ollama_url=None,
    llamacpp_url=None,
    model=None,
    max_tokens=80,
    first_line=True,
    openai_url=None,
    openai_key_env=None,
    openai_extra_body=None,
):
    """One prompt in, the model's text out. ``""`` means "no answer" — never raises, since
    a transport error must not abort a whole show mid-sweep.

    llamacpp posts to ``/v1/chat/completions``, NOT ``/completion``: the latter applies no
    chat template, and a templated instruct model answers it with nothing but newlines.
    ``chat_template_kwargs.enable_thinking=false`` is required by this fork — with the
    template applied but thinking still on, the model spends its entire budget on
    ``reasoning_content`` and returns an empty message. No model selector is sent; a
    llama.cpp server has exactly one model loaded.

    ``first_line`` suits a subtitle (one line, often quoted by the model). Adjudication
    returns a multi-line JSON object and must pass ``first_line=False`` or it is truncated
    to its opening brace — and ``max_tokens`` high enough that the JSON isn't cut short.

    ``openai`` (glossary stages only, opt-in) posts to ``openai_url`` with the key held in the env var NAMED ``openai_key_env``
    and ``openai_extra_body`` (a JSON object string) merged into the request; see _llm_chat_openai."""
    if backend == "openai":
        return _llm_chat_openai(
            prompt, url=openai_url, key_env=openai_key_env, extra_body=openai_extra_body, model=model,
            max_tokens=max_tokens, first_line=first_line,
        )  # fmt: skip
    if backend == "llamacpp":
        url = llamacpp_url
        body = {
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0,
            "max_tokens": max_tokens,
            "chat_template_kwargs": {"enable_thinking": False},
        }
    else:
        url = ollama_url
        body = {"model": model, "prompt": prompt, "stream": False, "think": False, "options": {"temperature": 0}}
    try:
        data = _post_json(url, body)
        out = (data["choices"][0]["message"].get("content") if backend == "llamacpp" else data.get("response", "")) or ""
        out = out.strip()
    except Exception as e:
        log("  llm fail:", e)
        return ""
    if not out:
        return ""
    return out.splitlines()[0].strip().strip('"').strip() if first_line else out


def within_window(spec: str, hour: int, minute: int) -> bool:
    """Whether ``hour:minute`` falls inside ``spec``, a "HH:MM-HH:MM" window.

    Empty spec means no window: always true, so an install that has not opted in behaves
    exactly as it did before this existed.

    THE WINDOW MAY CROSS MIDNIGHT, and that is the case it exists for. The repair endpoint
    runs 23:00-07:30 because the card it lives on is shared during the day; a naive
    ``start <= now <= end`` is false for every minute of that window and would stop the
    merge loop forever while looking like it was configured correctly.

    The end is EXCLUSIVE. 07:30 is the minute the endpoint is stopped, so a sweep admitted
    at exactly 07:30 would start against a backend being taken away underneath it.

    A malformed spec runs rather than blocks. A typo that silently stopped every sweep
    would present as "the pipeline did nothing all week" with no error to find; the loud
    failure -- work continuing against a possibly-absent backend -- is now caught by the
    dead-backend guard in repair.process, which refuses the episode instead of shipping
    raw ASR."""
    spec = (spec or "").strip()
    if not spec:
        return True
    try:
        start_s, end_s = spec.split("-", 1)
        sh, sm = (int(x) for x in start_s.strip().split(":"))
        eh, em = (int(x) for x in end_s.strip().split(":"))
    except (ValueError, TypeError):
        return True
    now, start, end = hour * 60 + minute, sh * 60 + sm, eh * 60 + em
    if start == end:
        return True
    if start < end:
        return start <= now < end
    return now >= start or now < end


def season_episode_re(season_from: int | None = None, season_to: int | None = None, episode_re: str | None = None) -> str:
    r"""GENERATE_ONLY_RE filename regex for a season range and an optional episode filter ("" when neither is given).

    One season (from == to, or `season_to` omitted) keeps the single-number token `[Ss]0*N`; a range uses
    `[Ss]0*(?:A|B|C)`. Either way the token is followed by a bound, so S1-3 never matches S10 or S13, and `S01`-style
    padding is accepted. Season-only branches bound the number with a lookahead; with an episode filter the season is
    followed by a separator or an E, then `.*` and the filter. A trailing `(?!\d)` on the filter is re-added once."""
    ep = episode_re.strip() if episode_re is not None else None
    ep = ep or None
    if season_from is None and not ep:
        return ""

    if ep and ep.endswith(r"(?!\d)"):
        ep = ep[: -len(r"(?!\d)")]

    if season_from is not None:
        last = season_from if season_to is None else season_to
        token = str(season_from) if last == season_from else "(?:" + "|".join(str(n) for n in range(season_from, last + 1)) + ")"
        if ep:
            branch = f"(?:^|[\\W_])[Ss]0*{token}(?:[\\W_Ee]|(?=[Ee])).*(?:{ep})(?!\\d)"
        else:
            # No (?!\d) here: the lookahead already bounds the season number.
            branch = f"(?:^|[\\W_])[Ss]0*{token}(?=[Ee]|[\\W_]|$)"
    else:
        branch = f"(?:{ep})(?!\\d)"

    if not (branch.startswith("(?:") and branch.endswith(")")):
        branch = f"(?:{branch})"
    return branch
