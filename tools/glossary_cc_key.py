#!/usr/bin/env python3
"""CC-track answer key for the glossary bake-off (issue #152).

Derives gold labels for verify items from an embedded human English CC subtitle track, and scores an
arm's bake-off results against that key. Synthetic tests only: no real subtitle text is ever stored in
the repository; the CC file is passed as a path.

  python3 tools/glossary_cc_key.py derive --items items.jsonl --cc FILE.srt --show-prefix "One Piece" \\
        --out gold-cc.jsonl --unsure unsure.jsonl
  python3 tools/glossary_cc_key.py score --items items.jsonl --gold gold-cc.jsonl --results FILE [FILE ...]

`derive` looks at each verify item of the show (show starts with --show-prefix) that has candidates and
is not a no-call control. The CC text is cleaned first: markup tags are removed, and music-note lines
and lines that are only bracketed sound cues are dropped. A candidate title is ATTESTED when its full
title, or one of its name parts (a word of 3+ letters that starts with a capital) occurs capitalised in
the CC, at least once away from a sentence start, and the CC does not mostly use that word lowercase.

Outcome, never a guess:
  * exactly one candidate is attested AND the item term matches it (equal, a name part of the candidate,
    or a spelling variant of the candidate or one of its name parts; a common lowercase word or a
    truncated prefix that is not a name part does not match) -> a gold row for that title, with the CC
    word that attested it in `basis`;
  * no candidate is attested and the term occurs only as an ordinary lowercase word in the CC (lowercase
    is its majority usage) -> a gold row for `none`;
  * anything else (several conflicting candidates, only a sentence-initial capital, the term not in the
    CC, a near spelling variant with no attested candidate, an ordinary common word as the term) -> one
    row in the unsure file with the reason.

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
_BRACKET_LINE_RE = re.compile(r"^(?:\s*(?:\[[^\]]*\]|\([^)]*\))\s*)+[.!?…]*$")
_WORD_RE = re.compile(r"[A-Za-z]+(?:['\u2019\-][A-Za-z]+)*")
_VARIANT_MIN_SIM = 0.85


# ---- CC cleaning ----------------------------------------------------------------------------------


def _srt_blocks(text):
    """Text lines of each SRT cue, wrapped cue lines joined with a space."""
    text = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    for block in re.split(r"\n\s*\n", text):
        lines = [ln.strip() for ln in block.split("\n") if ln.strip()]
        if not lines:
            continue
        if len(lines) > 1 and lines[0].isdigit() and "-->" in lines[1]:
            lines = lines[2:]
        elif "-->" in lines[0]:
            lines = lines[1:]
        body = [ln for ln in lines if "-->" not in ln]
        if body:
            yield " ".join(body)


def clean_cc(text):
    """Cleaned CC lines: tags gone, music-note and bracket-only sound-cue cues dropped."""
    out = []
    for line in _srt_blocks(text):
        line = _TAG_RE.sub("", line)
        line = re.sub(r"\s+", " ", line).strip()
        if not line or _MUSIC_RE.search(line) or _BRACKET_LINE_RE.match(line):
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
    """[(start, capitalised, sentence_initial)] for a word or token phrase."""
    if not tokens:
        return []
    pattern = r"[^A-Za-z\n]+".join(re.escape(t) for t in tokens)
    rx = re.compile(r"(?<![A-Za-z])" + pattern + r"(?![A-Za-z])", re.IGNORECASE)
    out = []
    for m in rx.finditer(text):
        hit = m.group(0)
        first = next((c for c in hit if c.isalpha()), "")
        out.append((m.start(), first.isupper(), _sentence_initial(text, m.start())))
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
    }


def _name_parts(title):
    """Words of 3+ letters that start with a capital, in title order."""
    return [w for w in _words(title) if len(re.sub(r"[^A-Za-z]", "", w)) >= 3 and w[0].isupper()]


def _attest_candidate(title, text):
    """(basis CC word, None) when attested, else (None, sentence-initial-only needle or None)."""
    needles = [(title, _words(title))]
    needles += [(part, [part]) for part in _name_parts(title)]
    seen = set()
    sentence_hit = None
    for needle, tokens in needles:
        key = _tokens_key(tokens)
        if not key or key in seen:
            continue
        seen.add(key)
        u = _usage(text, tokens)
        if u["attested"]:
            return needle, None
        if u["sentence_initial_only"] and sentence_hit is None:
            sentence_hit = needle
    return None, sentence_hit


def _variant(a, b):
    """A spelling variant of the same name; a truncated prefix is not a variant."""
    ra = glossary_acquire.reduce_form(a)
    rb = glossary_acquire.reduce_form(b)
    if not ra or not rb or ra == rb:
        return False
    if ra.startswith(rb) or rb.startswith(ra):
        return False
    return glossary_acquire.similarity(a, b) >= _VARIANT_MIN_SIM


def _term_matches(term, title, text):
    """(True, None) or (False, reason) under the maintainer's match rule."""
    tw, cw = _words(term), _words(title)
    if not tw:
        return False, "term has no words"
    tu = _usage(text, tw)
    if tu["lower"] > tu["cap"]:
        return False, f"term {term!r} is a common word in the CC (mostly lowercase); common word does not match"
    tkey = _tokens_key(tw)
    if tkey == _tokens_key(cw):
        return True, None
    ckeys = [_tokens_key(cw[i : i + len(tw)]) for i in range(len(cw) - len(tw) + 1)]
    if tkey in ckeys:
        return True, None
    rt, rtitle = glossary_acquire.reduce_form(term), glossary_acquire.reduce_form(title)
    if rt and rt == rtitle:
        return True, None
    if _variant(term, title):
        return True, None
    if len(tw) == 1 and any(_variant(tw[0], part) for part in _name_parts(title)):
        return True, None
    return (
        False,
        f"term {term!r} does not match the attested candidate {title!r}: "
        "not a name part and not a spelling variant (a truncated prefix is not a name part)",
    )


def _near_variant(text, term):
    """A capitalised CC word that is a near spelling variant of a word of the term, if any."""
    words = [w for w in _words(term) if len(w) >= 3]
    if not words:
        return None
    for tok in _words(text):
        if not (tok[0].isupper() or tok.isupper()):
            continue
        if any(_variant(w, tok) for w in words):
            return tok
    return None


# ---- derive ---------------------------------------------------------------------------------------


def derive(items, cc_lines, show_prefix):
    """(gold rows, unsure rows) for the selected verify items. Never guesses."""
    text = "\n".join(cc_lines)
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
        attested, sentence_hits = [], []
        for title in titles:
            basis, sent = _attest_candidate(title, text)
            if basis is not None:
                attested.append((title, basis))
            elif sent:
                sentence_hits.append((title, sent))
        if len(attested) == 1:
            title, basis = attested[0]
            ok, why = _term_matches(term, title, text)
            if ok:
                gold_rows.append(
                    {
                        **base,
                        "gold": title,
                        "gold_accept": [title],
                        "gold_source": "cc",
                        "gold_kind": "attested",
                        "basis": basis,
                    }
                )
            else:
                unsure_rows.append({**base, "reason": why})
            continue
        if len(attested) > 1:
            listed = ", ".join(title for title, _ in attested)
            unsure_rows.append({**base, "reason": f"several conflicting candidates attested: {listed}"})
            continue
        tu = _usage(text, _words(term))
        if tu["lower"] > tu["cap"]:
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
        if sentence_hits:
            title, word = sentence_hits[0]
            reason = f"only a sentence-initial capital in the CC ({word!r} in {title!r})"
        elif tu["sentence_initial_only"] or (tu["cap"] and not tu["cap_non_initial"] and not tu["lower"]):
            reason = f"only a sentence-initial capital in the CC ({term!r})"
        elif tu["cap_non_initial"]:
            reason = f"term occurs capitalised in the CC but no candidate is attested ({term!r})"
        else:
            variant = _near_variant(text, term)
            if variant:
                reason = f"near spelling variant {variant!r} with no attested candidate"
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
