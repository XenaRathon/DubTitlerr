"""Name-level scoring for the repair bake-off.

The WER lens cannot judge name repair: almost every accepted repair is a name edit, and a reference
subtitle track often spells names differently from the show's glossary. This module scores repair
outputs by the glossary names present in three lines per target: the reference subtitle line, the
original ASR line, and the arm's repaired line.

Matching is **glossary-driven**. A glossary entry is its canonical spelling plus any aliases from
`hard_fixes`/`token_fixes`/`phrase_fixes` (the misspelled and corrected sides). Text is compared
case- and punctuation-insensitively, whole-word, so `ALDER,` matches `Alder` and `Alderwood` does
not. Spacing, plural and possessive forms of a listed spelling also match (`Beast Folk` for
`Beastfolk`, `Joestars` for `Joestar`, `Joestar's`); nicknames and short forms do not, and belong in
the name list's aliases. Consequently, a name the reference spells differently from the glossary and without an alias
for that spelling is invisible: it never counts as present in the reference, so a repair to the
glossary spelling cannot count as fixed (and if it was absent from the ASR line it counts as
inserted). That is the deliberate cost of a glossary-driven score.

Reference caption speaker labels and sound cues (``[NAME]``, ``[NAME laughing]``, ``(sighs)``, a
leading ``NAME:``) are not spoken and are stripped before matching. Per target and name entry:
  fixed              in the reference, absent from the ASR line, present after repair
  broken             present in the ASR line and the reference, absent after repair
  inserted           present after repair only (in neither the ASR line nor the reference)
  missed             in the reference, absent from the ASR line and still absent after repair
  unchanged-correct  in the reference, the ASR line and after repair
  net                fixed - broken - inserted

Name counts are per target per glossary entry (a repeated name counts once on that line). Error and
empty markers (`<ERROR ...>`, `<EMPTY ...>`) count as no change: repaired names fall back to the ASR
line. `--name-score DIR` scores an existing bake-off run directory offline: result JSON files from
`tools/bakeoff.py --json` plus a `--dump-refs` refs file when rows do not carry their own `ref`.
Per-line detail rows are marked and ignored as input, so a detail file inside the run directory
does not affect rescoring.
"""

from __future__ import annotations

import functools
import json
import os
import re
from dataclasses import dataclass

COUNT_FIELDS = ("fixed", "broken", "inserted", "missed", "unchanged_correct")
_TOKEN_RE = re.compile(r"[^\W_]+")
_CAPTION_GROUP_RE = re.compile(r"\[[^\]]*\]|\([^)]*\)|\{[^}]*\}")
_SPEAKER_LABEL_RE = re.compile(r"^\s*[A-Z][A-Za-z0-9'\u2019\-]*(?:\s+[A-Z][A-Za-z0-9'\u2019\-]*){0,3}\s*:\s*")


@dataclass(frozen=True)
class NameEntry:
    """One glossary name identity and its normalized whole-word aliases."""

    name: str
    aliases: tuple[tuple[str, ...], ...]


def _tokens(text):
    """Lower-cased alphanumeric word tokens (case- and punctuation-insensitive)."""
    return tuple(_TOKEN_RE.findall((text or "").casefold()))


def spoken_text(text):
    """Reference text without caption speaker labels and sound cues.

    Caption tracks carry ``[NAME]``, ``[NAME laughing]``, ``(sighs)`` and a leading ``NAME:``
    speaker label; none of those are spoken, so they must not count as names. Bracketed and
    parenthesised cues are dropped wherever they sit, and a speaker label is dropped only at the
    start of a line (a colon inside spoken dialogue stays)."""
    text = "" if text is None else str(text)
    text = _CAPTION_GROUP_RE.sub(" ", text)
    lines = [_SPEAKER_LABEL_RE.sub("", line) for line in text.splitlines()]
    return " ".join(" ".join(lines).split())


def _add_alias(aliases, text):
    toks = _tokens(text)
    if toks and toks not in aliases:
        aliases.append(toks)


def glossary_name_entries(gloss):
    """Every glossary name identity with its aliases, in glossary order.

    Names and phrases are canonical identities; the keys and values of token_fixes/phrase_fixes (or
    raw hard_fixes) are added to the identity of the corrected spelling. Aliases merge when their
    canonical spellings differ only by case or punctuation."""
    cfg = gloss or {}
    fixes = {}
    for field in ("token_fixes", "phrase_fixes", "hard_fixes"):
        for wrong, right in (cfg.get(field) or {}).items():
            if isinstance(wrong, str) and isinstance(right, str) and wrong.strip() and right.strip():
                fixes[wrong] = right

    canonical, aliases_by_key = {}, {}

    def key_for(text):
        toks = _tokens(text)
        if not toks:
            return None
        key = " ".join(toks)
        if key not in canonical:
            canonical[key] = text
            aliases_by_key[key] = []
        return key

    for field in ("names", "phrases"):
        for raw in cfg.get(field) or []:
            if isinstance(raw, str):
                key = key_for(raw)
                if key:
                    _add_alias(aliases_by_key[key], raw)
    for wrong, right in fixes.items():
        key = key_for(right)
        if key:
            _add_alias(aliases_by_key[key], right)
            _add_alias(aliases_by_key[key], wrong)

    return [NameEntry(canonical[key], tuple(aliases_by_key[key])) for key in canonical]


@functools.cache
def _alias_forms(alias):
    """(token tuple, plural?) pairs for a listed alias: exact form and simple English plurals."""
    forms = [(alias, False)]
    last = alias[-1]
    plurals = [last + "s"]
    if last.endswith(("s", "x", "z", "ch", "sh")):
        plurals.append(last + "es")
    if len(last) > 1 and last.endswith("y") and last[-2] not in "aeiou":
        plurals.append(last[:-1] + "ies")
    for plural in plurals:
        pattern = alias[:-1] + (plural,)
        if all(pattern != existing for existing, _plural in forms):
            forms.append((pattern, True))
    return tuple(forms)


def _pattern_matches(toks, pattern):
    """``(start, end, direct)`` token spans where ``pattern`` occurs as a whole word or spaced form."""
    spans, direct_spans = [], set()
    n = len(pattern)
    if n and n <= len(toks):
        for j in range(len(toks) - n + 1):
            if toks[j : j + n] == pattern:
                spans.append((j, j + n, True))
                direct_spans.add((j, j + n))
    compact = "".join(pattern)
    if not compact:
        return spans
    for start in range(len(toks)):
        joined = ""
        for end in range(start, len(toks)):
            joined += toks[end]
            if joined == compact:
                if (start, end + 1) not in direct_spans:
                    spans.append((start, end + 1, False))
                break
            if len(joined) >= len(compact):
                break
    return spans


@functools.cache
def _plural_related(a, b):
    """Whether two name entries list singular/plural forms of the same name."""
    for alias in a.aliases:
        if any(pattern in b.aliases for pattern, plural in _alias_forms(alias) if plural):
            return True
    for alias in b.aliases:
        if any(pattern in a.aliases for pattern, plural in _alias_forms(alias) if plural):
            return True
    return False


def present_indices(text, entries):
    """Indices of glossary name entries present in ``text`` as whole-word alias matches.

    A listed alias also matches its spacing, plural and possessive forms; possessive `'s`
    tokenizes as the name plus `s`, which matches the name at its whole-word position. When
    singular and plural spellings are both separate entries, overlapping matches of the same
    occurrence count once: a direct token match beats a spacing variant, and an exact listed
    form beats a plural derived from another entry."""
    toks = _tokens(text)
    if not toks:
        return set()
    matches = []
    for i, entry in enumerate(entries):
        for alias in entry.aliases:
            for pattern, plural in _alias_forms(alias):
                for start, end, direct in _pattern_matches(toks, pattern):
                    rank = (1 if direct else 0, 0 if plural else 1, end - start)
                    matches.append((rank, i, start, end))
    matches.sort(key=lambda item: item[0], reverse=True)
    chosen = []
    for rank, idx, start, end in matches:
        blocked = False
        for _c_rank, c_idx, c_start, c_end in chosen:
            if idx != c_idx and start < c_end and c_start < end and _plural_related(entries[idx], entries[c_idx]):
                blocked = True
                break
        if blocked:
            continue
        if any(c_idx == idx and c_start == start and c_end == end for _c_rank, c_idx, c_start, c_end in chosen):
            continue
        chosen.append((rank, idx, start, end))
    return {idx for _rank, idx, _start, _end in chosen}


def classify_line(ref, orig, repaired, entries):
    """({count: n}, {name: status}) for one target line."""
    in_ref = present_indices(spoken_text(ref), entries)
    in_orig, in_rep = present_indices(orig, entries), present_indices(repaired, entries)
    counts = dict.fromkeys(COUNT_FIELDS, 0)
    names = {}
    for i, entry in enumerate(entries):
        r, o, p = i in in_ref, i in in_orig, i in in_rep
        if r and not o and p:
            kind = "fixed"
        elif r and o and not p:
            kind = "broken"
        elif not r and not o and p:
            kind = "inserted"
        elif r and not o and not p:
            kind = "missed"
        elif r and o and p:
            kind = "unchanged_correct"
        else:
            continue
        counts[kind] += 1
        names[entry.name] = kind
    return counts, names


def _row_text(row, *keys):
    for key in keys:
        value = row.get(key)
        if isinstance(value, str):
            return value
    return ""


def _no_change_marker(text):
    return not isinstance(text, str) or text.startswith(("<ERROR", "<EMPTY"))


def score_rows(rows, entries):
    """(totals, per-line details) for one arm's rows. ``rows`` carry orig/out/ref (or repaired/reference)."""
    totals = dict.fromkeys((*COUNT_FIELDS, "net"), 0)
    details = []
    for i, row in enumerate(rows):
        row = row if isinstance(row, dict) else {}
        orig = _row_text(row, "orig", "text")
        raw_out = _row_text(row, "out", "repaired")
        repaired = orig if _no_change_marker(raw_out) else raw_out
        ref = _row_text(row, "ref", "reference")
        counts, names = classify_line(ref, orig, repaired, entries)
        for field in COUNT_FIELDS:
            totals[field] += counts[field]
        details.append(
            {
                "idx": i,
                "orig": orig,
                "ref": ref,
                "repaired": repaired,
                "names": names,
                "counts": {field: counts[field] for field in COUNT_FIELDS},
            }
        )
    totals["net"] = totals["fixed"] - totals["broken"] - totals["inserted"]
    return totals, details


def summarize_arms(arms_rows, entries):
    """({arm: counts}, [per-line detail with arm]) for already-loaded arm rows."""
    summary, details = {}, []
    for arm in sorted(arms_rows):
        totals, rows = score_rows(arms_rows[arm], entries)
        summary[arm] = totals
        details.extend({"arm": arm, **row} for row in rows)
    return summary, details


DETAIL_MARKER = "name_score_detail"


def _is_detail_row(value):
    return isinstance(value, dict) and (value.get(DETAIL_MARKER) is True or "names" in value or "counts" in value)


def _is_result_row(value):
    return isinstance(value, dict) and not _is_detail_row(value) and any(k in value for k in ("orig", "text")) and "out" in value


def _load_ref_targets(path):
    try:
        data = json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise SystemExit(f"name-score: cannot read refs file {path!r} ({type(e).__name__})") from None
    targets = data.get("targets") if isinstance(data, dict) else None
    if not isinstance(targets, list):
        raise SystemExit(f"name-score: {path!r} is not a --dump-refs file")
    return [t for t in targets if isinstance(t, dict)]


def load_run_dir(run_dir, refs_path=None):
    """({arm: rows}, refs targets) from a bake-off run output directory.

    Reads `--json` result files (a `{arm: [rows]}` object, a bare row list named after the file, or
    JSONL rows with an arm/model field) and any `--dump-refs` refs file (an object with a `targets`
    list). A refs file passed explicitly overrides files found in the directory."""
    arms, ref_targets = {}, []
    try:
        names = sorted(os.listdir(run_dir))
    except OSError as e:
        raise SystemExit(f"name-score: cannot read directory {run_dir!r} ({type(e).__name__})") from None
    for fname in names:
        if fname.startswith(".") or not fname.endswith((".json", ".jsonl")):
            continue
        path = os.path.join(run_dir, fname)
        if not os.path.isfile(path):
            continue
        if fname.endswith(".jsonl"):
            try:
                lines = [json.loads(line) for line in open(path, encoding="utf-8") if line.strip()]
            except (OSError, ValueError):
                continue
            for row in lines:
                if not _is_result_row(row):
                    continue
                arm = row.get("arm") or row.get("model") or os.path.splitext(fname)[0]
                arms.setdefault(str(arm), []).append(row)
            continue
        try:
            data = json.load(open(path, encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(data, dict) and isinstance(data.get("targets"), list):
            ref_targets.extend(t for t in data["targets"] if isinstance(t, dict))
            continue
        if isinstance(data, dict):
            for arm, rows in data.items():
                if isinstance(rows, list) and rows and all(_is_result_row(r) for r in rows):
                    arms.setdefault(str(arm), []).extend(rows)
            continue
        if isinstance(data, list) and data and all(_is_result_row(r) for r in data):
            arm = data[0].get("arm") or data[0].get("model") or os.path.splitext(fname)[0]
            arms.setdefault(str(arm), []).extend(data)
    if refs_path:
        ref_targets = _load_ref_targets(refs_path)

    # Rows from newer anchored runs carry their own ref. Older rows are paired by original text
    # against the refs targets, skipping targets the run filtered out (e.g. unanchored ones).
    for rows in arms.values():
        pointer = 0
        for row in rows:
            if isinstance(row.get("ref"), str):
                continue
            if isinstance(row.get("reference"), str):
                row["ref"] = row["reference"]
                continue
            orig = _row_text(row, "orig", "text")
            ref = ""
            for j in range(pointer, len(ref_targets)):
                if ref_targets[j].get("text") == orig:
                    ref = ref_targets[j].get("ref", "")
                    pointer = j + 1
                    break
            row["ref"] = ref if isinstance(ref, str) else ""
    return arms, ref_targets


def score_directory(run_dir, gloss, refs_path=None):
    """(summary, details) for every arm found in a bake-off run output directory."""
    arms, _ = load_run_dir(run_dir, refs_path)
    return summarize_arms(arms, glossary_name_entries(gloss))


def _escape_cell(text):
    return str(text).replace("|", "\\|")


def format_markdown(summary):
    """The counts-only markdown table, one row per arm."""
    lines = [
        "| arm | fixed | broken | inserted | missed | unchanged-correct | net |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for arm in sorted(summary):
        s = summary[arm]
        lines.append(
            f"| {_escape_cell(arm)} | {s['fixed']} | {s['broken']} | {s['inserted']} | "
            f"{s['missed']} | {s['unchanged_correct']} | {s['net']} |"
        )
    return "\n".join(lines)


def report_json(summary):
    """The counts-only JSON report."""
    return {"arms": summary}


def write_outputs(summary, details, json_path=None, markdown_path=None, detail_path=None):
    """Write the optional markdown, JSON summary and per-line JSONL detail files."""
    if markdown_path:
        with open(markdown_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(format_markdown(summary) + "\n")
    if json_path:
        with open(json_path, "w", encoding="utf-8", newline="\n") as f:
            json.dump(report_json(summary), f, ensure_ascii=False, indent=2)
            f.write("\n")
    if detail_path:
        with open(detail_path, "w", encoding="utf-8", newline="\n") as f:
            for row in details:
                f.write(json.dumps({DETAIL_MARKER: True, **row}, ensure_ascii=False) + "\n")


def name_list_entries(name_list):
    """NameEntry list from a frozen name-list document.

    A frozen name list is separate from the pipeline glossary: a JSON object with a ``names``
    list of ``{"name": "Alder", "aliases": ["Aeldor"]}`` objects (a bare string is one name).
    The canonical name is always an alias; the extra aliases are the reference spellings."""
    doc = name_list if isinstance(name_list, dict) else {"names": name_list}
    entries = []
    for item in doc.get("names") or []:
        if isinstance(item, str):
            item = {"name": item}
        if not isinstance(item, dict):
            continue
        raw_name = item.get("name")
        if not isinstance(raw_name, str) or not raw_name.strip():
            continue
        aliases = []
        _add_alias(aliases, raw_name)
        raw_aliases = item.get("aliases")
        if isinstance(raw_aliases, str):
            raw_aliases = [raw_aliases]
        if not isinstance(raw_aliases, list):
            raw_aliases = []
        for alias in raw_aliases:
            if isinstance(alias, str):
                _add_alias(aliases, alias)
        if aliases:
            entries.append(NameEntry(raw_name.strip(), tuple(aliases)))
    return entries
