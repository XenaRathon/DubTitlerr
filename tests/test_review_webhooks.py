"""Sonarr/Radarr webhook receiver (specs/arr-webhooks): mapping, auth, show resolve, dedup, dispatch.

Pure helpers with injected inputs (environ dicts, fake create/list_requests); no server needed.
Fixtures under tests/fixtures/webhooks/ are hand-written, not captured."""

import copy
import datetime
import json
import os
import re
import secrets
import subprocess
import types

import pytest

import review_requests as rr
import review_webhooks as wh

TOKEN = "hook-token-fixture"
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIX = os.path.join(os.path.dirname(__file__), "fixtures", "webhooks")


def load(name):
    with open(os.path.join(FIX, name), encoding="utf-8") as f:
        return json.load(f)


def env(**overrides):
    base = {"WEBHOOK_TOKEN": TOKEN}
    base.update(overrides)
    return base


def headers(token=TOKEN):
    return {"X-Webhook-Token": token} if token is not None else {}


def dumped(payload):
    return json.dumps(payload, sort_keys=True, default=str)


def clean(payload):
    assert TOKEN not in dumped(payload), "the token never appears in any returned payload"


class Queue:
    """Stand-in for review_requests.create / list_requests."""

    def __init__(self, existing=None):
        self.existing = list(existing or [])
        self.created = []
        self.next_id = "new-id-1"
        self.conflict = None

    def list_requests(self):
        return copy.deepcopy(self.existing)

    def create(self, body, anime_root=None, now=None):
        self.created.append(body)
        if self.conflict is not None:
            return 409, {"error": "identical request already pending", "existing_id": self.conflict}
        return 201, {"id": self.next_id, "status": "pending"}


def entry(req_id, show, remote, created_at, status="pending"):
    return {
        "id": req_id,
        "show": show,
        "status": status,
        "created_at": created_at,
        "webhook": {"source": "sonarr", "event": "Download", "remote_path": remote},
    }


def iso(now, delta_seconds):
    return datetime.datetime.fromtimestamp(now - delta_seconds, tz=datetime.timezone.utc).isoformat()


# ---- path mappings ---------------------------------------------------------------------------------------------------


def test_parse_mappings_splits_pairs_and_sorts_longest_first():
    assert wh.parse_mappings("/tv=/anime;/movies=/films") == [("/movies", "/films"), ("/tv", "/anime")]
    assert wh.parse_mappings("")[0:] == []
    assert wh.parse_mappings(None) == []


def test_parse_mappings_skips_entries_with_extra_separators_or_empties():
    assert wh.parse_mappings("a=b=c;d=e") == [("d", "e")]
    assert wh.parse_mappings("x;=y;z=;=;ok=/fine") == [("ok", "/fine")]


def test_map_path_longest_prefix_wins_on_component_boundary():
    mappings = wh.parse_mappings("/tv/One Pace=/anime/One Pace;/tv=/anime")
    assert wh.map_path("/tv/One Pace/Season 31/x.mkv", mappings) == "/anime/One Pace/Season 31/x.mkv"
    assert wh.map_path("/tv/Other/x.mkv", mappings) == "/anime/Other/x.mkv"
    assert wh.map_path("/tv2/x.mkv", mappings) == "/tv2/x.mkv"
    assert wh.map_path("/tv", mappings) == "/anime"


# ---- token check --------------------------------------------------------------------------------------------------------


def test_token_ok_missing_wrong_and_unset():
    assert wh.check_token(TOKEN, env()) is None
    assert wh.check_token(None, env()) == (401, {"error": "a token is required"})
    assert wh.check_token("", env()) == (401, {"error": "a token is required"})
    assert wh.check_token("nope", env()) == (403, {"error": "wrong token"})
    assert wh.check_token(TOKEN, {}) == (404, {"error": "no such route"})
    assert wh.check_token("anything", {"WEBHOOK_TOKEN": ""})[0] == 404


def test_token_comparison_is_constant_time_on_str(monkeypatch):
    calls = []
    real = secrets.compare_digest

    def spy(a, b):
        calls.append((a, b))
        return real(a, b)

    monkeypatch.setattr(wh.secrets, "compare_digest", spy)
    assert wh.check_token(TOKEN, env()) is None
    assert wh.check_token("wrong", env())[0] == 403
    assert [type(a) for a, _ in calls] == [str, str]


def test_test_event_still_needs_the_token():
    q = Queue()
    status, payload = wh.handle(
        "POST",
        "/api/webhook/sonarr",
        load("sonarr_test.json"),
        {},
        env(),
        create=q.create,
        list_requests=q.list_requests,
    )
    assert (status, payload) == (401, {"error": "a token is required"})
    assert q.created == []


# ---- show resolution ------------------------------------------------------------------------------------------------------


def test_resolve_show_returns_the_first_component(tmp_path):
    root = str(tmp_path / "anime")
    os.makedirs(os.path.join(root, "One Pace"))
    assert wh.resolve_show(os.path.join(root, "One Pace", "Season 31", "x.mkv"), root) == "One Pace"


def test_resolve_show_rejects_traversal_and_root_itself(tmp_path):
    root = str(tmp_path / "anime")
    os.makedirs(root)
    assert wh.resolve_show(os.path.join(root, "..", "evil", "x.mkv"), root) is None
    assert wh.resolve_show("/elsewhere/Show/x.mkv", root) is None
    assert wh.resolve_show(root, root) is None
    assert wh.resolve_show("", root) is None


def test_resolve_show_rejects_symlink_escape(tmp_path):
    root = str(tmp_path / "anime")
    outside = str(tmp_path / "outside")
    os.makedirs(root)
    os.makedirs(os.path.join(outside, "Show"))
    os.symlink(outside, os.path.join(root, "link"))
    assert wh.resolve_show(os.path.join(root, "link", "Show", "x.mkv"), root) is None


# ---- episode parsing ---------------------------------------------------------------------------------------------------------


def test_episodes_from_plural_files():
    season, episodes = wh.episodes_from_payload(load("sonarr_download.json"))
    assert (season, episodes) == (31, [5])


def test_episodes_from_singular_file_with_multi_episode_name():
    season, episodes = wh.episodes_from_payload(load("sonarr_upgrade.json"))
    assert (season, episodes) == (1, [1, 2])


def test_derive_generate_only_re_matches_fixture_filenames():
    rx = re.compile(rr.derive_generate_only_re("Show Name", 1, wh._episode_re([5], 1)))
    assert rx.search("Show Name - S01E05 - Title.mkv") is not None
    assert rx.search("Show Name - S02E05 - Title.mkv") is None, "season token still scopes"
    assert rx.search("Show Name - S01E50 - Title.mkv") is None, "episode 5 must not match 50"
    multi = re.compile(rr.derive_generate_only_re("Show Name", 1, wh._episode_re([1, 2], 1)))
    assert multi.search("Show Name - S01E01E02 - Title.mkv") is not None
    assert multi.search("Show Name - S01E01 - Title.mkv") is not None
    assert multi.search("Show Name - S01E02 - Title.mkv") is not None
    assert multi.search("Show Name - S01E10 - Title.mkv") is None


def test_episodes_fallback_to_episode_numbers_then_show_only():
    payload = {
        "episodeFiles": [{"relativePath": "Season 31/finale.mkv", "path": "/tv/One Pace/Season 31/finale.mkv"}],
        "episodes": [{"seasonNumber": 31, "episodeNumber": 7}],
    }
    assert wh.episodes_from_payload(payload) == (31, [7])
    assert wh.episodes_from_payload({"episodes": []}) == (None, [])
    assert wh.episodes_from_payload({}) == (None, [])


# ---- build_request ---------------------------------------------------------


def test_sonarr_download_enqueues_with_season_and_regex(tmp_path):
    root = str(tmp_path / "anime")
    action, body = wh.build_request(
        "sonarr",
        load("sonarr_download.json"),
        env(REMOTE_PATH_MAPPINGS=f"/tv={root}"),
        root,
    )
    assert action == "enqueue"
    assert body["show"] == "One Pace"
    assert body["season"] == 31
    assert body["episode_re"] == "(?:[Ee]0*(?:5))(?!\\d)", "episode_re holds only the E-anchored episode part"
    assert body["webhook"] == {
        "source": "sonarr",
        "event": "Download",
        "remote_path": "/tv/One Pace/Season 31/One Pace - S31E05.mkv",
    }
    clean(body)


def test_sonarr_upgrade_multi_episode_joins_branches(tmp_path):
    root = str(tmp_path / "anime")
    action, body = wh.build_request(
        "sonarr",
        load("sonarr_upgrade.json"),
        env(REMOTE_PATH_MAPPINGS=f"/tv={root}"),
        root,
    )
    assert action == "enqueue"
    assert body["show"] == "Frieren"
    assert body["episode_re"] == "(?:[Ee]0*(?:1|2))(?!\\d)"


def test_rename_health_unknown_are_ignored_and_test_answers(tmp_path):
    root = str(tmp_path / "anime")
    e = env(REMOTE_PATH_MAPPINGS=f"/tv={root}")
    assert wh.build_request("sonarr", load("sonarr_rename.json"), e, root)[0] == "ignored"
    assert wh.build_request("sonarr", load("sonarr_health.json"), e, root)[0] == "ignored"
    assert wh.build_request("sonarr", {"eventType": "SomethingNew"}, e, root)[0] == "ignored"
    action, message = wh.build_request("sonarr", load("sonarr_test.json"), e, root)
    assert (action, message) == ("test", "webhook works, nothing enqueued")


def test_unmapped_path_outside_root_is_ignored(tmp_path):
    root = str(tmp_path / "anime")
    os.makedirs(root)
    payload = load("sonarr_download.json")
    payload["series"]["path"] = "/unmapped/One Pace"
    action, reason = wh.build_request("sonarr", payload, env(), root)
    assert action == "ignored"
    assert isinstance(reason, str) and reason


def test_radarr_download_enqueues_movies_with_null_season(tmp_path):
    root = str(tmp_path / "anime")
    action, body = wh.build_request(
        "radarr",
        load("radarr_download.json"),
        env(REMOTE_PATH_MAPPINGS=f"/movies={root}"),
        root,
    )
    assert action == "enqueue"
    assert body["show"] == "Akira (1988)"
    assert body["season"] is None and body["episode_re"] is None


def test_radarr_outside_root_and_other_events_are_ignored(tmp_path):
    root = str(tmp_path / "anime")
    os.makedirs(root)
    action, _ = wh.build_request("radarr", load("radarr_download.json"), env(), root)
    assert action == "ignored"
    e = env(REMOTE_PATH_MAPPINGS=f"/movies={root}")
    assert wh.build_request("radarr", {"eventType": "Rename", "movie": {"folderPath": "/movies/X"}}, e, root)[0] == "ignored"
    assert wh.build_request("radarr", load("radarr_test.json"), e, root) == ("test", "webhook works, nothing enqueued")


# ---- handle dispatch --------------------------------------------------------


def _hooked(tmp_path, show="One Pace"):
    root = str(tmp_path / "anime")
    os.makedirs(os.path.join(root, show), exist_ok=True)
    e = env(REMOTE_PATH_MAPPINGS=f"/tv={root};/movies={root}")
    return root, e


def test_handle_sonarr_download_enqueues_and_returns_id(tmp_path):
    root, e = _hooked(tmp_path)
    q = Queue()
    status, payload = wh.handle(
        "POST",
        "/api/webhook/sonarr",
        load("sonarr_download.json"),
        headers(),
        e,
        create=q.create,
        list_requests=q.list_requests,
        anime_root=root,
        now=1700000000.0,
    )
    assert (status, payload) == (200, {"ok": True, "id": "new-id-1", "hint": "anime"})
    assert len(q.created) == 1 and q.created[0]["show"] == "One Pace"
    clean(payload)


def test_handle_isupgrade_download_and_upgrade_enqueue(tmp_path):
    root, e = _hooked(tmp_path, "Frieren")
    q = Queue()
    upgrade = load("sonarr_download.json")
    upgrade["isUpgrade"] = True
    for payload in (upgrade, load("sonarr_upgrade.json")):
        status, payload_out = wh.handle(
            "POST",
            "/api/webhook/sonarr",
            payload,
            headers(),
            e,
            create=q.create,
            list_requests=q.list_requests,
            anime_root=root,
            now=1700000000.0,
        )
        assert status == 200 and payload_out["ok"] is True
    assert len(q.created) == 2


def test_handle_test_rename_health_shapes(tmp_path):
    root, e = _hooked(tmp_path)
    q = Queue()
    kw = {"headers": headers(), "environ": e, "create": q.create, "list_requests": q.list_requests, "anime_root": root}
    assert wh.handle("POST", "/api/webhook/sonarr", load("sonarr_test.json"), **kw) == (
        200,
        {"ok": True, "message": "webhook works, nothing enqueued"},
    )
    status, payload = wh.handle("POST", "/api/webhook/sonarr", load("sonarr_rename.json"), **kw)
    assert status == 200 and payload["ignored"] is True and isinstance(payload["reason"], str)
    status, payload = wh.handle("POST", "/api/webhook/sonarr", load("sonarr_health.json"), **kw)
    assert status == 200 and payload["ignored"] is True
    assert wh.handle("POST", "/api/webhook/radarr", load("radarr_test.json"), **kw) == (
        200,
        {"ok": True, "message": "webhook works, nothing enqueued"},
    )
    assert q.created == []


def test_handle_query_token_fallback_and_wrong_route(tmp_path):
    root, e = _hooked(tmp_path)
    q = Queue()
    kw = {"environ": e, "create": q.create, "list_requests": q.list_requests, "anime_root": root}
    status, _ = wh.handle("POST", "/api/webhook/sonarr?token=" + TOKEN, load("sonarr_test.json"), {}, **kw)
    assert status == 200
    assert wh.handle("POST", "/api/webhook/sonarr", load("sonarr_test.json"), headers("nope"), **kw)[0] == 403
    assert wh.handle("GET", "/api/webhook/sonarr", load("sonarr_test.json"), headers(), **kw)[0] == 404
    assert wh.handle("POST", "/api/nope", {}, headers(), **kw) == (404, {"error": "no such route"})


def test_handle_unset_token_hides_both_routes(tmp_path):
    root = str(tmp_path / "anime")
    q = Queue()
    for route in ("sonarr", "radarr"):
        status, payload = wh.handle(
            "POST",
            f"/api/webhook/{route}",
            load("sonarr_test.json"),
            headers("whatever"),
            {},
            create=q.create,
            list_requests=q.list_requests,
            anime_root=root,
        )
        assert (status, payload) == (404, {"error": "no such route"})
        clean(payload)


def test_handle_body_cap_and_bad_json(tmp_path):
    root, e = _hooked(tmp_path)
    q = Queue()
    kw = {"headers": headers(), "environ": e, "create": q.create, "list_requests": q.list_requests, "anime_root": root}
    big = b'{"eventType": "Download", "pad": "' + b"x" * (256 * 1024) + b'"}'
    assert wh.handle("POST", "/api/webhook/sonarr", big, **kw)[0] == 413
    assert wh.handle("POST", "/api/webhook/sonarr", None, **kw) == (400, {"error": "invalid JSON"})
    assert wh.handle("POST", "/api/webhook/sonarr", b"not json", **kw) == (400, {"error": "invalid JSON"})


def test_handle_dedup_window_boundary(tmp_path):
    root, e = _hooked(tmp_path)
    now = 1700000000.0
    remote = "/tv/One Pace/Season 31/One Pace - S31E05.mkv"
    for delta, hits in ((23 * 3600 + 59 * 60, True), (24 * 3600 + 60, False)):
        q = Queue([entry("old-id", "One Pace", remote, iso(now, delta))])
        status, payload = wh.handle(
            "POST",
            "/api/webhook/sonarr",
            load("sonarr_download.json"),
            headers(),
            e,
            create=q.create,
            list_requests=q.list_requests,
            anime_root=root,
            now=now,
        )
        assert (status, payload) == (200, {"ok": True, "id": "old-id" if hits else "new-id-1", "hint": "anime"})
        assert len(q.created) == (0 if hits else 1)
        clean(payload)


def test_handle_failed_entries_do_not_block_but_done_ones_do(tmp_path):
    root, e = _hooked(tmp_path)
    now = 1700000000.0
    remote = "/tv/One Pace/Season 31/One Pace - S31E05.mkv"
    q = Queue([entry("failed-id", "One Pace", remote, iso(now, 3600), status="failed")])
    status, payload = wh.handle(
        "POST",
        "/api/webhook/sonarr",
        load("sonarr_download.json"),
        headers(),
        e,
        create=q.create,
        list_requests=q.list_requests,
        anime_root=root,
        now=now,
    )
    assert payload == {"ok": True, "id": "new-id-1", "hint": "anime"}
    q = Queue([entry("done-id", "One Pace", remote, iso(now, 3600), status="done")])
    status, payload = wh.handle(
        "POST",
        "/api/webhook/sonarr",
        load("sonarr_download.json"),
        headers(),
        e,
        create=q.create,
        list_requests=q.list_requests,
        anime_root=root,
        now=now,
    )
    assert payload == {"ok": True, "id": "done-id", "hint": "anime"}
    assert q.created == []


def test_handle_queue_conflict_returns_existing_id(tmp_path):
    root, e = _hooked(tmp_path)
    q = Queue()
    q.conflict = "pending-id"
    status, payload = wh.handle(
        "POST",
        "/api/webhook/sonarr",
        load("sonarr_download.json"),
        headers(),
        e,
        create=q.create,
        list_requests=q.list_requests,
        anime_root=root,
        now=1700000000.0,
    )
    assert (status, payload) == (200, {"ok": True, "id": "pending-id", "hint": "anime"})


# ---- fix round: windows paths, trailing slashes, future stamps, real queue, specials -------------------------------


def test_map_path_normalizes_windows_separators():
    mappings = wh.parse_mappings("C:/Anime=/anime")
    assert wh.map_path("C:\\Anime\\Show\\file.mkv", mappings) == "/anime/Show/file.mkv"
    unc = wh.parse_mappings("//server/share=/anime")
    assert wh.map_path("\\\\server\\share\\Show\\f.mkv", unc) == "/anime/Show/f.mkv"


def test_resolve_show_normalizes_windows_separators(tmp_path):
    root = str(tmp_path / "anime")
    os.makedirs(os.path.join(root, "Show"))
    assert wh.resolve_show(root.replace("/", "\\") + "\\Show\\f.mkv", root) == "Show"
    assert wh.resolve_show("C:\\Anime\\Show\\f.mkv", "C:\\Anime") == "Show"


def test_parse_mappings_strips_trailing_slashes():
    assert wh.parse_mappings("/tv/=/anime/") == [("/tv", "/anime")]
    assert wh.parse_mappings("/=/anime") == []
    assert wh.map_path("/tv/Show", wh.parse_mappings("/tv/=/anime/")) == "/anime/Show"


def test_handle_future_dated_entries_do_not_block(tmp_path):
    root, e = _hooked(tmp_path)
    now = 1700000000.0
    remote = "/tv/One Pace/Season 31/One Pace - S31E05.mkv"
    q = Queue([entry("future-id", "One Pace", remote, iso(now, -3600))])
    status, payload = wh.handle(
        "POST",
        "/api/webhook/sonarr",
        load("sonarr_download.json"),
        headers(),
        e,
        create=q.create,
        list_requests=q.list_requests,
        anime_root=root,
        now=now,
    )
    assert (status, payload) == (200, {"ok": True, "id": "new-id-1", "hint": "anime"})
    assert len(q.created) == 1


def test_real_create_writes_a_matching_generate_only_re(tmp_path):
    root = str(tmp_path / "anime")
    rdir = str(tmp_path / "requests")
    os.makedirs(os.path.join(root, "One Pace"))
    action, body = wh.build_request("sonarr", load("sonarr_download.json"), env(REMOTE_PATH_MAPPINGS=f"/tv={root}"), root)
    assert action == "enqueue"
    status, result = rr.create(body, anime_root=root, requests_dir=rdir, now=1700000000.0)
    assert status == 201
    with open(os.path.join(rdir, result["id"] + ".json"), encoding="utf-8") as f:
        doc = json.load(f)
    rx = re.compile(doc["generate_only_re"])
    assert rx.search("One Pace - S31E05 - Title.mkv") is not None
    assert rx.search("One Pace - S31E50 - Title.mkv") is None


def test_season_zero_specials_become_season_none_with_episode_regex(tmp_path):
    with pytest.raises(rr.Refused):
        rr.validate({"show": "Specials Show", "season": 0, "episode_re": "0*5(?!\\d)"})
    root = str(tmp_path / "anime")
    os.makedirs(os.path.join(root, "Specials Show"))
    payload = {
        "eventType": "Download",
        "series": {"title": "Specials Show", "path": "/tv/Specials Show"},
        "episodeFiles": [
            {
                "relativePath": "Specials/Specials Show - S00E05.mkv",
                "path": "/tv/Specials Show/Specials/Specials Show - S00E05.mkv",
            }
        ],
        "episodes": [{"seasonNumber": 0, "episodeNumber": 5}],
    }
    action, body = wh.build_request("sonarr", payload, env(REMOTE_PATH_MAPPINGS=f"/tv={root}"), root)
    assert action == "enqueue"
    assert body["season"] is None and body["episode_re"] == "(?:[Ss]0*0[Ee]0*(?:5))(?!\\d)"
    rr.validate(body, root)


# ---- second fix round: E-anchored episode regex, Refused mapping, long-list fallback -------------------------------


def test_episode_two_scoping_with_real_derive():
    rx = re.compile(rr.derive_generate_only_re("Show", 1, wh._episode_re([2], 1)))
    assert rx.search("Show - S01E02.mkv") is not None
    assert rx.search("Show - S01E02E03.mkv") is not None
    assert rx.search("Show - S01E12.mkv") is None, "E2 must not match E12"
    assert rx.search("Show - S01E22 x265.mkv") is None, "E2 must not match E22"
    assert rx.search("Show - S02E02.mkv") is None, "season token still scopes"


def test_special_requires_s00_with_real_derive():
    rx = re.compile(rr.derive_generate_only_re("Show", None, wh._episode_re([5], None)))
    assert rx.search("Show - S00E05.mkv") is not None
    assert rx.search("Show - S01E05.mkv") is None, "a special must not match S01"
    assert rx.search("Show - S03E15 1080p.mkv") is None


def test_multi_episode_matches_both_with_real_derive():
    rx = re.compile(rr.derive_generate_only_re("Show", 1, wh._episode_re([1, 2], 1)))
    assert rx.search("Show - S01E01.mkv") is not None
    assert rx.search("Show - S01E02.mkv") is not None
    assert rx.search("Show - S01E01E02.mkv") is not None


def test_refused_becomes_200_ignored_not_4xx(tmp_path):
    root = str(tmp_path / "anime")
    e = env(REMOTE_PATH_MAPPINGS=f"/tv={root}")

    class Boom:
        def __call__(self, body, anime_root=None, now=None):
            raise rr.Refused(400, "show directory not found: One Pace")

    for refusal in (
        "show directory not found: One Pace",
        "invalid show name: path traversal characters not permitted",
        "episode_re exceeds max length of 200 characters",
    ):

        class BoomWithText:
            def __call__(self, body, anime_root=None, now=None, _text=refusal):
                raise rr.Refused(400, _text)

        status, payload = wh.handle(
            "POST",
            "/api/webhook/sonarr",
            load("sonarr_download.json"),
            headers(),
            e,
            create=BoomWithText(),
            list_requests=lambda: [],
            anime_root=root,
            now=1700000000.0,
        )
        assert (status, payload) == (200, {"ok": True, "ignored": True, "reason": refusal})
        assert TOKEN not in json.dumps(payload)


def test_real_create_missing_show_dir_is_ignored(tmp_path):
    root = str(tmp_path / "anime")
    os.makedirs(root)
    e = env(REMOTE_PATH_MAPPINGS=f"/tv={root}")
    status, payload = wh.handle(
        "POST",
        "/api/webhook/sonarr",
        load("sonarr_download.json"),
        headers(),
        e,
        create=rr.create,
        list_requests=lambda: [],
        anime_root=root,
        now=1700000000.0,
    )
    assert status == 200 and payload["ignored"] is True
    assert "show directory not found" in payload["reason"]


def _absolute_pack(first, last, season=3):
    numbers = list(range(first, last + 1))
    return {
        "eventType": "Download",
        "series": {"title": "One Pace", "path": "/tv/One Pace"},
        "episodeFiles": [{"relativePath": f"One Pace - {n}.mkv", "path": f"/tv/One Pace/One Pace - {n}.mkv"} for n in numbers],
        "episodes": [{"seasonNumber": season, "episodeNumber": n} for n in numbers],
    }


def test_thirty_absolute_episodes_keep_the_full_regex(tmp_path):
    root = str(tmp_path / "anime")
    os.makedirs(os.path.join(root, "One Pace"))
    action, body = wh.build_request("sonarr", _absolute_pack(1071, 1100), env(REMOTE_PATH_MAPPINGS=f"/tv={root}"), root)
    assert action == "enqueue"
    assert body["season"] == 3 and body["episode_re"] is not None
    assert len(body["episode_re"]) <= 200
    rr.validate(body, root)


def test_long_episode_list_falls_back_to_season_only(tmp_path):
    root = str(tmp_path / "anime")
    os.makedirs(os.path.join(root, "One Pace"))
    action, body = wh.build_request("sonarr", _absolute_pack(1001, 1060), env(REMOTE_PATH_MAPPINGS=f"/tv={root}"), root)
    assert action == "enqueue"
    assert body["season"] == 3 and body["episode_re"] is None
    rr.validate(body, root)


# ---- newer payloads: v5/v6 extras, unknown fields, anime hint ---------------------------------------------------------


def _mapped(tmp_path, show):
    root = str(tmp_path / "anime")
    os.makedirs(os.path.join(root, show), exist_ok=True)
    return root, env(REMOTE_PATH_MAPPINGS=f"/tv={root};/movies={root}")


def test_v5_download_enqueues_exactly_like_v4(tmp_path):
    root = str(tmp_path / "anime")
    e = env(REMOTE_PATH_MAPPINGS=f"/tv={root}")
    assert wh.build_request("sonarr", load("sonarr_v5_download.json"), e, root) == wh.build_request(
        "sonarr", load("sonarr_download.json"), e, root
    )


def test_v5_upgrade_enqueues_exactly_like_v4(tmp_path):
    root = str(tmp_path / "anime")
    e = env(REMOTE_PATH_MAPPINGS=f"/tv={root}")
    assert wh.build_request("sonarr", load("sonarr_v5_upgrade.json"), e, root) == wh.build_request(
        "sonarr", load("sonarr_upgrade.json"), e, root
    )


def test_v6_radarr_enqueues_exactly_like_v5(tmp_path):
    root = str(tmp_path / "anime")
    e = env(REMOTE_PATH_MAPPINGS=f"/movies={root}")
    assert wh.build_request("radarr", load("radarr_v6_download.json"), e, root) == wh.build_request(
        "radarr", load("radarr_download.json"), e, root
    )


def test_unknown_extra_fields_never_break_parsing(tmp_path):
    root, e = _mapped(tmp_path, "One Pace")
    payload = load("sonarr_v5_download.json")
    payload["futureTopLevel"] = {"nested": [1, 2, {"deep": None}]}
    payload["series"]["futureSeriesField"] = ["x"]
    payload["episodeFiles"][0]["futureFileField"] = {"a": 1}
    payload["release"]["futureReleaseField"] = 42
    q = Queue()
    status, out = wh.handle(
        "POST",
        "/api/webhook/sonarr",
        payload,
        headers(),
        e,
        create=q.create,
        list_requests=q.list_requests,
        anime_root=root,
        now=1700000000.0,
    )
    assert (status, out) == (200, {"ok": True, "id": "new-id-1", "hint": "anime"})
    assert q.created[0]["show"] == "One Pace"
    clean(out)


def test_unknown_event_type_is_ignored(tmp_path):
    root, e = _mapped(tmp_path, "One Pace")
    q = Queue()
    payload = load("sonarr_v5_download.json")
    payload["eventType"] = "SeriesAdd"
    status, out = wh.handle(
        "POST",
        "/api/webhook/sonarr",
        payload,
        headers(),
        e,
        create=q.create,
        list_requests=q.list_requests,
        anime_root=root,
        now=1700000000.0,
    )
    assert status == 200 and out["ignored"] is True
    assert q.created == []


def test_string_or_null_id_lists_do_not_crash(tmp_path):
    root = str(tmp_path / "anime")
    e = env(REMOTE_PATH_MAPPINGS=f"/tv={root}")
    for ids in ({"malIds": "20", "aniListIds": None}, {"malIds": None, "aniListIds": "21"}, {}):
        payload = load("sonarr_v5_download.json")
        payload["series"] = {k: v for k, v in payload["series"].items() if k not in ("malIds", "aniListIds", "type")}
        payload["series"].update(ids)
        action, body = wh.build_request("sonarr", payload, e, root)
        assert action == "enqueue" and body["show"] == "One Pace"


def test_is_anime_hint():
    assert wh.is_anime_hint(load("sonarr_download.json")) is True
    assert wh.is_anime_hint(load("sonarr_v5_download.json")) is True
    assert wh.is_anime_hint({"series": {"title": "X", "malIds": [20]}}) is True
    assert wh.is_anime_hint({"series": {"title": "X", "aniListIds": [21]}}) is True
    assert wh.is_anime_hint({"series": {"title": "X", "type": "standard"}}) is False
    assert wh.is_anime_hint({"series": {"title": "X", "malIds": [], "aniListIds": []}}) is False
    assert wh.is_anime_hint({"series": {"title": "X", "malIds": "20"}}) is False
    assert wh.is_anime_hint({"series": {"title": "X", "malIds": None}}) is False
    assert wh.is_anime_hint({"series": {"title": "X"}}) is False
    assert wh.is_anime_hint({"movie": {"title": "Y"}}) is False
    assert wh.is_anime_hint({}) is False
    assert wh.is_anime_hint(None) is False


def _standard_download(show="Some Show"):
    return {
        "eventType": "Download",
        "series": {"title": show, "path": f"/tv/{show}", "type": "standard"},
        "episodeFiles": [
            {
                "relativePath": "Season 01/Some Show - S01E03.mkv",
                "path": f"/tv/{show}/Season 01/Some Show - S01E03.mkv",
            }
        ],
        "episodes": [{"seasonNumber": 1, "episodeNumber": 3}],
    }


def test_hint_is_informational_only_never_a_filter(tmp_path):
    root, e = _mapped(tmp_path, "Some Show")
    q = Queue()
    status, out = wh.handle(
        "POST",
        "/api/webhook/sonarr",
        _standard_download(),
        headers(),
        e,
        create=q.create,
        list_requests=q.list_requests,
        anime_root=root,
        now=1700000000.0,
    )
    assert (status, out) == (200, {"ok": True, "id": "new-id-1"})
    assert "hint" not in out, "non-anime payloads carry no hint"
    assert len(q.created) == 1, "path confinement stays the only gate"
    clean(out)


# ---- Scryer webhook route ------------------------------------------------------------------------------------------------

SCRYER = "/api/webhook/scryer"


def test_scryer_route_is_registered_public_and_not_open():
    import review_auth
    import review_server as rs

    assert SCRYER in wh.WEBHOOK_ROUTES
    assert review_auth.ROUTE_ROLES[("POST", SCRYER)] == "public"
    assert SCRYER not in [path for _method, path in rs.OPEN_ROUTES]


def test_scryer_import_complete_fixture_enqueues_download(tmp_path):
    root, e = _mapped(tmp_path, "One Pace")
    action, body = wh.build_request("scryer", load("scryer_import_complete.json"), e, root)
    assert action == "enqueue"
    assert body["show"] == "One Pace"
    assert body["season"] == 1
    assert body["episode_re"] == "(?:[Ee]0*(?:1))(?!\\d)"
    assert body["webhook"] == {
        "source": "scryer",
        "event": "Download",
        "remote_path": "/tv/One Pace/Season 1/One Pace - S01E01.mkv",
    }
    rx = re.compile(rr.derive_generate_only_re("One Pace", 1, body["episode_re"]))
    assert rx.search("One Pace - S01E01.mkv") is not None
    assert rx.search("One Pace - S01E010.mkv") is None
    clean(body)


def test_scryer_import_complete_upgrade_fixture_enqueues_upgrade(tmp_path):
    root, e = _mapped(tmp_path, "One Pace")
    action, body = wh.build_request("scryer", load("scryer_import_complete_upgrade.json"), e, root)
    assert action == "enqueue"
    assert body["webhook"] == {
        "source": "scryer",
        "event": "Upgrade",
        "remote_path": "/tv/One Pace/Season 1/One Pace - S01E01 - Bluray.mkv",
    }
    assert body["season"] == 1 and body["episode_re"] == "(?:[Ee]0*(?:1))(?!\\d)"
    clean(body)


def test_scryer_upgrade_fixture_enqueues_upgrade_without_import(tmp_path):
    root, e = _mapped(tmp_path, "Silver Wing")
    payload = load("scryer_upgrade.json")
    assert "import" not in payload
    action, body = wh.build_request("scryer", payload, e, root)
    assert action == "enqueue"
    assert body["show"] == "Silver Wing" and body["season"] == 2
    assert body["episode_re"] == "(?:[Ee]0*(?:4))(?!\\d)"
    assert body["webhook"] == {
        "source": "scryer",
        "event": "Upgrade",
        "remote_path": "/tv/Silver Wing/Season 2/Silver Wing - S02E04.mkv",
    }


def test_scryer_multi_episode_fixture_enqueues_one_request_with_both_episodes(tmp_path):
    root, e = _mapped(tmp_path, "Star Quest")
    action, body = wh.build_request("scryer", load("scryer_import_complete_multi_episode.json"), e, root)
    assert action == "enqueue"
    assert body["show"] == "Star Quest" and body["season"] == 1
    assert body["episode_re"] == "(?:[Ee]0*(?:1|2))(?!\\d)"
    assert body["webhook"]["remote_path"] == "/tv/Star Quest/Season 1/Star Quest - S01E01E02.mkv"
    rx = re.compile(rr.derive_generate_only_re("Star Quest", 1, body["episode_re"]))
    assert rx.search("Star Quest - S01E01.mkv") is not None
    assert rx.search("Star Quest - S01E02.mkv") is not None
    assert rx.search("Star Quest - S01E10.mkv") is None


def test_scryer_movie_import_fixture_has_null_season_and_episode_re(tmp_path):
    root, e = _mapped(tmp_path, "Moon Harbor (2020)")
    action, body = wh.build_request("scryer", load("scryer_movie_import.json"), e, root)
    assert action == "enqueue"
    assert body["show"] == "Moon Harbor (2020)"
    assert body["season"] is None and body["episode_re"] is None
    assert body["webhook"] == {
        "source": "scryer",
        "event": "Download",
        "remote_path": "/movies/Moon Harbor (2020)/Moon Harbor (2020).mkv",
    }


def test_scryer_display_fallback_fixture_parses_display_and_string_numbers(tmp_path):
    root, e = _mapped(tmp_path, "Harbor Lights")
    payload = load("scryer_import_complete_display_fallback.json")
    action, body = wh.build_request("scryer", payload, e, root)
    assert action == "enqueue"
    assert body["season"] == 2 and body["episode_re"] == "(?:[Ee]0*(?:3))(?!\\d)"
    assert body["webhook"]["remote_path"] == "/tv/Harbor Lights/Season 2/Season Finale.mkv"

    fallback = load("scryer_import_complete_display_fallback.json")
    fallback["episode"].pop("display")
    for item in fallback["episodes"]:
        item.pop("display")
    action, body = wh.build_request("scryer", fallback, e, root)
    assert action == "enqueue"
    assert body["season"] == 2 and body["episode_re"] == "(?:[Ee]0*(?:3))(?!\\d)"


def test_scryer_test_fixture_returns_test_message_and_enqueues_nothing(tmp_path):
    root, e = _mapped(tmp_path, "One Pace")
    q = Queue()
    status, out = wh.handle(
        "POST",
        SCRYER + "?token=" + TOKEN,
        load("scryer_test.json"),
        {},
        e,
        create=q.create,
        list_requests=q.list_requests,
        anime_root=root,
    )
    assert (status, out) == (200, {"ok": True, "message": wh.TEST_MESSAGE})
    assert q.created == []
    is_test = {"schema_version": 1, "event_type": "grab", "is_test": True}
    assert wh.build_request("scryer", is_test, e, root) == ("test", wh.TEST_MESSAGE)
    clean(out)


def test_scryer_ignored_events_return_200_ignored_and_enqueue_nothing(tmp_path):
    root, e = _mapped(tmp_path, "Star Quest")
    q = Queue()
    fixtures = (("scryer_download_failed.json", "download"), ("scryer_rename.json", "rename"))
    for name, event in fixtures:
        status, out = wh.handle(
            "POST", SCRYER, load(name), headers(), e, create=q.create, list_requests=q.list_requests, anime_root=root
        )
        assert status == 200 and out == {"ok": True, "ignored": True, "reason": f"event {event} ignored"}
        clean(out)
    for event in ("grab", "import_rejected", "health", "subtitle_downloaded", "media_request_submitted"):
        payload = {"schema_version": 1, "event_type": event, "is_test": False}
        action, reason = wh.build_request("scryer", payload, e, root)
        assert (action, reason) == ("ignored", f"event {event} ignored")
    action, reason = wh.build_request("scryer", {"event_type": "unknown_thing"}, e, root)
    assert (action, reason) == ("ignored", "event unknown_thing ignored")
    assert q.created == []


def test_scryer_outside_library_fixture_is_ignored(tmp_path):
    root, e = _mapped(tmp_path, "One Pace")
    q = Queue()
    status, out = wh.handle(
        "POST",
        SCRYER,
        load("scryer_import_complete_outside_library.json"),
        headers(),
        e,
        create=q.create,
        list_requests=q.list_requests,
        anime_root=root,
    )
    assert status == 200 and out["ok"] is True and out["ignored"] is True
    assert "outside" in out["reason"]
    assert q.created == []
    clean(out)


def test_scryer_field_mapping_fallbacks_and_specials(tmp_path):
    root, e = _mapped(tmp_path, "One Pace")
    payload = load("scryer_import_complete.json")
    del payload["title"]["path"]
    action, body = wh.build_request("scryer", payload, e, root)
    assert action == "enqueue" and body["show"] == "One Pace"
    assert body["webhook"]["remote_path"] == "/tv/One Pace/Season 1/One Pace - S01E01.mkv"

    fallback = load("scryer_import_complete.json")
    fallback["file"].pop("primary_path")
    fallback["import"].pop("dest_path")
    fallback["file"]["media_updates"] = [
        {"path": "/tv/One Pace/Season 1/old.mkv", "update_type": "deleted"},
        {"path": "/tv/One Pace/Season 1/created.mkv", "update_type": "created"},
        {"path": "/tv/One Pace/Season 1/modified.mkv", "update_type": "modified"},
    ]
    action, body = wh.build_request("scryer", fallback, e, root)
    assert action == "enqueue" and body["webhook"]["remote_path"] == "/tv/One Pace/Season 1/created.mkv"
    fallback["file"]["media_updates"][1]["update_type"] = "deleted"
    action, body = wh.build_request("scryer", fallback, e, root)
    assert action == "enqueue" and body["webhook"]["remote_path"] == "/tv/One Pace/Season 1/modified.mkv"
    fallback["file"]["media_updates"] = []
    fallback["episode"]["media_file_path"] = "/tv/One Pace/Season 1/episode-fallback.mkv"
    fallback["episodes"] = []
    fallback["media_files"] = [{"path": "/tv/One Pace/Season 1/media-file-fallback.mkv"}]
    action, body = wh.build_request("scryer", fallback, e, root)
    assert action == "enqueue" and body["webhook"]["remote_path"] == "/tv/One Pace/Season 1/episode-fallback.mkv"
    fallback["episode"].pop("media_file_path")
    fallback["file"] = {}
    fallback["import"] = {}
    action, body = wh.build_request("scryer", fallback, e, root)
    assert action == "enqueue" and body["webhook"]["remote_path"] == "/tv/One Pace/Season 1/media-file-fallback.mkv"

    specials = load("scryer_import_complete.json")
    root2, e2 = _mapped(tmp_path / "specials", "Specials Show")
    specials["title"]["path"] = "/tv/Specials Show"
    specials["title"]["name"] = "Specials Show"
    specials["file"]["primary_path"] = "/tv/Specials Show/Specials/Specials Show - S00E05.mkv"
    specials["import"]["dest_path"] = specials["file"]["primary_path"]
    specials["episode"].update(
        {"display": "S00E05", "season_number": "0", "episode_number": "5", "media_file_path": specials["file"]["primary_path"]}
    )
    specials["episodes"] = [dict(specials["episode"])]
    action, body2 = wh.build_request("scryer", specials, e2, root2)
    assert action == "enqueue" and body2["show"] == "Specials Show"
    assert body2["season"] is None and body2["episode_re"] == "(?:[Ss]0*0[Ee]0*(?:5))(?!\\d)"
    rr.validate(body2, root2)


def test_scryer_missing_path_or_episode_is_ignored(tmp_path):
    root, e = _mapped(tmp_path, "One Pace")
    no_episode = load("scryer_import_complete.json")
    no_episode["episodes"] = []
    no_episode.pop("episode")
    no_episode["file"]["primary_path"] = "/tv/One Pace/Season 1/no-episode-number.mkv"
    no_episode["import"]["dest_path"] = no_episode["file"]["primary_path"]
    no_episode["file"]["media_updates"] = []
    no_episode["media_files"] = []
    action, reason = wh.build_request("scryer", no_episode, e, root)
    assert (action, reason) == ("ignored", "missing episode numbers")
    missing = load("scryer_import_complete.json")
    missing["title"].pop("path")
    missing["file"] = {}
    missing.pop("import")
    missing["episode"].pop("media_file_path")
    missing["media_files"] = []
    action, reason = wh.build_request("scryer", missing, e, root)
    assert (action, reason) == ("ignored", "missing title path and file path")


def test_scryer_has_no_anime_hint(tmp_path):
    root, e = _mapped(tmp_path, "One Pace")
    payload = load("scryer_import_complete.json")
    payload["title"]["external_ids"] = {"mal_ids": [123], "anilist_ids": [456]}
    assert wh.is_anime_hint(payload) is False
    q = Queue()
    status, out = wh.handle(
        "POST", SCRYER, payload, headers(), e, create=q.create, list_requests=q.list_requests, anime_root=root
    )
    assert (status, out) == (200, {"ok": True, "id": "new-id-1"})
    assert "hint" not in out


def test_scryer_handle_tokens_methods_body_and_no_token_leak(tmp_path):
    root, e = _mapped(tmp_path, "One Pace")
    q = Queue()
    kw = {"create": q.create, "list_requests": q.list_requests, "anime_root": root}
    test_payload = load("scryer_test.json")
    assert wh.handle("POST", SCRYER + "?token=" + TOKEN, test_payload, {}, e, **kw)[0] == 200
    assert wh.handle("POST", SCRYER, test_payload, headers(), e, **kw)[0] == 200
    missing = wh.handle("POST", SCRYER, test_payload, {}, e, **kw)
    wrong = wh.handle("POST", SCRYER, test_payload, headers("bad"), e, **kw)
    assert missing == (401, {"error": "a token is required"})
    assert wrong == (403, {"error": "wrong token"})
    unset = wh.handle("POST", SCRYER, test_payload, headers(), {}, **kw)
    assert unset == (404, {"error": "no such route"})
    assert wh.handle("GET", SCRYER, test_payload, headers(), e, **kw) == (404, {"error": "no such route"})
    assert wh.handle("PUT", SCRYER, test_payload, headers(), e, **kw) == (404, {"error": "no such route"})
    bad = wh.handle("POST", SCRYER, b"{not json", headers(), e, **kw)
    assert bad == (400, {"error": "invalid JSON"})
    big = wh.handle("POST", SCRYER, b"x" * (wh.BODY_CAP + 1), headers(), e, **kw)
    assert big == (413, {"error": "body too large"})
    for _status, payload in (missing, wrong, unset, bad, big):
        assert TOKEN not in dumped(payload)
    assert q.created == []


def test_scryer_handle_enqueue_dedup_and_conflict_reuse_the_queue(tmp_path):
    root, e = _mapped(tmp_path, "One Pace")
    q = Queue()
    status, out = wh.handle(
        "POST",
        SCRYER,
        load("scryer_import_complete.json"),
        headers(),
        e,
        create=q.create,
        list_requests=q.list_requests,
        anime_root=root,
        now=1700000000.0,
    )
    assert (status, out) == (200, {"ok": True, "id": "new-id-1"})
    assert len(q.created) == 1 and q.created[0]["webhook"]["source"] == "scryer"

    remote = "/tv/One Pace/Season 1/One Pace - S01E01.mkv"
    q2 = Queue([entry("old-scryer", "One Pace", remote, iso(1700000000.0, 3600))])
    status, out = wh.handle(
        "POST",
        SCRYER,
        load("scryer_import_complete.json"),
        headers(),
        e,
        create=q2.create,
        list_requests=q2.list_requests,
        anime_root=root,
        now=1700000000.0,
    )
    assert (status, out) == (200, {"ok": True, "id": "old-scryer"})
    assert q2.created == []

    q3 = Queue()
    q3.conflict = "pending-scryer"
    status, out = wh.handle(
        "POST",
        SCRYER,
        load("scryer_import_complete.json"),
        headers(),
        e,
        create=q3.create,
        list_requests=q3.list_requests,
        anime_root=root,
        now=1700000000.0,
    )
    assert (status, out) == (200, {"ok": True, "id": "pending-scryer"})
    assert len(q3.created) == 1


def test_scryer_ignored_event_logs_one_safe_line_and_sonarr_does_not_log(tmp_path, capsys):
    root, e = _mapped(tmp_path, "Star Quest")
    q = Queue()
    wh.handle(
        "POST",
        "/api/webhook/sonarr",
        load("sonarr_rename.json"),
        headers(),
        env(REMOTE_PATH_MAPPINGS=f"/tv={root}"),
        create=q.create,
        list_requests=q.list_requests,
        anime_root=root,
    )
    assert capsys.readouterr().out == "", "Sonarr ignored events do not log"
    status, out = wh.handle(
        "POST",
        SCRYER + "?token=" + TOKEN,
        load("scryer_rename.json"),
        {},
        e,
        create=q.create,
        list_requests=q.list_requests,
        anime_root=root,
    )
    assert status == 200 and out["ignored"] is True
    log_out = capsys.readouterr().out
    lines = [line for line in log_out.splitlines() if line.strip()]
    assert len(lines) == 1, log_out
    assert "event_type=rename" in lines[0]
    assert "event rename ignored" in lines[0]
    assert TOKEN not in log_out and "?token=" not in log_out
    assert "Renamed one episode file" not in log_out
    clean(out)


def test_scryer_queue_refusal_is_logged_ignored(tmp_path, capsys):
    root, e = _mapped(tmp_path, "One Pace")

    class RefusingQueue(Queue):
        def create(self, body, anime_root=None, now=None):
            raise rr.Refused(400, "show directory not found: One Pace")

    q = RefusingQueue()
    status, out = wh.handle(
        "POST",
        SCRYER,
        load("scryer_import_complete.json"),
        headers(),
        e,
        create=q.create,
        list_requests=q.list_requests,
        anime_root=root,
    )
    assert status == 200 and out == {"ok": True, "ignored": True, "reason": "show directory not found: One Pace"}
    log_out = capsys.readouterr().out
    lines = [line for line in log_out.splitlines() if line.strip()]
    assert len(lines) == 1
    assert "event_type=import_complete" in lines[0] and "show directory not found: One Pace" in lines[0]
    assert TOKEN not in log_out


def test_scryer_request_through_review_server_auth_layer(tmp_path, monkeypatch):
    import review_auth
    import review_requests
    import review_server as rs

    root = str(tmp_path / "anime")
    os.makedirs(os.path.join(root, "One Pace"))
    requests_dir = str(tmp_path / "requests")
    monkeypatch.setenv("ANIME_ROOT", root)
    monkeypatch.setenv("REMOTE_PATH_MAPPINGS", f"/tv={root};/movies={root}")
    monkeypatch.setenv("REQUESTS_DIR", requests_dir)
    monkeypatch.setenv("WEBHOOK_TOKEN", TOKEN)
    monkeypatch.delenv("REVIEW_AUTH", raising=False)
    monkeypatch.setattr(review_requests, "REQUESTS_DIR", requests_dir)
    assert review_auth.role_for("POST", SCRYER, {}) == ("public", None)
    status, out = rs.route(
        "POST",
        SCRYER + "?token=" + TOKEN,
        load("scryer_import_complete.json"),
        None,
        headers={"X-Api-Key": "wrong"},
    )
    assert status == 200 and out["ok"] is True and out.get("id")
    clean(out)
    files = [name for name in os.listdir(requests_dir) if name.endswith(".json")]
    assert len(files) == 1
    with open(os.path.join(requests_dir, files[0]), encoding="utf-8") as f:
        doc = json.load(f)
    assert doc["show"] == "One Pace" and doc["season"] == 1
    assert doc["webhook"]["source"] == "scryer"


def _file_payload_without_display():
    payload = load("scryer_import_complete.json")
    payload["episodes"] = []
    payload["episode"].pop("display", None)
    payload["episode"].pop("season_number", None)
    payload["episode"].pop("episode_number", None)
    path = "/tv/One Pace/Season 1/Episode.mkv"
    payload["episode"]["media_file_path"] = path
    payload["file"]["primary_path"] = path
    payload["import"]["dest_path"] = path
    payload["file"]["media_updates"] = [{"path": path, "update_type": "created"}]
    payload["media_files"] = [{"path": path}]
    return payload


def test_scryer_unusable_paths_return_ignored_through_handle_and_route(tmp_path, monkeypatch, capsys):
    import review_requests
    import review_server as rs

    root, e = _mapped(tmp_path, "One Pace")
    requests_dir = str(tmp_path / "requests")
    monkeypatch.setenv("ANIME_ROOT", root)
    monkeypatch.setenv("REMOTE_PATH_MAPPINGS", f"/tv={root};/movies={root}")
    monkeypatch.setenv("REQUESTS_DIR", requests_dir)
    monkeypatch.setenv("WEBHOOK_TOKEN", TOKEN)
    monkeypatch.delenv("REVIEW_AUTH", raising=False)
    monkeypatch.setattr(review_requests, "REQUESTS_DIR", requests_dir)
    q = Queue()
    for bad in ("\x00", "\ud800"):
        payload = load("scryer_import_complete.json")
        payload["title"]["path"] = "/tv/One Pace" + bad
        status, out = wh.handle(
            "POST",
            SCRYER,
            payload,
            headers(),
            e,
            create=q.create,
            list_requests=q.list_requests,
            anime_root=root,
        )
        assert status == 200 and out["ignored"] is True
        assert "outside" in out["reason"] or "unusable" in out["reason"]
        assert q.created == []
        clean(out)

        file_payload = load("scryer_import_complete.json")
        file_payload["title"].pop("path")
        bad_file = "/tv/One Pace/Season 1/bad" + bad + ".mkv"
        file_payload["file"]["primary_path"] = bad_file
        file_payload["import"]["dest_path"] = bad_file
        file_payload["file"]["media_updates"] = [{"path": bad_file, "update_type": "created"}]
        file_payload["media_files"] = [{"path": bad_file}]
        file_payload["episode"]["media_file_path"] = bad_file
        status, out = wh.handle(
            "POST",
            SCRYER,
            file_payload,
            headers(),
            e,
            create=q.create,
            list_requests=q.list_requests,
            anime_root=root,
        )
        assert status == 200 and out["ignored"] is True
        assert "outside" in out["reason"] or "unusable" in out["reason"]
        assert q.created == []
        clean(out)

        status, out = rs.route("POST", SCRYER + "?token=" + TOKEN, payload, None)
        assert status == 200 and out["ignored"] is True
        assert "outside" in out["reason"] or "unusable" in out["reason"]
        clean(out)
    log_out = capsys.readouterr().out
    assert "/tv/One Pace" not in log_out
    assert "\x00" not in log_out and "\ud800" not in log_out


def test_sonarr_nul_path_is_ignored_regression(tmp_path):
    root, e = _mapped(tmp_path, "One Pace")
    payload = load("sonarr_download.json")
    payload["series"]["path"] = "/tv/One Pace\x00bad"
    action, reason = wh.build_request("sonarr", payload, e, root)
    assert (action, reason) == ("ignored", "series path outside anime library")
    q = Queue()
    status, out = wh.handle(
        "POST",
        "/api/webhook/sonarr",
        payload,
        headers(),
        e,
        create=q.create,
        list_requests=q.list_requests,
        anime_root=root,
    )
    assert status == 200 and out == {"ok": True, "ignored": True, "reason": "series path outside anime library"}
    assert q.created == []
    clean(out)


def test_scryer_long_digit_numbers_are_ignored_not_crashing(tmp_path, monkeypatch):
    import review_requests
    import review_server as rs

    root, e = _mapped(tmp_path, "One Pace")
    requests_dir = str(tmp_path / "requests")
    monkeypatch.setenv("ANIME_ROOT", root)
    monkeypatch.setenv("REMOTE_PATH_MAPPINGS", f"/tv={root};/movies={root}")
    monkeypatch.setenv("REQUESTS_DIR", requests_dir)
    monkeypatch.setenv("WEBHOOK_TOKEN", TOKEN)
    monkeypatch.delenv("REVIEW_AUTH", raising=False)
    monkeypatch.setattr(review_requests, "REQUESTS_DIR", requests_dir)
    q = Queue()
    payloads = []
    for key in ("season_number", "episode_number"):
        bad = _file_payload_without_display()
        bad["episode"]["season_number"] = "1"
        bad["episode"]["episode_number"] = "1"
        bad["episode"][key] = "1" * 5000
        payloads.append(bad)
    path_bad = _file_payload_without_display()
    bad_path = "/tv/One Pace/S" + "1" * 5000 + "E1.mkv"
    path_bad["file"]["primary_path"] = bad_path
    path_bad["import"]["dest_path"] = bad_path
    path_bad["file"]["media_updates"] = [{"path": bad_path, "update_type": "created"}]
    path_bad["media_files"] = [{"path": bad_path}]
    path_bad["episode"]["media_file_path"] = bad_path
    payloads.append(path_bad)
    for payload in payloads:
        action, reason = wh.build_request("scryer", payload, e, root)
        assert (action, reason) == ("ignored", "missing episode numbers")
        status, out = wh.handle(
            "POST",
            SCRYER,
            payload,
            headers(),
            e,
            create=q.create,
            list_requests=q.list_requests,
            anime_root=root,
        )
        assert status == 200 and out == {"ok": True, "ignored": True, "reason": "missing episode numbers"}
        assert q.created == []
        clean(out)
    status, out = rs.route("POST", SCRYER + "?token=" + TOKEN, payloads[0], None)
    assert status == 200 and out == {"ok": True, "ignored": True, "reason": "missing episode numbers"}


def test_malformed_path_and_episode_fields_do_not_escape(tmp_path):
    root, e = _mapped(tmp_path, "One Pace")
    q = Queue()
    kw = {"environ": e, "create": q.create, "list_requests": q.list_requests, "anime_root": root}
    base = load("scryer_import_complete.json")
    probes = []
    for field in ("title", "file", "import", "episode", "episodes"):
        for value in ([], 7, None, True):
            payload = copy.deepcopy(base)
            payload[field] = value
            probes.append(payload)
    for section, key in (
        ("title", "path"),
        ("file", "primary_path"),
        ("file", "media_updates"),
        ("import", "dest_path"),
        ("episode", "media_file_path"),
        ("episode", "display"),
        ("episode", "season_number"),
        ("episode", "episode_number"),
    ):
        for value in ([], 7, None, True):
            payload = copy.deepcopy(base)
            payload[section][key] = value
            probes.append(payload)
    long_path = copy.deepcopy(base)
    long_path["title"]["path"] = "/" + "a" * 10000
    probes.append(long_path)
    long_event = copy.deepcopy(base)
    long_event["event_type"] = "x" * 5000
    probes.append(long_event)
    for payload in probes:
        status, out = wh.handle("POST", SCRYER, payload, headers(), **kw)
        assert status == 200 and isinstance(out, dict)
    for route, payload, mutate in (
        ("/api/webhook/sonarr", load("sonarr_download.json"), lambda p, v: p["series"].__setitem__("path", v)),
        ("/api/webhook/radarr", load("radarr_download.json"), lambda p, v: p["movie"].__setitem__("folderPath", v)),
    ):
        for value in ([1], 7, True):
            current = copy.deepcopy(payload)
            mutate(current, value)
            status, out = wh.handle("POST", route, current, headers(), **kw)
            assert status == 200 and out.get("ignored") is True


def _webhook_server_env(monkeypatch, tmp_path, root):
    import review_requests

    requests_dir = str(tmp_path / "requests")
    monkeypatch.setenv("ANIME_ROOT", root)
    monkeypatch.setenv("REMOTE_PATH_MAPPINGS", f"/tv={root};/movies={root}")
    monkeypatch.setenv("REQUESTS_DIR", requests_dir)
    monkeypatch.setenv("WEBHOOK_TOKEN", TOKEN)
    monkeypatch.delenv("REVIEW_AUTH", raising=False)
    monkeypatch.setattr(review_requests, "REQUESTS_DIR", requests_dir)
    monkeypatch.setattr(review_requests, "create", lambda body, anime_root=None, now=None: (201, {"id": "fake-id"}))
    monkeypatch.setattr(review_requests, "list_requests", lambda: [])


def test_deeply_nested_json_returns_400_on_all_routes(tmp_path, monkeypatch):
    import review_server as rs

    root, e = _mapped(tmp_path, "One Pace")
    _webhook_server_env(monkeypatch, tmp_path, root)
    deep = b'{"event_type":' + b"[" * 10000 + b"0" + b"]" * 10000 + b"}"
    q = Queue()
    for route in (SCRYER, "/api/webhook/sonarr", "/api/webhook/radarr"):
        status, out = wh.handle(
            "POST", route, deep, headers(), e, create=q.create, list_requests=q.list_requests, anime_root=root
        )
        assert (status, out) == (400, {"error": "invalid JSON"})
        status, out = rs.route("POST", route + "?token=" + TOKEN, deep, None)
        assert (status, out) == (400, {"error": "invalid JSON"})
    assert q.created == []


def test_unusable_payload_guard_returns_ignored_and_logs_class_only(tmp_path, monkeypatch, capsys):
    import review_server as rs

    root, e = _mapped(tmp_path, "One Pace")
    _webhook_server_env(monkeypatch, tmp_path, root)
    q = Queue()
    payloads = []
    for value in (True, 1):
        payload = copy.deepcopy(load("sonarr_download.json"))
        payload["episodeFiles"] = value
        payloads.append(payload)
        status, out = wh.handle(
            "POST",
            "/api/webhook/sonarr",
            payload,
            headers(),
            e,
            create=q.create,
            list_requests=q.list_requests,
            anime_root=root,
        )
        assert (status, out) == (200, {"ok": True, "ignored": True, "reason": "unusable payload"})
        assert q.created == []
    log_out = capsys.readouterr().out
    lines = [line for line in log_out.splitlines() if line.strip()]
    assert len(lines) == 2
    for line in lines:
        assert "sonarr" in line and "TypeError" in line
        assert "not iterable" not in line
    assert TOKEN not in log_out and "/tv/One Pace" not in log_out
    status, out = rs.route("POST", "/api/webhook/sonarr?token=" + TOKEN, payloads[0], None)
    assert (status, out) == (200, {"ok": True, "ignored": True, "reason": "unusable payload"})
    route_log = capsys.readouterr().out
    assert "sonarr" in route_log and "TypeError" in route_log
    assert TOKEN not in route_log and "episodeFiles" not in route_log


def _set_scryer_path(payload, path):
    payload["file"]["primary_path"] = path
    payload["import"]["dest_path"] = path
    payload["file"]["media_updates"] = [{"path": path, "update_type": "created"}]
    payload["media_files"] = [{"path": path}]
    if isinstance(payload.get("episode"), dict):
        payload["episode"]["media_file_path"] = path


def test_scryer_valid_paths_with_long_ids_and_dates_enqueue(tmp_path):
    root, e = _mapped(tmp_path, "One Pace")
    date_case = load("scryer_import_complete.json")
    date_path = "/tv/One Pace/Season 1/One Pace - S01E01 - 20240101.mkv"
    _set_scryer_path(date_case, date_path)
    action, body = wh.build_request("scryer", date_case, e, root)
    assert action == "enqueue" and body["show"] == "One Pace"
    assert body["season"] == 1 and body["episode_re"] == r"(?:[Ee]0*(?:1))(?!\d)"
    assert body["webhook"]["remote_path"] == date_path

    display_case = load("scryer_import_complete.json")
    display_path = "/tv/One Pace/Season 1/20240101.mkv"
    _set_scryer_path(display_case, display_path)
    display_case["episodes"] = []
    display_case["episode"]["display"] = "S01E01 - 20240101"
    action, body = wh.build_request("scryer", display_case, e, root)
    assert action == "enqueue" and body["season"] == 1
    assert body["episode_re"] == r"(?:[Ee]0*(?:1))(?!\d)"

    id_case = load("scryer_import_complete.json")
    id_path = "/tv/One Pace/Season 1/One Pace - S01E01 - 1234567.mkv"
    _set_scryer_path(id_case, id_path)
    action, body = wh.build_request("scryer", id_case, e, root)
    assert action == "enqueue" and body["season"] == 1
    assert body["episode_re"] == r"(?:[Ee]0*(?:1))(?!\d)"

    movie_case = load("scryer_movie_import.json")
    movie_path = "/movies/Moon Harbor (2020)/Moon Harbor (2020) - 20240101.mkv"
    _set_scryer_path(movie_case, movie_path)
    action, body = wh.build_request("scryer", movie_case, e, root)
    assert action == "enqueue" and body["show"] == "Moon Harbor (2020)"
    assert body["season"] is None and body["episode_re"] is None
    assert body["webhook"]["remote_path"] == movie_path

    os.makedirs(os.path.join(root, "One Pace 20240101"))
    folder_case = load("scryer_import_complete.json")
    folder_case["title"]["path"] = "/tv/One Pace 20240101"
    folder_path = "/tv/One Pace 20240101/Season 1/One Pace 20240101 - S01E01.mkv"
    _set_scryer_path(folder_case, folder_path)
    action, body = wh.build_request("scryer", folder_case, e, root)
    assert action == "enqueue" and body["show"] == "One Pace 20240101"
    assert body["season"] == 1 and body["episode_re"] == r"(?:[Ee]0*(?:1))(?!\d)"


def test_queue_write_failures_return_500_and_log_class_only(tmp_path, monkeypatch, capsys):
    import review_requests
    import review_server as rs

    root = str(tmp_path / "anime")
    os.makedirs(os.path.join(root, "One Pace"))
    os.makedirs(os.path.join(root, "Akira (1988)"))
    queue_file = tmp_path / "queue-is-a-file"
    queue_file.write_text("not a directory")
    monkeypatch.setenv("ANIME_ROOT", root)
    monkeypatch.setenv("REMOTE_PATH_MAPPINGS", f"/tv={root};/movies={root}")
    monkeypatch.setenv("REQUESTS_DIR", str(queue_file))
    monkeypatch.setenv("WEBHOOK_TOKEN", TOKEN)
    monkeypatch.delenv("REVIEW_AUTH", raising=False)
    monkeypatch.setattr(review_requests, "REQUESTS_DIR", str(queue_file))
    payloads = (
        (SCRYER, load("scryer_import_complete.json")),
        ("/api/webhook/sonarr", load("sonarr_download.json")),
        ("/api/webhook/radarr", load("radarr_download.json")),
    )
    for route, payload in payloads:
        status, out = rs.route("POST", route + "?token=" + TOKEN, payload, None)
        assert (status, out) == (500, {"ok": False, "error": "queue unavailable"})
        assert TOKEN not in dumped(out)
    log_out = capsys.readouterr().out
    lines = [line for line in log_out.splitlines() if line.strip()]
    assert len(lines) == 3
    for source, line in zip(("scryer", "sonarr", "radarr"), lines, strict=True):
        assert source in line and "FileExistsError" in line
        assert TOKEN not in line and str(queue_file) not in line

    for exc_type in (OSError, PermissionError):

        def fail_create(body, anime_root=None, now=None, _exc_type=exc_type):
            raise _exc_type("secret queue message " + TOKEN + " /private/path")

        monkeypatch.setattr(review_requests, "create", fail_create)
        monkeypatch.setattr(review_requests, "list_requests", lambda: [])
        for route, payload in payloads:
            status, out = rs.route("POST", route + "?token=" + TOKEN, payload, None)
            assert (status, out) == (500, {"ok": False, "error": "queue unavailable"})
            assert TOKEN not in dumped(out)
        log_out = capsys.readouterr().out
        lines = [line for line in log_out.splitlines() if line.strip()]
        assert len(lines) == 3
        for source, line in zip(("scryer", "sonarr", "radarr"), lines, strict=True):
            assert source in line and exc_type.__name__ in line
            assert TOKEN not in line and "secret queue message" not in line and "/private/path" not in line

    for exc_type in (KeyboardInterrupt, SystemExit):

        def raise_base(body, anime_root=None, now=None, _exc_type=exc_type):
            raise _exc_type()

        with pytest.raises(exc_type):
            wh.handle(
                "POST",
                SCRYER,
                load("scryer_import_complete.json"),
                headers(),
                {"WEBHOOK_TOKEN": TOKEN, "ANIME_ROOT": root, "REMOTE_PATH_MAPPINGS": f"/tv={root};/movies={root}"},
                create=raise_base,
                list_requests=lambda: [],
                anime_root=root,
            )


def _base_webhooks_module():
    src = subprocess.check_output(["git", "show", "b925a96:review_webhooks.py"], cwd=REPO, text=True)
    mod = types.ModuleType("base_review_webhooks")
    mod.__file__ = os.path.join(REPO, "review_webhooks.py")
    exec(compile(src, "b925a96:review_webhooks.py", "exec"), mod.__dict__)
    return mod


def _differential_fixtures():
    names = (
        "radarr_download.json",
        "radarr_test.json",
        "radarr_v6_download.json",
        "sonarr_download.json",
        "sonarr_health.json",
        "sonarr_rename.json",
        "sonarr_test.json",
        "sonarr_upgrade.json",
        "sonarr_v5_download.json",
        "sonarr_v5_upgrade.json",
    )
    return [(name, "radarr" if name.startswith("radarr") else "sonarr", load(name)) for name in names]


def _differential_corpus():
    cases = []
    long_run = "1" * 5000

    def add(label, source, base_fixture, mutate):
        payload = copy.deepcopy(load(base_fixture))
        mutate(payload)
        cases.append((label, source, payload))

    add(
        "sonarr_unicode_digits",
        "sonarr",
        "sonarr_download.json",
        lambda p: p["episodeFiles"][0].__setitem__("relativePath", "S\u0660\u0661E\u0660\u0661.mkv"),
    )
    add(
        "sonarr_long_no_sxxeyy_with_episodes",
        "sonarr",
        "sonarr_download.json",
        lambda p: p["episodeFiles"][0].__setitem__("relativePath", "Season 1/" + long_run + ".mkv"),
    )
    add(
        "sonarr_trailing_long_run",
        "sonarr",
        "sonarr_download.json",
        lambda p: p["episodeFiles"][0].__setitem__("relativePath", "S01E01 - " + long_run),
    )
    add(
        "sonarr_series_path_long_run",
        "sonarr",
        "sonarr_download.json",
        lambda p: p["series"].__setitem__("path", "/tv/One Pace/" + long_run),
    )
    add(
        "sonarr_overlong_season_path",
        "sonarr",
        "sonarr_download.json",
        lambda p: (p["episodeFiles"][0].__setitem__("relativePath", "S" + long_run + "E1.mkv"), p.update({"episodes": []})),
    )
    add(
        "sonarr_overlong_episode_path",
        "sonarr",
        "sonarr_download.json",
        lambda p: (p["episodeFiles"][0].__setitem__("relativePath", "S01E01E" + long_run), p.update({"episodes": []})),
    )
    add(
        "sonarr_legacy_numbers",
        "sonarr",
        "sonarr_download.json",
        lambda p: (
            p.__setitem__("episodeFiles", [{"relativePath": "no-number.mkv", "path": "/tv/One Pace/no-number.mkv"}]),
            p.__setitem__(
                "episodes",
                [
                    {"seasonNumber": 1, "episodeNumber": 1000000},
                    {"seasonNumber": 1, "episodeNumber": -1},
                    {"seasonNumber": 1, "episodeNumber": 1},
                    {"seasonNumber": 1, "episodeNumber": 1},
                ],
            ),
        ),
    )
    add(
        "sonarr_padded_season_episode",
        "sonarr",
        "sonarr_download.json",
        lambda p: (p["episodeFiles"][0].__setitem__("relativePath", "S0000001E01.mkv"), p.update({"episodes": []})),
    )
    add(
        "sonarr_relative_path_int",
        "sonarr",
        "sonarr_download.json",
        lambda p: p["episodeFiles"][0].__setitem__("relativePath", 7),
    )
    add("sonarr_series_path_int", "sonarr", "sonarr_download.json", lambda p: p["series"].__setitem__("path", 7))
    add("sonarr_empty", "sonarr", "sonarr_download.json", lambda p: p.clear())
    add("sonarr_missing_series", "sonarr", "sonarr_download.json", lambda p: p.pop("series"))
    add("sonarr_empty_series_path", "sonarr", "sonarr_download.json", lambda p: p["series"].__setitem__("path", ""))
    add(
        "sonarr_empty_files_episodes",
        "sonarr",
        "sonarr_download.json",
        lambda p: (p.__setitem__("episodeFiles", []), p.__setitem__("episodes", [])),
    )
    add("sonarr_event_rename", "sonarr", "sonarr_download.json", lambda p: p.__setitem__("eventType", "Rename"))
    add("sonarr_event_test", "sonarr", "sonarr_download.json", lambda p: p.__setitem__("eventType", "Test"))
    add("sonarr_episode_files_true", "sonarr", "sonarr_download.json", lambda p: p.__setitem__("episodeFiles", True))

    add(
        "radarr_folder_long_run",
        "radarr",
        "radarr_download.json",
        lambda p: p["movie"].__setitem__("folderPath", "/movies/Akira (1988)/" + long_run),
    )
    add(
        "radarr_movie_file_long_run",
        "radarr",
        "radarr_download.json",
        lambda p: p["movieFile"].__setitem__("path", "/movies/Akira (1988)/" + long_run + ".mkv"),
    )
    add(
        "radarr_movie_file_sxxeyy_long_run",
        "radarr",
        "radarr_download.json",
        lambda p: p["movieFile"].__setitem__("path", "/movies/Akira (1988)/S" + long_run + "E1.mkv"),
    )
    add("radarr_movie_file_int", "radarr", "radarr_download.json", lambda p: p["movieFile"].__setitem__("path", 7))
    add("radarr_folder_int", "radarr", "radarr_download.json", lambda p: p["movie"].__setitem__("folderPath", 7))
    add("radarr_empty", "radarr", "radarr_download.json", lambda p: p.clear())
    add("radarr_missing_movie", "radarr", "radarr_download.json", lambda p: p.pop("movie"))
    add("radarr_empty_folder", "radarr", "radarr_download.json", lambda p: p["movie"].__setitem__("folderPath", ""))
    add("radarr_missing_file", "radarr", "radarr_download.json", lambda p: p.pop("movieFile"))
    add("radarr_event_rename", "radarr", "radarr_download.json", lambda p: p.__setitem__("eventType", "Rename"))
    add("radarr_event_test", "radarr", "radarr_download.json", lambda p: p.__setitem__("eventType", "Test"))
    return cases


def test_sonarr_radarr_match_base_b925a96_on_non_raising_inputs(tmp_path):
    base = _base_webhooks_module()
    root, e = _mapped(tmp_path, "One Pace")
    os.makedirs(os.path.join(root, "Akira (1988)"), exist_ok=True)
    q = Queue()
    fixtures = _differential_fixtures()
    for label, source, payload in fixtures + _differential_corpus():
        try:
            expected = base.build_request(source, copy.deepcopy(payload), e, root)
        except Exception:
            status, out = wh.handle(
                "POST",
                "/api/webhook/" + source,
                copy.deepcopy(payload),
                headers(),
                e,
                create=q.create,
                list_requests=q.list_requests,
                anime_root=root,
            )
            assert status == 200 and isinstance(out, dict), label
            continue
        actual = wh.build_request(source, copy.deepcopy(payload), e, root)
        assert actual == expected, label
    for name, source, payload in fixtures:
        bq, hq = Queue(), Queue()
        base_out = base.handle(
            "POST",
            "/api/webhook/" + source,
            copy.deepcopy(payload),
            headers(),
            e,
            create=bq.create,
            list_requests=bq.list_requests,
            anime_root=root,
            now=1700000000.0,
        )
        head_out = wh.handle(
            "POST",
            "/api/webhook/" + source,
            copy.deepcopy(payload),
            headers(),
            e,
            create=hq.create,
            list_requests=hq.list_requests,
            anime_root=root,
            now=1700000000.0,
        )
        assert head_out == base_out and hq.created == bq.created, name


def test_malformed_fields_through_handle_and_route_never_raise(tmp_path, monkeypatch):
    import review_server as rs

    root, e = _mapped(tmp_path, "One Pace")
    _webhook_server_env(monkeypatch, tmp_path, root)
    q = Queue()
    sources = (
        ("sonarr", "/api/webhook/sonarr", load("sonarr_download.json"), ("series", "episodes", "episodeFiles", "episodeFile")),
        ("radarr", "/api/webhook/radarr", load("radarr_download.json"), ("movie", "movieFile")),
        (
            "scryer",
            SCRYER,
            load("scryer_import_complete.json"),
            ("title", "file", "import", "episode", "episodes", "media_files"),
        ),
    )
    cases = []
    for _source, route, base, specific in sources:
        for field in ("season", "episode", "series", "title", "file", *specific):
            for value in ([], True, 7, None):
                payload = copy.deepcopy(base)
                payload[field] = value
                cases.append((route, payload))
        for field, value in (("event_type", "x" * 5000),):
            payload = copy.deepcopy(base)
            payload[field] = value
            cases.append((route, payload))
        long_path = copy.deepcopy(base)
        if route == "/api/webhook/sonarr":
            long_path["episodeFiles"][0]["relativePath"] = "S" + "1" * 5000 + "E1.mkv"
            long_path["episodeFiles"][0]["path"] = "/tv/One Pace/S" + "1" * 5000 + "E1.mkv"
        elif route == "/api/webhook/radarr":
            long_path["movieFile"]["path"] = "/movies/Akira (1988)/S" + "1" * 5000 + "E1.mkv"
        else:
            path = "/tv/One Pace/S" + "1" * 5000 + "E1.mkv"
            long_path["file"]["primary_path"] = path
            long_path["import"]["dest_path"] = path
            long_path["file"]["media_updates"] = [{"path": path, "update_type": "created"}]
            long_path["media_files"] = [{"path": path}]
            long_path["episode"]["media_file_path"] = path
        cases.append((route, long_path))
        big_path = copy.deepcopy(base)
        if route == "/api/webhook/sonarr":
            big_path["series"]["path"] = "/" + "a" * 10000
        elif route == "/api/webhook/radarr":
            big_path["movie"]["folderPath"] = "/" + "a" * 10000
        else:
            big_path["title"]["path"] = "/" + "a" * 10000
        cases.append((route, big_path))
    for route, payload in cases:
        status, out = wh.handle(
            "POST", route, payload, headers(), e, create=q.create, list_requests=q.list_requests, anime_root=root
        )
        assert status == 200 and isinstance(out, dict)
        status, out = rs.route("POST", route + "?token=" + TOKEN, payload, None)
        assert status == 200 and isinstance(out, dict)
