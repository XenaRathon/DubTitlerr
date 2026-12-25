"""Tests for the pure community-glossary validation, merge and share-copy functions."""

import ast
import copy
import json
import os
import pathlib
import sys
import time

import pytest

import community_glossary as cg
import glossary

ROOT = pathlib.Path(__file__).resolve().parent.parent


def raw(obj):
    return json.dumps(obj, ensure_ascii=False).encode("utf-8")


def rejected_for(rejected, field):
    return [r for r in rejected if r["field"] == field]


def reasons_for(rejected, field):
    return [r["reason"] for r in rejected if r["field"] == field]


def valid_shared():
    return {
        "show": "Example Show",
        "names": ["Luffy", "Monkey D. Luffy"],
        "phrases": ["Gear Five"],
        "hard_fixes": {"zoro": "Roronoa Zoro"},
        "wiki": "https://example.fandom.com",
        "wiki_scope": {"rung": "whole_wiki", "wiki": "https://example.fandom.com/api.php"},
        "arc_aliases": {"A": "Alpha"},
        "arc_waived": ["S1"],
        "initial_prompt": "Keep this line.",
    }


# --- validate_shared: shape, keys and limits ---------------------------------


def test_valid_shared_file_is_cleaned_and_unknown_and_local_keys_are_listed():
    data = {
        "show": "  Example Show  ",
        "names": ["  Luffy  ", "Monkey D. Luffy"],
        "phrases": ["  Gear Five  "],
        "hard_fixes": {"Zoro": "Roronoa Zoro"},
        "wiki": " https://example.fandom.com ",
        "wiki_scope": {
            "rung": "whole_wiki",
            "wiki": "https://example.fandom.com/api.php",
            "deny": ["^Bad"],
        },
        "arc_aliases": {" A ": " Alpha "},
        "arc_waived": [" S1 "],
        "initial_prompt": "  Keep this line.  ",
        "verified": ["Luffy"],
        "flagged": {"X": "no-match"},
        "_curated": True,
        "arc_tags": {"Luffy": ["1"]},
        "unknown_key": "drop me",
    }
    shared, rejected = cg.validate_shared(raw(data))
    assert shared == {
        "show": "Example Show",
        "names": ["Luffy", "Monkey D. Luffy"],
        "phrases": ["Gear Five"],
        "hard_fixes": {"Zoro": "Roronoa Zoro"},
        "wiki": "https://example.fandom.com",
        "wiki_scope": {"rung": "whole_wiki", "wiki": "https://example.fandom.com/api.php"},
        "arc_aliases": {"A": "Alpha"},
        "arc_waived": ["S1"],
        "initial_prompt": "Keep this line.",
    }
    fields = {r["field"] for r in rejected}
    assert {
        "wiki_scope.deny",
        "verified",
        "flagged",
        "_curated",
        "arc_tags",
        "unknown_key",
    } <= fields
    assert all(reason for reason in (r["reason"] for r in rejected))


@pytest.mark.parametrize(
    "raw_bytes, match",
    [
        (b"\xff", "UTF-8"),
        (b"{", "JSON"),
        (b"[]", "JSON object"),
        (b'"just a string"', "JSON object"),
    ],
)
def test_malformed_input_raises_a_clear_error(raw_bytes, match):
    with pytest.raises(ValueError, match=match):
        cg.validate_shared(raw_bytes)


def test_duplicate_json_keys_raise_instead_of_silently_keeping_the_last():
    with pytest.raises(ValueError, match="duplicate"):
        cg.validate_shared(b'{"show": "A", "show": "B"}')


def test_raw_body_over_64_kib_raises():
    with pytest.raises(ValueError, match="64|large"):
        cg.validate_shared(json.dumps({"show": "x" * (64 * 1024)}).encode())


def test_non_bytes_input_raises_a_clear_error():
    with pytest.raises(ValueError, match="bytes"):
        cg.validate_shared("{}")


def test_term_length_limits_match_the_editor_80_120_120():
    data = {
        "names": ["n" * 80, "n" * 81],
        "phrases": ["p " + "x" * 118, "p " + "x" * 119],
        "hard_fixes": {"k" * 120: "v" * 120, "k" * 121: "fix", "short": "v" * 121},
    }
    shared, rejected = cg.validate_shared(raw(data))
    assert shared["names"] == ["n" * 80]
    assert shared["phrases"] == ["p " + "x" * 118]
    assert shared["hard_fixes"] == {"k" * 120: "v" * 120}
    assert rejected_for(rejected, "names[1]")
    assert rejected_for(rejected, "phrases[1]")
    assert rejected_for(rejected, "hard_fixes[" + "k" * 121 + "]")


@pytest.mark.parametrize(
    "field, make_extra",
    [
        ("names", lambda i: f"n{i}"),
        ("phrases", lambda i: f"p {i}"),
        ("hard_fixes", lambda i: {f"k{i}": f"v{i}"}),
    ],
)
def test_more_than_2000_entries_is_capped_and_reported(field, make_extra):
    items = {}
    if field == "hard_fixes":
        items[field] = {f"k{i}": f"v{i}" for i in range(2001)}
    else:
        items[field] = [make_extra(i) for i in range(2001)]
    shared, rejected = cg.validate_shared(raw(items))
    assert len(shared[field]) == 2000
    assert any("2000" in r["reason"] for r in rejected_for(rejected, field))


@pytest.mark.parametrize(
    "field, value",
    [
        ("names", ["Franky\\Chopper"]),
        ("phrases", ["Gear\\Five"]),
        ("names", ["Na\x00me"]),
        ("names", ["Na\u200bme"]),
        ("phrases", ["Gear\u2028Five"]),
        ("show", "Bad\u200bShow"),
        ("initial_prompt", "Bad\x07prompt"),
        ("arc_aliases", {"A": "bad\x00value"}),
        ("arc_waived", ["S\u200b1"]),
    ],
)
def test_character_rules_reject_control_invisible_and_backslashes(field, value):
    chain = field.split(".")
    data = {}
    outer = data
    for key in chain[:-1]:
        outer[key] = {}
        outer = outer[key]
    outer[chain[-1]] = value
    shared, rejected = cg.validate_shared(raw(data))
    if isinstance(value, list):
        assert value[0] not in shared.get(field, [])
    elif isinstance(value, dict):
        assert value["A"] not in shared.get(field, {}).values()
    else:
        assert field not in shared
    mine = [r for r in rejected if r["field"] == field or r["field"].startswith(field + "[")]
    assert mine
    assert any("must not contain" in r["reason"] or "control" in r["reason"] for r in mine)


def test_a_phrase_needs_a_space():
    shared, rejected = cg.validate_shared(raw({"phrases": ["GearFive", "Gear Five"]}))
    assert shared["phrases"] == ["Gear Five"]
    assert reasons_for(rejected, "phrases[0]")


def test_hard_fixes_reject_identity_mapping_and_case_insensitive_duplicates():
    data = {"hard_fixes": {"Zoro": "zoro", "Luffy": "Monkey", "luffy": "Straw Hat", "Nami": "Cat Burglar"}}
    shared, rejected = cg.validate_shared(raw(data))
    assert shared["hard_fixes"] == {"Luffy": "Monkey", "Nami": "Cat Burglar"}
    assert any("differ" in r["reason"] for r in rejected_for(rejected, "hard_fixes[Zoro]"))
    assert any("duplicate" in r["reason"] for r in rejected_for(rejected, "hard_fixes[luffy]"))


def test_wrong_field_types_are_rejected_and_omitted():
    data = {
        "show": 12,
        "names": "Luffy",
        "phrases": {"a": "b"},
        "hard_fixes": ["x"],
        "wiki": 7,
        "wiki_scope": ["not", "an", "object"],
        "arc_aliases": ["not", "a", "dict"],
        "arc_waived": "S1",
        "initial_prompt": ["not", "a", "string"],
    }
    shared, rejected = cg.validate_shared(raw(data))
    assert shared == {}
    for field in data:
        assert rejected_for(rejected, field)


# --- validate_shared: wiki URLs via the existing guards ----------------------


@pytest.mark.parametrize(
    "url",
    [
        "http://example.fandom.com",
        "https://127.0.0.1",
        "https://localhost",
        "https://user:pass@example.fandom.com",
        "https://example.fandom.com:8443",
        "https://example.fandom.com/" + "x" * 301,
        "file:///etc/passwd",
    ],
)
def test_wiki_rejects_unsafe_urls(url, monkeypatch):
    monkeypatch.delenv("WIKI_ALLOW_HTTP", raising=False)
    shared, rejected = cg.validate_shared(raw({"wiki": url}))
    assert "wiki" not in shared
    assert reasons_for(rejected, "wiki")


@pytest.mark.parametrize(
    "url",
    [
        "http://example.fandom.com/api.php",
        "https://example.fandom.com/wiki/Page",
        "https://example.fandom.com:8443/api.php",
        "https://127.0.0.1/api.php",
        "https://user:pass@example.fandom.com/api.php",
        "https://evil.example/api.php",
        "file:///example.fandom.com/api.php",
    ],
)
def test_wiki_scope_wiki_uses_the_fetch_guard(url, monkeypatch):
    monkeypatch.delenv("WIKI_HOST_ALLOW", raising=False)
    data = {"wiki_scope": {"rung": "whole_wiki", "wiki": url}}
    shared, rejected = cg.validate_shared(raw(data))
    assert "wiki_scope" not in shared
    assert reasons_for(rejected, "wiki_scope.wiki")


def test_wiki_scope_rejects_unknown_rungs_and_missing_required_fields():
    for scope in (
        {"rung": "unknown", "wiki": "https://example.fandom.com/api.php"},
        {"wiki": "https://example.fandom.com/api.php"},
        {"rung": "whole_wiki"},
        {},
    ):
        shared, rejected = cg.validate_shared(raw({"wiki_scope": scope}))
        assert "wiki_scope" not in shared
        assert any(r["field"].startswith("wiki_scope") for r in rejected)


def test_wiki_scope_drops_deny_and_validates_nested_types():
    scope = {
        "rung": "arc_index",
        "wiki": "https://example.fandom.com/api.php",
        "index_page": " Plot of Show ",
        "part": "Part I",
        "season_parts": {"1": "Part I", "2": "Part II", "bad": 3},
        "season_offsets": {"2": 32, "3": "53", "4": True, "5": 1.5},
        "arc_column": "Arc",
        "episode_column": "Episode",
        "uncovered_ok": [1, "5-7", "8\u201310", True, "bad"],
        "season_page": "S{season:02d}",
        "episode_list_page": "List of S{season}",
        "deny": ["^Bad"],
        "unknown_nested": "drop",
    }
    shared, rejected = cg.validate_shared(raw({"wiki_scope": scope}))
    out = shared["wiki_scope"]
    assert "deny" not in out
    assert "unknown_nested" not in out
    assert out["index_page"] == "Plot of Show"
    assert out["season_parts"] == {"1": "Part I", "2": "Part II"}
    assert out["season_offsets"] == {"2": 32}
    assert out["uncovered_ok"] == [1, "5-7", "8\u201310"]
    fields = {r["field"] for r in rejected}
    assert "wiki_scope.deny" in fields
    assert "wiki_scope.unknown_nested" in fields
    assert any(f.startswith("wiki_scope.season_parts") for f in fields)
    assert any(f.startswith("wiki_scope.season_offsets") for f in fields)
    assert any(f.startswith("wiki_scope.uncovered_ok") for f in fields)


def test_initial_prompt_is_one_line_and_at_most_512_characters():
    shared, rejected = cg.validate_shared(raw({"initial_prompt": "x" * 512}))
    assert shared["initial_prompt"] == "x" * 512
    assert not rejected
    for bad in ("x" * 513, "line one\nline two", "tab\there", "line\u2028break"):
        shared, rejected = cg.validate_shared(raw({"initial_prompt": bad}))
        assert "initial_prompt" not in shared
        assert reasons_for(rejected, "initial_prompt")


def test_show_cannot_be_empty_or_carry_controls():
    for bad in ("", "   ", "A\x00B"):
        shared, rejected = cg.validate_shared(raw({"show": bad}))
        assert "show" not in shared
        assert reasons_for(rejected, "show")


def test_arc_fields_are_bounded_and_type_checked():
    data = {"arc_aliases": {"A": "Alpha", "B": 2}, "arc_waived": ["S1", 2, ""]}
    shared, rejected = cg.validate_shared(raw(data))
    assert shared["arc_aliases"] == {"A": "Alpha"}
    assert shared["arc_waived"] == ["S1"]
    assert rejected_for(rejected, "arc_aliases[B]")
    assert rejected_for(rejected, "arc_waived[1]")
    assert rejected_for(rejected, "arc_waived[2]")


def test_validation_never_opens_a_network_connection(monkeypatch):
    import socket
    import urllib.request

    def boom(*args, **kwargs):
        raise AssertionError("network access during validation")

    monkeypatch.setattr(urllib.request, "urlopen", boom)
    monkeypatch.setattr(socket, "create_connection", boom)
    monkeypatch.setattr(socket, "getaddrinfo", boom)
    shared, rejected = cg.validate_shared(raw(valid_shared()))
    assert rejected == []
    assert shared == valid_shared()


def test_module_imports_only_stdlib_and_local_project_modules():
    tree = ast.parse(pathlib.Path(cg.__file__).read_text())
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    allowed_network = {"urllib", "http", "socket", "asyncio", "requests", "httpx"}
    # G3 adds the fixed-host downloader to this module: only the stdlib urllib client, never a third-party HTTP package.
    assert imported & allowed_network <= {"urllib"}
    for name in imported:
        assert name in sys.stdlib_module_names or os.path.exists(ROOT / f"{name}.py")


# --- merge_into ---------------------------------------------------------------


def _local_for_merge():
    return {
        "show": "Local Show",
        "names": ["Luffy", "Zoro"],
        "phrases": ["Gear Five"],
        "hard_fixes": {"Zoro": "Roronoa Zoro", "sanji": "Vinsmoke Sanji"},
        "wiki": "https://local.fandom.com",
        "wiki_scope": {"rung": "whole_wiki", "wiki": "https://local.fandom.com/api.php"},
        "initial_prompt": "Local prompt",
        "arc_aliases": {"A": "Alpha"},
        "arc_waived": ["S1"],
        "arc_tags": {"Luffy": ["1"]},
        "flagged": {"Bad": "no-match"},
        "_community": {"id": "local"},
        "_curated": True,
        "unknown_key": {"keep": True},
    }


def _shared_for_merge():
    return {
        "show": "Shared Show",
        "names": ["luffy", "Nami", "Zoro", "nami", "Chopper"],
        "phrases": ["gear five", "Gear Two"],
        "hard_fixes": {
            "zoro": "Different Zoro",
            "sanji": "Vinsmoke Sanji",
            "Luffy": "Monkey D. Luffy",
        },
        "wiki": "https://shared.fandom.com",
        "wiki_scope": {"rung": "whole_wiki", "wiki": "https://shared.fandom.com/api.php"},
        "initial_prompt": "Shared prompt",
        "arc_aliases": {"A": "Beta", "B": "Gamma"},
        "arc_waived": ["S1", "S2"],
        "unknown_shared": "ignored",
    }


def test_merge_only_adds_keeps_local_order_unknown_keys_and_reports_conflicts():
    local = _local_for_merge()
    shared = _shared_for_merge()
    local_before = copy.deepcopy(local)
    shared_before = copy.deepcopy(shared)

    merged, report = cg.merge_into(local, shared)

    assert local == local_before
    assert shared == shared_before
    assert list(merged)[: len(local)] == list(local)
    assert merged["show"] == "Local Show"
    assert merged["wiki"] == "https://local.fandom.com"
    assert merged["wiki_scope"] == local["wiki_scope"]
    assert merged["initial_prompt"] == "Local prompt"
    assert merged["arc_tags"] == local["arc_tags"]
    assert merged["flagged"] == local["flagged"]
    assert merged["_community"] == local["_community"]
    assert merged["_curated"] is True
    assert merged["unknown_key"] == {"keep": True}
    assert "unknown_shared" not in merged
    assert merged["names"] == ["Luffy", "Zoro", "Nami", "Chopper"]
    assert merged["phrases"] == ["Gear Five", "Gear Two"]
    assert merged["hard_fixes"] == {
        "Zoro": "Roronoa Zoro",
        "sanji": "Vinsmoke Sanji",
    }
    assert merged["arc_aliases"] == {"A": "Alpha", "B": "Gamma"}
    assert merged["arc_waived"] == ["S1", "S2"]

    assert report["added"]["names"] == ["Nami", "Chopper"]
    assert report["added"]["phrases"] == ["Gear Two"]
    assert report["added"]["hard_fixes"] == {}
    assert report["available_hard_fixes"] == {"Luffy": "Monkey D. Luffy"}
    assert report["added"]["arc_aliases"] == {"B": "Gamma"}
    assert report["added"]["arc_waived"] == ["S2"]
    assert report["skipped"]["names"] == ["luffy", "Zoro", "nami"]
    assert report["skipped"]["phrases"] == ["gear five"]
    assert report["skipped"]["hard_fixes"] == ["sanji"]
    assert report["skipped_reasons"] == []
    assert report["skipped"]["arc_aliases"] == []
    assert report["skipped"]["arc_waived"] == ["S1"]
    conflict_fields = {(c["field"], c.get("key")) for c in report["conflicts"]}
    assert ("show", None) in conflict_fields
    assert ("wiki", None) in conflict_fields
    assert ("wiki_scope", None) in conflict_fields
    assert ("initial_prompt", None) in conflict_fields
    assert ("hard_fixes", "zoro") in conflict_fields
    assert ("arc_aliases", "A") in conflict_fields


def test_merge_lists_hard_fixes_as_choices_and_adds_only_selected():
    local = {
        "show": "Probe",
        "names": ["Zoro", "Luffy"],
        "phrases": ["Gear Five", "Monkey D. Luffy"],
        "hard_fixes": {"gomu gomu": "Gum Gum", "zoro": "Roronoa Zoro"},
    }
    shared = {
        "show": "Probe",
        "names": [],
        "phrases": [],
        "hard_fixes": {
            "zoro": "Different Zoro",
            "gomu gomu": "Gum Gum",
            "luffy": "Monkey",
            "the": "teh",
            "gomu gomu no": "Rubber",
            "zoro's": "Zolo's",
            "rufy is": "Ruffy is",
        },
    }
    before = copy.deepcopy(local)
    merged, report = cg.merge_into(local, shared)
    assert local == before
    assert merged["hard_fixes"] == before["hard_fixes"]
    assert report["added"]["hard_fixes"] == {}
    assert report["available_hard_fixes"] == {
        "luffy": "Monkey",
        "the": "teh",
        "gomu gomu no": "Rubber",
        "zoro's": "Zolo's",
        "rufy is": "Ruffy is",
    }
    assert report["skipped"]["hard_fixes"] == ["gomu gomu"]
    assert report["skipped_reasons"] == []
    assert [c for c in report["conflicts"] if c["field"] == "hard_fixes"] == [
        {"field": "hard_fixes", "key": "zoro", "local": "Roronoa Zoro", "shared": "Different Zoro"}
    ]

    chosen, chosen_report = cg.merge_into(local, shared, selected_hard_fixes=["the", "luffy", "zoro", "missing"])
    assert chosen["hard_fixes"] == {**before["hard_fixes"], "luffy": "Monkey", "the": "teh"}
    assert chosen_report["added"]["hard_fixes"] == {"luffy": "Monkey", "the": "teh"}
    assert chosen_report["available_hard_fixes"] == {
        "gomu gomu no": "Rubber",
        "zoro's": "Zolo's",
        "rufy is": "Ruffy is",
    }
    assert chosen_report["skipped"]["hard_fixes"] == ["gomu gomu"]


def test_merge_skips_shared_names_that_would_change_local_words_and_shows_the_reason():
    local = {
        "show": "Probe",
        "names": ["Zoro", "Nami"],
        "phrases": ["Straw Hat"],
        "hard_fixes": {"sanjy": "Sanji"},
    }
    shared = {
        "show": "Probe",
        "names": ["Sanjo", "Strow", "Chopper", "chopper"],
        "phrases": ["Gear Two"],
        "hard_fixes": {},
    }
    before = copy.deepcopy(local)
    merged, report = cg.merge_into(local, shared)
    assert local == before
    assert merged["names"] == ["Zoro", "Nami", "Chopper"]
    assert merged["phrases"] == ["Straw Hat", "Gear Two"]
    assert report["added"]["names"] == ["Chopper"]
    assert report["skipped"]["names"] == ["Sanjo", "Strow", "chopper"]
    reasons = {(r["field"], r["key"]): r["reason"].lower() for r in report["skipped_reasons"]}
    assert "hard-fix value" in reasons[("names", "Sanjo")]
    assert "sanji" in reasons[("names", "Sanjo")] and "sanjo" in reasons[("names", "Sanjo")]
    assert "phrase" in reasons[("names", "Strow")]
    assert "straw" in reasons[("names", "Strow")] and "strow" in reasons[("names", "Strow")]
    local_gloss = glossary.load_dict(local)
    merged_gloss = glossary.load_dict(merged)
    for line in ("Sanji cooks.", "Straw hat"):
        assert glossary.correct(line, merged_gloss) == glossary.correct(line, local_gloss), line


def test_merge_skipped_name_reason_reports_the_actual_before_and_after_word():
    local = {"show": "Probe", "names": ["Straw"], "phrases": ["Strow Hat"]}
    shared = {"show": "Probe", "names": ["Strow"]}
    merged, report = cg.merge_into(local, shared)
    assert report["skipped"]["names"] == ["Strow"]
    assert report["skipped_reasons"] == [
        {
            "field": "names",
            "key": "Strow",
            "reason": "would change the local phrase word 'Straw' to 'Strow'",
        }
    ]


def test_merge_name_guard_is_fast_at_realistic_glossary_sizes():
    local = {
        "show": "Perf",
        "names": [f"LocalName{i:04d}" for i in range(600)],
        "phrases": [f"PhraseName{i:04d}" for i in range(100)],
        "hard_fixes": {f"key{i}": f"FixValue{i:04d}" for i in range(50)},
    }
    shared = {"show": "Perf", "names": [f"SharedName{i:04d}" for i in range(600)]}
    started = time.monotonic()
    merged, report = cg.merge_into(local, shared)
    elapsed = time.monotonic() - started
    assert len(merged["names"]) == 1200
    assert report["skipped"]["names"] == []
    assert len(report["added"]["names"]) == 600
    assert elapsed < 2.0, f"merge_into took {elapsed:.2f}s for 600 shared names against 750 local words"


def test_merge_fills_empty_or_absent_scalars_and_containers():
    local = {"show": "", "names": [], "phrases": [], "hard_fixes": {}, "wiki": "", "wiki_scope": {}, "initial_prompt": ""}
    shared = valid_shared()
    merged, report = cg.merge_into(local, shared, selected_hard_fixes=["zoro"])
    assert merged["show"] == "Example Show"
    assert merged["wiki"] == "https://example.fandom.com"
    assert merged["wiki_scope"] == shared["wiki_scope"]
    assert merged["initial_prompt"] == "Keep this line."
    assert merged["names"] == shared["names"]
    assert merged["phrases"] == shared["phrases"]
    assert merged["hard_fixes"] == shared["hard_fixes"]
    assert merged["arc_aliases"] == shared["arc_aliases"]
    assert merged["arc_waived"] == shared["arc_waived"]
    assert report["added"]["fields"]["show"] == "Example Show"
    assert report["added"]["hard_fixes"] == shared["hard_fixes"]
    assert report["available_hard_fixes"] == {}
    assert report["conflicts"] == []


def test_merge_does_not_add_shared_unknown_keys_or_review_state():
    local = {"show": "Local"}
    shared = {
        "names": ["Nami"],
        "verified": ["Nami"],
        "_curated": True,
        "flagged": {"x": "bad"},
        "arc_tags": {"Nami": ["1"]},
        "unknown_shared": "ignored",
    }
    merged, report = cg.merge_into(local, shared)
    assert merged == {"show": "Local", "names": ["Nami"]}
    assert report["added"]["names"] == ["Nami"]


def test_merge_curated_local_glossary_survives_a_disagreeing_download_exactly():
    local = json.loads((ROOT / "glossaries" / "JUJUTSU KAISEN (2020) {tvdb-377543}.json").read_text(encoding="utf-8"))
    before = copy.deepcopy(local)
    assert local.get("_curated") is True
    fix_key, fix_value = next(iter(local["hard_fixes"].items()))
    shared = {
        "show": "A Different Show",
        "names": [local["names"][0].lower(), "A Brand New Name"],
        "phrases": [local["phrases"][0].lower(), "A Brand New Phrase"],
        "hard_fixes": {
            fix_key.upper(): "WRONG FIX",
            "a brand new fix": "A Brand New Fix",
        },
        "wiki": "https://example.fandom.com",
        "wiki_scope": {"rung": "whole_wiki", "wiki": "https://example.fandom.com/api.php"},
        "initial_prompt": "A different prompt.",
        "arc_aliases": {"A": "Alpha"},
        "arc_waived": ["S1"],
    }
    merged, report = cg.merge_into(local, shared)
    assert local == before
    for key, value in before.items():
        if key in ("names", "phrases"):
            assert merged[key][: len(value)] == value
        elif key == "hard_fixes":
            for k, v in value.items():
                assert merged[key][k] == v
        elif key == "arc_aliases" and isinstance(value, dict):
            for k, v in value.items():
                assert merged[key][k] == v
        elif key == "arc_waived" and isinstance(value, list):
            assert merged[key][: len(value)] == value
        elif value not in ("", None, [], {}):
            assert merged[key] == value
    assert merged["hard_fixes"][fix_key] == fix_value
    assert "a brand new fix" not in merged["hard_fixes"]
    assert report["available_hard_fixes"] == {"a brand new fix": "A Brand New Fix"}
    assert any(c["field"] == "hard_fixes" and c["local"] == fix_value and c["shared"] == "WRONG FIX" for c in report["conflicts"])
    assert "A Brand New Name" in merged["names"]
    assert "A New Brand Name" not in merged["names"]


# --- share_copy ---------------------------------------------------------------


def _local_for_share():
    return {
        "show": "Test Show",
        "names": ["Castle", "Naruto", "the", "Monkey D. Luffy", "VerifiedWord", "CuratedWord", "Smoker"],
        "phrases": ["The Castle", "Gear Five"],
        "hard_fixes": {"bad": "Good Fix"},
        "wiki": "https://example.fandom.com",
        "wiki_scope": {
            "rung": "whole_wiki",
            "wiki": "https://example.fandom.com/api.php",
            "deny": ["^Bad"],
        },
        "arc_aliases": {"A": "B"},
        "arc_waived": ["S1"],
        "initial_prompt": "Prompt",
        "verified": ["VerifiedWord"],
        "_curated": False,
        "flagged": {"x": "y"},
        "known": ["x"],
        "acquired": {},
        "_community": {"id": "x"},
        "arc_tags": {"x": ["1"]},
        "episode_tags": {"1": "x"},
        "arc_titles": {},
        "arc_coverage": {},
        "arc_titles_missing": [],
        "unanchored_repair": True,
        "unknown_key": "x",
    }


def test_share_copy_drops_ordinary_single_words_and_review_state(monkeypatch):
    ordinary = {"castle", "the", "curatedword", "smoker", "verifiedword"}
    monkeypatch.setattr(glossary, "is_ordinary_word", lambda term: term.lower() in ordinary)
    local = _local_for_share()
    before = copy.deepcopy(local)
    shared, dropped = cg.share_copy(local)
    assert local == before
    assert dropped == 4
    assert shared["names"] == ["Naruto", "Monkey D. Luffy", "VerifiedWord"]
    assert shared["phrases"] == ["The Castle", "Gear Five"]
    assert shared["show"] == "Test Show"
    assert shared["hard_fixes"] == {"bad": "Good Fix"}
    assert "deny" not in shared["wiki_scope"]
    for forbidden in (
        "verified",
        "flagged",
        "known",
        "acquired",
        "_curated",
        "_community",
        "arc_tags",
        "episode_tags",
        "arc_titles",
        "arc_coverage",
        "arc_titles_missing",
        "unanchored_repair",
        "unknown_key",
    ):
        assert forbidden not in shared
    assert not any(key.startswith("_") for key in shared)
    validated, rejected = cg.validate_shared(raw(shared))
    assert rejected == []
    assert validated == shared


def test_share_copy_keeps_every_ordinary_word_when_the_file_is_curated(monkeypatch):
    monkeypatch.setattr(glossary, "is_ordinary_word", lambda term: True)
    local = {"_curated": True, "show": "Curated", "names": ["Castle", "the", "Naruto"], "verified": []}
    shared, dropped = cg.share_copy(local)
    assert dropped == 0
    assert shared["names"] == ["Castle", "the", "Naruto"]
    assert "_curated" not in shared
    assert cg.validate_shared(raw(shared))[1] == []


def test_share_copy_keeps_a_verified_ordinary_word_without_curated(monkeypatch):
    monkeypatch.setattr(glossary, "is_ordinary_word", lambda term: term.lower() in {"castle", "the"})
    local = {"show": "Show", "names": ["Castle", "the"], "verified": ["Castle"], "_curated": False}
    shared, dropped = cg.share_copy(local)
    assert dropped == 1
    assert shared["names"] == ["Castle"]
    assert "verified" not in shared


def test_share_copy_multi_word_names_stay_even_when_a_word_is_ordinary(monkeypatch):
    monkeypatch.setattr(glossary, "is_ordinary_word", lambda term: term.lower() in {"the", "castle"})
    local = {"show": "Show", "names": ["The Castle", "Castle"], "verified": [], "_curated": False}
    shared, dropped = cg.share_copy(local)
    assert dropped == 1
    assert shared["names"] == ["The Castle"]


def test_share_copy_output_is_bounded_and_passes_validation_when_local_has_noise():
    local = {
        "show": "  Test Show  ",
        "names": ["  Naruto  ", "bad\\name", ["not", "a", "term"]],
        "phrases": ["Gear Five", "no-space", "x" * 200],
        "hard_fixes": {"zoro": "Roronoa Zoro", "same": "SAME"},
        "wiki": "https://example.fandom.com",
        "wiki_scope": {"rung": "whole_wiki", "wiki": "https://example.fandom.com/api.php", "deny": ["^Bad"]},
        "initial_prompt": "one line",
        "verified": ["Naruto"],
        "flagged": {"bad": "x"},
        "_curated": False,
    }
    shared, _dropped = cg.share_copy(local)
    assert shared["show"] == "Test Show"
    assert shared["names"] == ["Naruto"]
    assert shared["phrases"] == ["Gear Five"]
    assert shared["hard_fixes"] == {"zoro": "Roronoa Zoro"}
    assert "deny" not in shared["wiki_scope"]
    validated, rejected = cg.validate_shared(raw(shared))
    assert rejected == []
    assert validated == shared


def test_share_copy_empty_glossary_is_valid():
    shared, dropped = cg.share_copy({"_curated": False, "flagged": {"x": "y"}})
    assert shared == {}
    assert dropped == 0
    assert cg.validate_shared(raw(shared)) == ({}, [])


def test_new_module_is_copied_into_the_builder_image():
    body = (ROOT / "Dockerfile.builder").read_text(encoding="utf-8").replace("\\\n", " ")
    copy_lines = [line for line in body.splitlines() if line.startswith("COPY ")]
    assert any("community_glossary.py" in line for line in copy_lines)


# --- Round 2 review fixes ------------------------------------------------------


def test_deeply_nested_json_raises_value_error_not_recursion_error():
    payload = ('{"x":' + "[" * 10000 + "1" + "]" * 10000 + "}").encode()
    with pytest.raises(ValueError, match="nest|deep"):
        cg.validate_shared(payload)


@pytest.mark.parametrize("constant", ["NaN", "Infinity", "-Infinity"])
def test_nonstandard_json_constants_raise_value_error(constant):
    with pytest.raises(ValueError, match="constant|JSON"):
        cg.validate_shared(('{"show":"A","x":' + constant + "}").encode())


@pytest.mark.parametrize(
    "raw_bytes",
    [b'{"\\ud800":1}', b'{"hard_fixes":{"\\ud800":"val"}}'],
    ids=["top-level", "hard-fixes"],
)
def test_lone_surrogate_keys_do_not_leak_into_rejected(raw_bytes):
    _shared, rejected = cg.validate_shared(raw_bytes)
    assert rejected
    assert json.dumps(rejected, ensure_ascii=False).encode("utf-8")


@pytest.mark.parametrize("url", ["http://example.fandom.com/api.php", "http://example.fandom.com"])
def test_wiki_always_requires_https_even_with_wiki_allow_http(url, monkeypatch):
    monkeypatch.setenv("WIKI_ALLOW_HTTP", "1")
    shared, rejected = cg.validate_shared(raw({"wiki": url}))
    assert "wiki" not in shared
    assert reasons_for(rejected, "wiki")
    copied, _dropped = cg.share_copy({"show": "Show", "wiki": url})
    assert "wiki" not in copied


@pytest.mark.parametrize(
    "url",
    [
        "https://evil.example/api.php",
        "https://metadata.google.internal/api.php",
        "https://test.local/api.php",
        "https://foo.home.arpa/api.php",
    ],
)
def test_wiki_applies_the_fetch_guard(url, monkeypatch):
    monkeypatch.delenv("WIKI_HOST_ALLOW", raising=False)
    shared, rejected = cg.validate_shared(raw({"wiki": url}))
    assert "wiki" not in shared
    assert reasons_for(rejected, "wiki")
    copied, _dropped = cg.share_copy({"show": "Show", "wiki": url})
    assert "wiki" not in copied


def test_share_copy_verified_is_compared_case_insensitively(monkeypatch):
    monkeypatch.setattr(glossary, "is_ordinary_word", lambda term: term.lower() == "castle")
    local = {"show": "Show", "names": ["Castle", "Other"], "verified": ["castle"], "_curated": False}
    shared, dropped = cg.share_copy(local)
    assert dropped == 0
    assert shared["names"] == ["Castle", "Other"]


def test_wiki_scope_integer_fields_are_bounded():
    huge = "9" * 4000
    raw_bytes = (
        '{"wiki_scope":{"rung":"whole_wiki","wiki":"https://example.fandom.com/api.php",'
        '"season_offsets":{"2":' + huge + '},"uncovered_ok":[' + huge + "]}}"
    ).encode()
    shared, rejected = cg.validate_shared(raw_bytes)
    scope = shared.get("wiki_scope", {})
    assert "2" not in scope.get("season_offsets", {})
    assert huge not in [str(item) for item in scope.get("uncovered_ok", [])]
    assert any(r["field"].startswith("wiki_scope.season_offsets") for r in rejected)
    assert any(r["field"].startswith("wiki_scope.uncovered_ok") for r in rejected)

    bounded, rejected = cg.validate_shared(
        raw(
            {
                "wiki_scope": {
                    "rung": "whole_wiki",
                    "wiki": "https://example.fandom.com/api.php",
                    "season_offsets": {"low": -10000, "high": 10000, "over": 10001, "under": -10001},
                    "uncovered_ok": [0, 100000, 100001, -1],
                }
            }
        )
    )
    assert bounded["wiki_scope"]["season_offsets"] == {"low": -10000, "high": 10000}
    assert bounded["wiki_scope"]["uncovered_ok"] == [0, 100000]
    assert rejected


def test_merge_normalizes_nfc_nfd_for_fixes_aliases_and_waived():
    nfd = "Cafe\u0301"
    nfc = "Caf\u00e9"
    local = {"hard_fixes": {"key": nfd}, "arc_aliases": {nfd: "Alpha"}, "arc_waived": [nfd]}
    shared = {"hard_fixes": {"key": nfc}, "arc_aliases": {nfc: "Alpha"}, "arc_waived": [nfc]}
    merged, report = cg.merge_into(local, shared)
    assert merged["hard_fixes"] == {"key": nfd}
    assert merged["arc_aliases"] == {nfd: "Alpha"}
    assert merged["arc_waived"] == [nfd]
    assert report["conflicts"] == []
    assert report["added"]["hard_fixes"] == {}
    assert report["added"]["arc_aliases"] == {}
    assert report["added"]["arc_waived"] == []


def test_merge_into_drops_local_only_deny_and_unknown_keys_from_shared_wiki_scope():
    local = {"show": "Local", "wiki_scope": {}}
    shared = {
        "wiki_scope": {
            "rung": "whole_wiki",
            "wiki": "https://example.fandom.com/api.php",
            "deny": [".*"],
            "unknown_nested": "drop me",
        }
    }
    merged, _report = cg.merge_into(local, shared)
    assert merged["wiki_scope"] == {"rung": "whole_wiki", "wiki": "https://example.fandom.com/api.php"}
    assert "deny" not in merged["wiki_scope"]
    assert "unknown_nested" not in merged["wiki_scope"]

    with_deny = {
        "show": "Local",
        "wiki_scope": {"rung": "whole_wiki", "wiki": "https://local.fandom.com/api.php", "deny": ["^Keep"]},
    }
    untouched, _report = cg.merge_into(with_deny, shared)
    assert untouched["wiki_scope"] == with_deny["wiki_scope"]
