"""Verify safety: unavailable answers stay pending, only normalised wiki candidates auto-write, aliases stay uncached."""

import json
import time
import urllib.parse

import pytest

import glossary_verify as gv

API = "https://invented.fandom.com/api.php"


def _gloss(**extra):
    base = {"show": "Invented Show", "wiki": API, "names": [], "phrases": [], "hard_fixes": {}, "initial_prompt": "keep"}
    base.update(extra)
    return base


def _offline(monkeypatch, tmp_path):
    monkeypatch.setattr(gv, "CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setattr(gv, "VERIFY_BACKEND", "llamacpp")
    monkeypatch.setattr(gv, "BACKEND_PROBLEM", "")
    monkeypatch.setattr(gv, "backend_problem", lambda backend=None: "")
    monkeypatch.setattr(gv, "resolve_wiki", lambda show, override=None: API)


# ---- #383: a dead model leaves terms pending -------------------------------


@pytest.mark.parametrize("dead_reply", ["", "I could not answer that."])
def test_a_dead_model_leaves_terms_pending_and_is_retried(tmp_path, monkeypatch, dead_reply):
    _offline(monkeypatch, tmp_path)
    monkeypatch.setattr(gv, "fetch_titles", lambda api, show: ["Krelton", "Zorvax"])
    monkeypatch.setattr(gv, "VERIFY_WORKERS", 1)
    monkeypatch.setattr(gv, "llm_chat", lambda *a, **k: dead_reply)
    path = tmp_path / "Invented Show.json"
    before = _gloss(names=["Krelton", "Zorvax"])
    path.write_text(json.dumps(before))

    rep = gv.verify(str(path))
    assert rep["checked"] == 0 and rep["pending"] == 2
    assert json.loads(path.read_text()) == before

    def working(prompt, **kw):
        term = prompt.split('Term as transcribed/mined: "')[1].split('"')[0]
        return json.dumps({"canonical": term, "confidence": "high", "dub_note": ""})

    monkeypatch.setattr(gv, "llm_chat", working)
    again = gv.verify(str(path))
    assert again["checked"] == 2 and again.get("pending", 0) == 0
    assert set(json.loads(path.read_text())["verified"]) == {"Krelton", "Zorvax"}


def test_one_unavailable_answer_among_good_ones_only_keeps_that_term_pending(tmp_path, monkeypatch):
    _offline(monkeypatch, tmp_path)
    monkeypatch.setattr(gv, "fetch_titles", lambda api, show: ["Krelton", "Zorvax"])
    monkeypatch.setattr(gv, "VERIFY_WORKERS", 1)
    monkeypatch.setattr(gv, "candidates", lambda term, titles, *a, **k: [term])

    def half_dead(prompt, **kw):
        term = prompt.split('Term as transcribed/mined: "')[1].split('"')[0]
        if term == "Zorvax":
            return ""
        return json.dumps({"canonical": term, "confidence": "high", "dub_note": ""})

    monkeypatch.setattr(gv, "llm_chat", half_dead)
    path = tmp_path / "Invented Show.json"
    path.write_text(json.dumps(_gloss(names=["Krelton", "Zorvax"])))

    rep = gv.verify(str(path))
    saved = json.loads(path.read_text())
    assert rep["checked"] == 1 and rep["pending"] == 1
    assert saved["verified"] == ["Krelton"] and "Zorvax" not in saved["verified"]


# ---- #384: only a normalised wiki candidate is auto-written ----------------


def test_apply_refuses_to_write_an_invented_canonical():
    out = gv.apply_results(
        _gloss(names=["Zorvax"]),
        {"Zorvax": {"canonical": "Zorvax the Totally Invented Pirate King", "confidence": "high"}},
        candidates={"Zorvax": ["Zorvax"]},
    )
    assert "Zorvax the Totally Invented Pirate King" not in out["names"] + out["phrases"]
    assert out["flagged"]["Zorvax"] == {
        "reason": "not-a-wiki-candidate",
        "canonical": "Zorvax the Totally Invented Pirate King",
    }


def test_apply_writes_the_normalised_candidate_without_a_raw_disambiguator():
    out = gv.apply_results(
        _gloss(names=["Zorvax"]),
        {"Zorvax": {"canonical": "Zorvax the Bold (anime)", "confidence": "high"}},
        candidates={"Zorvax": ["Zorvax the Bold (anime)"]},
    )
    assert out["phrases"] == ["Zorvax the Bold"]
    assert "Zorvax the Bold (anime)" not in out["names"] + out["phrases"] and "flagged" not in out


def test_apply_does_not_add_a_disambiguator_that_normalises_to_the_term():
    out = gv.apply_results(
        _gloss(names=["Mistvax"]),
        {"Mistvax": {"canonical": "Mistvax (anime)", "confidence": "high"}},
        candidates={"Mistvax": ["Mistvax (anime)"]},
    )
    assert out["phrases"] == [] and out["verified"] == ["Mistvax"] and "flagged" not in out


def test_verify_flags_an_invented_canonical_instead_of_writing_it(tmp_path, monkeypatch):
    _offline(monkeypatch, tmp_path)
    monkeypatch.setattr(gv, "fetch_titles", lambda api, show: ["Zorvax"])
    monkeypatch.setattr(gv, "VERIFY_WORKERS", 1)
    monkeypatch.setattr(
        gv,
        "adjudicate",
        lambda term, cands, show: {
            "canonical": "Zorvax the Totally Invented Pirate King",
            "confidence": "high",
            "dub_note": "",
        },
    )
    path = tmp_path / "Invented Show.json"
    path.write_text(json.dumps(_gloss(names=["Zorvax"])))

    rep = gv.verify(str(path))
    saved = json.loads(path.read_text())
    assert rep["applied"] == 0 and rep["escalated"] == 1
    assert saved["phrases"] == [] and saved["flagged"]["Zorvax"]["reason"] == "not-a-wiki-candidate"


def test_verify_writes_a_disambiguated_candidate_normalised(tmp_path, monkeypatch):
    _offline(monkeypatch, tmp_path)
    monkeypatch.setattr(gv, "fetch_titles", lambda api, show: ["Zorvax the Bold (anime)"])
    monkeypatch.setattr(gv, "candidates", lambda term, titles, *a, **k: ["Zorvax the Bold (anime)"])
    monkeypatch.setattr(gv, "VERIFY_WORKERS", 1)
    monkeypatch.setattr(
        gv,
        "adjudicate",
        lambda term, cands, show: {"canonical": "Zorvax the Bold (anime)", "confidence": "high", "dub_note": ""},
    )
    path = tmp_path / "Invented Show.json"
    path.write_text(json.dumps(_gloss(names=["Zorvax"])))

    rep = gv.verify(str(path))
    saved = json.loads(path.read_text())
    assert rep["applied"] == 1
    assert saved["phrases"] == ["Zorvax the Bold"]
    assert "Zorvax the Bold (anime)" not in saved["names"] + saved["phrases"]


# ---- #396: an incomplete alias index is not cached -------------------------


def _wiki_fake(fail_aliases: bool):
    def fake(url):
        if "apfilterredir=redirects" in url:
            if fail_aliases:
                raise OSError("connection refused")
            return {"query": {"allpages": [{"title": "Old Krelton"}]}}
        if "list=allpages" in url:
            return {"query": {"allpages": [{"title": "Krelton"}, {"title": "Zorvax"}]}}
        if "redirects=1" in url and "prop=categories" not in url:
            return {"query": {"redirects": [{"from": "Old Krelton", "to": "Krelton"}]}}
        if "prop=categories" in url:
            return {"query": {"pages": {}}}
        raise AssertionError(url)

    return fake


def test_fetch_titles_does_not_cache_when_the_alias_index_fails(tmp_path, monkeypatch):
    monkeypatch.setattr(gv, "CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setattr(gv, "_http_json", _wiki_fake(fail_aliases=True))
    cache = tmp_path / "cache" / "Invented_Show.json"

    assert gv.fetch_titles(API, "Invented Show") == ["Krelton", "Zorvax"]
    assert not cache.exists()

    monkeypatch.setattr(gv, "_http_json", _wiki_fake(fail_aliases=False))
    assert gv.fetch_titles(API, "Invented Show") == ["Krelton", "Zorvax"]
    cached = json.loads(cache.read_text())
    assert cached["aliases"] == {"Old Krelton": "Krelton"}


def test_fetch_titles_does_not_cache_a_partial_alias_map(tmp_path, monkeypatch):
    redirects = [f"Old Krelton {i:02d}" for i in range(51)]

    def fake(url):
        if "apfilterredir=redirects" in url:
            return {"query": {"allpages": [{"title": t} for t in redirects]}}
        if "list=allpages" in url:
            return {"query": {"allpages": [{"title": "Krelton"}]}}
        if "redirects=1" in url and "prop=categories" not in url:
            decoded = urllib.parse.unquote(url)
            if "Old Krelton 50" in decoded:
                raise OSError("second chunk failed")
            titles = decoded.split("titles=", 1)[1].split("|")
            return {"query": {"redirects": [{"from": t, "to": "Krelton"} for t in titles]}}
        if "prop=categories" in url:
            return {"query": {"pages": {}}}
        raise AssertionError(url)

    monkeypatch.setattr(gv, "CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setattr(gv, "_http_json", fake)
    assert gv.fetch_titles(API, "Invented Show") == ["Krelton"]
    assert not (tmp_path / "cache" / "Invented_Show.json").exists()
    aliases, page_types = gv.wiki_metadata(API, "Invented Show")
    assert len(aliases) == 50 and set(aliases.values()) == {"Krelton"} and page_types == {}


def test_a_cached_index_without_aliases_is_refetched(tmp_path, monkeypatch):
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir()
    (cache_dir / "Invented_Show.json").write_text(json.dumps({"api": API, "fetched_at": time.time(), "titles": ["Stale Title"]}))
    monkeypatch.setattr(gv, "CACHE_DIR", str(cache_dir))
    monkeypatch.setattr(gv, "_http_json", _wiki_fake(fail_aliases=False))

    assert gv.fetch_titles(API, "Invented Show") == ["Krelton", "Zorvax"]
    assert json.loads((cache_dir / "Invented_Show.json").read_text())["aliases"] == {"Old Krelton": "Krelton"}


# ---- critic fix round: non-candidate respellings, empty canonical, fresh metadata ----


@pytest.mark.parametrize(
    "term,canon,candidates",
    [
        ("Zorvax", "Zorvaks", ["Zorvax", "Zorvex"]),
        ("Zorvax", "Zorvaxus", ["Zorvax"]),
    ],
)
def test_a_non_candidate_one_token_answer_is_flagged_not_called_a_respelling(term, canon, candidates, monkeypatch):
    monkeypatch.setenv("VERIFY_QUEUE_BLOCKED_EXPANSIONS", "0")
    assert gv.write_decision(term, canon, None, candidates) == "not-a-wiki-candidate"
    out = gv.apply_results(
        _gloss(names=[term]),
        {term: {"canonical": canon, "confidence": "high"}},
        candidates={term: candidates},
    )
    assert canon not in out["names"] + out["phrases"]
    assert out["flagged"][term] == {"reason": "not-a-wiki-candidate", "canonical": canon}
    assert gv.blocked_kind(term, canon, "not-a-wiki-candidate") == "respelling"


def test_verify_counts_a_canonical_that_normalises_to_empty_as_a_no_match(tmp_path, monkeypatch):
    _offline(monkeypatch, tmp_path)
    monkeypatch.setattr(gv, "fetch_titles", lambda api, show: ["Zorvax"])
    monkeypatch.setattr(gv, "VERIFY_WORKERS", 1)
    monkeypatch.setattr(
        gv,
        "adjudicate",
        lambda term, cands, show: {"canonical": "(anime)", "confidence": "high", "dub_note": ""},
    )
    monkeypatch.delenv("VERIFY_QUEUE_NO_MATCH", raising=False)
    path = tmp_path / "Invented Show.json"
    path.write_text(json.dumps(_gloss(names=["Zorvax"])))

    rep = gv.verify(str(path))
    assert rep["no_match"] == 1


def test_fetch_titles_returns_fresh_metadata_to_wiki_metadata_when_aliases_are_incomplete(tmp_path, monkeypatch):
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir()
    stale = cache_dir / "Invented_Show.json"
    stale.write_text(
        json.dumps(
            {
                "api": API,
                "fetched_at": 1,
                "titles": ["OldT"],
                "aliases": {},
                "page_types": {"OldT": "entity"},
            }
        )
    )

    def fake(url):
        if "apfilterredir=redirects" in url:
            raise OSError("connection refused")
        if "list=allpages" in url:
            return {"query": {"allpages": [{"title": "NewT"}]}}
        if "prop=categories" in url:
            return {"query": {"pages": {"1": {"title": "NewT", "categories": [{"title": "Category:Male Characters"}]}}}}
        raise AssertionError(url)

    monkeypatch.setattr(gv, "CACHE_DIR", str(cache_dir))
    monkeypatch.setattr(gv, "_http_json", fake)
    assert gv.fetch_titles(API, "Invented Show") == ["NewT"]
    aliases, page_types = gv.wiki_metadata(API, "Invented Show")
    assert aliases == {}
    assert page_types == {"NewT": "character"}


def test_a_non_dict_wiki_cache_is_refetched_instead_of_crashing(tmp_path, monkeypatch):
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir()
    (cache_dir / "Invented_Show.json").write_text("[]")
    monkeypatch.setattr(gv, "CACHE_DIR", str(cache_dir))
    monkeypatch.setattr(gv, "_http_json", _wiki_fake(fail_aliases=False))
    assert gv.fetch_titles(API, "Invented Show") == ["Krelton", "Zorvax"]
