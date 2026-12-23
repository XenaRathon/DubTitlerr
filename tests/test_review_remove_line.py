"""Story #234: remove one subtitle line in one episode, and why a save was refused.

Removal is a verdict with an optional reason kept in the audit trail. It is scoped to one
episode and one line occurrence so the same text elsewhere keeps its card, and replacing
the verdict with another one restores the line. Older stores and verdicts must keep working.
"""

import json
import os

import pytest

import decisions
import review_apply
import review_server
import unresolved

CONF = ".dubtitles.conf.json"
SRT = ".eng.dubtitles.srt"
STAMP = ".dubtitles.done"


def _muxed(tmp_path, name, rows):
    stem = str(tmp_path / name)
    with open(stem + CONF, "w", encoding="utf-8") as f:
        json.dump(rows, f)
    with open(stem + STAMP, "w", encoding="utf-8") as f:
        json.dump({"muxed": True, "version": 7}, f)
    return stem


def _cues(path):
    out = []
    for block in open(path, encoding="utf-8").read().strip().split("\n\n"):
        lines = block.split("\n")
        out.append((lines[1], "\n".join(lines[2:])))
    return out


def _episode_with_queue(tmp_path, monkeypatch, name="ep1", text="sing along"):
    (tmp_path / name).mkdir(parents=True, exist_ok=True)
    stem = _muxed(
        tmp_path / name,
        "ep",
        [
            {"start": 0.0, "end": 2.0, "text": text},
            {"start": 2.0, "end": 4.0, "text": "keep this line"},
        ],
    )
    unresolved.record(stem, "repair_applied", "accepted", original_text=text, proposed_text=text.title() + ".")
    return stem


def test_a_remove_verdict_is_episode_scoped_and_keeps_reason_and_note_in_the_audit_trail():
    store = decisions.record(
        {},
        "sing along",
        "Sing along.",
        "remove",
        episode="ep1",
        line_start=4.0,
        line_end=6.0,
        reason="lyrics",
        note="closing song",
    )

    removed = decisions.removals_for(store, "ep1")
    assert len(removed) == 1
    entry = removed[0]
    assert entry["verdict"] == "remove"
    assert entry["episode"] == "ep1"
    assert entry["orig"] == decisions.key("sing along")
    assert entry["proposed"] == decisions.key("Sing along.")
    assert entry["line_start"] == 4.0 and entry["line_end"] == 6.0
    assert entry["reason"] == "lyrics" and entry["note"] == "closing song"
    assert "at" in entry
    assert decisions.removals_for(store, "/other/ep2") == []
    assert decisions.lookup(store, "sing along", "Sing along.") is None
    assert store.get("decisions", []) == []

    # Changing the reason on the same line replaces its audit entry instead of duplicating it.
    store = decisions.record(
        store,
        "sing along",
        "Sing along.",
        "remove",
        episode="ep1",
        line_start=4.0,
        line_end=6.0,
        reason="unintelligible",
        note="revised note",
    )
    removed = decisions.removals_for(store, "ep1")
    assert len(removed) == 1
    assert removed[0]["reason"] == "unintelligible" and removed[0]["note"] == "revised note"


def test_a_remove_verdict_requires_an_episode():
    store = decisions.record({}, "sing along", "Sing along.", "remove", reason="lyrics")
    assert store.get("removals", []) == []
    assert store.get("decisions", []) == []


def test_a_removed_line_is_absent_from_the_rebuilt_srt_and_same_text_elsewhere_is_untouched(tmp_path):
    rows = [
        {"start": 0.0, "end": 2.0, "text": "sing along"},
        {"start": 2.0, "end": 4.0, "text": "keep this line"},
        {"start": 4.0, "end": 6.0, "text": "sing along"},
    ]
    ep1 = _muxed(tmp_path, "ep1", rows)
    ep2 = _muxed(tmp_path, "ep2", rows)
    store = decisions.record(
        {},
        "sing along",
        "Sing along.",
        "remove",
        episode=ep1,
        line_start=4.0,
        line_end=6.0,
        reason="lyrics",
    )

    res = review_apply.apply_episode(ep1, store, apply=True)

    assert res["changed"] == 1
    assert _cues(ep1 + SRT) == [
        ("00:00:00,000 --> 00:00:02,000", "sing along"),
        ("00:00:02,000 --> 00:00:04,000", "keep this line"),
    ]
    assert not os.path.exists(ep1 + STAMP)

    # The exact same text at the same timing in another episode is not judged by this removal.
    res2 = review_apply.apply_episode(ep2, store, apply=True)
    assert res2["changed"] == 0
    assert os.path.exists(ep2 + STAMP)


def test_a_removed_line_is_restored_by_recording_another_verdict(tmp_path):
    rows = [
        {"start": 0.0, "end": 2.0, "text": "sing along"},
        {"start": 2.0, "end": 4.0, "text": "keep this line"},
    ]
    stem = _muxed(tmp_path, "ep_restore", rows)
    store = decisions.record(
        {}, "sing along", "Sing along.", "remove", episode=stem, line_start=0.0, line_end=2.0, reason="lyrics"
    )
    review_apply.apply_episode(stem, store, apply=True)
    assert _cues(stem + SRT) == [("00:00:02,000 --> 00:00:04,000", "keep this line")]

    store = decisions.record(store, "sing along", "Sing along.", "reject", episode=stem)
    assert decisions.removals_for(store, stem) == []
    res = review_apply.apply_episode(stem, store, apply=True)

    assert res["changed"] >= 1
    assert _cues(stem + SRT) == [
        ("00:00:00,000 --> 00:00:02,000", "sing along"),
        ("00:00:02,000 --> 00:00:04,000", "keep this line"),
    ]


def test_recording_a_verdict_in_another_episode_keeps_this_episodes_removal():
    store = decisions.record(
        {}, "sing along", "Sing along.", "remove", episode="/tmp/ep1", line_start=4.0, line_end=6.0, reason="lyrics"
    )
    store = decisions.record(store, "sing along", "Sing along.", "reject", episode="/tmp/ep2")

    assert len(decisions.removals_for(store, "/tmp/ep1")) == 1
    assert decisions.removals_for(store, "/tmp/ep2") == []


def test_older_stores_without_removals_keep_working(tmp_path):
    rows = [{"start": 0.0, "end": 2.0, "text": "I saw spondum"}]
    stem = _muxed(tmp_path, "ep_old", rows)
    old = {"decisions": [{"orig": decisions.key("I saw spondum"), "proposed": decisions.key("I saw Spandam"), "verdict": "reject"}]}

    assert decisions.removals_for(old, stem) == []
    assert review_apply.apply_episode(stem, old, apply=True)["changed"] == 1


def _server_episode(tmp_path, monkeypatch, name="ep1", text="sing along"):
    decisions_dir = tmp_path / "decisions"
    decisions_dir.mkdir(exist_ok=True)
    monkeypatch.setattr(decisions, "DECISIONS_DIR", str(decisions_dir))
    monkeypatch.setattr(review_server, "show_for", lambda p: "Show")
    monkeypatch.setattr(review_server, "_resolve", lambda stem: stem)
    monkeypatch.setattr(review_server, "_QUEUE_CACHE", {})
    monkeypatch.setattr(review_server, "_QUEUE_MTIME", {})
    stem = _episode_with_queue(tmp_path, monkeypatch, name=name, text=text)
    return stem, decisions_dir


def test_the_review_queue_offers_remove_and_records_it_for_this_episode_only(tmp_path, monkeypatch):
    ep1, decisions_dir = _server_episode(tmp_path, monkeypatch, name="ep1")
    ep2, _ = _server_episode(tmp_path, monkeypatch, name="ep2")
    monkeypatch.setattr(review_server, "known_stems", lambda: [ep1, ep2])

    entries1 = review_server.handle_episode(ep1)["entries"]
    assert entries1 and "remove" in entries1[0]["offered"]
    entry1 = entries1[0]
    res = review_server.handle_decide_batch(
        ep1,
        [
            {
                "index": entry1["index"],
                "id": entry1["id"],
                "verdict": "remove",
                "reason": "lyrics",
                "note": "opening song",
                "line_start": entry1["starts"][0],
            }
        ],
    )
    assert res["saved"] == 1 and not res["errors"]

    store = decisions.load("Show", str(decisions_dir))
    removed = decisions.removals_for(store, ep1)
    assert len(removed) == 1 and removed[0]["reason"] == "lyrics" and removed[0]["note"] == "opening song"
    assert removed[0]["line_start"] == 0.0
    assert store.get("decisions", []) == [], "a removal never becomes a show-wide text verdict"
    assert unresolved.items(ep1)[0]["resolved"] is True
    assert review_server.handle_episode(ep1)["entries"] == []
    assert review_server.handle_episode(ep2)["entries"], "the same text in another episode stays reviewable"


def test_the_shared_list_does_not_offer_remove_because_it_is_show_wide(tmp_path, monkeypatch):
    ep1, _ = _server_episode(tmp_path, monkeypatch, name="ep1")
    ep2, _ = _server_episode(tmp_path, monkeypatch, name="ep2")
    monkeypatch.setattr(review_server, "known_stems", lambda: [ep1, ep2])

    pairs = review_server.handle_shared()["pairs"]
    assert len(pairs) == 1
    assert "remove" not in pairs[0]["offered"]
    res = review_server.handle_shared_decide([{"id": pairs[0]["id"], "verdict": "remove", "reason": "lyrics"}])
    assert res["saved"] == 0 and "not offered" in res["errors"][0]["error"]
