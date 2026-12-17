# feat(tools): opt-in Celeris explanations in the glossary bake-off

Status: closed 2026-12-17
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

- [x] `--explain` adds `x_celeris: {"explain": true}` to the request and nothing else; without it the request is unchanged (a test compares bodies).
- [x] The explanation is read from `x_celeris.explanations` by question name, length-capped and control-stripped, and stored on the row as `explanation`.
- [x] A response without, or with a malformed, `x_celeris` still yields the answer and a counted empty explanation.
- [x] `--explain` with a non-celeris arm is rejected with a clear message.
- [x] Explain rows and plain rows do not collide in a resumable results file.
- [x] Tests written first with RED lines; the full suite, `procoder check` and ruff pass; no key in any output.

## Evidence

<!-- close-gate:begin sha256=d3682299e86149463fb5051d4907ae051b0febadaccf5cd181dabe61cc61f71c -->

Head: 9d31ff343d71d05e73cd5eb22a2bf556cc263763
Criteria sha256: 367434cc5ab35cb3f4bb8b61cc9fae8610c93145a58c10af50bf3efaec4fee12

- reviewer: code-reviewer2; review_sha dd4863c93d17032d1dc277053dfb0a2fcb42d3fe; verdict PASS; file /home/xena/work/code/.team/reviews/20261216-celeris-explain/reviewer-dd4863c.json; findings: 0 blocker, 0 should-fix, 0 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49949597622/job/153957865596 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49949597622/job/153957865606 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49949597622/job/153957865128 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/153958272085                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49949605725/job/153958018618 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49949605725/job/153958018037 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49949605725/job/153958018547 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49949605725/job/153958018489 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49949605725/job/153958018647 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49949605725/job/153958018594 |

<!-- close-gate:end -->

## Result

1. What changed:

- `decision_client.py`: `decide(..., explain=True)` (celeris provider only) adds the single top-level `x_celeris: {"explain": true}` request field and returns cleaned explanations keyed by question name; accepts the `/v1/decisions` list in answer order and an object keyed by question name, caps text at 500 chars, strips control/format characters, and keeps the answer when `x_celeris` is missing or malformed.
- `tools/glossary_bakeoff.py`: `run --arm celeris --explain` (also `celeris@v2`) is allowed; other arms are rejected with a clear message. Explain mode stores a top-level `explanation` field on each row (absent when not asked; empty when missing/malformed), counts `explanations missing` in the run summary, and scrubs the key as before. Without the flag the request body is unchanged. Plain and explain rows need separate results files: an `--out` file holding the other mode is rejected, and the resumable key is `(id, arm, order, explain)`.
- `tests/test_decision_client.py`, `tests/test_glossary_bakeoff.py`: added coverage for the request body, explanation mapping and cleaning, cap, malformed/missing `x_celeris`, non-celeris rejection, mode separation and resume keys, and key scrubbing.
- `docs/glossary-bakeoff/PLAN.md`, `CHANGELOG.md`: added one paragraph and one line.

2. Evidence:

- RED before implementation: `27 failed, 301 deselected in 5.36s` and `22 failed, 306 deselected in 4.85s` (new tests; missing `explain`, `--explain`, and explain mode in resume key).
- Focused tests: `406 passed in 49.38s` (`tests/test_decision_client.py tests/test_glossary_bakeoff.py tests/test_glossary_decision.py`).
- Full suite (`.venv/bin` first on PATH): `5938 passed in 318.68s (0:05:18)`.
- Ruff: `All checks passed!`; `4 files already formatted`.
- Vendor docs re-checked at https://docs.celeris.ai/decisions.md: `/v1/decisions` returns `x_celeris.explanations` as a list in answer order; the client accepts that and an object keyed by question name.
- `procoder check` (with `.venv/bin` first on PATH): `procoder gate: 7 clean, 0 unformatted, 0 unchecked, 0 out of scope, 198 hygiene finding(s) (0 blocking)`.

3. Escalations: none. No real API calls; no push.

## Review

dd4863c93d17032d1dc277053dfb0a2fcb42d3fe reviewer @ code-reviewer2: PASS, verdict file reviews/20261216-celeris-explain/reviewer-dd4863c.json

- **I1 info, `.procoder/todo/20261216-celeris-explain.md:23`**: the criteria section uses plain `- ` bullets rather than top-level `- [ ]` checklist items, so `close-gate --criteria-hash` refuses with the message quoted in the brief. The verdict JSON uses the SHA-256 of that section's normalized text (`d0daef1414870bffcc4216697839d8238ffd460b8ebc9a93fba9159a30ebebd2`); the lead should convert the six criteria to checklist items and recompute the hash before closing.

Verified against the current task and the live Celeris docs:

- (1) Without `--explain`, `_celeris_body` returns the same body object with no `x_celeris`; with `--explain`, the only added field is `x_celeris: {"explain": true}`. Tests compare the recorded request bodies.
- (2) The docs specify `/v1/decisions` returns `x_celeris.explanations` as a list in answer order (and System One uses an object keyed by question name); `_celeris_explanations` accepts both shapes, maps lists in question/answer order, and ignores unknown keys.
- (3) `clean_explanation` caps text at 500 characters, strips Cc/Cf/Cs/Co/Zl/Zp characters, collapses whitespace, and rejects non-strings. A missing/malformed `x_celeris` leaves the answer intact, stores `explanation: ""`, and counts `explanations missing`. No explanation reaches logs or output unbounded.
- (4) Explain rows carry the top-level `explanation` field; the resume key is `(id, arm, order, explain)`, old files load as plain rows, and an `--out` file holding the other mode is rejected. Tests cover mixed keys, resumed explain rows and mode rejection.
- (5) `--explain` is accepted for `celeris` and `celeris@v2` and rejected with exit 2 for `jev`, `mercury-decide`, `longcat-2.5` and `qwen-local`.
- (6) No key-named variable is interpolated into printed or raised text on the new paths; the row-level secret scrub covers explanation text, verified by a test with the key echoed in the explanation.
- (7) Focused tests: `406 passed in 49.13s`; full suite with `.venv/bin` first on PATH: `5938 passed in 324.34s (0:05:24)`; `git diff --check` clean. No real Celeris API call was made.

dd4863c93d17032d1dc277053dfb0a2fcb42d3fe reviewer @ code-reviewer2: PASS (criteria re-hashed after the checklist conversion)
