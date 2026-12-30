# fix: ollama stale reject, merge_pass self-lookup, transcribe leftovers

Status: closed 2026-12-30
Created: 2026-12-30
Type: code
Assigned: coder (dubtitlerr-coder5), reviewer: (dubtitlerr-reviewer)
Owns: repair.py, generate.py, merge_pass.sh, tests/, changelog.d/
Review: single
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-small, branch feat/small-leftovers. GitHub issues #463, #422 and #420 (read each). Fix all three; report any item of #420 you judge not worth doing and why.

## Acceptance criteria

- [x] Each issue has a test that fails without its fix.
- [x] `procoder check` has no blocking finding.

## Evidence

<!-- close-gate:begin sha256=159bb022cd2e98788419bb16bc023551bcfd5607294aed5daf56e21cd46849c1 -->

Head: 846a7cc542a778195d766103e7383ab181b4ff63
Criteria sha256: 83f682f80b871749e1c78c92e5d4013775f78af5abac818b1f9cb52274c53950

- reviewer: dubtitlerr-reviewer; review_sha 846a7cc542a778195d766103e7383ab181b4ff63; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261230-small-leftovers/reviewer-846a7cc.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52773906304/job/163345408210 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52773906304/job/163345408238 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52773906304/job/163345407592 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/163345791286                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52773909739/job/163345412182 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52773909739/job/163345412413 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52773909739/job/163345411606 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52773909739/job/163345412488 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52773909739/job/163345412864 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52773909739/job/163345412275 |

<!-- close-gate:end -->

## Result

All three issues are fixed on `feat/small-leftovers`, not pushed. All five items of #420 are done; none declined.

### What changed

- `repair.py`: `llm_ollama` and `llm_llamacpp` reset `_last_reject` on entry (#463; llama.cpp had the same omission).
- `merge_pass.sh`: resolves its own path once, walking `PATH` for a readable file when `$0` is bare and not in the cwd; `APP` and the per-root re-exec both use it (#422). 60fd9f9c had removed an earlier fallback because dash does not search `PATH`; this one handles bash, which does.
- `generate.py` (#420): the `process()` fallback in `_batch_transcribe` lets `RuntimeError` and `ASRSpendLimitError` through; `_transcribe_one_batch_item` writes the in-flight marker (moved there from `_retry_batch_one_by_one`); the fallback `finally` restores parked sidecars only for episodes that did not succeed; an empty hosted transcript writes a `transcribe` stage record.
- `tests/`: regression tests for the above; one #420 test renamed; `IFS` and `PATH` added to `NON_SETTINGS` in the settings registry scan.
- `changelog.d/small-leftovers.md`: `### Fixed` fragment.

Commits: 6afa4644 (#463), 22e0f5a0 (#422), cbb545ab (#420).

### Evidence

Criterion 1, each issue has a test that fails without its fix:

- Before the source edits, `pytest -k 'earlier_rejection or swallow_a_gpu or in_flight or restore_over or on_path'` over `test_repair.py`, `test_generate_batch.py` and `test_merge_pass.py` gave `8 failed`; after them, `8 passed`.
- `pytest tests/test_asr_provider.py -k stops_being_rebilled` failed with `KeyError: 'transcribe'` before the stage record was added, then passed.
- The test rename has no red phase.

Criterion 2, `procoder check` has no blocking finding:

- The last three runs, with `.venv/bin` on `PATH`: `0 blocking`. The first run had one, `python tests: FAILED (0 passed, 0 failed)`; it did not recur and I did not capture the failing test, so the cause is unknown.
- `python -m pytest -q` with `.venv/bin` on `PATH`: reached 100% with no `FAILED` line.
- `shellcheck -x merge_pass.sh`, `shfmt -d merge_pass.sh`, `ruff check .`: clean.

Also seen:

- Without `.venv/bin` on `PATH`, three `test_publish_backfill_*` tests fail (system `python3` has no `pysubs2`); they fail the same way on a clean checkout of b5c7eb5f.
- `ruff format --check .` (0.17.8) lists 8 files, none touched here.
- `/bin/sh` is bash on this machine: the `merge_pass.sh` change is **unverified** under dash.
- The new stage record does not hold back delivery: `merge_pass.sh` gates each stage with `only=`. It does count the episode in the pass's `INCOMPLETE` total (`merge_pass.sh`, end-of-pass scan) and makes `tools/export_subtitles.py` `_backfill_blocked_reason` skip it, as other hosted transcribe failures already do.
- Episodes capped before this change show no reason until their crash record is deleted and they are retried.

### Escalations

1. `common.py` (outside `Owns:`): no stage outcome fits an empty transcript. It is recorded as `backend-unreachable`, though the backend did answer; the detail text gives the real reason. A dedicated outcome is the lead's call.
