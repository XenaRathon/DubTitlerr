#!/usr/bin/env python3
"""What one submission or takedown does to a tree of the shared subtitle or glossary repository (#223, #224).

Everything that arrives here was written by a stranger. It is parsed strictly, checked by the repository's own
checks (`contribution_checks`, `community_glossary`) and only then written, under names that were validated first.

Two kinds of failure, never mixed up: `Refused` is the submission's fault and is its final answer; `RepoError` is
the repository's fault, so the job stops and says nothing about the submission.

No network and no git here: `submission_job` owns both, and hands each function a throwaway checkout.
"""

from __future__ import annotations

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


def _overlaps(one: tuple, lines: list) -> bool:
    """Whether any of `lines` shares screen time with the fingerprint `one`."""
    return any(line["start_ms"] < one[1] and one[0] < line["end_ms"] for line in lines)


def _dropped(old: list, new: list) -> list:
    """The published lines gone with nothing changed or new in their time: removed, not edited or merged."""
    old_prints, new_prints = {_fingerprint(line) for line in old}, {_fingerprint(line) for line in new}
    fresh = [line for line in new if _fingerprint(line) not in old_prints]
    return [line for line in old if _fingerprint(line) not in new_prints and not _overlaps(_fingerprint(line), fresh)]


def _remembered(entry: dict) -> tuple:
    """(corrected line ids, replaced fingerprints, removed fingerprints) a manifest entry holds. `removed` is not in
    an entry written before removals counted."""
    try:
        was = entry.get("corrections") or {"lines": [], "replaced": []}
        removed = {(int(start), int(end), str(digest)) for start, end, digest in was.get("removed", [])}
        return set(was["lines"]), {tuple(item) for item in was["replaced"]}, removed
    except (AttributeError, KeyError, TypeError, ValueError) as exc:
        raise RepoError(f"a manifest entry's corrections cannot be read: {exc}") from exc


def _corrections(entry: dict, old: list, new: list) -> tuple:
    """(published score, new score, what the new entry remembers). A line's score counts once when it is checked,
    corrected or removed. A line is corrected when a contribution changed it, and removed when one dropped it;
    putting back a line an earlier contribution replaced or removed corrects nothing, and neither does removing one
    an earlier contribution corrected, so two senders cannot gain by undoing each other."""
    was_ids, replaced, was_removed = _remembered(entry)
    old_prints, new_prints = {_fingerprint(line) for line in old}, {_fingerprint(line) for line in new}
    corrected = {
        line["id"]
        for line in new
        if line["id"] in was_ids or (_fingerprint(line) not in old_prints and _fingerprint(line) not in replaced)
    }
    replaced |= {_fingerprint(line) for line in old if _fingerprint(line) not in new_prints and line["id"] not in was_ids}
    # A line back in a removed one's time, even retimed, ends that removal.
    fresh = [line for line in new if _fingerprint(line) not in old_prints]
    removed = {gone for gone in was_removed if not _overlaps(gone, fresh)}
    removed |= {_fingerprint(line) for line in _dropped(old, new) if not line["checked"] and line["id"] not in was_ids}
    before = sum(1 for line in old if line["checked"] or line["id"] in was_ids) + len(was_removed)
    after = sum(1 for line in new if line["checked"] or line["id"] in corrected) + len(removed)
    remembers = {"lines": sorted(corrected), "replaced": sorted(list(item) for item in replaced)}
    return before, after, remembers | {"removed": sorted(list(item) for item in removed)}


def publisher_scores(entry: dict, published: list, export: list, removed_here: Callable) -> tuple:
    """(published score, export score) for the publisher. An export is credited with a removal only where it has no
    line: an earlier contribution's, or one `removed_here(start_ms, end_ms)` says a person here made. A line its
    transcription merely lacks counts for nothing."""
    was_ids, _replaced, was_removed = _remembered(entry)
    gone = was_removed | {_fingerprint(line) for line in published if removed_here(line["start_ms"], line["end_ms"])}
    mine = sum(1 for line in export if line["checked"] or line["id"] in was_ids)
    mine += sum(1 for one in gone if not _overlaps(one, export))
    return _corrections(entry, published, published)[0], mine


def _check_mass_removal(entry: dict, old: list, new: list) -> None:
    """Refuse a file that lacks much of the episode, counting what earlier contributions removed."""
    removed = _remembered(entry)[2]
    gone = {one for one in removed if not _overlaps(one, new)} | {_fingerprint(line) for line in _dropped(old, new)}
    if len(gone) > MAX_REMOVED_SHARE * (len(new) + len(gone)):
        raise Refused(
            f"mass_removal: {len(gone)} of {len(new) + len(gone)} lines would be gone "
            f"(at most {MAX_REMOVED_SHARE:.0%} may be removed)"
        )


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

    corrections = {"lines": [], "replaced": [], "removed": []}
    if entry is not None:
        old, new_lines = _published_lines(key, published), review_record.load_record(verdict.record)["lines"]
        _check_mass_removal(entry, old, new_lines)
        before, after, corrections = _corrections(entry, old, new_lines)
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
