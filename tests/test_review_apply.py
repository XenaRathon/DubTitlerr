"""[S-5] write-back: re-open an already-muxed episode so a human's verdicts reach the video.

The state this module actually targets, verified against mux.py:354-371: once an episode is
muxed the stamp EXISTS and both sidecars are GONE -- mux removes `.eng.dubtitles.srt` and
`.eng.dubtitles.ass` immediately after stamping, and dub_signs_merge.py:188 removes the srt
earlier still. conf.json survives. So a fixture holding a stamp AND an srt at the same time
describes a state this pipeline never produces, and a module that reads the srt to learn
what shipped can never run on the library it was written for.

What re-opens an episode is therefore writing a sidecar, not editing one: merge_pass.sh:56
finds work by globbing for `*.eng.dubtitles.srt`/`.ass`, and with an srt present and no ass
it re-runs repair.py (merge_pass.sh:59), which consults the decision store ([S-4]) and
settles every reviewed line. This module's job is to put the episode back in that queue,
not to reproduce repair's output."""

import json
import os

import pytest

import common
import decisions
import review_apply


@pytest.fixture(autouse=True)
def _library_root_env(tmp_path, monkeypatch):
    """Every test episode lives under its own tmp_path, the library root for this test."""
    monkeypatch.setenv("MERGE_ROOTS", str(tmp_path))


CONF = ".dubtitles.conf.json"
SRT = ".eng.dubtitles.srt"
ASS = ".eng.dubtitles.ass"
STAMP = ".dubtitles.done"


def _muxed(tmp_path, name, rows, ass=False):
    """An episode as mux.py leaves it: conf.json and a stamp, NO sidecar."""
    stem = str(tmp_path / name)
    with open(stem + CONF, "w") as f:
        json.dump(rows, f)
    with open(stem + STAMP, "w") as f:
        json.dump({"muxed": True, "version": 7, "size": 1, "mtime": 1.0}, f)
    if ass:  # a signs-bearing episode caught between merge and mux
        with open(stem + ASS, "w") as f:
            f.write("[Events]\nDialogue: 0,0:00:00.00,0:00:02.00,Dubtitles,,0,0,0,,I saw Spandam\n")
    return stem


def _cues(path):
    """(timing, text) per cue, so a wrap-placement change cannot hide behind a flatten."""
    out = []
    for block in open(path).read().strip().split("\n\n"):
        lines = block.split("\n")
        out.append((lines[1], "\n".join(lines[2:])))
    return out


def _no_llm(*a, **k):
    raise AssertionError("review_apply must never call the LLM backend")


def test_an_already_muxed_episode_gets_a_sidecar_and_loses_its_stamp(tmp_path, monkeypatch):
    """The core case, and the one the previous fixture could not express.

    No srt exists. The module must WRITE one from conf.json and drop the stamp, because
    those two facts together are what merge_pass.sh and mux.py use to find work. Asserted
    on the backend never being called: repair.py rebuilds the same srt from the same
    conf.json, so a criterion that only checked the file would be satisfied by re-running
    repair -- which is what this module must not do."""
    rows = [
        {"start": 0.0, "end": 2.0, "text": "I saw spondum"},
        {"start": 2.0, "end": 4.0, "text": "the ship sailed"},
    ]
    stem = _muxed(tmp_path, "ep1", rows)
    monkeypatch.setattr(common, "llm_chat", _no_llm)
    store = decisions.record({}, "I saw spondum", "I saw Spandam", "reject")

    res = review_apply.apply_episode(stem, store, apply=True)

    assert os.path.exists(stem + SRT), "a sidecar is what re-opens the episode for merge_pass"
    assert [t for _, t in _cues(stem + SRT)] == ["I saw spondum", "the ship sailed"]
    assert res["changed"] == 1, "one conf row matches a stored decision"
    assert not os.path.exists(stem + STAMP), "the stamp must drop so mux re-runs"


def test_a_stale_ass_is_removed_so_the_rebuilt_srt_is_not_ignored(tmp_path):
    """mux.sub_source (mux.py:296-302) prefers the .ass and falls back to the .srt, and
    merge_pass.sh:58 only re-runs repair when no .ass is present. Leaving a stale .ass
    behind means the episode re-muxes the OLD text and the verdict never reaches the video
    -- silently, because everything else about the run looks successful."""
    rows = [{"start": 0.0, "end": 2.0, "text": "I saw spondum"}]
    stem = _muxed(tmp_path, "ep_ass", rows, ass=True)
    store = decisions.record({}, "I saw spondum", "I saw Spandam", "reject")

    review_apply.apply_episode(stem, store, apply=True)

    assert not os.path.exists(stem + ASS), "a stale .ass would win over the srt we just wrote"
    assert os.path.exists(stem + SRT)


def test_an_episode_no_decision_matches_is_left_completely_alone(tmp_path):
    """Throwing away a stamp costs a re-mux of a multi-GB file. An episode no stored
    decision mentions must keep its stamp and gain no sidecar -- otherwise one verdict
    would re-mux an entire show."""
    rows = [{"start": 0.0, "end": 2.0, "text": "he went thataway"}]
    stem = _muxed(tmp_path, "ep_untouched", rows)
    store = decisions.record({}, "I saw spondum", "I saw Spandam", "reject")

    res = review_apply.apply_episode(stem, store, apply=True)

    assert res["changed"] == 0
    assert os.path.exists(stem + STAMP), "an unaffected episode keeps its stamp"
    assert not os.path.exists(stem + SRT), "and gains no sidecar"


def test_dry_run_writes_nothing_and_reports_the_plan(tmp_path):
    """Repo convention (mux.py, glossary_acquire.py, tools/reapply_glossary.py)."""
    rows = [{"start": 0.0, "end": 2.0, "text": "I saw spondum"}]
    stem = _muxed(tmp_path, "ep_dry", rows)
    store = decisions.record({}, "I saw spondum", "I saw Spandam", "reject")

    res = review_apply.apply_episode(stem, store)

    assert res["changed"] == 1, "the plan still reports what WOULD change"
    assert not os.path.exists(stem + SRT) and os.path.exists(stem + STAMP), "dry run writes nothing"


def test_a_missing_conf_json_is_refused_by_name_and_leaves_the_stamp(tmp_path):
    """conf.json is the only surviving source for a muxed episode, so without it there is
    nothing to rebuild from. tools/recover_dub_srt.py is the tool for that case, and it
    reads the muxed track. A half-applied episode is the failure to avoid."""
    stem = str(tmp_path / "ep_noconf")
    with open(stem + STAMP, "w") as f:
        json.dump({"muxed": True}, f)

    res = review_apply.apply_episode(stem, {"decisions": []}, apply=True)

    assert res["error"] == "no conf.json"
    assert res["stem"] == stem, "refused BY NAME -- a silent skip is what this guards against"
    assert os.path.exists(stem + STAMP), "an episode we cannot rebuild keeps its stamp"


def test_a_correct_verdict_supplies_the_humans_text_and_still_obeys_fits_card(tmp_path):
    """C1 in the second actor that writes this file. repair.py refuses a `correct` that
    cannot be displayed (line length, line count, card character limit, or card timing);
    if the write-back did not, the two writers of the shipped srt would disagree. The unfit
    card is 1.0s, too short for a two-card split, so the over-length wording cannot ship.
    Sprint 004's lesson: enumerate every actor that writes the same value."""
    fits = _muxed(tmp_path, "ep_fit", [{"start": 0.0, "end": 2.0, "text": "I saw spondum"}])
    unfit = _muxed(tmp_path, "ep_unfit", [{"start": 0.0, "end": 1.0, "text": "I saw spondum"}])
    ok = decisions.record({}, "I saw spondum", "I saw Spandam", "correct", text="I saw Spandam over there")
    too_long = decisions.record(
        {},
        "I saw spondum",
        "I saw Spandam",
        "correct",
        text=("I saw Spandam standing over there beside the harbour gate and the ship had already left port before dawn"),
    )

    review_apply.apply_episode(fits, ok, apply=True)
    review_apply.apply_episode(unfit, too_long, apply=True)

    assert "I saw Spandam over there" in open(fits + SRT).read(), "a renderable correction is written"
    assert "harbour" not in open(unfit + SRT).read(), "the write-back cannot widen a card either"


def test_a_correct_over_reading_speed_ships_verbatim_from_the_write_back(tmp_path):
    """Issue #309 in the write-back writer: a 38-char correction on a 1.797s card
    (21.1 cps) ships verbatim on its own cue, not refused for reading speed."""
    orig = "I saw Spandam standing by the gate"
    correct = "I saw Spandam standing beside the gate"
    stem = _muxed(
        tmp_path,
        "ep_over_cps",
        [
            {"start": 100.0, "end": 101.797, "text": orig},
            {"start": 101.797 + 0.083, "end": 103.0, "text": "The next card."},
        ],
    )
    store = decisions.record({}, orig, "I saw Spandam", "correct", text=correct)

    review_apply.apply_episode(stem, store, apply=True)

    cues = _cues(stem + SRT)
    assert len(cues) == 2, "one cue for the corrected card plus the next card, no split"
    assert cues[0][1] == correct, "the human wording ships verbatim"
    assert cues[0][0] == "00:01:40,000 --> 00:01:41,797", "card timing is untouched"


def test_a_force_over_reading_speed_ships_verbatim_from_the_write_back(tmp_path):
    """The write-back applies a forced human wording too, and reading speed does not refuse it."""
    orig = "I saw Spandam standing by the gate"
    forced = "I saw Spandam standing beside the gate"
    stem = _muxed(tmp_path, "ep_force_over_cps", [{"start": 100.0, "end": 101.797, "text": orig}])
    store = decisions.record({}, orig, "I saw Spandam standing beside the gate", "force")

    review_apply.apply_episode(stem, store, apply=True)

    cues = _cues(stem + SRT)
    assert len(cues) == 1
    assert cues[0][1] == forced


def test_a_correct_too_wide_whose_halves_are_fast_still_splits_in_the_write_back(tmp_path):
    """Line and card-character limits still apply, and the split halves are not refused
    for reading speed."""
    too_long = "The captain ordered everyone to abandon ship at once. Nobody thought twice about it."
    stem = _muxed(tmp_path, "ep_fast_split", [{"start": 0.0, "end": 2.0, "text": "I saw spondum"}])
    store = decisions.record({}, "I saw spondum", "I saw Spandam", "correct", text=too_long)

    review_apply.apply_episode(stem, store, apply=True)

    cues = _cues(stem + SRT)
    assert len(cues) == 2, "the too-long wording splits across two cues"
    joined = "\n".join(t for _, t in cues)
    assert "ordered everyone to abandon" in joined and "thought twice about it" in joined


def test_a_correct_too_wide_for_one_line_but_splittable_ships_as_two_cues(tmp_path):
    """The other writer of the same rule. repair.py's process() and review_apply.py's
    apply_episode() must not disagree about what a legal split is, or a correction split
    on one re-run and refused on the other. Same verified fixture as repair.py's own test:
    at 10.0s the 84-char correction is over_line_len only (no over_cps), and the sentence-
    boundary split gives two individually legal single-line halves."""
    half1 = "The captain ordered everyone to abandon ship at once."
    half2 = "Nobody thought twice about it."
    rows = [{"start": 100.0, "end": 110.0, "text": "I saw spondum"}]
    stem = _muxed(tmp_path, "ep_split", rows)
    store = decisions.record({}, "I saw spondum", "I saw Spandam", "correct", text=f"{half1} {half2}")

    review_apply.apply_episode(stem, store, apply=True)

    cues = _cues(stem + SRT)
    assert len(cues) == 2, "two cues, not one -- a single cue could never legally hold this text"
    joined = "\n".join(t for _, t in cues)
    assert "abandon ship at once" in joined and "Nobody thought twice" in joined


def test_a_show_sweep_invalidates_only_the_episodes_that_change(tmp_path):
    """Three episodes, one verdict."""
    hit = _muxed(tmp_path, "ep_a", [{"start": 0.0, "end": 2.0, "text": "I saw spondum"}])
    miss1 = _muxed(tmp_path, "ep_b", [{"start": 0.0, "end": 2.0, "text": "the ship sailed"}])
    miss2 = _muxed(tmp_path, "ep_c", [{"start": 0.0, "end": 2.0, "text": "he went thataway"}])
    store = decisions.record({}, "I saw spondum", "I saw Spandam", "reject")

    for stem in (hit, miss1, miss2):
        review_apply.apply_episode(stem, store, apply=True)

    assert not os.path.exists(hit + STAMP), "the episode that changed is re-opened"
    assert os.path.exists(miss1 + STAMP) and os.path.exists(miss2 + STAMP), "untouched episodes keep their stamps"


def test_the_rebuilt_srt_wraps_long_cards_the_way_the_pipeline_does(tmp_path):
    """Every fixture above is under MAX_LINE, so none of them exercise wrap_balance's
    multi-line branch -- the previous suite asserted byte-identity nowhere near it. A card
    long enough to wrap must come out wrapped, and compared WITH its line breaks."""
    long_text = "This is a much longer line of dialogue that has to wrap across two lines"
    rows = [{"start": 0.0, "end": 8.0, "text": long_text}]
    stem = _muxed(tmp_path, "ep_wrap", rows)
    store = decisions.record({}, long_text, "whatever", "reject")

    review_apply.apply_episode(stem, store, apply=True)

    import reflow

    assert _cues(stem + SRT)[0][1] == reflow.wrap_balance(long_text)
    assert "\n" in _cues(stem + SRT)[0][1], "the fixture must actually reach the wrapping branch"


def test_a_sweep_resolves_the_store_per_show_not_once(tmp_path, monkeypatch, capsys):
    """A sweep that spans two shows must not check both against one show's verdicts.

    Resolving the store once from the first episode found is silent when it is wrong: the
    other show's episodes report `changed: 0` with no error, which is indistinguishable
    from "no verdicts recorded for them". Nothing crashes and nothing is written -- the
    operator is simply told the wrong thing."""
    a = tmp_path / "Show A" / "S1"
    b = tmp_path / "Show B" / "S1"
    a.mkdir(parents=True)
    b.mkdir(parents=True)
    ep_a = _muxed(a, "a1", [{"start": 0.0, "end": 2.0, "text": "I saw spondum"}])
    ep_b = _muxed(b, "b1", [{"start": 0.0, "end": 2.0, "text": "he went thataway"}])
    store_a = decisions.record({}, "I saw spondum", "I saw Spandam", "reject")
    store_b = decisions.record({}, "he went thataway", "he went that way", "reject")

    def fake_decisions_for(path, *a_, **k):
        return (store_a, "Show A") if "Show A" in path else (store_b, "Show B")

    monkeypatch.setattr(decisions, "decisions_for", fake_decisions_for)
    review_apply.main([str(tmp_path), "--apply"])

    assert not os.path.exists(ep_a + STAMP), "Show A's verdict must apply to Show A"
    assert not os.path.exists(ep_b + STAMP), "Show B's verdict must apply to Show B"


def test_a_show_that_cannot_be_resolved_is_reported_not_silently_empty(tmp_path, monkeypatch, capsys):
    """An unresolvable show yields an empty store, and every episode then reports 0 changed
    -- the same output as "nothing to fix". A misconfigured GLOSSARY_DIR/DECISIONS_DIR would
    look like a clean run. It has to say so."""
    ep = _muxed(tmp_path, "orphan", [{"start": 0.0, "end": 2.0, "text": "I saw spondum"}])
    monkeypatch.setattr(decisions, "decisions_for", lambda *a, **k: ({}, ""))

    review_apply.main([str(tmp_path)])

    assert "no decision store" in capsys.readouterr().out.lower(), "silence here reads as success"
    assert os.path.exists(ep + STAMP)


def test_cli_refuses_a_damaged_store_instead_of_applying_the_stale_loaded_one(tmp_path, monkeypatch, capsys):
    """#355: the Apply CLI must not apply from a stale/empty store or overwrite a damaged one."""
    stem = _muxed(tmp_path, "ep_damaged", [{"start": 0.0, "end": 2.0, "text": "I saw spondum"}])
    ddir = tmp_path / "decisions"
    ddir.mkdir()
    raw = b'{"show": "Show A", "decisions": [{"orig": "alpha"'
    store_path = ddir / "Show A.json"
    store_path.write_bytes(raw)
    monkeypatch.setattr(decisions, "DECISIONS_DIR", str(ddir))
    monkeypatch.setattr(decisions, "show_for", lambda *a, **k: "Show A")

    review_apply.main([str(tmp_path), "--apply"])

    assert "decision store" in capsys.readouterr().out.lower()
    assert store_path.read_bytes() == raw
    assert not os.path.exists(stem + SRT), "nothing may be applied from a store that did not load"
    assert os.path.exists(stem + STAMP)


# --- [F-3] the write-back against a signs merge that fails -------------------
# Both pre-merge reviews reached this path and disagreed about it, which is why it gets a
# test rather than an argument. `dub_signs_merge.build()` returns "no-signs", 0, 0 at
# dub_signs_merge.py:127 -- BEFORE writing any .ass -- and process_one can also return
# "build-error" (:181) or "no-video" (:176), or "empty" when build succeeded with dub == 0.


def _merged_episode(tmp_path, name="ep_signs"):
    """A muxed, signs-bearing episode: conf.json + stamp, no sidecar, plus the stale .ass
    that mux would have removed had it not been muxed from one."""
    rows = [{"start": 0.0, "end": 2.0, "text": "I saw spondum"}]
    stem = _muxed(tmp_path, name, rows, ass=True)
    return stem, rows


def test_a_write_back_leaves_a_muxable_sidecar_when_signs_cannot_be_merged(tmp_path):
    """The outcome asserted, not assumed.

    review_apply removes the stale .ass and writes an .srt. If the next pass's signs merge
    returns no-signs, no .ass is produced and the .srt is NOT removed
    (dub_signs_merge.py:127 returns before both), so mux.sub_source falls back to the srt
    and the episode still muxes -- carrying the human's verdict, without signs that pass.

    That is recoverable rather than lost, which is what the rebuttal argued. It is asserted
    here so the next reader does not have to re-derive it from two contradicting reviews."""
    stem, _ = _merged_episode(tmp_path)
    store = decisions.record({}, "I saw spondum", "I saw Spandam", "reject")

    review_apply.apply_episode(stem, store, apply=True)

    assert os.path.exists(stem + SRT), "an srt is what mux falls back to when there is no ass"
    assert not os.path.exists(stem + ASS), "and the stale ass is gone, or it would win and ship the old text"
    assert not os.path.exists(stem + STAMP), "the episode is re-opened either way"


def test_the_write_back_is_idempotent_across_a_failed_signs_pass(tmp_path):
    """A failing signs merge leaves the srt in place, so the next merge sweep finds the same
    sidecar and runs the whole thing again. Re-running the write-back on that state must not
    compound: same sidecar, same stamp state, no second stale ass."""
    stem, _ = _merged_episode(tmp_path)
    store = decisions.record({}, "I saw spondum", "I saw Spandam", "reject")

    first = review_apply.apply_episode(stem, store, apply=True)
    srt_after_first = open(stem + SRT).read()
    second = review_apply.apply_episode(stem, store, apply=True)

    assert first["changed"] == second["changed"] == 1
    assert open(stem + SRT).read() == srt_after_first, "a second pass changes nothing"
    assert not os.path.exists(stem + ASS)


def test_an_episode_that_never_had_signs_is_handled_the_same_way(tmp_path):
    """The counterpart, so the test above is not just describing the ass-removal branch. A
    dialogue-only episode has no ass to remove and must still be re-opened."""
    rows = [{"start": 0.0, "end": 2.0, "text": "I saw spondum"}]
    stem = _muxed(tmp_path, "ep_nosigns", rows, ass=False)
    store = decisions.record({}, "I saw spondum", "I saw Spandam", "reject")

    res = review_apply.apply_episode(stem, store, apply=True)

    assert res["changed"] == 1 and res.get("ass_dropped") is None
    assert os.path.exists(stem + SRT) and not os.path.exists(stem + STAMP)


def test_removing_a_stale_ass_is_recorded_so_a_lost_signs_pass_is_noticeable(tmp_path):
    """ "Recoverable" requires someone noticing. An episode that HAD signs and comes back
    without them is only distinguishable from one that never had them if the write-back says
    it dropped an ass -- nothing downstream can tell afterwards, because the ass is gone."""
    signs, _ = _merged_episode(tmp_path, "ep_had_signs")
    plain = _muxed(tmp_path, "ep_never_had", [{"start": 0.0, "end": 2.0, "text": "I saw spondum"}], ass=False)
    store = decisions.record({}, "I saw spondum", "I saw Spandam", "reject")

    had = review_apply.apply_episode(signs, store, apply=True)
    never = review_apply.apply_episode(plain, store, apply=True)

    assert had.get("ass_dropped") is True
    assert never.get("ass_dropped") is None, "the two cases must be distinguishable in the result"


def test_an_untimed_word_in_the_card_falls_back_instead_of_raising(tmp_path):
    """R-B2. A persisted words.json is ALLOWED to hold a word with no timing of its own --
    punctuation.restore() inserts them, and repair's window helper is written to exclude
    them so card_split degrades to the proportional fallback. review_apply filtered the
    window itself with `w.get("start", 0) >= start`, which compares None against a float
    and raises TypeError before that fallback can ever be reached: the Apply endpoint
    returned no srt and left the stamp in place, so the reviewed correction never shipped.
    Both writers now select the window through card_split.card_words."""
    half1 = "The captain ordered everyone to abandon ship at once."
    half2 = "Nobody thought twice about it."
    rows = [{"start": 100.0, "end": 110.0, "text": "I saw spondum"}]
    stem = _muxed(tmp_path, "ep_untimed", rows)
    with open(stem + ".dubtitles.words.json", "w") as f:
        json.dump(
            {
                "transcribe_version": common.TRANSCRIBE_VERSION,
                "words": [
                    {"word": "I", "start": 100.0, "end": 100.5},
                    {"word": "saw", "start": 101.0, "end": None},  # restore() inserted, no timing
                    {"word": "spondum", "start": 102.0, "end": 103.0},
                ],
            },
            f,
        )
    store = decisions.record({}, "I saw spondum", "I saw Spandam", "correct", text=f"{half1} {half2}")

    res = review_apply.apply_episode(stem, store, apply=True)

    assert not res.get("error"), res
    cues = _cues(stem + SRT)
    assert len(cues) == 2, "the untimed word must degrade to proportional, not abort the split"
    assert not os.path.exists(stem + STAMP)


def test_the_newest_dated_correction_wins_not_the_first_one_written(tmp_path):
    """R-5. `record` replaces per (orig, proposed) pair, so ONE original legitimately holds
    two corrections made against different proposals -- and decisions.corrected_text picks
    the later by `at` (decisions.py:184). review_apply used `next(...)` over file order and
    could write the superseded wording into the reopening srt; if the merge pass then
    stopped before repair.py re-derived it, the visible artifact was the human decision
    they had already replaced."""
    rows = [{"start": 0.0, "end": 4.0, "text": "I saw spondum"}]
    stem = _muxed(tmp_path, "ep_two_corrections", rows)
    store = decisions.record({}, "I saw spondum", "I saw Spandine", "correct", text="old wording")
    store = decisions.record(store, "I saw spondum", "I saw Spandam", "correct", text="new wording")
    # File order is the trap: the superseded entry is first, and it is the older `at`.
    entries = store["decisions"]
    assert entries[0]["text"] == "old wording" and entries[0]["at"] <= entries[1]["at"]

    review_apply.apply_episode(stem, store, apply=True)

    assert [t for _, t in _cues(stem + SRT)] == ["new wording"]


def test_a_rejection_reopens_because_it_reverts_a_repair_that_already_shipped(tmp_path):
    """R-4, closed as won't-fix 2026-09-02, and pinned here so it is not "optimised" again.

    It looks like a rejection cannot change anything -- it leaves the ASR text standing, so
    reopening for one looks like a multi-gigabyte remux for byte-identical output. That is
    wrong, and the reason is that `repair.py` NEVER REWRITES conf.json (it writes only its
    summary sidecar). So conf.json holds raw ASR while the SHIPPED track holds repair's
    output, which may be an auto-admitted repair no human ever approved.

    Rejecting that repair means "the ASR text stands", and the only way to make the video
    say so is to reopen, rebuild the srt from conf.json, and re-mux. The remux is the whole
    point: it REVERTS. Skipping it would leave the rejected repair on screen forever, with
    the store claiming the reviewer had settled the line."""
    rows = [{"start": 0.0, "end": 2.0, "text": "I saw spondum"}]
    stem = _muxed(tmp_path, "ep_reject_reverts", rows)
    store = decisions.record({}, "I saw spondum", "I saw Spandam", "reject")

    res = review_apply.apply_episode(stem, store, apply=True)

    assert res["changed"] == 1, "a rejection must still reopen -- it reverts what shipped"
    assert not os.path.exists(stem + STAMP)
    assert "I saw spondum" in open(stem + SRT).read(), "and the rebuilt srt carries the ASR text"


# --- already-applied waiting episodes: loose .srt, no stamp, no .ass ---------------------------------------------


def _waiting(tmp_path, name="Show - S01E05", *, video="older", stamp=False, ass=False):
    """An episode in the state an Apply left behind: it wrote the .srt and dropped the stamp."""
    root = tmp_path / "library"
    folder = root / "Show" / "Season 1"
    folder.mkdir(parents=True, exist_ok=True)
    stem = str(folder / name)
    with open(stem + CONF, "w") as f:
        json.dump([{"start": 0.0, "end": 2.0, "text": "I saw spondum"}], f)
    with open(stem + SRT, "w") as f:
        f.write("1\n00:00:00,000 --> 00:00:02,000\nI saw spondum\n\n")
    if ass:
        open(stem + ASS, "w").close()
    if stamp:
        open(stem + STAMP, "w").close()
    if video is not None:
        v = stem + ".mkv"
        open(v, "w").close()
        if video == "newer":  # the release was replaced after the subtitle was written
            os.utime(stem + SRT, (1000, 1000))
            os.utime(v, (2000, 2000))
        else:
            os.utime(v, (1000, 1000))
            os.utime(stem + SRT, (2000, 2000))
    return root, stem


def test_pickup_queues_waiting_episodes_and_writes_no_media(tmp_path, monkeypatch):
    root, stem = _waiting(tmp_path)
    rdir = tmp_path / "requests"
    monkeypatch.setenv("REQUESTS_DIR", str(rdir))
    before = open(stem + SRT).read()
    mtime = os.stat(stem + SRT).st_mtime

    dry = review_apply.queue_waiting(str(root), apply=False)
    assert dry["waiting"] == 1 and dry["would_queue"] == ["Show/Season 1/Show - S01E05"]
    assert not rdir.exists(), "dry run writes no request"

    done = review_apply.queue_waiting(str(root), apply=True)

    assert done["queued"] == 1, done
    doc = json.loads(next(rdir.glob("*.json")).read_text())
    assert doc["show"] == "Show" and doc["season"] == 1 and doc["episode_re"] == r"(?:[Ee]0*(?:5))(?!\d)"
    assert open(stem + SRT).read() == before and os.stat(stem + SRT).st_mtime == mtime
    assert not os.path.exists(stem + STAMP) and not os.path.exists(stem + ASS)


def test_pickup_does_not_record_a_video_identity(tmp_path, monkeypatch):
    """The queued request names the episode only; video identity belongs to #279."""
    root, _stem = _waiting(tmp_path)
    rdir = tmp_path / "requests"
    monkeypatch.setenv("REQUESTS_DIR", str(rdir))

    res = review_apply.queue_waiting(str(root), apply=True)

    assert res["queued"] == 1, res
    doc = json.loads(next(rdir.glob("*.json")).read_text())
    assert "video_size" not in doc and "video_mtime_ns" not in doc


def test_pickup_skips_a_loose_srt_that_belongs_to_an_old_release(tmp_path, monkeypatch):
    """Never apply an old subtitle to a new release: a video newer than its loose .srt is
    the replaced-release case, and it must not be queued. A missing video is skipped too."""
    root, replaced = _waiting(tmp_path, "Replaced - S01E01", video="newer")
    root2, gone = _waiting(tmp_path / "2", "Gone - S01E01", video=None)
    rdir = tmp_path / "requests"
    monkeypatch.setenv("REQUESTS_DIR", str(rdir))

    res = review_apply.queue_waiting(str(root), apply=True)
    res2 = review_apply.queue_waiting(str(root2), apply=True)

    assert res["waiting"] == 0 and res["queued"] == 0, res
    assert res["stale"] == [{"stem": "Show/Season 1/Replaced - S01E01", "reason": "video-newer"}], res
    assert res2["waiting"] == 0 and res2["queued"] == 0, res2
    assert res2["stale"] == [{"stem": "Show/Season 1/Gone - S01E01", "reason": "no-video"}], res2
    assert not rdir.exists() or not list(rdir.glob("*.json"))


def test_pickup_queues_a_fresh_srt_even_when_a_done_request_recorded_an_earlier_video(tmp_path, monkeypatch):
    """S1: a completed request's legacy video identity must not mark a later release's fresh
    subtitle as the old leftover; only the video-vs-srt age check decides."""
    root, stem = _waiting(tmp_path)
    rdir = tmp_path / "requests"
    done = rdir / "done"
    done.mkdir(parents=True)
    (done / "old.json").write_text(
        json.dumps(
            {
                "id": "old",
                "show": "Show",
                "episode_path": "Season 1/Show - S01E05",
                "status": "done",
                "created_at": "2026-12-24T10:00:00.000000Z",
                "video_size": 1,
                "video_mtime_ns": 1,
            }
        )
    )
    video = stem + ".mkv"
    with open(video, "w") as f:
        f.write("a newer replacement release")
    os.utime(video, (3000, 3000))
    os.utime(stem + SRT, (4000, 4000))
    monkeypatch.setenv("REQUESTS_DIR", str(rdir))

    res = review_apply.queue_waiting(str(root), apply=True)

    assert res["waiting"] == 1 and res["queued"] == 1, res
    assert res["stale"] == [], res
    new_request = json.loads(next(rdir.glob("*.json")).read_text())
    assert "video_size" not in new_request and "video_mtime_ns" not in new_request


def test_pickup_skips_stamped_and_ass_episodes(tmp_path, monkeypatch):
    root, _ = _waiting(tmp_path, "Delivered - S01E01", stamp=True)
    _waiting(tmp_path, "Signs - S01E02", ass=True)
    monkeypatch.setenv("REQUESTS_DIR", str(tmp_path / "requests"))

    res = review_apply.queue_waiting(str(root), apply=True)

    assert res["waiting"] == 0 and res["queued"] == 0, res
    assert res["skipped"].get("stamped") == 1 and res["skipped"].get("has-ass") == 1
    assert not list((tmp_path / "requests").glob("*.json"))


def test_reapplying_a_loose_srt_older_than_its_video_is_refused(tmp_path):
    """The old release's subtitle sits beside a newer video. Rewriting the srt from the
    old conf.json and queueing a rebuild would put it into the new release."""
    root, stem = _waiting(tmp_path, video="newer")
    store = decisions.record({}, "I saw spondum", "I saw Spandam", "reject")
    before = open(stem + SRT).read()

    assert review_apply.waiting_state(stem) == "video-newer"
    res = review_apply.apply_episode(stem, store, apply=True)

    assert res.get("error") and "older than the video" in res["error"]
    assert open(stem + SRT).read() == before
    assert not os.path.exists(stem + STAMP)


def test_pickup_cli_writes_the_request(tmp_path, monkeypatch):
    root, _ = _waiting(tmp_path)
    rdir = tmp_path / "requests"
    monkeypatch.setenv("REQUESTS_DIR", str(rdir))

    review_apply.main(["--pickup-waiting", str(root), "--apply"])

    assert len(list(rdir.glob("*.json"))) == 1


def test_pickup_cli_exits_nonzero_when_an_episode_cannot_be_queued(tmp_path, monkeypatch, capsys):
    root, _ = _waiting(tmp_path)
    (root / "Loose - S01E01.mkv").write_text("")
    (root / "Loose - S01E01.eng.dubtitles.srt").write_text("1\n00:00:00,000 --> 00:00:02,000\nx\n\n")
    os.utime(root / "Loose - S01E01.mkv", (1000, 1000))
    os.utime(root / "Loose - S01E01.eng.dubtitles.srt", (2000, 2000))
    monkeypatch.setenv("REQUESTS_DIR", str(tmp_path / "requests"))

    rc = review_apply.main(["--pickup-waiting", str(root), "--apply"])

    assert rc != 0
    assert "ERROR" in capsys.readouterr().out


def test_waiting_state_refuses_a_path_outside_the_library(tmp_path):
    """The library root is the containment boundary: an episode stem outside it is refused."""
    library = tmp_path / "library"
    outside = tmp_path / "outside"
    (library / "Show").mkdir(parents=True)
    outside.mkdir()
    stem = outside / "Show - S01E01"
    (outside / "Show - S01E01.eng.dubtitles.srt").write_text("1\n00:00:00,000 --> 00:00:02,000\nx\n\n")

    with pytest.raises(ValueError, match="outside the library root"):
        review_apply.waiting_state(str(stem), root=str(library))


def test_waiting_state_serves_a_sidecar_symlink_outside_the_library(tmp_path):
    """Containment is lexical: an in-folder .srt symlink keeps its in-library spelling."""
    library = tmp_path / "library"
    show = library / "Show"
    show.mkdir(parents=True)
    outside = tmp_path / "outside.eng.dubtitles.srt"
    outside.write_text("1\n00:00:00,000 --> 00:00:02,000\nx\n\n")
    stem = show / "Show - S01E01"
    (show / "Show - S01E01.eng.dubtitles.srt").symlink_to(outside)
    video = show / "Show - S01E01.mkv"
    video.write_bytes(b"x")
    os.utime(video, (1000, 1000))
    os.utime(outside, (2000, 2000))

    assert review_apply.waiting_state(str(stem), root=str(library)) == "waiting"


def test_queue_waiting_queues_a_sidecar_symlink_outside_the_library(tmp_path, monkeypatch):
    """The pickup sweep keeps a lexical in-library sidecar symlink."""
    library = tmp_path / "library"
    show = library / "Show"
    show.mkdir(parents=True)
    outside = tmp_path / "outside.eng.dubtitles.srt"
    outside.write_text("1\n00:00:00,000 --> 00:00:02,000\nx\n\n")
    (show / "Show - S01E01.eng.dubtitles.srt").symlink_to(outside)
    video = show / "Show - S01E01.mkv"
    video.write_bytes(b"x")
    os.utime(video, (1000, 1000))
    os.utime(outside, (2000, 2000))
    monkeypatch.setenv("REQUESTS_DIR", str(tmp_path / "requests"))

    res = review_apply.queue_waiting(str(library), apply=True)

    assert res["waiting"] == 1 and res["queued"] == 1, res


def test_waiting_state_refuses_dot_segment_traversal(tmp_path):
    """A lexical '../' path is refused before realpath even runs."""
    library = tmp_path / "library"
    (library / "Show").mkdir(parents=True)
    stem = library / "Show" / ".." / ".." / "outside" / "Show - S01E01"

    with pytest.raises(ValueError, match="dot segments"):
        review_apply.waiting_state(str(stem), root=str(library))


def test_common_contain_under_returns_the_lexical_path_inside_the_root(tmp_path):
    """The shared helper returns the lexical in-root spelling; symlinks are not resolved."""
    root = tmp_path / "library"
    inside = root / "Show" / "Show - S01E01"
    inside.parent.mkdir(parents=True)
    inside.write_text("")
    link = root / "Show" / "Show - S01E01.mkv"
    link.symlink_to(inside)
    outside = tmp_path / "outside.mkv"
    outside.write_text("")
    external = root / "Show" / "external.mkv"
    external.symlink_to(outside)

    assert common.contain_under(str(root), str(inside)) == str(inside)
    assert common.contain_under(str(root), str(link)) == str(link)
    assert common.contain_under(str(root), str(external)) == str(external)
    with pytest.raises(ValueError, match="outside"):
        common.contain_under(str(root), str(outside))


def test_waiting_state_serves_an_episode_in_a_symlinked_season_folder(tmp_path):
    """A season folder linked to another disk keeps its lexical path inside the library."""
    library = tmp_path / "library"
    (library / "Show").mkdir(parents=True)
    storage = tmp_path / "storage" / "Season 1"
    storage.mkdir(parents=True)
    video = storage / "Show - S01E01.mkv"
    video.write_bytes(b"x")
    srt = storage / "Show - S01E01.eng.dubtitles.srt"
    srt.write_text("1\n00:00:00,000 --> 00:00:02,000\nx\n\n")
    (library / "Show" / "Season 1").symlink_to(storage, target_is_directory=True)
    os.utime(video, (1000, 1000))
    os.utime(srt, (2000, 2000))
    stem = library / "Show" / "Season 1" / "Show - S01E01"

    assert review_apply.waiting_state(str(stem), root=str(library)) == "waiting"


def test_waiting_state_serves_an_episode_with_a_symlinked_video(tmp_path):
    """A video linked to another mount is found through its in-folder lexical spelling."""
    library = tmp_path / "library"
    season = library / "Show" / "Season 1"
    season.mkdir(parents=True)
    real_video = tmp_path / "storage" / "real.mkv"
    real_video.parent.mkdir()
    real_video.write_bytes(b"x")
    stem = season / "Show - S01E02"
    (season / "Show - S01E02.mkv").symlink_to(real_video)
    srt = season / "Show - S01E02.eng.dubtitles.srt"
    srt.write_text("1\n00:00:00,000 --> 00:00:02,000\nx\n\n")
    os.utime(real_video, (1000, 1000))
    os.utime(srt, (2000, 2000))

    assert review_apply.waiting_state(str(stem), root=str(library)) == "waiting"


def test_apply_episode_reopens_an_episode_in_a_symlinked_season_folder(tmp_path):
    """Apply writes the in-library spelling through a symlinked season folder."""
    library = tmp_path / "library"
    (library / "Show").mkdir(parents=True)
    storage = tmp_path / "storage" / "Season 1"
    storage.mkdir(parents=True)
    (library / "Show" / "Season 1").symlink_to(storage, target_is_directory=True)
    stem = str(library / "Show" / "Season 1" / "Show - S01E03")
    with open(stem + CONF, "w") as f:
        json.dump([{"start": 0.0, "end": 2.0, "text": "I saw spondum"}], f)
    with open(stem + STAMP, "w") as f:
        json.dump({"muxed": True, "version": 7, "size": 1, "mtime": 1.0}, f)
    video = stem + ".mkv"
    open(video, "w").close()
    os.utime(video, (1000, 1000))
    store = decisions.record({}, "I saw spondum", "I saw Spandam", "reject")

    res = review_apply.apply_episode(stem, store, apply=True, root=str(library))

    assert not res.get("error"), res
    assert res["changed"] == 1
    assert "I saw spondum" in open(stem + SRT).read()
    assert not os.path.exists(stem + STAMP)


def test_contain_under_root_slash_accepts_top_level_paths():
    """Root '/' must not double the separator and refuse every path beneath it."""
    assert common.contain_under("/", "/anime") == "/anime"
    assert common.contain_under("/", "/anime/episode.mkv") == "/anime/episode.mkv"


def test_waiting_state_serves_a_top_level_video_under_root_slash(tmp_path):
    """An episode directly in a top-level folder keeps working with root '/'."""
    stem = tmp_path / "Show - S01E01"
    video = tmp_path / "Show - S01E01.mkv"
    video.write_bytes(b"x")
    srt = tmp_path / "Show - S01E01.eng.dubtitles.srt"
    srt.write_text("1\n00:00:00,000 --> 00:00:02,000\nx\n\n")
    os.utime(video, (1000, 1000))
    os.utime(srt, (2000, 2000))

    assert review_apply.waiting_state(str(stem), root="/") == "waiting"


def _unreadable_store(tmp_path, monkeypatch, kind):
    """A store path that fails with something other than FileNotFoundError (ELOOP, root-safe): os.path.exists says False."""
    ddir = tmp_path / "decisions"
    if kind == "store":
        ddir.mkdir()
        os.symlink("Show A.json", ddir / "Show A.json")
    else:
        os.symlink("decisions", ddir)
    monkeypatch.setattr(decisions, "DECISIONS_DIR", str(ddir))
    monkeypatch.setattr(decisions, "show_for", lambda *a, **k: "Show A")


@pytest.mark.parametrize("kind", ["store", "directory"])
def test_cli_refuses_every_episode_when_the_store_looks_absent_but_is_unreadable(tmp_path, monkeypatch, capsys, kind):
    stems = [_muxed(tmp_path, n, [{"start": 0.0, "end": 2.0, "text": "I saw spondum"}]) for n in ("ep1", "ep2")]
    _unreadable_store(tmp_path, monkeypatch, kind)

    review_apply.main([str(tmp_path), "--apply"])

    out = capsys.readouterr().out
    assert out.count("REFUSED") == 2 and '"refused": 2' in out, out
    for stem in stems:
        assert os.path.exists(stem + STAMP) and not os.path.exists(stem + SRT)
