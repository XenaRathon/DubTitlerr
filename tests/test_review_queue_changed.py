"""#378: the pipeline rewrites a queue between two requests. A single-episode request reads it again; the walk cache must
not leave the page failing, or deciding on rows that are no longer there."""

import json

import pytest

import decisions
import review_server as rs
import unresolved


@pytest.fixture
def stem(tmp_path, monkeypatch):
    stem = str(tmp_path / "ep")
    with open(stem + rs.CONF_SUFFIX, "w") as f:
        json.dump([{"start": 1.0, "end": 3.0, "text": "first line"}, {"start": 4.0, "end": 6.0, "text": "second line"}], f)
    for line in ("first line", "second line"):
        unresolved.record(stem, "repair_applied", "accepted", original_text=line, proposed_text=line.upper() + "!")
    monkeypatch.setattr(rs, "_resolve", lambda _: stem)
    monkeypatch.setattr(rs, "show_for", lambda _: "S")
    monkeypatch.setattr(rs, "_QUEUE_CACHE", {})
    monkeypatch.setattr(decisions, "DECISIONS_DIR", str(tmp_path))
    return stem


def _originals(page):
    return sorted(row["original_text"] for row in page["entries"])


@pytest.mark.parametrize("all_reasons", [False, True])
def test_the_page_loads_after_a_queued_row_is_resolved_elsewhere(stem, all_reasons):
    assert len(rs.handle_episode(stem, all_reasons=all_reasons)["entries"]) == 2
    assert unresolved.resolve(stem, 0, accept=False, note="superseded by a newer proposal")

    page = rs.handle_episode(stem, all_reasons=all_reasons)

    assert _originals(page) == ["second line"]
    assert page["entries"][0]["index"] == 1


def test_the_page_shows_a_reworded_row_with_its_own_index(stem):
    rs.handle_episode(stem)
    unresolved.resolve(stem, 0, accept=False, note="superseded by a newer proposal")
    unresolved.record(stem, "repair_applied", "accepted", original_text="first line", proposed_text="First, line.")

    rows = {row["original_text"]: row for row in rs.handle_episode(stem)["entries"]}

    assert rows["first line"]["proposed_text"] == "First, line."
    assert unresolved.items(stem)[rows["first line"]["index"]]["proposed_text"] == "First, line."


def test_declare_sees_a_row_queued_after_the_walk(stem):
    rs.open_entries(stem)
    for i in (0, 1):
        unresolved.resolve(stem, i, accept=True)
    rs.open_entries(stem)
    assert rs.handle_episode(stem)["entries"] == []
    unresolved.record(stem, "repair_applied", "accepted", original_text="second line", proposed_text="Second, line.")

    res = rs.handle_declare(stem)

    assert res["declared"] is False, res
