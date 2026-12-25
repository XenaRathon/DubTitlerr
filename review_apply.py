#!/usr/bin/env python3
"""[S-5] Re-open an already-muxed episode so a human's verdicts reach the video.

[S-4] made a verdict change what the NEXT run of an episode ships. That leaves the whole
existing library carrying text a reviewer has since ruled on, muxed and stamped, with
nothing to re-trigger it. This module is that trigger.

WHAT AN ALREADY-MUXED EPISODE LOOKS LIKE ON DISK, and why it decides the whole design:
mux.py writes the stamp and then removes BOTH sidecars (mux.py:367-371); for a
signs-bearing mkv, dub_signs_merge.py:188 removes the srt earlier still. So a muxed
episode has conf.json and a stamp and NO subtitle sidecar at all -- the only remaining copy
of the shipped dialogue is inside the mkv. A write-back that tried to EDIT the existing srt
would therefore refuse every episode in the population it was written for.

So this does not edit; it re-opens. merge_pass.sh finds work by globbing for
`*.eng.dubtitles.srt`/`.ass` (merge_pass.sh:56), and with an srt present and no ass it
re-runs repair.py (merge_pass.sh:59) -- which consults the decision store and settles every
reviewed line. Writing a fresh srt from conf.json and dropping the stamp is exactly what
puts the episode back in that queue. Reproducing repair's output here would be both
redundant and a second place for the verdict logic to drift.

That is also why rebuilding from conf.json does not lose the LLM repairs: repair.py re-runs
immediately afterwards and re-derives them, applying the stored verdicts as it goes.

A stale `.ass` is REMOVED. mux.sub_source prefers it over the srt (mux.py:296-302) and
merge_pass only re-runs repair when no ass is present, so leaving one behind would re-mux
the old text and silently drop the verdict on the floor.

WHAT IT DOES NOT DO. No LLM call, no network, no re-judging: `repair.process()` would also
rebuild this srt, and would also be free to reach a different conclusion than the one the
human reviewed. An episode with no conf.json is refused by name -- tools/recover_dub_srt.py
is the tool for that case, and it reads the muxed track.

Env:
  DECISIONS_DIR  default /config/decisions   (see decisions.py)
  GLOSSARY_DIR   default /config/glossaries  (used only to resolve which show a path is in)
"""

import argparse
import json
import os
import tempfile

import card_split
import decisions
import reflow
from common import MEDIA_GID, MEDIA_UID, SIDECAR_MODE, STAMP_SUFFIX, log, read_stamp, read_words, ts_srt, write_pending

# The SAME fits_card repair.py applies, imported rather than reimplemented. Two writers of
# the shipped srt that disagreed about C1 would mean a `correct` refused on a re-run and
# applied by a sweep, and the drift would be invisible until an episode shipped an
# unreadable card. Importing costs a module load and buys the guarantee. card_split is the
# same guarantee for the split path: a correction split here and refused by repair.py's
# next run (or vice versa) is the identical drift, one card_split.find_legal_split call.
from repair import fits_card

CONF_SUFFIX = ".dubtitles.conf.json"
SRT_SUFFIX = ".eng.dubtitles.srt"
ASS_SUFFIX = ".eng.dubtitles.ass"


def _write_srt(path: str, rows: list, texts: list) -> None:
    """Atomic temp + os.replace, mirroring generate._atomic_write.

    Re-wrapped through reflow.wrap_balance, the same call repair.py's rebuild uses, so an
    UNCHANGED cue comes out byte-identical: conf.json stores text flattened, wrap_balance is
    deterministic, and the srt was written by that same call in the first place.

    Each entry in ``texts`` is either a plain string (one cue, ``rows[i]``'s own timing) or
    a 2-tuple of card_split's two piece-dicts (two cues) -- see apply_episode. conf.json is
    never touched either way; the split exists only in this write."""
    d = os.path.dirname(path) or "."
    fd, tmp = tempfile.mkstemp(dir=d, prefix=os.path.basename(path) + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            i = 0
            for c, t in zip(rows, texts, strict=False):
                pieces = t if isinstance(t, tuple) else ({"start": c["start"], "end": c["end"], "text": t},)
                for p in pieces:
                    i += 1
                    f.write(f"{i}\n{ts_srt(p['start'])} --> {ts_srt(p['end'])}\n{reflow.wrap_balance(p['text'])}\n\n")
        os.chmod(tmp, SIDECAR_MODE)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    try:
        os.chown(path, MEDIA_UID, MEDIA_GID)
    except OSError:
        pass  # non-root, or a filesystem without it


def apply_episode(stem: str, store: dict, apply: bool = False) -> dict:
    """Re-open this episode if any stored verdict names one of its lines. Dry-run unless
    ``apply``.

    "Names one of its lines" is matched on the ORIGINAL text only, which is all conf.json
    holds -- the proposal that was actually applied lives in the muxed track and is gone
    from disk. That is enough to decide ELIGIBILITY, and eligibility is all this decides:
    repair.py re-runs afterwards and applies the verdicts through the full pair key."""
    res = {"stem": stem, "changed": 0}
    try:
        rows = json.load(open(stem + CONF_SUFFIX, encoding="utf-8"))
    except (OSError, ValueError):
        res["error"] = "no conf.json"
        return res
    if not isinstance(rows, list):
        res["error"] = "conf.json is not a list of cards"
        return res

    # card_split's word-alignment path only; None on any episode with no usable sidecar,
    # which degrades every card to the proportional fallback, same as it always has.
    words_doc = read_words(stem)
    removals = decisions.removals_for(store, stem)
    removed_cards, unmatched_removals = decisions.match_removals_to_cards(removals, rows)
    out_rows, texts, changed, removed = [], [], 0, 0
    for index, c in enumerate(rows):
        orig = (c or {}).get("text", "")
        start, end = float(c.get("start", 0)), float(c.get("end", 0))
        # A Remove line verdict is scoped to this episode and one line occurrence; matching
        # requires normalised text equal, start within 0.25 s, and exactly one candidate.
        if index in removed_cards:
            removed += 1
            changed += 1
            continue
        want = orig
        ruled = decisions.for_orig(store, orig) if orig else []
        if ruled:
            changed += 1
            # `corrected_text`, not the first `correct` in file order: `record` replaces
            # per (orig, proposed) pair, so one orig legitimately holds two corrections
            # made against different proposals and the LATER one is the human's current
            # wording (decisions.py:184). Picking by list order shipped whichever was
            # written first, and disagreed with repair.py about which human decision is
            # authoritative -- the drift this module exists to avoid.
            human = decisions.corrected_text(store, orig) or ""
            # C1: card timing is immutable, for a human too. repair.py refuses an
            # unrenderable `correct` and queues the refusal; here the ASR text simply
            # stands, and repair.py re-records the refusal on its next pass -- UNLESS a
            # legal split exists, in which case both writers must agree it does.
            if human and fits_card(human, end - start, orig):
                want = human
            elif human:
                split = card_split.find_legal_split(human, start, end, card_split.card_words(words_doc, start, end))
                if split is not None:
                    want = split
        out_rows.append(c)
        texts.append(want)

    res["cards"] = len(rows)
    res["changed"] = changed
    res["removed"] = removed
    res["removals_unmatched"] = len(unmatched_removals)
    if unmatched_removals:
        res["warning"] = (
            f"{len(unmatched_removals)} saved line removal(s) matched no card in this episode;"
            " the line may have changed and needs a decision again"
        )
    if rows and not out_rows:
        # A zero-byte .srt is not a deliverable: signs/mux expect dialogue cues, and an empty
        # sidecar makes the episode look successfully assembled with nothing in it. Refuse
        # before touching the sidecar or dropping the stamp so the episode stays as shipped.
        res["error"] = "removing every card would leave the episode with no subtitle; refused"
        return res
    if not changed or not apply:
        return res

    _write_srt(stem + SRT_SUFFIX, out_rows, texts)
    # The stale .ass must go, or mux embeds it and ignores the srt just written -- and
    # merge_pass skips repair.py, so the verdict never reaches the video. Silent, because
    # every other part of the run still reports success.
    try:
        os.remove(stem + ASS_SUFFIX)
        res["ass_dropped"] = True
    except OSError:
        pass
    # Marker then stamp: the marker binds the video the OLD stamp described, or an already-present
    # marker when the stamp is gone (never a freshly statted replacement), and is written before
    # the stamp is dropped. mux writes the new stamp first and clears the marker after it.
    stamp = stem + STAMP_SUFFIX
    write_pending(stem, stamp=read_stamp(stamp))
    # Stamp LAST, and only once the sidecar and marker are on disk. mux.py treats a valid stamp as its
    # only skip guard, so dropping it is what re-opens the episode; dropping it earlier would leave a
    # window with no stamp AND no sidecar, which merge_pass cannot even find.
    if os.path.exists(stamp):
        os.remove(stamp)
        res["stamp_dropped"] = True
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(description="Apply stored human repair decisions to already-generated episodes.")
    ap.add_argument("target", help="an episode stem, or a directory to sweep")
    ap.add_argument("--apply", action="store_true", help="write changes (default: dry run)")
    a = ap.parse_args(argv)

    stems = [a.target] if os.path.exists(a.target + CONF_SUFFIX) else _walk(a.target)
    # Resolved PER EPISODE, cached per show. Resolving once from the first episode found is
    # wrong the moment a sweep spans two shows -- and wrong in silence, because episodes
    # checked against another show's store report 0 changed, which reads exactly like
    # "nothing to fix". A sweep of a whole library is the expected use, not an edge case.
    stores: dict = {}
    changed_eps, refused, unresolved_shows = 0, 0, set()
    for stem in stems:
        show_key = os.path.dirname(stem)
        if show_key not in stores:
            stores[show_key] = decisions.decisions_for(stem)
        store, show = stores[show_key]
        if not show:
            # An empty store and an unresolvable show produce the same "0 changed" output.
            # Only one of them is good news, so they must not look alike.
            if show_key not in unresolved_shows:
                unresolved_shows.add(show_key)
                log(f"  WARNING: no decision store resolves for {show_key or stem} — check GLOSSARY_DIR/DECISIONS_DIR")
        res = apply_episode(stem, store, apply=a.apply)
        if res.get("error"):
            refused += 1
            log(f"  REFUSED {os.path.basename(stem)}: {res['error']}")
            continue
        if res["changed"]:
            changed_eps += 1
            log(f"  {'APPLIED' if a.apply else 'PLAN'} {os.path.basename(stem)}  {res['changed']} card(s)")
    log(
        json.dumps(
            {
                "episodes": len(stems),
                "changed": changed_eps,
                "refused": refused,
                "unresolved_shows": len(unresolved_shows),
                "written": a.apply,
            }
        )
    )
    return 0


def _walk(root: str) -> list:
    out = []
    for dp, _dns, fs in os.walk(root):
        out += [os.path.join(dp, f[: -len(CONF_SUFFIX)]) for f in fs if f.endswith(CONF_SUFFIX)]
    return sorted(out)


if __name__ == "__main__":
    raise SystemExit(main())
