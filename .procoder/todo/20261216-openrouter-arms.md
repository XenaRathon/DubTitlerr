# feat(tools): refresh the OpenRouter decision arms in the glossary bake-off

Status: closed 2026-12-17
Created: 2026-12-16
Type: code
Review: single
Assigned: freebuff
Reason: the user wants a third model family compared against Jev and Celeris on the same items (issue #152). A live probe on 2026-12-16 found which OpenRouter decisions-API model ids answer: `perplexity/pplx-decider-v1.3:free` 200, `perplexity/pplx-decider-v1.2` 200, `upstage/solar-decide-flash` 200, `openai/gpt-6-luna-decisions` 200, `typesafe/jev-1.13` 200; `inception/mercury-decide` and `:free` 404, `perplexity/pplx-decider-v1.3` (paid id) 404, and the current `pplx-decider-v1.1-27b` arm 404. `respan/span-01-lite` returns 400 on a plain choice question (it uses its own question form; leave it alone).
Owns: decision_client.py, tools/glossary_bakeoff.py, tests/test_decision_client.py, tests/test_glossary_bakeoff.py, docs/glossary-bakeoff/PLAN.md (a short paragraph), CHANGELOG.md (one line)
Checkout: a worktree on branch `feat/openrouter-arms`, from origin/main

## Description

Follow the existing OpenRouter arms in `tools/glossary_bakeoff.py` (`_DECISIONS`, `_JEV_KEY` = the `OPENROUTER_JEV_API_KEY` environment variable) and `ALLOWED_MODELS` in `decision_client.py`.

- Add `perplexity/pplx-decider-v1.3:free` and `perplexity/pplx-decider-v1.2` to `ALLOWED_MODELS` and add arms `pplx-decider-1.3-free` and `pplx-decider-1.2`. Add an arm `jev-openrouter` for `typesafe/jev-1.13` (already allowed, no arm yet) so OpenRouter's Jev can be compared with CommandCode's `jev`.
- The arms whose model ids now answer 404 (`mercury-decide`, `pplx-decider` v1.1-27b) stay selectable but are marked retired: a run says so up front and stops at the first 404 with a clear "model id not found, likely retired" message rather than burning a retry loop per item, and the 404 counts as a stop for the run, not a per-item miss. Do not delete them (old result files must still score).
- A `:free` model is rate limited: honour `Retry-After` on a 429 as the other arms do and keep the existing breaker.
- The key never appears in any output, no key-named variable in printed or raised text (same rule as the Celeris arm). No real API calls from the coding step.

## Acceptance criteria

- [x] The two new Perplexity ids are in `ALLOWED_MODELS` and arms `pplx-decider-1.3-free`, `pplx-decider-1.2` and `jev-openrouter` run through the OpenRouter decisions path with `OPENROUTER_JEV_API_KEY`; the model id is valid only for its own provider, as before.
- [x] A 404 from a retired model id stops the run at the first row with a clear message and is not retried per item; existing result files for the retired arms still score.
- [x] A 429 honours `Retry-After` and trips the breaker for the new arms, as for the other arms.
- [x] No key value and no key-named variable in any printed or raised text; a test greps captured output for a fake key.
- [x] Tests first with RED lines (fake local server for the 404 and 429 paths); the full suite, `procoder check` and ruff pass.

## Evidence

<!-- close-gate:begin sha256=6adba03753474469d0394273964c9b06883c0c319f178f977a8a501b56d0c2ae -->

Head: d10937015e1c20c3c1f5b88c92cbfa7cb56624fd
Criteria sha256: 03f1d3b41c498fb8fd044f9b17341c2a45de396cd9dec30084ef02dd566b7575

- reviewer: code-reviewer2; review_sha 4a4ca30c9080a15d4a245f301ddfe485186e1fdb; verdict PASS; file /home/xena/work/code/.team/reviews/20261216-openrouter-arms/reviewer-4a4ca30.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49970194518/job/154026282082 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49970194518/job/154026282494 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49970194518/job/154026282402 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/154026538631                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49970197491/job/154026285861 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49970197491/job/154026286069 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49970197491/job/154026285419 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49970197491/job/154026286012 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49970197491/job/154026285982 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49970197491/job/154026286137 |

<!-- close-gate:end -->

## Result

1. What changed:

- `decision_client.py`: added `perplexity/pplx-decider-v1.3:free` and `perplexity/pplx-decider-v1.2` to `ALLOWED_MODELS` (OpenRouter only; the provider sets stay disjoint).
- `tools/glossary_bakeoff.py`: added arms `pplx-decider-1.3-free`, `pplx-decider-1.2` and `jev-openrouter` (OpenRouter, `OPENROUTER_JEV_API_KEY`). Added `Arm.retired`; `mercury-decide` and `pplx-decider` stay selectable and score old result files, are marked retired, say so up front in a run warning, and stop at the first HTTP 404 (`model id not found, likely retired`, exit 5) without looping over the remaining items; the 404 error row is the first row only. Existing 402 stop (exit 4), 429 `Retry-After` handling and breaker (exit 3) are unchanged and cover the new arms.
- `tests/test_decision_client.py`: updated the allowlist size and added tests that the two new Perplexity ids are allowed on OpenRouter only (rejected for CommandCode and Celeris, and vice versa).
- `tests/test_glossary_bakeoff.py`: updated the registry test and added fake-local-server tests for the three new arms (end-to-end on the shared key, startup line, missing-key message hides the variable name), the retired flags and old-result scoring, 404 stop at the first item with message, and 429 with `Retry-After` honouring plus the breaker for the new arms; captured output and result files are grepped for the fake key and the env variable name.
- `docs/glossary-bakeoff/PLAN.md`: one short paragraph on the refreshed arms and retired handling.
- `CHANGELOG.md`: one line under `[Unreleased] > Added`.

2. Evidence:

- RED before implementation: `PATH="$PWD/.venv/bin:$PATH" pytest tests/test_decision_client.py tests/test_glossary_bakeoff.py -q` -> 14 failed:
  `test_an_unknown_model_is_rejected_before_any_request`, `test_the_new_perplexity_ids_are_allowed_on_openrouter_only[perplexity/pplx-decider-v1.3:free]`, `...[perplexity/pplx-decider-v1.2]`, `test_the_registry_names_every_arm_with_its_endpoint_and_key`, `test_the_new_openrouter_arms_and_the_retired_ones_are_marked_in_the_registry`, `test_a_new_openrouter_arm_runs_end_to_end_on_the_shared_key_and_server[pplx-decider-1.3-free]`, `...[pplx-decider-1.2]`, `...[jev-openrouter]`, `test_a_new_openrouter_arm_without_its_key_is_not_run_and_never_names_the_variable`, `test_a_404_from_a_retired_arm_stops_the_run_at_the_first_item_and_says_likely_retired[mercury-decide]`, `...[pplx-decider]`, `test_a_429_honours_retry_after_and_trips_the_breaker_for_the_new_arms[pplx-decider-1.3-free]`, `...[pplx-decider-1.2]`, `...[jev-openrouter]`.
- Focused tests: `PATH="$PWD/.venv/bin:$PATH" pytest tests/test_decision_client.py tests/test_glossary_bakeoff.py` -> `344 passed in 18.34s`.
- Full suite (`.venv/bin` first on PATH, single `-q`): `PATH="$PWD/.venv/bin:$PATH" pytest` -> `5954 passed in 316.41s (0:05:16)`.
- `procoder check` (with `.venv/bin` first on PATH): `procoder gate: 6 clean, 0 unformatted, 0 unchecked, 0 out of scope, 226 hygiene finding(s) (0 blocking)`, exit 0.
- Ruff: `PATH="$PWD/.venv/bin:$PATH" ruff check .` -> `All checks passed!`; `ruff format --check decision_client.py tools/glossary_bakeoff.py tests/test_decision_client.py tests/test_glossary_bakeoff.py` -> `4 files already formatted`. `git diff --check` clean.
- No real API calls: tests use fake 127.0.0.1 servers and a fake test key only.

3. Escalations: none. No push made.

## Review

4a4ca30c9080a15d4a245f301ddfe485186e1fdb reviewer @ code-reviewer2: PASS, verdict file reviews/20261216-openrouter-arms/reviewer-4a4ca30.json
