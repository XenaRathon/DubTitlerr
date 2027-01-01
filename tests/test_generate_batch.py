"""Batching several episodes into one audiocpp_cli call: isolation, ordering, cleanup and
the single-path fallbacks. No GPU, no CLI binary: the model and media seams are faked."""

import json
import os
import subprocess
import sys
import tempfile
import types

import pytest

import asr_provider
import common
import generate


class _Seg:
    def __init__(self, text="hello."):
        self.text = text
        self.start = 0.0
        self.end = 1.0
        self.no_speech_prob = 0.0
        self.avg_logprob = -0.1
        self.words = []


class _BatchModel:
    def __init__(self, *, batch_error=None, fail_single_wav=None, single_errors=None, on_batch=None):
        self.batch_error = batch_error
        self.fail_single_wav = fail_single_wav
        self.single_errors = single_errors or {}
        self.on_batch = on_batch
        self.batch_calls = []
        self.single_calls = []

    def transcribe_batch(self, wavs, **kwargs):
        self.batch_calls.append(list(wavs))
        if self.on_batch:
            self.on_batch()
        if self.batch_error:
            raise self.batch_error
        return [([_Seg(f"text {i}")], None) for i in range(len(wavs))]

    def transcribe(self, wav, **kwargs):
        self.single_calls.append(wav)
        name = os.path.basename(wav)
        if name in self.single_errors:
            raise self.single_errors[name]
        if self.fail_single_wav and name == self.fail_single_wav:
            raise ValueError("corrupt episode")
        return [_Seg("text")], None


def _video(tmp_path, name):
    p = tmp_path / name
    p.write_bytes(b"x" * 1000)
    return str(p)


def _wire_process_batch(
    monkeypatch,
    *,
    bad_extract=None,
    extract_error_on=None,
    extract_exc=None,
    preflight_error_on=None,
    preflight_exc=None,
):
    def fake_preflight(video):
        if preflight_error_on and os.path.basename(video) == preflight_error_on:
            raise preflight_exc or OSError("ffprobe failed")
        return (
            os.path.splitext(video)[0],
            1,
            os.path.splitext(video)[0] + ".dubtitles.fail",
        )

    monkeypatch.setattr(generate, "_preflight_video", fake_preflight)

    def fake_extract(video, idx, wav):
        if extract_error_on and os.path.basename(video) == extract_error_on:
            raise extract_exc or subprocess.TimeoutExpired("ffmpeg", 1)
        if os.path.basename(video) == bad_extract:
            return False
        with open(wav, "wb") as f:
            f.write(b"wav")
        return True

    monkeypatch.setattr(generate, "extract_wav", fake_extract)
    monkeypatch.setattr(generate, "media_duration", lambda wav: 1.0)
    committed = []

    def fake_commit(video, stem, idx, fail, segs, duration, **kwargs):
        committed.append(os.path.basename(video))
        try:
            os.remove(fail)
        except OSError:
            pass
        generate._LAST_STATS.clear()
        return "ok"

    monkeypatch.setattr(generate, "_commit_transcription", fake_commit)
    return committed


def test_process_batch_isolates_extract_failure_and_commits_in_order(tmp_path, monkeypatch):
    vids = [_video(tmp_path, f"ep{i}.mkv") for i in range(3)]
    committed = _wire_process_batch(monkeypatch, bad_extract="ep1.mkv")
    model = _BatchModel()
    monkeypatch.setattr(generate, "WMODEL", model)

    td, results, ready = generate._prepare_batch(vids)
    assert os.path.isdir(td.name)
    out = generate.process_batch(vids, prepared=(td, results, ready))

    assert out == {vids[0]: "ok", vids[1]: "extract-failed", vids[2]: "ok"}
    assert len(model.batch_calls) == 1 and len(model.batch_calls[0]) == 2
    assert committed == ["ep0.mkv", "ep2.mkv"]
    assert not os.path.exists(td.name)
    assert not os.path.exists(os.path.splitext(vids[0])[0] + ".dubtitles.fail")


def test_process_batch_isolates_extract_exception_and_keeps_the_rest(tmp_path, monkeypatch):
    vids = [_video(tmp_path, f"ep{i}.mkv") for i in range(2)]
    committed = _wire_process_batch(monkeypatch, extract_error_on="ep1.mkv")
    model = _BatchModel()
    monkeypatch.setattr(generate, "WMODEL", model)

    td, results, ready = generate._prepare_batch(vids)
    out = generate.process_batch(vids, prepared=(td, results, ready))

    assert out == {vids[0]: "ok", vids[1]: "error"}
    assert committed == ["ep0.mkv"]
    assert len(model.batch_calls) == 1 and len(model.batch_calls[0]) == 1
    assert not os.path.exists(td.name)
    assert not os.path.exists(os.path.splitext(vids[1])[0] + ".dubtitles.fail")
    crash = json.loads(open(os.path.splitext(vids[1])[0] + ".dubtitles.crash.json").read())
    assert crash["exc_type"] == "TimeoutExpired" and crash["path"] == vids[1]


def test_process_batch_isolates_preflight_exception_and_keeps_the_rest(tmp_path, monkeypatch):
    vids = [_video(tmp_path, f"ep{i}.mkv") for i in range(2)]
    committed = _wire_process_batch(monkeypatch, preflight_error_on="ep1.mkv")
    model = _BatchModel()
    monkeypatch.setattr(generate, "WMODEL", model)

    td, results, ready = generate._prepare_batch(vids)
    out = generate.process_batch(vids, prepared=(td, results, ready))

    assert out == {vids[0]: "ok", vids[1]: "error"}
    assert committed == ["ep0.mkv"]
    assert len(model.batch_calls) == 1 and len(model.batch_calls[0]) == 1
    assert not os.path.exists(td.name)
    assert not os.path.exists(os.path.splitext(vids[1])[0] + ".dubtitles.fail")
    crash = json.loads(open(os.path.splitext(vids[1])[0] + ".dubtitles.crash.json").read())
    assert crash["exc_type"] == "OSError" and crash["path"] == vids[1]


def test_process_batch_isolates_one_transcription_failure(tmp_path, monkeypatch):
    vids = [_video(tmp_path, f"ep{i}.mkv") for i in range(3)]
    committed = _wire_process_batch(monkeypatch)
    model = _BatchModel(batch_error=ValueError("batch failed"), fail_single_wav="0001.wav")
    monkeypatch.setattr(generate, "WMODEL", model)

    td, results, ready = generate._prepare_batch(vids)
    out = generate.process_batch(vids, prepared=(td, results, ready))

    assert out == {vids[0]: "ok", vids[1]: "error", vids[2]: "ok"}
    assert committed == ["ep0.mkv", "ep2.mkv"]
    assert len(model.batch_calls) == 1
    assert len(model.single_calls) == 3
    assert not os.path.exists(td.name)
    assert not os.path.exists(os.path.splitext(vids[1])[0] + ".dubtitles.fail")
    crash = json.loads(open(os.path.splitext(vids[1])[0] + ".dubtitles.crash.json").read())
    assert crash["exc_type"] == "ValueError" and crash["path"] == vids[1]
    assert not os.path.exists(os.path.splitext(vids[0])[0] + ".dubtitles.crash.json")


def test_process_batch_cleans_temp_wavs_when_batch_raises_gpu_error(tmp_path, monkeypatch):
    vids = [_video(tmp_path, f"ep{i}.mkv") for i in range(2)]
    _wire_process_batch(monkeypatch)
    model = _BatchModel(batch_error=RuntimeError("CUDA error: out of memory"))
    monkeypatch.setattr(generate, "WMODEL", model)

    td, results, ready = generate._prepare_batch(vids)
    with pytest.raises(RuntimeError):
        generate.process_batch(vids, prepared=(td, results, ready))

    assert not os.path.exists(td.name)
    # The in-flight markers stay in place for the GPU-error relauncher, as in process().
    for v in vids:
        assert os.path.exists(os.path.splitext(v)[0] + ".dubtitles.fail")


def test_prefetched_batch_temp_wavs_are_removed_on_early_stop(tmp_path, monkeypatch):
    vids = [_video(tmp_path, f"ep{i}.mkv") for i in range(4)]
    _wire_process_batch(monkeypatch)
    stop = tmp_path / "stop"
    monkeypatch.setenv("STOP_FLAG", str(stop))
    monkeypatch.setattr(generate, "_run_status", lambda video, sweep: None)

    model = _BatchModel(on_batch=lambda: stop.write_text(""))
    monkeypatch.setattr(generate, "WMODEL", model)

    created = []
    real_prepare = generate._prepare_batch

    def tracking_prepare(videos):
        out = real_prepare(videos)
        created.append(out[0].name)
        return out

    monkeypatch.setattr(generate, "_prepare_batch", tracking_prepare)

    transcribed, totals = generate._batch_transcribe(vids, 2, "")

    assert transcribed == 2
    assert totals["cards_written"] == 0
    assert len(model.batch_calls) == 1
    assert len(created) == 2  # batch 0 and the prefetched batch 1
    for d in created:
        assert not os.path.exists(d)
    for v in vids:
        assert not os.path.exists(os.path.splitext(v)[0] + ".dubtitles.fail")


def _run_main(monkeypatch, tmp_path, vids, model, *, backend="audiocpp", batch_size=None, process_fn=None, real_routing=False):
    if backend:
        monkeypatch.setenv("ASR_BACKEND", backend)
    else:
        monkeypatch.delenv("ASR_BACKEND", raising=False)
    if batch_size is None:
        monkeypatch.delenv("AUDIOCPP_BATCH_SIZE", raising=False)
    else:
        monkeypatch.setenv("AUDIOCPP_BATCH_SIZE", str(batch_size))
    monkeypatch.setenv("SHOW_NAME", "BatchShow")
    monkeypatch.setenv("SKIP_IF_SRT", "0")
    monkeypatch.setattr(generate, "GLOSS_DIR", str(tmp_path / "gloss"))
    monkeypatch.setattr(generate, "_load_model", lambda: model)
    if not real_routing:
        monkeypatch.setattr(generate, "partition_todo", lambda todo: (list(todo), []))
    monkeypatch.setattr(generate, "_staleness_census", lambda files: {"transcribe_stale": len(files), "text_stale": len(files)})
    if process_fn is not None:
        monkeypatch.setattr(generate, "process", process_fn)
    monkeypatch.setattr(sys, "argv", ["generate.py", *vids])
    generate.main()


def test_main_batches_audiocpp_episodes(tmp_path, monkeypatch, capsys):
    vids = [_video(tmp_path, f"ep{i}.mkv") for i in range(5)]
    committed = _wire_process_batch(monkeypatch)
    model = _BatchModel()
    monkeypatch.setattr(generate, "process", lambda v: pytest.fail("single path used for a batch"))

    _run_main(monkeypatch, tmp_path, vids, model, batch_size=2)

    assert [len(c) for c in model.batch_calls] == [2, 2, 1]
    assert committed == [f"ep{i}.mkv" for i in range(5)]
    out = capsys.readouterr().out
    assert "asr batch size=2 source=env AUDIOCPP_BATCH_SIZE" in out


def test_main_batch_size_one_falls_back_to_process(tmp_path, monkeypatch, capsys):
    vids = [_video(tmp_path, f"ep{i}.mkv") for i in range(2)]
    seen = []

    def fake_process(v):
        seen.append(os.path.basename(v))
        return "ok"

    class ModelWithoutBatchSupport:
        def transcribe_batch(self, wavs, **kwargs):
            raise AssertionError("transcribe_batch must not run at size 1")

    _run_main(
        monkeypatch,
        tmp_path,
        vids,
        ModelWithoutBatchSupport(),
        batch_size=1,
        process_fn=fake_process,
    )

    assert seen == ["ep0.mkv", "ep1.mkv"]
    assert "asr batch size=1 source=env AUDIOCPP_BATCH_SIZE" in capsys.readouterr().out


def test_main_faster_whisper_model_without_transcribe_batch_uses_process(tmp_path, monkeypatch, capsys):
    vids = [_video(tmp_path, f"ep{i}.mkv") for i in range(2)]
    seen = []

    def fake_process(v):
        seen.append(os.path.basename(v))
        return "ok"

    class FasterWhisperLike:
        pass

    _run_main(
        monkeypatch,
        tmp_path,
        vids,
        FasterWhisperLike(),
        backend=None,
        process_fn=fake_process,
    )

    assert seen == ["ep0.mkv", "ep1.mkv"]
    assert "asr batch size=" not in capsys.readouterr().out


def test_main_audiocpp_model_without_transcribe_batch_falls_back_to_process(tmp_path, monkeypatch, capsys):
    vids = [_video(tmp_path, f"ep{i}.mkv") for i in range(2)]
    _wire_process_batch(monkeypatch)
    seen = []

    def fake_process(v, *args, **kwargs):
        seen.append(os.path.basename(v))
        return "ok"

    _run_main(
        monkeypatch,
        tmp_path,
        vids,
        object(),
        batch_size=4,
        process_fn=fake_process,
    )

    assert seen == ["ep0.mkv", "ep1.mkv"]
    assert "asr batch size=4 source=env AUDIOCPP_BATCH_SIZE" in capsys.readouterr().out


def test_main_batch_gpu_error_exits_3_and_keeps_markers(tmp_path, monkeypatch):
    vids = [_video(tmp_path, f"ep{i}.mkv") for i in range(4)]
    _wire_process_batch(monkeypatch)
    model = _BatchModel(batch_error=RuntimeError("CUDA error: out of memory"))
    monkeypatch.setattr(generate, "process", lambda v: pytest.fail("single path used for a batch"))

    created = []
    real_prepare = generate._prepare_batch

    def tracking_prepare(videos):
        out = real_prepare(videos)
        created.append(out[0].name)
        return out

    monkeypatch.setattr(generate, "_prepare_batch", tracking_prepare)

    with pytest.raises(SystemExit) as ei:
        _run_main(monkeypatch, tmp_path, vids, model, batch_size=2)
    assert ei.value.code == 3
    # The first batch was attempted as one call; the prefetched second batch never was.
    for v in vids[:2]:
        assert os.path.exists(os.path.splitext(v)[0] + ".dubtitles.fail")
    for v in vids[2:]:
        assert not os.path.exists(os.path.splitext(v)[0] + ".dubtitles.fail")
    assert len(created) == 2
    for d in created:
        assert not os.path.exists(d)


def test_main_fallback_runtimeerror_keeps_only_attempted_markers(tmp_path, monkeypatch):
    vids = [_video(tmp_path, f"ep{i}.mkv") for i in range(3)]
    committed = _wire_process_batch(monkeypatch)
    model = _BatchModel(
        batch_error=ValueError("batch failed"),
        single_errors={"0001.wav": RuntimeError("CUDA error: out of memory")},
    )
    monkeypatch.setattr(generate, "process", lambda v: pytest.fail("single path used for a batch"))

    with pytest.raises(SystemExit) as ei:
        _run_main(monkeypatch, tmp_path, vids, model, batch_size=3)
    assert ei.value.code == 3
    assert committed == ["ep0.mkv"]
    assert [os.path.basename(w) for w in model.single_calls] == ["0000.wav", "0001.wav"]
    assert not os.path.exists(os.path.splitext(vids[0])[0] + ".dubtitles.fail")
    assert os.path.exists(os.path.splitext(vids[1])[0] + ".dubtitles.fail")
    assert not os.path.exists(os.path.splitext(vids[2])[0] + ".dubtitles.fail")


def test_main_prepare_gpu_error_exits_3_without_markers(tmp_path, monkeypatch):
    vids = [_video(tmp_path, f"ep{i}.mkv") for i in range(2)]
    _wire_process_batch(
        monkeypatch,
        extract_error_on="ep0.mkv",
        extract_exc=RuntimeError("CUDA error: out of memory"),
    )
    monkeypatch.setattr(generate, "process", lambda v: pytest.fail("single path used for a batch"))

    with pytest.raises(SystemExit) as ei:
        _run_main(monkeypatch, tmp_path, vids, _BatchModel(), batch_size=2)
    assert ei.value.code == 3
    for v in vids:
        assert not os.path.exists(os.path.splitext(v)[0] + ".dubtitles.fail")


def test_main_batch_cublas_hint_exits_78_and_drops_markers(tmp_path, monkeypatch, capsys):
    vids = [_video(tmp_path, f"ep{i}.mkv") for i in range(2)]
    _wire_process_batch(monkeypatch)
    monkeypatch.setattr(generate, "COMPUTE", "int8")
    model = _BatchModel(batch_error=RuntimeError("cuBLAS failed with status CUBLAS_STATUS_NOT_SUPPORTED"))
    monkeypatch.setattr(generate, "process", lambda v: pytest.fail("single path used for a batch"))

    with pytest.raises(SystemExit) as ei:
        _run_main(monkeypatch, tmp_path, vids, model, batch_size=2)
    assert ei.value.code == generate.EXIT_GPU_CONFIG
    assert generate.CUBLAS_INT8_HINT in capsys.readouterr().out
    for v in vids:
        assert not os.path.exists(os.path.splitext(v)[0] + ".dubtitles.fail")


def test_main_logs_default_batch_size(tmp_path, monkeypatch, capsys):
    vids = [_video(tmp_path, "ep0.mkv")]
    seen = []

    def fake_process(v):
        seen.append(v)
        return "ok"

    _run_main(
        monkeypatch,
        tmp_path,
        vids,
        object(),
        batch_size=None,
        process_fn=fake_process,
    )

    assert seen == vids
    assert "asr batch size=4 source=default" in capsys.readouterr().out


def test_batch_size_accepts_bounds_and_default(tmp_path, monkeypatch):
    monkeypatch.delenv("AUDIOCPP_BATCH_SIZE", raising=False)
    assert generate._batch_size() == 4
    monkeypatch.setenv("AUDIOCPP_BATCH_SIZE", " ")
    assert generate._batch_size() == 4
    monkeypatch.setenv("AUDIOCPP_BATCH_SIZE", "1")
    assert generate._batch_size() == 1
    monkeypatch.setenv("AUDIOCPP_BATCH_SIZE", "64")
    assert generate._batch_size() == 64


@pytest.mark.parametrize("raw", ["0", "-1", "65", "1.5", "abc"])
def test_batch_size_rejects_invalid_values_naming_the_variable(monkeypatch, raw):
    monkeypatch.setenv("AUDIOCPP_BATCH_SIZE", raw)
    with pytest.raises(ValueError, match="AUDIOCPP_BATCH_SIZE"):
        generate._batch_size()


def test_main_rejects_invalid_batch_size_with_a_named_error(tmp_path, monkeypatch, capsys):
    vids = [_video(tmp_path, "ep0.mkv")]
    with pytest.raises(SystemExit) as ei:
        _run_main(monkeypatch, tmp_path, vids, object(), batch_size=0, process_fn=lambda v: "ok")
    assert ei.value.code == 2
    assert "AUDIOCPP_BATCH_SIZE" in capsys.readouterr().out


def test_a_batch_item_whose_video_changed_discards_the_result_and_restores_the_old_subtitle(tmp_path):
    video = _video(tmp_path, "ep.mkv")
    stem = os.path.splitext(video)[0]
    old_srt = tmp_path / "ep.eng.dubtitles.srt"
    old_content = "1\n00:00:00,000 --> 00:00:01,000\nOld.\n"
    old_srt.write_text(old_content)
    (tmp_path / "ep.eng.dubtitles.srt.stale").write_text(old_content)
    old_srt.unlink()
    fail = stem + ".dubtitles.fail"
    open(fail, "w").close()
    before = generate._video_identity(video)
    _video(tmp_path, "ep.mkv")  # same path, new larger bytes
    (tmp_path / "ep.mkv").write_bytes(b"y" * 5000)
    item = (video, stem, 1, fail, str(tmp_path / "a.wav"), 1.0, [str(old_srt)], before)
    results = {}

    generate._commit_batch_item(item, [], results)

    assert results[video] == "video-changed"
    assert old_srt.read_text() == old_content
    assert not os.path.exists(fail)
    assert not (tmp_path / "ep.dubtitles.words.json").exists()


@pytest.mark.parametrize("exc", [RuntimeError("CUDA error: out of memory"), KeyboardInterrupt()])
def test_prepare_batch_restores_parked_sidecars_when_a_later_item_aborts(tmp_path, monkeypatch, exc):
    vids = [_video(tmp_path, "ep0.mkv"), _video(tmp_path, "ep1.mkv")]
    srt_paths = []
    for video in vids:
        srt = os.path.splitext(video)[0] + ".eng.dubtitles.srt"
        srt_paths.append(srt)
        (tmp_path / (os.path.basename(srt) + ".stale")).write_text("old working subtitle")

    def fake_preflight(video):
        stem = os.path.splitext(video)[0]
        return (stem, 1, stem + ".dubtitles.fail", [stem + ".eng.dubtitles.srt"])

    def fake_extract(video, idx, wav):
        if os.path.basename(video) == "ep1.mkv":
            raise exc
        with open(wav, "wb") as f:
            f.write(b"wav")
        return True

    monkeypatch.setattr(generate, "_preflight_video", fake_preflight)
    monkeypatch.setattr(generate, "extract_wav", fake_extract)
    monkeypatch.setattr(generate, "media_duration", lambda wav: 1.0)

    with pytest.raises(type(exc)):
        generate._prepare_batch(vids)

    for srt in srt_paths:
        assert os.path.exists(srt) and not os.path.exists(srt + ".stale")


def test_main_audiocpp_model_without_transcribe_extracts_each_wav_once(tmp_path, monkeypatch, capsys):
    vids = [_video(tmp_path, "ep0.mkv"), _video(tmp_path, "ep1.mkv")]
    _wire_process_batch(monkeypatch)
    extracted = []
    real_extract = generate.extract_wav

    def tracking_extract(video, idx, wav):
        extracted.append(os.path.basename(video))
        return real_extract(video, idx, wav)

    monkeypatch.setattr(generate, "extract_wav", tracking_extract)

    _run_main(monkeypatch, tmp_path, vids, object(), batch_size=4)

    assert extracted == ["ep0.mkv", "ep1.mkv"]


def test_main_batch_reports_words_counters_in_lastrun(tmp_path, monkeypatch):
    import qc

    vids = [_video(tmp_path, f"ep{i}.mkv") for i in range(2)]
    _wire_process_batch(monkeypatch)

    def fake_commit(video, stem, idx, fail, segs, duration, **kwargs):
        rec = qc.Recorder()
        rec.count("words_missing")
        generate._note_words_stats(rec)
        try:
            os.remove(fail)
        except OSError:
            pass
        generate._LAST_STATS.clear()
        return "ok"

    monkeypatch.setattr(generate, "_commit_transcription", fake_commit)
    model = _BatchModel()
    _run_main(monkeypatch, tmp_path, vids, model, batch_size=2)

    lr = json.loads((tmp_path / "gloss" / "BatchShow.lastrun.json").read_text())
    assert lr["words_missing"] == len(vids)
    assert lr["words_version_mismatch"] == 0
    assert lr["words_reused"] == 0


def test_main_batch_counts_version_mismatched_words_under_real_routing(tmp_path, monkeypatch):
    vids = [_video(tmp_path, f"ep{i}.mkv") for i in range(2)]
    for v in vids:
        with open(os.path.splitext(v)[0] + generate.WORDS_SUFFIX, "w") as f:
            json.dump({"transcribe_version": common.TRANSCRIBE_VERSION - 1, "words": []}, f)
    _wire_process_batch(monkeypatch)

    _run_main(monkeypatch, tmp_path, vids, _BatchModel(), batch_size=2, real_routing=True)

    lr = json.loads((tmp_path / "gloss" / "BatchShow.lastrun.json").read_text())
    assert lr["episodes_transcribed"] == 2
    assert lr["words_version_mismatch"] == 2
    assert lr["words_missing"] == 0
    assert lr["words_reused"] == 0


def test_main_batch_counts_words_that_real_preflight_parks_before_the_commit(tmp_path, monkeypatch):
    """A version bump parks words.json during preflight, so the counters must be read before it."""
    real_preflight = generate._preflight_video
    vids = [_video(tmp_path, f"ep{i}.mkv") for i in range(2)]
    for v in vids:
        stem = os.path.splitext(v)[0]
        common.write_stamp(stem + common.STAMP_SUFFIX, v)
        with open(stem + common.STAMP_SUFFIX) as f:
            stamp = json.load(f)
        stamp["transcribe_version"] = common.TRANSCRIBE_VERSION - 1
        with open(stem + common.STAMP_SUFFIX, "w") as f:
            json.dump(stamp, f)
        with open(stem + generate.WORDS_SUFFIX, "w") as f:
            json.dump({"transcribe_version": common.TRANSCRIBE_VERSION - 1, "words": []}, f)
    _wire_process_batch(monkeypatch)
    monkeypatch.setattr(generate, "_preflight_video", real_preflight)
    monkeypatch.setattr(generate, "eng_audio_index", lambda video: 1)

    _run_main(monkeypatch, tmp_path, vids, _BatchModel(), batch_size=2, real_routing=True)

    lr = json.loads((tmp_path / "gloss" / "BatchShow.lastrun.json").read_text())
    assert lr["episodes_transcribed"] == 2
    assert lr["words_version_mismatch"] == 2
    assert lr["words_missing"] == 0


def test_a_second_batch_run_does_not_recount_the_previous_runs_words_counters(tmp_path, monkeypatch):
    skipped, todo = _video(tmp_path, "ep0.mkv"), _video(tmp_path, "ep1.mkv")
    monkeypatch.setitem(generate._BATCH_WORDS_STATS, skipped, {"words_missing": 1})  # left by an earlier run
    prepared = (tempfile.TemporaryDirectory(), {skipped: "skip"}, [(todo, str(tmp_path / "ep1"))])
    monkeypatch.setattr(generate, "_prepare_batch", lambda batch: prepared)
    monkeypatch.setattr(generate, "_run_status", lambda *a: None)
    monkeypatch.setattr(generate, "_ensure_model_loaded", lambda: None)
    monkeypatch.setattr(generate, "restore_parked_sidecars", lambda *a: None)
    monkeypatch.setattr(generate, "_transcribe_one_batch_item", lambda item, results: results.update({item[0]: "skip"}))
    monkeypatch.setattr(generate, "WMODEL", types.SimpleNamespace(transcribe=None))  # no transcribe_batch

    words = {}
    generate._batch_transcribe([skipped, todo], 2, "", words)

    assert not any(words.values()), words


@pytest.mark.parametrize("outcome", ["no-eng-dub", "extract-failed"])
def test_main_batch_counts_no_words_for_an_episode_that_is_never_transcribed(tmp_path, monkeypatch, outcome):
    real_preflight = generate._preflight_video
    vids = [_video(tmp_path, f"ep{i}.mkv") for i in range(2)]
    for v in vids:
        with open(os.path.splitext(v)[0] + generate.WORDS_SUFFIX, "w") as f:
            json.dump({"transcribe_version": common.TRANSCRIBE_VERSION - 1, "words": []}, f)
    _wire_process_batch(monkeypatch)
    monkeypatch.setattr(generate, "_preflight_video", real_preflight)
    monkeypatch.setattr(generate, "eng_audio_index", lambda video: None if outcome == "no-eng-dub" and video == vids[0] else 1)
    extract = generate.extract_wav
    if outcome == "extract-failed":
        monkeypatch.setattr(generate, "extract_wav", lambda video, idx, wav: video != vids[0] and extract(video, idx, wav))

    _run_main(monkeypatch, tmp_path, vids, _BatchModel(), batch_size=2, real_routing=True)

    lr = json.loads((tmp_path / "gloss" / "BatchShow.lastrun.json").read_text())
    assert lr["episodes_transcribed"] == 1
    assert lr["words_version_mismatch"] == 1
    assert lr["words_missing"] == 0


class _NoTranscribeModel:
    """Neither transcribe nor transcribe_batch: the batch loop falls back to process() per episode."""


@pytest.mark.parametrize(
    ("error", "code"),
    [(RuntimeError("CUDA error: out of memory"), 3), (asr_provider.ASRSpendLimitError("limit reached"), 2)],
)
def test_the_process_fallback_does_not_swallow_a_gpu_or_spend_limit_error(tmp_path, monkeypatch, error, code):
    vids = [_video(tmp_path, f"ep{i}.mkv") for i in range(2)]
    _wire_process_batch(monkeypatch)
    calls = []

    def fake_process(video, prepared=None):
        calls.append(video)
        raise error

    monkeypatch.setattr(generate, "process", fake_process)
    monkeypatch.setattr(generate, "WMODEL", _NoTranscribeModel())

    with pytest.raises(SystemExit) as ei:
        generate._batch_transcribe(vids, 2, "")

    assert ei.value.code == code
    assert calls == vids[:1]


class _SingleModel:
    """transcribe() only, like faster-whisper: the batch loop takes the episodes one at a time."""

    def __init__(self, on_transcribe):
        self.on_transcribe = on_transcribe

    def transcribe(self, wav, **kwargs):
        self.on_transcribe()
        return [_Seg("text")], None


def test_the_one_at_a_time_batch_path_marks_each_episode_in_flight(tmp_path, monkeypatch):
    vids = [_video(tmp_path, f"ep{i}.mkv") for i in range(2)]
    _wire_process_batch(monkeypatch)
    fails = [os.path.splitext(v)[0] + ".dubtitles.fail" for v in vids]
    seen = []
    monkeypatch.setattr(generate, "WMODEL", _SingleModel(lambda: seen.append([os.path.exists(f) for f in fails])))

    generate._batch_transcribe(vids, 2, "")

    assert seen == [[True, False], [False, True]]


def test_the_one_at_a_time_batch_path_does_not_restore_over_a_successful_episode(tmp_path, monkeypatch):
    """A parked copy that outlived a success (its removal failed) must not replace the new subtitle."""
    vids = [_video(tmp_path, f"ep{i}.mkv") for i in range(2)]
    _wire_process_batch(monkeypatch)
    srt = tmp_path / "ep0.eng.dubtitles.srt"
    (tmp_path / "ep0.eng.dubtitles.srt.stale").write_text("old")

    def fake_preflight(video):
        stem = os.path.splitext(video)[0]
        return (stem, 1, stem + ".dubtitles.fail", [str(srt)] if video == vids[0] else [])

    def fake_commit(video, *args, **kwargs):
        if video == vids[0]:
            srt.write_text("new")
        return "ok"

    monkeypatch.setattr(generate, "_preflight_video", fake_preflight)
    monkeypatch.setattr(generate, "_commit_transcription", fake_commit)
    monkeypatch.setattr(generate, "WMODEL", _SingleModel(lambda: None))

    generate._batch_transcribe(vids, 2, "")

    assert srt.read_text() == "new"
