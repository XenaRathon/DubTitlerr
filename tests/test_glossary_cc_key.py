"""`tools/glossary_cc_key.py`: the CC-track answer key for the glossary bake-off. Synthetic names and lines only."""

import json
import time

import tools.glossary_cc_key as cc
import tools.glossary_score as gs


def _item(term, titles, show="One Piece", no_call=False, stage="verify", item_id=None):
    return {
        "id": item_id or f"verify:{show}:{term}",
        "stage": stage,
        "show": show,
        "term": term,
        "list": "names",
        "candidates": [{"title": t, "score": round(0.9 - i * 0.01, 2)} for i, t in enumerate(titles)],
        "no_call": no_call,
    }


def _write_cc(tmp_path, lines, name="cc.srt"):
    text = "".join(f"{i}\n00:00:{i:02d},000 --> 00:00:{i:02d},900\n{line.strip()}\n\n" for i, line in enumerate(lines, 1))
    p = tmp_path / name
    p.write_text(text, encoding="utf-8")
    return p


def _rows(path):
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _derive(tmp_path, items, cc_lines, prefix="One Piece", tag="a"):
    d = tmp_path / tag
    d.mkdir(parents=True, exist_ok=True)
    items_p = d / "items.jsonl"
    items_p.write_text("".join(json.dumps(i) + "\n" for i in items), encoding="utf-8")
    cc_p = _write_cc(d, cc_lines, f"cc-{tag}.srt")
    out_p, unsure_p = d / "gold.jsonl", d / "unsure.jsonl"
    rc = cc.main(
        [
            "derive",
            "--items",
            str(items_p),
            "--cc",
            str(cc_p),
            "--show-prefix",
            prefix,
            "--out",
            str(out_p),
            "--unsure",
            str(unsure_p),
        ]
    )
    assert rc == 0
    return _rows(out_p), _rows(unsure_p)


# ---- cleaning ------------------------------------------------------------------------------------


def test_clean_cc_strips_tags_and_drops_music_and_bracketed_sound_cue_lines(tmp_path):
    p = _write_cc(
        tmp_path,
        [
            "Then <i>Kira</i> spoke.",
            "♪ Kira sings a song ♪",
            "[door slams]",
            "(sighs)",
            "A plain line.",
            '{\\an8}Top <font color="#fff">Kira</font> text.',
        ],
    )
    lines = cc.clean_cc(p.read_text(encoding="utf-8"))
    assert lines == ["Then Kira spoke.", "A plain line.", "Top Kira text."]


def test_bracketed_sound_cue_lines_are_dropped_only_when_nothing_but_punctuation_remains():
    raw = "\n".join(
        [
            "[door slams]",
            "(sighs)",
            "[]",
            "()",
            "[door slams]!",
            "(sighs) ...",
            "[a] [b].",
            "[a]. [b]",
            "[tag] Kira spoke.",
            "[door slams] Kira spoke.",
            "Kira (quietly) spoke.",
            "(quietly) Kira spoke.",
            "A [b] line.",
        ]
    )
    assert cc.clean_cc(raw) == [
        "[a]. [b]",
        "[tag] Kira spoke.",
        "[door slams] Kira spoke.",
        "Kira (quietly) spoke.",
        "(quietly) Kira spoke.",
        "A [b] line.",
    ]


def test_pathological_bracket_groups_clean_in_linear_time():
    mixed = "[] " * 5000 + "x"
    start = time.perf_counter()
    out = cc.clean_cc(mixed)
    assert time.perf_counter() - start < 1.0
    assert out == [mixed.strip()]

    unclosed = "[ ()" * 5000
    start = time.perf_counter()
    out = cc.clean_cc(unclosed)
    assert time.perf_counter() - start < 1.0
    assert out == [unclosed.strip()]


def test_music_and_bracket_lines_never_attest_a_candidate(tmp_path):
    items = [_item("Marlo", ["Marlo"])]
    gold, unsure = _derive(tmp_path, items, ["♪ Marlo sings ♪", "[Marlo laughs]"])
    assert gold == []
    assert len(unsure) == 1
    assert "not in the CC" in unsure[0]["reason"]


# ---- derive --------------------------------------------------------------------------------------


def test_full_title_or_given_name_or_surname_or_word_of_longer_title_is_a_match(tmp_path):
    cases = [
        ("Kira", ["Kira Vance"], "We saw Kira at the gate.", "Kira"),
        ("Vance", ["Kira Vance"], "We waited for Vance yesterday.", "Vance"),
        ("Kira", ["Admiral Kira Vance"], "I asked Kira about it.", "Kira"),
        ("Kira Vance", ["Kira Vance"], "I met Kira Vance yesterday.", "Kira Vance"),
    ]
    for n, (term, titles, cc_line, basis) in enumerate(cases):
        gold, unsure = _derive(tmp_path, [_item(term, titles)], [cc_line], tag=f"t{n}")
        assert unsure == [], (term, unsure)
        assert len(gold) == 1
        row = gold[0]
        assert row["gold"] == titles[0]
        assert row["gold_accept"] == [titles[0]]
        assert row["basis"] == basis
        assert row["term"] == term
        assert row["show"] == "One Piece"


def test_safe_spelling_variant_of_six_plus_letters_is_a_match(tmp_path):
    gold, unsure = _derive(tmp_path, [_item("Marlowe", ["Marlow Pirates"])], ["We saw Marlowe at the gate."], tag="a")
    assert unsure == []
    assert [r["gold"] for r in gold] == ["Marlow Pirates"]
    assert gold[0]["basis"] == "Marlowe"

    gold, unsure = _derive(tmp_path, [_item("Marlowe", ["Marlowe Pirates"])], ["We saw Marlow at the gate."], tag="b")
    assert unsure == []
    assert [r["gold"] for r in gold] == ["Marlowe Pirates"]
    assert gold[0]["basis"] == "Marlow"


def test_truncated_prefix_that_is_not_a_name_part_is_not_a_match(tmp_path):
    items = [_item("Kir", ["Kira Vance"])]
    gold, unsure = _derive(tmp_path, items, ["We saw Kira at the gate."])
    assert gold == []
    assert len(unsure) == 1
    assert "near spelling variant" in unsure[0]["reason"]


def test_common_lowercase_word_is_not_a_match(tmp_path):
    items = [_item("Pirate", ["Pirate King"])]
    gold, unsure = _derive(tmp_path, items, ["The pirate laughed.", "I saw Pirate today.", "The pirate ran."])
    assert gold == []
    assert len(unsure) == 1
    assert "common word" in unsure[0]["reason"]


def test_term_used_only_as_an_ordinary_lowercase_word_gives_gold_none(tmp_path):
    items = [_item("harbor", ["Harbor", "Harbor Master"])]
    gold, unsure = _derive(tmp_path, items, ["The harbor was quiet.", "We left the harbor at dawn."])
    assert unsure == []
    assert len(gold) == 1
    row = gold[0]
    assert row["gold"] == "none"
    assert row["gold_accept"] == []
    assert row["basis"] == "harbor"


def test_lowercase_majority_blocks_attestation(tmp_path):
    items = [_item("kira", ["Kira"])]
    gold, unsure = _derive(tmp_path, items, ["I met kira.", "kira ran.", "kira waved.", "Kira waited."])
    assert unsure == []
    assert [r["gold"] for r in gold] == ["none"]


def test_a_sentence_initial_capital_alone_is_not_attestation(tmp_path):
    items = [_item("Kira", ["Kira Vance"])]
    gold, unsure = _derive(tmp_path, items, ["Kira ran to the gate."])
    assert gold == []
    assert len(unsure) == 1
    assert "sentence-initial" in unsure[0]["reason"]


def test_all_attested_candidates_are_accepted(tmp_path):
    items = [_item("Kira", ["Kira", "Kira Vance"])]
    gold, unsure = _derive(tmp_path, items, ["I saw Kira Vance today."])
    assert unsure == []
    assert len(gold) == 1
    row = gold[0]
    assert row["gold"] == "Kira"
    assert row["gold_accept"] == ["Kira", "Kira Vance"]
    assert row["basis"] == "Kira"


def test_unrelated_near_variants_do_not_produce_gold(tmp_path):
    pairs = [
        ("Manager", "Ange"),
        ("Lock", "Loki"),
        ("Kong", "King"),
        ("Rifle", "Ripley"),
        ("Triple", "Ripley"),
        ("Change", "Ange"),
        ("Pangaea", "Ange"),
        ("Hazard", "Harald"),
    ]
    for n, (term, title) in enumerate(pairs):
        gold, unsure = _derive(tmp_path, [_item(term, [title])], [f"We saw {title} today."], tag=f"f1-{n}")
        assert gold == [], (term, title, gold)
        assert len(unsure) == 1
        assert "near spelling variant" in unsure[0]["reason"]


def test_a_generic_title_word_does_not_attest_a_candidate(tmp_path):
    gold, unsure = _derive(tmp_path, [_item("Marlo", ["Marlo Crew"])], ["The Crew arrived."], tag="a")
    assert gold == []
    assert len(unsure) == 1

    gold, unsure = _derive(tmp_path, [_item("Marlo", ["Marlo Crew"])], ["The Crew arrived.", "We saw Marlo today."], tag="b")
    assert unsure == []
    assert [r["gold"] for r in gold] == ["Marlo Crew"]
    assert gold[0]["basis"] == "Marlo"


def test_gold_none_requires_no_capitalised_mid_sentence_occurrence(tmp_path):
    items = [_item("Kira", ["Marlo"])]
    gold, unsure = _derive(tmp_path, items, ["kira ran.", "kira waved.", "We saw Kira."])
    assert gold == []
    assert len(unsure) == 1
    assert "mostly lowercase" in unsure[0]["reason"]


def test_short_spelling_variants_under_six_letters_are_not_gold(tmp_path):
    gold, unsure = _derive(tmp_path, [_item("Miroh", ["Miro"])], ["I saw Miro."])
    assert gold == []
    assert len(unsure) == 1
    assert "near spelling variant" in unsure[0]["reason"]


def test_five_letter_pairs_are_not_safe_variants_on_either_side(tmp_path):
    gold, unsure = _derive(tmp_path, [_item("Kirah", ["Kiran"])], ["I saw Kiran."], tag="a")
    assert gold == []
    assert len(unsure) == 1

    gold, unsure = _derive(tmp_path, [_item("Kiran", ["Kirah"])], ["I saw Kirah."], tag="b")
    assert gold == []
    assert len(unsure) == 1


def test_nine_letter_plus_pair_with_edit_distance_two_is_a_safe_variant(tmp_path):
    gold, unsure = _derive(tmp_path, [_item("Marlborough", ["Marlbrugh"])], ["We saw Marlbrugh today."], tag="a")
    assert unsure == []
    assert [r["gold"] for r in gold] == ["Marlbrugh"]
    assert gold[0]["basis"] == "Marlbrugh"

    gold, unsure = _derive(tmp_path, [_item("Marlbrugh", ["Marlborough"])], ["We saw Marlborough today."], tag="b")
    assert unsure == []
    assert [r["gold"] for r in gold] == ["Marlborough"]
    assert gold[0]["basis"] == "Marlborough"


def test_gold_none_requires_no_safe_variant_capitalised_occurrence(tmp_path):
    items = [_item("Marlowe", ["Kira Vance"])]
    gold, unsure = _derive(tmp_path, items, ["marlowe ran.", "We saw Marlow."])
    assert gold == []
    assert len(unsure) == 1


def test_blank_line_between_index_and_timecode_drops_the_index(tmp_path):
    p = tmp_path / "spaced.srt"
    p.write_text(
        "1\n00:00:01,000 --> 00:00:02,000\nI saw Kira\n\n2\n\n00:00:02,500 --> 00:00:03,500\nVance ran.\n",
        encoding="utf-8",
    )
    lines = cc.clean_cc(p.read_text(encoding="utf-8"))
    assert lines == ["I saw Kira", "Vance ran."]


def test_malformed_srt_without_blank_separators_does_not_join_cues_and_empty_cc(tmp_path):
    p = tmp_path / "malformed.srt"
    p.write_text(
        "1\n00:00:01,000 --> 00:00:02,000\nI saw Kira\n2\n00:00:02,500 --> 00:00:03,500\nVance ran.\n",
        encoding="utf-8",
    )
    lines = cc.clean_cc(p.read_text(encoding="utf-8"))
    assert lines == ["I saw Kira", "Vance ran."]
    gold, unsure = cc.derive([_item("Kira Vance", ["Kira Vance"])], lines, "One Piece")
    assert gold == []
    assert len(unsure) == 1

    gold, unsure = _derive(tmp_path, [_item("Kira", ["Kira Vance"])], [], tag="empty")
    assert gold == []
    assert len(unsure) == 1
    assert "not in the CC" in unsure[0]["reason"]


def test_near_variant_scan_skips_function_words_and_sentence_initial_words(tmp_path):
    gold, unsure = _derive(tmp_path, [_item("Tomo", ["Maribe"])], ["Too late, he said."])
    assert gold == []
    assert len(unsure) == 1
    assert "not in the CC" in unsure[0]["reason"]
    assert "spelling variant" not in unsure[0]["reason"]


def test_term_not_in_cc_and_near_variant_only_go_to_unsure(tmp_path):
    gold, unsure = _derive(tmp_path, [_item("Kira", ["Kira Vance"])], ["Nobody came today."], tag="a")
    assert gold == []
    assert "not in the CC" in unsure[0]["reason"]

    gold, unsure = _derive(tmp_path, [_item("Kira", ["Kira Vance"])], ["I saw Kiro today."], tag="b")
    assert gold == []
    assert "spelling variant" in unsure[0]["reason"]


def test_derive_skips_items_off_the_show_or_without_candidates_or_no_call_controls(tmp_path):
    items = [
        _item("Kira", ["Kira Vance"]),
        _item("Kira", ["Kira Vance"], show="Other Show", item_id="verify:Other Show:Kira"),
        _item("Kira", [], no_call=True, item_id="verify:One Piece:NoCall"),
        _item("Marlo", [], no_call=False, item_id="verify:One Piece:Marlo"),
        _item("Kira", ["Kira Vance"], stage="acquire", item_id="acquire:One Piece:Kira"),
    ]
    gold, unsure = _derive(tmp_path, items, ["I saw Kira today."])
    assert [r["id"] for r in gold] == ["verify:One Piece:Kira"]
    assert unsure == []


# ---- score -------------------------------------------------------------------------------------


def _gold_row(item_id, gold, accept):
    return {
        "id": item_id,
        "show": "One Piece",
        "term": "t",
        "gold": gold,
        "gold_accept": accept,
        "gold_source": "cc",
    }


def _text_row(item_id, arm, canonical, conf="high", order="fwd", **kw):
    row = {
        "id": item_id,
        "arm": arm,
        "order": order,
        "raw": "x",
        "parsed": {"canonical": canonical, "confidence": conf},
        "latency_s": 1.0,
        "usage": None,
        "error": None,
    }
    row.update(kw)
    return row


def _decision_row(item_id, arm, canonical, conf=0.9, order="fwd"):
    return {
        "id": item_id,
        "arm": arm,
        "order": order,
        "raw": {},
        "parsed": {"choice": "c1" if canonical else "none", "canonical": canonical, "confidence": conf},
        "latency_s": 0.5,
        "usage": None,
        "error": None,
    }


def _error_row(item_id, arm, error="HTTP 429", order="fwd"):
    return {
        "id": item_id,
        "arm": arm,
        "order": order,
        "raw": None,
        "parsed": None,
        "latency_s": 0.0,
        "usage": None,
        "error": error,
    }


def test_score_counts_correct_wrong_missed_overmatched_and_lists_failed_or_missing(tmp_path, capsys):
    gold_rows = [
        _gold_row("g1", "Kira Vance", ["Kira Vance"]),
        _gold_row("g2", "Marlo", ["Marlo"]),
        _gold_row("g3", "none", []),
        _gold_row("g4", "Kira Vance", ["Kira Vance", "Kira"]),
    ]
    rows = [
        _text_row("g1", "armA", "Kira Vance", explanation="ignored explain text"),
        _text_row("g2", "armA", "Other Title"),
        _text_row("g3", "armA", "", conf="none"),
        _text_row("g4", "armA", "Kira"),
        _decision_row("g1", "armB", ""),
        # g2 missing for armB
        _decision_row("g3", "armB", "Kira Vance"),
        _error_row("g4", "armB", "HTTP 429"),
    ]
    items = [_item("t", ["x"], item_id=gid) for gid in ("g1", "g2", "g3", "g4")]
    gold_p = tmp_path / "gold.jsonl"
    gold_p.write_text("".join(json.dumps(r) + "\n" for r in gold_rows), encoding="utf-8")
    items_p = tmp_path / "items.jsonl"
    items_p.write_text("".join(json.dumps(i) + "\n" for i in items), encoding="utf-8")
    res_p = tmp_path / "res.jsonl"
    res_p.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")

    report = cc.score_report(gs.load_items(str(items_p)), cc.load_gold(str(gold_p)), gs.load_results([str(res_p)]))
    a = report["arms"]["armA"]
    assert a["n"] == 4
    assert a["correct"] == 3
    assert a["wrong_title"] == 1
    assert a["missed"] == 0
    assert a["over_matched"] == 0
    assert a["accuracy"]["wilson"] == gs.wilson(3, 4)
    b = report["arms"]["armB"]
    assert b["n"] == 4
    assert b["correct"] == 0
    assert b["wrong_title"] == 0
    assert b["missed"] == 3  # g1 said none, g2 is missing, g4 errored
    assert b["over_matched"] == 1
    assert b["failed"] == ["g4"]
    assert b["missing"] == ["g2"]
    assert b["accuracy"]["wilson"] == gs.wilson(0, 4)

    rc = cc.main(["score", "--items", str(items_p), "--gold", str(gold_p), "--results", str(res_p)])
    assert rc == 0
    out = capsys.readouterr().out
    assert "armA" in out and "armB" in out
    assert "wrong title" in out and "over-matched" in out
    assert "g2" in out and "g4" in out
