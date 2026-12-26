#!/usr/bin/env python3
"""Split a human correction across two cards when the one it is repairing is too
narrow to hold it, but a legal split exists.

.procoder/todo/20260829-split-a-card-so-a-human-correction-fits.md. `repair.fits_card`
refuses a correction that cannot be displayed on the card it is repairing -- correct for
a MACHINE proposal, but a reviewer has listened to the line and typed what they heard,
and a card one character too narrow throws that transcription away. A wording over
`MAX_LINE`/`MAX_CHARS` splits at the best-ranked boundary that fits the card's own
duration and MIN_DUR.

Since #309 a human's `correct`/`force` wording may exceed the reading-speed limit
(`reflow.MAX_CPS`): a correction has to say what the audio says. So for human wording a
split that passes every limit (including reading speed) is preferred, and when none
does, a split whose halves pass line length, line count, card characters and MIN_DUR is
accepted even if the halves are over MAX_CPS. `allow_over_cps=False` (the default, and
the only mode a machine proposal or an `accept` verdict ever sees) keeps the strict
every-limit check.

Scope, settled 2026-09-02: HUMAN `correct`/`force` verdicts only. A machine repair
proposal that does not fit is still refused outright by `fits_card` -- C1 stays
absolute for that path, which is where it earns its keep.

Derived at srt/ass-write time only, never written into conf.json: the split is a pure
function of the human's stored correction text and the card's own immutable timing,
neither of which ever changes, so it reproduces byte-identically every time it is
re-derived. One durable card, one index, forever -- no renumbering, no migration.
"""

from __future__ import annotations

import re

import reflow

# Ranked candidate cut points: a sentence end is the strongest signal that the two
# halves are independently readable, a clause end (comma/semicolon/colon) the next
# best, and a bare word boundary the fallback when the line has no punctuation at all.
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")
_CLAUSE_END = re.compile(r"(?<=[,;:])\s+")
_WORD_BOUNDARY = re.compile(r"\s+")


def card_words(words_doc, start, end):
    """This card's own ASR words, in order, for the word-alignment path in
    ``_duration_split`` -- or None when there is nothing safe to align to.

    Only words with BOTH a start and end falling inside [start, end] are included. A word
    punctuation.restore() inserted with no timing of its own is excluded rather than
    guessed at: the word-count check then naturally sees fewer words than the text has and
    falls back to proportional, which is the safe default, not a special case to detect
    here.

    Lives here, beside its only consumer, because BOTH writers of the shipped srt select
    this window -- `repair.process` and `review_apply.apply_episode`. When review_apply
    filtered independently it compared a `None` timestamp against a float and raised
    before the proportional fallback could be reached; two writers of one window is the
    same drift `fits_card` is imported to prevent."""
    if not words_doc:
        return None

    def _in_window(w):
        s, e = w.get("start"), w.get("end")
        return s is not None and e is not None and s >= start - reflow.EPS and e <= end + reflow.EPS

    words = [w for w in words_doc.get("words", []) if _in_window(w)]
    return words or None


def _candidates(text: str) -> list[int]:
    """Character offsets into `text` where the second half would start, ranked best
    first (sentence end, then clause end, then any word boundary), each offset
    appearing once even if more than one pattern matches it."""
    seen: set[int] = set()
    out: list[int] = []
    for pattern in (_SENTENCE_END, _CLAUSE_END, _WORD_BOUNDARY):
        for m in pattern.finditer(text):
            pos = m.end()
            if 0 < pos < len(text) and pos not in seen:
                seen.add(pos)
                out.append(pos)
    return out


def _duration_split(text1: str, text2: str, total_dur: float, words: list | None) -> tuple[float, float]:
    """(dur1, dur2) summing to ``total_dur - reflow.MIN_GAP`` -- the standard gap every
    other pair of adjacent cards in the library gets, taken out of the total rather than
    added on top of it.

    Word-aligned when ``words`` (the ORIGINAL card's own ASR words, in order) covers
    exactly as many words as ``text1``+``text2`` combined: the correction is then a 1:1
    substitution of the original, so real speech timing exists to cut at. Anything else --
    a different word count, no word data, or a word missing its own timing (punctuation
    restoration can insert one with neither) -- falls back to character share, the only
    thing always available for a freely-typed rewrite."""
    avail = total_dur - reflow.MIN_GAP
    n1 = len(text1.split())
    if words is not None and len(words) == n1 + len(text2.split()) and n1 > 0:
        try:
            w_start = words[0]["start"]
            w_cut = words[n1 - 1]["end"]
            w_end = words[-1]["end"]
            span = w_end - w_start
            if None not in (w_start, w_cut, w_end) and span > 0:
                dur1 = (w_cut - w_start) / span * avail
                return dur1, avail - dur1
        except (KeyError, TypeError, ZeroDivisionError):
            pass
    total_chars = len(text1) + len(text2)
    dur1 = avail * len(text1) / total_chars
    return dur1, avail - dur1


def _first_legal_split(text: str, start: float, end: float, words: list | None, *, check_cps: bool):
    """The first ranked cut whose two halves are legal at ``check_cps``, or None."""
    dur = end - start
    for pos in _candidates(text):
        t1, t2 = text[:pos].strip(), text[pos:].strip()
        if not t1 or not t2:
            continue
        dur1, dur2 = _duration_split(t1, t2, dur, words)
        if dur1 < reflow.MIN_DUR - reflow.EPS or dur2 < reflow.MIN_DUR - reflow.EPS:
            continue
        if reflow.layout_faults(reflow.wrap_balance(t1), dur1, check_cps=check_cps):
            continue
        if reflow.layout_faults(reflow.wrap_balance(t2), dur2, check_cps=check_cps):
            continue
        mid = start + dur1
        return (
            {"start": start, "end": mid, "text": t1},
            {"start": mid + reflow.MIN_GAP, "end": end, "text": t2},
        )
    return None


def find_legal_split(text: str, start: float, end: float, words: list | None = None, *, allow_over_cps: bool = False):
    """The best-ranked way to show ``text`` as TWO cards spanning ``[start, end]`` instead
    of one, or ``None`` if none of the candidate cuts produces two individually legal
    halves. Tries `_candidates(text)` in rank order and returns the first that works --
    never the shortest, cheapest, or most-balanced split, since a later-but-worse-ranked
    candidate succeeding first would defeat the whole point of ranking them.

    With ``allow_over_cps=True`` (human `correct`/`force` wording only), a split passing
    every limit is still preferred; only when none exists is a second pass accepted that
    ignores reading speed while keeping line length, line count, card characters and
    MIN_DUR.

    A cut that leaves either side empty (an out-of-range or trailing position) is skipped,
    not accepted as a zero-length card."""
    split = _first_legal_split(text, start, end, words, check_cps=True)
    if split is not None or not allow_over_cps:
        return split
    return _first_legal_split(text, start, end, words, check_cps=False)
