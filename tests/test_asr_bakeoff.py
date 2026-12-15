"""Unit tests for tools/asr_bakeoff.py -- the GPU-free, pure shaping half only.

The transcribers (run_whisper / run_nemo) need a CUDA stack and are exercised by
running the tool itself on one real episode; these tests pin the parts every verdict
is built from: WER math, the whisper/nemo router, the judge summary, and the
defensive NeMo transcript parser whose return shapes move between nemo versions.
"""

import struct
import wave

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
    def __init__(self, size, blank_id):
        self._size = size
        self._blank = blank_id

    def __len__(self):
        return self._size

    def convert_tokens_to_ids(self, token):
        return self._blank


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
                raise ValueError("targets values must be less than the CTC dimension")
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


def test_a_missing_key_fails_the_entrant_naming_the_variable_and_sends_nothing(monkeypatch, _no_network):
    t = _Transport()
    _local_audio(monkeypatch, seconds=1)
    monkeypatch.delenv("MY_ASR_KEY", raising=False)
    run = ab.run_api(FISH, ["a.mkv"], api_key_env="MY_ASR_KEY", transport=t, sleep=lambda s: None)
    assert not run.ok and "MY_ASR_KEY" in run.error and t.calls == []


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


def test_a_redirect_is_refused_and_the_target_never_receives_the_key(tmp_path):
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
        with pytest.raises(ab.ApiError) as caught:
            ab.api_request_chunk(
                f"http://127.0.0.1:{redirect.server_address[1]}/audio/transcriptions",
                "fish-audio/transcribe-2-pro:free",
                API_KEY,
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
