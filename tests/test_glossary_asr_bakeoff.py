"""tools/glossary_asr_bakeoff.py: the extractor, the metrics, and the four subcommands, with no GPU.

Nothing here needs CUDA, faster_whisper, numpy or ffmpeg. ``generate`` is imported (the replay runs its real ``text_stages``)
with a stub ``faster_whisper``, the way tests/test_generate_cublas_hint.py does; the transcribe loop runs against a fake model.
"""

import ast
import json
import os
import subprocess
import sys
import types

import pytest

if "faster_whisper" not in sys.modules:
    _fake = types.ModuleType("faster_whisper")
    _fake.WhisperModel = lambda *a, **k: object()
    sys.modules["faster_whisper"] = _fake

import common  # noqa: E402
import generate  # noqa: E402
import mine_glossary  # noqa: E402
import punctuation  # noqa: E402
from tools import glossary_asr_bakeoff as gab  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# --------------------------------------------------------------------------------------------- the Baseline extractor

ASS_SAMPLE = r"""1
00:00:01,000 --> 00:00:03,000
{\i1}Luffy ran to Alabasta.{\i0} Then <i>Luffy</i> met Nami!
2
00:00:04,000 --> 00:00:06,000
Nami smiled at Luffy. Hello Brownbeard. Brownbeard left.
{\pos(1,2)}Why Alabasta? Because Vivi lives in Alabasta.
"""


def test_extractor_strips_tags_skips_index_and_timecodes_and_drops_each_sentence_first_word():
    # Counted (first word of every sentence dropped): Alabasta x3, Luffy x2 (once inside <i>), Nami x1, Brownbeard x1, Vivi x1.
    # "Hello", "Then", "Why", "Because" are sentence-first or stoplisted either way; "Brownbeard left" drops Brownbeard.
    assert gab.verbatim_terms(ASS_SAMPLE) == ["Alabasta", "Luffy"]


def test_extractor_first_word_drop_is_what_keeps_a_sentence_initial_name_out():
    # "Zoro" starts every sentence, so none of its three occurrences counts.
    assert gab.verbatim_terms("Zoro ran. Zoro hid. Zoro slept.") == []
    # The same name mid-sentence, three times, does.
    assert gab.verbatim_terms("We saw Zoro. They saw Zoro. You saw Zoro.") == ["Zoro"]


def test_extractor_stoplist_and_short_words_and_minimum_of_two():
    text = "We said Okay. We said Okay. We saw Ace. We saw Ace. We met Usopp. We heard Well. We heard Well."
    # Okay/Well are stoplisted; Ace has 3 letters but needs 2 occurrences and has them; Usopp has one.
    assert gab.verbatim_terms(text) == ["Ace"]
    assert gab.verbatim_terms("We saw Ed. We saw Ed.") == []  # under three letters: never a candidate


def test_extractor_orders_by_frequency_then_alphabet_and_caps_at_120():
    text = "\n".join(
        f"We saw Name{chr(97 + i // 26)}{chr(97 + i % 26)}. We saw Name{chr(97 + i // 26)}{chr(97 + i % 26)}." for i in range(130)
    )
    text += "\nWe saw Zzzz. We saw Zzzz. We saw Zzzz."
    terms = gab.verbatim_terms(text)
    assert len(terms) == 120
    assert terms[0] == "Zzzz"  # most frequent first
    assert terms[1:4] == ["Nameaa", "Nameab", "Nameac"]  # ties alphabetical, deterministic


def test_prompt_is_the_prefix_plus_the_first_60_terms_and_empty_for_none():
    terms = [f"Term{i:03d}" for i in range(100)]
    prompt = gab.verbatim_prompt(terms)
    assert prompt.startswith("Names and terms used in this episode: Term000, Term001")
    assert prompt.endswith("Term059")
    assert "Term060" not in prompt
    assert gab.verbatim_prompt([]) == ""


def test_verbatim_difflib_correction_only_touches_near_misses():
    terms = ["Luffy", "Alabasta"]
    assert gab.verbatim_correct("Lufy went to Alabastra with Vivi", terms) == "Luffy went to Alabasta with Vivi"
    assert gab.verbatim_correct("Luffy stays", terms) == "Luffy stays"


def test_importing_the_tool_pulls_in_no_gpu_stack():
    code = (
        f"import sys; sys.path.insert(0, {REPO!r}); import tools.glossary_asr_bakeoff; "
        "bad = {'generate', 'faster_whisper', 'numpy', 'torch'} & set(sys.modules); "
        "sys.exit(1 if bad else 0)"
    )
    assert subprocess.run([sys.executable, "-c", code], capture_output=True).returncode == 0


# ---------------------------------------------------------------------------------------------------- the scored metrics


def _inv(**sources):
    return {k.lower(): {"name": k, "source": s} for k, s in sources.items()}


def test_recall_counts_are_capped_by_the_reference_count():
    inv = _inv(Luffy="both", Nami="full")
    ref = gab.name_counts(inv, "Luffy and Nami. Luffy again. LUFFY!")  # Luffy x3, Nami x1
    hyp = gab.name_counts(inv, "Luffy Luffy Luffy Luffy Luffy and no one else")  # five Luffy, no Nami
    # min(3, 5) + min(1, 0) = 3 of 4. The two surplus Luffys must not buy back the missing Nami.
    assert gab.recall(ref, hyp) == pytest.approx(3 / 4)


def test_recall_is_whole_word_and_case_insensitive_and_none_without_references():
    inv = _inv(Luffy="both")
    assert gab.name_counts(inv, "luffy, Luffys and Luffy's") == {"luffy": 2}  # "Luffys" is another word
    assert gab.recall({"luffy": 0}, {"luffy": 4}) is None


def test_recall_by_source_splits_the_inventory():
    inv = _inv(Luffy="both", Nami="full", Vivi="baseline")
    ref = gab.name_counts(inv, "Luffy Nami Vivi")
    m = gab.episode_metrics(["Luffy only"], "Luffy Nami Vivi", inv, ref)
    assert m["recall"] == pytest.approx(1 / 3)
    assert m["recall_by_source"] == {"both": 1.0, "full": 0.0, "baseline": 0.0}


def test_a_false_name_is_counted_and_an_ordinary_word_or_known_name_is_not(monkeypatch):
    monkeypatch.setattr(gab, "_is_english", lambda w: w in {"the", "castle", "then"})
    inv = _inv(Luffy="both")
    reference = "Nami opened the castle."
    # Zorbo is invented (not English, not in the reference, not in the inventory); Castle/Then are ordinary; Nami is in the
    # reference; Luffy is in the inventory; the possessive is judged on the name before it.
    text = "Zorbo saw the Castle. Then Nami met Luffy and Zorbo's friend."
    assert gab.false_names(text, reference, inv) == 2
    assert gab.false_names("Nami saw Luffy.", reference, inv) == 0


def test_hyphenated_forms_of_the_reference_or_inventory_are_not_false_names(monkeypatch):
    """K1, the critic's repro: `known` is built with normalise_words, which splits on '-', so a card token is judged by its
    parts too. Cards that reproduce the reference's own `Gum-Gum` / `Luffy-san` count no false name, exactly like the
    unhyphenated spelling."""
    monkeypatch.setattr(gab, "_is_english", lambda w: w in {"wait"})
    inv = {"gum-gum pistol": {"name": "Gum-Gum Pistol", "source": "full"}, "luffy": {"name": "Luffy", "source": "both"}}
    reference = "Gum-Gum Pistol! Luffy-san, wait. Gum-Gum Pistol."
    assert gab.false_names("Gum-Gum Pistol! Luffy-san, wait.", reference, inv) == 0
    assert gab.false_names("Gum Gum Pistol! Luffy san, wait.", reference, inv) == 0
    # a hyphenated inventory name the reference spells another way is still known through the inventory
    assert gab.false_names("Gum-Gum!", "Pistol.", inv) == 0


def test_a_genuinely_unknown_hyphenated_name_is_still_one_false_name(monkeypatch):
    monkeypatch.setattr(gab, "_is_english", lambda w: w in {"wait"})
    inv = _inv(Luffy="both")
    reference = "Luffy-san, wait."
    assert gab.false_names("Zorbo-kun, wait.", reference, inv) == 1  # zorbo and kun unknown: one token, one false name
    assert gab.false_names("Luffy-kun, wait.", reference, inv) == 1  # an honorific the arm invented
    assert gab.false_names("Zorbo-san, wait.", reference, inv) == 1  # san is known, zorbo is not
    assert gab.false_names("Zorbo-kun's hat. Zorbo-kun!", reference, inv) == 2  # per occurrence, possessive judged before it


def test_short_parts_of_a_hyphenated_token_are_not_judged(monkeypatch):
    """The ≥ 3-letter floor applies per part, as it does to a whole token: `Ka-Luffy` is judged on luffy alone."""
    monkeypatch.setattr(gab, "_is_english", lambda w: False)
    inv = _inv(Luffy="both")
    assert gab.false_names("Ka-Luffy", "", inv) == 0
    assert gab.false_names("Ka-Zorbo", "", inv) == 1


def test_false_names_per_100_cards_is_reported_per_card(monkeypatch):
    monkeypatch.setattr(gab, "_is_english", lambda w: False)
    m = gab.episode_metrics(["Zorbo here", "nothing", "more", "text"], "plain words", _inv(), {})
    assert m["false_per_100"] == pytest.approx(25.0)


def test_relative_wer_is_the_arm_minus_none_on_the_same_episode():
    ref = "luffy went to alabasta today"
    none = gab.ab.wer(ref, "lucy went to alabasta today")  # 1 substitution in 5
    good = gab.ab.wer(ref, "luffy went to alabasta today")
    rel = gab.relative_wer({"e1": good, "e2": None}, {"e1": none, "e2": 0.1})
    assert rel["e1"] == pytest.approx(0.0 - 0.2)
    assert rel["e2"] is None
    assert gab.relative_wer({"e1": none}, {"e1": none}) == {"e1": 0.0}  # the None arm against itself is zero by construction


def test_episode_metrics_wer_is_taken_against_the_reference_not_a_pool():
    m = gab.episode_metrics(["luffy went to alabasta today"], "luffy went to alabasta today", _inv(), {})
    assert m["wer"] == 0.0


def test_bootstrap_is_deterministic_for_a_seed_and_brackets_the_mean():
    vals = [0.0, 0.1, 0.2, 0.3, 0.9, 0.5, 0.4, 0.8]
    a, b = gab.bootstrap_ci(vals, 0), gab.bootstrap_ci(vals, 0)
    assert a == b
    assert gab.bootstrap_ci(vals, 1) != a
    assert a["lo"] <= a["mean"] <= a["hi"]
    assert a["mean"] == pytest.approx(sum(vals) / len(vals))
    assert a["n"] == 8
    assert gab.bootstrap_ci([], 0) is None
    one = gab.bootstrap_ci([0.5], 0)
    assert one["lo"] == one["hi"] == 0.5


def test_bootstrap_interval_narrows_with_more_identical_evidence():
    narrow = gab.bootstrap_ci([0.5, 0.5, 0.5, 0.5], 0)
    wide = gab.bootstrap_ci([0.0, 1.0, 0.0, 1.0], 0)
    assert narrow["hi"] - narrow["lo"] == 0.0
    assert wide["hi"] - wide["lo"] > 0.4


def test_paired_difference_uses_only_episodes_both_arms_have():
    a = {"e1": 0.8, "e2": 0.6, "e3": None}
    b = {"e1": 0.5, "e2": 0.4, "e3": 0.9}
    d = gab.paired(a, b, 0)
    assert d["n"] == 2
    assert d["mean"] == pytest.approx(0.25)


# -------------------------------------------------------------------------------------------------------------------- prep

REFERENCE = "We saw Luffy.\nWe met Nami and Luffy.\nWe saw Alabasta. We left Alabasta.\n"


def _glossaries(tmp_path, **cfg):
    gdir = tmp_path / "gloss"
    gdir.mkdir(exist_ok=True)
    doc = {
        "show": "Show",
        "names": ["Luffy", "Nami"],
        "phrases": ["Going Merry"],
        "hard_fixes": {"lucy": "Luffy", "the sunny ship": "Thousand Sunny"},
        "initial_prompt": "This is Show. Spell names correctly: Luffy, Nami.",
        "acquired": {"x": 1},
        **cfg,
    }
    (gdir / "Show.json").write_text(json.dumps(doc))
    return str(gdir)


def _episodes(tmp_path, names=("ep1.mkv", "ep2.mkv"), strata=None):
    d = tmp_path / "media" / "Show" / "Season 1"
    d.mkdir(parents=True, exist_ok=True)
    lines = []
    for i, n in enumerate(names):
        (d / n).write_bytes(b"x")
        lines.append(str(d / n) + (f"\t{strata[i]}" if strata and strata[i] else ""))
    f = tmp_path / "episodes.txt"
    f.write_text("# comment\n\n" + "\n".join(lines) + "\n")
    return str(f), [str(d / n) for n in names]


def _prep(tmp_path, monkeypatch, texts=None, **cfg):
    gdir = _glossaries(tmp_path, **cfg)
    eps, vids = _episodes(tmp_path)
    texts = texts or {v: REFERENCE for v in vids}
    calls = []
    monkeypatch.setattr(mine_glossary, "eng_sub_text", lambda v: calls.append(v) or texts[v])
    out = str(tmp_path / "prep.jsonl")
    assert gab.main(["prep", "--episodes", eps, "--glossaries", gdir, "--out", out]) == 0
    return out, gdir, vids, calls


def test_prep_row_holds_reference_terms_three_prompts_and_inventory(tmp_path, monkeypatch):
    out, gdir, vids, _ = _prep(tmp_path, monkeypatch)
    row = gab.read_jsonl(out)[vids[0]]
    assert row["show"] == "Show" and row["stratum"] == "S1" and row["glossary"] == "Show.json"
    assert row["reference"] == REFERENCE.strip() and not row["no_reference"]
    assert row["baseline_terms"] == ["Alabasta", "Luffy"]
    assert row["baseline_prompt"] == "Names and terms used in this episode: Alabasta, Luffy"
    assert row["full_prompt"] == "This is Show. Spell names correctly: Luffy, Nami."  # the stored prompt, via prompt_for
    assert row["none_prompt"].startswith("This is Show, a Japanese anime (English dub).")  # the neutral sentence
    assert set(row["inventory"]) == {"Luffy", "Nami", "Going Merry", "Thousand Sunny"}  # names, phrases, hard_fixes values
    assert row["prompt_kind"] == "stored" and row["mine_template"] is False and row["has_hard_fixes"] and row["has_acquired"]
    assert len(row["glossary_sha256"]) == 64


def test_prep_records_the_mine_template_and_a_neutral_full_prompt(tmp_path, monkeypatch):
    out, _, vids, _ = _prep(
        tmp_path, monkeypatch, initial_prompt="This is Show, a Japanese anime (English dub). Spell names correctly: Luffy"
    )
    assert gab.read_jsonl(out)[vids[0]]["mine_template"] is True
    (tmp_path / "b").mkdir()
    out2, _, vids2, _ = _prep(tmp_path / "b", monkeypatch, initial_prompt="")
    row = gab.read_jsonl(out2)[vids2[0]]
    assert row["prompt_kind"] == "neutral" and row["full_prompt"] == row["none_prompt"]


def test_prep_is_resumable_and_skips_finished_episodes(tmp_path, monkeypatch, capsys):
    out, gdir, vids, calls = _prep(tmp_path, monkeypatch)
    assert calls == vids
    eps = str(tmp_path / "episodes.txt")
    assert gab.main(["prep", "--episodes", eps, "--glossaries", gdir, "--out", out]) == 0
    assert calls == vids  # the second run read no subtitle track
    assert "2 already done" in capsys.readouterr().out
    assert len(open(out).read().splitlines()) == 2


def test_prep_after_a_crash_keeps_a_torn_last_line_from_poisoning_the_next_row(tmp_path, monkeypatch):
    out, gdir, vids, calls = _prep(tmp_path, monkeypatch)
    with open(out, "ab") as f:
        f.write(b'{"id": "torn')  # a crash mid-write, no newline
    gab.append_jsonl(out, {"id": "new", "x": 1})
    assert gab.read_jsonl(out)["new"]["x"] == 1 and set(vids) <= set(gab.read_jsonl(out))


def test_prep_writes_an_error_row_for_an_episode_with_no_glossary_and_retries_it(tmp_path, monkeypatch):
    gdir = _glossaries(tmp_path)
    d = tmp_path / "media" / "Other Show"
    d.mkdir(parents=True)
    vid = str(d / "e.mkv")
    eps = tmp_path / "episodes.txt"
    eps.write_text(vid + "\n")
    monkeypatch.setattr(mine_glossary, "eng_sub_text", lambda v: REFERENCE)
    out = str(tmp_path / "prep.jsonl")
    assert gab.main(["prep", "--episodes", str(eps), "--glossaries", gdir, "--out", out]) == 1
    assert "no glossary" in gab.read_jsonl(out)[vid]["error"]
    (d.parent / "Show").mkdir()  # not it: the match is by ancestor directory name
    os.rename(os.path.join(gdir, "Show.json"), os.path.join(gdir, "Other Show.json"))
    assert gab.main(["prep", "--episodes", str(eps), "--glossaries", gdir, "--out", out]) == 0
    assert "error" not in gab.read_jsonl(out)[vid]  # the latest row wins


def test_prep_without_a_stratum_defaults_by_reference_and_says_so(tmp_path, monkeypatch, capsys):
    gdir = _glossaries(tmp_path)
    eps, vids = _episodes(tmp_path)
    monkeypatch.setattr(mine_glossary, "eng_sub_text", lambda v: REFERENCE if v == vids[0] else "")
    out = str(tmp_path / "prep.jsonl")
    gab.main(["prep", "--episodes", eps, "--glossaries", gdir, "--out", out])
    rows = gab.read_jsonl(out)
    assert rows[vids[0]]["stratum"] == "S1" and rows[vids[1]]["stratum"] == "S3"
    assert "defaulting to S3" in capsys.readouterr().out


def test_episodes_file_rejects_an_unknown_stratum(tmp_path):
    f = tmp_path / "e.txt"
    f.write_text("/m/Show/a.mkv\tS2\n")
    with pytest.raises(ValueError, match="S2"):
        gab.parse_episodes(str(f))


def test_an_episode_whose_only_english_track_is_our_own_dubtitle_has_no_reference(tmp_path, monkeypatch):
    """The muxed-track guard, through the REAL eng_sub_text with a stubbed ffprobe: a library that is already muxed must not be
    scored against DubTitlerr's own output."""
    gdir = _glossaries(tmp_path)
    eps, vids = _episodes(tmp_path, names=("ep1.mkv",))
    ours = {"index": 2, "codec_name": "ass", "tags": {"language": "eng", "title": common.TRACK_NAME}}
    ran = []

    def run(cmd, **kw):
        ran.append(cmd[0])
        return types.SimpleNamespace(stdout=json.dumps({"streams": [ours]}), returncode=0)

    monkeypatch.setattr(mine_glossary, "subprocess", types.SimpleNamespace(run=run, DEVNULL=-3))
    out = str(tmp_path / "prep.jsonl")
    assert gab.main(["prep", "--episodes", eps, "--glossaries", gdir, "--out", out]) == 0
    row = gab.read_jsonl(out)[vids[0]]
    assert row["no_reference"] and row["reference"] is None and row["baseline_terms"] == []
    assert row["baseline_prompt"] == row["none_prompt"]  # the Baseline collapses into None
    assert ran == ["ffprobe"]  # our track was never extracted


# ------------------------------------------------------------------------------------------------------------- transcribe


class _Seg:
    def __init__(self, start, end, words, text):
        self.start, self.end, self.text = start, end, text
        self.no_speech_prob, self.avg_logprob = 0.01, -0.2
        self.words = [types.SimpleNamespace(word=w, start=a, end=b, probability=0.9) for w, a, b in words]


class _FakeModel:
    def __init__(self, text="Lucy went to Alabasta."):
        self.calls = []
        self.text = text

    def transcribe(self, wav, **kw):
        self.calls.append(kw)
        ws = [(w, i * 0.4, i * 0.4 + 0.35) for i, w in enumerate(self.text.split())]
        return iter([_Seg(0.0, ws[-1][2], ws, self.text)]), None


def _fake_prod(has_audio=True):
    def extract(video, idx, wav):
        with open(wav, "wb") as f:
            f.write(b"x" * 2000)
        return True

    return types.SimpleNamespace(
        MODEL="default-model",
        COMPUTE="int8",
        ASR_DEVICE="cpu",
        MODEL_DIR="/models",
        eng_audio_index=lambda v: 1 if has_audio else None,
        extract_wav=extract,
        media_duration=lambda p: 12.0,
        audio_start_time=lambda v, i: 0.0,
        _apply_audio_start_offset=lambda w, s, d, o: d,
    )


@pytest.fixture
def no_restore(monkeypatch):
    monkeypatch.setattr(punctuation, "RESTORE_PUNCTUATION", "0")


def _transcribe(prep, arm, out, prod=None, model=None, extra=(), loads=None):
    args = gab.build_parser().parse_args(["transcribe", "--prep", prep, "--arm", arm, "--out", out, *extra])
    model = model or _FakeModel()

    def loader(p, m, c):
        (loads if loads is not None else []).append((m, c))
        return model

    return gab.run_transcribe(args, prod=prod or _fake_prod(), loader=loader), model


def test_transcribe_passes_each_arms_own_prompt_and_nothing_else_varies(tmp_path, monkeypatch, no_restore):
    prep, _, vids, _ = _prep(tmp_path, monkeypatch)
    row = gab.read_jsonl(prep)[vids[0]]
    seen = {}
    for arm in gab.ARMS:
        rc, model = _transcribe(prep, arm, str(tmp_path / "words" / arm))
        assert rc == 0
        seen[arm] = model.calls[0]
        assert seen[arm]["initial_prompt"] == row[arm + "_prompt"]
    assert len({seen[a]["initial_prompt"] for a in seen}) == 3
    rest = [{k: v for k, v in c.items() if k != "initial_prompt"} for c in seen.values()]
    assert rest[0] == rest[1] == rest[2]


def test_decode_kwargs_match_the_production_transcribe_call():
    """Parse generate.py: every keyword of its WMODEL.transcribe(...) call must be ours with the same literal value (the beam
    and the prompt are the two names it computes)."""
    tree = ast.parse(open(os.path.join(REPO, "generate.py")).read())
    call = next(
        n
        for n in ast.walk(tree)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "transcribe" and n.keywords
    )
    prod = {k.arg: ast.literal_eval(k.value) for k in call.keywords if isinstance(k.value, ast.Constant)}
    ours = gab.decode_kwargs("P", 7)
    assert {k.arg for k in call.keywords} == set(ours)
    for k, v in prod.items():
        assert ours[k] == v, k


def test_transcribe_writes_a_words_file_per_episode_in_the_production_shape(tmp_path, monkeypatch, no_restore):
    prep, _, vids, _ = _prep(tmp_path, monkeypatch)
    out = str(tmp_path / "words")
    assert _transcribe(prep, "full", out)[0] == 0
    row = gab.read_jsonl(prep)[vids[0]]
    doc = json.load(open(gab.words_path(out, row)))
    assert doc["arm"] == "full" and doc["prompt"] == row["full_prompt"] and doc["audio_duration"] == 12.0
    assert doc["model"] == "default-model" and doc["compute_type"] == "int8" and doc["beam_size"] == 7
    assert doc["punctuation_restore"] is False  # recorded, because it changes where reflow cuts
    assert [w["text"] for w in doc["words"]] == ["Lucy", "went", "to", "Alabasta."]
    assert set(doc["words"][0]) == {"text", "start", "end", "prob", "seg"}
    assert doc["segments"][0].keys() == {"start", "end", "no_speech_prob"}
    assert sorted(os.listdir(os.path.dirname(vids[0]))) == ["ep1.mkv", "ep2.mkv"]  # nothing written next to the media


def test_transcribe_defaults_are_logged(tmp_path, monkeypatch, no_restore, capsys):
    prep, *_ = _prep(tmp_path, monkeypatch)
    loads = []
    _transcribe(prep, "full", str(tmp_path / "w"), loads=loads)
    out = capsys.readouterr().out
    assert loads == [("default-model", "int8")]
    assert "--model not given, using generate.MODEL='default-model'" in out
    assert "--compute-type not given, using generate.COMPUTE='int8'" in out
    assert "punctuation restoration is OFF" in out
    loads.clear()
    _transcribe(prep, "full", str(tmp_path / "w2"), loads=loads, extra=("--model", "m2", "--compute-type", "float16"))
    assert loads == [("m2", "float16")]


def test_transcribe_is_resumable_and_does_not_reload_the_model(tmp_path, monkeypatch, no_restore):
    prep, *_ = _prep(tmp_path, monkeypatch)
    out = str(tmp_path / "words")
    loads = []
    _, model = _transcribe(prep, "full", out, loads=loads)
    assert len(model.calls) == 2 and len(loads) == 1
    _, again = _transcribe(prep, "full", out, loads=loads)
    assert again.calls == [] and len(loads) == 1  # all done: no decode and no model load


def test_transcribe_redoes_an_errored_episode_and_one_decoded_with_a_different_prompt(tmp_path, monkeypatch, no_restore):
    prep, _, vids, _ = _prep(tmp_path, monkeypatch)
    out = str(tmp_path / "words")
    assert _transcribe(prep, "full", out, prod=_fake_prod(has_audio=False))[0] == 1  # an error is a file, not a guess
    row = gab.read_jsonl(prep)[vids[0]]
    assert json.load(open(gab.words_path(out, row)))["error"] == "no-eng-dub"
    rc, model = _transcribe(prep, "full", out)
    assert rc == 0 and len(model.calls) == 2
    stale = json.load(open(gab.words_path(out, row)))
    stale["prompt"] = "an older prompt"
    json.dump(stale, open(gab.words_path(out, row), "w"))
    _, model = _transcribe(prep, "full", out)
    assert len(model.calls) == 1  # only the stale one


def test_transcribe_skips_the_baseline_pass_where_its_prompt_equals_none(tmp_path, monkeypatch, no_restore, capsys):
    gdir = _glossaries(tmp_path)
    eps, vids = _episodes(tmp_path)
    monkeypatch.setattr(mine_glossary, "eng_sub_text", lambda v: REFERENCE if v == vids[0] else "")
    prep = str(tmp_path / "prep.jsonl")
    gab.main(["prep", "--episodes", eps, "--glossaries", gdir, "--out", prep])
    _, model = _transcribe(prep, "baseline", str(tmp_path / "words" / "baseline"))
    assert len(model.calls) == 1  # ep1 only
    assert "pass skipped" in capsys.readouterr().out


def test_transcribe_limit_spreads_across_shows_and_replicate_is_recorded(tmp_path, monkeypatch, no_restore):
    rows = [{"id": f"/m/{s}/{i}.mkv", "show": s} for s in ("A", "B") for i in range(3)]
    assert [r["show"] for r in gab.pick_rows(rows, 4)] == ["A", "B", "A", "B"]
    assert len(gab.pick_rows(rows, None)) == 6
    prep, _, vids, _ = _prep(tmp_path, monkeypatch)
    out = str(tmp_path / "words" / "full-r2")
    _, model = _transcribe(prep, "full", out, extra=("--replicate", "2", "--limit", "1"))
    assert len(model.calls) == 1
    row = gab.read_jsonl(prep)[sorted(vids)[0]]
    assert json.load(open(gab.words_path(out, row)))["replicate"] == 2


def test_transcribe_leaves_the_punctuation_restorer_off_the_media_directory(tmp_path, monkeypatch):
    """restore() with a stem records unresolved cases beside the media; the transcribe loop passes none."""
    prep, *_ = _prep(tmp_path, monkeypatch)
    got = []
    monkeypatch.setattr(punctuation, "RESTORE_PUNCTUATION", "1")
    monkeypatch.setattr(punctuation, "RESTORE_PROBLEM", "")
    monkeypatch.setattr(punctuation, "restore", lambda words, segments, rec=None, stem=None: got.append(stem))
    _transcribe(prep, "full", str(tmp_path / "words"))
    assert got == [None, None]


# ---------------------------------------------------------------------------------------------------------------- replay


def _words_doc(text="Lucy went to Alabasta."):
    ws = [{"text": w, "start": i * 0.4, "end": i * 0.4 + 0.35, "prob": 0.9, "seg": 0} for i, w in enumerate(text.split())]
    return {
        "schema": 1,
        "words": ws,
        "segments": [{"start": 0.0, "end": ws[-1]["end"], "no_speech_prob": 0.01}],
        "audio_duration": 30.0,
    }


def _stage_words(tmp_path, prep, arm_texts):
    rows = gab.good_rows(prep)
    for arm, text in arm_texts.items():
        for r in rows:
            gab.write_json(gab.words_path(str(tmp_path / "words" / arm), r), {**_words_doc(text), "arm": arm})
    return str(tmp_path / "words")


def _replay(tmp_path, prep, gdir, words):
    cards = str(tmp_path / "cards")
    assert gab.main(["replay", "--prep", prep, "--words", words, "--glossaries", gdir, "--out", cards]) == 0
    return cards


def test_replay_swaps_the_correction_glossary_per_cell_and_restores_generate_gloss(tmp_path, monkeypatch):
    prep, gdir, vids, _ = _prep(tmp_path, monkeypatch)
    words = _stage_words(tmp_path, prep, {a: "Lucy went to Alabasta." for a in gab.ARMS})
    before = (generate.GLOSS, generate.UID, generate.GID)
    cards = _replay(tmp_path, prep, gdir, words)
    assert (generate.GLOSS, generate.UID, generate.GID) == before  # restored
    row = gab.read_jsonl(prep)[vids[0]]
    cells = json.load(open(os.path.join(cards, row["key"] + ".cards.json")))["cells"]
    assert len(cells) == 10  # 3 prompts x 3 glossaries, plus the Verbatim difflib cell
    text = lambda c: " ".join(cells[c]["cards"])  # noqa: E731
    assert "Luffy" in text("full|full")  # hard_fixes lucy -> Luffy
    assert "Lucy" in text("full|none") and "Lucy" in text("full|baseline")  # the other glossaries do not fix it
    assert gab.VERBATIM_CELL in cells


def test_replay_restores_generate_gloss_even_when_the_text_tier_raises(tmp_path, monkeypatch):
    prep, gdir, vids, _ = _prep(tmp_path, monkeypatch)
    words = _stage_words(tmp_path, prep, {"none": "Lucy went to Alabasta."})
    before = generate.GLOSS
    monkeypatch.setattr(generate, "text_stages", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    with pytest.raises(RuntimeError):
        gab.cmd_replay(types.SimpleNamespace(prep=prep, words=words, glossaries=gdir, out=str(tmp_path / "cards")))
    assert generate.GLOSS is before


def test_replay_writes_nothing_beside_the_media(tmp_path, monkeypatch):
    prep, gdir, vids, _ = _prep(tmp_path, monkeypatch)
    media = os.path.dirname(vids[0])
    snapshot = sorted(os.listdir(media))
    words = _stage_words(tmp_path, prep, {a: "Lucy went to Alabasta." for a in gab.ARMS})
    _replay(tmp_path, prep, gdir, words)
    assert sorted(os.listdir(media)) == snapshot
    assert not [f for f in os.listdir(tmp_path) if f.endswith((".srt", ".json")) and f not in ("episodes.txt", "prep.jsonl")]


def test_replay_reuses_the_none_words_for_a_baseline_with_no_terms(tmp_path, monkeypatch):
    prep, gdir, vids, _ = _prep(tmp_path, monkeypatch, texts=None)
    monkeypatch.setattr(mine_glossary, "eng_sub_text", lambda v: "")
    os.remove(prep)
    eps = str(tmp_path / "episodes.txt")
    gab.main(["prep", "--episodes", eps, "--glossaries", gdir, "--out", prep])
    words = _stage_words(
        tmp_path, prep, {"full": "Lucy went to Alabasta.", "none": "Lucy walked to Alabasta."}
    )  # no baseline dir
    cards = _replay(tmp_path, prep, gdir, words)
    row = gab.read_jsonl(prep)[vids[0]]
    doc = json.load(open(os.path.join(cards, row["key"] + ".cards.json")))
    assert doc["missing"] == []
    assert "walked" in " ".join(doc["cells"]["baseline|none"]["cards"])


def test_replay_is_resumable_and_completes_a_partial_episode(tmp_path, monkeypatch, capsys):
    prep, gdir, vids, _ = _prep(tmp_path, monkeypatch)
    words = _stage_words(tmp_path, prep, {"none": "Lucy went to Alabasta."})
    cards = _replay(tmp_path, prep, gdir, words)
    row = gab.read_jsonl(prep)[vids[0]]
    path = os.path.join(cards, row["key"] + ".cards.json")
    assert sorted(json.load(open(path))["missing"]) == ["baseline", "full"]
    words = _stage_words(tmp_path, prep, {a: "Lucy went to Alabasta." for a in gab.ARMS})
    capsys.readouterr()
    _replay(tmp_path, prep, gdir, words)
    assert json.load(open(path))["missing"] == []
    capsys.readouterr()
    _replay(tmp_path, prep, gdir, words)
    assert "2 already done" in capsys.readouterr().out


def test_replay_refuses_a_glossary_that_changed_since_prep(tmp_path, monkeypatch, capsys):
    prep, gdir, vids, _ = _prep(tmp_path, monkeypatch)
    words = _stage_words(tmp_path, prep, {"none": "Lucy went to Alabasta."})
    with open(os.path.join(gdir, "Show.json"), "a") as f:
        f.write(" ")
    cards = str(tmp_path / "cards")
    gab.main(["replay", "--prep", prep, "--words", words, "--glossaries", gdir, "--out", cards])
    assert "changed since prep" in capsys.readouterr().out
    assert not os.path.isdir(cards) or not os.listdir(cards)


def test_replay_records_a_cascade_failure_as_an_error_cell_never_as_empty_cards(tmp_path, monkeypatch):
    prep, gdir, vids, _ = _prep(tmp_path, monkeypatch)
    words = _stage_words(tmp_path, prep, {"none": "Lucy went to Alabasta."})
    monkeypatch.setattr(generate, "text_stages", lambda *a, **k: "cascade-infeasible")
    cards = _replay(tmp_path, prep, gdir, words)
    row = gab.read_jsonl(prep)[vids[0]]
    cells = json.load(open(os.path.join(cards, row["key"] + ".cards.json")))["cells"]
    assert cells["none|none"] == {"error": "text_stages returned 'cascade-infeasible'"}


def test_replay_replays_a_replicate_directory_on_its_diagonal_only(tmp_path, monkeypatch):
    prep, gdir, vids, _ = _prep(tmp_path, monkeypatch)
    words = _stage_words(tmp_path, prep, {a: "Lucy went to Alabasta." for a in gab.ARMS})
    rows = gab.good_rows(prep)
    gab.write_json(gab.words_path(os.path.join(words, "full-r2"), rows[0]), {**_words_doc("Lucy left Alabasta."), "arm": "full"})
    cards = _replay(tmp_path, prep, gdir, words)
    rep = json.load(open(os.path.join(cards, "replicates", "full-r2", rows[0]["key"] + ".cards.json")))
    assert list(rep["cells"]) == ["full|full"] and "Luffy" in " ".join(rep["cells"]["full|full"]["cards"])


# ----------------------------------------------------------------------------------------------------------------- score


def _scored(tmp_path, monkeypatch, per_arm):
    """prep + replay with each prompt arm's words from ``per_arm`` -> (prep, cards dir)."""
    reference = "We saw Luffy. We met Nami and Luffy. We saw Alabasta. We left Alabasta."
    gdir = _glossaries(tmp_path)
    eps, vids = _episodes(tmp_path)
    monkeypatch.setattr(mine_glossary, "eng_sub_text", lambda v: reference)
    prep = str(tmp_path / "prep.jsonl")
    gab.main(["prep", "--episodes", eps, "--glossaries", gdir, "--out", prep])
    words = _stage_words(tmp_path, prep, per_arm)
    return prep, _replay(tmp_path, prep, gdir, words)


def test_score_reports_full_beating_baseline_where_only_full_knows_the_name(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(gab, "_is_english", lambda w: w in {"we", "saw", "met", "and", "left", "lucy", "went", "to"})
    said = "We saw Lucy. We met Nami and Lucy. We saw Alabasta. We left Alabasta."
    prep, cards = _scored(tmp_path, monkeypatch, {"full": said, "baseline": said, "none": said})
    out, js = str(tmp_path / "r.md"), str(tmp_path / "r.json")
    assert gab.main(["score", "--prep", prep, "--cards", cards, "--out", out, "--json", js, "--seed", "3"]) == 0
    rep = json.load(open(js))
    s1 = rep["strata"]["S1"]
    assert s1["episodes"] == 2
    # Reference has Luffy x2, Nami x1, Alabasta x2 in the inventory. Only the Full glossary maps Lucy -> Luffy.
    assert s1["arms"]["Full"]["recall"]["mean"] == pytest.approx(5 / 5)
    assert s1["arms"]["Baseline"]["recall"]["mean"] == pytest.approx(
        3 / 5
    )  # Nami and Alabasta x2 right; both Luffys still "Lucy"
    assert s1["deltas"]["Full-Baseline"]["recall"]["mean"] > 0
    assert s1["arms"]["None"]["relative_wer"]["mean"] == 0.0  # None against itself
    assert "S2" in rep["strata"] and rep["strata"]["S2"]["arms"]["Baseline"]["cell"] == "none|none"
    assert len(s1["cells"]) == 10
    md = open(out).read()
    assert "## S1: 2 episode(s)" in md and "Verbatim difflib cell" in md


def test_score_is_deterministic_for_a_seed(tmp_path, monkeypatch):
    said = "We saw Lucy. We met Nami and Lucy. We saw Alabasta."
    prep, cards = _scored(tmp_path, monkeypatch, {a: said for a in gab.ARMS})
    outs = []
    for i in range(2):
        out, js = str(tmp_path / f"r{i}.md"), str(tmp_path / f"r{i}.json")
        gab.main(["score", "--prep", prep, "--cards", cards, "--out", out, "--json", js, "--seed", "5"])
        outs.append((open(out).read(), open(js).read()))
    assert outs[0] == outs[1]


def test_score_default_seed_is_logged_and_unscored_episodes_are_counted(tmp_path, monkeypatch, capsys):
    gdir = _glossaries(tmp_path)
    eps, vids = _episodes(tmp_path)
    monkeypatch.setattr(mine_glossary, "eng_sub_text", lambda v: "")
    prep = str(tmp_path / "prep.jsonl")
    gab.main(["prep", "--episodes", eps, "--glossaries", gdir, "--out", prep])
    cards = str(tmp_path / "cards")
    os.makedirs(cards)
    js = str(tmp_path / "r.json")
    gab.main(["score", "--prep", prep, "--cards", cards, "--out", str(tmp_path / "r.md"), "--json", js])
    assert "seed=0 (default)" in capsys.readouterr().out
    rep = json.load(open(js))
    assert rep["strata"] == {} and {u["reason"] for u in rep["unscored"]} == {"no reference"}


def test_noise_floor_is_the_larger_of_two_points_and_the_replicate_spread(tmp_path, monkeypatch):
    said = "We saw Luffy. We met Nami and Luffy. We saw Alabasta. We left Alabasta."
    prep, cards = _scored(tmp_path, monkeypatch, {a: said for a in gab.ARMS})
    rows = gab.good_rows(prep)
    inv = gab.build_inventories(rows)
    nf = gab.noise_floor(cards, rows, gab.load_cards(cards, rows), inv)
    assert nf["epsilon"] == gab.EPSILON_FLOOR and nf["replicates"] == {}  # no replicate pass yet
    rep_dir = os.path.join(cards, "replicates", "full-r2")
    worse = ["We saw. We met. We saw Alabasta."]  # recall drops: Luffy and Nami gone
    gab.write_json(
        os.path.join(rep_dir, rows[0]["key"] + ".cards.json"), {"id": rows[0]["id"], "cells": {"full|full": {"cards": worse}}}
    )
    nf = gab.noise_floor(cards, rows, gab.load_cards(cards, rows), inv)
    assert nf["replicates"]["full-r2"]["episodes"] == 1
    assert (
        nf["epsilon"] == pytest.approx(nf["replicates"]["full-r2"]["mean_abs_recall_diff"]) and nf["epsilon"] > gab.EPSILON_FLOOR
    )


def test_inventory_is_the_union_with_per_source_labels():
    rows = [
        {"show": "S", "inventory": ["Luffy", "Nami"], "baseline_terms": ["Luffy", "Vivi"]},
        {"show": "S", "inventory": ["Luffy"], "baseline_terms": ["Alabasta"]},
        {"show": "T", "inventory": ["Zoro"], "baseline_terms": []},
    ]
    inv = gab.build_inventories(rows)
    assert {k: e["source"] for k, e in inv["S"].items()} == {
        "luffy": "both",
        "nami": "full",
        "vivi": "baseline",
        "alabasta": "baseline",
    }
    assert set(inv["T"]) == {"zoro"}


def test_the_report_methodology_names_case_insensitive_matching_and_possessives():
    """I1: a reader of the report must know an inventory term matches in any case (a Baseline term that is also a common
    word, e.g. `Captain`, counts in lowercase speech too) and that a possessive is a separate inventory term."""
    md = gab.render_markdown({"seed": 7, "resamples": 2000, "strata": {}, "unscored": []})
    head = md.split("\n\n")[1]
    assert "case-insensitive" in head
    assert "possessive" in head
