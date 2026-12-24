# fix(asr): stop re-billing an episode that keeps failing

Status: open
Created: 2026-12-24
Type: code
Review: full
Route: none
Issue: #264
Assigned: coder (code-coder)
Reason: repeated billing of the user's money; must be in 0.5.0 (user decision 2026-12-24).
Owns: generate.py, common.py, review_server.py and web/ only if needed to retry from the page, tests/, docs/wiki (one line), changelog.d/, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-retry, branch `fix/hosted-retry-cap`
User decision (2026-12-23): fix rounds after rejections are pre-approved.

## Description

Read `~/work/code/.team/roles/coder.md`, `AGENTS.md`, `/home/xena/.agents/skills/test-driven-development/SKILL.md`, issue #264. A failed hosted-speech episode is retried every sweep with no cap. Smallest fix: count consecutive failures of the hosted provider per episode (keyed so a changed video or changed speech settings start over), and after a small number (3) leave the episode, with a clear dashboard reason, until the user forces a retry. Say how the user forces it. Do not count failures that billed nothing (limit reached, service unreachable) as strikes; verify which those are in the code. Reusing billed chunks is out of scope. Local transcription behaviour is unchanged.

Test first. Gate: module tests, full suite once, `git diff --name-only origin/main | PATH=<venv>:$PATH procoder check --paths-from -` (venv /home/xena/work/code/DubTitlerr/.venv). One `## Result` heading, leave the evidence section empty, Conventional Commits, no AI trailers, don't push. Then `touch /home/xena/work/code/.team/notes/retry-cap.done`.

## Acceptance criteria

- [ ] After three billed failures an episode is not sent to the hosted service again until the user retries it.
- [ ] A changed video or speech setting starts the count over, and unbilled failures do not count.
- [ ] The reason is visible on the dashboard.

## Evidence

## Result

Implemented the hosted retry cap in `generate.py` with regression tests in `tests/test_asr_failure_setting.py`, one docs/wiki line in `docs/wiki/How-To-Guides.md`, and `changelog.d/hosted-retry-cap.md`. No `common.py`, `review_server.py` or web change was needed: the existing `/api/status` `failure_reason` (stage detail first) already feeds the dashboard Reason column.

**How the user forces a retry:** delete the episode's `<stem>.dubtitles.crash.json`. It holds the hosted count and key, so deleting it clears the cap and the next sweep tries the episode again. The dashboard reason says this and names the file; a changed video or changed speech setting resets the count automatically on the next sweep.

**Billed vs unbilled failures (verified in the code):**

- Counted as a strike (billed, or may have been billed): a hosted `ASRProviderError` with a positive `cost_usd` (for example Gemini after an earlier billed chunk, `asr_gemini.py:678-686`), or a provider failure after a request was accepted (Gemini HTTP 200 bad reply: invalid JSON / no candidates / repetition loop / truncated / empty transcript / untimed chunk, `asr_gemini.py:611-616,292,427,452-453,656-667`), because `ASRProvider.run` keeps the reservation on failure and reports `cost_usd` (`asr_provider.py:212-215`); a generic failed request that may have been billed also counts.
- Not counted: `ASRSpendLimitError` (`asr_provider.py:207-211`, reserve refuses before the request; `generate.py` main exits 2 without calling `_record_episode_failure`), transport/unreachable failures wrapped as `request failed (URLError|OSError|TimeoutError|ConnectionError|...)` (`asr_provider.py:216-220`, `asr_gemini.py:144-148`), a non-200 HTTP reply before any chunk was billed (`asr_gemini.py:606-607`), and pre-request failures (missing key, missing audio, audio encode failure, inline-cap overrun, `asr_gemini.py:577-583,642,178,230`). An unbilled failure preserves an existing count instead of adding a strike or resetting it.
- Local transcription takes no part in this path; its existing retry behaviour is unchanged.

**Key and storage:** the count lives in the crash record as `consecutive_failures` and `retry_key` (the key is a SHA-256 of video `st_size` + `st_mtime_ns` and speech settings: provider name and model, local model, `INITIAL_PROMPT`, `AUDIO_FILTER` plus `WHISPER_AUDIO_FILTER`, compute type, beam size, API key variable name). A mismatch starts the count at 1 on the next billed failure; `needs_work()` and `_preflight_video()` skip a capped episode (`hosted-retry-capped`). After three billed failures the transcribe stage detail becomes `Hosted speech failed 3 times in a row; paused until retried. Delete <stem>.dubtitles.crash.json to retry. Last error: <message>`, which `review_server._status_failure_reason` exposes as `failure_reason` and the dashboard renders.

**Acceptance evidence:**

- After three billed failures the episode is not sent again until retry: `test_three_billed_failures_pause_the_episode_until_the_crash_record_is_removed` (3 provider requests over three sweeps, a fourth sweep adds no request, deleting `.dubtitles.crash.json` and clearing the failure gives a 4th request and a delivered subtitle), plus `test_a_failed_request_that_may_have_billed_still_counts_as_a_strike` (3 strikes, 3 requests over four sweeps).
- Changed video/settings reset and unbilled failures do not count: `test_a_changed_video_starts_the_hosted_failure_count_over`, `test_a_changed_speech_setting_starts_the_hosted_failure_count_over[prompt|audio_filter|provider_model]` (count resets to 1 and the episode is attempted), `test_unbilled_hosted_failures_do_not_count_as_strikes` (unreachable failures keep 0 strikes; unbilled failure between strikes keeps 2; third billed failure caps), `test_a_spending_limit_refusal_is_not_a_strike` (count stays 0), `test_local_failures_are_never_capped`.
- Reason visible on the dashboard: the cap test asserts the stage detail contains the paused reason and crash filename, and `review_server._status_failure_reason({"stem": stem})` returns that exact detail; the existing dashboard test `web/tests/browser/dashboard.spec.ts` covers rendering `failure_reason` in the Reason column.

**Commands:** TDD red run before implementation: `python -m pytest tests/test_asr_failure_setting.py -q` failed 7 new tests with `KeyError: 'consecutive_failures'` (local test passed). After implementation: the same file passed 20 tests; `tests/test_asr_failure_setting.py tests/test_asr_provider.py tests/test_asr_spend.py tests/test_asr_gemini.py tests/test_review_status.py tests/test_review_status_route.py tests/test_generate.py tests/test_generate_batch.py` passed (exit 0, `/tmp/retry-modules.txt`); full `python -m pytest -q` passed (exit 0, `/tmp/retry-full.txt`, only pre-existing `PytestUnhandledThreadExceptionWarning`s in `test_repair_transport_retry.py`); `ruff check generate.py tests/test_asr_failure_setting.py` passed; gate `git diff --name-only origin/main > /tmp/retry-paths.txt; procoder check --paths-from /tmp/retry-paths.txt` returned `5 clean, 0 unformatted, 0 unchecked, 0 out of scope, 31 hygiene finding(s) (0 blocking)`, exit 0 (`/tmp/retry-gate.txt`); all 31 hygiene findings are pre-existing no-docstring/complexity/CI/Containerfile infos.

**Commits:** `c877f56 test(asr): cover the hosted retry cap`, `e9f316c fix(asr): stop re-billing an episode that keeps failing`, `9710a06 style(asr): format the hosted retry cap tests`; task Result commit follows. No push.
