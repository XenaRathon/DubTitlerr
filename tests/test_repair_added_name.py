"""A repair may not bring in a glossary name the ASR line gives no audio evidence for (#174). No network.

The lines are real ones from name-level scoring runs; the references are the captions those runs were gated against."""

import pytest

import glossary
import repair

NAMES = ["Garp", "Maki", "Waka", "Haijima", "Vulcan", "Licht", "Yani", "Elbaph", "Shinra", "Shinmon", "Zoro", "Oimo", "Law"]


def gl():
    return glossary.load_dict({"names": NAMES, "phrases": ["Nico Robin", "Roronoa Zoro"]})


def guard(orig, new, ref=""):
    return repair.rejecting_guard(orig, new, ref, 8.0, gl())


@pytest.mark.parametrize(
    "orig, new, ref",
    [
        # an ordinary word turned into a name
        ("Queens this crap again speaking of crap", "Queens, this Garp again? Speaking of Garp.", "Wait for me, hotties!"),
        # a different character, unlike what was heard, and the reference names someone else
        ("Hey, where's Wakka?", "Hey, where's Maki?", "Hey. Where's Waka?"),
        (
            "Leaked in Vulcan, I want you to focus on finding that monster's core.",
            "Haijima, I want you to focus on finding that monster's core.",
            "Licht and Vulcan, I want you to focus on finding that monster's core.",
        ),
        # one vouched name for another that sounds close, and the reference names neither
        ("Shinra, wait up!", "Shinmon, wait up!", "Wait for me!"),
        # a name said by nobody: pure insertion, with and without a reference that has it
        ("Come here for a minute.", "Shinra, come here for a minute.", ""),
        ("Come here for a minute.", "Shinra, come here for a minute.", "Shinra, come here."),
        ("I'm here.", "Nico Robin, I'm here.", ""),
        # an inserted name that is also an English word
        ("Get back here now.", "Get back here now, Law.", ""),
    ],
)
def test_unsupported_name_is_refused(orig, new, ref):
    assert guard(orig, new, ref) == "added_name"


@pytest.mark.parametrize(
    "orig, new, ref",
    [
        ("Hello, Yanni? Hi!", "Hello, Yani? Hi!", "Sis?"),
        ("Though they expected a warm welcome in Elbath,", "Though they expected a warm welcome in Elbaph,", ""),
        ("It was definitely Sheenra!", "It was definitely Shinra!", ""),
        ("Captain Sheemon posed for this thing?", "Captain Shinmon posed for this thing?", "I'm surprised."),
        ("Sheenra's room is over there.", "Shinra's room is over there.", ""),
        # the reference carries the name and the line has a misheard word in its place
        ("I saw Oimo at the gate.", "I saw Zoro at the gate.", "I saw Zoro by the gate."),
        # a re-spacing of what was already there
        ("We met Shin ra at the gate.", "We met Shinra at the gate.", ""),
        # the name was already in the line
        ("zoro come here", "Zoro, come here.", ""),
    ],
)
def test_supported_name_is_admitted(orig, new, ref):
    assert guard(orig, new, ref) is None


def test_missing_jellyfish_still_refuses_an_insertion(monkeypatch):
    monkeypatch.setattr(glossary, "jellyfish", None)
    assert guard("Come here for a minute.", "Shinra, come here for a minute.") == "added_name"


def test_completing_a_name_is_left_to_the_name_part_guard(monkeypatch):
    assert guard("Zoro is waiting for us at the old gate.", "Roronoa Zoro is waiting for us at the old gate.") == "name_part"
    monkeypatch.setenv("REPAIR_KEEP_NAME_PARTS", "0")
    assert guard("Zoro is waiting for us at the old gate.", "Roronoa Zoro is waiting for us at the old gate.") is None


@pytest.mark.parametrize(
    "orig, new",
    [
        ("Hey, Wakka understands everything.", "Hey, Maki understands everything!!"),
        ("I saw the crap yesterdays.", "I saw a Garp yesterday."),
    ],
)
def test_rewritten_neighbours_do_not_make_an_unlike_name_sound_right(orig, new):
    assert repair.adds_unheard_name(orig, new, "a reference without it", gl())


def test_a_full_name_heard_as_one_word_is_supported():
    assert not repair.adds_unheard_name("I met Nikorobin at the gate.", "I met Nico Robin at the gate.", "", gl())


def test_a_shared_surname_does_not_let_one_full_name_become_another():
    g = glossary.load_dict({"names": ["Luffy"], "phrases": ["Monkey D. Luffy", "Monkey D. Garp"]})
    orig, new = "Monkey D. Luffy is waiting at the gate.", "Monkey D. Garp is waiting at the gate."
    assert repair.rejecting_guard(orig, new, "He is waiting at the gate.", 8.0, g) == "added_name"


@pytest.mark.parametrize(
    "orig, new",
    [
        ("Sheenra\u2019s room is over there.", "Shinra's room is over there."),
        ("Sheenra's room is over there.", "Shinra\u2019s room is over there."),
        ("Sheenra\u2019s room is over there.", "Shinra\u2019s room is over there."),
    ],
)
def test_a_curly_apostrophe_does_not_hide_the_word_the_name_replaces(orig, new):
    assert guard(orig, new) is None


@pytest.mark.parametrize(
    "new",
    [
        "Shinra\u2019s here for a minute.",
        "Come here for a minute, Shinra.\u2019",
        "Come here for a minute\u2014Shinra.",
        "Come here for a minute...Shinra.",
        "Come here for a minute, 'Shinra'.",
        "Come here for a minute, \u2018Shinra.\u2019",
    ],
)
def test_punctuation_does_not_hide_an_added_name(new):
    assert repair.adds_unheard_name("Come here for a minute.", new, "", gl())


@pytest.mark.parametrize(
    "name, orig, new",
    [
        ("U.A.", "Boy came in.", "A boy came in."),
        ("A.I.", "Think so.", "I think so."),
        ("No.6", "Way out.", "No way out."),
    ],
)
def test_the_pieces_of_a_dotted_name_are_not_names(name, orig, new):
    assert not repair.adds_unheard_name(orig, new, "", glossary.load_dict({"names": [name]}))


def test_a_one_letter_name_is_still_a_name():
    assert repair.adds_unheard_name("Come here.", "L, come here.", "", glossary.load_dict({"names": ["L"]}))
