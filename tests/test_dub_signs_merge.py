"""Unit tests for dub_signs_merge.py: keep_event() classifier + build() layer ordering."""

import os
import shutil
import struct
import subprocess

import pysubs2
import pytest

import common
import dub_signs_merge as dsm


def ev(text="hello", style="Default"):
    return pysubs2.SSAEvent(text=text, style=style)


# --- keep_event() matrix -----------------------------------------------------


def test_keep_event_drops_plain_dialogue():
    assert not dsm.keep_event(ev(text="Just talking.", style="Main"))


def test_keep_event_keeps_karaoke():
    # neutral style ("Text") so only the \k tag drives the keep decision
    assert dsm.keep_event(ev(text=r"{\k30}ka{\k30}ra{\k30}o{\k30}ke", style="Text"))


def test_keep_event_keeps_positioned():
    # neutral style ("Text") so only the \pos tag drives the keep decision
    assert dsm.keep_event(ev(text=r"{\pos(100,200)}Sign text", style="Text"))


def test_keep_event_keeps_drawing_p1():
    assert dsm.keep_event(ev(text=r"{\p1}m 0 0 l 100 0 100 100 0 100{\p0}", style="Text"))


def test_keep_event_keeps_drawing_clip():
    assert dsm.keep_event(ev(text=r"{\clip(0,0,100,100)}clipped sign", style="Text"))


def test_keep_event_keeps_animated_transform():
    assert dsm.keep_event(ev(text=r"{\t(0,500,\fscx120\fscy120)}growing sign", style="Text"))


def test_keep_event_keeps_animated_fade():
    assert dsm.keep_event(ev(text=r"{\fade(255,0,0,0,500,1000,1500)}fading sign", style="Text"))


def test_keep_event_keeps_the_fansub_translation_style():
    # Reversed 2026-09-02 (.procoder/todo/20260830-drop-transcribed-song-lyrics-restore-
    # fansub-translation.md): a "Song Translation" style used to be dropped on the
    # assumption whisper's transcribed lyrics would replace it, which only holds if the
    # dub re-sings the song in English. On a Japanese-sung opening nothing replaces it, and
    # what lands instead is hallucination -- so the fansub's own translation is kept now,
    # and build() drops the whisper cards over that span instead (see _song_spans tests).
    assert dsm.keep_event(ev(text=r"{\k30}some{\k30}translated{\k30}lyrics", style="Song Translation"))


def test_keep_event_keeps_song_family_kanji_and_english_siblings():
    # Real style names from SAO's own wiki: the Romaji sibling already matched KEEP_STYLE's
    # "romaji", but Kanji/Japanese/English siblings matched nothing and fell through to
    # "assume dialogue, drop" -- half of each song's on-screen text silently missing.
    assert dsm.keep_event(ev(text="karaoke text", style="Opening-Kanji-L1"))
    assert dsm.keep_event(ev(text="karaoke text", style="ED1-Japanese"))
    assert dsm.keep_event(ev(text="karaoke text", style="ED1-English"))


def test_keep_event_song_family_beats_weak_drop_guess():
    # "ED1-Default" isn't a real observed style name, but it exercises the same precedence
    # bug WEAK_DROP_STYLE's "default" guess caused elsewhere: an unambiguous song-family
    # prefix must win over a style-name guess, the same way an unambiguous tag already does.
    assert dsm.keep_event(ev(text="plain lyric, no tags", style="ED1-Default"))


def test_keep_event_keeps_positioned_sign_even_on_a_style_named_default():
    # Real bug, MARRIAGETOXIN S01E01: the release's OWN signs/songs track uses "Default"
    # as its style name (many groups do -- it isn't reserved for dialogue). DROP_STYLE's
    # generic dialogue-name guess ("default") used to fire unconditionally and drop the
    # event before its \pos tag was ever checked -- 15 of 16 real signs in that episode
    # all silently vanished. A style-name GUESS must yield to an unambiguous tag signal.
    assert dsm.keep_event(ev(text=r"{\pos(100,200)}Sign text", style="Default"))


def test_keep_event_still_drops_untagged_plain_text_on_a_weak_drop_style():
    # The residual, ACCEPTED gap: with no tag signal at all, an ambiguous style name still
    # falls back to "assume dialogue" -- there is nothing else to disambiguate it on.
    assert not dsm.keep_event(ev(text="Just a caption, no tags.", style="Default"))


# --- layer ordering in build() -----------------------------------------------


def test_layer_ordering_dub_below_signs(tmp_path, monkeypatch):
    base = pysubs2.SSAFile()
    base.styles["Sign"] = pysubs2.SSAStyle()
    base.styles["Song"] = pysubs2.SSAStyle()

    sign_low = pysubs2.SSAEvent(start=0, end=1000, style="Sign", text="low sign", layer=0)
    sign_high = pysubs2.SSAEvent(start=0, end=1000, style="Song", text="high sign", layer=1)
    base.events = [sign_low, sign_high]

    dub_srt = tmp_path / "dub.srt"
    dub_srt.write_text(
        "1\n00:00:00,000 --> 00:00:01,000\nDub line\n\n",
        encoding="utf-8",
    )

    def fake_signs_sub_streams(video, langs):
        return [0]

    def fake_extract(video, idx, out_path):
        base.save(out_path)
        return True

    monkeypatch.setattr(dsm, "signs_sub_streams", fake_signs_sub_streams)
    monkeypatch.setattr(dsm, "extract", fake_extract)

    out_ass = str(tmp_path / "out.ass")
    status, signs, dub = dsm.build("fake-video.mkv", str(dub_srt), out_ass)

    assert status == "ok"
    result = pysubs2.load(out_ass)

    dub_events = [e for e in result.events if e.style == "Dubtitles"]
    sign_events = [e for e in result.events if e.style != "Dubtitles"]

    assert dub_events, "expected at least one Dubtitles event"
    assert all(e.layer == 0 for e in dub_events)
    assert all(e.layer >= 1 for e in sign_events)

    # relative order between the two signs (originally layer 0 and layer 1) is preserved
    low_after = next(e for e in sign_events if e.plaintext.strip() == "low sign")
    high_after = next(e for e in sign_events if e.plaintext.strip() == "high sign")
    assert low_after.layer == 1
    assert high_after.layer == 2
    assert low_after.layer < high_after.layer


# --- V2 C10: chown failures are logged, not silently swallowed -------------------------


def test_process_one_logs_chown_failure_instead_of_swallowing(tmp_path, monkeypatch, capsys):
    srt = str(tmp_path / ("ep" + dsm.SUFFIX))
    open(srt, "w").close()
    monkeypatch.setattr(dsm, "find_video", lambda stem: str(tmp_path / "ep.mkv"))
    # build() now writes to a temp path that process_one installs; the stub must write it too
    monkeypatch.setattr(dsm, "build", lambda video, srt, out_ass: open(out_ass, "w").close() or ("ok", 0, 1))

    def _boom(*a, **kw):
        raise OSError("Operation not permitted")

    monkeypatch.setattr(dsm.os, "chown", _boom)

    assert dsm.process_one(srt) == "merged"  # chown failure must not abort the episode
    assert "chown failed for" in capsys.readouterr().out


# --- [S-6] process_one() writes a matching stage record on every return path --


def test_process_one_no_video_writes_matching_stage_record(tmp_path, monkeypatch):
    common.OUTPUT_ROOT = ""
    srt = str(tmp_path / ("ep" + dsm.SUFFIX))
    open(srt, "w").close()
    stem = srt[: -len(dsm.SUFFIX)]
    monkeypatch.setattr(dsm, "find_video", lambda s: None)

    assert dsm.process_one(srt) == "no-video"
    assert common.read_stages(stem)["signs"]["outcome"] == "no-video"


def test_process_one_build_error_writes_matching_stage_record(tmp_path, monkeypatch):
    common.OUTPUT_ROOT = ""
    srt = str(tmp_path / ("ep" + dsm.SUFFIX))
    open(srt, "w").close()
    stem = srt[: -len(dsm.SUFFIX)]
    monkeypatch.setattr(dsm, "find_video", lambda s: str(tmp_path / "ep.mkv"))

    def boom(video, dub_srt, out_ass):
        raise RuntimeError("forced build error")

    monkeypatch.setattr(dsm, "build", boom)

    assert dsm.process_one(srt) == "build-error"
    assert common.read_stages(stem)["signs"]["outcome"] == "build-error"


def test_process_one_no_signs_writes_ok_stage_record(tmp_path, monkeypatch):
    """A genuinely signs-free episode is a PASS, not a failure -- recorded as "ok" with
    detail "no-signs" so the mux signs-regression guard (S-8) never confuses it with a
    real build failure."""
    common.OUTPUT_ROOT = ""
    srt = str(tmp_path / ("ep" + dsm.SUFFIX))
    open(srt, "w").close()
    stem = srt[: -len(dsm.SUFFIX)]
    monkeypatch.setattr(dsm, "find_video", lambda s: str(tmp_path / "ep.mkv"))
    monkeypatch.setattr(dsm, "build", lambda video, dub_srt, out_ass: ("no-signs", 0, 0))

    assert dsm.process_one(srt) == "no-signs"
    rec = common.read_stages(stem)["signs"]
    assert rec["outcome"] == "ok"
    assert rec["detail"] == "no-signs"


# --- a failed build must not leave an .ass behind (mux prefers it; merge_pass.sh trusts it) ---


def _signs_setup(tmp_path, monkeypatch, writer):
    """srt + stubbed video; `writer(path)` is what the stubbed build() writes to the path it
    is handed (whatever that is), returning build()'s tuple."""
    common.OUTPUT_ROOT = ""
    srt = str(tmp_path / ("ep" + dsm.SUFFIX))
    open(srt, "w").close()
    stem = srt[: -len(dsm.SUFFIX)]
    monkeypatch.setattr(dsm, "find_video", lambda s: str(tmp_path / "ep.mkv"))
    monkeypatch.setattr(dsm, "build", lambda video, dub_srt, out_ass: writer(out_ass))
    return srt, stem, stem + ".eng.dubtitles.ass"


def _write_ass(path, text="[Script Info]\nbad\n"):
    with open(path, "w") as f:
        f.write(text)


def test_zero_dub_lines_leaves_no_ass_behind(tmp_path, monkeypatch):
    srt, stem, ass = _signs_setup(tmp_path, monkeypatch, lambda p: _write_ass(p) or ("ok", 3, 0))
    assert dsm.process_one(srt) == "empty"
    assert common.read_stages(stem)["signs"]["outcome"] == "build-error"
    assert not os.path.exists(ass), "an .ass from a failed build would be trusted by merge_pass.sh"
    assert os.path.exists(srt), "the srt must stay so the next pass retries"


def test_save_fail_leaves_no_ass_behind(tmp_path, monkeypatch):
    srt, stem, ass = _signs_setup(tmp_path, monkeypatch, lambda p: _write_ass(p, "") or ("save-fail", 3, 5))
    assert dsm.process_one(srt) == "save-fail"
    assert not os.path.exists(ass)


def test_build_exception_after_a_partial_write_leaves_no_ass_behind(tmp_path, monkeypatch):
    def writer(p):
        _write_ass(p)
        raise RuntimeError("died mid-save")

    srt, stem, ass = _signs_setup(tmp_path, monkeypatch, writer)
    assert dsm.process_one(srt) == "build-error"
    assert not os.path.exists(ass)


def test_failed_build_keeps_an_ass_from_an_earlier_good_build(tmp_path, monkeypatch):
    """Choice for E: build writes to a temp name and only replaces the .ass on success, so
    a failed re-build can neither leave a bad .ass nor destroy a good earlier one."""
    srt, stem, ass = _signs_setup(tmp_path, monkeypatch, lambda p: _write_ass(p, "BAD") or ("ok", 3, 0))
    _write_ass(ass, "GOOD")
    assert dsm.process_one(srt) == "empty"
    assert open(ass).read() == "GOOD"


def test_successful_build_installs_the_ass_and_leaves_no_temp_file(tmp_path, monkeypatch):
    """Guard: the happy path still ends with the .ass in place."""
    srt, stem, ass = _signs_setup(tmp_path, monkeypatch, lambda p: _write_ass(p, "NEW") or ("ok", 3, 4))
    monkeypatch.setattr(dsm.os, "chown", lambda *a, **k: None)
    assert dsm.process_one(srt) == "merged"
    assert open(ass).read() == "NEW"
    assert not [n for n in os.listdir(tmp_path) if n.endswith(".part")]
    assert not os.path.exists(srt)


def test_every_english_stream_failing_to_extract_is_a_build_error_not_no_signs(tmp_path, monkeypatch):
    dub_srt = tmp_path / "dub.srt"
    dub_srt.write_text("1\n00:00:00,000 --> 00:00:01,000\nDub line\n\n", encoding="utf-8")
    monkeypatch.setattr(dsm, "signs_sub_streams", lambda video, langs: [0, 1])
    monkeypatch.setattr(dsm, "extract", lambda video, idx, out: False)
    res = dsm.build("fake.mkv", str(dub_srt), str(tmp_path / "out.ass"))
    assert res == ("extract-failed", 0, 0)


def test_no_english_streams_at_all_is_still_no_signs(tmp_path, monkeypatch):
    """Guard: a genuinely signs-free episode stays a pass."""
    dub_srt = tmp_path / "dub.srt"
    dub_srt.write_text("1\n00:00:00,000 --> 00:00:01,000\nDub line\n\n", encoding="utf-8")
    monkeypatch.setattr(dsm, "signs_sub_streams", lambda video, langs: [])
    assert dsm.build("fake.mkv", str(dub_srt), str(tmp_path / "out.ass")) == ("no-signs", 0, 0)


def test_extract_failed_is_recorded_as_build_error_with_that_detail(tmp_path, monkeypatch):
    srt, stem, ass = _signs_setup(tmp_path, monkeypatch, lambda p: ("extract-failed", 0, 0))
    assert dsm.process_one(srt) == "extract-failed"
    rec = common.read_stages(stem)["signs"]
    assert (rec["outcome"], rec["detail"]) == ("build-error", "extract-failed")


# --- the REAL build() with a '.part' output path (nothing stubbed but stream discovery) ---


def _real_build_setup(tmp_path, monkeypatch):
    """A one-sign source track and a two-cue dub srt; only stream discovery/extraction is faked,
    so build() runs for real all the way to pysubs2's save."""
    common.OUTPUT_ROOT = ""
    srt = tmp_path / ("ep" + dsm.SUFFIX)
    srt.write_text(
        "1\n00:00:00,000 --> 00:00:01,000\nDub one\n\n2\n00:00:02,000 --> 00:00:03,000\nDub two\n\n",
        encoding="utf-8",
    )
    track = pysubs2.SSAFile()
    track.styles["Default"] = pysubs2.SSAStyle()
    track.append(pysubs2.SSAEvent(start=5000, end=6000, text=r"{\pos(100,100)}a sign", style="Default"))

    def fake_extract(video, idx, out_path):
        track.save(out_path)  # ".ass" name -> real file
        return True

    monkeypatch.setattr(dsm, "signs_sub_streams", lambda video, langs: [0])
    monkeypatch.setattr(dsm, "extract", fake_extract)
    monkeypatch.setattr(dsm, "find_video", lambda stem: str(tmp_path / "ep.mkv"))
    monkeypatch.setattr(dsm.os, "chown", lambda *a, **k: None)
    return str(srt)


def test_real_build_saves_to_a_part_path(tmp_path, monkeypatch):
    srt = _real_build_setup(tmp_path, monkeypatch)
    part = str(tmp_path / "ep.eng.dubtitles.ass.part")
    status, signs, dub = dsm.build("fake.mkv", srt, part)
    assert (status, signs) == ("ok", 1) and dub == 2
    assert os.path.getsize(part) > 0
    loaded = pysubs2.load(part, format_="ass")
    assert len(loaded.events) == 3


def test_process_one_with_the_real_build_installs_the_ass(tmp_path, monkeypatch):
    srt = _real_build_setup(tmp_path, monkeypatch)
    stem = srt[: -len(dsm.SUFFIX)]
    assert dsm.process_one(srt) == "merged"
    ass = stem + ".eng.dubtitles.ass"
    assert os.path.getsize(ass) > 0
    assert not os.path.exists(ass + ".part")
    assert not os.path.exists(srt)
    assert common.read_stages(stem)["signs"]["outcome"] == "ok"


# --- V2 Phase D: diagnostic logging (D1/D3/D4/D5) ----------------------------


def _two_track_build(tmp_path, monkeypatch, track0, track1):
    """Common scaffold: two fake source tracks (SSAFile objects), one dub line."""
    dub_srt = tmp_path / "dub.srt"
    dub_srt.write_text(
        "1\n00:00:00,000 --> 00:00:01,000\nDub line\n\n",
        encoding="utf-8",
    )

    def fake_signs_sub_streams(video, langs):
        return [0, 1]

    tracks = {0: track0, 1: track1}

    def fake_extract(video, idx, out_path):
        tracks[idx].save(out_path)
        return True

    monkeypatch.setattr(dsm, "signs_sub_streams", fake_signs_sub_streams)
    monkeypatch.setattr(dsm, "extract", fake_extract)

    out_ass = str(tmp_path / "out.ass")
    status, signs, dub = dsm.build("fake-video.mkv", str(dub_srt), out_ass)
    return status, signs, dub, out_ass


def _sign_track(style_name="Sign", fontname="Arial", fontsize=40.0, text="a sign"):
    t = pysubs2.SSAFile()
    st = pysubs2.SSAStyle()
    st.fontname = fontname
    st.fontsize = fontsize
    t.styles[style_name] = st
    t.events = [pysubs2.SSAEvent(start=0, end=1000, style=style_name, text=r"{\pos(100,200)}" + text)]
    return t


def test_style_conflict_logged_when_font_or_size_differ(tmp_path, monkeypatch, capsys):
    track0 = _sign_track(fontname="Arial", fontsize=40.0, text="first")
    track1 = _sign_track(fontname="Comic Sans MS", fontsize=50.0, text="second")

    status, *_ = _two_track_build(tmp_path, monkeypatch, track0, track1)

    assert status == "ok"
    out = capsys.readouterr().out
    assert "style conflict: 'Sign' — font/size differ, using first definition" in out


def test_style_no_conflict_logged_when_identical(tmp_path, monkeypatch, capsys):
    track0 = _sign_track(fontname="Arial", fontsize=40.0, text="first")
    track1 = _sign_track(fontname="Arial", fontsize=40.0, text="second")

    status, *_ = _two_track_build(tmp_path, monkeypatch, track0, track1)

    assert status == "ok"
    assert "style conflict" not in capsys.readouterr().out


def test_style_conflict_keeps_first_definition(tmp_path, monkeypatch):
    track0 = _sign_track(fontname="Arial", fontsize=40.0, text="first")
    track1 = _sign_track(fontname="Comic Sans MS", fontsize=50.0, text="second")

    status, _signs, _dub, out_ass = _two_track_build(tmp_path, monkeypatch, track0, track1)

    assert status == "ok"
    result = pysubs2.load(out_ass)
    assert result.styles["Sign"].fontname == "Arial"  # first definition wins (unchanged)
    assert result.styles["Sign"].fontsize == 40.0


def test_wrapstyle_difference_logged(tmp_path, monkeypatch, capsys):
    track0 = _sign_track(text="first")
    track0.info["WrapStyle"] = "0"
    track1 = _sign_track(text="second")
    track1.info["WrapStyle"] = "2"

    status, *_ = _two_track_build(tmp_path, monkeypatch, track0, track1)

    assert status == "ok"
    assert "WrapStyle differs: base=0 track=2 — using base" in capsys.readouterr().out


def test_wrapstyle_no_log_when_same(tmp_path, monkeypatch, capsys):
    track0 = _sign_track(text="first")
    track0.info["WrapStyle"] = "1"
    track1 = _sign_track(text="second")
    track1.info["WrapStyle"] = "1"

    status, *_ = _two_track_build(tmp_path, monkeypatch, track0, track1)

    assert status == "ok"
    assert "WrapStyle differs" not in capsys.readouterr().out


def test_scaled_border_and_shadow_forced_yes(tmp_path, monkeypatch):
    track0 = _sign_track(text="first")
    track0.info["ScaledBorderAndShadow"] = "no"  # source disagrees; must be overridden
    track1 = _sign_track(text="second")

    status, _signs, _dub, out_ass = _two_track_build(tmp_path, monkeypatch, track0, track1)

    assert status == "ok"
    result = pysubs2.load(out_ass)
    assert result.info.get("ScaledBorderAndShadow") == "yes"


def test_resolution_mismatch_warns_without_dropping_events(tmp_path, monkeypatch, capsys):
    track0 = _sign_track(text="first")
    track0.info["PlayResX"] = "1280"
    track0.info["PlayResY"] = "720"
    track1 = _sign_track(text="second")
    track1.info["PlayResX"] = "1920"
    track1.info["PlayResY"] = "1080"

    status, signs, _dub, out_ass = _two_track_build(tmp_path, monkeypatch, track0, track1)

    assert status == "ok"
    assert "WARNING: resolution mismatch between subtitle tracks" in capsys.readouterr().out
    assert signs == 2  # WARN ONLY -- both tracks' events still kept, no coordinate transform (V3)
    result = pysubs2.load(out_ass)
    assert {e.plaintext.strip() for e in result.events if e.style == "Sign"} == {"first", "second"}


def test_resolution_no_mismatch_no_warning(tmp_path, monkeypatch, capsys):
    track0 = _sign_track(text="first")
    track0.info["PlayResX"] = "1280"
    track0.info["PlayResY"] = "720"
    track1 = _sign_track(text="second")
    track1.info["PlayResX"] = "1280"
    track1.info["PlayResY"] = "720"

    status, *_ = _two_track_build(tmp_path, monkeypatch, track0, track1)

    assert status == "ok"
    assert "resolution mismatch" not in capsys.readouterr().out


def test_output_declares_a_coordinate_space_when_the_source_omits_one(tmp_path, monkeypatch):
    """A signs track with no PlayRes used to yield a script with none, leaving renderers on
    their 384x288 fallback while the dialogue had been sized for an invented 720 -- a 3.75x
    blow-up on 1080p. Measured on I Parry Everything S01E01, where a two-line card filled a
    third of the frame; One Pace, whose signs track declares 1440x1080, was fine throughout."""
    track0, track1 = _sign_track(text="first"), _sign_track(text="second")
    assert "PlayResY" not in track0.info, "fixture must reproduce the undeclared-canvas case"

    status, _signs, _dub, out_ass = _two_track_build(tmp_path, monkeypatch, track0, track1)

    assert status == "ok"
    result = pysubs2.load(out_ass)
    assert result.info.get("PlayResY"), "the merged script must declare its own coordinate space"
    assert result.info.get("PlayResX"), "PlayResX too -- libass derives neither from the other"


def test_dubtitle_renders_the_same_size_whatever_canvas_is_declared(tmp_path, monkeypatch):
    """Sizes in an ass script are PlayRes units, so one fontsize is a DIFFERENT on-screen size
    per canvas. Pin the height the viewer actually sees, not the number in the file.

    This is what a floor in PlayRes units breaks: max(32, ...) forced fontsize 32 into a 288
    canvas, 120px on a 1080p screen against the 63px a declared 720 produces."""

    def rendered_px(playres_y):
        t0, t1 = _sign_track(text="first"), _sign_track(text="second")
        if playres_y is not None:
            for t in (t0, t1):
                t.info["PlayResX"] = str(round(playres_y * 16 / 9))
                t.info["PlayResY"] = str(playres_y)
        _status, _s, _d, out = _two_track_build(tmp_path, monkeypatch, t0, t1)
        r = pysubs2.load(out)
        return r.styles["Dubtitles"].fontsize * 1080 / int(r.info["PlayResY"])

    undeclared, at720, at1080 = rendered_px(None), rendered_px(720), rendered_px(1080)

    assert abs(undeclared - at720) <= 2, f"undeclared {undeclared:.0f}px vs declared-720 {at720:.0f}px"
    assert abs(undeclared - at1080) <= 2, f"undeclared {undeclared:.0f}px vs declared-1080 {at1080:.0f}px"


# --- context isolation: the signs/songs source is never our own old dubtitle ---
#
# dub_signs_merge imports common.signs_sub_streams directly, so it inherits the TRACK_NAME
# exclusion with no code of its own. These two cases pin that inheritance end-to-end
# (real common.signs_sub_streams, ffprobe stubbed) rather than through a monkeypatched
# signs_sub_streams, which would only ever test the stub.


def _ffprobe_streams(monkeypatch, streams):
    import json as _json
    import types as _types

    def run(cmd, **kw):
        return _types.SimpleNamespace(stdout=_json.dumps({"streams": streams}), returncode=0)

    monkeypatch.setattr(common, "subprocess", _types.SimpleNamespace(run=run, DEVNULL=-3))


def _ass_stream(index, title=None, lang="eng"):
    tags = {"language": lang}
    if title is not None:
        tags["title"] = title
    return {"index": index, "codec_name": "ass", "tags": tags}


def test_build_reads_the_fansub_and_never_our_old_dubtitles_track(monkeypatch, tmp_path):
    extracted = []
    _ffprobe_streams(monkeypatch, [_ass_stream(2, title="English (Fansub)"), _ass_stream(3, title=common.TRACK_NAME)])
    monkeypatch.setattr(dsm, "extract", lambda video, idx, out: extracted.append(idx) or False)
    dsm.build("fake-video.mkv", str(tmp_path / "dub.srt"), str(tmp_path / "out.ass"))
    assert extracted == [2]  # signs are lifted from the fansub only


def test_build_finds_no_signs_when_the_only_sub_is_our_dubtitle(monkeypatch, tmp_path):
    """No fallback: rather than re-lifting last version's signs out of our own output,
    the merge reports no-signs."""
    extracted = []
    _ffprobe_streams(monkeypatch, [_ass_stream(3, title=common.TRACK_NAME)])
    monkeypatch.setattr(dsm, "extract", lambda video, idx, out: extracted.append(idx) or False)
    status, signs, added = dsm.build("fake-video.mkv", str(tmp_path / "dub.srt"), str(tmp_path / "out.ass"))
    assert status == "no-signs"
    assert extracted == []


# --- multi-layer typeset compositions must survive dedup ----------------------
#
# Fansub typesetters build a sign out of SEVERAL events stacked on the same
# \pos: a black backing copy on the low layer supplying the stroke/drop-shadow,
# and the visible copy on the layer above (often \bord0 plus a \t() that
# animates the fill to white). They share start, end, style and — because the
# colour lives entirely in override tags — identical PLAINTEXT.
#
# The dedup key used to be (start, end, style, plaintext), which collapsed such
# a pair to its FIRST member: the black backing layer. Every One Pace credit and
# caption rendered as solid black text instead of white-with-black-stroke, and
# the counts halved (Credits-207+ 32 source events -> 16 merged).


def _layered_track(style_name="Credits"):
    """One track holding a real two-layer composition (black backing + white top)."""
    t = pysubs2.SSAFile()
    t.styles[style_name] = pysubs2.SSAStyle()
    t.events = [
        pysubs2.SSAEvent(
            start=10, end=3490, style=style_name, layer=0, text=r"{\pos(100,922)\bord3\c&H000000&\1a&H00&}Video Editing"
        ),
        pysubs2.SSAEvent(
            start=10,
            end=3490,
            style=style_name,
            layer=1,
            text=r"{\pos(100,922)\bord0\c&H000000&\t(0,1001,1,\c&HFFFFFF&)}Video Editing",
        ),
    ]
    return t


def test_build_keeps_both_layers_of_a_stacked_sign(tmp_path, monkeypatch):
    """The white top layer must not be discarded as a duplicate of the black backing."""
    track = _layered_track()
    status, signs, dub, out_ass = _two_track_build(tmp_path, monkeypatch, track, pysubs2.SSAFile())
    assert status == "ok"
    result = pysubs2.load(out_ass)
    kept = [e for e in result.events if e.style == "Credits"]
    assert len(kept) == 2, "the stacked composition was collapsed to one layer"
    assert any(r"\c&HFFFFFF&" in e.text for e in kept), "the white top layer was dropped"


def test_build_still_dedups_the_same_sign_carried_by_two_tracks(tmp_path, monkeypatch):
    """Releases ship the same sign in both the full track and the signs/songs track.
    Byte-identical events must still collapse to one, or every sign renders twice."""
    status, signs, dub, out_ass = _two_track_build(tmp_path, monkeypatch, _layered_track(), _layered_track())
    assert status == "ok"
    result = pysubs2.load(out_ass)
    assert len([e for e in result.events if e.style == "Credits"]) == 2


# --- song-span drop: whisper's OP/ED hallucinations dropped, fansub lyrics kept --------
#
# .procoder/todo/20260830-drop-transcribed-song-lyrics-restore-fansub-translation.md.
# Measured on SAO S01E02: whisper mangles a Japanese-sung opening into pseudo-romaji and
# then invents English outright (avg_logprob -1.7 to -4.1 against -0.3/-0.7 for ordinary
# dialogue). The fansub's own Romaji/Kanji/English lyrics are kept (KEEP_STYLE/
# SONG_FAMILY_STYLE); the whisper cards timed inside that span are dropped instead.


def _song_track():
    """One signs track with an 'Opening' song block (0-5000ms) built from several
    syllable-timed events, the way a real karaoke track is -- not one event per song."""
    t = pysubs2.SSAFile()
    t.styles["Opening-Romaji-L1"] = pysubs2.SSAStyle()
    t.styles["Opening-English"] = pysubs2.SSAStyle()
    t.styles["Signs"] = pysubs2.SSAStyle()
    t.events = [
        pysubs2.SSAEvent(start=0, end=2000, style="Opening-Romaji-L1", text=r"{\k100}mi{\k100}so{\k100}ra"),
        pysubs2.SSAEvent(start=2000, end=5000, style="Opening-English", text="the translated lyric"),
        pysubs2.SSAEvent(start=20000, end=21000, style="Signs", text=r"{\pos(100,200)}a shop sign"),
    ]
    return t


def _dub_srt_with_cards(tmp_path):
    dub_srt = tmp_path / "dub.srt"
    dub_srt.write_text(
        "1\n00:00:01,000 --> 00:00:03,000\nWhisper hallucination during the OP\n\n"
        "2\n00:00:25,000 --> 00:00:27,000\nReal spoken dialogue after the OP\n\n",
        encoding="utf-8",
    )
    return str(dub_srt)


def test_dub_card_inside_a_song_span_is_dropped(tmp_path, monkeypatch):
    monkeypatch.setattr(dsm, "signs_sub_streams", lambda video, langs: [0])
    monkeypatch.setattr(dsm, "extract", lambda video, idx, out: _song_track().save(out) or True)
    out_ass = str(tmp_path / "out.ass")

    status, signs, dub = dsm.build("fake-video.mkv", _dub_srt_with_cards(tmp_path), out_ass)

    assert status == "ok"
    result = pysubs2.load(out_ass)
    dub_texts = {e.plaintext.strip() for e in result.events if e.style == "Dubtitles"}
    assert "Whisper hallucination during the OP" not in dub_texts
    assert "Real spoken dialogue after the OP" in dub_texts
    assert dub == 1  # only the surviving card counted


@pytest.mark.parametrize("style", ["SongAlt", "songalt"])
def test_songalt_drops_duplicate_romaji_but_keeps_dialogue(tmp_path, monkeypatch, style):
    track = pysubs2.SSAFile()
    track.styles[style] = pysubs2.SSAStyle()
    track.events = [
        pysubs2.SSAEvent(start=1000, end=3000, style=style, text=r"{\an8}Whenever I turn around"),
        pysubs2.SSAEvent(start=4000, end=5000, style=style, text="A light appears"),
        pysubs2.SSAEvent(start=17000, end=18000, style=style, text=r"{\k20}Kimi {\k20}no koe"),
        pysubs2.SSAEvent(start=30000, end=31000, style=style, text="Another line"),
    ]
    monkeypatch.setattr(dsm, "signs_sub_streams", lambda video, langs: [0])
    monkeypatch.setattr(dsm, "extract", lambda video, idx, out: track.save(out) or True)
    lines = [
        (1000, 2000, "Furikaereba itsumo."),
        (2000, 3000, "I can hear you."),
        (3000, 4000, "Kaze ga fuku."),  # gap between lyrics, touching both boundaries
        (4000, 5000, "Hikari ga mieru."),
        (17000, 18000, "Kimi no koe!"),  # same words, even though 'no' can be English
        (30000, 31000, "Yumi Sato!"),  # a name alone is not a song
    ]
    # A song is only a small part of the episode.
    lines += [(s, s + 900, "Spoken dialogue.") for s in range(40000, 60000, 1000)]
    dub = pysubs2.SSAFile()
    dub.events = [pysubs2.SSAEvent(start=s, end=e, text=t) for s, e, t in lines]
    dub.save(str(tmp_path / "in.srt"))
    out = str(tmp_path / "out.ass")

    status, signs, added = dsm.build("fake-video.mkv", str(tmp_path / "in.srt"), out)

    merged = pysubs2.load(out)
    assert (status, signs, added) == ("ok", 4, len(lines) - 3)
    assert [(e.start, e.end, e.text) for e in merged if e.style == "Dubtitles"] == [lines[1], lines[2], *lines[5:]]
    assert [e.text for e in merged if e.style == style] == [e.text for e in track]


@pytest.mark.parametrize(
    ("style", "start", "lyric", "dub"),
    [
        ("SongAlternate", 0, "Kimi no koe", "Kimi no koe!"),
        ("Song", 0, "Kimi no koe", "Kimi no koe!"),
        ("SongAlt", 510, "Kimi no koe", "Kimi no koe!"),
        ("SongAlt", 0, "Yumi", "Yumi!"),
    ],
)
def test_songalt_keeps_ambiguous_cards(style, start, lyric, dub):
    source = pysubs2.SSAEvent(start=start, end=1000, style=style, text=lyric)
    card = pysubs2.SSAEvent(start=0, end=1000, text=dub)
    assert not dsm._songalt_duplicates([source], [card])
    assert not dsm._song_spans([source])  # export still checks for missing dialogue here


def test_songalt_keeps_calls_and_names_even_during_a_song():
    texts = ["Furikaereba itsumo.", "Yumi Sato.", "Tanaka san.", "Yuki sato!", "Uh huh.", "Ha ha.", "Hikari ga mieru."]
    song = [pysubs2.SSAEvent(start=0, end=7000, style="SongAlt", text="Translated lyrics")]
    lines = texts + ["Spoken dialogue."] * 24
    dub = [pysubs2.SSAEvent(start=i * 1000, end=(i + 1) * 1000, text=t) for i, t in enumerate(lines)]
    assert dsm._songalt_duplicates(song, dub) == {0, 6}
    song[0].end = 6000  # only one overlapping possible lyric, not a run
    assert not dsm._songalt_duplicates(song, dub)


def test_fansub_song_lyrics_survive_alongside_the_drop(tmp_path, monkeypatch):
    monkeypatch.setattr(dsm, "signs_sub_streams", lambda video, langs: [0])
    monkeypatch.setattr(dsm, "extract", lambda video, idx, out: _song_track().save(out) or True)
    out_ass = str(tmp_path / "out.ass")

    dsm.build("fake-video.mkv", _dub_srt_with_cards(tmp_path), out_ass)

    result = pysubs2.load(out_ass)
    kept_texts = {e.plaintext.strip() for e in result.events if e.style != "Dubtitles"}
    assert "misora" in kept_texts  # Romaji sibling
    assert "the translated lyric" in kept_texts  # English sibling -- the reversed behaviour
    assert "a shop sign" in kept_texts  # ordinary sign, unaffected


def test_song_span_drop_logs_the_count(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(dsm, "signs_sub_streams", lambda video, langs: [0])
    monkeypatch.setattr(dsm, "extract", lambda video, idx, out: _song_track().save(out) or True)
    dsm.build("fake-video.mkv", _dub_srt_with_cards(tmp_path), str(tmp_path / "out.ass"))
    assert "song-span dropped 1 whisper dub card" in capsys.readouterr().out


def test_no_song_family_styles_means_no_drop(tmp_path, monkeypatch):
    """A signs track with ordinary sign events only must leave every dub card untouched.

    This test was originally named "..._one_pace_case" on the belief that One Pace had no
    OP/ED at all. Measured 2026-09-02: false. Most One Pace seasons do produce no spans,
    but S17 and S27 do, and S27 drops 25-26 cards an episode. The shape below is still
    worth pinning -- it is what makes the drop a no-op on a track with no song styles --
    but it is not "the One Pace case", and naming it that hid an unmeasured behaviour on
    the library's largest show."""
    track = pysubs2.SSAFile()
    track.styles["Signs"] = pysubs2.SSAStyle()
    track.events = [pysubs2.SSAEvent(start=0, end=1000, style="Signs", text=r"{\pos(1,1)}a sign")]
    monkeypatch.setattr(dsm, "signs_sub_streams", lambda video, langs: [0])
    monkeypatch.setattr(dsm, "extract", lambda video, idx, out: track.save(out) or True)

    status, signs, dub = dsm.build("fake-video.mkv", _dub_srt_with_cards(tmp_path), str(tmp_path / "out.ass"))

    assert status == "ok"
    assert dub == 2  # both dub cards survive -- nothing classified as a song span


# --- _song_spans boundaries: what the 2s merge gap includes and excludes ------
#
# R-2 (2026-09-02 beta review). The drop deletes dialogue over a blanket interval, and the
# only production evidence for it is a single read-only SAO S01E02 run this repository
# cannot reproduce. These pin the boundary behaviour of the pure functions so that a change
# to SONG_SPAN_MERGE_GAP_MS, or to the merge itself, is visible in the suite rather than in
# a shipped track. Two of them pin a KNOWN CEILING, not desirable behaviour; each says so.


def _spans(*pairs):
    """_song_spans over song-family-styled events with the given (start, end) ms."""
    evs = [pysubs2.SSAEvent(start=s, end=e, style="Opening-Romaji-L1") for s, e in pairs]
    return dsm._song_spans(evs)


def test_song_events_closer_than_the_gap_merge_into_one_span():
    """The case the gap exists for: SAO E02's opening is 2,142 syllable events, and each
    adjacent pair must collapse into the one span that matters."""
    assert _spans((0, 1000), (1500, 2500)) == [[0, 2500]]


def test_song_events_further_apart_than_the_gap_stay_separate_spans():
    """An OP and an ED are minutes apart. Ordinary dialogue between them must not sit
    inside a merged span."""
    assert _spans((0, 1000), (90000, 95000)) == [[0, 1000], [90000, 95000]]


def test_a_slow_ballad_leaves_its_own_gaps_uncovered_known_ceiling():
    """KNOWN CEILING, pinned deliberately. A ballad whose lyric events are more than 2s
    apart yields one span per line, not one span per song, so a whisper hallucination
    sitting in the instrumental gap is NOT dropped. That is under-drop -- the shipped track
    keeps a hallucinated card -- which is strictly safer than deleting real dialogue, and
    is why widening the gap is not the automatic answer. If a measured ballad shows this
    firing, the fix is per-event avg_logprob gating (see the debt: note in build()), not a
    larger blanket interval."""
    spans = _spans((0, 1000), (4000, 5000), (8000, 9000))
    assert spans == [[0, 1000], [4000, 5000], [8000, 9000]]
    assert not dsm._overlaps_any(2000, 3000, spans), "the gap is uncovered -- by design, for now"


def test_dialogue_inside_a_bridged_gap_is_dropped_known_ceiling():
    """KNOWN CEILING, pinned deliberately, and the sharpest edge of the whole feature: the
    merge extends a span ACROSS the gap between two song events, so a dub card that
    overlaps NEITHER event is still dropped. Two events 1.5s apart bridge into [0, 3500],
    and a card at [1800, 2200] -- entirely between the two lyrics -- is deleted.

    This is over-drop: it removes text, and the removal is silent apart from the count in
    the log line. It is bounded to the sub-2s window between two song-styled events, which
    no measured release has put dialogue into. Revisit with the same avg_logprob gate the
    build() debt: note names."""
    spans = _spans((0, 1000), (2500, 3500))
    assert spans == [[0, 3500]], "the 1.5s gap is under the 2s merge threshold"
    assert dsm._overlaps_any(1800, 2200, spans), "a card in the bridged gap is dropped"


def test_narration_over_an_opening_is_dropped_known_ceiling(tmp_path, monkeypatch):
    """KNOWN CEILING, pinned deliberately, end to end. A show that narrates over its OP
    loses that narration from the dub track along with the lyrics -- the build() debt: note
    is the record of that trade. This test is what fires when someone gates the drop on
    confidence instead of on the span."""
    monkeypatch.setattr(dsm, "signs_sub_streams", lambda video, langs: [0])
    monkeypatch.setattr(dsm, "extract", lambda video, idx, out: _song_track().save(out) or True)
    dub_srt = tmp_path / "dub.srt"
    dub_srt.write_text(
        "1\n00:00:02,500 --> 00:00:04,500\nMy name is Kirito, and this is how it started.\n\n"
        "2\n00:00:25,000 --> 00:00:27,000\nReal spoken dialogue after the OP\n\n",
        encoding="utf-8",
    )

    status, _signs, dub = dsm.build("fake-video.mkv", str(dub_srt), str(tmp_path / "out.ass"))

    assert status == "ok"
    assert dub == 1, "the narration is dropped with the song span -- documented, not desired"


# --- Item 1: cross-track de-duplication --------------------------------------


def test_cross_track_dedup_two_groups_same_sign(tmp_path, monkeypatch, capsys):
    track0 = _sign_track(style_name="Sign1", fontname="FontA", fontsize=35.0, text="Tokyo Tower")
    track0.events[0].text = r"{\pos(100,200)\fs35}Tokyo Tower"
    track0.events[0].start = 1000
    track0.events[0].end = 3000

    track1 = _sign_track(style_name="Sign2", fontname="FontB", fontsize=45.0, text="Tokyo Tower")
    track1.events[0].text = r"{\pos(120,210)\fs45\c&H00FFFF&}Tokyo Tower"
    track1.events[0].start = 1100
    track1.events[0].end = 2900

    status, signs, dub, out_ass = _two_track_build(tmp_path, monkeypatch, track0, track1)
    assert status == "ok"
    assert signs == 1
    res = pysubs2.load(out_ass)
    sign_events = [e for e in res.events if e.style != "Dubtitles"]
    assert len(sign_events) == 1
    assert sign_events[0].text == r"{\pos(100,200)\fs35}Tokyo Tower"
    assert "cross-track dedup: dropped 1 duplicate event(s) from stream 1" in capsys.readouterr().out
    assert "Sign2" not in res.styles


def test_cross_track_dedup_same_song_karaoke(tmp_path, monkeypatch):
    track0 = pysubs2.SSAFile()
    track0.styles["Opening-Romaji"] = pysubs2.SSAStyle()
    track0.events = [
        pysubs2.SSAEvent(start=1000, end=4000, style="Opening-Romaji", text=r"{\k50}la{\k50}la"),
    ]

    track1 = pysubs2.SSAFile()
    track1.styles["OP"] = pysubs2.SSAStyle()
    track1.events = [
        pysubs2.SSAEvent(start=1200, end=3800, style="OP", text=r"{\k40}la{\k60}la"),
    ]

    status, signs, dub, out_ass = _two_track_build(tmp_path, monkeypatch, track0, track1)
    assert status == "ok"
    assert signs == 1
    res = pysubs2.load(out_ass)
    sign_events = [e for e in res.events if e.style != "Dubtitles"]
    assert len(sign_events) == 1
    assert sign_events[0].text == r"{\k50}la{\k50}la"


def test_cross_track_dedup_sign_only_in_second_track_kept(tmp_path, monkeypatch):
    track0 = _sign_track(style_name="Sign0", text="Common Sign")
    track0.events[0].start = 1000
    track0.events[0].end = 3000
    ev_extra0 = pysubs2.SSAEvent(start=8000, end=9000, style="Sign0", text=r"{\pos(10,10)}Track 0 Extra")
    track0.events.append(ev_extra0)

    track1 = _sign_track(style_name="Sign1", text="Common Sign")
    track1.events[0].start = 1000
    track1.events[0].end = 3000
    ev_unique = pysubs2.SSAEvent(start=5000, end=7000, style="UniqueSign", text=r"{\pos(50,50)}Unique Second Track Sign")
    track1.styles["UniqueSign"] = pysubs2.SSAStyle(fontname="UniqueFont")
    track1.events.append(ev_unique)

    status, signs, dub, out_ass = _two_track_build(tmp_path, monkeypatch, track0, track1)
    assert status == "ok"
    assert signs == 3
    res = pysubs2.load(out_ass)
    texts = [e.plaintext.strip() for e in res.events if e.style != "Dubtitles"]
    assert "Unique Second Track Sign" in texts
    assert "Common Sign" in texts
    assert "Track 0 Extra" in texts
    assert "UniqueSign" in res.styles


def test_cross_track_dedup_two_stacked_events_inside_one_track_both_kept(tmp_path, monkeypatch):
    track0 = _layered_track()
    track1 = pysubs2.SSAFile()

    status, signs, dub, out_ass = _two_track_build(tmp_path, monkeypatch, track0, track1)
    assert status == "ok"
    assert signs == 2
    res = pysubs2.load(out_ass)
    sign_events = [e for e in res.events if e.style != "Dubtitles"]
    assert len(sign_events) == 2


def test_cross_track_dedup_non_overlapping_repeats_both_kept(tmp_path, monkeypatch):
    track0 = _sign_track(style_name="Sign0", text="Repeated Sign")
    track0.events[0].start = 1000
    track0.events[0].end = 2000

    track1 = _sign_track(style_name="Sign1", text="Repeated Sign")
    track1.events[0].start = 5000
    track1.events[0].end = 6000

    status, signs, dub, out_ass = _two_track_build(tmp_path, monkeypatch, track0, track1)
    assert status == "ok"
    assert signs == 2
    res = pysubs2.load(out_ass)
    sign_events = [e for e in res.events if e.style != "Dubtitles"]
    assert len(sign_events) == 2


def test_cross_track_dedup_opt_out(tmp_path, monkeypatch):
    monkeypatch.setenv("SIGNS_CROSS_TRACK_DEDUP", "0")
    track0 = _sign_track(style_name="Sign1", text="Tokyo Tower")
    track0.events[0].text = r"{\pos(100,200)}Tokyo Tower"
    track0.events[0].start = 1000
    track0.events[0].end = 3000

    track1 = _sign_track(style_name="Sign2", text="Tokyo Tower")
    track1.events[0].text = r"{\pos(120,210)}Tokyo Tower"
    track1.events[0].start = 1100
    track1.events[0].end = 2900

    status, signs, dub, out_ass = _two_track_build(tmp_path, monkeypatch, track0, track1)
    assert status == "ok"
    assert signs == 2
    res = pysubs2.load(out_ass)
    sign_events = [e for e in res.events if e.style != "Dubtitles"]
    assert len(sign_events) == 2


def test_single_track_releases_byte_identical_output(tmp_path, monkeypatch):
    track0 = _song_track()
    dub_srt = tmp_path / "dub.srt"
    dub_srt.write_text("1\n00:00:10,000 --> 00:00:12,000\nDub line\n\n", encoding="utf-8")

    monkeypatch.setattr(dsm, "signs_sub_streams", lambda video, langs: [0])
    monkeypatch.setattr(dsm, "extract", lambda video, idx, out_path: track0.save(out_path) or True)

    out_default = str(tmp_path / "out_default.ass")
    out_legacy = str(tmp_path / "out_legacy.ass")

    monkeypatch.setenv("SIGNS_CROSS_TRACK_DEDUP", "1")
    monkeypatch.setenv("DUB_FANSUB_FONT", "0")
    s1, signs1, dub1 = dsm.build("fake.mkv", str(dub_srt), out_default)

    monkeypatch.setenv("SIGNS_CROSS_TRACK_DEDUP", "0")
    s2, signs2, dub2 = dsm.build("fake.mkv", str(dub_srt), out_legacy)

    assert s1 == s2 == "ok"
    assert signs1 == signs2
    assert dub1 == dub2
    assert open(out_default, "rb").read() == open(out_legacy, "rb").read()


# --- Item 2: dialogue font matching ------------------------------------------


def _track_with_dialogue(fontname="Arial", style_name="Default"):
    t = pysubs2.SSAFile()
    t.styles[style_name] = pysubs2.SSAStyle(fontname=fontname)
    t.styles["Sign"] = pysubs2.SSAStyle(fontname="SignFont")
    t.events = [
        pysubs2.SSAEvent(start=1000, end=3000, style=style_name, text="Spoken dialogue line 1"),
        pysubs2.SSAEvent(start=3500, end=5500, style=style_name, text="Spoken dialogue line 2"),
        pysubs2.SSAEvent(start=6000, end=7000, style="Sign", text=r"{\pos(10,20)}A sign"),
    ]
    return t


def test_fansub_font_attachment_present(tmp_path, monkeypatch):
    track = _track_with_dialogue(fontname="WildWords", style_name="Default")
    monkeypatch.setattr(dsm, "signs_sub_streams", lambda video, langs: [0])
    monkeypatch.setattr(dsm, "extract", lambda video, idx, out: track.save(out) or True)
    monkeypatch.setattr(dsm, "list_attachment_filenames", lambda video: ["wildwords-regular.ttf"])

    dub_srt = tmp_path / "dub.srt"
    dub_srt.write_text("1\n00:00:01,000 --> 00:00:02,000\nDub line\n\n", encoding="utf-8")
    out_ass = str(tmp_path / "out.ass")

    status, signs, dub = dsm.build("fake.mkv", str(dub_srt), out_ass)
    assert status == "ok"
    res = pysubs2.load(out_ass)
    assert res.styles["Dubtitles"].fontname == "WildWords"


def test_fansub_font_no_attachment_exotic_font_falls_back_to_trebuchet_ms(tmp_path, monkeypatch, capsys):
    track = _track_with_dialogue(fontname="WildWords", style_name="Default")
    monkeypatch.setattr(dsm, "signs_sub_streams", lambda video, langs: [0])
    monkeypatch.setattr(dsm, "extract", lambda video, idx, out: track.save(out) or True)
    monkeypatch.setattr(dsm, "list_attachment_filenames", lambda video: [])

    dub_srt = tmp_path / "dub.srt"
    dub_srt.write_text("1\n00:00:01,000 --> 00:00:02,000\nDub line\n\n", encoding="utf-8")
    out_ass = str(tmp_path / "out.ass")

    status, signs, dub = dsm.build("fake.mkv", str(dub_srt), out_ass)
    assert status == "ok"
    res = pysubs2.load(out_ass)
    assert res.styles["Dubtitles"].fontname == "Trebuchet MS"
    out = capsys.readouterr().out
    assert "falling back to Trebuchet MS" in out


def test_fansub_font_safe_set_without_attachment_used(tmp_path, monkeypatch):
    track = _track_with_dialogue(fontname="Verdana", style_name="Default")
    monkeypatch.setattr(dsm, "signs_sub_streams", lambda video, langs: [0])
    monkeypatch.setattr(dsm, "extract", lambda video, idx, out: track.save(out) or True)
    monkeypatch.setattr(dsm, "list_attachment_filenames", lambda video: [])

    dub_srt = tmp_path / "dub.srt"
    dub_srt.write_text("1\n00:00:01,000 --> 00:00:02,000\nDub line\n\n", encoding="utf-8")
    out_ass = str(tmp_path / "out.ass")

    status, signs, dub = dsm.build("fake.mkv", str(dub_srt), out_ass)
    assert status == "ok"
    res = pysubs2.load(out_ass)
    assert res.styles["Dubtitles"].fontname == "Verdana"


def test_fansub_font_leading_at_symbol_stripped(tmp_path, monkeypatch):
    track = _track_with_dialogue(fontname="@Verdana", style_name="Main")
    monkeypatch.setattr(dsm, "signs_sub_streams", lambda video, langs: [0])
    monkeypatch.setattr(dsm, "extract", lambda video, idx, out: track.save(out) or True)
    monkeypatch.setattr(dsm, "list_attachment_filenames", lambda video: [])

    dub_srt = tmp_path / "dub.srt"
    dub_srt.write_text("1\n00:00:01,000 --> 00:00:02,000\nDub line\n\n", encoding="utf-8")
    out_ass = str(tmp_path / "out.ass")

    status, signs, dub = dsm.build("fake.mkv", str(dub_srt), out_ass)
    assert status == "ok"
    res = pysubs2.load(out_ass)
    assert res.styles["Dubtitles"].fontname == "Verdana"


def test_fansub_font_no_dialogue_style_falls_back_to_trebuchet_ms(tmp_path, monkeypatch):
    track = pysubs2.SSAFile()
    track.styles["Sign"] = pysubs2.SSAStyle(fontname="SomeFont")
    track.events = [pysubs2.SSAEvent(start=1000, end=2000, style="Sign", text=r"{\pos(10,10)}Sign only")]

    monkeypatch.setattr(dsm, "signs_sub_streams", lambda video, langs: [0])
    monkeypatch.setattr(dsm, "extract", lambda video, idx, out: track.save(out) or True)
    monkeypatch.setattr(dsm, "list_attachment_filenames", lambda video: ["somefont.ttf"])

    dub_srt = tmp_path / "dub.srt"
    dub_srt.write_text("1\n00:00:01,000 --> 00:00:02,000\nDub line\n\n", encoding="utf-8")
    out_ass = str(tmp_path / "out.ass")

    status, signs, dub = dsm.build("fake.mkv", str(dub_srt), out_ass)
    assert status == "ok"
    res = pysubs2.load(out_ass)
    assert res.styles["Dubtitles"].fontname == "Trebuchet MS"


def test_fansub_font_opt_out(tmp_path, monkeypatch):
    monkeypatch.setenv("DUB_FANSUB_FONT", "0")
    track = _track_with_dialogue(fontname="WildWords", style_name="Default")
    monkeypatch.setattr(dsm, "signs_sub_streams", lambda video, langs: [0])
    monkeypatch.setattr(dsm, "extract", lambda video, idx, out: track.save(out) or True)
    monkeypatch.setattr(dsm, "list_attachment_filenames", lambda video: ["wildwords.ttf"])

    dub_srt = tmp_path / "dub.srt"
    dub_srt.write_text("1\n00:00:01,000 --> 00:00:02,000\nDub line\n\n", encoding="utf-8")
    out_ass = str(tmp_path / "out.ass")

    status, signs, dub = dsm.build("fake.mkv", str(dub_srt), out_ass)
    assert status == "ok"
    res = pysubs2.load(out_ass)
    assert res.styles["Dubtitles"].fontname == "Trebuchet MS"


# --- Item 1 fix: drawing vs clipped text & drawing proximity ------------------


def test_events_match_clipped_text_different_content_kept():
    p = pysubs2.SSAEvent(start=0, end=2000, style="Sign", text=r"{\pos(5,5)\clip(0,0,300,80)}LIBRARY")
    s = pysubs2.SSAEvent(start=0, end=2000, style="Signs", text=r"{\pos(800,400)\clip(600,300,900,500)}CAFE")
    assert not dsm._events_match(p, s)


def test_events_match_drawing_vs_clipped_text_kept():
    p = pysubs2.SSAEvent(start=0, end=5000, style="Sign", text=r"{\p1}m 0 0 l 100 0 100 100")
    s = pysubs2.SSAEvent(start=1000, end=3000, style="Signs", text=r"{\pos(800,400)\clip(600,300,900,500)}EXIT")
    assert not dsm._events_match(p, s)


def test_events_match_drawings_distant_positions_kept():
    p = pysubs2.SSAEvent(start=0, end=2000, style="Sign", text=r"{\p1\pos(10,10)}m 0 0 l 9 0 9 9")
    s = pysubs2.SSAEvent(start=0, end=2000, style="Signs", text=r"{\p1\pos(900,600)}m 0 0 l 5 0 2 7")
    assert not dsm._events_match(p, s)


def test_events_match_drawings_near_positions_deduped():
    p = pysubs2.SSAEvent(start=0, end=2000, style="Sign", text=r"{\p1\pos(100,100)}m 0 0 l 9 0 9 9")
    s = pysubs2.SSAEvent(start=0, end=2000, style="Signs", text=r"{\p1\pos(110,110)}m 0 0 l 9 0 9 9")
    assert dsm._events_match(p, s)


# --- Item 2 fix: song events matching, scripts & language hints ---------------


def test_song_events_secondary_english_translation_kept_when_primary_is_romaji():
    p = pysubs2.SSAEvent(start=0, end=3000, style="OP Romaji", text=r"{\k20}kimi{\k20}no")
    s = pysubs2.SSAEvent(start=0, end=3000, style="OP English", text=r"{\an8}Your name")
    assert not dsm._events_match(p, s)


def test_song_events_different_lyrics_same_time_kept():
    p = pysubs2.SSAEvent(start=0, end=3000, style="OP Romaji", text=r"{\k20}kimi")
    s = pysubs2.SSAEvent(start=0, end=3000, style="OP-Romaji", text=r"{\k20}sora")
    assert not dsm._events_match(p, s)


def test_song_events_kanji_vs_latin_kept():
    p = pysubs2.SSAEvent(start=0, end=3000, style="OP", text=r"{\k20}君の")
    s = pysubs2.SSAEvent(start=0, end=3000, style="OP", text=r"{\k20}kimino")
    assert not dsm._events_match(p, s)


def test_song_events_same_romaji_different_syllable_splits_deduped():
    p = pysubs2.SSAEvent(start=0, end=3000, style="OP Romaji", text=r"{\k20}ki{\k20}mi")
    s = pysubs2.SSAEvent(start=200, end=3200, style="OP-Romaji", text=r"{\k40}kimi")
    assert dsm._events_match(p, s)


# --- Item 3 fix: bisect window performance bound ------------------------------


def test_cross_track_dedup_perf_bounded(tmp_path, monkeypatch):
    import time

    def tr(off):
        return [
            pysubs2.SSAEvent(
                start=i * 600 + off,
                end=i * 600 + off + 1500,
                style="Signs",
                text=f"{{\\pos(100,100)}}SIGN {i}",
            )
            for i in range(2000)
        ]

    t0 = pysubs2.SSAFile()
    t0.styles["Signs"] = pysubs2.SSAStyle()
    t0.events = tr(0)
    t1 = pysubs2.SSAFile()
    t1.styles["Signs"] = pysubs2.SSAStyle()
    t1.events = tr(100)

    calls = 0
    orig_match = dsm._events_match

    def counting_match(*args, **kwargs):
        nonlocal calls
        calls += 1
        return orig_match(*args, **kwargs)

    monkeypatch.setattr(dsm, "_events_match", counting_match)
    monkeypatch.setattr(dsm, "signs_sub_streams", lambda video, langs: [0, 1])

    def extract_fake(video, idx, out_path):
        (t0 if idx == 0 else t1).save(out_path)
        return True

    monkeypatch.setattr(dsm, "extract", extract_fake)
    dub_srt = tmp_path / "dub.srt"
    dub_srt.write_text("1\n00:00:01,000 --> 00:00:02,000\nDub\n\n", encoding="utf-8")
    out_ass = str(tmp_path / "out.ass")

    t_start = time.perf_counter()
    status, signs, dub = dsm.build("fake.mkv", str(dub_srt), out_ass)
    elapsed = time.perf_counter() - t_start

    assert status == "ok"
    assert calls < 50_000, f"too many checks: {calls} (quadratic scan not using bisect window)"
    assert elapsed < 3.0, f"took too long: {elapsed:.2f}s"


# --- Item 4: mutation coverage (primary selection & overlap thresholds) -------


def test_primary_track_selection_more_events_wins(tmp_path, monkeypatch, capsys):
    track0 = _sign_track(style_name="SignA", text="Tokyo Tower")
    track0.events[0].text = r"{\pos(100,200)\fs35}Tokyo Tower"
    track0.events[0].start = 1000
    track0.events[0].end = 3000

    track1 = _sign_track(style_name="SignB", text="Tokyo Tower")
    track1.events[0].text = r"{\pos(120,210)\fs40}Tokyo Tower"
    track1.events[0].start = 1000
    track1.events[0].end = 3000
    track1.events.append(pysubs2.SSAEvent(start=5000, end=7000, style="SignB", text=r"{\pos(200,300)}Shinjuku"))

    status, signs, dub, out_ass = _two_track_build(tmp_path, monkeypatch, track0, track1)
    assert status == "ok"
    assert signs == 2
    res = pysubs2.load(out_ass)
    sign_texts = [e.text for e in res.events if e.style != "Dubtitles"]
    assert r"{\pos(120,210)\fs40}Tokyo Tower" in sign_texts
    assert r"{\pos(100,200)\fs35}Tokyo Tower" not in sign_texts
    assert "cross-track dedup: dropped 1 duplicate event(s) from stream 0" in capsys.readouterr().out


def test_overlap_threshold_40_percent_kept(tmp_path, monkeypatch):
    track0 = _sign_track(style_name="Sign0", text="Same Sign")
    track0.events[0].start = 1000
    track0.events[0].end = 3000

    track1 = _sign_track(style_name="Sign1", text="Same Sign")
    track1.events[0].start = 2200
    track1.events[0].end = 4200

    status, signs, dub, out_ass = _two_track_build(tmp_path, monkeypatch, track0, track1)
    assert status == "ok"
    assert signs == 2


def test_overlap_threshold_60_percent_deduped(tmp_path, monkeypatch):
    track0 = _sign_track(style_name="Sign0", text="Same Sign")
    track0.events[0].start = 1000
    track0.events[0].end = 3000

    track1 = _sign_track(style_name="Sign1", text="Same Sign")
    track1.events[0].start = 1800
    track1.events[0].end = 3800

    status, signs, dub, out_ass = _two_track_build(tmp_path, monkeypatch, track0, track1)
    assert status == "ok"
    assert signs == 1


# --- Item 5: font attachment matching ----------------------------------------


def test_font_attachment_matching_unidirectional_and_unicode(tmp_path, monkeypatch):
    def resolve_font(candidate_font, attachments):
        track = _track_with_dialogue(fontname=candidate_font, style_name="Default")
        loaded_tracks = [{"subs": track, "src_events": track.events, "kept_events": []}]
        monkeypatch.setattr(dsm, "list_attachment_filenames", lambda v: attachments)
        return dsm.resolve_dialogue_font("fake.mkv", loaded_tracks, loaded_tracks[0])

    # False positives from reverse matching (norm_att in norm_font) must NOT match:
    # "Gill Sans" vs "Sans.ttf", "Arial Rounded MT Bold" vs "Arial.ttf", "Fontin Sans" vs "Font.ttf"
    assert resolve_font("Gill Sans", ["Sans.ttf"]) == "Trebuchet MS"
    assert resolve_font("Arial Rounded MT Bold", ["Arial.ttf"]) == "Trebuchet MS"
    assert resolve_font("Fontin Sans", ["Font.ttf"]) == "Trebuchet MS"

    # Forward matching (norm_font in norm_att) matches
    assert resolve_font("CC Wild Words", ["CCWildWords-Regular.ttf"]) == "CC Wild Words"
    assert resolve_font("Fontin Sans", ["FontinSans-Regular.otf"]) == "Fontin Sans"

    # Unicode / non-ASCII font matching
    assert resolve_font("ＭＳ ゴシック", ["ＭＳ ゴシック.ttf"]) == "ＭＳ ゴシック"


# --- Item 6: Z-order & style collisions ---------------------------------------


def test_secondary_sign_layer_preserved_and_style_conflict_logged(tmp_path, monkeypatch, capsys):
    track0 = pysubs2.SSAFile()
    track0.styles["Sign"] = pysubs2.SSAStyle(fontname="Arial", fontsize=40.0)
    track0.styles["OtherSign"] = pysubs2.SSAStyle(fontname="Arial", fontsize=30.0)
    track0.events = [
        pysubs2.SSAEvent(start=1000, end=3000, style="Sign", layer=1, text=r"{\pos(100,200)}Primary Banner"),
        pysubs2.SSAEvent(start=5000, end=7000, style="OtherSign", layer=1, text=r"{\pos(100,400)}Primary Sign 2"),
    ]

    track1 = pysubs2.SSAFile()
    track1.styles["Sign"] = pysubs2.SSAStyle(fontname="Comic Sans MS", fontsize=50.0)
    track1.styles["OtherSign"] = pysubs2.SSAStyle(fontname="Impact", fontsize=60.0)
    track1.events = [
        # Surviving secondary sign at the SAME time interval (1000-3000), higher layer (layer 2)
        pysubs2.SSAEvent(start=1000, end=3000, style="Sign", layer=2, text=r"{\pos(400,200)}Secondary Text"),
        # Duplicate secondary sign at 5000-7000 that gets dropped by dedup
        pysubs2.SSAEvent(start=5000, end=7000, style="OtherSign", layer=1, text=r"{\pos(100,400)}Primary Sign 2"),
    ]

    status, signs, dub, out_ass = _two_track_build(tmp_path, monkeypatch, track0, track1)
    assert status == "ok"
    assert signs == 3  # 2 primary + 1 surviving secondary
    res = pysubs2.load(out_ass)

    sec_ev = [e for e in res.events if "Secondary Text" in e.text][0]
    pri_ev = [e for e in res.events if "Primary Banner" in e.text][0]
    dub_ev = [e for e in res.events if e.style == "Dubtitles"][0]

    # Dubtitles is on layer 0; signs are shifted up by 1 layer
    assert dub_ev.layer == 0
    assert pri_ev.layer == 2
    assert sec_ev.layer == 3
    assert sec_ev.layer > pri_ev.layer > dub_ev.layer

    out = capsys.readouterr().out
    # Style collision logged for surviving secondary event's colliding style 'Sign'
    assert out.count("style conflict: 'Sign' — font/size differ, using first definition") == 1
    # Dropped secondary event's style 'OtherSign' should NOT trigger a style conflict log
    assert "style conflict: 'OtherSign'" not in out


# --- Follow-up 1: PlayRes declared as a float / padded / garbage -------------


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("1920", 1920),
        ("1920.0", 1920),
        ("1920.5", 1920),
        (" 1080 ", 1080),
        ("", 7),
        (None, 7),
        ("abc", 7),
        ("nan", 7),
        ("inf", 7),
        ("-5", 7),
    ],
)
def test_parse_playres_tolerates_floats_whitespace_and_garbage(raw, expected):
    assert dsm._parse_playres(raw, 7) == expected


def test_build_with_float_playres_merges_and_keeps_the_declared_canvas(tmp_path, monkeypatch):
    track0, track1 = _sign_track(text="first"), _sign_track(text="second")
    for t in (track0, track1):
        t.info["PlayResX"], t.info["PlayResY"] = "1920.0", "1080.5"
    status, _signs, _dub, out_ass = _two_track_build(tmp_path, monkeypatch, track0, track1)
    assert status == "ok"
    out = pysubs2.load(out_ass)
    assert (int(float(out.info["PlayResX"])), int(float(out.info["PlayResY"]))) == (1920, 1080)


# --- Follow-up 2: a chorus line differing by one word is not a duplicate -----


def test_song_chorus_lines_differing_by_one_word_are_kept():
    p = pysubs2.SSAEvent(start=0, end=3000, style="OP Romaji", text=r"{\k20}we will never give up on this dream")
    s = pysubs2.SSAEvent(start=0, end=3000, style="OP-Romaji", text=r"{\k20}we will never give in on this dream")
    assert not dsm._events_match(p, s)


def test_song_line_with_a_trailing_particle_is_still_collapsed():
    p = pysubs2.SSAEvent(start=0, end=3000, style="OP Romaji", text=r"{\k20}Shinjitsu")
    s = pysubs2.SSAEvent(start=0, end=3000, style="OP-Romaji", text=r"{\k20}Shinjitsu no")
    assert dsm._events_match(p, s)


def test_song_line_with_a_typo_in_one_word_is_still_collapsed():
    p = pysubs2.SSAEvent(start=0, end=3000, style="OP Romaji", text=r"{\k20}we will never give up on this dream")
    s = pysubs2.SSAEvent(start=0, end=3000, style="OP-Romaji", text=r"{\k20}we wil never give up on this dream")
    assert dsm._events_match(p, s)


# --- Follow-up 3: drawing proximity is 10% of PlayRes; unpositioned drawings compare paths ---


def _drawing(text, start=0, end=2000, style="Sign"):
    return pysubs2.SSAEvent(start=start, end=end, style=style, text=text)


def test_drawings_150px_apart_on_a_1280_canvas_are_kept():
    p = _drawing(r"{\p1\pos(100,100)}m 0 0 l 9 0 9 9")
    s = _drawing(r"{\p1\pos(250,100)}m 0 0 l 9 0 9 9", style="Signs")
    assert not dsm._events_match(p, s)


def test_drawings_within_10_percent_are_still_collapsed():
    p = _drawing(r"{\p1\pos(100,100)}m 0 0 l 9 0 9 9")
    s = _drawing(r"{\p1\pos(220,160)}m 0 0 l 9 0 9 9", style="Signs")
    assert dsm._events_match(p, s)


def test_the_window_follows_the_declared_play_res():
    p = _drawing(r"{\p1\pos(100,100)}m 0 0 l 9 0 9 9")
    s = _drawing(r"{\p1\pos(250,100)}m 0 0 l 9 0 9 9", style="Signs")
    assert dsm._events_match(p, s, (1920, 1080))


def test_unpositioned_drawings_with_different_paths_are_kept():
    p = _drawing(r"{\p1}m 0 0 l 100 0 100 100")
    s = _drawing(r"{\p1}m 0 0 b 5 5 9 9 3 3", style="Signs")
    assert not dsm._events_match(p, s)


def test_unpositioned_drawings_with_the_same_path_are_collapsed_whatever_the_spacing():
    p = _drawing(r"{\p1}m 0 0 l 100 0 100 100")
    s = _drawing("{\\p1}m  0 0\tl 100 0   100 100 ", style="Signs")
    assert dsm._events_match(p, s)


# --- Follow-up 4: a few very long primary events must not widen every other event's window ---


def _count_match_calls(tmp_path, monkeypatch, primary_extra):
    def tr(off):
        return [
            pysubs2.SSAEvent(start=i * 600 + off, end=i * 600 + off + 1500, style="Signs", text=f"{{\\pos(100,100)}}SIGN {i}")
            for i in range(2000)
        ]

    t0 = pysubs2.SSAFile()
    t0.styles["Signs"] = pysubs2.SSAStyle()
    t0.events = tr(0) + primary_extra
    t1 = pysubs2.SSAFile()
    t1.styles["Signs"] = pysubs2.SSAStyle()
    t1.events = tr(100)
    calls = 0
    orig_match = dsm._events_match

    def counting_match(*args, **kwargs):
        nonlocal calls
        calls += 1
        return orig_match(*args, **kwargs)

    monkeypatch.setattr(dsm, "_events_match", counting_match)
    status, signs, _dub, _out = _two_track_build(tmp_path, monkeypatch, t0, t1)
    assert status == "ok"
    return calls, signs


def test_long_primary_events_do_not_blow_up_the_number_of_comparisons(tmp_path, monkeypatch):
    base_calls, _ = _count_match_calls(tmp_path, monkeypatch, [])
    long_karaoke = [
        pysubs2.SSAEvent(start=i * 300_000, end=i * 300_000 + 120_000, style="OP", text=r"{\k20}la{\k20}la") for i in range(3)
    ]
    calls, _ = _count_match_calls(tmp_path, monkeypatch, long_karaoke)
    assert calls <= 3 * base_calls, f"{calls} comparisons vs {base_calls} without the long events"


def test_bisect_window_gives_the_same_survivors_as_a_full_scan(tmp_path, monkeypatch):
    import random

    texts = ["EXIT", "CAFE", "GATE", "OPEN"]

    def rand_track(rng, n, long_ones):
        t = pysubs2.SSAFile()
        t.styles["Signs"] = pysubs2.SSAStyle()
        for _ in range(n):
            start = rng.randrange(0, 600_000, 10)
            dur = rng.choice([0, 500, 2000, 8000])
            t.events.append(
                pysubs2.SSAEvent(start=start, end=start + dur, style="Signs", text=f"{{\\pos(10,10)}}{rng.choice(texts)}")
            )
        for _ in range(long_ones):
            start = rng.randrange(0, 400_000, 10)
            t.events.append(pysubs2.SSAEvent(start=start, end=start + 120_000, style="Signs", text=r"{\pos(10,10)}EXIT"))
        return t

    def kept(track):
        seen, out = set(), []
        for e in track.events:
            k = (int(e.start), int(e.end), e.style, e.layer, e.text)
            if dsm.keep_event(e) and k not in seen:
                seen.add(k)
                out.append(e)
        return out

    for seed in range(8):
        rng = random.Random(seed)
        t0, t1 = rand_track(rng, 120, seed % 3), rand_track(rng, 100, 0)
        primary, secondary = kept(t0), kept(t1)
        if len(secondary) > len(primary):  # build() takes the track with more kept events as the primary
            primary, secondary = secondary, primary
        expected = sorted(
            [(e.start, e.end, e.text) for e in primary]
            + [(e.start, e.end, e.text) for e in secondary if not any(dsm._events_match(p, e, (1280, 720)) for p in primary)]
        )
        sub = tmp_path / str(seed)
        sub.mkdir()
        _status, _signs, _dub, out_ass = _two_track_build(sub, monkeypatch, t0, t1)
        got = sorted((e.start, e.end, e.text) for e in pysubs2.load(out_ass).events if e.style != "Dubtitles")
        assert got == expected, f"seed {seed}"


# --- a track that loads but keeps no sign must stay an .srt, not become an .ass (fork 8588d94) ---------------------------
#
# A track that LOADS but keeps nothing is the ordinary no-signs episode: a mixed JA+EN dialogue track carries the spoken
# lines, keep_event() rejects every one of them, and only the dub dialogue is left. build() returned "no-signs" only when no
# stream loaded at all, so this case ran on and wrote an .ass holding nothing but the Dubtitles. As a sidecar that is an
# external .ass with nothing positioned in it, which forces a burn-in transcode on clients that would direct-play the .srt.


def _dialogue_only_track():
    """A track that parses cleanly and holds no sign: every event is plain Default dialogue."""
    t = pysubs2.SSAFile()
    t.styles["Default"] = pysubs2.SSAStyle()
    t.events = [
        pysubs2.SSAEvent(start=0, end=2000, style="Default", text="Just a spoken line."),
        pysubs2.SSAEvent(start=2000, end=4000, style="Default", text="Another spoken line."),
    ]
    return t


def test_a_loaded_track_with_no_kept_signs_builds_no_ass(tmp_path, monkeypatch):
    dub_srt = tmp_path / "dub.srt"
    dub_srt.write_text("1\n00:00:00,000 --> 00:00:01,000\nDub line\n\n", encoding="utf-8")
    track = _dialogue_only_track()
    monkeypatch.setattr(dsm, "signs_sub_streams", lambda video, langs: [0])
    monkeypatch.setattr(dsm, "extract", lambda video, idx, out: (track.save(out), True)[1])

    out_ass = str(tmp_path / "out.ass")
    status, signs, dub = dsm.build("fake-video.mkv", str(dub_srt), out_ass)

    assert (status, signs, dub) == ("no-signs", 0, 0), (status, signs, dub)
    assert not os.path.exists(out_ass), "no kept sign event -> no .ass at all"


def test_process_one_keeps_the_srt_when_the_track_had_no_kept_signs(tmp_path, monkeypatch):
    monkeypatch.setattr(common, "OUTPUT_ROOT", "")
    srt = tmp_path / ("ep" + dsm.SUFFIX)
    srt.write_text("1\n00:00:00,000 --> 00:00:01,000\nDub one\n\n", encoding="utf-8")
    track = _dialogue_only_track()
    monkeypatch.setattr(dsm, "signs_sub_streams", lambda video, langs: [0])
    monkeypatch.setattr(dsm, "extract", lambda video, idx, out: (track.save(out), True)[1])
    monkeypatch.setattr(dsm, "find_video", lambda stem: str(tmp_path / "ep.mkv"))
    monkeypatch.setattr(dsm.os, "chown", lambda *a, **k: None)

    assert dsm.process_one(str(srt)) == "no-signs"

    stem = str(srt)[: -len(dsm.SUFFIX)]
    assert srt.exists(), "the dialogue-only .srt must survive (mux's fallback depends on it)"
    assert not os.path.exists(stem + ".eng.dubtitles.ass")
    assert not os.path.exists(stem + ".eng.dubtitles.ass.part")
    rec = common.read_stages(stem)["signs"]
    assert (rec["outcome"], rec["detail"]) == ("ok", "no-signs"), rec


# --- sidecar output keeps only fonts every player has (the fonts ride inside the mkv, not beside a sidecar) --------------


def _dialogue_font_after_build(tmp_path, monkeypatch, fontname, attachments):
    track = _track_with_dialogue(fontname=fontname, style_name="Default")
    monkeypatch.setattr(dsm, "signs_sub_streams", lambda video, langs: [0])
    monkeypatch.setattr(dsm, "extract", lambda video, idx, out: track.save(out) or True)
    monkeypatch.setattr(dsm, "list_attachment_filenames", lambda video: attachments)
    dub_srt = tmp_path / "dub.srt"
    dub_srt.write_text("1\n00:00:01,000 --> 00:00:02,000\nDub line\n\n", encoding="utf-8")
    out_ass = str(tmp_path / "out.ass")
    status, _signs, _dub = dsm.build("fake.mkv", str(dub_srt), out_ass)
    assert status == "ok"
    return pysubs2.load(out_ass).styles["Dubtitles"].fontname


def test_sidecar_mode_ignores_an_attached_font_the_sidecar_cannot_carry(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("OUTPUT_MODE", "sidecar")
    assert _dialogue_font_after_build(tmp_path, monkeypatch, "WildWords", ["wildwords-regular.ttf"]) == "Trebuchet MS"
    assert "sidecar output: font 'WildWords' not in safe set" in capsys.readouterr().out


def test_sidecar_mode_keeps_a_safe_set_font(tmp_path, monkeypatch):
    monkeypatch.setenv("OUTPUT_MODE", "sidecar")
    assert _dialogue_font_after_build(tmp_path, monkeypatch, "Verdana", []) == "Verdana"


def test_sidecar_mode_does_not_even_look_at_the_attachments(tmp_path, monkeypatch):
    monkeypatch.setenv("OUTPUT_MODE", "sidecar")
    calls = []
    track = _track_with_dialogue(fontname="WildWords", style_name="Default")
    monkeypatch.setattr(dsm, "signs_sub_streams", lambda video, langs: [0])
    monkeypatch.setattr(dsm, "extract", lambda video, idx, out: track.save(out) or True)
    monkeypatch.setattr(dsm, "list_attachment_filenames", lambda video: calls.append(video) or ["wildwords.ttf"])
    dub_srt = tmp_path / "dub.srt"
    dub_srt.write_text("1\n00:00:01,000 --> 00:00:02,000\nDub line\n\n", encoding="utf-8")
    assert dsm.build("fake.mkv", str(dub_srt), str(tmp_path / "out.ass"))[0] == "ok"
    assert calls == [], "a sidecar has no use for the attachment list (it costs an ffprobe per episode)"


def test_mux_mode_still_keeps_an_attached_font(tmp_path, monkeypatch):
    monkeypatch.setenv("OUTPUT_MODE", "mux")
    assert _dialogue_font_after_build(tmp_path, monkeypatch, "WildWords", ["wildwords-regular.ttf"]) == "WildWords"


# --- Issue #40: read attached font family names and carry the fansub look -------


def _minimal_sfnt(family, typographic_family=None):
    records = []
    strings = b""
    names = [(1, family)]
    if typographic_family is not None:
        names.append((16, typographic_family))
    for name_id, value in names:
        enc = value.encode("utf-16-be")
        records.append((3, 1, 0x0409, name_id, len(enc), len(strings)))
        strings += enc
    name_table = struct.pack(">HHH", 0, len(records), 6 + 12 * len(records))
    for rec in records:
        name_table += struct.pack(">HHHHHH", *rec)
    name_table += strings
    header = struct.pack(">IHHHH", 0x00010000, 1, 0, 0, 0)
    rec = b"name" + struct.pack(">III", 0, 28, len(name_table))
    return header + rec + name_table


def _minimal_ttc(*families):
    count = len(families)
    cursor = 12 + 4 * count
    faces = []
    offsets = []
    for family in families:
        blob = bytearray(_minimal_sfnt(family))
        blob[20:24] = struct.pack(">I", cursor + 28)
        faces.append(bytes(blob))
        offsets.append(cursor)
        cursor += len(blob)
    head = b"ttcf" + struct.pack(">II", 0x00010000, count)
    return head + b"".join(struct.pack(">I", o) for o in offsets) + b"".join(faces)


def _patch_extracted_attachment(monkeypatch, blob, filename="a1b2c3.ttf", size=None):
    monkeypatch.setattr(dsm, "list_attachment_filenames", lambda video: [filename])
    entries = [{"id": 1, "file_name": filename, "size": len(blob) if size is None else size}]
    monkeypatch.setattr(dsm, "_list_attachment_entries", lambda video: entries)

    def fake_extract(video, entry, dest):
        with open(dest, "wb") as fh:
            fh.write(blob)
        return True

    monkeypatch.setattr(dsm, "_extract_attachment", fake_extract)


def _dialogue_build_with_tracks(tmp_path, monkeypatch, track0, track1, fontname):
    monkeypatch.setattr(dsm, "list_attachment_filenames", lambda video: [fontname.lower().replace(" ", "") + ".ttf"])
    status, _signs, _dub, out_ass = _two_track_build(tmp_path, monkeypatch, track0, track1)
    assert status == "ok"
    return pysubs2.load(out_ass)


def _look_build(tmp_path, monkeypatch, source_play_y, target_play_y, fontsize=40.0, bold=False, italic=False):
    target = _sign_track(text="target sign")
    target.info["PlayResX"] = str(round(target_play_y * 16 / 9))
    target.info["PlayResY"] = str(target_play_y)
    source = _track_with_dialogue(fontname="Verdana", style_name="Default")
    source.info["PlayResX"] = str(round(source_play_y * 16 / 9))
    source.info["PlayResY"] = str(source_play_y)
    sty = source.styles["Default"]
    sty.fontsize = fontsize
    sty.bold = bold
    sty.italic = italic
    monkeypatch.setattr(dsm, "list_attachment_filenames", lambda video: [])
    status, _signs, _dub, out_ass = _two_track_build(tmp_path, monkeypatch, target, source)
    assert status == "ok"
    return pysubs2.load(out_ass).styles["Dubtitles"]


def test_read_font_families_from_sfnt_and_ttc(tmp_path):
    sfnt = tmp_path / "font.ttf"
    sfnt.write_bytes(_minimal_sfnt("Gandhi Sans", "Gandhi Sans Display"))
    families = dsm.read_font_families(str(sfnt))
    assert "Gandhi Sans" in families
    assert "Gandhi Sans Display" in families

    ttc = tmp_path / "fonts.ttc"
    ttc.write_bytes(_minimal_ttc("Gandhi Sans", "Another Family"))
    families = dsm.read_font_families(str(ttc))
    assert {"Gandhi Sans", "Another Family"} <= set(families)


def test_read_font_families_handles_garbage_and_huge_declared_table(tmp_path):
    garbage = tmp_path / "garbage.ttf"
    garbage.write_bytes(b"not a font at all" * 500)
    assert dsm.read_font_families(str(garbage)) == []

    huge = tmp_path / "huge.ttf"
    header = struct.pack(">IHHHH", 0x00010000, 1, 0, 0, 0)
    rec = b"name" + struct.pack(">III", 0, 28, 10**9)
    huge.write_bytes(header + rec + struct.pack(">HHH", 0, 1, 18))
    assert dsm.read_font_families(str(huge)) == []


def test_fansub_font_family_match_with_mismatched_filename(tmp_path, monkeypatch, capsys):
    _patch_extracted_attachment(monkeypatch, _minimal_sfnt("Gandhi Sans"), "a1b2c3.ttf")
    assert _dialogue_font_after_build(tmp_path, monkeypatch, "Gandhi Sans", ["a1b2c3.ttf"]) == "Gandhi Sans"
    out = capsys.readouterr().out
    assert "font: 'Gandhi Sans' (attached-by-family)" in out
    assert "attached-by-filename" not in out


def test_fansub_font_ttc_family_match_with_mismatched_filename(tmp_path, monkeypatch, capsys):
    _patch_extracted_attachment(monkeypatch, _minimal_ttc("Other Sans", "Gandhi Sans"), "collection.ttc")
    assert _dialogue_font_after_build(tmp_path, monkeypatch, "Gandhi Sans", ["collection.ttc"]) == "Gandhi Sans"
    assert "font: 'Gandhi Sans' (attached-by-family)" in capsys.readouterr().out


def test_fansub_font_garbage_attachment_falls_back_to_default(tmp_path, monkeypatch, capsys):
    _patch_extracted_attachment(monkeypatch, b"garbage bytes" * 200, "a1b2c3.ttf")
    assert _dialogue_font_after_build(tmp_path, monkeypatch, "Gandhi Sans", ["a1b2c3.ttf"]) == "Trebuchet MS"
    out = capsys.readouterr().out
    assert "font: 'Trebuchet MS' (fallback)" in out


def test_fansub_font_huge_attachment_is_skipped_before_extraction(tmp_path, monkeypatch):
    entries = [{"id": 1, "file_name": "a1b2c3.ttf", "size": dsm.MAX_ATTACHMENT_BYTES + 1}]
    monkeypatch.setattr(dsm, "_list_attachment_entries", lambda video: entries)

    def should_not_extract(video, entry, dest):
        raise AssertionError("a huge attachment must not be extracted")

    monkeypatch.setattr(dsm, "_extract_attachment", should_not_extract)
    assert _dialogue_font_after_build(tmp_path, monkeypatch, "Gandhi Sans", ["a1b2c3.ttf"]) == "Trebuchet MS"


def test_fansub_font_no_attachments_does_not_read_family_names(tmp_path, monkeypatch):
    called = []
    monkeypatch.setattr(dsm, "_list_attachment_entries", lambda video: called.append(video) or [])
    assert _dialogue_font_after_build(tmp_path, monkeypatch, "Gandhi Sans", []) == "Trebuchet MS"
    assert called == []


def test_fansub_font_attached_by_filename_logs_reason(tmp_path, monkeypatch, capsys):
    assert _dialogue_font_after_build(tmp_path, monkeypatch, "Gandhi Sans", ["gandhi-sans-regular.ttf"]) == "Gandhi Sans"
    assert "font: 'Gandhi Sans' (attached-by-filename)" in capsys.readouterr().out


def test_fansub_font_safe_set_logs_reason_and_keeps_font(tmp_path, monkeypatch, capsys):
    assert _dialogue_font_after_build(tmp_path, monkeypatch, "Verdana", []) == "Verdana"
    assert "font: 'Verdana' (safe set)" in capsys.readouterr().out


def test_fansub_look_scales_fontsize_across_playresy(tmp_path, monkeypatch):
    sty = _look_build(tmp_path, monkeypatch, source_play_y=720, target_play_y=1080, fontsize=40.0, bold=False, italic=True)
    assert sty.fontname == "Verdana"
    assert sty.fontsize == pytest.approx(60.0)
    assert sty.bold is False
    assert sty.italic is True


def test_fansub_look_clamps_extreme_fontsizes(tmp_path, monkeypatch):
    small = _look_build(tmp_path, monkeypatch, source_play_y=720, target_play_y=1080, fontsize=1.0)
    large = _look_build(tmp_path, monkeypatch, source_play_y=720, target_play_y=1080, fontsize=500.0)
    assert small.fontsize == pytest.approx(round(1080 * dsm.FANSUB_LOOK_MIN_FS_FRACTION, 1))
    assert large.fontsize == pytest.approx(round(1080 * dsm.FANSUB_LOOK_MAX_FS_FRACTION, 1))


def test_fansub_look_keeps_outline_shadow_colours_and_margins(tmp_path, monkeypatch):
    monkeypatch.setenv("DUB_FANSUB_LOOK", "0")
    baseline = _look_build(tmp_path, monkeypatch, source_play_y=720, target_play_y=720, fontsize=70.0, bold=False, italic=True)
    monkeypatch.setenv("DUB_FANSUB_LOOK", "1")
    looked = _look_build(tmp_path, monkeypatch, source_play_y=720, target_play_y=720, fontsize=70.0, bold=False, italic=True)
    for attr in ("outline", "shadow", "primarycolor", "outlinecolor", "alignment", "marginv"):
        assert getattr(looked, attr) == getattr(baseline, attr), attr
    assert looked.bold is False and looked.italic is True
    assert looked.fontsize != baseline.fontsize


def test_fansub_look_switch_off_keeps_font_but_default_look(tmp_path, monkeypatch):
    monkeypatch.setenv("DUB_FANSUB_LOOK", "0")
    sty = _look_build(tmp_path, monkeypatch, source_play_y=720, target_play_y=720, fontsize=80.0, bold=False, italic=True)
    assert sty.fontname == "Verdana"
    assert sty.fontsize == pytest.approx(42.0)
    assert sty.bold is True
    assert sty.italic is False


def test_fansub_font_switch_off_never_changes_font_or_look(tmp_path, monkeypatch):
    monkeypatch.setenv("DUB_FANSUB_FONT", "0")
    sty = _look_build(tmp_path, monkeypatch, source_play_y=720, target_play_y=720, fontsize=80.0, bold=False, italic=True)
    assert sty.fontname == "Trebuchet MS"
    assert sty.fontsize == pytest.approx(42.0)
    assert sty.bold is True
    assert sty.italic is False


def test_attachment_extraction_reads_a_real_ffmpeg_attached_font(tmp_path):
    """The real ffmpeg dump_attachment path parses a font we attached to a temp MKV."""
    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg is not installed")
    font = tmp_path / "a1b2c3.ttf"
    font.write_bytes(_minimal_sfnt("Gandhi Sans"))
    video = tmp_path / "video.mkv"
    made = subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=16x16:d=1",
            "-c:v",
            "mpeg4",
            "-attach",
            str(font),
            "-metadata:s:t",
            "mimetype=application/x-truetype-font",
            str(video),
        ],
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
        timeout=30,
    )
    if made.returncode != 0:
        pytest.skip("ffmpeg cannot create an MKV fixture here: " + made.stderr.strip())
    assert "Gandhi Sans" in dsm.read_attachment_families(str(video))


# --- probe/extraction failures are not no-signs and must be retried ------------


def test_probe_failure_is_not_recorded_as_no_signs(tmp_path, monkeypatch):
    common.OUTPUT_ROOT = ""
    srt = str(tmp_path / ("ep" + dsm.SUFFIX))
    open(srt, "w").close()
    stem = srt[: -len(dsm.SUFFIX)]
    monkeypatch.setattr(dsm, "find_video", lambda s: str(tmp_path / "ep.mkv"))

    def boom(video, langs):
        raise common.SubtitleProbeError("ffprobe timed out")

    monkeypatch.setattr(dsm, "signs_sub_streams", boom)

    assert dsm.process_one(srt) == "probe-failed"
    rec = common.read_stages(stem)["signs"]
    assert (rec["outcome"], rec["detail"]) == ("build-error", "probe-failed")
    assert os.path.exists(srt), "the srt must stay so the next pass retries"
    assert not os.path.exists(stem + ".eng.dubtitles.ass")


def test_extraction_timeout_is_a_build_error_and_keeps_the_srt(tmp_path, monkeypatch):
    common.OUTPUT_ROOT = ""
    srt = str(tmp_path / ("ep" + dsm.SUFFIX))
    open(srt, "w").close()
    stem = srt[: -len(dsm.SUFFIX)]
    monkeypatch.setattr(dsm, "find_video", lambda s: str(tmp_path / "ep.mkv"))
    monkeypatch.setattr(dsm, "signs_sub_streams", lambda video, langs: [0])

    def boom(video, idx, out):
        raise subprocess.TimeoutExpired("ffmpeg", 180)

    monkeypatch.setattr(dsm, "extract", boom)

    assert dsm.process_one(srt) == "extract-failed"
    rec = common.read_stages(stem)["signs"]
    assert (rec["outcome"], rec["detail"]) == ("build-error", "extract-failed")
    assert os.path.exists(srt), "the srt must stay so the next pass retries"


def test_partial_stream_extraction_failure_is_not_recorded_as_done(tmp_path, monkeypatch):
    dub_srt = tmp_path / "dub.srt"
    dub_srt.write_text("1\n00:00:00,000 --> 00:00:01,000\nDub line\n\n", encoding="utf-8")
    track = _sign_track()
    monkeypatch.setattr(dsm, "signs_sub_streams", lambda video, langs: [0, 1])

    def extract(video, idx, out):
        if idx == 0:
            track.save(out)
            return True
        return False

    monkeypatch.setattr(dsm, "extract", extract)
    assert dsm.build("fake.mkv", str(dub_srt), str(tmp_path / "out.ass")) == ("extract-failed", 0, 0)


@pytest.mark.parametrize("partial_kind", ["header-only", "one-sign"])
def test_nonzero_ffmpeg_exit_with_partial_ass_is_extract_failed(tmp_path, monkeypatch, partial_kind):
    """A real extract_sub returning rc=1 after writing a partial ASS (empty header-only or
    one truncated sign) must not let build() report no-signs or ok."""
    dub_srt = tmp_path / "dub.srt"
    dub_srt.write_text("1\n00:00:00,000 --> 00:00:01,000\nDub line\n\n", encoding="utf-8")
    monkeypatch.setattr(dsm, "signs_sub_streams", lambda video, langs: [0])
    monkeypatch.setattr(common, "resolve_ssh_remote", lambda v: None)

    def bad(cmd, **kw):
        track = pysubs2.SSAFile()
        if partial_kind == "one-sign":
            track.events.append(pysubs2.SSAEvent(start=0, end=1000, text=r"{\pos(100,100)}partial", style="Default"))
        track.save(cmd[-1])
        return subprocess.CompletedProcess(cmd, 1, stdout=b"", stderr=b"io error")

    monkeypatch.setattr(common.subprocess, "run", bad)
    assert dsm.build("fake.mkv", str(dub_srt), str(tmp_path / "out.ass")) == ("extract-failed", 0, 0)


def test_dub_dialogue_override_tags_do_not_reach_ass(tmp_path, monkeypatch):
    track = pysubs2.SSAFile()
    track.styles["Signs"] = pysubs2.SSAStyle()
    track.events = [pysubs2.SSAEvent(start=0, end=1000, style="Signs", text=r"{\pos(1,1)}a sign")]
    monkeypatch.setattr(dsm, "signs_sub_streams", lambda video, langs: [0])
    monkeypatch.setattr(dsm, "extract", lambda video, idx, out: track.save(out) or True)
    dub_srt = tmp_path / "dub.srt"
    dub_srt.write_text("1\n00:00:00,000 --> 00:00:01,000\n{\\an8}Hello there.\n\n", encoding="utf-8")
    out_ass = str(tmp_path / "out.ass")

    status, signs, dub = dsm.build("fake-video.mkv", str(dub_srt), out_ass)

    assert status == "ok" and signs == 1 and dub == 1
    dialogue = [e for e in pysubs2.load(out_ass).events if e.style == "Dubtitles"]
    assert len(dialogue) == 1
    assert "{" not in dialogue[0].text and "\\" not in dialogue[0].text
    assert dialogue[0].plaintext.strip() == "Hello there."


@pytest.mark.parametrize(
    "cue, expected",
    [
        ("I think we should go\nto the harbor now.", [r"I think we should go\Nto the harbor now."]),
        ("{\\an8}", []),
    ],
)
def test_dub_dialogue_keeps_line_breaks_and_drops_empty_cues(tmp_path, monkeypatch, cue, expected):
    track = pysubs2.SSAFile()
    track.styles["Signs"] = pysubs2.SSAStyle()
    track.events = [pysubs2.SSAEvent(start=0, end=1000, style="Signs", text=r"{\pos(1,1)}a sign")]
    monkeypatch.setattr(dsm, "signs_sub_streams", lambda video, langs: [0])
    monkeypatch.setattr(dsm, "extract", lambda video, idx, out: track.save(out) or True)
    dub_srt = tmp_path / "dub.srt"
    dub_srt.write_text(f"1\n00:00:00,000 --> 00:00:01,000\n{cue}\n\n", encoding="utf-8")
    out_ass = str(tmp_path / "out.ass")

    status, _, dub = dsm.build("fake-video.mkv", str(dub_srt), out_ass)

    assert status == "ok" and dub == len(expected)
    assert [e.text for e in pysubs2.load(out_ass).events if e.style == "Dubtitles"] == expected
