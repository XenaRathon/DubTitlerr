#!/bin/sh
# ONE merge+mux pass over the whole Anime Library (runs in the container, as root).
# For every episode with a dubtitle sidecar that isn't muxed yet:
#   1. assemble: repair low-confidence lines + merge signs/songs into a .ass (mkv);
#      mp4 episodes have no embedded signs so they stay a dialogue-only .srt,
#   2. deliver (OUTPUT_MODE, default sidecar):
#      sidecar: the .ass / .srt stays beside the video as <stem><OUTPUT_SUFFIX>.<ass|srt>; the video is never
#               rewritten; a .dubtitles.done stamp ("mode": "sidecar") is written.
#      mux:     embed the .ass (mkv) / .srt (mp4) into the video as a default "Dubtitles"
#               track WITH the embedded fonts (mp4 is remuxed to mkv) -> signs render correctly,
#               a backup of the original is kept, a .dubtitles.done stamp is written, sidecars removed.
# Idempotent: a delivered episode has the stamp, so it's skipped next pass.
# Per-episode availability; refreshes Plex when this pass delivered anything new.
# Env: MERGE_ROOTS, OUTPUT_MODE, OUTPUT_SUFFIX, OLLAMA_URL, REPAIR_MODEL, GLOSSARY_DIR, PLEX_URL, PLEX_TOKEN,
#      PLEX_SECTION, MIN_FREE_GB, KEEP_LANGS.
ROOT="${MERGE_ROOTS:-/media/Anime Library}"
# This script's own path. bash also runs `sh merge_pass.sh` from PATH and leaves $0 bare; the file is 0644, so `command -v` misses it.
_self="$0"
if [ ! -r "$_self" ]; then
	_ifs=$IFS
	IFS=:
	for _dir in $PATH; do
		if [ -r "${_dir:-.}/$0" ]; then
			_self="${_dir:-.}/$0"
			break
		fi
	done
	IFS=$_ifs
fi
# Default: the directory this script lives in (/app in the published image), so a manual
# `sh /app/merge_pass.sh` finds its stages without APP_DIR. container_run.sh still exports it.
APP="${APP_DIR:-$(cd "$(dirname "$_self")" && pwd)}"
export PYTHONPATH="$APP${PYTHONPATH:+:$PYTHONPATH}" # so inline `python3 -c "import common"` snippets resolve
# MERGE_ROOTS is a colon-separated list (docs/wiki/Reference.md): run the pass once per root, each in
# its own subprocess with MERGE_ROOTS set to that root and cwd changed inside the pass, so stages,
# scope paths and MUX_ROOTS all see the root being walked instead of the whole colon list.
case "$ROOT" in
*:*)
	_rest="$ROOT"
	_rc=0
	_ran=0
	_stopped=0
	while [ -n "$_rest" ]; do
		if [ -n "${STOP_FLAG:-}" ] && [ -e "$STOP_FLAG" ]; then
			_stopped=1
			echo "MERGE PASS STOPPED (soft stop): not starting the next merge root"
			break
		fi
		_root="${_rest%%:*}"
		case "$_rest" in
		*:*) _rest="${_rest#*:}" ;;
		*) _rest="" ;;
		esac
		[ -n "$_root" ] || continue
		_ran=1
		MERGE_ROOTS="$_root" sh "$_self" "$@" || _rc=$?
	done
	if [ "$_ran" -eq 0 ] && [ "$_stopped" -eq 0 ]; then
		echo "merge_pass: MERGE_ROOTS='$ROOT' names no root to walk"
		exit 1
	fi
	exit "$_rc"
	;;
esac
# The merge loop's run status (the Runs page's "Now running"): {episode, stage, started_at, updated_at}, or idle between passes, in
# the directory of HEARTBEAT_PATH. Written whole by common.py, only by this loop, failure-swallowed so it can never stop a pass.
# run_status STAGE [STEM]
run_status() {
	python3 -c "import common,sys; common.run_status_main(sys.argv[1:])" merge "$1" "" "${2:+$(basename "$2")}" "" </dev/null || true
}

# Nothing is running yet: clear a row left by a restart or a soft stop, before any work (a pass that stops on a configuration error
# below leaves the loop idle too, which is what it is).
run_status idle
# Stored settings (settings.json / secrets.json, written by the web UI): applied at the start of EVERY pass, so a change takes
# effect at the next pass boundary and never mid-episode. NOT `source`d: review_settings_write.py parses and re-validates the
# files and prints only registered, shell-quoted `export` lines. The guard is the exporter, not a settings file: once the old
# runtime.env is migrated away there is no file to test for. If the exporter is missing or fails, the pass runs on the container
# environment. (The exporter's stderr is kept: it names anything it ignored, which would otherwise be invisible.)
if [ -f "$APP/review_settings_write.py" ]; then
	eval "$(python3 "$APP/review_settings_write.py" export --scope merge)" || true
fi
# Report what THIS pass runs with, to its own file: the generate loop writes effective.env from an environment that never
# applies the repair profile, so sharing one file would make the Settings page's "pending" flip as the two take turns.
# Written on every pass (also after a reset), but only where a config directory exists.
if [ -d "${CONFIG_DIR:-/config}" ] && [ -f "$APP/review_requests.py" ]; then
	python3 "$APP/review_requests.py" write-effective-env "${CONFIG_DIR:-/config}/merge-effective.env" || true
fi
# repair_enabled: false only for the registry's explicit off spellings (0, false, no, off, dry-run; any case, surrounding
# whitespace ignored), like LIBRARY_SWEEP and ACQUIRE_APPLY; unset, empty or anything else keeps the merge pass on.
repair_enabled() {
	case "$(printf '%s' "${REPAIR:-}" | tr '[:upper:]' '[:lower:]' | sed 's/^[[:space:]]*//;s/[[:space:]]*$//')" in
	0 | false | no | off | dry-run) return 1 ;;
	*) return 0 ;;
	esac
}
_repair_off=0
if ! repair_enabled; then _repair_off=1; fi
# A wrong APP_DIR is a configuration error, not a stage failure: without this check the first episode records a
# repair "crashed" stage (python3 cannot open repair.py) that keeps every later pass INCOMPLETE until cleared by hand.
for _stage in repair.py dub_signs_merge.py mux.py; do
	[ -f "$APP/$_stage" ] || {
		echo "FATAL: $APP/$_stage not found — set APP_DIR to the directory that holds the pipeline scripts"
		exit 1
	}
done
# OUTPUT_MODE: where the finished subtitle goes. Checked here, after the stored settings are applied and before any stage
# runs. An unknown value stops the pass; it never falls back, because the fallback would be mux, the mode that rewrites videos.
case "${OUTPUT_MODE:-sidecar}" in
sidecar | mux) ;;
*)
	echo "FATAL: configuration error — OUTPUT_MODE='${OUTPUT_MODE}' is not sidecar or mux. Nothing assembled, nothing delivered."
	exit 1
	;;
esac
if [ -n "${OUTPUT_MODE:-}" ]; then
	echo "merge_pass: OUTPUT_MODE=$OUTPUT_MODE"
else
	echo "merge_pass: OUTPUT_MODE unset, using the default: sidecar"
fi
# PUBLISH_GATE: off skips the publish gate, report (the default) logs its findings and
# delivers anyway, enforce refuses a failing episode. An unknown value stops the pass;
# silently delivering past a misconfigured gate is the worse error.
case "${PUBLISH_GATE:-report}" in
report | enforce | off) ;;
*)
	echo "FATAL: configuration error — PUBLISH_GATE='${PUBLISH_GATE}' is not off, report or enforce. Nothing assembled, nothing delivered."
	exit 1
	;;
esac
if [ -n "${PUBLISH_GATE:-}" ]; then
	echo "merge_pass: PUBLISH_GATE=$PUBLISH_GATE"
else
	echo "merge_pass: PUBLISH_GATE unset, using the default: report"
fi
# OUTPUT_SUFFIX names the sidecar file. Unset means the default (kept in one place, common.DEFAULT_OUTPUT_SUFFIX, and used by
# the Python stages); a value that is set must be empty or start with a dot, then up to 63 of [.A-Za-z0-9_-], or the pass stops before any stage.
if [ -n "${OUTPUT_SUFFIX+set}" ]; then
	case "$OUTPUT_SUFFIX" in
	*[!.A-Za-z0-9_-]*)
		echo "FATAL: configuration error — OUTPUT_SUFFIX='${OUTPUT_SUFFIX}' may only contain letters, digits, dots, dashes and underscores. Nothing assembled, nothing delivered."
		exit 1
		;;
	esac
	case "$OUTPUT_SUFFIX" in
	"" | .*) ;;
	*)
		echo "FATAL: configuration error — OUTPUT_SUFFIX='${OUTPUT_SUFFIX}' must be empty or start with a dot (for example .eng.dubtitles). Nothing assembled, nothing delivered."
		exit 1
		;;
	esac
	if [ "${#OUTPUT_SUFFIX}" -gt 64 ]; then
		echo "FATAL: configuration error — OUTPUT_SUFFIX is longer than 64 characters. Nothing assembled, nothing delivered."
		exit 1
	fi
	echo "merge_pass: OUTPUT_SUFFIX=$OUTPUT_SUFFIX"
else
	echo "merge_pass: OUTPUT_SUFFIX unset, using the default"
fi
command -v ffmpeg >/dev/null 2>&1 || {
	echo "FATAL: ffmpeg not found — image is misbuilt"
	exit 1
}
command -v mkvmerge >/dev/null 2>&1 || {
	echo "FATAL: mkvmerge not found — image is misbuilt"
	exit 1
}
python3 -c "import pysubs2" >/dev/null 2>&1 || {
	echo "FATAL: pysubs2 not found — image is misbuilt"
	exit 1
}
cd "$ROOT" || {
	echo "merge_pass: missing $ROOT"
	exit 1
}
# OUTPUT_ROOT mirrors the media tree onto another disk; built sidecars and stage records are written there through
# common.out_path. A file found under _out_root maps back to its media path before video/stamp lookups, and the media
# tree is still scanned for delivered sidecars and files left beside the video before OUTPUT_ROOT was set.
_media_pwd=$(pwd)
_out_root=$(python3 -c "import common,sys; print(common.out_path(sys.argv[1]))" "$_media_pwd" </dev/null 2>/dev/null || printf '%s' "$_media_pwd")
out_path_for() {
	_p="$1"
	if [ "$_out_root" = "$_media_pwd" ]; then
		printf '%s\n' "$_p"
		return
	fi
	case "$_p" in
	.) printf '%s\n' "$_out_root" ;;
	./*) printf '%s/%s\n' "$_out_root" "${_p#./}" ;;
	/*) case "$_p" in "$_media_pwd"/*) printf '%s/%s\n' "$_out_root" "${_p#"$_media_pwd"/}" ;; *) printf '%s\n' "$_p" ;; esac ;;
	*) printf '%s/%s\n' "$_out_root" "$_p" ;;
	esac
}
media_rel_of() {
	_p="$1"
	if [ "$_out_root" != "$_media_pwd" ]; then
		case "$_p" in
		"$_out_root"/*) _p="./${_p#"$_out_root"/}" ;;
		"$_out_root") _p="." ;;
		esac
	fi
	printf '%s\n' "$_p"
}
# Python readers/writers map paths with common.out_path, which matches the configured absolute MEDIA_ROOT. The shell
# loop works in ./relative paths (cwd is the library root), so convert before handing a stem to Python.
media_abs() {
	if [ "$_out_root" = "$_media_pwd" ]; then
		printf '%s\n' "$1"
		return
	fi
	case "$1" in
	.) printf '%s\n' "$_media_pwd" ;;
	./*) printf '%s/%s\n' "$_media_pwd" "${1#./}" ;;
	*) printf '%s\n' "$1" ;;
	esac
}
# Validate every publish-gate threshold once at pass start: a typo like PUBLISH_GATE_MAX_DUR=7,5 stops the pass
# before any stage, the same as a bad PUBLISH_GATE. Minimal stub APP_DIRs without the module skip this check.
_gate_cfg_err=$(python3 -c "import publish_gate,sys; sys.exit(publish_gate.validate_config_cli())" 2>&1)
_gate_cfg_rc=$?
if [ "$_gate_cfg_rc" -ne 0 ]; then
	case "$_gate_cfg_err" in
	*"ModuleNotFoundError"* | *"No module named"*) ;;
	*)
		echo "FATAL: configuration error — ${_gate_cfg_err}. Nothing assembled, nothing delivered."
		exit 1
		;;
	esac
fi

# EXTRA_DIRS single source of truth (B7/B9): data/extras.txt via shell/lib.sh, with an
# inline fallback (the pre-consolidation regex) if the lib or data file isn't present
# (e.g. an APP_DIR checkout that doesn't ship these files).
#
# The file test is load-bearing, NOT belt-and-braces: `.` is a POSIX special builtin, so
# sourcing a missing file is a fatal error that terminates a non-interactive shell BEFORE
# the `|| true` is ever considered. Written as `. file || true`, this whole script exited
# silently -- no output, status 2, nothing assembled -- whenever APP_DIR was not /app,
# which is exactly the fallback case the comment above claims to support.
# shellcheck source=/dev/null # the path is $APP/shell/lib.sh: resolved at run time, nothing shellcheck can follow
[ -f "$APP/shell/lib.sh" ] && . "$APP/shell/lib.sh"
# Soft stop: stop_requested comes from lib.sh; without it nothing ever stops.
command -v stop_requested >/dev/null 2>&1 || stop_requested() { return 1; }
command -v library_sweep_enabled >/dev/null 2>&1 || library_sweep_enabled() { return 0; }

# SCAN_DIRS ("$@" below): where the pass looks. The whole library by default. With LIBRARY_SWEEP off, only the show folders that
# have a run request (pending, running, or done within the 7-day prune window), so nothing spends repair tokens unqueued;
# a request that names an exact episode stem (episode_path, set by Apply) is scanned as that one stem instead of its whole
# show folder, so sibling episodes are never touched. A show name from a request file is a plain folder name
# (review_requests.py refuses path parts), and a folder that does not exist is dropped. No qualifying show: the pass does nothing.
set -- .
_exact_targets=""
_guard_targets=""
# Read the request scope on every pass, not only with LIBRARY_SWEEP off: an Apply-queued
# episode must be re-checked against the video-vs-srt age guard even during a default sweep.
_req_scope=$(python3 "$APP/review_requests.py" scope "${REQUESTS_DIR:-${CONFIG_DIR:-/config}/requests}" 7 </dev/null 2>/dev/null) || _req_scope=""
# A whole-show request supersedes its exact targets for scope, but an Apply-queued episode
# still needs the age guard when the show walk finds it; targets lists every exact target.
_guard_targets=$(python3 "$APP/review_requests.py" targets "${REQUESTS_DIR:-${CONFIG_DIR:-/config}/requests}" 7 </dev/null 2>/dev/null | sed 's#^#./#') || _guard_targets=""
if ! library_sweep_enabled; then
	set --
fi
while IFS='	' read -r _kind _value; do
	[ -n "$_kind" ] || continue
	case "$_kind" in
	show)
		[ -n "$_value" ] && [ -d "./$_value" ] || continue
		# The sweep of "." covers every requested show but one it would not enter (#521): that one is named here too.
		if library_sweep_enabled; then
			python3 -c "import common,sys; sys.exit(0 if common.skipped_dir(sys.argv[1]) else 1)" "$_value" </dev/null >/dev/null 2>&1 || continue
		fi
		set -- "$@" "./$_value"
		;;
	episode)
		[ -n "$_value" ] || continue
		_show="${_value%%/*}"
		[ -n "$_show" ] && [ -d "./$_show" ] || continue
		_exact_targets="${_exact_targets}./${_value}
"
		;;
	esac
done <<EOF
$_req_scope
EOF
if ! library_sweep_enabled && [ "$#" -eq 0 ] && [ -z "$_exact_targets" ]; then
	echo "merge_pass: LIBRARY_SWEEP is off and no show has a run request — nothing to merge"
	run_status idle
	exit 0
fi

# Scope file lists for the pass: whole show roots in "$@" (or "." for a sweep) plus exact
# episode stems from requests that named one. An exact stem is never turned into a folder
# walk, so a sibling episode's loose sidecar is not touched by a queued Apply rebuild.
# The names ending in $2 or $3 under the folders after them, printed by $1. Recycle, system and untagged hidden folders
# are not entered (#521; common.skipped_dir is the Python side, and PATTERN drops extras). -mindepth 1 leaves a folder the
# pass was given alone, so a show named by a request is scanned whatever its name.
find_library() {
	_print=$1
	_one=$2
	_two=$3
	shift 3
	find "$@" -mindepth 1 \
		-type d \( -iname '#recycle' -o -iname '@eaDir' -o -iname '[$]RECYCLE.BIN' -o -iname 'lost+found' -o \
		\( -name '.*' ! -regex '.*/[^/]*{tvdb-[0-9]+}[^/]*' \) \) -prune -o \
		-type f \( -name "*$_one" -o -name "*$_two" \) "$_print"
}

list_sidecars() {
	{
		if [ "$#" -gt 0 ]; then
			find_library -print .eng.dubtitles.srt .eng.dubtitles.ass "$@"
			if [ "$_out_root" != "$_media_pwd" ]; then
				for _scan in "$@"; do
					_outdir=$(out_path_for "$_scan")
					[ -d "$_outdir" ] && find_library -print .eng.dubtitles.srt .eng.dubtitles.ass "$_outdir"
				done
			fi
		fi
		while IFS= read -r _target; do
			[ -n "$_target" ] || continue
			for _suffix in ".eng.dubtitles.srt" ".eng.dubtitles.ass"; do
				[ -f "$_target$_suffix" ] && printf '%s\n' "$_target$_suffix"
				_outfile=$(out_path_for "$_target$_suffix")
				if [ "$_outfile" != "$_target$_suffix" ] && [ -f "$_outfile" ]; then
					printf '%s\n' "$_outfile"
				fi
			done
		done <<EOF
$_exact_targets
EOF
	} | while IFS= read -r _p; do
		[ -n "$_p" ] || continue
		media_rel_of "$_p"
	done
}

list_done() {
	if [ "$#" -gt 0 ]; then
		find_library -print .dubtitles.done .dubtitles.done "$@"
	fi
	while IFS= read -r _target; do
		[ -n "$_target" ] || continue
		[ -f "$_target.dubtitles.done" ] && printf '%s\n' "$_target.dubtitles.done"
	done <<EOF
$_exact_targets
EOF
}

list_stages_nul() {
	{
		if [ "$#" -gt 0 ]; then
			find_library -print0 .dubtitles.stages.json .dubtitles.stages.json "$@"
			if [ "$_out_root" != "$_media_pwd" ]; then
				for _scan in "$@"; do
					_outdir=$(out_path_for "$_scan")
					[ -d "$_outdir" ] && find_library -print0 .dubtitles.stages.json .dubtitles.stages.json "$_outdir"
				done
			fi
		fi
		while IFS= read -r _target; do
			[ -n "$_target" ] || continue
			[ -f "$_target.dubtitles.stages.json" ] && printf '%s\0' "$_target.dubtitles.stages.json"
			_outfile=$(out_path_for "$_target.dubtitles.stages.json")
			if [ "$_outfile" != "$_target.dubtitles.stages.json" ] && [ -f "$_outfile" ]; then
				printf '%s\0' "$_outfile"
			fi
		done <<EOF
$_exact_targets
EOF
	} | python3 -c '
import os, sys
try:
    import common
    media_path = common.media_path
except Exception:
    def media_path(p):
        return p
seen = set()
for b in sys.stdin.buffer.read().split(b"\0"):
    if not b:
        continue
    ap = media_path(os.path.abspath(os.fsdecode(b)))
    if ap in seen:
        continue
    seen.add(ap)
    sys.stdout.buffer.write(os.fsencode(ap) + b"\0")
'
}

run_prune() {
	if [ "$#" -gt 0 ]; then
		python3 "$APP/mux.py" --prune-backups "$@" </dev/null
		return $?
	fi
	set --
	_seen=""
	while IFS= read -r _target; do
		[ -n "$_target" ] || continue
		_showdir="${_target#./}"
		_showdir="./${_showdir%%/*}"
		case "$_showdir" in
		"." | "./") continue ;;
		esac
		[ -d "$_showdir" ] || continue
		case "$_seen" in
		*"
$_showdir
"*) ;;
		*)
			_seen="${_seen}
${_showdir}"
			set -- "$@" "$_showdir"
			;;
		esac
	done <<EOF
$_exact_targets
EOF
	# Zero roots must never reach mux.py: it would fall back to MUX_ROOTS and prune the library.
	[ "$#" -gt 0 ] || return 0
	python3 "$APP/mux.py" --prune-backups "$@" </dev/null
}
PATTERN=$(extras_grep_pattern "$APP/data/extras.txt" 2>/dev/null || echo '(Behind The Scenes|Deleted Scenes|Featurettes|Interviews|Scenes|Shorts|Trailers|Other|Extras)')

# Prints the outcome of a stage that failed, nothing if it passed. Fails CLOSED: if the
# check itself cannot run, report "gate-error" so mux is skipped rather than run blind.
stage_failure() {
	python3 -c "import common,sys; s=sys.argv[1]; f=common.failed_stage(s, only=(sys.argv[2],)); print(common.read_stages(s)[f].get('outcome') if f else '')" "$1" "$2" </dev/null 2>/dev/null || echo "gate-error"
}

# True if the stage left ANY record. Fails closed: a check that cannot run counts as "no".
has_record() {
	python3 -c "import common,sys; sys.exit(0 if sys.argv[2] in common.read_stages(sys.argv[1]) else 1)" "$1" "$2" </dev/null >/dev/null 2>&1
}

# What to do with a stem that has a subtitle beside it: "delivered" (its stamp is current for the video and the running
# OUTPUT_MODE: skip it), or "work". Fails CLOSED like stage_failure: "gate-error" when the check itself cannot run.
delivery_state() {
	python3 -c "import common,sys; print(common.delivery_state(sys.argv[1]))" "$1" </dev/null 2>/dev/null || echo "gate-error"
}

# Whether a loose .srt beside the stem still belongs to the current video: review_apply's own
# rule ("video-newer" when the video was replaced after the subtitle was written, "no-video"
# when the video is gone). A queued Apply rebuild runs at the next window, possibly hours
# later, so the age is re-checked here, where the video is rewritten.
# Fails closed: an unreadable check is "unknown" and the caller skips the stem.
waiting_state() {
	python3 -c 'import review_apply,sys; print(review_apply.waiting_state(sys.argv[1], sys.argv[2]))' "$1" "$_media_pwd" </dev/null 2>/dev/null || echo "unknown"
}

# True when this stem was named exactly by a request (an Apply rebuild), rather than found by
# a library-sweep folder walk. The age guard is scoped to those; a sweep's own stems keep
# their existing behaviour.
is_exact_target() {
	[ -n "$_guard_targets" ] || return 1
	case "
$_guard_targets
" in
	*"
$1
"*) return 0 ;;
	esac
	return 1
}

# Backups a mux left (.<video>.dubtitlerr-orig, see mux.py) expire after MUX_BACKUP_DAYS (default 14), or sooner when space
# is short (MUX_BACKUP_MIN_FREE_PCT): pruned at the start of every pass, under this
# pass's roots, one log line each. A failure here must not stop the pass.
# Also the only check of MUX_BACKUP_DAYS and MUX_BACKUP_MIN_FREE_PCT in the pass: a bad value makes mux.py exit 78 (not 2,
# which argparse uses for a usage error), which stops the pass here, before any stage. It logs the effective values once.
run_prune "$@"
_prune_rc=$?
if [ "$_prune_rc" -eq 78 ]; then
	echo "FATAL: configuration error — bad MUX_BACKUP_DAYS or MUX_BACKUP_MIN_FREE_PCT. Nothing assembled, nothing delivered."
	exit 1
elif [ "$_prune_rc" -ne 0 ]; then
	echo "WARNING: backup pruning failed (rc=$_prune_rc); continuing"
fi

_held_file=""
if [ "$_repair_off" -eq 1 ]; then
	_held_file="/tmp/merge_pass-held.$$"
	: >"$_held_file" || _held_file=""
fi

before=$(list_done "$@" | wc -l)
# episodes with a sidecar (srt or ass) -> dedup to the stem
list_sidecars "$@" |
	grep -ivE "/$PATTERN/" |
	sed -E 's/\.eng\.dubtitles\.(srt|ass)$//' | sort -u | while IFS= read -r stem; do
	# window closed (container_run.sh got SIGTERM): start no new stem. This loop is a pipe
	# subshell, so `break`, not `exit`: the census and the COMPLETE/DONE lines below still run.
	if stop_requested; then
		echo "merge_pass: soft stop, not starting $stem"
		break
	fi
	[ -f "$stem.dubtitles.fail" ] && continue # generate crashed on it -> skip
	_abs=$(media_abs "$stem")
	# The .srt beside the video may not belong to it: an Apply rebuild runs at the next window,
	# possibly hours later. Never assemble an old subtitle onto a newer (or vanished) release.
	# Scoped to a request that named the stem exactly; a sweep's own stems keep their behaviour.
	if is_exact_target "$stem"; then
		_wstate=$(waiting_state "$_abs")
		case "$_wstate" in
		video-newer)
			echo "skip: $stem's video is newer than its .srt (newer release)"
			continue
			;;
		no-video)
			echo "skip: $stem has a .srt but no video"
			continue
			;;
		unknown)
			echo "skip: cannot tell whether $stem's subtitle belongs to its video"
			continue
			;;
		esac
	fi
	# Sidecar mode leaves the delivered subtitle beside the video for good (at the default OUTPUT_SUFFIX under the pipeline's own
	# name), so finding one proves nothing about work waiting. The stamp says which it is. A stem that is already delivered
	# is skipped without a word; a check that cannot run skips the stem too: assembling and stamping blind is the worse error.
	state=$(delivery_state "$_abs")
	case "$state" in
	delivered) continue ;;
	awaiting-regeneration)
		# the subtitle beside the video is old output with neither a valid stamp nor a pending marker for this exact video
		# (a version bump, a mode switch, a replaced video, a removed stamp): generate.py replaces it; assembling it now
		# would stamp the old bytes current. Say WHY it is held and what to do.
		reason=$(python3 -c "import common,sys; print(common.delivery_hold_reason(sys.argv[1]) or '')" "$_abs" </dev/null 2>/dev/null)
		if [ -n "$reason" ]; then
			echo "skip: $stem is awaiting regeneration — $reason"
		else
			echo "skip: $stem is awaiting regeneration"
		fi
		continue
		;;
	work) ;;
	*)
		echo "skip: cannot tell whether $stem is delivered ($state)"
		continue
		;;
	esac
	# An enforce refusal is keyed on the subtitle bytes and the gate settings; while it holds, skip assembly
	# (no repair/signs re-run) and mux (no re-gate) until the subtitle, mode or a threshold changes.
	if [ "${PUBLISH_GATE:-report}" = enforce ] && python3 -c "import publish_gate,sys; sys.exit(0 if publish_gate.refusal_holds(sys.argv[1]) else 1)" "$_abs" </dev/null >/dev/null 2>&1; then
		echo "skip: $stem publish gate refusal holds (subtitle and settings unchanged)"
		continue
	fi
	# REPAIR off holds the episode before any stage: no repair, signs or mux, no stage record and no stamp. The
	# episode stays a work stem and is processed normally when the switch is turned back on at a later pass.
	if [ "$_repair_off" -eq 1 ]; then
		echo "merge_pass: REPAIR off, holding $stem"
		if [ -n "$_held_file" ]; then
			echo "$stem" >>"$_held_file" || true
		fi
		continue
	fi
	_built_ass=$(out_path_for "$stem.eng.dubtitles.ass")
	_built_srt=$(out_path_for "$stem.eng.dubtitles.srt")
	_legacy_srt="$stem.eng.dubtitles.srt"
	# A pre-OUTPUT_ROOT raw .srt with a fresh pending marker is still work: repair/signs must run before mux delivers it,
	# not be skipped just because the mirrored .srt does not exist yet.
	if [ ! -f "$_built_ass" ] && { [ -f "$_built_srt" ] || [ -f "$_legacy_srt" ]; }; then
		echo "### assemble $stem"
		# Drop records from older runs so the crash fallbacks and the gates below only ever see
		# THIS run's outcome (a stale "ok" would otherwise hide a repair that died silently).
		python3 -c "import common,sys; common.clear_stage(sys.argv[1], 'repair', 'signs')" "$_abs" </dev/null >/dev/null 2>&1 || true
		run_status repair "$stem"
		python3 "$APP/repair.py" "$_abs.dubtitles.conf.json" </dev/null
		rc=$?
		if [ $rc -ne 0 ]; then
			python3 -c "import common,sys; s=sys.argv[1]; rc=sys.argv[2]; sys.exit(0 if 'repair' in common.read_stages(s) else common.write_stage(s, 'repair', 'crashed', 'rc='+rc) or 1)" "$_abs" "$rc" </dev/null >/dev/null 2>&1 || true
			# the fallback's own write can fail (unwritable sidecar): no record at all is a failure
			if ! has_record "$_abs" repair; then
				echo "skip mux: repair crashed (no record)"
				continue
			fi
		fi
		bad=$(stage_failure "$_abs" repair)
		if [ -n "$bad" ]; then
			echo "skip mux: repair failed ($bad)" # the .srt stays, no .ass: the next pass retries
			continue
		fi
		run_status signs "$stem"
		python3 "$APP/dub_signs_merge.py" "$_abs.eng.dubtitles.srt" </dev/null
		rc=$?
		if [ $rc -ne 0 ]; then
			python3 -c "import common,sys; s=sys.argv[1]; rc=sys.argv[2]; sys.exit(0 if 'signs' in common.read_stages(s) else common.write_stage(s, 'signs', 'crashed', 'rc='+rc) or 1)" "$_abs" "$rc" </dev/null >/dev/null 2>&1 || true
			# the fallback's own write can fail (unwritable sidecar): no record at all is a failure
			if ! has_record "$_abs" signs; then
				echo "skip mux: signs crashed (no record)"
				continue
			fi
		fi
		bad=$(stage_failure "$_abs" signs)
		if [ -n "$bad" ]; then
			echo "skip mux: signs failed ($bad)"
			continue
		fi
	fi
	if stop_requested; then
		echo "skip mux: soft stop (the assembled sidecar waits for the next pass)"
		continue
	fi
	video=$(python3 -c "import common,sys; print(common.find_video(sys.argv[1]) or '')" "$_abs" </dev/null 2>/dev/null)
	if [ -n "$video" ]; then # mux the video (root); embeds + stamps
		run_status mux "$stem"
		python3 -c "import common,sys; common.clear_stage(sys.argv[1], 'mux')" "$_abs" </dev/null >/dev/null 2>&1 || true
		# MUX_ROOTS for this one command only (not exported to repair.py or dub_signs_merge.py): the library this pass works on,
		# so mux.py's per-backup free-space check looks in the right tree even when MERGE_ROOTS is not in the environment
		MUX_ROOTS="$ROOT" python3 "$APP/mux.py" --apply "$video" </dev/null
		rc=$?
		if [ $rc -ne 0 ]; then
			python3 -c "import common,sys; s=sys.argv[1]; rc=sys.argv[2]; sys.exit(0 if 'mux' in common.read_stages(s) else common.write_stage(s, 'mux', 'crashed', 'rc='+rc) or 1)" "$_abs" "$rc" </dev/null >/dev/null 2>&1 || true
		fi
	fi
done
after=$(list_done "$@" | wc -l)

if [ "$_repair_off" -eq 1 ]; then
	_held_n=0
	if [ -n "$_held_file" ] && [ -f "$_held_file" ]; then
		_held_n=$(wc -l <"$_held_file" | tr -d ' ')
	fi
	echo "merge_pass: REPAIR off, held ${_held_n:-0} episodes"
	[ -n "$_held_file" ] && rm -f "$_held_file"
fi

if [ "$after" -gt "$before" ] && [ -n "${PLEX_TOKEN:-}" ]; then
	echo "muxed $((after - before)) new episode(s) -> refreshing Plex"
	python3 "$APP/plex_refresh.py" "watch" </dev/null
fi

# The per-stem loop above runs in a subshell (piped into `while`), so no
# counter incremented inside it survives past `done` -- the COMPLETE/
# INCOMPLETE decision is computed here, after the loop exits, by a fresh scan
# of every stage sidecar under ROOT rather than from any loop-local state.
scan_out=$(list_stages_nul "$@" |
	xargs -0 -r python3 -c "
import common, sys
n = 0
for p in sys.argv[1:]:
    stem = p[: -len(common.STAGES_SUFFIX)]
    if common.failed_stage(stem) is not None:
        n += 1
print(n)
" 2>/dev/null)
scan_rc=$?
# xargs may split a big library into several python runs, one count line each: sum them.
failed_count=$(printf '%s\n' "$scan_out" | awk '{ n += $1 } END { print n + 0 }')
if [ "$scan_rc" -eq 0 ] && [ "${failed_count:-0}" -eq 0 ] && stop_requested; then
	# stems skipped by a soft stop have no failure record, so COMPLETE would be misleading.
	# Real failures win over this line: a count is more useful than "stopped" (see below).
	echo "MERGE PASS STOPPED (soft stop): some stems were not processed"
elif [ "$scan_rc" -ne 0 ]; then
	# never claim COMPLETE when the scan could not run (a broken `import common` used to
	# fall through to a count of 0)
	echo "MERGE PASS INCOMPLETE: failed-stage scan error"
elif [ "${failed_count:-0}" -eq 0 ]; then
	echo "MERGE PASS COMPLETE"
else
	echo "MERGE PASS INCOMPLETE: $failed_count episodes with a failed stage"
fi
run_status idle
echo "MERGE_PASS_DONE new=$((after - before)) total_done=$after $(date)"
