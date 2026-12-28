# fix(glossary): verify must not trust a dead model or an invented spelling (#383 #384 #396)

Status: open
Created: 2026-12-28
Type: code
Review: full
Route: none
Assigned: coder (dubtitlerr-coder2), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Reason: audit fixes wanted before 0.6.0.
Owns: glossary_verify.py, tests/, changelog.d/, this file (Result only)
Checkout: /home/xena/work/dubtitlerr/DubTitlerr-verify (worktree, from origin/main)

## Description

Read the repo AGENTS.md first. Fix audit items 31 (#383, names marked verified while the model server is down), 32 (#384, text that was not a wiki candidate is auto-written, with raw disambiguators) and 45 (#396, one failed alias request disables alias ranking for 30 days). The details are the matching rows of `/home/xena/work/dubtitlerr/.team/notes/audit-20261228.md` and the two checks beside it (`audit-verify-reviewer.md`, `audit-verify-critic.md`), which correct some rows. Tests first, with invented names and lines. Commit messages may say "Fixes #N". Before finishing, run `procoder format` on this task file via a temp file, confirm `procoder check` shows 0 unformatted, and commit.

## Acceptance criteria

- [ ] Each listed issue is fixed with a test that failed before.
- [ ] Result says for each what changed and whether already processed episodes or existing glossaries are affected; no version is bumped.
- [ ] `procoder check` and the Python suite pass.

## Evidence
