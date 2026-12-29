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
that passes is exported with `"status": "unreviewed"` in its manifest entry, or
`"partially_reviewed"` when at least one human verdict names a line the episode contains
(queued, settled before queueing, or never opened); a manifest entry already marked
`"reviewed"` is never lowered, and a missing or unreadable decision store keeps existing
statuses unchanged with a warning rather than relabelling episodes. Nothing new is marked
complete `"reviewed"` yet, because unflagged lines may still need fixes.
The repository README says so up front. Decision 11 is untouched; export_reviewed.py's
stricter manifest remains the tool for a future reviewed release.

Per episode: the dialogue-only `.srt` and the merged `.ass` (stored compressed as
`.ass.xz`, stdlib lzma, deterministic, so the repository stays under GitHub's size
limits; the `.srt` stays readable plain text). The stamp's recorded delivery mode picks the
source, never the publisher's own `OUTPUT_MODE`: a `mux` stamp is read from the muxed
video's own "Dubtitles"-titled subtitle stream (the track mux.py wrote INTO the file); a
`sidecar` stamp is read from the delivered sidecar the stamp owns by name, size and mtime
(a delivered `.ass` also gets the dialogue `.srt` from `.dubtitles.conf.json`; a delivered
`.srt` is published as the `.srt` alone). The sidecar is opened without following symlinks
and the open file must still match the stamp's recorded size and mtime. A stamp that is
missing or unreadable at export time, or a sidecar stamp whose file is missing, symlinked or
was rewritten by somebody else, publishes nothing and never falls back to an older embedded
track. A stamp carrying any `origin` field (for example `origin: "shared"` from the public
subtitle download) belongs to somebody else's delivery and is skipped too, never exported as
this install's own work. The manifest records the published files and a hash of the subtitle
bytes.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import lzma
import os
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import decisions
import reflow
import unresolved
from common import (
    GRANDFATHER_VERSION,
    STAMP_SUFFIX,
    TEXT_VERSION,
    TRACK_NAME,
    TRANSCRIBE_VERSION,
    delivered_sidecar_paths,
    find_video,
    out_path,
    read_stamp,
    stamp_mode,
    ts_srt,
)

CONF_SUFFIX = ".dubtitles.conf.json"
ASS_SUFFIX = ".ass.xz"
LEGACY_ASS_SUFFIX = ".ass"
SRT_SUFFIX = ".srt"
GITHUB_MAX_FILE_BYTES = 100 * 1024 * 1024
XZ_PRESET = 6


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
    for suffix in (ASS_SUFFIX, SRT_SUFFIX, LEGACY_ASS_SUFFIX):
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


def _stamp_is_exportable(stamp: dict | None, video: str) -> bool:
    """True when the stamp describes this exact video, records a delivery mode this exporter
    understands, carries no foreign origin, and is current in both build tiers -- independent
    of the publisher's own OUTPUT_MODE. The stamp's mode is what was actually delivered; the
    publisher env says only what the builder would do next, and the publisher service does
    not set it."""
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
    for key, current in (("transcribe_version", TRANSCRIBE_VERSION), ("text_version", TEXT_VERSION)):
        raw = stamp.get(key, stamp.get("version", GRANDFATHER_VERSION))
        try:
            if int(raw) < current:
                return False
        except (TypeError, ValueError):
            return False
    return True


def completed_episodes(show: str, media_root: str) -> list:
    """Every stem in `show` whose stamp describes the current video, is current in both build
    tiers and records a delivery mode (mux or sidecar). ONE `os.walk`, of `media_root/<show>`
    only: the publisher calls this once per show, and review_server measures a library walk
    at 297s for 989 episodes over a network mount. A show folder that is a symlink, or a
    name that would leave the library, yields nothing."""
    try:
        show_dir = _safe_join_under(media_root, show)  # os.walk would follow a symlink given as its top
    except ValueError:
        return []
    stems = []
    for root, _dirs, files in os.walk(show_dir):
        for filename in files:
            if not filename.endswith(STAMP_SUFFIX):
                continue
            stem = os.path.join(root, filename[: -len(STAMP_SUFFIX)])
            if show_for(stem) != show:
                continue
            video = find_video(stem)
            if video is None:
                continue
            if not _stamp_is_exportable(read_stamp(stem + STAMP_SUFFIX), video):
                continue
            stems.append(stem)
    stems.sort()
    return stems


def dialogue_srt(stem: str) -> str | None:
    """The dialogue-only SRT rebuilt from `.dubtitles.conf.json`. None (never raises) when
    the file is missing or unparseable -- this runs inside a loop over hundreds of real
    episodes and one bad conf.json must not abort the batch."""
    try:
        with open(out_path(stem + CONF_SUFFIX), encoding="utf-8") as f:  # generate.py wrote it through out_for()
            cards = json.load(f)
    except (OSError, ValueError):
        return None
    try:
        blocks = [
            f"{i}\n{ts_srt(c['start'])} --> {ts_srt(c['end'])}\n{reflow.wrap_balance(c['text'])}\n"
            for i, c in enumerate(cards, 1)
        ]
    except (KeyError, TypeError):
        return None
    return "\n".join(blocks)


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


def dubtitles_stream_index(video: str, run=subprocess.run) -> int | None:
    """The stream index of the muxed video's own TRACK_NAME-titled subtitle stream, or
    None when it isn't there (the episode's video predates a successful mux)."""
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
        for s in streams:
            if (s.get("tags") or {}).get("title") == TRACK_NAME:
                return s.get("index")
        return None
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        return None


def extract_ass(video: str, stream_index: int, out_path: str, run=subprocess.run) -> bool:
    """Thin, fully mockable wrapper around the ffmpeg extraction call. Never raises."""
    try:
        result = run(
            ["ffmpeg", "-y", "-v", "error", "-i", video, "-map", f"0:{stream_index}", out_path],
            capture_output=True,
            text=True,
            timeout=60,
            stdin=subprocess.DEVNULL,
        )
        return result.returncode == 0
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
) -> dict:
    return {
        "show": show,
        "season": season,
        "episode_title": episode_title,
        "duration_seconds": duration,
        "status": status,
        "sha256": sha256,
        "source": source,
        "files": files if files is not None else {"ass": None, "srt": None},
    }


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


def export_episode(
    stem: str,
    out_root: str,
    *,
    probe=probe_duration_seconds,
    stream_finder=dubtitles_stream_index,
    extractor=extract_ass,
    status: str = "unreviewed",
) -> dict | None:
    """Export one episode's subtitles into `out_root/<show>/<season>/`. The stamp's recorded
    mode decides the source: `mux` extracts the video's TRACK_NAME stream, `sidecar` reads
    the owned delivered sidecar. A missing/unreadable stamp or unknown mode fails closed and
    returns None rather than guessing at an embedded track. None also when there is no
    subtitle stream/files to ship.

    Writes the compressed `.ass.xz` and readable `.srt` (or `.srt` alone for a delivered
    `.srt` sidecar), and returns the manifest entry carrying their content hash and file
    records. Deciding whether that hash is NEW is the caller's job (`plan_export`), because
    only the caller has the previous manifest."""
    video = find_video(stem)
    if video is None:
        return None
    show = show_for(stem)
    season = os.path.basename(os.path.dirname(stem))
    episode_title = published_title(os.path.basename(stem))
    if any(_unsafe_part(part) for part in (show, season, episode_title)):
        print(f"export: {episode_title}: refusing unsafe published path components", file=sys.stderr)
        return None

    stamp = read_stamp(stem + STAMP_SUFFIX)
    if not _stamp_is_exportable(stamp, video):
        if _stamp_is_shared(stamp):
            print(f"export: {episode_title}: refusing stamp with an origin field", file=sys.stderr)
        return None
    mode = stamp_mode(stamp)
    sidecar_path = None
    delivered_srt_bytes = None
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
        os.makedirs(out_dir, exist_ok=True)
        out_root_real = os.path.realpath(os.path.abspath(out_root))
        out_dir_real = os.path.realpath(out_dir)
        if os.path.commonpath([out_root_real, out_dir_real]) != out_root_real:
            raise ValueError(f"output directory escapes {out_root}: {out_dir}")
        ass_xz_path = _safe_join_under(out_root, show, season, episode_title + ASS_SUFFIX)
        srt_path = _safe_join_under(out_root, show, season, episode_title + SRT_SUFFIX)
        legacy_ass_path = _safe_join_under(out_root, show, season, episode_title + LEGACY_ASS_SUFFIX)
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

        srt_hash_text = dialogue_srt(stem)
        srt_bytes = srt_hash_text.encode("utf-8") if srt_hash_text is not None else None
    if srt_bytes is not None and len(srt_bytes) > GITHUB_MAX_FILE_BYTES:
        print(
            f"export: {episode_title}: .srt ({len(srt_bytes)} bytes) exceeds GitHub's "
            f"{GITHUB_MAX_FILE_BYTES} byte limit; skipping",
            file=sys.stderr,
        )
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
    try:
        try:
            if compressed is not None:
                temp_xz = _write_temp_bytes(ass_xz_path, compressed)
            if srt_bytes is not None:
                temp_srt = _write_temp_bytes(srt_path, srt_bytes)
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
            sha256=content_hash(ass_text, srt_hash_text),
            source=source_fingerprint(stem),
            files=files,
        )
    except BaseException:
        _restore_published_targets(published_backup)
        raise


def read_manifest(path: str) -> dict:
    """The previous publish, keyed by `entry_key`. {} when there is no manifest yet or it
    cannot be parsed -- a first run and an unreadable manifest both mean "publish
    everything", which is the safe direction: it over-publishes rather than silently
    withholding an episode that changed."""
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


def episode_verdict_count(stem: str, store: dict) -> int:
    """How many lines a human has judged in this episode.

    ANY episode containing a line she ruled on counts: a show-wide verdict applies by
    ORIGINAL text (`decisions.for_orig`) to every card in the episode's conf.json and every
    queued line, so it counts even when the verdict settled the line before any queue entry
    existed, or when she never opened that episode. An episode-scoped removal counts only
    for the episode it names. Kept as the single rule for this question so it can change
    without touching the export path."""
    if not isinstance(store, dict):
        return 0
    texts = _episode_card_texts(stem)
    texts.extend(
        text
        for entry in unresolved.items(stem)
        if isinstance(entry, dict)
        for text in [entry.get("original_text")]
        if isinstance(text, str) and text.strip()
    )
    judged_lines = {decisions.key(text) for text in texts if decisions.for_orig(store, text)}
    return len(judged_lines) + len(decisions.removals_for(store, stem))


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
    was re-muxed.

    `rederived` means the video WAS re-muxed but the published bytes came out identical --
    the case a TEXT_VERSION bump creates for every show it does not actually affect. Those
    keep their existing files and produce no repository churn. Review status is recomputed
    from a loaded decision store even when `source` is unchanged; a status-only change
    rewrites the manifest entry and counts as `updated`. A missing/unreadable store
    (`store is None`) never relabels anything, and `reviewed` is never lowered.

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
            prior_status = prior.get("status", "unreviewed")
            try:
                status = _status_for_episode(stem, store, prior_status)
            except Exception as exc:
                print(f"export: skipping {stem}: {exc}", file=sys.stderr)
                stats["skipped"] += 1
                continue
            if status != prior_status:
                updated_entry = dict(prior, status=status)
                new_map = dict(manifest_map)
                new_map[key] = updated_entry
                if persist is not None:
                    persist(list(new_map.values()))
                manifest_map = new_map
                entries.append(updated_entry)
                published_once.add(key)
                stats["updated"] += 1
                continue
            entries.append(prior)
            published_once.add(key)
            stats["unchanged"] += 1
            continue
        show = show_for(stem)
        season = os.path.basename(os.path.dirname(stem))
        title = published_title(os.path.basename(stem))
        try:
            status = _status_for_episode(stem, store, prior.get("status", "unreviewed") if prior else "unreviewed")
            snapshot = _snapshot_published_targets(out_root, show, season, title)
        except Exception as exc:
            print(f"export: skipping {stem}: {exc}", file=sys.stderr)
            stats["skipped"] += 1
            continue
        try:
            entry = export_episode(stem, out_root, status=status, **kw)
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


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--show", required=True)
    parser.add_argument("--media-root", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--manifest", required=True)
    parser.add_argument(
        "--decisions-dir",
        default=os.environ.get("DECISIONS_DIR", "/config/decisions"),
        help="mark episodes with an applying human verdict as status=partially_reviewed",
    )
    args = parser.parse_args(argv)
    sweep_stale_temp_files(args.out)
    sweep_stale_temp_files(os.path.dirname(os.path.abspath(args.manifest)))

    stems = completed_episodes(args.show, args.media_root)
    published = read_manifest(args.manifest)
    store = _load_decision_store(args.show, args.decisions_dir)
    try:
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
    partially = sum(1 for e in entries if e.get("status") == "partially_reviewed")
    reviewed = sum(1 for e in entries if e.get("status") == "reviewed")
    unreviewed = len(entries) - partially - reviewed
    detail = f"{partially} partially reviewed, "
    if reviewed:
        detail += f"{reviewed} reviewed, "
    detail += f"{unreviewed} unreviewed"
    print(f"exported {len(entries)} of {len(stems)} completed episodes ({detail})")
    print(
        "  new={new} updated={updated} rederived-identical={rederived} unchanged={unchanged}"
        " skipped={skipped} duplicate-encode={duplicate} retained={retained}".format(**stats)
    )
    # Only these two mean the repository content actually moved. A periodic sweep that
    # prints 0/0 here has nothing to commit, which is the normal case.
    print(f"  republish needed: {stats['new'] + stats['updated']} episode(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
