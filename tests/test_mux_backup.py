"""OUTPUT_MODE=mux keeps the original bytes: a hardlink <dir>/.<basename>.dubtitlerr-orig made right before the replace.

Link fails -> copy if there is room, else the mux is refused (stage "refused", detail "backup-failed") with the original
untouched. Each merge pass prunes backups older than 14 days. Sidecar mode never makes one.
"""

import errno
import os
import stat
import subprocess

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
    return str(video), stem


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
    ctime = os.stat(old).st_ctime
    # the age of a hardlinked backup is its ctime (link() sets it); its mtime is the original video's, years ago
    os.utime(old, (1, 1))
    os.utime(new, (1, 1))
    assert mux.BACKUP_KEEP_DAYS == 14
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
    os.utime(p, (1, 1))  # an original video from 1970: must not make a fresh backup look 14 days old
    assert mux.prune_backups([str(tmp_path)]) == 0 and p.exists()


def test_prune_ignores_a_missing_root_and_never_follows_it_out(tmp_path):
    assert mux.prune_backups([str(tmp_path / "missing")]) == 0


def test_main_prune_backups_flag(tmp_path, monkeypatch, capsys):
    p = tmp_path / ".a.mkv.dubtitlerr-orig"
    p.write_bytes(b"x")
    monkeypatch.setattr(mux.time, "time", lambda: os.stat(p).st_ctime + 15 * 86400)
    assert mux.main(["--prune-backups", str(tmp_path)]) == 0
    assert not p.exists()


# --- end to end through merge_pass.sh ------------------------------------------------------------------------------------


def _merge_pass(tmp_path, days_later):
    """One real merge_pass.sh run over a library holding one backup. ``days_later`` fakes the clock the python stages see (a
    sitecustomize on PYTHONPATH, test-only: ctime cannot be set, and production gets no knob for it)."""
    root = tmp_path / "library"
    show = root / "Show"
    show.mkdir(parents=True)
    backup = show / ".gone.mkv.dubtitlerr-orig"
    backup.write_bytes(b"x")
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
    )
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
    (tmp_path / "ep.dubtitles.mux-recovery").write_text("{}")
    assert mux.prune_backups([str(tmp_path)], now=os.stat(backup).st_ctime + 30 * 86400) == 0
    assert backup.exists() and "recovery marker" in capsys.readouterr().out
    os.remove(tmp_path / "ep.dubtitles.mux-recovery")
    assert mux.prune_backups([str(tmp_path)], now=os.stat(backup).st_ctime + 30 * 86400) == 1
