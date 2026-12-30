#!/usr/bin/env python3
"""MUX stage — embed the merged dubtitle .ass into the mkv as a default
"Dubtitles" subtitle track, set the English audio + Dubtitles track as the
defaults, and (the whole point of muxing) carry the embedded fonts so signs
render in their correct typeface.

Per video that has a sibling dubtitle sidecar (``.eng.dubtitles.ass`` for an mkv with
signs/songs, else ``.eng.dubtitles.srt`` for an mp4 dialogue-only episode):
  * SKIP if already muxed — a valid, current-in-both-tiers ``.dubtitles.done``
    stamp (stat-only). This is the ONLY skip guard: the old "embedded Dubtitles track"
    ffprobe backstop is gone, because a re-mux now REPLACES the old track rather than
    duplicating it, so re-running is idempotent and self-healing,
  * SKIP if the pool lacks room for a full-size temp (free-space pre-check; never ENOSPC),
  * mkvmerge remux (stream copy, no re-encode) to an **mkv**: drop any OLD "Dubtitles"
    track and add the sidecar as track-name "Dubtitles" / default in the same pass (so a
    regeneration replaces in place — no separate pre-strip); set eng audio default,
    original-language audio not; keep eng/orig/mul/signs-songs subs (drop other-language
    dialogue subs); keep all fonts,
  * VERIFY (a/v + the Dubtitles track + duration within tolerance) before touching the original,
  * finalize the muxed mkv (atomic, with a cross-branch fallback), preserving ownership;
    for an mp4 source, remove the OLD ``.mp4`` library link (the seeding download hardlink
    partner is left alone — the orphan-reaper owns it per seed-until-orphan),
  * write the ``.dubtitles.done`` stamp, then remove the sidecar.

DRY-RUN by default (prints the plan); pass --apply to do it. Run as root.
Env: MUX_ROOTS (colon list), KEEP_LANGS, MIN_FREE_GB (skip threshold, default 5),
DUR_TOL (seconds, default 2), MEDIA_UID/GID.
  OUTPUT_MODE            sidecar (default) or mux. Sidecar leaves the assembled subtitle beside the
                         video as <stem><OUTPUT_SUFFIX>.<ass|srt> and never opens the video for
                         writing; mux does everything described above. Any other value is fatal
                         (main() exits 2 before the first episode): the fallback would be the
                         mode that rewrites videos.
  REVIEW_GATE_SHOWS      colon list of show DIRECTORY names (e.g. "Cowboy Bebop (1998)
                         {tvdb-76885}", not "Cowboy Bebop" -- the same identity the
                         decision store uses). EMPTY by default. [S-6]: an episode of a listed show
                         is held back from the mux while it still has pending
                         `repair_applied` entries -- repairs accept_repair admitted with
                         nothing checking their meaning. Unlisted shows are unaffected.
  REVIEW_GATE_STALE_DAYS default 7. A hold older than this is reported LOUDLY and is still
                         held. It buys a log line, never a release: auto-releasing
                         unreviewed repairs is the failure the review loop exists to
                         prevent.
Requires mkvtoolnix (mkvmerge) + ffprobe.  Built with help of Claude (Anthropic).
"""

import argparse
import errno
import hashlib
import json
import math
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time

import decisions
import feedback_prompt
import publish_gate
import unresolved
from common import (
    DELIVERED_COPY_SUFFIX,
    MEDIA_GID,
    MEDIA_UID,
    SIDECAR_MODE,
    STAMP_SUFFIX,
    TRACK_NAME,
    adopt_words_video_identity,
    atomic_write,
    clear_pending,
    delivered_copy_path,
    delivered_sidecar_paths,
    delivery_hold_reason,
    delivery_state,
    find_video,
    is_our_track,
    log,
    missing_delivered_sidecar,
    out_for,
    out_path,
    output_mode,
    output_suffix,
    read_stages,
    read_stamp,
    read_words,
    recorded_sidecar_path,
    repair_summary_path,
    sidecar_target,
    stamp_mode,
    stamp_valid,
    ts_srt,
    write_stage,
    write_stamp,
)

# Imported as a NAME so "which show is this path in" has exactly one definition, shared
# with the decision store. A second answer here would gate one show while storing verdicts
# under another, and the two would only disagree for the shows an operator actually listed.
from decisions import decisions_for, show_for

ROOTS = os.environ.get("MUX_ROOTS", "/data/Media/Anime Library").split(":")
# [S-6] Shows whose episodes wait for a human before they are released. Colon list, the
# MUX_ROOTS idiom. EMPTY BY DEFAULT: every install that has not opted in behaves exactly as
# it did before this existed.
REVIEW_GATE_SHOWS = [s.strip() for s in os.environ.get("REVIEW_GATE_SHOWS", "").split(":") if s.strip()]
# How long a hold may sit before it is reported. This buys a LOG LINE and nothing else --
# see held_for_review for why it must never buy a release.
REVIEW_GATE_STALE_DAYS = float(os.environ.get("REVIEW_GATE_STALE_DAYS", "7"))
# Shows already warned about, so a misconfigured season prints one line per sweep rather
# than one per episode. A warning nobody can read is the same as no warning.
_warned_unresolved: set = set()
# Every show name actually resolved during this run, so main() can report a listed name
# that matched nothing. See the REVIEW_GATE_SHOWS note in the module docstring.
_shows_seen: set = set()
# Base audio/subtitle languages to KEEP. The title's ORIGINAL language is detected
# per-file (the default audio track's language — Japanese for anime, but whatever it
# actually is for other content) and added to this set. Everything else (fre, spa,
# ger, …) is dropped. Video + the new Dubtitles track + all font attachments always kept.
KEEP_LANGS = set(os.environ.get("KEEP_LANGS", "eng,en,und,").split(","))
_val = os.environ.get("HARDLINK_ROOTS")
HL_ROOTS = _val.split(":") if _val else ROOTS
DUR_TOL = float(os.environ.get("DUR_TOL", "2"))
MIN_FREE_GB = float(os.environ.get("MIN_FREE_GB", "5"))  # skip a remux if the pool is this low
SIZE_FACTOR = 1.1  # temp ~ source size (+headroom)
ASS_SUFFIX = ".eng.dubtitles.ass"
SRT_SUFFIX = ".eng.dubtitles.srt"
# subtitle track names that mark a signs/songs track worth keeping regardless of language
SIGNS_RE = re.compile(r"sign|song|karaoke|lyric|caption|title|credit|insert", re.I)


def has_room(free_bytes: float, src_size: int) -> bool:
    """True if there's room for a full-size temp plus the MIN_FREE_GB safety margin."""
    return free_bytes >= src_size * SIZE_FACTOR + MIN_FREE_GB * (1 << 30)


# The original bytes survive a mux: a hardlink beside the video, made right before the replace. One slot per video (a re-mux
# replaces it). Pruned by every merge pass: after MUX_BACKUP_DAYS, and early, oldest first, when the filesystem holding them
# falls below MUX_BACKUP_MIN_FREE_PCT. Every deletion is logged. A deleted backup can no longer restore the original video.
BACKUP_SUFFIX = ".dubtitlerr-orig"
DEFAULT_BACKUP_DAYS = 14
DEFAULT_BACKUP_MIN_FREE_PCT = 10.0


def _setting(name):
    raw = os.environ.get(name)
    return None if raw is None or raw.strip() == "" else raw.strip()


def backup_days() -> int:
    """MUX_BACKUP_DAYS: whole days a backup is kept, 0-365 (0: deleted as soon as the mux is verified). Unset gives the default;
    anything outside the range raises ValueError (the stages that mux are fatal on it, as on a bad OUTPUT_MODE)."""
    raw = _setting("MUX_BACKUP_DAYS")
    if raw is None:
        return DEFAULT_BACKUP_DAYS
    n = (
        int(raw) if re.fullmatch(r"[0-9]{1,4}", raw) else -1
    )  # ASCII digits only: int() also takes "1_4" and other scripts' digits
    if not 0 <= n <= 365:
        raise ValueError(f"MUX_BACKUP_DAYS={raw!r} is not a whole number of days from 0 to 365")
    return n


def backup_min_free_pct() -> float:
    """MUX_BACKUP_MIN_FREE_PCT: the free-space floor, 0-50 percent (0: off). Unset gives the default; anything outside the
    range, or not a finite number, raises ValueError."""
    raw = _setting("MUX_BACKUP_MIN_FREE_PCT")
    if raw is None:
        return DEFAULT_BACKUP_MIN_FREE_PCT
    x = float(raw) if re.fullmatch(r"(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)", raw) else -1.0  # ASCII only: no "1_0", "nan", "1e1"
    if not 0 <= x <= 50:  # false for nan too
        raise ValueError(f"MUX_BACKUP_MIN_FREE_PCT={raw!r} is not a number from 0 to 50")
    return x


def backup_settings_line() -> str:
    """The effective values, saying which are the defaults (visible defaults)."""
    d = " (default)" if _setting("MUX_BACKUP_DAYS") is None else ""
    p = " (default)" if _setting("MUX_BACKUP_MIN_FREE_PCT") is None else ""
    return f"backup retention: MUX_BACKUP_DAYS={backup_days()}{d} MUX_BACKUP_MIN_FREE_PCT={backup_min_free_pct():g}{p}"


def backup_path(orig: str) -> str:
    d, b = os.path.split(orig)
    return os.path.join(d, f".{b}{BACKUP_SUFFIX}")


def make_backup(orig: str) -> str | None:
    """Keep the original's bytes at backup_path(orig): "link" (a hardlink, no extra space until the replace), "copy" (when
    the filesystem will not link and there is room for a second full size) or None (neither: the caller refuses the mux).
    Built under a private name and moved into place, so a crash never leaves a half-written backup in the slot. The private
    name ends in BACKUP_SUFFIX too, so a stray one is pruned like any other."""
    dest = backup_path(orig)
    d, b = os.path.split(orig)
    tmp = os.path.join(d, f".{b}.{os.getpid()}{BACKUP_SUFFIX}")
    try:
        os.remove(tmp)
    except OSError:
        pass
    try:
        os.link(orig, tmp)
        if os.path.exists(dest) and os.path.samefile(tmp, dest):
            os.remove(tmp)  # the slot already links this inode (a retry): rename(2) of one link onto another is a no-op
        else:
            os.replace(tmp, dest)
        return "link"
    except OSError as e:
        log(f"  backup: hardlink failed ({e})")
    if not has_room(_free_bytes(orig), os.path.getsize(orig)):
        log("  backup: no room for a copy")
        return None
    try:
        shutil.copy2(orig, tmp)
        st = os.stat(orig)
        try:
            os.chown(tmp, st.st_uid or MEDIA_UID, st.st_gid or MEDIA_GID)
        except OSError:
            pass
        os.replace(tmp, dest)
        return "copy"
    except OSError as e:
        log(f"  backup: copy failed ({e})")
        try:
            os.remove(tmp)
        except OSError:
            pass
        return None


EXIT_BAD_BACKUP_SETTING = 78  # EX_CONFIG: not 2, which argparse also uses for a usage error


def prune_backups(roots, now=None) -> int:
    """Delete .<name>.dubtitlerr-orig files older than MUX_BACKUP_DAYS under ``roots``; one log line each. Returns how many.

    Age is the ctime, not the mtime: a hardlinked backup IS the original video's inode, so its mtime is whenever the video was
    downloaded (often years ago) and would read as expired at once. link() and a copy both set ctime to the moment of the
    backup. (Any later change to the inode also moves it, which only lengthens a backup's life.)"""
    now = time.time() if now is None else now
    keep_days = backup_days()
    limit = keep_days * 86400
    removed = 0
    for root in roots:
        for dp, _, files in os.walk(root):
            for f in files:
                if not (f.startswith(".") and f.endswith(BACKUP_SUFFIX)):
                    continue
                p = os.path.join(dp, f)
                # a failed cross-device finalize may leave this backup as the only good original: hold it until a human
                # has resolved the episode (the marker is deleted then)
                if os.path.exists(os.path.join(dp, os.path.splitext(f[1 : -len(BACKUP_SUFFIX)])[0] + RECOVERY_SUFFIX)):
                    log(f"  kept backup {p}: a mux-recovery marker is pending for it")
                    continue
                try:
                    age = now - os.stat(p).st_ctime
                    if age > limit:
                        os.remove(p)
                        removed += 1
                        log(f"pruned backup {p} ({age / 86400:.0f} days old, kept {keep_days})")
                except OSError as e:
                    log(f"  WARNING: could not prune {p} ({e})")
    return removed


def _fs_space(path: str):
    """(free bytes available to us, total bytes) of the filesystem holding ``path``, or None when it cannot be measured."""
    try:
        s = os.statvfs(path)
    except OSError:
        return None
    return (s.f_bavail * s.f_frsize, s.f_blocks * s.f_frsize) if s.f_blocks else None


def enforce_free_space_floor(roots, protect=(), report=False) -> int:
    """MUX_BACKUP_MIN_FREE_PCT: when a filesystem holding backups has less free space than the floor, delete ITS backups under
    ``roots``, oldest first, until the deficit is covered or none is left. One log line per deletion. Never deletes a backup
    held by a pending mux-recovery marker, one in ``protect`` (the video being muxed right now), or one that still shares an
    inode with a live file (st_nlink > 1: the original is still the video, so deleting it frees nothing).

    The free space is measured ONCE per filesystem. The deficit in bytes is then paid down by each deleted backup's allocated
    size (st_blocks * 512), not by measuring again: btrfs and some pools release extents late, and a re-measure would read
    "still below" after every deletion and delete every eligible backup. Returns how many were deleted. ``report`` (the merge
    pass asks for it; the per-backup call stays quiet, and has_room already pauses muxing) logs once per filesystem when the
    floor could not be reached, and once per root whose free space could not be measured, where the floor is off."""
    floor = backup_min_free_pct()
    if floor <= 0:
        return 0
    protected = {os.path.abspath(p) for p in protect}
    by_dev: dict = {}  # st_dev -> [root, free, total, {backup: (ctime, nlink, allocated bytes)}]
    for root in roots:
        if not os.path.isdir(root):
            continue
        space = _fs_space(root)
        if space is None:
            if report:
                log(f"WARNING: free-space floor is off for {root}: its free space could not be measured")
            continue
        free, total = space
        if free >= total * floor / 100:  # cheap first: the walk is only paid when the filesystem is below the floor
            continue
        for dp, _, files in os.walk(root):
            for f in files:
                if not (f.startswith(".") and f.endswith(BACKUP_SUFFIX)):
                    continue
                p = os.path.join(dp, f)
                try:
                    st = os.stat(p)
                except OSError:
                    continue
                by_dev.setdefault(st.st_dev, [root, free, total, {}])[3][p] = (st.st_ctime, st.st_nlink, st.st_blocks * 512)
    deleted = 0
    for root, free, total, items in by_dev.values():
        deficit = total * floor / 100 - free
        pct = 100.0 * free / total
        for p, (_ctime, nlink, size) in sorted(items.items(), key=lambda kv: kv[1][0]):
            if deficit <= 0:
                break
            d, f = os.path.split(p)
            if os.path.abspath(p) in protected or nlink > 1:
                continue
            if os.path.exists(os.path.join(d, os.path.splitext(f[1 : -len(BACKUP_SUFFIX)])[0] + RECOVERY_SUFFIX)):
                log(f"  kept backup {p}: a mux-recovery marker is pending for it")
                continue
            try:
                os.remove(p)
            except OSError as e:
                log(f"  WARNING: could not prune {p} ({e})")
                continue
            deleted += 1
            deficit -= size
            log(f"pruned backup {p} (below free-space floor: {pct:.1f}% free, floor {floor:g}%, freeing {size} bytes)")
        if report and deficit > 0:
            log(
                f"WARNING: free-space floor not reached on {root}: {pct:.1f}% free, floor {floor:g}%, "
                f"{int(deficit)} bytes short and no backup left to delete"
            )
    return deleted


def floor_roots():
    """Where the per-backup floor check looks for backups: the library the merge pass works on (MERGE_ROOTS), else MUX_ROOTS."""
    mr = os.environ.get("MERGE_ROOTS")
    return [mr] if mr else ROOTS


def keep_sub(track: dict, keep_langs: set) -> bool:
    """Keep an mkvmerge subtitle track if its language is wanted, it's multi-language ('mul'),
    or its name reads as signs/songs (so weird JoJo signs tracks survive).

    Our OWN previously-muxed dubtitle (track_name == TRACK_NAME) is always dropped, and
    that check comes FIRST: the track is language=eng, so every rule below would keep it
    and the remux would end up carrying two Dubtitles tracks. Dropping it here is what
    makes a re-mux a REPLACE (build_cmd re-adds the new one in the same pass) instead of
    a duplicate — and what retired the separate pre-strip pass."""
    props = track.get("properties") or {}
    if is_our_track(props.get("track_name")):
        return False
    lang = (props.get("language") or "").lower()
    if lang in keep_langs or lang == "mul":
        return True
    return bool(SIGNS_RE.search(props.get("track_name") or ""))


_IDENTIFY_CACHE: dict = {}


def identify(path):
    """mkvmerge -J, cached per path — build_cmd() and verify() both identify files;
    caching avoids the duplicate subprocess call."""
    if path not in _IDENTIFY_CACHE:
        r = subprocess.run(["mkvmerge", "-J", path], capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=120)
        _IDENTIFY_CACHE[path] = json.loads(r.stdout)
    return _IDENTIFY_CACHE[path]


def has_dubtitles_track(info):
    """True if an mkvmerge -J dict carries a subtitle track named TRACK_NAME. Used only
    by verify(), to confirm the NEW track landed before the atomic replace (it is no
    longer a skip guard — see process())."""
    for t in info.get("tracks", []):
        if t.get("type") == "subtitles" and is_our_track((t.get("properties") or {}).get("track_name")):
            return True
    return False


def duration(path):
    """Container duration. NOTE: in Matroska this is the LONGEST track, so it is NOT a
    safe truncation signal for a remux that drops tracks -- use video_duration() for that.
    Kept because it is still the right number for "how long is this file"."""
    try:
        r = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
            timeout=60,
        )
        return float(r.stdout.strip() or 0)
    except Exception:
        return 0.0


def _parse_duration(v):
    """Matroska's DURATION tag ("00:23:54.849708333") -> seconds; None if unparseable."""
    if not v or not isinstance(v, str):
        return None
    parts = v.strip().split(":")
    if len(parts) != 3:
        return None
    try:
        h, m, sec = parts
        return int(h) * 3600 + int(m) * 60 + float(sec)
    except ValueError:
        return None


def _ffprobe_video(path):
    """First video stream's duration field + tags (split out so tests can stub the I/O)."""
    try:
        r = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_entries",
                "stream=duration:stream_tags=DURATION",
                "-of",
                "json",
                path,
            ],
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
            timeout=60,
        )
        streams = json.loads(r.stdout).get("streams", [])
        return streams[0] if streams else {}
    except Exception:
        return {}


def _ffprobe_video_packets(path, start):
    """(pts_time, duration_time) of the first video stream's packets from `start` seconds on
    (split out so tests can stub the I/O). N/A or empty fields become 0.0; [] on any failure."""
    try:
        r = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_entries",
                "packet=pts_time,duration_time",
                "-of",
                "csv=p=0",
                "-read_intervals",
                f"{start}%",
                path,
            ],
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
            timeout=60,
        )
    except Exception:
        return []
    rows = []
    for line in r.stdout.splitlines():
        parts = line.strip().split(",")
        if len(parts) < 2:
            continue
        try:
            pts = float(parts[0])
        except ValueError:
            continue
        try:
            dur = float(parts[1])
        except ValueError:
            dur = 0.0
        rows.append((pts, max(dur, 0.0)))
    return rows


def video_duration(path):
    """Duration of the VIDEO track -- the only thing a truncated remux would shorten.

    Container duration is unusable here: Matroska reports the longest track, and releases
    commonly ship a foreign subtitle running past the end of the video (JUJUTSU KAISEN
    S02E04 has a Polish fansub ending 19s after the picture does). Dropping such a track,
    which is exactly what this stage is for, shortens the container by ~19s and made the
    old container-vs-container check reject a perfectly good remux forever.

    Matroska usually leaves stream=duration as N/A and carries a DURATION tag instead, so
    try the field, then the tag, then fall back to the container figure."""
    st = _ffprobe_video(path)
    try:
        d = float(st.get("duration") or 0)
        if d > 0:
            return d
    except (TypeError, ValueError):
        pass
    tagged = _parse_duration((st.get("tags") or {}).get("DURATION"))
    if tagged is not None:
        return tagged
    # Neither field present (measured on real originals): the container figure is the longest
    # track, so measure where the video packets actually end, over the last minute only.
    container = duration(path)
    rows = _ffprobe_video_packets(path, max(container - 60, 0))
    ends = [pts + dur for pts, dur in rows]
    return max(ends) if ends else container


def stored_duration(stem):
    """The episode duration generate already recorded -- no subprocess, for the sidecar contract.

    generate.write_words puts the wav duration into the words sidecar (generate.py:415-448,
    ``audio_duration`` at :444); common.read_words reads it back (:446). None when no usable
    words sidecar exists; the publish gate then skips coverage/density, as it does for any
    unmeasurable duration."""
    doc = read_words(stem)
    value = (doc or {}).get("audio_duration")
    try:
        d = float(value)
    except (TypeError, ValueError):
        return None
    return d if math.isfinite(d) and d > 0 else None


# The gate's measurement for the current episode, handed to verify() WITHOUT changing the
# public verify(orig, out) call: mux tests and callers stub that two-argument shape.
_premeasured_orig_duration = None


_partners_cache: dict[tuple[int, int], list[str]] = {}


def original_langs(info):
    """Original-language audio = the default audio track's language (fallback: first
    audio track). Anime -> jpn, but adapts to whatever the content actually is."""
    auds = [t for t in info.get("tracks", []) if t["type"] == "audio"]
    defs = [t for t in auds if (t.get("properties") or {}).get("default_track")]
    src = defs or auds[:1]
    return {((t.get("properties") or {}).get("language") or "").lower() for t in src} - {""}


def _stages_ran(stem: str, src: str) -> dict:
    """Which pipeline stages demonstrably ran, read from the sidecars still on disk.

    mux stamps AFTER repair / signs-merge / generate and BEFORE their sidecars are removed,
    so this is the one moment the pipeline can record what "done" actually meant. Without it
    an episode where repair never ran is indistinguishable from one where it ran and found
    nothing -- merge_pass.sh has no `set -e` and checks no exit status, so a stage that died
    still reached here and still stamped.

    A stage whose evidence is UNKNOWABLE is omitted, never reported False. "Did not run" and
    "cannot tell" are different claims; tools/vad.py makes the same distinction by returning
    None rather than a confident wrong answer."""
    st = {
        # repair writes its summary unconditionally, even when every card was skipped
        "repair": os.path.exists(repair_summary_path(stem)),
        # an .ass source means the signs/songs track was merged in; a bare .srt means it was not
        "signs_merge": src.endswith(ASS_SUFFIX),
    }
    try:
        # generate.py writes the qc sidecar through out_for(), so read it where out_for() put it
        with open(out_path(stem + ".dubtitles.qc.json"), encoding="utf-8") as f:
            counters = json.load(f).get("counters") or {}
        st["punctuation"] = counters.get("restore_runs_sent", 0) > 0
    except (OSError, ValueError):
        pass  # no qc sidecar (pre-QC episode) -> cannot tell, so say nothing
    return st


def build_cmd(info, orig, ass, out):
    """Returns (mkvmerge cmd, [dropped track descriptions]). Keeps eng/dut + the original
    language audio, and eng/orig/mul/signs-songs subs; sets eng audio + Dubtitles default;
    keeps video + all attachments. ``info`` is an ``mkvmerge -J`` dict (passed for testability)."""
    keep = KEEP_LANGS | original_langs(info)
    audio_keep, sub_keep, dropped = [], [], []
    for t in info.get("tracks", []):
        tid = t["id"]
        lang = ((t.get("properties") or {}).get("language") or "").lower()
        if t["type"] == "audio":
            (audio_keep if lang in keep else dropped).append(str(tid) if lang in keep else f"audio:{lang or 'und'}")
        elif t["type"] == "subtitles":
            if keep_sub(t, keep):
                sub_keep.append(str(tid))
            elif is_our_track((t.get("properties") or {}).get("track_name")):
                dropped.append(f"sub:{TRACK_NAME}(old)")  # labelled so the mux log shows the strip
            else:
                dropped.append(f"sub:{lang or 'und'}")
    cmd = ["mkvmerge", "-o", out]
    if audio_keep:
        cmd += ["-a", ",".join(audio_keep)]  # else: keep all audio (safety)
    # -s is a WHITELIST and mkvmerge's default is copy-every-subtitle-track, so an empty
    # keep list must become an explicit -S ("no source subs") — omitting the flag would
    # copy back the very tracks `dropped` claims were removed. That is the mp4-origin /
    # only-sub-is-our-old-dubtitle case: without -S the file ends up with TWO Dubtitles
    # tracks, and verify() (presence-only) would pass it and stamp it.
    cmd += ["-s", ",".join(sub_keep)] if sub_keep else ["-S"]
    for t in info.get("tracks", []):
        tid = t["id"]
        lang = ((t.get("properties") or {}).get("language") or "").lower()
        if t["type"] == "audio" and str(tid) in audio_keep:
            cmd += ["--default-track-flag", f"{tid}:{'yes' if lang in ('eng', 'en') else 'no'}"]
        elif t["type"] == "subtitles" and str(tid) in sub_keep:
            cmd += ["--default-track-flag", f"{tid}:no"]
    cmd += [
        orig,
        "--track-name",
        f"0:{TRACK_NAME}",
        "--language",
        "0:eng",
        "--default-track-flag",
        "0:yes",
        "--sub-charset",
        "0:UTF-8",
        ass,
    ]
    return cmd, dropped


def verify(orig, out, orig_duration=None):
    """The half-size heuristic (C16) is gone -- it false-positived on compact muxes where
    mkvmerge shrinks the CUES or drops a large embedded .ass. The duration-tolerance check
    below is the real truncation canary: it runs unconditionally on the only path to "ok".

    ``orig_duration`` is the duration the publish gate already measured for ``orig``; passing
    it (or setting the module-local premeasurement in process) avoids a second ffprobe of the
    same file in mux mode."""
    if orig_duration is None:
        orig_duration = _premeasured_orig_duration
    info = identify(out)
    types = {t["type"] for t in info.get("tracks", [])}
    if "video" not in types or "audio" not in types:
        return "missing-av"
    if not has_dubtitles_track(info):
        return "no-dubtitles-track"
    out_s = video_duration(out)
    orig_s = orig_duration if orig_duration is not None else video_duration(orig)
    # An unmeasurable file reads 0.0 (ffprobe missing, timing out or erroring); two zeros are "equal" and used to let a
    # truncated remux replace a full episode. Both measurements must be finite and positive before they are compared.
    if not all(math.isfinite(s) and s > 0 for s in (out_s, orig_s)):
        return "duration-unmeasurable"
    if abs(out_s - orig_s) > DUR_TOL:
        return "duration-mismatch"
    # D2: font-attachment audit -- mkvmerge -J reports attachments as a top-level
    # "attachments" array (sibling of "tracks"), NOT as track entries; .get(..., [])
    # treats a fontless file (key absent) as 0, so equal-zero still returns "ok".
    src_fonts = identify(orig).get("attachments", [])
    out_fonts = info.get("attachments", [])
    if len(src_fonts) != len(out_fonts):
        return "font-count-mismatch"
    for f in out_fonts:
        if f.get("content_type") == "application/octet-stream":
            log(f"  font attachment '{f.get('file_name')}' has generic MIME type — may not be a valid font")
    return "ok"


def held_for_review(stem):
    """Whether this episode is waiting on a human. False for every unlisted show.

    Only `repair_applied` entries hold. A repair the guard REFUSED left the ASR text in
    place -- the safe outcome, and not something a viewer sees that nobody sanctioned. The
    admitted repair is the unchecked one: `accept_repair`'s own docstring states the bar and
    says nothing below it enforces meaning, and `factory -> needle` passes every gate. That
    is the class of change worth stopping a release for.

    A hold is NEVER released by this function on the strength of time. An episode past
    REVIEW_GATE_STALE_DAYS is reported loudly and stays held: auto-releasing unreviewed
    repairs is the exact failure this spec exists to prevent, and an alert that becomes a
    release is worse than no alert, because it reads as supervision."""
    if not REVIEW_GATE_SHOWS:
        return False
    show = show_for(stem)
    if not show:
        # The operator opted IN and we cannot tell which show this is, so the gate silently
        # does not apply: "" never matches a listed name, the episode muxes, and they
        # believe unreviewed repairs are being held while every one of them ships. Silence
        # is the failure here, not the miss.
        d = os.path.dirname(stem)
        if d not in _warned_unresolved:
            _warned_unresolved.add(d)
            log(f"  WARNING: review gate is on but cannot resolve a show for {d} — check GLOSSARY_DIR; NOT gated")
        return False
    _shows_seen.add(show)
    if show not in REVIEW_GATE_SHOWS:
        return False
    pend = [e for e in unresolved.pending(stem) if e.get("stage") == "repair_applied"]
    if not pend:
        return False
    # A line with a stored VERDICT is settled, whatever its queue flag says. resolve() and
    # decisions.record() are independent write paths: the verdict is what stops repair.py
    # re-queueing the line, the flag is only what the --review CLI sets. Trusting the flag
    # alone would hold an episode forever on a line the pipeline already considers decided
    # -- a verdict written by hand, by a future sync, or by a server whose resolve() write
    # failed. Resolved here rather than at the call site so the queue file is only read for
    # episodes that are actually candidates for a hold.
    store, _ = decisions_for(stem)
    pend = unresolved.undecided(pend, store)
    if not pend:
        return False
    # Entries orphaned by a version bump. The queue is NOT in generate.SIDECAR_SUFFIXES, so
    # park_stale_sidecars leaves it across a re-transcription and its rows can describe text
    # the episode no longer contains. Nothing will re-queue those lines, so nothing will ever
    # resolve them, and they would hold the episode forever. Owner's decision 2026-08-27:
    # keep the history -- it is what a human already judged, and the input to the later
    # accept_repair tightening -- and ignore the orphans here.
    #
    # FAILS CLOSED. An unreadable conf.json means we cannot tell an orphan from a live entry,
    # and the alternative to holding is releasing unreviewed repairs. Normalised with
    # decisions.key so a doubled space cannot orphan a live entry.
    # unresolved.live_only answers the same question for the review page, and it fails OPEN
    # where this must fail CLOSED -- so the SET is shared and the direction is not. An
    # unreadable conf.json means an orphan cannot be told from a live entry, and here the
    # cost of guessing wrong is releasing an unreviewed repair.
    conf_path = stem + unresolved.CONF_SUFFIX
    if os.path.exists(out_path(conf_path)) or os.path.exists(conf_path):
        pend = unresolved.live_only(stem, pend)
        if not pend:
            return False
    # Entries carry no timestamp, so the sidecar's mtime is the only staleness signal
    # available -- a deliberate approximation, and it moves whenever repair appends, which
    # makes it "time since the queue last changed" rather than "time since the oldest
    # entry". Good enough to surface a backlog; not a clock anything branches on.
    try:
        age_days = (time.time() - os.path.getmtime(unresolved.path_for(stem))) / 86400.0
    except OSError:
        age_days = 0.0
    if age_days > REVIEW_GATE_STALE_DAYS:
        log(
            f"  STALLED: {os.path.basename(stem)} held for review {age_days:.0f}d "
            f"(> {REVIEW_GATE_STALE_DAYS:g}d), {len(pend)} pending — NOT released; run the review"
        )
    return True


def sub_source(stem):
    """The subtitle sidecar to embed: the merged .ass (mkv w/ signs) else the terminal
    .srt (mp4, dialogue only). None if neither exists yet.

    Looked up where the writers put it first (``out_path``: generate.py, repair.py and dub_signs_merge.py all write
    through ``out_for``, which redirects onto OUTPUT_ROOT). Then the delivered sidecar beside the video (current
    OUTPUT_SUFFIX and the name the stamp recorded) and finally a pre-OUTPUT_ROOT copy left beside the video. With
    OUTPUT_ROOT empty, or a stem outside MEDIA_ROOT, all of these collapse to the plain beside-the-video lookup it
    always was. The returned path is where the file is, which is not necessarily beside the video."""
    paths = [out_path(stem + suff) for suff in (ASS_SUFFIX, SRT_SUFFIX)]
    stamp = read_stamp(stem + STAMP_SUFFIX)
    recorded = recorded_sidecar_path(stem, stamp)
    for path in ([recorded] if recorded else []) + [stem + ASS_SUFFIX, stem + SRT_SUFFIX]:
        if path not in paths:
            paths.append(path)
    for path in paths:
        if os.path.exists(path):
            return path
    return None


def drop_built_subtitles(stem):
    """Remove the assembled subtitle artifacts (and a signs-merge ``.part`` a SIGKILL left) once they are embedded, from where
    the writers put them."""
    for suff in (ASS_SUFFIX, SRT_SUFFIX, ASS_SUFFIX + ".part"):
        try:
            os.remove(out_path(stem + suff))
        except OSError:
            pass


def _move_into_place(src, dest):
    """Atomically put ``src`` at ``dest``. Beside the video that is one ``os.replace``; when ``src`` sits under OUTPUT_ROOT on
    another filesystem it raises EXDEV, so copy to a temp name in dest's directory, replace that onto dest (never a half-written
    dest), then drop the source."""
    try:
        os.replace(src, dest)
        return
    except OSError as e:
        if e.errno != errno.EXDEV:
            raise
    tmp = dest + ".tmp"
    try:
        shutil.copy2(src, tmp)
        try:
            st = os.stat(src)
            os.chown(tmp, st.st_uid, st.st_gid)
        except OSError:
            pass
        os.replace(tmp, dest)
    except OSError:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
    os.remove(src)


def _same_bytes(a, b):
    """True when both files exist and hold identical bytes; False on any difference or I/O error."""
    try:
        if os.path.getsize(a) != os.path.getsize(b):
            return False
        with open(a, "rb") as fa, open(b, "rb") as fb:
            while True:
                ca, cb = fa.read(1 << 20), fb.read(1 << 20)
                if ca != cb:
                    return False
                if not ca:
                    return True
    except OSError:
        return False


def _keep_foreign_subtitle(dest, stamp, video_stat):
    """A file already at the sidecar destination that no stamp of ours accounts for is somebody else's subtitle (a Bazarr or
    Scryer download, another pipeline): move it to <dest>.bak instead of silently overwriting it. One backup slot, replaced
    only by the next foreign file. A file our own earlier sidecar delivery wrote is recognised by its stamp (mode sidecar,
    describing this very video); a stamp that is stale in a version tier still counts, so a re-delivery after a version bump
    leaves no .bak behind. So does a file the stamp NAMES as its delivery (``sidecar``), whatever video it described."""
    if not os.path.exists(dest):
        return
    prev = read_stamp(stamp)
    stem = stamp[: -len(STAMP_SUFFIX)]
    ours = False
    if isinstance(prev, dict) and stamp_mode(prev) == "sidecar":
        if recorded_sidecar_path(stem, prev):
            # the stamp says exactly which file it delivered, and what it was: ours only while it still is that file
            ours = os.path.abspath(dest) in [os.path.abspath(p) for p in delivered_sidecar_paths(stem, prev)]
        else:  # a stamp that names none: fall back to "describes this very video"
            ours = prev.get("size") == video_stat.st_size and prev.get("mtime") == video_stat.st_mtime
    if not ours:
        # A tool that drops the stamp to reopen the episode leaves the delivered copy behind; matching its bytes
        # still proves the file at dest is our own earlier delivery, not somebody else's subtitle.
        ours = _same_bytes(dest, delivered_copy_path(stem))
    if ours:
        return
    try:
        bak = dest + ".bak"  # never replace an existing backup: the first free of .bak, .bak.1, .bak.2, ...
        n = 0
        while os.path.lexists(bak):
            n += 1
            bak = f"{dest}.bak.{n}"
        os.rename(dest, bak)
        log(f"  NOTE: kept the existing {os.path.basename(dest)} as {os.path.basename(bak)}")
    except OSError as e:
        # not overwriting is the whole point: let the delivery fail, and retry next pass
        raise OSError(f"could not keep the existing {os.path.basename(dest)} ({e})") from e


def _drop_backup_if_not_retained(orig):
    """MUX_BACKUP_DAYS=0: the mux has succeeded and been verified, so the backup is deleted at once. Never raises."""
    try:
        if backup_days() != 0:
            return
        if os.path.exists(os.path.splitext(orig)[0] + RECOVERY_SUFFIX):
            log(f"  kept backup {backup_path(orig)}: a mux-recovery marker is pending for it")
            return
        os.remove(backup_path(orig))
        log(f"  backup removed ({os.path.basename(backup_path(orig))}: MUX_BACKUP_DAYS=0)")
    except (OSError, ValueError):
        pass


def _remove_old_deliveries(stem, previous, keep=None):
    """Remove the file(s) a previous sidecar delivery recorded in its stamp, except ``keep``. Failures are logged, not raised:
    the new delivery already stands, and a leftover is harmless to the stamp (it only costs a duplicate subtitle)."""
    for p in delivered_sidecar_paths(stem, previous):
        if keep is not None and os.path.abspath(p) == os.path.abspath(keep):
            continue
        try:
            os.remove(p)
            log(f"  removed the previous sidecar {os.path.basename(p)}")
        except FileNotFoundError:
            pass
        except OSError as e:
            log(f"  WARNING: could not remove the previous sidecar {os.path.basename(p)} ({e})")


def _is_other_file(orig: str, final: str) -> bool:
    """True when ``final`` is a file other than ``orig``, so writing the mux there would destroy it. Anything that
    cannot be proven the same file counts as another one."""
    if os.path.abspath(orig) == os.path.abspath(final) or not os.path.lexists(final):
        return False
    try:
        if _only_case_differs(orig, final):
            # one entry on a case-insensitive share, two on a case-sensitive one (samefile is unreliable on CIFS)
            entries = os.listdir(os.path.dirname(os.path.abspath(orig)))
            return os.path.basename(orig) in entries and os.path.basename(final) in entries
        return not os.path.samefile(orig, final)
    except OSError:
        return True


def _refuse_taken_target(stem: str, orig: str, final: str, apply: bool) -> str:
    log(f"  ERROR: {os.path.basename(final)} already exists and is not {os.path.basename(orig)}: mux refused, both untouched")
    if apply:
        write_stage(stem, "mux", "refused", "target-exists")
    return "refused"


def deliver_sidecar(orig, stem, src, stamp, apply) -> str:
    """OUTPUT_MODE=sidecar: leave the assembled subtitle beside the video and touch no video.

    The artifact is renamed to <stem><OUTPUT_SUFFIX>.<ass|srt> (a no-op at the default suffix, which is the artifact's own
    name), then the stamp is written against the UNTOUCHED video with "mode": "sidecar". The stamp is the only "done" signal,
    so it is written last: a failure before it leaves the artifact where the merge pass finds it and the episode is retried."""
    dest = sidecar_target(stem, src)
    if not apply:
        log(f"  PLAN sidecar {os.path.basename(src)} -> {os.path.basename(dest)} (video untouched)")
        return "plan"
    stages = _stages_ran(stem, src)  # before any rename: it keys off the source suffix
    previous = read_stamp(stamp)  # which file the last sidecar delivery left, for the clean-up below
    renamed = os.path.abspath(dest) != os.path.abspath(src)
    try:
        st = os.stat(orig)
        if renamed:
            _keep_foreign_subtitle(dest, stamp, st)
            try:
                os.chown(src, st.st_uid or MEDIA_UID, st.st_gid or MEDIA_GID)
            except OSError as e:
                log(f"  WARNING: could not set ownership on {os.path.basename(src)} ({e})")
            _move_into_place(src, dest)  # atomic; a copy first when src is under OUTPUT_ROOT on another filesystem
        _store_delivered_copy(stem, dest)
        write_stamp(stamp, orig, stages=stages, mode="sidecar", sidecar=os.path.basename(dest))
        feedback_prompt.note_processed()
        # One English sidecar, never two: what the last delivery left under another name or extension (.ass -> .srt, a changed
        # OUTPUT_SUFFIX) is out of date now.
        _remove_old_deliveries(stem, previous, keep=dest)
        write_stage(stem, "mux", "ok", "sidecar")
        clear_pending(stem)  # AFTER the stamp and stage: a crash between the two leaves a valid stamp that wins over the marker
        log(f"  sidecar kept: {os.path.basename(dest)} (video untouched)")
        return "sidecar"
    except OSError as e:
        if renamed:
            try:
                if os.path.exists(dest) and not os.path.exists(src):
                    _move_into_place(dest, src)
            except OSError:
                pass
        _remove_delivered_copy(stem)
        log(f"  ERROR: sidecar delivery failed ({e}); video untouched, retried next pass")
        try:
            write_stage(stem, "mux", "unwritable", str(e))
        except OSError:
            pass
        return "sidecar-write-failed"


def _copy_file_atomic(src, dest):
    """Byte-exact temp+replace copy, so a crash never leaves a partial restored subtitle."""
    d = os.path.dirname(dest) or "."
    tmp = None
    try:
        fd, tmp = tempfile.mkstemp(dir=d, prefix=os.path.basename(dest) + ".", suffix=".tmp")
        with os.fdopen(fd, "wb") as out, open(src, "rb") as inp:
            shutil.copyfileobj(inp, out)
        os.chmod(tmp, SIDECAR_MODE)
        os.replace(tmp, dest)
        tmp = None
    finally:
        if tmp is not None:
            try:
                os.unlink(tmp)
            except OSError:
                pass


def _store_delivered_copy(stem, dest) -> bool:
    """Keep a byte-exact copy of what the sidecar delivery just shipped, for a later on-request restore.

    On failure the previous copy is removed too: a stale copy must never be restored over a newer delivery."""
    old = {delivered_copy_path(stem), stem + DELIVERED_COPY_SUFFIX}
    try:
        path = delivered_copy_path(stem, create=True)
        old.add(path)
        _copy_file_atomic(dest, path)
        try:
            os.chown(path, MEDIA_UID, MEDIA_GID)
        except OSError:
            pass
        return True
    except OSError as e:
        for p in old:
            try:
                os.remove(p)
            except OSError:
                pass
        log(
            f"  WARNING: could not store the delivered copy of {os.path.basename(stem)} ({e}); "
            "a later delete will rebuild from stored data"
        )
        return False


def _remove_delivered_copy(stem):
    """Drop the shipped-sidecar copy when mux mode finishes (or a sidecar switches away). Never raises."""
    for path in {delivered_copy_path(stem), stem + DELIVERED_COPY_SUFFIX}:
        try:
            os.remove(path)
        except FileNotFoundError:
            pass
        except OSError as e:
            log(f"  WARNING: could not remove the delivered copy of {os.path.basename(stem)} ({e})")


def _stored_repaired_lines(stem):
    """The repaired text the last repair run shipped, from its summary.

    None when no summary file exists; a list of line records when it is readable; ValueError when the file is
    unreadable or corrupt, so a legacy rebuild refuses instead of silently dropping a stored model repair."""
    try:
        with open(repair_summary_path(stem), encoding="utf-8") as f:
            doc = json.load(f)
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as e:
        raise ValueError(f"repair summary unreadable ({e})") from e
    lines = doc.get("repaired_lines") if isinstance(doc, dict) else None
    if not isinstance(lines, list) or not all(isinstance(line, dict) for line in lines):
        raise ValueError("repair summary has no repaired_lines list")
    repaired = doc.get("repaired")
    if isinstance(repaired, int) and not isinstance(repaired, bool) and repaired != len(lines):
        raise ValueError(f"repair summary says repaired={repaired} but records {len(lines)} repaired line(s)")
    return lines


def _revive_stored_copy(stem, stamp):
    """Restore the delivered sidecar bytes from the copy kept at delivery time.

    True when it restored, False when a copy exists but cannot be trusted/restored, None when there is no copy."""
    copy_path = delivered_copy_path(stem)
    if not os.path.exists(copy_path):
        return None
    expected = stamp.get("sidecar_size") if isinstance(stamp, dict) else None
    try:
        copy_size = os.stat(copy_path).st_size
    except OSError as e:
        log(f"  WARNING: cannot re-deliver {os.path.basename(stem)}: stored delivered copy unreadable ({e})")
        return False
    if isinstance(expected, int) and not isinstance(expected, bool) and copy_size != expected:
        log(
            f"  WARNING: cannot re-deliver {os.path.basename(stem)}: stored delivered copy is {copy_size} bytes but the "
            f"stamp recorded {expected}; refusing to deliver different bytes"
        )
        return False
    expected_sha = stamp.get("sidecar_sha256") if isinstance(stamp, dict) else None
    if isinstance(expected_sha, str) and expected_sha:
        h = hashlib.sha256()
        try:
            with open(copy_path, "rb") as f:
                for chunk in iter(lambda: f.read(1 << 20), b""):
                    h.update(chunk)
        except OSError as e:
            log(f"  WARNING: cannot re-deliver {os.path.basename(stem)}: stored delivered copy unreadable ({e})")
            return False
        if h.hexdigest() != expected_sha:
            log(
                f"  WARNING: cannot re-deliver {os.path.basename(stem)}: stored delivered copy does not match the "
                "stamp's recorded bytes; refusing to deliver a stale copy"
            )
            return False
    wanted = os.path.basename(recorded_sidecar_path(stem, stamp) or "")
    ext = ".ass" if wanted.endswith(".ass") else ".srt"
    dest = out_for(stem + ".eng.dubtitles" + ext)
    try:
        _copy_file_atomic(copy_path, dest)
        try:
            os.chown(dest, MEDIA_UID, MEDIA_GID)
        except OSError:
            pass
    except OSError as e:
        log(f"  WARNING: cannot re-deliver {os.path.basename(stem)}: restoring the stored copy failed ({e})")
        return False
    log(f"  restored the missing sidecar of {os.path.basename(stem)} from its stored delivered copy")
    return True


def _rebuild_deleted_sidecar(stem, video, stamp) -> bool:
    """Rebuild the source artifact for a valid sidecar stamp whose delivered file is gone.

    The delivered copy kept at delivery time is restored byte-exact first. For a delivery from before that copy
    existed, the artifact is re-rendered from stored data -- `conf.json`, the repair summary's accepted replacements,
    decision-store removals/human rulings and the video's embedded signs -- and must match the stamp's recorded
    subtitle size or the rebuild is refused with a warning, never shipping raw ASR over what was delivered. Nothing
    here runs repair (a model call) or generate (GPU transcription).
    """
    import card_split
    import reflow

    restored = _revive_stored_copy(stem, stamp)
    if restored is True:
        return True
    if restored is False:
        return False
    wanted = os.path.basename(recorded_sidecar_path(stem, stamp) or "")
    is_ass = wanted.endswith(".ass")
    try:
        repairs = _stored_repaired_lines(stem)
    except ValueError as e:
        log(f"  WARNING: cannot re-deliver {os.path.basename(stem)}: {e}")
        return False
    if repairs is None:
        log(
            f"  WARNING: cannot re-deliver {os.path.basename(stem)}: repair summary is missing; refusing a size-only "
            "rebuild that could drop a stored repair"
        )
        return False
    if os.environ.get("DECISIONS_APPLY", "1") in ("", "0"):
        log(
            f"  WARNING: cannot re-deliver {os.path.basename(stem)}: DECISIONS_APPLY is off, so stored human "
            "corrections cannot be applied; refusing to ship text that may lack them"
        )
        return False
    conf_path = out_path(stem + ".dubtitles.conf.json")
    try:
        with open(conf_path, encoding="utf-8") as f:
            cards = json.load(f)
    except (OSError, ValueError) as e:
        log(f"  WARNING: cannot re-deliver {os.path.basename(stem)}: no readable {os.path.basename(conf_path)} ({e})")
        return False
    if not isinstance(cards, list) or not cards:
        log(f"  WARNING: cannot re-deliver {os.path.basename(stem)}: {os.path.basename(conf_path)} holds no cards")
        return False
    problem = decisions.card_start_problem(cards)
    if problem:
        log(f"  WARNING: cannot re-deliver {os.path.basename(stem)}: {problem}")
        return False
    try:
        store, _ = decisions.decisions_for(video)
        removed, _ = decisions.match_removals_to_cards(decisions.removals_for(store, stem), cards)
    except Exception as e:  # noqa: BLE001 - cannot prove what was shipped without the decision store
        log(f"  WARNING: cannot re-deliver {os.path.basename(stem)}: decision store unreadable ({e})")
        return False
    decisions_apply = True
    queued = unresolved.items(stem)
    words_doc = read_words(stem)
    srt_out = out_for(stem + ".eng.dubtitles.srt")

    def cleanup(*paths):
        for path in set(paths):
            try:
                os.remove(path)
            except OSError:
                pass

    def render(f):
        written = 0
        repair_index = 0
        for index, card in enumerate(cards):
            if index in removed or not isinstance(card, dict):
                continue
            start, end, orig_text = card.get("start"), card.get("end"), card.get("text")
            if not isinstance(start, (int, float)) or not isinstance(end, (int, float)) or not isinstance(orig_text, str):
                continue
            text = orig_text
            changed = False
            had_summary = False
            allow_over_cps = False
            if (
                repair_index < len(repairs)
                and isinstance(repairs[repair_index].get("orig"), str)
                and repairs[repair_index]["orig"] == orig_text
            ):
                replacement = repairs[repair_index].get("repaired")
                if isinstance(replacement, str) and replacement:
                    text = replacement
                    changed = True
                    had_summary = True
                repair_index += 1
            if decisions_apply:
                try:
                    resolved = decisions.ruling_for(
                        store,
                        orig_text,
                        episode=stem,
                        line_start=start,
                        line_end=end,
                        queue=queued,
                        source_start=decisions.card_source_times(card)[0],
                    )
                except Exception as e:  # noqa: BLE001 - refuse rather than guess a human wording
                    log(f"  WARNING: cannot re-deliver {os.path.basename(stem)}: decision lookup failed ({e})")
                    raise ValueError("decision lookup failed") from e
                if resolved is not None:
                    verdict = resolved.get("verdict")
                    human_text = resolved.get("text")
                    if resolved.get("resolved") and verdict in ("correct", "force", "accept") and str(human_text or "").strip():
                        text = str(human_text)
                        changed = True
                        allow_over_cps = verdict in ("correct", "force")
                    elif resolved.get("resolved") and verdict == "reject":
                        text = orig_text
                        changed = False
                        allow_over_cps = False
                    else:
                        text = orig_text
                        changed = False
                        allow_over_cps = False
                elif not had_summary:
                    rescue = decisions.corrected_text(store, orig_text) or decisions.forced_text(store, orig_text)
                    if rescue:
                        text = rescue
                        changed = True
                        allow_over_cps = True
            dur = max(0.0, float(end) - float(start))
            pieces = [(start, end, text)]
            if changed and reflow.layout_faults(reflow.wrap_balance(text), dur, check_cps=False):
                # A human's stored correction may have been split across two cards; re-derive the same deterministic split.
                words = card_split.card_words(words_doc, start, end)
                split = card_split.find_legal_split(text, start, end, words, allow_over_cps=allow_over_cps)
                if split is not None:
                    pieces = [(p["start"], p["end"], p["text"]) for p in split]
            for a, b, t in pieces:
                written += 1
                f.write(f"{written}\n{ts_srt(a)} --> {ts_srt(b)}\n{reflow.wrap_balance(t)}\n\n")
        if written == 0:
            raise ValueError("no cards to render")

    try:
        atomic_write(srt_out, render)
        try:
            os.chown(srt_out, MEDIA_UID, MEDIA_GID)
        except OSError:
            pass
    except (OSError, ValueError) as e:
        cleanup(srt_out)
        log(f"  WARNING: cannot rebuild the subtitle of {os.path.basename(stem)} ({e})")
        return False
    ass_out = out_for(stem + ".eng.dubtitles.ass")
    if is_ass:
        # The delivered file had signs; rebuild them deterministically from the video's embedded fansub tracks.
        try:
            import dub_signs_merge
        except Exception as e:  # noqa: BLE001
            cleanup(srt_out, ass_out, ass_out + ".part")
            log(f"  WARNING: cannot re-deliver {os.path.basename(stem)}: signs stage unavailable ({e})")
            return False
        part = ass_out + ".part"
        try:
            res, _signs, dub = dub_signs_merge.build(video, srt_out, part)
        except Exception as e:  # noqa: BLE001
            res, dub = "build-error", 0
            log(f"  signs rebuild error for {os.path.basename(stem)}: {e}")
        if res == "ok" and dub > 0:
            try:
                os.replace(part, ass_out)
                try:
                    os.chown(ass_out, MEDIA_UID, MEDIA_GID)
                except OSError:
                    pass
                try:
                    os.remove(srt_out)
                except OSError:
                    pass
                write_stage(stem, "signs", "ok")
            except OSError as e:
                cleanup(part, srt_out, ass_out)
                log(f"  WARNING: could not install rebuilt signs for {os.path.basename(stem)} ({e})")
                return False
        elif res == "no-signs":
            cleanup(part, srt_out, ass_out)
            write_stage(stem, "signs", "ok", "no-signs")
            log(f"  WARNING: cannot re-deliver {os.path.basename(stem)}: signs rebuild found no signs for the .ass delivery")
            return False
        else:
            cleanup(part, srt_out, ass_out)
            write_stage(stem, "signs", "build-error", res if res != "ok" else "empty-dub-track")
            log(f"  WARNING: could not rebuild signs for {os.path.basename(stem)} ({res})")
            return False
    final_path = ass_out if is_ass else srt_out
    expected = stamp.get("sidecar_size") if isinstance(stamp, dict) else None
    try:
        actual = os.stat(final_path).st_size
    except OSError:
        actual = None
    if not isinstance(expected, int) or isinstance(expected, bool) or actual != expected:
        cleanup(srt_out, ass_out, ass_out + ".part")
        log(
            f"  WARNING: cannot re-deliver {os.path.basename(stem)}: the rebuilt subtitle is {actual} bytes but the stamp "
            f"recorded {expected}; refusing to deliver a different subtitle"
        )
        return False
    log(f"  rebuilt the missing sidecar of {os.path.basename(stem)} from stored data")
    return True


def _redeliver_candidates(stem, stamp) -> set:
    src = {out_for(stem + SRT_SUFFIX), out_for(stem + ASS_SUFFIX)}
    out = set(src) | {p + ".part" for p in src}
    recorded = recorded_sidecar_path(stem, stamp)
    if recorded:
        out.add(recorded)
    out.add(sidecar_target(stem, stem + SRT_SUFFIX))
    out.add(sidecar_target(stem, stem + ASS_SUFFIX))
    return out


def redeliver_deleted_sidecar(stem, apply=True) -> str:
    """Make an episode's deleted delivered sidecar again, on request only.

    Nothing in a merge pass calls this. It rebuilds the source artifact only from stored data (the byte-exact
    delivered copy, else conf.json with the repair summary and every stored human decision), never runs repair or
    generate (no model call, no transcription), and leaves no new file beside the video when delivery fails."""
    video = find_video(stem)
    if video is None:
        return "no-video"
    try:
        mode = output_mode()
    except ValueError as e:
        log(f"  WARNING: cannot re-deliver {os.path.basename(stem)}: {e}")
        return "gate-error"
    if mode != "sidecar":
        return "mux-mode"
    stamp = read_stamp(stem + STAMP_SUFFIX)
    if not stamp_valid(stamp, video) or missing_delivered_sidecar(stem, stamp) is None:
        return "not-missing"
    if os.path.exists(stem + RECOVERY_SUFFIX):
        log(f"  WARNING: {os.path.basename(video)}: recovery pending — not re-delivering")
        return "recovery-pending"
    if not apply:
        log(f"  PLAN re-deliver the deleted sidecar of {os.path.basename(stem)} from stored data")
        return "plan"
    candidates = _redeliver_candidates(stem, stamp)
    before = {p for p in candidates if os.path.exists(p)}
    copy_path = delivered_copy_path(stem)
    copy_before = os.path.exists(copy_path)

    def drop_new_files():
        for p in candidates:
            if p not in before and os.path.exists(p):
                try:
                    os.remove(p)
                except OSError:
                    pass
        if not copy_before and os.path.exists(copy_path):
            try:
                os.remove(copy_path)
            except OSError:
                pass

    try:
        result = process(video, apply=True, redeliver=True)
    except Exception:
        drop_new_files()
        raise
    if result != "sidecar":
        drop_new_files()
    return result


def _free_bytes(path):
    try:
        s = os.statvfs(os.path.dirname(path) or ".")
        return s.f_bavail * s.f_frsize
    except OSError:
        return float("inf")


class FinalizeCopyError(OSError):
    """The cross-device copy in _finalize STARTED and failed: it overwrites dst in place,
    so dst may be partial and tmp may be the only complete copy. Any other _finalize
    failure happens before dst is touched."""


def _finalize(tmp, dst, keep=None, marker=None):
    """Move tmp -> dst atomically; fall back to a cross-branch copy on mergerfs EXDEV.

    The copy must never write INTO dst's inode: the mux backup is a hardlink to it, so an in-place copy would put the muxed
    bytes in the backup too. dst is unlinked first (its inode lives on in the backup) and the copy creates a new one. If the
    copy fails, ``keep`` (the backup) is linked back into place, so dst is the original again, and tmp still holds the only
    complete new copy (FinalizeCopyError, as before).

    ``marker`` (the episode's mux-recovery marker) is written BEFORE dst is unlinked for the cross-device copy, and removed
    only once the copy has succeeded and its size matches tmp's. That is the one window in which the backup is the only
    original (dst gone or partial), and a marker-held backup is never deleted, so a SIGKILL anywhere in it leaves marker +
    backup + tmp for a human. If the marker cannot be written, dst is not touched."""
    try:
        os.replace(tmp, dst)
    except OSError as e:
        if getattr(e, "errno", None) == errno.EXDEV:
            if marker:
                try:
                    with open(marker, "w") as f:
                        json.dump(
                            {"kept": tmp + ".recovered", "fallback": tmp, "at": time.time(), "why": "cross-device copy started"},
                            f,
                        )
                except OSError as me:
                    # Not refused: that would change what a failed marker write does today (tests/test_mux.py pins it). The
                    # failure path in process() reports it again, and says what the next sweep will do.
                    log(f"  WARNING: could not write the recovery marker {marker} before the copy ({me}); copying without it")
                    marker = None
            try:
                want = os.path.getsize(tmp)
                if os.path.lexists(dst):
                    os.unlink(dst)
                shutil.move(tmp, dst)
                if os.path.getsize(dst) != want:
                    raise OSError(f"copied {os.path.getsize(dst)} of {want} bytes")
            except OSError as ce:
                restored = False
                try:
                    if os.path.lexists(dst):
                        os.unlink(dst)  # a partial copy, in a new inode
                    if keep and os.path.exists(keep):
                        os.link(keep, dst)
                        restored = True
                except OSError:
                    pass
                log(
                    f"  finalize copy failed ({ce}); "
                    + ("the original is back in place" if restored else "the original may be missing")
                )
                raise FinalizeCopyError(str(ce)) from ce
            if marker:
                try:
                    os.remove(marker)  # copied and verified: the window is closed
                except OSError as me:
                    log(f"  WARNING: copied and verified, but removing {marker} failed ({me}); delete it by hand")
        else:
            raise


# Written when a failed cross-device copy may have damaged the episode (see process());
# while it exists mux refuses to touch that episode. A human resolves it.
RECOVERY_SUFFIX = ".dubtitles.mux-recovery"


def temp_path(stem: str) -> str:
    """Generate a unique per-run temp path in the same directory as stem.

    Includes process id and random token to prevent collision across concurrent writers,
    ending with .muxtmp.mkv to match existing sweeps and recovery logic.
    """
    return f"{stem}.{os.getpid()}.{secrets.token_hex(4)}.muxtmp.mkv"


def _only_case_differs(a: str, b: str) -> bool:
    """True when two paths name entries in the same directory whose basenames differ only by case."""
    da, db = os.path.dirname(os.path.abspath(a)), os.path.dirname(os.path.abspath(b))
    ba, bb = os.path.basename(a), os.path.basename(b)
    return da == db and ba != bb and ba.casefold() == bb.casefold()


def _source_unchanged(orig: str, st: os.stat_result) -> bool:
    """True if orig exists with identical size and mtime within 1 second.

    Compares size and mtime only; inode and device are dropped because they are unstable
    on CIFS/NFS/mergerfs mounts. Network mounts also introduce timestamp jitter, so mtime
    is compared within a 1-second tolerance. A same-size same-mtime replacement is an
    accepted blind spot to avoid false refusals on network storage.
    """
    try:
        curr = os.stat(orig)
    except OSError:
        return False
    return curr.st_size == st.st_size and abs(curr.st_mtime - st.st_mtime) <= 1.0


def cleanup_old_temps(stem: str, now: float | None = None) -> None:
    """Delete leftover temp files for this stem older than 6 hours without a recovery marker.

    Matches <stem>.<pid>.<hex>.muxtmp.mkv. No PID liveness check is performed as container
    isolation and NFS make remote/recycled PIDs unreliable.
    """
    marker = stem + RECOVERY_SUFFIX
    if os.path.exists(marker):
        return
    dirname = os.path.dirname(stem) or "."
    base = os.path.basename(stem)
    pattern = re.compile(r"^" + re.escape(base) + r"\.\d+\.[0-9a-fA-F]+\.muxtmp\.mkv$")
    current_time = time.time() if now is None else now
    try:
        entries = os.listdir(dirname)
    except OSError:
        return
    for name in entries:
        if pattern.match(name):
            full_path = os.path.join(dirname, name)
            try:
                st = os.stat(full_path)
                if (current_time - st.st_mtime) > 6 * 3600:
                    os.remove(full_path)
            except OSError:
                pass


def process(orig, apply, redeliver=False):
    global _premeasured_orig_duration
    stem, ext = os.path.splitext(orig)
    marker = stem + RECOVERY_SUFFIX
    if os.path.exists(marker):
        # Checked before everything, even a valid stamp: the marker means the episode file
        # may be damaged and `.muxtmp.mkv(.recovered)` may be the only complete copy.
        # Touch nothing; keep the stage crashed so every pass reports INCOMPLETE.
        log(f"  WARNING: {os.path.basename(orig)}: recovery pending, see {marker} — not touching it")
        if apply:
            try:
                write_stage(stem, "mux", "crashed", "recovery-pending")
            except OSError:
                pass
        return "recovery-pending"
    if apply:
        cleanup_old_temps(stem)
    stamp = stem + STAMP_SUFFIX
    mode = output_mode()
    previous_stamp = read_stamp(stamp)
    missing_sidecar = (
        redeliver
        and mode == "sidecar"
        and stamp_valid(previous_stamp, orig)
        and missing_delivered_sidecar(stem, previous_stamp) is not None
    )
    if missing_sidecar:
        if not apply:
            log(f"  PLAN re-deliver the deleted sidecar of {os.path.basename(stem)} from stored data")
            return "plan"
        if not _rebuild_deleted_sidecar(stem, orig, previous_stamp):
            return "no-stored-subtitle"
    src = sub_source(stem)
    if src is None:
        return "no-sub"
    if src.endswith(SRT_SUFFIX):
        # sub_source() falls back from .ass to .srt with no way to tell "no
        # signs ever existed" from "the signs build just failed" -- a failed
        # signs stage must never let the demoted dialogue-only .srt get
        # stamped as done, or a transient signs regression looks identical to
        # a genuinely signs-free episode forever after.
        signs_outcome = read_stages(stem).get("signs", {}).get("outcome")
        # "no-video"/"no-reference" are pass-like for merge_pass.sh's global
        # failed_stage() (repair legitimately has nothing to do yet), but the
        # signs stage only ever returns "no-video" when find_video() failed
        # DURING an attempted signs build -- that IS the regression S-8 guards
        # against, so only a bare "ok" (or no record at all, meaning signs
        # never ran) counts as safe to fall back to the dialogue-only .srt.
        if signs_outcome not in (None, "ok"):
            write_stage(stem, "mux", "build-error", "signs-regression-refused")
            return "signs-regression-refused"
    if not missing_sidecar and stamp_valid(previous_stamp, orig):
        clear_pending(stem)  # a valid stamp always wins over any leftover marker
        return "already-muxed" if mode == "mux" else "already-sidecar"  # stat-only, version-aware stamp is the ONLY guard
    final = stem + ".mkv"  # every episode ends as an mkv
    # Before delivery_state: it resolves the stem to that other .mkv, so its marker or stamp would let this mux through.
    if mode == "mux" and _is_other_file(orig, final):
        return _refuse_taken_target(stem, orig, final, apply)
    # AFTER the stamp check, not before it (the plan sketched the reverse). An episode that
    # already shipped cannot be held back -- reporting a hold for it would inflate the
    # backlog count with episodes no review can affect, and hide "already-muxed" behind a
    # status the operator is meant to act on.
    if delivery_state(stem) == "awaiting-regeneration":
        # What is beside the video is old output with neither a valid stamp nor a pending marker for this exact video.
        # generate.py replaces it. Delivering it now would stamp last version's subtitle (or one built for the OLD video)
        # as current. See common.delivery_state.
        reason = delivery_hold_reason(stem)
        detail = f": {reason}" if reason else ""
        log(f"  {os.path.basename(orig)}: awaiting regeneration (the subtitle beside it is not proven fresh{detail})")
        return "awaiting-regeneration"
    if held_for_review(stem):
        return "held-for-review"
    gate_mode = publish_gate.mode()
    gate_duration = None
    if gate_mode != "off":
        held = publish_gate.refusal_record(stem, src, gate_mode) if gate_mode == "enforce" else None
        if held:
            log(f"  publish gate: refusal holds for {os.path.basename(stem)} (subtitle and settings unchanged)")
            if apply:
                try:
                    write_stage(stem, "mux", "refused", "publish-gate: " + "; ".join(held.get("fails") or ["refused"]))
                except OSError:
                    pass
            return "publish-gate-refused"
        gate_fails, gate_info = [], {}
        try:
            if mode == "sidecar":
                gate_duration = stored_duration(stem)
                if gate_duration is None:
                    log(f"  publish gate: no stored audio duration for {os.path.basename(stem)}, coverage and density unchecked")
            else:
                try:
                    gate_duration = video_duration(orig)
                except Exception as e:  # noqa: BLE001 - an unmeasurable video skips the duration-gated checks, never the delivery
                    log(f"  publish gate: duration unmeasurable ({e}), coverage and density unchecked")
                    gate_duration = None
            gate_fails, gate_info = publish_gate.evaluate_path(src, stem, duration=gate_duration)
        except Exception as e:  # noqa: BLE001 - a gate error must not block delivery in report mode
            error = f"{type(e).__name__}: {e}"
            gate_fails = [f"gate-error: {error}"]
            gate_info = {"cues": 0, "duration": gate_duration, "song_spans": [], "finding": "gate-error", "error": error}
            log(f"  publish gate: gate-error {os.path.basename(stem)} — {error}")
        try:
            publish_gate.audit(stem, gate_mode, gate_fails, gate_info, write_record=apply, artifact=src)
        except Exception as e:  # noqa: BLE001 - recording must not crash the episode either
            error = f"{type(e).__name__}: {e}"
            log(f"  publish gate: could not record {os.path.basename(stem)} — gate-error: {error}")
            if apply and gate_mode == "enforce":
                try:
                    write_stage(stem, "mux", "refused", f"publish-gate: gate-error: {error}")
                except OSError:
                    pass
                return "publish-gate-refused"
        if apply and gate_fails and gate_mode == "enforce":
            write_stage(stem, "mux", "refused", "publish-gate: " + "; ".join(gate_fails))
            return "publish-gate-refused"
    if mode == "sidecar":
        return deliver_sidecar(orig, stem, src, stamp, apply)
    if not has_room(_free_bytes(orig), os.path.getsize(orig)):
        log("  skip (low disk):", os.path.basename(orig))
        return "skip-no-room"
    out = temp_path(stem)
    cmd, dropped = build_cmd(identify(orig), orig, src, out)
    if not apply:
        log(f"  PLAN mux {os.path.basename(orig)} ({ext}->mkv)  drop-tracks={dropped}")
        return "plan"
    stamped = False
    try:
        st = os.stat(orig)
        subprocess.run(cmd, capture_output=True, stdin=subprocess.DEVNULL, timeout=1800, check=False)
        _premeasured_orig_duration = gate_duration
        try:
            res = verify(orig, out)
        finally:
            _premeasured_orig_duration = None
        if res != "ok":
            if os.path.exists(out):
                os.remove(out)
            write_stage(stem, "mux", "build-error", f"verify:{res}")
            return "verify-" + res
        if not _source_unchanged(orig, st):
            if os.path.exists(out):
                try:
                    os.remove(out)
                except OSError:
                    pass
            if stamp_valid(read_stamp(stamp), orig):
                return "already-muxed"
            log(f"  ERROR: {os.path.basename(orig)} changed during mux — aborting replace")
            write_stage(stem, "mux", "refused", "source-changed")
            return "refused"
        os.chown(out, st.st_uid or MEDIA_UID, st.st_gid or MEDIA_GID)
        try:
            # Stamp BEFORE the rename, from the temp file: write_stamp stats the path it
            # is given, and os.replace / the EXDEV shutil.move fallback preserve size and
            # mtime (all _stamp_matches_file compares), so the stamp matches `final` once
            # `out` lands there. For an .mkv source final == orig, so a stamp failure AFTER
            # the rename would leave no copy to roll back to; failing before it leaves the
            # original untouched. If _finalize fails, the handler below removes this stamp
            # (existence-only readers must not see "done") and keeps `out`.
            previous = read_stamp(stamp)  # a sidecar delivery's file is removed below: the embedded track replaces it
            write_stamp(stamp, out, stages=_stages_ran(stem, src), mode="mux")
            stamped = True
            feedback_prompt.note_processed()
        except OSError as e:
            # The stamp is the ONLY record that a file is done (the ffprobe backstop is
            # gone), so don't install an unstamped mkv: that would re-mux every sweep.
            # Drop the temp output; orig is untouched and the next sweep retries cleanly.
            try:
                os.remove(out)
            except OSError:
                pass
            log(
                f"  ERROR: muxed OK but stamp write FAILED ({e}) — {os.path.basename(orig)} "
                f"left untouched and will be re-muxed next sweep until the stamp can be written"
            )
            write_stage(stem, "mux", "unwritable", str(e))
            return "stamp-write-failed"
        if not _source_unchanged(orig, st):
            if stamped and not stamp_valid(read_stamp(stamp), orig):
                try:
                    os.remove(stamp)
                except OSError:
                    pass
            if os.path.exists(out):
                try:
                    os.remove(out)
                except OSError:
                    pass
            if stamp_valid(read_stamp(stamp), orig):
                return "already-muxed"
            log(f"  ERROR: {os.path.basename(orig)} changed during mux — aborting replace")
            write_stage(stem, "mux", "refused", "source-changed")
            return "refused"
        if _is_other_file(orig, final):  # it can arrive while mkvmerge runs
            for path in (stamp, out):
                try:
                    os.remove(path)
                except OSError:
                    pass
            stamped = False
            return _refuse_taken_target(stem, orig, final, apply)
        # The original's bytes survive the replace. Right before it, so a mux that fails earlier leaves no backup behind. If
        # neither a link nor a copy is possible the mux is refused: opt-in mux must not be the only copy of the episode.
        # MUX_BACKUP_MIN_FREE_PCT: make room first if the filesystem is below the floor, oldest backups first, never this
        # video's own current slot
        enforce_free_space_floor(floor_roots(), protect=[backup_path(orig)])
        if make_backup(orig) is None:
            if stamped and not stamp_valid(read_stamp(stamp), orig):
                try:
                    os.remove(stamp)
                except OSError:
                    pass
            if os.path.exists(out):
                try:
                    os.remove(out)
                except OSError:
                    pass
            log(f"  ERROR: could not back up {os.path.basename(orig)} — mux refused, the original is untouched")
            write_stage(stem, "mux", "refused", "backup-failed")
            return "refused"
        _finalize(out, final, keep=backup_path(orig), marker=marker)  # write the muxed mkv
        stamped = False  # renamed: the stamp is now valid, keep it whatever follows
        # Our own rewrite changed the video's size/mtime: the words cached from the pre-mux file must follow it, or the
        # next TEXT_VERSION bump sends every muxed episode back to the GPU. Only after a completed rename; a failed or
        # refused mux leaves the original and its words identity untouched.
        adopt_words_video_identity(stem, st.st_size, st.st_mtime, final)
        clear_pending(stem)  # AFTER the stamp/finalize: a crash before this leaves a valid stamp that wins over the marker
        # The stamp is written: the episode IS done. Cleanup failures from here on must not
        # reach the crashed path below — the next sweep returns already-muxed at the stamp
        # check before any write_stage, so a crashed record would never be cleared.
        try:
            if os.path.abspath(orig) != os.path.abspath(final) and os.path.exists(orig):
                try:
                    same = os.path.samefile(orig, final)
                except FileNotFoundError as e:
                    same = True  # final could not be compared (for example vanished): never unlink orig unproven
                    log(
                        f"  WARNING: muxed and stamped, but comparing {os.path.basename(orig)} with "
                        f"{os.path.basename(final)} failed ({e}); keeping {os.path.basename(orig)}"
                    )
                except OSError as e:
                    same = True  # cannot prove they differ: never risk deleting the freshly muxed video
                    log(
                        f"  WARNING: muxed and stamped, but comparing {os.path.basename(orig)} with "
                        f"{os.path.basename(final)} failed ({e}); keeping {os.path.basename(orig)}"
                    )
                if not same and _only_case_differs(orig, final):
                    # CIFS with noserverino invents inode numbers, so samefile can return False for one
                    # case-insensitive directory entry. Only a listing that shows both spellings as
                    # separate entries proves removing orig cannot delete the freshly muxed final.
                    dirname = os.path.dirname(os.path.abspath(orig))
                    try:
                        entries = os.listdir(dirname)
                    except OSError as e:
                        same = True
                        log(
                            f"  WARNING: muxed and stamped, but could not list {dirname} to tell "
                            f"{os.path.basename(orig)} from {os.path.basename(final)} ({e}); keeping {os.path.basename(orig)}"
                        )
                    else:
                        if os.path.basename(orig) not in entries or os.path.basename(final) not in entries:
                            same = True
                            log(
                                f"  WARNING: muxed and stamped, but {os.path.basename(orig)} and "
                                f"{os.path.basename(final)} are one directory entry; keeping {os.path.basename(orig)}"
                            )
                if not same:
                    try:
                        os.remove(orig)  # mp4->mkv: drop the OLD library link (partner survives)
                    except OSError as e:
                        log(f"  WARNING: muxed and stamped, but removing {os.path.basename(orig)} failed ({e})")
            # ASS_SUFFIX + ".part": left by a SIGKILL during dub_signs_merge's install
            _remove_old_deliveries(stem, previous)
            _drop_backup_if_not_retained(orig)
            drop_built_subtitles(stem)
            _remove_delivered_copy(stem)
            with open(stem + ".dubtitles.mux.log", "w") as f:
                f.write(f"muxed {os.path.basename(orig)} -> mkv; eng audio + Dubtitles default\n")
                f.write("dropped non-keep tracks: " + ", ".join(dropped) + "\n")
        except OSError as e:
            log(f"  WARNING: muxed and stamped, but post-stamp cleanup failed ({e})")
        log(f"  muxed ({ext}->mkv); dropped {len(dropped)} foreign track(s)")
        write_stage(stem, "mux", "ok")
        return "muxed"
    except Exception as e:
        if stamped:
            # written by THIS run for a rename that did not complete: not "done"
            try:
                os.remove(stamp)
            except OSError:
                pass
        if isinstance(e, FinalizeCopyError) and os.path.exists(out):
            # a failed cross-device copy overwrites final (== orig for an .mkv) in place,
            # so `out` may now be the only complete copy: keep it
            # Marker FIRST (it must exist even if we die before the rename), naming both
            # places the copy may end up. While it exists process() refuses this episode.
            kept = out + ".recovered"
            try:
                with open(marker, "w") as f:
                    json.dump({"kept": kept, "fallback": out, "at": time.time(), "why": "finalize failed"}, f)
            except OSError as me:
                log(
                    f"  ERROR: could not write recovery marker {marker} ({me}) — "
                    "the next sweep will re-mux from a possibly damaged original and overwrite it"
                )
            # Move it aside: the next sweep rebuilds `out`, and cleanup_old_temps() deletes
            # orphan *.muxtmp.mkv. ".recovered" is not an .mkv, so neither mux's walk, Plex
            # nor that cleanup will touch it.
            try:
                os.replace(out, kept)
            except OSError:
                kept = out
            damaged = (
                f"the partial new {os.path.basename(final)} may be damaged and the original {os.path.basename(orig)} is intact"
                if os.path.abspath(orig) != os.path.abspath(final)
                else "the original may be damaged"
            )
            log(
                f"  WARNING: finalize failed; {kept} holds the only complete copy of the "
                f"muxed episode and {damaged}. To resolve: confirm {kept} "
                f"plays, move it over {final}, then delete {marker}"
            )
        elif os.path.exists(out):
            os.remove(out)
        log("  mux error:", e)
        write_stage(stem, "mux", "crashed", "mux-exception")
        return "error"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    ap.add_argument(
        "--prune-backups",
        action="store_true",
        help=f"delete .*{BACKUP_SUFFIX} files older than MUX_BACKUP_DAYS, and the oldest while below MUX_BACKUP_MIN_FREE_PCT "
        "free, under the given paths (or MUX_ROOTS), then exit",
    )
    ap.add_argument("paths", nargs="*", help="explicit video paths; else walk MUX_ROOTS")
    a = ap.parse_args(argv)
    if a.prune_backups:
        try:
            line = backup_settings_line()
        except ValueError as e:
            log(f"FATAL: {e} — nothing pruned, nothing delivered")
            return EXIT_BAD_BACKUP_SETTING
        log(line)
        roots = [r for r in (a.paths or ROOTS) if os.path.isdir(r)]
        n = prune_backups(roots)
        f = enforce_free_space_floor(roots, report=True)
        log(
            f"pruned {n} backup(s) older than {backup_days()} days and {f} below the free-space floor, under {len(roots)} root(s)"
        )
        return 0
    try:
        mode, suffix = output_mode(), output_suffix()
    except ValueError as e:
        # before the walk, not per episode: a bad setting is a configuration error, and the fallback would be mux
        log(f"FATAL: {e} — nothing delivered, nothing stamped")
        return 2
    try:
        backup_days(), backup_min_free_pct()
    except ValueError as e:
        log(f"FATAL: {e} — nothing delivered, nothing stamped")
        return EXIT_BAD_BACKUP_SETTING
    try:
        publish_gate.validate_config()
    except ValueError as e:
        log(f"FATAL: {e} — nothing delivered, nothing stamped")
        return 2
    log(f"OUTPUT_MODE={mode}" + (f" OUTPUT_SUFFIX={suffix}" if mode == "sidecar" else ""))
    if a.apply and mode == "mux" and os.geteuid() != 0:
        log("WARNING: not root — atomic replace may fail (mergerfs perms).")
    vids = list(a.paths)
    if not vids:
        for root in ROOTS:
            if not os.path.isdir(root):
                continue
            for dp, _, files in os.walk(root):
                vids += [os.path.join(dp, f) for f in files if f.lower().endswith((".mkv", ".mp4", ".m4v"))]
    counts = {}
    for v in vids:
        res = process(v, a.apply)
        counts[res] = counts.get(res, 0) + 1
        if res not in ("no-sub", "already-muxed", "already-sidecar", "awaiting-regeneration"):
            log(f"{res}: {os.path.basename(v)}")
    # A listed name that matched nothing is almost always the display name where the
    # DIRECTORY BASENAME was wanted ("Cowboy Bebop" vs "Cowboy Bebop (1998) {tvdb-76885}").
    # show_for returns a non-empty string in that case, so the unresolved-show warning above
    # never fires: the gate is simply off, and silence is indistinguishable from success.
    for name in REVIEW_GATE_SHOWS:
        if name not in _shows_seen:
            log(
                f"  WARNING: REVIEW_GATE_SHOWS entry {name!r} never matched a show this sweep — "
                f"it must be the show's DIRECTORY name. Saw: {sorted(_shows_seen) or 'none'}"
            )
    log("SUMMARY", counts)
    return 0


if __name__ == "__main__":
    sys.exit(main())
