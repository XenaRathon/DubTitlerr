"""Unit tests for mux.py pure helpers (D1). mkvmerge/ffprobe calls are integration."""

import errno
import json
import os
import shutil
import time

import pytest

import common
import mux


def sub(lang="", name=""):
    return {"type": "subtitles", "properties": {"language": lang, "track_name": name}}


# --- T1: scaffold / constants ------------------------------------------------


def aud(tid, lang, default=False):
    return {"id": tid, "type": "audio", "properties": {"language": lang, "default_track": default}}


def subt(tid, lang, name=""):
    return {"id": tid, "type": "subtitles", "properties": {"language": lang, "track_name": name}}


GB = 1 << 30


def test_constants_and_defaults():
    assert mux.STAMP_SUFFIX == ".dubtitles.done"
    assert mux.MIN_FREE_GB >= 0
    assert mux.SIGNS_RE.search("Signs & Songs")


# --- T2: stamp helpers -------------------------------------------------------


def test_stamp_round_trip_and_validity(tmp_path):
    v = tmp_path / "ep.mkv"
    v.write_bytes(b"x" * 100)
    sp = str(tmp_path / ("ep" + mux.STAMP_SUFFIX))
    mux.write_stamp(sp, str(v))
    s = mux.read_stamp(sp)
    assert s["muxed"] is True and s["size"] == 100
    assert mux.stamp_valid(s, str(v))


def test_stamp_invalid_when_file_replaced(tmp_path):
    v = tmp_path / "ep.mkv"
    v.write_bytes(b"x" * 100)
    sp = str(tmp_path / ("ep" + mux.STAMP_SUFFIX))
    mux.write_stamp(sp, str(v))
    v.write_bytes(b"y" * 250)  # replaced download -> size differs
    assert not mux.stamp_valid(mux.read_stamp(sp), str(v))


def test_stamp_missing_is_invalid():
    assert mux.read_stamp("/nope/none.done") is None
    assert not mux.stamp_valid(None, "/nope")


# --- T3: has_room ------------------------------------------------------------


def test_has_room_boundary():
    assert mux.has_room(10 * GB, 1 * GB)  # 10 > 1.1 + 5
    assert not mux.has_room(2 * GB, 1 * GB)  # 2 < 6.1


# --- T4: keep_sub ------------------------------------------------------------


def test_keep_sub_language():
    assert mux.keep_sub(subt(0, "eng"), mux.KEEP_LANGS)
    assert mux.keep_sub(subt(0, "jpn"), {"jpn"})
    assert not mux.keep_sub(subt(0, "fre"), mux.KEEP_LANGS)


def test_keep_sub_keeps_mul_and_signs_songs():
    assert mux.keep_sub(subt(0, "mul"), mux.KEEP_LANGS)
    assert mux.keep_sub(subt(0, "fre", "Signs & Songs"), mux.KEEP_LANGS)  # survives despite fre
    assert mux.keep_sub(subt(0, "", "Karaoke"), set())


# --- T5: build_cmd flags -----------------------------------------------------


def test_build_cmd_audio_and_sub_flags():
    info = {"tracks": [aud(0, "jpn", default=True), aud(1, "eng"), aud(2, "fre"), subt(3, "eng"), subt(4, "fre", "Signs")]}
    cmd, dropped = mux.build_cmd(info, "ep.mkv", "ep.ass", "out.mkv")
    assert "1:yes" in cmd  # eng audio default
    assert "0:no" in cmd  # jpn audio kept, not default
    assert any("audio:fre" in d for d in dropped)  # foreign dub dropped
    si = cmd.index("-s") + 1
    assert "4" in cmd[si].split(",")  # the fre 'Signs' sub kept (signs/songs survive)
    assert "0:yes" in cmd  # new Dubtitles track default


# --- C16: verify() duration check is the truncation canary --------------------


def _ok_info():
    return {
        "tracks": [
            {"id": 0, "type": "video", "properties": {}},
            aud(1, "eng"),
            subt(2, "eng", mux.TRACK_NAME),
        ]
    }


def test_verify_duration_mismatch_catches_truncated_output(monkeypatch):
    monkeypatch.setattr(mux, "identify", lambda p: _ok_info())
    monkeypatch.setattr(mux, "duration", lambda p: 100.0 if p == "orig.mkv" else 10.0)  # truncated out
    assert mux.verify("orig.mkv", "out.mkv") == "duration-mismatch"


def test_verify_ok_when_duration_within_tolerance(monkeypatch):
    monkeypatch.setattr(mux, "identify", lambda p: _ok_info())
    monkeypatch.setattr(mux, "duration", lambda p: 100.0)
    assert mux.verify("orig.mkv", "out.mkv") == "ok"


# --- D2: font-attachment audit -------------------------------------------------


def _font(name="Arial.ttf", ctype="application/x-truetype-font"):
    return {"content_type": ctype, "file_name": name}


def _info_with_fonts(fonts=None):
    d = _ok_info()
    if fonts is not None:
        d["attachments"] = fonts
    return d


def test_verify_font_count_mismatch_is_non_ok(monkeypatch):
    infos = {
        "orig.mkv": _info_with_fonts([_font(), _font(name="Comic.ttf")]),
        "out.mkv": _info_with_fonts([_font()]),  # one font dropped by the remux
    }
    monkeypatch.setattr(mux, "identify", lambda p: infos[p])
    monkeypatch.setattr(mux, "duration", lambda p: 100.0)
    assert mux.verify("orig.mkv", "out.mkv") == "font-count-mismatch"


def test_verify_ok_when_font_counts_equal_nonzero(monkeypatch):
    infos = {
        "orig.mkv": _info_with_fonts([_font(), _font(name="Comic.ttf")]),
        "out.mkv": _info_with_fonts([_font(), _font(name="Comic.ttf")]),
    }
    monkeypatch.setattr(mux, "identify", lambda p: infos[p])
    monkeypatch.setattr(mux, "duration", lambda p: 100.0)
    assert mux.verify("orig.mkv", "out.mkv") == "ok"


def test_verify_ok_when_no_fonts_either_side(monkeypatch):
    # "attachments" key absent entirely on both sides -- .get(..., []) must treat
    # this as 0 == 0, not KeyError, and still return "ok".
    infos = {
        "orig.mkv": _info_with_fonts(None),
        "out.mkv": _info_with_fonts(None),
    }
    monkeypatch.setattr(mux, "identify", lambda p: infos[p])
    monkeypatch.setattr(mux, "duration", lambda p: 100.0)
    assert mux.verify("orig.mkv", "out.mkv") == "ok"


def test_verify_warns_on_generic_font_mime_but_still_ok(monkeypatch, capsys):
    infos = {
        "orig.mkv": _info_with_fonts([_font(name="Weird.ttf", ctype="application/octet-stream")]),
        "out.mkv": _info_with_fonts([_font(name="Weird.ttf", ctype="application/octet-stream")]),
    }
    monkeypatch.setattr(mux, "identify", lambda p: infos[p])
    monkeypatch.setattr(mux, "duration", lambda p: 100.0)
    assert mux.verify("orig.mkv", "out.mkv") == "ok"  # generic MIME warns, doesn't fail
    assert "Weird.ttf" in capsys.readouterr().out


# --- T6: sub_source selection ------------------------------------------------


def test_sub_source_prefers_ass_then_srt(tmp_path):
    stem = str(tmp_path / "ep")
    assert mux.sub_source(stem) is None
    (tmp_path / "ep.eng.dubtitles.srt").write_text("x")
    assert mux.sub_source(stem).endswith(".srt")
    (tmp_path / "ep.eng.dubtitles.ass").write_text("x")
    assert mux.sub_source(stem).endswith(".ass")  # .ass (signs) preferred over .srt


# --- strip-at-mux: an old "Dubtitles" track is replaced, never duplicated ------


def test_keep_sub_drops_our_own_old_dubtitles_track():
    """The name check must win over language/mul/signs -- our track is language=eng, so
    every other rule would keep it and the remux would end up with two Dubtitles tracks."""
    assert not mux.keep_sub(subt(0, "eng", mux.TRACK_NAME), mux.KEEP_LANGS)
    assert not mux.keep_sub(subt(0, "mul", mux.TRACK_NAME), mux.KEEP_LANGS)
    assert not mux.keep_sub(subt(0, "fre", mux.TRACK_NAME), mux.KEEP_LANGS)


def test_keep_sub_tolerates_null_properties():
    """mkvmerge can emit a track with no properties block; the new name check must not
    raise on it. ("" is in KEEP_LANGS by default, so an untagged sub is still kept.)"""
    assert mux.keep_sub({"type": "subtitles", "properties": None}, mux.KEEP_LANGS)
    assert not mux.keep_sub({"type": "subtitles", "properties": None}, {"eng"})


def test_build_cmd_drops_the_old_dubtitles_track_and_adds_one_fresh():
    """Drop-then-re-add in a single mkvmerge pass: the old track never survives into -s,
    it is reported in `dropped`, and the sidecar is appended as the one new Dubtitles."""
    info = {
        "tracks": [aud(0, "jpn", default=True), aud(1, "eng"), subt(2, "eng", "English (Fansub)"), subt(3, "eng", mux.TRACK_NAME)]
    }
    cmd, dropped = mux.build_cmd(info, "ep.mkv", "ep.ass", "out.mkv")
    kept_subs = cmd[cmd.index("-s") + 1].split(",")
    assert kept_subs == ["2"]  # fansub kept, old dubtitle gone
    assert any(mux.TRACK_NAME in d for d in dropped)  # and reported as dropped
    assert cmd[-1] == "ep.ass"  # the new track is still appended
    assert cmd.count(f"0:{mux.TRACK_NAME}") == 1  # exactly one Dubtitles track


def test_build_cmd_suppresses_all_source_subs_when_none_are_kept():
    """mkvmerge's -s is a WHITELIST and its default is copy-every-subtitle-track: with an
    empty keep list, omitting -s would copy the very track we just "dropped" and the file
    would end up with two Dubtitles tracks (verify() only checks presence, so it would
    pass and get stamped). -S is the explicit "no source subs" that makes the drop real.

    This is the mp4-origin shape: a dialogue-only episode whose ONLY subtitle track is our
    own previous dubtitle."""
    info = {"tracks": [aud(0, "eng"), subt(1, "eng", mux.TRACK_NAME)]}
    cmd, dropped = mux.build_cmd(info, "ep.mkv", "ep.ass", "out.mkv")
    assert "-S" in cmd and "-s" not in cmd
    assert dropped == [f"sub:{mux.TRACK_NAME}(old)"]
    assert cmd.count(f"0:{mux.TRACK_NAME}") == 1  # exactly one Dubtitles track


def test_build_cmd_drops_every_duplicate_dubtitles_track():
    """A buggy past run could have left two; keep_sub drops any track with the name, so
    the result self-heals to exactly one (the new one)."""
    info = {"tracks": [aud(0, "eng"), subt(1, "eng", mux.TRACK_NAME), subt(2, "eng", mux.TRACK_NAME)]}
    cmd, dropped = mux.build_cmd(info, "ep.mkv", "ep.ass", "out.mkv")
    assert "-S" in cmd
    assert len([d for d in dropped if mux.TRACK_NAME in d]) == 2


def test_build_cmd_suppresses_source_subs_when_only_foreign_ones_exist():
    """Same hole, pre-existing shape: a file whose only subs are other-language dialogue
    reported them as dropped while mkvmerge silently copied them all."""
    info = {"tracks": [aud(0, "eng"), subt(1, "fre"), subt(2, "spa")]}
    cmd, dropped = mux.build_cmd(info, "ep.mkv", "ep.ass", "out.mkv")
    assert "-S" in cmd
    assert dropped == ["sub:fre", "sub:spa"]


# --- process() skip guard is stamp-only (no ffprobe "already-muxed" backstop) --


def _muxable(tmp_path, monkeypatch, tracks):
    """A video + sidecar on disk with mkvmerge -J stubbed, so process() can be driven
    in dry-run without media. Returns the video path."""
    v = tmp_path / "ep.mkv"
    v.write_bytes(b"x" * 100)
    (tmp_path / ("ep" + mux.ASS_SUFFIX)).write_text("[Script Info]\n")
    common.write_pending(str(tmp_path / "ep"), str(v))
    monkeypatch.setattr(mux, "identify", lambda p: {"tracks": tracks})
    return str(v)


def test_process_remuxes_a_file_that_already_has_a_dubtitles_track(tmp_path, monkeypatch):
    """The old ffprobe backstop is gone: a Dubtitles track alone no longer counts as done,
    because re-muxing is now idempotent (drop old + add fresh). Without this, every
    regeneration would silently no-op on already-dubbed files."""
    v = _muxable(tmp_path, monkeypatch, [aud(0, "eng"), subt(1, "eng", mux.TRACK_NAME)])
    assert mux.process(v, apply=False) == "plan"


def test_process_skips_on_a_current_version_stamp(tmp_path, monkeypatch):
    v = _muxable(tmp_path, monkeypatch, [aud(0, "eng"), subt(1, "eng", mux.TRACK_NAME)])
    mux.write_stamp(str(tmp_path / ("ep" + mux.STAMP_SUFFIX)), v)
    assert mux.process(v, apply=False) == "already-muxed"


def test_process_remuxes_a_file_whose_stamp_is_from_an_older_pipeline_version(tmp_path, monkeypatch):
    """A version bump is the regeneration trigger: the v1 stamp still matches
    size+mtime, but its version is behind, so the file is re-muxed in place."""
    import common

    v = _muxable(tmp_path, monkeypatch, [aud(0, "eng"), subt(1, "eng", mux.TRACK_NAME)])
    stamp = str(tmp_path / ("ep" + mux.STAMP_SUFFIX))
    mux.write_stamp(stamp, v)
    monkeypatch.setattr(common, "TEXT_VERSION", common.TEXT_VERSION + 1)
    # The subtitle beside it has no pending marker: last version's leftover, not generate's replacement. mux must not
    # stamp it current (that makes the bump a silent no-op); it waits for generate.py.
    common.clear_pending(str(tmp_path / "ep"))
    assert mux.process(v, apply=False) == "awaiting-regeneration"
    # Once generate has written the replacement with its pending marker, the file is re-muxed in place.
    common.write_pending(str(tmp_path / "ep"), v)
    assert mux.process(v, apply=False) == "plan"


def test_process_still_no_ops_without_a_sidecar(tmp_path, monkeypatch):
    """mux never touches a file that has no new subtitle to embed -- this is what makes
    "old track dropped" impossible to happen independently of "new track added"."""
    v = tmp_path / "ep.mkv"
    v.write_bytes(b"x" * 100)
    monkeypatch.setattr(mux, "identify", lambda p: {"tracks": [aud(0, "eng")]})
    assert mux.process(str(v), apply=False) == "no-sub"


# --- a failed stamp write must be loud ----------------------------------------


def test_process_reports_a_failed_stamp_write_and_keeps_the_sidecar(tmp_path, monkeypatch, capsys):
    """With the ffprobe backstop retired, the stamp is the only record that a file is
    done. If writing it fails (read-only/full branch, EIO) the remux has ALREADY happened,
    so the next sweep would silently redo the whole multi-GB mkvmerge -- forever, in a
    container that sweeps continuously. Keep the sidecar so the retry can still succeed,
    but surface it as its own status instead of a bare "muxed" line."""
    v = tmp_path / "ep.mkv"
    v.write_bytes(b"x" * 100)
    sidecar = tmp_path / ("ep" + mux.ASS_SUFFIX)
    sidecar.write_text("[Script Info]\n")
    common.write_pending(str(tmp_path / "ep"), str(v))
    monkeypatch.setattr(mux, "identify", lambda p: {"tracks": [aud(0, "eng")]})
    monkeypatch.setattr(mux, "verify", lambda orig, out: "ok")
    monkeypatch.setattr(mux.subprocess, "run", lambda cmd, **kw: open(cmd[cmd.index("-o") + 1], "wb").write(b"muxed"))

    def boom(path, video, **_kw):
        raise OSError("read-only file system")

    monkeypatch.setattr(mux, "write_stamp", boom)

    assert mux.process(str(v), apply=True) == "stamp-write-failed"
    assert sidecar.exists()  # kept, so the next sweep can retry
    assert "stamp" in capsys.readouterr().out.lower()


def test_mp4_stamp_write_failure_keeps_orig_and_creates_no_final(tmp_path, monkeypatch):
    """[S-9] MP4/M4V source, orig != final: the stamp is written BEFORE the temp file is
    renamed into place, so a failed stamp write never creates `final` and never touches
    `orig` -- the ONLY retryable state is orig intact, so the next sweep re-muxes cleanly."""
    v = tmp_path / "ep.mp4"
    v.write_bytes(b"x" * 100)
    sidecar = tmp_path / ("ep" + mux.SRT_SUFFIX)
    sidecar.write_text("1\n00:00:00,000 --> 00:00:01,000\nhi\n")
    common.write_pending(str(tmp_path / "ep"), str(v))
    final = tmp_path / "ep.mkv"
    monkeypatch.setattr(mux, "identify", lambda p: {"tracks": [aud(0, "eng")]})
    monkeypatch.setattr(mux, "verify", lambda orig, out: "ok")

    def fake_run(cmd, **kw):
        out = cmd[cmd.index("-o") + 1]
        open(out, "wb").write(b"muxed")

    monkeypatch.setattr(mux.subprocess, "run", fake_run)

    def boom(path, video, **_kw):
        raise OSError("read-only file system")

    monkeypatch.setattr(mux, "write_stamp", boom)

    assert mux.process(str(v), apply=True) == "stamp-write-failed"
    assert v.exists()  # orig survives untouched -- the retry target
    assert not final.exists()  # never created: the stamp failed before the rename


def _stamp_failure_setup(tmp_path, monkeypatch, name):
    """An episode `name` (.mkv or .mp4) with an srt sidecar, mkvmerge stubbed to write a
    different payload, and write_stamp raising. Returns (video path, stem)."""
    import common

    monkeypatch.setattr(common, "OUTPUT_ROOT", "")
    v = tmp_path / name
    v.write_bytes(b"original-bytes")
    (tmp_path / ("ep" + mux.SRT_SUFFIX)).write_text("1\n00:00:00,000 --> 00:00:01,000\nhi\n")
    common.write_pending(str(tmp_path / "ep"), str(v))
    monkeypatch.setattr(mux, "identify", lambda p: {"tracks": [aud(0, "eng")]})
    monkeypatch.setattr(mux, "verify", lambda orig, out: "ok")
    monkeypatch.setattr(mux.os, "chown", lambda *a, **kw: None)
    monkeypatch.setattr(mux.subprocess, "run", lambda cmd, **kw: open(cmd[cmd.index("-o") + 1], "wb").write(b"muxed"))

    def boom(path, video, **_kw):
        raise OSError("read-only file system")

    monkeypatch.setattr(mux, "write_stamp", boom)
    return v, str(tmp_path / "ep")


def test_mkv_stamp_write_failure_never_deletes_the_only_copy(tmp_path, monkeypatch):
    """An .mkv source has final == orig. The stamp is written BEFORE the replace, so a
    failed stamp write must leave the original file and its bytes untouched."""
    import common

    v, stem = _stamp_failure_setup(tmp_path, monkeypatch, "ep.mkv")

    assert mux.process(str(v), apply=True) == "stamp-write-failed"
    assert v.exists() and v.read_bytes() == b"original-bytes"
    assert common.read_stages(stem)["mux"]["outcome"] == "unwritable"
    assert not list(tmp_path.glob("ep*.muxtmp.mkv"))


def test_mp4_stamp_write_failure_leaves_orig_and_no_mkv(tmp_path, monkeypatch):
    """Same for an .mp4 source: orig survives, no .mkv is ever created, no temp left."""
    import common

    v, stem = _stamp_failure_setup(tmp_path, monkeypatch, "ep.mp4")

    assert mux.process(str(v), apply=True) == "stamp-write-failed"
    assert v.exists() and v.read_bytes() == b"original-bytes"
    assert not (tmp_path / "ep.mkv").exists()
    assert common.read_stages(stem)["mux"]["outcome"] == "unwritable"
    assert not list(tmp_path.glob("ep*.muxtmp.mkv"))


def test_stamp_written_from_the_temp_file_matches_the_final_file(tmp_path, monkeypatch):
    """The stamp is computed from the temp file before the rename; os.replace keeps size
    and mtime, so the stamp must still validate against the file in its final place."""
    import common

    monkeypatch.setattr(common, "OUTPUT_ROOT", "")
    v = tmp_path / "ep.mkv"
    v.write_bytes(b"original-bytes")
    (tmp_path / ("ep" + mux.SRT_SUFFIX)).write_text("1\n00:00:00,000 --> 00:00:01,000\nhi\n")
    common.write_pending(str(tmp_path / "ep"), str(v))
    monkeypatch.setattr(mux, "identify", lambda p: {"tracks": [aud(0, "eng")]})
    monkeypatch.setattr(mux, "verify", lambda orig, out: "ok")
    monkeypatch.setattr(mux.os, "chown", lambda *a, **kw: None)
    monkeypatch.setattr(
        mux.subprocess, "run", lambda cmd, **kw: open(cmd[cmd.index("-o") + 1], "wb").write(b"muxed-bigger-payload")
    )

    assert mux.process(str(v), apply=True) == "muxed"
    assert v.read_bytes() == b"muxed-bigger-payload"
    stamp_path = str(tmp_path / ("ep" + mux.STAMP_SUFFIX))
    assert common.stamp_valid(common.read_stamp(stamp_path), str(v)) is True


def _real_stamp_setup(tmp_path, monkeypatch, payload=b"muxed-complete-payload", name="ep.mkv"):
    """An .mkv episode (final == orig) with the REAL write_stamp/_finalize; mkvmerge is
    stubbed to write `payload` at the temp output. Returns (video path, stem)."""
    import common

    monkeypatch.setattr(common, "OUTPUT_ROOT", "")
    v = tmp_path / name
    v.write_bytes(b"original-bytes")
    (tmp_path / ("ep" + mux.SRT_SUFFIX)).write_text("1\n00:00:00,000 --> 00:00:01,000\nhi\n")
    common.write_pending(str(tmp_path / "ep"), str(v))
    monkeypatch.setattr(mux, "identify", lambda p: {"tracks": [aud(0, "eng")]})
    monkeypatch.setattr(mux, "verify", lambda orig, out: "ok")
    monkeypatch.setattr(mux.os, "chown", lambda *a, **kw: None)
    monkeypatch.setattr(mux.subprocess, "run", lambda cmd, **kw: open(cmd[cmd.index("-o") + 1], "wb").write(payload))
    return v, str(tmp_path / "ep")


def test_failed_cross_device_copy_keeps_temp_output_and_drops_stamp(tmp_path, monkeypatch):
    """EXDEV fallback: shutil.move overwrites final (== orig for an .mkv) in place, so if
    it fails partway the temp output is the ONLY complete copy and must survive. The
    stamp written for this run must go, so nothing reads the episode as done."""
    import common

    v, stem = _real_stamp_setup(tmp_path, monkeypatch)
    real_replace = os.replace

    def exdev_replace(src, dst, *a, **kw):
        if str(src).endswith(".muxtmp.mkv") and not str(dst).endswith(".recovered"):
            raise OSError(errno.EXDEV, "Invalid cross-device link")
        return real_replace(src, dst, *a, **kw)

    def partial_move(src, dst, *a, **kw):
        with open(dst, "wb") as f:
            f.write(b"muxed-com")  # the copy dies partway
        raise OSError("input/output error")

    monkeypatch.setattr(mux.os, "replace", exdev_replace)
    monkeypatch.setattr(mux.shutil, "move", partial_move)

    assert mux.process(str(v), apply=True) == "error"
    # moved aside so a later sweep (rebuild or orphan cleanup) cannot destroy it
    assert not list(tmp_path.glob("ep*.muxtmp.mkv"))
    recovered_files = list(tmp_path.glob("ep*.muxtmp.mkv.recovered"))
    assert len(recovered_files) == 1
    recovered = recovered_files[0]
    assert recovered.exists() and recovered.read_bytes() == b"muxed-complete-payload"
    assert not (tmp_path / ("ep" + mux.STAMP_SUFFIX)).exists()
    assert common.read_stages(stem)["mux"]["outcome"] == "crashed"


def test_finalize_failure_removes_the_stamp_written_this_run(tmp_path, monkeypatch):
    """Existence-only readers (merge_pass.sh counts stamp files) must never see a false
    'done' when the rename into place failed."""
    v, stem = _real_stamp_setup(tmp_path, monkeypatch)

    def boom(out, final):
        raise OSError("disk on fire")

    monkeypatch.setattr(mux, "_finalize", boom)

    assert mux.process(str(v), apply=True) == "error"
    assert not (tmp_path / ("ep" + mux.STAMP_SUFFIX)).exists()
    assert v.read_bytes() == b"original-bytes"


def test_failure_after_a_completed_rename_keeps_the_valid_stamp(tmp_path, monkeypatch):
    """The stamp is only withdrawn when the rename did NOT complete. A later failure (here
    the 'ok' stage write) must not delete a valid stamp and force a multi-GB re-mux."""
    import common

    v, stem = _real_stamp_setup(tmp_path, monkeypatch)
    real_write_stage = mux.write_stage

    def flaky_write_stage(stem_, stage, outcome, *a, **kw):
        if outcome == "ok":
            raise RuntimeError("stage store exploded")
        return real_write_stage(stem_, stage, outcome, *a, **kw)

    monkeypatch.setattr(mux, "write_stage", flaky_write_stage)

    assert mux.process(str(v), apply=True) == "error"
    stamp_path = str(tmp_path / ("ep" + mux.STAMP_SUFFIX))
    assert os.path.exists(stamp_path)
    assert common.stamp_valid(common.read_stamp(stamp_path), str(v)) is True
    assert common.read_stages(stem)["mux"]["outcome"] == "crashed"


_REAL_REPLACE = os.replace
_REAL_MOVE = shutil.move


def _break_finalize(monkeypatch, rename_fails):
    """EXDEV on the rename into place, then a shutil.move that overwrites final with partial
    bytes and dies. With rename_fails, moving `out` aside to .recovered fails too."""
    real_replace = os.replace

    def replace(src, dst, *a, **kw):
        if str(dst).endswith(".recovered"):
            if rename_fails:
                raise OSError("cannot rename")
        elif str(src).endswith(".muxtmp.mkv"):
            raise OSError(errno.EXDEV, "Invalid cross-device link")
        return real_replace(src, dst, *a, **kw)

    def partial_move(src, dst, *a, **kw):
        with open(dst, "wb") as f:
            f.write(b"muxed-com")
        raise OSError("input/output error")

    monkeypatch.setattr(mux.os, "replace", replace)
    monkeypatch.setattr(mux.shutil, "move", partial_move)


def _heal_and_remux_differently(monkeypatch):
    """Normal stubs again, with an mkvmerge that would write DIFFERENT bytes, so any
    re-mux of the damaged episode is detectable."""
    monkeypatch.setattr(mux.os, "replace", _REAL_REPLACE)
    monkeypatch.setattr(mux.shutil, "move", _REAL_MOVE)
    monkeypatch.setattr(mux.subprocess, "run", lambda cmd, **kw: open(cmd[cmd.index("-o") + 1], "wb").write(b"SECOND-RUN"))


def test_failed_finalize_rename_fails_marker_blocks_next_sweep(tmp_path, monkeypatch):
    import common

    v, stem = _real_stamp_setup(tmp_path, monkeypatch)
    _break_finalize(monkeypatch, rename_fails=True)
    assert mux.process(str(v), apply=True) == "error"
    marker = tmp_path / ("ep" + mux.RECOVERY_SUFFIX)
    doc = json.loads(marker.read_text())
    assert doc["fallback"].startswith(str(tmp_path / "ep.")) and doc["fallback"].endswith(".muxtmp.mkv")
    assert doc["kept"].startswith(str(tmp_path / "ep.")) and doc["kept"].endswith(".muxtmp.mkv.recovered")

    _heal_and_remux_differently(monkeypatch)
    assert mux.process(str(v), apply=True) == "recovery-pending"
    fallback_files = list(tmp_path.glob("ep*.muxtmp.mkv"))
    assert len(fallback_files) == 1
    assert fallback_files[0].read_bytes() == b"muxed-complete-payload"
    assert not (tmp_path / ("ep" + mux.STAMP_SUFFIX)).exists()
    rec = common.read_stages(stem)["mux"]
    assert rec["outcome"] == "crashed" and rec["detail"] == "recovery-pending"


def test_failed_finalize_rename_succeeds_marker_blocks_next_sweep(tmp_path, monkeypatch):
    import common

    v, stem = _real_stamp_setup(tmp_path, monkeypatch)
    _break_finalize(monkeypatch, rename_fails=False)
    assert mux.process(str(v), apply=True) == "error"
    assert (tmp_path / ("ep" + mux.RECOVERY_SUFFIX)).exists()

    _heal_and_remux_differently(monkeypatch)
    assert mux.process(str(v), apply=True) == "recovery-pending"
    recovered_files = list(tmp_path.glob("ep*.muxtmp.mkv.recovered"))
    assert len(recovered_files) == 1
    assert recovered_files[0].read_bytes() == b"muxed-complete-payload"
    assert not list(tmp_path.glob("ep*.muxtmp.mkv"))
    assert not (tmp_path / ("ep" + mux.STAMP_SUFFIX)).exists()
    assert common.read_stages(stem)["mux"]["detail"] == "recovery-pending"


def test_normal_mux_and_stamp_failure_write_no_recovery_marker(tmp_path, monkeypatch):
    v, stem = _real_stamp_setup(tmp_path, monkeypatch)
    assert mux.process(str(v), apply=True) == "muxed"
    assert not (tmp_path / ("ep" + mux.RECOVERY_SUFFIX)).exists()

    d = tmp_path / "b"
    d.mkdir()
    v2, _ = _stamp_failure_setup(d, monkeypatch, "ep.mkv")
    assert mux.process(str(v2), apply=True) == "stamp-write-failed"
    assert not (d / ("ep" + mux.RECOVERY_SUFFIX)).exists()


def test_recovery_marker_wins_over_a_valid_stamp(tmp_path, monkeypatch):
    """Chosen: recovery-pending first. The marker means the episode file may be damaged,
    so a valid-looking stamp (size/mtime of the temp file) must not read as 'done'."""
    v, stem = _real_stamp_setup(tmp_path, monkeypatch)
    assert mux.process(str(v), apply=True) == "muxed"
    (tmp_path / ("ep" + mux.RECOVERY_SUFFIX)).write_text("{}")
    assert mux.process(str(v), apply=True) == "recovery-pending"


def test_plain_rename_failure_takes_no_recovery_path_and_retries(tmp_path, monkeypatch):
    """A non-EXDEV os.replace error (EACCES) fails BEFORE any copy starts: the original is
    untouched, so no marker, no .recovered; the next sweep simply retries."""
    import common

    v, stem = _real_stamp_setup(tmp_path, monkeypatch)

    def eacces(src, dst, *a, **kw):
        if str(src).endswith(".muxtmp.mkv"):
            raise OSError(errno.EACCES, "Permission denied")
        return _REAL_REPLACE(src, dst, *a, **kw)

    monkeypatch.setattr(mux.os, "replace", eacces)
    assert mux.process(str(v), apply=True) == "error"
    assert not (tmp_path / ("ep" + mux.RECOVERY_SUFFIX)).exists()
    assert not list(tmp_path.glob("ep*.muxtmp.mkv.recovered"))
    assert not list(tmp_path.glob("ep*.muxtmp.mkv"))
    assert not (tmp_path / ("ep" + mux.STAMP_SUFFIX)).exists()
    assert v.read_bytes() == b"original-bytes"
    assert common.read_stages(stem)["mux"]["outcome"] == "crashed"

    monkeypatch.setattr(mux.os, "replace", _REAL_REPLACE)
    assert mux.process(str(v), apply=True) == "muxed"
    assert v.read_bytes() == b"muxed-complete-payload"


def test_mp4_recovery_warning_says_original_is_intact(tmp_path, monkeypatch, capsys):
    v, stem = _real_stamp_setup(tmp_path, monkeypatch, name="ep.mp4")
    _break_finalize(monkeypatch, rename_fails=False)
    assert mux.process(str(v), apply=True) == "error"
    out = capsys.readouterr().out
    assert v.read_bytes() == b"original-bytes"
    assert "original ep.mp4 is intact" in out
    assert "original may be damaged" not in out


def test_unwritable_recovery_marker_log_is_accurate(tmp_path, monkeypatch, capsys):
    v, stem = _real_stamp_setup(tmp_path, monkeypatch)
    _break_finalize(monkeypatch, rename_fails=False)
    real_open = open

    def flaky_open(path, *a, **kw):
        if str(path).endswith(mux.RECOVERY_SUFFIX):
            raise OSError("read-only filesystem")
        return real_open(path, *a, **kw)

    monkeypatch.setattr(mux, "open", flaky_open, raising=False)
    assert mux.process(str(v), apply=True) == "error"
    assert "will re-mux from a possibly damaged original and overwrite it" in capsys.readouterr().out


def test_recovery_pending_writes_no_stage_in_dry_run(tmp_path, monkeypatch):
    import common

    v, stem = _real_stamp_setup(tmp_path, monkeypatch)
    (tmp_path / ("ep" + mux.RECOVERY_SUFFIX)).write_text("{}")
    assert mux.process(str(v), apply=False) == "recovery-pending"
    assert "mux" not in common.read_stages(stem)


def test_mkv_source_never_removes_orig(tmp_path, monkeypatch):
    """[S-9] An MKV source has orig == final: process() must never call os.remove on the
    original, since removing it would remove the very file it just finished muxing into."""
    v = _muxable(tmp_path, monkeypatch, [aud(0, "eng"), subt(1, "eng", mux.TRACK_NAME)])
    monkeypatch.setattr(mux, "verify", lambda orig, out: "ok")

    def fake_run(cmd, **kw):
        out = cmd[cmd.index("-o") + 1]
        open(out, "wb").write(b"muxed")

    monkeypatch.setattr(mux.subprocess, "run", fake_run)
    removed = []
    real_remove = os.remove

    def guarded_remove(p):
        assert p != v, "orig must never be removed for an MKV source"
        removed.append(p)
        real_remove(p)

    monkeypatch.setattr(mux.os, "remove", guarded_remove)

    assert mux.process(v, apply=True) == "muxed"
    assert v not in removed
    assert os.path.exists(v)


@pytest.mark.parametrize("samefile_result", [True, False], ids=["samefile-true", "samefile-false-cifs-inode"])
def test_mux_on_a_case_insensitive_mount_does_not_remove_the_muxed_video(tmp_path, monkeypatch, samefile_result):
    """Manual mux passes orig=ep.MKV and final=ep.mkv. On a case-insensitive mount the replace
    lands in the same directory entry, so os.path.samefile(orig, final) is true and removing
    orig would delete the freshly muxed video (its backup is the only copy left). Also covers
    CIFS with noserverino, where samefile can return False even though only one directory entry
    exists: os.listdir must show both spellings before orig is removed."""
    import common

    monkeypatch.setattr(common, "OUTPUT_ROOT", "")
    v = tmp_path / "ep.MKV"
    v.write_bytes(b"original-bytes")
    (tmp_path / ("ep" + mux.SRT_SUFFIX)).write_text("1\n00:00:00,000 --> 00:00:01,000\nhi\n")
    common.write_pending(str(tmp_path / "ep"), str(v))
    monkeypatch.setattr(mux, "identify", lambda p: {"tracks": [aud(0, "eng")]})
    monkeypatch.setattr(mux, "verify", lambda orig, out: "ok")
    monkeypatch.setattr(mux.os, "chown", lambda *a, **kw: None)

    def fake_run(cmd, **kw):
        out = cmd[cmd.index("-o") + 1]
        with open(out, "wb") as handle:
            handle.write(b"muxed-payload")

    monkeypatch.setattr(mux.subprocess, "run", fake_run)
    real_replace = os.replace

    def case_insensitive_finalize(tmp, dst, **kw):
        # On the mount dst=ep.mkv resolves to the existing ep.MKV entry; Linux cannot show that in one directory,
        # so replace ep.MKV itself to mirror the entry the mount would have updated.
        real_replace(tmp, str(v))

    monkeypatch.setattr(mux, "_finalize", case_insensitive_finalize)
    real_samefile = os.path.samefile

    def fake_samefile(a, b, *args, **kwargs):
        if {os.path.basename(str(a)), os.path.basename(str(b))} == {"ep.MKV", "ep.mkv"}:
            return samefile_result
        return real_samefile(a, b, *args, **kwargs)

    monkeypatch.setattr(mux.os.path, "samefile", fake_samefile)

    assert mux.process(str(v), apply=True) == "muxed"
    assert v.exists(), "the freshly muxed video must survive on a case-insensitive mount"
    assert v.read_bytes() == b"muxed-payload"


def test_case_only_names_keep_orig_when_listdir_cannot_show_both_spellings(tmp_path, monkeypatch, capsys):
    """CIFS noserverino can make samefile return False for one case-insensitive entry. When
    os.listdir itself fails, the names cannot be proven separate: keep the muxed entry and log."""
    import common

    monkeypatch.setattr(common, "OUTPUT_ROOT", "")
    v = tmp_path / "ep.MKV"
    v.write_bytes(b"original-bytes")
    (tmp_path / ("ep" + mux.SRT_SUFFIX)).write_text("1\n00:00:00,000 --> 00:00:01,000\nhi\n")
    common.write_pending(str(tmp_path / "ep"), str(v))
    monkeypatch.setattr(mux, "identify", lambda p: {"tracks": [aud(0, "eng")]})
    monkeypatch.setattr(mux, "verify", lambda orig, out: "ok")
    monkeypatch.setattr(mux.os, "chown", lambda *a, **kw: None)

    def fake_run(cmd, **kw):
        out = cmd[cmd.index("-o") + 1]
        with open(out, "wb") as handle:
            handle.write(b"muxed-payload")

    monkeypatch.setattr(mux.subprocess, "run", fake_run)
    real_replace = os.replace

    def case_insensitive_finalize(tmp, dst, **kw):
        real_replace(tmp, str(v))

    monkeypatch.setattr(mux, "_finalize", case_insensitive_finalize)
    monkeypatch.setattr(mux.os.path, "samefile", lambda a, b, *args, **kwargs: False)
    real_listdir = os.listdir

    def failing_listdir(path, *args, **kwargs):
        if os.path.abspath(str(path)) == os.path.abspath(str(tmp_path)):
            raise PermissionError("permission denied")
        return real_listdir(path, *args, **kwargs)

    monkeypatch.setattr(mux.os, "listdir", failing_listdir)

    assert mux.process(str(v), apply=True) == "muxed"
    assert v.exists() and v.read_bytes() == b"muxed-payload"
    out = capsys.readouterr().out
    assert "WARNING" in out and "ep.MKV" in out and "ep.mkv" in out and "permission denied" in out


def test_case_only_names_remove_orig_when_listdir_shows_both_spellings(tmp_path, monkeypatch):
    """On a case-sensitive filesystem the muxed ep.mkv and old ep.MKV are separate entries:
    samefile is false and listdir shows both spellings, so the old original is removed."""
    import common

    monkeypatch.setattr(common, "OUTPUT_ROOT", "")
    v = tmp_path / "ep.MKV"
    v.write_bytes(b"original-bytes")
    (tmp_path / ("ep" + mux.SRT_SUFFIX)).write_text("1\n00:00:00,000 --> 00:00:01,000\nhi\n")
    common.write_pending(str(tmp_path / "ep"), str(v))
    monkeypatch.setattr(mux, "identify", lambda p: {"tracks": [aud(0, "eng")]})
    monkeypatch.setattr(mux, "verify", lambda orig, out: "ok")
    monkeypatch.setattr(mux.os, "chown", lambda *a, **kw: None)
    monkeypatch.setattr(mux.subprocess, "run", lambda cmd, **kw: open(cmd[cmd.index("-o") + 1], "wb").write(b"muxed"))

    assert mux.process(str(v), apply=True) == "muxed"
    assert not v.exists()
    final = tmp_path / "ep.mkv"
    assert final.exists() and final.read_bytes() == b"muxed"


def test_samefile_error_logs_a_warning_and_keeps_both_videos(tmp_path, monkeypatch, capsys):
    """An unreadable samefile comparison must fail closed, keep orig beside the muxed final,
    and say both names and the error so the leftover copy is explainable."""
    v, _stem = _real_stamp_setup(tmp_path, monkeypatch, name="ep.mp4")

    def failing_samefile(a, b, *args, **kwargs):
        raise PermissionError("permission denied")

    monkeypatch.setattr(mux.os.path, "samefile", failing_samefile)

    assert mux.process(str(v), apply=True) == "muxed"
    assert v.exists() and (tmp_path / "ep.mkv").exists()
    out = capsys.readouterr().out
    assert "WARNING" in out and "ep.mp4" in out and "ep.mkv" in out and "permission denied" in out


def test_process_records_verification_failure_as_mux_build_error(tmp_path, monkeypatch):
    """A failed verification must be persisted as a valid mux-stage failure record."""
    import common

    monkeypatch.setattr(common, "OUTPUT_ROOT", "")
    v = _muxable(tmp_path, monkeypatch, [aud(0, "eng")])
    stem = os.path.splitext(v)[0]

    def fake_run(cmd, **kw):
        out = cmd[cmd.index("-o") + 1]
        open(out, "wb").write(b"muxed")

    monkeypatch.setattr(mux.subprocess, "run", fake_run)

    try:
        result = mux.process(v, apply=True)
    except ValueError as exc:
        raise AssertionError("mux must not raise ValueError for a verification failure") from exc

    assert result == "verify-missing-av"
    assert common.failed_stage(stem) == "mux"
    record = common.read_stages(stem)["mux"]
    assert record["outcome"] == "build-error"
    assert "missing-av" in record["detail"]


def test_signs_regression_refused_when_signs_stage_failed_and_only_srt_remains(tmp_path, monkeypatch):
    """[S-8] A forced dub_signs_merge.py failure ("build-error" or "no-video") recorded in
    the stage sidecar must not let mux silently fall back from .ass to the dialogue-only
    .srt and stamp the demoted output as done -- it must refuse instead."""
    import common

    monkeypatch.setattr(common, "OUTPUT_ROOT", "")
    v = tmp_path / "ep.mkv"
    v.write_bytes(b"x" * 100)
    stem = str(tmp_path / "ep")
    (tmp_path / ("ep" + mux.SRT_SUFFIX)).write_text("1\n00:00:00,000 --> 00:00:01,000\nhi\n")
    common.write_stage(stem, "signs", "build-error", "forced")
    monkeypatch.setattr(mux, "identify", lambda p: {"tracks": [aud(0, "eng")]})

    assert mux.process(str(v), apply=True) == "signs-regression-refused"


def test_signs_regression_refused_for_no_video_outcome_too(tmp_path, monkeypatch):
    """[S-8] The same refusal applies to a forced "no-video" signs outcome, not only
    "build-error"."""
    import common

    monkeypatch.setattr(common, "OUTPUT_ROOT", "")
    v = tmp_path / "ep.mkv"
    v.write_bytes(b"x" * 100)
    stem = str(tmp_path / "ep")
    (tmp_path / ("ep" + mux.SRT_SUFFIX)).write_text("1\n00:00:00,000 --> 00:00:01,000\nhi\n")
    common.write_stage(stem, "signs", "no-video")
    monkeypatch.setattr(mux, "identify", lambda p: {"tracks": [aud(0, "eng")]})

    assert mux.process(str(v), apply=True) == "signs-regression-refused"


def test_genuinely_signs_free_episode_muxes_normally(tmp_path, monkeypatch):
    """[S-8] A genuinely signs-free episode (dub_signs_merge.py returned "no-signs",
    recorded as signs stage outcome "ok") mux proceeds normally on the .srt under the
    identical harness -- the two fixtures must produce different mux outcomes."""
    import common

    monkeypatch.setattr(common, "OUTPUT_ROOT", "")
    v = tmp_path / "ep.mkv"
    v.write_bytes(b"x" * 100)
    stem = str(tmp_path / "ep")
    (tmp_path / ("ep" + mux.SRT_SUFFIX)).write_text("1\n00:00:00,000 --> 00:00:01,000\nhi\n")
    common.write_pending(stem, str(v))
    common.write_stage(stem, "signs", "ok", "no-signs")
    monkeypatch.setattr(mux, "identify", lambda p: {"tracks": [aud(0, "eng")]})
    monkeypatch.setattr(mux, "verify", lambda orig, out: "ok")

    def fake_run(cmd, **kw):
        out = cmd[cmd.index("-o") + 1]
        open(out, "wb").write(b"muxed")

    monkeypatch.setattr(mux.subprocess, "run", fake_run)

    assert mux.process(str(v), apply=True) == "muxed"


# --- verify(): compare the VIDEO track, not the container ---------------------
#
# Matroska's container duration is the LONGEST track. Releases routinely ship a foreign
# subtitle that runs past the end of the video -- e.g. JUJUTSU KAISEN S02E04 carries a
# Polish fansub track ending at 24:12.74 while the video ends at 23:54.85. mux correctly
# drops that track (not a keep language), so the remux's container duration falls by ~19s
# and the old container-vs-container check failed with DUR_TOL=2 even though video and
# audio were untouched. That bricked every such release: assembled sidecars, mux rejected
# on every sweep, 25 days of retries on one episode alone.


def test_parse_duration_tag_handles_matroska_hhmmss():
    assert abs(mux._parse_duration("00:23:54.849708333") - 1434.849) < 0.01
    assert abs(mux._parse_duration("01:02:03.5") - 3723.5) < 0.01


def test_parse_duration_tag_rejects_junk():
    for bad in ("", None, "N/A", "abc"):
        assert mux._parse_duration(bad) is None


def test_video_duration_prefers_the_stream_over_the_container(monkeypatch):
    """The container figure is exactly the one that lies when an over-long sub is dropped."""
    monkeypatch.setattr(mux, "_ffprobe_video", lambda p: {"duration": "1434.849"})
    assert abs(mux.video_duration("x.mkv") - 1434.849) < 0.01


def test_video_duration_falls_back_to_the_duration_tag(monkeypatch):
    """Matroska usually leaves stream=duration as N/A and carries a DURATION tag instead."""
    monkeypatch.setattr(mux, "_ffprobe_video", lambda p: {"duration": "N/A", "tags": {"DURATION": "00:23:54.849708333"}})
    assert abs(mux.video_duration("x.mkv") - 1434.849) < 0.01


def test_verify_passes_when_only_a_dropped_subtitle_shortened_the_container(monkeypatch):
    """The real JUJUTSU KAISEN case: container 1453.88 -> 1434.95 (delta 18.9s, way over
    DUR_TOL) but the video track is unchanged. This must pass."""
    monkeypatch.setattr(mux, "identify", lambda p: _ok_info())
    monkeypatch.setattr(mux, "video_duration", lambda p: 1434.849 if p == "orig.mkv" else 1434.850)
    assert mux.verify("orig.mkv", "out.mkv") == "ok"


def test_verify_still_catches_a_genuinely_truncated_remux(monkeypatch):
    """The check exists as a truncation canary -- it has to keep working."""
    monkeypatch.setattr(mux, "identify", lambda p: _ok_info())
    monkeypatch.setattr(mux, "video_duration", lambda p: 1434.8 if p == "orig.mkv" else 900.0)
    assert mux.verify("orig.mkv", "out.mkv") == "duration-mismatch"


# --- video_duration(): measure the video packets when the stream has no duration ----------
#
# Measured on three real originals: the video stream reports duration=N/A and has no DURATION
# tag, so video_duration() fell through to the CONTAINER duration (longest track). Long foreign
# subtitle tracks and attachments the remux drops left the output 11-31 s shorter, and verify()
# returned duration-mismatch on every pass.


def _stub_probes(monkeypatch, containers, packets):
    """containers/packets: {path: value}. Stream carries neither duration nor tag."""
    monkeypatch.setattr(mux, "identify", lambda p: _ok_info())
    monkeypatch.setattr(mux, "_ffprobe_video", lambda p: {"duration": "N/A"})
    monkeypatch.setattr(mux, "duration", lambda p: containers[p])
    monkeypatch.setattr(mux, "_ffprobe_video_packets", lambda p, start: packets[p], raising=False)


def test_verify_ok_when_stream_has_no_duration_and_dropped_tracks_shorten_the_container(monkeypatch):
    _stub_probes(
        monkeypatch,
        {"orig.mkv": 1480.96, "out.mkv": 1469.99},
        {"orig.mkv": [(1469.9, 0.0417), (1469.93, 0.0417)], "out.mkv": [(1469.93, 0.0417)]},
    )
    assert mux.verify("orig.mkv", "out.mkv") == "ok"


def test_verify_still_catches_truncation_measured_from_packets(monkeypatch):
    """GUARD (passes on old code too): a truncated output is still rejected."""
    _stub_probes(
        monkeypatch,
        {"orig.mkv": 1480.96, "out.mkv": 1400.5},
        {"orig.mkv": [(1469.93, 0.0417)], "out.mkv": [(1399.9, 0.0417)]},
    )
    assert mux.verify("orig.mkv", "out.mkv") == "duration-mismatch"


def test_video_duration_falls_back_to_container_when_packet_scan_is_empty(monkeypatch):
    """GUARD: no packets -> the container figure exactly as before."""
    _stub_probes(monkeypatch, {"x.mkv": 1480.96}, {"x.mkv": []})
    assert mux.video_duration("x.mkv") == 1480.96


def test_video_duration_takes_the_max_end_not_the_last_packet(monkeypatch):
    """B-frame reordering: the last packet in file order is not the latest pts."""
    _stub_probes(
        monkeypatch,
        {"x.mkv": 99.0},
        {"x.mkv": [(10.0, 0.04), (10.12, 0.04), (10.04, 0.04), (10.08, 0.04)]},
    )
    assert abs(mux.video_duration("x.mkv") - 10.16) < 0.001


def test_video_duration_scans_the_last_minute_of_the_container(monkeypatch):
    seen = []
    _stub_probes(monkeypatch, {"x.mkv": 1480.96}, {})
    monkeypatch.setattr(mux, "_ffprobe_video_packets", lambda p, s: seen.append(s) or [(1.0, 0.5)], raising=False)
    mux.video_duration("x.mkv")
    assert abs(seen[0] - 1420.96) < 0.001


def test_ffprobe_video_packets_parses_rows_and_tolerates_na(monkeypatch):
    class R:
        stdout = "1469.9,0.041\nN/A,N/A\n1469.95,N/A\n\n1470.0,0.04\n"

    monkeypatch.setattr(mux.subprocess, "run", lambda *a, **k: R())
    assert mux._ffprobe_video_packets("x.mkv", 0) == [(1469.9, 0.041), (1469.95, 0.0), (1470.0, 0.04)]


def test_verify_catches_a_mismatch_when_only_the_originals_packet_scan_fails(monkeypatch):
    """Original falls back to its container (11 s longer than its video); output is measured."""
    _stub_probes(
        monkeypatch,
        {"orig.mkv": 1480.96, "out.mkv": 1469.99},
        {"orig.mkv": [], "out.mkv": [(1469.93, 0.0417)]},
    )
    assert mux.verify("orig.mkv", "out.mkv") == "duration-mismatch"


def test_verify_catches_truncation_when_only_the_outputs_packet_scan_fails(monkeypatch):
    """Output's video ends at 1400 s but its container (fallback) says 1480; original measured."""
    _stub_probes(
        monkeypatch,
        {"orig.mkv": 1469.99, "out.mkv": 1480.5},
        {"orig.mkv": [(1469.93, 0.0417)], "out.mkv": []},
    )
    assert mux.verify("orig.mkv", "out.mkv") == "duration-mismatch"


def test_verify_ok_when_the_output_has_a_duration_tag_and_the_original_needs_packets(monkeypatch):
    _stub_probes(monkeypatch, {"orig.mkv": 1480.96, "out.mkv": 1469.99}, {"orig.mkv": [(1469.93, 0.0417)]})
    monkeypatch.setattr(
        mux,
        "_ffprobe_video",
        lambda p: {"duration": "N/A", "tags": {"DURATION": "00:24:29.970000000"}} if p == "out.mkv" else {"duration": "N/A"},
    )
    assert mux.verify("orig.mkv", "out.mkv") == "ok"


def test_ffprobe_video_packets_clamps_a_negative_duration_to_zero(monkeypatch):
    class R:
        stdout = "10.0,-0.5\n11.0,0.04\n"

    monkeypatch.setattr(mux.subprocess, "run", lambda *a, **k: R())
    assert mux._ffprobe_video_packets("x.mkv", 0) == [(10.0, 0.0), (11.0, 0.04)]


# --- 2026-08-22: dead destructive knob, removed ---------------------------------------


def test_delete_broken_hardlinks_is_not_a_silent_noop():
    """DELETE_BROKEN_HARDLINKS was read into mux.DELETE_BROKEN at import and never consumed:
    partners() had no caller either. An operator could set DELETE_BROKEN_HARDLINKS=1, get no
    error, and believe broken seeding hardlinks were being reaped -- a destructive safety
    control that did nothing. Both removed 2026-08-22 (adversarial review).

    This test pins the removal. If the feature is ever wanted, it must be WIRED into
    process() with an integration test proving the setting changes the filesystem result --
    not merely read back into a module global."""
    assert not hasattr(mux, "DELETE_BROKEN"), "dead destructive knob reintroduced without being wired to anything"
    assert not hasattr(mux, "partners"), "partners() reintroduced; it had no caller -- wire it or leave it out"


# --- stage-execution record (2026-08-22) ----------------------------------------------


def test_stages_ran_reads_the_sidecars_still_on_disk(tmp_path):
    """mux stamps AFTER the other stages, while their sidecars are still present. That is
    the one moment the pipeline can say what actually ran."""
    stem = str(tmp_path / "ep")
    open(stem + ".dubtitles.repair-summary.json", "w").write("{}")
    with open(stem + ".dubtitles.qc.json", "w") as f:
        f.write('{"counters": {"restore_runs_sent": 12}}')
    got = mux._stages_ran(stem, stem + ".eng.dubtitles.ass")
    assert got["repair"] is True
    assert got["signs_merge"] is True  # muxed from .ass -> signs were merged
    assert got["punctuation"] is True


def test_stages_ran_omits_what_it_cannot_determine(tmp_path):
    """'did not run' and 'cannot tell' are DIFFERENT claims. With no qc sidecar the
    punctuation key is omitted, never guessed False -- the tri-state lesson from
    tools/vad.py, which returns None rather than a confident wrong answer."""
    stem = str(tmp_path / "ep")
    got = mux._stages_ran(stem, stem + ".eng.dubtitles.srt")
    assert got["repair"] is False  # summary absent: repair demonstrably did not run
    assert got["signs_merge"] is False  # muxed from .srt
    assert "punctuation" not in got  # unknowable -> omitted


# --- [S-6] the pre-mux review gate -------------------------------------------
# A repair `accept_repair` ADMITTED is a change nothing checked the meaning of. For a show
# the operator has opted in, the episode waits for a human rather than shipping.


def _gated(tmp_path, monkeypatch, show="Gated Show", entries=1):
    """A muxable episode whose queue holds `entries` pending accepted repairs."""
    import unresolved

    v = _muxable(tmp_path, monkeypatch, [aud(0, "eng"), subt(1, "eng", mux.TRACK_NAME)])
    stem = str(tmp_path / "ep")
    for i in range(entries):
        unresolved.record(stem, "repair_applied", "accepted", original_text=f"asr {i}", proposed_text=f"fix {i}")
    monkeypatch.setattr(mux, "show_for", lambda p: show)
    return v, stem


def test_a_gated_show_holds_an_episode_with_a_pending_accepted_repair(tmp_path, monkeypatch):
    """Three halves, and the last two are what stop this being vacuous: an UNLISTED show
    must mux exactly as today (the default for every install), and resolving the entry must
    release the episode -- otherwise a gate that simply never muxed anything would pass."""
    v, stem = _gated(tmp_path, monkeypatch)
    import unresolved

    monkeypatch.setattr(mux, "REVIEW_GATE_SHOWS", ["Gated Show"])
    assert mux.process(v, apply=False) == "held-for-review"

    monkeypatch.setattr(mux, "REVIEW_GATE_SHOWS", [])
    assert mux.process(v, apply=False) == "plan", "an unlisted show behaves exactly as today"

    monkeypatch.setattr(mux, "REVIEW_GATE_SHOWS", ["Gated Show"])
    unresolved.resolve(stem, 0, accept=True)
    assert mux.process(v, apply=False) == "plan", "resolving the entry releases the episode"


def test_a_gate_holds_only_on_accepted_repairs_not_on_guard_rejections(tmp_path, monkeypatch):
    """A REJECTED repair means the ASR text shipped -- the safe outcome, and nothing a
    viewer sees that a human has not effectively approved by default. The unchecked change
    is the ACCEPTED one, which is the only thing worth stopping a release for."""
    import unresolved

    v = _muxable(tmp_path, monkeypatch, [aud(0, "eng"), subt(1, "eng", mux.TRACK_NAME)])
    stem = str(tmp_path / "ep")
    unresolved.record(stem, "repair", "rejected_guard", original_text="asr", proposed_text="fix")
    monkeypatch.setattr(mux, "show_for", lambda p: "Gated Show")
    monkeypatch.setattr(mux, "REVIEW_GATE_SHOWS", ["Gated Show"])

    assert mux.process(v, apply=False) == "plan"


def test_a_stale_hold_is_reported_loudly_and_is_still_not_released(tmp_path, monkeypatch, capsys):
    """The alert must never become a release.

    Written after the branch existed, so it is held by the mutation check rather than by a
    red run: making the stale path return False (an "auto-release after N days") passes the
    logging half and fails the second assertion. That is the whole point of the story --
    releasing unreviewed repairs on a timer is the failure this spec exists to prevent, and
    an alert that quietly releases is worse than none because it reads as supervision."""
    import unresolved

    v, stem = _gated(tmp_path, monkeypatch)
    monkeypatch.setattr(mux, "REVIEW_GATE_SHOWS", ["Gated Show"])
    monkeypatch.setattr(mux, "REVIEW_GATE_STALE_DAYS", 7.0)
    old = time.time() - 30 * 86400
    os.utime(unresolved.path_for(stem), (old, old))

    verdict = mux.process(v, apply=False)
    out = capsys.readouterr().out

    assert "STALLED" in out and "30d" in out, "a backlog must be visible, not silent"
    assert "NOT released" in out
    assert verdict == "held-for-review", "the alert reports the stall; it does not end it"


def test_a_fresh_hold_is_silent(tmp_path, monkeypatch, capsys):
    """The counterpart: a hold inside the window is normal operation, not an incident.
    Without this, the STALLED line could fire on every held episode and mean nothing."""
    v, _ = _gated(tmp_path, monkeypatch)
    monkeypatch.setattr(mux, "REVIEW_GATE_SHOWS", ["Gated Show"])
    monkeypatch.setattr(mux, "REVIEW_GATE_STALE_DAYS", 7.0)

    assert mux.process(v, apply=False) == "held-for-review"
    assert "STALLED" not in capsys.readouterr().out


def test_the_sweep_summary_carries_the_held_count(tmp_path, monkeypatch, capsys):
    """A backlog has to be countable from the sweep's own output, or a gated show silently
    stops producing episodes and nothing says why. process() returns a distinct status, so
    main()'s existing counts dict carries it with no new plumbing."""
    v, _ = _gated(tmp_path, monkeypatch)
    monkeypatch.setattr(mux, "REVIEW_GATE_SHOWS", ["Gated Show"])

    mux.main([v])
    out = capsys.readouterr().out

    assert "held-for-review" in out and "SUMMARY" in out


def test_an_already_muxed_episode_reports_already_muxed_not_held(tmp_path, monkeypatch):
    """The gate sits AFTER the stamp check, and this is what says so.

    The plan sketched the reverse order. An episode that already shipped cannot be held
    back: reporting a hold for it would inflate the backlog with episodes no review can
    affect, and would hide "already-muxed" behind a status the operator is meant to act on.
    Added because a mutation that moved the gate above the stamp check passed the whole
    suite -- a design decision taken deliberately and pinned by nothing."""
    v, _ = _gated(tmp_path, monkeypatch)
    monkeypatch.setattr(mux, "REVIEW_GATE_SHOWS", ["Gated Show"])
    mux.write_stamp(str(tmp_path / ("ep" + mux.STAMP_SUFFIX)), v)

    assert mux.process(v, apply=False) == "already-muxed"


def test_an_opted_in_operator_is_told_when_a_show_cannot_be_resolved(tmp_path, monkeypatch, capsys):
    """Listing a show whose glossary is missing or misnamed turns the gate OFF in silence.

    `show_for` returns "" when no glossary ancestor matches, "" is never in
    REVIEW_GATE_SHOWS, and the episode muxes exactly as if the operator had never opted in.
    They would believe unreviewed repairs were being held while every one of them shipped.
    Only fires when the operator HAS opted in, so an install with the gate off stays silent.
    Same failure class the sprint-005 review found in review_apply's sweep."""
    v, _ = _gated(tmp_path, monkeypatch)
    monkeypatch.setattr(mux, "show_for", lambda p: "")
    monkeypatch.setattr(mux, "REVIEW_GATE_SHOWS", ["Gated Show"])
    monkeypatch.setattr(mux, "_warned_unresolved", set())

    assert mux.process(v, apply=False) == "plan", "it still muxes -- the gate genuinely is off"
    assert "cannot resolve a show" in capsys.readouterr().out.lower()


def test_the_unresolved_warning_is_not_repeated_per_episode(tmp_path, monkeypatch, capsys):
    """A whole season of a misconfigured show would otherwise print one line per episode
    every sweep, which is how a real warning becomes background noise."""
    v, _ = _gated(tmp_path, monkeypatch)
    monkeypatch.setattr(mux, "show_for", lambda p: "")
    monkeypatch.setattr(mux, "REVIEW_GATE_SHOWS", ["Gated Show"])
    monkeypatch.setattr(mux, "_warned_unresolved", set())

    mux.process(v, apply=False)
    capsys.readouterr()
    mux.process(v, apply=False)

    assert "cannot resolve a show" not in capsys.readouterr().out.lower()


def test_a_listed_show_that_never_matches_anything_is_reported(tmp_path, monkeypatch, capsys):
    """REVIEW_GATE_SHOWS must carry the DIRECTORY BASENAME, not the show's common name.

    decisions.show_for resolves to the directory basename on purpose -- "Cowboy Bebop (1998)
    {tvdb-76885}", not gloss["show"] == "Cowboy Bebop" -- and that distinction already cost
    one design bug in sprint 002. An operator naturally writes the display name. show_for
    then returns a NON-empty string that simply is not in the list, so the earlier
    "cannot resolve a show" warning does not fire, every episode ships unreviewed, and the
    operator believes the gate is holding them."""
    v, _ = _gated(tmp_path, monkeypatch)
    monkeypatch.setattr(mux, "show_for", lambda p: "Cowboy Bebop (1998) {tvdb-76885}")
    monkeypatch.setattr(mux, "REVIEW_GATE_SHOWS", ["Cowboy Bebop"])

    mux.main([v])
    out = capsys.readouterr().out

    assert "never matched" in out.lower(), "a gate that matches nothing must say so"
    assert "Cowboy Bebop (1998) {tvdb-76885}" in out, "and name what it DID see, so the fix is obvious"


def test_a_queued_line_that_already_has_a_verdict_does_not_hold_the_episode(tmp_path, monkeypatch):
    """`unresolved.resolve()` and `decisions.record()` are two independent write paths.

    The one that stops repair re-queueing a line is the DECISION (repair.py consults the
    store); the one the queue's own --review CLI writes is the RESOLVED flag. If the gate
    trusted only the flag, a line settled by a verdict -- recorded by hand, by a future
    sync, or by a server whose resolve() write failed -- would hold the episode forever
    while the pipeline itself considered it decided. The verdict is the authority."""
    import decisions as dec

    v, stem = _gated(tmp_path, monkeypatch)
    monkeypatch.setattr(mux, "REVIEW_GATE_SHOWS", ["Gated Show"])
    assert mux.process(v, apply=False) == "held-for-review"

    store = dec.record({}, "asr 0", "fix 0", "accept")
    monkeypatch.setattr(mux, "decisions_for", lambda p: (store, "Gated Show"))

    assert mux.process(v, apply=False) == "plan", "a decided line is settled however it was settled"


def _conf(stem, texts):
    """The episode's current conf.json -- the ASR text of each card."""
    import json as _j

    with open(stem + ".dubtitles.conf.json", "w") as f:
        _j.dump([{"start": i * 2.0, "end": i * 2.0 + 2.0, "text": t} for i, t in enumerate(texts)], f)


def test_an_entry_orphaned_by_a_version_bump_does_not_hold_the_episode(tmp_path, monkeypatch):
    """The queue is NOT in generate.SIDECAR_SUFFIXES, so park_stale_sidecars leaves it in
    place across a TRANSCRIBE_VERSION/TEXT_VERSION bump. After a re-transcription its
    entries can describe text that no longer appears anywhere in the episode. Nothing will
    ever re-queue those lines, so nothing will ever resolve them, and with the gate on they
    hold the episode forever.

    Owner's decision 2026-08-27: keep the history (it is the record of what a human already
    judged, and the input to the later accept_repair tightening) and have the gate ignore
    the orphans. The second half is what stops this passing on a gate that never holds."""
    v, stem = _gated(tmp_path, monkeypatch, entries=0)
    import unresolved

    monkeypatch.setattr(mux, "REVIEW_GATE_SHOWS", ["Gated Show"])
    unresolved.record(stem, "repair_applied", "accepted", original_text="a line from the OLD transcript", proposed_text="x")
    _conf(stem, ["a line the current transcript actually has"])
    assert mux.process(v, apply=False) == "plan", "an orphan must not hold the episode"

    unresolved.record(
        stem, "repair_applied", "accepted", original_text="a line the current transcript actually has", proposed_text="y"
    )
    assert mux.process(v, apply=False) == "held-for-review", "a live entry still holds it"


def test_matching_a_live_entry_ignores_case_and_whitespace(tmp_path, monkeypatch):
    """Normalised with decisions.key, the same function the store keys on. A raw string
    compare would orphan a live entry over a doubled space and release it silently."""
    v, stem = _gated(tmp_path, monkeypatch, entries=0)
    import unresolved

    monkeypatch.setattr(mux, "REVIEW_GATE_SHOWS", ["Gated Show"])
    unresolved.record(stem, "repair_applied", "accepted", original_text="  I saw   SPONDUM ", proposed_text="z")
    _conf(stem, ["I saw spondum"])

    assert mux.process(v, apply=False) == "held-for-review"


def test_an_unreadable_conf_json_holds_everything(tmp_path, monkeypatch):
    """Fails CLOSED. Without conf.json the gate cannot tell an orphan from a live entry, and
    the alternative to holding is releasing unreviewed repairs -- the failure this whole
    spec exists to prevent. A sidecar present with no conf.json is an anomaly, and the
    STALLED alert is what surfaces it."""
    v, _ = _gated(tmp_path, monkeypatch)  # queue written, no conf.json at all
    monkeypatch.setattr(mux, "REVIEW_GATE_SHOWS", ["Gated Show"])

    assert mux.process(v, apply=False) == "held-for-review"


def test_process_records_signs_regression_refusal_as_mux_build_error(tmp_path, monkeypatch):
    """A refused SRT fallback must be observable as a mux-stage build failure."""
    import common

    monkeypatch.setattr(common, "OUTPUT_ROOT", "")
    v = tmp_path / "ep.mkv"
    v.write_bytes(b"x" * 100)
    stem = str(tmp_path / "ep")
    (tmp_path / ("ep" + mux.SRT_SUFFIX)).write_text("1\n00:00:00,000 --> 00:00:01,000\nhi\n")
    common.write_stage(stem, "signs", "no-video")
    monkeypatch.setattr(mux, "identify", lambda p: {"tracks": [aud(0, "eng")]})

    assert mux.process(str(v), apply=True) == "signs-regression-refused"
    record = common.read_stages(stem).get("mux", {})
    assert record.get("outcome") == "build-error"
    assert "signs-regression-refused" in record.get("detail", "")
    assert common.failed_stage(stem) == "mux"


def test_process_records_unexpected_mux_exception_as_crashed(tmp_path, monkeypatch):
    """An unexpected mux exception must be returned, sanitized, and recorded as crashed."""
    import common

    monkeypatch.setattr(common, "OUTPUT_ROOT", "")
    v = _muxable(tmp_path, monkeypatch, [aud(0, "eng")])
    stem = os.path.splitext(v)[0]
    sensitive_path = "/srv/private/anime/Episode 01.mkv"
    sensitive_message = "authorization=secret-token"

    def boom(cmd, **kw):
        raise RuntimeError(f"mkvmerge rejected {sensitive_path}: {sensitive_message}")

    monkeypatch.setattr(mux.subprocess, "run", boom)

    try:
        result = mux.process(v, apply=True)
    except ValueError as exc:
        raise AssertionError("mux must not raise ValueError for an unexpected exception") from exc

    assert result == "error"
    record = common.read_stages(stem).get("mux", {})
    assert record.get("outcome") == "crashed"
    detail = record.get("detail", "")
    assert sensitive_path not in detail
    assert sensitive_message not in detail
    assert common.failed_stage(stem) == "mux"


def test_process_post_stamp_cleanup_failure_still_records_ok(tmp_path, monkeypatch):
    """Once the stamp is written the episode is done: a failing mux.log write must not
    turn into a crashed record (the next sweep returns already-muxed before it could
    ever clear it, leaving merge_pass.sh counting a failed stage forever)."""
    import common

    monkeypatch.setattr(common, "OUTPUT_ROOT", "")
    v = _muxable(tmp_path, monkeypatch, [aud(0, "eng")])
    stem = os.path.splitext(v)[0]
    monkeypatch.setattr(mux.subprocess, "run", lambda cmd, **kw: None)
    monkeypatch.setattr(mux, "verify", lambda orig, out: "ok")
    monkeypatch.setattr(mux.os, "chown", lambda *a, **kw: None)
    monkeypatch.setattr(mux, "_finalize", lambda out, final, **kw: None)
    monkeypatch.setattr(mux, "write_stamp", lambda *a, **kw: None)
    real_open = open

    def flaky_open(path, *a, **kw):
        if str(path).endswith(".dubtitles.mux.log"):
            raise OSError("read-only filesystem")
        return real_open(path, *a, **kw)

    monkeypatch.setattr(mux, "open", flaky_open, raising=False)

    assert mux.process(v, apply=True) == "muxed"
    assert common.read_stages(stem)["mux"]["outcome"] == "ok"
    assert common.failed_stage(stem) is None


def test_samefile_file_not_found_without_final_keeps_orig(tmp_path, monkeypatch, capsys):
    """samefile raising FileNotFoundError means the final could not be compared (here it is
    absent after a no-op finalize): never remove orig without the final file existing, and
    log the same warning as any other failed comparison so the leftover copy is explainable."""
    import common

    monkeypatch.setattr(common, "OUTPUT_ROOT", "")
    v = tmp_path / "ep.mp4"
    v.write_bytes(b"x" * 100)
    (tmp_path / ("ep" + mux.SRT_SUFFIX)).write_text("1\n00:00:00,000 --> 00:00:01,000\nhi\n")
    common.write_pending(str(tmp_path / "ep"), str(v))
    monkeypatch.setattr(mux, "identify", lambda p: {"tracks": [aud(0, "eng")]})
    monkeypatch.setattr(mux.subprocess, "run", lambda cmd, **kw: None)
    monkeypatch.setattr(mux, "verify", lambda orig, out: "ok")
    monkeypatch.setattr(mux.os, "chown", lambda *a, **kw: None)
    monkeypatch.setattr(mux, "_finalize", lambda out, final, **kw: None)
    monkeypatch.setattr(mux, "write_stamp", lambda *a, **kw: None)

    assert mux.process(str(v), apply=True) == "muxed"
    assert v.exists(), "orig must stay when final is absent"
    assert not (tmp_path / "ep.mkv").exists()
    out = capsys.readouterr().out
    assert "WARNING" in out and "ep.mp4" in out and "ep.mkv" in out and "No such file" in out


def test_process_orig_removal_failure_still_removes_sidecars(tmp_path, monkeypatch):
    """mp4->mkv: if dropping the OLD .mp4 link fails, the sidecar removals and mux.log
    write that follow must still run, and the stage must record ok."""
    import common

    monkeypatch.setattr(common, "OUTPUT_ROOT", "")
    v = tmp_path / "ep.mp4"
    v.write_bytes(b"x" * 100)
    ass = tmp_path / ("ep" + mux.ASS_SUFFIX)
    srt = tmp_path / ("ep" + mux.SRT_SUFFIX)
    ass.write_text("[Script Info]\n")
    srt.write_text("1\n00:00:00,000 --> 00:00:01,000\nhi\n")
    common.write_pending(str(tmp_path / "ep"), str(v))
    stem = str(tmp_path / "ep")
    monkeypatch.setattr(mux, "identify", lambda p: {"tracks": [aud(0, "eng")]})
    monkeypatch.setattr(mux.subprocess, "run", lambda cmd, **kw: None)
    monkeypatch.setattr(mux, "verify", lambda orig, out: "ok")
    monkeypatch.setattr(mux.os, "chown", lambda *a, **kw: None)
    monkeypatch.setattr(mux, "_finalize", lambda out, final, **kw: None)
    monkeypatch.setattr(mux, "write_stamp", lambda *a, **kw: None)
    real_remove = os.remove

    def flaky_remove(path, *a, **kw):
        if os.path.abspath(path) == os.path.abspath(str(v)):
            raise OSError("permission denied")
        return real_remove(path, *a, **kw)

    monkeypatch.setattr(mux.os, "remove", flaky_remove)

    assert mux.process(str(v), apply=True) == "muxed"
    assert common.read_stages(stem)["mux"]["outcome"] == "ok"
    assert common.failed_stage(stem) is None
    assert not ass.exists() and not srt.exists()


def test_process_post_stamp_cleanup_removes_a_stale_ass_part(tmp_path, monkeypatch):
    """A SIGKILL during dub_signs_merge's install leaves <ep>.eng.dubtitles.ass.part behind.
    Nothing else ever reads or removes it, so the mux cleanup that drops the sidecars takes it too."""
    import common

    monkeypatch.setattr(common, "OUTPUT_ROOT", "")
    v = tmp_path / "ep.mp4"
    v.write_bytes(b"x" * 100)
    ass = tmp_path / ("ep" + mux.ASS_SUFFIX)
    part = tmp_path / ("ep" + mux.ASS_SUFFIX + ".part")
    ass.write_text("[Script Info]\n")
    part.write_text("half-written")
    common.write_pending(str(tmp_path / "ep"), str(v))
    monkeypatch.setattr(mux, "identify", lambda p: {"tracks": [aud(0, "eng")]})
    monkeypatch.setattr(mux.subprocess, "run", lambda cmd, **kw: None)
    monkeypatch.setattr(mux, "verify", lambda orig, out: "ok")
    monkeypatch.setattr(mux.os, "chown", lambda *a, **kw: None)
    monkeypatch.setattr(mux, "_finalize", lambda out, final, **kw: None)
    monkeypatch.setattr(mux, "write_stamp", lambda *a, **kw: None)

    assert mux.process(str(v), apply=True) == "muxed"
    assert not ass.exists()
    assert not part.exists()


# --- phase 28 F2: an unmeasurable duration must refuse, never pass -----------------------------------------------------


@pytest.mark.parametrize("orig_s,out_s", [(0.0, 0.0), (5.0, 0.0), (0.0, 5.0), (float("nan"), 5.0), (5.0, float("inf"))])
def test_verify_refuses_when_either_duration_cannot_be_measured(monkeypatch, orig_s, out_s):
    """ffprobe missing or failing makes video_duration() 0.0 for BOTH files; abs(0 - 0) <= DUR_TOL used to pass and a truncated
    remux replaced the full episode. Finite, positive measurements of both videos are required."""
    monkeypatch.setattr(mux, "identify", lambda p: _ok_info())
    monkeypatch.setattr(mux, "video_duration", lambda p: orig_s if p == "orig.mkv" else out_s)
    assert mux.verify("orig.mkv", "out.mkv") == "duration-unmeasurable"


def test_verify_refuses_a_truncated_output_when_every_ffprobe_call_fails(monkeypatch):
    monkeypatch.setattr(mux, "identify", lambda p: _ok_info())
    monkeypatch.setattr(mux.subprocess, "run", lambda *a, **k: (_ for _ in ()).throw(FileNotFoundError("no ffprobe")))
    assert mux.verify("full.mkv", "truncated.mkv") == "duration-unmeasurable"


def test_two_concurrent_mux_calls_never_write_same_temp_path(tmp_path):
    import subprocess

    stem = str(tmp_path / "ep")
    cmd = ["python3", "-c", "import mux, sys; print(mux.temp_path(sys.argv[1]))", stem]
    p1 = subprocess.Popen(cmd, stdout=subprocess.PIPE, text=True)
    p2 = subprocess.Popen(cmd, stdout=subprocess.PIPE, text=True)
    out1, _ = p1.communicate()
    out2, _ = p2.communicate()
    assert p1.returncode == 0
    assert p2.returncode == 0
    path1 = out1.strip()
    path2 = out2.strip()
    assert path1 != path2
    assert path1.endswith(".muxtmp.mkv")
    assert path2.endswith(".muxtmp.mkv")
    assert path1.startswith(stem + ".")
    assert path2.startswith(stem + ".")


def test_source_changed_mid_mux_is_not_overwritten(tmp_path, monkeypatch, capsys):
    v, stem = _real_stamp_setup(tmp_path, monkeypatch)
    initial_bytes = b"original-bytes-at-start"
    v.write_bytes(initial_bytes)
    common.write_pending(stem, str(v))
    modified_bytes = b"modified-video-bytes-by-another-process"

    def mutate_during_mkvmerge(cmd, **kw):
        out_path = cmd[cmd.index("-o") + 1]
        with open(out_path, "wb") as f:
            f.write(b"muxed-complete-payload")
        v.write_bytes(modified_bytes)

    monkeypatch.setattr(mux.subprocess, "run", mutate_during_mkvmerge)

    assert mux.process(str(v), apply=True) == "refused"
    assert v.read_bytes() == modified_bytes
    assert not list(tmp_path.glob("*.muxtmp.mkv"))
    assert not (tmp_path / ("ep" + mux.STAMP_SUFFIX)).exists()
    out = capsys.readouterr().out
    assert "changed during mux" in out or "changed" in out


def test_two_concurrent_mux_runs_loser_returns_already_muxed(tmp_path, monkeypatch):
    import common

    v, stem = _real_stamp_setup(tmp_path, monkeypatch)

    first_call = True

    def simulate_concurrent_winner(cmd, **kw):
        nonlocal first_call
        out_path = cmd[cmd.index("-o") + 1]
        with open(out_path, "wb") as f:
            f.write(b"muxed-complete-payload")
        if first_call:
            first_call = False
            # Simulate a concurrent winner completing during this run's mkvmerge
            v.write_bytes(b"winner-muxed-payload")
            stamp_path = stem + mux.STAMP_SUFFIX
            mux.write_stamp(stamp_path, str(v))
            common.write_stage(stem, "mux", "ok")

    monkeypatch.setattr(mux.subprocess, "run", simulate_concurrent_winner)

    outcome = mux.process(str(v), apply=True)
    assert outcome == "already-muxed"
    assert common.read_stages(stem)["mux"]["outcome"] == "ok"
    assert mux.stamp_valid(mux.read_stamp(stem + mux.STAMP_SUFFIX), str(v))


def test_two_concurrent_mux_runs_both_outcomes_muxed_and_already_muxed(tmp_path, monkeypatch):
    import concurrent.futures
    import threading
    import time

    import common

    v, stem = _real_stamp_setup(tmp_path, monkeypatch)
    lock = threading.Lock()
    order = []
    second_started = threading.Event()

    def slow_mkvmerge(cmd, **kw):
        out_path = cmd[cmd.index("-o") + 1]
        with open(out_path, "wb") as f:
            f.write(b"muxed-complete-payload")
        with lock:
            order.append(out_path)
            is_first = len(order) == 1
        if is_first:
            second_started.wait(timeout=2.0)
            time.sleep(0.05)
        else:
            second_started.set()

    monkeypatch.setattr(mux.subprocess, "run", slow_mkvmerge)

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
        f1 = ex.submit(mux.process, str(v), True)
        f2 = ex.submit(mux.process, str(v), True)
        outs = {f1.result(), f2.result()}

    assert outs == {"muxed", "already-muxed"}
    assert common.read_stages(stem)["mux"]["outcome"] == "ok"
    assert mux.stamp_valid(mux.read_stamp(stem + mux.STAMP_SUFFIX), str(v))


def test_race_interleaving_second_check_keeps_winner_stamp(tmp_path, monkeypatch):
    import common

    v, stem = _real_stamp_setup(tmp_path, monkeypatch)
    stem_b, stamp_path_b = stem, stem + mux.STAMP_SUFFIX
    real_write_stamp = mux.write_stamp
    calls = {"count": 0}

    def hooked_write_stamp(stamp_path, out_path, **kw):
        calls["count"] += 1
        res = real_write_stamp(stamp_path, out_path, **kw)
        if calls["count"] == 1:
            mux._IDENTIFY_CACHE.clear()
            # B's pre-rename stamp describes B's temp output, not the original, and is the newest file here. Run A is a
            # separate pass that arrived with fresh work, so give it a subtitle newer than that stamp.
            later = os.path.getmtime(stamp_path_b) + 10
            os.utime(stem_b + mux.SRT_SUFFIX, (later, later))
            # Run A to completion while B is inside write_stamp
            outcome_a = mux.process(str(v), apply=True)
            assert outcome_a == "muxed"
        return res

    monkeypatch.setattr(mux, "write_stamp", hooked_write_stamp)

    outcome_b = mux.process(str(v), apply=True)
    assert outcome_b == "already-muxed"
    stamp_path = stem + mux.STAMP_SUFFIX
    assert os.path.exists(stamp_path)
    assert mux.stamp_valid(mux.read_stamp(stamp_path), str(v))
    assert common.read_stages(stem)["mux"]["outcome"] == "ok"


def test_process_cleans_up_old_unique_temps_for_stem(tmp_path, monkeypatch):
    import time

    v, stem = _real_stamp_setup(tmp_path, monkeypatch)
    now = time.time()
    seven_hours_ago = now - 7 * 3600
    one_hour_ago = now - 1 * 3600

    old_temp = tmp_path / "ep.1234.abcdef12.muxtmp.mkv"
    old_temp.write_bytes(b"old-partial")
    os.utime(old_temp, (seven_hours_ago, seven_hours_ago))

    fresh_temp = tmp_path / "ep.5678.12345678.muxtmp.mkv"
    fresh_temp.write_bytes(b"fresh-in-progress")
    os.utime(fresh_temp, (one_hour_ago, one_hour_ago))

    other_temp = tmp_path / "other_ep.9999.deadbeef.muxtmp.mkv"
    other_temp.write_bytes(b"other-old")
    os.utime(other_temp, (seven_hours_ago, seven_hours_ago))

    unrelated = tmp_path / "notes.txt"
    unrelated.write_text("hello")

    mux.process(str(v), apply=True)

    assert not old_temp.exists(), "old temp of same stem must be removed"
    assert fresh_temp.exists(), "fresh temp of same stem must be kept"
    assert other_temp.exists(), "temp of another stem must be kept"
    assert unrelated.exists(), "unrelated file must be kept"


def test_process_keeps_old_unique_temp_when_recovery_marker_exists(tmp_path, monkeypatch):
    import time

    v, stem = _real_stamp_setup(tmp_path, monkeypatch)
    seven_hours_ago = time.time() - 7 * 3600

    rec_temp = tmp_path / "ep.1234.abcdef12.muxtmp.mkv"
    rec_temp.write_bytes(b"recovered-bytes")
    os.utime(rec_temp, (seven_hours_ago, seven_hours_ago))

    marker = tmp_path / ("ep" + mux.RECOVERY_SUFFIX)
    marker.write_text("{}")

    mux.process(str(v), apply=True)

    assert rec_temp.exists(), "temp with recovery marker must be kept"


def test_source_unchanged_boundary_and_tolerance(tmp_path):
    f = tmp_path / "video.mkv"
    f.write_bytes(b"initial-payload-123")
    st0 = os.stat(f)

    # 1. Exact match => unchanged
    assert mux._source_unchanged(str(f), st0) is True

    # 2. mtime jitter of 0.4 s => unchanged
    os.utime(f, (st0.st_atime, st0.st_mtime + 0.4))
    assert mux._source_unchanged(str(f), st0) is True

    # 3. touched file (mtime +5 s) => changed
    os.utime(f, (st0.st_atime, st0.st_mtime + 5.0))
    assert mux._source_unchanged(str(f), st0) is False

    # Reset mtime
    os.utime(f, (st0.st_atime, st0.st_mtime))

    # 4. size change => changed
    f.write_bytes(b"longer-initial-payload-123456")
    os.utime(f, (st0.st_atime, st0.st_mtime))
    assert mux._source_unchanged(str(f), st0) is False


def test_source_unchanged_same_size_same_mtime_replacement_is_accepted_blind_spot(tmp_path):
    f = tmp_path / "video.mkv"
    f.write_bytes(b"initial-payload-123")
    st0 = os.stat(f)

    # Replaced with different inode, same size and same mtime
    replacement = tmp_path / "replacement.mkv"
    replacement.write_bytes(b"initial-payload-123")
    os.utime(replacement, (st0.st_atime, st0.st_mtime))
    os.replace(replacement, f)

    st1 = os.stat(f)
    assert st1.st_ino != st0.st_ino  # inode changed

    # Inode/device are dropped, so this is an accepted blind spot (considered unchanged)
    assert mux._source_unchanged(str(f), st0) is True


# --- #373: muxing ep.mp4 must not replace an unrelated ep.mkv ----------------------------------------------------------


def test_mp4_mux_refuses_to_replace_a_different_mkv(tmp_path, monkeypatch):
    v, stem = _real_stamp_setup(tmp_path, monkeypatch, name="ep.mp4")
    other = tmp_path / "ep.mkv"
    other.write_bytes(b"an unrelated episode")

    assert mux.process(str(v), apply=True) == "refused"
    assert v.read_bytes() == b"original-bytes"
    assert other.read_bytes() == b"an unrelated episode"
    assert common.read_stages(stem)["mux"] == {**common.read_stages(stem)["mux"], "outcome": "refused", "detail": "target-exists"}
    assert not os.path.exists(stem + mux.STAMP_SUFFIX)


@pytest.mark.parametrize("record", ["pending-marker", "stamp"])
def test_mp4_mux_refuses_when_the_mkv_owns_the_shared_record(tmp_path, monkeypatch, record):
    v, stem = _real_stamp_setup(tmp_path, monkeypatch, name="ep.mp4")
    other = tmp_path / "ep.mkv"
    other.write_bytes(b"an unrelated episode")
    if record == "pending-marker":
        common.write_pending(stem, str(other))
    else:
        common.write_stamp(stem + mux.STAMP_SUFFIX, str(other))

    assert mux.process(str(v), apply=True) == "refused"
    assert v.read_bytes() == b"original-bytes"
    assert other.read_bytes() == b"an unrelated episode"
    assert os.path.exists(stem + mux.STAMP_SUFFIX) == (record == "stamp")


def test_mp4_mux_dry_run_reports_the_refusal_and_writes_nothing(tmp_path, monkeypatch):
    v, stem = _real_stamp_setup(tmp_path, monkeypatch, name="ep.mp4")
    (tmp_path / "ep.mkv").write_bytes(b"an unrelated episode")

    assert mux.process(str(v), apply=False) == "refused"
    assert "mux" not in common.read_stages(stem)


def test_mp4_mux_refuses_an_mkv_that_appeared_during_the_mux(tmp_path, monkeypatch):
    v, stem = _real_stamp_setup(tmp_path, monkeypatch, name="ep.mp4")
    other = tmp_path / "ep.mkv"

    def mux_while_a_download_lands(cmd, **kw):
        with open(cmd[cmd.index("-o") + 1], "wb") as f:
            f.write(b"muxed")
        other.write_bytes(b"a new download")

    monkeypatch.setattr(mux.subprocess, "run", mux_while_a_download_lands)

    assert mux.process(str(v), apply=True) == "refused"
    assert v.read_bytes() == b"original-bytes"
    assert other.read_bytes() == b"a new download"
    assert not os.path.exists(stem + mux.STAMP_SUFFIX)
    assert not list(tmp_path.glob("ep*.muxtmp.mkv"))


def test_mp4_mux_with_no_mkv_beside_it_still_muxes(tmp_path, monkeypatch):
    v, _stem = _real_stamp_setup(tmp_path, monkeypatch, name="ep.mp4")

    assert mux.process(str(v), apply=True) == "muxed"
    assert (tmp_path / "ep.mkv").read_bytes() == b"muxed-complete-payload"
    assert not v.exists()
