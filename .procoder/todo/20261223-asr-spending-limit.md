# feat(asr): monthly spending limit and cost estimate for hosted speech services

Status: closed 2026-12-24
Created: 2026-12-23
Type: code
Review: full
Route: none
Story: #205 (epic #202, sprint 016)
Assigned: coder (code-coder)
Reason: the user: "a spending limit setting is vital to avoid surprise bills"; must land before Gemini (#207).
Owns: asr_provider.py, a new spend-ledger module, generate.py, settings_registry.py, web/ and review_server.py (only to show the estimate), Dockerfile.builder (COPY line), tests/, changelog.d/, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-spend, branch `feat/asr-spending-limit`
User decision (2026-12-23): fix rounds after rejections are pre-approved.

## Description

Read `~/work/code/.team/roles/coder.md`, `AGENTS.md`, `/home/xena/.agents/skills/test-driven-development/SKILL.md`, and the merged seam (`asr_provider.py`: `pre_request`, `estimate_cost`, `ASRResult.cost_usd`; note `cost_usd` is currently dropped after `_transcribe_wav`).

A monthly limit on hosted speech spending, on by default at $5, that each user sets in Settings (raise, lower or turn off). The estimated cost is shown before a large sweep, with how many episodes fit under the limit. No request is sent that would take the month's estimated spend over the limit; the ledger survives restarts and is safe with concurrent loops; retries and failed requests that may be billed count, including the setup test clip. A service with no known price says the limit cannot be enforced and requires the user to turn the limit off to use it. Local backends are unaffected.

Test first: failing tests in their own commit, record the failing run, then implement. Gate: module tests and callers', web tests if touched, full suite once, `git diff --name-only origin/main | PATH=<venv>:$PATH procoder check --paths-from -` (venv /home/xena/work/code/DubTitlerr/.venv). Keep one `## Result` heading. No AI trailers, don't push. Then `touch /home/xena/work/code/.team/notes/spending-limit.done`.

## Acceptance criteria

- [x] Settings has a monthly limit a user can change or turn off; the default is $5.
- [x] No request is sent once it would take the month's estimated spend over the limit, including after restarts and across concurrent loops; retries and billed failures count.
- [x] Before a sweep the dashboard or log shows the estimated cost and how many episodes fit under the limit.
- [x] Local turbo and audio.cpp behaviour is unchanged.

## Evidence

<!-- close-gate:begin sha256=f89008918e5d6f97a44f3d9a5375fabfec6a1e2ad1672dcb0ab4bd05a950f39a -->

Head: cd6834857cb9db7ab77242ef2b77cb5f6069fbae
Criteria sha256: 5f3dff4382f153742deea2d5f3214cfc32abc9c70815485f90cae1c34b05e562

- reviewer: code-reviewer; review_sha 7bf8812e71e4a365661f5d758fac39cfda1a76c8; verdict PASS; file /home/xena/work/code/.team/reviews/20261223-asr-spending-limit/reviewer-7bf8812.json; findings: 0 blocker, 0 should-fix, 1 nit, 1 info
- critic: critic; review_sha 6d478849c8db43884a637574cf35ca1ed0b82bdc; verdict PASS; file /home/xena/work/code/.team/reviews/20261223-asr-spending-limit/critic-6d47884.json; findings: 0 blocker, 0 should-fix, 2 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51573787143/job/159398654473 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51573787143/job/159398654423 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51573787143/job/159398654037 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/159399279456                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51573791210/job/159398664726 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51573791210/job/159398664184 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51573791210/job/159398664665 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51573791210/job/159398664672 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51573791210/job/159398664567 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51573791210/job/159398664754 |

<!-- close-gate:end -->

## Result

### Result

Outcome: added the monthly spending limit and cost estimate for hosted speech services. `ASR_MONTHLY_LIMIT_USD` is on by default at $5.00, editable in Settings (0 turns it off); every hosted request reserves its estimated cost in a durable, lock-protected monthly ledger before it is sent, including the setup test clip, retries and failed requests; no request is sent that would exceed the limit across restarts or concurrent loops; and the builder logs the sweep estimate and how many episodes fit before transcribing. Local faster-whisper/turbo and audio.cpp paths are untouched.

#### What changed

- `spend_ledger.py` (new): persistent UTC-month ledger at `CONFIG_DIR/asr-spend.json` with atomic fsync + replace writes and sidecar `flock` plus an in-process thread lock; `reserve()` refuses over-limit requests and providers with no known price while the limit is on (naming `ASR_MONTHLY_LIMIT_USD=0` to turn it off), `settle()` keeps the estimate on failure and replaces it with reported `cost_usd` on success, and `estimate_sweep()` computes estimated total and episodes that fit.
- `asr_provider.py`: `ASRProvider.run()` runs the provider's `pre_request`, reserves the estimated cost through `spend_ledger` before `transcribe()` (so overriding `pre_request` cannot bypass it), keeps the reservation on failures, settles the actual cost from `ASRResult.cost_usd` on success, and converts `SpendLimitError` into the existing redacted `ASRProviderError`. Docs updated.
- `generate.py`: added `_log_asr_sweep_estimate()` and call it in `main()` before model load/transcription; it logs estimated cost, month spent of limit, `N of M episodes fit under the limit`, or unknown-price / limit-off wording. `_load_model(provider=None)` reuses the provider created for the estimate; local paths still call `_load_model()` with no argument.
- `settings_registry.py`: added first-wave editable `ASR_MONTHLY_LIMIT_USD` (transcription, float, default 5.0, min 0, max 100000, scope `gen`, applies `next_show`) with help explaining $5 default, 0 off, and unknown-price refusal. The generic Settings UI/API expose it.
- `Dockerfile.builder`: added `spend_ledger.py` to the container COPY line.
- `changelog.d/asr-spending-limit.md`: feature and contract-change note.
- Tests: new `tests/test_asr_spend.py` (13 tests covering registry default/validation, settings API change/off, persistence across restart, month rollover, concurrent loops, failed requests + setup clip, actual `cost_usd`, unknown-price refusal with limit on and allowance with 0, sweep estimate logs and unknown-price log, main integration log before sweep, local faster-whisper and audio.cpp not touching the ledger). Updated `tests/test_settings_registry.py` first-wave list and `tests/test_asr_provider.py` fixture to turn the limit off for its no-price stub providers (spending has its own test file).

#### Test-first and verification evidence

- Failing tests committed alone first: `7c48e71` (`20261223-asr-spending-limit: failing tests for monthly spending limit`) touched only `tests/test_asr_spend.py` and `tests/test_settings_registry.py`; RED run `14 failed, 34 passed in 0.55s` (`/tmp/spend-red.txt`), including missing `spend_ledger`, missing sweep-estimate helper, missing registry key, and no limit enforcement.
- Implementation commit: `f4463bc` (`20261223-asr-spending-limit: monthly spending ledger and sweep estimate`); no push.
- Targeted suite: `tests/test_asr_spend.py tests/test_asr_provider.py tests/test_generate_batch.py tests/test_settings_registry.py tests/test_settings_api.py tests/test_settings_api_write.py tests/test_dockerfile_copy.py tests/test_settings_registry_scan.py` → `161 passed in 1.43s` (exit 0). Broader targeted run including `test_asr_result.py`, `test_generate.py` → `273 passed in 2.95s`.
- Full Python suite: `PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" python -m pytest -q` → exit 0 (`/tmp/spend-full-suite2.txt`). (First full run exposed 9 existing `test_generate_batch.py` monkeypatched `_load_model` lambdas taking no args; fixed main to call `_load_model()` unchanged when no hosted provider is selected, then reran.)
- Web unit tests (web source untouched) with temporary symlink to the main checkout's `web/node_modules` (removed afterwards): `cd web && npm test` → `122 pass, 0 fail, 2 skipped` (bundle tests skip without a built `web/dist`).
- `ruff check` on changed Python files → `All checks passed!`; `procoder format` clean on all changed files.
- Gate: `git diff --name-only origin/main | PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -` → `9 clean, 0 unformatted, 0 unchecked, 1 out of scope, 83 hygiene finding(s) (0 blocking)`, exit 0 (`/tmp/spend-gate.txt`).

#### Acceptance criteria

- [x] Settings has a monthly limit a user can change or turn off; the default is $5. Tested via registry default/validation and `PUT /api/settings` in `test_monthly_limit_setting_defaults_to_five_and_is_editable` / `test_monthly_limit_can_be_changed_or_turned_off_through_settings_api`.
- [x] No request is sent once it would take the month's estimated spend over the limit, including after restarts and across concurrent loops; retries and billed failures count. Tested by `test_requests_stop_at_the_monthly_limit_and_the_ledger_survives_restart`, `test_the_monthly_limit_rolls_over_to_a_new_month`, `test_concurrent_loops_cannot_spend_past_the_limit`, `test_failed_requests_and_the_setup_clip_count_toward_the_limit`, `test_a_successful_result_replaces_the_reservation_with_its_reported_cost`, and `test_a_service_with_no_known_price_requires_the_limit_to_be_turned_off`.
- [x] Before a sweep the dashboard or log shows the estimated cost and how many episodes fit under the limit. Tested by `test_before_a_sweep_the_log_shows_estimated_cost_and_how_many_episodes_fit`, `test_before_a_sweep_the_log_says_when_the_limit_cannot_be_enforced`, and `test_main_logs_the_sweep_estimate_before_transcribing`.
- [x] Local turbo and audio.cpp behaviour is unchanged. Existing generate/audio.cpp tests pass; `test_local_backends_never_use_the_spend_ledger` and `test_audio_cpp_backend_never_uses_the_spend_ledger` assert no ledger is created for either local backend.

#### Escalations / notes

- None outside `Owns:`.
- The estimate is shown in the builder log (the story allows "dashboard or log"); no web/review_server changes were needed beyond the registry entry that the existing Settings page renders.
- `cost_usd` is now consumed by `ASRProvider.run` to settle the reservation instead of being dropped downstream.

### Result (reviewer 126c41c fix round)

Outcome: fixed all three should-fix findings and the cost nit from `reviewer-126c41c.json`: the sweep estimate now probes and passes real audio duration, hitting the monthly limit stops the sweep with one FATAL message without marking anything failed, a ledger write failure after a billed call warns and returns the result while keeping the durable reservation, and `cost_usd=0.0`/non-numeric values can no longer erase a reservation.

#### What changed

- `generate.py`: `_log_asr_sweep_estimate()` probes each episode with `media_duration(video)` (falling back to `duration_seconds=None` on probe failure) and passes it in `ASRRequest(duration_seconds=...)`; main catches `ASRSpendLimitError` in the transcript loop (and batch loops) to remove `.dubtitles.fail`, log one `FATAL:` message and exit 2 without `_record_episode_failure` or a crash file, so later episodes are not extracted or billed.
- `asr_provider.py`: added `ASRSpendLimitError(ASRProviderError)` and `run()` now raises it for `SpendLimitError`; `_settle_quietly()` wraps every settle call (success and failure paths), catches ledger write errors, logs a redacted `WARNING:` and returns the already-billed `ASRResult` while the durable estimated reservation remains on disk; docs state providers must report `cost_usd=None`, not `0.0`, when unknown.
- `spend_ledger.py`: `_cost()` accepts only finite non-negative int/float (rejects bools and numeric strings); `_reported_cost()` treats `0.0`, negative, non-numeric and missing values as unknown so `settle()` keeps the estimated reservation instead of zeroing it; `settle()` docstring documents the `None` contract.
- `changelog.d/asr-spending-limit.md`: updated to mention measured-duration estimates, sweep stop on limit, write-failure handling and zero-cost safety.
- `tests/test_asr_spend.py`: added failing tests for real-duration estimation, mid-sweep limit stop/no failed markers/no later extraction, ledger write failure after billed call, and `cost_usd=0.0`/numeric-string reservation preservation.

#### Test-first and verification evidence

- Failing tests committed alone first: `a786859` (`20261223-asr-spending-limit: failing tests for reviewer findings`) touched only `tests/test_asr_spend.py`; RED run `4 failed, 13 passed in 0.39s` (`/tmp/spend2-red2.txt`).
- Implementation commit: `fe897f1` (`20261223-asr-spending-limit: fix reviewer findings`); no push.
- Targeted suite (`test_asr_spend`, `test_asr_provider`, `test_generate_batch`, `test_asr_audiocpp`, `test_asr_result`, `test_generate`, `test_settings_registry`, `test_settings_api`, `test_dockerfile_copy`, `test_settings_registry_scan`) → `322 passed in 3.92s` (exit 0); `tests/test_asr_spend.py` → `17 passed in 0.59s`.
- Full Python suite: `PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" python -m pytest -q` → exit 0 (`/tmp/spend2-full-suite.txt`).
- `ruff check` on changed Python files → `All checks passed!`; `procoder format` clean on changed files.
- Gate: `git diff --name-only origin/main | PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -` → `9 clean, 0 unformatted, 0 unchecked, 1 out of scope, 88 hygiene finding(s) (0 blocking)`, exit 0 (`/tmp/spend2-gate.txt`).

#### Acceptance criteria

- [x] Settings has a monthly limit a user can change or turn off; default $5 unchanged (registry/API tests still pass).
- [x] No request is sent over the limit; mid-sweep refusal stops immediately with exit 2 and marks nothing failed; retries/billed failures and setup clip still count; ledger write failure keeps the reservation and returns the billed result.
- [x] Before a sweep the log shows estimated cost using real measured audio duration and how many episodes fit under the limit.
- [x] Local turbo and audio.cpp behaviour unchanged (existing tests and ledger-isolation tests pass).

#### Escalations / notes

- None outside `Owns:`.

### Critic fix (round 3)

Outcome: fixed critic REJECT `93b64a6` (`critic-93b64a6.json`). Added a separate-process flock race test, corrupt/unreadable-ledger refusal and batch limit-stop tests, made zero cost estimates refuse like unknown prices while the limit is on (never a $0 reservation), and documented the no-internal-retry rule in the provider contract.

#### What changed

- `spend_ledger.py`: `reserve()` now treats a zero estimate like `None` while `ASR_MONTHLY_LIMIT_USD` is on: it raises the no-known-price `SpendLimitError` before any request and writes no $0 entry; with the limit off both return `None` without writing a zero reservation. Added `_no_known_price_error()` and updated the module/reserve docs.
- `asr_provider.py`: module and `ASRProvider` contract docstrings, plus `estimate_cost()` and `transcribe()` docstrings, now state that zero estimates are invalid/treated as unknown while the limit is on and that providers must not retry inside `transcribe()`; every retry is separately billed and must be routed through `run()`.
- `changelog.d/asr-spending-limit.md`: records zero-estimate refusal and the no-internal-retry contract.
- `tests/test_asr_spend.py`: added tests for 6 separate processes x 60 reservations of $0.01 against a $1.00 limit, corrupt JSON / invalid shape / unreadable directory ledgers refusing without resetting spend, `_batch_transcribe` stopping with exit 2 on `ASRSpendLimitError`, zero-estimate refusal while on and allowance while off, and the no-internal-retry docstring.

#### Evidence

- **Test-first commit:** `fb82303` (`test(asr): cover spending-limit critic safety paths and zero estimates`), tests only (`tests/test_asr_spend.py`, +146 lines). RED run: `tests/test_asr_spend.py` → `2 failed, 20 passed` (zero-estimate test `DID NOT RAISE ASRProviderError`; docstring test missing `retry`/`run()`).
- **Mutation checks for the two safety paths (temporary patches, reverted):**
  - Removing the `fcntl.flock` acquisition made `test_cross_process_loops_cannot_spend_past_the_limit` fail: `AssertionError: accepted 360 reservations against a $1.00 limit at $0.01 each` (exit 1).
  - Treating a corrupt ledger as an empty ledger made `test_an_unreadable_or_invalid_ledger_refuses_instead_of_resetting_spend` fail: `DID NOT RAISE ASRProviderError` (exit 1).
  - Making the `_batch_transcribe` `ASRSpendLimitError` handler never match made `test_batch_path_stops_the_sweep_on_the_spending_limit` fail: `DID NOT RAISE SystemExit` (exit 1).
- **Fix commit:** `6966a4c` (`fix(asr): refuse zero cost estimates and document no internal retries`), no push.
- **Targeted suite:** `tests/test_asr_spend.py tests/test_asr_provider.py tests/test_asr_result.py tests/test_generate.py tests/test_generate_batch.py tests/test_asr_audiocpp.py tests/test_settings_registry.py tests/test_settings_api.py tests/test_settings_api_write.py tests/test_dockerfile_copy.py tests/test_settings_registry_scan.py` → `359 passed in 4.00s`.
- **Full Python suite:** `PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" python -m pytest -q` → exit 0 (`/tmp/spend-full-suite3.txt`).
- **Lint/format:** `ruff check` on changed Python files → `All checks passed!`; `ruff format` clean.
- **Gate:** `git diff --name-only $(git merge-base HEAD origin/main)..HEAD | PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -` → `9 clean, 0 unformatted, 0 unchecked, 1 out of scope, 92 hygiene finding(s) (0 blocking)`, exit 0 (`/tmp/spend3-gate-own.txt`). `origin/main` has advanced past this branch (3eb0a7c); `git diff --name-only origin/main` therefore also names 3 files that exist only on main and are absent here (`UNCHECKED`), so the gate was scoped to the branch merge-base. Hygiene findings are info-only.

#### Escalations / notes

- No web/review_server files were touched, so web tests were not run.
- No escalation items outside `Owns:`.

## Review

126c41c reviewer @ code-reviewer: REJECT, verdict file reviews/20261223-asr-spending-limit/reviewer-126c41c.json
criteria 2/4 met; not met: 2 (The ledger itself is strong (multi-process flock race 5/5 exact at spend=3.0, UTC rollover immune to TZ=America/New_York, all 6 corrupt ledger shapes fail closed, under-estimate settle blocks next request). However, F2 (asr_provider.py:150, generate.py:2039): a mid-sweep spend limit refusal is downgraded to generic ASRProviderError, so generate.main() does NOT stop — it extracts and bills subsequent cheaper episodes. F3 (asr_provider.py:158): an unhandled SpendLimitError from settle() after a billed transcribe() drops the already-billed ASRResult, causing a retry and double-billing on the next sweep.), 3 (F1 (generate.py:386): _log_asr_sweep_estimate() calls provider.estimate_cost(ASRRequest(audio_path=str(video))) with duration_seconds=None. Verified directly: a duration-priced provider (request.duration_seconds * 0.01) logs 'estimated cost unknown; 0 of 1 episodes fit under the limit', and a mock provider whose 10s episode costs $0.50 logged '$0.20; 2 of 2 fit'.)

1. [F1] `generate.py:386` — should-fix: _log_asr_sweep_estimate() calls provider.estimate_cost(ASRRequest(audio_path=str(video))) with duration_seconds=None. Every real duration-priced hosted speech provider (Gemini, Fish, Google STT, OpenAI) prices by audio duration and returns None when duration_seconds is missing. Verified directly in probe: (a) a duration-priced provider logged 'estimated cost unknown; 0 of 1 episodes fit under the limit'; (b) a provider returning $0.50 for 10s and $0.10 otherwise logged '$0.20; 2 of 2 episodes fit under the limit'. Fix: probe duration with media_duration(video) (falling back to None on probe failure) and pass duration_seconds to ASRRequest in _log_asr_sweep_estimate(), and add a duration-priced provider test.
2. [F2] `asr_provider.py:150` — should-fix: When the monthly spending limit is hit mid-sweep, generate.main() does not stop the sweep. ASRProvider.run() turns SpendLimitError into plain ASRProviderError (not a subclass), so main() catches it in the generic per-episode except block, marks the episode as failed, and keeps calling extract_wav and transcribe on every remaining episode. Verified directly in probe: under a $0.35 limit (clip $0.01 -> $0.10 actual), ep1 ($0.50) was refused with 'ERROR ASRProviderError monthly ASR spending limit $0.35 would be exceeded', then ep2 ($0.10) was extracted, transcribed, and returned ok (extracted=['ep1.mkv', 'ep2.mkv'], transcribed=[('clip.wav', None), ('a.wav', 1.0)]). Fix: raise an ASRSpendLimitError(ASRProviderError) subclass (matching ASRWordTimestampsError) and catch it in generate.main() to remove .fail, log FATAL, and exit 2 immediately.
3. [F3] `asr_provider.py:158` — should-fix: Post-transcribe spend_ledger.settle(reservation, cost_usd=result.cost_usd) runs outside any try/except. Verified directly in probe: if settle() raises SpendLimitError (e.g. disk full or read-only mount after transcribe() succeeded), raw SpendLimitError escapes (violating the single ASRProviderError boundary) and the already-billed ASRResult is discarded — causing the next sweep to re-send and double-bill the episode. Fix: catch spend_ledger.SpendLimitError around the success-path settle(), log a warning (the durable reservation at the estimated cost remains on disk), and return result.
4. [F4] `spend_ledger.py:153` — nit: settle() accepts cost_usd=0.0 and replaces the reservation with 0.0 (verified: $2.00 reservation -> 0.0 spend); document clearly that providers must return cost_usd=None (not 0.0) when actual cost is unknown. Also _cost() accepts numeric strings like '0.5' instead of requiring int/float.
5. [F5] `spend_ledger.py:71` — nit: Deleting CONFIG_DIR/asr-spend.json mid-month resets recorded spend to $0.00 (unavoidable with a single local file). Note: reserve() still writes entries when ASR_MONTHLY_LIMIT_USD=0, which is good because re-enabling the limit mid-month sees prior spend.
6. [F6] `` — info: Checks: git-ro HEAD equals 126c41cfde68ac715ac6da98834eefc18d396819; criteria_sha256 matches 5f3dff43...; git-ro status clean; diff origin/main...HEAD stays inside Owns (10 files); test-first commit 7c48e71 verified test-only (tests/test_asr_spend.py, tests/test_settings_registry.py, +309/-1); targeted suite passed (296 passed in 3.38s). Red-team probes passed: 10-process flock race exact (5 ok, 5 refused, spend=3.0); UTC month rollover immune to TZ=America/New_York (2026-12 -> 2027-01); invalid limits (-1, nan, inf, -inf, abc, true) refused; all 6 corrupt ledger shapes (empty, bad_json, list_shape, neg_amount, bool_amount, nan_amount) fail closed; under-estimate settle ($1 -> $6) blocks next request; invalid cost estimates (-1.0, nan, inf, True) refused. Full Python suite, web unit tests, and procoder check from Result were not re-run in this sandbox.

48d8ea7 reviewer @ code-reviewer: PASS, verdict file reviews/20261223-asr-spending-limit/reviewer-48d8ea7.json
criteria 4/4 met

1. [F1] `spend_ledger.py:71` — nit: Deleting CONFIG_DIR/asr-spend.json mid-month resets recorded spend to $0.00 (carried over from round 1; unavoidable single-file limit).
2. [F2] `` — info: Checks: git-ro HEAD equals 48d8ea72fef6b949a70e15e266e4a05285a8c131; criteria_sha256 matches 5f3dff43...; git-ro status clean; diff origin/main...HEAD stays inside Owns (10 files); test-first commit a786859 verified test-only (tests/test_asr_spend.py, +144 lines); targeted suite passed (300 passed in 3.53s across 10 modules). Direct probes verified: media_duration(nonexistent) is None; settle(0.0) and settle('0.5') keep reservation ($2.0); reserve('0.5') refused; _settle_quietly() redacts API key in WARNING and returns ASRResult. Full Python suite, web tests, and procoder check from Result were not re-run in this sandbox.

7bf8812 reviewer @ code-reviewer: PASS, verdict file reviews/20261223-asr-spending-limit/reviewer-7bf8812.json
criteria 4/4 met

1. [F1] `spend_ledger.py:242` — nit: estimate_sweep([0.0], limit_usd=5.0, spent_usd=0.0) still returns known_price=True and fits=1, even though reserve() now treats a 0.0 estimate as unknown price and refuses it while the limit is on. Using _reported_cost() inside estimate_sweep() keeps the pre-sweep log consistent with reserve().
2. [F2] `` — info: Checks: git-ro HEAD equals 7bf8812e71e4a365661f5d758fac39cfda1a76c8; criteria_sha256 matches 5f3dff43...; git-ro status clean; Conventional Commits used (fb82303, 6966a4c, 7bf8812); test-first commit fb82303 verified test-only (tests/test_asr_spend.py, +146 lines); targeted suite passed (305 passed in 3.70s across 10 modules). Mutation probes confirmed: no-op fcntl.flock caught (360 reservations accepted vs 100); empty-on-corrupt _read_ledger caught (DID NOT RAISE ASRProviderError). Full suite and procoder check were not re-run in this sandbox.

6d47884 critic @ critic: PASS, verdict file reviews/20261223-asr-spending-limit/critic-6d47884.json
criteria 4/4 met
prior findings: S1 fixed, S2 fixed, N1 fixed, N3 fixed, F1 confirmed, F2 confirmed

1. [N1] `spend_ledger.py:254` — nit: Confirms reviewer 7bf8812 F1: estimate_sweep([0.0, 0.0, 0.0], limit 5.0) reports known_price True, cost $0.00 and 3 of 3 fit, while reserve() refuses every one of those requests. The pre-sweep log is misleading but spend-safe. Treat a zero estimate as unknown here too.
2. [N2] `spend_ledger.py:122` — nit: Nothing tests that a ledger entry with an invalid amount refuses: making _spent_for skip such entries keeps all 255 targeted tests green, which would under-count a hand-edited or damaged ledger.
3. [I1] `` — info: Carried and still by design: real spend can pass the limit by one request's under-estimate; the sweep estimate is logged per show. Internal provider retries are now forbidden by the provider contract (docstrings and changelog). The new commits are Conventional Commits.
