"""Recovery of speech skipped by faster-whisper's whole-window seek (issue #441).

All data here is invented: fake models return synthetic segments and words.
"""

import json
import os
import struct
import sys
import types
import wave

import pytest

if "faster_whisper" not in sys.modules:
    _fake_whisper = types.ModuleType("faster_whisper")

    class _UnusedWhisperModel:
        def __init__(self, *a, **kw):
            raise AssertionError("WhisperModel must never be instantiated by these tests")

    _fake_whisper.WhisperModel = _UnusedWhisperModel
    sys.modules["faster_whisper"] = _fake_whisper

import asr_result  # noqa: E402
import generate  # noqa: E402


class _Detector:
    """Stands in for the speech detector: speech everywhere unless a stretch is listed as silent."""

    def __init__(self):
        self.silent = set()
        self.checked = []

    def __call__(self, wav, start, end):
        self.checked.append((start, end))
        return start not in self.silent


@pytest.fixture(autouse=True)
def detector(request, monkeypatch):
    fake = _Detector()
    if "real_detector" not in request.node.name:
        monkeypatch.setattr(generate, "_stretch_has_speech", fake, raising=False)
    return fake


class _Word:
    def __init__(self, text, start, end, prob=0.9):
        self.word, self.start, self.end, self.probability = text, start, end, prob


class _Segment:
    def __init__(self, start, end, words, text="", nsp=0.01, lp=-0.1, cr=1.2):
        self.start, self.end = start, end
        self.words = words
        self.text = text or "".join(w.word for w in words)
        self.no_speech_prob = nsp
        self.avg_logprob = lp
        self.compression_ratio = cr


def _base_segments():
    """One skipped window: S ends at 1 and the next segment starts at 30."""
    return [
        _Segment(0.0, 1.0, [_Word(" La.", 0.0, 1.0)]),
        _Segment(30.0, 31.0, [_Word(" Next.", 30.0, 31.0)]),
    ]


def _pad_segments(count=27, step=8.0):
    """Short invented segments from 0 with pauses under the detection threshold."""
    return [_Segment(k * step, k * step + 1.0, [_Word(f" Pad{k}.", k * step, k * step + 1.0)]) for k in range(count)]


class _SkipModel:
    """Full transcribe returns a skipped window; a clip call returns speech."""

    def __init__(self, full, slice_result):
        self.full = full
        self.slice_result = slice_result
        self.calls = []
        self.clip_calls = []

    def transcribe(self, wav, **kwargs):
        self.calls.append((wav, kwargs))
        if kwargs.get("clip_timestamps"):
            self.clip_calls.append((wav, kwargs))
            result = self.slice_result
            if callable(result):
                return result(kwargs["clip_timestamps"]), object()
            return result, object()
        return self.full, object()


def _wire_process(monkeypatch, tmp_path, model, duration):
    video = tmp_path / "ep.mkv"
    video.write_bytes(b"x" * 1000)
    monkeypatch.setattr(generate, "eng_audio_index", lambda video: 1)
    monkeypatch.setattr(generate, "audio_start_time", lambda video, idx: None)
    monkeypatch.setattr(generate, "media_duration", lambda path: duration)
    monkeypatch.setenv("SKIP_IF_SRT", "0")

    def fake_extract(video, idx, wav):
        with open(wav, "wb") as f:
            f.write(b"RIFF" + b"\0" * 100)
        return True

    monkeypatch.setattr(generate, "extract_wav", fake_extract)
    monkeypatch.setattr(generate, "WMODEL", model)
    return str(video), video


def test_a_skipped_window_has_its_speech_recovered_with_absolute_timestamps(monkeypatch, tmp_path):
    recovered = [
        _Segment(
            12.0,
            13.0,
            [_Word(" Hello", 12.0, 12.5), _Word(" there.", 12.5, 13.0)],
        )
    ]
    model = _SkipModel(_base_segments(), recovered)
    video, video_path = _wire_process(monkeypatch, tmp_path, model, duration=31.0)

    assert generate.process(video) == "ok"

    assert len(model.clip_calls) == 1
    _wav, clip_kwargs = model.clip_calls[0]
    assert clip_kwargs["clip_timestamps"] == "1.000,30.000"
    assert clip_kwargs["word_timestamps"] is True
    assert clip_kwargs["vad_filter"] is False
    assert clip_kwargs["condition_on_previous_text"] is False
    assert clip_kwargs["no_speech_threshold"] == 0.9
    assert clip_kwargs["log_prob_threshold"] == -2.0
    assert clip_kwargs["initial_prompt"] == generate.INITIAL_PROMPT

    words = json.loads((tmp_path / "ep.dubtitles.words.json").read_text())["words"]
    assert [w["text"] for w in words] == [" La.", " Hello", " there.", " Next."]
    assert [(w["start"], w["end"]) for w in words] == [
        (0.0, 1.0),
        (12.0, 12.5),
        (12.5, 13.0),
        (30.0, 31.0),
    ]
    for prev, cur in zip(words, words[1:], strict=False):
        assert prev["end"] <= cur["start"]

    conf = json.loads((tmp_path / "ep.dubtitles.conf.json").read_text())
    assert any("Hello there." in c["text"] for c in conf)
    qc_doc = json.loads((tmp_path / "ep.dubtitles.qc.json").read_text())
    assert qc_doc["counters"]["skip_window_checked"] == 1
    assert qc_doc["counters"]["skip_window_recovered"] == 1
    assert qc_doc["counters"]["skip_window_empty"] == 0
    assert qc_doc["counters"]["skip_window_redone"] == 1
    assert qc_doc["counters"]["skip_window_skipped"] == 0
    assert qc_doc["counters"]["skip_window_failed"] == 0
    assert qc_doc["counters"]["skip_window_detect_failed"] == 0


def test_music_only_slice_adds_nothing(monkeypatch, tmp_path):
    model = _SkipModel(_base_segments(), [])
    video, _video_path = _wire_process(monkeypatch, tmp_path, model, duration=31.0)

    assert generate.process(video) == "ok"
    assert len(model.clip_calls) == 1

    words = json.loads((tmp_path / "ep.dubtitles.words.json").read_text())["words"]
    assert [w["text"] for w in words] == [" La.", " Next."]
    qc_doc = json.loads((tmp_path / "ep.dubtitles.qc.json").read_text())
    assert qc_doc["counters"]["skip_window_checked"] == 1
    assert qc_doc["counters"]["skip_window_recovered"] == 0
    assert qc_doc["counters"]["skip_window_empty"] == 1


def test_recovered_hallucination_phrase_is_rejected_before_merge(monkeypatch, tmp_path):
    recovered = [
        _Segment(
            12.0,
            13.0,
            [
                _Word(" Thank", 12.0, 12.5),
                _Word(" you", 12.5, 12.7),
                _Word(" for", 12.7, 12.8),
                _Word(" watching.", 12.8, 13.0),
            ],
        )
    ]
    model = _SkipModel(_base_segments(), recovered)
    video, _video_path = _wire_process(monkeypatch, tmp_path, model, duration=31.0)

    assert generate.process(video) == "ok"
    assert len(model.clip_calls) == 1

    words = json.loads((tmp_path / "ep.dubtitles.words.json").read_text())["words"]
    assert [w["text"] for w in words] == [" La.", " Next."]
    srt = (tmp_path / "ep.eng.dubtitles.srt").read_text()
    assert "watching" not in srt.lower()
    qc_doc = json.loads((tmp_path / "ep.dubtitles.qc.json").read_text())
    assert qc_doc["counters"]["skip_window_checked"] == 1
    assert qc_doc["counters"]["skip_window_recovered"] == 0
    assert qc_doc["counters"]["skip_window_empty"] == 1


def test_grunts_and_implausibly_slow_segments_are_not_added(monkeypatch, tmp_path):
    recovered = [
        _Segment(5.0, 6.0, [_Word(" Hm...", 5.0, 6.0)]),
        _Segment(6.0, 7.0, [_Word(" Er...", 6.0, 7.0)]),
        _Segment(7.0, 7.8, [_Word(" Tch!", 7.0, 7.8)]),
        _Segment(7.8, 18.3, [_Word(" Hold", 7.8, 8.2), _Word(" on.", 18.0, 18.3)]),
    ]
    model = _SkipModel(_base_segments(), recovered)
    video, _video_path = _wire_process(monkeypatch, tmp_path, model, duration=31.0)

    assert generate.process(video) == "ok"
    assert len(model.clip_calls) == 1

    words = json.loads((tmp_path / "ep.dubtitles.words.json").read_text())["words"]
    assert [w["text"] for w in words] == [" La.", " Next."]
    conf = json.loads((tmp_path / "ep.dubtitles.conf.json").read_text())
    joined = " ".join(c["text"] for c in conf).lower()
    assert "hm" not in joined and "tch" not in joined and "hold" not in joined
    qc_doc = json.loads((tmp_path / "ep.dubtitles.qc.json").read_text())
    assert qc_doc["counters"]["skip_window_checked"] == 1
    assert qc_doc["counters"]["skip_window_recovered"] == 0
    assert qc_doc["counters"]["skip_window_empty"] == 1


def test_a_grunt_is_dropped_and_real_dialogue_in_the_same_slice_is_kept(monkeypatch, tmp_path):
    recovered = [
        _Segment(5.0, 5.5, [_Word(" Hm...", 5.0, 5.5)]),
        _Segment(
            6.0,
            6.7,
            [_Word(" Mind", 6.0, 6.2), _Word(" the", 6.2, 6.4), _Word(" step.", 6.4, 6.7)],
        ),
    ]
    model = _SkipModel(_base_segments(), recovered)
    video, _video_path = _wire_process(monkeypatch, tmp_path, model, duration=31.0)

    assert generate.process(video) == "ok"
    words = json.loads((tmp_path / "ep.dubtitles.words.json").read_text())["words"]
    assert [w["text"] for w in words] == [" La.", " Mind", " the", " step.", " Next."]
    qc_doc = json.loads((tmp_path / "ep.dubtitles.qc.json").read_text())
    assert qc_doc["counters"]["skip_window_recovered"] == 1


def test_recovered_words_overlapping_existing_or_each_other_are_dropped(monkeypatch, tmp_path):
    recovered = [
        _Segment(0.2, 1.5, [_Word(" Duplicate", 0.5, 1.5)]),
        _Segment(9.8, 11.5, [_Word(" Kept", 10.0, 11.0), _Word(" Again", 10.5, 11.5)]),
        _Segment(29.5, 30.5, [_Word(" Tail", 29.5, 30.5)]),
    ]
    model = _SkipModel(_base_segments(), recovered)
    video, _video_path = _wire_process(monkeypatch, tmp_path, model, duration=31.0)

    assert generate.process(video) == "ok"

    words = json.loads((tmp_path / "ep.dubtitles.words.json").read_text())["words"]
    assert [w["text"] for w in words] == [" La.", " Kept", " Next."]
    assert words[1]["start"] == 10.0 and words[1]["end"] == 11.0
    for prev, cur in zip(words, words[1:], strict=False):
        assert prev["end"] <= cur["start"]


def _one_line_per_clip(clip):
    start = float(clip.split(",")[0])
    words = [_Word(" Kept", start + 1.0, start + 1.5), _Word(" line.", start + 1.5, start + 2.0)]
    return [_Segment(start + 1.0, start + 2.0, words)]


def _counters(tmp_path):
    doc = json.loads((tmp_path / "ep.dubtitles.qc.json").read_text())
    return {k.removeprefix("skip_window_"): v for k, v in doc["counters"].items() if k.startswith("skip_window_")}


def test_every_stretch_with_speech_is_redone_with_no_limit_on_count_or_length(monkeypatch, tmp_path, detector):
    full = [_Segment(t, t + 1.0, [_Word(" Line.", t, t + 1.0)]) for t in (0.0, 30.0, 60.0, 90.0, 120.0, 250.0)]
    model = _SkipModel(full, _one_line_per_clip)
    video, _video_path = _wire_process(monkeypatch, tmp_path, model, duration=251.0)

    assert generate.process(video) == "ok"
    assert [call[1]["clip_timestamps"] for call in model.clip_calls] == [
        "1.000,30.000",
        "31.000,60.000",
        "61.000,90.000",
        "91.000,120.000",
        "121.000,250.000",
    ]
    assert _counters(tmp_path) == {
        "checked": 5,
        "redone": 5,
        "skipped": 0,
        "recovered": 5,
        "empty": 0,
        "failed": 0,
        "detect_failed": 0,
    }


def test_a_stretch_without_speech_is_not_retranscribed(monkeypatch, tmp_path, detector, capsys):
    full = [_Segment(t, t + 1.0, [_Word(" Line.", t, t + 1.0)]) for t in (0.0, 30.0, 60.0)]
    detector.silent = {1.0}
    model = _SkipModel(full, _one_line_per_clip)
    video, _video_path = _wire_process(monkeypatch, tmp_path, model, duration=61.0)

    assert generate.process(video) == "ok"
    assert detector.checked == [(1.0, 30.0), (31.0, 60.0)]
    assert [call[1]["clip_timestamps"] for call in model.clip_calls] == ["31.000,60.000"]
    assert _counters(tmp_path) == {
        "checked": 2,
        "redone": 1,
        "skipped": 1,
        "recovered": 1,
        "empty": 0,
        "failed": 0,
        "detect_failed": 0,
    }
    assert "checked 2 stretch(es), redone 1, skipped 1" in capsys.readouterr().out


def test_a_detector_failure_leaves_the_stretch_alone_and_is_counted(monkeypatch, tmp_path, capsys):
    def broken(wav, start, end):
        raise OSError("unreadable")

    monkeypatch.setattr(generate, "_stretch_has_speech", broken, raising=False)
    model = _SkipModel(_base_segments(), _one_line_per_clip)
    video, _video_path = _wire_process(monkeypatch, tmp_path, model, duration=31.0)

    assert generate.process(video) == "ok"
    assert model.clip_calls == []
    words = json.loads((tmp_path / "ep.dubtitles.words.json").read_text())["words"]
    assert [w["text"] for w in words] == [" La.", " Next."]
    assert _counters(tmp_path) == {
        "checked": 1,
        "redone": 0,
        "skipped": 0,
        "recovered": 0,
        "empty": 0,
        "failed": 0,
        "detect_failed": 1,
    }
    assert "speech detector failed" in capsys.readouterr().out


def test_a_failed_retranscription_is_counted_and_changes_nothing(monkeypatch, tmp_path):
    def broken(clip):
        raise ValueError("decode")

    model = _SkipModel(_base_segments(), broken)
    video, _video_path = _wire_process(monkeypatch, tmp_path, model, duration=31.0)

    assert generate.process(video) == "ok"
    assert _counters(tmp_path) == {
        "checked": 1,
        "redone": 1,
        "skipped": 0,
        "recovered": 0,
        "empty": 0,
        "failed": 1,
        "detect_failed": 0,
    }


def test_a_transcript_with_no_segments_is_one_word_free_stretch(tmp_path, detector):
    model = _SkipModel([], _one_line_per_clip)
    result = generate._transcribe_local_wav(model, str(tmp_path / "a.wav"), duration_seconds=40.0)
    assert detector.checked == [(0.0, 40.0)]
    assert [w.word for s in result.segments for w in s.words] == [" Kept", " line."]


def test_the_real_detector_gets_only_the_stretch_of_the_wav_at_threshold_0_3(monkeypatch, tmp_path):
    np = pytest.importorskip("numpy")
    wav = tmp_path / "a.wav"
    with wave.open(str(wav), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(16000)
        f.writeframes(b"".join(struct.pack("<h", n // 16000) for n in range(16000 * 5)))
    seen = []

    class _Options:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

    def speech(audio, vad_options, sampling_rate):
        seen.append((audio, vad_options.kwargs, sampling_rate))
        return [{"start": 0, "end": 1}] if len(seen) == 1 else []

    fake = types.ModuleType("faster_whisper.vad")
    fake.VadOptions, fake.get_speech_timestamps = _Options, speech
    monkeypatch.setitem(sys.modules, "faster_whisper.vad", fake)

    assert generate._stretch_has_speech(str(wav), 1.0, 3.0) is True
    assert generate._stretch_has_speech(str(wav), 3.0, 5.0) is False
    audio, options, rate = seen[0]
    assert options == {"threshold": 0.3}
    assert rate == 16000
    assert audio.dtype == np.float32
    assert len(audio) == 32000
    assert (audio[0], audio[-1]) == (1 / 32768, 2 / 32768)


def test_a_long_leading_stretch_is_recovered(monkeypatch, tmp_path):
    full = [_Segment(30.0, 31.0, [_Word(" Start.", 30.0, 31.0)])]
    recovered = [
        _Segment(
            12.0,
            13.0,
            [_Word(" Hello", 12.0, 12.5), _Word(" there.", 12.5, 13.0)],
        )
    ]
    model = _SkipModel(full, recovered)
    video, _video_path = _wire_process(monkeypatch, tmp_path, model, duration=31.0)

    assert generate.process(video) == "ok"
    assert len(model.clip_calls) == 1
    assert model.clip_calls[0][1]["clip_timestamps"] == "0.000,30.000"
    words = json.loads((tmp_path / "ep.dubtitles.words.json").read_text())["words"]
    assert [w["text"] for w in words] == [" Hello", " there.", " Start."]
    qc_doc = json.loads((tmp_path / "ep.dubtitles.qc.json").read_text())
    assert qc_doc["counters"]["skip_window_checked"] == 1
    assert qc_doc["counters"]["skip_window_recovered"] == 1


def test_a_last_segment_before_the_end_of_audio_is_checked(monkeypatch, tmp_path):
    full = _pad_segments(count=9)
    full.append(_Segment(70.0, 75.0, [_Word(" Last.", 70.0, 75.0)]))
    recovered = [_Segment(80.0, 81.0, [_Word(" Tail.", 80.0, 81.0)])]
    model = _SkipModel(full, recovered)
    video, _video_path = _wire_process(monkeypatch, tmp_path, model, duration=100.0)

    assert generate.process(video) == "ok"
    assert len(model.clip_calls) == 1
    assert model.clip_calls[0][1]["clip_timestamps"] == "75.000,100.000"
    words = json.loads((tmp_path / "ep.dubtitles.words.json").read_text())["words"]
    assert any(w["text"] == " Tail." and w["start"] == 80.0 for w in words)


def test_gap_detector_ignores_short_stretches_and_flags_long_ones():
    assert generate.skipped_window_gaps([{"start": 0.0, "end": 1.0}], 9.0) == []
    assert generate.skipped_window_gaps([{"start": 0.0, "end": 1.0}], 12.0) == [(1.0, 12.0)]
    assert generate.skipped_window_gaps([{"start": 0.0, "end": 1.0}, {"start": 9.0, "end": 10.0}], 11.0) == []
    assert generate.skipped_window_gaps([{"start": 0.0, "end": 1.0}, {"start": 11.0, "end": 12.0}], 12.0) == [(1.0, 11.0)]
    assert generate.skipped_window_gaps([{"start": 12.0, "end": 13.0}], 14.0) == [(0.0, 12.0)]


def test_gap_detector_flags_the_33_8s_case():
    segments = [{"start": k * 8.0, "end": k * 8.0 + 1.0} for k in range(27)] + [
        {"start": 218.44, "end": 220.52},
        {"start": 252.24, "end": 253.0},
    ]
    assert generate.skipped_window_gaps(segments, 253.0) == [(220.52, 252.24)]


def test_the_33_8s_case_recovers_speech(monkeypatch, tmp_path):
    full = _pad_segments(count=27)
    full.extend(
        [
            _Segment(218.44, 220.52, [_Word(" Back.", 218.44, 220.52)]),
            _Segment(252.24, 253.0, [_Word(" Rule.", 252.24, 253.0)]),
        ]
    )
    recovered = [
        _Segment(
            227.76,
            229.0,
            [_Word(" Mind", 227.76, 228.0), _Word(" the", 228.0, 228.3), _Word(" step.", 228.3, 229.0)],
        )
    ]
    model = _SkipModel(full, recovered)
    video, _video_path = _wire_process(monkeypatch, tmp_path, model, duration=253.0)

    assert generate.process(video) == "ok"
    assert len(model.clip_calls) == 1
    assert model.clip_calls[0][1]["clip_timestamps"] == "220.520,252.240"
    words = json.loads((tmp_path / "ep.dubtitles.words.json").read_text())["words"]
    at = next(i for i, w in enumerate(words) if w["text"] == " Mind")
    assert [(w["text"], w["start"], w["end"]) for w in words[at : at + 3]] == [
        (" Mind", 227.76, 228.0),
        (" the", 228.0, 228.3),
        (" step.", 228.3, 229.0),
    ]
    for prev, cur in zip(words, words[1:], strict=False):
        assert prev["end"] <= cur["start"]
    qc_doc = json.loads((tmp_path / "ep.dubtitles.qc.json").read_text())
    assert qc_doc["counters"]["skip_window_checked"] == 1
    assert qc_doc["counters"]["skip_window_recovered"] == 1


def test_batch_path_recovers_skipped_windows(monkeypatch, tmp_path):
    vids = []
    for name in ("a.mkv", "b.mkv"):
        p = tmp_path / name
        p.write_bytes(b"x" * 1000)
        vids.append(str(p))

    def fake_preflight(video):
        stem = os.path.splitext(video)[0]
        return (stem, 1, stem + ".dubtitles.fail")

    def fake_extract(video, idx, wav):
        with open(wav, "wb") as f:
            f.write(b"RIFF" + b"\0" * 100)
        return True

    monkeypatch.setattr(generate, "_preflight_video", fake_preflight)
    monkeypatch.setattr(generate, "extract_wav", fake_extract)
    monkeypatch.setattr(generate, "audio_start_time", lambda video, idx: None)
    monkeypatch.setattr(generate, "media_duration", lambda path: 31.0)
    monkeypatch.setenv("SKIP_IF_SRT", "0")

    class _BatchSkipModel:
        def __init__(self):
            self.batch_calls = []
            self.single_calls = []

        def transcribe_batch(self, wavs, **kwargs):
            self.batch_calls.append(list(wavs))
            return [(_base_segments(), None) for _ in wavs]

        def transcribe(self, wav, **kwargs):
            self.single_calls.append((wav, kwargs))
            if kwargs.get("clip_timestamps"):
                return [_Segment(12.0, 13.0, [_Word(" Batch", 12.0, 12.5), _Word(" found.", 12.5, 13.0)])], None
            return _base_segments(), None

    model = _BatchSkipModel()
    monkeypatch.setattr(generate, "WMODEL", model)

    td, results, ready = generate._prepare_batch(vids)
    out = generate.process_batch(vids, prepared=(td, results, ready))

    assert out == {v: "ok" for v in vids}
    assert len(model.batch_calls) == 1
    assert len(model.single_calls) == 2
    for v in vids:
        stem = os.path.splitext(v)[0]
        words = json.loads(open(stem + ".dubtitles.words.json").read())["words"]
        assert [w["text"] for w in words] == [" La.", " Batch", " found.", " Next."]
        qc_doc = json.loads(open(stem + ".dubtitles.qc.json").read())
        assert qc_doc["counters"]["skip_window_recovered"] == 1
        assert qc_doc["counters"]["skip_window_checked"] == 1


def test_local_fallback_path_recovers_skipped_windows(monkeypatch, tmp_path):
    wav = tmp_path / "a.wav"
    wav.write_bytes(b"RIFF" + b"\0" * 100)
    model = _SkipModel(_base_segments(), [_Segment(12.0, 13.0, [_Word(" Fallback.", 12.0, 13.0)])])

    result = generate._transcribe_local_wav(model, str(wav))
    assert any(w.word.strip() == "Fallback." for s in result.segments for w in s.words)
    assert len(model.clip_calls) == 1
    stats = generate._pop_recovery_stats(str(wav))
    assert stats["checked"] == 1 and stats["recovered"] == 1


def test_provider_result_is_not_given_a_slice_call(monkeypatch):
    seen = []

    class _ProviderShaped:
        def __init__(self, provider):
            self.provider = provider

        def transcribe(self, wav, **kwargs):
            seen.append(kwargs)
            return asr_result.ASRResult(
                segments=[
                    asr_result.ASRSegment(
                        start=100.0,
                        end=101.0,
                        text=" La.",
                        avg_logprob=-0.1,
                        no_speech_prob=0.01,
                        words=[asr_result.ASRWord(word=" La.", start=100.0, end=101.0, prob=0.9)],
                    ),
                    asr_result.ASRSegment(
                        start=130.0,
                        end=131.0,
                        text=" Next.",
                        avg_logprob=-0.1,
                        no_speech_prob=0.01,
                        words=[asr_result.ASRWord(word=" Next.", start=130.0, end=131.0, prob=0.9)],
                    ),
                ],
                confidence_source="whisper",
            )

    monkeypatch.setattr(generate, "WMODEL", _ProviderShaped(object()))
    generate._transcribe_wav("episode.wav", duration_seconds=131.0)
    assert len(seen) == 1
    assert "clip_timestamps" not in seen[0]


# --- strict gates for recovered slices ----------------------------------------------


def test_a_recovered_segment_with_high_no_speech_prob_is_dropped(monkeypatch, tmp_path):
    recovered = [
        _Segment(5.0, 6.0, [_Word(" Welcome", 5.0, 5.5), _Word(" back.", 5.5, 6.0)], nsp=0.7),
        _Segment(7.0, 8.0, [_Word(" Mind", 7.0, 7.3), _Word(" the", 7.3, 7.6), _Word(" step.", 7.6, 8.0)], nsp=0.6),
    ]
    model = _SkipModel(_base_segments(), recovered)
    video, _video_path = _wire_process(monkeypatch, tmp_path, model, duration=31.0)

    assert generate.process(video) == "ok"
    words = json.loads((tmp_path / "ep.dubtitles.words.json").read_text())["words"]
    assert [w["text"] for w in words] == [" La.", " Mind", " the", " step.", " Next."]


def test_a_recovered_segment_with_low_avg_logprob_is_dropped(monkeypatch, tmp_path):
    recovered = [
        _Segment(5.0, 6.0, [_Word(" Low", 5.0, 5.5), _Word(" confidence.", 5.5, 6.0)], lp=-1.2),
        _Segment(7.0, 8.0, [_Word(" Hold", 7.0, 7.4), _Word(" steady.", 7.4, 8.0)], lp=-1.0),
    ]
    model = _SkipModel(_base_segments(), recovered)
    video, _video_path = _wire_process(monkeypatch, tmp_path, model, duration=31.0)

    assert generate.process(video) == "ok"
    words = json.loads((tmp_path / "ep.dubtitles.words.json").read_text())["words"]
    assert [w["text"] for w in words] == [" La.", " Hold", " steady.", " Next."]


def test_a_recovered_segment_with_high_compression_ratio_is_dropped(monkeypatch, tmp_path):
    recovered = [
        _Segment(5.0, 6.0, [_Word(" Looping", 5.0, 5.5), _Word(" line.", 5.5, 6.0)], cr=2.5),
        _Segment(7.0, 8.0, [_Word(" Fresh", 7.0, 7.4), _Word(" air.", 7.4, 8.0)], cr=2.4),
    ]
    model = _SkipModel(_base_segments(), recovered)
    video, _video_path = _wire_process(monkeypatch, tmp_path, model, duration=31.0)

    assert generate.process(video) == "ok"
    words = json.loads((tmp_path / "ep.dubtitles.words.json").read_text())["words"]
    assert [w["text"] for w in words] == [" La.", " Fresh", " air.", " Next."]


@pytest.mark.parametrize(
    "credit",
    ["Teksting av Example Person", "Untertitel von Beispiel Firma", "Sous-titres par Exemple"],
)
def test_a_subtitle_credit_in_another_language_is_dropped(monkeypatch, tmp_path, credit):
    recovered = [
        _Segment(5.0, 6.0, [_Word(" " + credit, 5.0, 6.0)]),
        _Segment(7.0, 8.0, [_Word(" Right", 7.0, 7.4), _Word(" away.", 7.4, 8.0)]),
    ]
    model = _SkipModel(_base_segments(), recovered)
    video, _video_path = _wire_process(monkeypatch, tmp_path, model, duration=31.0)

    assert generate.process(video) == "ok"
    words = json.loads((tmp_path / "ep.dubtitles.words.json").read_text())["words"]
    assert [w["text"] for w in words] == [" La.", " Right", " away.", " Next."]


@pytest.mark.parametrize(
    "foreign", ["Hello \u041f\u0440\u0438\u0432\u0435\u0442", "Hello \u0393\u03b5\u03b9\u03b1 \u03c3\u03bf\u03c5"]
)
def test_a_recovered_segment_with_foreign_script_is_dropped(monkeypatch, tmp_path, foreign):
    recovered = [
        _Segment(5.0, 6.0, [_Word(" " + foreign, 5.0, 6.0)]),
        _Segment(7.0, 8.0, [_Word(" Right", 7.0, 7.4), _Word(" away.", 7.4, 8.0)]),
    ]
    model = _SkipModel(_base_segments(), recovered)
    video, _video_path = _wire_process(monkeypatch, tmp_path, model, duration=31.0)

    assert generate.process(video) == "ok"
    words = json.loads((tmp_path / "ep.dubtitles.words.json").read_text())["words"]
    assert [w["text"] for w in words] == [" La.", " Right", " away.", " Next."]


def test_repeated_filler_is_dropped_but_a_real_line_with_the_same_word_is_kept(monkeypatch, tmp_path):
    recovered = [
        _Segment(5.0, 6.0, [_Word(" Yes,", 5.0, 5.3), _Word(" yes,", 5.3, 5.6), _Word(" yes.", 5.6, 6.0)]),
        _Segment(7.0, 8.0, [_Word(" Yes,", 7.0, 7.3), _Word(" I", 7.3, 7.6), _Word(" know.", 7.6, 8.0)]),
    ]
    model = _SkipModel(_base_segments(), recovered)
    video, _video_path = _wire_process(monkeypatch, tmp_path, model, duration=31.0)

    assert generate.process(video) == "ok"
    words = json.loads((tmp_path / "ep.dubtitles.words.json").read_text())["words"]
    assert [w["text"] for w in words] == [" La.", " Yes,", " I", " know.", " Next."]


def test_a_recovered_show_title_line_is_dropped_but_a_sentence_mentioning_it_is_kept(monkeypatch, tmp_path):
    monkeypatch.setenv("SHOW_NAME", "The Invented Show (2020) {tvdb-123456}")
    recovered = [
        _Segment(
            5.0,
            6.0,
            [
                _Word(" This", 5.0, 5.2),
                _Word(" is", 5.2, 5.4),
                _Word(" The", 5.4, 5.6),
                _Word(" Invented", 5.6, 5.8),
                _Word(" Show!", 5.8, 6.0),
            ],
        ),
        _Segment(
            7.0,
            8.0,
            [
                _Word(" I", 7.0, 7.1),
                _Word(" watched", 7.1, 7.3),
                _Word(" The", 7.3, 7.5),
                _Word(" Invented", 7.5, 7.7),
                _Word(" Show", 7.7, 7.9),
                _Word(" yesterday.", 7.9, 8.0),
            ],
        ),
    ]
    model = _SkipModel(_base_segments(), recovered)
    video, _video_path = _wire_process(monkeypatch, tmp_path, model, duration=31.0)

    assert generate.process(video) == "ok"
    words = json.loads((tmp_path / "ep.dubtitles.words.json").read_text())["words"]
    assert [w["text"] for w in words] == [" La.", " I", " watched", " The", " Invented", " Show", " yesterday.", " Next."]


@pytest.mark.parametrize("stock", ["Thank you.", "You", "The End"])
def test_a_bare_stock_phrase_is_dropped_but_a_sentence_containing_it_is_kept(monkeypatch, tmp_path, stock):
    recovered = [
        _Segment(5.0, 6.0, [_Word(" " + stock, 5.0, 6.0)]),
        _Segment(7.0, 8.0, [_Word(" Thank", 7.0, 7.3), _Word(" you,", 7.3, 7.6), _Word(" captain.", 7.6, 8.0)]),
    ]
    model = _SkipModel(_base_segments(), recovered)
    video, _video_path = _wire_process(monkeypatch, tmp_path, model, duration=31.0)

    assert generate.process(video) == "ok"
    words = json.loads((tmp_path / "ep.dubtitles.words.json").read_text())["words"]
    assert [w["text"] for w in words] == [" La.", " Thank", " you,", " captain.", " Next."]


# --- boundary echoes, unusable timestamps and bookkeeping ----------------------------


def _words_doc(tmp_path):
    return json.loads((tmp_path / "ep.dubtitles.words.json").read_text())


def _line(start, end, text):
    return _Segment(start, end, [_Word(text, start, end)])


@pytest.mark.parametrize(
    "echo",
    [_line(1.0, 1.5, " la!"), _line(29.5, 30.0, " Next.")],
    ids=["after-the-previous-line", "before-the-next-line"],
)
def test_a_line_repeating_its_neighbour_at_the_stretch_edge_is_dropped(monkeypatch, tmp_path, echo):
    model = _SkipModel(_base_segments(), [echo])
    video, _video_path = _wire_process(monkeypatch, tmp_path, model, duration=31.0)

    assert generate.process(video) == "ok"
    assert [w["text"] for w in _words_doc(tmp_path)["words"]] == [" La.", " Next."]
    assert _counters(tmp_path)["empty"] == 1


def test_an_echo_of_the_last_words_of_a_longer_line_is_dropped(monkeypatch, tmp_path):
    full = _base_segments()
    full[0] = _Segment(0.0, 1.0, [_Word(" Oh,", 0.0, 0.5), _Word(" really?", 0.5, 1.0)])
    model = _SkipModel(full, [_line(1.0, 1.5, " Really?")])
    video, _video_path = _wire_process(monkeypatch, tmp_path, model, duration=31.0)

    assert generate.process(video) == "ok"
    assert [w["text"] for w in _words_doc(tmp_path)["words"]] == [" Oh,", " really?", " Next."]


@pytest.mark.parametrize(
    "line",
    [_line(5.0, 5.5, " La."), _line(1.0, 1.5, " Go.")],
    ids=["same-words-away-from-the-edge", "other-words-at-the-edge"],
)
def test_a_line_that_is_not_an_edge_echo_is_kept(monkeypatch, tmp_path, line):
    model = _SkipModel(_base_segments(), [line])
    video, _video_path = _wire_process(monkeypatch, tmp_path, model, duration=31.0)

    assert generate.process(video) == "ok"
    assert len(_words_doc(tmp_path)["words"]) == 3


def test_recovery_into_an_empty_transcript_reports_whisper_confidence(monkeypatch, tmp_path):
    model = _SkipModel([], _one_line_per_clip)
    video, _video_path = _wire_process(monkeypatch, tmp_path, model, duration=31.0)

    assert generate.process(video) == "ok"
    doc = _words_doc(tmp_path)
    assert doc["confidence_source"] == "whisper"
    assert doc["confidence_missing_fields"] == []


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf")])
def test_a_recovered_word_without_a_finite_time_is_not_merged(monkeypatch, tmp_path, bad):
    recovered = [_Segment(10.0, 11.0, [_Word(" Mind", 10.0, 11.0), _Word(" gap.", bad, bad)])]
    model = _SkipModel(_base_segments(), recovered)
    video, _video_path = _wire_process(monkeypatch, tmp_path, model, duration=31.0)

    assert generate.process(video) == "ok"
    assert [w["text"] for w in _words_doc(tmp_path)["words"]] == [" La.", " Mind", " Next."]


def test_a_video_changed_during_transcription_leaves_no_recovery_stats(monkeypatch, tmp_path):
    def grow(clip):
        (tmp_path / "ep.mkv").write_bytes(b"x" * 2000)
        return []

    generate._SKIP_WINDOW_STATS.clear()
    model = _SkipModel(_base_segments(), grow)
    video, _video_path = _wire_process(monkeypatch, tmp_path, model, duration=31.0)

    assert generate.process(video) == "video-changed"
    assert generate._SKIP_WINDOW_STATS == {}


def test_a_recovered_segment_that_loses_words_keeps_only_the_text_of_the_rest():
    recovered = asr_result.ASRResult(
        segments=[
            asr_result.ASRSegment(
                start=0.5,
                end=4.0,
                text=" Dup Kept line.",
                words=[
                    asr_result.ASRWord(word=" Dup", start=0.5, end=1.5),
                    asr_result.ASRWord(word=" Kept", start=2.0, end=3.0),
                    asr_result.ASRWord(word=" line.", start=3.0, end=4.0),
                ],
            )
        ],
        confidence_source="whisper",
    )
    existing = [asr_result.ASRSegment(start=0.0, end=1.0, text=" La.", words=[])]

    merged, added = generate._merge_recovered_segments(existing, recovered, 1.0, 30.0)

    assert added
    assert merged[1].text == " Kept line."


def test_batch_recovery_reuses_the_measured_duration(monkeypatch, tmp_path):
    wav = str(tmp_path / "a.wav")

    class _Batch:
        def transcribe_batch(self, wavs, **kwargs):
            return [(_base_segments(), None)]

        def transcribe(self, wav, **kwargs):
            return [], None

    def remeasured(path):
        raise AssertionError("the duration was already measured")

    monkeypatch.setattr(generate, "media_duration", remeasured)
    monkeypatch.setattr(generate, "WMODEL", _Batch())

    generate._transcribe_batch_wavs([wav], [45.0])
    assert generate._pop_recovery_stats(wav)["checked"] == 2


def test_a_batch_item_that_is_already_a_result_gets_no_slice_call(monkeypatch, tmp_path):
    class _Batch:
        def transcribe_batch(self, wavs, **kwargs):
            return [asr_result.ASRResult(segments=[], confidence_source="none")]

        def transcribe(self, wav, **kwargs):
            raise AssertionError("no slice call for an already adapted result")

    monkeypatch.setattr(generate, "WMODEL", _Batch())

    wav = str(tmp_path / "a.wav")
    generate._transcribe_batch_wavs([wav], [45.0])
    assert generate._pop_recovery_stats(wav) is None
