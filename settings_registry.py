# ruff: noqa: E501
"""The settings registry (specs/webui-full-settings, S-1): the single source for validation, the API and the UI.

One entry per setting the pipeline reads from the environment. An entry carries its category, label, help text, type, range,
default, `advanced` flag, when a change `applies`, and its `scope`: the process that reads it (gen: gen_loop.sh and its children;
merge: merge_pass.sh and its children; server: review_server.py; container: container_run.sh). A key read by two processes lists
both scopes. `first_wave` entries are editable in v0.3.0; the rest are listed read-only. `managed_by` names who owns a key that is
not edited as a plain value: "connections" (derived from a Connection), "bootstrap" (needed before the store can be read) or
"retired" (the code stopped reading it).

Stdlib only and import-cheap: the shell loops import it through review_settings_write.py on every sweep.
"""

import json
import math
import re
import urllib.parse

URL_RE = re.compile(r"https?://[A-Za-z0-9._~:/?#\[\]@!&*+,=%-]{1,512}")
MODEL_RE = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._:/-]{0,127}")

CATEGORIES = [
    {"id": "general", "label": "General", "summary": "Web server, sign-in and the bootstrap values the container needs first."},
    {"id": "library", "label": "Library", "summary": "Which episodes and languages the builder works on."},
    {"id": "transcription", "label": "Transcription", "summary": "Whisper model, precision and device."},
    {"id": "glossary", "label": "Glossary", "summary": "Name mining, acquisition and wiki verification."},
    {"id": "repair", "label": "Repair", "summary": "How low-confidence lines are repaired and reviewed."},
    {"id": "connections", "label": "Connections", "summary": "The LLM servers each stage talks to."},
    {"id": "output", "label": "Output", "summary": "Merged subtitle styling, review gate and merge pace."},
    {"id": "schedule", "label": "Schedule", "summary": "When the builder runs and what it queues."},
    {"id": "connect", "label": "Connect", "summary": "Plex, WatchState and webhook access."},
]
CATEGORY_IDS = tuple(c["id"] for c in CATEGORIES)
APPLIES = ("next_sweep", "next_show", "next_merge_pass", "next_episode", "restart")
SCOPES = ("gen", "merge", "server", "container")
TYPES = ("bool", "int", "float", "enum", "string", "url", "path_list", "secret")
BOOL_TRUE = ("1", "true", "yes", "on")
BOOL_FALSE = ("0", "false", "no", "off", "dry-run")


class Invalid(ValueError):
    """A value the registry refuses; the message is shown under the field."""


REGISTRY: dict = {}


def _add(
    key, category, label, help, type_, default, scope, applies, *, advanced=False, first_wave=False, managed_by=None, **rules
):
    scope = [scope] if isinstance(scope, str) else list(scope)
    assert key not in REGISTRY, key
    assert category in CATEGORY_IDS and type_ in TYPES and applies in APPLIES and set(scope) <= set(SCOPES), key
    REGISTRY[key] = {
        "key": key,
        "category": category,
        "label": label,
        "help": help,
        "type": type_,
        "default": default,
        "advanced": advanced,
        "applies": applies,
        "scope": scope,
        "first_wave": first_wave,
        "editable": first_wave,
        "secret": type_ == "secret",
        "managed_by": managed_by,
        **rules,
    }


def _wave(key, category, label, help, type_, default, scope, applies, **kw):
    _add(key, category, label, help, type_, default, scope, applies, first_wave=True, **kw)


# --- first wave (editable in v0.3.0) -------------------------------------------------------------------------------------
# fmt: off
_wave('REVIEW_PORT', 'general', 'Web UI port', 'TCP port the review server listens on. The compose port mapping must match the new port, or the page becomes unreachable after the restart.', 'int', 8842, 'server', 'restart', min=1, max=65535)
_wave('REVIEW_BIND', 'general', 'Web UI bind address', 'Address the review server binds to; 0.0.0.0 listens on every interface.', 'string', '0.0.0.0', 'server', 'restart', pattern=r"[A-Za-z0-9.:\-\[\]]{1,253}", pattern_help='must be a host name or IP address')
_wave('FEEDBACK_PROMPT', 'general', 'Feedback prompt', 'Show a feedback card on the review page once per minor release, from 0.6.0. It only links to a GitHub issue form; nothing is sent.', 'bool', True, 'server', 'restart')
_wave('REQUIRE_ENG', 'library', 'Require English audio', 'Only transcribe episodes that carry an English audio track.', 'bool', True, 'gen', 'next_show')
_wave('SKIP_IF_SRT', 'library', 'Skip finished episodes', 'Skip an episode that already has a dubtitles file; turn off to force a fresh transcription.', 'bool', True, 'gen', 'next_show')
_wave('KEEP_LANGS', 'library', 'Languages kept when muxing', 'Comma-separated language codes kept in the muxed file, besides the original language.', 'string', 'eng,en,und,', 'merge', 'next_merge_pass', pattern=r"[A-Za-z,]{0,128}", pattern_help='use comma-separated language codes')
_wave('SUB_LANGS', 'library', 'Subtitle languages accepted', 'Comma-separated language codes treated as usable embedded subtitles.', 'string', 'eng,en,und,', ['gen', 'merge'], 'next_show', pattern=r"[A-Za-z,]{0,128}", pattern_help='use comma-separated language codes')
_wave('MIN_FREE_GB', 'library', 'Minimum free space (GB)', 'A remux is skipped when the disk has less free space than this.', 'float', 5.0, 'merge', 'next_merge_pass', min=0, max=100000)
_wave('REMOTE_PATH_MAPPINGS', 'library', 'Remote path mappings', 'Maps paths a Sonarr or Radarr webhook reports onto library paths (remote=local pairs).', 'string', '', 'server', 'restart')
_wave('WHISPER_MODEL', 'transcription', 'Whisper model', 'Speech-to-text model; a model missing from the model folder is downloaded at the next show.', 'string', 'large-v3-turbo', 'gen', 'next_show', pattern=r"[A-Za-z0-9][A-Za-z0-9._/\-]{0,127}", pattern_help='must be a model name such as large-v3-turbo')
_wave('COMPUTE_TYPE', 'transcription', 'Compute precision', 'Numeric precision faster-whisper runs at.', 'enum', 'int8', 'gen', 'next_show', enum=['int8', 'int8_float16', 'int8_float32', 'int8_bfloat16', 'int16', 'float16', 'float32', 'bfloat16', 'default', 'auto'])
_wave('WHISPER_BEAM_SIZE', 'transcription', 'Beam size', 'Candidate transcriptions kept at each step; higher is slower and can be more accurate.', 'int', 7, 'gen', 'next_show', min=1, max=20)
_wave('ASR_DEVICE', 'transcription', 'Transcription device', 'Device faster-whisper runs on.', 'enum', 'cuda', 'gen', 'next_show', enum=['cuda', 'cpu', 'auto'])
_wave('ASR_MONTHLY_LIMIT_USD', 'transcription', 'Hosted ASR monthly limit (USD)', 'Monthly spending limit for hosted speech services, in US dollars. Defaults to $5.00. Set to 0 to turn the limit off. No request is sent when it would take the month\'s estimated spend over the limit; a service with no known price cannot be used while the limit is on.', 'float', 5.0, 'gen', 'next_show', min=0, max=100000)
_wave('ASR_FALLBACK_TO_LOCAL', 'transcription', 'Fall back to local Whisper', 'When a hosted speech service is busy, errors, is out of credit or over the monthly spending limit, transcribe that episode with local faster-whisper (WHISPER_MODEL, default large-v3-turbo) instead of leaving it for a later sweep. Off by default: the episode gets no subtitle, is retried on a later sweep and its reason is shown on the dashboard. Each fallback episode records in its metadata that the fallback was used.', 'bool', False, 'gen', 'next_show')
_wave('ACQUIRE', 'glossary', 'Acquire missing names', 'Fill glossary names from the wiki for shows without an embedded fansub track.', 'bool', True, 'gen', 'next_show')
_wave('ACQUIRE_APPLY', 'glossary', 'Apply acquired names', 'On: acquisition writes the names it finds. Off: it only logs proposals.', 'bool', True, 'gen', 'next_show')
_wave('VERIFY', 'glossary', 'Verify glossary', 'Off skips the per-show glossary verify step; skipped names stay pending for the next run. Arc tagging keeps its own switch.', 'bool', True, 'gen', 'next_show')
_wave('GLOSSARY_ARC_TAGS', 'glossary', 'Tag glossary arcs', "Fetch each season's story arc titles from the wiki and tag glossary names with them.", 'bool', False, 'gen', 'next_show')
_wave('VERIFY_ARC_GATE', 'glossary', 'Arc gate on verify', "Only accept glossary writes that match the show's stored arc titles.", 'bool', False, 'gen', 'next_show')
_wave('MINE_MIN_COUNT', 'glossary', 'Mining repeat threshold', 'How many times a name must appear before mining adds it.', 'int', 3, 'gen', 'next_show', min=1, max=1000)
_wave('ACQUIRE_MIN_SIM', 'glossary', 'Acquire similarity floor', 'Minimum similarity for an acquired name to count as a match.', 'float', 0.72, 'gen', 'next_show', advanced=True, min=0, max=1)
_wave('VERIFY_DECISION_TAU', 'glossary', 'Decision confidence floor', 'Confidence a decision-model verdict needs before it is trusted.', 'float', 0.5, 'gen', 'next_show', advanced=True, min=0, max=1)
_wave('DECISIONS_APPLY', 'repair', 'Apply stored decisions', 'Use the rulings you already made when repairing.', 'bool', True, 'merge', 'next_merge_pass')
_wave('REPAIR', 'repair', 'Repair', 'Off holds episodes before repair; nothing is muxed or stamped until it is back on.', 'bool', True, 'merge', 'next_merge_pass')
_wave('REPAIR_UNANCHORED', 'repair', 'Unanchored repair', 'Let repair fix lines that no glossary entry anchors; changes many more lines.', 'bool', False, 'merge', 'next_merge_pass')
_wave('RESTORE_PUNCTUATION', 'repair', 'Restore punctuation', 'Run the pass that puts punctuation back into transcribed dialogue.', 'bool', True, 'merge', 'next_merge_pass')
_wave('REPAIR_AUTO_DISMISS_WORDS', 'repair', 'Auto-dismiss word change', 'Word-change size above which a rejected repair is hidden from the review queue.', 'int', 6, 'merge', 'next_merge_pass', min=0, max=1000)
_wave('REPAIR_KEEP_NAME_PARTS', 'repair', 'Keep name parts', 'Stop repair from dropping part of a multi-word name the glossary knows.', 'bool', True, 'merge', 'next_merge_pass')
_wave('REPAIR_EPISODE_DEADLINE', 'repair', 'Episode repair deadline (s)', 'Seconds repair may spend on one episode before giving up; 0 disables the limit.', 'int', 3600, 'merge', 'next_merge_pass', advanced=True, min=0, max=604800)
_wave('DUB_FANSUB_FONT', 'output', 'Match the fansub font', "Use the original fansub's dialogue font for the dub lines in the merged .ass file; signs and songs keep their own styles. Only common fonts are reused, plus fonts attached to the video in mux mode; otherwise Trebuchet MS.", 'bool', True, 'merge', 'next_merge_pass')
_add(
    "DUB_FANSUB_LOOK",
    "output",
    "Carry the fansub look",
    "Reuse the fansub dialogue style's bold, italic and scaled font size when its font is used.",
    "bool",
    True,
    "merge",
    "next_merge_pass",
    advanced=True,
)
_wave('SIGNS_CROSS_TRACK_DEDUP', 'output', 'Drop duplicate signs across tracks', 'Remove a sign that two fansub tracks both carry.', 'bool', True, 'merge', 'next_merge_pass')
_wave('OUTPUT_MODE', 'output', 'Output mode', 'Where the finished subtitle goes. sidecar (the default) leaves it beside the video as a subtitle file and never rewrites the video; mux embeds it in the video as the Dubtitles track and keeps a backup of the original for 14 days. Changing the mode re-delivers every finished episode in the new mode.', 'enum', 'sidecar', ['gen', 'merge', 'server'], 'next_merge_pass', enum=['sidecar', 'mux'])
_wave('OUTPUT_SUFFIX', 'output', 'Sidecar file suffix', 'Sidecar mode names the subtitle file <video name><suffix>.ass or .srt (.ass when signs and songs were merged). The default is the pipeline\'s own file name; change it to the name your player picks up. Empty, or starting with a dot (for example .eng.dubtitles); then letters, digits, dots, dashes and underscores, up to 64 characters in all.', 'string', '.eng.dubtitles', ['gen', 'merge'], 'next_merge_pass', pattern=r"(?:\.[.A-Za-z0-9_-]{0,63})?", pattern_help='start with a dot, then letters, digits, dots, dashes and underscores (up to 64 characters)')
_wave('MUX_BACKUP_DAYS', 'output', 'Keep mux backups (days)', 'Mux mode keeps a hidden copy of each original video next to it for this many days, so a bad mux can be undone. The copy takes the original\'s full size on disk until it is deleted, and a deleted copy can no longer restore the original video. 0 deletes it as soon as the mux is verified.', 'int', 14, 'merge', 'next_merge_pass', min=0, max=365)
_wave('MUX_BACKUP_MIN_FREE_PCT', 'output', 'Free space that mux backups give way to (%)', 'When the disk holding the backups has less free space than this percentage, the oldest backups are deleted first until it is above it again, even if they are younger than the retention days. A deleted backup can no longer restore the original video. 0 turns this off.', 'float', 10.0, 'merge', 'next_merge_pass', min=0, max=50)
_wave('REVIEW_GATE_SHOWS', 'output', 'Shows held for review', 'Colon-separated show folder names. An episode of a listed show is held back from delivery only while it has a repair nobody has reviewed yet; every other episode of the show is delivered as usual.', 'string', '', 'merge', 'next_merge_pass', pattern=r"[^,]{0,512}", pattern_help='use colon-separated show folder names')
_wave('REVIEW_GATE_STALE_DAYS', 'output', 'Review gate stale after (days)', 'Days after which a held episode only gets a log line; it stays held.', 'float', 7.0, 'merge', 'next_merge_pass', min=0, max=3650)
# PUBLISH_GATE stays read-only in the UI for now (like DUR_TOL): the operator sets it
# in the container environment, and the merge pass reads it from there.
_wave('MERGE_INTERVAL', 'output', 'Merge interval (s)', 'Seconds between merge passes.', 'int', 600, 'container', 'restart', min=1, max=604800)
_wave('MERGE_WINDOW', 'schedule', 'Merge window', 'Hours in which a merge pass may run, HH:MM-HH:MM; empty means always.', 'string', '', 'container', 'restart', pattern=r"|(?:[01]\d|2[0-3]):[0-5]\d-(?:[01]\d|2[0-3]):[0-5]\d", pattern_help='use HH:MM-HH:MM or leave empty')
_wave('WATCH_QUEUE_WINDOW_DAYS', 'schedule', 'Watch queue window (days)', 'Queue only shows watched within this many days; empty turns the watch queue off.', 'int', None, 'gen', 'next_sweep', min=1, max=3650)
_wave('WATCH_QUEUE_PIN', 'schedule', 'Always-queued show', 'A show queued however long since it was watched.', 'string', '', 'gen', 'next_sweep')
_wave('LIBRARY_SWEEP', 'schedule', 'Sweep the whole library', 'Off: the builder only runs queued requests, and the merge pass only handles shows with a request.', 'bool', True, ['gen', 'merge'], 'next_sweep')
_wave('PLEX_URL', 'connect', 'Plex URL', 'Address of your Plex server; tokens belong in a secret field.', 'url', '', ['gen', 'merge'], 'next_show')
_wave('PLEX_TOKEN', 'connect', 'Plex token', 'Token the builder uses to refresh Plex and read watch history.', 'secret', None, ['gen', 'merge'], 'next_show')
_wave('PLEX_SECTION', 'connect', 'Plex library section', 'Plex library section id to refresh.', 'string', '7', ['gen', 'merge'], 'next_show', pattern=r"[A-Za-z0-9_-]{1,32}", pattern_help='must be a section id')
_wave('WATCHSTATE_URL', 'connect', 'WatchState URL', 'Address of your WatchState server; tokens belong in a secret field.', 'url', '', 'gen', 'next_show')
_wave('WATCHSTATE_API_KEY', 'connect', 'WatchState API key', 'API key for WatchState.', 'secret', None, 'gen', 'next_show')
_wave('CONTRIBUTE_URL', 'connect', 'Contribution intake URL', 'Where the Contribute button sends a show\'s glossary or subtitle lines after you confirm (https only). Empty: the button is not shown and nothing is ever sent.', 'url', '', 'server', 'restart', pattern=r"|https://.*", pattern_help='must be an https URL')
_wave('WEBHOOK_TOKEN', 'connect', 'Webhook token', 'Secret in the Sonarr and Radarr webhook URL.', 'secret', None, 'server', 'restart')
# Read-only in v0.3.0 (not first wave per binding review fix)
_add('ANIME_ORDER', 'schedule', 'Show order file', 'File listing the shows in the order the builder sweeps them.', 'string', '/config/anime_order.txt', 'gen', 'next_sweep', pattern=r"/[^\x00-\x1f]{0,500}", pattern_help='must be an absolute path')
# fmt: on

# --- the rest: listed read-only until a later release ---------------------------------------------------------------------
# key|category|type|default (JSON)|scope(,)|applies|managed_by|label|help. Advanced unless bootstrap or connection-managed.
_TAIL = r"""
REVIEW_MAX_CONCURRENT^general^int^16^server^restart^-^Concurrent requests^Most requests the review server handles at once.
REVIEW_STEMS_TTL^general^float^30^server^restart^-^Episode list cache (s)^How long the episode list is reused before the library is walked again.
REVIEW_STEMS_TTL_FACTOR^general^float^20^server^restart^-^Episode list cache factor^Multiplier on the measured walk time that stretches the cache lifetime.
REVIEW_RESTART^general^int^15^container^restart^-^Server restart delay (s)^Wait before the supervisor restarts a review server that exited.
REVIEW_AUTH^general^string^""^server^restart^bootstrap^Authentication mode^Only the value off disables authentication; set in the container environment.
REQUIRE_TOKEN^general^bool^false^server^restart^bootstrap^Refuse to start without auth^When 1 the server refuses to start with authentication off.
REVIEW_COOKIE_SECURE^general^bool^false^server^restart^bootstrap^Always mark the sign-in cookie Secure^When 1 the session cookie always carries the Secure flag, for a server reached over HTTPS through a proxy that does not send X-Forwarded-Proto.
REVIEW_TOKEN^general^secret^^server^restart^bootstrap^Review token^Shared review token from the container environment.
REVIEW_ADMIN_TOKEN^general^secret^^server^restart^retired^Admin token (retired)^The admin token was retired in 0.3.0; the API key (Settings -> General -> Security) replaces it.
REVIEW_ADMIN_TOKEN_FILE^general^string^""^server^restart^retired^Admin token file (retired)^The admin token was retired in 0.3.0; the API key replaces it.
REVIEW_USERNAME^general^string^""^server^restart^bootstrap^Initial user name^User name imported as the first admin.
REVIEW_PASSWORD^general^secret^^server^restart^bootstrap^Initial password^Password imported as the first admin.
REVIEW_PASSWORD_FILE^general^string^""^server^restart^bootstrap^Initial password file^File holding the initial password.
CONFIG_DIR^general^string^"/config"^container^restart^bootstrap^Config folder^Where settings, requests and reports live.
APP_DIR^general^string^"/app"^container^restart^bootstrap^App folder^Where the builder code lives in the container.
RUNTIME_ENV_FILE^general^string^""^container^restart^bootstrap^Old runtime file^The pre-0.3.0 runtime.env path; read once by the migration.
EFFECTIVE_ENV_FILE^general^string^""^container^restart^bootstrap^Effective report file^Where the generate loop reports what it runs with.
STOP_FLAG^general^string^"/tmp/dubtitlerr.stop"^container^restart^bootstrap^Soft stop flag^File whose presence asks the loops to stop between units.
PYTHONPATH^general^string^""^container^restart^bootstrap^Python path^Module search path inside the container.
MEDIA_UID^general^int^1000^container^restart^bootstrap^Media user id^Owner id for files the builder writes.
MEDIA_GID^general^int^100^container^restart^bootstrap^Media group id^Group id for files the builder writes.
MEDIA_ROOT^general^string^"/media"^container^restart^bootstrap^Media root^Mount root of the media library.
OUTPUT_ROOT^general^string^""^container^restart^bootstrap^Output root^Redirects writes onto another disk.
ANIME_ROOT^general^string^"/media/Anime Library"^container^restart^bootstrap^Anime library^Folder holding the shows.
MUX_ROOTS^general^path_list^"/data/Media/Anime Library"^container^restart^bootstrap^Mux roots^Library folders the muxer may write in.
MERGE_ROOTS^general^path_list^"/data/Media/Anime Library"^container^restart^bootstrap^Merge roots^Library folders the merge pass walks.
GLOSSARY_DIR^general^string^"/config/glossaries"^container^restart^bootstrap^Glossary folder^Where per-show glossaries live.
MODEL_DIR^general^string^"/subgen/models"^container^restart^bootstrap^Model folder^Where speech models are stored.
DUBTITLERR_TAG^general^string^"latest"^container^restart^bootstrap^Image tag^Compose image tag.
CONFIG_ROOT^general^string^"./dubtitlerr-config"^container^restart^bootstrap^Config mount^Host folder mounted as the config folder.
SUBS_REPO^general^string^""^container^restart^bootstrap^Subtitle repo^Publish tool: local clone of the subtitle repository.
GITHUB_PAT^general^secret^^container^restart^bootstrap^GitHub token^Publish tool credential.
GITHUB_USER^general^string^"x-access-token"^container^restart^bootstrap^GitHub user^Publish tool user name.
GITHUB_WIKI^general^url^""^container^restart^bootstrap^GitHub wiki^Publish tool wiki remote; tokens belong in a secret field.
FORGEJO_WIKI^general^url^""^container^restart^bootstrap^Forgejo wiki^Publish tool wiki remote; tokens belong in a secret field.
PUBLISH_APPLY^general^bool^false^container^restart^bootstrap^Publish for real^Publish tool: push instead of a dry run.
SHOWS^general^string^""^container^restart^bootstrap^Publish shows^Publish tool: shows to publish.
DECISIONS_DIR^general^string^"/config/decisions"^merge,server^next_merge_pass^-^Decisions folder^Where review verdicts are stored.
REQUESTS_DIR^general^string^"/config/requests"^gen,server^next_sweep^-^Requests folder^Where run requests are queued.
SCHEDULE_FILE^general^string^"/config/schedule.json"^gen,server^next_sweep^-^Schedule file^Where the run window is stored.
HEARTBEAT_PATH^general^string^"/config/heartbeat.json"^container,gen,merge,server^next_show^-^Heartbeat file^Where the builder reports progress.
GLOSSARY_LOCK_WAIT^general^float^5^gen,merge,server^next_show^-^Lock wait (s)^How long a background writer waits for a busy glossary.
GLOSSARY_LOCK_WAIT_INTERACTIVE^general^float^600^server^restart^-^Interactive lock wait (s)^How long a person waits for a busy glossary.
REPAIR_PROFILES^general^string^""^server^restart^retired^Repair profiles (retired)^Imported once as Connections; no longer read.
RUNTIME_VERIFY_BACKENDS^general^string^""^server^restart^retired^Allowed verify backends (retired)^No longer read; Connections replace it.
RUNTIME_DECISION_MODELS^general^string^""^server^restart^retired^Allowed decision models (retired)^No longer read; Connections replace it.
FFMPEG_TIMEOUT^transcription^int^1800^gen^next_show^-^ffmpeg timeout (s)^Wall-clock limit for one audio decode.
FFPROBE_TIMEOUT^transcription^int^60^gen^next_show^-^ffprobe timeout (s)^Wall-clock limit for one probe.
WHISPER_AUDIO_FILTER^transcription^string^"highpass=f=80,compand=attacks=0.001:decays=0.2:points=-80/-80|-30/-15|0/-3|20/-3"^gen^next_show^-^Audio filter^ffmpeg filter applied before transcription; empty disables it.
SEASON_PRIORITY_FILE^transcription^string^""^gen^next_show^-^Season priority file^File ordering seasons within a show.
SEASON_START^transcription^int^0^gen^next_show^-^First season^Season the sweep starts from.
DUR_TOL^output^float^2^merge^next_merge_pass^-^Duration tolerance (s)^Largest length difference allowed between video and subtitles.
PUBLISH_GATE^output^enum^"report"^merge^next_merge_pass^-^Publish gate^off skips the publish gate; report (the default) logs its findings and delivers anyway; enforce refuses a failing episode and records the refusal. Any other value stops the merge pass. The thresholds below are the fork's values, a starting point, not tuned on ours.
PUBLISH_GATE_MAX_CHARS^output^int^88^merge^next_merge_pass^-^Gate card width (chars)^Most characters allowed in one card after joining its lines; the fork's value, measured on the fork's library: a starting point, not tuned on ours.
PUBLISH_GATE_MAX_LINE^output^int^46^merge^next_merge_pass^-^Gate line width (chars)^Longest single line allowed; the fork's value, measured on the fork's library: a starting point, not tuned on ours.
PUBLISH_GATE_MAX_DUR^output^float^7.5^merge^next_merge_pass^-^Gate card duration (s)^Longest card allowed; the fork's value, measured on the fork's library: a starting point, not tuned on ours.
PUBLISH_GATE_MIN_COVER^output^float^0.9^merge^next_merge_pass^-^Gate coverage floor^Last cue end over video duration; the fork's value, measured on the fork's library: a starting point, not tuned on ours.
PUBLISH_GATE_MIN_CARDS_PER_MIN^output^float^6^merge^next_merge_pass^-^Gate density floor (cards/min)^Fewest cards per minute of video; the fork's value, measured on the fork's library: a starting point, not tuned on ours.
PUBLISH_GATE_MIN_PUNCT_ENDED^output^float^0.5^merge^next_merge_pass^-^Gate punctuation floor^Share of sentence-final cards ending on punctuation; the fork's value, measured on the fork's library: a starting point, not tuned on ours.
PUBLISH_GATE_MAX_ORPHAN^output^float^0.15^merge^next_merge_pass^-^Gate orphan ceiling^Largest share of lowercase-start cards after a sentence end; the fork's value, measured on the fork's library: a starting point, not tuned on ours.
PUBLISH_GATE_MIN_NAME_LEN^output^int^3^merge^next_merge_pass^-^Gate name length floor^Shortest glossary key checked as a mishear; the fork's value.
DUB_SUFFIX^output^string^".eng.dubtitles.srt"^merge^next_merge_pass^-^Sidecar suffix^File suffix of the dubtitle sidecar.
MINE_EXTRACT_TIMEOUT^glossary^float^600^gen^next_show^-^Mining extract timeout (s)^Limit for extracting one embedded track.
MINE_MAX_LOWER_SHARE^glossary^float^0.6^gen^next_show^-^Mining lowercase share^Names mostly written in lowercase are dropped above this share.
MINE_MIN_LOWER_EVIDENCE^glossary^int^3^gen^next_show^-^Mining lowercase evidence^Occurrences needed before the lowercase share applies.
ACQUIRE_CONTEXT_LINES^glossary^int^4^gen^next_show^-^Acquire context lines^Transcript lines quoted per name.
ACQUIRE_DECISION_TAU^glossary^float^0.8^gen^next_show^-^Acquire decision floor^Confidence floor for the decision model during acquisition.
ACQUIRE_GROWTH_MAX^glossary^int^2^gen^next_show^-^Acquire growth limit^Largest growth of a name in words.
ACQUIRE_MIN_COUNT^glossary^int^3^gen^next_show^-^Acquire minimum count^Occurrences needed for an acquired name.
ACQUIRE_MIN_SHARE^glossary^float^0.8^gen^next_show^-^Acquire minimum share^Share of occurrences that must agree.
ACQUIRE_NEAR_MISS_MIN_COUNT^glossary^int^2^gen^next_show^-^Acquire near-miss count^Occurrences needed for a near-miss spelling.
ACQUIRE_NO_CACHE^glossary^bool^false^gen^next_show^-^Acquire without cache^Any value turns the adjudication cache off.
ACQUIRE_TIMEOUT^glossary^int^1800^gen^next_show^-^Acquire timeout (s)^Wall-clock limit for one show's acquisition.
ACQUIRE_UNSEEN_SIM^glossary^float^0.98^gen^next_show^-^Acquire unseen similarity^Similarity needed for a name never seen in the transcript.
ARC_MIN_TITLES^glossary^int^10^gen^next_show^-^Arc minimum titles^Arc titles needed before arc gating applies.
ARC_TAGS_TIMEOUT^glossary^int^600^gen^next_show^-^Arc tag timeout (s)^Wall-clock limit for arc tagging.
VERIFY_COMMON_WORD_ARC_RESCUE^glossary^bool^false^gen^next_show^-^Rescue common words by arc^Let an arc match rescue a common word.
VERIFY_DECISION_BREAKER^glossary^int^5^gen^next_show^-^Decision breaker^Consecutive failures before the decision model is skipped.
VERIFY_DECISION_FALLBACK^glossary^string^"none"^gen^next_show^-^Decision fallback^none or local: what to do when the decision model fails.
VERIFY_DECISION_LOCAL_BACKEND^glossary^string^""^gen^next_show^-^Decision local backend^Local backend used by the fallback.
VERIFY_DECISION_RETRIES^glossary^int^0^gen^next_show^-^Decision retries^Retries per decision request.
VERIFY_DECISION_WORKERS^glossary^int^1^gen^next_show^-^Decision workers^Parallel decision requests.
VERIFY_MAX_TOKENS^glossary^int^512^gen^next_show^-^Verify token budget^Largest reply the verify step asks for.
VERIFY_NO_JOURNAL^glossary^bool^false^gen^next_show^-^Verify without journal^Any value turns the adjudication journal off.
VERIFY_QUEUE_BLOCKED_EXPANSIONS^glossary^bool^true^gen^next_show^-^Queue blocked expansions^Send blocked name expansions to review.
VERIFY_QUEUE_NO_MATCH^glossary^bool^false^gen^next_show^-^Queue unmatched names^Send names with no wiki match to review.
VERIFY_REFUSE_EXIT^glossary^bool^false^gen^next_show^-^Fail on refusal^Exit non-zero when verify refuses to run.
VERIFY_SKIP_COMMON_WORDS^glossary^bool^true^gen^next_show^-^Skip common words^Do not adjudicate ordinary words.
VERIFY_TIMEOUT^glossary^int^1200^gen^next_show^-^Verify timeout (s)^Wall-clock limit for one show's verification.
VERIFY_WORKERS^glossary^int^4^gen^next_show^-^Verify workers^Parallel adjudications.
VERIFY_WRITE_WHOLE_WORD^glossary^bool^true^gen^next_show^-^Write whole words^Only write whole-word glossary changes.
WIKI_ALLOW_HTTP^glossary^bool^false^gen^next_show^-^Allow plain-http wikis^Allow a wiki over http instead of https.
WIKI_CACHE_DIR^glossary^string^"/config/wiki_cache"^gen^next_show^-^Wiki cache folder^Where fetched wiki indexes are cached.
WIKI_CACHE_TTL^glossary^int^2592000^gen^next_show^-^Wiki cache lifetime (s)^How long a cached wiki index is reused.
WIKI_HOST_ALLOW^glossary^string^""^gen^next_show^-^Allowed wiki hosts^Comma-separated extra wiki hosts (fandom.com and bulbapedia.bulbagarden.net are always allowed); set to * to opt into any public https MediaWiki host.
WIKI_HTTP_TIMEOUT^glossary^int^20^gen^next_show^-^Wiki request timeout (s)^Limit for one wiki request.
WORDLIST_PATH^glossary^string^"/usr/share/dict/american-english"^gen,merge^next_show^-^Word list file^Dictionary used to spot ordinary words.
LEN_RATIO_MAX^repair^float^1.5^merge^next_merge_pass^-^Longest repair ratio^Longest allowed repaired line relative to the original.
LEN_RATIO_MIN^repair^float^0.6^merge^next_merge_pass^-^Shortest repair ratio^Shortest allowed repaired line relative to the original.
LOGPROB_MIN^repair^float^-0.4^merge^next_merge_pass^-^Confidence floor^Average log probability below which a line is repaired.
MAX_REF_BORROW^repair^int^3^merge^next_merge_pass^-^Reference borrow limit^Most words a repair may borrow from the reference.
NSP_MAX^repair^float^0.5^merge^next_merge_pass^-^No-speech ceiling^Highest no-speech probability still repaired.
REPAIR_ACCEPT_PUNCT_CASE_ONLY^repair^bool^false^merge^next_merge_pass^-^Accept punctuation-only repairs^Accept repairs that only change punctuation or case.
REPAIR_GUARD_TERMINAL_PUNCT^repair^bool^false^merge^next_merge_pass^-^Guard terminal punctuation^Reject repairs that change the final punctuation.
REPAIR_MAX_CONSECUTIVE_UNREACHABLE^repair^int^5^merge^next_merge_pass^-^Unreachable streak limit^Consecutive unreachable calls before repair stops.
REPAIR_MAX_TOKENS^repair^int^1024^merge^next_merge_pass^-^Repair token budget^Largest reply repair asks for.
REPAIR_OPENAI_RETRIES^repair^int^2^merge^next_merge_pass^-^Hosted retries^Retries per request on a hosted backend.
REPAIR_PHONETIC_MIN^repair^float^0.75^merge^next_merge_pass^-^Phonetic floor^Phonetic similarity needed for a name fix.
REPAIR_REQUEST_DEADLINE^repair^int^300^merge^next_merge_pass^-^Request deadline (s)^Wall-clock limit for one repair request.
REPAIR_RETRY_SLEEP_BUDGET^repair^int^600^merge^next_merge_pass^-^Retry sleep budget (s)^Total back-off time per episode.
REPAIR_TRANSPORT_RETRIES^repair^int^2^merge^next_merge_pass^-^Transport retries^Retries after a network failure.
REPAIR_UNREACHABLE_REFUSE_PCT^repair^int^10^merge^next_merge_pass^-^Unreachable refusal percent^Share of unreachable calls that makes repair refuse the episode.
RESTORE_MAX_TOKENS^repair^int^2048^merge^next_merge_pass^-^Restore token budget^Largest reply punctuation restoration asks for.
RESTORE_MIN_RUN^repair^int^2^merge^next_merge_pass^-^Restore minimum run^Shortest unpunctuated run that is restored.
LLM_TIMEOUT_CONNECT^connections^float^10^gen,merge^next_show^-^LLM connect timeout (s)^Connect timeout for the shared LLM client.
LLM_TIMEOUT_READ^connections^float^120^gen,merge^next_show^-^LLM read timeout (s)^Read timeout for the shared LLM client.
REPAIR_BACKEND^connections^enum^"llamacpp"^merge^next_merge_pass^connections^Repair backend^Derived from the repair Connection.
REPAIR_LLAMACPP_URL^connections^url^"http://127.0.0.1:8090/v1/chat/completions"^merge^next_merge_pass^connections^Repair llama.cpp URL^Derived from the repair Connection.
REPAIR_OPENAI_URL^connections^url^""^merge^next_merge_pass^connections^Repair hosted URL^Derived from the repair Connection.
REPAIR_OPENAI_KEY_ENV^connections^string^""^merge^next_merge_pass^connections^Repair key variable^Name of the variable holding the repair key.
REPAIR_MODEL^connections^string^"qwen3-4b-instruct"^gen,merge^next_merge_pass^connections^Repair model^Derived from the repair Connection.
REPAIR_MODEL_SECONDARY^connections^string^""^merge^next_merge_pass^connections^Repair second model^Second model for repair retries.
REPAIR_EXTRA_BODY^connections^string^""^merge^next_merge_pass^connections^Repair extra body^JSON merged into hosted repair requests.
REPAIR_TIMEOUT_CONNECT^connections^float^10^merge^next_merge_pass^connections^Repair connect timeout (s)^Derived from the repair Connection.
REPAIR_TIMEOUT_READ^connections^float^120^merge^next_merge_pass^connections^Repair read timeout (s)^Derived from the repair Connection.
OLLAMA_URL^connections^url^"http://127.0.0.1:11434/api/generate"^gen,merge^next_merge_pass^connections^Ollama URL^Derived from an Ollama Connection.
RESTORE_BACKEND^connections^string^""^merge^next_merge_pass^connections^Restore backend^Derived from the restore Connection.
RESTORE_MODEL^connections^string^""^merge^next_merge_pass^connections^Restore model^Derived from the restore Connection.
RESTORE_LLAMACPP_URL^connections^url^""^merge^next_merge_pass^connections^Restore llama.cpp URL^Derived from the restore Connection.
VERIFY_BACKEND^connections^enum^""^gen,merge^next_show^connections^Verify backend^Derived from the verify Connection.
VERIFY_MODEL^connections^string^"qwen3:8b"^gen,merge^next_show^connections^Verify model^Derived from the verify Connection.
VERIFY_LLAMACPP_URL^connections^url^""^gen,merge^next_show^connections^Verify llama.cpp URL^Derived from the verify Connection.
VERIFY_OPENAI_URL^connections^url^""^gen,merge^next_show^connections^Verify hosted URL^Derived from the verify Connection.
VERIFY_OPENAI_KEY_ENV^connections^string^""^gen,merge^next_show^connections^Verify key variable^Name of the variable holding the verify key.
VERIFY_OPENAI_EXTRA_BODY^connections^string^""^gen,merge^next_show^connections^Verify extra body^JSON merged into hosted verify requests.
VERIFY_DECISION_PROVIDER^connections^string^""^gen,merge^next_show^connections^Decision provider^Derived from the decision Connection (local, or empty to derive from the model id).
VERIFY_DECISION_MODEL^connections^string^""^gen,merge^next_show^connections^Decision model^Derived from the decision Connection.
VERIFY_DECISION_URL^connections^url^""^gen,merge^next_show^connections^Decision URL^Derived from the decision Connection.
VERIFY_DECISION_KEY_ENV^connections^string^""^gen,merge^next_show^connections^Decision key variable^Name of the variable holding the decision key.
ACQUIRE_BACKEND^connections^enum^""^gen,merge^next_show^connections^Acquire backend^Derived from the acquire Connection.
OPENROUTER_JEV_API_KEY^connections^secret^^gen,merge^next_show^bootstrap^OpenRouter key^Key variable read by name from the container environment.
COMMANDCODE_API_KEY^connections^secret^^gen,merge^next_show^bootstrap^CommandCode key^Key variable read by name from the container environment.
CELERIS_API_KEY^connections^secret^^gen,merge^next_show^bootstrap^Celeris key^Key variable read by name from the container environment.
LOCAL_DECISION_API_KEY^connections^secret^^gen,merge^next_show^bootstrap^Local decision key^Key variable read by name from the container environment.
LONGCATAI_API_KEY^connections^secret^^gen,merge^next_show^bootstrap^LongCat key^Key variable read by name from the container environment.
IDLE_CHECK_INTERVAL^schedule^int^60^gen^next_sweep^-^Idle check interval (s)^How often the idle wait looks for requests.
REQUEST_POLL_INTERVAL^schedule^int^60^gen^next_sweep^-^Request poll interval (s)^How often the idle wait looks for run requests.
RESCAN_INTERVAL^schedule^int^21600^gen,server^next_sweep^-^Rescan interval (s)^Idle time after a full sweep before the next one.
SCHEDULE_CHECK_INTERVAL^schedule^int^60^gen^next_sweep^-^Window check interval (s)^How often a closed window is re-checked.
PLEX_PATH^connect^string^""^gen,merge^next_show^-^Plex path prefix^Path prefix Plex sees for the library.
WATCH_QUEUE_TIMEOUT^connect^int^30^gen^next_sweep^-^Watch queue timeout (s)^Limit for one watch-history request.
TIMING_COMPARE_MIN_CUES^output^int^^container^restart^-^Timing compare minimum cues^Tool only: fewest cues a timing comparison needs.
TIMING_COMPARE_MIN_PLAIN_SHARE^output^float^^container^restart^-^Timing compare plain share^Tool only: smallest plain-dialogue share a timing comparison needs.
"""


def _load_tail():
    for line in _TAIL.strip().splitlines():
        key, category, type_, default, scope, applies, managed, label, help_ = line.split("^", 8)
        managed_by = None if managed == "-" else managed
        _add(
            key,
            category,
            label,
            help_,
            type_,
            json.loads(default) if default else None,
            scope.split(","),
            applies,
            advanced=managed_by != "bootstrap",
            managed_by=managed_by,
        )


_load_tail()

# --- opt-in remote ffmpeg over SSH (FFMPEG_SSH) ----------------------------------------------------------------------------
_add(
    "FFMPEG_SSH",
    "transcription",
    "Remote ffmpeg over SSH",
    "Off by default. When on, ffmpeg runs on the media host over SSH for paths mapped by FFMPEG_SSH_MAP, FFMPEG_SSH_HOST or an sshfs mount.",
    "bool",
    False,
    "gen",
    "next_show",
    advanced=True,
)
_add(
    "FFMPEG_SSH_MAP",
    "transcription",
    "SSH path mappings",
    "Comma-separated local_prefix=host:remote_path mappings for remote ffmpeg; the longest matching prefix wins.",
    "string",
    "",
    "gen",
    "next_show",
    advanced=True,
)
_add(
    "FFMPEG_SSH_HOST",
    "transcription",
    "SSH host",
    "Host for remote ffmpeg when the path is under FFMPEG_SSH_LOCAL_PREFIX; host-key checking stays in your ssh config.",
    "string",
    "",
    "gen",
    "next_show",
    advanced=True,
    pattern=r"|(?!-)[^\s\x00-\x1f\x7f\x80-\x9f]+",
    pattern_help="must be a host such as user@nas without leading '-' or whitespace",
)
_add(
    "FFMPEG_SSH_LOCAL_PREFIX",
    "transcription",
    "SSH local prefix",
    "Local path prefix mapped to FFMPEG_SSH_REMOTE_PREFIX on FFMPEG_SSH_HOST.",
    "string",
    "/",
    "gen",
    "next_show",
    advanced=True,
)
_add(
    "FFMPEG_SSH_REMOTE_PREFIX",
    "transcription",
    "SSH remote prefix",
    "Remote path prefix corresponding to FFMPEG_SSH_LOCAL_PREFIX on FFMPEG_SSH_HOST.",
    "string",
    "/",
    "gen",
    "next_show",
    advanced=True,
)
_add(
    "FFMPEG_SSH_CONNECT_TIMEOUT",
    "transcription",
    "SSH connect timeout (s)",
    "ConnectTimeout passed to ssh for remote ffmpeg.",
    "int",
    15,
    "gen",
    "next_show",
    advanced=True,
    min=1,
    max=300,
)

# --- experimental audio.cpp ASR backend (ASR_BACKEND=audiocpp) --------------------------------------------------------------
_wave(
    "ASR_BACKEND",
    "transcription",
    "ASR backend",
    "Speech-to-text backend: empty (the default) uses faster-whisper; audiocpp, audio.cpp or cohere uses the experimental audio.cpp backend (not the tested default); gemini uses Google's hosted Gemini speech model (gemini-transcribe-1): the episode audio is sent to Google and costs about $0.07 per 22-minute episode at paid-tier list price (the monthly hosted ASR limit applies); a registered hosted provider name selects that provider.",
    "string",
    "",
    "gen",
    "next_show",
    pattern=r"(?:[a-z0-9][a-z0-9._-]{0,63})?",
    pattern_help="must be empty (faster-whisper), audiocpp, audio.cpp, cohere, gemini, or a registered hosted ASR provider name",
)
_wave(
    "ASR_PROVIDER_TEST_CLIP",
    "transcription",
    "Hosted ASR test clip path",
    "Path to a short speech clip used to check that a hosted ASR provider returns word timestamps before any episode audio is sent or billed; required when ASR_BACKEND selects a hosted provider.",
    "string",
    "",
    "gen",
    "next_show",
)
_wave(
    "ASR_API_KEY_ENV",
    "transcription",
    "Hosted ASR API key variable",
    "Name of the environment variable holding the selected hosted ASR provider's API key; leave empty when the provider needs none (Gemini reads GEMINI_API_KEY when this is empty). The key value is read from that variable at request time and is never logged or written to subtitle, stamp or cache files.",
    "string",
    "",
    "gen",
    "next_show",
    pattern=r"(?:[A-Za-z_][A-Za-z0-9_]*)?",
    pattern_help="must be an environment variable name",
)
_add(
    "AUDIOCPP_MODEL",
    "transcription",
    "audio.cpp model path",
    "Path to the GGUF model file for ASR_BACKEND=audiocpp; unset uses the default model file in MODEL_DIR.",
    "string",
    "",
    "gen",
    "next_show",
    advanced=True,
)
_add(
    "AUDIOCPP_CLI_BIN",
    "transcription",
    "audio.cpp CLI binary",
    "Name or path of the audiocpp_cli binary used when ASR_BACKEND=audiocpp.",
    "string",
    "audiocpp_cli",
    "gen",
    "next_show",
    advanced=True,
)
_add(
    "AUDIOCPP_FAMILY",
    "transcription",
    "audio.cpp model family",
    "Model family passed to audiocpp_cli --family (default cohere_asr2).",
    "string",
    "cohere_asr2",
    "gen",
    "next_show",
    advanced=True,
)
_add(
    "AUDIOCPP_BACKEND",
    "transcription",
    "audio.cpp compute backend",
    "Compute backend passed to audiocpp_cli --backend; empty uses cpu when ASR_DEVICE is cpu, else cuda.",
    "string",
    "",
    "gen",
    "next_show",
    advanced=True,
)
_add(
    "AUDIOCPP_SAMPLE_RATE",
    "transcription",
    "audio.cpp sample rate",
    "Sample rate used to convert audiocpp_cli word sample offsets to seconds.",
    "int",
    16000,
    "gen",
    "next_show",
    advanced=True,
    min=1,
    max=384000,
)
_add(
    "AUDIOCPP_EXTRA_ARGS",
    "transcription",
    "audio.cpp extra arguments",
    "Optional extra audiocpp_cli flags, split like a shell command line (no shell is run).",
    "string",
    "",
    "gen",
    "next_show",
    advanced=True,
)
_add(
    "AUDIOCPP_CLI_TIMEOUT",
    "transcription",
    "audio.cpp CLI timeout (s)",
    "Wall-clock limit for one audiocpp_cli invocation.",
    "int",
    7200,
    "gen",
    "next_show",
    advanced=True,
    min=1,
    max=86400,
)
_add(
    "AUDIOCPP_CHUNK_BATCH",
    "transcription",
    "audio.cpp chunk batch",
    "Audio chunks per audiocpp_cli batch call for long files; 1 disables chunked calls.",
    "int",
    8,
    "gen",
    "next_show",
    advanced=True,
    min=1,
    max=64,
)
_add(
    "AUDIOCPP_BATCH_SIZE",
    "transcription",
    "audio.cpp episode batch size",
    "Episodes transcribe stage batches per audiocpp_cli call; 1 disables batching.",
    "int",
    4,
    "gen",
    "next_show",
    advanced=True,
    min=1,
    max=64,
)

# Enumerations and formats for the connection-managed keys, and the three that an old runtime.env could carry: those stay storable
# (the one-time migration writes them) and resettable, but are changed through Connections, never edited as plain values.
for _key, _values in (
    ("PUBLISH_GATE", ["off", "report", "enforce"]),
    ("REPAIR_BACKEND", ["llamacpp", "ollama", "openai"]),
    ("VERIFY_BACKEND", ["llamacpp", "ollama", "openai", "decision"]),
    ("ACQUIRE_BACKEND", ["llamacpp", "ollama", "openai", "decision"]),
):
    REGISTRY[_key]["enum"] = _values
for _key in ("REPAIR_MODEL", "VERIFY_DECISION_MODEL"):
    REGISTRY[_key]["pattern"] = MODEL_RE.pattern
    REGISTRY[_key]["pattern_help"] = "must look like qwen3-4b-instruct"
for _key in ("REPAIR_MODEL", "VERIFY_BACKEND", "VERIFY_DECISION_MODEL"):
    REGISTRY[_key]["legacy_override"] = True

# --- reading the registry -------------------------------------------------------------------------------------------------


def public(entry):
    """The schema form of an entry: everything the UI needs, nothing internal."""
    return {k: v for k, v in entry.items() if k != "first_wave"}


def schema():
    return {"categories": [dict(c) for c in CATEGORIES], "settings": [public(e) for e in REGISTRY.values()]}


def keys_for_scope(scope):
    """The registry keys a process of this scope reads. A merge pass also receives the gen keys, as it always has."""
    wanted = {"gen"} if scope == "gen" else {"gen", "merge"} if scope == "merge" else {scope}
    return [key for key, entry in REGISTRY.items() if wanted & set(entry["scope"])]


# --- values ---------------------------------------------------------------------------------------------------------------


def url_port(parts_or_url):
    """(port, why): the URL's explicit port (None when absent), or (None, "unparseable port") when malformed or out of
    range. Turns urllib.parse's ValueError into a refusal every caller can return or raise."""
    parts = urllib.parse.urlsplit(parts_or_url) if isinstance(parts_or_url, str) else parts_or_url
    try:
        return parts.port, ""
    except ValueError:
        return None, "unparseable port"


def url_problem(url):
    """Why ``url`` may not be stored, or "" when it may: http(s), no spaces or shell characters, no user name or password."""
    if not URL_RE.fullmatch(url):
        return "must be an http(s) URL without spaces, quotes or shell characters"
    parts = urllib.parse.urlsplit(url)
    if parts.username is not None or parts.password is not None or "@" in parts.netloc:
        return "must not contain a user name or password"
    if parts.query or parts.fragment:
        return "must not contain a query or fragment; tokens belong in a secret field"
    if not parts.hostname:
        return "needs a host"
    return ""


def _in_range(entry, value):
    low, high = entry.get("min"), entry.get("max")
    if low is not None and high is not None and not low <= value <= high:
        raise Invalid(f"must be between {low} and {high}")
    if low is not None and value < low:
        raise Invalid(f"must be at least {low}")
    if high is not None and value > high:
        raise Invalid(f"must be at most {high}")
    return value


def validate(key, value):
    """The canonical typed value for a plain setting, or Invalid. Secrets are never validated here (they are write-only)."""
    entry = REGISTRY.get(key)
    if entry is None:
        raise Invalid("unknown setting")
    kind = entry["type"]
    if kind == "secret":
        raise Invalid("a secret is set through its secret field")
    if kind == "bool":
        if type(value) is not bool:
            raise Invalid("must be true or false")
        return value
    if kind == "int":
        if type(value) is not int:
            raise Invalid("must be a whole number")
        return _in_range(entry, value)
    if kind == "float":
        if type(value) not in (int, float) or not math.isfinite(value):
            raise Invalid("must be a number")
        return _in_range(entry, float(value))
    if kind == "enum":
        if value not in entry["enum"]:
            raise Invalid("must be one of " + ", ".join(entry["enum"]))
        return value
    if not isinstance(value, str):
        raise Invalid("must be text")
    text = value.strip()
    if len(text) > 512 or any(ch in text for ch in "\n\r\x00"):
        raise Invalid("must be one line of at most 512 characters")
    if kind == "url" and text:
        why = url_problem(text)
        if why:
            raise Invalid(why)
    if kind == "path_list" and text and not all(part.startswith("/") for part in text.split(":")):
        raise Invalid("must be absolute paths separated by colons")
    pattern = entry.get("pattern")
    if pattern and not re.fullmatch(pattern, text):
        raise Invalid(entry.get("pattern_help") or "has the wrong format")
    return text


def to_env(value):
    """The environment string for a canonical value: booleans are 1/0, which every consumer's own rule reads correctly."""
    if isinstance(value, bool):
        return "1" if value else "0"
    if value is None:
        return ""
    return str(value)


def from_env(key, raw):
    """(value, ok) for a container-environment string. Empty means unset: (None, True). An unparseable string comes back raw
    with ok False, so the page can show what the container really holds."""
    entry = REGISTRY[key]
    text = (raw or "").strip()
    if not text:
        return None, True
    kind = entry["type"]
    try:
        if kind == "bool":
            if text.lower() in BOOL_TRUE:
                return True, True
            if text.lower() in BOOL_FALSE:
                return False, True
            return raw, False
        if kind == "int":
            return int(text), True
        if kind == "float":
            number = float(text)
            return (number, True) if math.isfinite(number) else (raw, False)
        if kind == "enum":
            return (text, True) if text in entry["enum"] else (raw, False)
    except ValueError:
        return raw, False
    return text, True
