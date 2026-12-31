#!/usr/bin/env python3
"""What one submission or takedown does to a tree of the shared subtitle or glossary repository (#223, #224).

Everything that arrives here was written by a stranger. It is parsed strictly, checked by the repository's own
checks (`contribution_checks`, `community_glossary`) and only then written, under names that were validated first.

Two kinds of failure, never mixed up: `Refused` is the submission's fault and is its final answer; `RepoError` is
the repository's fault, so the job stops and says nothing about the submission.

No network and no git here: `submission_job` owns both, and hands each function a throwaway checkout.
"""

from __future__ import annotations

import bisect
import itertools
import json
import lzma
import os
import re
import subprocess
import sys
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import community_glossary
import contribution_checks
import glossary
import review_record
from common import write_json_atomic
from tools import export_subtitles

MAX_BODY_BYTES = 1024 * 1024  # the intake's own cap
MAX_PART_BYTES = 200  # a file name holds 255: this leaves room for the suffixes and the temporary names
MAX_REASONS, MAX_REASON_CHARS = 50, 300
MAX_REMOVED_SHARE = 0.2  # of an episode's lines, over all contributions to it
_NEAREST = 8  # same-text lines a cue is paired against on each side
MIN_CUE_MS = 200  # a shorter cue is not a line: it neither counts as one nor adds a correction
BLOCKLIST = "blocklist.json"
ORDINARY_NOTE = "ordinary words not added"
REMOVALS = "removals.jsonl"  # glossary entries flags took out (#232); not `.json`, which the repository reads as a show
_GIT_SHORT_NAME = re.compile(r"git~\d", re.IGNORECASE)
_SUFFIXES = (".ass.xz", ".ass", ".srt", review_record.REVIEW_SUFFIX)
_ENVELOPE = {"schema", "kind", "app_version", "rights_text_version", "payload"}
_GLOSSARY_FIELDS = {"rights_confirmed", "show_file", "glossary"}
_TERM_FIELDS = ("names", "phrases", "hard_fixes", "arc_aliases", "arc_waived")
_SCRIPT_TIMEOUT = 120


class Refused(Exception):
    """The submission is refused; `reasons` are "code: what is wrong" strings for its sender. `notes` are for the job's
    log and are not cut short."""

    def __init__(self, *reasons: str, notes: tuple = ()):
        self.notes = notes
        self.reasons = [reason[:MAX_REASON_CHARS] for reason in reasons[:MAX_REASONS]]
        super().__init__("; ".join(self.reasons))


class RepoError(Exception):
    """The repository cannot be read or trusted."""


@dataclass(frozen=True)
class Change:
    new_show: bool = False
    changed: bool = True
    found: bool = True  # takedown: something was published under the key
    notes: tuple = ()


def _fold(text: str) -> str:
    return unicodedata.normalize("NFC", text).casefold()


# --- the envelope -------------------------------------------------------------------------


def _no_duplicates(pairs):
    out = dict(pairs)
    if len(out) != len(pairs):
        raise ValueError("duplicate key")
    return out


def _no_constants(token):
    raise ValueError(f"invalid constant {token}")


def parse(body: bytes) -> tuple:
    """(kind, payload) of a queued body."""
    if len(body) > MAX_BODY_BYTES:
        raise Refused("too_large: the submission is over 1 MiB")
    try:
        data = json.loads(body.decode("utf-8-sig"), object_pairs_hook=_no_duplicates, parse_constant=_no_constants)
    except (ValueError, RecursionError):
        raise Refused("bad_submission: the body is not a JSON object with unique keys") from None
    if not (isinstance(data, dict) and set(data) == _ENVELOPE and type(data["schema"]) is int and data["schema"] == 1):
        raise Refused(f"bad_submission: expected exactly {', '.join(sorted(_ENVELOPE))}, with schema 1")
    kind, payload = data["kind"], data["payload"]
    if kind not in ("lines", "glossary", "flag"):
        raise Refused("unsupported_kind: only lines, glossary and flag submissions are taken")
    if not isinstance(payload, dict):
        raise Refused("bad_submission: payload must be an object")
    return kind, payload


# --- names ---------------------------------------------------------------------------------


def _part_is_safe(part: str) -> bool:
    # git refuses the short Windows name of .git as a path, which would stop every run on this item.
    return not part.startswith(".") and not _GIT_SHORT_NAME.match(part) and len(part.encode("utf-8")) <= MAX_PART_BYTES


def episode_parts(key) -> list:
    """[show, season, title] of a key that is safe to use as path names."""
    try:
        review_record.record_path(key)
    except review_record.ValidationError:
        raise Refused("bad_episode_key: not a safe show/season/episode key") from None
    parts = key.split("/")
    if not all(_part_is_safe(part) for part in parts):
        raise Refused("bad_episode_key: a name starts with a dot, is reserved by git or is too long")
    return parts


def _path(root: Path, *parts: str) -> Path:
    try:
        return Path(export_subtitles._safe_join_under(str(root), *parts))
    except ValueError as exc:
        raise RepoError(f"unsafe path in the repository: {exc}") from exc


def _names(directory: Path) -> list:
    try:
        return sorted(os.listdir(directory))
    except FileNotFoundError:
        return []
    except OSError as exc:
        raise RepoError(f"cannot list {directory}: {exc}") from exc


def _refuse_near(wanted: str, existing) -> None:
    """A name that differs from a published one only in case or Unicode form would be a second copy of it."""
    if any(name != wanted and _fold(name) == _fold(wanted) for name in existing):
        raise Refused("name_mismatch: a published name differs from this one only in case or Unicode form")


# --- what is published -------------------------------------------------------------------


def _read_json(path: Path, what: str):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise RepoError(f"cannot read {what}: {exc}") from exc


def _entries(root: Path, show: str) -> list:
    """The show's manifest. Only a missing file means nothing is published."""
    path = _path(root, "manifest", f"{show}.json")
    if not os.path.lexists(path):
        return []
    entries = _read_json(path, "the manifest")
    fields = ("show", "season", "episode_title")
    if not isinstance(entries, list) or not all(
        isinstance(e, dict) and all(isinstance(e.get(name), str) for name in fields) for e in entries
    ):
        raise RepoError(f"{path.name} is not a list of episode entries")
    return entries


def _blocklist(root: Path) -> list:
    path = _path(root, BLOCKLIST)
    if not os.path.lexists(path):
        return []
    keys = _read_json(path, BLOCKLIST)
    if not isinstance(keys, list) or not all(isinstance(key, str) for key in keys):
        raise RepoError(f"{BLOCKLIST} is not a list of episode keys")
    return keys


def _find_entry(root: Path, parts: list, entries: list) -> int | None:
    """The index of the episode's entry, or None only when nothing at all is published under its name."""
    show, season, title = parts
    _refuse_near(show, [name.removesuffix(".json") for name in _names(_path(root, "manifest"))])
    _refuse_near(show, _names(_path(root, "subtitles")))
    _refuse_near(season, _names(_path(root, "subtitles", show)) + [e["season"] for e in entries])
    for index, entry in enumerate(entries):
        if _fold(entry["season"]) == _fold(season) and _fold(entry["episode_title"]) == _fold(title):
            if (entry["show"], entry["season"], entry["episode_title"]) != (show, season, title):
                raise Refused("name_mismatch: a published name differs from this one only in case or Unicode form")
            return index
    files = {_fold(name) for name in _names(_path(root, "subtitles", show, season))}
    if any(_fold(title + suffix) in files for suffix in _SUFFIXES):
        raise Refused("unlisted_files: files with this name are published but the manifest does not list them")
    return None


def _read_or_none(path: Path) -> bytes | None:
    """None makes the checks refuse a file the manifest lists."""
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise RepoError(f"cannot read {path.name}: {exc}") from exc


def _published(root: Path, parts: list, entry: dict) -> dict:
    """The published state in the shape `check_contribution` takes."""
    show, season, title = parts
    listed = entry.get("files")
    if not isinstance(listed, dict):
        raise RepoError("a manifest entry lists no files")

    def read(suffix):
        return _read_or_none(_path(root, "subtitles", show, season, title + suffix))

    ass = read(".ass.xz") if listed.get("ass") else None
    if ass is not None:
        try:
            ass = export_subtitles.decompress_ass(ass)
        except lzma.LZMAError:
            ass = None
    srt = read(".srt") if listed.get("srt") else None
    record = read(review_record.REVIEW_SUFFIX) if entry.get("review") else None
    return {"entry": entry, "record": record, "files": {"ass": ass, "srt": srt}}


# --- the more-corrected rule ---------------------------------------------------------------


def _fingerprint(line: dict) -> tuple:
    return (line["start_ms"], line["end_ms"], line["text_sha256"])


def _published_lines(key: str, published: dict) -> list:
    if published["record"] is not None:
        return review_record.load_record(published["record"])["lines"]
    ass, srt = published["files"]["ass"], published["files"]["srt"]
    cards = contribution_checks._cards(*(None if d is None else contribution_checks._text_of(d) for d in (ass, srt)))
    return review_record.legacy_record(key, export_subtitles._subtitle_hashes(ass, srt), cards)["lines"]


def _worded(texts) -> set:
    """The hashes of the texts that hold a letter or a digit. A record holds only hashes, so wordedness comes from here."""
    return {
        review_record.text_sha256(text)
        for text in texts
        if any(unicodedata.category(char)[0] in "LN" for char in review_record.canonical_text(text))
    }


def _shared_ms(one: tuple, other: tuple) -> int:
    return min(one[1], other[1]) - max(one[0], other[0])


def _same_time(one: tuple, other: tuple) -> bool:
    """Whether two cues are too close in time for the difference to be a correction."""
    near = export_subtitles.REMOVED_CUE_MS
    return abs(one[0] - other[0]) <= near and abs(one[1] - other[1]) <= near


def _countable(line: dict, worded: set | None) -> bool:
    """Whether a line is one of the episode's lines for the removal cap: words, and long enough to say them."""
    return line["end_ms"] - line["start_ms"] >= MIN_CUE_MS and (worded is None or line["text_sha256"] in worded)


def _long_enough(cue: tuple, line: tuple) -> bool:
    """Whether a cue can stand for a line at all: a placeholder is too short to. Only a line already shorter than
    `MIN_CUE_MS` may be stood for by a shorter cue, so a counted line cannot be shrunk until it stops counting."""
    lasts, needs = cue[1] - cue[0], line[1] - line[0]
    return lasts >= MIN_CUE_MS or (needs < MIN_CUE_MS and 2 * lasts >= needs)


class _Timeline:
    """Cues by time, so asking which of them share time with one does not walk them all."""

    def __init__(self, prints: list):
        self.prints = prints
        self.order = sorted(range(len(prints)), key=lambda i: prints[i][:2])
        self.starts = [prints[i][0] for i in self.order]
        self.reach = list(itertools.accumulate((prints[i][1] for i in self.order), max))

    def shared(self, one: tuple):
        """(shared ms, index) of every cue that shares time with `one`."""
        at = bisect.bisect_left(self.starts, one[1]) - 1
        while at >= 0 and self.reach[at] > one[0]:
            i = self.order[at]
            ms = _shared_ms(self.prints[i], one)
            if ms > 0:
                yield ms, i
            at -= 1


def _cues(lines: list, worded: set | None) -> _Timeline:
    return _Timeline([_fingerprint(line) for line in lines if worded is None or line["text_sha256"] in worded])


def _restores(replaced: _Timeline | None, cue: tuple, unpaired: bool) -> bool:
    """Whether a cue brings back a replaced line of its own text: at its time or, where nothing is paired with the cue,
    anywhere over it."""
    if replaced is None:
        return False
    near = export_subtitles.REMOVED_CUE_MS
    close = (replaced.prints[i] for _ms, i in replaced.shared((cue[0] - near, cue[1] + near)))
    return any(_same_time(one, cue) or (unpaired and _shared_ms(one, cue) > 0) for one in close)


def _is_back(gone: tuple, cues: _Timeline) -> bool:
    """Whether a removed line is there again: cues hold half its time, or one with its text overlaps it."""
    total = 0
    for ms, i in cues.shared(gone):
        if not _long_enough(cues.prints[i], gone):
            continue
        if cues.prints[i][2] == gone[2]:
            return True
        total += ms
    return total > 0 and 2 * total >= gone[1] - gone[0]


@dataclass(frozen=True)
class _Match:
    """How a new file's lines answer the published ones, by index."""

    paired: dict  # new -> published: the same line, unchanged or moved
    edits: set  # new lines that rewrite a published line that is thereby kept
    added: set  # new worded lines where nothing was published
    lost: list  # published lines that nothing keeps


def _match(old: list, new: list, worded: set | None) -> _Match:
    """Each published line is kept by the same text (nearest first, one for one), or else by worded cues that each
    stand for the one published line they overlap most and together last at least half as long as it. A cue shorter than
    both `MIN_CUE_MS` and half that line stands for nothing."""
    olds, news = [_fingerprint(line) for line in old], [_fingerprint(line) for line in new]
    by_text: dict = {}
    for i, one in enumerate(olds):
        by_text.setdefault(one[2], []).append(i)
    exact: dict = {}
    for i, one in enumerate(olds):
        exact.setdefault(one, []).append(i)
    paired = {}
    for j, cue in enumerate(news):
        if exact.get(cue):
            paired[j] = exact[cue].pop()
    taken = set(paired.values())

    # The rest pair by text, each cue against the nearest few only: a file of one repeated text stays quick.
    by_text: dict = {}
    for i in sorted(range(len(olds)), key=lambda i: olds[i][:2]):
        if i not in taken:
            by_text.setdefault(olds[i][2], []).append((olds[i][0], i))
    candidates = []
    for j, cue in enumerate(news):
        if j in paired or not (worded is None or cue[2] in worded):
            continue
        same = by_text.get(cue[2], [])
        at = bisect.bisect_left(same, (cue[0], -1))
        for start, i in same[max(0, at - _NEAREST) : at + _NEAREST]:
            if 2 * (cue[1] - cue[0]) >= olds[i][1] - olds[i][0] and _long_enough(cue, olds[i]):
                candidates.append((abs(cue[0] - start), i, j))
    for _distance, i, j in sorted(candidates):
        if i not in taken and j not in paired:
            paired[j] = i
            taken.add(i)

    held, added = {}, set()  # published -> [(shared ms, new)]
    timeline = _Timeline(olds)
    for j, cue in enumerate(news):
        if j in paired or not (worded is None or cue[2] in worded):
            continue
        ms, i = max(timeline.shared(cue), default=(0, None))
        if i is None:
            added.add(j)
        elif _long_enough(cue, olds[i]):
            held.setdefault(i, []).append((ms, j))
    edits, lost = set(), []
    for i, one in enumerate(olds):
        if i in taken:
            continue
        cues = held.get(i, [])
        if cues and 2 * sum(ms for ms, _j in cues) >= one[1] - one[0]:
            edits.update(j for _ms, j in cues)
        else:
            lost.append(old[i])
    return _Match(paired, edits, added, lost)


@dataclass(frozen=True)
class _Remembered:
    lines: set  # ids of corrected lines
    replaced: set  # fingerprints a contribution changed away
    removed: set  # fingerprints removed, which count as corrections
    dropped: set  # fingerprints gone without counting, which still count towards the cap
    baseline: int | None  # the episode's line count when a contribution first met it


def _remembered(entry: dict) -> _Remembered:
    """What a manifest entry holds about earlier contributions. An older entry has no `removed`, `dropped` or
    `baseline`."""
    try:
        was = entry.get("corrections") or {"lines": [], "replaced": []}
        removed, dropped = (
            {(int(start), int(end), str(digest)) for start, end, digest in was.get(name, [])} for name in ("removed", "dropped")
        )
        baseline = was.get("baseline")
        if baseline is not None and type(baseline) is not int:
            raise TypeError("baseline is not a number")
        return _Remembered(set(was["lines"]), {tuple(item) for item in was["replaced"]}, removed, dropped, baseline)
    except (AttributeError, KeyError, TypeError, ValueError) as exc:
        raise RepoError(f"a manifest entry's corrections cannot be read: {exc}") from exc


def _lost(was: _Remembered, old: list, new: list, worded: set | None) -> tuple:
    """(published lines, earlier removed or dropped fingerprints) that nothing in `new` stands for. They are matched
    together, so one cue cannot both keep a published line and bring back an earlier one."""
    gone = sorted(was.removed | was.dropped)
    ghosts = [{"start_ms": start, "end_ms": end, "text_sha256": digest} for start, end, digest in gone]
    lost = _match(old + ghosts, new, worded).lost
    ids = {id(line) for line in lost}
    return [line for line in lost if "id" in line], {_fingerprint(line) for line in ghosts if id(line) in ids}


def _corrections(entry: dict, old: list, new: list, worded: set | None = None) -> tuple:
    """(published score, new score, what the new entry remembers). A line's score counts once when it is checked,
    corrected or removed. Putting back a line an earlier contribution replaced or removed corrects nothing, and neither
    does removing one an earlier contribution corrected, so two senders cannot gain by undoing each other.

    `worded` is `_worded` of the texts of both files; without it every line has words."""
    was = _remembered(entry)
    match = _match(old, new, worded)
    replaced_texts: dict = {}
    for one in was.replaced:
        replaced_texts.setdefault(one[2], []).append(one)
    replaced_by_text = {text: _Timeline(prints) for text, prints in replaced_texts.items()}
    absent = _Timeline(sorted(was.removed | was.dropped))
    corrected, unchanged = set(), set()
    for j, line in enumerate(new):
        cue = _fingerprint(line)
        source = old[match.paired[j]] if j in match.paired else None
        same = source is not None and _same_time(_fingerprint(source), cue)
        if same:
            unchanged.add(match.paired[j])
        if line["id"] in was.lines or (source is not None and source["id"] in was.lines):
            corrected.add(line["id"])
            continue
        if same or (worded is not None and cue[2] not in worded):
            continue
        if _restores(replaced_by_text.get(cue[2]), cue, source is None):
            continue
        over = [(ms, absent.prints[i]) for ms, i in absent.shared(cue)]
        # A cue where nothing is published now, but something was removed, is that line coming back. A cue rewriting a
        # published line is one too when it mostly lies where the removed line was.
        if source is None and over and (j not in match.edits or any(2 * ms >= cue[1] - cue[0] for ms, _one in over)):
            continue
        if source is not None or j in match.edits or (j in match.added and cue[1] - cue[0] >= MIN_CUE_MS):
            corrected.add(line["id"])

    replaced = was.replaced | {
        _fingerprint(line) for i, line in enumerate(old) if i not in unchanged and line["id"] not in was.lines
    }
    lost, still = _lost(was, old, new, worded)
    cues = _cues(new, worded)
    removed = {one for one in was.removed & still if not _is_back(one, cues)}
    dropped = still - removed
    for line in lost:
        if not _countable(line, worded):
            continue
        gone = _fingerprint(line)
        scores = not line["checked"] and line["id"] not in was.lines and not _is_back(gone, cues)
        (removed if scores else dropped).add(gone)

    before = sum(1 for line in old if line["checked"] or line["id"] in was.lines) + len(was.removed)
    after = sum(1 for line in new if line["checked"] or line["id"] in corrected) + len(removed)
    remembers = {"lines": sorted(corrected), "baseline": _baseline(was, old, worded)}
    for name, prints in (("replaced", replaced), ("removed", removed), ("dropped", dropped)):
        remembers[name] = sorted(list(item) for item in prints)
    return before, after, remembers


def _baseline(was: _Remembered, old: list, worded: set | None) -> int:
    """The line count removals are measured against. It is never raised, so padding a file first gains nothing."""
    if was.baseline is not None:
        return was.baseline
    return sum(_countable(line, worded) for line in old) + len(was.removed | was.dropped)


def publisher_scores(entry: dict, published: list, export: list, removed_here: Callable) -> tuple:
    """(published score, export score) for the publisher. An export is credited with a removal only where it has no
    line: an earlier contribution's, or one `removed_here(start_ms, end_ms)` says a person here made. A line its
    transcription merely lacks counts for nothing."""
    was = _remembered(entry)
    gone = was.removed | {_fingerprint(line) for line in published if removed_here(line["start_ms"], line["end_ms"])}
    mine = sum(1 for line in export if line["checked"] or line["id"] in was.lines)
    cues = _cues(export, None)
    mine += sum(1 for one in gone if not _is_back(one, cues))
    return _corrections(entry, published, published)[0], mine


def _check_mass_removal(entry: dict, old: list, new: list, worded: set) -> None:
    """Refuse a file that lacks much of the episode, counting what earlier contributions removed. Both the lines that
    are gone and the net loss of lines are measured against the baseline, so neither padding nor splitting hides it."""
    was = _remembered(entry)
    lost, absent = _lost(was, old, new, worded)
    absent |= {_fingerprint(line) for line in lost if _countable(line, worded)}
    baseline = _baseline(was, old, worded)
    gone = max(len(absent), baseline - sum(_countable(line, worded) for line in new))
    if gone > MAX_REMOVED_SHARE * baseline:
        raise Refused(f"mass_removal: {gone} of {baseline} lines would be gone (at most {MAX_REMOVED_SHARE:.0%} may be removed)")


# --- lines ---------------------------------------------------------------------------------


def apply_lines(root: Path, payload: dict) -> Change:
    """Check one `lines` submission against `root` and write it there."""
    root = Path(root)
    key = payload.get("episode_key")
    parts = episode_parts(key)
    show, season, title = parts
    if _fold(key) in {_fold(item) for item in _blocklist(root)}:
        raise Refused("removed: this episode was taken down and is not accepted again")
    entries = _entries(root, show)
    index = _find_entry(root, parts, entries)
    entry = None if index is None else entries[index]
    published = None if entry is None else _published(root, parts, entry)
    verdict = contribution_checks.check_contribution(payload, published)
    if not verdict.accepted:
        raise Refused(*(f"{reason.code}: {reason.message}" for reason in verdict.reasons))

    new_lines = review_record.load_record(verdict.record)["lines"]
    texts = [line["text"] for line in payload["lines"]]
    corrections = {"lines": [], "replaced": [], "removed": [], "dropped": []}
    corrections["baseline"] = sum(_countable(line, _worded(texts)) for line in new_lines)
    if entry is not None:
        old = _published_lines(key, published)
        files = (published["files"][kind] for kind in ("ass", "srt"))
        cards = contribution_checks._cards(*(None if d is None else contribution_checks._text_of(d) for d in files))
        worded = _worded(texts + [card["text"] for card in cards])
        _check_mass_removal(entry, old, new_lines, worded)
        before, after, corrections = _corrections(entry, old, new_lines, worded)
        if after <= before:
            raise Refused(
                f"not_more_corrected: the published file has {before} checked, corrected or removed line(s) and this one {after}"
            )

    show_is_new = not entries
    target = _path(root, "subtitles", show, season)
    target.mkdir(parents=True, exist_ok=True)

    def write(suffix: str, data: bytes) -> dict:
        _path(root, "subtitles", show, season, title + suffix).write_bytes(data)
        return {"path": f"subtitles/{key}{suffix}", "sha256": export_subtitles._sha256_bytes(data)}

    files = {"ass": None, "srt": None}
    if verdict.files["ass"] is not None:
        files["ass"] = write(".ass.xz", export_subtitles.compress_ass(verdict.files["ass"]))
        files["ass"]["uncompressed_sha256"] = export_subtitles._sha256_bytes(verdict.files["ass"])
    if verdict.files["srt"] is not None:
        files["srt"] = write(".srt", verdict.files["srt"])
    write(review_record.REVIEW_SUFFIX, verdict.record)

    duration = contribution_checks._positive_seconds((entry or {}).get("duration_seconds"))
    new = export_subtitles.manifest_entry(
        None,
        show,
        season,
        title,
        duration or payload["duration_seconds"],
        status=verdict.status,
        sha256=verdict.sha256,
        source=(entry or {}).get("source"),
        files=files,
        review=verdict.record_pointer,
    )
    new.update(origin="contributed", corrections=corrections)
    if index is None:
        entries.append(new)
    else:
        entries[index] = new
    export_subtitles.write_manifest(str(_path(root, "manifest", f"{show}.json")), entries)
    return Change(new_show=show_is_new, notes=verdict.notes)


# --- glossaries ----------------------------------------------------------------------------


def _glossary_filename(name) -> str:
    bad = Refused("bad_filename: show_file must be a plain '<Show> (Year) {tvdb-N}.json' file name")
    if not isinstance(name, str) or not name.endswith(".json") or _fold(name) == "index.json":
        raise bad
    if name.startswith((".", "-")) or "/" in name or "\\" in name:
        raise bad
    if any(unicodedata.category(char) in ("Cc", "Cf", "Cs", "Co", "Cn", "Zl", "Zp") for char in name):
        raise bad
    if len(name.encode("utf-8")) > MAX_PART_BYTES:
        raise bad
    return name


def _run_script(root: Path, script: str) -> str | None:
    """Why the repository's own script failed, or None. It gets no environment of ours, so no secret."""
    path = _path(root, "scripts", script)
    if not path.is_file():
        raise RepoError(f"the glossary repository has no scripts/{script}")
    try:
        result = subprocess.run(
            [sys.executable, "-B", str(path)],
            cwd=root,
            env={"PATH": os.defpath, "PYTHONIOENCODING": "utf-8"},
            capture_output=True,
            text=True,
            errors="replace",
            timeout=_SCRIPT_TIMEOUT,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise RepoError(f"scripts/{script} did not run: {exc}") from exc
    return None if result.returncode == 0 else (result.stderr or result.stdout).strip() or "failed"


def removals(root: Path) -> list:
    """What flags have removed from the glossary repository. Only a missing file means nothing was."""
    path = _path(root, REMOVALS)
    if not os.path.lexists(path):
        return []
    try:
        records = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    except (OSError, ValueError) as exc:
        raise RepoError(f"cannot read {REMOVALS}: {exc}") from exc
    if not all(
        isinstance(r, dict)
        and all(isinstance(r.get(name), str) for name in ("show_file", "field", "entry"))
        and isinstance(r.get("restored"), bool)
        and (r["field"] != "hard_fixes" or isinstance(r.get("value"), str))
        for r in records
    ):
        raise RepoError(f"{REMOVALS} is not a list of removals")
    return records


def _without_removed(shared: dict, records: list) -> list:
    """Take out of a share copy what flags removed from this show; returns the spellings left out."""
    gone, left_out = set(), []
    for record in records:
        entry = _fold(record["entry"])
        if record["field"] == "hard_fixes":
            fixes = shared.get("hard_fixes", {})
            for key in [k for k, v in fixes.items() if (_fold(k), _fold(v)) == (entry, _fold(record["value"]))]:
                del fixes[key]
                left_out.append(key)
        else:
            gone.add(entry)
    for field in ("names", "phrases", "exact_only"):
        if field in shared:
            left_out += [item for item in shared[field] if _fold(item) in gone and field != "exact_only"]
            shared[field] = [item for item in shared[field] if _fold(item) not in gone]
    return left_out


def apply_glossary(root: Path, payload: dict) -> Change:
    """Merge one `glossary` submission into `root`: it only adds, and only what the shared format allows."""
    root = Path(root)
    if set(payload) != _GLOSSARY_FIELDS or not isinstance(payload["glossary"], dict):
        raise Refused(f"bad_submission: expected exactly {', '.join(sorted(_GLOSSARY_FIELDS))}")
    if payload["rights_confirmed"] is not True:
        raise Refused("rights_not_confirmed: the contributor has not dedicated the terms under CC0")
    name = _glossary_filename(payload["show_file"])
    _refuse_near(name, _names(root))
    try:
        raw = json.dumps(payload["glossary"], ensure_ascii=False).encode("utf-8")
        shared, rejected = community_glossary.validate_shared(raw)
    except (ValueError, RecursionError) as exc:
        raise Refused(f"bad_glossary: {exc}") from exc
    if rejected:
        raise Refused(*(f"bad_glossary: {item['field']}: {item['reason']}" for item in rejected))

    path = _path(root, name)
    local = _read_json(path, "a published glossary") if os.path.lexists(path) else {}
    if not isinstance(local, dict):
        raise RepoError("a published glossary is not a JSON object")
    before = _run_script(root, "check_glossaries.py")
    if before:
        raise RepoError(f"the glossary repository fails its own check: {before[:MAX_REASON_CHARS]}")

    removed = [r for r in removals(root) if not r["restored"] and _fold(r["show_file"]) == _fold(name)]
    left_out = _without_removed(shared, removed)

    # The ordinary-word rule (#230), the clean tool's own, on the new names only: the published ones are the
    # repository's business. Only the published `verified` list protects a word: the sender cannot write it. The
    # published `_curated` covers what the maintainer put there, not what a stranger offers.
    have = {_fold(item) for item in local.get("names", []) if isinstance(item, str)}
    offered = [item for item in shared.get("names", []) if _fold(item) not in have]
    if glossary.wordlist_status() != "ok":  # the bundled list alone lets most ordinary words through
        raise RepoError(f"the word list {glossary.WORDLIST_PATH} cannot be read (install wamerican or set WORDLIST_PATH)")
    _cleaned, dropped = community_glossary.clean_glossary({"names": offered, "verified": local.get("verified")})
    gone = {_fold(item) for item in dropped}
    for field in ("names", "exact_only"):
        if field in shared:
            shared[field] = [item for item in shared[field] if _fold(item) not in gone]

    merged, report = community_glossary.merge_into(local, shared)
    why = "in the word list and not verified in the published glossary"
    notes = (f"{ORDINARY_NOTE}: {why}: {', '.join(dropped)}",) if dropped else ()
    if left_out:
        notes += (f"removed by flags, not added again: {', '.join(left_out)}",)
    if not any(report["added"][field] for field in _TERM_FIELDS) and not (local and report["added"]["fields"]):
        raise Refused("nothing_new: it adds nothing to the published glossary", *notes, notes=notes)
    original = path.read_bytes() if local else None
    write_json_atomic(str(path), merged, trailing_newline=True, indent=2, ensure_ascii=False)
    problem = _run_script(root, "build_index.py") or _run_script(root, "check_glossaries.py")
    if problem:
        if original is None:
            path.unlink()
        else:
            path.write_bytes(original)
        raise Refused(f"glossary_check: {problem}", notes=notes)
    return Change(new_show=not local, notes=notes)


# --- takedown ------------------------------------------------------------------------------


def apply_takedown(root: Path, key: str) -> Change:
    """Remove an episode's files, record and manifest entry, under any spelling of its name, and block it."""
    root = Path(root)
    show, season, title = episode_parts(key)
    changed = False
    wanted = {_fold(title + suffix) for suffix in _SUFFIXES}
    for show_name in [n for n in _names(_path(root, "subtitles")) if _fold(n) == _fold(show)]:
        for season_name in [n for n in _names(_path(root, "subtitles", show_name)) if _fold(n) == _fold(season)]:
            for name in _names(_path(root, "subtitles", show_name, season_name)):
                if _fold(name) in wanted:
                    _path(root, "subtitles", show_name, season_name, name).unlink()
                    changed = True
    for filename in _names(_path(root, "manifest")):
        if _fold(filename) != _fold(f"{show}.json"):
            continue
        entries = _entries(root, filename.removesuffix(".json"))
        kept = [e for e in entries if (_fold(e["season"]), _fold(e["episode_title"])) != (_fold(season), _fold(title))]
        if len(kept) != len(entries):
            export_subtitles.write_manifest(str(_path(root, "manifest", filename)), kept)
            changed = True
    found = changed
    blocked = _blocklist(root)
    if _fold(key) not in {_fold(item) for item in blocked}:
        write_json_atomic(str(_path(root, BLOCKLIST)), [*blocked, key], trailing_newline=True, indent=2)
        changed = True
    return Change(changed=changed, found=found)
