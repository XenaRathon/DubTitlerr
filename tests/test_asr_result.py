"""ASRResult shape, backend adapters, and unknown-confidence behaviour.

Synthetic fixtures only: no real subtitle or dub text, no GPU, no faster-whisper install
(stubbed before importing generate.py, as the other generate tests do).
"""

import json
import math
import os
import sys
import types

import pytest

if "faster_whisper" not in sys.modules:
    _fake = types.ModuleType("faster_whisper")
    _fake.WhisperModel = lambda *a, **k: object()
    sys.modules["faster_whisper"] = _fake

import asr_audiocpp  # noqa: E402
import asr_result  # noqa: E402
import common  # noqa: E402
import generate  # noqa: E402
import glossary  # noqa: E402
import hallucination  # noqa: E402
import qc  # noqa: E402
import reflow  # noqa: E402
import repair  # noqa: E402
import unresolved  # noqa: E402


class _Word:
    def __init__(self, word, start, end, probability):
        self.word, self.start, self.end, self.probability = word, start, end, probability


class _Seg:
    def __init__(self, start, end, text, nsp, avg, words):
        self.start, self.end, self.text = start, end, text
        self.no_speech_prob, self.avg_logprob, self.words = nsp, avg, words


class _NoProbWord:
    def __init__(self, word, start, end):
        self.word, self.start, self.end = word, start, end


class _FakeModel:
    def __init__(self, segs):
        self.segs = segs

    def transcribe(self, *a, **kw):
        return iter(self.segs), object()


def _edge_whisper_fixture():
    return [
        _Seg(
            0.0,
            1.0,
            " plain line.",
            0.1,
            -0.4,
            [_Word(" plain", 0.0, 0.4, 0.0), _NoProbWord(" line.", 0.5, 1.0)],
        )
    ]


def _whisper_fixture():
    return [
        _Seg(
            0.0,
            1.7,
            " north gate opens.",
            0.12,
            -0.2,
            [_Word(" north", 0.0, 0.4, 0.93), _Word(" gate", 0.45, 0.9, 0.88), _Word(" opens.", 0.95, 1.7, 0.72)],
        ),
        _Seg(
            2.0,
            3.5,
            " hold still.",
            0.08,
            -1.1,
            [_Word(" hold", 2.0, 2.4, 0.20), _Word(" still.", 2.5, 3.4, 0.15)],
        ),
    ]


def test_asr_result_requires_a_valid_confidence_source_and_keeps_unknown_none():
    with pytest.raises(TypeError):
        asr_result.ASRResult(segments=[])

    with pytest.raises(ValueError):
        asr_result.ASRResult(segments=[], confidence_source="guessed")

    seg = asr_result.ASRSegment(start=0.0, end=1.0, text="x", avg_logprob=None, no_speech_prob=None)
    word = asr_result.ASRWord(word="x", start=0.0, end=0.5, prob=None)
    result = asr_result.ASRResult(segments=[seg], confidence_source="none")
    assert seg.avg_logprob is None and seg.no_speech_prob is None
    assert word.prob is None
    assert result.confidence_source == "none"


def test_faster_whisper_adapter_preserves_values_and_reports_whisper():
    raw = _whisper_fixture()
    # Whisper's legacy path coerced 0.0 and a missing probability attribute to 1.0.
    raw[0].words[0].probability = 0.0
    raw[0].words.append(_NoProbWord(" tail", 1.1, 1.3))
    result = asr_result.from_faster_whisper(raw)

    assert result.confidence_source == "whisper"
    assert asr_result.missing_confidence_fields(result) == []
    assert result.segments[0].start == 0.0 and result.segments[0].end == 1.7
    assert result.segments[0].text == " north gate opens."
    assert result.segments[0].avg_logprob == -0.2
    assert result.segments[0].no_speech_prob == 0.12
    assert [w.word for w in result.segments[0].words] == [" north", " gate", " opens.", " tail"]
    assert result.segments[0].words[0].prob == 1.0
    assert result.segments[0].words[3].prob == 1.0
    assert result.segments[1].words[0].prob == 0.20


def test_adapter_unknowns_are_none_and_sources_are_data_driven():
    empty = asr_result.from_faster_whisper([])
    assert empty.segments == []
    assert empty.confidence_source == "none"
    assert asr_result.missing_confidence_fields(empty) == ["avg_logprob", "no_speech_prob", "prob"]

    # Segment-only faster-whisper result: segment fields present, no word probability.
    segment_only = asr_result.from_faster_whisper([_Seg(0.0, 1.0, " line.", 0.1, -0.2, [])])
    assert segment_only.confidence_source == "partial"
    assert segment_only.segments[0].words == []
    assert asr_result.missing_confidence_fields(segment_only) == ["prob"]

    # Partial/none are for backends that really report less confidence (e.g. audio.cpp).
    partial = asr_result.from_audiocpp([_Seg(0.0, 1.0, " line.", None, -0.2, [_Word(" line.", 0.0, 1.0, None)])])
    assert partial.confidence_source == "partial"
    assert partial.segments[0].avg_logprob == -0.2
    assert partial.segments[0].no_speech_prob is None
    assert partial.segments[0].words[0].prob is None
    assert asr_result.missing_confidence_fields(partial) == ["no_speech_prob", "prob"]

    none = asr_result.from_audiocpp([_Seg(0.0, 1.0, " line.", None, None, [_Word(" line.", 0.0, 1.0, None)])])
    assert none.confidence_source == "none"


def test_audiocpp_adapter_uses_none_for_segments_and_real_word_confidence_only():
    with_conf = asr_audiocpp.parse_audiocpp_words(
        [
            {"start_sample": 0, "end_sample": 16000, "word": " hi", "confidence": 0.85},
            {"start_sample": 17000, "end_sample": 32000, "word": " there.", "confidence": 0.7},
        ]
    )
    assert with_conf[0].no_speech_prob is None and with_conf[0].avg_logprob is None
    assert with_conf[0].words[0].probability == pytest.approx(0.85)
    assert with_conf[0].words[1].probability == pytest.approx(0.7)

    partial = asr_result.from_audiocpp(with_conf)
    assert partial.confidence_source == "partial"
    assert partial.segments[0].avg_logprob is None and partial.segments[0].no_speech_prob is None
    assert [w.prob for w in partial.segments[0].words] == [pytest.approx(0.85), pytest.approx(0.7)]
    assert asr_result.missing_confidence_fields(partial) == ["avg_logprob", "no_speech_prob"]

    without_conf = asr_audiocpp.parse_audiocpp_words([{"start_sample": 0, "end_sample": 16000, "word": " Hi.", "confidence": 0}])
    none = asr_result.from_audiocpp(without_conf)
    assert none.confidence_source == "none"
    assert none.segments[0].words[0].prob is None
    assert asr_result.missing_confidence_fields(none) == ["avg_logprob", "no_speech_prob", "prob"]


def test_audiocpp_module_exposes_the_adapter():
    segs = asr_audiocpp.parse_audiocpp_words([{"start_sample": 0, "end_sample": 16000, "word": " Hi.", "confidence": 0.5}])
    result = asr_audiocpp.to_asr_result(segs)
    assert isinstance(result, asr_result.ASRResult)
    assert result.confidence_source == "partial"


def test_segment_only_result_derives_word_prob_from_avg_logprob_and_keeps_partial_source():
    raw = [_Seg(0.0, 1.0, " hello.", 0.1, -0.7, [])]
    result = asr_result.from_faster_whisper(raw)
    assert result.confidence_source == "partial"
    words, segments = generate._segs_to_words(result)
    assert words[0]["prob"] == pytest.approx(math.exp(-0.7))
    assert segments[0]["no_speech_prob"] == 0.1
    cards = reflow.reflow(words, segments, audio_duration=1.2)
    assert cards and cards[0]["avg_logprob"] is not None
    assert cards[0]["no_speech_prob"] == 0.1


def test_empty_result_is_none_source_and_fails_without_cards(monkeypatch, tmp_path, capsys):
    v = tmp_path / "ep.mkv"
    v.write_bytes(b"x" * 1000)
    monkeypatch.setenv("ASR_BACKEND", "audiocpp")
    monkeypatch.setattr(generate, "eng_audio_index", lambda video: 1)
    monkeypatch.setattr(generate, "extract_wav", lambda video, idx, wav: True)
    monkeypatch.setattr(generate, "media_duration", lambda path: 1.0)
    monkeypatch.setenv("SKIP_IF_SRT", "0")
    monkeypatch.setenv("AUDIOCPP_MODEL", str(tmp_path / "m.gguf"))
    monkeypatch.setattr(generate, "WMODEL", _FakeModel([]))
    assert generate.process(str(v)) == "failed"
    out = capsys.readouterr().out
    assert "confidence: backend=audiocpp source=none missing=avg_logprob,no_speech_prob,prob" in out
    assert "no cues produced" in out
    assert not (tmp_path / "ep.eng.dubtitles.srt").exists()
    assert not (tmp_path / "ep.dubtitles.conf.json").exists()


def test_has_word_timestamps_rejects_timed_empty_text_words():
    empty = asr_result.ASRResult(
        segments=[
            asr_result.ASRSegment(
                start=0.0,
                end=1.0,
                text="",
                words=[asr_result.ASRWord(word="   ", start=0.0, end=1.0)],
            )
        ],
        confidence_source="none",
    )
    assert asr_result.has_word_timestamps(empty) is False

    real = asr_result.ASRResult(
        segments=[
            asr_result.ASRSegment(
                start=0.0,
                end=1.0,
                text="hi",
                words=[asr_result.ASRWord(word="hi", start=0.0, end=1.0)],
            )
        ],
        confidence_source="none",
    )
    assert asr_result.has_word_timestamps(real) is True


def test_reflow_card_confidence_propagates_unknowns_as_none():
    words = [
        {"text": " a", "start": 0.0, "end": 0.4, "prob": None, "seg": 0},
        {"text": " b.", "start": 0.5, "end": 1.0, "prob": 0.9, "seg": 0},
    ]
    segs = [{"start": 0.0, "end": 1.0, "no_speech_prob": None}]
    avg, nsp = reflow.card_confidence(words, segs)
    assert avg is None and nsp is None

    cards = reflow.reflow(words, segs, audio_duration=1.2)
    assert cards and cards[0]["avg_logprob"] is None
    assert cards[0]["no_speech_prob"] is None

    # Known words and a known segment keep the old numbers.
    known_words = [{"text": " a", "start": 0.0, "end": 0.4, "prob": 0.9, "seg": 0}]
    known_segs = [{"start": 0.0, "end": 1.0, "no_speech_prob": 0.2}]
    a, n = reflow.card_confidence(known_words, known_segs)
    assert a == pytest.approx(math.log(0.9)) and n == 0.2


def test_hallucination_and_repair_treat_unknown_confidence_as_unknown():
    rec = qc.Recorder()
    assert hallucination.flag_reason({"avg_logprob": None}, rec=rec) is None
    assert rec.counters.get("rule_low_conf_evaluated", 0) == 0
    assert rec.counters.get("rule_low_conf_unknown", 0) == 1
    assert hallucination.flag_reason({"avg_logprob": -0.9}) == "low_conf"

    g = glossary.load_dict({"names": ["Luffy"], "hard_fixes": {}})
    # Unknown nsp does not drop the speech gate; unknown avg does not make it low-conf,
    # but name-suspect still makes it a target.
    assert repair.is_target({"avg_logprob": -0.9, "no_speech_prob": None, "text": "plain line"}, g)
    assert repair.is_target({"avg_logprob": None, "no_speech_prob": None, "text": "I saw Lufy"}, g)
    assert not repair.is_target({"avg_logprob": None, "no_speech_prob": None, "text": "plain line"}, g)
    assert not repair.is_target({"avg_logprob": -0.05, "no_speech_prob": 0.9, "text": "plain line"}, g)
    assert not repair.has_low_prob_word({"word_probs": [None, 0.9]})
    assert repair.has_low_prob_word({"word_probs": [None, 0.1]})


def test_generate_audiocpp_without_confidence_logs_once_counts_unknown_and_writes_null(monkeypatch, tmp_path, capsys):
    v = tmp_path / "ep.mkv"
    v.write_bytes(b"x" * 1000)
    monkeypatch.setenv("ASR_BACKEND", "audiocpp")
    monkeypatch.setattr(generate, "eng_audio_index", lambda video: 1)
    monkeypatch.setattr(generate, "extract_wav", lambda video, idx, wav: True)
    monkeypatch.setattr(generate, "media_duration", lambda path: 2.0)
    monkeypatch.setenv("SKIP_IF_SRT", "0")
    monkeypatch.setenv("AUDIOCPP_MODEL", str(tmp_path / "m.gguf"))
    monkeypatch.setenv("AUDIOCPP_FAMILY", "cohere_asr2")

    segs = asr_audiocpp.parse_audiocpp_words(
        [
            {"start_sample": 0, "end_sample": 16000, "word": " north"},
            {"start_sample": 16000, "end_sample": 32000, "word": " gate.", "confidence": 0},
        ]
    )
    monkeypatch.setattr(generate, "WMODEL", _FakeModel(segs))

    assert generate.process(str(v)) == "ok"
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if "confidence:" in ln]
    assert len(lines) == 1
    assert "backend=audiocpp" in lines[0]
    assert "source=none" in lines[0]
    assert "missing=avg_logprob,no_speech_prob,prob" in lines[0]

    conf = json.loads((tmp_path / "ep.dubtitles.conf.json").read_text())
    assert conf[0]["avg_logprob"] is None and conf[0]["no_speech_prob"] is None
    assert conf[0].get("flag") is None
    assert conf[0]["word_probs"] == [None, None]

    summary_line = [ln for ln in out.splitlines() if " cards=" in ln][0]
    assert "low-conf=0 " in summary_line
    assert "unknown-conf=1 " in summary_line
    assert "meanlp=n/a" in summary_line
    assert generate._LAST_STATS["unknown_conf"] == 1

    words_doc = json.loads((tmp_path / "ep.dubtitles.words.json").read_text())
    assert words_doc["confidence_source"] == "none"
    assert words_doc["confidence_missing_fields"] == ["avg_logprob", "no_speech_prob", "prob"]
    assert words_doc["backend"] == "audiocpp"
    assert words_doc["segments"][0]["no_speech_prob"] is None
    assert words_doc["words"][0]["prob"] is None

    qc_doc = json.loads((tmp_path / "ep.dubtitles.qc.json").read_text())
    assert qc_doc["counters"]["unknown_conf"] == 1


def test_generate_audiocpp_per_word_confidence_is_partial(monkeypatch, tmp_path, capsys):
    v = tmp_path / "ep.mkv"
    v.write_bytes(b"x" * 1000)
    monkeypatch.setenv("ASR_BACKEND", "audiocpp")
    monkeypatch.setattr(generate, "eng_audio_index", lambda video: 1)
    monkeypatch.setattr(generate, "extract_wav", lambda video, idx, wav: True)
    monkeypatch.setattr(generate, "media_duration", lambda path: 1.0)
    monkeypatch.setenv("SKIP_IF_SRT", "0")
    monkeypatch.setenv("AUDIOCPP_MODEL", str(tmp_path / "m.gguf"))

    segs = asr_audiocpp.parse_audiocpp_words([{"start_sample": 0, "end_sample": 16000, "word": " hello.", "confidence": 0.85}])
    monkeypatch.setattr(generate, "WMODEL", _FakeModel(segs))
    assert generate.process(str(v)) == "ok"
    out = capsys.readouterr().out
    conf_line = [ln for ln in out.splitlines() if "confidence:" in ln][0]
    assert "source=partial" in conf_line
    assert "missing=avg_logprob,no_speech_prob" in conf_line
    conf = json.loads((tmp_path / "ep.dubtitles.conf.json").read_text())
    assert conf[0]["no_speech_prob"] is None
    assert conf[0]["avg_logprob"] == pytest.approx(round(math.log(0.85), 3))
    assert conf[0]["word_probs"] == [0.85]
    assert "unknown-conf=1 " in [ln for ln in out.splitlines() if " cards=" in ln][0]


GOLDEN_CONF_JSON = (
    '[{"start": 0.0, "end": 1.7, "source_start": 0.0, "source_end": 1.7, "avg_logprob": -0.176, '
    '"no_speech_prob": 0.12, "text": "north gate opens.", "word_probs": [0.93, 0.88, 0.72]}, '
    '{"start": 2.0, "end": 3.4, "source_start": 2.0, "source_end": 3.4, "avg_logprob": -1.753, '
    '"no_speech_prob": 0.08, "text": "hold still.", "flag": "low_conf", "word_probs": [0.2, 0.15]}]'
)
GOLDEN_CARDS_JSON = (
    '[{"source_start": 0.0, "source_end": 1.7, "start": 0.0, "end": 1.7, "text": "north gate opens.", '
    '"avg_logprob": -0.1763027104389188, "no_speech_prob": 0.12, "orphan": false, '
    '"word_probs": [0.93, 0.88, 0.72], "flag": null}, {"source_start": 2.0, "source_end": 3.4, '
    '"start": 2.0, "end": 3.4, "text": "hold still.", "avg_logprob": -1.753278948659991, '
    '"no_speech_prob": 0.08, "orphan": false, "word_probs": [0.2, 0.15], "flag": "low_conf"}]'
)


def _assert_struct_close(actual, expected):
    if isinstance(expected, dict):
        assert isinstance(actual, dict)
        assert actual.keys() == expected.keys()
        for key in expected:
            _assert_struct_close(actual[key], expected[key])
    elif isinstance(expected, list):
        assert isinstance(actual, list)
        assert len(actual) == len(expected)
        for got, want in zip(actual, expected, strict=True):
            _assert_struct_close(got, want)
    elif isinstance(expected, float):
        assert isinstance(actual, (int, float)) and not isinstance(actual, bool)
        # libm math.log() can differ by an ULP between platforms/runners.
        assert math.isclose(actual, expected, rel_tol=1e-12, abs_tol=0.0)
    else:
        assert actual == expected


def test_whisper_golden_cards_conf_targets_and_flags_are_byte_identical(monkeypatch, tmp_path, capsys):
    v = tmp_path / "ep.mkv"
    v.write_bytes(b"x" * 1000)
    monkeypatch.delenv("ASR_BACKEND", raising=False)
    monkeypatch.setattr(generate, "eng_audio_index", lambda video: 1)
    monkeypatch.setattr(generate, "extract_wav", lambda video, idx, wav: True)
    monkeypatch.setattr(generate, "media_duration", lambda path: 4.0)
    monkeypatch.setenv("SKIP_IF_SRT", "0")
    monkeypatch.setattr(generate, "WMODEL", _FakeModel(_whisper_fixture()))

    assert generate.process(str(v)) == "ok"
    out = capsys.readouterr().out
    assert "confidence:" not in out
    summary_line = [ln for ln in out.splitlines() if " cards=" in ln][0]
    assert "low-conf=1 " in summary_line
    assert "unknown-conf=0 " in summary_line

    conf_path = tmp_path / "ep.dubtitles.conf.json"
    assert conf_path.read_text() == GOLDEN_CONF_JSON
    conf = json.loads(GOLDEN_CONF_JSON)

    result = asr_result.from_faster_whisper(_whisper_fixture())
    words, segments = generate._segs_to_words(result)
    cards = reflow.reflow(words, segments, audio_duration=4.0)
    for c in cards:
        c["word_probs"] = generate._card_word_probs(c, words)
        c["flag"] = hallucination.flag_reason(c)
    _assert_struct_close(cards, json.loads(GOLDEN_CARDS_JSON))

    g = glossary.load("")
    assert [i for i, c in enumerate(conf) if repair.is_target(c, g)] == [1]
    assert [c.get("flag") for c in conf] == [None, "low_conf"]


EDGE_GOLDEN_CONF_JSON = (
    '[{"start": 0.0, "end": 1.0, "source_start": 0.0, "source_end": 1.0, "avg_logprob": 0.0, '
    '"no_speech_prob": 0.1, "text": "plain line.", "word_probs": [1.0, 1.0]}]'
)
EDGE_GOLDEN_CARDS_JSON = (
    '[{"source_start": 0.0, "source_end": 1.0, "start": 0.0, "end": 1.0, "text": "plain line.", '
    '"avg_logprob": 0.0, "no_speech_prob": 0.1, "orphan": false, "word_probs": [1.0, 1.0], "flag": null}]'
)


def test_whisper_golden_zero_and_missing_probability_coerce_like_bb9e7d3(monkeypatch, tmp_path, capsys):
    v = tmp_path / "edge.mkv"
    v.write_bytes(b"x" * 1000)
    monkeypatch.delenv("ASR_BACKEND", raising=False)
    monkeypatch.setattr(generate, "eng_audio_index", lambda video: 1)
    monkeypatch.setattr(generate, "extract_wav", lambda video, idx, wav: True)
    monkeypatch.setattr(generate, "media_duration", lambda path: 1.2)
    monkeypatch.setenv("SKIP_IF_SRT", "0")
    monkeypatch.setattr(generate, "WMODEL", _FakeModel(_edge_whisper_fixture()))

    assert generate.process(str(v)) == "ok"
    out = capsys.readouterr().out
    assert "confidence:" not in out
    assert "unknown-conf=0 " in [ln for ln in out.splitlines() if " cards=" in ln][0]
    conf_path = tmp_path / "edge.dubtitles.conf.json"
    assert conf_path.read_text() == EDGE_GOLDEN_CONF_JSON

    result = asr_result.from_faster_whisper(_edge_whisper_fixture())
    words, segments = generate._segs_to_words(result)
    cards = reflow.reflow(words, segments, audio_duration=1.2)
    for c in cards:
        c["word_probs"] = generate._card_word_probs(c, words)
        c["flag"] = hallucination.flag_reason(c)
    assert json.dumps(cards) == EDGE_GOLDEN_CARDS_JSON
    conf = json.loads(EDGE_GOLDEN_CONF_JSON)
    g = glossary.load("")
    assert [i for i, c in enumerate(conf) if repair.is_target(c, g)] == []
    assert [c.get("flag") for c in conf] == [None]


def test_pre_change_audiocpp_words_cache_is_treated_as_unknown_confidence(monkeypatch, tmp_path, capsys):
    v = tmp_path / "ep.mkv"
    v.write_bytes(b"x" * 1000)
    stem = str(tmp_path / "ep")
    model_path = tmp_path / "old.gguf"
    monkeypatch.setenv("ASR_BACKEND", "audiocpp")
    monkeypatch.setenv("AUDIOCPP_MODEL", str(model_path))
    monkeypatch.setenv("AUDIOCPP_FAMILY", "cohere_asr2")
    monkeypatch.setattr(generate, "MODEL", f"audiocpp:{model_path}")
    old_doc = {
        "schema_version": 2,
        "transcribe_version": common.TRANSCRIBE_VERSION,
        "model": f"audiocpp:{model_path}",
        "initial_prompt": generate.INITIAL_PROMPT,
        "compute_type": generate.COMPUTE,
        "beam_size": int(os.environ.get("WHISPER_BEAM_SIZE", "7")),
        "audio_duration": 1.2,
        "segments": [{"start": 0.0, "end": 1.0, "no_speech_prob": 0.0}],
        "words": [{"text": " hello.", "start": 0.0, "end": 1.0, "prob": 1.0, "seg": 0}],
    }
    with open(stem + common.WORDS_SUFFIX, "w") as f:
        json.dump(old_doc, f)

    assert generate.process_text(str(v)) == "ok"
    out = capsys.readouterr().out
    lines = [ln for ln in out.splitlines() if "confidence:" in ln]
    assert lines == ["  confidence: backend=audiocpp source=none missing=avg_logprob,no_speech_prob,prob"]
    conf = json.loads((tmp_path / "ep.dubtitles.conf.json").read_text())
    assert conf[0]["avg_logprob"] is None and conf[0]["no_speech_prob"] is None
    assert conf[0].get("flag") is None
    assert conf[0]["word_probs"] == [None]
    summary = [ln for ln in out.splitlines() if " cards=" in ln][0]
    assert "low-conf=0 " in summary and "unknown-conf=1 " in summary and "meanlp=n/a" in summary


def test_pre_change_whisper_words_cache_stays_fully_confident_and_unchanged(monkeypatch, tmp_path, capsys):
    v = tmp_path / "ep.mkv"
    v.write_bytes(b"x" * 1000)
    stem = str(tmp_path / "ep")
    monkeypatch.delenv("ASR_BACKEND", raising=False)
    old_doc = {
        "schema_version": 2,
        "transcribe_version": common.TRANSCRIBE_VERSION,
        "model": generate.MODEL,
        "initial_prompt": generate.INITIAL_PROMPT,
        "compute_type": generate.COMPUTE,
        "beam_size": int(os.environ.get("WHISPER_BEAM_SIZE", "7")),
        "audio_duration": 1.2,
        "segments": [{"start": 0.0, "end": 1.0, "no_speech_prob": 0.1}],
        "words": [{"text": " hello.", "start": 0.0, "end": 1.0, "prob": 0.9, "seg": 0}],
    }
    with open(stem + common.WORDS_SUFFIX, "w") as f:
        json.dump(old_doc, f)

    assert generate.process_text(str(v)) == "ok"
    out = capsys.readouterr().out
    assert "confidence:" not in out
    conf = json.loads((tmp_path / "ep.dubtitles.conf.json").read_text())
    assert conf[0]["avg_logprob"] == pytest.approx(round(math.log(0.9), 3))
    assert conf[0]["no_speech_prob"] == 0.1
    assert conf[0]["word_probs"] == [0.9]
    summary = [ln for ln in out.splitlines() if " cards=" in ln][0]
    assert "unknown-conf=0 " in summary


def test_repair_with_unknown_confidence_still_targets_name_suspect_and_records(monkeypatch, tmp_path):
    stem = str(tmp_path / "ep")
    conf_path = stem + ".dubtitles.conf.json"
    srt_path = stem + ".eng.dubtitles.srt"
    with open(srt_path, "w") as f:
        f.write("1\n00:00:00,000 --> 00:00:01,000\nI saw Lufy.\n\n")
    with open(conf_path, "w") as f:
        json.dump([{"start": 0.0, "end": 1.0, "text": "I saw Lufy.", "avg_logprob": None, "no_speech_prob": None}], f)
    g = glossary.load_dict({"names": ["Luffy"], "hard_fixes": {}})
    monkeypatch.setattr(repair, "find_video", lambda s: str(tmp_path / "ep.mkv"))
    monkeypatch.setattr(repair, "glossary_for", lambda video: g)
    monkeypatch.setattr(repair, "dialogue_intervals", lambda video: [])
    monkeypatch.setattr(
        repair,
        "llm",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("no reference -> no LLM call")),
    )
    assert repair.process(conf_path) == "repaired"
    entries = unresolved.items(stem)
    assert entries and entries[-1]["reason"] == "no_reference"
    assert entries[-1]["original_text"] == "I saw Lufy."
    assert "avg_logprob" not in entries[-1]


def test_decoder_identity_names_backend_and_audiocpp_model_and_family(monkeypatch):
    monkeypatch.delenv("ASR_BACKEND", raising=False)
    ident = generate.decoder_identity()
    assert ident["backend"] == "faster-whisper"
    assert "audiocpp_model" not in ident and "audiocpp_family" not in ident

    monkeypatch.setenv("ASR_BACKEND", "audio.cpp")
    monkeypatch.setenv("AUDIOCPP_MODEL", "/models/custom.gguf")
    monkeypatch.setenv("AUDIOCPP_FAMILY", "cohere_asr2")
    ident2 = generate.decoder_identity()
    assert ident2["backend"] == "audiocpp"
    assert ident2["audiocpp_model"] == "/models/custom.gguf"
    assert ident2["audiocpp_family"] == "cohere_asr2"


def test_existing_whisper_words_cache_stays_valid(monkeypatch, tmp_path):
    monkeypatch.delenv("ASR_BACKEND", raising=False)
    stem = str(tmp_path / "ep")
    old_doc = {
        "schema_version": 2,
        "transcribe_version": common.TRANSCRIBE_VERSION,
        "model": generate.MODEL,
        "initial_prompt": generate.INITIAL_PROMPT,
        "compute_type": generate.COMPUTE,
        "beam_size": int(os.environ.get("WHISPER_BEAM_SIZE", "7")),
        "audio_duration": 4.0,
        "segments": [{"start": 0.0, "end": 1.0, "no_speech_prob": 0.1}],
        "words": [{"text": " hello.", "start": 0.0, "end": 1.0, "prob": 0.9, "seg": 0}],
    }
    with open(stem + common.WORDS_SUFFIX, "w") as f:
        json.dump(old_doc, f)

    rec = qc.Recorder()
    doc = common.read_words(stem, rec=rec, expect=generate.decoder_identity())
    assert doc is not None
    assert rec.counters.get("words_config_mismatch", 0) == 0
    assert rec.counters.get("words_reused", 0) == 1
    assert common.TRANSCRIBE_VERSION == 4 and common.TEXT_VERSION == 12
