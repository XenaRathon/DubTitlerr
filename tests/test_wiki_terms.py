"""Creature, place, item and technique terms mined from each show's wiki (tools/wiki_terms.py).

The terms are recorded in tests/fixtures/glossary_additions_wiki_terms.json; tests/test_glossary_additions.py merges that record
with the #353 one, so the whole-wordlist, loop-removal and prompt-size tests there cover these terms too."""

import json
import re
import urllib.parse
from pathlib import Path

import pytest

from tools import wiki_terms

ROOT = Path(__file__).resolve().parent.parent
TERMS = json.loads((ROOT / "tests" / "fixtures" / "glossary_additions_wiki_terms.json").read_text(encoding="utf-8"))
SHIPPED = sorted(p.name for p in (ROOT / "glossaries").glob("*.json"))


def _gloss(**extra):
    return {"names": ["Frieren"], "phrases": [], "token_fixes": {}, "phrase_fixes": {}, **extra}


def _page(title, kind="place", length=100, categories=("Locations",)):
    return {"title": title, "kind": kind, "category": categories[0], "categories": list(categories), "length": length}


def _select(pages, gloss=None, ordinary=frozenset(), flagged=frozenset(), headroom=0):
    names, phrases = wiki_terms.select(pages, gloss or _gloss(), ordinary=set(ordinary), skip=set(flagged), headroom=headroom)
    return list(names), list(phrases)


def test_a_single_word_is_a_name_and_several_words_are_a_phrase():
    assert _select([_page("Äußerst"), _page("Weise (Region)"), _page("Graf Granat")]) == (["Weise"], ["Graf Granat"])


@pytest.mark.parametrize("categories", [("Demons", "Male Characters"), ("Locations", "Characters")])
def test_a_character_page_is_left_out(categories):
    assert _select([_page("Aura the Guillotine", categories=categories)]) == ([], [])


def test_ordinary_known_and_flagged_terms_are_left_out():
    pages = [_page(t) for t in ("Flash", "Black Flash", "Frieren", "frieren", "Ende", "List of Places", "Weise/Gallery")]
    assert _select(pages, ordinary={"flash", "black", "list", "of", "places"}, flagged={"ende"}) == ([], [])


def test_a_model_code_is_left_out():
    assert _select([_page("PTRD-41"), _page("Megabuilding H10")]) == ([], [])


def test_an_ordinary_word_already_exempt_from_loop_removal_does_not_block_a_phrase():
    gloss = _gloss(phrases=["Demon King"])
    assert _select([_page("Demon Zoltraak")], gloss=gloss, ordinary={"demon", "king"}) == ([], ["Demon Zoltraak"])


def test_the_prompt_budget_is_filled_longest_page_first_and_kinds_take_turns():
    gloss = _gloss(names=["x" * 970])
    pages = [_page("Aaaaaaaa", length=10), _page("Bbbbbbbb", length=30), _page("Cccccccc", "item", length=20)]
    assert _select(pages, gloss=gloss, headroom=10) == (["Bbbbbbbb", "Cccccccc"], [])
    assert _select(pages, gloss=gloss, headroom=20) == (["Bbbbbbbb"], [])


def test_every_shipped_glossary_is_recorded():
    assert sorted(TERMS) == SHIPPED


def test_every_shipped_glossary_but_two_gained_terms():
    # One Pace is already over the repair prompt's cap; the vending machine wiki lists only places named in ordinary words.
    empty = [name for name in SHIPPED if not (TERMS[name]["names"] or TERMS[name]["phrases"])]
    assert empty == ["One Pace.json", "Reborn as a Vending Machine, I Now Wander the Dungeon (2023) {tvdb-423121}.json"]


@pytest.mark.parametrize("name", SHIPPED)
def test_no_term_its_own_page_puts_outside_the_show_is_shipped(name):
    titles = {source["title"] for source in [*TERMS[name]["names"].values(), *TERMS[name]["phrases"].values()]}
    assert titles & wiki_terms.NOT_SPOKEN.get(name, set()) == set()


@pytest.mark.parametrize("name", SHIPPED)
def test_every_term_records_a_non_character_wiki_category(name):
    for term, source in [*TERMS[name]["names"].items(), *TERMS[name]["phrases"].items()]:
        assert source["kind"] in wiki_terms.KINDS, term
        assert source["category"] and not re.search("character", source["category"], re.I), term
        assert term == wiki_terms.term_of(source["title"]), term


def _stub_wiki(monkeypatch, members, texts=None):
    """A wiki holding only the categories in ``members`` ({category: [titles]}) and the page texts in ``texts``."""

    def reply(url):
        q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlsplit(url).query).items()}
        if q.get("list") == "categorymembers":
            titles = members.get(q["cmtitle"].removeprefix("Category:"), []) if q["cmtype"] == "page" else []
            return {"query": {"categorymembers": [{"ns": 0, "title": t} for t in titles]}}
        if q.get("prop") == "revisions":
            text = (texts or {}).get(q["titles"])
            page = {"revisions": [{"slots": {"main": {"*": text}}}]} if text else {"missing": ""}
            return {"query": {"pages": {"1": page}}}
        pages = {}
        for title in q["titles"].split("|"):
            categories = [{"title": "Category:" + c} for c, titles in members.items() if title in titles]
            pages[title] = {"title": title, "length": 50, "categories": categories}
        return {"query": {"pages": pages}}

    monkeypatch.setattr(wiki_terms.glossary_verify, "_http_json", reply)


def test_creature_categories_are_read_for_a_show_that_does_not_list_them(monkeypatch):
    _stub_wiki(monkeypatch, {"Locations": ["Somewhere"], "Ecology": ["Vorpling"]})
    pages = wiki_terms.fetch_pages("https://x.fandom.com/api.php", {"place": ["Locations"]})
    assert {p["title"]: (p["kind"], p["category"]) for p in pages} == {
        "Somewhere": ("place", "Locations"),
        "Vorpling": ("creature", "Ecology"),
    }


def test_the_rows_of_a_creature_overview_page_are_creatures_without_their_own_page(monkeypatch):
    texts = {
        "Ecology": "== Named ==\n{{Beasties}}\n{{Ref|ch=1}}\n",
        "Template:Beasties": (
            "{{Ecology\n|name = Grubnash: Mud Hog\n|d = x\n}}\n{{Ecology\n|name = [[Quillet|Quillet: Bird]]{{Note|n}}\n}}\n"
        ),
    }
    _stub_wiki(monkeypatch, {"Ecology": ["Ecology"]}, texts)
    pages = wiki_terms.fetch_pages("https://x.fandom.com/api.php", {})
    assert sorted((p["title"], p["kind"], p["category"]) for p in pages) == [
        ("Ecology", "creature", "Ecology"),
        ("Grubnash", "creature", "Ecology"),
        ("Quillet", "creature", "Ecology"),
    ]


def test_a_shared_wiki_gives_a_show_only_its_own_creatures():
    animal = _page("Vorpling", "creature", categories=("Animals",))
    ours = _page("Quillet", "creature", categories=("Animals", "Cyberpunk Edgerunners fauna"))
    assert wiki_terms.in_show("Cyberpunk Edgerunners (2022) {tvdb-384541}.json", [animal, ours]) == [ours]
    assert wiki_terms.in_show("My Hero Academia Vigilantes (2025) {tvdb-458058}.json", [animal]) == []
    assert wiki_terms.in_show("My Hero Academia {tvdb-305074}.json", [animal]) == [animal]
