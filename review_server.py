#!/usr/bin/env python3
"""[S-7] The review server: rule on the repairs `accept_repair` admitted.

`accept_repair` states its acceptance bar in its own docstring and then says plainly that
nothing below it enforces that -- `factory -> needle` and `VIVRA card -> Vivi card` pass
every gate. An accepted repair is therefore a decision no code has checked, and this is
where the one reviewer who can check it does so, without the verdict having to travel back
through a markdown diff.

Stdlib http.server, no new dependency. Every route is a thin call into decisions.py,
unresolved.py and review_apply.py; nothing durable is decided here.

SECURITY. `container_run.sh` runs as root so `generate.py` can chown into the media tree.
[S-8] puts this server in that same process tree, and its write routes rewrite subtitles and
force re-muxes. A downstream user on host networking would therefore be exposing an
unauthenticated root-owned endpoint, so:

  REVIEW_TOKEN unset       -> a token is GENERATED, persisted 0600, and printed once.
  REVIEW_TOKEN= (empty)    -> treated exactly like unset: a token is still generated.
  REVIEW_TOKEN=<value>     -> that token, and it wins over any persisted one.
  REVIEW_AUTH=off          -> the ONLY way to disable auth. It is the operator's decision
                              about their own network, independent of REVIEW_TOKEN.

Auth is gated on REVIEW_AUTH, never on REVIEW_TOKEN's value: a blank token left by
accident (a stray REVIEW_TOKEN= line, or an unset Compose variable rendered empty) must
not silently open a root-owned write endpoint. Read routes are never gated
-- they expose only what is already on the operator's disk -- and every write route is.

Episode identity NEVER comes from the client. A stem is accepted only if it appears in the
set this process discovered by walking MERGE_ROOTS; anything else is refused. The stems are
file paths, so trusting one from a request would be a path traversal into any file this
root process can read or overwrite.

Env:
  REVIEW_PORT    default 8842
  REVIEW_TOKEN   see above
  DECISIONS_DIR  default /config/decisions   (the token lives beside it)
  MERGE_ROOTS    default /data/Media/Anime Library  (colon list; the only stems accepted)
  REVIEW_USERNAME, REVIEW_PASSWORD, REVIEW_PASSWORD_FILE
                 imported once as the first admin account when no account exists yet
                 (review_auth.import_env_admin); not read again afterwards.
"""

import datetime
import hashlib
import html
import http.cookies
import http.server
import json
import math
import os
import re
import secrets
import signal
import string
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import ExitStack
from pathlib import Path
from urllib.parse import quote

import common
import contribute
import decisions
import feedback_prompt
import review_apply
import review_auth
import review_glossary
import review_record
import review_requests
import review_status
import review_webhooks
import settings_api
import unresolved
from common import log
from decisions import show_for

review_auth.register_routes(settings_api.ROLE_ENTRIES)
review_auth.register_routes({("GET", "/api/runs/current"): "user", ("POST", "/api/redeliver"): "user"})
review_auth.register_routes({("GET", "/api/feedback"): "admin", ("POST", "/api/feedback"): "admin"})
review_auth.register_routes(
    {("GET", "/api/contribute"): "admin", ("POST", "/api/contribute/preview"): "admin", ("POST", "/api/contribute/send"): "admin"}
)

REVIEW_PORT = int(os.environ.get("REVIEW_PORT", "8842"))
UI_DIST = Path(__file__).resolve().parent / "web" / "dist"
_AUDIO_SLOTS = threading.BoundedSemaphore(2)
AUDIO_MAX_SECONDS = 20


# Beside DECISIONS_DIR rather than inside it: that directory is the artifact a user may
# later publish or sync, and a credential must not ride along with it.
def token_dir_for(decisions_dir: str) -> str:
    """Where the token lives: beside DECISIONS_DIR, never inside it and never at /.

    Beside, because DECISIONS_DIR is the artifact a user may later publish or sync, and a
    credential must not ride along with it. Never at the filesystem root, because
    os.path.dirname("/decisions") is "/" -- truthy, so an `or "/config"` fallback silently
    does not fire and the credential is written to /review_token."""
    parent = os.path.dirname((decisions_dir or "").rstrip("/"))
    return parent if parent not in ("", "/") else "/config"


TOKEN_DIR = token_dir_for(os.environ.get("DECISIONS_DIR", "/config/decisions"))
ROOTS = os.environ.get("MERGE_ROOTS", "/data/Media/Anime Library").split(":")
# Read routes are ungated by design, and each one resolved a stem by walking the whole media
# root. On a 20,000-episode library over CIFS that is a full recursive walk per
# unauthenticated request. Cached with a SHORT ttl rather than forever, so an episode
# generated mid-session still appears without restarting the container.
STEMS_TTL = float(os.environ.get("REVIEW_STEMS_TTL", "30"))
# ...but a TTL that expires faster than the walk it is hiding is not a cache at all. Measured
# 2026-08-28: 297s over 989 episodes against a 30s TTL, so every request re-walked the whole
# tree and the cache had never once been hit. The cost is a property of someone else's
# filesystem, so the floor stays configurable and the ceiling is derived from what the walk
# actually took. A list this expensive to rebuild is allowed to be an hour stale; a fresh
# episode still appears within that, and immediately on restart.
STEMS_TTL_FACTOR = float(os.environ.get("REVIEW_STEMS_TTL_FACTOR", "20"))


class _StemsCache(tuple):
    """(expiry, stems, filled_at) plus the roots/config key that produced it; one object so the key and list swap atomically.

    ``ttl`` is the lifetime the walk alone earned, without any queue reads."""

    def __new__(cls, expiry, stems, filled_at, key, ttl=STEMS_TTL):
        obj = super().__new__(cls, (expiry, stems, filled_at))
        obj.key = key
        obj.ttl = ttl
        return obj


_STEMS_CACHE = None  # _StemsCache or (expiry, stems, filled_at); filled_at is the walk START (monotonic) for /api/status
# One episode's open queue, filled by the same pass that discovers the episodes and dropped
# when that pass is redone. The index reads every episode's queue jsonl AND its conf.json --
# ~200s across the live library, on top of the walk.
#
# NOT validated per request. The first version stat-ed both files each time to check
# freshness and that measured 176s warm: 989 episodes x 2 stats x ~90ms, almost exactly the
# read it was avoiding. On a mount like this ANY per-episode touch costs the same, so
# validation cannot be cheaper than the thing validated. The cache is therefore tied to the
# walk's lifetime, and a WRITE drops the one stem it wrote -- the writer knows which, and
# dropping everything would make each save cost a full walk exactly when the reviewer is
# working.
#
# Deliberately holds the entries BEFORE the decisions store is consulted. The store is one
# small file read per request, so a verdict shows up everywhere immediately.
_QUEUE_CACHE: dict = {}
# stem -> queue sidecar mtime as ISO 8601 UTC (None when unreadable). Filled and dropped with _QUEUE_CACHE: a stat per episode
# on every index call is exactly the touch that cache exists to avoid.
_QUEUE_MTIME: dict = {}
# stem -> missing delivered sidecar path (or None). Filled during the same cached stems walk as the
# queue cache, so a warm /api/episodes does not touch the media tree per episode; cleared with that
# walk and for one stem by forget(). The walk uses its directory listing to skip the stamp read when
# a sidecar at the current suffix is present; only an episode without one reads its stamp.
_MISSING_SIDECARS: dict = {}
_MISSING_KEY = None
CONF_SUFFIX = ".dubtitles.conf.json"
# One walk at a time: requests that find no usable list share the one in progress (#393).
_WALK_LOCK = threading.Lock()
# Guards the swap of a finished walk's caches against a write that lands while it runs. Never held across media I/O.
_CACHE_LOCK = threading.Lock()
# True while the warm thread is at work: whatever list there is stays served, expired or not.
_REFRESHING = False
# The stems written during that walk, or None outside one. What the walk had already read for them is dropped at the swap.
_DIRTY: set | None = None


# 0.0.0.0 because the container is the point -- the operator reaches this from their LAN.
# That is exactly why an unset REVIEW_TOKEN generates one instead of meaning "open".
REVIEW_BIND = os.environ.get("REVIEW_BIND", "0.0.0.0")
# [F-4] How many requests may be in flight. The Handler.timeout below bounds how LONG one
# unauthenticated request can hold a worker; this bounds HOW MANY. ThreadingHTTPServer
# spawns a daemon thread per connection with no cap of its own, so without this a LAN client
# opens many at once and each dies after the deadline rather than never -- an indefinite pin
# becomes a sustained churn. A review is one person clicking buttons; 16 is generous.
MAX_CONCURRENT = int(os.environ.get("REVIEW_MAX_CONCURRENT", "16"))
# The token minted this process. review_auth.key_matches() calls resolve_token() per request, so without
# this a persistence failure would mint a FRESH random token every time -- none of them the
# one printed at startup -- and every write would 401 forever, including for the operator
# holding the logged token. Failing closed is right; failing closed against yourself is not.
_GENERATED = None

# Which verdicts the reviewer may give, per queue entry. Not cosmetic: `accept` on an entry
# the gate REFUSED would be a `force` with no distinct record, and counting forces is the
# only way anyone will later learn how often the gate was wrong.
OFFERED = {
    ("repair_applied", "accepted"): ("accept", "reject", "correct"),
    ("repair", "rejected_guard"): ("force", "reject", "correct"),
    ("repair", "rejected_name_invented"): ("force", "reject", "correct"),
    ("repair", "rejected_name_part"): ("force", "reject", "correct"),
    ("repair", "decision_unfittable"): ("correct", "reject"),
    # An approval the model orphaned by proposing different wording for the same line
    # (usually a REPAIR_MODEL change). The reviewer is being asked to rule again, on the
    # NEW proposal, so this is the same choice they had the first time -- `force` included,
    # because the new wording may trip a gate the old wording did not.
    ("repair", "verdict_stale_proposal"): ("accept", "force", "reject", "correct"),
}
DEFAULT_OFFERED = ("reject", "correct")


def auth_required(token_dir: str = "") -> bool:
    """False ONLY when REVIEW_AUTH=off. An empty REVIEW_TOKEN is treated as unset."""
    return os.environ.get("REVIEW_AUTH", "") != "off"


def resolve_token(token_dir: str = "") -> str:
    """The token: the env var, else the persisted one, else a fresh one written 0600.

    Persisted so a restart does not lock the operator out of their own queue, and 0600
    because the media tree this process writes to is deliberately group-writable."""
    global _GENERATED
    d = token_dir or TOKEN_DIR
    env = os.environ.get("REVIEW_TOKEN")
    if env:
        return env
    path = os.path.join(d, "review_token")
    try:
        existing = open(path, encoding="utf-8").read().strip()
        if existing:
            return existing
    except OSError:
        pass
    if _GENERATED:
        return _GENERATED  # persistence failed earlier; keep the one already printed
    tok = secrets.token_urlsafe(32)
    _GENERATED = tok
    try:
        os.makedirs(d, exist_ok=True)
        # 0600 from the moment it exists, via a temp file plus os.replace -- the same
        # atomic idiom decisions.save and unresolved._rewrite use. A direct O_TRUNC write
        # leaves a window where the file exists and is empty, and a reader in that window
        # regenerates a second token that only one of the two writers will keep.
        fd, tmp = tempfile.mkstemp(dir=d, prefix="review_token.", suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(tok + "\n")
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
        log(f"review server: generated an access token, stored {path} (0600)")
        log(f"review server: token = {tok}")  # printed ONCE, at startup, to the operator's own log
    except OSError as e:
        log(f"review server: could not persist a token ({e}); it holds for this process only")
        log(f"review server: token = {tok}")
    return tok


review_auth.set_token_fallback(lambda: resolve_token())  # until a key file exists, the 0.2.x review token IS the API key


def announce_token(token_dir: str = "", bind: str = "") -> None:
    """Say WHERE the token is on every start; say what it IS only when it is new.

    resolve_token prints the value at the moment it generates one, and never again -- so an
    operator returning after the container log had rotated had no way to find it short of
    knowing the docker exec incantation. A path and a command are not a credential.

    Also warns, loudly, on the one combination the module docstring calls "the operator's
    decision about their own network" but the README never mentions: REVIEW_AUTH=off on
    the default 0.0.0.0 bind. An empty REVIEW_TOKEN is no longer enough to trigger this --
    only REVIEW_AUTH=off does -- so an operator who finds it in a forum thread (the natural
    answer to "my token never arrived, I restarted before I saw it") should still see the
    risk in their own logs, not only in source they may never read."""
    d = token_dir or TOKEN_DIR
    if not auth_required(d) and (bind or REVIEW_BIND) == "0.0.0.0":
        log(
            "review server: WARNING — REVIEW_AUTH=off (auth disabled) and REVIEW_BIND is "
            "0.0.0.0: every write route is open to anything that can reach this port. "
            "Unset REVIEW_AUTH, or set REVIEW_BIND to a host-only address, unless this "
            "network is one you fully trust."
        )
    if "REVIEW_TOKEN" in os.environ:
        log("review server: using REVIEW_TOKEN from the environment")
        return
    path = os.path.join(d, "review_token")
    log(f"review server: token file {path} (0600, root) — read it with:")
    log("review server:   docker exec <container> cat " + path)


# A request target after whitespace -- origin-form (/path) or absolute-form (scheme://host/path) -- and the query that
# follows it, whatever the method token (PROPFIND, lowercase get, M-SEARCH...).
_REQUEST_LINE_QUERY = re.compile(r'(\s(?:[A-Za-z][A-Za-z0-9+.-]*://[^\s"?/]*)?/[^\s"?]*)\?[^\s"]*')
# Write routes added with the webui whose body must be JSON: garbage is a 400 there. The inbox routes keep their old
# lenient reading (unparseable becomes an empty body).
_JSON_REQUIRED = frozenset(
    (
        ("POST", "/api/requests"),
        ("PUT", "/api/schedule"),
        ("PUT", "/api/settings"),
        ("POST", "/api/settings/test"),
        ("POST", "/api/settings/reset"),
        ("POST", "/api/glossary"),
        ("POST", "/api/glossary/wiki-test"),
        ("POST", "/api/contribute/preview"),
        ("POST", "/api/contribute/send"),
        ("POST", "/api/users"),
        ("PUT", "/api/me/password"),
    )
)
# (method, path) -> handler(body) for routes the role table marks admin; route_full has already checked the role. Tests
# register a probe here.
ADMIN_ROUTES: dict = {}


def _anime_root():
    """ANIME_ROOT from the environment at call time (None lets review_requests apply its own default)."""
    return os.environ.get("ANIME_ROOT") or None


# Builder-affecting writes (admin role, enforced by route_full before these run).
ADMIN_ROUTES[("POST", "/api/requests")] = lambda body: review_requests.handle(
    "POST", "/api/requests", body, anime_root=_anime_root()
)
ADMIN_ROUTES[("POST", "/api/glossary/wiki-test")] = review_glossary.wiki_test
ADMIN_ROUTES[("PUT", "/api/schedule")] = lambda body: review_requests.handle(
    "PUT", "/api/schedule", body, anime_root=_anime_root()
)


def _contribute_preview(body: dict) -> tuple:
    """POST /api/contribute/preview: what would be sent for one episode, one show's glossary (#223) or one flag (#231)."""
    if body.get("kind") == "glossary":
        return 200, contribute.preview_glossary(body.get("show"))
    if body.get("kind") == "flag":
        return 200, contribute.preview_flag(body.get("show"), body.get("field"), body.get("entry"), body.get("value"))
    if body.get("kind") != "lines":
        return 400, {"error": "kind must be lines, glossary or flag"}
    ep = _resolve(str(body.get("stem", "")))
    if ep is None:
        return 200, {"state": "refused", "reasons": ["unknown_episode: unknown episode"]}
    return 200, contribute.preview_lines(ep, _store_for(ep, {}))


ADMIN_ROUTES[("GET", "/api/contribute")] = lambda _query: (200, {"enabled": contribute.enabled()})
ADMIN_ROUTES[("POST", "/api/contribute/preview")] = _contribute_preview
ADMIN_ROUTES[("POST", "/api/contribute/send")] = lambda body: (200, contribute.send(body.get("token"), body.get("confirmed")))


def _stems_ttl(elapsed: float) -> float:
    """How long the stem list stays valid, given what discovering it cost."""
    return max(STEMS_TTL, elapsed * STEMS_TTL_FACTOR)


def _read_queue(stem: str) -> list:
    """One episode's primary, still-live queue entries, from its files."""
    return unresolved.live_only(stem, unresolved.pending(stem, primary_only=True))


def open_entries(stem: str) -> list:
    """This episode's primary, still-live queue entries. Read once per walk, then held.

    NOT filtered by the decisions store. That file is small, is read once per request, and
    changes on every save -- so filtering stays live and a verdict is reflected everywhere
    the moment it lands. Callers apply unresolved.undecided themselves."""
    entries = _QUEUE_CACHE.get(stem)  # one lookup: a refresh can swap the dict between two
    if entries is None:
        entries = _QUEUE_CACHE[stem] = _read_queue(stem)
    return entries


def forget_queue(stem: str) -> None:
    """Drop one episode's cached queue, so the next open_entries reads the file."""
    with _CACHE_LOCK:
        _QUEUE_CACHE.pop(stem, None)
        _QUEUE_MTIME.pop(stem, None)
        if _DIRTY is not None:
            _DIRTY.add(stem)


def forget(stem: str) -> None:
    """Drop one episode's cached queue and sidecar state, after writing to it."""
    forget_queue(stem)
    _MISSING_SIDECARS.pop(stem, None)


def _stems_cache_key():
    """What the walk's result depends on: the configured media roots and the sidecar mirror config."""
    return (tuple(ROOTS), common.MEDIA_ROOT, common.OUTPUT_ROOT)


def _missing_sidecar_path(stem: str) -> str | None:
    """The delivered sidecar a valid current stamp names when that file is gone, else None.

    Sidecar mode only (mux mode is unchanged). Used by the episode page and by the index during
    the cached stems walk, so callers share one definition of "missing and askable".
    """
    if common.current_output_mode() != "sidecar":
        return None
    stamp = common.read_stamp(stem + common.STAMP_SUFFIX)
    video = common.find_video(stem)
    if not (isinstance(stamp, dict) and video and common.stamp_valid(stamp, video)):
        return None
    return common.missing_delivered_sidecar(stem, stamp)


def _walk_library() -> tuple:
    """Walk MERGE_ROOTS: (every episode stem, {stem: missing delivered sidecar or None})."""
    out = []
    missing: dict = {}
    sidecar_suffix = None
    if common.current_output_mode() == "sidecar":
        try:
            sidecar_suffix = common.output_suffix()
        except ValueError:
            sidecar_suffix = None
    for root in ROOTS:
        # generate.py writes conf.json through out_for(), so with OUTPUT_ROOT set it sits under the mirrored tree, not beside
        # the video. Walk both; a stem is always the MEDIA path (what unresolved.py and every route key on).
        walks = [(root, "")]
        mirrored = common.out_path(root)
        if mirrored != root:
            walks.append((mirrored, mirrored))
        for walk_root, mirror in walks:
            if not os.path.isdir(walk_root):
                continue
            real_root = os.path.realpath(walk_root)
            for dp, _dns, fs in common.walk_library(walk_root, on_skip=common.report_skipped):
                names = set(fs)
                for f in fs:
                    if not f.endswith(CONF_SUFFIX):
                        continue
                    full = os.path.join(dp, f)
                    # os.walk does not follow symlinked DIRECTORIES but does list symlinked
                    # FILES. The media tree is deliberately group-writable, so a planted
                    # symlink would otherwise put a path outside the roots into the allow-list
                    # that every route trusts -- and handle_apply would follow it back out.
                    if not os.path.realpath(full).startswith(real_root + os.sep):
                        continue
                    stem = full[: -len(CONF_SUFFIX)]
                    if mirror:  # back from the OUTPUT_ROOT copy to the media path
                        stem = common.media_path(stem)
                    out.append(stem)
                    if sidecar_suffix is None or mirror:
                        continue
                    base = os.path.basename(stem)
                    if base + common.STAMP_SUFFIX not in names:
                        missing[stem] = None
                    elif any(base + sidecar_suffix + ext in names for ext in (".ass", ".srt")):
                        # A current-suffix sidecar is present: no stamp read needed.
                        missing[stem] = None
                    else:
                        missing[stem] = _missing_sidecar_path(stem)
    return sorted(set(out)), missing


def _served_stems(key) -> list | None:
    """The cached list, when a request may still be answered from it: unexpired, or the warm thread is at work on it."""
    cache = _STEMS_CACHE
    # A seeded plain tuple has no key and is used as-is.
    if cache and getattr(cache, "key", key) == key and (_REFRESHING or time.monotonic() < cache[0]):
        return cache[1]
    return None


def known_stems(refresh: bool = False) -> list:
    """Every episode stem this process can see, discovered by walking MERGE_ROOTS.

    The allow-list for every route. A stem is a FILE PATH, so honouring one from a request
    would let any caller read or overwrite anything this root process can reach.

    ``refresh=True`` (the warm thread) walks even while the cached list is valid, and goes on
    serving it until the new one is complete."""
    key = _stems_cache_key()
    if not refresh and (stems := _served_stems(key)) is not None:
        return stems
    with _WALK_LOCK:
        if not refresh and (stems := _served_stems(key)) is not None:
            return stems  # the walk we waited for
        return _fill_stems(key, refresh)


def _fill_stems(key, refresh: bool) -> list:
    """Walk and swap the new caches in. Called with _WALK_LOCK held."""
    global _STEMS_CACHE, _QUEUE_CACHE, _QUEUE_MTIME, _MISSING_SIDECARS, _MISSING_KEY, _DIRTY
    now = time.monotonic()
    # A list is being served meanwhile, so read the new queues too before swapping: otherwise requests would pay for them.
    aside = refresh and _STEMS_CACHE is not None and getattr(_STEMS_CACHE, "key", key) == key
    if aside:
        with _CACHE_LOCK:
            _DIRTY = set()
    try:
        stems, missing = _walk_library()
        ttl = _stems_ttl(time.monotonic() - now)  # the walk alone: the queue reads below must not be multiplied
        queues = {stem: _read_queue(stem) for stem in stems} if aside else {}
        with _CACHE_LOCK:
            for stem in _DIRTY or ():
                queues.pop(stem, None)
                missing.pop(stem, None)
            # Filled together, swapped together. Nothing else expires a queue entry, so a re-repaired
            # episode would otherwise keep its old queue until the container restarted.
            _QUEUE_CACHE, _QUEUE_MTIME = queues, {}
            _MISSING_SIDECARS, _MISSING_KEY = missing, key
            # The list goes last, as one assignment: a reader never sees it paired with another fill's timestamp. ``now`` is
            # the walk START -- the list describes the tree as the walk saw it from then on, not as of when it finished.
            # An EXPIRY, not a stamp: how long this list stays good depends on what it cost.
            _STEMS_CACHE = _StemsCache(time.monotonic() + ttl, stems, now, key, ttl)
    finally:
        _DIRTY = None
    return stems


def _resolve(stem: str):
    """The normalised stem, only when it is one the server itself discovered.

    A request string only selects an entry from known_stems(); the returned path comes from the
    discovered stem and is passed through common.contain_under against that stem's own directory,
    the abspath-plus-prefix form CodeQL's path-injection query recognises. Crafted stems, dot
    segments and paths outside the discovered entry are refused before any path expression uses
    them, and the normalisation is lexical so OUTPUT_ROOT symlinked layouts keep working.
    """
    for known in known_stems():
        if stem == known:
            try:
                return common.contain_under(os.path.dirname(known) or os.sep, known)
            except ValueError:
                return None
    return None


def _store_for(stem: str, cache: dict) -> dict:
    """This episode's show store, loaded once per show per request.

    The index walks the whole library -- 294 episodes on the live one -- and a store load
    per episode would be 294 reads of a handful of files. Read at CALL time, not bound as a
    default, for decisions.load's reason: DECISIONS_DIR is captured in its signature at
    import, so the mount cannot be redirected after this module loads unless passed through."""
    show = show_for(stem)
    if show not in cache:
        cache[show] = decisions.load(show, decisions.DECISIONS_DIR) if show else {}
    return cache[show]


def _card_rows(stem: str) -> list:
    """This episode's stored cards, for display only; empty when unreadable or malformed."""
    try:
        with open(common.out_path(stem + CONF_SUFFIX), encoding="utf-8") as f:
            cards = json.load(f)
    except (OSError, ValueError, TypeError):
        return []
    if not isinstance(cards, list) or decisions.card_start_problem(cards):
        return []
    return [c for c in cards if isinstance(c, dict)]


def _removed_lines(stem: str, removals: list) -> list:
    """The removed lines the review page lists, with the exact card text when it still matches."""
    cards = _card_rows(stem) if removals else []
    rows = []
    for removal in removals:
        text = str(removal.get("orig", ""))
        matches, _unmatched = decisions.match_removals_to_cards([removal], cards) if cards else (set(), [])
        if len(matches) == 1:
            text = str(cards[next(iter(matches))].get("text", text))
        rows.append(
            {
                "id": decisions.removal_id(removal),
                "text": text,
                "line_start": decisions._optional_number(removal.get("line_start")),
                "line_end": decisions._optional_number(removal.get("line_end")),
                "reason": removal.get("reason", ""),
                "note": removal.get("note", ""),
            }
        )
    rows.sort(
        key=lambda row: (
            row["line_start"] is None,
            0.0 if row["line_start"] is None else row["line_start"],
            row["text"],
        )
    )
    return rows


def queue_written_at(stem: str):
    """When this episode's queue sidecar was last written, ISO 8601 UTC, or None: the fallback for entries that carry no ts.
    Cached per walk, like the entries it describes."""
    mtimes = _QUEUE_MTIME  # a refresh can swap the dict under us
    if stem not in mtimes:
        try:
            when = datetime.datetime.fromtimestamp(os.path.getmtime(unresolved.path_for(stem)), datetime.timezone.utc)
            mtimes[stem] = when.strftime("%Y-%m-%dT%H:%M:%SZ")
        except OSError:
            mtimes[stem] = None
    return mtimes[stem]


def _undecided_by_stem(stems: list, stores: dict) -> dict:
    """Each stem's open entries that no stored verdict settles.

    unresolved.undecided indexes the whole store on every call, so it is called once per show over that show's entries, not
    once per episode: the cost was episodes x decisions (#391). The rule itself stays in unresolved."""
    queues = {stem: open_entries(stem) for stem in stems}
    by_store: dict = {}
    for stem, entries in queues.items():
        if entries:
            store = _store_for(stem, stores)
            by_store.setdefault(id(store), (store, []))[1].extend(entries)
    still_open = {id(e) for store, entries in by_store.values() for e in unresolved.undecided(entries, store)}
    return {stem: [e for e in entries if id(e) in still_open] for stem, entries in queues.items()}


def handle_index(include_empty: bool = False) -> dict:
    """Every episode with something pending or a missing delivered sidecar, split by what kind of question it is.

    ADMITTED and REFUSED are not the same job and one number for both misleads. An admitted
    repair is a change nothing checked the meaning of -- it SHIPPED, and `factory -> needle`
    passes every gate; that is the reason this whole loop exists. A refusal means the ASR
    text shipped, which is the safe outcome, and reviewing it asks the audit question of
    whether the guard was too strict. Measured on the live library 2026-08-27: 8,662 pending
    items, every one of them a refusal and none an admitted repair -- a single count read as
    thousands of the urgent kind.

    A delivered episode whose sidecar was deleted is listed too, with pending 0, so the review
    page's Make subtitle again action is reachable even when nothing is left to rule on. Its
    missing state comes from the cached stems walk (one stamp read at most per walk, only for
    stems without a current-suffix sidecar), so warm index requests add no per-file work.

    ``include_empty=True`` (the page's explicit "nothing to review" toggle) also lists every
    other known stem with zero work, so every episode's cards can be opened. It uses the same
    loop and never reads an episode's conf.json; the default call keeps its original list and
    cost unchanged."""
    out, stores = [], {}
    stems = known_stems()
    snap = _STEMS_CACHE
    cache_key = getattr(snap, "key", None)
    cached = snap is not None and cache_key == _stems_cache_key() and _MISSING_KEY == cache_key and stems is snap[1]
    sidecar_mode = common.current_output_mode() == "sidecar"
    # A verdict settles the LINE, show-wide, not the one queue row that raised it. The
    # opening song is 24 episodes of the same question; without this the count here
    # keeps promising work that the episode page no longer has.
    still_open = _undecided_by_stem(stems, stores)
    for stem in stems:
        live = still_open[stem]
        store = _store_for(stem, stores)
        removable = decisions.removals_for(store, stem)
        restoring = decisions.restores_for(store, stem)
        saved_record = (store.get("review_records") or {}).get(_episode_key(stem))
        review_status = None
        if isinstance(saved_record, dict):
            try:
                review_status = review_record.manifest_status(saved_record)
            except review_record.ReviewRecordError:
                review_status = None
        missing_path = None
        if sidecar_mode:
            if cached and stem in _MISSING_SIDECARS:
                missing_path = _MISSING_SIDECARS[stem]
            else:
                missing_path = _missing_sidecar_path(stem)
                if cached:
                    _MISSING_SIDECARS[stem] = missing_path
        if not live and missing_path is None and not removable and not restoring and review_status is None:
            if not include_empty:
                continue
        admitted = sum(1 for e in live if e.get("stage") == "repair_applied")
        season = os.path.basename(os.path.dirname(stem))
        # Entries written before they were stamped have no ts; the sidecar's mtime stands in only when none of these has one.
        stamps = [e["ts"] for e in live if isinstance(e.get("ts"), str) and e["ts"]]
        oldest_at = (min(stamps) if stamps else queue_written_at(stem)) if live else None
        out.append(
            {
                "stem": stem,
                "name": os.path.basename(stem),
                # Path-derived for DISPLAY only. decisions.show_for is the identity the store
                # and the gate key on, but it needs a glossary to resolve and returns "" when
                # there is none -- a page that silently dropped those episodes would be worse
                # than one whose grouping label is occasionally a directory name.
                "season": season,
                "show": os.path.basename(os.path.dirname(os.path.dirname(stem))),
                "pending": len(live),
                "admitted": admitted,
                "refused": len(live) - admitted,
                "removed": len(removable),
                "restoring": len(restoring),
                "oldest_pending_at": oldest_at,
                "missing_sidecar": missing_path is not None,
                "missing_sidecar_name": os.path.basename(missing_path) if missing_path else "",
                "review_status": review_status,
            }
        )
    # Most admitted first. With everything at 0 the flat list had no meaningful order at all,
    # so the episode that gains an accepted repair has to surface without being hunted for.
    out.sort(key=lambda e: (-e["admitted"], -e["refused"], e["name"]))
    return {"episodes": out}


# Leading/trailing only. `don't` and `it's` are ONE word each; stripping punctuation inside
# them would split most contractions and file them as word changes -- the exact 78% this
# ordering exists to push down the page.
_TRIM = string.punctuation + "\u2014\u2013\u2026\u201c\u201d\u00ab\u00bb\u00a1\u00bf"


def _words(text: str) -> list:
    """The word sequence, with punctuation and case discarded.

    The apostrophe fold is decisions.key's, for decisions.key's reason: U+2019 and U+0027 are
    two renderings of one character and English dub dialogue is mostly contractions."""
    folded = (text or "").replace(chr(0x2019), chr(0x27)).lower()
    # A DASH separates, a HYPHEN does not. This stage's commonest single act is turning a
    # run-on into sentences, and `it--that's` becoming `it. That's` adds a token on one side
    # only; filed as a word change, pure punctuation would sort to the top of the queue. The
    # hyphen is left alone because Flame-Flame, non-stop and CP-0 are one word each.
    for sep in ("\u2014", "\u2013", "\u2026"):
        folded = folded.replace(sep, " ")
    return [w for w in (t.strip(_TRIM) for t in folded.split()) if w]


# Worst first. `words` is where the flame-flame deletion lives -- ratio 0.88 inside a 0.6-1.5
# band, shorter so fits_card passes, no new token for invents_name to see: accept_repair
# cannot detect it, and on an unanchored card neither can anything downstream.
RISK_ORDER = {"words": 0, "substitution": 1, "punctuation": 2}

# What the reviewer is being asked to look for, in that order.
RISK_LABEL = {
    "words": "a word added or dropped",
    "substitution": "a word swapped",
    "punctuation": "punctuation only",
}


def risk_class(original: str, proposed: str) -> str:
    """What the repair actually DID, as the axis the queue is ordered on.

    Measured over the 682 admitted repairs of the 2026-08-28 run: 529 punctuation, 85
    substitution, 68 words. Every regression in the owner's 45-line read changed a word;
    none of the 529 could. This is NOT a safety gate -- accept_repair already ran and
    admitted all of these -- it is the reading order that puts the reviewer's attention
    where a mistake is still possible."""
    a, b = _words(original), _words(proposed)
    if a == b:
        return "punctuation"
    return "substitution" if len(a) == len(b) else "words"


def hms(seconds) -> str:
    """A card start as a seek target. Hours only when there are hours."""
    total = int(float(seconds))
    h, m, sec = total // 3600, (total // 60) % 60, total % 60
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m}:{sec:02d}"


def _triage_key(e: dict) -> tuple:
    """Stage, then risk, then position in the episode.

    STAGE OUTRANKS RISK, and that is the point: an admitted repair SHIPPED with nothing
    checking its meaning, while a refusal means the ASR text shipped -- the safe outcome --
    and asks the separate audit question of whether the guard was too strict. Ordering the
    two together by risk would make the reviewer change jobs line by line. Time last, so a
    bucket reads in episode order and the reviewer scrubs forwards."""
    return (
        0 if e.get("stage") == "repair_applied" else 1,
        RISK_ORDER.get(e.get("risk", ""), 1),
        (e.get("starts") or [float("inf")])[0],
        e["index"],
    )


def entry_id(entry: dict) -> str:
    """Identity of the exact question, independent of its position in a rewritten queue."""
    fields = [entry.get(k, "") for k in ("stage", "reason", "original_text", "proposed_text")]
    return hashlib.sha256(json.dumps(fields, ensure_ascii=False).encode()).hexdigest()[:24]


def _decorate(stem: str, e: dict, index: int, starts: dict, context: dict | None = None) -> dict:
    """One queue entry as the page needs it: its own index, what may be done to it, whether
    doing it is reversible, what the repair changed, where in the episode to hear it, and
    the cards either side of it."""
    d = dict(e)
    d["index"] = index
    d["id"] = entry_id(e)
    d["risk"] = risk_class(e.get("original_text", ""), e.get("proposed_text", ""))
    # DERIVED, not stored: repair.py records no timing on an accepted repair. Every card the
    # line appears on, because duplicate-pair suppression makes repeats a single entry.
    d["starts"] = starts.get(decisions.key(e.get("original_text", "")), [])
    # A card is not a sentence: reflow splits on duration and line length, so a queued line
    # routinely starts or ends mid-clause and cannot be judged on its own. Same key as
    # `starts`, one entry per occurrence, so context and seek target stay paired.
    d["context"] = (context or {}).get(decisions.key(e.get("original_text", "")), [])
    d["offered"] = [*OFFERED.get((str(e.get("stage", "")), str(e.get("reason", ""))), DEFAULT_OFFERED), "remove"]
    # No reference means nothing downstream can repair this card again -- a bad force here
    # is permanent. Every S31 card is unanchored, so this is the common case, not an edge.
    d["permanent"] = not (e.get("reference") or "").strip()
    return d


def _dedupe_identical(entries: list) -> list:
    """Collapse entries that are the SAME recorded event to one, keeping the first.

    unresolved.record() is a deliberate O(1) append (its own docstring: the array version
    was O(n^2) I/O on a path that fires ~86x per episode), not an upsert -- so calling
    repair.py again on an episode still holding open queue entries (a glossary
    improvement, a model swap -- exactly the rerun this pipeline is supposed to support)
    appends a second identical line rather than updating the first. Safe to collapse for
    DISPLAY only: unresolved.undecided() already treats a text pair as settled everywhere
    once ANY one occurrence is decided, so the redundant siblings need no separate
    resolution of their own -- they vanish with the one row a reviewer actually answers.

    Also fixes a real bug this masked: items.index(e) cannot tell identical dicts apart,
    so every duplicate row was already secretly resolving the SAME (first) index -- a
    reviewer deciding what looked like row 2 of 4 was actually deciding row 1."""
    seen: set = set()
    out = []
    for e in entries:
        key = (e.get("stage"), e.get("reason"), e.get("original_text"), e.get("proposed_text"))
        if key in seen:
            continue
        seen.add(key)
        out.append(e)
    return out


def _episode_key(stem: str, show: str | None = None) -> str:
    """The public show/season/episode key used for this episode's local review record."""
    show = show or show_for(stem) or os.path.basename(os.path.dirname(os.path.dirname(stem))) or "Show"
    season = os.path.basename(os.path.dirname(stem)) or "Season"
    title = os.path.basename(stem) or "Episode"
    # A record key is public text: bytes of a file name that are not UTF-8 become U+FFFD, which review_record accepts (#402).
    return os.fsencode(f"{show}/{season}/{title}").decode("utf-8", "replace")


def _install_secret() -> str | None:
    """The install's review peer secret, stored beside DECISIONS_DIR (never inside it)."""
    directory = token_dir_for(decisions.DECISIONS_DIR)
    path = os.path.join(directory, "review_install_secret")
    try:
        with open(path, encoding="utf-8") as f:
            value = f.read().strip()
        if len(value) == 64:
            int(value, 16)
            return value
    except (OSError, ValueError):
        pass
    value = review_record.new_install_secret()
    try:
        os.makedirs(directory, exist_ok=True)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(value + "\n")
        return value
    except FileExistsError:
        try:
            with open(path, encoding="utf-8") as f:
                value = f.read().strip()
            if len(value) == 64:
                int(value, 16)
                return value
        except (OSError, ValueError):
            pass
        return None
    except OSError:
        return None


def _open_queue(ep: str, store: dict) -> list:
    """The episode's open primary queue after stored verdicts and duplicate collapsing."""
    # Read again, not from the walk's cache: the pipeline rewrites queues between walks, and a declare or a line verdict
    # judged against rows that are gone, or without ones just queued, is wrong. One episode costs one read.
    forget_queue(ep)
    wanted = open_entries(ep)
    wanted = unresolved.undecided(wanted, store)
    return _dedupe_identical(wanted)


def _record_snapshot(stem: str, show: str, store: dict, plan: dict, queue, *, create: bool = False):
    """Reconcile this episode's local review record against the current effective lines.

    Returns (record, notice, episode_key, needs_save). With create=False a brand-new record
    is returned but not persisted (reads stay read-only until the reviewer acts)."""
    key = _episode_key(stem, show)
    subtitle = review_apply.local_subtitle(plan["cards"])
    cards = [{"start_ms": c["start_ms"], "end_ms": c["end_ms"], "text": c["text"]} for c in plan["cards"]]
    records = store.get("review_records") or {}
    prior_raw = records.get(key) if isinstance(records, dict) else None
    prior = None
    if prior_raw is not None:
        try:
            prior = review_record.validate_record(prior_raw)
        except review_record.ReviewRecordError:
            prior = None
    dropped_reason = None
    if prior is not None:
        try:
            rec = review_record.reconcile(prior, subtitle, cards)
        except review_record.ReviewRecordError:
            rec = review_record.legacy_record(key, subtitle, cards)
        if prior.get("declared_reviewed") is not None and rec.get("declared_reviewed") is None:
            dropped_reason = "a card changed since the episode was declared fully reviewed"
    else:
        rec = review_record.legacy_record(key, subtitle, cards)
    notices = store.get("review_notices") or {}
    notice = notices.get(key) if isinstance(notices, dict) else None
    if dropped_reason is not None:
        notice = {"declaration_dropped": True, "reason": dropped_reason}
        store.setdefault("review_notices", {})[key] = dict(notice)
    needs_save = False
    if prior_raw is not None and (prior != rec or dropped_reason is not None):
        needs_save = True
    if create and prior_raw is None:
        needs_save = True
    if needs_save and (create or prior_raw is not None):
        store.setdefault("review_records", {})[key] = rec
    return rec, notice, key, needs_save


def _line_rows(plan: dict, record: dict, queued_indices: set) -> list:
    lines = []
    for index, (card, line) in enumerate(zip(plan["cards"], record["lines"], strict=False)):
        lines.append(
            {
                "id": line["id"],
                "start": card["start"],
                "end": card["end"],
                "text": card["text"],
                "original_text": card["original_text"],
                "checked": line["checked"],
                "queued": index in queued_indices,
                "correction": card.get("correction"),
                "fits": card.get("fits", True),
            }
        )
    return lines


def _review_state(plan: dict, record: dict, open_count: int, notice) -> dict:
    blockers = []
    if open_count:
        blockers.append(f"{open_count} queued line{'s' if open_count != 1 else ''} still open")
    for item in plan.get("unfittable", []):
        blockers.append(f"Correction for the line at {hms(item.get('start', 0))} does not fit its card and is not on screen")
    stale = plan.get("stale_changes", [])
    if stale:
        one = len(stale) == 1
        blockers.append(
            f"{len(stale)} stale saved change{'' if one else 's'} "
            f"no longer match{'es' if one else ''} a card; discard before declaring"
        )
    if plan.get("unapplied"):
        blockers.append("Saved corrections or removals are not in the last Apply yet; apply saved decisions before declaring")
    if record.get("declared_reviewed") is not None:
        blockers.append("Episode is already declared fully reviewed")
    if not record["lines"]:
        blockers.append("Episode has no spoken lines to declare")
    status = review_record.manifest_status(record)
    return {
        "status": status,
        "line_count": len(record["lines"]),
        "checked_count": sum(1 for line in record["lines"] if line["checked"]),
        "declared_reviewed": record.get("declared_reviewed"),
        "can_declare": not blockers,
        "blocked_reason": "; ".join(blockers) if blockers else None,
        "declaration_dropped": bool(notice),
        "declaration_dropped_reason": notice.get("reason") if isinstance(notice, dict) else None,
    }


def handle_episode(stem: str, all_reasons: bool = False) -> dict:
    """One episode's queue. Primary view by default; the full unresolved walk on request."""
    ep = _resolve(stem)
    if ep is None:
        return {"error": "unknown episode"}
    items = unresolved.items(ep)
    # Entries orphaned by a re-transcription describe text this episode no longer contains.
    # Nothing will re-queue them so nothing will ever resolve them; the mux gate has ignored
    # them since [S-6] and the page was still listing them.
    # Rows and their indexes come from this one read. The walk's cache can hold a row the pipeline has since resolved or
    # reworded, which has no index at all; it is replaced here so the episode list agrees with the page.
    forget_queue(ep)
    wanted = unresolved.live_only(ep, unresolved.pending(ep, primary_only=not all_reasons, entries=items))
    if not all_reasons:
        _QUEUE_CACHE[ep] = wanted
    # Settled elsewhere. Decided once on the episode it first appeared in, a shared line is
    # not a question here -- the same rule mux.held_for_review has applied since [S-6].
    seen = len(wanted)
    store = _store_for(ep, {})
    wanted = unresolved.undecided(wanted, store)
    wanted = _dedupe_identical(wanted)
    starts = unresolved.card_starts(ep)
    context = unresolved.card_context(ep)
    entries = [_decorate(ep, e, items.index(e), starts, context) for e in wanted]
    removals = decisions.removals_for(store, ep)
    if removals:
        for row in entries:
            row_starts = row.get("starts")
            if not row_starts:
                continue
            relevant = [
                r
                for r in removals
                if r.get("orig") == decisions.key(row.get("original_text", ""))
                and r.get("proposed") == decisions.key(row.get("proposed_text", ""))
            ]
            if not relevant:
                continue
            all_cards = _card_rows(ep)
            cards = []
            for start in row_starts:
                card = next(
                    (
                        c
                        for c in all_cards
                        if decisions.key(c.get("text", "")) == decisions.key(row.get("original_text", ""))
                        and decisions._optional_number(c.get("start")) is not None
                        and abs(c.get("start") - start) <= 0.001
                    ),
                    None,
                )
                cards.append(card if card is not None else {"text": row.get("original_text", ""), "start": start})
            removed_idx, _unmatched = decisions.match_removals_to_cards(relevant, cards)
            if removed_idx and len(removed_idx) < len(row_starts):
                keep = [i for i in range(len(row_starts)) if i not in removed_idx]
                row["starts"] = [row_starts[i] for i in keep]
                if isinstance(row.get("context"), list) and len(row["context"]) == len(row_starts):
                    row["context"] = [row["context"][i] for i in keep]
    # Sorted for the READER only: index still addresses the jsonl row, so a verdict posted
    # from the page lands on the same entry whatever order it was displayed in.
    entries.sort(key=_triage_key)
    # A deleted delivered sidecar still has a valid stamp, so the merge pass leaves it alone. The
    # episode page is the only place to ask for it again, and only in sidecar mode (mux mode is unchanged).
    missing = _missing_sidecar_path(ep)
    show = show_for(ep)
    record_key = _episode_key(ep, show)
    plan = review_apply.plan_lines(ep, store, items, record_key=record_key)
    if plan.get("error"):
        return {"error": plan["error"]}
    record, notice, _key, needs_save = _record_snapshot(ep, show, store, plan, items, create=False)
    if needs_save and show:
        with _WRITE_LOCK:
            ddir = decisions.DECISIONS_DIR
            with ExitStack() as held:
                try:
                    held.enter_context(decisions.locked(show, ddir))
                    fresh = decisions.load_strict(show, ddir)
                except decisions.StoreError as error:
                    return {"error": str(error)}
                plan = review_apply.plan_lines(ep, fresh, items, record_key=record_key)
                if plan.get("error"):
                    return {"error": plan["error"]}
                record, notice, _key, needs_save = _record_snapshot(ep, show, fresh, plan, items, create=False)
                if needs_save:
                    decisions.save(fresh, show, ddir)
                    forget(ep)
    queued_indices = review_apply.queued_card_indices(plan["cards"], wanted)
    stale_changes = plan.get("stale_changes", [])
    removed_lines = _removed_lines(ep, removals)
    # Named, not silently dropped -- the same reason the index's toggle names the backlog it
    # conceals. A queue that quietly shrank would read as work lost, not work already done.
    return {
        "stem": ep,
        "name": os.path.basename(ep),
        "entries": entries,
        "settled_elsewhere": seen - len(wanted),
        "missing_sidecar": missing is not None,
        "missing_sidecar_name": os.path.basename(missing) if missing else "",
        "removals": removed_lines,
        "stale_changes": stale_changes,
        "lines": _line_rows(plan, record, queued_indices),
        "review": _review_state(plan, record, len(wanted), notice),
    }


# One writer at a time. Both writes below are read-modify-write over a WHOLE file -- the
# decisions store and the queue jsonl -- and ThreadingHTTPServer serves each connection on
# its own thread, so two open tabs (or one reviewer double-clicking) could interleave and
# lose each other's verdicts with no error anywhere. A review is one person clicking, so the
# contention this serialises is real but tiny.
_WRITE_LOCK = threading.Lock()


def shared_id(show: str, key_orig: str, key_prop: str) -> str:
    """A stable handle for one shared (show, original, proposed) pair: a hash of exactly what one stored verdict settles. Unlike
    a list offset it names the same pair in every tab and on every reload, so a stale page cannot land on a different pair."""
    return hashlib.sha256(json.dumps([show, key_orig, key_prop]).encode()).hexdigest()[:16]


def _shared_rows_with_targets():
    """Build the shared rows and map each row id to the sorted episode stems it lists."""
    groups: dict = {}
    stores: dict = {}
    shows = {stem: show_for(stem) for stem in known_stems()}
    # A decision has nowhere to go without a show, so there is nothing to offer for those.
    still_open = _undecided_by_stem([stem for stem, show in shows.items() if show], stores)
    for stem, entries in still_open.items():
        show = shows[stem]
        for e in entries:
            if e.get("stage") != "repair_applied":
                continue
            orig, prop = e.get("original_text", ""), e.get("proposed_text", "")
            g = groups.setdefault((show, decisions.key(orig), decisions.key(prop)), {"stems": set(), "e": e})
            g["stems"].add(stem)
    rows = []
    targets = {}
    for (show, _ko, _kp), g in groups.items():
        if len(g["stems"]) < 2:
            continue  # a line in one episode is that episode's question, not a shared one
        e = g["e"]
        sid = shared_id(show, _ko, _kp)
        rows.append(
            {
                "id": sid,
                "show": show,
                "original_text": e.get("original_text", ""),
                "proposed_text": e.get("proposed_text", ""),
                "episodes": len(g["stems"]),
                "risk": risk_class(e.get("original_text", ""), e.get("proposed_text", "")),
                "offered": list(OFFERED[("repair_applied", "accepted")]),
            }
        )
        targets[sid] = sorted(g["stems"])
    # Deterministic display order (most-repeated first clears the most work per decision). `pair` is only the row's position in
    # THIS rendering, for the page's sort tie-break: it moves whenever another row disappears, so nothing is ever written by it.
    # What a verdict names is `id`, the hash of the exact text pair, which does not move.
    rows.sort(key=lambda r: (-r["episodes"], RISK_ORDER.get(r["risk"], 1), r["show"], r["original_text"]))
    for i, r in enumerate(rows):
        r["pair"] = i
    return rows, targets


def handle_shared() -> dict:
    """Every still-open line that appears in MORE than one episode, listed once.

    The opening song is the same repair in 24 episodes and the closing song in 23. Read
    per episode that is 23 further decisions carrying no information, and they are mixed in
    with the lines that only exist there. Measured on the live library 2026-08-28: 665 open
    admitted entries against 487 distinct text pairs.

    Grouped on decisions.key of BOTH texts -- the store's own identity -- so what collapses
    here is exactly what one stored verdict settles. It does NOT collapse the same sung line
    transcribed two ways (`our minds will never give up` and `our mods will never give up`
    are 7 episodes each); different ASR text is a different proposal, and a reviewer reading
    one has not read the other.

    Only `repair_applied`. A guard refusal left the ASR text in place and asks the separate
    audit question; batching those across episodes would hide which release they came from."""
    rows, _targets = _shared_rows_with_targets()
    return {"pairs": rows}


_TEXT_FIELD_ERROR = "text, note and reason must each be a string or null; the line stays pending"


def _text_fields(action: dict):
    """A verdict's (text, note, reason), with null or missing meaning "". None when any is another type: str() would store
    "None" or "['x']" as the reviewer's own words."""
    values = [action.get(name) for name in ("text", "note", "reason")]
    if any(v is not None and not isinstance(v, str) for v in values):
        return None
    text, note, reason = (v or "" for v in values)
    return text, note, reason.strip()


def handle_shared_decide(verdicts: list) -> dict:
    """Record verdicts from the shared list. One store write per show.

    A Shared lines ruling records scoped entries for every episode and occurrence the shared
    list shows -- and for no other episode -- and resolves those listed queue rows, so a
    rebuild's own-resolved-queue gate accepts the ruling for every occurrence it names.

    The client sends the stable `id` of a pair this module issued, never the text and never a list offset. A client is not a trust
    boundary, and accepting raw text here would let it write a decision for any line in the show -- including one nobody was ever
    shown. An offset is no better: it names whatever row sits there NOW, so a stale tab would approve a different pair. The id is
    looked up in the list rebuilt UNDER the write lock, so a pair that was decided meanwhile (or no longer shared) is refused as
    stale instead of being written."""
    errors: list = []
    by_show: dict = {}
    with _WRITE_LOCK:
        rows, targets = _shared_rows_with_targets()
        rows_by_id = {r["id"]: r for r in rows}
        for d in verdicts if isinstance(verdicts, list) else []:
            if not isinstance(d, dict):
                errors.append({"id": None, "error": "not a verdict"})
                continue
            sid, verdict = d.get("id"), str(d.get("verdict", ""))
            if not isinstance(sid, str) or sid not in rows_by_id:
                errors.append(
                    {
                        "id": sid if isinstance(sid, str) else None,
                        "error": "stale or unknown shared line: it was decided meanwhile or the page is out of date; reload",
                    }
                )
                continue
            r = rows_by_id[sid]
            if verdict not in r["offered"]:
                errors.append({"id": sid, "error": "verdict not offered for this entry"})
                continue
            fields = _text_fields(d)
            if fields is None:
                errors.append({"id": sid, "error": _TEXT_FIELD_ERROR})
                continue
            text = fields[0]
            if verdict == "correct" and decisions.is_blank(text):
                errors.append({"id": sid, "error": "a correction needs text; the line stays on the page"})
                continue
            by_show.setdefault(r["show"], []).append((r, verdict, text, targets.get(sid, [])))
        saved, ddir = 0, decisions.DECISIONS_DIR
        for show, wanted in by_show.items():
            with ExitStack() as held:
                try:
                    held.enter_context(decisions.locked(show, ddir))
                    store = decisions.load_strict(show, ddir)
                except decisions.StoreError as error:
                    errors.append({"id": None, "error": str(error)})
                    continue
                stored_rows = []
                for r, verdict, text, stems in wanted:
                    orig, prop = r["original_text"], r["proposed_text"]
                    ok = True
                    for stem in stems:
                        starts = unresolved.card_starts(stem).get(decisions.key(orig), [])
                        for line_start in starts or [None]:
                            store = decisions.record(
                                store,
                                orig,
                                prop,
                                verdict,
                                text=text,
                                episode=stem,
                                line_start=line_start,
                                clear_removals=False,
                            )
                            if decisions.lookup_scoped(store, orig, prop, episode=stem, line_start=line_start) is None:
                                ok = False
                                errors.append(
                                    {"id": r["id"], "error": f"the verdict for {os.path.basename(stem)} could not be stored"}
                                )
                    stored_rows.append((r, verdict, stems, ok))
                if not decisions.save(store, show, ddir):
                    # Named per show, not swallowed: with two shows on the page one store
                    # can fail while the other lands, and the reviewer must know which.
                    errors.append({"id": None, "error": f"the decisions for {show} could not be saved"})
                    continue
                saved += sum(1 for _r, _v, _stems, ok in stored_rows if ok)
                for r, verdict, stems, ok in stored_rows:
                    if not ok:
                        continue
                    orig, prop = r["original_text"], r["proposed_text"]
                    okey, pkey = decisions.key(orig), decisions.key(prop)
                    for stem in stems:
                        qitems = unresolved.items(stem)
                        updates = [
                            (i, verdict != "reject", "")
                            for i, e in enumerate(qitems)
                            if e.get("stage") == "repair_applied"
                            and not e.get("resolved")
                            and decisions.key(e.get("original_text", "")) == okey
                            and decisions.key(e.get("proposed_text", "")) == pkey
                        ]
                        if updates and not unresolved.resolve_many(stem, updates):
                            errors.append(
                                {"id": r["id"], "error": f"the queue entry for {os.path.basename(stem)} could not be resolved"}
                            )
                        if updates:
                            forget(stem)
    return {"saved": saved, "errors": errors}


def handle_decide_batch(stem: str, verdicts: list) -> dict:
    """Record many verdicts and take their lines out of the queue, in ONE pass.

    The page hands back a whole episode at once. Done one at a time this was a store load, a
    store save and a queue rewrite PER VERDICT, every one of them a round trip over the media
    mount, with a full page reload between each.

    BOTH writes matter and they are not interchangeable: the decision is what stops repair.py
    re-applying and re-queueing the line, the resolved flag is what empties the queue. Sprint
    006 found the [S-6] gate holding an episode forever when only one of the two happened.

    PARTIAL SUCCESS IS REPORTED, not swallowed. A malformed twentieth verdict must not cost
    the reviewer the nineteen good ones, and a verdict that vanished silently is the exact
    failure this loop exists to prevent -- so refused items come back named, with their
    index, and the caller can show them."""
    ep = _resolve(stem)
    if ep is None:
        return {"error": "unknown episode"}
    show = show_for(ep)
    if not show:
        return {"error": "cannot resolve a show for this episode"}
    errors: list = []
    with _WRITE_LOCK:
        items = unresolved.items(ep)
        # Read at CALL time, not bound as a default: decisions.load/save capture
        # DECISIONS_DIR in their signatures at import, so the mount cannot be changed (or
        # pointed at a test directory) after this module loads unless it is passed through.
        ddir = decisions.DECISIONS_DIR
        updates: list = []
        saved_count = 0
        with decisions.locked(show, ddir):
            try:
                store = decisions.load_strict(show, ddir)
            except decisions.StoreError as error:
                return {"error": str(error), "show": show, "saved": 0, "errors": errors, "queue_cleared": False}

            def remaining_starts(store_now, orig_text, prop_text, source_start=None, source_end=None):
                starts = unresolved.row_starts(ep, orig_text, source_start, source_end)
                if not starts:
                    return []
                all_cards = _card_rows(ep)
                relevant = [
                    r
                    for r in decisions.removals_for(store_now, ep)
                    if r.get("orig") == decisions.key(orig_text) and r.get("proposed") == decisions.key(prop_text)
                ]
                cards = []
                for start in starts:
                    card = next(
                        (
                            c
                            for c in all_cards
                            if decisions.key(c.get("text", "")) == decisions.key(orig_text)
                            and decisions._optional_number(c.get("start")) is not None
                            and abs(c.get("start") - start) <= 0.001
                        ),
                        None,
                    )
                    cards.append(card if card is not None else {"text": orig_text, "start": start})
                removed_idx, _unmatched = decisions.match_removals_to_cards(relevant, cards)
                return [s for i, s in enumerate(starts) if i not in removed_idx]

            for d in verdicts if isinstance(verdicts, list) else []:
                if not isinstance(d, dict):
                    errors.append({"index": None, "error": "not a verdict"})
                    continue
                index, verdict = d.get("index"), str(d.get("verdict", ""))
                # bool is an int in Python, and `True` would index item 1 of somebody else's queue.
                if isinstance(index, bool) or not isinstance(index, int) or not (0 <= index < len(items)):
                    errors.append({"index": index, "error": "no such entry"})
                    continue
                e = items[index]
                # New workspace sends an identity as well as the legacy index. Never let a stale tab approve a new row.
                if "id" in d and (
                    d["id"] != entry_id(e)
                    or e.get("resolved")
                    or not unresolved.undecided([e], store)
                    or not unresolved.live_only(ep, [e])
                ):
                    errors.append({"index": index, "error": "stale review entry; reload this episode"})
                    continue
                # Enforced here, not merely rendered: a client is not a trust boundary, and
                # `force` on an accepted entry would be an unlabelled bypass of the gate.
                offered = (
                    *OFFERED.get((str(e.get("stage", "")), str(e.get("reason", ""))), DEFAULT_OFFERED),
                    "remove",
                )
                if verdict not in offered:
                    errors.append({"index": index, "error": "verdict not offered for this entry"})
                    continue
                fields = _text_fields(d)
                if fields is None:
                    errors.append({"index": index, "error": _TEXT_FIELD_ERROR})
                    continue
                text, note, reason = fields
                if verdict == "correct" and decisions.is_blank(text):
                    # Named and left pending: decisions.record would drop it silently, and a queue entry resolved for a verdict
                    # that does not exist releases an opted-in review hold with no human decision behind it.
                    errors.append({"index": index, "error": "a correction needs text; the entry stays pending"})
                    continue
                orig, prop = e.get("original_text", ""), e.get("proposed_text", "")
                line_start = d.get("line_start")
                if line_start is not None and (
                    isinstance(line_start, bool)
                    or not isinstance(line_start, (int, float))
                    or decisions._optional_number(line_start) is None
                ):
                    errors.append({"index": index, "error": "line_start must be a number; the entry stays pending"})
                    continue
                if line_start is not None:
                    line_start = float(line_start)
                if verdict == "remove":
                    if reason not in ("", *decisions.REMOVE_REASONS):
                        errors.append(
                            {
                                "index": index,
                                "error": "reason must be empty, lyrics, unintelligible, or not_speech; the entry stays pending",
                            }
                        )
                        continue
                    # Removal is one episode's one line, never the show-wide pair key. The
                    # client sends the occurrence it picked; a scripted caller may omit it,
                    # in which case the first card with this text not already removed is
                    # the line addressed, so a second default Remove targets the twin.
                    if line_start is None:
                        starts = remaining_starts(store, orig, prop, e.get("source_start"), e.get("source_end"))
                        line_start = starts[0] if starts else None
                    if line_start is None:
                        errors.append(
                            {
                                "index": index,
                                "error": "a removal needs a line_start time and this entry has none; the entry stays pending",
                            }
                        )
                        continue
                    ends = {
                        c.get("end")
                        for c in _card_rows(ep)
                        if decisions.key(c.get("text", "")) == decisions.key(orig)
                        and decisions.removal_line_matches({"line_start": c.get("start")}, line_start)
                    }
                    store = decisions.record(
                        store,
                        orig,
                        prop,
                        "remove",
                        note=note,
                        reason=reason,
                        episode=ep,
                        line_start=line_start,
                        line_end=ends.pop() if len(ends) == 1 else None,
                    )
                    stored = next(
                        (
                            r
                            for r in decisions.removals_for(store, ep)
                            if r.get("orig") == decisions.key(orig)
                            and r.get("proposed") == decisions.key(prop)
                            and decisions.removal_line_matches(r, line_start)
                        ),
                        None,
                    )
                    if stored is None:
                        errors.append({"index": index, "error": "the removal could not be stored; the entry stays pending"})
                        continue
                    saved_count += 1
                    if not remaining_starts(store, orig, prop, e.get("source_start"), e.get("source_end")):
                        updates.append((index, False, note))
                    continue
                # New text-pair rulings record their episode and line start so a rebuild can
                # match this episode's own line rather than applying the pair show-wide.
                # The client omits line_start for ordinary verdicts; when the queue row
                # stands for several remaining starts, record one scoped entry per start
                # so every occurrence keeps the ruling (S3).
                scopes = (
                    [line_start]
                    if line_start is not None
                    else remaining_starts(store, orig, prop, e.get("source_start"), e.get("source_end"))
                )
                if not scopes:
                    if unresolved.is_timed(e):
                        errors.append({"index": index, "error": "no card matches this entry's timing; the entry stays pending"})
                        continue
                    scopes = [None]
                active_removals = [
                    r
                    for r in decisions.removals_for(store, ep)
                    if r.get("orig") == decisions.key(orig) and r.get("proposed") == decisions.key(prop)
                ]
                # A verdict on a repeated line's twin must not clear another occurrence's
                # removal. Without an explicit line_start, leave active removals intact; with
                # one, decisions.record clears only a removal on that same line.
                stored_entries = []
                for scope_start in scopes:
                    clear_removals = scope_start is not None or not active_removals
                    store = decisions.record(
                        store,
                        orig,
                        prop,
                        verdict,
                        text=text,
                        note=note,
                        episode=ep,
                        line_start=scope_start,
                        clear_removals=clear_removals,
                    )
                    stored = decisions.lookup_scoped(store, orig, prop, episode=ep, line_start=scope_start)
                    if stored is None:
                        stored_entries = []
                        break
                    stored_entries.append(stored)
                if not stored_entries:
                    # Counted as saved only once the verdict is in the store (record() refuses an unusable pair or verdict).
                    errors.append({"index": index, "error": "the verdict could not be stored; the entry stays pending"})
                    continue
                saved_count += 1
                updates.append((index, stored_entries[0].get("verdict") != "reject", note))
            if not saved_count:
                return {"saved": 0, "show": show, "errors": errors, "queue_cleared": False}
            if not decisions.save(store, show, ddir):
                # Reported as NOT saved rather than swallowed: a review that silently
                # discards the human's decisions is worse than one that errors, because
                # they believe they are settled. Nothing is cleared from the queue either,
                # so they stay reviewable.
                return {"error": "the decisions could not be saved", "errors": errors}
        # The verdicts are durable from here. The queue flags are a SECOND file and the two
        # cannot be made atomic across them -- but the report can be honest. The gate is
        # unaffected either way: mux trusts the durable verdict, not this flag.
        cleared = unresolved.resolve_many(ep, updates) if updates else False
        forget(ep)
    out = {"saved": saved_count, "show": show, "errors": errors, "queue_cleared": bool(cleared)}
    if updates and not cleared:
        out["warning"] = "verdicts saved, but the queue could not be cleared — they will still be listed"
    return out


def handle_decide(stem: str, index: int, verdict: str, text: str = "", note: str = "", reason: str = "", line_start=None) -> dict:
    """One verdict, as a batch of one. The --review CLI and the single-entry tests keep this
    shape; there is deliberately no second implementation of the two writes behind it."""
    decision = {"index": index, "verdict": verdict, "text": text, "note": note, "reason": reason}
    if line_start is not None:
        decision["line_start"] = line_start
    res = handle_decide_batch(stem, [decision])
    if res.get("error"):
        return {"error": res["error"]}
    if res.get("errors"):
        return {"error": res["errors"][0]["error"]}
    out = {"saved": True, "verdict": verdict, "show": res["show"], "queue_cleared": res["queue_cleared"]}
    if res.get("warning"):
        out["warning"] = res["warning"]
    return out


def handle_lines(stem: str, line_decisions) -> dict:
    """Accept, correct or remove one or more non-queued spoken lines of an episode."""
    ep = _resolve(stem)
    if ep is None:
        return {"error": "unknown episode"}
    show = show_for(ep)
    if not show:
        return {"error": "cannot resolve a show for this episode"}
    actions = line_decisions if isinstance(line_decisions, list) else []
    errors: list = []
    saved = 0
    with _WRITE_LOCK:
        ddir = decisions.DECISIONS_DIR
        with decisions.locked(show, ddir):
            try:
                store = decisions.load_strict(show, ddir)
            except decisions.StoreError as error:
                message = str(error)
                return {"saved": 0, "errors": [{"id": None, "error": message}], "error": message, "show": show}
            items = unresolved.items(ep)

            record_key = _episode_key(ep, show)

            def compute():
                plan = review_apply.plan_lines(ep, store, items, record_key=record_key)
                rec, notice, key, _needs = _record_snapshot(ep, show, store, plan, items, create=True)
                queued = _open_queue(ep, store)
                queued_indices = review_apply.queued_card_indices(plan["cards"], queued, ep)
                return plan, rec, notice, key, queued, queued_indices

            plan, rec, notice, key, queued, queued_indices = compute()
            if plan.get("error"):
                return {"saved": 0, "errors": [{"id": None, "error": plan["error"]}], "error": plan["error"], "show": show}

            def persist_current():
                store.setdefault("review_records", {})[key] = rec

            def force_drop_declaration(old_rec, old_notice):
                nonlocal rec, notice
                if old_rec.get("declared_reviewed") is not None:
                    if rec.get("declared_reviewed") is not None:
                        rec = review_record.validate_record(dict(rec, declared_reviewed=None))
                    notice = {
                        "declaration_dropped": True,
                        "reason": "a line was edited after the episode was declared fully reviewed",
                    }
                    store.setdefault("review_notices", {})[key] = dict(notice)

            for action in actions:
                if not isinstance(action, dict):
                    errors.append({"id": None, "error": "not a line decision"})
                    continue
                line_id = action.get("id")
                if not isinstance(line_id, str) or not line_id:
                    errors.append({"id": line_id, "error": "a line id is required"})
                    continue
                idx = next((i for i, line in enumerate(rec["lines"]) if line["id"] == line_id), None)
                if idx is None or idx >= len(plan["cards"]):
                    errors.append({"id": line_id, "error": "stale review line; reload this episode"})
                    continue
                card = plan["cards"][idx]
                if idx in queued_indices:
                    errors.append({"id": line_id, "error": "this line is in the review queue; decide it there"})
                    continue
                verdict = str(action.get("verdict") or "")
                if verdict not in ("accept", "correct", "remove"):
                    errors.append({"id": line_id, "error": "verdict must be accept, correct or remove"})
                    continue
                fields = _text_fields(action)
                if fields is None:
                    errors.append({"id": line_id, "error": _TEXT_FIELD_ERROR})
                    continue
                text, note, reason = fields
                if verdict == "accept":
                    rec = review_record.set_checked(rec, [line_id], checked=True)
                    persist_current()
                    saved += 1
                    continue
                if verdict == "correct":
                    if decisions.is_blank(text):
                        errors.append({"id": line_id, "error": "a correction needs text"})
                        continue
                    old_rec, old_notice = rec, notice
                    store = decisions.record(
                        store,
                        card["original_text"],
                        card["original_text"],
                        "correct",
                        text=text,
                        note=note,
                        episode=ep,
                        line_start=card["start"],
                        line_end=card["end"],
                        card_scoped=True,
                    )
                    stored = decisions.lookup_card_ruling(
                        store,
                        card["original_text"],
                        card["original_text"],
                        episode=ep,
                        line_start=card["start"],
                        line_end=card["end"],
                    )
                    if stored is None:
                        errors.append({"id": line_id, "error": "the correction could not be stored"})
                        continue
                    plan, rec, notice, key, queued, queued_indices = compute()
                    force_drop_declaration(old_rec, old_notice)
                    new_idx = next(
                        (
                            i
                            for i, c in enumerate(plan["cards"])
                            if decisions.same_card(
                                card.get("episode") or ep,
                                card["original_text"],
                                card["start"],
                                card["end"],
                                c.get("episode") or ep,
                                c["original_text"],
                                c["start"],
                                c["end"],
                            )
                        ),
                        None,
                    )
                    if new_idx is not None and new_idx < len(rec["lines"]):
                        rec = review_record.set_checked(rec, [rec["lines"][new_idx]["id"]], checked=True)
                    persist_current()
                    saved += 1
                    continue
                if verdict == "remove":
                    if reason not in ("", *decisions.REMOVE_REASONS):
                        errors.append({"id": line_id, "error": "reason must be empty, lyrics, unintelligible, or not_speech"})
                        continue
                    old_rec, old_notice = rec, notice
                    store = decisions.record(
                        store,
                        card["original_text"],
                        card["original_text"],
                        "remove",
                        note=note,
                        reason=reason,
                        episode=ep,
                        line_start=card["start"],
                        line_end=card["end"],
                        card_scoped=True,
                    )
                    stored = next(
                        (
                            r
                            for r in decisions.removals_for(store, ep)
                            if decisions.removal_matches_card(r, card["original_text"], card["start"], card["end"])
                        ),
                        None,
                    )
                    if stored is None:
                        errors.append({"id": line_id, "error": "the removal could not be stored"})
                        continue
                    plan, rec, notice, key, queued, queued_indices = compute()
                    force_drop_declaration(old_rec, old_notice)
                    persist_current()
                    saved += 1
                    continue
            if saved:
                store.setdefault("review_records", {})[key] = rec
                if not decisions.save(store, show, ddir):
                    return {"saved": 0, "errors": errors, "show": show, "error": "the decisions could not be saved"}
                forget(ep)
            queued_now = _open_queue(ep, store)
            review = _review_state(plan, rec, len(queued_now), notice)
            return {"saved": saved, "errors": errors, "show": show, "review": review}


def handle_declare(stem: str) -> dict:
    """Declare an episode fully reviewed and corrected, marking every line checked."""
    ep = _resolve(stem)
    if ep is None:
        return {"error": "unknown episode"}
    show = show_for(ep)
    if not show:
        return {"error": "cannot resolve a show for this episode"}
    with _WRITE_LOCK:
        ddir = decisions.DECISIONS_DIR
        with decisions.locked(show, ddir):
            try:
                store = decisions.load_strict(show, ddir)
            except decisions.StoreError as error:
                message = str(error)
                return {
                    "declared": False,
                    "error": message,
                    "review": {"can_declare": False, "blocked_reason": message, "declared_reviewed": None},
                }
            items = unresolved.items(ep)
            queued = _open_queue(ep, store)
            record_key = _episode_key(ep, show)
            plan = review_apply.plan_lines(ep, store, items, record_key=record_key)
            if plan.get("error"):
                return {
                    "declared": False,
                    "error": plan["error"],
                    "review": {"can_declare": False, "blocked_reason": plan["error"], "declared_reviewed": None},
                }
            had_prior = (
                isinstance((store.get("review_records") or {}).get(_episode_key(ep, show)), dict)
                if isinstance(store.get("review_records"), dict)
                else False
            )
            rec, notice, key, needs_save = _record_snapshot(ep, show, store, plan, items, create=True)
            review = _review_state(plan, rec, len(queued), notice)
            if review["blocked_reason"]:
                if had_prior and needs_save:
                    decisions.save(store, show, ddir)
                return {"declared": False, "error": review["blocked_reason"], "review": review}
            secret = _install_secret()
            if not secret:
                return {"error": "the install review secret could not be read or created"}
            peer = review_record.derive_peer(secret, key)
            at = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            try:
                declared = review_record.declare_reviewed(rec, peer, at)
            except review_record.ReviewRecordError as exc:
                return {"error": str(exc)}
            store.setdefault("review_records", {})[key] = declared
            notices = store.get("review_notices")
            if isinstance(notices, dict):
                notices.pop(key, None)
                if not notices:
                    store.pop("review_notices", None)
            if not decisions.save(store, show, ddir):
                return {"error": "the review record could not be saved"}
            forget(ep)
            final = _review_state(plan, declared, len(queued), None)
            return {"declared": True, "status": final["status"], "review": final}


def _show_of(stem: str) -> str | None:
    """The show folder this episode sits in: first path component under the matching MERGE_ROOTS root."""
    for root in ROOTS:
        show = review_webhooks.resolve_show(stem, root)
        if show:
            return show
    return None


def _queue_rebuild(stem: str) -> dict:
    """Queue a run request so the merge pass rebuilds the episode Apply just re-opened.

    merge_pass.sh with LIBRARY_SWEEP=false scans only the exact episode stem the request
    names (or a whole show for a historical show-only request).
    Returns queued true only when a request for this episode was created, or an identical
    one was already pending (409); otherwise queued false with queue_error. The request is
    validated against ANIME_ROOT, because gen_loop.sh refuses a show folder missing there.
    """
    show = _show_of(stem)
    if not show:
        return {"queued": False, "queue_error": "episode is not inside a show folder under MERGE_ROOTS"}
    try:
        status, payload = review_requests.queue_rebuild(stem, show, anime_root=_anime_root())
    except review_requests.Refused as e:
        return {"queued": False, "queue_error": e.error}
    except OSError:
        return {"queued": False, "queue_error": "the requests folder could not be written"}
    if status in (200, 201) and payload.get("id"):
        return {"queued": True, "request_id": payload["id"]}
    if status == 409 and payload.get("existing_id"):
        return {"queued": True, "request_id": payload["existing_id"], "already_queued": True}
    return {"queued": False, "queue_error": str(payload.get("error") or "the run request was refused")}


def handle_redeliver(stem: str) -> dict:
    """POST /api/redeliver: make an episode's deleted delivered sidecar again, on request only.

    Delegates to mux's stored-data rebuild; no repair model or generate transcription is invoked and
    an episode with its sidecar still present (or one delivered in mux mode) is refused."""
    ep = _resolve(stem)
    if ep is None:
        return {"error": "unknown episode"}
    try:
        import mux

        result = mux.redeliver_deleted_sidecar(ep, apply=True)
    except Exception as e:  # noqa: BLE001 - a failed request must report, not crash the server
        log(f"review server: re-deliver {os.path.basename(ep)} failed ({type(e).__name__}: {e})")
        return {"ok": False, "redelivered": False, "status": "error", "error": f"re-delivery failed ({type(e).__name__})"}
    if result == "sidecar":
        forget(ep)
        return {
            "ok": True,
            "redelivered": True,
            "status": result,
            "message": f"Made {os.path.basename(ep)}'s subtitle again from stored data.",
        }
    messages = {
        "mux-mode": "this episode is delivered in mux mode; a sidecar is not made",
        "not-missing": "this episode has no missing delivered sidecar to make again",
        "no-video": "no video is beside this episode's stem",
        "no-stored-subtitle": "the subtitle could not be rebuilt from stored data",
        "recovery-pending": "the episode has a pending mux recovery; resolve it first",
        "held-for-review": "the episode is held for review",
        "publish-gate-refused": "the publish gate refused the subtitle",
        "signs-regression-refused": "the signs stage refused the dialogue-only subtitle",
    }
    return {
        "ok": False,
        "redelivered": False,
        "status": result,
        "error": messages.get(result, f"the subtitle was not made again ({result})"),
    }


def handle_restore(stem: str, removal_id_value) -> dict:
    """POST /api/restore: restore one line removed with the `remove` verdict in this episode.

    The removal is named by its stable id, never a list position or raw text; it is removed
    under the same locks as every other decision write and the pending restore is persisted
    so the next apply brings the line back. No text verdict is added: the user chose none."""
    ep = _resolve(stem)
    if ep is None:
        return {"error": "unknown episode"}
    show = show_for(ep)
    if not show:
        return {"error": "cannot resolve a show for this episode"}
    if not isinstance(removal_id_value, str) or not removal_id_value:
        return {"error": "a removal id is required"}
    with _WRITE_LOCK:
        ddir = decisions.DECISIONS_DIR
        with decisions.locked(show, ddir):
            try:
                store = decisions.load_strict(show, ddir)
            except decisions.StoreError as error:
                return {"restored": False, "error": str(error)}
            restored = decisions.restore_removal(store, ep, removal_id_value)
            if restored is None:
                return {
                    "restored": False,
                    "error": "no such removed line for this episode; it may have been restored already or changed; reload",
                }
            if not decisions.save(store, show, ddir):
                return {"error": "the decisions could not be saved"}
        forget(ep)
    return {"restored": True, "show": show, "id": removal_id_value}


def handle_discard(stem: str, stale_id_value) -> dict:
    """POST /api/discard: drop one stale saved change named by its stable id.

    Only a stale entry (a saved correction, removal or restore that no longer names a card
    in the current conf) can be discarded, so an active ruling or removal is never removed
    by this route. Nothing is dropped automatically, and the Apply record is never touched:
    ``can_declare`` compares the saved changes that still match a card with what the last
    Apply covered, so discarding a stale entry cannot hide a reverted show-wide decision."""
    ep = _resolve(stem)
    if ep is None:
        return {"error": "unknown episode"}
    show = show_for(ep)
    if not show:
        return {"error": "cannot resolve a show for this episode"}
    if not isinstance(stale_id_value, str) or not stale_id_value:
        return {"discarded": False, "error": "a stale change id is required"}
    with _WRITE_LOCK:
        ddir = decisions.DECISIONS_DIR
        with decisions.locked(show, ddir):
            try:
                store = decisions.load_strict(show, ddir)
            except decisions.StoreError as error:
                return {"discarded": False, "error": str(error)}
            items = unresolved.items(ep)
            record_key = _episode_key(ep, show)
            plan = review_apply.plan_lines(ep, store, items, record_key=record_key)
            if plan.get("error"):
                return {"discarded": False, "error": plan["error"]}
            if stale_id_value not in {row["id"] for row in plan.get("stale_changes", [])}:
                return {"discarded": False, "error": "no such stale saved change for this episode; reload"}
            kind = decisions.drop_stale_change(store, ep, stale_id_value)
            if kind is None:
                return {"discarded": False, "error": "no such stale saved change for this episode; reload"}
            if not decisions.save(store, show, ddir):
                return {"discarded": False, "error": "the decisions could not be saved"}
        forget(ep)
    return {"discarded": True, "show": show, "id": stale_id_value, "kind": kind}


def handle_apply(stem: str) -> dict:
    """Push this episode's stored decisions into the video, via [S-5], then queue its rebuild."""
    ep = _resolve(stem)
    if ep is None:
        return {"error": "unknown episode"}
    try:
        store, show = decisions.decisions_for(ep, dir=decisions.DECISIONS_DIR, strict=True)
    except decisions.StoreError as error:
        return {"error": str(error)}
    forget(ep)  # apply_episode drops the stamp and rewrites sidecars; the cached queue is stale
    res = review_apply.apply_episode(ep, store, apply=True)
    consume_ids = res.pop("_consume_restores", None)
    apply_record = res.pop("_review_apply", None)
    if (consume_ids or apply_record) and not res.get("error"):
        target_show = show or show_for(ep)
        if target_show:
            ddir = decisions.DECISIONS_DIR
            warning = "the apply record or consumed restore could not be saved to the store"
            try:
                with decisions.locked(target_show, ddir):
                    fresh = decisions.load_strict(target_show, ddir)
                    changed_store = False
                    if consume_ids and decisions.consume_restores(fresh, consume_ids):
                        changed_store = True
                    if apply_record:
                        fresh.setdefault("review_applies", {})[_episode_key(ep, target_show)] = apply_record
                        changed_store = True
                    if changed_store and not decisions.save(fresh, target_show, ddir):
                        res["warning"] = f"{res['warning']} {warning}" if res.get("warning") else warning
            except (OSError, decisions.StoreError) as error:
                detail = f"{warning} ({error})"
                res["warning"] = f"{res['warning']} {detail}" if res.get("warning") else detail
    if res.get("error") or not res.get("changed"):
        return res
    res.update(_queue_rebuild(ep))
    return res


# --- HTTP ----------------------------------------------------------------------------
# route() is the entire request surface and is a pure function of (method, path, body,
# token), so every test drives it directly and no socket is ever opened in the suite.


# Routes answered without a token, besides the /review document and its assets. EXPLICIT, so adding one is a visible edit and
# a test (tests/test_review_login.py) compares this list with the code. Everything else under /api needs the token.
OPEN_ROUTES = (("GET", "/healthz"), ("GET", "/api/auth-mode"), ("POST", "/api/login"), ("POST", "/api/setup"))
_SMALL_JSON_ROUTES = ("/api/login", "/api/setup")
_FORM_TYPES = ("text/plain", "application/x-www-form-urlencoded", "multipart/form-data")  # what a cross-site <form> can send
LOGIN_MAX_BODY = 4096  # a username and a password; the generic POST cap (1 MiB) is far too generous for an unauthenticated route


class LoginThrottle:
    """Per-client failure counter for /api/login, in memory, with an injectable clock.

    After ``max_fail`` consecutive failures inside ``window`` seconds the client is locked out for ``lockout`` seconds (the
    answer is 429 with Retry-After, and the credentials are not even compared); a success forgets the client. At most ``cap``
    addresses are tracked: a flood of distinct addresses evicts the OLDEST, so memory is bounded and a real client's record is
    only lost to a newer flood, which only ever helps the attacker by resetting their own counter."""

    def __init__(self, clock=time.monotonic, max_fail=5, window=300.0, lockout=60.0, cap=1024):
        from collections import OrderedDict

        self.clock, self.max_fail, self.window, self.lockout, self.cap = clock, max_fail, window, lockout, cap
        self._seen: OrderedDict[str, dict] = OrderedDict()
        self._lock = threading.Lock()

    def __len__(self):
        return len(self._seen)

    def tracked(self, addr: str) -> bool:
        return addr in self._seen

    def retry_after(self, addr: str) -> int:
        """Seconds until ``addr`` may try again; 0 when it may try now."""
        with self._lock:
            rec = self._seen.get(addr)
            wait = (rec["locked_until"] - self.clock()) if rec else 0
            return max(0, math.ceil(wait)) if wait > 0 else 0

    def failure(self, addr: str) -> None:
        with self._lock:
            now = self.clock()
            rec = self._seen.pop(addr, None)
            if rec is None or now - rec["first"] > self.window:
                rec = {"fails": 0, "first": now, "locked_until": 0.0}
            rec["fails"] += 1
            if rec["fails"] >= self.max_fail:
                rec["locked_until"], rec["fails"], rec["first"] = now + self.lockout, 0, now
            self._seen[addr] = rec  # re-inserted last: the newest
            while len(self._seen) > self.cap:
                self._seen.popitem(last=False)

    def success(self, addr: str) -> None:
        with self._lock:
            self._seen.pop(addr, None)


_THROTTLE = LoginThrottle()


def workspace_asset(path: str) -> tuple:
    """Serve only the inert SPA document and Vite's flat asset directory, never arbitrary files."""
    if path in ("/review", "/review/", "/review/index.html", "/review/setup", "/review/login"):
        target = UI_DIST / "index.html"
    elif re.fullmatch(r"/review/assets/[A-Za-z0-9_.-]+\.(?:js|css|woff2|svg)", path):
        target = UI_DIST / "assets" / path.rsplit("/", 1)[1]
    else:
        return 404, {"error": "no such asset"}
    if not target.resolve().is_relative_to(UI_DIST.resolve()):
        return 404, {"error": "no such asset"}
    try:
        return 200, target.read_bytes()
    except OSError:
        return 503 if target.name == "index.html" else 404, {
            "error": "Review workspace not built. Run npm ci && npm run build in web/. The classic review page is at /."
        }


def preview_audio(body: dict) -> tuple:
    """Short, on-demand English audio evidence. Cue bounds come from the known episode, never the client."""
    stem = _resolve(str(body.get("stem", "")))
    if stem is None:
        return 404, {"error": "unknown episode"}
    try:
        index, occurrence = int(body.get("index", "")), int(body.get("occurrence", "0"))
        if index < 0 or occurrence < 0:
            raise ValueError
    except (TypeError, ValueError):
        return 400, {"error": "invalid parameter: index and occurrence must be non-negative integers"}
    try:
        entries = unresolved.items(stem)
        entry = entries[index]
        if body.get("id") != entry_id(entry):
            return 409, {"error": "stale review entry; reload this episode"}
        conf_path = Path(common.out_path(stem + CONF_SUFFIX))  # where generate.py's out_for() wrote it
        if not any(
            conf_path.resolve().is_relative_to(Path(r).resolve()) for root in ROOTS for r in {root, common.out_path(root)}
        ):
            return 404, {"error": "episode evidence unavailable"}
        with conf_path.open(encoding="utf-8") as f:
            cards = json.load(f)
        if not isinstance(cards, list) or not isinstance(entry, dict) or decisions.card_start_problem(cards):
            raise ValueError
        matches = [
            c
            for c in cards
            if isinstance(c, dict) and decisions.key(c.get("text", "")) == decisions.key(entry.get("original_text", ""))
        ]
        # The page leaves removed occurrences out of its list, so it names the card by start time; `occurrence` counts them all.
        wanted = body.get("line_start")
        if wanted is None:
            card = matches[occurrence]
        else:
            card = next(c for c in matches if abs(float(c["start"]) - float(wanted)) <= 0.001)
        start, end = float(card["start"]), float(card["end"])
        if not math.isfinite(start) or not math.isfinite(end) or start < 0 or end <= start:
            raise ValueError
    except (OSError, ValueError, KeyError, TypeError, IndexError, OverflowError, StopIteration):
        return 400, {"error": "no playable card for this occurrence"}
    video = common.find_video(stem)
    if not video or not any(Path(video).resolve().is_relative_to(Path(root).resolve()) for root in ROOTS):
        return 404, {"error": "episode media unavailable"}
    if not _AUDIO_SLOTS.acquire(blocking=False):
        return 429, {"error": "audio preview busy; try again shortly"}
    try:
        probe = subprocess.run(
            ["ffprobe", "-v", "error", "-show_streams", "-of", "json", video],
            capture_output=True,
            timeout=10,
            check=True,
            stdin=subprocess.DEVNULL,
        )
        info = json.loads(probe.stdout)
        streams = info.get("streams", []) if isinstance(info, dict) else []
        audio = [
            s
            for s in streams
            if isinstance(s, dict)
            and s.get("codec_type") == "audio"
            and isinstance(s.get("tags", {}), dict)
            and str(s.get("tags", {}).get("language", "")).lower() in ("eng", "en")
            and "commentary" not in str(s.get("tags", {}).get("title", "")).lower()
        ]
        if not audio:
            return 422, {"error": "no English dialogue audio track"}
        offset = max(0, start - 1.5)
        duration = min(AUDIO_MAX_SECONDS, end + 1.5 - offset)
        result = subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-ss",
                str(offset),
                "-i",
                video,
                "-map",
                f"0:{int(audio[0]['index'])}",
                "-t",
                str(duration),
                "-vn",
                "-ac",
                "1",
                "-ar",
                "16000",
                "-c:a",
                "pcm_s16le",
                "-f",
                "wav",
                "pipe:1",
            ],
            capture_output=True,
            timeout=30,
            check=True,
            stdin=subprocess.DEVNULL,
        )
        if not result.stdout.startswith(b"RIFF") or len(result.stdout) <= 44:
            return 502, {"error": "audio extraction produced no clip"}
        return 200, result.stdout
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        return 502, {"error": "audio preview unavailable; check the media and ffmpeg"}
    finally:
        _AUDIO_SLOTS.release()


def route(method: str, path: str, body: dict, token, client: str = "", headers: dict | None = None) -> tuple:
    """(status, payload) for one request; route_full is the same call with the response headers (a Set-Cookie) as a third item."""
    return route_full(method, path, body, token, client, headers)[:2]


def route_full(method: str, path: str, body: dict, token, client: str = "", headers: dict | None = None) -> tuple:
    """(status, payload, extra_headers). ``token`` is the pre-accounts calling convention and counts as X-Api-Key;
    ``headers`` carry the Cookie, X-Api-Key and CSRF header. review_auth.decide runs first, on the bare path (no query
    string): no handler is reached by a caller its route's role does not allow. ``client`` is the peer address,
    used only to throttle /api/login."""
    bare = path.partition("?")[0]
    hdrs = dict(headers or {})
    if token and not review_auth.header(hdrs, review_auth.API_KEY_HEADER):
        hdrs[review_auth.API_KEY_HEADER] = token
    decision = review_auth.decide(method, bare, hdrs)
    if decision.status is not None:
        return decision.status, {"error": decision.error}, {}
    try:
        result = _route(method, path, bare, body, decision, client, hdrs)
    except decisions.StoreError as error:  # a write handler that could not take the show's lock
        result = 200, {"error": str(error)}
    status, payload, extra = result if len(result) == 3 else (*result, {})
    p = decision.principal
    if p is not None and p.kind == "session" and p.refresh and status < 400 and "Set-Cookie" not in extra:
        extra = {
            **extra,
            "Set-Cookie": review_auth.session_cookie(p.sid, True, review_auth.cookie_secure(hdrs)),
        }  # sliding 30 days
        review_auth.sessions().cookie_sent(p.sid)
    return status, payload, extra


def _route(method: str, path: str, bare: str, body: dict, decision, client: str, headers: dict | None) -> tuple:
    """The old route() body: (status, payload) or (status, payload, extra_headers). ``headers`` are read by the webhook
    routes (their own X-Webhook-Token)."""
    if method == "GET" and (path == "/review" or path.startswith("/review/")):
        return workspace_asset(path)
    if method == "GET" and path == "/healthz":
        return handle_healthz()
    if method == "GET" and path == "/api/auth-mode":
        return (
            200,
            {
                "setup_required": review_auth.setup_required(),
                "accounts_ok": review_auth.accounts_ok(),
            },
        )
    if method == "POST" and bare == "/api/setup":
        return review_auth.handle_setup(body)
    if method == "POST" and bare == "/api/login":
        return review_auth.handle_login(body, client, _THROTTLE, headers)
    if method == "POST" and bare == "/api/logout":
        return review_auth.handle_logout(decision.principal, headers)
    if method == "GET" and bare == "/api/me":
        return review_auth.handle_me(decision.principal)
    if method == "POST" and bare in review_webhooks.WEBHOOK_ROUTES:
        # Sonarr/Radarr cannot send the review token: these routes carry their own WEBHOOK_TOKEN, checked inside
        # handle(). They are deliberately NOT in OPEN_ROUTES, which stays the three pinned entries.
        return review_webhooks.handle(
            method,
            path,
            body,
            headers=headers,
            create=review_requests.create,
            list_requests=review_requests.list_requests,
            anime_root=_anime_root(),
        )
    if method == "DELETE" and bare.startswith("/api/requests/"):
        p = decision.principal
        actor = (p.name if p is not None and p.name else "") or "anonymous"
        status, payload = review_requests.handle("DELETE", bare, body, anime_root=_anime_root(), actor=actor)
        if status == 200:
            req_id = payload.get("id", bare.rsplit("/", 1)[-1]) if isinstance(payload, dict) else bare.rsplit("/", 1)[-1]
            log(f"review server: request {req_id} removed by {actor}")
        return status, payload
    admin_handler = ADMIN_ROUTES.get((method, bare))
    if admin_handler is not None:
        return (400, {"error": "invalid JSON"}) if body is None else admin_handler(body)
    if bare in ("/api/apikey", "/api/apikey/reset"):
        return review_auth.handle_apikey(method, bare)
    if body is None:  # only the strict JSON routes produce None (see Handler._with_body)
        return 400, {"error": "invalid JSON"}
    if bare == "/api/users" or bare.startswith("/api/users/"):
        return review_auth.handle_users(method, bare, body, decision.principal)
    if method == "PUT" and bare == "/api/me/password":
        return review_auth.handle_change_password(body, decision.principal, client, _THROTTLE, headers)
    if bare == "/api/feedback" and method in ("GET", "POST"):
        return feedback_prompt.handle(method, body)
    if method == "GET" and path == "/api/audio":
        return preview_audio(body)
    if method == "GET" and path == "/api/episodes":
        raw_flag = (body or {}).get("include_empty", (body or {}).get("all", ""))
        if isinstance(raw_flag, str):
            include_empty = raw_flag.strip().lower() in ("1", "true", "yes", "on")
        else:
            include_empty = bool(raw_flag)
        return 200, handle_index(include_empty=include_empty)
    if method == "GET" and bare == "/api/runs/current":
        return 200, handle_runs_current()
    if method == "GET" and path == "/api/shows":
        return 200, {"shows": review_requests.list_shows(_anime_root())}
    if method == "GET" and path == "/api/episode":
        return 200, handle_episode(str(body.get("stem", "")), all_reasons=bool(body.get("all")))
    if method == "POST" and path == "/api/lines":
        return 200, handle_lines(str(body.get("stem", "")), body.get("decisions"))
    if method == "POST" and path == "/api/declare":
        return 200, handle_declare(str(body.get("stem", "")))
    if method == "POST" and path == "/api/decide":
        # Two shapes on one route, so there is ONE authorised write path for a verdict
        # rather than two that could drift apart. The page sends the batch; is the
        # single-verdict form the tests and any scripted caller still use.
        if isinstance(body.get("decisions"), list):
            return 200, handle_decide_batch(str(body.get("stem", "")), body["decisions"])
        idx = body.get("index")
        return 200, handle_decide(
            str(body.get("stem", "")),
            idx if isinstance(idx, int) else -1,
            str(body.get("verdict", "")),
            text=body.get("text"),
            note=body.get("note"),
            reason=body.get("reason"),
            line_start=body.get("line_start"),
        )
    if method == "GET" and path == "/api/shared":
        return 200, handle_shared()
    if method == "POST" and path == "/api/shared":
        d = body.get("decisions")
        return 200, handle_shared_decide(d if isinstance(d, list) else [])
    if method == "POST" and path == "/api/restore":
        return 200, handle_restore(str(body.get("stem", "")), body.get("id"))
    if method == "POST" and path == "/api/discard":
        return 200, handle_discard(str(body.get("stem", "")), body.get("id"))
    if method == "POST" and path == "/api/apply":
        return 200, handle_apply(str(body.get("stem", "")))
    if method == "POST" and path == "/api/redeliver":
        return 200, handle_redeliver(str(body.get("stem", "")))
    if method == "GET" and bare in ("/api/requests", "/api/schedule"):
        return review_requests.handle("GET", bare, body, anime_root=_anime_root())
    if bare in ("/api/settings", "/api/settings/schema", "/api/settings/reset", "/api/settings/test", "/api/system/restart"):
        p = decision.principal
        return settings_api.handle(method, bare, body, who=f"{p.kind}:{p.name}" if p and p.name else "admin")
    if path == "/api/status" and method == "GET":
        # ONE read of the cache global: list and fill time always come from the same fill.
        snapshot = _STEMS_CACHE
        status, payload = review_status.handle(
            method, path, body, stems_cache=snapshot, open_entries=open_entries, now=time.monotonic()
        )
        if status == 200 and isinstance(payload, dict):
            episodes = payload.get("episodes")
            if isinstance(episodes, list):
                for ep in episodes:
                    if isinstance(ep, dict):
                        ep["failure_reason"] = _status_failure_reason(ep) if ep.get("stage") == "failed" else None
        return status, payload
    if path == "/api/glossary" and method in ("GET", "POST"):
        p = decision.principal
        who = f"{p.kind}:{p.name}" if p and p.name else ("token" if auth_required() else "anonymous")
        return review_glossary.handle(method, path, body, operator=who, role=decision.role or "user")
    return 404, {"error": "no such route"}


def _status_failure_reason(episode: dict) -> str | None:
    """The human reason a failed episode carries: stage detail first, else its crash record.

    Only called for failed episodes on the requested page, so the status route still does no tree walk
    and reads no sidecar for healthy rows."""
    stem = episode.get("stem")
    if not isinstance(stem, str) or not stem:
        return None
    try:
        stages = common.read_stages(stem)
        if isinstance(stages, dict) and stages:
            failed = common.failed_stage(stem)
            rec = stages.get(failed) if failed else None
            detail = rec.get("detail") if isinstance(rec, dict) else None
            if isinstance(detail, str) and detail.strip():
                return detail.strip()
    except Exception:
        pass
    try:
        with open(common.out_path(stem + ".dubtitles.crash.json"), encoding="utf-8") as f:
            doc = json.load(f)
        msg = doc.get("msg") if isinstance(doc, dict) else None
        if isinstance(msg, str) and msg.strip():
            return msg.strip()
    except (OSError, ValueError, TypeError):
        pass
    return None


def _js(value: str) -> str:
    """A value as a JS string literal, safe inside a <script> block.

    NOT html.escape: that is for HTML text, and running a file path through it turns
    `Tom & Jerry` into `Tom &amp; Jerry`, which the page then posts back as a stem no
    `_resolve()` will recognise -- every verdict on that show refused, with no explanation
    the reviewer can act on. json.dumps produces the correct literal; `<` is escaped on top
    of it because json.dumps does not touch `/`, so any value containing `</script>` would
    otherwise close the block early."""
    return json.dumps(value).replace("<", "\\u003c")


# Shared by both pages, so the shared-lines list and an episode queue cannot drift apart
# visually -- the risk colours in particular have to mean the same thing in both.
_CSS = (
    "body{font:14px system-ui;max-width:52em;margin:2em auto}"
    "li{margin:1em 0;border-left:3px solid #ccc;padding-left:.8em}"
    ".o{color:#900}.p{color:#060}small{color:#666}"
    # The cards either side of the current line, so a reviewer can tell a whole sentence
    # from a fragment of one. Muted so it reads as background, not a repeat of the .o/.p
    # pair below it -- but `.ctx b` (the current line, bolded) stays full-strength so the
    # one line actually under review is not muted along with its neighbours.
    ".ctx{color:#888;font-size:92%;margin-bottom:.2em}.ctx b{color:#111;font-size:105%;font-weight:600}"
    "details{margin:.4em 0}summary{cursor:pointer}details.season{margin-left:1.4em}"
    "li.ep{border:0;margin:.25em 0}.adm{color:#060;font-weight:600}.ref{color:#888;font-size:90%}"
    "#filter{padding:.3em}"
    "#bar{position:sticky;bottom:0;background:#fff;border-top:2px solid #333;padding:.6em 0;margin-top:1em}"
    "#bar button{padding:.4em .8em;margin-right:.5em}#tally{color:#888}"
    "label:has(input[type=radio]){margin-right:.9em;cursor:pointer}"
    "button.clear{margin-left:.4em;font-size:.85em;padding:0 .45em;opacity:.5;cursor:pointer}"
    "button.clear:hover{opacity:1}"
    "li.rwords{border-left-color:#c00}li.rsubstitution{border-left-color:#e90}"
    "li.rpunctuation{border-left-color:#ccc}"
)


def render_shared() -> str:
    """The shared-lines page. Same radios and same Save as an episode page.

    NO APPLY BUTTON. A verdict here spans episodes; re-muxing is a per-episode act with a
    per-episode cost, so it stays on the episode page where the reviewer can see which file
    they are about to rebuild."""
    rows = handle_shared()["pairs"]
    # Grouped by show -- handle_shared's own identity key already scopes a group to one
    # show (`groups.setdefault((show, ...))`), and a flat interleaved list threw that away
    # visually: a reviewer working through one show's shared lines had no way to see them
    # apart from another's without reading every row. Same <details class=show> convention
    # the episode index already uses for the same job.
    by_show: dict = {}
    for r in rows:
        by_show.setdefault(r["show"], []).append(r)
    sections = []
    for show, srows in sorted(by_show.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        lis = []
        for r in srows:
            buttons = "".join(
                f'<label><input type="radio" name="p{r["id"]}" value="{html.escape(v)}"> {html.escape(v)}</label> '
                for v in r["offered"]
            )
            lis.append(
                '<li class="r{}" data-pair="{}" data-risk="{}" data-repeats="{}"><div class=o>{}</div><div class=p>{}</div>'
                "<small><b>in {} episodes</b> \u2014 {}</small><div>{}"
                '<input id="t{}" placeholder="corrected text"></div></li>'.format(
                    html.escape(r["risk"]),
                    r["pair"],
                    html.escape(r["risk"]),
                    r["episodes"],
                    html.escape(r["original_text"]),
                    html.escape(r["proposed_text"]),
                    r["episodes"],
                    html.escape(RISK_LABEL.get(r["risk"], "")),
                    buttons,
                    r["id"],
                )
            )
        sections.append(
            f"<details class=show open><summary>{html.escape(show)} \u2014 {len(srows)} line(s)</summary>"
            f"<ul>{''.join(lis)}</ul></details>"
        )
    saved = sum(r["episodes"] - 1 for r in rows)
    return (
        "<!doctype html><meta charset=utf-8><title>DubTitlerr shared lines</title>"
        f"<style>{_CSS}</style>"
        '<h1>Shared lines</h1><p><a href="/">← all episodes</a></p>'
        '<p><label>Order: <select id="shared-sort">'
        '<option value="repeated" selected>most repeated first</option>'
        '<option value="risk">risk first</option>'
        "</select></label></p>"
        f"<p><small>{len(rows)} line(s) that appear in more than one episode, grouped by show. "
        f"Deciding one here settles it everywhere and removes {saved} repeat question(s) from "
        "the episode queues. Grouped on the exact text pair, so the same sung line transcribed "
        "two ways is still two decisions.</small></p>"
        f"<div id=list>{''.join(sections)}</div>"
        '<hr><div id=bar><button id="save">Save verdicts</button> <small id=tally></small></div>'
        "<script>"
        "const SS=document.getElementById('shared-sort'),SR={words:0,substitution:1,punctuation:2};"
        # Sorts WITHIN each show's own <ul>, never across groups -- collecting every li into
        # #list and re-appending there would flatten the grouping right back out on sort.
        "function sortShared(mode){document.querySelectorAll('#list ul').forEach(ul=>{"
        "const rows=[...ul.querySelectorAll('li[data-pair]')];"
        "rows.sort((a,b)=>{let d=mode==='risk'?SR[a.dataset.risk]-SR[b.dataset.risk]:"
        "Number(b.dataset.repeats)-Number(a.dataset.repeats);"
        "return d||Number(a.dataset.pair)-Number(b.dataset.pair)});rows.forEach(row=>ul.appendChild(row))})}"
        "const SHARED_SORT_KEY='dubtitlerr_shared_sort';"
        "try{const saved=localStorage.getItem(SHARED_SORT_KEY);if(['repeated','risk'].includes(saved))SS.value=saved}catch(e){}"
        "sortShared(SS.value);SS.addEventListener('change',()=>{sortShared(SS.value);"
        "try{localStorage.setItem(SHARED_SORT_KEY,SS.value)}catch(e){}});"
        "async function post(p,b){return (await fetch(p,{method:'POST',headers:{'Content-Type':'application/json',"
        "'X-DubTitlerr-Request':'1'},"
        "body:JSON.stringify(b)})).json()}"
        "function chosen(){return [...document.querySelectorAll('#list input[type=radio]:checked')]"
        ".map(r=>({id:r.name.slice(1),verdict:r.value,"
        "text:(document.getElementById('t'+r.name.slice(1))||{}).value||''}))}"
        "const SV=document.getElementById('save'),TAL=document.getElementById('tally');"
        "function tally(){const n=chosen().length,"
        "t=new Set([...document.querySelectorAll('#list input[type=radio]')].map(r=>r.name)).size;"
        "SV.textContent=n?('Save '+n+' verdict'+(n==1?'':'s')):'Save verdicts';SV.disabled=!n;"
        "TAL.textContent=(t-n)+' still undecided'}"
        "document.addEventListener('change',e=>{if(e.target.type==='radio')tally()});"
        # data-clear carries the radio GROUP name, so one handler serves both pages.
        "document.addEventListener('click',function(ev){"
        "const b=ev.target.closest&&ev.target.closest('button.clear');if(!b)return;"
        "const g=b.getAttribute('data-clear');"
        "document.querySelectorAll('#list input[type=radio]').forEach(function(r){if(r.name===g)r.checked=false});"
        "tally()});"
        # A second click on the already-chosen radio clears it too. The button is the
        # discoverable route; this is for a reviewer who has learned the page.
        "document.addEventListener('mousedown',function(ev){const r=ev.target;"
        "if(r&&r.type==='radio')r.dataset.wasOn=r.checked?'1':''});"
        "document.addEventListener('click',function(ev){const r=ev.target;"
        "if(r&&r.type==='radio'&&r.dataset.wasOn){r.checked=false;r.dataset.wasOn='';tally()}});"
        "tally();SV.addEventListener('click',async()=>{const d=chosen();if(!d.length)return;"
        "if(d.some(x=>x.verdict==='correct'&&!/[^\\s\\u00ad\\u200b-\\u200f\\u2028-\\u202e\\u2060-\\u206f\\ufeff]/.test(x.text))){"
        "alert('A correction needs text: type the corrected line, or pick another verdict.');return}"
        "SV.disabled=true;const r=await post('/api/shared',{decisions:d});"
        "if(r.error){alert(r.error);SV.disabled=false;return}"
        "if(r.errors&&r.errors.length){alert('saved '+r.saved+', REFUSED '+r.errors.length+':\\n'+"
        "r.errors.map(x=>'line '+x.id+': '+x.error).join('\\n'))}"
        "location.reload()});"
        "</script>"
    )


def render_page(stem: str = "") -> str:
    """The review page. Deliberately plain -- this is the functional half, not the final UI.

    Every value drawn from an episode goes through html.escape: the card text is ASR output
    and model output, data this pipeline did not author, rendered by a root process. The
    token is never embedded; the operator pastes the one printed to the container log."""
    doc = handle_episode(stem) if stem else handle_index()
    rows = []
    for e in doc.get("entries", []):
        warn = " <b>PERMANENT — this card has no reference</b>" if e.get("permanent") else ""
        # Radios, not submit buttons. Every click used to be a POST and a full page reload,
        # so working one episode threw the reviewer back to the top thirty times; the answers
        # now sit on the page until they hand the whole episode back at once.
        #
        # Only the OFFERED verdicts are rendered -- the same closed set handle_decide_batch
        # enforces. Rendering `force` on an admitted entry would invite a click the server
        # then refuses, with the reviewer unable to tell why.
        buttons = "".join(
            f'<label><input type="radio" name="v{e["index"]}" value="{html.escape(v)}"> {html.escape(v)}</label> '
            for v in e.get("offered", ())
        )
        # A radio group cannot be un-set by clicking, so a reviewer who picks a verdict and
        # THEN wants to check the timestamp first has no way back to undecided: they either
        # save something they are unsure of, or reload and lose the rest of the page.
        # chosen() already submits only :checked rows, so clearing the row is enough to hold
        # it back. Per ROW -- the reviewer is undoing one line, not abandoning the episode.
        buttons += (
            f'<button type="button" class="clear" data-clear="v{e["index"]}" title="leave this line undecided">clear</button>'
        )
        # Every card the line is on. Approximate by construction -- these are ASR word
        # timings -- but a seek target within a second or two is what checking a line needs.
        when = ", ".join(hms(t) for t in e.get("starts", ())) or "no card time"
        # The cards either side, so the reviewer can see whether the queued line is a whole
        # sentence or a fragment of one. Rendered per occurrence and in card order, with the
        # queued line itself marked, because a repeated line's neighbours differ each time.
        ctx = "".join(
            "<div class=ctx>{}<b>{}</b>{}</div>".format(
                "".join(f"<span>{html.escape(b)}</span> " for b in occ.get("before", ())),
                html.escape(e.get("original_text", "")),
                "".join(f" <span>{html.escape(a)}</span>" for a in occ.get("after", ())),
            )
            for occ in e.get("context", ())
        )
        rows.append(
            '<li class="r{}" data-index="{}" data-risk="{}" data-start="{}" '
            'data-length="{}">{}<div class=o>{}</div><div class=p>{}</div>'
            "<small><b>{}</b> \u2014 {} \u2014 {}/{}{}</small><div>{}"
            '<input id="t{}" placeholder="corrected text"></div></li>'.format(
                html.escape(e.get("risk", "")),
                e["index"],
                html.escape(e.get("risk", "")),
                min(e.get("starts") or [float("inf")]),
                max(len(e.get("original_text", "")), len(e.get("proposed_text", ""))),
                ctx,
                html.escape(e.get("original_text", "")),
                html.escape(e.get("proposed_text", "")),
                html.escape(when),
                html.escape(RISK_LABEL.get(e.get("risk", ""), "")),
                html.escape(e.get("stage", "")),
                html.escape(e.get("reason", "")),
                warn,
                buttons,
                e["index"],
            )
        )
    # Grouped show -> season, because rendered flat against the real library this was 294
    # rows of links with no way to find anything. One Pace alone is 457 episodes, so grouping
    # by show is not sufficient on its own.
    groups: dict = {}
    for ep in doc.get("episodes", []):
        groups.setdefault(ep["show"], {}).setdefault(ep["season"], []).append(ep)
    for show, seasons in sorted(groups.items(), key=lambda kv: -sum(e["admitted"] for s in kv[1].values() for e in s)):
        eps_all = [e for s in seasons.values() for e in s]
        adm, ref = sum(e["admitted"] for e in eps_all), sum(e["refused"] for e in eps_all)
        missing_show = sum(1 for e in eps_all if e.get("missing_sidecar"))
        inner = []
        for season, eps in sorted(seasons.items()):
            sa, sr = sum(e["admitted"] for e in eps), sum(e["refused"] for e in eps)
            missing_season = sum(1 for e in eps if e.get("missing_sidecar"))
            removed_season = sum(1 for e in eps if e.get("removed") or e.get("restoring"))
            lis = []
            for ep in eps:
                # The file system's own bytes: a name that is not valid UTF-8 cannot be quoted as text (#402).
                href = "/?stem=" + html.escape(quote(os.fsencode(ep["stem"]), safe="/"))
                missing_ep = bool(ep.get("missing_sidecar"))
                removed_ep = int(ep.get("removed") or 0)
                restoring_ep = int(ep.get("restoring") or 0)
                # data-adm drives the toggle client-side; data-missing/data-rem/data-restoring
                # keep a removal-only or pending-restore episode reachable with zero lines left.
                missing_label = " <span class=ref>subtitle missing</span>" if missing_ep else ""
                removed_label = f" <span class=ref>{removed_ep} removed</span>" if removed_ep else ""
                restoring_label = " <span class=ref>restore pending</span>" if restoring_ep else ""
                lis.append(
                    f'<li class=ep data-adm="{ep["admitted"]}" data-missing="{1 if missing_ep else 0}"'
                    f' data-rem="{removed_ep}" data-restoring="{restoring_ep}">'
                    f'<a href="{href}">{html.escape(ep["name"])}</a> '
                    f"<span class=adm>{ep['admitted']} admitted</span> "
                    f"<span class=ref>{ep['refused']} refused</span>{missing_label}{removed_label}{restoring_label}</li>"
                )
            missing_season_label = f", {missing_season} missing" if missing_season else ""
            inner.append(
                f'<details class=season data-adm="{sa}" data-missing="{1 if missing_season else 0}"'
                f"{' open' if missing_season or removed_season else ''}><summary>{html.escape(season)} — "
                f"<b>{sa}</b> admitted, {sr} refused{missing_season_label}</summary>"
                f"<ul>{''.join(lis)}</ul></details>"
            )
        missing_show_label = f", {missing_show} missing" if missing_show else ""
        rows.append(
            f'<details class=show data-adm="{adm}" data-missing="{1 if missing_show else 0}"'
            f"{' open' if adm or missing_show or any(e.get('removed') or e.get('restoring') for e in eps_all) else ''}>"
            f"<summary>{html.escape(show)} — <b>{adm}</b> admitted (shipped unchecked), "
            f"{ref} refused by the guard{missing_show_label}</summary>{''.join(inner)}</details>"
        )
    # Only on an episode page. A verdict already changes what the NEXT repair run ships;
    # this is for an episode that has ALREADY been muxed, where nothing would re-trigger it.
    # It costs a re-mux of a multi-GB file, so the button says so rather than just doing it.
    #
    # TWO buttons, deliberately. Saving verdicts is cheap and changes what the NEXT repair
    # run ships; applying costs a re-mux of a multi-GB file. One button for both would make
    # every partial pass through an episode trigger one.
    #
    # Sticky, because an episode's queue is long -- 31 rows on the first S31 episode -- and a
    # control the reviewer has to scroll to the end of the list to reach is a control they
    # will not use.
    apply_html = (
        '<hr><div id=bar><button id="save">Save verdicts</button> '
        '<button id="apply">Apply decisions to this episode</button> '
        "<small id=tally></small><br>"
        "<small>Save records your verdicts and stops repair re-applying those lines. Apply "
        "rewrites the subtitle and drops the stamp, so the merge loop re-muxes the file — "
        "only needed for an episode already muxed.</small></div>"
        if stem
        else ""
    )
    removed_html = ""
    if stem and doc.get("removals"):
        items = "".join(
            "<li><span class=o>{}</span> <small>{}</small> "
            '<button type=button class=restore data-id="{}">restore line</button></li>'.format(
                html.escape(str(r.get("text", ""))),
                html.escape(hms(r.get("line_start")) if r.get("line_start") is not None else "no time"),
                html.escape(str(r.get("id", ""))),
            )
            for r in doc.get("removals", ())
        )
        removed_html = (
            '<hr><div id="removed-lines"><p><b>Removed lines</b> — restore one to bring it back on the '
            f"next Apply.</p><ul>{items}</ul></div>"
        )
    error_html = f"<p><b>{html.escape(str(doc['error']))}</b></p>" if doc.get("error") else ""
    missing_html = ""
    if stem and doc.get("missing_sidecar"):
        missing_html = (
            '<hr><div id="missing-sidecar"><p><b>The delivered subtitle is missing.</b> '
            f"<code>{html.escape(doc.get('missing_sidecar_name') or 'subtitle')}</code> "
            "can be made again from stored data, with no transcription and no model call.</p>"
            '<button id="redeliver">Make subtitle again</button> '
            '<small id="redeliver-status"></small></div>'
        )
    zero_adm = sum(1 for e in doc.get("episodes", []) if not e["admitted"])
    hidden_refusals = sum(e["refused"] for e in doc.get("episodes", []) if not e["admitted"])
    counts: dict = {}
    for e in doc.get("entries", []):
        counts[e.get("risk", "")] = counts.get(e.get("risk", ""), 0) + 1
    controls = (
        # On an episode page the order is a claim about what is below it, so the page backs
        # the claim with the counts rather than leaving the reviewer to take it on trust.
        '<p><label>Order: <select id="episode-sort">'
        '<option value="risk" selected>risk first</option>'
        '<option value="chronological">chronological</option>'
        '<option value="queue">queue order</option>'
        '<option value="longest">longest first</option>'
        "</select></label> <small>Reorders this page only; verdicts keep their JSONL indexes.</small></p>"
        "<p><small>Risk summary: "
        + ", ".join(f"<b>{counts.get(k, 0)}</b> {RISK_LABEL[k]}" for k in RISK_ORDER)
        + ". Times are the card start, approximate to the ASR word timings.</small></p>"
        if stem
        else (
            '<p><a href="/shared">shared lines →</a> — the ones in more than one episode, '
            "asked once instead of once per episode.</p>"
            '<p><input id="filter" size=32 placeholder="filter by show or episode…"> '
            f'<label><input type="checkbox" id="showall"> also show the {zero_adm} episodes with nothing '
            f"admitted ({hidden_refusals} guard refusals — the audit backlog)</label></p>"
        )
    )
    episode_sort_script = (
        "const ES=document.getElementById('episode-sort'),ER={words:0,substitution:1,punctuation:2};"
        "function sortEpisode(mode){const list=document.getElementById('list');"
        "const rows=[...list.querySelectorAll('li[data-index]')];"
        "rows.sort((a,b)=>{let d;if(mode==='chronological')d=Number(a.dataset.start)-Number(b.dataset.start);"
        "else if(mode==='queue')d=Number(a.dataset.index)-Number(b.dataset.index);"
        "else if(mode==='longest')d=Number(b.dataset.length)-Number(a.dataset.length);"
        "else d=ER[a.dataset.risk]-ER[b.dataset.risk];"
        "return d||Number(a.dataset.index)-Number(b.dataset.index)});rows.forEach(row=>list.appendChild(row))}"
        "const EPISODE_SORT_KEY='dubtitlerr_episode_sort';"
        "try{const saved=localStorage.getItem(EPISODE_SORT_KEY);"
        "if(['risk','chronological','queue','longest'].includes(saved))ES.value=saved}catch(e){}"
        "sortEpisode(ES.value);ES.addEventListener('change',()=>{sortEpisode(ES.value);"
        "try{localStorage.setItem(EPISODE_SORT_KEY,ES.value)}catch(e){}});"
        if stem
        else ""
    )
    return (
        "<!doctype html><meta charset=utf-8><title>DubTitlerr review</title>"
        f"<style>{_CSS}</style>"
        "<h1>Review</h1>"
        f"{controls}"
        f"{error_html}"
        f"{missing_html}"
        f"{removed_html}"
        f"<div id=list>{''.join(rows)}</div>"
        f"{apply_html}"
        "<script>"
        f"const STEM={_js(doc.get('stem', ''))};"
        f"{episode_sort_script}"
        # The session cookie rides along by itself; the header proves the write came from this page, not a cross-site form.
        "async function post(p,b){return (await fetch(p,{method:'POST',headers:{'Content-Type':'application/json',"
        "'X-DubTitlerr-Request':'1'},"
        "body:JSON.stringify(b)})).json()}"
        # One request for the whole episode. Sequential per-verdict posts would each be a
        # read-modify-write of two whole files over the media mount, and concurrent ones
        # would race each other.
        "function chosen(){return [...document.querySelectorAll('#list input[type=radio]:checked')]"
        ".map(r=>({index:Number(r.name.slice(1)),verdict:r.value,"
        "text:(document.getElementById('t'+r.name.slice(1))||{}).value||''}))}"
        "const SV=document.getElementById('save'),TAL=document.getElementById('tally');"
        "function tally(){if(!TAL)return;const n=chosen().length,"
        "t=document.querySelectorAll('#list li input[type=radio]').length?"
        "new Set([...document.querySelectorAll('#list input[type=radio]')].map(r=>r.name)).size:0;"
        "SV.textContent=n?('Save '+n+' verdict'+(n==1?'':'s')):'Save verdicts';SV.disabled=!n;"
        "TAL.textContent=(t-n)+' still undecided'}"
        "document.addEventListener('change',e=>{if(e.target.type==='radio')tally()});"
        # data-clear carries the radio GROUP name, so one handler serves both pages.
        "document.addEventListener('click',function(ev){"
        "const b=ev.target.closest&&ev.target.closest('button.clear');if(!b)return;"
        "const g=b.getAttribute('data-clear');"
        "document.querySelectorAll('#list input[type=radio]').forEach(function(r){if(r.name===g)r.checked=false});"
        "tally()});"
        # A second click on the already-chosen radio clears it too. The button is the
        # discoverable route; this is for a reviewer who has learned the page.
        "document.addEventListener('mousedown',function(ev){const r=ev.target;"
        "if(r&&r.type==='radio')r.dataset.wasOn=r.checked?'1':''});"
        "document.addEventListener('click',function(ev){const r=ev.target;"
        "if(r&&r.type==='radio'&&r.dataset.wasOn){r.checked=false;r.dataset.wasOn='';tally()}});"
        "if(SV){tally();SV.addEventListener('click',async()=>{const d=chosen();if(!d.length)return;"
        "if(d.some(x=>x.verdict==='correct'&&!/[^\\s\\u00ad\\u200b-\\u200f\\u2028-\\u202e\\u2060-\\u206f\\ufeff]/.test(x.text))){"
        "alert('A correction needs text: type the corrected line, or pick another verdict.');return}"
        "SV.disabled=true;const r=await post('/api/decide',{stem:STEM,decisions:d});"
        # Errors are NAMED, not counted. A reviewer told "2 refused" cannot tell which two of
        # their thirty verdicts did not land, and a verdict that vanishes quietly is the
        # exact failure this loop exists to prevent.
        "if(r.error){alert(r.error);SV.disabled=false;return}"
        "if(r.errors&&r.errors.length){alert('saved '+r.saved+', REFUSED '+r.errors.length+':\\n'+"
        "r.errors.map(x=>'entry '+x.index+': '+x.error).join('\\n'))}"
        "else if(r.warning){alert(r.warning)}"
        "location.reload()})}"
        "const RD=document.getElementById('redeliver'),RS=document.getElementById('redeliver-status');"
        "if(RD){RD.addEventListener('click',async()=>{RD.disabled=true;if(RS)RS.textContent='';"
        "try{const r=await post('/api/redeliver',{stem:STEM});"
        "if(r.error){if(RS)RS.textContent=r.error;RD.disabled=false;}"
        "else if(RS)RS.textContent=r.message||'The subtitle was made again.';}"
        "catch(e){if(RS)RS.textContent='Request failed';RD.disabled=false;}})}"
        "document.querySelectorAll('button.restore').forEach(function(b){b.addEventListener('click',async function(){"
        "b.disabled=true;const r=await post('/api/restore',{stem:STEM,id:b.dataset.id});"
        "if(r.error){alert(r.error);b.disabled=false}else location.reload()})});"
        "const ap=document.getElementById('apply');"
        "if(ap){ap.addEventListener('click',async()=>{ap.disabled=true;"
        "const r=await post('/api/apply',{stem:STEM});"
        "alert(r.error?r.error:(r.changed?('re-opened: '+r.changed+' card(s) changed; '+("
        "r.queued?'rebuild queued':'rebuild NOT queued'+(r.queue_error?' ('+r.queue_error+')':''))):"
        "'nothing to apply for this episode'));ap.disabled=false})}"
        # Hiding is right -- the refusal backlog is work the owner explicitly deferred -- but
        # hiding it SILENTLY would make thousands of real items invisible to anyone who did
        # not know the toggle existed, so the control names the count it conceals.
        "const F=document.getElementById('filter'),SA=document.getElementById('showall');"
        "function apply(){const q=(F&&F.value||'').toLowerCase(),all=SA&&SA.checked;"
        "document.querySelectorAll('#list li.ep').forEach(li=>{"
        "const t=li.textContent.toLowerCase(),adm=+li.dataset.adm,miss=li.dataset.missing==='1',"
        "rem=+li.dataset.rem||0,rest=+li.dataset.restoring||0;"
        "li.style.display=((all||adm>0||miss||rem>0||rest>0)&&(!q||t.includes(q)))?'':'none'});"
        "document.querySelectorAll('#list details').forEach(d=>{"
        "const vis=[...d.querySelectorAll('li.ep')].some(li=>li.style.display!=='none');"
        "d.style.display=vis?'':'none';if(q&&vis)d.open=true});}"
        "if(F){F.addEventListener('input',apply);SA.addEventListener('change',apply);apply()}"
        "</script>"
    )


def render_locked(page_kind: str, setup: bool = False) -> str:
    """The shell shown instead of render_page()/render_shared() when review_auth.decide()
    refuses the GET -- same chrome (title, CSS, the token box and its JS) as the real
    page, but the episode/shared list is never built: handle_index()/handle_episode()/
    handle_shared() walk MERGE_ROOTS and the decision stores and return every stem and
    every card's original/proposed text, so the one thing this shell must not do is
    call any of them. NO script and NO fetch() call either -- there is nothing to save from
    a page that was never shown data. page_kind ("page" or "shared") picks only the <h1>;
    ``setup`` points at first-run setup instead of sign-in."""
    h1 = "Shared lines" if page_kind == "shared" else "Review"
    back = '<p><a href="/">← all episodes</a></p>' if page_kind == "shared" else ""
    return (
        "<!doctype html><meta charset=utf-8><title>DubTitlerr review</title>"
        f"<style>{_CSS}</style>"
        f"<h1>{h1}</h1>"
        f"{back}"
        '<p id="needs-token">Sign in to load the queue.</p>'
        "<p>"
        + (
            'No accounts exist yet: <a href="/review/setup">create the first admin</a>.'
            if setup
            else 'Or <a href="/review/login">sign in with your account</a>.'
        )
        + "</p>"
    )


RUN_STATUS_STALE_S = 45 * 60  # ACQUIRE alone can run 30 minutes, and a status is written once, at the start of a stage
_RUN_ROWS = (("generate", "gen"), ("merge", "merge"))  # the response key, and the loop's status file
_RUN_FIELDS = {
    "gen": ("show", "episode", "stage", "started_at", "updated_at", "sweep_started_at"),
    "merge": ("episode", "stage", "started_at", "updated_at"),
}


def _run_row(loop: str, now: float) -> dict:
    """One loop's row for /api/runs/current. A missing, unreadable or malformed file is {"state": "unknown"}; an idle loop is
    {"state": "idle", "updated_at"}; a running one carries the known fields (text and numbers only, never a path) and
    stale: true once its updated_at is older than RUN_STATUS_STALE_S. An idle row is never stale: waiting for the next pass is
    what idle means, and that wait is hours long by default."""
    doc = common.read_run_status(loop)
    if doc is None:
        return {"state": "unknown"}
    updated = doc.get("updated_at")
    if isinstance(updated, bool) or not isinstance(updated, (int, float)):
        return {"state": "unknown"}
    if doc.get("state") == "idle":
        return {"state": "idle", "updated_at": updated}
    row: dict = {"state": "running"}
    for key in _RUN_FIELDS[loop]:
        value = doc.get(key)
        if isinstance(value, str):
            row[key] = value[:300]
        elif isinstance(value, (int, float)) and not isinstance(value, bool):
            row[key] = value
        elif key in doc and value is None:
            row[key] = None
    if not isinstance(row.get("stage"), str):
        return {"state": "unknown"}
    if now - updated > RUN_STATUS_STALE_S:
        row["stale"] = True
    return row


def handle_runs_current() -> dict:
    """GET /api/runs/current: the Generate and Merge rows the Runs page shows under "Now running"."""
    now = time.time()
    return {key: _run_row(loop, now) for key, loop in _RUN_ROWS}


def handle_healthz() -> tuple:
    """Return 200 OK or 503 Service Unavailable based on heartbeat conditions.

    Response shape: {"ok": True} on 200, {"ok": False, "reasons": [...]} on 503.
    Never raises, never includes a filesystem path."""
    hb = common.read_heartbeat()
    if hb is None:
        return 503, {"ok": False, "reasons": ["no heartbeat yet"]}

    now = time.time()
    last_sweep_end = hb.get("last_sweep_end")
    # alive_at: the builder's sign of life, written at every stage start, every episode, and while it waits for its schedule
    # window or idles between passes. A pass that takes a day, or a window that stays closed for one, is not a dead builder.
    alive_at = hb.get("alive_at")
    alive_at = float(alive_at) if isinstance(alive_at, (int, float)) and not isinstance(alive_at, bool) else None
    rescan_interval = int(os.environ.get("RESCAN_INTERVAL", "21600"))
    reasons = []

    if last_sweep_end is None and alive_at is None:
        reasons.append("stale: no sweep has completed yet")
    else:
        seen = max(t for t in (float(last_sweep_end) if last_sweep_end is not None else None, alive_at) if t is not None)
        if (now - seen) > 3 * rescan_interval:
            if alive_at is None:  # no alive_at at all: the rule as it was, on last_sweep_end
                reasons.append(f"stale: last sweep ended {now - seen:.0f}s ago (threshold {3 * rescan_interval}s)")
            else:
                reasons.append(f"stale: no sign of life for {now - seen:.0f}s (threshold {3 * rescan_interval}s)")

    if not hb.get("roots_readable", True):
        reasons.append("roots_readable is false")

    if not hb.get("order_file_present", True):
        reasons.append("order_file_present is false")

    if reasons:
        return 503, {"ok": False, "reasons": reasons}
    return 200, {"ok": True}


class Handler(http.server.BaseHTTPRequestHandler):
    # BaseHTTPRequestHandler.timeout is None, and socketserver.StreamRequestHandler.setup()
    # only calls connection.settimeout() when it is not None -- so without this rfile.read()
    # blocks with no deadline. The 1MB cap bounds MEMORY per request and nothing else: a
    # client declaring a legal length and dripping a byte a minute pins a worker thread
    # BEFORE review_auth.decide() is reached, and ThreadingHTTPServer spawns those threads uncapped.
    # 30s is long for a review POST (a verdict is a few hundred bytes) and short for a drip.
    timeout = 30

    def _client(self) -> str:
        """The peer address (throttle key); empty when the transport has none."""
        return (getattr(self, "client_address", None) or ("",))[0]

    def _send(self, status, payload, ctype="application/json", extra=None):
        raw = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(raw)))
        # No framing, no sniffing, no referrer: the page renders text this pipeline did not
        # author, and the token must not ride out on a Referer header.
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-store")
        if status == 429 and isinstance(payload, dict) and payload.get("retry_after"):
            self.send_header("Retry-After", str(int(payload["retry_after"])))
        if self.path.split("?", 1)[0].startswith("/review"):
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; script-src 'self'; style-src 'self'; "
                "img-src 'self' data:; media-src 'self' blob:; connect-src 'self'; "
                "object-src 'none'; base-uri 'self'; frame-ancestors 'none'",
            )
        for name, value in (extra or {}).items():
            for v in value if isinstance(value, list) else [value]:  # a login sends two Set-Cookie lines
                self.send_header(name, v)
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        from urllib.parse import parse_qs, urlparse

        u = urlparse(self.path)
        # The classic pages accept a signed-in session, the token header and, for these page routes only, the legacy token
        # cookie (review_auth.authenticate). /api/* never reads that cookie.
        hdrs = dict(self.headers.items())
        if u.path == "/shared":
            _role, why = review_auth.role_for("GET", "/shared", hdrs)
            if why is not None:
                return self._send(200, render_locked("shared", setup=why == 409).encode(), "text/html; charset=utf-8")
            return self._send(200, render_shared().encode("utf-8", "replace"), "text/html; charset=utf-8")
        if u.path in ("/", "/index.html"):
            _role, why = review_auth.role_for("GET", u.path, hdrs)
            if why is not None:
                return self._send(200, render_locked("page", setup=why == 409).encode(), "text/html; charset=utf-8")
            # surrogateescape turns the bytes of a non-UTF-8 file name back into the stem the walk found; the page shows
            # such a byte as "?".
            stem = (parse_qs(u.query, errors="surrogateescape").get("stem") or [""])[0]
            return self._send(200, render_page(stem).encode("utf-8", "replace"), "text/html; charset=utf-8")
        if u.path == "/healthz":
            status, payload = handle_healthz()
            return self._send(status, payload)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        status, payload, extra = route_full(
            "GET",
            u.path,
            q,
            None,
            client=self._client(),
            headers=dict(self.headers.items()),
        )
        ctype = "application/json"
        if isinstance(payload, bytes):
            if u.path == "/api/audio":
                ctype = "audio/wav"
            else:
                ctype = {".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml", ".woff2": "font/woff2"}.get(
                    Path(u.path).suffix, "text/html; charset=utf-8"
                )
        self._send(status, payload, ctype, extra)

    def do_POST(self):
        self._with_body("POST")

    def do_PUT(self):
        self._with_body("PUT")

    def do_DELETE(self):
        self._with_body("DELETE")

    def _with_body(self, method: str):
        # The body is read BEFORE review_auth.decide() runs, so this bound is what stands between an
        # unauthenticated caller and this root process's memory. int("-1") does NOT raise, so
        # a declared length of -1 slipped past a `> cap` test and rfile.read(-1) then read to
        # EOF -- unbounded, which is exactly what the check existed to prevent. Anything not
        # a non-negative integer is refused without reading a byte.
        raw = self.headers.get("Content-Length")
        if method == "DELETE" and raw is None:
            raw = "0"  # a DELETE normally has no body
        try:
            n = int(raw or "")
        except (TypeError, ValueError):
            return self._send(411, {"error": "a valid Content-Length is required"})
        if n < 0:
            return self._send(411, {"error": "a valid Content-Length is required"})
        if n > 1 << 20:
            return self._send(413, {"error": "body too large"})
        if self.path.split("?", 1)[0] in _SMALL_JSON_ROUTES:
            # Unauthenticated, so stricter than the other POSTs: JSON only, and a few KiB at most.
            if n > LOGIN_MAX_BODY:
                return self._send(413, {"error": "body too large"})
            if self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
                return self._send(415, {"error": "application/json is required"})
        path_only = self.path.split("?", 1)[0]
        is_webhook = method == "POST" and path_only in review_webhooks.WEBHOOK_ROUTES
        if n > 0 and not is_webhook and self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() in _FORM_TYPES:
            return self._send(415, {"error": "application/json is required"})
        if is_webhook:
            # The webhook handler wants the RAW bytes: it checks its token first, then the 256 KiB cap, then parses,
            # so a bad JSON body is a 400 (not a silent {}) and an oversize one a 413. Read at most cap + 1 bytes.
            body = self.rfile.read(min(n, review_webhooks.BODY_CAP + 1))
        else:
            strict = (method, path_only) in _JSON_REQUIRED
            try:
                body = json.loads(self.rfile.read(n) or b"{}")
            except ValueError:
                body = None if strict else {}
            if body is not None and not isinstance(body, dict):
                body = None if strict else {}  # None reaches route(), which answers 400 once the caller is authorised
        # A write request (POST/PUT/DELETE) is tracked so a graceful stop can let one
        # already in the handler finish its files instead of cutting it off. GET requests
        # -- including a stalled keep-alive socket or an audio preview -- are NOT tracked,
        # so a long-lived read connection can never hold the process open on shutdown.
        write_started = False
        if method != "GET":
            begin = getattr(self.server, "begin_write", None)
            if begin is not None:
                if not begin():
                    return self._send(503, {"error": "server is shutting down"})
                write_started = True
        try:
            status, payload, extra = route_full(
                method,
                self.path,
                body,
                None,
                client=self._client(),
                headers=dict(self.headers.items()),
            )
            self._send(status, payload, extra=extra)
        finally:
            if write_started:
                self.server.end_write()

    def log_message(self, format: str, *args) -> None:  # noqa: A002 - the base class names it this
        # Never log a query string: the webhook routes accept ?token=, and a token in the request line would reach the log.
        log("review server: " + _REQUEST_LINE_QUERY.sub(r"\1?[query hidden]", format % args))


class BoundedHTTPServer(http.server.ThreadingHTTPServer):
    """ThreadingHTTPServer with a ceiling on requests in flight.

    Over the ceiling the connection is CLOSED rather than queued: an unbounded accept queue
    is the same resource exhaustion with an extra step, and a reviewer would rather see a
    dropped connection than a page that hangs. The slot is released in
    process_request_thread's finally, which is the only place that runs for both the served
    and the errored path -- releasing in process_request would return the slot before the
    work it is guarding had started."""

    daemon_threads = True

    def __init__(self, *a, **k):
        self._slots = threading.Semaphore(MAX_CONCURRENT)
        self._write_cond = threading.Condition()
        self._writes_in_flight = 0
        self._stopping = False
        super().__init__(*a, **k)

    def begin_write(self) -> bool:
        """Admit a mutating request, unless shutdown has already begun."""
        with self._write_cond:
            if self._stopping:
                return False
            self._writes_in_flight += 1
            return True

    def end_write(self) -> None:
        with self._write_cond:
            self._writes_in_flight -= 1
            if self._writes_in_flight <= 0:
                self._writes_in_flight = 0
                self._write_cond.notify_all()

    def stop_accepting_writes(self) -> None:
        with self._write_cond:
            self._stopping = True

    def wait_for_writes(self, timeout: float) -> bool:
        """Wait for in-flight mutating requests to finish, up to ``timeout`` seconds."""
        deadline = time.monotonic() + timeout
        with self._write_cond:
            while self._writes_in_flight:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return False
                self._write_cond.wait(remaining)
            return True

    def process_request(self, request, client_address):
        if not self._slots.acquire(blocking=False):
            log(f"review server: refusing {client_address[0]} — {MAX_CONCURRENT} requests already in flight")
            self.close_request(request)
            return
        super().process_request(request, client_address)

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._slots.release()


def warm_cache() -> float:
    """Walk the library and read every queue, so no request has to. Returns what that cost, 0 when it failed.

    The walk is unavoidable once per cache lifetime; WHO waits for it is a choice. Measured
    on the live library, a cold index took over 900s -- and the reviewer was the one sitting
    in front of it, after every deploy. The container has those minutes anyway.

    NEVER RAISES. This runs on a background thread while the server is already accepting
    connections, and a media tree that is not mounted yet must delay the first page rather
    than take the process down."""
    global _REFRESHING
    _REFRESHING = True  # until the queues are read too: requests are served, never made to walk (#393)
    try:
        t = time.monotonic()
        stems = known_stems(refresh=True)
        for stem in stems:
            open_entries(stem)
        cost = time.monotonic() - t
        _hold_until_next_warm(cost)
        log(f"review server: cache warm — {len(stems)} episodes in {cost:.0f}s")
        return cost
    except Exception as exc:  # noqa: BLE001 -- a warmer must not be able to end the process
        log(f"review server: cache warm failed ({exc}) — the first request will pay for it")
        return 0.0
    finally:
        _REFRESHING = False


def _hold_until_next_warm(cost: float) -> None:
    """Keep the list just warmed valid until the next refresh has had time to replace it.

    Counted from now (the queues may have been read after the walk): the walk's own lifetime, which is what the next refresh
    waits out, plus what that refresh will cost (#393)."""
    global _STEMS_CACHE
    with _WALK_LOCK:
        cache = _STEMS_CACHE
        if isinstance(cache, _StemsCache):
            expiry = time.monotonic() + cache.ttl + cost + _WARM_MARGIN_S
            _STEMS_CACHE = _StemsCache(expiry, cache[1], cache[2], cache.key, cache.ttl)


# How long before the CURRENT cache's own tracked expiry to fire the next warm. Small on
# purpose: it only has to beat the gap between expiry and the next re-warm, not the walk
# itself -- a request landing in THAT gap is the exact cold-cache hit this whole mechanism
# exists to prevent.
_WARM_MARGIN_S = 5.0


def _next_warm_delay(stems_cache, now: float, warm_cost: float = 0.0) -> float:
    """Seconds until the next re-warm should start so that it FINISHES (it takes about ``warm_cost``) just before the cache
    warm_cache() just built would expire -- not after. Reported live 2026-09-01: warm_cache
    only ever ran once, at startup; measured on the real 968-episode library the stems TTL
    (STEMS_TTL_FACTOR=20 against a 16.82s walk) expired in ~336s, and every request landing
    after that paid the full cold cost again (measured live: 115-157s), not just the very
    first request after a deploy. Falls back to STEMS_TTL when there is no cache to read an
    expiry from -- the walk failed, or this is the very first call.

    Floored at STEMS_TTL, not a fixed 1s -- also found live: _stems_ttl() scales the cache's
    OWN lifetime to how long its walk took, so a walk that happens to land fast (real NFS
    latency varies, especially while merge_pass is concurrently muxing multi-GB files on the
    same mount) gets assigned a short TTL, which schedules another re-warm soon, which if
    ALSO fast keeps compounding -- observed live as a burst of "cache warm ... in 0s" lines
    seconds apart. STEMS_TTL is already this codebase's own answer to "the shortest sane
    cache lifetime" (see its definition); reusing it here prevents the feedback loop without
    inventing a second constant that could drift from the first."""
    expiry = stems_cache[0] if stems_cache else now + STEMS_TTL
    return max(STEMS_TTL, expiry - now - _WARM_MARGIN_S - warm_cost)


def _warm_cache_forever(stop_event=None) -> None:
    """Keep the cache perpetually warm, not just once at startup.

    A single warm_cache() call goes stale the moment _STEMS_CACHE's own TTL expires, and
    nothing was re-warming it after that -- so the FIRST request after every ~5-6 minute
    window (on the real library) paid the full cold-cache cost `warm_cache`'s own docstring
    says a reviewer should never have to. NEVER RAISES past one iteration: warm_cache()
    already swallows its own failures, so a transient mount hiccup delays the next warm
    rather than killing this thread."""
    while stop_event is None or not stop_event.is_set():
        cost = warm_cache()
        delay = _next_warm_delay(_STEMS_CACHE, time.monotonic(), cost)
        if stop_event is None:
            time.sleep(delay)
        elif stop_event.wait(delay):
            return


def startup_auth() -> None:
    """Auth on: refuse to start without scrypt, import REVIEW_USERNAME/REVIEW_PASSWORD once, seed the API key from the
    review token. Auth off (REVIEW_AUTH=off): nothing to prepare, but say so loudly."""
    if not auth_required():
        log("review server: WARNING auth is off: admin writes are open to anyone who can reach this port")
        return
    if os.environ.get("REVIEW_ADMIN_TOKEN") or os.environ.get("REVIEW_ADMIN_TOKEN_FILE"):
        log("review server: REVIEW_ADMIN_TOKEN is retired and ignored; admins sign in with an account or use the API key")
    if not review_auth.scrypt_available():
        log("review server: hashlib.scrypt is not available in this Python/OpenSSL build; refusing to start with auth on")
        raise SystemExit(2)
    review_auth.import_env_admin()
    review_auth.init_api_key()
    review_auth.dummy_hash()  # built now, so the first login for an unknown name costs one scrypt like every other


# How long a graceful stop waits for mutating requests already in their handler.
# Idle connections and long-lived GET sockets are never waited on; daemon handler
# threads die with the process, and writes are atomic where their file format allows.
SHUTDOWN_DRAIN_S = 10.0


def serve(port: int = 0):
    stopping = threading.Event()
    warm_stop = threading.Event()
    warm_thread = None
    watch_thread = None
    previous = {}

    def _request_stop(_signum, _frame):
        stopping.set()

    # Installed BEFORE any startup work: when python3 is PID 1, the kernel drops SIGTERM
    # for a process still at the default disposition, so a signal during token/auth setup
    # would otherwise be lost. record only handlers whose installation succeeded so a
    # non-main-thread serve() never fails while restoring a handler it did not install.
    for signum in (signal.SIGTERM, signal.SIGINT):
        try:
            previous[signum] = signal.signal(signum, _request_stop)
        except (OSError, ValueError):
            pass
    srv = None
    try:
        # Checked before ANYTHING else, including resolve_token() (which would otherwise
        # mint/print a token nobody needs). A fail-closed opt-in for an unattended deploy:
        # REQUIRE_TOKEN=1 means "never start wide open", so a REVIEW_AUTH=off left behind
        # in an old .env is caught at start, not discovered later by whoever finds the
        # port open.
        if os.environ.get("REQUIRE_TOKEN") == "1" and not auth_required():
            log("review server: REQUIRE_TOKEN=1 but auth is disabled (REVIEW_AUTH=off)")
            raise SystemExit(2)
        resolve_token()  # generates and prints the VALUE on first start, before anything is served
        announce_token()  # and on every start, says where to find it
        startup_auth()
        srv = BoundedHTTPServer((REVIEW_BIND, port or REVIEW_PORT), Handler)
        log(f"review server: listening on {REVIEW_BIND}:{port or REVIEW_PORT}")
        # Started BEFORE serve_forever and as a daemon: the port must open immediately
        # either way, and a warm that is still running must not hold up a shutdown.
        warm_thread = threading.Thread(target=_warm_cache_forever, kwargs={"stop_event": warm_stop}, name="warm", daemon=True)
        warm_thread.start()

        def _watch_stop():
            stopping.wait()
            stop_writes = getattr(srv, "stop_accepting_writes", None)
            if stop_writes is not None:
                stop_writes()
            log("review server: stopping")
            srv.shutdown()

        watch_thread = threading.Thread(target=_watch_stop, name="shutdown", daemon=True)
        watch_thread.start()
        srv.serve_forever()
    finally:
        warm_stop.set()
        if srv is not None:
            stop_writes = getattr(srv, "stop_accepting_writes", None)
            if stop_writes is not None:
                stop_writes()
            wait_writes = getattr(srv, "wait_for_writes", None)
            if wait_writes is not None:
                wait_writes(SHUTDOWN_DRAIN_S)
            close = getattr(srv, "server_close", None)
            if close is not None:
                close()
        # Both threads serve() started are daemons; bounded joins keep them from writing
        # to stdio while the interpreter finalizes without letting a long warm walk hold
        # shutdown open.
        if warm_thread is not None:
            warm_thread.join(1.0)
        if watch_thread is not None and stopping.is_set():
            watch_thread.join(1.0)
        for signum, handler in previous.items():
            signal.signal(signum, handler)


if __name__ == "__main__":
    serve()
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(0)
