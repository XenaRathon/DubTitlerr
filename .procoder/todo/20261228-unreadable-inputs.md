# fix: an unreadable glossary or a failed probe must not be treated as empty

Status: open
Created: 2026-12-28
Type: code
Review: full
Route: none
Assigned: coder (dubtitlerr-coder2), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Reason: both lose data or output silently on unattended runs; slow storage on the live library makes the second likely.
Owns: mine_glossary.py, common.py, dub_signs_merge.py, tests/, changelog.d/, this file (Result only)
Checkout: /home/xena/work/dubtitlerr/DubTitlerr-unreadable (worktree, branch `fix/unreadable-inputs`, from origin/main)

## Description

Read the repo AGENTS.md first. Two faults:
1. `mine_glossary.py` (around line 361): when an existing glossary file fails to load it prints "bad glossary, starting fresh" and later writes over it. It must leave the file alone, log why, and skip mining that show. A missing file is still a new glossary. Check the other writers of glossary files for the same pattern and fix the ones inside Owns; report the rest.
2. A failed or timed-out ffprobe/ffmpeg is recorded as "no signs" (`common.py` around 1437-1459 and 1758-1771, `dub_signs_merge.py` around 745-780 and 986-991), so the episode ships without signs and is never retried. Tell a probe failure from an empty track list; a failure must not be recorded as done.

Tests first, with invented data. Say what happens to episodes already recorded as "no signs". Before finishing, run `procoder format` on this task file via a temp file, confirm `procoder check` shows 0 unformatted, and commit.

## Acceptance criteria

- [ ] An existing glossary that fails to load is never overwritten, with a test (including a temporarily unreadable file).
- [ ] A probe or extraction failure is not recorded as "no signs" and is retried later, with tests for failure and for a genuinely empty result.
- [ ] `procoder check` and the Python suite pass.

## Evidence
