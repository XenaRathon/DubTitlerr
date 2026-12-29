#!/usr/bin/env python3
"""DECISION STORE — a human's verdict on a repaired line, made durable and shippable.

`repair.accept_repair` states the acceptance bar in its own docstring and then says
plainly that nothing below it enforces that. It is measured, not feared: `factory ->
needle` and `VIVRA card -> Vivi card` both pass every mechanical gate, and so does
dropping a word from `the flame flame fruit`. The enforcement is a person reading the
lines. This module is where that person's answer goes.

Keyed on the normalised ``(orig, proposed)`` TEXT PAIR, never on episode or card index.
Position does not survive a ``TEXT_VERSION`` bump and means nothing in another library;
the text does. Measured in `REVIEW-2026-08-27-unanchored-repair-45-lines.md`: `"Roger's
treasure belongs to me"` occurs in E01, E02 AND E03 with an identical fix, so one verdict
settles all three.

Sibling in role to the per-show glossary — same show-keyed naming, same intent to be
committed to git so the next person does not relitigate a call that has already been made.

Env:
  DECISIONS_DIR   default /config/decisions  (per-show store, sibling in role to
                  GLOSSARY_DIR -- a mount, so a `git pull` on the host is what makes it
                  current)
"""

import contextlib
import fcntl
import hashlib
import json
import os
import sys
import tempfile
import time
import unicodedata

from common import SIDECAR_MODE

# The four show-wide text-pair outcomes plus `remove`, which is an episode-and-line-scoped
# removal verdict stored separately so it never applies to the same text elsewhere.
# `force` admits a repair accept_repair refused; it overrides the judgement gates, and
# since #309 a human's `correct`/`force` wording may exceed MAX_CPS (it has to say what the
# audio says). Card timing, line length, line count and card characters still apply, and
# `accept` still satisfies the whole card profile.
VERDICTS = ("accept", "reject", "correct", "force", "remove")
REMOVE_VERDICT = "remove"
REMOVE_REASONS = ("lyrics", "unintelligible", "not_speech")
# A removal targets the exact line it was made on: normalised text and start within this
# window, and only when that picks exactly one card. Anything else deletes nothing and is
# surfaced as unmatched so the reviewer decides again instead of the code guessing.
REMOVAL_START_TOLERANCE = 0.25

DECISIONS_DIR = os.environ.get("DECISIONS_DIR", "/config/decisions")
GLOSSARY_DIR = os.environ.get("GLOSSARY_DIR", "/config/glossaries")
STORE_VERSION = 1


class StoreError(Exception):
    """The decision store exists but cannot be read as a store; write paths refuse to save over it."""


def key(text: str) -> str:
    """The match key for one side of a decision pair.

    Case and runs of whitespace are folded away: the same line re-transcribed can differ
    in both without being a different line.

    PUNCTUATION IS KEPT, deliberately. Restoring punctuation is the bulk of what this
    repair stage does, so punctuation is part of a line's identity rather than noise on
    top of it. `CP-0.` and `CP?` are a real ASR/proposal pair from the 2026-08-27 review
    -- the owner rejected that repair, and folding punctuation would let the rejection
    match the very text it was rejecting in favour of.

    The ONE punctuation exception is the apostrophe. U+2019 and U+0027 are two renderings
    of one character, not two characters: Whisper and the repair LLM each emit either, and
    English dub dialogue is mostly contractions, so this is not an edge case but most
    lines. `glossary_acquire.reduce_form` folds both for the same reason (_REDUCE_RE,
    glossary_acquire.py:33) and records the trap that comes with it -- the curly glyph
    "gets silently normalised to U+0027 by editors in this toolchain", so it is written
    here as chr(0x2019) rather than literally, or the fold would quietly stop working and
    still read correctly in review."""
    return " ".join((text or "").replace(chr(0x2019), chr(0x27)).lower().split())


def is_blank(text) -> bool:
    """Whether ``text`` shows nothing on a card: empty, whitespace, or only invisible characters. Zero-width and other format
    characters (Unicode category Cf: U+200B-D, U+2060, U+FEFF, soft hyphen, direction marks), spaces (Z*) and controls (Cc)
    all count, so a "correction" made of them is no correction. Punctuation does not: "?!" is a card."""
    return not any(unicodedata.category(ch)[0] not in ("C", "Z") for ch in (text or ""))


def _optional_number(value):
    """A finite float for an optional line marker, else None. Never raises on client data."""
    if value is None or value == "" or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if number == number and number not in (float("inf"), float("-inf")) else None


def _episode_tail(episode) -> tuple:
    """The season/episode suffix that identifies an episode inside one show's store.

    Two seasons routinely share an episode filename (`Episode 01`), so a bare basename is
    NOT an episode identity; the season directory is part of it. A moved library root still
    matches because only the last two components are compared when present. Single-component
    test stems compare as themselves."""
    raw = str(episode or "").replace("\\", "/").rstrip("/")
    parts = [part for part in raw.split("/") if part not in ("", ".")]
    if not parts:
        return ()
    return tuple(parts[-2:]) if len(parts) >= 2 else (parts[0],)


def _same_episode(left, right) -> bool:
    """Whether two episode identities name one episode in the same season."""
    a, b = _episode_tail(left), _episode_tail(right)
    return bool(a) and a == b


def card_identity(episode, text, start, end):
    """The ONE identity of a card: episode, normalised text, start and end.

    Every part is required: no optional end, no partial identity. Times are compared at
    SRT's millisecond resolution. Returns None when any part is missing or unusable so a
    caller can fail closed instead of matching a wider card than the one named.

    INVARIANT: cards in one episode never share a start. ``reflow.time_cards()`` keeps card
    starts strictly ordered and at least ``reflow.MIN_GAP`` apart (pinned by
    tests/test_reflow_properties.py::test_whole_list_invariants and the tail test), and
    ``card_split.find_legal_split()`` puts the second half at ``mid + reflow.MIN_GAP``
    (pinned by tests/test_card_split.py::test_find_legal_split_places_min_gap_between_the_two_halves).
    So within one episode the start identifies the occurrence; ``end`` is carried to notice
    a card whose window changed, and a conf.json whose cards share a start is malformed and
    must be refused by its loader (see :func:`card_start_problem`).
    """
    ep = _episode_tail(episode)
    o = key(text)
    s = _optional_number(start)
    e = _optional_number(end)
    if not ep or not o or s is None or e is None:
        return None
    return (ep, o, int(round(s * 1000)), int(round(e * 1000)))


def same_card(episode, text, start, end, other_episode, other_text, other_start, other_end) -> bool:
    """Whether two cards, each named by ``(episode, text, start, end)``, are the same card.

    The one shared same-card comparison every card-scoped reader uses (rulings, removals,
    restores, queue timing and the stale-change list). Both sides go through
    :func:`card_identity`; a missing field fails closed instead of widening the match."""
    left = card_identity(episode, text, start, end)
    return left is not None and left == card_identity(other_episode, other_text, other_start, other_end)


def card_start_problem(cards) -> str | None:
    """Why ``cards`` breaks the one-card-one-start invariant, or None when it holds."""
    if not isinstance(cards, list):
        return "cards is not a list"
    seen: dict[int, int] = {}
    for index, card in enumerate(cards):
        if not isinstance(card, dict):
            continue
        start = _optional_number(card.get("start"))
        if start is None:
            continue
        slot = int(round(start * 1000))
        if slot in seen:
            return f"conf cards {seen[slot]} and {index} share start {start:g}s; cards in one episode must have unique starts"
        seen[slot] = index
    return None


def card_source_times(card: dict) -> tuple:
    """``(source_start, source_end)`` with an explicit null/omitted field falling back to
    the display timing, the same normalisation plan_lines() uses."""
    if not isinstance(card, dict):
        return (None, None)
    source_start = _optional_number(card.get("source_start"))
    source_end = _optional_number(card.get("source_end"))
    start = _optional_number(card.get("start"))
    end = _optional_number(card.get("end"))
    return (start if source_start is None else source_start, end if source_end is None else source_end)


def removal_line_matches(entry: dict, line_start) -> bool:
    """Whether a stored removal's line marker matches a requested line start.

    Both sides must carry a finite time: a lineless audit entry must not be accepted as proof
    that a timed removal was stored, and a removal without stored timing must not be applied
    to an arbitrary card."""
    old = _optional_number(entry.get("line_start")) if isinstance(entry, dict) else None
    new = _optional_number(line_start)
    return old is not None and new is not None and abs(old - new) <= 0.001


def removal_matches_card(removal: dict, text: str, start=None, end=None) -> bool:
    """Whether a removal audit entry targets this exact card occurrence.

    Card-scoped removals use the shared card identity (episode, text, start, end); legacy
    removals keep their tolerant start/end match so older stores keep working."""
    if not isinstance(removal, dict) or removal.get("orig") != key(text):
        return False
    if removal.get("card_scoped") is True:
        return same_card(
            removal.get("episode"),
            removal.get("orig", ""),
            removal.get("line_start"),
            removal.get("line_end"),
            removal.get("episode"),
            text,
            start,
            end,
        )
    old_start = _optional_number(removal.get("line_start"))
    new_start = _optional_number(start)
    if old_start is None or new_start is None or abs(old_start - new_start) > 0.001:
        return False
    old_end = _optional_number(removal.get("line_end"))
    if old_end is not None:
        new_end = _optional_number(end)
        if new_end is None or abs(old_end - new_end) > 0.001:
            return False
    return True


def _tolerant_removal_text(text) -> str:
    """Punctuation-insensitive key used only for matching a stored removal to a card.

    Punctuation restoration and reflow can change ``.`/``!``/quotes or curly apostrophes without
    changing the words. Different words stay different: this key never drops letters/digits."""
    folded = key(text)
    out = []
    for ch in folded:
        if ch == "'":
            continue
        if unicodedata.category(ch).startswith("P"):
            out.append(" ")
        else:
            out.append(ch)
    return " ".join("".join(out).split())


def _removal_candidates(removal: dict, cards: list) -> list:
    """Card indices whose text and timing name this exact removal.

    A removal recorded from Show all lines carries ``card_scoped: True`` and is matched by
    :func:`card_identity` (episode, text, start AND end). Earlier/queue removals keep their
    original 0.25 s start tolerance so a reflow shift still finds its line; punctuation and
    apostrophe differences stay tolerated for them."""
    old_start = _optional_number(removal.get("line_start"))
    old_end = _optional_number(removal.get("line_end"))
    orig = _tolerant_removal_text(removal.get("orig", ""))
    if old_start is None or not orig:
        return []
    card_scoped = removal.get("card_scoped") is True
    if card_scoped and card_identity(removal.get("episode"), removal.get("orig", ""), old_start, old_end) is None:
        return []
    out = []
    for ci, card in enumerate(cards):
        if not isinstance(card, dict):
            continue
        if card_scoped:
            if not same_card(
                removal.get("episode"),
                removal.get("orig", ""),
                old_start,
                old_end,
                removal.get("episode"),
                card.get("text", ""),
                card.get("start"),
                card.get("end"),
            ):
                continue
            out.append(ci)
            continue
        if _tolerant_removal_text(card.get("text", "")) != orig:
            continue
        start = _optional_number(card.get("start"))
        if start is None:
            continue
        if abs(old_start - start) > REMOVAL_START_TOLERANCE:
            continue
        out.append(ci)
    return out


def match_removals_to_cards(removals: list, cards: list) -> tuple[set, list]:
    """Resolve this episode's removals to card indices. Returns ``(removed_indices, unmatched)``.

    A removal applies only to its own line: normalised text equal and its card timing equal
    (exact start+end for a Show-all-lines ``card_scoped`` removal, legacy start within
    ``REMOVAL_START_TOLERANCE`` 0.25 s otherwise), and exactly one card must satisfy both. No
    unique match (zero cards, or two candidates) deletes nothing and returns the removal in
    ``unmatched`` so callers surface it as needing a decision again. Each card is removed at
    most once; never guess across a shift or a repeated line."""
    removed_cards: set = set()
    unmatched: list = []
    for removal in removals:
        if not isinstance(removal, dict):
            continue
        candidates = _removal_candidates(removal, cards)
        if len(candidates) == 1 and candidates[0] not in removed_cards:
            removed_cards.add(candidates[0])
        else:
            unmatched.append(removal)
    return removed_cards, unmatched


def _same_line(entry: dict, line_start) -> bool:
    """Whether a stored removal and a new one target the same line occurrence."""
    old = _optional_number(entry.get("line_start"))
    new = _optional_number(line_start)
    if old is None or new is None:
        return old is None and new is None
    return abs(old - new) <= 0.001


def record_removal(
    store: dict,
    orig: str,
    proposed: str,
    episode,
    line_start=None,
    line_end=None,
    reason: str = "",
    note: str = "",
    card_scoped: bool = False,
) -> dict:
    """Record a Remove line verdict for ONE episode and line occurrence.

    A removal is deliberately not the show-wide (orig, proposed) pair key: the same sung line
    or repeated sentence in another episode (or another line) must keep its card. It lives in
    its own ``removals`` audit list in the same show store, so older stores and every reader
    of ``decisions`` keep working untouched. The optional reason/note and the line markers
    are the audit trail; replacing the same episode + line + pair updates the entry rather
    than appending a second verdict."""
    o, p = key(orig), key(proposed)
    ep = str(episode or "").strip()
    reason = str(reason or "").strip()
    if not o or not ep or (reason and reason not in REMOVE_REASONS):
        return store
    ls, le = _optional_number(line_start), _optional_number(line_end)
    if card_scoped and (ls is None or le is None):
        return store
    _clear_restores(store, o, p, ep, ls, le)
    _clear_card_rulings(store, o, ep, ls, le)
    entry = {"orig": o, "proposed": p, "verdict": REMOVE_VERDICT, "run": "review", "at": time.time(), "episode": ep}
    if isinstance(orig, str) and orig.strip():
        entry["orig_text"] = orig
    if card_scoped:
        entry["card_scoped"] = True
    if ls is not None:
        entry["line_start"] = ls
    if le is not None:
        entry["line_end"] = le
    if reason:
        entry["reason"] = str(reason)
    if note:
        entry["note"] = str(note)
    entries = store.setdefault("removals", [])
    for i, e in enumerate(entries):
        if not (
            isinstance(e, dict)
            and e.get("orig") == o
            and e.get("proposed") == p
            and e.get("verdict") == REMOVE_VERDICT
            and _same_episode(e.get("episode", ""), ep)
        ):
            continue
        if ls is not None and le is not None:
            same = same_card(e.get("episode"), e.get("orig"), e.get("line_start"), e.get("line_end"), ep, o, ls, le)
        else:
            same = _same_line(e, ls) and _optional_number(e.get("line_end")) is None and le is None
        if same:
            entries[i] = entry
            return store
    entries.append(entry)
    return store


def removals_for(store: dict, episode) -> list:
    """Every Remove line verdict recorded for this episode, oldest first."""
    return [
        e
        for e in store.get("removals", [])
        if isinstance(e, dict) and e.get("verdict") == REMOVE_VERDICT and _same_episode(e.get("episode", ""), episode)
    ]


def removal_id(removal: dict) -> str:
    """A stable handle for one stored removal: its card identity plus its pair.

    Not a list position: a removal list changes as verdicts are added and replaced, and a
    stale page must name the same removal or be refused. The fields are the ones
    :func:`record_removal` replaces on, so editing the reason or note keeps the identity."""
    if not isinstance(removal, dict):
        return ""
    ident = card_identity(removal.get("episode", ""), removal.get("orig", ""), removal.get("line_start"), removal.get("line_end"))
    if ident is None:
        ls = _optional_number(removal.get("line_start"))
        le = _optional_number(removal.get("line_end"))
        payload = [
            list(_episode_tail(removal.get("episode", ""))),
            removal.get("orig", ""),
            removal.get("proposed", ""),
            None if ls is None else round(ls, 6) + 0.0,
            None if le is None else round(le, 6) + 0.0,
        ]
    else:
        payload = [list(ident[0]), ident[1], ident[2], ident[3], removal.get("proposed", "")]
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False).encode()).hexdigest()[:24]


def restores_for(store: dict, episode) -> list:
    """Pending restores recorded for this episode, oldest first."""
    return [e for e in store.get("restores", []) if isinstance(e, dict) and _same_episode(e.get("episode", ""), episode)]


def restore_removal(store: dict, episode, removal_id_value) -> dict | None:
    """Restore the one removal named by ``removal_id_value`` for ``episode``.

    Removes that entry from ``removals`` and records a pending restore, so the next apply
    knows to put the line back (an apply writes nothing when no card counts as changed).
    Adds NO entry to ``decisions``: the user chose no text verdict. Returns the removed
    entry, or None when no active removal of this episode has that id (stale, repeated, or
    another episode's removal) -- in which case the store is left untouched."""
    if not isinstance(removal_id_value, str) or not removal_id_value:
        return None
    entries = store.get("removals")
    if not entries:
        return None
    found = None
    for i, e in enumerate(entries):
        if not isinstance(e, dict) or e.get("verdict") != REMOVE_VERDICT:
            continue
        if not _same_episode(e.get("episode", ""), episode):
            continue
        if removal_id(e) == removal_id_value:
            found = i
            break
    if found is None:
        return None
    entry = entries.pop(found)
    if not entries:
        store.pop("removals", None)
    if _optional_number(entry.get("line_start")) is not None:
        pending = {
            "orig": entry.get("orig", ""),
            "proposed": entry.get("proposed", ""),
            "episode": str(entry.get("episode") or episode).strip(),
            "line_start": entry.get("line_start"),
            "line_end": entry.get("line_end"),
            "card_scoped": True if entry.get("card_scoped") is True else None,
            "removal_id": removal_id_value,
            "restored_at": time.time(),
        }
        if isinstance(entry.get("orig_text"), str) and entry.get("orig_text").strip():
            pending["orig_text"] = entry["orig_text"]
        pending = {k: v for k, v in pending.items() if v is not None}
        store.setdefault("restores", []).append(pending)
    return entry


def consume_restores(store: dict, removal_ids) -> int:
    """Drop the pending restores with these ids after a successful apply. Returns how many."""
    entries = store.get("restores")
    if not entries:
        return 0
    wanted = {rid for rid in (removal_ids or []) if isinstance(rid, str) and rid}
    if not wanted:
        return 0
    keep = [e for e in entries if (e.get("removal_id") or removal_id(e)) not in wanted]
    dropped = len(entries) - len(keep)
    if keep:
        store["restores"] = keep
    else:
        store.pop("restores", None)
    return dropped


def stale_change_id(kind: str, entry: dict) -> str:
    """Stable id for one stale saved change (correction, removal or restore).

    Hashes its kind and stored fields, never a list position, so a stale row on the page
    names the same entry after reloads and store rewrites."""
    if not isinstance(entry, dict):
        return ""
    if kind == "removal":
        return removal_id(entry)
    payload = [
        str(kind),
        list(_episode_tail(entry.get("episode", ""))),
        str(entry.get("orig", "")),
        str(entry.get("proposed", "")),
        str(entry.get("verdict", "")),
        str(entry.get("text", "")),
        _optional_number(entry.get("line_start")),
        _optional_number(entry.get("line_end")),
        str(entry.get("reason", "")),
        str(entry.get("note", "")),
        str(entry.get("removal_id", "")),
    ]
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False).encode()).hexdigest()[:24]


def drop_stale_change(store: dict, episode, stale_id_value) -> str | None:
    """Remove one stale saved change named by ``stale_id_value`` from this episode.

    Returns its kind (``correction``, ``removal`` or ``restore``) or None when no stored
    entry of this episode has that id. The caller decides staleness (against the current
    cards); this only edits the named entry and makes no other change."""
    if not isinstance(stale_id_value, str) or not stale_id_value or not isinstance(store, dict):
        return None
    for kind, list_name in (("correction", "card_rulings"), ("removal", "removals"), ("restore", "restores")):
        entries = store.get(list_name)
        if not isinstance(entries, list):
            continue
        for index, entry in enumerate(entries):
            if not isinstance(entry, dict):
                continue
            if not _same_episode(entry.get("episode", ""), episode):
                continue
            if stale_change_id(kind, entry) != stale_id_value:
                continue
            entries.pop(index)
            if not entries:
                store.pop(list_name, None)
            return kind
    return None


def _same_occurrence(entry: dict, episode, orig, line_start, line_end=None) -> bool:
    """Whether a stored entry names this occurrence.

    Card-scoped entries use the shared four-part :func:`same_card` and fail closed when the
    caller supplies no end (a missing end must never match by start alone). Legacy entries
    keep their start-only match when either end is absent."""
    if not isinstance(entry, dict):
        return False
    stored_end = _optional_number(entry.get("line_end"))
    if entry.get("card_scoped") is True or (stored_end is not None and line_end is not None):
        return same_card(
            entry.get("episode"),
            entry.get("orig"),
            entry.get("line_start"),
            stored_end,
            episode,
            orig,
            line_start,
            line_end,
        )
    return _same_line(entry, line_start)


def _clear_restores(store: dict, o: str, p: str, episode=None, line_start=None, line_end=None) -> None:
    """A new verdict on this scope cancels any pending restore of the same line pair."""
    entries = store.get("restores")
    if not entries or not episode:
        return
    line = _optional_number(line_start)
    if line_start is not None and line is None:
        return
    keep = []
    for e in entries:
        same = isinstance(e, dict) and e.get("orig") == o and e.get("proposed") == p
        if same and _same_episode(e.get("episode", ""), episode):
            if line_start is None or _same_occurrence(e, episode, o, line, line_end):
                continue
        keep.append(e)
    if keep:
        store["restores"] = keep
    else:
        store.pop("restores", None)


def _clear_removals(store: dict, o: str, p: str, episode=None, line_start=None, line_end=None) -> None:
    """A later verdict for the same pair replaces an earlier removal ONLY when it names an
    explicit, matching episode (and, when given, the same line occurrence).

    A show-wide or episode-less verdict (Shared lines, legacy record() call) is not an
    episode decision and must never wipe some episode's removal. An episode verdict without
    a line marker restores all occurrences of that pair in that episode; a timed verdict
    restores only the matching line."""
    entries = store.get("removals")
    if not entries or not episode:
        return
    line = _optional_number(line_start)
    if line_start is not None and line is None:
        return
    keep = []
    for e in entries:
        same = isinstance(e, dict) and e.get("orig") == o and e.get("proposed") == p
        if same and _same_episode(e.get("episode", ""), episode):
            if line_start is None or _same_occurrence(e, episode, o, line, line_end):
                continue
        keep.append(e)
    if keep:
        store["removals"] = keep
    else:
        store.pop("removals", None)


def _clear_card_rulings(store: dict, o: str, episode=None, line_start=None, line_end=None) -> None:
    """A removal on a card supersedes any card-scoped correction on that same card.

    Card-scoped rulings match by the shared four-part card identity, so a removal with no
    end (or another card) leaves them untouched; a show-wide removal never runs this."""
    entries = store.get("card_rulings")
    if not entries or not episode:
        return
    ls = _optional_number(line_start)
    le = _optional_number(line_end)
    if ls is None or le is None:
        return
    keep = []
    for e in entries:
        same = (
            isinstance(e, dict)
            and e.get("orig") == o
            and same_card(
                e.get("episode"),
                e.get("orig"),
                e.get("line_start"),
                e.get("line_end"),
                episode,
                o,
                ls,
                le,
            )
        )
        if not same:
            keep.append(e)
    if keep:
        store["card_rulings"] = keep
    else:
        store.pop("card_rulings", None)


def _same_record_scope(entry: dict, episode, line_start) -> bool:
    """Whether a stored text-pair entry belongs to the same episode + line occurrence.

    Legacy show-wide entries carry neither field and replace one another as before; a new
    entry with an episode (and line_start) is a separate ruling and never overwrites another
    episode's entry for the same text pair."""
    ep = str(episode or "").strip()
    stored_ep = str(entry.get("episode") or "").strip() if isinstance(entry, dict) else ""
    if stored_ep or ep:
        if not stored_ep or not ep or not _same_episode(stored_ep, ep):
            return False
    return _same_line(entry, line_start) if isinstance(entry, dict) else False


def _card_ruling_hits(store: dict, orig: str, episode, line_start=None, line_end=None) -> list:
    """Every ``card_rulings`` entry for this original text on this exact card."""
    o = key(orig)
    if not o or episode is None or _optional_number(line_start) is None:
        return []
    return [
        e
        for e in store.get("card_rulings", [])
        if isinstance(e, dict)
        and e.get("orig") == o
        and same_card(
            e.get("episode"),
            e.get("orig"),
            e.get("line_start"),
            e.get("line_end"),
            episode,
            orig,
            line_start,
            line_end,
        )
    ]


def record(
    store: dict,
    orig: str,
    proposed: str,
    verdict: str,
    text: str = "",
    note: str = "",
    promoted=None,
    *,
    reason: str = "",
    episode="",
    line_start=None,
    line_end=None,
    clear_removals=True,
    card_scoped: bool = False,
) -> dict:
    """Append one human verdict. Returns the SAME store, mutated -- callers hold it and
    hand it to save().

    ``verdict == "remove"`` is delegated to :func:`record_removal`, which requires an
    episode and stores in the separate ``removals`` audit list; it never becomes a show-wide
    text pair. ``card_scoped=True`` records one card's verdict in the separate
    ``card_rulings`` list, keyed by episode + card timing + text pair, so show-wide readers
    of ``decisions`` never see it; it requires an episode and a line_start. A normal verdict
    clears matching removals only when it carries an explicit matching episode (and line
    marker when given), so a show-wide shared verdict leaves episode removals alone;
    replacing a removal in its episode restores the line. A text-pair verdict records its
    ``episode`` and ``line_start`` when supplied and replaces only an entry with the same
    pair AND scope (so two episodes can rule differently on the same pair);
    ``clear_removals=False`` keeps an active removal intact for a caller that still stores
    the episode scope.

    Two verdicts are refused or rewritten here rather than downstream, so that lookup has
    exactly one spelling per outcome:

    * an EMPTY side of the pair is dropped. It normalises to "" and would then match every
      card the LLM returned nothing for -- a key that broad is worse than no key.
    * a `correct` whose text restores the original IS a rejection. A reviewer reaches it by
      choosing `correct` and typing the original back, which is the same decision by a
      different route; stored as-is, the [S-4] consult would have to handle two spellings
      of one outcome, and one of them would look like a repair.
    * a `correct` with no usable text is dropped. The consult reads `d["text"]` for that
      verdict, so a missing key raises mid-episode -- against this project's never-fail-an
      -episode contract -- and a whitespace-only one renders a blank card, which is worse
      than the repair it replaced.
    * a verdict outside VERDICTS is dropped. Stored verbatim, a typo matches no branch the
      consult tests, so the line falls through to accept_repair as though it were never
      reviewed while the store claims that it was."""
    if verdict == REMOVE_VERDICT:
        return record_removal(
            store,
            orig,
            proposed,
            episode,
            line_start=line_start,
            line_end=line_end,
            reason=reason,
            note=note,
            card_scoped=card_scoped,
        )
    o, p = key(orig), key(proposed)
    if not o or not p:
        return store
    if verdict == "correct" and key(text) == o:
        verdict, text = "reject", ""
    if verdict == "correct" and is_blank(text):
        return store
    if verdict not in VERDICTS:
        return store
    # `at` is what lets a sweep tell a verdict that has NOT shipped from one that has.
    # A verdict recorded after an episode's last mux never reaches the video on its own:
    # mux.py treats the .dubtitles.done stamp as its only skip guard and nothing re-opens
    # the episode (measured 2026-08-29 -- 11 of 20 One Pace corrections were still absent
    # from the shipped track). Without a time on the entry, a sweep can only ask "has this
    # line ever been ruled on", which is true forever, so it would re-open every eligible
    # episode on every pass. Epoch float, the unit common.write_stamp records `mtime` in,
    # so the comparison against a stamp is a subtraction rather than a parse.
    # Entries written before 2026-08-29 have no `at`; lookup() and for_orig() never read
    # it, so those verdicts keep applying exactly as before.
    # `force` and `accept` keep the wording they endorsed, VERBATIM. Both key sides are
    # case- and whitespace-folded by `key()`, so `proposed` is a match key and not something
    # that can ever be shown or shipped -- rendering it would lowercase the line. `correct`
    # already stores the human's own text here for exactly this reason.
    #
    # `force` needs it to be SHIPPABLE: `repair.apply_human_text` answers on a card the
    # repair stage SKIPPED, where no proposal survives to un-fold it from (measured
    # 2026-09-02 -- MARRIAGETOXIN S01E10's forced verdicts were unrescuable without it).
    # `accept` needs it to be SHOWABLE: when a model change orphans an approval, the review
    # queue has to tell the reviewer what they had approved, and the folded key is not that.
    # Storing it does not make `accept` rescuable -- `forced_text` filters on the verdict,
    # not on the presence of `text`.
    if verdict in ("force", "accept") and not (text or "").strip():
        text = proposed
    ep = str(episode or "").strip()
    ls = _optional_number(line_start)
    le = _optional_number(line_end)
    if card_scoped and (not ep or ls is None or le is None):
        return store
    entry = {"orig": o, "proposed": p, "verdict": verdict, "run": "review", "at": time.time()}
    if isinstance(orig, str) and orig.strip():
        entry["orig_text"] = orig
    if text:
        entry["text"] = text  # the human's wording, verbatim and un-normalised
    if note:
        entry["note"] = note
    if promoted:
        entry["promoted"] = promoted
    if ep:
        entry["episode"] = ep
    if ls is not None:
        entry["line_start"] = ls
    if le is not None:
        entry["line_end"] = le
    if card_scoped:
        entries = store.setdefault("card_rulings", [])
        for i, e in enumerate(entries):
            if (
                isinstance(e, dict)
                and e.get("orig") == o
                and e.get("proposed") == p
                and same_card(e.get("episode"), e.get("orig"), e.get("line_start"), e.get("line_end"), ep, orig, ls, le)
            ):
                entries[i] = entry
                if clear_removals:
                    _clear_removals(store, o, p, episode, line_start, line_end)
                    _clear_restores(store, o, p, episode, line_start, line_end)
                return store
        entries.append(entry)
        if clear_removals:
            _clear_removals(store, o, p, episode, line_start, line_end)
            _clear_restores(store, o, p, episode, line_start, line_end)
        return store
    # REPLACE, never append a second verdict for one pair in the same scope, so the store
    # keeps one authoritative entry per scope and a reviewer's changed mind clears the old
    # entry (and its removals) instead of leaving two dated rulings for one scope. The
    # replace key includes episode and line_start when supplied, so the same pair ruled
    # in two episodes stays two entries. This mirrors the I3/C2 invariant in
    # `glossary_acquire.apply_proposals`
    # (glossary_acquire.py:668): every verdict clears what a prior run left for the same
    # key, "exactly the both-states bug this module exists to avoid reintroducing."
    entries = store.setdefault("decisions", [])
    for i, e in enumerate(entries):
        if e.get("orig") == o and e.get("proposed") == p and _same_record_scope(e, ep, ls):
            entries[i] = entry
            if clear_removals:
                _clear_removals(store, o, p, episode, line_start, line_end)
                _clear_restores(store, o, p, episode, line_start, line_end)
            return store
    entries.append(entry)
    if clear_removals:
        _clear_removals(store, o, p, episode, line_start, line_end)
        _clear_restores(store, o, p, episode, line_start, line_end)
    return store


def lookup(store: dict, orig: str, proposed: str):
    """The stored verdict for this exact pair, or None.

    BOTH sides are part of the key. Matching on `orig` alone here would let a rejection of
    one proposal suppress every future proposal for that line -- including the one that
    fixes it. A miss is a no-op for this lookup; a caller with a line-level human ruling
    resolves it through `ruling_for` instead of letting a new proposal through, while a line
    no human ruled on still falls through to `accept_repair`.

    Several scoped entries can name the same pair now that the replace key includes the
    episode and line start. The newest dated ruling wins, matching what origin/main's
    pair-wide replace left behind; an undated entry is older than every dated one, and a
    tie at the newest date goes to the later entry in file order."""
    o, p = key(orig), key(proposed)
    winner = None
    winner_order = None
    for index, e in enumerate(store.get("decisions", [])):
        if not isinstance(e, dict) or e.get("orig") != o or e.get("proposed") != p:
            continue
        when = _optional_number(e.get("at"))
        order = (when is not None, when if when is not None else float("-inf"), index)
        if winner_order is None or order > winner_order:
            winner, winner_order = e, order
    return winner


def lookup_scoped(store: dict, orig: str, proposed: str, episode=None, line_start=None):
    """The stored verdict for this exact pair AND episode/line scope (for write verification).

    ``lookup`` returns the newest-dated match for the pair; when the same pair was ruled in
    two episodes this finds the entry just written rather than the newer of the two."""
    o, p = key(orig), key(proposed)
    for e in store.get("decisions", []):
        if isinstance(e, dict) and e.get("orig") == o and e.get("proposed") == p and _same_record_scope(e, episode, line_start):
            return e
    return None


def lookup_card_ruling(store: dict, orig: str, proposed: str, episode, line_start=None, line_end=None):
    """The stored ``card_rulings`` entry for this exact pair on this card, or None."""
    o, p = key(orig), key(proposed)
    for e in store.get("card_rulings", []):
        if (
            isinstance(e, dict)
            and e.get("orig") == o
            and e.get("proposed") == p
            and same_card(
                e.get("episode"), e.get("orig"), e.get("line_start"), e.get("line_end"), episode, orig, line_start, line_end
            )
        ):
            return e
    return None


def _resolve_ruling_entries(hits: list, *, prefer_line_specific: bool = False):
    """Pick one authoritative ruling from candidate store entries, or an unresolved marker.

    None when there are no candidates. Latest dated wins across verdict types; undated
    conflicts, ties at the newest date, unknown verdicts and missing verbatim wording are
    unresolved (never guess), except that ``prefer_line_specific`` lets a single
    line-specific entry break an exact tie at the newest date. File order never decides the
    winner."""
    if not hits:
        return None
    winner = None
    if len(hits) == 1:
        winner = hits[0]
    else:
        dated = []
        for entry in hits:
            when = _optional_number(entry.get("at")) if isinstance(entry, dict) else None
            if when is not None:
                dated.append((when, entry))
        if not dated:
            return {"resolved": False, "verdict": None, "text": "", "entry": None}
        newest = max(when for when, _ in dated)
        top = [entry for when, entry in dated if when == newest]
        if len(top) != 1:
            if prefer_line_specific:
                specific = [e for e in top if _optional_number(e.get("line_start")) is not None]
                if len(specific) == 1:
                    top = specific
            if len(top) != 1:
                return {"resolved": False, "verdict": None, "text": "", "entry": None}
        winner = top[0]
    if not isinstance(winner, dict):
        return {"resolved": False, "verdict": None, "text": "", "entry": None}
    verdict = winner.get("verdict")
    if verdict not in ("accept", "correct", "force", "reject"):
        return {"resolved": False, "verdict": None, "text": "", "entry": None}
    raw_text = winner.get("text")
    text = raw_text if isinstance(raw_text, str) else ""
    if verdict != "reject" and not text.strip():
        return {"resolved": False, "verdict": None, "text": "", "entry": None}
    return {"resolved": True, "verdict": verdict, "text": text, "entry": winner}


def _resolved_queue_entries(queue: list, orig: str, source_start, *, match_timing: bool = True) -> list:
    """This episode's resolved queue entries for ``orig`` (and source_start when recorded).

    Superseded auto-resolutions are not human rulings and do not count. Legacy queue rows
    written before source timing was recorded have no source_start and match any occurrence;
    rows that carry one must agree with the card's source_start (0.001s tolerance).
    ``match_timing=False`` only asks whether this episode resolved ANY occurrence of the
    original (used for an own scoped ruling of a repeated line whose queue row names the
    first occurrence only)."""
    o = key(orig)
    card_source = _optional_number(source_start)
    out = []
    for entry in queue or []:
        if not isinstance(entry, dict) or entry.get("resolved") is not True:
            continue
        if str(entry.get("note", "") or "").startswith("superseded by"):
            continue
        if key(entry.get("original_text", "")) != o:
            continue
        stored = _optional_number(entry.get("source_start"))
        if not match_timing or stored is None:
            out.append(entry)
        elif card_source is not None and abs(stored - card_source) <= 0.001:
            out.append(entry)
    return out


def ruling_for(
    store: dict,
    orig: str,
    episode=None,
    line_start=None,
    queue=None,
    source_start=None,
    line_end=None,
):
    """The human ruling for an ORIGINAL line, scoped to where that ruling applies.

    ``lookup`` answers only for an exact (orig, proposed) pair. A rebuild can run a model
    whose wording has moved on, and then the pair lookup misses even though a human already
    ruled on the line. ``ruling_for`` is the write-side resolution for that case.

    A card-scoped ruling in ``card_rulings`` for this exact episode + card timing is
    authoritative and returned first, with no queue gate: a show-wide verdict never
    overwrites it. Card rulings live outside ``decisions``, so every show-wide text reader
    never sees them.

    Without episode/queue it is the legacy show-wide resolver used by the unit tests and by
    non-episode callers: latest dated ruling across every proposal ever stored for the line.

    With an episode context (what ``repair.py`` passes), the episode's own resolved queue
    entry for this original is required before any original-only ruling applies; otherwise
    None is returned and the caller keeps origin/main behavior. Inside that gate the newest
    dated ruling that applies to the card wins, whether scoped to this episode and
    line_start or to the episode with no line_start (the shape earlier review pages wrote,
    and what the server stores when a line has no card start, covering every occurrence in
    that episode); a line-specific ruling only breaks an exact tie at the newest date. An
    own scoped ruling for a repeated line's occurrence satisfies the gate once the episode
    resolved any occurrence of the original (the single queue row may carry only the first
    occurrence's source_start). Older rulings with no episode are considered ONLY for the
    (original, proposed) pair named by this episode's resolved queue entry matching
    source_start -- never the newest show-wide ruling.

    Returns None when no human ruling applies in this context. Otherwise a dict:
      {"resolved": True, "verdict": ..., "text": ..., "entry": <entry>}
    when one ruling is authoritatively usable, or
      {"resolved": False, "verdict": None, "text": "", "entry": None}
    when the line cannot be resolved without guessing: several undated rulings, a tie at the
    newest date, an unknown verdict, or an accept/force/correct whose verbatim wording is
    missing (the folded ``proposed`` key is a match key and must never be shipped as text).
    ``reject`` needs no wording: its outcome is the original text. File order never decides
    the winner; a dated ruling beats an undated one and the latest dated entry wins. At an
    exact tie inside the episode scope, a line-specific entry breaks the tie.
    """
    if episode is not None:
        card_hits = _card_ruling_hits(store, orig, episode, line_start, line_end)
        if card_hits:
            return _resolve_ruling_entries(card_hits, prefer_line_specific=True)
    if episode is None and queue is None:
        return _resolve_ruling_entries(for_orig(store, orig))
    o = key(orig)
    if episode is not None:
        own_line = []
        own_episode = []
        for e in store.get("decisions", []):
            if not isinstance(e, dict) or e.get("orig") != o:
                continue
            if not str(e.get("episode") or "").strip() or not _same_episode(e.get("episode"), episode):
                continue
            if _optional_number(e.get("line_start")) is None:
                own_episode.append(e)
            elif _same_occurrence(e, episode, o, line_start, line_end):
                own_line.append(e)
        own = own_line + own_episode
        if own:
            # The newest dated own ruling that applies to this occurrence decides it,
            # whether line-specific or episode-wide; a line-specific ruling breaks only an
            # exact tie at the newest date (S4). This includes a repeated line whose single
            # queue row carries only the first occurrence's source_start (S3), and an
            # episode-wide entry with no line_start covers every occurrence (B2). It still
            # needs this episode's own resolved queue entry for the original: a stored
            # verdict whose queue resolve failed is not evidence of review (N2).
            if queue is not None and not _resolved_queue_entries(queue, orig, None, match_timing=False):
                return None
            return _resolve_ruling_entries(own, prefer_line_specific=True)
    if queue is None:
        return None
    qhits = _resolved_queue_entries(queue, orig, source_start)
    allowed = {key(e.get("proposed_text", "")) for e in qhits if e.get("proposed_text")}
    legacy = [e for e in for_orig(store, orig) if not str(e.get("episode") or "").strip() and e.get("proposed") in allowed]
    return _resolve_ruling_entries(legacy)


def ruling_for_card(store: dict, orig: str, episode, line_start=None, line_end=None):
    """The newest ruling that applies to one card of this episode, for display and planning.

    Unlike :func:`ruling_for`, this does not require a resolved queue row: the all-lines
    review records stand-alone rulings for cards the repair stage never queued. A
    card-scoped entry in ``card_rulings`` for this exact episode + timing is authoritative
    and checked first; otherwise only episode-scoped entries in ``decisions`` participate.
    Legacy show-wide entries are resolved by the caller's existing corrected_text/forced_text
    fallback, which never reads ``card_rulings``. Returns None when nothing fits.
    """
    o = key(orig)
    if not o:
        return None
    card_hits = _card_ruling_hits(store, orig, episode, line_start, line_end)
    if card_hits:
        return _resolve_ruling_entries(card_hits, prefer_line_specific=True)
    own_line, own_episode = [], []
    for e in store.get("decisions", []):
        if not isinstance(e, dict) or e.get("orig") != o:
            continue
        if not str(e.get("episode") or "").strip() or not _same_episode(e.get("episode"), episode):
            continue
        if _optional_number(e.get("line_start")) is None:
            own_episode.append(e)
        elif _same_occurrence(e, episode, o, line_start, line_end):
            own_line.append(e)
    own = own_line + own_episode
    if not own:
        return None
    return _resolve_ruling_entries(own, prefer_line_specific=True)


def path_for(show: str, dir: str = DECISIONS_DIR) -> str:
    """This show's store file. Named for the show DIRECTORY, matching `glossaries/`."""
    return os.path.join(dir, show + ".json")


def for_orig(store: dict, orig: str) -> list:
    """Every verdict recorded for this ORIGINAL line, whatever was proposed against it.

    Deliberately NOT `lookup`, and the difference matters. `lookup` requires both sides
    because APPLYING a verdict on the strength of `orig` alone would let a rejection of one
    proposal suppress every future proposal for that line, including the one that fixes it.
    This function answers a different question -- "has a human ruled on this line at all?"
    -- which is what [S-5] needs to decide whether an already-muxed episode is worth
    re-opening. It decides eligibility, never what text to write.

    That restriction is unchanged: `corrected_text` below is the write-side sibling, and it
    is where the "which wording" question is answered and bounded to `correct` verdicts."""
    o = key(orig)
    return [e for e in store.get("decisions", []) if isinstance(e, dict) and e.get("orig") == o]


def corrected_text(store: dict, orig: str):
    """The human's own wording for this ORIGINAL line, or None. The write-side sibling of
    `for_orig`, which stays eligibility-only.

    `repair.process` consults `lookup` inside the per-card loop and only AFTER a proposal
    exists, so a card it SKIPS -- no fansub anchor, or `llm()` returned "" on a transport
    failure -- never reaches the store. It then rebuilds the srt from conf.json, shipping
    raw ASR over text a reviewer typed through `review_apply`. `lookup` cannot help there:
    it needs both sides of the pair and a skipped card has no proposal.

    Answering on the orig alone is safe for `correct` AND ONLY FOR IT. The human supplied
    the wording themselves, so it stands whatever was proposed against it. Every other
    verdict is excluded deliberately: `accept` and `force` carry the MODEL's proposal, which
    a skipped card does not have, and `reject` means the ASR text stands -- reaching a
    rejection on the orig alone is precisely the "one rejection suppresses every future
    proposal" failure `lookup`'s docstring exists to prevent.

    `record` replaces per (orig, proposed) pair, so one orig can still hold two corrections
    made against different proposals. The later one wins, by `at`. Entries written before
    2026-08-29 have no `at`; a dated correction therefore beats an undated one, and when
    two undated ones disagree this returns None rather than guessing. The caller sees a
    non-empty `for_orig` with no text and counts that as owed-but-unresolved, which is the
    outcome that must never be silent.

    Card-scoped rulings live in their own ``card_rulings`` list and are never read here;
    they apply only to their own card through ruling_for/ruling_for_card. Queue verdicts
    remain show-wide."""
    hits = [e for e in for_orig(store, orig) if e.get("verdict") == "correct" and (e.get("text") or "").strip()]
    if not hits:
        return None
    if len(hits) == 1:
        return hits[0]["text"]
    dated = [e for e in hits if isinstance(e.get("at"), (int, float))]
    if not dated:
        return None
    return max(dated, key=lambda e: e["at"])["text"]


def forced_text(store: dict, orig: str):
    """The human's FORCED wording for this ORIGINAL line, or None. The `force` sibling of
    `corrected_text`, and it exists for the same caller: `repair.apply_human_text`, which
    runs on a card the repair loop SKIPS and therefore has no proposal to pair on.

    `corrected_text`'s docstring rules `accept` and `force` out of orig-only answering
    because they "carry the MODEL's proposal, which a skipped card does not have". That is
    exactly right for `accept`, where the human endorsed wording the model produced and
    said nothing about any other wording. It is NOT right for `force`.

    `force` is the verdict a reviewer reaches for when the automated checks would refuse
    the line: it means "ship this exact text for this exact original, I have looked at it".
    There is nothing to re-derive and no model to consult. Measured 2026-09-02 on
    MARRIAGETOXIN S01E10: eight forced verdicts, and every one on a card the repair stage
    skipped was lost, shipping raw ASR under a verdict the reviewer had explicitly
    escalated. `reject` and `accept` stay out, for the reasons `corrected_text` gives.

    Reads `text`, never `proposed`. `proposed` is a case- and whitespace-folded MATCH KEY;
    shipping it would lowercase the line. `record` now copies the verbatim wording into
    `text` when a `force` is stored, so an entry written before that has no verbatim
    wording to recover and this returns None for it -- the caller then reports it as
    owed-but-unresolved, which is the honest outcome. Silently shipping the folded key
    would be worse than the bug this function fixes.

    Same tie-break as `corrected_text`, and for the same reason: `record` replaces per
    (orig, proposed) pair, so one original can hold two forced wordings made against
    different proposals. The later one is the reviewer's current intent; two undated ones
    that disagree return None rather than guessing, and the caller counts that as
    owed-but-unresolved."""
    hits = [e for e in for_orig(store, orig) if e.get("verdict") == "force" and (e.get("text") or "").strip()]
    if not hits:
        return None
    if len(hits) == 1:
        return hits[0]["text"]
    dated = [e for e in hits if isinstance(e.get("at"), (int, float))]
    if not dated:
        return None
    return max(dated, key=lambda e: e["at"])["text"]


def load(show: str, dir: str = DECISIONS_DIR) -> dict:
    """This show's store, or {} when it is absent, unreadable or corrupt.

    NEVER half-loaded. `unresolved.items()` can drop a torn final line because its format
    is one self-contained record per line; this file is a single JSON document, so a
    partial parse is not a shorter store, it is an arbitrary one. A store read as smaller
    than it is looks identical to a store with fewer verdicts, and every decision lost
    that way falls silently through to accept_repair -- the failure this module exists to
    stop. An unreadable existing store is logged to stderr; write paths use load_strict()
    and refuse to save over it instead."""
    try:
        return load_strict(show, dir)
    except StoreError as e:
        print(f"decisions: {e}; treating it as an empty store", file=sys.stderr)
        return {}


def load_strict(show: str, dir: str = DECISIONS_DIR) -> dict:
    """This show's store for a write path: {} only when the file is absent.

    A file that exists but cannot be read, parsed or shaped as an object raises StoreError,
    so the caller refuses the save and leaves the damaged bytes where they are -- never
    treating damage as an empty store and overwriting every verdict in it."""
    path = path_for(show, dir)
    try:
        with open(path, encoding="utf-8") as f:
            doc = json.load(f)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, RecursionError) as e:
        raise StoreError(f"the decision store {path} could not be read ({e}); it was left untouched") from e
    if not isinstance(doc, dict):
        raise StoreError(f"the decision store {path} is not a JSON object; it was left untouched")
    return doc


@contextlib.contextmanager
def locked(show: str, dir: str = DECISIONS_DIR):
    """Hold this show's cross-process lock for a load-modify-save sequence.

    `save`'s own docstring names the gap: "two callers that both load() before either
    save()s will lose one of the two verdicts... if that ever stops being true this needs
    a lock." It stopped being true when `unresolved.py --review` (a CLI process) and
    `review_server.py` (a long-running server process) became two independent writers to
    the same store -- `review_server`'s `_WRITE_LOCK` is a `threading.Lock`, which cannot
    see a second process at all.

    `fcntl.flock` on a per-show sidecar file, not the store file itself: locking the store
    file directly would collide with `save`'s mkstemp+`os.replace`, which by design creates
    a NEW inode every write, so a lock held on the old inode would stop protecting anything
    the moment it was replaced. The sidecar's inode never changes, so the lock stays on the
    same file across every write.

    Advisory, not mandatory: a caller that skips this and calls `load`/`save` directly is
    unprotected, same as before this existed. Every writer in this repo (`review_server.py`,
    `unresolved.py`) takes it; that is the whole of the guarantee."""
    os.makedirs(dir, exist_ok=True)
    fd = os.open(path_for(show, dir) + ".lock", os.O_CREAT | os.O_RDWR, 0o644)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)


def save(store: dict, show: str, dir: str = DECISIONS_DIR) -> bool:
    """Write the store atomically. Returns False rather than raising.

    Atomic via mkstemp + fsync + os.replace, mirroring `unresolved._rewrite`: a reader in
    `repair.py` sees the old file or the new one, never a partial. The previous file is kept
    as `<name>.prev` on each successful overwrite, like the settings store. False is not
    cosmetic -- a review that silently discards the human's verdict is worse than one that
    errors, because the human believes the line is settled and never revisits it.

    ATOMIC WRITE, NOT ATOMIC READ-MODIFY-WRITE. Two callers that both load() before either
    save()s will lose one of the two verdicts; writers hold `locked()` around load-modify-save
    (and use load_strict() so a damaged store is never overwritten)."""
    store["show"], store["version"] = show, STORE_VERSION
    store.setdefault("decisions", [])
    path = path_for(show, dir)
    tmp = None
    prev_tmp = None
    try:
        os.makedirs(dir, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=dir, prefix=os.path.basename(path) + ".", suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(store, f, ensure_ascii=False, indent=2, sort_keys=True)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, SIDECAR_MODE)  # mkstemp creates 0600; another user reading the store must not see it as empty
        try:
            with open(path, "rb") as f:
                previous = f.read()
        except FileNotFoundError:
            previous = None
        if previous is not None:
            pfd, prev_tmp = tempfile.mkstemp(dir=dir, prefix=os.path.basename(path) + ".", suffix=".prev.tmp")
            with os.fdopen(pfd, "wb") as pf:
                pf.write(previous)
                pf.flush()
                os.fsync(pf.fileno())
            os.chmod(prev_tmp, SIDECAR_MODE)
            os.replace(prev_tmp, path + ".prev")
            prev_tmp = None
        os.replace(tmp, path)
        tmp = None
        with contextlib.suppress(OSError):
            dfd = os.open(dir, os.O_RDONLY)
            try:
                os.fsync(dfd)
            finally:
                os.close(dfd)
        return True
    except (OSError, ValueError):
        for leftover in (tmp, prev_tmp):
            if leftover is not None:
                with contextlib.suppress(OSError):
                    os.unlink(leftover)
        return False


def show_for(path: str, gloss_dir: str = GLOSSARY_DIR) -> str:
    """The show a media path belongs to, as the SAME identity the glossary file is named
    for -- the show directory's basename.

    Deliberately not `gloss["show"]`. That key is a display name: the glossary file
    `Cowboy Bebop (1998) {tvdb-76885}.json` carries `show == "Cowboy Bebop"`. Keyed on it,
    a show's decision store and its glossary would be two differently-named artifacts for
    one show, and every lookup would miss without ever erroring.

    The walk mirrors `repair.glossary_for`: an episode sits two levels below its show, so
    resolving on its own directory finds nothing. Returns "" when no ancestor has a
    glossary -- a show the pipeline does not have a dictionary for has no decisions either."""
    d = os.path.dirname(os.path.abspath(path))
    while d and d != os.path.dirname(d):
        name = os.path.basename(d)
        if os.path.exists(os.path.join(gloss_dir, name + ".json")):
            return name
        d = os.path.dirname(d)
    return ""


def decisions_for(path: str, gloss_dir: str = GLOSSARY_DIR, dir: str = DECISIONS_DIR, strict: bool = False) -> tuple:
    """``(store, show)`` for an episode path. Both are empty when nothing resolves.

    An absent DECISIONS_DIR is the pre-existing state of every install and costs nothing:
    the caller gets {} and falls through to accept_repair, which is today's behaviour.
    ``strict`` is for a caller that acts on the store: it raises StoreError (see load_strict)."""
    show = show_for(path, gloss_dir)
    return ((load_strict if strict else load)(show, dir) if show else {}), show


def promote(gloss: dict, promoted: dict) -> tuple:
    """Write a term-level verdict into the show glossary. Returns ``(new_gloss, applied)``.

    Some verdicts are about a LINE and some are about a TERM. `factory -> needle` is a line
    -- it means nothing anywhere else. `Samadai -> Samurai` is a term: it belongs in
    `hard_fixes`, where `glossary.correct()` applies it show-wide and where it ships inside
    an artifact this repo already commits.

    NO RULE decides which a verdict is. The human does, at review time, and `promoted` is
    the record of what they chose -- an audit trail, never a classifier. Auto-classifying on
    a single-token difference was considered and refused: `factory -> needle` is a
    single-token difference between two ordinary English words, so the rule would promote
    show-wide the exact regression this store exists to catch.

    Deep-copies, per this repo's convention for every glossary write path
    (`glossary_acquire.apply_proposals`, `record_decision`, `revert`,
    `glossary_verify.apply_results`).

    Refuses to overwrite an entry already present, comparing keys CASE-INSENSITIVELY
    because `glossary.load_dict` lowercases every `hard_fixes` key at load -- `samadai` and
    `Samadai` are one fix downstream, and writing both leaves the file contradicting itself.
    A hand-maintained glossary outranks one reviewer's call on one line.

    `applied` is what actually landed, not what was asked for, so the decision's audit trail
    records the outcome rather than the intent."""
    g = json.loads(json.dumps(gloss))
    fixes = g.setdefault("hard_fixes", {})
    existing = {str(k).lower() for k in fixes}
    applied = {}
    for variant, canonical in (promoted or {}).get("hard_fix", {}).items():
        if not variant or not canonical or str(variant).lower() in existing:
            continue
        fixes[variant] = canonical
        # run == "review" is the marker glossary_acquire.revert refuses to delete (R4), so
        # an automated sweep can never undo what a person decided here.
        g.setdefault("acquired", {})[variant] = {"canonical": canonical, "run": "review"}
        # A human accepting a fix outranks an earlier rejection of the same spelling, the
        # same way record_decision clears it (glossary_acquire.py:800).
        if variant in g.get("known", []):
            g["known"] = [k for k in g["known"] if k != variant]
        applied[variant] = canonical
    return g, applied
