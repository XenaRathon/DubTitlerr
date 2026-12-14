"""#63: gen_loop.sh writes the heartbeat /healthz reads on every pass; one that cannot be written never stops the loop.
The generate loop's run status (#46) is checked here too, stage by stage."""

import json
import os
import shutil
import stat
import subprocess
import time
from pathlib import Path

import pytest

import common
import review_server

REPO = Path(__file__).resolve().parent.parent

# The stubs log what the run status said when each stage was entered. generate.py always raises the soft-stop flag, so the loop
# ends its first pass and leaves from the idle wait: the whole pass runs, nothing waits.
_SNAP = """\
import json, os, sys
status = os.path.join(os.path.dirname(os.environ["HEARTBEAT_PATH"]), "run-status-gen.json")
doc = json.load(open(status)) if os.path.exists(status) else None
hb = os.environ["HEARTBEAT_PATH"]
with open(os.environ["CALLLOG"], "a") as f:
    f.write(json.dumps([{name!r}, doc, json.load(open(hb)) if os.path.exists(hb) else None]) + "\\n")
"""
_STUB_GENERATE = (
    _SNAP.format(name="generate")
    + 'open(os.environ["CALLLOG"] + ".argv", "a").write(" ".join(sys.argv[1:]) + "\\n")\n'
    + 'if os.environ.get("GEN_WRITES_SCHEDULE"):  # the window closes while this show is being generated\n'
    + '    open(os.path.join(os.environ["CONFIG_DIR"], "schedule.json"), "w").write(os.environ["GEN_WRITES_SCHEDULE"])\n'
    + 'if not os.environ.get("NO_STOP"):\n    open(os.environ["STOP_FLAG"], "w").close()\n'
)
# `date +%s` counts up by one per call, so every sign of life carries a different time and a missing write cannot hide behind
# the same second; any other `date` is the real one.
_FAKE_DATE = """#!/bin/sh
if [ "$1" = "+%s" ]; then
\tn=$(cat "$DATE_COUNTER" 2>/dev/null || echo 1700000000)
\tn=$((n + 1))
\techo "$n" >"$DATE_COUNTER"
\techo "$n"
else
\texec {real} "$@"
fi
"""


def _run_loop(
    tmp_path,
    sweep=None,
    with_order=True,
    requests=False,
    heartbeat=None,
    anime_exists=True,
    stop_in_watch=False,
    stop_in_export=False,
    fake_date=False,
    stop_after_sleeps=None,
    schedule=None,
    seed_status=None,
    preset_stop=False,
    order_text="Other\n",
    **extra,
):
    app = tmp_path / "app"
    (app / "shell").mkdir(parents=True)
    shutil.copy(REPO / "shell" / "lib.sh", app / "shell" / "lib.sh")
    shutil.copy(REPO / "review_requests.py", app / "review_requests.py")
    shutil.copy(REPO / "common.py", app / "common.py")  # gen_loop.sh imports it from APP_DIR, as it does in the image
    (app / "mine_glossary.py").write_text(_SNAP.format(name="mine"))
    (app / "glossary_acquire.py").write_text(_SNAP.format(name="acquire"))
    (app / "glossary_verify.py").write_text(_SNAP.format(name="verify"))
    (app / "generate.py").write_text(_STUB_GENERATE)
    (app / "watch_queue.py").write_text('import os; open(os.environ["STOP_FLAG"], "w").close()\n' if stop_in_watch else "")
    if stop_in_export:  # the stop flag goes up as the pass applies its stored settings: the pass runs, then the loop leaves
        (app / "review_settings_write.py").write_text(
            'import os, sys\nif sys.argv[1] == "export":\n    open(os.environ["STOP_FLAG"], "w").close()\n'
        )
    if stop_after_sleeps:  # every wait returns at once; the stop flag goes up on the Nth, so a long idle wait runs in no time
        with open(app / "shell" / "lib.sh", "a") as f:
            f.write(
                "sleep_unless_stopped() { _sus_n=$((${_sus_n:-0} + 1)); "
                'echo "$1" >>"${SLEEPLOG:-/dev/null}"; '
                '[ -z "${INODELOG:-}" ] || ls -i "$CONFIG_DIR/run-status-gen.json" >>"$INODELOG" 2>/dev/null; '
                f'if [ "$_sus_n" -ge {stop_after_sleeps} ]; then : >"$STOP_FLAG"; fi; return 0; }}\n'
            )
    anime = tmp_path / "anime"
    if anime_exists:
        (anime / "Frieren").mkdir(parents=True)
        (anime / "Other").mkdir()
    order = tmp_path / "order.txt"
    if with_order:
        order.write_text(order_text)
    gloss = tmp_path / "gloss"
    gloss.mkdir()
    (gloss / "Other.json").write_text("{}")  # a glossary on disk turns ACQUIRE and VERIFY on for the show
    cfg = tmp_path / "config"
    requests_dir = cfg / "requests"
    requests_dir.mkdir(parents=True)
    if schedule is not None:
        (cfg / "schedule.json").write_text(json.dumps(schedule))
    if seed_status is not None:  # what a restart or a soft stop leaves behind
        (cfg / "run-status-gen.json").write_text(json.dumps(seed_status))
    if preset_stop:
        (tmp_path / "stop").write_text("")
    if requests:
        (requests_dir / "20261012T100000Z-11111111.json").write_text(
            json.dumps({"id": "20261012T100000Z-11111111", "show": "Frieren", "generate_only_re": "S01E01", "status": "pending"})
        )
    env = {
        k: v
        for k, v in os.environ.items()
        if k not in ("REQUIRE_ENG", "WATCH_QUEUE_WINDOW_DAYS", "LIBRARY_SWEEP", "OUTPUT_MODE", "PYTHONPATH")
    }
    env.update(
        APP_DIR=str(app),
        ANIME_ROOT=str(anime),
        ANIME_ORDER=str(order),
        CONFIG_DIR=str(cfg),
        REQUESTS_DIR=str(requests_dir),
        GLOSSARY_DIR=str(gloss),
        STOP_FLAG=str(tmp_path / "stop"),
        CALLLOG=str(tmp_path / "calls.log"),
        HEARTBEAT_PATH=str(heartbeat or cfg / "heartbeat.json"),
        RESCAN_INTERVAL="3600",
    )
    if sweep is not None:
        env["LIBRARY_SWEEP"] = sweep
    if stop_in_watch:
        env["WATCH_QUEUE_WINDOW_DAYS"] = "7"
    if fake_date:
        bindir = tmp_path / "fakebin"
        bindir.mkdir()
        (bindir / "date").write_text(_FAKE_DATE.format(real=shutil.which("date")))
        (bindir / "date").chmod(0o755)
        env.update(PATH=str(bindir) + os.pathsep + env["PATH"], DATE_COUNTER=str(tmp_path / "date.count"))
    if stop_after_sleeps:
        env["NO_STOP"] = "1"
    env.update(extra)
    proc = subprocess.run(
        ["sh", str(REPO / "gen_loop.sh")], env=env, cwd=str(tmp_path), capture_output=True, text=True, timeout=60
    )
    calls = (
        [json.loads(line) for line in (tmp_path / "calls.log").read_text().splitlines()]
        if (tmp_path / "calls.log").exists()
        else []
    )
    return proc, calls, cfg


def _heartbeat(cfg):
    return json.loads((cfg / "heartbeat.json").read_text())


@pytest.fixture
def healthz(monkeypatch):
    """handle_healthz() against a given config directory's heartbeat."""

    def ask(cfg, rescan="3600"):
        monkeypatch.setattr(common, "HEARTBEAT_PATH", str(cfg / "heartbeat.json"))
        monkeypatch.setenv("RESCAN_INTERVAL", rescan)
        return review_server.handle_healthz()

    return ask


# --- the heartbeat -----------------------------------------------------------------------------------------------------


def test_a_sweep_pass_writes_all_four_fields_and_healthz_is_200(tmp_path, healthz):
    t0 = int(time.time())
    proc, _, cfg = _run_loop(tmp_path)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    hb = _heartbeat(cfg)
    assert hb["roots_readable"] is True and hb["order_file_present"] is True
    assert t0 <= hb["last_sweep_start"] <= hb["last_sweep_end"] <= int(time.time())
    assert healthz(cfg) == (200, {"ok": True})


def test_a_requests_only_pass_with_the_sweep_off_counts_as_a_pass(tmp_path, healthz):
    # Mutation caught: the heartbeat is written only on the sweep path, so a builder serving only requests goes 503.
    proc, calls, cfg = _run_loop(tmp_path, sweep="false", requests=True, with_order=False)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert [(c[0], c[1]["show"]) for c in calls] == [("mine", "Frieren"), ("generate", "Frieren")]  # the request ran
    assert "no order file" not in proc.stdout
    hb = _heartbeat(cfg)
    assert set(hb) == {"last_sweep_start", "last_sweep_end", "roots_readable", "order_file_present", "alive_at"}
    assert hb["order_file_present"] is True  # no order file is needed with the sweep off
    assert healthz(cfg) == (200, {"ok": True})


def test_a_pass_with_the_sweep_off_and_nothing_queued_still_ends_with_a_heartbeat(tmp_path, healthz):
    proc, calls, cfg = _run_loop(tmp_path, sweep="off", with_order=False, stop_in_export=True)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert calls == []  # nothing ran at all
    hb = _heartbeat(cfg)
    assert hb["last_sweep_end"] >= hb["last_sweep_start"] and hb["order_file_present"] is True
    assert healthz(cfg)[0] == 200


def test_a_missing_order_file_writes_order_file_present_false_and_healthz_is_503(tmp_path, healthz):
    proc, calls, cfg = _run_loop(tmp_path, with_order=False, stop_in_watch=True)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "no order file" in proc.stdout and calls == []
    hb = _heartbeat(cfg)
    assert hb["order_file_present"] is False and "last_sweep_start" in hb and "last_sweep_end" not in hb
    status, payload = healthz(cfg)
    assert status == 503 and "order_file_present is false" in payload["reasons"]


def test_an_order_file_that_appears_clears_the_false(tmp_path, healthz):
    proc, _, cfg = _run_loop(tmp_path, with_order=False, stop_in_watch=True)
    assert _heartbeat(cfg)["order_file_present"] is False
    (tmp_path / "stop").unlink()
    (tmp_path / "order.txt").write_text("Other\n")
    proc2 = _loop_again(tmp_path)
    assert proc2.returncode == 0, proc2.stdout + proc2.stderr
    assert _heartbeat(cfg)["order_file_present"] is True and healthz(cfg)[0] == 200


def _loop_again(tmp_path):
    """Run gen_loop.sh once more in the layout _run_loop built (same app, config and order file), without the watch queue."""
    cfg = tmp_path / "config"
    env = {
        k: v
        for k, v in os.environ.items()
        if k not in ("REQUIRE_ENG", "WATCH_QUEUE_WINDOW_DAYS", "LIBRARY_SWEEP", "OUTPUT_MODE", "PYTHONPATH")
    }
    env.update(
        APP_DIR=str(tmp_path / "app"),
        ANIME_ROOT=str(tmp_path / "anime"),
        ANIME_ORDER=str(tmp_path / "order.txt"),
        CONFIG_DIR=str(cfg),
        REQUESTS_DIR=str(cfg / "requests"),
        GLOSSARY_DIR=str(tmp_path / "gloss"),
        STOP_FLAG=str(tmp_path / "stop"),
        CALLLOG=str(tmp_path / "calls.log"),
        HEARTBEAT_PATH=str(cfg / "heartbeat.json"),
        RESCAN_INTERVAL="3600",
    )
    return subprocess.run(
        ["sh", str(REPO / "gen_loop.sh")], env=env, cwd=str(tmp_path), capture_output=True, text=True, timeout=60
    )


def test_an_unreadable_anime_root_is_recorded_and_healthz_is_503(tmp_path, healthz):
    proc, _, cfg = _run_loop(tmp_path, anime_exists=False, stop_in_export=True)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert _heartbeat(cfg)["roots_readable"] is False
    status, payload = healthz(cfg)
    assert status == 503 and "roots_readable is false" in payload["reasons"]


def test_healthz_is_503_when_the_heartbeat_is_stale_or_missing(tmp_path, healthz):
    proc, _, cfg = _run_loop(tmp_path)
    assert healthz(cfg)[0] == 200
    hb = _heartbeat(cfg)
    hb["last_sweep_end"] = hb["alive_at"] = int(time.time()) - 3 * 3600 - 5  # past 3 x RESCAN_INTERVAL, and no sign of life since
    (cfg / "heartbeat.json").write_text(json.dumps(hb))
    status, payload = healthz(cfg)
    assert status == 503 and payload["reasons"][0].startswith("stale: no sign of life")
    (cfg / "heartbeat.json").unlink()
    assert healthz(cfg) == (503, {"ok": False, "reasons": ["no heartbeat yet"]})


def test_a_heartbeat_that_cannot_be_written_never_stops_the_loop(tmp_path):
    proc, calls, _ = _run_loop(tmp_path, heartbeat=tmp_path / "no-such-dir" / "heartbeat.json")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert [c[0] for c in calls] == ["mine", "acquire", "verify", "generate"]  # the whole pass ran
    assert "SWEEP COMPLETE" in proc.stdout
    assert "heartbeat write failed" in proc.stderr  # and it said so
    assert "run status write failed" in proc.stderr


def test_a_missing_common_module_never_stops_the_loop(tmp_path):
    """An image where `import common` fails (a misbuilt APP_DIR) still sweeps: the helpers are failure-swallowed."""
    _run_loop(
        tmp_path, with_order=False, stop_in_watch=True
    )  # lays the directories out; this pass stops at the missing order file
    (tmp_path / "stop").unlink()
    (tmp_path / "order.txt").write_text("Other\n")
    (tmp_path / "app" / "common.py").unlink()
    (tmp_path / "config" / "heartbeat.json").unlink()
    proc = _loop_again(tmp_path)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "SWEEP COMPLETE" in proc.stdout
    assert not (tmp_path / "config" / "heartbeat.json").exists()


# --- the generate loop's run status ------------------------------------------------------------------------------------------


def test_the_loop_writes_each_stage_for_its_show_then_idle(tmp_path):
    proc, calls, cfg = _run_loop(tmp_path)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert [c[0] for c in calls] == ["mine", "acquire", "verify", "generate"]
    for name, doc, _hb_then in calls:
        assert doc["stage"] == name and doc["show"] == "Other"
        assert set(doc) == {"show", "episode", "stage", "started_at", "updated_at", "sweep_started_at"}
        assert doc["episode"] is None  # generate.py adds the episode as it goes
        assert doc["sweep_started_at"] == _heartbeat(cfg)["last_sweep_start"]
    assert json.loads((cfg / "run-status-gen.json").read_text())["state"] == "idle"
    assert not (cfg / "run-status-merge.json").exists()  # the generate loop never writes the merge file


def test_a_request_run_writes_its_stages_for_the_requested_show(tmp_path):
    proc, calls, cfg = _run_loop(tmp_path, sweep="false", requests=True, with_order=False)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert [(c[0], c[1]["show"]) for c in calls] == [
        ("mine", "Frieren"),
        ("generate", "Frieren"),
    ]  # no glossary: no acquire, verify
    assert json.loads((cfg / "run-status-gen.json").read_text())["state"] == "idle"


def test_generate_is_told_when_the_sweep_started_so_it_can_add_its_episodes(tmp_path):
    proc, _, cfg = _run_loop(tmp_path)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    argv = (tmp_path / "calls.log.argv").read_text().splitlines()
    assert argv == [f"--root {tmp_path}/anime/Other --sweep-started-at {_heartbeat(cfg)['last_sweep_start']}"]


# --- alive_at: a sign of life for /healthz ------------------------------------------------------------------------------


def test_alive_at_is_written_at_pass_start_and_at_every_stage_start(tmp_path):
    proc, calls, cfg = _run_loop(tmp_path, fake_date=True)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert [c[0] for c in calls] == ["mine", "acquire", "verify", "generate"]
    seen = [c[2]["alive_at"] for c in calls]
    assert seen == sorted(set(seen)), seen  # each stage start wrote its own, later one
    assert seen[0] > _heartbeat(cfg)["last_sweep_start"]  # the first stage's write is not just the pass-start one


def test_a_first_pass_in_progress_has_alive_at_but_no_last_sweep_end(tmp_path, monkeypatch):
    """The heartbeat the review container would read while generate.py runs, in the first pass of a fresh install."""
    proc, calls, cfg = _run_loop(tmp_path)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    during = calls[-1][2]  # the heartbeat as generate.py saw it
    assert "last_sweep_end" not in during and during["alive_at"] >= during["last_sweep_start"]
    monkeypatch.setattr(common, "HEARTBEAT_PATH", str(tmp_path / "during.json"))
    (tmp_path / "during.json").write_text(json.dumps(during))
    monkeypatch.setenv("RESCAN_INTERVAL", "3600")
    assert review_server.handle_healthz() == (200, {"ok": True})


def test_a_closed_schedule_window_keeps_writing_alive_at_while_it_waits(tmp_path):
    soon = time.gmtime(time.time() + 7200)
    later = time.gmtime(time.time() + 10800)
    window = {"enabled": True, "open": time.strftime("%H:%M", soon), "close": time.strftime("%H:%M", later), "tz": "UTC"}
    proc, calls, cfg = _run_loop(tmp_path, fake_date=True, stop_after_sleeps=4, schedule=window, SCHEDULE_CHECK_INTERVAL="1")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert proc.stdout.count("schedule window closed") == 4 and calls == []  # it waited, and nothing ran
    hb = _heartbeat(cfg)
    assert hb["alive_at"] == 1700000004  # one write per wait, none from anything else
    assert "last_sweep_start" not in hb and "last_sweep_end" not in hb  # no pass ever started


def test_a_long_check_interval_is_cut_to_ten_minutes_so_alive_at_keeps_moving(tmp_path):
    window = {
        "enabled": True,
        "open": time.strftime("%H:%M", time.gmtime(time.time() + 7200)),
        "close": time.strftime("%H:%M", time.gmtime(time.time() + 10800)),
        "tz": "UTC",
    }
    # the sleeps are replaced by a stub that records how long each was asked to sleep
    proc, _, _ = _run_loop(
        tmp_path, stop_after_sleeps=2, schedule=window, SCHEDULE_CHECK_INTERVAL="3600", SLEEPLOG=str(tmp_path / "s.log")
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert (tmp_path / "s.log").read_text().split() == ["600", "600"]


def test_the_idle_wait_writes_alive_at_every_five_minutes(tmp_path):
    proc, calls, cfg = _run_loop(tmp_path, fake_date=True, stop_after_sleeps=700, RESCAN_INTERVAL="1000")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "SWEEP COMPLETE" in proc.stdout
    hb = _heartbeat(cfg)
    assert hb["alive_at"] - hb["last_sweep_end"] == 2  # at 300 s and at 600 s of the idle wait


def test_generate_writes_alive_at_for_each_episode(monkeypatch, tmp_path):
    import test_run_status as trs

    cfgdir = tmp_path / "config"
    cfgdir.mkdir()
    monkeypatch.setattr(common, "HEARTBEAT_PATH", str(cfgdir / "heartbeat.json"))
    generate = trs._generate(monkeypatch)
    seen = []
    orig = common.heartbeat_main

    def spy(argv):
        ok = orig(argv)
        seen.append(dict(json.loads((cfgdir / "heartbeat.json").read_text())))
        return ok

    monkeypatch.setattr(common, "heartbeat_main", spy)
    trs._drive_generate(generate, monkeypatch, tmp_path, cfgdir, {"SHOW_NAME": "Frieren"}, ["--sweep-started-at", "1700000000"])
    assert len(seen) == 2 and all(h["alive_at"] >= time.time() - 60 for h in seen)


def test_a_hand_run_generate_writes_no_alive_at(monkeypatch, tmp_path):
    import test_run_status as trs

    cfgdir = tmp_path / "config"
    cfgdir.mkdir()
    monkeypatch.setattr(common, "HEARTBEAT_PATH", str(cfgdir / "heartbeat.json"))
    generate = trs._generate(monkeypatch)
    trs._drive_generate(generate, monkeypatch, tmp_path, cfgdir, {"SHOW_NAME": "Frieren"})
    assert not (cfgdir / "heartbeat.json").exists()


# --- heartbeat.json: readable by the review container, and no temp file left behind ---------------------------------------


def test_heartbeat_is_world_readable_whatever_the_umask(tmp_path, monkeypatch):
    monkeypatch.setattr(common, "HEARTBEAT_PATH", str(tmp_path / "heartbeat.json"))
    old = os.umask(0o077)
    try:
        common.heartbeat(last_sweep_end=1)
        common.heartbeat(alive_at=2)  # the rewrite keeps the mode too
    finally:
        os.umask(old)
    assert stat.S_IMODE(os.stat(tmp_path / "heartbeat.json").st_mode) == 0o644
    assert json.loads((tmp_path / "heartbeat.json").read_text()) == {"last_sweep_end": 1, "alive_at": 2}  # merged, as before


def test_a_failed_heartbeat_write_keeps_the_old_document_and_leaves_no_temp_file(tmp_path, monkeypatch):
    monkeypatch.setattr(common, "HEARTBEAT_PATH", str(tmp_path / "heartbeat.json"))
    common.heartbeat(last_sweep_end=1)

    def boom(*a, **k):
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(OSError):
        common.heartbeat(last_sweep_end=2)
    monkeypatch.undo()
    assert json.loads((tmp_path / "heartbeat.json").read_text()) == {"last_sweep_end": 1}
    assert [p.name for p in tmp_path.iterdir()] == ["heartbeat.json"]


def test_a_heartbeat_that_cannot_be_serialised_leaves_no_temp_file(tmp_path, monkeypatch):
    monkeypatch.setattr(common, "HEARTBEAT_PATH", str(tmp_path / "heartbeat.json"))
    with pytest.raises(TypeError):
        common.heartbeat(bad=object())
    assert list(tmp_path.iterdir()) == []


# --- the generate row never outlives the work: a closed window, a restart --------------------------------------------------


def _closed_window():
    return {
        "enabled": True,
        "open": time.strftime("%H:%M", time.gmtime(time.time() + 7200)),
        "close": time.strftime("%H:%M", time.gmtime(time.time() + 10800)),
        "tz": "UTC",
    }


def _running_row(stage="generate", show="Frieren"):
    old = int(time.time()) - 7200
    return {"show": show, "episode": "S01E01", "stage": stage, "started_at": old, "updated_at": old, "sweep_started_at": old}


def test_a_window_that_closes_mid_pass_leaves_the_generate_row_idle_not_stale(tmp_path):
    # the pass is generating its first show when the window closes; the loop then waits on the closed window for the next show
    proc, calls, cfg = _run_loop(
        tmp_path,
        order_text="Other\nFrieren\n",
        stop_after_sleeps=2,
        SCHEDULE_CHECK_INTERVAL="1",
        GEN_WRITES_SCHEDULE=json.dumps(_closed_window()),
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert [c[0] for c in calls] == ["mine", "acquire", "verify", "generate"]  # the first show ran; the second did not start
    assert calls[-1][1]["stage"] == "generate"  # the row did say generate while it ran
    assert "schedule window closed" in proc.stdout
    assert json.loads((cfg / "run-status-gen.json").read_text())["state"] == "idle"  # and does not once the loop is waiting


def test_booting_straight_into_a_closed_window_shows_idle(tmp_path):
    proc, calls, cfg = _run_loop(
        tmp_path, stop_after_sleeps=1, schedule=_closed_window(), seed_status=_running_row(), SCHEDULE_CHECK_INTERVAL="1"
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert calls == []
    assert json.loads((cfg / "run-status-gen.json").read_text())["state"] == "idle"


def test_the_idle_row_is_written_once_per_wait_not_on_every_check(tmp_path):
    # three closed checks, one idle write: the file (an atomic replace gives it a new inode each time) stays the same through the wait
    log = tmp_path / "inodes.log"
    proc, _, cfg = _run_loop(
        tmp_path,
        stop_after_sleeps=3,
        schedule=_closed_window(),
        seed_status=_running_row(),
        SCHEDULE_CHECK_INTERVAL="1",
        INODELOG=str(log),
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert proc.stdout.count("schedule window closed") == 3
    inodes = [line.split()[0] for line in log.read_text().splitlines()]
    assert len(inodes) == 3 and len(set(inodes)) == 1, inodes


def test_the_generate_loop_clears_a_row_left_by_a_restart_before_any_work(tmp_path):
    # a soft stop mid-stage, then the container comes back: the stop flag is up, so the loop does no work, yet the row is cleared
    proc, calls, cfg = _run_loop(tmp_path, seed_status=_running_row("verify"), preset_stop=True)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert calls == [] and "soft stop, not starting the next sweep" in proc.stdout
    row = json.loads((cfg / "run-status-gen.json").read_text())
    assert row["state"] == "idle" and set(row) == {"state", "updated_at"}
