"""Shutdown of the review server on SIGTERM (#311).

The server is startable from the shipped compose file (``container_run.sh`` as PID 1 with
the review server as a child of its restart loop). On SIGTERM it must stop accepting,
let a mutating request already in its handler finish its files, and exit cleanly in a
few seconds -- without a stalled or long-lived GET connection holding the process open.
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


def _wait_file(path, timeout=5):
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
    """Started the way compose starts it (a separate Python server process), SIGTERM
    ends it with exit status 0 within the 10 s budget."""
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


def test_container_run_waits_for_the_review_servers_graceful_exit(tmp_path):
    """PID 1 stops the review server on SIGTERM and waits for its in-flight drain before
    exiting, rather than exiting first and cutting the drain off."""
    done = tmp_path / "review.done"
    app = _container_app(
        tmp_path,
        f"""import os, signal, sys, time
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
        # Wait for the server child to be up before stopping the container.
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            out_pids = subprocess.run(["pgrep", "-P", str(proc.pid)], capture_output=True, text=True).stdout.split()
            if len(out_pids) >= 3:
                break
            time.sleep(0.05)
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
