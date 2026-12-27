"""Issue #280: a deleted sidecar in sidecar mode is delivered again from stored data.

The stamp survives the deletion, so generate treats the episode as done and the merge pass has no subtitle file to
iterate. Re-delivery must use the data already stored for the episode (`conf.json`, plus its stored repair summary for
repaired text and the video's embedded signs for an `.ass`), never start a transcription or a model call, and never
touch an episode whose sidecar is still there.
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
VIDEO_BYTES = b"original-video-bytes"


@pytest.fixture(autouse=True)
def _sidecar_env(monkeypatch):
    for key in ("OUTPUT_MODE", "OUTPUT_SUFFIX"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(common, "OUTPUT_ROOT", "")


def _conf(stem, text="Hello again."):
    rows = [{"start": 1.0, "end": 2.0, "text": text, "source_start": 1.0, "source_end": 2.0}]
    with open(stem + CONF, "w") as f:
        json.dump(rows, f)


def _episode(tmp_path, name="ep"):
    video = tmp_path / (name + ".mkv")
    video.write_bytes(VIDEO_BYTES)
    stem = str(tmp_path / name)
    with open(stem + SRT, "w") as f:
        f.write("1\n00:00:01,000 --> 00:00:02,000\nHello.\n")
    _conf(stem)
    common.write_pending(stem, str(video))
    return str(video), stem


def _generate():
    import types

    if "faster_whisper" not in sys.modules:
        fake = types.ModuleType("faster_whisper")
        fake.WhisperModel = object
        sys.modules["faster_whisper"] = fake
    import generate

    return generate


# --- the merge pass end to end -----------------------------------------------------------------------------------------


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


def test_a_deleted_sidecar_is_delivered_again_without_running_repair_or_signs(tmp_path):
    root, stem, _video = _library(tmp_path)
    res, calls = _pass(tmp_path, root)
    assert calls == ["repair ep01", "signs ep01"], (calls, res.stdout, res.stderr)
    assert os.path.exists(stem + SRT)
    shipped = open(stem + SRT, "rb").read()
    os.remove(stem + SRT)
    (tmp_path / "calls.log").write_text("")

    res, calls = _pass(tmp_path, root)
    assert os.path.exists(stem + SRT), res.stdout + res.stderr
    assert open(stem + SRT, "rb").read() == shipped, "re-delivery must reproduce exactly what was shipped"
    assert calls == [], "re-delivery must not re-run repair (a model call) or signs: " + res.stdout
    assert "MERGE PASS COMPLETE" in res.stdout


def test_only_the_episode_whose_sidecar_is_gone_is_touched(tmp_path):
    root, stem1, _ = _library(tmp_path, "ep01")
    show = os.path.join(str(root), "Show")
    video2 = os.path.join(show, "ep02.mkv")
    with open(video2, "wb") as f:
        f.write(VIDEO_BYTES)
    stem2 = os.path.join(show, "ep02")
    with open(stem2 + SRT, "w") as f:
        f.write("1\n00:00:01,000 --> 00:00:02,000\nOther.\n")
    _conf(stem2)
    common.write_pending(stem2, video2)
    res, calls = _pass(tmp_path, root)
    assert sorted(calls) == ["repair ep01", "repair ep02", "signs ep01", "signs ep02"], (calls, res.stdout)
    os.remove(stem1 + SRT)
    keep_before = (os.stat(stem2 + SRT).st_mtime_ns, open(stem2 + SRT).read())
    (tmp_path / "calls.log").write_text("")

    res, _ = _pass(tmp_path, root)
    assert os.path.exists(stem1 + SRT), res.stdout + res.stderr
    assert (os.stat(stem2 + SRT).st_mtime_ns, open(stem2 + SRT).read()) == keep_before
    assert (tmp_path / "calls.log").read_text() == "", "the episode with its sidecar still present must not be re-run"


# --- no transcription or model call, stored data only ------------------------------------------------------------------


def test_generate_does_not_queue_or_load_a_model_for_a_deleted_sidecar(tmp_path, monkeypatch, capsys):
    generate = _generate()
    video, stem = _episode(tmp_path)
    assert mux.process(video, apply=True) == "sidecar"
    os.remove(stem + SRT)

    assert generate._tier_for_file(video) is None, "a valid stamp stays generate's skip guard"
    assert generate.process(video) == "already-muxed"
    monkeypatch.setattr(sys, "argv", ["generate.py", video])
    monkeypatch.setattr(generate, "load_glossary", lambda: None)
    monkeypatch.setattr(generate, "_provider_name", lambda: None)
    monkeypatch.setattr(generate, "_load_model", lambda *a, **k: (_ for _ in ()).throw(AssertionError("model loaded")))
    generate.main()
    assert "nothing to transcribe (all done)" in capsys.readouterr().out


def test_a_deleted_sidecar_is_rebuilt_from_stored_repairs_without_a_model(tmp_path, monkeypatch):
    video, stem = _episode(tmp_path)
    # A legacy delivery (before the stored copy existed): conf holds raw ASR, the summary holds the shipped repair.
    _conf(stem, "hello again raw")
    with open(stem + ".dubtitles.repair-summary.json", "w") as f:
        json.dump({"repaired": 1, "repaired_lines": [{"orig": "hello again raw", "repaired": "Hello again."}]}, f)
    with open(stem + SRT, "w") as f:
        f.write("1\n00:00:01,000 --> 00:00:02,000\nHello again.\n\n")
    assert mux.process(video, apply=True) == "sidecar"
    os.remove(common.delivered_copy_path(stem))
    os.remove(stem + SRT)
    monkeypatch.setattr(mux.os, "chown", lambda *a, **k: None)

    assert mux.process(video, apply=True) == "sidecar"
    assert "Hello again." in open(stem + SRT).read()
    assert common.stamp_valid(common.read_stamp(stem + STAMP), video)


def test_a_deleted_ass_sidecar_is_rebuilt_with_the_signs_stage(tmp_path, monkeypatch):
    video, stem = _episode(tmp_path)
    with open(stem + ASS, "w") as f:
        f.write("[Script Info]\n")
    os.remove(stem + SRT)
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

    import dub_signs_merge

    monkeypatch.setattr(dub_signs_merge, "build", fake_build)
    monkeypatch.setattr(mux.os, "chown", lambda *a, **k: None)
    # No repair/model import may be needed for the re-delivery path.
    monkeypatch.setitem(sys.modules, "repair", None)

    assert mux.process(video, apply=True) == "sidecar"
    assert os.path.exists(stem + ASS) and not os.path.exists(stem + SRT)
    assert calls and calls[0][0] == video
    assert common.read_stamp(stem + STAMP)["sidecar"] == os.path.basename(stem + ASS)


# --- mux mode is unchanged ----------------------------------------------------------------------------------------------


def test_mux_mode_never_rebuilds_a_sidecar(tmp_path, monkeypatch):
    monkeypatch.setenv("OUTPUT_MODE", "mux")
    video, stem = _episode(tmp_path)
    os.remove(stem + SRT)
    common.write_stamp(stem + STAMP, video, mode="mux")
    assert common.delivery_state(stem) == "delivered"

    assert mux.process(video, apply=True) == "no-sub"  # mux mode's unchanged no-sidecar answer
    assert not os.path.exists(stem + SRT) and not os.path.exists(stem + ASS)


def test_mux_mode_merge_pass_leaves_a_muxed_episode_alone(tmp_path):
    root, stem, video = _library(tmp_path)
    res, _ = _pass(tmp_path, root)
    assert os.path.exists(stem + SRT)
    # Switch to mux mode with the sidecar gone and a valid mux stamp: nothing to re-deliver.
    os.remove(stem + SRT)
    common.write_stamp(stem + STAMP, video, mode="mux")
    (tmp_path / "calls.log").write_text("")
    res, calls = _pass(tmp_path, root, OUTPUT_MODE="mux")
    assert calls == [], (calls, res.stdout, res.stderr)
    assert not os.path.exists(stem + SRT) and not os.path.exists(stem + ASS)
    assert "MERGE PASS COMPLETE" in res.stdout


# --- B1: re-delivery must reproduce what was shipped, not raw ASR -------------------------------------------------------


def _patch_store(monkeypatch, store):
    import decisions

    monkeypatch.setattr(decisions, "decisions_for", lambda *a, **k: (store, "Show"))
    monkeypatch.setattr(mux, "decisions_for", lambda *a, **k: (store, "Show"))


def _deliver_then_delete(tmp_path, monkeypatch, store, delivered_text):
    video, stem = _episode(tmp_path)
    _conf(stem, "hello again raw")
    with open(stem + SRT, "w") as f:
        f.write(f"1\n00:00:01,000 --> 00:00:02,000\n{delivered_text}\n\n")
    _patch_store(monkeypatch, store)
    monkeypatch.setattr(mux.os, "chown", lambda *a, **k: None)
    assert mux.process(video, apply=True) == "sidecar"
    shipped = open(stem + SRT, "rb").read()
    os.remove(common.delivered_copy_path(stem))  # exercise the legacy decision replay, not just the byte copy
    os.remove(stem + SRT)
    assert mux.process(video, apply=True) == "sidecar"
    return stem, shipped


def test_a_ruled_card_outside_the_model_targets_keeps_its_human_wording_after_deletion(tmp_path, monkeypatch):
    import decisions
    import unresolved

    orig, proposed, wording = "hello again raw", "hello again model", "Hello again, Zoro."
    video_stem = str(tmp_path / "ep")
    store = decisions.record({}, orig, proposed, "correct", text=wording, episode=video_stem, line_start=1.0)
    unresolved.record(video_stem, "repair_applied", "accepted", original_text=orig, proposed_text=proposed, source_start=1.0)
    unresolved.resolve(video_stem, len(unresolved.items(video_stem)) - 1, True)
    stem, shipped = _deliver_then_delete(tmp_path, monkeypatch, store, wording)
    assert wording in open(stem + SRT).read()
    assert open(stem + SRT, "rb").read() == shipped


def test_a_skipped_rescued_card_keeps_its_human_wording_after_deletion(tmp_path, monkeypatch):
    import decisions

    orig, wording = "hello again raw", "Hello again, Zoro."
    store = decisions.record({}, orig, "a model proposal it never made", "correct", text=wording)
    stem, shipped = _deliver_then_delete(tmp_path, monkeypatch, store, wording)
    assert wording in open(stem + SRT).read()
    assert open(stem + SRT, "rb").read() == shipped


def test_a_legacy_delivery_without_a_stored_copy_refuses_to_ship_different_bytes(tmp_path, monkeypatch, capsys):
    """A delivery from before the copy existed cannot be proven exact: refuse and say why instead of shipping raw ASR."""
    video, stem = _episode(tmp_path)
    _conf(stem, "hello again raw")
    with open(stem + SRT, "w") as f:
        f.write("1\n00:00:01,000 --> 00:00:02,000\nHello again, Zoro.\n")
    common.write_stamp(stem + STAMP, video, mode="sidecar", sidecar=os.path.basename(stem + SRT))
    os.remove(stem + SRT)  # no delivered copy and no stored repair/decision exists
    monkeypatch.setattr(mux.os, "chown", lambda *a, **k: None)

    assert mux.process(video, apply=True) == "no-stored-subtitle"
    assert not os.path.exists(stem + SRT), "a different (raw ASR) subtitle must never be shipped as current"
    out = capsys.readouterr().out
    assert "refusing" in out and "bytes" in out


def test_list_redeliver_reports_a_failure_per_stem_on_stderr(tmp_path):
    root = tmp_path / "library"
    show = root / "Show"
    show.mkdir(parents=True)
    for name in ("ep01", "ep02"):
        (show / (name + STAMP)).write_text("{}")
    broken = tmp_path / "broken"
    broken.mkdir()
    (broken / "common.py").write_text("raise ImportError('boom')\n")
    (tmp_path / "calls.log").write_text("")

    res, _calls = _pass(tmp_path, root, PYTHONPATH=str(broken))
    errors = [line for line in res.stderr.splitlines() if "redeliver check failed for" in line]
    assert len(errors) == 2, res.stderr
    assert any("ep01" in line and "cannot import common" in line for line in errors)
    assert any("ep02" in line and "cannot import common" in line for line in errors)
