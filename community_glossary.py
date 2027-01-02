"""Pure validation, merge and share-copy helpers for community glossaries.

No network I/O: validates untrusted shared JSON with the editor's term rules and the verifier's wiki
URL guards, merges additively with local data winning, prepares a review-state-free share copy and cleans
ordinary words out of glossaries that are published as is.
"""

from __future__ import annotations

import copy
import json
import re
import unicodedata

import common
import glossary
import glossary_verify
import review_glossary
from review_glossary import _BAD_CATEGORIES

SHAREABLE_KEYS = (
    "show",
    "names",
    "phrases",
    "exact_only",
    "hard_fixes",
    "wiki",
    "wiki_scope",
    "arc_aliases",
    "arc_waived",
    "initial_prompt",
)
MAX_BODY, MAX_ENTRIES, MAX_PROMPT, MAX_WIKI, MAX_SEASON_OFFSET, MAX_EPISODE = 64 * 1024, 2000, 512, 300, 10000, 100000
_WIKI_SCOPE_STR_KEYS = ("index_page", "part", "arc_column", "episode_column", "season_page", "episode_list_page")
_WIKI_SCOPE_KEYS = _WIKI_SCOPE_STR_KEYS + ("rung", "wiki", "season_parts", "season_offsets", "uncovered_ok")
_RUNGS = ("arc_index", "season_page", "whole_wiki")
_UNCOVERED_RE = re.compile(r"^\s*(\d+)\s*(?:[-–—]\s*(\d+))?\s*$")


class _Reject(Exception):
    """A single field or entry failed validation; the message is the human-readable reason."""


class _DuplicateKey(ValueError):
    """The JSON input contains the same object key twice."""


def _safe_key(value) -> str:
    """A key label that is always UTF-8 encodable, even when the key carried a lone surrogate."""
    text = str(value)
    return ascii(text) if any(unicodedata.category(char) in _BAD_CATEGORIES for char in text) else text


def _fold(value) -> str:
    return unicodedata.normalize("NFC", str(value)).casefold()


def _reject(rejected, field, reason) -> None:
    rejected.append({"field": field, "reason": reason})


def _reject_constant(token: str):
    raise ValueError(f"invalid JSON constant {token}")


def _text(value, key, what):
    try:
        return review_glossary._text(value, key, what)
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
    if any(unicodedata.category(char) in _BAD_CATEGORIES for char in value):
        raise _Reject(f"{what} must not contain control or invisible characters")
    return value


def _clean_prompt(value):
    if not isinstance(value, str):
        raise _Reject("initial_prompt must be a string")
    value = unicodedata.normalize("NFC", value.strip())
    if len(value) > MAX_PROMPT:
        raise _Reject(f"initial_prompt must be at most {MAX_PROMPT} characters")
    if any(char in "\r\n" for char in value) or any(unicodedata.category(char) in _BAD_CATEGORIES for char in value):
        raise _Reject("initial_prompt must be one line without control or invisible characters")
    return value


def _wiki(value):
    clean = _clean_text(value, "wiki", max_len=MAX_WIKI, allow_empty=True)
    if not clean:
        return ""
    api = glossary_verify.normalize_api(clean)
    if api is None:
        raise _Reject("wiki must be a public https URL with no credentials, e.g. https://yugioh.fandom.com")
    problem = glossary_verify._wiki_fetch_problem(api, ("https",))
    if problem:
        raise _Reject(f"disallowed wiki url: {problem}")
    return clean


def _bounded_items(value, field, rejected, *, is_map):
    if is_map:
        if not isinstance(value, dict):
            raise _Reject(f"{field} must be an object")
        items = value.items()
    else:
        if not isinstance(value, list):
            raise _Reject(f"{field} must be a list")
        items = enumerate(value)
    for index, item in enumerate(items):
        if index >= MAX_ENTRIES:
            _reject(rejected, field, f"{field} has more than {MAX_ENTRIES} entries; extra entries dropped")
            break
        yield item


def _bounded_list(value, field, rejected, cleaner):
    out = []
    for index, item in _bounded_items(value, field, rejected, is_map=False):
        try:
            out.append(cleaner(item))
        except _Reject as exc:
            _reject(rejected, f"{field}[{index}]", str(exc))
    return out


def _bounded_map(value, field, rejected, cleaner):
    out = {}
    for raw_key, raw_value in _bounded_items(value, field, rejected, is_map=True):
        try:
            clean_key, clean_value = cleaner(raw_key, raw_value)
        except _Reject as exc:
            _reject(rejected, f"{field}[{_safe_key(raw_key)}]", str(exc))
            continue
        out[clean_key] = clean_value
    return out


def _clean_terms(value, key, rejected):
    return _bounded_list(value, key, rejected, lambda item: _text(item, key, "term"))


def _clean_marks(value, rejected):
    # One list holds marked names and marked phrases, so each entry takes the limits of its shape.
    def clean(item):
        return _text(item, "phrases" if isinstance(item, str) and " " in item.strip() else "names", "term")

    return _bounded_list(value, "exact_only", rejected, clean)


def _clean_fixes(value, rejected):
    out, seen = {}, {}
    for key, raw_value in _bounded_items(value, "hard_fixes", rejected, is_map=True):
        try:
            clean_key = _text(key, "hard_fixes", "hard_fixes key")
            clean_value = _text(raw_value, "hard_fixes", "hard_fixes value")
        except _Reject as exc:
            _reject(rejected, f"hard_fixes[{_safe_key(key)}]", str(exc))
            continue
        if clean_key.casefold() == clean_value.casefold():
            _reject(rejected, f"hard_fixes[{clean_key}]", "hard_fixes value must differ from its key ignoring case")
            continue
        folded = clean_key.casefold()
        if folded in seen:
            _reject(rejected, f"hard_fixes[{clean_key}]", "duplicate hard_fixes key ignoring case")
            continue
        seen[folded] = clean_key
        out[clean_key] = clean_value
    return out


def _clean_wiki_rung(value):
    cleaned = _clean_text(value, "wiki_scope.rung")
    if cleaned not in _RUNGS:
        raise _Reject("wiki_scope.rung must be arc_index, season_page or whole_wiki")
    return cleaned


def _clean_wiki_url(value):
    cleaned = _clean_text(value, "wiki_scope.wiki", max_len=MAX_WIKI)
    problem = glossary_verify._wiki_fetch_problem(cleaned, ("https",))
    if problem:
        raise _Reject(f"disallowed wiki url: {problem}")
    return cleaned


def _clean_season_offset(value):
    if isinstance(value, bool) or not isinstance(value, int):
        raise _Reject("wiki_scope.season_offsets value must be an integer")
    if abs(value) > MAX_SEASON_OFFSET:
        raise _Reject(f"wiki_scope.season_offsets value must be between -{MAX_SEASON_OFFSET} and {MAX_SEASON_OFFSET}")
    return value


def _clean_uncovered_item(item):
    if isinstance(item, str):
        cleaned = _clean_text(item, "wiki_scope.uncovered_ok item")
        match = _UNCOVERED_RE.fullmatch(cleaned)
        if not match:
            raise _Reject("uncovered_ok entries must be episode numbers or lo-hi strings")
        low = int(match.group(1))
        high = int(match.group(2)) if match.group(2) is not None else low
        if max(low, high) > MAX_EPISODE:
            raise _Reject(f"uncovered_ok episode numbers must be at most {MAX_EPISODE}")
        return cleaned
    if isinstance(item, int) and not isinstance(item, bool):
        if item < 0:
            raise _Reject("uncovered_ok episode numbers cannot be negative")
        if item > MAX_EPISODE:
            raise _Reject(f"uncovered_ok episode numbers must be at most {MAX_EPISODE}")
        return item
    raise _Reject("uncovered_ok entries must be episode numbers or lo-hi strings")


def _clean_wiki_scope_value(key, raw_value, rejected):
    if key in _WIKI_SCOPE_STR_KEYS:
        return _clean_text(raw_value, f"wiki_scope.{key}")
    if key == "rung":
        return _clean_wiki_rung(raw_value)
    if key == "wiki":
        return _clean_wiki_url(raw_value)
    if key == "season_parts":
        return _bounded_map(
            raw_value,
            "wiki_scope.season_parts",
            rejected,
            lambda season, part: (
                _clean_text(season, "wiki_scope.season_parts key"),
                _clean_text(part, "wiki_scope.season_parts value"),
            ),
        )
    if key == "season_offsets":
        return _bounded_map(
            raw_value,
            "wiki_scope.season_offsets",
            rejected,
            lambda season, offset: (_clean_text(season, "wiki_scope.season_offsets key"), _clean_season_offset(offset)),
        )
    return _bounded_list(raw_value, "wiki_scope.uncovered_ok", rejected, _clean_uncovered_item)


def _missing_scope_required(out, attempted, rejected) -> bool:
    if "rung" not in out:
        if "rung" not in attempted:
            _reject(rejected, "wiki_scope.rung", "wiki_scope.rung is required (arc_index, season_page or whole_wiki)")
        return True
    if "wiki" not in out:
        if "wiki" not in attempted:
            _reject(rejected, "wiki_scope.wiki", "wiki_scope.wiki is required")
        return True
    return False


def _clean_wiki_scope(value, rejected):
    if not isinstance(value, dict):
        _reject(rejected, "wiki_scope", "wiki_scope must be an object")
        return None
    out, attempted = {}, set()
    for raw_key, raw_value in value.items():
        if raw_key == "deny":
            _reject(rejected, "wiki_scope.deny", "local-only deny regexes are not shared")
            continue
        if raw_key not in _WIKI_SCOPE_KEYS:
            _reject(rejected, f"wiki_scope.{_safe_key(raw_key)}", "not a shareable wiki_scope key")
            continue
        attempted.add(raw_key)
        try:
            out[raw_key] = _clean_wiki_scope_value(raw_key, raw_value, rejected)
        except _Reject as exc:
            _reject(rejected, f"wiki_scope.{_safe_key(raw_key)}", str(exc))
    return None if _missing_scope_required(out, attempted, rejected) else out


_SHARED_CLEANERS = {
    "show": lambda value, _r: _clean_text(value, "show"),
    "names": lambda value, r: _clean_terms(value, "names", r),
    "phrases": lambda value, r: _clean_terms(value, "phrases", r),
    "exact_only": lambda value, r: _clean_marks(value, r),
    "hard_fixes": lambda value, r: _clean_fixes(value, r),
    "wiki": lambda value, _r: _wiki(value),
    "wiki_scope": lambda value, r: _clean_wiki_scope(value, r),
    "arc_aliases": lambda value, r: _bounded_map(
        value,
        "arc_aliases",
        r,
        lambda k, v: (_clean_text(k, "arc_aliases key"), _clean_text(v, "arc_aliases value")),
    ),
    "arc_waived": lambda value, r: _bounded_list(value, "arc_waived", r, lambda item: _clean_text(item, "arc_waived item")),
    "initial_prompt": lambda value, _r: _clean_prompt(value),
}


def _validate_obj(data):
    shared, rejected = {}, []
    for key, value in data.items():
        safe_key = _safe_key(key)
        if not isinstance(key, str) or key not in _SHARED_CLEANERS:
            _reject(rejected, safe_key, "not a shareable key")
            continue
        try:
            cleaned = _SHARED_CLEANERS[key](value, rejected)
        except _Reject as exc:
            _reject(rejected, safe_key, str(exc))
            continue
        if cleaned is not None:
            shared[key] = cleaned
    return shared, rejected


def _pairs_hook(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise _DuplicateKey(f"duplicate JSON key {key!r}")
        out[key] = value
    return out


def _load_shared_json(text: str):
    if common.json_exceeds_depth(text):
        raise ValueError("shared glossary nesting is too deep")
    try:
        return json.loads(text, object_pairs_hook=_pairs_hook, parse_constant=_reject_constant)
    except _DuplicateKey:
        raise
    except RecursionError:
        raise ValueError("shared glossary nesting is too deep") from None
    except ValueError as exc:
        raise ValueError(f"shared glossary is not valid JSON: {exc}") from exc


def validate_shared(raw):
    """Return ``(shareable_dict, rejected_list)`` for untrusted bytes; malformed input raises ``ValueError``."""
    if not isinstance(raw, (bytes, bytearray)):
        raise ValueError("raw must be bytes")
    if len(raw) > MAX_BODY:
        raise ValueError(f"shared glossary is too large: {len(raw)} bytes (max {MAX_BODY})")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("shared glossary is not valid UTF-8") from exc
    data = _load_shared_json(text)
    if not isinstance(data, dict):
        raise ValueError("shared glossary must be a JSON object")
    return _validate_obj(data)


def _merge_target(merged, shared, field, kind, skipped):
    incoming = shared.get(field)
    if not isinstance(incoming, kind):
        return None, None
    local_value = merged.get(field)
    if field in merged and local_value is not None and not isinstance(local_value, kind):
        skipped["fields"].append(field)
        return None, None
    return incoming, local_value if isinstance(local_value, kind) else kind()


def _merge_unique_list(merged, shared, field, added, skipped, *, skip_empty):
    items, target = _merge_target(merged, shared, field, list, skipped)
    if items is None:
        return
    seen = {_fold(item) for item in target}
    for raw in items:
        if not isinstance(raw, str):
            continue
        clean = unicodedata.normalize("NFC", raw.strip())
        if skip_empty and not clean:
            continue
        folded = _fold(clean)
        if folded in seen:
            skipped[field].append(clean)
            continue
        target.append(clean)
        seen.add(folded)
        added[field].append(clean)
    if (field not in merged or merged[field] is None) and target:
        merged[field] = target


def _merge_unique_map(merged, shared, field, added, skipped, conflicts):
    incoming, target = _merge_target(merged, shared, field, dict, skipped)
    if incoming is None:
        return
    by_fold = {_fold(key): key for key in target}
    changed = False
    for raw_key, raw_value in incoming.items():
        if not isinstance(raw_key, str) or not isinstance(raw_value, str):
            continue
        key = unicodedata.normalize("NFC", raw_key.strip())
        value = unicodedata.normalize("NFC", raw_value.strip())
        folded = _fold(key)
        if folded in by_fold:
            local_key = by_fold[folded]
            local_raw = target[local_key]
            local_norm = unicodedata.normalize("NFC", local_raw) if isinstance(local_raw, str) else local_raw
            if local_norm == value:
                skipped[field].append(key)
            else:
                conflicts.append({"field": field, "key": key, "local": local_raw, "shared": value})
            continue
        target[key] = value
        by_fold[folded] = key
        added[field][key] = value
        changed = True
    if (field not in merged or merged[field] is None) and changed:
        merged[field] = target


def _merge_scalars(merged, shared, added, skipped, conflicts):
    for field in ("show", "wiki", "wiki_scope", "initial_prompt"):
        if field not in shared or shared.get(field) in (None, "", [], {}):
            continue
        shared_value = shared[field]
        local_value = merged.get(field)
        if field not in merged or local_value in (None, "", [], {}):
            merged[field] = copy.deepcopy(shared_value)
            added["fields"][field] = copy.deepcopy(shared_value)
            continue
        skipped["fields"].append(field)
        if local_value != shared_value:
            conflicts.append({"field": field, "local": copy.deepcopy(local_value), "shared": copy.deepcopy(shared_value)})


def _merge_marks(merged, shared, added):
    """Mark the terms this merge added that the shared copy marked. A term the local file already had keeps its local
    setting, so an unmarked local name stays fuzzy."""
    glossary.clean_exact_only(merged)
    marked = {_fold(term) for term in glossary.exact_only_names(shared.get("exact_only"), shared.get("show", ""))}
    new = [term for term in added["names"] + added["phrases"] if _fold(term) in marked]
    if new:
        merged["exact_only"] = (merged.get("exact_only") or []) + new


def merge_into(local, shared):
    """Return ``(merged, report)``; adds only, keeps local values/order/unknown keys, mutates neither input."""
    if not isinstance(local, dict) or not isinstance(shared, dict):
        raise ValueError("local and shared must be JSON objects")
    merged = copy.deepcopy(local)
    added = {"names": [], "phrases": [], "hard_fixes": {}, "arc_aliases": {}, "arc_waived": [], "fields": {}}
    skipped = {"names": [], "phrases": [], "hard_fixes": [], "arc_aliases": [], "arc_waived": [], "fields": []}
    conflicts = []
    _merge_unique_list(merged, shared, "names", added, skipped, skip_empty=True)
    _merge_unique_list(merged, shared, "phrases", added, skipped, skip_empty=True)
    _merge_marks(merged, shared, added)
    _merge_unique_map(merged, shared, "hard_fixes", added, skipped, conflicts)
    _merge_scalars(merged, shared, added, skipped, conflicts)
    _merge_unique_map(merged, shared, "arc_aliases", added, skipped, conflicts)
    _merge_unique_list(merged, shared, "arc_waived", added, skipped, skip_empty=False)
    return merged, {"added": added, "skipped": skipped, "conflicts": conflicts}


def _split_ordinary(local):
    """``(kept, removed)`` over ``local["names"]``. Removed: ordinary single words, unless the file is curated or the
    word is verified. The one rule for share copies and for cleaning published files (#230)."""
    names = local["names"]
    if not isinstance(names, list) or local.get("_curated"):
        return names, []
    raw_verified = local.get("verified")
    verified = (
        {_fold(term.strip()) for term in raw_verified if isinstance(term, str)} if isinstance(raw_verified, list) else set()
    )
    kept, removed = [], []
    for item in names:
        if isinstance(item, str):
            clean = unicodedata.normalize("NFC", item.strip())
            single_word = bool(clean) and not any(char.isspace() for char in clean)
            if single_word and glossary.is_ordinary_word(clean) and _fold(clean) not in verified:
                removed.append(clean)
                continue
        kept.append(item)
    return kept, removed


def clean_glossary(doc):
    """Return ``(cleaned_copy, removed_names)`` for a glossary file that is published as is.

    Unlike ``share_copy`` it keeps every other key: ``verified`` and ``_curated`` are what protect names on the next run."""
    if not isinstance(doc, dict):
        raise ValueError("glossary must be a JSON object")
    cleaned = copy.deepcopy(doc)
    if "names" not in cleaned:
        return cleaned, []
    if not isinstance(cleaned["names"], list):
        raise ValueError("names must be a list")
    cleaned["names"], removed = _split_ordinary(cleaned)
    if removed and isinstance(cleaned.get("exact_only"), list):
        gone = {_fold(term) for term in removed}
        cleaned["exact_only"] = [t for t in cleaned["exact_only"] if not (isinstance(t, str) and _fold(t.strip()) in gone)]
    return cleaned, removed


def share_copy(local):
    """Return ``(shareable_dict, dropped_names_count)``; drops ordinary single words unless verified/curated."""
    if not isinstance(local, dict):
        raise ValueError("local must be a JSON object")
    own_keys = ("names", "exact_only")
    candidate = {key: copy.deepcopy(local[key]) for key in SHAREABLE_KEYS if key not in own_keys and key in local}
    dropped = 0
    if "names" in local:
        candidate["names"], removed = _split_ordinary(local)
        dropped = len(removed)
    marks = glossary.exact_only_names(local.get("exact_only"), local.get("show", ""))
    if marks:
        candidate["exact_only"] = marks
    clean, _rejected = _validate_obj(candidate)
    # Only marks for terms that are sent: a dropped ordinary word must not leave the copy through its mark.
    sent = {_fold(term) for term in clean.get("names", []) + clean.get("phrases", [])}
    if "exact_only" in clean:
        clean["exact_only"] = [term for term in clean["exact_only"] if _fold(term) in sent]
    encoded = json.dumps(clean, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if len(encoded) > MAX_BODY:
        raise ValueError(f"shareable copy is too large: {len(encoded)} bytes (max {MAX_BODY})")
    validated, rejected = validate_shared(encoded)
    if rejected:
        first = rejected[0]
        raise ValueError(f"shareable copy failed validation at {first['field']}: {first['reason']}")
    return validated, dropped
