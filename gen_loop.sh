#!/bin/sh
# GPU generate loop (in-container, no nested docker). Sweeps the show order transcribing
# each show's English dub; after a full sweep, idles RESCAN_INTERVAL then sweeps again so
# newly added anime get dubtitled automatically. generate.py skips the model load entirely
# when a sweep finds nothing new, so idle rescans are cheap.
set -u
set -e # fail loud (exit, taking down the entrypoint) on anything NOT explicitly tolerated
# below; mine/verify/generate keep their `||` fallthroughs so crash-resume +
# stall-detection (the $after -le $before comparison) still runs even when one fails.
ORDER="${ANIME_ORDER:-/config/anime_order.txt}"
ANIME="${ANIME_ROOT:-/media/Anime Library}"
GLOSS_DIR="${GLOSSARY_DIR:-/config/glossaries}"
CONFIG_DIR="${CONFIG_DIR:-/config}"
REQUESTS_DIR="${REQUESTS_DIR:-$CONFIG_DIR/requests}"
SCHEDULE_FILE="${SCHEDULE_FILE:-$CONFIG_DIR/schedule.json}"
EFFECTIVE_ENV_FILE="${EFFECTIVE_ENV_FILE:-$CONFIG_DIR/effective.env}"
RUNTIME_ENV_FILE="${RUNTIME_ENV_FILE:-$CONFIG_DIR/runtime.env}"
export CONFIG_DIR RUNTIME_ENV_FILE EFFECTIVE_ENV_FILE

# Soft stop (container_run.sh touches $STOP_FLAG on SIGTERM): stop STARTING work, never kill
# work in flight -- a killed generate.py leaves a permanent .dubtitles.fail poison marker. So
# this script has no `trap` and no `wait`; it only looks at the flag between units.
APP_DIR="${APP_DIR:-/app}"

# What this loop saw at start (the container environment), generated from the settings registry: the _INIT_ values and a
# restore_runtime_env() that puts every key of the scope back. apply_runtime_env calls it first, so a reset reaches this
# long-running loop without a restart and a crashing exporter cannot leave the previous show's stored value in force.
# If the exporter is missing or fails here, nothing is restored and nothing is applied: the loop keeps the container environment.
if [ -f "$APP_DIR/review_settings_write.py" ]; then
	eval "$(python3 "$APP_DIR/review_settings_write.py" snapshot --scope gen </dev/null 2>/dev/null)" || true
fi

# Stored settings (settings.json / secrets.json) for the generate loop, applied at every boundary where a value may change:
# each sweep, each show, each request -- never mid-episode. The exporter is parsed and re-validated, never sourced; its stderr is
# logged once per sweep.
apply_runtime_env() {
	if [ -f "$APP_DIR/review_settings_write.py" ]; then
		if command -v restore_runtime_env >/dev/null 2>&1; then restore_runtime_env; fi
		_exp_err_file="${CONFIG_DIR:-/config}/.exporter.err"
		_exp_out=$(python3 "$APP_DIR/review_settings_write.py" export --scope gen --reset-to-init </dev/null 2>"$_exp_err_file") || true
		if [ -s "$_exp_err_file" ] && [ "${_EXPORTER_LOGGED_THIS_SWEEP:-0}" -eq 0 ]; then
			cat "$_exp_err_file" >&2
			_EXPORTER_LOGGED_THIS_SWEEP=1
		fi
		rm -f "$_exp_err_file"
		eval "$_exp_out" || true
		python3 "$APP_DIR"/review_requests.py write-effective-env "$EFFECTIVE_ENV_FILE" </dev/null 2>&1 || echo "  effective.env write failed (continuing)"
	fi
	check_output_mode
}
# OUTPUT_MODE decides how a finished subtitle is delivered, and the stamps read by this loop are mode-aware (a stamp for the
# other mode is stale), so a bad value would send the loop regenerating the wrong set of episodes. Fatal, like merge_pass.sh,
# and run after every apply_runtime_env, i.e. before any work for the sweep, show or request that value would govern.
check_output_mode() {
	case "${OUTPUT_MODE:-sidecar}" in
	sidecar | mux) ;;
	*)
		echo "FATAL: gen_loop: configuration error — OUTPUT_MODE='${OUTPUT_MODE}' is not sidecar or mux. Nothing generated."
		exit 1
		;;
	esac
}
# Crash-resume progress count: built .srt files under OUTPUT_ROOT plus .dubtitles.fail markers beside the media.
# Without the OUTPUT_ROOT mirror a crash after writing a built srt looks like no progress and the show is marked stalled.
# Files ending in $1 or $2 under $3 in the folders generate walks: the prune list is merge_pass.sh's find_library (#521).
count_files() {
	find "$3" -mindepth 1 \
		-type d \( -iname '#recycle' -o -iname '@eaDir' -o -iname '[$]RECYCLE.BIN' -o -iname 'lost+found' -o \
		\( -name '.*' ! -regex '.*/[^/]*{tvdb-[0-9]+}[^/]*' \) \) -prune -o \
		-type f \( -name "*$1" -o -name "*$2" \) -print 2>/dev/null | wc -l
}
progress_count() {
	_show_dir="$ANIME/$1"
	_n=$(count_files .eng.dubtitles.srt .dubtitles.fail "$_show_dir")
	_out=$(PYTHONPATH="$APP_DIR${PYTHONPATH:+:$PYTHONPATH}" python3 -c "import common,sys; print(common.out_path(sys.argv[1]))" "$_show_dir" </dev/null 2>/dev/null || printf '%s' "$_show_dir")
	if [ "$_out" != "$_show_dir" ] && [ -d "$_out" ]; then
		_n=$((_n + $(count_files .eng.dubtitles.srt .eng.dubtitles.srt "$_out")))
	fi
	printf '%s\n' "$_n"
}
# verify_enabled: false only for the registry's explicit off spellings (0, false, no, off, dry-run; any case, surrounding
# whitespace ignored), like ACQUIRE_APPLY and LIBRARY_SWEEP; unset, empty or anything else keeps the per-show verify step on.
verify_enabled() {
	case "$(printf '%s' "${VERIFY:-}" | tr '[:upper:]' '[:lower:]' | sed 's/^[[:space:]]*//;s/[[:space:]]*$//')" in
	0 | false | no | off | dry-run) return 1 ;;
	*) return 0 ;;
	esac
}
if [ -f "$APP_DIR/shell/lib.sh" ]; then
	# shellcheck disable=SC1091
	. "$APP_DIR/shell/lib.sh"
else # lib missing (misbuilt image): never stop, plain sleeps
	stop_requested() { return 1; }
	sleep_unless_stopped() { sleep "$1"; }
	library_sweep_enabled() { return 0; }
fi

# The heartbeat (/healthz) and the run status (the Runs page's "Now running") are written through common.py, in the directory of
# HEARTBEAT_PATH. Both are failure-swallowed: a file that cannot be written (no config volume, a full disk) never stops the loop,
# and common.py says so on stderr. PYTHONPATH so `import common` resolves from APP_DIR, as merge_pass.sh does.
gen_heartbeat() { # KEY=VALUE ...
	PYTHONPATH="$APP_DIR${PYTHONPATH:+:$PYTHONPATH}" python3 -c "import common,sys; common.heartbeat_main(sys.argv[1:])" "$@" </dev/null || true
}
# gen_alive: a sign of life for /healthz (alive_at). A pass that runs for a day, or a schedule window that stays closed for one,
# is a live builder, so this is written at every stage start, every episode (generate.py), every window check and during the idle wait.
gen_alive() {
	gen_heartbeat "alive_at=$(date +%s)"
}
# gen_status STAGE [SHOW]: what the loop is doing now (STAGE idle: between passes). generate.py adds the episode as it goes.
gen_status() {
	if [ "$1" != idle ]; then gen_alive; fi
	PYTHONPATH="$APP_DIR${PYTHONPATH:+:$PYTHONPATH}" python3 -c "import common,sys; common.run_status_main(sys.argv[1:])" gen "$1" "${2:-}" "" "${_sweep_started_at:-}" </dev/null || true
}

check_window_open() {
	_win_err_file="${CONFIG_DIR:-/config}/.window.err"
	is_open=$(python3 "$APP_DIR"/review_requests.py window-open "$SCHEDULE_FILE" </dev/null 2>"$_win_err_file") && rc=0 || rc=$?
	if [ -s "$_win_err_file" ] && [ "${_WINDOW_WARN_LOGGED:-0}" -eq 0 ]; then
		cat "$_win_err_file" >&2
		_WINDOW_WARN_LOGGED=1
	fi
	rm -f "$_win_err_file"
	[ "$rc" -eq 0 ] || is_open="open"
}

wait_for_window() {
	_w_idle=0
	while :; do
		if stop_requested; then return 0; fi
		check_window_open
		[ "$is_open" = "open" ] && return 0
		echo "gen_loop: schedule window closed — sleeping ${SCHEDULE_CHECK_INTERVAL:-60}s"
		# A closed window is no work in flight: the Runs page must not keep showing the show the loop last started
		# (it would read "stale" for as long as the window stays shut). Written once per wait.
		if [ "$_w_idle" -eq 0 ]; then
			gen_status idle
			_w_idle=1
		fi
		gen_alive
		_wait_s="${SCHEDULE_CHECK_INTERVAL:-60}"
		# a long check interval must not leave /healthz without a sign of life: wake at least every 10 minutes
		if [ "$_wait_s" -gt 600 ] 2>/dev/null; then _wait_s=600; fi
		sleep_unless_stopped "$_wait_s"
	done
}

# The per-show prep both the sweep and a drained run request run before GENERATE, so the two cannot drift:
# MINE, ACQUIRE, ARC TAGS, VERIFY. (Mux is not here: gen_loop never muxes, merge_pass.sh does that.)
# Results come back in globals (POSIX sh has no `local`, and a $(...) call would lose them): _prep_gloss is the glossary
# path, or "" when the show has none; _prep_stopped is 1 when a soft stop arrived before a step began. The function never
# exits itself: the sweep exits, a request requeues. Its own variables are _ps_-prefixed so they cannot clobber the
# caller's show, rc or GLOSS (a request is drained inside the sweep's read loop). A second argument goes to the miner:
# --reuse, for a request scoped to some episodes (#351), so it does not read the whole show again.
prep_show() {
	_ps_show="$1"
	_ps_reuse="${2:-}"
	_prep_stopped=0
	_prep_gloss=""
	# ADDITIVE dictionary: load the show's existing glossary + mine its NEW episodes'
	# embedded subs for new proper nouns, appending them (never rebuilds). Runs before
	# generate so the grown dictionary applies to the episodes about to be transcribed.
	# Each prep step can run for many minutes (ACQUIRE up to 30, VERIFY up to 20): a stop
	# that arrives during one show's prep must not wait for the rest of it.
	if stop_requested; then
		echo "gen_loop: soft stop, not starting MINE on $_ps_show"
		_prep_stopped=1
		return 0
	fi
	echo "#### MINE $_ps_show $(date)"
	gen_status mine "$_ps_show"
	GLOSSARY_DIR="$GLOSS_DIR" python3 "$APP_DIR"/mine_glossary.py "$ANIME/$_ps_show" ${_ps_reuse:+"$_ps_reuse"} </dev/null 2>&1 || echo "  mine failed (continuing)"
	# Acquire names the miner cannot reach: releases with no embedded fansub track leave the
	# glossary empty for that stretch of the show. Wiki-owned canonicals only. Two separate
	# gates: ACQUIRE enables the step at all (default on);
	# ACQUIRE_APPLY decides whether it writes what it finds (default: apply; an explicit
	# 0/false/no/off/dry-run makes it log proposals only). Failure-swallowed
	# so it can never stall a sweep either way.
	if [ "${ACQUIRE:-1}" != "0" ] && [ -f "$GLOSS_DIR/$_ps_show.json" ]; then
		if stop_requested; then
			echo "gen_loop: soft stop, not starting ACQUIRE on $_ps_show"
			_prep_stopped=1
			return 0
		fi
		echo "#### ACQUIRE $_ps_show $(date)"
		gen_status acquire "$_ps_show"
		ACQ_FLAGS=""
		# 0, false, no, off, dry-run (any case, surrounding whitespace ignored) = dry run; unset, empty or anything else = apply
		case "$(printf '%s' "${ACQUIRE_APPLY:-}" | tr '[:upper:]' '[:lower:]' | sed 's/^[[:space:]]*//;s/[[:space:]]*$//')" in
		0 | false | no | off | dry-run) ;;
		*) ACQ_FLAGS="--apply" ;;
		esac
		# acquire_cache only memoises escalate()'s LLM adjudication now, never a
		# proposal's final verdict, so a dry run and a later --apply run always
		# propose the same terms -- no ACQUIRE_NO_CACHE workaround needed. See
		# .procoder/todo/20260829-acquire-cache-suppresses-every-verdict.md for the bug
		# this replaced (a dry run's cached verdict used to fold into `settled` and skip
		# the term on every later run, suppressing 22 apply, 1,654 known and 10,708 flag
		# verdicts -- that last group being review-queue entries that would never have
		# surfaced for a human).
		# 600s was also an incremental-era number; a first full acquisition pass over 463
		# episodes exceeded it and was killed mid-harvest on 2026-08-21.
		timeout "${ACQUIRE_TIMEOUT:-1800}" python3 "$APP_DIR"/glossary_acquire.py \
			"$GLOSS_DIR/$_ps_show.json" "$ANIME/$_ps_show" \
			$ACQ_FLAGS </dev/null 2>&1 || echo "  acquire skipped (continuing)"
	fi
	_ps_gloss="$GLOSS_DIR/$_ps_show.json"
	[ -f "$_ps_gloss" ] || _ps_gloss=""
	# Arc tags + arc titles (opt-in, default off): one wiki fetch per distinct season.nfo arc, cached on disk, tags the
	# glossary's names (repair weights its prompt by them) and stores the arc titles VERIFY_ARC_GATE checks writes against.
	# Additive, atomic, failure-swallowed like every prep step; a title that is not an arc changes nothing.
	if [ "${GLOSSARY_ARC_TAGS:-0}" = "1" ] && [ -n "$_ps_gloss" ]; then
		if stop_requested; then
			echo "gen_loop: soft stop, not starting ARC TAGS on $_ps_show"
			_prep_stopped=1
			return 0
		fi
		echo "#### ARC TAGS $_ps_show $(date)"
		timeout "${ARC_TAGS_TIMEOUT:-600}" python3 "$APP_DIR"/glossary_verify.py "$_ps_gloss" --tag-arcs "$ANIME/$_ps_show" </dev/null 2>&1 ||
			echo "  arc tagging skipped (continuing)"
	fi
	# wiki-verify the (mined/updated) glossary: canonical, dub-preferred spellings. Incremental +
	# cached, and timeout-bounded + failure-swallowed so a slow/down wiki never stalls the sweep.
	# VERIFY off skips only this step; arc tagging above keeps its own switch and skipped terms stay pending.
	if ! verify_enabled; then
		echo "gen_loop: VERIFY off, skipping verify on $_ps_show"
	elif [ -n "$_ps_gloss" ]; then
		if stop_requested; then
			echo "gen_loop: soft stop, not starting VERIFY on $_ps_show"
			_prep_stopped=1
			return 0
		fi
		echo "#### VERIFY $_ps_show $(date)"
		gen_status verify "$_ps_show"
		# 300s was sized for INCREMENTAL verification -- pending_terms() skips anything
		# already in `verified`, so a steady-state run adjudicates a handful of terms. A
		# full re-adjudication (after `verified` is cleared, as on 2026-08-21) is 121 terms
		# for One Pace and hit the wall at exactly 300s. `timeout` returns 124; anything
		# else is a real failure, and collapsing the two into one "skipped" line is how a
		# stage that never once completed still looked like a normal sweep.
		# `&& rc=0 || rc=$?` (the generate.py pattern; rc is reassigned before every other use, so sharing the name is safe) so a `timeout`-killed
		# verify -- exit 124 -- does not trip `set -e` and exit the container before the
		# rc-classified message below ever runs. Verified on vm102 2026-09-05: every restart
		# over the prior 14h exited with code 124, journal-confirmed, with VERIFY_TIMEOUT
		# (1200s) firing on One Pace within ~2s of the restart in every measured instance.
		timeout "${VERIFY_TIMEOUT:-1200}" python3 "$APP_DIR"/glossary_verify.py "$_ps_gloss" </dev/null 2>&1 && rc=0 || rc=$?
		[ "$rc" -eq 0 ] || { [ "$rc" -eq 124 ] &&
			echo "  verify TIMED OUT after ${VERIFY_TIMEOUT:-1200}s (continuing; terms stay unverified)" ||
			echo "  verify failed rc=$rc (continuing)"; }
	fi
	_prep_gloss="$_ps_gloss"
	return 0
}

drain_requests() {
	# generate.py exited 78 (this GPU has no int8 path) earlier in this pass: nothing more is started until the next pass
	[ "$_gpu_config_stop" -eq 0 ] || return 0
	if [ "${pruned_this_sweep:-0}" -eq 0 ]; then
		python3 "$APP_DIR"/review_requests.py prune "$REQUESTS_DIR" 7 </dev/null 2>&1 || true
		pruned_this_sweep=1
	fi
	last_req_path=""
	while :; do
		if stop_requested; then return 0; fi
		check_window_open
		[ "$is_open" = "open" ] || break

		req_json=$(python3 "$APP_DIR"/review_requests.py next "$REQUESTS_DIR" </dev/null 2>/dev/null) && req_rc=0 || req_rc=$?
		[ "$req_rc" -eq 0 ] && [ -n "$req_json" ] || break

		req_out=$(python3 "$APP_DIR"/review_requests.py unpack "$req_json" </dev/null 2>/dev/null) || break

		req_path="" req_show="" req_gen_re="" req_req_eng=""
		while IFS='=' read -r k v; do
			case "$k" in
			PATH) [ -z "$req_path" ] && req_path="$v" ;;
			SHOW) [ -z "$req_show" ] && req_show="$v" ;;
			GENERATE_ONLY_RE) [ -z "$req_gen_re" ] && req_gen_re="$v" ;;
			REQUIRE_ENG) [ -z "$req_req_eng" ] && req_req_eng="$v" ;;
			esac
		done <<EOF
$req_out
EOF
		[ -n "$req_path" ] && [ -n "$req_show" ] || break

		if [ "$req_path" = "$last_req_path" ]; then
			echo "gen_loop: request $req_path seen twice without progress — stopping drain"
			break
		fi
		last_req_path="$req_path"

		if [ ! -d "$ANIME/$req_show" ]; then
			echo "request show directory not found: $ANIME/$req_show"
			python3 "$APP_DIR"/review_requests.py finish "$req_path" fail "show directory not found" </dev/null 2>&1 && finish_rc=0 || finish_rc=$?
			if [ "$finish_rc" -eq 2 ]; then
				echo "gen_loop: request $req_path vanished before it could be marked failed — skipping"
				continue
			fi
			if [ "$finish_rc" -ne 0 ]; then
				echo "gen_loop: failed to mark request $req_path as failed — stopping drain"
				break
			fi
			continue
		fi

		echo "#### RUN REQUEST for $req_show ($req_path) $(date)"
		python3 "$APP_DIR"/review_requests.py start "$req_path" </dev/null 2>&1 && start_rc=0 || start_rc=$?
		if [ "$start_rc" -eq 2 ]; then
			echo "gen_loop: request $req_path vanished before it could start — skipping"
			continue
		fi
		if [ "$start_rc" -ne 0 ]; then
			echo "gen_loop: failed to claim request $req_path — stopping drain"
			break
		fi

		apply_runtime_env

		req_eng="${req_req_eng:-${REQUIRE_ENG:-1}}"
		# Same prep as the sweep gives a show. A soft stop during it leaves the stop flag set, so the generate loop below
		# does not start and the request is requeued by the check after it.
		prep_show "$req_show" "${req_gen_re:+--reuse}"
		GLOSS="$_prep_gloss"

		gen_status generate "$req_show"
		attempt=0
		rc=""
		while :; do
			if stop_requested; then
				echo "gen_loop: soft stop, not starting a generate pass on request $req_path"
				break
			fi
			attempt=$((attempt + 1))
			before=$(progress_count "$req_show")
			SHOW_NAME="$req_show" GLOSSARY_FILE="$GLOSS" REQUIRE_ENG="$req_eng" COMPUTE_TYPE="${COMPUTE_TYPE:-int8}" \
				GENERATE_ONLY_RE="$req_gen_re" \
				python3 "$APP_DIR"/generate.py --root "$ANIME/$req_show" --sweep-started-at "${_sweep_started_at:-}" </dev/null && rc=0 || rc=$?
			after=$(progress_count "$req_show")
			[ "$rc" = "0" ] && break
			if [ "$rc" = "78" ]; then
				echo "GENERATE stopped: GPU configuration error, see the hint above; fix COMPUTE_TYPE in Settings"
				_gpu_config_stop=1
				break
			fi
			if [ "$after" -le "$before" ]; then
				echo "GENERATE stalled on request $req_path (rc=$rc) — moving on"
				break
			fi
			[ "$attempt" -ge 40 ] && {
				echo "GENERATE max passes on request $req_path"
				break
			}
			echo "GENERATE crashed on request $req_path (rc=$rc) — resume pass $((attempt + 1)) $(date)"
		done

		if [ "$_gpu_config_stop" -eq 1 ]; then
			# not the request's fault: back to the queue (as a soft stop does) so a fixed setting picks it up on a later pass
			echo "gen_loop: request $req_path goes back to the queue"
			python3 "$APP_DIR"/review_requests.py requeue "$req_path" </dev/null 2>&1 || echo "gen_loop: failed to requeue request $req_path"
			break
		fi

		if stop_requested; then
			echo "gen_loop: soft stop around request $req_path — requeuing"
			python3 "$APP_DIR"/review_requests.py requeue "$req_path" </dev/null 2>&1 || echo "gen_loop: failed to requeue request $req_path"
			break
		fi

		if [ "$rc" = "0" ]; then
			if ! python3 "$APP_DIR"/review_requests.py finish "$req_path" ok </dev/null 2>&1; then
				echo "gen_loop: failed to mark request $req_path as done — stopping drain"
				break
			fi
		else
			if ! python3 "$APP_DIR"/review_requests.py finish "$req_path" fail "generate failed (rc=$rc)" </dev/null 2>&1; then
				echo "gen_loop: failed to mark request $req_path as failed — stopping drain"
				break
			fi
		fi
	done
}

# Nothing is running yet: clear a row left by a restart or a soft stop, before any work and before a closed window can be waited on.
gen_status idle

while :; do
	pruned_this_sweep=0
	_gpu_config_stop=0
	_EXPORTER_LOGGED_THIS_SWEEP=0
	_WINDOW_WARN_LOGGED=0
	if stop_requested; then
		echo "gen_loop: soft stop, not starting the next sweep"
		exit 0
	fi
	wait_for_window
	if stop_requested; then
		echo "gen_loop: soft stop, not starting the next sweep"
		exit 0
	fi
	# Stored settings first: the show order file and the watch queue below read ANIME_ORDER and WATCH_QUEUE_* from them.
	apply_runtime_env
	# A pass starts here, whether it sweeps the library or (LIBRARY_SWEEP off) only runs queued requests. An idle builder that keeps
	# passing is healthy, so every pass counts for /healthz. roots_readable is checked once per pass.
	_sweep_started_at=$(date +%s)
	if [ -d "$ANIME" ] && [ -r "$ANIME" ]; then _roots_ok=true; else _roots_ok=false; fi
	gen_heartbeat "last_sweep_start=$_sweep_started_at" "roots_readable=$_roots_ok" "alive_at=$_sweep_started_at"
	ORDER="${ANIME_ORDER:-/config/anime_order.txt}"
	# Watch-gated queue: rewrite $ORDER from what is actually being watched, unioning
	# WatchState (household/Jellyfin) with Plex history across ALL accounts. Neither source
	# is a superset of the other. watch_queue.py exits non-zero and leaves $ORDER untouched
	# if either is unreachable, so a `||` fallthrough is correct here -- last sweep's queue is
	# a safe answer, an empty one is not. Disabled by leaving WATCH_QUEUE_WINDOW_DAYS unset.
	# LIBRARY_SWEEP off: nothing below walks the library; only queued requests run (drain_requests), then the idle wait.
	sweep=1
	library_sweep_enabled || sweep=0
	if [ "$sweep" -eq 1 ] && [ -n "${WATCH_QUEUE_WINDOW_DAYS:-}" ]; then
		echo "#### WATCH QUEUE $(date)"
		ANIME_ROOT="$ANIME" python3 "$APP_DIR"/watch_queue.py \
			--window-days "$WATCH_QUEUE_WINDOW_DAYS" --out "$ORDER" \
			${WATCH_QUEUE_PIN:+--pin "$WATCH_QUEUE_PIN"} </dev/null ||
			echo "  watch_queue declined to write (keeping the existing order file)"
	fi
	if [ "$sweep" -eq 1 ] && [ ! -f "$ORDER" ]; then
		echo "gen_loop: no order file $ORDER — idle 300s"
		gen_heartbeat order_file_present=false
		gen_status idle
		sleep_unless_stopped 300
		continue
	fi
	# Present, or not needed: with LIBRARY_SWEEP off no order file is read.
	gen_heartbeat order_file_present=true
	echo "==== GENERATE SWEEP $(date) ===="
	if [ "$sweep" -eq 0 ]; then
		echo "gen_loop: LIBRARY_SWEEP is off, running queued requests only"
		ORDER=/dev/null
	fi
	python3 "$APP_DIR"/review_requests.py recover "$REQUESTS_DIR" </dev/null 2>&1 || echo "  recover failed (continuing)"
	[ -f "$APP_DIR/review_settings_write.py" ] || python3 "$APP_DIR"/review_requests.py write-effective-env "$EFFECTIVE_ENV_FILE" </dev/null 2>&1 || echo "  effective.env write failed (continuing)"
	drain_requests
	while IFS= read -r show || [ -n "$show" ]; do
		# generate.py exited 78 on a request above: no show starts this pass either
		[ "$_gpu_config_stop" -eq 0 ] || break
		if stop_requested; then
			echo "gen_loop: soft stop, not starting ${show:-the next show}"
			exit 0
		fi
		wait_for_window
		if stop_requested; then
			echo "gen_loop: soft stop, not starting ${show:-the next show}"
			exit 0
		fi
		drain_requests
		# a request drained just above can hit 78 too: this show must not start either
		[ "$_gpu_config_stop" -eq 0 ] || break
		case "$show" in
		'') continue ;;
		\#*)
			# Comment lines in the order file start with #. A real show folder
			# may also start with # (#332); only skip when no such directory exists.
			[ -d "$ANIME/$show" ] || continue
			;;
		esac
		[ -d "$ANIME/$show" ] || {
			echo "skip-missing: $show"
			continue
		}
		apply_runtime_env
		prep_show "$show"
		[ "$_prep_stopped" -eq 0 ] || exit 0
		GLOSS="$_prep_gloss"
		echo "#### GENERATE $show $(date)"
		gen_status generate "$show"
		# crash-resume: re-run until clean exit or no progress (poison files get a .fail marker)
		attempt=0
		while :; do
			if stop_requested; then
				echo "gen_loop: soft stop, not starting a generate pass on $show"
				break
			fi
			attempt=$((attempt + 1))
			before=$(progress_count "$show")
			# `&& rc=0 || rc=$?` (not a bare command + `rc=$?` on the next line) so a nonzero
			# exit from generate.py doesn't trip `set -e` and kill the container before the
			# crash-resume logic below ever sees it — while still capturing the real exit code.
			SHOW_NAME="$show" GLOSSARY_FILE="$GLOSS" REQUIRE_ENG="${REQUIRE_ENG:-1}" COMPUTE_TYPE="${COMPUTE_TYPE:-int8}" \
				python3 "$APP_DIR"/generate.py --root "$ANIME/$show" --sweep-started-at "${_sweep_started_at:-}" </dev/null && rc=0 || rc=$?
			after=$(progress_count "$show")
			[ "$rc" = "0" ] && break
			if [ "$rc" = "78" ]; then
				echo "GENERATE stopped: GPU configuration error, see the hint above; fix COMPUTE_TYPE in Settings"
				_gpu_config_stop=1
				break
			fi
			if [ "$after" -le "$before" ]; then
				echo "GENERATE stalled on $show (rc=$rc) — moving on"
				break
			fi
			[ "$attempt" -ge 40 ] && {
				echo "GENERATE max passes on $show"
				break
			}
			echo "GENERATE crashed on $show (rc=$rc) — resume pass $((attempt + 1)) $(date)"
		done
		[ "$_gpu_config_stop" -eq 0 ] || break
	done <"$ORDER"
	gen_heartbeat "last_sweep_end=$(date +%s)"
	gen_status idle
	echo "==== SWEEP COMPLETE — idle ${RESCAN_INTERVAL:-21600}s $(date) ===="
	idle_target="${RESCAN_INTERVAL:-21600}"
	elapsed=0
	last_check=0
	last_alive=0
	poll_interval="${REQUEST_POLL_INTERVAL:-${IDLE_CHECK_INTERVAL:-60}}"
	while [ "$elapsed" -lt "$idle_target" ]; do
		if stop_requested; then
			echo "gen_loop: soft stop, leaving the idle wait"
			exit 0
		fi
		if [ $((elapsed - last_alive)) -ge 300 ]; then
			last_alive="$elapsed"
			gen_alive
		fi
		if [ $((elapsed - last_check)) -ge "$poll_interval" ] || [ "$elapsed" -eq 0 ]; then
			last_check="$elapsed"
			check_window_open
			if [ "$is_open" = "open" ] && [ "$_gpu_config_stop" -eq 0 ]; then
				req_pending=$(python3 "$APP_DIR"/review_requests.py next "$REQUESTS_DIR" </dev/null 2>/dev/null) && req_rc=0 || req_rc=$?
				if [ "$req_rc" -eq 0 ] && [ -n "$req_pending" ]; then
					echo "gen_loop: pending request detected during idle wait"
					drain_requests
					gen_status idle
				fi
			fi
		fi
		sleep_unless_stopped 1
		elapsed=$((elapsed + 1))
	done
	if stop_requested; then
		echo "gen_loop: soft stop, leaving the idle wait"
		exit 0
	fi
done
