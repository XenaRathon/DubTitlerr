"""All spoken lines, local checked-lines record, declaration and its drop (#270)."""

import json
from pathlib import Path

import pytest

import common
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


def _setup_episode(tmp_path, monkeypatch, cards, queue):
    show = tmp_path / "media" / "Test Show"
    season = show / "Season 01"
    season.mkdir(parents=True)
    stem = str(season / "Test Show - S01E01")
    Path(stem + ".mkv").write_bytes(b"fixture")
    assert common.write_pending(stem, video=stem + ".mkv")
    Path(stem + rs.CONF_SUFFIX).write_text(json.dumps(cards))
    for entry in queue:
        unresolved.record(stem, **entry)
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
        lambda path, *a, strict=False, **k: (
            (decisions.load_strict if strict else decisions.load)("Test Show", decisions.DECISIONS_DIR),
            "Test Show",
        ),
    )
    monkeypatch.setenv("ANIME_ROOT", str(tmp_path / "media"))
    monkeypatch.setenv("REQUESTS_DIR", str(tmp_path / "requests"))
    monkeypatch.setenv("REVIEW_TOKEN", "fixture-token")
    monkeypatch.delenv("REVIEW_AUTH", raising=False)
    return stem


@pytest.fixture
def episode(tmp_path, monkeypatch):
    return _setup_episode(
        tmp_path,
        monkeypatch,
        CARDS,
        [
            {
                "stage": "repair_applied",
                "reason": "accepted",
                "original_text": "We need a factory.",
                "proposed_text": "We need a needle.",
            }
        ],
    )


REPEATED_CARDS = [
    {"start": 6.0, "end": 8.0, "text": "Yes."},
    {"start": 10.0, "end": 12.0, "text": "Yes."},
]


def _repeated_episode(tmp_path, monkeypatch, queue=()):
    return _setup_episode(tmp_path, monkeypatch, REPEATED_CARDS, list(queue))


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
    decided = decisions.lookup_card_ruling(
        store,
        "The ferry leaves at dawn.",
        "The ferry leaves at dawn.",
        episode=episode,
        line_start=6.0,
        line_end=9.0,
    )
    assert decided["verdict"] == "correct" and "all_lines" not in decided
    assert store["card_rulings"] == [decided]
    assert store.get("decisions", []) == []
    # repair.py resolves the standalone ruling without a queue row.
    ruling = decisions.ruling_for(
        store, "The ferry leaves at dawn.", episode=episode, line_start=6.0, line_end=9.0, queue=[], source_start=6.0
    )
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
    assert "last Apply" in opened["review"]["blocked_reason"]
    assert "apply" in opened["review"]["blocked_reason"].lower()
    blocked = rs.handle_declare(episode)
    assert blocked["declared"] is False
    assert "last Apply" in blocked["error"]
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
    assert "last Apply" in opened["review"]["blocked_reason"]
    blocked = rs.handle_declare(episode)
    assert blocked["declared"] is False
    assert "last Apply" in blocked["error"]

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
    assert "last Apply" in opened["review"]["blocked_reason"]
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


def test_apply_record_survives_mux_deleting_the_srt_but_not_a_later_card_change(episode, monkeypatch):
    monkeypatch.setenv("OUTPUT_MODE", "mux")
    _resolve_queue(episode)
    line = rs.handle_episode(episode)["lines"][1]
    res = rs.handle_lines(episode, [{"id": line["id"], "verdict": "correct", "text": "The ferry departs at dawn."}])
    assert res["saved"] == 1 and not res["errors"], res
    _apply(episode)
    srt = Path(episode + ".eng.dubtitles.srt")
    assert srt.exists()
    # mux.py deletes the sidecar once the subtitle is embedded in the video.
    srt.unlink()
    opened = rs.handle_episode(episode)
    assert opened["review"]["can_declare"] is True, opened["review"]
    assert rs.handle_declare(episode)["declared"] is True

    # A pipeline card change drops the declaration, but the saved correction on another,
    # unchanged card is still covered by the last Apply, so declaring is allowed again
    # without another Apply even while no .srt is present.
    rows = json.loads(Path(episode + rs.CONF_SUFFIX).read_text())
    rows[2]["text"] = "Bring the lantern now."
    Path(episode + rs.CONF_SUFFIX).write_text(json.dumps(rows))
    opened = rs.handle_episode(episode)
    assert opened["review"]["declared_reviewed"] is None
    assert opened["review"]["can_declare"] is True, opened["review"]


def test_a_new_correction_after_apply_needs_another_apply_even_when_muxed(episode, monkeypatch):
    monkeypatch.setenv("OUTPUT_MODE", "mux")
    _resolve_queue(episode)
    lines = rs.handle_episode(episode)["lines"]
    assert (
        rs.handle_lines(episode, [{"id": lines[1]["id"], "verdict": "correct", "text": "The ferry departs at dawn."}])["saved"]
        == 1
    )
    _apply(episode)
    Path(episode + ".eng.dubtitles.srt").unlink()
    assert rs.handle_episode(episode)["review"]["can_declare"] is True

    again = rs.handle_episode(episode)["lines"][2]
    assert rs.handle_lines(episode, [{"id": again["id"], "verdict": "correct", "text": "Bring the lamp."}])["saved"] == 1
    opened = rs.handle_episode(episode)
    assert opened["review"]["can_declare"] is False
    assert "last Apply" in opened["review"]["blocked_reason"]
    _apply(episode)
    assert rs.handle_episode(episode)["review"]["can_declare"] is True


def test_include_empty_lists_episodes_with_nothing_to_review_without_changing_the_default(episode, monkeypatch):
    season = Path(episode).parent
    empty_stem = str(season / "Test Show - S01E02")
    Path(empty_stem + rs.CONF_SUFFIX).write_text(json.dumps([{"start": 1.0, "end": 2.0, "text": "A quiet line."}]))
    monkeypatch.setattr(rs, "known_stems", lambda: [episode, empty_stem])

    default = rs.handle_index()["episodes"]
    assert [row["stem"] for row in default] == [episode]
    listed = rs.handle_index(include_empty=True)["episodes"]
    by_stem = {row["stem"]: row for row in listed}
    assert set(by_stem) == {episode, empty_stem}
    empty = by_stem[empty_stem]
    assert (empty["pending"], empty["removed"], empty["restoring"], empty["missing_sidecar"]) == (0, 0, 0, False)
    assert empty["review_status"] is None
    # Toggling the extra rows on is the routes' flag, and the default stays off.
    headers = {"X-Api-Key": "fixture-token"}
    status, payload = rs.route("GET", "/api/episodes", {}, None, headers=headers)
    assert status == 200 and [row["stem"] for row in payload["episodes"]] == [episode]
    status, payload = rs.route("GET", "/api/episodes", {"all": "1"}, None, headers=headers)
    assert status == 200 and {row["stem"] for row in payload["episodes"]} == {episode, empty_stem}


def test_line_actions_refuse_queued_and_stale_lines(episode):
    lines = rs.handle_episode(episode)["lines"]
    queued = rs.handle_lines(episode, [{"id": lines[0]["id"], "verdict": "accept"}])
    assert queued["saved"] == 0 and "review queue" in queued["errors"][0]["error"]
    stale = rs.handle_lines(episode, [{"id": "b_" + "A" * 26, "verdict": "accept"}])
    assert stale["saved"] == 0 and "stale" in stale["errors"][0]["error"]


def test_new_routes_require_authentication(episode):
    assert rs.route("POST", "/api/lines", {"stem": episode, "decisions": []}, None)[0] == 401
    assert rs.route("POST", "/api/declare", {"stem": episode}, None)[0] == 401
    assert rs.route("POST", "/api/discard", {"stem": episode, "id": "x"}, None)[0] == 401


def test_the_inbox_keeps_an_episode_whose_record_exists(episode):
    _resolve_queue(episode)
    assert rs.handle_declare(episode)["declared"] is True
    listing = rs.handle_index()["episodes"]
    assert [row["name"] for row in listing] == ["Test Show - S01E01"]
    assert listing[0]["pending"] == 0
    assert listing[0]["review_status"] == "reviewed"


@pytest.mark.parametrize(
    ("source_start", "queued"),
    [(6.0, [True, False]), (10.0, [False, True]), (None, [True, False])],
)
def test_an_open_queue_entry_only_marks_its_own_repeated_card_queued(tmp_path, monkeypatch, source_start, queued):
    entry = {
        "stage": "repair_applied",
        "reason": "accepted",
        "original_text": "Yes.",
        "proposed_text": "Yes!",
    }
    if source_start is not None:
        entry["source_start"] = source_start
        entry["source_end"] = source_start + 2.0
    stem = _repeated_episode(tmp_path, monkeypatch, [entry])
    lines = rs.handle_episode(stem)["lines"]
    assert [line["queued"] for line in lines] == queued
    queued_line = next(line for line, is_queued in zip(lines, queued, strict=True) if is_queued)
    refused = rs.handle_lines(stem, [{"id": queued_line["id"], "verdict": "accept"}])
    assert refused["saved"] == 0 and "review queue" in refused["errors"][0]["error"]
    editable = next(line for line, is_queued in zip(lines, queued, strict=True) if not is_queued)
    saved = rs.handle_lines(stem, [{"id": editable["id"], "verdict": "correct", "text": "Yes, sir."}])
    assert saved["saved"] == 1 and not saved["errors"], saved
    assert "warning" not in saved, saved


def _add_sibling_episode(stem, monkeypatch, cards=REPEATED_CARDS, name="Test Show - S01E02"):
    sibling = str(Path(stem).parent / name)
    Path(sibling + ".mkv").write_bytes(b"fixture")
    assert common.write_pending(sibling, video=sibling + ".mkv")
    Path(sibling + rs.CONF_SUFFIX).write_text(json.dumps(cards))
    monkeypatch.setattr(rs, "known_stems", lambda: [stem, sibling])
    monkeypatch.setattr(rs, "_STEMS_CACHE", None)
    return sibling


def test_removing_one_repeated_line_leaves_and_restores_only_its_own_card(tmp_path, monkeypatch):
    stem = _repeated_episode(tmp_path, monkeypatch)
    sibling = _add_sibling_episode(stem, monkeypatch)
    lines = rs.handle_episode(stem)["lines"]
    res = rs.handle_lines(stem, [{"id": lines[1]["id"], "verdict": "remove", "reason": "lyrics"}])
    assert res["saved"] == 1 and not res["errors"], res
    after = rs.handle_episode(stem)
    assert [(line["start"], line["text"]) for line in after["lines"]] == [(6.0, "Yes.")]
    assert [row["line_start"] for row in after["removals"]] == [10.0]
    # The identical line in the other episode of the same show is untouched.
    assert [(line["start"], line["text"]) for line in rs.handle_episode(sibling)["lines"]] == [
        (6.0, "Yes."),
        (10.0, "Yes."),
    ]
    applied = _apply(stem)
    assert applied["changed"] == 1 and applied["removed"] == 1, applied
    srt = Path(stem + ".eng.dubtitles.srt").read_text()
    assert srt.count("Yes.") == 1, srt
    assert _apply(sibling)["changed"] == 0
    assert not Path(sibling + ".eng.dubtitles.srt").exists()

    assert rs.route("POST", "/api/restore", {"stem": stem, "id": after["removals"][0]["id"]}, "fixture-token")[0] == 200
    restored = rs.handle_episode(stem)
    assert [line["start"] for line in restored["lines"]] == [6.0, 10.0]
    assert [line["start"] for line in rs.handle_episode(sibling)["lines"]] == [6.0, 10.0]
    assert _apply(stem)["changed"] == 1
    srt = Path(stem + ".eng.dubtitles.srt").read_text()
    assert srt.count("Yes.") == 2, srt


def test_correcting_one_repeated_line_changes_only_that_card(tmp_path, monkeypatch):
    stem = _repeated_episode(tmp_path, monkeypatch)
    sibling = _add_sibling_episode(stem, monkeypatch)
    lines = rs.handle_episode(stem)["lines"]
    assert [line["queued"] for line in lines] == [False, False]
    res = rs.handle_lines(stem, [{"id": lines[0]["id"], "verdict": "correct", "text": "Yes, sir."}])
    assert res["saved"] == 1 and not res["errors"], res
    assert "warning" not in res, res
    changed = rs.handle_episode(stem)
    assert [line["text"] for line in changed["lines"]] == ["Yes, sir.", "Yes."]
    assert [line["original_text"] for line in changed["lines"]] == ["Yes.", "Yes."]
    # The identical card in the same episode and the same text in another episode stay put.
    assert [line["text"] for line in rs.handle_episode(sibling)["lines"]] == ["Yes.", "Yes."]
    applied = _apply(stem)
    assert applied["changed"] == 1, applied
    srt = Path(stem + ".eng.dubtitles.srt").read_text()
    assert srt.count("Yes, sir.") == 1 and srt.count("Yes.") == 1, srt
    assert _apply(sibling)["changed"] == 0
    assert not Path(sibling + ".eng.dubtitles.srt").exists()
    assert rs.handle_episode(stem)["review"]["can_declare"] is True
    assert rs.handle_declare(stem)["declared"] is True

    # Correcting the other occurrence in the other episode is independent too.
    sibling_lines = rs.handle_episode(sibling)["lines"]
    other = rs.handle_lines(sibling, [{"id": sibling_lines[1]["id"], "verdict": "correct", "text": "Sure."}])
    assert other["saved"] == 1 and not other["errors"], other
    assert [line["text"] for line in rs.handle_episode(sibling)["lines"]] == ["Yes.", "Sure."]
    assert [line["text"] for line in rs.handle_episode(stem)["lines"]] == ["Yes, sir.", "Yes."]


def test_a_queue_correction_applies_to_identical_lines_in_its_own_episode_only(tmp_path, monkeypatch):
    entry = {
        "stage": "repair_applied",
        "reason": "accepted",
        "original_text": "Yes.",
        "proposed_text": "Yes!",
    }
    stem = _repeated_episode(tmp_path, monkeypatch, [entry])
    sibling = _add_sibling_episode(stem, monkeypatch)
    data = rs.handle_episode(stem)
    queued = data["entries"][0]
    saved = rs.handle_decide_batch(
        stem,
        [{"index": queued["index"], "id": queued["id"], "verdict": "correct", "text": "Yes, sir."}],
    )
    assert saved["saved"] == 1 and not saved.get("errors"), saved
    store = _store()
    assert not any(d.get("all_lines") for d in store.get("decisions", []))
    assert not store.get("card_rulings")
    assert [line["text"] for line in rs.handle_episode(stem)["lines"]] == ["Yes, sir.", "Yes, sir."]
    assert [line["text"] for line in rs.handle_episode(sibling)["lines"]] == ["Yes.", "Yes."]
    applied = _apply(stem)
    assert applied["changed"] == 2, applied
    srt = Path(stem + ".eng.dubtitles.srt").read_text()
    assert srt.count("Yes, sir.") == 2, srt
    # The verdict is scoped to the episode it was made in (#361); the sibling's queue never names the pair.
    assert _apply(sibling)["changed"] == 0
    assert not Path(sibling + ".eng.dubtitles.srt").exists()


def test_a_pipeline_rebuild_does_not_reapply_a_card_scoped_correction_to_the_wrong_card(tmp_path, monkeypatch):
    import repair

    stem = _repeated_episode(tmp_path, monkeypatch)
    monkeypatch.setattr(repair, "DECISIONS_APPLY", True)
    store = decisions.record(
        {},
        "Yes.",
        "Yes.",
        "correct",
        text="Yes, sir.",
        episode=stem,
        line_start=6.0,
        line_end=8.0,
        card_scoped=True,
    )
    # Only the occurrence resolver may see the card-scoped entry, never the show-wide readers.
    assert store.get("decisions", []) == []
    assert len(store["card_rulings"]) == 1 and "all_lines" not in store["card_rulings"][0]
    assert decisions.corrected_text(store, "Yes.") is None
    assert decisions.forced_text(store, "Yes.") is None
    assert decisions.lookup(store, "Yes.", "Yes.") is None
    assert decisions.for_orig(store, "Yes.") == []

    target = {"start": 6.0, "end": 8.0, "text": "Yes."}
    twin = {"start": 10.0, "end": 12.0, "text": "Yes."}
    other_episode = {"start": 6.0, "end": 8.0, "text": "Yes."}
    assert repair.apply_human_text(target, store, stem, queued=[]) == "rescued"
    assert target["text"] == "Yes, sir."
    assert repair.apply_human_text(twin, store, stem, queued=[]) is None
    assert twin["text"] == "Yes."
    other = str(Path(stem).parent / "Test Show - S01E02")
    assert repair.apply_human_text(other_episode, store, other, queued=[]) is None
    assert other_episode["text"] == "Yes."


# --- critic 540489d findings: card-scoped decisions keyed by their card -------------------


def test_a_card_correction_never_settles_folded_orig_orig_queue_entries(tmp_path, monkeypatch):
    """N1: an all-lines correction's (orig, orig) pair must not hide open queue rows."""
    cards = [
        {"start": 6.0, "end": 8.0, "text": "Yes."},
        {"start": 10.0, "end": 12.0, "text": "Yes."},
    ]
    entry = {
        "stage": "repair_applied",
        "reason": "accepted",
        "original_text": "Yes.",
        "proposed_text": "Yes.",
        "source_start": 10.0,
        "source_end": 12.0,
    }
    stem = _setup_episode(tmp_path, monkeypatch, cards, [entry])
    sibling = _add_sibling_episode(stem, monkeypatch, cards)
    unresolved.record(sibling, **entry)
    line = rs.handle_episode(stem)["lines"][0]
    assert line["queued"] is False
    res = rs.handle_lines(stem, [{"id": line["id"], "verdict": "correct", "text": "Yes, sir."}])
    assert res["saved"] == 1 and not res["errors"], res

    assert len(rs.handle_episode(stem)["entries"]) == 1
    assert "queued line" in rs.handle_episode(stem)["review"]["blocked_reason"]
    assert len(rs.handle_episode(sibling)["entries"]) == 1
    assert "queued line" in rs.handle_episode(sibling)["review"]["blocked_reason"]


def test_a_card_scoped_removal_matches_only_its_exact_card_window(tmp_path, monkeypatch):
    """N2: line_end is part of the card identity; a shifted 0.2s twin is not the same card."""
    cards = [
        {"start": 6.0, "end": 8.0, "text": "Yes."},
        {"start": 10.0, "end": 12.0, "text": "Yes."},
    ]
    stem = _setup_episode(tmp_path, monkeypatch, cards, [])
    line = rs.handle_episode(stem)["lines"][0]
    res = rs.handle_lines(stem, [{"id": line["id"], "verdict": "remove", "reason": "lyrics"}])
    assert res["saved"] == 1 and not res["errors"], res
    store = _store()
    shifted = [{"start": 6.2, "end": 8.2, "text": "Yes."}]
    removed, unmatched = decisions.match_removals_to_cards(decisions.removals_for(store, stem), shifted)
    assert removed == set() and len(unmatched) == 1
    Path(stem + rs.CONF_SUFFIX).write_text(json.dumps(shifted))
    applied = review_apply.apply_episode(stem, store, apply=True)
    assert applied["removed"] == 0 and applied["removals_unmatched"] == 1


def test_reverting_an_applied_card_correction_blocks_until_applied_again(tmp_path, monkeypatch):
    """N3: the .srt still holds the reverted correction; declaring must stay blocked."""
    cards = [
        {"start": 6.0, "end": 8.0, "text": "Yes."},
        {"start": 10.0, "end": 12.0, "text": "Yes."},
    ]
    stem = _setup_episode(tmp_path, monkeypatch, cards, [])
    line = rs.handle_episode(stem)["lines"][0]
    assert rs.handle_lines(stem, [{"id": line["id"], "verdict": "correct", "text": "Yes, sir."}])["saved"] == 1
    _apply(stem)
    assert rs.handle_declare(stem)["declared"] is True

    changed = rs.handle_episode(stem)["lines"][0]
    reverted = rs.handle_lines(stem, [{"id": changed["id"], "verdict": "correct", "text": "Yes."}])
    assert reverted["saved"] == 1 and not reverted["errors"], reverted
    opened = rs.handle_episode(stem)
    assert opened["review"]["declared_reviewed"] is None
    assert opened["review"]["can_declare"] is False
    assert "last Apply" in opened["review"]["blocked_reason"]
    assert "Yes, sir." in Path(stem + ".eng.dubtitles.srt").read_text()

    _apply(stem)
    assert "Yes, sir." not in Path(stem + ".eng.dubtitles.srt").read_text()
    assert rs.handle_episode(stem)["review"]["can_declare"] is True


def test_restoring_the_only_applied_removal_blocks_until_applied_again(tmp_path, monkeypatch):
    """N3 (removal): the .srt is still missing the restored cue; declaring must stay blocked."""
    cards = [
        {"start": 6.0, "end": 8.0, "text": "Yes."},
        {"start": 10.0, "end": 12.0, "text": "No."},
    ]
    stem = _setup_episode(tmp_path, monkeypatch, cards, [])
    line = rs.handle_episode(stem)["lines"][0]
    assert rs.handle_lines(stem, [{"id": line["id"], "verdict": "remove", "reason": "lyrics"}])["saved"] == 1
    _apply(stem)
    assert rs.handle_declare(stem)["declared"] is True
    removal = rs.handle_episode(stem)["removals"][0]
    assert rs.handle_restore(stem, removal["id"])["restored"] is True
    opened = rs.handle_episode(stem)
    assert opened["review"]["declared_reviewed"] is None
    assert opened["review"]["can_declare"] is False
    assert "last Apply" in opened["review"]["blocked_reason"]
    assert "Yes." not in Path(stem + ".eng.dubtitles.srt").read_text()
    _apply(stem)
    assert "Yes." in Path(stem + ".eng.dubtitles.srt").read_text()
    assert rs.handle_episode(stem)["review"]["can_declare"] is True


def test_a_stale_queue_timing_does_not_lock_an_unrelated_card():
    """N4: explicit source timing that matches no card names no card, not the first one."""
    cards = [
        {"start": 6.0, "end": 8.0, "original_text": "Yes."},
        {"start": 10.0, "end": 12.0, "original_text": "Yes."},
    ]
    entry = {"original_text": "Yes.", "proposed_text": "Yes!", "source_start": 99.0, "source_end": 101.0}
    assert review_apply.queued_card_indices(cards, [entry]) == set()


def test_a_later_show_wide_queue_correction_does_not_overwrite_a_card_scoped_correction(tmp_path, monkeypatch):
    """N5: the queue row's source timing scopes its verdict, and a card ruling still wins."""
    import repair

    cards = [
        {"start": 6.0, "end": 8.0, "text": "No."},
        {"start": 10.0, "end": 12.0, "text": "No."},
    ]
    entry = {
        "stage": "repair_applied",
        "reason": "accepted",
        "original_text": "No.",
        "proposed_text": "No!",
        "source_start": 10.0,
        "source_end": 12.0,
    }
    stem = _setup_episode(tmp_path, monkeypatch, cards, [entry])
    lines = rs.handle_episode(stem)["lines"]
    assert [line["queued"] for line in lines] == [False, True]
    res = rs.handle_lines(stem, [{"id": lines[0]["id"], "verdict": "correct", "text": "Nope."}])
    assert res["saved"] == 1 and not res["errors"], res

    queued = rs.handle_episode(stem)["entries"][0]
    decided = rs.handle_decide_batch(
        stem,
        [{"index": queued["index"], "id": queued["id"], "verdict": "correct", "text": "No way."}],
    )
    assert decided["saved"] == 1 and not decided.get("errors"), decided
    store = _store()
    assert not any(d.get("line_start") == 6.0 for d in store.get("decisions", []))
    assert [(line["start"], line["text"]) for line in rs.handle_episode(stem)["lines"]] == [
        (6.0, "Nope."),
        (10.0, "No way."),
    ]

    monkeypatch.setattr(repair, "DECISIONS_APPLY", True)
    queue = unresolved.items(stem)
    for queued_items in (queue, []):
        target = dict(cards[0])
        assert repair.apply_human_text(target, store, stem, queued=queued_items) == "rescued"
        assert target["text"] == "Nope."

    # Even a show-wide entry explicitly scoped to that same start never displaces the card ruling.
    store = decisions.record(store, "No.", "No!", "correct", text="No way.", episode=stem, line_start=6.0)
    assert [(line["start"], line["text"]) for line in review_apply.plan_lines(stem, store, queue)["cards"]] == [
        (6.0, "Nope."),
        (10.0, "No way."),
    ]
    target = dict(cards[0])
    assert repair.apply_human_text(target, store, stem, queued=queue) == "rescued"
    assert target["text"] == "Nope."


def test_a_card_correction_leaves_twin_other_episodes_queue_and_export_counts_unchanged(tmp_path, monkeypatch):
    """One card correction changes only that card; show-wide readers never see it."""
    import export_reviewed
    import export_subtitles

    cards = [
        {"start": 6.0, "end": 8.0, "text": "Yes."},
        {"start": 10.0, "end": 12.0, "text": "Yes."},
    ]
    entry = {
        "stage": "repair_applied",
        "reason": "accepted",
        "original_text": "Yes.",
        "proposed_text": "Yes.",
        "source_start": 10.0,
        "source_end": 12.0,
    }
    stem = _setup_episode(tmp_path, monkeypatch, cards, [entry])
    sibling = _add_sibling_episode(stem, monkeypatch, cards)
    unresolved.record(sibling, **entry)
    lines = rs.handle_episode(stem)["lines"]
    assert rs.handle_lines(stem, [{"id": lines[0]["id"], "verdict": "correct", "text": "Yes, sir."}])["saved"] == 1

    assert [line["text"] for line in rs.handle_episode(stem)["lines"]] == ["Yes, sir.", "Yes."]
    assert [line["text"] for line in rs.handle_episode(sibling)["lines"]] == ["Yes.", "Yes."]
    assert len(rs.handle_episode(stem)["entries"]) == 1
    assert len(rs.handle_episode(sibling)["entries"]) == 1
    store = _store()
    assert export_subtitles.episode_verdict_count(stem, store) == 0
    assert export_subtitles.episode_verdict_count(sibling, store) == 0
    manifest = export_reviewed.manifest_entry(sibling, "Test Show", [entry], store, duration_probe=lambda _: 1.0)
    assert manifest["corrections"] == 0


def test_plan_lines_and_apply_agree_when_this_episode_rejects_another_episodes_wide_correction(tmp_path, monkeypatch):
    """N7: a card's own episode ruling wins over a show-wide correction made in another episode."""
    cards = [{"start": 6.0, "end": 8.0, "text": "Yes."}]
    stem = _setup_episode(tmp_path, monkeypatch, cards, [])
    sibling = _add_sibling_episode(stem, monkeypatch, cards, name="Test Show - S01E02")
    store = decisions.record({}, "Yes.", "Yes!", "correct", text="Yeah.", episode=sibling, line_start=6.0)
    store = decisions.record(store, "Yes.", "Yes!", "reject", episode=stem, line_start=6.0)
    planned = review_apply.plan_lines(stem, store, [])
    assert [card["text"] for card in planned["cards"]] == ["Yes."]
    review_apply.apply_episode(stem, store, apply=True)
    assert "Yeah." not in Path(stem + ".eng.dubtitles.srt").read_text()
    assert "Yes." in Path(stem + ".eng.dubtitles.srt").read_text()


def test_card_identity_requires_episode_text_start_and_end():
    ident = decisions.card_identity("/media/Show/Season 01/Test Show - S01E01", "Yes.", 6.0, 8.0)
    assert ident is not None
    assert ident == decisions.card_identity("/moved/Show/Season 01/Test Show - S01E01", "  yes. ", 6.0, 8.0)
    assert ident != decisions.card_identity("/media/Show/Season 01/Test Show - S01E01", "Yes.", 6.0, 8.2)
    assert decisions.card_identity("", "Yes.", 6.0, 8.0) is None
    assert decisions.card_identity("/media/Show/Season 01/Test Show - S01E01", "", 6.0, 8.0) is None
    assert decisions.card_identity("/media/Show/Season 01/Test Show - S01E01", "Yes.", 6.0, None) is None
    assert decisions.card_identity("/media/Show/Season 01/Test Show - S01E01", "Yes.", None, 8.0) is None


def test_queue_timing_that_matches_no_card_does_not_spill_onto_twins(tmp_path, monkeypatch):
    """C2: source_end is part of the card identity, and an unmatched row names no card."""
    cards = [
        {"start": 6.0, "end": 8.0, "text": "No."},
        {"start": 10.0, "end": 12.0, "text": "No."},
    ]
    entry = {
        "stage": "repair_applied",
        "reason": "accepted",
        "original_text": "No.",
        "proposed_text": "No!",
        "source_start": 6.0,
        "source_end": 99.0,
    }
    stem = _setup_episode(tmp_path, monkeypatch, cards, [entry])
    queued = rs.handle_episode(stem)["entries"][0]
    res = rs.handle_decide_batch(
        stem,
        [{"index": queued["index"], "id": queued["id"], "verdict": "accept"}],
    )
    # A verdict with no line_start would cover both twins, so none is stored and the row stays pending.
    assert res["saved"] == 0 and len(res["errors"]) == 1, res
    assert _store().get("decisions", []) == []
    assert unresolved.items(stem)[0]["resolved"] is False


def test_restored_card_scoped_removal_keeps_its_exact_card_window(tmp_path, monkeypatch):
    """C3: the pending restore inherits card_scoped so a shifted twin is not restored."""
    cards = [{"start": 6.0, "end": 8.0, "text": "Yes."}]
    stem = _setup_episode(tmp_path, monkeypatch, cards, [])
    line = rs.handle_episode(stem)["lines"][0]
    assert rs.handle_lines(stem, [{"id": line["id"], "verdict": "remove", "reason": "lyrics"}])["saved"] == 1
    removal = rs.handle_episode(stem)["removals"][0]
    assert rs.handle_restore(stem, removal["id"])["restored"] is True
    pending = _store()["restores"][0]
    assert pending.get("card_scoped") is True
    removed, unmatched = decisions.match_removals_to_cards([pending], [{"start": 6.2, "end": 8.2, "text": "Yes."}])
    assert removed == set() and len(unmatched) == 1


def test_card_ruling_requires_both_ends_and_mux_does_not_apply_after_end_change(tmp_path, monkeypatch):
    """C4: ruling_for matches the whole card identity and mux passes the card end."""
    import mux

    stem = _repeated_episode(tmp_path, monkeypatch)
    store = decisions.record(
        {},
        "Yes.",
        "Yes.",
        "correct",
        text="Yes, sir.",
        episode=stem,
        line_start=6.0,
        line_end=8.0,
        card_scoped=True,
    )
    assert (
        decisions.ruling_for(store, "Yes.", episode=stem, line_start=6.0, line_end=8.0, queue=[], source_start=6.0)["text"]
        == "Yes, sir."
    )
    assert decisions.ruling_for(store, "Yes.", episode=stem, line_start=6.0, queue=[], source_start=6.0) is None
    assert decisions.ruling_for(store, "Yes.", episode=stem, line_start=6.0, line_end=9.0, queue=[], source_start=6.0) is None

    # mux redelivery runs the same resolution with the card's end; a changed end must drop the ruling.
    import reflow

    video = tmp_path / "mux-ep.mkv"
    video.write_bytes(b"video")
    mux_stem = str(tmp_path / "mux-ep")
    body = "Yes."
    rendered = f"1\n00:00:06,000 --> 00:00:09,000\n{reflow.wrap_balance(body)}\n\n"
    Path(mux_stem + ".dubtitles.conf.json").write_text(json.dumps([{"start": 6.0, "end": 9.0, "text": body}]))
    Path(mux_stem + ".dubtitles.repair-summary.json").write_text(json.dumps({"repaired": 0, "repaired_lines": []}))
    stamp = {"sidecar": "mux-ep.eng.dubtitles.srt", "sidecar_size": len(rendered.encode("utf-8"))}
    monkeypatch.setattr(mux, "_revive_stored_copy", lambda *_a, **_k: None)
    monkeypatch.setattr(mux.decisions, "decisions_for", lambda _path, *a, **k: (store, "Test Show"))
    assert mux._rebuild_deleted_sidecar(mux_stem, str(video), stamp) is True
    srt = Path(mux_stem + ".eng.dubtitles.srt").read_text()
    assert "Yes, sir." not in srt and body in srt


def test_conf_with_two_cards_sharing_a_start_is_refused(tmp_path, monkeypatch):
    """K4: reflow/card_split never give two cards one start; a conf that breaks it is refused."""
    cards = [
        {"start": 6.0, "end": 8.0, "text": "Yes."},
        {"start": 6.0, "end": 9.0, "text": "Yes."},
    ]
    stem = _setup_episode(tmp_path, monkeypatch, cards, [])
    plan = review_apply.plan_lines(stem, {})
    assert "start" in (plan.get("error") or "") and plan["cards"] == []
    applied = review_apply.apply_episode(stem, {}, apply=True)
    assert "start" in (applied.get("error") or "")
    opened = rs.handle_episode(stem)
    assert "start" in (opened.get("error") or "")


def test_accept_ruling_agrees_between_plan_and_apply(tmp_path, monkeypatch):
    """C6: an episode accept is authoritative over another episode's show-wide correction."""
    cards = [{"start": 6.0, "end": 8.0, "text": "Yes."}]
    stem = _setup_episode(tmp_path, monkeypatch, cards, [])
    sibling = _add_sibling_episode(stem, monkeypatch, cards, name="Test Show - S01E02")
    store = decisions.record({}, "Yes.", "Yes?", "correct", text="Yeah.", episode=sibling, line_start=6.0)
    store = decisions.record(store, "Yes.", "Yes?", "accept", text="Yes?", episode=stem, line_start=6.0)
    planned = review_apply.plan_lines(stem, store, [])
    assert [card["text"] for card in planned["cards"]] == ["Yes?"]
    review_apply.apply_episode(stem, store, apply=True)
    srt = Path(stem + ".eng.dubtitles.srt").read_text()
    assert "Yes?" in srt and "Yeah." not in srt


def test_apply_after_a_card_change_with_nothing_left_to_apply_refreshes_the_record(tmp_path, monkeypatch):
    """Walk: remove -> apply -> restore -> apply -> declare -> card change drops the declaration.

    With no saved correction or removal left that still matches a card, what the last Apply
    covered equals the current saved changes, so the new card can be declared without a
    redundant Apply; Apply still succeeds if the reviewer presses it.
    """
    cards = [
        {"start": 6.0, "end": 8.0, "text": "Yes."},
        {"start": 10.0, "end": 12.0, "text": "No."},
    ]
    stem = _setup_episode(tmp_path, monkeypatch, cards, [])
    line = rs.handle_episode(stem)["lines"][0]
    assert rs.handle_lines(stem, [{"id": line["id"], "verdict": "remove", "reason": "lyrics"}])["saved"] == 1
    _apply(stem)
    removal = rs.handle_episode(stem)["removals"][0]
    assert rs.handle_restore(stem, removal["id"])["restored"] is True
    _apply(stem)
    assert rs.handle_declare(stem)["declared"] is True

    rows = json.loads(Path(stem + rs.CONF_SUFFIX).read_text())
    rows[1]["text"] = "Not yet."
    Path(stem + rs.CONF_SUFFIX).write_text(json.dumps(rows))
    opened = rs.handle_episode(stem)
    assert opened["review"]["declared_reviewed"] is None
    assert opened["review"]["can_declare"] is True, opened["review"]
    applied = _apply(stem)
    assert not applied.get("error"), applied
    assert rs.handle_declare(stem)["declared"] is True


# --- critic e36d58a fix round: K1 unmatched saved changes, invariant refusal, K5 null timing ---


def test_apply_does_not_refresh_record_while_a_saved_removal_is_unmatched(tmp_path, monkeypatch):
    """K1(1): an unmatched removal stays a stale saved change blocker until discarded."""
    cards = [
        {"start": 6.0, "end": 8.0, "text": "Yes."},
        {"start": 10.0, "end": 12.0, "text": "No."},
    ]
    stem = _setup_episode(tmp_path, monkeypatch, cards, [])
    line = rs.handle_episode(stem)["lines"][0]
    assert rs.handle_lines(stem, [{"id": line["id"], "verdict": "remove", "reason": "lyrics"}])["saved"] == 1
    _apply(stem)
    Path(stem + rs.CONF_SUFFIX).write_text(
        json.dumps([{"start": 6.0, "end": 8.0, "text": "Yeah."}, {"start": 10.0, "end": 12.0, "text": "No."}])
    )
    applied = _apply(stem)
    assert applied["changed"] == 0 and applied["removals_unmatched"] == 1
    opened = rs.handle_episode(stem)
    assert opened["review"]["can_declare"] is False
    assert "discard before declaring" in opened["review"]["blocked_reason"]
    asserted = rs.handle_declare(stem)
    assert asserted["declared"] is False


def test_apply_does_not_refresh_record_while_a_saved_restore_is_unmatched(tmp_path, monkeypatch):
    """K1(2): a pending restore that matches no card stays a stale saved change blocker."""
    cards = [
        {"start": 6.0, "end": 8.0, "text": "Yes."},
        {"start": 10.0, "end": 12.0, "text": "No."},
    ]
    stem = _setup_episode(tmp_path, monkeypatch, cards, [])
    line = rs.handle_episode(stem)["lines"][0]
    assert rs.handle_lines(stem, [{"id": line["id"], "verdict": "remove", "reason": "lyrics"}])["saved"] == 1
    _apply(stem)
    removal = rs.handle_episode(stem)["removals"][0]
    assert rs.handle_restore(stem, removal["id"])["restored"] is True
    Path(stem + rs.CONF_SUFFIX).write_text(
        json.dumps([{"start": 6.2, "end": 8.2, "text": "Yes."}, {"start": 10.0, "end": 12.0, "text": "No."}])
    )
    applied = _apply(stem)
    assert applied["changed"] == 0 and applied["restores_unmatched"] == 1
    opened = rs.handle_episode(stem)
    assert opened["review"]["can_declare"] is False
    assert "discard before declaring" in opened["review"]["blocked_reason"]
    asserted = rs.handle_declare(stem)
    assert asserted["declared"] is False


def test_apply_does_not_refresh_record_while_a_saved_correction_is_unmatched_in_the_srt(tmp_path, monkeypatch):
    """K1(3): a card text change leaves the old correction in the .srt as a stale saved change."""
    cards = [{"start": 6.0, "end": 8.0, "text": "Yes."}]
    stem = _setup_episode(tmp_path, monkeypatch, cards, [])
    line = rs.handle_episode(stem)["lines"][0]
    assert rs.handle_lines(stem, [{"id": line["id"], "verdict": "correct", "text": "Yes, sir."}])["saved"] == 1
    _apply(stem)
    Path(stem + rs.CONF_SUFFIX).write_text(json.dumps([{"start": 6.0, "end": 8.0, "text": "Yeah."}]))
    applied = _apply(stem)
    assert applied["changed"] == 0
    assert "Yes, sir." in Path(stem + ".eng.dubtitles.srt").read_text()
    opened = rs.handle_episode(stem)
    assert opened["review"]["can_declare"] is False
    assert "discard before declaring" in opened["review"]["blocked_reason"]
    asserted = rs.handle_declare(stem)
    assert asserted["declared"] is False


def test_null_source_timing_falls_back_to_display_timing_in_queue_matching(tmp_path, monkeypatch):
    """K5: an explicit null source_start/source_end falls back to start/end, not None."""
    cards = [
        {"start": 6.0, "end": 8.0, "source_start": None, "source_end": None, "text": "Yes."},
        {"start": 10.0, "end": 12.0, "source_start": None, "source_end": None, "text": "Yes."},
    ]
    entry = {
        "stage": "repair_applied",
        "reason": "accepted",
        "original_text": "Yes.",
        "proposed_text": "Yes!",
        "source_start": 6.0,
        "source_end": 8.0,
    }
    stem = _setup_episode(tmp_path, monkeypatch, cards, [entry])
    raw = [{**c, "original_text": c["text"], "episode": stem} for c in cards]
    assert review_apply.queued_card_indices(
        raw,
        [{"original_text": "Yes.", "proposed_text": "Yes!", "source_start": 6.0, "source_end": 8.0}],
    ) == {0}
    opened = rs.handle_episode(stem)
    assert opened["lines"][0]["queued"] is True and opened["lines"][1]["queued"] is False
    queued = opened["entries"][0]
    res = rs.handle_decide_batch(stem, [{"index": queued["index"], "id": queued["id"], "verdict": "accept"}])
    assert res["saved"] == 1 and not res["errors"], res
    decision = _store()["decisions"][0]
    assert decision.get("line_start") == 6.0
    assert rs.handle_episode(stem)["entries"] == []


# --- reviewer c1ce0c7 fix round: stale saved changes listed with Discard ---


def test_same_card_is_the_one_shared_card_comparison():
    episode = "/media/Test Show/Season 01/Test Show - S01E01"
    assert decisions.same_card(episode, "Yes.", 6.0, 8.0, episode, "  yes. ", 6.0, 8.0)
    assert not decisions.same_card(episode, "Yes.", 6.0, 8.0, episode, "Yes.", 6.0, 8.2)
    assert not decisions.same_card(episode, "Yes.", 6.0, 8.0, episode, "Yes.", 6.0, None)
    assert not decisions.same_card(episode, "Yes.", 6.0, 8.0, "", "Yes.", 6.0, 8.0)


def test_stale_card_correction_is_listed_with_discard_and_apply_records_current_work(tmp_path, monkeypatch):
    """F1: an old card ruling whose card shifted blocks with a stale row; Apply records the
    new correction, and Discard clears the stale row so the episode can be declared."""
    cards = [
        {"start": 6.0, "end": 8.0, "text": "Yes."},
        {"start": 10.0, "end": 12.0, "text": "No."},
    ]
    stem = _setup_episode(tmp_path, monkeypatch, cards, [])
    line = rs.handle_episode(stem)["lines"][0]
    assert rs.handle_lines(stem, [{"id": line["id"], "verdict": "correct", "text": "Yes, sir."}])["saved"] == 1
    _apply(stem)
    Path(stem + rs.CONF_SUFFIX).write_text(
        json.dumps([{"start": 6.0, "end": 8.2, "text": "Yes."}, {"start": 10.0, "end": 12.0, "text": "No."}])
    )
    opened = rs.handle_episode(stem)
    assert len(opened["stale_changes"]) == 1
    stale = opened["stale_changes"][0]
    assert stale["kind"] == "correction"
    assert stale["text"] == "Yes."
    assert (stale["line_start"], stale["line_end"]) == (6.0, 8.0)
    assert stale["saved_change"] == "Yes, sir."
    assert opened["review"]["can_declare"] is False
    assert "discard" in opened["review"]["blocked_reason"].lower()

    line = opened["lines"][0]
    assert rs.handle_lines(stem, [{"id": line["id"], "verdict": "correct", "text": "Yes, ma'am."}])["saved"] == 1
    applied = _apply(stem)
    assert applied["changed"] >= 1 and not applied.get("error"), applied
    again = rs.handle_episode(stem)
    assert [row["text"] for row in again["lines"]] == ["Yes, ma'am.", "No."]
    assert len(again["stale_changes"]) == 1 and again["stale_changes"][0]["id"] == stale["id"]
    assert again["review"]["can_declare"] is False
    assert "discard" in again["review"]["blocked_reason"].lower()
    assert "last apply" not in again["review"]["blocked_reason"].lower(), again["review"]

    status, payload = rs.route("POST", "/api/discard", {"stem": stem, "id": stale["id"]}, "fixture-token")
    assert status == 200 and payload["discarded"] is True, payload
    final = rs.handle_episode(stem)
    assert final["stale_changes"] == []
    assert final["review"]["can_declare"] is True, final["review"]
    assert rs.handle_declare(stem)["declared"] is True


def test_stale_removal_is_listed_with_discard_and_discarding_unblocks(tmp_path, monkeypatch):
    """F2: a removal whose card text changed is listed as stale, not under Removed lines,
    and Discard clears the blocker."""
    cards = [
        {"start": 6.0, "end": 8.0, "text": "Yes."},
        {"start": 10.0, "end": 12.0, "text": "No."},
    ]
    stem = _setup_episode(tmp_path, monkeypatch, cards, [])
    line = rs.handle_episode(stem)["lines"][0]
    assert rs.handle_lines(stem, [{"id": line["id"], "verdict": "remove", "reason": "lyrics"}])["saved"] == 1
    _apply(stem)
    Path(stem + rs.CONF_SUFFIX).write_text(
        json.dumps([{"start": 6.0, "end": 8.0, "text": "Yeah."}, {"start": 10.0, "end": 12.0, "text": "No."}])
    )
    opened = rs.handle_episode(stem)
    assert len(opened["stale_changes"]) == 1
    stale = opened["stale_changes"][0]
    assert opened["removals"][0]["id"] == stale["id"], "the page hides this row from Removed lines"
    assert stale["kind"] == "removal"
    assert stale["text"] == "Yes."
    assert (stale["line_start"], stale["line_end"]) == (6.0, 8.0)
    assert "removed" in stale["saved_change"]
    assert opened["review"]["can_declare"] is False
    assert "discard" in opened["review"]["blocked_reason"].lower()

    discarded = rs.handle_discard(stem, stale["id"])
    assert discarded["discarded"] is True and discarded["kind"] == "removal", discarded
    final = rs.handle_episode(stem)
    assert final["stale_changes"] == []
    assert final["review"]["can_declare"] is True, final["review"]
    assert rs.handle_declare(stem)["declared"] is True


def test_stale_pending_restore_is_listed_with_discard_and_discarding_unblocks(tmp_path, monkeypatch):
    """F2: an unmatched pending restore is recoverable through the stale list."""
    cards = [
        {"start": 6.0, "end": 8.0, "text": "Yes."},
        {"start": 10.0, "end": 12.0, "text": "No."},
    ]
    stem = _setup_episode(tmp_path, monkeypatch, cards, [])
    line = rs.handle_episode(stem)["lines"][0]
    assert rs.handle_lines(stem, [{"id": line["id"], "verdict": "remove", "reason": "lyrics"}])["saved"] == 1
    _apply(stem)
    removal = rs.handle_episode(stem)["removals"][0]
    assert rs.handle_restore(stem, removal["id"])["restored"] is True
    Path(stem + rs.CONF_SUFFIX).write_text(
        json.dumps([{"start": 6.2, "end": 8.2, "text": "Yes."}, {"start": 10.0, "end": 12.0, "text": "No."}])
    )
    applied = _apply(stem)
    assert applied["changed"] == 0 and applied["restores_unmatched"] == 1
    opened = rs.handle_episode(stem)
    assert len(opened["stale_changes"]) == 1
    stale = opened["stale_changes"][0]
    assert stale["kind"] == "restore"
    assert stale["text"] == "Yes."
    assert (stale["line_start"], stale["line_end"]) == (6.0, 8.0)
    assert stale["saved_change"] == "restore requested"
    assert opened["review"]["can_declare"] is False
    assert "discard" in opened["review"]["blocked_reason"].lower()

    discarded = rs.handle_discard(stem, stale["id"])
    assert discarded["discarded"] is True and discarded["kind"] == "restore", discarded
    final = rs.handle_episode(stem)
    assert final["stale_changes"] == []
    assert final["review"]["can_declare"] is True, final["review"]
    assert rs.handle_declare(stem)["declared"] is True


def test_declaration_stays_blocked_until_the_last_stale_change_is_discarded(tmp_path, monkeypatch):
    cards = [
        {"start": 6.0, "end": 8.0, "text": "Yes."},
        {"start": 10.0, "end": 12.0, "text": "No."},
    ]
    stem = _setup_episode(tmp_path, monkeypatch, cards, [])
    lines = rs.handle_episode(stem)["lines"]
    assert rs.handle_lines(stem, [{"id": lines[0]["id"], "verdict": "remove", "reason": "lyrics"}])["saved"] == 1
    remaining = rs.handle_episode(stem)["lines"][0]
    assert rs.handle_lines(stem, [{"id": remaining["id"], "verdict": "correct", "text": "No way."}])["saved"] == 1
    _apply(stem)
    Path(stem + rs.CONF_SUFFIX).write_text(
        json.dumps([{"start": 6.0, "end": 8.0, "text": "Yeah."}, {"start": 10.0, "end": 12.0, "text": "Nah."}])
    )
    opened = rs.handle_episode(stem)
    assert sorted(row["kind"] for row in opened["stale_changes"]) == ["correction", "removal"]
    assert opened["review"]["can_declare"] is False

    first, second = opened["stale_changes"]
    assert rs.handle_discard(stem, first["id"])["discarded"] is True
    middle = rs.handle_episode(stem)
    assert len(middle["stale_changes"]) == 1
    assert middle["review"]["can_declare"] is False
    assert "discard" in middle["review"]["blocked_reason"].lower()

    assert rs.handle_discard(stem, second["id"])["discarded"] is True
    final = rs.handle_episode(stem)
    assert final["stale_changes"] == []
    assert final["review"]["can_declare"] is True, final["review"]


def test_discard_refuses_an_active_or_unknown_saved_change(tmp_path, monkeypatch):
    cards = [{"start": 6.0, "end": 8.0, "text": "Yes."}]
    stem = _setup_episode(tmp_path, monkeypatch, cards, [])
    line = rs.handle_episode(stem)["lines"][0]
    assert rs.handle_lines(stem, [{"id": line["id"], "verdict": "correct", "text": "Yes, sir."}])["saved"] == 1
    active = _store()["card_rulings"][0]
    active_id = decisions.stale_change_id("correction", active)
    refused = rs.handle_discard(stem, active_id)
    assert refused["discarded"] is False and "no such stale" in refused["error"]
    assert len(_store()["card_rulings"]) == 1
    assert rs.handle_discard(stem, "not-a-stale-id")["discarded"] is False


# --- phase 2: M1-M4 ---


@pytest.mark.parametrize("stale_kind", ["correction", "removal"])
def test_discarding_an_unrelated_stale_change_keeps_review_applies_blocking_reverted_wide_decision(
    tmp_path, monkeypatch, stale_kind
):
    """M1: Discard only deletes the stale entry, never review_applies; can_declare follows
    the saved changes that still match a card compared with what was last applied."""
    cards = [
        {"start": 6.0, "end": 8.0, "text": "Yes."},
        {"start": 10.0, "end": 12.0, "text": "No."},
    ]
    entry = {
        "stage": "repair_applied",
        "reason": "accepted",
        "original_text": "No.",
        "proposed_text": "No!",
        "source_start": 10.0,
        "source_end": 12.0,
    }
    stem = _setup_episode(tmp_path, monkeypatch, cards, [entry])
    lines = rs.handle_episode(stem)["lines"]
    assert [line["queued"] for line in lines] == [False, True]
    if stale_kind == "correction":
        saved = rs.handle_lines(stem, [{"id": lines[0]["id"], "verdict": "correct", "text": "Yes, sir."}])
    else:
        saved = rs.handle_lines(stem, [{"id": lines[0]["id"], "verdict": "remove", "reason": "lyrics"}])
    assert saved["saved"] == 1 and not saved["errors"], saved

    queued = rs.handle_episode(stem)["entries"][0]
    decided = rs.handle_decide_batch(
        stem,
        [{"index": queued["index"], "id": queued["id"], "verdict": "correct", "text": "No way.", "line_start": 10.0}],
    )
    assert decided["saved"] == 1 and not decided.get("errors"), decided
    _apply(stem)
    assert "No way." in Path(stem + ".eng.dubtitles.srt").read_text()

    # The reviewer reverts Card 1 to "reject"; the old wording is still in the .srt.
    store = _store()
    store = decisions.record(store, "No.", "No!", "reject", episode=stem, line_start=10.0)
    assert decisions.save(store, "Test Show", decisions.DECISIONS_DIR)
    # The pipeline changes Card 0, making its saved change stale.
    Path(stem + rs.CONF_SUFFIX).write_text(
        json.dumps([{"start": 6.0, "end": 8.0, "text": "Yeah."}, {"start": 10.0, "end": 12.0, "text": "No."}])
    )
    opened = rs.handle_episode(stem)
    assert [row["kind"] for row in opened["stale_changes"]] == [stale_kind]
    assert opened["review"]["can_declare"] is False and "last Apply" in opened["review"]["blocked_reason"]

    discarded = rs.handle_discard(stem, opened["stale_changes"][0]["id"])
    assert discarded["discarded"] is True, discarded
    after = rs.handle_episode(stem)
    assert after["stale_changes"] == []
    assert KEY in (_store().get("review_applies") or {}), "Discard must never drop review_applies"
    assert after["review"]["can_declare"] is False
    assert "last Apply" in after["review"]["blocked_reason"]
    assert "No way." in Path(stem + ".eng.dubtitles.srt").read_text()

    applied = _apply(stem)
    assert applied["changed"] >= 1, applied
    srt = Path(stem + ".eng.dubtitles.srt").read_text()
    assert "No way." not in srt and "No." in srt
    assert rs.handle_episode(stem)["review"]["can_declare"] is True
    assert rs.handle_declare(stem)["declared"] is True


def test_repair_card_ruling_uses_the_shared_source_time_fallback_for_null_source_start(monkeypatch):
    """M2: explicit null source_start falls back to card start, matching mux."""
    import repair

    monkeypatch.setattr(repair, "DECISIONS_APPLY", True)
    store = decisions.record({}, "Yes.", "Yes!", "correct", text="Yes, sir.")
    queue = [
        {
            "resolved": True,
            "original_text": "Yes.",
            "proposed_text": "Yes!",
            "source_start": 6.0,
            "source_end": 8.0,
        }
    ]
    card = {"start": 6.0, "end": 8.0, "source_start": None, "source_end": None, "text": "Yes."}
    ruling = repair._card_ruling(card, store, "/media/Test Show/Season 01/Test Show - S01E01", queue)
    assert ruling is not None and ruling["text"] == "Yes, sir."


def test_stale_change_blocker_uses_singular_and_plural_grammar(tmp_path, monkeypatch):
    """M3: one stale change is 'matches', several are 'match'."""
    cards = [{"start": 6.0, "end": 8.0, "text": "Yes."}]
    stem = _setup_episode(tmp_path, monkeypatch, cards, [])
    line = rs.handle_episode(stem)["lines"][0]
    assert rs.handle_lines(stem, [{"id": line["id"], "verdict": "correct", "text": "Yes, sir."}])["saved"] == 1
    _apply(stem)
    Path(stem + rs.CONF_SUFFIX).write_text(json.dumps([{"start": 6.0, "end": 8.0, "text": "Yeah."}]))
    opened = rs.handle_episode(stem)
    assert "1 stale saved change no longer matches a card" in opened["review"]["blocked_reason"]

    record = _store()["review_records"][KEY]
    state = rs._review_state({"stale_changes": [{"id": "a"}, {"id": "b"}]}, record, 0, None)
    assert "2 stale saved changes no longer match a card" in state["blocked_reason"]


def test_removing_a_corrected_card_drops_its_superseded_correction(tmp_path, monkeypatch):
    """M4: a removal on a card supersedes any earlier correction on that same card."""
    cards = [
        {"start": 6.0, "end": 8.0, "text": "Yes."},
        {"start": 10.0, "end": 12.0, "text": "No."},
    ]
    stem = _setup_episode(tmp_path, monkeypatch, cards, [])
    lines = rs.handle_episode(stem)["lines"]
    assert rs.handle_lines(stem, [{"id": lines[0]["id"], "verdict": "correct", "text": "Yes, sir."}])["saved"] == 1
    lines = rs.handle_episode(stem)["lines"]
    removed = rs.handle_lines(stem, [{"id": lines[0]["id"], "verdict": "remove", "reason": "lyrics"}])
    assert removed["saved"] == 1 and not removed["errors"], removed
    store = _store()
    assert not [entry for entry in store.get("card_rulings", []) if decisions._same_episode(entry.get("episode", ""), stem)]
    opened = rs.handle_episode(stem)
    assert [line["text"] for line in opened["lines"]] == ["No."]
    assert opened["stale_changes"] == []

    removal = opened["removals"][0]
    assert rs.handle_restore(stem, removal["id"])["restored"] is True
    restored = rs.handle_episode(stem)
    assert [line["text"] for line in restored["lines"]] == ["Yes.", "No."]
    assert restored["stale_changes"] == []


def test_removing_a_corrected_card_leaves_only_the_removal_stale_after_a_pipeline_change(tmp_path, monkeypatch):
    """M4: after a card change the superseded correction is gone, not listed as a second stale row."""
    cards = [
        {"start": 6.0, "end": 8.0, "text": "Yes."},
        {"start": 10.0, "end": 12.0, "text": "No."},
    ]
    stem = _setup_episode(tmp_path, monkeypatch, cards, [])
    lines = rs.handle_episode(stem)["lines"]
    assert rs.handle_lines(stem, [{"id": lines[0]["id"], "verdict": "correct", "text": "Yes, sir."}])["saved"] == 1
    lines = rs.handle_episode(stem)["lines"]
    assert rs.handle_lines(stem, [{"id": lines[0]["id"], "verdict": "remove", "reason": "lyrics"}])["saved"] == 1
    _apply(stem)
    Path(stem + rs.CONF_SUFFIX).write_text(
        json.dumps([{"start": 6.0, "end": 8.0, "text": "Yeah."}, {"start": 10.0, "end": 12.0, "text": "No."}])
    )
    opened = rs.handle_episode(stem)
    assert [row["kind"] for row in opened["stale_changes"]] == ["removal"]


def test_removing_a_corrected_card_after_apply_blocks_until_applied_again(tmp_path, monkeypatch):
    """Unified rule: the current removal replaces the applied correction in the comparison."""
    cards = [
        {"start": 6.0, "end": 8.0, "text": "Yes."},
        {"start": 10.0, "end": 12.0, "text": "No."},
    ]
    stem = _setup_episode(tmp_path, monkeypatch, cards, [])
    line = rs.handle_episode(stem)["lines"][0]
    assert rs.handle_lines(stem, [{"id": line["id"], "verdict": "correct", "text": "Yes, sir."}])["saved"] == 1
    _apply(stem)
    line = rs.handle_episode(stem)["lines"][0]
    assert rs.handle_lines(stem, [{"id": line["id"], "verdict": "remove", "reason": "lyrics"}])["saved"] == 1
    opened = rs.handle_episode(stem)
    assert opened["review"]["can_declare"] is False
    assert "last Apply" in opened["review"]["blocked_reason"]
    _apply(stem)
    assert rs.handle_episode(stem)["review"]["can_declare"] is True
    assert rs.handle_declare(stem)["declared"] is True


def test_a_later_show_wide_correction_on_a_card_blocks_until_applied(tmp_path, monkeypatch):
    """Unified rule: a show-wide edit that still matches a card counts as a saved change."""
    cards = [{"start": 6.0, "end": 8.0, "text": "Yes."}]
    stem = _setup_episode(tmp_path, monkeypatch, cards, [])
    line = rs.handle_episode(stem)["lines"][0]
    assert rs.handle_lines(stem, [{"id": line["id"], "verdict": "correct", "text": "Yes, sir."}])["saved"] == 1
    _apply(stem)
    store = _store()
    store = decisions.record(store, "Yes.", "Yes!", "correct", text="Yes, ma'am.", episode=stem, line_start=6.0)
    assert decisions.save(store, "Test Show", decisions.DECISIONS_DIR)
    opened = rs.handle_episode(stem)
    # The card-scoped ruling wins over the show-wide edit, so the effective saved change is unchanged.
    assert [row["text"] for row in opened["lines"]] == ["Yes, sir."]
    assert opened["review"]["can_declare"] is True

    # Without a card-scoped ruling, the show-wide edit is a new saved change and needs Apply.
    cards2 = [{"start": 6.0, "end": 8.0, "text": "No."}]
    stem2 = _setup_episode(tmp_path / "two", monkeypatch, cards2, [])
    _apply(stem2)
    store = _store()
    store = decisions.record(store, "No.", "No!", "correct", text="No way.", episode=stem2, line_start=6.0)
    assert decisions.save(store, "Test Show", decisions.DECISIONS_DIR)
    opened = rs.handle_episode(stem2)
    assert [row["text"] for row in opened["lines"]] == ["No way."]
    assert opened["review"]["can_declare"] is False
    assert "last Apply" in opened["review"]["blocked_reason"]
    _apply(stem2)
    assert rs.handle_episode(stem2)["review"]["can_declare"] is True


def test_line_actions_refuse_a_damaged_store_and_leave_it_untouched(episode):
    """#355 + #270: a card ruling write must not overwrite a damaged store."""
    line = rs.handle_episode(episode)["lines"][1]
    store_path = Path(decisions.DECISIONS_DIR) / "Test Show.json"
    store_path.parent.mkdir(parents=True, exist_ok=True)
    raw = b'{"show": "Test Show", "card_rulings": [{"orig": "alpha"'
    store_path.write_bytes(raw)

    res = rs.handle_lines(episode, [{"id": line["id"], "verdict": "correct", "text": "The ferry departs at dawn."}])

    assert res.get("error") and res.get("saved", 0) == 0, res
    assert store_path.read_bytes() == raw


def test_restore_refuses_a_damaged_store_and_names_it(episode):
    """#355 + #270: a removal/restore write refuses a damaged store instead of acting on {}."""
    line = rs.handle_episode(episode)["lines"][1]
    removed = rs.handle_lines(episode, [{"id": line["id"], "verdict": "remove", "reason": "lyrics"}])
    assert removed["saved"] == 1 and not removed["errors"], removed
    removal_id = rs.handle_episode(episode)["removals"][0]["id"]
    store_path = Path(decisions.DECISIONS_DIR) / "Test Show.json"
    raw = store_path.read_bytes()[:25]
    store_path.write_bytes(raw)

    res = rs.handle_restore(episode, removal_id)

    assert not res.get("restored")
    assert "decision store" in res.get("error", "").lower(), res
    assert store_path.read_bytes() == raw


def test_apply_refuses_a_damaged_store_before_writing(episode, monkeypatch):
    """#355 + #270: an Apply record write must not overwrite a damaged store."""
    store_path = Path(decisions.DECISIONS_DIR) / "Test Show.json"
    store_path.parent.mkdir(parents=True, exist_ok=True)
    raw = b'{"show": "Test Show", "review_applies": {'
    store_path.write_bytes(raw)
    called = []
    monkeypatch.setattr(
        rs.review_apply,
        "apply_episode",
        lambda *a, **k: called.append(1) or {"changed": 1, "_review_apply": {"signature": "s"}},
    )

    res = rs.handle_apply(episode)

    assert res.get("error"), res
    assert not called, "a damaged store must refuse before applying from an empty store"
    assert store_path.read_bytes() == raw
