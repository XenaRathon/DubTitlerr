# feat(tools): celeris-1.1-decision arm in the glossary bake-off

Status: open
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

- [ ] `celeris` is an arm in the glossary bake-off using the Celeris decisions URL and `CELERIS_API_KEY`; its model id is accepted only on its own URL; the key never appears in any log, result, stdout or stderr (tested); 429 trips the breaker and 402 stops cleanly (tested).
- [ ] The bake-off report carries tokens in/out, estimated cost and latency per arm, so jev and celeris can be compared on the same items; the response mapping is tested against the documented response shape.
- [ ] RED lines for the new tests are in the Result; the full suite, ruff and `procoder check` pass; nothing outside Owns changed.

## Evidence

## Result
