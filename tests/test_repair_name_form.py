"""A repair of a misheard word takes the listed name form that was said, not a sibling or a doubled one (#482). No network.

Every name and line here is invented."""

import pytest

import glossary
import repair

# 'Mire'/'Mireko' and 'Reli'/'Nrel' are sibling forms; 'Tovi' is what a two-part call gets doubled into.
NAMES = ["Mire", "Mireko", "Tovi", "Reli", "Nrel", "Tovi Tovi Brack"]

# A reference that names nobody: the everyday case, and the one where no other guard steps in.
UNNAMING = "What an awful day."
needs_jellyfish = pytest.mark.skipif(glossary.jellyfish is None, reason="sound comparison needs jellyfish")


def guard(orig, new, ref=""):
    return repair.rejecting_guard(orig, new, ref, 8.0, glossary.load_dict({"names": NAMES}))


@needs_jellyfish
@pytest.mark.parametrize(
    "orig, new",
    [
        ("Mirei-chan had a bad day.", "Mireko had a bad day."),
        ("Mirei-chan hates the rain.", "Mireko-chan hates the rain."),
    ],
)
def test_sibling_of_the_said_name_is_refused(orig, new):
    assert guard(orig, new, UNNAMING) == "added_name"


@pytest.mark.parametrize(
    "orig, new",
    [
        ("Is the shop open today, Tovin Tov?", "Is the shop open today, Tovi Tovi?"),
        ("Is the shop open today, Tovi Tov?", "Is the shop open today, Tovi Tovi?"),
    ],
)
def test_two_different_words_doubled_into_one_name_are_refused(orig, new):
    assert guard(orig, new) == "added_name"


@pytest.mark.parametrize(
    "orig, new, ref",
    [
        # the correct form of the same misheard word
        ("Mirei-chan had a bad day.", "Mire-chan had a bad day.", ""),
        ("Mirei-chan hates the rain.", "Mire-chan hates the rain.", ""),
        # a mishearing that does sound like the longer sibling
        ("We saw Mireco there.", "We saw Mireko there.", ""),
        # two parts of one name: the rival of the second is already used for the first
        ("Wait for me, Relin Rel!", "Wait for me, Reli Nrel!", ""),
        # the reference names the form, so it decides
        ("Mirei-chan had a bad day.", "Mireko had a bad day.", "Mireko had an awful day."),
        ("Is it you, Tovin Tov?", "Is it you, Tovi Tovi?", "Tovi Tovi, is that you?"),
        # a name called twice
        ("Tovin, Tov, wake up.", "Tovi, Tovi, wake up.", ""),
        # a listed name that itself holds the same word twice
        ("Tovin Tovi Brack is here.", "Tovi Tovi Brack is here.", UNNAMING),
        ("Tovin Tov Brack is here.", "Tovi Tovi Brack is here.", UNNAMING),
        # a name the line already said twice
        ("Run, Tovi Tovi.", "Run, Tovi Tovi!", ""),
    ],
)
def test_correct_name_repair_still_applies(orig, new, ref):
    assert guard(orig, new, ref) is None
