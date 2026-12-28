# fix: distant repeats must not merge into one card, and a dash change must not drop or double words

Status: open
Created: 2026-12-28
Type: code
Review: full
Route: none
Assigned: coder (dubtitlerr-coder), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Reason: both damage subtitles on every run, and a later fix does not repair episodes already made.
Owns: hallucination.py, punctuation.py, tests/, changelog.d/, this file (Result only)
Checkout: /home/xena/work/dubtitlerr/DubTitlerr-cards (worktree, branch `fix/collapse-and-dashes`, from origin/main)

## Description

Read the repo AGENTS.md first. Audit items 15 and 18, both reproduced by a second model: see those rows in `/home/xena/work/dubtitlerr/.team/notes/audit-20261228.md` and `audit-verify-critic.md`.
1. `hallucination.py` around 200-218 (`collapse_runs`): identical consecutive cards are merged with no check on the time between them, so the same short line said at 10 s and 130 s can become one two-minute card. Merge only what is a real repetition loop; choose the gap rule from how the loop hallucinations it exists for actually look, and say why.
2. `punctuation.py` around 142-161 and 243-259: adding or removing a dash changes the token count and words are dropped or doubled. Every input word must come out exactly once, in order.

Tests first, with invented lines. Say whether already processed episodes are affected and whether a TEXT_VERSION bump would be needed to redo them, but do NOT bump it: a bump would reprocess the whole library while its storage is failing. Before finishing, run `procoder format` on this task file via a temp file, confirm `procoder check` shows 0 unformatted, and commit.

## Acceptance criteria

- [ ] Identical cards far apart stay separate, a real repetition loop still collapses, each with a test.
- [ ] A dash added or removed never drops, doubles or reorders a word, shown over many inputs.
- [ ] Result states the effect on existing episodes; no version is bumped.
- [ ] `procoder check` and the Python suite pass.

## Evidence
