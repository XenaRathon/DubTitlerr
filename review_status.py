"""Read-only episode status dashboard backend (specs/webui-status-dashboard/spec.md).

GET /api/status returns pipeline progress per episode without performing filesystem tree walks.
Stems are sourced from the existing _STEMS_CACHE in review_server.py.
Sidecar inspection is bounded to at most 5 small sidecar reads per stem, only for the requested
page slice.
"""

import json
import math
import os
import time

import common
import decisions
import unresolved

STAGES = ("transcribed", "repaired", "muxed", "failed", "stale", "pending-review")
DEFAULT_LIMIT = 50
MAX_LIMIT = 200


def _parse_int(val, default: int, min_val: int = 1, max_val: int | None = None) -> int:
    try:
        n = int(val)
        if n < min_val:
            return default
        if max_val is not None and n > max_val:
            return max_val
        return n
    except (TypeError, ValueError):
        return default


def _num(v) -> float | None:
    """Finite float guard (M4): returns float or None if missing, NaN, or infinite."""
    if v is None:
        return None
    try:
        f = float(v)
        return f if math.isfinite(f) else None
    except (TypeError, ValueError):
        return None


def _extract_stems(stems_cache) -> tuple[list[str], float | None]:
    """Unpack (stems, filled_at) from cache structure."""
    if stems_cache is None:
        return [], None
    if isinstance(stems_cache, tuple):
        if len(stems_cache) >= 3 and isinstance(stems_cache[1], list):
            return list(stems_cache[1]), _num(stems_cache[2])
        if len(stems_cache) == 2 and isinstance(stems_cache[1], list):
            return list(stems_cache[1]), None
        return [], None
    if isinstance(stems_cache, list):
        return list(stems_cache), None
    return [], None


def _library_roots() -> list[str]:
    """review_server's MERGE_ROOTS (same variable and default), longest first. Read here because it imports this module."""
    raw = os.environ.get("MERGE_ROOTS", "/data/Media/Anime Library")
    return sorted((os.path.normpath(r) for r in raw.split(":") if r), key=len, reverse=True)


def _stem_metadata(stem: str) -> tuple[str, str, str]:
    """Derive (show, season, episode) from stem path without filesystem access.

    Below a library root the show is the first folder, and the season is "" for an episode with no season folder (a
    film or a flat show). A film loose in the root is its own show. Outside every root: the two folders above."""
    stem = os.path.normpath(stem)  # as the roots are, or a root written with "//" or "/./" matches nothing
    episode = os.path.basename(stem)
    season_dir = os.path.dirname(stem)
    season = os.path.basename(season_dir)
    for root in _library_roots():
        prefix = os.path.join(root, "")
        if stem.startswith(prefix):
            folders = stem[len(prefix) :].split("/")[:-1]
            if not folders:
                return episode, "", episode
            return folders[0], season if len(folders) > 1 else "", episode
    return os.path.basename(os.path.dirname(season_dir)), season, episode


def _read_repair_summary(stem: str) -> tuple[str | None, int]:
    """Open .dubtitles.repair-summary.json directly without duplicate exists() calls, where repair wrote it
    (common.repair_summary_path: under OUTPUT_ROOT when that is set). Returns (model, removals_unmatched)."""
    path = common.repair_summary_path(stem)
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, dict):
                model = data.get("model")
                unmatched = data.get("removals_unmatched", 0)
                if isinstance(unmatched, bool):
                    unmatched = 0
                try:
                    unmatched = int(unmatched)
                except (TypeError, ValueError):
                    unmatched = 0
                return (str(model) if model is not None else None), max(0, unmatched)
    except (OSError, ValueError, TypeError):
        pass
    return None, 0


def _pending_count(stem: str, open_entries, stores: dict) -> int:
    """Compute pending review count via provided open_entries callable and decisions.show_for."""
    if open_entries is None:
        return 0
    try:
        entries = open_entries(stem)
        if not entries:
            return 0
        sh = decisions.show_for(stem)
        if sh not in stores:
            stores[sh] = decisions.load(sh, decisions.DECISIONS_DIR) if sh else {}
        live = unresolved.undecided(entries, stores[sh])
        return len(live)
    except Exception:
        return 0


def _determine_outcome(stages: dict, default: str = "unknown") -> str:
    if not stages:
        return default
    for st in common.STAGE_ORDER:
        if st in stages and isinstance(stages[st], dict):
            out = stages[st].get("outcome")
            if out and out not in common._PASSED_OUTCOMES:
                return str(out)
    for st in reversed(common.STAGE_ORDER):
        if st in stages and isinstance(stages[st], dict):
            out = stages[st].get("outcome")
            if out:
                return str(out)
    for _st, info in stages.items():
        if isinstance(info, dict) and "outcome" in info:
            return str(info["outcome"])
    return default


def _behind_on_version_or_mode(stamp: dict) -> bool:
    """The part of common.stale_tiers that needs no video: a tier version behind, or delivered in the other mode."""
    tv = common._tier_version(stamp, "transcribe_version")
    xv = common._tier_version(stamp, "text_version")
    mode = common.current_output_mode()
    return (
        tv is None
        or tv < common.TRANSCRIBE_VERSION
        or xv is None
        or xv < common.TEXT_VERSION
        # delivered in the other mode: it is delivered again, so it shows as stale until then
        or (mode is not None and common.stamp_mode(stamp) != mode)
    )


def _stamp_is_stale(stem: str, stamp: dict) -> bool:
    """common.stale_tiers' verdict, which also catches a video replaced since the stamp (size or mtime moved).

    Two deliberate differences, both because the status view reads a cached stem list and must stay cheap:
    - a stamp already behind on a version or the mode is stale without touching the video (stale_tiers agrees);
    - when the stamp carries no size+mtime, or no video is found beside the stem, the view cannot compare the file and
      falls back to the version/mode answer instead of stale_tiers' "stale in both tiers". A missing video in a status
      listing is not evidence that the subtitle is out of date, and the generate/mux passes, which act on staleness,
      still use stale_tiers itself."""
    if _behind_on_version_or_mode(stamp):
        return True
    if not all(isinstance(stamp.get(k), (int, float)) and not isinstance(stamp.get(k), bool) for k in ("size", "mtime")):
        return False  # nothing to compare the file against (stale_tiers would raise on a non-numeric mtime)
    video = _find_video(stem)
    return bool(common.stale_tiers(stamp, video)) if video is not None else False


def _find_video(stem: str) -> str | None:
    """The shared common.find_video lookup: three lower-case stat probes, then one directory listing when the
    extension case differs. The read budget (spec.md: 5 sidecar reads plus the lookup probes and stat) counts the
    listing as the one extra read only in the mixed-case case."""
    return common.find_video(stem)


def _inspect_episode(stem: str, open_entries, stores: dict) -> dict:
    show, season, episode = _stem_metadata(stem)

    # 1. Fail poison marker check (.dubtitles.fail)
    # One os.stat, as os.path.exists does internally; called directly so the read budget counts it once, which leaves room
    # for common.failed_stage's own read of the stages sidecar within the spec's 5 reads per stem.
    try:
        os.stat(stem + ".dubtitles.fail")
        has_fail = True
    except OSError:
        has_fail = False

    # 2. Done stamp check (.dubtitles.done)
    stamp = common.read_stamp(stem + common.STAMP_SUFFIX)
    text_version = None
    mtime = None
    is_muxed = False
    is_stale = False
    if stamp is not None and isinstance(stamp, dict):
        text_version = common._tier_version(stamp, "text_version")
        is_stale = _stamp_is_stale(stem, stamp)
        mtime = _num(stamp.get("mtime"))
        is_muxed = bool(stamp.get("muxed"))

    # 3. Stages sidecar (.dubtitles.stages.json), where write_stage put it (common.read_stages), normalised (H2)
    stages_raw = common.read_stages(stem)
    stages = {k: v for k, v in stages_raw.items() if isinstance(v, dict)} if isinstance(stages_raw, dict) else {}

    # 4. Repair summary (.dubtitles.repair-summary.json) - open directly
    repair_model, removals_unmatched = _read_repair_summary(stem)

    # 5. Pending review count via open_entries (no disk queue read); unmatched removals
    # still need a decision, so they count as pending-review work too.
    pending_count = _pending_count(stem, open_entries, stores) + removals_unmatched

    # common.failed_stage decides. It re-reads the sidecar, so it is skipped when there are no well-formed records (it
    # would answer None).
    failed_stg = common.failed_stage(stem) if stages else None

    # Stage classification
    hold_reason = None
    if stamp is None or is_stale:
        if common.existing_subtitle_sidecar(stem, stamp) is not None:
            hold_reason = common.delivery_hold_reason(stem)
    if has_fail:
        stage = "failed"
        last_outcome = "crashed"
    elif failed_stg:
        stage = "failed"
        last_outcome = stages.get(failed_stg, {}).get("outcome", "unknown")
    elif stamp is not None and is_stale:
        stage = "stale"
        last_outcome = hold_reason or _determine_outcome(stages, default="ok" if stamp else "unknown")
    elif hold_reason is not None:
        stage = "stale"
        last_outcome = hold_reason
    elif pending_count > 0:
        stage = "pending-review"
        last_outcome = _determine_outcome(stages, default="ok" if stamp else "unknown")
    elif stamp is not None and is_muxed:
        stage = "muxed"
        last_outcome = _determine_outcome(stages, default="ok")
    elif repair_model is not None or "repair" in stages:
        stage = "repaired"
        last_outcome = _determine_outcome(stages, default="ok" if "repair" in stages else "unknown")
    else:
        stage = "transcribed"
        last_outcome = _determine_outcome(stages, default="unknown")

    # updated_at calculation with finite float guard (M4)
    updated_at = mtime
    if stages:
        for s_info in stages.values():
            s_at = _num(s_info.get("at"))
            if s_at is not None:
                if updated_at is None or s_at > updated_at:
                    updated_at = s_at

    return {
        "show": show,
        "season": season,
        "episode": episode,
        "stem": stem,
        "stage": stage,
        "last_outcome": last_outcome,
        "repair_model": repair_model,
        "text_version": text_version,
        "pending_review_count": pending_count,
        "removals_unmatched": removals_unmatched,
        "updated_at": updated_at,
    }


def _inspect_episode_safe(stem: str, open_entries, stores: dict) -> dict:
    """Inspect one stem wrapped in safe fallback (H2)."""
    show, season, episode = _stem_metadata(stem)
    try:
        return _inspect_episode(stem, open_entries, stores)
    except Exception:
        return {
            "show": show,
            "season": season,
            "episode": episode,
            "stem": stem,
            "stage": "transcribed",
            "last_outcome": "unknown",
            "repair_model": None,
            "text_version": None,
            "pending_review_count": 0,
            "removals_unmatched": 0,
            "updated_at": None,
        }


def _read_header(now, filled_at, episodes_on_page: list[dict], total: int, page: int, limit: int, pages: int) -> dict:
    hb = common.read_heartbeat()
    builder_heartbeat_age_s = None
    last_sweep_end = None
    current_show = None

    if hb is not None and isinstance(hb, dict):
        last_sweep_end = _num(hb.get("last_sweep_end"))
        c_show = hb.get("current_show")
        current_show = str(c_show) if c_show is not None else None

        hb_path = getattr(common, "HEARTBEAT_PATH", "/config/heartbeat.json")
        try:
            builder_heartbeat_age_s = _num(max(0.0, round(time.time() - os.path.getmtime(hb_path), 1)))
        except OSError:
            if last_sweep_end is not None:
                builder_heartbeat_age_s = _num(max(0.0, round(time.time() - last_sweep_end, 1)))
            elif hb.get("last_sweep_start") is not None:
                start = _num(hb.get("last_sweep_start"))
                if start is not None:
                    builder_heartbeat_age_s = _num(max(0.0, round(time.time() - start, 1)))

    cache_age_s = None
    if now is not None and filled_at is not None:
        now_f = _num(now)
        filled_f = _num(filled_at)
        if now_f is not None and filled_f is not None:
            cache_age_s = _num(max(0.0, round(now_f - filled_f, 1)))

    counts_per_stage = {st: 0 for st in STAGES}
    for ep in episodes_on_page:
        st = ep.get("stage")
        if st in counts_per_stage:
            counts_per_stage[st] += 1

    return {
        "builder_heartbeat_age_s": builder_heartbeat_age_s,
        "last_sweep_end": last_sweep_end,
        "current_show": current_show,
        "counts_per_stage": counts_per_stage,
        "counts_scope": "page",
        "cache_age_s": cache_age_s,
        "total": total,
        "page": page,
        "limit": limit,
        "pages": pages,
    }


def handle_status(
    query: dict | None = None,
    stems_cache=None,
    open_entries=None,
    now=None,
) -> tuple[int, dict]:
    """Return status and JSON payload for GET /api/status."""
    if stems_cache is None:
        return 503, {"error": "cache warming", "boot_id": common.boot_id()}

    # Handle positional 3rd argument passed as now
    if isinstance(open_entries, (int, float)) and now is None:
        now = open_entries
        open_entries = None

    stems, filled_at = _extract_stems(stems_cache)

    query = query or {}
    req_show = query.get("show")
    if req_show:
        req_show = str(req_show).strip()
        filtered = [s for s in stems if _stem_metadata(s)[0] == req_show]
    else:
        filtered = stems

    total = len(filtered)
    limit = _parse_int(query.get("limit"), DEFAULT_LIMIT, min_val=1, max_val=MAX_LIMIT)
    pages = math.ceil(total / limit) if total > 0 else 1
    page = _parse_int(query.get("page"), 1, min_val=1)

    if page > pages or total == 0:
        slice_stems = []
    else:
        start = (page - 1) * limit
        end = start + limit
        slice_stems = filtered[start:end]

    stores: dict = {}
    episodes = [_inspect_episode_safe(stem, open_entries, stores) for stem in slice_stems]
    header = _read_header(now, filled_at, episodes, total=total, page=page, limit=limit, pages=pages)

    return 200, {"header": header, "episodes": episodes, "boot_id": common.boot_id()}


def handle(
    method: str,
    path: str,
    body: dict | None = None,
    token=None,
    stems_cache=None,
    open_entries=None,
    now=None,
) -> tuple[int, dict]:
    """Route handler conforming to parallel webui specs."""
    if path != "/api/status":
        return 404, {"error": "no such route"}
    if method != "GET":
        return 405, {"error": "method not allowed"}
    return handle_status(body or {}, stems_cache=stems_cache, open_entries=open_entries, now=now)
