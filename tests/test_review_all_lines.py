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


def _setup_episode(tmp_path, monkeypatch, cards, queue):
    show = tmp_path / "media" / "Test Show"
    season = show / "Season 01"
    season.mkdir(parents=True)
    stem = str(season / "Test Show - S01E01")
    Path(stem + ".mkv").write_bytes(b"fixture")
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
        lambda path, *a, **k: (decisions.load("Test Show", decisions.DECISIONS_DIR), "Test Show"),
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

    # A pipeline card change invalidates the Apply record even while no .srt is present.
    rows = json.loads(Path(episode + rs.CONF_SUFFIX).read_text())
    rows[2]["text"] = "Bring the lantern now."
    Path(episode + rs.CONF_SUFFIX).write_text(json.dumps(rows))
    opened = rs.handle_episode(episode)
    assert opened["review"]["can_declare"] is False
    assert "last Apply" in opened["review"]["blocked_reason"]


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


def test_a_queue_correction_still_applies_show_wide_to_identical_lines(tmp_path, monkeypatch):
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
    assert [line["text"] for line in rs.handle_episode(stem)["lines"]] == ["Yes, sir.", "Yes, sir."]
    assert [line["text"] for line in rs.handle_episode(sibling)["lines"]] == ["Yes, sir.", "Yes, sir."]
    applied = _apply(stem)
    assert applied["changed"] == 2, applied
    srt = Path(stem + ".eng.dubtitles.srt").read_text()
    assert srt.count("Yes, sir.") == 2, srt
    # Queue verdicts stay show-wide, so applying the other episode carries the same correction.
    applied_sibling = _apply(sibling)
    assert applied_sibling["changed"] == 2, applied_sibling
    sibling_srt = Path(sibling + ".eng.dubtitles.srt").read_text()
    assert sibling_srt.count("Yes, sir.") == 2, sibling_srt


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
        all_lines=True,
    )
    # Only the occurrence resolver may see the card-scoped entry, never the show-wide readers.
    assert decisions.corrected_text(store, "Yes.") is None
    assert decisions.forced_text(store, "Yes.") is None
    assert decisions.lookup(store, "Yes.", "Yes.") is None
    assert decisions.for_orig(store, "Yes.", include_card_scoped=False) == []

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
