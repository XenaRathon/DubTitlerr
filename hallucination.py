#!/usr/bin/env python3
"""Hallucination confidence-gate for dubtitle cards (B1).

Whisper occasionally invents text over music/silence, loops an n-gram within a line, or
repeats a whole line across many cards. This module classifies reflow cards (post A1 + C1)
into DROP (near-certain garbage) vs FLAG (kept, but suspect) and collapses runaway repeat
runs. Conservative by design: a single weak signal only flags — it never deletes a line.

Pure stdlib, deterministic, runs in the subgen image. Card dicts are
{start, end, text, avg_logprob, no_speech_prob}; either confidence value may be None
(unknown). Built with help of Claude (Anthropic).
"""

from __future__ import annotations

import re
from collections import Counter

import reflow

# The two no_speech_prob-gated rules that used to live here -- `music`
# (nsp > 0.95 AND avg_logprob < -2.0 -> drop) and `maybe_silence` (nsp > 0.5 -> flag) --
# were DELETED on 2026-08-24, not tuned. `music` caught 0 of 353,879 cards, and stays at 0
# even on large-v3, whose nsp is live: none of its segments clearing 0.95 also has a
# logprob below -2.0. The conjunction does not occur in this material, so no model change
# revives it, and every reachable relaxation destroys more real dialogue than it saves.
# The full measurement -- including the precision table that forced the 2026-08-21 revert
# -- is preserved in .procoder/adr/0002-the-nsp-gated-rules-are-deleted-not-tuned.md.
# Do not re-add either rule from intuition: the ~20% precision ceiling is the thing to
# beat, not the threshold.
# FLAG thresholds (a single weaker signal -> keep but mark suspect)
LP_FLAG = -0.6
# repetition
REPEAT_MIN_TOKENS = 6  # below this a card is too short to call a loop (protects emphasis)
REPEAT_COVERAGE = 0.6  # a repeated word/1-3-gram covering >= this fraction of the card
RUN_COLLAPSE = 4  # collapse a run of >= this many near-identical consecutive cards
COLLAPSE_MAX_GAP = 2.0  # seconds between consecutive cards of the SAME loop: the
# collapse_runs loop measured in the saved zombie-s01e02 words has consecutive gaps
# 0.083, 0.4, 0.083 and 1.64 s, while the same line said again minutes later has tens
# of seconds between cards and must stay separate
# a run of >= LOOP_MIN_CARDS consecutive cards that are each only one token, >= LOOP_MIN_TOKENS tokens in all
LOOP_MIN_CARDS = 5
LOOP_MIN_TOKENS = 6

# Known whisper hallucination phrases (music/credits/UGC boilerplate). Conservative —
# only phrases that are never real dub dialogue. V2 C8: sourced from
# data/hallucination_blocklist.txt (one regex alternative per line, # comments allowed)
# so it can be tuned without a code change; falls back to this exact inline pattern if
# the file is missing/unreadable (backward-compatible, e.g. a dev checkout without data/).
_BLOCKLIST_PATTERN_FALLBACK = (
    r"amara\.org|thank you for watching|thanks for watching|thanks for your support|"
    r"please subscribe|subscribe to (the|our|my) channel|like and subscribe|"
    r"see you (in the )?next (video|time)|subtitles by|captions? by|transcri(bed|ption) by|"
    r"translated by|copyright|www\.|http|to be continued|we.?ll be right back"
)


def _load_blocklist(path: str = "data/hallucination_blocklist.txt") -> re.Pattern:
    try:
        with open(path, encoding="utf-8") as f:
            alts = [ln.strip() for ln in f if ln.strip() and not ln.startswith("#")]
    except OSError:
        alts = []
    return re.compile("|".join(alts) if alts else _BLOCKLIST_PATTERN_FALLBACK, re.I)


BLOCKLIST = _load_blocklist()


def is_repetition(text: str) -> bool:
    """True if the card is dominated by a repeated word or short n-gram (a within-line loop)."""
    toks = re.findall(r"[a-z0-9']+", text.lower())
    n = len(toks)
    if n < REPEAT_MIN_TOKENS:
        return False
    if Counter(toks).most_common(1)[0][1] / n >= REPEAT_COVERAGE:  # one word dominates
        return True
    for k in (3, 2):  # a 2-3-gram loops
        grams = [tuple(toks[i : i + k]) for i in range(n - k + 1)]
        top = Counter(grams).most_common(1)[0][1]
        if top >= 3 and top * k / n >= REPEAT_COVERAGE:
            return True
    return False


def _tick(rec, rule: str, activated: bool) -> None:
    """Record that ``rule`` was EVALUATED, and separately whether it FIRED.

    `evaluated > 0` with `activated == 0` across a season is the dead-rule signal this
    codebase did not have: `music` sat inert through 353,879 cards and every episode still
    reported success, because zero activation is not an error. `rec` is optional so tools/
    and tests can call these bare.

    Short-circuiting is deliberate and meaningful: a rule that returns early leaves the
    later rules UN-evaluated, and the counters should say so rather than implying they ran
    and declined."""
    if rec is None:
        return
    rec.count(f"rule_{rule}_evaluated")
    # ALWAYS create the activated counter, incrementing by 0 when it did not fire. A missing
    # key is indistinguishable from "never reached", which is the exact ambiguity this
    # function exists to remove -- an absent counter would rebuild the invisibility one
    # level down.
    rec.count(f"rule_{rule}_activated", 1 if activated else 0)


# A card of at most this many words whose SOURCE window is longer than reflow.MAX_DUR
# carries a word timestamp whisper got wrong. Scoped deliberately: a long span across
# several words is ordinary dialogue.
BAD_WINDOW_MAX_WORDS = 2


def bad_source_window(card: dict, rec=None) -> bool:
    """True when this card's ``source_*`` window is a whisper timestamp already proven
    implausible -- a one- or two-word card whose source span exceeds reflow.MAX_DUR.

    Measured in the VAD hang-trim investigation: single function words pinned at the 7s
    ceiling ('disobeys', 'it'), and 20 of 401 gated cards carrying MORE word
    probabilities than they have words, because a 7-second window swallows the
    neighbours'. The window is not merely a display problem: two stages select evidence
    with it, and both were trusting a value known to be wrong.

    Returns False when either ``source_*`` key is ABSENT rather than defaulting to the
    display window. The VAD design records two of its own measurements invalidated by
    exactly that -- a ``.get(..., card["start"])`` fallback guaranteeing the answer it
    was asked to test. No window means no evidence that the window is bad.

    This is observability, not recovery: the counters are the point. A caller that finds
    a bad window should use NOTHING, not a substitute."""
    ss, se = card.get("source_start"), card.get("source_end")
    hit = (
        ss is not None
        and se is not None
        and len(card.get("text", "").split()) <= BAD_WINDOW_MAX_WORDS
        and (se - ss) > reflow.MAX_DUR
    )
    _tick(rec, "source_window", hit)
    return hit


# Hiragana, katakana, CJK ideographs (plus ext-A) and halfwidth katakana. NOT a confidence
# threshold: the dub track is English BY CONSTRUCTION -- whisper is transcribing an English
# dub -- so a card carrying Japanese script is not a low-confidence English line, it is
# whisper falling back to the Japanese it heard under a song it could not transcribe.
# A dub says a Japanese NAME in romaji, never in kana, so this does not collide with real
# dialogue.
CJK = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uff66-\uff9d]")


def has_cjk(text: str) -> bool:
    """Japanese script in a line that is supposed to be English."""
    return bool(CJK.search(text or ""))


# Strict gates for recovered skipped-window slices only (#441). They are deliberately not
# part of drop_reason / the normal card gate: the normal path's gates stay conservative.
FOREIGN_SCRIPT = re.compile(
    r"[\u0370-\u03ff\u0400-\u04ff\u0590-\u05ff\u0600-\u06ff\u0900-\u097f\u0e00-\u0e7f\uac00-\ud7af\u1100-\u11ff]"
)


def has_foreign_script(text: str) -> bool:
    """Non-Latin script (outside CJK, which has_cjk covers) in a line meant to be English."""
    return bool(FOREIGN_SCRIPT.search(text or ""))


CREDIT_TEXT = re.compile(
    r"\b(?:subtitle[sd]?|subtitled|subs?|captions?|transcri(?:bed|ption)|translated|translation|synced|encoded|ripped|corrected)\s+by\b"
    r"|\btekst(?:ing|er|et)\s+(?:av|af)\b"
    r"|\bundertekst(?:er)?\b|\bundertit(?:el|lar)\b|\buntertitel(?:n)?\b"
    r"|\bsous-titres?\b|\bsubt[ií]tulos?\b|\bsottotitoli\b|\bondertiteling\b"
    r"|\blegendas?\s+(?:por|de)\b|\bsubtitrare\b|\bnapisy\s+(?:polskie\s+)?(?:by|przez)\b",
    re.I,
)


def is_credit_line(text: str) -> bool:
    """Subtitle-credit boilerplate in English or another language."""
    return bool(CREDIT_TEXT.search(text or ""))


_REPEAT_FILLER_WORDS = frozenset(
    {
        "ah",
        "eh",
        "ha",
        "huh",
        "oh",
        "uh",
        "um",
        "hm",
        "hmm",
        "ugh",
        "yeah",
        "yea",
        "yes",
        "no",
        "hey",
        "whoa",
        "woah",
        "yay",
        "please",
        "stop",
        "wait",
        "ok",
        "okay",
        "go",
        "come",
    }
)


def is_repeated_filler(text: str) -> bool:
    """A line made only of one interjection repeated (for example yes, yes, yes)."""
    toks = re.findall(r"[a-z0-9']+", (text or "").lower())
    return len(toks) >= 2 and len(set(toks)) == 1 and toks[0] in _REPEAT_FILLER_WORDS


def _show_title_forms(show_name: str) -> set[str]:
    base = re.sub(r"\s*\{[^}]*\}", "", show_name or "")
    base = re.sub(r"\s*\(\d{4}\)", "", base)
    return {form for form in (_norm(show_name), _norm(base)) if len(form) >= 4}


def is_show_title_line(text: str, show_name: str | None) -> bool:
    """True when a recovered line is the current show's title (a theme-song title card)."""
    if not show_name:
        return False
    forms = _show_title_forms(show_name)
    if not forms:
        return False
    norm = _norm(text)
    if not norm:
        return False
    candidates = {norm}
    stripped = re.sub(r"^(?:this\s+is|it'?s|welcome\s+to)\s+", "", norm).strip()
    stripped = re.sub(r"\s+(?:theme(?:\s+song)?|opening|intro|ending)\s*$", "", stripped).strip()
    if stripped:
        candidates.add(stripped)
    return any(form in candidates or re.sub(r"^the\s+", "", form) in candidates for form in forms)


def drop_reason(card: dict, rec=None) -> str | None:
    """'blocklist' | 'cjk_in_english_dub' | 'repetition' | None — near-certain garbage only.
    The nsp-gated 'music' rule was deleted 2026-08-24 -- see ADR 0002.

    ADR 0002's warning is about re-adding a TUNED THRESHOLD from intuition, and it stands.
    `cjk_in_english_dub` is not one: it has no threshold to tune and no precision/recall
    trade-off to get wrong. Either the line contains Japanese script or it does not, and in
    an English dub it should not. Measured 2026-09-02 on MARRIAGETOXIN S01E02, whose release
    captions no song lyrics at all and so cannot be helped by the signs-track song-span
    drop: it removes 10 of the 15 hallucinated OP cards and touches no dialogue."""
    text = card.get("text", "")
    hit = bool(BLOCKLIST.search(text))
    _tick(rec, "blocklist", hit)
    if hit:
        return "blocklist"
    hit = has_cjk(text)
    _tick(rec, "cjk_in_english_dub", hit)
    if hit:
        return "cjk_in_english_dub"
    hit = is_repetition(text)
    _tick(rec, "repetition", hit)
    if hit:
        return "repetition"
    return None


def flag_reason(card: dict, rec=None) -> str | None:
    """A weaker single-signal suspicion for a KEPT card ('low_conf' | None). The
    nsp-gated 'maybe_silence' was deleted 2026-08-24 -- see ADR 0002.

    Unknown confidence (``None`` or missing) is not clean and not low-conf: the rule
    does not fire, and the unknown is counted separately rather than silently defaulting
    to 0.0 (which would mark the card clean)."""
    lp = card.get("avg_logprob")
    if lp is None:
        if rec is not None:
            rec.count("rule_low_conf_unknown")
        return None
    hit = lp < LP_FLAG
    _tick(rec, "low_conf", hit)
    if hit:
        return "low_conf"
    return None


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def collapse_runs(cards: list[dict]) -> list[dict]:
    """Collapse runs of >= RUN_COLLAPSE near-identical consecutive cards into one (first
    start, last end). Shorter repeats are left untouched."""
    out: list[dict] = []
    i = 0
    while i < len(cards):
        j = i + 1
        key = _norm(cards[i]["text"])
        while j < len(cards) and _norm(cards[j]["text"]) == key and cards[j]["start"] - cards[j - 1]["end"] <= COLLAPSE_MAX_GAP:
            j += 1
        run = cards[i:j]
        if len(run) >= RUN_COLLAPSE:
            merged = dict(run[0])
            merged["end"] = run[-1]["end"]
            out.append(merged)
        else:
            out.extend(run)
        i = j
    return out


def repeat_loops(cards: list[dict], known=()) -> tuple[set[int], dict[int, str]]:
    """Find a word whisper looped across many short cards ('Xanamon!' x15 in 18 s). Reflow
    leaves these as one- and two-word cards that neither collapse_runs (needs identical cards)
    nor is_repetition (needs >= REPEAT_MIN_TOKENS per card) can see.

    A loop is a maximal run of consecutive cards that each hold only one token T (repeated any
    number of times, case and punctuation ignored), with >= LOOP_MIN_CARDS cards and
    >= LOOP_MIN_TOKENS tokens. T in ``known`` (the glossary's names and phrases, matched per
    token) is real and never a loop. Returns (indices to drop, {index: text}) where the second
    is the card just before a loop whose TRAILING words are T: its real words stay and the loop
    words are cut. Nothing else is touched."""
    names = {t for k in known for t in re.findall(r"[a-z0-9']+", str(k).lower())}
    toks = [re.findall(r"[a-z0-9']+", c.get("text", "").lower()) for c in cards]
    drops: set[int] = set()
    trims: dict[int, str] = {}
    i = 0
    while i < len(cards):
        word = toks[i][0] if toks[i] and len(set(toks[i])) == 1 else None
        j = i + 1
        while word and j < len(cards) and toks[j] and set(toks[j]) == {word}:
            j += 1
        if word and word not in names and j - i >= LOOP_MIN_CARDS and sum(len(t) for t in toks[i:j]) >= LOOP_MIN_TOKENS:
            drops.update(range(i, j))
            if i and toks[i - 1] and toks[i - 1][-1] == word:
                text = cards[i - 1]["text"]
                cut = re.sub(rf"(?:[\W_]*\b{re.escape(word)}\b)+[\W_]*$", "", text, flags=re.I)
                if cut != text and re.search(r"[a-z0-9]", cut, re.I):
                    # the sentence's own final mark went with the loop words; keep what preceded them
                    trims[i - 1] = _restore_end(text, cut)
        i = j
    return drops, trims


def _restore_end(text: str, cut: str) -> str:
    """Re-attach the terminal punctuation that closed the last real word ('Let's go! Xanamon!' -> 'Let's go!')."""
    tail = text[len(cut) :]
    m = re.match(r"[^\w\s]+", tail)
    return cut + (m.group(0) if m else "")
