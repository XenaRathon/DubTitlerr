"""The ``exact_only`` mark is validated on load and by every glossary writer, and survives sharing (#353)."""

from __future__ import annotations

import hashlib
import json
import pathlib
import sys

import pytest

import community_glossary as cg
import decisions
import glossary
import glossary_acquire
import glossary_audit
import mine_glossary
import review_glossary
from tools import glossary_doctor

ROOT = pathlib.Path(__file__).resolve().parents[1]
BAD = ["Frieren", 7, None]  # one good mark among junk: the good one must survive every writer
SHAPES = [(5, []), ("Frieren", []), ({"Frieren": 1}, []), (BAD, ["Frieren"])]


@pytest.mark.parametrize(("mark", "kept"), SHAPES)
def test_load_keeps_the_string_marks_and_says_what_it_ignored(mark, kept, capsys):
    g = glossary.load_dict({"show": "Some Show", "names": ["Frieren"], "exact_only": mark})
    assert g["exact_only"] == kept
    out = capsys.readouterr().out
    assert "exact_only" in out and "Some Show" in out


@pytest.mark.parametrize("cfg", [{}, {"exact_only": None}, {"exact_only": ["Frieren"]}])
def test_load_is_quiet_about_a_well_formed_or_absent_mark(cfg, capsys):
    glossary.load_dict(cfg)
    assert capsys.readouterr().out == ""


# --- writers -----------------------------------------------------------------------------


def _doc(**kw):
    return {"show": "Show", "names": ["Frieren"], "phrases": [], "hard_fixes": {}, "exact_only": BAD, **kw}


def _write(path, doc):
    path.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")


def _mark_on_disk(path):
    return json.loads(path.read_text(encoding="utf-8"))["exact_only"]


def test_the_acquire_and_verify_writer_cleans_the_mark(tmp_path, capsys):
    p = tmp_path / "Show.json"
    glossary_acquire._write_json(str(p), _doc())
    assert _mark_on_disk(p) == ["Frieren"]
    assert "exact_only" in capsys.readouterr().out


def test_the_web_editor_cleans_the_mark(tmp_path, monkeypatch):
    monkeypatch.setattr(decisions, "GLOSSARY_DIR", str(tmp_path))
    monkeypatch.setenv("GLOSSARY_LOCK_WAIT", "0")
    p = tmp_path / "Show.json"
    _write(p, _doc())
    body = {"show": "Show", "op": "add", "key": "names", "term": "Fern"}
    body["expected_version"] = hashlib.sha256(p.read_bytes()).hexdigest()
    status, _payload = review_glossary.handle("POST", "/api/glossary", body)
    assert status == 200 and _mark_on_disk(p) == ["Frieren"]


def test_the_miner_cleans_the_mark(tmp_path, monkeypatch):
    show = tmp_path / "Show"
    show.mkdir()
    (show / "E01.mkv").write_text("")
    p = tmp_path / "Show.json"
    _write(p, _doc())
    monkeypatch.setattr(mine_glossary, "GLOSS_DIR", str(tmp_path))
    monkeypatch.setattr(mine_glossary, "MIN_COUNT", 3)
    monkeypatch.setattr(mine_glossary, "eng_sub_text", lambda _p: "I saw Brownbeard come.\n" * 4)
    monkeypatch.setattr(sys, "argv", ["mine_glossary.py", str(show)])
    mine_glossary.main()
    assert "Brownbeard" in json.loads(p.read_text(encoding="utf-8"))["names"]
    assert _mark_on_disk(p) == ["Frieren"]


def test_the_audit_fix_cleans_the_mark(tmp_path, monkeypatch):
    monkeypatch.setattr(glossary_audit.glossary_verify, "CACHE_DIR", str(tmp_path / "empty-cache"))
    p = tmp_path / "Show.json"
    _write(p, _doc(names=["Continental", "Frieren"], flagged={"continental": "english-word"}))
    assert glossary_audit.fix(str(p), ["Frieren"])["cleanup"]["removed"] == 1
    assert _mark_on_disk(p) == ["Frieren"]


def test_the_doctor_fix_cleans_the_mark(tmp_path):
    p = tmp_path / "Show.json"
    _write(p, _doc(names=["Xalden", "Boa Xancock"]))
    assert glossary_doctor.main([str(p), "--fix"]) == 0
    assert _mark_on_disk(p) == ["Frieren"]


# --- sharing -----------------------------------------------------------------------------


def _round_trip(local, into):
    shared, _dropped = cg.share_copy(local)
    received, rejected = cg.validate_shared(json.dumps(shared, ensure_ascii=False).encode("utf-8"))
    assert rejected == []
    return cg.merge_into(into, received)[0]


@pytest.mark.parametrize("name", sorted(p.name for p in (ROOT / "glossaries").glob("*.json")))
def test_a_shared_shipped_glossary_keeps_every_mark(name):
    local = json.loads((ROOT / "glossaries" / name).read_text(encoding="utf-8"))
    loaded = glossary.load_dict(_round_trip(local, {}))
    survivors = {*loaded["names"], *loaded["phrases"]}
    marked = [t for t in local["exact_only"] if t in survivors]
    assert marked and sorted(loaded["exact_only"]) == sorted(marked)
    assert not set(marked) & set(glossary._near_targets(loaded["names"], loaded))


def test_share_copy_sends_no_mark_for_a_name_it_does_not_send(monkeypatch):
    monkeypatch.setattr(glossary, "is_ordinary_word", lambda w: w.lower() == "boss")
    shared, dropped = cg.share_copy({"names": ["Boss", "Frieren"], "exact_only": ["Boss", "Frieren", "Gone"]})
    assert dropped == 1 and shared["exact_only"] == ["Frieren"]


def test_share_copy_reports_a_malformed_mark(capsys):
    shared, _dropped = cg.share_copy({"show": "Show", "names": ["Frieren"], "exact_only": BAD})
    assert shared["exact_only"] == ["Frieren"]
    assert "exact_only" in capsys.readouterr().out


@pytest.mark.parametrize("mark", [5, "Frieren", [7], ["bad\u0000mark"]])
def test_an_untrusted_shared_mark_of_the_wrong_shape_is_rejected_out_loud(mark):
    shared, rejected = cg.validate_shared(json.dumps({"names": ["Frieren"], "exact_only": mark}).encode("utf-8"))
    assert not shared.get("exact_only")
    assert [r for r in rejected if r["field"].startswith("exact_only")]


def test_a_merge_marks_only_the_terms_it_adds():
    local = {"names": ["Frieren", "Fern"], "exact_only": ["Fern"]}
    shared = {"names": ["frieren", "Stark"], "phrases": ["Demon King"], "exact_only": ["Frieren", "Stark", "Demon King", "Gone"]}
    merged, _report = cg.merge_into(local, shared)
    assert merged["exact_only"] == ["Fern", "Stark", "Demon King"]  # the local, unmarked Frieren stays fuzzy
    assert local["exact_only"] == ["Fern"]


def test_a_merge_that_marks_nothing_adds_no_key():
    merged, _report = cg.merge_into({"names": ["Fern"]}, {"names": ["Stark"]})
    assert "exact_only" not in merged


@pytest.mark.parametrize(("mark", "kept"), SHAPES)
def test_a_merge_cleans_a_malformed_local_mark(mark, kept):
    merged, _report = cg.merge_into({"names": ["Frieren"], "exact_only": mark}, {"names": ["Stark"], "exact_only": ["Stark"]})
    assert merged["exact_only"] == [*kept, "Stark"]
