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
# ROLLBACK is git's: a failed show's publisher-owned paths (its subtitles/<show> folder and
# manifest/<show>.json) are restored from HEAD immediately, and any leftover dirty paths
# from an earlier failed run are restored at run start. Only publisher-owned paths are
# touched; the rest of the checkout is never reset.
#
# Env:
#   SUBS_REPO      checkout of the public subtitle repo (required)
#   MEDIA_ROOT     library root (default /media/Anime Library)
#   DECISIONS_DIR  decision stores, for the reviewed/unreviewed status field
#   SHOWS          newline- or space-separated show directory names (default: all)
#   PUBLISH_APPLY  set to 1 to commit and push; unset = dry run
set -eu

APP="${APP_DIR:-/app}"
MEDIA_ROOT="${MEDIA_ROOT:-/media/Anime Library}"
DECISIONS_DIR="${DECISIONS_DIR:-/config/decisions}"
: "${SUBS_REPO:?SUBS_REPO must point at a checkout of the public subtitle repo}"

[ -d "$SUBS_REPO/.git" ] || {
	echo "publish: $SUBS_REPO is not a git checkout — refusing" >&2
	exit 2
}

# git is what publishes, and it is checked HERE rather than at the commit -- the library
# walk takes minutes, and a run that discovers its missing tool at the end has already
# spent them. Without git every command in the commit block is an empty string, so the
# porcelain check reads "nothing changed" and the script exits 0: a silent success that
# publishes nothing, forever. Observed 2026-09-04 on the real deployment.
command -v git >/dev/null 2>&1 || {
	echo "publish: git is not installed in this environment — refusing" >&2
	exit 3
}

# The checkout is a bind mount into a container that runs as root, so the repository is
# owned by the HOST user and git refuses it as "dubious ownership". That default is right
# in general and wrong here: this mount is precisely the repository we were told to
# publish. Verified on vm102 -- without this line every scheduled run dies at `git status`.
git config --global --add safe.directory "$SUBS_REPO" >/dev/null 2>&1 || true

# Restore publisher-owned paths from HEAD and remove untracked files under them. The
# argument is a repo-relative pathspec; only those paths are touched, never the whole tree.
restore_publisher_paths() {
	for rel in "$@"; do
		if git -C "$SUBS_REPO" cat-file -e "HEAD:$rel" 2>/dev/null; then
			git -C "$SUBS_REPO" checkout -q HEAD -- ":(literal)$rel" || return 1
		fi
		git -C "$SUBS_REPO" clean -fdxq -- ":(literal)$rel" >/dev/null 2>&1 || return 1
	done
	return 0
}

# A left-over dirty show path from a killed or failed earlier run must not be published by
# a later run that omits that show (for example a targeted SHOWS rerun). Restore only the
# publisher-owned trees/files before doing any work; refuse the run if that cannot be done.
if ! restore_publisher_paths subtitles manifest README.md; then
	echo "publish: refusing: cannot restore publisher-owned leftovers from HEAD" >&2
	exit 4
fi

failed_file=$(mktemp /tmp/dubtitlerr-publish-failed.XXXXXX)
succeeded_file=$(mktemp /tmp/dubtitlerr-publish-succeeded.XXXXXX)
shows_file=$(mktemp /tmp/dubtitlerr-publish-shows.XXXXXX)
trap 'rm -f "$failed_file" "$succeeded_file" "$shows_file"' 0
: >"$failed_file"
: >"$succeeded_file"

shows="${SHOWS:-}"
if [ -z "$shows" ]; then
	find "$MEDIA_ROOT" -mindepth 1 -maxdepth 1 -type d -printf '%f\n' | sort >"$shows_file"
else
	printf '%s\n' "$shows" >"$shows_file"
fi

while IFS= read -r show; do
	[ -n "$show" ] || continue
	if ! out=$(python3 "$APP/tools/export_subtitles.py" \
		--show "$show" \
		--media-root "$MEDIA_ROOT" \
		--out "$SUBS_REPO/subtitles" \
		--manifest "$SUBS_REPO/manifest/$show.json" \
		--decisions-dir "$DECISIONS_DIR" </dev/null 2>&1); then
		# One unreadable show must not abandon the rest of the library, but the
		# failed show must never be published: roll its publisher-owned paths back to
		# HEAD before anything else runs, and record it for the final exit status.
		echo "publish: FAILED for $show — $out" >&2
		if ! restore_publisher_paths "subtitles/$show" "manifest/$show.json"; then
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

# The README's shows table is generated from the manifests on disk. Every failed show was
# restored to HEAD above, so its manifest (and the table) still describe what the remote
# actually carries. Non-fatal: a stale table must never block publishing the subtitles.
# A README without the <!-- shows-table:start/end --> markers is left untouched.
readme_ok=0
if python3 "$APP/tools/render_readme_table.py" \
	--manifest-dir "$SUBS_REPO/manifest" \
	--readme "$SUBS_REPO/README.md" </dev/null; then
	readme_ok=1
else
	echo "publish: README table not updated" >&2
fi

cd "$SUBS_REPO"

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
# if its writer succeeded. Never git add -A: dirty leftovers or unrelated checkout edits
# must not ride along, and a failed show's paths are excluded even if something survived.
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
	if [ "$readme_ok" -eq 1 ]; then
		git reset -q -- ":(literal)README.md" 2>/dev/null || true
	fi
	while IFS= read -r show; do
		[ -n "$show" ] || continue
		git reset -q -- ":(literal)subtitles/$show" ":(literal)manifest/$show.json" 2>/dev/null || true
	done <"$succeeded_file"
	exit "$publish_failed"
fi

git -c user.name="dubtitlerr" -c user.email="dubtitlerr@localhost" \
	commit -q -m "subtitles: sync $(date -u +%Y-%m-%dT%H:%MZ) ($n file(s))"

# GITHUB_PAT, when the deployment supplies one, is read by a credential helper straight
# from the environment. It is never written into the checkout's remote URL (which would
# leave the token in .git/config on disk) and never passed as an argument (which would put
# it in `ps` output for every user on the box). Without it, `git push` uses whatever
# credentials the environment already has -- an ssh remote, a helper, a mounted netrc.
if [ -n "${GITHUB_PAT:-}" ]; then
	# shellcheck disable=SC2016
	git -c credential.helper='!f() { printf "username=%s\npassword=%s\n" "${GITHUB_USER:-x-access-token}" "$GITHUB_PAT"; }; f' push -q
else
	git push -q
fi
echo "publish: pushed $n file(s)"
exit "$publish_failed"
