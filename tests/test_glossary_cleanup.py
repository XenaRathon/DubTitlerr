"""Issue #230: ordinary words removed from the shipped glossaries' names.

Each was reported by glossary_audit. Removed entries are fragments of a longer term or plain nouns;
kept entries are what the show calls a character, group or thing.
"""

import json
from pathlib import Path

import pytest

GLOSSARIES = Path(__file__).resolve().parent.parent / "glossaries"

BEBOP = "Cowboy Bebop (1998) {tvdb-76885}.json"
VENDING = "Reborn as a Vending Machine, I Now Wander the Dungeon (2023) {tvdb-423121}.json"
SPY = "SPY x FAMILY (2022) {tvdb-405920}.json"
TRIGUN = "Trigun (1998) {tvdb-77680}.json"
STAMPEDE = "TRIGUN STAMPEDE (2023) {tvdb-421378}.json"

REMOVED = {
    BEBOP: ["Black", "Syndicate"],
    VENDING: ["Association", "Hunters"],
    SPY: ["Academy", "Princess", "Thorn"],
    TRIGUN: ["Millions"],
    STAMPEDE: ["Millions"],
}
KEPT = {
    BEBOP: ["Swordfish", "Valentine"],
    "Fire Force (2019) {tvdb-355480}.json": ["pyrokinetic"],
    "My Hero Academia {tvdb-305074}.json": ["Toga"],
    SPY: ["Bond", "Briar", "Forger"],
    "Serial Experiments Lain (1998) {tvdb-78814}.json": ["Wired", "Knights"],
    TRIGUN: ["Stampede"],
    STAMPEDE: ["Stampede"],
}
# The longer terms that still carry a removed word.
FULL_TERMS = {
    BEBOP: ["Jet Black", "European syndicate", "Red Dragon Crime Syndicate"],
    VENDING: ["Hunter Association"],
    SPY: ["Eden Academy", "Princess Lorelei", "Thorn Princess"],
    TRIGUN: ["Millions Knives"],
    STAMPEDE: ["Millions Knives"],
}


def _load(name):
    return json.loads((GLOSSARIES / name).read_text(encoding="utf-8"))


@pytest.mark.parametrize("name", sorted(REMOVED))
def test_ordinary_word_fragments_are_not_names(name):
    assert sorted(set(REMOVED[name]) & set(_load(name)["names"])) == []


@pytest.mark.parametrize("name", sorted(KEPT))
def test_real_characters_and_terms_stay_names(name):
    assert sorted(set(KEPT[name]) - set(_load(name)["names"])) == []


@pytest.mark.parametrize("name", sorted(FULL_TERMS))
def test_longer_terms_stay_listed(name):
    g = _load(name)
    assert sorted(set(FULL_TERMS[name]) - set(g["names"]) - set(g["phrases"])) == []
