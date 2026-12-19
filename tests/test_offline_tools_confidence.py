"""Offline tools treat unknown ASR confidence as unknown instead of clean.

Invented data only: no real subtitle or dub text. These tests also pin the output
for input that has real confidence so the Whisper numbers stay byte-identical.
"""

import json
import sys
import types

import punctuation
import tools.timing_compare as tc
from tools import glossary_asr_bakeoff as gab
from tools import model_bakeoff as mb

MODEL_GOLDEN = (
    '{"blocklist_hits": 0, "logprob_median": -1.5, "logprob_p05": -5.5, "maybe_silence_would_fire": 1, '
    '"music_rule_would_fire": 1, "nsp_alive_frac": 0.75, "nsp_max": 1.0, "nsp_median": 0.375, "nsp_min": 0.0, '
    '"nsp_over_0_5": 1, "nsp_over_0_95": 1, "segments": 4}'
)

TIMING_GOLDEN = (
    '{"drift_b": 0.0, "false_in_gap_rate": 0.3333333333333333, '
    '"flag_validation": {"maybe_silence_in_gap": 1, "maybe_silence_on_cue": 0}, "inlier_count": 0, '
    '"kept_in_gap": {"by_flag": {"low_conf": 0, "maybe_silence": 1, "none": 1}, '
    '"by_lp": {"clean_ge_-0.6": 1, "drop_lt_-2": 1, "flag_lt_-0.6_ge_-2": 0}, '
    '"by_nsp": {"clean_le_0.5": 1, "drop_gt_0.95": 1, "flag_gt_0.5_le_0.95": 0}, '
    '"in_gap_silent": 1, "in_gap_speech": 1, "in_gap_vad_error": 0, "total": 2}, "look_for_drift": false, '
    '"matched_pairs_count": 1, "offset_a_s": 0.0, "pct_cards_on_cue": 0.3333333333333333, '
    '"pct_cues_covered": 0.5, "reference_track": {"codec": "ass", "cue_count": 4, "density_score": 0.5, '
    '"stream_index": 2}, "residual_iqr_s": null, "residual_median_s": null, "status": "analyzed"}'
)

GAB_WORDS_GOLDEN = (
    '[{"end": 0.4, "prob": 0.9, "seg": 0, "start": 0.0, "text": "alpha"}, '
    '{"end": 0.9, "prob": 0.8, "seg": 0, "start": 0.45, "text": "beta"}, '
    '{"end": 2.0, "prob": 0.7, "seg": 1, "start": 1.5, "text": "gamma"}]'
)
GAB_SEGS_GOLDEN = '[{"end": 1.0, "no_speech_prob": 0.01, "start": 0.0}, {"end": 2.0, "no_speech_prob": 0.02, "start": 1.5}]'


def test_model_bakeoff_unknown_confidence_is_skipped_and_known_output_is_byte_identical():
    texts = ["plain line", "another line", "third line", "fourth line"]
    known = mb.summarise([0.0, 0.25, 0.5, 1.0], [-0.5, -1.0, -2.0, -4.0], texts)
    assert json.dumps(known, sort_keys=True) == MODEL_GOLDEN
    assert "unknown_confidence_segments" not in known

    mixed = mb.summarise([0.0, None, 0.5, 1.0], [-0.5, -1.0, None, -4.0], texts)
    assert mixed["segments"] == 4
    assert mixed["unknown_confidence_segments"] == 2
    assert mixed["music_rule_would_fire"] == 1
    assert mixed["maybe_silence_would_fire"] == 1
    known_only = mb.summarise([0.0, 0.5, 1.0], [-0.5, -1.0, -4.0], ["a", "b", "c"])
    for key in (
        "nsp_min",
        "nsp_median",
        "nsp_max",
        "nsp_alive_frac",
        "nsp_over_0_5",
        "nsp_over_0_95",
        "logprob_median",
        "logprob_p05",
    ):
        assert mixed[key] == known_only[key], key


def test_model_bakeoff_run_model_and_main_show_unknown_segment_count(monkeypatch, tmp_path, capsys):
    class KnownSeg:
        no_speech_prob = 0.1
        avg_logprob = -0.2
        text = "alpha"

    class UnknownSeg:
        text = "beta"

    class FakeModel:
        def __init__(self, *args, **kwargs):
            pass

        def transcribe(self, wav, **kw):
            return iter([KnownSeg(), UnknownSeg()]), None

    fake_fw = types.ModuleType("faster_whisper")
    fake_fw.WhisperModel = FakeModel
    monkeypatch.setitem(sys.modules, "faster_whisper", fake_fw)
    import generate

    monkeypatch.setattr(generate, "eng_audio_index", lambda video: 1)
    monkeypatch.setattr(generate, "extract_wav", lambda video, idx, wav: True)
    monkeypatch.setattr(mb, "vram_used_mib", lambda: 0)
    monkeypatch.setattr(mb.time, "sleep", lambda _seconds: None)

    result = mb.run_model("invented-model", ["invented.mkv"], "int8", "/tmp")
    assert result["verdict"] == "ok"
    assert result["segments"] == 2
    assert result["unknown_confidence_segments"] == 1
    assert result["nsp_min"] == 0.1 and result["logprob_median"] == -0.2

    monkeypatch.setitem(sys.modules, "generate", types.SimpleNamespace(load_glossary=lambda: None))
    entrants = [
        {
            "model": "known",
            "verdict": "ok",
            "mean_minutes_per_episode": 1.0,
            "peak_vram_mib": 100,
            "segments": 4,
            "nsp_alive_frac": 0.75,
            "nsp_max": 1.0,
            "blocklist_hits": 0,
        },
        {
            "model": "unknown",
            "verdict": "ok",
            "mean_minutes_per_episode": 1.0,
            "peak_vram_mib": 100,
            "segments": 4,
            "nsp_alive_frac": 0.75,
            "nsp_max": 1.0,
            "blocklist_hits": 1,
            "unknown_confidence_segments": 2,
        },
    ]
    monkeypatch.setattr(mb, "run_model", lambda *a, **k: entrants.pop(0))
    out_path = tmp_path / "report.json"
    monkeypatch.setattr(sys, "argv", ["model_bakeoff.py", "--models", "known,unknown", "--out", str(out_path), "invented.mkv"])
    assert mb.main() == 0
    out = capsys.readouterr().out
    known_line = next(line for line in out.splitlines() if line.startswith("known"))
    assert known_line == (
        "known                   1.0 min/ep   peak   100 MiB   segs     4   nsp_alive 0.75   nsp_max 1.0   blocklist 0"
    )
    unknown_line = next(line for line in out.splitlines() if line.startswith("unknown"))
    assert "unknown_conf 2" in unknown_line
    report = json.loads(out_path.read_text())
    assert report["entrants"][1]["unknown_confidence_segments"] == 2


def _timing_res(cards):
    return {
        "video": "invented.mkv",
        "status": "analyzed",
        "reference_track": {"stream_index": 2, "codec": "ass", "cue_count": 4, "density_score": 0.5},
        "fit": {
            "offset_a_s": 0.0,
            "drift_b": 0.0,
            "matched_pairs_count": 1,
            "inlier_count": 0,
            "residual_median_s": None,
            "residual_iqr_s": None,
            "look_for_drift": False,
        },
        "cue_count": 4,
        "cues_covered": 2,
        "cards": cards,
    }


KNOWN_TIMING_CARDS = [
    {"classification": "on-cue", "avg_logprob": -0.1, "no_speech_prob": 0.1},
    {
        "classification": "in-gap",
        "avg_logprob": -0.1,
        "no_speech_prob": 0.2,
        "in_gap_vad_verdict": "in_gap_speech",
        "flag": "maybe_silence",
    },
    {"classification": "in-gap", "avg_logprob": -2.5, "no_speech_prob": 0.99, "in_gap_vad_verdict": "in_gap_silent"},
]


def test_timing_compare_unknown_bucket_and_known_report_byte_identical():
    assert tc.bucket_nsp(None) == "unknown"
    assert tc.bucket_lp(None) == "unknown"

    known = tc.build_episode_report(_timing_res(KNOWN_TIMING_CARDS))
    assert json.dumps(known, sort_keys=True) == TIMING_GOLDEN
    assert "unknown" not in known["kept_in_gap"]["by_nsp"]
    assert "unknown" not in known["kept_in_gap"]["by_lp"]

    cards = KNOWN_TIMING_CARDS + [
        {
            "classification": "in-gap",
            "no_speech_prob": None,
            "avg_logprob": None,
            "in_gap_vad_verdict": "in_gap_vad_error",
        },
        {"classification": "in-gap", "avg_logprob": -0.1, "in_gap_vad_verdict": "in_gap_speech"},
        {"classification": "in-gap", "no_speech_prob": 0.2, "in_gap_vad_verdict": "in_gap_speech"},
        {"classification": "in-gap", "in_gap_vad_verdict": "in_gap_silent"},
    ]
    report = tc.build_episode_report(_timing_res(cards))
    nsp = dict.fromkeys(tc.nsp_bucket_labels(), 0)
    nsp.update({"clean_le_0.5": 2, "drop_gt_0.95": 1, "unknown": 3})
    lp = dict.fromkeys(tc.lp_bucket_labels(), 0)
    lp.update({"clean_ge_-0.6": 2, "drop_lt_-2": 1, "unknown": 3})
    assert report["kept_in_gap"]["by_nsp"] == nsp
    assert report["kept_in_gap"]["by_lp"] == lp
    full = tc.build_report({"Show": [_timing_res(cards)]}, {"tolerance_s": 0.3})
    episode = full["shows"]["Show"]["episodes"]["invented.mkv"]
    assert episode["kept_in_gap"]["by_nsp"]["unknown"] == 3
    assert episode["kept_in_gap"]["by_lp"]["unknown"] == 3


class _Word:
    def __init__(self, word, start, end, probability):
        self.word, self.start, self.end, self.probability = word, start, end, probability


class _NoProbWord:
    def __init__(self, word, start, end):
        self.word, self.start, self.end = word, start, end


class _Seg:
    def __init__(self, start, end, text, no_speech_prob, avg_logprob, words):
        self.start, self.end, self.text = start, end, text
        self.no_speech_prob, self.avg_logprob = no_speech_prob, avg_logprob
        self.words = words


class _NoConfSeg:
    def __init__(self, start, end, text, words):
        self.start, self.end, self.text = start, end, text
        self.words = words


def _confident_segments():
    return [
        _Seg(
            0.0,
            1.0,
            "alpha beta",
            0.01,
            -0.2,
            [_Word("alpha", 0.0, 0.4, 0.9), _Word("beta", 0.45, 0.9, 0.8)],
        ),
        _Seg(1.5, 2.0, "gamma", 0.02, -0.3, [_Word("gamma", 1.5, 2.0, 0.7)]),
    ]


def _decode_doc(monkeypatch, segs):
    class FakeWm:
        def transcribe(self, wav, **kw):
            return iter(segs), None

    prod = types.SimpleNamespace(
        eng_audio_index=lambda video: 1,
        extract_wav=lambda video, idx, wav: True,
        media_duration=lambda wav: 4.0,
        audio_start_time=lambda video, idx: 0.0,
        _apply_audio_start_offset=lambda words, segments, duration, offset: duration,
    )
    monkeypatch.setattr(punctuation, "restore", lambda *a, **k: None)
    row = {"id": "/invented/Show/ep.mkv", "key": "invented", "full_prompt": "invented prompt"}
    ident = {
        "model": "invented-model",
        "compute_type": "int8",
        "beam_size": 7,
        "punctuation_restore": False,
        "punctuation_problem": "",
    }
    return gab.transcribe_episode(FakeWm(), prod, row, "full", 1, ident)


def test_glossary_asr_bakeoff_decoded_words_preserve_unknown_and_zero_confidence(monkeypatch):
    segs = [
        _NoConfSeg(
            0.0,
            1.0,
            "alpha beta",
            [_Word("alpha", 0.0, 0.4, 0.0), _NoProbWord("beta", 0.45, 0.9)],
        ),
        _NoConfSeg(1.2, 1.8, "gamma", []),
    ]
    words, segments = gab._decoded_words(segs)
    assert [w["text"] for w in words] == ["alpha", "beta", "gamma"]
    assert [w["prob"] for w in words] == [0.0, None, None]
    assert [s["no_speech_prob"] for s in segments] == [None, None]

    doc = _decode_doc(
        monkeypatch,
        [
            _NoConfSeg(
                0.0,
                1.0,
                "alpha beta",
                [_Word("alpha", 0.0, 0.4, 0.0), _NoProbWord("beta", 0.45, 0.9)],
            ),
            _NoConfSeg(1.2, 1.8, "gamma", []),
        ],
    )
    assert doc["confidence_source"] == "partial"
    assert [w["prob"] for w in doc["words"]] == [0.0, None, None]

    none_doc = _decode_doc(monkeypatch, [_NoConfSeg(0.0, 1.0, "alpha", [_NoProbWord("alpha", 0.0, 1.0)])])
    assert none_doc["confidence_source"] == "none"
    assert [w["prob"] for w in none_doc["words"]] == [None]


def test_glossary_asr_bakeoff_whisper_words_byte_identical_and_confidence_recorded(monkeypatch):
    words, segments = gab._decoded_words(_confident_segments())
    assert json.dumps(words, sort_keys=True) == GAB_WORDS_GOLDEN
    assert json.dumps(segments, sort_keys=True) == GAB_SEGS_GOLDEN

    doc = _decode_doc(monkeypatch, _confident_segments())
    assert doc["confidence_source"] == "whisper"
    assert json.dumps(doc["words"], sort_keys=True) == GAB_WORDS_GOLDEN
    assert json.dumps(doc["segments"], sort_keys=True) == GAB_SEGS_GOLDEN
