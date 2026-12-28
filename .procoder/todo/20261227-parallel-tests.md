# chore: trial parallel tests so the commit gate finishes under 120 s

Status: closed 2026-12-28
Created: 2026-12-27
Type: code
Review: single
Route: none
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

- [x] Before and after times of a full `procoder check`, with the commands and the split between tests and the rest.
- [x] Same test results with and without parallelism across three parallel runs.
- [x] Without xdist the suite runs as it does in CI today.
- [x] If `procoder check` is under 120 s the change is staged with the dev extra and a changelog fragment; if not, no code change is kept and Result says what dominates.

## Evidence

<!-- close-gate:begin sha256=17d977811c6e79780232e50cd5adf959fa755c0f7e9a134ce17c7af2eb860ab2 -->

Head: 165fdb9bc440aaf899377553390f2a23acef88e3
Criteria sha256: 7cc1a873527479ea197f88908464b4307905723f60806d77d0a6ef6fa81b6cbb

- reviewer: dubtitlerr-reviewer; review_sha 297322468c5188f1dc9299788e71de6fa7b0a57d; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261227-parallel-tests/reviewer-2973224.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52204374303/job/161433354160 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52204374303/job/161433353838 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52204374303/job/161433354134 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/161433656881                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52204378031/job/161433361653 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52204378031/job/161433362038 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52204378031/job/161433362001 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52204378031/job/161433362148 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52204378031/job/161433362080 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52204378031/job/161433361989 |

<!-- close-gate:end -->

## Result

### What changed

- `pyproject.toml`: added `pytest-xdist` to the `dev` optional dependencies; `addopts` stays `-q` (no `-n`).
- `uv.lock`: locked `pytest-xdist` 3.9.0 and `execnet` 2.1.2.
- `conftest.py`: `pytest_cmdline_main` hook turns on xdist (`load` mode, automatic worker count) only when the xdist plugin is loaded and the caller did not pass `-n`; `-n 0` and `-p no:xdist` keep the suite serial.
- `tests/test_parallel_opt_in.py`: new test checks the dev extra and serial addopts, and probes a subprocess pytest for parallel default, `-p no:xdist`, `-n 0`, and `-n 1`.
- `changelog.d/parallel-test-suite.md`: changelog fragment.
- Shared venv: installed `pytest-xdist==3.9.0` and `execnet==2.1.2` into the symlinked `DubTitlerr/.venv` with `uv pip install --python .venv/bin/python pytest-xdist`.

### Evidence

- Tooling: `procoder version` -> `3.15.0` (`procoder --version` exits 2 with usage in 3.15.0).
- Baseline before any change (procoder 3.15.0; load 8.20 -> 8.99):
  - `time PATH="$PWD/.venv/bin:$PATH" procoder check pyproject.toml` -> rc 0, `ELAPSED=433.416`. (`pyproject.toml` is a manifest, so the gate runs the whole Python suite.)
  - `time PATH="$PWD/.venv/bin:$PATH" procoder test` -> rc 0, `ELAPSED=439.653` (3.15.0 prints `ok python pass (0 test(s))` because `pytest -q` plus `addopts = "-q"` hides the summary).
  - Direct baseline `.venv/bin/python -m pytest -q -o addopts=""` -> `7388 passed, 1 skipped, 3 warnings in 418.83s` (`ELAPSED=420.347`).
  - Non-test gate legs only: `procoder check .procoder/todo/20261227-parallel-tests.md` -> rc 0, `ELAPSED=4.896`. The suite dominates the gate; the other legs run concurrently underneath it.
- After, procoder 3.15.0:
  - `time PATH="$PWD/.venv/bin:$PATH" procoder check pyproject.toml` -> rc 0, `ELAPSED=50.357`, load 8.55 -> 9.56 (same command, full suite). Under 120 s.
  - Three parallel full-suite runs, `.venv/bin/python -m pytest -q -o addopts=""`:
    - run 1: `7390 passed, 1 skipped, 6 warnings in 62.40s` (`ELAPSED=62.755`, load 5.80 -> 11.13)
    - run 2: `7390 passed, 1 skipped, 9 warnings in 52.49s` (`ELAPSED=53.779`, load 10.67 -> 15.67)
    - run 3: `7390 passed, 1 skipped, 6 warnings in 67.95s` (`ELAPSED=68.475`, load 14.97 -> 12.39)
    - Baseline had 7388 passed + 1 skipped; the +2 passed are the two tests added in `tests/test_parallel_opt_in.py`; no test failed in any parallel run.
  - Without xdist, CI-style `PATH="$PWD/.venv/bin:$PATH" .venv/bin/pytest -p no:xdist` -> `7390 passed, 1 skipped, 3 warnings in 437.75s` (`ELAPSED=438.771`), matching the serial baseline count and warning count (plus the 2 new tests).
  - CI-style system interpreter with no xdist installed: `/usr/bin/pytest -q tests/test_parallel_opt_in.py` -> rc 0, 2 passed.
  - `procoder format conftest.py tests/test_parallel_opt_in.py` -> both already formatted.
  - One earlier `procoder check pyproject.toml` attempt at load 21.75 returned a blocking python tests finding with detail `IndexError: list index out of range` (0 passed / 0 failed; the line is the pre-existing `tests/test_repair_transport_retry.py` thread warning, not a failing test name). It did not reproduce in the three parallel runs, extra direct parallel runs, `procoder test`, or the rerun of `procoder check`; noted as a load-sensitive gate flake.

  - Final staged gate `PATH="$PWD/.venv/bin:$PATH" procoder check` over all changed files -> rc 0, `ELAPSED=76.903`, `procoder gate: 4 clean, 0 unformatted, 0 unchecked, 2 out of scope, 111 hygiene finding(s) (0 blocking)` (load 4.93 -> 10.83).

### Escalations

- None.

## Review

2973224 reviewer @ dubtitlerr-reviewer: PASS, verdict file reviews/20261227-parallel-tests/reviewer-2973224.json
criteria 4/4 met
