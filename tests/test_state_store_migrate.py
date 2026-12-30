"""Story 2 of #255: census, import, export, prune and rollback round trips."""

import json
import os
import sqlite3
import stat
import time
import unicodedata

import pytest

import state_store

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


def _snapshot(paths):
    out = {}
    for p in paths:
        st = p.stat()
        out[str(p)] = (p.read_bytes(), st.st_mtime_ns, stat.S_IMODE(st.st_mode))
    return out


def _library(tmp_path):
    root = tmp_path / "library"
    folder = root / "Show" / "Season 1"
    folder.mkdir(parents=True)
    video = folder / "Show - S01E01.mkv"
    video.write_bytes(b"video bytes")
    stem = folder / "Show - S01E01"

    import common

    st = video.stat()
    stamp = {
        "size": st.st_size,
        "mtime": st.st_mtime,
        "muxed": True,
        "version": common.TEXT_VERSION,
        "transcribe_version": common.TRANSCRIBE_VERSION,
        "text_version": common.TEXT_VERSION,
        "mode": "sidecar",
    }
    words = {
        "transcribe_version": common.TRANSCRIBE_VERSION,
        "words": [{"word": " hello", "start": 0.0, "end": 1.0}],
    }
    contents = {
        "done": json.dumps(stamp).encode(),
        "text-build": json.dumps({"text_version": common.TEXT_VERSION}).encode(),
        "stages": json.dumps({"repair": {"outcome": "ok"}}).encode(),
        "words": json.dumps(words).encode(),
        "conf": json.dumps([{"start": 0.0, "end": 1.0, "text": "hello"}]).encode(),
        "qc": b'{"counters": {}}\n',
        "repair.csv": b"orig,repaired\nhello,hello\n",
        "repair-summary": b'{"targets": 1}\n',
        "publish_gate": b'{"ok": true}\n',
        "crash": b'{"msg": "old crash"}\n',
        "fail": b"",
        "mux.log": b"mux log line\n",
    }
    state_paths = {}
    base_ns = 1_700_000_000_000_000_000
    for i, (kind, suffix) in enumerate(KIND_SUFFIXES.items()):
        p = folder / (stem.name + suffix)
        p.write_bytes(contents[kind])
        os.chmod(p, 0o640)
        os.utime(p, ns=(base_ns + i * 1_000_000_123, base_ns + i * 1_000_000_123))
        state_paths[kind] = p
    parked = {}
    for j, kind in enumerate(("conf", "qc", "words")):
        p = folder / (stem.name + KIND_SUFFIXES[kind] + ".stale")
        p.write_bytes(contents[kind] + b".stale")
        os.chmod(p, 0o640)
        ns = base_ns + 50_000_000_000 + j * 1_000_000_123
        os.utime(p, ns=(ns, ns))
        parked[kind] = p

    safety = {}
    safety["srt"] = folder / "Show - S01E01.eng.dubtitles.srt"
    safety["srt"].write_text("1\n00:00:00,000 --> 00:00:01,000\nhello\n\n")
    safety["ass"] = folder / "Show - S01E01.eng.dubtitles.ass"
    safety["ass"].write_text("[Script Info]\n")
    safety["backup"] = folder / ".Show - S01E01.mkv.dubtitlerr-orig"
    safety["backup"].write_bytes(b"original video backup")
    safety["recovery"] = folder / "Show - S01E01.dubtitles.mux-recovery"
    safety["recovery"].write_text("recovery marker")
    safety["bak"] = folder / "Show - S01E01.eng.dubtitles.srt.bak"
    safety["bak"].write_text("foreign backup")
    safety["tmp"] = folder / "Show - S01E01.eng.dubtitles.srt.tmp"
    safety["tmp"].write_text("temp")
    safety["muxtmp"] = folder / "Show - S01E01.muxtmp.mkv"
    safety["muxtmp"].write_bytes(b"partial mux")
    for k, p in safety.items():
        ns = base_ns + 90_000_000_000 + len(k)
        os.utime(p, ns=(ns, ns))
    return root, video, state_paths, parked, safety


def test_a_dangling_state_db_symlink_to_a_network_mount_is_refused(monkeypatch, tmp_path):
    nfs = tmp_path / "nfsdir"
    nfs.mkdir()
    local = tmp_path / "local"
    local.mkdir()
    link = local / "state.db"
    link.symlink_to(nfs / "state.db")
    nfs_real = os.path.realpath(nfs)

    def fake_fstype(_text, path):
        return "nfs4" if os.path.realpath(path).startswith(nfs_real) else "ext4"

    monkeypatch.setattr(state_store, "_mount_fstype_from_text", fake_fstype)
    with pytest.raises(state_store.StateStoreError, match="STATE_DB=.*nfs4"):
        state_store.connect(link)
    assert not (nfs / "state.db").exists()


def test_a_page_corrupt_database_is_refused_at_connect_naming_state_db(tmp_path):
    path = tmp_path / "state.db"
    conn = state_store.connect(path)
    try:
        for i in range(50):
            state_store.put_artifact(conn, f"Show/E{i:02d}", "words", b"x" * 200)
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    finally:
        conn.close()
    raw = bytearray(path.read_bytes())
    assert len(raw) > 3 * 4096
    raw[2 * 4096 : 2 * 4096 + 400] = b"\x00" * 400
    path.write_bytes(raw)
    with pytest.raises(state_store.StateStoreError, match="STATE_DB=.*(quick_check|corrupt|malformed)"):
        state_store.connect(path)


def test_a_refused_missing_table_database_is_not_switched_to_wal(tmp_path):
    path = tmp_path / "state.db"
    import sqlite3

    raw = sqlite3.connect(path)
    raw.execute("PRAGMA user_version=1")
    raw.execute("CREATE TABLE episodes(relpath TEXT PRIMARY KEY, updated_at REAL NOT NULL)")
    raw.execute("PRAGMA journal_mode=DELETE")
    raw.close()
    before = path.read_bytes()
    with pytest.raises(state_store.StateStoreError, match="missing tables"):
        state_store.connect(path)
    assert path.read_bytes() == before
    assert not (tmp_path / "state.db-wal").exists()


def test_a_delete_mode_tail_page_corruption_is_refused_before_wal_switch(tmp_path):
    path = tmp_path / "state.db"
    conn = state_store.connect(path)
    try:
        for kind in ("words", "conf", "qc", "stages", "crash"):
            state_store.put_artifact(conn, "Show/Ep01", kind, b"x" * 5000)
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    finally:
        conn.close()
    raw = sqlite3.connect(path)
    try:
        assert raw.execute("PRAGMA journal_mode=DELETE").fetchone()[0].lower() == "delete"
    finally:
        raw.close()
    before = path.read_bytes()
    assert before[18:20] == b"\x01\x01"
    assert len(before) > 3 * 4096
    corrupted = bytearray(before)
    corrupted[3 * 4096 : 3 * 4096 + 500] = b"\x00" * 500
    path.write_bytes(corrupted)

    with pytest.raises(state_store.StateStoreError, match="STATE_DB=.*failed integrity quick_check"):
        state_store.connect(path)
    assert path.read_bytes()[18:20] == b"\x01\x01"
    assert not (tmp_path / "state.db-wal").exists()


def test_resolve_path_refuses_a_symlink_that_leaves_the_root_but_allows_an_internal_one(tmp_path):
    root = tmp_path / "library"
    root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    (root / "escape").symlink_to(outside, target_is_directory=True)
    with pytest.raises(state_store.InvalidRelpath):
        state_store.resolve_path(root, "escape/x.json")

    (root / "real").mkdir()
    (root / "alias").symlink_to(root / "real", target_is_directory=True)
    assert state_store.resolve_path(root, "alias/x.json") == str(root / "alias" / "x.json")


def test_census_reports_kinds_without_changing_anything(tmp_path, capsys):
    root, _video, state_paths, parked, safety = _library(tmp_path)
    paths = list(state_paths.values()) + list(parked.values()) + list(safety.values())
    before = _snapshot(paths)
    db = tmp_path / "state.db"

    rc = state_store.main(["--db", str(db), "census", str(root), "--json"])

    assert rc == 0
    assert not db.exists()
    out = json.loads(capsys.readouterr().out)
    assert out["files"] == len(KIND_SUFFIXES) + len(parked)
    assert out["episodes"] == 1
    assert out["kinds"]["done"] == {"live": 1, "parked": 0}
    assert out["kinds"]["conf"] == {"live": 1, "parked": 1}
    assert _snapshot(paths) == before


def test_import_dry_run_changes_nothing(tmp_path, capsys):
    root, _video, state_paths, parked, safety = _library(tmp_path)
    paths = list(state_paths.values()) + list(parked.values()) + list(safety.values())
    before = _snapshot(paths)
    db = tmp_path / "state.db"

    rc = state_store.main(["--db", str(db), "import", str(root), "--json"])

    assert rc == 0
    assert not db.exists()
    out = json.loads(capsys.readouterr().out)
    assert out["would_import"] == len(KIND_SUFFIXES) + len(parked)
    assert out["conflicts"] == []
    assert _snapshot(paths) == before


def test_import_export_round_trip_restores_every_state_file_and_keeps_safety_files(tmp_path, monkeypatch):
    monkeypatch.setenv("OUTPUT_MODE", "sidecar")
    root, video, state_paths, parked, safety = _library(tmp_path)
    db = tmp_path / "state.db"
    original_state = _snapshot(list(state_paths.values()) + list(parked.values()))
    original_safety = _snapshot(list(safety.values()))

    assert state_store.main(["--db", str(db), "import", str(root), "--apply"]) == 0
    for p in list(state_paths.values()) + list(parked.values()):
        assert not p.exists(), p
    assert _snapshot(list(safety.values())) == original_safety

    conn = state_store.connect(db)
    try:
        for kind, p in state_paths.items():
            row = state_store.get_artifact(conn, "Show/Season 1/Show - S01E01", kind)
            assert row["payload"] == original_state[str(p)][0]
            assert row["slot"] == "live"
        for kind, p in parked.items():
            row = state_store.get_artifact(conn, "Show/Season 1/Show - S01E01", kind, "parked")
            assert row["payload"] == original_state[str(p)][0]
    finally:
        conn.close()

    assert state_store.main(["--db", str(db), "export", str(root), "--apply"]) == 0
    assert _snapshot(list(state_paths.values()) + list(parked.values())) == original_state
    assert _snapshot(list(safety.values())) == original_safety

    import common
    import generate

    stamp = common.read_stamp(str(state_paths["done"]))
    assert common.stamp_valid(stamp, str(video))
    assert generate.partition_todo([str(video)]) == ([], [])
    conn = state_store.connect(db)
    try:
        assert state_store.get_artifact(conn, "Show/Season 1/Show - S01E01", "done") is not None
    finally:
        conn.close()


def test_export_dry_run_restores_nothing_and_kind_filter_limits_apply(tmp_path, capsys):
    root, _video, state_paths, parked, safety = _library(tmp_path)
    db = tmp_path / "state.db"
    original_safety = _snapshot(list(safety.values()))
    assert state_store.main(["--db", str(db), "import", str(root), "--apply"]) == 0
    capsys.readouterr()

    rc = state_store.main(["--db", str(db), "export", str(root), "--json"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["would_write"] == len(KIND_SUFFIXES) + len(parked)
    assert not state_paths["done"].exists()
    assert _snapshot(list(safety.values())) == original_safety

    assert state_store.main(["--db", str(db), "export", str(root), "--kind", "words", "--apply"]) == 0
    assert state_paths["words"].exists()
    assert parked["words"].exists()
    assert not state_paths["done"].exists()
    assert not parked["conf"].exists()


def test_import_is_idempotent_for_an_unchanged_file_and_conflicts_on_a_different_one(tmp_path, capsys):
    root, _video, state_paths, _parked, _safety = _library(tmp_path)
    db = tmp_path / "state.db"
    original = _snapshot([state_paths["words"]])[str(state_paths["words"])]
    assert state_store.main(["--db", str(db), "import", str(root), "--apply"]) == 0
    state_paths["words"].write_bytes(original[0])
    os.utime(state_paths["words"], ns=(original[1], original[1]))
    os.chmod(state_paths["words"], original[2])

    assert state_store.main(["--db", str(db), "import", str(root), "--apply"]) == 0
    assert not state_paths["words"].exists()

    state_paths["conf"].write_bytes(b"different bytes")
    newer = original[1] + 10_000_000_000
    os.utime(state_paths["conf"], ns=(newer, newer))
    rc = state_store.main(["--db", str(db), "import", str(root), "--apply"])
    assert rc == 1
    assert "conflict" in capsys.readouterr().err.lower()
    assert state_paths["conf"].exists()
    conn = state_store.connect(db)
    try:
        row = state_store.get_artifact(conn, "Show/Season 1/Show - S01E01", "conf")
        assert row["payload"] != b"different bytes"
    finally:
        conn.close()


def test_interrupted_import_resumes_and_imports_done_last(tmp_path, monkeypatch, capsys):
    root, _video, state_paths, _parked, _safety = _library(tmp_path)
    db = tmp_path / "state.db"
    real_unlink = os.unlink
    failed = []

    def flaky_unlink(path):
        if not failed:
            failed.append(str(path))
            raise OSError("simulated crash before unlink")
        return real_unlink(path)

    monkeypatch.setattr(state_store.os, "unlink", flaky_unlink)
    rc = state_store.main(["--db", str(db), "import", str(root), "--apply"])
    assert rc == 1
    assert failed
    assert state_paths["done"].exists()
    conn = state_store.connect(db)
    try:
        assert state_store.get_artifact(conn, "Show/Season 1/Show - S01E01", "words") is not None
    finally:
        conn.close()
    monkeypatch.setattr(state_store.os, "unlink", real_unlink)

    assert state_store.main(["--db", str(db), "import", str(root), "--apply"]) == 0
    for p in list(state_paths.values()):
        assert not p.exists(), p

    order = []
    real_put = state_store.put_artifact

    def recording_put(conn, relpath, kind, payload, meta=None, slot="live"):
        order.append((kind, slot))
        return real_put(conn, relpath, kind, payload, meta=meta, slot=slot)

    # Run against a fresh database to record the import order.
    root2, _video2, _state2, _parked2, _safety2 = _library(tmp_path / "second")
    db2 = tmp_path / "second.db"
    monkeypatch.setattr(state_store, "put_artifact", recording_put)
    assert state_store.main(["--db", str(db2), "import", str(root2), "--apply"]) == 0
    monkeypatch.setattr(state_store, "put_artifact", real_put)
    assert order[-1][0] == "done"
    assert sum(1 for kind, slot in order if kind == "done" and slot == "live") == 1


def test_prune_drops_only_episodes_whose_video_disappeared(tmp_path, capsys):
    root = tmp_path / "library"
    (root / "Show").mkdir(parents=True)
    db = tmp_path / "state.db"
    _bind_root(db, root)
    conn = state_store.connect(db)
    try:
        for i in range(10):
            name = "Keep" if i == 0 else f"Keep{i:02d}"
            (root / "Show" / (name + ".mkv")).write_bytes(b"video")
            state_store.put_artifact(conn, f"Show/{name}", "words", b"keep")
        state_store.put_artifact(conn, "Show/Gone", "words", b"gone")
    finally:
        conn.close()

    rc = state_store.main(["--db", str(db), "prune", str(root), "--json"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["candidates"] == ["Show/Gone"]
    conn = state_store.connect(db)
    try:
        assert state_store.get_artifact(conn, "Show/Gone", "words") is not None
    finally:
        conn.close()

    assert state_store.main(["--db", str(db), "prune", str(root), "--apply"]) == 0
    conn = state_store.connect(db)
    try:
        assert state_store.get_artifact(conn, "Show/Keep", "words") is not None
        assert state_store.get_artifact(conn, "Show/Gone", "words") is None
        assert conn.execute("SELECT count(*) FROM episodes WHERE relpath='Show/Gone'").fetchone()[0] == 0
    finally:
        conn.close()


def test_import_conflicts_on_same_size_same_mtime_different_payload(tmp_path, capsys):
    root, _video, state_paths, _parked, _safety = _library(tmp_path)
    db = tmp_path / "state.db"
    original = _snapshot([state_paths["words"]])[str(state_paths["words"])]
    assert state_store.main(["--db", str(db), "import", str(root), "--apply"]) == 0
    capsys.readouterr()
    mutated = bytes([original[0][0] ^ 0x01]) + original[0][1:]
    assert len(mutated) == len(original[0])
    state_paths["words"].write_bytes(mutated)
    os.chmod(state_paths["words"], original[2])
    os.utime(state_paths["words"], ns=(original[1], original[1]))

    rc = state_store.main(["--db", str(db), "import", str(root), "--apply"])

    assert rc == 1
    assert "conflict" in capsys.readouterr().err.lower()
    assert state_paths["words"].exists()
    conn = state_store.connect(db)
    try:
        assert state_store.get_artifact(conn, "Show/Season 1/Show - S01E01", "words")["payload"] == original[0]
    finally:
        conn.close()


def test_import_payload_check_conflicts_when_checksum_meta_is_absent(tmp_path, capsys):
    root = tmp_path / "library"
    folder = root / "Show"
    folder.mkdir(parents=True)
    words = folder / "Ep01.dubtitles.words.json"
    words.write_bytes(b"AAAA")
    base_ns = 1_700_000_000_000_000_000
    os.chmod(words, 0o640)
    os.utime(words, ns=(base_ns, base_ns))
    db = tmp_path / "state.db"
    _bind_root(db, root)
    conn = state_store.connect(db)
    try:
        state_store.put_artifact(conn, "Show/Ep01", "words", b"AAAA", meta={"size": 4, "mtime_ns": base_ns, "mode": 0o640})
    finally:
        conn.close()
    words.write_bytes(b"BBBB")
    os.chmod(words, 0o640)
    os.utime(words, ns=(base_ns, base_ns))

    rc = state_store.main(["--db", str(db), "import", str(root), "--apply"])

    assert rc == 1
    assert "conflict" in capsys.readouterr().err.lower()
    assert words.exists()
    conn = state_store.connect(db)
    try:
        assert state_store.get_artifact(conn, "Show/Ep01", "words")["payload"] == b"AAAA"
    finally:
        conn.close()


def test_prune_skips_an_episode_whose_path_leaves_the_root_through_a_symlink(tmp_path, capsys):
    root = tmp_path / "library"
    root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "Ep01.mkv").write_bytes(b"video")
    (root / "Show").symlink_to(outside, target_is_directory=True)
    db = tmp_path / "state.db"
    _bind_root(db, root)
    conn = state_store.connect(db)
    try:
        state_store.put_artifact(conn, "Show/Ep01", "words", b"state")
    finally:
        conn.close()

    rc = state_store.main(["--db", str(db), "prune", str(root), "--apply", "--json"])

    assert rc == 1
    out = json.loads(capsys.readouterr().out)
    assert out["candidates"] == []
    assert out["removed"] == 0
    assert [entry["relpath"] for entry in out["skipped"]] == ["Show/Ep01"]
    conn = state_store.connect(db)
    try:
        assert state_store.get_artifact(conn, "Show/Ep01", "words") is not None
    finally:
        conn.close()


@pytest.mark.parametrize("extension", [".MKV", ".MP4", ".M4V", ".Mkv"])
def test_prune_keeps_an_episode_with_an_uppercase_video_extension(tmp_path, extension):
    root = tmp_path / "library"
    (root / "Show").mkdir(parents=True)
    (root / "Show" / ("Ep01" + extension)).write_bytes(b"video")
    db = tmp_path / "state.db"
    _bind_root(db, root)
    conn = state_store.connect(db)
    try:
        state_store.put_artifact(conn, "Show/Ep01", "words", b"state")
    finally:
        conn.close()

    result = state_store.prune(root, db=db, apply=True)

    assert result["candidates"] == []
    assert result["removed"] == 0
    conn = state_store.connect(db)
    try:
        assert state_store.get_artifact(conn, "Show/Ep01", "words") is not None
    finally:
        conn.close()


def test_prune_apply_on_a_missing_state_db_exits_nonzero(tmp_path, capsys):
    root = tmp_path / "library"
    root.mkdir()
    db = tmp_path / "missing.db"

    rc = state_store.main(["--db", str(db), "prune", str(root), "--apply"])

    err = capsys.readouterr().err
    assert rc == 1
    assert "STATE_DB=" in err
    assert "not found" in err
    assert not db.exists()


def test_nfd_show_and_episode_names_round_trip_byte_for_byte_and_prune_finds_the_video(tmp_path, capsys):
    root = tmp_path / "library"
    show = unicodedata.normalize("NFD", "Pokémon")
    episode = unicodedata.normalize("NFD", "Pokémon - S01E01")
    folder = root / show
    folder.mkdir(parents=True)
    video = folder / (episode + ".mkv")
    video.write_bytes(b"video")
    words = folder / (episode + ".dubtitles.words.json")
    words.write_bytes(b'{"words": []}')
    done = folder / (episode + ".dubtitles.done")
    done.write_bytes(b"stamp")
    base_ns = 1_700_000_000_000_000_000
    for p, ns in ((words, base_ns), (done, base_ns + 1)):
        os.chmod(p, 0o640)
        os.utime(p, ns=(ns, ns))
    db = tmp_path / "state.db"

    assert state_store.main(["--db", str(db), "import", str(root), "--apply"]) == 0
    capsys.readouterr()
    assert not words.exists()
    assert not done.exists()
    rc = state_store.main(["--db", str(db), "prune", str(root), "--json"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["candidates"] == []
    assert out["kept"] == 1
    assert state_store.main(["--db", str(db), "export", str(root), "--apply"]) == 0

    assert words.exists()
    assert done.exists()
    assert words.read_bytes() == b'{"words": []}'
    assert done.read_bytes() == b"stamp"
    assert words.stat().st_mtime_ns == base_ns
    assert done.stat().st_mtime_ns == base_ns + 1
    assert [p.name for p in root.iterdir()] == [show]
    assert not (root / unicodedata.normalize("NFC", show)).exists()


def test_invalid_utf8_state_filename_is_skipped_and_reported_without_traceback(tmp_path, capsys):
    root = tmp_path / "library"
    folder = root / "Show"
    folder.mkdir(parents=True)
    valid = folder / "Ep01.dubtitles.words.json"
    valid.write_bytes(b"ok")
    invalid = os.path.join(os.fsencode(str(folder)), b"Ep\xff.dubtitles.done")
    fd = os.open(invalid, os.O_WRONLY | os.O_CREAT, 0o640)
    try:
        os.write(fd, b"bad")
    finally:
        os.close(fd)
    db = tmp_path / "state.db"

    rc = state_store.main(["--db", str(db), "census", str(root), "--json"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["files"] == 1
    assert len(out["skipped"]) == 1
    assert "UTF-8" in out["skipped"][0]["reason"]

    rc = state_store.main(["--db", str(db), "import", str(root), "--apply", "--json"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["imported"] == 1
    assert len(out["skipped"]) == 1
    assert os.path.exists(invalid)
    assert not valid.exists()


def test_canonical_relpath_rejects_invalid_utf8():
    with pytest.raises(state_store.InvalidRelpath, match="UTF-8"):
        state_store.canonical_relpath("Show/Ep\udcff")


def test_prune_apply_refuses_a_missing_or_unmounted_library_without_force(tmp_path, capsys):
    root = tmp_path / "library"
    folder = root / "Show"
    folder.mkdir(parents=True)
    video = folder / "Ep01.mkv"
    video.write_bytes(b"video")
    db = tmp_path / "state.db"
    _bind_root(db, root)
    conn = state_store.connect(db)
    try:
        state_store.put_artifact(conn, "Show/Ep01", "words", b"state")
    finally:
        conn.close()
    video.unlink()
    folder.rmdir()

    rc = state_store.main(["--db", str(db), "prune", str(root), "--json"])
    err = capsys.readouterr().err
    assert rc == 1
    assert "refused" in err.lower()
    rc = state_store.main(["--db", str(db), "prune", str(root), "--apply"])
    err = capsys.readouterr().err
    assert rc == 1
    assert "refused" in err.lower()
    conn = state_store.connect(db)
    try:
        assert state_store.get_artifact(conn, "Show/Ep01", "words") is not None
    finally:
        conn.close()

    assert state_store.main(["--db", str(db), "prune", str(root), "--apply", "--force"]) == 0
    conn = state_store.connect(db)
    try:
        assert state_store.get_artifact(conn, "Show/Ep01", "words") is None
    finally:
        conn.close()


def test_prune_refuses_when_more_than_ten_percent_of_episodes_would_be_removed(tmp_path, capsys):
    root = tmp_path / "library"
    (root / "Show").mkdir(parents=True)
    (root / "Show" / "Ep00.mkv").write_bytes(b"video")
    db = tmp_path / "state.db"
    _bind_root(db, root)
    conn = state_store.connect(db)
    try:
        state_store.put_artifact(conn, "Show/Ep00", "words", b"keep")
        state_store.put_artifact(conn, "Show/Ep01", "words", b"gone")
    finally:
        conn.close()

    rc = state_store.main(["--db", str(db), "prune", str(root), "--apply"])
    err = capsys.readouterr().err

    assert rc == 1
    assert "refused" in err.lower()
    conn = state_store.connect(db)
    try:
        assert state_store.get_artifact(conn, "Show/Ep01", "words") is not None
    finally:
        conn.close()


def test_import_keeps_a_file_appended_in_place_between_read_and_unlink(tmp_path, monkeypatch, capsys):
    root, _video, state_paths, _parked, _safety = _library(tmp_path)
    db = tmp_path / "state.db"
    target = str(state_paths["mux.log"])
    real_read = state_store._read_legacy

    def appending_read(path):
        data, st = real_read(path)
        if str(path) == target:
            with open(path, "ab") as f:
                f.write(b"appended\n")
        return data, st

    monkeypatch.setattr(state_store, "_read_legacy", appending_read)
    rc = state_store.main(["--db", str(db), "import", str(root), "--apply"])
    err = capsys.readouterr().err

    assert rc == 1
    assert "changed" in err.lower()
    assert state_paths["mux.log"].exists()
    assert state_paths["mux.log"].read_bytes() == b"mux log line\nappended\n"
    conn = state_store.connect(db)
    try:
        row = state_store.get_artifact(conn, "Show/Season 1/Show - S01E01", "mux.log")
        assert row["payload"] == b"mux log line\n"
    finally:
        conn.close()


def test_import_keeps_a_file_replaced_between_read_and_unlink(tmp_path, monkeypatch, capsys):
    root, _video, state_paths, _parked, _safety = _library(tmp_path)
    db = tmp_path / "state.db"
    target = str(state_paths["mux.log"])
    real_read = state_store._read_legacy

    def replacing_read(path):
        data, st = real_read(path)
        if str(path) == target:
            replacement = state_paths["mux.log"].with_name(state_paths["mux.log"].name + ".new")
            replacement.write_bytes(data)
            os.replace(replacement, state_paths["mux.log"])
        return data, st

    monkeypatch.setattr(state_store, "_read_legacy", replacing_read)
    rc = state_store.main(["--db", str(db), "import", str(root), "--apply"])
    err = capsys.readouterr().err

    assert rc == 1
    assert "changed" in err.lower()
    assert state_paths["mux.log"].exists()
    assert state_paths["mux.log"].read_bytes() == b"mux log line\n"


def test_a_symlinked_state_file_is_skipped_not_read_or_removed(tmp_path, capsys):
    root = tmp_path / "library"
    folder = root / "Show"
    folder.mkdir(parents=True)
    outside = tmp_path / "outside"
    outside.mkdir()
    target = outside / "words.json"
    target.write_bytes(b"outside")
    link = folder / "Ep01.dubtitles.words.json"
    link.symlink_to(target)
    db = tmp_path / "state.db"

    rc = state_store.main(["--db", str(db), "census", str(root), "--json"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["files"] == 0
    assert out["skipped"] == [{"path": "Show/Ep01.dubtitles.words.json", "reason": "symlink"}]

    rc = state_store.main(["--db", str(db), "import", str(root), "--apply", "--json"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["imported"] == 0
    assert len(out["skipped"]) == 1
    assert link.is_symlink()
    assert target.read_bytes() == b"outside"


def test_census_reports_a_symlinked_show_folder_as_skipped(tmp_path, capsys):
    root = tmp_path / "library"
    real = root / "Real"
    real.mkdir(parents=True)
    (real / "Ep01.dubtitles.words.json").write_bytes(b"state")
    (root / "Show").symlink_to(real, target_is_directory=True)
    db = tmp_path / "state.db"

    rc = state_store.main(["--db", str(db), "census", str(root), "--json"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["files"] == 1
    assert any(entry["path"] == "Show" and "symlink" in entry["reason"] for entry in out["skipped"])


def test_apply_commands_refuse_while_a_pipeline_lease_is_held(tmp_path, capsys):
    root, _video, state_paths, _parked, _safety = _library(tmp_path)
    db = tmp_path / "state.db"
    _bind_root(db, root)
    key = "Show/Season 1/Show - S01E01"
    conn = state_store.connect(db)
    try:
        state_store.put_artifact(conn, key, "words", b"state")
        conn.execute(
            "INSERT INTO episode_leases(relpath, owner, token, acquired_at, renewed_at, expires_at) VALUES(?,?,?,?,?,?)",
            (key, "builder", "tok", 1.0, 1.0, time.time() + 3600),
        )
    finally:
        conn.close()

    for args in (
        ["import", str(root), "--apply"],
        ["export", str(root), "--apply"],
        ["prune", str(root), "--apply"],
    ):
        rc = state_store.main(["--db", str(db), *args])
        err = capsys.readouterr().err
        assert rc == 1
        assert "lease" in err.lower()
    assert state_paths["words"].exists()
    conn = state_store.connect(db)
    try:
        assert state_store.get_artifact(conn, key, "words") is not None
    finally:
        conn.close()


def test_import_holds_a_migration_lease_for_the_whole_apply(tmp_path, monkeypatch, capsys):
    root, _video, state_paths, _parked, _safety = _library(tmp_path)
    db = tmp_path / "state.db"
    key = "Show/Season 1/Show - S01E01"
    real_read = state_store._read_legacy
    seen = []

    def checking_read(path):
        conn = state_store.connect(db)
        try:
            row = conn.execute(
                "SELECT owner, token, expires_at FROM episode_leases WHERE relpath=?",
                (key,),
            ).fetchone()
            seen.append(dict(row) if row is not None else None)
        finally:
            conn.close()
        return real_read(path)

    monkeypatch.setattr(state_store, "_read_legacy", checking_read)
    assert state_store.main(["--db", str(db), "import", str(root), "--apply"]) == 0
    assert seen and all(row is not None for row in seen), seen
    assert {row["owner"] for row in seen} == {"state-migrate"}
    assert all(row["token"] and (row["expires_at"] is None or row["expires_at"] > time.time()) for row in seen)
    conn = state_store.connect(db)
    try:
        assert conn.execute("SELECT count(*) FROM episode_leases").fetchone()[0] == 0
    finally:
        conn.close()


def test_import_keeps_a_file_overwritten_with_same_size_and_mtime_between_read_and_unlink(tmp_path, monkeypatch, capsys):
    root, _video, state_paths, _parked, _safety = _library(tmp_path)
    db = tmp_path / "state.db"
    target = str(state_paths["mux.log"])
    real_read = state_store._read_legacy
    new_bytes = b"X" * state_paths["mux.log"].stat().st_size

    def rewriting_read(path):
        data, st = real_read(path)
        if str(path) == target:
            with open(path, "r+b") as f:
                f.write(new_bytes)
            os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns))
        return data, st

    monkeypatch.setattr(state_store, "_read_legacy", rewriting_read)
    rc = state_store.main(["--db", str(db), "import", str(root), "--apply"])
    err = capsys.readouterr().err

    assert rc == 1
    assert "changed" in err.lower()
    assert state_paths["mux.log"].exists()
    assert state_paths["mux.log"].read_bytes() == new_bytes


def test_import_aborts_and_keeps_the_file_if_an_external_lease_replaces_its_migration_lease(tmp_path, monkeypatch, capsys):
    root, _video, state_paths, _parked, _safety = _library(tmp_path)
    db = tmp_path / "state.db"
    _bind_root(db, root)
    key = "Show/Season 1/Show - S01E01"
    target = str(state_paths["words"])
    conn = state_store.connect(db)
    try:
        with state_store.transaction(conn):
            conn.execute("INSERT INTO episodes(relpath, updated_at) VALUES(?,?)", (key, time.time()))
    finally:
        conn.close()
    real_read = state_store._read_legacy

    def racing_read(path):
        data, st = real_read(path)
        if str(path) == target:
            conn = state_store.connect(db)
            try:
                with state_store.transaction(conn):
                    conn.execute("DELETE FROM episode_leases WHERE relpath=?", (key,))
                    conn.execute(
                        "INSERT INTO episode_leases(relpath, owner, token, acquired_at, renewed_at, expires_at) "
                        "VALUES(?,?,?,?,?,?)",
                        (key, "builder", "external", time.time(), time.time(), time.time() + 3600),
                    )
            finally:
                conn.close()
        return data, st

    monkeypatch.setattr(state_store, "_read_legacy", racing_read)
    rc = state_store.main(["--db", str(db), "import", str(root), "--apply"])
    err = capsys.readouterr().err

    assert rc == 1
    assert "lease" in err.lower()
    assert state_paths["words"].exists()
    assert state_paths["done"].exists()


def test_export_apply_holds_a_migration_lease_for_the_whole_apply(tmp_path, monkeypatch, capsys):
    root, _video, state_paths, _parked, _safety = _library(tmp_path)
    db = tmp_path / "state.db"
    key = "Show/Season 1/Show - S01E01"
    assert state_store.main(["--db", str(db), "import", str(root), "--apply"]) == 0
    real_write = state_store._write_export_file
    seen = []

    def checking_write(dest, payload, meta):
        conn = state_store.connect(db)
        try:
            row = conn.execute(
                "SELECT owner, token, expires_at FROM episode_leases WHERE relpath=?",
                (key,),
            ).fetchone()
            seen.append(dict(row) if row is not None else None)
        finally:
            conn.close()
        return real_write(dest, payload, meta)

    monkeypatch.setattr(state_store, "_write_export_file", checking_write)
    assert state_store.main(["--db", str(db), "export", str(root), "--kind", "words", "--apply"]) == 0
    assert seen and all(row is not None for row in seen), seen
    assert {row["owner"] for row in seen} == {"state-migrate"}
    conn = state_store.connect(db)
    try:
        assert conn.execute("SELECT count(*) FROM episode_leases").fetchone()[0] == 0
    finally:
        conn.close()


def test_export_apply_exits_nonzero_when_a_row_is_skipped(tmp_path, capsys):
    root, _video, _state_paths, _parked, _safety = _library(tmp_path)
    db = tmp_path / "state.db"
    assert state_store.main(["--db", str(db), "import", str(root), "--apply"]) == 0
    outside = tmp_path / "outside"
    outside.mkdir()
    os.rename(root / "Show", outside / "Show")
    (root / "Show").symlink_to(outside / "Show", target_is_directory=True)
    capsys.readouterr()

    rc = state_store.main(["--db", str(db), "export", str(root), "--apply", "--json"])
    out = json.loads(capsys.readouterr().out)

    assert rc != 0
    assert out["skipped"]
    assert out["files"] == []


def test_refusal_names_a_crashed_migration_lease_and_the_wait(tmp_path, capsys):
    root, _video, _state_paths, _parked, _safety = _library(tmp_path)
    db = tmp_path / "state.db"
    _bind_root(db, root)
    _replace_lease(db, "Show/Season 1/Show - S01E01", owner="state-migrate", token="crashed", expires_in=300)

    for args in (["import", str(root)], ["import", str(root), "--apply"]):
        rc = state_store.main(["--db", str(db), *args])
        err = capsys.readouterr().err
        assert rc == 1
        assert "state-migrate" in err
        assert "another migration run" in err.lower()
        assert "still running" in err.lower()
        assert "crashed" in err.lower()
        assert "expires" in err.lower()
        assert "wait" in err.lower()


def test_dry_run_opens_an_idle_wal_database_without_creating_sidecars(tmp_path, capsys):
    root, _video, _state_paths, _parked, _safety = _library(tmp_path)
    db = tmp_path / "state.db"
    assert state_store.main(["--db", str(db), "import", str(root), "--apply"]) == 0
    capsys.readouterr()
    sidecars = {path.name for path in tmp_path.glob("state.db-*")}

    for command in ("import", "export", "prune"):
        rc = state_store.main(["--db", str(db), command, str(root), "--json"])
        assert rc == 0, capsys.readouterr()
        capsys.readouterr()
        assert {path.name for path in tmp_path.glob("state.db-*")} == sidecars


def test_dry_run_plans_an_idle_wal_database_in_a_read_only_config_dir(tmp_path, capsys):
    if os.geteuid() == 0:
        pytest.skip("permission check needs a non-root user")
    root, _video, _state_paths, _parked, _safety = _library(tmp_path)
    db = tmp_path / "state.db"
    assert state_store.main(["--db", str(db), "import", str(root), "--apply"]) == 0
    capsys.readouterr()
    os.chmod(tmp_path, 0o555)
    try:
        for command in ("import", "export", "prune"):
            rc = state_store.main(["--db", str(db), command, str(root), "--json"])
            out = capsys.readouterr()
            assert rc == 0, out.err
            assert out.err == ""
            assert json.loads(out.out)
    finally:
        os.chmod(tmp_path, 0o755)


def test_dry_run_refuses_a_state_db_on_a_network_filesystem(tmp_path, monkeypatch, capsys):
    root, _video, _state_paths, _parked, _safety = _library(tmp_path)
    db = tmp_path / "state.db"
    assert state_store.main(["--db", str(db), "import", str(root), "--apply"]) == 0
    capsys.readouterr()
    monkeypatch.setattr(state_store, "_mount_fstype_from_text", lambda _text, _path: "nfs4")

    for command in ("import", "export", "prune"):
        rc = state_store.main(["--db", str(db), command, str(root)])
        err = capsys.readouterr().err
        assert rc == 1
        assert "STATE_DB=" in err and "nfs4" in err


def test_census_reports_an_unreadable_directory_as_skipped(tmp_path, capsys):
    if os.geteuid() == 0:
        pytest.skip("permission check needs a non-root user")
    root = tmp_path / "library"
    show = root / "Show"
    show.mkdir(parents=True)
    (show / "E1.dubtitles.done").write_bytes(b"done")
    (show / "E1.dubtitles.words.json").write_bytes(b"words")
    locked = show / "Locked"
    locked.mkdir()
    (locked / "E2.dubtitles.done").write_bytes(b"done")
    os.chmod(locked, 0o000)
    try:
        rc = state_store.main(["--db", str(tmp_path / "state.db"), "census", str(root), "--json"])
    finally:
        os.chmod(locked, 0o755)

    assert rc == 1
    out = json.loads(capsys.readouterr().out)
    assert out["files"] == 2 and out["episodes"] == 1
    assert any(entry["path"] == "Show/Locked" and "unreadable" in entry["reason"].lower() for entry in out["skipped"]), out[
        "skipped"
    ]


def test_import_exits_nonzero_when_a_directory_is_unreadable(tmp_path, capsys):
    if os.geteuid() == 0:
        pytest.skip("permission check needs a non-root user")
    root = tmp_path / "library"
    season = root / "Show" / "Season 1"
    season.mkdir(parents=True)
    done = season / "Show - S01E01.dubtitles.done"
    done.write_bytes(b"done")
    locked = root / "Show" / "Locked"
    locked.mkdir()
    hidden = locked / "Show - S01E02.dubtitles.done"
    hidden.write_bytes(b"hidden")
    db = tmp_path / "state.db"
    os.chmod(locked, 0o000)
    try:
        dry_rc = state_store.main(["--db", str(db), "import", str(root), "--json"])
        dry = json.loads(capsys.readouterr().out)
        assert dry_rc == 1
        assert any("unreadable directory" in entry["reason"] for entry in dry["skipped"])
        apply_rc = state_store.main(["--db", str(db), "import", str(root), "--apply", "--json"])
        applied = json.loads(capsys.readouterr().out)
    finally:
        os.chmod(locked, 0o755)

    assert apply_rc == 1
    assert any("unreadable directory" in entry["reason"] for entry in applied["skipped"])
    assert applied["imported"] == 1
    assert not done.exists()
    assert hidden.exists()


def test_import_apply_records_a_file_that_vanishes_before_read_and_continues(tmp_path, monkeypatch, capsys):
    root, _video, state_paths, _parked, _safety = _library(tmp_path)
    db = tmp_path / "state.db"
    target = str(state_paths["done"])
    real_read = state_store._read_legacy
    gone = []

    def vanishing_read(path):
        if str(path) == target and not gone:
            gone.append(True)
            os.unlink(path)
        return real_read(path)

    monkeypatch.setattr(state_store, "_read_legacy", vanishing_read)
    rc = state_store.main(["--db", str(db), "import", str(root), "--apply", "--json"])
    captured = capsys.readouterr()
    assert rc == 1
    assert captured.out, captured.err
    out = json.loads(captured.out)
    assert gone
    assert any("done" in entry["path"] and "No such file" in entry["reason"] for entry in out["errors"]), out["errors"]
    assert out["imported"] > 0
    assert _lease_rows(db) == {}
    conn = state_store.connect(db)
    try:
        assert conn.execute("SELECT count(*) FROM artifacts").fetchone()[0] == out["imported"]
    finally:
        conn.close()


def test_import_renews_its_own_expired_lease_and_finishes(tmp_path, monkeypatch):
    root, state_paths = _episode_library(tmp_path, 1)
    db = tmp_path / "state.db"
    clock = [1000.0]
    monkeypatch.setattr(state_store.time, "time", lambda: clock[0])
    real_read = state_store._read_legacy
    reads = []

    def slow_read(path):
        reads.append(path)
        if len(reads) == 1:
            clock[0] += state_store.MIGRATION_LEASE_TTL + 100
        return real_read(path)

    monkeypatch.setattr(state_store, "_read_legacy", slow_read)
    assert state_store.main(["--db", str(db), "import", str(root), "--apply"]) == 0
    assert len(reads) == 4
    assert all(not path.exists() for path in state_paths.values())
    assert _lease_rows(db) == {}


def _episode_library(tmp_path, count=3):
    root = tmp_path / "library"
    folder = root / "Show" / "Season 1"
    folder.mkdir(parents=True)
    state_paths = {}
    base_ns = 1_700_000_000_000_000_000
    for ep in range(1, count + 1):
        name = f"Show - S01E{ep:02d}"
        for i, kind in enumerate(("words", "conf", "qc", "mux.log")):
            path = folder / (name + KIND_SUFFIXES[kind])
            path.write_bytes(f"{name}:{kind}\n".encode())
            os.chmod(path, 0o640)
            ns = base_ns + ep * 10_000_000 + i * 1_000_000
            os.utime(path, ns=(ns, ns))
            state_paths[(name, kind)] = path
    return root, state_paths


def _replace_lease(db, key, *, owner="builder", token="external", expires_in=3600.0):
    conn = state_store.connect(db)
    try:
        now = time.time()
        with state_store.transaction(conn):
            conn.execute(
                "INSERT INTO episodes(relpath, updated_at) VALUES(?,?) ON CONFLICT(relpath) DO NOTHING",
                (key, now),
            )
            conn.execute("DELETE FROM episode_leases WHERE relpath=?", (key,))
            conn.execute(
                "INSERT INTO episode_leases(relpath, owner, token, acquired_at, renewed_at, expires_at) VALUES(?,?,?,?,?,?)",
                (key, owner, token, now, now, now + expires_in),
            )
    finally:
        conn.close()


def _lease_rows(db):
    conn = state_store.connect(db)
    try:
        return {row["relpath"]: dict(row) for row in conn.execute("SELECT relpath, owner, token, expires_at FROM episode_leases")}
    finally:
        conn.close()


def _bind_root(db, root):
    result = state_store.bind_library(root, db=db)
    assert result["bound"] or result["root"] == state_store._library_root(root)


def _path_key(root, path):
    return os.path.relpath(str(path), str(root)).replace(os.sep, "/").split(".dubtitles")[0]


def _prune_library(tmp_path):
    root = tmp_path / "library"
    (root / "Show").mkdir(parents=True)
    (root / "Show" / "Keep.mkv").write_bytes(b"video")
    db = tmp_path / "state.db"
    _bind_root(db, root)
    conn = state_store.connect(db)
    try:
        state_store.put_artifact(conn, "Show/Keep", "words", b"keep")
        for key in ("Show/Gone1", "Show/Gone2", "Show/Gone3"):
            state_store.put_artifact(conn, key, "words", b"gone")
    finally:
        conn.close()
    return root, db


def test_import_takes_leases_per_episode_and_finishes_after_the_lease_ttl(tmp_path, monkeypatch):
    root, state_paths = _episode_library(tmp_path, 3)
    db = tmp_path / "state.db"
    clock = [1000.0]
    monkeypatch.setattr(state_store.time, "time", lambda: clock[0])
    real_read = state_store._read_legacy
    first_leases = {}

    def slow_read(path):
        clock[0] += 80.0
        key = _path_key(root, path)
        if key not in first_leases:
            first_leases[key] = _lease_rows(db)
        return real_read(path)

    monkeypatch.setattr(state_store, "_read_legacy", slow_read)
    rc = state_store.main(["--db", str(db), "import", str(root), "--apply"])

    assert rc == 0
    assert all(not path.exists() for path in state_paths.values())
    assert first_leases
    for key, leases in first_leases.items():
        assert set(leases) == {key}, (key, leases)
        assert leases[key]["owner"] == "state-migrate"
    assert _lease_rows(db) == {}


def test_export_takes_leases_per_episode_and_finishes_after_the_lease_ttl(tmp_path, monkeypatch):
    root, state_paths = _episode_library(tmp_path, 3)
    db = tmp_path / "state.db"
    assert state_store.main(["--db", str(db), "import", str(root), "--apply"]) == 0
    clock = [1000.0]
    monkeypatch.setattr(state_store.time, "time", lambda: clock[0])
    real_write = state_store._write_export_file
    first_leases = {}

    def slow_write(dest, payload, meta):
        clock[0] += 80.0
        key = _path_key(root, dest)
        if key not in first_leases:
            first_leases[key] = _lease_rows(db)
        return real_write(dest, payload, meta)

    monkeypatch.setattr(state_store, "_write_export_file", slow_write)
    rc = state_store.main(["--db", str(db), "export", str(root), "--apply"])

    assert rc == 0
    assert all(path.exists() for path in state_paths.values())
    assert first_leases
    for key, leases in first_leases.items():
        assert set(leases) == {key}, (key, leases)
        assert leases[key]["owner"] == "state-migrate"
    assert _lease_rows(db) == {}


def test_prune_takes_leases_per_episode_and_finishes_after_the_lease_ttl(tmp_path, monkeypatch, capsys):
    root, db = _prune_library(tmp_path)
    clock = [1000.0]
    monkeypatch.setattr(state_store.time, "time", lambda: clock[0])
    real_state = state_store._episode_video_state
    first_leases = {}

    def slow_state(root_arg, relpath):
        if not first_leases:
            first_leases["at_scan"] = _lease_rows(db)
        clock[0] += 200.0
        return real_state(root_arg, relpath)

    monkeypatch.setattr(state_store, "_episode_video_state", slow_state)
    rc = state_store.main(["--db", str(db), "prune", str(root), "--apply", "--force", "--json"])

    out = json.loads(capsys.readouterr().out)
    assert rc == 0
    assert first_leases == {"at_scan": {}}
    assert out["removed"] == 3
    assert out["lease_skips"] == []
    conn = state_store.connect(db)
    try:
        assert conn.execute("SELECT count(*) FROM episodes").fetchone()[0] == 1
    finally:
        conn.close()
    assert _lease_rows(db) == {}


def test_import_skips_an_episode_leased_mid_run_and_continues(tmp_path, monkeypatch, capsys):
    root, state_paths = _episode_library(tmp_path, 3)
    db = tmp_path / "state.db"
    e1 = "Show/Season 1/Show - S01E01"
    e2 = "Show/Season 1/Show - S01E02"
    e3 = "Show/Season 1/Show - S01E03"
    real_read = state_store._read_legacy
    injected = [False]

    def racing_read(path):
        data, st = real_read(path)
        if not injected[0] and str(path).endswith("Show - S01E01.dubtitles.words.json"):
            injected[0] = True
            _replace_lease(db, e2)
        return data, st

    monkeypatch.setattr(state_store, "_read_legacy", racing_read)
    rc = state_store.main(["--db", str(db), "import", str(root), "--apply", "--json"])
    captured = capsys.readouterr()
    out = json.loads(captured.out)

    assert rc == 1
    assert [entry["relpath"] for entry in out["lease_skips"]] == [e2]
    assert any(entry["path"] == e2 for entry in out["skipped"])
    assert "lease" in captured.err.lower()
    for (name, _kind), path in state_paths.items():
        assert path.exists() is (name == "Show - S01E02")
    conn = state_store.connect(db)
    try:
        assert state_store.get_artifact(conn, e1, "words") is not None
        assert state_store.get_artifact(conn, e2, "words") is None
        assert state_store.get_artifact(conn, e3, "words") is not None
    finally:
        conn.close()
    leases = _lease_rows(db)
    assert set(leases) == {e2}
    assert leases[e2]["owner"] == "builder"
    assert leases[e2]["token"] == "external"


def test_import_rechecks_the_lease_before_unlinking_and_continues(tmp_path, monkeypatch, capsys):
    root, state_paths = _episode_library(tmp_path, 2)
    db = tmp_path / "state.db"
    e1 = "Show/Season 1/Show - S01E01"
    e2 = "Show/Season 1/Show - S01E02"
    real_put = state_store.put_artifact
    injected = [False]

    def taking_over_put(conn, relpath, kind, payload, meta=None, slot="live"):
        result = real_put(conn, relpath, kind, payload, meta=meta, slot=slot)
        if not injected[0] and relpath == e1 and kind == "words" and slot == "live":
            injected[0] = True
            _replace_lease(db, e1)
        return result

    monkeypatch.setattr(state_store, "put_artifact", taking_over_put)
    rc = state_store.main(["--db", str(db), "import", str(root), "--apply", "--json"])
    captured = capsys.readouterr()
    out = json.loads(captured.out)

    assert rc == 1
    assert [entry["relpath"] for entry in out["lease_skips"]] == [e1]
    assert "lease" in captured.err.lower()
    assert state_paths[("Show - S01E01", "words")].exists()
    assert all(not path.exists() for (name, _kind), path in state_paths.items() if name == "Show - S01E02")
    conn = state_store.connect(db)
    try:
        assert state_store.get_artifact(conn, e1, "words") is not None
        assert state_store.get_artifact(conn, e2, "words") is not None
    finally:
        conn.close()


def test_export_skips_an_episode_leased_mid_run_and_continues(tmp_path, monkeypatch, capsys):
    root, state_paths = _episode_library(tmp_path, 3)
    db = tmp_path / "state.db"
    assert state_store.main(["--db", str(db), "import", str(root), "--apply"]) == 0
    capsys.readouterr()
    e1 = "Show/Season 1/Show - S01E01"
    e2 = "Show/Season 1/Show - S01E02"
    real_state = state_store._export_file_state
    injected = [False]

    def racing_state(dest, payload, meta):
        result = real_state(dest, payload, meta)
        if not injected[0] and _path_key(root, dest) == e1:
            injected[0] = True
            _replace_lease(db, e2)
        return result

    monkeypatch.setattr(state_store, "_export_file_state", racing_state)
    rc = state_store.main(["--db", str(db), "export", str(root), "--apply", "--json"])
    captured = capsys.readouterr()
    out = json.loads(captured.out)

    assert rc == 1
    assert [entry["relpath"] for entry in out["lease_skips"]] == [e2]
    assert any(entry["path"] == e2 for entry in out["skipped"])
    assert "lease" in captured.err.lower()
    for (name, _kind), path in state_paths.items():
        assert path.exists() is (name != "Show - S01E02")


def test_export_rechecks_the_lease_before_writing_and_skips_the_episode(tmp_path, monkeypatch, capsys):
    root, state_paths = _episode_library(tmp_path, 2)
    db = tmp_path / "state.db"
    assert state_store.main(["--db", str(db), "import", str(root), "--apply"]) == 0
    capsys.readouterr()
    e1 = "Show/Season 1/Show - S01E01"
    real_state = state_store._export_file_state
    injected = [False]

    def taking_over_state(dest, payload, meta):
        result = real_state(dest, payload, meta)
        if not injected[0] and _path_key(root, dest) == e1:
            injected[0] = True
            _replace_lease(db, e1)
        return result

    monkeypatch.setattr(state_store, "_export_file_state", taking_over_state)
    rc = state_store.main(["--db", str(db), "export", str(root), "--apply", "--json"])
    captured = capsys.readouterr()
    out = json.loads(captured.out)

    assert rc == 1
    assert [entry["relpath"] for entry in out["lease_skips"]] == [e1]
    assert all(not path.exists() for (name, _kind), path in state_paths.items() if name == "Show - S01E01")
    assert all(path.exists() for (name, _kind), path in state_paths.items() if name == "Show - S01E02")


def test_prune_skips_an_episode_leased_mid_run_and_continues(tmp_path, monkeypatch, capsys):
    root, db = _prune_library(tmp_path)
    real_state = state_store._episode_video_state
    injected = [False]

    def racing_state(root_arg, relpath):
        result = real_state(root_arg, relpath)
        if not injected[0] and relpath == "Show/Gone1":
            injected[0] = True
            _replace_lease(db, "Show/Gone2")
        return result

    monkeypatch.setattr(state_store, "_episode_video_state", racing_state)
    rc = state_store.main(["--db", str(db), "prune", str(root), "--apply", "--force", "--json"])
    captured = capsys.readouterr()
    out = json.loads(captured.out)

    assert rc == 1
    assert [entry["relpath"] for entry in out["lease_skips"]] == ["Show/Gone2"]
    assert any(entry["relpath"] == "Show/Gone2" for entry in out["skipped"])
    assert "lease" in captured.err.lower()
    assert out["removed"] == 2
    conn = state_store.connect(db)
    try:
        assert state_store.get_artifact(conn, "Show/Gone1", "words") is None
        assert state_store.get_artifact(conn, "Show/Gone2", "words") is not None
        assert state_store.get_artifact(conn, "Show/Gone3", "words") is None
        assert state_store.get_artifact(conn, "Show/Keep", "words") is not None
    finally:
        conn.close()


def test_prune_rechecks_the_lease_before_deleting_an_episode(tmp_path, monkeypatch, capsys):
    root, db = _prune_library(tmp_path)
    target = "Show/Gone1"
    real_verify = state_store._verify_migration_lease
    injected = [False]

    def taking_over_verify(conn, relpath, token):
        if relpath == target and not injected[0]:
            injected[0] = True
            now = time.time()
            conn.execute("DELETE FROM episode_leases WHERE relpath=?", (relpath,))
            conn.execute(
                "INSERT INTO episode_leases(relpath, owner, token, acquired_at, renewed_at, expires_at) VALUES(?,?,?,?,?,?)",
                (relpath, "builder", "external", now, now, now + 3600),
            )
        return real_verify(conn, relpath, token)

    monkeypatch.setattr(state_store, "_verify_migration_lease", taking_over_verify)
    rc = state_store.main(["--db", str(db), "prune", str(root), "--apply", "--force", "--json"])
    captured = capsys.readouterr()
    out = json.loads(captured.out)

    assert rc == 1
    assert injected[0] is True
    assert [entry["relpath"] for entry in out["lease_skips"]] == [target]
    assert any(entry["relpath"] == target for entry in out["skipped"])
    assert "lease" in captured.err.lower()
    assert out["removed"] == 2
    conn = state_store.connect(db)
    try:
        assert state_store.get_artifact(conn, target, "words") is not None
        assert state_store.get_artifact(conn, "Show/Gone2", "words") is None
        assert state_store.get_artifact(conn, "Show/Gone3", "words") is None
    finally:
        conn.close()


# --- #386: export conflicts, root binding, and unreadable videos -----------------


def test_export_apply_refuses_to_overwrite_a_differing_file_and_honours_force(tmp_path, capsys):
    root, _video, state_paths, _parked, _safety = _library(tmp_path)
    db = tmp_path / "state.db"
    assert state_store.main(["--db", str(db), "import", str(root), "--apply"]) == 0
    newer = b'{"newer_hand_edit": true}'
    state_paths["words"].write_bytes(newer)
    capsys.readouterr()

    rc = state_store.main(["--db", str(db), "export", str(root), "--kind", "words", "--apply", "--json"])
    out = json.loads(capsys.readouterr().out)

    assert rc != 0, "skipping a differing destination must make export visible to callers"
    assert state_paths["words"].read_bytes() == newer, "the newer hand edit was overwritten without --force"
    assert any(entry["path"].endswith(KIND_SUFFIXES["words"]) for entry in out["skipped"])

    rc = state_store.main(["--db", str(db), "export", str(root), "--kind", "words", "--apply", "--force"])
    assert rc == 0
    assert state_paths["words"].read_bytes() != newer, "--force is the explicit overwrite flag"
    assert state_paths["words"].read_bytes().startswith(b'{"transcribe_version"')


def test_a_second_root_cannot_import_export_or_prune_into_a_bound_database(tmp_path, capsys):
    root_a, _video, state_paths, _parked, _safety = _library(tmp_path / "root_a")
    db = tmp_path / "state.db"
    assert state_store.main(["--db", str(db), "import", str(root_a), "--apply"]) == 0

    root_b = tmp_path / "root_b"
    folder_b = root_b / "Show" / "Season 1"
    folder_b.mkdir(parents=True)
    (folder_b / "Other.mkv").write_bytes(b"video")
    (folder_b / "Other.dubtitles.words.json").write_text("{}")
    capsys.readouterr()

    rc = state_store.main(["--db", str(db), "import", str(root_b), "--apply"])
    assert rc != 0
    assert (folder_b / "Other.dubtitles.words.json").exists(), "refused import must not remove the other root's file"
    (folder_b / "Other.dubtitles.words.json").unlink()

    rc = state_store.main(["--db", str(db), "prune", str(root_b), "--apply", "--force"])
    assert rc != 0
    assert state_paths["words"].exists() is False
    conn = state_store.connect(db)
    try:
        assert state_store.get_artifact(conn, "Show/Season 1/Show - S01E01", "done") is not None
        assert conn.execute("SELECT count(*) FROM episodes").fetchone()[0] == 1
    finally:
        conn.close()

    rc = state_store.main(["--db", str(db), "export", str(root_b), "--apply"])
    assert rc != 0
    assert not list(folder_b.glob("*.dubtitles.*")), "refused export must not write another root's rows here"


def test_unbound_pre_upgrade_database_refuses_prune_and_export_for_another_root(tmp_path, capsys):
    root_a = tmp_path / "root_a"
    folder_a = root_a / "ShowA" / "Season 1"
    folder_a.mkdir(parents=True)
    (folder_a / "Ep01.mkv").write_bytes(b"video")
    db = tmp_path / "state.db"
    conn = state_store.connect(db)
    try:
        state_store.put_artifact(conn, "ShowA/Season 1/Ep01", "words", b"rootA state")
    finally:
        conn.close()
    raw = sqlite3.connect(db)
    try:
        raw.execute("DROP TABLE store_meta")
        raw.commit()
    finally:
        raw.close()

    root_b = tmp_path / "root_b"
    folder_b = root_b / "ShowB" / "Season 1"
    folder_b.mkdir(parents=True)
    (folder_b / "Ep02.mkv").write_bytes(b"video")

    for argv in (
        ["prune", str(root_b), "--json"],
        ["prune", str(root_b), "--apply", "--force"],
    ):
        rc = state_store.main(["--db", str(db), *argv])
        err = capsys.readouterr().err.lower()
        assert rc != 0
        assert "not bound" in err
        conn = state_store.connect(db)
        try:
            assert state_store.get_artifact(conn, "ShowA/Season 1/Ep01", "words") is not None
            assert state_store._stored_root(conn) is None
        finally:
            conn.close()

    rc = state_store.main(["--db", str(db), "export", str(root_b), "--apply"])
    err = capsys.readouterr().err.lower()
    assert rc != 0
    assert "not bound" in err
    assert not list(folder_b.glob("*.dubtitles.*"))
    conn = state_store.connect(db)
    try:
        assert state_store.get_artifact(conn, "ShowA/Season 1/Ep01", "words") is not None
        assert state_store._stored_root(conn) is None
    finally:
        conn.close()


def test_bind_explicitly_locks_a_pre_upgrade_database_to_one_root(tmp_path, capsys):
    root_a = tmp_path / "root_a"
    (root_a / "ShowA").mkdir(parents=True)
    (root_a / "ShowA" / "Ep01.mkv").write_bytes(b"video")
    root_b = tmp_path / "root_b"
    root_b.mkdir()
    db = tmp_path / "state.db"
    conn = state_store.connect(db)
    try:
        state_store.put_artifact(conn, "ShowA/Ep01", "words", b"rootA state")
    finally:
        conn.close()
    raw = sqlite3.connect(db)
    try:
        raw.execute("DROP TABLE store_meta")
        raw.commit()
    finally:
        raw.close()

    assert state_store.main(["--db", str(db), "bind", str(root_a)]) == 0
    conn = state_store.connect(db)
    try:
        assert state_store._stored_root(conn) == state_store._library_root(root_a)
    finally:
        conn.close()

    rc = state_store.main(["--db", str(db), "bind", str(root_b)])
    assert rc != 0
    assert "bound to library root" in capsys.readouterr().err
    rc = state_store.main(["--db", str(db), "prune", str(root_b), "--apply", "--force"])
    assert rc != 0
    assert state_store.main(["--db", str(db), "prune", str(root_a), "--apply"]) == 0


def test_prune_skips_a_video_it_cannot_inspect_instead_of_pruning_it(tmp_path, monkeypatch, capsys):
    root = tmp_path / "library"
    folder = root / "Show"
    folder.mkdir(parents=True)
    (folder / "Ep01.mkv").write_bytes(b"video")
    db = tmp_path / "state.db"
    assert state_store.main(["--db", str(db), "import", str(root), "--apply"]) == 0
    capsys.readouterr()
    conn = state_store.connect(db)
    try:
        state_store.put_artifact(conn, "Show/Ep01", "words", b"keep")
    finally:
        conn.close()

    real_scandir = os.scandir

    class Entry:
        def __init__(self, entry):
            self._entry = entry
            self.name = entry.name

        def is_dir(self):
            return self._entry.is_dir()

        def is_file(self):
            if self.name.endswith(".mkv"):
                raise PermissionError("permission denied")
            return self._entry.is_file()

    class FakeScan:
        def __init__(self, entries):
            self._it = iter(entries)

        def __iter__(self):
            return self._it

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    def fake_scandir(path):
        with real_scandir(path) as it:
            return FakeScan([Entry(entry) for entry in it])

    monkeypatch.setattr(state_store.os, "scandir", fake_scandir)

    rc = state_store.main(["--db", str(db), "prune", str(root), "--apply", "--force", "--json"])
    out = json.loads(capsys.readouterr().out)

    assert rc != 0
    assert out["removed"] == 0
    assert out["candidates"] == []
    assert any(entry["relpath"] == "Show/Ep01" and "cannot inspect" in entry["reason"] for entry in out["skipped"])
    conn = state_store.connect(db)
    try:
        assert state_store.get_artifact(conn, "Show/Ep01", "words") is not None
    finally:
        conn.close()


def test_unbound_pre_upgrade_database_refuses_import_for_another_root(tmp_path, capsys):
    root_a = tmp_path / "root_a"
    folder_a = root_a / "ShowA" / "Season 1"
    folder_a.mkdir(parents=True)
    (folder_a / "Ep01.mkv").write_bytes(b"video")
    db = tmp_path / "state.db"
    conn = state_store.connect(db)
    try:
        state_store.put_artifact(conn, "ShowA/Season 1/Ep01", "words", b"rootA state")
    finally:
        conn.close()
    raw = sqlite3.connect(db)
    try:
        raw.execute("DROP TABLE store_meta")
        raw.commit()
    finally:
        raw.close()

    root_b = tmp_path / "root_b"
    folder_b = root_b / "ShowB" / "Season 1"
    folder_b.mkdir(parents=True)
    (folder_b / "Ep02.mkv").write_bytes(b"video")
    sidecar = folder_b / "Ep02.dubtitles.words.json"
    sidecar.write_text("{}")

    rc = state_store.main(["--db", str(db), "import", str(root_b), "--apply", "--json"])
    captured = capsys.readouterr()
    assert rc != 0, "a populated unbound database must not be bound implicitly by import --apply"
    assert "not bound" in captured.err.lower()
    assert sidecar.exists(), "refused import must not remove the other root's file"
    conn = state_store.connect(db)
    try:
        assert state_store.get_artifact(conn, "ShowA/Season 1/Ep01", "words") is not None
        assert state_store._stored_root(conn) is None
    finally:
        conn.close()


def test_export_apply_refuses_to_overwrite_an_unreadable_file_and_honours_force(tmp_path, capsys):
    if os.geteuid() == 0:
        pytest.skip("permission check needs a non-root user")
    root, state_paths = _episode_library(tmp_path, 1)
    db = tmp_path / "state.db"
    dest = state_paths[("Show - S01E01", "words")]
    original = dest.read_bytes()
    assert state_store.main(["--db", str(db), "import", str(root), "--apply"]) == 0
    capsys.readouterr()
    newer = b'{"newer_hand_edit": true}'
    dest.write_bytes(newer)
    os.chmod(dest, 0o000)
    try:
        rc = state_store.main(["--db", str(db), "export", str(root), "--kind", "words", "--apply", "--json"])
        out = json.loads(capsys.readouterr().out)
        assert rc != 0, "an unreadable destination must not be overwritten silently"
        assert out["written"] == 0
        assert any(entry["path"].endswith(KIND_SUFFIXES["words"]) for entry in out["skipped"])
    finally:
        os.chmod(dest, 0o640)
    assert dest.read_bytes() == newer, "the unreadable destination was overwritten without --force"

    rc = state_store.main(["--db", str(db), "export", str(root), "--kind", "words", "--apply", "--force"])
    assert rc == 0
    assert dest.read_bytes() == original, "--force is the explicit overwrite flag"


def test_export_apply_skip_leaves_the_parent_directory_mtime_alone(tmp_path, capsys):
    root, state_paths = _episode_library(tmp_path, 1)
    db = tmp_path / "state.db"
    assert state_store.main(["--db", str(db), "import", str(root), "--apply"]) == 0
    capsys.readouterr()
    dest = state_paths[("Show - S01E01", "words")]
    folder = dest.parent
    dest.write_bytes(b'{"newer_hand_edit": true}')
    touched_ns = 1_750_000_000_000_000_000
    os.utime(folder, ns=(touched_ns, touched_ns))

    rc = state_store.main(["--db", str(db), "export", str(root), "--kind", "words", "--apply", "--json"])
    out = json.loads(capsys.readouterr().out)

    assert rc != 0
    assert out["written"] == 0
    assert os.stat(folder).st_mtime_ns == touched_ns, "a skipped export must not touch the parent directory"


def test_export_dry_run_skips_unreadable_and_differing_destinations_without_force(tmp_path, capsys):
    if os.geteuid() == 0:
        pytest.skip("permission check needs a non-root user")
    root, state_paths = _episode_library(tmp_path, 1)
    db = tmp_path / "state.db"
    dest = state_paths[("Show - S01E01", "words")]
    assert state_store.main(["--db", str(db), "import", str(root), "--apply"]) == 0
    capsys.readouterr()

    dest.write_bytes(b'{"newer_hand_edit": true}')
    rc = state_store.main(["--db", str(db), "export", str(root), "--kind", "words", "--json"])
    out = json.loads(capsys.readouterr().out)
    assert rc != 0
    assert out["would_write"] == 0
    assert out["mismatched"] == 1
    assert any(entry["path"].endswith(KIND_SUFFIXES["words"]) for entry in out["skipped"])

    os.chmod(dest, 0o000)
    try:
        rc = state_store.main(["--db", str(db), "export", str(root), "--kind", "words", "--json"])
        out = json.loads(capsys.readouterr().out)
        assert rc != 0, "dry run on an unreadable destination must match --apply and exit non-zero"
        assert out["would_write"] == 0
        assert out["mismatched"] == 1
        assert any(
            entry["path"].endswith(KIND_SUFFIXES["words"]) and "cannot be read" in entry["reason"] for entry in out["skipped"]
        )

        rc_force = state_store.main(["--db", str(db), "export", str(root), "--kind", "words", "--force", "--json"])
        out_force = json.loads(capsys.readouterr().out)
        assert rc_force == 0
        assert out_force["would_write"] == 1
        assert out_force["skipped"] == []
    finally:
        os.chmod(dest, 0o640)


def test_unbound_database_with_only_spend_entries_refuses_import_apply(tmp_path, capsys):
    db = tmp_path / "state.db"
    conn = state_store.connect(db)
    try:
        conn.execute(
            "INSERT INTO spend_entries(id, at, month, provider, estimated_usd, amount_usd, status) "
            "VALUES ('entry-1', 1767052800.0, '2026-12', 'openai', 0.01, 0.01, 'settled')"
        )
        conn.commit()
    finally:
        conn.close()
    raw = sqlite3.connect(db)
    try:
        raw.execute("DROP TABLE store_meta")
        raw.commit()
    finally:
        raw.close()

    root_b = tmp_path / "root_b"
    folder_b = root_b / "ShowB" / "Season 1"
    folder_b.mkdir(parents=True)
    (folder_b / "Ep02.mkv").write_bytes(b"video")
    sidecar = folder_b / "Ep02.dubtitles.words.json"
    sidecar.write_text("{}")

    rc = state_store.main(["--db", str(db), "import", str(root_b), "--apply", "--json"])
    captured = capsys.readouterr()
    assert rc != 0
    assert "not bound" in captured.err.lower()
    assert sidecar.exists()
    conn = state_store.connect(db)
    try:
        assert state_store._stored_root(conn) is None
    finally:
        conn.close()
