"""A reviewer's 'y' on a flagged expansion writes it, exactly as apply_results would have (glossary_acquire --review).

The flags are produced by the real apply_results, so the entries have the shape the review sees. Synthetic words only."""

import pytest

import glossary
import glossary_acquire as ga
import glossary_verify as gv


@pytest.fixture(autouse=True)
def small_arcs_allowed(monkeypatch):
    """These fixtures' arcs are tiny; the minimum-size rule (ARC_MIN_TITLES) has its own tests."""
    monkeypatch.setenv("ARC_MIN_TITLES", "1")


def high(canon):
    return {"canonical": canon, "confidence": "high", "dub_note": ""}


def base(**extra):
    return {"show": "S", "names": [], "phrases": [], "hard_fixes": {}, **extra}


def flagged_by(monkeypatch, reason):
    """(glossary, term, canon) with `term` flagged for `reason` by the real apply_results."""
    if reason == "common-word":
        monkeypatch.setenv("VERIFY_SKIP_COMMON_WORDS", "1")
        monkeypatch.setattr(glossary, "_ORDINARY", {"drake"})
        term, canon = "Drake", "X Drake"
        g = base(names=[term])
    elif reason == "not-in-arc-pages":
        monkeypatch.setenv("VERIFY_ARC_GATE", "1")
        term, canon = "Weevil", "Edward Weevil"
        g = base(
            names=[term],
            arc_titles={"Wano": ["Kaido"]},
            arc_coverage={a: {"titles": len(t), "redirects": True} for a, t in {"Wano": ["Kaido"]}.items()},
        )
    else:  # respelling-needs-review, from the whole-word guard: a LONGER form (a same-length one is a hard fix, see F6)
        monkeypatch.setenv("VERIFY_WRITE_WHOLE_WORD", "1")
        term, canon = "D", "Monkey D. Luffy"
        g = base(names=[term])
    out = gv.apply_results(g, {term: high(canon)})
    assert out["flagged"][term]["reason"] == reason and canon not in out["names"] + out["phrases"]
    return out, term, canon


@pytest.mark.parametrize("reason", ["common-word", "not-in-arc-pages", "respelling-needs-review"])
def test_accepting_a_flagged_expansion_writes_it_like_apply_results(monkeypatch, reason):
    g, term, canon = flagged_by(monkeypatch, reason)
    out = ga.record_decision(g, term, accept=True)
    assert canon in out["names"] + out["phrases"] and term in out["names"]  # written, the term itself left in place
    assert "flagged" not in out or term not in out["flagged"]
    assert out["acquired"][term]["canonical"] == canon
    assert out["acquired"][term]["reason"] == "human-approved" and out["acquired"][term]["run"] == "review"
    assert not [i for i in ga.review_items(out) if i["term"] == term]  # the reviewer is not asked again


@pytest.mark.parametrize("reason", ["common-word", "not-in-arc-pages", "respelling-needs-review"])
def test_the_written_form_is_the_one_apply_results_writes(monkeypatch, reason):
    g, term, canon = flagged_by(monkeypatch, reason)
    written = ga.record_decision(g, term, accept=True)
    monkeypatch.delenv("VERIFY_ARC_GATE", raising=False)
    for var in ("VERIFY_SKIP_COMMON_WORDS", "VERIFY_WRITE_WHOLE_WORD"):
        monkeypatch.setenv(var, "0")
    reference = gv.apply_results(base(names=[term]), {term: high(canon)})  # the ungated write
    assert written["names"] == reference["names"] and written["phrases"] == reference["phrases"]


@pytest.mark.parametrize("reason", ["common-word", "not-in-arc-pages", "respelling-needs-review"])
def test_rejecting_is_unchanged_the_term_is_marked_correct_and_nothing_is_written(monkeypatch, reason):
    g, term, canon = flagged_by(monkeypatch, reason)
    out = ga.record_decision(g, term, accept=False)
    assert term in out["known"] and canon not in out["names"] + out["phrases"]
    assert "flagged" not in out and "acquired" not in out


def test_accepting_twice_does_not_duplicate_the_write(monkeypatch):
    g, term, canon = flagged_by(monkeypatch, "common-word")
    once = ga.record_decision(g, term, accept=True)
    twice = ga.record_decision(once, term, accept=True)  # no flag any more: the second answer is the no-flag path
    assert (once["names"] + once["phrases"]).count(canon) == 1 and (twice["names"] + twice["phrases"]).count(canon) == 1


def test_other_reasons_keep_their_behaviour(monkeypatch):
    """GUARD (passes on the old code): an expansion flagged for a reason outside the three is still refused on 'y'."""
    g = base(names=["Drake"], flagged={"Drake": {"reason": "low-confidence", "canonical": "X Drake"}})
    out = ga.record_decision(g, "Drake", accept=True)
    assert out["flagged"]["Drake"]["reason"] == "unsafe-canonical-rejected" and "X Drake" not in out["names"] + out["phrases"]


def test_accepting_a_non_wiki_candidate_respelling_is_refused():
    """#417: a yes on a respelling the wiki never offered must not become a show-wide hard fix."""
    g = base(
        names=["Zorvax"],
        flagged={"Zorvax": {"reason": "not-a-wiki-candidate", "canonical": "Zorvaks"}},
    )
    assert ga.accept_effect("Zorvax", g["flagged"]["Zorvax"]) == "refused"
    out = ga.record_decision(g, "Zorvax", accept=True)
    assert "Zorvax" not in out.get("hard_fixes", {}) and "Zorvaks" not in out.get("names", []) + out.get("phrases", [])
    assert out["flagged"]["Zorvax"]["reason"] == "unsafe-canonical-rejected"
