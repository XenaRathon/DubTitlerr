"""The single card-fit check shared by repair.py and the read-only review path."""

import reflow


def fits_card(text, dur, orig=None, *, allow_over_cps=False):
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
    proposals and `accept` use, checks the whole profile including reading speed."""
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
