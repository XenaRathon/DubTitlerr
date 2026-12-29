"""generate.py exits 78 when this GPU has no int8 path. gen_loop.sh must then stop starting shows and requests for the pass,
leave no .fail marker, put a queued request back in the queue, and still end the pass the usual way (last_sweep_end)."""

import json
import os
import shutil
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent

# Logs "SHOW|GENERATE_ONLY_RE", exits RC. The loop is ended by the stop flag, raised on the Nth call (STOP_ON_CALL).
_STUB = """\
import os, pathlib, sys
log = pathlib.Path(os.environ["CALLLOG"])
with log.open("a") as f:
    f.write(os.environ.get("SHOW_NAME", "") + "|" + os.environ.get("GENERATE_ONLY_RE", "") + "\\n")
if len(log.read_text().splitlines()) >= int(os.environ["STOP_ON_CALL"]):
    pathlib.Path(os.environ["STOP_FLAG"]).touch()
sys.exit(int(os.environ.get("RC", "78")))
"""


def _run_loop(tmp_path, order, request_show=None, _stub=None, final_newline=True, **extra):
    app = tmp_path / "app"
    (app / "shell").mkdir(parents=True)
    for rel in ("shell/lib.sh", "review_requests.py", "common.py"):
        shutil.copy(REPO / rel, app / rel)
    (app / "mine_glossary.py").write_text("")
    (app / "generate.py").write_text(_stub or _STUB)
    (app / "watch_queue.py").write_text("")
    anime = tmp_path / "anime"
    for show in set(order) | ({request_show} if request_show else set()):
        (anime / show).mkdir(parents=True)
    (tmp_path / "order.txt").write_text("\n".join(order) + ("\n" if final_newline else ""))
    cfg = tmp_path / "config"
    requests_dir = cfg / "requests"
    requests_dir.mkdir(parents=True)
    if request_show:
        (requests_dir / "20261012T100000Z-11111111.json").write_text(
            json.dumps(
                {"id": "20261012T100000Z-11111111", "show": request_show, "generate_only_re": "S01E01", "status": "pending"}
            )
        )
    env = {
        k: v for k, v in os.environ.items() if k not in ("REQUIRE_ENG", "WATCH_QUEUE_WINDOW_DAYS", "LIBRARY_SWEEP", "PYTHONPATH")
    }
    env.update(
        APP_DIR=str(app),
        ANIME_ROOT=str(anime),
        ANIME_ORDER=str(tmp_path / "order.txt"),
        CONFIG_DIR=str(cfg),
        HEARTBEAT_PATH=str(cfg / "heartbeat.json"),
        REQUESTS_DIR=str(requests_dir),
        GLOSSARY_DIR=str(tmp_path / "gloss"),
        STOP_FLAG=str(tmp_path / "stop"),
        CALLLOG=str(tmp_path / "calls.log"),
        RESCAN_INTERVAL="1",
        WATCH_QUEUE_WINDOW_DAYS="7",
        STOP_ON_CALL="2",
    )
    env.update(extra)
    proc = subprocess.run(["sh", str(REPO / "gen_loop.sh")], env=env, capture_output=True, text=True, timeout=60, cwd=tmp_path)
    log = tmp_path / "calls.log"
    return proc, (log.read_text().splitlines() if log.exists() else []), cfg, requests_dir


def test_a_sweep_stops_starting_shows_on_78_and_still_ends_the_pass(tmp_path):
    proc, calls, cfg, _ = _run_loop(tmp_path, ["Alpha", "Beta", "Gamma"])
    assert proc.returncode == 0, proc.stdout + proc.stderr
    # pass 1 tried Alpha only; pass 2 (after RESCAN_INTERVAL) tried Alpha again and raised the stop flag
    assert calls == ["Alpha|", "Alpha|"]
    assert proc.stdout.count("GENERATE stopped: GPU configuration error, see the hint above; fix COMPUTE_TYPE in Settings") == 2
    assert "GENERATE stalled" not in proc.stdout and "GENERATE crashed" not in proc.stdout
    assert not list((tmp_path / "anime").rglob("*.dubtitles.fail"))
    beat = json.loads((cfg / "heartbeat.json").read_text())
    assert beat["last_sweep_end"] >= beat["last_sweep_start"]  # the pass ended as usual
    assert proc.stdout.count("SWEEP COMPLETE") >= 1


def test_other_failures_still_move_on_to_the_next_show(tmp_path):
    # guard: only 78 stops the pass. A different nonzero code with no new marker is "stalled", and the next show runs.
    proc, calls, _, _ = _run_loop(tmp_path, ["Alpha", "Beta"], RC="3", STOP_ON_CALL="2")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert calls == ["Alpha|", "Beta|"]
    assert "GENERATE stopped" not in proc.stdout


def test_a_request_that_hits_78_goes_back_to_the_queue_and_nothing_else_starts(tmp_path):
    proc, calls, cfg, requests_dir = _run_loop(tmp_path, ["Alpha"], request_show="Frieren", STOP_ON_CALL="2")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    # pass 1 ran the request (78) and ended without sweeping; pass 2 found it pending again, ran it, and raised the stop flag
    assert calls == ["Frieren|S01E01", "Frieren|S01E01"]  # the sweep's Alpha never started
    assert "GENERATE stopped: GPU configuration error" in proc.stdout
    assert "goes back to the queue" in proc.stdout
    body = json.loads((requests_dir / "20261012T100000Z-11111111.json").read_text())
    assert body["status"] == "pending"  # not failed, not done
    assert not (requests_dir / "failed").exists() or not any((requests_dir / "failed").iterdir())
    assert not list((tmp_path / "anime").rglob("*.dubtitles.fail"))
    beat = json.loads((cfg / "heartbeat.json").read_text())
    assert beat["last_sweep_end"] >= beat["last_sweep_start"]


def test_a_request_failing_otherwise_is_still_marked_failed(tmp_path):
    # guard: rc 3 with no progress keeps today's path, the request is finished as failed
    proc, calls, _, requests_dir = _run_loop(tmp_path, ["Alpha"], request_show="Frieren", RC="3", STOP_ON_CALL="2")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert calls[0] == "Frieren|S01E01"
    assert "goes back to the queue" not in proc.stdout
    assert not (requests_dir / "20261012T100000Z-11111111.json").exists() or (
        json.loads((requests_dir / "20261012T100000Z-11111111.json").read_text())["status"] != "pending"
    )


def test_a_request_that_arrives_mid_sweep_and_hits_78_stops_the_show_that_was_next(tmp_path):
    # the request is queued while the first show runs, so the per-show drain (not the pass-start one) picks it up
    stub = _STUB.replace(
        'sys.exit(int(os.environ.get("RC", "78")))',
        'rq = pathlib.Path(os.environ["REQUESTS_DIR"]) / "20261012T100000Z-22222222.json"\n'
        'if os.environ.get("SHOW_NAME") == "Alpha" and not rq.exists():\n'
        '    rq.write_text(os.environ["NEW_REQUEST"])\n'
        "    sys.exit(0)\n"
        'sys.exit(int(os.environ.get("RC", "78")))',
    )
    request = json.dumps(
        {"id": "20261012T100000Z-22222222", "show": "Frieren", "generate_only_re": "S01E01", "status": "pending"}
    )
    proc, calls, cfg, requests_dir = _run_loop(
        tmp_path, ["Alpha", "Beta", "Frieren"], NEW_REQUEST=request, STOP_ON_CALL="3", _stub=stub
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    # pass 1: Alpha, then the request (78), then nothing; pass 2 opens with the same request. Beta never starts.
    assert calls == ["Alpha|", "Frieren|S01E01", "Frieren|S01E01"], calls
    assert json.loads((requests_dir / "20261012T100000Z-22222222.json").read_text())["status"] == "pending"
    assert not list((tmp_path / "anime").rglob("*.dubtitles.fail"))


def test_order_file_without_a_final_newline_still_runs_the_last_show(tmp_path):
    # Mutation caught: `while read` drops the final partial line, so the last show never started.
    proc, calls, _, _ = _run_loop(tmp_path, ["Alpha", "Beta"], RC="0", STOP_ON_CALL="2", final_newline=False)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert calls == ["Alpha|", "Beta|"], calls
