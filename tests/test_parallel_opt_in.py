"""Parallel pytest is opt-in by installation: CI installs pytest alone, so `-n` must never live in addopts."""

import importlib.util
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent

# By path: tests/conftest.py takes the bare name ``conftest``, and these tests are about the root one.
_SPEC = importlib.util.spec_from_file_location("root_conftest", ROOT / "conftest.py")
conftest = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(conftest)


def test_the_dev_extra_asks_for_xdist_and_addopts_stays_serial():
    pyproject = (ROOT / "pyproject.toml").read_text()
    dev_line = next(line for line in pyproject.splitlines() if line.startswith("dev = ["))
    assert "pytest-xdist" in dev_line
    addopts = next(line for line in pyproject.splitlines() if line.startswith("addopts = "))
    assert "-n" not in addopts


def _run_probe(tmp_path, *extra_args, expect_worker):
    probe = tmp_path / "test_probe_parallel.py"
    probe.write_text(
        "import os\n\n"
        "def test_worker_presence():\n"
        "    is_worker = os.environ.get('PYTEST_XDIST_WORKER') is not None\n"
        "    assert is_worker is (os.environ['PROBE_EXPECT_WORKER'] == 'yes')\n"
    )
    env = os.environ.copy()
    for key in ("PYTEST_XDIST_WORKER", "PYTEST_XDIST_TESTRUNUID", "PYTEST_XDIST_WORKER_COUNT"):
        env.pop(key, None)
    env["PROBE_EXPECT_WORKER"] = "yes" if expect_worker else "no"
    env["PYTEST_XDIST_AUTO_NUM_WORKERS"] = "1"
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "-p", "conftest", "-q", "-o", "addopts=", *extra_args, str(probe)],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_installed_xdist_parallelises_unless_disabled(tmp_path):
    has_xdist = importlib.util.find_spec("xdist") is not None
    _run_probe(tmp_path, expect_worker=has_xdist)
    _run_probe(tmp_path, "-p", "no:xdist", expect_worker=False)
    if has_xdist:
        _run_probe(tmp_path, "-n", "0", expect_worker=False)
        _run_probe(tmp_path, "-n", "1", expect_worker=True)


def _workers_chosen(monkeypatch, *, env=None, detected=16, explicit=None):
    """Run conftest's hook against a stand-in config: a real uncapped run would start one worker per core."""
    if env is None:
        monkeypatch.delenv("PYTEST_XDIST_AUTO_NUM_WORKERS", raising=False)
    else:
        monkeypatch.setenv("PYTEST_XDIST_AUTO_NUM_WORKERS", env)
    config = SimpleNamespace(
        option=SimpleNamespace(numprocesses=explicit, dist="no", tx=[]),
        pluginmanager=SimpleNamespace(hasplugin=lambda name: True),
        hook=SimpleNamespace(pytest_xdist_auto_num_workers=lambda config: detected),
    )
    conftest.pytest_cmdline_main(config)
    return config.option.numprocesses


def test_without_an_override_the_worker_count_is_capped(monkeypatch):
    assert _workers_chosen(monkeypatch, detected=16) == conftest.MAX_DEFAULT_WORKERS
    assert conftest.MAX_DEFAULT_WORKERS <= 8
    assert _workers_chosen(monkeypatch, detected=2) == 2


def test_an_override_beats_the_cap(monkeypatch):
    assert _workers_chosen(monkeypatch, env="12", detected=12) == 12
    assert _workers_chosen(monkeypatch, explicit=12) == 12
