"""The split editor's pure core (#308): split one card, move words to a neighbour, validate.

No I/O and no callers yet: storage, apply and the API come next, then the page. A card is the
conf.json dict (``start``, ``end``, ``text``, optional ``source_start``/``source_end``);
``words`` is the episode's words sidecar as ``common.read_words`` returns it. Inputs are never
changed.

A person's wording may exceed reading speed (#309), so the limits checked here are line
length, line count and characters per card, plus MIN_DUR and no overlap. Times are compared
in whole milliseconds, the resolution of an SRT file and of ``decisions.card_identity``.
"""

from __future__ import annotations

import math

import card_split
import decisions
import reflow


class EditError(ValueError):
    """An edit that cannot be built or checked at all. ``rule`` names why: ``bad_time`` (a
    card or bound given as it stands has no finite number for a time), ``bad_cut``,
    ``bad_count`` or ``bad_direction``."""

    def __init__(self, rule: str, message: str):
        super().__init__(message)
        self.rule = rule


def _ms(seconds: float) -> int:
    return round(seconds * 1000)


def _finite(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _require_times(*values) -> None:
    """For the cards an edit starts from. Times a person submits are reported, not raised."""
    if not all(_finite(v) for v in values):
        raise EditError("bad_time", f"card times must be finite numbers, not {list(values)}")


def _whole(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _require_direction(to: str) -> None:
    if to not in ("previous", "next"):
        raise EditError("bad_direction", f"words move to 'previous' or 'next', not {to!r}")


def _card(start: float, end: float, text: str) -> dict:
    return {"start": round(start, 3), "end": round(end, 3), "text": text}


def window(card: dict, previous: dict | None, following: dict | None, audio_duration: float | None = None) -> tuple:
    """``(lo, hi)``: the card's own time plus the silent gap either side, keeping MIN_GAP from
    each neighbour. A neighbour already closer than that never pushes the card off its own
    time. With no following card the end is the audio's, or the card's when that is unknown.

    ``previous`` and ``following`` must be the neighbours as they will ship, after saved edits
    and removals, or two cards could claim the same gap."""
    start, end = card.get("start"), card.get("end")
    _require_times(
        start,
        end,
        *([] if previous is None else [previous.get("end")]),
        *([] if following is None else [following.get("start")]),
    )
    lo = 0.0 if previous is None else min(start, previous["end"] + reflow.MIN_GAP)
    hi = max(end, audio_duration or end) if following is None else max(end, following["start"] - reflow.MIN_GAP)
    return (round(lo, 3), round(hi, 3))


def _word_times(card: dict, words: dict | None) -> list | None:
    """``(start, end)`` for each whitespace-separated word of the card, or None when the ASR
    records cannot be matched one to one.

    Words are selected by the card's source times (its words' own span; reflow may have
    displaced the card). A hyphenated word arrives as two records and counts once, by
    ``reflow._text``'s joining rule; a record holding several words (a segment transcribed
    without word timestamps) makes the card unusable. Only the count is compared, as in
    ``card_split``: corrected spelling still lines up with the speech."""
    start, end = decisions.card_source_times(card)
    # conf.json rounds source times to the millisecond; the words sidecar does not.
    records = card_split.card_words(words, start - 0.0005, end + 0.0005)
    if not records:
        return None
    times: list = []
    seen: list = []
    for record in records:
        seen.append(record)
        added = len(reflow._text(seen).split()) - len(times)
        if added == 1:
            times.append((record["start"], record["end"]))
        elif added == 0 and times:
            if record["text"].strip():
                times[-1] = (times[-1][0], record["end"])
        elif added != 0:
            return None
    return times if len(times) == len(card["text"].split()) else None


# --- split -----------------------------------------------------------------------------


def _default_cut(text: str) -> int:
    """Words before the best break (sentence, then clause, then any space) that leaves both
    halves within the line and character limits; the middle word when none does."""
    for pos in card_split._candidates(text):
        halves = (text[:pos].strip(), text[pos:].strip())
        if not any(reflow.layout_faults(reflow.wrap_balance(half), 1.0, check_cps=False) for half in halves):
            return len(halves[0].split())
    return len(text.split()) // 2


def _before(start: float, end: float) -> tuple:
    """``(end, start)`` of a boundary: the later card's start, and the earlier card's end
    pulled back to leave MIN_GAP. Both are rounded to the millisecond first, so rounding the
    result can never shave the gap."""
    start = round(start, 3)
    return (min(round(end, 3), round(start - reflow.MIN_GAP, 3)), start)


def _word_spans(card: dict, times: list, cuts: list) -> list | None:
    edges = [0, *cuts, len(times)]
    spans = [[times[a][0], times[b - 1][1]] for a, b in zip(edges, edges[1:], strict=False)]
    spans[0][0], spans[-1][1] = card["start"], card["end"]
    for left, right in zip(spans, spans[1:], strict=False):
        left[1], right[0] = _before(right[0], left[1])
    inside = all(_ms(card["start"]) <= _ms(s) < _ms(e) <= _ms(card["end"]) for s, e in spans)
    return spans if inside else None


def _shared_spans(card: dict, texts: list) -> list:
    """The card's time shared by character count, MIN_GAP between parts, no part under
    MIN_DUR when the card has room for that (judged in whole milliseconds, so exactly enough
    room counts). A card too short for its parts and gaps yields empty or reversed spans."""
    room = _ms(card["end"]) - _ms(card["start"]) - _ms(reflow.MIN_GAP) * (len(texts) - 1)
    avail = card["end"] - card["start"] - reflow.MIN_GAP * (len(texts) - 1)
    total = sum(len(t) for t in texts)
    roomy = room >= _ms(reflow.MIN_DUR) * len(texts)
    spans, at = [], card["start"]
    for i, text in enumerate(texts):
        end = at + avail * len(text) / total
        if roomy:  # leave this part and every later one at least MIN_DUR
            latest = card["end"] - (len(texts) - 1 - i) * (reflow.MIN_DUR + reflow.MIN_GAP)
            end = min(max(end, at + reflow.MIN_DUR), latest)
        end = round(end, 3)
        spans.append([at, end])
        at = round(end + reflow.MIN_GAP, 3)
    spans[-1][1] = card["end"]
    return spans


def _widened(card: dict, parts: int, lo: float, hi: float) -> dict:
    """The card's time grown inside ``lo``..``hi`` towards room for ``parts`` parts of MIN_DUR:
    later first, then earlier."""
    need = parts * reflow.MIN_DUR + (parts - 1) * reflow.MIN_GAP
    end = min(hi, max(card["end"], round(card["start"] + need, 3)))
    return {"start": max(lo, min(card["start"], round(end - need, 3))), "end": end}


def _stretch(spans: list, lo: float, hi: float) -> None:
    """Lengthen a short first or last part: into the pause beside it first, then outward into
    the window. Short middle parts are left for the person to adjust."""
    first, last = spans[0], spans[-1]
    first[1] = round(max(first[1], min(first[0] + reflow.MIN_DUR, spans[1][0] - reflow.MIN_GAP)), 3)
    last[0] = round(min(last[0], max(last[1] - reflow.MIN_DUR, spans[-2][1] + reflow.MIN_GAP)), 3)
    first[0] = max(lo, min(first[0], round(first[1] - reflow.MIN_DUR, 3)))
    last[1] = min(hi, max(last[1], round(last[0] + reflow.MIN_DUR, 3)))


def split_card(
    card: dict,
    previous: dict | None = None,
    following: dict | None = None,
    *,
    words: dict | None = None,
    text: str | None = None,
    cuts: list | None = None,
    audio_duration: float | None = None,
) -> dict:
    """A prefilled split of ``card`` into ``len(cuts) + 1`` parts (two by default).

    ``text`` is the reviewer's wording when it differs from the card's. ``cuts`` are the word
    indices where each later part starts. Returns ``{"parts", "window", "timing"}``; timing is
    ``"words"`` or ``"proportional"`` (shared by character count, because the words could not
    be matched), so the page can say which. The parts are a starting point: the person edits
    them and ``check_split`` judges the result."""
    lo, hi = window(card, previous, following, audio_duration)
    tokens = (card["text"] if text is None else text).split()
    if cuts is None:
        cuts = [_default_cut(" ".join(tokens))]
    if not isinstance(cuts, (list, tuple)) or not all(_whole(c) for c in cuts):
        raise EditError("bad_cut", f"cuts must be a list of word indices, not {cuts!r}")
    edges = [0, *cuts, len(tokens)]
    if not cuts or any(a >= b for a, b in zip(edges, edges[1:], strict=False)):
        raise EditError("bad_cut", f"cuts {cuts} do not divide {len(tokens)} word(s) into non-empty parts")
    texts = [" ".join(tokens[a:b]) for a, b in zip(edges, edges[1:], strict=False)]

    times = _word_times({**card, "text": " ".join(tokens)}, words)
    spans = _word_spans(card, times, cuts) if times else None
    timing = "words" if spans else "proportional"
    if not spans:
        spans = _shared_spans(card, texts)
        if any(_ms(e) <= _ms(s) for s, e in spans):  # not even positive parts fit the card
            spans = _shared_spans(_widened(card, len(texts), lo, hi), texts)
    _stretch(spans, lo, hi)
    parts = [_card(s, e, t) for (s, e), t in zip(spans, texts, strict=True)]
    return {"parts": parts, "window": (lo, hi), "timing": timing}


# --- validation ------------------------------------------------------------------------


def _timed(card: dict) -> bool:
    values = (card.get("start"), card.get("end"))
    return all(_finite(v) for v in values) and _ms(values[1]) > _ms(values[0])


def _card_rules(card: dict) -> list:
    """The rules one card breaks on its own."""
    rules = []
    if decisions.is_blank(card.get("text")):
        rules.append("empty_text")
    if not _timed(card):
        return [*rules, "bad_time"]
    if _ms(card["end"]) - _ms(card["start"]) < _ms(reflow.MIN_DUR):
        rules.append("under_min_dur")
    wrapped = reflow.wrap_balance(" ".join((card.get("text") or "").split()))
    return rules + reflow.layout_faults(wrapped, card["end"] - card["start"], check_cps=False)


def _overlaps(cards: list) -> list:
    """``parts_overlap`` for each card starting less than MIN_GAP after the one before."""
    return [
        {"rule": "parts_overlap", "part": i}
        for i in range(1, len(cards))
        if _timed(cards[i - 1]) and _timed(cards[i]) and _ms(cards[i]["start"]) - _ms(cards[i - 1]["end"]) < _ms(reflow.MIN_GAP)
    ]


def check_split(parts: list, bounds: tuple) -> list:
    """Every rule the parts break, as ``{"rule", "part"}`` (``part`` is None for the split as
    a whole); an empty list means the split can be saved. ``bounds`` is ``window()``."""
    _require_times(*bounds)
    failures = [{"rule": "too_few_parts", "part": None}] if len(parts) < 2 else []
    for i, part in enumerate(parts):
        rules = _card_rules(part)
        if _timed(part):
            if _ms(part["start"]) < _ms(bounds[0]):
                rules.append("overlaps_previous")
            if _ms(part["end"]) > _ms(bounds[1]):
                rules.append("overlaps_next")
        failures += [{"rule": rule, "part": i} for rule in rules]
    return failures + _overlaps(parts)


def check_move(cards: list, left: dict, right: dict, to: str) -> list:
    """Every rule a word move breaks. ``cards`` is the new ``[left, right]`` pair; ``left``
    and ``right`` are the cards as they were.

    Only the boundary between the two may change. The joined card must meet every limit. The
    card that gave up words is not blamed for a text limit it already broke, so words can be
    taken off a card that is too long; it did lose time, so MIN_DUR is always checked."""
    _require_direction(to)
    _require_times(left.get("start"), left.get("end"), right.get("start"), right.get("end"))
    donor = 0 if to == "next" else 1
    failures = []
    for i, (new, old) in enumerate(zip(cards, (left, right), strict=True)):
        rules = _card_rules(new)
        if i == donor:
            already = _card_rules(old)
            rules = [r for r in rules if not (r.startswith("over_") and r in already)]
        elif _timed(new):
            # A join across a long silence leaves the card on screen through it.
            longest = max(reflow.MAX_DUR, old["end"] - old["start"])
            if _ms(new["end"]) - _ms(new["start"]) > _ms(longest):
                rules.append("over_max_dur")
        edge = "start" if i == 0 else "end"
        if _timed(new) and _ms(new[edge]) != _ms(old[edge]):
            rules.append("outer_time_changed")
        failures += [{"rule": rule, "part": i} for rule in rules]
    return failures + _overlaps(cards)


# --- moving words ----------------------------------------------------------------------


def move_words(left: dict, right: dict, count: int, to: str, *, words: dict | None = None) -> dict:
    """Move ``count`` words between two adjacent cards: ``to="next"`` sends the end of ``left``
    to ``right``, ``to="previous"`` sends the start of ``right`` to ``left``.

    The boundary moves with the words; the pair's outer times and every other card stay.
    Returns ``{"cards": [left, right], "failures", "timing"}``. To adjust the boundary, edit
    ``left["end"]``/``right["start"]`` and call ``check_move`` again."""
    _require_direction(to)
    _require_times(left.get("start"), left.get("end"), right.get("start"), right.get("end"))
    donor = left if to == "next" else right
    tokens = donor["text"].split()
    if not _whole(count) or not 0 < count < len(tokens):
        raise EditError("bad_count", f"cannot move {count} of {len(tokens)} word(s): the card must keep at least one")
    cut = len(tokens) - count if to == "next" else count  # first donor word after the boundary
    before, after = " ".join(tokens[:cut]), " ".join(tokens[cut:])
    if to == "next":
        texts = [before, f"{after} {' '.join(right['text'].split())}"]
    else:
        texts = [f"{' '.join(left['text'].split())} {before}", after]

    times = _word_times(donor, words)
    boundary = None
    if times:
        end, start = _before(times[cut][0], times[cut - 1][1])
        if _ms(left["start"]) < _ms(end) and _ms(start) < _ms(right["end"]):
            boundary = (end, start)
    timing = "words" if boundary else "proportional"
    if boundary is None:
        moved = after if to == "next" else before
        share = (donor["end"] - donor["start"]) * len(moved) / len(" ".join(tokens))
        start = left["end"] - share if to == "next" else right["start"] + share
        # An estimate has no speech to protect: give both cards MIN_DUR when the pair has room,
        # and at least a positive time each when it has not.
        earliest = left["start"] + reflow.MIN_DUR + reflow.MIN_GAP
        latest = right["end"] - reflow.MIN_DUR
        if _ms(right["end"]) - _ms(left["start"]) < 2 * _ms(reflow.MIN_DUR) + _ms(reflow.MIN_GAP):
            earliest = left["start"] + reflow.MIN_GAP + 0.001
            latest = right["end"] - 0.001
        if _ms(earliest) <= _ms(latest):
            start = min(max(start, earliest), latest)
        boundary = _before(start, start)

    spans = [[left["start"], boundary[0]], [boundary[1], right["end"]]]
    _stretch(spans, left["start"], right["end"])  # into the pause only: the outer times stay
    cards = [_card(s, e, t) for (s, e), t in zip(spans, texts, strict=True)]
    return {"cards": cards, "failures": check_move(cards, left, right, to), "timing": timing}
