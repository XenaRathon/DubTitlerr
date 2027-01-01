"""Shutdown of the review server on SIGTERM (#311).

The shipped compose container runs ``container_run.sh`` as PID 1 with the review server as
a child of its restart loop. A review-only container can also run it directly with
``--entrypoint python3 /app/review_server.py``, which makes Python PID 1 -- and the kernel
discards a SIGTERM that a PID-1 process has no handler for. In both shapes it must stop
accepting, let a mutating request already in its handler finish its files, and exit
cleanly in a few seconds -- without a stalled or long-lived GET connection holding the
process open.
"""

import http.client
import json
import os
import signal
import socket
import subprocess
import sys
import threading
import time

import pytest

import review_server

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def _server_env(tmp_path):
    media = tmp_path / "media"
    media.mkdir(exist_ok=True)
    cfg = tmp_path / "cfg"
    cfg.mkdir(exist_ok=True)
    env = dict(os.environ)
    env.update(
        PYTHONPATH=REPO,
        CONFIG_DIR=str(cfg),
        DECISIONS_DIR=str(cfg / "decisions"),
        ANIME_ROOT=str(media),
        MERGE_ROOTS=str(media),
        REVIEW_BIND="127.0.0.1",
        REVIEW_TOKEN="sigterm-test-token",
        REVIEW_AUTH="off",
        SECRET_KEY="test-secret",
    )
    return env


def _wait_listening(port, proc, timeout=10):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            out = proc.stdout.read() if proc.stdout else ""
            raise AssertionError(f"server exited before listening (rc={proc.returncode}): {out}")
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                return
        except OSError:
            time.sleep(0.05)
    raise AssertionError(f"server did not listen on {port} within {timeout}s")


def _wait_file(path, timeout=15):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if path.exists():
            return True
        time.sleep(0.02)
    return False


def _start_script(tmp_path, port, script):
    env = _server_env(tmp_path)
    env["PORT"] = str(port)
    return subprocess.Popen(
        [sys.executable, "-c", script],
        cwd=REPO,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )


def _reap(proc):
    if proc.poll() is None:
        proc.kill()
        proc.communicate(timeout=5)


def test_idle_review_server_exits_cleanly_on_sigterm(tmp_path):
    """A directly started Python server process (the shape inside the shipped compose
    container, and the PID-1 entrypoint of a review-only container) ends with exit
    status 0 within the 10 s budget on SIGTERM."""
    port = _free_port()
    proc = _start_script(tmp_path, port, "import review_server; review_server.serve(port=int(__import__('os').environ['PORT']))")
    try:
        _wait_listening(port, proc)
        started = time.monotonic()
        proc.send_signal(signal.SIGTERM)
        out, _ = proc.communicate(timeout=10)
        assert time.monotonic() - started < 10
        assert proc.returncode == 0, f"server did not exit cleanly: rc={proc.returncode}\n{out}"
    finally:
        _reap(proc)


def test_a_write_in_flight_at_sigterm_finishes_its_files(tmp_path):
    """A mutating request already in its handler completes when SIGTERM arrives; a
    graceful stop waits for it instead of killing the process mid-write."""
    port = _free_port()
    started_marker = tmp_path / "write.started"
    done_marker = tmp_path / "write.done"
    script = f"""
import os, time
import review_server

_started = {str(started_marker)!r}
_done = {str(done_marker)!r}

def _slow_batch(stem, verdicts):
    open(_started, "w").write("started")
    time.sleep(0.8)
    open(_done, "w").write("done")
    return {{"saved": True, "show": "x", "queue_cleared": True}}

review_server.handle_decide_batch = _slow_batch
review_server.serve(port=int(os.environ["PORT"]))
"""
    proc = _start_script(tmp_path, port, script)
    try:
        _wait_listening(port, proc)

        def _post():
            try:
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                body = json.dumps({"stem": "x", "decisions": [{"index": 0, "verdict": "reject"}]})
                conn.request(
                    "POST",
                    "/api/decide",
                    body=body,
                    headers={"Content-Type": "application/json", "X-Api-Key": "sigterm-test-token"},
                )
                conn.getresponse().read()
                conn.close()
            except Exception:
                pass

        thread = threading.Thread(target=_post, daemon=True)
        thread.start()
        assert _wait_file(started_marker), "write request never reached the handler"
        proc.send_signal(signal.SIGTERM)
        out, _ = proc.communicate(timeout=10)
        assert proc.returncode == 0, f"server did not exit cleanly: rc={proc.returncode}\n{out}"
        assert done_marker.exists(), "write request was cut off instead of completing"
    finally:
        _reap(proc)


def test_a_write_in_flight_at_sigterm_finishes_its_response(tmp_path):
    """The shutdown drain must cover the response send and its access log, not stop at
    end_write: finalizing the interpreter while a handler thread is printing to stdout
    aborts the process with status -6 under load."""
    port = _free_port()
    send_started = tmp_path / "send.started"
    send_done = tmp_path / "send.done"
    script = f"""
import os, time
import review_server

def _decide_batch(stem, verdicts):
    return {{"saved": True, "show": "x", "queue_cleared": True}}

_send_started = {str(send_started)!r}
_send_done = {str(send_done)!r}
_real_send = review_server.Handler._send

def _slow_send(self, status, payload, ctype="application/json", extra=None):
    with open(_send_started, "w") as f:
        f.write("sending")
    time.sleep(0.8)
    _real_send(self, status, payload, ctype=ctype, extra=extra)
    with open(_send_done, "w") as f:
        f.write("sent")

review_server.handle_decide_batch = _decide_batch
review_server.Handler._send = _slow_send
review_server.serve(port=int(os.environ["PORT"]))
"""
    proc = _start_script(tmp_path, port, script)
    statuses = []
    errors = []
    try:
        _wait_listening(port, proc)

        def _post():
            try:
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                body = json.dumps({"stem": "x", "decisions": [{"index": 0, "verdict": "reject"}]})
                conn.request(
                    "POST",
                    "/api/decide",
                    body=body,
                    headers={"Content-Type": "application/json", "X-Api-Key": "sigterm-test-token"},
                )
                response = conn.getresponse()
                statuses.append(response.status)
                response.read()
                conn.close()
            except Exception as exc:  # noqa: BLE001 - the main thread asserts this list is empty
                errors.append(exc)

        thread = threading.Thread(target=_post, daemon=True)
        thread.start()
        assert _wait_file(send_started), "write response never started"
        proc.send_signal(signal.SIGTERM)
        out, _ = proc.communicate(timeout=10)
        assert proc.returncode == 0, f"server did not exit cleanly: rc={proc.returncode}\n{out}"
        assert send_done.exists(), "shutdown did not wait for the in-flight response to finish"
        thread.join(timeout=5)
        assert not thread.is_alive(), "client request did not finish before the server exited"
        assert errors == [], f"client request failed: {errors!r}"
        assert statuses == [200]
    finally:
        _reap(proc)


def test_an_open_long_lived_connection_does_not_hold_the_exit(tmp_path):
    """A half-sent GET holds a handler thread on rfile.read until Handler.timeout (30s);
    SIGTERM must not wait for it."""
    port = _free_port()
    proc = _start_script(tmp_path, port, "import review_server; review_server.serve(port=int(__import__('os').environ['PORT']))")
    sock = None
    try:
        _wait_listening(port, proc)
        sock = socket.create_connection(("127.0.0.1", port), timeout=5)
        sock.sendall(b"GET /healthz HTTP/1.1\r\nHost: x\r\n")  # no blank line: handler blocks
        time.sleep(0.2)
        started = time.monotonic()
        proc.send_signal(signal.SIGTERM)
        out, _ = proc.communicate(timeout=10)
        assert time.monotonic() - started < 10
        assert proc.returncode == 0, f"server did not exit cleanly: rc={proc.returncode}\n{out}"
    finally:
        if sock is not None:
            sock.close()
        _reap(proc)


def _container_app(tmp_path, review_script):
    app = tmp_path / "app"
    (app / "shell").mkdir(parents=True)
    (app / "container_run.sh").write_text(open(os.path.join(REPO, "container_run.sh")).read())
    (app / "shell" / "lib.sh").write_text(open(os.path.join(REPO, "shell", "lib.sh")).read())
    (app / "merge_pass.sh").write_text("#!/bin/sh\nexit 0\n")
    (app / "gen_loop.sh").write_text('#!/bin/sh\nwhile :; do\n\tif [ -e "$STOP_FLAG" ]; then exit 0; fi\n\tsleep 0.1\ndone\n')
    (app / "review_server.py").write_text(review_script)
    return app


def _unshare_pid_available() -> bool:
    try:
        probe = subprocess.run(
            ["unshare", "--user", "--pid", "--fork", "--map-root-user", "true"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return probe.returncode == 0


def _direct_children(pid: int) -> list:
    try:
        with open(f"/proc/{pid}/task/{pid}/children", encoding="utf-8") as f:
            return [int(x) for x in f.read().split()]
    except OSError:
        return []


def test_review_server_as_pid_1_exits_on_sigterm(tmp_path):
    """python3 /app/review_server.py as PID 1: an unhandled SIGTERM is dropped by the
    kernel for PID 1, so serve() must install its handler before startup work."""
    if not _unshare_pid_available():
        pytest.skip("user/PID namespaces with unshare are unavailable here")
    port = _free_port()
    env = _server_env(tmp_path)
    env["PORT"] = str(port)
    marker = tmp_path / "startup"
    script = f"""
import os, time
import review_server

_marker = {str(marker)!r}
_orig = review_server.resolve_token

def _slow(*a, **k):
    open(_marker, "w").write("startup")
    time.sleep(2)
    return _orig(*a, **k)

review_server.resolve_token = _slow
review_server.serve(port=int(os.environ["PORT"]))
"""
    proc = subprocess.Popen(
        [
            "unshare",
            "--user",
            "--pid",
            "--fork",
            "--map-root-user",
            sys.executable,
            "-c",
            script,
        ],
        cwd=REPO,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    inner = None
    try:
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                raise AssertionError(f"PID 1 container exited early (rc={proc.returncode}): {proc.stdout.read()}")
            children = _direct_children(proc.pid)
            if children:
                inner = children[0]
                break
            time.sleep(0.05)
        assert inner is not None, "unshare never forked the PID-1 child"
        assert _wait_file(marker), "PID-1 server never reached startup"
        started = time.monotonic()
        os.kill(inner, signal.SIGTERM)
        try:
            out, _ = proc.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            raise AssertionError("PID-1 server did not exit within 10 s of SIGTERM") from None
        assert time.monotonic() - started < 10
        assert proc.returncode == 0, f"PID-1 server did not exit cleanly: rc={proc.returncode}\n{out}"
    finally:
        if inner is not None:
            try:
                os.kill(inner, signal.SIGKILL)
            except OSError:
                pass
        if proc.poll() is None:
            proc.kill()
            proc.communicate(timeout=5)


def test_serve_from_a_non_main_thread_restores_only_handlers_it_installed(monkeypatch, tmp_path):
    """signal.signal() fails off the main thread; recording the previous handler before the
    call made the finally-block restore raise ValueError on shutdown (reviewer S1)."""
    built = {}

    class _Fake:
        def __init__(self, addr, handler):
            built["srv"] = self

        def serve_forever(self):
            built["served"] = True

    monkeypatch.setenv("REVIEW_TOKEN", "t")
    monkeypatch.setenv("CONFIG_DIR", str(tmp_path))
    monkeypatch.setattr(review_server, "BoundedHTTPServer", _Fake)
    monkeypatch.setattr(review_server, "_warm_cache_forever", lambda *a, **k: None)
    errors = []

    def _run():
        try:
            review_server.serve(port=1)
        except BaseException as exc:  # noqa: BLE001 -- the test records what serve raised
            errors.append(exc)

    thread = threading.Thread(target=_run)
    thread.start()
    thread.join(timeout=10)
    assert not thread.is_alive()
    assert not errors, f"serve() raised off the main thread: {errors!r}"
    assert built.get("served") is True


def test_container_run_traps_before_launch_and_caps_the_wait_above_the_server_drain():
    """Reviewer S2: PID 1's safety cap must outlast SHUTDOWN_DRAIN_S plus the 0.5 s
    serve_forever poll and log if it expires; the subshell trap must already be installed
    before the server starts, so a TERM cannot orphan it."""
    src = open(os.path.join(REPO, "container_run.sh")).read()
    lines = [ln.strip() for ln in src.splitlines() if ln.strip() and not ln.strip().startswith("#")]
    launch = next(i for i, ln in enumerate(lines) if ln == "run_review_server &")
    loop = max(i for i in range(launch) if lines[i].startswith("while"))
    assert any(lines[i].startswith("trap ") for i in range(loop, launch)), "trap must be installed before launch"
    assert '[ "$_waited" -lt 75 ]' in src
    assert 75 * 0.2 > review_server.SHUTDOWN_DRAIN_S + 0.5
    assert "review server still alive after 15s" in src
    # The loop's own kill deadline: above the drain, the poll and the two 1 s thread joins around it.
    assert "kill_ticks=65" in src
    assert 65 * 0.2 > review_server.SHUTDOWN_DRAIN_S + 2.5


def test_container_run_waits_for_the_review_servers_graceful_exit(tmp_path):
    """PID 1 stops the review server on SIGTERM and waits for its in-flight drain before
    exiting, rather than exiting first and cutting the drain off."""
    done = tmp_path / "review.done"
    started = tmp_path / "review.started"
    app = _container_app(
        tmp_path,
        f"""import os, signal, sys, time
open({str(started)!r}, 'w').write('up')
def _stop(_s, _f):
    time.sleep(1.2)
    open({str(done)!r}, 'w').write('done')
    sys.exit(0)
signal.signal(signal.SIGTERM, _stop)
while True:
    time.sleep(1)
""",
    )
    env = _server_env(tmp_path)
    env.update(APP_DIR=str(app), STOP_FLAG=str(tmp_path / "stop.flag"), REVIEW_RESTART="1", MERGE_INTERVAL="1")
    proc = subprocess.Popen(
        ["sh", str(app / "container_run.sh")],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        start_new_session=True,
    )
    try:
        # Wait for the stub server to be running (and its trap installed) before stopping.
        assert _wait_file(started), "review stub never started"
        proc.send_signal(signal.SIGTERM)
        out, _ = proc.communicate(timeout=15)
        assert proc.returncode == 0, out
        assert done.exists(), "PID 1 exited before the review server finished its graceful stop"
    finally:
        if proc.poll() is None:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except OSError:
                pass
            proc.wait(timeout=5)
