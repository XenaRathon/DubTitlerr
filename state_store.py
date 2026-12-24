#!/usr/bin/env python3
"""SQLite-backed episode state store for DubTitlerr (#255, story 1: core store, not wired in).

This is a fresh stdlib implementation of the state-store schema designed in
`.team/research/state-store-design.md`, with credit to the SaxxyToo/DubTitlerr fork
(https://github.com/SaxxyToo/DubTitlerr, GPL-3.0), which established the schema-version,
library-relative-key, parked-slot, child-table and backup traps this design adopts.

The database lives at `STATE_DB` (default `$CONFIG_DIR/state.db`). Keys are canonical POSIX
paths relative to the library root, NFC-normalised, with no absolute paths or `..` segments.
WAL requires a local filesystem with working locks, fsync and shared-memory mmap, so a
network or FUSE path is refused before SQLite touches it. Nothing in the pipeline imports
this module yet; story 1 only provides the store and a small CLI skeleton.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
import sqlite3
import sys
import time
import unicodedata

SCHEMA_VERSION = 1
BUSY_TIMEOUT_MS = 30000
STATE_DB_ENV = "STATE_DB"

# The twelve per-episode sidecar kinds this store owns. Deliverables, mux recovery markers and
# foreign backups/temp files deliberately stay in the media tree and are not valid kinds here.
KINDS = frozenset(
    {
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
)
SLOTS = frozenset({"live", "parked"})

_SCHEMA = (
    """
    CREATE TABLE episodes(
        relpath TEXT PRIMARY KEY,
        updated_at REAL NOT NULL
    ) WITHOUT ROWID
    """,
    """
    CREATE TABLE artifacts(
        relpath TEXT NOT NULL,
        kind TEXT NOT NULL,
        slot TEXT NOT NULL CHECK(slot IN ('live','parked')),
        payload BLOB NOT NULL,
        meta TEXT NOT NULL DEFAULT '{}',
        updated_at REAL NOT NULL,
        PRIMARY KEY(relpath, kind, slot),
        FOREIGN KEY(relpath) REFERENCES episodes(relpath) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE unresolved(
        relpath TEXT NOT NULL,
        seq INTEGER NOT NULL,
        entry TEXT NOT NULL,
        updated_at REAL NOT NULL,
        PRIMARY KEY(relpath, seq),
        FOREIGN KEY(relpath) REFERENCES episodes(relpath) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE spend_entries(
        id TEXT PRIMARY KEY,
        at REAL,
        month TEXT,
        provider TEXT,
        estimated_usd REAL,
        amount_usd REAL,
        status TEXT
    )
    """,
    """
    CREATE TABLE episode_leases(
        relpath TEXT PRIMARY KEY REFERENCES episodes(relpath) ON DELETE CASCADE,
        owner TEXT,
        token TEXT,
        acquired_at REAL,
        renewed_at REAL,
        expires_at REAL
    )
    """,
)

# Filesystem types where SQLite WAL cannot be trusted: network filesystems and FUSE-based
# mounts (including sshfs/mergerfs/rclone). Local overlay/tmpfs/ext4/xfs/btrfs are allowed.
_BLOCKED_FS_EXACT = frozenset(
    {
        "nfs",
        "nfs4",
        "cifs",
        "smb",
        "smb2",
        "smb3",
        "smbfs",
        "sshfs",
        "9p",
        "afs",
        "ceph",
        "gluster",
        "glusterfs",
        "lustre",
        "gpfs",
        "vboxsf",
        "vmhgfs",
        "shfs",
        "drvfs",
        "virtiofs",
        "davfs",
        "davfs2",
        "webdav",
        "ncpfs",
        "novell",
        "orangefs",
        "fuse",
        "fuseblk",
    }
)


class StateStoreError(RuntimeError):
    """A state-store refusal or failure with a message safe to show an operator."""


class InvalidRelpath(StateStoreError, ValueError):
    """A key that is not a canonical library-relative POSIX path."""


def _env(environ=None):
    return os.environ if environ is None else environ


def db_path(environ=None):
    """The configured state database path: STATE_DB, else $CONFIG_DIR/state.db."""
    env = _env(environ)
    configured = (env.get(STATE_DB_ENV) or "").strip()
    if configured:
        return configured
    return os.path.join(env.get("CONFIG_DIR") or "/config", "state.db")


def canonical_relpath(value):
    """Validate and NFC-normalise a library-root-relative POSIX key."""
    if not isinstance(value, str):
        raise InvalidRelpath("state key must be a string")
    if not value:
        raise InvalidRelpath("state key is empty")
    if "\x00" in value:
        raise InvalidRelpath("state key contains a NUL byte")
    if "\\" in value:
        raise InvalidRelpath(f"state key must be POSIX relative, not Windows-style: {value!r}")
    value = unicodedata.normalize("NFC", value)
    if value.startswith("/") or re.match(r"^[A-Za-z]:", value) or value.startswith("//"):
        raise InvalidRelpath(f"state key must be relative to the library root: {value!r}")
    parts = value.split("/")
    for part in parts:
        if part in ("", ".", ".."):
            raise InvalidRelpath(f"state key must be a canonical relative path without {part or 'empty'} segments: {value!r}")
    return "/".join(parts)


def resolve_path(root, value):
    """Map a canonical key under `root`, refusing anything that would leave the root."""
    key = canonical_relpath(value)
    root_abs = os.path.abspath(os.fspath(root))
    dest = os.path.normpath(os.path.join(root_abs, *key.split("/")))
    if os.path.commonpath([root_abs, dest]) != root_abs:
        raise InvalidRelpath(f"state key escapes the library root: {value!r}")
    return dest


def _unescape_mount_field(field):
    return re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), field)


def _mount_fstype_from_text(mountinfo, path):
    """Longest-prefix fstype lookup from /proc/self/mountinfo text, or None."""
    target = os.path.realpath(path)
    best = None
    for line in mountinfo.splitlines():
        left, sep, right = line.partition(" - ")
        if not sep:
            continue
        fields = left.split()
        right_fields = right.split()
        if len(fields) < 5 or not right_fields:
            continue
        mount_point = _unescape_mount_field(fields[4])
        fstype = right_fields[0]
        prefix = mount_point.rstrip("/") or "/"
        if target == prefix or target.startswith(prefix if prefix == "/" else prefix + "/"):
            if best is None or len(prefix) >= len(best[0]):
                best = (prefix, fstype)
    return best[1] if best else None


def _nearest_existing(path):
    current = os.path.abspath(path)
    while not os.path.exists(current):
        parent = os.path.dirname(current)
        if parent == current:
            break
        current = parent
    return os.path.realpath(current)


def _filesystem_type(path):
    """The mount fstype for `path`, or None when the platform has no mountinfo."""
    target = _nearest_existing(path)
    try:
        with open("/proc/self/mountinfo", encoding="utf-8") as f:
            return _mount_fstype_from_text(f.read(), target)
    except OSError:
        return None


def is_network_or_fuse_fstype(fstype):
    if not fstype:
        return False
    name = fstype.lower()
    return name in _BLOCKED_FS_EXACT or name.startswith("fuse.") or name.startswith("nfs") or name.startswith("cifs")


def _check_local_filesystem(path):
    if path == ":memory:":
        return
    fstype = _filesystem_type(path)
    if is_network_or_fuse_fstype(fstype):
        raise StateStoreError(
            f"STATE_DB={path} is on a {fstype} filesystem; the state store must live on a local disk "
            "(SQLite WAL needs local locks, fsync and shared memory)"
        )


def _is_busy_error(exc):
    code = getattr(exc, "sqlite_errorcode", None)
    if code in (getattr(sqlite3, "SQLITE_BUSY", 5), getattr(sqlite3, "SQLITE_LOCKED", 6)):
        return True
    message = str(exc).lower()
    return "locked" in message or "busy" in message


def _retry_busy(call, attempts=100, delay=0.05):
    """Retry a short transient SQLITE_BUSY/LOCKED operation (bounded, e.g. initial WAL switch)."""
    for attempt in range(attempts):
        try:
            return call()
        except sqlite3.OperationalError as e:
            if not _is_busy_error(e) or attempt == attempts - 1:
                raise
            time.sleep(delay)


@contextlib.contextmanager
def transaction(conn):
    """One short BEGIN IMMEDIATE transaction; commits on success, rolls back on failure."""
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
        conn.execute("COMMIT")
    except BaseException:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise


_SCHEMA_COLUMNS = {
    "episodes": ("relpath", "updated_at"),
    "artifacts": ("relpath", "kind", "slot", "payload", "meta", "updated_at"),
    "unresolved": ("relpath", "seq", "entry", "updated_at"),
    "spend_entries": ("id", "at", "month", "provider", "estimated_usd", "amount_usd", "status"),
    "episode_leases": ("relpath", "owner", "token", "acquired_at", "renewed_at", "expires_at"),
}
_TABLE_INFO_SQL = {
    "episodes": "PRAGMA table_info(episodes)",
    "artifacts": "PRAGMA table_info(artifacts)",
    "unresolved": "PRAGMA table_info(unresolved)",
    "spend_entries": "PRAGMA table_info(spend_entries)",
    "episode_leases": "PRAGMA table_info(episode_leases)",
}


def _verify_schema(conn, target):
    found = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    missing = set(_SCHEMA_COLUMNS) - found
    if missing:
        raise StateStoreError(
            f"STATE_DB={target} schema version {SCHEMA_VERSION} is missing tables: {', '.join(sorted(missing))}"
        )
    for table, expected_columns in _SCHEMA_COLUMNS.items():
        present = {row[1] for row in conn.execute(_TABLE_INFO_SQL[table])}
        missing_columns = set(expected_columns) - present
        if missing_columns:
            raise StateStoreError(f"STATE_DB={target} table {table} is missing columns: {', '.join(sorted(missing_columns))}")


def _schema_object_count(conn):
    return conn.execute("SELECT count(*) FROM sqlite_master WHERE type IN ('table','index','view','trigger')").fetchone()[0]


def _precheck_version_zero(conn, target):
    """Inside a write lock, refuse an unversioned database with objects; return the current version."""
    with transaction(conn):
        current = conn.execute("PRAGMA user_version").fetchone()[0]
        if current == 0 and _schema_object_count(conn):
            raise StateStoreError(f"STATE_DB={target} has schema objects but user_version=0; refusing an unversioned database")
    return current


def _enable_wal(conn, target):
    if target == ":memory:":
        return
    mode = _retry_busy(lambda: conn.execute("PRAGMA journal_mode=WAL").fetchone()[0])
    if str(mode).lower() != "wal":
        raise StateStoreError(f"STATE_DB={target} could not enable WAL (got {mode!r}); use a local disk")


def _create_or_verify_schema(conn, target):
    """Re-check version inside BEGIN IMMEDIATE so simultaneous first connects cannot race CREATE TABLE."""
    with transaction(conn):
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        if version == 0:
            if _schema_object_count(conn):
                raise StateStoreError(
                    f"STATE_DB={target} has schema objects but user_version=0; refusing an unversioned database"
                )
            for statement in _SCHEMA:
                conn.execute(statement)
            conn.execute("PRAGMA user_version=1")  # keep in sync with SCHEMA_VERSION
        elif version != SCHEMA_VERSION:
            raise StateStoreError(
                f"STATE_DB={target} uses schema version {version}; this build supports version {SCHEMA_VERSION}"
            )
    _verify_schema(conn, target)


def connect(path=None, *, environ=None):
    """Open the store, checking the filesystem, schema version and corruption fail-closed."""
    target = os.fspath(path) if path is not None else db_path(environ)
    try:
        if target != ":memory:":
            _check_local_filesystem(target)
            if target.startswith("file:"):
                raise StateStoreError(f"STATE_DB={target} uses a file: URI; pass a filesystem path instead")
            parent = os.path.dirname(os.path.abspath(target))
            if parent:
                os.makedirs(parent, exist_ok=True)
    except StateStoreError:
        raise
    except OSError as e:
        raise StateStoreError(f"STATE_DB={target} cannot be prepared: {e}") from e
    try:
        conn = sqlite3.connect(target, isolation_level=None, timeout=BUSY_TIMEOUT_MS / 1000)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout=30000")  # keep in sync with BUSY_TIMEOUT_MS
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA synchronous=FULL")
        version = _retry_busy(lambda: conn.execute("PRAGMA user_version").fetchone()[0])
        if version == 0:
            version = _precheck_version_zero(conn, target)
        if version not in (0, SCHEMA_VERSION):
            raise StateStoreError(
                f"STATE_DB={target} uses schema version {version}; this build supports version {SCHEMA_VERSION}"
            )
        _enable_wal(conn, target)
        _create_or_verify_schema(conn, target)
    except StateStoreError:
        if "conn" in locals():
            conn.close()
        raise
    except sqlite3.DatabaseError as e:
        if "conn" in locals():
            conn.close()
        raise StateStoreError(f"STATE_DB={target} is not a usable SQLite database: {e}") from e
    except BaseException:
        if "conn" in locals():
            conn.close()
        raise
    return conn


def _check_kind(kind):
    if not isinstance(kind, str) or kind not in KINDS:
        raise StateStoreError(f"unknown artifact kind {kind!r}; expected one of {', '.join(sorted(KINDS))}")


def _check_slot(slot):
    if not isinstance(slot, str) or slot not in SLOTS:
        raise StateStoreError(f"unknown artifact slot {slot!r}; expected live or parked")


def _meta_text(meta):
    if meta is None:
        return "{}"
    if isinstance(meta, str):
        try:
            json.loads(meta)
        except ValueError as e:
            raise StateStoreError(f"artifact meta is not valid JSON: {e}") from e
        return meta
    try:
        return json.dumps(meta, ensure_ascii=False, sort_keys=True)
    except (TypeError, ValueError) as e:
        raise StateStoreError(f"artifact meta is not JSON-serialisable: {e}") from e


def _payload_bytes(payload):
    if isinstance(payload, (bytes, bytearray, memoryview)):
        return bytes(payload)
    raise StateStoreError("artifact payload must be bytes")


def _row(row):
    if row is None:
        return None
    out = dict(row)
    out["payload"] = bytes(out["payload"])
    try:
        out["meta"] = json.loads(out["meta"])
    except ValueError:
        out["meta"] = {}
    return out


def _touch_episode(conn, relpath, now):
    conn.execute(
        "INSERT INTO episodes(relpath, updated_at) VALUES (?, ?) "
        "ON CONFLICT(relpath) DO UPDATE SET updated_at=excluded.updated_at",
        (relpath, now),
    )


def put_artifact(conn, relpath, kind, payload, meta=None, slot="live"):
    """Write or replace one artifact's bytes and provenance in one transaction."""
    key = canonical_relpath(relpath)
    _check_kind(kind)
    _check_slot(slot)
    data = _payload_bytes(payload)
    meta_text = _meta_text(meta)
    now = time.time()
    with transaction(conn):
        _touch_episode(conn, key, now)
        conn.execute(
            "INSERT INTO artifacts(relpath, kind, slot, payload, meta, updated_at) VALUES (?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(relpath, kind, slot) DO UPDATE SET "
            "payload=excluded.payload, meta=excluded.meta, updated_at=excluded.updated_at",
            (key, kind, slot, data, meta_text, now),
        )
    return {
        "relpath": key,
        "kind": kind,
        "slot": slot,
        "payload": data,
        "meta": json.loads(meta_text),
        "updated_at": now,
    }


def get_artifact(conn, relpath, kind, slot="live"):
    """One artifact row as a dict (payload bytes, meta parsed), or None."""
    key = canonical_relpath(relpath)
    _check_kind(kind)
    _check_slot(slot)
    row = conn.execute(
        "SELECT relpath, kind, slot, payload, meta, updated_at FROM artifacts WHERE relpath=? AND kind=? AND slot=?",
        (key, kind, slot),
    ).fetchone()
    return _row(row)


def park_artifact(conn, relpath, kind):
    """Move a live artifact to the parked slot in one transaction, preserving its row verbatim."""
    key = canonical_relpath(relpath)
    _check_kind(kind)
    with transaction(conn):
        row = conn.execute(
            "SELECT payload, meta, updated_at FROM artifacts WHERE relpath=? AND kind=? AND slot='live'",
            (key, kind),
        ).fetchone()
        if row is None:
            raise StateStoreError(f"no live artifact {kind!r} for {key!r}")
        conn.execute(
            "INSERT INTO artifacts(relpath, kind, slot, payload, meta, updated_at) VALUES (?, ?, 'parked', ?, ?, ?) "
            "ON CONFLICT(relpath, kind, slot) DO UPDATE SET "
            "payload=excluded.payload, meta=excluded.meta, updated_at=excluded.updated_at",
            (key, kind, row["payload"], row["meta"], row["updated_at"]),
        )
        conn.execute("DELETE FROM artifacts WHERE relpath=? AND kind=? AND slot='live'", (key, kind))
    return get_artifact(conn, key, kind, "parked")


def unpark_artifact(conn, relpath, kind):
    """Restore a parked artifact to live verbatim, refusing to clobber a newer live row."""
    key = canonical_relpath(relpath)
    _check_kind(kind)
    with transaction(conn):
        row = conn.execute(
            "SELECT payload, meta, updated_at FROM artifacts WHERE relpath=? AND kind=? AND slot='parked'",
            (key, kind),
        ).fetchone()
        if row is None:
            raise StateStoreError(f"no parked artifact {kind!r} for {key!r}")
        live = conn.execute("SELECT 1 FROM artifacts WHERE relpath=? AND kind=? AND slot='live'", (key, kind)).fetchone()
        if live is not None:
            raise StateStoreError(f"{key!r} already has a live artifact for {kind!r}; refusing to overwrite")
        conn.execute(
            "INSERT INTO artifacts(relpath, kind, slot, payload, meta, updated_at) VALUES (?, ?, 'live', ?, ?, ?)",
            (key, kind, row["payload"], row["meta"], row["updated_at"]),
        )
        conn.execute("DELETE FROM artifacts WHERE relpath=? AND kind=? AND slot='parked'", (key, kind))
    return get_artifact(conn, key, kind, "live")


def drop_parked(conn, relpath, kind):
    """Delete the parked slot for one kind; True when a row was removed."""
    key = canonical_relpath(relpath)
    _check_kind(kind)
    with transaction(conn):
        cur = conn.execute("DELETE FROM artifacts WHERE relpath=? AND kind=? AND slot='parked'", (key, kind))
    return cur.rowcount > 0


def _entry_text(entry):
    if isinstance(entry, str):
        if not entry:
            raise StateStoreError("unresolved entry is empty")
        return entry
    try:
        return json.dumps(entry, ensure_ascii=False)
    except (TypeError, ValueError) as e:
        raise StateStoreError(f"unresolved entry is not JSON-serialisable: {e}") from e


def append_unresolved(conn, relpath, entry):
    """Append one unresolved queue row, allocating its seq inside the same transaction."""
    key = canonical_relpath(relpath)
    text = _entry_text(entry)
    now = time.time()
    with transaction(conn):
        _touch_episode(conn, key, now)
        seq = conn.execute("SELECT COALESCE(MAX(seq), -1) + 1 FROM unresolved WHERE relpath=?", (key,)).fetchone()[0]
        conn.execute(
            "INSERT INTO unresolved(relpath, seq, entry, updated_at) VALUES (?, ?, ?, ?)",
            (key, seq, text, now),
        )
    return seq


def list_unresolved(conn, relpath):
    """Every unresolved queue row for one episode, ordered by seq."""
    key = canonical_relpath(relpath)
    rows = conn.execute("SELECT seq, entry, updated_at FROM unresolved WHERE relpath=? ORDER BY seq", (key,)).fetchall()
    return [dict(row) for row in rows]


def delete_unresolved(conn, relpath, seq):
    """Remove one unresolved queue row by seq; True when it existed."""
    key = canonical_relpath(relpath)
    with transaction(conn):
        cur = conn.execute("DELETE FROM unresolved WHERE relpath=? AND seq=?", (key, int(seq)))
    return cur.rowcount > 0


def backup(conn, destination):
    """Online SQLite backup API copy, verified with integrity_check; never a raw WAL-pair copy."""
    dest = os.fspath(destination)
    main = conn.execute("PRAGMA database_list").fetchone()
    source = main[2] if main is not None else ""
    if source and os.path.realpath(dest) == os.path.realpath(source):
        raise StateStoreError(f"refusing to back up STATE_DB onto itself: {dest}")
    if source and os.path.exists(dest) and os.path.samefile(dest, source):
        raise StateStoreError(f"refusing to back up STATE_DB onto itself: {dest}")
    created = not os.path.exists(dest)
    try:
        parent = os.path.dirname(os.path.abspath(dest))
        if parent:
            os.makedirs(parent, exist_ok=True)
        dst = sqlite3.connect(dest)
        try:
            conn.backup(dst)
            result = dst.execute("PRAGMA integrity_check").fetchone()[0]
            if result != "ok":
                raise StateStoreError(f"backup of STATE_DB to {dest} failed integrity_check: {result}")
        finally:
            dst.close()
    except StateStoreError:
        if created:
            try:
                os.unlink(dest)
            except OSError:
                pass
        raise
    except sqlite3.Error as e:
        if created:
            try:
                os.unlink(dest)
            except OSError:
                pass
        raise StateStoreError(f"backup of STATE_DB to {dest} failed: {e}") from e
    return dest


def _main_init(args):
    conn = connect(args.db, environ=os.environ)
    try:
        version = conn.execute("PRAGMA user_version").fetchone()[0]
    finally:
        conn.close()
    print(f"{args.db}: schema version {version}")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog="state_store", description="DubTitlerr SQLite state store (not wired in yet)")
    parser.add_argument("--db", default=None, help="STATE_DB path (default: $STATE_DB or $CONFIG_DIR/state.db)")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("init", help="create or verify the local state database")
    backup_parser = sub.add_parser("backup", help="online backup of STATE_DB to a file")
    backup_parser.add_argument("destination")

    args = parser.parse_args(argv)
    args.db = os.fspath(args.db) if args.db is not None else db_path(os.environ)
    try:
        if args.command == "init":
            return _main_init(args)
        if args.command == "backup":
            conn = connect(args.db, environ=os.environ)
            try:
                dest = backup(conn, args.destination)
            finally:
                conn.close()
            print(f"backed up {args.db} to {dest}")
            return 0
    except StateStoreError as e:
        print(f"state_store: error: {e}", file=sys.stderr)
        return 1
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
