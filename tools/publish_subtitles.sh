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
# Env:
#   SUBS_REPO      checkout of the public subtitle repo (required)
#   MEDIA_ROOT     library root (default /media/Anime Library)
#   DECISIONS_DIR  decision stores, for the reviewed/unreviewed status field
#   SHOWS          newline- or space-separated show directory names (default: all)
#   PUBLISH_APPLY  set to 1 to commit and push; unset = dry run
#
# Usage: publish_subtitles.sh [--backfill]
#   --backfill  opt-in one-time backfill of unstamped episodes. With PUBLISH_APPLY unset
#               it only prints the list (show, episode, why, status it would get) and
#               changes nothing on disk or in git; with PUBLISH_APPLY=1 it publishes that
#               list. The scheduled unit invokes the script with no argument.
set -eu

backfill=0
while [ "$#" -gt 0 ]; do
	case "$1" in
	--backfill)
		backfill=1
		;;
	*)
		echo "publish: unknown argument $1" >&2
		exit 2
		;;
	esac
	shift
done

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

shows="${SHOWS:-}"
if [ -z "$shows" ]; then
	shows=$(find "$MEDIA_ROOT" -mindepth 1 -maxdepth 1 -type d -printf '%f\n' | sort)
fi

# The one-time backfill is its own opt-in mode. Its dry run is read-only: no exporter
# write, no README render, no temp sweep and no git config change; the user reads the list
# before any real run (--backfill with PUBLISH_APPLY=1).
if [ "$backfill" = "1" ] && [ "${PUBLISH_APPLY:-}" != "1" ]; then
	echo "$shows" | while IFS= read -r show; do
		[ -n "$show" ] || continue
		out=$(python3 "$APP/tools/export_subtitles.py" \
			--backfill-list \
			--show "$show" \
			--media-root "$MEDIA_ROOT" \
			--out "$SUBS_REPO/subtitles" \
			--manifest "$SUBS_REPO/manifest/$show.json" \
			--decisions-dir "$DECISIONS_DIR" </dev/null 2>&1) || {
			echo "publish: FAILED to list backfill for $show — $out" >&2
			continue
		}
		printf '%s\n' "$out"
	done
	exit 0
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

echo "$shows" | while IFS= read -r show; do
	[ -n "$show" ] || continue
	out=$(export_show \
		--show "$show" \
		--media-root "$MEDIA_ROOT" \
		--out "$SUBS_REPO/subtitles" \
		--manifest "$SUBS_REPO/manifest/$show.json" \
		--decisions-dir "$DECISIONS_DIR" </dev/null 2>&1) || {
		# One unreadable show must not abandon the rest of the library.
		echo "publish: FAILED for $show — $out" >&2
		continue
	}
	echo "$show: $(echo "$out" | tail -1)"
done

# The README's shows table is generated from the manifests just written. Non-fatal: a stale
# table must never block publishing the subtitles themselves. A README without the
# <!-- shows-table:start/end --> markers is left untouched by the tool.
python3 "$APP/tools/render_readme_table.py" \
	--manifest-dir "$SUBS_REPO/manifest" \
	--readme "$SUBS_REPO/README.md" </dev/null || echo "publish: README table not updated" >&2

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
	exit 0
fi

# Defense in depth: never stage a temp file even if its name was not swept above.
git add -A -- . \
	':(exclude,glob)*.tmp' \
	':(exclude,glob)**/*.tmp' \
	':(exclude,glob)*.dubtitlerr-extract-*' \
	':(exclude,glob)**/.dubtitlerr-extract-*'
n=$(git diff --cached --name-only | wc -l)
if [ "$n" -eq 0 ]; then
	echo "publish: nothing changed — no commit"
	exit 0
fi
if [ "${PUBLISH_APPLY:-}" != "1" ]; then
	echo "publish: DRY RUN — $n file(s) would be committed and pushed"
	git diff --cached --stat | tail -20
	git reset -q
	exit 0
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
