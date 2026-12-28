"""All spoken lines, local checked-lines record, declaration and its drop (#270)."""

import json
from pathlib import Path

import pytest

import decisions
import review_apply
import review_record as rr
import review_server as rs
import unresolved

KEY = "Test Show/Season 01/Test Show - S01E01"
CARDS = [
    {"start": 3.0, "end": 5.0, "text": "We need a factory."},
    {"start": 6.0, "end": 9.0, "text": "The ferry leaves at dawn."},
    {"start": 10.0, "end": 12.0, "text": "Bring the lantern."},
]


@pytest.fixture
def episode(tmp_path, monkeypatch):
    show = tmp_path / "media" / "Test Show"
    season = show / "Season 01"
    season.mkdir(parents=True)
    stem = str(season / "Test Show - S01E01")
    Path(stem + ".mkv").write_bytes(b"fixture")
    Path(stem + rs.CONF_SUFFIX).write_text(json.dumps(CARDS))
    unresolved.record(
        stem,
        "repair_applied",
        "accepted",
        original_text="We need a factory.",
        proposed_text="We need a needle.",
    )
    gloss = tmp_path / "glossaries"
    gloss.mkdir()
    (gloss / "Test Show.json").write_text('{"show":"Test Show"}')
    monkeypatch.setattr(rs, "ROOTS", [str(tmp_path / "media")])
    monkeypatch.setattr(rs, "known_stems", lambda: [stem])
    monkeypatch.setattr(rs, "_STEMS_CACHE", None)
    monkeypatch.setattr(rs, "_QUEUE_CACHE", {})
    monkeypatch.setattr(rs, "_QUEUE_MTIME", {})
    monkeypatch.setattr(decisions, "GLOSSARY_DIR", str(gloss))
    monkeypatch.setattr(decisions, "DECISIONS_DIR", str(tmp_path / "decisions"))
    monkeypatch.setattr(rs, "show_for", lambda _: "Test Show")
    monkeypatch.setattr(
        decisions,
        "decisions_for",
        lambda path, *a, **k: (decisions.load("Test Show", decisions.DECISIONS_DIR), "Test Show"),
    )
    monkeypatch.setenv("ANIME_ROOT", str(tmp_path / "media"))
    monkeypatch.setenv("REQUESTS_DIR", str(tmp_path / "requests"))
    monkeypatch.setenv("REVIEW_TOKEN", "fixture-token")
    monkeypatch.delenv("REVIEW_AUTH", raising=False)
    return stem


def _store():
    return decisions.load("Test Show", decisions.DECISIONS_DIR)


def _resolve_queue(stem):
    data = rs.handle_episode(stem)
    payload = [
        {
            "index": row["index"],
            "id": row["id"],
            "verdict": "accept",
            **({"line_start": row["starts"][0]} if row.get("starts") else {}),
        }
        for row in data["entries"]
    ]
    res = rs.handle_decide_batch(stem, payload)
    assert res["saved"] == len(payload) and not res.get("errors"), res


def _apply(stem):
    res = rs.handle_apply(stem)
    assert not res.get("error"), res
    return res


def test_repair_and_review_use_the_same_card_fit_check():
    import card_fit
    import repair

    assert repair.fits_card is card_fit.fits_card
    assert review_apply.fits_card is card_fit.fits_card


def test_every_spoken_line_is_listed_with_its_state(episode):
    data = rs.handle_episode(episode)
    assert [row["text"] for row in data["lines"]] == [card["text"] for card in CARDS]
    assert [row["queued"] for row in data["lines"]] == [True, False, False]
    assert all(row["id"].startswith("b_") for row in data["lines"])
    assert data["review"]["status"] == "unreviewed"
    assert data["review"]["line_count"] == 3 and data["review"]["checked_count"] == 0
    assert data["review"]["can_declare"] is False
    assert "queued line" in data["review"]["blocked_reason"]


def test_a_non_queued_line_can_be_corrected_and_the_record_round_trips(episode):
    line = rs.handle_episode(episode)["lines"][1]
    res = rs.handle_lines(episode, [{"id": line["id"], "verdict": "correct", "text": "The ferry departs at dawn."}])
    assert res["saved"] == 1 and not res["errors"], res

    data = rs.handle_episode(episode)
    corrected = data["lines"][1]
    assert corrected["text"] == "The ferry departs at dawn."
    assert corrected["original_text"] == "The ferry leaves at dawn."
    assert corrected["checked"] is True
    assert data["review"]["status"] == "partially_reviewed"

    store = _store()
    raw = store["review_records"][KEY]
    restored = rr.load_record(rr.dumps_record(raw))
    assert restored == raw
    decided = decisions.lookup_scoped(
        store, "The ferry leaves at dawn.", "The ferry leaves at dawn.", episode=episode, line_start=6.0
    )
    assert decided["verdict"] == "correct" and decided.get("all_lines") is True
    # repair.py resolves the standalone ruling without a queue row.
    ruling = decisions.ruling_for(store, "The ferry leaves at dawn.", episode=episode, line_start=6.0, queue=[], source_start=6.0)
    assert ruling["resolved"] is True and ruling["text"] == "The ferry departs at dawn."
    # The write-back ships the correction on Apply.
    applied = review_apply.apply_episode(episode, store, apply=True)
    assert applied["changed"] >= 1 and "error" not in applied
    assert "The ferry departs at dawn." in Path(episode + ".eng.dubtitles.srt").read_text()


def test_a_non_queued_line_can_be_removed_and_restored(episode):
    line = rs.handle_episode(episode)["lines"][2]
    res = rs.handle_lines(episode, [{"id": line["id"], "verdict": "remove", "reason": "lyrics", "note": "opening song"}])
    assert res["saved"] == 1 and not res["errors"], res
    opened = rs.handle_episode(episode)
    assert [row["text"] for row in opened["lines"]] == [CARDS[0]["text"], CARDS[1]["text"]]
    assert len(opened["removals"]) == 1
    removal = opened["removals"][0]
    assert removal["text"] == "Bring the lantern." and removal["reason"] == "lyrics"
    assert len(_store()["review_records"][KEY]["lines"]) == 2

    restored = rs.handle_restore(episode, removal["id"])
    assert restored == {"restored": True, "show": "Test Show", "id": removal["id"]}
    back = rs.handle_episode(episode)
    assert [row["text"] for row in back["lines"]] == [card["text"] for card in CARDS]
    assert back["removals"] == []
    assert back["lines"][2]["checked"] is False


def test_declare_is_blocked_while_a_queued_line_is_open(episode):
    res = rs.handle_declare(episode)
    assert res["declared"] is False
    assert "queued line" in res["error"]
    assert res["review"]["declared_reviewed"] is None
    assert "review_records" not in _store()


def test_declare_confirms_and_marks_every_line_checked(episode):
    _resolve_queue(episode)
    before = rs.handle_episode(episode)
    assert before["review"]["can_declare"] is True
    assert before["review"]["checked_count"] == 0
    res = rs.handle_declare(episode)
    assert res["declared"] is True and res["status"] == "reviewed", res
    after = rs.handle_episode(episode)
    assert after["review"]["status"] == "reviewed"
    assert after["review"]["checked_count"] == 3
    assert all(row["checked"] for row in after["lines"])
    assert after["review"]["can_declare"] is False
    assert after["review"]["blocked_reason"] == "Episode is already declared fully reviewed"
    record = _store()["review_records"][KEY]
    assert rr.manifest_status(record) == "reviewed"
    decl = record["declared_reviewed"]
    assert decl["lines_digest"] == record["lines_digest"]
    assert decl["subtitle_fingerprint"] == record["subtitle_fingerprint"]
    assert len(decl["by"]) == 26 and decl["at"].endswith("Z")
    # The peer secret lives beside the decision store, not inside it.
    secret = Path(decisions.DECISIONS_DIR).parent / "review_install_secret"
    assert secret.exists() and secret.read_text().strip() not in (decisions.DECISIONS_DIR,)
    assert not (Path(decisions.DECISIONS_DIR) / "review_install_secret").exists()


def test_declare_is_blocked_while_a_correction_is_not_on_screen(episode):
    _resolve_queue(episode)
    line = rs.handle_episode(episode)["lines"][0]
    res = rs.handle_lines(
        episode,
        [{"id": line["id"], "verdict": "correct", "text": "This correction is far too long for its card " * 12}],
    )
    assert res["saved"] == 1 and not res["errors"], res
    opened = rs.handle_episode(episode)
    assert opened["lines"][0]["text"] == CARDS[0]["text"]
    assert "does not fit its card and is not on screen" in opened["review"]["blocked_reason"]
    assert opened["review"]["can_declare"] is False
    blocked = rs.handle_declare(episode)
    assert blocked["declared"] is False
    assert "does not fit its card and is not on screen" in blocked["error"]
    assert blocked["review"]["declared_reviewed"] is None


def test_declare_is_blocked_until_a_saved_correction_is_applied(episode):
    _resolve_queue(episode)
    line = rs.handle_episode(episode)["lines"][1]
    res = rs.handle_lines(episode, [{"id": line["id"], "verdict": "correct", "text": "The ferry departs at dawn."}])
    assert res["saved"] == 1 and not res["errors"], res

    # Saving a correction is not enough: the .srt on disk still has the old line.
    opened = rs.handle_episode(episode)
    assert opened["review"]["can_declare"] is False
    assert "not on disk" in opened["review"]["blocked_reason"]
    assert "apply" in opened["review"]["blocked_reason"].lower()
    blocked = rs.handle_declare(episode)
    assert blocked["declared"] is False
    assert "not on disk" in blocked["error"]
    assert blocked["review"]["declared_reviewed"] is None

    applied = _apply(episode)
    assert applied["changed"] >= 1
    srt = Path(episode + ".eng.dubtitles.srt")
    assert srt.exists() and "The ferry departs at dawn." in srt.read_text()
    opened = rs.handle_episode(episode)
    assert opened["review"]["can_declare"] is True
    assert rs.handle_declare(episode)["declared"] is True


def test_declare_is_blocked_until_a_saved_removal_is_applied(episode):
    _resolve_queue(episode)
    line = rs.handle_episode(episode)["lines"][2]
    res = rs.handle_lines(episode, [{"id": line["id"], "verdict": "remove", "reason": "lyrics", "note": "opening song"}])
    assert res["saved"] == 1 and not res["errors"], res

    opened = rs.handle_episode(episode)
    assert opened["review"]["can_declare"] is False
    assert "not on disk" in opened["review"]["blocked_reason"]
    blocked = rs.handle_declare(episode)
    assert blocked["declared"] is False
    assert "not on disk" in blocked["error"]

    _apply(episode)
    srt = Path(episode + ".eng.dubtitles.srt")
    assert srt.exists() and "Bring the lantern." not in srt.read_text()
    assert rs.handle_episode(episode)["review"]["can_declare"] is True
    assert rs.handle_declare(episode)["declared"] is True


def test_a_later_edit_drops_the_declaration_and_shows_it(episode):
    _resolve_queue(episode)
    assert rs.handle_declare(episode)["declared"] is True
    line = next(row for row in rs.handle_episode(episode)["lines"] if row["text"] == CARDS[1]["text"])
    res = rs.handle_lines(episode, [{"id": line["id"], "verdict": "correct", "text": "The ferry sails at dawn."}])
    assert res["saved"] == 1 and not res["errors"], res
    opened = rs.handle_episode(episode)
    assert opened["review"]["declared_reviewed"] is None
    assert opened["review"]["status"] != "reviewed"
    assert opened["review"]["declaration_dropped"] is True
    assert "edited" in opened["review"]["declaration_dropped_reason"]
    assert opened["review"]["can_declare"] is False
    assert "not on disk" in opened["review"]["blocked_reason"]
    record = _store()["review_records"][KEY]
    assert record["declared_reviewed"] is None
    # Applying the edit puts the correction in the .srt; the notice persists until redeclaration.
    _apply(episode)
    assert rs.handle_episode(episode)["review"]["declaration_dropped"] is True
    assert rs.handle_declare(episode)["declared"] is True
    assert rs.handle_episode(episode)["review"]["declaration_dropped"] is False


def test_a_pipeline_card_change_drops_the_declaration_and_shows_it(episode):
    _resolve_queue(episode)
    assert rs.handle_declare(episode)["declared"] is True
    declared = _store()["review_records"][KEY]
    old_ids = [line["id"] for line in declared["lines"]]
    rows = json.loads(Path(episode + rs.CONF_SUFFIX).read_text())
    rows[0]["text"] = "We need the factory now."
    Path(episode + rs.CONF_SUFFIX).write_text(json.dumps(rows))

    opened = rs.handle_episode(episode)
    assert opened["lines"][0]["text"] == "We need the factory now."
    assert opened["lines"][0]["checked"] is False
    assert opened["lines"][1]["id"] == old_ids[1], "unchanged lines keep their IDs"
    assert opened["lines"][0]["id"] != old_ids[0], "a changed card gets a fresh ID"
    assert opened["review"]["declared_reviewed"] is None
    assert opened["review"]["status"] != "reviewed"
    assert opened["review"]["declaration_dropped"] is True
    assert "card changed" in opened["review"]["declaration_dropped_reason"]
    assert _store()["review_records"][KEY]["declared_reviewed"] is None
    assert rs.handle_episode(episode)["review"]["declaration_dropped"] is True


def test_line_actions_refuse_queued_and_stale_lines(episode):
    lines = rs.handle_episode(episode)["lines"]
    queued = rs.handle_lines(episode, [{"id": lines[0]["id"], "verdict": "accept"}])
    assert queued["saved"] == 0 and "review queue" in queued["errors"][0]["error"]
    stale = rs.handle_lines(episode, [{"id": "b_" + "A" * 26, "verdict": "accept"}])
    assert stale["saved"] == 0 and "stale" in stale["errors"][0]["error"]


def test_new_routes_require_authentication(episode):
    assert rs.route("POST", "/api/lines", {"stem": episode, "decisions": []}, None)[0] == 401
    assert rs.route("POST", "/api/declare", {"stem": episode}, None)[0] == 401


def test_the_inbox_keeps_an_episode_whose_record_exists(episode):
    _resolve_queue(episode)
    assert rs.handle_declare(episode)["declared"] is True
    listing = rs.handle_index()["episodes"]
    assert [row["name"] for row in listing] == ["Test Show - S01E01"]
    assert listing[0]["pending"] == 0
    assert listing[0]["review_status"] == "reviewed"
