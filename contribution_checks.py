#!/usr/bin/env python3
"""The automatic checks a subtitle contribution passes before it is published (#224).

A contribution carries only spoken lines and their timings. Contributors send no files, styling
or signs and songs: the publisher builds the subtitle itself, from what this module returns.

No network, no service, no writes and no caller yet: the submission service (#223) and the
publisher call `check_contribution(submission, published)`.

- ``submission``: ``{"episode_key": "show/season/episode", "rights_confirmed": True,
  "duration_seconds": float, "base_sha256": str | None,
  "lines": [{"start_ms": int, "end_ms": int, "text": str}, ...]}``. Nothing else is accepted,
  so a contributor cannot say what has been reviewed.
- ``published``: ``None`` for an episode with nothing published, else ``{"entry": manifest entry,
  "record": checked-lines record bytes | None, "files": {"ass": bytes | None, "srt": bytes | None}}``
  holding what the publisher has now (the ``.ass`` uncompressed).

A new episode gets a ``.srt``. A replacement keeps the published formats: in a published ``.ass``
only the spoken dialogue events are replaced, and every sign, song, style and header stays as
it was.

Text is refused, never cleaned: nothing that could be read as styling or an override, and no
character a viewer cannot see. Each rendered file is read back and has to hold exactly the lines
that were sent.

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
import unicodedata
from collections import deque
from dataclasses import dataclass

import pysubs2
from pysubs2.formats.substation import MAX_REPRESENTABLE_TIME, SubstationFormat

import publish_gate
import reflow
import review_record
from common import ts_srt
from tools import export_subtitles

# The longest published spoken line measured 2026-12-30 was 890 characters and the longest
# episode 46k: these leave room and keep the line wrapper's work small.
MAX_LINES = review_record.MAX_LINES
MAX_LINE_CHARS = 1000
MAX_TOTAL_CHARS = 128 * 1024
# 9:59:59.99: an .ass holds no later time and would clamp one without saying so.
MAX_MS = MAX_REPRESENTABLE_TIME
# A shorter line can round to nothing in the .ass, whose times are centiseconds.
MIN_LINE_MS = 20
END_TOLERANCE_S = 0.5

_FIELDS = {"episode_key", "rights_confirmed", "duration_seconds", "base_sha256", "lines"}
_LINE_FIELDS = {"start_ms", "end_ms", "text"}
_HEX64 = re.compile(r"[0-9a-f]{64}\Z")

# Override blocks and escapes in .ass, tags in .srt.
_MARKUP = re.compile(r"[{}<>\\]|&(?:#|[A-Za-z][A-Za-z0-9]{1,31};)")
# Controls (newlines included), format characters (zero width, text direction), surrogates,
# private use, unassigned, and the line and paragraph separators.
_HIDDEN_CATEGORIES = {"Cc", "Cf", "Cs", "Co", "Cn", "Zl", "Zp"}
# Characters outside those categories that show nothing: joiners, fillers, variation selectors.
_BLANK = re.compile("[\u034f\u115f\u1160\u17b4\u17b5\u180b-\u180f\u2800\u3164\uffa0\ufe00-\ufe0f\U000e0100-\U000e01ef]")

# Every repeat is bounded: these run over untrusted text.
# A bare domain needs an ending that is not an English word ("done.It is" is a typo, not a link);
# any other ending counts when a path follows it, as in a shortened link.
_LINK = re.compile(
    r"https?://|(?<!\w)www\.[\w-]{1,63}\.\w{2}|[\w.+-]@[\w-]{1,63}\.[a-z]{2}"
    r"|[\w-]\.(?:com|net|org|info|biz|xyz|io|gg|ly|app|dev)(?![\w-])|[\w-]\.[a-z]{2,24}/[\w-]",
    re.IGNORECASE,
)
# Characters that take no space on screen, so a link reads the same with them in it.
_INVISIBLE = re.compile(r"[\u00ad\u034f\u061c\u180e\u200b-\u200f\u2060-\u2064\ufe00-\ufe0f\ufeff]")
_LOCAL_PATH = re.compile(
    r"(?<![A-Za-z])[A-Za-z]:[\\/](?=[^\\/\s])|\\\\[\w.-]{1,253}\\|(?<![\w.])/(?:home|Users|mnt|media|srv|root|var|tmp)/"
)
# Override tags that place or draw something: an event carrying one is typesetting, not speech.
_TYPESET = re.compile(r"\\(?:pos|move|org|p[1-9])")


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


def _shows_link(text: str) -> bool:
    # Decomposed, so that a mark composed into a letter comes off with the rest.
    plain = "".join(char for char in unicodedata.normalize("NFKD", text) if not unicodedata.category(char).startswith("M"))
    return bool(_LINK.search(_INVISIBLE.sub("", plain)))


# --- the envelope -----------------------------------------------------------------------


def _envelope(submission) -> tuple:
    """(key, claimed duration, lines) of a well-formed submission."""
    if not isinstance(submission, dict):
        raise _refuse("bad_submission", "the submission is not an object")
    reasons = []
    unknown = sorted(ascii(name) for name in set(submission) - _FIELDS)
    if unknown:
        reasons.append(Reason("bad_submission", f"unknown field(s): {', '.join(unknown)[:200]}"))
    if "base_sha256" not in submission:
        reasons.append(Reason("bad_submission", "base_sha256 is missing (null for an episode with nothing published)"))
    if submission.get("rights_confirmed") is not True:
        reasons.append(Reason("rights_not_confirmed", "the contributor has not confirmed they may share the lines"))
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
    lines = submission.get("lines")
    if not isinstance(lines, list):
        reasons.append(Reason("bad_submission", "lines must be a list of {start_ms, end_ms, text}"))
    if reasons:
        raise _Refused(*reasons)
    return key, duration, lines


# --- the lines ----------------------------------------------------------------------------


def _is_ms(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= MAX_MS


def _check_size(lines: list) -> None:
    """Bounds checked before anything looks inside the text."""
    if not lines:
        raise _refuse("no_dialogue", "there are no lines")
    if len(lines) > MAX_LINES:
        raise _refuse("too_large", f"there are more than {MAX_LINES} lines")
    total = 0
    for number, line in enumerate(lines, 1):
        if not (
            isinstance(line, dict)
            and set(line) == _LINE_FIELDS
            and _is_ms(line["start_ms"])
            and _is_ms(line["end_ms"])
            and isinstance(line["text"], str)
        ):
            raise _refuse(
                "bad_line", f"line {number} is not {{start_ms, end_ms, text}} with a string and whole milliseconds up to {MAX_MS}"
            )
        if len(line["text"]) > MAX_LINE_CHARS:
            raise _refuse("line_too_long", f"line {number} is over {MAX_LINE_CHARS} characters")
        total += len(line["text"])
    if total > MAX_TOTAL_CHARS:
        raise _refuse("too_large", f"the lines hold more than {MAX_TOTAL_CHARS} characters")


def _text_faults(text: str):
    """(code, what is wrong) for one line's text."""
    hidden = bool(_BLANK.search(text)) or any(unicodedata.category(char) in _HIDDEN_CATEGORIES for char in text)
    if hidden:
        yield "control_chars", "a line break, control, text-direction or invisible character"
    elif not any(unicodedata.category(char)[0] in "LNPS" for char in text):
        yield "empty_line", "no visible text"
    if _MARKUP.search(text):
        yield "markup", "markup: braces, angle brackets, backslashes and HTML entities are not allowed"
    if _shows_link(text):
        yield "link_or_email", "a link or email address"
    if _LOCAL_PATH.search(text):
        yield "local_path", "a path from somebody's computer"


def _text_reasons(lines: list) -> list:
    found: dict = {}
    for number, line in enumerate(lines, 1):
        for code, what in _text_faults(line["text"]):
            found.setdefault((code, what), []).append(number)
    return [
        Reason(code, f"{len(numbers)} line(s) have {what} (first: line {numbers[0]})") for (code, what), numbers in found.items()
    ]


def _timing_reasons(lines: list, duration: float) -> list:
    reasons = []
    short = sum(line["end_ms"] - line["start_ms"] < MIN_LINE_MS for line in lines)
    if short:
        reasons.append(Reason("bad_time", f"{short} line(s) do not last at least {MIN_LINE_MS} ms"))
    if any(b["start_ms"] < a["start_ms"] for a, b in zip(lines, lines[1:], strict=False)):
        reasons.append(Reason("out_of_order", "the lines are out of time order"))
    overlaps, shown_until = 0, 0
    for line in sorted(lines, key=lambda c: (c["start_ms"], c["end_ms"])):
        overlaps += line["start_ms"] < shown_until
        shown_until = max(shown_until, line["end_ms"])
    if overlaps:
        reasons.append(Reason("overlap", f"{overlaps} line(s) overlap another"))
    last = shown_until / 1000
    if last > duration + END_TOLERANCE_S:
        reasons.append(Reason("past_end", f"a line ends at {last:.1f}s, after the episode's {duration:.1f}s"))
    if last / duration < publish_gate.MIN_COVER:
        reasons.append(
            Reason("low_coverage", f"the lines stop at {last:.1f}s of {duration:.1f}s ({last / duration:.0%} of the episode)")
        )
    per_minute = len(lines) / (duration / 60)
    if per_minute < publish_gate.MIN_CARDS_PER_MIN:
        reasons.append(
            Reason("too_few_cards", f"there are {per_minute:.1f} lines per minute (at least {publish_gate.MIN_CARDS_PER_MIN:g})")
        )
    return reasons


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


# --- rendering ------------------------------------------------------------------------------


def _wrap(text: str) -> str:
    """The project's line wrapping, except where it would put a number alone on a later line:
    a .srt reader takes that for the next cue's number and drops it."""
    wrapped = reflow.wrap_balance(text)
    return text if any(part.isdigit() for part in wrapped.split("\n")[1:]) else wrapped


def _events(text: str, kind: str) -> pysubs2.SSAFile:
    return pysubs2.SSAFile.from_string(text, format_=kind)


def _render_srt(lines: list) -> str:
    """The cue layout the pipeline writes (generate.py, repair.py)."""
    text = "".join(
        f"{number}\n{ts_srt(line['start_ms'] / 1000)} --> {ts_srt(line['end_ms'] / 1000)}\n{_wrap(line['text'])}\n\n"
        for number, line in enumerate(lines, 1)
    )
    read = [(e.start, e.end, review_record.canonical_text(e.text)) for e in _events(text, "srt")]
    if read != [(line["start_ms"], line["end_ms"], line["text"]) for line in lines]:
        raise _refuse("render_failed", "the .srt built from these lines does not read back as them")
    return text


def _dialogue_style(subs: pysubs2.SSAFile) -> str:
    """The style of the spoken lines: ours in a merged .ass, else the only one a dialogue-only
    file uses. Typesetting under it is refused: replacing the speech would lose it."""
    shown = [event for event in subs if not event.is_comment]
    used = {event.style for event in shown}
    style = export_subtitles.DIALOGUE_STYLE
    if style not in subs.styles:
        style = used.pop() if len(used) == 1 else None
    if style is None or any(_TYPESET.search(event.text) for event in shown if event.style == style):
        raise _refuse("unsupported_published", "the speech in the published .ass cannot be told apart from its signs")
    return style


def _event_style(line: str) -> str | None:
    fields = line.split(",", 9)
    return fields[3] if line.startswith("Dialogue:") and len(fields) == 10 else None


def _event_values(event) -> tuple:
    names = ("type", "start", "end", "style", "layer", "name", "marginl", "marginr", "marginv", "effect", "text")
    return tuple(getattr(event, name) for name in names)


def _render_ass(published: str, lines: list) -> str:
    """The published .ass with its spoken events replaced. It is edited as text, so every other
    line stays as written; a line that did not change keeps its own event."""
    stamp = SubstationFormat.ms_to_timestamp
    subs = _events(published, "ass")
    style = _dialogue_style(subs)

    def is_styled(event):
        return not event.is_comment and event.style == style

    def is_ours(event):  # an event with no words is not speech: it stays as written
        return is_styled(event) and bool(review_record.canonical_text(event.text))

    rows = published.split("\n")
    slots = [index for index, row in enumerate(rows) if _event_style(row) == style]
    old = {index: event for index, event in zip(slots, filter(is_styled, subs), strict=True) if is_ours(event)}
    kept = {(stamp(e.start), stamp(e.end), review_record.canonical_text(e.text)): rows[i] for i, e in old.items()}

    pending = deque()
    for line in lines:
        start, end = stamp(line["start_ms"]), stamp(line["end_ms"])
        text = _wrap(line["text"]).replace("\n", r"\N")
        row = kept.get((start, end, line["text"])) or f"Dialogue: 0,{start},{end},{style},,0,0,0,,{text}"
        pending.append((line["start_ms"], row))

    out, after = [], None
    for index, row in enumerate(rows):
        if index not in old:
            out.append(row)
            continue
        while pending and pending[0][0] <= old[index].start:
            out.append(pending.popleft()[1])
        after = len(out)
    if after is None:  # no spoken event to take the place of: after the last event line
        after = 1 + max(i for i, row in enumerate(out) if row.startswith(("Dialogue:", "Comment:", "Format:")))
    out[after:after] = [row for _start, row in pending]
    text = "\n".join(out)

    fresh = _events(text, "ass")
    read = sorted((stamp(e.start), stamp(e.end), review_record.canonical_text(e.text)) for e in filter(is_ours, fresh))
    sent = [(stamp(line["start_ms"]), stamp(line["end_ms"]), line["text"]) for line in lines]
    others = [_event_values(e) for e in subs if not is_ours(e)]
    if read != sent or others != [_event_values(e) for e in fresh if not is_ours(e)]:
        raise _refuse("render_failed", "the .ass built from these lines does not read back as them")
    return text


def _render(lines: list, old_files: dict | None) -> dict:
    """The files to publish: a .srt for a new episode, else the formats already published."""
    ass = old_files["ass"] if old_files else None
    srt = old_files is None or old_files["srt"] is not None
    return {
        "ass": None if ass is None else _render_ass(_text_of(ass), lines).encode("utf-8"),
        "srt": _render_srt(lines).encode("utf-8") if srt else None,
    }


def _cards(ass_text: str | None, srt_text: str | None) -> list:
    """The spoken lines, chosen as export_subtitles._published_cards chooses them, but each file
    read as the format it is: a cue's words can make a reader that guesses take it for another."""
    if ass_text is None and srt_text is None:
        return []
    subs = _events(srt_text, "srt") if ass_text is None else _events(ass_text, "ass")
    merged = ass_text is not None and export_subtitles.DIALOGUE_STYLE in subs.styles
    cards = []
    for event in subs:
        if event.is_comment or (merged and event.style != export_subtitles.DIALOGUE_STYLE):
            continue
        if not review_record.canonical_text(event.text):
            continue
        start = max(0, int(event.start))
        cards.append({"start_ms": start, "end_ms": max(start, int(event.end)), "text": event.text})
    return cards


def _check_cards(cards: list, lines: list, *, ass: bool) -> None:
    """The record is built from these cards: they have to be exactly the lines sent."""
    at = SubstationFormat.ms_to_timestamp if ass else int
    read, sent = (
        sorted((at(c["start_ms"]), at(c["end_ms"]), review_record.canonical_text(c["text"])) for c in items)
        for items in (cards, lines)
    )
    if read != sent:
        raise _refuse("render_failed", "the files built from these lines do not read back as them")


def _spoken(ass: bytes | None, srt: bytes | None) -> list:
    """The spoken lines as the exporter reads them, in comparable form."""
    cards = _cards(*(None if data is None else _text_of(data) for data in (ass, srt)))
    return [(card["start_ms"], card["end_ms"], review_record.canonical_text(card["text"])) for card in cards]


# --- the verdict -------------------------------------------------------------------------


def check_contribution(submission, published=None) -> Verdict:
    """Accept or refuse one contribution. Never raises and never changes its arguments."""
    try:
        return _check(submission, published)
    except _Refused as exc:
        return Verdict(False, exc.reasons)
    except Exception as exc:  # an unforeseen input is refused, never published
        return Verdict(False, (Reason("check_failed", f"the checks could not finish: {type(exc).__name__}: {ascii(exc)[:200]}"),))


def _check(submission, published) -> Verdict:
    key, duration, sent = _envelope(submission)
    entry = prior = old_files = None
    if published is not None:
        entry, prior, old_files = _published_state(key, published)
    if submission.get("base_sha256") != (entry["sha256"] if entry else None):
        raise _refuse("stale_base", "it was not made from the version that is published now")
    if entry and (entry["status"] == "reviewed" or (prior and prior["declared_reviewed"])):
        raise _refuse("reviewed", "the published file has been reviewed; an unreviewed file never replaces it")
    if entry and entry["status"] == "partially_reviewed" and not any(line["checked"] for line in prior["lines"]):
        raise _refuse("published_unverifiable", "part of the published file was reviewed and its record does not say which lines")

    notes = []
    if entry:
        known = _positive_seconds(entry.get("duration_seconds"))
        if known is None:
            notes.append("the published entry has no duration; used the contributor's")
        else:
            if abs(known - duration) > END_TOLERANCE_S:
                notes.append(f"used the published duration {known:.1f}s, not the contributor's {duration:.1f}s")
            duration = known

    _check_size(sent)
    reasons = _text_reasons(sent) + _timing_reasons(sent, duration)
    if reasons:
        raise _Refused(*reasons)
    # Only whitespace is left to tidy: anything canonical_text would strip has been refused.
    lines = [{**line, "text": review_record.canonical_text(line["text"])} for line in sent]

    files = _render(lines, old_files)
    if entry and _spoken(files["ass"], files["srt"]) == _spoken(old_files["ass"], old_files["srt"]):
        raise _refuse("unchanged", "its lines are the ones published now")

    ass_text, srt_text = (None if files[kind] is None else _text_of(files[kind]) for kind in ("ass", "srt"))
    subtitle = export_subtitles._subtitle_hashes(files["ass"], files["srt"])
    cards = _cards(ass_text, srt_text)
    _check_cards(cards, lines, ass=ass_text is not None)
    try:
        if prior:
            record = review_record.reconcile(prior, subtitle, cards)
        elif entry:
            record = review_record.legacy_record(key, subtitle, cards)
        else:
            record = review_record.new_record(key, subtitle, cards)
        data, pointer = export_subtitles._record_file(key, record)
    except review_record.ReviewRecordError as exc:
        raise _refuse("bad_line", f"the lines cannot be recorded: {exc}") from exc

    status = review_record.manifest_status(record)
    replaces = None
    if entry:
        if prior and review_record.check_loss(prior, record):
            raise _refuse("needs_second_install", "it changes a line a person has checked")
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
        sha256=export_subtitles.content_hash(ass_text, srt_text),
        replaces=replaces,
        notes=tuple(notes),
    )
