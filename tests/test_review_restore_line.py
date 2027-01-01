"""Restore a line removed with the `remove` verdict, from the review page or API."""

import json
import os
import shutil

import pytest

import decisions
import review_apply
import review_server
import unresolved

CONF = ".dubtitles.conf.json"
SRT = ".eng.dubtitles.srt"
STAMP = ".dubtitles.done"


@pytest.fixture(autouse=True)
def _library_root_env(tmp_path, monkeypatch):
    monkeypatch.setenv("MERGE_ROOTS", str(tmp_path))


def _muxed(tmp_path, name, rows):
    stem = str(tmp_path / name)
    with open(stem + CONF, "w", encoding="utf-8") as f:
        json.dump(rows, f)
    with open(stem + STAMP, "w", encoding="utf-8") as f:
        json.dump({"muxed": True, "version": 7, "size": 1, "mtime": 1.0}, f)
    return stem


def _cues(path):
    out = []
    for block in open(path, encoding="utf-8").read().strip().split("\n\n"):
        lines = block.split("\n")
        out.append((lines[1], "\n".join(lines[2:])))
    return out


def test_restore_removes_named_removal_adds_no_text_verdict_and_keeps_its_twin():
    stem = "/media/Show/Season 1/Episode 01"
    store = decisions.record(
        {}, "sing along", "Sing along.", "remove", episode=stem, line_start=0.0, line_end=2.0, reason="lyrics"
    )
    store = decisions.record(
        store, "sing along", "Sing along.", "remove", episode=stem, line_start=5.0, line_end=7.0, reason="lyrics"
    )
    first, second = decisions.removals_for(store, stem)
    rid = decisions.removal_id(first)
    assert rid and rid == decisions.removal_id(first)
    assert rid != decisions.removal_id(second)

    restored = decisions.restore_removal(store, stem, rid)

    assert restored is first or restored == first
    remaining = decisions.removals_for(store, stem)
    assert [r["line_start"] for r in remaining] == [5.0]
    assert store.get("decisions", []) == [], "a restore must add no text verdict the user did not choose"
    assert decisions.lookup(store, "sing along", "Sing along.") is None
    pending = decisions.restores_for(store, stem)
    assert len(pending) == 1 and pending[0]["line_start"] == 0.0

    before = json.dumps(store, sort_keys=True)
    assert decisions.restore_removal(store, stem, rid) is None, "a repeated restore changes nothing"
    assert json.dumps(store, sort_keys=True) == before


def test_restoring_another_episodes_removal_changes_nothing():
    store = decisions.record({}, "sing along", "Sing along.", "remove", episode="/media/Show/Season 1/Episode 01", line_start=0.0)
    rid = decisions.removal_id(decisions.removals_for(store, "/media/Show/Season 1/Episode 01")[0])

    assert decisions.restore_removal(store, "/media/Show/Season 1/Episode 02", rid) is None
    assert len(decisions.removals_for(store, "/media/Show/Season 1/Episode 01")) == 1
    assert decisions.restores_for(store, "/media/Show/Season 1/Episode 02") == []


def test_apply_after_restore_brings_the_line_back_and_keeps_the_twin_removed(tmp_path):
    rows = [
        {"start": 0.0, "end": 2.0, "text": "sing along"},
        {"start": 2.0, "end": 4.0, "text": "keep this line"},
        {"start": 5.0, "end": 7.0, "text": "sing along"},
    ]
    stem = _muxed(tmp_path, "ep_twin", rows)
    store = decisions.record(
        {}, "sing along", "Sing along.", "remove", episode=stem, line_start=0.0, line_end=2.0, reason="lyrics"
    )
    store = decisions.record(
        store, "sing along", "Sing along.", "remove", episode=stem, line_start=5.0, line_end=7.0, reason="lyrics"
    )
    rid = decisions.removal_id(decisions.removals_for(store, stem)[0])

    assert decisions.restore_removal(store, stem, rid)
    res = review_apply.apply_episode(stem, store, apply=True)

    assert res["restored"] == 1
    assert res["removed"] == 1
    assert _cues(stem + SRT) == [
        ("00:00:00,000 --> 00:00:02,000", "sing along"),
        ("00:00:02,000 --> 00:00:04,000", "keep this line"),
    ]
    assert decisions.restores_for(store, stem) == [], "the successful apply consumes the pending restore"
    assert [r["line_start"] for r in decisions.removals_for(store, stem)] == [5.0]


def test_restoring_the_only_removal_makes_apply_write_even_with_no_text_verdict(tmp_path):
    """review_apply writes nothing when no card counts as changed; a restore must count."""
    rows = [
        {"start": 0.0, "end": 2.0, "text": "sing along"},
        {"start": 2.0, "end": 4.0, "text": "keep this line"},
    ]
    stem = _muxed(tmp_path, "ep_only", rows)
    store = decisions.record(
        {}, "sing along", "Sing along.", "remove", episode=stem, line_start=0.0, line_end=2.0, reason="lyrics"
    )
    rid = decisions.removal_id(decisions.removals_for(store, stem)[0])
    assert decisions.restore_removal(store, stem, rid)

    res = review_apply.apply_episode(stem, store, apply=True)

    assert res["changed"] == 1 and res["restored"] == 1
    assert _cues(stem + SRT) == [
        ("00:00:00,000 --> 00:00:02,000", "sing along"),
        ("00:00:02,000 --> 00:00:04,000", "keep this line"),
    ]
    second = review_apply.apply_episode(stem, store, apply=True)
    assert second["changed"] == 0


def _server_episode(tmp_path, monkeypatch, name="ep1", rows=None):
    ddir = tmp_path / "decisions"
    ddir.mkdir(exist_ok=True)
    monkeypatch.setattr(decisions, "DECISIONS_DIR", str(ddir))
    monkeypatch.setattr(review_server, "show_for", lambda p: "Show")
    monkeypatch.setattr(review_server, "known_stems", lambda: [stem])
    monkeypatch.setattr(review_server, "_QUEUE_CACHE", {})
    monkeypatch.setattr(review_server, "_QUEUE_MTIME", {})
    rows = rows or [
        {"start": 0.0, "end": 2.0, "text": "sing along"},
        {"start": 2.0, "end": 4.0, "text": "keep this line"},
    ]
    stem = _muxed(tmp_path, name, rows)
    unresolved.record(stem, "repair_applied", "accepted", original_text="sing along", proposed_text="Sing along.")
    return stem, ddir


def test_a_removal_only_episode_is_found_opened_and_restored_without_pending_counts(tmp_path, monkeypatch):
    stem, ddir = _server_episode(tmp_path, monkeypatch)
    entry = review_server.handle_episode(stem)["entries"][0]
    saved = review_server.handle_decide_batch(
        stem,
        [{"index": entry["index"], "id": entry["id"], "verdict": "remove", "reason": "lyrics", "line_start": 0.0}],
    )
    assert saved["saved"] == 1 and not saved["errors"]

    # Reload: the queue no longer holds an open line, but the removal still has to be reachable.
    listings = review_server.handle_index()["episodes"]
    assert len(listings) == 1
    row = listings[0]
    assert row["name"] == "ep1"
    assert (row["pending"], row["admitted"], row["refused"]) == (0, 0, 0)
    assert row["removed"] == 1

    opened = review_server.handle_episode(stem)
    assert opened["entries"] == []
    assert len(opened["removals"]) == 1
    removal = opened["removals"][0]
    assert removal["text"] == "sing along" and removal["line_start"] == 0.0
    assert removal["reason"] == "lyrics" and removal["id"]

    res = review_server.handle_restore(stem, removal["id"])

    assert res == {"restored": True, "show": "Show", "id": removal["id"]}
    store = decisions.load("Show", str(ddir))
    assert decisions.removals_for(store, stem) == []
    assert store.get("decisions", []) == []
    assert len(decisions.restores_for(store, stem)) == 1
    assert review_server.handle_episode(stem)["removals"] == []


def _apply_episode_layout(tmp_path, monkeypatch):
    root = tmp_path / "Anime"
    folder = root / "Show" / "Season 1"
    folder.mkdir(parents=True)
    stem = str(folder / "Show - S01E01")
    video = folder / "Show - S01E01.mkv"
    video.write_bytes(b"fixture")
    with open(stem + STAMP, "w", encoding="utf-8") as f:
        json.dump({"muxed": True, "version": 7, "size": 1, "mtime": 1.0}, f)
    rows = [
        {"start": 0.0, "end": 2.0, "text": "sing along"},
        {"start": 2.0, "end": 4.0, "text": "keep this line"},
    ]
    with open(stem + CONF, "w", encoding="utf-8") as f:
        json.dump(rows, f)
    ddir = tmp_path / "decisions"
    ddir.mkdir(exist_ok=True)
    rdir = tmp_path / "requests"
    monkeypatch.setattr(decisions, "DECISIONS_DIR", str(ddir))
    monkeypatch.setattr(review_server, "ROOTS", [str(root)])
    monkeypatch.setattr(review_server, "known_stems", lambda: [stem])
    monkeypatch.setattr(review_server, "show_for", lambda p: "Show")
    monkeypatch.setattr(review_server, "_QUEUE_CACHE", {})
    monkeypatch.setattr(review_server, "_QUEUE_MTIME", {})
    monkeypatch.setattr(
        decisions,
        "decisions_for",
        lambda path, *a, **k: (decisions.load("Show", str(ddir)), "Show"),
    )
    monkeypatch.setenv("ANIME_ROOT", str(root))
    monkeypatch.setenv("REQUESTS_DIR", str(rdir))
    store = decisions.record(
        {}, "sing along", "Sing along.", "remove", episode=stem, line_start=0.0, line_end=2.0, reason="lyrics"
    )
    assert decisions.save(store, "Show", str(ddir))
    return root, stem, video, ddir, rdir


def test_the_classic_pages_also_list_a_removal_and_offer_restore(tmp_path, monkeypatch):
    stem, _ddir = _server_episode(tmp_path, monkeypatch)
    entry = review_server.handle_episode(stem)["entries"][0]
    saved = review_server.handle_decide_batch(
        stem,
        [{"index": entry["index"], "id": entry["id"], "verdict": "remove", "reason": "lyrics", "line_start": 0.0}],
    )
    assert saved["saved"] == 1 and not saved["errors"]
    removal = review_server.handle_episode(stem)["removals"][0]
    page = review_server.render_page(stem)
    assert "Removed lines" in page and removal["text"] in page and removal["id"] in page
    assert "button" in page and "restore" in page
    index_page = review_server.render_page()
    assert 'data-rem="1"' in index_page and "ep1" in index_page


def test_remove_apply_deliver_restore_apply_brings_the_line_back_drops_stamp_and_queues(tmp_path, monkeypatch):
    _root, stem, _video, ddir, rdir = _apply_episode_layout(tmp_path, monkeypatch)
    first = review_server.handle_apply(stem)
    assert first["removed"] == 1 and first["stamp_dropped"] is True and first["queued"] is True, first
    assert _cues(stem + SRT) == [("00:00:02,000 --> 00:00:04,000", "keep this line")]

    # "Deliver": the merge pass writes the new stamp and removes the loose sidecar.
    os.remove(stem + SRT)
    with open(stem + STAMP, "w", encoding="utf-8") as f:
        json.dump({"muxed": True, "version": 7, "size": 1, "mtime": 1.0}, f)
    shutil.rmtree(rdir, ignore_errors=True)

    rid = review_server.handle_episode(stem)["removals"][0]["id"]
    assert review_server.handle_restore(stem, rid)["restored"] is True

    applied = review_server.handle_apply(stem)
    assert applied["changed"] == 1 and applied["restored"] == 1, applied
    assert applied["stamp_dropped"] is True and applied["queued"] is True, applied
    assert _cues(stem + SRT) == [
        ("00:00:00,000 --> 00:00:02,000", "sing along"),
        ("00:00:02,000 --> 00:00:04,000", "keep this line"),
    ]
    assert not os.path.exists(stem + STAMP)
    assert list(rdir.glob("*.json")), "a rebuild was queued"
    on_disk = decisions.load("Show", str(ddir))
    assert decisions.restores_for(on_disk, stem) == [], "the store persists the consumed restore"
    assert decisions.removals_for(on_disk, stem) == []


def test_a_pending_restore_survives_restart_and_a_failed_apply(tmp_path, monkeypatch):
    _root, stem, video, ddir, _rdir = _apply_episode_layout(tmp_path, monkeypatch)
    rid = decisions.removal_id(decisions.removals_for(decisions.load("Show", str(ddir)), stem)[0])
    assert review_server.handle_restore(stem, rid)["restored"] is True

    # A failed Apply: the loose subtitle is older than the video, so apply refuses before writing.
    os.remove(stem + STAMP)
    with open(stem + SRT, "w", encoding="utf-8") as f:
        f.write("1\n00:00:02,000 --> 00:00:04,000\nkeep this line\n\n")
    os.utime(stem + SRT, (1000, 1000))
    os.utime(video, (2000, 2000))
    failed = review_server.handle_apply(stem)
    assert "older than the video" in (failed.get("error") or ""), failed
    reloaded = decisions.load("Show", str(ddir))
    assert len(decisions.restores_for(reloaded, stem)) == 1, "the failed apply must not consume the restore"
    assert not os.path.exists(stem + SRT) or "sing along" not in open(stem + SRT, encoding="utf-8").read()

    target_video = video
    os.remove(stem + SRT)
    with open(stem + STAMP, "w", encoding="utf-8") as f:
        json.dump({"muxed": True, "version": 7, "size": 1, "mtime": 1.0}, f)
    # Fresh video is present and no stale sidecar remains; the retry reads the store from disk again.
    assert os.path.getmtime(target_video) > 0
    retried = review_server.handle_apply(stem)
    assert retried["changed"] == 1 and retried["restored"] == 1, retried
    assert _cues(stem + SRT) == [
        ("00:00:00,000 --> 00:00:02,000", "sing along"),
        ("00:00:02,000 --> 00:00:04,000", "keep this line"),
    ]
    after = decisions.load("Show", str(ddir))
    assert decisions.restores_for(after, stem) == []


def test_removed_lines_normalizes_corrupt_line_starts_before_sorting(tmp_path, monkeypatch):
    stem, ddir = _server_episode(tmp_path, monkeypatch)
    store = {
        "removals": [
            {
                "episode": stem,
                "verdict": "remove",
                "orig": "bad line",
                "proposed": "Bad line.",
                "line_start": "bad",
                "line_end": "also bad",
                "reason": "",
            },
            {
                "episode": stem,
                "verdict": "remove",
                "orig": "zero line",
                "proposed": "Zero line.",
                "line_start": 0.0,
                "line_end": 2.0,
                "reason": "",
            },
        ]
    }
    assert decisions.save(store, "Show", str(ddir))

    opened = review_server.handle_episode(stem)

    assert [(row["line_start"], row["line_end"]) for row in opened["removals"]] == [
        (0.0, 2.0),
        (None, None),
    ]


def test_a_removal_only_or_restoring_episode_keeps_its_season_open_without_js(tmp_path, monkeypatch):
    stem, _ddir = _server_episode(tmp_path, monkeypatch)
    entry = review_server.handle_episode(stem)["entries"][0]
    saved = review_server.handle_decide_batch(
        stem,
        [{"index": entry["index"], "id": entry["id"], "verdict": "remove", "reason": "lyrics", "line_start": 0.0}],
    )
    assert saved["saved"] == 1 and not saved["errors"]

    def season_tag(page):
        return page.split("<details class=season", 1)[1].split(">", 1)[0]

    removal = review_server.handle_episode(stem)["removals"][0]
    assert " open" in season_tag(review_server.render_page())

    assert review_server.handle_restore(stem, removal["id"])["restored"] is True
    assert " open" in season_tag(review_server.render_page())
