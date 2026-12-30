"""The single card-fit check shared by repair.py and the read-only review path."""

import functools
import math
import os
import re

import glossary
import reflow


def _phonetic_min(raw):
    """``REPAIR_PHONETIC_MIN`` as a similarity in (0, 1]; anything else falls back to the default, and says so."""
    if raw is None:
        return 0.75
    try:
        value = float(raw)
    except ValueError:
        value = math.nan
    if 0 < value <= 1:
        return value
    print(f"REPAIR_PHONETIC_MIN={raw!r} is not a number above 0 and up to 1: using the default 0.75", flush=True)
    return 0.75


PHONETIC_MIN = _phonetic_min(os.environ.get("REPAIR_PHONETIC_MIN"))  # how alike a misheard word and a name must sound

_WORD = re.compile(r"\w+(?:'\w+)*")
_POSSESSIVE = re.compile(r"'s$", re.IGNORECASE)


def _split(text):
    """([core of each word], [what surrounds them: the gaps plus each word's possessive ending])."""
    text = (text or "").replace("\u2019", "'")
    cores, rest, end = [], [], 0
    for m in _WORD.finditer(text):
        core = _POSSESSIVE.sub("", m.group())
        rest += [" ".join(text[end : m.start()].split()), m.group()[len(core) :]]
        cores.append(core)
        end = m.end()
    rest.append(" ".join(text[end:].split()))
    return cores, rest


# An English contraction's ending, for a word still carrying its apostrophe that the word list does not hold ("Luffy'd").
_CONTRACTION = re.compile(r"(?:n't|'(?:d|ll|ve|re|m|t|am|all|em))$", re.IGNORECASE)
# The same words heard without it, and the spoken "mightve"/"kindof": an ordinary word followed by these.
_SPOKEN_ENDINGS = ("ve", "of", "nt", "ll", "re", "d")
# Informal speech that a word list does not hold.
_INFORMAL = frozenset(
    "aight argh betcha cmon coulda dang dunno finna gimme gonna gotcha gotta hafta haha imma kinda lemme lotta musta nuthin "
    "oughta outta shoulda sorta tryna wanna whaddya whatcha woulda".split()
)


@functools.lru_cache(maxsize=4)
def _apostrophe_words(path):
    """The word list's entries that have an apostrophe, lowercased and without it ("ma'am" -> "maam"). ``glossary`` leaves
    these entries out of its own sets. Empty when the list cannot be read: the exception is off then anyway."""
    try:
        with open(path, encoding="utf-8", errors="ignore") as f:
            return frozenset(line.strip().lower().replace("'", "") for line in f if "'" in line)
    except OSError:
        return frozenset()


def _ordinary(word):
    """True when ``word`` is in the word list, comparing both sides without apostrophes."""
    bare = word.lower().replace("'", "")
    return glossary.is_english(bare) or bare in _apostrophe_words(glossary.WORDLIST_PATH)


def _spoken(word):
    """True when the lowercased ``word`` is an ordinary word as speech runs it: under one or more contraction endings
    ("mightntve", "kindof"), or behind the "t" of "'twas" and "'twould"."""
    if _ordinary(word) or (word.startswith("t") and _ordinary(word[1:])):
        return True
    return any(word.endswith(end) and _spoken(word[: -len(end)]) for end in _SPOKEN_ENDINGS)


def _may_be_mangled(word):
    """True when the replaced ``word`` can only be a misheard name: capitalised, long enough to judge, and neither an ordinary
    word, a contraction nor informal speech."""
    low = word.lower()
    return (
        word[0].isupper()
        and len(word) >= glossary.MIN_FUZZY_LEN
        and not _CONTRACTION.search(word)
        and low not in _INFORMAL
        and not (low.endswith("in") and _ordinary(low + "g"))  # a dropped g: "lookin'", "doin'"
        and not _spoken(low)
    )


def _name_positions(words, gloss):
    """The positions of ``words`` that hold a name, inside a whole glossary entry written as the glossary spells it.

    A one-word entry of ``names`` is a name even when it is also an English word ('Law'), if it is listed capitalised ('demon'
    is not). Everywhere else (phrases, hard-fix values, a word of a longer name) only a capitalised word that is not English
    counts: 'guinea pigs' is ordinary wording, and so is the 'Captain' of 'Captain Kuro'."""
    listed = list(gloss["names"])
    entries = listed + list(gloss["phrases"]) + list(gloss["token_fixes"].values()) + list(gloss["phrase_fixes"].values())
    found = set()
    for at_entry, entry in enumerate(entries):
        parts = _split(entry)[0]
        trusted = at_entry < len(listed) and len(parts) == 1
        eligible = [
            k
            for k, p in enumerate(parts)
            if p[0].isupper() and not _CONTRACTION.search(p) and (trusted or not glossary.is_english(p))
        ]
        for at in range(len(words) - len(parts) + 1):
            if words[at : at + len(parts)] == parts:
                found.update(at + k for k in eligible)
    return found, {p.lower() for entry in entries for p in _split(entry)[0]}


def name_only_fix(orig, new, gloss):
    """True when the ONLY difference between ``orig`` and ``new`` is misheard words corrected to a glossary name (#452).

    Strict on purpose, because it lifts the reading-speed limit, so anything in doubt is refused: the same number of words,
    identical punctuation, spacing and possessive endings, and every changed word (a) becomes a name (:func:`_name_positions`),
    (b) sounds like the word it replaces, and (c) replaces a word that is clearly a mangled name (:func:`_may_be_mangled`),
    not a name the glossary already knows. Without jellyfish or the word list those cannot be judged, so nothing qualifies."""
    if glossary.jellyfish is None or glossary.wordlist_status() == "missing":
        return False
    old, old_rest = _split(orig)
    fresh, new_rest = _split(new)
    if len(old) != len(fresh) or old_rest != new_rest:
        return False
    changed = [i for i, (a, b) in enumerate(zip(old, fresh, strict=True)) if a != b]
    if not changed:
        return False
    positions, known = _name_positions(fresh, gloss)
    similarity = glossary.jellyfish.jaro_winkler_similarity
    return all(
        i in positions
        and old[i].lower() not in known
        and _may_be_mangled(old[i])
        and ("'" not in old[i] or "'" in fresh[i])  # "o'er" is speech; "Kin'emin" for "Kin'emon" is a mangled name
        and similarity(old[i].lower(), fresh[i].lower()) >= PHONETIC_MIN
        for i in changed
    )


def fits_card(text, dur, orig=None, *, allow_over_cps=False, name_gloss=None):
    """Whether ``text`` can be DISPLAYED legally on a card lasting ``dur`` seconds (C4).

    Validates the candidate as it will actually be written: through the same
    ``reflow.wrap_balance`` + flatten normalisation generate.py uses, so the thing checked
    is the thing shipped. Per line, not total only -- a total-char check passes text that
    is visually invalid (an 85-char card wraps to two legal 42-char lines but is one
    character over the card ceiling; a 49-char card whose word boundaries fall badly wraps
    to a 44-char line), and that blind spot is exactly how the library-wide wrapping defect
    survived. Line lengths are integer character counts, so only cps needs EPS.

    ``allow_over_cps=True`` is for a human's own `correct`/`force` wording (#309): it may
    exceed MAX_CPS because a correction has to say what the audio says, while line length,
    line count and card character limits still apply. An original that already breaks
    those keeps the same non-worsening allowance on them that machine proposals get; only
    the cps dimension is dropped from the check. The default, and the only mode machine
    proposals and `accept` use, checks the whole profile including reading speed.

    ``name_gloss`` (the show's glossary) gives a machine proposal or an `accept` the same reading-speed waiver in one case:
    the card was already over MAX_CPS and ``text`` only corrects a name on it (#452, :func:`name_only_fix`)."""
    if (
        not allow_over_cps
        and name_gloss is not None
        and orig is not None
        and "over_cps" in reflow.layout_faults(reflow.wrap_balance(orig.replace("\n", " ")), dur)
        and name_only_fix(orig, text, name_gloss)
    ):
        allow_over_cps = True
    wrapped = reflow.wrap_balance((text or "").replace("\n", " "))
    if not reflow.layout_faults(wrapped, dur, check_cps=not allow_over_cps):
        return True
    if orig is None:
        return False
    # The card ALREADY breaks the profile -- ~28% of cards are over cps, and A2
    # deliberately does not retime for cps. Refusing every repair on those would refuse
    # to fix `Zorro`->`Zoro` on a dense line, which is the exact case repair exists to
    # serve. Accept a repair that worsens NO dimension; reject one that worsens any.
    # With allow_over_cps, reading speed is not a dimension: compare the other three.
    before = reflow.layout_metrics(reflow.wrap_balance((orig or "").replace("\n", " ")), dur)
    after = reflow.layout_metrics(wrapped, dur)
    if allow_over_cps:
        before, after = before[:3], after[:3]
    return all(a <= b + reflow.EPS for a, b in zip(after, before, strict=False))
