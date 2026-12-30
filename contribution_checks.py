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

A file is accepted only where what is written and what pysubs2 reads are the same: every timing
line and time field is the one pysubs2 would write for the value it read, every ``.srt`` cue
body is its text once the style tags are removed, and every section heading pysubs2 sees is a
known one. Anything it would skip, repair or reinterpret is refused.

A refusal lists every reason found. An accepted verdict carries the files to publish, their
checked-lines record and pointer, the status, the content hash and, for a replacement, the
hashes of the version it replaces. Thresholds are fixed here, never read from the environment,
so every host returns the same verdict. The checks see text and timestamps only: nothing is
compared with the audio.
"""

from __future__ import annotations

import bisect
import hashlib
import math
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from itertools import accumulate

import pysubs2
from pysubs2.formats.subrip import SubripFormat
from pysubs2.formats.substation import SECTION_HEADING, SubstationFormat

import publish_gate
import review_record
from tools import export_subtitles

KINDS = ("ass", "srt")
# The largest published .ass measured 2026-12-29 was 112 MiB uncompressed (0.7 MiB as .ass.xz):
# heavy sign typesetting. A lower ceiling would refuse the project's own files. The largest
# published .srt was 95 KB; pysubs2's tag regexes get very slow on hostile ones much larger.
MAX_BYTES = {"ass": 128 * 1024 * 1024, "srt": 1024 * 1024}
END_TOLERANCE_S = 0.5
# Cue edges this close to a checked line are touching it, not on screen with it: .ass times
# are centiseconds and .srt times milliseconds.
EDGE_MS = 10
# Longest lines measured in the published files 2026-12-29: 884k characters for an .ass event
# (a drawn sign), 14k for an .ass header, under 1k for an .srt block. Longer text is refused
# before anything parses it.
MAX_EVENT_LINE = 2 * 1024 * 1024
MAX_HEADER_LINE = 64 * 1024
MAX_SRT_BLOCK = 2 * review_record.MAX_TEXT_CHARS
# pysubs2's heading regex is quadratic on an unclosed bracket, so a longer one never reaches it.
MAX_HEADING_LINE = 200
# pysubs2 is also quadratic in a run of spaces or blank lines inside an .srt cue.
_SRT_LONG_SPACE = re.compile(r"\s{100}")

_FIELDS = {"episode_key", "rights_confirmed", "duration_seconds", "base_sha256", "files"}
_HEX64 = re.compile(r"[0-9a-f]{64}\Z")
_LINE = re.compile(r"[^\r\n]*(?:\r\n|\r|\n)|[^\r\n]+\Z")
_SECTION = re.compile(r"\ufeff?\s*\[(.*)\]\s*\Z")
# Layer, start, end, then the six fields before the text. pysubs2 fills in defaults for a broken event.
# Only spaces and tabs may lead: pysubs2 also strips characters a player keeps.
_EVENT = re.compile(r"[ \t]*(?:Dialogue|Comment):[^,]*,([^,]*),([^,]*),(?:[^,]*,){6}")
_EDITOR_SECTIONS = ("aegisub project garbage", "aegisub extradata")
_EMBEDDED_SECTIONS = ("fonts", "graphics")
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]")
# Every repeat is bounded: these run over untrusted text of any length.
# A bare domain needs an ending that is not an English word ("done.It is" is a typo, not a link);
# any other ending counts when a path follows it, as in a shortened link.
_LINK = re.compile(
    r"https?://|(?<!\w)www\.[\w-]{1,63}\.\w{2}|[\w.+-]@[\w-]{1,63}\.[a-z]{2}"
    r"|[\w-]\.(?:com|net|org|info|biz|xyz|io|gg|ly|app|dev)(?![\w-])|[\w-]\.[a-z]{2,24}/[\w-]",
    re.IGNORECASE,
)
# Characters that take no space on screen, so a link reads the same with them in it.
_INVISIBLE = re.compile(r"[\u00ad\u034f\u061c\u180e\u200b-\u200f\u2060-\u2064\ufe00-\ufe0f\ufeff]")
_TAG = re.compile(r"\{[^}]*\}")  # a tag ends at the first closing brace, whatever it holds
_BREAK = re.compile(r"\\[Nnh]")
_OVERRIDE = re.compile(rf"\{{[^{{}}]*\}}|{_BREAK.pattern}")
_SRT_STYLE_TAG = re.compile(r"</?[ibus]>", re.IGNORECASE)
# The layouts pysubs2 assumes. A player follows the Format line, so any other one would show
# something these checks did not read.
_FORMATS = {
    "[Events]": "Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text",
    "[V4+ Styles]": "Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,"
    "StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding",
}
# The only section headers accepted, exactly as written: readers disagree about near misses, so a
# header one of them skips could hide a layout from these checks. Fonts and Graphics are
# recognised to be refused by name.
_HEADERS = frozenset(
    {
        "[Script Info]",
        "[V4+ Styles]",
        "[Events]",
        "[Aegisub Project Garbage]",
        "[Aegisub Extradata]",
        "[Fonts]",
        "[Graphics]",
    }
)
# The section each kind of line belongs in.
_PLACED = {"Style:": "[V4+ Styles]", "Dialogue:": "[Events]", "Comment:": "[Events]"}
_LOCAL_PATH = re.compile(
    r"(?<![A-Za-z])[A-Za-z]:[\\/](?=[^\\/\s])|\\\\[\w.-]{1,253}\\|(?<![\w.])/(?:home|Users|mnt|media|srv|root|var|tmp)/"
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


def _shows_link(text: str) -> bool:
    return bool(_LINK.search(_INVISIBLE.sub("", unicodedata.normalize("NFKC", text))))


def _without_tags(line: str) -> str:
    """An .ass line without its override tags. Nothing after the last closing brace can be a
    tag, and leaving it out of the search keeps a run of opening braces from being quadratic."""
    end = line.rfind("}") + 1
    return _TAG.sub("", line[:end]) + line[end:]


def _heading_text(line: str) -> str:
    return line.lstrip("\ufeff").strip()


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
        if any(_shows_link(part) for part in key.split("/")):
            reasons.append(Reason("bad_episode_key", "the episode key contains a link or email address"))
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


def _ass_events(lines: list) -> list:
    """The (start, end) fields as written of every event line, refusing a layout two readers could take differently: each
    of [V4+ Styles] and [Events] once, with its one standard Format line ahead of its entries."""
    section, seen, formatted, events = "", Counter(), Counter(), []
    for line in lines:
        bare = _heading_text(line)
        # pysubs2's own test for a heading, which allows a few characters before the bracket.
        if bare.startswith("[") or SECTION_HEADING.match(bare):
            section = line.lstrip("\ufeff").rstrip(" \t")
            if section not in _HEADERS:
                raise _refuse("bad_format", f"the .ass has an unknown section line: {section[:60]!r}")
            seen[section] += 1
            continue
        keyword = bare.partition(":")[0] + ":"
        if _PLACED.get(keyword, section) != section:
            raise _refuse("bad_format", f"the .ass has a {keyword} line outside {_PLACED[keyword]}")
        if section not in _FORMATS:
            continue
        if bare and not bare.startswith(";") and keyword not in ("Format:", *_PLACED):
            raise _refuse("bad_format", f"the .ass {section} section has a line that is not read: {bare[:60]!r}")
        if keyword == "Format:":
            fields = ",".join(field.strip() for field in bare.partition(":")[2].split(","))
            if fields != _FORMATS[section]:
                raise _refuse("bad_format", f"the .ass {section} section has a non-standard Format line")
            formatted[section] += 1
        elif keyword in _PLACED:
            if not formatted[section]:
                raise _refuse("bad_format", f"the .ass {section} section has no Format line before its entries")
            if section == "[Events]":
                fields = _EVENT.match(line)
                if not fields:
                    raise _refuse("bad_format", "the .ass has a malformed event line")
                events.append((fields[1].strip(), fields[2].strip()))
    for name in _FORMATS:
        if seen[name] != 1 or formatted[name] != 1:
            raise _refuse("bad_format", f"the .ass needs one {name} section with one Format line")
    return events


def _srt_timing_lines(lines: list) -> list:
    """Indexes of every line pysubs2 or a player could take for a timing line."""
    return [i for i, line in enumerate(lines) if "-->" in line or len(SubripFormat.TIMESTAMP.findall(line)) == 2]


def _srt_cues(lines: list) -> list:
    """(timing line, body) of each cue, the body exactly as written, less the next cue's number."""
    starts = _srt_timing_lines(lines)
    cues = []
    for start, stop in zip(starts, [*starts[1:], len(lines)], strict=False):
        body = lines[start + 1 : stop]
        if stop < len(lines) and len(body) >= 2 and body[-1].strip().isdigit() and not body[-2].strip():
            body = body[:-1]
        cues.append((lines[start].strip(), "\n".join(body).strip()))
    return cues


def _check_srt_as_written(lines: list, subs) -> None:
    """Refuse unless each timing line and body is what pysubs2 read from it."""
    cues = _srt_cues(lines)
    before = "\n".join(lines[: _srt_timing_lines(lines)[0]]).strip() if cues else ""
    if before and not before.isdigit():  # pysubs2 drops whatever precedes the first timing line
        raise _refuse("bad_format", f"the .srt has text before its first cue: {before[:60]!r}")
    if len(cues) != len(subs):
        raise _refuse("bad_format", f"the .srt has {len(cues)} timing line(s) and {len(subs)} cue(s) could be read")
    stamp = SubripFormat.ms_to_timestamp
    for (times, body), event in zip(cues, subs, strict=True):
        if times != f"{stamp(event.start)} --> {stamp(event.end)}":
            raise _refuse("bad_format", f"the .srt has a timing line that is not HH:MM:SS,mmm --> HH:MM:SS,mmm: {times[:60]!r}")
        written = _SRT_STYLE_TAG.sub("", body)
        if event.plaintext != written:
            code, what = ("markup", "markup other than <i>, <b>, <u> and <s>") if "<" in written else ("bad_format", "text")
            raise _refuse(code, f"the .srt has {what} that would not be shown as written: {body[:60]!r}")


def _check_ass_as_written(fields: list, subs) -> None:
    if len(fields) != len(subs):
        raise _refuse("bad_format", f"the .ass has {len(fields)} event line(s) and {len(subs)} could be read")
    if subs.fonts_opaque or subs.graphics_opaque:
        raise _refuse("embedded_data", "the .ass carries embedded fonts or graphics")
    stamp = SubstationFormat.ms_to_timestamp
    for written, event in zip(fields, subs, strict=True):
        if written != (stamp(event.start), stamp(event.end)):
            raise _refuse("bad_format", f"the .ass has a time that is not H:MM:SS.cc: {', '.join(written)[:60]!r}")


def _parse(kind: str, text: str):
    """The parsed file, refusing one pysubs2 would read as something other than what is written."""
    lines = text.split("\n")
    written = lines if kind == "srt" else _ass_events(lines)
    try:
        subs = pysubs2.SSAFile.from_string(text, format_=kind)
        (_check_srt_as_written if kind == "srt" else _check_ass_as_written)(written, subs)
        if not subs:
            raise _refuse("no_dialogue", f"the .{kind} has no cues")
        # The exporter's reader guesses the format from the first 10000 characters only.
        if pysubs2.formats.autodetect_format(text[:10000]) != kind:
            raise ValueError("the content is not that format")
    except _Refused:
        raise
    except Exception as exc:  # pysubs2 raises many types on hostile input
        raise _refuse("bad_format", f"the .{kind} cannot be read: {exc}") from exc
    return subs


def _safety_reasons(kind: str, text: str, subs, cards: list) -> list:
    """Links are looked for in everything a viewer sees (not in comments or headers, where fansub
    credits keep theirs), control characters in the spoken lines, local paths in the spoken lines
    and .ass headers."""
    plain = "\n".join(review_record.canonical_text(card["text"]) for card in cards)
    if kind == "srt":
        spoken, headers, visible = text, "", _SRT_STYLE_TAG.sub("", text)
    else:
        spoken = "\n".join(card["text"] for card in cards)
        headers = "\n".join(line for line in text.split("\n") if not line.startswith("Dialogue:"))
        shown = (event.text for event in subs or () if not event.is_comment)
        visible = "\n".join(_BREAK.sub(" ", _without_tags(line)) for line in shown)
    reasons = []
    if "\x00" in text or _CONTROL.search(spoken):
        reasons.append(Reason("control_chars", f"the .{kind} contains control or text-direction characters"))
    if _shows_link(visible):
        reasons.append(Reason("link_or_email", f"the .{kind} shows a link or email address"))
    if _LOCAL_PATH.search(plain) or _LOCAL_PATH.search(headers):
        reasons.append(Reason("local_path", f"the .{kind} contains a path from somebody's computer"))
    return reasons


def _overlong(kind: str, text: str) -> bool:
    """Lengths checked before anything parses the file. An .srt cue runs to the next timing line,
    blank lines included."""
    if kind == "srt" and _SRT_LONG_SPACE.search(text):
        return True
    block = 0
    for line in text.split("\n"):
        if kind == "ass":
            limit = MAX_EVENT_LINE if line.startswith(("Dialogue:", "Comment:")) else MAX_HEADER_LINE
            if "[" in _heading_text(line)[:4]:
                limit = MAX_HEADING_LINE
            if len(line) > limit:
                return True
        else:
            if len(line) > review_record.MAX_TEXT_CHARS:
                return True
            block = 0 if _srt_timing_lines([line]) else block + len(line) + 1
            if block > MAX_SRT_BLOCK:
                return True
    return False


def _spoken_cards(kind: str, text: str, subs) -> list:
    """The spoken lines as the exporter reads them, after bounding what its regexes will see."""
    merged = kind == "ass" and export_subtitles.DIALOGUE_STYLE in subs.styles
    for event in subs:
        if event.is_comment or (merged and event.style != export_subtitles.DIALOGUE_STYLE):
            continue
        if len(event.text) > review_record.MAX_TEXT_CHARS:
            raise _refuse("line_too_long", f"the .{kind} has a spoken line over {review_record.MAX_TEXT_CHARS} characters")
        if "{" in _OVERRIDE.sub("", event.text):
            raise _refuse("bad_format", f"the .{kind} has a spoken line with an unclosed override tag")
    cards = export_subtitles._published_cards(*((text, None) if kind == "ass" else (None, text)))
    if not cards:
        raise _refuse("no_dialogue", f"the .{kind} has no spoken lines")
    return cards


def _timing_reasons(kind: str, cards: list, events: list, duration: float) -> list:
    """Order, overlap and coverage are judged on the spoken cards; a time that cannot be right is
    refused in any event shown, signs included."""
    reasons = []

    def fault(code, message):
        reasons.append(Reason(code, f"the .{kind} {message}"))

    empty = sum(card["end_ms"] <= card["start_ms"] for card in cards)
    empty = max(empty, sum(event.end < event.start for event in events))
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
    latest = max([shown_until, *(event.end for event in events)]) / 1000
    if latest > duration + END_TOLERANCE_S:
        fault("past_end", f"has a line ending at {latest:.1f}s, after the episode's {duration:.1f}s")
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
        raw = _text_of(data)
    except UnicodeDecodeError:
        return data, None, [Reason("bad_encoding", f"the .{kind} is not UTF-8")]
    if _overlong(kind, raw):
        return data, None, [Reason("line_too_long", f"the .{kind} has a line or cue too long to be a subtitle")]
    note, reasons = None, []
    if kind == "ass":
        data, stripped, embedded = _strip_sections(data)
        if stripped:
            note = "removed the Aegisub editor sections from the .ass (they hold local file paths)"
        if embedded:
            reasons.append(Reason("embedded_data", "the .ass carries embedded fonts or graphics"))
    text = _text_of(data)
    subs = None
    try:
        subs = _parse(kind, text)
        cards = _spoken_cards(kind, text, subs)
    except _Refused as exc:
        return data, note, reasons + list(exc.reasons) + _safety_reasons(kind, text, subs, [])
    events = [event for event in subs if not event.is_comment]
    return data, note, reasons + _safety_reasons(kind, text, subs, cards) + _timing_reasons(kind, cards, events, duration)


# --- human review ------------------------------------------------------------------------


def _timed_items(kind: str, data: bytes) -> tuple:
    """(everything a player would show as (start, end, ...), the parsed file), each item holding
    its fields as written. Refuses a file that is not read as written."""
    if kind == "ass":
        data = _strip_sections(data)[0]
    text = _text_of(data)
    if _overlong(kind, text):
        raise _refuse("line_too_long", f"the .{kind} has a line or cue too long to be a subtitle")
    subs = _parse(kind, text)
    lines = text.split("\n")
    if kind == "srt":
        return [(event.start, event.end, body) for event, (_times, body) in zip(subs, _srt_cues(lines), strict=True)], subs
    written = [line.strip().partition(":") for line in lines if line.strip().startswith(("Dialogue:", "Comment:"))]
    items = []
    for event, (keyword, _colon, rest) in zip(subs, written, strict=True):
        if keyword == "Dialogue":
            layer, _start, _end, style, _name, *others = rest.strip().split(",", 9)
            items.append((event.start, event.end, style, layer, *others))
    return items, subs


def _on_screen(items: list, windows: list) -> Counter:
    """The items visible during any of the windows."""
    windows = sorted(windows)
    starts = [start for start, _end in windows]
    shown_until = list(accumulate((end for _start, end in windows), max))

    def visible(item):
        before = bisect.bisect_left(starts, item[1] - EDGE_MS)
        return before > 0 and shown_until[before - 1] > item[0] + EDGE_MS

    return Counter(item for item in items if visible(item))


def _style_lines(data: bytes) -> dict:
    lines = (line.strip() for line in _text_of(data).split("\n"))
    return {line.partition(":")[2].split(",")[0].strip(): line for line in lines if line.startswith("Style:")}


def _screen_changed(kind: str, old: bytes | None, new: bytes, checked: list) -> bool:
    """True when what a viewer sees during a checked line differs in this format. A format not
    published before may only show the checked lines themselves at those times."""
    windows = [(line["start_ms"], line["end_ms"]) for line in checked]
    items, fresh = _timed_items(kind, new)
    if old is not None:
        try:
            old_items, prior = _timed_items(kind, old)
        except _Refused:  # what it shows cannot be known, so nothing may be said to match it
            return True
    if old is None:
        known = {(line["start_ms"], line["end_ms"], line["text_sha256"]) for line in checked}
        return any(
            (e[0], e[1], review_record.text_sha256(_SRT_STYLE_TAG.sub("", e[-1]))) not in known
            for e in _on_screen(items, windows)
        )
    if _on_screen(old_items, windows) != _on_screen(items, windows):
        return True
    if kind != "ass":
        return False
    # Styles as written: pysubs2 puts a default in place of a value it cannot read.
    written = _style_lines(new)
    return any(written.get(name) != line for name, line in _style_lines(old).items()) or any(
        prior.info.get(name) != fresh.info.get(name) for name in _LAYOUT_INFO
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
