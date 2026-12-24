# feat(asr): choose what happens when a hosted service fails mid-run

Status: closed 2026-12-24
Created: 2026-12-23
Type: code
Review: full
Route: none
Story: #206 (epic #202, sprint 016)
Assigned: coder2 (code-coder2)
Reason: user decision: a setting; by default leave the episode and retry later, optional local turbo fallback.
Owns: generate.py, asr_provider.py, asr_spend.py, settings_registry.py, web/ and review_server.py (only to show the reason), tests/, changelog.d/, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-fail, branch `feat/asr-failure-setting`, stacked on `feat/asr-spending-limit` (#205, reviewed, merges first)
User decision (2026-12-23): fix rounds after rejections are pre-approved.

## Description

Read `~/work/code/.team/roles/coder.md`, `AGENTS.md`, `/home/xena/.agents/skills/test-driven-development/SKILL.md`. First merge origin/main into this branch and resolve.

When a hosted speech service is busy, errors, is out of credit or the spending limit is hit: by default the episode gets no subtitle, is retried on a later sweep and the reason is visible (dashboard or log). A setting turns on a fallback to local faster-whisper, and the output records that it was used (stamp/metadata), so it is visible. A different model is never used without the setting. Local backends are unaffected.

Test first: failing tests in their own commit, then implement. Gate: module tests and callers', web tests if touched, full suite once, `git diff --name-only origin/main | PATH=<venv>:$PATH procoder check --paths-from -` (venv /home/xena/work/code/DubTitlerr/.venv). One `## Result` heading. No AI trailers, don't push. Then `touch /home/xena/work/code/.team/notes/failure-setting.done`.

## Acceptance criteria

- [x] By default a failed episode gets no subtitle, is retried on a later sweep and its reason is visible.
- [x] With the fallback setting on, the episode is transcribed with local turbo and records that it was.
- [x] A different model is never used without the setting being on.
- [x] Local backend behaviour is unchanged.

## Evidence

<!-- close-gate:begin sha256=4e2d6af986365f5b273b7e8d3f59a5d075db102ba140fae1c7668462edfb1261 -->

Head: 27eaf22e332f653d1056e59d9caa8145c5ee88c4
Criteria sha256: b42fe71704889744732c043444652c627df61958d1b0907ecf3aee1024dfa2b3

- reviewer: code-reviewer; review_sha 5a129ae400016b1c783e2e94fd27cdaede811e16; verdict PASS; file /home/xena/work/code/.team/reviews/20261223-asr-failure-setting/reviewer-5a129ae.json; findings: 0 blocker, 0 should-fix, 1 nit, 1 info
- critic: critic; review_sha d29666884cc02fb8eec8f68114b2b7566b6c3af8; verdict PASS; file /home/xena/work/code/.team/reviews/20261223-asr-failure-setting/critic-d296668.json; findings: 0 blocker, 0 should-fix, 0 nit, 3 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51577547141/job/159411212697 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51577547141/job/159411212247 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51577547141/job/159411212659 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/159411475223                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51577545657/job/159411202986 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51577545657/job/159411202432 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51577545657/job/159411202762 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51577545657/job/159411202897 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51577545657/job/159411203086 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51577545657/job/159411203041 |

<!-- close-gate:end -->

## Result

**Done.** Merged `origin/main` into `feat/asr-failure-setting` cleanly (`f24b5ab`). Default hosted failures now leave the episode with no subtitle, clear `.dubtitles.fail`, write a failed `transcribe` stage record plus `crash.json`, are retried on the next sweep, and surface the reason on the Status dashboard (`failure_reason` on `/api/status`, new Reason column). `ASR_FALLBACK_TO_LOCAL` (default off, editable, `transcription`, scope `gen`, applies `next_show`) turns on a local faster-whisper fallback using `WHISPER_MODEL` (default `large-v3-turbo`); the fallback is logged and recorded in `words.json` (`fallback`), the QC sidecar (`asr_fallback` counter/event), and retained across text-tier replays. A different model is never used with the setting off; local faster-whisper and audio.cpp paths are unchanged.

### Evidence per criterion

- **By default a failed episode gets no subtitle, is retried on a later sweep and its reason is visible.** Test-first commit `94463e4` (`tests/test_asr_failure_setting.py`, `tests/test_settings_registry.py`, `tests/test_review_status_route.py`, `web/tests/browser/dashboard.spec.ts`); RED before implementation: 9 Python failures (missing `ASR_FALLBACK_TO_LOCAL`, missing `transcribe` stage, missing `failure_reason`) and both dashboard browser variants failed. `test_by_default_a_failed_episode_gets_no_subtitle_is_retried_and_shows_its_reason` passes: no `.srt`/`.ass`/words file, `.fail` absent, `_LocalWhisper.instances == []`, `crash.json` and `stages["transcribe"]` outcome `backend-unreachable` with detail `hosted service busy: out of credit`, `common.failed_stage(stem) == "transcribe"`; a second `generate.main()` after the provider recovers writes the `.srt` and clears the failed stage/crash record. `tests/test_review_status_route.py` proves `stage == "failed"`, `last_outcome == "backend-unreachable"` and `failure_reason == "hosted service busy: out of credit"` (stage detail preferred, crash `msg` fallback). Playwright dashboard test proves the Reason text renders on desktop and mobile.
- **With the fallback setting on, the episode is transcribed with local turbo and records that it was.** `test_fallback_setting_transcribes_with_local_turbo_and_records_it` passes: hosted provider fails with `out of credit`; local `WhisperModel` is constructed once with `large-v3-turbo`, `ASR_DEVICE`, `COMPUTE_TYPE`, `MODEL_DIR`; `duration_seconds` is not passed to local; `.srt` written; `words.json` contains `fallback = {used: true, provider: "failtest", backend: "faster-whisper", model: "large-v3-turbo", reason: "...out of credit...", exc_type: "ASRProviderError"}` and keeps selected `backend: "failtest"`; QC has `asr_fallback: 1` and a priority `asr_fallback` event; log says `asr fallback ... large-v3-turbo`. `test_fallback_setting_also_handles_the_monthly_spending_limit` proves the limit-refused episode falls back locally without `FATAL`, and `test_fallback_setting_handles_a_provider_that_fails_the_setup_check` proves a failing test-clip check falls back through the wrapped local model and records the reason. The batch path uses the same `_transcribe_with_fallback` for one-by-one retries and handles a hosted `ASRSpendLimitError` when fallback is on.
- **A different model is never used without the setting being on.** Default failure test asserts `_LocalWhisper.instances == []` and no fallback metadata; existing `test_provider_failure_raises_one_typed_error_and_never_falls_back_to_another_model` still passes in the targeted suite. `test_a_local_failure_is_never_retried_on_another_model` proves local decode errors propagate unchanged even with the setting on.
- **Local backend behaviour is unchanged.** `test_local_backends_are_unaffected_by_the_fallback_setting` passes with the setting on: one local `WhisperModel` instance, `.srt` written, no `fallback` in `words.json`, `asr_fallback == 0` in QC. Existing audio.cpp/spend-ledger/local-backend tests pass in the targeted suite.

### Verification commands

- Targeted Python suite (new tests + providers/spend/audiocpp/generate/batch/bake-off/review status/settings/sidecar): `464 passed in 18.46s`.
- Full Python suite: `PATH=~/work/code/DubTitlerr/.venv/bin:$PATH python -m pytest -q` exit 0 (`/tmp/fail-full-suite.txt`; one skipped).
- Web: `npm test` -> 125 pass, 0 fail; `npm run check` -> `svelte-check found 0 errors and 0 warnings`; `npm run format:check` clean; `npm run build` -> `✓ built in 1.45s`.
- Full Playwright suite: `270 passed (2.4m)` exit 0 (`/tmp/fail-playwright.txt`), including the new dashboard Reason test on desktop and mobile.
- Gate on this task's changed files (with temporary root `node_modules -> web/node_modules` symlink so prettier can load `prettier-plugin-svelte`, removed afterwards): `8 clean, 0 unformatted, 0 unchecked, 1 out of scope, 68 hygiene finding(s) (0 blocking)`, exit 0.
- Exact gate command `git diff --name-only origin/main | procoder check --paths-from -` (same symlink) gives `14 clean, 1 unformatted, 0 unchecked, 2 out of scope, 121 hygiene finding(s) (0 blocking)`, exit 1: the unformatted file and out-of-scope entries are inherited from the parent `feat/asr-spending-limit` branch (stacked base not yet in `origin/main`), not this task's files.

### Escalations

- None. Branch is local-only and not pushed (as instructed). Parent-branch files (`Dockerfile.builder`, `spend_ledger.py`, `asr_provider.py`, `tests/test_asr_spend.py`, etc.) are untouched here.

### Round 2 — critic-9832db2 fixes

All four should-fix findings addressed. Test-first commit `0d8064d` (RED: 3 new tests failed — 4 hosted episode requests instead of 1, fallback words identity provider-owned, local failure wrote a `transcribe` stage record; S4 regression tests pass on the correct code and fail on the setting-check mutants); implementation commit `91f7341`.

- **S1 — stop sending to a failing provider for the rest of the run.** `_transcribe_with_fallback` now switches `WMODEL` to `_FallbackLocalModel` after the first hosted `ASRProviderError` (no word timestamps, auth/out of credit, spending limit, ...), so later episodes in the run use the local model and the provider is not billed again. `test_an_untimed_provider_is_not_billed_for_later_episodes_with_fallback_on` (4 episodes, cached clip pass) passes: 1 hosted episode request, 4 local transcriptions, all 4 episodes carry fallback metadata and clean stages. RED before fix: 4 hosted episode requests.
- **S2 — local identity on fallback transcripts.** `write_words` now writes `model` = local `WHISPER_MODEL` (`large-v3-turbo`) and `backend` = `faster-whisper` for fallback output, keeping the hosted provider/reason under `fallback`; `_commit_transcription` uses the fallback backend for its stage metadata. `test_fallback_setting_transcribes_with_local_turbo_and_records_it` asserts `words["model"] == "large-v3-turbo"`, `words["backend"] == "faster-whisper"`, `common.read_words(stem, expect=generate.decoder_identity()) is None` under the hosted backend and not `None` under the local backend. RED before fix: model was `provider:failtest`.
- **S3 — local backend failure records unchanged.** `_record_episode_failure` writes the `transcribe` stage record only for a hosted provider `ASRProviderError`; local faster-whisper/audio.cpp failures still write only `crash.json` and clear `.fail` as before. `test_a_local_backend_failure_writes_no_transcribe_stage_record` passes: crash record present, no `transcribe` stage, `failed_stage(stem) is None`. RED before fix: `transcribe` stage with `backend-unreachable`.
- **S4 — both setting checks tested.** `test_a_provider_creation_failure_with_the_setting_off_is_fatal_and_never_uses_local` covers main's setup fallback setting check; `test_a_batch_spend_limit_with_the_setting_off_still_raises` covers `process_batch`'s spend-limit branch. Verified both kill the named mutants with temporary edits (reverted): `if _fallback_to_local_enabled():` -> `if True:` fails the provider-creation test (rc 1); `if not _hosted_fallback_enabled():` -> `if False:` fails the batch spend-limit test (rc 1).

**Escalation (S2, user's call):** should a fallback episode be re-transcribed by the hosted service once it recovers, or keep the local transcript? Current fix writes the local identity, so a delivered valid stamp still skips, while a later words-cache rebuild (text-tier/version change) under the hosted backend sees a mismatch and re-transcribes through the hosted provider (falling back local again if it still fails).

### Round 2 verification

- Targeted Python suite: `468 passed in 18.71s` (new tests + providers/spend/audiocpp/generate/batch/bake-off/review status/settings/sidecar).
- Full Python suite: `python -m pytest -q` exit 0 (`/tmp/fail-full-suite2.txt`).
- `ruff check generate.py tests/test_asr_failure_setting.py` and `ruff format --check` clean.
- Gate on this task's changed files (temporary root `node_modules -> web/node_modules` symlink for prettier, removed afterwards): `9 clean, 0 unformatted, 0 unchecked, 1 out of scope, 72 hygiene finding(s) (0 blocking)`, exit 0.

## Review

795f9ca reviewer @ code-reviewer: PASS, verdict file reviews/20261223-asr-failure-setting/reviewer-795f9ca.json
criteria 4/4 met

1. [F1] `generate.py:2235` — nit: When ASR_FALLBACK_TO_LOCAL=1 and the provider fails during setup (sweep estimate or test clip), main() wraps the local model in _FallbackLocalModel for the whole show run (retries the hosted provider on the next sweep). Reasonable to avoid hammering an outage per episode; noting for clarity.
2. [F2] `` — info: Checks: git-ro HEAD equals 795f9ca6e0f30f859ce0c734ed8d548a21992021; criteria_sha256 matches b42fe717...; git-ro status clean; merge commit f24b5ab has no conflict hunks (git-ro show --cc empty); diff f24b5ab..HEAD stays inside Owns (10 files); test-first commit 94463e4 verified test-only (+405/-1); targeted Python suite passed (300 passed in 3.68s across 9 modules); web unit tests passed via review-run (PASS, exit 0). All 5 live attack probes (ATK1-ATK5) passed. Note: stacked parent branch feat/asr-spending-limit still carries the 1 unformatted file reported in Result until rebased/merged after #205. Full Python suite, Playwright (270 passed), svelte-check, and procoder check were not re-run in this sandbox.

5a129ae reviewer @ code-reviewer: PASS, verdict file reviews/20261223-asr-failure-setting/reviewer-5a129ae.json
criteria 4/4 met

1. [F1] `generate.py:881` — nit: Because fallback words.json carries the local faster-whisper identity, SKIP_IF_SRT=1 skips re-billing/re-work, whereas SKIP_IF_SRT=0 or a TEXT_VERSION bump will see an identity mismatch against the hosted provider and re-transcribe. Matches the critic's user escalation on whether recovered hosted services should replace fallback transcripts.
2. [F2] `` — info: Checks: git-ro HEAD equals 5a129ae400016b1c783e2e94fd27cdaede811e16; criteria_sha256 matches b42fe717...; git-ro status clean; diff 9832db2..HEAD touches only 4 Owns files with Conventional Commits; test-first commit 0d8064d verified test-only (+130/-2); targeted Python suite passed (304 passed in 3.63s across 9 modules). Mutation probes confirmed both S4 guards are caught (MUT_MAIN_SETUP_GUARD: Failed; MUT_BATCH_LIMIT_GUARD: Failed). Full suite and procoder check were not re-run in this sandbox.

d296668 critic @ critic: PASS, verdict file reviews/20261223-asr-failure-setting/critic-d296668.json
criteria 4/4 met
prior findings: S1 fixed, S2 fixed, S3 fixed, S4 fixed, F1 confirmed, F2 confirmed

1. [I1] `generate.py:1686` — info: Re-billing fixed. After the first hosted failure in a run, WMODEL switches to the local fallback. Probe with an untimed provider and 4 episodes: setting on = 1 billed episode request, then 4 local transcripts (was 4 billed); setting off = 1 request, exit 2. Removing the switch fails 1 test. A transient error such as 'busy' now also sends the rest of that run local; with the setting opted in, that is the expected trade.
2. [I2] `generate.py:881` — info: Confirms reviewer 5a129ae F1, and answers the round-1 escalation in practice. After recovery, a fallback episode keeps its local transcript (my probe: 0 hosted requests on sweeps 2 and 3). It is retried on the hosted service only when something forces a re-transcribe (SKIP_IF_SRT=0 or a transcribe version bump), and then at most one billed attempt per run. If the user wants fallback episodes redone by the hosted service on recovery, that is a follow-up story.
3. [I3] `generate.py:2036` — info: Equivalent mutants: forcing the hosted check in _record_episode_failure (local backends never raise ASRProviderError; a mistyped backend exits earlier), and taking the commit backend from the provider (write_words now takes backend from the fallback identity). The new commits are Conventional Commits.
