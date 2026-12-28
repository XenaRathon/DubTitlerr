"""POST /api/restore: the same user role and CSRF protection as every other decision write."""

import pytest

import decisions
import review_auth
import review_server as rs

pytestmark = pytest.mark.real_accounts
CSRF = {"X-DubTitlerr-Request": "1"}


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("CONFIG_DIR", str(tmp_path / "config"))
    monkeypatch.setenv("REVIEW_TOKEN", "restore-key")
    monkeypatch.delenv("REVIEW_AUTH", raising=False)
    monkeypatch.setattr(review_auth, "SCRYPT_N", 2**4)
    ddir = tmp_path / "decisions"
    ddir.mkdir()
    monkeypatch.setattr(decisions, "DECISIONS_DIR", str(ddir))
    ep1 = str(tmp_path / "media" / "Show" / "Season 1" / "Show - S01E01")
    ep2 = str(tmp_path / "media" / "Show" / "Season 1" / "Show - S01E02")
    monkeypatch.setattr(rs, "show_for", lambda p: "Show")
    known = {ep1, ep2}

    def resolve(stem):
        return stem if stem in known else None

    monkeypatch.setattr(rs, "_resolve", resolve)
    monkeypatch.setattr(rs, "_QUEUE_CACHE", {})
    monkeypatch.setattr(rs, "known_stems", lambda: sorted(known))
    review_auth.create_user("root", "admin", "admin password")
    review_auth.create_user("alice", "user", "user password!")
    return {"ddir": ddir, "ep1": ep1, "ep2": ep2}


def _session(name):
    return {"Cookie": f"dubtitlerr_session={review_auth.sessions().create(name, False)}", **CSRF}


def _with_removal(env, ep):
    store = decisions.record({}, "sing along", "Sing along.", "remove", episode=ep, line_start=0.0, line_end=2.0, reason="lyrics")
    assert decisions.save(store, "Show", str(env["ddir"]))
    return decisions.removal_id(decisions.removals_for(store, ep)[0])


def test_the_restore_route_needs_the_user_role(env):
    assert review_auth.ROUTE_ROLES[("POST", "/api/restore")] == "user"
    rid = _with_removal(env, env["ep1"])
    assert rs.route("POST", "/api/restore", {"stem": env["ep1"], "id": rid}, None)[0] == 401
    assert rs.route(
        "POST", "/api/restore", {"stem": env["ep1"], "id": rid}, None, headers={"Cookie": _session("alice")["Cookie"]}
    ) == (
        403,
        {"error": "cross-site request refused"},
    )
    assert rs.route("POST", "/api/restore", {"stem": env["ep1"], "id": rid}, None, headers=_session("alice")) == (
        200,
        {"restored": True, "show": "Show", "id": rid},
    )


def test_unknown_episode_another_episodes_removal_and_a_stale_restore_change_nothing(env):
    rid1 = _with_removal(env, env["ep1"])
    assert rs.route("POST", "/api/restore", {"stem": "/nope", "id": rid1}, None, headers=_session("alice")) == (
        200,
        {"error": "unknown episode"},
    )
    wrong_episode = rs.route("POST", "/api/restore", {"stem": env["ep2"], "id": rid1}, None, headers=_session("alice"))
    assert wrong_episode[0] == 200 and wrong_episode[1].get("error"), wrong_episode
    store = decisions.load("Show", str(env["ddir"]))
    assert len(decisions.removals_for(store, env["ep1"])) == 1
    assert decisions.restores_for(store, env["ep1"]) == []

    first = rs.route("POST", "/api/restore", {"stem": env["ep1"], "id": rid1}, None, headers=_session("alice"))
    assert first == (200, {"restored": True, "show": "Show", "id": rid1}), first
    before = decisions.load("Show", str(env["ddir"]))
    repeated = rs.route("POST", "/api/restore", {"stem": env["ep1"], "id": rid1}, None, headers=_session("alice"))
    assert repeated[0] == 200 and repeated[1].get("error"), repeated
    stale = rs.route("POST", "/api/restore", {"stem": env["ep1"], "id": "not-a-stored-id"}, None, headers=_session("alice"))
    assert stale[0] == 200 and stale[1].get("error"), stale
    assert decisions.load("Show", str(env["ddir"])) == before
