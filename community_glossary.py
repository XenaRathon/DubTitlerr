"""Pure validation, merge and share-copy helpers for community glossaries.

The downloaded file is untrusted data.  This module performs no network I/O: it validates a bounded shared
JSON object with the same term rules as the editor (``review_glossary``) and the same wiki URL guards as
the verifier (``glossary_verify``), merges additively so local data always wins, and prepares a cleaned
copy of a local glossary for sharing without review state or local-only keys.
"""

from __future__ import annotations

import copy
import json
import re
import unicodedata

import glossary
import glossary_verify
import review_glossary
from review_glossary import _BAD_CATEGORIES

SHAREABLE_KEYS = (
    "show",
    "names",
    "phrases",
    "hard_fixes",
    "wiki",
    "wiki_scope",
    "arc_aliases",
    "arc_waived",
    "initial_prompt",
)
MAX_BODY = 64 * 1024
MAX_ENTRIES = 2000
MAX_PROMPT = 512
MAX_WIKI = 300
_WIKI_SCOPE_KEYS = (
    "rung",
    "wiki",
    "index_page",
    "part",
    "season_parts",
    "season_offsets",
    "arc_column",
    "episode_column",
    "uncovered_ok",
    "season_page",
    "episode_list_page",
)
_RUNGS = ("arc_index", "season_page", "whole_wiki")
_UNCOVERED_RE = re.compile(r"^\s*(\d+)\s*(?:[-–—]\s*(\d+))?\s*$")


class _Reject(Exception):
    """A single field or entry failed validation; the message is the human-readable reason."""


class _DuplicateKey(ValueError):
    """The JSON input contains the same object key twice."""


def _text(value, key, what):
    try:
        return review_glossary._text(value, key, what)
    except review_glossary._Refused as exc:
        raise _Reject(str(exc)) from None


def _wiki(value):
    try:
        return review_glossary._wiki(value)
    except review_glossary._Refused as exc:
        raise _Reject(str(exc)) from None


def _clean_text(value, what, *, max_len=None, allow_empty=False):
    if not isinstance(value, str):
        raise _Reject(f"{what} must be a string")
    value = unicodedata.normalize("NFC", value.strip())
    if not allow_empty and not value:
        raise _Reject(f"{what} must be a non-empty string")
    if max_len is not None and len(value) > max_len:
        raise _Reject(f"{what} must be at most {max_len} characters")
    if any(unicodedata.category(c) in _BAD_CATEGORIES for c in value):
        raise _Reject(f"{what} must not contain control or invisible characters")
    return value


def _clean_prompt(value):
    if not isinstance(value, str):
        raise _Reject("initial_prompt must be a string")
    value = unicodedata.normalize("NFC", value.strip())
    if len(value) > MAX_PROMPT:
        raise _Reject(f"initial_prompt must be at most {MAX_PROMPT} characters")
    if any(c in "\r\n" for c in value) or any(unicodedata.category(c) in _BAD_CATEGORIES for c in value):
        raise _Reject("initial_prompt must be one line without control or invisible characters")
    return value


def _clean_terms(value, key, rejected):
    if not isinstance(value, list):
        raise _Reject(f"{key} must be a list")
    out = []
    for index, item in enumerate(value):
        if index >= MAX_ENTRIES:
            rejected.append({"field": key, "reason": f"{key} has more than {MAX_ENTRIES} entries; extra entries dropped"})
            break
        try:
            out.append(_text(item, key, "term"))
        except _Reject as exc:
            rejected.append({"field": f"{key}[{index}]", "reason": str(exc)})
    return out


def _clean_fixes(value, rejected):
    if not isinstance(value, dict):
        raise _Reject("hard_fixes must be an object")
    out = {}
    seen = {}
    for index, (key, raw_value) in enumerate(value.items()):
        if index >= MAX_ENTRIES:
            rejected.append(
                {"field": "hard_fixes", "reason": f"hard_fixes has more than {MAX_ENTRIES} entries; extra entries dropped"}
            )
            break
        try:
            clean_key = _text(key, "hard_fixes", "hard_fixes key")
            clean_value = _text(raw_value, "hard_fixes", "hard_fixes value")
        except _Reject as exc:
            rejected.append({"field": f"hard_fixes[{key}]", "reason": str(exc)})
            continue
        if clean_key.casefold() == clean_value.casefold():
            rejected.append(
                {
                    "field": f"hard_fixes[{clean_key}]",
                    "reason": "hard_fixes value must differ from its key ignoring case",
                }
            )
            continue
        folded = clean_key.casefold()
        if folded in seen:
            rejected.append({"field": f"hard_fixes[{clean_key}]", "reason": "duplicate hard_fixes key ignoring case"})
            continue
        seen[folded] = clean_key
        out[clean_key] = clean_value
    return out


def _clean_wiki_scope(value, rejected):
    if not isinstance(value, dict):
        rejected.append({"field": "wiki_scope", "reason": "wiki_scope must be an object"})
        return None
    out = {}
    attempted = set()
    for key, raw_value in value.items():
        if key == "deny":
            rejected.append({"field": "wiki_scope.deny", "reason": "local-only deny regexes are not shared"})
            continue
        if key not in _WIKI_SCOPE_KEYS:
            rejected.append({"field": f"wiki_scope.{key}", "reason": "not a shareable wiki_scope key"})
            continue
        attempted.add(key)
        try:
            if key == "rung":
                cleaned = _clean_text(raw_value, "wiki_scope.rung")
                if cleaned not in _RUNGS:
                    raise _Reject("wiki_scope.rung must be arc_index, season_page or whole_wiki")
                out["rung"] = cleaned
            elif key == "wiki":
                cleaned = _clean_text(raw_value, "wiki_scope.wiki", max_len=MAX_WIKI)
                problem = glossary_verify._wiki_fetch_problem(cleaned, ("https",))
                if problem:
                    raise _Reject(f"disallowed wiki url: {problem}")
                out["wiki"] = cleaned
            elif key in (
                "index_page",
                "part",
                "arc_column",
                "episode_column",
                "season_page",
                "episode_list_page",
            ):
                out[key] = _clean_text(raw_value, f"wiki_scope.{key}")
            elif key == "season_parts":
                if not isinstance(raw_value, dict):
                    raise _Reject("wiki_scope.season_parts must be an object")
                parts = {}
                for index, (season, part) in enumerate(raw_value.items()):
                    if index >= MAX_ENTRIES:
                        rejected.append(
                            {
                                "field": "wiki_scope.season_parts",
                                "reason": f"season_parts has more than {MAX_ENTRIES} entries; extra entries dropped",
                            }
                        )
                        break
                    try:
                        clean_season = _clean_text(season, "wiki_scope.season_parts key")
                        clean_part = _clean_text(part, "wiki_scope.season_parts value")
                    except _Reject as exc:
                        rejected.append({"field": f"wiki_scope.season_parts[{season}]", "reason": str(exc)})
                        continue
                    parts[clean_season] = clean_part
                out["season_parts"] = parts
            elif key == "season_offsets":
                if not isinstance(raw_value, dict):
                    raise _Reject("wiki_scope.season_offsets must be an object")
                offsets = {}
                for index, (season, offset) in enumerate(raw_value.items()):
                    if index >= MAX_ENTRIES:
                        rejected.append(
                            {
                                "field": "wiki_scope.season_offsets",
                                "reason": f"season_offsets has more than {MAX_ENTRIES} entries; extra entries dropped",
                            }
                        )
                        break
                    try:
                        clean_season = _clean_text(season, "wiki_scope.season_offsets key")
                        if isinstance(offset, bool) or not isinstance(offset, int):
                            raise _Reject("wiki_scope.season_offsets value must be an integer")
                    except _Reject as exc:
                        rejected.append({"field": f"wiki_scope.season_offsets[{season}]", "reason": str(exc)})
                        continue
                    offsets[clean_season] = offset
                out["season_offsets"] = offsets
            elif key == "uncovered_ok":
                if not isinstance(raw_value, list):
                    raise _Reject("wiki_scope.uncovered_ok must be a list")
                uncovered = []
                for index, item in enumerate(raw_value):
                    if index >= MAX_ENTRIES:
                        rejected.append(
                            {
                                "field": "wiki_scope.uncovered_ok",
                                "reason": f"uncovered_ok has more than {MAX_ENTRIES} entries; extra entries dropped",
                            }
                        )
                        break
                    if isinstance(item, bool):
                        rejected.append(
                            {
                                "field": f"wiki_scope.uncovered_ok[{index}]",
                                "reason": "uncovered_ok entries must be episode numbers or lo-hi strings",
                            }
                        )
                        continue
                    if isinstance(item, int):
                        if item < 0:
                            rejected.append(
                                {
                                    "field": f"wiki_scope.uncovered_ok[{index}]",
                                    "reason": "uncovered_ok episode numbers cannot be negative",
                                }
                            )
                            continue
                        uncovered.append(item)
                    elif isinstance(item, str):
                        try:
                            cleaned = _clean_text(item, "wiki_scope.uncovered_ok item")
                        except _Reject as exc:
                            rejected.append({"field": f"wiki_scope.uncovered_ok[{index}]", "reason": str(exc)})
                            continue
                        if not _UNCOVERED_RE.fullmatch(cleaned):
                            rejected.append(
                                {
                                    "field": f"wiki_scope.uncovered_ok[{index}]",
                                    "reason": "uncovered_ok entries must be episode numbers or lo-hi strings",
                                }
                            )
                            continue
                        uncovered.append(cleaned)
                    else:
                        rejected.append(
                            {
                                "field": f"wiki_scope.uncovered_ok[{index}]",
                                "reason": "uncovered_ok entries must be episode numbers or lo-hi strings",
                            }
                        )
                out["uncovered_ok"] = uncovered
        except _Reject as exc:
            rejected.append({"field": f"wiki_scope.{key}", "reason": str(exc)})
    if "rung" not in out:
        if "rung" not in attempted:
            rejected.append(
                {"field": "wiki_scope.rung", "reason": "wiki_scope.rung is required (arc_index, season_page or whole_wiki)"}
            )
        return None
    if "wiki" not in out:
        if "wiki" not in attempted:
            rejected.append({"field": "wiki_scope.wiki", "reason": "wiki_scope.wiki is required"})
        return None
    return out


def _validate_obj(data):
    shared = {}
    rejected = []
    for key, value in data.items():
        if key not in SHAREABLE_KEYS:
            rejected.append({"field": key, "reason": "not a shareable key"})
            continue
        if key == "show":
            try:
                shared["show"] = _clean_text(value, "show")
            except _Reject as exc:
                rejected.append({"field": "show", "reason": str(exc)})
        elif key in ("names", "phrases"):
            try:
                shared[key] = _clean_terms(value, key, rejected)
            except _Reject as exc:
                rejected.append({"field": key, "reason": str(exc)})
        elif key == "hard_fixes":
            try:
                shared["hard_fixes"] = _clean_fixes(value, rejected)
            except _Reject as exc:
                rejected.append({"field": "hard_fixes", "reason": str(exc)})
        elif key == "wiki":
            try:
                shared["wiki"] = _wiki(value)
            except _Reject as exc:
                rejected.append({"field": "wiki", "reason": str(exc)})
        elif key == "wiki_scope":
            scope = _clean_wiki_scope(value, rejected)
            if scope is not None:
                shared["wiki_scope"] = scope
        elif key == "arc_aliases":
            try:
                if not isinstance(value, dict):
                    raise _Reject("arc_aliases must be an object")
                aliases = {}
                for index, (raw_key, raw_value) in enumerate(value.items()):
                    if index >= MAX_ENTRIES:
                        rejected.append(
                            {
                                "field": "arc_aliases",
                                "reason": f"arc_aliases has more than {MAX_ENTRIES} entries; extra entries dropped",
                            }
                        )
                        break
                    try:
                        clean_key = _clean_text(raw_key, "arc_aliases key")
                        clean_value = _clean_text(raw_value, "arc_aliases value")
                    except _Reject as exc:
                        rejected.append({"field": f"arc_aliases[{raw_key}]", "reason": str(exc)})
                        continue
                    aliases[clean_key] = clean_value
                shared["arc_aliases"] = aliases
            except _Reject as exc:
                rejected.append({"field": "arc_aliases", "reason": str(exc)})
        elif key == "arc_waived":
            try:
                if not isinstance(value, list):
                    raise _Reject("arc_waived must be a list")
                waived = []
                for index, item in enumerate(value):
                    if index >= MAX_ENTRIES:
                        rejected.append(
                            {
                                "field": "arc_waived",
                                "reason": f"arc_waived has more than {MAX_ENTRIES} entries; extra entries dropped",
                            }
                        )
                        break
                    try:
                        waived.append(_clean_text(item, "arc_waived item"))
                    except _Reject as exc:
                        rejected.append({"field": f"arc_waived[{index}]", "reason": str(exc)})
                shared["arc_waived"] = waived
            except _Reject as exc:
                rejected.append({"field": "arc_waived", "reason": str(exc)})
        elif key == "initial_prompt":
            try:
                shared["initial_prompt"] = _clean_prompt(value)
            except _Reject as exc:
                rejected.append({"field": "initial_prompt", "reason": str(exc)})
    return shared, rejected


def validate_shared(raw):
    """Parse untrusted shared-glossary bytes into ``(shareable_dict, rejected_list)``.

    ``rejected`` is a list of ``{"field": ..., "reason": ...}`` records for every dropped key, field or entry.
    Malformed input (not UTF-8, not JSON, not an object, too large) raises ``ValueError`` with a clear message.
    """
    if not isinstance(raw, (bytes, bytearray)):
        raise ValueError("raw must be bytes")
    if len(raw) > MAX_BODY:
        raise ValueError(f"shared glossary is too large: {len(raw)} bytes (max {MAX_BODY})")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("shared glossary is not valid UTF-8") from exc

    def pairs_hook(pairs):
        out = {}
        for key, value in pairs:
            if key in out:
                raise _DuplicateKey(f"duplicate JSON key {key!r}")
            out[key] = value
        return out

    try:
        data = json.loads(text, object_pairs_hook=pairs_hook)
    except _DuplicateKey:
        raise
    except ValueError as exc:
        raise ValueError(f"shared glossary is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("shared glossary must be a JSON object")
    return _validate_obj(data)


def _fold(value):
    return unicodedata.normalize("NFC", str(value)).casefold()


def _merge_term_list(merged, shared, name, added, skipped):
    items = shared.get(name)
    if not isinstance(items, list):
        return
    local_value = merged.get(name)
    if name in merged and local_value is not None and not isinstance(local_value, list):
        skipped["fields"].append(name)
        return
    target = local_value if isinstance(local_value, list) else []
    seen = {_fold(term) for term in target}
    for term in items:
        if not isinstance(term, str):
            continue
        clean = unicodedata.normalize("NFC", term.strip())
        if not clean:
            continue
        folded = _fold(clean)
        if folded in seen:
            skipped[name].append(clean)
            continue
        target.append(clean)
        seen.add(folded)
        added[name].append(clean)
    if name not in merged or merged[name] is None:
        if target:
            merged[name] = target


def _merge_fixes(merged, shared, added, skipped, conflicts):
    incoming = shared.get("hard_fixes")
    if not isinstance(incoming, dict):
        return
    local_value = merged.get("hard_fixes")
    if "hard_fixes" in merged and local_value is not None and not isinstance(local_value, dict):
        skipped["fields"].append("hard_fixes")
        return
    fixes = local_value if isinstance(local_value, dict) else {}
    by_fold = {_fold(key): key for key in fixes}
    changed = False
    for raw_key, raw_value in incoming.items():
        if not isinstance(raw_key, str) or not isinstance(raw_value, str):
            continue
        key = unicodedata.normalize("NFC", raw_key.strip())
        value = unicodedata.normalize("NFC", raw_value.strip())
        folded = _fold(key)
        if folded in by_fold:
            local_key = by_fold[folded]
            if fixes[local_key] == value:
                skipped["hard_fixes"].append(key)
            else:
                conflicts.append({"field": "hard_fixes", "key": key, "local": fixes[local_key], "shared": value})
            continue
        fixes[key] = value
        by_fold[folded] = key
        added["hard_fixes"][key] = value
        changed = True
    if ("hard_fixes" not in merged or merged["hard_fixes"] is None) and changed:
        merged["hard_fixes"] = fixes


def _merge_scalars(merged, shared, added, skipped, conflicts):
    for field in ("show", "wiki", "wiki_scope", "initial_prompt"):
        if field not in shared:
            continue
        shared_value = shared[field]
        if shared_value is None or shared_value == "" or shared_value == [] or shared_value == {}:
            continue
        local_value = merged.get(field)
        local_empty = field not in merged or local_value is None or local_value == "" or local_value == [] or local_value == {}
        if local_empty:
            merged[field] = copy.deepcopy(shared_value)
            added["fields"][field] = copy.deepcopy(shared_value)
        else:
            skipped["fields"].append(field)
            if local_value != shared_value:
                conflicts.append(
                    {
                        "field": field,
                        "local": copy.deepcopy(local_value),
                        "shared": copy.deepcopy(shared_value),
                    }
                )


def _merge_arc_aliases(merged, shared, added, skipped, conflicts):
    incoming = shared.get("arc_aliases")
    if not isinstance(incoming, dict):
        return
    local_value = merged.get("arc_aliases")
    if "arc_aliases" in merged and local_value is not None and not isinstance(local_value, dict):
        skipped["fields"].append("arc_aliases")
        return
    aliases = local_value if isinstance(local_value, dict) else {}
    changed = False
    for raw_key, raw_value in incoming.items():
        if not isinstance(raw_key, str) or not isinstance(raw_value, str):
            continue
        key = unicodedata.normalize("NFC", raw_key.strip())
        value = unicodedata.normalize("NFC", raw_value.strip())
        if key in aliases:
            if aliases[key] == value:
                skipped["arc_aliases"].append(key)
            else:
                conflicts.append({"field": "arc_aliases", "key": key, "local": aliases[key], "shared": value})
            continue
        aliases[key] = value
        added["arc_aliases"][key] = value
        changed = True
    if ("arc_aliases" not in merged or merged["arc_aliases"] is None) and changed:
        merged["arc_aliases"] = aliases


def _merge_arc_waived(merged, shared, added, skipped):
    incoming = shared.get("arc_waived")
    if not isinstance(incoming, list):
        return
    local_value = merged.get("arc_waived")
    if "arc_waived" in merged and local_value is not None and not isinstance(local_value, list):
        skipped["fields"].append("arc_waived")
        return
    waived = local_value if isinstance(local_value, list) else []
    seen = {item for item in waived if isinstance(item, str)}
    changed = False
    for raw_item in incoming:
        if not isinstance(raw_item, str):
            continue
        item = unicodedata.normalize("NFC", raw_item.strip())
        if item in seen:
            skipped["arc_waived"].append(item)
            continue
        waived.append(item)
        seen.add(item)
        added["arc_waived"].append(item)
        changed = True
    if ("arc_waived" not in merged or merged["arc_waived"] is None) and changed:
        merged["arc_waived"] = waived


def merge_into(local, shared):
    """Merge ``shared`` additively into ``local`` and return ``(merged, report)``.

    Neither input is mutated.  Local values, local order and every local key (including unknown keys) survive;
    shared only fills absent/empty scalars and appends missing terms/fixes.  ``report`` has ``added``,
    ``skipped`` and ``conflicts``.
    """
    if not isinstance(local, dict) or not isinstance(shared, dict):
        raise ValueError("local and shared must be JSON objects")
    merged = copy.deepcopy(local)
    added = {
        "names": [],
        "phrases": [],
        "hard_fixes": {},
        "arc_aliases": {},
        "arc_waived": [],
        "fields": {},
    }
    skipped = {
        "names": [],
        "phrases": [],
        "hard_fixes": [],
        "arc_aliases": [],
        "arc_waived": [],
        "fields": [],
    }
    conflicts = []

    _merge_term_list(merged, shared, "names", added, skipped)
    _merge_term_list(merged, shared, "phrases", added, skipped)
    _merge_fixes(merged, shared, added, skipped, conflicts)
    _merge_scalars(merged, shared, added, skipped, conflicts)
    _merge_arc_aliases(merged, shared, added, skipped, conflicts)
    _merge_arc_waived(merged, shared, added, skipped)
    return merged, {"added": added, "skipped": skipped, "conflicts": conflicts}


def share_copy(local):
    """Return ``(shareable_dict, dropped_names_count)`` for publishing a local glossary.

    Ordinary single-word names are dropped unless the file is ``_curated`` or the term is in ``verified``;
    multi-word names stay.  Only shareable keys are emitted, with no review state, caches or ``_`` keys, and
    the returned dict passes ``validate_shared``.
    """
    if not isinstance(local, dict):
        raise ValueError("local must be a JSON object")
    curated = bool(local.get("_curated"))
    raw_verified = local.get("verified")
    verified = (
        {unicodedata.normalize("NFC", term.strip()) for term in raw_verified if isinstance(term, str)}
        if isinstance(raw_verified, list)
        else set()
    )
    dropped = 0
    candidate = {}
    if "names" in local:
        names = local["names"]
        if isinstance(names, list):
            kept = []
            for item in names:
                if isinstance(item, str) and not curated:
                    clean = unicodedata.normalize("NFC", item.strip())
                    single_word = bool(clean) and not any(ch.isspace() for ch in clean)
                    if single_word and glossary.is_ordinary_word(clean) and clean not in verified:
                        dropped += 1
                        continue
                kept.append(item)
            candidate["names"] = kept
        else:
            candidate["names"] = names
    for key in SHAREABLE_KEYS:
        if key == "names" or key not in local:
            continue
        candidate[key] = copy.deepcopy(local[key])
    clean, _rejected = _validate_obj(candidate)
    encoded = json.dumps(clean, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if len(encoded) > MAX_BODY:
        raise ValueError(f"shareable copy is too large: {len(encoded)} bytes (max {MAX_BODY})")
    validated, rejected = validate_shared(encoded)
    if rejected:
        first = rejected[0]
        raise ValueError(f"shareable copy failed validation at {first['field']}: {first['reason']}")
    return validated, dropped
