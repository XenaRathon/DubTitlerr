# feat(tools): Gemini entrant sets maxOutputTokens and keeps failed responses on disk (#68)

Status: open
Created: 2026-12-15
Type: code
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

- [ ] `--gemini-max-output-tokens` (default 262144, positive only) sets generationConfig.maxOutputTokens; the log and report state the value and that it is the default when it is.
- [ ] A non-STOP finishReason writes `failed/<episode>-chunk<N>-<ts>.json` with finishReason, usageMetadata and text only (no secrets), leaves the chunk uncached, and a write failure never masks the original error.
- [ ] Tests cover the flag, the rejection, the failed file, the uncached chunk and the unwritable dir; the full-suite summary line and gate are pasted exactly; `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

## Result

