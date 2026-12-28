# fix(tools): state export and requeue tools must not destroy work (#386 #387 #398)

Status: open
Created: 2026-12-28
Type: code
Review: full
Route: none
Assigned: coder (dubtitlerr-coder3), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Reason: audit fixes wanted before 0.6.0.
Owns: state_store.py, tools/reopen_for_signs.py, tools/reapply_glossary.py, reopen_for_signs.py, reapply_glossary.py, tests/, changelog.d/, docs/wiki/, this file (Result only)
Checkout: /home/xena/work/dubtitlerr/DubTitlerr-statetools (worktree, from origin/main)

## Description

Read the repo AGENTS.md first. Fix GitHub issues #386, #387 and #398 on XenaRathon/DubTitlerr. The details are the matching rows of `/home/xena/work/dubtitlerr/.team/notes/audit-20261228.md` and the two checks beside it (`audit-verify-reviewer.md`, `audit-verify-critic.md`), which correct some rows. A hand-edited subtitle is never deleted or overwritten without an explicit flag. Do not edit `tools/publish_subtitles.sh`, `tools/export_subtitles.py`, `review_server.py`, `review_apply.py`, `decisions.py` or `repair.py` (other branches own them); escalate in Result if a fix needs them. Tests first, with invented names and lines. Commit messages may say "Fixes #N". Before finishing, run `procoder format` on this task file via a temp file, confirm `procoder check` shows 0 unformatted, and commit.

## Acceptance criteria

- [ ] Each listed issue is fixed with a test that failed before.
- [ ] Result says for each what changed and whether existing state or subtitles are affected; no version is bumped.
- [ ] `procoder check` and the Python suite pass.

## Evidence
