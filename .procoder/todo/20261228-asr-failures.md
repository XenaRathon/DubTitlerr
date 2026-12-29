# fix(asr): failure classing, hosted re-billing, lastrun word counts (#371 #372 #404)

Status: closed 2026-12-29
Created: 2026-12-28
Type: code
Review: full
Route: none
Assigned: coder (dubtitlerr-coder4), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Reason: audit fixes wanted before 0.6.0.
Owns: generate.py, asr_*.py, tests/, changelog.d/, docs/wiki/, this file (Result only)
Checkout: /home/xena/work/dubtitlerr/DubTitlerr-asrfail (worktree, from origin/main)

## Description

Read the repo AGENTS.md first. Fix GitHub issues #371, #372 and #404 on XenaRathon/DubTitlerr. The details are the matching rows of `/home/xena/work/dubtitlerr/.team/notes/audit-20261228.md` and the two checks beside it (`audit-verify-reviewer.md`, `audit-verify-critic.md`), which correct some rows. #420 lists leftovers in the same code; leave them unless a fix touches the same lines. Tests first, no real provider calls. Do not delete or weaken existing tests. Commit messages may say "Fixes #N". Before finishing, run `procoder format` on this task file via a temp file, confirm `procoder check` shows 0 unformatted, and commit.

**User pre-approval (2026-11-20, standing):** extra review rounds are approved, past two rejections too.

## Acceptance criteria

- [x] Each listed issue is fixed with a test that failed before.
- [x] Result says for each what changed and whether already processed episodes are affected; no version is bumped.
- [x] `procoder check` and the Python suite pass.

## Evidence

<!-- close-gate:begin sha256=03b8dbe8993ddca01ea90ef51e1d02e4dc80ca2fd77e54ef82d27518b87a6dc7 -->

Head: cc10134ceca31445f011177651bcf8b2b9ae4ee4
Criteria sha256: 1551c5c4e6c95dca6e73f93c2eda09e880fee2ec135c130678107411f8d306a0

- reviewer: dubtitlerr-reviewer; review_sha cc10134ceca31445f011177651bcf8b2b9ae4ee4; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261228-asr-failures/reviewer-cc10134.json; findings: 0 blocker, 0 should-fix, 0 nit, 1 info
- critic: dubtitlerr-critic; review_sha cc10134ceca31445f011177651bcf8b2b9ae4ee4; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261228-asr-failures/critic-cc10134.json; findings: 0 blocker, 0 should-fix, 3 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52547258502/job/162580128578 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52547258502/job/162580128063 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52547258502/job/162580129052 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/162580509098                         |
| docs-drift                      | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52547262210/job/162605191235 |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52547262204/job/162580145962 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52547262204/job/162580146697 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52547262204/job/162580146724 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52547262204/job/162580146641 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52547262204/job/162580146804 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52547262204/job/162580146648 |

<!-- close-gate:end -->

## Result

1. **What changed** — files and effect:
   - `asr_audiocpp.py`: tightened `_GPU_ERROR_RE` from bare backend-name/`oom` substrings to word-bounded real GPU error phrases (`out of memory`, `device lost`, `CUDA error`, cuBLAS/cuDNN error/status forms, malloc/memcpy and backend-plus-error forms), so startup lines mentioning CUDA, words like "room" or "ship", and bare cuBLAS/cuDNN banner lines stay ordinary per-episode `ValueError`s while real GPU failures still raise `RuntimeError`. Regression test `tests/test_asr_audiocpp.py::test_bare_cublas_or_cudnn_banner_lines_are_not_gpu_errors` failed before this tightening and passes now.
   - `asr_provider.py`: one predicate, `failure_may_be_billed()`, decides both the spending reservation and the retry strike. Release happens only when nothing can have been billed: connection refused or DNS failure (`run()` unwraps them from `URLError`), a local encode or size-cap refusal, a missing key or audio file, the spend-limit refusal, or a Gemini HTTP 4xx/5xx error reply. Everything else keeps the estimate and counts a strike; `cost_usd` still raises the recorded amount.
   - Reviewer B1 (9f413d7): `ConnectionResetError`, generic `OSError`, `SSLError`, `URLError` and non-200 replies are no longer treated as unsent (HTTP 4xx/5xx changed again under the critic bullet below). `asr_gemini.py` `encode_gemini_audio()` now reports an ffmpeg that cannot start or times out as a local encode failure, so it releases. New tests in `tests/test_asr_gemini.py` drive the real `urllib_transport` against a local socket (reset, close and bad reply after the whole body arrived; refused; DNS), with no provider call.
   - Changed test expectations: two cases that predate this branch use `ConnectionRefusedError`/`gaierror` instead of `URLError`/`ConnectionError` (`test_unbilled_hosted_failures_do_not_count_as_strikes`). HTTP 503 is not a strike, as on `origin/main`.
   - Reviewer B1 follow-up: `asr_gemini.py` `transcribe()` now tracks that an earlier chunk returned a billable HTTP 200 (`earlier_chunk_billed`) even when its reply carried no `usageMetadata`; a later chunk failure (non-200, local encode, inline cap, or transport error) is marked as after an earlier billed chunk so `failure_may_be_billed()` keeps the ledger reservation and the retry strike instead of releasing them. `tests/test_asr_gemini.py::test_a_failure_after_a_billed_chunk_without_usage_keeps_the_reservation` covers the four later-failure cases and failed on d37bf28a.
   - `generate.py`: `_hosted_failure_billed()` now delegates to the provider-layer predicate; an untimed hosted episode records a billed strike via `_record_episode_failure()` before the `FATAL` exit; `_note_words_stats()` is called after transcription commits; `_LAST_WORDS_STATS` is snapshotted per episode in the single and batch loops and the accumulated `words_totals` is passed to `build_lastrun()`.
   - `tests/test_asr_audiocpp.py`, `tests/test_asr_failure_setting.py`, `tests/test_asr_spend.py`, `tests/test_generate.py`, `tests/test_generate_batch.py`: regression tests for non-GPU vs GPU audio.cpp output, untimed hosted three-strike cap, unbilled reservation release vs unknown-cost retention, and each `lastrun.json` words counter in single and batch paths.
   - Critic at a3b8b313: **S1** `_GPU_ERROR_RE` again matches runtime/driver/launch/backend/kernel/initialisation errors, failed initialisation and buffer allocation (`CUDA0` forms too), `ggml_*` failures, `hipError*`, `VK_ERROR_*`, `CL_OUT_OF_*` and `CUDA OOM`; a match no longer spans lines (`using CUDA` followed by an unrelated `error:` line was a GPU error). **S2** HTTP 4xx/5xx replies release the reservation and add no strike: [Google's billing page](https://ai.google.dev/gemini-api/docs/billing) lists them as not billed (fetched 2026-12-29). A later-chunk failure after an answered chunk is still billed. **N1** `_batch_transcribe()` clears `_BATCH_WORDS_STATS` before its first batch.
   - `changelog.d/asr-failures.md`, `docs/wiki/How-To-Guides.md`, `docs/wiki/Reference.md`: changelog fragment and user-facing notes for the three fixes.

2. **Evidence** — see the commands and outcomes below for commands and outcomes; each acceptance criterion is covered by tests that failed before the fixes and pass after them.

3. **Per-issue effect on already processed episodes and versions**:
   - **#371:** Only future failure classification changes; existing completed episodes, sidecars, words caches and stamps are untouched. No version is bumped.
   - **#372:** Existing completed episodes are untouched. Episodes already paused for hosted failures keep their `.dubtitles.crash.json` and remain paused until it is removed; an untimed episode from a previous sweep now gains a strike on its next attempt and pauses after three total attempts. Requests that cannot have been billed no longer consume the monthly limit on future calls; existing ledger entries are not rewritten. An unfinished episode that already has a crash record also gains a strike on its next dropped connection. No version is bumped.
   - **#404:** `lastrun.json` is rewritten on the next sweep with real words counters; existing sidecars/stamps and already processed episodes are not re-transcribed. No version is bumped.

4. **Escalations**:
   - An HTTP error reply is free, so it is never capped: an episode that always gets one (bad key, exhausted quota, a request Google rejects) is sent again every sweep, as on `origin/main` for 503. TLS handshake failures and connect timeouts still count, since their type does not show whether anything was sent.
   - A failure while splitting the local WAV into chunks (`chunk_wav`) is still counted; it is local, but not one of the cases the rule names.
   - `spend_ledger.py` is outside this task's `Owns:` and has no public release API; `_release_quietly()` in `asr_provider.py` updates the existing durable ledger through `spend_ledger`'s own lock/read/write helpers to keep the fix inside `Owns:`. A public `spend_ledger.release()` would be cleaner as a separate follow-up outside this task's scope.
   - `procoder check` with the shell's default `/usr/bin/pytest` (system Python 3.14) fails on the pre-existing `tests/test_community_glossary.py::test_deeply_nested_json_raises_value_error_not_recursion_error`; running with the repo's `.venv` on `PATH` (`.venv/bin/python -m pytest -q` and `PATH="$PWD/.venv/bin:$PATH" procoder check`) passes the suite.
     **Commands and outcomes (moved from the section above):**

- New failing tests before the fixes: `tests/test_asr_audiocpp.py::test_nonzero_exit_with_non_gpu_output_is_an_ordinary_value_error`, `tests/test_asr_audiocpp.py::test_real_gpu_failure_messages_are_still_gpu_errors`, `tests/test_asr_failure_setting.py::test_an_untimed_episode_counts_three_billed_strikes_and_then_stays_capped`, `tests/test_asr_spend.py::test_unbilled_provider_failures_release_their_reservation` and `tests/test_generate.py::test_lastrun_reports_words_missing_when_the_words_sidecar_write_fails`, `test_lastrun_reports_words_reused_for_a_text_tier_replay`, `test_lastrun_reports_words_version_mismatch_from_the_text_tier`, `tests/test_generate_batch.py::test_main_batch_reports_words_counters_in_lastrun` failed on the pre-fix code; all pass after the fixes.
- Targeted suites: `.venv/bin/python -m pytest tests/test_asr_provider.py tests/test_asr_failure_setting.py tests/test_asr_spend.py tests/test_asr_gemini.py tests/test_asr_audiocpp.py tests/test_generate_batch.py tests/test_generate.py tests/test_stale_republish.py -q` -> all selected tests passed.
- Full Python suite: `.venv/bin/python -m pytest -q` -> exit 0, all tests passed.
- Gate: `PATH="$PWD/.venv/bin:$PATH" procoder check` -> `procoder gate: 12 clean, 0 unformatted, 0 unchecked, 0 out of scope, 402 hygiene finding(s) (0 blocking)`, exit 0 (after formatting `docs/wiki/Reference.md` and this task file).
- Reviewer B1 regression: `tests/test_asr_gemini.py::test_a_failure_after_a_billed_chunk_without_usage_keeps_the_reservation` (HTTP 429, encode failure, inline-cap refusal and transport reset after a chunk-0 HTTP 200 with no usageMetadata) failed on d37bf28a with `failure_may_be_billed(...) is False` and the reservation released; all four cases pass after the fix.
- B1 re-check on the fix: `.venv/bin/python -m pytest -q` -> exit 0; `PATH="$PWD/.venv/bin:$PATH" procoder check` -> `procoder gate: 3 clean, 0 unformatted, 0 unchecked, 0 out of scope, 113 hygiene finding(s) (0 blocking)`, exit 0.
- Reviewer B1 (9f413d7) red: 12 tests failed before the fix (first-chunk reset, ffmpeg cannot run x2, HTTP 429/503 and transport errors keeping the reservation, error-reply strike). After the fix: `.venv/bin/python -m pytest -q` -> exit 0; gate outcome is in the line below.
- `PATH="$PWD/.venv/bin:$PATH" procoder check` (uncommitted files) -> `procoder gate: 9 clean, 0 unformatted, 0 unchecked, 0 out of scope, 192 hygiene finding(s) (0 blocking)`
- Critic a3b8b313 red: 18 GPU/banner cases, 8 HTTP status cases through `GeminiProvider`, 3 release/strike cases and `test_a_second_batch_run_does_not_recount_the_previous_runs_words_counters` failed before the fix. After it: `PYTEST_XDIST_AUTO_NUM_WORKERS=8 .venv/bin/python -m pytest -q` -> exit 0; gate outcome is in the next line.
- `PATH="$PWD/.venv/bin:$PATH" PYTEST_XDIST_AUTO_NUM_WORKERS=8 procoder check` -> `procoder gate: 11 clean, 0 unformatted, 0 unchecked, 0 out of scope, 419 hygiene finding(s) (0 blocking)`, exit 0.
- After widening the GPU match (6 new cases red first): full suite exit 0; `procoder check` on those uncommitted files -> `3 clean, 0 unformatted, 0 unchecked, 0 out of scope, 67 hygiene finding(s) (0 blocking)`.
