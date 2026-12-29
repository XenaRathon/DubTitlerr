"""Put the repo root and tools/ on sys.path so tests can `import reflow`, `import
ordering`, `import sns_extract`, etc. regardless of pytest's import mode / invocation
directory."""

import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "tools"))


import pytest  # noqa: E402

# One worker per core ran the machine out of memory when several checkouts tested at once.
MAX_DEFAULT_WORKERS = 8
# pytest-xdist's own override, not a pipeline setting: named here so tests/test_settings_registry_scan.py does not list it.
XDIST_WORKERS_ENV = "PYTEST_XDIST_AUTO_NUM_WORKERS"


@pytest.hookimpl(tryfirst=True)
def pytest_cmdline_main(config):
    """Run across pytest-xdist workers whenever it is installed, unless the caller chose -n. The default is capped at
    MAX_DEFAULT_WORKERS; -n and PYTEST_XDIST_AUTO_NUM_WORKERS are not capped."""
    if hasattr(config, "workerinput"):
        return
    pm = config.pluginmanager
    if not (pm.hasplugin("xdist") or pm.hasplugin("xdist.plugin")):
        return
    if getattr(config.option, "numprocesses", None) is not None:
        return
    workers = config.hook.pytest_xdist_auto_num_workers(config=config)
    if not os.environ.get(XDIST_WORKERS_ENV):
        workers = min(workers, MAX_DEFAULT_WORKERS)
    config.option.numprocesses = workers
    if workers:
        if config.option.dist == "no":
            config.option.dist = "load"
        config.option.tx = ["popen"] * workers


@pytest.fixture(autouse=True)
def _fresh_word_list_cache(monkeypatch):
    """The common-word guard is on by default, so many tests reach glossary.ordinary_words(), which caches the list and whether
    the configured file was readable. Start every test with that cache empty so one test's status never leaks into the next."""
    import glossary

    monkeypatch.setattr(glossary, "_ORDINARY", None)
    monkeypatch.setattr(glossary, "_ORDINARY_STATUS", None)


@pytest.fixture(autouse=True)
def _isolated_wiki_cache(monkeypatch, tmp_path):
    """glossary_verify keeps its adjudication journal and wiki title cache under CACHE_DIR; no test may touch a real one."""
    import glossary_verify

    monkeypatch.setattr(glossary_verify, "CACHE_DIR", str(tmp_path / "wiki_cache"))


@pytest.fixture(autouse=True)
def _accounts_are_installed_by_default(request, monkeypatch, tmp_path_factory):
    """Suites that predate accounts assert 401 for a missing token, which is the behaviour of an instance that has accounts.
    First run (409 setup required) is exercised only by files marked real_accounts, which get the real functions."""
    if request.node.get_closest_marker("real_accounts"):
        return
    import review_auth

    monkeypatch.setattr(review_auth, "setup_required", lambda: False)
    monkeypatch.setenv("CONFIG_DIR", str(tmp_path_factory.mktemp("auth_config")))  # even when the shell or CI already set one


@pytest.fixture(autouse=True)
def _suites_that_predate_output_mode_run_in_mux_mode(monkeypatch):
    """OUTPUT_MODE defaults to sidecar, and a stamp with no "mode" reads as mux, so under the default a stamp built by hand in
    a suite written before OUTPUT_MODE existed is not done. Those suites mean the embedded-track flow: start every test in mux
    mode. tests/test_sidecar_output.py (and any test of the default itself) sets or removes OUTPUT_MODE as it needs."""
    monkeypatch.setenv("OUTPUT_MODE", "mux")


@pytest.fixture(autouse=True)
def _ample_free_space_for_mux(monkeypatch):
    """mux's two free-space seams (_fs_space at mux.py:253 and _free_bytes at mux.py:852) read the host disk; stub the
    seams themselves, never the shared stdlib os.statvfs. The floor's own tests override these functions explicitly."""
    import mux

    ample = 4_000_000_000_000  # ~4 TB, 100% of the faked filesystem
    monkeypatch.setattr(mux, "_fs_space", lambda path: (ample, ample))
    monkeypatch.setattr(mux, "_free_bytes", lambda path: ample)


def pytest_addoption(parser):
    parser.addoption(
        "--run-gcp-stt",
        action="store_true",
        default=False,
        help="run the paid live Google Cloud Speech-to-Text test (marker gcp_live)",
    )


def pytest_collection_modifyitems(config, items):
    if config.getoption("--run-gcp-stt"):
        return
    skip = pytest.mark.skip(reason="needs --run-gcp-stt (paid live Google Cloud Speech-to-Text call)")
    for item in items:
        if "gcp_live" in item.keywords:
            item.add_marker(skip)
