# fix: a deleted sidecar subtitle is made again (#280)

Status: open
Created: 2026-12-27
Type: code
Review: full
Route: none
Assigned: coder2 (code-coder2), reviewer: (code-critic), critic: (code-critic2)
Reason: approved overnight run (user 2026-12-26).
Owns: generate.py, merge_pass.sh and the delivery code they call, their tests, docs, changelog.d/, this file (Result only)
Checkout: /home/xena/work/code/DubTitlerr-sidecar (worktree, branch `fix/deleted-sidecar`)

## Description

Read the repo AGENTS.md first. Issue #280 (https://github.com/XenaRathon/DubTitlerr/issues/280): found by code reading, not reproduced. Write a failing test first; if it does not reproduce, change nothing and show why. Re-deliver only from data already stored for the episode: never start a transcription or a model call because a file is missing, and never for more than the episodes whose sidecar is gone. Under Result, say what a user who deleted a subtitle on purpose would see.

## Acceptance criteria

- [ ] A test that fails on main shows a deleted sidecar is delivered again in sidecar mode.
- [ ] No transcription or model call is triggered by it, and mux mode is unchanged (tests).
- [ ] A `changelog.d/` fragment is added and `procoder check` and the tests of the touched files pass.

## Evidence

## Result
