"""#452: a name-only correction is kept on a card already over the reading-speed limit.
#451: the names offered to the repair model are the relevant ones when the list is capped. No network."""

import json

import pytest

import card_fit
import decisions
import glossary
import repair
import review_apply
import unresolved

NAMES = ["Adolla", "Hinawa", "Gero", "Zoro", "Oimo", "Shinra", "Law"]
PHRASES = ["Nico Robin"]
DUR = 1.0  # every line below is far over 17 cps on it


@pytest.fixture(autouse=True)
def _word_list(monkeypatch):
    """A readable word list whatever the machine has installed: these are its ordinary words."""
    monkeypatch.setattr(glossary, "_ORDINARY", {"shin", "that", "friend"})
    monkeypatch.setattr(glossary, "_ORDINARY_STATUS", "ok")


def gl():
    return glossary.load_dict({"names": NAMES, "phrases": PHRASES})


def guard(orig, new, ref="", dur=DUR):
    return repair.rejecting_guard(orig, new, ref, dur, gl())


# --- #452 --------------------------------------------------------------------


@pytest.mark.parametrize(
    "orig, new",
    [
        ("We must reach Adora before dawn.", "We must reach Adolla before dawn."),
        ("That is Hinoa's old room over there.", "That is Hinawa's old room over there."),
        ("That is Hinoa\u2019s old room over there.", "That is Hinawa's old room over there."),
        ("Adora, we must go back to Adora now.", "Adolla, we must go back to Adolla now."),
        ("We lost Niko Robn in the crowd.", "We lost Nico Robin in the crowd."),
    ],
)
def test_a_name_only_correction_is_admitted_on_an_over_cps_card(orig, new):
    assert guard(orig, new) is None


@pytest.mark.parametrize(
    "orig, new, ref",
    [
        # another word changed, next to the name and away from it
        ("Get my frend Adora here before dawn.", "Get my friend Adolla here before dawn.", ""),
        ("We musk reach Adora before dawn.", "We must reach Adolla before dawn.", ""),
        # a word added or dropped
        ("We must reach Adora before dawn.", "We must all reach Adolla before dawn.", ""),
        # punctuation or case changed elsewhere
        ("We must reach Adora before dawn.", "We must reach Adolla before dawn!", ""),
        ("We must reach Adora before dawn.", "We, must reach Adolla before dawn.", ""),
        ("we must reach Adora before dawn.", "We must reach Adolla before dawn.", ""),
        ("We must reach Adora before dawn.", "We must reach Adolla's before dawn.", ""),
        # one known name for another, even with the reference naming it
        ("I saw Oimo at the old gate.", "I saw Hinawa at the old gate.", "I saw Hinawa at the gate."),
        # an ordinary word swapped for an unlike name the reference has
        ("I saw that at the old gate.", "I saw Hinawa at the old gate.", "I saw Hinawa at the gate."),
        # no name involved at all
        ("We must reach there befor dawn.", "We must reach there before dawn.", ""),
    ],
)
def test_no_other_change_gets_through_the_name_exception(orig, new, ref):
    assert guard(orig, new, ref) is not None


@pytest.mark.parametrize(
    "orig, new",
    [
        ("We must all reach Adora", "We must reach Adolla"),  # a word dropped
        ("I saw Oimo", "I saw Zoro"),  # one known name for another
        ("We met zoro", "We met Zoro"),  # a case change alone
        ("We must reach Adolla", "We must reach Adolla"),  # nothing changed
    ],
)
def test_these_are_not_name_only_fixes(orig, new):
    assert not card_fit.name_only_fix(orig, new, gl())


def test_a_phrase_word_the_word_list_knows_is_still_part_of_the_name(monkeypatch):
    """The production word list holds 'robin': in the listed 'Nico Robin' it is still the name."""
    monkeypatch.setattr(glossary, "_WORDS", {"robin", "we", "lost", "in", "the", "crowd"})
    assert guard("We lost Nico Robn in the crowd.", "We lost Nico Robin in the crowd.") is None


def test_a_phrase_of_ordinary_words_is_not_a_name(monkeypatch):
    monkeypatch.setattr(glossary, "_WORDS", {"devil", "fruit", "he", "ate", "the"})
    g = glossary.load_dict({"phrases": ["Devil Fruit"]})
    assert repair.rejecting_guard("He ate the Devil Frut.", "He ate the Devil Fruit.", "", DUR, g) == "fits_card"


def test_the_exception_needs_a_card_that_was_already_over_the_limit():
    orig, new = "We must reach Adora.", "We must reach Adolla."
    assert len(orig) / 1.18 <= 17.0 < len(new) / 1.18
    assert guard(orig, new, dur=1.18) == "fits_card"


def test_the_exception_keeps_the_line_and_card_length_limits():
    orig = "a" * 41 + " " + "b" * 36 + " Adora"  # 84 characters: exactly the card ceiling
    assert guard(orig, orig.replace("Adora", "Adolla")) == "fits_card"


def test_an_ordinary_word_is_not_a_misheard_name():
    """'shin' sounds like 'Shinra', but swapping a real word for a name changes what was said."""
    assert guard("Kick him in the shin right now.", "Kick him in the Shinra right now.") == "fits_card"


def test_the_exception_needs_a_word_list(monkeypatch):
    monkeypatch.setattr(glossary, "_ORDINARY_STATUS", "missing")
    assert guard("We must reach Adora before dawn.", "We must reach Adolla before dawn.") == "fits_card"


def test_the_exception_needs_jellyfish(monkeypatch):
    monkeypatch.setattr(glossary, "jellyfish", None)
    assert guard("We must reach Adora before dawn.", "We must reach Adolla before dawn.") == "fits_card"


# --- #452: the human `accept` of such a repair still ships it ---------------------------------------

ORIG, FIXED = "We must reach Adora before dawn.", "We must reach Adolla before dawn."


def _episode(tmp_path, monkeypatch, rows, reply, store):
    stem = str(tmp_path / "ep")
    with open(stem + repair.CONF_SUFFIX, "w") as f:
        json.dump(rows, f)
    with open(stem + repair.SRT_SUFFIX, "w") as f:
        f.write("")
    monkeypatch.setenv("MERGE_ROOTS", str(tmp_path))
    monkeypatch.setattr(repair, "find_video", lambda s: str(tmp_path / "ep.mkv"))
    monkeypatch.setattr(repair, "glossary_for", lambda video: gl())
    monkeypatch.setattr(repair, "dialogue_intervals", lambda video: [(0.0, 30.0, "the official sub")])
    monkeypatch.setattr(repair, "llm", lambda prompt, model=None: reply)
    monkeypatch.setattr(decisions, "decisions_for", lambda *a, **k: (store, "Show"))
    return stem


def _row(text=ORIG):
    return {"start": 0.0, "end": DUR, "text": text, "avg_logprob": -0.6, "no_speech_prob": 0.1}


def _accept():
    return decisions.record({}, ORIG, FIXED, "accept", text=FIXED)


@pytest.mark.parametrize("reply", [FIXED, ""])
def test_an_accepted_name_fix_still_ships_on_the_next_run(tmp_path, monkeypatch, reply):
    """With an empty reply the ruling reaches the card through apply_human_text instead of the gate."""
    stem = _episode(tmp_path, monkeypatch, [_row()], reply, _accept())
    unresolved.record(stem, "repair", "rejected_guard", original_text=ORIG, proposed_text=FIXED)
    assert unresolved.resolve(stem, 0, accept=True)
    repair.process(stem + repair.CONF_SUFFIX)
    assert "Adolla" in open(stem + repair.SRT_SUFFIX).read()
    assert not [e for e in unresolved.items(stem) if "unfittable" in e["reason"]]


def test_an_accepted_name_fix_on_a_card_no_longer_targeted_still_ships(tmp_path, monkeypatch):
    row = {**_row(), "avg_logprob": -0.1}
    stem = _episode(tmp_path, monkeypatch, [row], "", _accept())
    unresolved.record(stem, "repair", "rejected_guard", original_text=ORIG, proposed_text=FIXED)
    assert unresolved.resolve(stem, 0, accept=True)
    monkeypatch.setattr(repair, "is_target", lambda c, gloss: False)
    repair.process(stem + repair.CONF_SUFFIX)
    assert "Adolla" in open(stem + repair.SRT_SUFFIX).read()


def test_review_apply_agrees_that_an_accepted_name_fix_fits(tmp_path, monkeypatch):
    show = tmp_path / "Show"
    show.mkdir()
    (tmp_path / "gloss").mkdir()
    (tmp_path / "gloss" / "Show.json").write_text(json.dumps({"names": NAMES}))
    monkeypatch.setattr(decisions, "GLOSSARY_DIR", str(tmp_path / "gloss"))
    monkeypatch.setenv("MERGE_ROOTS", str(tmp_path))
    stem = str(show / "ep")
    with open(stem + repair.CONF_SUFFIX, "w") as f:
        json.dump([_row()], f)
    with open(stem + ".dubtitles.done", "w") as f:
        json.dump({"muxed": True, "version": 7, "size": 1, "mtime": 1.0}, f)
    store = decisions.record({}, ORIG, FIXED, "accept", text=FIXED, episode=stem, line_start=0.0, line_end=DUR, card_scoped=True)
    plan = review_apply.plan_lines(stem, store, queue=[], check_disk=False)
    assert plan["unfittable"] == []
    assert plan["cards"][0]["text"] == FIXED
    res = review_apply.apply_episode(stem, store, apply=True)
    assert res["changed"] == 1
    assert "Adolla" in open(stem + repair.SRT_SUFFIX).read()


# --- #451 --------------------------------------------------------------------

FILLER = [f"Qxfiller{i:03d}" for i in range(200)]  # well past the 1000-character cap on its own


def big(*tail):
    return glossary.load_dict({"names": FILLER + list(tail)})


def offered(prompt):
    return prompt.split("NOT a list of names to insert): ")[1].split(".\n")[0].split(", ")


def test_a_name_spelled_like_a_word_of_the_line_is_offered_first():
    names = offered(repair.build_prompt("I saw Dothamingo there", "", big("Doflamingo")))
    assert names[0] == "Doflamingo"


def test_a_multi_word_name_heard_as_one_word_is_offered():
    names = offered(repair.build_prompt("Where is Nikorobin", "", big("Nico Robin")))
    assert names[0] == "Nico Robin"


def test_a_name_in_the_reference_is_offered():
    names = offered(repair.build_prompt("where is he", "Where is Shirahoshi?", big("Shirahoshi")))
    assert names[0] == "Shirahoshi"


def test_names_seen_elsewhere_in_the_episode_come_after_the_lines_own():
    g = big("Doflamingo", "Vivi")
    names = offered(repair.build_prompt("I saw Dothamingo there", "", g, seen=repair.seen_words(["Vivi, run!"])))
    assert names[:2] == ["Doflamingo", "Vivi"]


def test_the_cap_and_whole_terms_are_kept():
    listed = repair._glossary_terms(big("Doflamingo"), line="I saw Dothamingo")
    assert len(listed) <= 1000
    assert set(listed.split(", ")) <= set(FILLER + ["Doflamingo"])


def test_a_list_that_fits_the_cap_is_unchanged():
    g = glossary.load_dict({"names": ["Luffy", "Zoro", "Doflamingo"]})
    assert repair._glossary_terms(g, line="I saw Dothamingo") == "Luffy, Zoro, Doflamingo"


def test_the_order_without_a_line_is_unchanged():
    assert repair._glossary_terms(big("Doflamingo")) == repair._glossary_terms(big())


def test_process_offers_a_name_seen_on_another_card(tmp_path, monkeypatch):
    rows = [_row("we lost the trail"), {**_row("Vivi, run!"), "start": 1.0, "end": 2.0, "avg_logprob": -0.1}]
    stem = _episode(tmp_path, monkeypatch, rows, "", {})
    monkeypatch.setattr(repair, "glossary_for", lambda video: big("Vivi"))
    prompts = []
    monkeypatch.setattr(repair, "llm", lambda prompt, model=None: prompts.append(prompt) or "")
    repair.process(stem + repair.CONF_SUFFIX)
    assert offered(prompts[0])[0] == "Vivi"
