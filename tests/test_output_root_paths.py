"""A separate OUTPUT_ROOT tree (issue #107): readers and writers must agree on both roots.

The media tree stays MEDIA_ROOT (videos, stamps, delivered sidecars); built sidecars and the pipeline's
JSON artifacts live under OUTPUT_ROOT through common.out_path/out_for. A file found under OUTPUT_ROOT
maps back to its media stem before any video or stamp lookup.
"""

import json
import os
import stat
import subprocess
import sys
import types

import pytest

import common
import decisions
import glossary
import mux
import review_apply

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRT, ASS, CONF, STAMP = ".eng.dubtitles.srt", ".eng.dubtitles.ass", ".dubtitles.conf.json", common.STAMP_SUFFIX


@pytest.fixture
def tree(tmp_path, monkeypatch):
    media, out = tmp_path / "media", tmp_path / "out"
    season = media / "Show" / "Season 1"
    season.mkdir(parents=True)
    monkeypatch.setattr(common, "MEDIA_ROOT", str(media))
    monkeypatch.setattr(common, "OUTPUT_ROOT", str(out))
    for key in ("OUTPUT_MODE", "OUTPUT_SUFFIX"):
        monkeypatch.delenv(key, raising=False)
    video = season / "ep01.mkv"
    video.write_bytes(b"video-bytes")
    return types.SimpleNamespace(tmp=tmp_path, media=media, out=out, season=season, video=str(video), stem=str(season / "ep01"))


def _write(path, text="1\n00:00:01,000 --> 00:00:02,000\nHello.\n"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)
    return path


def _out(tree, name):
    return str(tree.out / "Show" / "Season 1" / name)


def _generate():
    if "faster_whisper" not in sys.modules:
        fake = types.ModuleType("faster_whisper")
        fake.WhisperModel = object
        sys.modules["faster_whisper"] = fake
    import generate

    return generate


# --- common helpers: root swapping refuses partial-name matches and maps both ways --------------------------------


def test_out_and_media_path_swap_only_a_real_root_prefix(tree):
    assert common.out_path(tree.stem + SRT) == _out(tree, "ep01" + SRT)
    assert common.media_path(_out(tree, "ep01" + SRT)) == tree.stem + SRT
    near = str(tree.media) + "2/Show/ep01"
    assert common.out_path(near + SRT) == near + SRT, "a sibling whose name starts with MEDIA_ROOT is not redirected"
    assert common.media_path(tree.stem + SRT) == tree.stem + SRT


def test_read_text_build_version_falls_back_to_a_pre_output_root_marker(tree):
    _write(tree.stem + common.TEXT_BUILD_SUFFIX, json.dumps({"text_version": common.TEXT_VERSION}))
    assert common.read_text_build_version(tree.stem) == common.TEXT_VERSION


# --- common.delivery_state / mux.process: a leftover build is held, never delivered -------------------------------


def test_delivery_state_holds_a_leftover_built_srt_under_separate_output_root(tree):
    _write(_out(tree, "ep01" + SRT))
    assert common.delivery_state(tree.stem) == "awaiting-regeneration"
    assert mux.process(tree.video, apply=True) == "awaiting-regeneration"
    assert os.path.exists(_out(tree, "ep01" + SRT)), "leftover build is not deleted"
    assert not os.path.exists(tree.stem + SRT), "leftover build is not delivered beside the video"
    assert not os.path.exists(tree.stem + STAMP)


def test_delivery_state_holds_a_leftover_build_after_a_version_bump(tree):
    """A failed delete after a stamped mux leaves a built srt under OUTPUT_ROOT; the bump makes the stamp stale."""
    _write(_out(tree, "ep01" + SRT))
    common.write_stamp(tree.stem + STAMP, tree.video, mode="mux")
    doc = common.read_stamp(tree.stem + STAMP)
    doc["text_version"] = doc["version"] = common.TEXT_VERSION - 1
    with open(tree.stem + STAMP, "w") as f:
        json.dump(doc, f)
    assert common.delivery_state(tree.stem) == "awaiting-regeneration"
    assert mux.process(tree.video, apply=True) == "awaiting-regeneration"
    assert os.path.exists(_out(tree, "ep01" + SRT))
    assert not os.path.exists(tree.stem + SRT)
    assert common.read_stamp(tree.stem + STAMP)["text_version"] == common.TEXT_VERSION - 1


@pytest.mark.parametrize("artifact", [SRT, ASS])
def test_leftover_ass_and_custom_output_suffix_are_held_not_delivered(tree, monkeypatch, artifact):
    monkeypatch.setenv("OUTPUT_SUFFIX", ".dub.en")
    _write(_out(tree, "ep01" + artifact))
    assert common.delivery_state(tree.stem) == "awaiting-regeneration"
    assert mux.process(tree.video, apply=True) == "awaiting-regeneration"
    assert os.path.exists(_out(tree, "ep01" + artifact))
    assert not os.path.exists(tree.stem + ".dub.en.srt")
    assert not os.path.exists(tree.stem + ".dub.en.ass")
    assert not os.path.exists(tree.stem + ".dub.en.srt.bak")


def test_a_delivered_custom_suffix_sidecar_after_a_version_bump_is_held_not_no_sub(tree, monkeypatch):
    monkeypatch.setenv("OUTPUT_SUFFIX", ".dub.en")
    _write(tree.stem + ".dub.en.srt")
    common.write_stamp(tree.stem + STAMP, tree.video, mode="sidecar", sidecar="ep01.dub.en.srt")
    doc = common.read_stamp(tree.stem + STAMP)
    doc["text_version"] = doc["version"] = common.TEXT_VERSION - 1
    with open(tree.stem + STAMP, "w") as f:
        json.dump(doc, f)
    assert common.delivery_state(tree.stem) == "awaiting-regeneration"
    assert mux.process(tree.video, apply=True) == "awaiting-regeneration"
    assert os.path.exists(tree.stem + ".dub.en.srt")
    assert not os.path.exists(tree.stem + ".dub.en.srt.bak")


# --- mux cross-device copy keeps owner and mode -------------------------------------------------------------------


def test_sidecar_cross_device_copy_keeps_owner_and_mode(tree, monkeypatch):
    src = _write(_out(tree, "ep01" + SRT))
    os.chmod(src, 0o640)
    common.write_pending(tree.stem, tree.video)
    dest = tree.stem + SRT
    real_replace = os.replace
    chowns = []

    def replace(a, b):
        if os.path.abspath(a) == os.path.abspath(src) and os.path.abspath(b) == os.path.abspath(dest):
            raise OSError(18, "Invalid cross-device link")
        return real_replace(a, b)

    def chown(path, uid, gid):
        chowns.append((path, uid, gid))

    monkeypatch.setattr(mux.os, "replace", replace)
    monkeypatch.setattr(mux.os, "chown", chown)
    assert mux.process(tree.video, apply=True) == "sidecar"
    src_stat = os.stat(src) if os.path.exists(src) else None
    assert src_stat is None, "source is removed after the copy"
    assert stat.S_IMODE(os.stat(dest).st_mode) == 0o640
    tmp_calls = [(p, u, g) for p, u, g in chowns if p.endswith(".tmp")]
    assert tmp_calls, "the temp copy is chowned to the source owner"
    assert tmp_calls[-1][1:] == (os.stat(dest).st_uid, os.stat(dest).st_gid)


# --- generate / mine_glossary: ownership matters, not just the current OUTPUT_SUFFIX -------------------------------


def test_generate_does_not_deadlock_on_a_pre_280_custom_suffix_sidecar_stamp(tree, monkeypatch):
    """C4a: a stale pre-#280 sidecar stamp records the name but no size/mtime; it cannot vouch the file for parking,
    but it must not make _preflight_video report already-ass forever."""
    generate = _generate()
    monkeypatch.setenv("OUTPUT_SUFFIX", ".dub.en")
    _write(tree.stem + ".dub.en.ass")
    common.write_stamp(tree.stem + STAMP, tree.video, mode="sidecar", sidecar="ep01.dub.en.ass")
    doc = common.read_stamp(tree.stem + STAMP)
    del doc["sidecar_size"], doc["sidecar_mtime"]
    doc["text_version"] = doc["version"] = common.TEXT_VERSION - 1
    with open(tree.stem + STAMP, "w") as f:
        json.dump(doc, f)
    monkeypatch.setattr(generate, "eng_audio_index", lambda v: None)
    assert generate.process(tree.video) == "no-eng-dub", "must get past the already-ass guard"
    assert os.path.exists(tree.stem + ".dub.en.ass"), "the unvouched file is not silently deleted"


@pytest.mark.parametrize("suffix, name", [("", "ep01.srt"), (".en", "ep01.en.srt")])
def test_generate_does_not_skip_a_bazarr_subtitle_at_a_player_suffix(tree, monkeypatch, suffix, name):
    """C4b: a hand-made/Bazarr file matching OUTPUT_SUFFIX is not our build or a stamped delivery."""
    generate = _generate()
    monkeypatch.setenv("OUTPUT_SUFFIX", suffix)
    _write(str(tree.season / name))
    monkeypatch.setattr(generate, "eng_audio_index", lambda v: None)
    assert generate.process(tree.video) == "no-eng-dub"
    assert common.delivery_state(tree.stem) == "work"


@pytest.mark.parametrize("suffix, name", [("", "ep01.srt"), (".en", "ep01.en.srt")])
def test_mine_glossary_does_not_skip_a_bazarr_subtitle_at_a_player_suffix(tree, monkeypatch, suffix, name):
    import mine_glossary

    monkeypatch.setenv("OUTPUT_SUFFIX", suffix)
    _write(str(tree.season / name))
    seen = []
    monkeypatch.setattr(mine_glossary, "eng_sub_text", lambda v: seen.append(v) or "")
    mine_glossary._mine(str(tree.media / "Show"), "Show", str(tree.tmp / "Show.json"))
    assert seen == [tree.video]


def test_mine_glossary_skips_our_delivered_custom_suffix_sidecar_recorded_in_the_stamp(tree, monkeypatch):
    import mine_glossary

    monkeypatch.setenv("OUTPUT_SUFFIX", ".dub.en")
    _write(tree.stem + ".dub.en.srt")
    common.write_stamp(tree.stem + STAMP, tree.video, mode="sidecar", sidecar="ep01.dub.en.srt")
    monkeypatch.setattr(mine_glossary, "eng_sub_text", lambda v: (_ for _ in ()).throw(AssertionError("must not mine")))
    mine_glossary._mine(str(tree.media / "Show"), "Show", str(tree.tmp / "Show.json"))


# --- glossary_acquire: harvest reads the OUTPUT_ROOT mirror --------------------------------------------------------


def test_glossary_acquire_harvests_conf_and_srt_under_output_root(tree):
    from glossary_acquire import harvest, harvest_candidates

    _write(
        _out(tree, "ep01.dubtitles.conf.json"),
        json.dumps([{"start": 0, "end": 1, "text": "I saw Shirahoshi today."}]),
    )
    _write(
        _out(tree, "ep02" + SRT),
        "1\n00:00:01,000 --> 00:00:02,000\nShirahoshi ran away.\n\n",
    )
    counts, _mid, n = harvest(str(tree.media / "Show" / "Season 1"))
    assert n == 2 and counts.get("Shirahoshi") == 2
    _cands, _mid, scope = harvest_candidates(str(tree.media / "Show" / "Season 1"))
    assert all(s.startswith(str(tree.media)) for s in scope), "found stems map back to MEDIA_ROOT"


def test_glossary_acquire_prefers_conf_from_output_root_over_its_srt(tree):
    from glossary_acquire import harvest

    _write(_out(tree, "ep01.dubtitles.conf.json"), json.dumps([{"start": 0, "end": 1, "text": "Caesar laughed."}]))
    _write(_out(tree, "ep01" + SRT), "1\n00:00:01,000 --> 00:00:02,000\nMonet laughed.\n\n")
    counts, _mid, n = harvest(str(tree.media / "Show" / "Season 1"))
    assert n == 1 and counts.get("Caesar") == 1 and "Monet" not in counts


# --- repair: conf and srt under OUTPUT_ROOT are read and rewritten there -----------------------------------------


def test_repair_reads_conf_and_srt_from_output_root_and_writes_there(tree, monkeypatch):
    import repair

    conf_path = _write(
        _out(tree, "ep01" + CONF),
        json.dumps([{"start": 0.0, "end": 1.0, "text": "garbled line", "avg_logprob": -0.6, "no_speech_prob": 0.1}]),
    )
    _write(_out(tree, "ep01" + SRT), "")
    monkeypatch.setattr(repair, "glossary_for", lambda video: glossary.load_dict({"names": [], "hard_fixes": {}}))
    monkeypatch.setattr(repair, "dialogue_intervals", lambda video: [(0.0, 1.0, "the official sub")])
    monkeypatch.setattr(repair, "llm", lambda prompt, model=None: "a fixed line")
    assert repair.process(tree.stem + CONF) == "repaired"
    assert "a fixed line" in open(conf_path.replace(CONF, SRT)).read()
    assert os.path.exists(_out(tree, "ep01.dubtitles.repair.csv"))
    assert not os.path.exists(tree.stem + SRT), "no raw sidecar written beside the video"


def test_repair_still_reads_a_pre_output_root_conf_and_srt_beside_the_video(tree, monkeypatch):
    import repair

    _write(
        tree.stem + CONF,
        json.dumps([{"start": 0.0, "end": 1.0, "text": "garbled line", "avg_logprob": -0.6, "no_speech_prob": 0.1}]),
    )
    _write(tree.stem + SRT, "")
    monkeypatch.setattr(repair, "glossary_for", lambda video: glossary.load_dict({"names": [], "hard_fixes": {}}))
    monkeypatch.setattr(repair, "dialogue_intervals", lambda video: [(0.0, 1.0, "the official sub")])
    monkeypatch.setattr(repair, "llm", lambda prompt, model=None: "a fixed line")
    assert repair.process(tree.stem + CONF) == "repaired"
    assert "a fixed line" in open(_out(tree, "ep01" + SRT)).read()
    assert open(tree.stem + SRT).read() == "", "the old raw file is not overwritten or deleted"


# --- dub_signs_merge: finds the .srt under OUTPUT_ROOT and walks both trees ---------------------------------------


def test_dub_signs_merge_process_one_uses_the_output_root_srt(tree, monkeypatch):
    import dub_signs_merge as dsm

    built = _write(_out(tree, "ep01" + SRT))
    seen = []
    monkeypatch.setattr(dsm, "build", lambda video, srt, part: seen.append(srt) or ("no-signs", 0, 0))
    assert dsm.process_one(tree.stem + SRT) == "no-signs"
    assert seen == [built]
    assert common.read_stages(tree.stem)["signs"]["outcome"] == "ok"


def test_dub_signs_merge_main_walks_the_output_root(tree, monkeypatch):
    import dub_signs_merge as dsm

    _write(_out(tree, "ep01" + SRT))
    seen = []
    monkeypatch.setattr(dsm, "ROOTS", [str(tree.media / "Show")])
    monkeypatch.setattr(dsm, "process_one", lambda srt: seen.append(srt) or "no-signs")
    monkeypatch.setattr(sys, "argv", ["dub_signs_merge.py"])
    dsm.main()
    assert len(seen) == 1 and os.path.basename(seen[0]) == "ep01" + SRT


# --- recreate_srt / reapply_glossary / reopen_for_signs / recover / timing_compare -------------------------------


def test_recreate_srt_reads_conf_from_output_root_and_writes_there(tree):
    import recreate_srt

    _write(_out(tree, "ep01" + CONF), json.dumps([{"start": 0.0, "end": 2.0, "text": "Short."}]))
    out = recreate_srt.recreate(tree.stem + CONF)
    assert out == _out(tree, "ep01" + SRT) and os.path.exists(out)
    assert not os.path.exists(tree.stem + SRT)


def test_recreate_srt_reads_a_legacy_raw_conf_and_writes_to_output_root(tree):
    import recreate_srt

    _write(tree.stem + CONF, json.dumps([{"start": 0.0, "end": 2.0, "text": "Short."}]))
    out = recreate_srt.recreate(tree.stem + CONF)
    assert out == _out(tree, "ep01" + SRT) and os.path.exists(out)


def test_recreate_srt_prefers_the_output_root_conf_over_a_stale_legacy_raw_one(tree):
    """C2: both confs kept; the mirrored one is the record of truth, not the legacy file beside the video."""
    import recreate_srt

    _write(tree.stem + CONF, json.dumps([{"start": 0.0, "end": 2.0, "text": "STALE LEGACY"}]))
    _write(_out(tree, "ep01" + CONF), json.dumps([{"start": 0.0, "end": 2.0, "text": "FRESH OUTPUT"}]))
    out = recreate_srt.recreate(tree.stem + CONF)
    assert out == _out(tree, "ep01" + SRT)
    body = open(out).read()
    assert "FRESH OUTPUT" in body and "STALE LEGACY" not in body
    assert open(tree.stem + CONF).read().find("STALE LEGACY") >= 0, "legacy conf is left in place"


def test_reapply_glossary_finds_and_rewrites_conf_under_output_root(tree, monkeypatch):
    from tools import reapply_glossary as rg

    gdir = tree.tmp / "glossaries"
    gdir.mkdir()
    _write(str(gdir / "Show.json"), json.dumps({"show": "Show", "names": ["Haki"], "hard_fixes": {"hockey": "Haki"}}))
    monkeypatch.setattr(rg, "GLOSSARY_DIR", str(gdir))
    _write(_out(tree, "ep01" + CONF), json.dumps([{"text": "He used hockey", "start": 0.0, "end": 1.0}]))
    common.write_stamp(tree.stem + STAMP, tree.video, mode="mux")
    assert rg.find_confs(str(tree.media / "Show")) == [tree.stem + CONF]
    res = rg.process(tree.stem + CONF, apply=True, samples=[])
    assert res["changed"] == 1 and res["stamp_dropped"] is True
    assert json.load(open(_out(tree, "ep01" + CONF)))[0]["text"] == "He used Haki"
    assert os.path.exists(_out(tree, "ep01" + SRT))
    assert not os.path.exists(tree.stem + SRT)


def test_reopen_for_signs_finds_conf_under_output_root_and_removes_the_output_ass(tree, monkeypatch):
    from tools import reopen_for_signs as rfs

    _write(_out(tree, "ep01" + CONF), json.dumps([{"start": 0.0, "end": 2.0, "text": "I saw Spandam"}]))
    _write(_out(tree, "ep01" + ASS), "[Events]\n")
    common.write_stamp(tree.stem + STAMP, tree.video, mode="mux")
    assert rfs.find_confs(str(tree.media / "Show")) == [tree.stem + CONF]
    assert rfs.process(tree.stem + CONF, apply=True)["stale_ass"] is True
    assert not os.path.exists(_out(tree, "ep01" + ASS))
    assert os.path.exists(_out(tree, "ep01" + SRT))
    assert not os.path.exists(tree.stem + STAMP)


def test_recover_dub_srt_main_writes_through_out_for(tree, monkeypatch):
    from tools import recover_dub_srt as rds

    seen = []
    monkeypatch.setattr(rds, "recover", lambda video, out: seen.append(out) or "recovered")
    monkeypatch.setattr(sys, "argv", ["recover_dub_srt.py", "--apply", tree.video])
    rds.main()
    assert seen == [_out(tree, "ep01" + SRT)]


def test_timing_compare_reads_conf_from_output_root(tree, monkeypatch):
    from tools import timing_compare as tc

    seen = []
    monkeypatch.setattr(tc, "load_conf", lambda path: seen.append(path) or ("no-conf", []))
    assert tc.process_episode(tree.video, {"en"}, 0.5)["status"] == "no-conf"
    assert seen == [_out(tree, "ep01" + CONF)]


# --- review_apply: Apply on a delivered episode under separate OUTPUT_ROOT -----------------------------------------


def test_apply_on_a_delivered_episode_leaves_one_current_subtitle_and_no_own_bak(tree, monkeypatch):
    _write(_out(tree, "ep01" + SRT), "1\n00:00:01,000 --> 00:00:02,000\nI saw spondum\n\n")
    _write(_out(tree, "ep01" + CONF), json.dumps([{"start": 0.0, "end": 2.0, "text": "I saw spondum"}]))
    common.write_pending(tree.stem, tree.video)
    assert mux.process(tree.video, apply=True) == "sidecar"
    assert os.path.exists(tree.stem + SRT) and common.read_stamp(tree.stem + STAMP)["mode"] == "sidecar"

    store = decisions.record({}, "I saw spondum", "I saw Spandam", "correct", text="I saw Spandam")
    res = review_apply.apply_episode(tree.stem, store, apply=True, root=str(tree.media))
    assert res["changed"] == 1 and res["stamp_dropped"] is True
    assert not os.path.exists(tree.stem + SRT), "our own delivered sidecar is removed before the stamp drop"
    assert not os.path.exists(tree.stem + SRT + ".bak")
    assert os.path.exists(_out(tree, "ep01" + SRT)), "the rebuilt srt is under OUTPUT_ROOT, marked fresh"
    assert not os.path.exists(tree.stem + STAMP)

    assert mux.process(tree.video, apply=True) == "sidecar"
    assert "I saw Spandam" in open(tree.stem + SRT).read()
    assert not os.path.exists(tree.stem + SRT + ".bak")
    assert not [f for f in os.listdir(tree.season) if "dubtitles" in f and f.endswith(".bak")]


def test_apply_keeps_a_bazarr_rewrite_as_bak_and_a_handmade_subtitle_byte_identical(tree, monkeypatch):
    _write(_out(tree, "ep01" + SRT), "1\n00:00:01,000 --> 00:00:02,000\nI saw spondum\n\n")
    _write(_out(tree, "ep01" + CONF), json.dumps([{"start": 0.0, "end": 2.0, "text": "I saw spondum"}]))
    common.write_pending(tree.stem, tree.video)
    assert mux.process(tree.video, apply=True) == "sidecar"
    bazarr = tree.stem + SRT
    with open(bazarr, "w") as f:
        f.write("downloaded by Bazarr\n")
    os.utime(bazarr, (1_700_000_500, 1_700_000_500))
    handmade = _write(tree.stem + ".eng.hand.srt", "hand made\n")

    store = decisions.record({}, "I saw spondum", "I saw Spandam", "correct", text="I saw Spandam")
    assert review_apply.apply_episode(tree.stem, store, apply=True, root=str(tree.media))["changed"] == 1
    assert open(handmade).read() == "hand made\n", "a hand-made subtitle is never touched"
    assert open(bazarr).read() == "downloaded by Bazarr\n", "Bazarr's file is not silently removed by Apply"

    assert mux.process(tree.video, apply=True) == "sidecar"
    assert open(tree.stem + SRT + ".bak").read() == "downloaded by Bazarr\n"
    assert "I saw Spandam" in open(tree.stem + SRT).read()
    assert open(handmade).read() == "hand made\n"


# --- merge_pass.sh end to end with a separate OUTPUT_ROOT tree ----------------------------------------------------


_STUB = """\
import os, sys
sys.path.insert(0, {repo!r})
import common
name = {name!r}
arg = sys.argv[-1]
for suffix in (".dubtitles.conf.json", ".eng.dubtitles.srt", ".mkv", ".mp4"):
    if arg.endswith(suffix):
        stem = arg[: -len(suffix)]
        break
with open(os.environ["CALLLOG"], "a") as f:
    f.write(name + " " + arg + "\\n")
common.write_stage(stem, name, "ok")
"""


def _merge_app(tmp_path):
    app = tmp_path / "app"
    app.mkdir()
    for name, script in (("repair", "repair.py"), ("signs", "dub_signs_merge.py")):
        (app / script).write_text(_STUB.format(repo=REPO, name=name))
    (app / "mux.py").symlink_to(os.path.join(REPO, "mux.py"))
    (app / "shell").mkdir()
    (app / "shell" / "lib.sh").write_text(open(os.path.join(REPO, "shell", "lib.sh")).read())
    bindir = tmp_path / "fakebin"
    bindir.mkdir()
    for tool in ("mkvmerge", "ffmpeg"):
        p = bindir / tool
        p.write_text("#!/bin/sh\nexit 0\n")
        p.chmod(p.stat().st_mode | stat.S_IEXEC)
    return app, bindir


def _merge_pass(tree, app, bindir, calls):
    cfg = tree.tmp / "cfg"
    cfg.mkdir(exist_ok=True)
    calls.write_text("")
    env = {k: v for k, v in os.environ.items() if k not in ("OUTPUT_MODE", "OUTPUT_SUFFIX")}
    env.update(
        PATH=str(bindir) + os.pathsep + env["PATH"],
        MERGE_ROOTS=str(tree.media),
        MEDIA_ROOT=str(tree.media),
        OUTPUT_ROOT=str(tree.out),
        APP_DIR=str(app),
        CONFIG_DIR=str(cfg),
        PYTHONPATH=REPO,
        CALLLOG=str(calls),
        MIN_FREE_GB="0",
        MUX_BACKUP_MIN_FREE_PCT="0",
    )
    res = subprocess.run(
        ["/bin/sh", os.path.join(REPO, "merge_pass.sh")],
        env=env,
        cwd=str(tree.media),
        capture_output=True,
        text=True,
        timeout=120,
    )
    return res, calls.read_text().splitlines()


def test_merge_pass_end_to_end_with_separate_output_root(tree):
    app, bindir = _merge_app(tree.tmp)
    calls = tree.tmp / "calls.log"
    _write(_out(tree, "ep01" + SRT))
    common.write_pending(tree.stem, tree.video)

    res, logged = _merge_pass(tree, app, bindir, calls)
    assert res.returncode == 0, res.stdout + res.stderr
    assert "MERGE PASS COMPLETE" in res.stdout and "new=1" in res.stdout, res.stdout
    assert logged == [
        f"repair {tree.stem}.dubtitles.conf.json",
        f"signs {tree.stem}.eng.dubtitles.srt",
    ], (logged, res.stdout)
    assert os.path.exists(tree.stem + SRT), "delivered beside the video"
    assert not os.path.exists(_out(tree, "ep01" + SRT)), "built artifact moved out of OUTPUT_ROOT"
    assert common.stamp_valid(common.read_stamp(tree.stem + STAMP), tree.video)

    res2, logged2 = _merge_pass(tree, app, bindir, calls)
    assert res2.returncode == 0 and logged2 == [], (logged2, res2.stdout)
    assert "new=0" in res2.stdout


def test_merge_pass_holds_a_leftover_build_under_separate_output_root(tree):
    app, bindir = _merge_app(tree.tmp)
    calls = tree.tmp / "calls.log"
    _write(_out(tree, "ep01" + SRT))  # no pending marker: last version's leftover

    res, logged = _merge_pass(tree, app, bindir, calls)
    assert res.returncode == 0, res.stdout + res.stderr
    assert logged == [], (logged, res.stdout)
    assert "awaiting regeneration" in res.stdout
    assert os.path.exists(_out(tree, "ep01" + SRT))
    assert not os.path.exists(tree.stem + SRT)


# --- gen_loop.sh: crash-resume progress counts the OUTPUT_ROOT build ----------------------------------------------


_GEN_STUB = """\
import os, sys
sys.path.insert(0, {repo!r})
import common
root = sys.argv[sys.argv.index("--root") + 1]
show = os.path.basename(root)
stem = os.path.join(root, "Show", "ep01")
common.out_for(stem + ".eng.dubtitles.srt")
open(common.out_for(stem + ".eng.dubtitles.srt"), "w").write("1\\n00:00:01,000 --> 00:00:02,000\\nHi.\\n")
open(os.environ["STOP_FLAG"], "w").close()
sys.exit(1)
"""


_REQ_STUB = """\
import sys
if sys.argv[1:2] == ["window-open"]:
    print("open")
sys.exit(0)
"""


def test_gen_loop_crash_resume_sees_progress_written_under_output_root(tree):
    app = tree.tmp / "genapp"
    (app / "shell").mkdir(parents=True)
    (app / "shell" / "lib.sh").write_text(open(os.path.join(REPO, "shell", "lib.sh")).read())
    (app / "generate.py").write_text(_GEN_STUB.format(repo=REPO))
    (app / "review_requests.py").write_text(_REQ_STUB)
    (app / "mine_glossary.py").write_text("import sys; sys.exit(0)\n")
    cfg = tree.tmp / "cfg"
    (cfg / "requests").mkdir(parents=True)
    (cfg / "glossaries").mkdir()
    (cfg / "anime_order.txt").write_text("Show\n")
    stop = cfg / "stop"
    anime = tree.tmp / "anime"
    (anime / "Show").mkdir(parents=True)
    env = {k: v for k, v in os.environ.items() if k not in ("OUTPUT_MODE", "OUTPUT_SUFFIX", "WATCH_QUEUE_WINDOW_DAYS")}
    env.update(
        APP_DIR=str(app),
        CONFIG_DIR=str(cfg),
        REQUESTS_DIR=str(cfg / "requests"),
        GLOSS_DIR=str(cfg / "glossaries"),
        ANIME_ROOT=str(anime),
        MEDIA_ROOT=str(anime),
        OUTPUT_ROOT=str(tree.out),
        ANIME_ORDER=str(cfg / "anime_order.txt"),
        STOP_FLAG=str(stop),
        HEARTBEAT_PATH=str(cfg / "heartbeat.json"),
        PYTHONPATH=REPO,
        ACQUIRE="0",
        RESCAN_INTERVAL="1",
    )
    res = subprocess.run(
        ["/bin/sh", os.path.join(REPO, "gen_loop.sh")],
        env=env,
        cwd=str(tree.tmp),
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert res.returncode == 0, res.stdout + res.stderr
    assert "GENERATE stalled" not in res.stdout, res.stdout
    assert "GENERATE crashed on Show (rc=1)" in res.stdout, res.stdout


# --- review_status / review_apply pickup / repair main walk -------------------------------------------------------


def test_review_status_holds_a_leftover_build_under_separate_output_root(tree):
    import review_status

    _write(_out(tree, "ep01" + SRT))
    info = review_status._inspect_episode(tree.stem, None, {})
    assert info["stage"] == "stale"
    assert "generate rebuilds" in info["last_outcome"]


def test_review_apply_pickup_walks_the_output_root(tree):
    _write(_out(tree, "ep01" + SRT))
    out = review_apply.queue_waiting(str(tree.media), apply=False)
    assert out["waiting"] == 1
    assert out["would_queue"] == ["Show/Season 1/ep01"]


def test_repair_main_walks_the_output_root_and_maps_the_stem_to_media(tree, monkeypatch):
    import repair

    _write(_out(tree, "ep01" + CONF), json.dumps([{"start": 0.0, "end": 1.0, "text": "x"}]))
    seen = []
    monkeypatch.setattr(repair, "ROOTS", [str(tree.media / "Show")])
    monkeypatch.setattr(repair, "process", lambda cp: seen.append(cp) or "skip")
    monkeypatch.setattr(sys, "argv", ["repair.py"])
    repair.main()
    assert seen == [tree.stem + CONF]


# --- review findings: stamp-drop order, legacy raw assemble, waiting_state/merge_pass agreement -------------------


def _delivered_with_conf(tree, cards, srt_text="1\n00:00:01,000 --> 00:00:02,000\nI saw spondum\n\n"):
    _write(_out(tree, "ep01" + SRT), srt_text)
    _write(_out(tree, "ep01" + CONF), json.dumps(cards))
    common.write_pending(tree.stem, tree.video)
    assert mux.process(tree.video, apply=True) == "sidecar"
    return tree.stem + SRT


def test_apply_stamp_removal_failure_keeps_the_delivered_sidecar(tree, monkeypatch):
    """C1: a failed os.remove(stamp) must not leave a valid stamp with the delivered sidecar already deleted."""
    delivered = _delivered_with_conf(tree, [{"start": 0.0, "end": 2.0, "text": "I saw spondum"}])
    store = decisions.record({}, "I saw spondum", "I saw Spandam", "correct", text="I saw Spandam")
    stamp = tree.stem + STAMP
    real_remove = os.remove

    def fail_stamp(path, *a, **k):
        if os.path.abspath(path) == os.path.abspath(stamp):
            raise OSError("read-only")
        return real_remove(path, *a, **k)

    monkeypatch.setattr(review_apply.os, "remove", fail_stamp)
    with pytest.raises(OSError):
        review_apply.apply_episode(tree.stem, store, apply=True, root=str(tree.media))
    assert os.path.exists(delivered), "delivered sidecar survives the failed stamp removal"
    assert os.path.exists(stamp)
    assert os.path.exists(common.out_path(tree.stem + common.PENDING_SUFFIX))


def test_reapply_glossary_stamp_removal_failure_keeps_the_delivered_sidecar(tree, monkeypatch):
    from tools import reapply_glossary as rg

    gdir = tree.tmp / "glossaries"
    gdir.mkdir()
    _write(str(gdir / "Show.json"), json.dumps({"show": "Show", "names": ["Haki"], "hard_fixes": {"hockey": "Haki"}}))
    monkeypatch.setattr(rg, "GLOSSARY_DIR", str(gdir))
    delivered = _delivered_with_conf(tree, [{"text": "He used hockey", "start": 0.0, "end": 1.0}])
    stamp = tree.stem + STAMP
    real_remove = os.remove

    def fail_stamp(path, *a, **k):
        if os.path.abspath(path) == os.path.abspath(stamp):
            raise OSError("read-only")
        return real_remove(path, *a, **k)

    monkeypatch.setattr(rg.os, "remove", fail_stamp)
    with pytest.raises(OSError):
        rg.process(tree.stem + CONF, apply=True, samples=[])
    assert os.path.exists(delivered)
    assert os.path.exists(stamp)
    assert os.path.exists(common.out_path(tree.stem + common.PENDING_SUFFIX))


def test_reopen_for_signs_stamp_removal_failure_keeps_the_delivered_sidecar(tree, monkeypatch):
    from tools import reopen_for_signs as rfs

    delivered = _delivered_with_conf(tree, [{"start": 0.0, "end": 2.0, "text": "I saw Spandam"}])
    stamp = tree.stem + STAMP
    real_remove = os.remove

    def fail_stamp(path, *a, **k):
        if os.path.abspath(path) == os.path.abspath(stamp):
            raise OSError("read-only")
        return real_remove(path, *a, **k)

    monkeypatch.setattr(rfs.os, "remove", fail_stamp)
    with pytest.raises(OSError):
        rfs.process(tree.stem + CONF, apply=True)
    assert os.path.exists(delivered)
    assert os.path.exists(stamp)
    assert os.path.exists(common.out_path(tree.stem + common.PENDING_SUFFIX))


def test_waiting_state_ignores_a_legacy_raw_ass_when_the_output_srt_is_older_than_the_video(tree):
    """C5: waiting_state must agree with merge_pass's writer-path .ass check, so video-newer still refuses."""
    srt = _write(_out(tree, "ep01" + SRT))
    _write(tree.stem + ASS)
    os.utime(srt, (1_700_000_000, 1_700_000_000))
    assert review_apply.waiting_state(tree.stem, str(tree.media)) == "video-newer"
    out = review_apply.queue_waiting(str(tree.media), apply=False)
    assert out["waiting"] == 0
    assert out["stale"] == [{"stem": "Show/Season 1/ep01", "reason": "video-newer"}]


def test_merge_pass_assembles_a_legacy_raw_srt_with_a_fresh_pending_marker(tree):
    """C3: a pre-OUTPUT_ROOT raw .srt with a fresh pending marker must go through repair and signs before delivery."""
    app, bindir = _merge_app(tree.tmp)
    calls = tree.tmp / "calls.log"
    _write(tree.stem + SRT)
    common.write_pending(tree.stem, tree.video)
    os.replace(common.out_path(tree.stem + common.PENDING_SUFFIX), tree.stem + common.PENDING_SUFFIX)
    res, logged = _merge_pass(tree, app, bindir, calls)
    assert res.returncode == 0, res.stdout + res.stderr
    assert logged == [
        f"repair {tree.stem}.dubtitles.conf.json",
        f"signs {tree.stem}.eng.dubtitles.srt",
    ], (logged, res.stdout)
    assert os.path.exists(tree.stem + STAMP)


def test_review_server_lists_episodes_when_output_root_has_trailing_slash(tree, monkeypatch):
    """#379: a trailing slash on OUTPUT_ROOT must map mirrored stems back with the separator intact."""
    import review_server
    import unresolved

    _write(_out(tree, "ep01" + CONF), json.dumps([{"start": 0.0, "end": 2.0, "text": "I saw spondum"}]))
    unresolved.record(
        tree.stem,
        "repair_applied",
        "accepted",
        original_text="I saw spondum",
        proposed_text="I saw Spandam",
    )
    monkeypatch.setattr(review_server, "ROOTS", [str(tree.media)])
    monkeypatch.setattr(review_server, "_STEMS_CACHE", None)

    plain_stems = review_server.known_stems()
    plain_index = review_server.handle_index()
    assert plain_stems == [tree.stem]
    assert [ep["stem"] for ep in plain_index["episodes"]] == [tree.stem]

    monkeypatch.setattr(common, "OUTPUT_ROOT", str(tree.out) + os.sep)
    monkeypatch.setattr(review_server, "_STEMS_CACHE", None)

    trailing_stems = review_server.known_stems()
    trailing_index = review_server.handle_index()
    assert trailing_stems == plain_stems
    assert [ep["stem"] for ep in trailing_index["episodes"]] == [tree.stem]
