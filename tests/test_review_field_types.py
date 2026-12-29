"""#364: text, note and reason are strings or absent. Anything else is a per-item error, never stored as "None" or "['x']"."""

import json

import pytest

import decisions
import review_server as rs
import unresolved

ORIG, PROP = "the old line", "the wrong line"
NOT_STRINGS = [7, ["x"], {"a": 1}, True]


def _queued(tmp_path, monkeypatch, *names):
    stems = []
    for name in names:
        stem = str(tmp_path / name)
        with open(stem + rs.CONF_SUFFIX, "w") as f:
            json.dump([{"start": 1.0, "end": 3.0, "text": ORIG}], f)
        unresolved.record(stem, "repair_applied", "accepted", original_text=ORIG, proposed_text=PROP)
        stems.append(stem)
    monkeypatch.setattr(rs, "_resolve", lambda s: s)
    monkeypatch.setattr(rs, "show_for", lambda _: "S")
    monkeypatch.setattr(rs, "known_stems", lambda: stems)
    monkeypatch.setattr(rs, "_QUEUE_CACHE", {})
    monkeypatch.setattr(decisions, "DECISIONS_DIR", str(tmp_path))
    return stems


def _stored(tmp_path):
    store = decisions.load("S", str(tmp_path))
    return store.get("decisions", []) + store.get("removals", [])


@pytest.mark.parametrize("field", ["text", "note", "reason"])
@pytest.mark.parametrize("value", NOT_STRINGS)
def test_decide_refuses_a_non_string_field(tmp_path, monkeypatch, field, value):
    (stem,) = _queued(tmp_path, monkeypatch, "ep")
    action = {"index": 0, "verdict": "remove" if field == "reason" else "correct", "text": "fine", field: value}
    res = rs.handle_decide_batch(stem, [action])
    assert res["saved"] == 0 and res["errors"][0]["index"] == 0 and "string" in res["errors"][0]["error"]
    assert _stored(tmp_path) == []
    assert unresolved.items(stem)[0]["resolved"] is False


def test_null_means_absent(tmp_path, monkeypatch):
    (stem,) = _queued(tmp_path, monkeypatch, "ep")
    res = rs.handle_decide_batch(stem, [{"index": 0, "verdict": "reject", "text": None, "note": None, "reason": None}])
    assert res["saved"] == 1 and not res["errors"]
    (entry,) = _stored(tmp_path)
    assert "text" not in entry and "note" not in entry


@pytest.mark.parametrize("action", [{"text": None}, {}])
def test_correct_with_null_or_missing_text_is_refused_as_blank(tmp_path, monkeypatch, action):
    (stem,) = _queued(tmp_path, monkeypatch, "ep")
    res = rs.handle_decide_batch(stem, [{"index": 0, "verdict": "correct", **action}])
    assert res["saved"] == 0 and "needs text" in res["errors"][0]["error"]
    assert _stored(tmp_path) == []


@pytest.mark.parametrize("value", NOT_STRINGS)
def test_the_single_verdict_route_refuses_a_non_string_text(tmp_path, monkeypatch, value):
    (stem,) = _queued(tmp_path, monkeypatch, "ep")
    monkeypatch.setenv("REVIEW_TOKEN", "t")
    monkeypatch.delenv("REVIEW_AUTH", raising=False)
    status, res = rs.route("POST", "/api/decide", {"stem": stem, "index": 0, "verdict": "reject", "text": value}, "t")
    assert status == 200 and "string" in res["error"]
    assert _stored(tmp_path) == []


@pytest.mark.parametrize("field", ["text", "note"])
@pytest.mark.parametrize("value", NOT_STRINGS)
def test_shared_returns_a_per_item_error(tmp_path, monkeypatch, field, value):
    _queued(tmp_path, monkeypatch, "e01", "e02")
    sid = rs.handle_shared()["pairs"][0]["id"]
    res = rs.handle_shared_decide([{"id": sid, "verdict": "correct", "text": "fine", field: value}])
    assert res["saved"] == 0 and res["errors"][0]["id"] == sid and "string" in res["errors"][0]["error"]
    assert _stored(tmp_path) == []


def test_shared_null_text_is_a_blank_correction(tmp_path, monkeypatch):
    _queued(tmp_path, monkeypatch, "e01", "e02")
    sid = rs.handle_shared()["pairs"][0]["id"]
    res = rs.handle_shared_decide([{"id": sid, "verdict": "correct", "text": None}])
    assert res["saved"] == 0 and "needs text" in res["errors"][0]["error"]
    assert _stored(tmp_path) == []


@pytest.mark.parametrize("field", ["text", "note", "reason"])
def test_the_all_lines_route_refuses_a_non_string_field(tmp_path, monkeypatch, field):
    (stem,) = _queued(tmp_path, monkeypatch, "ep")
    with open(stem + rs.CONF_SUFFIX, "w") as f:
        json.dump([{"start": 1.0, "end": 3.0, "text": ORIG}, {"start": 4.0, "end": 6.0, "text": "not queued"}], f)
    line = next(row for row in rs.handle_episode(stem)["lines"] if row["text"] == "not queued")
    res = rs.handle_lines(stem, [{"id": line["id"], "verdict": "remove", field: 7}])
    assert res["saved"] == 0 and res["errors"][0]["id"] == line["id"] and "string" in res["errors"][0]["error"]
    assert _stored(tmp_path) == []


def test_a_huge_line_start_is_a_per_item_error(tmp_path, monkeypatch):
    (stem,) = _queued(tmp_path, monkeypatch, "ep")
    res = rs.handle_decide_batch(stem, [{"index": 0, "verdict": "accept", "line_start": 10**400}])
    assert res["saved"] == 0 and "line_start" in res["errors"][0]["error"]
