"""Issue #279: an old subtitle is never republished as current.

A sidecar is fresh work only for the exact video it was built for: either a valid
stamp already records it, or a pending-delivery marker names that video's size+mtime.
Everything else is "awaiting-regeneration" and generate.py's job.
"""

import json
import os
import sys
import types

import pytest

import common
import decisions
import mux
import review_apply
import review_status


@pytest.fixture(autouse=True)
def _default_sidecar_env(tmp_path, monkeypatch):
    # conftest.py defaults every test to OUTPUT_MODE=mux; these tests describe the default
    # sidecar flow unless a test explicitly sets mux mode.
    for key in ("OUTPUT_MODE", "OUTPUT_SUFFIX"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(common, "OUTPUT_ROOT", "")
    # Apply's waiting_state containment requires the episode to sit under a configured root.
    monkeypatch.setenv("MERGE_ROOTS", str(tmp_path))


SRT = ".eng.dubtitles.srt"
ASS = ".eng.dubtitles.ass"
STAMP = common.STAMP_SUFFIX
PENDING = ".dubtitles.pending.json"
CONF = ".dubtitles.conf.json"
VIDEO_BYTES = b"original-video-bytes"


class SimulatedDeath(BaseException):
    """A process death that no production except clause catches."""


def _episode(tmp_path, artifact=SRT, ext=".mkv", name="ep"):
    video = tmp_path / (name + ext)
    video.write_bytes(VIDEO_BYTES)
    stem = str(tmp_path / name)
    with open(stem + artifact, "w") as f:
        f.write("1\n00:00:01,000 --> 00:00:02,000\nHello.\n")
    return str(video), stem


def _replace_video(video, payload=VIDEO_BYTES + b"-a-better-release"):
    with open(video, "wb") as f:
        f.write(payload)


def _write_words_doc(stem, video):
    st = os.stat(video)
    doc = {
        "transcribe_version": common.TRANSCRIBE_VERSION,
        "video_size": st.st_size,
        "video_mtime": st.st_mtime,
        "words": [{"text": "Hello.", "start": 0.0, "end": 1.0, "prob": 0.9, "seg": 0}],
    }
    with open(common.out_for(stem + common.WORDS_SUFFIX), "w") as f:
        json.dump(doc, f)


def _generate():
    if "faster_whisper" not in sys.modules:
        fake = types.ModuleType("faster_whisper")
        fake.WhisperModel = object
        sys.modules["faster_whisper"] = fake
    import generate

    return generate


# --- the pending-delivery marker ---------------------------------------------------------


def test_pending_marker_is_bound_to_the_exact_video(tmp_path):
    video, stem = _episode(tmp_path)
    common.write_pending(stem, video)
    assert common.pending_matches(stem, video) is True
    _replace_video(video)
    assert common.pending_matches(stem, video) is False
    common.clear_pending(stem)
    assert not os.path.exists(stem + PENDING)


def test_pending_marker_rejects_malformed_documents(tmp_path):
    video, stem = _episode(tmp_path)
    st = os.stat(video)
    for bad in (
        "not json",
        "[]",
        json.dumps({"size": st.st_size}),
        json.dumps({"size": True, "mtime": st.st_mtime}),
        json.dumps({"size": st.st_size, "mtime": "soon"}),
        json.dumps({"size": st.st_size, "mtime": float("nan")}),
    ):
        with open(stem + PENDING, "w") as f:
            f.write(bad)
        assert common.pending_matches(stem, video) is False, bad


def test_write_pending_from_a_stamp_binds_the_old_video_not_the_replacement(tmp_path):
    video, stem = _episode(tmp_path)
    common.write_stamp(stem + STAMP, video, mode="sidecar")
    old = common.read_stamp(stem + STAMP)
    _replace_video(video)
    common.write_pending(stem, stamp=old)
    assert common.pending_matches(stem, video) is False, "a rework of old cards must not bind the replacement video"
    common.write_pending(stem, video)
    assert common.pending_matches(stem, video) is True


def test_write_pending_never_falls_back_to_an_implicit_video(tmp_path):
    video, stem = _episode(tmp_path)
    assert common.write_pending(stem) is False
    assert not os.path.exists(stem + PENDING)
    assert common.write_pending(stem, stamp={"muxed": True}) is False
    assert not os.path.exists(stem + PENDING)
    assert common.write_pending(stem, video=video) is True
    assert common.pending_matches(stem, video) is True


def test_write_pending_inherits_an_existing_marker_when_the_stamp_has_no_identity(tmp_path):
    video, stem = _episode(tmp_path)
    common.write_pending(stem, video)
    st = os.stat(video)
    _replace_video(video)
    assert common.write_pending(stem, stamp={"muxed": True}) is True
    doc = common.read_pending(stem)
    assert (doc["size"], doc["mtime"]) == (st.st_size, st.st_mtime)
    assert common.pending_matches(stem, video) is False


# --- delivery_state: only proof of freshness grants work ---------------------------------


@pytest.mark.parametrize("artifact", [SRT, ASS])
def test_an_old_sidecar_without_stamp_or_marker_is_held(tmp_path, artifact):
    video, stem = _episode(tmp_path, artifact=artifact)
    before = open(stem + artifact, "rb").read()
    assert common.delivery_state(stem) == "awaiting-regeneration"
    assert mux.process(video, apply=True) == "awaiting-regeneration"
    assert not os.path.exists(stem + STAMP)
    assert open(stem + artifact, "rb").read() == before


def test_a_replaced_video_with_a_leftover_newer_than_the_stamp_is_held(tmp_path):
    video, stem = _episode(tmp_path)
    common.write_pending(stem, video)
    assert mux.process(video, apply=True) == "sidecar"
    old_stamp = open(stem + STAMP).read()
    _replace_video(video)
    os.utime(stem + SRT, (2_000_000_000, 2_000_000_000))
    assert common.delivery_state(stem) == "awaiting-regeneration"
    assert mux.process(video, apply=True) == "awaiting-regeneration"
    assert open(stem + STAMP).read() == old_stamp
    assert open(stem + SRT).read().endswith("Hello.\n")


@pytest.mark.parametrize("artifact", [SRT, ASS])
def test_a_fresh_pending_sidecar_is_delivered_exactly_once(tmp_path, artifact):
    video, stem = _episode(tmp_path, artifact=artifact)
    common.write_pending(stem, video)
    assert common.delivery_state(stem) == "work"
    assert mux.process(video, apply=True) == "sidecar"
    assert common.stamp_valid(common.read_stamp(stem + STAMP), video)
    assert not os.path.exists(stem + PENDING), "the marker must not survive delivery"
    assert mux.process(video, apply=True) == "already-sidecar"
    os.remove(stem + STAMP)
    assert common.delivery_state(stem) == "awaiting-regeneration", "a later stamp removal must not republish"
    assert mux.process(video, apply=True) == "awaiting-regeneration"


def test_a_valid_stamp_wins_over_a_leftover_marker_and_any_pass_clears_it(tmp_path, capsys):
    video, stem = _episode(tmp_path)
    common.write_pending(stem, video)
    assert mux.process(video, apply=True) == "sidecar"
    with open(stem + PENDING, "w") as f:
        json.dump({"size": os.stat(video).st_size, "mtime": os.stat(video).st_mtime, "at": 1.0}, f)
    assert common.delivery_state(stem) == "delivered"
    assert not os.path.exists(stem + PENDING), "a pass that sees a valid stamp deletes the leftover marker"
    os.remove(stem + STAMP)
    assert common.delivery_state(stem) == "awaiting-regeneration"


def test_no_video_still_means_work(tmp_path):
    stem = str(tmp_path / "ep")
    with open(stem + SRT, "w") as f:
        f.write("x")
    assert common.delivery_state(stem) == "work"


# --- marker consumption ordering: stamp FIRST, marker clear AFTER ------------------------


def test_a_failed_sidecar_stamp_write_keeps_the_pending_marker(tmp_path, monkeypatch):
    video, stem = _episode(tmp_path)
    common.write_pending(stem, video)
    monkeypatch.setenv("OUTPUT_SUFFIX", ".dub.en")

    def boom(*a, **k):
        raise OSError("read-only")

    monkeypatch.setattr(mux, "write_stamp", boom)
    assert mux.process(video, apply=True) == "sidecar-write-failed"
    assert os.path.exists(stem + SRT) and not os.path.exists(stem + ".dub.en.srt")
    assert common.pending_matches(stem, video), "stamp did not land, so the fresh sidecar is still pending"
    assert common.delivery_state(stem) == "work"


def test_process_death_between_sidecar_stamp_and_marker_clear_is_recovered(tmp_path, monkeypatch):
    video, stem = _episode(tmp_path)
    common.write_pending(stem, video)
    real_clear = mux.clear_pending

    def die(_stem):
        raise SimulatedDeath("killed before the marker clear")

    monkeypatch.setattr(mux, "clear_pending", die)
    with pytest.raises(SimulatedDeath):
        mux.process(video, apply=True)
    assert common.stamp_valid(common.read_stamp(stem + STAMP), video), "the stamp is written FIRST"
    assert os.path.exists(stem + PENDING), "the marker is cleared AFTER the stamp, so a crash leaves it behind"
    monkeypatch.setattr(mux, "clear_pending", real_clear)
    assert common.delivery_state(stem) == "delivered", "the valid stamp wins and clears the marker on the next pass"
    assert not os.path.exists(stem + PENDING)
    os.remove(stem + STAMP)
    assert common.delivery_state(stem) == "awaiting-regeneration"
    assert mux.process(video, apply=True) == "awaiting-regeneration"


def _mux_delivery_stubs(monkeypatch, payload=b"muxed-complete-payload"):
    monkeypatch.setattr(common, "OUTPUT_ROOT", "")
    monkeypatch.setenv("OUTPUT_MODE", "mux")
    monkeypatch.setattr(mux, "identify", lambda p: {"tracks": [{"id": 0, "type": "audio", "properties": {"language": "eng"}}]})
    monkeypatch.setattr(mux, "verify", lambda orig, out: "ok")
    monkeypatch.setattr(mux.os, "chown", lambda *a, **kw: None)
    monkeypatch.setattr(mux.subprocess, "run", lambda cmd, **kw: open(cmd[cmd.index("-o") + 1], "wb").write(payload))


def test_process_death_between_mux_stamp_and_marker_clear_is_recovered(tmp_path, monkeypatch):
    video, stem = _episode(tmp_path)
    common.write_pending(stem, video)
    _mux_delivery_stubs(monkeypatch)
    real_clear = mux.clear_pending

    def die(_stem):
        raise SimulatedDeath("killed after finalize, before the marker clear")

    monkeypatch.setattr(mux, "clear_pending", die)
    with pytest.raises(SimulatedDeath):
        mux.process(video, apply=True)
    assert common.stamp_valid(common.read_stamp(stem + STAMP), video), "the valid mux stamp landed FIRST"
    assert os.path.exists(stem + PENDING)
    monkeypatch.setattr(mux, "clear_pending", real_clear)
    assert common.delivery_state(stem) == "delivered"
    assert not os.path.exists(stem + PENDING)
    os.remove(stem + STAMP)
    assert common.delivery_state(stem) == "awaiting-regeneration"
    assert mux.process(video, apply=True) == "awaiting-regeneration", "the old sidecar left by the crash must not be re-muxed"


# --- generate: fresh work writes the marker; upgrade gap closes on stored words ----------


def test_the_upgrade_gap_rebuilds_from_stored_words_without_gpu(tmp_path, monkeypatch):
    generate = _generate()
    video, stem = _episode(tmp_path, artifact=ASS)
    doc = {"words": [], "segments": [], "audio_duration": 1.0}
    monkeypatch.setattr(generate, "read_words", lambda *a, **k: doc)
    monkeypatch.setattr(generate, "decoder_identity", lambda: None)

    def fake_text_stages(stem_, *a, **k):
        with open(stem_ + SRT, "w") as f:
            f.write("1\n00:00:01,000 --> 00:00:02,000\nRebuilt.\n")
        return "ok"

    monkeypatch.setattr(generate, "text_stages", fake_text_stages)
    assert generate._tier_for_file(video) == "text", "stored words => the cheap tier, never the decoder"
    assert generate.process_text(video) == "ok"
    assert os.path.exists(stem + ASS + ".stale") and not os.path.exists(stem + ASS)
    assert common.pending_matches(stem, video)
    assert common.delivery_state(stem) == "work"
    assert mux.process(video, apply=True) == "sidecar"
    assert "Rebuilt." in open(stem + SRT).read()
    assert mux.process(video, apply=True) == "already-sidecar"


def test_an_unstamped_sidecar_without_words_is_held_visibly_and_never_transcribed(tmp_path, monkeypatch, capsys):
    generate = _generate()
    video, stem = _episode(tmp_path)
    monkeypatch.setattr(generate, "read_words", lambda *a, **k: None)
    assert generate._tier_for_file(video) is None
    reason = generate._held_unverified_reason(video)
    assert reason and "stamp" in reason and "words" in reason and "remove" in reason
    generate._log_held_unverified([video])
    out = capsys.readouterr().out
    assert "HELD" in out and os.path.basename(video) in out and "remove the sidecar" in out


def test_a_fresh_pending_sidecar_is_not_counted_as_generate_work(tmp_path, monkeypatch):
    generate = _generate()
    video, stem = _episode(tmp_path)
    common.write_pending(stem, video)
    monkeypatch.setattr(generate, "read_words", lambda *a, **k: {"words": []})
    assert generate._tier_for_file(video) is None
    # needs_work() is the pre-filter: it must skip fresh work that belongs to merge_pass.
    fn = None
    for const in generate.main.__code__.co_consts:
        if isinstance(const, type(generate.main.__code__)) and const.co_name == "needs_work":
            fn = types.FunctionType(const, vars(generate))
    assert fn is not None
    assert fn(video) is False


def test_generate_park_stale_sidecars_parks_an_unmarked_leftover_newer_than_the_stamp(tmp_path, monkeypatch):
    generate = _generate()
    video, stem = _episode(tmp_path)
    common.write_pending(stem, video)
    assert mux.process(video, apply=True) == "sidecar"
    _replace_video(video)
    os.utime(stem + SRT, (2_000_000_000, 2_000_000_000))
    generate.park_stale_sidecars(stem)
    assert os.path.exists(stem + SRT + ".stale") and not os.path.exists(stem + SRT)


def test_a_failed_text_stage_writes_no_pending_marker(tmp_path, monkeypatch):
    generate = _generate()
    video, stem = _episode(tmp_path)
    common.write_pending(stem, video)
    os.remove(stem + PENDING)
    doc = {"words": [], "segments": [], "audio_duration": 1.0}
    monkeypatch.setattr(generate, "read_words", lambda *a, **k: doc)
    monkeypatch.setattr(generate, "decoder_identity", lambda: None)
    monkeypatch.setattr(generate, "text_stages", lambda *a, **k: "failed")
    assert generate.process_text(video) == "failed"
    assert not os.path.exists(stem + PENDING)


def test_a_delivered_library_is_untouched_and_nothing_is_rebuilt_in_bulk(tmp_path, monkeypatch):
    generate = _generate()
    episodes = []
    for i in range(3):
        video, stem = _episode(tmp_path, name=f"ep{i}")
        common.write_pending(stem, video)
        assert mux.process(video, apply=True) == "sidecar"
        episodes.append((video, stem))
    before = {p: (os.stat(p).st_mtime_ns, open(p, "rb").read()) for _, s in episodes for p in (s + SRT, s + STAMP)}
    monkeypatch.setattr(generate, "read_words", lambda *a, **k: (_ for _ in ()).throw(AssertionError("must not read words")))
    for video, stem in episodes:
        assert common.delivery_state(stem) == "delivered"
        assert generate._tier_for_file(video) is None
        assert generate.process(video) == "already-muxed"
        assert mux.process(video, apply=True) == "already-sidecar"
        assert not os.path.exists(stem + PENDING)
        assert not os.path.exists(stem + SRT + ".stale")
    after = {p: (os.stat(p).st_mtime_ns, open(p, "rb").read()) for _, s in episodes for p in (s + SRT, s + STAMP)}
    assert after == before


def test_commit_transcription_writes_the_pending_marker_only_on_ok(tmp_path, monkeypatch):
    import asr_result

    generate = _generate()
    video, stem = _episode(tmp_path)
    os.remove(stem + SRT)
    monkeypatch.setattr(generate, "audio_start_time", lambda *a: None)
    monkeypatch.setattr(generate, "write_words", lambda *a, **k: None)
    monkeypatch.setattr(generate.punctuation, "restore", lambda *a, **k: None)
    monkeypatch.setattr(generate, "_backend_name", lambda: "test")
    result = asr_result.ASRResult(
        segments=[asr_result.ASRSegment(0.0, 1.0, "Hello.", words=[asr_result.ASRWord("Hello.", 0.0, 1.0, 0.9)])],
        confidence_source="whisper",
    )
    monkeypatch.setattr(generate, "text_stages", lambda *a, **k: "failed")
    assert generate._commit_transcription(video, stem, 0, stem + ".dubtitles.fail", result, 1.0) == "failed"
    assert not os.path.exists(stem + PENDING)
    monkeypatch.setattr(generate, "text_stages", lambda *a, **k: "ok")
    assert generate._commit_transcription(video, stem, 0, stem + ".dubtitles.fail", result, 1.0) == "ok"
    assert common.pending_matches(stem, video)


# --- the three legitimate rework tools ---------------------------------------------------


def _rework_stamp(video, stem, mode="sidecar"):
    common.write_stamp(stem + STAMP, video, mode=mode)
    return stem + STAMP


def test_review_verdict_delivers_exactly_once_and_binds_the_old_video(tmp_path):
    video, stem = _episode(tmp_path)
    with open(stem + ".dubtitles.conf.json", "w") as f:
        json.dump([{"start": 0.0, "end": 2.0, "text": "I saw spondum"}], f)
    _rework_stamp(video, stem)
    store = decisions.record({}, "I saw spondum", "I saw Spandam", "reject")

    _replace_video(video)
    older = os.path.getmtime(stem + SRT) - 3600
    os.utime(video, (older, older))
    res = review_apply.apply_episode(stem, store, apply=True)
    assert res["changed"] == 1 and res["stamp_dropped"]
    assert not os.path.exists(stem + STAMP)
    assert not common.pending_matches(stem, video), "the old stamp's video is not the replacement"
    assert common.delivery_state(stem) == "awaiting-regeneration"
    assert mux.process(video, apply=True) == "awaiting-regeneration"

    # Same video (no replacement): the verdict lands once and the marker is consumed.
    video2, stem2 = _episode(tmp_path, name="ep2")
    with open(stem2 + ".dubtitles.conf.json", "w") as f:
        json.dump([{"start": 0.0, "end": 2.0, "text": "I saw spondum"}], f)
    _rework_stamp(video2, stem2)
    review_apply.apply_episode(stem2, store, apply=True)
    assert common.pending_matches(stem2, video2)
    assert common.delivery_state(stem2) == "work"
    assert mux.process(video2, apply=True) == "sidecar"
    assert common.delivery_state(stem2) == "delivered"
    assert not os.path.exists(stem2 + PENDING)
    assert mux.process(video2, apply=True) == "already-sidecar"


def test_reapply_glossary_writes_marker_removes_stale_ass_and_delivers_once(tmp_path, monkeypatch):
    from tools import reapply_glossary as rg

    season = tmp_path / "Test" / "Season 01"
    season.mkdir(parents=True)
    stem = str(season / "Test - S01E01")
    video = stem + ".mkv"
    with open(video, "wb") as f:
        f.write(VIDEO_BYTES)
    with open(stem + rg.CONF_SUFFIX, "w") as f:
        json.dump([{"text": "He used hockey", "start": 0.0, "end": 1.0}], f)
    with open(stem + ASS, "w") as f:
        f.write("[Events]\n")
    _rework_stamp(video, stem)
    gdir = tmp_path / "glossaries"
    gdir.mkdir()
    with open(gdir / "Test.json", "w") as f:
        json.dump({"show": "Test", "names": ["Haki"], "hard_fixes": {"hockey": "Haki"}}, f)
    monkeypatch.setattr(rg, "GLOSSARY_DIR", str(gdir))

    res = rg.process(stem + rg.CONF_SUFFIX, apply=True, samples=[])
    assert res["stamp_dropped"] and not os.path.exists(stem + STAMP)
    assert not os.path.exists(stem + ASS), "a stale .ass would win over the corrected srt"
    assert common.pending_matches(stem, video)
    assert mux.process(video, apply=True) == "sidecar"
    assert common.delivery_state(stem) == "delivered"
    assert not os.path.exists(stem + PENDING)
    assert mux.process(video, apply=True) == "already-sidecar"


def test_reopen_for_signs_writes_marker_and_delivers_once(tmp_path):
    from tools import reopen_for_signs as rfs

    stem = str(tmp_path / "ep")
    video = stem + ".mkv"
    with open(video, "wb") as f:
        f.write(VIDEO_BYTES)
    with open(stem + CONF, "w") as f:
        json.dump([{"start": 0.0, "end": 2.0, "text": "I saw Spandam"}], f)
    with open(stem + ASS, "w") as f:
        f.write("[Events]\n")
    _rework_stamp(video, stem)

    res = rfs.process(stem + CONF, apply=True)
    assert res["skip"] is None and not os.path.exists(stem + STAMP)
    assert not os.path.exists(stem + ASS) and os.path.exists(stem + SRT)
    assert common.pending_matches(stem, video)
    assert mux.process(video, apply=True) == "sidecar"
    assert common.delivery_state(stem) == "delivered"
    assert mux.process(video, apply=True) == "already-sidecar"


def test_review_apply_second_apply_after_replacement_keeps_the_old_marker(tmp_path):
    video, stem = _episode(tmp_path)
    with open(stem + CONF, "w") as f:
        json.dump(
            [
                {"start": 0.0, "end": 2.0, "text": "I saw spondum"},
                {"start": 2.0, "end": 4.0, "text": "the ship sailed"},
            ],
            f,
        )
    _rework_stamp(video, stem)
    first = decisions.record({}, "I saw spondum", "I saw Spandam", "reject")
    review_apply.apply_episode(stem, first, apply=True)
    marker = common.read_pending(stem)
    assert marker and common.pending_matches(stem, video)
    _replace_video(video)
    older = os.path.getmtime(stem + SRT) - 3600
    os.utime(video, (older, older))
    assert common.delivery_state(stem) == "awaiting-regeneration"

    second = decisions.record({}, "the ship sailed", "The ship sailed.", "reject")
    res = review_apply.apply_episode(stem, second, apply=True)
    assert res["changed"] == 1
    after = common.read_pending(stem)
    assert (after["size"], after["mtime"]) == (marker["size"], marker["mtime"])
    assert common.pending_matches(stem, video) is False
    assert common.delivery_state(stem) == "awaiting-regeneration"
    assert mux.process(video, apply=True) == "awaiting-regeneration"


def test_review_apply_without_stamp_identity_writes_no_marker_and_holds(tmp_path, monkeypatch):
    generate = _generate()
    video, stem = _episode(tmp_path)
    with open(stem + CONF, "w") as f:
        json.dump([{"start": 0.0, "end": 2.0, "text": "I saw spondum"}], f)
    with open(stem + STAMP, "w") as f:
        json.dump({"muxed": True, "version": common.TEXT_VERSION}, f)
    store = decisions.record({}, "I saw spondum", "I saw Spandam", "reject")

    res = review_apply.apply_episode(stem, store, apply=True)
    assert res["changed"] == 1 and res["stamp_dropped"]
    assert not os.path.exists(stem + PENDING)
    assert common.pending_matches(stem, video) is False
    assert common.delivery_state(stem) == "awaiting-regeneration"
    assert mux.process(video, apply=True) == "awaiting-regeneration"
    reason = common.delivery_hold_reason(stem)
    assert reason and "stamp" in reason and "remove the sidecar" in reason
    monkeypatch.setattr(generate, "read_words", lambda *a, **k: None)
    assert "remove the sidecar" in (generate._held_unverified_reason(video) or "")
    monkeypatch.setattr(generate, "read_words", lambda *a, **k: {"words": []})
    assert generate._tier_for_file(video) == "text"


def test_reapply_glossary_second_apply_after_replacement_keeps_the_old_marker(tmp_path, monkeypatch):
    from tools import reapply_glossary as rg

    season = tmp_path / "Test" / "Season 01"
    season.mkdir(parents=True)
    stem = str(season / "Test - S01E01")
    video = stem + ".mkv"
    with open(video, "wb") as f:
        f.write(VIDEO_BYTES)
    with open(stem + rg.CONF_SUFFIX, "w") as f:
        json.dump(
            [
                {"text": "He used hockey", "start": 0.0, "end": 1.0},
                {"text": "He fought the devil", "start": 1.0, "end": 2.0},
            ],
            f,
        )
    _rework_stamp(video, stem)
    gdir = tmp_path / "glossaries"
    gdir.mkdir()
    gloss = gdir / "Test.json"
    with open(gloss, "w") as f:
        json.dump({"show": "Test", "hard_fixes": {"hockey": "Haki"}}, f)
    monkeypatch.setattr(rg, "GLOSSARY_DIR", str(gdir))

    rg.process(stem + rg.CONF_SUFFIX, apply=True, samples=[])
    marker = common.read_pending(stem)
    assert marker and common.pending_matches(stem, video)
    _replace_video(video)

    with open(gloss, "w") as f:
        json.dump({"show": "Test", "hard_fixes": {"hockey": "Haki", "devil": "Devil"}}, f)
    res = rg.process(stem + rg.CONF_SUFFIX, apply=True, samples=[])
    assert res["changed"] == 1
    after = common.read_pending(stem)
    assert (after["size"], after["mtime"]) == (marker["size"], marker["mtime"])
    assert common.pending_matches(stem, video) is False
    assert common.delivery_state(stem) == "awaiting-regeneration"
    assert mux.process(video, apply=True) == "awaiting-regeneration"


def test_reapply_glossary_without_stamp_identity_writes_no_marker_and_holds(tmp_path, monkeypatch):
    from tools import reapply_glossary as rg

    season = tmp_path / "Test" / "Season 01"
    season.mkdir(parents=True)
    stem = str(season / "Test - S01E01")
    video = stem + ".mkv"
    with open(video, "wb") as f:
        f.write(VIDEO_BYTES)
    with open(stem + rg.CONF_SUFFIX, "w") as f:
        json.dump([{"text": "He used hockey", "start": 0.0, "end": 1.0}], f)
    with open(stem + rg.STAMP_SUFFIX, "w") as f:
        json.dump({"muxed": True, "version": common.TEXT_VERSION}, f)
    gdir = tmp_path / "glossaries"
    gdir.mkdir()
    with open(gdir / "Test.json", "w") as f:
        json.dump({"show": "Test", "hard_fixes": {"hockey": "Haki"}}, f)
    monkeypatch.setattr(rg, "GLOSSARY_DIR", str(gdir))

    res = rg.process(stem + rg.CONF_SUFFIX, apply=True, samples=[])
    assert res["changed"] == 1 and res["stamp_dropped"]
    assert not os.path.exists(stem + PENDING)
    assert common.pending_matches(stem, video) is False
    assert common.delivery_state(stem) == "awaiting-regeneration"
    assert mux.process(video, apply=True) == "awaiting-regeneration"
    assert "remove the sidecar" in (common.delivery_hold_reason(stem) or "")


def test_reopen_for_signs_second_apply_after_replacement_keeps_the_old_marker(tmp_path):
    from tools import reopen_for_signs as rfs

    stem = str(tmp_path / "ep")
    video = stem + ".mkv"
    with open(video, "wb") as f:
        f.write(VIDEO_BYTES)
    with open(stem + CONF, "w") as f:
        json.dump([{"start": 0.0, "end": 2.0, "text": "I saw Spandam"}], f)
    with open(stem + ASS, "w") as f:
        f.write("[Events]\n")
    _rework_stamp(video, stem)

    assert rfs.process(stem + CONF, apply=True)["skip"] is None
    marker = common.read_pending(stem)
    assert marker and common.pending_matches(stem, video)
    _replace_video(video)

    res = rfs.process(stem + CONF, apply=True)
    assert res["skip"] == "no stamp -- already open"
    after = common.read_pending(stem)
    assert (after["size"], after["mtime"]) == (marker["size"], marker["mtime"])
    assert common.pending_matches(stem, video) is False
    assert common.delivery_state(stem) == "awaiting-regeneration"
    assert mux.process(video, apply=True) == "awaiting-regeneration"


def test_reopen_for_signs_without_stamp_identity_writes_no_marker_and_holds(tmp_path):
    from tools import reopen_for_signs as rfs

    stem = str(tmp_path / "ep")
    video = stem + ".mkv"
    with open(video, "wb") as f:
        f.write(VIDEO_BYTES)
    with open(stem + CONF, "w") as f:
        json.dump([{"start": 0.0, "end": 2.0, "text": "I saw Spandam"}], f)
    with open(stem + ASS, "w") as f:
        f.write("[Events]\n")
    with open(stem + STAMP, "w") as f:
        json.dump({"muxed": True, "version": common.TEXT_VERSION}, f)

    res = rfs.process(stem + CONF, apply=True)
    assert res["skip"] is None and not os.path.exists(stem + STAMP)
    assert not os.path.exists(stem + PENDING)
    assert common.pending_matches(stem, video) is False
    assert common.delivery_state(stem) == "awaiting-regeneration"
    assert mux.process(video, apply=True) == "awaiting-regeneration"
    assert "remove the sidecar" in (common.delivery_hold_reason(stem) or "")


def test_write_pending_prefers_a_fresh_marker_for_the_current_video_over_an_old_stamp(tmp_path):
    video, stem = _episode(tmp_path)
    common.write_stamp(stem + STAMP, video, mode="sidecar")
    old = common.read_stamp(stem + STAMP)
    _replace_video(video)
    common.write_pending(stem, video)
    assert common.write_pending(stem, stamp=old) is True
    assert common.pending_matches(stem, video) is True
    assert common.delivery_state(stem) == "work"
    assert mux.process(video, apply=True) == "sidecar"
    assert common.stamp_valid(common.read_stamp(stem + STAMP), video)


def test_skip_if_srt_0_forces_fresh_transcription_of_an_unverified_sidecar(tmp_path, monkeypatch):
    generate = _generate()
    video, stem = _episode(tmp_path)
    monkeypatch.setenv("SKIP_IF_SRT", "0")
    monkeypatch.setattr(generate, "read_words", lambda *a, **k: None)
    assert generate._tier_for_file(video) == "transcribe"
    fn = None
    for const in generate.main.__code__.co_consts:
        if isinstance(const, type(generate.main.__code__)) and const.co_name == "needs_work":
            fn = types.FunctionType(const, vars(generate))
    assert fn is not None and fn(video) is True
    monkeypatch.setattr(generate, "eng_audio_index", lambda v: 0)
    pre = generate._preflight_video(video)
    assert isinstance(pre, tuple), "SKIP_IF_SRT=0 must not stop at already-srt"


def test_commit_transcription_records_the_video_identity_when_writing_words(tmp_path, monkeypatch):
    import asr_result

    generate = _generate()
    video, stem = _episode(tmp_path)
    os.remove(stem + SRT)
    monkeypatch.setattr(generate, "audio_start_time", lambda *a: None)
    monkeypatch.setattr(generate.punctuation, "restore", lambda *a, **k: None)
    monkeypatch.setattr(generate, "_backend_name", lambda: "test")
    monkeypatch.setattr(generate, "text_stages", lambda *a, **k: "ok")
    captured = {}

    def fake_write_words(stem_, words_, segments_, audio_duration_, **kwargs):
        captured["stem"] = stem_
        captured.update(kwargs)

    monkeypatch.setattr(generate, "write_words", fake_write_words)
    result = asr_result.ASRResult(
        segments=[asr_result.ASRSegment(0.0, 1.0, "Hello.", words=[asr_result.ASRWord("Hello.", 0.0, 1.0, 0.9)])],
        confidence_source="whisper",
    )
    assert generate._commit_transcription(video, stem, 0, stem + ".dubtitles.fail", result, 1.0) == "ok"
    assert captured["stem"] == stem
    assert captured.get("video") == video


def test_write_words_records_a_supplied_video_identity_without_restatting(tmp_path):
    generate = _generate()
    _video, stem = _episode(tmp_path)
    generate.write_words(
        stem,
        [{"text": "Hello.", "start": 0.0, "end": 1.0, "prob": 0.9, "seg": 0}],
        [{"start": 0.0, "end": 1.0, "no_speech_prob": 0.1}],
        1.0,
        initial_prompt=generate.INITIAL_PROMPT,
        video="/nonexistent/replaced.mkv",
        video_identity=(1234, 5678.25),
    )
    with open(common.out_for(stem + common.WORDS_SUFFIX)) as f:
        doc = json.load(f)
    assert doc["video_size"] == 1234
    assert doc["video_mtime"] == 5678.25


def test_commit_transcription_passes_the_captured_identity_to_words_and_pending(tmp_path, monkeypatch):
    import asr_result

    generate = _generate()
    video, stem = _episode(tmp_path)
    os.remove(stem + SRT)
    monkeypatch.setattr(generate, "audio_start_time", lambda *a: None)
    monkeypatch.setattr(generate.punctuation, "restore", lambda *a, **k: None)
    monkeypatch.setattr(generate, "_backend_name", lambda: "test")
    monkeypatch.setattr(generate, "text_stages", lambda *a, **k: "ok")
    captured = {}

    def fake_write_words(stem_, words_, segments_, audio_duration_, **kwargs):
        captured.update(kwargs)

    monkeypatch.setattr(generate, "write_words", fake_write_words)
    identity = generate._video_identity(video)
    result = asr_result.ASRResult(
        segments=[asr_result.ASRSegment(0.0, 1.0, "Hello.", words=[asr_result.ASRWord("Hello.", 0.0, 1.0, 0.9)])],
        confidence_source="whisper",
    )
    assert generate._commit_transcription(video, stem, 0, stem + ".dubtitles.fail", result, 1.0, identity=identity) == "ok"
    assert captured["video_identity"] == identity
    pending = common.read_pending(stem)
    assert (pending["size"], pending["mtime"]) == identity


def test_a_replacement_after_rework_never_replays_the_old_videos_words(tmp_path, monkeypatch):
    generate = _generate()
    video, stem = _episode(tmp_path)
    with open(stem + CONF, "w") as f:
        json.dump([{"start": 0.0, "end": 2.0, "text": "I saw spondum"}], f)
    _rework_stamp(video, stem)
    generate.write_words(
        stem,
        [{"text": "Hello.", "start": 0.0, "end": 1.0, "prob": 0.9, "seg": 0}],
        [{"start": 0.0, "end": 1.0, "no_speech_prob": 0.1}],
        1.0,
        initial_prompt=generate.INITIAL_PROMPT,
        video=video,
    )
    store = decisions.record({}, "I saw spondum", "I saw Spandam", "reject")
    review_apply.apply_episode(stem, store, apply=True)
    _replace_video(video)

    assert generate._tier_for_file(video) == "transcribe", "old-video words must force a re-transcription, not a rebuild"
    assert generate.process_text(video) == "no-words"
    assert not common.pending_matches(stem, video), "no fresh marker may be written for the replacement"
    monkeypatch.setattr(generate, "eng_audio_index", lambda v: 0)
    pre = generate._preflight_video(video)
    assert isinstance(pre, tuple)
    assert os.path.exists(stem + SRT + ".stale") and not os.path.exists(stem + SRT)


def test_an_old_pending_marker_for_a_replaced_video_forces_retranscription_even_with_legacy_words(tmp_path, monkeypatch):
    generate = _generate()
    video, stem = _episode(tmp_path)
    common.write_pending(stem, video)
    _replace_video(video)
    doc = {"words": [{"text": "Hello.", "start": 0.0, "end": 1.0}], "segments": [], "audio_duration": 1.0}
    monkeypatch.setattr(generate, "read_words", lambda *a, **k: doc)
    assert generate._tier_for_file(video) == "transcribe"
    assert generate.process_text(video) == "no-words", "an old pending marker blocks replaying even legacy words"
    assert not common.pending_matches(stem, video)


def test_pickup_waiting_leftover_waits_for_generate_not_merge(tmp_path):
    """Interaction with Apply's --pickup-waiting: a pre-upgrade loose .srt (no stamp, no
    marker) is queued by pickup, but #279 still holds it from merge delivery. generate's
    text tier rebuilds it from stored words; merge_pass/mux never republish it directly."""
    generate = _generate()
    root = tmp_path / "library"
    show = root / "Show"
    show.mkdir(parents=True)
    stem = str(show / "Show - S01E05")
    video = stem + ".mkv"
    with open(video, "wb") as f:
        f.write(VIDEO_BYTES)
    with open(stem + SRT, "w") as f:
        f.write("1\n00:00:01,000 --> 00:00:02,000\nOld.\n")
    generate.write_words(
        stem,
        [{"text": "Hello.", "start": 0.0, "end": 1.0, "prob": 0.9, "seg": 0}],
        [{"start": 0.0, "end": 1.0, "no_speech_prob": 0.1}],
        1.0,
        initial_prompt=generate.INITIAL_PROMPT,
        video=video,
    )

    out = review_apply.queue_waiting(str(root), apply=True, requests_dir=str(tmp_path / "requests"))
    assert out["waiting"] == 1 and out["queued"] == 1, out
    assert common.delivery_state(stem) == "awaiting-regeneration"
    assert mux.process(video, apply=True) == "awaiting-regeneration"
    assert generate._tier_for_file(video) == "text"


# --- mux mode: our own rewrite keeps the words' video identity current -------------------


def _stub_mux_rewrite(monkeypatch, payload=b"muxed-episode-payload-larger-than-original"):
    monkeypatch.setattr(
        mux,
        "identify",
        lambda p: {
            "tracks": [
                {"id": 0, "type": "video", "properties": {}},
                {"id": 1, "type": "audio", "properties": {"language": "eng"}},
            ]
        },
    )
    monkeypatch.setattr(mux, "verify", lambda orig, out: "ok")
    monkeypatch.setattr(mux.os, "chown", lambda *a, **kw: None)

    def fake_run(cmd, **kw):
        out = cmd[cmd.index("-o") + 1]
        with open(out, "wb") as f:
            f.write(payload)

    monkeypatch.setattr(mux.subprocess, "run", fake_run)


@pytest.mark.parametrize("ext", [".mkv", ".mp4"])
def test_a_mux_mode_library_through_a_text_version_bump_needs_no_transcription(tmp_path, monkeypatch, ext):
    """Our own mux rewrites the video (mkv in place, mp4 to mkv): the words were decoded from
    the pre-mux file, so their recorded video identity must follow the rewrite. Otherwise the
    next TEXT_VERSION bump sees a mismatch and sends the whole mux-mode library back to the GPU."""
    generate = _generate()
    monkeypatch.setenv("OUTPUT_MODE", "mux")
    monkeypatch.setenv("PUBLISH_GATE", "off")
    video, stem = _episode(tmp_path, ext=ext)
    common.write_pending(stem, video)
    generate.write_words(
        stem,
        [{"text": "Hello.", "start": 0.0, "end": 1.0, "prob": 0.9, "seg": 0}],
        [{"start": 0.0, "end": 1.0, "no_speech_prob": 0.1}],
        1.0,
        initial_prompt=generate.INITIAL_PROMPT,
        video=video,
    )
    _stub_mux_rewrite(monkeypatch)

    assert mux.process(video, apply=True) == "muxed"
    final = str(tmp_path / "ep.mkv")
    assert os.path.exists(final)
    assert common.read_words(stem, video=final, expect=generate.decoder_identity()) is not None

    stamp_path = stem + STAMP
    doc = common.read_stamp(stamp_path)
    doc["text_version"] = common.TEXT_VERSION - 1
    doc["version"] = common.TEXT_VERSION - 1
    with open(stamp_path, "w") as f:
        json.dump(doc, f)

    transcribe, text = generate.partition_todo([final])
    assert transcribe == [], "a mux-mode episode must replay its words on CPU after a text bump"
    assert text == [final]


def test_a_foreign_replacement_after_mux_still_invalidates_the_words(tmp_path, monkeypatch):
    generate = _generate()
    monkeypatch.setenv("OUTPUT_MODE", "mux")
    monkeypatch.setenv("PUBLISH_GATE", "off")
    video, stem = _episode(tmp_path)
    common.write_pending(stem, video)
    generate.write_words(
        stem,
        [{"text": "Hello.", "start": 0.0, "end": 1.0, "prob": 0.9, "seg": 0}],
        [{"start": 0.0, "end": 1.0, "no_speech_prob": 0.1}],
        1.0,
        initial_prompt=generate.INITIAL_PROMPT,
        video=video,
    )
    _stub_mux_rewrite(monkeypatch)
    assert mux.process(video, apply=True) == "muxed"
    final = str(tmp_path / "ep.mkv")

    _replace_video(final, b"a-different-release-entirely")

    assert common.read_words(stem, video=final, expect=generate.decoder_identity()) is None
    transcribe, text = generate.partition_todo([final])
    assert transcribe == [final] and text == []


def test_mux_leaves_a_foreign_videos_words_identity_alone(tmp_path, monkeypatch):
    generate = _generate()
    monkeypatch.setenv("OUTPUT_MODE", "mux")
    monkeypatch.setenv("PUBLISH_GATE", "off")
    video, stem = _episode(tmp_path)
    common.write_pending(stem, video)
    foreign = {
        "transcribe_version": common.TRANSCRIBE_VERSION,
        "video_size": 999999,
        "video_mtime": 123.0,
        "words": [{"text": "Hello.", "start": 0.0, "end": 1.0, "prob": 0.9, "seg": 0}],
        "segments": [{"start": 0.0, "end": 1.0, "no_speech_prob": 0.1}],
        "audio_duration": 1.0,
        "initial_prompt": generate.INITIAL_PROMPT,
    }
    with open(common.out_for(stem + common.WORDS_SUFFIX), "w") as f:
        json.dump(foreign, f)
    _stub_mux_rewrite(monkeypatch)
    assert mux.process(video, apply=True) == "muxed"
    final = str(tmp_path / "ep.mkv")

    doc = json.load(open(common.out_for(stem + common.WORDS_SUFFIX)))
    assert (doc["video_size"], doc["video_mtime"]) == (999999, 123.0)
    assert common.read_words(stem, video=final, expect=generate.decoder_identity()) is None
    stamp_path = stem + STAMP
    stamp = common.read_stamp(stamp_path)
    stamp["text_version"] = common.TEXT_VERSION - 1
    stamp["version"] = common.TEXT_VERSION - 1
    with open(stamp_path, "w") as f:
        json.dump(stamp, f)
    assert generate.partition_todo([final]) == ([final], [])


def test_mux_leaves_legacy_words_without_identity_usable(tmp_path, monkeypatch):
    generate = _generate()
    monkeypatch.setenv("OUTPUT_MODE", "mux")
    monkeypatch.setenv("PUBLISH_GATE", "off")
    video, stem = _episode(tmp_path)
    common.write_pending(stem, video)
    legacy = {
        "transcribe_version": common.TRANSCRIBE_VERSION,
        "words": [{"text": "Hello.", "start": 0.0, "end": 1.0, "prob": 0.9, "seg": 0}],
        "segments": [{"start": 0.0, "end": 1.0, "no_speech_prob": 0.1}],
        "audio_duration": 1.0,
        "initial_prompt": generate.INITIAL_PROMPT,
    }
    with open(common.out_for(stem + common.WORDS_SUFFIX), "w") as f:
        json.dump(legacy, f)
    _stub_mux_rewrite(monkeypatch)
    assert mux.process(video, apply=True) == "muxed"
    final = str(tmp_path / "ep.mkv")

    doc = json.load(open(common.out_for(stem + common.WORDS_SUFFIX)))
    assert "video_size" not in doc and "video_mtime" not in doc
    assert common.read_words(stem, video=final, expect=generate.decoder_identity()) is not None


def test_a_failed_mux_does_not_move_the_words_identity(tmp_path, monkeypatch):
    generate = _generate()
    monkeypatch.setenv("OUTPUT_MODE", "mux")
    monkeypatch.setenv("PUBLISH_GATE", "off")
    video, stem = _episode(tmp_path)
    common.write_pending(stem, video)
    generate.write_words(
        stem,
        [{"text": "Hello.", "start": 0.0, "end": 1.0, "prob": 0.9, "seg": 0}],
        [{"start": 0.0, "end": 1.0, "no_speech_prob": 0.1}],
        1.0,
        initial_prompt=generate.INITIAL_PROMPT,
        video=video,
    )
    _stub_mux_rewrite(monkeypatch)
    monkeypatch.setattr(mux, "_finalize", lambda out, final: (_ for _ in ()).throw(OSError("disk on fire")))

    assert mux.process(video, apply=True) == "error"
    assert open(video, "rb").read() == VIDEO_BYTES
    assert common.read_words(stem, video=video, expect=generate.decoder_identity()) is not None
    transcribe, text = generate.partition_todo([video])
    assert transcribe == [] and text == []


# --- status page: a held episode carries its reason and action ---------------------------


def test_status_shows_why_an_unverified_sidecar_is_held(tmp_path, monkeypatch):
    monkeypatch.setattr(decisions, "DECISIONS_DIR", str(tmp_path / "decisions"))
    video, stem = _episode(tmp_path)
    _, payload = review_status.handle(
        "GET", "/api/status", {}, stems_cache=(100.0, [stem], 50.0), open_entries=lambda s: [], now=60.0
    )
    ep = payload["episodes"][0]
    assert ep["stage"] == "stale"
    assert "stamp" in ep["last_outcome"] and "remove the sidecar" in ep["last_outcome"]


def test_status_does_not_call_a_fresh_marker_held(tmp_path, monkeypatch):
    monkeypatch.setattr(decisions, "DECISIONS_DIR", str(tmp_path / "decisions"))
    video, stem = _episode(tmp_path)
    common.write_pending(stem, video)
    _, payload = review_status.handle(
        "GET", "/api/status", {}, stems_cache=(100.0, [stem], 50.0), open_entries=lambda s: [], now=60.0
    )
    ep = payload["episodes"][0]
    assert ep["stage"] != "stale"


# --- merge_pass.sh log: held episodes say why and what to do -----------------------------


def test_merge_pass_log_explains_a_held_episode(tmp_path):
    repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    merge_pass = os.path.join(repo, "merge_pass.sh")
    root = tmp_path / "library"
    show = root / "Show"
    show.mkdir(parents=True)
    (show / "ep01.mkv").write_bytes(VIDEO_BYTES)
    (show / ("ep01" + SRT)).write_text("1\n00:00:01,000 --> 00:00:02,000\nHello.\n")
    bindir = tmp_path / "fakebin"
    bindir.mkdir()
    for name in ("mkvmerge", "ffmpeg"):
        p = bindir / name
        p.write_text("#!/bin/sh\nexit 0\n")
        p.chmod(p.stat().st_mode | 0o111)
    env = dict(os.environ)
    env["PATH"] = str(bindir) + os.pathsep + env["PATH"]
    env["MERGE_ROOTS"] = str(root)
    env["APP_DIR"] = repo
    env["PYTHONPATH"] = repo
    env["MIN_FREE_GB"] = "0"
    env.pop("OUTPUT_MODE", None)
    res = __import__("subprocess").run(
        ["/bin/sh", merge_pass], env=env, cwd=str(root), capture_output=True, text=True, timeout=60
    )
    assert "awaiting regeneration" in res.stdout
    assert "stamp" in res.stdout and "remove the sidecar" in res.stdout


# --- round 6: lexical video containment and the words-identity warning path ----------------


@pytest.mark.parametrize("path_kind", ["outside", "dots"])
def test_read_words_refuses_a_video_path_outside_the_episode_directory(tmp_path, path_kind):
    import qc

    show = tmp_path / "Show"
    show.mkdir()
    _video, stem = _episode(show)
    outside = tmp_path / "Elsewhere" / "ep.mkv"
    outside.parent.mkdir()
    outside.write_bytes(b"a-different-release")
    _write_words_doc(stem, outside)
    if path_kind == "outside":
        target = str(outside)
    else:
        target = str(show / ".." / "Elsewhere" / "ep.mkv")

    rec = qc.Recorder()
    assert common.read_words(stem, rec=rec, video=target) is None
    assert rec.counters["words_video_mismatch"] == 1


def test_read_words_still_serves_a_symlinked_video_lexically_inside_its_folder(tmp_path):
    show = tmp_path / "Show"
    show.mkdir()
    outside = tmp_path / "Elsewhere" / "real.mkv"
    outside.parent.mkdir()
    outside.write_bytes(VIDEO_BYTES)
    link = show / "ep.MKV"
    link.symlink_to(outside)
    stem = str(show / "ep")
    _write_words_doc(stem, str(link))

    assert common.read_words(stem) is not None
    assert common.read_words(stem, video=str(link)) is not None


def test_write_pending_never_binds_to_a_video_outside_the_episode_directory(tmp_path, monkeypatch):
    show = tmp_path / "Show"
    show.mkdir()
    video, stem = _episode(show)
    outside = tmp_path / "Elsewhere" / "ep.mkv"
    outside.parent.mkdir()
    outside.write_bytes(b"a-different-release")
    outside_stat = os.stat(outside)
    with open(stem + PENDING, "w") as f:
        json.dump({"size": outside_stat.st_size, "mtime": outside_stat.st_mtime}, f)
    video_stat = os.stat(video)
    stamp = {"size": video_stat.st_size, "mtime": video_stat.st_mtime}
    monkeypatch.setattr(common, "find_video", lambda stem, root=None: str(outside))

    assert common.write_pending(stem, stamp=stamp) is True
    doc = common.read_pending(stem)
    assert (doc["size"], doc["mtime"]) == (video_stat.st_size, video_stat.st_mtime)


def test_write_pending_accepts_a_symlinked_video_lexically_inside_its_folder(tmp_path):
    show = tmp_path / "Show"
    show.mkdir()
    outside = tmp_path / "Elsewhere" / "real.mkv"
    outside.parent.mkdir()
    outside.write_bytes(VIDEO_BYTES)
    link = show / "ep.MKV"
    link.symlink_to(outside)
    stem = str(show / "ep")
    link_stat = os.stat(link)
    with open(stem + PENDING, "w") as f:
        json.dump({"size": link_stat.st_size, "mtime": link_stat.st_mtime}, f)

    assert common.write_pending(stem, stamp={"size": 1, "mtime": 1.0}) is True
    doc = common.read_pending(stem)
    assert (doc["size"], doc["mtime"]) == (link_stat.st_size, link_stat.st_mtime)


def test_adopt_words_video_identity_returns_false_when_out_for_raises(tmp_path, monkeypatch):
    video, stem = _episode(tmp_path)
    st = os.stat(video)
    _write_words_doc(stem, video)

    def fail(_path):
        raise OSError("disk full")

    monkeypatch.setattr(common, "out_for", fail)
    assert common.adopt_words_video_identity(stem, st.st_size, st.st_mtime, video) is False


def test_mux_delivery_stays_successful_when_the_words_identity_update_cannot_locate_its_file(tmp_path, monkeypatch):
    generate = _generate()
    monkeypatch.setenv("OUTPUT_MODE", "mux")
    monkeypatch.setenv("PUBLISH_GATE", "off")
    video, stem = _episode(tmp_path)
    common.write_pending(stem, video)
    generate.write_words(
        stem,
        [{"text": "Hello.", "start": 0.0, "end": 1.0, "prob": 0.9, "seg": 0}],
        [{"start": 0.0, "end": 1.0, "no_speech_prob": 0.1}],
        1.0,
        initial_prompt=generate.INITIAL_PROMPT,
        video=video,
    )
    _stub_mux_rewrite(monkeypatch)
    real_out_for = common.out_for

    def fail_words_only(path):
        if path.endswith(common.WORDS_SUFFIX):
            raise OSError("disk full")
        return real_out_for(path)

    monkeypatch.setattr(common, "out_for", fail_words_only)
    assert mux.process(video, apply=True) == "muxed"
    assert common.read_stages(stem)["mux"]["outcome"] == "ok"
    final = str(tmp_path / "ep.mkv")
    assert common.stamp_valid(common.read_stamp(stem + STAMP), final)
    monkeypatch.setattr(common, "out_for", real_out_for)
    assert common.read_words(stem, video=final) is None, "the failed identity refresh leaves the pre-mux identity"


def test_a_replaced_video_in_mux_mode_retranscribes_only_that_episode(tmp_path, monkeypatch):
    generate = _generate()
    monkeypatch.setenv("OUTPUT_MODE", "mux")
    monkeypatch.setenv("PUBLISH_GATE", "off")
    _stub_mux_rewrite(monkeypatch)
    finals = []
    for name in ("ep0", "ep1", "ep2"):
        video, stem = _episode(tmp_path, name=name)
        common.write_pending(stem, video)
        generate.write_words(
            stem,
            [{"text": "Hello.", "start": 0.0, "end": 1.0, "prob": 0.9, "seg": 0}],
            [{"start": 0.0, "end": 1.0, "no_speech_prob": 0.1}],
            1.0,
            initial_prompt=generate.INITIAL_PROMPT,
            video=video,
        )
        assert mux.process(video, apply=True) == "muxed"
        finals.append(str(tmp_path / (name + ".mkv")))

    _replace_video(finals[0], b"a-different-release-entirely")

    assert generate.partition_todo(finals) == ([finals[0]], []), "only the replaced episode may re-transcribe"


def test_a_text_version_bump_in_mux_mode_needs_no_transcription_for_the_library(tmp_path, monkeypatch):
    generate = _generate()
    monkeypatch.setenv("OUTPUT_MODE", "mux")
    monkeypatch.setenv("PUBLISH_GATE", "off")
    _stub_mux_rewrite(monkeypatch)
    episodes = []
    for name in ("ep0", "ep1", "ep2"):
        video, stem = _episode(tmp_path, name=name)
        common.write_pending(stem, video)
        generate.write_words(
            stem,
            [{"text": "Hello.", "start": 0.0, "end": 1.0, "prob": 0.9, "seg": 0}],
            [{"start": 0.0, "end": 1.0, "no_speech_prob": 0.1}],
            1.0,
            initial_prompt=generate.INITIAL_PROMPT,
            video=video,
        )
        assert mux.process(video, apply=True) == "muxed"
        final = str(tmp_path / (name + ".mkv"))
        stamp_path = stem + STAMP
        doc = common.read_stamp(stamp_path)
        doc["text_version"] = common.TEXT_VERSION - 1
        doc["version"] = common.TEXT_VERSION - 1
        with open(stamp_path, "w") as f:
            json.dump(doc, f)
        assert common.read_words(stem, video=final, expect=generate.decoder_identity()) is not None
        episodes.append(final)

    assert generate.partition_todo(episodes) == ([], episodes), "a TEXT_VERSION bump replays every episode on CPU"
