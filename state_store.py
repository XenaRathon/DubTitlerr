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
import hashlib
import json
import math
import os
import re
import sqlite3
import sys
import tempfile
import time
import unicodedata
import urllib.parse
import uuid

SCHEMA_VERSION = 1
BUSY_TIMEOUT_MS = 30000
STATE_DB_ENV = "STATE_DB"
MIGRATION_LEASE_OWNER = "state-migrate"
MIGRATION_LEASE_TTL = 300.0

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

# Legacy sidecar suffix for each moved kind; a parked slot carries STALE_SUFFIX.
KIND_SUFFIXES = {
    "done": ".dubtitles.done",
    "text-build": ".dubtitles.text-build",
    "stages": ".dubtitles.stages.json",
    "words": ".dubtitles.words.json",
    "conf": ".dubtitles.conf.json",
    "qc": ".dubtitles.qc.json",
    "repair.csv": ".dubtitles.repair.csv",
    "repair-summary": ".dubtitles.repair-summary.json",
    "publish_gate": ".dubtitles.publish_gate.json",
    "crash": ".dubtitles.crash.json",
    "fail": ".dubtitles.fail",
    "mux.log": ".dubtitles.mux.log",
}
STALE_SUFFIX = ".stale"
# Dependencies first; the completion stamp is committed and unlinked last per episode.
IMPORT_ORDER = (
    "words",
    "conf",
    "qc",
    "repair.csv",
    "repair-summary",
    "stages",
    "text-build",
    "crash",
    "fail",
    "publish_gate",
    "mux.log",
    "done",
)
_IMPORT_RANK = {kind: index for index, kind in enumerate(IMPORT_ORDER)}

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
    """
    CREATE TABLE store_meta(
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
    ) WITHOUT ROWID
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


def _safe_display(value):
    """A printable/JSON-safe form of a path that may contain surrogateescaped bytes."""
    if isinstance(value, bytes):
        return value.decode("utf-8", "backslashreplace")
    if not isinstance(value, str):
        return str(value)
    try:
        value.encode("utf-8")
        return value
    except UnicodeEncodeError:
        return value.encode("utf-8", "backslashreplace").decode("utf-8")


def _is_valid_utf8_text(value):
    try:
        value.encode("utf-8")
        return True
    except UnicodeEncodeError:
        return False


def _validate_exact_relpath(value):
    """Validate a library-relative POSIX path without normalising its Unicode spelling."""
    if not isinstance(value, str):
        raise InvalidRelpath("state key must be a string")
    if not value:
        raise InvalidRelpath("state key is empty")
    if "\x00" in value:
        raise InvalidRelpath("state key contains a NUL byte")
    if "\\" in value:
        raise InvalidRelpath(f"state key must be POSIX relative, not Windows-style: {_safe_display(value)!r}")
    if not _is_valid_utf8_text(value):
        raise InvalidRelpath(f"state path is not valid UTF-8: {_safe_display(value)!r}")
    if value.startswith("/") or re.match(r"^[A-Za-z]:", value) or value.startswith("//"):
        raise InvalidRelpath(f"state key must be relative to the library root: {_safe_display(value)!r}")
    parts = value.split("/")
    for part in parts:
        if part in ("", ".", ".."):
            raise InvalidRelpath(
                f"state key must be a canonical relative path without {part or 'empty'} segments: {_safe_display(value)!r}"
            )
    return "/".join(parts)


def canonical_relpath(value):
    """Validate and NFC-normalise a library-root-relative POSIX key."""
    if not isinstance(value, str):
        raise InvalidRelpath("state key must be a string")
    if not value:
        raise InvalidRelpath("state key is empty")
    if "\x00" in value:
        raise InvalidRelpath("state key contains a NUL byte")
    if "\\" in value:
        raise InvalidRelpath(f"state key must be POSIX relative, not Windows-style: {_safe_display(value)!r}")
    if not _is_valid_utf8_text(value):
        raise InvalidRelpath(f"state key is not valid UTF-8: {_safe_display(value)!r}")
    value = unicodedata.normalize("NFC", value)
    if value.startswith("/") or re.match(r"^[A-Za-z]:", value) or value.startswith("//"):
        raise InvalidRelpath(f"state key must be relative to the library root: {_safe_display(value)!r}")
    parts = value.split("/")
    for part in parts:
        if part in ("", ".", ".."):
            raise InvalidRelpath(
                f"state key must be a canonical relative path without {part or 'empty'} segments: {_safe_display(value)!r}"
            )
    return "/".join(parts)


def _ensure_contained(root_abs, dest, value):
    real_root = os.path.realpath(root_abs)
    real_dest = os.path.realpath(dest)
    try:
        inside = os.path.commonpath([real_root, real_dest]) == real_root
    except ValueError:
        inside = False
    if not inside:
        raise InvalidRelpath(f"state key escapes the library root through a symlink: {_safe_display(value)!r}")


def resolve_path(root, value):
    """Map a canonical key under `root`, refusing anything that would leave the root.

    Containment is checked on the resolved (realpath) root and destination, so a symlinked
    directory inside the library that points outside is refused, while a symlink whose target
    stays inside the root (mergerfs and user links) is allowed."""
    key = canonical_relpath(value)
    root_abs = os.path.abspath(os.fspath(root))
    dest = os.path.normpath(os.path.join(root_abs, *key.split("/")))
    if os.path.commonpath([root_abs, dest]) != root_abs:
        raise InvalidRelpath(f"state key escapes the library root: {_safe_display(value)!r}")
    _ensure_contained(root_abs, dest, value)
    return dest


def _resolve_exact_path(root, value):
    """Map an exact library-relative path under `root` without normalising its spelling."""
    key = _validate_exact_relpath(value)
    root_abs = os.path.abspath(os.fspath(root))
    dest = os.path.normpath(os.path.join(root_abs, *key.split("/")))
    if os.path.commonpath([root_abs, dest]) != root_abs:
        raise InvalidRelpath(f"state key escapes the library root: {_safe_display(value)!r}")
    _ensure_contained(root_abs, dest, value)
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
    # realpath first so a dangling symlink resolves to its missing target on the real
    # filesystem, instead of walking up from the symlink's local parent.
    current = os.path.realpath(path)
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


def _check_integrity(conn, target):
    """PRAGMA quick_check at connect; a corrupt data page fails closed naming STATE_DB."""
    rows = conn.execute("PRAGMA quick_check").fetchall()
    values = [row[0] for row in rows]
    if values != ["ok"]:
        raise StateStoreError(f"STATE_DB={target} failed integrity quick_check: {'; '.join(str(v) for v in values[:5])}")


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
        # Verify an existing schema and its pages before enabling WAL so a refused open does
        # not modify the file's journal mode. A new database is created and verified after the switch.
        if version == SCHEMA_VERSION:
            _verify_schema(conn, target)
            _check_integrity(conn, target)
            _enable_wal(conn, target)
        else:
            _enable_wal(conn, target)
            _create_or_verify_schema(conn, target)
            _check_integrity(conn, target)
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


def _library_root(root):
    """Canonical identity for a library root: same directory via symlink/relative form matches."""
    return os.path.realpath(os.path.abspath(os.fspath(root)))


def _stored_root(conn):
    if conn is None:
        return None
    table = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='store_meta'").fetchone()
    if table is None:
        return None
    row = conn.execute("SELECT value FROM store_meta WHERE key='library_root'").fetchone()
    return row[0] if row is not None else None


def _has_state_rows(conn):
    """True when any table that can hold rows without a parent does: unresolved and lease rows need an episodes row."""
    queries = ("SELECT 1 FROM episodes LIMIT 1", "SELECT 1 FROM artifacts LIMIT 1", "SELECT 1 FROM spend_entries LIMIT 1")
    return any(conn.execute(query).fetchone() is not None for query in queries)


def _write_root_binding(conn, root_key):
    conn.execute("CREATE TABLE IF NOT EXISTS store_meta(key TEXT PRIMARY KEY, value TEXT NOT NULL) WITHOUT ROWID")
    with transaction(conn):
        conn.execute("INSERT INTO store_meta(key, value) VALUES ('library_root', ?)", (root_key,))


def _check_or_bind_root(conn, root, *, action, bind, target):
    """Refuse a command whose root differs from the database's bound root (#386).

    import --apply establishes the bound root only for an unbound database with no state.
    An unbound database that already holds episodes, artifacts or spend entries is never bound implicitly:
    its real root is unknown, so guessing one could delete or write another root's rows."""
    root_key = _library_root(root)
    stored = _stored_root(conn)
    if stored is not None:
        if root_key != stored:
            raise StateStoreError(f"STATE_DB={target} is bound to library root {stored}; refusing to {action} {root_key}")
        return root_key
    if _has_state_rows(conn):
        raise StateStoreError(
            f"STATE_DB={target} is not bound to a library root and already holds state; "
            f"refusing to {action} {root_key}. Bind it explicitly with "
            f"`state_store bind {root_key} --db {target}`."
        )
    if action == "import":
        if bind:
            _write_root_binding(conn, root_key)
        return root_key
    if bind:
        raise StateStoreError(
            f"STATE_DB={target} is not bound to a library root; refusing to bind it implicitly during {action}. "
            f"Bind it explicitly with `state_store bind {root_key} --db {target}`."
        )
    return root_key


def bind_library(root, *, db=None):
    """Explicitly bind STATE_DB to a library root; refuse a database bound to another root."""
    target = os.fspath(db) if db is not None else db_path(os.environ)
    if not os.path.isdir(os.fspath(root)):
        raise StateStoreError(f"library root does not exist: {root}")
    conn = connect(target, environ=os.environ)
    try:
        root_key = _library_root(root)
        stored = _stored_root(conn)
        if stored is not None:
            if root_key != stored:
                raise StateStoreError(f"STATE_DB={target} is bound to library root {stored}; refusing to bind {root_key}")
            return {"db": target, "root": root_key, "bound": False}
        _write_root_binding(conn, root_key)
        return {"db": target, "root": root_key, "bound": True}
    finally:
        conn.close()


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


def _classify_legacy_name(name):
    """(kind, slot, suffix) for a moved state filename, or None for any other file."""
    for suffix, kind in sorted(_SUFFIX_KINDS.items(), key=lambda item: len(item[0]), reverse=True):
        if name.endswith(suffix + STALE_SUFFIX):
            return kind, "parked", suffix + STALE_SUFFIX
        if name.endswith(suffix):
            return kind, "live", suffix
    return None


_SUFFIX_KINDS = {suffix: kind for kind, suffix in KIND_SUFFIXES.items()}


def _entry_rank(entry):
    kind, slot = entry["kind"], entry["slot"]
    if kind == "done":
        return (2, 0 if slot == "live" else 1, 0)
    return (0 if slot == "live" else 1, _IMPORT_RANK.get(kind, len(IMPORT_ORDER)), 0)


def _scan_legacy(root):
    """Every moved state sidecar under root, sorted dependencies-first with done last.

    Deliverables, mux backups, recovery markers, foreign .bak/.tmp files and every other
    name are ignored. Symlinked state files and symlinked directories are reported as skipped
    rather than followed; names that are not valid UTF-8 are skipped and reported too."""
    root_abs = os.path.abspath(os.fspath(root))
    if not os.path.isdir(root_abs):
        raise StateStoreError(f"library root does not exist: {root}")
    entries = []
    skipped = []

    def walk_error(error):
        rel = os.path.relpath(error.filename or root_abs, root_abs).replace(os.sep, "/")
        skipped.append({"path": _safe_display(rel), "reason": f"unreadable directory: {error.strerror or error}"})

    for dirpath, dirnames, filenames in os.walk(root_abs, followlinks=False, onerror=walk_error):
        dirnames[:] = sorted(dirnames)
        for dirname in dirnames:
            full = os.path.join(dirpath, dirname)
            if os.path.islink(full):
                rel = os.path.relpath(full, root_abs).replace(os.sep, "/")
                skipped.append({"path": _safe_display(rel), "reason": "symlinked directory"})
        for filename in sorted(filenames):
            classified = _classify_legacy_name(filename)
            if classified is None:
                continue
            path = os.path.join(dirpath, filename)
            relfile = os.path.relpath(path, root_abs).replace(os.sep, "/")
            if os.path.islink(path):
                skipped.append({"path": _safe_display(relfile), "reason": "symlink"})
                continue
            kind, slot, suffix = classified
            try:
                key = canonical_relpath(relfile[: -len(suffix)])
            except InvalidRelpath as e:
                skipped.append({"path": _safe_display(relfile), "reason": str(e)})
                continue
            parent = os.path.dirname(path)
            try:
                pst = os.stat(parent)
                parent_mtime_ns = pst.st_mtime_ns
                parent_atime_ns = pst.st_atime_ns
            except OSError:
                parent_mtime_ns = None
                parent_atime_ns = None
            entries.append(
                {
                    "path": path,
                    "relfile": relfile,
                    "relpath": key,
                    "kind": kind,
                    "slot": slot,
                    "suffix": suffix,
                    "parent_mtime_ns": parent_mtime_ns,
                    "parent_atime_ns": parent_atime_ns,
                }
            )
    entries.sort(key=lambda entry: (entry["relpath"], _entry_rank(entry), entry["kind"], entry["slot"]))
    return entries, skipped


def census(root):
    """Dry-run inventory of the moved state sidecars under root; changes nothing."""
    entries, skipped = _scan_legacy(root)
    kinds = {kind: {"live": 0, "parked": 0} for kind in KIND_SUFFIXES}
    episodes = set()
    for entry in entries:
        kinds[entry["kind"]][entry["slot"]] += 1
        episodes.add(entry["relpath"])
    return {
        "root": os.fspath(root),
        "episodes": len(episodes),
        "files": len(entries),
        "kinds": kinds,
        "skipped": skipped,
    }


def _has_unreadable_skip(skipped):
    return any(str(entry.get("reason", "")).startswith("unreadable directory") for entry in skipped)


def _artifact_suffix(kind, slot="live"):
    _check_kind(kind)
    _check_slot(slot)
    return KIND_SUFFIXES[kind] + (STALE_SUFFIX if slot == "parked" else "")


def _open_readonly(target):
    """Open an existing STATE_DB read-only for dry-run planning without creating or writing it.

    An idle WAL database is opened with SQLite's immutable flag so planning creates no
    -wal/-shm sidecars and works when the config directory is read-only. If a writer has
    left uncheckpointed WAL bytes, it falls back to mode=ro (SQLite may then create the
    shared-memory sidecar). Network/FUSE locations are refused like connect()."""
    if target == ":memory:":
        return None
    _check_local_filesystem(os.fspath(target))
    if not os.path.exists(target):
        return None
    path = os.path.abspath(os.fspath(target))
    wal_path = path + "-wal"
    try:
        wal_pending = os.path.exists(wal_path) and os.path.getsize(wal_path) > 0
    except OSError:
        wal_pending = False
    params = "mode=ro" if wal_pending else "mode=ro&immutable=1"
    uri = "file:" + urllib.parse.quote(path, safe="/") + "?" + params
    try:
        conn = sqlite3.connect(uri, uri=True, isolation_level=None, timeout=BUSY_TIMEOUT_MS / 1000)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout=30000")  # keep in sync with BUSY_TIMEOUT_MS
        rows = conn.execute("PRAGMA quick_check").fetchall()
        values = [row[0] for row in rows]
        if values != ["ok"]:
            raise StateStoreError(f"STATE_DB={path} failed integrity quick_check: {'; '.join(str(v) for v in values[:5])}")
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "artifacts" not in tables:
            raise StateStoreError(f"STATE_DB={path} schema is missing tables: artifacts")
    except StateStoreError:
        if "conn" in locals():
            conn.close()
        raise
    except sqlite3.DatabaseError as e:
        if "conn" in locals():
            conn.close()
        raise StateStoreError(f"STATE_DB={path} is not a usable SQLite database: {e}") from e
    return conn


def _read_legacy(path):
    """Read a legacy sidecar through one fd, refusing symlinks; returns (bytes, fstat)."""
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(path, flags)
    except OSError as e:
        raise StateStoreError(f"cannot read legacy state file {path}: {e}") from e
    try:
        st = os.fstat(fd)
        chunks = []
        while True:
            chunk = os.read(fd, 1 << 20)
            if not chunk:
                break
            chunks.append(chunk)
        return b"".join(chunks), st
    except OSError as e:
        raise StateStoreError(f"cannot read legacy state file {path}: {e}") from e
    finally:
        os.close(fd)


def _import_meta(entry, st, data):
    meta = {
        "legacy_path": entry["relfile"],
        "size": st.st_size,
        "mtime_ns": st.st_mtime_ns,
        "atime_ns": st.st_atime_ns,
        "mode": st.st_mode & 0o7777,
        "uid": st.st_uid,
        "gid": st.st_gid,
        "sha256": hashlib.sha256(data).hexdigest(),
        "source": "import",
        "imported_at": time.time(),
    }
    if entry.get("parent_mtime_ns") is not None:
        meta["parent_mtime_ns"] = entry["parent_mtime_ns"]
        meta["parent_atime_ns"] = entry.get("parent_atime_ns", entry["parent_mtime_ns"])
    return meta


def _row_matches_file(row, data, st):
    if row["payload"] != data:
        return False, "different payload"
    meta = row.get("meta") if isinstance(row.get("meta"), dict) else {}
    if "size" in meta and meta["size"] != st.st_size:
        return False, "different size"
    if "mtime_ns" in meta and meta["mtime_ns"] != st.st_mtime_ns:
        return False, "newer or different modification time"
    if "sha256" in meta and meta["sha256"] != hashlib.sha256(data).hexdigest():
        return False, "different checksum"
    return True, None


def _unlink_verified(path, st, expected_data):
    """Remove a legacy file only if its identity, metadata and current bytes still match the import."""
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(path, flags)
    except FileNotFoundError:
        return
    except OSError as e:
        raise StateStoreError(f"cannot inspect legacy state file {path}: {e}") from e
    try:
        current = os.fstat(fd)
        if (
            (current.st_dev, current.st_ino) != (st.st_dev, st.st_ino)
            or current.st_size != st.st_size
            or current.st_mtime_ns != st.st_mtime_ns
        ):
            raise StateStoreError(f"legacy state file changed during import and was not removed: {path}")
        remaining = len(expected_data) + 1
        chunks = []
        while remaining > 0:
            chunk = os.read(fd, min(65536, remaining))
            if not chunk:
                break
            chunks.append(chunk)
            remaining -= len(chunk)
        current_bytes = b"".join(chunks)
    finally:
        os.close(fd)
    if current_bytes != expected_data:
        raise StateStoreError(f"legacy state file changed during import and was not removed: {path}")
    try:
        current = os.lstat(path)
    except FileNotFoundError:
        return
    except OSError as e:
        raise StateStoreError(f"cannot inspect legacy state file {path}: {e}") from e
    if (
        (current.st_dev, current.st_ino) != (st.st_dev, st.st_ino)
        or current.st_size != st.st_size
        or current.st_mtime_ns != st.st_mtime_ns
    ):
        raise StateStoreError(f"legacy state file changed during import and was not removed: {path}")
    try:
        os.unlink(path)
    except OSError as e:
        raise StateStoreError(f"could not remove imported legacy state file {path}: {e}") from e


class MigrationLeaseLost(StateStoreError):
    """This run no longer owns the migration lease for an episode."""


def _refuse_active_leases(conn, target, action, relpaths=None):
    now = time.time()
    rows = conn.execute(
        "SELECT relpath, owner, expires_at FROM episode_leases WHERE expires_at IS NULL OR expires_at > ? ORDER BY relpath",
        (now,),
    ).fetchall()
    if relpaths is not None:
        affected = {canonical_relpath(relpath) for relpath in relpaths}
        rows = [row for row in rows if row["relpath"] in affected]
    if not rows:
        return
    owners = sorted({row["owner"] for row in rows if row["owner"]})
    owner_text = f" ({', '.join(owners)})" if owners else ""
    if owners == [MIGRATION_LEASE_OWNER]:
        expiries = [row["expires_at"] for row in rows if row["expires_at"] is not None]
        wait = max(0, math.ceil(max(expiries) - now)) if expiries else None
        expiry_text = f" and expires in up to {wait} s" if wait is not None else ""
        raise StateStoreError(
            f"STATE_DB={target} has {len(rows)} active episode lease(s){owner_text} from another migration run "
            f"(still running, or crashed){expiry_text}; wait for it to finish or expire, or delete the state-migrate row "
            f"before {action}"
        )
    raise StateStoreError(
        f"STATE_DB={target} has {len(rows)} active episode lease(s){owner_text}; "
        f"stop the pipeline or clear leases before {action}"
    )


def _acquire_episode_lease(conn, relpath):
    """Take one episode's migration lease when its loop reaches it.

    Returns ``(token, None)`` when acquired, or ``(None, reason)`` when another active lease
    is held, so the caller can skip that episode and carry on with the rest."""
    key = canonical_relpath(relpath)
    now = time.time()
    with transaction(conn):
        row = conn.execute(
            "SELECT owner, expires_at FROM episode_leases WHERE relpath=?",
            (key,),
        ).fetchone()
        if row is not None and (row["expires_at"] is None or row["expires_at"] > now):
            owner = row["owner"] or "another worker"
            return None, f"episode is leased by {owner}"
        if row is not None:
            conn.execute(
                "DELETE FROM episode_leases WHERE relpath=? AND expires_at IS NOT NULL AND expires_at <= ?",
                (key, now),
            )
        _touch_episode(conn, key, now)
        token = uuid.uuid4().hex
        conn.execute(
            "INSERT INTO episode_leases(relpath, owner, token, acquired_at, renewed_at, expires_at) VALUES(?,?,?,?,?,?)",
            (key, MIGRATION_LEASE_OWNER, token, now, now, now + MIGRATION_LEASE_TTL),
        )
    return token, None


def _verify_migration_lease(conn, relpath, token):
    """Confirm this run still owns the episode lease and renew it before touching files.

    Expiry alone is not a takeover: if no other owner replaced the row, renewing our own token
    lets an episode whose files take longer than the TTL finish. A changed token or owner is a
    takeover and raises ``MigrationLeaseLost``."""
    key = canonical_relpath(relpath)
    now = time.time()

    def check_and_renew():
        row = conn.execute(
            "SELECT owner, token FROM episode_leases WHERE relpath=?",
            (key,),
        ).fetchone()
        if row is None or row["token"] != token or row["owner"] != MIGRATION_LEASE_OWNER:
            raise MigrationLeaseLost(f"migration lease for {key} was lost or replaced")
        cur = conn.execute(
            "UPDATE episode_leases SET renewed_at=?, expires_at=? WHERE relpath=? AND token=? AND owner=?",
            (now, now + MIGRATION_LEASE_TTL, key, token, MIGRATION_LEASE_OWNER),
        )
        if cur.rowcount != 1:
            raise MigrationLeaseLost(f"migration lease for {key} was lost or replaced")

    if conn.in_transaction:
        check_and_renew()
    else:
        with transaction(conn):
            check_and_renew()


def _release_migration_lease(conn, relpath, token):
    if token is None:
        return
    key = canonical_relpath(relpath)
    try:
        if conn.in_transaction:
            conn.execute(
                "DELETE FROM episode_leases WHERE relpath=? AND token=? AND owner=?",
                (key, token, MIGRATION_LEASE_OWNER),
            )
            return
        with transaction(conn):
            conn.execute(
                "DELETE FROM episode_leases WHERE relpath=? AND token=? AND owner=?",
                (key, token, MIGRATION_LEASE_OWNER),
            )
    except sqlite3.Error:
        pass


def _record_lease_skip(result, relpath, reason, *, key="path"):
    display = _safe_display(relpath)
    result["skipped"].append({key: display, "reason": reason})
    result["lease_skips"].append({"relpath": display, "reason": reason})


def _report_lease_skips(result):
    for entry in result.get("lease_skips", []):
        print(f"state_store: skipped leased episode {entry['relpath']}: {entry['reason']}", file=sys.stderr)


def import_library(root, *, db=None, apply=False):
    """Import legacy sidecars into STATE_DB, commit each row, then unlink its file.

    Dry-run by default. Dependencies go first and the .done stamp last per episode; an
    interrupted run resumes because committed rows match their leftover files. A conflict
    with a newer or different file stops without overwriting the row or removing the file."""
    target = os.fspath(db) if db is not None else db_path(os.environ)
    entries, skipped = _scan_legacy(root)
    result = {
        "apply": bool(apply),
        "root": os.fspath(root),
        "db": target,
        "scanned": len(entries),
        "would_import": 0,
        "imported": 0,
        "already": 0,
        "removed": 0,
        "conflicts": [],
        "errors": [],
        "skipped": skipped,
        "lease_skips": [],
        "files": [],
    }
    conn = connect(target, environ=os.environ) if apply else _open_readonly(target)
    try:
        if conn is not None:
            _check_or_bind_root(conn, root, action="import", bind=bool(apply), target=target)
        affected = [entry["relpath"] for entry in entries]
        if apply or conn is not None:
            _refuse_active_leases(conn, target, "import", affected)
        index = 0
        while index < len(entries):
            relpath = entries[index]["relpath"]
            end = index + 1
            while end < len(entries) and entries[end]["relpath"] == relpath:
                end += 1
            episode_entries = entries[index:end]
            index = end
            token = None
            if apply:
                token, blocker = _acquire_episode_lease(conn, relpath)
                if token is None:
                    _record_lease_skip(result, relpath, blocker, key="path")
                    continue
            try:
                for entry in episode_entries:
                    if apply:
                        try:
                            _verify_migration_lease(conn, entry["relpath"], token)
                        except MigrationLeaseLost as e:
                            _record_lease_skip(result, relpath, str(e), key="path")
                            break
                    path = entry["path"]
                    try:
                        data, st = _read_legacy(path)
                    except StateStoreError as e:
                        result["errors"].append({"path": entry["relfile"], "reason": str(e)})
                        continue
                    row = get_artifact(conn, entry["relpath"], entry["kind"], entry["slot"]) if conn is not None else None
                    if row is not None:
                        matches, reason = _row_matches_file(row, data, st)
                        if not matches:
                            conflict = {"path": entry["relfile"], "reason": reason}
                            if apply:
                                raise StateStoreError(
                                    f"import conflict for {entry['relfile']}: {reason}; existing row kept, file left in place"
                                )
                            result["conflicts"].append(conflict)
                            continue
                        if apply:
                            try:
                                _verify_migration_lease(conn, entry["relpath"], token)
                            except MigrationLeaseLost as e:
                                _record_lease_skip(result, relpath, str(e), key="path")
                                break
                            _unlink_verified(path, st, data)
                            result["removed"] += 1
                        result["already"] += 1
                        result["files"].append(
                            {"path": entry["relfile"], "kind": entry["kind"], "slot": entry["slot"], "action": "already"}
                        )
                        continue
                    if apply:
                        meta = _import_meta(entry, st, data)
                        put_artifact(conn, entry["relpath"], entry["kind"], data, meta=meta, slot=entry["slot"])
                        result["imported"] += 1
                        try:
                            _verify_migration_lease(conn, entry["relpath"], token)
                        except MigrationLeaseLost as e:
                            _record_lease_skip(result, relpath, str(e), key="path")
                            break
                        _unlink_verified(path, st, data)
                        result["removed"] += 1
                        action = "imported"
                    else:
                        result["would_import"] += 1
                        action = "would-import"
                    result["files"].append(
                        {"path": entry["relfile"], "kind": entry["kind"], "slot": entry["slot"], "action": action}
                    )
            finally:
                if token is not None:
                    _release_migration_lease(conn, relpath, token)
    finally:
        if conn is not None:
            conn.close()
    return result


def _meta_mtime_ns(meta):
    value = meta.get("mtime_ns")
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    value = meta.get("mtime")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return int(round(value * 1_000_000_000))
    return None


def _meta_atime_ns(meta, mtime_ns):
    value = meta.get("atime_ns")
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    return mtime_ns


def _export_file_state(dest, payload, meta):
    if not os.path.exists(dest):
        return "missing"
    try:
        st = os.stat(dest)
        with open(dest, "rb") as f:
            current = f.read()
    except OSError:
        return "unreadable"
    if current != payload:
        return "different"
    mtime_ns = _meta_mtime_ns(meta)
    if mtime_ns is not None and st.st_mtime_ns != mtime_ns:
        return "metadata"
    mode = meta.get("mode")
    if isinstance(mode, int) and not isinstance(mode, bool) and (st.st_mode & 0o7777) != (mode & 0o7777):
        return "metadata"
    return "current"


def _legacy_export_relpath(row):
    """(relative path, None) to write back, preferring the original legacy_path spelling."""
    suffix = _artifact_suffix(row["kind"], row["slot"])
    meta = row.get("meta") if isinstance(row.get("meta"), dict) else {}
    legacy = meta.get("legacy_path")
    if isinstance(legacy, str) and legacy:
        try:
            _validate_exact_relpath(legacy)
        except InvalidRelpath as e:
            return None, f"invalid legacy_path in meta: {e}"
        if legacy.endswith(suffix):
            try:
                if canonical_relpath(legacy[: -len(suffix)]) == row["relpath"]:
                    return legacy, None
            except InvalidRelpath:
                pass
    return row["relpath"] + suffix, None


def _write_export_file(dest, payload, meta):
    parent = os.path.dirname(dest) or "."
    try:
        os.makedirs(parent, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=parent, prefix=os.path.basename(dest) + ".", suffix=".tmp")
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(payload)
                f.flush()
                os.fsync(f.fileno())
            uid = meta.get("uid")
            gid = meta.get("gid")
            if isinstance(uid, int) and not isinstance(uid, bool) and isinstance(gid, int) and not isinstance(gid, bool):
                try:
                    os.chown(tmp, uid, gid)
                except OSError:
                    pass
            mode = meta.get("mode")
            if not isinstance(mode, int) or isinstance(mode, bool):
                mode = 0o644
            os.chmod(tmp, mode & 0o7777)
            mtime_ns = _meta_mtime_ns(meta)
            if mtime_ns is not None:
                os.utime(tmp, ns=(_meta_atime_ns(meta, mtime_ns), mtime_ns))
            os.replace(tmp, dest)
            tmp = None
        finally:
            if tmp is not None:
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
    except OSError as e:
        raise StateStoreError(f"could not export state file {dest}: {e}") from e


def export_library(root, *, db=None, apply=False, kind=None, force=False):
    """Export rows back to legacy sidecars byte-for-byte with their recorded mtime/mode.

    Dry-run by default; --apply writes atomically and keeps the rows. --kind limits the
    export to one artifact kind (live and parked). A differing or unreadable destination is a
    conflict: it is skipped and reported, in the dry run as in the real run, unless force is set."""
    target = os.fspath(db) if db is not None else db_path(os.environ)
    if kind is not None:
        _check_kind(kind)
    if not os.path.isdir(os.fspath(root)):
        raise StateStoreError(f"library root does not exist: {root}")
    result = {
        "apply": bool(apply),
        "root": os.fspath(root),
        "db": target,
        "kind": kind,
        "rows": 0,
        "written": 0,
        "current": 0,
        "would_write": 0,
        "mismatched": 0,
        "skipped": [],
        "lease_skips": [],
        "files": [],
    }
    if apply:
        if target != ":memory:" and not os.path.exists(target):
            raise StateStoreError(f"STATE_DB={target} not found")
        conn = connect(target, environ=os.environ)
    else:
        conn = _open_readonly(target)
    if conn is None:
        return result
    parent_restores = {}
    try:
        _check_or_bind_root(conn, root, action="export", bind=bool(apply), target=target)
        if kind is None:
            raw_rows = conn.execute("SELECT relpath, kind, slot, payload, meta, updated_at FROM artifacts").fetchall()
        else:
            raw_rows = conn.execute(
                "SELECT relpath, kind, slot, payload, meta, updated_at FROM artifacts WHERE kind=?", (kind,)
            ).fetchall()
        rows = [_row(row) for row in raw_rows]
        rows.sort(key=lambda row: (row["relpath"], _entry_rank(row), row["kind"], row["slot"]))
        result["rows"] = len(rows)
        affected = [row["relpath"] for row in rows]
        if apply or conn is not None:
            _refuse_active_leases(conn, target, "export", affected)
        index = 0
        while index < len(rows):
            relpath = rows[index]["relpath"]
            end = index + 1
            while end < len(rows) and rows[end]["relpath"] == relpath:
                end += 1
            episode_rows = rows[index:end]
            index = end
            token = None
            if apply:
                token, blocker = _acquire_episode_lease(conn, relpath)
                if token is None:
                    _record_lease_skip(result, relpath, blocker, key="path")
                    continue
            try:
                for row in episode_rows:
                    if apply:
                        try:
                            _verify_migration_lease(conn, row["relpath"], token)
                        except MigrationLeaseLost as e:
                            _record_lease_skip(result, relpath, str(e), key="path")
                            break
                    rel_out, problem = _legacy_export_relpath(row)
                    if problem is not None:
                        meta = row.get("meta") if isinstance(row.get("meta"), dict) else {}
                        result["skipped"].append(
                            {"path": _safe_display(meta.get("legacy_path") or row["relpath"]), "reason": problem}
                        )
                        continue
                    try:
                        dest = _resolve_exact_path(root, rel_out)
                    except InvalidRelpath as e:
                        result["skipped"].append({"path": _safe_display(rel_out), "reason": str(e)})
                        continue
                    meta = row["meta"]
                    state = _export_file_state(dest, row["payload"], meta)
                    if state in ("different", "unreadable"):
                        result["mismatched"] += 1
                    if state == "current":
                        result["current"] += 1
                        action = "current"
                    elif state in ("different", "unreadable") and not force:
                        result["skipped"].append(
                            {
                                "path": _safe_display(rel_out),
                                "reason": (
                                    "destination cannot be read; pass --force to overwrite it"
                                    if state == "unreadable"
                                    else "destination differs; pass --force to overwrite it"
                                ),
                            }
                        )
                        continue
                    elif apply:
                        try:
                            _verify_migration_lease(conn, row["relpath"], token)
                        except MigrationLeaseLost as e:
                            _record_lease_skip(result, relpath, str(e), key="path")
                            break
                        parent_mtime_ns = meta.get("parent_mtime_ns")
                        if isinstance(parent_mtime_ns, int) and not isinstance(parent_mtime_ns, bool):
                            parent_atime_ns = meta.get("parent_atime_ns")
                            if not isinstance(parent_atime_ns, int) or isinstance(parent_atime_ns, bool):
                                parent_atime_ns = parent_mtime_ns
                            parent_dir = os.path.dirname(dest)
                            previous = parent_restores.get(parent_dir)
                            if previous is None or parent_mtime_ns < previous[1]:
                                parent_restores[parent_dir] = (parent_atime_ns, parent_mtime_ns)
                        _write_export_file(dest, row["payload"], meta)
                        result["written"] += 1
                        action = "written"
                    else:
                        result["would_write"] += 1
                        action = state
                    result["files"].append(
                        {
                            "path": rel_out,
                            "kind": row["kind"],
                            "slot": row["slot"],
                            "action": action,
                        }
                    )
            finally:
                if token is not None:
                    _release_migration_lease(conn, relpath, token)
        if apply:
            for parent_dir, (atime_ns, mtime_ns) in parent_restores.items():
                try:
                    if os.path.isdir(parent_dir):
                        os.utime(parent_dir, ns=(atime_ns, mtime_ns))
                except OSError:
                    pass
    finally:
        if conn is not None:
            conn.close()
    return result


PRUNE_MAX_CANDIDATE_FRACTION = 0.10


def _locate_nfc_dir(root_abs, parts):
    """(directory path, skip_reason) for NFC components, matching on-disk NFD names."""
    current = root_abs
    for component in parts:
        try:
            entries = list(os.scandir(current))
        except (FileNotFoundError, NotADirectoryError):
            return None, None
        except OSError as e:
            return None, f"cannot scan parent directory: {e}"
        matches = []
        for entry in entries:
            try:
                name_nfc = unicodedata.normalize("NFC", entry.name)
            except (TypeError, ValueError, UnicodeError):
                continue
            if name_nfc == component:
                matches.append(entry)
        if not matches:
            return None, None
        if len(matches) > 1:
            return None, f"ambiguous directory name after NFC normalisation: {_safe_display(component)}"
        entry = matches[0]
        path = os.path.join(current, entry.name)
        try:
            _ensure_contained(root_abs, path, component)
        except InvalidRelpath as e:
            return None, str(e)
        try:
            if not entry.is_dir():
                return None, None
        except OSError as e:
            return None, f"cannot inspect directory {_safe_display(path)}: {e}"
        current = path
    return current, None


def _episode_video_state(root, relpath):
    """(present, skip_reason) for an episode's video, matching extensions case-insensitively.

    Paths are looked up component by component, comparing NFC-normalised names on both sides,
    so NFD directories and file names on Linux are found. A path that resolves outside the
    library root through a symlink is reported as skipped instead of being treated as missing,
    so prune never deletes rows it cannot safely inspect."""
    try:
        key = canonical_relpath(relpath)
    except InvalidRelpath as e:
        return False, str(e)
    root_abs = os.path.abspath(os.fspath(root))
    parts = key.split("/")
    parent, reason = _locate_nfc_dir(root_abs, parts[:-1])
    if reason is not None:
        return False, reason
    if parent is None:
        return False, None
    base = unicodedata.normalize("NFC", parts[-1])
    wanted = {base.casefold() + ext for ext in (".mkv", ".mp4", ".m4v")}
    try:
        with os.scandir(parent) as entries:
            for entry in entries:
                try:
                    name_nfc = unicodedata.normalize("NFC", entry.name)
                except (TypeError, ValueError, UnicodeError):
                    continue
                if name_nfc.casefold() in wanted:
                    try:
                        if entry.is_file():
                            return True, None
                    except OSError as e:
                        return False, f"cannot inspect video {_safe_display(name_nfc)}: {e}"
    except (FileNotFoundError, NotADirectoryError):
        return False, None
    except OSError as e:
        return False, f"cannot scan parent directory: {e}"
    return False, None


def prune(root, *, db=None, apply=False, force=False):
    """Drop episodes whose media file no longer exists under root; dry-run by default."""
    target = os.fspath(db) if db is not None else db_path(os.environ)
    if not os.path.isdir(os.fspath(root)):
        raise StateStoreError(f"library root does not exist: {root}")
    result = {
        "apply": bool(apply),
        "root": os.fspath(root),
        "db": target,
        "episodes": 0,
        "kept": 0,
        "candidates": [],
        "skipped": [],
        "lease_skips": [],
        "removed": 0,
    }
    if apply:
        if target != ":memory:" and not os.path.exists(target):
            raise StateStoreError(f"STATE_DB={target} not found")
        conn = connect(target, environ=os.environ)
    else:
        conn = _open_readonly(target)
    if conn is None:
        return result
    try:
        _check_or_bind_root(conn, root, action="prune", bind=bool(apply), target=target)
        episodes = [row[0] for row in conn.execute("SELECT relpath FROM episodes ORDER BY relpath").fetchall()]
        result["episodes"] = len(episodes)
        if apply or conn is not None:
            _refuse_active_leases(conn, target, "prune", episodes)
        candidates = []
        skipped = []
        for relpath in episodes:
            present, reason = _episode_video_state(root, relpath)
            if reason is not None:
                skipped.append({"relpath": _safe_display(relpath), "reason": reason})
                continue
            if not present:
                candidates.append(relpath)
        result["candidates"] = candidates
        result["skipped"] = skipped
        result["kept"] = len(episodes) - len(candidates)
        present_count = len(episodes) - len(candidates) - len(skipped)
        if not force and episodes and candidates:
            if present_count == 0:
                raise StateStoreError(
                    f"prune refused: no episode video was found under {root} (library missing or unmounted?); "
                    "pass --force to override"
                )
            fraction = len(candidates) / len(episodes)
            if fraction > PRUNE_MAX_CANDIDATE_FRACTION:
                raise StateStoreError(
                    f"prune refused: {len(candidates)} of {len(episodes)} episodes ({fraction:.0%}) have no video, "
                    "more than 10% (library missing or unmounted?); pass --force to override"
                )
        if apply and candidates:
            for relpath in candidates:
                token, blocker = _acquire_episode_lease(conn, relpath)
                if token is None:
                    _record_lease_skip(result, relpath, blocker, key="relpath")
                    continue
                try:
                    with transaction(conn):
                        _verify_migration_lease(conn, relpath, token)
                        conn.execute("DELETE FROM episodes WHERE relpath=?", (relpath,))
                    result["removed"] += 1
                except MigrationLeaseLost as e:
                    _record_lease_skip(result, relpath, str(e), key="relpath")
                finally:
                    _release_migration_lease(conn, relpath, token)
            result["kept"] = len(episodes) - result["removed"]
    finally:
        if conn is not None:
            conn.close()
    return result


def _main_init(args):
    conn = connect(args.db, environ=os.environ)
    try:
        version = conn.execute("PRAGMA user_version").fetchone()[0]
    finally:
        conn.close()
    print(f"{args.db}: schema version {version}")
    return 0


def _print_census(result):
    print(f"census: {result['files']} state file(s) for {result['episodes']} episode(s) under {result['root']}")
    for kind in sorted(result["kinds"]):
        counts = result["kinds"][kind]
        if counts["live"] or counts["parked"]:
            print(f"  {kind}: {counts['live']} live, {counts['parked']} parked")
    if result["skipped"]:
        print(f"  skipped: {len(result['skipped'])}")
        for entry in result["skipped"]:
            print(f"  SKIPPED {entry['path']}: {entry['reason']}")


def _print_import(result):
    mode = "apply" if result["apply"] else "dry run"
    print(f"import: {result['scanned']} state file(s) under {result['root']} ({mode})")
    print(
        f"  imported: {result['imported']}, already: {result['already']}, "
        f"would_import: {result['would_import']}, removed: {result['removed']}"
    )
    for conflict in result["conflicts"]:
        print(f"  CONFLICT {conflict['path']}: {conflict['reason']}")
    for error in result["errors"]:
        print(f"  ERROR {error['path']}: {error['reason']}")
    for entry in result["skipped"]:
        print(f"  SKIPPED {entry['path']}: {entry['reason']}")


def _print_export(result):
    mode = "apply" if result["apply"] else "dry run"
    print(f"export: {result['rows']} row(s) under {result['root']} ({mode})")
    print(
        f"  written: {result['written']}, current: {result['current']}, "
        f"would_write: {result['would_write']}, mismatched: {result['mismatched']}"
    )
    for entry in result.get("skipped", []):
        print(f"  SKIPPED {entry['path']}: {entry['reason']}")


def _print_prune(result):
    mode = "apply" if result["apply"] else "dry run"
    print(
        f"prune: {result['episodes']} episode(s), {result['kept']} kept, "
        f"{len(result['candidates'])} candidate(s), {len(result['skipped'])} skipped ({mode})"
    )
    skipped_paths = {entry["relpath"] for entry in result["skipped"]}
    for relpath in result["candidates"]:
        if relpath in skipped_paths:
            continue
        print(f"  {'REMOVED' if result['apply'] else 'WOULD REMOVE'} {relpath}")
    for entry in result["skipped"]:
        print(f"  SKIPPED {entry['relpath']}: {entry['reason']}")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="state_store", description="DubTitlerr SQLite state store (not wired in yet)")
    parser.add_argument("--db", default=None, help="STATE_DB path (default: $STATE_DB or $CONFIG_DIR/state.db)")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("init", help="create or verify the local state database")
    backup_parser = sub.add_parser("backup", help="online backup of STATE_DB to a file")
    backup_parser.add_argument("destination")

    def add_db_option(command_parser):
        command_parser.add_argument("--db", default=argparse.SUPPRESS, help=argparse.SUPPRESS)

    bind_parser = sub.add_parser("bind", help="bind STATE_DB to a library root")
    bind_parser.add_argument("root")
    bind_parser.add_argument("--json", action="store_true")
    add_db_option(bind_parser)

    census_parser = sub.add_parser("census", help="dry-run inventory of legacy state sidecars")
    census_parser.add_argument("root")
    census_parser.add_argument("--json", action="store_true")
    add_db_option(census_parser)

    import_parser = sub.add_parser("import", help="import legacy state sidecars into STATE_DB (dry run default)")
    import_parser.add_argument("root")
    import_parser.add_argument("--apply", action="store_true")
    import_parser.add_argument("--json", action="store_true")
    add_db_option(import_parser)

    export_parser = sub.add_parser("export", help="export STATE_DB rows back to legacy sidecars (dry run default)")
    export_parser.add_argument("root")
    export_parser.add_argument("--apply", action="store_true")
    export_parser.add_argument("--force", action="store_true", help="overwrite differing destination files")
    export_parser.add_argument("--kind", default=None)
    export_parser.add_argument("--json", action="store_true")
    add_db_option(export_parser)

    prune_parser = sub.add_parser("prune", help="drop rows whose media file disappeared (dry run default)")
    prune_parser.add_argument("root")
    prune_parser.add_argument("--apply", action="store_true")
    prune_parser.add_argument("--force", action="store_true", help="override the missing/unmounted library guard")
    prune_parser.add_argument("--json", action="store_true")
    add_db_option(prune_parser)

    args = parser.parse_args(argv)
    args.db = os.fspath(args.db) if getattr(args, "db", None) is not None else db_path(os.environ)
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
        if args.command == "bind":
            result = bind_library(args.root, db=args.db)
            if args.json:
                print(json.dumps(result, sort_keys=True))
            elif result["bound"]:
                print(f"bound {result['db']} to {result['root']}")
            else:
                print(f"{result['db']} already bound to {result['root']}")
            return 0
        if args.command == "census":
            result = census(args.root)
            if args.json:
                print(json.dumps(result, sort_keys=True))
            else:
                _print_census(result)
            return 1 if _has_unreadable_skip(result["skipped"]) else 0
        if args.command == "import":
            result = import_library(args.root, db=args.db, apply=args.apply)
            _report_lease_skips(result)
            if args.json:
                print(json.dumps(result, sort_keys=True))
            else:
                _print_import(result)
            return (
                1
                if result["conflicts"] or result["errors"] or result["lease_skips"] or _has_unreadable_skip(result["skipped"])
                else 0
            )
        if args.command == "export":
            result = export_library(args.root, db=args.db, apply=args.apply, kind=args.kind, force=args.force)
            _report_lease_skips(result)
            if args.json:
                print(json.dumps(result, sort_keys=True))
            else:
                _print_export(result)
            return 1 if result["skipped"] or result["lease_skips"] or (not args.apply and result["mismatched"]) else 0
        if args.command == "prune":
            result = prune(args.root, db=args.db, apply=args.apply, force=args.force)
            _report_lease_skips(result)
            if args.json:
                print(json.dumps(result, sort_keys=True))
            else:
                _print_prune(result)
            return 1 if result["skipped"] or result["lease_skips"] else 0
    except (StateStoreError, UnicodeError, sqlite3.Error) as e:
        print(f"state_store: error: {_safe_display(str(e))}", file=sys.stderr)
        return 1
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
