"""Issue #353: names added to the shipped glossaries from each show's wiki.

tests/fixtures/glossary_additions_353.json records, per glossary, the wiki used and each added
term with the wiki title (or redirect) that carries its spelling.
"""

import json
from pathlib import Path

import pytest

import glossary
import repair

ROOT = Path(__file__).resolve().parent.parent
RECORD = json.loads((ROOT / "tests" / "fixtures" / "glossary_additions_353.json").read_text(encoding="utf-8"))


def test_record_covers_every_shipped_glossary():
    assert sorted(RECORD) == sorted(p.name for p in (ROOT / "glossaries").glob("*.json"))


@pytest.mark.parametrize("name", sorted(RECORD))
def test_additions_are_shipped_and_reach_the_repair_prompt(name):
    g = glossary.load(str(ROOT / "glossaries" / name))
    assert set(RECORD[name]["names"]) <= set(g["names"])
    assert set(RECORD[name]["phrases"]) <= set(g["phrases"])
    prompt = set(repair._glossary_terms(g).split(", "))
    assert set(RECORD[name]["names"]) | set(RECORD[name]["phrases"]) <= prompt


@pytest.mark.parametrize("name", sorted(RECORD))
def test_added_names_are_not_ordinary_words(name):
    assert [n for n in RECORD[name]["names"] if glossary.is_ordinary_word(n)] == []


# Rewrites the shipped One Pace names already caused before #353 (phonetic tier: Baroque/Bark -> Brook).
ALREADY_REWRITTEN = {"Baroque Works", "Thriller Bark"}


@pytest.mark.parametrize("name", sorted(RECORD))
def test_correction_leaves_every_listed_spelling_alone(name):
    g = glossary.load(str(ROOT / "glossaries" / name))
    terms = g["names"] + g["phrases"] + list(g["token_fixes"].values()) + list(g["phrase_fixes"].values())
    assert [(t, glossary.correct(t, g)[0]) for t in terms if t not in ALREADY_REWRITTEN and glossary.correct(t, g)[0] != t] == []
