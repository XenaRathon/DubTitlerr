#!/usr/bin/env python3
"""One-off rebuild of each published ``.srt`` from the published ``.ass.xz`` (#475).

The exporter built the published ``.srt`` from ``.dubtitles.conf.json``, which is written before
repair; the published ``.ass`` is what the video carries. This takes the dialogue events of the
``.ass``, rewrites the ``.srt`` when its cues differ, and updates ``files.srt.sha256`` and the
entry's ``sha256``. It needs only a checkout of the subtitles repository: no media, no GPU.

Usage:  python3 tools/derive_published_srt.py --repo <checkout> [--drop-uncovered <list>] [--apply]

Without ``--apply`` nothing is written. Run it while the publisher is not running. Each episode is
written as it is finished, so a killed run is completed by running it again.

Left untouched and listed with the reason: an episode with any ``.srt`` cue the ``.ass`` dialogue no longer holds
(``incomplete``: the exporter's ``uncovered_cues`` rule, wherever the cue is, sung cues included);
an ``.ass`` that has no dialogue or cannot be parsed; an ``.srt`` with no readable cues; files that do not match the
manifest's hashes; and ``reviewed`` entries or entries with a checked-lines record. A ``partially_reviewed`` entry
without a record is rebuilt, keeps its status and is named.

``--drop-uncovered`` names a file of episodes, one ``<show>/<season>/<episode title>`` per line as this tool prints them
(blank lines and lines starting with ``#`` are skipped; no patterns). Only those episodes may lose uncovered cues, and
only a cue that falls during a song event of the ``.ass`` (at least half of its duration inside one) and does not end
after the last dialogue line (a cut-short track). Each dropped cue is printed as ``drop:``. An episode with any other
uncovered cue keeps all of them, stays ``incomplete`` and names each as ``cannot drop:``. Every other refusal applies to
listed episodes too. A list that cannot be read, is empty or names an episode that is not published stops the run before
anything is written.

The exit status is 1 when something was wrong (mismatch, unparseable, error).
"""

from __future__ import annotations

import argparse
import collections
import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pysubs2  # noqa: E402

from tools.export_subtitles import (  # noqa: E402
    ASS_SUFFIX,
    SRT_SUFFIX,
    _dialogue_events,
    _remove_quietly,
    _safe_join_under,
    _sha256_bytes,
    _song_spans,
    _srt_from_events,
    _write_temp_bytes,
    content_hash,
    decompress_ass,
    uncovered_cues,
    write_manifest,
)

# .ass times are centiseconds, .srt times milliseconds.
TIME_TOLERANCE_MS = 10
FAILURES = ("mismatch", "unparseable", "error")


def read_ass(text: str):
    """A published .ass, or None when it cannot be parsed."""
    try:
        return pysubs2.SSAFile.from_string(text, format_="ass")
    except Exception:
        return None


def same_cues(old, new) -> bool:
    """Same words at the same times; line wrapping is not a difference."""
    return len(old) == len(new) and all(
        a.plaintext.split() == b.plaintext.split()
        and abs(a.start - b.start) <= TIME_TOLERANCE_MS
        and abs(a.end - b.end) <= TIME_TOLERANCE_MS
        for a, b in zip(old, new, strict=True)
    )


def parse_srt(data: bytes):
    return pysubs2.SSAFile.from_string(data.decode("utf-8-sig", errors="replace"), format_="srt").events


def episode_key(entry: dict) -> str:
    return f"{entry['show']}/{entry['season']}/{entry['episode_title']}"


def read_listing(path: str) -> set:
    with open(path, encoding="utf-8-sig") as handle:
        lines = (line.strip() for line in handle)
        return {line for line in lines if line and not line.startswith("#")}


def published_keys(manifests: list) -> set:
    """The episodes of every readable manifest; the run itself reports the unreadable ones."""
    keys = set()
    for path in manifests:
        try:
            with open(path, encoding="utf-8") as handle:
                keys.update(episode_key(entry) for entry in json.load(handle))
        except (OSError, ValueError, TypeError, KeyError):
            continue
    return keys


def blocked_cues(subs, dialogue: list, cues: list) -> list:
    """(cue, why) for each of these uncovered cues that may not be dropped: it ends after the last dialogue line, or
    less than half of it (a cue of no duration: its instant) is inside the song events."""
    last = max(ev.end for ev in dialogue)
    songs = _song_spans(subs)
    blocked = []
    for cue in cues:
        if cue.end > cue.start:
            sung = 2 * sum(max(0, min(cue.end, e) - max(cue.start, s)) for s, e in songs) >= cue.end - cue.start
        else:
            sung = any(s <= cue.start <= e for s, e in songs)
        why = ["after the last dialogue line"] if cue.end > last else []
        why += [] if sung else ["not during a song event"]
        if why:
            blocked.append((cue, ", ".join(why)))
    return blocked


def cue_line(cue) -> str:
    return f"{cue.start / 1000:.1f}-{cue.end / 1000:.1f}s: {' '.join(cue.plaintext.split())}"


def plan_entry(repo: str, entry: dict, may_drop: bool = False) -> tuple:
    """(outcome, detail, write) for one manifest entry. ``write`` is None unless the outcome is
    "rebuild", then (srt path, new bytes, updated entry, the .srt cues it drops). ``may_drop`` lets uncovered cues go
    when ``blocked_cues`` refuses none of them."""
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

    subs = read_ass(ass_text)
    if subs is None:
        return "unparseable", "the .ass cannot be parsed", None
    dialogue = _dialogue_events(subs)
    if not dialogue:
        return "empty", "the .ass has no dialogue", None
    old_cues = parse_srt(old)
    if not old_cues:
        return "unparseable", "the .srt has no readable cues, so the .ass cannot be checked against it", None
    lost = set(uncovered_cues(subs, [(c.start, c.end) for c in old_cues]))
    dropped = [c for c in old_cues if (c.start, c.end) in lost]
    blocked = blocked_cues(subs, dialogue, dropped) if may_drop else []
    if dropped and (not may_drop or blocked):
        detail = f"{len(dropped)} of {len(old_cues)} .srt cues are not covered by the .ass dialogue"
        detail = f"{detail}, the first at {dropped[0].start / 1000:.1f}s"
        for cue, why in blocked:
            detail += f"\n  cannot drop: {episode_key(entry)}: {cue_line(cue)} ({why})"
        return "incomplete", detail, None

    new = _srt_from_events(dialogue).encode("utf-8")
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
    return "rebuild", "", (srt_path, new, updated, dropped)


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
    parser.add_argument("--drop-uncovered", metavar="LIST", help="file of the only episodes that may lose cues")
    args = parser.parse_args(argv)

    manifests = sorted(glob.glob(os.path.join(glob.escape(args.repo), "manifest", "*.json")))
    if not manifests:
        print(f"error: no manifests under {args.repo}", file=sys.stderr)
        return 1
    listed: set = set()
    if args.drop_uncovered is not None:
        try:
            listed = read_listing(args.drop_uncovered)
        except (OSError, ValueError) as exc:
            print(f"error: cannot read {args.drop_uncovered}: {exc}", file=sys.stderr)
            return 1
        unknown = sorted(listed - published_keys(manifests))
        for key in unknown:
            print(f"error: listed episode is not published: {key}", file=sys.stderr)
        if not listed:
            print(f"error: {args.drop_uncovered} lists no episode", file=sys.stderr)
        if unknown or not listed:
            return 1
    counts = collections.Counter()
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
                name = episode_key(entry)
                outcome, detail, write = plan_entry(args.repo, entry, may_drop=name in listed)
                if write:
                    srt_path, data, updated, dropped = write
                    outcome = "would-rebuild"
                    for cue in dropped:
                        print(f"drop: {name}: {cue_line(cue)}")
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
