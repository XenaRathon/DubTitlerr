# feat(tools): Gemini entrant sets maxOutputTokens and keeps failed responses on disk (#68)

Status: closed 2026-12-15
Created: 2026-12-15
Type: code
Review: single
Assigned: coder3
Reason: On Kaguya Demucs vocals, gemini-transcribe-1 ended chunk 11 of 12 with finishReason MAX_TOKENS twice, and nobody could see the text (a repetition loop is suspected). The harness sends no maxOutputTokens and Google documents no default; the documented ceiling for gemini-transcribe-1 is 262,144 output tokens (AI Studio model page, "Token and audio limits"). homelab will rerun that chunk set once this merges.
Issue: XenaRathon/DubTitlerr#68
Owns: tools/asr_bakeoff.py (the Gemini entrant, its request body, its chunk-failure path and its flag only), tests/test_asr_bakeoff.py, docs/asr-bakeoff/README.md (one short paragraph), CHANGELOG.md (one [Unreleased] > Added line), .procoder/todo/20261215-gemini-max-tokens.md
Checkout: a worktree on branch `feat/gemini-max-tokens`, from origin/main

## Description

Other branches edit this file; keep the diff small and local, and don't reformat anything else.

1. Add a flag `--gemini-max-output-tokens` (int, must be positive) that sets `generationConfig.maxOutputTokens` in `_gemini_body`. Default 262144 (the documented ceiling). The log line for the entrant states the value used and whether it came from the default (visible defaults); the report records it.
2. When a chunk ends with a non-STOP finishReason (`ApiIncompleteResponse`, around line 2406), write the raw response to `<cache dir>/failed/<episode>-chunk<N>-<UTC timestamp>.json` before raising: finishReason, usageMetadata and the response text (and nothing else: no API key, no request headers, no URL query string). Use the existing cache dir the Gemini entrant already uses. The failed chunk stays uncached so a rerun retries it. A write failure is logged and never masks the original error.
3. Tests (no network): the flag reaches the request body, default and override; non-positive values are rejected; a MAX_TOKENS response leaves a failed/ file with the three fields and no key; the chunk is not cached; an unwritable failed dir logs and still raises the original error.
4. Full suite with `.venv/bin` first on PATH, a single -q, paste the summary line exactly, run procoder check and paste the gate line. Commit with NO trailer of any kind, no personal names or local paths. Do not push. Report the HEAD sha.

## Acceptance criteria

- [x] `--gemini-max-output-tokens` (default 262144, positive only) sets generationConfig.maxOutputTokens; the log and report state the value and that it is the default when it is.
- [x] A non-STOP finishReason writes `failed/<episode>-chunk<N>-<ts>.json` with finishReason, usageMetadata and text only (no secrets), leaves the chunk uncached, and a write failure never masks the original error.
- [x] Tests cover the flag, the rejection, the failed file, the uncached chunk and the unwritable dir; the full-suite summary line and gate are pasted exactly; `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

<!-- close-gate:begin sha256=6eb0dfd78b3a80160e7cbd33076b7bda675e88af6820c579b85f7d4874b8f81a -->

Head: 1f3fc05aedbe0330d4a068e93f203b6328bcae18
Criteria sha256: 6d2911aadcc2db2cd8c3e429fef66093a8678fc2173cd2a08a0c5e45ee402ef6

- reviewer: code-reviewer3; review_sha 1f3fc05aedbe0330d4a068e93f203b6328bcae18; verdict PASS; file /home/xena/work/code/.team/reviews/20261215-gemini-max-tokens/reviewer-1f3fc05.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49571854757/job/152639247262 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49571854757/job/152639247816 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49571854757/job/152639247716 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/152639669840                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49571848452/job/152651621571 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49571848452/job/152651620421 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49571848452/job/152651617073 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49571848452/job/152651622805 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49571848452/job/152651701354 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49571848452/job/152651744346 |

<!-- close-gate:end -->

## Result

HEAD at verification: `4d7d0b0`.

What changed:

- `tools/asr_bakeoff.py`: added `GEMINI_MAX_OUTPUT_TOKENS_DEFAULT = 262144` and `--gemini-max-output-tokens` (positive int, rejected by argparse and by `run_gemini`), threaded through `run_entrant`/`run_gemini` into `_gemini_body`'s `generationConfig.maxOutputTokens`. The entrant log states `maxOutputTokens=<value>` and appends `(default)` when the default is used; the report entry records `gemini_max_output_tokens` and `gemini_max_output_tokens_source` (`default` or `flag`), derived from the same flag-presence decision as the log. On `ApiIncompleteResponse` (non-STOP finishReason), `_write_failed_gemini_response` writes `<cache dir>/failed/<episode>-chunk<N>-<YYYYMMDDTHHMMSSZ>.json` containing only `finishReason`, `usageMetadata` and `text`; the chunk remains uncached, the run still records the original incomplete-response error, and a write failure is logged without replacing that error.
- `tests/test_asr_bakeoff.py`: tests for default/override request bodies and logs, report recording of both the value and its `default`/`flag` source, CLI/runner flag plumbing, non-positive rejection, failed-file contents/no secrets/uncached rerun, and unwritable failed-dir logging with the original error preserved.
- `docs/asr-bakeoff/README.md`: short paragraph documenting `--gemini-max-output-tokens`, its recorded source, and failed-response files.
- `CHANGELOG.md`: one `[Unreleased] > Added` line.

Evidence:

- `pytest -q tests/test_asr_bakeoff.py`: `231 passed in 4.08s`.
- Full suite with `.venv/bin` first on PATH (single `-q`): `5623 passed in 315.64s (0:05:15)`.
- `procoder check`: `procoder gate: 5 clean, 0 unformatted, 0 unchecked, 0 out of scope, 224 hygiene finding(s) (0 blocking)`.
- `git diff --stat origin/main...HEAD` lists only Owns files: `.procoder/todo/20261215-gemini-max-tokens.md`, `CHANGELOG.md`, `docs/asr-bakeoff/README.md`, `tests/test_asr_bakeoff.py`, `tools/asr_bakeoff.py`.

K1 fixed: the report now distinguishes an omitted flag from an explicit `262144` through `gemini_max_output_tokens_source`; tests cover both `default` and `flag`.

Escalations: none. Not pushed.

01e8975 reviewer @ code-reviewer3: REJECT, verdict file reviews/20261215-gemini-max-tokens/reviewer-01e8975.json

Checked: HEAD is 01e8975 (matches REVIEW_SHA); `git diff --stat origin/main...HEAD` lists only the five Owns files; the commit bodies have no trailer and the diff has no local path or email. The flag reaches `generationConfig.maxOutputTokens` with default 262144, rejects 0 and -1, and the log states `maxOutputTokens=... (default)`; the failed file contains only `finishReason`, `usageMetadata` and `text`, stays out of the chunk cache, and a write failure logs without replacing the original incomplete-response error; the merge keeps both the Granite and env-record code and the CHANGELOG has both Added lines. Full suite and `procoder lint` pass. **K1 [should-fix] `tools/asr_bakeoff.py:3166`:** the report entry records only `gemini_max_output_tokens`; it has no field stating that 262144 came from the default, so a report from an omitted flag is indistinguishable from one that passed 262144 explicitly. The acceptance criterion requires the report to state the value and that it is the default. Add a default/source field (for example `gemini_max_output_tokens_default: true`) and a test for the default report entry; the existing report test only covers 4096. Mutations: removing `maxOutputTokens` from `_gemini_body` fails the request-body test; adding the API key to the failed record fails the failed-file test.

1f3fc05 reviewer @ code-reviewer3: PASS, verdict file reviews/20261215-gemini-max-tokens/reviewer-1f3fc05.json

Checked: HEAD is 1f3fc05 (matches REVIEW_SHA); `git diff --stat 01e8975..HEAD` touches only the source-field fix plus the task Result (tools/asr_bakeoff.py, tests/test_asr_bakeoff.py, docs/asr-bakeoff/README.md, the task file). The report now carries `gemini_max_output_tokens_source` set from the same `max_output_tokens_default` decision as the `(default)` log suffix: an omitted flag records `default`, and an explicit 4096 records `flag`. Removing the new report field makes both the override and default report tests fail, so each test pins the change. The full suite passed, the earlier failed-file/privacy/uncached/write-failure behavior is unchanged, and the commit bodies and diff have no trailer, personal data or local path.
