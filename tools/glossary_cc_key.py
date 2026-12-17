#!/usr/bin/env python3
"""CC-track answer key for the glossary bake-off (issue #152).

Derives gold labels for verify items from an embedded human English CC subtitle track, and scores an
arm's bake-off results against that key. Synthetic tests only: no real subtitle text is ever stored in
the repository; the CC file is passed as a path.

  python3 tools/glossary_cc_key.py derive --items items.jsonl --cc FILE.srt --show-prefix "One Piece" \\
        --out gold-cc.jsonl --unsure unsure.jsonl
  python3 tools/glossary_cc_key.py score --items items.jsonl --gold gold-cc.jsonl --results FILE [FILE ...]

`derive` looks at each verify item of the show (show starts with --show-prefix) that has candidates and
is not a no-call control. The CC text is cleaned first: cues are split on timecode lines, markup tags
are removed, and music-note lines and lines that are only bracketed sound cues are dropped.

Attestation is about the TERM, not the candidate's other words. A candidate title is ATTESTED when
(a) the term itself occurs in the CC capitalised at a non-sentence-initial position (or, failing that, a
safe spelling variant of the term does), with lowercase not the majority usage, AND (b) the term (or
that safe variant) is a whole word of the title, or the whole title. A safe spelling variant needs 6+
letters on both sides and an edit distance of at most 1 (at most 2 when both have 9+ letters); short
words match exactly or not at all. A generic title word that is not the term never attests.

Outcome, never a guess:
  * one or more candidates are attested -> a gold row accepting every attested candidate, with the best
    one by candidate order as `gold`, and the CC word that attested them in `basis`;
  * no candidate is attested and the term occurs only as an ordinary lowercase word in the CC (lowercase
    is its majority usage and it has no capitalised non-sentence-initial occurrence) -> `none`;
  * anything else (only a sentence-initial capital, the term not in the CC, the term capitalised but not
    a name part of any candidate, a majority-lowercase common word that also occurs capitalised, a near
    spelling variant with no attested candidate) -> one row in the unsure file with the reason.

`score` uses the open-bake-off row shape and canonical-answer convention (`glossary_score.load_items`,
`load_results`, `row_pick`, `wilson`): the forward (`order: "fwd"`) result row per item and arm. Gold
items with a title are scored correct when the pick is in `gold_accept`, wrong title when it is another
title, and missed when it is none; gold items with `none` are correct when the pick is none and
over-matched when it is a title. A failed row or a missing row counts as a miss and is listed. An
`explanation` field (explain-mode rows) is ignored. Every count carries a rate with a Wilson 95% interval.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys

sys.path.insert(0, ".")
import glossary_acquire  # noqa: E402
import tools.glossary_score as glossary_score  # noqa: E402

_TAG_RE = re.compile(r"<[^>]*>|\{\\[^}]*\}")
_MUSIC_RE = re.compile(r"[\u2669-\u266f]")  # ♩♪♫♬♭♮♯
_BRACKET_GROUP_RE = re.compile(r"\[[^\]]*\]|\([^)]*\)")
_TRAILING_PUNCT = frozenset(".!?…")
_WORD_RE = re.compile(r"[A-Za-z]+(?:['\u2019\-][A-Za-z]+)*")
_VARIANT_MIN_SIM = 0.85


# ---- CC cleaning ----------------------------------------------------------------------------------


def _srt_blocks(text):
    """Text lines of each SRT cue, split on timecode lines with cue index lines dropped."""
    text = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    lines = [ln.strip() for ln in text.split("\n")]
    time_idx = [i for i, ln in enumerate(lines) if "-->" in ln]
    if not time_idx:
        for ln in lines:
            if ln and not ln.isdigit():
                yield ln
        return
    index_lines = set()
    for i in time_idx:
        j = i - 1
        while j >= 0 and not lines[j]:
            j -= 1
        if j >= 0 and lines[j].isdigit():
            index_lines.add(j)
    for k, i in enumerate(time_idx):
        end = time_idx[k + 1] if k + 1 < len(time_idx) else len(lines)
        body = [lines[j] for j in range(i + 1, end) if lines[j] and "-->" not in lines[j] and j not in index_lines]
        if body:
            yield " ".join(body)


def _is_sound_cue(line):
    """True when removing bracket/parenthesis groups leaves only whitespace and trailing punctuation."""
    rest, n = _BRACKET_GROUP_RE.subn("", line)
    if not n:
        return False
    rest = rest.lstrip()
    return all(c in _TRAILING_PUNCT for c in rest)


def clean_cc(text):
    """Cleaned CC lines: tags gone, music-note and bracket-only sound-cue cues dropped."""
    out = []
    for line in _srt_blocks(text):
        line = _TAG_RE.sub("", line)
        line = re.sub(r"\s+", " ", line).strip()
        if not line or _MUSIC_RE.search(line) or _is_sound_cue(line):
            continue
        out.append(line)
    return out


# ---- text matching --------------------------------------------------------------------------------


def _words(s):
    return _WORD_RE.findall(s or "")


def _tokens_key(tokens):
    return tuple(t.casefold() for t in tokens)


def _sentence_initial(text, start):
    line_start = text.rfind("\n", 0, start) + 1
    prefix = text[line_start:start]
    core = prefix.strip("\"'“”‘’()[]{}«»—–- \t")
    if not core:
        return True
    return core[-1] in ".!?…"


def _find_occurrences(text, tokens):
    """[(start, capitalised, sentence_initial, hit)] for a word or token phrase."""
    if not tokens:
        return []
    pattern = r"[^A-Za-z\n]+".join(re.escape(t) for t in tokens)
    rx = re.compile(r"(?<![A-Za-z])" + pattern + r"(?![A-Za-z])", re.IGNORECASE)
    out = []
    for m in rx.finditer(text):
        hit = m.group(0)
        first = next((c for c in hit if c.isalpha()), "")
        out.append((m.start(), first.isupper(), _sentence_initial(text, m.start()), hit))
    return out


def _usage(text, tokens):
    occ = _find_occurrences(text, tokens)
    cap = [o for o in occ if o[1]]
    lower = [o for o in occ if not o[1]]
    cap_non_initial = [o for o in cap if not o[2]]
    return {
        "any": bool(occ),
        "cap": len(cap),
        "lower": len(lower),
        "cap_non_initial": len(cap_non_initial),
        "sentence_initial_only": bool(cap) and not cap_non_initial,
        "attested": bool(cap_non_initial) and len(lower) <= len(cap),
        "attesting": cap_non_initial[0][3] if cap_non_initial else None,
    }


def _word_index(text):
    """casefold token -> capitalised/lowercase counts and first non-initial capitalised form."""
    stats = {}
    for m in _WORD_RE.finditer(text):
        tok = m.group(0)
        key = tok.casefold()
        st = stats.setdefault(key, {"cap": 0, "lower": 0, "non_initial_cap": 0, "form": None})
        first = next((c for c in tok if c.isalpha()), "")
        if first.isupper():
            st["cap"] += 1
            if not _sentence_initial(text, m.start()):
                st["non_initial_cap"] += 1
                if st["form"] is None:
                    st["form"] = tok
        else:
            st["lower"] += 1
    return stats


def _letters(s):
    return re.sub(r"[^A-Za-z]", "", s)


def _edit_distance(a, b):
    if a == b:
        return 0
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[len(b)]


def _safe_variant(a, b):
    """A safe spelling variant: 6+ letters on both sides, edit distance 1 (2 when both 9+)."""
    ra, rb = glossary_acquire.reduce_form(a), glossary_acquire.reduce_form(b)
    if not ra or not rb or ra == rb:
        return False
    na, nb = len(_letters(ra)), len(_letters(rb))
    if na < 6 or nb < 6:
        return False
    limit = 2 if (na >= 9 and nb >= 9) else 1
    if abs(na - nb) > limit:
        return False
    return _edit_distance(ra, rb) <= limit


def _title_part(tw, cw, basis):
    """True when the term (or its safe variant basis word) is a whole word of the title or the whole title."""
    if not cw or not tw:
        return False
    tkey = _tokens_key(tw)
    if _tokens_key(cw) == tkey:
        return True
    n = len(tw)
    for i in range(len(cw) - n + 1):
        if _tokens_key(cw[i : i + n]) == tkey:
            return True
    if len(tw) == 1:
        term_word = tw[0]
        for w in cw:
            lw = w.casefold()
            if lw == term_word.casefold() or (basis and lw == basis.casefold()):
                return True
            if _safe_variant(term_word, w):
                return True
    return False


def _attest_term(text, tw, stats):
    """(basis CC word or None, term exact usage). Variant attestation needs 6+ letters."""
    tu = _usage(text, tw)
    if tu["attested"]:
        return tu["attesting"], tu
    if len(tw) == 1:
        term_word = tw[0]
        for key in sorted(stats):
            st = stats[key]
            if not st["non_initial_cap"] or st["lower"] > st["cap"]:
                continue
            if _safe_variant(term_word, key):
                return st["form"], tu
    return None, tu


_STOPWORDS = frozenset(
    "a an and are as at be but by for from had has have he her him his i if in into is it its me my no "
    "not of on or our out she so that the their them then there these they this those to too up us was we "
    "were what when where which who will with would you your".split()
)


def _near_variant(tw, stats):
    """A capitalised non-initial, non-function CC word similar to a term word, if any."""
    words = [w for w in tw if len(_letters(w)) >= 3]
    if not words:
        return None
    for key in sorted(stats):
        if key in _STOPWORDS or len(_letters(key)) < 3:
            continue
        st = stats[key]
        if not st["non_initial_cap"]:
            continue
        if any(glossary_acquire.similarity(w, key) >= _VARIANT_MIN_SIM for w in words):
            return st["form"]
    return None


# ---- derive ---------------------------------------------------------------------------------------


def derive(items, cc_lines, show_prefix):
    """(gold rows, unsure rows) for the selected verify items. Never guesses."""
    text = "\n".join(cc_lines)
    stats = _word_index(text)
    prefix = (show_prefix or "").casefold()
    gold_rows, unsure_rows = [], []
    for item in items:
        if not isinstance(item, dict) or item.get("stage") != "verify":
            continue
        show = item.get("show") if isinstance(item.get("show"), str) else ""
        if not show.casefold().startswith(prefix):
            continue
        if item.get("no_call") or not item.get("candidates"):
            continue
        term = item.get("term")
        if not isinstance(term, str) or not term.strip():
            continue
        titles = []
        for c in item["candidates"]:
            title = c.get("title") if isinstance(c, dict) else None
            if isinstance(title, str) and title and title not in titles:
                titles.append(title)
        if not titles:
            continue
        base = {"id": item.get("id"), "show": show, "term": term}
        tw = _words(term)
        basis_word, tu = _attest_term(text, tw, stats)
        attested = []
        if basis_word is not None:
            for title in titles:
                if _title_part(tw, _words(title), basis_word):
                    attested.append(title)
        if attested:
            gold_rows.append(
                {
                    **base,
                    "gold": attested[0],
                    "gold_accept": list(attested),
                    "gold_source": "cc",
                    "gold_kind": "attested",
                    "basis": basis_word,
                }
            )
            continue
        if basis_word is None and tu["lower"] > tu["cap"] and tu["cap_non_initial"] == 0 and tu["lower"] > 0:
            gold_rows.append(
                {
                    **base,
                    "gold": "none",
                    "gold_accept": [],
                    "gold_source": "cc",
                    "gold_kind": "lowercase",
                    "basis": term.lower(),
                }
            )
            continue
        if tu["cap_non_initial"] > 0 or basis_word is not None:
            if basis_word is not None and basis_word.casefold() != term.casefold():
                reason = f"spelling variant {basis_word!r} of the term occurs in the CC but is not a name part of any candidate"
            elif tu["lower"] > tu["cap"]:
                reason = f"term {term!r} is mostly lowercase in the CC (common word) despite a capitalised occurrence"
            elif basis_word is not None:
                reason = f"term occurs in the CC but is not a name part of any candidate ({term!r})"
            else:
                reason = f"term occurs capitalised in the CC but no candidate is attested ({term!r})"
        elif tu["cap"] and tu["cap_non_initial"] == 0:
            reason = f"only a sentence-initial capital in the CC ({term!r})"
        else:
            variant = _near_variant(tw, stats)
            if variant:
                reason = f"near spelling variant {variant!r} does not match the term (no attested candidate)"
            else:
                reason = "term not in the CC"
        unsure_rows.append({**base, "reason": reason})
    return gold_rows, unsure_rows


# ---- score ----------------------------------------------------------------------------------------


def load_gold(path):
    rows = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if isinstance(r, dict) and isinstance(r.get("id"), str) and isinstance(r.get("gold"), str):
                rows.append(r)
    return rows


def _accept(gold_row):
    if isinstance(gold_row.get("gold_accept"), list):
        return {a.casefold() for a in gold_row["gold_accept"] if isinstance(a, str)}
    return {gold_row["gold"].casefold()}


def _stat(k, n):
    return {"k": k, "n": n, "rate": (k / n) if n else None, "wilson": glossary_score.wilson(k, n)}


def score_report(items, gold_rows, rows):
    """Per-arm counts and Wilson rates over the gold items, from forward result rows."""
    valid_ids = {i["id"] for i in items if isinstance(i, dict) and isinstance(i.get("id"), str)}
    gold_by_id = {}
    for g in gold_rows:
        if g["id"] in valid_ids:
            gold_by_id[g["id"]] = g
    order = [g["id"] for g in gold_rows if g["id"] in gold_by_id]
    order = list(dict.fromkeys(order))
    arms = sorted({arm for (_, arm, _) in rows})
    report = {"n_gold": len(order), "arms": {}}
    for arm in arms:
        counts = {"correct": 0, "wrong_title": 0, "missed": 0, "over_matched": 0}
        failed, missing = [], []
        for gid in order:
            gold_row = gold_by_id[gid]
            row = rows.get((gid, arm, "fwd"))
            if row is None:
                missing.append(gid)
                counts["missed"] += 1
                continue
            pick = glossary_score.row_pick(row)
            if pick is None:
                failed.append(gid)
                counts["missed"] += 1
                continue
            gold_none = gold_row["gold"].casefold() == "none"
            if gold_none:
                if pick.title:
                    counts["over_matched"] += 1
                else:
                    counts["correct"] += 1
            elif not pick.title:
                counts["missed"] += 1
            elif pick.title.casefold() in _accept(gold_row):
                counts["correct"] += 1
            else:
                counts["wrong_title"] += 1
        n = len(order)
        report["arms"][arm] = {
            "n": n,
            **counts,
            "failed": failed,
            "missing": missing,
            "accuracy": _stat(counts["correct"], n),
            "wrong_title_rate": _stat(counts["wrong_title"], n),
            "missed_rate": _stat(counts["missed"], n),
            "over_matched_rate": _stat(counts["over_matched"], n),
        }
    return report


def _rate_cell(stat):
    if stat["n"] == 0 or stat["rate"] is None:
        return "n/a (n=0)"
    w = stat["wilson"]
    ci = "" if w is None else f" [{w[0]:.2f}, {w[1]:.2f}]"
    return f"{100 * stat['rate']:.1f}% ({stat['k']}/{stat['n']}){ci}"


def render_markdown(report):
    lines = [
        "## CC answer-key scores",
        "",
        f"Gold items: {report['n_gold']}. A failed or missing row counts as a miss. "
        "Rates carry Wilson 95% intervals in brackets.",
        "",
        "| arm | n | correct | wrong title | missed | over-matched | accuracy | wrong-title rate "
        "| missed rate | over-matched rate |",
        "| --- | ---: | ---: | ---: | ---: | ---: | --- | --- | --- | --- |",
    ]
    for arm in sorted(report["arms"]):
        m = report["arms"][arm]
        lines.append(
            "| "
            + " | ".join(
                [
                    arm,
                    str(m["n"]),
                    str(m["correct"]),
                    str(m["wrong_title"]),
                    str(m["missed"]),
                    str(m["over_matched"]),
                    _rate_cell(m["accuracy"]),
                    _rate_cell(m["wrong_title_rate"]),
                    _rate_cell(m["missed_rate"]),
                    _rate_cell(m["over_matched_rate"]),
                ]
            )
            + " |"
        )
    lines += ["", "### Failed or missing rows", ""]
    listed = False
    for arm in sorted(report["arms"]):
        m = report["arms"][arm]
        if m["failed"]:
            listed = True
            lines.append(f"- {arm} failed: {', '.join(m['failed'])}")
        if m["missing"]:
            listed = True
            lines.append(f"- {arm} missing: {', '.join(m['missing'])}")
    if not listed:
        lines.append("None.")
    return "\n".join(lines) + "\n"


# ---- CLI ------------------------------------------------------------------------------------------


def cmd_derive(a):
    items = glossary_score.load_items(a.items)
    with open(a.cc, encoding="utf-8", errors="replace") as f:
        cc_lines = clean_cc(f.read())
    gold_rows, unsure_rows = derive(items, cc_lines, a.show_prefix)
    try:
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        with open(a.out, "w", encoding="utf-8", newline="\n") as f:
            for row in gold_rows:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        os.makedirs(os.path.dirname(os.path.abspath(a.unsure)), exist_ok=True)
        with open(a.unsure, "w", encoding="utf-8", newline="\n") as f:
            for row in unsure_rows:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
    except OSError as e:
        print(f"derive: cannot write the output: {e.strerror or type(e).__name__}", file=sys.stderr)
        return 1
    n_titles = sum(1 for r in gold_rows if r["gold"] != "none")
    n_none = len(gold_rows) - n_titles
    print(f"derive: {len(gold_rows)} gold row(s) ({n_titles} title, {n_none} none), {len(unsure_rows)} unsure row(s)")
    return 0


def cmd_score(a):
    items = glossary_score.load_items(a.items)
    gold_rows = load_gold(a.gold)
    rows = glossary_score.load_results(a.results)
    report = score_report(items, gold_rows, rows)
    print(render_markdown(report), end="")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="CC-track answer key for the glossary bake-off.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    dv = sub.add_parser("derive", help="derive gold labels from a CC subtitle file")
    dv.add_argument("--items", required=True, help="items.jsonl from glossary_bakeoff build-set")
    dv.add_argument("--cc", required=True, help="the embedded human English CC .srt file (never stored in the repo)")
    dv.add_argument("--show-prefix", required=True, help="only verify items whose show starts with this text")
    dv.add_argument("--out", required=True, help="gold-cc.jsonl to write")
    dv.add_argument("--unsure", required=True, help="unsure.jsonl to write (with a reason per row)")
    sc = sub.add_parser("score", help="score bake-off results against the CC gold")
    sc.add_argument("--items", required=True, help="items.jsonl from glossary_bakeoff build-set")
    sc.add_argument("--gold", required=True, help="gold-cc.jsonl from derive")
    sc.add_argument("--results", required=True, nargs="+", metavar="FILE", help="result files from glossary_bakeoff run")
    a = ap.parse_args(argv)
    if a.cmd == "derive":
        for path in (a.items, a.cc):
            if not os.path.isfile(path):
                ap.error(f"{path!r} is not a file")
        return cmd_derive(a)
    for path in (a.items, a.gold, *a.results):
        if not os.path.isfile(path):
            ap.error(f"{path!r} is not a file")
    return cmd_score(a)


if __name__ == "__main__":
    sys.exit(main())
