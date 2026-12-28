"""Unit tests for glossary_verify.py pure core (wiki HTTP + LLM are integration)."""

import io
import json
import os
import ssl
import threading
import time
import urllib.parse
import urllib.request

import pytest

import glossary_verify as gv


def gl(**kw):
    base = {"show": "One Piece", "names": [], "phrases": [], "hard_fixes": {}, "initial_prompt": "P"}
    base.update(kw)
    return base


def test_constants_present():
    assert gv.TOPK >= 3
    assert 0 < gv.CAND_CUTOFF < 1
    assert gv.VERIFY_MODEL
    assert gv.VERIFY_WORKERS >= 1


# --- T2: candidates ----------------------------------------------------------


def test_candidates_topk_and_cutoff():
    titles = ["Spandam", "Enies Lobby", "Going Merry", "Monkey D. Luffy", "Roronoa Zoro"]
    c = gv.candidates("spandom", titles, k=3)
    assert "Spandam" in c
    assert len(c) <= 3
    assert gv.candidates("zzzzxxxxqq", titles) == []  # nothing similar -> empty


def test_candidates_offer_a_whole_word_match_from_a_multi_word_title():
    """#166: the heard word is one word of the page's title, so no fuzzy ratio reaches it ('amber' vs
    'the amber fox crew' is under the 0.62 floor) and the page was never a candidate. Invented titles."""
    titles = ["The Amber Fox Crew", "Amberjack", "Nami"]
    c = gv.candidates("Amber", titles)
    assert "The Amber Fox Crew" in c
    assert "Amberjack" in c  # the fuzzy look-alike main offered is not lost


def test_candidates_offer_a_whole_word_match_at_either_edge_and_mid_title():
    assert "Sky Knight" in gv.candidates("Knight", ["Sky Knight", "Knightfall"])
    assert "Dame Sable Nightingale of the North" in gv.candidates("Dame Sable", ["Dame Sable Nightingale of the North", "Nami"])


def test_candidates_offer_a_redirect_alias_as_its_target_page():
    """#166's aliases: the heard word is in a redirect title, so the candidate offered is the canonical target."""
    aliases = {"Miss All Sunday": "Nico Robin", "World Nobles": "World Noble"}
    page_types = {"Nico Robin": "character", "World Noble": "organization", "Sandayu": "other"}
    titles = ["Nico Robin", "World Noble", "Sandayu"]
    assert "Nico Robin" in gv.candidates("Sunday", titles, aliases=aliases, page_types=page_types)
    assert "World Noble" in gv.candidates("Nobles", titles, aliases=aliases, page_types=page_types)


def test_candidates_do_not_treat_a_substring_or_a_sentence_as_a_whole_word_match():
    assert gv.candidates("Vex", ["Vexation"]) == []
    titles = ["Kento Nanami", "Nanami Is My Cousin And Also A Very Long Page Title Indeed"]
    assert gv.candidates("Nanami", titles) == ["Kento Nanami"]


def test_candidates_rank_the_name_page_above_a_title_that_only_contains_it():
    """#167: 'Luffy, Law' is an animated short (page type other), not a character; the character's page ranks
    first and the list title is down-ranked, never above it."""
    titles = ["Luffy, Law", "Monkey D. Luffy"]
    page_types = {"Monkey D. Luffy": "character", "Luffy, Law": "other"}
    c = gv.candidates("Luffy", titles, page_types=page_types)
    assert c[0] == "Monkey D. Luffy"
    assert c.index("Monkey D. Luffy") < c.index("Luffy, Law")


def test_candidates_keep_the_exact_page_for_the_bare_name_first():
    c = gv.candidates("Luffy", ["Luffy, Law", "Luffy", "Nami"], page_types={"Luffy": "character", "Luffy, Law": "other"})
    assert c[0] == "Luffy"


def test_page_type_reads_entities_and_non_entities_from_real_categories():
    assert gv.page_type(["Category:Male Characters", "Category:Humans"]) == "character"
    assert gv.page_type(["Category:Antagonist Groups", "Category:East Blue Pirate Crews"]) == "organization"
    assert gv.page_type(["Category:Mentioned Only Totto Land Islands"]) == "place"
    assert gv.page_type(["Category:One Piece Featurettes", "Category:Episodes Written by Tomohiro Nakayama"]) == "other"
    assert gv.page_type(["Category:Character Subpages"]) == "other"


def _onepiece_fixture():
    fixture = json.load(open("tests/fixtures/onepiece_wiki_candidates.json", encoding="utf-8"))
    page_types = {t: gv.page_type(cs) for t, cs in fixture["categories"].items()}
    return fixture["titles"], fixture["aliases"], page_types


def test_real_onepiece_wiki_titles_offer_the_s1_pages():
    """S1 on the recorded real One Piece title list: 'Black' reaches Black Cat Pirates (was crowded out),
    'Luffy' offers Monkey D. Luffy first, and the alias cases resolve to their target pages."""
    titles, aliases, page_types = _onepiece_fixture()
    black = gv.candidates("Black", titles, aliases=aliases, page_types=page_types)
    assert "Black Cat Pirates" in black
    assert black.index("Black Cat Pirates") < black.index("Black (Disambiguation)")
    assert "Mont Blanc Cricket" in gv.candidates("Mont", titles, aliases=aliases, page_types=page_types)
    assert "World Noble" in gv.candidates("Nobles", titles, aliases=aliases, page_types=page_types)
    assert "Nico Robin" in gv.candidates("Sunday", titles, aliases=aliases, page_types=page_types)
    assert "Gan Fall" in gv.candidates("Knight", titles, aliases=aliases, page_types=page_types)
    luffy = gv.candidates("Luffy", titles, aliases=aliases, page_types=page_types)
    assert luffy[0] == "Monkey D. Luffy"
    assert "Luffy, Law" in luffy  # the S1 case is still offered, just below the character's own page
    assert luffy.index("Monkey D. Luffy") < luffy.index("Luffy, Law")


def test_fetch_titles_caches_aliases_and_page_types_for_the_verify_run(tmp_path, monkeypatch):
    monkeypatch.setattr(gv, "CACHE_DIR", str(tmp_path / "wiki_cache"))

    def fake(url):
        if "apfilterredir=redirects" in url:
            return {"query": {"allpages": [{"title": "Luffy"}]}}
        if "list=allpages" in url:
            return {"query": {"allpages": [{"title": "Monkey D. Luffy"}, {"title": "Luffy, Law"}]}}
        if "redirects=1" in url and "prop=categories" not in url:
            return {"query": {"redirects": [{"from": "Luffy", "to": "Monkey D. Luffy"}]}}
        if "prop=categories" in url:
            return {
                "query": {
                    "pages": {
                        "1": {"title": "Monkey D. Luffy", "categories": [{"title": "Category:Male Characters"}]},
                        "2": {"title": "Luffy, Law", "categories": [{"title": "Category:One Piece Featurettes"}]},
                    }
                }
            }
        raise AssertionError(url)

    monkeypatch.setattr(gv, "_http_json", fake)
    assert gv.fetch_titles("https://x/api.php", "Show") == ["Monkey D. Luffy", "Luffy, Law"]
    aliases, page_types = gv.wiki_metadata("https://x/api.php", "Show")
    assert aliases == {"Luffy": "Monkey D. Luffy"}
    assert page_types == {"Monkey D. Luffy": "character", "Luffy, Law": "other"}
    cached = json.load(open(tmp_path / "wiki_cache" / "Show.json"))
    assert cached["aliases"] == aliases and cached["page_types"] == page_types


def test_verify_gives_candidates_the_cached_aliases_and_page_types(tmp_path, monkeypatch):
    api = "https://x.fandom.com/api.php"
    show = "One Piece"
    cache = tmp_path / "cache"
    cache.mkdir()
    (cache / "One_Piece.json").write_text(
        json.dumps(
            {
                "api": api,
                "fetched_at": time.time(),
                "titles": ["Nico Robin", "Monkey D. Luffy", "Luffy, Law", "Sandayu"],
                "aliases": {"Miss All Sunday": "Nico Robin", "Luffy": "Monkey D. Luffy"},
                "page_types": {
                    "Nico Robin": "character",
                    "Monkey D. Luffy": "character",
                    "Luffy, Law": "other",
                    "Sandayu": "other",
                },
            }
        )
    )
    monkeypatch.setattr(gv, "CACHE_DIR", str(cache))
    gloss_path = tmp_path / "g.json"
    gloss_path.write_text(json.dumps(gl(names=["Sunday", "Luffy"], show=show)))
    monkeypatch.setattr(gv, "resolve_wiki", lambda *a, **k: api)
    monkeypatch.setattr(gv, "fetch_titles", lambda *a, **k: ["Nico Robin", "Monkey D. Luffy", "Luffy, Law", "Sandayu"])
    monkeypatch.setattr(gv, "backend_problem", lambda *a, **k: "")
    seen = {}

    def fake_adjudicate(term, cands, show):
        seen[term] = cands
        return {"canonical": "", "confidence": "none", "dub_note": ""}

    monkeypatch.setattr(gv, "adjudicate", fake_adjudicate)
    gv._verify(str(gloss_path))
    assert "Nico Robin" in seen["Sunday"]
    assert seen["Luffy"][0] == "Monkey D. Luffy"
    assert seen["Luffy"].index("Monkey D. Luffy") < seen["Luffy"].index("Luffy, Law")


def test_fetch_aliases_flattens_a_two_hop_redirect_chain(monkeypatch):
    """A redirect chain (Old -> Mid -> Final) must resolve to the page title in the title list, not the
    intermediate redirect title that is itself a redirect."""

    def fake(url):
        if "apfilterredir=redirects" in url:
            return {"query": {"allpages": [{"title": "Old Name"}, {"title": "Mid Name"}]}}
        if "redirects=1" in url:
            return {
                "query": {
                    "redirects": [
                        {"from": "Old Name", "to": "Mid Name"},
                        {"from": "Mid Name", "to": "Final Name"},
                    ]
                }
            }
        raise AssertionError(url)

    monkeypatch.setattr(gv, "_http_json", fake)
    assert gv.fetch_aliases("https://x/api.php") == {"Old Name": "Final Name", "Mid Name": "Final Name"}


def test_fetch_titles_refetches_aliases_after_a_failed_redirect_request(tmp_path, monkeypatch):
    """A failed redirect listing (run 1) and a failed redirect chunk (run 2) leave the alias result incomplete, so each
    later run refetches aliases while the titles stay cached. Once a run completes (run 3) the result is cached for the
    full TTL and run 4 makes no request at all."""
    monkeypatch.setattr(gv, "CACHE_DIR", str(tmp_path / "wiki_cache"))
    api = "https://x/api.php"
    redirect_titles = ["Luffy"] + [f"Alias {n}" for n in range(50)]  # 51 redirects: two chunks of 50 and 1
    state = {"listing_fails": True, "second_chunk_fails": False, "chunk_calls": 0}
    title_list_calls = []

    def fake(url):
        if "list=allpages" in url and "apfilterredir=redirects" not in url:
            title_list_calls.append(url)
            return {"query": {"allpages": [{"title": "Monkey D. Luffy"}, {"title": "Luffy, Law"}]}}
        if "apfilterredir=redirects" in url:
            if state["listing_fails"]:
                raise OSError("redirect listing down")
            return {"query": {"allpages": [{"title": t} for t in redirect_titles]}}
        if "prop=categories" in url:
            return {
                "query": {
                    "pages": {
                        "1": {"title": "Monkey D. Luffy", "categories": [{"title": "Category:Male Characters"}]},
                        "2": {"title": "Luffy, Law", "categories": [{"title": "Category:One Piece Featurettes"}]},
                    }
                }
            }
        if "redirects=1" in url:
            state["chunk_calls"] += 1
            if state["second_chunk_fails"] and state["chunk_calls"] == 2:
                raise OSError("redirect chunk down")
            names = urllib.parse.unquote(url.split("titles=", 1)[1]).split("|")
            return {"query": {"redirects": [{"from": n, "to": "Monkey D. Luffy"} for n in names if n in redirect_titles]}}
        raise AssertionError(url)

    monkeypatch.setattr(gv, "_http_json", fake)
    cache_file = tmp_path / "wiki_cache" / "Show.json"

    # Run 1: the redirect listing fails. Titles are returned and cached, the alias result is not complete.
    assert gv.fetch_titles(api, "Show") == ["Monkey D. Luffy", "Luffy, Law"]
    assert json.load(open(cache_file))["metadata_complete"] is False
    assert gv.wiki_metadata(api, "Show")[0] == {}

    # Run 2: the listing is back, but the second redirect chunk fails: a partial alias map, still not complete.
    state.update(listing_fails=False, second_chunk_fails=True, chunk_calls=0)
    assert gv.fetch_titles(api, "Show") == ["Monkey D. Luffy", "Luffy, Law"]
    assert len(gv.wiki_metadata(api, "Show")[0]) == 50
    assert json.load(open(cache_file))["metadata_complete"] is False

    # Run 3: everything succeeds, so the complete alias map is written and cached.
    state.update(second_chunk_fails=False, chunk_calls=0)
    assert gv.fetch_titles(api, "Show") == ["Monkey D. Luffy", "Luffy, Law"]
    assert len(gv.wiki_metadata(api, "Show")[0]) == 51
    assert json.load(open(cache_file))["metadata_complete"] is True

    # Run 4: inside the TTL with complete metadata, nothing is requested; the titles were fetched only once.
    calls_before = len(title_list_calls)

    def no_requests(url):
        raise AssertionError(f"complete cache should not refetch: {url}")

    monkeypatch.setattr(gv, "_http_json", no_requests)
    assert gv.fetch_titles(api, "Show") == ["Monkey D. Luffy", "Luffy, Law"]
    assert len(title_list_calls) == calls_before == 1


def test_fetch_page_types_merges_categories_across_continuation_rounds(monkeypatch):
    """S1: MediaWiki's categories continuation repeats every page in the chunk but only pages with more
    categories to come carry a categories key. Round 2 must not wipe round 1's categories to 'other'."""
    calls = []

    def fake(url):
        calls.append(url)
        if "clcontinue" not in url:
            return {
                "continue": {"clcontinue": "round2", "continue": "||"},
                "query": {
                    "pages": {
                        "1": {
                            "title": "Monkey D. Luffy",
                            "categories": [{"title": "Category:Male Characters"}, {"title": "Category:Humans"}],
                        },
                        "2": {
                            "title": "Luffy, Law",
                            "categories": [{"title": "Category:One Piece Featurettes"}],
                        },
                        "3": {
                            "title": "Black Island",
                            "categories": [{"title": "Category:Mentioned Only Totto Land Islands"}],
                        },
                    }
                },
            }
        return {
            "query": {
                "pages": {
                    "1": {"title": "Monkey D. Luffy"},
                    "2": {"title": "Luffy, Law"},
                    "3": {"title": "Black Island"},
                }
            }
        }

    monkeypatch.setattr(gv, "_http_json", fake)
    out = gv.fetch_page_types("https://x/api.php", ["Monkey D. Luffy", "Luffy, Law", "Black Island"])
    assert len(calls) == 2 and "clcontinue=round2" in calls[1]
    assert out == {"Monkey D. Luffy": "character", "Luffy, Law": "other", "Black Island": "place"}


def test_candidates_filter_an_other_whole_word_page_from_the_slots():
    """N1(c): a non-entity whole-word title must not take one of the whole-word slots (and is not fuzzy here)."""
    titles = ["Amber Fox Company", "Amber Short Feature"]
    page_types = {"Amber Fox Company": "character", "Amber Short Feature": "other"}
    c = gv.candidates("Amber", titles, page_types=page_types)
    assert "Amber Fox Company" in c
    assert "Amber Short Feature" not in c


def test_candidate_score_ranks_entity_above_unknown_above_other():
    """N1(d): the entity band and unknown band must stay distinct from each other and from the floor."""
    entity = gv.candidate_score("Amber", "Amber Fox Company", page_types={"Amber Fox Company": "character"})
    unknown = gv.candidate_score("Amber", "Amber Fox Company", page_types={})
    other = gv.candidate_score("Amber", "Amber Fox Company", page_types={"Amber Fox Company": "other"})
    assert entity > unknown > other
    assert unknown > gv.CAND_CUTOFF


def test_candidates_use_all_four_whole_word_slots():
    """N1(e): four whole-word matches are offered in their own slots when no fuzzy hits exist."""
    titles = [
        "Amber Expedition Alpha",
        "Amber Expedition Bravo",
        "Amber Expedition Charlie",
        "Amber Expedition Delta",
        "Amber Expedition Echo",
    ]
    c = gv.candidates("Amber", titles)
    assert len(c) == 4
    assert "Amber Expedition Echo" not in c


# --- T3: apply_results -------------------------------------------------------


def test_apply_never_deletes_the_original_term():
    """The 2026-08-21 bug: `lst[i] = canon` replaced in place, deleting 17 names and 6
    phrases from the live One Pace glossary into `verified`, which nothing reads."""
    g = gl(names=["Spandom", "Luffy"])
    res = {
        "Spandom": {"canonical": "Spandam", "confidence": "high", "dub_note": ""},
        "Luffy": {"canonical": "Luffy", "confidence": "high", "dub_note": ""},
    }
    out = gv.apply_results(g, res)
    assert "Spandom" in out["names"]  # <- the whole point
    assert set(out["verified"]) >= {"Spandom", "Luffy"}
    assert out["initial_prompt"] == "P"  # curated prompt preserved


def test_apply_adds_an_expansion_alongside_routed_by_shape():
    """`Doflamingo` -> `Donquixote Doflamingo` is the same entity written longer: additive,
    and multi-word so it belongs in `phrases` -- `names` feeds a per-TOKEN matcher."""
    g = gl(names=["Doflamingo"])
    out = gv.apply_results(g, {"Doflamingo": {"canonical": "Donquixote Doflamingo", "confidence": "high", "dub_note": ""}})
    assert out["names"] == ["Doflamingo"]
    assert out["phrases"] == ["Donquixote Doflamingo"]


def test_apply_flags_a_respelling_instead_of_applying_it():
    """The dangerous class. Measured on One Pace, every wrong high-confidence canonical was
    a respelling: Raftel->Ratel, Jabra->Jabari, Alabasta->Arabasta, Kaido->Kaidou."""
    g = gl(names=["Raftel", "Jabra"])
    out = gv.apply_results(
        g, {"Raftel": {"canonical": "Ratel", "confidence": "high"}, "Jabra": {"canonical": "Jabari", "confidence": "high"}}
    )
    assert out["names"] == ["Raftel", "Jabra"]  # neither applied
    assert "Ratel" not in out["names"] and "Jabari" not in out["names"]
    assert out["flagged"]["Raftel"] == {"reason": "respelling-needs-review", "canonical": "Ratel"}


def test_apply_is_idempotent_on_a_second_run():
    g = gl(names=["Doflamingo"])
    res = {"Doflamingo": {"canonical": "Donquixote Doflamingo", "confidence": "high"}}
    once = gv.apply_results(g, res)
    twice = gv.apply_results(once, res)
    assert twice["phrases"] == ["Donquixote Doflamingo"]  # not appended again
    assert twice["names"] == ["Doflamingo"]


def test_apply_flags_low_and_no_match_without_changing(monkeypatch):
    monkeypatch.setenv("VERIFY_QUEUE_NO_MATCH", "1")
    g = gl(names=["Krieg", "Blarg"])
    res = {
        "Krieg": {"canonical": "Don Krieg", "confidence": "low", "dub_note": ""},
        "Blarg": {"canonical": "", "confidence": "none", "dub_note": ""},
    }
    out = gv.apply_results(g, res)
    assert "Krieg" in out["names"] and "Blarg" in out["names"]
    assert "Krieg" in out["flagged"] and "Blarg" in out["flagged"]


def test_apply_routes_a_dub_form_respelling_to_review():
    """`Water Seven` -> `Water 7` is a respelling, not an expansion, so it is no longer
    auto-applied. The dub form is still the right answer -- a human confirms it, and the
    original is never lost in the meantime."""
    g = gl(phrases=["Water Seven"])
    res = {"Water Seven": {"canonical": "Water 7", "confidence": "high", "dub_note": "numeral"}}
    out = gv.apply_results(g, res)
    assert "Water Seven" in out["phrases"]
    assert out["flagged"]["Water Seven"]["canonical"] == "Water 7"


def test_apply_preserves_unknown_fields():
    g = gl(names=["Luffy"], hard_fixes={"ruffy": "Luffy"}, wiki="https://x.fandom.com/api.php")
    out = gv.apply_results(g, {"Luffy": {"canonical": "Luffy", "confidence": "high", "dub_note": ""}})
    assert out["hard_fixes"] == {"ruffy": "Luffy"} and out["wiki"].endswith("api.php")


# --- T4: pending_terms (incremental) -----------------------------------------


def test_pending_terms_skips_verified():
    g = gl(names=["Luffy", "Zoro"], phrases=["Grand Line"], verified=["Luffy"])
    p = gv.pending_terms(g)
    assert "Luffy" not in p and "Zoro" in p and "Grand Line" in p


# --- T5: build_adjudication_prompt -------------------------------------------


def test_prompt_has_term_candidates_and_dub_rule():
    p = gv.build_adjudication_prompt("spandom", ["Spandam", "Spandine"], "One Piece")
    assert "spandom" in p and "Spandam" in p
    assert "dub" in p.lower()
    assert "canonical" in p.lower()


# --- T6: wiki I/O pure helpers -----------------------------------------------


def test_wiki_candidates_from_messy_title():
    cands = gv.wiki_candidates("One Piece (1999) {tvdb-81797}")
    assert any("onepiece.fandom.com" in c for c in cands)
    assert all(c.endswith("/api.php") for c in cands)


def test_normalize_api_handles_bases_and_paths():
    assert gv.normalize_api("https://onepiece.fandom.com") == "https://onepiece.fandom.com/api.php"
    assert gv.normalize_api("https://onepiece.fandom.com/api.php").endswith("/api.php")
    assert gv.normalize_api("https://onepiece.fandom.com/wiki/Spandam").endswith("fandom.com/api.php")


def test_allpages_url_and_parse():
    u = gv.allpages_url("https://x.fandom.com/api.php")
    assert "list=allpages" in u and "apnamespace=0" in u
    titles, cont = gv.parse_allpages(
        {"query": {"allpages": [{"title": "Spandam"}, {"title": "Enies Lobby"}]}, "continue": {"apcontinue": "Foo"}}
    )
    assert titles == ["Spandam", "Enies Lobby"] and cont == "Foo"
    t2, c2 = gv.parse_allpages({"query": {"allpages": [{"title": "A"}]}})
    assert t2 == ["A"] and c2 is None


# --- T7: LLM reply parsing ---------------------------------------------------


def test_parse_adjudication_clean_json():
    d = gv.parse_adjudication_checked('{"canonical": "Spandam", "confidence": "high", "dub_note": ""}')[0]
    assert d["canonical"] == "Spandam" and d["confidence"] == "high"


def test_parse_adjudication_json_with_prose():
    d = gv.parse_adjudication_checked('Sure!\n{"canonical":"Water 7","confidence":"high","dub_note":"numeral"}\nDone')[0]
    assert d["canonical"] == "Water 7" and d["dub_note"] == "numeral"


def test_parse_adjudication_garbage_is_none():
    assert gv.parse_adjudication_checked("no json here")[0]["confidence"] == "none"


def test_parse_adjudication_bad_confidence_defaults_low():
    d = gv.parse_adjudication_checked('{"canonical":"X","confidence":"pretty sure"}')[0]
    assert d["confidence"] == "low"


# --- V2 C2: verify() parallelizes adjudicate() with ThreadPoolExecutor -----------------


def test_verify_adjudicates_terms_concurrently(monkeypatch, tmp_path):
    """4 pending terms with VERIFY_WORKERS=4 (default) must all be IN FLIGHT
    simultaneously -- a threading.Barrier(4) only releases once all 4 callers have
    reached it, which is impossible under the old serial dict-comprehension."""
    gloss_path = tmp_path / "g.json"
    gloss_path.write_text(json.dumps(gl(names=["A", "B", "C", "D"])))
    monkeypatch.setattr(gv, "resolve_wiki", lambda show, override=None: "https://x.fandom.com/api.php")
    monkeypatch.setattr(gv, "fetch_titles", lambda api, show: ["A", "B", "C", "D"])
    monkeypatch.setattr(gv, "candidates", lambda term, titles, k=gv.TOPK: [term])

    barrier = threading.Barrier(4, timeout=5)
    seen = []
    lock = threading.Lock()

    def fake_adjudicate(term, cands, show):
        barrier.wait()  # deadlocks (-> BrokenBarrierError) unless all 4 run concurrently
        with lock:
            seen.append(term)
        return {"canonical": term, "confidence": "low", "dub_note": ""}

    monkeypatch.setattr(gv, "adjudicate", fake_adjudicate)
    rep = gv.verify(str(gloss_path))
    assert rep["checked"] == 4
    assert set(seen) == {"A", "B", "C", "D"}


def test_verify_preserves_term_result_pairing_despite_completion_order(monkeypatch, tmp_path):
    """Results must map back to the TERM that produced them, not the order threads
    happen to finish in. One term's adjudicate() call sleeps (finishes last); the
    resulting glossary edit must still land on the correct original name."""
    gloss_path = tmp_path / "g.json"
    gloss_path.write_text(json.dumps(gl(names=["Spandom", "Ruffy"])))
    monkeypatch.setattr(gv, "resolve_wiki", lambda show, override=None: "https://x.fandom.com/api.php")
    monkeypatch.setattr(gv, "fetch_titles", lambda api, show: ["Spandam", "Luffy"])
    canon = {"Spandom": "Spandam", "Ruffy": "Luffy"}
    monkeypatch.setattr(gv, "candidates", lambda term, titles, k=gv.TOPK: [canon[term]])

    def fake_adjudicate(term, cands, show):
        if term == "Spandom":  # submitted first, finishes LAST
            time.sleep(0.05)
        return {"canonical": cands[0], "confidence": "high", "dub_note": ""}

    monkeypatch.setattr(gv, "adjudicate", fake_adjudicate)
    rep = gv.verify(str(gloss_path))
    # Both are RESPELLINGS, so both escalate rather than apply -- and that tests the
    # pairing harder than the old assertion did: a swapped result would put Luffy under
    # Spandom, which the canonical check below catches directly.
    assert rep["applied"] == 0 and rep["escalated"] == 2
    new = json.load(open(gloss_path))
    assert "Spandom" in new["names"] and "Ruffy" in new["names"]
    assert new["flagged"]["Spandom"]["canonical"] == "Spandam"
    assert new["flagged"]["Ruffy"]["canonical"] == "Luffy"


def test_arc_categories_are_discovered_by_search(monkeypatch):
    """[S-2] Arc category naming is NOT uniform: measured 2026-08-26, `Category:Dressrosa
    Arc` does not exist, while `Dressrosa Residents`, `Dressrosa Locations` and `Dressrosa
    Saga Antagonists` do. So the categories are discovered by search, never guessed."""
    calls = []

    def fake(url):
        calls.append(url)
        return {
            "query": {
                "search": [
                    {"title": "Category:Dressrosa Residents"},
                    {"title": "Category:Dressrosa Locations"},
                    {"title": "Category:Non-Canon Dressrosa Residents"},
                ]
            }
        }

    monkeypatch.setattr(gv, "_http_json", fake)
    cats = gv.arc_categories_checked("https://x/api.php", "Dressrosa")[0]
    assert "Category:Dressrosa Residents" in cats
    assert "Category:Dressrosa Locations" in cats
    # non-canon material must not become canonical spellings
    assert not any("Non-Canon" in c for c in cats)
    assert "srnamespace=14" in calls[0]


def test_arc_titles_unions_the_categories_and_follows_continuation(monkeypatch):
    """Members come back paged. A truncated union would silently under-tag an arc."""
    pages = {
        "one": {"query": {"categorymembers": [{"title": "Rebecca"}, {"title": "Kyros"}]}, "continue": {"cmcontinue": "MORE"}},
        "two": {"query": {"categorymembers": [{"title": "Pica"}]}},
    }
    seen = []

    def fake(url):
        seen.append(url)
        return pages["two"] if "MORE" in url else pages["one"]

    monkeypatch.setattr(gv, "_http_json", fake)
    monkeypatch.setattr(gv, "arc_categories_checked", lambda a, b: (["Category:Dressrosa Residents"], True))
    titles = gv.fetch_arc_titles_checked("https://x/api.php", "Dressrosa")[0]
    assert titles == {"Kyros", "Pica", "Rebecca"}


def test_arc_titles_is_empty_when_discovery_finds_nothing(monkeypatch):
    """[S-7] A season.nfo title that is not an arc -- `Gaimon` is a character -- must yield
    NOTHING rather than some other page's cast. Emptiness is the fallback trigger."""
    monkeypatch.setattr(gv, "arc_categories_checked", lambda a, b: ([], True))
    assert gv.fetch_arc_titles_checked("https://x/api.php", "Gaimon")[0] == set()


def test_arc_titles_survives_an_unreachable_wiki(monkeypatch):
    """The wiki must never stall or fail a sweep."""

    def boom(url):
        raise OSError("network down")

    monkeypatch.setattr(gv, "_http_json", boom)
    assert gv.fetch_arc_titles_checked("https://x/api.php", "Dressrosa")[0] == set()


def test_arc_categories_exclude_episode_and_chapter_listings(monkeypatch):
    """Measured against the live wiki 2026-08-26: searching `Dressrosa` in namespace 14
    returns `Dressrosa Arc Episodes` and `Dressrosa Arc Chapters` alongside the cast
    categories. Those hold episode and chapter PAGES, not names -- including them took the
    union from 96 to 294 entries of mostly `Episode 629`-shaped noise."""
    monkeypatch.setattr(
        gv,
        "_http_json",
        lambda url: {
            "query": {
                "search": [
                    {"title": "Category:Dressrosa Residents"},
                    {"title": "Category:Dressrosa Arc Episodes"},
                    {"title": "Category:Dressrosa Arc Chapters"},
                    {"title": "Category:Dressrosa Saga Antagonists"},
                ]
            }
        },
    )
    cats = gv.arc_categories_checked("https://x/api.php", "Dressrosa")[0]
    assert "Category:Dressrosa Residents" in cats
    assert "Category:Dressrosa Saga Antagonists" in cats
    assert not any("Episodes" in c or "Chapters" in c for c in cats)


def test_plot_section_links_extracts_only_the_plot_section():
    wt = (
        "{{Infobox|junk=[[Navbox Junk]]}}\n"
        "== Plot ==\n"
        "[[Kirito]] and [[Asuna]] fight. <ref>[[Reference Junk]]</ref>\n"
        "== Trivia ==\n"
        "[[Should Not Appear]] is mentioned here.\n"
    )
    links = gv.plot_section_links(wt)
    assert {"Kirito", "Asuna"} <= links
    assert "Should Not Appear" not in links
    assert "Reference Junk" not in links
    assert "Navbox Junk" not in links


def test_plot_section_links_filters_file_and_image_links():
    wt = "== Plot ==\n[[Kirito]] draws [[File:Sword.png]] and [[Image:Map.png]].\n"
    links = gv.plot_section_links(wt)
    assert links == {"Kirito"}


def test_plot_section_links_is_empty_with_no_plot_heading():
    assert gv.plot_section_links("No headings here, just [[Kirito]].") == set()


def test_plot_section_links_is_case_insensitive_on_the_heading():
    wt = "==PLOT==\n[[Kirito]] appears.\n"
    assert gv.plot_section_links(wt) == {"Kirito"}


def test_plot_section_links_matches_short_summary_heading():
    # One Piece Fandom's episode pages use "Short Summary", not "Plot" -- discovered
    # 2026-09-01 testing per-episode-acquire against its own primary target show, where
    # a Plot-only regex left admission scoping permanently inert.
    wt = "==Short Summary==\n[[Monkey D. Luffy|Luffy]] fights [[Doflamingo]].\n==Long Summary==\n{{Empty section}}\n"
    assert gv.plot_section_links(wt) == {"Monkey D. Luffy", "Doflamingo"}


def test_plot_section_links_skips_an_empty_long_summary_section():
    wt = "==Short Summary==\n[[Zoro]] trains.\n==Long Summary==\n{{Empty section}}\n"
    links = gv.plot_section_links(wt)
    assert links == {"Zoro"}


def test_plot_section_links_matches_plot_details_heading():
    # Jujutsu Kaisen's wiki: "Plot Details", not bare "Plot" -- a naive substring/prefix
    # match on "Plot" alone must not treat this as a false match for a bare "Plot" heading
    # while still recognising the distinct "Plot Details" heading in its own right.
    wt = "==Summary==\n[[Yuji Itadori]] enrolls.\n==Plot Details==\n[[Satoru Gojo]] appears.\n"
    assert gv.plot_section_links(wt) == {"Yuji Itadori", "Satoru Gojo"}


def test_plot_section_links_matches_synopsis_and_summary_with_no_plot_heading():
    # Spy x Family's wiki has neither "Plot" nor "Plot Details" -- only "Synopsis" and
    # "Summary", both populated on the same page.
    wt = "==Synopsis==\n[[Loid Forger]] adopts [[Anya Forger]].\n==Summary==\n[[Yor Forger]] is a spy.\n"
    assert gv.plot_section_links(wt) == {"Loid Forger", "Anya Forger", "Yor Forger"}


def test_plot_section_links_matches_summary_only_heading():
    # My Hero Academia's wiki has only "Summary" -- no "Plot", no "Synopsis".
    wt = "==Summary==\n[[Izuku Midoriya]] meets [[All Might]].\n"
    assert gv.plot_section_links(wt) == {"Izuku Midoriya", "All Might"}


def test_plot_section_links_unions_multiple_populated_sections_on_the_same_page():
    # Cowboy Bebop's wiki populates BOTH "Plot" and "Synopsis" on the same episode page --
    # both are real content, neither should be dropped in favour of the other.
    wt = "==Synopsis==\n[[Spike Spiegel]] hunts a bounty.\n==Plot==\n[[Jet Black]] pilots the [[Bebop]].\n"
    assert gv.plot_section_links(wt) == {"Spike Spiegel", "Jet Black", "Bebop"}


def test_arc_page_links_supply_the_names_categories_miss(monkeypatch):
    """Categories alone are not sufficient and this is measured, not theoretical: neither
    `Rebecca` nor `Kyros` -- the arc's two most-mentioned characters -- appears in ANY
    `Dressrosa *` category. Rebecca is filed under `Riku Family` and `Former Princesses`.
    The arc PAGE's prose links carry them, so they are the primary source and categories
    are the supplement."""
    wikitext = (
        "{{Infobox|junk=[[Navbox Junk]]}}\n"
        "The [[Straw Hat Pirates]] arrive. [[Rebecca]] fights, and [[Kyros]] watches.\n"
        "<ref>[[Reference Junk]]</ref>\n"
    )
    monkeypatch.setattr(gv, "_http_json", lambda url: {"parse": {"wikitext": {"*": wikitext}}})
    names = gv.arc_page_links_checked("https://x/api.php", "Dressrosa")[0]
    assert {"Rebecca", "Kyros", "Straw Hat Pirates"} <= names
    # templates and refs are stripped: navbox pollution made prop=links unusable
    assert "Navbox Junk" not in names
    assert "Reference Junk" not in names


def test_arc_page_links_is_empty_when_the_page_is_missing(monkeypatch):
    def boom(url):
        raise OSError("no such page")

    monkeypatch.setattr(gv, "_http_json", boom)
    assert gv.arc_page_links_checked("https://x/api.php", "Nonesuch")[0] == set()


def test_resolve_redirects_follows_an_input_redirect_to_its_target(monkeypatch):
    def fake(url):
        return {
            "query": {
                "redirects": [{"from": "Kirito", "to": "Kirigaya Kazuto"}],
                "pages": {"1": {"title": "Kirigaya Kazuto", "redirects": []}},
            }
        }

    monkeypatch.setattr(gv, "_http_json", fake)
    out = gv.resolve_redirects("https://x/api.php", {"Kirito"})
    assert "Kirigaya Kazuto" in out


def test_resolve_redirects_pulls_in_incoming_redirects_of_a_direct_link(monkeypatch):
    def fake(url):
        return {
            "query": {
                "pages": {
                    "1": {
                        "title": "Kirigaya Kazuto",
                        "redirects": [{"title": "Kirito"}],
                    }
                }
            }
        }

    monkeypatch.setattr(gv, "_http_json", fake)
    out = gv.resolve_redirects("https://x/api.php", {"Kirigaya Kazuto"})
    assert {"Kirigaya Kazuto", "Kirito"} <= out


def test_resolve_redirects_fails_open_to_the_input_set(monkeypatch):
    def boom(url):
        raise OSError("network down")

    monkeypatch.setattr(gv, "_http_json", boom)
    assert gv.resolve_redirects("https://x/api.php", {"Kirito", "Asuna"}) == {"Kirito", "Asuna"}


def test_resolve_redirects_chunks_over_fifty_titles(monkeypatch):
    calls = []

    def fake(url):
        calls.append(url)
        return {"query": {"pages": {}}}

    monkeypatch.setattr(gv, "_http_json", fake)
    gv.resolve_redirects("https://x/api.php", {f"T{i}" for i in range(120)})
    assert len(calls) == 3  # ceil(120 / 50)


def test_fetch_episode_titles_caches_a_positive_result(monkeypatch, tmp_path):
    monkeypatch.setattr(gv, "CACHE_DIR", str(tmp_path))
    calls = []

    def fake(url):
        calls.append(url)
        return {"parse": {"wikitext": {"*": "== Plot ==\n[[Kirito]]\n"}}}

    monkeypatch.setattr(gv, "_http_json", fake)
    first = gv.fetch_episode_titles("https://x/api.php", "SAO", "Episode 05")
    second = gv.fetch_episode_titles("https://x/api.php", "SAO", "Episode 05")
    assert first == second == ["Kirito"]
    # 2 calls for the first fetch (wikitext + resolve_redirects' own call),
    # 0 more for the second -- the cache hit skips both, not just one.
    assert len(calls) == 2


def test_fetch_episode_titles_does_not_cache_a_negative_result(monkeypatch, tmp_path):
    monkeypatch.setattr(gv, "CACHE_DIR", str(tmp_path))
    calls = []

    def fake(url):
        calls.append(url)
        return {"parse": {"wikitext": {"*": "no plot section here"}}}

    monkeypatch.setattr(gv, "_http_json", fake)
    gv.fetch_episode_titles("https://x/api.php", "SAO", "Episode 99")
    gv.fetch_episode_titles("https://x/api.php", "SAO", "Episode 99")
    assert len(calls) == 2  # retried, not cached-empty


def test_fetch_episode_titles_expires_past_the_ttl(monkeypatch, tmp_path):
    monkeypatch.setattr(gv, "CACHE_DIR", str(tmp_path))
    monkeypatch.setattr(gv, "WIKI_TTL", 0)  # expire immediately
    calls = []

    def fake(url):
        calls.append(url)
        return {"parse": {"wikitext": {"*": "== Plot ==\n[[Kirito]]\n"}}}

    monkeypatch.setattr(gv, "_http_json", fake)
    gv.fetch_episode_titles("https://x/api.php", "SAO", "Episode 05")
    gv.fetch_episode_titles("https://x/api.php", "SAO", "Episode 05")
    # 2 calls per genuine fetch (wikitext + resolve_redirects); TTL=0 means
    # neither fetch is a cache hit, so both pay the full cost.
    assert len(calls) == 4


def test_episode_page_titles_splits_resolved_and_failed(monkeypatch, tmp_path):
    monkeypatch.setattr(gv, "CACHE_DIR", str(tmp_path))

    def fake(url):
        if "Episode+629" in url or "Episode%20629" in url:
            return {"parse": {"wikitext": {"*": "no plot section"}}}
        return {"parse": {"wikitext": {"*": "== Plot ==\n[[Rebecca]]\n"}}}

    monkeypatch.setattr(gv, "_http_json", fake)
    union, resolved, failed = gv.episode_page_titles("https://x/api.php", "One Pace", ["Episode 628", "Episode 629"])
    assert union == {"Rebecca"}
    assert resolved == ["Episode 628"]
    assert failed == ["Episode 629"]


def test_resolve_redirects_parses_a_real_captured_mediawiki_response(monkeypatch):
    """Not a synthetic mock: tests/fixtures/mediawiki_redirects_sample.json is a live
    response captured 2026-09-01 from swordartonline.fandom.com for the Kirito/
    Kirigaya Kazuto pair (Luna review F5 -- a hand-tailored mock can pass while the
    real API returns a different field combination)."""
    fixture = json.load(open("tests/fixtures/mediawiki_redirects_sample.json"))
    monkeypatch.setattr(gv, "_http_json", lambda url: fixture)
    out = gv.resolve_redirects("https://swordartonline.fandom.com/api.php", {"Kirito"})
    assert {"Kirigaya Kazuto", "Kirito", "Kazuto", "Black Swordsman"} <= out


def test_a_character_named_season_resolves_to_nothing(monkeypatch):
    """[S-7], measured: `Gaimon` is a One Pace season.nfo title AND a character page. An
    earlier cut fell back to the bare title when `<arc> Arc` was missing, resolved the
    character page, and harvested 48 entities from it -- a wrong-but-resolved page passing
    as a cast. Only `<arc> Arc` counts; anything else is no resolution."""
    seen = []

    def fake(url):
        seen.append(url)
        if "Gaimon%20Arc" in url or "Gaimon+Arc" in url:
            raise OSError("no such page")
        raise AssertionError("must not fall back to the bare title")

    monkeypatch.setattr(gv, "_http_json", fake)
    assert gv.arc_page_links_checked("https://x/api.php", "Gaimon")[0] == set()
    assert len(seen) == 1


# --- P22: any public https MediaWiki api.php is a wiki --------------------------------


def test_normalize_api_keeps_an_explicit_api_path():
    """A plain MediaWiki may serve the api under a path (Wikipedia/Bulbapedia: /w/api.php). Collapsing that to the
    host root would turn a valid explicit wiki into a 404."""
    assert gv.normalize_api("https://en.wikipedia.org/w/api.php") == "https://en.wikipedia.org/w/api.php"
    assert gv.normalize_api("https://bulbapedia.bulbagarden.net/w/api.php") == "https://bulbapedia.bulbagarden.net/w/api.php"
    assert gv.normalize_api("https://en.wikipedia.org/wiki/Frieren") == "https://en.wikipedia.org/api.php"
    assert gv.normalize_api("https://en.wikipedia.org/wiki/Frieren#Cast") == "https://en.wikipedia.org/api.php"


def test_wiki_probing_stays_fandom_only():
    """The DEFAULT suggestion is unchanged: probing still builds fandom.com candidates, never a generic host."""
    cands = gv.wiki_candidates("Frieren Beyond Journey's End (2023) {tvdbidid-424536}")
    assert cands and all(c.startswith("https://") and c.endswith(".fandom.com/api.php") for c in cands)


def test_explicit_wiki_hosts_follow_the_allowlist_with_star_opt_in(monkeypatch):
    import wiki_scope

    ok, _ = wiki_scope._validate_wiki_url("https://bulbapedia.bulbagarden.net/w/api.php")
    assert ok
    assert not wiki_scope._validate_wiki_url("https://en.wikipedia.org/w/api.php")[0]
    monkeypatch.setenv("WIKI_HOST_ALLOW", "*")
    ok, _ = wiki_scope._validate_wiki_url("https://en.wikipedia.org/w/api.php")
    assert ok


def test_a_wiki_page_url_and_userinfo_are_not_valid_wikis():
    import wiki_scope

    ok, why = wiki_scope._validate_wiki_url("https://en.wikipedia.org/wiki/Frieren")
    assert not ok and "api.php" in why
    ok, why = wiki_scope._validate_wiki_url("https://user:pass@en.wikipedia.org/w/api.php")
    assert not ok and "credentials" in why


# --- API errors never verify -----------------------------------------------------------


def test_redirect_targets_treats_an_api_error_as_incomplete(monkeypatch):
    """A MediaWiki API error arrives as HTTP 200 with an `error` object and no `query`: that chunk did not come
    back, whatever an empty redirect list would have meant."""
    monkeypatch.setattr(gv, "_http_json", lambda url: {"error": {"code": "ratelimited", "info": "slow down"}})
    targets, complete = gv.redirect_targets("https://x/api.php", {"Kirito"})
    assert targets == {} and complete is False


def test_a_timeout_in_the_redirect_query_is_incomplete_not_empty(monkeypatch):
    def boom(url):
        raise OSError("network down")

    monkeypatch.setattr(gv, "_http_json", boom)
    targets, complete = gv.redirect_targets("https://x/api.php", {"Kirito"})
    assert targets == {} and complete is False


def test_resolve_redirects_with_an_api_error_keeps_the_input_set(monkeypatch):
    """Fails open: an error never drops a title and never resolves one."""
    monkeypatch.setattr(gv, "_http_json", lambda url: {"error": {"code": "ratelimited"}})
    assert gv.resolve_redirects("https://x/api.php", {"Kirito", "Asuna"}) == {"Kirito", "Asuna"}


def test_fetch_titles_with_an_api_error_returns_no_titles_and_writes_no_cache(tmp_path, monkeypatch):
    """An error reply verifies nothing: no titles, and nothing cached for a later run to trust."""
    monkeypatch.setattr(gv, "CACHE_DIR", str(tmp_path / "wiki_cache"))
    monkeypatch.setattr(gv, "_http_json", lambda url: {"error": {"code": "maxlag"}})
    assert gv.fetch_titles("https://x/api.php", "Show") == []
    assert list((tmp_path / "wiki_cache").glob("*")) == []


# --- round 2: SSRF guard (resolve/vet/pin), allowlist, port/IP, partial pagination ---


class _JsonResp(io.BytesIO):
    def __init__(self, url, body=b'{"query": {}}'):
        super().__init__(body)
        self._url = url

    def geturl(self):
        return self._url

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


@pytest.mark.parametrize(
    "addr",
    [
        "10.0.0.5",
        "172.16.0.1",
        "192.168.1.1",
        "127.0.0.1",
        "169.254.169.254",
        "100.64.0.1",
        "224.0.0.1",
        "0.0.0.0",
        "::1",
        "fe80::1",
        "fc00::1",
        "::ffff:127.0.0.1",
        "::ffff:10.0.0.5",
    ],
)
def test_wildcard_mode_rejects_any_non_public_resolved_address(monkeypatch, addr):
    monkeypatch.setenv("WIKI_HOST_ALLOW", "*")
    monkeypatch.setattr(gv, "_resolve_host", lambda host, port=443: [addr])
    monkeypatch.setattr(gv, "_urlopen", lambda *a, **k: pytest.fail("no request may be made"))
    with pytest.raises(ValueError):
        gv._http_json("https://wiki.example.org/api.php")


def test_wildcard_mode_rejects_mixed_public_and_private_answers(monkeypatch):
    monkeypatch.setenv("WIKI_HOST_ALLOW", "*")
    monkeypatch.setattr(gv, "_resolve_host", lambda host, port=443: ["93.184.216.34", "10.0.0.5"])
    monkeypatch.setattr(gv, "_urlopen", lambda *a, **k: pytest.fail("no request may be made"))
    with pytest.raises(ValueError):
        gv._http_json("https://wiki.example.org/api.php")


def test_wildcard_mode_accepts_public_answers_and_pins_the_vetted_ip(monkeypatch):
    monkeypatch.setenv("WIKI_HOST_ALLOW", "*")
    monkeypatch.setattr(gv, "_resolve_host", lambda host, port=443: ["93.184.216.34"])
    seen = {}

    def fake_urlopen(req, timeout=None):
        seen["req"] = req
        return _JsonResp(req.full_url)

    monkeypatch.setattr(gv, "_urlopen", fake_urlopen)
    assert gv._http_json("https://wiki.example.org/api.php") == {"query": {}}
    assert seen["req"]._wiki_vetted_ip == "93.184.216.34"


def test_a_rebinding_resolver_still_connects_to_the_first_vetted_ip(monkeypatch):
    monkeypatch.setenv("WIKI_HOST_ALLOW", "*")
    answers = iter([["93.184.216.34"], ["127.0.0.1"]])
    calls = []

    def resolve(host, port=443):
        calls.append(host)
        return next(answers)

    monkeypatch.setattr(gv, "_resolve_host", resolve)
    vetted = gv._vet_host("wiki.example.org")
    assert vetted == "93.184.216.34" and len(calls) == 1

    seen = {}

    class FakeSock:
        def close(self):
            pass

    def fake_create_connection(addr, timeout=None, source_address=None):
        seen["addr"] = addr
        return FakeSock()

    class FakeCtx:
        verify_mode = ssl.CERT_REQUIRED
        check_hostname = True

        def wrap_socket(self, sock, server_hostname=None):
            seen["sni"] = server_hostname
            return sock

    monkeypatch.setattr(gv.socket, "create_connection", fake_create_connection)
    conn = gv._PinnedHTTPSConnection("wiki.example.org", pinned_ip=vetted, context=FakeCtx())
    conn.connect()
    assert seen["addr"] == ("93.184.216.34", 443)
    assert seen["sni"] == "wiki.example.org"
    assert conn.host == "wiki.example.org"  # Host header stays the hostname
    assert len(calls) == 1  # the connection never re-resolves


def test_redirect_to_a_private_host_is_refused_in_wildcard_mode(monkeypatch):
    monkeypatch.setenv("WIKI_HOST_ALLOW", "*")
    monkeypatch.setattr(gv, "_resolve_host", lambda host, port=443: ["93.184.216.34"] if host == "good.example" else ["10.0.0.5"])
    req = urllib.request.Request("https://good.example/api.php")
    with pytest.raises(ValueError):
        gv._GuardedRedirect().redirect_request(req, io.BytesIO(), 302, "Found", {}, "https://evil.example/api.php")


def test_redirect_to_a_host_outside_the_allowlist_is_refused(monkeypatch):
    monkeypatch.delenv("WIKI_HOST_ALLOW", raising=False)
    req = urllib.request.Request("https://x.fandom.com/api.php")
    with pytest.raises(ValueError):
        gv._GuardedRedirect().redirect_request(req, io.BytesIO(), 302, "Found", {}, "https://evil.example/api.php")
    monkeypatch.setenv("WIKI_HOST_ALLOW", "other.example")
    assert (
        gv._GuardedRedirect().redirect_request(req, io.BytesIO(), 302, "Found", {}, "https://other.example/api.php") is not None
    )


@pytest.mark.parametrize(
    "url",
    [
        "https://1.1.1.1/api.php",
        "https://[2606:4700::1111]/w/api.php",
        "https://x.fandom.com:8443/api.php",
        "https://custom.wiki.org/api.php",
    ],
)
def test_the_fetch_guard_refuses_ip_literals_bad_ports_and_unlisted_hosts(url):
    assert gv._wiki_fetch_problem(url, ("https",))


@pytest.mark.parametrize(
    "second",
    [
        OSError("timeout on page 2"),
        {"error": {"code": "maxlag"}},
        {},
        {"query": "not-an-object"},
        {"query": {"allpages": "not-a-list"}},
        {"query": {"allpages": [{"missing": "title"}]}},
    ],
)
def test_fetch_titles_partial_pagination_returns_nothing_and_caches_nothing(tmp_path, monkeypatch, second):
    monkeypatch.setattr(gv, "CACHE_DIR", str(tmp_path / "wiki_cache"))
    calls = []

    def fake(url):
        calls.append(url)
        if len(calls) == 1:
            return {"query": {"allpages": [{"title": "Page1"}]}, "continue": {"apcontinue": "next"}}
        if isinstance(second, Exception):
            raise second
        return second

    monkeypatch.setattr(gv, "_http_json", fake)
    assert gv.fetch_titles("https://x/api.php", "Show") == []
    assert len(calls) == 2
    assert list((tmp_path / "wiki_cache").glob("*")) == []


def test_verify_does_not_adjudicate_against_partial_allpages(tmp_path, monkeypatch):
    path = tmp_path / "g.json"
    path.write_text(json.dumps({"show": "Show", "names": ["Zoro"], "wiki": "https://x.fandom.com/api.php"}))
    monkeypatch.setattr(gv, "CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setattr(gv, "backend_problem", lambda *a, **k: "")
    monkeypatch.setattr(gv, "resolve_wiki", lambda *a, **k: "https://x.fandom.com/api.php")
    monkeypatch.setattr(gv, "adjudicate", lambda *a, **k: pytest.fail("must not adjudicate on partial titles"))
    pages = [
        {"query": {"allpages": [{"title": "Page1"}]}, "continue": {"apcontinue": "next"}},
        OSError("page 2 timed out"),
    ]

    def fake(url):
        nxt = pages.pop(0)
        if isinstance(nxt, Exception):
            raise nxt
        return nxt

    monkeypatch.setattr(gv, "_http_json", fake)
    rep = gv._verify(str(path))
    assert rep.get("note") == "no titles fetched"
    assert json.loads(path.read_text())["names"] == ["Zoro"]


def test_changelog_scopes_the_page_url_refusal_claim():
    changelog = open(os.path.join(os.path.dirname(__file__), "..", "CHANGELOG.md"), encoding="utf-8").read()
    line = next(ln for ln in changelog.splitlines() if "glossary_audit.py" in ln and "SaxxyToo" in ln)
    assert "wiki_scope" in line and "normalized" in line and "page URLs stay refused" not in line


# --- round 3: opener-level pinning, proxy immunity, wildcard plain-HTTP refusal ---


class _FakeRawSocket:
    def __init__(self, record):
        self.record = record

    def close(self):
        pass


class _FakeSSLSocket:
    def __init__(self, record, response):
        self.record = record
        self._response = response

    def sendall(self, data):
        text = data.decode("latin1")
        self.record["request"] = text
        self.record["host"] = next(
            (line.split(":", 1)[1].strip() for line in text.splitlines() if line.lower().startswith("host:")), None
        )

    def makefile(self, mode, *args, **kwargs):
        return io.BytesIO(self._response)

    def close(self):
        pass


class _FakeSSLContext:
    verify_mode = ssl.CERT_REQUIRED
    check_hostname = True
    post_handshake_auth = None

    def __init__(self, responses):
        self._responses = responses

    def set_alpn_protocols(self, protocols):
        pass

    def wrap_socket(self, sock, server_hostname=None):
        sock.record["sni"] = server_hostname
        return _FakeSSLSocket(sock.record, self._responses[sock.record["index"]])


def _fake_https_disk(monkeypatch, responses):
    import ssl

    records = []
    mapping = {"wiki.example.org": ["93.184.216.34"], "other.example": ["93.184.216.35"]}
    monkeypatch.setattr(gv, "_resolve_host", lambda host, port=443: mapping[host])

    def create_connection(addr, timeout=None, source_address=None):
        rec = {"addr": addr, "index": len(records)}
        records.append(rec)
        return _FakeRawSocket(rec)

    monkeypatch.setattr(gv.socket, "create_connection", create_connection)
    monkeypatch.setattr(ssl, "_create_default_https_context", lambda: _FakeSSLContext(responses))
    return records


def _http_response(body=b'{"query": {"ok": 1}}'):
    return (
        f"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: {len(body)}\r\nConnection: close\r\n\r\n"
    ).encode() + body


def test_urlopen_pins_the_vetted_ip_sni_and_host_and_repins_on_redirect(monkeypatch):
    monkeypatch.setenv("WIKI_HOST_ALLOW", "*")
    monkeypatch.delenv("WIKI_ALLOW_HTTP", raising=False)
    redirect = b"HTTP/1.1 302 Found\r\nLocation: https://other.example/api.php\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"
    body = b'{"query": {"ok": 1}}'
    records = _fake_https_disk(monkeypatch, [redirect, _http_response(body)])
    req = urllib.request.Request("https://wiki.example.org/api.php")
    req._wiki_vetted_ip = gv._vet_host("wiki.example.org")
    with gv._urlopen(req, timeout=5) as resp:
        assert resp.read() == body
    assert [rec["addr"] for rec in records] == [("93.184.216.34", 443), ("93.184.216.35", 443)]
    assert [rec["sni"] for rec in records] == ["wiki.example.org", "other.example"]
    assert [rec["host"] for rec in records] == ["wiki.example.org", "other.example"]


def test_https_proxy_env_does_not_redirect_the_pinned_connection(monkeypatch):
    monkeypatch.setenv("WIKI_HOST_ALLOW", "*")
    monkeypatch.delenv("WIKI_ALLOW_HTTP", raising=False)
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:9")
    monkeypatch.setenv("https_proxy", "http://127.0.0.1:9")
    body = b'{"query": {"ok": 1}}'
    built = []
    real_build_opener = urllib.request.build_opener

    def capture(*args, **kwargs):
        opener = real_build_opener(*args, **kwargs)
        built.append(opener)
        return opener

    monkeypatch.setattr(gv.urllib.request, "build_opener", capture)
    records = _fake_https_disk(monkeypatch, [_http_response(body)])
    req = urllib.request.Request("https://wiki.example.org/api.php")
    req._wiki_vetted_ip = gv._vet_host("wiki.example.org")
    with gv._urlopen(req, timeout=5) as resp:
        assert resp.read() == body
    assert len(records) == 1
    assert records[0]["addr"] == ("93.184.216.34", 443)
    assert records[0]["sni"] == "wiki.example.org"
    assert records[0]["host"] == "wiki.example.org"
    assert built and not any(isinstance(h, urllib.request.ProxyHandler) and h.proxies for h in built[0].handlers), (
        "wildcard mode must not keep proxy env handlers"
    )


@pytest.mark.parametrize(
    "host_allow, url",
    [(None, "http://x.fandom.com/api.php"), ("wiki.example.com", "http://wiki.example.com/api.php")],
)
def test_default_and_allowlist_modes_keep_the_proxy_handler_and_use_the_proxy(monkeypatch, host_allow, url):
    import socket
    import threading

    if host_allow is None:
        monkeypatch.delenv("WIKI_HOST_ALLOW", raising=False)
    else:
        monkeypatch.setenv("WIKI_HOST_ALLOW", host_allow)
    for k in ("NO_PROXY", "no_proxy", "ALL_PROXY", "all_proxy"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("WIKI_ALLOW_HTTP", "1")
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen(1)
    proxy = f"http://127.0.0.1:{server.getsockname()[1]}"
    monkeypatch.setenv("HTTP_PROXY", proxy)
    monkeypatch.setenv("http_proxy", proxy)
    monkeypatch.setenv("HTTPS_PROXY", proxy)
    monkeypatch.setenv("https_proxy", proxy)
    seen = []
    done = threading.Event()

    def serve():
        try:
            conn, _ = server.accept()
            data = b""
            while b"\r\n\r\n" not in data:
                chunk = conn.recv(4096)
                if not chunk:
                    break
                data += chunk
            seen.append(data.decode("latin1"))
            body = b'{"query": {"ok": 1}}'
            head = (
                f"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: {len(body)}\r\nConnection: close\r\n\r\n"
            )
            conn.sendall(head.encode() + body)
            conn.close()
        finally:
            done.set()

    threading.Thread(target=serve, daemon=True).start()
    built = []
    real_build_opener = urllib.request.build_opener

    def capture(*args, **kwargs):
        opener = real_build_opener(*args, **kwargs)
        built.append(opener)
        return opener

    monkeypatch.setattr(gv.urllib.request, "build_opener", capture)
    try:
        req = urllib.request.Request(url)
        with gv._urlopen(req, timeout=5) as resp:
            assert json.loads(resp.read()) == {"query": {"ok": 1}}
        assert done.wait(5)
    finally:
        server.close()
    assert seen and seen[0].startswith(f"GET {url} ")
    assert built and any(isinstance(h, urllib.request.ProxyHandler) and h.proxies for h in built[0].handlers)


def test_plain_http_is_refused_in_wildcard_mode_even_with_the_test_switch(monkeypatch):
    monkeypatch.setenv("WIKI_ALLOW_HTTP", "1")
    monkeypatch.setenv("WIKI_HOST_ALLOW", "*")
    monkeypatch.setattr(gv, "_resolve_host", lambda host, port=443: ["93.184.216.34"])
    monkeypatch.setattr(gv, "_urlopen", lambda *a, **k: pytest.fail("plain http must not be fetched in wildcard mode"))
    with pytest.raises(ValueError, match="plain http"):
        gv._http_json("http://wiki.example.org/api.php")


def test_plain_http_redirect_is_refused_in_wildcard_mode(monkeypatch):
    monkeypatch.setenv("WIKI_ALLOW_HTTP", "1")
    monkeypatch.setenv("WIKI_HOST_ALLOW", "*")
    monkeypatch.setattr(gv, "_resolve_host", lambda host, port=443: ["93.184.216.34"])
    req = urllib.request.Request("https://wiki.example.org/api.php")
    with pytest.raises(ValueError, match="plain http"):
        gv._GuardedRedirect().redirect_request(req, io.BytesIO(), 302, "Found", {}, "http://other.example/api.php")
