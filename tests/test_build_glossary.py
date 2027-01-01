"""tools.build_glossary: a show's glossary from its wiki (#321). The wiki is faked; no test touches the network."""

import json
import urllib.parse

import pytest

import community_glossary
import glossary
from tools import build_glossary as bg

API = "https://inventedshow.fandom.com/api.php"

CONFIG = {
    "show": "Invented Show (2020) {tvdb-1}",
    "title": "Invented Show",
    "wiki": API,
    "characters": ["Characters+"],
    "episodes": ["Episodes"],
    "terms": {"place": ["Locations"], "technique": ["Techniques"]},
}


class FakeWiki:
    """Categories, page texts and redirects, answering the API queries the builder makes."""

    def __init__(self, categories, texts=None, redirects=None, subcategories=None):
        self.categories = categories
        self.texts = texts or {}
        self.redirects = redirects or {}
        self.subcategories = subcategories or {}
        self.requests = []

    def __call__(self, url):
        params = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
        self.requests.append(params)
        if params.get("list") == "categorymembers":
            category = params["cmtitle"].removeprefix("Category:")
            if params["cmtype"] == "subcat":
                members = [{"title": f"Category:{c}", "ns": 14} for c in self.subcategories.get(category, [])]
            else:
                members = [{"title": t, "ns": 0} for t in self.categories.get(category, [])]
            return {"query": {"categorymembers": members}}
        titles = params["titles"].split("|")
        pages, redirects = {}, []
        for number, title in enumerate(titles):
            if "redirects" in params and title in self.redirects:
                redirects.append({"from": title, "to": self.redirects[title]})
                title = self.redirects[title]
            listed = [c for c, members in self.categories.items() if title in members]
            page = {"title": title, "ns": 0}
            if not listed and title not in self.texts:
                page["missing"] = ""
            if params.get("prop") == "revisions" and title in self.texts:
                page["revisions"] = [{"slots": {"main": {"*": self.texts[title]}}}]
            if params.get("prop") == "categories|info":
                page["categories"] = [{"title": f"Category:{c}"} for c in listed]
                page["length"] = len(title) * 100
            pages[str(number)] = page
        return {"query": {"pages": pages, "redirects": redirects}}


def links(*titles):
    return " ".join(f"[[{t}]]" for t in titles)


@pytest.fixture
def words(tmp_path, monkeypatch):
    """A small word list standing for wamerican, in place of whatever the host has."""
    path = tmp_path / "words"
    listed = "stone marsh reed junking young comedy danger old man granny stout the castle alert mash".split()
    path.write_text("\n".join([*listed, "Vellor", "Pellam"]), encoding="utf-8")
    monkeypatch.setattr(glossary, "WORDLIST_PATH", str(path))
    for cache in ("_WORDS", "_ORDINARY", "_ORDINARY_STATUS"):
        monkeypatch.setattr(glossary, cache, None)
    corpus = tmp_path / "corpus.txt"
    corpus.write_text("# a comment\nhello\n", encoding="utf-8")
    return [str(corpus)]


def use(monkeypatch, wiki):
    monkeypatch.setattr(bg.wiki_terms.glossary_verify, "_http_json", wiki)
    return wiki


# --- what is read from the wiki -------------------------------------------------------------


def test_the_cast_is_the_character_pages_episode_pages_link_most_linked_first(monkeypatch):
    use(
        monkeypatch,
        FakeWiki(
            {
                "Characters": ["Brannoc Vell", "Nobody Linked"],
                "Villains": ["Quillon"],
                "Episodes": ["Episode 1", "Episode 2"],
                "Locations": ["Harrowfen", "Unvisited"],
            },
            texts={
                "Episode 1": links("Brannoc", "Quillon|the villain", "Harrowfen#History", "Some Movie"),
                "Episode 2": links("Brannoc Vell", "brannoc Vell"),
            },
            redirects={"Brannoc": "Brannoc Vell"},
            subcategories={"Characters": ["Villains"]},
        ),
    )

    data = bg.gather(CONFIG)

    assert data["episodes"] == 2
    assert data["cast"] == [["Brannoc Vell", 2], ["Quillon", 1]]
    assert [p["title"] for p in data["terms"]] == ["Harrowfen"]
    assert data["linked"] == ["Brannoc Vell", "Harrowfen", "Quillon"]


@pytest.mark.parametrize(
    "categories, texts",
    [
        ({"Characters": ["Quillon"]}, {}),  # no episode pages
        ({"Characters": ["Quillon"], "Episodes": ["Episode 1"]}, {"Episode 1": "no links"}),  # none of the cast linked
        ({"Episodes": ["Episode 1"]}, {"Episode 1": links("Quillon")}),  # no character pages
    ],
)
def test_a_wiki_that_gives_no_cast_is_refused(monkeypatch, categories, texts):
    use(monkeypatch, FakeWiki(categories, texts))
    with pytest.raises(RuntimeError):
        bg.gather(CONFIG)


# --- the rules ------------------------------------------------------------------------------


def data_for(cast, terms=()):
    pages = [
        {"title": t, "kind": kind, "category": kind, "categories": [kind], "length": 100 - i} for i, (t, kind) in enumerate(terms)
    ]
    return {"cast": [[t, n] for t, n in cast], "episodes": 20, "terms": pages}


def test_names_are_split_into_parts_with_the_full_name_as_a_phrase(words):
    data = data_for([("Brannoc Vell", 9), ("Old Man Harrow (character)", 2), ("Éowen", 1)])

    doc, _report = bg.build(CONFIG, data, words)

    assert doc["names"] == ["Brannoc", "Vell", "Harrow", "Eowen"]
    assert doc["phrases"] == ["Brannoc Vell", "Old Man Harrow"]
    assert doc["show"] == CONFIG["show"] and doc["wiki"] == API and doc["hard_fixes"] == {}


def test_ordinary_names_stay_for_the_main_cast_and_real_names_only(words):
    main = [(f"Pellam{chr(97 + i)}", 10) for i in range(11)]
    data = data_for([("Stone", 20), *main, ("Reed Pellamz", 3), ("Young Man", 3), ("Castle", 3)])

    doc, report = bg.build(CONFIG, data, words)

    assert {"Stone", "Reed", "Pellamz"} <= set(doc["names"])
    assert "Castle" not in doc["names"] and "Young" not in doc["names"] and "Young Man" not in doc["phrases"]
    assert {"Stone", "Reed"} <= set(doc["verified"])
    assert report["left_out"] == ["Young Man", "Castle"]
    assert community_glossary.clean_glossary(doc)[1] == []


def test_the_main_cast_is_the_twelve_most_linked_with_ties(words):
    cast = [(f"Pellam{chr(97 + i)}", 20 - i) for i in range(11)] + [("Brannocka", 5), ("Brannockb", 5), ("Brannockc", 4)]

    doc, report = bg.build(CONFIG, data_for(cast), words)

    assert report["main_cast"][-2:] == ["Brannocka", "Brannockb"] and len(report["main_cast"]) == 13
    assert "Brannockc" in doc["exact_only"] and "Brannocka" not in doc["exact_only"]


def test_only_strong_main_cast_names_are_left_open_to_correction(words):
    main = [("Quillon Brannocsdottir", 9), ("Brak", 8), ("Stone", 7), ("Jonkin", 6), ("Brannoc", 5), ("Vee", 5), ("Castle", 5)]
    filler = [(f"Vell{chr(97 + i)}morrow", 5) for i in range(5)]
    terms = [("Harrowfen", "place"), ("Kestrelstrike", "technique")]

    doc, report = bg.build(CONFIG, data_for([*main, *filler, ("Thessaly", 1)], terms), words)

    open_names = [n for n in doc["names"] if n not in doc["exact_only"]]
    assert "Quillon" in open_names and "Brannocsdottir" in open_names
    assert "Brak" in open_names  # a code of three letters is not weak, however short
    assert "Stone" not in open_names  # an ordinary word
    assert "Jonkin" not in open_names  # "junkin", the dropped-g form of a listed word, would become it
    assert "Vee" not in open_names  # weak: short, and a sound code under three letters
    assert "Castle" not in open_names and "Castle" in doc["names"]  # ordinary, though long enough by sound
    assert "Thessaly" not in open_names  # not main cast
    assert "Harrowfen" in doc["initial_prompt"] and "Kestrelstrike" not in doc["initial_prompt"]
    assert {"Harrowfen", "Kestrelstrike"} <= set(doc["exact_only"])
    assert set(doc["phrases"]) <= set(doc["exact_only"])
    assert report["open"] == open_names
    assert report["closed_by_sweep"] == ["Jonkin"]
    assert glossary.correct("We're junkin it.", doc)[0] == "We're junkin it."


def test_a_name_the_bundled_list_alone_would_rewrite_into_is_closed(words, tmp_path):
    # "comedy" is listed, so the full gate leaves it alone; on a host with only the bundled list it sounds like Komadi.
    doc, report = bg.build(CONFIG, data_for([("Komadi", 9)]), words)
    assert "Komadi" in doc["exact_only"] and report["closed_by_sweep"] == ["Komadi"]


@pytest.mark.parametrize("missing", ["jellyfish", "word list"])
def test_the_rules_cannot_be_applied_without_the_matcher_and_the_word_list(words, monkeypatch, missing):
    if missing == "jellyfish":
        monkeypatch.setattr(glossary, "jellyfish", None)
    else:
        monkeypatch.setattr(glossary, "WORDLIST_PATH", "/nonexistent/words")
    with pytest.raises(RuntimeError, match=missing):
        bg.build(CONFIG, data_for([("Brannoc", 9)]), words)


def test_an_ordinary_term_is_not_taken_and_configured_names_are_dropped_added_and_respelled(words):
    config = {
        **CONFIG,
        "drop": ["Stout"],
        "add": ["Zibbler", "Young", "Marsh"],
        "verify": ["Marsh"],
        "respell": {"Vellar": "Vellor"},
    }
    data = data_for([("Stout Brannoc", 9), ("Oren Vellar", 8)], [("Castle", "place"), ("Harrowfen", "place")])

    doc, report = bg.build(config, data, words)

    assert doc["names"] == ["Brannoc", "Oren", "Vellor", "Zibbler", "Marsh", "Harrowfen"]
    assert report["removed"] == ["Young"] and "Marsh" in doc["verified"] and community_glossary.clean_glossary(doc)[1] == []
    assert "Oren Vellor" in doc["phrases"] and "Marsh" in doc["exact_only"]


def test_the_prompt_starts_with_the_main_cast_holds_every_open_name_and_fits(words):
    cast = [(f"Brannoc{chr(97 + i)} Vellmorrow{chr(97 + i)}", 30 - i) for i in range(12)]
    cast += [(f"Quillon{i:c}", 1) for i in range(97, 123)]
    terms = [("Harrowfen", "place"), ("Kestrelstrike", "technique")]

    doc, report = bg.build(CONFIG, data_for(cast, terms), words)

    prompt = doc["initial_prompt"]
    assert prompt.startswith(
        "This is Invented Show, a Japanese anime (English dub). Spell names correctly: Brannoca Vellmorrowa, "
    )
    assert len(prompt) <= 512 and prompt.endswith(".")
    assert report["open"] and all(name in prompt for name in report["open"])
    assert "Kestrelstrike" not in prompt


# --- a glossary the install already built ---------------------------------------------------


def install_file(**fields):
    base = {"show": CONFIG["show"], "names": [], "phrases": [], "hard_fixes": {}, "verified": [], "flagged": {}}
    return {**base, **fields}


def test_an_install_name_is_added_only_when_it_is_no_ordinary_word_and_the_wiki_has_it(words, monkeypatch):
    use(monkeypatch, FakeWiki({}, texts={"Zibbler": "x", "Castle": "x", "Pim Ardry": "x"}, redirects={"Pim": "Pim Ardry"}))
    install = install_file(
        names=["Zibbler", "Castle", "Fizzbang", "Pim", "Brannoc"],
        phrases=["Zed Fizzbang"],
        verified=["Castle", "Fizzbang"],
        hard_fixes={"Harvel": "Arvel"},
        flagged={"Zed": {"context": ["a line of dialogue"]}},
    )

    data = {**data_for([("Brannoc", 9)]), "linked": ["Zibbler", "Pim Ardry"]}
    doc, report = bg.build(CONFIG, data, words, install)

    assert doc["names"] == ["Brannoc", "Zibbler", "Pim"]
    assert {"Zibbler", "Pim"} <= set(doc["exact_only"]) and "Zibbler" not in doc["verified"]
    assert doc["hard_fixes"] == {} and "dialogue" not in json.dumps(doc) + json.dumps(report)
    assert report["install_added"] == ["Zibbler", "Pim"]
    assert report["install_rejected"] == {
        "Castle": "ordinary word",
        "Fizzbang": "no wiki page",
        "Zed Fizzbang": "no wiki page",
    }
    assert report["install_hard_fixes"] == {"Harvel": "Arvel"}


@pytest.mark.parametrize("heard_install, heard_wiki, kept", [(40, 0, "Rhona"), (40, 3, "Rhuna"), (0, 0, "Rhuna")])
def test_a_spelling_disagreement_goes_to_the_dub_only_on_transcript_evidence(words, monkeypatch, heard_install, heard_wiki, kept):
    use(monkeypatch, FakeWiki({}))
    acquired = {
        "Rhonna": {"canonical": "Rhona", "canonical_count": heard_install},
        "Rune": {"canonical": "Rhuna", "canonical_count": heard_wiki},
    }
    install = install_file(names=["Rhona"], acquired=acquired)
    config = {**CONFIG, "near": 0.4}

    doc, report = bg.build(config, data_for([("Rhuna Orlo", 9)]), words, install)

    assert kept in doc["names"] and ("Rhona" if kept == "Rhuna" else "Rhuna") not in doc["names"]
    assert f"{kept} Orlo" in doc["phrases"]
    assert report["disagreements"] == [
        {
            "wiki": "Rhuna",
            "install": "Rhona",
            "heard_wiki": heard_wiki,
            "variant_wiki": 0,
            "heard_install": heard_install,
            "variant_install": 0,
            "kept": kept,
        }
    ]


# --- the command ----------------------------------------------------------------------------


def test_the_command_writes_the_glossary_and_report_and_reuses_what_it_fetched(words, monkeypatch, tmp_path):
    wiki = use(
        monkeypatch,
        FakeWiki({"Characters": ["Brannoc Vell"], "Episodes": ["Episode 1"]}, texts={"Episode 1": links("Brannoc Vell")}),
    )
    config = tmp_path / "show.json"
    config.write_text(json.dumps(CONFIG), encoding="utf-8")
    argv = ["--config", str(config), "--out", str(tmp_path / "out"), "--cache", str(tmp_path / "cache"), "--words", words[0]]

    assert bg.main(argv) == 0
    doc = json.loads((tmp_path / "out" / f"{CONFIG['show']}.json").read_text(encoding="utf-8"))
    report = (tmp_path / "out" / f"{CONFIG['show']}.report.md").read_text(encoding="utf-8")
    assert doc["names"] == ["Brannoc", "Vell"]
    assert CONFIG["show"] in report and "main cast" in report.lower() and "Brannoc" in report

    asked = len(wiki.requests)
    assert bg.main(argv) == 0 and len(wiki.requests) == asked
    config.write_text(json.dumps({**CONFIG, "characters": ["Characters", "Villains"]}), encoding="utf-8")
    assert bg.main(argv) == 0 and len(wiki.requests) > asked


def test_the_command_fails_without_writing_when_the_wiki_gives_nothing(words, monkeypatch, tmp_path, capsys):
    use(monkeypatch, FakeWiki({}))
    config = tmp_path / "show.json"
    config.write_text(json.dumps(CONFIG), encoding="utf-8")

    argv = ["--config", str(config), "--out", str(tmp_path / "out"), "--cache", str(tmp_path / "cache"), "--words", words[0]]

    assert bg.main(argv) == 1
    assert "no episode pages" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()


def test_a_page_titled_by_a_description_names_no_one(words):
    data = data_for([("Vell's friend", 9), ("English teacher", 8), ("Brannoc Vell", 7), ("Oren de Vell", 6)])

    doc, report = bg.build(CONFIG, data, words)

    assert doc["names"] == ["Brannoc", "Vell", "Oren"]
    assert report["left_out"] == ["Vell's friend", "English teacher"]
    assert report["main_cast"] == ["Brannoc Vell", "Oren de Vell"]


def test_a_wiki_holding_two_series_is_read_by_episode_title_and_subpages_count_as_their_page(monkeypatch):
    use(
        monkeypatch,
        FakeWiki(
            {"Characters": ["Brannoc/2003", "Quillon"], "Episodes": ["Episode 1 (2003)", "Episode 1 (2009)"]},
            texts={"Episode 1 (2003)": links("Brannoc/2003"), "Episode 1 (2009)": links("Quillon")},
        ),
    )

    data = bg.gather({**CONFIG, "episode_match": r"\(2003\)"})

    assert data["episodes"] == 1 and data["cast"] == [["Brannoc", 1]]


def test_an_index_page_is_no_character(words):
    doc, report = bg.build(
        CONFIG, data_for([("List of Characters", 30), ("List Of characters in Vell", 20), ("Brannoc", 9)]), words
    )

    assert doc["names"] == ["Brannoc"] and report["main_cast"] == ["Brannoc"]


def test_a_configured_name_reaches_the_prompt_and_may_be_corrected(words):
    cast = [(f"Pellam{chr(97 + i)} Vellmorrow{chr(97 + i)}", 30 - i) for i in range(12)]
    cast += [(f"Quillon{chr(97 + i)}", 9) for i in range(20)]

    doc, report = bg.build({**CONFIG, "add": ["Brannocsdottir"]}, data_for(cast), words)

    assert "Brannocsdottir" in report["open"] and "Brannocsdottir" in doc["initial_prompt"]


def merged(monkeypatch, words, cast, names, linked=(), redirects=None, pages=(), config=CONFIG, **fields):
    use(monkeypatch, FakeWiki({}, texts=dict.fromkeys(pages, "x"), redirects=redirects))
    data = {**data_for(cast), "linked": list(linked)}
    return bg.build(config, data, words, install_file(names=names, **fields))


def test_an_install_name_with_its_own_page_is_another_name_not_a_spelling(words, monkeypatch):
    doc, report = merged(monkeypatch, words, [("Forbel", 9)], ["Dorbel"], linked=["Dorbel", "Forbel"], pages=["Dorbel", "Forbel"])

    assert doc["names"] == ["Forbel", "Dorbel"] and report["disagreements"] == []


def test_an_install_spelling_that_redirects_to_the_wiki_name_is_a_disagreement(words, monkeypatch):
    doc, report = merged(
        monkeypatch, words, [("Brannock", 9)], ["Brannoc"], pages=["Brannock"], redirects={"Brannoc": "Brannock"}
    )

    assert doc["names"] == ["Brannock"] and [r["install"] for r in report["disagreements"]] == ["Brannoc"]


def test_an_ordinary_word_never_replaces_a_name(words, monkeypatch):
    heard = {"Grampa": {"canonical": "Granny", "canonical_count": 4}}

    doc, report = merged(monkeypatch, words, [("Grannz", 9)], ["Granny"], acquired=heard)

    assert doc["names"] == ["Grannz"] and report["install_rejected"] == {"Granny": "ordinary word"}


def test_a_plural_of_a_name_already_held_is_not_added(words, monkeypatch):
    doc, report = merged(monkeypatch, words, [("Brannoc", 9)], ["Brannocs"], pages=["Brannocs"])

    assert doc["names"] == ["Brannoc"] and report["install_rejected"] == {"Brannocs": "plural of a held name"}


@pytest.mark.parametrize("heard, taken", [(0, "Vorlnit"), (9, "Vornit")])
def test_a_redirected_install_name_takes_the_pages_title_unless_the_dub_favours_it(words, monkeypatch, heard, taken):
    acquired = {"Vonit": {"canonical": "Vornit", "canonical_count": heard}}
    flagged = {"Vornit": {"canonical": "Vorlnit", "canonical_count": 2, "variant_count": 64}}

    doc, _report = merged(
        monkeypatch,
        words,
        [("Brannoc", 9)],
        ["Vornit"],
        linked=["Vorlnit"],
        pages=["Vorlnit"],
        redirects={"Vornit": "Vorlnit"},
        acquired=acquired,
        flagged=flagged,
    )

    assert doc["names"] == ["Brannoc", taken]


def test_two_install_spellings_of_one_page_are_added_once(words, monkeypatch):
    doc, _report = merged(
        monkeypatch,
        words,
        [("Brannoc", 9)],
        ["Tessly", "Tesslee"],
        linked=["Tesslee"],
        pages=["Tesslee"],
        redirects={"Tessly": "Tesslee"},
    )

    assert doc["names"] == ["Brannoc", "Tesslee"]


def test_an_install_name_no_episode_page_links_is_added_only_when_it_was_heard(words, monkeypatch):
    acquired = {"Hesto": {"canonical": "Hestor", "canonical_count": 3}}

    doc, report = merged(
        monkeypatch,
        words,
        [("Brannoc", 9)],
        ["Wendlow", "Hestor", "Quenby"],
        linked=["Quenby Vell"],
        pages=["Wendlow", "Hestor", "Quenby Vell"],
        redirects={"Quenby": "Quenby Vell"},
        acquired=acquired,
        config={**CONFIG, "several_series": True},
    )

    assert doc["names"] == ["Brannoc", "Hestor", "Quenby"]
    assert report["install_rejected"] == {"Wendlow": "no episode link, no count recorded"}


def test_a_redirected_install_name_counts_as_heard_when_the_dub_said_the_pages_title(words, monkeypatch):
    flagged = {"Vornit": {"canonical": "Vorlnit", "canonical_count": 11}}

    doc, _report = merged(
        monkeypatch, words, [("Brannoc", 9)], ["Vornit"], pages=["Vorlnit"], redirects={"Vornit": "Vorlnit"}, flagged=flagged
    )

    assert doc["names"] == ["Brannoc", "Vorlnit"]


def test_minor_characters_are_taken_most_linked_first_until_the_cast_fills_600_characters(words):
    main = [(f"Pellam{chr(97 + i)}", 40) for i in range(12)]
    minor = [(f"Brannocsdottir{chr(97 + i)}{chr(97 + j)}", 9) for i in range(3) for j in range(26)]

    doc, report = bg.build(CONFIG, data_for(main + minor + [("Vee Ox", 1)]), words)

    assert 570 < len(", ".join(doc["names"] + doc["phrases"])) <= bg.CAST_CAP == 600
    assert "Brannocsdottiraa" in doc["names"] and "Vee" not in doc["names"]  # nothing after the first that does not fit
    assert report["no_room"] == 12 + len(minor) + 1 - len(doc["names"])


def test_a_two_letter_part_of_a_minor_characters_name_is_no_name(words):
    cast = [(f"Pellam{chr(97 + i)}", 40) for i in range(12)] + [("Ox Brannoc", 2)]

    doc, _report = bg.build(CONFIG, data_for(cast), words)

    assert "Brannoc" in doc["names"] and "Ox" not in doc["names"] and "Ox Brannoc" in doc["phrases"]


def test_one_series_needs_only_the_wiki_page_for_an_install_name(words, monkeypatch):
    use(monkeypatch, FakeWiki({}, texts={"Wendlow": "x"}))
    data = {**data_for([("Brannoc", 9)]), "linked": []}

    doc, _report = bg.build(CONFIG, data, words, install_file(names=["Wendlow"]))

    assert doc["names"] == ["Brannoc", "Wendlow"]


def test_respelling_and_dropping_reach_the_names_an_install_adds(words, monkeypatch):
    config = {**CONFIG, "respell": {"Quorl": "Quorr"}, "drop": ["Mabrin"]}

    doc, report = merged(monkeypatch, words, [("Brannoc", 9)], ["Quorl", "Mabrin"], pages=["Quorl", "Mabrin"], config=config)

    assert doc["names"] == ["Brannoc", "Quorr"] and report["install_rejected"] == {"Mabrin": "dropped by the config"}


def test_a_disagreement_reports_how_often_each_spelling_was_written_as_a_variant(words, monkeypatch):
    flagged = {"Brannoq": {"canonical": "Brannoc", "variant_count": 27}}

    _doc, report = merged(monkeypatch, words, [("Brannoc", 9)], ["Brannoq"], flagged=flagged)

    row = report["disagreements"][0]
    assert (row["variant_install"], row["variant_wiki"], row["kept"]) == (27, 0, "Brannoc")
    assert "written 27 times" in bg.format_report(CONFIG, {**_full_report(report)})


def _full_report(report):
    return {
        "show": "x",
        "episodes": 1,
        "counts": {"names": 0, "phrases": 0, "cast_names": 0},
        "left_out": [],
        "removed": [],
        "too_few_links": 0,
        "no_room": 0,
        "install_added": [],
        "install_rejected": {},
        "install_hard_fixes": {},
        "main_cast": [],
        "open": [],
        "closed_by_sweep": [],
        "kept_ordinary": [],
        **report,
    }


def test_the_prompt_says_what_the_show_is(words):
    doc, _report = bg.build({**CONFIG, "about": "an animated series"}, data_for([("Brannoc", 9)]), words)

    assert doc["initial_prompt"].startswith("This is Invented Show, an animated series. Spell names correctly: ")


def test_two_install_spellings_the_config_makes_one_are_added_once_without_a_disagreement(words, monkeypatch):
    config = {**CONFIG, "respell": {"Quorl": "Quorr"}}

    doc, report = merged(monkeypatch, words, [("Brannoc", 9)], ["Quorl", "Quorr"], pages=["Quorl", "Quorr"], config=config)

    assert doc["names"] == ["Brannoc", "Quorr"] and report["disagreements"] == []


def test_a_name_ending_in_s_is_no_plural_of_an_ordinary_word_nothing_holds(words, monkeypatch):
    doc, _report = merged(monkeypatch, words, [("Brannoc", 9)], ["Castle", "Castles"], pages=["Castles"])

    assert doc["names"] == ["Brannoc", "Castles"]
