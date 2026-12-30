"""[S-7] merge_pass.sh's fail-closed exit-code capture and final COMPLETE/INCOMPLETE
messaging (v0-2-0-hardening spec, Story S-7).

The per-stem loop is a pipe into `while` (`merge_pass.sh:46-73`), which runs in a
SUBSHELL under /bin/sh -- nothing incremented inside it survives past `done`. These
tests seed `.dubtitles.stages.json` sidecars directly (no real transcode/repair/mux
involved) and drive the real script end-to-end via subprocess, stubbing only the two
binary-presence checks (`mkvmerge`, which is not installed on this dev box) so the
script reaches its own logic instead of exiting at the FATAL guard."""

import json
import os
import shlex
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest

import common

MERGE_PASS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "merge_pass.sh")


def _fake_bin(tmp_path, name):
    """A stub executable on PATH so merge_pass.sh's `command -v` guards pass."""
    bindir = tmp_path / "fakebin"
    bindir.mkdir(exist_ok=True)
    p = bindir / name
    p.write_text("#!/bin/sh\nexit 0\n")
    p.chmod(p.stat().st_mode | stat.S_IEXEC | stat.S_IXGRP | stat.S_IXOTH)
    return str(bindir)


def _run(tmp_path, root):
    # merge_pass.sh guards check ffmpeg (line 16), mkvmerge (line 20), and pysubs2 import (line 24).
    # We stub the binaries; pysubs2 resolves via the real sys.path in CI.
    fakebin_mkvmerge = _fake_bin(tmp_path, "mkvmerge")
    fakebin_ffmpeg = _fake_bin(tmp_path, "ffmpeg")
    env = dict(os.environ)
    env["PATH"] = fakebin_mkvmerge + os.pathsep + fakebin_ffmpeg + os.pathsep + env["PATH"]
    env["MERGE_ROOTS"] = str(root)
    env["APP_DIR"] = os.path.dirname(MERGE_PASS)
    return subprocess.run(
        ["/bin/sh", MERGE_PASS],
        env=env,
        cwd=str(root),
        capture_output=True,
        text=True,
        timeout=60,
    )


def test_zero_failed_stages_prints_exactly_merge_pass_complete(tmp_path, monkeypatch):
    root = tmp_path / "library"
    root.mkdir()
    monkeypatch.setattr(common, "OUTPUT_ROOT", "")
    stem = str(root / "Show" / "ep01")
    os.makedirs(os.path.dirname(stem), exist_ok=True)
    common.write_stage(stem, "repair", "ok")
    common.write_stage(stem, "signs", "ok")
    common.write_stage(stem, "mux", "ok")

    res = _run(tmp_path, root)
    assert "MERGE PASS COMPLETE" in res.stdout, res.stdout + res.stderr
    assert "MERGE PASS INCOMPLETE" not in res.stdout


def test_one_failed_stage_of_two_episodes_prints_incomplete_with_count(tmp_path, monkeypatch):
    root = tmp_path / "library"
    root.mkdir()
    monkeypatch.setattr(common, "OUTPUT_ROOT", "")
    ok_stem = str(root / "Show" / "ep01")
    bad_stem = str(root / "Show" / "ep02")
    os.makedirs(os.path.dirname(ok_stem), exist_ok=True)
    common.write_stage(ok_stem, "repair", "ok")
    common.write_stage(ok_stem, "signs", "ok")
    common.write_stage(ok_stem, "mux", "ok")
    common.write_stage(bad_stem, "repair", "backend-unreachable")

    res = _run(tmp_path, root)
    assert "MERGE PASS INCOMPLETE: 1 episodes with a failed stage" in res.stdout, res.stdout + res.stderr


def test_crashed_record_written_only_when_stage_left_none(tmp_path):
    """merge_pass.sh's inline python3 -c writes a 'crashed' record for rc!=0 ONLY when the
    stage itself left no record -- a stage that already recorded its own real outcome (e.g.
    repair.py writing 'no-reference' then exiting non-zero for an unrelated reason) must not
    be clobbered with a less informative 'crashed'."""
    stem = str(tmp_path / "ep")
    common.write_stage(stem, "repair", "no-reference")
    # simulate the exact guard merge_pass.sh runs after a non-zero rc
    subprocess.run(
        [
            sys.executable,
            "-c",
            f"import common,sys; s={stem!r}; "
            "sys.exit(0 if 'repair' in common.read_stages(s) else common.write_stage(s, 'repair', 'crashed', 'rc=1') or 1)",
        ],
        cwd=os.path.dirname(MERGE_PASS),
        check=False,
    )
    assert common.read_stages(stem)["repair"]["outcome"] == "no-reference"

    stem2 = str(tmp_path / "ep2")
    subprocess.run(
        [
            sys.executable,
            "-c",
            f"import common,sys; s={stem2!r}; "
            "sys.exit(0 if 'repair' in common.read_stages(s) else common.write_stage(s, 'repair', 'crashed', 'rc=1') or 1)",
        ],
        cwd=os.path.dirname(MERGE_PASS),
        check=False,
    )
    assert common.read_stages(stem2)["repair"]["outcome"] == "crashed"


def test_apostrophe_stem_records_real_crash_fallback(tmp_path, monkeypatch):
    root = tmp_path / "library"
    root.mkdir()
    monkeypatch.setattr(common, "OUTPUT_ROOT", "")
    monkeypatch.setenv("OUTPUT_ROOT", "")

    stem = str(root / "JoJo's Bizarre Adventure" / "S01E01")
    os.makedirs(os.path.dirname(stem), exist_ok=True)
    for suffix in (".eng.dubtitles.ass", ".mkv"):
        with open(stem + suffix, "w"):
            pass
    common.write_pending(stem, stem + ".mkv")

    _fake_bin(tmp_path, "ffmpeg")
    bindir = tmp_path / "fakebin"
    wrapper = bindir / "python3"
    wrapper.write_text(
        f'#!/bin/sh\ncase "$1" in\n  */mux.py) [ "$2" = "--apply" ] && exit 1 ;;\nesac\nexec {shlex.quote(sys.executable)} "$@"\n'
    )
    wrapper.chmod(wrapper.stat().st_mode | stat.S_IEXEC | stat.S_IXGRP | stat.S_IXOTH)

    res = _run(tmp_path, root)
    stages = common.read_stages(stem)
    record = stages.get("mux", {})
    output = res.stdout + res.stderr

    assert "SyntaxError" not in output, output
    assert record.get("outcome") == "crashed", (output, stages)
    assert record.get("detail") == "rc=1", (output, stages)
    assert common.failed_stage(stem) == "mux", stages
    assert "MERGE PASS INCOMPLETE" in res.stdout, output


# --- stage gating: a failed repair/signs must not be muxed -------------------------------
#
# These drive the real merge_pass.sh against a stub APP_DIR whose repair/signs/mux scripts
# log every call and record the stage outcome the env asks for. The real common.py is reached
# through PYTHONPATH, so stage records, failed_stage() and clear_stage() are the real ones.

_REPO = os.path.dirname(MERGE_PASS)

_STUB = """\
import json, os, sys
sys.path.insert(0, {repo!r})
import common
common.OUTPUT_ROOT = ""
name = {name!r}
if os.environ.get("ARGS_LOG"):
    with open(os.environ["ARGS_LOG"], "a") as f:
        f.write(name + "\\t" + json.dumps(sys.argv[1:]) + "\\n")
if name == "mux" and "--prune-backups" in sys.argv:
    roots = sys.argv[sys.argv.index("--prune-backups") + 1 :]
    if os.environ.get("PRUNE_CALLLOG"):
        with open(os.environ["PRUNE_CALLLOG"], "a") as f:
            for root in roots:
                f.write(root + "\\n")
    sys.exit(0)
arg = sys.argv[-1]
for suffix in (".dubtitles.conf.json", ".eng.dubtitles.srt", ".mkv", ".mp4"):
    if arg.lower().endswith(suffix):
        stem = arg[: -len(suffix)]
        break
with open(os.environ["CALLLOG"], "a") as f:
    f.write(name + " " + os.path.basename(stem) + "\\n")
if os.environ.get("STUB_STOP_AFTER") == name:  # the window closes while this stage runs
    open(os.environ["STOP_FLAG"], "w").close()
mode = os.environ.get("STUB_" + name.upper(), "ok")
late_crash = mode == "ok-then-exit3"
if late_crash:
    mode = "ok"
if mode == "exit3":  # dies without recording anything
    sys.exit(3)
if mode == "silent":  # exits 0 without recording anything
    sys.exit(0)
if mode != "ok":
    common.write_stage(stem, name, mode)
    sys.exit(0)
if name == "mux" and not os.path.exists(arg):
    sys.exit(9)
common.write_stage(stem, name, "ok")
if name == "signs":
    open(stem + ".eng.dubtitles.ass", "w").close()
    os.remove(stem + ".eng.dubtitles.srt")
if late_crash:
    sys.exit(3)
"""


def _stub_app(tmp_path):
    app = tmp_path / "app"
    app.mkdir()
    for name, script in (("repair", "repair.py"), ("signs", "dub_signs_merge.py"), ("mux", "mux.py")):
        (app / script).write_text(_STUB.format(repo=_REPO, name=name))
    (app / "shell").mkdir()  # the real helpers, as in the image (/app/shell/lib.sh)
    (app / "shell" / "lib.sh").write_text(open(os.path.join(_REPO, "shell", "lib.sh")).read())
    return app


def _episode(tmp_path, with_ass=False):
    root = tmp_path / "library"
    stem = root / "Show" / "ep01"
    stem.parent.mkdir(parents=True)
    (tmp_path / "calls.log").write_text("")
    (stem.parent / "ep01.mkv").write_text("")
    (stem.parent / "ep01.eng.dubtitles.srt").write_text("")
    if with_ass:
        (stem.parent / "ep01.eng.dubtitles.ass").write_text("")
    common.write_pending(str(stem), str(stem.parent / "ep01.mkv"))
    return root, str(stem)


def _gated_run(tmp_path, root, extra_env=None, **stub_modes):
    app = _stub_app(tmp_path) if not (tmp_path / "app").exists() else tmp_path / "app"
    bindir = _fake_bin(tmp_path, "mkvmerge")
    _fake_bin(tmp_path, "ffmpeg")
    env = dict(os.environ)
    env["PATH"] = bindir + os.pathsep + env["PATH"]
    env.update(MERGE_ROOTS=str(root), APP_DIR=str(app), PYTHONPATH=_REPO, CALLLOG=str(tmp_path / "calls.log"))
    for k, v in stub_modes.items():
        env["STUB_" + k.upper()] = v
    env.update(extra_env or {})
    res = subprocess.run(["/bin/sh", MERGE_PASS], env=env, cwd=str(root), capture_output=True, text=True, timeout=60)
    return res, (tmp_path / "calls.log").read_text().split("\n")[:-1]


def test_failed_repair_skips_signs_and_mux_and_the_stem_is_retried(tmp_path):
    root, stem = _episode(tmp_path)
    res, calls = _gated_run(tmp_path, root, repair="backend-unreachable")
    assert calls == ["repair ep01"], (calls, res.stdout, res.stderr)
    assert "skip mux: repair failed (backend-unreachable)" in res.stdout
    assert "MERGE PASS INCOMPLETE" in res.stdout
    # the srt is still there and no .ass exists, so the next pass retries
    res2, calls2 = _gated_run(tmp_path, root, repair="backend-unreachable")
    assert calls2 == ["repair ep01", "repair ep01"], calls2


def test_a_repair_that_dies_silently_is_not_masked_by_a_stale_ok_record(tmp_path, monkeypatch):
    monkeypatch.setattr(common, "OUTPUT_ROOT", "")
    root, stem = _episode(tmp_path)
    common.write_stage(stem, "repair", "ok")  # stale, from an older run
    res, calls = _gated_run(tmp_path, root, repair="exit3")
    assert calls == ["repair ep01"], (calls, res.stdout, res.stderr)
    assert common.read_stages(stem)["repair"]["outcome"] == "crashed"


def test_failed_signs_skips_mux(tmp_path):
    root, stem = _episode(tmp_path)
    res, calls = _gated_run(tmp_path, root, signs="build-error")
    assert calls == ["repair ep01", "signs ep01"], (calls, res.stdout, res.stderr)
    assert "skip mux: signs failed (build-error)" in res.stdout
    res2, calls2 = _gated_run(tmp_path, root, signs="build-error")
    assert calls2[2:] == ["repair ep01", "signs ep01"], "the next pass must retry from repair"


def test_repair_and_signs_passing_runs_mux(tmp_path):
    root, stem = _episode(tmp_path)
    res, calls = _gated_run(tmp_path, root)
    assert calls == ["repair ep01", "signs ep01", "mux ep01"], (calls, res.stdout, res.stderr)


def test_repair_off_holds_every_work_stem_without_running_or_writing(tmp_path, monkeypatch):
    monkeypatch.setattr(common, "OUTPUT_ROOT", "")
    root, stem = _episode(tmp_path)
    _second_episode(root)
    res, calls = _gated_run(tmp_path, root, extra_env={"REPAIR": "0"})
    assert calls == [], (calls, res.stdout, res.stderr)
    out = res.stdout + res.stderr
    assert "merge_pass: REPAIR off, holding ./Show/ep01" in out
    assert "merge_pass: REPAIR off, holding ./Show/ep02" in out
    assert "merge_pass: REPAIR off, held 2 episodes" in out
    for ep in ("ep01", "ep02"):
        stem_path = root / "Show" / ep
        assert not (stem_path.parent / (ep + ".eng.dubtitles.ass")).exists()
        assert not (stem_path.parent / (ep + ".dubtitles.done")).exists()
        assert not (stem_path.parent / (ep + ".dubtitles.stages.json")).exists()

    # Turning the switch back on processes the held episodes normally.
    res2, calls2 = _gated_run(tmp_path, root, extra_env={"REPAIR": "1"})
    assert calls2 == [
        "repair ep01",
        "signs ep01",
        "mux ep01",
        "repair ep02",
        "signs ep02",
        "mux ep02",
    ], (calls2, res2.stdout, res2.stderr)
    assert "REPAIR off, held" not in res2.stdout
    for ep in ("ep01", "ep02"):
        assert (root / "Show" / (ep + ".eng.dubtitles.ass")).exists(), ep
        assert common.read_stages(str(root / "Show" / ep))["repair"]["outcome"] == "ok", ep


def test_repair_off_logs_zero_held_when_only_delivered_episodes_exist(tmp_path, monkeypatch):
    monkeypatch.setattr(common, "OUTPUT_ROOT", "")
    root, stem = _episode(tmp_path)
    res, calls = _gated_run(tmp_path, root)
    assert calls == ["repair ep01", "signs ep01", "mux ep01"]
    common.write_stamp(stem + common.STAMP_SUFFIX, stem + ".mkv")
    res2, calls2 = _gated_run(tmp_path, root, extra_env={"REPAIR": "off"})
    assert calls2 == ["repair ep01", "signs ep01", "mux ep01"], calls2
    assert "merge_pass: REPAIR off, held 0 episodes" in res2.stdout


def test_existing_ass_runs_mux_even_with_an_old_failure_record(tmp_path, monkeypatch):
    """Guard: stale records must never block mux when the assemble block did not run, or the
    episode would be stuck forever with no retry path."""
    monkeypatch.setattr(common, "OUTPUT_ROOT", "")
    root, stem = _episode(tmp_path, with_ass=True)
    common.write_stage(stem, "repair", "crashed")
    common.write_stage(stem, "signs", "build-error")
    res, calls = _gated_run(tmp_path, root)
    assert calls == ["mux ep01"], (calls, res.stdout, res.stderr)


def test_mux_that_dies_silently_is_recorded_crashed_despite_a_stale_ok(tmp_path, monkeypatch):
    monkeypatch.setattr(common, "OUTPUT_ROOT", "")
    root, stem = _episode(tmp_path, with_ass=True)
    common.write_stage(stem, "mux", "ok")  # stale
    res, calls = _gated_run(tmp_path, root, mux="exit3")
    assert calls == ["mux ep01"]
    rec = common.read_stages(stem)["mux"]
    assert (rec["outcome"], rec.get("detail")) == ("crashed", "rc=3"), (rec, res.stdout, res.stderr)


def test_a_failed_stage_scan_never_prints_complete(tmp_path, monkeypatch):
    monkeypatch.setattr(common, "OUTPUT_ROOT", "")
    root = tmp_path / "library"
    stem = str(root / "Show" / "ep01")
    os.makedirs(os.path.dirname(stem))
    common.write_stage(stem, "repair", "ok")
    _fake_bin(tmp_path, "ffmpeg")
    wrapper = tmp_path / "fakebin" / "python3"
    wrapper.write_text(f'#!/bin/sh\ncase "$2" in *failed_stage*) exit 1 ;;\nesac\nexec {shlex.quote(sys.executable)} "$@"\n')
    wrapper.chmod(wrapper.stat().st_mode | stat.S_IEXEC | stat.S_IXGRP | stat.S_IXOTH)
    res = _run(tmp_path, root)
    assert "MERGE PASS COMPLETE" not in res.stdout, res.stdout + res.stderr
    assert "MERGE PASS INCOMPLETE: failed-stage scan error" in res.stdout
    assert "MERGE_PASS_DONE" in res.stdout


def test_a_crash_whose_record_cannot_be_written_still_blocks_mux(tmp_path, monkeypatch):
    """rc != 0, no record, AND the crash fallback's write fails (here the sidecar path is a
    directory, so os.replace onto it fails): the gate saw 'no record' and let mux run."""
    monkeypatch.setattr(common, "OUTPUT_ROOT", "")
    root, stem = _episode(tmp_path)
    os.mkdir(stem + common.STAGES_SUFFIX)
    res, calls = _gated_run(tmp_path, root, repair="exit3")
    assert calls == ["repair ep01"], (calls, res.stdout, res.stderr)
    assert "skip mux: repair crashed (no record)" in res.stdout


def test_a_signs_crash_whose_record_cannot_be_written_still_blocks_mux(tmp_path, monkeypatch):
    monkeypatch.setattr(common, "OUTPUT_ROOT", "")
    root, stem = _episode(tmp_path)
    os.mkdir(stem + common.STAGES_SUFFIX)
    # repair exits 0 with no record (passes the gate: rc == 0); signs then dies without one.
    res, calls = _gated_run(tmp_path, root, repair="silent", signs="exit3")
    assert calls[:2] == ["repair ep01", "signs ep01"] and "mux ep01" not in calls, (calls, res.stdout, res.stderr)
    assert "skip mux: signs crashed (no record)" in res.stdout


def test_a_crash_after_an_ok_record_does_not_block_mux(tmp_path):
    """Guard: gate on 'no record', not on rc alone, or a late failure after a good record
    would re-run the whole stage every pass."""
    root, stem = _episode(tmp_path)
    res, calls = _gated_run(tmp_path, root, repair="ok-then-exit3")
    assert calls == ["repair ep01", "signs ep01", "mux ep01"], (calls, res.stdout, res.stderr)


def test_gate_error_skips_mux_and_the_pass_still_finishes(tmp_path):
    root, stem = _episode(tmp_path)
    _stub_app(tmp_path)
    _fake_bin(tmp_path, "ffmpeg")
    wrapper = tmp_path / "fakebin" / "python3"
    wrapper.write_text(f'#!/bin/sh\ncase "$2" in *"only=("*) exit 1 ;;\nesac\nexec {shlex.quote(sys.executable)} "$@"\n')
    wrapper.chmod(wrapper.stat().st_mode | stat.S_IEXEC | stat.S_IXGRP | stat.S_IXOTH)
    res, calls = _gated_run(tmp_path, root)
    assert calls == ["repair ep01"], (calls, res.stdout, res.stderr)
    assert "skip mux: repair failed (gate-error)" in res.stdout
    assert "MERGE_PASS_DONE" in res.stdout


def test_failed_counts_from_several_xargs_batches_are_summed(tmp_path, monkeypatch):
    """Guard for the awk sum: xargs prints one count line per python run."""
    monkeypatch.setattr(common, "OUTPUT_ROOT", "")
    root = tmp_path / "library"
    for i, outcome in enumerate(["crashed", "ok", "build-error", "crashed", "ok"]):
        stem = str(root / "Show" / f"ep{i}")
        os.makedirs(os.path.dirname(stem), exist_ok=True)
        common.write_stage(stem, "repair", outcome)
    real_xargs = subprocess.run(["sh", "-c", "command -v xargs"], capture_output=True, text=True).stdout.strip()
    _fake_bin(tmp_path, "ffmpeg")
    wrapper = tmp_path / "fakebin" / "xargs"
    wrapper.write_text(f'#!/bin/sh\nexec {shlex.quote(real_xargs)} -n 1 "$@"\n')
    wrapper.chmod(wrapper.stat().st_mode | stat.S_IEXEC | stat.S_IXGRP | stat.S_IXOTH)
    res = _run(tmp_path, root)
    assert "MERGE PASS INCOMPLETE: 3 episodes with a failed stage" in res.stdout, res.stdout + res.stderr


# --- soft stop: the pass stops STARTING stems once STOP_FLAG exists --------------------------


def _second_episode(root):
    d = root / "Show"
    (d / "ep02.mkv").write_text("")
    (d / "ep02.eng.dubtitles.srt").write_text("")
    common.write_pending(str(d / "ep02"), str(d / "ep02.mkv"))


def test_stop_flag_preset_processes_no_stem_but_the_pass_still_reports(tmp_path):
    root, stem = _episode(tmp_path)
    _second_episode(root)
    flag = tmp_path / "stop.flag"
    flag.write_text("")
    res, calls = _gated_run(tmp_path, root, extra_env={"STOP_FLAG": str(flag)})
    assert calls == [], (calls, res.stdout, res.stderr)
    assert "soft stop" in res.stdout
    assert "MERGE PASS STOPPED (soft stop): some stems were not processed" in res.stdout, res.stdout
    assert "MERGE PASS COMPLETE" not in res.stdout
    assert "MERGE_PASS_DONE" in res.stdout


def test_stop_flag_without_the_variable_never_stops(tmp_path):
    root, stem = _episode(tmp_path)
    res, calls = _gated_run(tmp_path, root)
    assert calls == ["repair ep01", "signs ep01", "mux ep01"], calls


def test_stop_during_mux_of_the_first_stem_leaves_the_second_unstarted(tmp_path):
    root, stem = _episode(tmp_path)
    _second_episode(root)
    flag = tmp_path / "stop.flag"
    res, calls = _gated_run(tmp_path, root, extra_env={"STOP_FLAG": str(flag)}, stop_after="mux")
    assert calls == ["repair ep01", "signs ep01", "mux ep01"], (calls, res.stdout)
    assert "MERGE_PASS_DONE" in res.stdout


def test_stop_between_assemble_and_mux_skips_mux_for_that_stem(tmp_path):
    root, stem = _episode(tmp_path)
    flag = tmp_path / "stop.flag"
    res, calls = _gated_run(tmp_path, root, extra_env={"STOP_FLAG": str(flag)}, stop_after="signs")
    assert calls == ["repair ep01", "signs ep01"], (calls, res.stdout)
    assert "skip mux: soft stop" in res.stdout
    assert "MERGE_PASS_DONE" in res.stdout


def test_a_real_failure_still_wins_over_the_stopped_line(tmp_path, monkeypatch):
    # chosen: a failure count is the more useful signal; the "soft stop" lines still show the stop
    monkeypatch.setattr(common, "OUTPUT_ROOT", "")
    root, stem = _episode(tmp_path)
    other = root / "Show" / "old01"
    common.write_stage(str(other), "repair", "backend-unreachable")
    flag = tmp_path / "stop.flag"
    flag.write_text("")
    res, calls = _gated_run(tmp_path, root, extra_env={"STOP_FLAG": str(flag)})
    assert "MERGE PASS INCOMPLETE: 1 episodes with a failed stage" in res.stdout, res.stdout
    assert "STOPPED" not in res.stdout
    assert "MERGE_PASS_DONE" in res.stdout


def test_a_stop_after_the_last_stem_still_reports_stopped(tmp_path):
    root, stem = _episode(tmp_path)
    flag = tmp_path / "stop.flag"
    res, calls = _gated_run(tmp_path, root, extra_env={"STOP_FLAG": str(flag)}, stop_after="signs")
    assert "MERGE PASS STOPPED (soft stop)" in res.stdout, res.stdout


_REAL_REPAIR = """
import os, sys
sys.path.insert(0, {repo!r})
import glossary
import repair

with open(os.environ["CALLLOG"], "a") as f:
    f.write("repair " + os.path.basename(sys.argv[1]).split(".")[0] + "\\n")
g = glossary.load_dict({{"names": [], "hard_fixes": {{}}, "show": "T"}})
repair.glossary_for = lambda video: g
repair.dialogue_intervals = lambda video: [(0.0, 30.0, "the official sub")]


def llm(prompt, model=None):
    if os.environ.get("STOP_AFTER_FIRST_CALL"):  # SIGTERM arrives while the first target is repaired
        open(os.environ["STOP_FLAG"], "w").close()
    return "a garbled line here"


repair.llm = llm
repair.main()
"""


def test_a_stopped_repair_holds_the_stem_back_and_the_next_pass_retries_it(tmp_path):
    """The REAL repair.py over two real merge_pass.sh passes (signs and mux are the usual stubs).
    Pass 1 gets the soft stop mid-episode: repair records `stopped` and leaves the srt alone, so no
    signs and no mux. Pass 2 re-runs repair for real, then signs, then mux."""
    root, stem = _episode(tmp_path)
    app = _stub_app(tmp_path)
    (app / "repair.py").write_text(_REAL_REPAIR.format(repo=_REPO))
    row = {"text": "garbled line here", "avg_logprob": -0.9, "no_speech_prob": 0.1}
    rows = [{**row, "start": k * 3.0, "end": k * 3.0 + 2.0} for k in range(3)]
    (root / "Show" / "ep01.dubtitles.conf.json").write_text(json.dumps(rows))
    srt = root / "Show" / "ep01.eng.dubtitles.srt"
    srt.write_text("1\n00:00:00,000 --> 00:00:02,000\nSHIPPED\n\n")
    shipped = srt.read_bytes()

    flag = tmp_path / "stop.flag"
    res, calls = _gated_run(tmp_path, root, extra_env={"STOP_FLAG": str(flag), "STOP_AFTER_FIRST_CALL": "1"})
    assert calls == ["repair ep01"], (calls, res.stdout, res.stderr)
    assert "skip mux: repair failed (stopped)" in res.stdout
    assert srt.read_bytes() == shipped
    assert not (root / "Show" / "ep01.eng.dubtitles.ass").exists()

    flag.unlink()  # the next window: no stop flag
    res2, calls2 = _gated_run(tmp_path, root)
    assert calls2 == ["repair ep01", "repair ep01", "signs ep01", "mux ep01"], (calls2, res2.stdout, res2.stderr)
    assert "MERGE PASS COMPLETE" in res2.stdout


# --- LIBRARY_SWEEP off: only shows with a run request are merged -------------------------------------------------------


def _two_shows(tmp_path):
    root = tmp_path / "library"
    for show in ("Requested", "Second"):
        d = root / show
        d.mkdir(parents=True)
        (d / "ep01.mkv").write_text("")
        (d / "ep01.eng.dubtitles.srt").write_text("")
        common.write_pending(str(d / "ep01"), str(d / "ep01.mkv"))
    (tmp_path / "calls.log").write_text("")
    rdir = tmp_path / "requests"
    rdir.mkdir()
    shutil.copy(os.path.join(_REPO, "review_requests.py"), _stub_app(tmp_path) / "review_requests.py")
    return root, rdir


def _called_dirs(calls):
    return sorted({c.split()[1] for c in calls})


def test_sweep_off_merges_only_the_show_with_a_request(tmp_path):
    # Mutation caught: the pass still walks every show in MERGE_ROOTS with LIBRARY_SWEEP off.
    root, rdir = _two_shows(tmp_path)
    (rdir / "r1.json").write_text(json.dumps({"id": "r1", "show": "Requested", "status": "pending"}))
    res, calls = _gated_run(tmp_path, root, extra_env={"LIBRARY_SWEEP": "false", "REQUESTS_DIR": str(rdir)})
    assert calls  # the requested show was processed
    assert (root / "Requested" / "ep01.eng.dubtitles.ass").exists()
    assert (root / "Second" / "ep01.eng.dubtitles.srt").exists()
    assert not (root / "Second" / "ep01.eng.dubtitles.ass").exists()
    assert "MERGE PASS COMPLETE" in res.stdout, res.stdout + res.stderr


def test_sweep_off_counts_a_finished_request_in_the_done_dir(tmp_path):
    root, rdir = _two_shows(tmp_path)
    (rdir / "done").mkdir()
    (rdir / "done" / "r1.json").write_text(json.dumps({"id": "r1", "show": "Requested", "status": "done"}))
    res, _ = _gated_run(tmp_path, root, extra_env={"LIBRARY_SWEEP": "off", "REQUESTS_DIR": str(rdir)})
    assert (root / "Requested" / "ep01.eng.dubtitles.ass").exists()
    assert not (root / "Second" / "ep01.eng.dubtitles.ass").exists()


def test_sweep_off_with_no_request_touches_nothing_and_says_so(tmp_path):
    # Mutation caught: an empty show list falls back to scanning the whole library.
    root, rdir = _two_shows(tmp_path)
    res, calls = _gated_run(tmp_path, root, extra_env={"LIBRARY_SWEEP": "0", "REQUESTS_DIR": str(rdir)})
    assert res.returncode == 0, res.stdout + res.stderr
    assert calls == []
    assert res.stdout.count("LIBRARY_SWEEP is off") == 1, res.stdout
    for show in ("Requested", "Second"):
        assert not (root / show / "ep01.eng.dubtitles.ass").exists()


def test_sweep_on_still_merges_every_show(tmp_path):
    # Guard: today's behaviour. Passes before the change too.
    root, rdir = _two_shows(tmp_path)
    res, calls = _gated_run(tmp_path, root, extra_env={"LIBRARY_SWEEP": "true", "REQUESTS_DIR": str(rdir)})
    assert (root / "Requested" / "ep01.eng.dubtitles.ass").exists()
    assert (root / "Second" / "ep01.eng.dubtitles.ass").exists()


def test_merge_pass_muxes_a_video_with_an_upper_case_extension(tmp_path):
    root, stem = _episode(tmp_path)
    (root / "Show" / "ep01.mkv").rename(root / "Show" / "ep01.MKV")

    res, calls = _gated_run(tmp_path, root)

    assert calls == ["repair ep01", "signs ep01", "mux ep01"], (calls, res.stdout, res.stderr)
    assert "MERGE PASS COMPLETE" in res.stdout


def test_mux_mode_on_an_upper_case_video_leaves_one_muxed_video(tmp_path, monkeypatch):
    import mux

    monkeypatch.setenv("OUTPUT_MODE", "mux")
    monkeypatch.setenv("PUBLISH_GATE", "off")
    monkeypatch.setattr(common, "OUTPUT_ROOT", "")
    video = tmp_path / "ep.MKV"
    video.write_bytes(b"original-bytes")
    (tmp_path / ("ep" + mux.SRT_SUFFIX)).write_text("1\n00:00:00,000 --> 00:00:01,000\nhi\n")
    common.write_pending(str(tmp_path / "ep"), str(video))
    monkeypatch.setattr(
        mux,
        "identify",
        lambda p: {
            "tracks": [
                {"id": 0, "type": "video", "properties": {}},
                {"id": 1, "type": "audio", "properties": {"language": "eng"}},
            ]
        },
    )
    monkeypatch.setattr(mux, "verify", lambda orig, out: "ok")
    monkeypatch.setattr(mux.os, "chown", lambda *a, **kw: None)

    def fake_run(cmd, **kw):
        out = cmd[cmd.index("-o") + 1]
        with open(out, "wb") as handle:
            handle.write(b"muxed-payload")

    monkeypatch.setattr(mux.subprocess, "run", fake_run)

    assert mux.process(str(video), apply=True) == "muxed"
    videos = sorted(p.name for p in tmp_path.iterdir() if p.is_file() and p.suffix.lower() in common.VIDEO_EXTS)
    assert videos == ["ep.mkv"]
    final = tmp_path / "ep.mkv"
    assert final.read_bytes() == b"muxed-payload"
    assert common.stamp_valid(common.read_stamp(str(tmp_path / ("ep" + common.STAMP_SUFFIX))), str(final))


def test_sweep_off_processes_an_applied_episode_when_apply_queued_its_rebuild(tmp_path, monkeypatch):
    """End-to-end: Apply creates the run request; with LIBRARY_SWEEP=false the merge pass
    scans only shows with a request, finds the re-opened sidecar and rebuilds the episode."""
    import decisions
    import review_server as rs

    root = tmp_path / "library"
    folder = root / "Show" / "Season 1"
    folder.mkdir(parents=True)
    stem = str(folder / "Show - S01E05")
    (folder / "Show - S01E05.mkv").write_text("")
    with open(stem + ".dubtitles.conf.json", "w") as f:
        json.dump([{"start": 0.0, "end": 2.0, "text": "I saw spondum"}], f)
    (tmp_path / "calls.log").write_text("")
    rdir = tmp_path / "requests"
    app = _stub_app(tmp_path)
    shutil.copy(os.path.join(_REPO, "review_requests.py"), app / "review_requests.py")
    monkeypatch.setattr(rs, "ROOTS", [str(root)])
    monkeypatch.setattr(rs, "known_stems", lambda: [stem])
    monkeypatch.setenv("ANIME_ROOT", str(root))
    monkeypatch.setenv("REQUESTS_DIR", str(rdir))
    store = decisions.record({}, "I saw spondum", "I saw Spandam", "reject")
    monkeypatch.setattr(decisions, "decisions_for", lambda *a, **k: (store, "Show"))
    common.write_stamp(stem + common.STAMP_SUFFIX, str(folder / "Show - S01E05.mkv"))

    applied = rs.handle_apply(stem)
    assert applied["changed"] == 1 and applied["queued"] is True, applied
    assert not os.path.exists(stem + ".dubtitles.done")

    res, calls = _gated_run(tmp_path, root, extra_env={"LIBRARY_SWEEP": "false", "REQUESTS_DIR": str(rdir)})

    assert "repair Show - S01E05" in calls, (calls, applied, res.stdout, res.stderr)
    assert "mux Show - S01E05" in calls, (calls, res.stdout, res.stderr)
    assert (folder / "Show - S01E05.eng.dubtitles.ass").exists()
    assert "MERGE PASS COMPLETE" in res.stdout, res.stdout + res.stderr


def test_sweep_off_rebuilds_only_the_queued_episode_and_leaves_a_stale_sibling_untouched(tmp_path, monkeypatch):
    """A rebuild queued by Apply acts on that exact stem. A sibling holding an old-release
    loose .srt beside a newer video (no stamp, no .ass) must never be repaired, signed or muxed."""
    import decisions
    import review_server as rs

    root = tmp_path / "library"
    folder = root / "Show" / "Season 1"
    folder.mkdir(parents=True)
    target = folder / "Show - S01E05"
    sibling = folder / "Show - S01E01"
    for stem in (target, sibling):
        (folder / (stem.name + ".mkv")).write_text("")
        (folder / (stem.name + ".dubtitles.conf.json")).write_text(
            json.dumps([{"start": 0.0, "end": 2.0, "text": "I saw spondum"}])
        )
        (folder / (stem.name + ".eng.dubtitles.srt")).write_text("1\n00:00:00,000 --> 00:00:02,000\nOLD\n\n")
    sibling_srt = sibling.parent / (sibling.name + ".eng.dubtitles.srt")
    sibling_video = sibling.parent / (sibling.name + ".mkv")
    os.utime(sibling_srt, (1000, 1000))
    os.utime(sibling_video, (2000, 2000))
    sibling_before = sibling_srt.read_bytes()
    (tmp_path / "calls.log").write_text("")
    rdir = tmp_path / "requests"
    app = _stub_app(tmp_path)
    shutil.copy(os.path.join(_REPO, "review_requests.py"), app / "review_requests.py")
    monkeypatch.setattr(rs, "ROOTS", [str(root)])
    monkeypatch.setattr(rs, "known_stems", lambda: [str(target)])
    monkeypatch.setenv("ANIME_ROOT", str(root))
    monkeypatch.setenv("REQUESTS_DIR", str(rdir))
    store = decisions.record({}, "I saw spondum", "I saw Spandam", "reject")
    monkeypatch.setattr(decisions, "decisions_for", lambda *a, **k: (store, "Show"))
    common.write_stamp(str(target) + common.STAMP_SUFFIX, str(target.parent / (target.name + ".mkv")))

    applied = rs.handle_apply(str(target))
    assert applied["changed"] == 1 and applied["queued"] is True, applied

    res, calls = _gated_run(tmp_path, root, extra_env={"LIBRARY_SWEEP": "false", "REQUESTS_DIR": str(rdir)})

    assert calls == ["repair Show - S01E05", "signs Show - S01E05", "mux Show - S01E05"], (calls, res.stdout, res.stderr)
    assert sibling_srt.read_bytes() == sibling_before
    assert not (sibling.parent / (sibling.name + ".eng.dubtitles.ass")).exists()
    assert (folder / "Show - S01E05.eng.dubtitles.ass").exists()
    assert "MERGE PASS COMPLETE" in res.stdout, res.stdout + res.stderr


def test_sweep_off_skips_a_queued_episode_whose_video_was_replaced_after_apply(tmp_path, monkeypatch):
    """Apply queues the rebuild, but a replaced release must never receive the old .srt: the
    merge pass runs hours later, so it re-checks the video-vs-srt age where it rewrites."""
    import decisions
    import review_server as rs

    root = tmp_path / "library"
    folder = root / "Show" / "Season 1"
    folder.mkdir(parents=True)
    stem = str(folder / "Show - S01E05")
    video = folder / "Show - S01E05.mkv"
    video.write_text("")
    with open(stem + ".dubtitles.conf.json", "w") as f:
        json.dump([{"start": 0.0, "end": 2.0, "text": "I saw spondum"}], f)
    (tmp_path / "calls.log").write_text("")
    rdir = tmp_path / "requests"
    app = _stub_app(tmp_path)
    shutil.copy(os.path.join(_REPO, "review_requests.py"), app / "review_requests.py")
    monkeypatch.setattr(rs, "ROOTS", [str(root)])
    monkeypatch.setattr(rs, "known_stems", lambda: [stem])
    monkeypatch.setenv("ANIME_ROOT", str(root))
    monkeypatch.setenv("REQUESTS_DIR", str(rdir))
    store = decisions.record({}, "I saw spondum", "I saw Spandam", "reject")
    monkeypatch.setattr(decisions, "decisions_for", lambda *a, **k: (store, "Show"))

    assert common.write_pending(stem, video=str(video))
    applied = rs.handle_apply(stem)
    assert applied["changed"] == 1 and applied["queued"] is True, applied

    srt = folder / "Show - S01E05.eng.dubtitles.srt"
    before = srt.read_bytes()
    # Sonarr replaces the release between Apply and the merge window.
    replaced = os.path.getmtime(srt) + 3600
    os.utime(video, (replaced, replaced))

    res, calls = _gated_run(tmp_path, root, extra_env={"LIBRARY_SWEEP": "false", "REQUESTS_DIR": str(rdir)})
    assert calls == [], (calls, res.stdout, res.stderr)
    assert srt.read_bytes() == before
    assert not (folder / "Show - S01E05.eng.dubtitles.ass").exists()
    assert "video is newer" in res.stdout, res.stdout + res.stderr


def _apply_queued_show(tmp_path, monkeypatch):
    """A show with one conf.json episode whose Apply has queued its rebuild."""
    import decisions
    import review_server as rs

    root = tmp_path / "library"
    folder = root / "Show" / "Season 1"
    folder.mkdir(parents=True)
    stem = str(folder / "Show - S01E05")
    video = folder / "Show - S01E05.mkv"
    video.write_text("")
    with open(stem + ".dubtitles.conf.json", "w") as f:
        json.dump([{"start": 0.0, "end": 2.0, "text": "I saw spondum"}], f)
    (tmp_path / "calls.log").write_text("")
    rdir = tmp_path / "requests"
    app = _stub_app(tmp_path)
    shutil.copy(os.path.join(_REPO, "review_requests.py"), app / "review_requests.py")
    monkeypatch.setattr(rs, "ROOTS", [str(root)])
    monkeypatch.setattr(rs, "known_stems", lambda: [stem])
    monkeypatch.setenv("ANIME_ROOT", str(root))
    monkeypatch.setenv("REQUESTS_DIR", str(rdir))
    store = decisions.record({}, "I saw spondum", "I saw Spandam", "reject")
    monkeypatch.setattr(decisions, "decisions_for", lambda *a, **k: (store, "Show"))
    common.write_stamp(stem + common.STAMP_SUFFIX, str(video))
    applied = rs.handle_apply(stem)
    assert applied["changed"] == 1 and applied["queued"] is True, applied
    return root, folder, stem, rdir, app


def test_reapplying_after_an_older_mtime_release_replacement_holds_old_subtitle(tmp_path, monkeypatch):
    """After an older-mtime release replacement, a second Apply reuses the one pending request,
    but the marker still names the first video (#279): the merge pass holds the old cards for
    generate to regenerate instead of assembling them onto the replacement."""
    import review_server as rs

    root, folder, stem, rdir, _app = _apply_queued_show(tmp_path, monkeypatch)
    first = next(rdir.glob("*.json"))
    video = folder / "Show - S01E05.mkv"
    original = video.stat()
    video.write_text("a different release")
    older = max(0, original.st_mtime_ns - 3600 * 10**9)
    os.utime(video, ns=(older, older))

    second = rs.handle_apply(stem)

    assert second["changed"] == 1 and second["queued"] is True, second
    assert second["request_id"] == first.stem and second.get("already_queued") is True, second
    res, calls = _gated_run(tmp_path, root, extra_env={"LIBRARY_SWEEP": "false", "REQUESTS_DIR": str(rdir)})

    assert calls == [], (calls, second, res.stdout, res.stderr)
    assert not (folder / "Show - S01E05.eng.dubtitles.ass").exists()
    assert "awaiting regeneration" in res.stdout, res.stdout + res.stderr
    assert "video is newer" not in res.stdout, res.stdout + res.stderr


def test_a_queued_episode_is_guarded_even_when_a_whole_show_request_covers_its_show(tmp_path, monkeypatch):
    """A whole-show request makes merge_pass walk the show folder instead of listing the queued
    episode as a scope target; its exact target is still guarded by the video-vs-srt age check."""
    import review_requests

    root, folder, _stem, rdir, _app = _apply_queued_show(tmp_path, monkeypatch)
    status, _ = review_requests.create({"show": "Show"}, anime_root=str(root), requests_dir=str(rdir))
    assert status == 201
    srt = folder / "Show - S01E05.eng.dubtitles.srt"
    video = folder / "Show - S01E05.mkv"
    before = srt.read_bytes()
    replaced = os.path.getmtime(srt) + 3600
    os.utime(video, (replaced, replaced))

    res, calls = _gated_run(tmp_path, root, extra_env={"LIBRARY_SWEEP": "false", "REQUESTS_DIR": str(rdir)})

    assert calls == [], (calls, res.stdout, res.stderr)
    assert srt.read_bytes() == before
    assert "video is newer" in res.stdout, res.stdout + res.stderr


def test_a_queued_episode_whose_video_was_replaced_is_skipped_in_a_default_library_sweep(tmp_path, monkeypatch):
    """The guard must also apply when LIBRARY_SWEEP is on (the default): the request still
    names the exact target, so its newer-video loose srt is skipped."""
    root, folder, _stem, _rdir, _app = _apply_queued_show(tmp_path, monkeypatch)
    srt = folder / "Show - S01E05.eng.dubtitles.srt"
    video = folder / "Show - S01E05.mkv"
    before = srt.read_bytes()
    replaced = os.path.getmtime(srt) + 3600
    os.utime(video, (replaced, replaced))

    res, calls = _gated_run(tmp_path, root)  # LIBRARY_SWEEP defaults on

    assert calls == [], (calls, res.stdout, res.stderr)
    assert srt.read_bytes() == before
    assert "video is newer" in res.stdout, res.stdout + res.stderr


def test_a_queued_episode_is_skipped_when_the_waiting_state_cannot_be_checked(tmp_path, monkeypatch):
    """waiting_state() must fail closed: if review_apply cannot be imported, skip the stem."""
    root, _folder, _stem, rdir, app = _apply_queued_show(tmp_path, monkeypatch)
    (app / "review_apply.py").write_text("raise RuntimeError('cannot import review_apply')\n")

    res, calls = _gated_run(tmp_path, root, extra_env={"LIBRARY_SWEEP": "false", "REQUESTS_DIR": str(rdir)})

    assert calls == [], (calls, res.stdout, res.stderr)
    assert "cannot tell" in res.stdout, res.stdout + res.stderr


def test_a_queued_episode_with_legacy_identity_fields_is_not_skipped_as_replaced(tmp_path, monkeypatch):
    """The branch no longer compares recorded video identity: a pending request carrying the
    removed video_size/video_mtime_ns fields for an earlier video is processed when the loose
    .srt is newer than the current video (mtime decides; #279 owns older-mtime replacements)."""
    root, folder, _stem, rdir, _app = _apply_queued_show(tmp_path, monkeypatch)
    req = next(rdir.glob("*.json"))
    doc = json.loads(req.read_text())
    doc["video_size"], doc["video_mtime_ns"] = 1, 1
    req.write_text(json.dumps(doc))
    srt = folder / "Show - S01E05.eng.dubtitles.srt"
    video = folder / "Show - S01E05.mkv"
    video.write_text("a different release")
    older = os.path.getmtime(srt) - 3600
    os.utime(video, (older, older))
    common.write_pending(str(folder / "Show - S01E05"), str(video))  # fresh work proven for the current video

    res, calls = _gated_run(tmp_path, root, extra_env={"LIBRARY_SWEEP": "false", "REQUESTS_DIR": str(rdir)})

    assert "repair Show - S01E05" in calls and "mux Show - S01E05" in calls, (calls, res.stdout, res.stderr)
    assert "replaced" not in res.stdout, res.stdout + res.stderr


def test_fresh_srt_after_replacement_is_processed_even_when_the_request_recorded_an_earlier_video(tmp_path, monkeypatch):
    """S1: a request's legacy video identity must not mark a fresh subtitle written after a
    newer replacement as the old leftover; the mtime check sees the fresh .srt and processes it."""
    root, folder, _stem, rdir, _app = _apply_queued_show(tmp_path, monkeypatch)
    req = next(rdir.glob("*.json"))
    doc = json.loads(req.read_text())
    doc["video_size"], doc["video_mtime_ns"] = 1, 1
    req.write_text(json.dumps(doc))
    srt = folder / "Show - S01E05.eng.dubtitles.srt"
    video = folder / "Show - S01E05.mkv"
    video.write_text("a newer replacement release")
    os.utime(video, (3000, 3000))
    srt.write_text("1\n00:00:00,000 --> 00:00:02,000\nfresh subtitle for the replacement\n\n")
    os.utime(srt, (4000, 4000))
    common.write_pending(str(folder / "Show - S01E05"), str(video))  # fresh work proven for the replacement

    res, calls = _gated_run(tmp_path, root, extra_env={"REQUESTS_DIR": str(rdir)})

    assert "repair Show - S01E05" in calls and "mux Show - S01E05" in calls, (calls, res.stdout, res.stderr)
    assert "replaced" not in res.stdout and "video is newer" not in res.stdout, res.stdout + res.stderr


def test_a_legacy_request_without_a_recorded_identity_is_not_treated_as_replaced(tmp_path, monkeypatch):
    """Requests without recorded identity fields run the existing video-newer-than-.srt check."""
    root, folder, _stem, rdir, _app = _apply_queued_show(tmp_path, monkeypatch)
    req = next(rdir.glob("*.json"))
    doc = json.loads(req.read_text())
    doc.pop("video_size", None)
    doc.pop("video_mtime_ns", None)
    req.write_text(json.dumps(doc))

    res, calls = _gated_run(tmp_path, root, extra_env={"LIBRARY_SWEEP": "false", "REQUESTS_DIR": str(rdir)})

    assert "repair Show - S01E05" in calls, (calls, res.stdout, res.stderr)
    assert "mux Show - S01E05" in calls, (calls, res.stdout, res.stderr)
    assert (folder / "Show - S01E05.eng.dubtitles.ass").exists()
    assert "replaced" not in res.stdout, res.stdout + res.stderr


def test_a_legacy_request_whose_video_is_newer_than_its_srt_is_skipped(tmp_path, monkeypatch):
    """A request whose video is newer than its .srt is skipped by the mtime check."""
    root, folder, _stem, rdir, _app = _apply_queued_show(tmp_path, monkeypatch)
    req = next(rdir.glob("*.json"))
    doc = json.loads(req.read_text())
    doc.pop("video_size", None)
    doc.pop("video_mtime_ns", None)
    req.write_text(json.dumps(doc))
    srt = folder / "Show - S01E05.eng.dubtitles.srt"
    video = folder / "Show - S01E05.mkv"
    replaced = os.path.getmtime(srt) + 3600
    os.utime(video, (replaced, replaced))

    res, calls = _gated_run(tmp_path, root, extra_env={"LIBRARY_SWEEP": "false", "REQUESTS_DIR": str(rdir)})

    assert calls == [], (calls, res.stdout, res.stderr)
    assert "video is newer" in res.stdout, res.stdout + res.stderr


@pytest.mark.parametrize("exact_targets", ["", "./Gone/Season 1/Gone - S01E01\n"])
def test_run_prune_with_no_collected_targets_does_nothing_and_never_falls_back_to_mux_roots(tmp_path, exact_targets):
    """A race that removes every queued show folder leaves run_prune with zero target roots:
    it must do nothing instead of calling mux.py --prune-backups with no roots (MUX_ROOTS)."""
    source = open(MERGE_PASS, encoding="utf-8").read()
    start = source.index("run_prune() {\n")
    end = source.index("\n}\n", start) + 3
    function = source[start:end]

    bindir = tmp_path / "fakebin"
    bindir.mkdir()
    calls_log = tmp_path / "prune-calls.log"
    calls_log.write_text("")
    shim = bindir / "python3"
    shim.write_text('#!/bin/sh\nprintf "%s\\n" "$*" >> "$CALLS_LOG"\n')
    shim.chmod(shim.stat().st_mode | stat.S_IEXEC | stat.S_IXGRP | stat.S_IXOTH)
    env = dict(os.environ)
    env["PATH"] = str(bindir) + os.pathsep + env["PATH"]
    env["APP"] = str(tmp_path / "app")
    env["EXACT_TARGETS"] = exact_targets
    env["CALLS_LOG"] = str(calls_log)

    res = subprocess.run(
        ["/bin/sh", "-c", function + '\n_exact_targets="$EXACT_TARGETS"\nrun_prune\n'],
        env=env,
        cwd=str(tmp_path),
        capture_output=True,
        text=True,
        timeout=30,
    )

    assert res.returncode == 0, res.stdout + res.stderr
    assert calls_log.read_text() == "", calls_log.read_text()


def test_sweep_off_a_queued_episode_keeps_every_step_path_within_its_episode_or_show(tmp_path, monkeypatch):
    """LIBRARY_SWEEP=false with one exact episode request: repair, signs, mux and backup pruning
    must all receive only paths inside that episode or its show, never the library root or a sibling."""
    import review_requests

    root = tmp_path / "library"
    target = root / "Show" / "Season 1" / "Show - S01E05"
    sibling = root / "Show" / "Season 1" / "Show - S01E01"
    other = root / "Other" / "Season 1" / "Other - S01E01"
    for stem in (target, sibling, other):
        stem.parent.mkdir(parents=True, exist_ok=True)
        (stem.parent / (stem.name + ".mkv")).write_text("video")
        (stem.parent / (stem.name + ".dubtitles.conf.json")).write_text("[]")
        (stem.parent / (stem.name + ".eng.dubtitles.srt")).write_text("1\n00:00:00,000 --> 00:00:02,000\nOLD\n\n")
    sibling_before = (sibling.parent / (sibling.name + ".eng.dubtitles.srt")).read_bytes()
    other_before = (other.parent / (other.name + ".eng.dubtitles.srt")).read_bytes()
    common.write_pending(str(target), str(target.parent / (target.name + ".mkv")))

    rdir = tmp_path / "requests"
    app = _stub_app(tmp_path)
    shutil.copy(os.path.join(_REPO, "review_requests.py"), app / "review_requests.py")
    status, payload = review_requests.queue_rebuild(str(target), "Show", anime_root=str(root), requests_dir=str(rdir))
    assert status == 201 and payload.get("id"), payload

    (tmp_path / "calls.log").write_text("")
    args_log = tmp_path / "args.log"
    prune_log = tmp_path / "prune.log"
    res, calls = _gated_run(
        tmp_path,
        root,
        extra_env={
            "LIBRARY_SWEEP": "false",
            "REQUESTS_DIR": str(rdir),
            "ARGS_LOG": str(args_log),
            "PRUNE_CALLLOG": str(prune_log),
        },
    )

    assert "MERGE PASS COMPLETE" in res.stdout, res.stdout + res.stderr
    invocations = []
    for line in args_log.read_text().splitlines():
        name, _, raw_args = line.partition("\t")
        invocations.append((name, json.loads(raw_args)))
    target_rel = "./Show/Season 1/Show - S01E05"
    assert invocations == [
        ("mux", ["--prune-backups", "./Show"]),
        ("repair", [target_rel + ".dubtitles.conf.json"]),
        ("signs", [target_rel + ".eng.dubtitles.srt"]),
        ("mux", ["--apply", target_rel + ".mkv"]),
    ], invocations
    assert prune_log.read_text().splitlines() == ["./Show"]
    assert calls == ["repair Show - S01E05", "signs Show - S01E05", "mux Show - S01E05"], calls
    assert (sibling.parent / (sibling.name + ".eng.dubtitles.srt")).read_bytes() == sibling_before
    assert (other.parent / (other.name + ".eng.dubtitles.srt")).read_bytes() == other_before
    for untouched in (sibling, other):
        assert not (untouched.parent / (untouched.name + ".eng.dubtitles.ass")).exists()
        assert not (untouched.parent / (untouched.name + ".dubtitles.done")).exists()
        assert not (untouched.parent / (untouched.name + ".dubtitles.stages.json")).exists()


def test_colon_separated_merge_roots_walks_every_root(tmp_path, monkeypatch):
    """MERGE_ROOTS is a colon list in the docs and Python stages; merge_pass.sh must visit each root."""
    monkeypatch.setattr(common, "OUTPUT_ROOT", "")
    app = _stub_app(tmp_path)
    bindir = _fake_bin(tmp_path, "mkvmerge")
    _fake_bin(tmp_path, "ffmpeg")
    roots = []
    for dirname, show, ep in (("libA", "ShowA", "epA"), ("libB", "ShowB", "epB")):
        root = tmp_path / dirname
        folder = root / show
        folder.mkdir(parents=True)
        (folder / f"{ep}.mkv").write_text("")
        (folder / f"{ep}.eng.dubtitles.srt").write_text("")
        common.write_pending(str(folder / ep), str(folder / f"{ep}.mkv"))
        roots.append(str(root))
    calls = tmp_path / "calls.log"
    calls.write_text("")
    env = dict(os.environ)
    env["PATH"] = bindir + os.pathsep + env["PATH"]
    env.update(
        MERGE_ROOTS=":".join(roots),
        APP_DIR=str(app),
        PYTHONPATH=_REPO,
        CALLLOG=str(calls),
        CONFIG_DIR=str(tmp_path / "nocfg"),
    )
    res = subprocess.run(["/bin/sh", MERGE_PASS], env=env, cwd=str(tmp_path), capture_output=True, text=True, timeout=60)
    entries = calls.read_text().splitlines()
    assert res.returncode == 0, res.stdout + res.stderr
    assert entries == ["repair epA", "signs epA", "mux epA", "repair epB", "signs epB", "mux epB"], (
        entries,
        res.stdout,
        res.stderr,
    )


def _two_colon_roots(tmp_path):
    """Two library roots with one pending episode each, plus the stubbed APP_DIR and call log."""
    app = _stub_app(tmp_path)
    bindir = _fake_bin(tmp_path, "mkvmerge")
    _fake_bin(tmp_path, "ffmpeg")
    roots = []
    for dirname, show, ep in (("libA", "ShowA", "epA"), ("libB", "ShowB", "epB")):
        root = tmp_path / dirname
        folder = root / show
        folder.mkdir(parents=True)
        (folder / f"{ep}.mkv").write_text("")
        (folder / f"{ep}.eng.dubtitles.srt").write_text("")
        common.write_pending(str(folder / ep), str(folder / f"{ep}.mkv"))
        roots.append(str(root))
    calls = tmp_path / "calls.log"
    calls.write_text("")
    env = dict(os.environ)
    env["PATH"] = bindir + os.pathsep + env["PATH"]
    env.update(
        APP_DIR=str(app),
        PYTHONPATH=_REPO,
        CALLLOG=str(calls),
        CONFIG_DIR=str(tmp_path / "nocfg"),
    )
    return roots, calls, env


def test_stop_flag_during_first_root_does_not_start_the_next_root(tmp_path, monkeypatch):
    """The parent root loop must honour the soft stop between roots, not launch root B."""
    monkeypatch.setattr(common, "OUTPUT_ROOT", "")
    roots, calls, env = _two_colon_roots(tmp_path)
    flag = tmp_path / "stop.flag"
    env.update(MERGE_ROOTS=":".join(roots), STOP_FLAG=str(flag), STUB_STOP_AFTER="repair")
    res = subprocess.run(["/bin/sh", MERGE_PASS], env=env, cwd=str(tmp_path), capture_output=True, text=True, timeout=60)
    entries = calls.read_text().splitlines()
    assert res.returncode == 0, res.stdout + res.stderr
    assert entries == ["repair epA", "signs epA"], (entries, res.stdout, res.stderr)
    assert res.stdout.count("MERGE_PASS_DONE") == 1, res.stdout
    assert "MERGE PASS STOPPED" in res.stdout


def test_colon_roots_work_when_bash_finds_the_script_on_path(tmp_path, monkeypatch):
    """#422: `bash merge_pass.sh` from another cwd finds the 0644 script on PATH; the child re-exec must too."""
    monkeypatch.setattr(common, "OUTPUT_ROOT", "")
    roots, calls, env = _two_colon_roots(tmp_path)
    scriptdir = _script_on_path(tmp_path / "scriptdir", env)
    env["MERGE_ROOTS"] = ":".join(roots)
    res = subprocess.run(["bash", "merge_pass.sh"], env=env, cwd=str(tmp_path), capture_output=True, text=True, timeout=60)
    assert not os.access(scriptdir / "merge_pass.sh", os.X_OK)
    assert res.returncode == 0, res.stdout + res.stderr
    assert calls.read_text().splitlines() == ["repair epA", "signs epA", "mux epA", "repair epB", "signs epB", "mux epB"], (
        res.stdout,
        res.stderr,
    )


def _script_on_path(scriptdir, env):
    """A non-executable copy of merge_pass.sh in ``scriptdir``, put first on PATH."""
    scriptdir.mkdir(exist_ok=True)
    shutil.copyfile(MERGE_PASS, scriptdir / "merge_pass.sh")
    env["PATH"] = str(scriptdir) + os.pathsep + env["PATH"]
    return scriptdir


def test_without_app_dir_a_script_found_on_path_finds_its_stages(tmp_path, monkeypatch):
    """#422: APP comes from where the script was found, not from the cwd."""
    monkeypatch.setattr(common, "OUTPUT_ROOT", "")
    roots, calls, env = _two_colon_roots(tmp_path)
    app = _script_on_path(Path(env.pop("APP_DIR")), env)
    env["MERGE_ROOTS"] = roots[0]
    res = subprocess.run(["bash", "merge_pass.sh"], env=env, cwd=str(tmp_path), capture_output=True, text=True, timeout=60)
    assert res.returncode == 0, res.stdout + res.stderr + str(app)
    assert calls.read_text().splitlines() == ["repair epA", "signs epA", "mux epA"], (res.stdout, res.stderr)


@pytest.mark.parametrize("roots", [":", "::"])
def test_delimiter_only_merge_roots_is_a_configuration_error(tmp_path, roots):
    """An empty colon list names no root: fail loudly instead of exiting 0 after doing nothing."""
    env = dict(os.environ)
    env.update(MERGE_ROOTS=roots, APP_DIR=str(tmp_path), PYTHONPATH=_REPO, CONFIG_DIR=str(tmp_path / "nocfg"))
    res = subprocess.run(["/bin/sh", MERGE_PASS], env=env, cwd=str(tmp_path), capture_output=True, text=True, timeout=60)
    assert res.returncode != 0, res.stdout + res.stderr
    assert "MERGE_ROOTS" in res.stdout + res.stderr
