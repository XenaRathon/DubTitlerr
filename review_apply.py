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
`*.eng.dubtitles.srt`/`.ass`, and with an srt present and no ass it re-runs repair.py --
which consults the decision store and resolves every line this episode's own queue has
resolved to its human outcome (the newest dated own ruling that applies, whether
line-specific or episode-wide; a line-specific ruling only breaks an exact tie, and an
episode-scoped ruling without a line start covers every occurrence in that episode; for
older rulings with no episode only the pair named by this episode's resolved queue entry),
independent of the model's new proposed wording. Writing a fresh srt from conf.json and dropping the stamp is
exactly what puts the episode back in that queue. Reproducing repair's output here would be
both redundant and a second place for the verdict logic to drift.

That is also why rebuilding from conf.json does not lose the LLM repairs or the human
rulings: repair.py re-runs immediately afterwards, re-derives the machine repairs, ships the
stored human outcome in the episode whose queue resolved the line, and records any
unwelcome new proposal as `verdict_stale_proposal` for review instead of letting it ship.
A ruling scoped to another episode never reaches this one; see :func:`episode_store`.

A stale `.ass` is REMOVED. mux.sub_source prefers it over the srt (mux.py:296-302) and
merge_pass only re-runs repair when no ass is present, so leaving one behind would re-mux
the old text and silently drop the verdict on the floor.

WHAT IT DOES NOT DO. No LLM call, no network, no re-judging: `repair.process()` rebuilds
this srt afterwards, but in an episode whose own queue resolved the line the stored human
outcome decides it rather than the model's new proposal. An episode with no conf.json is
refused by name -- tools/recover_dub_srt.py is the tool for that case, and it reads the
muxed track.

Env:
  DECISIONS_DIR  default /config/decisions   (see decisions.py)
  GLOSSARY_DIR   default /config/glossaries  (used only to resolve which show a path is in)
"""

import argparse
import contextlib
import datetime
import fcntl
import functools
import hashlib
import json
import os
import re
import sys
import tempfile

import card_split
import common
import decisions
import glossary
import reflow
import review_requests
import review_webhooks
import unresolved
from card_fit import fits_card
from common import (
    MEDIA_GID,
    MEDIA_UID,
    SIDECAR_MODE,
    STAMP_SUFFIX,
    find_video,
    log,
    read_pending,
    read_stamp,
    read_words,
    ts_srt,
    write_pending,
)

# The SAME fits_card repair.py applies, imported from the shared card_fit module rather
# than reimplemented (or pulled from repair.py, whose model imports a read-only review page
# must not load). Two writers of the shipped srt that disagreed about C1 would mean a
# `correct` refused on a re-run and applied by a sweep, and the drift would be invisible
# until an episode shipped an unreadable card. Since #309 a human's own `correct`/`force`
# wording may exceed reading speed, while line length, line count, card characters and card
# timing still apply. card_split is the same guarantee for the split path.

CONF_SUFFIX = ".dubtitles.conf.json"
SRT_SUFFIX = ".eng.dubtitles.srt"
ASS_SUFFIX = ".eng.dubtitles.ass"
# Its own file, never the queue's lock: repair appends to the queue while holding this one.
LOCK_SUFFIX = ".dubtitles.episode.lock"


class EpisodeBusy(Exception):
    """Another writer holds this episode's lock."""


@contextlib.contextmanager
def episode_lock(stem: str, wait: bool = True):
    """Serialise the writers of one episode's subtitle: repair and Apply (#362).

    ``wait=False`` raises :class:`EpisodeBusy` instead of blocking. A lock file that cannot be
    opened or locked is logged and the writer proceeds unlocked, as ``unresolved.locked`` does."""
    fd = None
    try:
        path = common.out_for(stem + LOCK_SUFFIX)
        fd = os.open(path, os.O_CREAT | os.O_RDWR, SIDECAR_MODE)
        with contextlib.suppress(OSError):  # umask: the review server and the merge pass may be different users
            os.fchmod(fd, SIDECAR_MODE)
        with contextlib.suppress(OSError):
            os.fchown(fd, MEDIA_UID, MEDIA_GID)
        fcntl.flock(fd, fcntl.LOCK_EX if wait else fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        os.close(fd)
        raise EpisodeBusy(stem) from None
    except OSError as e:
        log(f"  WARNING: continuing without the episode lock for {os.path.basename(stem)} ({e})")
        if fd is not None:
            os.close(fd)
            fd = None
    try:
        yield
    finally:
        if fd is not None:
            os.close(fd)  # closing releases the lock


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
                    text = glossary.strip_override_syntax(p["text"])
                    f.write(f"{i}\n{ts_srt(p['start'])} --> {ts_srt(p['end'])}\n{reflow.wrap_balance(text)}\n\n")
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


def _library_roots(roots=None) -> list[str]:
    """The configured library roots (MERGE_ROOTS, else review_server.ROOTS, else the default)."""
    if roots is not None:
        raw = list(roots) if isinstance(roots, (list, tuple, set)) else [roots]
    else:
        env = os.environ.get("MERGE_ROOTS")
        if env is not None:
            raw = env.split(":")
        else:
            review_server = sys.modules.get("review_server")
            configured = getattr(review_server, "ROOTS", None) if review_server is not None else None
            raw = list(configured) if configured is not None else ["/data/Media/Anime Library"]
    return [os.fspath(root) for root in raw if isinstance(root, (str, os.PathLike)) and os.fspath(root)]


def _contained_roots(roots, path: str) -> str:
    """contain_under against the first configured root that contains ``path``."""
    candidates = [roots] if isinstance(roots, (str, os.PathLike)) else list(roots)
    if not candidates:
        raise ValueError("refusing a local path outside the library root")
    last_error = None
    for root in candidates:
        try:
            return common.contain_under(root, path)
        except ValueError as exc:
            last_error = exc
    raise last_error if last_error is not None else ValueError("refusing a local path outside the library root")


def waiting_state(stem: str, root: str | None = None) -> str:
    """Whether an already-applied episode is waiting for delivery, or why it is not.

    "waiting": a loose .srt, no completion stamp, no .ass, and its video is present and not
    newer than the subtitle. "not-waiting" means no loose .srt. "stamped" is delivered,
    "has-ass" is assembled (merge_pass uses the .ass rather than the .srt). "no-video" and
    "video-newer" mean the loose .srt does not demonstrably belong to the current video: its
    video is gone, or the video was replaced after the subtitle was written -- never apply
    that old subtitle to the new release.

    ``root`` is the library root; when omitted it is the configured MERGE_ROOTS (or
    review_server.ROOTS). Every path is resolved and contained inside it before use: a path
    escaping the library is refused with ValueError."""
    roots = _library_roots(root)
    safe_stem = _contained_roots(roots, stem)
    built = common.built_subtitle_paths(safe_stem)
    srt = next((p for p in built if p.endswith(SRT_SUFFIX) and os.path.exists(p)), None)
    if srt is None:
        return "not-waiting"
    if os.path.exists(safe_stem + STAMP_SUFFIX):
        return "stamped"
    # Only the writer-path .ass counts, matching merge_pass.sh's assemble check. A legacy raw .ass beside the video
    # must not hide a newer video from the age guard when the OUTPUT_ROOT .srt is the sidecar merge_pass would build.
    if os.path.exists(common.out_path(safe_stem + ASS_SUFFIX)):
        return "has-ass"
    video = find_video(safe_stem)
    if video is None:
        return "no-video"
    try:
        if os.path.getmtime(video) > os.path.getmtime(srt):
            return "video-newer"
    except OSError:
        return "no-video"
    return "waiting"


def queue_waiting(root: str, apply: bool = False, requests_dir: str | None = None) -> dict:
    """Queue a rebuild for every already-applied episode waiting under ``root``.

    Dry-run unless ``apply``. This is the pick-up for episodes whose Apply ran before Apply
    queued its own rebuild: they hold a loose .eng.dubtitles.srt, no stamp and no .ass, so
    neither the generate loop nor an unqueued merge pass finds them. It writes only run
    requests (review_requests.queue_rebuild); no subtitle, video or stamp is touched. An
    episode whose loose .srt does not belong to the current video (waiting_state
    "video-newer" or "no-video") is reported in ``stale`` and never queued. ``root`` is the
    library root that ANIME_ROOT and MERGE_ROOTS name.
    """
    res = {
        "waiting": 0,
        "queued": 0,
        "already": 0,
        "would_queue": [],
        "skipped": {},
        "stale": [],
        "errors": [],
    }
    root = common.media_path(root)
    stems = set()
    for walk_root in dict.fromkeys((root, common.out_path(root))):
        if not os.path.isdir(walk_root):
            continue
        for dp, _dns, fs in common.walk_library(walk_root, on_skip=common.report_skipped):
            for f in fs:
                if f.endswith(SRT_SUFFIX):
                    stems.add(common.media_path(os.path.join(dp, f[: -len(SRT_SUFFIX)])))
    for stem in sorted(stems):
        rel = os.path.relpath(stem, root).replace(os.sep, "/")
        try:
            state = waiting_state(stem, root)
        except ValueError as exc:
            res["errors"].append({"stem": rel, "error": str(exc)})
            continue
        if state != "waiting":
            res["skipped"][state] = res["skipped"].get(state, 0) + 1
            if state in ("video-newer", "no-video"):
                res["stale"].append({"stem": os.path.relpath(stem, root), "reason": state})
            continue
        res["waiting"] += 1
        if not apply:
            res["would_queue"].append(rel)
            continue
        show = review_webhooks.resolve_show(stem, root)
        if not show:
            res["errors"].append({"stem": rel, "error": "not inside a show folder"})
            continue
        try:
            status, payload = review_requests.queue_rebuild(stem, show, anime_root=root, requests_dir=requests_dir)
        except review_requests.Refused as e:
            res["errors"].append({"stem": rel, "error": e.error})
            continue
        except OSError:
            res["errors"].append({"stem": rel, "error": "the requests folder could not be written"})
            continue
        if status in (200, 201) and payload.get("id"):
            res["queued"] += 1
        elif status == 409 and payload.get("existing_id"):
            res["already"] += 1
        else:
            res["errors"].append({"stem": rel, "error": str(payload.get("error") or "the run request was refused")})
    return res


def _read_conf_rows(stem: str):
    """The episode's stored cards, or None when conf.json is missing or not a list."""
    conf_path = common.out_path(stem + CONF_SUFFIX)
    if not os.path.exists(conf_path) and os.path.exists(stem + CONF_SUFFIX):
        conf_path = stem + CONF_SUFFIX
    try:
        with open(conf_path, encoding="utf-8") as f:
            rows = json.load(f)
    except (OSError, ValueError):
        return None
    return rows if isinstance(rows, list) else None


def _unmatched_card_rulings(store: dict, stem: str, rows: list) -> list:
    """Saved card-scoped corrections for this episode that name no current card."""
    out = []
    for entry in store.get("card_rulings", []) if isinstance(store, dict) else []:
        if not isinstance(entry, dict) or not decisions._same_episode(entry.get("episode", ""), stem):
            continue
        matched = any(
            isinstance(card, dict)
            and decisions.same_card(
                entry.get("episode"),
                entry.get("orig"),
                entry.get("line_start"),
                entry.get("line_end"),
                stem,
                card.get("text", ""),
                card.get("start"),
                card.get("end"),
            )
            for card in rows
        )
        if not matched:
            out.append(entry)
    return out


def _stale_change_row(kind: str, entry: dict) -> dict:
    """One stale saved change as the episode page lists it (old text, time, saved change)."""
    ls = decisions._optional_number(entry.get("line_start"))
    le = decisions._optional_number(entry.get("line_end"))
    if kind == "correction":
        saved_change = str(entry.get("text") or entry.get("verdict") or "")
    elif kind == "removal":
        reason = str(entry.get("reason") or "").strip()
        saved_change = f"removed ({reason})" if reason else "removed"
    else:
        saved_change = "restore requested"
    return {
        "id": decisions.stale_change_id(kind, entry),
        "kind": kind,
        "text": str(entry.get("orig_text") or entry.get("orig") or ""),
        "line_start": ls,
        "line_end": le,
        "saved_change": saved_change,
        "reason": str(entry.get("reason") or ""),
        "note": str(entry.get("note") or ""),
    }


def _apply_record(store: dict, key: str):
    records = store.get("review_applies")
    return records.get(key) if isinstance(records, dict) else None


_SRT_TIME = re.compile(r"(\d+):(\d+):(\d+)[,.](\d+)")


def _srt_seconds(value: str):
    """Seconds for one SRT timestamp, or None when it is not a timestamp."""
    match = _SRT_TIME.search(value or "")
    if match is None:
        return None
    h, m, sec, frac = match.groups()
    return int(h) * 3600 + int(m) * 60 + int(sec) + int(frac.ljust(3, "0")[:3]) / 1000


def _disk_srt_cues(stem: str):
    """The episode's existing dialogue .srt as [(start, end, normalized text)], or None."""
    path = next(
        (p for p in common.built_subtitle_paths(stem) if p.endswith(SRT_SUFFIX) and os.path.exists(p)),
        None,
    )
    if path is None:
        return None
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            raw = f.read()
    except OSError:
        return None
    cues = []
    for block in re.split(r"\r?\n\s*\r?\n", raw.strip()):
        lines = [line.strip() for line in block.splitlines()]
        timing = next((i for i, line in enumerate(lines) if "-->" in line), None)
        if timing is None:
            continue
        left, _arrow, right = lines[timing].partition("-->")
        start, end = _srt_seconds(left), _srt_seconds(right)
        if start is None or end is None:
            continue
        text = " ".join(cues_line for cues_line in lines[timing + 1 :] if cues_line)
        cues.append((start, end, " ".join(text.split())))
    return cues


def _missing_on_disk(stem: str, expectations: list) -> list:
    """Saved human changes not carried by the .srt currently on disk.

    Expectations are dictionaries with kind "present" (the corrected wording must be
    rendered on that card, split pieces joined) or "removed" (no cue may overlap that
    card's timing). Missing file counts as missing whenever there is a saved change."""
    if not expectations:
        return []
    cues = _disk_srt_cues(stem)
    if cues is None:
        return list(expectations)
    missing = []
    for item in expectations:
        start, end = item["start"], item["end"]
        in_card = [(s, e, text) for s, e, text in cues if not (e <= start + 0.05 or s >= end - 0.05)]
        if item["kind"] == "removed":
            if in_card:
                missing.append(item)
        else:
            combined = " ".join(text for _s, _e, text in sorted(in_card)).strip()
            if combined != " ".join(str(item["text"]).split()):
                missing.append(item)
    return missing


def episode_key(stem: str, show: str | None = None) -> str:
    """The public show/season/episode key a show store uses for this episode."""
    show = show or decisions.show_for(stem) or os.path.basename(os.path.dirname(os.path.dirname(stem))) or "Show"
    season = os.path.basename(os.path.dirname(stem)) or "Season"
    title = os.path.basename(stem) or "Episode"
    return f"{show}/{season}/{title}"


def _json_sha(value) -> str:
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _saved_change_record(item: dict) -> dict:
    """One saved human change (a correction or a removal) with the card identity it names."""
    orig = item.get("original_text")
    if orig is None:
        orig = item.get("text", "")
    return {
        "kind": str(item.get("kind", "")),
        "episode": str(item.get("episode", "") or ""),
        "original_text": str(orig or ""),
        "start": item.get("start"),
        "end": item.get("end"),
        "text": str(item.get("text", "") or ""),
    }


def _saved_change_identity(entry: dict):
    if not isinstance(entry, dict):
        return None
    orig = entry.get("original_text")
    if orig is None:
        orig = entry.get("text", "")
    return decisions.card_identity(entry.get("episode", ""), orig, entry.get("start"), entry.get("end"))


def _saved_change_key(entry: dict) -> str:
    ident = _saved_change_identity(entry)
    card = None if ident is None else [list(ident[0]), ident[1], ident[2], ident[3]]
    return json.dumps(
        {"card": card, "kind": str(entry.get("kind", "")), "text": str(entry.get("text", "") or "")},
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )


def _canonical_saved_changes(entries: list) -> list:
    return sorted(_saved_change_key(entry) for entry in entries if isinstance(entry, dict))


def _applied_saved_changes(record, stem: str, rows: list):
    """The last Apply's saved changes that still name a current card, canonically sorted.

    A saved change whose card the pipeline changed (or that was discarded as stale) no longer
    matches any current card and is not compared: the current saved changes say what still has
    to be applied. A reverted or re-worded change on a card that still exists stays in the
    comparison and keeps declaring blocked until another Apply. None for an older record with
    no saved_changes list."""
    if not isinstance(record, dict):
        return None
    changes = record.get("saved_changes")
    if not isinstance(changes, list):
        return None
    current = set()
    for card in rows:
        if isinstance(card, dict):
            ident = decisions.card_identity(stem, card.get("text", ""), card.get("start"), card.get("end"))
            if ident is not None:
                current.add(ident)
    kept = [entry for entry in changes if _saved_change_identity(entry) in current]
    return _canonical_saved_changes(kept)


def _saved_changes_covered(record, stem: str, rows: list, expectations: list):
    applied = _applied_saved_changes(record, stem, rows)
    if applied is None:
        return None
    return applied == _canonical_saved_changes(expectations)


def _apply_signature(rows: list, expectations: list) -> dict:
    """What an Apply covered: the card rows it read and the saved human changes it wrote.

    ``saved_changes`` is the canonical list of corrections/removals (with their card
    identities) that declaring compares against the saved changes currently matching a card;
    the hashes are kept for older records and display. The record is kept in the show decision
    store, so mux deleting the .srt cannot erase it."""
    cards = [{"start": c.get("start"), "end": c.get("end"), "text": c.get("text", "")} for c in rows if isinstance(c, dict)]
    changes = [_saved_change_record(item) for item in expectations]
    changes.sort(key=_saved_change_key)
    return {
        "cards_sha256": _json_sha(cards),
        "changes_sha256": _json_sha(_canonical_saved_changes(changes)),
        "saved_changes": changes,
    }


def _apply_record_matches(store: dict, key: str, signature: dict):
    records = store.get("review_applies")
    record = records.get(key) if isinstance(records, dict) else None
    if not isinstance(record, dict):
        return None
    return record.get("cards_sha256") == signature["cards_sha256"] and record.get("changes_sha256") == signature["changes_sha256"]


def queued_card_indices(cards: list, queue: list, episode: str | None = None) -> set:
    """Indices of the cards an open queue entry actually names.

    A queue entry carries ``source_start``/``source_end`` from the card it was recorded
    for (repair.py since the timing fields were added). Match those with the shared
    :func:`decisions.card_identity` (episode, text, start AND end), not just the text: two
    cards can say "Yes." at different times, and a second one is NOT queued just because
    its wording matches. Legacy rows without timing name only the first card with that
    text, leaving any later duplicate editable; legacy rows carrying only one timing field
    keep the old partial match. Returns a set of indices into ``cards``."""
    queued: set = set()
    for entry in queue or []:
        if not isinstance(entry, dict):
            continue
        orig = decisions.key(entry.get("original_text", ""))
        matches = [i for i, card in enumerate(cards) if decisions.key(card.get("original_text", "")) == orig]
        if not matches:
            continue
        chosen = None
        entry_start = decisions._optional_number(entry.get("source_start"))
        entry_end = decisions._optional_number(entry.get("source_end"))
        if entry_start is not None or entry_end is not None:
            if entry_start is not None and entry_end is not None:
                for i in matches:
                    card = cards[i]
                    card_episode = card.get("episode") or entry.get("episode") or episode
                    source_start, source_end = decisions.card_source_times(card)
                    if decisions.same_card(
                        card_episode,
                        entry.get("original_text", ""),
                        entry_start,
                        entry_end,
                        card_episode,
                        card.get("original_text", ""),
                        source_start,
                        source_end,
                    ):
                        chosen = i
                        break
            else:
                for i in matches:
                    card = cards[i]
                    starts = [decisions._optional_number(card.get(k)) for k in ("source_start", "start")]
                    ends = [decisions._optional_number(card.get(k)) for k in ("source_end", "end")]
                    if entry_start is not None and not any(v is not None and abs(v - entry_start) <= 0.001 for v in starts):
                        continue
                    if entry_end is not None and not any(v is not None and abs(v - entry_end) <= 0.001 for v in ends):
                        continue
                    chosen = i
                    break
        elif entry_start is None and entry_end is None:
            chosen = matches[0]  # a legacy row with no timing names the first matching card
        if chosen is not None:
            queued.add(chosen)
    return queued


def _mtime_or_none(path: str) -> int | None:
    try:
        return os.stat(path).st_mtime_ns
    except FileNotFoundError:
        return None


@functools.lru_cache(maxsize=1)
def _show_glossary(stem: str, gloss_dir: str, _stamp: tuple):
    """The episode's show glossary, or None: what lets an accepted name-only fix fit as it did in repair (#452)."""
    show = decisions.show_for(stem, gloss_dir)
    return glossary.load(os.path.join(gloss_dir, show + ".json")) if show else None


def _accept_glossary(stem: str, verdict):
    """``fits_card``'s ``name_gloss`` for a ruling: read only for an `accept`, the one verdict that needs it."""
    if verdict != "accept":
        return None
    show = decisions.show_for(stem, decisions.GLOSSARY_DIR)
    if not show:
        return None
    try:
        path = os.path.join(decisions.GLOSSARY_DIR, show + ".json")
        stamp = (os.path.getmtime(path), _mtime_or_none(glossary.flags_path(path)))  # a flag changes what loads
    except (OSError, ValueError):
        return None  # no glossary to read: the ruling gets the full profile, as with no show
    return _show_glossary(stem, decisions.GLOSSARY_DIR, stamp)


def episode_store(store: dict, stem: str) -> dict:
    """``store`` without the decisions scoped to another episode (#361).

    decisions.lookup and for_orig match on text and ignore scope."""
    return {
        **store,
        "decisions": [
            e
            for e in store.get("decisions", [])
            if isinstance(e, dict)
            and (not str(e.get("episode") or "").strip() or decisions._same_episode(e.get("episode"), stem))
        ],
    }


def text_visible_store(store: dict, orig: str) -> dict:
    """The decisions that may answer for ``orig`` by its text alone (#361): those with no
    episode scope. A scoped ruling resolves by episode and line start, through
    :func:`episode_card_ruling`."""
    return {"decisions": [e for e in decisions.for_orig(store, orig) if not str(e.get("episode") or "").strip()]}


def episode_card_ruling(store: dict, stem: str, card: dict, queued: list):
    """The ruling for this card of this episode: repair's resolver, then this episode's own
    scoped rulings, which the review page records with no queue row."""
    orig, start, end = card.get("text", ""), card.get("start"), card.get("end")
    return decisions.ruling_for(
        store,
        orig,
        episode=stem,
        line_start=start,
        queue=queued,
        source_start=decisions.card_source_times(card)[0],
        line_end=end,
    ) or decisions.ruling_for_card(store, orig, stem, start, end)


def plan_lines(
    stem: str,
    store: dict,
    queue=None,
    record_key: str | None = None,
    check_disk: bool = True,
) -> dict:
    """The episode's spoken lines as the review page and local review record see them.

    Only dialogue cards from conf.json are included (signs and songs stay outside). A saved
    removal hides a card; a human correction or accepted repair supplies the effective text
    when it fits the card (or finds a legal split). An unusable correction leaves the
    original on screen and is reported in `unfittable`, which blocks declaring the episode
    reviewed. Pure with respect to the store and the filesystem (reads conf.json/words)."""
    stem = common.media_path(stem)
    rows = _read_conf_rows(stem)
    if rows is None:
        return {
            "cards": [],
            "unfittable": [],
            "removed": 0,
            "unapplied": [],
            "stale_changes": [],
            "expectations": [],
            "signature": _apply_signature([], []),
        }
    problem = decisions.card_start_problem(rows)
    if problem:
        return {
            "cards": [],
            "unfittable": [],
            "removed": 0,
            "unapplied": [],
            "stale_changes": [],
            "expectations": [],
            "signature": _apply_signature([], []),
            "error": problem,
        }
    removals = decisions.removals_for(store, stem)
    removed_cards, unmatched_removals = decisions.match_removals_to_cards(removals, rows)
    restores = decisions.restores_for(store, stem)
    _restored_cards, unmatched_restores = decisions.match_removals_to_cards(restores, rows)
    matched_restores = [r for r in restores if not any(r is u for u in unmatched_restores)]
    unmatched_rulings = _unmatched_card_rulings(store, stem, rows)
    words_doc = None
    queued = unresolved.items(stem) if queue is None else queue
    cards, unfittable, disk_expect = [], [], []
    for index, c in enumerate(rows):
        if index in removed_cards:
            if isinstance(c, dict):
                disk_expect.append(
                    {
                        "kind": "removed",
                        "episode": stem,
                        "original_text": str(c.get("text", "")),
                        "start": float(c.get("start", 0)),
                        "end": float(c.get("end", 0)),
                        "text": str(c.get("text", "")),
                    }
                )
            continue
        if not isinstance(c, dict):
            continue
        orig = str(c.get("text", ""))
        start, end = float(c.get("start", 0)), float(c.get("end", 0))
        ruling = episode_card_ruling(store, stem, c, queued)
        verdict = None
        desired = orig
        human_correction = False
        if isinstance(ruling, dict) and ruling.get("resolved"):
            verdict = ruling.get("verdict")
            text = ruling.get("text") or ""
            if verdict in ("correct", "force", "accept") and text.strip():
                desired = text
                human_correction = verdict in ("correct", "force")
            elif verdict == "accept":
                # Older accept entries carry no verbatim text; use the queued proposal.
                entry = ruling.get("entry") or {}
                prop_key = entry.get("proposed")
                for q in queue or []:
                    if (
                        isinstance(q, dict)
                        and decisions.key(q.get("original_text", "")) == decisions.key(orig)
                        and decisions.key(q.get("proposed_text", "")) == prop_key
                    ):
                        desired = str(q.get("proposed_text") or orig)
                        break
            # reject and unresolved rulings keep the original on screen.
        elif ruling is None:
            visible = text_visible_store(store, orig)
            human = decisions.corrected_text(visible, orig) or decisions.forced_text(visible, orig) or ""
            if human:
                desired = human
                human_correction = True
        desired = desired if isinstance(desired, str) and desired.strip() else orig
        fits = True
        if desired != orig:
            allow_over_cps = verdict in ("correct", "force") or verdict is None
            ok = fits_card(desired, end - start, orig, allow_over_cps=allow_over_cps, name_gloss=_accept_glossary(stem, verdict))
            if not ok:
                if words_doc is None:
                    words_doc = read_words(stem)
                ok = (
                    card_split.find_legal_split(
                        desired,
                        start,
                        end,
                        card_split.card_words(words_doc, start, end),
                        allow_over_cps=allow_over_cps,
                    )
                    is not None
                )
            fits = ok
            if not ok:
                unfittable.append({"index": index, "start": start, "end": end, "text": orig, "correction": desired})
        if human_correction and fits and desired != orig:
            disk_expect.append(
                {
                    "kind": "present",
                    "episode": stem,
                    "original_text": orig,
                    "start": start,
                    "end": end,
                    "text": desired,
                }
            )
        source_start = decisions._optional_number(c.get("source_start"))
        source_end = decisions._optional_number(c.get("source_end"))
        if source_start is None:
            source_start = start
        if source_end is None:
            source_end = end
        cards.append(
            {
                "index": index,
                "episode": stem,
                "start": start,
                "end": end,
                "source_start": source_start,
                "source_end": source_end,
                "start_ms": max(0, int(round(start * 1000))),
                "end_ms": max(0, int(round(end * 1000))),
                "original_text": orig,
                "text": desired if fits else orig,
                "correction": desired if desired != orig else None,
                "fits": fits,
                "verdict": verdict,
            }
        )
    signature = _apply_signature(rows, disk_expect)
    unapplied = []
    if check_disk:
        record_key = record_key or episode_key(stem)
        record = _apply_record(store, record_key)
        covered = _saved_changes_covered(record, stem, rows, disk_expect) if isinstance(record, dict) else None
        if covered is None:
            covered = _apply_record_matches(store, record_key, signature)
        if covered is True:
            unapplied = []
        elif covered is False:
            # The saved changes that still match a card differ from what the last Apply
            # covered: a new save, a reverted correction/restored removal, or a show-wide
            # decision changed while its old wording remains on disk. With no current saved
            # change the last Apply still wrote something the plan no longer asks for, so
            # Apply again.
            unapplied = list(disk_expect) or [{"kind": "stale_apply"}]
        elif disk_expect:
            # No Apply record yet (an older install): only the sidecar on disk can speak.
            unapplied = _missing_on_disk(stem, disk_expect)
    stale_changes = (
        [_stale_change_row("correction", entry) for entry in unmatched_rulings]
        + [_stale_change_row("removal", entry) for entry in unmatched_removals]
        + [_stale_change_row("restore", entry) for entry in unmatched_restores]
    )
    stale_changes.sort(
        key=lambda row: (
            row["line_start"] is None,
            0.0 if row["line_start"] is None else row["line_start"],
            row["kind"],
            row["text"],
        )
    )
    blockers = []
    if matched_restores:
        blockers.append({"kind": "restore_pending"})
    if blockers:
        unapplied = list(unapplied) + blockers
    return {
        "cards": cards,
        "unfittable": unfittable,
        "removed": len(removed_cards),
        "unapplied": unapplied,
        "stale_changes": stale_changes,
        "expectations": disk_expect,
        "signature": signature,
    }


def local_subtitle(cards: list[dict]) -> dict:
    """The local record's subtitle binding: the dialogue SRT the effective lines produce.

    No published .ass exists locally, so `ass_uncompressed_sha256` is null. Export (#294)
    reconciles the record against the published files and binds their hashes there."""
    blocks = []
    for i, c in enumerate(cards, 1):
        text = glossary.strip_override_syntax(c.get("text") or "").replace("\n", " ")
        blocks.append(f"{i}\n{common.ts_srt(c['start'])} --> {common.ts_srt(c['end'])}\n{reflow.wrap_balance(text)}\n")
    raw = "\n".join(blocks).encode("utf-8")
    return {"ass_uncompressed_sha256": None, "srt_sha256": hashlib.sha256(raw).hexdigest()}


def apply_episode(stem: str, store: dict, apply: bool = False, root: str | None = None) -> dict:
    """:func:`_apply_episode`, refused while repair is rebuilding this episode (#362): repair loaded
    the store before this verdict and would write over the subtitle."""
    if not apply:
        return _apply_episode(stem, store, apply, root)
    stem = common.media_path(stem)
    try:
        with episode_lock(stem, wait=False):
            return _apply_episode(stem, store, apply, root)
    except EpisodeBusy:
        return {
            "stem": stem,
            "changed": 0,
            "error": "this episode is being rebuilt right now; your changes are saved, press Apply again when it has finished",
        }


def _apply_episode(stem: str, store: dict, apply: bool, root: str | None) -> dict:
    """Re-open this episode if a stored verdict applies to one of its lines. Dry-run unless
    ``apply``.

    A verdict applies through this episode's own scoped rulings, or by ORIGINAL text for a
    show-wide one (:func:`text_visible_store`) -- the proposal that was actually applied lives
    in the muxed track and is gone from disk. That is enough to decide ELIGIBILITY, and eligibility is all this decides:
    repair.py re-runs afterwards and resolves each line this episode's own queue resolved
    to its own episode/line ruling (or its resolved queue pair for older rulings),
    independent of the model's new proposed wording."""
    stem = common.media_path(stem)
    res = {"stem": stem, "changed": 0}
    conf_path = common.out_path(stem + CONF_SUFFIX)
    if not os.path.exists(conf_path) and os.path.exists(stem + CONF_SUFFIX):
        conf_path = stem + CONF_SUFFIX
    try:
        rows = json.load(open(conf_path, encoding="utf-8"))
    except (OSError, ValueError):
        res["error"] = "no conf.json"
        return res
    if not isinstance(rows, list):
        res["error"] = "conf.json is not a list of cards"
        return res
    problem = decisions.card_start_problem(rows)
    if problem:
        res["error"] = problem
        return res

    applied_plan = plan_lines(stem, store, check_disk=False)
    applied_signature = applied_plan["signature"]
    # card_split's word-alignment path only; None on any episode with no usable sidecar,
    # which degrades every card to the proportional fallback, same as it always has.
    words_doc = read_words(stem)
    queued = unresolved.items(stem)
    removals = decisions.removals_for(store, stem)
    removed_cards, unmatched_removals = decisions.match_removals_to_cards(removals, rows)
    restores = decisions.restores_for(store, stem)
    restored_cards, unmatched_restores = decisions.match_removals_to_cards(restores, rows)
    matched_restores = [r for r in restores if not any(r is u for u in unmatched_restores)]
    unmatched_rulings = _unmatched_card_rulings(store, stem, rows)
    out_rows, texts, changed, removed, restored = [], [], 0, 0, 0
    for index, c in enumerate(rows):
        orig = (c or {}).get("text", "")
        start, end = float(c.get("start", 0)), float(c.get("end", 0))
        # A Remove line verdict is scoped to this episode and one line occurrence; matching
        # requires normalised text equal, start within 0.25 s, and exactly one candidate.
        if index in removed_cards:
            removed += 1
            changed += 1
            continue
        restored_here = index in restored_cards
        if restored_here:
            restored += 1
        want = orig
        # A ruling made on an episode's line applies only there; by text alone only show-wide
        # rulings answer. A scoped ruling wins over them.
        visible = text_visible_store(store, orig)
        wide = decisions.for_orig(visible, orig) if orig else []
        card_rule = episode_card_ruling(store, stem, c, queued) if orig else None
        if wide or card_rule:
            changed += 1
            # `corrected_text`, not the first `correct` in file order: `record` replaces
            # per (orig, proposed) pair, so one orig legitimately holds two corrections
            # made against different proposals and the LATER one is the human's current
            # wording (decisions.py:184). Picking by list order shipped whichever was
            # written first, and disagreed with repair.py about which human decision is
            # authoritative -- the drift this module exists to avoid. `forced_text` is the
            # sibling for a forced wording, matching repair.apply_human_text.
            verdict, human = None, ""
            if card_rule and card_rule.get("resolved"):
                verdict = card_rule.get("verdict")
                human = (card_rule.get("text") or "") if verdict in ("correct", "force", "accept") else ""
            elif card_rule is None:
                human = decisions.corrected_text(visible, orig) or decisions.forced_text(visible, orig) or ""
            allow_over_cps = verdict in ("correct", "force") or verdict is None
            # C1: card timing is immutable, for a human too. A human's own `correct`/`force`
            # wording may exceed reading speed (#309); line length, line count and card
            # characters still apply, so repair.py refuses an over-limit wording and queues
            # the refusal. Here the ASR text simply stands and repair.py re-records the
            # refusal on its next pass -- UNLESS a legal split exists, in which case both
            # writers must agree it does.
            if human and fits_card(
                human, end - start, orig, allow_over_cps=allow_over_cps, name_gloss=_accept_glossary(stem, verdict)
            ):
                want = human
            elif human:
                split = card_split.find_legal_split(
                    human, start, end, card_split.card_words(words_doc, start, end), allow_over_cps=allow_over_cps
                )
                if split is not None:
                    want = split
        elif restored_here:
            # Removing the only removal changes no text verdict, so without this a restored
            # line would count as nothing changed and apply would write nothing.
            changed += 1
        out_rows.append(c)
        texts.append(want)

    res["cards"] = len(rows)
    res["changed"] = changed
    res["removed"] = removed
    res["restored"] = restored
    res["removals_unmatched"] = len(unmatched_removals)
    res["restores_unmatched"] = len(unmatched_restores)
    warnings = []
    if unmatched_removals:
        warnings.append(
            f"{len(unmatched_removals)} saved line removal(s) matched no card in this episode;"
            " the line may have changed and needs a decision again"
        )
    if unmatched_restores:
        warnings.append(
            f"{len(unmatched_restores)} restored line(s) matched no card in this episode;"
            " the line may have changed and the restore stays pending"
        )
    if warnings:
        res["warning"] = " ".join(warnings)
    if rows and not out_rows:
        # A zero-byte .srt is not a deliverable: signs/mux expect dialogue cues, and an empty
        # sidecar makes the episode look successfully assembled with nothing in it. Refuse
        # before touching the sidecar or dropping the stamp so the episode stays as shipped.
        res["error"] = "removing every card would leave the episode with no subtitle; refused"
        return res
    if not changed or not apply:
        if apply and not changed:
            record_key = episode_key(stem)
            previous = _apply_record(store, record_key)
            covered = _saved_changes_covered(previous, stem, rows, applied_plan["expectations"])
            if covered is None:
                covered = _apply_record_matches(store, record_key, applied_signature)
            if covered is False:
                previous_changes = _applied_saved_changes(previous, stem, rows)
                current_changes = _canonical_saved_changes(applied_plan["expectations"])
                if (
                    unmatched_removals
                    or unmatched_restores
                    or unmatched_rulings
                    or applied_plan.get("unfittable")
                    or _missing_on_disk(stem, applied_plan["expectations"])
                    or (previous_changes is not None and previous_changes != current_changes)
                ):
                    return res
                record = {
                    **applied_signature,
                    "applied_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                }
                store.setdefault("review_applies", {})[record_key] = dict(record)
                res["_review_apply"] = record
        return res
    try:
        state = waiting_state(stem, root)
    except ValueError as exc:
        res["error"] = str(exc)
        return res
    if state == "video-newer":
        res["error"] = "the loose subtitle is older than the video; refusing to apply an old subtitle to a new release"
        return res

    # Marker FIRST, before anything is written or removed (#363): the delivered sidecar can be the very file
    # written below, and without a marker a dropped stamp leaves the episode held for regeneration. The marker
    # binds the video the OLD stamp described, or an already-present marker when the stamp is gone (never a
    # freshly statted replacement); mux writes the new stamp first and clears the marker after it.
    stamp = stem + STAMP_SUFFIX
    old_stamp = read_stamp(stamp)
    if not write_pending(stem, stamp=old_stamp):
        res["error"] = (
            "could not write the pending-delivery marker (no video identity, or the folder is not writable),"
            " so the change could not be delivered; the stamp and subtitle are unchanged"
        )
        return res
    _write_srt(common.out_for(stem + SRT_SUFFIX), out_rows, texts)
    # The stale .ass must go, or mux embeds it and ignores the srt just written -- and
    # merge_pass skips repair.py, so the verdict never reaches the video. Silent, because
    # every other part of the run still reports success.
    try:
        os.remove(common.out_path(stem + ASS_SUFFIX))
        res["ass_dropped"] = True
    except OSError:
        pass
    # Before the stamp is gone, remove the delivered sidecar it proves is ours: once the stamp is dropped mux would
    # see it as a foreign file at the destination and rename our own subtitle to .bak (or leave a second one beside
    # the new delivery when the extension or OUTPUT_SUFFIX changed). A file somebody else rewrote is left alone.
    # Stamp LAST, and only once the sidecar and marker are on disk. mux.py treats a valid stamp as its
    # only skip guard, so dropping it is what re-opens the episode; dropping it earlier would leave a
    # window with no stamp AND no sidecar, which merge_pass cannot even find. Remove our old delivered
    # sidecar AFTER the stamp is gone: if removing the stamp fails, the valid stamp still guards the
    # delivered file; once the stamp is gone mux._keep_foreign_subtitle matches the delivered copy bytes.
    if os.path.exists(stamp):
        os.remove(stamp)
        res["stamp_dropped"] = True
        # Again, now the stamp is gone: a merge pass that looked while it was still valid cleared the marker.
        if not write_pending(stem, stamp=old_stamp) and read_pending(stem) is None:
            lost = (
                "the pending-delivery marker was lost after the stamp was dropped, so the episode is held until"
                " generate rebuilds it"
            )
            res["warning"] = f"{res['warning']} {lost}" if res.get("warning") else lost
    common.remove_own_delivered_sidecar(stem, old_stamp)
    consume_ids = [r.get("removal_id") or decisions.removal_id(r) for r in matched_restores]
    consume_ids = [rid for rid in consume_ids if rid]
    if consume_ids:
        decisions.consume_restores(store, consume_ids)
        res["_consume_restores"] = consume_ids
    # Stale unmatched saved changes (listed for Discard on the page) name no current card,
    # so they do not stop this Apply from recording what the current plan actually wrote.
    if not applied_plan.get("unfittable"):
        record = {
            **applied_signature,
            "applied_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        store.setdefault("review_applies", {})[episode_key(stem)] = dict(record)
        res["_review_apply"] = record
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(description="Apply stored human repair decisions to already-generated episodes.")
    ap.add_argument("target", nargs="?", help="an episode stem, or a directory to sweep")
    ap.add_argument("--apply", action="store_true", help="write changes (default: dry run)")
    ap.add_argument(
        "--pickup-waiting",
        metavar="ROOT",
        help=(
            "queue a rebuild for each already-applied episode waiting under ROOT "
            "(loose .srt, no stamp, no .ass); use --apply to write the requests"
        ),
    )
    a = ap.parse_args(argv)

    if a.pickup_waiting:
        out = queue_waiting(a.pickup_waiting, apply=a.apply)
        for rel in out["would_queue"]:
            log(f"  PLAN {rel}")
        for item in out["stale"]:
            log(f"  SKIP {item['stem']}: {item['reason']}")
        for item in out["errors"]:
            log(f"  ERROR {item['stem']}: {item['error']}")
        summary = {k: v for k, v in out.items() if k not in ("would_queue", "stale", "errors")}
        summary |= {"stale": len(out["stale"]), "errors": len(out["errors"]), "written": a.apply}
        log(json.dumps(summary))
        return 1 if out["errors"] else 0
    if not a.target:
        ap.error("a target episode or directory is required (or use --pickup-waiting ROOT)")

    target = common.media_path(a.target)
    has_conf = os.path.exists(common.out_path(target + CONF_SUFFIX)) or os.path.exists(target + CONF_SUFFIX)
    stems = [target] if has_conf else _walk(target)
    root = os.path.dirname(target) if stems == [target] else target
    # Resolved PER EPISODE, cached per show. Resolving once from the first episode found is
    # wrong the moment a sweep spans two shows -- and wrong in silence, because episodes
    # checked against another show's store report 0 changed, which reads exactly like
    # "nothing to fix". A sweep of a whole library is the expected use, not an edge case.
    stores: dict = {}
    changed_eps, refused, unresolved_shows = 0, 0, set()
    for stem in stems:
        show_key = os.path.dirname(stem)
        entry = stores.get(show_key)
        if entry is None:
            store, show, store_error = {}, "", ""
            try:
                store, show = decisions.decisions_for(stem, dir=decisions.DECISIONS_DIR, strict=True)
            except decisions.StoreError as error:
                store_error = str(error)
            entry = stores[show_key] = (store, show, store_error)
        store, show, store_error = entry
        if store_error:
            refused += 1
            log(f"  REFUSED {os.path.basename(stem)}: {store_error}")
            continue
        if not show:
            # An empty store and an unresolvable show produce the same "0 changed" output.
            # Only one of them is good news, so they must not look alike.
            if show_key not in unresolved_shows:
                unresolved_shows.add(show_key)
                log(f"  WARNING: no decision store resolves for {show_key or stem} — check GLOSSARY_DIR/DECISIONS_DIR")
        res = apply_episode(stem, store, apply=a.apply, root=root)
        consume_ids = res.pop("_consume_restores", None)
        apply_record = res.pop("_review_apply", None)
        if (consume_ids or apply_record) and not res.get("error") and show:
            ddir = decisions.DECISIONS_DIR
            warning = f"the apply record or consumed restore could not be saved for {os.path.basename(stem)}"
            try:
                with decisions.locked(show, ddir):
                    fresh = decisions.load_strict(show, ddir)
                    changed_store = False
                    if consume_ids and decisions.consume_restores(fresh, consume_ids):
                        changed_store = True
                    if apply_record:
                        fresh.setdefault("review_applies", {})[episode_key(stem, show)] = apply_record
                        changed_store = True
                    if changed_store and not decisions.save(fresh, show, ddir):
                        log(f"  WARNING: {warning}")
            except (OSError, decisions.StoreError) as error:
                log(f"  WARNING: {warning} ({error})")
        if res.get("error"):
            refused += 1
            log(f"  REFUSED {os.path.basename(stem)}: {res['error']}")
            continue
        if res.get("warning"):
            log(f"  WARNING: {os.path.basename(stem)}: {res['warning']}")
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
    root = common.media_path(root)
    out = set()
    for walk_root in dict.fromkeys((root, common.out_path(root))):
        if not os.path.isdir(walk_root):
            continue
        for dp, _dns, fs in common.walk_library(walk_root, on_skip=common.report_skipped):
            for f in fs:
                if f.endswith(CONF_SUFFIX):
                    out.add(common.media_path(os.path.join(dp, f[: -len(CONF_SUFFIX)])))
    return sorted(out)


if __name__ == "__main__":
    raise SystemExit(main())
