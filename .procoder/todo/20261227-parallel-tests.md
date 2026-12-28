# chore: trial parallel tests so the commit gate finishes under 120 s

Status: open
Created: 2026-12-27
Type: code
Review: single
Route: liaison
Assigned: coder (dubtitlerr-coder2), reviewer: (dubtitlerr-reviewer)
Reason: user decision 2026-12-27; the commit hook gives `procoder check` 120 s (hardcoded) and it takes about 374 s here.
Owns: pyproject.toml, uv.lock, conftest.py, tests/, .procoder/config.toml, changelog.d/, this file (Result only)
Checkout: /home/xena/work/dubtitlerr/DubTitlerr-xdist (worktree, branch `chore/parallel-tests`, from origin/main)

## Description

Read the repo AGENTS.md first. Trial parallel test runs with pytest-xdist (this machine has 16 cores). Keep the change only if a full `procoder check` then finishes under 120 s with the same test results as before (same passed, failed and skipped tests).

Constraint found by the lead: CI (`.github/workflows/ci.yml:38`) runs `pip install pytest pysubs2 jellyfish`, not the dev extras, and the team cannot edit workflow files. So `-n` must not go into `addopts`, and plain `pytest` with xdist absent must keep working exactly as now. Turn parallelism on only where xdist is installed (for example from `conftest.py`, or in procoder's own test command if it has a setting for that). Add pytest-xdist to the dev extras and the lock file.

procoder was updated from 3.9.1 to 3.15.0 on this machine on 2026-12-27, during this task: time before and after on 3.15.0 only, state `procoder --version`, and redo any baseline taken earlier or across the swap. First time the full `procoder check` before changing anything, and say how much of it is the test run and how much the rest. Time before and after on an otherwise quiet machine if you can, and note the load if you cannot (other seats run tests here). Run the parallel suite three times: a test that fails only in parallel is a finding, fix it in the test if it shares state, never by skipping it. The repo is shared through several worktrees' symlinked `.venv`: install xdist into the venv only if the rest of the suite behaves the same without opting in, and say what you installed.

`pytest` without xdist must be shown passing the way CI runs it (`-p no:xdist` is an acceptable stand-in).

Before finishing, run `procoder format` on this task file via a temp file, then confirm `procoder check` shows 0 unformatted. If `git commit` is refused by the gate time limit, leave the changes staged and say so.

## Acceptance criteria

- [ ] Before and after times of a full `procoder check`, with the commands and the split between tests and the rest.
- [ ] Same test results with and without parallelism across three parallel runs.
- [ ] Without xdist the suite runs as it does in CI today.
- [ ] If `procoder check` is under 120 s the change is staged with the dev extra and a changelog fragment; if not, no code change is kept and Result says what dominates.

## Evidence
