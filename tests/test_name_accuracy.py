"""Finished-subtitle name accuracy measurement (#229). Invented data, no network."""

import json

import pytest

import glossary
import tools.bakeoff as bakeoff
import tools.name_accuracy as na


def _ts(sec):
    h = int(sec // 3600)
    m = int((sec % 3600) // 60)
    s = sec % 60
    return f"{h:02d}:{m:02d}:{int(s):02d},{int(round((s - int(s)) * 1000)):03d}"


def _write_srt(path, cues):
    lines = []
    for i, (start, end, text) in enumerate(cues, 1):
        lines.append(f"{i}\n{_ts(start)} --> {_ts(end)}\n{text}\n")
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def _card(start, end, text, avg_logprob=0.0):
    return {
        "start": start,
        "end": end,
        "source_start": start,
        "source_end": end,
        "avg_logprob": avg_logprob,
        "no_speech_prob": 0.1,
        "text": text,
    }


def _source(tmp_path, name, cards, gloss_cfg, name_list, cues, name_list_file=None):
    d = tmp_path / name
    d.mkdir(exist_ok=True)
    conf = d / f"{name}.dubtitles.conf.json"
    conf.write_text(json.dumps(cards), encoding="utf-8")
    gloss = d / f"{name}.glossary.json"
    gloss.write_text(json.dumps(gloss_cfg), encoding="utf-8")
    ref = _write_srt(d / f"{name}.srt", cues)
    out = {
        "id": name,
        "conf": str(conf),
        "glossary": str(gloss),
        "reference": str(ref),
    }
    if name_list is not None:
        nl = d / f"{name}.names.json"
        nl.write_text(json.dumps(name_list), encoding="utf-8")
        out["name_list"] = str(nl)
    if name_list_file is not None:
        out["name_list"] = str(name_list_file)
    return out


def _manifest(tmp_path, sources):
    path = tmp_path / "sources.json"
    path.write_text(json.dumps(sources), encoding="utf-8")
    return path


def _run(tmp_path, manifest, report_name="report.json", **extra):
    report = tmp_path / report_name
    cache = tmp_path / (report_name + ".replies.jsonl")
    argv = [
        "run",
        "--sources",
        str(manifest),
        "--model",
        "test-model",
        "--openai-url",
        "https://example.invalid/v1/chat/completions",
        "--key-env",
        "NAME_ACC_TEST_KEY",
        "--report",
        str(report),
        "--replies",
        str(cache),
    ]
    for key, value in extra.items():
        if isinstance(value, bool):
            if value:
                argv.append("--" + key.replace("_", "-"))
        else:
            argv.extend(["--" + key.replace("_", "-"), str(value)])
    na.main(argv)
    return json.loads(report.read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def _word_list(tmp_path, monkeypatch):
    """``run`` stops without the word list, which not every host has: give it an invented one."""
    path = tmp_path / "words"
    path.write_text("we saw the brim wall today\n", encoding="utf-8")
    monkeypatch.setattr(glossary, "WORDLIST_PATH", str(path))
    monkeypatch.setattr(glossary, "_WORDS", None)


@pytest.fixture(autouse=True)
def _key(monkeypatch):
    monkeypatch.setenv("NAME_ACC_TEST_KEY", "sk-test-secret-value-12345")


def _ep1_source(tmp_path, gloss_cfg=None, name_list=None):
    cards = [
        _card(0, 2, "Alder waits."),
        _card(3, 5, "Someone waits."),
        _card(6, 12, "Spondum drew his blade.", avg_logprob=-0.8),
        _card(13, 19, "The ship is here.", avg_logprob=-0.8),
    ]
    cues = [
        (0, 2, "Alder waits."),
        (3, 5, "Alder waits."),
        (6, 12, "Spandam drew his blade, sneering."),
        (13, 19, "The ship is here."),
    ]
    return _source(
        tmp_path,
        "ep1",
        cards,
        gloss_cfg if gloss_cfg is not None else {"names": ["Alder", "Spandam"]},
        name_list if name_list is not None else {"names": [{"name": "Alder"}, {"name": "Spandam"}]},
        cues,
    )


def _asr_line(prompt):
    return prompt.rsplit("ASR line: ", 1)[-1].split("\n", 1)[0]


def _ep1_replies(model, prompt, settings, key_env):
    asr = _asr_line(prompt)
    if asr == "Spondum drew his blade.":
        return "Spandam drew his blade.", 0.5, {"prompt_tokens": 10, "completion_tokens": 5, "cached_tokens": 0}
    if asr == "The ship is here.":
        return "The Alder ship is here.", 0.5, {"prompt_tokens": 10, "completion_tokens": 5, "cached_tokens": 0}
    raise AssertionError(f"unexpected prompt: {prompt}")


def test_one_command_reports_names_right_wrong_and_added_per_source_and_pooled(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(na.repair, "adds_unheard_name", lambda *a: False)  # the scorer needs an inserted name to count
    monkeypatch.setattr(na, "call_model", _ep1_replies)
    ep1 = _ep1_source(tmp_path)
    ep2 = _source(
        tmp_path,
        "ep2",
        [_card(0, 6, "Bramble runs.")],
        {"names": ["Bramble"]},
        {"names": [{"name": "Bramble"}]},
        [(0, 6, "Bramble runs.")],
    )
    manifest = _manifest(tmp_path, [ep1, ep2])
    detail = tmp_path / "detail.jsonl"
    report = _run(tmp_path, manifest, detail=detail)

    a = report["sources"]["ep1"]
    assert a["cards"] == 4 and a["targets"] == 2 and a["repaired"] == 2
    assert a["counts"] == {
        "fixed": 1,
        "broken": 0,
        "inserted": 1,
        "missed": 1,
        "unchanged_correct": 1,
        "net": 0,
        "names_right": 2,
        "names_wrong": 1,
        "names_added_not_spoken": 1,
    }
    b = report["sources"]["ep2"]
    assert b["cards"] == 1
    assert b["counts"]["names_right"] == 1
    assert b["counts"]["names_wrong"] == 0
    assert b["counts"]["names_added_not_spoken"] == 0
    pooled = report["pooled"]
    assert pooled["counts"]["names_right"] == 3
    assert pooled["counts"]["names_wrong"] == 1
    assert pooled["counts"]["names_added_not_spoken"] == 1
    assert pooled["sources"] == 2
    assert report["replies"] == {"reused": 0, "called": 2}
    rows = [json.loads(line) for line in detail.read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 5
    assert any(row["finished"] == "The Alder ship is here." for row in rows)
    out = capsys.readouterr().out
    assert "names right" in out and "pooled" in out.lower()


def test_finished_text_applies_accept_gate_and_glossary_correction(tmp_path, monkeypatch):
    def replies(model, prompt, settings, key_env):
        asr = _asr_line(prompt)
        if asr == "Spondum drew his blade.":
            return "Spondum drew his blade.", 0.4, None  # glossary.correct -> Spandam
        if asr == "That's enough of that, idiots!":
            return "Hold it, you brats!", 0.4, None  # rejected: lifts the reference
        if asr == "The ship is here.":
            return "<ERROR timeout>", 0.1, None
        raise AssertionError(prompt)

    monkeypatch.setattr(na, "call_model", replies)
    cards = [
        _card(0, 6, "Spondum drew his blade.", avg_logprob=-0.8),
        _card(7, 13, "That's enough of that, idiots!", avg_logprob=-0.8),
        _card(14, 20, "The ship is here.", avg_logprob=-0.8),
    ]
    cues = [
        (0, 6, "Spandam drew his blade, sneering."),
        (7, 13, "Hold it, you brats!"),
        (14, 20, "The ship is here."),
    ]
    src = _source(
        tmp_path,
        "ep",
        cards,
        {"names": ["Spandam"], "hard_fixes": {"spondum": "Spandam"}},
        {"names": [{"name": "Spandam"}]},
        cues,
    )
    manifest = _manifest(tmp_path, [src])
    detail = tmp_path / "detail.jsonl"
    report = _run(tmp_path, manifest, detail=detail)
    rows = [json.loads(line) for line in detail.read_text(encoding="utf-8").splitlines()]
    assert rows[0]["finished"] == "Spandam drew his blade."  # corrected, not the raw reply
    assert rows[1]["finished"] == "That's enough of that, idiots!"  # gate refused the reference lift
    assert rows[2]["finished"] == "The ship is here."  # error marker: no repair
    assert report["sources"]["ep"]["repaired"] == 1
    assert report["sources"]["ep"]["errors"] == 1
    # The error was not cached; the two successful replies were.
    cache_lines = (tmp_path / "report.json.replies.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(cache_lines) == 2


def test_scoring_uses_frozen_name_list_not_pipeline_glossary(tmp_path, monkeypatch):
    monkeypatch.setattr(
        na,
        "call_model",
        lambda model, prompt, settings, key_env: ("Alder waits.", 0.2, None),
    )
    cards = [
        _card(0, 6, "Alldr waits.", avg_logprob=-0.8),
        _card(7, 13, "Alder waits."),
    ]
    cues = [(0, 6, "Alder waits."), (7, 13, "Alder waits.")]
    name_list = {"names": [{"name": "Alder"}]}
    gloss_a = {"names": ["Alder"]}
    gloss_b = {"names": ["Alder", "Cinder"], "hard_fixes": {"alder": "Cinder"}}

    src_a = _source(tmp_path, "ep", cards, gloss_a, name_list, cues)
    report_a = _run(tmp_path, _manifest(tmp_path, [src_a]), report_name="a.json")
    # Same source id, glossary changed: extra name Cinder + a hard_fix that rewrites the reply text.
    src_b = _source(tmp_path, "ep", cards, gloss_b, name_list, cues)
    report_b = _run(tmp_path, _manifest(tmp_path, [src_b]), report_name="b.json")

    assert report_a["sources"]["ep"]["name_list_sha256"] == report_b["sources"]["ep"]["name_list_sha256"]
    # Non-target card text did not change, so Alder stays right even though the glossary now has Cinder
    # and a hard_fix that would rewrite "Alder" to "Cinder" if the scoring used the glossary.
    assert report_a["sources"]["ep"]["counts"]["unchanged_correct"] == 1
    assert report_b["sources"]["ep"]["counts"]["unchanged_correct"] == 1
    # The target reply text changed through glossary.correct, so the frozen-list score changed with it.
    assert report_a["sources"]["ep"]["counts"]["fixed"] == 1
    assert report_a["sources"]["ep"]["counts"]["missed"] == 0
    assert report_b["sources"]["ep"]["counts"]["fixed"] == 0
    assert report_b["sources"]["ep"]["counts"]["missed"] == 1
    # Cinder is not in the frozen name list, so it never counts even when the glossary carries it.
    assert report_b["sources"]["ep"]["counts"]["names_right"] == 1


def test_name_list_draft_coverage_and_mismatch_flag(tmp_path, monkeypatch):
    monkeypatch.setattr(
        na,
        "call_model",
        lambda model, prompt, settings, key_env: ("The guard Aeldor holds the gate.", 0.1, None),
    )
    lines = [
        "The guard Aeldor holds the gate.",
        "Today Bramble runs across the yard.",
        "Later Cinder waits by the door.",
    ]
    ref = _write_srt(tmp_path / "ref.srt", [(0, 5, lines[0]), (6, 10, lines[1]), (11, 15, lines[2])])
    ivals = na.load_reference_intervals(str(ref))
    ref_lines = [text for _, _, text in ivals]

    draft = na.draft_name_list(ref_lines)
    names = {entry["name"] for entry in draft["names"]}
    assert {"Aeldor", "Bramble", "Cinder"} <= names

    name_list_path = tmp_path / "names.json"
    name_list_path.write_text(
        json.dumps({"names": [{"name": "Alder", "aliases": ["Aeldor"]}, {"name": "Bramble"}]}),
        encoding="utf-8",
    )
    entries = na.load_name_list(str(name_list_path))
    coverage = na.coverage_report(ref_lines, entries)
    assert coverage["reference_names"] == 3
    assert coverage["covered_names"] == 2
    assert coverage["coverage"] == pytest.approx(2 / 3)
    assert coverage["uncovered"] == ["Cinder"]

    show = glossary.load_dict({"names": ["Alder", "Bramble"]})
    mismatches = na.reference_mismatches(show, ref_lines)
    assert {"show": "Alder", "reference": "Aeldor"} in mismatches
    assert not any(m["show"] == "Bramble" for m in mismatches)

    same_spelling = ["The guard Alder holds the gate.", "Today Bramble runs across the yard."]
    assert na.reference_mismatches(show, same_spelling) == []

    # The report carries coverage and the mismatch flag for the source.
    src = _source(
        tmp_path,
        "ep",
        [_card(0, 5, "The guard Aeldor holds the gate.")],
        {"names": ["Alder", "Bramble"]},
        json.loads(name_list_path.read_text(encoding="utf-8")),
        [(0, 5, "The guard Aeldor holds the gate."), (6, 10, lines[1]), (11, 15, lines[2])],
    )
    report = _run(tmp_path, _manifest(tmp_path, [src]))
    s = report["sources"]["ep"]
    assert s["coverage"]["reference_names"] == 3
    assert s["coverage"]["coverage"] == pytest.approx(2 / 3)
    assert s["mismatch"]["flagged"] is True
    assert {"show": "Alder", "reference": "Aeldor"} in s["mismatch"]["details"]


def test_draft_command_writes_list_and_refuses_overwrite_without_force(tmp_path, capsys):
    src = _source(
        tmp_path,
        "ep",
        [_card(0, 5, "The guard Aeldor holds the gate.")],
        {"names": ["Alder"]},
        None,
        [(0, 5, "The guard Aeldor holds the gate."), (6, 10, "Today Bramble runs across the yard.")],
    )
    manifest = _manifest(tmp_path, [src])
    out_dir = tmp_path / "drafts"
    na.main(["draft-names", "--sources", str(manifest), "--out-dir", str(out_dir)])
    drafted = out_dir / "ep.names.json"
    assert drafted.exists()
    doc = json.loads(drafted.read_text(encoding="utf-8"))
    assert {entry["name"] for entry in doc["names"]} >= {"Aeldor", "Bramble"}
    assert doc["draft"] is True
    capsys.readouterr()

    drafted.write_text('{"names": [{"name": "Checked"}]}', encoding="utf-8")
    na.main(["draft-names", "--sources", str(manifest), "--out-dir", str(out_dir)])
    assert json.loads(drafted.read_text(encoding="utf-8")) == {"names": [{"name": "Checked"}]}
    assert "already exists" in capsys.readouterr().out
    na.main(["draft-names", "--sources", str(manifest), "--out-dir", str(out_dir), "--force"])
    assert json.loads(drafted.read_text(encoding="utf-8"))["draft"] is True


def test_saved_replies_reused_only_for_identical_request(tmp_path, monkeypatch):
    calls = []

    def fake(model, prompt, settings, key_env):
        calls.append((model, prompt, settings["max_tokens"]))
        return "Spandam drew his blade.", 0.3, {"prompt_tokens": 12, "completion_tokens": 4, "cached_tokens": 0}

    monkeypatch.setattr(na, "call_model", fake)
    cards = [_card(0, 6, "Spondum drew his blade.", avg_logprob=-0.8)]
    cues = [(0, 6, "Spandam drew his blade, sneering.")]
    src = _source(
        tmp_path,
        "ep",
        cards,
        {"names": ["Spandam"]},
        {"names": [{"name": "Spandam"}]},
        cues,
    )
    manifest = _manifest(tmp_path, [src])

    cache = str(tmp_path / "shared.replies.jsonl")
    first = _run(tmp_path, manifest, report_name="r1.json", replies=cache)
    assert first["replies"] == {"reused": 0, "called": 1}
    assert len(calls) == 1
    assert first["sources"]["ep"]["counts"]["fixed"] == 1

    # Identical request: no model call, the saved reply is reused and the report says so.
    second = _run(tmp_path, manifest, report_name="r2.json", replies=cache)
    assert second["replies"] == {"reused": 1, "called": 0}
    assert len(calls) == 1
    assert second["sources"]["ep"]["counts"] == first["sources"]["ep"]["counts"]

    # A scoring-only change (name list) keeps the request identical: still reused.
    other_list = tmp_path / "other.names.json"
    other_list.write_text(json.dumps({"names": [{"name": "Spandam"}, {"name": "Alder"}]}), encoding="utf-8")
    src2 = {**src, "name_list": str(other_list)}
    third = _run(tmp_path, _manifest(tmp_path, [src2]), report_name="r3.json", replies=cache)
    assert third["replies"] == {"reused": 1, "called": 0}
    assert len(calls) == 1

    # A glossary change alters the prompt (glossary terms are in it): the model is called again.
    changed = tmp_path / "ep" / "ep.glossary.json"
    changed.write_text(json.dumps({"names": ["Spandam", "Zoro"]}), encoding="utf-8")
    fourth = _run(tmp_path, manifest, report_name="r4.json", replies=cache)
    assert fourth["replies"] == {"reused": 0, "called": 1}
    assert len(calls) == 2

    # A setting change (max_tokens) and a model change are different requests too.
    fifth = _run(tmp_path, manifest, report_name="r5.json", replies=cache, max_tokens=2048)
    assert fifth["replies"] == {"reused": 0, "called": 1}
    assert len(calls) == 3
    sixth = _run(tmp_path, manifest, report_name="r6.json", replies=cache, model="other-model")
    assert sixth["replies"] == {"reused": 0, "called": 1}
    assert len(calls) == 4


def test_saved_replies_survive_a_crash_mid_run_and_rerun_reuses_them(tmp_path, monkeypatch):
    cards = [
        _card(0, 6, "Spondum drew his blade.", avg_logprob=-0.8),
        _card(7, 13, "Alder waits at the gate.", avg_logprob=-0.8),
    ]
    cues = [
        (0, 6, "Spandam drew his blade, sneering."),
        (7, 13, "Alder waits at the gate."),
    ]
    src = _source(
        tmp_path,
        "ep",
        cards,
        {"names": ["Spandam", "Alder"]},
        {"names": [{"name": "Spandam"}, {"name": "Alder"}]},
        cues,
    )
    manifest = _manifest(tmp_path, [src])
    state = {"calls": 0, "fail_second": True}

    def crashy(model, prompt, settings, key_env):
        state["calls"] += 1
        if "Spondum" in prompt:
            return "Spandam drew his blade.", 0.2, None
        if state["fail_second"]:
            raise RuntimeError("simulated outage")
        return "Alder waits at the gate.", 0.2, None

    monkeypatch.setattr(na, "call_model", crashy)
    with pytest.raises(RuntimeError):
        _run(tmp_path, manifest, report_name="crash.json")
    cache = tmp_path / "crash.json.replies.jsonl"
    lines = [json.loads(line) for line in cache.read_text(encoding="utf-8").splitlines()]
    assert len(lines) == 1 and lines[0]["reply"] == "Spandam drew his blade."

    state["fail_second"] = False
    calls_before = state["calls"]
    report = _run(tmp_path, manifest, report_name="rerun.json", replies=str(cache))
    assert report["replies"] == {"reused": 1, "called": 1}
    assert state["calls"] == calls_before + 1


def test_report_states_wall_time_tokens_and_cost_per_22min(tmp_path, monkeypatch):
    usage = {"prompt_tokens": 100, "completion_tokens": 20, "cached_tokens": 40}
    monkeypatch.setattr(
        na,
        "call_model",
        lambda model, prompt, settings, key_env: ("Spandam drew his blade.", 1.5, usage),
    )
    src = _source(
        tmp_path,
        "ep",
        [_card(0, 660, "Spondum drew his blade.", avg_logprob=-0.8)],
        {"names": ["Spandam"]},
        {"names": [{"name": "Spandam"}]},
        [(0, 660, "Spandam drew his blade, sneering.")],
    )
    manifest = _manifest(tmp_path, [src])
    report = _run(tmp_path, manifest)
    s = report["sources"]["ep"]
    assert s["episode_duration_s"] == pytest.approx(660.0)
    assert s["wall_time_s"] == pytest.approx(1.5)
    assert s["tokens"]["prompt_tokens"] == 100
    assert s["tokens"]["completion_tokens"] == 20
    assert s["tokens"]["cached_tokens"] == 40
    assert s["tokens"]["total"] == 120
    expected_cost = (60 * 0.30 + 40 * 0.006 + 20 * 1.20) / 1_000_000
    assert s["estimated_cost_usd"] == pytest.approx(expected_cost)
    assert s["per_22min"]["wall_time_s"] == pytest.approx(3.0)
    assert s["per_22min"]["tokens"] == pytest.approx(240.0)
    assert s["per_22min"]["estimated_cost_usd"] == pytest.approx(expected_cost * 2)
    assert report["price_usd_per_mtok"] == {"input": 0.30, "output": 1.20, "cached_input": 0.006}
    assert report["price_note"]
    assert report["pooled"]["per_22min"]["estimated_cost_usd"] == pytest.approx(expected_cost * 2)

    # A cached rerun keeps the measured latency/usage from the saved reply.
    again = _run(tmp_path, manifest, report_name="again.json", replies=str(tmp_path / "report.json.replies.jsonl"))
    assert again["replies"] == {"reused": 1, "called": 0}
    assert again["sources"]["ep"]["per_22min"]["estimated_cost_usd"] == pytest.approx(expected_cost * 2)


def test_no_key_in_output_or_files(tmp_path, monkeypatch, capsys):
    secret = "sk-super-secret-key-abcdef"
    monkeypatch.setenv("NAME_ACC_TEST_KEY", secret)
    seen = []

    def fake_post(url, body, timeout=180, headers=None, follow_redirects=True, deadline=None):
        seen.append(headers)
        return {
            "choices": [{"message": {"role": "assistant", "content": "Spandam drew his blade."}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 50, "completion_tokens": 5},
        }

    monkeypatch.setattr(bakeoff, "_post_json", fake_post)
    src = _source(
        tmp_path,
        "ep",
        [_card(0, 6, "Spondum drew his blade.", avg_logprob=-0.8)],
        {"names": ["Spandam"]},
        {"names": [{"name": "Spandam"}]},
        [(0, 6, "Spandam drew his blade, sneering.")],
    )
    manifest = _manifest(tmp_path, [src])
    report_path = tmp_path / "keyreport.json"
    cache_path = tmp_path / "keyreport.replies.jsonl"
    md_path = tmp_path / "keyreport.md"
    detail_path = tmp_path / "keydetail.jsonl"
    na.main(
        [
            "run",
            "--sources",
            str(manifest),
            "--model",
            "test-model",
            "--openai-url",
            "https://example.invalid/v1/chat/completions",
            "--key-env",
            "NAME_ACC_TEST_KEY",
            "--report",
            str(report_path),
            "--replies",
            str(cache_path),
            "--markdown",
            str(md_path),
            "--detail",
            str(detail_path),
        ]
    )
    assert seen and seen[0]["Authorization"] == f"Bearer {secret}"
    out = capsys.readouterr().out
    for text in (
        out,
        report_path.read_text(encoding="utf-8"),
        cache_path.read_text(encoding="utf-8"),
        md_path.read_text(encoding="utf-8"),
        detail_path.read_text(encoding="utf-8"),
    ):
        assert secret not in text
    assert json.loads(report_path.read_text(encoding="utf-8"))["settings"]["key_env"] == "NAME_ACC_TEST_KEY"


def test_two_reports_can_be_compared(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(
        na,
        "call_model",
        lambda model, prompt, settings, key_env: ("Alder waits.", 0.2, None),
    )
    cards = [_card(0, 6, "Alldr waits.", avg_logprob=-0.8)]
    cues = [(0, 6, "Alder waits.")]
    name_list = {"names": [{"name": "Alder"}]}
    src_a = _source(tmp_path, "ep", cards, {"names": ["Alder"]}, name_list, cues)
    report_a = _run(tmp_path, _manifest(tmp_path, [src_a]), report_name="old.json")
    src_b = _source(
        tmp_path,
        "ep",
        cards,
        {"names": ["Alder"], "hard_fixes": {"alder": "Cinder"}},
        name_list,
        cues,
    )
    report_b = _run(tmp_path, _manifest(tmp_path, [src_b]), report_name="new.json")

    cmp_json = tmp_path / "cmp.json"
    na.main(["compare", str(tmp_path / "old.json"), str(tmp_path / "new.json"), "--json", str(cmp_json)])
    out = capsys.readouterr().out
    assert "Comparison" in out
    comparison = json.loads(cmp_json.read_text(encoding="utf-8"))
    assert comparison["scopes"]["ep"]["names_right"]["old"] == 1
    assert comparison["scopes"]["ep"]["names_right"]["new"] == 0
    assert comparison["scopes"]["ep"]["names_right"]["delta"] == -1
    assert comparison["scopes"]["POOLED"]["names_wrong"]["delta"] == 1
    assert report_a["sources"]["ep"]["counts"]["fixed"] == 1
    assert report_b["sources"]["ep"]["counts"]["missed"] == 1

    # `run --compare OLD` also records the comparison in the new report.
    again = _run(
        tmp_path,
        _manifest(tmp_path, [src_b]),
        report_name="new2.json",
        compare=str(tmp_path / "old.json"),
    )
    assert again["comparison"]["scopes"]["POOLED"]["names_right"]["delta"] == -1


def test_empty_reply_is_not_a_repair_and_is_cached(tmp_path, monkeypatch):
    calls = []

    def fake(model, prompt, settings, key_env):
        calls.append(prompt)
        return "<EMPTY no content>", 0.2, {"prompt_tokens": 7, "completion_tokens": 0, "cached_tokens": 0}

    monkeypatch.setattr(na, "call_model", fake)
    src = _source(
        tmp_path,
        "ep",
        [_card(0, 6, "Spondum drew his blade.", avg_logprob=-0.8)],
        {"names": ["Spandam"]},
        {"names": [{"name": "Spandam"}]},
        [(0, 6, "Spandam drew his blade, sneering.")],
    )
    manifest = _manifest(tmp_path, [src])
    detail = tmp_path / "detail.jsonl"
    first = _run(tmp_path, manifest, report_name="empty.json", detail=detail)
    rows = [json.loads(line) for line in detail.read_text(encoding="utf-8").splitlines()]
    assert rows[0]["finished"] == "Spondum drew his blade."
    assert rows[0]["empty"] is True
    assert first["sources"]["ep"]["repaired"] == 0
    assert first["sources"]["ep"]["empties"] == 1
    assert first["sources"]["ep"]["errors"] == 0
    cache = tmp_path / "empty.json.replies.jsonl"
    assert len(cache.read_text(encoding="utf-8").splitlines()) == 1

    second = _run(tmp_path, manifest, report_name="empty2.json", replies=str(cache))
    assert second["replies"] == {"reused": 1, "called": 0}
    assert second["sources"]["ep"]["empties"] == 1
    assert len(calls) == 1


def test_caption_labels_and_sound_cues_do_not_count_in_measurement(tmp_path, monkeypatch):
    def no_calls(*args, **kwargs):
        raise AssertionError("caption-only reference text must not call the model")

    monkeypatch.setattr(na, "call_model", no_calls)
    cards = [
        _card(0, 2, "Someone waits."),
        _card(3, 5, "Someone leaves."),
        _card(6, 8, "Someone runs."),
    ]
    cues = [
        (0, 2, "[Alder] waits."),
        (3, 5, "(Alder sighs)"),
        (6, 8, "Alder: Bramble runs."),
    ]
    src = _source(tmp_path, "ep", cards, {"names": ["Alder", "Bramble"]}, {"names": [{"name": "Alder"}]}, cues)
    report = _run(tmp_path, _manifest(tmp_path, [src]))
    assert report["sources"]["ep"]["counts"] == {
        "fixed": 0,
        "broken": 0,
        "inserted": 0,
        "missed": 0,
        "unchanged_correct": 0,
        "net": 0,
        "names_right": 0,
        "names_wrong": 0,
        "names_added_not_spoken": 0,
    }


def test_overlapping_reference_line_counts_a_spoken_name_once_across_the_cards(tmp_path, monkeypatch):
    def no_calls(*args, **kwargs):
        raise AssertionError("non-target cards must not call the model")

    monkeypatch.setattr(na, "call_model", no_calls)
    held = _source(
        tmp_path,
        "held",
        [_card(0, 4, "Alder waits."), _card(4, 8, "Someone waits.")],
        {"names": ["Alder"]},
        {"names": [{"name": "Alder"}]},
        [(0, 8, "Alder waits.")],
    )
    missing = _source(
        tmp_path,
        "missing",
        [_card(0, 4, "Someone waits."), _card(4, 8, "Someone else waits.")],
        {"names": ["Alder"]},
        {"names": [{"name": "Alder"}]},
        [(0, 8, "Alder waits.")],
    )
    report = _run(tmp_path, _manifest(tmp_path, [held, missing]))
    assert report["sources"]["held"]["counts"]["unchanged_correct"] == 1
    assert report["sources"]["held"]["counts"]["missed"] == 0
    assert report["sources"]["held"]["counts"]["names_right"] == 1
    assert report["sources"]["missing"]["counts"]["missed"] == 1
    assert report["sources"]["missing"]["counts"]["names_wrong"] == 1
    assert report["pooled"]["counts"]["missed"] == 1


def test_a_neighbouring_reference_lines_name_is_not_an_insertion(tmp_path, monkeypatch):
    def reply(model, prompt, settings, key_env):
        assert _asr_line(prompt) == "The ship is here."
        return "The Alder ship is here.", 0.2, None

    monkeypatch.setattr(na.repair, "adds_unheard_name", lambda *a: False)  # the scorer needs an inserted name to count
    monkeypatch.setattr(na, "call_model", reply)
    src = _source(
        tmp_path,
        "ep",
        [
            _card(0, 2, "Alder waits."),
            _card(3, 5, "The ship is here.", avg_logprob=-0.8),
        ],
        {"names": ["Alder"]},
        {"names": [{"name": "Alder"}]},
        [(0, 2, "Alder waits."), (3, 5, "The ship is here.")],
    )
    report = _run(tmp_path, _manifest(tmp_path, [src]))
    s = report["sources"]["ep"]
    assert s["repaired"] == 1
    assert s["counts"]["inserted"] == 0
    assert s["counts"]["names_added_not_spoken"] == 0
    assert s["counts"]["unchanged_correct"] == 1


def test_report_carries_a_scoring_version_and_compare_refuses_mixed_versions(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(
        na,
        "call_model",
        lambda model, prompt, settings, key_env: ("Bramble runs.", 0.1, None),
    )
    src = _source(
        tmp_path,
        "ep",
        [_card(0, 6, "Bramble runs.")],
        {"names": ["Bramble"]},
        {"names": [{"name": "Bramble"}]},
        [(0, 6, "Bramble runs.")],
    )
    report = _run(tmp_path, _manifest(tmp_path, [src]))
    assert report["scoring_version"] == na.SCORING_VERSION
    assert "scoring version" in na.format_markdown(report).lower()

    old = tmp_path / "old.json"
    old.write_text(json.dumps({**report, "scoring_version": na.SCORING_VERSION - 1}), encoding="utf-8")
    new = tmp_path / "new.json"
    new.write_text(json.dumps(report), encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        na.main(["compare", str(old), str(new)])
    assert "scoring version" in str(exc.value)

    legacy = tmp_path / "legacy.json"
    legacy.write_text(json.dumps({k: v for k, v in report.items() if k != "scoring_version"}), encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        na.main(["compare", str(legacy), str(new)])
    assert "scoring version" in str(exc.value)
    capsys.readouterr()


def test_mismatch_check_ignores_ordinary_words_and_caption_labels():
    show = glossary.load_dict({"names": ["Diam", "Hame"]})
    assert na.reference_mismatches(show, ["Damn it, stay here.", "Go HOME now."]) == []
    show_alder = glossary.load_dict({"names": ["Alder"]})
    assert na.reference_mismatches(show_alder, ["[Aeldor] is here.", "(Aeldor sighs)"]) == []


def test_identical_duplicate_reference_cues_count_once(tmp_path, monkeypatch):
    def no_calls(*args, **kwargs):
        raise AssertionError("non-target cards must not call the model")

    monkeypatch.setattr(na, "call_model", no_calls)
    missing = _source(
        tmp_path,
        "missing",
        [_card(0, 5, "someone waits.")],
        {"names": []},
        {"names": [{"name": "Alder"}]},
        [(0, 5, "Alder waits."), (0, 5, "Alder waits.")],
    )
    right = _source(
        tmp_path,
        "right",
        [_card(0, 5, "alder waits.")],
        {"names": []},
        {"names": [{"name": "Alder"}]},
        [(0, 5, "Alder waits."), (0, 5, "Alder waits.")],
    )
    report = _run(tmp_path, _manifest(tmp_path, [missing, right]))
    assert report["sources"]["missing"]["counts"]["missed"] == 1
    assert report["sources"]["missing"]["counts"]["names_wrong"] == 1
    assert report["sources"]["right"]["counts"]["unchanged_correct"] == 1
    assert report["sources"]["right"]["counts"]["names_right"] == 1
    assert report["pooled"]["counts"]["missed"] == 1
    assert report["pooled"]["counts"]["unchanged_correct"] == 1


def test_reference_offset_is_applied_reported_and_misalignment_is_detected(tmp_path, monkeypatch):
    def no_calls(*args, **kwargs):
        raise AssertionError("non-target cards must not call the model")

    monkeypatch.setattr(na, "call_model", no_calls)
    src = _source(
        tmp_path,
        "ep",
        [_card(100, 102, "alder waits at the gate.")],
        {"names": []},
        {"names": [{"name": "Alder"}]},
        [(111, 113, "Alder waits at the gate.")],
    )
    plain = _run(tmp_path, _manifest(tmp_path, [src]), report_name="plain.json")
    s = plain["sources"]["ep"]
    assert s["reference_offset_s"] == 0.0
    assert s["reference_misaligned"] is True
    assert "line up" in s["reference_alignment_note"].lower()
    assert s["reference_detected_offset_s"] == pytest.approx(11.0, abs=1.0)
    assert s["counts"]["unchanged_correct"] == 0

    shifted_src = {**src, "reference_offset_s": 11.0}
    shifted = _run(tmp_path, _manifest(tmp_path, [shifted_src]), report_name="shifted.json")
    s2 = shifted["sources"]["ep"]
    assert s2["reference_offset_s"] == 11.0
    assert s2["reference_misaligned"] is False
    assert s2["reference_detected_offset_s"] == pytest.approx(11.0, abs=1.0)
    assert s2["counts"]["unchanged_correct"] == 1
    md = na.format_markdown(shifted)
    assert "offset used" in md.lower() and "11" in md


def test_name_list_form_variants_match_in_the_finished_text(tmp_path, monkeypatch):
    def no_calls(*args, **kwargs):
        raise AssertionError("non-target cards must not call the model")

    monkeypatch.setattr(na, "call_model", no_calls)
    src = _source(
        tmp_path,
        "ep",
        [
            _card(0, 4, "the beast folk wait."),
            _card(5, 9, "the joestars arrive."),
            _card(10, 14, "alder's gate opens."),
        ],
        {"names": []},
        {"names": [{"name": "Beastfolk"}, {"name": "Joestar"}, {"name": "Alder"}]},
        [
            (0, 4, "Beastfolk waits."),
            (5, 9, "Joestar arrives."),
            (10, 14, "Alder's gate opens."),
        ],
    )
    report = _run(tmp_path, _manifest(tmp_path, [src]))
    s = report["sources"]["ep"]
    assert s["counts"]["unchanged_correct"] == 3
    assert s["counts"]["missed"] == 0
    assert s["counts"]["names_right"] == 3


def test_video_with_two_english_dialogue_tracks_counts_a_name_once_and_reports_tracks(tmp_path, monkeypatch):
    def no_calls(*args, **kwargs):
        raise AssertionError("non-target cards must not call the model")

    monkeypatch.setattr(na, "call_model", no_calls)
    import pysubs2

    tracks = {
        2: [pysubs2.SSAEvent(text="ALDER waits.", style="Default", start=0, end=5000)],
        3: [pysubs2.SSAEvent(text="Alder waits.", style="Default", start=0, end=5000)],
    }
    monkeypatch.setattr(na.common, "eng_sub_tracks", lambda video, langs: [(2, "Dialogue A"), (3, "Dialogue B")])
    monkeypatch.setattr(na.common, "_load_stream_events", lambda video, idx: tracks.get(idx, []))
    d = tmp_path / "ep"
    d.mkdir()
    conf = d / "ep.dubtitles.conf.json"
    conf.write_text(json.dumps([_card(0, 5, "someone waits.")]), encoding="utf-8")
    gloss = d / "ep.glossary.json"
    gloss.write_text(json.dumps({"names": []}), encoding="utf-8")
    nl = d / "ep.names.json"
    nl.write_text(json.dumps({"names": [{"name": "Alder"}]}), encoding="utf-8")
    video = d / "ep.mkv"
    video.write_bytes(b"not a real video")
    src = {"id": "ep", "conf": str(conf), "glossary": str(gloss), "reference": str(video), "name_list": str(nl)}
    report = _run(tmp_path, _manifest(tmp_path, [src]))
    s = report["sources"]["ep"]
    assert s["counts"]["missed"] == 1
    assert s["counts"]["names_wrong"] == 1
    assert s["reference_tracks_used"] == [
        {"index": 2, "title": "Dialogue A"},
        {"index": 3, "title": "Dialogue B"},
    ]
    md = na.format_markdown(report)
    assert "Dialogue A" in md and "Dialogue B" in md


def test_singular_and_plural_name_list_entries_count_one_spoken_name_once(tmp_path, monkeypatch):
    def no_calls(*args, **kwargs):
        raise AssertionError("non-target cards must not call the model")

    monkeypatch.setattr(na, "call_model", no_calls)
    src = _source(
        tmp_path,
        "ep",
        [_card(0, 5, "someone waits.")],
        {"names": []},
        {"names": [{"name": "Joestar"}, {"name": "Joestars"}]},
        [(0, 5, "Go and stay with the Joestars!")],
    )
    report = _run(tmp_path, _manifest(tmp_path, [src]))
    s = report["sources"]["ep"]
    assert s["counts"]["missed"] == 1
    assert s["counts"]["names_wrong"] == 1


def _offset_source(tmp_path, offset_s=20.0):
    cards = [_card(0, 4, "we saw the brim wall today")]
    cues = [(offset_s, offset_s + 4, "We saw Brimwald today.")]
    names = {"names": [{"name": "Brimwald"}]}
    source = _source(tmp_path, "shifted", cards, {"names": ["Brimwald"]}, names, cues)
    source["reference_offset_s"] = offset_s
    return source


def test_the_reference_name_rule_selects_with_the_offset_applied(tmp_path, monkeypatch):
    prompts = []

    def fake(model, prompt, settings, key_env):
        prompts.append(prompt)
        return "We saw Brimwald today.", 0.1, {"prompt_tokens": 1, "completion_tokens": 1, "cached_tokens": 0}

    monkeypatch.setattr(na, "call_model", fake)
    detail = tmp_path / "detail.jsonl"
    report = _run(tmp_path, _manifest(tmp_path, [_offset_source(tmp_path)]), detail=detail)
    assert report["sources"]["shifted"]["targets"] == 1
    assert report["pooled"]["counts"]["fixed"] == 1
    assert "<official_subtitle_reference>We saw Brimwald today.</official_subtitle_reference>" in prompts[0]
    assert json.loads(detail.read_text(encoding="utf-8").splitlines()[0])["reference_name"] is True


def test_run_stops_before_any_model_call_without_the_word_list(tmp_path, monkeypatch):
    monkeypatch.setattr(glossary, "WORDLIST_PATH", str(tmp_path / "absent"))
    monkeypatch.setattr(na, "call_model", lambda *a, **k: pytest.fail("no model call without the word list"))
    with pytest.raises(SystemExit, match="word list .* cannot be read"):
        _run(tmp_path, _manifest(tmp_path, [_offset_source(tmp_path)]))
    assert not (tmp_path / "report.json").exists()


def test_a_run_allowed_without_the_word_list_says_so_everywhere(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(glossary, "WORDLIST_PATH", str(tmp_path / "absent"))
    report = _run(tmp_path, _manifest(tmp_path, [_offset_source(tmp_path)]), allow_missing_wordlist=True)
    out = capsys.readouterr()
    assert report["wordlist"] == "missing"
    assert "WARNING" in out.err and "not comparable with production" in out.out
