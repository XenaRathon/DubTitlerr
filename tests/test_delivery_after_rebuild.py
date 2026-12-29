"""#388: a standalone recreate_srt / recover_dub_srt run must leave the episode ready for the next merge pass."""

import json
import os
import subprocess
import sys

import pytest

import common
import recreate_srt
from tools import recover_dub_srt as rec

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture(autouse=True)
def _sidecar_defaults(monkeypatch):
    monkeypatch.setattr(common, "OUTPUT_ROOT", "")
    monkeypatch.delenv("OUTPUT_ROOT", raising=False)
    monkeypatch.delenv("OUTPUT_MODE", raising=False)
    monkeypatch.delenv("OUTPUT_SUFFIX", raising=False)


def _episode(tmp_path, stamp):
    stem = str(tmp_path / "Lantern Keep - S01E02")
    video = stem + ".mkv"
    with open(video, "wb") as f:
        f.write(b"video-bytes")
    if stamp != "none":
        common.write_stamp(stem + common.STAMP_SUFFIX, video, mode="sidecar")
        if stamp == "stale":
            doc = common.read_stamp(stem + common.STAMP_SUFFIX)
            doc["text_version"] = doc["version"] = common.TEXT_VERSION - 1
            common.write_json_atomic(stem + common.STAMP_SUFFIX, doc)
    return stem, video


def _run_recreate(stem, video):
    with open(stem + recreate_srt.CONF_SUFFIX, "w") as f:
        json.dump([{"start": 0.0, "end": 1.0, "text": "Light the lamp."}], f)
    recreate_srt.main([stem + recreate_srt.CONF_SUFFIX])


def _run_recover(stem, video, monkeypatch):
    def extract(_video, _index, out):
        with open(out, "w") as f:
            f.write("1\n00:00:00,000 --> 00:00:01,000\nLight the lamp.\n\n")
        return True

    monkeypatch.setattr(rec, "our_track_index", lambda v: (2, "subrip"))
    monkeypatch.setattr(rec, "extract_sub", extract)
    monkeypatch.setattr(sys, "argv", ["recover_dub_srt.py", "--apply", video])
    rec.main()


@pytest.fixture(params=["recreate", "recover"])
def run_tool(request, monkeypatch):
    if request.param == "recreate":
        return _run_recreate
    return lambda stem, video: _run_recover(stem, video, monkeypatch)


@pytest.mark.parametrize("stamp", ["none", "stale", "current"])
def test_a_standalone_rebuild_is_queued_for_delivery(tmp_path, run_tool, stamp):
    stem, video = _episode(tmp_path, stamp)

    run_tool(stem, video)

    assert os.path.exists(stem + ".eng.dubtitles.srt")
    assert not os.path.exists(stem + common.STAMP_SUFFIX)
    assert common.delivery_state(stem) == "work"
    assert common.pending_matches(stem, video)


def test_an_older_ass_is_kept_as_a_backup_and_does_not_shadow_the_rebuilt_srt(tmp_path, run_tool):
    stem, video = _episode(tmp_path, "current")
    with open(stem + ".eng.dubtitles.ass", "w") as f:
        f.write("old hand-edited ass")

    run_tool(stem, video)

    assert not os.path.exists(stem + ".eng.dubtitles.ass")
    with open(stem + ".eng.dubtitles.ass.bak") as f:
        assert f.read() == "old hand-edited ass"


def test_a_delivered_sidecar_under_another_suffix_is_kept_as_a_backup(tmp_path, run_tool, monkeypatch):
    monkeypatch.setenv("OUTPUT_SUFFIX", ".en")
    stem, video = _episode(tmp_path, "none")
    with open(stem + ".en.ass", "w") as f:
        f.write("delivered")
    common.write_stamp(stem + common.STAMP_SUFFIX, video, mode="sidecar", sidecar=os.path.basename(stem) + ".en.ass")

    run_tool(stem, video)

    assert not os.path.exists(stem + ".en.ass")
    assert os.path.exists(stem + ".en.ass.bak")


def test_the_stamp_stays_when_the_marker_cannot_be_written(tmp_path, run_tool, monkeypatch):
    stem, video = _episode(tmp_path, "current")
    monkeypatch.setattr(recreate_srt, "write_pending", lambda *a, **kw: False)

    run_tool(stem, video)

    assert os.path.exists(stem + common.STAMP_SUFFIX)


@pytest.mark.parametrize("tool", ["recreate", "recover"])
def test_an_interrupted_write_leaves_no_partial_srt(tmp_path, monkeypatch, tool):
    stem, video = _episode(tmp_path, "none")
    calls = []

    def dies_on_the_second_cue(t):
        calls.append(t)
        if len(calls) > 2:
            raise OSError("disk full")
        return "00:00:00,000"

    with pytest.raises(OSError):
        if tool == "recreate":
            with open(stem + recreate_srt.CONF_SUFFIX, "w") as f:
                json.dump([{"start": 0, "end": 1, "text": "a"}, {"start": 2, "end": 3, "text": "b"}], f)
            monkeypatch.setattr(recreate_srt, "ts_srt", dies_on_the_second_cue)
            recreate_srt.recreate(stem + recreate_srt.CONF_SUFFIX)
        else:
            monkeypatch.setattr(rec, "ts_srt", dies_on_the_second_cue)
            events = [rec.pysubs2.SSAEvent(start=0, end=1, text="a"), rec.pysubs2.SSAEvent(start=2, end=3, text="b")]
            rec.write_srt(events, stem + ".eng.dubtitles.srt")

    assert not [n for n in os.listdir(tmp_path) if ".eng.dubtitles.srt" in n]


@pytest.mark.parametrize("script", ["recreate_srt.py", os.path.join("tools", "recover_dub_srt.py")])
def test_both_scripts_still_start_from_another_directory(tmp_path, script):
    done = subprocess.run([sys.executable, os.path.join(ROOT, script)], cwd=tmp_path, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
