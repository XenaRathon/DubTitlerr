#!/usr/bin/env python3
"""The automatic checks a subtitle contribution passes before it is published (#224).

No network, no service, no writes and no caller yet: the submission service (#223) and the
publisher pass in the bytes and get a `Verdict` back.

`check_contribution(submission, published)` takes:

- ``submission``: ``{"episode_key": "show/season/episode", "rights_confirmed": True,
  "duration_seconds": float, "base_sha256": str | None, "files": {"ass": bytes, "srt": bytes}}``.
  Either file may be left out; the ``.ass`` is uncompressed. Nothing else is accepted, so a
  contributor cannot say what has been reviewed.
- ``published``: ``None`` for an episode with nothing published, else ``{"entry": manifest entry,
  "record": checked-lines record bytes | None, "files": {"ass": bytes | None, "srt": bytes | None}}``
  holding what the publisher has now (the ``.ass`` uncompressed).

A refusal lists every reason found. An accepted verdict carries the files to publish, their
checked-lines record and pointer, the status, the content hash and, for a replacement, the
hashes of the version it replaces. Thresholds are fixed here, never read from the environment,
so every host returns the same verdict. The checks see text and timestamps only: nothing is
compared with the audio.
"""

from __future__ import annotations

import hashlib
import math
import re
from collections import Counter
from dataclasses import dataclass

import pysubs2

import publish_gate
import review_record
from tools import export_subtitles

KINDS = ("ass", "srt")
# The largest published .ass measured 2026-12-29 was 112 MiB uncompressed (0.7 MiB as .ass.xz):
# heavy sign typesetting. A lower ceiling would refuse the project's own files.
MAX_BYTES = {"ass": 128 * 1024 * 1024, "srt": 16 * 1024 * 1024}
END_TOLERANCE_S = 0.5
# Cue edges this close to a checked line are touching it, not on screen with it: .ass times
# are centiseconds and .srt times milliseconds.
EDGE_MS = 10

_FIELDS = {"episode_key", "rights_confirmed", "duration_seconds", "base_sha256", "files"}
_HEX64 = re.compile(r"[0-9a-f]{64}\Z")
_LINE = re.compile(r"[^\r\n]*(?:\r\n|\r|\n)|[^\r\n]+\Z")
_SECTION = re.compile(r"\ufeff?\s*\[(.*)\]\s*\Z")
# Layer, start, end, then the six fields before the text. pysubs2 fills in defaults for a broken event.
_EVENT = re.compile(r"\s*(?:Dialogue|Comment):[^,]*,\s*\d+:\d\d:\d\d\.\d+,\s*\d+:\d\d:\d\d\.\d+,(?:[^,]*,){6}")
_EDITOR_SECTIONS = ("aegisub project garbage", "aegisub extradata")
_EMBEDDED_SECTIONS = ("fonts", "graphics")
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]")
_LINK = re.compile(r"https?://|(?<!\w)www\.[\w-]+\.\w{2,}|[\w.+-]+@[\w-]+\.[A-Za-z]{2,}", re.IGNORECASE)
_LOCAL_PATH = re.compile(
    r"(?<![A-Za-z])[A-Za-z]:[\\/](?=[^\\/\s])|\\\\[\w.-]+\\|(?<![\w.])/(?:home|Users|mnt|media|srv|root|var|tmp)/"
)
_LAYOUT_INFO = ("PlayResX", "PlayResY", "LayoutResX", "LayoutResY", "WrapStyle", "ScaledBorderAndShadow", "Collisions", "Timer")


@dataclass(frozen=True)
class Reason:
    code: str
    message: str


@dataclass(frozen=True)
class Verdict:
    accepted: bool
    reasons: tuple = ()
    status: str | None = None
    files: dict | None = None
    record: bytes | None = None
    record_pointer: dict | None = None
    sha256: str | None = None
    replaces: dict | None = None
    notes: tuple = ()


class _Refused(Exception):
    def __init__(self, *reasons: Reason):
        super().__init__("; ".join(reason.message for reason in reasons))
        self.reasons = reasons


def _refuse(code: str, message: str) -> _Refused:
    return _Refused(Reason(code, message))


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _text_of(data: bytes) -> str:
    """The text the exporter hashes: BOM dropped, newlines normalised."""
    return data.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")


def _positive_seconds(value) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        seconds = float(value)
    except OverflowError:
        return None
    return seconds if math.isfinite(seconds) and seconds > 0 else None


# --- the envelope -----------------------------------------------------------------------


def _envelope(submission) -> tuple:
    """(key, claimed duration, files) of a well-formed submission."""
    if not isinstance(submission, dict):
        raise _refuse("bad_submission", "the submission is not an object")
    reasons = []
    unknown = sorted(str(name) for name in set(submission) - _FIELDS)
    if unknown:
        reasons.append(Reason("bad_submission", f"unknown field(s): {', '.join(unknown)[:200]}"))
    if submission.get("rights_confirmed") is not True:
        reasons.append(Reason("rights_not_confirmed", "the contributor has not confirmed they may share the file"))
    key = submission.get("episode_key")
    try:
        review_record.record_path(key)
    except review_record.ValidationError as exc:
        reasons.append(Reason("bad_episode_key", str(exc)))
    duration = _positive_seconds(submission.get("duration_seconds"))
    if duration is None:
        reasons.append(Reason("bad_duration", "duration_seconds must be a positive number"))
    files = submission.get("files")
    if not (
        isinstance(files, dict)
        and set(files) <= set(KINDS)
        and all(data is None or isinstance(data, bytes) for data in files.values())
        and any(data is not None for data in files.values())
    ):
        reasons.append(Reason("bad_submission", "files must hold the .ass and/or .srt bytes"))
    if reasons:
        raise _Refused(*reasons)
    return key, duration, {kind: files.get(kind) for kind in KINDS}


# --- what is already published -----------------------------------------------------------


def _verified_record(key: str, entry: dict, data, hashes: dict) -> dict | None:
    pointer = entry.get("review")
    if pointer is None:
        if data is not None or entry["status"] != "unreviewed":
            raise ValueError(f"the entry is {entry['status']} and has no checked-lines record to verify")
        return None
    pointer = review_record.validate_review_pointer(pointer)
    if pointer["path"] != review_record.record_path(key):
        raise ValueError("the record pointer names another episode")
    if not isinstance(data, bytes) or _sha256(data) != pointer["sha256"]:
        raise ValueError("the checked-lines record does not match its recorded hash")
    record = review_record.load_record(data)
    if record["episode_key"] != key or record["subtitle"] != hashes:
        raise ValueError("the checked-lines record describes another file")
    return record


def _published_state(key: str, published) -> tuple:
    """(entry, record, files), verified against the manifest entry's hashes."""
    try:
        entry = published["entry"]
        if [entry["show"], entry["season"], entry["episode_title"]] != key.split("/"):
            raise ValueError("the entry is for another episode")
        if entry["status"] not in review_record.STATUSES:
            raise ValueError("the entry has an unknown status")
        if not isinstance(entry["sha256"], str) or not _HEX64.fullmatch(entry["sha256"]):
            raise ValueError("the entry has no content hash")
        files, hashes = {}, {}
        for kind, field, name in (("ass", "uncompressed_sha256", "ass_uncompressed_sha256"), ("srt", "sha256", "srt_sha256")):
            listed, data = entry["files"].get(kind), published["files"].get(kind)
            if (listed is None) != (data is None) or (listed is not None and _sha256(data) != listed[field]):
                raise ValueError(f"the published .{kind} does not match its recorded hash")
            files[kind], hashes[name] = data, None if data is None else _sha256(data)
        return entry, _verified_record(key, entry, published.get("record"), hashes), files
    except (AttributeError, KeyError, TypeError, ValueError) as exc:
        raise _refuse("published_unverifiable", f"what is published cannot be verified: {exc}") from exc


# --- one submitted file ------------------------------------------------------------------


def _strip_sections(data: bytes) -> tuple:
    """(.ass bytes without editor state, stripped?, embedded section found?). The editor's project
    sections hold the paths of the files the author had open and play no part in playback."""
    kept, skipping, stripped, embedded = [], False, False, False
    for line in _LINE.findall(data.decode("utf-8")):
        section = _SECTION.match(line.rstrip("\r\n"))
        if section:
            name = section.group(1).strip().casefold()
            skipping = name in _EDITOR_SECTIONS
            stripped = stripped or skipping
            embedded = embedded or name in _EMBEDDED_SECTIONS
        if not skipping:
            kept.append(line)
    return ("".join(kept).encode("utf-8") if stripped else data), stripped, embedded


def _parse(kind: str, text: str):
    """The parsed file, refusing one pysubs2 would read as something else or with cues missing."""
    lines = text.split("\n")
    if kind == "srt":
        expected = sum("-->" in line for line in lines)
    else:
        events = False
        expected = 0
        for line in lines:
            section = _SECTION.match(line)
            if section:
                events = section.group(1).strip().casefold() == "events"
            elif events and line.lstrip().startswith(("Dialogue:", "Comment:")):
                if not _EVENT.match(line):
                    raise _refuse("bad_format", "the .ass has a malformed event line")
                expected += 1
        if "[Events]" not in text:
            raise _refuse("bad_format", "the .ass has no [Events] section")
    try:
        subs = pysubs2.SSAFile.from_string(text, format_=kind)
        if len(subs) != expected:
            raise ValueError(f"{expected} cue(s) in the file, {len(subs)} could be read")
        if not subs:
            raise _refuse("no_dialogue", f"the .{kind} has no cues")
        if pysubs2.formats.autodetect_format(text) != kind:
            raise ValueError("the content is not that format")
    except _Refused:
        raise
    except Exception as exc:  # pysubs2 raises many types on hostile input
        raise _refuse("bad_format", f"the .{kind} cannot be read: {exc}") from exc
    return subs


def _safety_reasons(kind: str, text: str, cards: list) -> list:
    """Links and control characters are looked for in the spoken lines only: a fansub's credits
    and signs carry links of their own. Local paths are also looked for in .ass headers."""
    spoken = text if kind == "srt" else "\n".join(card["text"] for card in cards)
    spoken_plain = "\n".join(review_record.canonical_text(card["text"]) for card in cards)
    headers = "" if kind == "srt" else "\n".join(line for line in text.split("\n") if not line.startswith("Dialogue:"))
    reasons = []
    if "\x00" in text or _CONTROL.search(spoken):
        reasons.append(Reason("control_chars", f"the .{kind} contains control or text-direction characters"))
    if _LINK.search(spoken):
        reasons.append(Reason("link_or_email", f"the .{kind} has a link or email address in its spoken lines"))
    if _LOCAL_PATH.search(spoken_plain) or _LOCAL_PATH.search(headers):
        reasons.append(Reason("local_path", f"the .{kind} contains a path from somebody's computer"))
    return reasons


def _timing_reasons(kind: str, cards: list, duration: float) -> list:
    reasons = []

    def fault(code, message):
        reasons.append(Reason(code, f"the .{kind} {message}"))

    empty = sum(card["end_ms"] <= card["start_ms"] for card in cards)
    if empty:
        fault("bad_time", f"has {empty} line(s) that do not end after they start")
    if any(b["start_ms"] < a["start_ms"] for a, b in zip(cards, cards[1:], strict=False)):
        fault("out_of_order", "has lines out of time order")
    overlaps, shown_until = 0, 0
    for card in sorted(cards, key=lambda c: (c["start_ms"], c["end_ms"])):
        overlaps += card["start_ms"] < shown_until
        shown_until = max(shown_until, card["end_ms"])
    if overlaps:
        fault("overlap", f"has {overlaps} overlapping line(s)")
    last = shown_until / 1000
    if last > duration + END_TOLERANCE_S:
        fault("past_end", f"has a line ending at {last:.1f}s, after the episode's {duration:.1f}s")
    if last / duration < publish_gate.MIN_COVER:
        fault("low_coverage", f"stops at {last:.1f}s of {duration:.1f}s ({last / duration:.0%} of the episode)")
    per_minute = len(cards) / (duration / 60)
    if per_minute < publish_gate.MIN_CARDS_PER_MIN:
        fault("too_few_cards", f"has {per_minute:.1f} lines per minute (at least {publish_gate.MIN_CARDS_PER_MIN:g})")
    return reasons


def _check_file(kind: str, data: bytes, duration: float) -> tuple:
    """(bytes to publish, note or None, reasons)."""
    if len(data) > MAX_BYTES[kind]:
        return data, None, [Reason("too_large", f"the .{kind} is over {MAX_BYTES[kind]} bytes")]
    try:
        _text_of(data)
    except UnicodeDecodeError:
        return data, None, [Reason("bad_encoding", f"the .{kind} is not UTF-8")]
    note, reasons = None, []
    if kind == "ass":
        data, stripped, embedded = _strip_sections(data)
        if stripped:
            note = "removed the Aegisub editor sections from the .ass (they hold local file paths)"
        if embedded:
            reasons.append(Reason("embedded_data", "the .ass carries embedded fonts or graphics"))
    text = _text_of(data)
    try:
        _parse(kind, text)
        cards = export_subtitles._published_cards(*((text, None) if kind == "ass" else (None, text)))
        if not cards:
            raise _refuse("no_dialogue", f"the .{kind} has no spoken lines")
    except _Refused as exc:
        return data, note, reasons + list(exc.reasons) + _safety_reasons(kind, text, [])
    return data, note, reasons + _safety_reasons(kind, text, cards) + _timing_reasons(kind, cards, duration)


# --- human review ------------------------------------------------------------------------


def _on_screen(subs, windows: list) -> Counter:
    """Everything visible during any of the windows, exactly as written."""
    return Counter(
        (e.start, e.end, e.style, e.layer, e.marginl, e.marginr, e.marginv, e.effect, e.text)
        for e in subs
        if not e.is_comment and any(e.start < end - EDGE_MS and e.end > start + EDGE_MS for start, end in windows)
    )


def _screen_changed(kind: str, old: bytes | None, new: bytes, checked: list) -> bool:
    """True when what a viewer sees during a checked line differs in this format. A format not
    published before may only show the checked lines themselves at those times."""
    windows = [(line["start_ms"], line["end_ms"]) for line in checked]
    fresh = pysubs2.SSAFile.from_string(_text_of(new), format_=kind)
    if old is None:
        known = {(line["start_ms"], line["end_ms"], line["text_sha256"]) for line in checked}
        return any((e[0], e[1], review_record.text_sha256(e[8])) not in known for e in _on_screen(fresh, windows).elements())
    prior = pysubs2.SSAFile.from_string(_text_of(old), format_=kind)
    if _on_screen(prior, windows) != _on_screen(fresh, windows):
        return True
    return kind == "ass" and (
        any(fresh.styles.get(name) != style for name, style in prior.styles.items())
        or any(prior.info.get(name) != fresh.info.get(name) for name in _LAYOUT_INFO)
    )


def _review_reasons(entry: dict, prior: dict | None, record: dict | None, old_files: dict, files: dict) -> list:
    """Why publishing `record` with `files` would replace something a person has reviewed."""
    if entry["status"] == "reviewed" or (prior and prior["declared_reviewed"]):
        return [Reason("reviewed", "the published file has been reviewed; an unreviewed file never replaces it")]
    checked = [line for line in prior["lines"] if line["checked"]] if prior else []
    if not checked:
        return []
    changed = bool(review_record.check_loss(prior, record)) or any(
        files[kind] is not None and _screen_changed(kind, old_files[kind], files[kind], checked) for kind in KINDS
    )
    if not changed:
        return []
    return [Reason("needs_second_install", "it changes what is shown during a line a person has checked")]


# --- the verdict -------------------------------------------------------------------------


def check_contribution(submission, published=None) -> Verdict:
    """Accept or refuse one contribution. Never raises and never changes its arguments."""
    try:
        return _check(submission, published)
    except _Refused as exc:
        return Verdict(False, exc.reasons)
    except Exception as exc:  # an unforeseen input is refused, never published
        return Verdict(False, (Reason("check_failed", f"the checks could not finish: {type(exc).__name__}: {exc}"),))


def _check(submission, published) -> Verdict:
    key, duration, files = _envelope(submission)
    entry = prior = old_files = None
    if published is not None:
        entry, prior, old_files = _published_state(key, published)
    if submission.get("base_sha256") != (entry["sha256"] if entry else None):
        raise _refuse("stale_base", "it was not made from the version that is published now")

    notes, reasons = [], []
    if entry:
        known = _positive_seconds(entry.get("duration_seconds"))
        if known is None:
            notes.append("the published entry has no duration; used the contributor's")
        else:
            if abs(known - duration) > END_TOLERANCE_S:
                notes.append(f"used the published duration {known:.1f}s, not the contributor's {duration:.1f}s")
            duration = known
        for kind in KINDS:
            if old_files[kind] is not None and files[kind] is None:
                reasons.append(Reason("format_dropped", f"the published .{kind} is missing from the contribution"))
    for kind in KINDS:
        if files[kind] is None:
            continue
        files[kind], note, found = _check_file(kind, files[kind], duration)
        notes += [note] if note else []
        reasons += found
    if reasons:
        raise _Refused(*reasons)

    ass_text, srt_text = (None if files[kind] is None else _text_of(files[kind]) for kind in KINDS)
    digest = export_subtitles.content_hash(ass_text, srt_text)
    if entry and digest == entry["sha256"]:
        raise _refuse("unchanged", "it is identical to what is published")
    subtitle = export_subtitles._subtitle_hashes(files["ass"], files["srt"])
    cards = export_subtitles._published_cards(ass_text, srt_text)
    try:
        if prior:
            record = review_record.reconcile(prior, subtitle, cards)
        elif entry:
            record = review_record.legacy_record(key, subtitle, cards)
        else:
            record = review_record.new_record(key, subtitle, cards)
        data, pointer = export_subtitles._record_file(key, record)
    except review_record.ReviewRecordError as exc:
        raise _refuse("bad_format", f"its lines cannot be recorded: {exc}") from exc

    status = review_record.manifest_status(record)
    replaces = None
    if entry:
        reasons = _review_reasons(entry, prior, record, old_files, files)
        if reasons:
            raise _Refused(*reasons)
        status = export_subtitles._higher_status(entry["status"], status)
        replaces = {
            "sha256": entry["sha256"],
            "record_sha256": entry["review"]["sha256"] if prior else None,
            "files": dict(entry["files"]),
        }
    return Verdict(
        True,
        status=status,
        files=files,
        record=data,
        record_pointer=pointer,
        sha256=digest,
        replaces=replaces,
        notes=tuple(notes),
    )
