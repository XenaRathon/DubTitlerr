"""compose.yaml values and plex_refresh.py defaults that operators rely on (audit items 23, 52)."""

import re
import runpy
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
COMPOSE = REPO / "compose.yaml"


def _uncommented_compose_lines():
    return [line for line in COMPOSE.read_text(encoding="utf-8").splitlines() if not line.lstrip().startswith("#")]


def test_compose_gives_the_service_a_stop_grace_period():
    """Restarting with Docker's 10 s default SIGKILLs an episode in flight and leaves .dubtitles.fail."""
    lines = _uncommented_compose_lines()
    assert any(re.fullmatch(r"    stop_grace_period:\s*15m\s*", line) for line in lines), (
        "dubtitlerr service must set stop_grace_period: 15m"
    )


def test_compose_plex_section_falls_back_to_the_documented_default():
    """${PLEX_SECTION:-} passes an empty string, so plex_refresh.py requests /sections//refresh."""
    lines = [line.strip() for line in _uncommented_compose_lines()]
    assert "PLEX_SECTION: ${PLEX_SECTION:-7}" in lines


class _Response:
    def read(self):
        return b""


def test_plex_refresh_treats_an_empty_section_as_the_default(monkeypatch):
    seen = []
    monkeypatch.setenv("PLEX_URL", "http://plex.test:32400")
    monkeypatch.setenv("PLEX_TOKEN", "test-token")
    monkeypatch.setenv("PLEX_SECTION", "")
    monkeypatch.delenv("PLEX_PATH", raising=False)
    monkeypatch.setattr(urllib.request, "urlopen", lambda url, timeout=None: seen.append(url) or _Response())
    runpy.run_path(str(REPO / "plex_refresh.py"), run_name="__main__")
    assert seen == ["http://plex.test:32400/library/sections/7/refresh?X-Plex-Token=test-token"]


def test_plex_refresh_treats_a_whitespace_only_section_as_the_default(monkeypatch):
    seen = []
    monkeypatch.setenv("PLEX_URL", "http://plex.test:32400")
    monkeypatch.setenv("PLEX_TOKEN", "test-token")
    monkeypatch.setenv("PLEX_SECTION", "   ")
    monkeypatch.delenv("PLEX_PATH", raising=False)
    monkeypatch.setattr(urllib.request, "urlopen", lambda url, timeout=None: seen.append(url) or _Response())
    runpy.run_path(str(REPO / "plex_refresh.py"), run_name="__main__")
    assert seen == ["http://plex.test:32400/library/sections/7/refresh?X-Plex-Token=test-token"]
