"""Community glossary validation, merge, share-copy, download and preview/apply handlers.

``validate_shared``, ``merge_into`` and ``share_copy`` are pure. The fetcher functions read only
from the fixed public glossary repository (or an injected loopback test server) with size caps,
checksum verification and same-host redirects; applying a download holds the glossary lock, checks
the expected local version and writes through the editor's backup/atomic-replace path.
"""

from __future__ import annotations

import copy
import datetime
import hashlib
import json
import posixpath
import re
import time
import unicodedata
from collections import Counter

import glossary
import glossary_verify
import review_glossary
from review_glossary import _BAD_CATEGORIES

SHAREABLE_KEYS = ("show", "names", "phrases", "hard_fixes", "wiki", "wiki_scope", "arc_aliases", "arc_waived", "initial_prompt")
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


def _merge_unique_list(merged, shared, field, added, skipped, *, skip_empty, skip_reason=None, skipped_reasons=None):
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
        if skip_reason is not None:
            reason = skip_reason(clean, target)
            if reason:
                skipped[field].append(clean)
                if skipped_reasons is not None:
                    skipped_reasons.append({"field": field, "key": clean, "reason": reason})
                continue
        target.append(clean)
        seen.add(folded)
        added[field].append(clean)
    if (field not in merged or merged[field] is None) and target:
        merged[field] = target


def _local_token_fixes(local: dict) -> dict:
    """The local hard fixes that act on one token, the shape ``glossary._fix_token`` takes."""
    fixes = local.get("hard_fixes")
    if not isinstance(fixes, dict):
        return {}
    return {str(key).lower(): value for key, value in fixes.items() if " " not in str(key).lower()}


def _local_protected_words(local: dict) -> list[tuple[str, str]]:
    """Words of the local names, phrases and hard-fix values with their category."""
    out: list[tuple[str, str]] = []
    seen: set[str] = set()

    def add_words(value, category: str) -> None:
        if not isinstance(value, str):
            return
        for word in value.split():
            if word in seen:
                continue
            seen.add(word)
            out.append((word, category))

    names = local.get("names")
    if isinstance(names, list):
        for value in names:
            add_words(value, "name")
    phrases = local.get("phrases")
    if isinstance(phrases, list):
        for value in phrases:
            add_words(value, "phrase")
    fixes = local.get("hard_fixes")
    if isinstance(fixes, dict):
        for value in fixes.values():
            add_words(value, "hard-fix value")
    return out


def _name_guard_candidates(shared, protected, local_names, token_fixes):
    """Map each shared name to the local words whose correction it could possibly change.

    The full guard asks ``glossary._fix_token`` for every protected word against every shared
    name, which is quadratic in a large glossary and scans the growing name list each time.
    This prefilter keeps the exact same check but only for words that can reach a name tier
    (token fixes, already-correct local names, short tokens, apostrophes and English words are
    inert) and only for shared names that can match by exact name, fuzzy edit distance or
    Metaphone. A shared name with no candidates is mapped to an empty list."""
    shared_names = []
    seen = set()
    raw_names = shared.get("names") if isinstance(shared, dict) else None
    if isinstance(raw_names, list):
        for raw in raw_names:
            if not isinstance(raw, str):
                continue
            clean = unicodedata.normalize("NFC", raw.strip())
            if clean and clean not in seen:
                seen.add(clean)
                shared_names.append(clean)
    candidates = {name: [] for name in shared_names}
    if not shared_names or not protected:
        return candidates
    local_lower = {name.lower() for name in local_names}
    name_counters = [Counter(name) for name in shared_names]
    by_len = {}
    by_lower = {}
    by_code = {}
    jellyfish = glossary.jellyfish
    for index, name in enumerate(shared_names):
        by_len.setdefault(len(name), []).append(index)
        by_lower.setdefault(name.lower(), []).append(index)
        if jellyfish is not None:
            code = jellyfish.metaphone(name)
            if code:
                by_code.setdefault(code, []).append(index)
    for word, category in protected:
        match = glossary._TOKEN_RE.match(word)
        if not match:
            continue
        _pre, core, _post = match.groups()
        low = core.lower()
        if low in token_fixes or glossary._fix_possessive(word, token_fixes) is not None:
            continue
        if low in local_lower:
            continue
        if len(core) < glossary.MIN_FUZZY_LEN or "'" in core or glossary.is_english(low):
            continue
        found = set(by_lower.get(low, ()))
        if jellyfish is not None:
            code = jellyfish.metaphone(low)
            if len(code) >= glossary.MIN_PHONETIC_CODE_LEN:
                found.update(by_code.get(code, ()))
        title = core.title()
        title_chars = Counter(title)
        title_len = len(title)
        cutoff = glossary.fuzzy_cutoff(len(core))
        for name_len, indexes in by_len.items():
            if 2 * min(title_len, name_len) / (title_len + name_len) < cutoff:
                continue
            required = cutoff * (title_len + name_len) / 2
            for index in indexes:
                overlap = sum((title_chars & name_counters[index]).values())
                if overlap + 1e-9 >= required:
                    found.add(index)
        for index in found:
            candidates[shared_names[index]].append((word, category))
    return candidates


def _name_skip_reason(name, target, candidates, baseline_for, token_fixes):
    """Why adding this shared name would change a word of a local name, phrase or fix value."""
    merged_names = [item for item in [*target, name] if isinstance(item, str)]
    for word, category in candidates:
        before = baseline_for(word)
        after = glossary._fix_token(word, merged_names, token_fixes)
        if after != before:
            return f"would change the local {category} word {before[0]!r} to {after[0]!r}"
    return None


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


def _parse_selected_hard_fixes(raw):
    if raw is None:
        return set()
    if isinstance(raw, dict):
        raw = list(raw.keys())
    elif isinstance(raw, (tuple, set, frozenset)):
        raw = list(raw)
    if not isinstance(raw, list) or any(not isinstance(key, str) or not key.strip() for key in raw):
        raise ValueError("selected_hard_fixes must be a list of hard-fix keys")
    return {_fold(key.strip()) for key in raw}


def _merge_hard_fixes(merged, shared, added, skipped, conflicts, available, selected):
    """Never add a shared hard fix automatically: list every new key as a user choice."""
    incoming, target = _merge_target(merged, shared, "hard_fixes", dict, skipped)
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
                skipped["hard_fixes"].append(key)
            else:
                conflicts.append({"field": "hard_fixes", "key": key, "local": local_raw, "shared": value})
            continue
        if folded in selected:
            target[key] = value
            by_fold[folded] = key
            added["hard_fixes"][key] = value
            changed = True
        else:
            available[key] = value
    if ("hard_fixes" not in merged or merged["hard_fixes"] is None) and changed:
        merged["hard_fixes"] = target


def _merge_scalars(merged, shared, added, skipped, conflicts):
    for field in ("show", "wiki", "wiki_scope", "initial_prompt"):
        if field not in shared or shared.get(field) in (None, "", [], {}):
            continue
        shared_value = shared[field]
        if field == "wiki_scope":
            if not isinstance(shared_value, dict):
                continue
            shared_value = {key: copy.deepcopy(value) for key, value in shared_value.items() if key in _WIKI_SCOPE_KEYS}
            if not shared_value:
                continue
        local_value = merged.get(field)
        if field not in merged or local_value in (None, "", [], {}):
            merged[field] = copy.deepcopy(shared_value)
            added["fields"][field] = copy.deepcopy(shared_value)
            continue
        skipped["fields"].append(field)
        if local_value != shared_value:
            conflicts.append({"field": field, "local": copy.deepcopy(local_value), "shared": copy.deepcopy(shared_value)})


def merge_into(local, shared, *, selected_hard_fixes=None):
    """Return ``(merged, report)``; adds only, keeps local values/order/unknown keys, mutates neither input.

    Names and phrases merge as before except a shared name that ``glossary._fix_token`` would
    use to change a word of the local names, phrases or hard-fix values is skipped with a reason.
    Shared hard fixes are never added automatically: every new shared fix is listed in
    ``available_hard_fixes`` and only those named in ``selected_hard_fixes`` are added."""
    if not isinstance(local, dict) or not isinstance(shared, dict):
        raise ValueError("local and shared must be JSON objects")
    selected = _parse_selected_hard_fixes(selected_hard_fixes)
    merged = copy.deepcopy(local)
    added = {"names": [], "phrases": [], "hard_fixes": {}, "arc_aliases": {}, "arc_waived": [], "fields": {}}
    skipped = {"names": [], "phrases": [], "hard_fixes": [], "arc_aliases": [], "arc_waived": [], "fields": []}
    conflicts = []
    skipped_reasons = []
    available_hard_fixes = {}
    protected = _local_protected_words(local)
    token_fixes = _local_token_fixes(local)
    local_names = (
        [name for name in local.get("names", []) if isinstance(name, str)] if isinstance(local.get("names"), list) else []
    )
    candidates_by_name = _name_guard_candidates(shared, protected, local_names, token_fixes)
    baseline_cache = {}

    def baseline_for(word):
        if word not in baseline_cache:
            baseline_cache[word] = glossary._fix_token(word, local_names, token_fixes)
        return baseline_cache[word]

    _merge_unique_list(
        merged,
        shared,
        "names",
        added,
        skipped,
        skip_empty=True,
        skip_reason=lambda name, target: _name_skip_reason(
            name, target, candidates_by_name.get(name, protected), baseline_for, token_fixes
        ),
        skipped_reasons=skipped_reasons,
    )
    _merge_unique_list(merged, shared, "phrases", added, skipped, skip_empty=True)
    _merge_hard_fixes(merged, shared, added, skipped, conflicts, available_hard_fixes, selected)
    _merge_scalars(merged, shared, added, skipped, conflicts)
    _merge_unique_map(merged, shared, "arc_aliases", added, skipped, conflicts)
    _merge_unique_list(merged, shared, "arc_waived", added, skipped, skip_empty=False)
    return merged, {
        "added": added,
        "skipped": skipped,
        "skipped_reasons": skipped_reasons,
        "conflicts": conflicts,
        "available_hard_fixes": available_hard_fixes,
    }


def _shareable_names(names, curated, verified):
    if not isinstance(names, list):
        return names, 0
    kept, dropped = [], 0
    for item in names:
        if isinstance(item, str) and not curated:
            clean = unicodedata.normalize("NFC", item.strip())
            single_word = bool(clean) and not any(char.isspace() for char in clean)
            if single_word and glossary.is_ordinary_word(clean) and _fold(clean) not in verified:
                dropped += 1
                continue
        kept.append(item)
    return kept, dropped


def share_copy(local):
    """Return ``(shareable_dict, dropped_names_count)``; drops ordinary single words unless verified/curated."""
    if not isinstance(local, dict):
        raise ValueError("local must be a JSON object")
    curated = bool(local.get("_curated"))
    raw_verified = local.get("verified")
    verified = (
        {_fold(term.strip()) for term in raw_verified if isinstance(term, str)} if isinstance(raw_verified, list) else set()
    )
    candidate = {key: copy.deepcopy(local[key]) for key in SHAREABLE_KEYS if key != "names" and key in local}
    dropped = 0
    if "names" in local:
        candidate["names"], dropped = _shareable_names(local["names"], curated, verified)
    clean, _rejected = _validate_obj(candidate)
    encoded = json.dumps(clean, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if len(encoded) > MAX_BODY:
        raise ValueError(f"shareable copy is too large: {len(encoded)} bytes (max {MAX_BODY})")
    validated, rejected = validate_shared(encoded)
    if rejected:
        first = rejected[0]
        raise ValueError(f"shareable copy failed validation at {first['field']}: {first['reason']}")
    return validated, dropped


# --- fixed-host fetch, matching, preview and apply ----------------------------

COMMUNITY_REPO = "XenaRathon/DubTitlerr-glossaries"
COMMUNITY_REF = "master"
RAW_BASE_URL = f"https://raw.githubusercontent.com/{COMMUNITY_REPO}/{COMMUNITY_REF}/"
INDEX_URL = RAW_BASE_URL + "index.json"
MAX_INDEX = 256 * 1024
MAX_RAW = 256 * 1024
FETCH_CONNECT_TIMEOUT = 5
FETCH_TIMEOUT = 15
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_TVDB_TAG = re.compile(r"\{tvdb-(\d+)\}", re.IGNORECASE)
_TVDB_ID = re.compile(r"^tvdb:(\d+)$", re.IGNORECASE)


class CommunityError(ValueError):
    """A clean, user-showable failure from the glossary downloader or index."""


def _url_origin(parts):
    scheme = (parts.scheme or "").lower()
    host = (parts.hostname or "").lower()
    if scheme not in ("http", "https") or not host:
        return None
    try:
        port = parts.port
    except ValueError:
        return None
    if port is None:
        port = 443 if scheme == "https" else 80
    return scheme, host, port


def _check_fetch_url(url):
    """Only the fixed glossary repository origin configured in RAW_BASE_URL/INDEX_URL is fetchable."""
    import urllib.parse

    if not isinstance(url, str) or not url:
        raise CommunityError("invalid download URL")
    try:
        parts = urllib.parse.urlsplit(url)
    except ValueError:
        raise CommunityError("invalid download URL") from None
    if not parts.scheme or not parts.netloc or not parts.hostname:
        raise CommunityError("invalid download URL")
    if parts.username or parts.password:
        raise CommunityError("download URL must not carry credentials")
    origin = _url_origin(parts)
    if origin is None:
        raise CommunityError("download URL must use http or https")
    allowed = set()
    for base in (RAW_BASE_URL, INDEX_URL):
        try:
            allowed.add(_url_origin(urllib.parse.urlsplit(base)))
        except ValueError:
            continue
    if origin not in allowed:
        raise CommunityError("download host is not the configured glossary repository")
    if origin[0] != "https" and origin[1] not in ("127.0.0.1", "localhost", "::1"):
        raise CommunityError("download host must use https")
    try:
        raw_base = urllib.parse.urlsplit(RAW_BASE_URL)
    except ValueError:
        raise CommunityError("invalid download URL") from None

    def decode_path(path):
        # Decode repeatedly so a percent-encoded (or double-encoded) dot segment cannot sneak past.
        decoded = path
        for _ in range(4):
            next_decoded = urllib.parse.unquote(decoded)
            if next_decoded == decoded:
                break
            decoded = next_decoded
        return decoded

    path = decode_path(parts.path)
    if "\\" in path or "\x00" in path:
        raise CommunityError("download URL path is invalid")
    if any(segment in (".", "..") for segment in path.split("/")):
        raise CommunityError("download URL must not contain dot segments")
    base_path = posixpath.normpath(decode_path(raw_base.path))
    normalized = posixpath.normpath(path)
    if base_path == "/":
        inside = normalized.startswith("/")
    else:
        inside = normalized == base_path or normalized.startswith(base_path.rstrip("/") + "/")
    if not inside:
        raise CommunityError("download URL is outside the glossary repository")


def _opener():
    import urllib.parse
    import urllib.request

    class _SameHostRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            new = urllib.parse.urlsplit(urllib.parse.urljoin(req.full_url, newurl))
            old = urllib.parse.urlsplit(req.full_url)
            if new.scheme != old.scheme or new.netloc != old.netloc:
                raise CommunityError("redirect off the glossary host refused")
            _check_fetch_url(new.geturl())
            return super().redirect_request(req, fp, code, msg, headers, newurl)

    return urllib.request.build_opener(_SameHostRedirect())


def _fetch(url, limit):
    import urllib.error
    import urllib.request

    _check_fetch_url(url)
    opener = _opener()
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "DubTitlerr-community-glossary/1", "Accept": "application/json"},
    )
    deadline = time.monotonic() + FETCH_TIMEOUT
    try:
        response = opener.open(request, timeout=FETCH_CONNECT_TIMEOUT)
    except CommunityError:
        raise
    except urllib.error.HTTPError as exc:
        raise CommunityError(f"download failed: HTTP {exc.code}") from None
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        reason = getattr(exc, "reason", exc)
        raise CommunityError(f"offline, nothing changed: {reason}") from None
    with response:
        length = response.headers.get("Content-Length")
        if length is not None:
            try:
                declared = int(length)
            except (TypeError, ValueError):
                declared = None
            if declared is not None and declared > limit:
                raise CommunityError(f"download too large (max {limit} bytes)")
        chunks = []
        total = 0
        read1 = getattr(response, "read1", None)
        reader = read1 if callable(read1) else response.read
        raw = getattr(getattr(response, "fp", None), "raw", None)
        sock = getattr(raw, "_sock", None)
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise CommunityError("offline, nothing changed: download timed out")
            if sock is not None:
                try:
                    sock.settimeout(min(FETCH_CONNECT_TIMEOUT, remaining))
                except OSError:
                    sock = None
            try:
                # read1 returns as soon as one byte is available, so a slow drip cannot hide behind a large read.
                chunk = reader(min(8192, limit - total + 1))
            except TimeoutError:
                raise CommunityError("offline, nothing changed: download timed out") from None
            except OSError as exc:
                if time.monotonic() >= deadline:
                    raise CommunityError("offline, nothing changed: download timed out") from None
                raise CommunityError(f"offline, nothing changed: {exc}") from None
            if not chunk:
                break
            chunks.append(chunk)
            total += len(chunk)
            if total > limit:
                raise CommunityError(f"download too large (max {limit} bytes)")
        return b"".join(chunks)


def _clean_index_file(value):
    if not isinstance(value, str) or not value or len(value) > 255:
        raise ValueError("entry file must be a plain .json basename (no path)")
    if any(char in value for char in ("/", "\\", "\x00")) or value in (".", "..") or value != value.strip():
        raise ValueError("entry file must be a plain .json basename (no path)")
    if not value.endswith(".json"):
        raise ValueError("entry file must be a .json basename")
    return value


def _clean_index_sha(value):
    if not isinstance(value, str) or not _SHA256_RE.fullmatch(value):
        raise ValueError("entry sha256 must be 64 lowercase hex characters")
    return value


def _clean_index_text(value, what, *, allow_empty=False):
    if not isinstance(value, str):
        raise ValueError(f"{what} must be a string")
    clean = unicodedata.normalize("NFC", value.strip())
    if not clean and not allow_empty:
        raise ValueError(f"{what} must not be empty")
    if any(unicodedata.category(char) in _BAD_CATEGORIES for char in clean):
        raise ValueError(f"{what} must not contain control or invisible characters")
    return clean


def _clean_index_scope(value):
    if value is None:
        return {"kind": "show"}
    if not isinstance(value, dict):
        raise ValueError("entry scope must be an object")
    kind = value.get("kind")
    if kind not in ("show", "season", "arc"):
        raise ValueError("entry scope kind must be show, season or arc")
    out = {"kind": kind}
    if kind == "season":
        season = value.get("season")
        if isinstance(season, bool) or not isinstance(season, int) or season < 0:
            raise ValueError("entry scope season must be a non-negative integer")
        out["season"] = season
    if kind == "arc":
        out["arc"] = _clean_index_text(value.get("arc"), "entry scope arc")
    return out


def _clean_index_entry(entry, index):
    if not isinstance(entry, dict):
        raise ValueError(f"index entry {index} must be an object")
    out = {
        "id": _clean_index_text(entry.get("id"), f"index entry {index} id"),
        "file": _clean_index_file(entry.get("file")),
        "sha256": _clean_index_sha(entry.get("sha256")),
    }
    for key in ("slug", "title"):
        if key in entry:
            out[key] = _clean_index_text(entry[key], f"index entry {index} {key}", allow_empty=True)
    if "year" in entry and entry["year"] is not None:
        year = entry["year"]
        if isinstance(year, bool) or not isinstance(year, int) or year < 0 or year > 9999:
            raise ValueError(f"index entry {index} year must be a valid year")
        out["year"] = year
    if "tvdb" in entry and entry["tvdb"] is not None:
        tvdb = entry["tvdb"]
        if isinstance(tvdb, bool) or not isinstance(tvdb, int) or tvdb <= 0:
            raise ValueError(f"index entry {index} tvdb must be a positive integer")
        out["tvdb"] = tvdb
    if "aliases" in entry:
        aliases = entry["aliases"]
        if not isinstance(aliases, list) or len(aliases) > 100:
            raise ValueError(f"index entry {index} aliases must be a list of at most 100 strings")
        out["aliases"] = [_clean_index_text(item, f"index entry {index} alias") for item in aliases]
    if "scope" in entry:
        out["scope"] = _clean_index_scope(entry["scope"])
    else:
        out["scope"] = {"kind": "show"}
    if "updated" in entry:
        out["updated"] = _clean_index_text(entry["updated"], f"index entry {index} updated", allow_empty=True)
    return out


def validate_index(raw):
    """Validate the glossary repository index; returns the normalized document or raises ``ValueError``."""
    if not isinstance(raw, (bytes, bytearray)):
        raise ValueError("index raw must be bytes")
    if len(raw) > MAX_INDEX:
        raise ValueError(f"index is too large: {len(raw)} bytes (max {MAX_INDEX})")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("index is not valid UTF-8") from exc
    try:
        doc = json.loads(text, object_pairs_hook=_pairs_hook, parse_constant=_reject_constant)
    except _DuplicateKey:
        raise ValueError("index has a duplicate JSON key") from None
    except RecursionError:
        raise ValueError("index nesting is too deep") from None
    except ValueError as exc:
        raise ValueError(f"index is not valid JSON: {exc}") from exc
    if not isinstance(doc, dict):
        raise ValueError("index must be a JSON object")
    if doc.get("schema") != 1 or isinstance(doc.get("schema"), bool):
        raise ValueError("index schema must be 1")
    entries = doc.get("entries")
    if not isinstance(entries, list) or len(entries) > 5000:
        raise ValueError("index entries must be a list of at most 5000 entries")
    clean_entries, seen = [], set()
    for index, entry in enumerate(entries):
        clean = _clean_index_entry(entry, index)
        if clean["id"] in seen:
            raise ValueError(f"index has a duplicate entry id {clean['id']!r}")
        seen.add(clean["id"])
        clean_entries.append(clean)
    out = {"schema": 1, "entries": clean_entries}
    if isinstance(doc.get("generated"), str):
        out["generated"] = doc["generated"]
    return out


def fetch_index(url=None, base_url=None):
    """Fetch and validate the index from the fixed host (or an injected loopback test server)."""
    if url is None:
        url = (base_url.rstrip("/") + "/index.json") if base_url is not None else INDEX_URL
    raw = _fetch(url, MAX_INDEX)
    try:
        return validate_index(raw)
    except CommunityError:
        raise
    except ValueError as exc:
        raise CommunityError(f"invalid glossary index: {exc}") from None


def _entry_file_and_sha(entry):
    if not isinstance(entry, dict):
        raise ValueError("entry must be an object")
    return _clean_index_file(entry.get("file")), _clean_index_sha(entry.get("sha256"))


def fetch_entry(entry, base_url=None):
    """Fetch one entry's raw bytes from the fixed host, checking its size cap and index sha256."""
    import urllib.parse

    file, expected_sha = _entry_file_and_sha(entry)
    base = RAW_BASE_URL if base_url is None else base_url
    if not isinstance(base, str) or not base:
        raise CommunityError("invalid download base URL")
    url = base.rstrip("/") + "/" + urllib.parse.quote(file, safe="()[]{}._-~")
    raw = _fetch(url, MAX_RAW)
    actual = hashlib.sha256(raw).hexdigest()
    if actual != expected_sha:
        raise CommunityError(f"checksum mismatch for {file}")
    return raw


def download_entry(entry, base_url=None):
    """Fetch an entry, verify its checksum and return ``(shared, rejected)``."""
    raw = fetch_entry(entry, base_url=base_url)
    try:
        return validate_shared(raw)
    except ValueError as exc:
        raise CommunityError(f"invalid shared glossary: {exc}") from None


def _tvdb_from(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, int) and value > 0:
        return value
    if isinstance(value, str):
        match = _TVDB_TAG.search(value)
        if match:
            return int(match.group(1))
        match = _TVDB_ID.fullmatch(value.strip())
        if match:
            return int(match.group(1))
    return None


def _norm_match_text(value):
    text = unicodedata.normalize("NFC", str(value)).casefold()
    text = re.sub(r"[^0-9a-z]+", " ", text)
    return " ".join(text.split())


def _split_show(stem):
    text = str(stem)
    tvdb = _tvdb_from(text)
    text = _TVDB_TAG.sub("", text).strip()
    year = None
    match = re.search(r"\((\d{4})\)\s*$", text)
    if match:
        year = int(match.group(1))
        text = text[: match.start()].strip()
    return tvdb, _norm_match_text(text), year


def _entry_year_from_text(entry):
    for value in [entry.get("title"), *(entry.get("aliases") or [])]:
        if isinstance(value, str):
            match = re.search(r"\((\d{4})\)", value)
            if match:
                return int(match.group(1))
    return None


def _entry_match_names(entry):
    names = set()
    for value in [entry.get("title"), entry.get("slug"), *(entry.get("aliases") or [])]:
        if not isinstance(value, str) or not value.strip():
            continue
        cleaned = _TVDB_TAG.sub("", value).strip()
        normalized = _norm_match_text(cleaned)
        if normalized:
            names.add(normalized)
        match = re.search(r"\((\d{4})\)\s*$", cleaned)
        if match:
            normalized = _norm_match_text(cleaned[: match.start()])
            if normalized:
                names.add(normalized)
    return names


def matching_entries(show, index):
    """Index entries that match the local show stem: TVDB id first, then normalized title/year and aliases."""
    if not isinstance(show, str) or not show.strip():
        return []
    entries = index.get("entries", []) if isinstance(index, dict) else (index if isinstance(index, list) else [])
    local_tvdb, local_title, local_year = _split_show(show)
    local_full = _norm_match_text(show)
    matches = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        entry_tvdb = _tvdb_from(entry.get("tvdb")) or _tvdb_from(entry.get("id")) or _tvdb_from(entry.get("file", ""))
        if local_tvdb is not None and entry_tvdb is not None:
            if local_tvdb == entry_tvdb:
                matches.append(entry)
            continue
        names = _entry_match_names(entry)
        if not ((local_title and local_title in names) or (local_full and local_full in names)):
            continue
        entry_year = entry.get("year")
        if isinstance(entry_year, bool) or not isinstance(entry_year, int):
            entry_year = _entry_year_from_text(entry)
        if local_year is not None and entry_year is not None and local_year != entry_year:
            continue
        matches.append(entry)
    return matches


def match_entry(show, index):
    """The single matching entry, or None when there is no match or the choice is ambiguous."""
    matches = matching_entries(show, index)
    return matches[0] if len(matches) == 1 else None


def _find_entry(index, ref):
    if not isinstance(ref, str) or not ref.strip():
        return None
    for entry in index.get("entries", []):
        if entry.get("id") == ref:
            return entry
    lowered = ref.casefold()
    for entry in index.get("entries", []):
        if str(entry.get("slug", "")).casefold() == lowered:
            return entry
    return None


def _source_meta(entry):
    return {
        key: copy.deepcopy(entry[key])
        for key in ("id", "slug", "title", "year", "tvdb", "file", "sha256", "scope", "aliases", "updated")
        if key in entry
    }


def _report_changed(report):
    return any(bool(value) for value in report["added"].values())


def _preview(entry, local, shared, rejected, local_version):
    _merged, report = merge_into(local, shared)
    community = local.get("_community")
    up_to_date = (
        isinstance(community, dict) and community.get("id") == entry.get("id") and community.get("sha256") == entry.get("sha256")
    )
    return {
        "source": _source_meta(entry),
        "added": report["added"],
        "available_hard_fixes": report.get("available_hard_fixes", {}),
        "skipped": report["skipped"],
        "skipped_reasons": report.get("skipped_reasons", []),
        "conflicts": report["conflicts"],
        "rejected": rejected,
        "changed": _report_changed(report),
        "update_available": not up_to_date,
        "local_version": local_version,
    }


def _error_reply(exc):
    return 502, {"error": str(exc)}


def _handle_list(body):
    import review_glossary

    body = body if isinstance(body, dict) else {}
    show = body.get("show")
    entry_ref = body.get("entry")
    if show is not None and not isinstance(show, str):
        return 400, {"error": "invalid show"}
    if entry_ref is not None and not isinstance(entry_ref, str):
        return 400, {"error": "invalid entry"}
    try:
        index = fetch_index()
    except CommunityError as exc:
        return _error_reply(exc)
    payload = {"schema": index["schema"], "entries": index["entries"]}
    if "generated" in index:
        payload["generated"] = index["generated"]
    if show in (None, ""):
        return 200, payload
    try:
        review_glossary._check_show(show)
        raw, cfg = review_glossary._load(show)
    except review_glossary._Refused as refused:
        return refused.reply
    version = review_glossary._version(raw)
    matched = matching_entries(show, index)
    payload["matched_ids"] = [entry.get("id") for entry in matched]
    community = cfg.get("_community")
    payload["local"] = {"show": show, "version": version, "community": community if isinstance(community, dict) else None}
    if not entry_ref:
        return 200, payload
    entry = _find_entry(index, entry_ref)
    if entry is None:
        return 404, {"error": "no such glossary entry"}
    try:
        shared, rejected = download_entry(entry)
    except CommunityError as exc:
        return _error_reply(exc)
    if not shared:
        return 422, {"error": "shared glossary has no shareable entries"}
    payload["preview"] = _preview(entry, cfg, shared, rejected, version)
    return 200, payload


def _apply_shared(show, entry, shared, rejected, expected, operator, selected_hard_fixes=None):
    import glossary_lock
    import review_glossary

    path = review_glossary._path(show)
    with glossary_lock.locked(path, "webui") as got:
        if not got:
            return 503, {"error": "glossary busy"}
        try:
            raw, cfg = review_glossary._load(show)
        except review_glossary._Refused as refused:
            return refused.reply
        current = review_glossary._version(raw)
        if current != expected:
            return 409, {"error": "version conflict", "version": current}
        merged, report = merge_into(cfg, shared, selected_hard_fixes=selected_hard_fixes)
        merged["_community"] = {
            "id": entry["id"],
            "sha256": entry["sha256"],
            "slug": entry.get("slug", ""),
            "title": entry.get("title", ""),
            "file": entry["file"],
        }
        changed = merged != cfg
        backup = None
        if changed:
            new_bytes = review_glossary._dump(raw, merged)
            try:
                backup = review_glossary._write(path, new_bytes)
            except OSError:
                return 500, {"error": "glossary write failed"}
            new_version = review_glossary._version(new_bytes)
        else:
            new_version = current
    at = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    added_counts = {key: len(value) for key, value in report["added"].items()}
    skipped_total = sum(len(value) for value in report["skipped"].values())
    from common import log

    log(
        f"glossary download: at={at} operator={operator} show={json.dumps(show)} source={entry['id']} "
        f"sha256={entry['sha256']} added={sum(added_counts.values())} "
        f"skipped={skipped_total} conflicts={len(report['conflicts'])} rejected={len(rejected)} backup={backup}"
    )
    return 200, {
        "ok": True,
        "show": show,
        "version": new_version,
        "backup": backup,
        "changed": changed,
        "source": _source_meta(entry),
        "added": report["added"],
        "available_hard_fixes": report.get("available_hard_fixes", {}),
        "skipped": report["skipped"],
        "skipped_reasons": report.get("skipped_reasons", []),
        "conflicts": report["conflicts"],
        "rejected": rejected,
        "reapply_hint": _report_changed(report),
    }


def _handle_apply(body, operator):
    import review_glossary

    if not isinstance(body, dict):
        return 400, {"error": "a JSON object is required"}
    show = body.get("show")
    entry_ref = body.get("entry", body.get("entry_id", body.get("id")))
    expected = body.get("expected_version")
    expected_sha = body.get("expected_sha256")
    if not isinstance(show, str) or not show:
        return 400, {"error": "invalid show"}
    if not isinstance(entry_ref, str) or not entry_ref:
        return 400, {"error": "entry is required"}
    if not isinstance(expected, str) or not expected:
        return 400, {"error": "expected_version is required"}
    if not isinstance(expected_sha, str) or not _SHA256_RE.fullmatch(expected_sha):
        return 400, {"error": "expected_sha256 is required"}
    raw_selected = body.get("selected_hard_fixes")
    if raw_selected is None:
        raw_selected = body.get("hard_fixes")
    try:
        selected_hard_fixes = _parse_selected_hard_fixes(raw_selected)
    except ValueError as exc:
        return 400, {"error": str(exc)}
    try:
        review_glossary._check_show(show)
    except review_glossary._Refused as refused:
        return refused.reply
    try:
        index = fetch_index()
    except CommunityError as exc:
        return _error_reply(exc)
    entry = _find_entry(index, entry_ref)
    if entry is None:
        return 404, {"error": "no such glossary entry"}
    if expected_sha != entry["sha256"]:
        return 409, {"error": "remote content changed", "sha256": entry["sha256"]}
    try:
        shared, rejected = download_entry(entry)
    except CommunityError as exc:
        return _error_reply(exc)
    if not shared:
        return 422, {"error": "shared glossary has no shareable entries"}
    return _apply_shared(show, entry, shared, rejected, expected, operator, selected_hard_fixes)


def handle(method, path, body, operator="anonymous", role="user"):
    """(status, payload) for the community glossary routes; authentication is the caller's."""
    bare = str(path).split("?", 1)[0]
    if bare == "/api/community/glossaries":
        if method != "GET":
            return 404, {"error": "no such route"}
        return _handle_list(body)
    if bare == "/api/community/glossaries/apply":
        if method != "POST":
            return 404, {"error": "no such route"}
        if role != "admin":
            return 403, {"error": "admin only"}
        return _handle_apply(body, operator)
    return 404, {"error": "no such route"}
