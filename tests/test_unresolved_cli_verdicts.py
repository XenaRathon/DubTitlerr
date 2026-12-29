"""#365: a --review answer is stored or the row stays pending. It is never resolved with nothing written."""

import json

import pytest

import decisions
import unresolved

ORIG, PROP, APPROVED = "Catch Hirohoshi!", "Catch the pirate!", "Catch Crocodile!"


@pytest.fixture
def stem(tmp_path, monkeypatch):
    folder = tmp_path / "Show" / "Season 01"
    folder.mkdir(parents=True)
    stem = str(folder / "Show - S01E01")
    with open(stem + unresolved.CONF_SUFFIX, "w") as f:
        json.dump([{"start": 4.0, "end": 6.0, "text": ORIG}, {"start": 9.0, "end": 11.0, "text": ORIG}], f)
    monkeypatch.setattr(decisions, "DECISIONS_DIR", str(tmp_path / "decisions"))
    monkeypatch.setattr(unresolved, "show_for", lambda _: "Show")
    return stem


def _answer(monkeypatch, stem, ans):
    answers = iter([ans, ""])
    monkeypatch.setattr("builtins.input", lambda *_: next(answers))
    assert unresolved.main([stem, "--review"]) == 0
    return unresolved.items(stem)[0]


def _stored(tmp_path):
    return decisions.load("Show", str(tmp_path / "decisions")).get("decisions", [])


@pytest.mark.parametrize(
    "reason,extra,ans,verdict,text",
    [
        ("verdict_stale_proposal", {"approved_text": APPROVED}, "k", "correct", APPROVED),
        ("verdict_stale_proposal", {"approved_text": None}, "k", "reject", None),
        ("verdict_stale_proposal", {"approved_text": APPROVED}, "f", "force", PROP),
        ("verdict_unfittable", {}, "k", "reject", None),
        ("verdict_unfittable", {}, "f", "reject", None),
    ],
)
def test_an_answer_on_a_row_with_a_proposal_is_stored(stem, tmp_path, monkeypatch, reason, extra, ans, verdict, text):
    unresolved.record(stem, "repair", reason, original_text=ORIG, proposed_text=PROP, **extra)

    row = _answer(monkeypatch, stem, ans)

    assert row["resolved"] is True
    stored = _stored(tmp_path)
    assert [(d["verdict"], d.get("text"), d["episode"], d["line_start"]) for d in stored] == [
        (verdict, text, stem, 4.0),
        (verdict, text, stem, 9.0),
    ]


@pytest.mark.parametrize("ans", ["k", "f"])
@pytest.mark.parametrize(
    "stage,reason,extra",
    [
        ("repair", "verdict_owed", {}),
        ("punctuation", "rejected_guard", {"proposed_text": PROP}),
        ("repair", "a_reason_added_later", {"proposed_text": PROP}),
        ("repair", "rejected_guard", {}),
    ],
)
def test_a_row_the_cli_cannot_store_stays_pending(stem, tmp_path, monkeypatch, capsys, stage, reason, extra, ans):
    unresolved.record(stem, stage, reason, original_text=ORIG, **extra)

    row = _answer(monkeypatch, stem, ans)

    assert row["resolved"] is False
    assert _stored(tmp_path) == []
    assert "not saved" in capsys.readouterr().out.lower()


@pytest.mark.parametrize("stage,reason", [("repair", "no_reference"), ("repair", "llm_empty"), ("punctuation", "llm_empty")])
def test_a_row_with_nothing_to_store_is_still_resolved(stem, tmp_path, monkeypatch, stage, reason):
    unresolved.record(stem, stage, reason, original_text=ORIG)

    assert _answer(monkeypatch, stem, "k")["resolved"] is True
    assert _stored(tmp_path) == []


def test_a_cli_verdict_beats_an_older_page_verdict_for_the_same_line(stem, tmp_path, monkeypatch):
    ddir = str(tmp_path / "decisions")
    store = decisions.record(decisions.load("Show", ddir), ORIG, PROP, "accept", episode=stem, line_start=4.0)
    assert decisions.save(store, "Show", ddir)
    unresolved.record(stem, "repair_applied", "accepted", original_text=ORIG, proposed_text=PROP)

    _answer(monkeypatch, stem, "f")

    assert decisions.lookup_scoped(decisions.load("Show", ddir), ORIG, PROP, episode=stem, line_start=4.0)["verdict"] == "reject"


def test_a_row_with_no_card_start_is_still_scoped_to_its_episode(stem, tmp_path, monkeypatch):
    unresolved.record(stem, "repair", "rejected_guard", original_text="not on any card", proposed_text=PROP)
    with open(stem + unresolved.CONF_SUFFIX, "w") as f:
        f.write("[]")

    _answer(monkeypatch, stem, "k")

    (entry,) = _stored(tmp_path)
    assert entry["episode"] == stem and "line_start" not in entry


@pytest.mark.parametrize(
    "start,end,verdicts",
    [
        # A row naming the second card leaves the ruling made on the first one alone.
        (9.0, 11.0, {4.0: "accept", 9.0: "force"}),
        # repair.py's one row for a repeated line carries the first card's timing, and stands for both.
        (4.0, 6.0, {4.0: "force", 9.0: "force"}),
    ],
)
def test_a_row_with_source_timing_is_scoped_as_the_review_page_scopes_it(stem, tmp_path, monkeypatch, start, end, verdicts):
    ddir = str(tmp_path / "decisions")
    store = decisions.record(decisions.load("Show", ddir), ORIG, PROP, "accept", episode=stem, line_start=4.0)
    assert decisions.save(store, "Show", ddir)
    unresolved.record(
        stem, "repair", "verdict_stale_proposal", original_text=ORIG, proposed_text=PROP, source_start=start, source_end=end
    )

    _answer(monkeypatch, stem, "f")

    assert {d["line_start"]: d["verdict"] for d in _stored(tmp_path)} == verdicts
