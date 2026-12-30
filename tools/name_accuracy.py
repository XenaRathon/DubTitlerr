#!/usr/bin/env python3
"""Measure name accuracy in the finished subtitle (#229).

One command takes a manifest of sources (an episode's ``conf.json``, its glossary, the video or
file holding the reference track, and a frozen per-source name list) plus the repair model
settings, runs production's repair flow for every card, and writes a report that can be compared
with an earlier one.

What is measured
----------------
Every card of the episode is scored, not only repair targets. The text scored is the finished
subtitle: a card that is a repair target (``repair.is_target``) and is not skipped for want of an
anchor is sent to the model with production's prompt (``repair.build_prompt``); the reply goes
through ``glossary.correct`` and production's accept gate (``repair.accept_repair``), and only an
admitted repair replaces the card text. Non-target cards and refused repairs keep the conf text.
Human verdicts and the secondary-model pass are not part of this measurement. Scoring compares each
spoken reference text (caption speaker labels and sound cues stripped) line by line against the
cards overlapping that line taken together, so a name spoken once counts once and a neighbouring
line's name is neither a miss nor an invention. Duplicate reference cues at the same times (same
spoken words after caption stripping, compared case- and punctuation-insensitively) are counted
once, and a source's stated ``reference_offset_s`` is subtracted from reference cue times for
scoring. The prompt and accept gate use production's exact truncated, S-6-gated reference unchanged.
The exception is a card selected by its reference (``repair.is_reference_target``): that rule, and the
selected card's prompt and accept gate, see the reference with the offset subtracted (production reads
the video's own track and has no offset).

The word list (``WORDLIST_PATH``, ``wamerican`` in the image) decides which lines are selected, so ``run``
stops when it cannot be read. ``--allow-missing-wordlist`` runs anyway and marks the report.
The report states the offset used per source and flags a track detected as not lining up. Reports
carry a scoring version and ``compare`` refuses reports from different versions.

Names are matched through the frozen per-source name list, never the pipeline glossary. The list
is a JSON file (``{"names": [{"name": "Alder", "aliases": ["Aeldor"]}]}``) that a person builds or
checks from ``draft-names``; ``aliases`` are the spellings the reference track uses. Changing the
pipeline glossary therefore changes the score only through the finished subtitle text.

Per source and pooled the report gives names right (``fixed + unchanged_correct``), wrong names
(``broken + missed``) and names added by repair that were not spoken (``inserted``), alongside the
full ``fixed/broken/inserted/missed/unchanged_correct/net`` breakdown. It also reports how much of
the reference track's mined name candidates the list covers, flags a reference that spells show
names differently, and states wall time, tokens and estimated cost per 22-minute episode.

Saved model replies
-------------------
Each successful reply is appended to a JSONL cache as it arrives, keyed on the exact request:
model, endpoint URL, temperature, max_tokens, extra_body and the full prompt (which carries the
glossary terms and input lines). A rerun reuses a reply only when the request is identical; a
glossary change that alters the prompt calls the model again. The API key is read from the env
var named by ``--key-env`` at call time and is never written to the cache, report or output.

Usage:
  python3 tools/name_accuracy.py draft-names --sources sources.json --out-dir names/
  python3 tools/name_accuracy.py run --sources sources.json \\
      --model LongCat-2.6-Flash-Preview \\
      --openai-url https://api.longcat.chat/openai/v1/chat/completions \\
      --key-env LONGCATAI_API_KEY --extra-body '{"thinking":{"type":"disabled"}}' \\
      --report report.json --replies replies.jsonl --compare old-report.json
  python3 tools/name_accuracy.py compare old-report.json new-report.json

Source manifest (JSON list, paths relative to the manifest file):
  [
    {"id": "S23E09",
     "conf": "/path/Ep.dubtitles.conf.json",
     "glossary": "/path/Show.json",
     "reference": "/path/Ep.mkv or /path/Ep.srt",
     "name_list": "/path/S23E09.names.json",
     "reference_offset_s": 0.0,
     "video": "optional, for arc/episode weighting when reference is a subtitle file"}
  ]

``reference_offset_s`` is optional (default 0): the seconds the reference cues sit later than the
cards, subtracted from reference cue times for scoring and for the reference-name rule. The offset is
reported, and a detectable mismatch is flagged rather than silently guessed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import common  # noqa: E402
import glossary  # noqa: E402
import hallucination  # noqa: E402
import mine_glossary  # noqa: E402
import ordering  # noqa: E402
import qc  # noqa: E402
import repair  # noqa: E402
import tools.bakeoff as bakeoff  # noqa: E402
import tools.repair_name_score as rns  # noqa: E402

EPISODE_SECONDS = 22 * 60
SCORING_VERSION = 4
LEGACY_SCORING_VERSION = 1
DEFAULT_MODEL = "LongCat-2.6-Flash-Preview"
DEFAULT_OPENAI_URL = "https://api.longcat.chat/openai/v1/chat/completions"
DEFAULT_PRICE_USD_PER_MTOK = {"input": 0.30, "output": 1.20, "cached_input": 0.006}
PRICE_NOTE = (
    "Estimated cost uses LongCat pay-as-you-go list prices (LongCat-2.5 pricing page, fetched "
    "2026-12-27): $0.30/M uncached input, $0.006/M cached input, $1.20/M output. Override with "
    "--input-price-per-mtok, --output-price-per-mtok and --cached-input-price-per-mtok; the "
    "provider's billing record is authoritative."
)
COVERAGE_NOTE = (
    "Coverage compares the frozen name list against proper-name candidates mined from the reference "
    "track (mine_glossary: mid-sentence, 4+ letters, common-word and lowercase-share gates); check the "
    "draft list by hand for short or sentence-initial names."
)
NO_WORDLIST_NOTE = (
    "WARNING: the word list could not be read, so line selection differs from production and these numbers are "
    "not comparable with production's."
)
NAME_LIST_FILE_SUFFIX = ".names.json"
SUBTITLE_SUFFIXES = (".srt", ".ass", ".ssa")
COUNT_FIELDS = rns.COUNT_FIELDS
ALL_COUNT_FIELDS = (*COUNT_FIELDS, "net", "names_right", "names_wrong", "names_added_not_spoken")
COMPARE_METRICS = (
    "names_right",
    "names_wrong",
    "names_added_not_spoken",
    "net",
    "coverage",
    "wall_time_s_per_22min",
    "tokens_per_22min",
    "estimated_cost_usd_per_22min",
)


def _die(message):
    raise SystemExit(f"name_accuracy: {message}")


def _resolve(base, path):
    return path if os.path.isabs(path) else os.path.normpath(os.path.join(base, path))


def _default_source_id(conf_path):
    base = os.path.basename(conf_path)
    for suffix in (".dubtitles.conf.json", ".conf.json", ".json"):
        if base.endswith(suffix):
            return base[: -len(suffix)]
    return os.path.splitext(base)[0]


def load_sources(path):
    """Sources from a JSON manifest (a list, or an object with a ``sources`` list)."""
    try:
        data = json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError) as e:
        _die(f"cannot read sources manifest {path!r} ({type(e).__name__})")
    items = data.get("sources") if isinstance(data, dict) else data
    if not isinstance(items, list):
        _die(f"{path}: expected a JSON list of sources or an object with a 'sources' list")
    base = os.path.dirname(os.path.abspath(path))
    sources, seen = [], set()
    for i, item in enumerate(items):
        if not isinstance(item, dict):
            _die(f"{path}: source {i} is not an object")
        for field in ("conf", "glossary", "reference"):
            value = item.get(field)
            if not isinstance(value, str) or not value.strip():
                _die(f"{path}: source {i} has no {field!r}")
        conf = _resolve(base, item["conf"])
        sid = item.get("id") or _default_source_id(conf)
        if not isinstance(sid, str) or not sid.strip():
            _die(f"{path}: source {i} has an empty id")
        sid = sid.strip()
        if sid in seen:
            _die(f"{path}: duplicate source id {sid!r}")
        seen.add(sid)
        raw_name_list = item.get("name_list")
        raw_video = item.get("video")
        raw_offset = item.get("reference_offset_s", item.get("reference_offset"))
        if raw_offset is None:
            offset_s = 0.0
        elif isinstance(raw_offset, (int, float)) and not isinstance(raw_offset, bool):
            offset_s = float(raw_offset)
        else:
            _die(f"{path}: source {i} reference_offset_s must be a number")
        sources.append(
            {
                "id": sid,
                "conf": conf,
                "glossary": _resolve(base, item["glossary"]),
                "reference": _resolve(base, item["reference"]),
                "video": _resolve(base, raw_video) if isinstance(raw_video, str) and raw_video.strip() else None,
                "name_list": _resolve(base, raw_name_list) if isinstance(raw_name_list, str) and raw_name_list.strip() else None,
                "reference_offset_s": offset_s,
                "reference_offset_stated": raw_offset is not None,
            }
        )
    return sources


def _file_sha256(path):
    try:
        with open(path, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()
    except OSError as e:
        _die(f"cannot read {path!r} ({type(e).__name__})")


def load_name_list(path):
    """Frozen per-source name entries from a JSON file."""
    try:
        data = json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError) as e:
        _die(f"cannot read name list {path!r} ({type(e).__name__})")
    if isinstance(data, list):
        data = {"names": data}
    if not isinstance(data, dict) or not isinstance(data.get("names"), list):
        _die(f"{path!r} is not a name list (expected an object with a 'names' list)")
    return rns.name_list_entries(data)


def load_reference_tracks(path):
    """``(intervals, tracks_used)`` for a reference track.

    A subtitle file (.srt/.ass/.ssa) is read directly and named as its basename; any other path is
    treated as the video and its embedded English subtitle streams (``common.eng_sub_tracks``) are
    read through ``common.dialogue_intervals``. Each track entry says which stream index and title
    contributed to the intervals."""
    if not os.path.exists(path):
        _die(f"reference track {path!r} does not exist")
    if os.path.splitext(path)[1].lower() in SUBTITLE_SUFFIXES:
        import pysubs2

        try:
            subs = pysubs2.load(path)
        except Exception as e:  # noqa: BLE001 -- any parse failure is a bad input file
            _die(f"cannot read reference subtitle {path!r} ({type(e).__name__})")
        ivals = []
        for ev in subs.events:
            text = ev.plaintext.strip()
            if common.is_dialogue_event(ev, text):
                ivals.append((ev.start / 1000.0, ev.end / 1000.0, text))
        ivals.sort()
        return ivals, [{"index": None, "title": os.path.basename(path)}]
    tracks = common.eng_sub_tracks(path, common.SUB_LANGS)
    indices = [idx for idx, _title in tracks]
    ivals = common.dialogue_intervals(path, stream_indices=indices)
    return ivals, [{"index": idx, "title": title} for idx, title in tracks]


def load_reference_intervals(path):
    """Reference track as sorted ``(start_s, end_s, text)`` dialogue intervals."""
    return load_reference_tracks(path)[0]


def dedupe_reference_intervals(ivals):
    """Reference intervals with duplicate cues at the same times counted once.

    Two events with the same start and end and the same spoken words (after caption stripping,
    compared case- and punctuation-insensitively) are one cue; this collapses a video's case-variant
    duplicate English tracks. Simultaneous cues with different words are kept."""
    seen, unique = set(), []
    for s, e, text in ivals:
        key = (s, e, rns._tokens(rns.spoken_text(text)))
        if key in seen:
            continue
        seen.add(key)
        unique.append((s, e, text))
    unique.sort(key=lambda row: (row[0], row[1]))
    return unique


def scoring_reference_intervals(ivals, offset_s=0.0):
    """Reference intervals for scoring: duplicate cues dropped, then ``offset_s`` subtracted.

    Positive ``reference_offset_s`` means the reference cues sit later than the cards."""
    return [(s - offset_s, e - offset_s, text) for s, e, text in dedupe_reference_intervals(ivals)]


def _alignment_tokens(text):
    return frozenset(token for token in rns._tokens(rns.spoken_text(text)) if len(token) > 1)


def _alignment_card_sample(cards, limit=120):
    rows = []
    for card in cards:
        if not isinstance(card, dict):
            continue
        a = card.get("source_start", card.get("start"))
        b = card.get("source_end", card.get("end"))
        if not isinstance(a, (int, float)) or isinstance(a, bool) or not isinstance(b, (int, float)) or isinstance(b, bool):
            continue
        tokens = _alignment_tokens(card.get("text", ""))
        if tokens:
            rows.append((a, b, tokens))
    if len(rows) > limit:
        step = len(rows) / limit
        rows = [rows[int(i * step)] for i in range(limit)]
    return rows


def _alignment_score(card_sample, refs, cut):
    total = 0
    for a, b, tokens in card_sample:
        start, end = a + cut, b + cut
        for s, e, ref_tokens in refs:
            if e > start and s < end:
                total += len(tokens & ref_tokens)
    return total


def detect_reference_offset(cards, ivals, max_shift=60.0):
    """Estimates seconds the reference cues sit later than the cards, or None when unclear.

    Shared words are correlated across candidate shifts; this only reports an estimate and never
    moves cues by itself."""
    refs = []
    for s, e, text in ivals:
        tokens = _alignment_tokens(text)
        if tokens:
            refs.append((s, e, tokens))
    sample = _alignment_card_sample(cards)
    if not refs or not sample:
        return None
    zero = _alignment_score(sample, refs, 0.0)
    best_cut, best_score = 0.0, zero
    for step in range(int(-max_shift), int(max_shift) + 1):
        cut = float(step)
        score = _alignment_score(sample, refs, cut)
        if score > best_score:
            best_cut, best_score = cut, score
    if best_score <= 0:
        return None
    coarse = best_cut
    for quarter in range(-4, 5):
        cut = round(coarse + quarter * 0.25, 2)
        score = _alignment_score(sample, refs, cut)
        if score > best_score:
            best_cut, best_score = cut, score
    if abs(best_cut) > 2.0 and best_score < max(1.0, zero * 1.5):
        return None
    return round(best_cut, 2)


def reference_alignment(cards, ivals, offset_s):
    """(detected_offset_s, misaligned, note) for the reference track against the cards."""
    detected = detect_reference_offset(cards, ivals)
    if detected is None:
        return None, False, "reference alignment could not be estimated from shared text"
    if abs(detected - offset_s) > 2.0:
        if offset_s:
            note = f"reference cues still do not line up after the stated offset {offset_s:g} s (estimated offset {detected:g} s)"
        else:
            note = (
                f"reference cues do not line up with the cards (estimated offset {detected:g} s; "
                "state reference_offset_s on the source)"
            )
        return detected, True, note
    return detected, False, "reference cues line up with the cards"


def reference_name_candidates(lines):
    """Mined proper-name candidates in reference-track lines, most frequent first.

    Caption speaker labels and sound cues are not spoken text and are stripped first."""
    text = "\n".join(cleaned for cleaned in (rns.spoken_text(line) for line in lines) if cleaned)
    bare, poss, midsentence = {}, {}, set()
    lower = {}
    mine_glossary.mine_text(text, bare, poss, midsentence, lower=lower)
    new_names, queue = mine_glossary.admit(bare, poss, midsentence, min_count=1, existing=frozenset(), lower=lower)
    counts = {c: bare.get(c, 0) + poss.get(c, 0) for c in set(new_names) | set(queue)}
    return sorted(counts, key=lambda c: (-counts[c], c.casefold())), counts


def _tokens_present(tokens, alias):
    n = len(alias)
    return n > 0 and any(tokens[i : i + n] == alias for i in range(len(tokens) - n + 1))


def _name_list_covers(candidate, entries):
    cand = rns._tokens(candidate)
    if not cand:
        return False
    for entry in entries:
        for alias in entry.aliases:
            if cand == alias:
                return True
            if len(cand) == 1 and cand[0] in alias:
                return True
            if len(alias) <= len(cand) and _tokens_present(cand, alias):
                return True
    return False


def coverage_report(reference_lines, entries):
    """How much of the reference track's mined name candidates the frozen list covers."""
    candidates, _counts = reference_name_candidates(reference_lines)
    uncovered = [c for c in candidates if not _name_list_covers(c, entries)]
    covered = len(candidates) - len(uncovered)
    return {
        "reference_names": len(candidates),
        "covered_names": covered,
        "coverage": (covered / len(candidates)) if candidates else None,
        "uncovered": uncovered,
    }


def _edit_distance(a, b):
    previous = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        current = [i]
        for j, cb in enumerate(b, 1):
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (ca != cb)))
        previous = current
    return previous[-1]


def _spelling_variant(a, b):
    """Whether reference spelling ``a`` looks like a close variant of show spelling ``b``.

    A misspelling of a name is nearly the same word: same token count, at least five letters,
    the same first letter, a similar length, and at most one edit per three letters. Loose
    similarity alone paired ordinary words with unrelated names."""
    at, bt = rns._tokens(a), rns._tokens(b)
    if not at or not bt or at == bt or len(at) != len(bt):
        return False
    a_norm, b_norm = " ".join(at), " ".join(bt)
    if min(len(a_norm), len(b_norm)) < 5 or a_norm[0] != b_norm[0]:
        return False
    if min(len(a_norm), len(b_norm)) / max(len(a_norm), len(b_norm)) < 0.8:
        return False
    if a_norm + "s" == b_norm or b_norm + "s" == a_norm:
        return False
    return _edit_distance(a_norm, b_norm) * 3 <= max(len(a_norm), len(b_norm))


def _mismatch_candidates(reference_lines):
    """Mined proper-name candidates plus sentence-initial proper names the miner skips.

    Ordinary words (including a candidate whose lowercase form is written in the reference) and
    caption cues are dropped: they are not spellings of show names."""
    lines = [rns.spoken_text(line) for line in reference_lines]
    lower_tokens = set()
    for line in lines:
        for token in re.findall(r"[^\W_]+", line or ""):
            if token.islower():
                lower_tokens.add(token.casefold())
    candidates, _counts = reference_name_candidates(lines)
    out, seen = [], set()
    for word in candidates:
        folded = word.casefold()
        if folded in lower_tokens or word.lower() in mine_glossary.COMMON or glossary.is_ordinary_word(word):
            continue
        seen.add(word)
        out.append(word)
    for line in lines:
        for word in re.findall(r"[A-Z][a-z'’\-]+", line or ""):
            folded = word.casefold()
            if word in seen or folded in lower_tokens or word.lower() in mine_glossary.COMMON or glossary.is_ordinary_word(word):
                continue
            seen.add(word)
            out.append(word)
    return out


def reference_mismatches(gloss, reference_lines):
    """Show-glossary names whose reference-track spelling differs (a flag for review)."""
    show_entries = rns.glossary_name_entries(gloss)
    if not show_entries:
        return []
    ref_text = "\n".join(rns.spoken_text(line) for line in reference_lines if line)
    candidates = _mismatch_candidates(reference_lines)
    details, seen = [], set()
    for entry in show_entries:
        if entry.name.casefold() in mine_glossary.COMMON or glossary.is_ordinary_word(entry.name):
            continue
        if rns.present_indices(ref_text, [entry]):
            continue
        spellings = [entry.name, *(" ".join(alias) for alias in entry.aliases)]
        for cand in candidates:
            if not any(_spelling_variant(cand, spelling) for spelling in spellings):
                continue
            key = (entry.name, cand)
            if key not in seen:
                seen.add(key)
                details.append({"show": entry.name, "reference": cand})
            break
    return details


def _card_window(card):
    if not isinstance(card, dict):
        return None
    a = card.get("source_start", card.get("start"))
    b = card.get("source_end", card.get("end"))
    if not isinstance(a, (int, float)) or isinstance(a, bool):
        return None
    if not isinstance(b, (int, float)) or isinstance(b, bool):
        return None
    return (a, b)


def _neighbouring_line_indices(window, lines):
    """Reference lines overlapping a card or immediately next to one that does."""
    if not window or not lines:
        return []
    s0, e0 = window
    overlaps = [k for k, (s, e, _text) in enumerate(lines) if e > s0 and s < e0]
    chosen = set()
    for k in overlaps:
        chosen.update((k - 1, k, k + 1))
    if not overlaps:
        before = [k for k, (_s, e, _text) in enumerate(lines) if e <= s0]
        after = [k for k, (s, _e, _text) in enumerate(lines) if s >= e0]
        if before:
            chosen.add(max(before, key=lambda k: lines[k][1]))
        if after:
            chosen.add(min(after, key=lambda k: lines[k][0]))
    return [k for k in sorted(chosen) if 0 <= k < len(lines)]


def score_cards(cards, finished, refs, entries, ivals=None):
    """(totals, per-card details) for the finished text of every card.

    With ``ivals`` each spoken name in a reference line is counted once against the cards whose
    source windows overlap that line taken together: it is right if any of them has it. Without
    ``ivals`` each card is classified against its own reference text. An added name is not
    invented when a neighbouring reference line carries it."""
    totals = dict.fromkeys(ALL_COUNT_FIELDS, 0)
    details, origs, fins, windows = [], [], [], []
    for i, card in enumerate(cards):
        orig = card.get("text", "") if isinstance(card, dict) else ""
        if not isinstance(orig, str):
            orig = ""
        fin = finished[i] if i < len(finished) and isinstance(finished[i], str) else orig
        ref = refs[i] if i < len(refs) and isinstance(refs[i], str) else ""
        origs.append(orig)
        fins.append(fin)
        windows.append(_card_window(card))
        details.append(
            {
                "idx": i,
                "orig": orig,
                "ref": ref,
                "finished": fin,
                "names": {},
                "counts": dict.fromkeys(COUNT_FIELDS, 0),
            }
        )
    if ivals is None:
        for i in range(len(details)):
            counts, names = rns.classify_line(details[i]["ref"], origs[i], fins[i], entries)
            for field in COUNT_FIELDS:
                totals[field] += counts[field]
            details[i]["names"] = names
            details[i]["counts"] = {field: counts[field] for field in COUNT_FIELDS}
    else:
        lines = sorted(
            (s, e, rns.spoken_text(text)) for s, e, text in ivals if isinstance(s, (int, float)) and isinstance(e, (int, float))
        )
        orig_present = [rns.present_indices(text, entries) for text in origs]
        fin_present = [rns.present_indices(text, entries) for text in fins]
        line_present = [rns.present_indices(text, entries) for _s, _e, text in lines]
        for k, (s, e, _text) in enumerate(lines):
            overlapping = [i for i, w in enumerate(windows) if w and e > w[0] and s < w[1]]
            if not overlapping:
                continue
            for entry_idx in sorted(line_present[k]):
                entry = entries[entry_idx]
                orig_hits = [i for i in overlapping if entry_idx in orig_present[i]]
                fin_hits = [i for i in overlapping if entry_idx in fin_present[i]]
                if not orig_hits and not fin_hits:
                    kind, owner = "missed", overlapping[0]
                elif not orig_hits:
                    kind, owner = "fixed", fin_hits[0]
                elif not fin_hits:
                    kind, owner = "broken", orig_hits[0]
                else:
                    kind, owner = "unchanged_correct", fin_hits[0]
                totals[kind] += 1
                details[owner]["counts"][kind] += 1
                details[owner]["names"][entry.name] = kind
        for i in range(len(details)):
            added = fin_present[i] - orig_present[i]
            if not added:
                continue
            neighbour_entries = set()
            for k in _neighbouring_line_indices(windows[i], lines):
                neighbour_entries.update(line_present[k])
            for entry_idx in sorted(added):
                if entry_idx in neighbour_entries:
                    continue
                entry = entries[entry_idx]
                totals["inserted"] += 1
                details[i]["counts"]["inserted"] += 1
                details[i]["names"][entry.name] = "inserted"
    totals["net"] = totals["fixed"] - totals["broken"] - totals["inserted"]
    totals["names_right"] = totals["fixed"] + totals["unchanged_correct"]
    totals["names_wrong"] = totals["broken"] + totals["missed"]
    totals["names_added_not_spoken"] = totals["inserted"]
    return totals, details


def request_key(model, prompt, settings):
    """Stable hash of the exact request a saved reply is keyed on."""
    payload = {
        "model": model,
        "url": settings.get("url"),
        "temperature": settings.get("temperature", 0.0),
        "max_tokens": settings.get("max_tokens"),
        "extra_body": settings.get("extra_body") or {},
        "prompt": prompt,
    }
    encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


class ReplyCache:
    """Append-only JSONL store of finished model replies, keyed by exact request hash."""

    def __init__(self, path):
        self.path = path
        self.entries = {}
        self._fh = None
        if path and os.path.exists(path):
            try:
                with open(path, encoding="utf-8") as f:
                    for line in f:
                        if not line.strip():
                            continue
                        try:
                            entry = json.loads(line)
                        except ValueError:
                            continue
                        if isinstance(entry, dict) and isinstance(entry.get("key"), str):
                            self.entries[entry["key"]] = entry
            except OSError as e:
                _die(f"cannot read reply cache {path!r} ({type(e).__name__})")

    def get(self, key):
        entry = self.entries.get(key)
        if isinstance(entry, dict) and isinstance(entry.get("reply"), str):
            return entry
        return None

    def put(self, key, entry):
        self.entries[key] = entry
        if not self.path:
            return
        if self._fh is None:
            parent = os.path.dirname(os.path.abspath(self.path))
            if parent:
                os.makedirs(parent, exist_ok=True)
            self._fh = open(self.path, "a", encoding="utf-8")
        self._fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        self._fh.flush()
        try:
            os.fsync(self._fh.fileno())
        except OSError:
            pass

    def close(self):
        if self._fh is not None:
            self._fh.close()
            self._fh = None


def _ensure_key(key_env):
    raw = os.environ.get(key_env, "")
    if not raw.strip():
        _die(f"env var {key_env} is not set (needed for a model call; cached replies need no key)")
    if repair.clean_api_key(raw) is None:
        _die(f"the key in env var {key_env} contains spaces or control characters")


def call_model(model, prompt, settings, key_env):
    """One OpenAI-compatible chat completion, mirroring repair.llm_openai's request shape."""
    usage_sink = []
    out, latency = bakeoff.ask_openai(
        settings["url"],
        model,
        prompt,
        key_env,
        extra_body=settings.get("extra_body") or None,
        usage_sink=usage_sink,
        max_tokens=settings.get("max_tokens", 1024),
        delay=settings.get("delay", 0.0),
    )
    usage = usage_sink[0] if usage_sink else None
    return out, latency, usage


def _add_usage(totals, usage):
    if not isinstance(usage, dict):
        return False
    added = False
    for key in ("prompt_tokens", "completion_tokens", "cached_tokens"):
        value = usage.get(key)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            totals[key] = totals.get(key, 0) + value
            added = True
    return added


def _overlap_text(ivals, a, b):
    if not isinstance(a, (int, float)) or not isinstance(b, (int, float)):
        return ""
    return " ".join(text for (s, e, text) in ivals if e > a and s < b)


def produce_finished_texts(cards, gloss, ivals, arc, episode, model, settings, key_env, cache, offset_s=0.0):
    """(finished, refs, stats, meta) for every card, mirroring production's repair flow."""
    finished = [None] * len(cards)
    refs = [""] * len(cards)
    meta = []
    rec = qc.Recorder()
    seen = repair.seen_words([c.get("text", "") for c in cards if isinstance(c, dict)] + [t for _s, _e, t in ivals])
    stats = {
        "targets": 0,
        "model_targets": 0,
        "repaired": 0,
        "reused": 0,
        "called": 0,
        "errors": 0,
        "empties": 0,
        "no_duration": 0,
        "usage_missing": 0,
        "wall_time_s": 0.0,
        "prompt_tokens": 0,
        "completion_tokens": 0,
        "cached_tokens": 0,
        "replies_with_usage": 0,
    }
    shifted = [(s - offset_s, e - offset_s, text) for s, e, text in ivals]
    name_entries = repair.reference_name_entries(gloss)
    for i, card in enumerate(cards):
        card = card if isinstance(card, dict) else {}
        orig = card.get("text", "") if isinstance(card.get("text", ""), str) else ""
        prev_text = finished[i - 1] if i > 0 and isinstance(finished[i - 1], str) else ""
        next_text = cards[i + 1].get("text", "") if i + 1 < len(cards) and isinstance(cards[i + 1], dict) else ""
        if not isinstance(next_text, str):
            next_text = ""
        a = card.get("source_start", card.get("start"))
        b = card.get("source_end", card.get("end"))
        if hallucination.bad_source_window(card, rec=rec) or not isinstance(a, (int, float)) or not isinstance(b, (int, float)):
            ref_for_prompt = ""
        else:
            ref_for_prompt = repair.overlap_ref(ivals, a, b)
        ref_for_score = _overlap_text(ivals, a, b)
        refs[i] = ref_for_score
        target = repair.is_target(card, gloss)
        by_reference = not target and repair.is_reference_target(card, shifted, name_entries)
        if by_reference:
            target = True
            ref_for_prompt = repair.overlap_ref(shifted, a, b)
        if target:
            stats["targets"] += 1
        meta.append(
            {
                "target": target,
                "model_target": False,
                "admitted": False,
                "reused": False,
                "error": False,
                "empty": False,
                "reference_name": by_reference,
            }
        )
        if not target or repair.skips_unanchored(ref_for_prompt, gloss):
            finished[i] = orig
            continue
        stats["model_targets"] += 1
        meta[-1]["model_target"] = True
        prompt = repair.build_prompt(orig, ref_for_prompt, gloss, prev_text, next_text, arc, episode, seen)
        key = request_key(model, prompt, settings)
        entry = cache.get(key)
        if entry is not None:
            reply = entry["reply"]
            latency = float(entry.get("latency_s") or 0.0)
            usage = entry.get("usage")
            stats["reused"] += 1
            meta[-1]["reused"] = True
        else:
            _ensure_key(key_env)
            reply, latency, usage = call_model(model, prompt, settings, key_env)
            stats["called"] += 1
            if isinstance(reply, str) and not reply.startswith("<ERROR"):
                cache.put(
                    key,
                    {
                        "key": key,
                        "model": model,
                        "reply": reply,
                        "usage": usage,
                        "latency_s": round(float(latency), 4),
                        "created": time.time(),
                        "request": {
                            "model": model,
                            "url": settings.get("url"),
                            "max_tokens": settings.get("max_tokens"),
                            "temperature": settings.get("temperature", 0.0),
                            "extra_body": settings.get("extra_body") or {},
                            "prompt_sha256": hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
                        },
                    },
                )
        if isinstance(reply, str) and reply.startswith("<ERROR"):
            stats["errors"] += 1
            meta[-1]["error"] = True
        elif isinstance(reply, str) and reply.startswith("<EMPTY"):
            stats["empties"] += 1
            meta[-1]["empty"] = True
        stats["wall_time_s"] += float(latency or 0.0)
        if isinstance(usage, dict):
            stats["replies_with_usage"] += 1
            _add_usage(stats, usage)
        else:
            stats["usage_missing"] += 1
        if not isinstance(reply, str) or not reply.strip() or reply.startswith(("<ERROR", "<EMPTY")):
            finished[i] = orig
            continue
        new = glossary.correct(reply, gloss)[0]
        dur = (card.get("end", 0) or 0) - (card.get("start", 0) or 0)
        if not isinstance(dur, (int, float)) or dur <= 0:
            stats["no_duration"] += 1
            finished[i] = orig
            continue
        admitted = repair.accept_repair(orig, new, ref_for_prompt, dur, gloss, prev_text)
        if admitted:
            finished[i] = new
            stats["repaired"] += 1
            meta[-1]["admitted"] = True
        else:
            finished[i] = orig
    return finished, refs, stats, meta


def estimate_cost_usd(stats, price):
    prompt = stats.get("prompt_tokens") or 0
    completion = stats.get("completion_tokens") or 0
    cached = min(prompt, stats.get("cached_tokens") or 0)
    uncached = max(0, prompt - cached)
    return (uncached * price["input"] + cached * price["cached_input"] + completion * price["output"]) / 1_000_000


def _tokens_block(stats):
    prompt = stats.get("prompt_tokens") or 0
    completion = stats.get("completion_tokens") or 0
    return {
        "prompt_tokens": prompt,
        "completion_tokens": completion,
        "cached_tokens": stats.get("cached_tokens") or 0,
        "total": prompt + completion,
    }


def measure_source(source, model, settings, key_env, cache, price):
    """Score one source and return its report block plus per-card detail rows."""
    sid = source["id"]
    for field in ("conf", "glossary", "reference", "name_list"):
        if not source.get(field):
            hint = " (draft one with draft-names)" if field == "name_list" else ""
            _die(f"source {sid!r} has no {field!r}{hint}")
        if not os.path.exists(source[field]):
            _die(f"source {sid!r}: {field} file {source[field]!r} does not exist")
    try:
        cards = json.load(open(source["conf"], encoding="utf-8"))
    except (OSError, ValueError) as e:
        _die(f"source {sid!r}: cannot read conf {source['conf']!r} ({type(e).__name__})")
    if not isinstance(cards, list) or not all(isinstance(c, dict) and isinstance(c.get("text"), str) for c in cards):
        _die(f"source {sid!r}: {source['conf']!r} is not a conf.json list of text rows")
    try:
        raw_gloss = json.load(open(source["glossary"], encoding="utf-8"))
    except (OSError, ValueError) as e:
        _die(f"source {sid!r}: cannot read glossary {source['glossary']!r} ({type(e).__name__})")
    if not isinstance(raw_gloss, dict):
        _die(f"source {sid!r}: {source['glossary']!r} is not a glossary JSON object")
    gloss = glossary.load_dict(raw_gloss)
    entries = load_name_list(source["name_list"])
    raw_ivals, reference_tracks = load_reference_tracks(source["reference"])
    offset_s = float(source.get("reference_offset_s") or 0.0)
    unique_ivals = dedupe_reference_intervals(raw_ivals)
    scoring_ivals = [(s - offset_s, e - offset_s, text) for s, e, text in unique_ivals]
    video = source.get("video") or source["reference"]
    arc = glossary.arc_for(video)
    episode = ordering.episode_key(video)
    finished, _refs, stats, meta = produce_finished_texts(
        cards, gloss, raw_ivals, arc, episode, model, settings, key_env, cache, offset_s=offset_s
    )
    scoring_refs = []
    for card in cards:
        card = card if isinstance(card, dict) else {}
        a = card.get("source_start", card.get("start"))
        b = card.get("source_end", card.get("end"))
        scoring_refs.append(_overlap_text(scoring_ivals, a, b))
    counts, details = score_cards(cards, finished, scoring_refs, entries, ivals=scoring_ivals)
    for row, m in zip(details, meta, strict=True):
        row.update({k: m[k] for k in ("target", "model_target", "admitted", "reused", "error", "empty", "reference_name")})
    ref_lines = [text for _, _, text in unique_ivals]
    coverage = coverage_report(ref_lines, entries)
    mismatches = reference_mismatches(gloss, ref_lines)
    detected_offset, misaligned, alignment_note = reference_alignment(cards, unique_ivals, offset_s)
    ends = [c.get("end") for c in cards if isinstance(c.get("end"), (int, float)) and not isinstance(c.get("end"), bool)]
    duration = max(ends) if ends else 0.0
    if duration <= 0 and raw_ivals:
        duration = max(e for _, e, _ in raw_ivals)
    scale = (EPISODE_SECONDS / duration) if duration and duration > 0 else 1.0
    tokens = _tokens_block(stats)
    calls = stats["called"] + stats["reused"]
    cost = None if (calls > 0 and stats["replies_with_usage"] == 0) else estimate_cost_usd(stats, price)
    per_22min = {
        "wall_time_s": stats["wall_time_s"] * scale,
        "tokens": tokens["total"] * scale,
        "prompt_tokens": tokens["prompt_tokens"] * scale,
        "completion_tokens": tokens["completion_tokens"] * scale,
        "cached_tokens": tokens["cached_tokens"] * scale,
        "estimated_cost_usd": (cost * scale) if cost is not None else None,
    }
    report = {
        "id": sid,
        "conf": source["conf"],
        "glossary": source["glossary"],
        "reference": source["reference"],
        "name_list": source["name_list"],
        "name_list_sha256": _file_sha256(source["name_list"]),
        "reference_offset_s": offset_s,
        "reference_offset_stated": bool(source.get("reference_offset_stated")),
        "reference_tracks_used": reference_tracks,
        "reference_detected_offset_s": detected_offset,
        "reference_misaligned": misaligned,
        "reference_alignment_note": alignment_note,
        "cards": len(cards),
        "targets": stats["targets"],
        "model_targets": stats["model_targets"],
        "repaired": stats["repaired"],
        "errors": stats["errors"],
        "empties": stats["empties"],
        "no_duration": stats["no_duration"],
        "counts": counts,
        "coverage": coverage,
        "mismatch": {"flagged": bool(mismatches), "details": mismatches},
        "episode_duration_s": duration,
        "per_22min_scale": scale,
        "wall_time_s": stats["wall_time_s"],
        "tokens": tokens,
        "estimated_cost_usd": cost,
        "per_22min": per_22min,
        "replies": {"reused": stats["reused"], "called": stats["called"]},
        "replies_with_usage": stats["replies_with_usage"],
        "replies_without_usage": stats["usage_missing"],
    }
    return report, details


def _sum_counts(counts_list):
    total = dict.fromkeys(ALL_COUNT_FIELDS, 0)
    for counts in counts_list:
        for field in ALL_COUNT_FIELDS:
            total[field] += counts.get(field, 0)
    return total


def _pooled_report(sources):
    srcs = list(sources.values())
    total_ref = sum(s["coverage"]["reference_names"] for s in srcs)
    total_cov = sum(s["coverage"]["covered_names"] for s in srcs)
    uncovered = []
    for s in srcs:
        for name in s["coverage"]["uncovered"]:
            if name not in uncovered:
                uncovered.append(name)
    n = len(srcs)
    pooled = {
        "sources": n,
        "counts": _sum_counts([s["counts"] for s in srcs]),
        "coverage": {
            "reference_names": total_ref,
            "covered_names": total_cov,
            "coverage": (total_cov / total_ref) if total_ref else None,
            "uncovered": uncovered,
        },
        "mismatch": {
            "flagged": any(s["mismatch"]["flagged"] for s in srcs),
            "sources_flagged": [s["id"] for s in srcs if s["mismatch"]["flagged"]],
        },
        "episode_duration_s": sum(s["episode_duration_s"] for s in srcs),
        "wall_time_s": sum(s["wall_time_s"] for s in srcs),
        "run_wall_time_s": sum(s.get("run_wall_time_s", 0.0) for s in srcs),
        "tokens": {
            "prompt_tokens": sum(s["tokens"]["prompt_tokens"] for s in srcs),
            "completion_tokens": sum(s["tokens"]["completion_tokens"] for s in srcs),
            "cached_tokens": sum(s["tokens"]["cached_tokens"] for s in srcs),
            "total": sum(s["tokens"]["total"] for s in srcs),
        },
        "estimated_cost_usd": None
        if any(s["estimated_cost_usd"] is None for s in srcs)
        else sum(s["estimated_cost_usd"] for s in srcs),
        "replies": {
            "reused": sum(s["replies"]["reused"] for s in srcs),
            "called": sum(s["replies"]["called"] for s in srcs),
        },
    }
    pooled["per_22min"] = {
        "wall_time_s": (sum(s["per_22min"]["wall_time_s"] for s in srcs) / n) if n else 0.0,
        "tokens": (sum(s["per_22min"]["tokens"] for s in srcs) / n) if n else 0.0,
        "estimated_cost_usd": None
        if any(s["per_22min"]["estimated_cost_usd"] is None for s in srcs)
        else ((sum(s["per_22min"]["estimated_cost_usd"] for s in srcs) / n) if n else 0.0),
    }
    return pooled


def _parse_extra_body(raw):
    if not raw:
        return {}
    try:
        extra = json.loads(raw)
    except ValueError as e:
        _die(f"--extra-body is not valid JSON: {e}")
    if not isinstance(extra, dict):
        _die("--extra-body must be a JSON object")
    return extra


def _price_from_args(args):
    price = dict(DEFAULT_PRICE_USD_PER_MTOK)
    if args.input_price_per_mtok is not None:
        price["input"] = float(args.input_price_per_mtok)
    if args.output_price_per_mtok is not None:
        price["output"] = float(args.output_price_per_mtok)
    if args.cached_input_price_per_mtok is not None:
        price["cached_input"] = float(args.cached_input_price_per_mtok)
    return price


def _write_json(path, payload):
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
        f.write("\n")


def _write_text(path, text):
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def _write_detail(path, details):
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for row in details:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def run_measurement(args):
    sources = load_sources(args.sources)
    if not sources:
        _die("the sources manifest is empty")
    wordlist = glossary.wordlist_status()
    if wordlist == "missing":
        if not args.allow_missing_wordlist:
            _die(
                f"word list {glossary.WORDLIST_PATH} cannot be read, so line selection would not match production "
                "(install wamerican, set WORDLIST_PATH, or pass --allow-missing-wordlist)"
            )
        print(f"name_accuracy: {NO_WORDLIST_NOTE}", file=sys.stderr, flush=True)
    settings = {
        "url": args.openai_url,
        "max_tokens": args.max_tokens,
        "temperature": 0.0,
        "extra_body": _parse_extra_body(args.extra_body),
        "delay": args.delay,
    }
    price = _price_from_args(args)
    cache_path = args.replies or (os.path.splitext(args.report)[0] + ".replies.jsonl")
    cache = ReplyCache(cache_path)
    report = {
        "tool": "name_accuracy",
        "schema": 1,
        "scoring_version": SCORING_VERSION,
        "created": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "model": args.model,
        "wordlist": wordlist,
        "settings": {
            "url": settings["url"],
            "max_tokens": settings["max_tokens"],
            "temperature": settings["temperature"],
            "extra_body": settings["extra_body"],
            "delay": settings["delay"],
            "key_env": args.key_env,
        },
        "price_usd_per_mtok": price,
        "price_note": PRICE_NOTE,
        "coverage_note": COVERAGE_NOTE,
        "episode_seconds": EPISODE_SECONDS,
        "replies_cache": cache_path,
        "sources": {},
        "pooled": {},
    }
    details = []
    started = time.monotonic()
    reused_total = called_total = 0
    try:
        for source in sources:
            t0 = time.monotonic()
            src_report, src_details = measure_source(source, args.model, settings, args.key_env, cache, price)
            src_report["run_wall_time_s"] = time.monotonic() - t0
            report["sources"][source["id"]] = src_report
            details.extend({"source": source["id"], **row} for row in src_details)
            reused_total += src_report["replies"]["reused"]
            called_total += src_report["replies"]["called"]
    finally:
        cache.close()
    report["run_wall_time_s"] = time.monotonic() - started
    report["replies"] = {"reused": reused_total, "called": called_total}
    report["pooled"] = _pooled_report(report["sources"])
    if args.compare:
        report["comparison"] = compare_reports(_load_report(args.compare), report)
    _write_json(args.report, report)
    if args.markdown:
        _write_text(args.markdown, format_markdown(report) + "\n")
    if args.detail:
        _write_detail(args.detail, details)
    print(format_markdown(report))
    if args.compare:
        print()
        print(format_comparison_markdown(report["comparison"]))
    return report


def draft_name_list(lines, source_id=""):
    candidates, counts = reference_name_candidates(lines)
    return {
        "source": source_id,
        "draft": True,
        "note": (
            "Drafted from the reference track; check the names and aliases before using. "
            "Aliases are the spellings the reference uses."
        ),
        "names": [{"name": cand, "aliases": [cand], "reference_count": counts.get(cand, 0)} for cand in candidates],
    }


def draft_names_command(args):
    sources = load_sources(args.sources)
    for source in sources:
        if args.out_dir:
            target = os.path.join(args.out_dir, source["id"] + NAME_LIST_FILE_SUFFIX)
        elif source.get("name_list"):
            target = source["name_list"]
        else:
            _die(f"source {source['id']!r} has no name_list and --out-dir was not given")
        if os.path.exists(target) and not args.force:
            print(f"{target} already exists; leaving it (--force to overwrite)")
            continue
        ivals = load_reference_intervals(source["reference"])
        doc = draft_name_list([text for _, _, text in ivals], source["id"])
        _write_json(target, doc)
        print(f"drafted {len(doc['names'])} name(s) -> {target}")


def _scope_metrics(scope_report):
    if not isinstance(scope_report, dict):
        return {}
    counts = scope_report.get("counts") or {}
    per22 = scope_report.get("per_22min") or {}
    coverage = scope_report.get("coverage") or {}
    return {
        "names_right": counts.get("names_right"),
        "names_wrong": counts.get("names_wrong"),
        "names_added_not_spoken": counts.get("names_added_not_spoken"),
        "net": counts.get("net"),
        "coverage": coverage.get("coverage"),
        "wall_time_s_per_22min": per22.get("wall_time_s"),
        "tokens_per_22min": per22.get("tokens"),
        "estimated_cost_usd_per_22min": per22.get("estimated_cost_usd"),
    }


def _delta(old, new):
    if (
        isinstance(old, (int, float))
        and isinstance(new, (int, float))
        and not isinstance(old, bool)
        and not isinstance(new, bool)
    ):
        return round(new - old, 6)
    return None


def _report_scoring_version(report):
    version = report.get("scoring_version") if isinstance(report, dict) else None
    if isinstance(version, int) and not isinstance(version, bool):
        return version
    return LEGACY_SCORING_VERSION


def compare_reports(old, new):
    old_version, new_version = _report_scoring_version(old), _report_scoring_version(new)
    if old_version != new_version:
        _die(f"cannot compare reports from different scoring versions ({old_version} vs {new_version})")
    old_sources = old.get("sources") if isinstance(old, dict) else {}
    new_sources = new.get("sources") if isinstance(new, dict) else {}
    old_sources = old_sources if isinstance(old_sources, dict) else {}
    new_sources = new_sources if isinstance(new_sources, dict) else {}
    scopes = {}
    for sid in sorted(set(old_sources) | set(new_sources)):
        om, nm = _scope_metrics(old_sources.get(sid)), _scope_metrics(new_sources.get(sid))
        scopes[sid] = {
            metric: {"old": om.get(metric), "new": nm.get(metric), "delta": _delta(om.get(metric), nm.get(metric))}
            for metric in COMPARE_METRICS
        }
    om = _scope_metrics(old.get("pooled") if isinstance(old, dict) else None)
    nm = _scope_metrics(new.get("pooled") if isinstance(new, dict) else None)
    scopes["POOLED"] = {
        metric: {"old": om.get(metric), "new": nm.get(metric), "delta": _delta(om.get(metric), nm.get(metric))}
        for metric in COMPARE_METRICS
    }
    return {
        "model": {
            "old": old.get("model") if isinstance(old, dict) else None,
            "new": new.get("model") if isinstance(new, dict) else None,
        },
        "scoring_version": {"old": old_version, "new": new_version},
        "scopes": scopes,
    }


def _load_report(path):
    try:
        data = json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError) as e:
        _die(f"cannot read report {path!r} ({type(e).__name__})")
    if not isinstance(data, dict) or not isinstance(data.get("sources"), dict):
        _die(f"{path!r} is not a name_accuracy report")
    return data


def compare_command(args):
    comparison = compare_reports(_load_report(args.old), _load_report(args.new))
    if args.json:
        _write_json(args.json, comparison)
    if args.markdown:
        _write_text(args.markdown, format_comparison_markdown(comparison) + "\n")
    print(format_comparison_markdown(comparison))
    return comparison


def _fmt_num(value, digits=2):
    if value is None:
        return "n/a"
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, int):
        return str(value)
    return f"{value:.{digits}f}"


def _fmt_coverage(cov):
    if not cov or not cov.get("reference_names"):
        return "n/a"
    return f"{cov['covered_names']}/{cov['reference_names']} ({cov['coverage'] * 100:.1f}%)"


def _escape_md_cell(text):
    return str(text).replace("|", "\\|")


def format_markdown(report):
    lines = ["# Name accuracy in the finished subtitle", ""]
    if report.get("wordlist") == "missing":
        lines += [NO_WORDLIST_NOTE, ""]
    lines.append(f"- model: `{report.get('model')}`")
    lines.append(f"- scoring version: {report.get('scoring_version', LEGACY_SCORING_VERSION)}")
    settings = report.get("settings") or {}
    lines.append(
        f"- settings: url={settings.get('url')} max_tokens={settings.get('max_tokens')} "
        f"temperature={settings.get('temperature')} "
        f"extra_body={json.dumps(settings.get('extra_body') or {}, ensure_ascii=False)} "
        f"key_env={settings.get('key_env')}"
    )
    replies = report.get("replies") or {}
    lines.append(
        f"- replies: reused={replies.get('reused', 0)} called={replies.get('called', 0)} (cache: {report.get('replies_cache')})"
    )
    lines.append(f"- run wall time: {_fmt_num(report.get('run_wall_time_s'), 1)} s")
    price = report.get("price_usd_per_mtok") or {}
    lines.append(
        f"- estimated cost prices (USD per million tokens): input={price.get('input')} "
        f"cached_input={price.get('cached_input')} output={price.get('output')}"
    )
    lines.append(f"- {report.get('price_note')}")
    lines.append("")
    lines.append("## Per source and pooled")
    lines.append("")
    lines.append(
        "| scope | cards | targets | names right | names wrong | added not spoken | fixed | broken | inserted | "
        "missed | unchanged-correct | net | coverage | mismatch |"
    )
    lines.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |")

    def count_row(scope, s, cards):
        c = s.get("counts") or {}
        mismatch = "yes" if (s.get("mismatch") or {}).get("flagged") else "no"
        lines.append(
            f"| {scope} | {cards} | {s.get('targets', 'n/a')} | {c.get('names_right', 0)} | {c.get('names_wrong', 0)} | "
            f"{c.get('names_added_not_spoken', 0)} | {c.get('fixed', 0)} | {c.get('broken', 0)} | {c.get('inserted', 0)} | "
            f"{c.get('missed', 0)} | {c.get('unchanged_correct', 0)} | {c.get('net', 0)} | "
            f"{_fmt_coverage(s.get('coverage'))} | {mismatch} |"
        )

    for sid, s in sorted((report.get("sources") or {}).items()):
        count_row(sid, s, s.get("cards", "n/a"))
    pooled = report.get("pooled") or {}
    count_row("pooled", pooled, "n/a")
    lines.append("")
    lines.append("## Coverage and reference spelling")
    lines.append("")
    lines.append(f"- {report.get('coverage_note')}")
    for sid, s in sorted((report.get("sources") or {}).items()):
        cov = s.get("coverage") or {}
        uncovered = cov.get("uncovered") or []
        lines.append(
            f"- **{sid}**: coverage {_fmt_coverage(cov)}" + (f"; uncovered: {', '.join(uncovered)}" if uncovered else "")
        )
        for detail in (s.get("mismatch") or {}).get("details") or []:
            lines.append(f"  - MISMATCH: reference spells show name `{detail.get('show')}` as `{detail.get('reference')}`")
    lines.append("")
    lines.append("## Reference track timing")
    lines.append("")
    lines.append("- Offset used is seconds the reference cues sit later than the cards (subtracted from cue times).")
    lines.append("")
    lines.append("| scope | offset used s | detected offset s | alignment |")
    lines.append("| --- | ---: | ---: | --- |")
    for sid, s in sorted((report.get("sources") or {}).items()):
        note = _escape_md_cell(s.get("reference_alignment_note") or "")
        if s.get("reference_misaligned"):
            note = "MISALIGNED: " + note
        lines.append(
            f"| {sid} | {_fmt_num(s.get('reference_offset_s', 0.0), 1)} | "
            f"{_fmt_num(s.get('reference_detected_offset_s'), 1)} | {note} |"
        )
    lines.append("")
    lines.append("## Reference tracks used")
    lines.append("")
    for sid, s in sorted((report.get("sources") or {}).items()):
        tracks = s.get("reference_tracks_used") or []
        labels = []
        for track in tracks:
            title = track.get("title") or "(untitled)"
            if track.get("index") is None:
                labels.append(str(title))
            else:
                labels.append(f"#{track.get('index')} `{title}`")
        lines.append(f"- **{sid}**: " + (", ".join(labels) if labels else "n/a"))
    lines.append("")
    lines.append("## Wall time, tokens and estimated cost per 22-minute episode")
    lines.append("")
    lines.append(
        "| scope | episode min | wall s | run wall s | prompt tok | completion tok | cached tok | cost USD | "
        "per 22-min wall s | per 22-min tokens | per 22-min cost USD | replies reused | replies called |"
    )
    lines.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")

    def cost_row(scope, s):
        tok = s.get("tokens") or {}
        p22 = s.get("per_22min") or {}
        rep = s.get("replies") or {}
        minutes = (s.get("episode_duration_s") or 0) / 60.0
        lines.append(
            f"| {scope} | {_fmt_num(minutes, 2)} | {_fmt_num(s.get('wall_time_s'), 2)} | "
            f"{_fmt_num(s.get('run_wall_time_s'), 2)} | {tok.get('prompt_tokens', 0)} | "
            f"{tok.get('completion_tokens', 0)} | {tok.get('cached_tokens', 0)} | "
            f"{_fmt_num(s.get('estimated_cost_usd'), 6)} | {_fmt_num(p22.get('wall_time_s'), 2)} | "
            f"{_fmt_num(p22.get('tokens'), 1)} | {_fmt_num(p22.get('estimated_cost_usd'), 6)} | "
            f"{rep.get('reused', 0)} | {rep.get('called', 0)} |"
        )

    for sid, s in sorted((report.get("sources") or {}).items()):
        cost_row(sid, s)
    cost_row("pooled", pooled)
    lines.append("")
    return "\n".join(lines)


def format_comparison_markdown(comparison):
    lines = ["## Comparison (old -> new)", ""]
    model = comparison.get("model") or {}
    if model:
        lines.append(f"- model: `{model.get('old')}` -> `{model.get('new')}`")
        lines.append("")
    lines.append("| scope | metric | old | new | delta |")
    lines.append("| --- | --- | ---: | ---: | ---: |")

    def fmt(value):
        if value is None:
            return "n/a"
        if isinstance(value, float):
            return f"{value:.6f}"
        return str(value)

    for scope, metrics in (comparison.get("scopes") or {}).items():
        for metric in COMPARE_METRICS:
            row = metrics.get(metric) or {}
            lines.append(f"| {scope} | {metric} | {fmt(row.get('old'))} | {fmt(row.get('new'))} | {fmt(row.get('delta'))} |")
    return "\n".join(lines)


def _build_parser():
    ap = argparse.ArgumentParser(description="Measure name accuracy in the finished subtitle (#229).")
    sub = ap.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="run the measurement and write a report")
    run.add_argument("--sources", required=True, help="JSON manifest of sources")
    run.add_argument("--model", default=DEFAULT_MODEL)
    run.add_argument("--openai-url", default=DEFAULT_OPENAI_URL)
    run.add_argument("--key-env", required=True, metavar="NAME", help="NAME of the env var holding the API key")
    run.add_argument("--max-tokens", type=int, default=1024)
    run.add_argument("--extra-body", default="", metavar="JSON", help="JSON object merged into the request body")
    run.add_argument("--delay", type=float, default=0.0, help="seconds between consecutive model calls")
    run.add_argument("--report", required=True, help="JSON report output path")
    run.add_argument("--replies", default="", help="JSONL reply cache path (default: <report>.replies.jsonl)")
    run.add_argument("--markdown", default="", help="also write the markdown report here")
    run.add_argument("--detail", default="", help="write per-card detail JSONL here")
    run.add_argument("--compare", default="", help="compare the new report with this earlier report")
    run.add_argument("--input-price-per-mtok", type=float, default=None)
    run.add_argument("--output-price-per-mtok", type=float, default=None)
    run.add_argument("--cached-input-price-per-mtok", type=float, default=None)
    run.add_argument(
        "--allow-missing-wordlist",
        action="store_true",
        help="run even though the word list cannot be read; the report is marked as unlike production",
    )
    run.set_defaults(func=run_measurement)

    draft = sub.add_parser("draft-names", help="draft frozen per-source name lists from the reference tracks")
    draft.add_argument("--sources", required=True)
    draft.add_argument("--out-dir", default="")
    draft.add_argument("--force", action="store_true", help="overwrite an existing name list")
    draft.set_defaults(func=draft_names_command)

    compare = sub.add_parser("compare", help="compare two measurement reports")
    compare.add_argument("old")
    compare.add_argument("new")
    compare.add_argument("--json", default="")
    compare.add_argument("--markdown", default="")
    compare.set_defaults(func=compare_command)
    return ap


def main(argv=None):
    args = _build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    main()
