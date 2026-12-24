"""Routes for ready-made subtitle lookup and download: role, CSRF, stem and error handling."""

import pytest

import review_auth
import review_server as rs
import subtitle_download

pytestmark = pytest.mark.real_accounts

KEY = "subtitle-route-key"
CSRF = {"X-DubTitlerr-Request": "1"}


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("CONFIG_DIR", str(tmp_path / "config"))
    monkeypatch.setenv("REVIEW_TOKEN", KEY)
    monkeypatch.delenv("REVIEW_AUTH", raising=False)
    monkeypatch.setattr(review_auth, "SCRYPT_N", 2**4)
    monkeypatch.setattr(rs, "ROOTS", [str(tmp_path / "media")])
    monkeypatch.setattr(rs, "_STEMS_CACHE", None)
    monkeypatch.setattr(rs, "_QUEUE_CACHE", {})
    media = tmp_path / "media"
    folder = media / "Neon Harbor" / "Season 01"
    folder.mkdir(parents=True)
    stem = str(folder / "Neon Harbor - S01E01")
    (folder / "Neon Harbor - S01E01.mkv").write_bytes(b"video")
    (folder / "Neon Harbor - S01E01.dubtitles.conf.json").write_text("[]")
    monkeypatch.setattr(rs, "known_stems", lambda: [stem])
    review_auth.create_user("root", "admin", "admin password")
    review_auth.create_user("alice", "user", "user password!")
    return stem


def session(name):
    return {"Cookie": f"dubtitlerr_session={review_auth.sessions().create(name, False)}", **CSRF}


def test_subtitle_routes_have_the_expected_roles(env):
    assert review_auth.ROUTE_ROLES[("GET", "/api/subtitle")] == "user"
    assert review_auth.ROUTE_ROLES[("POST", "/api/subtitle/download")] == "admin"
    assert ("POST", "/api/subtitle/download") in rs._JSON_REQUIRED
    assert ("GET", "/api/subtitle") not in rs.OPEN_ROUTES
    assert ("POST", "/api/subtitle/download") not in rs.OPEN_ROUTES


def test_no_credentials_is_401(env):
    assert rs.route_full("GET", "/api/subtitle", {"stem": env}, None)[0] == 401
    assert rs.route_full("POST", "/api/subtitle/download", {"stem": env, "format": "ass"}, None)[0] == 401


def test_a_user_can_check_but_only_an_admin_can_download(env, monkeypatch):
    monkeypatch.setattr(subtitle_download, "lookup", lambda stem: {"found": False, "stem": stem})
    monkeypatch.setattr(subtitle_download, "download", lambda stem, fmt: {"ok": True, "stem": stem, "format": fmt})
    user = session("alice")
    admin = session("root")

    status, payload, _ = rs.route_full("GET", "/api/subtitle", {"stem": env}, None, headers=user)
    assert status == 200 and payload["stem"] == env
    assert rs.route_full("POST", "/api/subtitle/download", {"stem": env, "format": "ass"}, None, headers=user)[:2] == (
        403,
        {"error": "admin only"},
    )
    status, payload, _ = rs.route_full("POST", "/api/subtitle/download", {"stem": env, "format": "srt"}, None, headers=admin)
    assert status == 200 and payload == {"ok": True, "stem": env, "format": "srt"}


def test_a_cookie_write_needs_the_csrf_header(env, monkeypatch):
    monkeypatch.setattr(subtitle_download, "download", lambda stem, fmt: {"ok": True})
    cookie = {"Cookie": f"dubtitlerr_session={review_auth.sessions().create('root', False)}"}
    assert rs.route_full("POST", "/api/subtitle/download", {"stem": env, "format": "ass"}, None, headers=cookie)[:2] == (
        403,
        {"error": "cross-site request refused"},
    )


def test_the_api_key_can_check_and_download(env, monkeypatch):
    monkeypatch.setattr(subtitle_download, "lookup", lambda stem: {"found": False, "stem": stem})
    monkeypatch.setattr(subtitle_download, "download", lambda stem, fmt: {"ok": True, "format": fmt})
    headers = {"X-Api-Key": KEY}
    assert rs.route_full("GET", "/api/subtitle", {"stem": env}, None, headers=headers)[0] == 200
    assert rs.route_full("POST", "/api/subtitle/download", {"stem": env, "format": "ass"}, None, headers=headers)[0] == 200


def test_an_unknown_stem_is_404_and_never_reaches_the_module(env, monkeypatch):
    called = []
    monkeypatch.setattr(subtitle_download, "lookup", lambda stem: called.append(stem) or {"found": False})
    monkeypatch.setattr(subtitle_download, "download", lambda stem, fmt: called.append(stem) or {"ok": True})
    headers = {"X-Api-Key": KEY}
    assert rs.route_full("GET", "/api/subtitle", {"stem": "/etc/passwd"}, None, headers=headers)[:2] == (
        404,
        {"error": "unknown episode"},
    )
    assert rs.route_full("POST", "/api/subtitle/download", {"stem": "nope", "format": "ass"}, None, headers=headers)[:2] == (
        404,
        {"error": "unknown episode"},
    )
    assert called == []


def test_download_format_defaults_to_auto_and_unknown_formats_are_refused_by_the_module(env, monkeypatch):
    seen = {}
    monkeypatch.setattr(subtitle_download, "download", lambda stem, fmt: seen.setdefault("fmt", fmt) or {"ok": True})
    headers = {"X-Api-Key": KEY}
    assert rs.route_full("POST", "/api/subtitle/download", {"stem": env}, None, headers=headers)[0] == 200
    assert seen["fmt"] == ""


def test_module_errors_map_to_their_status_and_keep_the_message(env, monkeypatch):
    def fail(*args):
        raise subtitle_download.SubtitleDownloadError("upstream rejected the manifest", status=502)

    monkeypatch.setattr(subtitle_download, "lookup", fail)
    monkeypatch.setattr(subtitle_download, "download", fail)
    headers = {"X-Api-Key": KEY}
    assert rs.route_full("GET", "/api/subtitle", {"stem": env}, None, headers=headers)[:2] == (
        502,
        {"error": "upstream rejected the manifest"},
    )
    assert rs.route_full("POST", "/api/subtitle/download", {"stem": env, "format": "ass"}, None, headers=headers)[:2] == (
        502,
        {"error": "upstream rejected the manifest"},
    )
