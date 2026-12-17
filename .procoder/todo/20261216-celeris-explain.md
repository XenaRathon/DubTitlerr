# feat(tools): opt-in Celeris explanations in the glossary bake-off

Status: open
Created: 2026-12-16
Type: code
Review: single
Assigned: freebuff
Reason: the Celeris API can return one sentence per question saying why it picked its answer (`x_celeris.explain`). In the bake-off (issue #152) Celeris answered `none` where Jev picked a wiki title in 34 of 42 disagreements; the explanations would show why. Opt-in only, because explanations make requests slower.
Owns: decision_client.py, tools/glossary_bakeoff.py, tests/test_decision_client.py, tests/test_glossary_bakeoff.py, docs/glossary-bakeoff/PLAN.md (one short paragraph), CHANGELOG.md (one line)
Checkout: a worktree on branch `feat/celeris-explain`, from origin/main

## Description

Follow the existing `celeris` arm (#151). Vendor docs: https://docs.celeris.ai/ (re-verify the "Celeris extensions" page before coding; do not trust this text over the docs). Per the docs, one optional top-level request object `x_celeris` takes `explain: true`; the response then carries the sentences in `x_celeris.explanations`, keyed by question name.

- `run --arm celeris --explain` (flag only valid for the celeris arms; an error for any other arm). Without the flag the request body is byte-for-byte what it is today (`x_celeris` never sent).
- Store the explanation sentence in the result row (a new `explanation` field, absent when not asked) and nowhere else. Treat it as untrusted text: cap its length, strip control characters, never interpret it. A missing or malformed `x_celeris` in the response must not fail the row: the answer stands and `explanation` is empty, with a counter reported at the end of the run.
- A different results file per mode: the resumable key must not let an explain row and a plain row collide (say how you did it).
- The API key must never appear in any output, as before. No real API calls from the coding step.

## Acceptance criteria

- `--explain` adds `x_celeris: {"explain": true}` to the request and nothing else; without it the request is unchanged (a test compares bodies).
- The explanation is read from `x_celeris.explanations` by question name, length-capped and control-stripped, and stored on the row as `explanation`.
- A response without, or with a malformed, `x_celeris` still yields the answer and a counted empty explanation.
- `--explain` with a non-celeris arm is rejected with a clear message.
- Explain rows and plain rows do not collide in a resumable results file.
- Tests written first with RED lines; the full suite, `procoder check` and ruff pass; no key in any output.

## Evidence

## Result
