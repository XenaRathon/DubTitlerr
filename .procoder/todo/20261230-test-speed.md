# chore(tests): make the slowest tests fast enough that CI stops timing out

Status: closed 2026-12-31
Created: 2026-12-30
Type: code
Assigned: coder (dubtitlerr-coder5), reviewer: (dubtitlerr-reviewer)
Owns: tests/, changelog.d/, .procoder/todo/
Review: single
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-speed, branch chore/test-speed. CI runs the suite serially (`pytest`, no xdist) under a 15-minute limit; the Python 3.10 job now takes 11 to 15+ minutes and is being cancelled. The workflow file cannot be changed here. Measure with --durations, then make the slowest tests and fixtures faster (shared setup, smaller inputs, fewer subprocesses and sleeps) without dropping any behaviour they assert. Report serial time before and after. No push.

## Acceptance criteria

- [x] Serial suite time is cut by at least a quarter, measured before and after on the same machine.
- [x] No assertion or test case is removed; the suite passes.

## Evidence

<!-- close-gate:begin sha256=268c6db53c22179078f4b463e29a2e7107782341b8b85a043b21ab261a7705b1 -->

Head: 37f0f5d9e1c42bf2c357db943d8bf91a2454277b
Criteria sha256: 4e1867f2a4d8876dde678b15033ec34c2504e9a9491811476bd47070eb9c3409

- reviewer: dubtitlerr-reviewer; review_sha f6cfce8de77e800b672603f77d9c1d206461d930; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261230-test-speed/reviewer-f6cfce8.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52892482208/job/163747597651 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52892482208/job/163747597348 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52892482208/job/163747597708 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/163747814102                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52892484179/job/163747598794 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52892484179/job/163747598820 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52892484179/job/163747598462 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52892484179/job/163747598840 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52892484179/job/163747598754 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52892484179/job/163747598825 |

<!-- close-gate:end -->

## Result

Serial suite time on Python 3.10 went from 542.97s to 336.97s, a 38% cut. No test or assertion was removed, and all tests pass. No push.

### What changed

- `tests/conftest.py` (new): in-process test servers check for `shutdown()` every 0.01s instead of the stdlib's 0.5s. This was about 110s of the baseline. It deliberately changes the default for the whole test process and is not restored; servers run in subprocesses are unaffected.
- `tests/test_fast_server_shutdown.py` (new): one test for that setting; it failed before `tests/conftest.py` existed.
- `tests/test_parallel_opt_in.py`: loads the root `conftest.py` by path, because the new `tests/conftest.py` takes the bare module name (two tests failed without this).
- `tests/test_glossary_backends.py`: records the retry backoff instead of sleeping it, and now also asserts one positive wait per retry.
- `tests/test_repair_name_limits.py`: the contraction sweep computes name positions once per sentence and glossary, not once per contraction form. Same inputs.
- `tests/test_glossary_additions.py`: the wordlist sweep cleans each fix map and checks each name once. Same inputs.

No changelog fragment: tests only, nothing user-visible.

### Verification

Before and after used the same machine and command: `python -m pytest -p no:cacheprovider --durations=0 --durations-min=0.005`, in a Python 3.10.22 venv holding only `pytest pysubs2 jellyfish` (what CI installs), no xdist. One run each.

|        | Time    | Result                 |
| ------ | ------- | ---------------------- |
| Before | 542.97s | 9227 passed, 7 skipped |
| After  | 336.97s | 9228 passed, 7 skipped |

- **Criterion 1 (at least a quarter faster):** 38%. Load average was about 4 just before the baseline run and 2.4 just before the after run, so part of the gain could be a quieter machine; the margin over 25% is about 70s.
- **Criterion 2 (nothing removed, suite passes):** the sorted list of collected test IDs differs only by the one added test (9234 before, 9235 after). The diff against the base removes no `assert`.
- **Gate:** `procoder check --paths-from <changed files>` with the 3.10 venv first on `PATH`: exit 0, 0 blocking. `ruff check .`: all checks passed.
- **Parallel path (xdist), Python 3.13:** the full suite with default workers: 9233 passed, 2 skipped in 81s. The parallel opt-in, server shutdown, submission and glossary backend tests also pass with `-n 0`.
- The 3.10 runs print `PytestUnhandledThreadExceptionWarning` from `tests/test_repair_transport_retry.py:267`, before the change (once) and after it (twice).
- **Unverified:** CI time. CI runners are slower, and this machine has `ffmpeg`, which the CI test jobs may not. The CI workflow was not run.

### Escalations

- With the system Python 3.14, 6 tests fail on the base commit too (run there, same 6): four in `tests/test_export_subtitles.py` (`publish_backfill` ×3, `ffmpeg_reads_stdin`) and one deeply-nested-JSON test each in `tests/test_community_glossary.py` and `tests/test_review_webhooks.py`. The four in `test_export_subtitles.py` are a child interpreter not finding `pysubs2`; the two nested-JSON failures were not diagnosed. Because of them, `procoder check` blocks when that Python is first on `PATH`.
- Further speed-up is available in the shell-loop suites (`merge_pass`, `gen_loop`, `sidecar_output`, about 100s together), which was not needed for this target.

## Review

f6cfce8 reviewer @ dubtitlerr-reviewer: PASS, verdict file reviews/20261230-test-speed/reviewer-f6cfce8.json
criteria 2/2 met
