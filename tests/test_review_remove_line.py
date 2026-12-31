"""Story #234: remove one subtitle line in one episode, and why a save was refused.

Removal is a verdict with an optional reason kept in the audit trail. It is scoped to one
episode and one line occurrence so the same text elsewhere keeps its card, and replacing
the verdict with another one restores the line. Older stores and verdicts must keep working.
"""

import json
import os

import pytest

import common
import decisions
import glossary
import repair
import review_apply
import review_server
import unresolved


@pytest.fixture(autouse=True)
def _library_root_env(tmp_path, monkeypatch):
    """Every test episode lives under its own tmp_path, the library root for this test."""
    monkeypatch.setenv("MERGE_ROOTS", str(tmp_path))


CONF = ".dubtitles.conf.json"
SRT = ".eng.dubtitles.srt"
STAMP = ".dubtitles.done"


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
    old = {
        "decisions": [{"orig": decisions.key("I saw spondum"), "proposed": decisions.key("I saw Spandam"), "verdict": "reject"}]
    }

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


def _conf_episode(base, name, rows):
    base.mkdir(parents=True, exist_ok=True)
    return _muxed(base, name, rows)


def test_apply_then_repair_keeps_the_removed_line_out_of_the_rendered_srt(tmp_path, monkeypatch):
    """The real pipeline runs review_apply to re-open the episode, then merge_pass runs
    repair.py against conf.json before signs and mux. A removal must survive that repair
    render instead of being put back from conf.json."""
    rows = [
        {"start": 0.0, "end": 2.0, "text": "garbled line here", "avg_logprob": -0.6, "no_speech_prob": 0.1},
        {"start": 2.0, "end": 4.0, "text": "keep this line"},
    ]
    stem = _conf_episode(tmp_path / "Show" / "Season 1", "Episode 01", rows)
    store = decisions.record(
        {},
        "garbled line here",
        "Garbled line here.",
        "remove",
        episode=stem,
        line_start=0.0,
        line_end=2.0,
        reason="lyrics",
    )
    applied = review_apply.apply_episode(stem, store, apply=True)
    assert applied["removed"] == 1
    assert _cues(stem + SRT) == [("00:00:02,000 --> 00:00:04,000", "keep this line")]
    assert not os.path.exists(stem + STAMP)

    calls = []

    def fake_llm(prompt, model=None):
        calls.append(prompt)
        return "garbled line here"

    monkeypatch.setattr(repair, "find_video", lambda s: stem + ".mkv")
    monkeypatch.setattr(repair, "glossary_for", lambda video: glossary.load_dict({"names": [], "hard_fixes": {}, "show": "Show"}))
    monkeypatch.setattr(repair, "dialogue_intervals", lambda video: [(0.0, 2.0, "the official sub")])
    monkeypatch.setattr(repair, "llm", fake_llm)
    monkeypatch.setattr(decisions, "decisions_for", lambda *a, **k: (store, "Show"))

    result = repair.process(stem + repair.CONF_SUFFIX)

    assert result == "repaired"
    assert calls == [], "a removed card must not be sent to the repair model"
    assert _cues(stem + SRT) == [("00:00:02,000 --> 00:00:04,000", "keep this line")]


def test_a_removal_in_one_season_does_not_apply_to_the_same_episode_name_in_another_season(tmp_path):
    rows = [
        {"start": 0.0, "end": 2.0, "text": "sing along"},
        {"start": 2.0, "end": 4.0, "text": "keep this line"},
    ]
    season1 = _conf_episode(tmp_path / "Show" / "Season 1", "Episode 01", rows)
    season2 = _conf_episode(tmp_path / "Show" / "Season 2", "Episode 01", rows)
    store = decisions.record(
        {},
        "sing along",
        "Sing along.",
        "remove",
        episode=season1,
        line_start=0.0,
        line_end=2.0,
        reason="lyrics",
    )

    assert decisions.removals_for(store, season2) == []
    res2 = review_apply.apply_episode(season2, store, apply=True)
    assert res2["changed"] == 0
    assert not os.path.exists(season2 + SRT)
    assert os.path.exists(season2 + STAMP)

    res1 = review_apply.apply_episode(season1, store, apply=True)
    assert res1["removed"] == 1
    assert _cues(season1 + SRT) == [("00:00:02,000 --> 00:00:04,000", "keep this line")]


def test_an_episode_less_verdict_does_not_wipe_an_episodes_removal():
    season1 = "/media/Show/Season 1/Episode 01"
    store = decisions.record(
        {},
        "sing along",
        "Sing along.",
        "remove",
        episode=season1,
        line_start=4.0,
        line_end=6.0,
        reason="lyrics",
    )

    store = decisions.record(store, "sing along", "Sing along.", "reject")
    assert len(decisions.removals_for(store, season1)) == 1, "a show-wide verdict must not undo an episode removal"

    store = decisions.record(store, "sing along", "Sing along.", "correct", text="Sing along now.")
    assert len(decisions.removals_for(store, season1)) == 1


def test_the_review_queue_refuses_an_unknown_removal_reason(tmp_path, monkeypatch):
    ep1, decisions_dir = _server_episode(tmp_path, monkeypatch, name="ep1")
    monkeypatch.setattr(review_server, "known_stems", lambda: [ep1])
    entry = review_server.handle_episode(ep1)["entries"][0]

    res = review_server.handle_decide_batch(
        ep1,
        [
            {
                "index": entry["index"],
                "id": entry["id"],
                "verdict": "remove",
                "reason": "because i said so",
                "line_start": entry["starts"][0],
            }
        ],
    )

    assert res["saved"] == 0 and res["errors"]
    assert "reason" in res["errors"][0]["error"].lower()
    store = decisions.load("Show", str(decisions_dir))
    assert decisions.removals_for(store, ep1) == []
    assert unresolved.items(ep1)[0]["resolved"] is False


def test_a_removal_without_a_line_time_is_refused_when_the_queue_has_no_starts(tmp_path, monkeypatch):
    ep1, decisions_dir = _server_episode(tmp_path, monkeypatch, name="ep1")
    monkeypatch.setattr(review_server, "known_stems", lambda: [ep1])
    monkeypatch.setattr(unresolved, "card_starts", lambda stem: {})
    entry = review_server.handle_episode(ep1)["entries"][0]

    res = review_server.handle_decide_batch(
        ep1,
        [{"index": entry["index"], "id": entry["id"], "verdict": "remove", "reason": "lyrics"}],
    )

    assert res["saved"] == 0 and res["errors"]
    store = decisions.load("Show", str(decisions_dir))
    assert decisions.removals_for(store, ep1) == []
    assert unresolved.items(ep1)[0]["resolved"] is False


def test_a_stored_removal_without_timing_does_not_count_as_a_saved_timed_removal(tmp_path, monkeypatch):
    ep1, decisions_dir = _server_episode(tmp_path, monkeypatch, name="ep1")
    monkeypatch.setattr(review_server, "known_stems", lambda: [ep1])
    store = decisions.record({}, "sing along", "Sing along.", "remove", episode=ep1, reason="lyrics")
    assert decisions.save(store, "Show", dir=str(decisions_dir))
    entry = review_server.handle_episode(ep1)["entries"][0]

    def no_new_removal(current, *args, **kwargs):
        return current

    monkeypatch.setattr(decisions, "record", no_new_removal)
    res = review_server.handle_decide_batch(
        ep1,
        [
            {
                "index": entry["index"],
                "id": entry["id"],
                "verdict": "remove",
                "reason": "lyrics",
                "line_start": entry["starts"][0],
            }
        ],
    )

    assert res["saved"] == 0 and res["errors"]


def test_removing_every_card_is_refused_instead_of_writing_an_empty_srt(tmp_path):
    stem = _muxed(tmp_path, "all_removed", [{"start": 0.0, "end": 2.0, "text": "only line"}])
    store = decisions.record(
        {},
        "only line",
        "Only line.",
        "remove",
        episode=stem,
        line_start=0.0,
        line_end=2.0,
        reason="lyrics",
    )

    res = review_apply.apply_episode(stem, store, apply=True)

    assert res.get("error"), "an episode with every card removed must be refused, not written empty"
    assert not os.path.exists(stem + SRT)
    assert os.path.exists(stem + STAMP)


def test_repair_refuses_an_episode_whose_every_card_is_removed(tmp_path, monkeypatch):
    stem = str(tmp_path / "Show" / "Season 1" / "Episode 01")
    os.makedirs(os.path.dirname(stem), exist_ok=True)
    rows = [{"start": 0.0, "end": 2.0, "text": "garbled line here", "avg_logprob": -0.6, "no_speech_prob": 0.1}]
    with open(stem + CONF, "w", encoding="utf-8") as f:
        json.dump(rows, f)
    srt_path = stem + SRT
    with open(srt_path, "w", encoding="utf-8") as f:
        f.write("1\n00:00:00,000 --> 00:00:02,000\nshipped old text\n\n")
    before = open(srt_path, encoding="utf-8").read()
    store = decisions.record(
        {},
        "garbled line here",
        "Garbled line here.",
        "remove",
        episode=stem,
        line_start=0.0,
        line_end=2.0,
        reason="lyrics",
    )
    monkeypatch.setattr(repair, "find_video", lambda s: stem + ".mkv")
    monkeypatch.setattr(repair, "glossary_for", lambda video: glossary.load_dict({"names": [], "hard_fixes": {}, "show": "Show"}))
    monkeypatch.setattr(repair, "dialogue_intervals", lambda video: [(0.0, 2.0, "the official sub")])
    monkeypatch.setattr(repair, "llm", lambda prompt, model=None: "a repaired line")
    monkeypatch.setattr(decisions, "decisions_for", lambda *a, **k: (store, "Show"))

    result = repair.process(stem + repair.CONF_SUFFIX)

    assert result == "refused"
    assert open(srt_path, encoding="utf-8").read() == before, "the previous srt must not be replaced with an empty one"
    assert common.read_stages(stem)["repair"]["outcome"] == "refused"


def _duplicate_episode_server(tmp_path, monkeypatch, name="dup", text="garbled line here", proposed="Garbled line here."):
    decisions_dir = tmp_path / "decisions"
    decisions_dir.mkdir(exist_ok=True)
    monkeypatch.setattr(decisions, "DECISIONS_DIR", str(decisions_dir))
    monkeypatch.setattr(review_server, "show_for", lambda p: "Show")
    monkeypatch.setattr(review_server, "_resolve", lambda stem: stem)
    monkeypatch.setattr(review_server, "_QUEUE_CACHE", {})
    monkeypatch.setattr(review_server, "_QUEUE_MTIME", {})
    (tmp_path / name).mkdir(parents=True, exist_ok=True)
    stem = _muxed(
        tmp_path / name,
        "ep",
        [
            {"start": 0.0, "end": 2.0, "text": text},
            {"start": 2.0, "end": 4.0, "text": "keep this line"},
            {"start": 5.0, "end": 7.0, "text": text},
        ],
    )
    unresolved.record(stem, "repair_applied", "accepted", original_text=text, proposed_text=proposed)
    return stem, decisions_dir


def test_removing_one_occurrence_keeps_the_queue_open_for_identical_occurrences(tmp_path, monkeypatch):
    """Critic R1: the queue entry is the question for the pair, not one line. Removing the
    0.0 occurrence must not settle the identical 5.0 occurrence unreviewed."""
    stem, decisions_dir = _duplicate_episode_server(tmp_path, monkeypatch)
    entry = review_server.handle_episode(stem)["entries"][0]
    assert entry["starts"] == [0.0, 5.0]

    res = review_server.handle_decide_batch(
        stem,
        [{"index": entry["index"], "id": entry["id"], "verdict": "remove", "reason": "lyrics", "line_start": 0.0}],
    )

    assert res["saved"] == 1 and not res["errors"]
    store = decisions.load("Show", str(decisions_dir))
    assert [r["line_start"] for r in decisions.removals_for(store, stem)] == [0.0]
    assert unresolved.items(stem)[0]["resolved"] is False, "the twin occurrence is still unreviewed"
    remaining = review_server.handle_episode(stem)["entries"]
    assert remaining, "the queue entry stays open for the remaining occurrence"
    assert remaining[0]["starts"] == [5.0]
    assert repair.queue_proposal(stem, unresolved.items(stem), "garbled line here", "Garbled line here.") == "open"

    entry2 = remaining[0]
    res2 = review_server.handle_decide_batch(
        stem,
        [{"index": entry2["index"], "id": entry2["id"], "verdict": "remove", "reason": "lyrics", "line_start": 5.0}],
    )

    assert res2["saved"] == 1 and not res2["errors"]
    store = decisions.load("Show", str(decisions_dir))
    assert [r["line_start"] for r in decisions.removals_for(store, stem)] == [0.0, 5.0]
    assert unresolved.items(stem)[0]["resolved"] is True
    assert review_server.handle_episode(stem)["entries"] == []


def _route_token(tmp_path, monkeypatch):
    monkeypatch.delenv("REVIEW_TOKEN", raising=False)
    monkeypatch.setattr(review_server, "TOKEN_DIR", str(tmp_path))
    monkeypatch.setattr(review_server, "_GENERATED", None)
    return review_server.resolve_token(str(tmp_path))


def test_the_single_verdict_route_forwards_line_start_to_the_removal(tmp_path, monkeypatch):
    """Critic F1: POST /api/decide with the single-verdict shape must forward line_start to
    handle_decide; asking to remove the 5.0 twin must not remove the 0.0 occurrence."""
    stem, decisions_dir = _duplicate_episode_server(tmp_path, monkeypatch)
    entry = review_server.handle_episode(stem)["entries"][0]
    assert entry["starts"] == [0.0, 5.0]
    tok = _route_token(tmp_path, monkeypatch)

    status, payload = review_server.route(
        "POST",
        "/api/decide",
        {"stem": stem, "index": entry["index"], "verdict": "remove", "reason": "lyrics", "line_start": 5.0},
        tok,
    )

    assert status == 200 and payload.get("saved") is True, payload
    store = decisions.load("Show", str(decisions_dir))
    assert [r["line_start"] for r in decisions.removals_for(store, stem)] == [5.0]
    applied = review_apply.apply_episode(stem, store, apply=True)
    assert applied["removed"] == 1
    assert _cues(stem + SRT) == [
        ("00:00:00,000 --> 00:00:02,000", "garbled line here"),
        ("00:00:02,000 --> 00:00:04,000", "keep this line"),
    ]


@pytest.mark.parametrize("bad_line_start", [True, "5.0", [5.0], float("nan"), float("inf")])
def test_the_single_verdict_route_rejects_a_non_numeric_line_start(tmp_path, monkeypatch, bad_line_start):
    """Critic F1: a malformed line_start must be refused with an error, not silently
    dropped so the default occurrence is removed instead."""
    stem, decisions_dir = _duplicate_episode_server(tmp_path, monkeypatch)
    entry = review_server.handle_episode(stem)["entries"][0]
    tok = _route_token(tmp_path, monkeypatch)

    status, payload = review_server.route(
        "POST",
        "/api/decide",
        {"stem": stem, "index": entry["index"], "verdict": "remove", "reason": "lyrics", "line_start": bad_line_start},
        tok,
    )

    assert status == 200, payload
    assert "line_start" in (payload.get("error") or "").lower(), payload
    assert decisions.removals_for(decisions.load("Show", str(decisions_dir)), stem) == []
    assert unresolved.items(stem)[0]["resolved"] is False


def test_omitting_line_start_removes_each_occurrence_once_then_clears_the_queue(tmp_path, monkeypatch):
    """Critic F2: with no line_start, the default must skip occurrences already removed;
    the second Remove on the remaining twin must record 5.0, not re-record 0.0 forever."""
    stem, decisions_dir = _duplicate_episode_server(tmp_path, monkeypatch)
    entry = review_server.handle_episode(stem)["entries"][0]
    assert entry["starts"] == [0.0, 5.0]

    res = review_server.handle_decide_batch(
        stem,
        [{"index": entry["index"], "id": entry["id"], "verdict": "remove", "reason": "lyrics"}],
    )
    assert res["saved"] == 1 and not res["errors"]
    store = decisions.load("Show", str(decisions_dir))
    assert [r["line_start"] for r in decisions.removals_for(store, stem)] == [0.0]
    assert unresolved.items(stem)[0]["resolved"] is False

    remaining = review_server.handle_episode(stem)["entries"]
    assert remaining and remaining[0]["starts"] == [5.0]
    res2 = review_server.handle_decide_batch(
        stem,
        [{"index": remaining[0]["index"], "id": remaining[0]["id"], "verdict": "remove", "reason": "lyrics"}],
    )

    assert res2["saved"] == 1 and not res2["errors"]
    store = decisions.load("Show", str(decisions_dir))
    assert [r["line_start"] for r in decisions.removals_for(store, stem)] == [0.0, 5.0]
    assert unresolved.items(stem)[0]["resolved"] is True
    assert review_server.handle_episode(stem)["entries"] == []


def _repair_patch(monkeypatch, stem, store, llm_text="garbled line here"):
    calls = []

    def fake_llm(prompt, model=None):
        calls.append(prompt)
        return llm_text

    monkeypatch.setattr(repair, "find_video", lambda s: stem + ".mkv")
    monkeypatch.setattr(repair, "glossary_for", lambda video: glossary.load_dict({"names": [], "hard_fixes": {}, "show": "Show"}))
    monkeypatch.setattr(repair, "dialogue_intervals", lambda video: [(0.0, 2.0, "the official sub")])
    monkeypatch.setattr(repair, "llm", fake_llm)
    monkeypatch.setattr(decisions, "decisions_for", lambda *a, **k: (store, "Show"))
    return calls


def test_removal_only_removes_its_own_line_through_apply_and_repair(tmp_path, monkeypatch):
    """Critic R2: two identical-text cards in one episode; removing the second must leave
    the first untouched through both review_apply and repair."""
    rows = [
        {"start": 0.0, "end": 2.0, "text": "garbled line here", "avg_logprob": -0.6, "no_speech_prob": 0.1},
        {"start": 2.0, "end": 4.0, "text": "keep this line"},
        {"start": 5.0, "end": 7.0, "text": "garbled line here", "avg_logprob": -0.6, "no_speech_prob": 0.1},
    ]
    stem = _conf_episode(tmp_path / "Show" / "Season 1", "Episode 01", rows)
    store = decisions.record(
        {}, "garbled line here", "Garbled line here.", "remove", episode=stem, line_start=5.0, line_end=7.0, reason="lyrics"
    )

    res = review_apply.apply_episode(stem, store, apply=True)

    assert res["removed"] == 1
    assert _cues(stem + SRT) == [
        ("00:00:00,000 --> 00:00:02,000", "garbled line here"),
        ("00:00:02,000 --> 00:00:04,000", "keep this line"),
    ]
    _repair_patch(monkeypatch, stem, store)
    assert repair.process(stem + repair.CONF_SUFFIX) == "repaired"
    assert _cues(stem + SRT) == [
        ("00:00:00,000 --> 00:00:02,000", "garbled line here"),
        ("00:00:02,000 --> 00:00:04,000", "keep this line"),
    ]


def test_a_removal_follows_a_reflow_time_shift(tmp_path, monkeypatch):
    """Critic R4: rewording/refit can shift every card's start; the removal must still find
    its own line instead of silently coming back."""
    rows = [
        {"start": 0.0, "end": 2.0, "text": "garbled line here", "avg_logprob": -0.6, "no_speech_prob": 0.1},
        {"start": 2.0, "end": 4.0, "text": "keep this line"},
        {"start": 5.0, "end": 7.0, "text": "garbled line here", "avg_logprob": -0.6, "no_speech_prob": 0.1},
    ]
    stem = _conf_episode(tmp_path / "Show" / "Season 1", "Episode 01", rows)
    store = decisions.record(
        {}, "garbled line here", "Garbled line here.", "remove", episode=stem, line_start=5.0, line_end=7.0, reason="lyrics"
    )
    shifted = [{**row, "start": row["start"] + 0.2, "end": row["end"] + 0.2} for row in rows]
    with open(stem + CONF, "w", encoding="utf-8") as f:
        json.dump(shifted, f)

    res = review_apply.apply_episode(stem, store, apply=True)

    assert res["removed"] == 1
    assert _cues(stem + SRT) == [
        ("00:00:00,200 --> 00:00:02,200", "garbled line here"),
        ("00:00:02,200 --> 00:00:04,200", "keep this line"),
    ]
    _repair_patch(monkeypatch, stem, store)
    assert repair.process(stem + repair.CONF_SUFFIX) == "repaired"
    assert _cues(stem + SRT) == [
        ("00:00:00,200 --> 00:00:02,200", "garbled line here"),
        ("00:00:02,200 --> 00:00:04,200", "keep this line"),
    ]


def test_a_removal_follows_a_punctuation_change_on_its_own_line(tmp_path):
    """Critic R4: punctuation restoration changes the text key; the removal still applies
    to that line and not to the identical words elsewhere in the episode."""
    rows = [
        {"start": 0.0, "end": 2.0, "text": "sing along"},
        {"start": 2.0, "end": 4.0, "text": "keep this line"},
        {"start": 5.0, "end": 7.0, "text": "Sing along!"},
    ]
    stem = _conf_episode(tmp_path / "Show" / "Season 1", "Episode 01", rows)
    store = decisions.record(
        {}, "sing along", "Sing along.", "remove", episode=stem, line_start=5.0, line_end=7.0, reason="lyrics"
    )

    res = review_apply.apply_episode(stem, store, apply=True)

    assert res["removed"] == 1
    assert _cues(stem + SRT) == [
        ("00:00:00,000 --> 00:00:02,000", "sing along"),
        ("00:00:02,000 --> 00:00:04,000", "keep this line"),
    ]


def test_an_unmatched_removal_never_removes_a_different_line_and_is_surfaced(tmp_path, monkeypatch, capsys):
    """Critic R4: a removal whose words changed cannot safely match another line. It is
    left visible, warned about, and recorded in the repair summary."""
    rows = [
        {"start": 0.0, "end": 2.0, "text": "sing along"},
        {"start": 5.0, "end": 7.0, "text": "completely different words"},
    ]
    stem = _conf_episode(tmp_path / "Show" / "Season 1", "Episode 01", rows)
    store = decisions.record(
        {}, "sing along", "Sing along.", "remove", episode=stem, line_start=5.0, line_end=7.0, reason="lyrics"
    )

    applied = review_apply.apply_episode(stem, store)
    assert applied["removed"] == 0
    assert applied["removals_unmatched"] == 1

    with open(stem + SRT, "w", encoding="utf-8") as f:
        f.write(
            "1\n00:00:00,000 --> 00:00:02,000\nsing along\n\n2\n00:00:05,000 --> 00:00:07,000\ncompletely different words\n\n"
        )
    _repair_patch(monkeypatch, stem, store)
    result = repair.process(stem + repair.CONF_SUFFIX)
    out = capsys.readouterr().out
    assert result == "repaired"
    assert "matched no card" in out.lower()
    summary = json.load(open(stem + ".dubtitles.repair-summary.json"))
    assert summary["removals_unmatched"] == 1
    assert summary["removed"] == 0
    assert "completely different words" in open(stem + SRT, encoding="utf-8").read()


def test_an_unmatched_removal_reopens_its_queue_entry_for_the_review_page(tmp_path, monkeypatch):
    """Critic S1: after a rebuild shifts the removed card outside the 0.25 s window, the
    removal stops matching. It must reopen its queue entry so the line is held for review
    and shown in the inbox, instead of coming back unreviewed with no decision possible."""
    decisions_dir = tmp_path / "decisions"
    decisions_dir.mkdir(exist_ok=True)
    monkeypatch.setattr(decisions, "DECISIONS_DIR", str(decisions_dir))
    monkeypatch.setattr(review_server, "show_for", lambda p: "Show")
    monkeypatch.setattr(review_server, "_resolve", lambda stem: stem)
    monkeypatch.setattr(review_server, "_QUEUE_CACHE", {})
    monkeypatch.setattr(review_server, "_QUEUE_MTIME", {})
    rows = [{"start": 0.0, "end": 2.0, "text": "garbled line here", "avg_logprob": -0.6, "no_speech_prob": 0.1}]
    stem = _conf_episode(tmp_path / "Show" / "Season 1", "Episode 01", rows)
    unresolved.record(stem, "repair_applied", "accepted", original_text="garbled line here", proposed_text="Garbled line here.")
    entry = review_server.handle_episode(stem)["entries"][0]

    res = review_server.handle_decide_batch(
        stem,
        [{"index": entry["index"], "id": entry["id"], "verdict": "remove", "reason": "lyrics", "line_start": 0.0}],
    )

    assert res["saved"] == 1 and res["queue_cleared"] is True
    assert unresolved.items(stem)[0]["resolved"] is True
    store = decisions.load("Show", str(decisions_dir))
    # Rebuild shifts the line by 0.4 s, outside REMOVAL_START_TOLERANCE (0.25 s).
    shifted = [{**rows[0], "start": 0.4, "end": 2.4}]
    with open(stem + CONF, "w", encoding="utf-8") as f:
        json.dump(shifted, f)
    with open(stem + SRT, "w", encoding="utf-8") as f:
        f.write("1\n00:00:00,400 --> 00:00:02,400\ngarbled line here\n\n")
    _repair_patch(monkeypatch, stem, store, llm_text="Garbled line here.")

    assert repair.process(stem + repair.CONF_SUFFIX) == "repaired"

    pending = unresolved.pending(stem)
    assert len(pending) == 1, "the unmatched removal must reopen its queue entry"
    assert pending[0]["stage"] == "repair_applied"
    assert pending[0]["original_text"] == "garbled line here"
    assert pending[0]["proposed_text"] == "Garbled line here."
    assert pending[0].get("reopened") == 1
    entries = review_server.handle_episode(stem)["entries"]
    assert len(entries) == 1, "the reopened decision must be shown in the review page"
    assert entries[0]["original_text"] == "garbled line here"
    assert entries[0]["starts"] == [0.4]
    summary = json.load(open(stem + ".dubtitles.repair-summary.json"))
    assert summary["removals_unmatched"] == 1


def _unmatched_removal_with_settled_entry(tmp_path, monkeypatch, verdict):
    decisions_dir = tmp_path / "decisions"
    decisions_dir.mkdir(exist_ok=True)
    monkeypatch.setattr(decisions, "DECISIONS_DIR", str(decisions_dir))
    monkeypatch.setattr(review_server, "show_for", lambda p: "Show")
    monkeypatch.setattr(review_server, "_resolve", lambda stem: stem)
    monkeypatch.setattr(review_server, "_QUEUE_CACHE", {})
    monkeypatch.setattr(review_server, "_QUEUE_MTIME", {})
    rows = [
        {"start": 0.0, "end": 2.0, "text": "garbled line here", "avg_logprob": -0.6, "no_speech_prob": 0.1},
        {"start": 5.0, "end": 7.0, "text": "garbled line here", "avg_logprob": -0.6, "no_speech_prob": 0.1},
    ]
    stem = _conf_episode(tmp_path / "Show" / "Season 1", "Episode 01", rows)
    orig, proposed = "garbled line here", "Garbled line here."
    unresolved.record(stem, "repair_applied", "accepted", original_text=orig, proposed_text=proposed)
    store = decisions.record({}, orig, proposed, "remove", episode=stem, line_start=0.0, line_end=2.0, reason="lyrics")
    if verdict == "superseded":
        assert unresolved.resolve(stem, 0, accept=False, note=f"{repair.SUPERSEDED_NOTE}: newer proposal")
    else:
        store = decisions.record(
            store,
            orig,
            proposed,
            verdict,
            text="Garbled line here." if verdict == "correct" else "",
            episode=stem,
            line_start=5.0,
        )
        assert unresolved.resolve(stem, 0, accept=(verdict != "reject"), note="human verdict")
    assert decisions.save(store, "Show", str(decisions_dir))
    shifted = [{**rows[0], "start": 0.4, "end": 2.4}]
    with open(stem + CONF, "w", encoding="utf-8") as f:
        json.dump(shifted, f)
    with open(stem + SRT, "w", encoding="utf-8") as f:
        f.write("1\n00:00:00,400 --> 00:00:02,400\ngarbled line here\n\n")
    # For the superseded case keep the model's echo unchanged so this test isolates the
    # unmatched-removal reopen from queue_proposal's separate A -> B -> A reopen rule.
    llm_text = "garbled line here" if verdict == "superseded" else "Garbled line here."
    _repair_patch(monkeypatch, stem, store, llm_text=llm_text)
    assert repair.process(stem + repair.CONF_SUFFIX) == "repaired"
    return stem, store


@pytest.mark.parametrize("verdict", ["accept", "reject", "correct", "force"])
def test_an_unmatched_removal_never_reopens_an_entry_settled_by_a_decision(tmp_path, monkeypatch, verdict):
    """Reviewer F1: a durable human verdict on the pair (accept, reject, correct or force)
    settles it; an unmatched removal must not strip its queue resolution and metadata."""
    stem, _store = _unmatched_removal_with_settled_entry(tmp_path, monkeypatch, verdict)
    items = unresolved.items(stem)
    assert len(items) == 1
    entry = items[0]
    assert entry.get("resolved") is True, "the human-settled entry must stay resolved"
    assert entry.get("accepted") is (verdict != "reject")
    assert entry.get("note") == "human verdict"
    assert entry.get("reopened") is None, "a settled entry is not reopened"
    assert unresolved.pending(stem) == [], "no zombie pending entry"
    assert review_server.handle_episode(stem)["entries"] == []
    summary = json.load(open(stem + ".dubtitles.repair-summary.json"))
    assert summary["removals_unmatched"] == 1


def test_an_unmatched_removal_never_reopens_a_superseded_entry(tmp_path, monkeypatch):
    """Reviewer F1: an entry retired as superseded is not a question a human must answer
    again, so an unmatched removal leaves it resolved with its note intact."""
    stem, _store = _unmatched_removal_with_settled_entry(tmp_path, monkeypatch, "superseded")
    items = unresolved.items(stem)
    assert len(items) == 1
    entry = items[0]
    assert entry.get("resolved") is True
    assert entry.get("accepted") is False
    assert entry["note"].startswith(repair.SUPERSEDED_NOTE)
    assert entry.get("reopened") is None
    assert unresolved.pending(stem) == []
    assert review_server.handle_episode(stem)["entries"] == []
    summary = json.load(open(stem + ".dubtitles.repair-summary.json"))
    assert summary["removals_unmatched"] == 1


def test_a_removal_tolerant_match_ignores_an_apostrophe_change():
    """Critic N1: 'don't' and 'dont' are the same words for removal matching."""
    removal = decisions.record({}, "don't go", "Don't go.", "remove", episode="ep", line_start=1.0, reason="lyrics")["removals"][
        0
    ]

    removed, unmatched = decisions.match_removals_to_cards([removal], [{"text": "dont go", "start": 1.0}])

    assert removed == {0}
    assert unmatched == []


def test_review_status_surfaces_unmatched_removals(tmp_path):
    """Critic R4: review status must show an unmatched removal as still needing review."""
    import review_status

    (tmp_path / "ep_status").mkdir(parents=True, exist_ok=True)
    stem = _muxed(tmp_path / "ep_status", "ep", [{"start": 0.0, "end": 2.0, "text": "sing along"}])
    with open(stem + STAMP, "w", encoding="utf-8") as f:
        json.dump(
            {
                "muxed": True,
                "version": 1,
                "text_version": common.TEXT_VERSION,
                "transcribe_version": common.TRANSCRIBE_VERSION,
            },
            f,
        )
    with open(stem + ".dubtitles.repair-summary.json", "w", encoding="utf-8") as f:
        json.dump({"model": "test-m", "removals_unmatched": 2, "removed": 0}, f)

    status, payload = review_status.handle(
        "GET", "/api/status", {}, stems_cache=(100.0, [stem], 50.0), open_entries=lambda s: [], now=60.0
    )

    assert status == 200
    ep = payload["episodes"][0]
    assert ep["removals_unmatched"] == 2
    assert ep["stage"] == "pending-review"
    assert ep["pending_review_count"] == 2


@pytest.mark.parametrize("verdict", ["reject", "accept", "correct"])
@pytest.mark.parametrize("twin_line_start", [None, 5.0])
def test_a_verdict_on_a_repeated_lines_twin_keeps_the_other_occurrences_removal(tmp_path, monkeypatch, verdict, twin_line_start):
    """Reviewer F1 ATTACK: removing 0.0 then deciding its 5.0 twin must not clear 0.0's
    removal, with or without the client sending the twin's line_start."""
    stem, decisions_dir = _duplicate_episode_server(tmp_path, monkeypatch)
    entry = review_server.handle_episode(stem)["entries"][0]
    assert entry["starts"] == [0.0, 5.0]
    res = review_server.handle_decide_batch(
        stem,
        [{"index": entry["index"], "id": entry["id"], "verdict": "remove", "reason": "lyrics", "line_start": 0.0}],
    )
    assert res["saved"] == 1 and not res["errors"]

    remaining = review_server.handle_episode(stem)["entries"]
    assert remaining and remaining[0]["starts"] == [5.0]
    decision = {"index": remaining[0]["index"], "id": remaining[0]["id"], "verdict": verdict}
    if verdict == "correct":
        decision["text"] = "Garbled line here."
    if twin_line_start is not None:
        decision["line_start"] = twin_line_start
    res2 = review_server.handle_decide_batch(stem, [decision])

    assert res2["saved"] == 1 and not res2["errors"]
    store = decisions.load("Show", str(decisions_dir))
    assert [r["line_start"] for r in decisions.removals_for(store, stem)] == [0.0]
    applied = review_apply.apply_episode(stem, store, apply=True)
    assert applied["removed"] == 1
    twin_text = "Garbled line here." if verdict in ("correct", "accept") else "garbled line here"
    assert _cues(stem + SRT) == [
        ("00:00:02,000 --> 00:00:04,000", "keep this line"),
        ("00:00:05,000 --> 00:00:07,000", twin_text),
    ]


def test_attack_1a_a_dropped_removed_line_never_matches_a_kept_twin(tmp_path):
    """Reviewer ATTACK_1A: 'Yeah!' at 0.0 was removed, then dropped while the kept twin at
    1.2 remains. The removal must delete nothing and surface as needing a decision again."""
    rows = [{"start": 1.2, "end": 2.0, "text": "Yeah!"}]
    stem = _conf_episode(tmp_path / "Show" / "Season 1", "Episode 01", rows)
    store = decisions.record({}, "Yeah!", "Yeah.", "remove", episode=stem, line_start=0.0, line_end=1.0, reason="lyrics")
    removed, unmatched = decisions.match_removals_to_cards(decisions.removals_for(store, stem), rows)
    assert removed == set()
    assert len(unmatched) == 1
    applied = review_apply.apply_episode(stem, store, apply=True)
    assert applied["removed"] == 0
    assert applied["removals_unmatched"] == 1
    assert "needs a decision again" in applied["warning"]
    assert not os.path.exists(stem + SRT)


def test_attack_1b_an_edited_removed_line_never_matches_a_kept_twin(tmp_path):
    """Reviewer ATTACK_1B: 'Yeah!' at 1.2 was removed, kept 'Yeah!' at 0.0, then 1.2 was
    edited to 'Yes!'. The removal must not delete the kept 0.0 line."""
    rows = [{"start": 0.0, "end": 1.0, "text": "Yeah!"}, {"start": 1.2, "end": 2.0, "text": "Yes!"}]
    stem = _conf_episode(tmp_path / "Show" / "Season 1", "Episode 01", rows)
    store = decisions.record({}, "Yeah!", "Yeah.", "remove", episode=stem, line_start=1.2, line_end=2.0, reason="lyrics")
    removed, unmatched = decisions.match_removals_to_cards(decisions.removals_for(store, stem), rows)
    assert removed == set()
    assert len(unmatched) == 1
    applied = review_apply.apply_episode(stem, store, apply=True)
    assert applied["removed"] == 0
    assert applied["removals_unmatched"] == 1
    assert not os.path.exists(stem + SRT)


def test_a_removal_matches_only_its_own_start_within_a_quarter_second():
    """Reviewer BOUNDARY_2.0S: a removal at 10.0 must only match a card at 10.25 or closer;
    a 2.0 s shift or 0.26 s shift leaves it unmatched instead of deleting a guessed line."""
    stem = "/ep"
    for shift, should_match in ((0.25, True), (0.26, False), (2.0, False)):
        removal = decisions.record({}, "Stop.", "Stop.", "remove", episode=stem, line_start=10.0, reason="lyrics")["removals"][0]
        cards = [{"start": 10.0 + shift, "end": 11.0 + shift, "text": "Stop."}]
        removed, unmatched = decisions.match_removals_to_cards([removal], cards)
        assert removed == ({0} if should_match else set()), shift
        assert len(unmatched) == (0 if should_match else 1), shift


def test_an_ambiguous_removal_deletes_nothing_and_is_surfaced(tmp_path):
    """Two same-text candidates inside the 0.25 s window mean no unique match: delete
    nothing and show the removal as needing a decision again."""
    rows = [{"start": 10.0, "end": 11.0, "text": "Stop."}, {"start": 10.1, "end": 11.1, "text": "Stop."}]
    stem = _conf_episode(tmp_path / "Show" / "Season 1", "Episode 01", rows)
    store = decisions.record({}, "Stop.", "Stop.", "remove", episode=stem, line_start=10.1, line_end=11.1, reason="lyrics")
    removed, unmatched = decisions.match_removals_to_cards(decisions.removals_for(store, stem), rows)
    assert removed == set()
    assert len(unmatched) == 1
    applied = review_apply.apply_episode(stem, store, apply=True)
    assert applied["removed"] == 0
    assert applied["removals_unmatched"] == 1
    assert "needs a decision again" in applied["warning"]
    assert not os.path.exists(stem + SRT)


def test_attack_3_handle_episode_keeps_both_twins_visible_when_removal_matches_none(tmp_path, monkeypatch):
    """Reviewer ATTACK_3: a removal recorded at 0.0 must not hide 'yeah' twins at 1.2 and
    10.0 from the reviewer when neither is within 0.25 s of the removal."""
    decisions_dir = tmp_path / "decisions"
    decisions_dir.mkdir(exist_ok=True)
    monkeypatch.setattr(decisions, "DECISIONS_DIR", str(decisions_dir))
    monkeypatch.setattr(review_server, "show_for", lambda p: "Show")
    monkeypatch.setattr(review_server, "_resolve", lambda stem: stem)
    monkeypatch.setattr(review_server, "_QUEUE_CACHE", {})
    monkeypatch.setattr(review_server, "_QUEUE_MTIME", {})
    (tmp_path / "attack3").mkdir(parents=True, exist_ok=True)
    stem = _muxed(
        tmp_path / "attack3",
        "ep",
        [
            {"start": 1.2, "end": 2.0, "text": "yeah"},
            {"start": 10.0, "end": 11.0, "text": "yeah"},
        ],
    )
    unresolved.record(stem, "repair_applied", "accepted", original_text="yeah", proposed_text="Yeah.")
    store = decisions.record({}, "yeah", "Yeah.", "remove", episode=stem, line_start=0.0, line_end=0.2, reason="lyrics")
    assert decisions.save(store, "Show", str(decisions_dir))
    entry = review_server.handle_episode(stem)["entries"][0]
    assert entry["starts"] == [1.2, 10.0]


@pytest.mark.parametrize(("card_scoped", "left"), [(False, 1), (True, 0)])
def test_only_a_card_scoped_removal_clears_the_card_correction(card_scoped, left):
    card = {"episode": "ep1", "line_start": 4.0, "line_end": 6.0}
    store = decisions.record({}, "sing along", "sing along", "correct", text="Sing on.", card_scoped=True, **card)

    store = decisions.record(store, "sing along", "Sing along.", "remove", card_scoped=card_scoped, **card)

    assert len(store.get("card_rulings", [])) == left
    assert len(decisions.removals_for(store, "ep1")) == 1


def test_a_removal_that_gains_a_line_end_replaces_the_one_stored_without_it():
    store = decisions.record({}, "sing along", "Sing along.", "remove", episode="ep1", line_start=0.0)

    store = decisions.record(store, "sing along", "Sing along.", "remove", episode="ep1", line_start=0.0, line_end=2.0)

    assert [r.get("line_end") for r in decisions.removals_for(store, "ep1")] == [2.0]


@pytest.mark.parametrize("sends_start", [False, True])
def test_a_queue_side_remove_stores_the_line_end_and_keeps_the_card_correction(tmp_path, monkeypatch, sends_start):
    stem, _ = _server_episode(tmp_path, monkeypatch)
    monkeypatch.setattr(review_server, "known_stems", lambda: [stem])
    store = decisions.record(
        {},
        "sing along",
        "sing along",
        "correct",
        text="Sing on.",
        episode=stem,
        line_start=0.0,
        line_end=2.0,
        card_scoped=True,
    )
    assert decisions.save(store, "Show", decisions.DECISIONS_DIR)
    entry = review_server.handle_episode(stem)["entries"][0]
    verdict = {"index": entry["index"], "id": entry["id"], "verdict": "remove"}
    if sends_start:
        verdict["line_start"] = 0.0

    res = review_server.handle_decide_batch(stem, [verdict])

    assert res["saved"] == 1 and not res.get("errors"), res
    stored = decisions.load("Show", decisions.DECISIONS_DIR)
    assert [(r["line_start"], r["line_end"]) for r in decisions.removals_for(stored, stem)] == [(0.0, 2.0)]
    assert len(stored["card_rulings"]) == 1
    # The removal still wins over the kept correction, which neither shows as stale nor blocks a declare.
    monkeypatch.setattr(decisions, "show_for", lambda *_args: "Show")
    assert review_server.handle_apply(stem)["removed"] == 1
    assert _cues(stem + SRT) == [("00:00:02,000 --> 00:00:04,000", "keep this line")]
    episode = review_server.handle_episode(stem)
    assert episode["stale_changes"] == []
    assert episode["review"]["can_declare"], episode["review"]
    # Restoring the line brings the kept correction back.
    assert review_server.handle_restore(stem, episode["removals"][0]["id"])["restored"]
    assert [line["text"] for line in review_server.handle_episode(stem)["lines"]] == ["Sing on.", "keep this line"]
