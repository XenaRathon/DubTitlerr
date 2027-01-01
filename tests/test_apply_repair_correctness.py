"""Apply and repair correctness: #361 (episode scope), #362 (Apply during repair), #363 (pending marker), #366 (empty replies)."""

import json

import pytest

import common
import decisions
import glossary
import repair
import review_apply
import unresolved

CONF = ".dubtitles.conf.json"
SRT = ".eng.dubtitles.srt"
ASS = ".eng.dubtitles.ass"
STAMP = ".dubtitles.done"


@pytest.fixture(autouse=True)
def _library(tmp_path, monkeypatch):
    monkeypatch.setenv("MERGE_ROOTS", str(tmp_path))
    monkeypatch.setattr(common, "OUTPUT_ROOT", "")


def _episode(tmp_path, name, rows):
    """A delivered episode: conf.json and a stamp carrying the video identity."""
    stem = str(tmp_path / name)
    with open(stem + CONF, "w") as f:
        json.dump(rows, f)
    with open(stem + STAMP, "w") as f:
        json.dump({"muxed": True, "version": 7, "size": 1, "mtime": 1.0}, f)
    return stem


def _card(text, start=0.0, logprob=0.0):
    return {"start": start, "end": start + 2.0, "text": text, "avg_logprob": logprob, "no_speech_prob": 0.1}


def _scoped(verdict, stem, orig="No way.", proposed="No day.", text="Norway."):
    return decisions.record({}, orig, proposed, verdict, text=text, episode=stem, line_start=0.0)


def _repair_env(monkeypatch, tmp_path, store, reply=""):
    monkeypatch.setattr(decisions, "decisions_for", lambda *a, **k: (store, "Show"))
    monkeypatch.setattr(repair, "find_video", lambda s: s + ".mkv")
    monkeypatch.setattr(repair, "glossary_for", lambda video: glossary.load_dict({"show": "Show"}))
    monkeypatch.setattr(repair, "dialogue_intervals", lambda video: [(0.0, 60.0, "the official sub")])
    monkeypatch.setattr(repair, "llm", reply if callable(reply) else lambda prompt, model=None: reply)


def _asr_episode(tmp_path, name):
    stem = _episode(tmp_path, name, [_card(ASR, logprob=-0.6)])
    with open(stem + SRT, "w") as f:
        f.write("")
    return stem


def _read(path):
    with open(path) as f:
        return f.read()


# --- #361 ----------------------------------------------------------------------------------


@pytest.mark.parametrize("verdict", ["correct", "force"])
def test_a_scoped_ruling_leaves_the_same_text_in_another_episode_alone_through_apply(tmp_path, verdict):
    ep1 = _episode(tmp_path, "ep1", [_card("No way.")])
    ep2 = _episode(tmp_path, "ep2", [_card("No way.")])
    store = _scoped(verdict, ep1, proposed="Norway." if verdict == "force" else "No day.")

    res = review_apply.apply_episode(ep2, store, apply=True)

    assert res["changed"] == 0
    assert json.loads(_read(ep2 + STAMP))["muxed"], "the other episode is not reopened"
    assert [c["text"] for c in review_apply.plan_lines(ep2, store)["cards"]] == ["No way."]
    assert review_apply.apply_episode(ep1, store, apply=True)["changed"] == 1
    assert "Norway." in _read(ep1 + SRT)


@pytest.mark.parametrize("verdict", ["correct", "force"])
def test_a_scoped_ruling_leaves_a_skipped_card_in_another_episode_alone_through_repair(tmp_path, monkeypatch, verdict):
    ep1 = str(tmp_path / "ep1")
    ep2 = _episode(tmp_path, "ep2", [_card("No way.", logprob=-0.6)])
    store = _scoped(verdict, ep1, proposed="Norway." if verdict == "force" else "No day.")
    _repair_env(monkeypatch, tmp_path, store)
    with open(ep2 + SRT, "w") as f:
        f.write("")

    assert repair.process(ep2 + CONF) == "repaired"

    assert "No way." in _read(ep2 + SRT) and "Norway." not in _read(ep2 + SRT)
    assert not [e for e in unresolved.items(ep2) if e["reason"] == "verdict_owed"]


def test_an_own_episode_correction_still_reaches_a_skipped_card_with_no_resolved_queue(tmp_path, monkeypatch):
    stem = _episode(tmp_path, "ep1", [_card("No way.", logprob=-0.6)])
    _repair_env(monkeypatch, tmp_path, _scoped("correct", stem))
    with open(stem + SRT, "w") as f:
        f.write("")

    repair.process(stem + CONF)

    assert "Norway." in _read(stem + SRT)


def test_a_show_wide_correction_applies_everywhere(tmp_path, monkeypatch):
    ep2 = _episode(tmp_path, "ep2", [_card("No way.", logprob=-0.6)])
    store = decisions.record({}, "No way.", "No day.", "correct", text="Norway.")

    assert review_apply.apply_episode(ep2, store, apply=True)["changed"] == 1
    assert "Norway." in _read(ep2 + SRT)
    _repair_env(monkeypatch, tmp_path, store)
    repair.process(ep2 + CONF)
    assert "Norway." in _read(ep2 + SRT)


@pytest.mark.parametrize("resolved", [False, True], ids=["open-row", "resolved-row"])
def test_a_queue_row_naming_the_same_pair_does_not_let_another_episodes_ruling_in(tmp_path, monkeypatch, resolved):
    ep1 = str(tmp_path / "ep1")
    ep2 = _episode(tmp_path, "ep2", [_card("No way.", logprob=-0.6)])
    unresolved.record(ep2, "repair", "rejected_guard", original_text="No way.", proposed_text="No day.", source_start=0.0)
    if resolved:
        unresolved.resolve(ep2, 0, accept=False)
    store = _scoped("correct", ep1)

    assert review_apply.apply_episode(ep2, store, apply=True)["changed"] == 0
    _repair_env(monkeypatch, tmp_path, store)
    with open(ep2 + SRT, "w") as f:
        f.write("")
    repair.process(ep2 + CONF)
    assert "Norway." not in _read(ep2 + SRT)


ASR, FIX, TYPED = "we have to go know", "we have to go now", "we have to go, Norway"


@pytest.mark.parametrize("verdict", ["correct", "force", "reject"])
def test_repairs_model_loop_ignores_another_episodes_ruling_on_the_same_pair(tmp_path, monkeypatch, verdict):
    ep1 = str(tmp_path / "ep1")
    ep2 = _asr_episode(tmp_path, "ep2")
    _repair_env(monkeypatch, tmp_path, _scoped(verdict, ep1, orig=ASR, proposed=FIX, text=TYPED), reply=FIX)

    repair.process(ep2 + CONF)

    assert FIX in _read(ep2 + SRT), "the model's own proposal is judged as if nobody had ruled"
    assert not [e for e in unresolved.items(ep2) if e["reason"].startswith("verdict")]


def test_another_episodes_ruling_on_a_different_proposal_is_not_reported_as_stale_here(tmp_path, monkeypatch):
    ep1 = str(tmp_path / "ep1")
    ep2 = _asr_episode(tmp_path, "ep2")
    _repair_env(monkeypatch, tmp_path, _scoped("correct", ep1, orig=ASR, proposed="we had to go now", text=TYPED), reply=FIX)

    repair.process(ep2 + CONF)

    assert TYPED not in json.dumps(unresolved.items(ep2))


def test_repairs_model_loop_still_honours_this_episodes_ruling_on_the_pair(tmp_path, monkeypatch):
    stem = _asr_episode(tmp_path, "ep1")
    _repair_env(monkeypatch, tmp_path, _scoped("correct", stem, orig=ASR, proposed=FIX, text=TYPED), reply=FIX)

    repair.process(stem + CONF)

    assert TYPED in _read(stem + SRT)


def test_another_episodes_ruling_does_not_keep_a_removed_lines_queue_entry_closed(tmp_path, monkeypatch):
    ep1 = str(tmp_path / "ep1")
    ep2 = _asr_episode(tmp_path, "ep2")
    unresolved.record(ep2, "repair_applied", "accepted", original_text=ASR, proposed_text=FIX, source_start=50.0)
    unresolved.resolve(ep2, 0, accept=False)
    store = _scoped("correct", ep1, orig=ASR, proposed=FIX, text=TYPED)
    decisions.record(store, ASR, FIX, "remove", episode=ep2, line_start=50.0, line_end=52.0)
    _repair_env(monkeypatch, tmp_path, store, reply=ASR)

    repair.process(ep2 + CONF)

    assert unresolved.items(ep2)[0]["resolved"] is False


# --- #363 ----------------------------------------------------------------------------------


@pytest.mark.parametrize("suffix", [SRT, ASS])
def test_apply_without_a_video_identity_errors_and_keeps_what_was_delivered(tmp_path, suffix):
    stem = _episode(tmp_path, "ep1", [_card("No way.")])
    with open(stem + STAMP, "w") as f:
        json.dump({"muxed": True, "sidecar": "ep1" + suffix, "mode": "sidecar"}, f)
    with open(stem + suffix, "w") as f:
        f.write("delivered bytes")
    stamp = _read(stem + STAMP)
    store = _scoped("correct", stem)

    res = review_apply.apply_episode(stem, store, apply=True)

    assert "pending-delivery marker" in res["error"]
    assert _read(stem + STAMP) == stamp and _read(stem + suffix) == "delivered bytes"
    assert not store.get("review_applies") and "_review_apply" not in res
    assert not (tmp_path / ("ep1" + (ASS if suffix == SRT else SRT))).exists()


def test_the_review_page_gets_the_marker_error_from_apply(tmp_path, monkeypatch):
    import review_server

    stem = _episode(tmp_path, "ep1", [_card("No way.")])
    with open(stem + STAMP, "w") as f:
        json.dump({"muxed": True}, f)
    monkeypatch.setattr(review_server, "_resolve", lambda s: stem)
    monkeypatch.setattr(decisions, "decisions_for", lambda *a, **k: (_scoped("correct", stem), "Show"))

    assert "pending-delivery marker" in review_server.handle_apply("x")["error"]


def test_a_merge_pass_check_during_apply_does_not_lose_the_marker(tmp_path, monkeypatch):
    stem = _episode(tmp_path, "ep1", [_card("No way.")])
    real_write = review_apply._write_srt

    def write_then_pass_looks(*args):
        real_write(*args)
        common.clear_pending(stem)  # what delivery_state does while the old stamp is still valid

    monkeypatch.setattr(review_apply, "_write_srt", write_then_pass_looks)

    review_apply.apply_episode(stem, _scoped("correct", stem), apply=True)

    assert common.read_pending(stem) == {"size": 1, "mtime": 1.0, "at": common.read_pending(stem)["at"]}


# --- #362 ----------------------------------------------------------------------------------


def test_apply_while_repair_runs_is_refused_and_works_afterwards(tmp_path, monkeypatch):
    stem = _episode(tmp_path, "ep1", [_card("No way.", logprob=-0.6)])
    store = _scoped("correct", stem)
    with open(stem + SRT, "w") as f:
        f.write("shipped")
    seen = {}

    def model(prompt, model=None):
        before = (_read(stem + STAMP), _read(stem + SRT))
        seen["res"] = review_apply.apply_episode(stem, store, apply=True)
        seen["untouched"] = (_read(stem + STAMP), _read(stem + SRT)) == before and common.read_pending(stem) is None
        return "No way!"

    _repair_env(monkeypatch, tmp_path, {}, reply=model)

    repair.process(stem + CONF)

    assert "being rebuilt" in seen["res"]["error"] and seen["untouched"]
    after = review_apply.apply_episode(stem, store, apply=True)
    assert not after.get("error") and "Norway." in _read(stem + SRT)


def test_an_unlockable_folder_does_not_stop_apply(tmp_path, monkeypatch, capsys):
    stem = _episode(tmp_path, "ep1", [_card("No way.")])
    real_open = review_apply.os.open

    def refuse_lock(path, *a, **k):
        if str(path).endswith(review_apply.LOCK_SUFFIX):
            raise PermissionError("read-only")
        return real_open(path, *a, **k)

    monkeypatch.setattr(review_apply.os, "open", refuse_lock)

    res = review_apply.apply_episode(stem, _scoped("correct", stem), apply=True)

    assert not res.get("error") and "Norway." in _read(stem + SRT)
    assert "without the episode lock" in capsys.readouterr().out


# --- #366 ----------------------------------------------------------------------------------


def _shipped(tmp_path, cards):
    stem = _episode(tmp_path, "ep1", cards)
    with open(stem + SRT, "w") as f:
        f.write("shipped repairs")
    with open(stem + ".dubtitles.repair-summary.json", "w") as f:
        json.dump({"targets": len(cards), "repaired": 1}, f)
    return stem


@pytest.mark.parametrize("unanchored", [0, 1], ids=["all-empty", "empty-and-no-reference"])
def test_a_rerun_that_judged_nothing_keeps_the_shipped_subtitle(tmp_path, monkeypatch, capsys, unanchored):
    stem = _shipped(
        tmp_path, [_card("we have to go know", logprob=-0.6), _card("far away", start=100.0, logprob=-0.6)][: 1 + unanchored]
    )
    _repair_env(monkeypatch, tmp_path, {}, reply="")

    assert repair.process(stem + CONF) == "refused"

    assert _read(stem + SRT) == "shipped repairs"
    assert json.loads(_read(stem + ".dubtitles.repair-summary.json"))["repaired"] == 1
    assert "nothing was judged" in capsys.readouterr().out


def test_a_rerun_with_one_judged_target_still_rewrites(tmp_path, monkeypatch):
    stem = _shipped(tmp_path, [_card("we have to go know", logprob=-0.6), _card("see you", start=10.0, logprob=-0.6)])
    replies = iter(["", "see you"])  # one empty, one judged (a verbatim echo)
    _repair_env(monkeypatch, tmp_path, {}, reply=lambda prompt, model=None: next(replies))

    assert repair.process(stem + CONF) == "repaired"
    assert "we have to go know" in _read(stem + SRT)


def _ruled(stem, bucket, start):
    """A store whose one ruling sends the card "see you" at ``start`` to ``bucket`` when repair cannot judge it."""
    verdict = "reject" if bucket == "owed" else "correct"
    text = "see you " + "very " * 60 + "soon" if bucket == "unfittable" else "See you, Norway."
    return decisions.record({}, "see you", "see ya", verdict, text=text, episode=stem, line_start=start)


@pytest.mark.parametrize("anchored", [True, False], ids=["empty-reply", "no-reference"])
@pytest.mark.parametrize("bucket", ["rescued", "unfittable", "owed"])
def test_a_ruled_card_does_not_let_an_unjudged_rerun_overwrite_shipped_repairs(tmp_path, monkeypatch, bucket, anchored):
    first = 0.0 if anchored else 100.0
    stem = _shipped(
        tmp_path, [_card("we have to go know", start=first, logprob=-0.6), _card("see you", start=first + 10, logprob=-0.6)]
    )
    summary = _read(stem + ".dubtitles.repair-summary.json")
    _repair_env(monkeypatch, tmp_path, _ruled(stem, bucket, first + 10), reply="")

    assert repair.process(stem + CONF) == "refused"

    assert _read(stem + SRT) == "shipped repairs"
    assert _read(stem + ".dubtitles.repair-summary.json") == summary


def test_one_unreachable_target_among_empty_replies_still_refuses(tmp_path, monkeypatch):
    stem = _shipped(tmp_path, [_card("we have to go know", start=i * 3.0, logprob=-0.6) for i in range(11)])
    replies = iter([repair.LLM_UNREACHABLE] + [""] * 10)  # 1 of 11 is below the unreachable threshold
    _repair_env(monkeypatch, tmp_path, {}, reply=lambda prompt, model=None: next(replies))

    assert repair.process(stem + CONF) == "refused"
    assert _read(stem + SRT) == "shipped repairs"


def test_an_unjudged_rerun_whose_every_target_has_human_wording_still_rewrites(tmp_path, monkeypatch):
    stem = _shipped(tmp_path, [_card("see you", logprob=-0.6)])
    _repair_env(monkeypatch, tmp_path, _ruled(stem, "rescued", 0.0), reply="")

    assert repair.process(stem + CONF) == "repaired"
    assert "See you, Norway." in _read(stem + SRT)


def test_a_model_answer_on_a_line_whose_ruling_cannot_fit_counts_as_judged(tmp_path, monkeypatch):
    stem = _shipped(tmp_path, [_card("see you", logprob=-0.6)])
    _repair_env(monkeypatch, tmp_path, _ruled(stem, "unfittable", 0.0), reply="see ya")

    assert repair.process(stem + CONF) == "repaired"


def test_a_lost_pending_marker_is_reported_not_silent(tmp_path, monkeypatch, capsys):
    stem = _episode(tmp_path, "ep1", [_card("No way.")])
    real_write, real_pending = review_apply._write_srt, review_apply.write_pending
    calls = []

    def write_then_pass_looks(*args):
        real_write(*args)
        common.clear_pending(stem)

    def second_write_fails(*args, **kwargs):
        calls.append(1)
        return False if len(calls) == 2 else real_pending(*args, **kwargs)

    monkeypatch.setattr(review_apply, "_write_srt", write_then_pass_looks)
    monkeypatch.setattr(review_apply, "write_pending", second_write_fails)
    monkeypatch.setattr(decisions, "decisions_for", lambda *a, **k: (_scoped("correct", stem), None))

    review_apply.main([stem, "--apply"])

    assert "pending-delivery marker was lost" in capsys.readouterr().out


def test_plan_lines_judges_every_card_against_the_queue_it_was_given(tmp_path):
    stem = _episode(tmp_path, "ep1", [_card("No way.")])
    store = decisions.record({}, "No way.", "No day.", "correct", text="Norway.")
    unresolved.record(stem, "repair", "rejected_guard", original_text="No way.", proposed_text="No day.", source_start=0.0)
    unresolved.resolve(stem, 0, accept=False)
    queue = unresolved.items(stem)
    from_disk = review_apply.plan_lines(stem, store)["cards"]
    assert from_disk[0]["verdict"] == "correct", "precondition"
    (tmp_path / "ep1.dubtitles.unresolved.jsonl").unlink()

    assert review_apply.plan_lines(stem, store, queue=queue)["cards"][0]["verdict"] == "correct"
