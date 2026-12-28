# fix(publisher): a failed or blind export must never damage the published repository

Status: open
Created: 2026-12-28
Type: code
Review: full
Route: none
Assigned: coder (dubtitlerr-coder), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Reason: two critical audit findings, confirmed by two further model families.
Owns: tools/export_subtitles.py, tools/publish_subtitles.sh, tests/, docs/, changelog.d/, this file (Result only)
Checkout: /home/xena/work/dubtitlerr/DubTitlerr-publisher (worktree, branch `fix/publisher-data-safety`, from origin/main)

## Description

Read the repo AGENTS.md first. Audit items 3 and 4, with the verifiers' additions: rows 3 and 4 in `/home/xena/work/dubtitlerr/.team/notes/audit-20261228.md`, their verdicts in `audit-verify-reviewer.md` (and item D) and `audit-verify-critic.md`.
1. A show whose export failed must not be published: per-episode errors become skips, a file is never replaced without the manifest matching it, and the publish script does not stage a failed show.
2. A missing or unreadable decision store must not relabel anything; review status is recomputed only from a store that loaded, a `reviewed` entry is never lowered, and the warning is visible in the publish log on successful runs too.

Tests first, with invented data. Do not run the publisher against the real subtitles repository. Before finishing, run `procoder format` on this task file via a temp file, confirm `procoder check` shows 0 unformatted, and commit.

## Acceptance criteria

- [ ] A failing episode leaves published files and manifest consistent, and a failed show is not committed, with tests.
- [ ] A missing, corrupt or unreadable store downgrades nothing and the warning reaches the publish log, with tests; a `reviewed` entry is never lowered.
- [ ] `procoder check` and the Python suite pass.

## Evidence
