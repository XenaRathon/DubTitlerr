"""#365: a queue row with source timing that matches no card stays pending. It never widens to an episode-wide verdict,
which would override the ruling already made on another occurrence."""

import json

import pytest

import decisions
import review_server as rs
import unresolved

ORIG, PROP, OTHER = "Catch Hirohoshi!", "Catch the pirate!", "second line"
FIRST = {"start": 4.0, "end": 6.0, "text": ORIG}
SECOND = {"start": 9.0, "end": 11.0, "text": ORIG}
LAST = {"start": 30.0, "end": 32.0, "text": OTHER}
TIMED = {"source_start": 9.0, "source_end": 11.0}
# (cards in conf.json, or None for no conf.json; the row's source timing)
UNMATCHED = {
    "unrelated-duplicate-starts": ([FIRST, SECOND, {**LAST, "start": 20.0}, {**LAST, "start": 20.0}], TIMED),
    "named-card-gone": ([FIRST, LAST], TIMED),
    "no-conf": (None, TIMED),
    "start-only": ([FIRST, LAST], {"source_start": 9.0}),
    "end-only": ([FIRST, LAST], {"source_end": 11.0}),
}


@pytest.fixture(params=list(UNMATCHED))
def stem(request, tmp_path, monkeypatch):
    cards, timing = UNMATCHED[request.param]
    folder = tmp_path / "Show" / "Season 01"
    folder.mkdir(parents=True)
    stem = str(folder / "Show - S01E01")
    if cards is not None:
        with open(stem + unresolved.CONF_SUFFIX, "w") as f:
            json.dump(cards, f)
    monkeypatch.setattr(decisions, "DECISIONS_DIR", str(tmp_path / "decisions"))
    monkeypatch.setattr(unresolved, "show_for", lambda _: "Show")
    monkeypatch.setattr(rs, "_resolve", lambda _: stem)
    monkeypatch.setattr(rs, "show_for", lambda _: "Show")
    monkeypatch.setattr(rs, "_QUEUE_CACHE", {})
    ddir = str(tmp_path / "decisions")
    store = decisions.record(decisions.load("Show", ddir), ORIG, PROP, "accept", episode=stem, line_start=4.0)
    assert decisions.save(store, "Show", ddir)
    unresolved.record(stem, "repair", "verdict_stale_proposal", original_text=ORIG, proposed_text=PROP, **timing)
    return stem


def _rulings():
    stored = decisions.load("Show", decisions.DECISIONS_DIR)["decisions"]
    return [(d["orig"], d["verdict"], d.get("line_start")) for d in stored]


EARLIER = (decisions.key(ORIG), "accept", 4.0)


@pytest.mark.parametrize("ans", ["k", "f"])
def test_review_cli_leaves_the_row_pending(stem, monkeypatch, capsys, ans):
    answers = iter([ans, ""])
    monkeypatch.setattr("builtins.input", lambda *_: next(answers))

    assert unresolved.main([stem, "--review"]) == 0

    assert unresolved.items(stem)[0]["resolved"] is False
    assert _rulings() == [EARLIER]
    assert "not saved" in capsys.readouterr().out.lower()


@pytest.mark.parametrize("verdict", ["accept", "force", "reject", "correct"])
def test_the_review_api_refuses_the_row_and_saves_the_rest_of_the_batch(stem, verdict):
    unresolved.record(stem, "repair_applied", "accepted", original_text=OTHER, proposed_text="Second, line.")

    result = rs.handle_decide_batch(
        stem, [{"index": 0, "verdict": verdict, "text": "Catch him!"}, {"index": 1, "verdict": "reject"}]
    )

    assert result["saved"] == 1
    assert [e["index"] for e in result["errors"]] == [0]
    assert "stays pending" in result["errors"][0]["error"]
    assert [row["resolved"] for row in unresolved.items(stem)] == [False, True]
    assert [r for r in _rulings() if r[0] == decisions.key(ORIG)] == [EARLIER]


def test_a_timed_row_whose_cards_are_all_removed_takes_no_verdict(tmp_path, monkeypatch):
    stem = str(tmp_path / "ep")
    with open(stem + unresolved.CONF_SUFFIX, "w") as f:
        json.dump([FIRST, SECOND], f)
    monkeypatch.setattr(decisions, "DECISIONS_DIR", str(tmp_path / "decisions"))
    monkeypatch.setattr(rs, "_resolve", lambda _: stem)
    monkeypatch.setattr(rs, "show_for", lambda _: "Show")
    monkeypatch.setattr(rs, "_QUEUE_CACHE", {})
    store = decisions.record(decisions.load("Show", decisions.DECISIONS_DIR), ORIG, PROP, "remove", episode=stem, line_start=9.0)
    assert decisions.save(store, "Show", decisions.DECISIONS_DIR)
    unresolved.record(stem, "repair", "verdict_stale_proposal", original_text=ORIG, proposed_text=PROP, **TIMED)

    result = rs.handle_decide_batch(stem, [{"index": 0, "verdict": "accept"}])

    assert result["saved"] == 0 and [e["index"] for e in result["errors"]] == [0]
    assert unresolved.items(stem)[0]["resolved"] is False
    after = decisions.load("Show", decisions.DECISIONS_DIR)
    assert after.get("decisions", []) == store.get("decisions", [])
    assert [r["line_start"] for r in decisions.removals_for(after, stem)] == [9.0]
