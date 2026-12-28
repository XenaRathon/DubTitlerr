# fix: transcription must not lose a working subtitle or take the wrong transcript (#369 #368 #394)

Status: open
Created: 2026-12-28
Type: code
Review: full
Route: none
Assigned: coder (dubtitlerr-coder), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Reason: audit fixes wanted before 0.6.0.
Owns: generate.py, tests/, changelog.d/, this file (Result only)
Checkout: /home/xena/work/dubtitlerr/DubTitlerr-transcribe (worktree, from origin/main)

## Description

Read the repo AGENTS.md first. Fix audit items 17 (#369, do this first: re-transcription removes the working subtitle before a replacement exists), 16 (#368, a video replaced during transcription gets the old transcript) and 43 (#394, a file with no English audio loads the speech model on every sweep). The details are the matching rows of `/home/xena/work/dubtitlerr/.team/notes/audit-20261228.md` and the two checks beside it (`audit-verify-reviewer.md`, `audit-verify-critic.md`), which correct some rows. Tests first, with invented names and lines. Commit messages may say "Fixes #N". Before finishing, run `procoder format` on this task file via a temp file, confirm `procoder check` shows 0 unformatted, and commit.

## Acceptance criteria

- [ ] Each listed issue is fixed with a test that failed before.
- [ ] Result says for each what changed and whether already processed episodes or existing glossaries are affected; no version is bumped.
- [ ] `procoder check` and the Python suite pass.

## Evidence
