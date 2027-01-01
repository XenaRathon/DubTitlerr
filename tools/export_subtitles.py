#!/usr/bin/env python3
"""Export completed-dubtitle subtitles for the "unreviewed, subject to improve" public drop.

export_reviewed.py's manifest gates on decision 11 (every queued line has a human verdict).
Measured 2026-08-31 against the real library: 255 One Pace episodes carry a review queue,
7,222 queued lines have no verdict, and ZERO episodes qualify -- Season 31, the set believed
reviewed, does not either (docs/superpowers/specs/2026-08-31-public-beta-design.md,
Workstream C). Shipping under that gate means shipping nothing.

This tool gates on completion instead: a valid `.dubtitles.done` stamp (common.stamp_valid)
that matches the episode's current video is the same claim mux.py itself relies on to skip
a re-mux -- "this episode's dubtitle track is the one actually in the file". Every episode
that passes is exported with a checked-lines record (`review_record`), and its manifest
status comes from that record: `"partially_reviewed"` when a published line reads what a human
verdict says it should, `"unreviewed"` otherwise, `"reviewed"` only for a declared record. A
status is never lowered and an export that would lose human review keeps the published files.
A file the submission job published (`origin: "contributed"`) gives way only to an export with
more human-checked, corrected or removed lines, and an episode on the repository's `blocklist.json` is
never published.
Nothing here marks an episode `"reviewed"`, because unflagged lines may still need fixes.
The repository README says so up front. Decision 11 is untouched; export_reviewed.py's
stricter manifest remains the tool for a future reviewed release.

Per episode: the merged `.ass` and the dialogue-only `.srt` derived from it, never from
`.dubtitles.conf.json`, which holds the pre-repair text (#475). The `.ass` is stored compressed as
`.ass.xz` (stdlib lzma, deterministic, so the repository stays under GitHub's size limits); the
`.srt` stays readable plain text. The stamp's recorded delivery mode picks the
source, never the publisher's own `OUTPUT_MODE`: a `mux` stamp is read from the muxed
video's own "Dubtitles"-titled subtitle stream (the track mux.py wrote INTO the file); a
`sidecar` stamp is read from the delivered sidecar the stamp owns by name, size and mtime
(a delivered `.ass` also yields the dialogue `.srt`; a delivered
`.srt` is published as the `.srt` alone). The sidecar is opened without following symlinks
and the open file must still match the stamp's recorded size and mtime. A stamp that is
missing or unreadable at export time, or a sidecar stamp whose file is missing, symlinked or
was rewritten by somebody else, publishes nothing and never falls back to an older embedded
track. A stamp carrying any `origin` field (for example `origin: "shared"` from the public
subtitle download) belongs to somebody else's delivery and is skipped too, never exported as
this install's own work. The manifest records the published files and a hash of the subtitle
bytes.

A stamp behind ONLY the text tier is still eligible when a human verdict changed one of
that episode's lines (a rejection keeps the original text and does not qualify; an older
transcribe tier still skips). The explicit opt-in backfill (``--backfill`` / ``--backfill-list``,
which the publish script runs only when invoked with ``--backfill``) handles unstamped episodes:
it accepts only our own suffix-named sidecar or a TRACK_NAME-titled embedded track, lists
foreign tracks as skipped, writes nothing on a list run, and marks every exported entry
partially_reviewed or unreviewed, never reviewed. Shared-origin stamps and other existing
stamps stay excluded from the backfill.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import io
import json
import lzma
import math
import os
import re
import stat
import subprocess
import sys
import tempfile

import pysubs2

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import decisions
import dub_signs_merge
import review_record
import unresolved
from common import (
    DEFAULT_OUTPUT_SUFFIX,
    GRANDFATHER_VERSION,
    STAMP_SUFFIX,
    TEXT_VERSION,
    TRANSCRIBE_VERSION,
    VIDEO_EXTS,
    delivered_sidecar_paths,
    failed_stage,
    find_video,
    is_our_track,
    out_path,
    output_suffix,
    pending_matches,
    read_stages,
    read_stamp,
    stamp_mode,
    ts_srt,
)

CONF_SUFFIX = ".dubtitles.conf.json"
FAIL_SUFFIX = ".dubtitles.fail"
ASS_SUFFIX = ".ass.xz"
LEGACY_ASS_SUFFIX = ".ass"
SRT_SUFFIX = ".srt"
GITHUB_MAX_FILE_BYTES = 100 * 1024 * 1024
XZ_PRESET = 6
REVIEW_SUFFIX = review_record.REVIEW_SUFFIX
STATUS_RANK = {status: rank for rank, status in enumerate(("unreviewed", "partially_reviewed", "reviewed"))}
# The dialogue style dub_signs_merge gives our own lines in a merged .ass; every other event there is a sign or a song.
DIALOGUE_STYLE = "Dubtitles"
# How far a published cue's times may sit from those of the removed conf.json card it came from.
REMOVED_CUE_MS = 250
BLOCKED = "not published: it was taken down (blocklist.json)"


class PublishedFilesRestoreError(RuntimeError):
    """A rollback of already-published files failed; the show must fail and be cleaned up."""


def compress_ass(data: bytes) -> bytes:
    """Deterministic XZ compression for a published .ass file (same bytes on every run)."""
    return lzma.compress(data, format=lzma.FORMAT_XZ, check=lzma.CHECK_CRC64, preset=XZ_PRESET)


def decompress_ass(data: bytes) -> bytes:
    """Inverse of `compress_ass`, used to verify a compressed file before publishing or
    removing its original."""
    return lzma.decompress(data, format=lzma.FORMAT_XZ)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _remove_quietly(path: str) -> None:
    try:
        os.remove(path)
    except OSError:
        pass


def _unsafe_part(part) -> bool:
    """True for a path component that could escape its root or address another file."""
    return (
        not isinstance(part, str)
        or not part
        or part in (".", "..")
        or "\x00" in part
        or os.path.isabs(part)
        or "/" in part
        or "\\" in part
    )


def _safe_join_under(root: str, *parts: str) -> str:
    """Join `parts` under `root`, refusing traversal, absolute paths and symlinks.

    Raises ValueError; callers report it and leave every existing published file alone."""
    root_abs = os.path.abspath(root)
    root_real = os.path.realpath(root_abs)
    if not parts:
        raise ValueError("no path parts given")
    for part in parts:
        if _unsafe_part(part):
            raise ValueError(f"unsafe path component {part!r}")
    candidate = os.path.join(root_abs, *parts)
    current = root_abs
    for part in parts:
        current = os.path.join(current, part)
        if os.path.islink(current):
            raise ValueError(f"symlink path component is not allowed: {current}")
    real = os.path.realpath(candidate)
    try:
        common = os.path.commonpath([root_real, real])
    except ValueError as exc:
        raise ValueError(f"path escapes {root}: {candidate}") from exc
    if common != root_real:
        raise ValueError(f"path escapes {root}: {candidate}")
    return candidate


def is_stale_temp_name(name: str) -> bool:
    """True only for temp files this exporter/README writers can leave in the publish tree.

    A hard kill (OOM, SIGKILL) can leave one behind; publish_subtitles.sh then runs
    `git add -A`, so stale temps are swept before staging instead of committed. Unrelated
    hidden or visible .tmp files are deliberately not matched."""
    if name.startswith(".dubtitlerr-extract-") and name.endswith(".ass"):
        return True
    if name.endswith(".ass.xz.tmp"):
        return True
    if (name.startswith("README.md.") or name.startswith(".README.md.")) and name.endswith(".tmp"):
        return True
    if not (name.startswith(".") and name.endswith(".tmp")):
        return False
    inner = name[1:-4]
    return any(marker in inner for marker in (".ass.xz.", ".srt.", ".json."))


def sweep_stale_temp_files(root: str) -> int:
    """Remove leftover temp files under `root` (never following symlinks); return count."""
    if not root or os.path.islink(root) or not os.path.isdir(root):
        return 0
    removed = 0
    for current_root, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d != ".git" and not os.path.islink(os.path.join(current_root, d)))
        for name in files:
            if not is_stale_temp_name(name):
                continue
            path = os.path.join(current_root, name)
            if os.path.islink(path):
                continue
            try:
                os.remove(path)
                removed += 1
            except OSError:
                pass
    return removed


def _write_temp_bytes(final_path: str, data: bytes) -> str:
    """Write `data` to a sibling temp file and return its path; clean up on failure."""
    directory = os.path.dirname(os.path.abspath(final_path)) or "."
    fd, tmp = tempfile.mkstemp(dir=directory, prefix=f".{os.path.basename(final_path)}.", suffix=".tmp")
    os.close(fd)
    try:
        with open(tmp, "wb") as handle:
            handle.write(data)
    except BaseException:
        _remove_quietly(tmp)
        raise
    return tmp


def _snapshot_published_targets(out_root: str, show: str, season: str, title: str) -> dict:
    """Read the currently published files for one episode so a failed export or manifest
    write can put them back byte-for-byte. Paths absent before are recorded as None so a
    partial export removes anything it created. Raises OSError when an existing file cannot
    be read (better to skip the episode than replace a file we cannot restore)."""
    snapshot = {}
    for suffix in (ASS_SUFFIX, SRT_SUFFIX, LEGACY_ASS_SUFFIX, REVIEW_SUFFIX):
        try:
            path = _safe_join_under(out_root, show, season, title + suffix)
        except ValueError:
            continue
        if os.path.islink(path):
            continue
        try:
            with open(path, "rb") as handle:
                snapshot[path] = handle.read()
        except FileNotFoundError:
            snapshot[path] = None
        except OSError as exc:
            raise OSError(f"cannot read published file {path} for backup: {exc}") from exc
    return snapshot


def _restore_published_targets(snapshot: dict) -> None:
    """Put one episode's published files back to the snapshot (absent stays absent).

    A restore that fails leaves published files inconsistent with the manifest, so it
    raises PublishedFilesRestoreError instead of being swallowed: main exits non-zero
    and publish_subtitles.sh restores the show's publisher-owned paths from HEAD."""
    errors = []
    for path, data in snapshot.items():
        if data is None:
            if os.path.lexists(path) and not os.path.islink(path):
                try:
                    os.remove(path)
                except OSError as exc:
                    errors.append(f"{path}: {exc}")
            continue
        try:
            tmp = _write_temp_bytes(path, data)
            try:
                os.replace(tmp, path)
            except BaseException:
                _remove_quietly(tmp)
                raise
        except OSError as exc:
            errors.append(f"{path}: {exc}")
    if errors:
        detail = "; ".join(errors)
        print(f"export: cannot restore published file: {detail}", file=sys.stderr)
        raise PublishedFilesRestoreError(f"cannot restore published files: {detail}")


def show_for(stem: str) -> str:
    """Derive the display show from the episode's grandparent directory, matching
    export_reviewed.py's own show_for."""
    return os.path.basename(os.path.dirname(os.path.dirname(stem)))


def _stamp_is_shared(stamp: dict | None) -> bool:
    """True for any stamp carrying an `origin` field (a downloaded or foreign subtitle);
    failing closed on every origin spelling/source keeps it from publishing as our own."""
    return isinstance(stamp, dict) and "origin" in stamp


def _stamp_is_exportable(stamp: dict | None, video: str, *, allow_older_text: bool = False) -> bool:
    """True when the stamp describes this exact video, records a delivery mode this exporter
    understands, carries no foreign origin, and is current in both build tiers -- independent
    of the publisher's own OUTPUT_MODE. The stamp's mode is what was actually delivered; the
    publisher env says only what the builder would do next, and the publisher service does
    not set it. ``allow_older_text`` admits a stamp built under an older TEXT_VERSION when a
    human review changed this episode's text; the transcribe tier must still be current."""
    if not isinstance(stamp, dict) or not stamp.get("muxed") or _stamp_is_shared(stamp):
        return False
    try:
        st = os.stat(video)
    except OSError:
        return False
    if stamp.get("size") != st.st_size or abs(stamp.get("mtime", 0) - st.st_mtime) >= 1.0:
        return False
    if stamp_mode(stamp) not in ("mux", "sidecar"):
        return False
    for key, current, allow in (
        ("transcribe_version", TRANSCRIBE_VERSION, False),
        ("text_version", TEXT_VERSION, allow_older_text),
    ):
        raw = stamp.get(key, stamp.get("version", GRANDFATHER_VERSION))
        try:
            version = int(raw)
        except (TypeError, ValueError):
            return False
        if version < current and not allow:
            return False
    return True


def _is_hidden(name: str) -> bool:
    """A folder whose name starts with a dot (a recycle bin, a sync tool's state) is not a show or part of one, unless
    it carries a TVDB tag: `.hack` and its like are real shows (#276). publish_subtitles.sh applies the same rule."""
    return name.startswith(".") and not re.search(r"\{tvdb-[0-9]+\}", name)


def _walk_show(show_dir: str):
    """`os.walk` of one show folder that never enters a hidden folder."""
    for root, dirs, files in os.walk(show_dir):
        dirs[:] = [d for d in dirs if not _is_hidden(d)]
        yield root, dirs, files


def completed_episodes(show: str, media_root: str, store: dict | None = None) -> list:
    """Every stem in `show` whose stamp describes the current video, records a delivery mode
    (mux or sidecar) and is current in both build tiers -- plus an older-text-version stamp
    when a human review changed that episode's text (``store`` supplies the verdicts). ONE
    `os.walk`, of `media_root/<show>` only: the publisher calls this once per show, and
    review_server measures a library walk at 297s for 989 episodes over a network mount. A
    show folder that is a symlink, or a name that would leave the library, yields nothing."""
    try:
        show_dir = _safe_join_under(media_root, show)  # os.walk would follow a symlink given as its top
    except ValueError:
        return []
    stems = []
    for root, _dirs, files in _walk_show(show_dir):
        for filename in files:
            if not filename.endswith(STAMP_SUFFIX):
                continue
            stem = os.path.join(root, filename[: -len(STAMP_SUFFIX)])
            if show_for(stem) != show:
                continue
            video = find_video(stem)
            if video is None:
                continue
            if os.path.lexists(stem + FAIL_SUFFIX):
                continue
            stamp = read_stamp(stem + STAMP_SUFFIX)
            if _stamp_is_exportable(stamp, video):
                stems.append(stem)
                continue
            try:
                allow_older = (
                    store is not None
                    and _stamp_is_exportable(stamp, video, allow_older_text=True)
                    and episode_text_changed_by_review(stem, store, stamp=stamp)
                )
            except Exception as exc:
                print(f"export: skipping {stem}: {exc}", file=sys.stderr)
                continue
            if allow_older:
                stems.append(stem)
    stems.sort()
    return stems


def _dialogue_events(subs: pysubs2.SSAFile) -> list:
    """The spoken lines of a delivered track: its "Dubtitles" events, or every event when the whole track is "Default"
    (an .srt muxed as it was, because the release had no signs). Signs and songs are never dialogue. The published .srt
    and the checked-lines record both select their lines here."""
    events = [ev for ev in subs if not ev.is_comment and review_record.canonical_text(ev.text)]
    styled = [ev for ev in events if ev.style == DIALOGUE_STYLE]
    if styled:
        return styled
    return events if all(ev.style == "Default" for ev in events) else []


def _srt_from_events(events: list) -> str:
    """The .srt of these events, in start order. A blank line ends an .srt cue, so none may stay inside one."""
    cues = []
    for i, ev in enumerate(sorted(events, key=lambda e: e.start), 1):
        text = "\n".join(line.strip() for line in ev.plaintext.split("\n") if line.strip())
        cues.append(f"{i}\n{ts_srt(ev.start / 1000)} --> {ts_srt(max(ev.start, ev.end) / 1000)}\n{text}\n")
    return "\n".join(cues)


def _song_spans(subs: pysubs2.SSAFile) -> list:
    return dub_signs_merge._song_spans(ev for ev in subs if not ev.is_comment)


def uncovered_cues(subs: pysubs2.SSAFile, cues) -> list:
    """The completeness rule (#475), shared by the export and the .srt repair tool: of `cues`, (start_ms, end_ms) pairs
    from a published subtitle, those that the dialogue of the .ass `subs` no longer holds in time, meaning its lines
    together cover less than half of the cue's own duration (a cue of no duration: no line spans its instant). Songs and
    signs of `subs` excuse nothing: the track being judged cannot vouch for what it lacks. Any such cue means lines may
    be lost, so the caller keeps the files it was about to replace and reports the episode."""
    spoken: list = []
    for start, end in sorted((ev.start, max(ev.start, ev.end)) for ev in _dialogue_events(subs)):
        if spoken and start <= spoken[-1][1]:
            spoken[-1][1] = max(spoken[-1][1], end)
        else:
            spoken.append([start, end])

    def held(start, end):
        if end <= start:
            return any(s <= start <= e for s, e in spoken)
        return 2 * sum(max(0, min(end, e) - max(start, s)) for s, e in spoken) >= end - start

    return [(start, end) for start, end in cues if not held(start, end)]


def _removed_spans(stem: str, store: dict | None) -> list:
    """(start_ms, end_ms) of the conf.json cards a human has removed: a rebuilt track lacks them on purpose."""
    if not isinstance(store, dict):
        return []
    removals = decisions.removals_for(store, stem)
    if not removals:
        return []
    cards = _episode_cards(stem)
    removed, _unmatched = decisions.match_removals_to_cards(removals, cards)
    spans = (_card_time_range(cards[i]) for i in sorted(removed))
    return [(start * 1000, end * 1000) for start, end in spans if start is not None]


def _was_removed(start, end, removed: list) -> bool:
    return any(abs(start - s) <= REMOVED_CUE_MS and abs(end - e) <= REMOVED_CUE_MS for s, e in removed)


class _ConfUnreadable(Exception):
    """conf.json is there but cannot be read as a card list."""


def _cards_after_track_end(stem: str, subs: pysubs2.SSAFile, removed: list, songs: list) -> tuple:
    """(count, verified). `count` is how many conf.json cards `uncovered_cues` finds after the track's last dialogue
    line. Earlier ones are not counted: conf.json also holds cards the merge or repair dropped on purpose, and neither
    are those sung under `songs`. `verified` is False when there is no conf.json, it holds no cards, or one has no text
    or no usable time."""
    try:
        with open(out_path(stem + CONF_SUFFIX), encoding="utf-8") as f:
            cards = json.load(f)
    except FileNotFoundError:
        return 0, False
    except (OSError, ValueError) as exc:
        raise _ConfUnreadable(str(exc)) from exc
    if not isinstance(cards, list):
        raise _ConfUnreadable("it is not a list of cards")
    cues, verified = [], bool(cards)
    for card in cards:
        start, end = _card_time_range(card)
        if start is None:
            verified = False
            continue
        if not str(card.get("text") or "").strip():
            verified = False
        cues.append((start * 1000, end * 1000))
    last = max((ev.end for ev in _dialogue_events(subs)), default=0)
    lost = [
        (s, e)
        for s, e in uncovered_cues(subs, cues)
        if s >= last and not _was_removed(s, e, removed) and not dub_signs_merge._overlaps_any(s, e, songs)
    ]
    return len(lost), verified


class _PublishedUnreadable(Exception):
    """A published subtitle file is there but yields no lines to compare a new track with."""


def _published_subtitles(ass_xz_path: str, legacy_ass_path: str, srt_path: str) -> list:
    """(name, cues, song spans) of every published subtitle file. Each file is read: an older export could leave a
    cut-short .ass beside a complete .srt."""
    found = []
    for path, suffix in ((srt_path, SRT_SUFFIX), (ass_xz_path, ASS_SUFFIX), (legacy_ass_path, LEGACY_ASS_SUFFIX)):
        if not os.path.lexists(path):
            continue
        name = "published " + suffix
        try:
            with open(path, "rb") as f:
                data = f.read()
            if suffix == ASS_SUFFIX:
                data = decompress_ass(data)
            text = data.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
            if suffix == SRT_SUFFIX:
                cards, songs = _published_cards(None, text), []
            else:
                cards, songs = _published_cards(text, None), _song_spans(pysubs2.SSAFile.from_string(text, format_="ass"))
            if not cards:
                raise ValueError("it has no dialogue")
        except Exception as exc:
            raise _PublishedUnreadable(f"the {name} cannot be read to compare ({exc})") from exc
        found.append((name, [(c["start_ms"], c["end_ms"]) for c in cards], songs))
    return found


def _loses_published(subs: pysubs2.SSAFile, published: list, removed: list) -> str | None:
    """Why this track must not replace what is published, or None: every published cue, bar the lines a human removed,
    has to be there still (`uncovered_cues`)."""
    for name, cues, _songs in published:
        lost = uncovered_cues(subs, [(s, e) for s, e in cues if not _was_removed(s, e, removed)])
        if lost:
            return f"{len(lost)} cues of the {name} are not in the track, the first at {lost[0][0] / 1000:.1f}s"
    return None


def probe_duration_seconds(video: str, run=subprocess.run) -> float | None:
    try:
        result = run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", video],
            capture_output=True,
            text=True,
            timeout=30,
            stdin=subprocess.DEVNULL,
        )
        if result.returncode != 0:
            return None
        value = float(json.loads(result.stdout)["format"]["duration"])
        return value if value > 0 else None
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        return None


def subtitle_stream_infos(video: str, run=subprocess.run) -> list | None:
    """All subtitle streams reported by ffprobe as dicts, or None when probing failed.

    A separate probe from ``dubtitles_stream_index`` so the backfill list can distinguish
    our own Dubtitles track from a track whose title does not prove it is ours."""
    try:
        result = run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "stream=index:stream_tags=title",
                "-select_streams",
                "s",
                "-of",
                "json",
                video,
            ],
            capture_output=True,
            text=True,
            timeout=30,
            stdin=subprocess.DEVNULL,
        )
        if result.returncode != 0:
            return None
        streams = json.loads(result.stdout).get("streams", [])
        if not isinstance(streams, list):
            return None
        return [s for s in streams if isinstance(s, dict)]
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        return None


def _stream_is_our_dubtitles(stream: dict) -> bool:
    return is_our_track((stream.get("tags") or {}).get("title") or "")


def dubtitles_stream_index(video: str, run=subprocess.run) -> int | None:
    """The stream index of the muxed video's own TRACK_NAME-titled subtitle stream, or
    None when it isn't there (the episode's video predates a successful mux)."""
    streams = subtitle_stream_infos(video, run)
    if streams is None:
        return None
    for s in streams:
        if _stream_is_our_dubtitles(s):
            return s.get("index")
    return None


def extract_ass(video: str, stream_index: int, out_path: str, run=subprocess.run) -> bool:
    """Thin, fully mockable wrapper around the ffmpeg extraction call. Never raises."""
    try:
        result = run(
            ["ffmpeg", "-y", "-v", "error", "-i", video, "-map", f"0:{stream_index}", out_path],
            capture_output=True,
            text=True,
            errors="replace",
            timeout=60,
            stdin=subprocess.DEVNULL,
        )
        # At -v error every line is an error, and a damaged input still returns 0: the track may have lost lines.
        errors = [line.strip() for line in (result.stderr or "").splitlines() if line.strip()]
        if errors:
            print(f"export: {video}: ffmpeg reported an error while extracting: {errors[0]}", file=sys.stderr)
        return result.returncode == 0 and not errors
    except (OSError, subprocess.SubprocessError):
        return False


# A TRAILING run of bracket blocks, optionally welded to a release group (`]-Trix`). Only
# the tail: a bracket mid-title is the show's own punctuation, not somebody's rip metadata.
RELEASE_TAG_TAIL = re.compile(r"(?:\s*\[[^\]]*\])+(?:-[^\s\[\]]+)?\s*$")


# Bare, unbracketed tags -- this library holds both shapes. Deliberately a CLOSED
# vocabulary of things no episode title ends with (resolutions, codecs, sources, channel
# counts, bit depths) rather than a general "looks technical" rule: `Opus`, `Proper` and
# `Multi` are release tags AND ordinary English, so they are omitted here and caught by
# RELEASE_TAG_TAIL when they appear bracketed, which is how this library writes them.
RELEASE_TOKEN = (
    r"(?:\d{3,4}p|x26[45]|h\.?26[45]|hevc|av1|\d+ch|\d+bit|web-?dl|webrip|bluray|bdrip"
    r"|hdtv|dvdrip|remux|aac(?:\d(?:\.\d)?)?|flac|dts(?:-hd)?|truehd|repack|hdr\d*)"
)
BARE_TAG_TAIL = re.compile(rf"(?:[\s._-]+{RELEASE_TOKEN})+\s*$", re.IGNORECASE)


def published_title(basename: str) -> str:
    """The episode's name as it appears in the public repository: `Show - SxxExx - Title`.

    The media filename carries the encode's provenance -- resolution, source, codec, group
    -- which is meaningful in a library and is noise to somebody downloading a subtitle.
    Stripping it here rather than at publish time keeps ONE name: the manifest's
    `episode_title`, its `entry_key`, and the `.ass`/`.srt` filenames are all this string,
    so they cannot drift apart.

    Idempotent by construction, which is load-bearing: `entry_key` is built from this, so a
    title that changed shape would present every already-published episode as new."""
    stripped = BARE_TAG_TAIL.sub("", RELEASE_TAG_TAIL.sub("", basename)).strip()
    # A name that is nothing BUT tags leaves the raw basename: visibly wrong beats a file
    # published with an empty name.
    return stripped or basename


def entry_key(show: str, season: str, episode_title: str) -> str:
    """Stable identity for one published episode, independent of where the media lives."""
    return f"{show}/{season}/{episode_title}"


def content_hash(ass_text: str | None, srt: str | None) -> str:
    """sha256 over exactly what gets published, and nothing else.

    This is the CHANGE-DETECTION AUTHORITY. A stamp being rewritten means the pipeline ran
    again, not that the subtitle differs -- and those are very different questions. The
    2026-09-02 TEXT_VERSION 8->9 bump re-derives and re-muxes every episode in the library
    while changing the actual output of only the 24 shows that carry Japanese song lyrics
    (1,240 cards of 395,671). An mtime rule would have republished the entire repository to
    ship that; this republishes the shows that changed."""
    h = hashlib.sha256()
    h.update((ass_text or "").encode("utf-8"))
    h.update(b"\x00")
    h.update((srt or "").encode("utf-8"))
    return h.hexdigest()


def source_fingerprint(stem: str) -> str | None:
    """The delivered subtitle's identity per its own stamp, as a cheap "might have changed" filter.

    Not authoritative -- see `content_hash`. Its only job is to let a periodic sweep skip
    the ffprobe+ffmpeg extraction for an episode whose video has not been re-muxed since the
    last publish, which is nearly all of them on nearly every run. Conservative by
    construction: a changed fingerprint means "re-extract and let the hash decide", never
    "republish"."""
    stamp = read_stamp(stem + STAMP_SUFFIX)
    if not isinstance(stamp, dict) or _stamp_is_shared(stamp):
        return None
    size, mtime = stamp.get("size"), stamp.get("mtime")
    if size is None or mtime is None:
        return None
    base = f"{size}:{mtime}"
    if stamp_mode(stamp) == "sidecar":
        name = stamp.get("sidecar")
        sidecar_size, sidecar_mtime = stamp.get("sidecar_size"), stamp.get("sidecar_mtime")
        if not isinstance(name, str) or not name or sidecar_size is None or sidecar_mtime is None:
            return None
        return f"{base}:sidecar:{name}:{sidecar_size}:{sidecar_mtime}"
    return base


def manifest_entry(
    stem: str,
    show: str,
    season: str,
    episode_title: str,
    duration: float | None,
    *,
    status: str = "unreviewed",
    sha256: str = "",
    source: str | None = None,
    files: dict | None = None,
    review: dict | None = None,
) -> dict:
    entry = {
        "show": show,
        "season": season,
        "episode_title": episode_title,
        "duration_seconds": duration,
        "status": status,
        "sha256": sha256,
        "source": source,
        "files": files if files is not None else {"ass": None, "srt": None},
    }
    if review is not None:  # entries published before records existed have no pointer and stay valid
        entry["review"] = review
    return entry


def _read_owned_sidecar(sidecar_path: str, stamp: dict, episode_title: str) -> bytes | None:
    """Read the stamp-owned delivered sidecar without following a symlink. The open file
    must still match the recorded size and mtime (fstat), closing the stat-to-open race;
    None on any refusal so a foreign file is never published."""
    try:
        fd = os.open(sidecar_path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    except OSError as exc:
        print(
            f"export: {episode_title}: cannot read delivered sidecar: {exc}; keeping existing published files",
            file=sys.stderr,
        )
        return None
    try:
        st = os.fstat(fd)
        if stamp.get("sidecar_size") != st.st_size or stamp.get("sidecar_mtime") != st.st_mtime:
            print(
                f"export: {episode_title}: delivered sidecar no longer matches the stamp; keeping existing published files",
                file=sys.stderr,
            )
            return None
        with os.fdopen(fd, "rb") as handle:
            fd = -1
            return handle.read()
    except OSError as exc:
        print(
            f"export: {episode_title}: cannot read delivered sidecar: {exc}; keeping existing published files",
            file=sys.stderr,
        )
        return None
    finally:
        if fd != -1:
            os.close(fd)


def _own_sidecar_paths(stem: str) -> list[str]:
    """Every regular own-named sidecar beside an unstamped episode, .ass before .srt per suffix.

    The configured suffix and the historical default name are ours; a symlink or a file
    with any other name (Bazarr's .srt, .en.srt, an arbitrary download) is not."""
    suffixes = []
    try:
        current = output_suffix()
    except ValueError:
        current = ""
    if current:
        suffixes.append(current)
    if DEFAULT_OUTPUT_SUFFIX not in suffixes:
        suffixes.append(DEFAULT_OUTPUT_SUFFIX)
    paths = []
    for suffix in suffixes:
        for ext in (".ass", ".srt"):
            path = stem + suffix + ext
            if os.path.islink(path):
                continue
            if os.path.isfile(path):
                paths.append(path)
    return paths


def _backfill_sidecar(stem: str) -> str | None:
    """Our own delivered sidecar beside an unstamped episode: <stem><OUTPUT_SUFFIX>.<ass|srt>.

    Returns the .ass when both are present, matching the pipeline's own artifact preference."""
    paths = _own_sidecar_paths(stem)
    return paths[0] if paths else None


def _read_backfill_sidecar(path: str, episode_title: str) -> bytes | None:
    """Read an unstamped own-named sidecar without following a symlink. None on refusal."""
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    except OSError as exc:
        print(
            f"export: {episode_title}: cannot read backfill sidecar: {exc}; skipping",
            file=sys.stderr,
        )
        return None
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            print(
                f"export: {episode_title}: backfill sidecar is not a regular file; skipping",
                file=sys.stderr,
            )
            return None
        with os.fdopen(fd, "rb") as handle:
            fd = -1
            return handle.read()
    except OSError as exc:
        print(
            f"export: {episode_title}: cannot read backfill sidecar: {exc}; skipping",
            file=sys.stderr,
        )
        return None
    finally:
        if fd != -1:
            os.close(fd)


def _higher_status(*statuses) -> str:
    """The most reviewed of the given statuses; anything else counts as unreviewed."""
    return max((status for status in statuses if status in STATUS_RANK), key=STATUS_RANK.get, default="unreviewed")


def _read_record(out_root: str, entry: dict | None) -> tuple:
    """(record, problem) for a manifest entry. No pointer is (None, None); a pointer whose record
    cannot be verified is a problem, never the same as having no record."""
    pointer = entry.get("review") if entry else None
    if pointer is None:
        return None, None
    try:
        pointer = review_record.validate_review_pointer(pointer)
        show, season, title = entry["show"], entry["season"], entry["episode_title"]
        if pointer["path"] != f"subtitles/{show}/{season}/{title}{REVIEW_SUFFIX}":
            raise ValueError("the pointer names another file")
        data = _read_published(_safe_join_under(out_root, show, season, title + REVIEW_SUFFIX), pointer["sha256"])
        return review_record.load_record(data), None
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return None, f"its checked-lines record cannot be verified ({exc})"


def _read_published(path: str, sha256: str) -> bytes:
    """A published file's bytes, only when they still match the manifest's hash."""
    with open(path, "rb") as handle:
        data = handle.read()
    if _sha256_bytes(data) != sha256:
        raise ValueError(f"{os.path.basename(path)} does not match its recorded hash")
    return data


def _keep_contributed(prior: dict, prior_record: dict | None, record: dict | None, removed: list) -> None:
    """A contributed file gives way only to a track with more human-checked, corrected or removed lines, counted by the
    submission job's own rule over each record. A tie, or lines that cannot be counted, keeps the published file.
    `removed` are the spans of the lines a person here removed.

    The job's score for a new contribution is not used: it counts every changed line as corrected, and a
    re-transcription changes lines that nobody has looked at."""
    from tools import submission_content  # late: it imports this module

    if prior_record is None or record is None or not isinstance(prior.get("corrections"), dict):
        raise _KeepPublished("it is contributed and its checked, corrected or removed lines cannot be counted")
    try:
        theirs, mine = submission_content.publisher_scores(
            prior, prior_record["lines"], record["lines"], lambda start, end: _was_removed(start, end, removed)
        )
    except submission_content.RepoError as exc:
        raise _KeepPublished(f"it is contributed and {exc}") from exc
    if mine <= theirs:
        raise _KeepPublished(f"the contributed file has {theirs} checked, corrected or removed line(s) and this export {mine}")


def _blocked_keys(out_root: str) -> set:
    """The episodes taken down, folded as the submission job compares them. `blocklist.json` sits beside the `subtitles/`
    directory `out_root`. A list that cannot be read raises: nothing may be published without it."""
    from tools import submission_content  # late: it imports this module

    root = os.path.dirname(os.path.abspath(out_root))
    return {submission_content._fold(key) for key in submission_content._blocklist(root)}


def _is_blocked(key: str, blocked: set) -> bool:
    from tools import submission_content

    return submission_content._fold(key) in blocked


def _protection(out_root: str | None, prior: dict | None) -> str | None:
    """Why the backfill must leave a published entry alone, or None."""
    if not prior:
        return None
    if prior.get("origin") == "contributed":  # a backfilled record starts with no checked line, so it cannot outrank one
        return "published entry is contributed"
    if prior.get("status") in ("reviewed", "partially_reviewed"):
        return f"published entry is {prior['status']}"
    if out_root is None:
        return None
    record, problem = _read_record(out_root, prior)
    if problem:
        return problem
    if record and (record["declared_reviewed"] or any(line["checked"] for line in record["lines"])):
        return "published record has checked lines"
    return None


def _published_cards(ass_text: str | None, srt_text: str | None) -> list:
    """The spoken lines of the published subtitle: the merged .ass's dialogue, which carries the
    repaired wording, or the .srt when that is all there is."""
    source = ass_text if ass_text is not None else srt_text
    if source is None:
        return []
    subs = pysubs2.SSAFile.from_string(source, format_="ass" if ass_text is not None else "srt")
    # A named format reads junk as zero events instead of raising; only an .ass may hold none.
    if not subs and (ass_text is None or "[Events]" not in source):
        raise ValueError("no subtitle events parsed")
    cards = []
    for ev in _dialogue_events(subs):
        start = max(0, int(ev.start))
        cards.append({"start_ms": start, "end_ms": max(start, int(ev.end)), "text": ev.text})
    return cards


def _verdict_checked_ids(stem: str, store, record: dict, cards: list) -> list:
    """IDs of unchecked published lines that read exactly what a human ruled the line should read.

    A verdict that has not reached the published text checks nothing: a check on the old wording
    would block the corrected export later."""
    if not isinstance(store, dict):
        return []
    published = [
        (card["start_ms"] / 1000, card["end_ms"] / 1000, decisions.key(review_record.canonical_text(card["text"])), line)
        for card, line in zip(cards, record["lines"], strict=True)
    ]
    view = _match_view(store)
    ids = set()
    for conf_card in _episode_cards(stem):
        start, end = _card_time_range(conf_card)
        text = conf_card.get("text") if isinstance(conf_card, dict) else None
        if start is None or not isinstance(text, str) or not decisions.key(text):
            continue
        entry = _ruling_in_force(stem, view, text, start, end)
        wording = _settled_wording(entry, text) if entry else None
        if not wording:
            continue
        wanted = decisions.key(review_record.canonical_text(wording))
        ids.update(line["id"] for s, e, key, line in published if not line["checked"] and s < end and e > start and key == wanted)
    return sorted(ids)


def _subtitle_hashes(ass_bytes: bytes | None, srt_bytes: bytes | None) -> dict:
    return {
        "ass_uncompressed_sha256": None if ass_bytes is None else _sha256_bytes(ass_bytes),
        "srt_sha256": None if srt_bytes is None else _sha256_bytes(srt_bytes),
    }


class _KeepPublished(Exception):
    """The published files must stay as they are; the message says why."""


def _next_record(stem, key, prior, prior_record, subtitle, ass_text, srt_text, store, *, seed: bool):
    """The record that would be published with these subtitle files, or None when the format cannot
    describe the episode and there is no earlier record to protect. A `reviewed` entry with no
    record stays without one: nothing says which declaration it would carry."""
    if prior_record is None and prior and prior.get("status") == "reviewed":
        return None
    try:
        cards = _published_cards(ass_text, srt_text)
        if prior_record is not None:
            record = review_record.reconcile(prior_record, subtitle, cards)
            review_record.guard_replacement(prior_record, record)
        elif prior:
            record = review_record.legacy_record(key, subtitle, cards)
        else:
            record = review_record.new_record(key, subtitle, cards)
        checked = _verdict_checked_ids(stem, store, record, cards) if seed else []
        return review_record.set_checked(record, checked) if checked else record
    except review_record.CheckLossError as exc:
        raise _KeepPublished(f"the new export would lose human review: {exc}") from exc
    except Exception as exc:
        if prior_record is not None:
            raise _KeepPublished(f"its checked lines cannot be carried over: {exc}") from exc
        print(f"export: {key}: publishing with no checked-lines record: {exc}", file=sys.stderr)
        return None


def _record_file(key: str, record: dict) -> tuple:
    """(bytes, manifest pointer) for a record."""
    data = review_record.dumps_record(record).encode("utf-8")
    return data, {"path": review_record.record_path(key), "sha256": _sha256_bytes(data)}


def _check_published_lines(stem: str, out_root: str, key: str, prior: dict, store) -> tuple | None:
    """(record bytes, updated entry) when a verdict recorded since the last publish settles a line of
    an unchanged delivery, else None. Never lowers a status or removes a check."""
    if not isinstance(store, dict):
        return None
    record, problem = _read_record(out_root, prior)
    if problem:
        print(f"export: {key}: {problem}; left as published", file=sys.stderr)
        return None
    files = prior.get("files") or {}
    try:
        ass_bytes = srt_bytes = None
        if files.get("ass"):
            name = os.path.basename(files["ass"]["path"])
            path = _safe_join_under(out_root, prior["show"], prior["season"], name)
            ass_bytes = decompress_ass(_read_published(path, files["ass"]["sha256"]))
        if files.get("srt"):
            name = os.path.basename(files["srt"]["path"])
            path = _safe_join_under(out_root, prior["show"], prior["season"], name)
            srt_bytes = _read_published(path, files["srt"]["sha256"])
        if ass_bytes is None and srt_bytes is None:
            return None
        ass_text = None if ass_bytes is None else ass_bytes.decode("utf-8", errors="replace")
        srt_text = None if srt_bytes is None else srt_bytes.decode("utf-8", errors="replace")
        subtitle = _subtitle_hashes(ass_bytes, srt_bytes)
        cards = _published_cards(ass_text, srt_text)
        if record is None:
            if prior.get("status") == "reviewed":
                return None  # no declaration to carry: a record would contradict the status
            record = review_record.legacy_record(key, subtitle, cards)
        elif record["subtitle"] != subtitle:
            return None
        checked = _verdict_checked_ids(stem, store, record, cards)
        if not checked:
            return None
        record = review_record.set_checked(record, checked)
        data, pointer = _record_file(key, record)
    except Exception as exc:
        print(f"export: {key}: cannot read the published lines: {exc}; left as published", file=sys.stderr)
        return None
    status = _higher_status(prior.get("status"), review_record.manifest_status(record))
    return data, dict(prior, status=status, review=pointer)


def export_episode(
    stem: str,
    out_root: str,
    *,
    probe=probe_duration_seconds,
    stream_finder=dubtitles_stream_index,
    extractor=extract_ass,
    status: str = "unreviewed",
    store: dict | None = None,
    backfill: bool = False,
    prior: dict | None = None,
) -> dict | None:
    """Export one episode's subtitles into `out_root/<show>/<season>/`. The stamp's recorded
    mode decides the source: `mux` extracts the video's TRACK_NAME stream, `sidecar` reads
    the owned delivered sidecar. A missing/unreadable stamp or unknown mode fails closed and
    returns None rather than guessing at an embedded track. None also when there is no
    subtitle stream/files to ship. ``backfill`` is the explicit opt-in path for an unstamped
    episode: it accepts only our own suffix-named sidecar or a TRACK_NAME-titled track, and
    always computes a partially_reviewed/unreviewed status (never reviewed).

    An `.ass` with no dialogue, one with conf.json cards left after its last line, or one that
    loses lines any published file holds publishes nothing and leaves those files as they are.

    Writes the compressed `.ass.xz` and readable `.srt` (or `.srt` alone for a delivered
    `.srt` sidecar) with the episode's checked-lines record, and returns the manifest entry
    carrying their content hash and file records. ``prior`` is the published manifest entry:
    nothing is written when replacing it would lose human review (None, with the reason on
    stderr). The status comes from the record and is never lower than ``prior``'s or ``status``.
    Deciding whether that hash is NEW is the caller's job (`plan_export`), because only the
    caller has the previous manifest."""
    video = find_video(stem)
    if video is None:
        return None
    show = show_for(stem)
    season = os.path.basename(os.path.dirname(stem))
    episode_title = published_title(os.path.basename(stem))
    if any(_unsafe_part(part) for part in (show, season, episode_title)):
        print(f"export: {episode_title}: refusing unsafe published path components", file=sys.stderr)
        return None

    if os.path.lexists(stem + FAIL_SUFFIX):
        print(f"export: {episode_title}: refusing episode with a {FAIL_SUFFIX} marker", file=sys.stderr)
        return None

    sidecar_path = None
    delivered_srt_bytes = None
    sidecar_ass_bytes = None
    index = None
    if backfill:
        if os.path.lexists(stem + STAMP_SUFFIX):
            print(f"export: {episode_title}: refusing backfill of an episode with a .dubtitles.done record", file=sys.stderr)
            return None
        sidecar_path = _backfill_sidecar(stem)
        blocked = _backfill_blocked_reason(stem, sidecar_path, video)
        if blocked is not None:
            print(f"export: {episode_title}: refusing backfill: {blocked}", file=sys.stderr)
            return None
        if sidecar_path is not None:
            delivered_bytes = _read_backfill_sidecar(sidecar_path, episode_title)
            if delivered_bytes is None:
                return None
            if sidecar_path.endswith(SRT_SUFFIX):
                delivered_srt_bytes = delivered_bytes
            else:
                sidecar_ass_bytes = delivered_bytes
        else:
            index = stream_finder(video)
            if index is None:
                return None
    else:
        stamp = read_stamp(stem + STAMP_SUFFIX)
        if not _stamp_is_exportable(stamp, video):
            allow_older = (
                store is not None
                and _stamp_is_exportable(stamp, video, allow_older_text=True)
                and episode_text_changed_by_review(stem, store)
            )
            if not allow_older:
                if _stamp_is_shared(stamp):
                    print(f"export: {episode_title}: refusing stamp with an origin field", file=sys.stderr)
                return None
        mode = stamp_mode(stamp)
        if mode == "sidecar":
            paths = delivered_sidecar_paths(stem, stamp)
            if not paths:
                return None
            sidecar_path = paths[0]
            if not (sidecar_path.endswith(LEGACY_ASS_SUFFIX) or sidecar_path.endswith(SRT_SUFFIX)):
                return None
            delivered_bytes = _read_owned_sidecar(sidecar_path, stamp, episode_title)
            if delivered_bytes is None:
                return None
            if sidecar_path.endswith(SRT_SUFFIX):
                delivered_srt_bytes = delivered_bytes
            else:
                sidecar_ass_bytes = delivered_bytes
        elif mode == "mux":
            index = stream_finder(video)
            if index is None:
                return None
        else:
            return None

    try:
        out_dir = _safe_join_under(out_root, show, season)
        out_root_real = os.path.realpath(os.path.abspath(out_root))
        out_dir_real = os.path.realpath(out_dir)
        if os.path.commonpath([out_root_real, out_dir_real]) != out_root_real:
            raise ValueError(f"output directory escapes {out_root}: {out_dir}")
        ass_xz_path = _safe_join_under(out_root, show, season, episode_title + ASS_SUFFIX)
        srt_path = _safe_join_under(out_root, show, season, episode_title + SRT_SUFFIX)
        legacy_ass_path = _safe_join_under(out_root, show, season, episode_title + LEGACY_ASS_SUFFIX)
        record_path = _safe_join_under(out_root, show, season, episode_title + REVIEW_SUFFIX)
    except (OSError, ValueError) as exc:
        print(f"export: {episode_title}: refusing output path: {exc}", file=sys.stderr)
        return None

    if sidecar_path is not None and sidecar_path.endswith(SRT_SUFFIX):
        ass_bytes = None
        ass_text = None
        compressed = None
        srt_bytes = delivered_srt_bytes
        srt_hash_text = srt_bytes.decode("utf-8", errors="replace") if srt_bytes is not None else None
    else:
        if sidecar_path is not None:
            ass_bytes = sidecar_ass_bytes
        else:
            # Extract in a private directory in the OS temp area, never inside out_dir: a hard kill
            # mid-extraction must leave nothing in the published checkout that publish_subtitles.sh's
            # git add -A could commit. The final .ass.xz/.srt are written atomically below.
            try:
                extract_dir = tempfile.TemporaryDirectory(prefix="dubtitlerr-extract-", ignore_cleanup_errors=True)
            except OSError as exc:
                print(f"export: {episode_title}: cannot prepare extraction temp directory: {exc}", file=sys.stderr)
                return None
            extract_path = os.path.join(extract_dir.name, "extract.ass")
            try:
                try:
                    extracted = extractor(video, index, extract_path)
                except Exception as exc:
                    print(
                        f"export: {episode_title}: extraction failed: {exc}; keeping existing published files",
                        file=sys.stderr,
                    )
                    return None
                if not extracted:
                    return None
                try:
                    with open(extract_path, "rb") as f:
                        ass_bytes = f.read()
                except OSError as exc:
                    print(
                        f"export: {episode_title}: cannot read extracted .ass: {exc}; keeping existing published files",
                        file=sys.stderr,
                    )
                    return None
            finally:
                extract_dir.cleanup()
        # Match main's text-mode read: universal newlines normalised CRLF (and lone CR) to LF
        # before content_hash, so published CRLF .ass files do not churn their manifest hash.
        ass_text = ass_bytes.decode("utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")

        compressed = compress_ass(ass_bytes)
        if len(compressed) > GITHUB_MAX_FILE_BYTES:
            print(
                f"export: {episode_title}: compressed .ass ({len(compressed)} bytes) exceeds GitHub's "
                f"{GITHUB_MAX_FILE_BYTES} byte limit; skipping",
                file=sys.stderr,
            )
            return None

        try:
            subs = pysubs2.SSAFile.from_string(ass_text, format_="ass")
            dialogue = _dialogue_events(subs)
        except Exception as exc:
            print(f"export: {episode_title}: cannot parse the .ass: {exc}; keeping existing published files", file=sys.stderr)
            return None
        if not dialogue:
            print(f"export: {episode_title}: the .ass has no dialogue; keeping existing published files", file=sys.stderr)
            return None
        removed = _removed_spans(stem, store)
        try:
            published_subs = _published_subtitles(ass_xz_path, legacy_ass_path, srt_path)
        except _PublishedUnreadable as exc:
            print(f"export: {episode_title}: {exc}; keeping existing published files", file=sys.stderr)
            return None
        # Which conf.json cards are sung is taken from what is published, never from the track being judged. A first
        # publish has nothing else to take it from, and overwrites nothing.
        songs = [span for _name, _cues, spans in published_subs for span in spans] if published_subs else _song_spans(subs)
        try:
            missing, verified = _cards_after_track_end(stem, subs, removed, songs)
        except _ConfUnreadable as exc:
            print(f"export: {episode_title}: cannot read conf.json: {exc}; keeping existing published files", file=sys.stderr)
            return None
        if missing:
            print(
                f"export: {episode_title}: the track looks cut short: {missing} conf.json cards after the track's last "
                "dialogue; keeping existing published files",
                file=sys.stderr,
            )
            return None
        if not verified:
            print(f"export: {episode_title}: no usable conf.json cards; completeness not checked", file=sys.stderr)
        reason = _loses_published(subs, published_subs, removed)
        if reason:
            print(f"export: {episode_title}: {reason}; keeping existing published files", file=sys.stderr)
            return None
        srt_hash_text = _srt_from_events(dialogue)
        srt_bytes = srt_hash_text.encode("utf-8")
    if srt_bytes is not None and len(srt_bytes) > GITHUB_MAX_FILE_BYTES:
        print(
            f"export: {episode_title}: .srt ({len(srt_bytes)} bytes) exceeds GitHub's "
            f"{GITHUB_MAX_FILE_BYTES} byte limit; skipping",
            file=sys.stderr,
        )
        return None

    key = entry_key(show, season, episode_title)
    prior_status = prior.get("status") if prior else None
    floor = _higher_status(status, prior_status)
    digest = content_hash(ass_text, srt_hash_text)
    try:
        if backfill:
            reason = _protection(out_root, prior)
            if reason:
                raise _KeepPublished(reason)
        prior_record, problem = _read_record(out_root, prior)
        if problem:
            raise _KeepPublished(problem)
        subtitle = _subtitle_hashes(ass_bytes, srt_bytes)
        record = _next_record(stem, key, prior, prior_record, subtitle, ass_text, srt_hash_text, store, seed=not backfill)
        if backfill:
            label = _backfill_status(stem, store)
        elif record is None:
            label = _status_for_episode(stem, store, floor)
        else:
            label = review_record.manifest_status(record)
        if prior and prior.get("origin") == "contributed":
            # A verdict can settle a line the published file already holds: count it there too, or it would only
            # ever raise this export's score.
            settled = _check_published_lines(stem, out_root, key, prior, store)
            theirs = review_record.load_record(settled[0]) if settled else prior_record
            _keep_contributed(prior, theirs, record, _removed_spans(stem, store))
        if prior and prior.get("sha256") != digest:
            if prior_status == "reviewed":
                raise _KeepPublished("it is reviewed and the new export differs")
            unchecked = record is None or review_record.manifest_status(record) == "unreviewed"
            if prior_status == "partially_reviewed" and unchecked:
                raise _KeepPublished("it is partially_reviewed and no line of the new export is known to be checked")
    except _KeepPublished as exc:
        print(f"export: {episode_title}: keeping the published files: {exc}", file=sys.stderr)
        return None
    status = _higher_status(floor, label)
    record_bytes, pointer = (None, None) if record is None else _record_file(key, record)

    try:
        os.makedirs(out_dir, exist_ok=True)
    except OSError as exc:
        print(f"export: {episode_title}: refusing output path: {exc}", file=sys.stderr)
        return None

    try:
        published_backup = _snapshot_published_targets(out_root, show, season, episode_title)
    except OSError as exc:
        print(
            f"export: {episode_title}: cannot snapshot published files: {exc}; keeping existing published files",
            file=sys.stderr,
        )
        return None
    temp_xz = None
    temp_srt = None
    temp_record = None
    try:
        try:
            if compressed is not None:
                temp_xz = _write_temp_bytes(ass_xz_path, compressed)
            if srt_bytes is not None:
                temp_srt = _write_temp_bytes(srt_path, srt_bytes)
            if record_bytes is not None:
                temp_record = _write_temp_bytes(record_path, record_bytes)
        except OSError as exc:
            print(
                f"export: {episode_title}: cannot write output: {exc}; keeping existing published files",
                file=sys.stderr,
            )
            return None
        try:
            if temp_xz is not None:
                os.replace(temp_xz, ass_xz_path)
                temp_xz = None
            if temp_srt is not None:
                os.replace(temp_srt, srt_path)
                temp_srt = None
            if temp_record is not None:
                os.replace(temp_record, record_path)
                temp_record = None
        except OSError as exc:
            print(
                f"export: {episode_title}: cannot publish output: {exc}; restoring existing published files",
                file=sys.stderr,
            )
            _restore_published_targets(published_backup)
            print(f"export: {episode_title}: keeping existing published files", file=sys.stderr)
            return None
    finally:
        if temp_xz is not None:
            _remove_quietly(temp_xz)
        if temp_srt is not None:
            _remove_quietly(temp_srt)
        if temp_record is not None:
            _remove_quietly(temp_record)
    try:
        _remove_quietly(legacy_ass_path)
        if compressed is None:
            _remove_quietly(ass_xz_path)

        rel_base = f"subtitles/{show}/{season}/{episode_title}"
        files = {
            "ass": (
                {
                    "path": rel_base + ASS_SUFFIX,
                    "sha256": _sha256_bytes(compressed),
                    "uncompressed_sha256": _sha256_bytes(ass_bytes),
                }
                if compressed is not None
                else None
            ),
            "srt": ({"path": rel_base + SRT_SUFFIX, "sha256": _sha256_bytes(srt_bytes)} if srt_bytes is not None else None),
        }
        return manifest_entry(
            stem,
            show,
            season,
            episode_title,
            probe(video),
            status=status,
            sha256=digest,
            source=source_fingerprint(stem),
            files=files,
            review=pointer,
        )
    except BaseException:
        _restore_published_targets(published_backup)
        raise


def read_manifest(path: str) -> dict:
    """The previous publish, keyed by `entry_key`. {} when there is no manifest yet or it
    cannot be parsed. `main` refuses a manifest that is there but cannot be parsed before
    calling this, so published entries are never treated as absent."""
    try:
        with open(path, encoding="utf-8") as f:
            entries = json.load(f)
    except (OSError, ValueError):
        return {}
    if not isinstance(entries, list):
        return {}
    out = {}
    for e in entries:
        if isinstance(e, dict) and e.get("episode_title"):
            out[entry_key(e.get("show", ""), e.get("season", ""), e["episode_title"])] = e
    return out


def _manifest_is_readable(path: str) -> bool:
    """False only for a manifest that is there and is not a list."""
    try:
        with open(path, encoding="utf-8") as f:
            return isinstance(json.load(f), list)
    except FileNotFoundError:
        return True
    except (OSError, ValueError):
        return False


def _episode_card_texts(stem: str) -> list:
    """The original dialogue lines in this episode's conf.json, or [] when it is unreadable."""
    try:
        with open(out_path(stem + CONF_SUFFIX), encoding="utf-8") as f:
            cards = json.load(f)
    except (OSError, ValueError):
        return []
    if not isinstance(cards, list):
        return []
    return [
        card["text"] for card in cards if isinstance(card, dict) and isinstance(card.get("text"), str) and card["text"].strip()
    ]


def _episode_tail(identity) -> tuple:
    """The season/episode suffix that identifies an episode inside one show's store."""
    raw = str(identity or "").replace("\\", "/").rstrip("/")
    parts = [part for part in raw.split("/") if part not in ("", ".")]
    if not parts:
        return ()
    return tuple(parts[-2:]) if len(parts) >= 2 else (parts[0],)


def _entry_applies_to_episode(entry: dict, stem: str) -> bool:
    """Whether a stored verdict entry names this episode, or is a legacy show-wide ruling.

    New verdicts carry `episode`; legacy entries without one keep their text match across
    the show (the same scoping rule as `decisions._same_episode`)."""
    if not isinstance(entry, dict):
        return False
    episode = str(entry.get("episode") or "").strip()
    if not episode:
        return True
    tail = _episode_tail(episode)
    return bool(tail) and tail == _episode_tail(stem)


def _entry_line_start(entry: dict) -> float | None:
    value = entry.get("line_start") if isinstance(entry, dict) else None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    value = float(value)
    return value if math.isfinite(value) else None


def _entry_applies_to_card(entry: dict, stem: str, start: float | None) -> bool:
    if not _entry_applies_to_episode(entry, stem):
        return False
    entry_start = _entry_line_start(entry)
    if entry_start is None or start is None:
        return True
    return abs(entry_start - float(start)) <= 0.001


def _queue_items(stem: str) -> list:
    """`unresolved.items` for a read-only path: it creates the queue's OUTPUT_ROOT directory, so
    do not ask it for a queue that is not there."""
    queue = stem + unresolved.SUFFIX
    if out_path(queue) != queue and not os.path.exists(out_path(queue)):
        return []
    return unresolved.items(stem)


def episode_verdict_count(stem: str, store: dict) -> int:
    """How many lines a human has judged in this episode.

    A legacy show-wide verdict (no `episode`) applies by ORIGINAL text (`decisions.for_orig`)
    to every card in the episode's conf.json and every queued line, so it counts even when
    the verdict settled the line before any queue entry existed, or when she never opened
    that episode. A verdict scoped to an episode counts only in that episode, and an
    episode-scoped removal counts only for the episode it names. Kept as the single rule for
    this question so it can change without touching the export path."""
    if not isinstance(store, dict):
        return 0
    texts = _episode_card_texts(stem)
    texts.extend(
        text
        for entry in _queue_items(stem)
        if isinstance(entry, dict)
        for text in [entry.get("original_text")]
        if isinstance(text, str) and text.strip()
    )
    judged_lines = {
        decisions.key(text)
        for text in texts
        if any(_entry_applies_to_episode(entry, stem) for entry in decisions.for_orig(store, text))
    }
    return len(judged_lines) + len(decisions.removals_for(store, stem))


def _episode_cards(stem: str) -> list:
    """The raw card list from this episode's conf.json, or [] when unreadable."""
    try:
        with open(out_path(stem + CONF_SUFFIX), encoding="utf-8") as f:
            cards = json.load(f)
    except (OSError, ValueError):
        return []
    return cards if isinstance(cards, list) else []


def _settled_wording(entry: dict, orig: str) -> str | None:
    """The text a verdict says the line should read: the original for `reject`."""
    verdict = entry.get("verdict") if isinstance(entry, dict) else None
    if verdict == "reject":
        return orig
    if verdict == "correct":
        wording = entry.get("text")
    elif verdict == "force":
        wording = entry.get("text") or entry.get("proposed")
    elif verdict == "accept":
        wording = entry.get("proposed") or entry.get("text")
    else:
        return None
    return wording if isinstance(wording, str) else None


def _match_view(store: dict) -> dict:
    """The store as the ruling resolver should see it when the wording is only MATCHED against
    published text: an old `accept`/`force` without stored wording is matched by its proposal."""
    view = dict(store)
    for name in ("decisions", "card_rulings"):
        view[name] = [
            dict(e, text=e.get("proposed"))
            if isinstance(e, dict) and e.get("verdict") in ("accept", "force") and not str(e.get("text") or "").strip()
            else e
            for e in store.get(name, [])
        ]
    return view


def _ruling_in_force(stem: str, view: dict, orig: str, start, end) -> dict | None:
    """The one verdict that decides this card now, or None when there is none or it is ambiguous.

    A ruling made on this card or scoped to this episode comes first (`decisions.ruling_for_card`);
    only without one does a legacy verdict with no episode apply. A tie at the newest date
    decides nothing; undated legacy verdicts count only when their wording agrees."""
    ruling = decisions.ruling_for_card(view, orig, stem, start, end)
    if ruling is None:
        legacy = [
            e
            for e in decisions.for_orig(view, orig)
            if not str(e.get("episode") or "").strip() and _entry_applies_to_card(e, stem, start)
        ]
        if legacy and all(_verdict_at(e) is None for e in legacy):
            wordings = {decisions.key(_settled_wording(e, orig) or "") for e in legacy}
            return legacy[0] if len(wordings) == 1 and "" not in wordings else None
        ruling = decisions._resolve_ruling_entries(legacy)
    return ruling["entry"] if ruling and ruling["resolved"] else None


def _changed_wording(entry: dict, orig: str) -> str | None:
    """The wording of an applying verdict when it differs from the original ASR text.

    `reject` keeps the original text and never qualifies. `correct` ships the human's typed
    text; `force` ships its stored wording (falling back to the model proposal for old
    entries); `accept` ships the model proposal the human approved. Returns None when the
    verdict does not change the line."""
    if not isinstance(entry, dict) or entry.get("orig") != decisions.key(orig) or entry.get("verdict") == "reject":
        return None
    wording = _settled_wording(entry, orig)
    if wording is None:
        return None
    key = decisions.key(wording)
    return wording if key and key != decisions.key(orig) else None


def _verdict_at(entry: dict) -> float | None:
    value = entry.get("at") if isinstance(entry, dict) else None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    value = float(value)
    return value if math.isfinite(value) else None


def _delivered_time(stamp: dict | None) -> float | None:
    """When the delivered file was produced, as the stamp recorded it: the video mtime for
    mux deliveries, the delivered sidecar mtime for sidecar deliveries."""
    if not isinstance(stamp, dict):
        return None
    key = "sidecar_mtime" if stamp_mode(stamp) == "sidecar" else "mtime"
    value = stamp.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    value = float(value)
    return value if math.isfinite(value) else None


def _delivered_sidecar_text(stem: str, stamp: dict | None) -> str | None:
    """The owned sidecar's decoded text for a sidecar stamp, or None if unreadable/foreign."""
    if not isinstance(stamp, dict) or stamp_mode(stamp) != "sidecar":
        return None
    paths = delivered_sidecar_paths(stem, stamp)
    if not paths:
        return None
    try:
        fd = os.open(paths[0], os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    except OSError:
        return None
    try:
        st = os.fstat(fd)
        if stamp.get("sidecar_size") != st.st_size or stamp.get("sidecar_mtime") != st.st_mtime:
            return None
        with os.fdopen(fd, "rb") as handle:
            fd = -1
            return handle.read().decode("utf-8", errors="replace")
    except OSError:
        return None
    finally:
        if fd != -1:
            os.close(fd)


def _delivered_sidecar_events(delivered_text: str | None) -> list:
    """Parse a delivered sidecar into `(start_s, end_s, text)` events, or [] if unreadable.

    pysubs2 parses both ASS and SRT sidecars, so the wording check can use the real event
    times instead of searching the whole file. A sidecar that cannot be parsed yields no
    events: fail closed, never match a whole-file or metadata string."""
    if not delivered_text:
        return []
    try:
        subs = pysubs2.SSAFile.from_string(delivered_text)
    except Exception:
        return []
    events = []
    for ev in subs:
        try:
            start = float(ev.start) / 1000.0
            end = float(ev.end) / 1000.0
        except (TypeError, ValueError):
            continue
        if end <= start:
            continue
        events.append((start, end, ev.text or ""))
    return events


def _card_time_range(card) -> tuple:
    """The conf card's `(start, end)` in seconds, or (None, None) when invalid/absent."""
    if not isinstance(card, dict):
        return None, None
    values = []
    for key in ("start", "end"):
        value = card.get(key)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return None, None
        value = float(value)
        if not math.isfinite(value):
            return None, None
        values.append(value)
    start, end = values
    return (start, end) if end > start else (None, None)


def _delivered_event_matches_wording(events: list, card_start: float | None, card_end: float | None, wording: str) -> bool:
    """True when the delivered sidecar event overlapping the named card carries the wording.

    ASS override tags are stripped and hard line breaks become spaces (SRT wraps are already
    whitespace). The folded event text must equal the human wording, using the same
    case/apostrophe/whitespace fold `decisions.key` applies; another event carrying the same
    wording does not count."""
    key = decisions.key(wording)
    if not key or card_start is None or card_end is None or not events:
        return False
    for start, end, text in events:
        if not (start < card_end and end > card_start):
            continue
        cleaned = re.sub(r"\{[^}]*\}", "", text).replace("\\N", " ").replace("\\n", " ")
        if decisions.key(cleaned) == key:
            return True
    return False


def _verdict_applies(
    entry: dict,
    orig: str,
    delivered_time: float | None,
    delivered_events: list,
    card_start: float | None,
    card_end: float | None,
    *,
    removal: bool = False,
) -> bool:
    """A changing verdict counts only when it demonstrably reached the delivered file: either
    it was recorded no later than that file's recorded delivery time, or for wording verdicts
    the delivered sidecar event overlapping the named card carries the wording. Removals have
    no wording to match and rely on the timestamp."""
    if removal:
        at = _verdict_at(entry)
        return at is not None and delivered_time is not None and at <= delivered_time + 1e-6
    wording = _changed_wording(entry, orig)
    if wording is None:
        return False
    at = _verdict_at(entry)
    if at is not None and delivered_time is not None and at <= delivered_time + 1e-6:
        return True
    return _delivered_event_matches_wording(delivered_events, card_start, card_end, wording)


def episode_text_changed_by_review(
    stem: str, store: dict | None, stamp: dict | None = None, delivered_text: str | None = None
) -> bool:
    """True when a human verdict changed a line this episode carries AND that change is
    demonstrably in the delivered file being published.

    Matches show-wide verdicts on the ORIGINAL text of cards in conf.json and queued lines
    (the same identity `episode_verdict_count` uses), plus an episode-scoped removal only
    when it matches one of this episode's cards. A rejection changes nothing and does not
    qualify. A verdict recorded after the delivered file's recorded time does not qualify
    unless its wording is on the delivered sidecar event overlapping the card it names."""
    if not isinstance(store, dict):
        return False
    if stamp is None:
        stamp = read_stamp(stem + STAMP_SUFFIX)
    delivered_time = _delivered_time(stamp)
    if delivered_text is None:
        delivered_text = _delivered_sidecar_text(stem, stamp)
    delivered_events = _delivered_sidecar_events(delivered_text)
    candidates = []
    for card in _episode_cards(stem):
        if isinstance(card, dict) and isinstance(card.get("text"), str) and card["text"].strip():
            start, end = _card_time_range(card)
            candidates.append((card["text"], start, end))
    # A queued copy of a conf card carries no timing; the card itself decides that line.
    carded = {decisions.key(text) for text, _start, _end in candidates}
    candidates.extend(
        (text, None, None)
        for entry in _queue_items(stem)
        if isinstance(entry, dict)
        for text in [entry.get("original_text")]
        if isinstance(text, str) and text.strip() and decisions.key(text) not in carded
    )
    view = _match_view(store)
    seen = set()
    for text, start, end in candidates:
        key = decisions.key(text)
        if not key:
            continue
        marker = (key, start, end)
        if marker in seen:
            continue
        seen.add(marker)
        entry = _ruling_in_force(stem, view, text, start, end)
        if entry and _verdict_applies(entry, text, delivered_time, delivered_events, start, end):
            return True
    removals = decisions.removals_for(store, stem)
    if removals:
        cards = _episode_cards(stem)
        if cards:
            for removal in removals:
                removed, _unmatched = decisions.match_removals_to_cards([removal], cards)
                if removed and _verdict_applies(removal, "", delivered_time, delivered_events, None, None, removal=True):
                    return True
    return False


def _backfill_status(stem: str, store: dict | None) -> str:
    """Status for an episode published by the backfill: never reviewed."""
    return "partially_reviewed" if (store is not None and episode_verdict_count(stem, store)) else "unreviewed"


def _status_for_episode(stem: str, store, prior_status) -> str:
    """Review status for one episode. `reviewed` is never lowered, and when the decision
    store did not load (`store is None`) the existing status is kept rather than relabelled
    from an empty fallback; recomputation happens only from a loaded store."""
    prior_status = prior_status if isinstance(prior_status, str) and prior_status else "unreviewed"
    if prior_status == "reviewed":
        return "reviewed"
    if store is None:
        return prior_status
    return "partially_reviewed" if episode_verdict_count(stem, store) else "unreviewed"


def _published_files_exist(out_root: str, entry: dict) -> bool:
    """True while the repository still carries either file for this manifest entry."""
    show, season, title = entry.get("show", ""), entry.get("season", ""), entry.get("episode_title", "")
    for suffix in (SRT_SUFFIX, ASS_SUFFIX, LEGACY_ASS_SUFFIX):
        try:
            path = _safe_join_under(out_root, show, season, title + suffix)
        except ValueError:
            continue
        if os.path.exists(path):
            return True
    return False


def plan_export(stems: list, out_root: str, published: dict, *, store=None, persist=None, **kw) -> tuple:
    """(entries, stats). Exports each stem and classifies it against the previous manifest.

    `unchanged` episodes are skipped BEFORE the ffprobe/ffmpeg extraction: their muxed video
    carries the same stamp fingerprint it did at the last publish, so the content cannot
    have moved. That is what makes a periodic sweep cheap on the ~99% of runs where nothing
    was re-muxed. A verdict recorded since then can still check a published line, read from
    the published files themselves.

    `rederived` means the video WAS re-muxed but the published bytes came out identical --
    the case a TEXT_VERSION bump creates for every show it does not actually affect. Those
    keep their existing files and produce no repository churn. A status is never lowered, and
    a missing/unreadable store (`store is None`) never relabels anything.

    A per-episode error (for example an unreadable review queue) is caught and counted as
    `skipped`, leaving that episode's published files and manifest entry untouched. When
    `persist` is given it is called with the current full manifest after every episode lands
    (and after stale entries are dropped); if it raises, the files changed for that episode
    are restored before the exception propagates."""
    entries, stats = (
        [],
        {
            "new": 0,
            "updated": 0,
            "rederived": 0,
            "unchanged": 0,
            "skipped": 0,
            "duplicate": 0,
            "retained": 0,
        },
    )
    published_once = set()
    manifest_map = dict(published)
    blocked = _blocked_keys(out_root)
    # Sorted, because two encodes of one episode publish ONE name and the walk order must
    # not decide which: an alternating winner republishes the pair on every sweep forever.
    for stem in sorted(stems):
        try:
            key = entry_key(
                show_for(stem),
                os.path.basename(os.path.dirname(stem)),
                published_title(os.path.basename(stem)),
            )
        except Exception as exc:
            print(f"export: skipping {stem}: {exc}", file=sys.stderr)
            stats["skipped"] += 1
            continue
        if _is_blocked(key, blocked):
            print(f"export: {key}: {BLOCKED}", file=sys.stderr)
            stats["skipped"] += 1
            continue
        if key in published_once:
            # A second library file for an episode already published this run -- they differ
            # only in release tags, which is exactly what published_title drops. Measured
            # 2026-09-04: 19 such titles across 38 files, all `[JA+EN]` re-releases.
            stats["duplicate"] += 1
            continue
        prior = published.get(key)
        try:
            source = source_fingerprint(stem)
        except Exception as exc:
            print(f"export: skipping {stem}: {exc}", file=sys.stderr)
            stats["skipped"] += 1
            continue
        if prior and prior.get("source") and prior["source"] == source:
            try:
                checked = _check_published_lines(stem, out_root, key, prior, store)
                if checked is not None:
                    data, updated_entry = checked
                    snapshot = _snapshot_published_targets(out_root, prior["show"], prior["season"], prior["episode_title"])
            except Exception as exc:
                print(f"export: skipping {stem}: {exc}", file=sys.stderr)
                stats["skipped"] += 1
                continue
            published_once.add(key)
            if checked is None:
                entries.append(prior)
                stats["unchanged"] += 1
                continue
            new_map = dict(manifest_map)
            new_map[key] = updated_entry
            try:
                path = _safe_join_under(out_root, prior["show"], prior["season"], prior["episode_title"] + REVIEW_SUFFIX)
                os.replace(_write_temp_bytes(path, data), path)
                if persist is not None:
                    persist(list(new_map.values()))
            except BaseException:
                _restore_published_targets(snapshot)
                raise
            manifest_map = new_map
            entries.append(updated_entry)
            stats["updated"] += 1
            continue
        show = show_for(stem)
        season = os.path.basename(os.path.dirname(stem))
        title = published_title(os.path.basename(stem))
        try:
            snapshot = _snapshot_published_targets(out_root, show, season, title)
        except Exception as exc:
            print(f"export: skipping {stem}: {exc}", file=sys.stderr)
            stats["skipped"] += 1
            continue
        try:
            entry = export_episode(stem, out_root, store=store, prior=prior, **kw)
        except PublishedFilesRestoreError:
            raise
        except Exception as exc:
            print(f"export: skipping {stem}: {exc}", file=sys.stderr)
            _restore_published_targets(snapshot)
            stats["skipped"] += 1
            continue
        if entry is None:
            # export_episode rolls back its own partial replace and leaves existing files
            # untouched on every early skip; restoring here would churn inodes/mtimes.
            # The key is deliberately NOT claimed: an episode this encode cannot export
            # leaves the other encode free to try.
            stats["skipped"] += 1
            continue
        new_map = dict(manifest_map)
        new_map[key] = entry
        if persist is not None:
            try:
                persist(list(new_map.values()))
            except BaseException:
                _restore_published_targets(snapshot)
                raise
        manifest_map = new_map
        published_once.add(key)
        if not prior:
            stats["new"] += 1
        elif prior.get("sha256") == entry["sha256"]:
            stats["rederived"] += 1
        else:
            stats["updated"] += 1
        entries.append(entry)

    # An episode this run could not export is not thereby unpublished. The manifest
    # describes what the REPOSITORY carries, and its files are still sitting there --
    # measured 2026-09-04, when a library gone stale against a TEXT_VERSION bump qualified
    # nothing and emptied a manifest covering 48 episodes whose 96 files were untouched.
    # An entry is dropped only once its files are actually gone.
    dropped = False
    for key, prior in published.items():
        if key in published_once:
            continue
        if _published_files_exist(out_root, prior):
            entries.append(prior)
            stats["retained"] += 1
        elif key in manifest_map:
            manifest_map.pop(key, None)
            dropped = True
    if dropped and persist is not None:
        persist(list(manifest_map.values()))
    return entries, stats


def _backfill_blocked_reason(stem: str, sidecar_path: str | None, video: str | None = None) -> str | None:
    """Why an otherwise-candidate backfill episode is not provably a finished DubTitlerr
    delivery, or None when the evidence holds.

    A fail marker, a pending-delivery marker for the current video, or a failed/refused stage
    blocks every candidate. A sidecar additionally needs the pipeline's own finished `mux: ok`
    stage, must not be newer than that record (a queued rebuild after review_apply/reopen/
    reapply_glossary), and must have no pending unresolved queue entries. An embedded own
    track is its own finished-delivery proof."""
    if os.path.lexists(stem + FAIL_SUFFIX):
        return f"episode has a {FAIL_SUFFIX} marker; skipped"
    if video is not None and pending_matches(stem, video):
        return "episode has a pending-delivery marker for the current video; skipped"
    bad = failed_stage(stem)
    if bad:
        rec = read_stages(stem).get(bad, {})
        outcome = rec.get("outcome", "unknown") if isinstance(rec, dict) else "unknown"
        return f"stage {bad} is {outcome}, not finished; skipped"
    if sidecar_path is None:
        return None
    stages = read_stages(stem)
    mux = stages.get("mux") if isinstance(stages, dict) else None
    if not isinstance(mux, dict) or mux.get("outcome") != "ok":
        return "sidecar has no finished mux stage record; skipped"
    mux_at = _verdict_at(mux)
    if mux_at is None:
        return "mux stage record has no timestamp; skipped"
    for path in _own_sidecar_paths(stem):
        try:
            sidecar_mtime = os.stat(path).st_mtime
        except OSError:
            return "sidecar cannot be stat'ed; skipped"
        if sidecar_mtime > mux_at:
            return f"own sidecar {os.path.basename(path)} is newer than its last finished mux stage (queued rebuild); skipped"
    pending = unresolved.pending(stem, entries=_queue_items(stem))
    if pending:
        return f"sidecar has {len(pending)} unresolved queue entr(ies); skipped"
    return None


def _backfill_row(show: str, episode: str, why: str, status: str, stem: str) -> dict:
    return {"show": show, "episode": episode, "why": why, "status": status, "stem": stem}


def backfill_candidates(
    show: str,
    media_root: str,
    store: dict | None = None,
    *,
    stream_probe=None,
    out_root: str | None = None,
    published: dict | None = None,
) -> list:
    """Every unstamped episode in `show` carrying our own sidecar or Dubtitles track, plus
    any unstamped episode whose subtitle track cannot be shown to be ours (listed with
    status `skipped`). Never writes; a dry run calls this alone.

    Episodes with any .dubtitles.done record -- including shared-origin downloads and stamps
    describing other work -- are excluded before any track probe, so downloaded subtitles
    stay skipped. A foreign sidecar at a name that is not our delivery suffix is not a
    candidate either. With ``out_root`` and ``published``, a candidate whose published entry
    carries human review is listed as `skipped`."""
    if stream_probe is None:
        stream_probe = subtitle_stream_infos
    try:
        show_dir = _safe_join_under(media_root, show)  # the same one-show walk as completed_episodes
    except ValueError:
        return []
    videos = {}
    for root, _dirs, files in _walk_show(show_dir):
        for filename in files:
            stem_name, ext = os.path.splitext(filename)
            lower_ext = ext.lower()
            if lower_ext not in VIDEO_EXTS:
                continue
            stem = os.path.join(root, stem_name)
            if show_for(stem) != show:
                continue
            old = videos.get(stem)
            if old is None or VIDEO_EXTS.index(lower_ext) < VIDEO_EXTS.index(os.path.splitext(old)[1].lower()):
                videos[stem] = os.path.join(root, filename)
    rows = []
    for stem in sorted(videos):
        if os.path.lexists(stem + STAMP_SUFFIX):
            continue
        episode = published_title(os.path.basename(stem))
        try:
            sidecar = _backfill_sidecar(stem)
            if sidecar is not None:
                blocked = _backfill_blocked_reason(stem, sidecar, videos[stem])
                if blocked is not None:
                    why = f"no .dubtitles.done record; {blocked}"
                    rows.append(_backfill_row(show, episode, why, "skipped", stem))
                    continue
                why = f"no .dubtitles.done record; finished own sidecar {os.path.basename(sidecar)}"
                rows.append(_backfill_row(show, episode, why, _backfill_status(stem, store), stem))
                continue
            blocked = _backfill_blocked_reason(stem, None, videos[stem])
            if blocked is not None:
                why = f"no .dubtitles.done record; {blocked}"
                rows.append(_backfill_row(show, episode, why, "skipped", stem))
                continue
            streams = stream_probe(videos[stem])
            if streams is None:
                why = "no .dubtitles.done record; cannot inspect subtitle tracks (ffprobe failed); skipped"
                rows.append(_backfill_row(show, episode, why, "skipped", stem))
                continue
            own = [s for s in streams if _stream_is_our_dubtitles(s)]
            if own:
                why = f"no .dubtitles.done record; own embedded Dubtitles track {own[0].get('index')}"
                rows.append(_backfill_row(show, episode, why, _backfill_status(stem, store), stem))
                continue
            if streams:
                described = ", ".join(
                    f"track {s.get('index')} title {((s.get('tags') or {}).get('title') or 'untitled').strip()!r}"
                    for s in streams
                )
                why = (
                    f"no .dubtitles.done record; subtitle {described} cannot be shown to be "
                    "DubTitlerr's own (title is not Dubtitles); skipped"
                )
                rows.append(_backfill_row(show, episode, why, "skipped", stem))
        except Exception as exc:
            why = f"no .dubtitles.done record; cannot be checked ({exc}); skipped"
            rows.append(_backfill_row(show, episode, why, "skipped", stem))
    blocked = _blocked_keys(out_root) if out_root else set()
    for row in rows:
        key = entry_key(show, os.path.basename(os.path.dirname(row["stem"])), row["episode"])
        if _is_blocked(key, blocked):
            row["why"] += f"; {BLOCKED}"
            row["status"] = "skipped"
        if row["status"] == "skipped" or not published:
            continue
        reason = _protection(out_root, published.get(key))
        if reason:
            row["why"] += f"; {reason}, so it is kept"
            row["status"] = "skipped"
    rows.sort(key=lambda row: (row["show"], row["episode"], row["why"]))
    return rows


def show_has_published(show: str, out_root: str, manifest_path: str) -> bool:
    """True when the repository carries a manifest entry or any subtitle file for `show`, under any spelling of the
    name the submission job treats as the same. A manifest or directory that cannot be read raises."""
    from tools import submission_content  # late: it imports this module

    wanted = submission_content._fold(show)

    def named(folder: str, suffix: str = "") -> list:
        try:
            names = os.listdir(folder)
        except FileNotFoundError:
            return []
        return [os.path.join(folder, n) for n in names if n.endswith(suffix) and submission_content._fold(n) == wanted + suffix]

    for path in named(os.path.dirname(os.path.abspath(manifest_path)), ".json"):
        with open(path, encoding="utf-8") as f:
            if json.load(f):
                return True

    def unreadable(exc):
        raise exc

    return any(files for folder in named(out_root) for _root, _dirs, files in os.walk(folder, onerror=unreadable))


def preview_backfill(rows: list, *, store=None, **kw) -> None:
    """Run the real export of `rows` into a throwaway directory and mark each row with what it would push: its
    `files`, or status `skipped` with the reason the export refused it."""
    with tempfile.TemporaryDirectory(prefix="dubtitlerr-backfill-preview-") as scratch:
        out_root = os.path.join(scratch, "subtitles")
        for row in sorted(rows, key=lambda r: (r["stem"], r["why"])):  # plan_backfill's order, so the same encode wins
            if row["status"] == "skipped":
                continue
            stem = row["stem"]
            show, season = show_for(stem), os.path.basename(os.path.dirname(stem))
            title = published_title(os.path.basename(stem))
            if os.path.exists(os.path.join(out_root, show, season, title + SRT_SUFFIX)) or os.path.exists(
                os.path.join(out_root, show, season, title + ASS_SUFFIX)
            ):
                row["status"] = "skipped"
                row["why"] += "; another file of this episode has the same published name"
                continue
            said = io.StringIO()
            try:
                with contextlib.redirect_stderr(said):
                    entry = export_episode(stem, out_root, store=store, backfill=True, **kw)
            except Exception as exc:
                entry = None
                print(exc, file=said)
            if entry is None:
                reasons = said.getvalue().strip().splitlines()
                row["status"] = "skipped"
                row["why"] += f"; the export refuses it: {reasons[-1] if reasons else 'no subtitle to export'}"
                continue
            row["status"] = entry["status"]
            paths = [info["path"] for info in (entry.get("files") or {}).values() if info]
            if entry.get("review"):
                paths.append(entry["review"]["path"])
            row["files"] = ", ".join(paths)


def format_backfill_list(rows: list) -> str:
    """Human-readable pipe table of the fields the user reads before a real run."""
    columns = ["show", "episode", "why", "status", "files"]
    lines = [" | ".join(columns)]
    if not rows:
        lines.append("backfill: no candidates")
        return "\n".join(lines)
    for row in rows:
        cells = []
        for key in columns:
            cell = str(row.get(key, "")).replace("|", "/").replace("\n", " ").strip()
            cells.append(cell)
        lines.append(" | ".join(cells))
    return "\n".join(lines)


def plan_backfill(rows: list, out_root: str, published: dict, *, store=None, persist=None, **kw) -> tuple:
    """(entries, stats). Export only the publishable backfill candidates, retaining prior
    manifest entries whose published files still exist. An entry with human review is never
    touched; a new record starts with no checked line, and nothing is published as reviewed.

    Errors, rollback and ``persist`` work as in `plan_export`."""
    entries = []
    stats = {
        "new": 0,
        "updated": 0,
        "rederived": 0,
        "unchanged": 0,
        "skipped": 0,
        "duplicate": 0,
        "retained": 0,
    }
    published_once = set()
    manifest_map = dict(published)
    blocked = _blocked_keys(out_root)
    for row in sorted(rows, key=lambda r: (r.get("stem", ""), r.get("why", ""))):
        stem = row.get("stem")
        if not stem:
            stats["skipped"] += 1
            continue
        show, season = show_for(stem), os.path.basename(os.path.dirname(stem))
        title = published_title(os.path.basename(stem))
        key = entry_key(show, season, title)
        if _is_blocked(key, blocked):
            print(f"export: {key}: {BLOCKED}", file=sys.stderr)
            stats["skipped"] += 1
            continue
        if row.get("status") == "skipped":
            stats["skipped"] += 1
            continue
        if key in published_once:
            stats["duplicate"] += 1
            continue
        prior = published.get(key)
        try:
            snapshot = _snapshot_published_targets(out_root, show, season, title)
        except Exception as exc:
            print(f"export: skipping {stem}: {exc}", file=sys.stderr)
            stats["skipped"] += 1
            continue
        try:
            entry = export_episode(stem, out_root, store=store, backfill=True, prior=prior, **kw)
        except PublishedFilesRestoreError:
            raise
        except Exception as exc:
            print(f"export: skipping {stem}: {exc}", file=sys.stderr)
            _restore_published_targets(snapshot)
            stats["skipped"] += 1
            continue
        if entry is None:
            stats["skipped"] += 1
            continue
        published_once.add(key)
        if prior and all(prior.get(field) == entry.get(field) for field in ("status", "sha256", "source", "files", "review")):
            entries.append(prior)
            stats["unchanged"] += 1
            continue
        new_map = dict(manifest_map)
        new_map[key] = entry
        if persist is not None:
            try:
                persist(list(new_map.values()))
            except BaseException:
                _restore_published_targets(snapshot)
                raise
        manifest_map = new_map
        entries.append(entry)
        stats["updated" if prior else "new"] += 1
    for key, prior in published.items():
        if key in published_once or not _published_files_exist(out_root, prior):
            continue
        entries.append(prior)
        stats["retained"] += 1
    return entries, stats


def _load_decision_store(show: str, decisions_dir: str):
    """Load the show's verdict store; return None (with a warning) when it did not load.

    `decisions.load` deliberately falls back to {} for missing, unreadable or corrupt stores.
    That fallback is right for not failing the run, but using it here would relabel every
    `partially_reviewed` episode as `unreviewed` and commit the downgrade. Returning None
    distinguishes "no verdicts" from "could not read the verdicts"; plan_export recomputes
    status only from a loaded store and otherwise keeps existing statuses unchanged."""
    path = decisions.path_for(show, decisions_dir)
    reason = None
    try:
        with open(path, encoding="utf-8") as f:
            doc = json.load(f)
    except FileNotFoundError:
        reason = "missing"
    except (OSError, ValueError) as exc:
        reason = str(exc)
    else:
        if not isinstance(doc, dict):
            reason = "not a JSON object"
        elif "decisions" in doc and (
            not isinstance(doc["decisions"], list) or not all(isinstance(entry, dict) for entry in doc["decisions"])
        ):
            reason = "decisions is not a list of objects"
        elif "removals" in doc and (
            not isinstance(doc["removals"], list) or not all(isinstance(entry, dict) for entry in doc["removals"])
        ):
            reason = "removals is not a list of objects"
    if reason is not None:
        state = "missing" if reason == "missing" else f"unreadable ({reason})"
        print(
            f"warning: decision store {path} is {state}; keeping published review statuses unchanged",
            file=sys.stderr,
        )
        return None
    return doc


def write_manifest(path: str, entries: list) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    data = (json.dumps(entries, indent=2) + "\n").encode("utf-8")
    tmp = _write_temp_bytes(path, data)
    try:
        os.replace(tmp, path)
    except BaseException:
        _remove_quietly(tmp)
        raise


def _print_export_summary(entries: list, total: int, stats: dict) -> None:
    partially = sum(1 for e in entries if e.get("status") == "partially_reviewed")
    reviewed = sum(1 for e in entries if e.get("status") == "reviewed")
    unreviewed = len(entries) - partially - reviewed
    detail = f"{partially} partially reviewed, "
    if reviewed:
        detail += f"{reviewed} reviewed, "
    detail += f"{unreviewed} unreviewed"
    print(f"exported {len(entries)} of {total} completed episodes ({detail})")
    print(
        "  new={new} updated={updated} rederived-identical={rederived} unchanged={unchanged}"
        " skipped={skipped} duplicate-encode={duplicate} retained={retained}".format(**stats)
    )
    print(f"  republish needed: {stats['new'] + stats['updated']} episode(s)")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--show", required=True)
    parser.add_argument("--media-root", required=True)
    parser.add_argument("--out")
    parser.add_argument("--manifest")
    parser.add_argument(
        "--decisions-dir",
        default=os.environ.get("DECISIONS_DIR", "/config/decisions"),
        help="mark episodes with an applying human verdict as status=partially_reviewed",
    )
    backfill_group = parser.add_mutually_exclusive_group()
    backfill_group.add_argument(
        "--backfill",
        action="store_true",
        help="one-time opt-in export of unstamped episodes carrying our own sidecar or Dubtitles track",
    )
    backfill_group.add_argument(
        "--backfill-list",
        action="store_true",
        help="list backfill candidates and what each would push, writing nothing; needs --out and --manifest",
    )
    args = parser.parse_args(argv)
    # The list too: without them it cannot tell what is published or what the export would refuse.
    if not args.out or not args.manifest:
        parser.error("--out and --manifest are required")

    # Before anything is read or swept. Said aloud, so a dot show missing its TVDB tag is not skipped in silence.
    if _is_hidden(args.show):
        print(f"export: {args.show}: hidden folder, skipped")
        return 0

    backfilling = args.backfill or args.backfill_list
    if backfilling:
        try:
            show_dir = _safe_join_under(args.media_root, args.show)
        except ValueError:
            show_dir = ""
        if not os.path.isdir(show_dir):  # a mistyped name must not read as "nothing to backfill"
            print(f"export: {args.show}: no show folder of that name in the library", file=sys.stderr)
            return 1
        # Once, before any export: the backfill writes the manifest after each episode.
        try:
            published_already = show_has_published(args.show, args.out, args.manifest)
        except (OSError, ValueError) as exc:
            print(f"export: {args.show}: cannot tell what is published ({exc}); nothing changed", file=sys.stderr)
            return 1
        if published_already:
            print(f"export: {args.show}: already has published subtitles, so the backfill leaves it alone")
            return 0

    # read_manifest answers {} for a damaged file, which would hide every entry that must be kept.
    if not _manifest_is_readable(args.manifest):
        print(f"export: {args.show}: cannot read manifest {args.manifest}; nothing changed", file=sys.stderr)
        return 1
    store = _load_decision_store(args.show, args.decisions_dir)
    if args.backfill_list:
        published = read_manifest(args.manifest)
        try:
            rows = backfill_candidates(args.show, args.media_root, store, out_root=args.out, published=published)
            preview_backfill(rows, store=store)
        except Exception as exc:
            print(f"export: {args.show}: failed: {exc}", file=sys.stderr)
            return 1
        print(format_backfill_list(rows))
        return 0

    sweep_stale_temp_files(args.out)
    sweep_stale_temp_files(os.path.dirname(os.path.abspath(args.manifest)))
    published = read_manifest(args.manifest)
    try:
        if args.backfill:
            rows = backfill_candidates(args.show, args.media_root, store, out_root=args.out, published=published)
            entries, stats = plan_backfill(
                rows,
                args.out,
                published,
                store=store,
                persist=lambda current: write_manifest(args.manifest, current),
            )
        else:
            stems = completed_episodes(args.show, args.media_root, store=store)
            entries, stats = plan_export(
                stems,
                args.out,
                published,
                store=store,
                persist=lambda current: write_manifest(args.manifest, current),
            )
    except Exception as exc:
        print(f"export: {args.show}: failed: {exc}", file=sys.stderr)
        return 1
    # A manifest file's EXISTENCE is the claim "this show is published". Creating one for a
    # show that exported nothing makes that claim falsely -- and the publish script runs
    # this over every directory in the library, which on 2026-09-04 was 95 shows with
    # nothing to ship. An existing manifest is still rewritten, so a set that shrinks to
    # zero is recorded rather than left stale.
    try:
        if entries or os.path.exists(args.manifest):
            write_manifest(args.manifest, entries)
    except OSError as exc:
        print(f"export: {args.show}: cannot write manifest: {exc}", file=sys.stderr)
        return 1
    _print_export_summary(entries, len(stems) if not args.backfill else len(rows), stats)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
