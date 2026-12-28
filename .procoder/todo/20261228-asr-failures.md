# fix(asr): failure classing, hosted re-billing, lastrun word counts (#371 #372 #404)

Status: open
Created: 2026-12-28
Type: code
Review: full
Route: none
Assigned: coder (dubtitlerr-coder), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Reason: audit fixes wanted before 0.6.0.
Owns: generate.py, asr_*.py, tests/, changelog.d/, docs/wiki/, this file (Result only)
Checkout: /home/xena/work/dubtitlerr/DubTitlerr-asrfail (worktree, from origin/main)

## Description

Read the repo AGENTS.md first. Fix GitHub issues #371, #372 and #404 on XenaRathon/DubTitlerr. The details are the matching rows of `/home/xena/work/dubtitlerr/.team/notes/audit-20261228.md` and the two checks beside it (`audit-verify-reviewer.md`, `audit-verify-critic.md`), which correct some rows. #420 lists leftovers in the same code; leave them unless a fix touches the same lines. Tests first, no real provider calls. Do not delete or weaken existing tests. Commit messages may say "Fixes #N". Before finishing, run `procoder format` on this task file via a temp file, confirm `procoder check` shows 0 unformatted, and commit.

## Acceptance criteria

- [ ] Each listed issue is fixed with a test that failed before.
- [ ] Result says for each what changed and whether already processed episodes are affected; no version is bumped.
- [ ] `procoder check` and the Python suite pass.

## Evidence
