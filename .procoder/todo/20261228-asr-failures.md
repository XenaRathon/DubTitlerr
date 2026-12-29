# fix(asr): failure classing, hosted re-billing, lastrun word counts (#371 #372 #404)

Status: open
Created: 2026-12-28
Type: code
Review: full
Route: none
Assigned: coder (dubtitlerr-coder), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Reason: audit fixes wanted before 0.6.0.
Owns: generate.py, asr_*.py, tests/, changelog.d/, docs/wiki/, this file (Result only)
Checkout: /home/xena/work/dubtitlerr/DubTitlerr-asrfail (worktree, from origin/main)

## Description

Read the repo AGENTS.md first. Fix GitHub issues #371, #372 and #404 on XenaRathon/DubTitlerr. The details are the matching rows of `/home/xena/work/dubtitlerr/.team/notes/audit-20261228.md` and the two checks beside it (`audit-verify-reviewer.md`, `audit-verify-critic.md`), which correct some rows. #420 lists leftovers in the same code; leave them unless a fix touches the same lines. Tests first, no real provider calls. Do not delete or weaken existing tests. Commit messages may say "Fixes #N". Before finishing, run `procoder format` on this task file via a temp file, confirm `procoder check` shows 0 unformatted, and commit.

## Acceptance criteria

- [x] Each listed issue is fixed with a test that failed before.
- [x] Result says for each what changed and whether already processed episodes are affected; no version is bumped.
- [x] `procoder check` and the Python suite pass.

## Evidence

## Result

1. **What changed** — files and effect:
   - `asr_audiocpp.py`: tightened `_GPU_ERROR_RE` from bare backend-name/`oom` substrings to word-bounded real GPU error phrases (`out of memory`, `device lost`, `CUDA error`, cuBLAS/cuDNN error/status forms, malloc/memcpy and backend-plus-error forms), so startup lines mentioning CUDA, words like "room" or "ship", and bare cuBLAS/cuDNN banner lines stay ordinary per-episode `ValueError`s while real GPU failures still raise `RuntimeError`. Regression test `tests/test_asr_audiocpp.py::test_bare_cublas_or_cudnn_banner_lines_are_not_gpu_errors` failed before this tightening and passes now.
   - `asr_provider.py`: moved the billed/unbilled classification into `failure_may_be_billed()` and added `_release_quietly()`; `run()` releases the spending reservation for failure classes it treats as unbilled (pre-request/non-200/encode/inline-cap/transport wrappers) while unknown-cost failures keep the estimate and raised `cost_usd` continues to raise the failed amount.
   - Reviewer B1 follow-up: `asr_gemini.py` `transcribe()` now tracks that an earlier chunk returned a billable HTTP 200 (`earlier_chunk_billed`) even when its reply carried no `usageMetadata`; a later chunk failure (non-200, local encode, inline cap, or transport error) is marked as after an earlier billed chunk so `failure_may_be_billed()` keeps the ledger reservation and the retry strike instead of releasing them. `tests/test_asr_gemini.py::test_a_failure_after_a_billed_chunk_without_usage_keeps_the_reservation` covers the four later-failure cases and failed on d37bf28a. `asr_provider.py` run docstring and the non-200 classification comment now state the unbilled-release behaviour.
   - `generate.py`: `_hosted_failure_billed()` now delegates to the provider-layer predicate; an untimed hosted episode records a billed strike via `_record_episode_failure()` before the `FATAL` exit; `_note_words_stats()` is called after transcription commits; `_LAST_WORDS_STATS` is snapshotted per episode in the single and batch loops and the accumulated `words_totals` is passed to `build_lastrun()`.
   - `tests/test_asr_audiocpp.py`, `tests/test_asr_failure_setting.py`, `tests/test_asr_spend.py`, `tests/test_generate.py`, `tests/test_generate_batch.py`: regression tests for non-GPU vs GPU audio.cpp output, untimed hosted three-strike cap, unbilled reservation release vs unknown-cost retention, and each `lastrun.json` words counter in single and batch paths.
   - `changelog.d/asr-failures.md`, `docs/wiki/How-To-Guides.md`, `docs/wiki/Reference.md`: changelog fragment and user-facing notes for the three fixes.

2. **Evidence** — see the commands and outcomes below for commands and outcomes; each acceptance criterion is covered by tests that failed before the fixes and pass after them.

3. **Per-issue effect on already processed episodes and versions**:
   - **#371:** Only future failure classification changes; existing completed episodes, sidecars, words caches and stamps are untouched. No version is bumped.
   - **#372:** Existing completed episodes are untouched. Episodes already paused for hosted failures keep their existing `.dubtitles.crash.json` and remain paused until it is removed; an untimed episode from a previous sweep now gains a strike on its next attempt and pauses after three total attempts. Requests classified as unbilled no longer consume the monthly limit on future calls; existing ledger entries are not rewritten. No version is bumped.
   - **#404:** `lastrun.json` is rewritten on the next sweep with real words counters; existing sidecars/stamps and already processed episodes are not re-transcribed. No version is bumped.

4. **Escalations**:
   - `spend_ledger.py` is outside this task's `Owns:` and has no public release API; `_release_quietly()` in `asr_provider.py` updates the existing durable ledger through `spend_ledger`'s own lock/read/write helpers to keep the fix inside `Owns:`. A public `spend_ledger.release()` would be cleaner as a separate follow-up outside this task's scope.
   - `procoder check` with the shell's default `/usr/bin/pytest` (system Python 3.14) fails on the pre-existing `tests/test_community_glossary.py::test_deeply_nested_json_raises_value_error_not_recursion_error`; running with the repo's `.venv` on `PATH` (`.venv/bin/python -m pytest -q` and `PATH="$PWD/.venv/bin:$PATH" procoder check`) passes the suite.
5. **Commit status:** direct `PATH="$PWD/.venv/bin:$PATH" procoder check` over the changed files passed (4 clean, 0 unformatted, 0 blocking) and full `.venv/bin/python -m pytest -q` exited 0, but `git commit` timed out in its hook after 2m0s (`procoder gate: the gate did not finish within 2m0s, so this commit was NOT checked`); the B1 fix, regression test and this task update are staged for the lead to commit.

**Commands and outcomes (moved from the section above):**

- New failing tests before the fixes: `tests/test_asr_audiocpp.py::test_nonzero_exit_with_non_gpu_output_is_an_ordinary_value_error`, `tests/test_asr_audiocpp.py::test_real_gpu_failure_messages_are_still_gpu_errors`, `tests/test_asr_failure_setting.py::test_an_untimed_episode_counts_three_billed_strikes_and_then_stays_capped`, `tests/test_asr_spend.py::test_unbilled_provider_failures_release_their_reservation` and `tests/test_generate.py::test_lastrun_reports_words_missing_when_the_words_sidecar_write_fails`, `test_lastrun_reports_words_reused_for_a_text_tier_replay`, `test_lastrun_reports_words_version_mismatch_from_the_text_tier`, `tests/test_generate_batch.py::test_main_batch_reports_words_counters_in_lastrun` failed on the pre-fix code; all pass after the fixes.
- Targeted suites: `.venv/bin/python -m pytest tests/test_asr_provider.py tests/test_asr_failure_setting.py tests/test_asr_spend.py tests/test_asr_gemini.py tests/test_asr_audiocpp.py tests/test_generate_batch.py tests/test_generate.py tests/test_stale_republish.py -q` -> all selected tests passed.
- Full Python suite: `.venv/bin/python -m pytest -q` -> exit 0, all tests passed.
- Gate: `PATH="$PWD/.venv/bin:$PATH" procoder check` -> `procoder gate: 12 clean, 0 unformatted, 0 unchecked, 0 out of scope, 402 hygiene finding(s) (0 blocking)`, exit 0 (after formatting `docs/wiki/Reference.md` and this task file).
- Reviewer B1 regression: `tests/test_asr_gemini.py::test_a_failure_after_a_billed_chunk_without_usage_keeps_the_reservation` (HTTP 429, encode failure, inline-cap refusal and transport reset after a chunk-0 HTTP 200 with no usageMetadata) failed on d37bf28a with `failure_may_be_billed(...) is False` and the reservation released; all four cases pass after the fix.
- B1 re-check on the fix: `.venv/bin/python -m pytest -q` -> exit 0; `PATH="$PWD/.venv/bin:$PATH" procoder check` -> `procoder gate: 3 clean, 0 unformatted, 0 unchecked, 0 out of scope, 113 hygiene finding(s) (0 blocking)`, exit 0.
