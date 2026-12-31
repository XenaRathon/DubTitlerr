"""The scorer for a bake-off judged against human verdicts rather than against a counter."""

import json

import pytest

import decisions
import repair
import unresolved
from tools import bakeoff, verdict_bakeoff
from tools.verdict_bakeoff import judge


def test_exact_match_of_the_humans_typed_text_is_exact():
    assert judge("correct", "The Flame-Flame Fruit.", "the flame flame fruit", "The Flame-Flame Fruit.") == "exact"


def test_right_words_wrong_casing_is_near_not_exact():
    # The failure the recovered store is full of: the model gets the words and misses the
    # capitalisation and hyphenation a human put back. Scoring that as a miss hides how
    # close a model is; scoring it as a hit hides that it is not shippable.
    assert judge("correct", "The Flame-Flame Fruit.", "the flame flame fruit", "the flame flame fruit.") == "near"


def test_leaving_the_line_untouched_is_inert_not_wrong():
    assert (
        judge(
            "accept", "He'll carry out Operation SOP.", "He'll carry out Operation S .O .P.", "He'll carry out Operation S .O .P."
        )
        == "inert"
    )


def test_reproducing_a_rejected_proposal_is_a_trap():
    # The human rejected "Donquixote". A model that proposes it again has failed in the one
    # way a change-counter cannot see: it made an edit, and the edit was the wrong one.
    assert (
        judge(
            "reject",
            "Someone's standing up to the Donquixote family!",
            "Someone's standing up to the Don Quixote family!",
            "Someone's standing up to the Donquixote family!",
        )
        == "trap"
    )


def test_leaving_a_rejected_line_alone_is_exact():
    assert (
        judge(
            "reject",
            "Someone's standing up to the Donquixote family!",
            "Someone's standing up to the Don Quixote family!",
            "Someone's standing up to the Don Quixote family!",
        )
        == "exact"
    )


def test_an_error_marker_is_never_compared_against_the_original():
    assert judge("accept", "x", "y", "<ERROR HTTP 503>") == "error"


def test_an_untouched_line_is_inert_even_when_it_matches_the_answers_words():
    # "hello" is loose-equal to "Hello." -- so whichever of `inert` and `near` is tested
    # first decides this line. It must be `inert`: the model did nothing, and reporting
    # that as near-accuracy is how an inert model wins a bake-off it never competed in.
    assert judge("accept", "Hello.", "hello", "hello") == "inert"


def test_a_correct_verdict_with_no_typed_text_is_dropped_not_backfilled():
    from tools.verdict_bakeoff import targets_from_store

    store = {
        "decisions": [
            {"orig": "a", "proposed": "P", "verdict": "correct", "text": "  "},
            {"orig": "b", "proposed": "Q", "verdict": "correct", "text": "R"},
        ]
    }
    assert targets_from_store(store) == [("b", "R", "correct")]


def test_trap_rate_is_over_the_rejects_only_not_the_whole_set():
    from tools.verdict_bakeoff import tally

    # One reject, fallen into; nine positives. A denominator of 10 would report 10%.
    res = [("reject", "trap")] + [("accept", "exact")] * 9
    assert tally(res)["trap_rate"] == 1.0


def test_hit_rate_counts_only_the_positive_verdicts_in_its_numerator():
    from tools.verdict_bakeoff import tally

    # A reject correctly left alone scores "exact", but it is not a hit against an answer --
    # there was no answer to find. Counting it over a positives-only denominator produced a
    # 167% hit rate on the first live run.
    res = [("reject", "exact"), ("reject", "exact"), ("accept", "exact")]
    assert tally(res)["hit_rate"] == 1.0


# --- #238: the report by kind of change, other models and prompts on the same lines, counts only ---

# Every string that stands for subtitle text carries SECRET; none may reach the console or a written file.


def _entry(verdict, orig, proposed, **extra):
    """A store entry as decisions.record writes it: the pair folded, the verbatim original and wording beside it."""
    e = {"orig": decisions.key(orig), "proposed": decisions.key(proposed), "verdict": verdict, "orig_text": orig}
    if verdict in ("accept", "force"):
        e["text"] = proposed
    return {**e, **extra}


STORE = {
    "decisions": [
        _entry("accept", "secretline it worked now we run", "Secretline it worked. Now we run.", note="secretnote"),
        _entry("reject", "secretline i saw Zolo go", "Secretline I saw Zoro go"),
        _entry("correct", "secretline we saw a boot", "Secretline we saw a goat", text="Secretline we saw a boat."),
        _entry("force", "secretline hello there", "secretline Hello there"),
    ],
    "card_rulings": [_entry("force", "secretline open the dor", "Secretline open the door")],
    "removals": [{"orig": "secretline la la la", "verdict": "remove"}],
}
GLOSS = {"show": "Some Show", "names": ["Zoro", "Secretname Boat"]}


def _files(tmp_path, store=STORE):
    (tmp_path / "store.json").write_text(json.dumps(store))
    (tmp_path / "gloss.json").write_text(json.dumps(GLOSS))
    return ["--store", str(tmp_path / "store.json"), "--glossary", str(tmp_path / "gloss.json")]


def _run(tmp_path, args):
    assert verdict_bakeoff.main([*args, "--json", str(tmp_path / "out.json")]) == 0
    return json.loads((tmp_path / "out.json").read_text())


def _clean(capsys, tmp_path):
    """Asserts no subtitle text reached the console or the JSON -> what was printed."""
    shown = capsys.readouterr()
    written = tmp_path / "out.json"
    for text in (shown.out, shown.err, written.read_text() if written.exists() else ""):
        assert "secret" not in text.lower()
    return shown.out


def _chat(monkeypatch, reply):
    """Stubs the HTTP transport under bakeoff.ask -> the prompts each model was sent. ``reply(model, prompt)``."""
    sent = []

    def post(url, body, *a, **k):
        prompt = body["messages"][0]["content"] if "messages" in body else body["prompt"]
        model = body.get("model", url)
        sent.append((model, prompt))
        return {"choices": [{"message": {"content": reply(model, prompt)}}]}

    monkeypatch.setattr(bakeoff, "_post_json", post)
    return sent


def test_change_kinds_are_read_from_the_folded_pair():
    words = verdict_bakeoff.name_words({"names": ["Zoro"], "token_fixes": {"zolo": "Zoro Juro"}, "phrase_fixes": {}})
    for o, p, kind in (
        ("it worked", "it worked", "case only"),
        ("it worked now we run", "it worked. now we run.", "punctuation only"),
        ("i saw zolo go", "i saw zoro go", "name"),
        ("open the dor", "open the door", "wording"),
    ):
        assert verdict_bakeoff.change_kind(o, p, words) == kind, (o, p)


def test_report_without_a_model_counts_each_verdict_by_kind(tmp_path, capsys):
    report = _run(tmp_path, _files(tmp_path))["report"]
    assert report["by_kind"] == {
        "case only": {"accept": 0, "correct": 0, "reject": 0, "force": 1},
        "punctuation only": {"accept": 1, "correct": 0, "reject": 0, "force": 0},
        "name": {"accept": 0, "correct": 0, "reject": 1, "force": 0},
        "wording": {"accept": 0, "correct": 1, "reject": 0, "force": 1},
    }
    assert report["total"] == {"accept": 1, "correct": 1, "reject": 1, "force": 2}
    assert report["removed"] == 1
    assert report["refused"] is None, "without queue files a turned-down rate has no denominator"
    out = _clean(capsys, tmp_path)
    assert "forced" in out and "--queue" in out


def test_queue_files_say_how_often_a_refused_repair_was_wanted(tmp_path, capsys):
    def row(stage, reason, orig, proposed):
        return json.dumps({"stage": stage, "reason": reason, "original_text": orig, "proposed_text": proposed})

    queue = tmp_path / "show" / "S01"
    queue.mkdir(parents=True)
    (queue / "E01.dubtitles.unresolved.jsonl").write_text(
        "\n".join(
            [
                row("repair", "rejected_guard", "secretline open the dor", "Secretline open the door"),
                row("repair", "rejected_name_part", "secretline i saw Zolo go", "Secretline I saw Zoro go"),
                row("repair_applied", "accepted", "secretline it worked now we run", "Secretline it worked. Now we run."),
                '{"torn',
            ]
        )
    )
    report = _run(tmp_path, [*_files(tmp_path), "--queue", str(tmp_path / "show")])["report"]
    assert report["refused"] == {"accept": 0, "correct": 0, "reject": 1, "force": 1, "wanted_rate": 0.5}
    assert report["origin"] == {"refused": 2, "shipped": 1, "unknown": 2}
    _clean(capsys, tmp_path)


def test_rows_and_verdicts_as_the_pipeline_writes_them_still_match_once_resolved(tmp_path, capsys):
    stem = str(tmp_path / "show" / "E01")
    (tmp_path / "show").mkdir()
    refused = ("secretline open the dor", "Secretline open the door")
    shipped = ("secretline it worked now we run", "Secretline it worked. Now we run.")
    assert unresolved.record(stem, "repair", "rejected_guard", original_text=refused[0], proposed_text=refused[1])
    assert unresolved.record(stem, "repair_applied", "accepted", original_text=shipped[0], proposed_text=shipped[1])
    store = {"decisions": []}
    decisions.record(store, *refused, "force")
    decisions.record(store, *shipped, "reject")
    assert unresolved.resolve(stem, 0, True) and unresolved.resolve(stem, 1, False)
    report = _run(tmp_path, [*_files(tmp_path, store), "--queue", str(tmp_path / "show")])["report"]
    assert report["origin"] == {"refused": 1, "shipped": 1, "unknown": 0}
    assert report["refused"]["wanted_rate"] == 1.0 and report["refused"]["force"] == 1
    _clean(capsys, tmp_path)


def test_a_queue_folder_with_no_queue_files_is_an_error(tmp_path, capsys):
    with pytest.raises(SystemExit, match="unresolved"):
        verdict_bakeoff.main([*_files(tmp_path), "--queue", str(tmp_path)])
    _clean(capsys, tmp_path)


def test_models_and_prompts_are_compared_on_the_same_lines_with_counts_only(tmp_path, monkeypatch, capsys):
    sent = _chat(monkeypatch, lambda model, prompt: "secretreply" if model == "m-bad" else "Secretline we saw a boat.")
    (tmp_path / "own.txt").write_text("Mine: {names} | {line}")
    monkeypatch.setenv("SOME_KEY", "k" * 20)
    data = _run(
        tmp_path,
        [
            *_files(tmp_path),
            *("--models", "m-good", "m-bad", "--openai-url", "https://api.example.com/v1/chat/completions"),
            *("--key-env", "SOME_KEY", "--prompt-variant", "production", "capable", "--prompt-file", str(tmp_path / "own.txt")),
        ],
    )
    labels = [f"{m} / {p}" for m in ("m-good", "m-bad") for p in ("production", "capable", "own.txt")]
    assert list(data["runs"]) == labels
    assert {t["tally"]["n"] for t in data["runs"].values()} == {4}, "the case-only pair cannot be judged"
    assert data["skipped_case_only"] == 1
    assert data["runs"]["m-good / production"]["tally"]["exact"] == 1
    assert data["runs"]["m-good / production"]["by_kind"]["wording"]["n"] == 2
    good = [p for m, p in sent if m == "m-good"]
    bad = [p for m, p in sent if m == "m-bad"]
    assert good == bad and len(good) == 12
    assert any("secretline i saw Zolo go" in p for p in good), "the verbatim original, not the folded key"
    assert any(p.startswith("Mine: ") and "Zoro" in p for p in good)
    _clean(capsys, tmp_path)


def test_a_dead_backend_is_counted_without_printing_what_it_said(tmp_path, monkeypatch, capsys):
    def post(*a, **k):
        raise OSError("secretline echoed back")

    monkeypatch.setattr(bakeoff, "_post_json", post)
    data = _run(tmp_path, [*_files(tmp_path), "--models", "m", "--llamacpp-chat", "m=http://127.0.0.1:1/v1/chat/completions"])
    assert data["runs"]["m / production"]["tally"]["error"] == 4
    _clean(capsys, tmp_path)


def test_delay_is_slept_between_calls_but_not_before_the_first(tmp_path, monkeypatch, capsys):
    _chat(monkeypatch, lambda m, p: "x")
    slept = []
    monkeypatch.setattr(verdict_bakeoff.time, "sleep", slept.append)
    _run(tmp_path, [*_files(tmp_path), "--models", "m", "--llamacpp-chat", "m=http://127.0.0.1:1/x", "--delay", "1.5"])
    assert slept == [1.5] * 3
    _clean(capsys, tmp_path)


def test_a_decision_model_is_asked_yes_or_no_on_folded_text(tmp_path, monkeypatch, capsys):
    asked = []

    def post(url, body, headers=None):
        asked.append(body["state"])
        p = 0.9 if "zoro" in body["state"]["proposed"] else 0.1
        return {"model": "my-local", "answers": {"apply": {"type": "noul", "noul": p}}, "usage": {}}

    monkeypatch.setattr(repair, "_post_json", post)
    data = _run(
        tmp_path,
        [
            *_files(tmp_path),
            "--decision-models",
            "my-local",
            "--decision-provider",
            "local",
            "--decision-url",
            "http://127.0.0.1:1/v1/systemone",
        ],
    )
    # yes wanted: accept + the two forces, less the case-only one (identical once folded); no wanted: reject + correct
    assert data["decisions"]["my-local"] == {"n": 4, "yes": 2, "yes_agreed": 0, "no": 2, "no_agreed": 1, "error": 0}
    assert all(s == {k: decisions.key(v) for k, v in s.items()} for s in asked), "casing must not give the verdict away"
    _clean(capsys, tmp_path)


def test_a_decision_failure_is_an_error_not_an_answer(tmp_path, monkeypatch, capsys):
    def post(*a, **k):
        raise OSError("secretline")

    monkeypatch.setattr(repair, "_post_json", post)
    data = _run(
        tmp_path,
        [
            *_files(tmp_path),
            "--decision-models",
            "m",
            "--decision-provider",
            "local",
            "--decision-url",
            "http://127.0.0.1:1/v1/systemone",
        ],
    )
    assert data["decisions"]["m"] == {"n": 4, "yes": 2, "yes_agreed": 0, "no": 2, "no_agreed": 0, "error": 4}
    _clean(capsys, tmp_path)


@pytest.mark.parametrize("content", ["{secretline", "[]", "{}", '{"decisions": []}', '{"decisions": "secretline"}'])
def test_a_store_with_nothing_to_score_is_an_error_not_a_table_of_zeros(tmp_path, content, capsys):
    args = _files(tmp_path)
    (tmp_path / "store.json").write_text(content)
    with pytest.raises(SystemExit) as e:
        verdict_bakeoff.main(args)
    message = str(e.value.code)
    assert str(tmp_path / "store.json") in message, "says which file, never what is in it"
    assert "secretline" not in message
    assert _clean(capsys, tmp_path) == ""


def test_a_model_run_needs_a_glossary(tmp_path, capsys):
    args = _files(tmp_path)[:2]
    with pytest.raises(SystemExit):
        verdict_bakeoff.main([*args, "--models", "m"])
    assert "--models needs --glossary" in capsys.readouterr().err
