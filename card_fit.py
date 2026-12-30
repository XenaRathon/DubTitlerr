"""The single card-fit check shared by repair.py and the read-only review path."""

import os
import re

import glossary
import reflow

PHONETIC_MIN = float(os.environ.get("REPAIR_PHONETIC_MIN", "0.75"))  # how alike a misheard word and a name must sound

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


def name_only_fix(orig, new, gloss):
    """True when the ONLY difference between ``orig`` and ``new`` is misheard words corrected to a glossary name (#452).

    Strict on purpose, because it lifts the reading-speed limit: the same number of words, identical punctuation, spacing and
    possessive endings, and every changed word is (a) part of a whole glossary entry written in ``new`` as the glossary spells
    it, (b) sounding like the word it replaces, and (c) replacing neither a known name nor an ordinary word ('hero' is not a
    misheard 'Gero'). Without jellyfish or the word list those cannot be judged, so nothing qualifies."""
    if glossary.jellyfish is None or glossary.wordlist_status() == "missing":
        return False
    old, old_rest = _split(orig)
    fresh, new_rest = _split(new)
    if len(old) != len(fresh) or old_rest != new_rest:
        return False
    changed = [i for i, (a, b) in enumerate(zip(old, fresh, strict=True)) if a != b]
    if not changed:
        return False
    entries = list(gloss["names"]) + list(gloss["token_fixes"].values())
    phrases = list(gloss["phrases"]) + list(gloss["phrase_fixes"].values())
    names, covered = set(), set()
    for entry in entries + phrases:
        parts = _split(entry)[0]
        # A listed name counts even when it is also an English word. A mined phrase is a name when one of its words is not
        # English, and then all of it is ('Robin' in 'Nico Robin'); 'Devil Fruit' is not.
        own = {p.lower() for p in parts if entry in entries or not glossary.is_english(p)}
        names |= own
        for at in range(len(fresh) - len(parts) + 1):
            if own and fresh[at : at + len(parts)] == parts:
                covered.update(range(at, at + len(parts)))
    similarity = glossary.jellyfish.jaro_winkler_similarity
    return all(
        i in covered
        and old[i].lower() not in names
        and not glossary.is_ordinary_word(old[i])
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
        name_gloss is not None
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
