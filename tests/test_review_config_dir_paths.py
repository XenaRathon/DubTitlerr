"""#400: with only CONFIG_DIR set, the review server and the loops use the same requests folder and schedule file."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]

_PROBE = """
import json, os, review_requests as rr
os.makedirs(rr.REQUESTS_DIR, exist_ok=True)
with open(rr.SCHEDULE_FILE, "w", encoding="utf-8") as f:
    json.dump({"enabled": True, "open": "00:00", "close": "00:01", "tz": "UTC"}, f)
import datetime
noon = datetime.datetime(2026, 1, 1, 12, 0, tzinfo=datetime.timezone.utc)
print(json.dumps({"requests": rr.REQUESTS_DIR, "schedule": rr.SCHEDULE_FILE, "open_at_noon": rr.is_window_open(now=noon)}))
"""


def _env(config_dir, **extra):
    env = {k: v for k, v in os.environ.items() if k not in ("CONFIG_DIR", "REQUESTS_DIR", "SCHEDULE_FILE")}
    env.update(CONFIG_DIR=str(config_dir), PYTHONPATH=str(REPO), **extra)
    return env


def _shell_paths(env):
    """What gen_loop.sh resolves, by running its own assignment lines."""
    lines = [
        line
        for line in (REPO / "gen_loop.sh").read_text(encoding="utf-8").splitlines()
        if line.startswith(("CONFIG_DIR=", "REQUESTS_DIR=", "SCHEDULE_FILE="))
    ]
    script = "\n".join(lines) + '\nprintf "%s\\n%s\\n" "$REQUESTS_DIR" "$SCHEDULE_FILE"'
    out = subprocess.run(["bash", "-c", script], env=env, capture_output=True, text=True, check=True).stdout
    return out.splitlines()


@pytest.mark.parametrize("extra", [{}, {"REQUESTS_DIR": "", "SCHEDULE_FILE": ""}], ids=["unset", "empty"])
def test_the_server_and_the_loops_agree_when_only_config_dir_is_set(tmp_path, extra):
    env = _env(tmp_path, **extra)

    run = subprocess.run([sys.executable, "-c", _PROBE], env=env, capture_output=True, text=True, check=True)
    server = json.loads(run.stdout)

    assert [server["requests"], server["schedule"]] == _shell_paths(env)
    assert server["requests"] == str(tmp_path / "requests")
    assert server["open_at_noon"] is False, "is_window_open must read the schedule under CONFIG_DIR"


def test_an_empty_requests_dir_variable_does_not_reject_a_queued_path(tmp_path, monkeypatch):
    import review_requests

    monkeypatch.setenv("REQUESTS_DIR", "")
    monkeypatch.setattr(review_requests, "REQUESTS_DIR", str(tmp_path))

    review_requests._check_requests_dir_containment(str(tmp_path / "a.json"))
