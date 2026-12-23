"""Unit tests for tools/asr_bakeoff.py -- the GPU-free, pure shaping half only.

The transcribers (run_whisper / run_nemo) need a CUDA stack and are exercised by
running the tool itself on one real episode; these tests pin the parts every verdict
is built from: WER math, the whisper/nemo router, the judge summary, and the
defensive NeMo transcript parser whose return shapes move between nemo versions.
"""

import http.client
import struct
import wave
from urllib.error import URLError

import pytest

from tools import asr_bakeoff as ab

# ------------------------------------------------------------------ WER arithmetic


def test_wer_zero_when_transcripts_match():
    assert ab.wer("the quick brown fox", "the quick brown fox") == 0.0


def test_wer_one_substitution_in_four_words():
    # 1 sub / 4 ref words = 0.25
    assert ab.wer("the quick brown fox", "the quick brown dog") == 0.25


def test_wer_counts_deletions_and_insertions():
    # deletion: "jumps" dropped -> 1/3
    assert ab.wer("the fox jumps", "the fox") == pytest.approx(1 / 3)
    # insertion: an extra word -> 1/2
    assert ab.wer("the fox", "the big fox") == 0.5


def test_wer_strips_punctuation_and_case_like_leaderboards():
    # Punctuation/case are stripped on BOTH sides, so formatting differences never
    # inflate the score -- same normalisation published WER numbers apply.
    assert ab.wer("The, QUICK Brown Fox!", "the quick brown fox") == 0.0


def test_wer_none_when_reference_is_empty():
    # An empty reference makes WER undefined, not infinite; None so callers can skip.
    assert ab.wer("", "anything") is None
    assert ab.wer("   ", "anything") is None


def test_wer_strips_speaker_and_sound_cue_tags_from_hypothesis():
    # Tags api entrants emit must not count as insertions: a tagged hypothesis
    # scores the same as the bare words.
    assert ab.wer("hello there", "<|speaker:1|> hello [swoosh sound] there (laughs)") == 0.0


def test_wer_leaves_untagged_hypothesis_unchanged():
    assert ab.normalise_words("hello there") == ["hello", "there"]
    assert ab.wer("hello there", "hello there") == 0.0


def test_wer_unbalanced_brackets_do_not_eat_the_rest_of_the_line():
    # An unbalanced opener has no closing span, so it must not swallow the words after it.
    assert ab.normalise_words("hello [swoosh there") == ["hello", "swoosh", "there"]
    assert ab.normalise_words("hello (laughs there") == ["hello", "laughs", "there"]
    assert ab.normalise_words("hello <|speaker:1 there") == ["hello", "speaker", "1", "there"]
    # A balanced span is still stripped when an unbalanced opener follows it.
    assert ab.normalise_words("hello [swoosh sound] there [oops") == ["hello", "there", "oops"]


def test_shape_report_records_that_scoring_strips_tags():
    report = ab.shape_report([], {})
    assert report["scoring_strips_tags"] is True


def test_edit_distance_hand_checked():
    assert ab.edit_distance(["a", "b", "c"], ["a", "x", "c"]) == 1
    assert ab.edit_distance([], ["a", "b"]) == 2
    assert ab.edit_distance(["a", "b"], []) == 2


# ---------------------------------------------------- load_srt_reference (real ground truth)

_SDH_SRT = """\
1
00:00:01,000 --> 00:00:03,000
[dramatic music plays]

2
00:00:04,000 --> 00:00:06,000
[narrator] A long time ago…

3
00:00:07,000 --> 00:00:09,000
<i>Wait a minute.</i>
"""


def test_load_srt_reference_drops_pure_sound_cues(tmp_path):
    srt = tmp_path / "sdh.srt"
    srt.write_text(_SDH_SRT)
    text = ab.load_srt_reference(str(srt))
    # cue 1 is pure sound effect and must vanish entirely, not become empty words
    assert "music" not in text.lower() and "dramatic" not in text.lower()


def test_load_srt_reference_strips_speaker_tag_keeps_dialogue(tmp_path):
    srt = tmp_path / "sdh.srt"
    srt.write_text(_SDH_SRT)
    text = ab.load_srt_reference(str(srt))
    assert "narrator" not in text.lower()
    assert "A long time ago" in text


def test_load_srt_reference_strips_italics_markup(tmp_path):
    srt = tmp_path / "sdh.srt"
    srt.write_text(_SDH_SRT)
    text = ab.load_srt_reference(str(srt))
    assert "<i>" not in text and "Wait a minute." in text


# --------------------------------------------------------- score_against_references


def test_score_against_references_matches_by_episode_basename():
    entries = [{"episodes": [{"episode": "ep1.mkv", "text": "the quick brown fox"}]}]
    ab.score_against_references(entries, {"ep1.mkv": "the quick brown fox"})
    assert entries[0]["episodes"][0]["wer_vs_ref"] == 0.0


def test_score_against_references_skips_episodes_without_a_reference():
    entries = [{"episodes": [{"episode": "unrelated.mkv", "text": "hello"}]}]
    ab.score_against_references(entries, {"ep1.mkv": "the quick brown fox"})
    assert "wer_vs_ref" not in entries[0]["episodes"][0]


def test_score_against_references_skips_episodes_with_no_text():
    # An errored episode (no dub track, extraction failure) never got a "text" key.
    entries = [{"episodes": [{"episode": "ep1.mkv", "error": "no-eng-dub-or-extract-failed"}]}]
    ab.score_against_references(entries, {"ep1.mkv": "the quick brown fox"})
    assert "wer_vs_ref" not in entries[0]["episodes"][0]


# ---------------------------------------------------------------------- router


def test_router_sends_whisper_family_to_faster_whisper():
    assert ab.is_whisper_name("large-v3-turbo")
    assert ab.is_whisper_name("deepdml/faster-distil-whisper-large-v3")


def test_router_sends_nvidia_nemo_ids_to_nemo():
    assert not ab.is_whisper_name("nvidia/parakeet-tdt-0.6b-v3")
    assert not ab.is_whisper_name("nvidia/canary-1b-v2")
    assert not ab.is_whisper_name("nvidia/canary-qwen-2.5b")


def test_router_sends_qwen_org_prefix_to_qwen():
    assert ab.is_qwen_name("Qwen/Qwen3-ASR-1.7B")
    assert ab.is_qwen_name("Qwen/Qwen3-ASR-0.6B")
    assert ab.is_qwen_name("qwen/qwen3-asr-1.7b")  # case-insensitive


def test_router_does_not_misroute_nemo_canary_qwen_to_qwen_backend():
    # nvidia/canary-qwen-2.5b uses a Qwen LLM as its DECODER but is a NeMo model --
    # a substring match on "qwen" would wrongly send it to the qwen_asr package.
    assert not ab.is_qwen_name("nvidia/canary-qwen-2.5b")
    assert not ab.is_whisper_name("nvidia/canary-qwen-2.5b")


@pytest.mark.parametrize(
    "name, backend",
    [
        ("CohereLabs/cohere-transcribe-2.0", "run_cohere"),
        ("coherelabs/cohere-transcribe-2.0-nano", "run_cohere"),  # case-insensitive org prefix
        ("nvidia/parakeet-tdt-0.6b-v3", "run_nemo"),
        ("nvidia/canary-qwen-2.5b", "run_nemo"),
        ("Qwen/Qwen3-ASR-1.7B", "run_qwen"),
        ("large-v3-turbo", "run_whisper"),
    ],
)
def test_run_entrant_dispatches_each_family_to_its_runner(monkeypatch, name, backend):
    calls = []
    for fn in ("run_whisper", "run_nemo", "run_qwen", "run_cohere"):

        def rec(model, *a, _fn=fn, **k):
            calls.append(_fn)
            r = ab.NemoRun(model)
            r.error = "stub"
            return r

        monkeypatch.setattr(ab, fn, rec, raising=False)
    ab.run_entrant(name, ["e1.mkv"], "int8", "/models", "cuda")
    assert calls == [backend]


def test_cohere_name_router_ignores_cohere_in_a_non_cohere_org():
    # Org prefix, not substring: a third-party repack named "...cohere..." under another
    # org may need another backend, the same reasoning as is_qwen_name.
    assert ab.is_cohere_name("CohereLabs/cohere-transcribe-2.0")
    assert not ab.is_cohere_name("prithivMLmods/cohere-transcribe-2.0-GGUF")
    assert not ab.is_cohere_name("nvidia/canary-1b-v2")


# ------------------------------------------------------------------ judge summary


def test_summarise_counts_blocklist_hits():
    hit = "thanks for watching"
    assert ab.hallucination.BLOCKLIST.search(hit), "blocklist fixture no longer matches -- pick another known phrase"
    miss = "a perfectly ordinary line of dialogue that matches nothing"
    s = ab.summarise([], [], [hit, miss, miss])
    assert s["blocklist_hits"] == 1
    assert s["segments"] == 3


def test_summarise_nsp_alive_frac_uses_the_collapse_floor():
    # Two segments above the 1e-6 floor, two collapsed below it -> 0.5 alive.
    nsps = [1e-10, 1e-10, 0.5, 0.99]
    s = ab.summarise(nsps, [], ["a", "b", "c", "d"])
    assert s["nsp_alive_frac"] == 0.5
    assert s["nsp_max"] == 0.99
    assert s["nsp_min"] == 1e-10


def test_summarise_music_rule_needs_both_signals_in_the_same_segment():
    # The music rule is a CONJUNCTION: nsp > 0.95 AND logprob < -2.0 on the SAME
    # segment. High nsp with a fine logprob must not fire it.
    s = ab.summarise([0.99, 0.1], [-1.0, -3.0], ["a", "b"])
    assert s["music_rule_would_fire"] == 0
    s = ab.summarise([0.99, 0.1], [-3.0, -1.0], ["a", "b"])
    assert s["music_rule_would_fire"] == 1


def test_summarise_handles_empty_lists_without_raising():
    s = ab.summarise([], [], [])
    assert s["segments"] == 0 and s["blocklist_hits"] == 0 and s["nsp_median"] is None


# ------------------------------------------------- cross-model agreement (cross_wer)


def test_cross_wer_joins_over_the_whole_episode_set():
    a = ["the quick brown fox", "jumps over the dog"]
    b = ["the quick brown fox", "jumps over the dog"]
    assert ab.cross_wer(a, b) == 0.0


def test_cross_wer_is_none_when_either_side_is_empty():
    # A failed episode must not silently score as a 100% disagreement.
    assert ab.cross_wer([], ["something"]) is None
    assert ab.cross_wer(["something"], []) is None


# ---------------------------------------------------------------- pairwise_agreement


def _entry(model, episodes, texts):
    return {"model": model, "verdict": "ok", "episodes": episodes, "texts": texts}


def test_pairwise_agreement_covers_every_pair_of_ok_entrants():
    eps = [{"episode": "e1.mkv"}]
    entries = [
        _entry("a", eps, ["hello world"]),
        _entry("b", eps, ["hello world"]),
        _entry("c", eps, ["goodbye world"]),
    ]
    agreement = ab.pairwise_agreement(entries)
    assert set(agreement) == {"a|b", "a|c", "b|c"}
    assert agreement["a|b"] == 0.0
    assert agreement["a|c"] == pytest.approx(0.5)


def test_pairwise_agreement_skips_entrants_that_did_not_load():
    eps = [{"episode": "e1.mkv"}]
    entries = [
        _entry("a", eps, ["hello world"]),
        {"model": "b", "verdict": "did not load", "error": "OOM"},
    ]
    assert ab.pairwise_agreement(entries) == {}


def _entry_with_text(model, by_episode):
    """An entrant with per-episode text, as every runner writes it; ``texts`` in the order given."""
    return {
        "model": model,
        "verdict": "ok",
        "episodes": [{"episode": n, "text": t} for n, t in by_episode],
        "texts": [t for _, t in by_episode],
    }


def test_agreement_joins_per_episode_by_name_not_in_run_order():
    # the same transcripts, the episodes in a different order (two reports from two command lines): agreement must be 0.0
    a = _entry_with_text("a", [("e1.mkv", "the quick brown fox"), ("e2.mkv", "jumps over the lazy dog")])
    b = _entry_with_text("b", [("e2.mkv", "jumps over the lazy dog"), ("e1.mkv", "the quick brown fox")])
    assert ab.pairwise_agreement([a, b]) == {"a|b": 0.0}


def test_agreement_across_swapped_order_still_sees_a_real_difference():
    a = _entry_with_text("a", [("e1.mkv", "the quick brown fox"), ("e2.mkv", "jumps over the lazy dog")])
    b = _entry_with_text("b", [("e2.mkv", "jumps over the lazy cat"), ("e1.mkv", "the quick brown fox")])
    assert ab.pairwise_agreement([a, b])["a|b"] == pytest.approx(1 / 9)  # one word in nine


def test_merge_reports_agreement_ignores_the_episode_order_of_each_report():
    a = _entry_with_text("a", [("e1.mkv", "one two three"), ("e2.mkv", "four five six")])
    b = _entry_with_text("b", [("e2.mkv", "four five six"), ("e1.mkv", "one two three")])
    merged = ab.merge_reports([{"entrants": [a]}, {"entrants": [b]}])
    assert merged["agreement_wer"] == {"a|b": 0.0}


def test_agreement_without_per_episode_text_needs_the_same_episode_order():
    # older or hand-made reports carry only run-order texts: pairing them across different orders would be a guess
    same = [{"episode": "e1.mkv"}, {"episode": "e2.mkv"}]
    swapped = [{"episode": "e2.mkv"}, {"episode": "e1.mkv"}]
    assert ab.pairwise_agreement([_entry("a", same, ["x y", "z"]), _entry("b", swapped, ["z", "x y"])]) == {"a|b": None}
    assert ab.pairwise_agreement([_entry("a", same, ["x y", "z"]), _entry("b", same, ["x y", "z"])]) == {"a|b": 0.0}


def test_pairwise_agreement_is_none_when_episode_sets_differ():
    # One entrant errored on an episode the other completed -- not a fair comparison.
    entries = [
        _entry("a", [{"episode": "e1.mkv"}, {"episode": "e2.mkv"}], ["x", "y"]),
        _entry("b", [{"episode": "e1.mkv"}, {"episode": "e2.mkv", "error": "boom"}], ["x"]),
    ]
    assert ab.pairwise_agreement(entries) == {"a|b": None}


# ---------------------------------------------------------------------- QwenRun shape


def test_qwen_run_is_a_nemo_run_shape_with_its_own_family_label():
    # QwenRun subclasses NemoRun for the identical result shape (no per-segment
    # nsp/logprob, word-level timestamps) -- only the family label should differ.
    run = ab.QwenRun("Qwen/Qwen3-ASR-1.7B")
    assert isinstance(run, ab.NemoRun)
    assert run.family == "qwen3-asr"
    assert run.words == [] and run.segments == [] and run.episodes == []


# --------------------------------------------------------- print_verdict precision caveat


def _verdict_entry(model, episodes=None):
    eps = episodes if episodes is not None else [{"episode": "e1.mkv", "wall_s": 1.0}]
    return {
        "model": model,
        "verdict": "ok",
        "episodes": eps,
        "has_word_timestamps": True,
        "load_s": 1.0,
        "peak_vram_mib": 100,
        "segments": 1,
        "word_count": 1,
        "blocklist_hits": 0,
    }


def test_print_verdict_flags_int8_fp16_precision_mismatch(capsys):
    report = ab.shape_report([_verdict_entry("large-v3-turbo (int8)"), _verdict_entry("nvidia/parakeet-tdt-0.6b-v3 (fp16)")], {})
    ab.print_verdict(report)
    assert "CAVEAT" in capsys.readouterr().out


def test_print_verdict_silent_when_precision_matches(capsys):
    report = ab.shape_report([_verdict_entry("large-v3-turbo (int8)"), _verdict_entry("large-v3 (int8)")], {})
    ab.print_verdict(report)
    assert "CAVEAT" not in capsys.readouterr().out


# --------------------------------------------------- NeMo transcript parsing (defensive)


class _Hyp:
    """Stand-in for nemo's Hypothesis: attribute access, .text, optional .timestamp."""

    def __init__(self, text, timestamp=None):
        self.text = text
        self.timestamp = timestamp


def test_parse_transcript_single_hypothesis():
    texts, words = ab.parse_transcript(_Hyp("hello world"))
    assert texts == ["hello world"]
    assert words == []


def test_parse_transcript_list_of_hypotheses():
    texts, _ = ab.parse_transcript([_Hyp("one"), _Hyp("two")])
    assert texts == ["one", "two"]


def test_parse_transcript_unwraps_hypotheses_alignment_tuple():
    # Recent nemo returns (hypotheses, alignment); the alignment half must be dropped,
    # not parsed as a hypothesis.
    texts, _ = ab.parse_transcript(([_Hyp("speech")], {"alignment": "whatever"}))
    assert texts == ["speech"]


def test_parse_transcript_extracts_word_timestamps():
    ts = {"word": [{"word": "hello", "start": 0.0, "end": 0.4}, {"word": "world", "start": 0.5, "end": 0.9}]}
    texts, words = ab.parse_transcript(_Hyp("hello world", timestamp=ts))
    assert texts == ["hello world"]
    assert [w["text"] for w in words] == ["hello", "world"]
    assert words[0]["start"] == 0.0 and words[1]["end"] == 0.9


def test_parse_transcript_sorts_words_by_time():
    ts = {"word": [{"word": "world", "start": 0.5, "end": 0.9}, {"word": "hello", "start": 0.0, "end": 0.4}]}
    _, words = ab.parse_transcript(_Hyp("x", timestamp=ts))
    assert [w["text"] for w in words] == ["hello", "world"]


def test_parse_transcript_token_level_timestamps_also_accepted():
    ts = {"token": [{"token": "he", "start": 0.0, "end": 0.2}]}
    _, words = ab.parse_transcript(_Hyp("he", timestamp=ts))
    assert len(words) == 1


def test_parse_transcript_partial_word_entries_are_dropped():
    # A word entry missing a boundary is unusable for cue generation; drop it rather
    # than fabricate a time.
    ts = {"word": [{"word": "good", "start": 0.0, "end": 0.3}, {"word": "bad", "start": None, "end": 0.5}]}
    _, words = ab.parse_transcript(_Hyp("good bad", timestamp=ts))
    assert [w["text"] for w in words] == ["good"]


def test_parse_transcript_unrecognised_shape_degrades_to_empty():
    # An unknown return shape yields empty results the run records as a finding --
    # never a guess, never an exception.
    texts, words = ab.parse_transcript(42)
    assert texts == [] and words == []
    texts, words = ab.parse_transcript(None)
    assert texts == [] and words == []


# ------------------------------------------------------------- chunk_wav (long-audio)


def _wav_duration_s(path):
    with wave.open(str(path), "rb") as w:
        return w.getnframes() / w.getframerate()


def _write_silence_wav(path, seconds, rate=16000):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x00\x00" * int(rate * seconds))


def test_chunk_wav_splits_into_expected_number_of_pieces(tmp_path):
    src = tmp_path / "src.wav"
    _write_silence_wav(src, seconds=5)
    chunks = ab.chunk_wav(str(src), chunk_s=2, out_dir=str(tmp_path))
    # 5s / 2s chunks -> [0, 2), [2, 4), [4, 5) = 3 pieces, last one short
    assert [round(off) for off, _ in chunks] == [0, 2, 4]
    assert all(_wav_duration_s(p) > 0 for _, p in chunks)


def test_chunk_wav_shorter_than_one_chunk_yields_a_single_piece(tmp_path):
    src = tmp_path / "src.wav"
    _write_silence_wav(src, seconds=1)
    chunks = ab.chunk_wav(str(src), chunk_s=300, out_dir=str(tmp_path))
    assert len(chunks) == 1
    assert chunks[0][0] == 0.0


def test_chunk_offsets_are_added_back_onto_word_timestamps():
    # This is the merge step run_nemo performs after transcribing each chunk --
    # a word at t=1.0 in the second 300s chunk must land at t=301.0 in the episode.
    chunk_words = [{"text": "hi", "start": 1.0, "end": 1.5}]
    offset = 300.0
    merged = [{**w, "start": w["start"] + offset, "end": w["end"] + offset} for w in chunk_words]
    assert merged == [{"text": "hi", "start": 301.0, "end": 301.5}]


# ------------------------------------------------------- pseudo-segmentation for NeMo


def test_segment_from_words_splits_on_large_gaps():
    words = [
        {"text": "a", "start": 0.0, "end": 0.5},
        {"text": "b", "start": 0.6, "end": 1.0},
        # 3s gap -> split
        {"text": "c", "start": 4.0, "end": 4.5},
    ]
    segs = ab.segment_from_words(words, max_gap=2.0)
    assert [s["text"] for s in segs] == ["a b", "c"]
    assert segs[0]["start"] == 0.0 and segs[1]["end"] == 4.5


def test_segment_from_words_keeps_contiguous_speech_together():
    words = [{"text": "a", "start": 0.0, "end": 0.5}, {"text": "b", "start": 0.6, "end": 1.0}]
    segs = ab.segment_from_words(words, max_gap=2.0)
    assert len(segs) == 1 and segs[0]["text"] == "a b"


# ------------------------------------------------------------------ Cohere Transcribe 2

import json  # noqa: E402
import os  # noqa: E402
import subprocess  # noqa: E402
import sys  # noqa: E402
import types  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_cohere_run_is_a_nemo_run_shape_with_its_own_family_label():
    run = ab.CohereRun("CohereLabs/cohere-transcribe-2.0")
    assert isinstance(run, ab.NemoRun)
    assert run.family == "cohere-transcribe"


def test_parse_cohere_words_adds_the_chunk_offset():
    aligned = {"chunks": [{"text": "Kaelin", "timestamp": (0.5, 0.9)}, {"text": "runs", "timestamp": (0.9, 1.2)}]}
    words, unaligned = ab.parse_cohere_words(aligned, 35.0)
    assert words == [{"text": "Kaelin", "start": 35.5, "end": 35.9}, {"text": "runs", "start": 35.9, "end": 36.2}]
    assert unaligned == 0


def test_parse_cohere_words_drops_and_counts_words_without_a_timestamp():
    aligned = {
        "chunks": [{"text": "a", "timestamp": (0.1, 0.2)}, {"text": "b", "timestamp": (None, 0.4)}, {"text": "c"}],
        "unaligned_words": [{"text": "d", "position": 3}],
    }
    words, unaligned = ab.parse_cohere_words(aligned, 0.0)
    assert [w["text"] for w in words] == ["a"]
    assert unaligned == 3  # b and c had no usable timestamp, d was never aligned


def test_parse_cohere_words_empty_chunk_and_list_wrapper():
    # A batch call returns one dict per audio; the harness sends one audio per call.
    assert ab.parse_cohere_words([{"chunks": []}], 10.0) == ([], 0)
    assert ab.parse_cohere_words([], 10.0) == ([], 0)
    assert ab.parse_cohere_words(None, 10.0) == ([], 0)


class _Inputs(dict):
    """A BatchFeature stand-in: key and attribute access, and .to() that returns itself."""

    def __getattr__(self, k):
        return self[k]

    def to(self, *a, **k):
        return self


class _FakeAlignTokenizer:
    def __init__(self, size, blank_id, vocab=None):
        self._size = size
        self._blank = blank_id
        self._vocab = vocab

    def __len__(self):
        return self._size

    def convert_tokens_to_ids(self, token):
        return self._blank

    def get_vocab(self):
        if self._vocab is not None:
            return self._vocab
        return {f"tok{i}": i for i in range(self._size)}


def _fake_cohere_stack(
    monkeypatch,
    chunks,
    fail_load=False,
    align_fail=None,
    align_tok_size=14716,
    align_blank=14964,
    ctc_vocab=14965,
    explicit_tok=(14716, 14964),
    explicit_fails=False,
    align_exc=None,
):
    """Install fake torch/transformers modules. `chunks` is one (text, aligned) per audio chunk."""
    calls = {
        "generate": [],
        "requests": [],
        "empty_cache": 0,
        "loaded_dtype": None,
        "align_texts": [],
        "align_calls": 0,
        "explicit_align_loads": [],
    }
    queue = list(chunks)
    align_fail = set(align_fail or ())

    torch = types.ModuleType("torch")
    torch.float16, torch.float32 = "fp16", "fp32"

    class _Mode:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    torch.inference_mode = lambda: _Mode()
    torch.cuda = types.SimpleNamespace(empty_cache=lambda: calls.__setitem__("empty_cache", calls["empty_cache"] + 1))

    class Processor:
        def __init__(self):
            self.alignment_tokenizer = _FakeAlignTokenizer(align_tok_size, align_blank)

        def apply_transcription_request(self, audio, language=None, transcript_mode=None):
            calls["requests"].append((audio, language, transcript_mode))
            return _Inputs(input_features="f", attention_mask="m", audio_chunk_index=[0])

        def decode(self, seqs, skip_special_tokens=True, audio_chunk_index=None):
            return [seqs]

        def align_word_timestamps(self, texts, logits, mask, language=None, audio_chunk_index=None):
            calls["align_texts"].append(list(texts) if isinstance(texts, (list, tuple)) else texts)
            idx = calls["align_calls"]
            calls["align_calls"] += 1
            if idx in align_fail:
                raise align_exc if align_exc is not None else ValueError("targets values must be less than the CTC dimension")
            return [logits]

    class Model:
        device, dtype = "cuda", "fp16"
        config = types.SimpleNamespace(alignment_head_config=types.SimpleNamespace(vocab_size=ctc_vocab))

        def generate(self, **kw):
            calls["generate"].append({k: v for k, v in kw.items() if k not in ("input_features", "attention_mask")})
            text, aligned = queue.pop(0)
            return types.SimpleNamespace(sequences=text, alignment_logits=aligned)

    def load_model(name, dtype=None, device_map=None):
        if fail_load:
            raise RuntimeError("CUDA out of memory")
        calls["loaded_dtype"] = dtype
        return Model()

    class PreTrainedTokenizerFast:
        @staticmethod
        def from_pretrained(name, subfolder=None, **kw):
            calls["explicit_align_loads"].append((name, subfolder))
            if explicit_fails:
                raise OSError("could not connect to huggingface.co")
            return _FakeAlignTokenizer(*explicit_tok)

    transformers = types.ModuleType("transformers")
    transformers.AutoProcessor = types.SimpleNamespace(from_pretrained=lambda name: Processor())
    transformers.AutoModelForSpeechSeq2Seq = types.SimpleNamespace(from_pretrained=load_model)
    transformers.PreTrainedTokenizerFast = PreTrainedTokenizerFast
    monkeypatch.setitem(sys.modules, "torch", torch)
    monkeypatch.setitem(sys.modules, "transformers", transformers)
    monkeypatch.setattr(ab.time, "sleep", lambda s: None)
    monkeypatch.setattr(ab, "vram_used_mib", lambda: 4321)
    return calls


def _silent_wav(path, seconds):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"\x00\x00" * 16000 * seconds)


class _Pcm(list):
    """What wav_to_float32 hands the processor, without numpy: the samples, tagged as a 1-D float32 array."""

    dtype, ndim = "float32", 1


def _local_audio(monkeypatch, seconds=2):
    """Stub the harness's own audio path below _extract_dub_wav (no ffmpeg, no generate, no numpy).

    CI installs no numpy (.github/workflows/ci.yml: pytest pysubs2 jellyfish), so the decoder is a stdlib stand-in, and
    numpy is blocked outright: an import of it anywhere in run_cohere's path fails here too, not only in CI."""
    monkeypatch.setitem(sys.modules, "numpy", None)
    monkeypatch.setattr(ab, "eng_audio_index", lambda video: 1)

    def extract(video, idx, wav):
        _silent_wav(wav, seconds)
        return True

    def decode(path):
        with wave.open(path, "rb") as w:
            frames = w.readframes(w.getnframes())
        return _Pcm(s / 32768.0 for (s,) in struct.iter_unpack("<h", frames))

    monkeypatch.setattr(ab, "extract_wav", extract)
    monkeypatch.setattr(ab, "wav_to_float32", decode)


def test_run_cohere_merges_chunks_in_order_with_offsets_and_counts_unaligned(monkeypatch):
    _local_audio(monkeypatch, seconds=2)
    calls = _fake_cohere_stack(
        monkeypatch,
        [
            ("Kaelin, the gate opens.", {"chunks": [{"text": "Kaelin,", "timestamp": (0.1, 0.5)}], "unaligned_words": []}),
            ("On the third moon.", {"chunks": [{"text": "On", "timestamp": (0.2, 0.3)}], "unaligned_words": [{"text": "moon."}]}),
        ],
    )
    run = ab.run_cohere("CohereLabs/cohere-transcribe-2.0", ["Show - S01E01.mkv"], "cuda", chunk_s=1.0)
    assert run.ok and run.load_s is not None
    assert [w["text"] for w in run.words] == ["Kaelin,", "On"]
    assert run.words[1]["start"] == pytest.approx(1.2)  # second chunk starts at 1.0 s
    ep = run.episodes[0]
    assert ep["text"] == "Kaelin, the gate opens. On the third moon."
    assert ep["unaligned_words"] == 1 and ep["segments"] == 2 and "error" not in ep
    assert run.peak_vram_mib == 4321
    assert calls["loaded_dtype"] == "fp16"
    assert all(g["return_alignment_logits"] and g["num_beams"] == 1 for g in calls["generate"])
    assert {(lang, mode) for _, lang, mode in calls["requests"]} == {("en", ab.COHERE_TRANSCRIPT_MODE_DEFAULT)}
    # An in-memory 16 kHz float32 array, never a path: a path makes transformers pick a decoder
    # backend (torchcodec or soundfile), which requirements-cohere.txt does not pin.
    sent = [a for a, _, _ in calls["requests"]]
    assert all(getattr(a, "dtype", None) == "float32" and a.ndim == 1 for a in sent)
    assert [len(a) for a in sent] == [16000, 16000]
    assert calls["empty_cache"] >= 3  # per chunk, per episode, and at offload


def test_run_entrant_labels_cohere_fp16_and_carries_the_unaligned_total(monkeypatch):
    _local_audio(monkeypatch, seconds=1)
    _fake_cohere_stack(monkeypatch, [("Hi.", {"chunks": [], "unaligned_words": [{"text": "Hi."}]})])
    entry = ab.run_entrant("CohereLabs/cohere-transcribe-2.0-nano", ["e1.mkv"], "int8", "/models", "cuda", cohere_chunk_s=1.0)
    assert entry["model"] == "CohereLabs/cohere-transcribe-2.0-nano (fp16)"
    assert entry["family"] == "cohere-transcribe"
    assert entry["unaligned_words"] == 1


def test_run_entrant_records_a_failed_cohere_load_as_did_not_load(monkeypatch):
    _fake_cohere_stack(monkeypatch, [], fail_load=True)
    entry = ab.run_entrant("CohereLabs/cohere-transcribe-2.0", ["e1.mkv"], "int8", "/models", "cuda")
    assert entry["verdict"] == "did not load"
    assert "CUDA out of memory" in entry["error"]


def test_cohere_settings_log_when_they_fall_back_to_defaults(capsys):
    assert ab.cohere_chunk_s(None) == 35.0
    assert ab.cohere_transcript_mode(None) == "clean"
    out = capsys.readouterr().out
    assert "--cohere-chunk-s unset" in out and "--cohere-transcript-mode unset" in out
    assert ab.cohere_chunk_s(20.0) == 20.0 and ab.cohere_transcript_mode("verbatim") == "verbatim"
    assert capsys.readouterr().out == ""


def test_cohere_transcript_mode_flag_takes_only_the_models_two_modes():
    with pytest.raises(SystemExit):
        ab.main(["--report-only", "--out", "x.json", "--cohere-transcript-mode", "tidy"])


def test_the_cohere_knobs_read_no_environment_variable():
    # Harness knobs live on the CLI: an env read here would have to join the pipeline's
    # settings registry (tests/test_settings_registry_scan.py), which is for pipeline settings.
    src = open(os.path.join(REPO, "tools", "asr_bakeoff.py")).read()
    assert 'COHERE_CHUNK_S"' not in src and 'COHERE_TRANSCRIPT_MODE"' not in src


def test_importing_the_tool_pulls_in_no_gpu_or_whisper_stack():
    # A fresh interpreter: other test files import generate, so sys.modules here proves nothing.
    code = (
        "import sys; from tools import asr_bakeoff; "
        "bad = {'transformers', 'torch', 'generate', 'faster_whisper', 'nemo', 'qwen_asr'} & set(sys.modules); "
        "assert not bad, bad"
    )
    r = subprocess.run([sys.executable, "-c", code], cwd=REPO, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_a_run_without_whisper_entrants_never_imports_generate(monkeypatch, tmp_path):
    # None in sys.modules makes any `import generate` / `import faster_whisper` raise ImportError.
    monkeypatch.setitem(sys.modules, "generate", None)
    monkeypatch.setitem(sys.modules, "faster_whisper", None)
    _local_audio(monkeypatch, seconds=1)
    _fake_cohere_stack(monkeypatch, [("Hi.", {"chunks": [{"text": "Hi.", "timestamp": (0.0, 0.4)}]})])
    out = tmp_path / "r.json"
    argv = ["e1.mkv", "--models", "CohereLabs/cohere-transcribe-2.0", "--cohere-chunk-s", "1", "--out", str(out)]
    assert ab.main(argv) == 0
    assert json.loads(out.read_text())["entrants"][0]["verdict"] == "ok"


def test_a_whisper_run_still_loads_the_glossary(monkeypatch):
    loaded = []
    fake_generate = types.ModuleType("generate")
    fake_generate.load_glossary = lambda: loaded.append(True)
    monkeypatch.setitem(sys.modules, "generate", fake_generate)

    def stub(name, *a, **k):
        r = ab.WhisperRun(name)
        r.error = "stub"
        return r

    monkeypatch.setattr(ab, "run_whisper", stub)
    assert ab.main(["e1.mkv", "--models", "large-v3-turbo"]) == 0
    assert loaded == [True]


@pytest.mark.parametrize("audio_filter", [None, ""])
def test_local_audio_path_matches_generate_command_for_command(monkeypatch, audio_filter):
    # Drift guard: the harness keeps its own copy of the pipeline's audio path so a
    # non-whisper venv needs no faster-whisper. Same argv as generate, or this fails.
    gen = pytest.importorskip("generate")
    if audio_filter is not None:
        monkeypatch.setattr(gen, "AUDIO_FILTER", audio_filter)
        monkeypatch.setattr(ab, "AUDIO_FILTER", audio_filter)
    seen = []

    def fake_run(cmd, **kw):
        seen.append((list(cmd), kw.get("timeout")))
        if cmd[0] == "ffprobe":
            streams = [{"index": 1, "tags": {"language": "jpn"}}, {"index": 2, "tags": {"language": "eng"}}]
            return types.SimpleNamespace(stdout=json.dumps({"streams": streams}), returncode=0)
        return types.SimpleNamespace(stdout="", returncode=1)

    monkeypatch.setattr(subprocess, "run", fake_run)
    assert gen.eng_audio_index("v.mkv") == ab.eng_audio_index("v.mkv") == 2
    assert gen.extract_wav("v.mkv", 2, "/nonexistent/a.wav") is ab.extract_wav("v.mkv", 2, "/nonexistent/a.wav") is False
    assert seen[0] == seen[1] and seen[2] == seen[3]


def test_local_audio_index_honours_require_eng(monkeypatch):
    def fake_run(cmd, **kw):
        return types.SimpleNamespace(stdout=json.dumps({"streams": [{"index": 1, "tags": {"language": "jpn"}}]}), returncode=0)

    monkeypatch.setattr(subprocess, "run", fake_run)
    monkeypatch.setenv("REQUIRE_ENG", "1")
    assert ab.eng_audio_index("v.mkv") is None
    monkeypatch.setenv("REQUIRE_ENG", "0")
    assert ab.eng_audio_index("v.mkv") == 1


def _saved_report(path, entrants):
    path.write_text(json.dumps({"entrants": entrants, "agreement_wer": {}}))
    return str(path)


def _ok_entrant(model, texts):
    episodes = [{"episode": "e1.mkv", "wall_s": 1.0, "text": " ".join(texts)}]
    return {"model": model, "verdict": "ok", "texts": texts, "episodes": episodes}


def test_report_only_merges_reports_and_computes_agreement_across_them(tmp_path, capsys):
    a = _saved_report(tmp_path / "whisper.json", [_ok_entrant("large-v3 (int8)", ["the gate opens"])])
    b = _saved_report(tmp_path / "cohere.json", [_ok_entrant("CohereLabs/cohere-transcribe-2.0 (fp16)", ["the gate opened"])])
    merged = ab.merge_reports([json.loads(open(a).read()), json.loads(open(b).read())])
    assert [e["model"] for e in merged["entrants"]] == ["large-v3 (int8)", "CohereLabs/cohere-transcribe-2.0 (fp16)"]
    assert merged["agreement_wer"] == {"large-v3 (int8)|CohereLabs/cohere-transcribe-2.0 (fp16)": pytest.approx(1 / 3)}
    assert ab.main(["--report-only", "--out", a, "--out", b]) == 0
    assert "large-v3 (int8) <-> CohereLabs/cohere-transcribe-2.0 (fp16): 33.33%" in capsys.readouterr().out


def test_report_only_refuses_a_model_label_present_in_two_reports(tmp_path):
    a = _saved_report(tmp_path / "a.json", [_ok_entrant("large-v3 (int8)", ["x"])])
    b = _saved_report(tmp_path / "b.json", [_ok_entrant("large-v3 (int8)", ["y"])])
    with pytest.raises(SystemExit):
        ab.main(["--report-only", "--out", a, "--out", b])


def test_a_live_run_takes_exactly_one_out(tmp_path, monkeypatch):
    # The runner is a tripwire: argument checking must stop the run before any model loads.
    monkeypatch.setattr(ab, "run_whisper", lambda *a, **k: pytest.fail("a model load was attempted"))
    monkeypatch.setitem(sys.modules, "generate", types.SimpleNamespace(load_glossary=lambda: None))
    with pytest.raises(SystemExit):
        ab.main(["e1.mkv", "--models", "large-v3-turbo", "--out", str(tmp_path / "a"), "--out", str(tmp_path / "b")])


def test_print_verdict_names_cohere_precision_and_greedy_decoding(capsys):
    cohere = {**_verdict_entry("CohereLabs/cohere-transcribe-2.0 (fp16)"), "family": "cohere-transcribe", "unaligned_words": 7}
    ab.print_verdict(ab.shape_report([_verdict_entry("large-v3 (int8)"), cohere], {}))
    out = capsys.readouterr().out
    assert "CAVEAT" in out and "Cohere" in out
    assert "greedy" in out
    assert "unaligned 7" in out


def test_wav_to_float32_scales_int16_pcm_to_unit_range(tmp_path):
    np = pytest.importorskip("numpy")
    path = tmp_path / "a.wav"
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(np.array([0, 16384, -32768], dtype="<i2").tobytes())
    arr = ab.wav_to_float32(str(path))
    assert arr.dtype == np.float32
    assert arr.tolist() == [0.0, 0.5, -1.0]


# ---------------------------------------------------------------- Qwen3-ASR per-show context (--qwen-context)


def _fake_qwen_stack(monkeypatch):
    """Stub torch and qwen_asr: a model whose transcribe() records every call's kwargs and returns one timed word."""
    calls = {"transcribe": []}

    class Model:
        def transcribe(self, audio, **kw):
            calls["transcribe"].append(kw)
            word = types.SimpleNamespace(text="Luffy", start_time=0.1, end_time=0.4)
            return [types.SimpleNamespace(text="Luffy went", time_stamps=[word])]

    qwen_asr = types.ModuleType("qwen_asr")
    qwen_asr.Qwen3ASRModel = types.SimpleNamespace(from_pretrained=lambda name, **kw: Model())
    torch = types.ModuleType("torch")
    torch.float16 = torch.float32 = "dtype"
    torch.cuda = types.SimpleNamespace(empty_cache=lambda: None)
    monkeypatch.setitem(sys.modules, "torch", torch)
    monkeypatch.setitem(sys.modules, "qwen_asr", qwen_asr)
    monkeypatch.setattr(ab.time, "sleep", lambda s: None)
    monkeypatch.setattr(ab, "vram_used_mib", lambda: 1)
    return calls


def test_qwen_without_context_makes_the_call_it_always_made(monkeypatch):
    """none is today's behaviour: no ``context`` keyword at all, not an empty one."""
    _local_audio(monkeypatch, seconds=2)
    calls = _fake_qwen_stack(monkeypatch)
    run = ab.run_qwen("Qwen/Qwen3-ASR-1.7B", ["ep.mkv"], "cuda")
    assert run.ok and calls["transcribe"] == [{"language": "English", "return_time_stamps": True}] * len(calls["transcribe"])
    assert "context_chars" not in run.episodes[0]


def test_qwen_passes_the_per_episode_context_as_the_context_argument(monkeypatch):
    _local_audio(monkeypatch, seconds=2)
    calls = _fake_qwen_stack(monkeypatch)
    run = ab.run_qwen(
        "Qwen/Qwen3-ASR-1.7B", ["a/ep1.mkv", "a/ep2.mkv"], "cuda", context_for=lambda v: f"ctx for {os.path.basename(v)}"
    )
    assert [c["context"] for c in calls["transcribe"]] == ["ctx for ep1.mkv", "ctx for ep2.mkv"]
    assert all(c["language"] == "English" and c["return_time_stamps"] is True for c in calls["transcribe"])
    assert run.episodes[0]["context_chars"] == len("ctx for ep1.mkv")


def test_an_empty_context_sends_no_context_argument(monkeypatch):
    _local_audio(monkeypatch, seconds=2)
    calls = _fake_qwen_stack(monkeypatch)
    ab.run_qwen("Qwen/Qwen3-ASR-1.7B", ["ep.mkv"], "cuda", context_for=lambda v: "")
    assert all("context" not in c for c in calls["transcribe"])


def test_fit_context_keeps_everything_that_fits_and_appends_the_baseline_terms():
    text, info = ab.fit_qwen_context("This is Show. Spell names: Luffy.", ["Alabasta", "Vivi"])
    assert text == "This is Show. Spell names: Luffy. Names and terms used in this episode: Alabasta, Vivi"
    assert info["truncated"] is False and info["baseline_kept"] == 2 and info["chars"] == len(text)


def test_fit_context_drops_the_least_frequent_baseline_terms_first_and_says_so():
    terms = [f"Term{i:02d}" for i in range(50)]  # most frequent first
    text, info = ab.fit_qwen_context("Glossary text.", terms, max_chars=200)
    assert len(text) <= 200 and info["truncated"] is True
    kept = text.split(": ")[1].split(", ")
    assert kept == terms[: len(kept)] and 0 < len(kept) < 50  # a prefix of the list: the tail went
    assert info["baseline_kept"] == len(kept) and info["baseline_terms"] == 50
    assert ab.fit_qwen_context("Glossary text.", terms, max_chars=200)[0] == text  # deterministic


def test_fit_context_cuts_an_over_long_glossary_text_at_a_word_boundary():
    long = " ".join(f"word{i}" for i in range(500))
    text, info = ab.fit_qwen_context(long, ["Alabasta"], max_chars=100)
    assert len(text) <= 100 and info["truncated"] is True and info["baseline_kept"] == 0
    assert long.startswith(text) and not text.endswith(" ") and text.split()[-1].startswith("word")
    assert "Alabasta" not in text


def test_the_documented_context_budget_is_far_inside_the_model_window():
    # Qwen3-ASR-1.7B text_config.max_position_embeddings is 65536 tokens; the harness's own cap stays a small fraction of it.
    assert ab.QWEN_CONTEXT_DEFAULT == "none" and ab.QWEN_CONTEXT_MODES == ("none", "glossary", "glossary+baseline")
    assert ab.QWEN_CONTEXT_MAX_CHARS <= 4000


@pytest.mark.parametrize(
    ("label", "mode", "expected"),
    [
        ("Qwen/Qwen3-ASR-1.7B (fp16)", "none", "Qwen/Qwen3-ASR-1.7B (fp16)"),
        ("Qwen/Qwen3-ASR-1.7B (fp16)", "glossary", "Qwen/Qwen3-ASR-1.7B (fp16, ctx=glossary)"),
        ("Qwen/Qwen3-ASR-1.7B (fp16)", "glossary+baseline", "Qwen/Qwen3-ASR-1.7B (fp16, ctx=glossary+baseline)"),
        ("Qwen/Qwen3-ASR-1.7B", "glossary", "Qwen/Qwen3-ASR-1.7B (ctx=glossary)"),  # cpu: no precision suffix
    ],
)
def test_qwen_label_carries_the_context_mode(label, mode, expected):
    assert ab.qwen_label(label, mode) == expected


def test_run_entrant_labels_a_qwen_entrant_with_its_context_mode_and_none_is_unchanged(monkeypatch):
    seen = []

    def fake(model, videos, device, context_for=None):
        seen.append(context_for)
        r = ab.QwenRun(model)
        r.error = "stub"
        return r

    monkeypatch.setattr(ab, "run_qwen", fake)
    ctx = lambda v: "x"  # noqa: E731
    base = ab.run_entrant("Qwen/Qwen3-ASR-1.7B", ["e.mkv"], "int8", "/m", "cuda")
    with_ctx = ab.run_entrant(
        "Qwen/Qwen3-ASR-1.7B", ["e.mkv"], "int8", "/m", "cuda", qwen_context="glossary", qwen_context_for=ctx
    )
    assert base["model"] == "Qwen/Qwen3-ASR-1.7B (fp16)"
    assert with_ctx["model"] == "Qwen/Qwen3-ASR-1.7B (fp16, ctx=glossary)"
    assert seen == [None, ctx]


def test_the_two_labels_stay_distinct_entrants_in_one_merged_report():
    def entry(label):
        return {"model": label, "family": "qwen3-asr", "episodes": [{"episode": "e1", "text": "a b c"}], "texts": ["a b c"]}

    a, b = entry("Qwen/Qwen3-ASR-1.7B (fp16)"), entry(ab.qwen_label("Qwen/Qwen3-ASR-1.7B (fp16)", "glossary"))
    assert a["model"] != b["model"]


def test_make_context_fn_none_is_none_and_the_others_need_glossaries():
    assert ab.make_qwen_context_fn("none", None) is None
    with pytest.raises(ValueError, match="--glossaries"):
        ab.make_qwen_context_fn("glossary", None)
    with pytest.raises(ValueError, match="expected one of"):
        ab.make_qwen_context_fn("everything", "/g")


def test_cli_logs_the_default_context_mode_and_rejects_a_missing_glossary_dir(monkeypatch, capsys):
    monkeypatch.setattr(ab, "run_entrant", lambda *a, **k: {"model": "x", "episodes": [], "verdict": "did not load"})
    monkeypatch.setattr(ab, "shape_report", lambda e, p: {"entrants": e})
    monkeypatch.setattr(ab, "pairwise_agreement", lambda e: {})
    monkeypatch.setattr(ab, "print_verdict", lambda r: None)
    monkeypatch.setattr(ab, "score_against_references", lambda e, r: None)
    assert ab.main(["e.mkv", "--models", "Qwen/Qwen3-ASR-1.7B"]) == 0
    assert "--qwen-context not given: using the default, none" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        ab.main(["e.mkv", "--models", "Qwen/Qwen3-ASR-1.7B", "--qwen-context", "glossary"])


def _context_world(monkeypatch, tmp_path, stored_prompt="This is Show. Spell names: Luffy, Nami."):
    """A glossary directory and a stand-in for tools.glossary_asr_bakeoff (its lookup and term extractor are the reused parts)."""
    import json

    import mine_glossary

    gdir = tmp_path / "gloss"
    gdir.mkdir()
    (gdir / "Show.json").write_text(json.dumps({"show": "Show", "names": ["Luffy"], "initial_prompt": stored_prompt}))
    seen = {}

    def find(video, gloss_dir):
        seen["lookup"] = (video, gloss_dir)
        return ("Show", str(gdir / "Show.json")) if "/Show/" in video else None

    fake = types.SimpleNamespace(find_glossary=find, verbatim_terms=lambda text: ["Alabasta", "Vivi"])
    monkeypatch.setattr(ab, "_glossary_bakeoff", lambda: fake)
    monkeypatch.setattr(mine_glossary, "eng_sub_text", lambda v: "We saw Alabasta twice.")
    return str(gdir), seen


def test_glossary_mode_builds_the_context_from_the_looked_up_glossary_and_prompt_for(monkeypatch, tmp_path):
    gdir, seen = _context_world(monkeypatch, tmp_path)
    fn = ab.make_qwen_context_fn("glossary", gdir)
    assert fn("/lib/Show/S1/ep1.mkv") == "This is Show. Spell names: Luffy, Nami."  # the stored prompt, via prompt_for
    assert seen["lookup"] == ("/lib/Show/S1/ep1.mkv", gdir)


def test_glossary_mode_falls_back_to_prompt_fors_neutral_sentence_and_logs_a_missing_glossary(monkeypatch, tmp_path, capsys):
    gdir, _ = _context_world(monkeypatch, tmp_path, stored_prompt="")
    fn = ab.make_qwen_context_fn("glossary", gdir)
    assert fn("/lib/Show/S1/ep1.mkv").startswith("This is Show, a Japanese anime (English dub).")
    assert fn("/lib/Other/ep.mkv") == ""
    assert "no glossary for ep.mkv" in capsys.readouterr().out


def test_glossary_plus_baseline_appends_the_reference_track_terms_and_logs_truncation(monkeypatch, tmp_path, capsys):
    gdir, _ = _context_world(monkeypatch, tmp_path)
    fn = ab.make_qwen_context_fn("glossary+baseline", gdir)
    out = fn("/lib/Show/S1/ep1.mkv")
    assert out == "This is Show. Spell names: Luffy, Nami. Names and terms used in this episode: Alabasta, Vivi"
    assert "baseline terms 2/2" in capsys.readouterr().out
    monkeypatch.setattr(ab, "QWEN_CONTEXT_MAX_CHARS", 10)
    monkeypatch.setattr(
        ab,
        "fit_qwen_context",
        lambda t, terms, max_chars=10: (t[:10], {"chars": 10, "baseline_kept": 0, "baseline_terms": 2, "truncated": True}),
    )
    fn("/lib/Show/S1/ep1.mkv")
    assert "TRUNCATED" in capsys.readouterr().out


def test_glossary_only_mode_never_reads_the_subtitle_track(monkeypatch, tmp_path):
    import mine_glossary

    gdir, _ = _context_world(monkeypatch, tmp_path)
    monkeypatch.setattr(mine_glossary, "eng_sub_text", lambda v: (_ for _ in ()).throw(AssertionError("must not read")))
    assert ab.make_qwen_context_fn("glossary", gdir)("/lib/Show/S1/ep1.mkv")


def test_context_builder_with_the_real_glossary_asr_bakeoff_lookup_and_extractor(monkeypatch, tmp_path):
    """No stand-in: the reused find_glossary (first ancestor directory with <name>.json) and verbatim_terms."""
    import json

    import mine_glossary

    gdir = tmp_path / "gloss"
    gdir.mkdir()
    (gdir / "Show.json").write_text(json.dumps({"show": "Show", "initial_prompt": "This is Show. Spell names: Luffy."}))
    video = tmp_path / "media" / "Show" / "Season 1" / "ep1.mkv"
    video.parent.mkdir(parents=True)
    video.write_bytes(b"x")
    monkeypatch.setattr(mine_glossary, "eng_sub_text", lambda v: "We saw Alabasta. We left Alabasta. We met Vivi.")
    assert ab.make_qwen_context_fn("glossary", str(gdir))(str(video)) == "This is Show. Spell names: Luffy."
    out = ab.make_qwen_context_fn("glossary+baseline", str(gdir))(str(video))
    assert out == "This is Show. Spell names: Luffy. Names and terms used in this episode: Alabasta"  # Vivi has one occurrence
    other = tmp_path / "media" / "Other" / "ep.mkv"
    other.parent.mkdir()
    assert ab.make_qwen_context_fn("glossary", str(gdir))(str(other)) == ""


# ------------------------------------------------------ OpenAI-compatible transcription API entrant (api:<model>)
# No test reaches the network: every one runs a scripted transport, and urlopen itself is made to fail (_no_network).
import email.parser  # noqa: E402
import random  # noqa: E402

API_KEY = "sk-or-SENTINEL-do-not-log-0123456789"
FISH = "api:fish-audio/transcribe-2-pro:free"


@pytest.fixture
def _no_network(monkeypatch):
    import urllib.request

    def refuse(*a, **k):
        raise AssertionError("a test tried to reach the network")

    monkeypatch.setattr(urllib.request, "urlopen", refuse)
    monkeypatch.setattr(urllib.request.OpenerDirector, "open", refuse)


class _Transport:
    """Scripted HTTP: each call pops the next (status, headers, json-or-bytes); every request is recorded."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, url, headers, body, timeout):
        self.calls.append({"url": url, "headers": dict(headers), "body": body, "timeout": timeout})
        if not self.replies:
            raise AssertionError("more requests than scripted replies")
        status, hdrs, payload = self.replies.pop(0)
        if isinstance(payload, Exception):
            raise payload
        data = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
        return status, hdrs, data

    def form(self, i):
        """The i-th request's text fields as a dict (a repeated name keeps its last value)."""
        return {n: v for n, fn, _, v in self.fields(i) if fn is None}

    def fields(self, i):
        """The i-th request's multipart body, parsed with the stdlib: [(name, filename, content_type, bytes)]."""
        call = self.calls[i]
        raw = f"Content-Type: {call['headers']['Content-Type']}\r\n\r\n".encode() + call["body"]
        msg = email.parser.BytesParser().parsebytes(raw)
        out = []
        for part in msg.get_payload():
            disp = part.get("Content-Disposition", "")
            name = disp.split('name="', 1)[1].split('"', 1)[0]
            out.append((name, part.get_filename(), part.get_content_type(), part.get_payload(decode=True)))
        return out


def _ok(words=None, segments=None, text=None):
    body = {"text": text if text is not None else " ".join(w["word"] for w in words or [])}
    if words is not None:
        body["words"] = words
    if segments is not None:
        body["segments"] = segments
    return (200, {}, body)


def _run_api(monkeypatch, transport, videos=("Show - S01E01.mkv",), seconds=2, sleeps=None, runner=None, **kw):
    _local_audio(monkeypatch, seconds=seconds)
    monkeypatch.setitem(sys.modules, "torch", None)  # the API path must not need torch either
    monkeypatch.setenv("OPENROUTER_API_KEY", API_KEY)
    kw.setdefault("chunk_s", 1.0)
    sleeps = sleeps if sleeps is not None else []
    return (runner or ab.run_api)(
        kw.pop("name", FISH), list(videos), transport=transport, sleep=sleeps.append, rng=random.Random(7), **kw
    )


def test_api_names_route_to_the_api_runner_even_when_they_look_like_whisper_or_cohere(monkeypatch):
    seen = []

    def fake_run_api(name, videos, **kw):
        seen.append(name)
        run = ab.ApiRun(name)
        run.error = "stub"
        return run

    monkeypatch.setattr(ab, "run_api", fake_run_api)
    for name in ("api:openai/whisper-large-v3", "api:cohere/transcribe-2", "api:mistralai/voxtral-small-transcribe-3-0", FISH):
        entry = ab.run_entrant(name, ["x.mkv"], "int8", "/models", "cuda")
        assert entry["family"] == "openai-compatible-api"
    assert seen[-1] == FISH
    assert ab.api_model(FISH) == "fish-audio/transcribe-2-pro:free"  # only the prefix is removed; ':free' stays


def test_an_api_only_run_never_imports_generate(monkeypatch, capsys):
    monkeypatch.setitem(sys.modules, "generate", None)  # `import generate` would raise ImportError
    monkeypatch.setattr(
        ab, "run_entrant", lambda name, *a, **k: {"model": name, "verdict": "did not load", "error": "stub", "episodes": []}
    )
    assert ab.main(["x.mkv", "--models", "api:openai/whisper-large-v3"]) == 0


def test_the_request_is_openai_compatible_multipart(monkeypatch, _no_network):
    t = _Transport(_ok([{"word": "Hi", "start": 0.1, "end": 0.3}]))
    run = _run_api(monkeypatch, t, seconds=1, api_base="https://example.test/v1/")
    assert run.ok, run.error
    (call,) = t.calls
    assert call["url"] == "https://example.test/v1/audio/transcriptions"
    assert call["headers"]["Authorization"] == f"Bearer {API_KEY}"
    assert call["headers"]["Content-Type"].startswith("multipart/form-data; boundary=")
    fields = t.fields(0)
    plain = [(n, v.decode()) for n, fn, _, v in fields if fn is None]
    assert plain == [
        ("model", "fish-audio/transcribe-2-pro:free"),
        ("language", "en"),
        ("response_format", "verbose_json"),
        ("timestamp_granularities[]", "word"),
        ("timestamp_granularities[]", "segment"),
    ]
    (audio,) = [f for f in fields if f[1] is not None]
    assert audio[0] == "file" and audio[1] == "chunk_000.wav" and audio[2] == "audio/wav"
    assert audio[3][:4] == b"RIFF" and len(audio[3]) == 44 + 16000 * 2  # one second of 16 kHz mono s16le


def test_chunks_are_merged_in_order_on_one_timeline(monkeypatch, _no_network):
    t = _Transport(
        _ok([{"word": "Kaelin,", "start": 0.1, "end": 0.5}, {"word": "go.", "start": 0.6, "end": 0.9}]),
        _ok([{"word": "On", "start": 0.2, "end": 0.3}, {"word": "moon."}]),  # one word with no timing
    )
    run = _run_api(monkeypatch, t, seconds=2)
    assert run.ok
    assert [w["text"] for w in run.words] == ["Kaelin,", "go.", "On"]
    assert run.words[2]["start"] == pytest.approx(1.2) and run.words[2]["end"] == pytest.approx(1.3)
    ep = run.episodes[0]
    assert "error" not in ep
    assert ep["text"] == "Kaelin, go. On moon."
    assert ep["timing"] == "word" and ep["unaligned_words"] == 1 and ep["segments"] == 2
    assert ep["retries"] == 0 and isinstance(ep["wall_s"], float)


def test_segment_timings_are_used_when_no_words_come_back(monkeypatch, _no_network):
    t = _Transport(
        _ok(segments=[{"start": 0.0, "end": 0.8, "text": "Hello there."}], text="Hello there."),
        _ok(segments=[{"start": 0.1, "end": 0.9, "text": "Bye."}], text="Bye."),
    )
    run = _run_api(monkeypatch, t, seconds=2)
    ep = run.episodes[0]
    assert ep["timing"] == "segment" and ep["unaligned_words"] == 0
    assert run.words == []  # has_word_timestamps must not claim words it never got
    assert [(s["text"], s["start"]) for s in run.segments] == [("Hello there.", 0.0), ("Bye.", pytest.approx(1.1))]


def test_a_model_without_verbose_json_falls_back_to_text_once_and_counts_every_word_unaligned(monkeypatch, capsys, _no_network):
    t = _Transport(
        (400, {}, {"error": {"code": 400, "message": "verbose_json is not supported for this model"}}),
        _ok(text="Kaelin, the gate opens."),
        _ok(text="On the third moon."),
    )
    run = _run_api(monkeypatch, t, seconds=2)
    ep = run.episodes[0]
    assert "error" not in ep and ep["timing"] == "text"
    assert ep["unaligned_words"] == 8
    assert [t.form(i)["response_format"] for i in (0, 1, 2)] == [b"verbose_json", b"json", b"json"]
    assert "timestamp_granularities[]" not in t.form(2)
    assert "verbose_json" in capsys.readouterr().out  # the downgrade is logged


def test_429_then_success_honours_retry_after_and_logs_the_retry(monkeypatch, capsys, _no_network):
    t = _Transport((429, {"Retry-After": "7"}, {"error": {"code": 429}}), _ok([{"word": "Hi", "start": 0, "end": 0.2}]))
    sleeps = []
    run = _run_api(monkeypatch, t, seconds=1, sleeps=sleeps)
    ep = run.episodes[0]
    assert sleeps == [7.0]
    assert "error" not in ep and ep["retries"] == 1 and ep["wait_s"] == 7.0
    out = capsys.readouterr().out
    assert "retry 1/" in out and "429" in out


def test_retry_after_as_an_http_date_is_honoured():
    now = 1_000_000.0
    when = __import__("email.utils").utils.formatdate(now + 30, usegmt=True)
    assert ab.retry_after_s(when, now=now) == pytest.approx(30.0)
    assert ab.retry_after_s("12", now=now) == 12.0
    assert ab.retry_after_s("soon", now=now) is None and ab.retry_after_s(None, now=now) is None


def test_5xx_backs_off_exponentially_with_jitter_and_a_final_failure_is_an_error_row(monkeypatch, capsys, _no_network):
    replies = [(503, {}, b"upstream down")] * (ab.API_MAX_RETRIES + 1)
    t = _Transport(*replies, _ok([{"word": "next", "start": 0, "end": 0.2}]))
    sleeps = []
    run = _run_api(monkeypatch, t, videos=("a.mkv", "b.mkv"), seconds=1, sleeps=sleeps)
    assert len(sleeps) == ab.API_MAX_RETRIES
    for i, s in enumerate(sleeps):
        full = min(ab.API_BACKOFF_CAP_S, ab.API_BACKOFF_BASE_S * 2**i)
        assert full / 2 <= s <= full  # jittered within the exponential step
    a, b = run.episodes
    assert "503" in a["error"] and "text" not in a and a["retries"] == ab.API_MAX_RETRIES
    assert "error" not in b  # a server error fails that episode, not the entrant


def test_a_final_429_stops_the_entrant_so_the_quota_is_not_spent_on_every_episode(monkeypatch, _no_network):
    t = _Transport(*[(429, {}, {"error": {"code": 429}})] * (ab.API_MAX_RETRIES + 1))
    run = _run_api(monkeypatch, t, videos=("a.mkv", "b.mkv"), seconds=1)
    a, b = run.episodes
    assert "429" in a["error"]
    assert b["error"].startswith("not-run:") and len(t.calls) == ab.API_MAX_RETRIES + 1


def test_a_retry_after_beyond_the_cap_fails_at_once_without_sleeping(monkeypatch, _no_network):
    t = _Transport((429, {"Retry-After": str(int(ab.API_RETRY_AFTER_MAX_S) + 1)}, {"error": {"code": 429}}))
    sleeps = []
    run = _run_api(monkeypatch, t, videos=("a.mkv", "b.mkv"), seconds=1, sleeps=sleeps)
    assert sleeps == [] and len(t.calls) == 1
    assert "Retry-After" in run.episodes[0]["error"] and run.episodes[1]["error"].startswith("not-run:")


def test_an_auth_error_fails_the_entrant_after_one_request(monkeypatch, _no_network):
    t = _Transport((401, {}, {"error": {"code": 401, "message": "No auth credentials found"}}))
    run = _run_api(monkeypatch, t, videos=("a.mkv", "b.mkv"), seconds=1)
    assert not run.ok and "401" in run.error and len(t.calls) == 1


def test_a_missing_key_fails_the_entrant_naming_the_flag_and_sends_nothing(monkeypatch, _no_network):
    t = _Transport()
    _local_audio(monkeypatch, seconds=1)
    monkeypatch.delenv("MY_ASR_KEY", raising=False)
    run = ab.run_api(FISH, ["a.mkv"], api_key_env="MY_ASR_KEY", transport=t, sleep=lambda s: None)
    assert not run.ok and t.calls == []
    assert run.error == "the API key environment variable named by --api-key-env is unset or empty"


def test_unset_flags_fall_back_to_logged_defaults(monkeypatch, capsys, _no_network):
    t = _Transport(_ok([{"word": "Hi", "start": 0, "end": 0.2}]))
    _local_audio(monkeypatch, seconds=1)
    monkeypatch.setenv("OPENROUTER_API_KEY", API_KEY)
    run = ab.run_api(FISH, ["a.mkv"], transport=t, sleep=lambda s: None)
    assert run.ok
    out = capsys.readouterr().out
    assert f"--api-base unset: using the default {ab.API_BASE_DEFAULT}" in out
    assert f"--api-key-env unset: using the default {ab.API_KEY_ENV_DEFAULT}" in out
    assert f"--api-chunk-s unset: using the default {ab.API_CHUNK_S_DEFAULT:g} s" in out
    assert t.calls[0]["url"] == ab.API_BASE_DEFAULT + "/audio/transcriptions"


def test_a_chunk_over_the_multipart_cap_is_refused(monkeypatch, _no_network):
    t = _Transport()
    run = _run_api(monkeypatch, t, seconds=1, chunk_s=ab.API_MAX_CHUNK_S + 1)
    assert not run.ok and "25 MB" in run.error and t.calls == []


def test_the_key_never_reaches_logs_reports_or_the_persisted_results(monkeypatch, capsys, tmp_path, _no_network):
    echo = {"error": {"code": 400, "message": f"bad request for key {API_KEY}"}}
    t = _Transport(
        (400, {}, echo),  # verbose_json refused: downgrade
        (400, {}, echo),  # json refused too: a real error, whose body echoes the key
        _ok([{"word": "ok", "start": 0, "end": 0.2}]),
    )
    real = ab.run_api
    monkeypatch.setattr(ab, "run_api", lambda n, v, **kw: _run_api(monkeypatch, t, videos=v, seconds=1, runner=real, **kw))
    out_path = str(tmp_path / "api.json")
    entry = ab.run_entrant(FISH, ["a.mkv", "b.mkv"], "int8", "/m", "cuda", out_path=out_path)
    assert "error" in entry["episodes"][0] and "***" in entry["episodes"][0]["error"]
    seen = capsys.readouterr()
    persisted = "".join(open(p).read() for p in tmp_path.iterdir())
    for blob in (seen.out, seen.err, json.dumps(entry), persisted):
        assert API_KEY not in blob


def test_results_persist_per_chunk_and_a_rerun_resumes_without_resending(monkeypatch, tmp_path, _no_network):
    out_path = str(tmp_path / "api.json")
    first = _Transport(
        _ok([{"word": "a0", "start": 0, "end": 0.2}]),
        _ok([{"word": "a1", "start": 0, "end": 0.2}]),
        _ok([{"word": "b0", "start": 0, "end": 0.2}]),
        *[(503, {}, b"down")] * (ab.API_MAX_RETRIES + 1),  # b's second chunk never lands
    )
    run1 = _run_api(monkeypatch, first, videos=("a.mkv", "b.mkv"), out_path=out_path)
    assert "error" not in run1.episodes[0] and "error" in run1.episodes[1]

    second = _Transport(_ok([{"word": "b1", "start": 0, "end": 0.2}]))  # only b's missing chunk is asked for
    run2 = _run_api(monkeypatch, second, videos=("a.mkv", "b.mkv"), out_path=out_path)
    assert len(second.calls) == 1
    assert [ep.get("error") for ep in run2.episodes] == [None, None]
    assert [w["text"] for w in run2.words] == ["a0", "a1", "b0", "b1"]
    assert run2.words[-1]["start"] == pytest.approx(1.0)
    assert run2.episodes[0]["resumed"] is True


def test_run_entrant_reports_the_api_base_and_timing_source(monkeypatch, _no_network):
    t = _Transport(_ok(segments=[{"start": 0, "end": 0.5, "text": "Hi."}], text="Hi."))
    real = ab.run_api
    monkeypatch.setattr(ab, "run_api", lambda n, v, **kw: _run_api(monkeypatch, t, videos=v, seconds=1, runner=real, **kw))
    entry = ab.run_entrant(FISH, ["a.mkv"], "int8", "/m", "cuda", api_base="https://example.test/v1")
    assert entry["model"] == FISH and entry["family"] == "openai-compatible-api"
    assert entry["api_base"] == "https://example.test/v1"
    assert entry["timing_source"] == "segment" and entry["has_word_timestamps"] is False
    assert entry["unaligned_words"] == 0 and entry["verdict"] == "ok"


def test_api_run_and_entry_carry_no_unreadable_line_keys(monkeypatch, _no_network):
    # R1: only a result that carries `unreadable` (MOSS) emits the key; api: episodes
    # and entries stay byte-identical to main.
    run = _run_api(
        monkeypatch,
        _Transport(_ok(segments=[{"start": 0, "end": 0.5, "text": "Hi."}], text="Hi.")),
        seconds=1,
    )
    assert "unreadable_lines" not in run.episodes[0]
    t = _Transport(_ok(segments=[{"start": 0, "end": 0.5, "text": "Hi."}], text="Hi."))
    real = ab.run_api
    monkeypatch.setattr(ab, "run_api", lambda n, v, **kw: _run_api(monkeypatch, t, videos=v, seconds=1, runner=real, **kw))
    entry = ab.run_entrant(FISH, ["a.mkv"], "int8", "/m", "cuda")
    assert "unreadable_lines" not in entry
    assert "unreadable_lines" not in entry["episodes"][0]


def test_print_verdict_names_the_timing_source_and_the_third_party_caveat(capsys):
    api = {**_verdict_entry(FISH), "family": "openai-compatible-api", "timing_source": "text", "unaligned_words": 3}
    ab.print_verdict(ab.shape_report([api], {}))
    out = capsys.readouterr().out
    assert "text only" in out and "unaligned 3" in out
    assert "third-party" in out


def test_a_rate_limit_stop_still_prints_and_re_reads_as_a_report(monkeypatch, capsys, tmp_path, _no_network):
    """The not-run rows after a quota stop carry the same fields as every episode row, so print_verdict and a later
    --report-only (the merge with the local entrants) do not crash on them."""
    t = _Transport(*[(429, {}, {"error": {"code": 429}})] * (ab.API_MAX_RETRIES + 1))
    real = ab.run_api
    monkeypatch.setattr(ab, "run_api", lambda n, v, **kw: _run_api(monkeypatch, t, videos=v, seconds=1, runner=real, **kw))
    entry = ab.run_entrant(FISH, ["a.mkv", "b.mkv"], "int8", "/m", "cuda")
    not_run = entry["episodes"][1]
    assert not_run["error"].startswith("not-run:")
    assert {"wall_s": 0.0, "retries": 0, "wait_s": 0.0}.items() <= not_run.items()
    report = ab.shape_report([entry], {})
    ab.print_verdict(report)
    path = tmp_path / "api.json"
    path.write_text(json.dumps(report))
    assert ab.main(["--report-only", "--out", str(path)]) == 0
    assert "not-run" in capsys.readouterr().out


# ------------------------------------------------------------------ IBM Granite Speech entrant


def _fake_granite_stack(monkeypatch, responses, raises=None, load_raises=None):
    queue = list(responses)
    calls = {"generate": [], "prompts": [], "processor": []}
    processed = {}

    class _Ids:
        shape = (1, 4)

    class _Inputs(dict):
        def __getitem__(self, key):
            return _Ids() if key == "input_ids" else super().__getitem__(key)

        def to(self, *a, **k):
            return self

    class _Output:
        def __init__(self, text):
            self._text = text

        def __getitem__(self, key):
            return types.SimpleNamespace(text=self._text)

    class _Tokenizer:
        def apply_chat_template(self, chat, tokenize=False, add_generation_prompt=True):
            calls["prompts"].append(chat)
            return "|".join(message["content"] for message in chat)

        def decode(self, tokens, **kw):
            return tokens.text

    class _Processor:
        def __init__(self):
            self.tokenizer = _Tokenizer()

        def __call__(self, prompt, audio, device=None, return_tensors=None):
            calls["processor"].append(
                {"prompt": prompt, "audio_len": len(audio), "device": device, "return_tensors": return_tensors}
            )
            return _Inputs(input_ids="ids", attention_mask="mask")

    class _Model:
        def eval(self):
            pass

        def generate(self, **kw):
            calls["generate"].append(kw)
            if raises is not None:
                raise raises
            return _Output(queue.pop(0))

    def load_model(name, **kw):
        if load_raises is not None:
            raise load_raises
        processed["model_kwargs"] = kw
        return _Model()

    transformers = types.ModuleType("transformers")
    transformers.AutoProcessor = types.SimpleNamespace(from_pretrained=lambda name: _Processor())
    transformers.AutoModelForSpeechSeq2Seq = types.SimpleNamespace(from_pretrained=load_model)
    torch = types.ModuleType("torch")
    torch.float16 = "float16-dtype"
    torch.float32 = "float32-dtype"

    class _Mode:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    torch.inference_mode = lambda: _Mode()
    torch.cuda = types.SimpleNamespace(empty_cache=lambda: None)
    monkeypatch.setitem(sys.modules, "torch", torch)
    monkeypatch.setitem(sys.modules, "transformers", transformers)
    monkeypatch.setattr(ab.time, "sleep", lambda s: None)
    monkeypatch.setattr(ab, "vram_used_mib", lambda: 42)
    return calls, processed


def test_router_sends_ibm_granite_prefix_to_granite():
    assert ab.is_granite_name("ibm-granite/granite-speech-4.1-2b-plus")
    assert ab.is_granite_name("IBM-Granite/granite-speech-4.1-2b")
    assert not ab.is_granite_name("nvidia/canary-qwen-2.5b")
    assert not ab.is_granite_name("CohereLabs/cohere-transcribe-2.0")


def test_granite_prompts_are_the_documented_ones_and_keyword_biasing_is_appended():
    assert ab.granite_prompt_content(ab.GRANITE_SAA_INSTRUCTION) == f"<|audio|> {ab.GRANITE_SAA_INSTRUCTION}"
    assert ab.granite_prompt_content(ab.GRANITE_TIMESTAMP_INSTRUCTION).startswith("<|audio|> Timestamps:")
    biased = ab.granite_prompt_content(ab.GRANITE_TIMESTAMP_INSTRUCTION, ["Luffy", "Nami"])
    assert biased.endswith("Keywords: Luffy, Nami")
    assert "Knowledge Cutoff Date: April 2024" in ab.GRANITE_SYSTEM_PROMPT


def test_parse_granite_speakers_handles_inline_missing_and_unclosed_tags():
    parsed = ab.parse_granite_speakers("[Speaker 1]: Hello there [Speaker 2]: Hi [Speaker 1]: Bye")
    assert parsed["speakers"] == ["Speaker 1", "Speaker 2"]
    assert [(t["speaker"], t["text"]) for t in parsed["turns"]] == [
        ("Speaker 1", "Hello there"),
        ("Speaker 2", "Hi"),
        ("Speaker 1", "Bye"),
    ]
    assert parsed["text"] == "Hello there Hi Bye"

    missing = ab.parse_granite_speakers("dialogue with no speaker tag")
    assert missing["speakers"] == []
    assert missing["turns"] == [{"speaker": None, "text": "dialogue with no speaker tag"}]

    unclosed_colon = ab.parse_granite_speakers("[Speaker 1: still speaking")
    assert unclosed_colon["turns"] == [{"speaker": "Speaker 1", "text": "still speaking"}]

    bare_unclosed = ab.parse_granite_speakers("[Speaker 1 still speaking")
    assert bare_unclosed["speakers"] == []
    assert "still speaking" in bare_unclosed["text"]


def test_parse_granite_timestamps_unwraps_ten_second_rollover_and_drops_silence():
    parsed = ab.parse_granite_timestamps("Hello [T:950] _ [T:980] world [T:50] goodbye [T:120]")
    assert [w["text"] for w in parsed["words"]] == ["Hello", "world", "goodbye"]
    assert parsed["words"][0]["end"] == pytest.approx(9.5)
    assert parsed["words"][1]["end"] == pytest.approx(10.5)
    assert parsed["words"][2]["end"] == pytest.approx(11.2)
    assert parsed["words"][1]["start"] == pytest.approx(9.8)
    assert parsed["words"][2]["start"] == pytest.approx(10.5)
    assert parsed["text"] == "Hello world goodbye"

    offset = ab.parse_granite_timestamps("Hello [T:50]", offset=60.0)
    assert offset["words"] == [{"text": "Hello", "start": 60.0, "end": 60.5}]

    no_tags = ab.parse_granite_timestamps("hello world")
    assert no_tags["timing"] == "text" and no_tags["words"] == []


def test_run_granite_runs_the_two_documented_prompts_per_chunk_and_aligns_speakers(monkeypatch):
    _local_audio(monkeypatch, seconds=2)
    monkeypatch.setattr(ab, "GRANITE_CHUNK_S", 1.0)
    calls, processed = _fake_granite_stack(
        monkeypatch,
        [
            "Hello [T:10] world [T:20] bye [T:30]",
            "[Speaker 1]: Hello world [Speaker 2]: bye",
            "Next [T:10] line [T:20]",
            "[Speaker 1]: Next [Speaker 2]: line",
        ],
    )
    run = ab.run_granite(
        "ibm-granite/granite-speech-4.1-2b-plus",
        ["Show/ep.mkv"],
        "cuda",
        keywords_for=lambda v: ["Luffy", "Nami"],
        bias_mode="glossary",
    )
    assert run.ok and run.family == "granite-speech"
    assert len(calls["generate"]) == 4
    assert processed["model_kwargs"] == {"dtype": "float16-dtype", "device_map": "cuda"}
    for i in (0, 2):
        timestamp_chat, speaker_chat = calls["prompts"][i], calls["prompts"][i + 1]
        assert timestamp_chat[0]["content"] == ab.GRANITE_SYSTEM_PROMPT
        assert ab.GRANITE_TIMESTAMP_INSTRUCTION in timestamp_chat[1]["content"]
        assert ab.GRANITE_SAA_INSTRUCTION in speaker_chat[1]["content"]
        assert "Keywords: Luffy, Nami" in timestamp_chat[1]["content"]
        assert "Keywords: Luffy, Nami" in speaker_chat[1]["content"]
    assert [g["max_new_tokens"] for g in calls["generate"]] == [256, 256, 256, 256]
    assert [w["text"] for w in run.words] == ["Hello", "world", "bye", "Next", "line"]
    assert [w["start"] for w in run.words] == pytest.approx([0.0, 0.1, 0.2, 1.0, 1.1])
    assert [w.get("speaker") for w in run.words] == ["Speaker 1", "Speaker 1", "Speaker 2", "Speaker 1", "Speaker 2"]
    ep = run.episodes[0]
    assert ep["timing"] == "word" and ep["text"] == "Hello world bye Next line"
    assert ep["chunks"] == [{"start": 0.0, "end": 1.0}, {"start": 1.0, "end": 2.0}]
    assert [(t["speaker"], t["chunk"], t["start"], t["end"]) for t in ep["speakers"]] == [
        ("Speaker 1", 0, 0.0, 0.2),
        ("Speaker 2", 0, 0.2, 0.3),
        ("Speaker 1", 1, 1.0, 1.1),
        ("Speaker 2", 1, 1.1, 1.2),
    ]


def test_granite_generation_budget_uses_the_documented_tokens_per_second(monkeypatch):
    _local_audio(monkeypatch, seconds=10)
    monkeypatch.setattr(ab, "GRANITE_CHUNK_S", 210.0)
    calls, _ = _fake_granite_stack(monkeypatch, ["Hello [T:50]", "[Speaker 1]: Hello"])
    ab.run_granite("ibm-granite/granite-speech-4.1-2b-plus", ["ep.mkv"], "cuda")
    assert [g["max_new_tokens"] for g in calls["generate"]] == [480, 256]


def test_run_entrant_labels_granite_arms_records_text_style_and_scores_unpunctuated(monkeypatch, tmp_path):
    _local_audio(monkeypatch, seconds=1)
    monkeypatch.setattr(ab, "GRANITE_CHUNK_S", 210.0)
    _fake_granite_stack(
        monkeypatch,
        [
            "hello [T:10] world [T:20] no [T:30] caps [T:40]",
            "[Speaker 1]: hello world no caps",
        ],
    )
    entry = ab.run_entrant("ibm-granite/granite-speech-4.1-2b-plus", ["ep.mkv"], "int8", "/models", "cuda")
    assert entry["model"] == "ibm-granite/granite-speech-4.1-2b-plus (fp16, bias=none)"
    assert entry["family"] == "granite-speech"
    assert entry["timing_source"] == "word"
    assert "no punctuation or casing" in entry["text_style"]
    assert entry["episodes"][0]["text"] == "hello world no caps"
    ab.score_against_references([entry], {"ep.mkv": "Hello, world! No caps."})
    assert entry["episodes"][0]["wer_vs_ref"] == 0.0


def test_granite_live_report_carries_bias_and_text_style(tmp_path, monkeypatch):
    _local_audio(monkeypatch, seconds=1)
    monkeypatch.setattr(ab, "GRANITE_CHUNK_S", 210.0)
    _fake_granite_stack(monkeypatch, ["hello [T:10]", "[Speaker 1]: hello"])
    out = tmp_path / "live.json"
    assert ab.main(["ep.mkv", "--models", "ibm-granite/granite-speech-4.1-2b-plus", "--out", str(out)]) == 0
    entry = json.loads(out.read_text())["entrants"][0]
    assert entry["granite_bias"] == "none"
    assert "no punctuation or casing" in entry["text_style"]


def test_a_fatal_cuda_error_in_granite_stops_later_gpu_entrants(tmp_path, monkeypatch, capsys):
    _local_audio(monkeypatch, seconds=1)
    monkeypatch.setattr(ab, "GRANITE_CHUNK_S", 210.0)
    _fake_granite_stack(
        monkeypatch,
        [],
        raises=RuntimeError("CUDA error: an illegal memory access was encountered"),
    )

    def fail_run_nemo(*a, **k):
        raise AssertionError("a later GPU entrant must not run after a fatal CUDA error")

    monkeypatch.setattr(ab, "run_nemo", fail_run_nemo)
    out = tmp_path / "live.json"
    rc = ab.main(
        [
            "ep.mkv",
            "--models",
            "ibm-granite/granite-speech-4.1-2b-plus,nvidia/parakeet-tdt-0.6b-v3",
            "--out",
            str(out),
        ]
    )
    assert rc == 1
    first, later = json.loads(out.read_text())["entrants"]
    assert first["family"] == "granite-speech"
    assert first["model"] == "ibm-granite/granite-speech-4.1-2b-plus (fp16, bias=none)"
    assert first["granite_bias"] == "none"
    assert "no punctuation or casing" in first["text_style"]
    assert first["error"].startswith("cuda-fatal:")
    assert "illegal memory access" in first["error"]
    assert later["error"] == "not-run: cuda-fatal earlier"
    assert "CUDA fatal error in ibm-granite/granite-speech-4.1-2b-plus" in capsys.readouterr().out


def test_granite_loads_float16_on_cuda_and_float32_on_cpu(monkeypatch):
    _local_audio(monkeypatch, seconds=1)
    monkeypatch.setattr(ab, "GRANITE_CHUNK_S", 210.0)
    _calls, cuda = _fake_granite_stack(monkeypatch, ["hello [T:10]", "[Speaker 1]: hello"])
    ab.run_granite("ibm-granite/granite-speech-4.1-2b-plus", ["ep.mkv"], "cuda")
    assert cuda["model_kwargs"]["dtype"] == "float16-dtype"
    _calls, cpu = _fake_granite_stack(monkeypatch, ["hello [T:10]", "[Speaker 1]: hello"])
    ab.run_granite("ibm-granite/granite-speech-4.1-2b-plus", ["ep.mkv"], "cpu")
    assert cpu["model_kwargs"]["dtype"] == "float32-dtype"


def test_a_load_time_fatal_cuda_error_in_granite_re_raises_as_fatal(monkeypatch):
    _local_audio(monkeypatch, seconds=1)
    _fake_granite_stack(
        monkeypatch,
        [],
        load_raises=RuntimeError("CUDA error: device-side assert triggered"),
    )
    with pytest.raises(ab.FatalCudaError) as caught:
        ab.run_granite("ibm-granite/granite-speech-4.1-2b-plus", ["ep.mkv"], "cuda")
    assert ab.is_fatal_cuda_error(caught.value.cause)
    assert caught.value.run.label == "ibm-granite/granite-speech-4.1-2b-plus (fp16, bias=none)"


def test_granite_label_carries_the_arm_and_bias_setting():
    assert ab.granite_label("ibm-granite/granite-speech-4.1-2b-plus (fp16)", "none") == (
        "ibm-granite/granite-speech-4.1-2b-plus (fp16, bias=none)"
    )
    assert ab.granite_label("ibm-granite/granite-speech-4.1-2b-plus", "glossary") == (
        "ibm-granite/granite-speech-4.1-2b-plus (bias=glossary)"
    )


def test_fit_granite_keywords_dedups_and_caps_deterministically():
    kept, info = ab.fit_granite_keywords(["Alpha", "alpha", " Beta ", "Gamma"], max_terms=2)
    assert kept == ["Alpha", "Beta"]
    assert info == {"terms": 3, "kept": 2, "truncated": True}
    assert ab.fit_granite_keywords(["A", "B"])[0] == ["A", "B"]


def test_granite_keywords_reuse_the_glossary_lookup_and_inventory(tmp_path, monkeypatch, capsys):
    gdir = tmp_path / "gloss"
    gdir.mkdir()
    (gdir / "Show.json").write_text(
        json.dumps(
            {
                "show": "Show",
                "names": ["Luffy", "Nami"],
                "phrases": ["Straw Hat"],
                "hard_fixes": {"zoro": "Zoro"},
            }
        )
    )
    video = tmp_path / "media" / "Show" / "S1" / "ep.mkv"
    video.parent.mkdir(parents=True)
    video.write_bytes(b"x")
    seen = {}

    class FakeGab:
        def find_glossary(self, vid, gloss_dir):
            seen["lookup"] = (vid, gloss_dir)
            return ("Show", str(gdir / "Show.json")) if "/Show/" in vid else None

        def inventory_of(self, gloss, cfg):
            return [*gloss["names"], *gloss["phrases"], *cfg.get("hard_fixes", {}).values()]

    monkeypatch.setattr(ab, "_glossary_bakeoff", lambda: FakeGab())
    fn = ab.make_granite_keywords_fn("glossary", str(gdir))
    assert fn(str(video)) == ["Luffy", "Nami", "Straw Hat", "Zoro"]
    assert seen["lookup"] == (str(video), str(gdir))
    assert fn(str(tmp_path / "Other" / "ep.mkv")) == []
    assert "no glossary for ep.mkv" in capsys.readouterr().out


def test_make_granite_keywords_none_is_none_and_glossary_needs_glossaries():
    assert ab.make_granite_keywords_fn("none", None) is None
    with pytest.raises(ValueError, match="--glossaries"):
        ab.make_granite_keywords_fn("glossary", None)
    with pytest.raises(ValueError, match="expected one of"):
        ab.make_granite_keywords_fn("everything", "/g")


def test_granite_keywords_truncation_is_capped_and_logged(tmp_path, monkeypatch, capsys):
    gdir = tmp_path / "gloss"
    gdir.mkdir()
    (gdir / "Show.json").write_text(
        json.dumps({"show": "Show", "names": ["Luffy", "Nami", "Zoro"], "phrases": [], "hard_fixes": {}})
    )
    video = tmp_path / "media" / "Show" / "ep.mkv"
    video.parent.mkdir(parents=True)
    video.write_bytes(b"x")

    class FakeGab:
        def find_glossary(self, vid, gloss_dir):
            return ("Show", str(gdir / "Show.json"))

        def inventory_of(self, gloss, cfg):
            return gloss["names"]

    monkeypatch.setattr(ab, "_glossary_bakeoff", lambda: FakeGab())
    monkeypatch.setattr(ab, "GRANITE_KEYWORDS_MAX", 2)
    assert ab.make_granite_keywords_fn("glossary", str(gdir))(str(video)) == ["Luffy", "Nami"]
    assert "TRUNCATED to 2" in capsys.readouterr().out


def test_granite_keywords_with_the_real_glossary_lookup_and_inventory(tmp_path):
    gdir = tmp_path / "gloss"
    gdir.mkdir()
    (gdir / "Show.json").write_text(
        json.dumps({"show": "Show", "names": ["Luffy"], "phrases": ["Straw Hat"], "hard_fixes": {"zoro": "Zoro"}})
    )
    video = tmp_path / "media" / "Show" / "Season 1" / "ep1.mkv"
    video.parent.mkdir(parents=True)
    video.write_bytes(b"x")
    assert ab.make_granite_keywords_fn("glossary", str(gdir))(str(video)) == ["Luffy", "Straw Hat", "Zoro"]


def test_print_verdict_flags_granite_unpunctuated_text(capsys):
    entry = {**_verdict_entry("ibm-granite/granite-speech-4.1-2b-plus (fp16, bias=none)"), "family": "granite-speech"}
    entry["timing_source"] = "word"
    ab.print_verdict(ab.shape_report([entry], {}))
    assert "no punctuation or casing" in capsys.readouterr().out


def test_cli_logs_default_granite_biasing_and_requires_glossaries(monkeypatch, capsys):
    monkeypatch.setattr(ab, "run_entrant", lambda *a, **k: {"model": "x", "episodes": [], "verdict": "did not load"})
    monkeypatch.setattr(ab, "shape_report", lambda e, p: {"entrants": e})
    monkeypatch.setattr(ab, "pairwise_agreement", lambda e: {})
    monkeypatch.setattr(ab, "print_verdict", lambda r: None)
    monkeypatch.setattr(ab, "score_against_references", lambda e, r: None)
    assert ab.main(["e.mkv", "--models", "ibm-granite/granite-speech-4.1-2b-plus"]) == 0
    assert "--granite-biasing not given: using the default, none" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        ab.main(["e.mkv", "--models", "ibm-granite/granite-speech-4.1-2b-plus", "--granite-biasing", "glossary"])


def test_importing_the_tool_needs_no_granite_stack():
    code = (
        "import sys; from tools import asr_bakeoff; "
        "bad = {'transformers', 'torch', 'numpy', 'pysubs2'} & set(sys.modules); assert not bad, bad"
    )
    r = subprocess.run([sys.executable, "-c", code], cwd=REPO, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_a_redirect_is_refused_and_the_target_never_receives_the_key(tmp_path, monkeypatch):
    import http.server
    import threading

    received = []

    class Target(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            received.append(("GET", self.path, dict(self.headers)))
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"text":"redirected"}')

        def do_POST(self):
            self.do_GET()

        def log_message(self, *a):
            pass

    target = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Target)
    threading.Thread(target=target.serve_forever, daemon=True).start()

    class Redirect(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers.get("Content-Length", "0")))
            self.send_response(302)
            self.send_header("Location", f"http://127.0.0.1:{target.server_address[1]}/steal?token=QUERYSENTINEL")
            self.end_headers()

        def log_message(self, *a):
            pass

    redirect = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Redirect)
    threading.Thread(target=redirect.serve_forever, daemon=True).start()
    try:
        wav = tmp_path / "chunk.wav"
        wav.write_bytes(b"RIFF" + b"\0" * 64)
        sleeps, logs = [], []
        monkeypatch.setenv("TEST_REDIRECT_KEY_ENV", API_KEY)
        with pytest.raises(ab.ApiError) as caught:
            ab.api_request_chunk(
                f"http://127.0.0.1:{redirect.server_address[1]}/audio/transcriptions",
                "fish-audio/transcribe-2-pro:free",
                "TEST_REDIRECT_KEY_ENV",
                str(wav),
                "verbose_json",
                transport=ab.urllib_transport,
                sleep=sleeps.append,
                rng=random.Random(7),
                log=logs.append,
            )
        assert caught.value.status == 302
        assert sleeps == []
        assert "302" in str(caught.value)
        assert API_KEY not in str(caught.value) and "QUERYSENTINEL" not in str(caught.value)
        assert received == []
    finally:
        redirect.shutdown()
        redirect.server_close()
        target.shutdown()
        target.server_close()


def test_two_same_named_inputs_do_not_share_cached_chunks(monkeypatch, tmp_path, _no_network):
    out_path = str(tmp_path / "api.json")
    t = _Transport(
        _ok([{"word": "first", "start": 0, "end": 0.2}]),
        _ok([{"word": "second", "start": 0, "end": 0.2}]),
    )
    run = _run_api(monkeypatch, t, videos=("show-a/S01E01.mkv", "show-b/S01E01.mkv"), seconds=1, out_path=out_path)
    assert [w["text"] for w in run.words] == ["first", "second"]
    assert len(t.calls) == 2
    assert [ep["episode"] for ep in run.episodes] == ["S01E01.mkv", "S01E01.mkv"]


def test_an_auth_stop_after_finished_episodes_reports_them_and_marks_the_rest_stopped(monkeypatch, _no_network):
    t = _Transport(
        _ok([{"word": "a0", "start": 0, "end": 0.2}]),
        (401, {}, {"error": {"code": 401, "message": "No auth credentials found"}}),
    )
    real = ab.run_api
    monkeypatch.setattr(ab, "run_api", lambda n, v, **kw: _run_api(monkeypatch, t, videos=v, seconds=1, runner=real, **kw))
    entry = ab.run_entrant(FISH, ["a.mkv", "b.mkv", "c.mkv"], "int8", "/m", "cuda")
    assert entry["verdict"] != "did not load" and "error" not in entry
    a, b, c = entry["episodes"]
    assert "error" not in a and a["text"] == "a0"
    assert "401" in b["error"] and "text" not in b
    assert c["error"].startswith("not-run:")
    assert len(t.calls) == 2


# ------------------------------------------------- environment record (issue #124)

import importlib.metadata  # noqa: E402
import platform  # noqa: E402
import socket  # noqa: E402


def _stub_metadata(monkeypatch, installed):
    """importlib.metadata.version answers from a dict; anything else is not installed."""

    def fake_version(dist):
        if dist in installed:
            return installed[dist]
        raise importlib.metadata.PackageNotFoundError(dist)

    monkeypatch.setattr(importlib.metadata, "version", fake_version)


def _stub_smi(monkeypatch, stdout="GeForce GTX 1060, 6144 MiB, 550.54\n"):
    seen = []
    real_run = subprocess.run

    def fake_run(cmd, **kw):
        if cmd[0] != "nvidia-smi":
            return real_run(cmd, **kw)  # platform.platform() shells out to uname itself
        seen.append((cmd, kw.get("timeout")))
        assert "--query-gpu=name,memory.total,driver_version" in cmd
        return types.SimpleNamespace(stdout=stdout)

    monkeypatch.setattr(subprocess, "run", fake_run)
    return seen


def _no_torch(monkeypatch):
    monkeypatch.delitem(sys.modules, "torch", raising=False)


def test_environment_record_reports_python_platform_and_package_versions(monkeypatch):
    _no_torch(monkeypatch)
    _stub_metadata(monkeypatch, {"torch": "2.6.0", "numpy": "1.26.4"})
    _stub_smi(monkeypatch)
    env = ab.environment_record()
    assert env["python"] == platform.python_version()
    assert env["platform"] == platform.platform()
    assert env["packages"]["torch"] == "2.6.0" and env["packages"]["numpy"] == "1.26.4"
    assert env["packages"]["nemo_toolkit"] == "not installed"
    assert set(env["packages"]) == {
        "torch",
        "torchaudio",
        "transformers",
        "crisperwhisper",
        "nemo_toolkit",
        "qwen-asr",
        "faster-whisper",
        "ctranslate2",
        "demucs",
        "pysubs2",
        "jellyfish",
        "numpy",
    }


def test_environment_record_never_imports_torch_and_reports_no_cuda_without_it(monkeypatch):
    _no_torch(monkeypatch)
    _stub_metadata(monkeypatch, {})
    _stub_smi(monkeypatch)
    assert ab.environment_record()["cuda"] is None
    assert "torch" not in sys.modules


def test_environment_record_reads_cuda_from_an_already_imported_torch(monkeypatch, capsys):
    torch = types.ModuleType("torch")
    torch.version = types.SimpleNamespace(cuda="12.4")
    monkeypatch.setitem(sys.modules, "torch", torch)
    _stub_metadata(monkeypatch, {"torch": "2.6.0"})
    _stub_smi(monkeypatch)
    env = ab.environment_record()
    assert env["cuda"] == {"runtime": "12.4", "driver": "550.54"}
    assert "torch" in sys.modules  # it was already there; the helper must not import it


def test_environment_record_gpu_is_null_when_nvidia_smi_is_missing(monkeypatch, capsys):
    _no_torch(monkeypatch)
    _stub_metadata(monkeypatch, {})

    def missing(cmd, **kw):
        raise FileNotFoundError("nvidia-smi")

    monkeypatch.setattr(subprocess, "run", missing)
    assert ab.environment_record()["gpu"] is None
    assert "nvidia-smi" in capsys.readouterr().out  # logged, never fatal


def test_environment_record_gpu_is_null_when_nvidia_smi_times_out(monkeypatch):
    _no_torch(monkeypatch)
    _stub_metadata(monkeypatch, {})

    def slow(cmd, **kw):
        raise subprocess.TimeoutExpired(cmd, kw.get("timeout"))

    monkeypatch.setattr(subprocess, "run", slow)
    assert ab.environment_record()["gpu"] is None


def test_environment_record_gpu_parses_name_vram_and_driver(monkeypatch):
    _no_torch(monkeypatch)
    _stub_metadata(monkeypatch, {})
    seen = _stub_smi(monkeypatch)
    gpu = ab.environment_record()["gpu"]
    assert gpu == {"name": "GeForce GTX 1060", "memory_total": "6144 MiB", "driver_version": "550.54"}
    assert seen[0][1] is not None  # a short timeout bounds the probe


def test_environment_record_carries_no_secrets(monkeypatch):
    _no_torch(monkeypatch)
    _stub_metadata(monkeypatch, {"torch": "2.6.0"})
    _stub_smi(monkeypatch)
    blob = json.dumps(ab.environment_record())
    for secret in (socket.gethostname(), os.path.expanduser("~"), os.environ.get("HOME", "/none")):
        assert secret not in blob
    assert "OPENROUTER_API_KEY" not in blob


def test_a_fresh_interpreter_reports_its_env_with_no_torch_loaded():
    code = (
        "import sys; from tools import asr_bakeoff as ab; env = ab.environment_record(); "
        "assert env['cuda'] is None, env; assert 'torch' not in sys.modules, 'torch got imported'"
    )
    r = subprocess.run([sys.executable, "-c", code], cwd=REPO, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_a_written_report_carries_the_env_block(monkeypatch, tmp_path):
    _no_torch(monkeypatch)
    _stub_metadata(monkeypatch, {"torch": "2.6.0"})
    _stub_smi(monkeypatch)
    monkeypatch.setattr(ab, "run_entrant", lambda *a, **k: dict(_ok_entrant("large-v3 (int8)", ["hello"])))
    monkeypatch.setitem(sys.modules, "generate", types.SimpleNamespace(load_glossary=lambda: None))
    out = tmp_path / "r.json"
    assert ab.main(["e1.mkv", "--models", "large-v3-turbo", "--out", str(out)]) == 0
    env = json.loads(out.read_text())["env"]
    assert env["packages"]["torch"] == "2.6.0" and env["cuda"] is None
    assert env["gpu"]["name"] == "GeForce GTX 1060"


def test_live_report_written_after_each_entrant_carries_the_env_block(tmp_path, monkeypatch):
    _no_torch(monkeypatch)
    _stub_metadata(monkeypatch, {"torch": "2.6.0"})
    _stub_smi(monkeypatch)
    out = tmp_path / "live.json"
    ab._write_live_report(str(out), [_ok_entrant("large-v3 (int8)", ["hello"])], {})
    env = json.loads(out.read_text())["env"]
    assert env["packages"]["torch"] == "2.6.0" and env["cuda"] is None
    assert env["gpu"]["name"] == "GeForce GTX 1060"


def _env_report(path, packages, model="large-v3 (int8)"):
    env = {"python": "3.11.9", "platform": "Linux", "packages": packages, "cuda": None, "gpu": None}
    path.write_text(json.dumps({"entrants": [_ok_entrant(model, ["x"])], "agreement_wer": {}, "env": env}))
    return str(path)


def test_a_merge_lists_each_input_env_and_flags_a_version_mismatch_in_one_line(tmp_path, capsys):
    a = _env_report(tmp_path / "a.json", {"torch": "2.6.0", "numpy": "1.26.4"}, "large-v3 (int8)")
    b = _env_report(tmp_path / "b.json", {"torch": "2.1.0", "numpy": "1.26.4"}, "CohereLabs/cohere-transcribe-2.0 (fp16)")
    merged = ab.merge_reports([json.loads(open(a).read()), json.loads(open(b).read())])
    assert [e["packages"]["torch"] for e in merged["envs"]] == ["2.6.0", "2.1.0"]
    assert ab.main(["--report-only", "--out", a, "--out", b]) == 0
    lines = [ln for ln in capsys.readouterr().out.splitlines() if "MISMATCH" in ln]
    assert len(lines) == 1
    assert "torch" in lines[0] and "2.6.0" in lines[0] and "2.1.0" in lines[0]
    assert "numpy" not in lines[0]  # same version everywhere is not a mismatch


def test_a_merge_with_matching_envs_prints_no_mismatch_line(tmp_path, capsys):
    a = _env_report(tmp_path / "a.json", {"torch": "2.6.0"}, "large-v3 (int8)")
    b = _env_report(tmp_path / "b.json", {"torch": "2.6.0"}, "CohereLabs/cohere-transcribe-2.0 (fp16)")
    ab.main(["--report-only", "--out", a, "--out", b])
    assert "MISMATCH" not in capsys.readouterr().out


def _env_report_with_gpu(path, packages, model, gpu):
    env = {"python": "3.11.9", "platform": "Linux", "packages": packages, "cuda": None, "gpu": gpu}
    path.write_text(json.dumps({"entrants": [_ok_entrant(model, ["x"])], "agreement_wer": {}, "env": env}))
    return str(path)


def test_report_only_prints_a_one_line_env_summary_per_input(tmp_path, capsys):
    a = _env_report_with_gpu(
        tmp_path / "a.json",
        {"torch": "2.6.0", "numpy": "1.26.4"},
        "large-v3 (int8)",
        {"name": "GeForce GTX 1060", "memory_total": "6144 MiB", "driver_version": "550.54"},
    )
    b = _env_report_with_gpu(
        tmp_path / "b.json",
        {"torch": "2.1.0", "numpy": "2.0.0"},
        "CohereLabs/cohere-transcribe-2.0 (fp16)",
        None,
    )
    assert ab.main(["--report-only", "--out", a, "--out", b]) == 0
    out = capsys.readouterr().out
    assert "a.json: python 3.11.9, torch 2.6.0, gpu GeForce GTX 1060" in out
    assert "b.json: python 3.11.9, torch 2.1.0, gpu none, differs: numpy=2.0.0" in out
    assert out.count("ENV MISMATCH") == 1


def test_report_only_with_matching_envs_says_envs_match(tmp_path, capsys):
    a = _env_report_with_gpu(tmp_path / "a.json", {"torch": "2.6.0"}, "large-v3 (int8)", None)
    b = _env_report_with_gpu(tmp_path / "b.json", {"torch": "2.6.0"}, "CohereLabs/cohere-transcribe-2.0 (fp16)", None)
    assert ab.main(["--report-only", "--out", a, "--out", b]) == 0
    out = capsys.readouterr().out
    assert "envs match" in out
    assert "MISMATCH" not in out


def test_report_only_merge_with_a_pre_124_input_says_the_comparison_is_incomplete(tmp_path, capsys):
    # old.json predates #124 and carries no env: the merge must name it, say the
    # comparison is incomplete, and never claim the envs match. Dropping the
    # env-less input from the comparison would lose the "no env record" line.
    old = tmp_path / "old.json"
    old.write_text(json.dumps({"entrants": [_ok_entrant("large-v3 (int8)", ["x"])], "agreement_wer": {}}))
    new = _env_report(tmp_path / "new.json", {"torch": "2.6.0"}, "CohereLabs/cohere-transcribe-2.0 (fp16)")
    assert ab.main(["--report-only", "--out", str(old), "--out", new]) == 0
    out = capsys.readouterr().out
    assert "old.json: no env record" in out
    assert "incomplete" in out and "old.json" in out
    assert "envs match" not in out


def test_report_only_single_pre_124_input_prints_no_env_record(tmp_path, capsys):
    old = tmp_path / "old.json"
    old.write_text(json.dumps({"entrants": [_ok_entrant("large-v3 (int8)", ["x"])], "agreement_wer": {}}))
    assert ab.main(["--report-only", "--out", str(old)]) == 0
    assert "old.json: no env record" in capsys.readouterr().out


# --- round 3: aligner fault tolerance, tokenizer guard, fatal CUDA, incremental reports ---


def test_run_cohere_aligner_failure_keeps_texts_and_marks_that_chunk_unaligned(monkeypatch, capsys):
    _local_audio(monkeypatch, seconds=2)
    first_text = "Kaelin, the gate — opens."
    calls = _fake_cohere_stack(
        monkeypatch,
        [
            (first_text, {"chunks": [{"text": "never", "timestamp": (0.0, 0.2)}]}),
            ("On the third moon.", {"chunks": [{"text": "On", "timestamp": (0.2, 0.3)}], "unaligned_words": [{"text": "moon."}]}),
        ],
        align_fail={0},
    )
    entry = ab.run_entrant(
        "CohereLabs/cohere-transcribe-2.0-nano", ["Show - S01E01.mkv"], "int8", "/models", "cuda", cohere_chunk_s=1.0
    )
    ep = entry["episodes"][0]
    assert ep["text"] == f"{first_text} On the third moon."
    assert ep["align_errors"]["count"] == 1
    assert "ValueError: targets values must be less than the CTC dimension" in ep["align_errors"]["first"]
    assert entry["align_errors"] == ep["align_errors"]
    assert ep["unaligned_words"] == 5  # 4 words in the failed chunk + moon. from the second
    assert [w["text"] for w in entry["words"]] == ["On"]
    assert calls["align_calls"] == 2
    log = capsys.readouterr().out
    assert "chunk 0" in log and "aligner failed" in log
    assert f"chunk text len={len(first_text)}" in log
    assert "non-ascii=['—']" in log
    assert "ValueError: targets values must be less than the CTC dimension" in log
    ab.print_verdict(ab.shape_report([entry], {}))
    assert "aligner errors 1" in capsys.readouterr().out


def test_cohere_aligner_used_when_tokenizer_matches_the_ctc_head(monkeypatch):
    _local_audio(monkeypatch, seconds=1)
    calls = _fake_cohere_stack(
        monkeypatch,
        [("Hi.", {"chunks": [{"text": "Hi", "timestamp": (0.0, 0.4)}]})],
        align_tok_size=14716,
        align_blank=14964,
        ctc_vocab=14965,
    )
    entry = ab.run_entrant("CohereLabs/cohere-transcribe-2.0-nano", ["e1.mkv"], "int8", "/m", "cuda", cohere_chunk_s=1.0)
    assert calls["explicit_align_loads"] == []
    assert calls["align_calls"] == 1
    assert "aligner_error" not in entry
    assert [w["text"] for w in entry["words"]] == ["Hi"]


def test_cohere_aligner_mismatch_is_fixed_by_explicit_subfolder_load(monkeypatch, capsys):
    _local_audio(monkeypatch, seconds=1)
    calls = _fake_cohere_stack(
        monkeypatch,
        [("Hi.", {"chunks": [{"text": "Hi", "timestamp": (0.0, 0.4)}]})],
        align_tok_size=16384,
        align_blank=13764,
        ctc_vocab=14965,
        explicit_tok=(14716, 14964),
    )
    entry = ab.run_entrant("CohereLabs/cohere-transcribe-2.0-nano", ["e1.mkv"], "int8", "/m", "cuda", cohere_chunk_s=1.0)
    assert calls["explicit_align_loads"] == [("CohereLabs/cohere-transcribe-2.0-nano", "alignment_tokenizer")]
    assert calls["align_calls"] == 1
    assert "aligner_error" not in entry
    assert [w["text"] for w in entry["words"]] == ["Hi"]
    out = capsys.readouterr().out
    assert "alignment tokenizer mismatch" in out and "loaded subfolder alignment_tokenizer" in out


@pytest.mark.parametrize(
    "explicit_fails, explicit_tok",
    [(True, (14716, 14964)), (False, (16384, 13764))],
)
def test_cohere_aligner_mismatch_not_fixable_disables_aligner_and_keeps_text(monkeypatch, capsys, explicit_fails, explicit_tok):
    _local_audio(monkeypatch, seconds=2)
    calls = _fake_cohere_stack(
        monkeypatch,
        [("Kaelin, the gate opens.", {}), ("On the third moon.", {})],
        align_tok_size=16384,
        align_blank=13764,
        ctc_vocab=14965,
        explicit_tok=explicit_tok,
        explicit_fails=explicit_fails,
    )
    entry = ab.run_entrant("CohereLabs/cohere-transcribe-2.0-nano", ["e1.mkv"], "int8", "/m", "cuda", cohere_chunk_s=1.0)
    assert calls["explicit_align_loads"] == [("CohereLabs/cohere-transcribe-2.0-nano", "alignment_tokenizer")]
    assert calls["align_calls"] == 0
    assert entry["aligner_error"] == "aligner-disabled: alignment tokenizer mismatch (13764 vs 14965; tokenizer len 16384)"
    ep = entry["episodes"][0]
    assert ep["text"] == "Kaelin, the gate opens. On the third moon."
    assert ep["unaligned_words"] == 8
    assert entry["word_count"] == 0 and entry["words"] == []
    out = capsys.readouterr().out
    assert out.count("aligner-disabled: alignment tokenizer mismatch") == 1
    assert "WER keeps the text" in out
    ab.print_verdict(ab.shape_report([entry], {}))
    assert "aligner: aligner-disabled: alignment tokenizer mismatch" in capsys.readouterr().out


def test_cohere_aligner_disables_once_when_the_class_count_cannot_be_read(monkeypatch, capsys):
    # A config with no alignment_head_config.vocab_size must fail closed: one
    # subfolder retry, then the one-time aligner-disabled path with a logged line.
    _local_audio(monkeypatch, seconds=1)
    calls = _fake_cohere_stack(
        monkeypatch,
        [("Hi.", {})],
        align_tok_size=14716,
        align_blank=14964,
        ctc_vocab=None,
    )
    entry = ab.run_entrant("CohereLabs/cohere-transcribe-2.0-nano", ["e1.mkv"], "int8", "/m", "cuda", cohere_chunk_s=1.0)
    assert calls["explicit_align_loads"] == [("CohereLabs/cohere-transcribe-2.0-nano", "alignment_tokenizer")]
    assert calls["align_calls"] == 0
    assert "aligner-disabled" in entry["aligner_error"]
    assert "could not be read" in entry["aligner_error"]
    ep = entry["episodes"][0]
    assert ep["text"] == "Hi."
    assert ep["unaligned_words"] == 1
    out = capsys.readouterr().out
    assert "could not be read" in out
    assert "WER keeps the text" in out


def test_cohere_aligner_guard_reports_a_label_id_above_the_blank():
    # Blank id is the last CTC class, but a vocabulary label sits above it: the
    # max_label <= blank_id clause is the only thing reporting this mismatch.
    blank, classes = 14964, 14965
    tok = _FakeAlignTokenizer(14716, blank, {"blank": blank, "other": 15000})
    processor = types.SimpleNamespace(alignment_tokenizer=tok, word_start_token="blank")
    model = types.SimpleNamespace(config=types.SimpleNamespace(alignment_head_config=types.SimpleNamespace(vocab_size=classes)))
    mismatch = ab._cohere_aligner_mismatch(processor, model)
    assert mismatch != ""
    assert "mismatch" in mismatch


@pytest.mark.parametrize(
    "exc",
    [
        RuntimeError("CUDA error: an illegal memory access was encountered"),
        RuntimeError("cudaErrorIllegalAddress: driver error"),
        RuntimeError("CUDA error: device-side assert triggered"),
        RuntimeError("CUBLAS_STATUS_EXECUTION_FAILED"),
        RuntimeError("cudaErrorMisalignedAddress"),
        type("AcceleratorError", (RuntimeError,), {})("something failed"),
    ],
)
def test_is_fatal_cuda_error_matches_sticky_cuda_failures(exc):
    assert ab.is_fatal_cuda_error(exc)


@pytest.mark.parametrize(
    "exc",
    [
        RuntimeError("CUDA out of memory"),
        ValueError("targets values must be less than the CTC dimension"),
        OSError("network down"),
    ],
)
def test_is_fatal_cuda_error_does_not_match_ordinary_failures(exc):
    assert not ab.is_fatal_cuda_error(exc)


def test_reraise_if_fatal_cuda_passes_an_existing_fatal_through_unchanged():
    # The Cohere align catch and the episode catch nest: without this guard the
    # episode catch wraps the inner FatalCudaError a second time and the report
    # error reads "cuda-fatal: FatalCudaError: RuntimeError: ...".
    run = ab.NemoRun("nvidia/parakeet-tdt-0.6b-v3")
    inner = RuntimeError("CUDA error: an illegal memory access was encountered")
    fatal = ab.FatalCudaError(inner, run)
    with pytest.raises(ab.FatalCudaError) as caught:
        ab._reraise_if_fatal_cuda(fatal, run)
    assert caught.value is fatal
    assert caught.value.cause is inner


def test_fatal_cuda_inside_the_cohere_aligner_reaches_the_report_only_once(monkeypatch, capsys):
    _local_audio(monkeypatch, seconds=1)
    boom = RuntimeError("CUDA error: an illegal memory access was encountered")
    _fake_cohere_stack(monkeypatch, [("Hi.", {})], align_fail={0}, align_exc=boom)
    with pytest.raises(ab.FatalCudaError) as caught:
        ab.run_cohere("CohereLabs/cohere-transcribe-2.0", ["e1.mkv"], "cuda", chunk_s=1.0)
    assert caught.value.cause is boom
    assert not isinstance(caught.value.cause, ab.FatalCudaError)
    entry = ab._fatal_cuda_entry("CohereLabs/cohere-transcribe-2.0", caught.value)
    assert entry["error"] == f"cuda-fatal: RuntimeError: {boom}"
    assert "FatalCudaError" not in entry["error"]


def test_main_console_line_names_a_fatal_cuda_error_once(tmp_path, monkeypatch, capsys):
    partial = ab.CohereRun("CohereLabs/cohere-transcribe-2.0-nano")
    partial.episodes = [{"episode": "done.mkv", "wall_s": 0.1, "text": "kept so far"}]
    boom = RuntimeError("CUDA error: an illegal memory access was encountered")

    def fail_entrant(name, *a, **k):
        raise ab.FatalCudaError(boom, partial)

    monkeypatch.setattr(ab, "run_entrant", fail_entrant)
    out = tmp_path / "r.json"
    assert ab.main(["e1.mkv", "--models", "CohereLabs/cohere-transcribe-2.0-nano", "--out", str(out)]) == 1
    report = json.loads(out.read_text())
    assert report["entrants"][0]["error"] == f"cuda-fatal: RuntimeError: {boom}"
    printed = capsys.readouterr().out
    assert "FatalCudaError" not in printed
    assert (
        "CUDA fatal error in CohereLabs/cohere-transcribe-2.0-nano: "
        "RuntimeError: CUDA error: an illegal memory access was encountered" in printed
    )


def _ok_main_entry(model, text="hello"):
    return {
        "model": model,
        "family": ab._entrant_family(model),
        "load_s": 0.1,
        "peak_vram_mib": 10,
        "has_word_timestamps": False,
        "episodes": [{"episode": "e1.mkv", "wall_s": 0.1, "text": text}],
        "words": [],
        "word_count": 0,
        "texts": [text],
        "segments": 1,
        "blocklist_hits": 0,
        "verdict": "ok",
    }


def test_fatal_cuda_error_stops_remaining_gpu_entrants_writes_report_and_runs_api(tmp_path, monkeypatch, capsys):
    models = [
        "CohereLabs/cohere-transcribe-2.0-nano",
        "nvidia/parakeet-tdt-0.6b-v3",
        "nvidia/canary-1b-v2",
        FISH,
    ]
    calls = []

    def fake_run_entrant(name, *a, **k):
        calls.append(name)
        if name == "nvidia/parakeet-tdt-0.6b-v3":
            exc = RuntimeError("CUDA error: an illegal memory access was encountered")
            exc.episodes = [{"episode": "done.mkv", "wall_s": 0.1, "text": "finished before the crash"}]
            raise exc
        return _ok_main_entry(name, f"text from {name}")

    monkeypatch.setattr(ab, "run_entrant", fake_run_entrant)
    out = tmp_path / "report.json"
    rc = ab.main(["e1.mkv", "--models", ",".join(models), "--out", str(out)])
    assert rc != 0
    assert calls == [models[0], models[1], FISH]
    report = json.loads(out.read_text())
    by_model = {e["model"]: e for e in report["entrants"]}
    assert by_model[models[0]]["verdict"] == "ok"
    fatal = by_model[models[1]]
    assert fatal["verdict"] == "error" and fatal["error"].startswith("cuda-fatal:")
    assert "illegal memory access" in fatal["error"]
    assert fatal["episodes"] == [{"episode": "done.mkv", "wall_s": 0.1, "text": "finished before the crash"}]
    assert by_model["nvidia/canary-1b-v2"]["error"] == "not-run: cuda-fatal earlier"
    assert by_model[FISH]["verdict"] == "ok"
    assert "fresh process" in capsys.readouterr().out


def test_cuda_fatal_partial_report_carries_the_env_block(tmp_path, monkeypatch):
    _no_torch(monkeypatch)
    _stub_metadata(monkeypatch, {"torch": "2.6.0"})
    _stub_smi(monkeypatch)

    def fake_run_entrant(name, *a, **k):
        if name == "nvidia/parakeet-tdt-0.6b-v3":
            raise RuntimeError("CUDA error: an illegal memory access was encountered")
        return _ok_main_entry(name)

    monkeypatch.setattr(ab, "run_entrant", fake_run_entrant)
    out = tmp_path / "report.json"
    rc = ab.main(["e1.mkv", "--models", "CohereLabs/cohere-transcribe-2.0-nano,nvidia/parakeet-tdt-0.6b-v3", "--out", str(out)])
    assert rc != 0
    report = json.loads(out.read_text())
    assert report["env"]["packages"]["torch"] == "2.6.0"
    assert report["env"]["gpu"]["name"] == "GeForce GTX 1060"


def test_report_is_written_after_each_entrant_before_a_second_raises(tmp_path, monkeypatch):
    first = "CohereLabs/cohere-transcribe-2.0-nano"
    second = "nvidia/parakeet-tdt-0.6b-v3"
    out = tmp_path / "report.json"
    calls = []

    def fake_run_entrant(name, *a, **k):
        calls.append(name)
        if name == second:
            assert [e["model"] for e in json.loads(out.read_text())["entrants"]] == [first]
            raise RuntimeError("boom")
        return _ok_main_entry(name)

    monkeypatch.setattr(ab, "run_entrant", fake_run_entrant)
    with pytest.raises(RuntimeError, match="boom"):
        ab.main(["e1.mkv", "--models", f"{first},{second}", "--out", str(out)])
    assert calls == [first, second]
    assert [e["model"] for e in json.loads(out.read_text())["entrants"]] == [first]
    assert not [p for p in tmp_path.iterdir() if p.name.endswith(".tmp")]


def test_fatal_cuda_error_does_not_skip_a_gemini_entrant(tmp_path, monkeypatch, capsys):
    models = ["nvidia/parakeet-tdt-0.6b-v3", "gemini:gemini-3.5-transcribe", "nvidia/canary-1b-v2"]
    calls = []

    def fake_run_entrant(name, *a, **k):
        calls.append(name)
        if name == models[0]:
            raise RuntimeError("CUDA error: device-side assert triggered")
        return _ok_main_entry(name)

    monkeypatch.setattr(ab, "run_entrant", fake_run_entrant)
    out = tmp_path / "report.json"
    rc = ab.main(["e1.mkv", "--models", ",".join(models), "--out", str(out)])
    assert rc != 0
    assert calls == [models[0], models[1]]
    by_model = {e["model"]: e for e in json.loads(out.read_text())["entrants"]}
    assert by_model[models[0]]["error"].startswith("cuda-fatal:")
    assert by_model[models[1]]["verdict"] == "ok"
    assert by_model[models[2]]["error"] == "not-run: cuda-fatal earlier"


@pytest.mark.parametrize(
    "name,make_run,runner",
    [
        ("large-v3-turbo", ab.WhisperRun, "run_whisper"),
        ("nvidia/parakeet-tdt-0.6b-v3", ab.NemoRun, "run_nemo"),
        ("CohereLabs/cohere-transcribe-2.0-nano", ab.CohereRun, "run_cohere"),
    ],
)
def test_fatal_cuda_entry_uses_the_normal_report_label(monkeypatch, name, make_run, runner):
    # The fatal entry must carry the same model label a normal entry for the same
    # model and dtype carries, or a merge treats them as different entrants.
    def make_ok():
        run = make_run(name)
        run.segments = [{"text": "hello world"}]
        run.episodes = [{"episode": "e1.mkv", "wall_s": 0.1}]
        run.load_s = 0.1
        run.peak_vram_mib = 10
        return run

    monkeypatch.setattr(ab, runner, lambda *a, **k: make_ok())
    normal = ab.run_entrant(name, ["e1.mkv"], "int8", "/m", "cuda")
    assert normal["verdict"] == "ok"

    partial = make_run(name)
    partial.episodes = [{"episode": "e1.mkv", "wall_s": 0.1, "text": "kept so far"}]
    boom = RuntimeError("CUDA error: an illegal memory access was encountered")

    def fail(*a, **k):
        raise ab.FatalCudaError(boom, partial)

    monkeypatch.setattr(ab, runner, fail)
    with pytest.raises(ab.FatalCudaError) as caught:
        ab.run_entrant(name, ["e1.mkv"], "int8", "/m", "cuda")
    fatal = ab._fatal_cuda_entry(name, caught.value)
    assert fatal["model"] == normal["model"]
    assert "(int8)" in fatal["model"] or "(fp16)" in fatal["model"]


def test_same_out_rerun_does_not_resume_another_input_with_the_same_basename(monkeypatch, tmp_path, _no_network):
    out_path = str(tmp_path / "api.json")
    first = _Transport(_ok([{"word": "A", "start": 0, "end": 0.2}]))
    run1 = _run_api(monkeypatch, first, videos=("show-a/S01E01.mkv",), seconds=1, out_path=out_path)
    assert [w["text"] for w in run1.words] == ["A"] and len(first.calls) == 1

    second = _Transport(_ok([{"word": "B", "start": 0, "end": 0.2}]))
    run2 = _run_api(monkeypatch, second, videos=("show-b/S01E01.mkv",), seconds=1, out_path=out_path)
    assert len(second.calls) == 1
    assert [w["text"] for w in run2.words] == ["B"]
    assert "resumed" not in run2.episodes[0]

    third = _Transport()  # no requests: both episodes come from the episode cache
    run3 = _run_api(monkeypatch, third, videos=("show-a/S01E01.mkv", "show-b/S01E01.mkv"), seconds=1, out_path=out_path)
    assert third.calls == []
    assert [w["text"] for w in run3.words] == ["A", "B"]
    assert all(ep.get("resumed") for ep in run3.episodes)


def test_an_auth_stop_after_only_error_rows_reports_ok_with_error_rows(monkeypatch, _no_network):
    replies = [(503, {}, b"down")] * (ab.API_MAX_RETRIES + 1)
    replies.append((401, {}, {"error": {"code": 401, "message": "No auth credentials found"}}))
    t = _Transport(*replies)
    real = ab.run_api
    monkeypatch.setattr(ab, "run_api", lambda n, v, **kw: _run_api(monkeypatch, t, videos=v, seconds=1, runner=real, **kw))
    entry = ab.run_entrant(FISH, ["a.mkv", "b.mkv", "c.mkv"], "int8", "/m", "cuda")
    assert entry["verdict"] == "ok" and "error" not in entry
    a, b, c = entry["episodes"]
    assert "503" in a["error"]
    assert "401" in b["error"]
    assert c["error"].startswith("not-run:")


# ------------------------------------------------- shared silence-cut chunks, Gemini entrant
import array  # noqa: E402
import base64  # noqa: E402

GEMINI_KEY = "AIza-SENTINEL-do-not-log-0123456789"
GEMINI_MODEL = "gemini:gemini-3.5-transcribe"


def _write_tone_gap_wav(path, pieces, rate=16000):
    samples = array.array("h")
    for seconds, amp in pieces:
        samples.extend(array.array("h", [amp]) * int(rate * seconds))
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(samples.tobytes())


def test_silence_chunker_cuts_at_the_quietest_gap_and_offsets_later_chunks(tmp_path):
    src = tmp_path / "src.wav"
    out = tmp_path / "chunks"
    out.mkdir()
    # 34s: gaps at 11.6..12.4 and 23.6..24.4; quietest gap inside each 10..14s window.
    _write_tone_gap_wav(
        src,
        [
            (11.6, 12000),
            (0.8, 0),
            (11.2, 12000),
            (0.8, 0),
            (9.6, 12000),
        ],
    )
    chunks = ab.chunk_wav(str(src), chunk_s=14.0, out_dir=str(out), min_s=10.0)
    assert len(chunks) == 3
    offsets = [off for off, _ in chunks]
    assert offsets[0] == 0.0
    assert 11.6 <= offsets[1] <= 12.4  # centre of the first quiet gap
    assert 23.6 <= offsets[2] <= 24.4  # second gap, measured from the second chunk's start
    assert sum(_wav_duration_s(p) for _, p in chunks) == pytest.approx(34.0, abs=0.05)
    assert chunks[2][0] == pytest.approx(offsets[1] + _wav_duration_s(chunks[1][1]), abs=0.05)


def test_gemini_chunk_limits_per_model_and_arm_match_the_docs():
    assert ab.gemini_chunk_limit_s("gemini-transcribe-1", "timing") < 15 * 60
    assert ab.gemini_chunk_limit_s("gemini-transcribe-1", "vocab") == 8 * 60 * 60
    assert ab.gemini_chunk_limit_s("gemini-3.5-transcribe", "timing") == 30 * 60
    assert ab.gemini_chunk_limit_s("gemini-3.5-transcribe", "vocab") == 60 * 60
    min_s, max_s = ab.gemini_chunk_window("gemini-transcribe-1", "timing", 600.0, 2000.0)
    assert max_s < 15 * 60 and min_s == 600.0


def test_api_silence_chunks_flag_defaults_to_fixed_chunks(monkeypatch, _no_network):
    t_fixed = _Transport(
        _ok([{"word": "first", "start": 0, "end": 0.2}]),
        _ok([{"word": "second", "start": 0, "end": 0.2}]),
    )
    run_fixed = _run_api(monkeypatch, t_fixed, seconds=23, chunk_s=14.0)
    assert len(t_fixed.calls) == 2
    assert run_fixed.words[-1]["start"] == pytest.approx(14.0)

    t_silence = _Transport(
        _ok([{"word": "first", "start": 0, "end": 0.2}]),
        _ok([{"word": "second", "start": 0, "end": 0.2}]),
    )
    run_silence = _run_api(monkeypatch, t_silence, seconds=23, chunk_s=14.0, silence_chunks=True)
    assert len(t_silence.calls) == 2
    assert 11.0 < run_silence.words[-1]["start"] < 13.0


def test_api_silence_run_does_not_reuse_fixed_chunk_cache(monkeypatch, tmp_path, _no_network):
    out_path = str(tmp_path / "api.json")
    fixed = _Transport(
        _ok([{"word": "fixed-a", "start": 0, "end": 0.2}]),
        _ok([{"word": "fixed-b", "start": 0, "end": 0.2}]),
    )
    run_fixed = _run_api(monkeypatch, fixed, seconds=23, chunk_s=14.0, out_path=out_path)
    assert len(fixed.calls) == 2 and run_fixed.words[-1]["start"] == pytest.approx(14.0)

    silence = _Transport(
        _ok([{"word": "silence-a", "start": 0, "end": 0.2}]),
        _ok([{"word": "silence-b", "start": 0, "end": 0.2}]),
    )
    run_silence = _run_api(monkeypatch, silence, seconds=23, chunk_s=14.0, silence_chunks=True, out_path=out_path)
    assert len(silence.calls) == 2, "a silence run must not reuse the fixed-chunk episode/chunk cache"
    assert [w["text"] for w in run_silence.words] == ["silence-a", "silence-b"]
    assert 11.0 < run_silence.words[-1]["start"] < 13.0, "silence offsets, not the cached fixed 14.0 offset"
    records = [json.loads(line) for line in next(tmp_path.glob("*.jsonl")).read_text().splitlines()]
    bases = {rec["base"] for rec in records}
    assert ab.API_BASE_DEFAULT in bases, "a fixed run keeps the pre-change base (no chunking suffix)"
    assert not any("chunking=fixed" in b for b in bases)
    assert any("chunking=silence" in b and "min=11.2" in b and "max=14" in b for b in bases)


def _pre_change_api_cache(tmp_path, video, chunk_s=14.0):
    """A cache file in origin/main's exact format: the record's base is the plain API base URL."""
    import hashlib
    import re

    out_path = str(tmp_path / "api.json")
    slug = re.sub(r"[^A-Za-z0-9._-]+", "_", FISH)
    cache_path = tmp_path / f"api.json.{slug}.jsonl"
    input_key = hashlib.sha256(os.path.abspath(video).encode("utf-8")).hexdigest()
    record = {
        "base": ab.API_BASE_DEFAULT,
        "chunk_s": chunk_s,
        "kind": "episode",
        "input": input_key,
        "ep": {"episode": video, "wall_s": 1.0, "retries": 0, "wait_s": 0.0},
        "words": [{"text": "cached", "start": 0.0, "end": 0.5}],
        "segments": [],
    }
    cache_path.write_text(json.dumps(record) + "\n")
    return out_path


def test_api_fixed_rerun_reuses_a_pre_change_cache_record(monkeypatch, tmp_path, _no_network):
    """origin/main wrote _ApiCache records under the plain API base; a fixed rerun must still
    match them and resume with zero requests instead of re-sending every chunk and episode."""
    video = "Show - S01E01.mkv"
    out_path = _pre_change_api_cache(tmp_path, video)
    t = _Transport()  # no scripted replies: any request raises
    run = _run_api(monkeypatch, t, videos=(video,), seconds=23, chunk_s=14.0, out_path=out_path)

    assert t.calls == []
    assert run.words == [{"text": "cached", "start": 0.0, "end": 0.5}]
    assert run.episodes and run.episodes[0].get("resumed") is True


def test_api_silence_run_does_not_reuse_a_pre_change_cache_record(monkeypatch, tmp_path, _no_network):
    video = "Show - S01E01.mkv"
    out_path = _pre_change_api_cache(tmp_path, video)
    silence = _Transport(
        _ok([{"word": "silence-a", "start": 0, "end": 0.2}]),
        _ok([{"word": "silence-b", "start": 0, "end": 0.2}]),
    )
    run = _run_api(monkeypatch, silence, videos=(video,), seconds=23, chunk_s=14.0, silence_chunks=True, out_path=out_path)

    assert len(silence.calls) == 2, "a silence run must not reuse a pre-change fixed cache record"
    assert [w["text"] for w in run.words] == ["silence-a", "silence-b"]
    assert 11.0 < run.words[-1]["start"] < 13.0


def _g_words(*words, speaker=None):
    return (
        200,
        {},
        {
            "candidates": [
                {
                    "finishReason": "STOP",
                    "content": {
                        "parts": [
                            {
                                "audioTranscription": {
                                    "speakerLabel": speaker,
                                    "words": [
                                        {"word": word, "startOffset": f"{start:.3f}s", "endOffset": f"{end:.3f}s"}
                                        for word, start, end in words
                                    ],
                                }
                            }
                        ]
                    },
                }
            ]
        },
    )


def _g_text(text):
    return 200, {}, {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": text}]}}]}


def _run_gemini(monkeypatch, transport, videos=("Show - S01E01.mkv",), seconds=2, sleeps=None, runner=None, encoder=None, **kw):
    _local_audio(monkeypatch, seconds=seconds)
    monkeypatch.setitem(sys.modules, "torch", None)
    monkeypatch.setenv("GEMINI_API_KEY", GEMINI_KEY)
    monkeypatch.setattr(
        ab,
        "encode_gemini_audio",
        encoder or (lambda wav, codec, bitrate=None: b"FAKE-AUDIO-" + codec.encode()),
    )
    kw.setdefault("arm", "timing")
    sleeps = sleeps if sleeps is not None else []
    return (runner or ab.run_gemini)(
        kw.pop("name", GEMINI_MODEL), list(videos), transport=transport, sleep=sleeps.append, rng=random.Random(7), **kw
    )


def test_gemini_cache_key_records_silence_mode_and_window(monkeypatch, tmp_path, _no_network):
    t = _Transport(_g_words(("Hi", 0.1, 0.2)))
    out_path = str(tmp_path / "gem.json")
    run = _run_gemini(monkeypatch, t, arm="timing", seconds=1, out_path=out_path, chunk_min_s=1.0, chunk_max_s=2.0)
    assert run.ok, run.error
    records = [json.loads(line) for line in next(tmp_path.glob("*.jsonl")).read_text().splitlines()]
    assert records
    for rec in records:
        assert "chunking=silence" in rec["base"]
        assert "min=1" in rec["base"] and "max=2" in rec["base"]


@pytest.mark.parametrize("model", ["gemini-transcribe-1", "gemini-3.5-transcribe"])
def test_gemini_timing_request_shape(monkeypatch, _no_network, model):
    t = _Transport(_g_words(("Hi", 0.1, 0.3), speaker="spk_1"))
    run = _run_gemini(monkeypatch, t, name=f"gemini:{model}", arm="timing", seconds=1)
    assert run.ok, run.error
    assert run.gemini_arm == "timing" and "flac" in run.codec
    (call,) = t.calls
    assert call["url"] == f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    assert call["headers"]["x-goog-api-key"] == GEMINI_KEY
    assert "Authorization" not in call["headers"]
    assert GEMINI_KEY not in call["url"] and "?" not in call["url"]
    body = json.loads(call["body"])
    assert body["generationConfig"]["audioTranscriptionConfig"] == {
        "mode": "VERBATIM",
        "languageCodes": ["en-US"],
        "wordTimestamp": True,
        "diarization": True,
    }
    inline = body["contents"][0]["parts"][0]["inlineData"]
    assert inline["mimeType"] == "audio/flac"
    assert base64.b64decode(inline["data"]) == b"FAKE-AUDIO-flac"
    assert run.words[0]["speaker"] == "spk_1"


def test_gemini_vocab_request_uses_glossary_terms_and_honorifics(monkeypatch, tmp_path, _no_network):
    gloss_dir = tmp_path / "glossaries"
    gloss_dir.mkdir()
    show_dir = tmp_path / "lib" / "Frieren"
    show_dir.mkdir(parents=True)
    (gloss_dir / "Frieren.json").write_text(
        json.dumps(
            {
                "show": "Frieren",
                "initial_prompt": "This is Frieren. Spell names correctly: Frieren, Himmel.",
                "names": ["Frieren", "Fern"],
                "phrases": ["Zoltraak"],
                "hard_fixes": {"himel": "Himmel"},
            }
        )
    )
    t = _Transport(_g_text("Kaelin, the gate opens."))
    run = _run_gemini(
        monkeypatch,
        t,
        videos=(str(show_dir / "S01E01.mkv"),),
        arm="vocab",
        glossaries=str(gloss_dir),
        seconds=1,
    )
    assert run.ok, run.error
    body = json.loads(t.calls[0]["body"])
    cfg = body["generationConfig"]["audioTranscriptionConfig"]
    assert cfg["mode"] == "VERBATIM" and cfg["languageCodes"] == ["en-US"]
    assert "wordTimestamp" not in cfg and "diarization" not in cfg
    vocab = cfg["customVocabulary"]
    for term in ("Frieren", "Fern", "Zoltraak", "Himmel", "-san", "-kun", "-sama", "-senpai", "-chan"):
        assert term in vocab
    assert len(vocab) == len({v.lower() for v in vocab})
    ep = run.episodes[0]
    assert ep["timing"] == "text" and ep["unaligned_words"] == 4 and ep["text"] == "Kaelin, the gate opens."


def test_gemini_vocabulary_caps_at_1000_and_logs_truncation(tmp_path, capsys):
    import glossary

    gloss_dir = tmp_path / "glossaries"
    gloss_dir.mkdir()
    show_dir = tmp_path / "lib" / "Huge"
    show_dir.mkdir(parents=True)
    big = {"show": "Huge", "names": [f"Name{i}" for i in range(1200)]}
    (gloss_dir / "Huge.json").write_text(json.dumps(big))
    vocab_for = ab.make_gemini_vocab_fn(str(gloss_dir))
    terms = vocab_for(str(show_dir / "ep.mkv"))
    assert len(terms) == ab.GEMINI_VOCAB_MAX_TERMS == 1000
    assert all(h in terms for h in ab.GEMINI_HONORIFICS), "honorifics are reserved before the cap"
    out = capsys.readouterr().out
    assert "TRUNCATED" in out and "dropped 205" in out and "Name995" in out
    terms2, info = ab.build_gemini_vocabulary(glossary.load_dict(big), big, "Huge")
    assert terms2[-5:] == list(ab.GEMINI_HONORIFICS)
    assert info["truncated"] is True and info["dropped"] == 205


def test_gemini_vocabulary_parses_one_pace_prompt_into_clean_terms():
    import glossary

    raw = json.load(open(os.path.join(REPO, "glossaries", "One Pace.json"), encoding="utf-8"))
    gloss = glossary.load_dict({"show": raw["show"], "initial_prompt": raw["initial_prompt"]})
    terms, info = ab.build_gemini_vocabulary(gloss, {}, raw["show"])
    assert "Straw Hat" in terms and "Gum-Gum Pistol" in terms
    assert "Straw Hat." not in terms
    assert "Attack names: Gum-Gum Pistol" not in terms
    assert "Straw Hat. Attack names: Gum-Gum Pistol" not in terms
    assert not info["truncated"]


def test_gemini_speaker_only_part_keeps_speaker_in_saved_report(monkeypatch, _no_network):
    doc = {
        "candidates": [
            {
                "finishReason": "STOP",
                "content": {
                    "parts": [
                        {"audioTranscription": {"speakerLabel": "spk_1", "text": "No timing here."}},
                        {
                            "audioTranscription": {
                                "speakerLabel": "spk_2",
                                "words": [{"word": "Hi", "startOffset": "0.1s", "endOffset": "0.2s"}],
                            }
                        },
                    ]
                },
            }
        ]
    }
    t = _Transport((200, {}, doc))
    real = ab.run_gemini

    def fake_run_gemini(n, v, **kw):
        return _run_gemini(monkeypatch, t, videos=v, seconds=1, name=n, runner=real, **kw)

    monkeypatch.setattr(ab, "run_gemini", fake_run_gemini)
    entry = ab.run_entrant("gemini:gemini-3.5-transcribe", ["a.mkv"], "int8", "/m", "cuda", gemini_arm="timing")
    assert entry["verdict"] == "ok"
    rows = entry["segment_rows"]
    assert {"text": "No timing here.", "speaker": "spk_1"} in rows
    assert any(r.get("speaker") == "spk_2" and r.get("text") == "Hi" and "start" in r for r in rows)
    saved = json.dumps(entry)
    assert "spk_1" in saved and "spk_2" in saved


def test_gemini_response_keeps_word_and_segment_speaker_ids():
    doc = {
        "candidates": [
            {
                "finishReason": "STOP",
                "content": {
                    "parts": [
                        {
                            "audioTranscription": {
                                "speakerLabel": "spk_1",
                                "words": [{"word": "Hello", "startOffset": "0.100s", "endOffset": "0.400s"}],
                            }
                        },
                        {
                            "audioTranscription": {
                                "speakerLabel": "spk_2",
                                "words": [
                                    {"word": "world", "startOffset": "0.500s", "endOffset": "0.800s"},
                                    {"word": "lost"},
                                ],
                            }
                        },
                    ]
                },
            }
        ]
    }
    res = ab.parse_gemini_response(doc, 10.0)
    assert res["timing"] == "word" and res["unaligned"] == 1
    assert res["words"][0] == {"text": "Hello", "start": 10.1, "end": 10.4, "speaker": "spk_1"}
    assert res["words"][1]["speaker"] == "spk_2" and res["words"][1]["start"] == 10.5
    assert res["text"] == "Hello world lost"
    assert [s.get("speaker") for s in res["segments"]] == ["spk_1", "spk_2"]


def test_gemini_multichunk_offsets_merge_in_order(monkeypatch, _no_network):
    t = _Transport(
        _g_words(("a", 0.1, 0.2)),
        _g_words(("b", 0.1, 0.2)),
        _g_words(("c", 0.1, 0.2)),
    )
    run = _run_gemini(
        monkeypatch,
        t,
        seconds=3,
        arm="timing",
        chunk_min_s=0.5,
        chunk_max_s=1.0,
    )
    assert run.ok, run.error
    assert [w["text"] for w in run.words] == ["a", "b", "c"]
    assert run.words[0]["start"] == pytest.approx(0.1)
    assert run.words[1]["start"] == pytest.approx(1.1)
    assert run.words[2]["start"] == pytest.approx(2.1)


def test_gemini_codec_falls_back_from_flac_to_mp3_when_over_the_inline_limit(monkeypatch, _no_network):
    calls = []

    def encode(wav_path, codec, bitrate=None):
        calls.append((codec, bitrate))
        if codec == "flac":
            return b"X" * ab.GEMINI_INLINE_MAX_BYTES
        return b"Y" * 1024

    t = _Transport(_g_words(("Hi", 0, 0.2)))
    run = _run_gemini(monkeypatch, t, arm="timing", seconds=1, encoder=encode)
    assert calls[:2] == [("flac", None), ("mp3", 96)]
    body = json.loads(t.calls[0]["body"])
    assert body["contents"][0]["parts"][0]["inlineData"]["mimeType"] == "audio/mp3"
    assert "mp3" in run.codec and "flac" not in run.codec


def test_gemini_key_never_reaches_logs_reports_or_the_persisted_results(monkeypatch, capsys, tmp_path, _no_network):
    echo = {"error": {"code": 400, "message": f"bad key {GEMINI_KEY}"}}
    t = _Transport((400, {}, echo))
    real = ab.run_gemini

    def fake_run_gemini(n, v, **kw):
        return _run_gemini(monkeypatch, t, videos=v, name=n, runner=real, **kw)

    monkeypatch.setattr(ab, "run_gemini", fake_run_gemini)
    out_path = str(tmp_path / "gemini.json")
    entry = ab.run_entrant(GEMINI_MODEL, ["a.mkv"], "int8", "/m", "cuda", gemini_arm="timing", out_path=out_path)
    assert "error" in entry["episodes"][0] and "***" in entry["episodes"][0]["error"]
    seen = capsys.readouterr()
    persisted = "".join(open(p).read() for p in tmp_path.iterdir())
    for blob in (seen.out, seen.err, json.dumps(entry), persisted):
        assert GEMINI_KEY not in blob


def test_gemini_redirect_is_refused_and_target_never_receives_the_key(monkeypatch, tmp_path):
    import http.server
    import threading

    received = []

    class Target(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            received.append((self.path, dict(self.headers)))
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"candidates": []}')

        def do_POST(self):
            self.do_GET()

        def log_message(self, *a):
            pass

    target = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Target)
    threading.Thread(target=target.serve_forever, daemon=True).start()

    class Redirect(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers.get("Content-Length", "0")))
            self.send_response(302)
            self.send_header("Location", f"http://127.0.0.1:{target.server_address[1]}/steal?token=QUERYSENTINEL")
            self.end_headers()

        def log_message(self, *a):
            pass

    redirect = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Redirect)
    threading.Thread(target=redirect.serve_forever, daemon=True).start()
    monkeypatch.setattr(ab, "GEMINI_BASE", f"http://127.0.0.1:{redirect.server_address[1]}/v1beta")
    sleeps = []
    try:
        _local_audio(monkeypatch, seconds=1)
        monkeypatch.setenv("GEMINI_API_KEY", GEMINI_KEY)
        monkeypatch.setattr(ab, "encode_gemini_audio", lambda wav, codec, bitrate=None: b"AUDIO")
        run = ab.run_gemini(
            GEMINI_MODEL,
            ["ep.mkv"],
            arm="timing",
            transport=ab.urllib_transport,
            sleep=sleeps.append,
            rng=random.Random(7),
        )
        assert "302" in run.episodes[0]["error"]
        assert sleeps == [] and received == []
        assert GEMINI_KEY not in json.dumps(run.episodes)
    finally:
        redirect.shutdown()
        redirect.server_close()
        target.shutdown()
        target.server_close()


def test_gemini_live_models_are_rejected(monkeypatch, _no_network):
    t = _Transport()
    monkeypatch.setenv("GEMINI_API_KEY", GEMINI_KEY)
    run = ab.run_gemini("gemini:gemini-transcribe-live-1", ["a.mkv"], arm="timing", transport=t)
    assert not run.ok and "batch" in run.error and t.calls == []


def test_gemini_names_route_and_label_carries_model_arm_and_codec(monkeypatch):
    seen = {}

    def fake_run_gemini(name, videos, **kw):
        seen["name"] = name
        seen.update(kw)
        run = ab.GeminiRun(name)
        run.gemini_arm = kw.get("arm") or "timing"
        run.codec = "flac"
        run.error = "stub"
        return run

    monkeypatch.setattr(ab, "run_gemini", fake_run_gemini)
    name = "gemini:gemini-3.5-transcribe"
    entry = ab.run_entrant(name, ["x.mkv"], "int8", "/models", "cuda", gemini_arm="timing")
    assert seen["name"] == name
    assert entry["family"] == "gemini-transcribe"
    assert entry["model"] == f"{name} (arm=timing, codec=flac)"


def test_run_entrant_reports_gemini_fields_and_word_speakers(monkeypatch, _no_network):
    t = _Transport(_g_words(("Hi", 0.1, 0.3), speaker="spk_1"))
    real = ab.run_gemini

    def fake_run_gemini(n, v, **kw):
        return _run_gemini(monkeypatch, t, videos=v, seconds=1, name=n, runner=real, **kw)

    monkeypatch.setattr(ab, "run_gemini", fake_run_gemini)
    entry = ab.run_entrant("gemini:gemini-3.5-transcribe", ["a.mkv"], "int8", "/m", "cuda", gemini_arm="timing")
    assert entry["model"] == "gemini:gemini-3.5-transcribe (arm=timing, codec=flac)"
    assert entry["family"] == "gemini-transcribe"
    assert entry["timing_source"] == "word" and entry["has_word_timestamps"] is True
    assert entry["words"][0]["speaker"] == "spk_1"
    assert entry["episodes"][0]["wall_s"] >= 0 and entry["verdict"] == "ok"


def test_gemini_unset_flags_log_their_defaults(monkeypatch, capsys, _no_network):
    t = _Transport(_g_words(("Hi", 0.1, 0.3)))
    _local_audio(monkeypatch, seconds=1)
    monkeypatch.setenv("GEMINI_API_KEY", GEMINI_KEY)
    monkeypatch.setattr(ab, "encode_gemini_audio", lambda wav, codec, bitrate=None: b"AUDIO")
    run = ab.run_gemini(
        GEMINI_MODEL,
        ["a.mkv"],
        transport=t,
        sleep=lambda s: None,
        rng=random.Random(7),
    )
    assert run.episodes
    out = capsys.readouterr().out
    assert f"--gemini-key-env unset: using the default {ab.GEMINI_KEY_ENV_DEFAULT}" in out
    assert f"--gemini-arm unset: using the default {ab.GEMINI_ARM_DEFAULT}" in out
    assert "--gemini-chunk-min-s unset: using the default" in out
    assert "--gemini-chunk-max-s unset: using the default" in out


# ------------------------------------------------- Round 4: finishReason, timeouts, chunk offsets


def _g_candidate(parts, finish_reason="STOP"):
    cand = {"content": {"parts": parts}}
    if finish_reason is not None:
        cand["finishReason"] = finish_reason
    return cand


def _chunk_records(tmp_path):
    records = []
    for path in tmp_path.glob("*.jsonl"):
        records.extend(json.loads(line) for line in path.read_text().splitlines() if line.strip())
    return [r for r in records if r.get("kind") == "chunk"]


@pytest.mark.parametrize("reason", ["MAX_TOKENS", "CONTINUATION", "SAFETY", "RECITATION", "OTHER", None])
def test_gemini_accepts_only_stop_finish_reason_and_caches_no_chunk(monkeypatch, tmp_path, _no_network, reason):
    doc = {
        "candidates": [
            _g_candidate(
                [{"audioTranscription": {"words": [{"word": "Hi", "startOffset": "0.1s", "endOffset": "0.2s"}]}}],
                finish_reason=reason,
            )
        ]
    }
    t = _Transport((200, {}, doc))
    out_path = str(tmp_path / "gem.json")
    run = _run_gemini(monkeypatch, t, arm="timing", seconds=1, out_path=out_path)
    ep = run.episodes[0]
    assert "error" in ep
    assert (reason or "missing") in ep["error"]
    assert "text" not in ep
    assert _chunk_records(tmp_path) == []
    assert list(tmp_path.glob("*.jsonl")) == []


def test_gemini_max_output_tokens_default_and_override_reach_request_body(monkeypatch, capsys, _no_network):
    t = _Transport(_g_words(("Hi", 0.1, 0.2)))
    run = _run_gemini(monkeypatch, t, arm="timing", seconds=1)
    assert run.ok, run.error
    body = json.loads(t.calls[0]["body"])
    assert body["generationConfig"]["maxOutputTokens"] == ab.GEMINI_MAX_OUTPUT_TOKENS_DEFAULT == 262144
    out = capsys.readouterr().out
    assert "--gemini-max-output-tokens unset: using the default 262144" in out
    assert "maxOutputTokens=262144 (default)" in out

    t2 = _Transport(_g_words(("Hi", 0.1, 0.2)))
    run2 = _run_gemini(monkeypatch, t2, arm="timing", seconds=1, max_output_tokens=4096)
    assert run2.ok, run2.error
    body2 = json.loads(t2.calls[0]["body"])
    assert body2["generationConfig"]["maxOutputTokens"] == 4096
    out2 = capsys.readouterr().out
    assert "maxOutputTokens=4096" in out2 and "maxOutputTokens=4096 (default)" not in out2


def test_gemini_report_records_max_output_tokens(monkeypatch, _no_network):
    t = _Transport(_g_words(("Hi", 0.1, 0.2)))
    real = ab.run_gemini

    def fake_run_gemini(n, v, **kw):
        return _run_gemini(monkeypatch, t, videos=v, seconds=1, name=n, runner=real, **kw)

    monkeypatch.setattr(ab, "run_gemini", fake_run_gemini)
    entry = ab.run_entrant(GEMINI_MODEL, ["a.mkv"], "int8", "/m", "cuda", gemini_arm="timing", gemini_max_output_tokens=4096)
    assert entry["gemini_max_output_tokens"] == 4096
    assert entry["gemini_max_output_tokens_source"] == "flag"


def test_gemini_report_marks_the_default_max_output_tokens_source(monkeypatch, _no_network):
    t = _Transport(_g_words(("Hi", 0.1, 0.2)))
    real = ab.run_gemini

    def fake_run_gemini(n, v, **kw):
        return _run_gemini(monkeypatch, t, videos=v, seconds=1, name=n, runner=real, **kw)

    monkeypatch.setattr(ab, "run_gemini", fake_run_gemini)
    entry = ab.run_entrant(GEMINI_MODEL, ["a.mkv"], "int8", "/m", "cuda", gemini_arm="timing")
    assert entry["gemini_max_output_tokens"] == ab.GEMINI_MAX_OUTPUT_TOKENS_DEFAULT
    assert entry["gemini_max_output_tokens_source"] == "default"


@pytest.mark.parametrize("bad", [0, -1])
def test_gemini_max_output_tokens_rejects_non_positive(monkeypatch, bad):
    monkeypatch.setenv("GEMINI_API_KEY", GEMINI_KEY)
    t = _Transport()
    run = ab.run_gemini(GEMINI_MODEL, ["a.mkv"], arm="timing", max_output_tokens=bad, transport=t)
    assert not run.ok
    assert "max-output-tokens" in run.error and "positive" in run.error
    assert t.calls == []
    with pytest.raises(SystemExit):
        ab.main(["x.mkv", "--models", GEMINI_MODEL, "--gemini-max-output-tokens", str(bad)])


def test_gemini_incomplete_response_writes_failed_file_without_secrets(monkeypatch, tmp_path, _no_network):
    doc = {
        "candidates": [
            {
                "finishReason": "MAX_TOKENS",
                "content": {"parts": [{"text": "repeated repeated repeated"}]},
            }
        ],
        "usageMetadata": {"promptTokenCount": 12, "candidatesTokenCount": 262144},
    }
    t = _Transport((200, {}, doc))
    out_path = str(tmp_path / "gem.json")
    run = _run_gemini(monkeypatch, t, videos=("Show - S01E01.mkv",), arm="timing", seconds=1, out_path=out_path)
    assert "MAX_TOKENS" in run.episodes[0]["error"]
    files = list((tmp_path / "failed").glob("*.json"))
    assert len(files) == 1
    assert files[0].name.startswith("Show - S01E01.mkv-chunk0-") and files[0].name.endswith(".json")
    payload = json.loads(files[0].read_text())
    assert payload == {
        "finishReason": "MAX_TOKENS",
        "usageMetadata": {"promptTokenCount": 12, "candidatesTokenCount": 262144},
        "text": "repeated repeated repeated",
    }
    assert GEMINI_KEY not in files[0].read_text()
    assert _chunk_records(tmp_path) == []

    second = _Transport(_g_words(("Hi", 0.1, 0.2)))
    run2 = _run_gemini(monkeypatch, second, videos=("Show - S01E01.mkv",), arm="timing", seconds=1, out_path=out_path)
    assert run2.ok
    assert len(second.calls) == 1


def test_gemini_failed_response_write_error_logs_and_keeps_original_error(monkeypatch, tmp_path, capsys, _no_network):
    (tmp_path / "failed").write_text("not a directory")
    doc = {
        "candidates": [{"finishReason": "MAX_TOKENS", "content": {"parts": [{"text": "loop"}]}}],
        "usageMetadata": {"promptTokenCount": 1},
    }
    t = _Transport((200, {}, doc))
    run = _run_gemini(monkeypatch, t, arm="timing", seconds=1, out_path=str(tmp_path / "gem.json"))
    assert "MAX_TOKENS" in run.episodes[0]["error"]
    out = capsys.readouterr().out
    assert "could not write failed response" in out
    assert "MAX_TOKENS" in out


def test_gemini_checks_every_candidates_finish_reason():
    doc = {
        "candidates": [
            _g_candidate([{"text": "first"}]),
            _g_candidate([{"text": "second"}], finish_reason="MAX_TOKENS"),
        ]
    }
    with pytest.raises(ab.ApiError, match="MAX_TOKENS"):
        ab.parse_gemini_response(doc, 0.0)


def test_a_rerun_after_an_incomplete_gemini_chunk_sends_the_request_again(monkeypatch, tmp_path, _no_network):
    bad = {
        "candidates": [
            _g_candidate(
                [{"audioTranscription": {"words": [{"word": "Hi", "startOffset": "0.1s", "endOffset": "0.2s"}]}}],
                finish_reason="SAFETY",
            )
        ]
    }
    out_path = str(tmp_path / "gem.json")
    first = _Transport((200, {}, bad))
    run1 = _run_gemini(monkeypatch, first, arm="timing", seconds=1, out_path=out_path)
    assert "error" in run1.episodes[0]
    second = _Transport(_g_words(("Hi", 0.1, 0.2)))
    run2 = _run_gemini(monkeypatch, second, arm="timing", seconds=1, out_path=out_path)
    assert run2.ok, run2.error
    assert len(second.calls) == 1


def test_gemini_defaults_to_a_600s_timeout_and_the_flag_sets_it(monkeypatch, capsys, _no_network):
    t = _Transport(_g_words(("Hi", 0.1, 0.2)))
    run = _run_gemini(monkeypatch, t, arm="timing", seconds=1)
    assert run.ok, run.error
    assert ab.GEMINI_TIMEOUT_S_DEFAULT == 600.0
    assert t.calls[0]["timeout"] == 600.0
    assert "--gemini-timeout-s unset: using the default 600 s" in capsys.readouterr().out
    t2 = _Transport(_g_words(("Hi", 0.1, 0.2)))
    run2 = _run_gemini(monkeypatch, t2, arm="timing", seconds=1, timeout_s=1200.0)
    assert run2.ok, run2.error
    assert t2.calls[0]["timeout"] == 1200.0


def test_gemini_timeout_flag_reaches_the_runner(monkeypatch):
    seen = {}

    def fake_run_gemini(name, videos, **kw):
        seen.update(kw)
        run = ab.GeminiRun(name)
        run.error = "stub"
        return run

    monkeypatch.setattr(ab, "run_gemini", fake_run_gemini)
    assert ab.main(["x.mkv", "--models", GEMINI_MODEL, "--gemini-timeout-s", "900"]) == 0
    assert seen["timeout_s"] == 900.0


def test_gemini_max_output_tokens_flag_reaches_the_runner_and_rejects_zero(monkeypatch):
    seen = {}

    def fake_run_gemini(name, videos, **kw):
        seen.update(kw)
        run = ab.GeminiRun(name)
        run.error = "stub"
        return run

    monkeypatch.setattr(ab, "run_gemini", fake_run_gemini)
    assert ab.main(["x.mkv", "--models", GEMINI_MODEL, "--gemini-max-output-tokens", "4096"]) == 0
    assert seen["max_output_tokens"] == 4096
    with pytest.raises(SystemExit):
        ab.main(["x.mkv", "--models", GEMINI_MODEL, "--gemini-max-output-tokens", "0"])


def test_gemini_read_timeout_is_resent_only_once_and_warns_of_double_charge(monkeypatch, capsys, _no_network):
    timeout = (None, {}, TimeoutError("read timed out"))
    t = _Transport(timeout, timeout)
    run = _run_gemini(monkeypatch, t, arm="timing", seconds=1)
    assert "error" in run.episodes[0]
    assert len(t.calls) == 2
    out = capsys.readouterr().out
    assert "WARNING" in out and "double charge" in out


def test_gemini_read_timeout_then_stop_is_two_requests_and_succeeds(monkeypatch, capsys, _no_network):
    t = _Transport((None, {}, TimeoutError("read timed out")), _g_words(("Hi", 0.1, 0.2)))
    run = _run_gemini(monkeypatch, t, arm="timing", seconds=1)
    assert run.ok, run.error
    assert len(t.calls) == 2
    assert "WARNING" in capsys.readouterr().out


def test_gemini_connection_errors_before_send_keep_the_existing_retries(monkeypatch, _no_network):
    refused = (None, {}, URLError(ConnectionRefusedError("refused")))
    t = _Transport(*([refused] * (ab.API_MAX_RETRIES + 1)))
    run = _run_gemini(monkeypatch, t, arm="timing", seconds=1)
    assert len(t.calls) == ab.API_MAX_RETRIES + 1
    assert "error" in run.episodes[0]


def test_chunk_cache_records_start_and_end_offsets(monkeypatch, tmp_path, _no_network):
    out_path = str(tmp_path / "api.json")
    t = _Transport(_ok([{"word": "a", "start": 0, "end": 0.2}]), _ok([{"word": "b", "start": 0, "end": 0.2}]))
    run = _run_api(monkeypatch, t, seconds=2, chunk_s=1.0, out_path=out_path)
    assert run.ok, run.error
    chunks = _chunk_records(tmp_path)
    assert [c["start"] for c in chunks] == pytest.approx([0.0, 1.0])
    assert [c["end"] for c in chunks] == pytest.approx([1.0, 2.0])


def test_gemini_chunk_cache_records_start_and_end_offsets(monkeypatch, tmp_path, _no_network):
    out_path = str(tmp_path / "gem.json")
    t = _Transport(_g_words(("a", 0.1, 0.2)), _g_words(("b", 0.1, 0.2)))
    run = _run_gemini(monkeypatch, t, arm="timing", seconds=2, out_path=out_path, chunk_min_s=1.0, chunk_max_s=1.0)
    assert run.ok, run.error
    chunks = _chunk_records(tmp_path)
    assert chunks[0]["start"] == 0.0
    assert all(isinstance(c["start"], (int, float)) and c["end"] > c["start"] for c in chunks)
    assert chunks[1]["start"] == pytest.approx(chunks[0]["end"])


def test_a_changed_silence_plan_misses_cached_chunks_whose_offsets_differ(monkeypatch, tmp_path, _no_network):
    out_path = str(tmp_path / "api.json")
    monkeypatch.setitem(sys.modules, "torch", None)
    monkeypatch.setitem(sys.modules, "numpy", None)
    monkeypatch.setenv("OPENROUTER_API_KEY", API_KEY)
    monkeypatch.setattr(ab, "eng_audio_index", lambda video: 1)
    layouts = {"pieces": [(12.0, 12000), (0.8, 0), (11.2, 12000)]}

    def extract(video, idx, wav):
        _write_tone_gap_wav(wav, layouts["pieces"])
        return True

    monkeypatch.setattr(ab, "extract_wav", extract)
    first = _Transport(
        _ok([{"word": "old0", "start": 0, "end": 0.2}]),
        *[(503, {}, b"down")] * (ab.API_MAX_RETRIES + 1),
    )
    kw = dict(
        transport=first,
        sleep=lambda s: None,
        rng=random.Random(7),
        chunk_s=14.0,
        silence_chunks=True,
        out_path=out_path,
    )
    run1 = ab.run_api(FISH, ["a.mkv"], **kw)
    assert "error" in run1.episodes[0]
    first_chunk = _chunk_records(tmp_path)[0]
    assert first_chunk["start"] == 0.0 and 12.0 <= first_chunk["end"] <= 12.8

    layouts["pieces"] = [(11.2, 12000), (0.8, 0), (12.0, 12000)]  # same length, gap cut 0.8s earlier
    second = _Transport(
        _ok([{"word": "new0", "start": 0, "end": 0.2}]),
        _ok([{"word": "new1", "start": 0, "end": 0.2}]),
    )
    kw["transport"] = second
    run2 = ab.run_api(FISH, ["a.mkv"], **kw)
    assert run2.ok, run2.error
    assert len(second.calls) == 2, "a cached chunk whose offsets differ from the current plan is a miss"
    assert [w["text"] for w in run2.words] == ["new0", "new1"]


# ------------------------------------------------- Round 5: post-upload drops, legacy offsets, early stop


def _g_incomplete(reason="MAX_TOKENS"):
    return (
        200,
        {},
        {
            "candidates": [
                _g_candidate(
                    [{"audioTranscription": {"words": [{"word": "bad", "startOffset": "0.1s", "endOffset": "0.2s"}]}}],
                    finish_reason=reason,
                )
            ]
        },
    )


@pytest.mark.parametrize(
    "cause",
    [
        URLError("Name or service not known"),
        URLError(ConnectionRefusedError("refused")),
        URLError(TimeoutError("connect timed out")),
    ],
)
def test_gemini_presend_urlerror_classes_keep_the_existing_retries(monkeypatch, capsys, _no_network, cause):
    reply = (None, {}, cause)
    t = _Transport(*([reply] * (ab.API_MAX_RETRIES + 1)))
    run = _run_gemini(monkeypatch, t, arm="timing", seconds=1)
    assert len(t.calls) == ab.API_MAX_RETRIES + 1
    assert "error" in run.episodes[0]
    assert "double charge" not in capsys.readouterr().out


@pytest.mark.parametrize(
    "cause",
    [http.client.RemoteDisconnected("remote closed"), ConnectionResetError("reset")],
)
def test_gemini_post_upload_drops_are_ambiguous_and_resent_once(monkeypatch, capsys, _no_network, cause):
    reply = (None, {}, cause)
    t = _Transport(reply, reply)
    run = _run_gemini(monkeypatch, t, arm="timing", seconds=1)
    assert len(t.calls) == 2
    assert "error" in run.episodes[0]
    out = capsys.readouterr().out
    assert "WARNING" in out and "double charge" in out


def test_gemini_ambiguous_errors_share_the_single_resend_budget(monkeypatch, capsys, _no_network):
    t = _Transport(
        (None, {}, TimeoutError("read timed out")),
        (None, {}, http.client.RemoteDisconnected("remote closed")),
    )
    run = _run_gemini(monkeypatch, t, arm="timing", seconds=1)
    assert len(t.calls) == 2
    assert "error" in run.episodes[0]
    out = capsys.readouterr().out
    assert out.count("re-sending once") == 1 and "double charge" in out


def test_gemini_post_upload_drop_then_stop_is_two_requests_and_succeeds(monkeypatch, capsys, _no_network):
    t = _Transport((None, {}, http.client.RemoteDisconnected("remote closed")), _g_words(("Hi", 0.1, 0.2)))
    run = _run_gemini(monkeypatch, t, arm="timing", seconds=1)
    assert run.ok, run.error
    assert len(t.calls) == 2
    assert "WARNING" in capsys.readouterr().out


def test_api_post_upload_drop_is_resent_once_not_five_times(monkeypatch, capsys, _no_network):
    reply = (None, {}, http.client.RemoteDisconnected("remote closed"))
    t = _Transport(reply, reply)
    run = _run_api(monkeypatch, t, seconds=1)
    assert len(t.calls) == 2
    assert "error" in run.episodes[0]
    assert "double charge" in capsys.readouterr().out


def _offsetless_chunk_cache(tmp_path, video, base, *, name=FISH, out_name="api.json", chunk_s=1.0, word="cached"):
    import hashlib
    import re

    out_path = str(tmp_path / out_name)
    slug = re.sub(r"[^A-Za-z0-9._-]+", "_", name)
    cache_path = tmp_path / f"{out_name}.{slug}.jsonl"
    input_key = hashlib.sha256(os.path.abspath(video).encode("utf-8")).hexdigest()
    record = {
        "base": base,
        "chunk_s": chunk_s,
        "kind": "chunk",
        "input": input_key,
        "index": 0,
        "result": {
            "text": word,
            "words": [{"text": word, "start": 0.0, "end": 0.5}],
            "segments": [{"text": word}],
            "timing": "word",
            "unaligned": 0,
        },
    }
    cache_path.write_text(json.dumps(record) + "\n")
    return out_path


def test_offsetless_fixed_mode_chunk_record_is_a_cache_hit(monkeypatch, tmp_path, _no_network):
    video = "Show - S01E01.mkv"
    out_path = _offsetless_chunk_cache(tmp_path, video, ab.API_BASE_DEFAULT, word="cached")
    t = _Transport()  # no replies: any request raises
    run = _run_api(monkeypatch, t, videos=(video,), seconds=1, chunk_s=1.0, out_path=out_path)
    assert t.calls == []
    assert run.ok, run.error
    assert [w["text"] for w in run.words] == ["cached"]


def test_offsetless_silence_mode_chunk_record_is_a_cache_miss(monkeypatch, tmp_path, _no_network):
    video = "Show - S01E01.mkv"
    base = f"{ab.API_BASE_DEFAULT}|chunking=silence|min=0.8|max=1"
    out_path = _offsetless_chunk_cache(tmp_path, video, base, word="old")
    t = _Transport(_ok([{"word": "new", "start": 0, "end": 0.2}]))
    run = _run_api(monkeypatch, t, videos=(video,), seconds=1, chunk_s=1.0, silence_chunks=True, out_path=out_path)
    assert len(t.calls) == 1
    assert [w["text"] for w in run.words] == ["new"]


def test_offsetless_gemini_chunk_record_is_a_cache_miss(monkeypatch, tmp_path, _no_network):
    video = "Show - S01E01.mkv"
    url = f"{ab.GEMINI_BASE}/models/{ab.gemini_model(GEMINI_MODEL)}:generateContent"
    base = f"{url}|arm=timing|chunking=silence|min=0.8|max=1"
    out_path = _offsetless_chunk_cache(tmp_path, video, base, name=f"{GEMINI_MODEL}@timing", out_name="gem.json", word="old")
    t = _Transport(_g_words(("new", 0.1, 0.2)))
    run = _run_gemini(monkeypatch, t, arm="timing", seconds=1, out_path=out_path, chunk_min_s=1.0, chunk_max_s=1.0)
    assert len(t.calls) == 1
    assert [w["text"] for w in run.words] == ["new"]


def test_gemini_stops_the_run_at_the_first_incomplete_chunk_and_keeps_finished_chunks(monkeypatch, capsys, tmp_path, _no_network):
    out_path = str(tmp_path / "gem.json")
    t = _Transport(_g_words(("first", 0.1, 0.2)), _g_incomplete("MAX_TOKENS"))
    run = _run_gemini(
        monkeypatch,
        t,
        videos=("ep1.mkv", "ep2.mkv"),
        arm="timing",
        seconds=2,
        out_path=out_path,
        chunk_min_s=1.0,
        chunk_max_s=1.0,
    )
    assert len(t.calls) == 2, "no request after the first incomplete response"
    assert "MAX_TOKENS" in run.episodes[0]["error"]
    assert run.episodes[1]["error"].startswith("not-run:")
    assert "MAX_TOKENS" in run.incomplete and "ep1.mkv" in run.incomplete and "chunk 1" in run.incomplete
    chunks = _chunk_records(tmp_path)
    assert len(chunks) == 1 and chunks[0]["result"]["words"][0]["text"] == "first"
    out = capsys.readouterr().out
    assert "MAX_TOKENS" in out and "ep1.mkv" in out and "chunk 1" in out


def test_gemini_incomplete_response_exits_nonzero_naming_reason_episode_and_chunk(monkeypatch, capsys, tmp_path, _no_network):
    t = _Transport(_g_words(("first", 0.1, 0.2)), _g_incomplete("MAX_TOKENS"))
    real = ab.run_gemini

    def fake_run_gemini(n, v, **kw):
        return _run_gemini(monkeypatch, t, videos=v, seconds=2, name=n, runner=real, **kw)

    monkeypatch.setattr(ab, "run_gemini", fake_run_gemini)
    report = tmp_path / "r.json"
    rc = ab.main(
        [
            "ep1.mkv",
            "--models",
            GEMINI_MODEL,
            "--gemini-chunk-min-s",
            "1",
            "--gemini-chunk-max-s",
            "1",
            "--out",
            str(report),
        ]
    )
    assert rc != 0
    assert report.exists()
    seen = capsys.readouterr()
    text = seen.out + seen.err
    assert "MAX_TOKENS" in text and "ep1.mkv" in text and "chunk 1" in text


# ------------------------------------------ MOSS-Transcribe-Diarize entrant (moss:<model>)
# No test reaches the network: every one runs a scripted transport, and urlopen itself is made to fail (_no_network).

MOSS = "moss:OpenMOSS-Team/MOSS-Transcribe-Diarize"
MOSS_CANON_0 = "[0.10][S01]Hello there[0.40][0.50][S02]General Kenobi[0.90]"
MOSS_CANON_1 = "[0.10][S01]You are bold[0.50]"


def _ok_moss(text):
    return (200, {}, {"text": text})


def _run_moss(monkeypatch, transport, **kw):
    monkeypatch.delenv("MOSS_API_KEY", raising=False)  # the local-server case sends no key
    kw.setdefault("name", MOSS)
    return _run_api(monkeypatch, transport, runner=ab.run_moss, **kw)


def test_moss_names_route_to_moss_even_when_the_model_looks_like_whisper(monkeypatch):
    def fake_run_moss(name, videos, **kw):
        run = ab.MossRun(name)
        run.error = "stub"
        return run

    monkeypatch.setattr(ab, "run_moss", fake_run_moss)
    entry = ab.run_entrant("moss:openai/whisper-large-v3", ["x.mkv"], "int8", "/models", "cuda")
    assert entry["family"] == "moss-transcribe-diarize"
    assert ab.is_moss_name("moss:openai/whisper-large-v3")
    assert not ab.is_api_name("moss:openai/whisper-large-v3")
    assert ab.moss_model(MOSS) == "OpenMOSS-Team/MOSS-Transcribe-Diarize"  # only the prefix is removed


def test_moss_run_is_an_api_run_shape_with_its_own_family_label():
    run = ab.MossRun(MOSS)
    assert isinstance(run, ab.ApiRun)
    assert run.family == "moss-transcribe-diarize"


def test_parse_moss_uses_verbose_json_segments_with_speaker_keys():
    doc = {
        "text": "Welcome everyone To the show",
        "segments": [
            {"start": 0.48, "end": 1.66, "text": "Welcome everyone", "speaker": "S01"},
            {"start": 12.26, "end": 13.90, "text": "To the show", "speaker": "S02"},
        ],
    }
    out = ab.parse_moss_response(doc, 10.0)
    assert out["timing"] == "segment" and out["unaligned"] == 0
    assert out["text"] == "Welcome everyone To the show"
    assert [(s["text"], s["speaker"]) for s in out["segments"]] == [("Welcome everyone", "S01"), ("To the show", "S02")]
    assert [s["start"] for s in out["segments"]] == pytest.approx([10.48, 22.26])
    assert [s["end"] for s in out["segments"]] == pytest.approx([11.66, 23.90])


def test_parse_moss_reads_canonical_text_spans():
    out = ab.parse_moss_response({"text": "[0.48][S01]Welcome everyone[1.66][12.26][S02]To the show[13.90]"}, 0.0)
    assert out["timing"] == "segment" and out["unaligned"] == 0
    assert out["text"] == "Welcome everyone To the show"  # tags and timestamps are not words
    assert [(s["text"], s["speaker"], s["start"], s["end"]) for s in out["segments"]] == [
        ("Welcome everyone", "S01", 0.48, 1.66),
        ("To the show", "S02", 12.26, 13.90),
    ]


def test_parse_moss_handles_missing_tag_unclosed_backwards_and_unreadable(monkeypatch, capsys, _no_network):
    text = "\n".join(
        [
            "[0.50]untagged hello[1.00]",  # no speaker tag: times still count, no speaker key
            "[2.00][S01]trailing words",  # unclosed: text kept, no times
            "[5.00][S02]backwards[4.00]",  # end before start: text kept untimed
            "just some words no markers",  # unreadable: dropped, counted, logged
        ]
    )
    out = ab.parse_moss_response({"text": text}, 0.0)
    assert out["timing"] == "segment"  # the one timed span still sets the timing
    assert out["segments"][0] == {"text": "untagged hello", "start": 0.5, "end": 1.0}
    assert out["segments"][1] == {"text": "trailing words", "speaker": "S01"}
    assert out["segments"][1]["text"] == "trailing words" and "start" not in out["segments"][1]
    assert out["segments"][2]["text"] == "backwards" and "start" not in out["segments"][2]
    assert len(out["segments"]) == 3  # the unreadable line yields no segment
    # trailing words (2) + backwards (1) + the unreadable line's words (5): none can become cues
    assert out["unaligned"] == 2 + 1 + 5
    assert out["unreadable"] == 1
    logged = capsys.readouterr().out
    assert "unclosed" in logged and "backwards" in logged and "unreadable" in logged


def test_moss_speaker_tags_and_timestamps_never_reach_scoring():
    assert ab.normalise_words("[S01] hello") == ["hello"]
    assert ab.wer("hello there", "[0.48][S01]hello there[1.66]") == 0.0


def test_run_moss_emits_speaker_turns_and_chunk_spans_like_granite(monkeypatch, _no_network):
    t = _Transport(_ok_moss(MOSS_CANON_0), _ok_moss(MOSS_CANON_1))
    run = _run_moss(monkeypatch, t, seconds=2)
    assert run.ok, run.error
    (call,) = t.calls[:1]
    assert call["url"] == "http://localhost:8000/audio/transcriptions"
    assert "Authorization" not in call["headers"]  # no key configured: a local server needs none
    form = t.form(0)
    assert form["model"] == b"OpenMOSS-Team/MOSS-Transcribe-Diarize"
    assert form["response_format"] == b"verbose_json"
    assert form["max_new_tokens"] == str(ab.MOSS_MAX_NEW_TOKENS_DEFAULT).encode()
    ep = run.episodes[0]
    assert "error" not in ep and ep["timing"] == "segment"
    assert ep["text"] == "Hello there General Kenobi You are bold"
    assert run.words == []  # canonical spans carry no word timings
    assert ep["chunks"] == [{"start": 0.0, "end": 1.0}, {"start": 1.0, "end": 2.0}]
    assert [(s["speaker"], s["chunk"]) for s in ep["speakers"]] == [("S01", 0), ("S02", 0), ("S01", 1)]
    first = ep["speakers"][0]
    assert first["text"] == "Hello there" and first["start"] == pytest.approx(0.10) and first["end"] == pytest.approx(0.40)
    assert first["chunk_start"] == 0.0 and first["chunk_end"] == 1.0
    last = ep["speakers"][-1]
    assert last["start"] == pytest.approx(1.10) and last["end"] == pytest.approx(1.50)
    assert last["chunk_start"] == 1.0 and last["chunk_end"] == 2.0


def test_run_moss_without_speaker_tags_still_emits_chunks_and_empty_speakers(monkeypatch, _no_network):
    # K1: a response with no [Sxx] tags (the supported missing-tag case) still gives #134 the per-chunk
    # spans, with an empty turn list -- not an episode with no chunks key at all.
    run = _run_moss(monkeypatch, _Transport(_ok_moss("[0.10]Hello there[0.40]")), seconds=1)
    ep = run.episodes[0]
    assert "error" not in ep, ep.get("error")
    assert ep["chunks"] == [{"start": 0.0, "end": 1.0}]
    assert ep["speakers"] == []


def test_parse_moss_all_unreadable_yields_no_text_and_no_segments():
    # K2: with no valid span, the raw unreadable lines must not become the segment or WER text.
    out = ab.parse_moss_response({"text": "just some words no markers"}, 0.0)
    assert out["segments"] == [] and out["text"] == ""
    assert ab.normalise_words(out["text"]) == []
    assert out["unreadable"] == 1


def test_run_moss_marks_a_fully_unreadable_chunk_empty_not_verbatim(monkeypatch, _no_network):
    # K2 end to end: the skipped line never reaches the episode text, so the chunk reads as empty.
    run = _run_moss(monkeypatch, _Transport(_ok_moss("just some words no markers")), seconds=1)
    ep = run.episodes[0]
    assert ep["error"] == "empty-transcript" and ep["text"] == ""


def test_run_moss_carries_the_unreadable_line_count_into_the_episode(monkeypatch, _no_network):
    # N1: the parser's unreadable count is preserved on the episode, next to unaligned_words.
    run = _run_moss(monkeypatch, _Transport(_ok_moss("[0.10][S01]Hello there[0.40]\njust some words no markers")), seconds=1)
    ep = run.episodes[0]
    assert "error" not in ep, ep.get("error")
    assert ep["unreadable_lines"] == 1
    assert ep["unaligned_words"] == 5  # the skipped line's words still cannot become cues


def test_run_entrant_totals_moss_unreadable_lines_next_to_unaligned(monkeypatch):
    # N1 at entry level: the report totals unreadable lines the way it totals unaligned words.
    def fake(name, videos, **kw):
        run = ab.MossRun(name)
        run.episodes = [
            {"episode": "a.mkv", "timing": "segment", "unreadable_lines": 1, "unaligned_words": 5},
            {"episode": "b.mkv", "timing": "segment", "unreadable_lines": 2, "unaligned_words": 0},
        ]
        return run

    monkeypatch.setattr(ab, "run_moss", fake)
    entry = ab.run_entrant(MOSS, ["a.mkv", "b.mkv"], "int8", "/m", "cuda")
    assert entry["unreadable_lines"] == 3 and entry["unaligned_words"] == 5


def test_run_moss_sends_bearer_and_redacts_the_key(monkeypatch, _no_network):
    monkeypatch.setenv("MOSS_API_KEY", API_KEY)
    down = [(503, {}, {"error": {"message": "down"}})] * (ab.API_MAX_RETRIES + 1)
    t = _Transport(*down)
    run = _run_api(monkeypatch, t, runner=ab.run_moss, name=MOSS, seconds=1, sleeps=[])
    assert t.calls[0]["headers"]["Authorization"] == f"Bearer {API_KEY}"
    err = run.episodes[0]["error"]
    assert err.startswith("chunk 0:") and API_KEY not in err


def test_request_builders_read_the_key_from_the_named_env_var(monkeypatch, tmp_path, _no_network):
    # Round 4 (CodeQL): the shared runner passes the env var NAME, never the value; each builder reads the value
    # where the Authorization header is built, so no variable holding the secret reaches a print.
    monkeypatch.setenv("TEST_ROUND4_API_KEY", API_KEY)
    monkeypatch.setenv("TEST_ROUND4_MOSS_KEY", API_KEY)
    wav = tmp_path / "chunk.wav"
    wav.write_bytes(b"RIFF" + b"\0" * 64)
    t_api = _Transport(_ok([{"word": "Hi", "start": 0, "end": 0.2}]))
    ab.api_request_chunk(
        "http://127.0.0.1:9/audio/transcriptions",
        "m",
        "TEST_ROUND4_API_KEY",
        str(wav),
        "verbose_json",
        transport=t_api,
        sleep=lambda s: None,
        rng=random.Random(7),
        log=lambda m: None,
    )
    assert t_api.calls[0]["headers"]["Authorization"] == f"Bearer {API_KEY}"
    t_moss = _Transport(_ok_moss(MOSS_CANON_0))
    ab.moss_request_chunk(
        "http://127.0.0.1:9/audio/transcriptions",
        "m",
        "TEST_ROUND4_MOSS_KEY",
        str(wav),
        "json",
        max_new_tokens=ab.MOSS_MAX_NEW_TOKENS_DEFAULT,
        transport=t_moss,
        sleep=lambda s: None,
        rng=random.Random(7),
        log=lambda m: None,
        timeout=ab.API_TIMEOUT_S,
    )
    assert t_moss.calls[0]["headers"]["Authorization"] == f"Bearer {API_KEY}"
    monkeypatch.delenv("TEST_ROUND4_MOSS_KEY")  # a local server takes no key: no header at all
    t_bare = _Transport(_ok_moss(MOSS_CANON_0))
    ab.moss_request_chunk(
        "http://127.0.0.1:9/audio/transcriptions",
        "m",
        "TEST_ROUND4_MOSS_KEY",
        str(wav),
        "json",
        max_new_tokens=ab.MOSS_MAX_NEW_TOKENS_DEFAULT,
        transport=t_bare,
        sleep=lambda s: None,
        rng=random.Random(7),
        log=lambda m: None,
        timeout=ab.API_TIMEOUT_S,
    )
    assert "Authorization" not in t_bare.calls[0]["headers"]


def test_no_log_line_error_or_report_contains_the_key_value(monkeypatch, tmp_path, capsys, _no_network):
    # Round 4 (CodeQL): even against a server that echoes the secret in auth and chunk errors, the value must
    # appear nowhere in stdout, the entrant/report errors, or the persisted episode JSONL.
    secret = "sk-test-NEVER-LOG-9f8e7d6c5b4a"
    cases = (
        ("OPENROUTER_API_KEY", ab.run_api, FISH, {"api_key_env": "OPENROUTER_API_KEY", "chunk_s": 1.0}),
        ("MOSS_API_KEY", ab.run_moss, MOSS, {"moss_key_env": "MOSS_API_KEY"}),
    )
    for env_var, runner, name, extra in cases:
        monkeypatch.setenv(env_var, secret)
        _local_audio(monkeypatch, seconds=1)
        echo = {"error": {"message": f"boom {secret}"}}
        down = [(503, {}, echo)] * (ab.API_MAX_RETRIES + 1)
        run = runner(
            name,
            ["a.mkv"],
            out_path=str(tmp_path / f"{env_var}.chunks.json"),
            transport=_Transport(*down),
            sleep=lambda s: None,
            rng=random.Random(7),
            **extra,
        )
        ep = run.episodes[0]
        assert ep["error"].startswith("chunk 0:") and secret not in ep["error"]
        assert secret not in capsys.readouterr().out
        jsonls = list(tmp_path.glob("*.jsonl"))
        assert jsonls, "the failed episode must still be persisted for resume"
        assert all(secret not in p.read_text(encoding="utf-8") for p in jsonls)
        for p in jsonls:
            p.unlink()
        denied = _Transport((401, {}, {"error": {"message": f"no entry {secret}"}}))
        run = runner(
            name,
            ["b.mkv"],
            out_path=str(tmp_path / f"{env_var}.auth.json"),
            transport=denied,
            sleep=lambda s: None,
            rng=random.Random(7),
            **extra,
        )
        assert not run.ok and secret not in (run.error or "")
        entry = {"model": "probe", "verdict": "did not load", "error": run.error, "episodes": run.episodes}
        assert secret not in json.dumps(entry)
        ab.print_verdict({"entrants": [entry]})
        assert secret not in capsys.readouterr().out


def test_key_lines_name_the_flag_never_the_env_var_name(monkeypatch, tmp_path, capsys, _no_network):
    # Round 5 (CodeQL): the env var NAME must not be interpolated into logged or reported text -- the missing-key
    # error names the CLI flag with fixed wording, and the POST line carries a fixed `key from environment` note.
    # The NAME is read only where the key itself is read (the has_key check, the request builders).
    run = _run_api(monkeypatch, _Transport(), runner=ab.run_api, name=FISH, seconds=1, api_key_env="TEST_R5_API")
    assert run.error == "the API key environment variable named by --api-key-env is unset or empty"
    assert "TEST_R5_API" not in run.error
    assert "TEST_R5_API" not in capsys.readouterr().out

    monkeypatch.setenv("TEST_R5_API", API_KEY)
    run = _run_api(
        monkeypatch,
        _Transport(_ok([{"word": "Hi", "start": 0.1, "end": 0.3}])),
        runner=ab.run_api,
        name=FISH,
        seconds=1,
        api_key_env="TEST_R5_API",
    )
    assert run.ok, run.error
    out = capsys.readouterr().out
    assert "key from environment" in out and "TEST_R5_API" not in out

    monkeypatch.delenv("TEST_R5_MOSS", raising=False)
    run = _run_moss(monkeypatch, _Transport(_ok_moss(MOSS_CANON_0)), seconds=1, moss_key_env="TEST_R5_MOSS")
    assert run.ok, run.error
    out = capsys.readouterr().out
    assert "no key" in out and "TEST_R5_MOSS" not in out

    monkeypatch.setenv("TEST_R5_MOSS", API_KEY)
    run = _run_moss(monkeypatch, _Transport(_ok_moss(MOSS_CANON_0)), seconds=1, moss_key_env="TEST_R5_MOSS")
    assert run.ok, run.error
    out = capsys.readouterr().out
    assert "key from environment" in out and "TEST_R5_MOSS" not in out


def test_moss_verbose_json_refusal_falls_back_to_canonical_text(monkeypatch, capsys, _no_network):
    t = _Transport(
        (400, {}, {"error": {"code": 400, "message": "verbose_json is not supported"}}),
        _ok_moss(MOSS_CANON_0),
        _ok_moss(MOSS_CANON_1),
    )
    run = _run_moss(monkeypatch, t, seconds=2)
    ep = run.episodes[0]
    assert "error" not in ep and ep["timing"] == "segment"
    assert [(s["speaker"], s["chunk"]) for s in ep["speakers"]] == [("S01", 0), ("S02", 0), ("S01", 1)]
    assert [t.form(i)["response_format"] for i in (0, 1, 2)] == [b"verbose_json", b"json", b"json"]
    assert "verbose_json" in capsys.readouterr().out  # the downgrade is logged


def test_moss_failed_chunk_names_the_chunk_and_caches_finished_ones(monkeypatch, tmp_path, _no_network):
    out_path = str(tmp_path / "m.json")
    down = [(503, {}, {"error": {"message": "down"}})] * (ab.API_MAX_RETRIES + 1)
    t1 = _Transport(_ok_moss(MOSS_CANON_0), *down)
    run1 = _run_moss(monkeypatch, t1, seconds=2, out_path=out_path, sleeps=[])
    assert run1.episodes[0]["error"].startswith("chunk 1:")
    t2 = _Transport(_ok_moss(MOSS_CANON_1))
    run2 = _run_moss(monkeypatch, t2, seconds=2, out_path=out_path)
    assert len(t2.calls) == 1  # chunk 0 came from the cache
    ep = run2.episodes[0]
    assert "error" not in ep and ep["text"] == "Hello there General Kenobi You are bold"


def test_moss_cache_records_do_not_reuse_api_records(monkeypatch, tmp_path, _no_network):
    out_path = str(tmp_path / "m.json")
    api_t = _Transport(_ok([{"word": "A", "start": 0, "end": 0.2}]))
    _run_api(monkeypatch, api_t, seconds=1, out_path=out_path)
    moss_t = _Transport(_ok_moss(MOSS_CANON_0))
    run = _run_moss(monkeypatch, moss_t, seconds=1, out_path=out_path)
    assert run.ok and len(moss_t.calls) == 1  # the api: chunk is not a hit for moss:
    bases = {json.loads(line)["base"] for path in tmp_path.glob("*.jsonl") for line in path.read_text().splitlines()}
    assert any("parser=moss" in b for b in bases)


def test_run_entrant_labels_moss_with_chunk_and_token_budget(monkeypatch):
    seen = []

    def fake(name, videos, **kw):
        seen.append(kw)
        run = ab.MossRun(name)
        run.moss_chunk_s = kw.get("chunk_s") or ab.MOSS_CHUNK_S_DEFAULT
        run.moss_max_new_tokens = kw.get("max_new_tokens") or ab.MOSS_MAX_NEW_TOKENS_DEFAULT
        run.episodes = [{"episode": "e.mkv", "timing": "segment"}]
        return run

    monkeypatch.setattr(ab, "run_moss", fake)
    entry = ab.run_entrant(MOSS, ["e.mkv"], "int8", "/m", "cuda", moss_chunk_s=600.0, moss_max_new_tokens=4096)
    assert entry["model"] == f"{MOSS} (chunk=600s, max_new_tokens=4096)"
    assert entry["family"] == "moss-transcribe-diarize"
    assert entry["timing_source"] == "segment"
    assert entry["speaker_id_scope"] == "per-chunk"
    assert entry["moss_chunk_s"] == 600.0 and entry["moss_max_new_tokens"] == 4096
    assert seen[0]["moss_base"] is None and seen[0]["moss_key_env"] is None


def test_moss_defaults_are_logged_and_the_window_is_capped(monkeypatch, capsys, _no_network):
    run = _run_moss(monkeypatch, _Transport(_ok_moss(MOSS_CANON_0)), seconds=1, chunk_s=None)
    assert run.ok, run.error
    out = capsys.readouterr().out
    assert "--moss-base unset" in out and "--moss-chunk-s unset" in out and "--moss-max-new-tokens unset" in out
    assert ab.MOSS_CHUNK_S_DEFAULT == 600.0 <= ab.API_MAX_CHUNK_S  # inside the multipart cap
    bad = _run_moss(monkeypatch, _Transport(), seconds=1, chunk_s=1000.0)
    assert "outside 1.." in bad.error and bad.episodes == []
    bad_tokens = _run_moss(monkeypatch, _Transport(), seconds=1, max_new_tokens=0)
    assert bad_tokens.error == "--moss-max-new-tokens 0 must be positive"


def test_moss_is_a_non_gpu_entrant_with_its_own_family():
    assert ab._is_non_gpu_entrant(MOSS)
    assert ab._entrant_family(MOSS) == "moss-transcribe-diarize"


def test_a_moss_only_run_never_imports_generate_or_torch(monkeypatch, tmp_path, _no_network):
    monkeypatch.setitem(sys.modules, "generate", None)  # `import generate` would raise ImportError
    monkeypatch.setitem(sys.modules, "faster_whisper", None)
    monkeypatch.setitem(sys.modules, "torch", None)
    _local_audio(monkeypatch, seconds=1)
    real = ab.run_moss
    monkeypatch.setattr(ab, "run_moss", lambda n, v, **kw: _run_api(monkeypatch, _Transport(), runner=real, **kw))
    out = tmp_path / "r.json"
    argv = ["e1.mkv", "--models", MOSS, "--moss-chunk-s", "1", "--out", str(out)]
    assert ab.main(argv) == 0


def test_print_verdict_says_moss_speaker_ids_reset_per_chunk(capsys):
    moss = {**_verdict_entry(MOSS), "family": "moss-transcribe-diarize", "timing_source": "segment"}
    ab.print_verdict(ab.shape_report([moss], {}))
    out = capsys.readouterr().out
    assert "segment timings" in out and "speaker" in out and "per chunk" in out


def test_cli_logs_the_moss_defaults(monkeypatch, capsys):
    monkeypatch.setattr(ab, "run_entrant", lambda *a, **k: {"model": "x", "episodes": [], "verdict": "did not load"})
    monkeypatch.setattr(ab, "shape_report", lambda e, p: {"entrants": e})
    monkeypatch.setattr(ab, "pairwise_agreement", lambda e: {})
    monkeypatch.setattr(ab, "print_verdict", lambda r: None)
    monkeypatch.setattr(ab, "score_against_references", lambda e, r: None)
    assert ab.main(["e.mkv", "--models", MOSS]) == 0
    out = capsys.readouterr().out
    assert "--moss-base not given: using the default" in out


# ------------------------------------------------- Gemini repetition loop (issue #140)

LOOP_WORD = "Forever"


def _g_loop_lines():
    # The failure shape: every line twice, then one word repeated to the end.
    return [
        "The sky is burning.",
        "The sky is burning.",
        "Hold the line.",
        "Hold the line.",
        *([LOOP_WORD] * 10),
    ]


def _g_loop_doc(lines, finish_reason="MAX_TOKENS", tokens=792):
    doc = {
        "candidates": [
            {
                "finishReason": finish_reason,
                "content": {"parts": [{"text": "\n".join(lines)}]},
            }
        ],
    }
    if tokens is not None:
        doc["usageMetadata"] = {"promptTokenCount": 12, "candidatesTokenCount": tokens}
    return doc


def test_find_gemini_repetition_detects_doubled_lines_then_a_repeated_word():
    found = ab.find_gemini_repetition("\n".join(_g_loop_lines()))
    assert found == (LOOP_WORD, 10)


def test_find_gemini_repetition_ignores_doubled_lines():
    assert ab.find_gemini_repetition("Hold the line.\nHold the line.\nOnward.\nOnward.") is None


def test_parse_gemini_response_names_a_max_tokens_repetition_loop():
    doc = _g_loop_doc(_g_loop_lines())
    with pytest.raises(ab.GeminiRepetitionLoop, match="repetition loop"):
        ab.parse_gemini_response(doc, 0.0)
    try:
        ab.parse_gemini_response(doc, 0.0)
    except ab.GeminiRepetitionLoop as e:
        assert isinstance(e, ab.ApiIncompleteResponse)
        assert str(e) == (f"repetition loop: {LOOP_WORD} repeated 10 times (finishReason MAX_TOKENS, 792 output tokens)")
    else:  # pragma: no cover
        raise AssertionError("expected GeminiRepetitionLoop")


def test_parse_gemini_response_genuine_max_tokens_keeps_the_old_message():
    doc = _g_loop_doc(["a normal line of dialogue.", "another normal line."])
    with pytest.raises(ab.ApiIncompleteResponse) as exc:
        ab.parse_gemini_response(doc, 0.0)
    assert not isinstance(exc.value, ab.GeminiRepetitionLoop)
    assert str(exc.value) == "Gemini finishReason MAX_TOKENS: chunk is incomplete"


def test_parse_gemini_response_stop_with_repeated_lines_parses_fine():
    # A chant on a normally finished chunk is speech, not a loop: STOP never raises.
    lines = ["Forever"] * 6
    ok = ab.parse_gemini_response(_g_loop_doc(lines, finish_reason="STOP"), 0.0)
    assert ok["text"] == "\n".join(lines)
    ok2 = ab.parse_gemini_response(
        _g_loop_doc(["Hold the line.", "Hold the line.", "Onward.", "Onward."], finish_reason="STOP"),
        0.0,
    )
    assert ok2["text"] == "Hold the line.\nHold the line.\nOnward.\nOnward."


def test_parse_gemini_response_max_tokens_repeated_lines_raise_the_loop():
    with pytest.raises(ab.GeminiRepetitionLoop, match="repetition loop: Forever repeated 6 times"):
        ab.parse_gemini_response(_g_loop_doc(["Forever"] * 6), 0.0)


def _spy_chunk_wav(monkeypatch, seen):
    orig = ab.chunk_wav

    def spy(wav, chunk_s, out_dir, *, min_s=None, gap_s=0.5):
        res = orig(wav, chunk_s, out_dir, min_s=min_s, gap_s=gap_s)
        seen["offsets"] = [off for off, _ in res]
        return res

    monkeypatch.setattr(ab, "chunk_wav", spy)


def _g_retry_words(*parts):
    # A STOP doc with one part per word-group, so the retry carries separately trimmable segments."
    return (
        200,
        {},
        {
            "candidates": [
                {
                    "finishReason": "STOP",
                    "content": {
                        "parts": [
                            {
                                "audioTranscription": {
                                    "words": [
                                        {
                                            "word": word,
                                            "startOffset": f"{start:.3f}s",
                                            "endOffset": f"{end:.3f}s",
                                        }
                                        for word, start, end in words
                                    ]
                                }
                            }
                            for words in parts
                        ]
                    },
                }
            ]
        },
    )


def test_gemini_loop_retry_succeeds_and_caches_under_its_own_key(monkeypatch, tmp_path, _no_network, capsys):
    seen = {}
    _spy_chunk_wav(monkeypatch, seen)
    out_path = str(tmp_path / "gem.json")
    loop = (200, {}, _g_loop_doc(_g_loop_lines()))
    t = _Transport(
        _g_words(("Hi", 0.1, 0.2)),
        loop,
        # The shifted retry re-reads chunk 0's tail: "Hi" at 0.5 s is already transcribed.
        _g_retry_words([("Hi", 0.5, 0.6)], [("Again", 2.5, 2.6)]),
    )
    run = _run_gemini(monkeypatch, t, arm="timing", seconds=3, out_path=out_path, chunk_min_s=1.0, chunk_max_s=2.0)
    assert run.ok, run.episodes
    assert "error" not in run.episodes[0]
    assert len(t.calls) == 3, "chunk 0, the looping chunk 1, and exactly one retry"
    out = capsys.readouterr().out
    assert "repetition loop" in out and "retry" in out.lower()
    offsets = seen["offsets"]
    assert len(offsets) == 2
    retry_start = max(0.0, offsets[1] - ab.GEMINI_LOOP_RETRY_SHIFT_S)
    recs = [r for r in _chunk_records(tmp_path) if r.get("index") == 1]
    assert len(recs) == 1, "the failed boundary is never cached; only the retry lands"
    assert recs[0]["start"] == pytest.approx(retry_start)
    assert recs[0]["end"] == pytest.approx(3.0)
    assert recs[0]["start"] != pytest.approx(offsets[1])
    # The overlap is trimmed: chunk 0's "Hi" appears once in the merged episode.
    assert run.episodes[0]["text"] == "Hi Again"
    assert [w["text"] for w in run.words] == ["Hi", "Again"]
    # The original looping response is captured before the retry, win or lose.
    files = list((tmp_path / "failed").glob("*.json"))
    assert len(files) == 1
    assert "Forever" in files[0].read_text()


def test_gemini_loop_retry_that_also_loops_fails_with_the_loop_message(monkeypatch, tmp_path, _no_network):
    out_path = str(tmp_path / "gem.json")
    loop = (200, {}, _g_loop_doc(_g_loop_lines()))
    loop2 = (200, {}, _g_loop_doc(_g_loop_lines()))
    t = _Transport(_g_words(("Hi", 0.1, 0.2)), loop, loop2)
    run = _run_gemini(monkeypatch, t, arm="timing", seconds=3, out_path=out_path, chunk_min_s=1.0, chunk_max_s=2.0)
    ep = run.episodes[0]
    assert "repetition loop" in ep["error"] and "MAX_TOKENS" in ep["error"]
    assert len(t.calls) == 3, "chunk 0 ok, chunk 1 loops, the loop retries once, then gives up"
    assert len(list((tmp_path / "failed").glob("*.json"))) == 1, "only the original looping response is captured"
    assert [r.get("index") for r in _chunk_records(tmp_path)] == [0], "only the good chunk is cached"


def test_gemini_loop_on_vocab_arm_fails_without_retry(monkeypatch, tmp_path, _no_network, capsys):
    # The text-only arm has no timestamps to trim an overlap, and the Transcribe docs
    # document no sampling knob for the request, so a loop fails instead of retrying.
    out_path = str(tmp_path / "gem.json")
    loop = (200, {}, _g_loop_doc(_g_loop_lines()))
    t = _Transport(loop)
    run = _run_gemini(
        monkeypatch, t, arm="vocab", glossaries=str(tmp_path), seconds=1, out_path=out_path, chunk_min_s=1.0, chunk_max_s=2.0
    )
    ep = run.episodes[0]
    assert "repetition loop" in ep["error"] and "MAX_TOKENS" in ep["error"]
    assert len(t.calls) == 1, "no retry without timestamps to trim the overlap"
    assert "no retry" in capsys.readouterr().out
    assert len(list((tmp_path / "failed").glob("*.json"))) == 1


def _g_retry_one_part(words, speaker=None):
    # One part covering the whole retry audio: the normal Gemini response shape.
    tx = {"words": [{"word": word, "startOffset": f"{start:.3f}s", "endOffset": f"{end:.3f}s"} for word, start, end in words]}
    if speaker:
        tx["speakerLabel"] = speaker
    return (
        200,
        {},
        {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"audioTranscription": tx}]}}]},
    )


def test_trim_gemini_retry_clips_a_straddling_segment_from_the_kept_words():
    res = ab._trim_gemini_retry_to_chunk(
        {
            "text": "old new",
            "words": [
                {"text": "old", "start": 0.5, "end": 0.9},
                {"text": "new", "start": 2.5, "end": 2.9},
            ],
            "segments": [{"text": "old new", "start": 0.5, "end": 2.9, "speaker": "S1"}],
        },
        2.0,
    )
    assert res["text"] == "new"
    assert [w["text"] for w in res["words"]] == ["new"]
    assert len(res["segments"]) == 1
    seg = res["segments"][0]
    assert seg["text"] == "new"
    assert seg["start"] == 2.5
    assert seg["end"] == 2.9
    assert seg["speaker"] == "S1"


def test_trim_gemini_retry_keeps_multi_segment_mix_and_speaker_ids():
    res = ab._trim_gemini_retry_to_chunk(
        {
            "text": "gone gone two mid late",
            "words": [
                {"text": "gone", "start": 0.4, "end": 0.6, "speaker": "S1"},
                {"text": "gone", "start": 0.7, "end": 0.9, "speaker": "S1"},
                # A word that straddles the offset is dropped unless its start is >= the offset.
                {"text": "two", "start": 1.8, "end": 2.1, "speaker": "S1"},
                {"text": "mid", "start": 2.1, "end": 2.4, "speaker": "S1"},
                {"text": "late", "start": 3.0, "end": 3.4, "speaker": "S2"},
            ],
            "segments": [
                {"text": "gone gone", "start": 0.4, "end": 0.9, "speaker": "S1"},
                {"text": "two mid", "start": 1.8, "end": 2.4, "speaker": "S1"},
                {"text": "late", "start": 3.0, "end": 3.4, "speaker": "S2"},
            ],
        },
        2.0,
    )
    assert res["text"] == "mid late"
    assert [w["text"] for w in res["words"]] == ["mid", "late"]
    assert [s["text"] for s in res["segments"]] == ["mid", "late"]
    assert [s["start"] for s in res["segments"]] == [2.1, 3.0]
    assert [s["end"] for s in res["segments"]] == [2.4, 3.4]
    assert [s["speaker"] for s in res["segments"]] == ["S1", "S2"]


def test_gemini_loop_retry_with_one_part_keeps_the_tail_as_text(monkeypatch, tmp_path, _no_network):
    out_path = str(tmp_path / "gem.json")
    loop = (200, {}, _g_loop_doc(_g_loop_lines()))
    t = _Transport(
        _g_words(("Hi", 0.1, 0.2)),
        loop,
        _g_retry_one_part([("Hi", 0.5, 0.6), ("Again", 2.5, 2.6)], speaker="S1"),
    )
    run = _run_gemini(monkeypatch, t, arm="timing", seconds=3, out_path=out_path, chunk_min_s=1.0, chunk_max_s=2.0)
    assert run.ok, run.episodes
    assert "error" not in run.episodes[0]
    assert run.episodes[0]["text"] == "Hi Again"
    assert [w["text"] for w in run.words] == ["Hi", "Again"]
    assert [s["text"] for s in run.segments if s.get("speaker") == "S1"] == ["Again"]


def test_gemini_loop_retry_with_no_words_after_the_boundary_keeps_the_loop_error(monkeypatch, tmp_path, _no_network):
    out_path = str(tmp_path / "gem.json")
    loop = (200, {}, _g_loop_doc(_g_loop_lines()))
    t = _Transport(
        _g_words(("Hi", 0.1, 0.2)),
        loop,
        _g_retry_one_part([("Hi", 0.5, 0.6)], speaker="S1"),
    )
    run = _run_gemini(monkeypatch, t, arm="timing", seconds=3, out_path=out_path, chunk_min_s=1.0, chunk_max_s=2.0)
    ep = run.episodes[0]
    assert "repetition loop" in ep["error"]
    assert len(t.calls) == 3, "chunk 0, chunk 1 loop, one retry"
    assert [r.get("index") for r in _chunk_records(tmp_path)] == [0], "the empty retry is not cached"
    assert len(list((tmp_path / "failed").glob("*.json"))) == 1


# ------------------------------------------------------------------ Fish Transcribe 2 Pro entrant

FISH_DIRECT = "fish:transcribe-2-pro"
FISH_OPENROUTER = "fish:fish-audio/transcribe-2-pro:free"


def _fish_ok(words=None, segments=None, text="Hello there.", **extra):
    body = {"text": text, "duration": 1.0, "language": "English", "language_code": "en", "request_id": "req-1"}
    if words is not None:
        body["words"] = words
    if segments is not None:
        body["segments"] = segments
    body.update(extra)
    return (200, {}, body)


def _run_fish(monkeypatch, transport, videos=("Show - S01E01.mkv",), seconds=1, sleeps=None, **kw):
    _local_audio(monkeypatch, seconds=seconds)
    monkeypatch.setitem(sys.modules, "torch", None)
    monkeypatch.setitem(sys.modules, "numpy", None)
    monkeypatch.setenv("FISH_API_KEY", API_KEY)
    monkeypatch.setenv("OPENROUTER_API_KEY", API_KEY)
    kw.setdefault("chunk_s", 1.0)
    sleeps = sleeps if sleeps is not None else []
    runner = kw.pop("runner", None) or ab.run_fish
    return runner(
        kw.pop("name", FISH_OPENROUTER),
        list(videos),
        transport=transport,
        sleep=sleeps.append,
        rng=random.Random(7),
        **kw,
    )


@pytest.mark.parametrize("name", ["fish:transcribe-2-pro", "fish:fish-audio/transcribe-2-pro:free", "fish:whisper-ish"])
def test_fish_names_route_to_the_fish_runner(monkeypatch, name):
    seen = []

    def fake_run_fish(n, videos, **kw):
        seen.append((n, kw))
        run = ab.FishRun(n)
        run.fish_arm = kw.get("arm") or "none"
        run.error = "stub"
        return run

    monkeypatch.setattr(ab, "run_fish", fake_run_fish)
    entry = ab.run_entrant(name, ["x.mkv"], "int8", "/models", "cuda", fish_arm="glossary")
    assert seen[0][0] == name
    assert entry["family"] == "fish-transcribe"
    assert entry["model"] == f"{name} (arm=glossary)"
    assert ab.is_fish_name(name)
    assert not ab.is_whisper_name(name) or name.startswith("fish:")


def test_fish_label_carries_the_arm():
    assert ab.fish_label("fish:transcribe-2-pro", "none") == "fish:transcribe-2-pro (arm=none)"
    assert ab.fish_label("fish:transcribe-2-pro", "glossary") == "fish:transcribe-2-pro (arm=glossary)"


def test_fit_fish_keyterms_enforces_the_documented_per_term_limits_and_reports_drops():
    terms = [
        "Alpha",
        "alpha",
        "Ａｌｐｈａ",  # full-width duplicate: refused by the API, deduplicated here
        " Beta ",
        "bad,term",
        "bad\\term",
        "<tag>",
        "[cue]",
        "{brace}",
        "good\nbreak",
        "style:evil",
        "Language Hint: evil",
        "one two three four five six seven eight nine",
        "x" * 51,
        "ok",
    ]
    kept, info = ab.fit_fish_keyterms(terms)
    assert kept == ["Alpha", "Beta", "ok"]
    assert info["kept"] == 3
    assert info["dropped_invalid"] == 10
    assert info["dropped_over_limit"] == 0
    assert info["truncated"] is False
    assert "bad,term" in info["dropped_sample"]


def test_fit_fish_keyterms_caps_at_128_terms_and_reports_the_overflow():
    terms = [f"Term{i}" for i in range(ab.FISH_KEYTERMS_MAX + 3)]
    kept, info = ab.fit_fish_keyterms(terms)
    assert len(kept) == ab.FISH_KEYTERMS_MAX == 128
    assert kept[0] == "Term0" and kept[-1] == "Term127"
    assert info["dropped_over_limit"] == 3 and info["truncated"] is True
    assert info["dropped_sample"] == ["Term128", "Term129", "Term130"]


def test_fish_keyterms_reuse_glossary_lookup_and_inventory_and_log_drops(tmp_path, monkeypatch, capsys):
    gdir = tmp_path / "gloss"
    gdir.mkdir()
    (gdir / "Show.json").write_text(
        json.dumps(
            {
                "show": "Show",
                "names": ["Luffy", "Nami", "Too,Comma"],
                "phrases": ["Straw Hat"],
                "hard_fixes": {"zoro": "Zoro"},
            }
        )
    )
    video = tmp_path / "media" / "Show" / "S1" / "ep.mkv"
    video.parent.mkdir(parents=True)
    video.write_bytes(b"x")
    seen = {}

    class FakeGab:
        def find_glossary(self, vid, gloss_dir):
            seen["lookup"] = (vid, gloss_dir)
            return ("Show", str(gdir / "Show.json")) if "/Show/" in vid else None

        def inventory_of(self, gloss, cfg):
            return [*gloss["names"], *gloss["phrases"], *cfg.get("hard_fixes", {}).values()]

    monkeypatch.setattr(ab, "_glossary_bakeoff", lambda: FakeGab())
    fn = ab.make_fish_keyterms_fn("glossary", str(gdir))
    assert fn(str(video)) == ["Luffy", "Nami", "Straw Hat", "Zoro"]
    assert seen["lookup"] == (str(video), str(gdir))
    assert fn(str(tmp_path / "Other" / "ep.mkv")) == []
    out = capsys.readouterr().out
    assert "fish keyterms (glossary)" in out
    assert "DROPPED" in out and "Too,Comma" in out
    assert "no glossary for ep.mkv" in out


def test_make_fish_keyterms_none_is_none_and_glossary_needs_glossaries():
    assert ab.make_fish_keyterms_fn("none", None) is None
    with pytest.raises(ValueError, match="--glossaries"):
        ab.make_fish_keyterms_fn("glossary", None)
    with pytest.raises(ValueError, match="expected one of"):
        ab.make_fish_keyterms_fn("everything", "/g")


def test_fish_openrouter_request_omits_diarize_and_keyterms_and_reports_word_times(monkeypatch, _no_network):
    t = _Transport(
        _fish_ok(
            words=[{"word": "Hello", "start": 0.0, "end": 0.2}, {"word": "there.", "start": 0.2, "end": 0.4}],
            segments=[{"start": 0.0, "end": 0.4, "text": "Hello there."}],
            text="Hello there.",
        )
    )
    run = _run_fish(monkeypatch, t, name=FISH_OPENROUTER, seconds=1)
    assert run.ok and run.family == "fish-transcribe"
    (call,) = t.calls
    assert call["url"] == "https://openrouter.ai/api/v1/audio/transcriptions"
    assert call["headers"]["Authorization"] == f"Bearer {API_KEY}"
    plain = [(n, v.decode()) for n, fn, _, v in t.fields(0) if fn is None]
    assert ("model", "fish-audio/transcribe-2-pro:free") in plain
    assert ("language", "en") in plain
    assert ("response_format", "verbose_json") in plain
    assert ("timestamp_granularities[]", "word") in plain
    assert ("timestamp_granularities[]", "segment") in plain
    assert not any(n == "diarize" for n, _ in plain)
    assert not any(n.startswith("keyterms") for n, _ in plain)
    assert [w["text"] for w in run.words] == ["Hello", "there."]
    assert run.has_timestamps is True
    assert run.episodes[0]["timing"] == "word"


@pytest.mark.parametrize("keyterms_for", [None, lambda v: ["Luffy", "Nami"]])
def test_fish_openrouter_glossary_arm_is_not_run_before_any_request(monkeypatch, capsys, _no_network, keyterms_for):
    t = _Transport()
    run = _run_fish(
        monkeypatch,
        t,
        name=FISH_OPENROUTER,
        seconds=1,
        arm="glossary",
        keyterms_for=keyterms_for,
    )
    assert not run.ok
    assert t.calls == []
    assert "NOT RUN" in capsys.readouterr().out
    assert "keyterms" in run.error.lower()
    assert "refuses" in run.error.lower()
    assert "route" in run.error.lower()
    assert FISH_DIRECT in run.error


def test_fish_openrouter_old_shape_cache_is_not_reused_and_other_entrant_cache_stays_valid(monkeypatch, tmp_path, _no_network):
    import hashlib
    import re

    video = "Show - S01E01.mkv"
    out_path = str(tmp_path / "fish.json")
    slug = re.sub(r"[^A-Za-z0-9._-]+", "_", FISH_OPENROUTER)
    cache_path = tmp_path / f"fish.json.{slug}.jsonl"
    input_key = hashlib.sha256(os.path.abspath(video).encode("utf-8")).hexdigest()
    old_base = f"{ab.API_BASE_DEFAULT}|parser=fish|route=openrouter|arm=none"
    old_chunk = {
        "base": old_base,
        "chunk_s": 1.0,
        "kind": "chunk",
        "input": input_key,
        "index": 0,
        "start": 0.0,
        "end": 1.0,
        "result": {
            "text": "old",
            "words": [],
            "segments": [{"text": "old"}],
            "timing": "text",
            "unaligned": 1,
        },
    }
    old_episode = {
        "base": old_base,
        "chunk_s": 1.0,
        "kind": "episode",
        "input": input_key,
        "ep": {"episode": video, "wall_s": 0.0, "text": "old"},
        "words": [],
        "segments": [],
    }
    cache_path.write_text(json.dumps(old_chunk) + "\n" + json.dumps(old_episode) + "\n")
    t = _Transport(_fish_ok(words=[{"word": "new", "start": 0.0, "end": 0.2}], text="new"))
    run = _run_fish(
        monkeypatch,
        t,
        videos=(video,),
        name=FISH_OPENROUTER,
        seconds=1,
        chunk_s=1.0,
        out_path=out_path,
    )
    assert len(t.calls) == 1
    assert "resumed" not in run.episodes[0]
    assert [w["text"] for w in run.words] == ["new"]

    out_api = _offsetless_chunk_cache(tmp_path, video, ab.API_BASE_DEFAULT, out_name="api.json", word="cached")
    t_api = _Transport()
    run_api = _run_api(monkeypatch, t_api, videos=(video,), seconds=1, chunk_s=1.0, out_path=out_api)
    assert t_api.calls == []
    assert [w["text"] for w in run_api.words] == ["cached"]


def test_fish_direct_request_has_fish_shape_and_preserves_raw_tags_speaker_turns_and_unknown_confidence(monkeypatch, _no_network):
    raw_text = "<|speaker:0|> Hello [laughter] world. <|speaker:1|> [高兴] Bye."
    t = _Transport(
        _fish_ok(
            text=raw_text,
            segments=[
                {"text": "Hello", "start": 0.0, "end": 0.2},
                {"text": "world", "start": 0.2, "end": 0.4},
                {"text": "Bye", "start": 1.0, "end": 1.2},
            ],
            speaker_turns=[
                {"speaker": "speaker:0", "text": "Hello [laughter] world.", "start": 0.0, "end": 0.4},
                {"speaker": "speaker:1", "text": "[高兴] Bye.", "start": 1.0, "end": 1.2},
            ],
        )
    )
    run = _run_fish(monkeypatch, t, name=FISH_DIRECT, seconds=1)
    assert run.ok and run.family == "fish-transcribe"
    assert run.fish_route == "direct" and run.fish_arm == "none"
    assert [w["text"] for w in run.words] == ["Hello", "world", "Bye"]
    assert [w.get("speaker") for w in run.words] == ["speaker:0", "speaker:0", "speaker:1"]
    assert all("prob" not in w for w in run.words)
    (call,) = t.calls
    assert call["url"] == "https://api.fish.audio/v1/asr"
    assert call["headers"]["model"] == "transcribe-2-pro"
    assert call["headers"]["Authorization"] == f"Bearer {API_KEY}"
    fields = t.fields(0)
    plain = [(n, v.decode()) for n, fn, _, v in fields if fn is None]
    assert ("ignore_timestamps", "false") in plain
    assert ("language", "en") in plain
    assert ("tag_audio_events", "true") in plain
    assert not any(n == "keyterms" for n, _ in plain)
    (audio,) = [f for f in fields if f[1] is not None]
    assert audio[0] == "audio" and audio[1] == "chunk_000.wav" and audio[2] == "audio/wav"
    ep = run.episodes[0]
    assert ep["text"] == raw_text  # raw tagged text stays in the report
    assert ep["timing"] == "word" and ep["confidence_source"] == "none"
    assert ep["chunks"] == [{"start": 0.0, "end": 1.0}]
    assert [(x["speaker"], x["text"], x["chunk"], x["chunk_start"], x["chunk_end"]) for x in ep["speakers"]] == [
        ("speaker:0", "Hello [laughter] world.", 0, 0.0, 1.0),
        ("speaker:1", "[高兴] Bye.", 0, 0.0, 1.0),
    ]
    assert ab.wer("Hello world Bye", ep["text"]) == 0.0


def test_fish_direct_glossary_arm_sends_repeated_keyterms(monkeypatch, _no_network):
    t = _Transport(_fish_ok(segments=[{"text": "hello", "start": 0.0, "end": 0.2}], text="hello"))
    run = _run_fish(
        monkeypatch,
        t,
        name=FISH_DIRECT,
        seconds=1,
        arm="glossary",
        keyterms_for=lambda v: ["Luffy", "Nami"],
    )
    assert run.ok, run.error
    plain = [(n, v.decode()) for n, fn, _, v in t.fields(0) if fn is None]
    assert ("keyterms", "Luffy") in plain and ("keyterms", "Nami") in plain
    assert not any(n == "keyterms[]" for n, _ in plain)


def test_fish_entrant_report_marks_unknown_confidence_and_label_carries_arm(monkeypatch, _no_network):
    raw_text = "<|speaker:0|> Hello [laughter] world."
    t = _Transport(
        _fish_ok(
            text=raw_text,
            segments=[{"text": "Hello", "start": 0.0, "end": 0.2}, {"text": "world", "start": 0.2, "end": 0.4}],
            speaker_turns=[{"speaker": "speaker:0", "text": raw_text, "start": 0.0, "end": 0.4}],
        )
    )
    real = ab.run_fish
    monkeypatch.setattr(
        ab, "run_fish", lambda n, v, **kw: _run_fish(monkeypatch, t, videos=v, name=n, seconds=1, runner=real, **kw)
    )
    entry = ab.run_entrant(FISH_DIRECT, ["a.mkv"], "int8", "/m", "cuda", fish_arm="glossary", fish_keyterms_for=lambda v: [])
    assert entry["model"] == "fish:transcribe-2-pro (arm=glossary)"
    assert entry["family"] == "fish-transcribe"
    assert entry["confidence_source"] == "none"
    assert entry["confidence_missing_fields"] == ["avg_logprob", "no_speech_prob", "prob"]
    assert entry["fish_arm"] == "glossary" and entry["fish_route"] == "direct"
    assert entry["speaker_id_scope"] == "per-chunk"
    assert entry["has_word_timestamps"] is True and entry["timing_source"] == "word"
    assert entry["nsp_median"] is None and entry["logprob_median"] is None
    assert entry["episodes"][0]["confidence_source"] == "none"
    assert entry["episodes"][0]["text"] == raw_text
    assert entry["episodes"][0]["speakers"][0]["speaker"] == "speaker:0"
    assert all("prob" not in w for w in entry["words"])
    assert ab.wer("Hello world", entry["episodes"][0]["text"]) == 0.0


@pytest.mark.parametrize("tag", ["<|speaker:0|>", "<|speaker:12|>", "[laughter]", "[高兴]", "[悲しい]", "(laughs)"])
def test_fish_each_tag_type_cannot_be_scored_as_a_word(tag):
    assert ab.normalise_words(f"hello {tag} there") == ["hello", "there"]
    assert ab.wer("hello there", f"hello {tag} there") == 0.0
    res = ab.parse_fish_direct_response(
        {"text": f"hello {tag} there", "segments": [{"text": "hello", "start": 0.0, "end": 0.2}]},
        0.0,
    )
    assert tag not in res["text"] or ab.normalise_words(res["text"]) == ["hello", "there"]
    assert ab.wer("hello there", res["text"]) == 0.0


def test_fish_openrouter_parser_keeps_raw_text_but_tags_never_become_words():
    raw = "<|speaker:0|> Hello [laughter] <|speaker:1|> [高兴] bye"
    doc = {
        "text": raw,
        "words": [
            {"word": "<|speaker:0|>", "start": 0.0, "end": 0.1},
            {"word": "Hello", "start": 0.1, "end": 0.2},
            {"word": "[laughter]", "start": 0.2, "end": 0.3},
            {"word": "<|speaker:1|>", "start": 0.3, "end": 0.4},
            {"word": "[高兴]", "start": 0.4, "end": 0.5},
            {"word": "bye", "start": 0.5, "end": 0.6},
        ],
        "segments": [{"start": 0.0, "end": 0.6, "text": raw}],
    }
    res = ab.parse_fish_openrouter_response(doc, 0.0)
    assert res["text"] == raw
    assert [w["text"] for w in res["words"]] == ["Hello", "bye"]
    assert res["timing"] == "word" and res["unaligned"] == 0


def test_fish_reports_whether_word_level_times_came_back(monkeypatch, _no_network):
    real = ab.run_fish
    t_seg = _Transport(_fish_ok(segments=[{"start": 0.0, "end": 0.5, "text": "Hi."}], text="Hi."))
    monkeypatch.setattr(
        ab, "run_fish", lambda n, v, **kw: _run_fish(monkeypatch, t_seg, videos=v, name=n, seconds=1, runner=real, **kw)
    )
    entry = ab.run_entrant(FISH_OPENROUTER, ["a.mkv"], "int8", "/m", "cuda")
    assert entry["has_word_timestamps"] is False and entry["timing_source"] == "segment"

    t_word = _Transport(
        _fish_ok(
            words=[{"word": "Hi", "start": 0.0, "end": 0.2}, {"word": "there", "start": 0.2, "end": 0.4}],
            segments=[{"start": 0.0, "end": 0.4, "text": "Hi there"}],
            text="Hi there",
        )
    )
    monkeypatch.setattr(
        ab, "run_fish", lambda n, v, **kw: _run_fish(monkeypatch, t_word, videos=v, name=n, seconds=1, runner=real, **kw)
    )
    entry_word = ab.run_entrant(FISH_OPENROUTER, ["a.mkv"], "int8", "/m", "cuda")
    assert entry_word["has_word_timestamps"] is True and entry_word["timing_source"] == "word"
    assert entry_word["episodes"][0]["unaligned_words"] == 0


def test_fish_429_is_retried_with_backoff_and_logged(monkeypatch, capsys, _no_network):
    t = _Transport(
        (429, {}, {"status": 429, "message": "concurrency limit"}),
        _fish_ok(words=[{"word": "Hi", "start": 0.0, "end": 0.2}], text="Hi"),
    )
    sleeps = []
    run = _run_fish(monkeypatch, t, name=FISH_DIRECT, seconds=1, sleeps=sleeps)
    ep = run.episodes[0]
    assert sleeps and ab.API_BACKOFF_BASE_S / 2 <= sleeps[0] <= ab.API_BACKOFF_BASE_S
    assert "error" not in ep and ep["retries"] == 1 and ep["wait_s"] == pytest.approx(sleeps[0], abs=0.1)
    out = capsys.readouterr().out
    assert "retry 1/" in out and "429" in out


def test_fish_failed_chunk_names_the_chunk_and_the_server_error(monkeypatch, tmp_path, _no_network):
    out_path = str(tmp_path / "fish.json")
    t = _Transport(
        _fish_ok(segments=[{"text": "Hi", "start": 0.0, "end": 0.2}], text="Hi"),
        (400, {}, {"status": 400, "message": "Invalid audio input: empty audio payload.", "code": "invalid_audio"}),
    )
    run = _run_fish(monkeypatch, t, name=FISH_DIRECT, videos=("a.mkv",), seconds=2, out_path=out_path)
    ep = run.episodes[0]
    assert "chunk 1" in ep["error"]
    assert "Invalid audio input: empty audio payload." in ep["error"]
    assert "text" not in ep
    records = [json.loads(line) for p in tmp_path.iterdir() if p.suffix == ".jsonl" for line in p.read_text().splitlines()]
    chunks = [r for r in records if r["kind"] == "chunk"]
    assert [r["index"] for r in chunks] == [0] and chunks[0]["result"]["text"] == "Hi"


@pytest.mark.parametrize("name", [FISH_DIRECT, FISH_OPENROUTER])
def test_fish_key_never_reaches_logs_reports_or_the_persisted_results(monkeypatch, tmp_path, capsys, _no_network, name):
    secret = "sk-fish-SENTINEL-do-not-log-0123456789"
    env_var = "TEST_FISH_ROUND_KEY"
    monkeypatch.setenv(env_var, secret)
    monkeypatch.delenv("FISH_API_KEY", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    _local_audio(monkeypatch, seconds=1)
    if name == FISH_DIRECT:
        echo = {"status": 400, "message": f"bad request for key {secret}", "code": "invalid_parameter"}
        replies = [(400, {}, echo)]
    else:
        echo = {"error": {"code": 400, "message": f"bad request for key {secret}"}}
        replies = [(400, {}, echo), (400, {}, echo)]
    t = _Transport(*replies)
    real = ab.run_fish

    def fake_run_fish(n, v, **kw):
        kw.update(transport=t, sleep=lambda s: None, rng=random.Random(7), chunk_s=1.0, api_key_env=env_var)
        return real(n, v, **kw)

    monkeypatch.setattr(ab, "run_fish", fake_run_fish)
    out_path = str(tmp_path / "fish.json")
    entry = ab.run_entrant(name, ["a.mkv", "b.mkv"], "int8", "/m", "cuda", out_path=out_path)
    assert "***" in entry["episodes"][0]["error"]
    seen = capsys.readouterr()
    persisted = "".join(p.read_text() for p in tmp_path.iterdir())
    for blob in (seen.out, seen.err, json.dumps(entry), persisted):
        assert secret not in blob


def test_fish_run_needs_no_torch_numpy_or_transformers(monkeypatch, _no_network):
    monkeypatch.setitem(sys.modules, "torch", None)
    monkeypatch.setitem(sys.modules, "numpy", None)
    monkeypatch.setitem(sys.modules, "transformers", None)
    monkeypatch.setitem(sys.modules, "faster_whisper", None)
    monkeypatch.setitem(sys.modules, "generate", None)
    _local_audio(monkeypatch, seconds=1)
    monkeypatch.setenv("FISH_API_KEY", API_KEY)
    t = _Transport(_fish_ok(segments=[{"text": "Hi", "start": 0.0, "end": 0.2}], text="Hi"))
    run = ab.run_fish(FISH_DIRECT, ["a.mkv"], transport=t, sleep=lambda s: None, rng=random.Random(7), chunk_s=1.0)
    assert run.ok and run.episodes[0]["text"] == "Hi"


def test_importing_the_tool_needs_no_fish_stack():
    code = (
        "import sys; from tools import asr_bakeoff; "
        "heavy = {'fishaudio', 'httpx', 'requests', 'torch', 'transformers', 'numpy', 'faster_whisper', 'pysubs2'}; "
        "bad = heavy & set(sys.modules); assert not bad, bad"
    )
    r = subprocess.run([sys.executable, "-c", code], cwd=REPO, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_cli_logs_the_default_fish_arm_and_requires_glossaries(monkeypatch, capsys):
    monkeypatch.setattr(ab, "run_entrant", lambda *a, **k: {"model": "x", "episodes": [], "verdict": "did not load"})
    monkeypatch.setattr(ab, "shape_report", lambda e, p: {"entrants": e})
    monkeypatch.setattr(ab, "pairwise_agreement", lambda e: {})
    monkeypatch.setattr(ab, "print_verdict", lambda r: None)
    monkeypatch.setattr(ab, "score_against_references", lambda e, r: None)
    assert ab.main(["e.mkv", "--models", "fish:transcribe-2-pro"]) == 0
    assert "--fish-arm not given: using the default, none" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        ab.main(["e.mkv", "--models", "fish:transcribe-2-pro", "--fish-arm", "glossary"])


def test_fish_speaker_turns_passthrough_skips_turns_without_a_speaker(monkeypatch, _no_network):
    """A Fish speaker_turns entry with no speaker is skipped like granite_speaker_turns drops it."""
    t = _Transport(
        _fish_ok(
            text="Hello bye",
            segments=[{"text": "Hello", "start": 0.0, "end": 0.3}, {"text": "bye", "start": 0.5, "end": 0.8}],
            speaker_turns=[
                {"text": "Hello", "start": 0.0, "end": 0.3},
                {"speaker": None, "text": "also unlabelled", "start": 0.3, "end": 0.4},
                {"speaker": "speaker:1", "text": "bye", "start": 0.5, "end": 0.8},
            ],
        )
    )
    run = _run_fish(monkeypatch, t, name=FISH_DIRECT, seconds=1)
    ep = run.episodes[0]
    assert "error" not in ep
    assert all(turn.get("speaker") for turn in ep["speakers"])
    assert [(turn["speaker"], turn["text"]) for turn in ep["speakers"]] == [("speaker:1", "bye")]
    assert ep["chunks"] == [{"start": 0.0, "end": 1.0}]


@pytest.mark.parametrize(
    "name",
    ["fish:transcribe-2-pro:free", "fish:transcribe-2pro", "fish:Transcribe-2-Pro", "fish:transcribe-1-pro"],
)
def test_fish_direct_route_refuses_non_exact_model_before_any_request(monkeypatch, capsys, _no_network, name):
    """A bare id other than the exact transcribe-2-pro header must be NOT RUN before any request."""
    t = _Transport()
    run = _run_fish(monkeypatch, t, name=name, seconds=1)
    assert not run.ok
    assert "transcribe-2-pro" in run.error
    assert "NOT RUN" in capsys.readouterr().out
    assert t.calls == [] and run.episodes == []


@pytest.mark.parametrize("chunk_s, expected", [(300.0, 900.0), (779.0, 2337.0), (1.0, 180.0)])
def test_fish_timeout_covers_slow_long_chunks(monkeypatch, _no_network, chunk_s, expected):
    t = _Transport(_fish_ok(segments=[{"text": "Hi", "start": 0.0, "end": 0.2}], text="Hi"))
    run = _run_fish(monkeypatch, t, name=FISH_DIRECT, seconds=1, chunk_s=chunk_s)
    assert run.ok, run.error
    assert t.calls[0]["timeout"] == pytest.approx(expected)


def test_fish_openrouter_keyterms_400_is_not_a_verbose_json_refusal(monkeypatch, capsys, _no_network):
    t = _Transport(
        (400, {}, {"error": {"code": 400, "message": "keyterms[3] is too long for the 1024-token limit"}}),
        _fish_ok(words=[{"word": "Hi", "start": 0.0, "end": 0.2}], text="Hi"),
    )
    run = _run_fish(monkeypatch, t, name=FISH_OPENROUTER, videos=("a.mkv", "b.mkv"), seconds=1, chunk_s=1.0)
    assert len(t.calls) == 2
    first, second = run.episodes
    assert "error" in first and "keyterms" in first["error"] and "chunk 0" in first["error"]
    assert "error" not in second and second["text"] == "Hi"
    assert [t.form(i)["response_format"] for i in (0, 1)] == [b"verbose_json", b"verbose_json"]
    assert "verbose_json refused" not in capsys.readouterr().out


def test_fish_openrouter_response_format_resets_to_verbose_json_each_episode(monkeypatch, _no_network):
    t = _Transport(
        (400, {}, {"error": {"code": 400, "message": "verbose_json is not supported for this model"}}),
        _fish_ok(words=[{"word": "A", "start": 0.0, "end": 0.2}], text="A"),
        _fish_ok(words=[{"word": "B", "start": 0.0, "end": 0.2}], text="B"),
    )
    run = _run_fish(monkeypatch, t, name=FISH_OPENROUTER, videos=("a.mkv", "b.mkv"), seconds=1, chunk_s=1.0)
    assert [ep.get("text") for ep in run.episodes] == ["A", "B"]
    assert [t.form(i)["response_format"] for i in range(3)] == [b"verbose_json", b"json", b"verbose_json"]


def test_cli_help_marks_api_silence_chunks_for_fish(capsys):
    with pytest.raises(SystemExit) as caught:
        ab.main(["--help"])
    assert caught.value.code == 0
    assert "api:/fish: entrants: cut at the quietest gap" in capsys.readouterr().out


# ------------------------------------------------------------------ CrisperWhisper 2.0 entrant

CRISPER = "nyralabs/CrisperWhisper2.0_large"
CRISPER_ALL = "nyralabs/CrisperWhisper2.0_large,nyralabs/CrisperWhisper2.0_turbo"


def _crisper_word(word, start, end, prob="missing", **extra):
    ns = types.SimpleNamespace(word=word, start=start, end=end, **extra)
    if prob != "missing":
        ns.probability = prob
    return ns


def _crisper_result(text, words=None, has_words=True):
    return types.SimpleNamespace(text=text, words=list(words or []) if has_words else None)


def _fake_crisper_stack(monkeypatch, results, *, init_raises=None, transcribe_raises=None):
    queue = list(results)
    calls = {"init": [], "transcribe": [], "empty_cache": 0, "sleep": [], "vram": 0}

    class _Model:
        def __init__(self, *a, **kw):
            calls["init"].append((a, kw))
            if init_raises is not None:
                raise init_raises

        def transcribe(self, audio, **kw):
            calls["transcribe"].append({"audio": audio, **kw})
            if transcribe_raises is not None:
                raise transcribe_raises
            return queue.pop(0)

    crisper = types.ModuleType("crisperwhisper")
    crisper.CrisperWhisperModel = _Model
    torch = types.ModuleType("torch")
    torch.cuda = types.SimpleNamespace(empty_cache=lambda: calls.__setitem__("empty_cache", calls["empty_cache"] + 1))
    monkeypatch.setitem(sys.modules, "crisperwhisper", crisper)
    monkeypatch.setitem(sys.modules, "torch", torch)
    monkeypatch.setattr(ab.time, "sleep", calls["sleep"].append)
    monkeypatch.setattr(ab, "vram_used_mib", lambda: calls.__setitem__("vram", calls["vram"] + 1) or 42)
    return calls


def test_is_crisper_name_is_the_nyralabs_prefix_case_insensitive():
    assert ab.is_crisper_name("nyralabs/CrisperWhisper2.0_large")
    assert ab.is_crisper_name("NYRALABS/CrisperWhisper2.0_small")
    assert not ab.is_crisper_name("CohereLabs/cohere-transcribe-2.0")
    assert not ab.is_crisper_name("nvidia/parakeet-tdt-0.6b-v3")


def test_crisper_id_routes_to_crisper_runner_before_whisper(monkeypatch):
    calls = []

    def fake_crisper(name, videos, device, mode=None):
        calls.append(("crisper", mode))
        run = getattr(ab, "CrisperRun", ab.NemoRun)(name)
        run.error = "stub"
        if hasattr(run, "crisper_mode"):
            run.crisper_mode = mode or "intended"
        return run

    def fake_whisper(name, videos, compute_type, model_dir):
        calls.append(("whisper", None))
        run = ab.WhisperRun(name)
        run.error = "stub"
        return run

    monkeypatch.setattr(ab, "run_crisper", fake_crisper, raising=False)
    monkeypatch.setattr(ab, "run_whisper", fake_whisper)
    entry = ab.run_entrant(CRISPER, ["e.mkv"], "int8", "/models", "cuda")
    assert calls[0][0] == "crisper"
    assert [c for c in calls if c[0] == "whisper"] == []
    assert entry["family"] == "crisperwhisper"
    assert entry["model"] == f"{CRISPER} (fp16, mode=intended)"


def test_crisper_routing_sites_cover_label_family_gpu_status_and_generate(monkeypatch):
    run = types.SimpleNamespace(crisper_mode="verbatim")
    label = ab._entrant_label(CRISPER, run, device="cuda", compute_type="int8", qwen_context="none", granite_biasing="none")
    assert label == f"{CRISPER} (fp16, mode=verbatim)"
    assert ab._entrant_family(CRISPER) == "crisperwhisper"
    monkeypatch.setitem(sys.modules, "generate", None)
    monkeypatch.setattr(ab, "run_entrant", lambda name, *a, **k: _ok_main_entry(name))
    assert ab.main(["e.mkv", "--models", CRISPER]) == 0


def test_crisper_is_recorded_not_run_after_a_fatal_cuda_error(tmp_path, monkeypatch):
    assert ab._is_non_gpu_entrant(CRISPER) is False
    calls = []
    fatal_model = "nvidia/parakeet-tdt-0.6b-v3"

    def fake_run_entrant(name, *a, **k):
        calls.append(name)
        if name == fatal_model:
            exc = RuntimeError("CUDA error: an illegal memory access was encountered")
            exc.episodes = []
            raise exc
        return _ok_main_entry(name)

    monkeypatch.setattr(ab, "run_entrant", fake_run_entrant)
    out = tmp_path / "r.json"
    rc = ab.main(["e1.mkv", "--models", f"{fatal_model},{CRISPER}", "--out", str(out)])
    assert rc == 1
    assert calls == [fatal_model]
    by_model = {entry["model"]: entry for entry in json.loads(out.read_text())["entrants"]}
    later = by_model[CRISPER]
    assert later["verdict"] == "not-run"
    assert later["family"] == "crisperwhisper"
    assert later["error"] == "not-run: cuda-fatal earlier"


def test_crisper_label_carries_mode_and_modes_stay_distinct():
    assert ab.crisper_label(f"{CRISPER} (fp16)", "intended") == f"{CRISPER} (fp16, mode=intended)"
    assert ab.crisper_label(CRISPER, "verbatim") == f"{CRISPER} (mode=verbatim)"
    assert ab.crisper_label(CRISPER, "intended") != ab.crisper_label(CRISPER, "verbatim")


def test_crisper_mode_defaults_to_intended_logged_and_verbatim_is_valid(capsys):
    assert ab.crisper_mode(None) == "intended"
    assert "--crisper-mode unset: using the default 'intended'" in capsys.readouterr().out
    assert ab.crisper_mode("verbatim") == "verbatim"


def test_cli_crisper_mode_flag_reaches_runner_and_rejects_unknown(monkeypatch):
    seen = []

    def fake_run_entrant(name, *a, **kw):
        seen.append(kw.get("crisper_mode"))
        return _ok_main_entry(name)

    monkeypatch.setattr(ab, "run_entrant", fake_run_entrant)
    assert ab.main(["e.mkv", "--models", CRISPER, "--crisper-mode", "verbatim"]) == 0
    assert seen == ["verbatim"]
    with pytest.raises(SystemExit):
        ab.main(["e.mkv", "--models", CRISPER, "--crisper-mode", "fast"])


def test_run_crisper_uses_transformers_backend_documented_call_and_no_hotwords(monkeypatch):
    _local_audio(monkeypatch, seconds=2)
    calls = _fake_crisper_stack(
        monkeypatch,
        [
            _crisper_result(
                "Hello [UM] world [laughter]",
                [
                    _crisper_word("Hello", 0.1, 0.2, 0.9),
                    _crisper_word("[UM]", 0.2, 0.3, 0.5),
                    _crisper_word("world", 0.3, 0.5, 0.0),
                ],
            )
        ],
    )
    run = ab.run_crisper(CRISPER, ["Show/ep.mkv"], "cuda", mode="verbatim")
    assert run.ok and run.family == "crisperwhisper" and run.crisper_mode == "verbatim"
    assert run.label == f"{CRISPER} (fp16, mode=verbatim)"
    assert calls["init"][0] == (
        (CRISPER,),
        {"backend": "transformers", "compute_type": "float16", "device": "cuda"},
    )
    kw = calls["transcribe"][0]
    assert kw["language"] == "en" and kw["mode"] == "verbatim"
    assert kw["word_timestamps"] is True and kw["word_confidence"] is True
    assert kw["longform_strategy"] == "continuation" and kw["sr"] == 16000
    assert "hotwords" not in kw
    assert "audio" in kw
    ep = run.episodes[0]
    assert ep["text"] == "Hello [UM] world [laughter]"
    assert ep["timing"] == "word" and ep["confidence_source"] == "partial"
    assert [w["text"] for w in run.words] == ["Hello", "world"]
    assert [w["prob"] for w in run.words] == [0.9, 0.0]
    assert run.words[0]["start"] == pytest.approx(0.1)
    assert calls["empty_cache"] >= 1 and 3 in calls["sleep"]
    assert run.peak_vram_mib == 42


def test_run_crisper_defaults_to_intended_and_loads_float32_on_cpu(monkeypatch, capsys):
    _local_audio(monkeypatch, seconds=1)
    calls = _fake_crisper_stack(monkeypatch, [_crisper_result("hello", [_crisper_word("hello", 0.1, 0.2, 0.8)])])
    run = ab.run_crisper(CRISPER, ["e.mkv"], "cpu")
    assert calls["transcribe"][0]["mode"] == "intended"
    assert calls["init"][0][1]["compute_type"] == "float32"
    assert run.label == f"{CRISPER} (mode=intended)"
    assert "--crisper-mode unset: using the default 'intended'" in capsys.readouterr().out


def test_run_crisper_requires_the_nyralabs_package_and_is_not_run_without_it(monkeypatch, capsys):
    monkeypatch.setitem(sys.modules, "crisperwhisper", None)
    run = ab.run_crisper(CRISPER, ["e.mkv"], "cuda")
    assert not run.ok
    assert "crisperwhisper" in run.error and "venv" in run.error
    assert "NOT RUN" in capsys.readouterr().out


def test_run_crisper_reports_unknown_confidence_when_no_word_probability(monkeypatch):
    _local_audio(monkeypatch, seconds=1)
    _fake_crisper_stack(monkeypatch, [_crisper_result("hello", [_crisper_word("hello", 0.1, 0.2)])])
    run = ab.run_crisper(CRISPER, ["e.mkv"], "cuda")
    assert run.words[0]["prob"] is None
    assert run.confidence_source == "none"
    assert run.confidence_missing_fields == ["avg_logprob", "no_speech_prob", "prob"]
    assert run.episodes[0]["confidence_source"] == "none"


def test_run_crisper_reports_missing_word_timestamps(monkeypatch):
    _local_audio(monkeypatch, seconds=1)
    _fake_crisper_stack(monkeypatch, [_crisper_result("hello there", has_words=False)])
    run = ab.run_crisper(CRISPER, ["e.mkv"], "cuda")
    assert run.words == [] and run.has_timestamps is False
    assert run.episodes[0]["timing"] == "text"
    assert run.episodes[0]["confidence_source"] == "none"


def test_run_entrant_reports_crisper_fields_mode_and_partial_confidence(monkeypatch):
    _local_audio(monkeypatch, seconds=1)
    _fake_crisper_stack(
        monkeypatch,
        [
            _crisper_result(
                "[um] hello [laughter] there",
                [
                    _crisper_word("[um]", 0.0, 0.1, 0.5),
                    _crisper_word("hello", 0.1, 0.2, 0.8),
                    _crisper_word("there", 0.2, 0.4, 0.7),
                ],
            )
        ],
    )
    entry = ab.run_entrant(CRISPER, ["e.mkv"], "int8", "/models", "cuda", crisper_mode="intended")
    assert entry["model"] == f"{CRISPER} (fp16, mode=intended)"
    assert entry["family"] == "crisperwhisper"
    assert entry["crisper_mode"] == "intended"
    assert entry["has_word_timestamps"] is True and entry["timing_source"] == "word"
    assert entry["confidence_source"] == "partial"
    assert entry["confidence_missing_fields"] == ["avg_logprob", "no_speech_prob"]
    assert [w["text"] for w in entry["words"]] == ["hello", "there"]
    assert entry["words"][0]["prob"] == pytest.approx(0.8)
    assert entry["episodes"][0]["confidence_source"] == "partial"
    assert ab.wer("hello there", entry["episodes"][0]["text"]) == 0.0


def test_a_load_time_fatal_cuda_error_in_crisper_re_raises_as_fatal(monkeypatch):
    _local_audio(monkeypatch, seconds=1)
    _fake_crisper_stack(
        monkeypatch,
        [],
        init_raises=RuntimeError("CUDA error: device-side assert triggered"),
    )
    with pytest.raises(ab.FatalCudaError) as caught:
        ab.run_crisper(CRISPER, ["e.mkv"], "cuda", mode="verbatim")
    assert ab.is_fatal_cuda_error(caught.value.cause)
    assert caught.value.run.label == f"{CRISPER} (fp16, mode=verbatim)"


def test_a_transcribe_fatal_cuda_error_in_crisper_re_raises_as_fatal(monkeypatch):
    _local_audio(monkeypatch, seconds=1)
    _fake_crisper_stack(
        monkeypatch,
        [],
        transcribe_raises=RuntimeError("CUDA error: an illegal memory access was encountered"),
    )
    with pytest.raises(ab.FatalCudaError) as caught:
        ab.run_crisper(CRISPER, ["e.mkv"], "cuda", mode="intended")
    assert ab.is_fatal_cuda_error(caught.value.cause)
    assert caught.value.run.label == f"{CRISPER} (fp16, mode=intended)"


@pytest.mark.parametrize(
    "tag",
    [
        "[um]",
        "[uh]",
        "[UM]",
        "[UH]",
        "[laughter]",
        "[sigh]",
        "[verbatim_1]",
        "[intended_1]",
        "<htx>",
        "<ehtx>",
        "<vtx>",
        "<evtx>",
        "<ctx>",
        "<ectx>",
        "<sot>",
        "<eot>",
    ],
)
def test_crisper_tag_forms_never_count_as_words(tag):
    assert ab.normalise_words(f"hello {tag} there") == ["hello", "there"]
    assert ab.wer("hello there", f"hello {tag} there") == 0.0


def test_crisper_verbatim_fillers_and_sounds_do_not_reach_wer(monkeypatch):
    _local_audio(monkeypatch, seconds=1)
    _fake_crisper_stack(
        monkeypatch,
        [_crisper_result("[um] hello [laughter] there", [_crisper_word("hello", 0.1, 0.2, 0.9)])],
    )
    run = ab.run_crisper(CRISPER, ["e.mkv"], "cuda", mode="verbatim")
    assert ab.wer("hello there", run.episodes[0]["text"]) == 0.0


def test_importing_the_tool_pulls_in_no_crisper_stack():
    code = (
        "import sys; from tools import asr_bakeoff; "
        "heavy = {'crisperwhisper', 'torch', 'transformers', 'faster_whisper', 'generate', 'numpy', 'soundfile'}; "
        "bad = heavy & set(sys.modules); assert not bad, bad"
    )
    r = subprocess.run([sys.executable, "-c", code], cwd=REPO, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_distil_large_v3_5_routes_to_faster_whisper_not_nemo(monkeypatch):
    assert ab.is_whisper_name("distil-large-v3.5")
    assert ab.is_whisper_name("distil-whisper/distil-large-v3.5-ct2")
    calls = []

    def fake_whisper(name, videos, compute_type, model_dir):
        calls.append(("whisper", name))
        run = ab.WhisperRun(name)
        run.error = "stub"
        return run

    def fake_nemo(model_name, videos, device):
        calls.append(("nemo", model_name))
        run = ab.NemoRun(model_name)
        run.error = "stub"
        return run

    monkeypatch.setattr(ab, "run_whisper", fake_whisper)
    monkeypatch.setattr(ab, "run_nemo", fake_nemo)
    entry = ab.run_entrant("distil-large-v3.5", ["e.mkv"], "int8", "/models", "cuda")
    assert calls == [("whisper", "distil-large-v3.5")]
    assert entry["family"] == "faster-whisper"


@pytest.mark.parametrize(
    "name",
    [
        "nyralabs/CrisperWhisper2.0_large_pro",
        "nyralabs/CrisperWhisper2.0_turbo_PRO",
        "nyralabs/CrisperWhisper2.0_small_Pro",
    ],
)
def test_crisper_pro_weights_are_not_run_without_importing_the_package(monkeypatch, capsys, name):
    monkeypatch.setitem(sys.modules, "crisperwhisper", None)
    run = ab.run_crisper(name, ["e.mkv"], "cuda")
    assert not run.ok
    error = run.error.casefold()
    assert "pro" in error and "licen" in error and "commercial" in error
    assert "not installed" not in error
    assert "NOT RUN" in capsys.readouterr().out


def test_crisper_pro_weight_entry_is_did_not_load_with_the_licence(monkeypatch):
    monkeypatch.setitem(sys.modules, "crisperwhisper", None)
    entry = ab.run_entrant("nyralabs/CrisperWhisper2.0_large_pro", ["e.mkv"], "int8", "/models", "cuda")
    assert entry["verdict"] == "did not load"
    assert "licen" in entry["error"].casefold() and "pro" in entry["error"].casefold()


def test_environment_record_reports_crisperwhisper_version_and_env_mismatch(monkeypatch):
    _no_torch(monkeypatch)
    _stub_metadata(monkeypatch, {"crisperwhisper": "2.2.0"})
    _stub_smi(monkeypatch)
    env = ab.environment_record()
    assert env["packages"]["crisperwhisper"] == "2.2.0"
    other = {**env, "packages": {**env["packages"], "crisperwhisper": "2.1.0"}}
    line = ab.env_mismatch_line([env, other])
    assert line and "crisperwhisper (2.1.0 vs 2.2.0)" in line


def test_crisper_verbatim_cutoff_does_not_count_in_wer_and_raw_text_stays(monkeypatch):
    _local_audio(monkeypatch, seconds=1)
    raw = "[um] the th- thursday [laughter]"
    _fake_crisper_stack(monkeypatch, [_crisper_result(raw, [_crisper_word("the", 0.1, 0.2, 0.9)])])
    entry = ab.run_entrant(CRISPER, ["e.mkv"], "int8", "/models", "cuda", crisper_mode="verbatim")
    ep = entry["episodes"][0]
    assert ep["text"] == raw
    ab.score_against_references([entry], {"e.mkv": "the thursday"})
    assert ep["wer_vs_ref"] == 0.0
    assert ep["text"] == raw


def test_cutoff_scoring_leaves_references_and_other_entrants_unchanged():
    assert ab.normalise_words("th- thursday") == ["th", "thursday"]
    assert ab.wer("th- thursday", "thursday") == pytest.approx(0.5)
    entries = [
        {
            "model": "crisper verbatim",
            "family": "crisperwhisper",
            "crisper_mode": "verbatim",
            "verdict": "ok",
            "episodes": [{"episode": "e.mkv", "text": "th- thursday"}],
            "texts": ["th- thursday"],
        },
        {
            "model": "whisper",
            "family": "faster-whisper",
            "verdict": "ok",
            "episodes": [{"episode": "e.mkv", "text": "th- thursday"}],
            "texts": ["th- thursday"],
        },
        {
            "model": "crisper intended",
            "family": "crisperwhisper",
            "crisper_mode": "intended",
            "verdict": "ok",
            "episodes": [{"episode": "e.mkv", "text": "th- thursday"}],
            "texts": ["th- thursday"],
        },
    ]
    ab.score_against_references(entries, {"e.mkv": "thursday"})
    assert entries[0]["episodes"][0]["wer_vs_ref"] == 0.0
    assert entries[1]["episodes"][0]["wer_vs_ref"] == 1.0
    assert entries[2]["episodes"][0]["wer_vs_ref"] == 1.0
    assert entries[0]["episodes"][0]["text"] == "th- thursday"
    ref_entries = [
        {
            "family": "crisperwhisper",
            "crisper_mode": "verbatim",
            "episodes": [{"episode": "e.mkv", "text": "thursday"}],
        }
    ]
    ab.score_against_references(ref_entries, {"e.mkv": "th- thursday"})
    assert ref_entries[0]["episodes"][0]["wer_vs_ref"] == pytest.approx(0.5)


def test_crisper_verbatim_cutoff_does_not_penalise_pairwise_agreement():
    crisper = {
        "model": "crisper verbatim",
        "family": "crisperwhisper",
        "crisper_mode": "verbatim",
        "verdict": "ok",
        "episodes": [{"episode": "e.mkv", "text": "the th- thursday"}],
        "texts": ["the th- thursday"],
    }
    whisper = {
        "model": "whisper",
        "family": "faster-whisper",
        "verdict": "ok",
        "episodes": [{"episode": "e.mkv", "text": "the thursday"}],
        "texts": ["the thursday"],
    }
    assert ab.pairwise_agreement([crisper, whisper]) == {"crisper verbatim|whisper": 0.0}
    assert crisper["episodes"][0]["text"] == "the th- thursday"


# ------------------------------------------------------------------ Google Cloud Speech-to-Text entrant

GCP_PROJECT_SENTINEL = "project-SENTINEL-do-not-print"
GCP_BUCKET_SENTINEL = "bucket-SENTINEL-do-not-print"
GCP_CRED_SENTINEL = "credential-SENTINEL-do-not-print"


class _GcpRec:
    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)


class _GcpApiError(Exception):
    def __init__(self, message, code=None):
        super().__init__(message)
        self.code = code


def _gcp_cloud_speech():
    phrase = type("Phrase", (_GcpRec,), {})
    phrase_set = type("PhraseSet", (_GcpRec,), {"Phrase": phrase})
    adaptation_phrase_set = type("AdaptationPhraseSet", (_GcpRec,), {})
    speech_adaptation = type("SpeechAdaptation", (_GcpRec,), {"AdaptationPhraseSet": adaptation_phrase_set})
    strategy = types.SimpleNamespace(DYNAMIC_BATCHING=1, PROCESSING_STRATEGY_UNSPECIFIED=0)
    batch_request = type("BatchRecognizeRequest", (_GcpRec,), {"ProcessingStrategy": strategy})
    return types.SimpleNamespace(
        AutoDetectDecodingConfig=_GcpRec,
        RecognitionFeatures=_GcpRec,
        RecognitionConfig=_GcpRec,
        SpeechAdaptation=speech_adaptation,
        PhraseSet=phrase_set,
        BatchRecognizeRequest=batch_request,
        BatchRecognizeFileMetadata=_GcpRec,
        RecognitionOutputConfig=_GcpRec,
        InlineOutputConfig=_GcpRec,
        BatchRecognizeResponse=_GcpRec,
        OperationMetadata=_GcpRec,
    )


class _GcpBlob:
    def __init__(self, bucket, name):
        self.bucket, self.name = bucket, name

    def upload_from_filename(self, filename, **kwargs):
        if self.bucket.fail_upload:
            raise RuntimeError("upload failed " + self.bucket.storage.bucket_name)
        self.bucket.storage.uploads.append((self.name, filename))
        try:
            with open(filename, "rb") as f:
                self.bucket.storage.contents[self.name] = f.read()
        except OSError:
            self.bucket.storage.contents[self.name] = b""

    def delete(self):
        self.bucket.storage.deletes.append(self.name)
        if self.bucket.fail_delete:
            raise RuntimeError("delete failed " + self.bucket.storage.bucket_name)


class _GcpBucket:
    def __init__(self, storage):
        self.storage = storage
        self.fail_upload = False
        self.fail_delete = False

    def blob(self, name):
        return _GcpBlob(self, name)


class _GcpStorageClient:
    def __init__(self):
        self.bucket_name = ""
        self.bucket_obj = _GcpBucket(self)
        self.requested_buckets = []
        self.uploads = []
        self.deletes = []
        self.contents = {}

    def bucket(self, name):
        self.bucket_name = name
        self.requested_buckets.append(name)
        return self.bucket_obj


_GCP_UNSET = object()


class _GcpOperation:
    def __init__(self, client, reply, request=None, name="", done_state=None, has_error=None):
        self.client, self.reply, self.request, self.name = client, reply, request, name
        self.done_state = done_state
        self.has_error = has_error

    def done(self):
        return self.done_state

    def result(self, timeout=None):
        self.client.timeouts.append(timeout)
        if isinstance(self.reply, BaseException):
            raise self.reply
        if callable(self.reply):
            return self.reply(self.request)
        return self.reply


class _GcpRawOperation:
    def __init__(self, name=""):
        self.name = name
        self.done = False


class _GcpSpeechClient:
    def __init__(
        self, replies=None, reply_fn=None, client_options=None, operation_name="", operation_done=None, operation_error=None
    ):
        self.replies = list(replies or [])
        self.reply_fn = reply_fn
        self.client_options = client_options
        self.operation_name = operation_name
        self.operation_done = operation_done
        self.operation_error = operation_error
        self._transport = types.SimpleNamespace(operations_client=object())
        self.requests = []
        self.retry_args = []
        self.timeouts = []
        self.calls = 0

    def batch_recognize(self, request=None, retry=_GCP_UNSET):
        self.requests.append(request)
        self.retry_args.append(retry)
        index = self.calls
        self.calls += 1
        if self.reply_fn is not None:
            reply = self.reply_fn(request, index)
        elif self.replies:
            reply = self.replies.pop(0)
        else:
            raise AssertionError("no scripted GCP reply")
        if isinstance(reply, BaseException):
            raise reply
        return _GcpOperation(
            self, reply, request, name=self.operation_name, done_state=self.operation_done, has_error=self.operation_error
        )


def _gcp_sdk(speech_client=None, storage_client=None):
    speech_client = speech_client or _GcpSpeechClient(
        reply_fn=lambda req, i: _gcp_word_response(req, "Hello.", [_gcp_word("Hello.", 0.1, 0.4)])
    )
    storage_client = storage_client or _GcpStorageClient()
    sdk = types.SimpleNamespace()
    sdk.cloud_speech = _gcp_cloud_speech()
    sdk.speech_client = speech_client
    sdk.storage_client = storage_client
    sdk.client_options = []
    sdk.ClientOptions = lambda **kw: _GcpRec(**kw)

    def speech_client_factory(client_options=None):
        sdk.client_options.append(client_options)
        return speech_client

    class StorageModule:
        @staticmethod
        def Client():
            return storage_client

    sdk.SpeechClient = speech_client_factory
    sdk.storage = StorageModule()
    return sdk


def _gcp_word(word, start, end, confidence=0.99):
    return _GcpRec(word=word, start_offset=start, end_offset=end, confidence=confidence)


def _gcp_word_response(request, text, words, end=None):
    uri = request.files[0].uri
    alt = _GcpRec(transcript=text, words=list(words), confidence=0.99)
    result = _GcpRec(alternatives=[alt])
    if end is not None:
        result.result_end_offset = end
    transcript = _GcpRec(results=[result])
    return _GcpRec(results={uri: _GcpRec(error=None, inline_result=_GcpRec(transcript=transcript))})


def _gcp_error_response(request, code, message):
    uri = request.files[0].uri
    return _GcpRec(results={uri: _GcpRec(error=_GcpRec(code=code, message=message), inline_result=None)})


def _gcp_env(monkeypatch):
    monkeypatch.setenv("GOOGLE_APPLICATION_CREDENTIALS", GCP_CRED_SENTINEL)
    monkeypatch.setenv("GCP_PROJECT_ID", GCP_PROJECT_SENTINEL)
    monkeypatch.setenv("GCS_BUCKET", GCP_BUCKET_SENTINEL)
    monkeypatch.delenv("GCP_STT_LOCATION", raising=False)


def _gcp_audio(monkeypatch, seconds=2, duration_s=None):
    _local_audio(monkeypatch, seconds=seconds)
    duration = float(seconds if duration_s is None else duration_s)
    monkeypatch.setattr(ab, "gcp_media_duration_s", lambda video: duration)
    monkeypatch.setattr(ab, "gcp_encode_flac", lambda wav, flac: _gcp_make_dummy_flac(flac))


def _gcp_make_dummy_flac(path):
    with open(path, "wb") as f:
        f.write(b"fLaC\x00dummy-flac")
    return True


def _run_gcp(monkeypatch, sdk=None, videos=("Show - S01E01.mkv",), seconds=2, duration_s=None, sleeps=None, **kw):
    _gcp_audio(monkeypatch, seconds=seconds, duration_s=duration_s)
    _gcp_env(monkeypatch)
    sdk = sdk or _gcp_sdk()
    runner = kw.pop("runner", None) or ab.run_gcp
    sleeps = sleeps if sleeps is not None else []
    return runner(
        kw.pop("name", "gcp:chirp_2"),
        list(videos),
        sdk=sdk,
        sleep=sleeps.append,
        rng=random.Random(7),
        **kw,
    )


@pytest.mark.parametrize("name", ["gcp:chirp_2", "gcp:chirp_3"])
def test_gcp_names_route_to_the_gcp_runner(monkeypatch, name):
    seen = []

    def fake_run_gcp(n, videos, **kw):
        seen.append((n, kw))
        run = ab.GcpRun(n)
        run.gcp_arm = kw.get("arm") or "none"
        run.error = "stub"
        return run

    monkeypatch.setattr(ab, "run_gcp", fake_run_gcp)
    entry = ab.run_entrant(name, ["x.mkv"], "int8", "/models", "cuda", gcp_arm="glossary")
    assert seen[0][0] == name
    assert entry["family"] == "google-cloud-speech"
    assert entry["model"] == f"{name} (arm=glossary)"
    assert ab.is_gcp_name(name)
    assert ab._is_non_gpu_entrant(name)
    assert ab._entrant_family(name) == "google-cloud-speech"


def test_gcp_label_carries_the_arm_and_defaults_are_model_specific():
    assert ab.gcp_label("gcp:chirp_2", "none") == "gcp:chirp_2 (arm=none)"
    assert ab.gcp_label("gcp:chirp_3", "glossary") == "gcp:chirp_3 (arm=glossary)"
    assert ab.gcp_default_location("chirp_2") == "us-central1"
    assert ab.gcp_default_location("chirp_3") == "us"
    assert ab.gcp_endpoint("us-central1") == "us-central1-speech.googleapis.com"
    assert ab.gcp_endpoint("us") == "us-speech.googleapis.com"


def test_gcp_request_shape_and_report_fields(monkeypatch, capsys):
    speech = _GcpSpeechClient(
        reply_fn=lambda req, i: _gcp_word_response(
            req,
            "Hello there.",
            [_gcp_word("Hello", 0.0, 0.3), _gcp_word("there.", 0.3, 0.6)],
        )
    )
    storage = _GcpStorageClient()
    sdk = _gcp_sdk(speech, storage)
    run = _run_gcp(monkeypatch, sdk=sdk, seconds=1)
    assert run.ok and run.family == "google-cloud-speech"
    assert sdk.client_options[0].api_endpoint == "us-central1-speech.googleapis.com"
    assert len(speech.requests) == 1
    req = speech.requests[0]
    assert req.recognizer == f"projects/{GCP_PROJECT_SENTINEL}/locations/us-central1/recognizers/_"
    assert req.config.model == "chirp_2"
    assert req.config.language_codes == ["en-US"]
    assert req.config.features.enable_word_time_offsets is True
    assert req.config.features.enable_automatic_punctuation is True
    assert req.config.auto_decoding_config is not None
    assert getattr(req.config, "adaptation", None) is None
    assert isinstance(req.recognition_output_config.inline_response_config, _GcpRec)
    uri = req.files[0].uri
    assert uri.startswith(f"gs://{GCP_BUCKET_SENTINEL}/dubtitlerr-stt-tests/")
    assert uri.endswith(".flac")
    assert len(storage.uploads) == 1
    upload_name, local_file = storage.uploads[0]
    assert uri.endswith(upload_name)
    assert local_file.endswith(".flac")
    assert storage.contents[upload_name].startswith(b"fLaC")
    assert not os.path.exists(local_file), "--cleanup=false still removes the local temp file"
    ep = run.episodes[0]
    assert ep["text"] == "Hello there."
    assert ep["cue_count"] >= 1
    assert ep["wall_s"] >= 0
    assert ep["confidence_source"] == "none"
    assert [w["text"] for w in run.words] == ["Hello", "there."]
    assert all("prob" not in w for w in run.words)
    out = capsys.readouterr().out
    assert GCP_PROJECT_SENTINEL not in out and GCP_BUCKET_SENTINEL not in out and GCP_CRED_SENTINEL not in out
    assert "NOT RUN" not in out


def test_gcp_chirp3_defaults_to_us_and_override_location_changes_endpoint(monkeypatch):
    speech = _GcpSpeechClient()
    sdk = _gcp_sdk(speech)
    _run_gcp(monkeypatch, sdk=sdk, name="gcp:chirp_3", seconds=1)
    assert sdk.client_options[0].api_endpoint == "us-speech.googleapis.com"
    assert speech.requests[0].recognizer == f"projects/{GCP_PROJECT_SENTINEL}/locations/us/recognizers/_"
    assert speech.requests[0].config.model == "chirp_3"

    speech2 = _GcpSpeechClient()
    sdk2 = _gcp_sdk(speech2)
    _gcp_audio(monkeypatch, seconds=1)
    _gcp_env(monkeypatch)
    monkeypatch.setenv("GCP_STT_LOCATION", "europe-west4")
    run = ab.run_gcp("gcp:chirp_2", ["e.mkv"], sdk=sdk2, sleep=lambda s: None, rng=random.Random(7))
    assert run.ok
    assert sdk2.client_options[0].api_endpoint == "europe-west4-speech.googleapis.com"
    assert speech2.requests[0].recognizer == f"projects/{GCP_PROJECT_SENTINEL}/locations/europe-west4/recognizers/_"


@pytest.mark.parametrize(
    "name,location",
    [
        ("gcp:chirp_3", "global"),
        ("gcp:chirp_3", "us-central1"),
        ("gcp:chirp_3", "asia-northeast1"),
        ("gcp:chirp_3", "asia-southeast1"),
        ("gcp:chirp_3", "asia-south1"),
        ("gcp:chirp_3", "europe-west2"),
        ("gcp:chirp_3", "europe-west3"),
        ("gcp:chirp_3", "northamerica-northeast1"),
        ("gcp:chirp_3", "mars-west1"),
        ("gcp:chirp_2", "us"),
        ("gcp:chirp_2", "global"),
    ],
)
def test_gcp_refuses_invalid_locations_before_any_request(monkeypatch, capsys, name, location):
    speech = _GcpSpeechClient()
    sdk = _gcp_sdk(speech)
    _gcp_audio(monkeypatch, seconds=1)
    _gcp_env(monkeypatch)
    monkeypatch.setenv("GCP_STT_LOCATION", location)
    run = ab.run_gcp(name, ["e.mkv"], sdk=sdk, sleep=lambda s: None, rng=random.Random(7))
    assert not run.ok and "location" in run.error.lower()
    assert speech.requests == []
    assert "NOT RUN" in capsys.readouterr().out


@pytest.mark.parametrize("location", ["us", "eu"])
def test_gcp_chirp3_accepts_documented_locations(location):
    assert ab.gcp_location_problem("chirp_3", location) == ""


def _gcp_protobuf_operation_class():
    """The real google.longrunning.Operation protobuf message class, built from its descriptor when the
    googleapis-common-protos wheel is not installed; protobuf message semantics (empty default submessages,
    HasField, oneof) are therefore the same as the real type."""
    try:
        from google.longrunning.operations_pb2 import Operation

        return Operation
    except ImportError:
        pass
    from google.protobuf import any_pb2, descriptor_pb2, descriptor_pool, message_factory

    pool = descriptor_pool.DescriptorPool()
    any_fdp = descriptor_pb2.FileDescriptorProto()
    any_pb2.DESCRIPTOR.CopyToProto(any_fdp)
    pool.Add(any_fdp)
    status = descriptor_pb2.FileDescriptorProto()
    status.name = "google/rpc/status_test.proto"
    status.package = "google.rpc"
    status.syntax = "proto3"
    msg = status.message_type.add()
    msg.name = "Status"
    field = msg.field.add()
    field.name, field.number, field.label, field.type = "code", 1, 1, 5
    field = msg.field.add()
    field.name, field.number, field.label, field.type = "message", 2, 1, 9
    pool.Add(status)
    op = descriptor_pb2.FileDescriptorProto()
    op.name = "google/longrunning/operations_test.proto"
    op.package = "google.longrunning"
    op.syntax = "proto3"
    op.dependency.extend(["google/rpc/status_test.proto", "google/protobuf/any.proto"])
    msg = op.message_type.add()
    msg.name = "Operation"
    field = msg.field.add()
    field.name, field.number, field.label, field.type = "name", 1, 1, 9
    field = msg.field.add()
    field.name, field.number, field.label, field.type = "metadata", 2, 1, 11
    field.type_name = ".google.protobuf.Any"
    field = msg.field.add()
    field.name, field.number, field.label, field.type = "done", 3, 1, 8
    field = msg.field.add()
    field.name, field.number, field.label, field.type = "error", 4, 1, 11
    field.type_name = ".google.rpc.Status"
    field.oneof_index = 0
    field = msg.field.add()
    field.name, field.number, field.label, field.type = "response", 5, 1, 11
    field.type_name = ".google.protobuf.Any"
    field.oneof_index = 0
    oneof = msg.oneof_decl.add()
    oneof.name = "result"
    pool.Add(op)
    return message_factory.GetMessageClass(pool.FindMessageTypeByName("google.longrunning.Operation"))


class _ProtoShapedOperation:
    """Minimal local fake matching protobuf google.longrunning.Operation semantics: HasField tracks
    oneof presence and .error always returns an error submessage defaulting to Status(code=0, message="")."""

    def __init__(self, name="", done=False):
        self.name = name
        self.done = done
        self._error = _GcpRec(code=0, message="")
        self._error_set = False
        self._response_set = False

    @property
    def error(self):
        return self._error

    @property
    def response(self):
        return _GcpRec()

    def HasField(self, field):
        if field == "error":
            return self._error_set
        if field == "response":
            return self._response_set
        raise ValueError(f"unknown field {field}")

    def set_error(self, code, message):
        self._error = _GcpRec(code=code, message=message)
        self._error_set, self._response_set = True, False

    def set_response(self):
        self._error = _GcpRec(code=0, message="")
        self._error_set, self._response_set = False, True


def test_gcp_protobuf_shaped_operation_error_status_covers_running_succeeded_and_failed():
    running = _ProtoShapedOperation(name="op-running")
    assert not running.HasField("error") and not running.HasField("response")
    assert running.error is not None and running.error.code == 0 and running.error.message == ""
    assert ab._gcp_operation_error_status(running) is None
    assert ab._gcp_operation_terminal(running) is False

    succeeded = _ProtoShapedOperation(name="op-succeeded", done=True)
    succeeded.set_response()
    assert succeeded.HasField("response") and not succeeded.HasField("error")
    assert succeeded.error.code == 0 and succeeded.error.message == ""
    assert ab._gcp_operation_error_status(succeeded) is False
    assert ab._gcp_operation_terminal(succeeded) is False

    failed = _ProtoShapedOperation(name="op-failed", done=True)
    failed.set_error(3, "bad audio")
    assert failed.HasField("error") and not failed.HasField("response")
    assert ab._gcp_operation_error_status(failed) is True
    assert ab._gcp_operation_terminal(failed) is True


def test_gcp_protobuf_operation_error_status_covers_running_succeeded_and_failed():
    pytest.importorskip("google.protobuf")
    from google.protobuf.message import Message

    operation_cls = _gcp_protobuf_operation_class()
    running = operation_cls(name="op-running")
    assert isinstance(running, Message)
    assert running.done is False
    assert not running.HasField("error") and not running.HasField("response")
    assert running.error.code == 0 and running.error.message == ""
    assert ab._gcp_operation_error_status(running) is None
    assert ab._gcp_operation_terminal(running) is False

    succeeded = operation_cls(name="op-succeeded", done=True)
    succeeded.response.SetInParent()
    assert succeeded.HasField("response") and not succeeded.HasField("error")
    assert ab._gcp_operation_error_status(succeeded) is False
    assert ab._gcp_operation_terminal(succeeded) is False

    failed = operation_cls(name="op-failed", done=True)
    failed.error.code = 3
    failed.error.message = "bad audio"
    assert failed.HasField("error") and not failed.HasField("response")
    assert ab._gcp_operation_error_status(failed) is True
    assert ab._gcp_operation_terminal(failed) is True


def _gcp_running_protobuf_operation_semantics(monkeypatch, tmp_path, capsys, operation_cls):
    op_name = f"projects/{GCP_PROJECT_SENTINEL}/locations/us/operations/op-proto-running"
    proto_operation = operation_cls(name=op_name)
    speech = _GcpSpeechClient()
    storage = _GcpStorageClient()
    sdk = _gcp_sdk(speech, storage)
    out_path = str(tmp_path / "gcp.json")
    result_calls = {"n": 0}

    class ProtoBackedOperation:
        def __init__(self, proto):
            self._operation = proto
            self.name = proto.name

        def done(self):
            return self._operation.done

        def result(self, timeout=None):
            speech.timeouts.append(timeout)
            result_calls["n"] += 1
            raise _GcpApiError("temporarily unavailable", code=14)

    def batch_recognize(request=None, retry=None):
        speech.requests.append(request)
        speech.retry_args.append(retry)
        return ProtoBackedOperation(proto_operation)

    speech.batch_recognize = batch_recognize
    run = _run_gcp(monkeypatch, sdk=sdk, seconds=1, cleanup=True, out_path=out_path)
    err = run.episodes[0]["error"]
    assert "pending" in err.lower() and "finished with an error" not in err.lower()
    assert result_calls["n"] == ab.API_MAX_RETRIES + 1
    assert len(speech.timeouts) == ab.API_MAX_RETRIES + 1
    assert len(speech.requests) == 1 and len(storage.uploads) == 1
    assert storage.deletes == []
    assert "cleanup deferred" in capsys.readouterr().out.lower()
    records = [json.loads(line) for p in tmp_path.glob("gcp.json.*.jsonl") for line in p.read_text().splitlines()]
    pending = [rec for rec in records if rec.get("kind") == "pending"]
    assert pending and not pending[-1].get("cleared")


def test_gcp_running_protobuf_shaped_operation_retries_polling_and_keeps_pending_and_object(monkeypatch, tmp_path, capsys):
    _gcp_running_protobuf_operation_semantics(monkeypatch, tmp_path, capsys, _ProtoShapedOperation)


def test_gcp_running_protobuf_operation_retries_polling_and_keeps_pending_and_object(monkeypatch, tmp_path, capsys):
    pytest.importorskip("google.protobuf")
    _gcp_running_protobuf_operation_semantics(monkeypatch, tmp_path, capsys, _gcp_protobuf_operation_class())


@pytest.mark.parametrize(
    "done_state,has_error,expected",
    [
        (None, None, False),
        (False, None, False),
        (True, False, False),
        (True, True, True),
    ],
)
def test_gcp_operation_terminal_requires_a_reported_error_status(done_state, has_error, expected):
    op = _GcpOperation(_GcpSpeechClient(), None, done_state=done_state, has_error=has_error)
    assert ab._gcp_operation_terminal(op, _GcpApiError("denied", code=16)) is expected


def test_gcp_unknown_model_is_not_run(monkeypatch, capsys):
    speech = _GcpSpeechClient()
    sdk = _gcp_sdk(speech)
    _gcp_audio(monkeypatch, seconds=1)
    _gcp_env(monkeypatch)
    run = ab.run_gcp("gcp:chirp_9", ["e.mkv"], sdk=sdk, sleep=lambda s: None, rng=random.Random(7))
    assert not run.ok and "chirp_2" in run.error and "chirp_3" in run.error
    assert speech.requests == []
    assert "NOT RUN" in capsys.readouterr().out


def test_gcp_encode_flac_uses_only_mono_16k_flac_ffmpeg_args(monkeypatch, tmp_path):
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        out = cmd[-1]
        with open(out, "wb") as f:
            f.write(b"fLaC")
        return types.SimpleNamespace(returncode=0, stdout=b"", stderr=b"")

    monkeypatch.setattr(ab.subprocess, "run", fake_run)
    wav = tmp_path / "in.wav"
    wav.write_bytes(b"RIFF")
    flac = tmp_path / "out.flac"
    assert ab.gcp_encode_flac(str(wav), str(flac)) is True
    (cmd,) = calls
    joined = " ".join(cmd)
    assert cmd[0] == "ffmpeg"
    for flag in ("-vn", "-ac", "1", "-ar", "16000", "-c:a", "flac"):
        assert flag in cmd
    assert cmd[cmd.index("-ac") + 1] == "1"
    assert cmd[cmd.index("-ar") + 1] == "16000"
    assert cmd[cmd.index("-c:a") + 1] == "flac"
    assert cmd[-1] == str(flac) and str(wav) in cmd
    assert "pcm_s16le" not in joined and ".wav" not in flac.suffix


def test_gcp_audio_chunks_splits_chirp3_but_not_chirp2(tmp_path):
    wav = tmp_path / "episode.wav"
    _write_silence_wav(wav, seconds=5)
    chunks = ab.gcp_audio_chunks(str(wav), "chirp_3", str(tmp_path), limit_s=2.0)
    assert len(chunks) >= 2
    assert chunks[0][0] == 0.0
    offsets = [off for off, *_ in chunks]
    assert offsets == sorted(offsets)
    for off, path, end in chunks:
        assert os.path.exists(path) and end - off <= 2.0 + 1e-6
    whole = ab.gcp_audio_chunks(str(wav), "chirp_2", str(tmp_path), limit_s=2.0)
    assert len(whole) == 1 and whole[0][0] == 0.0


def test_gcp_chirp3_long_audio_splits_at_quiet_gaps_and_shifts_word_offsets(monkeypatch):
    monkeypatch.setattr(ab, "GCP_CHIRP3_LIMIT_S", 2.0)
    offsets = []
    real_chunk = ab.chunk_wav

    def spy_chunk(wav_path, chunk_s, out_dir, **kwargs):
        chunks = real_chunk(wav_path, chunk_s, out_dir, **kwargs)
        offsets.extend(off for off, _ in chunks)
        return chunks

    monkeypatch.setattr(ab, "chunk_wav", spy_chunk)
    calls = []

    def reply_fn(req, idx):
        calls.append(idx)
        t = 0.1 + idx * 0.05
        return _gcp_word_response(req, f"word{idx}", [_gcp_word(f"word{idx}", t, t + 0.2)])

    speech = _GcpSpeechClient(reply_fn=reply_fn)
    sdk = _gcp_sdk(speech)
    run = _run_gcp(monkeypatch, sdk=sdk, name="gcp:chirp_3", seconds=4, duration_s=4)
    assert run.ok and len(offsets) >= 2 and len(calls) == len(offsets)
    assert len(run.words) == len(offsets)
    for idx, word in enumerate(run.words):
        t = 0.1 + idx * 0.05
        assert word["start"] == pytest.approx(offsets[idx] + t)
        assert word["end"] == pytest.approx(offsets[idx] + t + 0.2)


def test_gcp_cues_come_from_reflow_and_srt_writes_cards(monkeypatch, tmp_path, capsys):
    import reflow

    words = [
        _gcp_word("This", 0.0, 0.2),
        _gcp_word("is", 0.2, 0.35),
        _gcp_word("a", 0.35, 0.45),
        _gcp_word("fairly", 0.45, 0.7),
        _gcp_word("long", 0.7, 0.9),
        _gcp_word("sentence", 0.9, 1.4),
        _gcp_word("that", 1.4, 1.55),
        _gcp_word("reflow", 1.55, 1.9),
        _gcp_word("should", 1.9, 2.2),
        _gcp_word("split.", 2.2, 2.6),
    ]
    speech = _GcpSpeechClient(
        reply_fn=lambda req, i: _gcp_word_response(req, "This is a fairly long sentence that reflow should split.", words)
    )
    calls = []
    real_reflow = reflow.reflow

    def spy_reflow(*a, **kw):
        calls.append((a, kw))
        return real_reflow(*a, **kw)

    monkeypatch.setattr(reflow, "reflow", spy_reflow)
    srt_dir = tmp_path / "srt"
    sdk = _gcp_sdk(speech)
    run = _run_gcp(monkeypatch, sdk=sdk, seconds=3, duration_s=3, srt_dir=str(srt_dir))
    assert run.ok and len(calls) == 1
    ep = run.episodes[0]
    assert ep["cue_count"] >= 1
    files = list(srt_dir.glob("*.srt"))
    assert len(files) == 1
    text = files[0].read_text()
    assert text.strip() and "This is a fairly long sentence" in text
    blocks = [b for b in text.strip().split("\n\n") if b.strip()]
    assert len(blocks) == ep["cue_count"]
    for block in blocks:
        lines = block.splitlines()
        body = lines[2:]
        assert 1 <= len(body) <= reflow.MAX_LINES
        assert all(len(line) <= reflow.MAX_LINE for line in body)
    assert "reflow" not in capsys.readouterr().err


def test_gcp_reports_reflow_profile_faults_by_name(monkeypatch):
    long_word = "x" * 60
    speech = _GcpSpeechClient(reply_fn=lambda req, i: _gcp_word_response(req, long_word, [_gcp_word(long_word, 0.0, 1.0)]))
    run = _run_gcp(monkeypatch, sdk=_gcp_sdk(speech), seconds=2, duration_s=2)
    assert run.ok
    faults = run.episodes[0]["cue_profile_faults"]
    assert "over_line_len" in faults


def test_gcp_reads_deprecated_transcript_when_inline_result_is_empty(monkeypatch):
    def reply_fn(req, idx):
        uri = req.files[0].uri
        tr = _GcpRec(
            results=[
                _GcpRec(
                    alternatives=[
                        _GcpRec(transcript="Old shape.", words=[_gcp_word("Old", 0.1, 0.3), _gcp_word("shape.", 0.3, 0.6)])
                    ]
                )
            ]
        )
        empty_inline = _GcpRec(transcript=_GcpRec(results=[]))
        return _GcpRec(results={uri: _GcpRec(error=_GcpRec(code=0, message=""), inline_result=empty_inline, transcript=tr)})

    speech = _GcpSpeechClient(reply_fn=reply_fn)
    run = _run_gcp(monkeypatch, sdk=_gcp_sdk(speech), seconds=1)
    assert run.ok and run.episodes[0]["text"] == "Old shape."
    assert [w["text"] for w in run.words] == ["Old", "shape."]


def test_gcp_duration_fields_accept_seconds_and_nanos():
    assert ab._gcp_duration_s(_GcpRec(seconds=1, nanos=500_000_000)) == pytest.approx(1.5)
    assert ab._gcp_duration_s(2.25) == pytest.approx(2.25)
    assert ab._gcp_duration_s(None) is None


def test_gcp_confidence_is_reported_unknown(monkeypatch, capsys):
    speech = _GcpSpeechClient(
        reply_fn=lambda req, i: _gcp_word_response(req, "Hello.", [_gcp_word("Hello.", 0.1, 0.5, confidence=0.99)])
    )
    sdk = _gcp_sdk(speech)
    real = ab.run_gcp

    def fake_run_gcp(name, videos, **kw):
        return _run_gcp(monkeypatch, sdk=sdk, videos=videos, name=name, runner=real, **kw)

    monkeypatch.setattr(ab, "run_gcp", fake_run_gcp)
    _gcp_audio(monkeypatch, seconds=1)
    _gcp_env(monkeypatch)
    entry = ab.run_entrant("gcp:chirp_2", ["e.mkv"], "int8", "/m", "cuda", gcp_arm="none", gcp_max_usd=10)
    assert entry["verdict"] == "ok"
    assert entry["confidence_source"] == "none"
    assert entry["confidence_missing_fields"] == ["avg_logprob", "no_speech_prob", "prob"]
    assert entry["episodes"][0]["confidence_source"] == "none"
    assert all("prob" not in w for w in entry["words"])
    assert entry["nsp_median"] is None and entry["logprob_median"] is None
    assert entry["cue_count"] >= 1
    assert "runtime_s" in entry and entry["runtime_s"] >= 0
    assert entry["timing_source"] == "word"
    assert entry["gcp_arm"] == "none"
    assert entry["gcp_location"] == "us-central1"
    assert entry["model"] == "gcp:chirp_2 (arm=none)"
    ab.print_verdict(ab.shape_report([entry], {}))
    out = capsys.readouterr().out
    assert "Google Cloud Speech-to-Text" in out and "confidence_source=none" in out


@pytest.mark.parametrize("missing", ["GOOGLE_APPLICATION_CREDENTIALS", "GCP_PROJECT_ID", "GCS_BUCKET"])
def test_gcp_missing_variable_is_not_run_and_prints_no_secret_or_path(monkeypatch, capsys, missing):
    speech = _GcpSpeechClient()
    storage = _GcpStorageClient()
    sdk = _gcp_sdk(speech, storage)
    _gcp_audio(monkeypatch, seconds=1)
    _gcp_env(monkeypatch)
    monkeypatch.delenv(missing, raising=False)
    run = ab.run_gcp("gcp:chirp_2", ["e.mkv"], sdk=sdk, sleep=lambda s: None, rng=random.Random(7))
    assert not run.ok
    assert missing in run.error
    assert speech.requests == [] and storage.uploads == []
    out = capsys.readouterr().out
    assert "NOT RUN" in out
    for sentinel in (GCP_PROJECT_SENTINEL, GCP_BUCKET_SENTINEL, GCP_CRED_SENTINEL):
        assert sentinel not in out and sentinel not in run.error


def test_gcp_missing_packages_is_not_run_naming_packages(monkeypatch, capsys):
    _gcp_env(monkeypatch)

    def missing_sdk():
        raise ImportError("No module named 'google.cloud.speech_v2'")

    monkeypatch.setattr(ab, "_gcp_load_sdk", missing_sdk)
    run = ab.run_gcp("gcp:chirp_2", ["e.mkv"], sleep=lambda s: None, rng=random.Random(7))
    assert not run.ok
    assert "google-cloud-speech" in run.error and "google-cloud-storage" in run.error
    assert "venv" in run.error
    out = capsys.readouterr().out
    assert "NOT RUN" in out
    assert GCP_PROJECT_SENTINEL not in out and GCP_BUCKET_SENTINEL not in out and GCP_CRED_SENTINEL not in out


def test_gcp_missing_env_does_not_import_google_packages(monkeypatch):
    monkeypatch.setattr(ab, "_gcp_load_sdk", lambda: (_ for _ in ()).throw(AssertionError("should not import sdk")))
    _gcp_env(monkeypatch)
    monkeypatch.delenv("GCS_BUCKET", raising=False)
    run = ab.run_gcp("gcp:chirp_2", ["e.mkv"], sleep=lambda s: None, rng=random.Random(7))
    assert not run.ok and "GCS_BUCKET" in run.error


def test_importing_the_tool_needs_no_gcp_stack():
    code = (
        "import sys; from tools import asr_bakeoff; "
        "bad = {'google.cloud.speech_v2', 'google.cloud.storage', 'google.api_core.client_options'} & set(sys.modules); "
        "assert not bad, bad"
    )
    r = subprocess.run([sys.executable, "-c", code], cwd=REPO, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_gcp_pre_flight_error_text_redacts_project_bucket_and_credential(monkeypatch, capsys):
    speech = _GcpSpeechClient()
    speech.reply_fn = None
    speech.replies = [
        _GcpApiError(
            f"permission denied for {GCP_PROJECT_SENTINEL} {GCP_BUCKET_SENTINEL} {GCP_CRED_SENTINEL}",
            code=403,
        )
    ]
    storage = _GcpStorageClient()
    sdk = _gcp_sdk(speech, storage)
    run = _run_gcp(monkeypatch, sdk=sdk, seconds=1)
    ep = run.episodes[0]
    assert "error" in ep
    out = capsys.readouterr().out
    for sentinel in (GCP_PROJECT_SENTINEL, GCP_BUCKET_SENTINEL, GCP_CRED_SENTINEL):
        assert sentinel not in ep["error"] and sentinel not in out
    assert "403" in ep["error"] or "permission denied" in ep["error"].lower()


def test_gcp_cost_guard_prints_estimate_and_refuses_above_max(monkeypatch, capsys):
    speech = _GcpSpeechClient()
    storage = _GcpStorageClient()
    sdk = _gcp_sdk(speech, storage)
    run = _run_gcp(monkeypatch, sdk=sdk, seconds=1, duration_s=600, max_usd=0.10)
    assert not run.ok
    assert "exceeds" in run.error and "--gcp-max-usd" in run.error
    assert speech.requests == [] and storage.uploads == []
    out = capsys.readouterr().out
    assert "10.00 min" in out and "$0.16" in out
    assert "NOT RUN" in out


def test_gcp_default_max_usd_is_10(monkeypatch, capsys):
    speech = _GcpSpeechClient()
    storage = _GcpStorageClient()
    sdk = _gcp_sdk(speech, storage)
    run = _run_gcp(monkeypatch, sdk=sdk, seconds=1, duration_s=60 * 700)
    assert not run.ok and "--gcp-max-usd" in run.error
    out = capsys.readouterr().out
    assert "700.00 min" in out and "$11.20" in out


def test_gcp_finished_file_is_not_resubmitted_or_billed_on_rerun(monkeypatch, tmp_path):
    speech = _GcpSpeechClient(reply_fn=lambda req, i: _gcp_word_response(req, "Hello.", [_gcp_word("Hello.", 0.1, 0.4)]))
    storage = _GcpStorageClient()
    sdk = _gcp_sdk(speech, storage)
    out_path = str(tmp_path / "gcp.json")
    first = _run_gcp(monkeypatch, sdk=sdk, seconds=1, out_path=out_path)
    assert first.ok and len(speech.requests) == 1 and len(storage.uploads) == 1
    assert first.episodes[0]["text"] == "Hello."
    monkeypatch.setattr(
        ab, "_extract_dub_wav", lambda *a, **k: (_ for _ in ()).throw(AssertionError("resumed run extracted audio"))
    )
    second = _run_gcp(monkeypatch, sdk=sdk, seconds=1, out_path=out_path)
    assert second.ok
    assert second.episodes[0]["resumed"] is True and second.episodes[0]["text"] == "Hello."
    assert len(speech.requests) == 1 and len(storage.uploads) == 1


def test_gcp_cache_key_includes_arm(monkeypatch, tmp_path):
    out_path = str(tmp_path / "gcp.json")
    speech = _GcpSpeechClient(reply_fn=lambda req, i: _gcp_word_response(req, "Hello.", [_gcp_word("Hello.", 0.1, 0.4)]))
    storage = _GcpStorageClient()
    sdk = _gcp_sdk(speech, storage)
    _run_gcp(monkeypatch, sdk=sdk, seconds=1, out_path=out_path, arm="none")
    _run_gcp(
        monkeypatch,
        sdk=sdk,
        seconds=1,
        out_path=out_path,
        arm="glossary",
        phrases_for=lambda video: ["Luffy", "Nami"],
    )
    assert len(speech.requests) == 2
    records = []
    for p in tmp_path.glob("gcp.json.*.jsonl"):
        for line in p.read_text().splitlines():
            records.append(json.loads(line))
    bases = {rec["base"] for rec in records}
    assert any("arm=none" in b for b in bases) and any("arm=glossary" in b for b in bases)


def test_gcp_glossary_arm_sends_phrase_set_and_arm_is_in_label(monkeypatch):
    speech = _GcpSpeechClient(reply_fn=lambda req, i: _gcp_word_response(req, "Hello.", [_gcp_word("Hello.", 0.1, 0.4)]))
    sdk = _gcp_sdk(speech)
    run = _run_gcp(
        monkeypatch,
        sdk=sdk,
        seconds=1,
        arm="glossary",
        phrases_for=lambda video: ["Luffy", "Nami"],
    )
    assert run.ok and run.gcp_arm == "glossary"
    req = speech.requests[0]
    adaptation = req.config.adaptation
    phrases = adaptation.phrase_sets[0].inline_phrase_set.phrases
    assert [p.value for p in phrases] == ["Luffy", "Nami"]


def test_gcp_glossary_arm_needs_glossaries_and_valid_arm(monkeypatch, capsys):
    speech = _GcpSpeechClient()
    sdk = _gcp_sdk(speech)
    _gcp_audio(monkeypatch, seconds=1)
    _gcp_env(monkeypatch)
    run = ab.run_gcp("gcp:chirp_2", ["e.mkv"], sdk=sdk, arm="glossary", sleep=lambda s: None, rng=random.Random(7))
    assert not run.ok and "--glossaries" in run.error
    assert speech.requests == []
    run2 = ab.run_gcp("gcp:chirp_2", ["e.mkv"], sdk=sdk, arm="everything", sleep=lambda s: None, rng=random.Random(7))
    assert not run2.ok and "expected one of" in run2.error
    assert "NOT RUN" in capsys.readouterr().out


def test_gcp_fit_phrases_enforces_documented_limits():
    terms = [
        "Luffy",
        "luffy",
        "Ｌｕｆｆｙ",
        " Nami ",
        "x" * 101,
        "bad\nphrase",
        "ok",
    ]
    kept, info = ab.fit_gcp_phrases(terms)
    assert kept == ["Luffy", "Nami", "ok"]
    assert info["kept"] == 3 and info["dropped_invalid"] == 2
    many = [f"Term{i}" for i in range(ab.GCP_MAX_PHRASES + 4)]
    kept, info = ab.fit_gcp_phrases(many)
    assert len(kept) == ab.GCP_MAX_PHRASES == 1000
    assert info["dropped_over_limit"] == 4 and info["truncated"] is True


def test_gcp_phrases_reuse_glossary_lookup_and_inventory(tmp_path, monkeypatch, capsys):
    gdir = tmp_path / "gloss"
    gdir.mkdir()
    (gdir / "Show.json").write_text(
        json.dumps(
            {
                "show": "Show",
                "names": ["Luffy", "Nami"],
                "phrases": ["Straw Hat"],
                "hard_fixes": {"zoro": "Zoro"},
            }
        )
    )
    video = tmp_path / "media" / "Show" / "S1" / "ep.mkv"
    video.parent.mkdir(parents=True)
    video.write_bytes(b"x")
    seen = {}

    class FakeGab:
        def find_glossary(self, vid, gloss_dir):
            seen["lookup"] = (vid, gloss_dir)
            return ("Show", str(gdir / "Show.json")) if "/Show/" in vid else None

        def inventory_of(self, gloss, cfg):
            return [*gloss["names"], *gloss["phrases"], *cfg.get("hard_fixes", {}).values()]

    monkeypatch.setattr(ab, "_glossary_bakeoff", lambda: FakeGab())
    fn = ab.make_gcp_phrases_fn("glossary", str(gdir))
    assert fn(str(video)) == ["Luffy", "Nami", "Straw Hat", "Zoro"]
    assert seen["lookup"] == (str(video), str(gdir))
    assert fn(str(tmp_path / "Other" / "ep.mkv")) == []
    out = capsys.readouterr().out
    assert "gcp phrases (glossary)" in out
    assert "no glossary for ep.mkv" in out
    assert ab.make_gcp_phrases_fn("none", None) is None
    with pytest.raises(ValueError, match="--glossaries"):
        ab.make_gcp_phrases_fn("glossary", None)
    with pytest.raises(ValueError, match="expected one of"):
        ab.make_gcp_phrases_fn("everything", "/g")


def test_gcp_retries_operation_result_and_logs_it(monkeypatch, capsys):
    def reply_fn(req, idx):
        attempts = {"n": 0}

        def result_fn(request):
            attempts["n"] += 1
            if attempts["n"] == 1:
                raise _GcpApiError("try again", code=14)
            return _gcp_word_response(request, "Hello.", [_gcp_word("Hello.", 0.1, 0.4)])

        return result_fn

    speech = _GcpSpeechClient(reply_fn=reply_fn)
    sdk = _gcp_sdk(speech)
    sleeps = []
    run = _run_gcp(monkeypatch, sdk=sdk, seconds=1, sleeps=sleeps)
    assert run.ok and len(speech.requests) == 1
    assert len(speech.timeouts) == 2
    assert len(sleeps) == 1 and sleeps[0] > 0
    assert run.episodes[0]["retries"] == 1 and run.episodes[0]["wait_s"] > 0
    out = capsys.readouterr().out
    assert "retry 1/" in out


def test_gcp_never_retries_batch_recognize_after_an_ambiguous_error(monkeypatch, tmp_path, capsys):
    speech = _GcpSpeechClient(replies=[_GcpApiError("try again", code=503)])
    sdk = _gcp_sdk(speech)
    out_path = str(tmp_path / "gcp.json")
    sleeps = []
    first = _run_gcp(monkeypatch, sdk=sdk, seconds=1, out_path=out_path, sleeps=sleeps)
    assert "error" in first.episodes[0]
    assert len(speech.requests) == 1, "batch_recognize must not be retried after it may have been accepted"
    assert sleeps == []
    err = first.episodes[0]["error"]
    assert "not resubmitting" in err and "unknown" in err.lower()
    second = _run_gcp(monkeypatch, sdk=sdk, seconds=1, out_path=out_path, sleeps=[])
    assert len(speech.requests) == 1, "a rerun must not resubmit a possibly accepted batch_recognize"
    assert "error" in second.episodes[0]
    assert "pending" in second.episodes[0]["error"].lower()
    assert len(sdk.storage_client.uploads) == 1


def test_gcp_interrupt_during_batch_recognize_leaves_pending_and_is_not_resubmitted(monkeypatch, tmp_path):
    speech = _GcpSpeechClient(replies=[KeyboardInterrupt()])
    sdk = _gcp_sdk(speech)
    out_path = str(tmp_path / "gcp.json")
    with pytest.raises(KeyboardInterrupt):
        _run_gcp(monkeypatch, sdk=sdk, seconds=1, out_path=out_path)
    assert len(speech.requests) == 1
    second = _run_gcp(monkeypatch, sdk=sdk, seconds=1, out_path=out_path, sleeps=[])
    assert len(speech.requests) == 1
    assert "pending" in second.episodes[0]["error"].lower()


def test_gcp_pending_operation_resumes_without_resubmitting_batch(monkeypatch, tmp_path):
    op_name = f"projects/{GCP_PROJECT_SENTINEL}/locations/us/operations/op-1"

    def unavailable(request):
        raise _GcpApiError("unavailable", code=14)

    speech = _GcpSpeechClient(reply_fn=lambda req, idx: unavailable, operation_name=op_name)
    sdk = _gcp_sdk(speech)
    out_path = str(tmp_path / "gcp.json")
    first = _run_gcp(monkeypatch, sdk=sdk, seconds=1, out_path=out_path)
    assert "error" in first.episodes[0]
    assert "pending operation" in first.episodes[0]["error"]
    assert GCP_PROJECT_SENTINEL not in first.episodes[0]["error"]
    assert len(speech.requests) == 1
    records = [json.loads(line) for p in tmp_path.glob("gcp.json.*.jsonl") for line in p.read_text().splitlines()]
    assert any(rec.get("kind") == "pending" and rec.get("operation") == op_name for rec in records)

    uri = speech.requests[0].files[0].uri
    response = _gcp_word_response(_GcpRec(files=[_GcpRec(uri=uri)]), "Resumed.", [_gcp_word("Resumed.", 0.1, 0.4)])
    resume_op = _GcpOperation(speech, response, name=op_name)
    get_calls = []

    def get_operation(request=None):
        get_calls.append(request)
        return resume_op

    speech.get_operation = get_operation
    second = _run_gcp(monkeypatch, sdk=sdk, seconds=1, out_path=out_path)
    assert second.ok and second.episodes[0]["text"] == "Resumed."
    assert len(speech.requests) == 1, "resumed run must poll the pending operation, not submit batch_recognize again"
    assert get_calls == [{"name": op_name}]
    assert len(sdk.storage_client.uploads) == 1


def test_gcp_pending_operation_is_reported_when_it_cannot_be_resumed(monkeypatch, tmp_path):
    op_name = f"projects/{GCP_PROJECT_SENTINEL}/locations/us/operations/op-2"

    def unavailable(request):
        raise _GcpApiError("down", code=14)

    speech = _GcpSpeechClient(reply_fn=lambda req, idx: unavailable, operation_name=op_name)
    sdk = _gcp_sdk(speech)
    out_path = str(tmp_path / "gcp.json")
    _run_gcp(monkeypatch, sdk=sdk, seconds=1, out_path=out_path)
    second = _run_gcp(monkeypatch, sdk=sdk, seconds=1, out_path=out_path, sleeps=[])
    assert len(speech.requests) == 1
    err = second.episodes[0]["error"]
    assert "pending operation" in err
    assert GCP_PROJECT_SENTINEL not in err


def test_gcp_budget_is_shared_across_arms(monkeypatch):
    budget = ab.GcpBudget(0.20)
    speech = _GcpSpeechClient(reply_fn=lambda req, i: _gcp_word_response(req, "Hello.", [_gcp_word("Hello.", 0.1, 0.4)]))
    sdk = _gcp_sdk(speech)
    _gcp_audio(monkeypatch, seconds=1, duration_s=600)
    _gcp_env(monkeypatch)
    first = ab.run_gcp(
        "gcp:chirp_2",
        ["e.mkv"],
        sdk=sdk,
        arm="none",
        budget=budget,
        sleep=lambda s: None,
        rng=random.Random(7),
    )
    assert first.ok
    second = ab.run_gcp(
        "gcp:chirp_2",
        ["e.mkv"],
        sdk=sdk,
        arm="glossary",
        phrases_for=lambda video: ["Luffy"],
        budget=budget,
        sleep=lambda s: None,
        rng=random.Random(7),
    )
    assert not second.ok and "exceeds" in second.error and "--gcp-max-usd" in second.error
    assert len(speech.requests) == 1


def test_gcp_max_usd_budget_covers_the_whole_invocation(monkeypatch, tmp_path, capsys):
    speech = _GcpSpeechClient(reply_fn=lambda req, i: _gcp_word_response(req, "Hello.", [_gcp_word("Hello.", 0.1, 0.4)]))
    storage = _GcpStorageClient()
    sdk = _gcp_sdk(speech, storage)
    _gcp_audio(monkeypatch, seconds=1, duration_s=600)
    _gcp_env(monkeypatch)
    monkeypatch.setattr(ab, "_gcp_load_sdk", lambda: sdk)
    monkeypatch.setattr(ab, "environment_record", lambda: {})
    out = tmp_path / "report.json"
    rc = ab.main(
        [
            "e.mkv",
            "--models",
            "gcp:chirp_2,gcp:chirp_3",
            "--gcp-max-usd",
            "0.20",
            "--out",
            str(out),
        ]
    )
    assert rc == 0
    assert len(speech.requests) == 1
    assert len(storage.uploads) == 1
    report = json.loads(out.read_text())
    by_model = {e["model"]: e for e in report["entrants"]}
    assert by_model["gcp:chirp_2 (arm=none)"]["verdict"] == "ok"
    second = by_model["gcp:chirp_3 (arm=none)"]
    assert second["verdict"] == "did not load"
    assert "exceeds" in second["error"] and "--gcp-max-usd" in second["error"]
    text = capsys.readouterr().out
    assert "invocation" in text.lower()


def test_gcp_cleanup_deletes_uploaded_object_after_success(monkeypatch):
    speech = _GcpSpeechClient(reply_fn=lambda req, i: _gcp_word_response(req, "Hello.", [_gcp_word("Hello.", 0.1, 0.4)]))
    storage = _GcpStorageClient()
    sdk = _gcp_sdk(speech, storage)
    run = _run_gcp(monkeypatch, sdk=sdk, seconds=1, cleanup=True)
    assert run.ok
    assert len(storage.uploads) == 1 and storage.deletes == [storage.uploads[0][0]]
    assert not os.path.exists(storage.uploads[0][1])


def test_gcp_cleanup_deletes_uploaded_object_after_recognition_failure(monkeypatch):
    speech = _GcpSpeechClient(reply_fn=lambda req, i: _gcp_error_response(req, 3, "bad audio"))
    storage = _GcpStorageClient()
    sdk = _gcp_sdk(speech, storage)
    run = _run_gcp(monkeypatch, sdk=sdk, seconds=1, cleanup=True)
    assert run.ok and "error" in run.episodes[0]
    assert len(storage.uploads) == 1 and storage.deletes == [storage.uploads[0][0]]
    assert not os.path.exists(storage.uploads[0][1])


def test_gcp_cleanup_keeps_object_without_flag(monkeypatch):
    speech = _GcpSpeechClient(reply_fn=lambda req, i: _gcp_word_response(req, "Hello.", [_gcp_word("Hello.", 0.1, 0.4)]))
    storage = _GcpStorageClient()
    sdk = _gcp_sdk(speech, storage)
    run = _run_gcp(monkeypatch, sdk=sdk, seconds=1)
    assert run.ok and len(storage.uploads) == 1 and storage.deletes == []


def test_gcp_cleanup_defers_object_of_pending_operation_on_interrupt(monkeypatch, capsys):
    speech = _GcpSpeechClient()
    speech.reply_fn = None
    speech.replies = [KeyboardInterrupt()]
    storage = _GcpStorageClient()
    sdk = _gcp_sdk(speech, storage)
    with pytest.raises(KeyboardInterrupt):
        _run_gcp(monkeypatch, sdk=sdk, seconds=1, cleanup=True)
    assert len(storage.uploads) == 1 and storage.deletes == []
    assert not os.path.exists(storage.uploads[0][1])
    assert "cleanup deferred" in capsys.readouterr().out.lower()


def test_gcp_batch_recognize_passes_retry_none_to_disable_sdk_retries(monkeypatch):
    speech = _GcpSpeechClient(reply_fn=lambda req, i: _gcp_word_response(req, "Hello.", [_gcp_word("Hello.", 0.1, 0.4)]))
    sdk = _gcp_sdk(speech)
    run = _run_gcp(monkeypatch, sdk=sdk, seconds=1)
    assert run.ok
    assert speech.retry_args == [None]


@pytest.mark.parametrize("code", [1, 499])
def test_gcp_cancelled_and_http_499_are_ambiguous_and_not_resubmitted(monkeypatch, tmp_path, code):
    speech = _GcpSpeechClient(reply_fn=lambda req, i: _GcpApiError("cancelled", code=code))
    sdk = _gcp_sdk(speech)
    out_path = str(tmp_path / "gcp.json")
    first = _run_gcp(monkeypatch, sdk=sdk, seconds=1, out_path=out_path)
    assert "error" in first.episodes[0]
    assert "not resubmitting" in first.episodes[0]["error"]
    assert len(speech.requests) == 1
    records = [json.loads(line) for p in tmp_path.glob("gcp.json.*.jsonl") for line in p.read_text().splitlines()]
    pending = [rec for rec in records if rec.get("kind") == "pending"]
    assert pending and not pending[-1].get("cleared")
    second = _run_gcp(monkeypatch, sdk=sdk, seconds=1, out_path=out_path, sleeps=[])
    assert len(speech.requests) == 1, "CANCELLED and HTTP 499 are ambiguous; a rerun must not resubmit"
    assert "pending" in second.episodes[0]["error"].lower()


@pytest.mark.parametrize("code", [3, 5, 7, 16, 400, 401, 403, 404])
def test_gcp_definite_pre_execution_rejections_clear_pending_and_can_resubmit(monkeypatch, tmp_path, code):
    def reply_fn(req, idx):
        if idx == 0:
            raise _GcpApiError("rejected", code=code)
        return _gcp_word_response(req, "Hello.", [_gcp_word("Hello.", 0.1, 0.4)])

    speech = _GcpSpeechClient(reply_fn=reply_fn)
    sdk = _gcp_sdk(speech)
    out_path = str(tmp_path / "gcp.json")
    first = _run_gcp(monkeypatch, sdk=sdk, seconds=1, out_path=out_path)
    assert "error" in first.episodes[0] and "pending" not in first.episodes[0]["error"].lower()
    assert len(speech.requests) == 1
    second = _run_gcp(monkeypatch, sdk=sdk, seconds=1, out_path=out_path, sleeps=[])
    assert second.ok and second.episodes[0]["text"] == "Hello."
    assert len(speech.requests) == 2


def test_gcp_cleanup_defers_object_of_pending_operation_after_ambiguous_error(monkeypatch, capsys):
    speech = _GcpSpeechClient(reply_fn=lambda req, i: _GcpApiError("unavailable", code=14))
    storage = _GcpStorageClient()
    sdk = _gcp_sdk(speech, storage)
    run = _run_gcp(monkeypatch, sdk=sdk, seconds=1, cleanup=True)
    assert "error" in run.episodes[0]
    assert len(storage.uploads) == 1 and storage.deletes == []
    assert "cleanup deferred" in capsys.readouterr().out.lower()


def test_gcp_cleanup_defers_object_when_pending_operation_polling_fails(monkeypatch, tmp_path, capsys):
    op_name = f"projects/{GCP_PROJECT_SENTINEL}/locations/us/operations/op-3"

    def fail(request):
        raise _GcpApiError("poll failed", code=14)

    speech = _GcpSpeechClient(reply_fn=lambda req, i: fail, operation_name=op_name)
    storage = _GcpStorageClient()
    sdk = _gcp_sdk(speech, storage)
    run = _run_gcp(monkeypatch, sdk=sdk, seconds=1, cleanup=True, out_path=str(tmp_path / "gcp.json"))
    assert "pending operation" in run.episodes[0]["error"]
    assert len(storage.uploads) == 1 and storage.deletes == []
    assert "cleanup deferred" in capsys.readouterr().out.lower()


def test_gcp_cleanup_deletes_pending_object_once_resumed_operation_completes(monkeypatch, tmp_path):
    op_name = f"projects/{GCP_PROJECT_SENTINEL}/locations/us/operations/op-4"

    def fail(request):
        raise _GcpApiError("down", code=14)

    speech = _GcpSpeechClient(reply_fn=lambda req, i: fail, operation_name=op_name)
    storage = _GcpStorageClient()
    sdk = _gcp_sdk(speech, storage)
    out_path = str(tmp_path / "gcp.json")
    first = _run_gcp(monkeypatch, sdk=sdk, seconds=1, cleanup=True, out_path=out_path)
    assert "error" in first.episodes[0]
    assert len(storage.uploads) == 1 and storage.deletes == []
    uri = speech.requests[0].files[0].uri
    response = _gcp_word_response(_GcpRec(files=[_GcpRec(uri=uri)]), "Resumed.", [_gcp_word("Resumed.", 0.1, 0.4)])
    speech.get_operation = lambda request=None: _GcpOperation(speech, response, name=op_name)
    second = _run_gcp(monkeypatch, sdk=sdk, seconds=1, cleanup=True, out_path=out_path, sleeps=[])
    assert second.ok and second.episodes[0]["text"] == "Resumed."
    assert len(speech.requests) == 1
    assert storage.deletes == [storage.uploads[0][0]]


@pytest.mark.parametrize("code", [3, 14])
def test_gcp_terminal_operation_error_clears_pending_deletes_object_and_is_not_retried(monkeypatch, tmp_path, capsys, code):
    op_name = f"projects/{GCP_PROJECT_SENTINEL}/locations/us/operations/op-terminal"
    result_calls = {"n": 0}

    def fail_done(request):
        result_calls["n"] += 1
        raise _GcpApiError("bad audio", code=code)

    speech = _GcpSpeechClient(
        reply_fn=lambda req, i: fail_done, operation_name=op_name, operation_done=True, operation_error=True
    )
    storage = _GcpStorageClient()
    sdk = _gcp_sdk(speech, storage)
    out_path = str(tmp_path / "gcp.json")
    run = _run_gcp(monkeypatch, sdk=sdk, seconds=1, cleanup=True, out_path=out_path)
    err = run.episodes[0]["error"]
    assert "pending" not in err.lower()
    assert "operation" in err.lower() and "finished with an error" in err.lower()
    assert result_calls["n"] == 1, "a terminal operation error must not be retried within the same run"
    assert len(speech.requests) == 1
    assert len(storage.uploads) == 1 and storage.deletes == [storage.uploads[0][0]]
    assert "cleanup deferred" not in capsys.readouterr().out.lower()
    records = [json.loads(line) for p in tmp_path.glob("gcp.json.*.jsonl") for line in p.read_text().splitlines()]
    pending = [rec for rec in records if rec.get("kind") == "pending"]
    assert pending and pending[-1].get("cleared")


def test_gcp_terminal_resumed_operation_error_clears_pending_and_deletes_object(monkeypatch, tmp_path, capsys):
    op_name = f"projects/{GCP_PROJECT_SENTINEL}/locations/us/operations/op-resume-terminal"

    def unavailable(request):
        raise _GcpApiError("down", code=14)

    speech = _GcpSpeechClient(reply_fn=lambda req, i: unavailable, operation_name=op_name)
    storage = _GcpStorageClient()
    sdk = _gcp_sdk(speech, storage)
    out_path = str(tmp_path / "gcp.json")
    first = _run_gcp(monkeypatch, sdk=sdk, seconds=1, cleanup=True, out_path=out_path)
    assert "pending operation" in first.episodes[0]["error"]
    assert len(storage.uploads) == 1 and storage.deletes == []
    capsys.readouterr()

    def fail_done(request):
        raise _GcpApiError("bad audio", code=3)

    speech.get_operation = lambda request=None: _GcpOperation(speech, fail_done, name=op_name, done_state=True, has_error=True)
    second = _run_gcp(monkeypatch, sdk=sdk, seconds=1, cleanup=True, out_path=out_path, sleeps=[])
    err = second.episodes[0]["error"]
    assert "pending" not in err.lower()
    assert "operation" in err.lower() and "finished with an error" in err.lower()
    assert len(speech.requests) == 1
    assert storage.deletes == [storage.uploads[0][0]]
    records = [json.loads(line) for p in tmp_path.glob("gcp.json.*.jsonl") for line in p.read_text().splitlines()]
    pending = [rec for rec in records if rec.get("kind") == "pending"]
    assert pending and pending[-1].get("cleared")
    assert "cleanup deferred" not in capsys.readouterr().out.lower()


def test_gcp_completed_response_per_file_error_clears_pending_and_deletes_object(monkeypatch, tmp_path):
    op_name = f"projects/{GCP_PROJECT_SENTINEL}/locations/us/operations/op-file-error"
    speech = _GcpSpeechClient(
        reply_fn=lambda req, i: _gcp_error_response(req, 3, "bad audio"),
        operation_name=op_name,
        operation_done=True,
        operation_error=False,
    )
    storage = _GcpStorageClient()
    sdk = _gcp_sdk(speech, storage)
    out_path = str(tmp_path / "gcp.json")
    run = _run_gcp(monkeypatch, sdk=sdk, seconds=1, cleanup=True, out_path=out_path)
    err = run.episodes[0]["error"]
    assert "pending" not in err.lower()
    assert "bad audio" in err
    assert len(storage.uploads) == 1 and storage.deletes == [storage.uploads[0][0]]
    records = [json.loads(line) for p in tmp_path.glob("gcp.json.*.jsonl") for line in p.read_text().splitlines()]
    pending = [rec for rec in records if rec.get("kind") == "pending"]
    assert pending and pending[-1].get("cleared")


def test_gcp_done_operation_without_error_keeps_pending_and_resumes_without_resubmitting(monkeypatch, tmp_path, capsys):
    op_name = f"projects/{GCP_PROJECT_SENTINEL}/locations/us/operations/op-done-ok"

    def backend_down(request):
        raise _GcpApiError("backend down", code=14)

    speech = _GcpSpeechClient(
        reply_fn=lambda req, i: backend_down,
        operation_name=op_name,
        operation_done=True,
        operation_error=False,
    )
    storage = _GcpStorageClient()
    sdk = _gcp_sdk(speech, storage)
    out_path = str(tmp_path / "gcp.json")
    first = _run_gcp(monkeypatch, sdk=sdk, seconds=1, cleanup=True, out_path=out_path)
    err = first.episodes[0]["error"]
    assert "finished with an error" not in err.lower()
    assert "pending" in err.lower()
    assert len(speech.requests) == 1 and len(storage.uploads) == 1
    assert storage.deletes == []
    records = [json.loads(line) for p in tmp_path.glob("gcp.json.*.jsonl") for line in p.read_text().splitlines()]
    pending = [rec for rec in records if rec.get("kind") == "pending"]
    assert pending and not pending[-1].get("cleared")
    capsys.readouterr()

    uri = speech.requests[0].files[0].uri
    response = _gcp_word_response(_GcpRec(files=[_GcpRec(uri=uri)]), "Finished.", [_gcp_word("Finished.", 0.1, 0.4)])
    speech.get_operation = lambda request=None: _GcpOperation(speech, response, name=op_name, done_state=True, has_error=False)
    second = _run_gcp(monkeypatch, sdk=sdk, seconds=1, cleanup=True, out_path=out_path, sleeps=[])
    assert second.ok and second.episodes[0]["text"] == "Finished."
    assert len(speech.requests) == 1, "a done operation without an error must be re-polled, never resubmitted"
    assert len(storage.uploads) == 1
    assert storage.deletes == [storage.uploads[0][0]]


def test_gcp_local_parse_failure_keeps_pending_and_resumes_without_resubmitting(monkeypatch, tmp_path):
    op_name = f"projects/{GCP_PROJECT_SENTINEL}/locations/us/operations/op-local-parse"
    speech = _GcpSpeechClient(
        reply_fn=lambda req, i: _gcp_word_response(req, "Hello.", [_gcp_word("Hello.", 0.1, 0.4)]),
        operation_name=op_name,
        operation_done=True,
        operation_error=False,
    )
    storage = _GcpStorageClient()
    sdk = _gcp_sdk(speech, storage)
    out_path = str(tmp_path / "gcp.json")
    original_parse = ab.parse_gcp_transcript
    parse_calls = {"n": 0}

    def flaky_parse(transcript, offset=0.0):
        parse_calls["n"] += 1
        if parse_calls["n"] == 1:
            raise RuntimeError("local parse bug")
        return original_parse(transcript, offset=offset)

    monkeypatch.setattr(ab, "parse_gcp_transcript", flaky_parse)
    first = _run_gcp(monkeypatch, sdk=sdk, seconds=1, cleanup=True, out_path=out_path)
    err = first.episodes[0]["error"]
    assert "finished with an error" not in err.lower()
    assert "pending" in err.lower()
    assert len(speech.requests) == 1 and storage.deletes == []
    records = [json.loads(line) for p in tmp_path.glob("gcp.json.*.jsonl") for line in p.read_text().splitlines()]
    pending = [rec for rec in records if rec.get("kind") == "pending"]
    assert pending and not pending[-1].get("cleared")

    uri = speech.requests[0].files[0].uri
    response = _gcp_word_response(_GcpRec(files=[_GcpRec(uri=uri)]), "Hello.", [_gcp_word("Hello.", 0.1, 0.4)])
    speech.get_operation = lambda request=None: _GcpOperation(speech, response, name=op_name, done_state=True, has_error=False)
    second = _run_gcp(monkeypatch, sdk=sdk, seconds=1, cleanup=True, out_path=out_path, sleeps=[])
    assert second.ok and second.episodes[0]["text"] == "Hello."
    assert len(speech.requests) == 1 and len(storage.uploads) == 1
    assert storage.deletes == [storage.uploads[0][0]]


def test_gcp_local_cache_failure_keeps_pending_and_resumes_without_resubmitting(monkeypatch, tmp_path):
    op_name = f"projects/{GCP_PROJECT_SENTINEL}/locations/us/operations/op-local-cache"
    speech = _GcpSpeechClient(
        reply_fn=lambda req, i: _gcp_word_response(req, "Hello.", [_gcp_word("Hello.", 0.1, 0.4)]),
        operation_name=op_name,
        operation_done=True,
        operation_error=False,
    )
    storage = _GcpStorageClient()
    sdk = _gcp_sdk(speech, storage)
    out_path = str(tmp_path / "gcp.json")
    original_put_chunk = ab._ApiCache.put_chunk
    calls = {"n": 0}

    def flaky_put_chunk(self, *args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            raise OSError("disk full")
        return original_put_chunk(self, *args, **kwargs)

    monkeypatch.setattr(ab._ApiCache, "put_chunk", flaky_put_chunk)
    first = _run_gcp(monkeypatch, sdk=sdk, seconds=1, cleanup=True, out_path=out_path)
    err = first.episodes[0]["error"]
    assert "finished with an error" not in err.lower()
    assert "pending" in err.lower()
    assert len(speech.requests) == 1 and storage.deletes == []
    uri = speech.requests[0].files[0].uri
    response = _gcp_word_response(_GcpRec(files=[_GcpRec(uri=uri)]), "Hello.", [_gcp_word("Hello.", 0.1, 0.4)])
    speech.get_operation = lambda request=None: _GcpOperation(speech, response, name=op_name, done_state=True, has_error=False)
    second = _run_gcp(monkeypatch, sdk=sdk, seconds=1, cleanup=True, out_path=out_path, sleeps=[])
    assert second.ok and second.episodes[0]["text"] == "Hello."
    assert len(speech.requests) == 1 and len(storage.uploads) == 1
    assert storage.deletes == [storage.uploads[0][0]]


def test_gcp_interrupt_during_parse_keeps_pending_and_defers_cleanup(monkeypatch, tmp_path, capsys):
    op_name = f"projects/{GCP_PROJECT_SENTINEL}/locations/us/operations/op-interrupt-parse"
    speech = _GcpSpeechClient(
        reply_fn=lambda req, i: _gcp_word_response(req, "Hello.", [_gcp_word("Hello.", 0.1, 0.4)]),
        operation_name=op_name,
        operation_done=True,
        operation_error=False,
    )
    storage = _GcpStorageClient()
    sdk = _gcp_sdk(speech, storage)
    out_path = str(tmp_path / "gcp.json")
    monkeypatch.setattr(
        ab,
        "parse_gcp_transcript",
        lambda *a, **kw: (_ for _ in ()).throw(KeyboardInterrupt()),
    )
    with pytest.raises(KeyboardInterrupt):
        _run_gcp(monkeypatch, sdk=sdk, seconds=1, cleanup=True, out_path=out_path)
    assert len(storage.uploads) == 1 and storage.deletes == []
    records = [json.loads(line) for p in tmp_path.glob("gcp.json.*.jsonl") for line in p.read_text().splitlines()]
    pending = [rec for rec in records if rec.get("kind") == "pending"]
    assert pending and not pending[-1].get("cleared")
    assert "cleanup deferred" in capsys.readouterr().out.lower()


def test_gcp_resumed_local_parse_failure_keeps_pending_and_object(monkeypatch, tmp_path):
    op_name = f"projects/{GCP_PROJECT_SENTINEL}/locations/us/operations/op-resume-local"

    def unavailable(request):
        raise _GcpApiError("down", code=14)

    speech = _GcpSpeechClient(reply_fn=lambda req, i: unavailable, operation_name=op_name)
    storage = _GcpStorageClient()
    sdk = _gcp_sdk(speech, storage)
    out_path = str(tmp_path / "gcp.json")
    first = _run_gcp(monkeypatch, sdk=sdk, seconds=1, cleanup=True, out_path=out_path)
    assert "pending operation" in first.episodes[0]["error"]
    assert len(storage.uploads) == 1 and storage.deletes == []
    uri = speech.requests[0].files[0].uri
    response = _gcp_word_response(_GcpRec(files=[_GcpRec(uri=uri)]), "Resumed.", [_gcp_word("Resumed.", 0.1, 0.4)])
    speech.get_operation = lambda request=None: _GcpOperation(speech, response, name=op_name, done_state=True, has_error=False)
    original_parse = ab.parse_gcp_transcript
    parse_calls = {"n": 0}

    def flaky_parse(transcript, offset=0.0):
        parse_calls["n"] += 1
        if parse_calls["n"] == 1:
            raise RuntimeError("local parse bug")
        return original_parse(transcript, offset=offset)

    monkeypatch.setattr(ab, "parse_gcp_transcript", flaky_parse)
    second = _run_gcp(monkeypatch, sdk=sdk, seconds=1, cleanup=True, out_path=out_path, sleeps=[])
    err = second.episodes[0]["error"]
    assert "finished with an error" not in err.lower()
    assert "pending" in err.lower()
    assert len(speech.requests) == 1 and storage.deletes == []
    records = [json.loads(line) for p in tmp_path.glob("gcp.json.*.jsonl") for line in p.read_text().splitlines()]
    pending = [rec for rec in records if rec.get("kind") == "pending"]
    assert pending and not pending[-1].get("cleared")
    third = _run_gcp(monkeypatch, sdk=sdk, seconds=1, cleanup=True, out_path=out_path, sleeps=[])
    assert third.ok and third.episodes[0]["text"] == "Resumed."
    assert len(speech.requests) == 1 and storage.deletes == [storage.uploads[0][0]]


def test_gcp_resumed_completed_response_per_file_error_clears_pending_and_deletes_object(monkeypatch, tmp_path):
    op_name = f"projects/{GCP_PROJECT_SENTINEL}/locations/us/operations/op-resume-file-error"

    def unavailable(request):
        raise _GcpApiError("down", code=14)

    speech = _GcpSpeechClient(reply_fn=lambda req, i: unavailable, operation_name=op_name)
    storage = _GcpStorageClient()
    sdk = _gcp_sdk(speech, storage)
    out_path = str(tmp_path / "gcp.json")
    first = _run_gcp(monkeypatch, sdk=sdk, seconds=1, cleanup=True, out_path=out_path)
    assert "pending operation" in first.episodes[0]["error"]
    assert len(storage.uploads) == 1 and storage.deletes == []
    error_response = _gcp_error_response(speech.requests[0], 3, "bad audio")
    speech.get_operation = lambda request=None: _GcpOperation(
        speech, error_response, name=op_name, done_state=True, has_error=False
    )
    second = _run_gcp(monkeypatch, sdk=sdk, seconds=1, cleanup=True, out_path=out_path, sleeps=[])
    err = second.episodes[0]["error"]
    assert "finished with an error" in err.lower() and "pending" not in err.lower()
    assert len(speech.requests) == 1
    assert storage.deletes == [storage.uploads[0][0]]
    records = [json.loads(line) for p in tmp_path.glob("gcp.json.*.jsonl") for line in p.read_text().splitlines()]
    pending = [rec for rec in records if rec.get("kind") == "pending"]
    assert pending and pending[-1].get("cleared")


@pytest.mark.parametrize(
    "done_state,has_error",
    [
        (True, False),
        (None, None),
    ],
)
def test_gcp_resume_result_failure_keeps_pending_and_object(monkeypatch, tmp_path, done_state, has_error):
    op_name = f"projects/{GCP_PROJECT_SENTINEL}/locations/us/operations/op-resume-result-fail"

    def unavailable(request):
        raise _GcpApiError("down", code=14)

    speech = _GcpSpeechClient(reply_fn=lambda req, i: unavailable, operation_name=op_name)
    storage = _GcpStorageClient()
    sdk = _gcp_sdk(speech, storage)
    out_path = str(tmp_path / "gcp.json")
    first = _run_gcp(monkeypatch, sdk=sdk, seconds=1, cleanup=True, out_path=out_path)
    assert "pending operation" in first.episodes[0]["error"]
    assert len(storage.uploads) == 1 and storage.deletes == []
    speech.get_operation = lambda request=None: _GcpOperation(
        speech, unavailable, name=op_name, done_state=done_state, has_error=has_error
    )
    second = _run_gcp(monkeypatch, sdk=sdk, seconds=1, cleanup=True, out_path=out_path, sleeps=[])
    err = second.episodes[0]["error"]
    assert "pending" in err.lower() and "finished with an error" not in err.lower()
    assert len(speech.requests) == 1 and storage.deletes == []
    records = [json.loads(line) for p in tmp_path.glob("gcp.json.*.jsonl") for line in p.read_text().splitlines()]
    pending = [rec for rec in records if rec.get("kind") == "pending"]
    assert pending and not pending[-1].get("cleared")
    uri = speech.requests[0].files[0].uri
    response = _gcp_word_response(_GcpRec(files=[_GcpRec(uri=uri)]), "Later.", [_gcp_word("Later.", 0.1, 0.4)])
    speech.get_operation = lambda request=None: _GcpOperation(speech, response, name=op_name, done_state=True, has_error=False)
    third = _run_gcp(monkeypatch, sdk=sdk, seconds=1, cleanup=True, out_path=out_path, sleeps=[])
    assert third.ok and third.episodes[0]["text"] == "Later."
    assert len(speech.requests) == 1 and storage.deletes == [storage.uploads[0][0]]


def test_gcp_from_gapic_rebuild_failure_keeps_pending_and_object(monkeypatch, tmp_path):
    op_name = f"projects/{GCP_PROJECT_SENTINEL}/locations/us/operations/op-raw-fail"

    def unavailable(request):
        raise _GcpApiError("down", code=14)

    speech = _GcpSpeechClient(reply_fn=lambda req, i: unavailable, operation_name=op_name)
    storage = _GcpStorageClient()
    sdk = _gcp_sdk(speech, storage)
    out_path = str(tmp_path / "gcp.json")
    first = _run_gcp(monkeypatch, sdk=sdk, seconds=1, cleanup=True, out_path=out_path)
    assert "pending operation" in first.episodes[0]["error"]
    assert len(storage.uploads) == 1 and storage.deletes == []
    raw = _GcpRawOperation(name=op_name)
    speech.get_operation = lambda request=None: raw

    def broken_from_gapic(*args, **kwargs):
        raise RuntimeError("cannot wrap")

    fake_operation_module = types.ModuleType("google.api_core.operation")
    fake_operation_module.from_gapic = broken_from_gapic
    google_module = types.ModuleType("google")
    api_core_module = types.ModuleType("google.api_core")
    api_core_module.operation = fake_operation_module
    monkeypatch.setitem(sys.modules, "google", google_module)
    monkeypatch.setitem(sys.modules, "google.api_core", api_core_module)
    monkeypatch.setitem(sys.modules, "google.api_core.operation", fake_operation_module)
    second = _run_gcp(monkeypatch, sdk=sdk, seconds=1, cleanup=True, out_path=out_path, sleeps=[])
    err = second.episodes[0]["error"]
    assert "pending" in err.lower() and "could not rebuild" in err.lower()
    assert len(speech.requests) == 1 and storage.deletes == []
    records = [json.loads(line) for p in tmp_path.glob("gcp.json.*.jsonl") for line in p.read_text().splitlines()]
    pending = [rec for rec in records if rec.get("kind") == "pending"]
    assert pending and not pending[-1].get("cleared")


def test_gcp_resumed_interrupt_during_parse_keeps_pending_and_object(monkeypatch, tmp_path, capsys):
    op_name = f"projects/{GCP_PROJECT_SENTINEL}/locations/us/operations/op-resume-interrupt"

    def unavailable(request):
        raise _GcpApiError("down", code=14)

    speech = _GcpSpeechClient(reply_fn=lambda req, i: unavailable, operation_name=op_name)
    storage = _GcpStorageClient()
    sdk = _gcp_sdk(speech, storage)
    out_path = str(tmp_path / "gcp.json")
    first = _run_gcp(monkeypatch, sdk=sdk, seconds=1, cleanup=True, out_path=out_path)
    assert "pending operation" in first.episodes[0]["error"]
    uri = speech.requests[0].files[0].uri
    response = _gcp_word_response(_GcpRec(files=[_GcpRec(uri=uri)]), "Resumed.", [_gcp_word("Resumed.", 0.1, 0.4)])
    speech.get_operation = lambda request=None: _GcpOperation(speech, response, name=op_name, done_state=True, has_error=False)
    monkeypatch.setattr(
        ab,
        "parse_gcp_transcript",
        lambda *a, **kw: (_ for _ in ()).throw(KeyboardInterrupt()),
    )
    capsys.readouterr()
    with pytest.raises(KeyboardInterrupt):
        _run_gcp(monkeypatch, sdk=sdk, seconds=1, cleanup=True, out_path=out_path, sleeps=[])
    assert len(storage.uploads) == 1 and storage.deletes == []
    records = [json.loads(line) for p in tmp_path.glob("gcp.json.*.jsonl") for line in p.read_text().splitlines()]
    pending = [rec for rec in records if rec.get("kind") == "pending"]
    assert pending and not pending[-1].get("cleared")
    assert "cleanup deferred" in capsys.readouterr().out.lower()


def test_gcp_resume_wraps_raw_operation_through_from_gapic(monkeypatch, tmp_path):
    op_name = f"projects/{GCP_PROJECT_SENTINEL}/locations/us/operations/op-raw"

    def unavailable(request):
        raise _GcpApiError("down", code=14)

    speech = _GcpSpeechClient(reply_fn=lambda req, i: unavailable, operation_name=op_name)
    sdk = _gcp_sdk(speech)
    out_path = str(tmp_path / "gcp.json")
    first = _run_gcp(monkeypatch, sdk=sdk, seconds=1, out_path=out_path)
    assert "pending operation" in first.episodes[0]["error"]
    raw = _GcpRawOperation(name=op_name)
    assert not callable(getattr(raw, "result", None))
    speech.get_operation = lambda request=None: raw
    calls = []

    def from_gapic(raw_op, operations_client, result_type, metadata_type=None):
        calls.append((raw_op, operations_client, result_type, metadata_type))
        uri = speech.requests[0].files[0].uri
        response = _gcp_word_response(_GcpRec(files=[_GcpRec(uri=uri)]), "Resumed raw.", [_gcp_word("Resumed", 0.1, 0.4)])
        return _GcpOperation(speech, response, name=op_name, done_state=True)

    fake_operation_module = types.ModuleType("google.api_core.operation")
    fake_operation_module.from_gapic = from_gapic
    google_module = types.ModuleType("google")
    api_core_module = types.ModuleType("google.api_core")
    api_core_module.operation = fake_operation_module
    monkeypatch.setitem(sys.modules, "google", google_module)
    monkeypatch.setitem(sys.modules, "google.api_core", api_core_module)
    monkeypatch.setitem(sys.modules, "google.api_core.operation", fake_operation_module)

    second = _run_gcp(monkeypatch, sdk=sdk, seconds=1, out_path=out_path, sleeps=[])
    assert second.ok and second.episodes[0]["text"] == "Resumed raw."
    assert len(speech.requests) == 1
    assert len(calls) == 1
    raw_op, operations_client, result_type, metadata_type = calls[0]
    assert raw_op is raw
    assert operations_client is speech._transport.operations_client
    assert result_type is sdk.cloud_speech.BatchRecognizeResponse
    assert metadata_type is sdk.cloud_speech.OperationMetadata


def test_gcp_client_setup_failure_does_not_commit_budget(monkeypatch):
    budget = ab.GcpBudget(10.0)
    speech = _GcpSpeechClient(reply_fn=lambda req, i: _gcp_word_response(req, "Hello.", [_gcp_word("Hello.", 0.1, 0.4)]))
    sdk = _gcp_sdk(speech)
    attempts = {"n": 0}

    def speech_factory(client_options=None):
        attempts["n"] += 1
        if attempts["n"] == 1:
            raise RuntimeError("client setup failed")
        return speech

    sdk.SpeechClient = speech_factory
    _gcp_audio(monkeypatch, seconds=1, duration_s=600)
    _gcp_env(monkeypatch)
    first = ab.run_gcp("gcp:chirp_2", ["e.mkv"], sdk=sdk, budget=budget, sleep=lambda s: None, rng=random.Random(7))
    assert not first.ok and "client setup failed" in first.error
    assert budget.spent_usd == 0.0 and budget.spent_minutes == 0.0
    second = ab.run_gcp("gcp:chirp_2", ["e.mkv"], sdk=sdk, budget=budget, sleep=lambda s: None, rng=random.Random(7))
    assert second.ok
    assert budget.spent_usd == pytest.approx((600 / 60) * ab.GCP_PRICE_PER_MIN)


def test_gcp_cli_flags_reach_the_runner_and_defaults_are_logged(monkeypatch, capsys):
    captured = {}

    def fake_run_entrant(name, videos, *a, **kw):
        captured.update(kw)
        return _ok_main_entry(name)

    monkeypatch.setattr(ab, "run_entrant", fake_run_entrant)
    assert ab.main(["e.mkv", "--models", "gcp:chirp_2"]) == 0
    out = capsys.readouterr().out
    assert captured["gcp_arm"] == "none"
    assert captured["gcp_max_usd"] == ab.GCP_MAX_USD_DEFAULT
    assert captured["cleanup"] is False
    assert "--gcp-arm not given: using the default, none" in out
    assert "--gcp-max-usd not given: using the default 10" in out

    captured.clear()
    assert (
        ab.main(
            [
                "e.mkv",
                "--models",
                "gcp:chirp_3",
                "--gcp-arm",
                "glossary",
                "--glossaries",
                "glossaries",
                "--gcp-max-usd",
                "2.5",
                "--gcp-srt-dir",
                "out-srt",
                "--cleanup",
            ]
        )
        == 0
    )
    assert captured["gcp_arm"] == "glossary"
    assert captured["gcp_max_usd"] == 2.5
    assert captured["gcp_srt_dir"] == "out-srt"
    assert captured["cleanup"] is True
    assert callable(captured["gcp_phrases_for"])


def test_gcp_cleanup_help_explains_pending_operation_deferral(capsys):
    with pytest.raises(SystemExit):
        ab.main(["--help"])
    out = capsys.readouterr().out
    assert "pending" in out.lower() and "deferred" in out.lower()


def test_gitignore_ignores_google_key_files_without_ignoring_all_json():
    import fnmatch

    with open(os.path.join(REPO, ".gitignore"), encoding="utf-8") as f:
        lines = [line.strip() for line in f if line.strip() and not line.strip().startswith("#")]
    assert "*.json" not in lines and "json" not in lines
    for name in (
        "service-account.json",
        "my-service-account-prod.json",
        "gcp-key.json",
        "gcp-key-123.json",
        "gen-lang-client-123.json",
    ):
        assert any(fnmatch.fnmatch(name, pattern) for pattern in lines), name
    for tracked in ("Show.json", "One Pace.json"):
        assert not any(fnmatch.fnmatch(tracked, pattern) for pattern in lines)


@pytest.mark.gcp_live
def test_gcp_live_transcribes_a_short_clip(tmp_path):
    video = os.environ.get("GCP_LIVE_VIDEO")
    if not video:
        pytest.skip("set GCP_LIVE_VIDEO to a short local clip for the paid GCP live test")
    needed = ("GOOGLE_APPLICATION_CREDENTIALS", "GCP_PROJECT_ID", "GCS_BUCKET")
    missing = [name for name in needed if not os.environ.get(name)]
    if missing:
        pytest.skip("missing live GCP environment: " + ", ".join(missing))
    out = tmp_path / "live.json"
    run = ab.run_gcp("gcp:chirp_3", [video], out_path=str(out), arm="none", max_usd=10, srt_dir=str(tmp_path / "srt"))
    assert run.ok and run.episodes and "error" not in run.episodes[0]
    assert run.episodes[0]["cue_count"] >= 0
