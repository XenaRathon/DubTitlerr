"""The run status behind the Runs page's "Now running" section (#46): the writers, the two loops that call them, and
GET /api/runs/current. Each loop owns one file in the directory of HEARTBEAT_PATH and rewrites it whole, atomically."""

import json
import os
import stat
import subprocess
import sys
import threading
import time
import types

import pytest

import common
import review_server

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    """A config directory the heartbeat and the status files share, as /config does in the container."""
    d = tmp_path / "config"
    d.mkdir()
    monkeypatch.setattr(common, "HEARTBEAT_PATH", str(d / "heartbeat.json"))
    return d


def _read(cfg, loop):
    return json.loads((cfg / f"run-status-{loop}.json").read_text())


# --- the writers -------------------------------------------------------------------------------------------------------


def test_gen_status_has_the_documented_fields_at_every_stage(cfg):
    for stage in ("mine", "acquire", "verify", "generate"):
        assert common.write_run_status("gen", stage, show="Frieren", episode="S01E03", sweep_started_at=1700000000) is True
        doc = _read(cfg, "gen")
        assert set(doc) == {"show", "episode", "stage", "started_at", "updated_at", "sweep_started_at"}
        assert (doc["show"], doc["episode"], doc["stage"], doc["sweep_started_at"]) == ("Frieren", "S01E03", stage, 1700000000)
        assert abs(doc["started_at"] - time.time()) < 5 and doc["updated_at"] >= doc["started_at"]


def test_merge_status_has_the_documented_fields_at_every_stage(cfg):
    for stage in ("repair", "signs", "mux"):
        assert common.write_run_status("merge", stage, episode="ep01") is True
        doc = _read(cfg, "merge")
        assert set(doc) == {"episode", "stage", "started_at", "updated_at"}
        assert (doc["episode"], doc["stage"]) == ("ep01", stage)
        assert "held" not in doc  # the REPAIR switch is not in 0.4.0


def test_idle_is_state_and_updated_at_only(cfg):
    for loop in ("gen", "merge"):
        assert common.write_run_idle(loop) is True
        doc = _read(cfg, loop)
        assert set(doc) == {"state", "updated_at"} and doc["state"] == "idle"


def test_each_loop_writes_only_its_own_file(cfg):
    common.write_run_status("gen", "mine", show="Frieren")
    assert sorted(p.name for p in cfg.iterdir()) == ["run-status-gen.json"]
    common.write_run_status("merge", "mux", episode="ep01")
    assert sorted(p.name for p in cfg.iterdir()) == ["run-status-gen.json", "run-status-merge.json"]
    before = (cfg / "run-status-gen.json").read_text()
    common.write_run_idle("merge")
    assert (cfg / "run-status-gen.json").read_text() == before  # the merge loop never touches the generate file


def test_status_and_heartbeat_stay_separate_files(cfg):
    common.heartbeat(last_sweep_end=123, roots_readable=True)
    common.write_run_status("gen", "mine", show="Frieren")
    assert "stage" not in json.loads((cfg / "heartbeat.json").read_text())
    assert "last_sweep_end" not in _read(cfg, "gen")


def test_a_stage_from_the_other_loop_is_refused_and_writes_nothing(cfg, capsys):
    assert common.write_run_status("gen", "mux", show="x") is False
    assert common.write_run_status("merge", "mine", episode="x") is False
    assert common.write_run_status("nope", "mine") is False
    assert list(cfg.iterdir()) == []
    assert "run status write failed" in capsys.readouterr().err


def test_a_write_failure_never_raises_and_is_reported(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(common, "HEARTBEAT_PATH", str(tmp_path / "no-such-dir" / "heartbeat.json"))
    assert common.write_run_status("gen", "mine", show="Frieren") is False
    assert common.write_run_idle("merge") is False
    assert common.run_status_main(["gen", "idle"]) is False
    err = capsys.readouterr().err
    assert err.count("run status write failed") == 3 and "continuing" in err


def test_a_failed_write_leaves_the_previous_document_and_no_temp_file(cfg, monkeypatch):
    common.write_run_status("gen", "mine", show="Frieren")
    before = (cfg / "run-status-gen.json").read_text()

    def boom(src, dst):
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", boom)
    assert common.write_run_status("gen", "verify", show="Frieren") is False
    monkeypatch.undo()
    assert (cfg / "run-status-gen.json").read_text() == before
    assert [p.name for p in cfg.iterdir()] == ["run-status-gen.json"]


def test_the_write_is_a_temp_file_in_the_same_directory_then_os_replace(cfg, monkeypatch):
    calls = []
    real = os.replace

    def spy(src, dst):
        calls.append((os.path.dirname(src), os.path.dirname(dst), json.loads(open(src).read())))
        return real(src, dst)

    monkeypatch.setattr(os, "replace", spy)
    common.write_run_status("merge", "repair", episode="ep01")
    assert len(calls) == 1
    src_dir, dst_dir, doc_at_replace = calls[0]
    assert src_dir == dst_dir == str(cfg)  # same directory, so the rename is atomic
    assert doc_at_replace["stage"] == "repair"  # the temp file was complete before it became visible


def test_the_file_is_world_readable_for_the_review_container(cfg):
    common.write_run_status("gen", "mine", show="Frieren")
    assert stat.S_IMODE(os.stat(cfg / "run-status-gen.json").st_mode) == 0o644


def test_no_partial_file_is_ever_visible_to_a_reader(cfg):
    """A reader hammering the file while a writer rewrites it must always parse a complete document of one write."""
    path = cfg / "run-status-gen.json"
    common.write_run_status("gen", "mine", show="x" * 200_000, episode="e0")
    stop = threading.Event()
    seen, bad = set(), []

    def reader():
        while not stop.is_set():
            try:
                doc = json.loads(path.read_text())
            except ValueError as exc:  # JSONDecodeError: a torn read
                bad.append(exc)
                return
            seen.add(doc["episode"])
            assert doc["show"] == "x" * 200_000  # one write's fields, never a mix

    t = threading.Thread(target=reader)
    t.start()
    for i in range(150):
        common.write_run_status("gen", "generate", show="x" * 200_000, episode=f"e{i}")
    stop.set()
    t.join(10)
    assert bad == []
    assert len(seen) > 1  # the reader really did overlap the writes


def test_run_status_main_is_the_shell_entry_point(cfg):
    assert common.run_status_main(["gen", "generate", "Frieren", "S01E01", "1700000000"]) is True
    assert _read(cfg, "gen")["sweep_started_at"] == 1700000000
    assert common.run_status_main(["merge", "mux", "", "ep01", ""]) is True
    assert _read(cfg, "merge")["episode"] == "ep01"
    assert common.run_status_main(["gen", "mine", "Frieren"]) is True  # short argv: the rest is empty
    assert _read(cfg, "gen")["episode"] is None and _read(cfg, "gen")["sweep_started_at"] is None
    assert common.run_status_main(["gen", "idle"]) is True
    assert _read(cfg, "gen")["state"] == "idle"


def test_read_run_status_is_none_for_missing_garbled_and_non_object_files(cfg):
    assert common.read_run_status("gen") is None
    (cfg / "run-status-gen.json").write_text("{not json")
    assert common.read_run_status("gen") is None
    (cfg / "run-status-gen.json").write_text("[1, 2]")
    assert common.read_run_status("gen") is None


# --- generate.py: the status line per episode ---------------------------------------------------------------------------


def _generate(monkeypatch):
    if "faster_whisper" not in sys.modules:
        fake = types.ModuleType("faster_whisper")
        fake.WhisperModel = lambda *a, **k: object()
        sys.modules["faster_whisper"] = fake
    import generate

    return generate


def _drive_generate(generate, monkeypatch, tmp_path, cfg, env, extra_args=()):
    root = tmp_path / "Frieren"
    root.mkdir()
    for n in (1, 2):
        (root / f"Frieren - S01E0{n}.mkv").write_text("x")
    seen = []

    def process(video):
        path = cfg / "run-status-gen.json"
        seen.append(json.loads(path.read_text()) if path.exists() else None)
        return "ok"

    monkeypatch.setattr(sys, "argv", ["generate.py", "--root", str(root), *extra_args])
    monkeypatch.setattr(generate, "load_glossary", lambda: None)
    monkeypatch.setattr(generate, "build_lastrun", lambda *a, **k: {})
    monkeypatch.setattr(generate, "process", process)
    monkeypatch.setattr(generate, "partition_todo", lambda todo: (todo, []))
    monkeypatch.setattr(generate, "_staleness_census", lambda files: {"transcribe_stale": 0, "text_stale": 0})
    monkeypatch.setattr(generate, "WhisperModel", lambda *a, **k: object(), raising=False)
    monkeypatch.setattr(generate, "GLOSS_DIR", str(tmp_path / "gloss"))
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    generate.main()
    return seen


def test_generate_writes_the_show_and_each_episode_before_it_starts(monkeypatch, tmp_path, cfg):
    generate = _generate(monkeypatch)
    seen = _drive_generate(generate, monkeypatch, tmp_path, cfg, {"SHOW_NAME": "Frieren"}, ["--sweep-started-at", "1700000000"])
    assert [(d["show"], d["episode"], d["stage"], d["sweep_started_at"]) for d in seen] == [
        ("Frieren", "Frieren - S01E01", "generate", 1700000000),
        ("Frieren", "Frieren - S01E02", "generate", 1700000000),
    ]


def test_a_hand_run_generate_leaves_the_status_file_alone(monkeypatch, tmp_path, cfg):
    generate = _generate(monkeypatch)
    seen = _drive_generate(generate, monkeypatch, tmp_path, cfg, {"SHOW_NAME": "Frieren"})
    assert seen == [None, None]
    assert not (cfg / "run-status-gen.json").exists()


# --- merge_pass.sh: repair, signs, mux, idle ----------------------------------------------------------------------------

_MERGE_STUB = """\
import json, os, sys
sys.path.insert(0, {repo!r})
import common
name = {name!r}
arg = sys.argv[-1]
for suffix in (".dubtitles.conf.json", ".eng.dubtitles.srt", ".mkv"):
    if arg.endswith(suffix):
        stem = arg[: -len(suffix)]
        break
else:
    sys.exit(0)  # mux.py --prune-backups: not a stage
status = os.path.join(os.path.dirname(os.environ["HEARTBEAT_PATH"]), "run-status-merge.json")
with open(os.environ["CALLLOG"], "a") as f:
    f.write(name + " " + (open(status).read() if os.path.exists(status) else "null") + "\\n")
common.write_stage(stem, name, "ok")
if name == "signs":
    open(stem + ".eng.dubtitles.ass", "w").close()
    os.remove(stem + ".eng.dubtitles.srt")
"""


def _merge_env(tmp_path, cfg, root, **extra):
    app = tmp_path / "app"
    app.mkdir()
    for name, script in (("repair", "repair.py"), ("signs", "dub_signs_merge.py"), ("mux", "mux.py")):
        (app / script).write_text(_MERGE_STUB.format(repo=REPO, name=name))
    (app / "shell").mkdir()
    (app / "shell" / "lib.sh").write_text(open(os.path.join(REPO, "shell", "lib.sh")).read())
    bindir = tmp_path / "fakebin"
    bindir.mkdir()
    for n in ("mkvmerge", "ffmpeg"):
        (bindir / n).write_text("#!/bin/sh\nexit 0\n")
        (bindir / n).chmod(0o755)
    env = {k: v for k, v in os.environ.items() if k not in ("LIBRARY_SWEEP", "OUTPUT_MODE")}
    env.update(
        PATH=str(bindir) + os.pathsep + env["PATH"],
        MERGE_ROOTS=str(root),
        APP_DIR=str(app),
        PYTHONPATH=REPO,
        CONFIG_DIR=str(cfg),
        HEARTBEAT_PATH=str(cfg / "heartbeat.json"),
        CALLLOG=str(tmp_path / "calls.log"),
    )
    env.update(extra)
    return env


def _merge_library(tmp_path):
    import common

    root = tmp_path / "library"
    (root / "Show").mkdir(parents=True)
    (root / "Show" / "ep01.mkv").write_text("")
    (root / "Show" / "ep01.eng.dubtitles.srt").write_text("")
    common.write_pending(str(root / "Show" / "ep01"), str(root / "Show" / "ep01.mkv"))
    return root


def test_merge_pass_writes_each_stage_for_its_episode_and_idle_at_the_end(tmp_path, cfg):
    root = _merge_library(tmp_path)
    env = _merge_env(tmp_path, cfg, root)
    res = subprocess.run(
        ["/bin/sh", os.path.join(REPO, "merge_pass.sh")], env=env, cwd=str(root), capture_output=True, text=True, timeout=60
    )
    assert res.returncode == 0, res.stdout + res.stderr
    seen = [
        (line.split(" ", 1)[0], json.loads(line.split(" ", 1)[1])) for line in (tmp_path / "calls.log").read_text().splitlines()
    ]
    assert [(n, d["stage"], d["episode"]) for n, d in seen] == [
        ("repair", "repair", "ep01"),
        ("signs", "signs", "ep01"),
        ("mux", "mux", "ep01"),
    ]
    assert all(set(d) == {"episode", "stage", "started_at", "updated_at"} for _, d in seen)
    assert _read(cfg, "merge")["state"] == "idle"  # between passes
    assert not (cfg / "run-status-gen.json").exists()  # the merge loop never writes the generate file


def test_merge_pass_with_nothing_to_merge_still_ends_idle(tmp_path, cfg):
    root = tmp_path / "library"
    root.mkdir()
    env = _merge_env(tmp_path, cfg, root, LIBRARY_SWEEP="false", REQUESTS_DIR=str(tmp_path / "no-requests"))
    res = subprocess.run(
        ["/bin/sh", os.path.join(REPO, "merge_pass.sh")], env=env, cwd=str(root), capture_output=True, text=True, timeout=60
    )
    assert res.returncode == 0, res.stdout + res.stderr
    assert "nothing to merge" in res.stdout
    assert _read(cfg, "merge")["state"] == "idle"


def test_merge_pass_runs_on_when_the_status_cannot_be_written(tmp_path, cfg):
    root = _merge_library(tmp_path)
    env = _merge_env(tmp_path, cfg, root, HEARTBEAT_PATH=str(tmp_path / "gone" / "heartbeat.json"))
    res = subprocess.run(
        ["/bin/sh", os.path.join(REPO, "merge_pass.sh")], env=env, cwd=str(root), capture_output=True, text=True, timeout=60
    )
    assert res.returncode == 0, res.stdout + res.stderr
    assert "MERGE PASS COMPLETE" in res.stdout
    assert "run status write failed" in res.stderr


# --- GET /api/runs/current -----------------------------------------------------------------------------------------------


@pytest.fixture
def api(tmp_path, monkeypatch, cfg):
    monkeypatch.delenv("REVIEW_TOKEN", raising=False)
    monkeypatch.delenv("REVIEW_AUTH", raising=False)
    monkeypatch.setattr(review_server, "TOKEN_DIR", str(tmp_path / "tok"))
    monkeypatch.setattr(review_server, "_GENERATED", None)
    tok = review_server.resolve_token(str(tmp_path / "tok"))
    return lambda token=tok: review_server.route("GET", "/api/runs/current", {}, token)


def _put(cfg, loop, doc):
    (cfg / f"run-status-{loop}.json").write_text(json.dumps(doc))


def test_the_route_needs_a_login(api):
    assert api(None)[0] == 401
    assert api("wrong")[0] == 401
    assert api()[0] == 200


def test_the_route_is_a_user_route_not_an_open_or_admin_one():
    import review_auth

    assert review_auth.ROUTE_ROLES[("GET", "/api/runs/current")] == "user"
    assert ("GET", "/api/runs/current") not in review_server.OPEN_ROUTES


def test_missing_files_read_as_unknown_for_both_loops(api):
    status, payload = api()
    assert status == 200
    assert payload == {"generate": {"state": "unknown"}, "merge": {"state": "unknown"}}


def test_garbled_or_incomplete_files_read_as_unknown(api, cfg):
    (cfg / "run-status-gen.json").write_text("{torn")
    _put(cfg, "merge", {"stage": "mux"})  # no updated_at
    assert api()[1] == {"generate": {"state": "unknown"}, "merge": {"state": "unknown"}}
    _put(cfg, "merge", {"stage": "mux", "updated_at": "yesterday"})
    assert api()[1]["merge"] == {"state": "unknown"}
    _put(cfg, "merge", {"updated_at": time.time()})  # not idle, no stage
    assert api()[1]["merge"] == {"state": "unknown"}


def test_running_rows_carry_their_fields(api, cfg):
    now = time.time()
    common.write_run_status("gen", "generate", show="Frieren", episode="S01E03", sweep_started_at=int(now) - 60)
    common.write_run_status("merge", "mux", episode="ep01")
    payload = api()[1]
    gen = payload["generate"]
    assert (gen["state"], gen["show"], gen["episode"], gen["stage"]) == ("running", "Frieren", "S01E03", "generate")
    assert gen["sweep_started_at"] == int(now) - 60 and "stale" not in gen
    merge = payload["merge"]
    assert (merge["state"], merge["episode"], merge["stage"]) == ("running", "ep01", "mux") and "stale" not in merge
    assert "show" not in merge


def test_a_row_is_stale_after_45_minutes_and_not_before(api, cfg):
    now = time.time()
    _put(
        cfg,
        "gen",
        {
            "show": "A",
            "episode": None,
            "stage": "mine",
            "started_at": now - 2699,
            "updated_at": now - 2699,
            "sweep_started_at": 1,
        },
    )
    _put(cfg, "merge", {"episode": "ep", "stage": "repair", "started_at": now - 2701, "updated_at": now - 2701})
    payload = api()[1]
    assert "stale" not in payload["generate"]
    assert payload["merge"]["stale"] is True and payload["merge"]["updated_at"] == now - 2701


def test_idle_rows_are_never_stale_however_old(api, cfg):
    _put(cfg, "gen", {"state": "idle", "updated_at": time.time() - 6 * 3600})
    common.write_run_idle("merge")
    payload = api()[1]
    assert payload["generate"] == {"state": "idle", "updated_at": payload["generate"]["updated_at"]}
    assert "stale" not in payload["generate"] and payload["merge"]["state"] == "idle"


def test_the_response_has_no_filesystem_path_and_no_foreign_keys(api, cfg, tmp_path):
    now = time.time()
    _put(
        cfg,
        "gen",
        {
            "show": "Frieren",
            "episode": "S01E03",
            "stage": "generate",
            "updated_at": now,
            "started_at": now,
            "path": str(tmp_path / "Frieren"),  # a key the route does not know is dropped
            "log": ["x"],
        },
    )
    body = json.dumps(api()[1])
    assert str(tmp_path) not in body and "path" not in body and "log" not in body
    assert "/" not in body


def test_the_stale_threshold_is_one_named_constant_of_45_minutes(api, cfg):
    assert review_server.RUN_STATUS_STALE_S == 45 * 60
    now = time.time()
    # 20 minutes without a write, as in the middle of an ACQUIRE: running, not stale
    _put(cfg, "gen", {"show": "A", "episode": None, "stage": "acquire", "started_at": now - 1200, "updated_at": now - 1200})
    assert "stale" not in api()[1]["generate"]


def test_merge_pass_clears_a_row_left_by_a_restart_before_any_work(tmp_path, cfg):
    # a soft stop or a restart mid-mux left the row; the pass then stops on a configuration error before any stage runs,
    # so only the write at the start of the pass can have cleared it
    old = int(time.time()) - 7200
    (cfg / "run-status-merge.json").write_text(
        json.dumps({"episode": "ep01", "stage": "mux", "started_at": old, "updated_at": old})
    )
    root = _merge_library(tmp_path)
    env = _merge_env(tmp_path, cfg, root, OUTPUT_MODE="nonsense")
    res = subprocess.run(
        ["/bin/sh", os.path.join(REPO, "merge_pass.sh")], env=env, cwd=str(root), capture_output=True, text=True, timeout=60
    )
    assert res.returncode == 1 and "FATAL" in res.stdout, res.stdout + res.stderr
    assert not (tmp_path / "calls.log").exists()  # no stage ran
    row = _read(cfg, "merge")
    assert row["state"] == "idle" and set(row) == {"state", "updated_at"} and row["updated_at"] > old
