"""Tests for the not-yet-wired SQLite state store (story 1 of #255)."""

import json
import os
import sqlite3
import subprocess
import sys
import threading
import time

import pytest

import state_store


@pytest.fixture
def db_path(tmp_path):
    return tmp_path / "state.db"


def test_connect_creates_versioned_schema_and_pragmas(db_path):
    conn = state_store.connect(db_path)
    try:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == state_store.SCHEMA_VERSION == 1
        assert conn.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
        assert conn.execute("PRAGMA synchronous").fetchone()[0] == 2  # FULL
        assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        assert conn.execute("PRAGMA busy_timeout").fetchone()[0] == 30000
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert {"episodes", "artifacts", "unresolved", "spend_entries", "episode_leases"} <= tables
    finally:
        conn.close()


def test_reopening_an_existing_store_keeps_its_version_and_data(db_path):
    conn = state_store.connect(db_path)
    try:
        state_store.put_artifact(conn, "Show/Season 01/Episode 1", "words", b'{"words": []}')
    finally:
        conn.close()
    conn = state_store.connect(db_path)
    try:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 1
        row = state_store.get_artifact(conn, "Show/Season 01/Episode 1", "words")
        assert row["payload"] == b'{"words": []}'
    finally:
        conn.close()


def test_schema_version_newer_than_this_build_fails_closed(db_path):
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA user_version=99")
    conn.close()
    with pytest.raises(state_store.StateStoreError, match="STATE_DB.*version 99"):
        state_store.connect(db_path)


def test_unversioned_schema_objects_fail_closed(db_path):
    conn = sqlite3.connect(db_path)
    conn.execute("CREATE TABLE surprise(x)")
    conn.close()
    with pytest.raises(state_store.StateStoreError, match="STATE_DB.*user_version=0"):
        state_store.connect(db_path)


def test_closed_kind_set_is_the_twelve_moved_kinds():
    assert state_store.KINDS == {
        "done",
        "text-build",
        "stages",
        "words",
        "conf",
        "qc",
        "repair.csv",
        "repair-summary",
        "publish_gate",
        "crash",
        "fail",
        "mux.log",
    }
    assert len(state_store.KINDS) == 12


def test_canonical_relpath_is_nfc_relative_posix():
    decomposed = "Show/Season 1/E\u0301pisode 1"
    assert state_store.canonical_relpath(decomposed) == "Show/Season 1/\u00c9pisode 1"


@pytest.mark.parametrize(
    "bad",
    [
        "",
        ".",
        "/etc/passwd",
        "../outside",
        "Show/../../outside",
        "Show/./Episode",
        "Show//Episode",
        "Show/Episode/",
        "C:\\Show\\Episode",
        "Show\\Episode",
        "Show/Episode\x00",
    ],
)
def test_paths_that_escape_or_are_not_canonical_posix_are_rejected(bad):
    with pytest.raises(state_store.StateStoreError):
        state_store.canonical_relpath(bad)


def test_artifact_operations_reject_an_escaping_key_and_an_unknown_kind(db_path):
    conn = state_store.connect(db_path)
    try:
        with pytest.raises(state_store.StateStoreError):
            state_store.put_artifact(conn, "../escape", "words", b"{}")
        with pytest.raises(state_store.StateStoreError):
            state_store.put_artifact(conn, "Show/E01", "unknown-kind", b"{}")
        assert conn.execute("SELECT count(*) FROM episodes").fetchone()[0] == 0
    finally:
        conn.close()


def test_resolve_path_stays_under_the_library_root(db_path):
    root = db_path.parent / "library"
    assert state_store.resolve_path(root, "Show/Episode 1") == str(root / "Show" / "Episode 1")
    with pytest.raises(state_store.StateStoreError):
        state_store.resolve_path(root, "../other")


def test_park_and_unpark_move_the_same_row_between_slots(db_path):
    conn = state_store.connect(db_path)
    try:
        key = "Show/Season 1/Episode 1"
        state_store.put_artifact(conn, key, "conf", b'{"cards": [1]}', meta={"legacy_path": "x", "size": 12})
        before = state_store.get_artifact(conn, key, "conf")
        parked = state_store.park_artifact(conn, key, "conf")
        assert parked["slot"] == "parked"
        assert state_store.get_artifact(conn, key, "conf", "live") is None
        assert state_store.get_artifact(conn, key, "conf", "parked") == before | {"slot": "parked"}
        restored = state_store.unpark_artifact(conn, key, "conf")
        assert restored["slot"] == "live"
        assert restored["payload"] == before["payload"]
        assert restored["meta"] == before["meta"]
        assert restored["updated_at"] == before["updated_at"]
        assert state_store.get_artifact(conn, key, "conf", "parked") is None
        assert state_store.get_artifact(conn, key, "conf", "live") == before
    finally:
        conn.close()


def test_park_rolls_back_as_one_transaction_when_a_later_step_fails(db_path):
    conn = state_store.connect(db_path)
    try:
        key = "Show/E01"
        state_store.put_artifact(conn, key, "qc", b"original")
        conn.execute(
            "CREATE TRIGGER fail_live_delete BEFORE DELETE ON artifacts WHEN OLD.slot = 'live' "
            "BEGIN SELECT RAISE(ABORT, 'boom'); END"
        )
        with pytest.raises(sqlite3.DatabaseError):
            state_store.park_artifact(conn, key, "qc")
        assert state_store.get_artifact(conn, key, "qc", "live")["payload"] == b"original"
        assert state_store.get_artifact(conn, key, "qc", "parked") is None
    finally:
        conn.close()


def test_park_unpark_missing_and_colliding_live_fail_clearly(db_path):
    conn = state_store.connect(db_path)
    try:
        key = "Show/E01"
        with pytest.raises(state_store.StateStoreError, match="no live artifact"):
            state_store.park_artifact(conn, key, "conf")
        state_store.put_artifact(conn, key, "conf", b"old")
        state_store.park_artifact(conn, key, "conf")
        state_store.put_artifact(conn, key, "conf", b"new")
        with pytest.raises(state_store.StateStoreError, match="already has a live artifact"):
            state_store.unpark_artifact(conn, key, "conf")
        assert state_store.drop_parked(conn, key, "conf") is True
        assert state_store.drop_parked(conn, key, "conf") is False
        assert state_store.get_artifact(conn, key, "conf", "live")["payload"] == b"new"
    finally:
        conn.close()


def test_unresolved_child_rows_allocate_seq_in_order_and_cascade(db_path):
    conn = state_store.connect(db_path)
    try:
        key = "Show/E01"
        assert state_store.append_unresolved(conn, key, '{"stage": "repair"}') == 0
        assert state_store.append_unresolved(conn, key, {"stage": "punctuation", "reason": "llm_empty"}) == 1
        rows = state_store.list_unresolved(conn, key)
        assert [(r["seq"], json.loads(r["entry"])) for r in rows] == [
            (0, {"stage": "repair"}),
            (1, {"stage": "punctuation", "reason": "llm_empty"}),
        ]
        assert state_store.delete_unresolved(conn, key, 0) is True
        assert state_store.append_unresolved(conn, key, "third") == 2
        conn.execute(
            "INSERT INTO episode_leases(relpath, owner, token, acquired_at, renewed_at, expires_at) "
            "VALUES (?, 'builder', 't', 1, 1, 99)",
            (key,),
        )
        conn.execute("DELETE FROM episodes WHERE relpath=?", (key,))
        assert state_store.list_unresolved(conn, key) == []
        assert conn.execute("SELECT count(*) FROM episode_leases").fetchone()[0] == 0
    finally:
        conn.close()


def test_foreign_keys_reject_orphan_rows(db_path):
    conn = state_store.connect(db_path)
    try:
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO artifacts(relpath, kind, slot, payload, meta, updated_at) "
                "VALUES ('missing/E01', 'words', 'live', X'00', '{}', 1)"
            )
    finally:
        conn.close()


def test_corrupt_database_fails_closed_with_state_db_named(db_path):
    db_path.write_bytes(b"this is not a sqlite database")
    with pytest.raises(state_store.StateStoreError, match="STATE_DB=.*not a usable SQLite database"):
        state_store.connect(db_path)


@pytest.mark.parametrize("fstype", ["nfs4", "cifs", "fuse.sshfs"])
def test_network_or_fuse_filesystem_is_refused_before_sqlite_opens(db_path, monkeypatch, fstype):
    monkeypatch.setattr(state_store, "_filesystem_type", lambda path: fstype)
    with pytest.raises(state_store.StateStoreError) as excinfo:
        state_store.connect(db_path)
    message = str(excinfo.value)
    assert "STATE_DB=" in message
    assert fstype in message
    assert "local disk" in message
    assert not db_path.exists()


def test_filesystem_type_classifier_blocks_network_and_fuse_but_allows_local():
    for good in ("ext4", "xfs", "btrfs", "tmpfs", "overlay", None):
        assert state_store.is_network_or_fuse_fstype(good) is False
    for bad in ("nfs", "nfs4", "cifs", "smb3", "sshfs", "9p", "fuse", "fuse.mergerfs", "virtiofs"):
        assert state_store.is_network_or_fuse_fstype(bad) is True


def test_mountinfo_parser_picks_the_longest_mount_point():
    text = "\n".join(
        [
            "1 0 0:1 / / rw - ext4 /dev/root rw",
            "2 1 0:2 / /mnt rw - nfs4 host:/show rw",
            "3 2 0:3 / /mnt/local rw - ext4 /dev/sdb rw",
        ]
    )
    assert state_store._mount_fstype_from_text(text, "/mnt/local/episode") == "ext4"
    assert state_store._mount_fstype_from_text(text, "/mnt/show/episode") == "nfs4"


def test_db_path_honours_state_db_then_config_dir():
    assert state_store.db_path({"STATE_DB": "/local/state.db", "CONFIG_DIR": "/config"}) == "/local/state.db"
    assert state_store.db_path({"CONFIG_DIR": "/config"}) == "/config/state.db"
    assert state_store.db_path({}) == "/config/state.db"


def test_online_backup_is_a_complete_valid_copy(db_path, tmp_path):
    conn = state_store.connect(db_path)
    try:
        state_store.put_artifact(conn, "Show/E01", "words", b'{"words": [1, 2]}')
        dest = tmp_path / "backup.db"
        state_store.backup(conn, dest)
        assert dest.exists()
        check = sqlite3.connect(dest)
        try:
            assert check.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        finally:
            check.close()
        copy = state_store.connect(dest)
        try:
            assert copy.execute("PRAGMA user_version").fetchone()[0] == 1
            assert state_store.get_artifact(copy, "Show/E01", "words")["payload"] == b'{"words": [1, 2]}'
        finally:
            copy.close()
        with pytest.raises(state_store.StateStoreError, match="refus"):
            state_store.backup(conn, db_path)
    finally:
        conn.close()


def test_two_threads_with_their_own_connections_write_without_losing_rows(db_path):
    state_store.connect(db_path).close()
    errors = []

    def writer(name):
        conn = state_store.connect(db_path)
        try:
            for i in range(20):
                state_store.put_artifact(conn, f"Show/{name}/E{i:02d}", "words", name.encode() + str(i).encode())
        except BaseException as e:  # noqa: BLE001
            errors.append(e)
        finally:
            conn.close()

    threads = [threading.Thread(target=writer, args=(name,)) for name in ("a", "b")]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=20)
    assert errors == []
    conn = state_store.connect(db_path)
    try:
        assert conn.execute("SELECT count(*) FROM episodes").fetchone()[0] == 40
        assert conn.execute("SELECT count(*) FROM artifacts").fetchone()[0] == 40
    finally:
        conn.close()


def test_second_connection_waits_for_the_first_transaction_instead_of_failing(db_path):
    conn = state_store.connect(db_path)
    other_path = str(db_path)
    done = threading.Event()
    errors = []

    def writer():
        conn2 = state_store.connect(other_path)
        try:
            state_store.put_artifact(conn2, "Show/Wait", "words", b"later")
            done.set()
        except BaseException as e:  # noqa: BLE001
            errors.append(e)
        finally:
            conn2.close()

    conn.execute("BEGIN IMMEDIATE")
    thread = threading.Thread(target=writer)
    thread.start()
    time.sleep(0.25)
    assert not done.is_set()
    conn.execute("COMMIT")
    thread.join(timeout=10)
    assert done.is_set()
    assert errors == []
    try:
        assert state_store.get_artifact(conn, "Show/Wait", "words")["payload"] == b"later"
    finally:
        conn.close()


def test_two_processes_append_to_one_episode_without_losing_or_duplicating_seq(db_path):
    state_store.connect(db_path).close()
    repo_root = os.path.dirname(os.path.abspath(state_store.__file__))
    code = (
        "import sys\n"
        "sys.path.insert(0, sys.argv[1])\n"
        "import state_store\n"
        "conn = state_store.connect(sys.argv[2])\n"
        "for i in range(int(sys.argv[4])):\n"
        "    state_store.append_unresolved(conn, 'Show/E01', f'{sys.argv[3]}-{i}')\n"
        "conn.close()\n"
    )
    procs = [
        subprocess.Popen(
            [sys.executable, "-c", code, repo_root, str(db_path), name, "25"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            cwd=str(db_path.parent),
        )
        for name in ("a", "b")
    ]
    for proc in procs:
        stdout, stderr = proc.communicate(timeout=60)
        assert proc.returncode == 0, (stdout, stderr)
    conn = state_store.connect(db_path)
    try:
        rows = state_store.list_unresolved(conn, "Show/E01")
    finally:
        conn.close()
    assert len(rows) == 50
    assert [r["seq"] for r in rows] == list(range(50))
    assert sorted(r["entry"] for r in rows) == sorted(f"{n}-{i}" for n in ("a", "b") for i in range(25))


def test_cli_init_and_backup_round_trip(db_path, tmp_path, capsys):
    assert state_store.main(["--db", str(db_path), "init"]) == 0
    assert "schema version 1" in capsys.readouterr().out
    conn = state_store.connect(db_path)
    try:
        state_store.put_artifact(conn, "Show/E01", "done", b'{"version": 1}')
    finally:
        conn.close()
    dest = tmp_path / "copy.db"
    assert state_store.main(["--db", str(db_path), "backup", str(dest)]) == 0
    copy = state_store.connect(dest)
    try:
        assert state_store.get_artifact(copy, "Show/E01", "done")["payload"] == b'{"version": 1}'
    finally:
        copy.close()


def test_cli_refuses_a_corrupt_state_db_with_clear_error(db_path, capsys):
    db_path.write_bytes(b"junk")
    assert state_store.main(["--db", str(db_path), "init"]) == 1
    assert "STATE_DB=" in capsys.readouterr().err


def test_missing_schema_table_fails_closed_naming_state_db(db_path):
    state_store.connect(db_path).close()
    raw = sqlite3.connect(db_path)
    raw.execute("DROP TABLE unresolved")
    raw.close()
    with pytest.raises(state_store.StateStoreError, match="STATE_DB=.*missing tables: unresolved"):
        state_store.connect(db_path)


def test_non_string_kind_or_slot_is_rejected(db_path):
    conn = state_store.connect(db_path)
    try:
        with pytest.raises(state_store.StateStoreError):
            state_store.put_artifact(conn, "Show/E01", ["words"], b"{}")
        with pytest.raises(state_store.StateStoreError):
            state_store.get_artifact(conn, "Show/E01", "words", ["live"])
    finally:
        conn.close()


def test_mountinfo_later_same_mount_point_shadows_the_earlier_entry():
    text = "\n".join(
        [
            "1 0 0:1 / / rw - ext4 /dev/root rw",
            "2 1 0:2 / /data rw - ext4 /dev/sdb rw",
            "3 2 0:3 / /data rw - fuse.sshfs sshfs rw",
        ]
    )
    assert state_store._mount_fstype_from_text(text, "/data/state.db") == "fuse.sshfs"


def test_simultaneous_first_connect_on_a_new_database_is_safe(tmp_path):
    errors = []
    for trial in range(5):
        path = tmp_path / f"fresh-{trial}.db"
        barrier = threading.Barrier(4)

        def opener(barrier=barrier, path=path):
            try:
                barrier.wait(timeout=10)
                conn = state_store.connect(path)
                try:
                    assert conn.execute("PRAGMA user_version").fetchone()[0] == state_store.SCHEMA_VERSION
                finally:
                    conn.close()
            except BaseException as e:  # noqa: BLE001
                errors.append(e)

        threads = [threading.Thread(target=opener) for _ in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=20)
        assert not any(thread.is_alive() for thread in threads)
    assert errors == [], errors
    conn = state_store.connect(path)
    try:
        assert state_store.get_artifact(conn, "Show/E01", "words") is None
    finally:
        conn.close()


def test_file_uri_paths_are_not_exempt_from_the_local_filesystem_check(monkeypatch):
    monkeypatch.setattr(state_store, "_filesystem_type", lambda path: "fuse.sshfs")
    with pytest.raises(state_store.StateStoreError, match="STATE_DB=.*fuse.sshfs"):
        state_store._check_local_filesystem("file:/mnt/sshfs/state.db")


def test_connect_refuses_a_file_uri_but_keeps_memory(tmp_path):
    target = "file:" + str(tmp_path / "state.db")
    with pytest.raises(state_store.StateStoreError, match="STATE_DB=.*file: URI"):
        state_store.connect(target)
    assert not (tmp_path / "state.db").exists()
    conn = state_store.connect(":memory:")
    try:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == state_store.SCHEMA_VERSION
    finally:
        conn.close()


class _FakeCursor:
    def __init__(self, row):
        self.row = row

    def fetchone(self):
        return self.row


class _FailingBackupSource:
    def __init__(self, db_path):
        self.db_path = db_path

    def execute(self, sql):
        assert sql == "PRAGMA database_list"
        return _FakeCursor((0, "main", str(self.db_path)))

    def backup(self, dst):
        dst.execute("CREATE TABLE partial(x INTEGER)")
        raise sqlite3.OperationalError("simulated disk full")


def test_failed_backup_unlinks_the_destination_it_created(db_path):
    state_store.connect(db_path).close()
    dest = db_path.parent / "partial.db"
    with pytest.raises(state_store.StateStoreError, match="backup of STATE_DB .* failed"):
        state_store.backup(_FailingBackupSource(db_path), dest)
    assert not dest.exists()


def test_failed_backup_leaves_a_preexisting_destination_alone(db_path):
    state_store.connect(db_path).close()
    dest = db_path.parent / "existing.db"
    raw = sqlite3.connect(dest)
    raw.execute("CREATE TABLE marker(x INTEGER)")
    raw.close()
    with pytest.raises(state_store.StateStoreError, match="backup of STATE_DB .* failed"):
        state_store.backup(_FailingBackupSource(db_path), dest)
    assert dest.exists()
