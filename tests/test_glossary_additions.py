"""Issue #353: names added to the shipped glossaries from each show's wiki.

tests/fixtures/glossary_additions_353.json records, per glossary, the wiki used and each added
term with the wiki title (or redirect) that carries its spelling.
"""

import json
import re
from pathlib import Path

import pytest

import glossary
import hallucination
import repair
from tests.test_glossary_cleanup import REMOVED

ROOT = Path(__file__).resolve().parent.parent
RECORD = json.loads((ROOT / "tests" / "fixtures" / "glossary_additions_353.json").read_text(encoding="utf-8"))


def _words(name):
    lines = (ROOT / "tests" / "fixtures" / name).read_text(encoding="utf-8").splitlines()
    return {w for w in lines if w and not w.startswith("#")}


BUNDLED = _words("../../common_words.txt")
# Common English, plus the forms ASR writes that the production word list lacks ('aint', 'daikon').
ORDINARY = _words("english_common_words.txt") | BUNDLED
CORPUS = sorted(w for w in ORDINARY | _words("english_asr_forms.txt") if len(w) >= glossary.MIN_FUZZY_LEN)


def _with_and_without_additions(name):
    g = glossary.load(str(ROOT / "glossaries" / name))
    base = dict(g, **{key: [t for t in g[key] if t not in RECORD[name][key]] for key in ("names", "phrases")})
    return g, base


@pytest.mark.parametrize("name", sorted(RECORD))
def test_additions_rewrite_no_common_word(name, monkeypatch):
    """The gate is the bundled list alone, so this also covers hosts that have the full word list."""
    assert glossary.jellyfish is not None  # without it the phonetic tier is off and this passes vacuously
    monkeypatch.setattr(glossary, "_WORDS", BUNDLED)
    g, base = _with_and_without_additions(name)
    added = dict(g, names=list(RECORD[name]["names"]), phrase_fixes={})
    changed = []
    for word in CORPUS:
        # Only a word an added name can change on its own can differ; the prefilter keeps this fast.
        if glossary.correct(word, added)[0] != word:
            got = glossary.correct(word, g)[0]
            if got != glossary.correct(word, base)[0]:
                changed.append((word, got))
    assert changed == []


def _loop_exempt(gloss):
    return {t for k in gloss["names"] + gloss["phrases"] for t in re.findall(r"[a-z0-9']+", k.lower())}


@pytest.mark.parametrize("name", sorted(RECORD))
def test_additions_do_not_exempt_common_words_from_loop_removal(name):
    g, base = _with_and_without_additions(name)
    # The names #230 removed exempted their words before #353, so an added full term does not newly exempt them.
    base["names"] += REMOVED.get(name, [])
    newly = _loop_exempt(g) - _loop_exempt(base)
    assert sorted(t for t in newly if t.removesuffix("'s") in ORDINARY) == []


@pytest.mark.parametrize("word", ["the", "of", "all", "no", "red", "black"])
def test_a_looped_common_word_is_still_dropped(word):
    cards = [{"text": f"{word.title()}!"} for _ in range(20)]
    for name in sorted(RECORD):
        g, base = _with_and_without_additions(name)
        dropped = [hallucination.repeat_loops(cards, known=[*x["names"], *x["phrases"]])[0] for x in (g, base)]
        assert dropped[0] == dropped[1], name


@pytest.mark.parametrize("name", sorted(RECORD))
def test_additions_push_no_earlier_term_out_of_the_repair_prompt(name):
    g, base = _with_and_without_additions(name)
    assert set(repair._glossary_terms(base).split(", ")) - set(repair._glossary_terms(g).split(", ")) == set()


# Creature kinds and epithets: dialogue says these as ordinary nouns, so they are not names to correct towards.
GENERIC_NOUNS = {"Barometz", "Basilisk", "Cockatrice", "Cyclops", "Hippogriff", "Kraken", "Longshot", "Undine", "Wyvern"}


def test_no_generic_noun_is_added_as_a_name():
    assert {n for r in RECORD.values() for n in r["names"]} & GENERIC_NOUNS == set()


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
