# fix(tools): detect and retry Gemini transcribe-1 repetition loops in the ASR bake-off (#140)

Status: open
Created: 2026-12-15
Type: code
Review: single
Assigned: coder (Freebuff)
Reason: A Gemini transcribe-1 run on Demucs-vocals audio (Kaguya, chunk 11) failed with `finishReason: MAX_TOKENS` after only 792 output tokens, far under the 262144 cap. The saved response is a degenerate loop: every line twice, then one word repeated about ten times to the end. The report names the wrong cause. Only transcribe-1 matters; Gemini 3.5 is out of scope.
Issue: XenaRathon/DubTitlerr#140
Owns: tools/asr_bakeoff.py (the Gemini entrant and its failure reporting only), tests/test_asr_bakeoff.py, docs/asr-bakeoff/README.md (the Gemini section only), CHANGELOG.md (one [Unreleased] > Fixed line), .procoder/todo/20261215-gemini-repetition-loop.md
Checkout: a worktree on branch `fix/gemini-repetition-loop`, from origin/main

## Description

Read issue #140 and the existing failed-chunk path first (`parse_gemini_response`, `ApiIncompleteResponse`, `_write_failed_gemini_response`, and the incomplete handling in `run_gemini`). Keep the diff local; don't reformat or move anything.

1. **Detect the loop.** Add a small pure function that finds a run of the same line (after trimming) repeated N or more times in a row in a chunk's response text, with N as a named constant and a reason for its value. Note that this response also emitted every line twice, so a doubled line (a run of 2) must NOT count; pick N well above that, and say how you chose it. Apply it to the parsed text of any response that finished without STOP, and to STOP responses too.
2. **Name the real failure.** A looping response raises a subclass of `ApiIncompleteResponse` whose message says `repetition loop: <line, truncated> repeated <n> times (finishReason <reason>, <tokens> output tokens)`, so the report and the console say what happened instead of only MAX_TOKENS. The failed-chunk capture still saves it. A genuine MAX_TOKENS with no loop keeps today's message.
3. **Retry once, visibly.** On a loop, retry the chunk once with a different request before giving up: shift the chunk start earlier by a small named number of seconds, or raise temperature if the live transcribe-1 docs support it for this request shape (check the docs and cite; don't assume). Log that the retry happened and its result. If the retry also loops, fail as today with the loop message. The retry must not use or poison the cache entry of the original boundary.
4. **Tests:** no network and no real model. A synthetic fixture shaped like the failure (doubled lines, then one word repeated until the stop) is detected; a doubled-line-only response is not; a genuine MAX_TOKENS with no loop keeps the old message; the retry succeeds and caches under its own key; a retry that also loops fails with the loop message and saves the capture.
5. Merge origin/main into your branch before you finish.

Run the full suite with `.venv/bin` first on PATH (single `-q`; if it prints no summary line, say so and give the exit code and collected count) and procoder check. Commit with NO trailer of any kind (no Co-authored-by, no Generated with), no personal names or local paths. Use only synthetic fixtures. Don't push. Write the Result under `## Result`.

## Acceptance criteria

- [ ] A repetition loop is detected, reported by name, and retried once with a logged, cache-safe change; a doubled-line response is not a loop.
- [ ] A genuine MAX_TOKENS keeps its message; the failed-chunk capture still works.
- [ ] The full-suite result and gate are pasted; `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

## Result

1. What changed: one line each.
- `tools/asr_bakeoff.py`: `find_gemini_repetition` (run of one trimmed line >= `GEMINI_LOOP_MIN_REPEAT = 6`) plus `GeminiRepetitionLoop(ApiIncompleteResponse)` raised from `parse_gemini_response` for STOP and non-STOP responses alike, with the message `repetition loop: <line> repeated <n> times (finishReason <reason>, <tokens> output tokens)`.
- `tools/asr_bakeoff.py`: on a loop, `run_gemini` retries the chunk once from 5 s earlier (`GEMINI_LOOP_RETRY_SHIFT_S`, clamped at 0) under its own shifted cache offsets, logging the retry and its result; a retry that also loops fails with the loop message and its own failed-chunk capture.
- `tests/test_asr_bakeoff.py`: 7 tests (detector true/false, exact loop message, old message kept, STOP-loop raises while doubled-line STOP parses, retry success with shifted cache key, double-loop failure with capture).
- `docs/asr-bakeoff/README.md`: one repetition-loop bullet in the Gemini section.
- `CHANGELOG.md`: one `[Unreleased]` Fixed line.
- `.procoder/todo/20261215-gemini-repetition-loop.md`: this Result.

2. Evidence: commands run and outcome, per criterion.
- TDD red: the 7 new tests failed before any production edit (`AttributeError` on the missing names; the double-loop run showed the old `Gemini finishReason MAX_TOKENS` message).
- Criterion 1: `python -m pytest tests/test_asr_bakeoff.py -q` green; detector returns `("Forever", 10)` on the doubled-lines-then-`Forever`-x10 fixture and `None` on doubled-lines-only; retry test asserts 3 requests (chunk 0, loop, retry), a `repetition loop ... retrying once` log line, and exactly one chunk record at the shifted start.
- Criterion 2: genuine-MAX_TOKENS test asserts the old `Gemini finishReason MAX_TOKENS: chunk is incomplete` message and `not isinstance(..., GeminiRepetitionLoop)`; both retry tests assert the failed-capture file exists.
- Criterion 3: full suite `python -m pytest -q` exit 0, dots only with no summary line; `procoder check` gate `4 clean, 0 unformatted, 0 out of scope, 309 hygiene finding(s) (0 blocking)`; `git diff --stat origin/main...HEAD` lists only `tools/asr_bakeoff.py`, `tests/test_asr_bakeoff.py`, `docs/asr-bakeoff/README.md`, `CHANGELOG.md`, `.procoder/todo/20261215-gemini-repetition-loop.md`.

3. Escalations.
- No temperature knob: the documented `generationConfig.audioTranscriptionConfig` for this request shape is `{languageCodes, wordTimestamp, diarization, customVocabulary, mode}` (docs comment above `GEMINI_PREFIX`, read 2026-12-15), with no sampling field in either Transcribe guide, so the retry varies the audio boundary instead; cited in code, README and here.
- Detection and retry apply to both transcribe-1 and 3.5 responses because the parse path is shared; the observed failure was transcribe-1 only.

