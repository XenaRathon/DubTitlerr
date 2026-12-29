# fix(tools): delivery and recovery tools must not lose or strand files (#373 #388 #389 #399)

Status: open
Created: 2026-12-28
Type: code
Review: full
Route: none
Assigned: coder (dubtitlerr-coder5), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Reason: audit fixes wanted before 0.6.0.
Owns: mux.py, tools/ (not publish_subtitles.sh or export_subtitles.py), recover_dub_srt.py, recreate_srt.py, reclaim_orphans.py, review_requests.py, tests/, changelog.d/, docs/wiki/, this file (Result only)
Checkout: /home/xena/work/dubtitlerr/DubTitlerr-delivery (worktree, from origin/main)

## Description

Read the repo AGENTS.md first. Fix GitHub issues #373, #388, #389 and #399 on XenaRathon/DubTitlerr. The details are the matching rows of `/home/xena/work/dubtitlerr/.team/notes/audit-20261228.md` and the two checks beside it (`audit-verify-reviewer.md`, `audit-verify-critic.md`), which correct some rows. No existing video or subtitle is overwritten or removed without a backup or an explicit flag. Other open branches own `review_server.py`, `review_apply.py`, `repair.py`, `generate.py`, `glossary*.py` and `web/`: escalate in Result if a fix needs them. Tests first, invented names. Write everything under Result; leave the Evidence section empty and tick no boxes. Commit; if the commit hook times out leave it staged and say so, never --no-verify.

## Acceptance criteria

- [ ] Each listed issue is fixed with a test that failed before.
- [ ] Result says for each what changed and whether already processed episodes are affected; no version is bumped.
- [ ] `procoder check` and the Python suite pass.

## Evidence
