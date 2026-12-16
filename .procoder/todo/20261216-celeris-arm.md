# feat(tools): celeris-1.1-decision arm in the glossary bake-off

Status: closed 2026-12-16
Created: 2026-12-16
Type: code
Review: single
Assigned: freebuff
Reason: the trainer's handoff (user approved 2026-12-16): add `celeris-1.1-decision` next to `jev` (CommandCode, `typesafe/jev`) in the glossary bake-off so we can see whether it beats the Jev we actually run, on our own data. The vendor's own claim (80.2% against Jev 1.14 at 72.6%) does not count; only our bake-off does. This task builds the arm and its tests; the run is a later step by the lead.
Owns: decision_client.py, tools/glossary_bakeoff.py, tests/test_decision_client.py, tests/test_glossary_bakeoff.py, docs/glossary-bakeoff/ (one short addition about the arm), CHANGELOG.md (one [Unreleased] > Added line), .procoder/todo/20261216-celeris-arm.md
Checkout: a worktree on branch `feat/celeris-arm`, from origin/main

## Description

Follow the pattern of commit cdcd5a3 (`git show cdcd5a3`, the CommandCode arm): a provider entry in `decision_client.py` `PROVIDERS`, an `Arm` in `tools/glossary_bakeoff.py` `ARMS`, model ids valid only on that provider's URL, the key never in logs, results, stdout or stderr, and a 429 trips the breaker.

Facts from the vendor docs (a pointer, NOT a source: read https://docs.celeris.ai/ , the API reference, the Decisions page, Errors, Rate limits and Authentication yourself and use what they say; if they differ from this list, the docs win and you say so in the Result):

- Decisions endpoint: `POST https://inference.celeris.ai/celeris-1-decision/v1/decisions` (the decisions endpoint is documented under the `celeris-1-decision` base URL; the model field is `celeris-1.1-decision`). Auth `Authorization: Bearer ck_...`. `Content-Type: application/json`. Unknown request fields (e.g. `stream`) are a validation error.
- Request: `model`, `input` (string or user messages), `questions` (types `predicate`, `choice` with `choices`, `score` with `levels`). Response: `answers` in question order with `probability` (predicate) or `choice` + `probabilities` + `confidence` (choice) and `usage` (`input_tokens`, `output_tokens`, `total_tokens`).
- 429 carries `Retry-After`; retry 408/429/502/503 with backoff; a 402 means the prepaid credit is exhausted (treat as a hard stop, not a retry). No documented User-Agent rule: send the honest `USER_AGENT` the CommandCode arm sends.
- Price: input US$0.004 per million tokens, output free. The user has US$5 of credit and opted out of sample storage in the Celeris console.
- Key env var: `CELERIS_API_KEY` (the key itself is never in a prompt, task file, test, fixture or log; tests use a fake key string like `ck_test` against a fake 127.0.0.1 server).

Work:

1. **Tests first** (RED lines pasted in the Result before the fix): fake 127.0.0.1 server; provider URL and model-id validation (the celeris id is rejected on other providers' URLs and the other way round); key only from the env var named by the arm and never in any output (grep all captured output in the test); 429 trips the breaker; 402 stops cleanly; response mapping for the shapes the bake-off uses (read how the current decision arms' questions are built and what `validate_response` expects; map Celeris' response shape to it, or add a Celeris-specific validator if the shapes differ, with tests); usage tokens are captured per arm so cost can be reported.
2. The arm: `celeris` in `ARMS`, key env `CELERIS_API_KEY`, a clear NOT-RUN line when the key is missing (follow the existing wording rule: the message names the flag/variable generically and prints no key-named variable value).
3. The bake-off report must show, per arm, tokens in/out and estimated cost, and latency, so the lead can build the one-table comparison (accuracy, agreement with jev, latency, cost). If the report lacks any of these, add them without changing existing report fields.
4. Privacy: bake-off inputs are subtitle text only; do not add any code path that sends other data to Celeris.
5. Do NOT run anything against the real Celeris API; no key is available to you. The lead runs it.
6. Full suite with `.venv/bin` first on PATH (single -q, paste the summary line exactly), ruff, `procoder check` with the gate line. Commit with NO trailer, no personal names or local paths. Do not push. Report the HEAD sha.

## Acceptance criteria

- [x] `celeris` is an arm in the glossary bake-off using the Celeris decisions URL and `CELERIS_API_KEY`; its model id is accepted only on its own URL; the key never appears in any log, result, stdout or stderr (tested); 429 trips the breaker and 402 stops cleanly (tested).
- [x] The bake-off report carries tokens in/out, estimated cost and latency per arm, so jev and celeris can be compared on the same items; the response mapping is tested against the documented response shape.
- [x] RED lines for the new tests are in the Result; the full suite, ruff and `procoder check` pass; nothing outside Owns changed.

## Evidence

<!-- close-gate:begin sha256=56af8a6bef00c641c9c8329542b51f192a8437c8f35463c2bc12bc6f9fbcdb4a -->

Head: d6526d6f3b2686e4d53ecd27cc77a0e0948e5226
Criteria sha256: a46a18c32c5a783125bcea8916f09372fa2402ef2c2932c42d4cc96a0cdc1723

- reviewer: code-reviewer2; review_sha f2b54517f4f580823086731d772ef307c984b214; verdict PASS; file /home/xena/work/code/.team/reviews/20261216-celeris-arm/reviewer-f2b5451.json; findings: 0 blocker, 0 should-fix, 0 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49927567343/job/153882313925 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49927567343/job/153882314245 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49927567343/job/153882313513 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/153882598137                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49927569298/job/153911402260 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49927569298/job/153911484743 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49927569298/job/153911404263 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49927569298/job/153911404642 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49927569298/job/153911405015 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49927569298/job/153911471693 |

<!-- close-gate:end -->

## Result

Added the `celeris` decision arm to the glossary bake-off. No real Celeris API call was made and no key was used or printed; all server tests use a fake 127.0.0.1 server and a `ck_test_...` fixture key.

**What changed**

- `decision_client.py`: added the `celeris` provider (`CELERIS_URL = https://inference.celeris.ai/celeris-1-decision/v1/decisions`, `CELERIS_MODELS = {"celeris-1.1-decision"}`, disjoint from the other providers). For that provider, `decide()` builds the OpenAI Decisions request shape (`model`, `input` as a serialized string, ordered `questions` list with `choice`/`choices`, `noul` mapped to `predicate`, `score`/`levels`, no unknown fields such as `stream`), and `validate_celeris_response()` validates the documented ordered `answers` list strictly and maps it to the internal answer shape (`predicate` -> `noul`, choice `probabilities` list -> dict, score list -> dict) plus `usage`/served model. 402 is never retried; 408 joins 429/5xx as retryable per the brief. The key still comes only from the env var named by the caller and never appears in errors or logs.
- `tools/glossary_bakeoff.py`: added `Arm("celeris", "decision", "celeris-1.1-decision", decision_client.CELERIS_URL, "CELERIS_API_KEY", provider="celeris")`. Missing key now prints a `NOT RUN: arm celeris needs the API key in the environment variable CELERIS_API_KEY, which is not set` error (no key value, no fallback). A 402 row stops the run immediately after that row (no retry, no further items) with exit code 4 and a credit-exhausted message; a 429 streak trips the existing breaker (exit 3, rate limited). `cmd_score` adds `cost_summary` to the JSON report and appends a `## Tokens in/out, estimated cost, latency` table to the markdown report without changing existing report sections or fields; cost uses the public price for `celeris` (US$0.004 per million input tokens, output free) and `n/a` where no price is configured or no usage was recorded.
- `tests/test_decision_client.py`: Celeris constants/disjoint models, default URL and request shape, predicate/choice/score mapping, malformed responses fail closed, missing key, host/https binding, 127.0.0.1 fake server end-to-end, 429 Retry-After retries then HTTP 429, 402 one request no retry, 408 retry, key never in exceptions/stdout/stderr.
- `tests/test_glossary_bakeoff.py`: updated the registry/jev assertions for the new arm; Celeris arm registration and provider forwarding, startup line host, NOT RUN message, fake-server verify+acquire end-to-end (request path/auth/body/input fields, parsed answer, usage, key absent from results+stdout+stderr), 429 breaker, 402 hard stop, score report tokens in/out + estimated cost + latency.
- `docs/glossary-bakeoff/PLAN.md`: one short section about the `celeris` arm. `CHANGELOG.md`: one `[Unreleased] > Added` line.

**Vendor docs notes (docs fetched at docs.celeris.ai; docs win over the brief's pointer list)**

- Docs confirm the Decisions endpoint URL, model field `celeris-1.1-decision`, `Authorization: Bearer ck_...`, input string/user messages, ordered `questions` (`predicate`, `choice` with `choices`, `score` with `levels`), ordered `answers`, and `usage` (`input_tokens`, `output_tokens`, `total_tokens` on `/v1/decisions`).
- Differences from the pointer list: choice `probabilities` is a **list** of `{value, probability}` (mapped to the internal dict); answers are a **list** in question order with echoed `name` (mapped by position, name checked when present); `confidence` is the **rescaled** top probability (0 = even split, 1 = certainty, validated 0..1 and passed through as the arm's own confidence); docs also expose `/v1/systemone` (Jev SDK shape) — the task asked for `/v1/decisions`, so the arm uses that; docs list retries as 429/502/503 and call timeouts transient (408 is added as retryable per the brief); 402 `insufficient_quota` is explicitly "do not retry"; pricing confirms US$0.004 per million input tokens and output free.

**RED lines before the fix**

```
FAILED tests/test_decision_client.py::test_celeris_endpoint_constants_and_disjoint_model_ids
FAILED tests/test_decision_client.py::test_celeris_defaults_url_uses_its_env_key_and_sends_the_decisions_request_shape
FAILED tests/test_decision_client.py::test_celeris_predicate_maps_to_the_internal_noul_answer
FAILED tests/test_decision_client.py::test_celeris_missing_key_names_the_variable_and_makes_no_request
FAILED tests/test_decision_client.py::test_a_fake_celeris_server_sees_the_documented_request_and_the_result_maps
FAILED tests/test_decision_client.py::test_a_celeris_429_honours_retry_after_then_gives_up_and_never_leaks_the_key
FAILED tests/test_decision_client.py::test_a_celeris_402_is_a_hard_stop_without_retry
FAILED tests/test_glossary_bakeoff.py::test_the_celeris_arm_is_the_decisions_endpoint_with_its_own_key_and_model
FAILED tests/test_glossary_bakeoff.py::test_celeris_passes_its_provider_url_and_key_env_to_the_client
FAILED tests/test_glossary_bakeoff.py::test_the_startup_line_names_the_celeris_host
FAILED tests/test_glossary_bakeoff.py::test_celeris_without_its_key_is_not_run_and_names_only_the_variable
FAILED tests/test_glossary_bakeoff.py::test_celeris_end_to_end_against_a_fake_celeris_server
FAILED tests/test_glossary_bakeoff.py::test_a_celeris_429_trips_the_breaker_without_leaking_the_key
FAILED tests/test_glossary_bakeoff.py::test_a_celeris_402_stops_cleanly_on_the_first_item_without_retry_or_leak
FAILED tests/test_glossary_bakeoff.py::test_the_score_report_shows_tokens_in_out_estimated_cost_and_latency_per_arm
E   SystemExit: 2
... __main__.py run: error: argument --arm: invalid choice: 'celeris' ...
E   AssertionError: assert '## Tokens in/out, estimated cost, latency' in '# Glossary bake-off: verify-stage scores (PRODUCTION) ...'
```

**Evidence**

- Focused tests (`.venv/bin` first on PATH): `python -m pytest tests/test_decision_client.py tests/test_glossary_bakeoff.py -q` -> all dots, 0 failures (279 tests in the two files).
- Full suite (`.venv/bin` first on PATH, single `-q`): `5847 passed in 320.30s (0:05:20)` (`python -m pytest -o addopts= -q`; repo addopts already adds `-q`).
- `ruff check` and `ruff format --check`: clean on `decision_client.py`, `tools/glossary_bakeoff.py`, `tests/test_decision_client.py`, `tests/test_glossary_bakeoff.py`.
- `procoder check`: `procoder gate: 7 clean, 0 unformatted, 0 unchecked, 0 out of scope, 182 hygiene finding(s) (0 blocking)`.

### Round 2

**What changed**

- `tools/glossary_bakeoff.py`: the `NOT RUN` line now uses fixed wording that names only the arm: `NOT RUN: arm <name> needs its API key in the environment, which is not set`. No `key_env` value is interpolated. This single line is shared by all third-party arms (`celeris`, `jev`, `longcat-2.5`, `nemotron-super`), so the same rule applies to them; their tests were updated to assert the env var name is absent.
- `decision_client.py`: `decide()` key errors now use fixed wording naming the provider: `the <provider> API key is missing from the environment` and `the <provider> API key contains spaces or control characters`. No `key_env` value is interpolated. These two lines are shared by all providers (`openrouter`, `commandcode`, `celeris`), so the same rule applies to them; shared tests were updated.
- `decision_client.py`: `validate_celeris_response()` now requires `confidence` to be present and a finite number in `[0, 1]` on choice and score answers (`not _is_prob(conf)` raises `DecisionError`). Missing, `null`, string, `NaN`/`Infinity`, boolean, and out-of-range values all fail closed.
- `tests/test_decision_client.py`: updated the Celeris missing-key test and the shared key test to assert the env var name is absent and the fixed message is present; added a bad-key test; added `test_celeris_confidence_must_be_present_and_finite_in_range` (choice and score x missing, `None`, string, `NaN`, `Infinity`, `-0.1`, `1.1`, `True`).
- `tests/test_glossary_bakeoff.py`: updated the Celeris NOT RUN test to assert `CELERIS_API_KEY` is absent from stderr and that the arm name and message are present; updated the shared Jev NOT RUN test for the same rule.
- `tests/test_glossary_decision.py`: updated the shared preflight missing-key case to expect the fixed message and assert the env var name is absent from the problem text.

**RED lines before the fix**

```
FAILED tests/test_decision_client.py::test_celeris_confidence_must_be_present_and_finite_in_range[missing-choice]
FAILED tests/test_decision_client.py::test_celeris_confidence_must_be_present_and_finite_in_range[missing-score]
FAILED tests/test_decision_client.py::test_celeris_confidence_must_be_present_and_finite_in_range[None-choice]
FAILED tests/test_decision_client.py::test_celeris_confidence_must_be_present_and_finite_in_range[None-score]
FAILED tests/test_decision_client.py::test_celeris_confidence_must_be_present_and_finite_in_range[nan-choice]
FAILED tests/test_decision_client.py::test_celeris_confidence_must_be_present_and_finite_in_range[nan-score]
FAILED tests/test_decision_client.py::test_celeris_confidence_must_be_present_and_finite_in_range[inf-choice]
FAILED tests/test_decision_client.py::test_celeris_confidence_must_be_present_and_finite_in_range[inf-score]
FAILED tests/test_decision_client.py::test_celeris_missing_key_hides_the_variable_name_and_makes_no_request
FAILED tests/test_decision_client.py::test_celeris_bad_key_hides_the_variable_name
FAILED tests/test_glossary_bakeoff.py::test_a_third_party_arm_without_its_key_exits_naming_the_arm_only
FAILED tests/test_glossary_bakeoff.py::test_celeris_without_its_key_is_not_run_and_hides_the_variable_name
12 failed, 8 passed, 276 deselected in 0.68s
```

**Evidence**

- Focused tests (`.venv/bin` first on PATH): `python -m pytest -o addopts= -q tests/test_decision_client.py tests/test_glossary_bakeoff.py` -> `296 passed in 8.94s`; `tests/test_glossary_decision.py` -> `78 passed in 33.87s`.
- Full suite (`.venv/bin` first on PATH, single `-q`): `5864 passed in 318.44s (0:05:18)`.
- `ruff check` and `ruff format --check`: clean on the 5 changed files.
- `procoder check` (`.venv/bin` first on PATH; without it the gate picks `/usr/bin/pytest` and errors): `procoder gate: 5 clean, 0 unformatted, 0 unchecked, 0 out of scope, 230 hygiene finding(s) (0 blocking)`.
- No real Celeris API call was made; no key was printed.

## Review

69f5d85e8fdde238bc83d584ad60b3cbbc4d252e reviewer @ code-reviewer2: REJECT, verdict file reviews/20261216-celeris-arm/reviewer-69f5d85.json

- **F1 should-fix, `tools/glossary_bakeoff.py:1170`: the NOT-RUN line interpolates `arm.key_env`.** The task explicitly requires the missing-key wording not to interpolate a key-named variable (the MOSS/Gemini rewording rule, because CodeQL flags clear-text logging here). The line prints `... environment variable {arm.key_env} ...`; `test_celeris_without_its_key_is_not_run_and_names_only_the_variable` at `tests/test_glossary_bakeoff.py:1709` also asserts `"CELERIS_API_KEY"` in stderr, so the test encodes the violation. Use generic wording naming the arm and its key requirement, not the env var name, and update the test to assert the variable name is absent. The same interpolation appears in `decision_client.py:382/385` in `DecisionError` text; apply the same rule if exception rows are in scope.
- **F2 nit, `decision_client.py:307` and `:335`: `validate_celeris_response` accepts a missing `confidence` on choice and score answers.** The Celeris docs say choice and score answers carry `confidence` (0..1); adding it to the malformed-response tests and requiring a finite number would make the validator fail closed consistently with the documented answer shape.

Checked against the live Celeris docs: the decisions URL, `celeris-1.1-decision`, Bearer auth, `input` string/JSON, ordered `questions` (`predicate`, `choice`/`choices`, `score`/`levels`), ordered `answers`, list-form choice probabilities, score probabilities, `confidence`, usage fields, 408/429/5xx retry guidance, 402 hard stop, and input US$0.004 per million/output free all match the implementation and cost arithmetic. Provider isolation rejects the Celeris model on other hosts and other models on its host; host/https binding and loopback test allowance work; 429 honours capped Retry-After and trips the breaker; 402 makes one request and stops with exit 4; 5xx retries stay within MAX_RETRIES. The bake-off reuses the existing decision-arm privacy fields and adds no audio/file path. Focused tests: `279 passed`; full suite with `.venv/bin` first on PATH: `5847 passed in 320.94s (0:05:20)`; ruff check passed. No real Celeris API call was made.

### Round 2 (reviewer f2b5451)

f2b54517f4f580823086731d772ef307c984b214 reviewer @ code-reviewer2: PASS, verdict file reviews/20261216-celeris-arm/reviewer-f2b5451.json

F1 verified: `tools/glossary_bakeoff.py:1170` now uses the fixed `NOT RUN: arm {arm.name} needs its API key ...` wording with no `key_env`; `decision_client.py:383/385` uses the provider-name wording; the grep of the changed code finds no runtime print, raise, log or f-string interpolating `key_env` or the variable name. The tests now assert `CELERIS_API_KEY` is absent from stderr/error messages, and the shared Jev/preflight tests were updated for the shared decision_client wording. F2 verified: choice and score confidence now go through `_is_prob(conf)`; missing, null, string, NaN/Infinity, boolean and out-of-range values raise `DecisionError`, with parametrized tests for both answer types. Nothing else changed except `tests/test_glossary_decision.py:427` updating the shared preflight assertion for that wording; that test is outside the original Owns list but is the direct, test-only consequence of the shared path allowed by the brief. Focused tests: `374 passed` (296 + 78); full suite with `.venv/bin` first on PATH: `5864 passed in 326.35s (0:05:26)`; coder ruff clean; no real Celeris API call. No blocking findings.
