"""Unit tests for mine_glossary.py's mine_text() (T19): the pure counting/tracking pass
over a block of subtitle plaintext that main() runs per-episode, before its own
COMMON-word + MIN_COUNT + already-known filtering of the accumulated results.

DIVERGENCE from specs/v1-polish/tasks.md T19 / spec.md Phase 4 ("word in the COMMON
deny-set -> ignored"): mine_text() itself does NOT consult COMMON at all -- it counts
and tracks every capitalized candidate word unconditionally. The COMMON exclusion is
applied downstream in main(): `t.lower() not in COMMON` (mine_glossary.py). The case
below documents mine_text()'s real (unfiltered) behavior for a COMMON word instead of
asserting the false claim that mine_text() ignores it.
"""

import json
import subprocess
import sys
import types

import pysubs2
import pytest

import common
import mine_glossary


def test_mine_text():
    # 1. capitalized word mid-sentence -> counted + tracked in midsentence
    counter, poss, mid = {}, {}, set()
    mine_glossary.mine_text("I saw Luffy today.", counter, poss, mid)
    assert counter == {"Luffy": 1}
    assert poss == {}
    assert mid == {"Luffy"}

    # 2. capitalized word at sentence start -> counted, NOT tracked in midsentence
    counter, poss, mid = {}, {}, set()
    mine_glossary.mine_text("Zoro drew his blade.", counter, poss, mid)
    assert counter == {"Zoro": 1}
    assert mid == set()

    # 3. lowercase word -> ignored entirely (not counted, not tracked)
    counter, poss, mid = {}, {}, set()
    mine_glossary.mine_text("he saw luffy today", counter, poss, mid)
    assert counter == {}
    assert mid == set()

    # 4. word in the COMMON deny-set -> mine_text() does NOT filter it (see divergence
    #    note above); it's counted/tracked like any other capitalized candidate. The
    #    downstream `t.lower() not in COMMON` exclusion in main() is what actually drops it.
    assert "doctor" in mine_glossary.COMMON
    counter, poss, mid = {}, {}, set()
    mine_glossary.mine_text("I saw the Doctor again.", counter, poss, mid)
    assert counter == {"Doctor": 1}
    assert mid == {"Doctor"}

    # 5. word shorter than 3 chars -> ignored (the word-candidate regex itself requires
    #    >= 3 characters, before the capitalization check is even applied)
    counter, poss, mid = {}, {}, set()
    mine_glossary.mine_text("I saw Oz today", counter, poss, mid)
    assert counter == {}
    assert mid == set()


# --- V2 C8: COMMON loaded from data/common_proper_noun_deny.txt, inline fallback -------


def test_common_loads_from_data_file():
    """The real data/common_proper_noun_deny.txt (repo-relative, present in this
    checkout) reproduces the exact same set as the inline fallback."""
    loaded = mine_glossary._load_common("data/common_proper_noun_deny.txt")
    fallback = mine_glossary._load_common("data/does_not_exist.txt")
    assert loaded == fallback == set(mine_glossary._COMMON_FALLBACK)


def test_common_falls_back_when_data_file_missing():
    common = mine_glossary._load_common("data/nope_this_file_does_not_exist.txt")
    assert "doctor" in common and "luffy" not in common


def test_common_data_file_comments_and_blanks_are_skipped(tmp_path):
    f = tmp_path / "deny.txt"
    f.write_text("# a comment\n\nFoo\n  \nBAR\n")
    common = mine_glossary._load_common(str(f))
    assert common == {"foo", "bar"}


# --- context isolation: never mine our own previously-muxed dubtitle -----------
#
# mine_glossary has its OWN ffprobe subtitle selector (it does not go through
# common.eng_sub_streams), so the chokepoint fix in common.py does not reach it. Without
# the exclusion below, a regeneration would re-mine last version's spellings out of our
# own output and reinforce its mistakes into the glossary.


def _fake_subprocess(streams, monkeypatch):
    """Stub mine_glossary's subprocess: ffprobe answers with `streams`, ffmpeg writes a
    one-line .ass at the requested output path. Records every argv for assertions."""
    calls = []

    def run(cmd, **kw):
        calls.append(cmd)
        if cmd[0] == "ffprobe":
            return types.SimpleNamespace(stdout=json.dumps({"streams": streams}), returncode=0)
        sub = pysubs2.SSAFile()
        sub.events = [pysubs2.SSAEvent(start=0, end=1000, text="Luffy went to Alabasta.")]
        sub.save(cmd[-1])
        return types.SimpleNamespace(stdout="", returncode=0)

    monkeypatch.setattr(mine_glossary, "subprocess", types.SimpleNamespace(run=run, DEVNULL=-3))
    return calls


def _stream(index, title=None, lang="eng", codec="ass"):
    tags = {"language": lang}
    if title is not None:
        tags["title"] = title
    return {"index": index, "codec_name": codec, "tags": tags}


def test_eng_sub_text_ffprobe_query_requests_the_title_tag(monkeypatch):
    calls = _fake_subprocess([], monkeypatch)
    mine_glossary.eng_sub_text("fake.mkv")
    entries = calls[0][calls[0].index("-show_entries") + 1]
    assert "title" in entries.split(":")[-1]


def test_eng_sub_text_skips_our_own_dubtitles_track(monkeypatch):
    """Two English tracks: the human fansub and our old output. The fansub must win."""
    calls = _fake_subprocess([_stream(2, title=common.TRACK_NAME), _stream(3, title="English (Fansub)")], monkeypatch)
    assert "Luffy" in mine_glossary.eng_sub_text("fake.mkv")
    ffmpeg = [c for c in calls if c[0] == "ffmpeg"][0]
    assert ffmpeg[ffmpeg.index("-map") + 1] == "0:3"  # extracted the fansub, not ours


def test_eng_sub_text_mines_nothing_when_only_track_is_our_dubtitle(monkeypatch):
    """No fallback -- an episode whose only English sub is our old dubtitle contributes
    no glossary terms at all rather than re-mining itself."""
    calls = _fake_subprocess([_stream(2, title=common.TRACK_NAME)], monkeypatch)
    assert mine_glossary.eng_sub_text("fake.mkv") == ""
    assert not [c for c in calls if c[0] == "ffmpeg"]  # never even extracted it


def test_eng_sub_text_keeps_an_untitled_english_track(monkeypatch):
    _fake_subprocess([_stream(2)], monkeypatch)
    assert "Alabasta" in mine_glossary.eng_sub_text("fake.mkv")


# --- D5 (task 12): possessive folding, two admission lanes ---------------------
#
# `Brownbeard's` used to match nothing: the `^[A-Z][a-z]{3,}$` test ran against a core
# that still carried its `'s`, so the occurrence was counted as neither the possessive
# nor the base form and the evidence was discarded. Folding it back is only safe under a
# rule that lets possessive evidence REINFORCE a candidate but never ORIGINATE one --
# hence two counters and two admission lanes. No English-dictionary gate is added here:
# 13 of this show's 81 glossary names ARE dictionary words (Brook, Robin, Chopper,
# Crocodile, Buggy, Smoker, Shanks, Marco, Roger, ...), so a gate would make 16% of the
# cast permanently unmineable.


def test_fold_strips_an_ascii_possessive():
    assert mine_glossary._fold("Brownbeard's") == "Brownbeard"


def test_curly_apostrophe_possessive_folds_too():
    # chr(0x2019) is built, never typed: a literal curly apostrophe has been silently
    # normalised to ASCII in this repo's source before, disabling a guard while leaving
    # a test that still looked right.
    assert mine_glossary._fold("Brownbeard" + chr(0x2019) + "s") == "Brownbeard"


def test_fold_leaves_plain_and_internal_apostrophe_words_alone():
    assert mine_glossary._fold("Brownbeard") == "Brownbeard"
    assert mine_glossary._fold("Kin'emon") == "Kin'emon"
    assert mine_glossary._fold("D'Arby") == "D'Arby"
    assert mine_glossary._fold("Boss'") == "Boss'"  # bare trailing quote is not an 's fold


def test_internal_apostrophe_names_are_still_ignored_by_the_candidate_regex():
    """Unchanged from before D5: the capitalisation test rejects them, fold or no fold."""
    bare, poss, mid = {}, {}, set()
    mine_glossary.mine_text("I met Kin'emon and D'Arby, and also Kin'emon's brother.", bare, poss, mid)
    assert bare == {} and poss == {} and mid == set()


def test_mine_text_splits_bare_and_possessive_lanes():
    bare, poss, mid = {}, {}, set()
    mine_glossary.mine_text(
        "I saw Brownbeard once.\nI saw Brownbeard's crew.\nI saw Brownbeard" + chr(0x2019) + "s ship.", bare, poss, mid
    )
    assert bare == {"Brownbeard": 1}
    assert poss == {"Brownbeard": 2}
    assert mid == {"Brownbeard"}


def test_a_possessive_never_enters_the_midsentence_set():
    """The mid-sentence set is the capitalisation-ambiguity guard on the auto-append lane.
    Possessives stay out of it, so they cannot supply evidence the bare form lacks."""
    bare, poss, mid = {}, {}, set()
    mine_glossary.mine_text("I saw Vegapunk's lab.", bare, poss, mid)
    assert bare == {} and poss == {"Vegapunk": 1} and mid == set()


def test_possessives_may_not_push_a_weak_candidate_over_the_floor():
    text = "I told the Boss to wait.\nBoss's men arrived.\nBoss's ship moved."
    added, queue = mine_glossary.mine(text, min_count=3, common=set(), existing=set())
    assert "Boss" not in added
    assert queue["Boss"] == {"reason": "possessive_floor_crossing", "bare": 1, "possessive": 2}


def test_possessives_cannot_originate_through_the_midsentence_gate():
    """Bare count clears the floor but only sentence-initially. A mid-sentence POSSESSIVE
    must not supply the mid-sentence evidence the bare form never provided."""
    text = "Boss walked.\nBoss waited.\nBoss left.\nI saw Boss's ship."
    added, queue = mine_glossary.mine(text, min_count=3, common=set(), existing=set())
    assert added == [] and queue == {}


def test_possessives_reinforce_a_term_that_already_qualifies():
    # DIVERGENCE from the brief's fixture ("Brownbeard came." etc): every sentence there
    # puts the token FIRST, so mine_text never marks it mid-sentence and main()'s
    # long-standing `t in mid` gate drops it -- the test could not pass against a correct
    # implementation. Reworded so the token is genuinely mid-sentence; assertion unchanged.
    text = "I saw Brownbeard come.\nI saw Brownbeard leave.\nI saw Brownbeard sing.\nI saw Brownbeard's crew flee."
    added, queue = mine_glossary.mine(text, min_count=3, common=set(), existing=set())
    assert "Brownbeard" in added
    assert queue == {}  # reinforcement, not a second lane entry


def test_reinforcing_possessives_are_counted_but_do_not_change_the_verdict():
    bare, poss, mid = {}, {}, set()
    mine_glossary.mine_text(
        "I saw Vegapunk go.\nI saw Vegapunk again.\nI saw Vegapunk thrice.\nI saw Vegapunk's lab.\nI saw Vegapunk's crew.",
        bare,
        poss,
        mid,
    )
    assert bare == {"Vegapunk": 3} and poss == {"Vegapunk": 2}
    assert mine_glossary.admit(bare, poss, mid, 3, set(), set()) == (["Vegapunk"], {})


def test_a_dictionary_word_name_is_still_mineable():
    """Brook, Robin and Chopper are Straw Hats AND English words. No dictionary gate.
    (Fixture reworded from the brief for the same mid-sentence reason as above.)"""
    text = "I saw Brook play.\nI saw Brook laugh.\nI saw Brook sing."
    added, _ = mine_glossary.mine(text, min_count=3, common=set(), existing=set())
    assert "Brook" in added


def test_a_folded_contraction_is_still_caught_by_the_common_deny_list():
    bare, poss, mid = {}, {}, set()
    mine_glossary.mine_text("Oh, That's it. He's gone. It's over.", bare, poss, mid)
    assert bare == {} and poss == {"That": 1}  # He's/It's are too short to be candidates
    assert "that" in mine_glossary.COMMON  # ...and the fold target is denied downstream


def test_admit_skips_common_and_already_known_terms():
    bare, poss, mid = {"Doctor": 4, "Luffy": 4}, {}, {"Doctor", "Luffy"}
    assert mine_glossary.admit(bare, poss, mid, 3, {"doctor"}, {"luffy"}) == ([], {})


# --- main(): the crossing lane is persisted, never appended --------------------


def _run_main(tmp_path, text, monkeypatch, cfg=None):
    show = tmp_path / "Some Show"
    show.mkdir()
    (show / "E01.mkv").write_text("")
    gloss = tmp_path / "gloss"
    gloss.mkdir()
    gpath = gloss / "Some Show.json"
    if cfg is not None:
        gpath.write_text(json.dumps(cfg))
    monkeypatch.setattr(mine_glossary, "GLOSS_DIR", str(gloss))
    monkeypatch.setattr(mine_glossary, "MIN_COUNT", 3)
    monkeypatch.setattr(mine_glossary, "eng_sub_text", lambda p: text)
    monkeypatch.setattr(sys, "argv", ["mine_glossary.py", str(show)])
    mine_glossary.main()
    assert gpath.exists(), "main() wrote no glossary at all"
    return json.loads(gpath.read_text())


def test_main_queues_a_crossing_term_for_review_instead_of_appending_it(tmp_path, monkeypatch):
    out = _run_main(tmp_path, "I told the Boss to wait.\nBoss's men arrived.\nBoss's ship moved.", monkeypatch)
    assert "Boss" not in out["names"]
    assert out["flagged"]["Boss"] == {"reason": "possessive_floor_crossing", "bare": 1, "possessive": 2}


def test_main_appends_a_term_that_qualifies_on_bare_count_alone(tmp_path, monkeypatch):
    out = _run_main(
        tmp_path,
        "I saw Brownbeard come.\nI saw Brownbeard leave.\nI saw Brownbeard sing.\nI saw Brownbeard's crew flee.",
        monkeypatch,
    )
    assert out["names"] == ["Brownbeard"]
    assert not out.get("flagged")


def test_main_never_clobbers_a_stronger_flagged_entry(tmp_path, monkeypatch):
    """The crossing lane is the weakest evidence in the file; it must not displace a
    reason glossary_verify/glossary_acquire already put in front of a human."""
    cfg = {"show": "Some Show", "names": [], "flagged": {"Boss": {"reason": "share-too-close"}}}
    out = _run_main(tmp_path, "I told the Boss to wait.\nBoss's men arrived.\nBoss's ship moved.", monkeypatch, cfg=cfg)
    assert out["flagged"]["Boss"] == {"reason": "share-too-close"}
    assert "Boss" not in out["names"]


def test_mine_text_optionally_reports_the_surface_spellings(monkeypatch):
    """D3a: a consumer needs the forms behind a folded key, not just the count -- a review
    queue entry stripped of the evidence it escalated on cannot be reviewed."""
    bare, poss, mid, forms = {}, {}, set(), {}
    mine_glossary.mine_text(
        "We fought Brownbeard here. The Brownbeard" + chr(0x2019) + "s crew fled. I know Brownbeard's ship.",
        bare,
        poss,
        mid,
        forms,
    )
    assert forms["Brownbeard"] == {"Brownbeard": 1, "Brownbeard" + chr(0x2019) + "s": 1, "Brownbeard's": 1}
    assert bare["Brownbeard"] == 1 and poss["Brownbeard"] == 2  # lanes unaffected by `forms`


def test_mine_text_forms_is_optional_and_changes_nothing():
    a = ({}, {}, set())
    b = ({}, {}, set())
    text = "We fought Brownbeard here. Brownbeard's crew fled."
    mine_glossary.mine_text(text, *a)
    mine_glossary.mine_text(text, *b, None)
    assert a == b


def test_eng_sub_text_passes_ffprobe_no_option_ffprobe_rejects(monkeypatch):
    """ffprobe has no -nostdin, and it consumed the VIDEO PATH as that option's value.

    ffprobe then exited 1 with empty stdout, json.loads("") raised, and
    `except Exception: return ""` swallowed it -- so eng_sub_text returned "" for every file
    on every show, and the miner's summary ("0 new ep(s), no new terms") read exactly like a
    normal no-op. Measured 2026-08-28 on Sword Art Online: two English fansub tracks on every
    episode, nothing mined, no glossary written. And with no glossary decisions.show_for
    returns "", so the show has no decision store and the review page refuses every verdict.

    Every other -nostdin in this repo is on ffmpeg, where it is valid. What actually keeps
    the child off the terminal is stdin=DEVNULL, which this call already passes.

    The tests above could not catch this: they fake subprocess.run and return well-formed
    JSON whatever argv they are handed, so the argument list itself was never the subject."""
    calls = _fake_subprocess([_stream(2, title="English (Fansub)")], monkeypatch)

    mine_glossary.eng_sub_text("fake.mkv")

    probe = calls[0]
    assert probe[0] == "ffprobe"
    assert "-nostdin" not in probe, "ffprobe takes the NEXT argument as its value -- the video path"
    assert probe[-1] == "fake.mkv", "the path must be the argument, never an option's value"


def test_eng_sub_text_reports_a_broken_probe_instead_of_looking_empty(monkeypatch, capsys):
    """Returning "" is right -- a release with no fansub track mines nothing, which is
    normal. What is not acceptable is that a BROKEN probe looks identical to it. That is
    what let a wrong argument list run unnoticed against every show in the library."""

    def boom(cmd, **kw):
        raise OSError("ffprobe not found")

    monkeypatch.setattr(mine_glossary, "subprocess", types.SimpleNamespace(run=boom, DEVNULL=-3))

    assert mine_glossary.eng_sub_text("fake.mkv") == ""
    assert "fake.mkv" in capsys.readouterr().out, "the failure must name the file it could not read"


def test_eng_sub_text_skips_an_episode_whose_extraction_times_out(monkeypatch, capsys):
    """One slow episode must not cost the whole show's mining.

    Only the ffprobe half was inside a try. The ffmpeg extraction was not, so a
    TimeoutExpired propagated out of eng_sub_text, out of main(), and killed the run --
    discarding every term mined from the episodes before it. Measured 2026-08-28 on Sword
    Art Online: the run died on E11 and the ten episodes already mined were lost with it.

    A per-episode failure is a per-episode loss. It is REPORTED, because a show that mines
    nothing and a show that could not be read must not look the same -- the lesson from the
    -nostdin bug two commits ago."""
    calls = _fake_subprocess([_stream(2, title="English (Fansub)")], monkeypatch)

    def run(cmd, **kw):
        if cmd[0] == "ffprobe":
            return types.SimpleNamespace(stdout=json.dumps({"streams": [_stream(2, title="Fansub")]}), returncode=0)
        raise subprocess.TimeoutExpired(cmd, kw.get("timeout", 0))

    monkeypatch.setattr(
        mine_glossary, "subprocess", types.SimpleNamespace(run=run, DEVNULL=-3, TimeoutExpired=subprocess.TimeoutExpired)
    )

    assert mine_glossary.eng_sub_text("slow.mkv") == "", "the episode is skipped, not fatal"
    assert "slow.mkv" in capsys.readouterr().out, "and named, so a systematic failure is visible"
    assert calls is not None


def test_the_extraction_timeout_is_generous_and_configurable(monkeypatch):
    """120s was not enough. Extracting one 352MB episode's subtitle measured 0.8s warm but
    51.7s on the `-c:s copy` path, and the miner walks 25 files back to back over a network
    mount, so a cold or contended run is far slower than any single warm measurement
    suggests. The timeout is a backstop against a wedged ffmpeg, not a budget."""
    assert mine_glossary.EXTRACT_TIMEOUT >= 300, "a per-episode backstop, not a stopwatch"
    monkeypatch.setenv("MINE_EXTRACT_TIMEOUT", "42")
    assert mine_glossary._extract_timeout() == 42.0, "tunable without a code change, like MINE_MIN_COUNT"


def test_eng_sub_text_prefers_dialogue_over_a_signs_and_songs_track(monkeypatch):
    """The FIRST English track is not necessarily the one with dialogue in it.

    Measured 2026-08-28 on Sword Art Online E01: track 2 is titled "S&S English" and holds
    3,233 events of which 2,142 are Opening-Romaji karaoke, 780 Opening-Kanji, plus signs,
    UI text and "Next Episode" preview cards -- and almost no dialogue. Track 3 (Coalgirls)
    is the real script. Taking cand[0] mined the karaoke track and admitted 418 "names",
    among them Above, Again, Address, Advice and Episode (from "Next Episode"), which then
    went into the Whisper initial_prompt as words to spell correctly.

    common.SIGNS_TITLE already encodes this -- it is what mux uses to find signs tracks, and
    it matches both "S&S" and "Forced". Reused rather than re-derived, so the miner and the
    muxer cannot disagree about what a signs track is."""
    calls = _fake_subprocess(
        [_stream(2, title="S&S English"), _stream(3, title="Coalgirls Subs English"), _stream(4, title="Dialog ENG Forced")],
        monkeypatch,
    )

    mine_glossary.eng_sub_text("fake.mkv")

    extract = [c for c in calls if c[0] == "ffmpeg"][0]
    assert "0:3" in extract, f"must extract the dialogue track, not the signs/songs one: {extract}"


def test_eng_sub_text_mines_nothing_when_every_english_track_is_signs(monkeypatch):
    """No fallback, for the same reason our own dubtitle track has none: mining a karaoke
    track is worse than mining nothing. Junk in the glossary becomes junk in the Whisper
    prompt and junk in glossary.correct's name list, applied to every future episode."""
    _fake_subprocess([_stream(2, title="Signs & Songs"), _stream(3, title="English Forced")], monkeypatch)

    assert mine_glossary.eng_sub_text("fake.mkv") == ""


def _fake_styled(streams, events, monkeypatch):
    """ffprobe answers with `streams`; the extraction writes `events` as (style, text)."""

    def run(cmd, **kw):
        if cmd[0] == "ffprobe":
            return types.SimpleNamespace(stdout=json.dumps({"streams": streams}), returncode=0)
        sub = pysubs2.SSAFile()
        sub.events = [pysubs2.SSAEvent(start=i * 1000, end=i * 1000 + 900, text=t, style=st) for i, (st, t) in enumerate(events)]
        sub.save(cmd[-1])
        return types.SimpleNamespace(stdout="", returncode=0)

    monkeypatch.setattr(
        mine_glossary, "subprocess", types.SimpleNamespace(run=run, DEVNULL=-3, TimeoutExpired=subprocess.TimeoutExpired)
    )


def test_eng_sub_text_reads_dialogue_styles_and_skips_the_furniture(monkeypatch):
    """A dialogue TRACK still carries signs, previews, UI and song lyrics.

    Measured 2026-08-28 on Sword Art Online E01 track 3 -- the Coalgirls script, the right
    track -- 655 events of which only 322 are dialogue:

        SAO1 321 · Prev2 129 · Prev1 31 · msg 81 · Signs 68 · SAO-rom 13 · SAO-eng 11 · SAO2 1

    Mining all of it admitted 607 terms. `Incident` came from a Signs headline ("Online Game
    Incident Claims Numerous Victims") and `Remaining` from a song lyric ("Remaining
    ignorant, I cowered in fear") -- title-cased furniture, read as a cast list, and then
    written into the Whisper prompt as words to spell correctly.

    Style names are a fansub convention, not a standard, so this is a heuristic and named as
    one. It is deliberately conservative: an unrecognised style is treated as dialogue,
    because losing real dialogue costs names the glossary exists to hold."""
    _fake_styled(
        [_stream(2, title="Fansub English")],
        [
            ("SAO1", "Kirito went to Aincrad."),
            ("Signs", "Online Game Incident Claims Numerous Victims"),
            ("Prev2", "Next Episode: The Sleeping Knights"),
            ("msg", "Remaining Time"),
            ("SAO-rom", "Yume wa Owaranai"),
            ("char-menu", "Programmer Kayaba Akihiko"),
        ],
        monkeypatch,
    )

    text = mine_glossary.eng_sub_text("fake.mkv")

    assert "Kirito went to Aincrad." in text, "dialogue is what this is for"
    for junk in ("Incident", "Sleeping Knights", "Remaining", "Owaranai", "Programmer"):
        assert junk not in text, f"{junk!r} came from furniture, not from anyone's mouth"


def test_an_unrecognised_style_is_treated_as_dialogue(monkeypatch):
    """The conservative direction. Fansub groups name styles whatever they like, and a miss
    here costs a real name; a false positive only costs some noise the count floor may
    catch anyway."""
    _fake_styled([_stream(2, title="Fansub English")], [("WeirdCustomName", "Asuna drew her rapier.")], monkeypatch)

    assert "Asuna" in mine_glossary.eng_sub_text("fake.mkv")


# --- lowercase-share gate: ordinary words show up lowercase in the same text -----------


def _mined(text):
    bare, poss, mid, lower = {}, {}, set(), {}
    mine_glossary.mine_text(text, bare, poss, mid, lower=lower)
    return bare, poss, mid, lower


def _cap(word, n=3):
    return "\n".join(f"I saw {word} there." for _ in range(n))


def test_mine_text_counts_all_lowercase_tokens_only_when_asked():
    bare, poss, mid, lower = _mined("I like it. Like that. We like Zoro's hat.")
    assert lower["like"] == 2
    assert "zoro" not in lower, "a capitalised word is never a lowercase sighting"
    assert bare == {"Like": 1}, "lowercase never leaks into the capitalised lane"


def test_mine_text_without_lower_behaves_as_before():
    a, b = ({}, {}, set()), ({}, {}, set())
    text = "I like Zoro. Zoro's hat, I like it."
    mine_glossary.mine_text(text, *a)
    mine_glossary.mine_text(text, *b, None, None)
    assert a == b


def test_admit_without_lower_is_unchanged():
    bare, poss, mid, _ = _mined(_cap("Charm") + "\n" + "a charm here\n" * 20)
    assert mine_glossary.admit(bare, poss, mid, 3, set(), set())[0] == ["Charm"]


def test_junk_word_with_high_lowercase_share_is_dropped():
    bare, poss, mid, lower = _mined(_cap("Charm") + "\n" + "a charm here\n" * 12)
    dropped = []
    new, queue = mine_glossary.admit(bare, poss, mid, 3, set(), set(), lower=lower, dropped=dropped)
    assert new == [] and queue == {}
    assert dropped == ["Charm"]


def test_name_with_no_lowercase_form_is_kept():
    bare, poss, mid, lower = _mined(_cap("Zeppeli") + "\nthe charm of it\n" * 5)
    dropped = []
    assert mine_glossary.admit(bare, poss, mid, 3, set(), set(), lower=lower, dropped=dropped)[0] == ["Zeppeli"]
    assert dropped == []


def test_dictionary_word_name_never_seen_lowercase_is_kept():
    bare, poss, mid, lower = _mined(_cap("Brook"))
    assert mine_glossary.admit(bare, poss, mid, 3, set(), set(), lower=lower)[0] == ["Brook"]


def _gate(b, lo, p=0, min_count=1, word="Merry"):
    """admit() over hand-built counts, so each boundary is exact."""
    return mine_glossary.admit({word: b}, {word: p} if p else {}, {word}, min_count, set(), set(), lower={word.lower(): lo})


def test_evidence_guard_bites_when_share_is_over_threshold():
    assert _gate(b=1, lo=2)[0] == [("Merry")], "share 0.67 but only 2 lowercase sightings: kept"
    assert _gate(b=1, lo=3)[0] == [], "exactly 3 sightings at share 0.75: dropped"
    assert _gate(b=1, lo=0)[0] == ["Merry"]


def test_share_boundary_is_inclusive_at_the_threshold():
    assert _gate(b=2, lo=3)[0] == [], "share exactly 0.6 with 3 sightings: dropped"
    assert _gate(b=3, lo=4)[0] == ["Merry"], "share 0.57: kept"


def test_possessives_count_in_the_share_denominator():
    # bare 1, possessive 8, lowercase 3 -> 3/12 = 0.25: a name people possess, kept
    assert mine_glossary.admit({"Heaven": 1}, {"Heaven": 8}, {"Heaven"}, 3, set(), set(), lower={"heaven": 3})[1] != {}
    assert mine_glossary.admit({"Boss": 1}, {"Boss": 10}, {"Boss"}, 3, set(), set(), lower={"boss": 3})[1] != {}
    dropped = []
    mine_glossary.admit({"Boss": 1}, {"Boss": 10}, {"Boss"}, 3, set(), set(), lower={"boss": 3}, dropped=dropped)
    assert dropped == []


def test_lowercase_possessives_are_lowercase_sightings():
    bare, poss, mid, lower = _mined("the school's roof, the school's door, a school")
    assert lower["school"] == 3
    assert bare == {} and poss == {}


def test_mine_applies_the_lowercase_gate():
    text = "I saw Charm there.\n" * 5 + "a charm here\n" * 50
    assert mine_glossary.mine(text, min_count=3, common=set(), existing=set())[0] == []


def _verdicts(b, lo, min_count=1):
    """admit() on a single word with exact counts -> True when it survives the gate."""
    return mine_glossary.admit({"Word": b}, {}, {"Word"}, min_count, set(), set(), lower={"word": lo})[0] == ["Word"]


@pytest.fixture(autouse=True)
def _fresh_override_notice(monkeypatch):
    monkeypatch.setattr(mine_glossary, "_announced", set(), raising=False)


BAD_SHARES = ["nan", "inf", "-inf", "0", "-0.5", "1.5", "", "abc", "1e-9", "0.06", "0.29", "1e400"]


@pytest.mark.parametrize("bad", BAD_SHARES)
def test_bad_share_env_behaves_as_the_default_in_admit(monkeypatch, bad):
    monkeypatch.setenv("MINE_MAX_LOWER_SHARE", bad)
    assert _verdicts(b=3, lo=3), "share 0.5 is under the default 0.6: kept (a tiny threshold would drop it)"
    assert not _verdicts(b=2, lo=3), "share exactly 0.6 with 3 sightings: dropped"


BAD_EVIDENCE = ["0", "-1", "-2", "2.5", "nan", "", "1e400", "1" + "0" * 400]


@pytest.mark.parametrize("bad", BAD_EVIDENCE)
def test_bad_evidence_env_behaves_as_the_default_in_admit(monkeypatch, bad):
    monkeypatch.setenv("MINE_MIN_LOWER_EVIDENCE", bad)
    assert _verdicts(b=1, lo=0), "no lowercase sightings: kept"
    assert _verdicts(b=1, lo=2), "2 sightings is under the default 3: kept"
    assert not _verdicts(b=1, lo=3), "exactly 3 sightings at share 0.75: dropped"


def test_smallest_legal_values_really_reach_the_division(monkeypatch):
    monkeypatch.setenv("MINE_MIN_LOWER_EVIDENCE", "1")
    new, _ = mine_glossary.admit({}, {}, {"Ghost"}, 0, set(), set(), lower={"ghost": 1})
    assert new == [], "lo=1, b=0, p=0: share 1.0, dropped"
    assert _verdicts(b=1, lo=1), "lo=1, b=1: share 0.5, kept"


def test_a_non_default_override_is_announced_once(monkeypatch, capsys):
    monkeypatch.setenv("MINE_MAX_LOWER_SHARE", "0.7")
    _verdicts(b=3, lo=3)
    _verdicts(b=3, lo=3)
    out = capsys.readouterr().out
    assert out.count("mine: MINE_MAX_LOWER_SHARE=0.7 (default 0.6)") == 1


def test_defaults_and_rejected_values_announce_nothing(monkeypatch, capsys):
    _verdicts(b=3, lo=3)
    monkeypatch.setenv("MINE_MAX_LOWER_SHARE", "0.6")
    _verdicts(b=3, lo=3)
    monkeypatch.setenv("MINE_MAX_LOWER_SHARE", "1e-9")
    _verdicts(b=3, lo=3)
    assert capsys.readouterr().out == ""


def test_env_overrides_the_threshold(monkeypatch):
    bare, poss, mid, lower = _mined(_cap("Mayor") + "\n" + "the mayor\n" * 3)  # share 0.5
    assert mine_glossary.admit(bare, poss, mid, 3, set(), set(), lower=lower)[0] == ["Mayor"]
    monkeypatch.setenv("MINE_MAX_LOWER_SHARE", "0.4")
    assert mine_glossary.admit(bare, poss, mid, 3, set(), set(), lower=lower)[0] == []
    monkeypatch.setenv("MINE_MAX_LOWER_SHARE", "not-a-number")
    assert mine_glossary.admit(bare, poss, mid, 3, set(), set(), lower=lower)[0] == ["Mayor"], "bad value falls back to default"


def test_env_overrides_the_evidence_guard(monkeypatch):
    bare, poss, mid, lower = _mined(_cap("Heart") + "\nheart\nheart\nheart\nheart\nheart\nheart\n")
    monkeypatch.setenv("MINE_MIN_LOWER_EVIDENCE", "50")
    assert mine_glossary.admit(bare, poss, mid, 3, set(), set(), lower=lower)[0] == ["Heart"]


def test_review_queue_lane_is_gated_too():
    text = "I told the Boss to wait.\nBoss's men arrived.\nBoss's ship moved.\n" + "the boss said\n" * 10
    bare, poss, mid, lower = _mined(text)
    assert mine_glossary.admit(bare, poss, mid, 3, set(), set())[1], "ungated, the crossing lane queues it"
    dropped = []
    new, queue = mine_glossary.admit(bare, poss, mid, 3, set(), set(), lower=lower, dropped=dropped)
    assert queue == {} and dropped == ["Boss"]


def test_main_passes_lowercase_counts_through_and_reports_the_drop(tmp_path, monkeypatch, capsys):
    text = _cap("Charm") + "\n" + "a charm here\n" * 12 + _cap("Brownbeard")
    out = _run_main(tmp_path, text, monkeypatch)
    assert out["names"] == ["Brownbeard"]
    assert "Charm" in capsys.readouterr().out, "the maintainer must be able to see what the gate removed"


# --- an unreadable existing glossary is never overwritten ---------------------


def _main_with_glossary(tmp_path, monkeypatch, name="Some Show"):
    show = tmp_path / name
    show.mkdir()
    (show / "E01.mkv").write_text("")
    gloss = tmp_path / "gloss"
    gloss.mkdir()
    gpath = gloss / (name + ".json")
    monkeypatch.setattr(mine_glossary, "GLOSS_DIR", str(gloss))
    monkeypatch.setattr(mine_glossary, "MIN_COUNT", 3)
    called = []
    monkeypatch.setattr(
        mine_glossary, "eng_sub_text", lambda p: called.append(p) or "I saw Luffy go. I saw Luffy run. I saw Luffy jump."
    )
    monkeypatch.setattr(sys, "argv", ["mine_glossary.py", str(show)])
    return gpath, called


def test_corrupt_existing_glossary_is_left_untouched_and_mining_skipped(tmp_path, monkeypatch, capsys):
    gpath, called = _main_with_glossary(tmp_path, monkeypatch)
    bad = "{not json\n"
    gpath.write_text(bad)

    mine_glossary.main()

    assert gpath.read_text() == bad
    assert called == [], "mining must be skipped for a show whose glossary could not be loaded"
    out = capsys.readouterr().out
    assert "cannot load glossary" in out and str(gpath) in out


def test_temporarily_unreadable_glossary_is_left_untouched_and_mining_skipped(tmp_path, monkeypatch):
    gpath, called = _main_with_glossary(tmp_path, monkeypatch)
    original = '{"show": "Some Show", "names": ["Luffy"]}\n'
    gpath.write_text(original)
    gpath.chmod(0)
    try:
        mine_glossary.main()
    finally:
        gpath.chmod(0o644)

    assert gpath.read_text() == original
    assert called == []


def test_non_object_existing_glossary_is_left_untouched_and_mining_skipped(tmp_path, monkeypatch):
    gpath, called = _main_with_glossary(tmp_path, monkeypatch)
    gpath.write_text("[]\n")

    mine_glossary.main()

    assert gpath.read_text() == "[]\n"
    assert called == []


def test_missing_glossary_is_still_a_new_glossary(tmp_path, monkeypatch):
    gpath, called = _main_with_glossary(tmp_path, monkeypatch)

    mine_glossary.main()

    assert called, "mining runs when there is no glossary yet"
    assert gpath.exists()
    assert "Luffy" in json.loads(gpath.read_text())["names"]


def test_a_name_deleted_on_the_glossary_page_is_not_re_mined(tmp_path, monkeypatch):
    """#385: deletion leaves a tombstone the miner honours, without reusing `known`."""
    import review_glossary

    cfg = {"show": "Some Show", "names": ["Xalden", "Xbram"]}
    after_delete, _, _ = review_glossary.apply_op(cfg, {"op": "delete", "key": "names", "term": "Xbram"})
    text = "I saw Xbram go.\nI saw Xbram run.\nI saw Xbram jump.\nI saw Xcedar go.\nI saw Xcedar run.\nI saw Xcedar jump."
    out = _run_main(tmp_path, text, monkeypatch, cfg=after_delete)
    assert "Xbram" not in out["names"]
    assert "Xcedar" in out["names"]
    assert "Xbram" not in out.get("known", [])


def test_a_malformed_string_deleted_names_is_ignored_by_admit():
    """C3: a malformed tombstone value must not exclude names by single character."""
    added, queue = mine_glossary.admit({"X": 4}, {}, {"X"}, 1, set(), set(), deleted="Xold")
    assert added == ["X"] and queue == {}


# --- #351: a run request reuses what the last mine read ---


def _reuse_show(tmp_path, monkeypatch, texts, name="Some Show"):
    """A show whose videos yield ``texts[filename]``; returns (show dir, glossary path, filenames read)."""
    show = tmp_path / name
    show.mkdir()
    for fn in texts:
        (show / fn).write_text(fn)
    gloss = tmp_path / "gloss"
    gloss.mkdir(exist_ok=True)
    monkeypatch.setattr(mine_glossary, "GLOSS_DIR", str(gloss))
    monkeypatch.setattr(mine_glossary, "MIN_COUNT", 3)
    read = []
    monkeypatch.setattr(mine_glossary, "eng_sub_text", lambda p: read.append(p.rsplit("/", 1)[1]) or texts[p.rsplit("/", 1)[1]])
    return show, gloss / (name + ".json"), read


def _mine_run(monkeypatch, show, reuse):
    monkeypatch.setattr(sys, "argv", ["mine_glossary.py", str(show), *(["--reuse"] if reuse else [])])
    mine_glossary.main()


_SPREAD = {"E01.mkv": "I saw Luffy go.", "E02.mkv": "We met Luffy there.", "E03.mkv": "Then Luffy left."}


def test_reuse_reads_only_the_new_episode_and_counts_the_others_too(tmp_path, monkeypatch):
    """The name recurs once per episode: it reaches the floor only if the unread episodes are still counted."""
    texts = dict(_SPREAD)
    third = texts.pop("E03.mkv")
    show, gpath, read = _reuse_show(tmp_path, monkeypatch, texts)
    _mine_run(monkeypatch, show, reuse=False)
    assert not gpath.exists()
    read.clear()
    texts["E03.mkv"] = third
    (show / "E03.mkv").write_text("E03.mkv")
    _mine_run(monkeypatch, show, reuse=True)
    assert read == ["E03.mkv"]
    assert json.loads(gpath.read_text())["names"] == ["Luffy"]


def test_reuse_writes_the_same_glossary_as_reading_everything(tmp_path, monkeypatch):
    texts = {
        "E01.mkv": "I saw Zoro go. I met Brownbeard's crew. We like Door. a door, a door, a door, a door, a door, a door.",
        "E02.mkv": "We met Zoro and Brownbeard. Then Zoro saw Brownbeard's men. Open the Door now.",
        "E03.mkv": "Then Zoro left Brownbeard's ship. Shut the Door now.",
    }
    show, gpath, read = _reuse_show(tmp_path, monkeypatch, texts)
    _mine_run(monkeypatch, show, reuse=False)
    full = gpath.read_text()
    gpath.unlink()
    read.clear()
    _mine_run(monkeypatch, show, reuse=True)
    assert read == []
    assert gpath.read_text() == full
    cfg = json.loads(full)
    assert cfg["names"] == ["Zoro"], "Door is dropped by the lowercase lane"
    assert list(cfg["flagged"]) == ["Brownbeard"], "the possessive lane"


def test_reuse_does_not_reprobe_an_episode_with_no_fansub_track(tmp_path, monkeypatch):
    show, _, read = _reuse_show(tmp_path, monkeypatch, {"E01.mkv": ""})
    _mine_run(monkeypatch, show, reuse=False)
    read.clear()
    _mine_run(monkeypatch, show, reuse=True)
    assert read == []


def test_without_reuse_every_video_is_read_again(tmp_path, monkeypatch):
    show, _, read = _reuse_show(tmp_path, monkeypatch, _SPREAD)
    _mine_run(monkeypatch, show, reuse=False)
    read.clear()
    _mine_run(monkeypatch, show, reuse=False)
    assert sorted(read) == sorted(_SPREAD)


def test_reuse_reads_a_replaced_video_again(tmp_path, monkeypatch):
    show, _, read = _reuse_show(tmp_path, monkeypatch, _SPREAD)
    _mine_run(monkeypatch, show, reuse=False)
    read.clear()
    (show / "E02.mkv").write_text("a different release")
    _mine_run(monkeypatch, show, reuse=True)
    assert read == ["E02.mkv"]


def test_reuse_stops_counting_an_episode_subtitled_since(tmp_path, monkeypatch):
    show, gpath, _ = _reuse_show(tmp_path, monkeypatch, _SPREAD)
    monkeypatch.setattr(mine_glossary, "MIN_COUNT", 4)
    _mine_run(monkeypatch, show, reuse=False)
    monkeypatch.setattr(mine_glossary, "MIN_COUNT", 3)
    (show / "E01.eng.dubtitles.srt").write_text("x")
    _mine_run(monkeypatch, show, reuse=True)
    assert not gpath.exists()


def test_reuse_reads_again_past_a_damaged_cache(tmp_path, monkeypatch, capsys):
    show, gpath, read = _reuse_show(tmp_path, monkeypatch, _SPREAD)
    _mine_run(monkeypatch, show, reuse=False)
    cache = gpath.parent / ".mined" / "Some Show.jsonl"
    lines = cache.read_text().split("\n")
    cache.write_text("\n".join(lines[:-2] + ["[1]", lines[-2][:20]]))
    read.clear()
    capsys.readouterr()
    _mine_run(monkeypatch, show, reuse=True)
    assert len(read) == 1
    assert "mine cache" in capsys.readouterr().out
    assert json.loads(gpath.read_text())["names"] == ["Luffy"]


def test_an_unwritable_cache_does_not_stop_mining(tmp_path, monkeypatch, capsys):
    show, gpath, _ = _reuse_show(tmp_path, monkeypatch, _SPREAD)
    (gpath.parent / ".mined").write_text("not a directory")
    _mine_run(monkeypatch, show, reuse=True)
    assert json.loads(gpath.read_text())["names"] == ["Luffy"]
    assert capsys.readouterr().out.count("cannot save the mine cache") == 1


def test_a_stopped_mine_keeps_what_it_read(tmp_path, monkeypatch):
    show, gpath, read = _reuse_show(tmp_path, monkeypatch, _SPREAD)
    monkeypatch.setattr(mine_glossary, "stop_requested", lambda: len(read) >= 2)
    _mine_run(monkeypatch, show, reuse=False)
    assert not gpath.exists()
    done = list(read)
    read.clear()
    monkeypatch.setattr(mine_glossary, "stop_requested", lambda: False)
    _mine_run(monkeypatch, show, reuse=True)
    assert sorted(done + read) == sorted(_SPREAD)


_FAULTS = ["probe exits non-zero", "probe raises", "extract exits non-zero", "extract raises", "no output"]


@pytest.mark.parametrize("fault", _FAULTS)
def test_a_failed_read_is_tried_again(tmp_path, monkeypatch, fault):
    """A video that could not be read must not be remembered as one with nothing in it."""
    show = tmp_path / "Some Show"
    show.mkdir()
    (show / "E01.mkv").write_text("x")
    monkeypatch.setattr(mine_glossary, "GLOSS_DIR", str(tmp_path / "gloss"))
    probes = []

    def run(cmd, **kw):
        if cmd[0] == "ffprobe":
            probes.append(cmd)
            if fault == "probe raises":
                raise OSError("I/O error")
            if fault == "probe exits non-zero":
                return types.SimpleNamespace(stdout="{}", returncode=1)
            return types.SimpleNamespace(stdout=json.dumps({"streams": [_stream(2)]}), returncode=0)
        if fault == "extract raises":
            raise subprocess.TimeoutExpired(cmd, 1)
        if fault == "extract exits non-zero":
            sub = pysubs2.SSAFile()
            sub.events = [pysubs2.SSAEvent(start=0, end=1000, text="half of it")]
            sub.save(cmd[-1])
            return types.SimpleNamespace(stdout="", returncode=1)
        return types.SimpleNamespace(stdout="", returncode=0)

    monkeypatch.setattr(
        mine_glossary, "subprocess", types.SimpleNamespace(run=run, DEVNULL=-3, TimeoutExpired=subprocess.TimeoutExpired)
    )
    _mine_run(monkeypatch, show, reuse=False)
    _mine_run(monkeypatch, show, reuse=True)
    assert len(probes) == 2


def test_a_sweep_that_cannot_read_keeps_what_it_knew(tmp_path, monkeypatch):
    """#351 is about failing storage: one bad sweep must not make the next request read the whole show again."""
    show, _, read = _reuse_show(tmp_path, monkeypatch, _SPREAD)
    _mine_run(monkeypatch, show, reuse=False)
    reading = mine_glossary.eng_sub_text

    def failing(path):
        mine_glossary._unread.add(path)
        return ""

    monkeypatch.setattr(mine_glossary, "eng_sub_text", failing)
    _mine_run(monkeypatch, show, reuse=False)
    walk = mine_glossary.os.walk
    monkeypatch.setattr(mine_glossary.os, "walk", lambda _d: iter(()))
    _mine_run(monkeypatch, show, reuse=False)
    monkeypatch.setattr(mine_glossary.os, "walk", walk)
    monkeypatch.setattr(mine_glossary, "eng_sub_text", reading)
    read.clear()
    _mine_run(monkeypatch, show, reuse=True)
    assert read == []
