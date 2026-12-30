#!/usr/bin/env python3
"""One-off rebuild of each published ``.srt`` from the published ``.ass.xz`` (#475).

The exporter built the published ``.srt`` from ``.dubtitles.conf.json``, which is written before
repair; the published ``.ass`` is what the video carries. This takes the dialogue events of the
``.ass``, rewrites the ``.srt`` when its cues differ, and updates ``files.srt.sha256`` and the
entry's ``sha256``. It needs only a checkout of the subtitles repository: no media, no GPU.

Usage:  python3 tools/derive_published_srt.py --repo <checkout> [--apply]

Without ``--apply`` nothing is written. Run it while the publisher is not running. Each episode is
written as it is finished, so a killed run is completed by running it again.

Left untouched and reported: an ``.ass`` that is cut short (too many ``.srt`` cues have no dialogue
and are not under a song), that has no dialogue or cannot be parsed; files that do not match the
manifest's hashes; and ``reviewed`` entries or entries with a checked-lines record. A
``partially_reviewed`` entry without a record is rebuilt, keeps its status and is named.

The exit status is 1 when something was wrong (mismatch, unparseable, error).
"""

from __future__ import annotations

import argparse
import collections
import glob
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pysubs2  # noqa: E402

import dub_signs_merge  # noqa: E402
from common import TRACK_NAME  # noqa: E402
from tools.export_subtitles import (  # noqa: E402
    ASS_SUFFIX,
    SRT_SUFFIX,
    _remove_quietly,
    _safe_join_under,
    _sha256_bytes,
    _write_temp_bytes,
    content_hash,
    decompress_ass,
    write_manifest,
)
from tools.recover_dub_srt import dub_events, write_srt  # noqa: E402

# Repair and the song-span drop leave a stray cue without dialogue (at most 1 in any complete
# published episode); the smallest truncated episode measured has 10.
MAX_UNCOVERED_CUES = 5
# .ass times are centiseconds, .srt times milliseconds.
TIME_TOLERANCE_MS = 10
FAILURES = ("mismatch", "unparseable", "error")


def read_ass(text: str, work_dir: str):
    """(all events, dialogue events) of a published .ass, or None when it cannot be parsed."""
    try:
        subs = pysubs2.SSAFile.from_string(text, format_="ass")
        # A long Aegisub section pushes [V4+ Styles] past what pysubs2 looks at to detect the
        # format, and dub_events relies on detection.
        subs.aegisub_project = {}
        path = os.path.join(work_dir, "dialogue.ass")
        subs.save(path, format_="ass")
    except Exception:
        return None
    return subs.events, dub_events(path)


def uncovered_cues(cues, dialogue, events) -> int:
    """How many cues have neither dialogue under them nor a song over them."""
    spans = dub_signs_merge._song_spans([e for e in events if not e.is_comment and e.style != TRACK_NAME])
    covered = [(e.start, e.end) for e in dialogue] + [tuple(s) for s in spans]
    return sum(not dub_signs_merge._overlaps_any(c.start + 50, c.end - 50, covered) for c in cues)


def same_cues(old, new) -> bool:
    """Same words at the same times; line wrapping is not a difference."""
    return len(old) == len(new) and all(
        a.plaintext.split() == b.plaintext.split()
        and abs(a.start - b.start) <= TIME_TOLERANCE_MS
        and abs(a.end - b.end) <= TIME_TOLERANCE_MS
        for a, b in zip(old, new, strict=True)
    )


def render_srt(events, work_dir: str) -> bytes:
    path = os.path.join(work_dir, "dialogue.srt")
    write_srt(sorted(events, key=lambda e: (e.start, e.end)), path)
    with open(path, "rb") as handle:
        return handle.read()


def parse_srt(data: bytes):
    return pysubs2.SSAFile.from_string(data.decode("utf-8", errors="replace"), format_="srt").events


def plan_entry(repo: str, entry: dict, work_dir: str) -> tuple:
    """(outcome, detail, write) for one manifest entry. ``write`` is None unless the outcome is
    "rebuild", then (srt path, new bytes, updated entry)."""
    files = entry.get("files") or {}
    if not files.get("ass") or not files.get("srt"):
        return "no-pair", "it does not publish both an .ass and an .srt", None
    base = (os.path.join(repo, "subtitles"), entry["show"], entry["season"])
    ass_path = _safe_join_under(*base, entry["episode_title"] + ASS_SUFFIX)
    srt_path = _safe_join_under(*base, entry["episode_title"] + SRT_SUFFIX)
    with open(ass_path, "rb") as handle:
        packed = handle.read()
    with open(srt_path, "rb") as handle:
        old = handle.read()
    if _sha256_bytes(packed) != files["ass"]["sha256"]:
        return "mismatch", "the .ass.xz does not match its recorded hash", None
    ass_bytes = decompress_ass(packed)
    if _sha256_bytes(ass_bytes) != files["ass"]["uncompressed_sha256"]:
        return "mismatch", "the .ass does not match its recorded hash", None
    ass_text = ass_bytes.decode("utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")

    parsed = read_ass(ass_text, work_dir)
    if parsed is None:
        return "unparseable", "the .ass cannot be parsed", None
    events, dialogue = parsed
    if not dialogue:
        return "empty", "the .ass has no dialogue", None
    old_cues = parse_srt(old)
    missing = uncovered_cues(old_cues, dialogue, events)
    if missing > MAX_UNCOVERED_CUES:
        return "truncated", f"{missing} of {len(old_cues)} .srt cues have no dialogue in the .ass", None

    new = render_srt(dialogue, work_dir)
    srt_text = old.decode("utf-8", errors="replace")
    recorded = _sha256_bytes(old) == files["srt"]["sha256"] and content_hash(ass_text, srt_text) == entry["sha256"]
    # An .srt that is already the derived one with stale hashes is an earlier run killed before
    # its manifest write.
    if not recorded and old != new:
        return "mismatch", "the .srt or the entry hash does not match the files", None
    if recorded and same_cues(old_cues, parse_srt(new)):
        return "matches", "", None
    if entry.get("status") == "reviewed" or "review" in entry:
        return "kept-reviewed", "it is reviewed or has a checked-lines record, which holds the .srt hash", None
    updated = dict(
        entry,
        sha256=content_hash(ass_text, new.decode("utf-8")),
        files=dict(files, srt=dict(files["srt"], sha256=_sha256_bytes(new))),
    )
    return "rebuild", "", (srt_path, new, updated)


def apply_write(srt_path: str, data: bytes, manifest_path: str, entries: list) -> None:
    """Replace the .srt and the manifest atomically; put the .srt back if the manifest fails."""
    with open(srt_path, "rb") as handle:
        old = handle.read()
    mode = os.stat(srt_path).st_mode

    def replace(content):
        tmp = _write_temp_bytes(srt_path, content)
        try:
            os.chmod(tmp, mode)
            os.replace(tmp, srt_path)
        finally:
            _remove_quietly(tmp)

    replace(data)
    try:
        write_manifest(manifest_path, entries)
    except BaseException:
        replace(old)
        raise


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repo", required=True, help="checkout of the published subtitles")
    parser.add_argument("--apply", action="store_true", help="write the files (default: only report)")
    args = parser.parse_args(argv)

    manifests = sorted(glob.glob(os.path.join(glob.escape(args.repo), "manifest", "*.json")))
    if not manifests:
        print(f"error: no manifests under {args.repo}", file=sys.stderr)
        return 1
    counts = collections.Counter()
    with tempfile.TemporaryDirectory(prefix="dubtitlerr-derive-") as work_dir:
        for manifest_path in manifests:
            try:
                with open(manifest_path, encoding="utf-8") as handle:
                    entries = json.load(handle)
                if not isinstance(entries, list):
                    raise ValueError("not a list")
            except (OSError, ValueError) as exc:
                counts["error"] += 1
                print(f"error: {os.path.basename(manifest_path)}: cannot read manifest: {exc}")
                continue
            for index, entry in enumerate(entries):
                name = os.path.basename(manifest_path)
                try:
                    name = f"{entry['show']}/{entry['season']}/{entry['episode_title']}"
                    outcome, detail, write = plan_entry(args.repo, entry, work_dir)
                    if write:
                        srt_path, data, updated = write
                        outcome = "would-rebuild"
                        if args.apply:
                            current = [*entries[:index], updated, *entries[index + 1 :]]
                            apply_write(srt_path, data, manifest_path, current)
                            entries, outcome = current, "rebuilt"
                        if entry.get("status") == "partially_reviewed":
                            print(f"note: {name} is partially_reviewed; {outcome}, status kept")
                except Exception as exc:  # one bad episode must not stop the rest
                    outcome, detail = "error", str(exc)
                counts[outcome] += 1
                if detail:
                    print(f"{outcome}: {name}: {detail}")
    print(f"{'applied' if args.apply else 'dry run'}: " + " ".join(f"{k}={v}" for k, v in sorted(counts.items())))
    return 1 if any(counts[k] for k in FAILURES) else 0


if __name__ == "__main__":
    raise SystemExit(main())
