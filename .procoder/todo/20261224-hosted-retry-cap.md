# fix(asr): stop re-billing an episode that keeps failing

Status: closed 2026-12-24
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

- [x] After three billed failures an episode is not sent to the hosted service again until the user retries it.
- [x] A changed video or speech setting starts the count over, and unbilled failures do not count.
- [x] The reason is visible on the dashboard.

## Evidence

<!-- close-gate:begin sha256=60c411080e37d75ec281020890e95ca989e94c080b091a0302489cb7b34fc3c6 -->

Head: f0b24303eb23af5df5cdcae7a67212ea6bb36e13
Criteria sha256: baa2a171b034418cbf621db670131ac17c24a952b27166e9a6caf2b08b3f03b7

- reviewer: reviewer; review_sha fbcb5ed2712994ccefeb57bc69cea023fb95f0e4; verdict PASS; file /home/xena/work/code/.team/reviews/20261224-hosted-retry-cap/reviewer-fbcb5ed.json; findings: 0 blocker, 0 should-fix, 0 nit, 1 info
- critic: critic; review_sha fbcb5ed2712994ccefeb57bc69cea023fb95f0e4; verdict PASS; file /home/xena/work/code/.team/reviews/20261224-hosted-retry-cap/critic-fbcb5ed.json; findings: 0 blocker, 0 should-fix, 2 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51656009099/job/159673441705 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51656009099/job/159673441106 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51656009099/job/159673441500 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/159673686746                         |
| docs-drift                      | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51656011995/job/159673444750 |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51656012115/job/159673444685 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51656012115/job/159673445022 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51656012115/job/159673445124 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51656012115/job/159673445120 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51656012115/job/159673445116 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51656012115/job/159673445349 |

<!-- close-gate:end -->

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

### Round 2 fixes (reviewer bc68092)

- **S1 (retry key before/after model load, all hosted providers):** `_hosted_provider_model()` now falls back to `_registered_provider_model()`, which reads `model` from the registered provider instance or class without needing `WMODEL` (and only instantiates a bare factory that exposes no `model` attribute). `gemini` keeps its module-model handling. The key is therefore identical in `needs_work()` before the model loads and in `_record_episode_failure()` after, for every registered provider, and a capped episode returns before `create_provider`, the sweep estimate or `_load_model`.
- **N1 (atomic crash record):** `_record_episode_failure()` now writes `<stem>.dubtitles.crash.json` with `common.write_json_atomic(out_for(...), doc)` instead of `open(..., "w")`.

**Round 2 evidence:**

- Test-first `7d05a41`: 4 new tests failed before the fix — custom-provider retry key changed across `WMODEL=None` vs loaded, the fresh-process second-provider key mismatched, `_hosted_retry_capped` was false without `WMODEL`, and the crash record was not written through `write_json_atomic`.
- Fix `1d06721`, merge `b08da61`.
- `python -m pytest -q tests/test_asr_failure_setting.py` — 24 passed.
- Targeted modules (`test_asr_failure_setting`, `test_asr_provider`, `test_asr_spend`, `test_asr_gemini`, `test_review_status`, `test_review_status_route`, `test_generate`, `test_generate_batch`) — exit 0, all passed.
- Full suite `python -m pytest -q` — exit 0 (`/tmp/retry2-full.log`; only pre-existing `test_repair_transport_retry.py` thread warning).
- Gate: `git diff --name-only origin/main | PATH="$HOME/work/code/DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -` — exit 0: `5 clean, 0 unformatted, 0 unchecked, 0 out of scope, 37 hygiene finding(s) (0 blocking)` (`/tmp/retry2-gate2.txt`).

### Round 3 fixes (critic 0604756)

- **S1 (a failure after a billed transcription must still count):** `_commit_transcription` no longer deletes `<stem>.dubtitles.crash.json` before the text tier; it clears it only after `text_stages` returns, and a `text_stages` failure on a result that reports a positive `cost_usd` is marked (`HOSTED_BILLED_COMMIT_ATTR`). `_record_episode_failure` counts a marked failure as a strike and writes the transcribe stage detail, so after three the episode is capped and the dashboard shows the reason. `_record_hosted_failure_retry_state` now delegates to a shared `_bump_hosted_retry_state`.
- **N1 (classify from type/field, not the whole message):** `_hosted_failure_billed` no longer scans the message for marker substrings. It uses the error type (`ASRSpendLimitError`), the `cost_usd` field, the provider layer's structured transport wrapper `ASR provider '<label>' request failed (<ExcType>)` (URLError/HTTPError/Connection*/SSLError/gaierror/OSError are unbilled; a timeout is not, because a read timeout after send may be billed), and a provider's own pre-request prefix anchored to the start of the message (Gemini non-200, encode failure, inline cap, missing key, missing audio). A transcript line or tag later in the message can no longer match.
- **N2 (tests):** added coverage for a same-size replacement video (mtime), a changed `WHISPER_BEAM_SIZE` and `ASR_API_KEY_ENV`, the HTTP non-200 and missing-key refusals, the spend-limit exemption, `_preflight_video`'s cap, the repetition-loop/tag/timeout classification, and a `text_stages` crash after a billed transcription.
- Test-first commit: `b4f9cc0` (`test(asr): cover post-billing failures and type-based strike classification`); RED: `test_a_text_stage_failure_after_a_billed_transcription_counts_as_a_strike`, `test_a_repetition_loop_message_that_mentions_a_limit_is_still_billed`, `test_a_word_check_tag_is_not_treated_as_an_unbilled_marker` and `test_a_read_timeout_after_send_counts_as_a_possible_bill` failed.
- Fix commit: `9e5d133` (`fix(asr): count post-billing failures and classify strikes by type`); merge `694d039` (origin/main).
- Evidence: `tests/test_asr_failure_setting.py` 40 passed; targeted modules (`test_asr_failure_setting`, `test_asr_provider`, `test_asr_spend`, `test_asr_gemini`, `test_review_status`, `test_review_status_route`, `test_generate`, `test_generate_batch`) exit 0; `ruff format --check` and `ruff check` clean on `generate.py` and the test file.
- Gate: `git diff --name-only origin/main | PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -` -> `4 clean, 1 unformatted, 0 unchecked, 0 out of scope, 48 hygiene finding(s) (0 blocking)`; the one unformatted path is this task file before it was formatted.
- Full suite in this sandbox: 85 failures, all pre-existing environment failures (subprocesses use a `python3` without `pysubs2`/ffmpeg) in `test_merge_pass*`, `test_sidecar_output`, `test_run_status`, `test_mux*`, `test_healthz_heartbeat`, `test_gen_loop_gpu_config` and `test_render_readme_table`; the same failures reproduce on `2e667df` (before this change), and none are in the changed files.

### Round 4 fix (reviewer 652fe84 N1)

- **N1 (unknown hosted cost counts as billed):** `_result_billed(result, fallback=None)` now treats `cost_usd=None` as billed when the episode did not fall back to local transcription and a hosted provider is configured (`_provider_name() is not None`); an explicit `0.0` (or non-positive/non-finite cost) stays unbilled, and a local or fallback result with unknown cost stays unbilled. `_commit_transcription` passes `fallback` through, so a `text_stages` failure after a hosted transcript whose provider reported no usage (`cost_usd=None`, e.g. missing `usageMetadata`) still sets `HOSTED_BILLED_COMMIT_ATTR` and counts as a strike.
- Test-first commit `cd874e7` (`test(asr): count an unknown hosted cost after a text-stage failure`): RED `3 failed, 1 passed` (unknown-cost text-stage failure, `_result_billed(..., fallback=None)` for hosted, and local unknown-cost failed; explicit `0.0` guard passed). Fix commit `0cbfdcf` (`fix(asr): count an unknown hosted cost as billed`); merges `b468613` (`origin/main` PR #268) and `76a659b` (`origin/main` PR #269) to keep the gate diff scoped to this task. Changelog updated in `changelog.d/hosted-retry-cap.md`.
- Evidence: `tests/test_asr_failure_setting.py` -> `44 passed in 1.91s`; targeted modules (`test_asr_failure_setting`, `test_asr_provider`, `test_asr_spend`, `test_asr_gemini`, `test_review_status`, `test_review_status_route`, `test_generate`, `test_generate_batch`) after merge -> `392 passed in 3.79s` (exit 0); `ruff check generate.py tests/test_asr_failure_setting.py` -> `All checks passed!`; full suite after final merge -> `6929 passed, 1 skipped, 4 warnings in 346.08s (0:05:46)` (exit 0); gate `git diff --name-only origin/main | PATH=<venv>:`procoder check --paths-from -`` -> exit 0, `5 clean, 0 unformatted, 0 unchecked, 0 out of scope, 52 hygiene finding(s) (0 blocking)` (`/tmp/retry4-gate-final3.txt`).

## Review

bc68092 reviewer @ code-reviewer: REJECT, verdict file reviews/20261224-hosted-retry-cap/reviewer-bc68092.json
criteria 2/3 met; not met: 2 (Video and speech-setting changes reset the count and unbilled failures do not count, but _hosted_provider_model returns '' before WMODEL loads and provider.model after for any non-Gemini hosted provider, causing retry_key mismatch in needs_work across fresh generate.py subprocesses (see S1).)

1. [S1] `generate.py:2037` — should-fix: _hosted_provider_model(provider_name) only avoids WMODEL being None for provider_name == 'gemini'. For any other registered hosted provider, needs_work() (generate.py:2342) runs in a fresh generate.py subprocess with WMODEL=None and computes provider_model='', while _record_episode_failure() runs after WMODEL is loaded and records provider_model=provider.model. Verified live: for a custom registered provider with model='custom-v2', retry_key before WMODEL != retry_key after WMODEL (gemini matches: 'gemini-transcribe-1'). Tests missed this because generate.main() runs repeatedly in one process with stale global WMODEL. While _preflight_video still skips the episode request after _load_model, every fresh sweep wastes create_provider, sweep estimate, and _load_model (which can run check_word_timestamps). Resolve the registered provider's model without relying on WMODEL, and reset generate.WMODEL = None before sweep #4 in the test.
2. [N1] `generate.py:2173` — nit: _record_episode_failure writes .dubtitles.crash.json with plain open(..., 'w') rather than common.write_json_atomic (pre-existing pattern, though it now holds persistent retry state).
3. [I1] `generate.py:2105` — info: Verified every ASRProviderError message in asr_gemini.py against _hosted_failure_billed: non-200 HTTP, missing key, missing audio, audio encode failed, inline cap, and timed out match unbilled on chunk 0, and any chunk failure after an earlier billed chunk has cost_usd > 0 (checked before unbilled). Post-request errors (no candidates, word mismatch, repetition loop, finishReason, invalid JSON, API error, empty transcript, untimed) count as strikes. Minor edge: a repetition-loop message literally containing 'timeout'/'timed out' with no usageMetadata (cost_usd=None) would be classified unbilled. Local behaviour is unchanged.
4. [I2] `tests/test_asr_failure_setting.py:471` — info: Checks: git-ro HEAD equals bc68092bafd6ac348109af2cd4db7661a62e08e0; criteria_sha256 matches baa2a171...; git-ro status clean; test-first commit c877f56 verified test-only (+206). Focused pytest (test_asr_failure_setting.py, test_asr_provider.py, test_asr_spend.py, test_asr_gemini.py) passed 142/142 (2.15s). Verified against origin/main:generate.py: 8 failed, 1 passed, 11 deselected (the 1 pass is test_local_failures_are_never_capped). Full suite and procoder check were not re-run in this review.

0604756 reviewer @ code-reviewer: PASS, verdict file reviews/20261224-hosted-retry-cap/reviewer-0604756.json
criteria 3/3 met

1. [I1] `generate.py:2043` — info: Round 1 S1 and N1 resolved: _registered_provider_model() handles ASRProvider instances, classes, and bare factories (matching before/after WMODEL loads), and _record_episode_failure() writes .dubtitles.crash.json via common.write_json_atomic().
2. [I2] `tests/test_asr_failure_setting.py:669` — info: Checks: git-ro HEAD equals 0604756c0b3bf7dc3f9c8eef6b77d9070cdaa879; criteria_sha256 matches baa2a171...; git-ro status clean; test-first commit 7d05a41 verified test-only (+100); fix commit 1d06721 strictly scoped (asr_gemini.py came purely from origin/main merge b08da61). pytest tests/test_asr_failure_setting.py passed 24/24 (0.30s). Verified the 3 in-process round 2 tests fail on bc68092:generate.py (the 4th spawns a fresh subprocess importing the worktree generate.py).

652fe84 reviewer @ reviewer: PASS, verdict file reviews/20261224-hosted-retry-cap/reviewer-652fe84.json
criteria 3/3 met

1. [N1] `generate.py:1768` — nit: _result_billed(result) returns False when result.cost_usd is None (unknown cost). Per asr_provider.py:200 and asr_gemini.py:802, a hosted transcription that succeeds while missing usageMetadata on any chunk returns cost_usd=None and keeps the estimated spend reservation. Unlike _hosted_failure_billed (which defaults unknown-cost errors to billed), a text_stages failure after such a result will not set HOSTED_BILLED_COMMIT_ATTR and _record_episode_failure will overwrite .dubtitles.crash.json without consecutive_failures. Treating cost_usd=None as billed when fallback is None and _provider_name() is not None (while keeping explicit 0.0 unbilled) would close that gap.
2. [N2] `generate.py:2150` — nit: _hosted_failure_billed still parses str(e) via anchored regexes (_REQUEST_FAILED_RE and _UNBILLED_PREFIX_RES) rather than a pure type/field contract. All 28 checked provider/transport/lookalike cases classify accurately and transcript or tag text cannot match the anchored prefixes, but eliminating message parsing completely requires adding a billed flag or pre-request/transport subclasses in asr_provider.py and asr_gemini.py, which are outside this task's Owns list.
3. [I1] `generate.py:1718` — info: _segs_to_words, _apply_audio_start_offset, and punctuation.restore run before the try block around text_stages (write_words is already caught). punctuation.restore is documented never to raise and unresolved.record catches (OSError, ValueError), so no realistic path escapes there today. Checked urllib.request.AbstractHTTPHandler.do_open: h.request wraps OSError (including connect/send timeouts) in URLError, while h.getresponse() raises TimeoutError directly, so omitting TimeoutError from _UNBILLED_TRANSPORT_KINDS accurately catches read timeouts after send.
4. [I2] `tests/test_asr_failure_setting.py:772` — info: Checks: git-ro HEAD equals 652fe84e7782894eca3af8d2d031d41833d5b4ff; criteria_sha256 matches baa2a171...; git-ro status clean before render. Commit structure: b4f9cc0 test-only (+141), 9e5d133 strictly scoped (+95/-48), 694d039 pure origin/main merge (PR #266 fix/gemini-tag-list), 652fe84 docs (+12). Tests: test_asr_failure_setting.py 40/40 (0.48s); ASR group (test_asr_failure_setting, test_asr_provider, test_asr_spend, test_asr_gemini) 217/217 (2.45s); status/generate group (test_review_status, test_review_status_route, test_generate, test_generate_batch) 166/166 (1.90s). Red-check on 0604756:generate.py: 4 failed, 12 passed, 24 deselected (text_stage_failure, repetition_loop_message, word_check_tag, read_timeout_after_send all fail). Mutants against HEAD: drop_mtime_ns, drop_beam_size, drop_api_key_env, drop_http_prefix, drop_needs_key_prefix, drop_preflight_cap failed 1 test each; drop_spend_limit_check failed 2 tests. Full suite and procoder check were not re-run in this review.

fbcb5ed reviewer @ reviewer: PASS, verdict file reviews/20261224-hosted-retry-cap/reviewer-fbcb5ed.json
criteria 3/3 met

1. [I1] `generate.py:2180` — info: Checks: git-ro HEAD equals fbcb5ed2712994ccefeb57bc69cea023fb95f0e4; criteria_sha256 matches baa2a171...; git-ro status clean before render. Commit structure: cd874e7 test-only (+70/-1), 0cbfdcf strictly scoped (generate.py +14/-3, changelog.d/hosted-retry-cap.md +1/-1), b468613/76a659b pure origin/main merges, 74c2608/a995fea/35b5b6e/fbcb5ed docs/format. pytest tests/test_asr_failure_setting.py: 44 passed in 0.34s. Red-check on 652fe84:generate.py: 3 failed, 1 passed (test_a_text_stage_failure_after_a_hosted_result_with_unknown_cost_counts_as_a_strike failed functionally; the two fallback-signature unit tests raised TypeError). Note: cd874e7/0cbfdcf have Author email xena@example.invalid (harmless, flagged for awareness). Full suite and procoder check were not re-run in this review.

fbcb5ed reviewer @ reviewer: PASS, verdict file reviews/20261224-hosted-retry-cap/reviewer-fbcb5ed.json
criteria 3/3 met

1. [I1] `generate.py:2180` — info: Checks: git-ro HEAD equals fbcb5ed2712994ccefeb57bc69cea023fb95f0e4; criteria_sha256 matches baa2a171...; git-ro status clean before render. Commit structure: cd874e7 test-only (+70/-1), 0cbfdcf strictly scoped (generate.py +14/-3, changelog.d/hosted-retry-cap.md +1/-1), b468613/76a659b pure origin/main merges, 74c2608/a995fea/35b5b6e/fbcb5ed docs/format. pytest tests/test_asr_failure_setting.py: 44 passed in 0.34s. Red-check on 652fe84:generate.py: 3 failed, 1 passed (test_a_text_stage_failure_after_a_hosted_result_with_unknown_cost_counts_as_a_strike failed functionally; the two fallback-signature unit tests raised TypeError). Note: cd874e7/0cbfdcf have Author email xena@example.invalid (harmless, flagged for awareness). Full suite and procoder check were not re-run in this review.

fbcb5ed critic @ critic: PASS, verdict file reviews/20261224-hosted-retry-cap/critic-fbcb5ed.json
criteria 3/3 met
prior findings: critic-0604756/S1 fixed, critic-0604756/N1 fixed, critic-0604756/N2 confirmed, critic-0604756/I1 confirmed, reviewer-652fe84/N1 fixed, reviewer-652fe84/N2 confirmed, reviewer-fbcb5ed/I1 confirmed

1. [N1] `generate.py:1723` — nit: A process that is killed during the text stages, rather than raising, is never counted. Examples are the OOM killer, a segfault in a native library, or SIGKILL. _commit_transcription clears the in-flight .fail marker (line 1723) and then runs text_stages, so a kill leaves no marker, no strike and no stamp. The next sweep puts the episode back in the transcribe tier, even though words.json is present (_tier_for_file finds no stamp), and bills it again. Probe: text_stages raising a BaseException subclass (which `except Exception` cannot catch, as with a kill): 5 sweeps made 5 billed requests, and words.json existed throughout. This needs a crash that repeats on the same episode, so it is unlikely; one container restart costs one extra request. Writing the strike before text_stages and clearing it on success, as the code already does for exceptions, would close it.
2. [N2] `generate.py:2154` — nit: Two narrow undercounts remain. (1) A wrapped ConnectionResetError or OSError raised while reading the reply, after the request body was sent, counts as unbilled, though the service may have processed it. (2) asr_gemini.py adds a chunk's cost to billed_cost only when the reply has usageMetadata. If chunk 1 succeeds without it and chunk 2 then gets HTTP 500, the error has cost_usd None and matches the unbilled HTTP prefix, so the billed chunk 1 is never counted. Both need a persistent failure on the same episode to repeat. Reviewer 652fe84/N2 (message prefixes still parsed) stands: a proper fix needs billed or pre-request error subclasses in asr_provider.py, outside this task's Owns.
3. [I1] `` — info: Prior findings: 0604756/S1 fixed (probe above). 0604756/N1 fixed: messages carrying transcript text are no longer substring-matched; a read timeout now counts. 0604756/N2 partly fixed: the unknown-cost, HTTP-prefix and wrapper paths are now tested; the key-field mutants were not re-run. Reviewer 652fe84/N1 (unknown cost not billed) fixed by 0cbfdcf. Checks: git-ro HEAD = fbcb5ed2712994ccefeb57bc69cea023fb95f0e4; criteria hash matches. The checkout has an uncommitted task-file change that is not mine; left alone. Diff reviewed: b4f9cc0, 9e5d133, cd874e7, 0cbfdcf (generate.py); main merges ignored. No live API calls (fake providers); probes in mktemp -d copies; nothing deleted. Module group (asr_failure_setting, asr_gemini, asr_provider, asr_spend): 226 passed. Full suite on a git-archive copy: 6929 passed, 1 skipped, 3 warnings in 340.12s.
