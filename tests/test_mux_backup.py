"""OUTPUT_MODE=mux keeps the original bytes: a hardlink <dir>/.<basename>.dubtitlerr-orig made right before the replace.

Link fails -> copy if there is room, else the mux is refused (stage "refused", detail "backup-failed") with the original
untouched. Each merge pass prunes backups older than 14 days. Sidecar mode never makes one.
"""

import errno
import os
import stat
import subprocess
import time

import pytest

import common
import mux

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ORIG = b"original-episode-bytes"
MUXED = b"muxed-episode-bytes-with-the-dubtitles-track"


@pytest.fixture(autouse=True)
def _mux_setup(monkeypatch):
    monkeypatch.setenv("OUTPUT_MODE", "mux")
    monkeypatch.setattr(common, "OUTPUT_ROOT", "")
    monkeypatch.setattr(mux.os, "chown", lambda *a, **k: None)
    monkeypatch.setattr(mux, "verify", lambda orig, out: "ok")
    monkeypatch.setattr(
        mux,
        "identify",
        lambda p: {"tracks": [{"id": 0, "type": "audio", "properties": {"language": "eng", "default_track": True}}]},
    )
    real_run = subprocess.run

    def fake_mkvmerge(cmd, **kw):  # mux.subprocess IS the subprocess module: only intercept the mux command
        if "-o" in cmd:
            return open(cmd[cmd.index("-o") + 1], "wb").write(MUXED)
        return real_run(cmd, **kw)

    monkeypatch.setattr(mux.subprocess, "run", fake_mkvmerge)


def _episode(tmp_path, name="ep.mkv"):
    video = tmp_path / name
    video.write_bytes(ORIG)
    stem = str(tmp_path / os.path.splitext(name)[0])
    (tmp_path / (os.path.basename(stem) + ".eng.dubtitles.srt")).write_text("1\n00:00:00,000 --> 00:00:01,000\nhi\n")
    common.write_pending(stem, str(video))
    return str(video), stem


def _mux_result(d, stem):
    """The verified mux result for ``stem`` in ``d``: <stem>.mkv plus a mux stamp that matches it. Only a backup beside one of
    these may be deleted (mux.backup_releasable)."""
    video = os.path.join(str(d), stem + ".mkv")
    with open(video, "wb") as f:
        f.write(MUXED)
    common.write_stamp(video[: -len(".mkv")] + common.STAMP_SUFFIX, video, mode="mux")
    return video


def _backup(tmp_path, name="ep.mkv"):
    return tmp_path / ("." + name + ".dubtitlerr-orig")


def test_a_mux_leaves_a_hardlink_with_the_original_inode_and_bytes(tmp_path):
    video, stem = _episode(tmp_path)
    inode = os.stat(video).st_ino
    assert mux.process(video, apply=True) == "muxed"
    backup = _backup(tmp_path)
    assert backup.read_bytes() == ORIG
    assert os.stat(backup).st_ino == inode, "a hardlink: no second copy of the bytes"
    assert open(video, "rb").read() == MUXED
    assert os.stat(video).st_ino != inode


def test_an_mp4_original_keeps_its_own_name_in_the_backup(tmp_path):
    video, stem = _episode(tmp_path, "ep.mp4")
    assert mux.process(video, apply=True) == "muxed"
    assert _backup(tmp_path, "ep.mp4").read_bytes() == ORIG
    assert (tmp_path / "ep.mkv").read_bytes() == MUXED


def test_a_dry_run_makes_no_backup(tmp_path):
    video, stem = _episode(tmp_path)
    assert mux.process(video, apply=False) == "plan"
    assert not _backup(tmp_path).exists()


def test_sidecar_mode_never_makes_a_backup(tmp_path, monkeypatch):
    monkeypatch.setenv("OUTPUT_MODE", "sidecar")
    video, stem = _episode(tmp_path)
    assert mux.process(video, apply=True) == "sidecar"
    assert not _backup(tmp_path).exists()
    assert open(video, "rb").read() == ORIG


def test_a_remux_replaces_the_backup_so_there_is_one_slot_per_video(tmp_path):
    video, stem = _episode(tmp_path)
    assert mux.process(video, apply=True) == "muxed"
    os.remove(stem + common.STAMP_SUFFIX)  # reopened
    (tmp_path / "ep.eng.dubtitles.srt").write_text("1\n00:00:00,000 --> 00:00:01,000\nagain\n")
    common.write_pending(stem, video)
    assert mux.process(video, apply=True) == "muxed"
    assert sorted(p.name for p in tmp_path.iterdir() if p.name.endswith(".dubtitlerr-orig")) == [".ep.mkv.dubtitlerr-orig"]
    assert _backup(tmp_path).read_bytes() == MUXED


def test_a_link_failure_falls_back_to_a_copy_when_there_is_room(tmp_path, monkeypatch):
    video, stem = _episode(tmp_path)
    inode = os.stat(video).st_ino

    def no_link(a, b, *rest, **kw):
        raise OSError(errno.EXDEV, "cross-device link")

    monkeypatch.setattr(mux.os, "link", no_link)
    monkeypatch.setattr(mux, "_free_bytes", lambda p: 10 * (1 << 40))
    assert mux.process(video, apply=True) == "muxed"
    backup = _backup(tmp_path)
    assert backup.read_bytes() == ORIG and os.stat(backup).st_ino != inode, "a real copy, not a link"
    assert open(video, "rb").read() == MUXED


def test_a_link_failure_with_no_room_refuses_the_mux_and_leaves_the_original_untouched(tmp_path, monkeypatch):
    video, stem = _episode(tmp_path)
    before = (os.stat(video).st_ino, os.stat(video).st_mtime_ns)

    def no_link(a, b, *rest, **kw):
        raise OSError(errno.EPERM, "operation not permitted")

    free = iter([10 * (1 << 40), 0])  # room for the temp output, none for a second full copy
    monkeypatch.setattr(mux.os, "link", no_link)
    monkeypatch.setattr(mux, "_free_bytes", lambda p: next(free))
    assert mux.process(video, apply=True) == "refused"
    assert open(video, "rb").read() == ORIG
    assert (os.stat(video).st_ino, os.stat(video).st_mtime_ns) == before
    assert not _backup(tmp_path).exists()
    rec = common.read_stages(stem)["mux"]
    assert (rec["outcome"], rec["detail"]) == ("refused", "backup-failed")
    assert not os.path.exists(stem + common.STAMP_SUFFIX), "nothing may read the episode as done"
    assert [p.name for p in tmp_path.iterdir() if "muxtmp" in p.name] == [], "the temp output is cleaned up"
    assert (tmp_path / "ep.eng.dubtitles.srt").exists(), "so the next pass can retry"


def test_a_failed_copy_refuses_too(tmp_path, monkeypatch):
    video, stem = _episode(tmp_path)

    def no_link(a, b, *rest, **kw):
        raise OSError(errno.EXDEV, "cross-device link")

    def no_copy(src, dst, **kw):
        open(dst, "wb").write(b"par")
        raise OSError(errno.ENOSPC, "no space left")

    monkeypatch.setattr(mux.os, "link", no_link)
    monkeypatch.setattr(mux.shutil, "copy2", no_copy)
    monkeypatch.setattr(mux, "_free_bytes", lambda p: 10 * (1 << 40))
    assert mux.process(video, apply=True) == "refused"
    assert open(video, "rb").read() == ORIG
    assert [p.name for p in tmp_path.iterdir() if p.name.endswith(".dubtitlerr-orig")] == [], "no half-written backup left"


# --- pruning -------------------------------------------------------------------------------------------------------------


def test_prune_removes_only_backups_older_than_14_days_and_logs_each(tmp_path, capsys):
    sub = tmp_path / "Show" / "S01"
    sub.mkdir(parents=True)
    old, new, other = sub / ".a.mkv.dubtitlerr-orig", sub / ".b.mkv.dubtitlerr-orig", sub / "a.mkv"
    for p in (old, new, other):
        p.write_bytes(b"x")
    _mux_result(sub, "a")
    _mux_result(sub, "b")
    ctime = os.stat(old).st_ctime
    # the age of a hardlinked backup is its ctime (link() sets it); its mtime is the original video's, years ago
    os.utime(old, (1, 1))
    os.utime(new, (1, 1))
    assert mux.DEFAULT_BACKUP_DAYS == mux.backup_days() == 14
    removed = mux.prune_backups([str(tmp_path)], now=ctime + 13 * 86400)
    assert removed == 0 and old.exists() and new.exists()
    os.utime(new, None)  # touching it changes ctime too
    removed = mux.prune_backups([str(tmp_path)], now=ctime + 15 * 86400 - 5)
    out = capsys.readouterr().out
    assert removed >= 1 and not old.exists() and other.exists()
    assert out.count("pruned backup") == removed and ".a.mkv.dubtitlerr-orig" in out


def test_prune_age_is_ctime_not_mtime(tmp_path):
    p = tmp_path / ".a.mkv.dubtitlerr-orig"
    p.write_bytes(b"x")
    _mux_result(tmp_path, "a")
    os.utime(p, (1, 1))  # an original video from 1970: must not make a fresh backup look 14 days old
    assert mux.prune_backups([str(tmp_path)]) == 0 and p.exists()


def test_prune_ignores_a_missing_root_and_never_follows_it_out(tmp_path):
    assert mux.prune_backups([str(tmp_path / "missing")]) == 0


def test_main_prune_backups_flag(tmp_path, monkeypatch, capsys):
    p = tmp_path / ".a.mkv.dubtitlerr-orig"
    p.write_bytes(b"x")
    _mux_result(tmp_path, "a")
    monkeypatch.setattr(mux.time, "time", lambda: os.stat(p).st_ctime + 15 * 86400)
    assert mux.main(["--prune-backups", str(tmp_path)]) == 0
    assert not p.exists()


# --- end to end through merge_pass.sh ------------------------------------------------------------------------------------


def _merge_pass(tmp_path, days_later, **extra_env):
    """One real merge_pass.sh run over a library holding one backup. ``days_later`` fakes the clock the python stages see (a
    sitecustomize on PYTHONPATH, test-only: ctime cannot be set, and production gets no knob for it)."""
    root = tmp_path / "library"
    show = root / "Show"
    show.mkdir(parents=True)
    backup = show / ".gone.mkv.dubtitlerr-orig"
    backup.write_bytes(b"x")
    _mux_result(show, "gone")
    app = tmp_path / "app"
    app.mkdir()
    (app / "mux.py").symlink_to(os.path.join(REPO, "mux.py"))
    (app / "shell").mkdir()
    (app / "shell" / "lib.sh").write_text(open(os.path.join(REPO, "shell", "lib.sh")).read())
    for name in ("repair.py", "dub_signs_merge.py"):
        (app / name).write_text("")
    bindir = tmp_path / "bin"
    bindir.mkdir()
    for name in ("mkvmerge", "ffmpeg"):
        f = bindir / name
        f.write_text("#!/bin/sh\nexit 0\n")
        f.chmod(f.stat().st_mode | stat.S_IEXEC)
    clock = tmp_path / "clock"
    clock.mkdir()
    (clock / "sitecustomize.py").write_text(
        f"import time\n_real = time.time\ntime.time = lambda: _real() + {days_later} * 86400\n"
    )
    env = dict(os.environ)
    env.update(
        PATH=str(bindir) + os.pathsep + env["PATH"],
        MERGE_ROOTS=str(root),
        APP_DIR=str(app),
        PYTHONPATH=os.pathsep.join((str(clock), REPO)),
        MIN_FREE_GB="0",
        MUX_BACKUP_MIN_FREE_PCT="0",  # these tests are about age; the floor has its own below
    )
    for k in ("MUX_BACKUP_DAYS",):
        env.pop(k, None)
    env.update(extra_env)
    res = subprocess.run(
        ["/bin/sh", os.path.join(REPO, "merge_pass.sh")], env=env, cwd=str(root), capture_output=True, text=True, timeout=120
    )
    return res, backup


def test_a_merge_pass_prunes_a_backup_older_than_14_days_with_one_log_line(tmp_path):
    res, backup = _merge_pass(tmp_path, days_later=15)
    assert res.returncode == 0, res.stdout + res.stderr
    assert not backup.exists()
    assert res.stdout.count("pruned backup") == 1 and ".gone.mkv.dubtitlerr-orig" in res.stdout


def test_a_merge_pass_keeps_a_backup_younger_than_14_days(tmp_path):
    res, backup = _merge_pass(tmp_path, days_later=13)
    assert res.returncode == 0, res.stdout + res.stderr
    assert backup.exists() and "pruned backup" not in res.stdout


def test_a_retry_leaves_no_stray_temp_link_when_the_slot_already_holds_this_inode(tmp_path):
    """R2: a failed finalize is retried; the second make_backup finds the slot linked to the same inode."""
    video, stem = _episode(tmp_path)
    assert mux.make_backup(video) == "link"
    assert mux.make_backup(video) == "link"
    assert sorted(p.name for p in tmp_path.iterdir() if p.name.endswith(".dubtitlerr-orig")) == [".ep.mkv.dubtitlerr-orig"]
    assert _backup(tmp_path).read_bytes() == ORIG


def test_muxing_removes_the_sidecar_a_previous_sidecar_delivery_left(tmp_path, monkeypatch):
    """A sidecar -> mux switch with a custom suffix: the embedded track replaces the sidecar file."""
    monkeypatch.setenv("OUTPUT_MODE", "sidecar")
    monkeypatch.setenv("OUTPUT_SUFFIX", ".en")
    video, stem = _episode(tmp_path)
    old = 1_700_000_000
    os.utime(stem + ".eng.dubtitles.srt", (old, old))  # before delivery: the stamp records the file's mtime
    assert mux.process(video, apply=True) == "sidecar"
    assert (tmp_path / "ep.en.srt").exists()
    os.utime(stem + common.STAMP_SUFFIX, (old, old))
    (tmp_path / "ep.eng.dubtitles.srt").write_text("1\n00:00:00,000 --> 00:00:01,000\nnew\n")  # generate's rebuild
    common.write_pending(stem, video)
    monkeypatch.setenv("OUTPUT_MODE", "mux")
    assert mux.process(video, apply=True) == "muxed"
    assert not (tmp_path / "ep.en.srt").exists()
    assert open(video, "rb").read() == MUXED


# --- round 5 (S1): the EXDEV fallback never writes into the inode the backup links ---------------------------------------


def _exdev_on_the_final_rename(monkeypatch):
    real_replace = os.replace

    def replace(src, dst, *a, **kw):
        if str(src).endswith(".muxtmp.mkv"):
            raise OSError(errno.EXDEV, "Invalid cross-device link")
        return real_replace(src, dst, *a, **kw)

    real_rename = os.rename

    def rename(src, dst, *a, **kw):  # shutil.move tries a rename first; on mergerfs that is EXDEV too, so it copies
        if str(src).endswith(".muxtmp.mkv"):
            raise OSError(errno.EXDEV, "Invalid cross-device link")
        return real_rename(src, dst, *a, **kw)

    monkeypatch.setattr(mux.os, "replace", replace)
    monkeypatch.setattr(mux.os, "rename", rename)


def test_the_exdev_copy_fallback_leaves_the_backup_holding_the_original_bytes(tmp_path, monkeypatch):
    video, stem = _episode(tmp_path)
    _exdev_on_the_final_rename(monkeypatch)
    assert mux.process(video, apply=True) == "muxed"
    assert open(video, "rb").read() == MUXED
    assert _backup(tmp_path).read_bytes() == ORIG, "the copy landed in a new inode, not the one the backup links"
    assert os.stat(video).st_ino != os.stat(_backup(tmp_path)).st_ino


def test_a_failed_exdev_copy_leaves_the_original_intact_and_the_backup_too(tmp_path, monkeypatch):
    video, stem = _episode(tmp_path)
    _exdev_on_the_final_rename(monkeypatch)

    def partial_move(src, dst, *a, **kw):
        with open(dst, "wb") as f:
            f.write(b"muxed-com")
        raise OSError(errno.EIO, "input/output error")

    monkeypatch.setattr(mux.shutil, "move", partial_move)
    assert mux.process(video, apply=True) == "error"
    assert open(video, "rb").read() == ORIG, "the original is back in place, whole"
    assert _backup(tmp_path).read_bytes() == ORIG
    kept = [p for p in tmp_path.iterdir() if "muxtmp" in p.name]
    assert [p.read_bytes() for p in kept] == [MUXED], "the complete new copy is kept (aside or in place)"
    assert (tmp_path / "ep.dubtitles.mux-recovery").exists()


def test_prune_keeps_a_backup_while_a_recovery_marker_is_pending(tmp_path, capsys):
    backup = tmp_path / ".ep.mkv.dubtitlerr-orig"
    backup.write_bytes(b"x")
    _mux_result(tmp_path, "ep")
    (tmp_path / "ep.dubtitles.mux-recovery").write_text("{}")
    assert mux.prune_backups([str(tmp_path)], now=os.stat(backup).st_ctime + 30 * 86400) == 0
    assert backup.exists() and "recovery marker" in capsys.readouterr().out
    os.remove(tmp_path / "ep.dubtitles.mux-recovery")
    assert mux.prune_backups([str(tmp_path)], now=os.stat(backup).st_ctime + 30 * 86400) == 1


# --- MUX_BACKUP_DAYS and MUX_BACKUP_MIN_FREE_PCT -------------------------------------------------------------------------


@pytest.fixture
def _clean_backup_env(monkeypatch):
    for k in ("MUX_BACKUP_DAYS", "MUX_BACKUP_MIN_FREE_PCT", "MERGE_ROOTS"):
        monkeypatch.delenv(k, raising=False)


def test_the_defaults_are_14_days_and_a_10_percent_floor(_clean_backup_env):
    assert (mux.backup_days(), mux.backup_min_free_pct()) == (14, 10.0)
    assert "MUX_BACKUP_DAYS=14 (default)" in mux.backup_settings_line()
    assert "MUX_BACKUP_MIN_FREE_PCT=10 (default)" in mux.backup_settings_line()


@pytest.mark.parametrize("value, days", [("0", 0), ("14", 14), ("365", 365), (" 7 ", 7), ("", 14)])
def test_backup_days_accepts_whole_days_from_0_to_365(monkeypatch, value, days):
    monkeypatch.setenv("MUX_BACKUP_DAYS", value)
    assert mux.backup_days() == days


@pytest.mark.parametrize("bad", ["-1", "366", "14.5", "abc", "1e2", "nan", "0x10"])
def test_backup_days_rejects_anything_else(monkeypatch, bad):
    monkeypatch.setenv("MUX_BACKUP_DAYS", bad)
    with pytest.raises(ValueError, match="MUX_BACKUP_DAYS"):
        mux.backup_days()


@pytest.mark.parametrize("value, pct", [("0", 0.0), ("10", 10.0), ("12.5", 12.5), ("50", 50.0), ("", 10.0)])
def test_backup_min_free_pct_accepts_0_to_50(monkeypatch, value, pct):
    monkeypatch.setenv("MUX_BACKUP_MIN_FREE_PCT", value)
    assert mux.backup_min_free_pct() == pct


@pytest.mark.parametrize("bad", ["-0.1", "50.1", "abc", "nan", "inf", "-inf"])
def test_backup_min_free_pct_rejects_anything_else(monkeypatch, bad):
    monkeypatch.setenv("MUX_BACKUP_MIN_FREE_PCT", bad)
    with pytest.raises(ValueError, match="MUX_BACKUP_MIN_FREE_PCT"):
        mux.backup_min_free_pct()


@pytest.mark.parametrize("name, bad", [("MUX_BACKUP_DAYS", "400"), ("MUX_BACKUP_MIN_FREE_PCT", "75")])
def test_a_bad_value_is_fatal_for_mux_main_and_the_prune_call(tmp_path, monkeypatch, capsys, name, bad):
    video, stem = _episode(tmp_path)
    monkeypatch.setenv(name, bad)
    assert mux.main(["--apply", video]) == mux.EXIT_BAD_BACKUP_SETTING
    out = capsys.readouterr().out
    assert "FATAL" in out and name in out
    assert mux.main(["--prune-backups", str(tmp_path)]) == mux.EXIT_BAD_BACKUP_SETTING == 78
    assert open(video, "rb").read() == ORIG and not _backup(tmp_path).exists()


@pytest.mark.parametrize("name, bad", [("MUX_BACKUP_DAYS", "400"), ("MUX_BACKUP_MIN_FREE_PCT", "75")])
def test_a_bad_value_stops_the_merge_pass_before_any_stage(tmp_path, name, bad):
    res, backup = _merge_pass(tmp_path, days_later=0, **{name: bad})
    assert res.returncode == 1, res.stdout + res.stderr
    assert "FATAL" in res.stdout and name in res.stdout
    assert "### assemble" not in res.stdout
    assert backup.exists()


def test_the_pass_logs_the_effective_values_once(tmp_path):
    res, _ = _merge_pass(tmp_path, days_later=0, MUX_BACKUP_DAYS="30")
    assert res.returncode == 0, res.stdout + res.stderr
    assert res.stdout.count("backup retention:") == 1
    assert "MUX_BACKUP_DAYS=30 MUX_BACKUP_MIN_FREE_PCT=0" in res.stdout


def test_days_zero_deletes_the_backup_right_after_a_verified_mux(tmp_path, monkeypatch):
    monkeypatch.setenv("MUX_BACKUP_DAYS", "0")
    video, stem = _episode(tmp_path)
    seen = {}
    real_finalize = mux._finalize

    def spy(out, final, **kw):
        seen["backup_during"] = _backup(tmp_path).exists()  # it must exist while the original is being replaced
        return real_finalize(out, final, **kw)

    monkeypatch.setattr(mux, "_finalize", spy)
    assert mux.process(video, apply=True) == "muxed"
    assert seen["backup_during"] is True
    assert not _backup(tmp_path).exists()
    assert open(video, "rb").read() == MUXED


def test_days_zero_keeps_the_backup_when_the_mux_does_not_succeed(tmp_path, monkeypatch):
    monkeypatch.setenv("MUX_BACKUP_DAYS", "0")
    video, stem = _episode(tmp_path)
    monkeypatch.setattr(mux, "verify", lambda orig, out: "bad")
    assert mux.process(video, apply=True).startswith("verify-")
    assert not _backup(tmp_path).exists(), "no backup is made before verification"
    assert open(video, "rb").read() == ORIG


def test_the_default_14_days_keeps_the_backup_after_a_mux(tmp_path, _clean_backup_env):
    video, stem = _episode(tmp_path)
    assert mux.process(video, apply=True) == "muxed"
    assert _backup(tmp_path).read_bytes() == ORIG


@pytest.mark.parametrize("days, age, kept", [(30, 20, True), (30, 31, False), (1, 2, False), (0, 0.001, False), (365, 364, True)])
def test_prune_keeps_backups_younger_than_the_setting(tmp_path, monkeypatch, days, age, kept):
    monkeypatch.setenv("MUX_BACKUP_DAYS", str(days))
    monkeypatch.setenv("MUX_BACKUP_MIN_FREE_PCT", "0")
    p = tmp_path / ".a.mkv.dubtitlerr-orig"
    p.write_bytes(b"x")
    _mux_result(tmp_path, "a")
    mux.prune_backups([str(tmp_path)], now=os.stat(p).st_ctime + age * 86400)
    assert p.exists() is kept


# --- the free-space floor ------------------------------------------------------------------------------------------------


def _backups(tmp_path, names):
    """Backup files, oldest first (distinct ctimes), as plain files (nlink 1: the original has been replaced)."""
    out = []
    for n in names:
        p = tmp_path / f".{n}.mkv.dubtitlerr-orig"
        p.write_bytes(b"x" * 10)
        _mux_result(tmp_path, n)
        out.append(p)
        time.sleep(0.02)
    return out


TOTAL = 1_000_000  # bytes of the faked filesystem; a 10% floor is 100_000
ONE = 4096  # what a small backup file really allocates (st_blocks * 512)


def _fake_free(monkeypatch, short):
    """A filesystem ``short`` bytes under a 10% floor (negative: above it) that NEVER shows freed space, as btrfs may not
    right after a delete: the floor has to count what it deleted, not measure again."""
    monkeypatch.setattr(mux, "_fs_space", lambda path: (TOTAL // 10 - short, TOTAL))


def test_below_the_floor_the_oldest_backups_go_first_until_it_is_cleared(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("MUX_BACKUP_MIN_FREE_PCT", "10")
    files = _backups(tmp_path, ["a", "b", "c", "d"])
    _fake_free(monkeypatch, short=2 * ONE)  # two backups cover it
    assert mux.enforce_free_space_floor([str(tmp_path)]) == 2
    assert [f.exists() for f in files] == [False, False, True, True]
    out = capsys.readouterr().out
    assert out.count("pruned backup") == 2 and out.count("below free-space floor") == 2
    assert ".a.mkv" in out.split("pruned backup")[1] and ".b.mkv" in out.split("pruned backup")[2]


def test_above_the_floor_nothing_is_deleted(tmp_path, monkeypatch):
    monkeypatch.setenv("MUX_BACKUP_MIN_FREE_PCT", "10")
    files = _backups(tmp_path, ["a", "b"])
    _fake_free(monkeypatch, short=0)
    assert mux.enforce_free_space_floor([str(tmp_path)]) == 0
    assert all(f.exists() for f in files)


def test_floor_zero_turns_it_off(tmp_path, monkeypatch):
    monkeypatch.setenv("MUX_BACKUP_MIN_FREE_PCT", "0")
    files = _backups(tmp_path, ["a", "b"])
    _fake_free(monkeypatch, short=TOTAL // 10)
    assert mux.enforce_free_space_floor([str(tmp_path)]) == 0
    assert all(f.exists() for f in files)


def test_a_backup_held_by_a_recovery_marker_is_never_deleted(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("MUX_BACKUP_MIN_FREE_PCT", "10")
    files = _backups(tmp_path, ["a", "b", "c"])
    (tmp_path / "a.dubtitles.mux-recovery").write_text("{}")
    _fake_free(monkeypatch, short=ONE)
    assert mux.enforce_free_space_floor([str(tmp_path)]) == 1
    assert files[0].exists() and not files[1].exists() and files[2].exists()
    assert "recovery marker" in capsys.readouterr().out


def test_the_backup_of_the_video_being_muxed_is_protected(tmp_path, monkeypatch):
    monkeypatch.setenv("MUX_BACKUP_MIN_FREE_PCT", "10")
    files = _backups(tmp_path, ["a", "b"])
    _fake_free(monkeypatch, short=ONE)
    assert mux.enforce_free_space_floor([str(tmp_path)], protect=[str(files[0])]) == 1
    assert files[0].exists() and not files[1].exists()


def test_a_backup_that_still_shares_an_inode_with_a_live_file_frees_nothing_and_is_kept(tmp_path, monkeypatch):
    monkeypatch.setenv("MUX_BACKUP_MIN_FREE_PCT", "10")
    video = tmp_path / "a.mkv"
    video.write_bytes(b"x")
    linked = tmp_path / ".a.mkv.dubtitlerr-orig"
    os.link(video, linked)
    time.sleep(0.02)
    (plain,) = _backups(tmp_path, ["b"])
    _fake_free(monkeypatch, short=ONE)
    assert mux.enforce_free_space_floor([str(tmp_path)]) == 1
    assert linked.exists() and not plain.exists()


def test_an_unreachable_floor_is_reported_once_by_the_pass_and_not_by_the_per_backup_call(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("MUX_BACKUP_MIN_FREE_PCT", "10")
    _backups(tmp_path, ["a", "b"])
    _fake_free(monkeypatch, short=10 * ONE)  # more than both backups can give
    assert mux.enforce_free_space_floor([str(tmp_path)], report=True) == 2
    out = capsys.readouterr().out
    assert out.count("free-space floor not reached") == 1
    _backups(tmp_path, ["c"])
    mux.enforce_free_space_floor([str(tmp_path)])
    assert "not reached" not in capsys.readouterr().out


def test_only_the_filesystem_below_the_floor_is_touched(tmp_path, monkeypatch):
    """Two roots on 'different filesystems': the one above the floor keeps its backups."""
    monkeypatch.setenv("MUX_BACKUP_MIN_FREE_PCT", "10")
    low, high = tmp_path / "low", tmp_path / "high"
    low.mkdir()
    high.mkdir()
    lf, hf = _backups(low, ["a"]), _backups(high, ["a"])
    monkeypatch.setattr(mux, "_fs_space", lambda path: (TOTAL // 2, TOTAL) if str(path).startswith(str(high)) else (0, TOTAL))
    assert mux.enforce_free_space_floor([str(low), str(high)]) == 1
    assert not lf[0].exists() and hf[0].exists()


def test_a_new_backup_makes_room_first_without_touching_its_own_slot(tmp_path, monkeypatch, capsys):
    """process(): below the floor, the oldest OTHER backup goes before the new one is made; this video's own slot is protected."""
    monkeypatch.setenv("MUX_BACKUP_MIN_FREE_PCT", "10")
    monkeypatch.setenv("MERGE_ROOTS", str(tmp_path))
    own, other = _backups(tmp_path, ["ep", "other"])  # own slot is the OLDER one
    video, stem = _episode(tmp_path)  # the episode itself, not yet muxed: replaces ep.mkv and leaves its stamp stale
    os.remove(stem + common.STAMP_SUFFIX)
    _fake_free(monkeypatch, short=ONE)
    assert mux.process(video, apply=True) == "muxed"
    assert not other.exists(), "the other video's backup made room"
    assert own.exists() and own.read_bytes() == ORIG, "this video's slot was replaced by the new backup, not deleted first"
    assert "below free-space floor" in capsys.readouterr().out


def test_the_pass_hands_its_root_to_the_per_episode_mux_call_only(tmp_path, monkeypatch):
    """Real merge_pass.sh; the app's mux.py is a wrapper that drops MERGE_ROOTS (as when it is only a shell default in the
    pass), then runs the REAL prune call, and for the per-episode call the REAL floor_roots() + enforce_free_space_floor()
    with free space faked. repair.py and dub_signs_merge.py record the MUX_ROOTS they see."""
    root = tmp_path / "library"
    show = root / "Show"
    show.mkdir(parents=True)
    (show / "ep01.mkv").write_bytes(ORIG)
    (show / "ep01.eng.dubtitles.srt").write_text("1\n00:00:00,000 --> 00:00:01,000\nhi\n")
    common.write_pending(str(show / "ep01"), str(show / "ep01.mkv"))
    old, other = show / ".old.mkv.dubtitlerr-orig", show / ".other.mkv.dubtitlerr-orig"
    old.write_bytes(b"x")
    time.sleep(0.02)
    other.write_bytes(b"x")
    _mux_result(show, "old")
    _mux_result(show, "other")
    app = tmp_path / "app"
    app.mkdir()
    (app / "shell").mkdir()
    (app / "shell" / "lib.sh").write_text(open(os.path.join(REPO, "shell", "lib.sh")).read())
    seen = tmp_path / "seen.log"
    for name in ("repair.py", "dub_signs_merge.py"):
        (app / name).write_text(
            f"import os\nopen({str(seen)!r}, 'a').write({name!r} + ' MUX_ROOTS=' + repr(os.environ.get('MUX_ROOTS')) + '\\n')\n"
        )
    (app / "mux.py").write_text(
        f"""import os, sys
sys.path.insert(0, {REPO!r})
os.environ.pop("MERGE_ROOTS", None)  # unset where mux.py runs, as when it is only the script's shell default
import mux
if "--prune-backups" in sys.argv:
    mux._fs_space = lambda p: (1000000, 1000000)  # ample: the pass-start prune is not the floor case under test
    sys.exit(mux.main())
mux._fs_space = lambda p: (96000, 1000000)  # 4000 bytes under a 10% floor, and it never shows freed space
n = mux.enforce_free_space_floor(mux.floor_roots())
open({str(seen)!r}, 'a').write('mux floor_roots=%r deleted=%d\\n' % (mux.floor_roots(), n))
"""
    )
    bindir = tmp_path / "bin"
    bindir.mkdir()
    for name in ("mkvmerge", "ffmpeg"):
        f = bindir / name
        f.write_text("#!/bin/sh\nexit 0\n")
        f.chmod(f.stat().st_mode | stat.S_IEXEC)
    env = {k: v for k, v in os.environ.items() if k not in ("MUX_ROOTS", "MUX_BACKUP_DAYS")}
    env.update(
        PATH=str(bindir) + os.pathsep + env["PATH"],
        MERGE_ROOTS=str(root),  # the pass needs a root to run in; the wrapper removes it again before mux.py looks
        APP_DIR=str(app),
        PYTHONPATH=REPO,
        OUTPUT_MODE="mux",
        MUX_BACKUP_MIN_FREE_PCT="10",
    )
    res = subprocess.run(
        ["/bin/sh", os.path.join(REPO, "merge_pass.sh")], env=env, cwd=str(root), capture_output=True, text=True, timeout=120
    )
    log = seen.read_text()
    assert f"mux floor_roots=[{str(root)!r}] deleted=1" in log, res.stdout + res.stderr + log
    assert not old.exists() and other.exists(), "the oldest backup made room, found through the pass's own root"
    assert "repair.py MUX_ROOTS=None" in log and "dub_signs_merge.py MUX_ROOTS=None" in log, "not exported to the other stages"


# --- a backup is only deleted beside a verified mux result (B1) -------------------------------------------------------------


class _Killed(BaseException):
    """SIGKILL: not an Exception, so process() cannot clean up after it."""


def _killed_mid_copy(tmp_path, monkeypatch):
    video, stem = _episode(tmp_path)
    _exdev_on_the_final_rename(monkeypatch)
    seen = {}

    def die_mid_copy(src, dst, *a, **kw):
        seen["marker_during_copy"] = os.path.exists(stem + mux.RECOVERY_SUFFIX)
        with open(dst, "wb") as f:
            f.write(b"muxed-com")  # partial copy, in a new inode: the original's name is gone
        raise _Killed()

    monkeypatch.setattr(mux.shutil, "move", die_mid_copy)
    with pytest.raises(_Killed):
        mux.process(video, apply=True)
    assert seen["marker_during_copy"] is True, "the marker exists before dst is unlinked"
    return video, stem


def test_a_sigkill_mid_copy_leaves_a_marker_and_every_delete_path_keeps_the_backup(tmp_path, monkeypatch, capsys):
    video, stem = _killed_mid_copy(tmp_path, monkeypatch)
    backup = _backup(tmp_path)
    assert os.path.exists(stem + mux.RECOVERY_SUFFIX) and open(video, "rb").read() == b"muxed-com"
    assert backup.read_bytes() == ORIG and os.stat(backup).st_nlink == 1, "the only good original"
    monkeypatch.undo()  # a later pass, after the kill
    monkeypatch.setattr(mux.subprocess, "run", subprocess.run)
    # 1. age, far past any retention
    monkeypatch.setenv("MUX_BACKUP_DAYS", "1")
    assert mux.prune_backups([str(tmp_path)], now=os.stat(backup).st_ctime + 400 * 86400) == 0
    # 2. MUX_BACKUP_DAYS=0: the post-mux drop, and the pass-start prune (every backup is over 0 days old)
    monkeypatch.setenv("MUX_BACKUP_DAYS", "0")
    mux._drop_backup_if_not_retained(video)
    assert mux.prune_backups([str(tmp_path)], now=os.stat(backup).st_ctime + 1) == 0
    # 3. the free-space floor
    monkeypatch.setenv("MUX_BACKUP_MIN_FREE_PCT", "10")
    monkeypatch.setattr(mux, "_fs_space", lambda p: (1, TOTAL))
    assert mux.enforce_free_space_floor([str(tmp_path)], report=True) == 0
    assert backup.exists() and backup.read_bytes() == ORIG
    assert capsys.readouterr().out.count("mux-recovery marker is pending") >= 3


def test_the_marker_is_gone_once_the_copy_has_succeeded_and_been_verified(tmp_path, monkeypatch):
    video, stem = _episode(tmp_path)
    _exdev_on_the_final_rename(monkeypatch)
    assert mux.process(video, apply=True) == "muxed"
    assert not os.path.exists(stem + mux.RECOVERY_SUFFIX)


def test_a_short_copy_is_a_failed_copy_and_keeps_the_marker(tmp_path, monkeypatch):
    video, stem = _episode(tmp_path)
    _exdev_on_the_final_rename(monkeypatch)
    monkeypatch.setattr(mux.shutil, "move", lambda src, dst, *a, **kw: open(dst, "wb").write(b"short"))
    assert mux.process(video, apply=True) == "error"
    assert os.path.exists(stem + mux.RECOVERY_SUFFIX) and _backup(tmp_path).read_bytes() == ORIG


def test_a_same_device_rename_writes_no_marker_at_all(tmp_path):
    video, stem = _episode(tmp_path)
    marker_seen = []
    real = mux._finalize
    mux._finalize = lambda *a, **kw: (marker_seen.append(os.path.exists(stem + mux.RECOVERY_SUFFIX)), real(*a, **kw))[1]
    try:
        assert mux.process(video, apply=True) == "muxed"
    finally:
        mux._finalize = real
    assert marker_seen == [False] and not os.path.exists(stem + mux.RECOVERY_SUFFIX)


def test_a_renamed_or_sidecar_redelivered_episodes_backup_ages_out(tmp_path, monkeypatch):
    """C1: Sonarr renamed the video and the episode was re-delivered as a sidecar. Nothing marks the backup as precious, so it
    goes with age (and with the floor and DAYS=0), not after a human notices it."""
    backup = tmp_path / ".old.mkv.dubtitlerr-orig"
    backup.write_bytes(ORIG)
    (tmp_path / "new.mkv").write_bytes(ORIG)
    common.write_stamp(str(tmp_path / ("new" + common.STAMP_SUFFIX)), str(tmp_path / "new.mkv"), mode="sidecar")
    monkeypatch.setenv("MUX_BACKUP_DAYS", "14")
    assert mux.prune_backups([str(tmp_path)], now=os.stat(backup).st_ctime + 30 * 86400) == 1
    assert not backup.exists()
    for days, pct in (("0", "0"), ("14", "10")):
        again = tmp_path / ".old2.mkv.dubtitlerr-orig"
        again.write_bytes(ORIG)
        monkeypatch.setenv("MUX_BACKUP_DAYS", days)
        monkeypatch.setenv("MUX_BACKUP_MIN_FREE_PCT", pct)
        if days == "0":
            mux._drop_backup_if_not_retained(str(tmp_path / "old2.mkv"))
        else:
            monkeypatch.setattr(mux, "_fs_space", lambda p: (1, TOTAL))
            assert mux.enforce_free_space_floor([str(tmp_path)]) == 1
        assert not again.exists()


@pytest.mark.parametrize("bad", ["1_4", "١٤", "１４", "+14", "14 5", "0x0e", "1e1"])
def test_backup_days_takes_ascii_digits_only(monkeypatch, bad):
    monkeypatch.setenv("MUX_BACKUP_DAYS", bad)
    with pytest.raises(ValueError, match="MUX_BACKUP_DAYS"):
        mux.backup_days()


@pytest.mark.parametrize("bad", ["1_0", "１０", "1e1", "+10", "٣"])
def test_backup_min_free_pct_takes_plain_ascii_numbers_only(monkeypatch, bad):
    monkeypatch.setenv("MUX_BACKUP_MIN_FREE_PCT", bad)
    with pytest.raises(ValueError, match="MUX_BACKUP_MIN_FREE_PCT"):
        mux.backup_min_free_pct()


def test_an_argparse_usage_error_is_not_reported_as_a_bad_backup_setting(tmp_path):
    app = tmp_path / "app"
    (app / "shell").mkdir(parents=True)
    (app / "shell" / "lib.sh").write_text(open(os.path.join(REPO, "shell", "lib.sh")).read())
    (app / "mux.py").write_text("import sys\nsys.exit(2)  # as argparse does for a usage error\n")
    for name in ("repair.py", "dub_signs_merge.py"):
        (app / name).write_text("")
    root = tmp_path / "lib"
    root.mkdir()
    bindir = tmp_path / "bin"
    bindir.mkdir()
    for name in ("mkvmerge", "ffmpeg"):
        f = bindir / name
        f.write_text("#!/bin/sh\nexit 0\n")
        f.chmod(f.stat().st_mode | stat.S_IEXEC)
    env = dict(
        os.environ, PATH=str(bindir) + os.pathsep + os.environ["PATH"], MERGE_ROOTS=str(root), APP_DIR=str(app), PYTHONPATH=REPO
    )
    res = subprocess.run(
        ["/bin/sh", os.path.join(REPO, "merge_pass.sh")], env=env, cwd=str(root), capture_output=True, text=True, timeout=120
    )
    assert "bad MUX_BACKUP_DAYS" not in res.stdout and "WARNING: backup pruning failed (rc=2)" in res.stdout


def test_the_floor_measures_once_and_pays_the_deficit_with_each_deleted_backups_allocated_size(tmp_path, monkeypatch, capsys):
    """K1: the fake never shows freed space (a late-releasing filesystem). Only as many backups go as the deficit needs, counted
    by st_blocks * 512, oldest first, not every eligible backup."""
    monkeypatch.setenv("MUX_BACKUP_MIN_FREE_PCT", "10")
    for name, blocks in (("a", 1), ("b", 3), ("c", 1), ("d", 1), ("e", 1)):
        (tmp_path / f".{name}.mkv.dubtitlerr-orig").write_bytes(b"x" * (ONE * blocks - 100))
        time.sleep(0.02)
    sizes = {n: os.stat(tmp_path / f".{n}.mkv.dubtitlerr-orig").st_blocks * 512 for n in "abcde"}
    assert sizes["a"] == ONE and sizes["b"] == 3 * ONE
    _fake_free(monkeypatch, short=sizes["a"] + 100)  # a alone is not enough; a + b is
    assert mux.enforce_free_space_floor([str(tmp_path)]) == 2
    assert [(tmp_path / f".{n}.mkv.dubtitlerr-orig").exists() for n in "abcde"] == [False, False, True, True, True]
    assert capsys.readouterr().out.count("pruned backup") == 2


def test_a_filesystem_that_cannot_be_measured_is_reported_once_per_pass_and_nothing_is_deleted(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("MUX_BACKUP_MIN_FREE_PCT", "10")
    files = _backups(tmp_path, ["a", "b"])
    monkeypatch.setattr(mux, "_fs_space", _REAL_FS_SPACE)  # undo the autouse seam stub: exercise the real _fs_space

    def statvfs_raises(path):
        raise OSError("statvfs failed")

    monkeypatch.setattr(mux.os, "statvfs", statvfs_raises)
    assert mux.enforce_free_space_floor([str(tmp_path)], report=True) == 0
    out = capsys.readouterr().out
    assert out.count("free-space floor is off for") == 1 and str(tmp_path) in out
    assert mux.enforce_free_space_floor([str(tmp_path)]) == 0  # the per-backup call stays quiet
    assert "floor is off" not in capsys.readouterr().out
    assert all(f.exists() for f in files)


_REAL_OS_STATVFS = os.statvfs
_REAL_FS_SPACE = mux._fs_space
_REAL_FREE_BYTES = mux._free_bytes


def test_ample_disk_fixture_does_not_patch_os_statvfs():
    assert os.statvfs is _REAL_OS_STATVFS


class _FakeStatVfs:
    def __init__(self, f_bavail, f_bfree, f_blocks, f_frsize):
        self.f_bavail = f_bavail
        self.f_bfree = f_bfree
        self.f_blocks = f_blocks
        self.f_frsize = f_frsize


def _statvfs_raising(path):
    raise OSError("statvfs failed")


def test_fs_space_reads_f_bavail_and_f_blocks_with_the_fragment_size(monkeypatch):
    monkeypatch.setattr(mux, "_fs_space", _REAL_FS_SPACE)
    stat = _FakeStatVfs(f_bavail=5, f_bfree=99, f_blocks=100, f_frsize=1000)
    monkeypatch.setattr(mux.os, "statvfs", lambda path: stat)
    assert mux._fs_space("/nonexistent") == (5 * 1000, 100 * 1000)


def test_fs_space_returns_none_when_statvfs_raises_or_has_no_blocks(monkeypatch):
    monkeypatch.setattr(mux, "_fs_space", _REAL_FS_SPACE)
    monkeypatch.setattr(mux.os, "statvfs", _statvfs_raising)
    assert mux._fs_space("/nonexistent") is None
    monkeypatch.setattr(mux.os, "statvfs", lambda path: _FakeStatVfs(5, 9, 0, 1000))
    assert mux._fs_space("/nonexistent") is None


def test_free_bytes_reads_f_bavail_and_returns_infinity_when_unmeasurable(monkeypatch):
    monkeypatch.setattr(mux, "_free_bytes", _REAL_FREE_BYTES)
    stat = _FakeStatVfs(f_bavail=7, f_bfree=99, f_blocks=100, f_frsize=1000)
    monkeypatch.setattr(mux.os, "statvfs", lambda path: stat)
    assert mux._free_bytes("/nonexistent/file.mkv") == 7 * 1000
    monkeypatch.setattr(mux.os, "statvfs", _statvfs_raising)
    assert mux._free_bytes("/nonexistent/file.mkv") == float("inf")
