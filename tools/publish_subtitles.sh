#!/bin/sh
# Periodic publish of the subtitle export to the public repository.
#
# CADENCE: twice daily, 08:00 and 22:00 -- deploy/dubtitlerr-publish.timer. The two slots
# are not arbitrary and are not the same job:
#   08:00  publishes what the generate/merge loops finished OVERNIGHT.
#   22:00  publishes what a HUMAN reviewed during the day. A verdict reopens its episode,
#          so the re-mux has to land before the export can see the corrected text -- an
#          evening slot is what makes a day's review reach the public repo the same day.
#
# A TIMER, deliberately not a hook in merge_pass.sh. Publishing is outward-facing and
# effectively irreversible once anyone has cloned, so it is decoupled from the pipeline: a
# bad sweep gets a window to be noticed before it ships, and a TEXT_VERSION bump lands as
# one batch instead of hundreds of pushes.
#
# CHANGE DETECTION belongs to export_subtitles.py, not to this script. It republishes on
# CONTENT, so a run that re-derives the library without changing any output produces an
# empty diff and this script exits without committing. Do not add an mtime check here.
#
# NO LICENSE FILE is written into the subtitle repository. It is subtitle text, not code;
# DubTitlerr itself stays GPL-3.0 and that covers the tooling, not the output.
#
# ISOLATION: export, failed-show rollback, staging, commit and push all happen in a
# temporary git worktree of SUBS_REPO, removed on exit. The user's checkout is never
# checked out or cleaned by this script: its uncommitted, staged and gitignored files are
# untouched. A failed show is rolled back inside the worktree (its publisher-owned
# subtitles/<show> path and manifest/<show>.json restored from the worktree HEAD). The
# worktree starts from the fetched remote branch tip when the local branch is behind, so
# the next scheduled run builds on the previous push; the local branch catches up with
# `git pull --ff-only` (or any normal fast-forward merge of its upstream).
#
# Env:
#   SUBS_REPO      checkout of the public subtitle repo (required)
#   MEDIA_ROOT     library root (default /media/Anime Library)
#   DECISIONS_DIR  decision stores, for the reviewed/unreviewed status field
#   SHOWS          newline-separated show directory names (default: all)
#   PUBLISH_APPLY  set to 1 to commit and push; unset = dry run
#
# A folder whose name starts with a dot and carries no {tvdb-<digits>} tag (a recycle bin) is never listed or
# published, named in SHOWS or not. A tagged one is a real show (.hack) and is treated like any other.
#
# ONE WRITER: the submission job (tools/submission_job.py) publishes to the same repository. With
# --state-dir, this script takes the job's own lock, <state-dir>/job.lock, before it fetches and
# holds it until it exits, waiting up to 30 minutes for a running job. A lock it was given and
# cannot take refuses the run.
#
# Usage: publish_subtitles.sh [--backfill] [--state-dir DIR]
#   --state-dir the submission job's --state-dir, on a host that also runs the job.
#   --backfill  opt-in one-time backfill of unstamped episodes, only for shows with nothing
#               published. With PUBLISH_APPLY unset it only prints the list (show, episode,
#               why, status, files it would push) and changes nothing in the library or the
#               repository; it needs no network or credential. With PUBLISH_APPLY=1 it
#               publishes that list, needs SHOWS to name the show(s) and refuses when it
#               cannot fetch. The scheduled unit invokes the script with no argument.
set -eu

backfill=0
state_dir=""
while [ "$#" -gt 0 ]; do
	case "$1" in
	--backfill)
		backfill=1
		;;
	--state-dir)
		if [ "$#" -lt 2 ] || [ -z "$2" ]; then
			echo "publish: --state-dir needs the submission job's state directory" >&2
			exit 2
		fi
		state_dir=$2
		shift
		;;
	*)
		echo "publish: unknown argument $1" >&2
		exit 2
		;;
	esac
	shift
done

# A real backfill pushes episodes that were never published, so it is never the whole library by default.
if [ "$backfill" = "1" ] && [ "${PUBLISH_APPLY:-}" = "1" ] && [ -z "${SHOWS:-}" ]; then
	echo "publish: --backfill with PUBLISH_APPLY=1 needs SHOWS to name the show(s) — refusing" >&2
	exit 2
fi

APP="${APP_DIR:-/app}"
MEDIA_ROOT="${MEDIA_ROOT:-/media/Anime Library}"
DECISIONS_DIR="${DECISIONS_DIR:-/config/decisions}"
: "${SUBS_REPO:?SUBS_REPO must point at a checkout of the public subtitle repo}"

[ -d "$SUBS_REPO/.git" ] || {
	echo "publish: $SUBS_REPO is not a git checkout — refusing" >&2
	exit 2
}
# cleanup runs from / so git -C still finds the checkout; keep the path absolute.
SUBS_REPO=$(cd "$SUBS_REPO" && pwd)

# git is what publishes, and it is checked HERE rather than at the commit -- the library
# walk takes minutes, and a run that discovers its missing tool at the end has already
# spent them. Without git every command in the commit block is an empty string, so the
# porcelain check reads "nothing changed" and the script exits 0: a silent success that
# publishes nothing, forever. Observed 2026-09-04 on the real deployment.
command -v git >/dev/null 2>&1 || {
	echo "publish: git is not installed in this environment — refusing" >&2
	exit 3
}

failed_file=$(mktemp /tmp/dubtitlerr-publish-failed.XXXXXX)
succeeded_file=$(mktemp /tmp/dubtitlerr-publish-succeeded.XXXXXX)
shows_file=$(mktemp /tmp/dubtitlerr-publish-shows.XXXXXX)
worktree=""
listing=""
cleanup() {
	cd / 2>/dev/null || true
	if [ -n "${worktree:-}" ]; then
		if ! git -C "$SUBS_REPO" worktree remove --force "$worktree" >/dev/null 2>&1; then
			rm -rf -- "$worktree" >/dev/null 2>&1 || true
			# Remove only our own administrative entry; never prune other linked
			# worktrees (their missing directory can be an unmounted drive).
			admin="$SUBS_REPO/.git/worktrees/${worktree##*/}"
			if [ -d "$admin" ]; then
				rm -rf -- "$admin" >/dev/null 2>&1 || true
			fi
		fi
		worktree=""
	fi
	[ -n "${failed_file:-}" ] && rm -f -- "$failed_file"
	[ -n "${succeeded_file:-}" ] && rm -f -- "$succeeded_file"
	[ -n "${shows_file:-}" ] && rm -f -- "$shows_file"
	[ -n "${listing:-}" ] && rm -rf -- "$listing"
	return 0
}
trap cleanup 0
trap 'cleanup; exit 1' HUP INT TERM
: >"$failed_file"
: >"$succeeded_file"

shows="${SHOWS:-}"
if [ -z "$shows" ]; then
	find "$MEDIA_ROOT" -mindepth 1 -maxdepth 1 -type d -printf '%f\n' |
		awk '!/^[.]/ || /[{]tvdb-[0-9]+[}]/' | sort >"$shows_file"
else
	printf '%s\n' "$shows" >"$shows_file"
fi

# Show names become repo-relative paths under subtitles/ and manifest/. Reject anything
# that could escape them (or turn ':(literal)subtitles/..' into the repository root)
# before creating a worktree or touching any path.
valid_show() {
	case "$1" in
	"" | "." | ".." | */* | *\\*) return 1 ;;
	esac
	return 0
}
while IFS= read -r show; do
	[ -n "$show" ] || continue
	if ! valid_show "$show"; then
		echo "publish: invalid show name '$show' — refusing" >&2
		exit 2
	fi
done <"$shows_file"

# The one-time backfill is its own opt-in mode. Its dry run is read-only: no exporter
# write, no README render, no temp sweep and no git config change; the user reads the list
# before any real run (--backfill with PUBLISH_APPLY=1).
#
# "Published" is read from git, not from the checked-out files, which can lag behind: the newer of HEAD
# and the last fetched remote branch. Nothing is fetched.
if [ "$backfill" = "1" ] && [ "${PUBLISH_APPLY:-}" != "1" ]; then
	listing=$(mktemp -d /tmp/dubtitlerr-publish-listing.XXXXXX)
	# safe.directory from a config file of our own: older git ignores it on the command line, and the
	# user's config is not to be written by a dry run.
	git config --file "$listing/.gitconfig" --add safe.directory "$SUBS_REPO"
	subs_git() { HOME="$listing" git -C "$SUBS_REPO" "$@"; }
	base=$(subs_git rev-parse --verify HEAD) || {
		echo "publish: cannot read what $SUBS_REPO holds — refusing" >&2
		exit 2
	}
	tracked=$(subs_git rev-parse --verify --quiet '@{upstream}' || true)
	if [ -n "$tracked" ] && ! subs_git merge-base --is-ancestor "$tracked" "$base"; then
		subs_git merge-base --is-ancestor "$base" "$tracked" || {
			echo "publish: the checkout and its remote branch have diverged — refusing" >&2
			exit 2
		}
		base=$tracked
	fi
	mkdir "$listing/repo"
	if ! subs_git archive -o "$listing/repo.tar" "$base" || ! tar -xf "$listing/repo.tar" -C "$listing/repo"; then
		echo "publish: cannot read $base from $SUBS_REPO — refusing" >&2
		exit 2
	fi
	echo "publish: backfill DRY RUN against $base (not fetched)"
	list_failed=0
	while IFS= read -r show; do
		[ -n "$show" ] || continue
		out=$(python3 "$APP/tools/export_subtitles.py" \
			--backfill-list \
			--show "$show" \
			--media-root "$MEDIA_ROOT" \
			--out "$listing/repo/subtitles" \
			--manifest "$listing/repo/manifest/$show.json" \
			--decisions-dir "$DECISIONS_DIR" </dev/null 2>&1) || {
			echo "publish: FAILED to list backfill for $show — $out" >&2
			list_failed=1
			continue
		}
		printf '%s\n' "$out"
	done <"$shows_file"
	# A list with a show missing must not read as complete.
	exit "$list_failed"
fi

# The lock is flock(2) on the job's own file, held by fd 9 until this shell exits. Everything read
# from the repository below is read under it. The commands that can leave a background git
# maintenance process get 9<&-, so none of them keeps the lock after the run.
if [ -n "$state_dir" ]; then
	command -v flock >/dev/null 2>&1 || {
		echo "publish: flock is not installed, so the job's lock cannot be taken — refusing" >&2
		exit 3
	}
	[ -d "$state_dir" ] || {
		echo "publish: $state_dir is not a directory, so the job's lock cannot be taken — refusing" >&2
		exit 2
	}
	lock_file="$state_dir/job.lock"
	# Read-only is enough to lock, and a file a root container makes must stay open to the job's account.
	[ -e "$lock_file" ] || (umask 0 && : >>"$lock_file")
	exec 9<"$lock_file"
	flock -w 1800 9 || {
		echo "publish: could not take the submission job's lock $lock_file in 30 minutes — refusing" >&2
		exit 5
	}
else
	echo "publish: no --state-dir — not locking against the submission job" >&2
fi

# The checkout is a bind mount into a container that runs as root, so the repository is
# owned by the HOST user and git refuses it as "dubious ownership". That default is right
# in general and wrong here: this mount is precisely the repository we were told to
# publish. Verified on vm102 -- without this line every scheduled run dies at `git status`.
git config --global --add safe.directory "$SUBS_REPO" >/dev/null 2>&1 || true

export_show() {
	if [ "$backfill" = "1" ]; then
		python3 "$APP/tools/export_subtitles.py" --backfill "$@" </dev/null 2>&1
	else
		python3 "$APP/tools/export_subtitles.py" "$@" </dev/null 2>&1
	fi
}

branch=$(git -C "$SUBS_REPO" symbolic-ref --quiet --short HEAD 2>/dev/null || true)
if [ -z "$branch" ]; then
	echo "publish: $SUBS_REPO has no checked-out branch — refusing" >&2
	exit 2
fi
remote=$(git -C "$SUBS_REPO" config --get "branch.$branch.remote" 2>/dev/null || true)
[ -n "$remote" ] || remote=origin
merge_ref=$(git -C "$SUBS_REPO" config --get "branch.$branch.merge" 2>/dev/null || true)
case "$merge_ref" in
refs/heads/*) remote_branch=${merge_ref#refs/heads/} ;;
*) remote_branch=$branch ;;
esac
local_head=$(git -C "$SUBS_REPO" rev-parse --verify HEAD 2>/dev/null || true)
if [ -z "$local_head" ]; then
	echo "publish: $SUBS_REPO has no commits — refusing" >&2
	exit 2
fi

base=$local_head
fetch_rc=0
if [ -n "${GITHUB_PAT:-}" ]; then
	# Same credential helper as push: a repo requiring GITHUB_PAT to fetch must not
	# silently fall back to a stale local HEAD and later reject the push.
	# shellcheck disable=SC2016
	GIT_TERMINAL_PROMPT=0 git -C "$SUBS_REPO" \
		-c credential.helper='!f() { printf "username=%s\npassword=%s\n" "${GITHUB_USER:-x-access-token}" "$GITHUB_PAT"; }; f' \
		fetch -q "$remote" "$remote_branch" </dev/null 9<&- || fetch_rc=$?
else
	GIT_TERMINAL_PROMPT=0 git -C "$SUBS_REPO" \
		fetch -q "$remote" "$remote_branch" </dev/null 9<&- || fetch_rc=$?
fi
if [ "$fetch_rc" -eq 0 ]; then
	remote_tip=$(git -C "$SUBS_REPO" rev-parse --verify FETCH_HEAD 2>/dev/null || true)
	if [ -n "$remote_tip" ] && [ "$remote_tip" != "$local_head" ]; then
		if git -C "$SUBS_REPO" merge-base --is-ancestor "$remote_tip" "$local_head" 2>/dev/null; then
			base=$local_head
		elif git -C "$SUBS_REPO" merge-base --is-ancestor "$local_head" "$remote_tip" 2>/dev/null; then
			base=$remote_tip
		else
			echo "publish: $branch has diverged from $remote/$remote_branch — refusing" >&2
			exit 2
		fi
	fi
elif [ "$backfill" = "1" ]; then
	echo "publish: cannot fetch $remote/$remote_branch, so what is published is unknown — refusing the backfill" >&2
	exit 2
else
	echo "publish: could not fetch $remote/$remote_branch — basing on local $branch" >&2
fi

worktree=$(mktemp -d /tmp/dubtitlerr-publish-worktree.XXXXXX)
if ! git -C "$SUBS_REPO" worktree add -q --detach "$worktree" "$base"; then
	echo "publish: cannot create temporary worktree in $worktree — refusing" >&2
	exit 4
fi

# Roll back publisher-owned paths inside the temporary worktree only. The argument is a
# worktree-relative pathspec; the user's checkout is never touched.
restore_worktree_paths() {
	for rel in "$@"; do
		if git -C "$worktree" cat-file -e "HEAD:$rel" 2>/dev/null; then
			git -C "$worktree" checkout -q HEAD -- ":(literal)$rel" || return 1
		fi
		git -C "$worktree" clean -fdxq -- ":(literal)$rel" >/dev/null 2>&1 || return 1
	done
	return 0
}

while IFS= read -r show; do
	[ -n "$show" ] || continue
	if ! out=$(export_show \
		--show "$show" \
		--media-root "$MEDIA_ROOT" \
		--out "$worktree/subtitles" \
		--manifest "$worktree/manifest/$show.json" \
		--decisions-dir "$DECISIONS_DIR" </dev/null 2>&1); then
		# One unreadable show must not abandon the rest of the library, but the
		# failed show must never be published: roll its publisher-owned paths back to
		# the worktree's HEAD before anything else runs, and record it for the exit
		# status.
		echo "publish: FAILED for $show — $out" >&2
		if ! restore_worktree_paths "subtitles/$show" "manifest/$show.json"; then
			echo "publish: cannot restore publisher-owned paths for failed show $show — refusing to commit anything" >&2
			exit 4
		fi
		printf '%s\n' "$show" >>"$failed_file"
		continue
	fi
	echo "$show: $(printf '%s\n' "$out" | tail -1)"
	# Warnings (a missing or unreadable decision store) and skipped-episode errors must
	# show up in the publish log even on a successful run; tail -1 would drop them.
	printf '%s\n' "$out" | while IFS= read -r line; do
		case "$line" in
		*"warning:"* | export:*) echo "$show: $line" ;;
		esac
	done
	printf '%s\n' "$show" >>"$succeeded_file"
done <"$shows_file"

publish_failed=0
if [ -s "$failed_file" ]; then
	publish_failed=1
fi

# A backfill that exported nothing changes nothing, a lagging README table included.
if [ "$backfill" = "1" ] && [ -z "$(git -C "$worktree" status --porcelain -- subtitles manifest)" ]; then
	echo "publish: nothing changed — no commit"
	exit "$publish_failed"
fi

# The README's shows table is generated from the manifests in the worktree. Every failed
# show was restored to the worktree HEAD above, so its manifest (and the table) still
# describe what the remote actually carries. Non-fatal: a stale table must never block
# publishing the subtitles. A README without the <!-- shows-table:start/end --> markers is
# left untouched.
readme_ok=0
if python3 "$APP/tools/render_readme_table.py" \
	--manifest-dir "$worktree/manifest" \
	--readme "$worktree/README.md" </dev/null; then
	readme_ok=1
else
	echo "publish: README table not updated" >&2
fi

cd "$worktree"

# Guard right before staging: a killed show export or README write can leave one of our
# temp files behind, and the publish step must never commit it. Remove only the names our
# writers produce; unrelated files (including unrelated .tmp files) are left on disk.
find . -path './.git' -prune -o -type f \( \
	-name '.dubtitlerr-extract-*.ass' -o \
	-name '*.ass.xz.tmp' -o \
	-name '.*.ass.xz.*.tmp' -o \
	-name '.*.srt.*.tmp' -o \
	-name '.*.json.*.tmp' -o \
	-name '.README.md.*.tmp' -o \
	-name 'README.md.*.tmp' \
	\) -exec rm -f -- {} +

if [ -z "$(git status --porcelain)" ]; then
	echo "publish: nothing changed — no commit"
	exit "$publish_failed"
fi

# Stage only the publisher-owned paths of shows that succeeded this run, plus the README
# if its writer succeeded. This worktree's index starts clean and is only ever touched by
# this run, so no pre-existing staged file can ride along.
if [ "$readme_ok" -eq 1 ] && { [ -e README.md ] || git cat-file -e "HEAD:README.md" 2>/dev/null; }; then
	git add -A -- ":(literal)README.md" || {
		echo "publish: cannot stage README.md" >&2
		exit 4
	}
fi
while IFS= read -r show; do
	[ -n "$show" ] || continue
	for rel in "subtitles/$show" "manifest/$show.json"; do
		if [ -e "$rel" ] || git cat-file -e "HEAD:$rel" 2>/dev/null; then
			git add -A -- ":(literal)$rel" || {
				echo "publish: cannot stage $rel" >&2
				exit 4
			}
		fi
	done
done <"$succeeded_file"

n=$(git diff --cached --name-only | wc -l)
if [ "$n" -eq 0 ]; then
	echo "publish: nothing changed — no commit"
	exit "$publish_failed"
fi
if [ "${PUBLISH_APPLY:-}" != "1" ]; then
	echo "publish: DRY RUN — $n file(s) would be committed and pushed"
	git diff --cached --stat | tail -20
	exit "$publish_failed"
fi

git -c user.name="dubtitlerr" -c user.email="dubtitlerr@localhost" \
	commit -q -m "subtitles: sync $(date -u +%Y-%m-%dT%H:%MZ) ($n file(s))" 9<&-

# GITHUB_PAT, when the deployment supplies one, is read by a credential helper straight
# from the environment. It is never written into the checkout's remote URL (which would
# leave the token in .git/config on disk) and never passed as an argument (which would put
# it in `ps` output for every user on the box). Without it, `git push` uses whatever
# credentials the environment already has -- an ssh remote, a helper, a mounted netrc.
if [ -n "${GITHUB_PAT:-}" ]; then
	# shellcheck disable=SC2016
	git -c credential.helper='!f() { printf "username=%s\npassword=%s\n" "${GITHUB_USER:-x-access-token}" "$GITHUB_PAT"; }; f' \
		push -q "$remote" "HEAD:refs/heads/$remote_branch" 9<&-
else
	git push -q "$remote" "HEAD:refs/heads/$remote_branch" 9<&-
fi
echo "publish: pushed $n file(s) to $remote/$remote_branch"
cleanup
exit "$publish_failed"
