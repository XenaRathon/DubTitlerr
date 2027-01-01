"""A line is also a repair target when a glossary name is in its reference cues, is not in the line, and a word of the
line looks like it (#459). No network. All names and lines are invented."""

import json

import pytest

import glossary
import repair

WORDS = "we saw the brim wall today old gate is waiting cedar cellar at".split()


@pytest.fixture(autouse=True)
def word_list(tmp_path, monkeypatch):
    path = tmp_path / "words"
    path.write_text("\n".join(WORDS), encoding="utf-8")
    monkeypatch.setattr(glossary, "WORDLIST_PATH", str(path))
    monkeypatch.setattr(glossary, "_WORDS", None)


def gl(names=("Brimwald",), phrases=()):
    return glossary.load_dict({"show": "Invented", "names": list(names), "phrases": list(phrases)})


def card(text="we saw the brim wall today", start=0.0, end=4.0, **extra):
    row = {"start": start, "end": end, "source_start": start, "source_end": end, "text": text}
    return {**row, "avg_logprob": -0.1, "no_speech_prob": 0.1, **extra}


def cue(text, start=0.0, end=4.0):
    return [(start, end, text)]


def selected(c, ivals, gloss=None):
    gloss = gloss or gl()
    assert not repair.is_target(c, gloss), "the fixture must be a line that only the reference rule could select"
    return repair.is_reference_target(c, ivals, repair.reference_name_entries(gloss))


def test_a_similar_spelling_of_a_name_in_the_reference_is_selected():
    assert selected(card(), cue("We saw Brimwald today."))


@pytest.mark.parametrize(
    "line, reference, gloss",
    [
        pytest.param("we saw the old gate", "We saw Brimwald.", gl(), id="no-similar-word"),
        pytest.param("we saw Brimwald today", "We saw Brimwald.", gl(), id="name-already-there"),
        pytest.param("toren is waiting", "Toren Brimwald is waiting.", gl((), ("Toren Brimwald",)), id="part-already-there"),
        pytest.param("we saw the cellar today", "We saw Cedar.", gl(("Cedar",)), id="ordinary-word-name"),
        pytest.param("we saw the brim wall today", "[BRIMWALD] We saw it.", gl(), id="caption-label-only"),
    ],
)
def test_lines_the_rule_leaves_alone(line, reference, gloss):
    assert not selected(card(line), cue(reference), gloss)


def test_a_reference_cue_at_another_time_does_not_count():
    assert not selected(card(), cue("We saw Brimwald.", 10.0, 14.0))


def test_the_speech_gate_still_applies():
    assert not selected(card(no_speech_prob=0.9), cue("We saw Brimwald."))


def test_a_bad_source_window_has_no_reference():
    assert not selected(card("brim wall", end=20.0), cue("Brimwald!", 0.0, 20.0))


def test_the_rule_is_off_and_says_so_without_the_word_list(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(glossary, "WORDLIST_PATH", str(tmp_path / "absent"))
    assert repair.reference_name_entries(gl()) == []
    assert "reference-name selection is off" in capsys.readouterr().out


def _run_process(tmp_path, monkeypatch, gloss):
    stem = str(tmp_path / "ep")
    conf_path = stem + repair.CONF_SUFFIX
    open(stem + repair.SRT_SUFFIX, "w").close()
    with open(conf_path, "w", encoding="utf-8") as f:
        json.dump([card()], f)
    prompts = []

    def llm(prompt, model=None):
        prompts.append(prompt)
        return "We saw Brimwald today."

    monkeypatch.setattr(repair, "find_video", lambda s: stem + ".mkv")
    monkeypatch.setattr(repair, "glossary_for", lambda video: gloss)
    monkeypatch.setattr(repair, "dialogue_intervals", lambda video: cue("We saw Brimwald today."))
    monkeypatch.setattr(repair, "llm", llm)
    return repair.process(conf_path), prompts


def test_process_sends_the_selected_line_to_the_model_with_its_reference(tmp_path, monkeypatch):
    status, prompts = _run_process(tmp_path, monkeypatch, gl())
    assert status == "repaired"
    assert len(prompts) == 1
    assert "<official_subtitle_reference>We saw Brimwald today.</official_subtitle_reference>" in prompts[0]


def test_process_stays_clean_without_a_glossary_name(tmp_path, monkeypatch):
    status, prompts = _run_process(tmp_path, monkeypatch, gl(()))
    assert status == "clean" and prompts == []
