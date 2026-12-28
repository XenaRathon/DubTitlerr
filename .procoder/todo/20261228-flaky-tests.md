# fix(tests): flaky state-migrate and SIGTERM tests (#343, #340)

Status: open
Created: 2026-12-28
Type: code
Review: single
Route: none
Assigned: coder (dubtitlerr-coder2), reviewer: (dubtitlerr-reviewer)
Reason: they have failed CI on unrelated pull requests.
Owns: tests/, state_store.py (only if the flake is a real bug there), changelog.d/, this file (Result only)
Checkout: /home/xena/work/dubtitlerr/DubTitlerr-flaky (worktree, branch `fix/flaky-tests`, from origin/main)

## Description

Read the repo AGENTS.md first, then issues #343 and #340. Two tests in `tests/test_state_store_migrate.py` have failed with `JSONDecodeError` on empty output (3.13 and 3.10), and `tests/test_review_sigterm.py::test_a_write_in_flight_at_sigterm_finishes_its_files` failed once. Find why the output can be empty (stderr and the exit code of the subprocess are the first things to surface) and whether it is a test fault or a real defect. Fix the cause; do not add retries or skips. Stress the tests under load to show the failure and the fix (for example many repetitions, in parallel).

Before finishing, run `procoder format` on this task file via a temp file, confirm `procoder check` shows 0 unformatted, and commit.

## Acceptance criteria

- [ ] The cause of each flake is stated with evidence, or said to be not reproduced, with what was tried.
- [ ] Fixed causes have no retry or skip, and the tests pass repeatedly under load.

## Evidence
