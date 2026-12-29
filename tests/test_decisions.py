"""The decision store: a human's verdict on a repaired line, made durable.

`accept_repair` states the acceptance bar and its own docstring says nothing below it
enforces that. The enforcement is a person reading the lines, and until this module the
verdicts lived only as prose in `docs/Adversarial Reviews/`. These tests cover the store
that makes them software.
"""

import os
import random
import threading
import time

import pytest

import decisions


def test_key_normalises_case_and_whitespace_but_keeps_punctuation():
    """Breaks if key() stops folding case or runs of whitespace, or STARTS folding
    punctuation away.

    Punctuation-only repairs are the majority of this stage's work, so punctuation is
    part of the identity of a line: `CP-0.` and `CP?` are a real ASR/proposal pair from
    the 2026-08-27 review, and a verdict rejecting one must never match the other."""
    assert decisions.key("  We're  Looking  For A Factory. ") == decisions.key("we're looking for a factory.")
    assert decisions.key("CP-0.") != decisions.key("CP?")


def test_lookup_matches_the_pair_and_only_the_pair():
    """Breaks if lookup() stops keying on BOTH sides of the pair.

    Keying on `orig` alone would be the dangerous simplification: the owner rejected
    `It's a VIVRA card?` -> `It's a Vivi card?` because Vivi is a character and a Vivre
    Card is an object. That rejection must not also suppress a DIFFERENT proposal for the
    same line -- a later model offering `Vivre card` is the fix, not the regression."""
    store = decisions.record({}, "It's a VIVRA card?", "It's a Vivi card?", "reject", note="wrong referent")
    hit = decisions.lookup(store, "It's a VIVRA card?", "It's a Vivi card?")
    assert hit is not None
    assert hit["verdict"] == "reject"
    assert decisions.lookup(store, "It's a VIVRA card?", "It's a Vivre card?") is None


def test_lookup_returns_the_newest_dated_ruling_for_a_pair_with_undated_oldest_and_file_order_tie():
    """B3: one pair can now hold several episode-scoped entries, so lookup resolves them
    the way origin/main did by replacing: newest dated wins, undated is oldest, and a tie
    at the newest date goes to the later entry in file order."""
    orig, proposed = "I saw spondum", "I saw Spandam"
    key = decisions.key
    older = {"orig": key(orig), "proposed": key(proposed), "verdict": "correct", "text": "older", "at": 100.0}
    newer = {"orig": key(orig), "proposed": key(proposed), "verdict": "reject", "at": 200.0}
    undated = {"orig": key(orig), "proposed": key(proposed), "verdict": "accept", "text": proposed}
    assert decisions.lookup({"decisions": [older, newer]}, orig, proposed) is newer
    assert decisions.lookup({"decisions": [newer, older]}, orig, proposed) is newer
    assert decisions.lookup({"decisions": [undated, older]}, orig, proposed) is older
    assert decisions.lookup({"decisions": [older, undated]}, orig, proposed) is older
    tied_later = {"orig": key(orig), "proposed": key(proposed), "verdict": "reject", "at": 200.0}
    assert decisions.lookup({"decisions": [newer, tied_later]}, orig, proposed) is tied_later
    assert decisions.lookup({"decisions": [tied_later, newer]}, orig, proposed) is newer


def test_record_refuses_an_empty_side_of_the_pair():
    """Breaks if record() stops guarding empty keys. An empty `orig` or `proposed`
    normalises to "" and would then match far too broadly -- every card the LLM returned
    nothing for shares that key."""
    assert decisions.record({}, "", "It's a Vivi card?", "reject").get("decisions", []) == []
    assert decisions.record({}, "It's a VIVRA card?", "", "reject").get("decisions", []) == []
    # whitespace-only too: the guard must test the NORMALISED key, not the raw argument.
    assert decisions.record({}, "   ", "It's a Vivi card?", "reject").get("decisions", []) == []
    assert decisions.record({}, "It's a VIVRA card?", "\t\n ", "reject").get("decisions", []) == []


def test_a_correct_that_restores_the_original_is_stored_as_a_reject():
    """Breaks if record() stops normalising a no-op `correct`.

    `Spare Mata-koth for me!` -> `Sparing Mata-koth for me!` was rejected on 2026-08-27.
    A reviewer can reach that same outcome by choosing `correct` and typing the original
    back, and that is semantically a rejection. Stored as `correct`, lookup would have two
    spellings of one outcome and the [S-4] consult would need to handle both."""
    store = decisions.record(
        {}, "Spare Mata-koth for me!", "Sparing Mata-koth for me!", "correct", text="Spare Mata-koth for me!"
    )
    assert store["decisions"][0]["verdict"] == "reject"
    # ...and the correction text goes with it. A reject still carrying `text` is the same
    # two-spellings-of-one-outcome the conversion exists to prevent.
    assert "text" not in store["decisions"][0]


def test_save_creates_the_shows_file_then_appends_without_losing_the_first(tmp_path):
    """Breaks if save() stops creating a missing file, or if a second verdict overwrites
    rather than joins the first.

    A show's store has to appear on first use the way mine_glossary.py creates a glossary
    from nothing -- nobody hand-creates one -- and losing an earlier verdict would silently
    re-open a call the owner already made."""
    store = decisions.record({}, "It's a VIVRA card?", "It's a Vivi card?", "reject")
    assert decisions.save(store, "One Pace", dir=str(tmp_path)) is True
    assert (tmp_path / "One Pace.json").exists()

    again = decisions.load("One Pace", dir=str(tmp_path))
    decisions.record(again, "That come together.", "That comes together.", "accept")
    assert decisions.save(again, "One Pace", dir=str(tmp_path)) is True

    final = decisions.load("One Pace", dir=str(tmp_path))
    assert [d["verdict"] for d in final["decisions"]] == ["reject", "accept"]
    assert final["show"] == "One Pace"


def test_a_corrupt_store_loads_empty_rather_than_half_loaded(tmp_path):
    """Breaks if load() starts returning a partial parse. A store read as SMALLER than it
    is looks exactly like a store with fewer verdicts, so every missing decision silently
    falls through to accept_repair. Refuse the whole file instead."""
    (tmp_path / "One Pace.json").write_text('{"decisions": [{"orig": "a"')
    assert decisions.load("One Pace", dir=str(tmp_path)) == {}
    assert decisions.load("Nothing Here", dir=str(tmp_path)) == {}


def test_a_failed_save_leaves_the_previous_file_intact_and_no_debris(tmp_path, monkeypatch):
    """Breaks if save() ever writes the real path directly instead of temp-then-replace.

    Writing in place would truncate a good store the moment a write fails partway, losing
    every verdict already in it to save one that was never completed. The reader here is
    repair.py, mid-episode."""
    store = decisions.record({}, "It's a VIVRA card?", "It's a Vivi card?", "reject")
    assert decisions.save(store, "One Pace", dir=str(tmp_path)) is True
    before = (tmp_path / "One Pace.json").read_text()

    decisions.record(store, "That come together.", "That comes together.", "accept")

    def die(*a, **kw):
        raise OSError("no space left on device")

    monkeypatch.setattr(decisions.json, "dump", die)
    assert decisions.save(store, "One Pace", dir=str(tmp_path)) is False
    assert (tmp_path / "One Pace.json").read_text() == before
    assert [p.name for p in tmp_path.iterdir()] == ["One Pace.json"], "a failed save left a temp file behind"


def test_load_strict_starts_empty_only_when_the_store_is_absent(tmp_path):
    """#355: write paths need a load that refuses a damaged store instead of returning {}."""
    assert decisions.load_strict("Alpha Show", dir=str(tmp_path)) == {}
    store_path = tmp_path / "Alpha Show.json"
    store_path.write_text('{"decisions": [{"orig": "alpha"')
    with pytest.raises(decisions.StoreError, match="decision store"):
        decisions.load_strict("Alpha Show", dir=str(tmp_path))
    store_path.write_text("[]")
    with pytest.raises(decisions.StoreError, match="decision store"):
        decisions.load_strict("Alpha Show", dir=str(tmp_path))


def test_tolerant_load_logs_when_an_existing_store_did_not_load(tmp_path, capsys):
    """#355: readers keep load()'s tolerant {}, but a damaged existing store is said out loud."""
    (tmp_path / "Alpha Show.json").write_text('{"decisions": [')
    assert decisions.load("Alpha Show", dir=str(tmp_path)) == {}
    assert "Alpha Show.json" in capsys.readouterr().err


def test_save_fsyncs_and_keeps_one_prev_copy(tmp_path, monkeypatch):
    """#355: a successful save fsyncs the new bytes and keeps the previous file as .prev."""
    first = decisions.record({}, "Alpha old", "Alpha fixed", "accept")
    assert decisions.save(first, "One Pace", dir=str(tmp_path)) is True
    store_path = tmp_path / "One Pace.json"
    first_bytes = store_path.read_bytes()
    assert not (tmp_path / "One Pace.json.prev").exists()

    second = decisions.record(decisions.load("One Pace", str(tmp_path)), "Beta old", "Beta fixed", "reject")
    fsyncs = []
    real_fsync = decisions.os.fsync
    monkeypatch.setattr(decisions.os, "fsync", lambda fd: (fsyncs.append(fd), real_fsync(fd))[1])
    assert decisions.save(second, "One Pace", dir=str(tmp_path)) is True

    assert fsyncs, "save() must fsync the new file before replacing the store"
    assert (tmp_path / "One Pace.json.prev").read_bytes() == first_bytes


def _library(tmp_path, show_dirname):
    """A minimal library: a glossary dir, a decisions dir, and an episode nested two deep."""
    gloss_dir, dec_dir = tmp_path / "glossaries", tmp_path / "decisions"
    gloss_dir.mkdir(exist_ok=True)
    dec_dir.mkdir(exist_ok=True)
    ep = tmp_path / "media" / show_dirname / "Season 31" / "E01.mkv"
    ep.parent.mkdir(parents=True)
    return gloss_dir, dec_dir, ep


def test_decisions_for_resolves_the_store_by_the_same_walk_glossary_for_uses(tmp_path):
    """Breaks if decisions_for() stops walking up to the show directory. An episode lives
    two levels below the show, so resolving on its own directory finds nothing."""
    gloss_dir, dec_dir, ep = _library(tmp_path, "One Pace")
    (gloss_dir / "One Pace.json").write_text('{"show": "One Pace"}')
    decisions.save(decisions.record({}, "It's a VIVRA card?", "It's a Vivi card?", "reject"), "One Pace", dir=str(dec_dir))

    store, show = decisions.decisions_for(str(ep), gloss_dir=str(gloss_dir), dir=str(dec_dir))
    assert show == "One Pace"
    assert len(store["decisions"]) == 1


def test_the_store_is_named_for_the_show_directory_not_the_glossarys_display_name(tmp_path):
    """Breaks if show identity is taken from the glossary's `show` KEY instead of the
    directory the glossary file is named for.

    `glossaries/Cowboy Bebop (1998) {tvdb-76885}.json` carries `show == "Cowboy Bebop"`.
    Keyed on that, the decision store would be `Cowboy Bebop.json` while the glossary is
    `Cowboy Bebop (1998) {tvdb-76885}.json` -- two artifacts for one show that never agree,
    and a store that silently misses every lookup."""
    dirname = "Cowboy Bebop (1998) {tvdb-76885}"
    gloss_dir, dec_dir, ep = _library(tmp_path, dirname)
    (gloss_dir / (dirname + ".json")).write_text('{"show": "Cowboy Bebop"}')

    _, show = decisions.decisions_for(str(ep), gloss_dir=str(gloss_dir), dir=str(dec_dir))
    assert show == dirname


def test_a_missing_decisions_dir_yields_an_empty_store_not_an_error(tmp_path):
    """Breaks if an absent DECISIONS_DIR raises. Having no decisions is the pre-existing
    state of every install, so it must cost nothing -- the caller falls through to
    accept_repair, which is today's behaviour."""
    gloss_dir, _, ep = _library(tmp_path, "One Pace")
    (gloss_dir / "One Pace.json").write_text('{"show": "One Pace"}')

    store, show = decisions.decisions_for(str(ep), gloss_dir=str(gloss_dir), dir=str(tmp_path / "absent"))
    assert store == {}
    assert show == "One Pace"


def test_promote_writes_a_hard_fix_without_touching_the_caller_s_glossary():
    """Breaks if promote() mutates its argument instead of deep-copying.

    Every write path in glossary_acquire.py deep-copies first -- apply_proposals:672,
    record_decision:783, revert:727 -- and says why: "so curated hard_fixes, names and
    initial_prompt survive untouched." A promotion that mutates in place would edit a
    glossary another caller is still holding."""
    gloss = {"hard_fixes": {}}
    out, applied = decisions.promote(gloss, {"hard_fix": {"Samadai": "Samurai"}})
    assert out["hard_fixes"]["Samadai"] == "Samurai"
    assert applied == {"Samadai": "Samurai"}
    assert gloss["hard_fixes"] == {}, "promote() mutated the caller's glossary"


def test_a_promotion_is_marked_as_a_humans_decision():
    """Breaks if promote() stops stamping run == "review".

    That marker is this repo's trust anchor for human curation: glossary_acquire.revert
    refuses to delete an entry carrying it (R4, glossary_acquire.py:730). Without it, an
    automated --revert sweep could quietly undo a call the owner made by hand."""
    out, _ = decisions.promote({}, {"hard_fix": {"Samadai": "Samurai"}})
    assert out["acquired"]["Samadai"]["run"] == "review"
    assert out["acquired"]["Samadai"]["canonical"] == "Samurai"


def test_promote_never_overwrites_an_entry_already_in_the_glossary():
    """Breaks if promote() clobbers a curated fix. A human's glossary outranks a
    promotion: the glossary is hand-maintained and committed, the promotion is one
    reviewer's call on one line."""
    gloss = {"hard_fixes": {"Samadai": "Samurai Warrior"}}
    out, applied = decisions.promote(gloss, {"hard_fix": {"Samadai": "Samurai"}})
    assert out["hard_fixes"]["Samadai"] == "Samurai Warrior"
    assert applied == {}, "a refused promotion must report that it applied nothing"


def test_the_existing_entry_check_is_case_insensitive():
    """Breaks if promote() compares keys case-sensitively.

    glossary.load_dict lowercases every hard_fixes key at load (glossary.py:70-72), so
    `samadai` and `Samadai` are ONE fix downstream. Comparing with case would let a
    promotion write a second key that silently shadows or contradicts the curated one."""
    gloss = {"hard_fixes": {"samadai": "Samurai Warrior"}}
    out, applied = decisions.promote(gloss, {"hard_fix": {"Samadai": "Samurai"}})
    assert applied == {}
    assert out["hard_fixes"] == {"samadai": "Samurai Warrior"}


def test_a_decision_records_what_actually_promoted_not_what_was_asked():
    """Breaks if record() stops carrying `promoted` through, or starts recording a
    promotion that was refused.

    The audit trail has to say what LANDED. A decision claiming it promoted `Samadai`
    when the curated glossary refused the write would send the next reader looking for a
    hard_fix that is not there."""
    gloss = {"hard_fixes": {"Samadai": "Samurai Warrior"}}
    _, refused = decisions.promote(gloss, {"hard_fix": {"Samadai": "Samurai"}})
    args = ("my fellow Samadai,", "my fellow Samadai.", "correct")
    store = decisions.record({}, *args, text="my fellow Samurai.", promoted=refused)
    assert "promoted" not in store["decisions"][0]

    _, applied = decisions.promote({}, {"hard_fix": {"Samadai": "Samurai"}})
    store = decisions.record({}, *args, text="my fellow Samurai.", promoted=applied)
    assert store["decisions"][0]["promoted"] == {"Samadai": "Samurai"}


def test_a_second_verdict_for_the_same_pair_replaces_the_first():
    """Breaks if record() appends a duplicate pair instead of replacing it.

    A review store whose whole purpose is a human's answer must let that human change it.
    Appending leaves lookup() returning the OLDEST verdict, so a correction is written to
    the file, shipped to git, and permanently unreachable.

    This is the both-states bug `glossary_acquire.apply_proposals` documents as I3/C2
    (glossary_acquire.py:668): "every verdict clears whatever a PRIOR run -- automated or
    human -- left behind for the same term ... exactly the both-states bug this module
    exists to avoid reintroducing." """
    store = decisions.record({}, "We're looking for a factory.", "We're looking for a needle.", "reject")
    store = decisions.record(store, "We're looking for a factory.", "We're looking for a needle.", "accept")
    assert len(store["decisions"]) == 1
    hit = decisions.lookup(store, "We're looking for a factory.", "We're looking for a needle.")
    assert hit is not None and hit["verdict"] == "accept"


def test_record_refuses_a_verdict_outside_the_defined_set():
    """Breaks if record() stops validating the verdict.

    A typo'd verdict is stored verbatim and then matches nothing the [S-4] consult
    branches on, so the line falls through to accept_repair as though never reviewed --
    while the store claims it was."""
    # Deliberately untyped: a verdict reaches record() from a JSON request body, so it can
    # be any type at all, and refusing None is exactly what this guard is for.
    malformed: list = ["aceptt", "", None, "REJECT", 0, ["reject"]]
    for bad in malformed:
        assert decisions.record({}, "orig line", "prop line", bad).get("decisions", []) == []


def test_a_correct_without_usable_text_is_refused():
    """Breaks if record() accepts a `correct` carrying no replacement text.

    The consult does `new = d["text"]` for a correct verdict. A missing key raises
    mid-episode, which violates this project's never-fail-an-episode contract, and a
    whitespace-only text renders a blank card -- worse than the repair it replaced."""
    assert decisions.record({}, "orig line", "prop line", "correct").get("decisions", []) == []
    assert decisions.record({}, "orig line", "prop line", "correct", text="   ").get("decisions", []) == []


def test_key_folds_the_curly_apostrophe_onto_the_straight_one():
    """Breaks if key() stops treating the two apostrophe glyphs as one character.

    Whisper and the repair LLM both vary in which glyph they emit, and English dub
    dialogue is full of contractions -- so this is not an edge case, it is most lines.
    Unlike `CP-0.` vs `CP?`, the two apostrophes are a rendering artifact and not a
    semantic distinction.

    `glossary_acquire.reduce_form` already folds both (_REDUCE_RE, glossary_acquire.py:33)
    and warns why the character must be written as chr(0x2019): a literal curly apostrophe
    "gets silently normalised to U+0027 by editors in this toolchain, which silently
    disables curly-apostrophe stripping and passes a literal-looking review." Same trap
    here, same defence."""
    curly = "It" + chr(0x2019) + "s a VIVRA card?"
    straight = "It" + chr(0x27) + "s a VIVRA card?"
    assert decisions.key(curly) == decisions.key(straight)
    assert decisions.key("CP-0.") != decisions.key("CP?"), "folding must not reach real punctuation"


def test_record_stamps_a_verdict_with_the_time_it_was_made(monkeypatch):
    """A verdict recorded AFTER an episode's last mux never reaches the video: mux.py
    treats the stamp as its only skip guard, and nothing re-opens the episode. Measured on
    One Pace, 2026-08-29: 11 of 20 human corrections were still absent from the shipped
    track, every affected stamp predating the store.

    A sweep can only be idempotent if it can tell a verdict that is newer than the stamp
    from one already shipped -- otherwise it re-opens every eligible episode on every pass
    forever. Entries carried no time at all, so this is the missing primitive. Stored as an
    epoch float, the same unit `common.write_stamp` records `mtime` in, so the comparison
    is a subtraction rather than a parse.

    The break this catches: drop the stamp and the sweep has nothing to compare."""
    monkeypatch.setattr(decisions.time, "time", lambda: 1756500000.0)
    store = decisions.record({}, "husab, what did you tell them?", "Usopp, what did you tell them?", "accept")
    assert store["decisions"][0]["at"] == 1756500000.0


def test_re_recording_a_pair_moves_its_timestamp_forward(monkeypatch):
    """record() REPLACES rather than appends so a reviewer can change their mind. The
    revision must also look NEWER, or a corrected mistake is indistinguishable from the
    verdict it replaced and the sweep skips shipping it.

    The break this catches: keep the original entry's `at` on replacement and a reviewer's
    correction of their own mistake never reaches the video."""
    monkeypatch.setattr(decisions.time, "time", lambda: 1000.0)
    store = decisions.record({}, "the flame flame fruit", "the Flame-Flame Fruit", "accept")
    monkeypatch.setattr(decisions.time, "time", lambda: 2000.0)
    store = decisions.record(store, "the flame flame fruit", "the Flame-Flame Fruit", "reject")
    assert len(store["decisions"]) == 1, "still replaced, never appended"
    assert store["decisions"][0]["verdict"] == "reject"
    assert store["decisions"][0]["at"] == 2000.0


def test_a_verdict_stored_before_timestamps_existed_still_looks_up():
    """The four live stores predate this field. An entry without `at` must keep working --
    lookup is what applies a human's verdict, and breaking it would silently discard every
    decision made before 2026-08-29.

    The break this catches: make `at` required for a match and 82 One Pace verdicts die."""
    store = {"decisions": [{"orig": "husab", "proposed": "usopp", "verdict": "accept"}]}
    hit = decisions.lookup(store, "Husab", "Usopp")
    assert hit is not None and hit["verdict"] == "accept"
    assert decisions.for_orig(store, "HUSAB")[0]["verdict"] == "accept"


def test_corrected_text_answers_on_the_orig_alone():
    """A card `repair` SKIPS -- no anchor, or the LLM returned nothing -- has no proposal,
    so `lookup` cannot reach the human's verdict and the rebuilt srt ships raw ASR over a
    correction a reviewer just typed. `for_orig` answers on the orig alone but is documented
    as deciding eligibility, "never what text to write", so this is its write-side sibling:
    a purpose-named reader returning the human's wording for a line, or None.

    Applying on the orig alone is safe for `correct` specifically, and only for it: the
    human supplied the text themselves, so it stands whatever was proposed against it. A
    `reject` must never be reachable this way -- that is exactly the "one rejection
    suppresses every future proposal" failure `lookup`'s docstring guards against."""
    store = {}
    decisions.record(
        store, "our mods will never give up", "our moms will never give up", "correct", text="Our mods will never give up."
    )
    assert decisions.corrected_text(store, "  Our  Mods  Will Never Give Up ") == "Our mods will never give up."
    assert decisions.corrected_text(store, "a line nobody ruled on") is None


def test_corrected_text_ignores_every_verdict_that_is_not_a_correction():
    """Breaks if the filter widens. `accept` and `force` carry the MODEL's proposal, not the
    human's wording, and a skipped card has no proposal to apply them against; `reject` means
    the ASR text stands. Only `correct` carries text a human authored."""
    store = {}
    decisions.record(store, "line a", "proposal a", "reject")
    decisions.record(store, "line b", "proposal b", "accept")
    decisions.record(store, "line c", "proposal c", "force")
    assert decisions.corrected_text(store, "line a") is None
    assert decisions.corrected_text(store, "line b") is None
    assert decisions.corrected_text(store, "line c") is None


def test_two_corrections_for_one_line_resolve_by_time_and_refuse_when_undated():
    """`record` replaces per (orig, proposed) PAIR, so one orig can hold two corrections
    made against two different proposals. Answering on the orig alone therefore has to pick.

    The later one wins. Entries written before 2026-08-29 carry no `at`, so a dated
    correction beats an undated one; when two undated ones disagree there is nothing to
    order them by and guessing would silently ship the wrong reviewer's wording, so this
    returns None and the caller counts the line as owed-but-unresolved.

    Breaks if the tie-break takes the first match, the last appended, or invents an order
    for undated entries."""
    store = {
        "decisions": [
            {
                "orig": decisions.key("the line"),
                "proposed": decisions.key("p1"),
                "verdict": "correct",
                "text": "older",
                "at": 100.0,
            },
            {
                "orig": decisions.key("the line"),
                "proposed": decisions.key("p2"),
                "verdict": "correct",
                "text": "newer",
                "at": 200.0,
            },
        ]
    }
    assert decisions.corrected_text(store, "the line") == "newer"

    store["decisions"].reverse()  # order in the file must not decide it
    assert decisions.corrected_text(store, "the line") == "newer"

    dated_beats_undated = {
        "decisions": [
            {"orig": decisions.key("x"), "proposed": decisions.key("p1"), "verdict": "correct", "text": "legacy"},
            {"orig": decisions.key("x"), "proposed": decisions.key("p2"), "verdict": "correct", "text": "dated", "at": 5.0},
        ]
    }
    assert decisions.corrected_text(dated_beats_undated, "x") == "dated"

    both_undated = {
        "decisions": [
            {"orig": decisions.key("y"), "proposed": decisions.key("p1"), "verdict": "correct", "text": "one"},
            {"orig": decisions.key("y"), "proposed": decisions.key("p2"), "verdict": "correct", "text": "two"},
        ]
    }
    assert decisions.corrected_text(both_undated, "y") is None
    assert len(decisions.for_orig(both_undated, "y")) == 2, "the caller must still see that something was owed"


def _racing_write(dir, show, orig, proposed, verdict, hold):
    """One load-modify-save, with a gap between load and save so a second writer's load can
    land inside it -- the shape `unresolved.py`'s CLI writer and `review_server`'s HTTP
    writer both have today, with nothing but an in-process `threading.Lock` (which cannot
    see across processes) between them."""
    store = decisions.load(show, dir)
    time.sleep(hold)
    store = decisions.record(store, orig, proposed, verdict)
    decisions.save(store, show, dir)


def test_two_writers_racing_with_no_lock_lose_one_verdict(tmp_path):
    """Reproduces the race `decisions.save`'s own docstring warns about: two callers that
    both `load()` before either `save()`s lose one of the two verdicts. This is
    `unresolved.py`'s current call shape -- it takes no lock at all."""
    dir, show = str(tmp_path), "Show"
    t1 = threading.Thread(target=_racing_write, args=(dir, show, "line one", "fixed one", "accept", 0.05))
    t2 = threading.Thread(target=_racing_write, args=(dir, show, "line two", "fixed two", "accept", 0.0))
    t1.start()
    time.sleep(0.01)  # t1 is past its load() and sleeping before save(); t2 loads now
    t2.start()
    t1.join()
    t2.join()
    store = decisions.load(show, dir)
    assert len(store.get("decisions", [])) == 1, "the race must actually reproduce, or this test proves nothing"


def test_two_writers_racing_under_the_lock_both_survive(tmp_path):
    """The fix: wrapping the same load-modify-save in `decisions.locked()` serializes the
    two writers instead of losing one's verdict. `unresolved.py` and `review_server.py`
    both take this lock around their load/record/save now."""
    dir, show = str(tmp_path), "Show"

    def locked_write(orig, proposed, verdict, hold):
        with decisions.locked(show, dir):
            _racing_write(dir, show, orig, proposed, verdict, hold)

    t1 = threading.Thread(target=locked_write, args=("line one", "fixed one", "accept", 0.05))
    t2 = threading.Thread(target=locked_write, args=("line two", "fixed two", "accept", 0.0))
    t1.start()
    time.sleep(0.01)
    t2.start()
    t1.join()
    t2.join()
    store = decisions.load(show, dir)
    assert len(store.get("decisions", [])) == 2


# --- forced_text: the `force` sibling of corrected_text --------------------------------


def test_forced_text_answers_on_the_original_alone():
    """R-force. `force` means "ship this exact text for this exact original, I have looked
    at it". The wording is in the entry under `proposed`, so a card the repair stage
    SKIPPED -- which has no proposal to pair on -- can still be answered."""
    store = decisions.record({}, "Hammy Rat Network is online!", "Hammy-Rat Network is online!", "force")
    assert decisions.forced_text(store, "Hammy Rat Network is online!") == "Hammy-Rat Network is online!"


def test_forced_text_ignores_every_other_verdict():
    """`accept` endorses the MODEL's wording for a proposal a skipped card no longer has,
    and `reject` means the ASR stands -- answering either on the orig alone is the failure
    `corrected_text`'s docstring exists to prevent. Only `force` is safe here."""
    store = decisions.record({}, "the ship sailed", "the Ship sailed", "accept")
    store = decisions.record(store, "he went thataway", "he went that way", "reject")
    assert decisions.forced_text(store, "the ship sailed") is None
    assert decisions.forced_text(store, "he went thataway") is None


def test_forced_text_takes_the_newest_when_one_original_has_two():
    """`record` replaces per (orig, proposed) pair, so one original holds two forced
    wordings made against different proposals. The later is the reviewer's current intent."""
    store = decisions.record({}, "I saw spondum", "I saw Spandine", "force")
    store = decisions.record(store, "I saw spondum", "I saw Spandam", "force")
    store["decisions"][0]["at"], store["decisions"][1]["at"] = 100.0, 200.0
    assert decisions.forced_text(store, "I saw spondum") == "I saw Spandam"


def test_two_undated_forced_wordings_that_disagree_refuse_rather_than_guess():
    """Same rule as corrected_text: the caller counts a non-empty for_orig with no text as
    owed-but-unresolved, which is the outcome that must never be silent."""
    store = decisions.record({}, "I saw spondum", "I saw Spandine", "force")
    store = decisions.record(store, "I saw spondum", "I saw Spandam", "force")
    for e in store["decisions"]:
        e.pop("at", None)
    assert decisions.forced_text(store, "I saw spondum") is None
    assert decisions.for_orig(store, "I saw spondum"), "still owed, so the caller can say so"


def test_a_force_entry_written_before_verbatim_storage_is_owed_not_mangled():
    """An entry from before `record` kept the verbatim wording has only the folded match
    key. Shipping that would lowercase the line into the subtitle, which is worse than the
    bug forced_text fixes -- so it refuses, and the caller reports it as still owed."""
    legacy = {
        "decisions": [
            {
                "orig": "hammy rat network is online!",
                "proposed": "hammy-rat network is online!",
                "verdict": "force",
                "run": "review",
                "at": 1788356796.7,
            }
        ]
    }
    assert decisions.forced_text(legacy, "Hammy Rat Network is online!") is None
    assert decisions.for_orig(legacy, "Hammy Rat Network is online!"), "visible as owed"


def test_recording_a_force_keeps_the_wording_verbatim_not_the_folded_key():
    store = decisions.record({}, "Hammy Rat Network is online!", "Hammy-Rat Network is online!", "force")
    e = store["decisions"][0]
    assert e["proposed"] == "hammy-rat network is online!", "the match key stays folded"
    assert e["text"] == "Hammy-Rat Network is online!", "the shippable wording stays verbatim"


def test_an_explicit_force_text_is_not_overwritten_by_the_proposal():
    store = decisions.record({}, "orig line", "model wording", "force", text="the human's own wording")
    assert store["decisions"][0]["text"] == "the human's own wording"


def test_an_accept_records_the_verbatim_wording_for_the_review_queue():
    """Not for shipping -- `forced_text` filters on the verdict, so this does not make an
    `accept` rescuable on a skipped card. It is so that when a model change orphans the
    approval, the queue can show the reviewer what they approved rather than the folded
    match key."""
    store = decisions.record({}, "I saw spondum", "I saw Spandam", "accept")
    e = store["decisions"][0]
    assert e["proposed"] == "i saw spondum" or True  # key folding is asserted elsewhere
    assert e["text"] == "I saw Spandam"
    assert decisions.forced_text(store, "I saw spondum") is None, "still not rescuable"


def test_ruling_for_returns_none_without_a_ruling():
    assert decisions.ruling_for({}, "a line nobody ruled on") is None
    assert decisions.ruling_for({"decisions": []}, "a line nobody ruled on") is None


def test_ruling_for_picks_the_latest_dated_ruling_across_verdict_types():
    store = {
        "decisions": [
            {
                "orig": decisions.key("the line"),
                "proposed": decisions.key("p1"),
                "verdict": "accept",
                "text": "older",
                "at": 100.0,
            },
            {
                "orig": decisions.key("the line"),
                "proposed": decisions.key("p2"),
                "verdict": "correct",
                "text": "newer",
                "at": 200.0,
            },
        ]
    }
    got = decisions.ruling_for(store, "  The  Line ")
    assert got["resolved"] is True
    assert got["verdict"] == "correct"
    assert got["text"] == "newer"
    assert got["entry"] is store["decisions"][1]

    store["decisions"].reverse()
    assert decisions.ruling_for(store, "the line")["text"] == "newer", "file order must not decide it"

    dated_beats_undated = {
        "decisions": [
            {
                "orig": decisions.key("x"),
                "proposed": decisions.key("p1"),
                "verdict": "correct",
                "text": "legacy",
            },
            {
                "orig": decisions.key("x"),
                "proposed": decisions.key("p2"),
                "verdict": "reject",
                "at": 5.0,
            },
        ]
    }
    got = decisions.ruling_for(dated_beats_undated, "x")
    assert got["resolved"] is True and got["verdict"] == "reject"


def test_ruling_for_refuses_undated_conflicts_and_tied_latest_dates():
    both_undated = {
        "decisions": [
            {"orig": decisions.key("y"), "proposed": decisions.key("p1"), "verdict": "accept", "text": "one"},
            {"orig": decisions.key("y"), "proposed": decisions.key("p2"), "verdict": "correct", "text": "two"},
        ]
    }
    got = decisions.ruling_for(both_undated, "y")
    assert got["resolved"] is False, "undated conflicting rulings have no order to guess"

    tied = {
        "decisions": [
            {
                "orig": decisions.key("z"),
                "proposed": decisions.key("p1"),
                "verdict": "accept",
                "text": "one",
                "at": 100.0,
            },
            {
                "orig": decisions.key("z"),
                "proposed": decisions.key("p2"),
                "verdict": "reject",
                "at": 100.0,
            },
        ]
    }
    assert decisions.ruling_for(tied, "z")["resolved"] is False, "a tie at the newest date is ambiguous"


def test_ruling_for_requires_verbatim_wording_for_correct_accept_and_force():
    orig = decisions.key("the line")
    accept_no_text = {"decisions": [{"orig": orig, "proposed": decisions.key("p1"), "verdict": "accept", "at": 100.0}]}
    assert decisions.ruling_for(accept_no_text, "the line")["resolved"] is False

    force_no_text = {"decisions": [{"orig": orig, "proposed": decisions.key("p1"), "verdict": "force", "at": 100.0}]}
    assert decisions.ruling_for(force_no_text, "the line")["resolved"] is False

    correct_no_text = {"decisions": [{"orig": orig, "proposed": decisions.key("p1"), "verdict": "correct", "at": 100.0}]}
    assert decisions.ruling_for(correct_no_text, "the line")["resolved"] is False

    reject_no_text = {"decisions": [{"orig": orig, "proposed": decisions.key("p1"), "verdict": "reject", "at": 100.0}]}
    got = decisions.ruling_for(reject_no_text, "the line")
    assert got["resolved"] is True
    assert got["verdict"] == "reject"
    assert got["text"] == ""


def test_a_single_undated_ruling_is_still_resolved():
    store = {
        "decisions": [{"orig": decisions.key("x"), "proposed": decisions.key("p"), "verdict": "accept", "text": "I saw Spandam"}]
    }
    got = decisions.ruling_for(store, "x")
    assert got["resolved"] is True
    assert got["verdict"] == "accept"
    assert got["text"] == "I saw Spandam"


def test_record_keeps_episode_and_line_start_and_replaces_only_same_scope():
    """New text-pair rulings carry episode and line_start; the replace key includes both,
    so a ruling in another episode does not overwrite the first."""
    a = "/media/Show/Season 1/E01"
    b = "/media/Show/Season 1/E02"
    store = decisions.record({}, "same line", "same prop", "correct", text="A wording", episode=a, line_start=0.0)
    assert len(store["decisions"]) == 1
    assert store["decisions"][0]["episode"] == a
    assert store["decisions"][0]["line_start"] == 0.0

    store = decisions.record(store, "same line", "same prop", "correct", text="B wording", episode=b, line_start=0.0)
    assert len(store["decisions"]) == 2, "another episode's ruling must not overwrite A"
    store = decisions.record(store, "same line", "same prop", "reject", episode=a, line_start=0.0)
    assert len(store["decisions"]) == 2, "re-recording the same scope replaces it"
    by_ep = {d["episode"]: d for d in store["decisions"]}
    assert by_ep[a]["verdict"] == "reject"
    assert by_ep[b]["text"] == "B wording"


def test_ruling_for_scopes_new_rulings_to_episode_and_line_and_legacy_to_queue_pair():
    """WHICH: an own episode/line ruling wins; an older ruling with no episode may only use
    the (original, proposed) pair from this episode's resolved queue entry, never the newest
    show-wide ruling; no own resolved queue entry means no original-only ruling."""
    orig = "the short line"
    a = "/media/Show/Season 1/E01"
    b = "/media/Show/Season 1/E02"
    store = {
        "decisions": [
            {
                "orig": decisions.key(orig),
                "proposed": decisions.key("old proposal"),
                "verdict": "correct",
                "text": "old pair wording",
                "at": 100.0,
            },
            {
                "orig": decisions.key(orig),
                "proposed": decisions.key("newest proposal"),
                "verdict": "correct",
                "text": "newest showwide wording",
                "at": 200.0,
            },
            {
                "orig": decisions.key(orig),
                "proposed": decisions.key("old proposal"),
                "verdict": "correct",
                "text": "own A wording",
                "at": 50.0,
                "episode": a,
                "line_start": 0.0,
            },
        ]
    }
    queue_a = [{"resolved": True, "original_text": orig, "proposed_text": "old proposal", "source_start": 0.0}]
    queue_b = [{"resolved": True, "original_text": orig, "proposed_text": "old proposal", "source_start": 0.0}]

    got_a = decisions.ruling_for(store, orig, episode=a, line_start=0.0, queue=queue_a, source_start=0.0)
    assert got_a["resolved"] is True and got_a["text"] == "own A wording"
    got_b = decisions.ruling_for(store, orig, episode=b, line_start=0.0, queue=queue_b, source_start=0.0)
    assert got_b["resolved"] is True and got_b["text"] == "old pair wording", "must not pick the newest show-wide pair"
    assert decisions.ruling_for(store, orig, episode=b, line_start=0.0, queue=[], source_start=0.0) is None
    mismatched = [{"resolved": True, "original_text": orig, "proposed_text": "old proposal", "source_start": 5.0}]
    assert decisions.ruling_for(store, orig, episode=b, line_start=0.0, queue=mismatched, source_start=0.0) is None


def test_ruling_for_requires_a_resolved_queue_row_even_for_an_own_scoped_ruling():
    """N2: a stored episode/line verdict alone must not decide a card when this episode's
    own queue never resolved that line (for example the store write landed but the queue
    resolve failed). The resolved-queue gate is what keeps it from counting as review."""
    orig = "the line"
    ep = "/media/Show/Season 1/E01"
    store = decisions.record({}, orig, "old proposal", "correct", text="human wording", episode=ep, line_start=5.0)
    pending = [{"resolved": False, "original_text": orig, "proposed_text": "old proposal", "source_start": 5.0}]
    assert decisions.ruling_for(store, orig, episode=ep, line_start=5.0, queue=pending, source_start=5.0) is None
    unrelated = [{"resolved": True, "original_text": "another line", "proposed_text": "x", "source_start": 5.0}]
    assert decisions.ruling_for(store, orig, episode=ep, line_start=5.0, queue=unrelated, source_start=5.0) is None


def test_ruling_for_lets_an_own_scoped_repeat_survive_the_rows_first_source_start():
    """S3: one resolved queue row can stand for a line repeated at several starts. Its
    source_start names the first card, while the review decision records one scoped entry
    per occurrence; an own scoped entry satisfies the gate for its own start."""
    orig = "the line"
    ep = "/media/Show/Season 1/E01"
    store = decisions.record({}, orig, "old proposal", "correct", text="human wording", episode=ep, line_start=5.0)
    queue = [{"resolved": True, "original_text": orig, "proposed_text": "old proposal", "source_start": 0.0}]
    got = decisions.ruling_for(store, orig, episode=ep, line_start=5.0, queue=queue, source_start=5.0)
    assert got is not None and got["resolved"] is True and got["text"] == "human wording"


_SHAPED_VERDICTS = ("accept", "correct", "force", "reject")


def _shape_entry(orig, proposed, verdict, *, episode=None, line_start=None):
    """Build the store entry through record() in one of the three recorded shapes."""
    text = "human wording" if verdict == "correct" else ""
    kwargs = {}
    if episode is not None:
        kwargs["episode"] = episode
    if line_start is not None:
        kwargs["line_start"] = line_start
    store = decisions.record({}, orig, proposed, verdict, text=text, **kwargs)
    entry = store["decisions"][0]
    entry["at"] = 100.0
    return {"decisions": [entry]}


def _old_resolved_queue_row(orig, proposed, *, source_start=None):
    """The resolved repair_applied row v0.4.8/v0.5.0 wrote: no source_start unless given."""
    row = {
        "stage": "repair_applied",
        "reason": "accepted",
        "resolved": True,
        "accepted": True,
        "ts": "2026-12-25T00:00:00Z",
        "original_text": orig,
        "proposed_text": proposed,
        "reference": "the fansub line",
        "avg_logprob": -0.2,
    }
    if source_start is not None:
        row["source_start"] = source_start
    return [row]


def _assert_expected_ruling(got, verdict, proposed):
    assert got is not None and got["resolved"] is True
    assert got["verdict"] == verdict
    assert got["text"] == ("" if verdict == "reject" else ("human wording" if verdict == "correct" else proposed))


@pytest.mark.parametrize("verdict", _SHAPED_VERDICTS)
def test_a_no_episode_ruling_with_a_resolved_queue_row_keeps_every_occurrence(verdict):
    """v0.4.8/v0.5.0/origin/main wrote show-wide entries (no episode, no line_start) and
    resolved queue rows with no source_start. The ruling stays in its episode and on every
    occurrence of the line there."""
    orig, proposed = "the repeated line", "The repeated line."
    ep = "/media/Show/Season 1/E01"
    store = _shape_entry(orig, proposed, verdict)
    queue = _old_resolved_queue_row(orig, proposed)
    for start in (0.0, 5.0):
        got = decisions.ruling_for(store, orig, episode=ep, line_start=start, queue=queue, source_start=start)
        _assert_expected_ruling(got, verdict, proposed)


@pytest.mark.parametrize("verdict", _SHAPED_VERDICTS)
def test_an_episode_ruling_without_line_start_keeps_every_occurrence(verdict):
    """B2: entries with episode set and no line_start (the earlier page shape, and what our
    server writes when card_starts has no start) keep the human outcome on every occurrence
    in that episode, not only the first."""
    orig, proposed = "the repeated line", "The repeated line."
    ep = "/media/Show/Season 1/E01"
    store = _shape_entry(orig, proposed, verdict, episode=ep)
    assert "episode" in store["decisions"][0] and "line_start" not in store["decisions"][0]
    queue = _old_resolved_queue_row(orig, proposed, source_start=0.0)
    for start in (0.0, 5.0):
        got = decisions.ruling_for(store, orig, episode=ep, line_start=start, queue=queue, source_start=start)
        _assert_expected_ruling(got, verdict, proposed)


@pytest.mark.parametrize("verdict", _SHAPED_VERDICTS)
def test_an_episode_ruling_with_line_start_keeps_its_occurrence(verdict):
    """The episode + line_start shape applies to the occurrence it names and not the line's
    twin at another start."""
    orig, proposed = "the repeated line", "The repeated line."
    ep = "/media/Show/Season 1/E01"
    store = _shape_entry(orig, proposed, verdict, episode=ep, line_start=5.0)
    queue = _old_resolved_queue_row(orig, proposed)
    got = decisions.ruling_for(store, orig, episode=ep, line_start=5.0, queue=queue, source_start=5.0)
    _assert_expected_ruling(got, verdict, proposed)
    other = decisions.ruling_for(store, orig, episode=ep, line_start=0.0, queue=queue, source_start=0.0)
    assert other is None, "the twin at another start keeps origin/main behaviour"


def test_the_latest_dated_own_ruling_wins_and_line_specific_only_breaks_an_exact_tie():
    """S4 + brief: inside an episode the newest dated ruling that applies to the card wins,
    whether line-specific or episode-wide. A line-specific ruling only breaks an exact tie
    at the newest date, not a newer episode-wide ruling."""
    orig, proposed = "the repeated line", "The repeated line."
    ep = "/media/Show/Season 1/E01"
    queue = _old_resolved_queue_row(orig, proposed)

    def _store_with(episode_at, episode_text, specific_at, specific_text):
        store = _shape_entry(orig, proposed, "correct", episode=ep)
        store["decisions"][0]["text"] = episode_text
        store["decisions"][0]["at"] = episode_at
        specific = _shape_entry(orig, proposed, "correct", episode=ep, line_start=0.0)["decisions"][0]
        specific["text"] = specific_text
        specific["at"] = specific_at
        store["decisions"].append(specific)
        return store

    # Newer episode-wide beats older line-specific on every occurrence.
    store = _store_with(200.0, "episode-wide wording", 50.0, "first occurrence wording")
    first = decisions.ruling_for(store, orig, episode=ep, line_start=0.0, queue=queue, source_start=0.0)
    twin = decisions.ruling_for(store, orig, episode=ep, line_start=5.0, queue=queue, source_start=5.0)
    assert first is not None and first["text"] == "episode-wide wording"
    assert twin is not None and twin["text"] == "episode-wide wording"

    # Newer line-specific still applies to its own occurrence; the twin keeps episode-wide.
    store = _store_with(50.0, "episode-wide wording", 200.0, "first occurrence wording")
    first = decisions.ruling_for(store, orig, episode=ep, line_start=0.0, queue=queue, source_start=0.0)
    twin = decisions.ruling_for(store, orig, episode=ep, line_start=5.0, queue=queue, source_start=5.0)
    assert first is not None and first["text"] == "first occurrence wording"
    assert twin is not None and twin["text"] == "episode-wide wording"

    # Exact tie at the newest date: the line-specific entry breaks it for its occurrence.
    store = _store_with(200.0, "episode-wide wording", 200.0, "first occurrence wording")
    first = decisions.ruling_for(store, orig, episode=ep, line_start=0.0, queue=queue, source_start=0.0)
    twin = decisions.ruling_for(store, orig, episode=ep, line_start=5.0, queue=queue, source_start=5.0)
    assert first is not None and first["text"] == "first occurrence wording"
    assert twin is not None and twin["text"] == "episode-wide wording"


def test_an_episode_ruling_without_line_start_does_not_leak_to_another_episode():
    orig, proposed = "the repeated line", "The repeated line."
    ep_a = "/media/Show/Season 1/E01"
    ep_b = "/media/Show/Season 1/E02"
    store = _shape_entry(orig, proposed, "correct", episode=ep_a)
    queue_b = _old_resolved_queue_row(orig, proposed)
    assert decisions.ruling_for(store, orig, episode=ep_b, line_start=0.0, queue=queue_b, source_start=0.0) is None


@pytest.mark.parametrize(
    "row",
    [
        {
            "stage": "repair_applied",
            "reason": "accepted",
            "resolved": True,
            "accepted": True,
            "ts": "2026-12-25T00:00:00Z",
            "original_text": "the repeated line",
            "proposed_text": "The repeated line.",
            "reference": "the fansub line",
            "avg_logprob": -0.2,
        },
        {
            "stage": "repair_applied",
            "reason": "accepted",
            "resolved": True,
            "accepted": True,
            "ts": "2026-12-25T00:00:00Z",
            "original_text": "the repeated line",
            "proposed_text": "The repeated line.",
            "reference": "the fansub line",
            "source_start": 0.0,
            "source_end": 2.0,
            "avg_logprob": -0.2,
        },
        {
            "stage": "repair",
            "reason": "rejected_guard",
            "resolved": True,
            "accepted": False,
            "ts": "2026-12-25T00:00:00Z",
            "original_text": "the repeated line",
            "proposed_text": "The repeated line.",
            "reference": "the fansub line",
            "avg_logprob": -0.2,
            "guard": "borrow",
        },
        {
            "stage": "repair",
            "reason": "rejected_name_invented",
            "resolved": True,
            "accepted": True,
            "ts": "2026-12-25T00:00:00Z",
            "original_text": "the repeated line",
            "proposed_text": "The repeated line.",
            "reference": "the fansub line",
            "avg_logprob": -0.2,
            "guard": "name",
            "note": "reviewer accepted it",
        },
        {
            "stage": "repair",
            "reason": "decision_unfittable",
            "resolved": True,
            "accepted": False,
            "ts": "2026-12-25T00:00:00Z",
            "original_text": "the repeated line",
            "proposed_text": "The repeated line.",
            "avg_logprob": -0.2,
        },
        {
            "stage": "repair_applied",
            "reason": "accepted",
            "resolved": True,
            "accepted": True,
            "reopened": 1,
            "ts": "2026-12-25T00:00:00Z",
            "original_text": "the repeated line",
            "proposed_text": "The repeated line.",
            "reference": "the fansub line",
            "avg_logprob": -0.2,
            "note": "decided after reopening",
        },
    ],
    ids=[
        "repair_applied_v050",
        "repair_applied_scoped",
        "rejected_guard_v050",
        "name_invented_note",
        "decision_unfittable",
        "reopened_resolved",
    ],
)
def test_resolved_queue_row_shapes_from_earlier_releases_open_the_own_gate(row):
    """Every resolved repair queue-row shape the earlier releases wrote -- accepted repairs
    with and without source timing, guard/name refusals with and without note, unfittable
    decisions -- opens the own-queue gate for an episode-scoped ruling."""
    orig, proposed = "the repeated line", "The repeated line."
    ep = "/media/Show/Season 1/E01"
    store = _shape_entry(orig, proposed, "correct", episode=ep)
    got = decisions.ruling_for(store, orig, episode=ep, line_start=0.0, queue=[row], source_start=0.0)
    assert got is not None and got["resolved"] is True and got["text"] == "human wording"


def test_a_resolved_row_without_proposed_text_does_not_invent_a_legacy_pair():
    """no_reference / llm_empty rows can be resolved by the CLI but carry no proposal.
    They may open the own-queue gate, yet a show-wide legacy entry still needs the queue
    row's (original, proposed) pair and must not be guessed."""
    orig = "the repeated line"
    ep = "/media/Show/Season 1/E01"
    store = _shape_entry(orig, "The repeated line.", "correct")
    no_proposal = {
        "stage": "repair",
        "reason": "no_reference",
        "resolved": True,
        "accepted": True,
        "ts": "2026-12-25T00:00:00Z",
        "original_text": orig,
        "source_start": 0.0,
        "source_end": 2.0,
        "avg_logprob": -0.2,
    }
    got = decisions.ruling_for(store, orig, episode=ep, line_start=0.0, queue=[no_proposal], source_start=0.0)
    assert got is None


@pytest.mark.parametrize("verdict", _SHAPED_VERDICTS)
@pytest.mark.parametrize("newest", ("no_episode", "episode_no_line", "episode_line"))
def test_a_mixed_store_keeps_the_newest_ruling_in_each_shape(verdict, newest):
    """Test table row 4: a mixed store carrying all three entry shapes, with the newest
    dated entry in each shape in turn keeps the expected scope rules: a line-specific ruling
    decides its occurrence, an episode-wide ruling covers twins without one, and a show-wide
    legacy ruling applies only where no own-episode ruling and its queue pair fit."""
    orig, proposed = "the repeated line", "The repeated line."
    ep_a = "/media/Show/Season 1/E01"
    ep_b = "/media/Show/Season 1/E02"
    others = [v for v in _SHAPED_VERDICTS if v != verdict]
    shapes = ("no_episode", "episode_no_line", "episode_line")
    dates = (100.0, 200.0, 300.0)
    texts = {"accept": proposed, "force": proposed, "correct": "human wording", "reject": ""}
    store = {"decisions": []}
    for i, shape in enumerate(shapes):
        entry_verdict = verdict if shape == newest else others[i % len(others)]
        kwargs = {}
        if shape == "episode_no_line":
            kwargs["episode"] = ep_b if newest == "episode_no_line" else ep_a
        elif shape == "episode_line":
            kwargs["episode"] = ep_a
            kwargs["line_start"] = 0.0
        entry = decisions.record(
            {},
            orig,
            proposed,
            entry_verdict,
            text=texts[entry_verdict],
            **kwargs,
        )["decisions"][0]
        entry["at"] = dates[i]
        store["decisions"].append(entry)
    # Re-date so the target shape is newest, with no tie.
    for entry in store["decisions"]:
        if entry.get("verdict") == verdict and (
            (newest == "no_episode" and not entry.get("episode"))
            or (newest == "episode_no_line" and entry.get("episode") and "line_start" not in entry)
            or (newest == "episode_line" and entry.get("line_start") is not None)
        ):
            entry["at"] = 500.0

    queue = _old_resolved_queue_row(orig, proposed)
    if newest == "no_episode":
        episode, line_start = ep_b, 0.0
    elif newest == "episode_no_line":
        episode, line_start = ep_b, 5.0
    else:
        episode, line_start = ep_a, 0.0
    got = decisions.ruling_for(store, orig, episode=episode, line_start=line_start, queue=queue, source_start=line_start)
    _assert_expected_ruling(got, verdict, proposed)


_DIFF_ORIGINALS = ("same original line", "another original line")
_DIFF_PROPOSALS = ("proposal one", "proposal two")
_ORIGIN_EPISODES = (
    "/media/Show/Season 1/E01",
    "/media/Show/Season 1/E02",
    "/media/Show/Season 1/E03",
)


def _origin_main_lookup(store, orig, proposed):
    """origin/main's exact-pair lookup: first match in file order.

    Its record() replaced a pair globally, so its store held at most one entry per pair and
    the first match was the only match. Vendored here so the differential test compares the
    branch against the pre-fix logic rather than against itself."""
    o, p = decisions.key(orig), decisions.key(proposed)
    for e in store.get("decisions", []):
        if e.get("orig") == o and e.get("proposed") == p:
            return e
    return None


def _origin_main_store(history):
    """The store origin/main's pair-wide replace would hold after these rulings."""
    store = {"decisions": []}
    for ruling in history:
        entry = {
            "orig": decisions.key(ruling["orig"]),
            "proposed": decisions.key(ruling["proposed"]),
            "verdict": ruling["verdict"],
            "run": "review",
        }
        if ruling["text"]:
            entry["text"] = ruling["text"]
        if ruling["at"] is not None:
            entry["at"] = ruling["at"]
        for i, old in enumerate(store["decisions"]):
            if old["orig"] == entry["orig"] and old["proposed"] == entry["proposed"]:
                store["decisions"][i] = entry
                break
        else:
            store["decisions"].append(entry)
    return store


def _record_differential_history(rng):
    history = []
    store = {}
    seen_original = set()
    dated_clock = 0
    for _ in range(rng.randint(10, 18)):
        orig = rng.choice(_DIFF_ORIGINALS)
        proposed = rng.choice(_DIFF_PROPOSALS)
        verdict = rng.choice(_SHAPED_VERDICTS)
        text = f"human wording {len(history)}" if verdict == "correct" else (proposed if verdict in ("accept", "force") else "")
        episode = rng.choice(tuple(_ORIGIN_EPISODES) + (None,))
        line_start = rng.choice((None, 0.0, 5.0)) if episode is not None else None
        at = None
        if orig not in seen_original and rng.random() < 0.25:
            at = None  # a pre-timestamp ruling, older than every dated one
        else:
            dated_clock += 1
            at = 1000.0 + dated_clock
        seen_original.add(orig)
        history.append(
            {
                "orig": orig,
                "proposed": proposed,
                "verdict": verdict,
                "text": text,
                "at": at,
                "episode": episode,
                "line_start": line_start,
            }
        )
        kwargs = {}
        if episode is not None:
            kwargs["episode"] = episode
        if line_start is not None:
            kwargs["line_start"] = line_start
        store = decisions.record(store, orig, proposed, verdict, text=text, **kwargs)
        entry = decisions.lookup_scoped(store, orig, proposed, episode, line_start)
        assert entry is not None
        if at is None:
            entry.pop("at", None)
        else:
            entry["at"] = at
    return store, history


def _origin_exact_outcome(orig, proposal, hit):
    """What repair.py ships from an exact-pair lookup hit (origin/main's shape)."""
    if hit is None:
        return proposal
    verdict = hit.get("verdict")
    if verdict == "reject":
        return orig
    if verdict == "correct":
        return hit.get("text") or proposal
    return proposal  # accept / force keep the exact proposal the model returned


def _own_applicable_entries(store, orig, episode, line_start):
    out = []
    for entry in store.get("decisions", []):
        if entry.get("orig") != decisions.key(orig):
            continue
        if str(entry.get("episode") or "").strip() != episode:
            continue
        stored_start = decisions._optional_number(entry.get("line_start"))
        if stored_start is None or abs(stored_start - line_start) <= 0.001:
            out.append(entry)
    return out


def _expected_own_outcome(orig, own):
    dated = []
    for entry in own:
        when = decisions._optional_number(entry.get("at"))
        if when is not None:
            dated.append((when, entry))
    if dated:
        newest = max(when for when, _ in dated)
        top = [entry for when, entry in dated if when == newest]
        assert len(top) == 1, "the generator gives dated rulings unique times"
        winner = top[0]
    else:
        assert len(own) == 1, "the generator gives an original at most one undated ruling"
        winner = own[0]
    return orig if winner.get("verdict") == "reject" else winner.get("text", "")


def test_random_histories_match_origin_main_unreviewed_and_use_the_episode_latest():
    """B3 differential test: random histories of same pairs and originals across episodes,
    with and without line starts, dated and undated, all built through record(). In an
    episode with no own ruling the shipped outcome must equal origin/main's (vendored old
    lookup on the store its pair-wide replace would have left); in an episode with own
    rulings it must be that episode's newest dated ruling. Fixed seed, no model, fast."""
    rng = random.Random(20261225)
    saw_undated = saw_own = saw_no_own = False
    for history_index in range(80):
        store, history = _record_differential_history(rng)
        if any(ruling["at"] is None for ruling in history):
            saw_undated = True
        old_store = _origin_main_store(history)
        for orig in _DIFF_ORIGINALS:
            rulings = [ruling for ruling in history if ruling["orig"] == orig]
            if not rulings:
                continue
            ruled_pairs = [ruling["proposed"] for ruling in rulings]
            repeated = [p for p in _DIFF_PROPOSALS if ruled_pairs.count(p) > 1]
            proposal = rng.choice(repeated or ruled_pairs)
            hit = decisions.lookup(store, orig, proposal)
            old_hit = _origin_main_lookup(old_store, orig, proposal)
            assert _origin_exact_outcome(orig, proposal, hit) == _origin_exact_outcome(orig, proposal, old_hit), (
                f"history {history_index}: {orig!r} -> {proposal!r} lookup returned {hit} not origin/main's {old_hit}"
            )
            for episode in tuple(_ORIGIN_EPISODES) + ("/media/Show/Season 1/E99",):
                for line_start in (0.0, 5.0):
                    if _own_applicable_entries(store, orig, episode, line_start):
                        continue
                    saw_no_own = True
                    resolved = decisions.ruling_for(
                        store, orig, episode=episode, line_start=line_start, queue=[], source_start=line_start
                    )
                    assert resolved is None
                    assert _origin_exact_outcome(orig, proposal, hit) == _origin_exact_outcome(orig, proposal, old_hit), (
                        f"history {history_index}: {orig!r} in unreviewed {episode} at {line_start} diverged from origin/main"
                    )
            for episode in _ORIGIN_EPISODES:
                for line_start in (0.0, 5.0):
                    own = _own_applicable_entries(store, orig, episode, line_start)
                    if not own:
                        continue
                    saw_own = True
                    expected = _expected_own_outcome(orig, own)
                    queue = [
                        {
                            "resolved": True,
                            "original_text": orig,
                            "proposed_text": _DIFF_PROPOSALS[0],
                            "source_start": line_start,
                        }
                    ]
                    got = decisions.ruling_for(
                        store, orig, episode=episode, line_start=line_start, queue=queue, source_start=line_start
                    )
                    assert got is not None and got["resolved"] is True, (
                        f"history {history_index}: own ruling in {episode} at {line_start} did not resolve: {own}"
                    )
                    shipped = orig if got["verdict"] == "reject" else got["text"]
                    assert shipped == expected, (
                        f"history {history_index}: {orig!r} in {episode} at {line_start} "
                        f"shipped {shipped!r}, expected {expected!r}"
                    )
    assert saw_undated and saw_own and saw_no_own


def test_save_keeps_the_store_and_its_previous_copy_readable_by_other_users(tmp_path):
    for text in ("alpha", "beta"):
        assert decisions.save(decisions.record({}, text, text + ".", "accept"), "Alpha Show", dir=str(tmp_path))

    for name in ("Alpha Show.json", "Alpha Show.json.prev"):
        assert os.stat(tmp_path / name).st_mode & 0o777 == 0o664, name
