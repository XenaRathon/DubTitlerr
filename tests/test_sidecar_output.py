"""OUTPUT_MODE=sidecar (the default): the assembled subtitle stays beside the video and the video is never rewritten.

Layers, bottom up:

* common: the mode and suffix settings, and the stamp's "mode".
* mux.process: delivers (or refuses) one episode.
* merge_pass.sh end to end, with the REAL mux.py and stub repair / signs stages that log their calls.
"""

import hashlib
import json
import os
import stat
import subprocess
import sys

import pytest

import common
import mux

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MERGE_PASS = os.path.join(REPO, "merge_pass.sh")
SRT, ASS, STAMP = ".eng.dubtitles.srt", ".eng.dubtitles.ass", common.STAMP_SUFFIX
VIDEO_BYTES = b"original-video-bytes"


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for key in ("OUTPUT_MODE", "OUTPUT_SUFFIX"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(common, "OUTPUT_ROOT", "")


def _sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def _legacy_stamp(stem, video):
    """A stamp as written before OUTPUT_MODE existed: no "mode" key."""
    common.write_stamp(stem + STAMP, video, mode="mux")
    doc = common.read_stamp(stem + STAMP)
    del doc["mode"]
    with open(stem + STAMP, "w") as f:
        json.dump(doc, f)
    common.clear_pending(stem)
    os.utime(stem + STAMP, (1_700_000_000, 1_700_000_000))  # from an earlier delivery: the subtitle beside it is newer work


def _episode(tmp_path, artifact=SRT, name="ep", ext=".mkv"):
    """A video with one built subtitle artifact beside it, no stamp. Returns (video, stem)."""
    video = tmp_path / (name + ext)
    video.write_bytes(VIDEO_BYTES)
    stem = str(tmp_path / name)
    with open(stem + artifact, "w") as f:
        f.write("1\n00:00:01,000 --> 00:00:02,000\nHello.\n")
    common.write_pending(stem, str(video))
    return str(video), stem


# --- the settings ------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("value, expected", [(None, "sidecar"), ("", "sidecar"), ("mux", "mux"), ("sidecar", "sidecar")])
def test_output_mode_defaults_to_sidecar(monkeypatch, value, expected):
    if value is not None:
        monkeypatch.setenv("OUTPUT_MODE", value)
    assert common.output_mode() == expected


@pytest.mark.parametrize("value", ["Sidecar", "SIDECAR", "sidecars", " mux", "embed", "0", "true"])
def test_an_unknown_output_mode_raises_and_never_falls_back(monkeypatch, value):
    monkeypatch.setenv("OUTPUT_MODE", value)
    with pytest.raises(ValueError, match="OUTPUT_MODE"):
        common.output_mode()


def test_the_default_suffix_lives_in_one_constant(monkeypatch):
    assert common.DEFAULT_OUTPUT_SUFFIX == ".eng.dubtitles"
    assert common.output_suffix() == common.DEFAULT_OUTPUT_SUFFIX
    monkeypatch.setattr(common, "DEFAULT_OUTPUT_SUFFIX", ".dub.en")
    assert common.output_suffix() == ".dub.en"
    assert common.sidecar_target("/x/ep", "/x/ep" + SRT) == "/x/ep.dub.en.srt"


@pytest.mark.parametrize(
    ("src", "target"),
    [(SRT, "/x/ep.eng.dubtitles.srt"), (ASS, "/x/ep.eng.dubtitles.ass")],
)
def test_the_extension_follows_the_artifact(src, target):
    assert common.sidecar_target("/x/ep", "/x/ep" + src) == target


# --- mux.process in sidecar mode ---------------------------------------------------------------------------------------


def test_sidecar_delivery_never_opens_the_video_and_stamps_the_mode(tmp_path, monkeypatch):
    video, stem = _episode(tmp_path)
    before = (_sha(video), os.stat(video).st_mtime_ns, os.stat(video).st_ino)
    monkeypatch.setenv("OUTPUT_SUFFIX", ".en.dubtitles")
    calls = []

    def record(cmd, *a, **k):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="")

    monkeypatch.setattr(mux.subprocess, "run", record)
    assert mux.process(video, apply=True) == "sidecar"

    assert calls == [], f"sidecar delivery must not run mkvmerge or ffprobe: {calls}"
    assert (_sha(video), os.stat(video).st_mtime_ns, os.stat(video).st_ino) == before
    assert os.path.exists(stem + ".en.dubtitles.srt")
    assert not os.path.exists(stem + SRT), "renamed to the suffix, not copied"
    stamp = common.read_stamp(stem + STAMP)
    assert stamp["mode"] == "sidecar" and stamp["muxed"] is True
    assert common.stamp_valid(stamp, video)
    assert common.read_stages(stem)["mux"]["outcome"] == "ok"


def test_an_ass_artifact_is_delivered_as_an_ass(tmp_path, monkeypatch):
    video, stem = _episode(tmp_path, artifact=ASS)
    monkeypatch.setenv("OUTPUT_SUFFIX", ".dub.en")
    assert mux.process(video, apply=True) == "sidecar"
    assert os.path.exists(stem + ".dub.en.ass")


def test_the_default_suffix_delivers_in_place(tmp_path):
    video, stem = _episode(tmp_path)
    assert mux.process(video, apply=True) == "sidecar"
    assert os.path.exists(stem + SRT)
    assert common.read_stamp(stem + STAMP)["mode"] == "sidecar"
    assert mux.process(video, apply=True) == "already-sidecar"


def test_dry_run_changes_nothing(tmp_path, monkeypatch):
    video, stem = _episode(tmp_path)
    monkeypatch.setenv("OUTPUT_SUFFIX", ".dub.en")
    assert mux.process(video, apply=False) == "plan"
    assert os.path.exists(stem + SRT) and not os.path.exists(stem + ".dub.en.srt")
    assert not os.path.exists(stem + STAMP)


def test_a_failed_stamp_write_puts_the_artifact_back(tmp_path, monkeypatch):
    video, stem = _episode(tmp_path)
    monkeypatch.setenv("OUTPUT_SUFFIX", ".dub.en")

    def boom(*a, **k):
        raise OSError("read-only")

    monkeypatch.setattr(mux, "write_stamp", boom)
    assert mux.process(video, apply=True) == "sidecar-write-failed"
    assert os.path.exists(stem + SRT) and not os.path.exists(stem + ".dub.en.srt")
    assert common.read_stages(stem)["mux"]["outcome"] == "unwritable"


def test_mux_main_is_fatal_on_a_bad_mode_before_any_episode(tmp_path, monkeypatch, capsys):
    video, stem = _episode(tmp_path)
    monkeypatch.setenv("OUTPUT_MODE", "Sidecar")
    assert mux.main(["--apply", video]) == 2
    assert "FATAL" in capsys.readouterr().out
    assert not os.path.exists(stem + STAMP)


@pytest.mark.parametrize("bad", ["a b", "x/y", "é", "x" * 65, ".srt;rm", "_en", "en", "-x", "x" * 64, "." + "x" * 64])
def test_mux_main_is_fatal_on_a_bad_suffix(tmp_path, monkeypatch, capsys, bad):
    video, stem = _episode(tmp_path)
    monkeypatch.setenv("OUTPUT_SUFFIX", bad)
    assert mux.main(["--apply", video]) == 2
    assert "OUTPUT_SUFFIX" in capsys.readouterr().out
    assert os.path.exists(stem + SRT) and not os.path.exists(stem + STAMP)


# --- merge_pass.sh end to end ------------------------------------------------------------------------------------------

_STUB = """\
import os, sys
sys.path.insert(0, {repo!r})
import common
common.OUTPUT_ROOT = ""
name = {name!r}
arg = sys.argv[-1]
for suffix in (".dubtitles.conf.json", ".eng.dubtitles.srt", ".mkv", ".mp4"):
    if arg.endswith(suffix):
        stem = arg[: -len(suffix)]
        break
with open(os.environ["CALLLOG"], "a") as f:
    f.write(name + " " + os.path.basename(stem) + "\\n")
common.write_stage(stem, name, "ok")
if name == "signs" and os.environ.get("STUB_SIGNS_BUILDS_ASS") == "1":
    open(stem + ".eng.dubtitles.ass", "w").write("[Script Info]\\n")
    os.remove(stem + ".eng.dubtitles.srt")
"""


def _app(tmp_path):
    app = tmp_path / "app"
    if app.exists():
        return app
    app.mkdir()
    for name, script in (("repair", "repair.py"), ("signs", "dub_signs_merge.py")):
        (app / script).write_text(_STUB.format(repo=REPO, name=name))
    (app / "mux.py").symlink_to(os.path.join(REPO, "mux.py"))  # the REAL mux
    (app / "shell").mkdir()
    (app / "shell" / "lib.sh").write_text(open(os.path.join(REPO, "shell", "lib.sh")).read())
    return app


def _fake_bin(tmp_path, name):
    bindir = tmp_path / "fakebin"
    bindir.mkdir(exist_ok=True)
    p = bindir / name
    p.write_text("#!/bin/sh\nexit 0\n")
    p.chmod(p.stat().st_mode | stat.S_IEXEC | stat.S_IXGRP | stat.S_IXOTH)
    return str(bindir)


def _library(tmp_path, artifact=SRT):
    root = tmp_path / "library"
    show = root / "Show"
    show.mkdir(parents=True)
    video = show / "ep01.mkv"
    video.write_bytes(VIDEO_BYTES)
    (show / ("ep01" + artifact)).write_text("1\n00:00:01,000 --> 00:00:02,000\nHello.\n")
    common.write_pending(str(show / "ep01"), str(video))
    (tmp_path / "calls.log").write_text("")
    return root, str(show / "ep01"), str(video)


def _pass(tmp_path, root, **env_extra):
    app = _app(tmp_path)
    bindir = _fake_bin(tmp_path, "mkvmerge")
    _fake_bin(tmp_path, "ffmpeg")
    env = dict(os.environ)
    env["PATH"] = bindir + os.pathsep + env["PATH"]
    for key in ("OUTPUT_MODE", "OUTPUT_SUFFIX"):
        env.pop(key, None)
    env["MIN_FREE_GB"] = "0"  # no host free-space dependence in these subprocess calls
    env["MUX_BACKUP_MIN_FREE_PCT"] = "0"
    env.update(MERGE_ROOTS=str(root), APP_DIR=str(app), PYTHONPATH=REPO, CALLLOG=str(tmp_path / "calls.log"))
    env.update({k: str(v) for k, v in env_extra.items()})
    res = subprocess.run(["/bin/sh", MERGE_PASS], env=env, cwd=str(root), capture_output=True, text=True, timeout=120)
    return res, (tmp_path / "calls.log").read_text().split("\n")[:-1]


def test_with_no_settings_a_pass_delivers_a_sidecar_beside_an_untouched_video(tmp_path):
    root, stem, video = _library(tmp_path)
    before = (_sha(video), os.stat(video).st_mtime_ns)
    res, calls = _pass(tmp_path, root)
    assert calls == ["repair ep01", "signs ep01"], (calls, res.stdout, res.stderr)
    assert "OUTPUT_MODE unset, using the default: sidecar" in res.stdout
    assert (_sha(video), os.stat(video).st_mtime_ns) == before, "the video must not be touched"
    assert os.path.exists(stem + ".eng.dubtitles.srt")
    stamp = common.read_stamp(stem + STAMP)
    assert stamp["mode"] == "sidecar" and common.stamp_valid(stamp, video)
    assert "MERGE PASS COMPLETE" in res.stdout and "new=1" in res.stdout


def test_an_unknown_output_mode_stops_the_pass_before_any_stage(tmp_path):
    root, stem, video = _library(tmp_path)
    res, calls = _pass(tmp_path, root, OUTPUT_MODE="Sidecar")
    assert res.returncode != 0
    assert "FATAL" in res.stdout and "OUTPUT_MODE" in res.stdout
    assert calls == []
    assert not os.path.exists(stem + STAMP)


@pytest.mark.parametrize(
    "bad", ["a b", "x/y", "é", "x" * 65, ".srt;rm", ".a=b", ".x\ty", "_en", "en", "-x", "x" * 64, "." + "x" * 64]
)
def test_a_bad_output_suffix_stops_the_pass_before_any_stage(tmp_path, bad):
    root, stem, video = _library(tmp_path)
    res, calls = _pass(tmp_path, root, OUTPUT_SUFFIX=bad)
    assert res.returncode != 0
    assert "FATAL" in res.stdout and "OUTPUT_SUFFIX" in res.stdout
    assert calls == []
    assert not os.path.exists(stem + STAMP)


@pytest.mark.parametrize("good", [".dub.en", ".en", "." + "x" * 63, "", ".eng.dubtitles", "._a-b.C9"])
def test_a_valid_output_suffix_is_accepted(tmp_path, good):
    root, stem, video = _library(tmp_path)
    res, calls = _pass(tmp_path, root, OUTPUT_SUFFIX=good)
    assert res.returncode == 0, res.stdout + res.stderr
    assert calls == ["repair ep01", "signs ep01"]
    assert os.path.exists(stem + good + ".srt")


def test_the_pass_delivers_to_the_configured_suffix_and_the_extension_follows_the_artifact(tmp_path):
    root, stem, video = _library(tmp_path)
    res, _ = _pass(tmp_path, root, OUTPUT_SUFFIX=".dub.en")
    assert os.path.exists(stem + ".dub.en.srt") and not os.path.exists(stem + SRT)

    root2 = tmp_path / "second"
    (root2 / "Show").mkdir(parents=True)
    (root2 / "Show" / "ep02.mkv").write_bytes(VIDEO_BYTES)
    (root2 / "Show" / ("ep02" + SRT)).write_text("x")
    common.write_pending(str(root2 / "Show" / "ep02"), str(root2 / "Show" / "ep02.mkv"))
    res, calls = _pass(tmp_path, root2, OUTPUT_SUFFIX=".dub.en", STUB_SIGNS_BUILDS_ASS="1")
    assert os.path.exists(str(root2 / "Show" / "ep02.dub.en.ass")), res.stdout
    assert not os.path.exists(str(root2 / "Show" / "ep02.dub.en.srt"))


# --- switching mode re-delivers -----------------------------------------------------------------------------------------


def test_a_stamp_without_a_mode_reads_as_mux(tmp_path):
    video, stem = _episode(tmp_path)
    _legacy_stamp(stem, video)
    stamp = common.read_stamp(stem + STAMP)
    assert "mode" not in stamp
    assert common.stamp_mode(stamp) == "mux"
    assert common.stamp_mode(None) == "mux"
    assert common.stamp_mode({"mode": ""}) == "mux"


def test_a_stamp_counts_as_done_only_in_the_mode_that_wrote_it(tmp_path, monkeypatch):
    video, stem = _episode(tmp_path)
    common.write_stamp(stem + STAMP, video, mode="sidecar")
    stamp = common.read_stamp(stem + STAMP)
    monkeypatch.setenv("OUTPUT_MODE", "sidecar")
    assert common.stamp_valid(stamp, video) and common.stale_tiers(stamp, video) == set()
    monkeypatch.setenv("OUTPUT_MODE", "mux")
    assert not common.stamp_valid(stamp, video)
    assert common.stale_tiers(stamp, video) == {"text"}, "a mode switch re-derives the text tier, never the decoder"


def test_a_legacy_mux_stamp_is_not_done_in_the_default_sidecar_mode(tmp_path, monkeypatch):
    video, stem = _episode(tmp_path)
    _legacy_stamp(stem, video)
    stamp = common.read_stamp(stem + STAMP)
    assert not common.stamp_valid(stamp, video)  # the default mode is sidecar
    monkeypatch.setenv("OUTPUT_MODE", "mux")
    assert common.stamp_valid(stamp, video)


def test_an_unreadable_mode_never_crashes_a_stamp_reader(tmp_path, monkeypatch, capsys):
    """The stages that deliver are fatal on a bad OUTPUT_MODE; a reader (the web UI, a census) just skips the mode check."""
    video, stem = _episode(tmp_path)
    _legacy_stamp(stem, video)
    monkeypatch.setenv("OUTPUT_MODE", "mux")
    stamp = common.read_stamp(stem + STAMP)
    monkeypatch.setenv("OUTPUT_MODE", "bogus")
    assert common.stamp_valid(stamp, video)
    video, stem = _episode(tmp_path, name="other")
    common.write_stamp(stem + STAMP, video)
    assert "mode" not in common.read_stamp(stem + STAMP), "an unreadable mode is not guessed into a stamp"


def test_mux_redelivers_a_legacy_stamp_in_sidecar_mode_and_a_sidecar_stamp_in_mux_mode(tmp_path, monkeypatch):
    video, stem = _episode(tmp_path)
    _legacy_stamp(stem, video)
    common.write_pending(stem, video)  # the fresh sidecar the mode-switch delivery is about
    assert mux.process(video, apply=True) == "sidecar"
    assert common.stamp_mode(common.read_stamp(stem + STAMP)) == "sidecar"
    assert mux.process(video, apply=True) == "already-sidecar"

    monkeypatch.setenv("OUTPUT_MODE", "mux")
    assert common.stale_tiers(common.read_stamp(stem + STAMP), video) == {"text"}, "mux mode no longer calls it done"
    assert mux.process(video, apply=True) == "awaiting-regeneration", "and the old sidecar is generate's to replace"
    with open(stem + SRT, "w") as f:  # generate's replacement, proven by its pending marker
        f.write("1\n00:00:01,000 --> 00:00:02,000\nRebuilt.\n")
    common.write_pending(stem, video)
    ran = []
    monkeypatch.setattr(mux, "has_room", lambda *a: ran.append("room") or False)
    assert mux.process(video, apply=True) == "skip-no-room"
    assert ran == ["room"]


def _generate():
    """generate.py imports faster_whisper at module scope; the CUDA stack is not in the dev venv."""
    import types

    if "faster_whisper" not in sys.modules:
        fake = types.ModuleType("faster_whisper")
        fake.WhisperModel = object
        sys.modules["faster_whisper"] = fake
    import generate

    return generate


def test_generate_sends_a_mode_switch_to_the_text_tier_when_the_words_are_kept(tmp_path, monkeypatch):
    generate = _generate()
    video, stem = _episode(tmp_path)
    _legacy_stamp(stem, video)  # delivered by mux
    monkeypatch.setenv("OUTPUT_MODE", "mux")
    assert generate._tier_for_file(video) is None, "same mode: nothing to do"

    monkeypatch.setenv("OUTPUT_MODE", "sidecar")
    monkeypatch.setattr(generate, "read_words", lambda *a, **k: {"words": []})
    assert generate._tier_for_file(video) == "text", "words.json is kept: a CPU replay, no GPU"
    monkeypatch.setattr(generate, "read_words", lambda *a, **k: None)
    assert generate._tier_for_file(video) == "transcribe", "no words.json: the decoder has to run once"


# --- a delivered episode is never re-assembled (fork fd2b980) -----------------------------------------------------------


def test_a_second_pass_runs_no_stage_for_a_delivered_episode(tmp_path):
    root, stem, video = _library(tmp_path)
    res, calls = _pass(tmp_path, root)
    assert calls == ["repair ep01", "signs ep01"]
    assert "new=1" in res.stdout

    res2, calls2 = _pass(tmp_path, root)
    assert calls2 == ["repair ep01", "signs ep01"], "the second pass must run no stage:\n" + res2.stdout
    assert "new=0" in res2.stdout and "MERGE PASS COMPLETE" in res2.stdout


def test_a_delivered_ass_is_not_assembled_again_either(tmp_path):
    root, stem, video = _library(tmp_path)
    res, calls = _pass(tmp_path, root, STUB_SIGNS_BUILDS_ASS="1")
    assert os.path.exists(stem + ASS)
    res2, calls2 = _pass(tmp_path, root, STUB_SIGNS_BUILDS_ASS="1")
    assert calls2 == calls


def test_a_stamp_for_the_other_mode_does_not_skip_the_episode(tmp_path):
    root, stem, video = _library(tmp_path)
    _pass(tmp_path, root)  # sidecar
    for p in (stem + SRT, stem + STAMP):
        os.utime(p, (1_700_000_000, 1_700_000_000))
    res, calls = _pass(tmp_path, root, OUTPUT_MODE="mux")
    assert calls == ["repair ep01", "signs ep01"], "not done in mux mode, but not for the merge pass to rebuild either"
    assert "awaiting regeneration" in res.stdout
    with open(stem + SRT, "w") as f:  # generate's text replay writes a fresh srt, proven by its marker
        f.write("1\n00:00:01,000 --> 00:00:02,000\nRebuilt.\n")
    common.write_pending(stem, video)
    res, calls = _pass(tmp_path, root, OUTPUT_MODE="mux")
    assert calls.count("repair ep01") == 2, (calls, res.stdout)


def test_dropping_the_stamp_without_marking_new_work_never_republishes(tmp_path):
    """A removed stamp alone is no proof the sidecar is new work: it is held, never stamped current."""
    root, stem, video = _library(tmp_path)
    _pass(tmp_path, root)
    os.remove(stem + STAMP)
    res, calls = _pass(tmp_path, root)
    assert calls == ["repair ep01", "signs ep01"], "no stage may run on the old sidecar:\n" + res.stdout
    assert "awaiting regeneration" in res.stdout and "stamp" in res.stdout
    res2, calls2 = _pass(tmp_path, root)
    assert calls2 == calls and "awaiting regeneration" in res2.stdout


def test_dropping_the_stamp_after_writing_marked_fresh_work_redelivers_exactly_once(tmp_path):
    """The rework tools write a fresh sidecar and its pending marker before dropping the stamp."""
    root, stem, video = _library(tmp_path)
    _pass(tmp_path, root)
    with open(stem + SRT, "w") as f:
        f.write("1\n00:00:01,000 --> 00:00:02,000\nReworked.\n")
    common.write_pending(stem, video)
    os.remove(stem + STAMP)
    _res, calls = _pass(tmp_path, root)
    assert calls == ["repair ep01", "signs ep01"] * 2
    _res, calls = _pass(tmp_path, root)
    assert calls == ["repair ep01", "signs ep01"] * 2, "and once it is delivered again it stays skipped"


def test_a_check_that_cannot_run_skips_the_stem_instead_of_assembling_blind(tmp_path):
    root, stem, video = _library(tmp_path)
    broken = tmp_path / "broken"
    broken.mkdir()
    (broken / "common.py").write_text("raise ImportError('boom')\n")
    res, calls = _pass(tmp_path, root, PYTHONPATH=f"{broken}")
    assert calls == [], (calls, res.stdout)
    assert "cannot tell whether" in res.stdout


# --- a foreign subtitle at the destination is kept, never overwritten (fork c2ae25f) ----------------------------------


def test_a_foreign_subtitle_at_the_destination_is_moved_to_bak(tmp_path, monkeypatch):
    video, stem = _episode(tmp_path)
    monkeypatch.setenv("OUTPUT_SUFFIX", ".en")
    with open(stem + ".en.srt", "w") as f:
        f.write("downloaded by somebody else\n")
    assert mux.process(video, apply=True) == "sidecar"
    assert open(stem + ".en.srt.bak").read() == "downloaded by somebody else\n"
    assert "Hello." in open(stem + ".en.srt").read()


def test_our_own_earlier_delivery_is_not_backed_up_again(tmp_path, monkeypatch):
    video, stem = _episode(tmp_path)
    monkeypatch.setenv("OUTPUT_SUFFIX", ".en")
    assert mux.process(video, apply=True) == "sidecar"
    # a version bump: the stamp is stale in the text tier but still ours; the next build lands as a fresh artifact
    doc = common.read_stamp(stem + STAMP)
    doc["text_version"] = common.TEXT_VERSION - 1
    with open(stem + STAMP, "w") as f:
        json.dump(doc, f)
    with open(stem + SRT, "w") as f:
        f.write("1\n00:00:01,000 --> 00:00:02,000\nNew text.\n")
    common.write_pending(stem, video)
    assert mux.process(video, apply=True) == "sidecar"
    assert not os.path.exists(stem + ".en.srt.bak")
    assert "New text." in open(stem + ".en.srt").read()


def test_a_second_foreign_file_never_replaces_the_first_one_s_backup(tmp_path, monkeypatch):
    video, stem = _episode(tmp_path)
    monkeypatch.setenv("OUTPUT_SUFFIX", ".en")
    for n, text in enumerate(("first", "second")):
        with open(stem + ".en.srt", "w") as f:
            f.write(text)
        if n:
            os.remove(stem + STAMP)  # a reopened episode: ours is no longer vouched for
            with open(stem + SRT, "w") as f:
                f.write("1\n00:00:01,000 --> 00:00:02,000\nAgain.\n")
            common.write_pending(stem, video)
        assert mux.process(video, apply=True) == "sidecar"
    assert open(stem + ".en.srt.bak").read() == "first", "the first backup is never replaced"
    assert open(stem + ".en.srt.bak.1").read() == "second"


def test_a_foreign_file_that_cannot_be_kept_blocks_the_delivery(tmp_path, monkeypatch):
    video, stem = _episode(tmp_path)
    monkeypatch.setenv("OUTPUT_SUFFIX", ".en")
    with open(stem + ".en.srt", "w") as f:
        f.write("theirs")
    real = os.rename

    def refuse_bak(a, b, *rest):
        if str(b).endswith(".bak"):
            raise OSError("read-only")
        return real(a, b, *rest)

    monkeypatch.setattr(mux.os, "rename", refuse_bak)
    assert mux.process(video, apply=True) == "sidecar-write-failed"
    assert open(stem + ".en.srt").read() == "theirs", "never overwritten"
    assert os.path.exists(stem + SRT) and not os.path.exists(stem + STAMP)


# --- a replaced video and a version bump leave the old sidecar awaiting regeneration (items 6 and 7) -------------------------


def _delivered(tmp_path, monkeypatch=None, artifact=SRT):
    """An episode delivered as a sidecar, with the subtitle and the stamp dated in the past."""
    video, stem = _episode(tmp_path, artifact=artifact)
    assert mux.process(video, apply=True) == "sidecar"
    old = 1_700_000_000
    for p in (stem + artifact, stem + STAMP):
        os.utime(p, (old, old))
    return video, stem


def _replace_video(video):
    with open(video, "wb") as f:
        f.write(VIDEO_BYTES + b"-a-better-release")


def test_a_replaced_video_never_gets_the_old_sidecar_assembled_against_it(tmp_path):
    video, stem = _delivered(tmp_path)
    before = open(stem + STAMP).read()
    _replace_video(video)
    assert common.delivery_state(stem) == "awaiting-regeneration"
    assert mux.process(video, apply=True) == "awaiting-regeneration"
    assert open(stem + STAMP).read() == before, "the stamp must not be rewritten for a video it never described"
    assert os.path.exists(stem + SRT) and not os.path.exists(stem + SRT + ".stale")


def test_a_replaced_video_runs_no_stage_in_the_merge_pass(tmp_path):
    root, stem, video = _library(tmp_path)
    _pass(tmp_path, root)
    old = 1_700_000_000
    for p in (stem + SRT, stem + STAMP):
        os.utime(p, (old, old))
    _replace_video(video)
    res, calls = _pass(tmp_path, root)
    assert calls == ["repair ep01", "signs ep01"], "no new stage may run:\n" + res.stdout
    assert "awaiting regeneration" in res.stdout and "new=0" in res.stdout


def test_a_subtitle_regenerated_after_the_replacement_is_delivered(tmp_path):
    video, stem = _delivered(tmp_path)
    _replace_video(video)
    with open(stem + SRT, "w") as f:  # generate's replacement, proven by its pending marker
        f.write("1\n00:00:01,000 --> 00:00:02,000\nFresh.\n")
    common.write_pending(stem, video)
    assert common.delivery_state(stem) == "work"
    assert mux.process(video, apply=True) == "sidecar"
    assert common.stamp_valid(common.read_stamp(stem + STAMP), video)


def test_an_episode_built_under_an_older_text_version_is_never_stamped_current(tmp_path):
    """The stamp-version trap: old output under a stale stamp, re-stamped with today's TEXT_VERSION, makes the version bump a
    silent no-op (fork 0ac5f0b, PR #65)."""
    video, stem = _delivered(tmp_path)
    doc = common.read_stamp(stem + STAMP)
    doc["text_version"] = doc["version"] = common.TEXT_VERSION - 1
    with open(stem + STAMP, "w") as f:
        json.dump(doc, f)
    os.utime(stem + STAMP, (1_700_000_000, 1_700_000_000))
    assert common.stale_tiers(common.read_stamp(stem + STAMP), video) == {"text"}
    assert mux.process(video, apply=True) == "awaiting-regeneration"
    assert common.read_stamp(stem + STAMP)["text_version"] == common.TEXT_VERSION - 1
    assert common.stale_tiers(common.read_stamp(stem + STAMP), video) == {"text"}


def test_the_ass_is_the_artifact_that_decides(tmp_path):
    """mux prefers the .ass: a fresh .srt beside an old .ass is still last version's output until the .ass is replaced."""
    video, stem = _delivered(tmp_path, artifact=ASS)
    _replace_video(video)
    with open(stem + SRT, "w") as f:
        f.write("new")
    assert common.delivery_state(stem) == "awaiting-regeneration"


def test_generate_parks_a_leftover_sidecar_of_a_replaced_video_and_transcribes_it(tmp_path, monkeypatch):
    generate = _generate()
    video, stem = _delivered(tmp_path)
    _replace_video(video)
    monkeypatch.setattr(generate, "eng_audio_index", lambda v: None)
    assert generate.process(video) == "no-eng-dub"  # got past the already-srt guard, which is the point
    assert os.path.exists(stem + SRT + ".stale") and not os.path.exists(stem + SRT)


def test_generate_text_replay_parks_the_old_ass_so_the_new_srt_can_be_delivered(tmp_path, monkeypatch):
    generate = _generate()
    video, stem = _delivered(tmp_path, artifact=ASS)
    doc = common.read_stamp(stem + STAMP)
    doc["text_version"] = doc["version"] = common.TEXT_VERSION - 1
    with open(stem + STAMP, "w") as f:
        json.dump(doc, f)
    os.utime(stem + STAMP, (1_700_000_000, 1_700_000_000))
    monkeypatch.setattr(generate, "read_words", lambda *a, **k: {"words": [], "segments": [], "audio_duration": 1.0})
    monkeypatch.setattr(generate, "decoder_identity", lambda: None)

    def fake_text_stages(stem_, *a, **k):
        with open(stem_ + SRT, "w") as f:
            f.write("1\n00:00:01,000 --> 00:00:02,000\nRebuilt.\n")
        return "ok"

    monkeypatch.setattr(generate, "text_stages", fake_text_stages)
    assert generate.process_text(video) == "ok"
    assert os.path.exists(stem + ASS + ".stale") and not os.path.exists(stem + ASS)
    assert common.delivery_state(stem) == "work", "a fresh .srt and no .ass: deliverable, not deadlocked"


# --- round 2: the text-build marker closes the stamp-version trap for a never-stamped build (fork 0ac5f0b) ------------------

BUILD = ".dubtitles.text-build"


def _marker(stem, version):
    with open(stem + BUILD, "w") as f:
        json.dump({"text_version": version}, f)


def test_the_text_stage_writes_the_marker_beside_the_conf(tmp_path, monkeypatch):
    import qc

    generate = _generate()
    monkeypatch.setattr(generate.os, "chown", lambda *a, **k: None)
    stem = str(tmp_path / "ep")
    words = [
        {"text": w, "start": i * 0.5, "end": i * 0.5 + 0.4, "prob": 0.95, "seg": 0}
        for i, w in enumerate("Hello there my friend how are you today".split())
    ]
    segs = [{"start": 0, "end": 4.0, "text": "Hello there", "avg_logprob": -0.2, "no_speech_prob": 0.01}]
    assert generate.text_stages(stem, words, segs, 5.0, qc.Recorder(), stem + ".dubtitles.fail") == "ok"
    assert json.load(open(stem + BUILD))["text_version"] == common.TEXT_VERSION
    assert os.path.exists(stem + ".dubtitles.conf.json")


def test_a_stamp_records_the_version_that_built_the_cards_not_the_current_one(tmp_path):
    video, stem = _episode(tmp_path)
    _marker(stem, common.TEXT_VERSION - 1)
    common.write_stamp(stem + STAMP, video, mode="sidecar")
    doc = common.read_stamp(stem + STAMP)
    assert doc["text_version"] == doc["version"] == common.TEXT_VERSION - 1
    assert common.stale_tiers(doc, video) == {"text"}, "the bump's re-derive is not swallowed"


def test_a_current_build_stamps_current_and_no_marker_keeps_the_old_behaviour(tmp_path):
    video, stem = _episode(tmp_path)
    _marker(stem, common.TEXT_VERSION)
    common.write_stamp(stem + STAMP, video, mode="sidecar")
    assert common.stale_tiers(common.read_stamp(stem + STAMP), video) == set()
    os.remove(stem + BUILD)
    common.write_stamp(stem + STAMP, video, mode="sidecar")
    assert common.read_stamp(stem + STAMP)["text_version"] == common.TEXT_VERSION


@pytest.mark.parametrize(
    "bad", ['{"text_version": "x"}', "not json", "[]", '{"text_version": 0}', '{"text_version": 999}', '{"text_version": true}']
)
def test_an_unreadable_marker_never_blocks_a_delivery(tmp_path, bad):
    video, stem = _episode(tmp_path)
    open(stem + BUILD, "w").write(bad)
    common.write_stamp(stem + STAMP, video, mode="sidecar")
    assert common.read_stamp(stem + STAMP)["text_version"] == common.TEXT_VERSION


def test_an_unstamped_episode_built_before_the_bump_is_not_stamped_current(tmp_path):
    """Built under the old TEXT_VERSION, never stamped, delivered after the bump: a case the merge-pass refusal cannot see."""
    video, stem = _episode(tmp_path)
    _marker(stem, common.TEXT_VERSION - 1)
    assert common.delivery_state(stem) == "work", "no stamp yet, so the refusal does not apply"
    assert mux.process(video, apply=True) == "sidecar"
    stamp = common.read_stamp(stem + STAMP)
    assert stamp["text_version"] == common.TEXT_VERSION - 1
    assert not common.stamp_valid(stamp, video)
    # and generate is sent to rebuild it, since what was delivered predates the stamp
    assert common.delivery_state(stem) == "awaiting-regeneration"


# --- round 2: gen_loop.sh is fatal on a bad OUTPUT_MODE before any work ---------------------------------------------------


def _gen_loop(tmp_path, **env_extra):
    app = tmp_path / "genapp"
    (app / "shell").mkdir(parents=True)
    (app / "shell" / "lib.sh").write_text(open(os.path.join(REPO, "shell", "lib.sh")).read())
    cfg = tmp_path / "cfg"
    cfg.mkdir()
    (cfg / "anime_order.txt").write_text("")
    env = {k: v for k, v in os.environ.items() if k not in ("OUTPUT_MODE", "STOP_FLAG")}
    env.update(APP_DIR=str(app), CONFIG_DIR=str(cfg), ANIME_ROOT=str(tmp_path / "anime"), PYTHONPATH=REPO)
    env.update({k: str(v) for k, v in env_extra.items()})
    return subprocess.run(
        ["/bin/sh", os.path.join(REPO, "gen_loop.sh")], env=env, cwd=str(tmp_path), capture_output=True, text=True, timeout=60
    )


@pytest.mark.parametrize("bad", ["Sidecar", "embed", "mux ", "0"])
def test_gen_loop_is_fatal_on_a_bad_output_mode_before_any_work(tmp_path, bad):
    res = _gen_loop(tmp_path, OUTPUT_MODE=bad)
    assert res.returncode == 1, res.stdout + res.stderr
    assert "FATAL" in res.stdout and "OUTPUT_MODE" in res.stdout
    assert "####" not in res.stdout, "no MINE/GENERATE step may have started:\n" + res.stdout


def test_gen_loop_accepts_both_modes_and_the_default(tmp_path):
    src = open(os.path.join(REPO, "gen_loop.sh")).read()
    fn = src[src.index("check_output_mode() {") : src.index("\n}\n", src.index("check_output_mode() {")) + 3]
    for value in (None, "", "sidecar", "mux"):
        env = {k: v for k, v in os.environ.items() if k != "OUTPUT_MODE"}
        if value is not None:
            env["OUTPUT_MODE"] = value
        res = subprocess.run(["sh", "-c", fn + "\ncheck_output_mode; echo ok"], env=env, capture_output=True, text=True)
        assert res.stdout.strip() == "ok", (value, res.stdout)


# --- round 3: a delivered sidecar under a custom OUTPUT_SUFFIX is parked, replaced and removed like the default one ----------

OLD = 1_700_000_000


def _delivered_at(tmp_path, monkeypatch, suffix=".en", artifact=ASS):
    monkeypatch.setenv("OUTPUT_SUFFIX", suffix)
    video, stem = _episode(tmp_path, artifact=artifact)
    os.utime(stem + artifact, (OLD, OLD))  # before delivery: the stamp records the file's mtime, and the rename keeps it
    assert mux.process(video, apply=True) == "sidecar"
    os.utime(stem + STAMP, (OLD, OLD))
    return video, stem


def _fresh_srt(stem, text="Fresh."):
    with open(stem + SRT, "w") as f:
        f.write(f"1\n00:00:01,000 --> 00:00:02,000\n{text}\n")
    video = common.find_video(stem)
    if video is not None:
        common.write_pending(stem, video)


def test_the_stamp_records_which_file_it_delivered(tmp_path, monkeypatch):
    video, stem = _delivered_at(tmp_path, monkeypatch)
    assert common.read_stamp(stem + STAMP)["sidecar"] == "ep.en.ass"
    assert common.delivered_sidecar_paths(stem, common.read_stamp(stem + STAMP)) == [stem + ".en.ass"]


def test_a_replaced_video_parks_the_custom_suffix_sidecar_and_the_new_build_leaves_one_sidecar(tmp_path, monkeypatch):
    """The reviewer's reproduction (R1): OUTPUT_SUFFIX=.en, deliver .ass, replace the video, the new build has no signs."""
    generate = _generate()
    video, stem = _delivered_at(tmp_path, monkeypatch)
    _replace_video(video)
    monkeypatch.setattr(generate, "eng_audio_index", lambda v: None)
    assert generate.process(video) == "no-eng-dub"  # parks, then stops where it would transcribe
    assert os.path.exists(stem + ".en.ass.stale") and not os.path.exists(stem + ".en.ass"), "old video's subtitle is gone"
    _fresh_srt(stem)
    assert common.delivery_state(stem) == "work"
    assert mux.process(video, apply=True) == "sidecar"
    assert os.path.exists(stem + ".en.srt")
    assert not os.path.exists(stem + ".en.ass"), "never both an .ass and an .srt delivered"
    assert not os.path.exists(stem + ".en.srt.bak") and not os.path.exists(stem + ".en.ass.bak")
    assert common.read_stamp(stem + STAMP)["sidecar"] == "ep.en.srt"


def test_drop_parked_clears_the_parked_custom_suffix_file(tmp_path, monkeypatch):
    generate = _generate()
    video, stem = _delivered_at(tmp_path, monkeypatch)
    _replace_video(video)
    generate.park_stale_sidecars(stem)
    assert os.path.exists(stem + ".en.ass.stale")
    generate.drop_parked_sidecars(stem)
    assert not os.path.exists(stem + ".en.ass.stale")


def test_an_extension_change_at_redelivery_removes_the_old_one_even_when_nothing_parked_it(tmp_path, monkeypatch):
    """Same video, a rebuild turns the .ass into an .srt (v12's no-signs rule): the old .en.ass must not stay."""
    video, stem = _delivered_at(tmp_path, monkeypatch)
    doc = common.read_stamp(stem + STAMP)
    doc["text_version"] = doc["version"] = common.TEXT_VERSION - 1
    with open(stem + STAMP, "w") as f:
        json.dump(doc, f)
    os.utime(stem + STAMP, (OLD, OLD))
    _fresh_srt(stem)
    assert mux.process(video, apply=True) == "sidecar"
    assert os.path.exists(stem + ".en.srt") and not os.path.exists(stem + ".en.ass")


def test_a_changed_output_suffix_does_not_strand_the_previous_delivery(tmp_path, monkeypatch):
    video, stem = _delivered_at(tmp_path, monkeypatch, suffix=".en", artifact=SRT)
    doc = common.read_stamp(stem + STAMP)
    doc["text_version"] = doc["version"] = common.TEXT_VERSION - 1
    with open(stem + STAMP, "w") as f:
        json.dump(doc, f)
    os.utime(stem + STAMP, (OLD, OLD))
    _fresh_srt(stem)
    monkeypatch.setenv("OUTPUT_SUFFIX", ".eng")
    assert mux.process(video, apply=True) == "sidecar"
    assert os.path.exists(stem + ".eng.srt") and not os.path.exists(stem + ".en.srt")


def test_somebody_elses_file_at_the_current_suffix_is_never_taken_for_ours(tmp_path, monkeypatch):
    """Only the recorded name is ours: a Bazarr .srt next to our .ass survives the re-delivery."""
    video, stem = _delivered_at(tmp_path, monkeypatch)
    with open(stem + ".en.srt", "w") as f:
        f.write("downloaded by somebody else\n")
    doc = common.read_stamp(stem + STAMP)
    doc["text_version"] = doc["version"] = common.TEXT_VERSION - 1
    with open(stem + STAMP, "w") as f:
        json.dump(doc, f)
    os.utime(stem + STAMP, (OLD, OLD))
    _fresh_srt(stem)
    assert mux.process(video, apply=True) == "sidecar"
    assert not os.path.exists(stem + ".en.ass")
    assert os.path.exists(stem + ".en.srt.bak"), "the foreign file was kept, as .bak"
    assert open(stem + ".en.srt.bak").read() == "downloaded by somebody else\n"


def test_our_own_sidecar_for_a_replaced_video_is_not_treated_as_foreign(tmp_path, monkeypatch):
    """R3: even if nothing parked it, the recorded file is ours and is replaced in place, not moved to .bak."""
    video, stem = _delivered_at(tmp_path, monkeypatch, artifact=SRT)
    _replace_video(video)
    _fresh_srt(stem)
    assert mux.process(video, apply=True) == "sidecar"
    assert not os.path.exists(stem + ".en.srt.bak")


# --- round 5 (S2, S3): a rewritten file at our recorded name is foreign; a .bak is never replaced ---------------------------


def _bazarr_rewrites(stem, name="ep.en.srt", text="downloaded by Bazarr\n"):
    p = os.path.join(os.path.dirname(stem), name)
    with open(p, "w") as f:
        f.write(text)
    os.utime(p, (OLD + 500, OLD + 500))  # a different mtime than the one we delivered
    return p


def _stale(stem):
    doc = common.read_stamp(stem + STAMP)
    doc["text_version"] = doc["version"] = common.TEXT_VERSION - 1
    with open(stem + STAMP, "w") as f:
        json.dump(doc, f)
    os.utime(stem + STAMP, (OLD, OLD))


def test_the_stamp_records_the_size_and_mtime_of_what_it_delivered(tmp_path, monkeypatch):
    video, stem = _delivered_at(tmp_path, monkeypatch, artifact=SRT)
    doc = common.read_stamp(stem + STAMP)
    st = os.stat(stem + ".en.srt")
    assert (doc["sidecar_size"], doc["sidecar_mtime"]) == (st.st_size, st.st_mtime)
    assert common.delivered_sidecar_paths(stem, doc) == [stem + ".en.srt"]
    _bazarr_rewrites(stem)
    assert common.delivered_sidecar_paths(stem, doc) == [], "no longer the file we delivered"


def test_a_redelivery_never_overwrites_a_file_bazarr_wrote_at_our_name(tmp_path, monkeypatch):
    """The critic's probe: deliver, Bazarr writes the same name, the next re-delivery must not take it."""
    video, stem = _delivered_at(tmp_path, monkeypatch, artifact=SRT)
    _bazarr_rewrites(stem)
    _stale(stem)
    _fresh_srt(stem, "OURS v2")
    assert mux.process(video, apply=True) == "sidecar"
    assert "OURS v2" in open(stem + ".en.srt").read()
    assert open(stem + ".en.srt.bak").read() == "downloaded by Bazarr\n"


def test_a_changed_suffix_does_not_delete_a_file_bazarr_wrote_at_our_old_name(tmp_path, monkeypatch):
    video, stem = _delivered_at(tmp_path, monkeypatch, artifact=SRT)
    _bazarr_rewrites(stem)
    _stale(stem)
    _fresh_srt(stem)
    monkeypatch.setenv("OUTPUT_SUFFIX", ".eng")
    assert mux.process(video, apply=True) == "sidecar"
    assert open(stem + ".en.srt").read() == "downloaded by Bazarr\n"
    assert os.path.exists(stem + ".eng.srt")


def test_a_mux_does_not_delete_a_file_bazarr_wrote_at_our_old_name(tmp_path, monkeypatch):
    video, stem = _delivered_at(tmp_path, monkeypatch, artifact=SRT)
    _bazarr_rewrites(stem)
    mux._remove_old_deliveries(stem, common.read_stamp(stem + STAMP))
    assert open(stem + ".en.srt").read() == "downloaded by Bazarr\n"


def test_a_stamp_without_a_recorded_size_does_not_vouch_for_the_file(tmp_path, monkeypatch):
    video, stem = _delivered_at(tmp_path, monkeypatch, artifact=SRT)
    doc = common.read_stamp(stem + STAMP)
    del doc["sidecar_size"], doc["sidecar_mtime"]
    assert common.delivered_sidecar_paths(stem, doc) == []


def test_backups_never_replace_each_other(tmp_path, monkeypatch):
    video, stem = _episode(tmp_path)
    monkeypatch.setenv("OUTPUT_SUFFIX", ".en")
    for n in range(3):
        with open(stem + ".en.srt", "w") as f:
            f.write(f"theirs {n}")
        if n:
            os.remove(stem + STAMP)
            _fresh_srt(stem, f"again {n}")
        assert mux.process(video, apply=True) == "sidecar"
    assert [open(stem + f".en.srt.bak{x}").read() for x in ("", ".1", ".2")] == ["theirs 0", "theirs 1", "theirs 2"]
