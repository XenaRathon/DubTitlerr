# fix: one card that cannot be retimed must not poison the whole episode (#344)

Status: open
Created: 2026-12-28
Type: code
Review: full
Route: liaison
Assigned: coder (dubtitlerr-coder3), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Reason: seen in last night's run; an affected episode gets no subtitle at all.
Owns: generate.py and the module that raises the error, their tests, changelog.d/, this file (Result only)
Checkout: /home/xena/work/dubtitlerr/DubTitlerr-cascade (worktree, branch `fix/cascade-infeasible`, from origin/main)

## Description

Read the repo AGENTS.md first. The error: `cascade infeasible at card N: Xs of a Ys steal will not fit before Zs -- no subtitle written, episode poisoned`. The failing episode's marker, words and QC files are in `/home/xena/work/dubtitlerr/.team/notes/zombie-s01e02/`. They hold real dialogue: read them to reproduce, and keep every line out of the repo, tests and this file; write tests with invented lines.

Find why one steal grows to seconds and cannot fit. Fix the cause if it is a bug. Where a card truly cannot be retimed, degrade that card only (keep the episode, keep timing order and no overlaps), and log it and record it in QC, instead of writing no subtitle. Say whether existing outputs change (and so whether a version bump is needed) and whether an episode already marked `.fail` is retried. Test first: a failing test that reproduces the poisoning.

Before finishing, run `procoder format` on this task file via a temp file, confirm `procoder check` shows 0 unformatted, and commit.

## Acceptance criteria

- [ ] A test with invented words reproduces the poisoning before the fix and passes after it.
- [ ] A card that cannot be retimed is degraded alone, with a logged warning and a QC record; the other cards are unchanged and do not overlap.
- [ ] The saved failing episode produces a subtitle from its words file (checked, not committed).
- [ ] `procoder check` and the Python suite pass.

## Evidence
