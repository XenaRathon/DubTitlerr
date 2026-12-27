"""Issue #280: a deleted sidecar in sidecar mode is made again only when asked for on the review page.

A deleted delivered sidecar keeps its valid stamp, so no merge pass or generate run acts on it: the episode stays
skipped as done. The review page reports the missing delivery and offers an explicit action; that action restores the
stored byte-exact copy or re-renders from stored data (conf.json, its repair summary, stored human decisions and the
video's embedded signs for an .ass), never starts a transcription or a model call, and leaves no new file beside the
video when it fails.
"""

import json
import os
import stat
import subprocess
import sys

import pytest

import common
import mux

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MERGE_PASS = os.path.join(REPO, "merge_pass.sh")
SRT, ASS, STAMP = ".eng.dubtitles.srt", ".eng.dubtitles.ass", common.STAMP_SUFFIX
CONF = ".dubtitles.conf.json"
SUMMARY = ".dubtitles.repair-summary.json"
VIDEO_BYTES = b"original-video-bytes"
SRT_BODY = "1\n00:00:01,000 --> 00:00:02,000\nHello.\n\n"


@pytest.fixture(autouse=True)
def _sidecar_env(monkeypatch):
    for key in ("OUTPUT_MODE", "OUTPUT_SUFFIX", "DECISIONS_APPLY", "REVIEW_GATE_SHOWS"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(common, "OUTPUT_ROOT", "")
    monkeypatch.setattr(mux, "REVIEW_GATE_SHOWS", [])


def _conf(stem, text="Hello again."):
    rows = [{"start": 1.0, "end": 2.0, "text": text, "source_start": 1.0, "source_end": 2.0}]
    with open(stem + CONF, "w") as f:
        json.dump(rows, f)


def _summary(stem, lines=None, repaired=None):
    lines = lines if lines is not None else []
    doc = {"repaired": len(lines) if repaired is None else repaired, "repaired_lines": lines}
    with open(stem + SUMMARY, "w") as f:
        json.dump(doc, f)


def _episode(tmp_path, name="ep", body=SRT_BODY):
    video = tmp_path / (name + ".mkv")
    video.write_bytes(VIDEO_BYTES)
    stem = str(tmp_path / name)
    with open(stem + SRT, "w") as f:
        f.write(body)
    _conf(stem)
    common.write_pending(stem, str(video))
    return str(video), stem


def _delivered(tmp_path, monkeypatch, name="ep", body=SRT_BODY):
    video, stem = _episode(tmp_path, name=name, body=body)
    monkeypatch.setattr(mux.os, "chown", lambda *a, **k: None)
    assert mux.process(video, apply=True) == "sidecar"
    shipped = open(stem + SRT, "rb").read()
    return video, stem, shipped


def _generate():
    import types

    if "faster_whisper" not in sys.modules:
        fake = types.ModuleType("faster_whisper")
        fake.WhisperModel = object
        sys.modules["faster_whisper"] = fake
    import generate

    return generate


# --- the merge pass ---------------------------------------------------------------------------------------------------


_STUB = """\
import os, sys
sys.path.insert(0, {repo!r})
import common
common.OUTPUT_ROOT = ""
name = {name!r}
arg = sys.argv[-1]
for suffix in (".dubtitles.conf.json", ".eng.dubtitles.srt", ".mkv", ".mp4"):
    if arg.endswith(suffix):
        stem = arg[: -len(suffix)]
        break
with open(os.environ["CALLLOG"], "a") as f:
    f.write(name + " " + os.path.basename(stem) + "\\n")
common.write_stage(stem, name, "ok")
if name == "signs" and os.environ.get("STUB_SIGNS_BUILDS_ASS") == "1":
    open(stem + ".eng.dubtitles.ass", "w").write("[Script Info]\\n")
    os.remove(stem + ".eng.dubtitles.srt")
"""


def _app(tmp_path):
    app = tmp_path / "app"
    if app.exists():
        return app
    app.mkdir()
    for name, script in (("repair", "repair.py"), ("signs", "dub_signs_merge.py")):
        (app / script).write_text(_STUB.format(repo=REPO, name=name))
    (app / "mux.py").symlink_to(os.path.join(REPO, "mux.py"))
    (app / "shell").mkdir()
    (app / "shell" / "lib.sh").write_text(open(os.path.join(REPO, "shell", "lib.sh")).read())
    return app


def _fake_bin(tmp_path, name):
    bindir = tmp_path / "fakebin"
    bindir.mkdir(exist_ok=True)
    p = bindir / name
    p.write_text("#!/bin/sh\nexit 0\n")
    p.chmod(p.stat().st_mode | stat.S_IEXEC | stat.S_IXGRP | stat.S_IXOTH)
    return str(bindir)


def _library(tmp_path, name="ep01"):
    root = tmp_path / "library"
    show = root / "Show"
    show.mkdir(parents=True)
    video = show / (name + ".mkv")
    video.write_bytes(VIDEO_BYTES)
    stem = str(show / name)
    with open(stem + SRT, "w") as f:
        f.write("1\n00:00:01,000 --> 00:00:02,000\nOriginal.\n")
    _conf(stem)
    common.write_pending(stem, str(video))
    (tmp_path / "calls.log").write_text("")
    return root, stem, str(video)


def _pass(tmp_path, root, **env_extra):
    app = _app(tmp_path)
    bindir = _fake_bin(tmp_path, "mkvmerge")
    _fake_bin(tmp_path, "ffmpeg")
    env = dict(os.environ)
    env["PATH"] = bindir + os.pathsep + env["PATH"]
    for key in ("OUTPUT_MODE", "OUTPUT_SUFFIX"):
        env.pop(key, None)
    env["MIN_FREE_GB"] = "0"
    env["MUX_BACKUP_MIN_FREE_PCT"] = "0"
    env.update(MERGE_ROOTS=str(root), APP_DIR=str(app), PYTHONPATH=REPO, CALLLOG=str(tmp_path / "calls.log"))
    env.update({k: str(v) for k, v in env_extra.items()})
    res = subprocess.run(["/bin/sh", MERGE_PASS], env=env, cwd=str(root), capture_output=True, text=True, timeout=120)
    return res, (tmp_path / "calls.log").read_text().split("\n")[:-1]


def test_no_merge_pass_redelivers_a_deleted_sidecar_on_its_own(tmp_path):
    root, stem, _video = _library(tmp_path)
    res, calls = _pass(tmp_path, root)
    assert sorted(calls) == ["repair ep01", "signs ep01"], (calls, res.stdout, res.stderr)
    assert os.path.exists(stem + SRT)
    os.remove(stem + SRT)
    (tmp_path / "calls.log").write_text("")

    res, calls = _pass(tmp_path, root)
    assert not os.path.exists(stem + SRT) and not os.path.exists(stem + ASS), res.stdout + res.stderr
    assert calls == [], "a deleted sidecar must not trigger any stage on a pass: " + res.stdout
    assert "MERGE PASS COMPLETE" in res.stdout
    assert "rebuilt" not in res.stdout and "sidecar kept" not in res.stdout


def test_mux_process_does_not_redeliver_a_deleted_sidecar_without_a_request(tmp_path, monkeypatch):
    video, stem, _shipped = _delivered(tmp_path, monkeypatch)
    os.remove(stem + SRT)

    assert mux.process(video, apply=True) == "no-sub"
    assert not os.path.exists(stem + SRT) and not os.path.exists(stem + ASS)


def test_only_the_requested_episode_is_touched(tmp_path, monkeypatch):
    video1, stem1, shipped1 = _delivered(tmp_path, monkeypatch, name="ep01")
    _video2, stem2, _shipped2 = _delivered(tmp_path, monkeypatch, name="ep02")
    os.remove(stem1 + SRT)
    keep_before = (os.stat(stem2 + SRT).st_mtime_ns, open(stem2 + SRT, "rb").read())

    assert mux.redeliver_deleted_sidecar(stem1, apply=True) == "sidecar"
    assert open(stem1 + SRT, "rb").read() == shipped1
    assert (os.stat(stem2 + SRT).st_mtime_ns, open(stem2 + SRT, "rb").read()) == keep_before


# --- the review page and its action -----------------------------------------------------------------------------------


def test_the_review_page_reports_the_missing_sidecar_and_offers_make_it_again(tmp_path, monkeypatch):
    import review_server

    video, stem, _shipped = _delivered(tmp_path, monkeypatch)
    monkeypatch.setattr(review_server, "known_stems", lambda: [stem])

    doc = review_server.handle_episode(stem)
    assert doc["missing_sidecar"] is False
    assert 'id="redeliver"' not in review_server.render_page(stem)

    os.remove(stem + SRT)
    doc = review_server.handle_episode(stem)
    assert doc["missing_sidecar"] is True
    assert doc["missing_sidecar_name"] == os.path.basename(stem + SRT)
    page = review_server.render_page(stem)
    assert 'id="redeliver"' in page
    assert "/api/redeliver" in page
    assert "Make subtitle again" in page
    assert "delivered subtitle is missing" in page.lower()
    assert "transcription" in page.lower() and "model call" in page.lower()


def test_the_index_lists_a_missing_sidecar_episode_with_no_open_lines(tmp_path, monkeypatch):
    import review_server

    video, stem, _shipped = _delivered(tmp_path, monkeypatch, name="Zqxprobe S01E07")
    os.remove(stem + SRT)
    monkeypatch.setattr(review_server, "known_stems", lambda: [stem])

    eps = review_server.handle_index()["episodes"]
    assert [e["stem"] for e in eps] == [stem]
    ep = eps[0]
    assert ep["missing_sidecar"] is True
    assert ep["pending"] == 0 and ep["admitted"] == 0 and ep["refused"] == 0
    assert ep["missing_sidecar_name"] == os.path.basename(stem + SRT)

    page = review_server.render_page()
    assert "Zqxprobe S01E07" in page
    assert "subtitle missing" in page
    assert 'data-missing="1"' in page
    assert "?stem=" in page
    episode_page = review_server.render_page(stem)
    assert 'id="redeliver"' in episode_page
    assert "Make subtitle again" in episode_page

    res = review_server.handle_redeliver(stem)
    assert res["ok"] is True and res["redelivered"] is True, res
    assert review_server.handle_index()["episodes"] == []
    assert "subtitle missing" not in review_server.render_page()


def test_missing_sidecar_state_is_cached_with_the_stems_walk(tmp_path, monkeypatch):
    import review_server

    video, stem, _shipped = _delivered(tmp_path, monkeypatch)
    os.remove(stem + SRT)
    monkeypatch.setattr(review_server, "ROOTS", [str(tmp_path)])
    monkeypatch.setattr(review_server, "_STEMS_CACHE", None)
    monkeypatch.setattr(review_server, "_QUEUE_CACHE", {})
    monkeypatch.setattr(review_server, "_MISSING_SIDECARS", {})
    monkeypatch.setattr(review_server, "_MISSING_KEY", None)
    reads = []
    real_read_stamp = common.read_stamp

    def watch(path):
        reads.append(path)
        return real_read_stamp(path)

    monkeypatch.setattr(common, "read_stamp", watch)

    assert [e["stem"] for e in review_server.handle_index()["episodes"]] == [stem]
    assert len(reads) == 1, "the cold stems walk reads the stamp once for the missing episode"
    assert [e["stem"] for e in review_server.handle_index()["episodes"]] == [stem]
    assert len(reads) == 1, "a warm index request reuses the cached missing-sidecar state"


def test_forget_drops_the_cached_missing_sidecar_state_on_a_real_walk(tmp_path, monkeypatch):
    import review_server

    video, stem, _shipped = _delivered(tmp_path, monkeypatch)
    os.remove(stem + SRT)
    monkeypatch.setattr(review_server, "ROOTS", [str(tmp_path)])
    monkeypatch.setattr(review_server, "_STEMS_CACHE", None)
    monkeypatch.setattr(review_server, "_QUEUE_CACHE", {})
    monkeypatch.setattr(review_server, "_MISSING_SIDECARS", {})
    monkeypatch.setattr(review_server, "_MISSING_KEY", None)

    assert [e["stem"] for e in review_server.handle_index()["episodes"]] == [stem]
    assert review_server._MISSING_SIDECARS.get(stem), "the real cached walk recorded the missing sidecar"

    res = review_server.handle_redeliver(stem)
    assert res["ok"] is True and res["redelivered"] is True, res
    assert stem not in review_server._MISSING_SIDECARS, "forget() must drop the one stem it changed"
    assert review_server.handle_index()["episodes"] == [], "a warm index must not keep listing the restored episode"


def test_a_crafted_stem_is_refused_before_any_path_use(tmp_path, monkeypatch):
    import review_server

    video, stem, _shipped = _delivered(tmp_path, monkeypatch)
    os.remove(stem + SRT)
    monkeypatch.setattr(review_server, "known_stems", lambda: [stem])
    crafted = [
        stem + "/../../etc/passwd",
        str(tmp_path / "sibling") + "/ep",
        "",
    ]
    for bad in crafted:
        assert review_server.handle_redeliver(bad).get("error") == "unknown episode"

    # Even a traversal string mistakenly present in the discovered list is refused by containment.
    traversal = str(tmp_path / "lib" / ".." / "outside" / "ep")
    monkeypatch.setattr(review_server, "known_stems", lambda: [traversal])
    assert review_server._resolve(traversal) is None
    assert review_server.handle_redeliver(traversal).get("error") == "unknown episode"


def test_redelivery_still_works_with_output_root_set(tmp_path, monkeypatch):
    import review_server

    media = tmp_path / "media" / "Show"
    out = tmp_path / "out" / "Show"
    media.mkdir(parents=True)
    out.mkdir(parents=True)
    monkeypatch.setattr(common, "MEDIA_ROOT", str(tmp_path / "media"))
    monkeypatch.setattr(common, "OUTPUT_ROOT", str(tmp_path / "out"))
    video = media / "ep.mkv"
    video.write_bytes(VIDEO_BYTES)
    stem = str(media / "ep")
    body = "1\n00:00:01,000 --> 00:00:02,000\nHello.\n\n"
    srt = media / "ep.eng.dubtitles.srt"
    srt.write_text(body)
    common.write_stamp(stem + STAMP, str(video), mode="sidecar", sidecar=srt.name, stages={"repair": True})
    copy_path = common.delivered_copy_path(stem, create=True)
    with open(copy_path, "w") as f:
        f.write(body)
    srt.unlink()
    monkeypatch.setattr(review_server, "known_stems", lambda: [stem])
    monkeypatch.setattr(mux.os, "chown", lambda *a, **k: None)

    res = review_server.handle_redeliver(stem)
    assert res["ok"] is True and res["redelivered"] is True, res
    assert srt.read_bytes() == body.encode()


def test_the_review_action_makes_the_sidecar_again_from_stored_data(tmp_path, monkeypatch):
    import review_server

    video, stem, shipped = _delivered(tmp_path, monkeypatch)
    monkeypatch.setattr(review_server, "known_stems", lambda: [stem])
    os.remove(stem + SRT)
    monkeypatch.setitem(sys.modules, "repair", None)  # no model path may even import

    res = review_server.handle_redeliver(stem)
    assert res["ok"] is True and res["redelivered"] is True, res
    assert open(stem + SRT, "rb").read() == shipped
    assert review_server.handle_episode(stem)["missing_sidecar"] is False


def test_redeliver_refuses_an_episode_whose_sidecar_is_present(tmp_path, monkeypatch):
    import review_server

    _video, stem, _shipped = _delivered(tmp_path, monkeypatch)
    monkeypatch.setattr(review_server, "known_stems", lambda: [stem])

    res = review_server.handle_redeliver(stem)
    assert res["ok"] is False and res["status"] == "not-missing"
    assert res["error"]


# --- no transcription or model call; mux mode unchanged ---------------------------------------------------------------


def test_redelivery_replays_stored_summary_repairs_without_a_model(tmp_path, monkeypatch):
    video, stem = _episode(tmp_path, body="1\n00:00:01,000 --> 00:00:02,000\nhello again raw\n\n")
    _conf(stem, "hello again raw")
    _summary(stem, [{"orig": "hello again raw", "repaired": "Hello again."}])
    with open(stem + SRT, "w") as f:
        f.write("1\n00:00:01,000 --> 00:00:02,000\nHello again.\n\n")
    monkeypatch.setattr(mux.os, "chown", lambda *a, **k: None)
    assert mux.process(video, apply=True) == "sidecar"
    os.remove(common.delivered_copy_path(stem))
    os.remove(stem + SRT)
    monkeypatch.setitem(sys.modules, "repair", None)

    assert mux.redeliver_deleted_sidecar(stem, apply=True) == "sidecar"
    assert "Hello again." in open(stem + SRT).read()
    assert common.stamp_valid(common.read_stamp(stem + STAMP), video)


def test_redelivery_of_a_deleted_ass_rebuilds_signs_deterministically_without_repair(tmp_path, monkeypatch):
    import dub_signs_merge

    video, stem = _episode(tmp_path)
    with open(stem + ASS, "w") as f:
        f.write("[Script Info]\n")
    os.remove(stem + SRT)
    _summary(stem, [])
    monkeypatch.setattr(mux.os, "chown", lambda *a, **k: None)
    assert mux.process(video, apply=True) == "sidecar"
    delivered = stem + ASS
    assert os.path.exists(delivered)
    os.remove(common.delivered_copy_path(stem))  # force the legacy rebuild path through the signs stage
    os.remove(delivered)
    calls = []

    def fake_build(video_path, dub_srt, out_part):
        calls.append((video_path, dub_srt, out_part))
        with open(out_part, "w") as f:
            f.write("[Script Info]\n")
        return "ok", 1, 1

    monkeypatch.setattr(dub_signs_merge, "build", fake_build)
    monkeypatch.setitem(sys.modules, "repair", None)

    assert mux.redeliver_deleted_sidecar(stem, apply=True) == "sidecar"
    assert os.path.exists(stem + ASS) and not os.path.exists(stem + SRT)
    assert calls and calls[0][0] == video
    assert common.read_stamp(stem + STAMP)["sidecar"] == os.path.basename(stem + ASS)


def test_generate_does_not_queue_or_load_a_model_for_a_deleted_sidecar(tmp_path, monkeypatch, capsys):
    generate = _generate()
    video, stem, _shipped = _delivered(tmp_path, monkeypatch)
    os.remove(stem + SRT)

    assert generate._tier_for_file(video) is None, "a valid stamp stays generate's skip guard"
    assert generate.process(video) == "already-muxed"
    monkeypatch.setattr(sys, "argv", ["generate.py", video])
    monkeypatch.setattr(generate, "load_glossary", lambda: None)
    monkeypatch.setattr(generate, "_provider_name", lambda: None)
    monkeypatch.setattr(generate, "_load_model", lambda *a, **k: (_ for _ in ()).throw(AssertionError("model loaded")))
    generate.main()
    assert "nothing to transcribe (all done)" in capsys.readouterr().out


def test_mux_mode_refuses_redelivery_and_merge_pass_leaves_it_alone(tmp_path, monkeypatch):
    import review_server

    video, stem, _shipped = _delivered(tmp_path, monkeypatch)
    monkeypatch.setattr(review_server, "known_stems", lambda: [stem])
    os.remove(stem + SRT)
    monkeypatch.setitem(os.environ, "OUTPUT_MODE", "mux")

    assert mux.redeliver_deleted_sidecar(stem, apply=True) == "mux-mode"
    res = review_server.handle_redeliver(stem)
    assert res["ok"] is False and res["status"] == "mux-mode"
    assert not os.path.exists(stem + SRT) and not os.path.exists(stem + ASS)


def test_mux_mode_episode_never_offers_or_rebuilds_a_sidecar(tmp_path, monkeypatch):
    import review_server

    video, stem = _episode(tmp_path)
    os.remove(stem + SRT)
    common.write_stamp(stem + STAMP, video, mode="mux")
    monkeypatch.setenv("OUTPUT_MODE", "mux")
    monkeypatch.setattr(review_server, "known_stems", lambda: [stem])
    monkeypatch.setattr(review_server, "ROOTS", [str(tmp_path)])
    (tmp_path / "calls.log").write_text("")

    doc = review_server.handle_episode(stem)
    assert doc["missing_sidecar"] is False
    assert mux.redeliver_deleted_sidecar(stem, apply=True) == "mux-mode"
    assert not os.path.exists(stem + SRT) and not os.path.exists(stem + ASS)


# --- failed re-delivery leaves no new file; stale copy / size-only never ship a missing correction -----------------------


def _patch_store(monkeypatch, store):
    import decisions

    monkeypatch.setattr(decisions, "decisions_for", lambda *a, **k: (store, "Show"))
    monkeypatch.setattr(mux, "decisions_for", lambda *a, **k: (store, "Show"))


def _deliver_then_delete_legacy(tmp_path, monkeypatch, store, delivered_text):
    video, stem = _episode(tmp_path, body=f"1\n00:00:01,000 --> 00:00:02,000\n{delivered_text}\n\n")
    _conf(stem, "hello again raw")
    _summary(stem, [])
    _patch_store(monkeypatch, store)
    monkeypatch.setattr(mux.os, "chown", lambda *a, **k: None)
    assert mux.process(video, apply=True) == "sidecar"
    shipped = open(stem + SRT, "rb").read()
    os.remove(common.delivered_copy_path(stem))  # exercise stored-decision replay, not the byte copy
    os.remove(stem + SRT)
    assert mux.redeliver_deleted_sidecar(stem, apply=True) == "sidecar"
    return stem, shipped


def test_a_ruled_card_outside_the_model_targets_keeps_its_human_wording_on_request(tmp_path, monkeypatch):
    import decisions
    import unresolved

    orig, proposed, wording = "hello again raw", "hello again model", "Hello again, Zoro."
    video_stem = str(tmp_path / "ep")
    store = decisions.record({}, orig, proposed, "correct", text=wording, episode=video_stem, line_start=1.0)
    unresolved.record(video_stem, "repair_applied", "accepted", original_text=orig, proposed_text=proposed, source_start=1.0)
    unresolved.resolve(video_stem, len(unresolved.items(video_stem)) - 1, True)
    stem, shipped = _deliver_then_delete_legacy(tmp_path, monkeypatch, store, wording)
    assert wording in open(stem + SRT).read()
    assert open(stem + SRT, "rb").read() == shipped


def test_a_skipped_rescued_card_keeps_its_human_wording_on_request(tmp_path, monkeypatch):
    import decisions

    orig, wording = "hello again raw", "Hello again, Zoro."
    store = decisions.record({}, orig, "a model proposal it never made", "correct", text=wording)
    stem, shipped = _deliver_then_delete_legacy(tmp_path, monkeypatch, store, wording)
    assert wording in open(stem + SRT).read()
    assert open(stem + SRT, "rb").read() == shipped


def test_a_failed_ass_rebuild_leaves_no_new_file_beside_the_video(tmp_path, monkeypatch):
    video, stem = _episode(tmp_path)
    with open(stem + ASS, "w") as f:
        f.write("[Script Info]\n")
    os.remove(stem + SRT)
    _summary(stem, [])
    monkeypatch.setattr(mux.os, "chown", lambda *a, **k: None)
    assert mux.process(video, apply=True) == "sidecar"
    os.remove(common.delivered_copy_path(stem))
    os.remove(stem + ASS)
    import dub_signs_merge

    monkeypatch.setattr(dub_signs_merge, "build", lambda *a, **k: ("build-error", 0, 0))

    assert mux.redeliver_deleted_sidecar(stem, apply=True) == "no-stored-subtitle"
    assert not os.path.exists(stem + SRT)
    assert not os.path.exists(stem + ASS)
    assert not os.path.exists(stem + ASS + ".part")


def test_a_failed_rebuild_when_signs_cannot_be_imported_leaves_no_new_file(tmp_path, monkeypatch):
    video, stem = _episode(tmp_path)
    with open(stem + ASS, "w") as f:
        f.write("[Script Info]\n")
    os.remove(stem + SRT)
    _summary(stem, [])
    monkeypatch.setattr(mux.os, "chown", lambda *a, **k: None)
    assert mux.process(video, apply=True) == "sidecar"
    os.remove(common.delivered_copy_path(stem))
    os.remove(stem + ASS)
    monkeypatch.setitem(sys.modules, "dub_signs_merge", None)

    assert mux.redeliver_deleted_sidecar(stem, apply=True) == "no-stored-subtitle"
    assert not os.path.exists(stem + SRT) and not os.path.exists(stem + ASS)


def test_a_failed_delivery_leaves_no_new_file_beside_the_video(tmp_path, monkeypatch):
    video, stem, _shipped = _delivered(tmp_path, monkeypatch)
    os.remove(stem + SRT)

    def fail_stamp(*a, **k):
        raise OSError("disk full")

    monkeypatch.setattr(mux, "write_stamp", fail_stamp)
    assert mux.redeliver_deleted_sidecar(stem, apply=True) == "sidecar-write-failed"
    assert not os.path.exists(stem + SRT)
    assert not os.path.exists(stem + ASS)


def test_a_failed_copy_write_removes_the_old_copy_instead_of_restoring_stale_text(tmp_path, monkeypatch, capsys):
    video, stem = _episode(tmp_path, body="1\n00:00:01,000 --> 00:00:02,000\nhello again raw\n\n")
    _conf(stem, "hello again raw")
    _summary(stem, [])
    monkeypatch.setattr(mux.os, "chown", lambda *a, **k: None)
    first = "1\n00:00:01,000 --> 00:00:02,000\nZolo.\n\n"
    second = "1\n00:00:01,000 --> 00:00:02,000\nZoro.\n\n"
    with open(stem + SRT, "w") as f:
        f.write(first)
    common.write_pending(stem, video)
    assert mux.process(video, apply=True) == "sidecar"
    copy_path = common.delivered_copy_path(stem)
    assert os.path.exists(copy_path)
    with open(stem + SRT, "w") as f:
        f.write(second)
    os.remove(stem + STAMP)
    common.write_pending(stem, video)

    def fail_copy(*a, **k):
        raise OSError("disk full")

    monkeypatch.setattr(mux, "_copy_file_atomic", fail_copy)
    assert mux.process(video, apply=True) == "sidecar"
    assert not os.path.exists(copy_path), "a failed copy write must remove the previous delivery's copy"
    assert "could not store the delivered copy" in capsys.readouterr().out

    os.remove(stem + SRT)
    result = mux.redeliver_deleted_sidecar(stem, apply=True)
    assert b"Zolo." not in (open(stem + SRT, "rb").read() if os.path.exists(stem + SRT) else b""), result
    assert result in ("sidecar", "no-stored-subtitle")


def test_a_stale_stored_copy_with_wrong_bytes_is_refused(tmp_path, monkeypatch):
    video, stem, _shipped = _delivered(tmp_path, monkeypatch, body="1\n00:00:01,000 --> 00:00:02,000\nZolo is here.\n\n")
    copy_path = common.delivered_copy_path(stem)
    with open(copy_path, "w") as f:
        f.write("1\n00:00:01,000 --> 00:00:02,000\nZoro is here.\n\n")  # same length, not what the stamp recorded
    os.remove(stem + SRT)

    assert mux.redeliver_deleted_sidecar(stem, apply=True) == "no-stored-subtitle"
    assert not os.path.exists(stem + SRT)


@pytest.mark.parametrize("summary_case", ["missing", "corrupt", "inconsistent"])
def test_a_size_only_match_never_ships_an_unreplayed_correction(tmp_path, monkeypatch, summary_case):
    """A legacy delivery with no stored copy cannot prove a same-length raw card equals what shipped unless the
    repair summary is readable and complete; refuse instead of shipping 'Zolo is here.' over 'Zoro is here.'."""
    video = tmp_path / "ep.mkv"
    video.write_bytes(VIDEO_BYTES)
    stem = str(tmp_path / "ep")
    raw = "1\n00:00:01,000 --> 00:00:02,000\nZolo is here.\n\n"
    shipped = "1\n00:00:01,000 --> 00:00:02,000\nZoro is here.\n\n"
    _conf(stem, "Zolo is here.")
    with open(stem + SRT, "w") as f:
        f.write(shipped)
    common.write_stamp(stem + STAMP, video, mode="sidecar", sidecar=os.path.basename(stem + SRT), stages={"repair": True})
    os.remove(stem + SRT)
    if summary_case == "corrupt":
        with open(stem + SUMMARY, "w") as f:
            f.write("{not json")
    elif summary_case == "inconsistent":
        _summary(stem, [], repaired=1)
    monkeypatch.setitem(sys.modules, "repair", None)

    assert mux.redeliver_deleted_sidecar(stem, apply=True) == "no-stored-subtitle"
    assert not os.path.exists(stem + SRT)
    assert not (raw in open(stem + SRT).read() if os.path.exists(stem + SRT) else False)


def test_legacy_rebuild_refuses_when_decisions_apply_is_off(tmp_path, monkeypatch, capsys):
    video, stem, _shipped = _delivered(tmp_path, monkeypatch)
    _summary(stem, [])
    os.remove(common.delivered_copy_path(stem))
    os.remove(stem + SRT)
    monkeypatch.setenv("DECISIONS_APPLY", "0")

    assert mux.redeliver_deleted_sidecar(stem, apply=True) == "no-stored-subtitle"
    assert not os.path.exists(stem + SRT)
    out = capsys.readouterr().out
    assert "DECISIONS_APPLY" in out and "refusing" in out


def test_a_pending_recovery_marker_refuses_redelivery_before_process(tmp_path, monkeypatch):
    video, stem, _shipped = _delivered(tmp_path, monkeypatch)
    os.remove(stem + SRT)
    with open(stem + mux.RECOVERY_SUFFIX, "w") as f:
        f.write("{}")
    monkeypatch.setattr(
        mux, "process", lambda *a, **k: (_ for _ in ()).throw(AssertionError("process must not run while recovery is pending"))
    )

    assert mux.redeliver_deleted_sidecar(stem, apply=True) == "recovery-pending"
    assert not os.path.exists(stem + SRT)


def test_a_successful_mux_removes_the_delivered_copy(tmp_path, monkeypatch):
    video, stem, _shipped = _delivered(tmp_path, monkeypatch)
    copy_path = common.delivered_copy_path(stem)
    assert os.path.exists(copy_path)
    monkeypatch.setenv("OUTPUT_MODE", "mux")
    common.write_pending(stem, video)
    monkeypatch.setattr(mux, "verify", lambda orig, out: "ok")
    monkeypatch.setattr(
        mux,
        "identify",
        lambda p: {"tracks": [{"id": 0, "type": "audio", "properties": {"language": "eng", "default_track": True}}]},
    )
    real_run = subprocess.run

    def fake_mkvmerge(cmd, **kw):
        if "-o" in cmd:
            out = cmd[cmd.index("-o") + 1]
            with open(out, "wb") as f:
                f.write(b"muxed-episode-bytes")
            return 0
        return real_run(cmd, **kw)

    monkeypatch.setattr(mux.subprocess, "run", fake_mkvmerge)

    assert mux.process(video, apply=True) == "muxed"
    assert not os.path.exists(copy_path), "a switched-to-mux library must not keep a stale delivered copy"


def test_a_legacy_delivery_without_a_stored_copy_refuses_to_ship_different_bytes(tmp_path, monkeypatch, capsys):
    video = tmp_path / "ep.mkv"
    video.write_bytes(VIDEO_BYTES)
    stem = str(tmp_path / "ep")
    _conf(stem, "hello again raw")
    _summary(stem, [])
    with open(stem + SRT, "w") as f:
        f.write("1\n00:00:16,000 --> 00:00:17,000\nHello again, Zoro.\n\n")
    common.write_stamp(stem + STAMP, video, mode="sidecar", sidecar=os.path.basename(stem + SRT), stages={"repair": True})
    os.remove(stem + SRT)

    assert mux.redeliver_deleted_sidecar(stem, apply=True) == "no-stored-subtitle"
    assert not os.path.exists(stem + SRT)
    out = capsys.readouterr().out
    assert "refusing" in out
