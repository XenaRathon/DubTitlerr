"""#63: gen_loop.sh writes the heartbeat /healthz reads on every pass; one that cannot be written never stops the loop.
The generate loop's run status (#46) is checked here too, stage by stage."""

import json
import os
import shutil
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
with open(os.environ["CALLLOG"], "a") as f:
    f.write(json.dumps([{name!r}, doc]) + "\\n")
"""
_STUB_GENERATE = (
    _SNAP.format(name="generate")
    + 'open(os.environ["CALLLOG"] + ".argv", "a").write(" ".join(sys.argv[1:]) + "\\n")\n'
    + 'open(os.environ["STOP_FLAG"], "w").close()\n'
)


def _run_loop(
    tmp_path,
    sweep=None,
    with_order=True,
    requests=False,
    heartbeat=None,
    anime_exists=True,
    stop_in_watch=False,
    stop_in_export=False,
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
    anime = tmp_path / "anime"
    if anime_exists:
        (anime / "Frieren").mkdir(parents=True)
        (anime / "Other").mkdir()
    order = tmp_path / "order.txt"
    if with_order:
        order.write_text("Other\n")
    gloss = tmp_path / "gloss"
    gloss.mkdir()
    (gloss / "Other.json").write_text("{}")  # a glossary on disk turns ACQUIRE and VERIFY on for the show
    cfg = tmp_path / "config"
    requests_dir = cfg / "requests"
    requests_dir.mkdir(parents=True)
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
    assert set(hb) == {"last_sweep_start", "last_sweep_end", "roots_readable", "order_file_present"}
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
    hb["last_sweep_end"] = int(time.time()) - 3 * 3600 - 5  # past 3 x RESCAN_INTERVAL
    (cfg / "heartbeat.json").write_text(json.dumps(hb))
    status, payload = healthz(cfg)
    assert status == 503 and payload["reasons"][0].startswith("stale: last sweep ended")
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
    for name, doc in calls:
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
