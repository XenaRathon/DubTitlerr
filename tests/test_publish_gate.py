"""Publish gate: a sidecar that is not a dubtitle must not be delivered.

Ported from the SaxxyToo fork's tests/test_publish_gate.py (their November 2026
NGE failure: 100% unpunctuated cards, `Oscar` for Asuka, and an E23 that stopped
at 11:26 of a 24:30 episode while every stage recorded "ok"), plus the mode
seam: report delivers and records, enforce refuses and records, off skips.
"""

import json
import os
import subprocess
import sys

import pytest

import common
import mux
import publish_gate as g

GATE_VARS = (
    "PUBLISH_GATE",
    "PUBLISH_GATE_MAX_CHARS",
    "PUBLISH_GATE_MAX_LINE",
    "PUBLISH_GATE_MAX_DUR",
    "PUBLISH_GATE_MIN_COVER",
    "PUBLISH_GATE_MIN_CARDS_PER_MIN",
    "PUBLISH_GATE_MIN_PUNCT_ENDED",
    "PUBLISH_GATE_MAX_ORPHAN",
    "PUBLISH_GATE_MIN_NAME_LEN",
)


@pytest.fixture(autouse=True)
def _clean_gate_env(monkeypatch):
    for var in GATE_VARS:
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("OUTPUT_MODE", "sidecar")


def srt(cues):
    out = []
    for i, (a, b, text) in enumerate(cues, 1):
        out.append(f"{i}\n00:00:{int(a):02d},000 --> 00:00:{int(b):02d},000\n{text}\n")
    return "\n".join(out)


GOOD = [
    (1, 4, "The mitosis process in the left arm\nof Unit 2 has cleared the requirement."),
    (5, 8, "Development of necrosis is\ncurrently under 0.45%."),
    (9, 12, "The Evas were created from the angel\nknown as Adam."),
    (13, 16, "I hate the Evas. Is our revenge worth this?"),
    (17, 20, "Major Katsuragi! They've started\nconstruction on all the Evas."),
]


def test_a_clean_sidecar_passes():
    cues = g.parse_srt(srt(GOOD))
    assert g.evaluate(cues, duration=21) == []


def test_unpunctuated_cards_fail():
    cues = g.parse_srt(
        srt(
            [
                (1, 4, "The direct cause you mean was the mental breakdown."),
                (5, 8, "the result of the contact yes"),
                (9, 12, "that doll as if it were her real daughter"),
            ]
        )
    )
    fails = g.evaluate(cues, duration=13)
    assert any("end with punctuation" in f for f in fails)
    assert any("orphan" in f for f in fails)


def test_a_truncated_sidecar_fails_coverage():
    cues = g.parse_srt(srt([(1, 4, "An Angel is approaching."), (5, 8, "We will continue this later.")]))
    fails = g.evaluate(cues, duration=1452)
    assert any("coverage" in f for f in fails)


def test_a_known_mishear_fails_even_when_readable():
    cues = g.parse_srt(srt(GOOD + [(21, 24, "Oscar's sync ratio has dropped eight points.")]))
    fails = g.evaluate(cues, duration=25, mishears=["oscar", "asakura", "sink ratio"])
    assert any("mishear" in f for f in fails)


def test_a_long_line_fails():
    cues = g.parse_srt(
        srt([(1, 6, "All the Evas were created from the angel known as Adam and we are employing the same forces")])
    )
    fails = g.evaluate(cues, duration=7)
    assert any("chars" in f for f in fails)


def test_an_overlong_card_fails():
    cues = g.parse_srt(srt([(1, 11, "We will continue this later."), (12, 14, "Yes.")]))
    fails = g.evaluate(cues, duration=15)
    assert any("over 7.5s" in f for f in fails)


def test_no_cues_fails():
    assert g.evaluate([], duration=1400) == ["no cues"]


def test_case_only_fixes_and_expansions_are_not_mishears(tmp_path):
    """`ikari -> Ikari` is normalisation and `asuka langley -> Asuka Langley Soryu` is an
    expansion; neither means the ASR heard a wrong word."""
    p = tmp_path / "show.json"
    p.write_text(
        json.dumps(
            {
                "hard_fixes": {
                    "ikari": "Ikari",
                    "at field": "AT Field",
                    "asuka langley": "Asuka Langley Soryu",
                    "oscar": "Asuka",
                    "sink ratio": "sync ratio",
                    "ava": "Eva",
                }
            }
        )
    )
    words = g.glossary_mishears(str(p))
    assert "oscar" in words
    assert "sink ratio" in words
    assert "ava" in words
    assert "ikari" not in words
    assert "at field" not in words
    assert "asuka langley" not in words


def test_ass_parses_line_breaks_and_ignores_drawing_commands():
    ass = """[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:01.00,0:00:04.00,Dubtitles,,0,0,0,,The Evas were created\\Nfrom the angel known as Adam.
Dialogue: 0,0:00:05.00,0:00:08.00,Signs,,0,0,0,,{\\pos(10,10)}TITLE CARD
"""
    cues = g.parse_ass(ass, style="Dubtitles")
    assert len(cues) == 1
    assert cues[0][2] == "The Evas were created\nfrom the angel known as Adam."


def test_cli_exit_codes(tmp_path):
    stem = str(tmp_path / "ep")
    (tmp_path / "ep.eng.dubtitles.srt").write_text(srt(GOOD))
    assert g.main([stem, "--duration", "21"]) == 0
    (tmp_path / "ep.eng.dubtitles.srt").write_text(srt([(1, 4, "no punctuation here at all")]))
    assert g.main([stem, "--duration", "1452"]) == 1


def test_sentence_splits_are_not_punctuation_failures():
    """7 of 10 cards end a sentence; the other three are the first half of a split sentence.
    That is normal subtitling and must pass the floor."""
    cues = g.parse_srt(
        srt(
            [
                (1, 3, "The Evas were created from the"),
                (4, 6, "angel known as Adam."),
                (7, 9, "I hate the Evas."),
                (10, 12, "Is our revenge worth this?"),
                (13, 15, "Major Katsuragi said the"),
                (16, 18, "construction is behind schedule."),
                (19, 21, "We have lost two Evas."),
                (22, 24, "Two more are damaged."),
                (25, 27, "The reserve force is"),
                (28, 30, "not ready yet."),
            ]
        )
    )
    assert g.evaluate(cues, duration=30) == []


def test_a_raw_transcript_fails_the_punctuation_floor():
    """The old NGE shape: every card unpunctuated and lowercase."""
    cues = g.parse_srt(
        srt(
            [
                (1, 4, "the direct cause you mean was the mental breakdown"),
                (5, 8, "the result of the contact yes"),
                (9, 12, "oscar sink ratio has dropped an entire eight points"),
            ]
        )
    )
    fails = g.evaluate(cues, duration=13, mishears=["oscar", "sink ratio"])
    assert any("end with punctuation" in f for f in fails)
    assert any("mishear" in f for f in fails)


def test_a_card_cut_at_a_comma_is_punctuated_text():
    """A card ending on a comma continues a sentence; it is not a bare transcript line.

    86 Eighty-Six S01E01 is cut this way throughout ("Gotta say," / "anyone out"),
    and counting only terminal marks read those cards as raw ASR and parked the episode.
    """
    cues = g.parse_srt(
        srt(
            [
                (1, 3, "Gotta say,"),
                (4, 6, "anyone out by day"),
                (7, 9, "can see the clear skies --"),
                (10, 12, "or not."),
            ]
        )
    )
    assert g.evaluate(cues, None) == [], g.evaluate(cues, None)


# --- the punctuation floor is a minimum, and it admits real split-heavy subtitles -----
#
# Measured 2026-11-21 over all 1,063 dubtitle artifacts in the fork's live library,
# counting a card as punctuated when it ends with any punctuation mark (terminal or
# clause): the raw-era band tops out at 27.1% and the lowest real sidecar is 86
# Eighty-Six S01E01 at 60.9%; Chainsaw Man S01E01 is 68.1%. The floor is a MINIMUM that
# separates subtitles from transcripts, not a quality bar. The fork's numbers are a
# starting point, untuned on our library (see the threshold help texts).

FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "artifacts")


def test_the_live_chainsaw_man_episode_passes_the_punctuation_floor():
    """Real bytes: 171 of 251 cards end on punctuation. The floor is a minimum, not a bar
    every card must clear -- a split sentence leaves its first card bare by design."""
    text = open(os.path.join(FIXTURES, "csm_s01e01_dubtitles.ass"), encoding="utf-8-sig", errors="replace").read()
    cues = g.parse_ass(text, style="Dubtitles")
    ended = sum(1 for _, _, t in cues if t.rstrip().endswith(g.PUNCT))
    assert (len(cues), ended) == (251, 171)
    assert g.evaluate(cues, None) == [], g.evaluate(cues, None)


def test_the_live_86_eighty_six_episode_passes_legitimately():
    """The 2026-11-21 park: 198 of 325 cards (60.9%) end on punctuation, 13.4 marks per 100
    words, and a full regeneration reproduces it -- the text genuinely reads that way.

    Its only remaining finding is the layout one for the 58-character scream, which a
    later repair pass wraps; the punctuation floor must not refuse the file at all.
    """
    text = open(os.path.join(FIXTURES, "e86_s01e01_dubtitles.ass"), encoding="utf-8-sig", errors="replace").read()
    cues = g.parse_ass(text, style="Dubtitles")
    ended = sum(1 for _, _, t in cues if t.rstrip().endswith(g.PUNCT))
    assert (len(cues), ended) == (325, 198)
    fails = g.evaluate(cues, None)
    assert not any("punctuation" in f for f in fails), fails
    assert fails == ["line of 58 chars (max 46)"], fails


def test_a_file_just_under_the_floor_still_fails():
    """Boundary: 50 of 100 ends pass, 49 of 100 fail. One card is the margin."""

    def cues_with(ended):
        return [(1.0 + i, 2.0 + i, "Ends here." if i < ended else "No terminal here") for i in range(100)]

    assert g.evaluate(cues_with(50), None) == [], g.evaluate(cues_with(50), None)
    fails = g.evaluate(cues_with(49), None)
    assert any("end with punctuation" in f for f in fails), fails


def test_the_live_zero_percent_raw_file_still_fails_the_floor():
    """Negative control: the 0.0%-era file must not be admitted by the lower line."""
    text = open(os.path.join(FIXTURES, "death_note_s01e10_raw.srt"), encoding="utf-8-sig", errors="replace").read()
    cues = g.parse_srt(text)
    ended = sum(1 for _, _, t in cues if t.rstrip().endswith(g.PUNCT))
    assert (len(cues), ended) == (262, 0)
    fails = g.evaluate(cues, None)
    assert any("0% of cards end with punctuation" in f for f in fails), fails


# --- song spans are not English dialogue ----------------------------------------------


def test_a_romaji_lyric_cannot_be_a_known_mishear():
    """The fork's Frieren S02E01 ending: the show glossary carries "Furikaereba ->
    Frieren", so the lyric line "Furikaereba itsumo." was reported as a known mishear
    forever."""
    text = open(os.path.join(FIXTURES, "frieren_s02e01_song.dubtitles.ass"), encoding="utf-8-sig", errors="replace").read()
    cues = g.parse_ass(text, style="Dubtitles")
    assert "Furikaereba itsumo." in [t for _, _, t in cues]
    assert g.evaluate(cues, None, mishears=["Furikaereba", "Verbal"]) == []


def test_a_dialogue_mishear_outside_the_song_span_still_fails():
    """Negative control: excluding lyrics must not blind the mishear guard on speech."""
    cues = g.parse_srt(
        srt(
            [
                (1, 3, "Take the tram to the station."),
                (4, 6, "Furikaereba itsumo."),
                (7, 9, "Osoresu ni susume yo."),
                (10, 12, "Verbal said Furikaereba, apparently."),
            ]
        )
    )
    fails = g.evaluate(cues, None, mishears=["Furikaereba", "Verbal"])
    assert fails and fails[0].startswith("known mishear"), fails


def test_a_published_sidecar_is_found_by_its_delivery_name(tmp_path):
    """A styled sidecar's sign cues run longer than dialogue; the gate reads the dialogue
    style only, so signs must not fail a good file (the fork's E22 8.1 s title card)."""
    stem = str(tmp_path / "ep")
    (tmp_path / "ep.eng.dubtitles.ass").write_text(
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
        "Style: Dubtitles,Arial,60,&H00FFFFFF,&H000000FF,&H00000000,&H64000000,0,0,0,0,100,100,0,0,1,2.8,0,2,60,60,49,1\n"
        "Dialogue: 0,0:00:01.00,0:00:05.80,Dubtitles,,0,0,0,,The Evas were created.\\NFrom Adam.\n"
        "Dialogue: 0,0:00:06.00,0:00:14.00,Signs,,0,0,0,,TITLE CARD THAT RUNS LONG\n"
    )
    assert g.main([stem, "--duration", "6"]) == 0


# --- "worse than it was", not "not perfect" -------------------------------------------
# A re-pass stage keeps its work when the file it was handed already failed: the refusal
# is the input's, and the stage downstream repairs it.


def test_an_identical_refusal_is_not_a_regression():
    """The same line-length refusal on both sides is the input's defect."""
    fails = ["line of 57 chars (max 46)"]
    assert g.regressions(fails, fails) == []


def test_a_refusal_the_input_did_not_have_is_a_regression():
    assert g.regressions([], ["line of 200 chars (max 46)"])
    assert g.regressions(["line of 57 chars (max 46)"], ["line of 57 chars (max 46)", "no cues"])


def test_a_worse_value_in_the_same_category_is_a_regression():
    assert g.regressions(["line of 47 chars (max 46)"], ["line of 88 chars (max 46)"])
    assert g.regressions(["3 card(s) over 7.5s (max 9.1s)"], ["5 card(s) over 7.5s (max 9.1s)"])
    # ...and a better value in the same category is not
    assert g.regressions(["5 card(s) over 7.5s (max 9.1s)"], ["1 card(s) over 7.5s (max 7.9s)"]) == []


def test_a_lower_reading_of_a_higher_is_better_metric_is_a_regression():
    # punctuation is a floor: 52% -> 44% is worse even though both refuse
    assert g.regressions(["52% of cards end with punctuation"], ["44% of cards end with punctuation"])
    # coverage likewise
    assert g.regressions(["coverage 88% (last cue 10.0s of 11.4s)"], ["coverage 61% (last cue 7.0s of 11.4s)"])
    assert g.regressions(["coverage 61% (last cue 7.0s of 11.4s)"], ["coverage 88% (last cue 10.0s of 11.4s)"]) == []


def test_an_unrecognised_refusal_is_never_tolerated():
    """A message with no rule must not slip through the comparison: it counts as new."""
    assert g.regressions([], ["something the table has never seen"]) == ["something the table has never seen"]
    assert g.regressions(["something else entirely"], ["something the table has never seen"])


def test_dense_mid_sentence_splits_pass_the_punctuation_floor():
    """Most cards are the first half of a split sentence, so only sentence-final cards
    owe punctuation. They sat at 49% on an all-cards base; on the sentence-final base
    they are clean."""
    cues = g.parse_srt(
        srt(
            [
                (1, 3, "I am not the man"),
                (4, 6, "who started this fight,"),
                (7, 9, "but I will be the one"),
                (10, 12, "who ends it."),
                (13, 15, "Twenty years of walls"),
                (16, 18, "and the same speech,"),
                (19, 21, "every single time"),
                (22, 24, "there is a breach."),
                (25, 27, "Ready the anti-personnel"),
                (28, 30, "squadron on the right."),
            ]
        )
    )
    # 4 of 10 cards carry a terminal mark; the rest are split continuations.
    fails = g.evaluate(cues, duration=30)
    assert not any("end with punctuation" in f for f in fails), fails
    assert fails == []


def test_genuinely_unpunctuated_sentence_endings_still_fail():
    """The gate must keep catching real failures: sentence-final cards with no mark."""
    cues = g.parse_srt(
        srt(
            [
                (1, 3, "I am not the man"),
                (4, 6, "Who started this fight"),
                (7, 9, "But I will be the one"),
                (10, 12, "Who ends it"),
            ]
        )
    )
    fails = g.evaluate(cues, duration=20)
    assert any("end with punctuation" in f for f in fails), fails
    assert any("sentence-final cards only" in f for f in fails), fails


# --- the mode seam: report delivers and records, enforce refuses, off skips ----------


def _write_episode(tmp_path, cues_text, duration=1452):
    (tmp_path / "ep.mkv").write_bytes(b"\x1a\x45\xdf\xa3")
    (tmp_path / "ep.eng.dubtitles.srt").write_text(cues_text)
    import common

    common.write_pending(str(tmp_path / "ep"), str(tmp_path / "ep.mkv"))
    return str(tmp_path / "ep.mkv")


def test_default_mode_is_report():
    assert g.mode() == "report"


def test_invalid_mode_is_refused():
    with pytest.raises(ValueError, match="PUBLISH_GATE"):
        g.mode("bogus")


def test_invalid_threshold_is_refused(monkeypatch):
    monkeypatch.setenv("PUBLISH_GATE_MAX_CHARS", "many")
    with pytest.raises(ValueError, match="PUBLISH_GATE_MAX_CHARS"):
        g.evaluate([(1.0, 2.0, "Hi.")], None)


def test_report_mode_delivers_a_failing_episode_and_records_it(tmp_path, monkeypatch):
    monkeypatch.setenv("PUBLISH_GATE", "report")
    monkeypatch.setattr(mux, "stored_duration", lambda stem: 1452.0)
    orig = _write_episode(tmp_path, srt([(1, 4, "the direct cause you mean was the mental breakdown")]))
    assert mux.process(orig, True) == "sidecar"
    stem = str(tmp_path / "ep")
    assert os.path.exists(stem + common.STAMP_SUFFIX)
    record = json.load(open(stem + g.RECORD_SUFFIX, encoding="utf-8"))
    assert record["mode"] == "report"
    assert any("end with punctuation" in f for f in record["fails"])


def test_enforce_mode_refuses_a_failing_episode_and_records_it(tmp_path, monkeypatch):
    monkeypatch.setenv("PUBLISH_GATE", "enforce")
    monkeypatch.setattr(mux, "stored_duration", lambda stem: 1452.0)
    orig = _write_episode(tmp_path, srt([(1, 4, "the direct cause you mean was the mental breakdown")]))
    assert mux.process(orig, True) == "publish-gate-refused"
    stem = str(tmp_path / "ep")
    assert not os.path.exists(stem + common.STAMP_SUFFIX)
    assert common.read_stages(stem).get("mux", {}).get("outcome") == "refused"
    record = json.load(open(stem + g.RECORD_SUFFIX, encoding="utf-8"))
    assert record["mode"] == "enforce"
    assert record["fails"]


def test_enforce_mode_delivers_a_clean_episode(tmp_path, monkeypatch):
    monkeypatch.setenv("PUBLISH_GATE", "enforce")
    monkeypatch.setattr(mux, "stored_duration", lambda stem: 21.0)
    orig = _write_episode(tmp_path, srt(GOOD), duration=21)
    assert mux.process(orig, True) == "sidecar"
    stem = str(tmp_path / "ep")
    assert os.path.exists(stem + common.STAMP_SUFFIX)
    record = json.load(open(stem + g.RECORD_SUFFIX, encoding="utf-8"))
    assert record["fails"] == []


@pytest.mark.parametrize(("gate_mode", "expected"), [("report", "sidecar"), ("enforce", "publish-gate-refused")])
def test_sidecar_gate_spawns_no_subprocess(tmp_path, monkeypatch, gate_mode, expected):
    monkeypatch.setenv("PUBLISH_GATE", gate_mode)
    orig = _write_episode(tmp_path, srt([(1, 4, "the direct cause you mean was the mental breakdown")]))
    calls = []

    def record(cmd, *a, **k):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="")

    monkeypatch.setattr(mux.subprocess, "run", record)
    assert mux.process(orig, True) == expected
    assert calls == [], f"sidecar mode must not spawn ffprobe/mkvmerge: {calls}"


def test_sidecar_gate_reads_the_stored_words_duration_without_probing(tmp_path, monkeypatch):
    monkeypatch.setenv("PUBLISH_GATE", "report")
    orig = _write_episode(tmp_path, srt(GOOD))
    stem = str(tmp_path / "ep")
    common.write_json_atomic(
        common.out_path(stem + common.WORDS_SUFFIX),
        {"transcribe_version": common.TRANSCRIBE_VERSION, "words": [{"text": "x"}], "audio_duration": 21.0},
    )
    seen = {}
    real = g.evaluate_path

    def spy(src, stem_arg, duration=None):
        seen["duration"] = duration
        return real(src, stem_arg, duration)

    monkeypatch.setattr(g, "evaluate_path", spy)
    calls = []

    def record(cmd, *a, **k):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="")

    monkeypatch.setattr(mux.subprocess, "run", record)
    assert mux.process(orig, True) == "sidecar"
    assert seen["duration"] == 21.0
    assert calls == []


def test_verify_reuses_the_gate_duration_for_the_original(monkeypatch):
    calls = []
    monkeypatch.setattr(mux, "identify", lambda path: {"tracks": [{"type": "video"}, {"type": "audio"}], "attachments": []})
    monkeypatch.setattr(mux, "has_dubtitles_track", lambda info: True)

    def video_duration(path):
        calls.append(path)
        return 10.0

    monkeypatch.setattr(mux, "video_duration", video_duration)
    assert mux.verify("orig", "out", orig_duration=10.0) == "ok"
    assert calls == ["out"], "the original's gate duration must be reused, not probed again"


def test_off_mode_skips_the_gate_entirely(tmp_path, monkeypatch):
    monkeypatch.setenv("PUBLISH_GATE", "off")
    orig = _write_episode(tmp_path, srt([(1, 4, "the direct cause you mean was the mental breakdown")]))
    assert mux.process(orig, True) == "sidecar"
    assert not os.path.exists(str(tmp_path / "ep") + g.RECORD_SUFFIX)


def test_invalid_mode_stops_the_episode_with_a_clear_error(tmp_path, monkeypatch):
    monkeypatch.setenv("PUBLISH_GATE", "bogus")
    orig = _write_episode(tmp_path, srt(GOOD))
    with pytest.raises(ValueError, match="PUBLISH_GATE"):
        mux.process(orig, True)


# --- round 3: gate errors never block report delivery; enforce refusal holds --------------------------


def test_validate_config_cli_checks_every_threshold(monkeypatch, capsys):
    assert g.main(["--validate-config"]) == 0
    for name in g.THRESHOLD_ENV_NAMES:
        monkeypatch.setenv(name, "nope")
        assert g.main(["--validate-config"]) == 2
        assert name in capsys.readouterr().err
        monkeypatch.delenv(name)


def test_report_mode_catches_a_threshold_error_records_gate_error_and_delivers(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("PUBLISH_GATE", "report")
    monkeypatch.setenv("PUBLISH_GATE_MAX_DUR", "7,5")
    orig = _write_episode(tmp_path, srt(GOOD), duration=21)
    assert mux.process(orig, True) == "sidecar"
    stem = str(tmp_path / "ep")
    assert os.path.exists(stem + common.STAMP_SUFFIX)
    record = json.load(open(stem + g.RECORD_SUFFIX, encoding="utf-8"))
    assert record["finding"] == "gate-error"
    assert any("gate-error" in f for f in record["fails"])
    assert "gate-error" in capsys.readouterr().out


def test_enforce_mode_gate_error_refuses_delivery_and_records_why(tmp_path, monkeypatch):
    monkeypatch.setenv("PUBLISH_GATE", "enforce")
    monkeypatch.setenv("PUBLISH_GATE_MAX_DUR", "7,5")
    orig = _write_episode(tmp_path, srt(GOOD), duration=21)
    assert mux.process(orig, True) == "publish-gate-refused"
    stem = str(tmp_path / "ep")
    assert not os.path.exists(stem + common.STAMP_SUFFIX)
    stage = common.read_stages(stem)["mux"]
    assert stage["outcome"] == "refused" and "gate-error" in stage["detail"]
    record = json.load(open(stem + g.RECORD_SUFFIX, encoding="utf-8"))
    assert record["finding"] == "gate-error"
    assert any("gate-error" in f for f in record["fails"])


def test_report_mode_catches_an_unparseable_artifact_line_and_delivers(tmp_path, monkeypatch):
    monkeypatch.setenv("PUBLISH_GATE", "report")
    bad = "1\n00:00:01,000 --> 00:00:02,000 --> extra\nHello.\n"
    orig = _write_episode(tmp_path, bad)
    assert mux.process(orig, True) == "sidecar"
    record = json.load(open(str(tmp_path / "ep") + g.RECORD_SUFFIX, encoding="utf-8"))
    assert any("gate-error" in f for f in record["fails"])


def test_enforce_refusal_holds_without_regating_until_the_subtitle_or_a_threshold_changes(tmp_path, monkeypatch):
    monkeypatch.setenv("PUBLISH_GATE", "enforce")
    durations = []
    monkeypatch.setattr(mux, "stored_duration", lambda stem: (durations.append(stem), 1452.0)[1])
    orig = _write_episode(tmp_path, srt([(1, 4, "the direct cause you mean was the mental breakdown")]))
    evaluated = []
    real = g.evaluate_path

    def spy(src, stem_arg, duration=None):
        evaluated.append(src)
        return real(src, stem_arg, duration)

    monkeypatch.setattr(g, "evaluate_path", spy)
    stem = str(tmp_path / "ep")
    assert mux.process(orig, True) == "publish-gate-refused"
    assert len(evaluated) == 1 and len(durations) == 1

    common.clear_stage(stem, "mux")  # what merge_pass.sh does before invoking mux.py
    assert mux.process(orig, True) == "publish-gate-refused"
    assert len(evaluated) == 1, "the second pass must not re-gate an unchanged refusal"
    assert len(durations) == 1, "or even probe the duration again"

    monkeypatch.setenv("PUBLISH_GATE_MAX_CHARS", "20")
    common.clear_stage(stem, "mux")
    assert mux.process(orig, True) == "publish-gate-refused"
    assert len(evaluated) == 2, "a threshold change re-gates"

    (tmp_path / "ep.eng.dubtitles.srt").write_text(srt([(1, 4, "another unpunctuated line to fail")]))
    common.clear_stage(stem, "mux")
    assert mux.process(orig, True) == "publish-gate-refused"
    assert len(evaluated) == 3, "a changed subtitle re-gates"


def test_load_cues_reads_built_subtitle_under_separate_output_root(tmp_path, monkeypatch):
    import common

    media_root = tmp_path / "media"
    output_root = tmp_path / "output"
    show_dir = media_root / "Show"
    show_dir.mkdir(parents=True)
    stem = str(show_dir / "ep01")
    monkeypatch.setattr(common, "MEDIA_ROOT", str(media_root))
    monkeypatch.setattr(common, "OUTPUT_ROOT", str(output_root))
    monkeypatch.delenv("OUTPUT_SUFFIX", raising=False)

    built_out = common.out_path(stem + ".eng.dubtitles.srt")
    assert built_out.startswith(str(output_root))
    os.makedirs(os.path.dirname(built_out), exist_ok=True)
    with open(built_out, "w", encoding="utf-8") as fh:
        fh.write(srt([(1, 3, "Line from output root.")]))

    names = g.artifact_names(stem)
    assert names[0] == built_out
    assert stem + ".eng.dubtitles.srt" in names

    path, cues = g.load_cues(stem)
    assert path == built_out
    assert [text for _, _, text in cues] == ["Line from output root."]

    # Built subtitle under OUTPUT_ROOT wins over a stale file beside the video.
    with open(stem + ".eng.dubtitles.srt", "w", encoding="utf-8") as fh:
        fh.write(srt([(1, 3, "Stale media-root line.")]))
    path, cues = g.load_cues(stem)
    assert path == built_out
    assert [text for _, _, text in cues] == ["Line from output root."]

    # Without an OUTPUT_ROOT file, load_cues still falls back to a subtitle beside the video.
    os.remove(built_out)
    path, cues = g.load_cues(stem)
    assert path == stem + ".eng.dubtitles.srt"
    assert [text for _, _, text in cues] == ["Stale media-root line."]


_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_MERGE_PASS = os.path.join(_REPO, "merge_pass.sh")
_PASS_STUB = """\
import os, sys
sys.path.insert(0, {repo!r})
import common
common.OUTPUT_ROOT = ""
name = {name!r}
arg = sys.argv[-1]
for suffix in (".dubtitles.conf.json", ".eng.dubtitles.srt", ".mkv", ".mp4"):
    if arg.endswith(suffix):
        stem = arg[: -len(suffix)]
        break
with open(os.environ["CALLLOG"], "a") as f:
    f.write(name + " " + os.path.basename(stem) + "\\n")
common.write_stage(stem, name, "ok")
"""


def _merge_app(tmp_path):
    app = tmp_path / "app"
    if app.exists():
        return app
    app.mkdir()
    for name, script in (("repair", "repair.py"), ("signs", "dub_signs_merge.py")):
        (app / script).write_text(_PASS_STUB.format(repo=_REPO, name=name))
    (app / "mux.py").symlink_to(os.path.join(_REPO, "mux.py"))
    (app / "shell").mkdir()
    (app / "shell" / "lib.sh").write_text(open(os.path.join(_REPO, "shell", "lib.sh")).read())
    return app


def _merge_library(tmp_path):
    root = tmp_path / "library"
    show = root / "Show"
    show.mkdir(parents=True)
    (show / "ep01.mkv").write_bytes(b"original-video-bytes")
    (show / "ep01.eng.dubtitles.srt").write_text(srt([(1, 4, "the direct cause you mean was the mental breakdown")]))
    import common

    common.write_pending(str(show / "ep01"), str(show / "ep01.mkv"))
    (tmp_path / "calls.log").write_text("")
    return root, str(show / "ep01")


def _merge_pass(tmp_path, root, **env_extra):
    app = _merge_app(tmp_path)
    bindir = tmp_path / "fakebin"
    bindir.mkdir(exist_ok=True)
    for name in ("mkvmerge", "ffmpeg"):
        p = bindir / name
        p.write_text("#!/bin/sh\nexit 0\n")
        p.chmod(0o755)
    env = {k: v for k, v in os.environ.items() if not k.startswith("PUBLISH_GATE")}
    env.update(
        PATH=str(bindir) + os.pathsep + os.path.dirname(sys.executable) + os.pathsep + env["PATH"],
        MERGE_ROOTS=str(root),
        APP_DIR=str(app),
        PYTHONPATH=_REPO,
        CALLLOG=str(tmp_path / "calls.log"),
        OUTPUT_MODE="sidecar",
    )
    env.pop("OUTPUT_SUFFIX", None)
    env.update({k: str(v) for k, v in env_extra.items()})
    res = subprocess.run(["/bin/sh", _MERGE_PASS], env=env, cwd=str(root), capture_output=True, text=True, timeout=120)
    return res, (tmp_path / "calls.log").read_text().split("\n")[:-1]


def test_invalid_threshold_stops_the_merge_pass_before_any_stage(tmp_path):
    root, stem = _merge_library(tmp_path)
    res, calls = _merge_pass(tmp_path, root, PUBLISH_GATE="report", PUBLISH_GATE_MAX_DUR="7,5")
    assert res.returncode != 0
    assert "FATAL" in res.stdout and "PUBLISH_GATE_MAX_DUR" in res.stdout
    assert calls == []
    assert not os.path.exists(stem + common.STAMP_SUFFIX)


def test_mux_main_is_fatal_on_a_bad_threshold_before_any_episode(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("PUBLISH_GATE", "report")
    monkeypatch.setenv("PUBLISH_GATE_MAX_DUR", "7,5")
    orig = _write_episode(tmp_path, srt(GOOD))
    assert mux.main(["--apply", orig]) == 2
    out = capsys.readouterr().out
    assert "FATAL" in out and "PUBLISH_GATE_MAX_DUR" in out
    assert not os.path.exists(str(tmp_path / "ep") + common.STAMP_SUFFIX)


def test_merge_pass_skips_a_held_refusal_and_reruns_after_subtitle_or_threshold_changes(tmp_path):
    root, stem = _merge_library(tmp_path)
    res1, calls1 = _merge_pass(tmp_path, root, PUBLISH_GATE="enforce")
    assert calls1 == ["repair ep01", "signs ep01"], (calls1, res1.stdout, res1.stderr)
    assert "publish gate: FAIL" in res1.stdout
    assert common.read_stages(stem)["mux"]["outcome"] == "refused"
    assert not os.path.exists(stem + common.STAMP_SUFFIX)

    res2, calls2 = _merge_pass(tmp_path, root, PUBLISH_GATE="enforce")
    assert calls2 == calls1, "the second pass must not re-run repair/signs or re-gate"
    assert "publish gate refusal holds" in res2.stdout
    assert "publish gate: FAIL" not in res2.stdout

    (tmp_path / "library" / "Show" / "ep01.eng.dubtitles.srt").write_text(srt([(1, 4, "another unpunctuated line to fail")]))
    res3, calls3 = _merge_pass(tmp_path, root, PUBLISH_GATE="enforce")
    assert calls3 == ["repair ep01", "signs ep01"] * 2, (calls3, res3.stdout, res3.stderr)
    assert "publish gate: FAIL" in res3.stdout

    res4, calls4 = _merge_pass(tmp_path, root, PUBLISH_GATE="enforce", PUBLISH_GATE_MAX_CHARS="20")
    assert calls4 == ["repair ep01", "signs ep01"] * 3, (calls4, res4.stdout, res4.stderr)
    assert "publish gate: FAIL" in res4.stdout


@pytest.mark.parametrize("ext", [".MKV", ".Mp4"])
def test_video_duration_probes_an_upper_case_extension(tmp_path, monkeypatch, ext):
    video = tmp_path / ("ep" + ext)
    video.write_bytes(b"x")
    calls = []
    kwargs_seen = []

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        kwargs_seen.append(kwargs)
        return subprocess.CompletedProcess(cmd, 0, stdout="42.5\n", stderr="")

    monkeypatch.setattr(g.subprocess, "run", fake_run)

    assert g.video_duration(str(tmp_path / "ep")) == 42.5
    assert calls and calls[0][-1] == str(video)
    assert kwargs_seen[0].get("stdin") is subprocess.DEVNULL, kwargs_seen
