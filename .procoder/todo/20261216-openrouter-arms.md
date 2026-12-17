# feat(tools): refresh the OpenRouter decision arms in the glossary bake-off

Status: open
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

- [ ] The two new Perplexity ids are in `ALLOWED_MODELS` and arms `pplx-decider-1.3-free`, `pplx-decider-1.2` and `jev-openrouter` run through the OpenRouter decisions path with `OPENROUTER_JEV_API_KEY`; the model id is valid only for its own provider, as before.
- [ ] A 404 from a retired model id stops the run at the first row with a clear message and is not retried per item; existing result files for the retired arms still score.
- [ ] A 429 honours `Retry-After` and trips the breaker for the new arms, as for the other arms.
- [ ] No key value and no key-named variable in any printed or raised text; a test greps captured output for a fake key.
- [ ] Tests first with RED lines (fake local server for the 404 and 429 paths); the full suite, `procoder check` and ruff pass.

## Evidence

## Result
