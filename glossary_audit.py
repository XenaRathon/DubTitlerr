#!/usr/bin/env python3
"""Names-hygiene: REPORT junk names a legacy intake left in a glossary, and (--fix) REMOVE them.

Ported from the SaxxyToo fork's glossary_audit.py
(Co-authored-by: SaxxyToo <198826566+SaxxyToo@users.noreply.github.com>).
Glossary VERIFY/ACQUIRE already CLASSIFY a bad term, but nothing ever removed the
matching entry from `names`, and the guards that stop a NEW junk write cannot see a
file written before they existed.

Two detector classes, both cross-checked against the wiki cache:

  flagged        the entry is flagged with a junk reason (JUNK_FLAG_REASONS) and is still in `names`
  ordinary-word  the entry is a capitalised ordinary English word with no exact wiki title

The exact-wiki-title check is what keeps this from eating real names: "Fern" and "Hero"
are ordinary words AND exact wiki pages, so they are protected. "Continental" is an
ordinary word and only a FRAGMENT of a wiki title, so it is reported. A lowercase
entry is never reported by the ordinary-word class: `mana`/`mage` in a curated names
list are deliberate whisper-prompt vocabulary, not mis-acquired proper nouns.

ACTING (--fix). `--fix` removes the reported entries from `names`, keeping a
numbered backup (`.bak`, `.bak.1`, ...) of the pre-fix bytes beside the file and
writing atomically (common.write_json_atomic). With no cached wiki titles NOTHING
is removed: the wiki-title exemptions cannot be applied, so entries stay under
`unevaluated` and the stage reports them instead of guessing. The wiki is never
fetched here.

    python3 glossary_audit.py [--fix] [--titles FILE] <glossary.json>...

Exit code 0 = nothing left to fix, 1 = junk remains or the glossary was busy (not
audited), 2 = a glossary could not be read.
"""

import argparse
import contextlib
import json
import os
import re
import sys
import time

import common
import glossary
import glossary_lock
import glossary_verify

# Flag reasons that mean "this term is not a name". Everything else in `flagged` is a
# REAL review item the human queue must keep (respelling-needs-review, unseen-needs-evidence,
# low-confidence, ...), so it is deliberately absent here: those flags say the term
# exists but is undecided or misspelled, not that it is junk.
JUNK_FLAG_REASONS = frozenset(
    {
        "english-word",
        "sentence-initial-only",
        "common-word",
        "below-floor",
        "no-match",
    }
)

MAX_NEAR_TITLES = 3


def cache_path(show_key: str) -> str:
    """The wiki-cache file glossary_verify.fetch_titles would use for ``show_key`` (same naming, by construction)."""
    return os.path.join(glossary_verify.CACHE_DIR, re.sub(r"[^A-Za-z0-9]+", "_", show_key) + ".json")


def _same_wiki(a: str, b: str) -> bool:
    if not a or not b:
        return False
    if a == b:
        return True
    na, nb = glossary_verify.normalize_api(a), glossary_verify.normalize_api(b)
    return bool(na and nb and na == nb)


def cached_titles(*show_keys: str, api: str = "") -> tuple[list[str], str]:
    """Cached ns=0 titles for the first of ``show_keys`` that has a usable cache file, plus the wiki api recorded there.

    No network: an absent, unreadable, wrong-wiki or expired cache returns ([], ""). Several keys are tried because the
    same glossary can be keyed by its ``show`` value or by its file name depending on which stage fetched the cache.
    When ``api`` (the glossary's own wiki) is set, only a cache written for that wiki is used; every cache must respect
    glossary_verify.WIKI_TTL, matching fetch_titles's cache check."""
    now = time.time()
    for key in show_keys:
        if not key:
            continue
        try:
            doc = json.load(open(cache_path(key)))  # noqa: SIM115
        except (OSError, ValueError):
            continue
        if not isinstance(doc, dict):
            continue
        cached_api = str(doc.get("api") or "")
        if api and not _same_wiki(api, cached_api):
            continue
        fetched_at = doc.get("fetched_at")
        if not isinstance(fetched_at, (int, float)) or isinstance(fetched_at, bool):
            continue
        if (now - fetched_at) >= glossary_verify.WIKI_TTL:
            continue
        titles = doc.get("titles")
        if isinstance(titles, list) and titles:
            return [t for t in titles if isinstance(t, str)], cached_api
    return [], ""


def flags_by_term(flagged) -> dict[str, list[str]]:
    """{lowercased term: [reasons]} from a glossary's ``flagged`` map, tolerating the legacy bare-string form."""
    out: dict[str, list[str]] = {}
    if not isinstance(flagged, dict):
        return out
    for term, record in flagged.items():
        if not isinstance(term, str) or not term.strip():
            continue
        reason = record.get("reason") if isinstance(record, dict) else record
        out.setdefault(term.strip().lower(), []).append(str(reason or ""))
    return out


def looks_like_proper_noun(name: str) -> bool:
    """True when the first letter of the entry is uppercase. Junk intake produces capitalised words; a lowercase
    entry in `names` is a curated term (whisper prompt vocabulary), not a harvested name."""
    core = (name or "").strip()
    for ch in core:
        if ch.isalpha():
            return ch.isupper()
    return False


def near_titles(name: str, titles: list[str]) -> list[str]:
    """Wiki titles CONTAINING the entry as a whole word, shortest first -- the evidence for a title fragment.

    Word characters include digits, underscore and non-ASCII letters, so "Zorvax" does not match "Zorvax2" or
    "Project_Zorvax". ``audit_gloss`` uses these hits to protect a no-match entry the wiki titles in full.
    """
    pattern = re.compile(r"(?<!\w)" + re.escape(name.strip()) + r"(?!\w)", re.IGNORECASE)
    hits = [t for t in titles if pattern.search(t)]
    return sorted(hits, key=lambda t: (len(t), t))[:MAX_NEAR_TITLES]


def audit_gloss(gloss: dict, titles: list[str] | None) -> dict:
    """Audit one glossary dict against ``titles`` (the wiki's ns=0 page titles). Pure; never mutates ``gloss``.

    ``titles`` None or empty means the wiki is unknown: junk-class entries are then listed under ``unevaluated``
    with the reason, because the exact-title exemption cannot be applied and a partial proxy would report real
    names.
    """
    names = [n for n in (gloss.get("names") or []) if isinstance(n, str) and n.strip()]
    flags = flags_by_term(gloss.get("flagged"))
    title_set = {t.strip().lower() for t in (titles or []) if isinstance(t, str) and t.strip()}
    have_titles = bool(title_set)

    junk: list[dict] = []
    unevaluated: list[dict] = []
    for name in names:
        low = name.strip().lower()
        junk_reasons = [r for r in flags.get(low, []) if r in JUNK_FLAG_REASONS]
        classes = []
        if junk_reasons:
            classes.append("flagged")
        if looks_like_proper_noun(name) and glossary.is_ordinary_word(name):
            classes.append("ordinary-word")
        if not classes:
            continue
        entry = {
            "name": name,
            "classes": classes,
            "flag": junk_reasons[0] if junk_reasons else None,
        }
        if not have_titles:
            unevaluated.append({**entry, "why": "no cached wiki titles"})
            continue
        if low in title_set:
            continue  # an exact wiki page protects the name, however ordinary the word looks
        # #397: no-match means the fuzzy search found no candidate, often because the wiki titles the character in
        # full; a whole-word title match protects the name when no-match is its ONLY junk reason and the name is not
        # an ordinary word. Other junk reason or the ordinary-word class keep the exact-title rule alone.
        near = near_titles(name, titles or [])
        if set(junk_reasons) == {"no-match"} and "ordinary-word" not in classes and near:
            continue
        junk.append({**entry, "near_titles": near})

    rep = {
        "show": gloss.get("show") or "",
        "names": len(names),
        "flagged": len(flags),
        "titles": len(title_set),
        "junk": junk,
        "junk_count": len(junk),
    }
    if unevaluated:
        rep["unevaluated"] = unevaluated
    if not have_titles:
        rep["note"] = (
            "no cached wiki titles: the exact-title exemption could not be applied, so junk-class entries are "
            "listed under 'unevaluated' (run glossary verify, or pass --titles)"
        )
    return rep


def audit(gloss_path: str, titles: list[str] | None = None) -> dict:
    """Audit the glossary file at ``gloss_path``; returns the report. Read-only, never raises for bad content."""
    try:
        doc = json.load(open(gloss_path))  # noqa: SIM115
    except (OSError, ValueError) as e:
        return {"note": f"load-failed: {e}", "junk": [], "junk_count": 0}
    if not isinstance(doc, dict):
        return {"note": "load-failed: glossary is not a JSON object", "junk": [], "junk_count": 0}
    wiki = str(doc.get("wiki") or "")
    if titles is None:
        show_keys = [str(doc.get("show") or ""), os.path.splitext(os.path.basename(gloss_path))[0]]
        titles, cached_api = cached_titles(*show_keys, api=wiki)
        wiki = wiki or cached_api
    rep = audit_gloss(doc, titles)
    rep["glossary"] = os.path.abspath(gloss_path)
    rep["wiki"] = wiki
    return rep


def apply_cleanup(gloss: dict, junk: list) -> tuple[dict, list]:
    """Remove the audit's junk entries from ``names`` (in place). Returns (gloss, removed names).

    Only entries the audit actually reported are removed -- it already applied the exact-wiki-title
    exemption, so a real name the wiki has a page for can never be in this list. Keyed
    case-insensitively on the stripped entry.
    """
    drop = {str(j.get("name", "")).strip().lower() for j in junk if str(j.get("name", "")).strip()}
    if not drop:
        return gloss, []
    removed = [n for n in (gloss.get("names") or []) if isinstance(n, str) and n.strip().lower() in drop]
    gloss["names"] = [n for n in (gloss.get("names") or []) if not (isinstance(n, str) and n.strip().lower() in drop)]
    return gloss, removed


def write_numbered_backup(gloss_path: str, raw: bytes) -> str:
    """Save the pre-fix bytes beside the glossary as `.bak`, `.bak.1`, `.bak.2`, ... without overwriting an earlier one."""
    n = 0
    while True:
        backup = gloss_path + ".bak" if n == 0 else f"{gloss_path}.bak.{n}"
        try:
            with open(backup, "xb") as f:
                try:
                    f.write(raw)
                    f.flush()
                    os.fsync(f.fileno())
                except OSError:
                    f.close()
                    with contextlib.suppress(OSError):
                        os.unlink(backup)
                    raise
            return backup
        except FileExistsError:
            n += 1


def fix(gloss_path: str, titles: list[str] | None = None) -> dict:
    """Audit the glossary and REMOVE what the audit reported; never raises for bad content.

    Takes the glossary lock around the whole read-audit-write and keeps a numbered backup (`.bak`, `.bak.1`, ...) so a
    second run never replaces the original bytes. Returns the audit report plus ``cleanup``
    (``{"removed": n, "backup": path}``). With no cached wiki titles nothing is removed -- the wiki-title protections
    cannot be applied, and a guess must never delete a name. When the lock is busy, returns a report marked
    ``busy`` (``main`` exits 1) rather than a clean report.
    """
    with glossary_lock.locked(gloss_path, "audit", wait=glossary_lock.interactive_wait_seconds(), announce=True) as ok:
        if not ok:
            return {
                "note": "glossary busy: audit skipped",
                "busy": True,
                "junk": [],
                "junk_count": 0,
                "cleanup": {"removed": 0, "backup": None},
            }
        rep = audit(gloss_path, titles)
        rep.setdefault("cleanup", {"removed": 0, "backup": None})
        if rep.get("junk_count"):
            try:
                raw = open(gloss_path, "rb").read()  # noqa: SIM115
                doc = json.loads(raw)
            except (OSError, ValueError) as e:
                rep["cleanup"] = {"removed": 0, "backup": None, "note": f"load-failed: {e}"}
                return rep
            if not isinstance(doc, dict):
                return rep
            _, removed = apply_cleanup(doc, rep["junk"])
            if removed:
                try:
                    backup = write_numbered_backup(gloss_path, raw)
                    glossary.clean_exact_only(doc)
                    common.write_json_atomic(gloss_path, doc, indent=2, ensure_ascii=False, trailing_newline=True)
                except OSError as e:
                    rep["cleanup"] = {"removed": 0, "backup": None, "note": f"write-failed: {e}"}
                    return rep
                rep["cleanup"] = {"removed": len(removed), "backup": backup}
            rep["names"] = len(doc.get("names") or [])
        return rep


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Report (and with --fix remove) junk names in a DubTitlerr glossary.")
    ap.add_argument("glossary", nargs="+", help="path to <show>.json")
    ap.add_argument("--titles", metavar="FILE", help="JSON list of wiki titles to check instead of the cache")
    ap.add_argument("--fix", action="store_true", help="remove the reported entries from `names`, keeping numbered backups")
    a = ap.parse_args(argv)
    titles = None
    if a.titles:
        try:
            doc = json.load(open(a.titles))  # noqa: SIM115
            titles = doc.get("titles") if isinstance(doc, dict) else doc
        except (OSError, ValueError) as e:
            print(json.dumps({"note": f"titles-unreadable: {e}"}), flush=True)
            sys.exit(2)
        if not isinstance(titles, list):
            print(json.dumps({"note": "titles-unreadable: expected a JSON list"}), flush=True)
            sys.exit(2)
    code = 0
    for path in a.glossary:
        rep = fix(path, titles) if a.fix else audit(path, titles)
        print(json.dumps(rep, ensure_ascii=False), flush=True)
        note = rep.get("note", "")
        if isinstance(note, str) and note.startswith("load-failed"):
            code = 2
        elif rep.get("busy"):
            code = max(code, 1)
        elif a.fix:
            # --fix removed what the audit reported; junk is left only when there was
            # no wiki to decide on (removed 0 of a non-zero count).
            if rep.get("junk_count") and not (rep.get("cleanup") or {}).get("removed"):
                code = max(code, 1)
        elif rep.get("junk_count") or rep.get("unevaluated"):
            code = max(code, 1)
    sys.exit(code)


if __name__ == "__main__":
    main()
