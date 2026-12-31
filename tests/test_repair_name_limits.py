"""#452: a name-only correction is kept on a card already over the reading-speed limit.
#451: the names offered to the repair model are the relevant ones when the list is capped. No network."""

import glob
import json
import math
import os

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


# Debian wamerican's apostrophe entries other than the possessives.
APOSTROPHE_ENTRIES = """
Baha'i Baha'ullah Ch'in Hallowe'en I'd I'll I'm I've L'Amour L'Oreal L'Ouverture O'Brien O'Casey O'Connell O'Connor
O'Donnell O'Hara O'Higgins O'Keeffe O'Neil O'Neill O'Rourke O'Toole Qur'an Shari'a Shi'ite T'ang Xi'an ain't aren't
bo's'n bo's'ns bo'sun bo'suns bos'n bos'ns can't could've couldn't d'Arezzo d'Estaing didn't doesn't don't e'er
fo'c's'le fo'c's'les fo'c'sle fo'c'sles h'm hadn't hasn't haven't he'd he'll isn't it'd it'll ma'am mustn't ne'er
needn't o'clock o'er shan't she'd she'll should've shouldn't sou'wester they'd they'll they're they've wasn't we'd we'll
we're we've weren't who'd who'll who're who've won't would've wouldn't y'all you'd you'll you're you've
""".split()
INSTALLED_LIST = glossary.WORDLIST_PATH  # read before the fixture below points it at its own list


@pytest.fixture(autouse=True)
def _word_list(monkeypatch, tmp_path):
    """A readable word list whatever the machine has installed: these are its words."""
    words = {"shin", "that", "friend", "we", "lost", "in", "the", "crowd", "robin", "devil", "fruit", "guinea", "pigs"}
    words |= {"captain", "company", "pirate", "hunter", "arrived", "at", "dock", "demon"}
    words |= {"coming", "doing", "getting", "going", "looking", "nothing", "something", "talking"}
    words |= {"could", "would", "should", "might", "must", "may", "will", "shall", "ought", "need", "what", "there"}
    words |= {"kind", "sort", "out"}
    possessive_shaped = ["that's", "there's", "what's", "who's", "here's"]  # contractions spelled like possessives
    listed = tmp_path / "american-english"
    listed.write_text("\n".join([*sorted(words), *possessive_shaped, *APOSTROPHE_ENTRIES]), encoding="utf-8")
    monkeypatch.setattr(glossary, "WORDLIST_PATH", str(listed))
    monkeypatch.setattr(glossary, "_WORDS", words)
    monkeypatch.setattr(glossary, "_ORDINARY", words)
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


def test_an_english_word_of_a_phrase_counts_only_when_it_is_also_a_listed_name():
    """'Robn' -> 'Robin' looks exactly like 'Captin' -> 'Captain', so only a listed 'Robin' says it is a name."""
    orig, new = "We lost Niko Robn in the crowd.", "We lost Nico Robin in the crowd."
    assert repair.rejecting_guard(orig, new, "", DUR, gl()) == "fits_card"
    listed = glossary.load_dict({"names": ["Robin"], "phrases": PHRASES})
    assert repair.rejecting_guard(orig, new, "", DUR, listed) is None


@pytest.mark.parametrize(
    "phrase, orig, new",
    [
        ("Captain Kuro", "Captin Kuro arrived at the dock!", "Captain Kuro arrived at the dock!"),
        ("Company 8", "We lost Compny 8 in the crowd.", "We lost Company 8 in the crowd."),
        ("Pirate Hunter Zoro", "We lost Pirate Huner Zoro in the crowd.", "We lost Pirate Hunter Zoro in the crowd."),
    ],
)
def test_a_typo_fix_on_the_ordinary_word_of_a_phrase_is_not_a_name_fix(phrase, orig, new):
    g = glossary.load_dict({"names": ["Kuro", "Zoro"], "phrases": [phrase]})
    assert not card_fit.name_only_fix(orig, new, g)


@pytest.mark.parametrize("kind", ["hard_fixes", "phrases", "names"])
def test_multi_word_ordinary_wording_is_not_a_name(kind):
    cfg = {"hard_fixes": {"gunnypigs": "guinea pigs"}} if kind == "hard_fixes" else {kind: ["guinea pigs"]}
    g = glossary.load_dict(cfg)
    orig, new = "Wait for those gunea pigs right now!", "Wait for those guinea pigs right now!"
    assert not card_fit.name_only_fix(orig, new, g)
    assert not card_fit.fits_card(new, DUR, orig, name_gloss=g)


@pytest.mark.parametrize(
    "cfg, orig, new",
    [
        ({"hard_fixes": {"deamon": "Demon"}}, "I saw a Deamon there.", "I saw a Demon there."),  # ordinary word fix
        ({"names": ["demon"]}, "I saw a Demin there.", "I saw a demon there."),  # listed as a common noun
        ({"names": ["Zoro"]}, "We met zolo at the gate.", "We met Zoro at the gate."),  # heard as a lowercase word
        ({"names": ["Gonta"]}, "Gonna go there now.", "Gonta go there now."),  # informal speech
        ({"names": ["Donta"]}, "Dont go there now.", "Donta go there now."),  # apostrophe dropped by the ASR
        ({"names": ["Iva"]}, "Ive been there.", "Iva been there."),  # too short to judge
    ],
)
def test_when_in_doubt_the_exception_refuses(cfg, orig, new):
    assert not card_fit.name_only_fix(orig, new, glossary.load_dict(cfg))


SHIPPED = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "glossaries")


def shipped(show):
    (path,) = glob.glob(os.path.join(SHIPPED, show + "*.json"))
    return glossary.load(path)


@pytest.mark.parametrize(
    "show, orig, new",
    [
        ("JUJUTSU KAISEN", "I think it'd be fine right now!", "I think Itadori be fine right now!"),
        ("TRIGUN STAMPEDE", "Yes, I've been there right now!", "Yes, Knives been there right now!"),
        ("Trigun (", "Yes, I'll go there right now!", "Yes, Milly go there right now!"),
        ("Serial Experiments Lain", "Thank you, ma'am, right now!", "Thank you, Masami, right now!"),
        ("My Hero Academia {", "I think I'd be fine right now!", "I think Iida be fine right now!"),
        ("My Hero Academia {", "I think I\u2019d be fine right now!", "I think Iida be fine right now!"),
        ("One Pace", "Wait for those gunea pigs right now!", "Wait for those guinea pigs right now!"),
    ],
)
def test_the_shipped_glossaries_admit_no_ordinary_wording(show, orig, new):
    g = shipped(show)
    assert not card_fit.name_only_fix(orig, new, g)
    assert not card_fit.fits_card(new, DUR, orig, name_gloss=g)


CONTRACTIONS = (
    "I'm I've I'll I'd it'd it'll he'd he'll she'd she'll we'd we've we'll we're you'd you've you'll you're they'd they've "
    "they'll they're don't didn't doesn't won't can't isn't wasn't aren't weren't hasn't haven't hadn't wouldn't couldn't "
    "shouldn't mustn't ain't ma'am y'all o'er Dont Didnt Doesnt Cant Wont Isnt Wasnt Gonna Gotta Wanna Kinda Sorta Lemme "
    "Gimme Dunno Yall Aight Aint Argh Betcha Cmon Coulda Dang Finna Gotcha Hafta Haha Heres Imma Itd Itll Lotta Musta Mustnt "
    "Nuthin Oughta Outta Shoulda Thats Theres Tryna Whaddya Whatcha Whats Whos Woulda Comin Doin Gettin Goin Lookin Nothin "
    "Somethin Talkin"
).split()


@pytest.mark.parametrize(
    "show, orig, new",
    [
        ("Serial Experiments Lain", "Maam, we are going there right now.", "Masami, we are going there right now."),
        ("JUJUTSU KAISEN", "Maam, we are going there right now.", "Nanami, we are going there right now."),
    ],
)
def test_a_contraction_without_its_apostrophe_is_never_replaced_on_a_shipped_glossary(show, orig, new):
    g = shipped(show)
    assert not card_fit.name_only_fix(orig, new, g)
    assert not card_fit.fits_card(new, DUR, orig, name_gloss=g)
    assert repair.rejecting_guard(orig, new, "", DUR, g) == "fits_card"


@pytest.mark.parametrize(
    "heard, name",
    [
        ("Maam", "Masami"),
        ("Mightve", "Might"),
        ("Shouldve", "Shui"),
        ("Wouldof", "Wolfwood"),
        # the other spoken run-togethers: a word plus "ve"/"of", or a contraction ending the list has no entry for
        ("Couldntve", "Coulson"),
        ("Mustof", "Mustang"),
        ("Kindof", "Kindaichi"),
        ("Outof", "Otto"),
        ("Mightnt", "Might"),
        ("Whatre", "Whatley"),
        ("Therell", "Thorell"),
        ("Needd", "Neddy"),
        # two endings on one word, and a leading "'t" whose apostrophe is not part of the word
        ("Mightntve", "Might"),
        ("Mightntof", "Mahito"),
        ("Twould", "Touden"),
        ("Twere", "Twelve"),
    ],
)
def test_a_spoken_form_is_never_a_misheard_name(heard, name):
    g = glossary.load_dict({"names": [name]})
    assert not card_fit.name_only_fix(f"Yes, {heard} go there.", f"Yes, {name} go there.", g)


def _replaceable(entries):
    """The spellings of the word-list ``entries``, with and without apostrophes, that the exception would replace."""
    forms = (f for e in entries for f in (e, e.replace("'", "")))
    return [f for f in forms if card_fit._may_be_mangled(f[0].upper() + f[1:])]


def test_no_apostrophe_entry_is_ever_replaced():
    assert _replaceable(APOSTROPHE_ENTRIES) == []


def test_no_apostrophe_entry_of_the_installed_word_list_is_ever_replaced(monkeypatch):
    try:
        with open(INSTALLED_LIST, encoding="utf-8", errors="ignore") as f:
            listed = [line.strip() for line in f if line.strip()]
    except OSError:
        pytest.skip(f"no word list at {INSTALLED_LIST}")
    monkeypatch.setattr(glossary, "WORDLIST_PATH", INSTALLED_LIST)
    monkeypatch.setattr(glossary, "_WORDS", None)  # the whole installed list, not the fixture's
    assert _replaceable([e for e in listed if "'" in e]) == []


def test_no_contraction_is_ever_replaced_by_any_shipped_name(monkeypatch):
    # Every form of a contraction asks for the same name positions, and working them out walks the whole glossary: do it once
    # per sentence and glossary. _name_positions is pure, so the answers are the ones it would have given.
    positions, real = {}, card_fit._name_positions

    def once(words, gloss):
        key = tuple(words)
        if key not in positions:
            positions[key] = real(words, gloss)
        return positions[key]

    monkeypatch.setattr(card_fit, "_name_positions", once)
    spoken = [*CONTRACTIONS, *(c.replace("'", "") for c in CONTRACTIONS)]
    forms = {f for c in spoken for f in (c, c[0].upper() + c[1:], c.replace("'", "\u2019"))}
    admitted = []
    for path in glob.glob(os.path.join(SHIPPED, "*.json")):
        g = glossary.load(path)
        positions.clear()  # the answers belong to one glossary
        names = {w for term in repair._glossary_terms(g).split(", ") for w in term.split()}
        names |= {w for n in g["names"] for w in n.split()}
        for name in names:
            for form in forms:
                if card_fit.name_only_fix(f"Yes, {form} go there.", f"Yes, {name} go there.", g):
                    admitted.append((os.path.basename(path), form, name))
    assert admitted == []


@pytest.mark.parametrize("orig", ["We met Kinemon here.", "We met Kin'emin here."])
def test_a_name_with_an_apostrophe_is_still_admitted(orig):
    assert card_fit.name_only_fix(orig, "We met Kin'emon here.", glossary.load_dict({"names": ["Kin'emon"]}))


def test_a_phrase_of_ordinary_words_is_not_a_name(monkeypatch):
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


def test_accept_with_a_vanished_glossary_falls_back_to_the_full_profile(monkeypatch):
    monkeypatch.setattr(decisions, "show_for", lambda *a, **k: "No Such Show")
    assert review_apply._accept_glossary("/nowhere/ep", "accept") is None


def test_a_human_wording_does_not_run_the_name_check(monkeypatch):
    monkeypatch.setattr(card_fit, "name_only_fix", lambda *a: pytest.fail("not needed"))
    assert card_fit.fits_card(FIXED, DUR, ORIG, allow_over_cps=True, name_gloss=gl())


@pytest.mark.parametrize("raw", ["0", "-1", "1.5", "nan", "inf", "high", ""])
def test_an_unusable_phonetic_floor_falls_back_and_says_so(raw, capsys):
    assert card_fit._phonetic_min(raw) == 0.75
    assert "REPAIR_PHONETIC_MIN" in capsys.readouterr().out


@pytest.mark.parametrize("raw, want", [(None, 0.75), ("0.9", 0.9), ("1", 1.0)])
def test_a_usable_phonetic_floor_is_taken(raw, want, capsys):
    assert math.isclose(card_fit._phonetic_min(raw), want)
    assert capsys.readouterr().out == ""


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


def test_a_multi_word_name_of_ordinary_words_counts_as_seen_when_all_its_words_were():
    g = big("Devil Fruit", "Vivi")
    seen = repair.seen_words(["the devil", "a fruit"])
    assert offered(repair.build_prompt("we lost it", "", g, seen=seen))[0] == "Devil Fruit"
    assert offered(repair.build_prompt("we lost it", "", g, seen=repair.seen_words(["the devil"])))[0] != "Devil Fruit"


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
