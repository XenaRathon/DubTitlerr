"""Name-level scoring for the repair bake-off. Synthetic names and lines only."""

import json

import pytest

import glossary
import tools.bakeoff as bo
import tools.repair_name_score as rns


def _gloss(names=("Alder", "Bramble", "Cinder"), fixes=None):
    return glossary.load_dict({"names": list(names), "hard_fixes": dict(fixes or {})})


def _entries(gloss):
    return rns.glossary_name_entries(gloss)


def test_every_name_count_and_net():
    entries = _entries(_gloss())
    rows = [
        {"ref": "Alder waits at the gate.", "orig": "Alldr waits at the gate.", "out": "Alder waits at the gate."},
        {"ref": "Bramble runs.", "orig": "Bramble runs.", "out": "Brambl runs."},
        {"ref": "Nobody is here.", "orig": "Nobody is here.", "out": "Cinder is here."},
        {"ref": "Alder sings.", "orig": "Someone sings.", "out": "Someone sings."},
        {"ref": "Cinder smiles.", "orig": "Cinder smiles!", "out": "Cinder smiles."},
    ]
    totals, _details = rns.score_rows(rows, entries)
    assert totals == {
        "fixed": 1,
        "broken": 1,
        "inserted": 1,
        "missed": 1,
        "unchanged_correct": 1,
        "net": -1,
    }


def test_aliases_match_case_and_punctuation_insensitively_as_whole_words():
    entries = _entries(_gloss(names=("Alder",), fixes={"Aldor": "Alder"}))
    totals, _ = rns.score_rows(
        [{"ref": "ALDOR, the brave!", "orig": "??? the brave!", "out": "Alder, the brave!"}],
        entries,
    )
    assert totals["fixed"] == 1 and totals["net"] == 1
    # An alias in the ASR line is the same name already present: repairing the spelling is unchanged-correct.
    totals, _ = rns.score_rows(
        [{"ref": "Alder waits.", "orig": "Aldor waits.", "out": "Alder waits."}],
        entries,
    )
    assert totals["unchanged_correct"] == 1 and totals["fixed"] == 0
    # Whole-word only: Alderwood is not Alder.
    totals, _ = rns.score_rows(
        [{"ref": "Alderwood gate.", "orig": "Alderwood gate.", "out": "Alderwood gate."}],
        entries,
    )
    assert totals == {
        "fixed": 0,
        "broken": 0,
        "inserted": 0,
        "missed": 0,
        "unchanged_correct": 0,
        "net": 0,
    }


def test_a_reference_spelling_absent_from_the_glossary_is_not_credited():
    """Matching is glossary-driven: Aeldor is not an alias of Alder, so the reference shows no Alder and
    repairing to the glossary spelling counts as inserted, not fixed (counts against the glossary)."""
    entries = _entries(_gloss(names=("Alder",)))
    totals, _ = rns.score_rows(
        [{"ref": "Aeldor guards the gate.", "orig": "Aeldor guards the gate.", "out": "Alder guards the gate."}],
        entries,
    )
    assert totals["fixed"] == 0 and totals["inserted"] == 1 and totals["net"] == -1


def test_an_empty_glossary_scores_all_zero_without_crashing():
    entries = _entries(_gloss(names=()))
    totals, details = rns.score_rows(
        [
            {"ref": "Alder waits.", "orig": "Alldr waits.", "out": "Alder waits."},
            {"ref": "Nobody is here.", "orig": "Nobody is here.", "out": "Alder is here."},
        ],
        entries,
    )
    assert totals == {
        "fixed": 0,
        "broken": 0,
        "inserted": 0,
        "missed": 0,
        "unchanged_correct": 0,
        "net": 0,
    }
    assert len(details) == 2 and details[0]["names"] == {}


def test_offline_cli_scores_an_existing_run_directory_without_any_model_call(tmp_path, monkeypatch, capsys):
    run = tmp_path / "run"
    run.mkdir()
    (run / "refs.json").write_text(
        json.dumps(
            {
                "conf": "ep.dubtitles.conf.json",
                "cards": 5,
                "targets": [
                    {"idx": 1, "text": "Alldr waits at the gate.", "ref": "Alder waits at the gate."},
                    {"idx": 2, "text": "Bramble runs.", "ref": "Bramble runs."},
                    {"idx": 3, "text": "Nobody is here.", "ref": "Nobody is here."},
                ],
            }
        )
    )
    (run / "arm-a.json").write_text(
        json.dumps(
            {
                "arm-a": [
                    {"orig": "Alldr waits at the gate.", "out": "Alder waits at the gate.", "admitted": True},
                    {"orig": "Bramble runs.", "out": "Brambl runs.", "admitted": False},
                    {"orig": "Nobody is here.", "out": "Cinder is here.", "admitted": True},
                ]
            }
        )
    )
    (run / "arm-b.json").write_text(
        json.dumps(
            {
                "arm-b": [
                    {
                        "orig": "Alldr waits at the gate.",
                        "out": "Alder waits at the gate.",
                        "ref": "Alder waits at the gate.",
                        "admitted": True,
                    },
                    {
                        "orig": "Nobody is here.",
                        "out": "Nobody is here.",
                        "ref": "Nobody is here.",
                        "admitted": False,
                    },
                ]
            }
        )
    )
    gpath = tmp_path / "g.json"
    gpath.write_text(json.dumps({"names": ["Alder", "Bramble", "Cinder"]}))
    out_json = tmp_path / "names.json"
    detail = tmp_path / "detail.jsonl"
    monkeypatch.setattr(bo, "ask", lambda *a, **k: pytest.fail("name scoring must not call a model"))
    monkeypatch.setattr(bo, "_post_json", lambda *a, **k: pytest.fail("name scoring must not use the network"))
    monkeypatch.setattr(
        bo.sys,
        "argv",
        [
            "bakeoff",
            "--name-score",
            str(run),
            "--glossary",
            str(gpath),
            "--json",
            str(out_json),
            "--detail",
            str(detail),
        ],
    )
    bo.main()
    out = capsys.readouterr().out
    assert "| arm | fixed | broken | inserted | missed | unchanged-correct | net |" in out
    assert "| arm-a | 1 | 1 | 1 | 0 | 0 | -1 |" in out
    assert "Alldr" not in out and "Allder" not in out  # summary is counts only
    report = json.loads(out_json.read_text())
    assert report["arms"]["arm-a"] == {
        "fixed": 1,
        "broken": 1,
        "inserted": 1,
        "missed": 0,
        "unchanged_correct": 0,
        "net": -1,
    }
    assert report["arms"]["arm-b"]["fixed"] == 1 and report["arms"]["arm-b"]["net"] == 1
    lines = [json.loads(line) for line in detail.read_text().splitlines()]
    assert lines and lines[0]["arm"] == "arm-a" and lines[0]["orig"] == "Alldr waits at the gate."


def test_rescoring_a_run_dir_that_holds_its_detail_file_gives_the_same_counts(tmp_path, monkeypatch, capsys):
    run = tmp_path / "run"
    run.mkdir()
    (run / "arm-a.json").write_text(
        json.dumps(
            {
                "arm-a": [
                    {
                        "orig": "Alldr waits at the gate.",
                        "out": "Alder waits at the gate.",
                        "ref": "Alder waits at the gate.",
                        "admitted": True,
                    },
                    {"orig": "Bramble runs.", "out": "Brambl runs.", "ref": "Bramble runs.", "admitted": False},
                    {"orig": "Nobody is here.", "out": "Cinder is here.", "ref": "Nobody is here.", "admitted": True},
                ]
            }
        )
    )
    gpath = tmp_path / "g.json"
    gpath.write_text(json.dumps({"names": ["Alder", "Bramble", "Cinder"]}))
    detail = run / "detail.jsonl"

    def score(out_json):
        monkeypatch.setattr(
            bo.sys,
            "argv",
            ["bakeoff", "--name-score", str(run), "--glossary", str(gpath), "--json", str(out_json), "--detail", str(detail)],
        )
        bo.main()
        capsys.readouterr()
        return json.loads(out_json.read_text())

    first = score(tmp_path / "names1.json")
    assert detail.exists()
    second = score(tmp_path / "names2.json")
    assert second == first
    assert second["arms"]["arm-a"] == {
        "fixed": 1,
        "broken": 1,
        "inserted": 1,
        "missed": 0,
        "unchanged_correct": 0,
        "net": -1,
    }


def test_caption_labels_and_sound_cues_never_count_as_spoken_names():
    entries = _entries(_gloss(names=("Alder", "Bramble", "Cinder")))
    totals, details = rns.score_rows(
        [
            {"ref": "[Alder laughs] (Bramble sighs) Cinder runs.", "orig": "Cinder runs.", "out": "Cinder runs."},
            {"ref": "Alder: Nobody is here.", "orig": "Nobody is here.", "out": "Nobody is here."},
            {"ref": "(Alder) [Bramble] waits.", "orig": "Someone waits.", "out": "Someone waits."},
        ],
        entries,
    )
    assert totals == {
        "fixed": 0,
        "broken": 0,
        "inserted": 0,
        "missed": 0,
        "unchanged_correct": 1,
        "net": 0,
    }
    assert details[0]["names"] == {"Cinder": "unchanged_correct"}
    assert details[1]["names"] == {}
    assert details[2]["names"] == {}


def test_spoken_text_strips_brackets_parentheses_and_a_leading_speaker_label():
    assert rns.spoken_text("[Alder laughing] Alder: (sighs) Alder waits.") == "Alder waits."
    assert rns.spoken_text("Alder says: wait.") == "Alder says: wait."


def test_spacing_plural_and_possessive_listed_name_forms_match():
    entries = _entries(_gloss(names=("Beastfolk", "Alder", "Joestar")))
    assert rns.present_indices("The Beast Folk gig.", entries) == {0}
    assert rns.present_indices("the Joestars arrive", entries) == {2}
    assert rns.present_indices("Joestar's house", entries) == {2}
    assert rns.present_indices("Joestars' house", entries) == {2}
    assert rns.present_indices("Alder's gate", entries) == {1}
    assert rns.present_indices("Alderwood gate", entries) == set()
    # A different listed character's full name is not a form of the nickname.
    nicknames = _entries(_gloss(names=("JoJo", "Jonathan")))
    assert rns.present_indices("Jonathan's line", nicknames) == {1}


def test_singular_and_plural_entries_match_one_occurrence_once():
    entries = rns.name_list_entries({"names": [{"name": "Joestar"}, {"name": "Joestars"}]})
    assert rns.present_indices("Stay with the Joestars!", entries) == {1}
    assert rns.present_indices("Joestar's house", entries) == {0}
    assert rns.present_indices("Joestar and the Joestars arrive", entries) == {0, 1}
