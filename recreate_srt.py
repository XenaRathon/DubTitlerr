#!/usr/bin/env python3
"""Rebuild <stem>.eng.dubtitles.srt from <stem>.dubtitles.conf.json — used when the
srt was already consumed by a (buggy) assemble and we want to re-assemble without
re-transcribing. Pass conf.json paths as args.  Built with help of Claude (Anthropic)."""

import json
import os
import sys

import common
import reflow
from common import STAMP_SUFFIX, ts_srt, write_pending

CONF_SUFFIX = ".dubtitles.conf.json"


def recreate(conf: str) -> str | None:
    """Rebuild one srt from its conf.json. Returns the srt path, or None if it already
    exists. Split out of the argv loop so the wrap below is testable: importing this
    module used to execute the loop against pytest's own sys.argv."""
    stem = common.media_path(conf)[: -len(CONF_SUFFIX)]
    srt = common.out_path(stem + ".eng.dubtitles.srt")
    if os.path.exists(srt):
        return None
    # Prefer the OUTPUT_ROOT conf: a legacy raw conf beside the video is kept (never silently deleted), but once a
    # newer mirrored conf exists it is the record of truth. Fall back to the passed/raw path only when no mirror copy exists.
    conf_path = common.out_path(stem + CONF_SUFFIX)
    if not os.path.exists(conf_path):
        if os.path.exists(conf):
            conf_path = conf
        elif os.path.exists(stem + CONF_SUFFIX):
            conf_path = stem + CONF_SUFFIX  # pre-OUTPUT_ROOT conf left beside the video
    d = json.load(open(conf_path))
    # conf.json stores text FLATTENED (generate.py replaces '\n' with ' '), so re-wrap
    # here -- same defect, same fix as repair.py's srt rewrite. Without it every episode
    # recreated this way ships as unwrapped single lines.
    srt = common.out_for(stem + ".eng.dubtitles.srt")

    def render(f):
        for i, c in enumerate(d, 1):
            f.write(f"{i}\n{ts_srt(c['start'])} --> {ts_srt(c['end'])}\n{reflow.wrap_balance(c['text'])}\n\n")

    common.atomic_write(srt, render)
    return srt


def _keep_as_backup(path: str) -> None:
    bak, n = path + ".bak", 0
    while os.path.lexists(bak):
        n += 1
        bak = f"{path}.bak.{n}"
    os.rename(path, bak)
    common.log(f"  NOTE: kept the older {os.path.basename(path)} as {os.path.basename(bak)}")


def queue_for_delivery(stem: str, srt: str) -> bool:
    """Make the next merge pass deliver a just-rebuilt ``srt``: bind a pending marker to the video, then drop the stamp.
    For the standalone tools only; reopen_for_signs does its own. False (stamp kept) when there is no video or no marker.

    An older .ass, which mux would prefer over ``srt``, and the file the stamp says was delivered are kept as .bak."""
    video = common.find_video(stem)
    if video is None or not write_pending(stem, video=video):
        common.log(f"  WARNING: {os.path.basename(srt)} is written but NOT queued for delivery (no video or no marker)")
        return False
    stamp = stem + STAMP_SUFFIX
    delivered = common.recorded_sidecar_path(stem, common.read_stamp(stamp))
    older = [common.out_path(stem + ".eng.dubtitles.ass"), stem + ".eng.dubtitles.ass", delivered]
    for path in dict.fromkeys(p for p in older if p and p != srt):
        if os.path.exists(path):
            _keep_as_backup(path)
    if os.path.exists(stamp):
        os.remove(stamp)  # last: until here a failure leaves the old delivery on record
    return True


def main(confs: list[str]) -> None:
    for conf in confs:
        out = recreate(conf)
        if out:
            print("recreated", os.path.basename(out))
            queue_for_delivery(common.media_path(conf)[: -len(CONF_SUFFIX)], out)


if __name__ == "__main__":
    main(sys.argv[1:])
