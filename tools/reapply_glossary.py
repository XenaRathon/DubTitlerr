#!/usr/bin/env python3
"""Re-apply the CURRENT glossary to episodes that were already generated and muxed.

Why this exists
---------------
``glossary.correct()`` runs at generation time (``generate.py:636``) and, for repaired
cards only, inside ``repair.py``. Nothing re-applies a glossary to an episode that is
already finished. So a ``hard_fixes`` entry added today reaches only work done after it
-- 112 ``hockey``-for-``Haki`` mishears sat in already-stamped One Pace episodes with no
path to fix them short of re-transcribing the season.

This tool closes that gap by rebuilding the subtitle from the surviving
``.dubtitles.conf.json``, which is the pipeline's own record of every card. No GPU, no
LLM, no re-transcription.

What it CANNOT do, and why
--------------------------
Card boundaries are fixed. ``conf.json`` stores ``word_probs`` -- a list of floats -- not
the word list with timings, so ``reflow()`` and ``punctuation.restore()`` cannot be
re-run from it. Both operate on the word list BEFORE cards are split (see
``docs/superpowers/specs/2026-08-20-punctuation-restoration-design.md``: "Splitting must
be DOWNSTREAM of the fix"). Anything that changes how text is DIVIDED needs a full
regenerate; this tool only changes what the text SAYS.

Flow per episode
----------------
1. read ``<stem>.dubtitles.conf.json``
2. ``glossary.correct()`` every card
3. if nothing changed -> leave the episode completely untouched
4. ``--apply``: rewrite conf.json, render ``<stem>.eng.dubtitles.srt``, drop the
   ``.dubtitles.done`` stamp

Step 4 stops there on purpose. Dropping the stamp with a sidecar present is exactly the
state ``merge_pass.sh`` is built to consume: it assembles signs into a ``.ass`` and
re-muxes, replacing the old Dubtitles track and writing a fresh stamp. ``generate.py``
skips episodes that already have a sidecar, so the re-transcribe path is not triggered.
Reusing that machinery beats reimplementing mux here.

Usage
-----
    reapply_glossary.py <dir-or-conf.json> [...]         # dry run, reports the diff
    reapply_glossary.py --apply <dir-or-conf.json> [...]
    reapply_glossary.py --show-lines 40 <dir>            # more sample diffs

Env: GLOSSARY_DIR (same meaning as the rest of the pipeline).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import decisions  # noqa: E402
import glossary  # noqa: E402
import reflow  # noqa: E402
from common import (  # noqa: E402
    MEDIA_GID,
    MEDIA_UID,
    STAMP_SUFFIX,
    delivered_sidecar_paths,
    log,
    media_path,
    out_for,
    out_path,
    read_stamp,
    read_words,
    recorded_sidecar_path,
    remove_own_delivered_sidecar,
    ts_srt,
    write_pending,
)

CONF_SUFFIX = ".dubtitles.conf.json"
SRT_SUFFIX = ".eng.dubtitles.srt"
ASS_SUFFIX = ".eng.dubtitles.ass"
GLOSSARY_DIR = os.environ.get("GLOSSARY_DIR", "/config/glossaries")


def _vouched_path(path: str, stem: str, stamp: dict | None) -> bool:
    """True when the stamp owns this exact file (media or OUTPUT_ROOT spelling), including recorded bytes if hashed."""
    recorded = recorded_sidecar_path(stem, stamp)
    if recorded is None:
        return False
    accepted = {os.path.abspath(recorded), os.path.abspath(out_path(recorded))}
    if os.path.abspath(path) not in accepted:
        return False
    sha = stamp.get("sidecar_sha256") if isinstance(stamp, dict) else None
    if isinstance(sha, str) and sha:
        digest = hashlib.sha256()
        try:
            with open(path, "rb") as f:
                for chunk in iter(lambda: f.read(1 << 20), b""):
                    digest.update(chunk)
        except OSError:
            return False
        return digest.hexdigest() == sha
    matches = delivered_sidecar_paths(stem, stamp)
    if matches:
        if any(os.path.abspath(candidate) == os.path.abspath(path) for candidate in matches):
            return True
        try:
            with open(path, "rb") as f:
                candidate_bytes = f.read()
            with open(matches[0], "rb") as f:
                delivered_bytes = f.read()
        except OSError:
            return False
        return candidate_bytes == delivered_bytes
    try:
        st = os.stat(path)
    except OSError:
        return False
    return stamp.get("sidecar_size") == st.st_size and stamp.get("sidecar_mtime") == st.st_mtime


def show_for(stem: str) -> str:
    """The show whose glossary owns `stem`, walking ancestors for a matching <Show>.json.

    `decisions.show_for` is the pipeline's show identity: it finds a show with or without a
    Season NN folder (or an extra Arc folder) instead of assuming exactly two levels. Empty
    string when no ancestor has a glossary."""
    return decisions.show_for(stem, GLOSSARY_DIR)


def glossary_for(stem: str) -> dict:
    """Load the glossary for the show that owns `stem`; an unresolved lookup is reported."""
    show = show_for(stem)
    if not show:
        log(f"reapply_glossary: no glossary for {os.path.basename(stem)} under {GLOSSARY_DIR}")
        return glossary.load("")
    return glossary.load(os.path.join(GLOSSARY_DIR, show + ".json"))


def find_confs(target: str) -> list[str]:
    """A conf.json path, or every conf.json under a directory, sorted (media tree and OUTPUT_ROOT mirror)."""
    if os.path.isfile(target):
        return [media_path(target)]
    target = media_path(target)
    found = set()
    for walk_root in dict.fromkeys((target, out_path(target))):
        if not os.path.isdir(walk_root):
            continue
        for dp, _, fns in os.walk(walk_root):
            found.update(media_path(os.path.join(dp, f)) for f in fns if f.endswith(CONF_SUFFIX))
    return sorted(found)


def render_srt(cards: list[dict]) -> str:
    """Same shape generate.py writes: 1-based index, HH:MM:SS,mmm timestamps, wrapped text, blank line."""
    parts = []
    for c in cards:
        text = glossary.strip_override_syntax(c["text"])
        if not text.strip():
            continue
        i = len(parts) + 1
        parts.append(f"{i}\n{ts_srt(c['start'])} --> {ts_srt(c['end'])}\n{reflow.wrap_balance(text)}\n\n")
    return "".join(parts)


def _chown(path: str) -> None:
    try:
        os.chown(path, MEDIA_UID, MEDIA_GID)
    except OSError:
        pass  # non-root, or a filesystem without it


def process(conf_path: str, apply: bool, samples: list) -> dict:
    stem = media_path(conf_path)[: -len(CONF_SUFFIX)]
    show = show_for(stem)
    gloss = glossary_for(stem)
    read_conf = out_path(stem + CONF_SUFFIX)
    if not os.path.exists(read_conf) and os.path.exists(stem + CONF_SUFFIX):
        read_conf = stem + CONF_SUFFIX
    try:
        cards = json.load(open(read_conf))
    except Exception as e:
        return {"stem": stem, "error": str(e)}

    changed_cards = 0
    total_edits = 0
    for c in cards:
        old = c.get("text", "")
        if not old:
            continue
        new, n = glossary.correct(old, gloss)
        if n and new != old:
            changed_cards += 1
            total_edits += n
            if len(samples) < 400:
                samples.append((os.path.basename(stem)[:38], old, new))
            c["text"] = new

    # Which tier this episode's glossary state puts it in. The correction above is
    # applied either way -- it is CPU-cheap and it improves the output -- but an episode
    # whose stored initial_prompt no longer matches is ALSO reported as needing the
    # decoder, so a partial text fix cannot quietly hide an out-of-date transcript.
    doc = read_words(stem)
    tier = glossary.stale_tier((doc or {}).get("initial_prompt"), gloss, show_for(stem))
    res = {
        "stem": stem,
        "cards": len(cards),
        "changed": changed_cards,
        "edits": total_edits,
        "tier": tier,
        "glossary": show or None,
    }
    if not changed_cards or not apply:
        return res

    # Write conf first: it is the record of truth. If we die between the two writes the
    # episode still has a valid stamp and its old muxed track -- consistent, just not yet
    # improved. The reverse order would leave a corrected sidecar next to a stale conf.
    conf_write = out_for(stem + CONF_SUFFIX)
    tmp = conf_write + ".tmp"
    with open(tmp, "w") as f:
        json.dump(cards, f)
    os.replace(tmp, conf_write)
    _chown(conf_write)

    srt = out_for(stem + SRT_SUFFIX)
    tmp = srt + ".tmp"
    with open(tmp, "w") as f:
        f.write(render_srt(cards))
    os.replace(tmp, srt)
    _chown(srt)

    # A stale .ass wins over the corrected srt in mux.sub_source (and merge_pass skips
    # repair while an ass exists), so it must leave that path or the glossary fix never lands.
    # Only a file the stamp vouches for may be deleted; a hand-edited/foreign one is kept as .bak.
    stamp = stem + STAMP_SUFFIX
    old_stamp = read_stamp(stamp)
    ass = out_path(stem + ASS_SUFFIX)
    if os.path.exists(ass):
        try:
            if _vouched_path(ass, stem, old_stamp):
                os.remove(ass)
            else:
                bak = ass + ".bak"
                n = 0
                while os.path.lexists(bak):
                    n += 1
                    bak = f"{ass}.bak.{n}"
                os.rename(ass, bak)
                log(f"  NOTE: kept the edited {os.path.basename(ass)} as {os.path.basename(bak)}")
                res["ass_backup"] = bak
            res["ass_dropped"] = True
        except OSError:
            pass

    # The marker binds the video the OLD stamp described, or an existing marker when the
    # stamp is gone; with no identity it writes nothing and the episode stays held. Write it,
    # then remove our own old delivered sidecar and drop the stamp LAST. mux.py treats a valid
    # stamp as its only skip guard, so dropping it is what re-opens the episode; the marker
    # proves the rebuilt sidecar is fresh work.
    write_pending(stem, stamp=old_stamp)
    if os.path.exists(stamp):
        os.remove(stamp)
        res["stamp_dropped"] = True
    # After the stamp drop: if removing the stamp fails the delivered sidecar stays guarded by the valid stamp;
    # once the stamp is gone mux._keep_foreign_subtitle still recognises the delivered copy bytes.
    remove_own_delivered_sidecar(stem, old_stamp)
    return res


def main() -> int:
    # __doc__ is None under `python -OO`; the tool must still run there.
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("targets", nargs="+", help="conf.json files, or directories to walk")
    ap.add_argument("--apply", action="store_true", help="write changes (default: dry run)")
    ap.add_argument("--show-lines", type=int, default=15, help="sample diffs to print")
    # Episode filenames are full of spaces, apostrophes and "!" — shell globbing them is
    # a quoting minefield, so selection is done here on the basename instead.
    ap.add_argument("--match", help="only episodes whose filename matches this regex")
    args = ap.parse_args()

    confs = []
    for t in args.targets:
        confs += find_confs(t)
    if args.match:
        pat = re.compile(args.match)
        confs = [p for p in confs if pat.search(os.path.basename(p))]
    if not confs:
        print("no conf.json found under:", ", ".join(args.targets))
        return 1

    samples: list = []
    results = [process(p, args.apply, samples) for p in confs]

    errs = [r for r in results if r.get("error")]
    ok = [r for r in results if not r.get("error")]
    touched = [r for r in ok if r["changed"]]

    print(f"{'APPLIED' if args.apply else 'DRY RUN'} — {len(ok)} episode(s)")
    print(f"  episodes with changes : {len(touched)}")
    print(f"  cards changed         : {sum(r['changed'] for r in ok)}")
    print(f"  total edits           : {sum(r['edits'] for r in ok)}")
    print(f"  cards scanned         : {sum(r['cards'] for r in ok)}")
    stale = [r for r in ok if r.get("tier") == "transcribe"]
    print(f"  transcription-stale   : {len(stale)}   (initial_prompt changed -> needs the GPU)")
    if args.apply:
        print(f"  stamps dropped        : {sum(1 for r in ok if r.get('stamp_dropped'))}   (merge_pass will re-mux these)")
    for r in errs:
        print("  ERROR", os.path.basename(r["stem"])[:50], r["error"])

    if touched:
        print("\nper episode:")
        for r in sorted(touched, key=lambda x: -x["edits"]):
            print(f"  {os.path.basename(r['stem'])[:52]:<54} {r['edits']:>3} edit(s) in {r['changed']} card(s)")
    if samples:
        print(f"\nsample diffs (first {min(args.show_lines, len(samples))} of {len(samples)}):")
        for ep, old, new in samples[: args.show_lines]:
            print(f"  [{ep}]")
            print(f"    -  {old}")
            print(f"    +  {new}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
