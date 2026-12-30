"""[S-2] The settings store: files, modes, atomic writes, backups, audit line, and a store that cannot be read."""

import json
import os
import stat

import pytest

import settings_store as store

SECRET = "tok-9f8e7d6c5b4a-do-not-log"


@pytest.fixture
def env(tmp_path):
    return {"CONFIG_DIR": str(tmp_path)}


def test_nothing_stored_loads_empty_without_error(env):
    state = store.load(env)
    assert (state.values, state.connections, state.stages, state.error, state.rev) == ({}, [], {}, "", 0)


def test_a_save_writes_both_files_with_secrets_private(env, tmp_path):
    state = store.load(env)
    state.values["WHISPER_BEAM_SIZE"] = 5
    state.secret_values["PLEX_TOKEN"] = SECRET
    store.save(state, env)
    assert json.loads((tmp_path / "settings.json").read_text())["values"] == {"WHISPER_BEAM_SIZE": 5}
    assert stat.S_IMODE(os.stat(tmp_path / "secrets.json").st_mode) == 0o600
    assert SECRET not in (tmp_path / "settings.json").read_text()
    again = store.load(env)
    assert again.values == {"WHISPER_BEAM_SIZE": 5} and again.secret_values == {"PLEX_TOKEN": SECRET} and again.rev == 1


def test_the_second_save_keeps_the_previous_contents_as_prev(env, tmp_path):
    state = store.load(env)
    state.values["WHISPER_BEAM_SIZE"] = 5
    store.save(state, env)
    first = (tmp_path / "settings.json").read_text()
    state.values["WHISPER_BEAM_SIZE"] = 9
    state.secret_values["PLEX_TOKEN"] = SECRET
    store.save(state, env)
    assert (tmp_path / "settings.json.prev").read_text() == first
    state.secret_values["PLEX_TOKEN"] = SECRET + "2"
    store.save(state, env)
    assert stat.S_IMODE(os.stat(tmp_path / "secrets.json.prev").st_mode) == 0o600


def test_a_failed_write_leaves_the_old_file_and_no_temp_files(env, tmp_path, monkeypatch):
    state = store.load(env)
    state.values["WHISPER_BEAM_SIZE"] = 5
    store.save(state, env)
    before = (tmp_path / "settings.json").read_bytes()
    monkeypatch.setattr(os, "replace", lambda *a: (_ for _ in ()).throw(OSError(28, "No space left on device")))
    state.values["WHISPER_BEAM_SIZE"] = 9
    with pytest.raises(OSError):
        store.save(state, env)
    monkeypatch.undo()
    assert (tmp_path / "settings.json").read_bytes() == before
    assert not [n for n in os.listdir(tmp_path) if n.endswith(".tmp")]


@pytest.mark.parametrize(
    "text, why",
    [("{not json", "not valid JSON"), ('["a"]', "unexpected shape"), ('{"version": 2, "values": {}}', "another version")],
)
def test_an_unusable_settings_file_loads_empty_with_the_reason(env, tmp_path, text, why):
    (tmp_path / "settings.json").write_text(text)
    state = store.load(env)
    assert why in state.error and state.values == {}


def test_a_key_the_registry_lost_is_ignored_but_kept_in_the_file(env, tmp_path):
    (tmp_path / "settings.json").write_text(
        json.dumps({"version": 1, "rev": 3, "values": {"OLD_KEY": 1, "WHISPER_BEAM_SIZE": 4}})
    )
    state = store.load(env)
    assert state.values == {"WHISPER_BEAM_SIZE": 4} and state.unknown == {"OLD_KEY": 1}
    store.save(state, env)
    assert json.loads((tmp_path / "settings.json").read_text())["values"] == {"OLD_KEY": 1, "WHISPER_BEAM_SIZE": 4}


@pytest.mark.parametrize(
    "url",
    [
        "https://inference.celeris.ai:abc/celeris-1-decision/v1/decisions",
        "https://inference.celeris.ai:99999/celeris-1-decision/v1/decisions",
    ],
)
def test_a_decision_stage_with_a_malformed_port_is_dropped_on_load_not_a_crash(env, tmp_path, url):
    (tmp_path / "settings.json").write_text(
        json.dumps(
            {
                "version": 1,
                "rev": 1,
                "values": {},
                "connections": [
                    {
                        "name": "celeris",
                        "kind": "openai",
                        "url": url,
                        "model": "celeris-1.1-decision",
                        "extra_body": {},
                        "timeout_connect": 10.0,
                        "timeout_read": 120.0,
                    }
                ],
                "stages": {"decision": "celeris"},
            }
        )
    )
    state = store.load(env)
    assert state.error == "" and state.stages == {}
    assert any("stage decision ignored" in note and "default https port" in note for note in state.notes)


def test_hand_edited_garbage_never_reaches_a_consumer(env, tmp_path):
    (tmp_path / "settings.json").write_text(
        json.dumps({"version": 1, "values": {"WHISPER_BEAM_SIZE": 999, "RESCAN_INTERVAL": 60, "REQUIRE_ENG": False}})
    )
    state = store.load(env)
    assert state.values == {"REQUIRE_ENG": False}
    assert len(state.notes) == 2


def test_loose_secret_permissions_are_fixed_and_reported_once(env, tmp_path, capsys):
    path = tmp_path / "secrets.json"
    path.write_text(json.dumps({"version": 1, "values": {"PLEX_TOKEN": SECRET}, "connections": {}}))
    os.chmod(path, 0o644)
    state = store.load(env)
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600 and state.secret_values == {"PLEX_TOKEN": SECRET}
    out = capsys.readouterr().out
    assert "set to 600" in out and SECRET not in out


def test_permissions_that_cannot_be_fixed_hide_the_secrets(env, tmp_path, monkeypatch):
    path = tmp_path / "secrets.json"
    path.write_text(json.dumps({"version": 1, "values": {"PLEX_TOKEN": SECRET}, "connections": {}}))
    os.chmod(path, 0o644)
    monkeypatch.setattr(os, "chmod", lambda *a: (_ for _ in ()).throw(PermissionError()))
    state = store.load(env)
    assert "cannot be made private" in state.secrets_error and state.secret_values == {}


def test_the_audit_line_names_keys_and_secret_names_never_values(capsys):
    store.audit(
        "admin", ["PLEX_URL", "WHISPER_BEAM_SIZE"], ["PLEX_TOKEN"], {"PLEX_URL": "http://plex.lan:32400/web?X-Plex-Token=abc"}
    )
    out = capsys.readouterr().out
    assert "settings saved by admin" in out and "keys=PLEX_URL,WHISPER_BEAM_SIZE" in out and "secrets=PLEX_TOKEN" in out
    assert "http://plex.lan:32400/web" in out and "X-Plex-Token" not in out


def test_the_lock_is_busy_for_a_second_holder(env, monkeypatch):
    monkeypatch.setenv("GLOSSARY_LOCK_WAIT", "0.1")
    with store.locked(env) as first:
        assert first is True
        with store.locked(env) as second:
            assert second is False


def test_bootstrap_secrets_in_secrets_json_are_ignored(env, tmp_path):
    path = tmp_path / "secrets.json"
    path.write_text(
        json.dumps(
            {
                "version": 1,
                "values": {
                    "PLEX_TOKEN": SECRET,
                    "REVIEW_TOKEN": "should-be-ignored",
                    "OPENROUTER_JEV_API_KEY": "also-ignored",
                },
                "connections": {},
            }
        )
    )
    state = store.load(env)
    assert state.secret_values == {"PLEX_TOKEN": SECRET}
    assert any("REVIEW_TOKEN is not editable" in note for note in state.notes)


def test_locked_raises_if_lock_cannot_be_opened(tmp_path):
    unwritable = tmp_path / "unwritable"
    unwritable.mkdir()
    os.chmod(unwritable, 0o555)
    env = {"CONFIG_DIR": str(unwritable / "sub")}
    try:
        with pytest.raises(OSError):
            with store.locked(env):
                pass
    finally:
        os.chmod(unwritable, 0o755)


@pytest.mark.parametrize(
    "text, why",
    [("{not json", "not valid JSON"), ('["a"]', "unexpected shape"), ('{"version": 2, "values": {}}', "another version")],
)
def test_an_unusable_secrets_file_loads_empty_with_the_reason(env, tmp_path, text, why):
    path = tmp_path / "secrets.json"
    path.write_text(text)
    os.chmod(path, 0o600)
    state = store.load(env)
    assert why in state.secrets_error and state.secret_values == {} and state.conn_keys == {}


def test_connections_and_stages_round_trip_through_save_and_load(env):
    state = store.load(env)
    conn = {
        "name": "fast",
        "kind": "openai",
        "url": "http://127.0.0.1:8090/v1",
        "model": "qwen",
        "extra_body": {},
        "timeout_connect": 10.0,
        "timeout_read": 120.0,
    }
    state.connections = [conn]
    state.stages = {"repair": "fast", "verify": "fast"}
    state.conn_keys = {"fast": "secret-key-123"}
    store.save(state, env)

    loaded = store.load(env)
    assert loaded.connections == [conn]
    assert loaded.stages == {"repair": "fast", "verify": "fast"}
    assert loaded.conn_keys == {"fast": "secret-key-123"}


def test_state_copy_is_independent():
    state = store.State()
    state.values["WHISPER_BEAM_SIZE"] = 5
    state.connections.append({"name": "test"})
    state.stages["repair"] = "test"
    state.secret_values["PLEX_TOKEN"] = "abc"
    state.conn_keys["test"] = "key"
    state.notes.append("note1")

    clone = state.copy()
    clone.values["WHISPER_BEAM_SIZE"] = 7
    clone.connections[0]["name"] = "changed"
    clone.stages["repair"] = "other"
    clone.secret_values["PLEX_TOKEN"] = "xyz"
    clone.conn_keys["test"] = "key2"
    clone.notes.append("note2")

    assert state.values["WHISPER_BEAM_SIZE"] == 5
    assert state.connections[0]["name"] == "test"
    assert state.stages["repair"] == "test"
    assert state.secret_values["PLEX_TOKEN"] == "abc"
    assert state.conn_keys["test"] == "key"
    assert state.notes == ["note1"]


def test_audit_url_with_raw_at_in_password_leaks_nothing(capsys):
    store.audit(
        "admin",
        [],
        [],
        {"PLEX_URL": "http://user:p@ssword@plex.lan:32400/web?query=1#frag"},
    )
    out = capsys.readouterr().out
    assert "url PLEX_URL=http://plex.lan:32400/web" in out
    assert "user" not in out and "p@ssword" not in out and "query" not in out and "frag" not in out


def test_save_restores_secrets_bytes_when_settings_write_fails(env, tmp_path, monkeypatch):
    state = store.load(env)
    state.secret_values["PLEX_TOKEN"] = "original-secret"
    store.save(state, env)
    secrets_before = (tmp_path / "secrets.json").read_bytes()

    real_atomic = store.atomic_write

    def failing_atomic(path, data, mode):
        if path.endswith("settings.json"):
            raise OSError(28, "No space left on device")
        return real_atomic(path, data, mode)

    monkeypatch.setattr(store, "atomic_write", failing_atomic)
    state.secret_values["PLEX_TOKEN"] = "new-secret"
    state.values["WHISPER_BEAM_SIZE"] = 3
    with pytest.raises(OSError):
        store.save(state, env)

    assert (tmp_path / "secrets.json").read_bytes() == secrets_before


def test_locked_keeps_errno_when_lock_cannot_be_opened(env, monkeypatch):
    def open_enospc(*a, **k):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(os, "open", open_enospc)
    with pytest.raises(OSError) as exc:
        with store.locked(env):
            pass
    assert exc.value.errno == 28


def test_scrub_removes_every_stored_secret_from_text_that_came_from_outside():
    state = store.State()
    state.secret_values = {"PLEX_TOKEN": SECRET}
    state.conn_keys = {"cloud": "sk-conn-key-12345678"}
    assert store.scrub(f"bad {SECRET} and sk-conn-key-12345678 and short", state) == "bad [redacted] and [redacted] and short"
    state.conn_keys = {"cloud": "short"}
    assert store.scrub("a short key stays", state) == "a short key stays", "too short to match safely"


@pytest.mark.parametrize(
    "bad_val",
    [
        "line1\nline2",
        "line1\rline2",
        "null\x00byte",
        "x" * 513,
        "   ",
    ],
)
def test_load_drops_bad_secret_value_and_connection_key_with_note(env, tmp_path, bad_val):
    bad_secret_file = {
        "version": 1,
        "values": {"PLEX_TOKEN": bad_val},
        "connections": {"cloud": {"api_key": bad_val}},
    }
    (tmp_path / "secrets.json").write_text(json.dumps(bad_secret_file))
    state = store.load(env)
    assert "PLEX_TOKEN" not in state.secret_values
    assert "cloud" not in state.conn_keys
    notes_str = " ".join(state.notes)
    assert "PLEX_TOKEN" in notes_str
    assert "cloud" in notes_str
    assert bad_val not in notes_str


def _write_store(tmp_path, connections, stages, conn_keys):
    settings = {"version": 1, "rev": 1, "values": {}, "connections": connections, "stages": stages}
    secrets = {"version": 1, "values": {}, "connections": {n: {"api_key": k} for n, k in conn_keys.items()}}
    (tmp_path / "settings.json").write_text(json.dumps(settings))
    (tmp_path / "secrets.json").write_text(json.dumps(secrets))
    os.chmod(tmp_path / "secrets.json", 0o600)


def test_load_drops_connections_stages_and_keys_that_a_save_would_refuse(env, tmp_path):
    good = {"name": "ok", "kind": "openai", "url": "https://openrouter.ai/api/v1", "model": "qwen3-4b-instruct"}
    meta = {"name": "meta", "kind": "openai", "url": "http://169.254.169.254/v1", "model": "qwen3-4b-instruct"}
    plain = {"name": "lan", "kind": "ollama", "url": "http://127.0.0.1:11434"}
    _write_store(
        tmp_path,
        [good, meta, plain],
        {"repair": "meta", "verify": "ok", "restore": "nowhere"},
        {"ok": "sk-good-key-12345", "lan": "sk-lan-key-12345"},
    )
    state = store.load(env)
    assert [c["name"] for c in state.connections] == ["ok", "lan"]
    assert state.stages == {"verify": "ok"}
    assert state.conn_keys == {"ok": "sk-good-key-12345"}
    joined = " ".join(state.notes)
    assert "meta" in joined and "lan" in joined and "repair" in joined and "restore" in joined
    assert not any(v in joined for v in ("sk-good", "sk-lan", "169.254.169.254"))


def test_retired_hardlink_roots_in_store_is_ignored_on_load_and_export(env, tmp_path):
    import review_settings_write as exporter
    import settings_registry as reg

    assert "HARDLINK_ROOTS" not in reg.REGISTRY
    settings = {
        "version": 1,
        "rev": 1,
        "values": {"HARDLINK_ROOTS": "/downloads:/media", "WHISPER_BEAM_SIZE": 3},
        "connections": [],
        "stages": {},
    }
    (tmp_path / "settings.json").write_text(json.dumps(settings))
    state = store.load(env)
    assert not state.error
    assert "HARDLINK_ROOTS" not in state.values
    assert state.unknown == {"HARDLINK_ROOTS": "/downloads:/media"}
    assert state.values["WHISPER_BEAM_SIZE"] == 3

    assignments, stored = exporter.export_assignments(env, scope="container")
    exported = dict(assignments)
    assert "HARDLINK_ROOTS" not in exported
    assert "HARDLINK_ROOTS" not in stored
