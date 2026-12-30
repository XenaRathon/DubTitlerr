"""Shared glossaries carry no ordinary words; verified and curated names stay (#230)."""

from __future__ import annotations

import copy
import json
import pathlib

import pytest

import community_glossary as cg
import glossary
from tools import clean_glossaries

ROOT = pathlib.Path(__file__).resolve().parents[1]
ORDINARY = {"boss", "dragon", "smoker", "castle"}


@pytest.fixture(autouse=True)
def word_list(monkeypatch):
    monkeypatch.setattr(glossary, "is_ordinary_word", lambda term: term.lower() in ORDINARY)
    monkeypatch.setattr(glossary, "wordlist_status", lambda: "ok")


def noisy():
    return {
        "show": "Show",
        "names": ["Boss", "Naruto", "Dragon", "Smoker", "Red Dragon"],
        "phrases": ["Red Dragon"],
        "exact_only": ["Boss", "Naruto", "Smoker"],
        "verified": ["smoker"],
        "flagged": {"x": "y"},
        "known": ["x"],
        "initial_prompt": "Spell names correctly: Boss.",
    }


def write(path, doc):
    path.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    return path


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_clean_removes_ordinary_names_and_their_marks_and_nothing_else():
    local = noisy()
    cleaned, removed = cg.clean_glossary(local)
    assert removed == ["Boss", "Dragon"]
    assert cleaned == {**noisy(), "names": ["Naruto", "Smoker", "Red Dragon"], "exact_only": ["Naruto", "Smoker"]}
    assert local == noisy()


def test_clean_keeps_every_name_of_a_curated_glossary():
    local = {**noisy(), "_curated": True}
    cleaned, removed = cg.clean_glossary(copy.deepcopy(local))
    assert removed == []
    assert cleaned == local


def test_clean_removes_the_same_names_the_share_copy_drops():
    shared, dropped = cg.share_copy(noisy())
    cleaned, removed = cg.clean_glossary(noisy())
    assert shared["names"] == cleaned["names"]
    assert dropped == len(removed)


def test_dry_run_lists_removals_and_writes_nothing(tmp_path, capsys):
    path = write(tmp_path / "Show.json", noisy())
    before = path.read_bytes()
    assert clean_glossaries.main([str(tmp_path)]) == 0
    assert path.read_bytes() == before
    assert "Show.json: 2 removed: Boss, Dragon" in capsys.readouterr().out


def test_write_cleans_in_place_once(tmp_path):
    path = write(tmp_path / "Show.json", noisy())
    index = write(tmp_path / "index.json", {"names": ["Boss"]})
    assert clean_glossaries.main(["--write", str(tmp_path)]) == 0
    assert read(path) == cg.clean_glossary(noisy())[0]
    assert read(index) == {"names": ["Boss"]}
    after = path.read_bytes()
    assert after.endswith(b"\n")
    assert clean_glossaries.main(["--write", str(path)]) == 0
    assert path.read_bytes() == after


def test_write_leaves_a_file_with_nothing_to_remove_byte_identical(tmp_path):
    path = tmp_path / "Show.json"
    path.write_text('{"names": ["Naruto"]}', encoding="utf-8")
    assert clean_glossaries.main(["--write", str(path)]) == 0
    assert path.read_text(encoding="utf-8") == '{"names": ["Naruto"]}'


def test_share_to_writes_the_cleaned_contribution_and_keeps_the_local_file(tmp_path):
    path = write(tmp_path / "Show.json", noisy())
    before = path.read_bytes()
    out = tmp_path / "out"
    assert clean_glossaries.main(["--share-to", str(out), str(path)]) == 0
    assert read(out / "Show.json") == cg.share_copy(noisy())[0]
    assert path.read_bytes() == before


def test_share_to_refuses_to_overwrite_the_local_file(tmp_path, capsys):
    path = write(tmp_path / "Show.json", noisy())
    before = path.read_bytes()
    assert clean_glossaries.main(["--share-to", str(tmp_path), str(path)]) == 1
    assert path.read_bytes() == before
    assert "overwrite" in capsys.readouterr().err


def test_a_missing_word_list_is_refused(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(glossary, "wordlist_status", lambda: "missing")
    path = write(tmp_path / "Show.json", noisy())
    before = path.read_bytes()
    assert clean_glossaries.main(["--write", str(path)]) == 2
    assert path.read_bytes() == before
    assert "WORDLIST_PATH" in capsys.readouterr().err


@pytest.mark.parametrize("body", ["{broken", "[1]", '{"names": "Boss"}'])
def test_a_file_that_cannot_be_cleaned_fails_the_run_but_not_the_other_files(tmp_path, body, capsys):
    (tmp_path / "Bad.json").write_text(body, encoding="utf-8")
    good = write(tmp_path / "Show.json", noisy())
    assert clean_glossaries.main(["--write", str(tmp_path)]) == 1
    assert "Bad.json" in capsys.readouterr().err
    assert read(good)["names"] == ["Naruto", "Smoker", "Red Dragon"]


def test_a_directory_without_glossaries_is_an_error(tmp_path):
    assert clean_glossaries.main([str(tmp_path / "nowhere")]) == 1


@pytest.mark.parametrize("path", sorted((ROOT / "glossaries").glob("*.json")), ids=lambda p: p.stem)
def test_shipped_verified_and_curated_names_survive_even_if_every_word_were_ordinary(path, monkeypatch):
    monkeypatch.setattr(glossary, "is_ordinary_word", lambda term: True)
    doc = read(path)
    _cleaned, removed = cg.clean_glossary(doc)
    if doc.get("_curated"):
        assert removed == []
    assert not {term.casefold() for term in removed} & {term.casefold() for term in doc.get("verified", [])}
