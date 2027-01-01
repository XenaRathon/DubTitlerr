"""#146: the one-time feedback card on the review page.

The builder records the minor version that last delivered an episode, the review server records what the operator answered,
and the card shows while the first is the running version and the second does not cover it. Two files in CONFIG_DIR, one per
writing process. The app never talks to GitHub: the card is a link the operator opens and files under their own account."""

import json
import os
import re
import urllib.parse
from pathlib import Path

import common
import settings_registry
import settings_store

APP_DIR = Path(__file__).resolve().parent
ISSUE_URL = "https://github.com/XenaRathon/DubTitlerr/issues/new"
FIRST_MINOR = (0, 6)
PROCESSED_FILE = "feedback_processed.json"  # written by the builder
ANSWER_FILE = "feedback_prompt.json"  # written by the review server
ACTIONS = ("later", "never")


def app_version() -> str | None:
    """The release this code is, from pyproject.toml; None (logged) when it cannot be read.

    Read with a pattern, not tomllib: the image runs Python 3.10."""
    try:
        found = re.search(r'(?m)^version = "(\d+\.\d+\.\d+)', (APP_DIR / "pyproject.toml").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        found = None
    if found is None:
        common.log("feedback prompt: version unreadable from pyproject.toml; the card stays hidden")
        return None
    return found[1]


def _minor(version: str) -> tuple:
    major, minor = version.split(".")[:2]
    return int(major), int(minor)


def _minor_text(version: str) -> str:
    major, minor = _minor(version)
    return f"{major}.{minor}"


def _path(name: str) -> str:
    return os.path.join(settings_store.config_dir(), name)


def _read(name: str) -> dict:
    """{} when the file does not exist. Raises OSError or ValueError when it cannot be trusted."""
    try:
        with open(_path(name), encoding="utf-8") as f:
            doc = json.load(f)
    except FileNotFoundError:
        return {}
    if not isinstance(doc, dict):
        raise ValueError(f"{name} is not an object")
    return doc


def _write(name: str, doc: dict) -> bool:
    try:
        common.write_json_atomic(_path(name), doc, mode=0o644)
        return True
    except OSError as e:
        common.log(f"feedback prompt: cannot write {name} ({e.__class__.__name__})")
        return False


def note_processed() -> None:
    """Called after a delivery. Never raises: a feedback card must not be able to fail an episode."""
    version = app_version()
    if version is None:
        return
    doc = {"minor": _minor_text(version)}
    try:
        if _read(PROCESSED_FILE) == doc:
            return
    except (OSError, ValueError):
        pass  # a damaged record is replaced
    _write(PROCESSED_FILE, doc)


def _enabled() -> bool:
    value, ok = settings_registry.from_env("FEEDBACK_PROMPT", os.environ.get("FEEDBACK_PROMPT"))
    if not ok:
        common.log("feedback prompt: FEEDBACK_PROMPT is not true or false; using the default (on)")
    return value is not False


def card() -> dict:
    """{"show": bool}, plus "version" and "url" whenever the version is known."""
    version = app_version()
    if version is None:
        return {"show": False}
    query = urllib.parse.urlencode({"template": "feedback.yml", "version": version})
    out = {"show": False, "version": version, "url": f"{ISSUE_URL}?{query}"}
    minor = _minor_text(version)
    if _minor(version) < FIRST_MINOR or not _enabled():
        return out
    try:
        processed, answer = _read(PROCESSED_FILE), _read(ANSWER_FILE)
    except (OSError, ValueError) as e:
        common.log(f"feedback prompt: state unreadable ({e.__class__.__name__}); the card stays hidden")
        return out
    out["show"] = processed.get("minor") == minor and not answer.get("never") and answer.get("later") != minor
    return out


def dismiss(action: str) -> bool:
    """Record "later" (ask again next minor) or "never". False when it could not be stored."""
    version = app_version()
    if version is None:
        return False
    try:
        answer = _read(ANSWER_FILE)
    except (OSError, ValueError):
        answer = {}
    if action == "never":
        answer["never"] = True
    else:
        answer["later"] = _minor_text(version)
    return _write(ANSWER_FILE, answer)


def handle(method: str, body: dict) -> tuple:
    """GET and POST /api/feedback; the role check has already run."""
    if method == "GET":
        return 200, card()
    action = body.get("action")
    if action not in ACTIONS:
        return 400, {"error": "action must be later or never"}
    return (200, {"ok": True}) if dismiss(action) else (503, {"error": "the config volume is not writable"})
