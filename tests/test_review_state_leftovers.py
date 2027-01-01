"""Follow-ups from the data-safety reviews: #432 (review store) and #427 (state tool)."""

import hashlib
import json
import os
import stat

import pytest

import common
import decisions
import review_server
import state_store
import unresolved
from tools import reapply_glossary, reopen_for_signs

# --- #432: an unusable decisions directory is a refusal, not a traceback -------------------------------------------------

_LINE = "Shared alpha line"


def _queued_episode(folder, name):
    folder.mkdir(parents=True, exist_ok=True)
    stem = str(folder / name)
    with open(stem + review_server.CONF_SUFFIX, "w") as f:
        json.dump([{"start": 1.0, "end": 2.0, "text": _LINE}], f)
    unresolved.record(stem, "repair_applied", "accepted", original_text=_LINE, proposed_text="Shared ALFA line")
    return stem


def _server(tmp_path, monkeypatch, stems, show_for=lambda _s: "Show"):
    """The server over ``stems``; returns the token a write request needs."""
    monkeypatch.setattr(review_server, "TOKEN_DIR", str(tmp_path))
    monkeypatch.setattr(review_server, "ROOTS", [str(tmp_path)])
    monkeypatch.setattr(review_server, "known_stems", lambda *a, **k: list(stems))
    monkeypatch.setattr(review_server, "_QUEUE_CACHE", {})
    monkeypatch.setattr(review_server, "show_for", show_for)
    return review_server.resolve_token(str(tmp_path))


def _loop(tmp_path):
    ddir = tmp_path / "decisions"
    ddir.symlink_to(ddir)
    return ddir


_WRITE_REQUESTS = {
    "decide-batch": ("/api/decide", {"decisions": [{"index": 0, "verdict": "accept"}]}),
    "lines": ("/api/lines", {"decisions": [{"index": 0, "verdict": "correct", "text": "Shared omega line"}]}),
    "declare": ("/api/declare", {}),
    "restore": ("/api/restore", {"id": "nothing"}),
    "discard": ("/api/discard", {"id": "nothing"}),
}


@pytest.mark.parametrize("name", sorted(_WRITE_REQUESTS))
def test_a_looping_decisions_directory_is_refused_cleanly(tmp_path, monkeypatch, name):
    stem = _queued_episode(tmp_path / "Show" / "Season 1", "e01")
    token = _server(tmp_path, monkeypatch, [stem])
    monkeypatch.setattr(decisions, "DECISIONS_DIR", str(_loop(tmp_path)))
    path, body = _WRITE_REQUESTS[name]

    status, payload = review_server.route("POST", path, {"stem": stem, **body}, token)

    assert status == 200
    assert "could not be locked" in payload["error"], payload
    assert [e["resolved"] for e in unresolved.items(stem)] == [False]


def test_opening_an_episode_whose_record_cannot_be_saved_is_refused_cleanly(tmp_path, monkeypatch):
    """The classic "/" page calls handle_episode itself, not through route_full."""
    stem = _queued_episode(tmp_path / "Show" / "Season 1", "e01")
    _server(tmp_path, monkeypatch, [stem])
    monkeypatch.setattr(decisions, "DECISIONS_DIR", str(_loop(tmp_path)))
    real = review_server._record_snapshot
    monkeypatch.setattr(review_server, "_record_snapshot", lambda *a, **k: (*real(*a, **k)[:3], True))

    assert "could not be locked" in review_server.handle_episode(stem)["error"]
    assert "could not be locked" in review_server.render_page(stem)


def test_an_unreadable_decisions_directory_is_refused_cleanly(tmp_path, monkeypatch):
    if os.geteuid() == 0:
        pytest.skip("permission check needs a non-root user")
    stem = _queued_episode(tmp_path / "Show" / "Season 1", "e01")
    token = _server(tmp_path, monkeypatch, [stem])
    ddir = tmp_path / "decisions"
    ddir.mkdir()
    monkeypatch.setattr(decisions, "DECISIONS_DIR", str(ddir))
    path, body = _WRITE_REQUESTS["decide-batch"]
    os.chmod(ddir, 0o000)
    try:
        status, payload = review_server.route("POST", path, {"stem": stem, **body}, token)
    finally:
        os.chmod(ddir, 0o755)

    assert status == 200
    assert "could not be locked" in payload["error"], payload
    assert [e["resolved"] for e in unresolved.items(stem)] == [False]


def test_one_show_that_cannot_be_locked_does_not_hide_the_others_on_the_shared_page(tmp_path, monkeypatch):
    stems = [_queued_episode(tmp_path / show / "Season 1", ep) for show in ("Alpha", "Beta") for ep in (f"{show}1", f"{show}2")]
    token = _server(tmp_path, monkeypatch, stems, show_for=lambda s: os.path.basename(os.path.dirname(os.path.dirname(s))))
    ddir = tmp_path / "decisions"
    (ddir / "Beta.json.lock").mkdir(parents=True)  # a directory where the lock file goes: Beta cannot be locked
    monkeypatch.setattr(decisions, "DECISIONS_DIR", str(ddir))
    rows = review_server.route("GET", "/api/shared", {}, token)[1]["pairs"]
    assert sorted(r["show"] for r in rows) == ["Alpha", "Beta"]

    status, payload = review_server.route(
        "POST", "/api/shared", {"decisions": [{"id": r["id"], "verdict": "accept"} for r in rows]}, token
    )

    assert status == 200
    assert payload["saved"] == 1, payload
    assert "could not be locked" in payload["errors"][0]["error"], payload
    assert [e["resolved"] for stem in stems for e in unresolved.items(stem)] == [True, True, False, False]


def test_the_command_line_review_reports_an_unusable_decisions_directory(tmp_path, monkeypatch, capsys):
    stem = _queued_episode(tmp_path / "Show" / "Season 1", "e01")
    monkeypatch.setattr(decisions, "DECISIONS_DIR", str(_loop(tmp_path)))
    monkeypatch.setattr(unresolved, "show_for", lambda _s: "Show")

    stored = unresolved._record_verdict(stem, unresolved.items(stem)[0], "k", "")

    assert stored is False
    assert "NOT SAVED" in capsys.readouterr().out


def test_an_oserror_from_inside_the_locked_block_is_not_relabelled(tmp_path):
    with pytest.raises(FileNotFoundError), decisions.locked("Show", str(tmp_path)):
        raise FileNotFoundError("from the caller's own work")


# --- #432: the queue lock file is group-writable whatever the umask -------------------------------------------------------


def test_the_queue_lock_file_gets_the_sidecar_mode_under_a_restrictive_umask(tmp_path):
    stem = str(tmp_path / "ep")
    old = os.umask(0o077)
    try:
        assert unresolved.record(stem, "repair", "llm_empty", original_text="x")
    finally:
        os.umask(old)

    assert stat.S_IMODE(os.stat(unresolved.path_for(stem) + ".lock").st_mode) == common.SIDECAR_MODE


def test_a_lock_file_owned_by_someone_else_is_still_locked(tmp_path, monkeypatch, capsys):
    """fchmod is refused for a non-owner; that must not drop the writer into the unlocked path."""

    def _refuse(*_a):
        raise PermissionError("not the owner")

    stem = str(tmp_path / "ep")
    os.close(os.open(unresolved.path_for(stem) + ".lock", os.O_CREAT, 0o600))
    monkeypatch.setattr(os, "fchmod", _refuse)

    assert unresolved.record(stem, "repair", "llm_empty", original_text="x")
    assert "without the queue lock" not in capsys.readouterr().err


# --- #427: export's dry run says what the real run will do -----------------------------------------------------------------


def _exportable(tmp_path, capsys):
    folder = tmp_path / "library" / "Show" / "Season 1"
    folder.mkdir(parents=True)
    (folder / "Ep01.mkv").write_bytes(b"video")
    sidecar = folder / "Ep01.dubtitles.words.json"
    sidecar.write_text("{}")
    db = tmp_path / "state.db"
    assert state_store.main(["--db", str(db), "import", str(tmp_path / "library"), "--apply"]) == 0
    capsys.readouterr()
    return tmp_path / "library", db, sidecar


def _export(capsys, db, root, *flags):
    rc = state_store.main(["--db", str(db), "export", str(root), "--kind", "words", "--json", *flags])
    return rc, json.loads(capsys.readouterr().out)


@pytest.mark.parametrize("state", ["unreadable", "different"])
def test_export_dry_run_skips_what_the_real_run_skips(tmp_path, capsys, state):
    if state == "unreadable" and os.geteuid() == 0:
        pytest.skip("permission check needs a non-root user")
    root, db, sidecar = _exportable(tmp_path, capsys)
    sidecar.write_bytes(b'{"newer_hand_edit": true}')
    os.chmod(sidecar, 0o000 if state == "unreadable" else 0o640)
    try:
        dry_rc, dry = _export(capsys, db, root)
        forced_rc, forced = _export(capsys, db, root, "--force")
        real_rc, real = _export(capsys, db, root, "--apply")
    finally:
        os.chmod(sidecar, 0o640)

    assert dry["would_write"] == 0, dry
    assert dry["skipped"] == real["skipped"] and len(real["skipped"]) == 1
    assert dry["mismatched"] == real["mismatched"] == 1
    assert dry_rc == real_rc == 1
    assert forced["would_write"] == 1 and not forced["skipped"], "--force is the explicit overwrite flag"
    assert forced_rc == 1, "a dry run over a differing file still exits non-zero"


# --- #427: one ownership check for both state tools -------------------------------------------------------------------------


def test_both_tools_share_the_vouched_path_check():
    assert reapply_glossary.vouched_path is common.vouched_path
    assert reopen_for_signs.vouched_path is common.vouched_path


def test_vouched_path_accepts_only_the_recorded_file_with_its_recorded_bytes(tmp_path, monkeypatch):
    media = tmp_path / "media"
    out = tmp_path / "out"
    media.mkdir()
    monkeypatch.setattr(common, "OUTPUT_ROOT", str(out))
    monkeypatch.setattr(common, "MEDIA_ROOT", str(media))
    stem = str(media / "ep")
    name = "ep.eng.dubtitles.ass"
    recorded = stem + ".eng.dubtitles.ass"
    with open(recorded, "wb") as f:
        f.write(b"ours")
    stamp = {"mode": "sidecar", "sidecar": name, "sidecar_sha256": hashlib.sha256(b"ours").hexdigest()}

    assert common.vouched_path(recorded, stem, stamp)
    assert not common.vouched_path(str(media / "ep.other.ass"), stem, stamp)
    mirrored = common.out_path(recorded)
    assert mirrored != recorded
    os.makedirs(os.path.dirname(mirrored), exist_ok=True)
    with open(mirrored, "wb") as f:
        f.write(b"rewritten by somebody else")
    assert not common.vouched_path(mirrored, stem, stamp)
    with open(mirrored, "wb") as f:
        f.write(b"ours")
    assert common.vouched_path(mirrored, stem, stamp)


# --- #427: spend rows are state too -----------------------------------------------------------------------------------------


def test_import_apply_does_not_bind_an_unbound_database_that_holds_only_spend_entries(tmp_path, capsys):
    root = tmp_path / "library"
    root.mkdir()
    db = tmp_path / "state.db"
    conn = state_store.connect(db)
    conn.execute("INSERT INTO spend_entries(id, month, amount_usd) VALUES ('a', '2026-12', 1.0)")
    conn.close()

    rc = state_store.main(["--db", str(db), "import", str(root), "--apply"])

    assert rc != 0
    assert "not bound" in capsys.readouterr().err
    conn = state_store.connect(db)
    try:
        assert state_store._stored_root(conn) is None
    finally:
        conn.close()
    assert state_store.main(["--db", str(db), "bind", str(root)]) == 0
