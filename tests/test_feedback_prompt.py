"""#146: the one-time feedback card: who sees it, how it is dismissed, and what its link carries."""

import json
import urllib.parse
from pathlib import Path

import pytest

import common
import feedback_prompt as fp
import mux
import review_auth
import review_server as rs


@pytest.fixture
def config(tmp_path, monkeypatch):
    directory = tmp_path / "config"
    directory.mkdir()
    monkeypatch.setenv("CONFIG_DIR", str(directory))
    monkeypatch.delenv("FEEDBACK_PROMPT", raising=False)
    return directory


@pytest.fixture
def version(monkeypatch):
    def set_version(value):
        monkeypatch.setattr(fp, "app_version", lambda: value)

    set_version("0.6.0")
    return set_version


def test_the_running_version_is_the_one_in_pyproject():
    text = (Path(fp.__file__).parent / "pyproject.toml").read_text()
    assert f'version = "{fp.app_version()}"' in text


def test_an_install_with_nothing_processed_does_not_see_the_card(config, version):
    assert fp.card()["show"] is False


def test_the_card_shows_after_an_episode_is_processed(config, version):
    fp.note_processed()
    assert fp.card()["show"] is True


def test_an_episode_processed_by_an_earlier_minor_does_not_count(config, version):
    version("0.6.0")
    fp.note_processed()
    version("0.7.0")
    assert fp.card()["show"] is False


@pytest.mark.parametrize("running, shown", [("0.5.4", False), ("0.6.0", True), ("0.10.0", True), ("1.0.0", True)])
def test_the_card_starts_at_0_6_0(config, version, running, shown):
    version(running)
    fp.note_processed()
    assert fp.card()["show"] is shown


def test_an_unreadable_version_hides_the_card(config, version):
    fp.note_processed()
    version(None)
    assert fp.card()["show"] is False


@pytest.mark.parametrize("value, shown", [("false", False), ("0", False), ("true", True), ("", True)])
def test_the_setting_turns_the_prompt_off(config, version, monkeypatch, value, shown):
    fp.note_processed()
    monkeypatch.setenv("FEEDBACK_PROMPT", value)
    assert fp.card()["show"] is shown


def test_an_unrecognised_setting_value_says_the_prompt_stays_on(config, version, monkeypatch, capsys):
    fp.note_processed()
    monkeypatch.setenv("FEEDBACK_PROMPT", "nope")
    assert fp.card()["show"] is True
    assert "FEEDBACK_PROMPT" in capsys.readouterr().out


def test_not_now_hides_the_card_until_the_next_minor(config, version):
    fp.note_processed()
    assert fp.dismiss("later") is True
    assert fp.card()["show"] is False
    version("0.6.3")
    assert fp.card()["show"] is False
    version("0.7.0")
    fp.note_processed()
    assert fp.card()["show"] is True


def test_dont_ask_again_outlives_later_versions_and_a_later_not_now(config, version):
    fp.note_processed()
    fp.dismiss("never")
    fp.dismiss("later")
    version("0.9.0")
    fp.note_processed()
    assert fp.card()["show"] is False


def test_a_damaged_dismissal_record_hides_the_card(config, version):
    fp.note_processed()
    (config / "feedback_prompt.json").write_text("{not json")
    assert fp.card()["show"] is False


def test_a_config_volume_that_cannot_be_written_never_breaks_processing(tmp_path, monkeypatch, version):
    monkeypatch.setenv("CONFIG_DIR", str(tmp_path / "missing"))
    fp.note_processed()
    assert fp.dismiss("never") is False


def test_the_link_prefills_the_version_and_nothing_else(config, version):
    url = urllib.parse.urlsplit(fp.card()["url"])
    assert (url.scheme, url.netloc, url.path) == ("https", "github.com", "/XenaRathon/DubTitlerr/issues/new")
    assert urllib.parse.parse_qs(url.query) == {"template": ["feedback.yml"], "version": ["0.6.0"]}


def test_the_issue_form_has_the_field_the_link_prefills_and_the_label():
    form = (Path(fp.__file__).parent / ".github" / "ISSUE_TEMPLATE" / "feedback.yml").read_text()
    assert 'labels: ["feedback"]' in form
    for field in ("usage", "works", "broken", "wanted", "version"):
        assert f"id: {field}\n" in form


def test_the_routes_are_admin_only():
    assert review_auth.ROUTE_ROLES[("GET", "/api/feedback")] == "admin"
    assert review_auth.ROUTE_ROLES[("POST", "/api/feedback")] == "admin"


def test_the_route_serves_and_dismisses_the_card(config, version, monkeypatch):
    monkeypatch.setenv("REVIEW_AUTH", "off")
    fp.note_processed()
    headers = {review_auth.CSRF_HEADER: "1"}
    assert rs.route("GET", "/api/feedback", {}, "", headers=headers)[1]["show"] is True
    assert rs.route("POST", "/api/feedback", {"action": "later"}, "", headers=headers) == (200, {"ok": True})
    assert rs.route("GET", "/api/feedback", {}, "", headers=headers)[1]["show"] is False


@pytest.mark.parametrize("body", [{}, {"action": "maybe"}, {"action": ["never"]}])
def test_the_route_refuses_an_unknown_action(config, version, monkeypatch, body):
    monkeypatch.setenv("REVIEW_AUTH", "off")
    status, _ = rs.route("POST", "/api/feedback", body, "", headers={review_auth.CSRF_HEADER: "1"})
    assert status == 400
    assert not (config / "feedback_prompt.json").exists()


def test_a_delivered_episode_marks_the_install_as_active(tmp_path, config, version, monkeypatch):
    monkeypatch.delenv("OUTPUT_MODE", raising=False)
    monkeypatch.delenv("OUTPUT_SUFFIX", raising=False)
    monkeypatch.setattr(common, "OUTPUT_ROOT", "")
    video = tmp_path / "ep.mkv"
    video.write_bytes(b"video")
    stem = str(tmp_path / "ep")
    Path(stem + ".eng.dubtitles.srt").write_text("1\n00:00:01,000 --> 00:00:02,000\nHello.\n")
    common.write_pending(stem, str(video))
    assert mux.process(str(video), apply=True) == "sidecar"
    assert common.read_stamp(stem + common.STAMP_SUFFIX) is not None
    assert json.loads((config / "feedback_processed.json").read_text()) == {"minor": "0.6"}


def test_a_muxed_episode_marks_the_install_as_active_too(tmp_path, config, version, monkeypatch):
    monkeypatch.setattr(common, "OUTPUT_ROOT", "")
    video = tmp_path / "ep.mkv"
    video.write_bytes(b"original-bytes")
    (tmp_path / ("ep" + mux.SRT_SUFFIX)).write_text("1\n00:00:00,000 --> 00:00:01,000\nhi\n")
    common.write_pending(str(tmp_path / "ep"), str(video))
    monkeypatch.setenv("OUTPUT_MODE", "mux")
    monkeypatch.setattr(mux, "identify", lambda p: {"tracks": [{"id": 0, "type": "audio", "properties": {"language": "eng"}}]})
    monkeypatch.setattr(mux, "verify", lambda orig, out: "ok")
    monkeypatch.setattr(mux.os, "chown", lambda *a, **kw: None)
    monkeypatch.setattr(mux.subprocess, "run", lambda cmd, **kw: open(cmd[cmd.index("-o") + 1], "wb").write(b"muxed"))
    assert mux.process(str(video), apply=True) == "muxed"
    assert (config / "feedback_processed.json").exists()
