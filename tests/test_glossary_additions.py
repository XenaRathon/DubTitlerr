"""Issue #353: names added to the shipped glossaries from each show's wiki.

tests/fixtures/glossary_additions_353.json records, per glossary, the wiki used and each added
term with the wiki title (or redirect) that carries its spelling. glossary_additions_wiki_terms.json records the creature,
place, item and technique terms added after it (tools/wiki_terms.py); both are checked here as one set of additions.
"""

import functools
import json
import re
from pathlib import Path

import pytest

import glossary
import hallucination
import repair
from tests.test_glossary_cleanup import REMOVED

ROOT = Path(__file__).resolve().parent.parent


def _record(name):
    return json.loads((ROOT / "tests" / "fixtures" / name).read_text(encoding="utf-8"))


RECORD = _record("glossary_additions_353.json")
for _show, _terms in _record("glossary_additions_wiki_terms.json").items():
    for _key in ("names", "phrases"):
        RECORD[_show][_key].update(_terms[_key])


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


# Forms no list carries: dropped-g speech ('makin') and the words the #353 critic found rewritten.
DROPPED_G = {w[:-1] for w in CORPUS if w.endswith("ing")}
REPORTED = set(
    "makin mockin flamin learnin stuffin staffin cascadin caterin soothes seethes souths soothsay forages forges fridges verges "
    "diameters commoner gorger grudger discards discords brokered axed grayed greyed pacifics coppered".split()
)
SWEEP = sorted(set(CORPUS) | DROPPED_G | REPORTED)


@pytest.mark.parametrize("name", sorted(RECORD))
def test_additions_change_nothing_across_the_wordlist(name, monkeypatch):
    """Neither the correction nor the repair-line flag may differ. The gate is the bundled list alone, so this also covers
    hosts that have the full word list."""
    assert glossary.jellyfish is not None  # without it the phonetic tier is off and this passes vacuously
    monkeypatch.setattr(glossary, "_WORDS", BUNDLED)
    g, base = _with_and_without_additions(name)
    # correct() re-cleans the same fix maps and re-checks the same names for every word swept. Both are pure, so do each
    # once; ``g`` and ``base`` hold the maps for the whole test, which keeps their ids unique.
    cleaned, clean = {}, glossary._clean_fix_map

    def clean_once(fixes):
        if id(fixes) not in cleaned:
            cleaned[id(fixes)] = clean(fixes)
        return cleaned[id(fixes)]

    monkeypatch.setattr(glossary, "_clean_fix_map", clean_once)
    monkeypatch.setattr(glossary, "has_override_syntax", functools.lru_cache(maxsize=None)(glossary.has_override_syntax))
    added = {t.lower() for t in RECORD[name]["names"]}  # a word that IS an added name is left alone on purpose
    changed = [
        word
        for word in SWEEP
        if word not in added
        and (glossary.correct(word, g), glossary.name_suspect(word, g))
        != (glossary.correct(word, base), glossary.name_suspect(word, base))
    ]
    assert changed == []


@pytest.mark.parametrize("name", sorted(RECORD))
def test_every_added_entry_is_marked_exact_only_and_nothing_else_is(name):
    g = glossary.load(str(ROOT / "glossaries" / name))
    assert sorted(g["exact_only"]) == sorted([*RECORD[name]["names"], *RECORD[name]["phrases"]])


def test_an_exact_only_name_is_neither_a_fuzzy_nor_a_phonetic_target(monkeypatch):
    monkeypatch.setattr(glossary, "_WORDS", BUNDLED)
    fuzzy, phonetic = "doflaminga", "spondum"
    plain = glossary.load_dict({"names": ["Doflamingo", "Spandam"]})
    exact = glossary.load_dict({"names": ["Doflamingo", "Spandam"], "exact_only": ["Doflamingo", "Spandam"]})
    for word, name in ((fuzzy, "Doflamingo"), (phonetic, "Spandam")):
        assert glossary.correct(word, plain)[0] == name
        assert glossary.correct(word, exact) == (word, 0)
    assert glossary.name_suspect("doflaming", plain) and not glossary.name_suspect("doflaming", exact)
    assert glossary.correct("Spandam", exact) == ("Spandam", 0) and not glossary.name_suspect("Spandam", exact)


def test_an_older_name_still_wins_over_a_closer_exact_only_one(monkeypatch):
    monkeypatch.setattr(glossary, "_WORDS", BUNDLED)
    g = glossary.load_dict({"names": ["Doflaminga", "Doflamingo"], "exact_only": ["Doflaminga"]})
    assert glossary.correct("doflamingu", g)[0] == "Doflamingo"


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
GENERIC_NOUNS |= {"Bicorn", "Couatl", "Doppelganger", "Jackalope", "Kaiju", "Kelpie", "Kobolds"}
GENERIC_NOUNS |= {"Quirkless", "Shapeshifter", "Warg", "Wurm"}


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


@pytest.mark.parametrize("mark", [5, "Spandam", [None, 7, "Doflamingo"]])
def test_a_hand_edited_exact_only_of_the_wrong_shape_never_fails_a_line(mark):
    g = glossary.load_dict({"names": ["Doflamingo"], "exact_only": mark})
    assert glossary.correct("Doflamingo", g) == ("Doflamingo", 0)
    assert glossary.name_suspect("Doflamingo", g) is False
