#!/usr/bin/env python3
"""A flag on one entry of a shared glossary (#232): its strict form, what applying or undoing it does to a tree of the
glossary repository, and the show wiki's say. The payload is documented in docs/submission-job.md.

When a flag is applied is `submission_job`'s decision. A removal is written down in the repository
(`submission_content.REMOVALS`), so it can be undone and a later share does not add the entry again.
"""

from __future__ import annotations

import json
import os
import re
import sys
import unicodedata
import urllib.parse
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import glossary_verify
from common import write_json_atomic
from tools import submission_content as content

FIELDS = ("names", "phrases", "hard_fixes")
MAX_ENTRY_CHARS = 200
_MAX_LISTING_PAGES = 200  # 100,000 titles and redirects
# The wikis of shows the shared repository holds and this one does not ship. Maintainer-owned: a new show has no wiki
# signal until it is added here or shipped in `glossaries/`.
SHARED_ONLY_WIKIS = {
    "Chainsmoker Cat (2026) {tvdb-473423}.json": "https://chainsmoker-cat.fandom.com/api.php",
    "Digimon Digital Monsters (1999) {tvdb-72241}.json": "https://digimon.fandom.com/api.php",
    "MARRIAGETOXIN (2026) {tvdb-468734}.json": "https://marriagetoxin.fandom.com/api.php",
    "One Piece (1999) {tvdb-81797}.json": "https://onepiece.fandom.com/api.php",
    "Yu-Gi-Oh! Duel Monsters (2000) {tvdb-76894}.json": "https://yugioh.fandom.com/api.php",
}


@dataclass(frozen=True)
class Target:
    """The entry a flag names. `value` is what a hard_fix writes, else None."""

    show_file: str
    field: str
    entry: str
    value: str | None = None

    @property
    def key(self) -> str:
        """The same for two reports of the same entry, however it is capitalised. The file name is exact: any other
        spelling of it is refused, and that refusal must not answer the reports under the right one."""
        value = None if self.value is None else content._fold(self.value)
        return json.dumps([self.show_file, self.field, content._fold(self.entry), value])


def _entry_text(value) -> str:
    if isinstance(value, str):
        value = unicodedata.normalize("NFC", value.strip())
        if 0 < len(value) <= MAX_ENTRY_CHARS and not any(unicodedata.category(c)[0] in "CZ" and c != " " for c in value):
            return value
    raise content.Refused("bad_flag: an entry is a short, plain, non-empty text")


def parse_flag(payload: dict) -> Target:
    """Exactly `show_file, field, entry`, and `value` for a hard_fix: no free text and nothing about the sender."""
    field = payload.get("field")
    if not isinstance(field, str) or field not in FIELDS:
        raise content.Refused(f"bad_flag: field must be one of {', '.join(FIELDS)}")
    expected = {"show_file", "field", "entry"} | ({"value"} if field == "hard_fixes" else set())
    if set(payload) != expected:
        raise content.Refused(f"bad_flag: expected exactly {', '.join(sorted(expected))}")
    value = _entry_text(payload["value"]) if field == "hard_fixes" else None
    return Target(content._glossary_filename(payload["show_file"]), field, _entry_text(payload["entry"]), value)


# --- the tree --------------------------------------------------------------------------------


def _norm(value) -> str:
    return content._fold(value.strip()) if isinstance(value, str) else ""


def _read(root: Path, target: Target) -> tuple:
    """(path, document) of the show's published glossary."""
    content._refuse_near(target.show_file, content._names(root))
    path = content._path(root, target.show_file)
    if not os.path.lexists(path):
        raise content.Refused("not_found: there is no shared glossary with this name")
    doc = content._read_json(path, "a published glossary")
    shapes = (("names", list), ("phrases", list), ("hard_fixes", dict), ("verified", list), ("exact_only", list))
    if not isinstance(doc, dict) or not all(isinstance(doc.get(name, shape()), shape) for name, shape in shapes):
        raise content.RepoError(f"{path.name} does not have the shape of a glossary")
    return path, doc


def _records_of(records: list, target: Target) -> list:
    return [r for r in records if Target(r["show_file"], r["field"], r["entry"], r.get("value")).key == target.key]


def _find(root: Path, target: Target) -> tuple:
    """(path, document, records, stored entry) of an entry a flag may remove; `Refused` otherwise."""
    records = content.removals(root)
    earlier = _records_of(records, target)
    if any(r["restored"] for r in earlier):
        raise content.Refused("restored: the maintainer put this entry back, so flags no longer remove it")
    path, doc = _read(root, target)
    have = doc.get(target.field, {} if target.field == "hard_fixes" else [])
    stored = next((item for item in have if _norm(item) == content._fold(target.entry)), None)
    if stored is not None and target.field == "hard_fixes" and _norm(have[stored]) != content._fold(target.value):
        stored = None
    if stored is None:
        if earlier:
            raise content.Refused("already_removed: this entry has already been removed")
        raise content.Refused("not_found: the shared glossary has no such entry")
    # `verified` is what a person or the verify step has settled, and a curated file is hand-made: neither is removed here.
    verified = {_norm(item) for item in doc.get("verified", [])}
    spellings = [stored] if target.value is None else [stored, doc["hard_fixes"][stored]]
    if doc.get("_curated") or any(_norm(item) in verified for item in spellings):
        raise content.Refused("protected: verified and curated entries are only changed by the maintainer")
    return path, doc, records, stored


def check_flag(root: Path, target: Target) -> None:
    """Refuse a flag that could never be applied."""
    _find(Path(root), target)


def _write(root: Path, path: Path, doc: dict, records: list) -> None:
    """Write the glossary and the removal record together, and let the repository check the result."""
    write_json_atomic(str(path), doc, trailing_newline=True, indent=2, ensure_ascii=False)
    lines = "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in records)
    content._path(root, content.REMOVALS).write_text(lines, encoding="utf-8")
    problem = content._run_script(root, "build_index.py") or content._run_script(root, "check_glossaries.py")
    if problem:  # the tree is thrown away: nothing of this is published
        raise content.RepoError(f"the glossary repository fails its check: {problem[: content.MAX_REASON_CHARS]}")


def apply_removal(root: Path, target: Target, reason: str, reports: list) -> content.Change:
    """Remove the flagged entry. `reason` says what the second signal was, `reports` which submissions flagged it."""
    root = Path(root)
    path, doc, records, stored = _find(root, target)
    record = {"show_file": target.show_file, "field": target.field, "entry": stored, "reason": reason}
    record.update(reports=reports, restored=False, marked=False)
    if target.field == "hard_fixes":
        record["value"] = doc["hard_fixes"].pop(stored)
    else:
        doc[target.field] = [item for item in doc[target.field] if _norm(item) != _norm(stored)]
        still_listed = {_norm(item) for field in ("names", "phrases") for item in doc.get(field, [])}
        marks = doc.get("exact_only", [])
        if _norm(stored) not in still_listed and any(_norm(mark) == _norm(stored) for mark in marks):
            doc["exact_only"] = [mark for mark in marks if _norm(mark) != _norm(stored)]
            record["marked"] = True
    _write(root, path, doc, [*records, record])
    return content.Change()


def apply_restore(root: Path, target: Target) -> content.Change:
    """Put a removed entry back, and keep flags from removing it again."""
    root = Path(root)
    records = content.removals(root)
    found = _records_of(records, target)
    if not found:
        raise content.Refused("not_found: no flag removed this entry")
    waiting = [r for r in found if not r["restored"]]
    if not waiting:
        return content.Change(changed=False)
    path, doc = _read(root, target)
    for record in waiting:
        entry = record["entry"]
        if target.field == "hard_fixes":
            fixes = doc.setdefault("hard_fixes", {})
            if not any(_norm(key) == _norm(entry) for key in fixes):
                fixes[entry] = record["value"]
        else:
            listed = doc.setdefault(target.field, [])
            if not any(_norm(item) == _norm(entry) for item in listed):
                listed.append(entry)
            if record.get("marked") and not any(_norm(mark) == _norm(entry) for mark in doc.get("exact_only", [])):
                doc.setdefault("exact_only", []).append(entry)
        record["restored"] = True
    _write(root, path, doc, records)
    return content.Change()


# --- the wiki's say ----------------------------------------------------------------------------


def _words(text: str) -> list:
    """Plain lower-case words, without accents, qualifiers' brackets, possessives or a plural s."""
    plain = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c)).casefold()
    words = re.findall(r"[^\W_]+", re.sub(r"['’]s\b", "", plain))
    return [word[:-1] if len(word) > 3 and word.endswith("s") else word for word in words]


def _titles(api: str) -> list:
    """Every page title and redirect of the wiki. A listing that does not come to its end raises."""
    query = "?action=query&list=allpages&apnamespace=0&aplimit=500&format=json"
    titles, after = [], None
    for _page in range(_MAX_LISTING_PAGES):
        url = api + query + (f"&apcontinue={urllib.parse.quote(after)}" if after else "")
        found, after = glossary_verify.parse_allpages(glossary_verify._http_json(url))
        titles += found
        if not after:
            return titles
    raise ValueError("the wiki's page list does not end")


def wiki_check(shipped: Path, log: Callable = print) -> Callable:
    """A function that says whether the show's wiki disagrees with a flagged name or phrase: it lists no page or redirect
    holding those words. The wiki's address comes only from `SHARED_ONLY_WIKIS` and the glossaries shipped in `shipped`,
    never from the shared repository, where a sender could have set it. Anything short of a complete, non-empty listing is
    no disagreement."""
    listings = {}

    def disagrees(target: Target) -> bool:
        if target.field not in ("names", "phrases"):
            return False
        try:
            address = SHARED_ONLY_WIKIS.get(target.show_file)
            if address is None:
                address = json.loads((Path(shipped) / target.show_file).read_text(encoding="utf-8"))["wiki"]
            api = glossary_verify.normalize_api(address)
            if api is None:
                raise ValueError("no usable wiki address")
            if api not in listings:
                listings[api] = [f" {' '.join(_words(title))} " for title in _titles(api)]
        except Exception as exc:  # any failure to ask the wiki is "unknown", never "disagrees"
            log(f"no wiki signal for {target.show_file}: {type(exc).__name__}")
            return False
        words = _words(target.entry)
        if not words or not listings[api]:
            log(f"no wiki signal for {target.show_file}: nothing to compare")
            return False
        return not any(f" {' '.join(words)} " in title for title in listings[api])

    return disagrees
