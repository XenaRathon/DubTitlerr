# fix(tools): detect and retry Gemini transcribe-1 repetition loops in the ASR bake-off (#140)

Status: closed 2026-12-16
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

- [x] A repetition loop is detected, reported by name, and retried once with a logged, cache-safe change; a doubled-line response is not a loop.
- [x] A genuine MAX_TOKENS keeps its message; the failed-chunk capture still works.
- [x] The full-suite result and gate are pasted; `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

<!-- close-gate:begin sha256=dfcb24b1059c0841d99566b7e8e35b24bf95ae8fcb2a0b8a953b69125a9c16ce -->

Head: 64d0dbc0b721fef4590f0909c90e59361f555dce
Criteria sha256: b393e25ae6498b58627cab3a6180458f67e000e1b2987f5ad35e0f888f1b1c6a

- reviewer: code-reviewer3; review_sha 31f67f854d37c3d473d33371e9168daeb2dec934; verdict PASS; file /home/xena/work/code/.team/reviews/20261215-gemini-repetition-loop/reviewer-31f67f8.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49910031245/job/153820425763 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49910031245/job/153820425631 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49910031245/job/153820425234 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/153820869669                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49910035129/job/153820427893 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49910035129/job/153820428156 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49910035129/job/153820427039 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49910035129/job/153820427821 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49910035129/job/153820427910 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49910035129/job/153820428298 |

<!-- close-gate:end -->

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

## Review

0161657 reviewer @ code-reviewer3: REJECT, verdict file reviews/20261215-gemini-repetition-loop/reviewer-0161657.json

Checked: HEAD is 0161657 (matches REVIEW_SHA); `git diff --stat origin/main...HEAD` lists only the five Owns files. Detector true/false cases, exact loop-message text, genuine MAX_TOKENS message, STOP-loop handling, cache isolation, and the failure capture on a double loop pass; the detector threshold and retry-shift mutations each fail their new tests in a scratch copy. Full suite with `.venv/bin` first on PATH: `5754 passed in 314.56s (0:05:14)`; `procoder lint` reports 0 findings; no trailer or local path.

Findings:

- **K1 [should-fix] `tools/asr_bakeoff.py:3515,3529,3556,3595`:** the retry cuts `[retry_start, end]` with `retry_start = offset - 5 s` and appends its parsed result to `results` without trimming the preceding chunk. Gemini's chunks are contiguous (`_silence_chunk_wav` sets the next start to the previous end), so the retry re-transcribes the previous chunk's last 5 s; `ep["text"] = " ".join(r["text"] for r in results ...)` (and the words/segments lists) now contains those words twice, inflating WER/agreement. Add a test where the retry response includes the previous chunk's content and trim the overlapping prefix or otherwise de-duplicate.
- **K2 [should-fix] `tools/asr_bakeoff.py:2907,2988`:** `GEMINI_LOOP_MIN_REPEAT = 6` treats any six identical trimmed lines as a loop, including STOP responses. A legitimate repeated line or chant (for example `Forever` six times) is indistinguishable from the #140 failure; the retry then re-sends from 5 s earlier and, if the retry repeats the same chant, fails and discards the good chunk. The tests only exercise runs of 2 and 10, so this false-positive cost is not covered; require a stronger signal (higher threshold, non-STOP/MAX_TOKENS, or additional repetition shape) before failing a chunk.
- **K3 [nit] `tools/asr_bakeoff.py:3520-3560`:** when the original looping response is retried successfully, `_write_failed_gemini_response` is never called for that looping response (capture only happens in the outer `ApiIncompleteResponse` handler). If the Description's "failed-chunk capture still saves it" is meant to cover every loop, save the original before retrying; the success test does not assert the capture file despite the Result claiming both retry tests do.

## Round 2 (fix1: reviewer K1-K3)

1. What changed: one line each.

- `tools/asr_bakeoff.py`: `parse_gemini_response` raises the loop error only for responses that finished without STOP; a STOP chant parses as before (threshold and reasoning unchanged).
- `tools/asr_bakeoff.py`: `_trim_gemini_retry_to_chunk` drops retry words and timed segments starting before the original chunk start and rebuilds the text, so the previous chunk's tail merges once; a retry with no timestamps or nothing new keeps the loop error.
- `tools/asr_bakeoff.py`: the vocab arm never retries (no timestamps to trim; the Transcribe guides document no sampling knob for this request shape); the original looping response is captured before any retry and the outer handler skips its own save for that chunk.
- `tests/test_asr_bakeoff.py`: STOP with six identical lines parses, the same lines with MAX_TOKENS raise; the retry-success test asserts the merged text holds chunk 0's word once plus the capture file; the vocab-loop test asserts one request and no retry.
- `docs/asr-bakeoff/README.md` and `CHANGELOG.md`: wording updated to match (STOP parses, vocab never retries, overlap trimmed, capture before retry).

2. Evidence: commands run and outcome, per finding.

- Failing first: the STOP test raised the loop error, the success test merged `Hi Hi Again`, the vocab test retried instead of logging `no retry`; all three fail for those reasons without the fix.
- Full suite with `.venv/bin` first on PATH: `5756 passed in 307.21s (0:05:07)`.
- Gate over `git diff origin/main...HEAD --name-only`: `5 clean, 0 unformatted, 0 blocking`.
- Temperature citations: the generateContent transcribe parameter reference lists only `language_codes`, `custom_vocabulary`, `word_timestamp`, `diarization`, `mode` (https://ai.google.dev/gemini-api/docs/generate-content/transcribe); the transcribe-1 model page documents the same fields and no sampling parameter (https://docs.cloud.google.com/gemini/platform/models/gemini/transcribe-1).

97d1202 reviewer @ code-reviewer3: REJECT, verdict file reviews/20261215-gemini-repetition-loop/reviewer-97d1202.json

Checked: HEAD is 97d1202 (matches REVIEW_SHA); the round-2 diff is limited to the five Owns files. K2 is fixed (STOP repeated lines parse; the STOP regression test fails when the old pre-STOP loop check is restored), K3 is fixed (the looping response is saved before retry and the outer handler does not save it twice; dropping the pre-retry capture fails the success test), the vocab arm makes no retry, genuine MAX_TOKENS keeps its message, and the retry cache/resume assertions pass. Full suite with `.venv/bin` first on PATH: `5756 passed in 309.43s (0:05:09)`; `procoder lint` reports 0 findings; no trailer or local path.

- **K1 [should-fix] `tools/asr_bakeoff.py:3040-3044`:** `_trim_gemini_retry_to_chunk` filters **segments** by segment start, then rebuilds `text` only from the surviving segments. For a normal Gemini response with one part/segment covering the whole retry audio, that segment starts before the original chunk offset and is dropped even though its words after the boundary are kept. Direct probe with words `old` at 0.5 s and `new` at 2.5 s and offset 2.0 returns `words=[new]`, `segments=[]`, `text=""`; `run_gemini` accepts it because `words` is non-empty, and the episode then fails as `empty-transcript` despite a usable retry. Clip/rebuild segments from the kept words (or trim segment text and starts) and add a straddling-segment test; the current `_g_retry_words` fixture splits parts so it misses this.

Round 3 (coder, answer to K1):

1. What changed:

- `tools/asr_bakeoff.py`: `_trim_gemini_retry_to_chunk` keeps words whose start is >= offset, then rebuilds each timed segment from its kept words (start/end from the first/last kept word, text from their words, speaker id kept, dropped when no word survives); untimed segments stay as they are, and the episode text is rebuilt from the clipped segments.
- `tests/test_asr_bakeoff.py`: four tests: the straddling single-segment probe (`old` at 0.5 s, `new` at 2.5 s, offset 2.0) gives text `new`, words `[new]`, one segment starting at 2.5 with its speaker; a multi-segment mix (segment wholly before dropped, straddling segment clipped, segment wholly after kept, speaker ids kept, word straddling the offset dropped); an end-to-end one-part retry fixture (`_g_retry_one_part`) that keeps the tail as text and speaker `S1`; a retry with no words after the boundary keeps the loop error and caches nothing.
- `.procoder/todo/20261215-gemini-repetition-loop.md`: this note.

2. Evidence:

- Failing first on the old code: the straddling probe returned `segments=[]`, `text=""`; the mix test failed on segment texts; the one-part end-to-end test failed with episode text `Hi` instead of `Hi Again`; the no-words test passed before and after.
- Full suite (`.venv/bin` first on PATH): `python -m pytest -q` (with the repo's addopts `-q`, so dots only, no summary line) exit 0; `python -m pytest` printed `5823 passed in 303.20s (0:05:03)`.
- Gate over the five Owns paths: `5 clean, 0 unformatted, 0 unchecked, 0 out of scope, 278 hygiene finding(s) (0 blocking)`.
- Merged `origin/main` first (`94c35f1`), resolved the `CHANGELOG.md` conflict by keeping both sides; the Gemini tests were green before the fix.

31f67f854d37c3d473d33371e9168daeb2dec934 reviewer @ code-reviewer3: PASS

K1 is fixed: `_trim_gemini_retry_to_chunk` keeps words with start >= offset, clips timed segments to their kept words with speaker ids retained, and drops only segments with no surviving word. Re-running the prior probe (old at 0.5s, new at 2.5s, offset 2.0, one covering segment) returns `text: "new"`, `words=[new]`, and one segment at 2.5s with the speaker. The new straddling, multi-segment and one-part end-to-end tests fail when `tools/asr_bakeoff.py` is reverted to `94c35f1` (the no-words loop-error test passes both before and after as expected); restored cleanly. K2/K3 behavior remains intact, the merge made no changes to `tools/asr_bakeoff.py`, and the full suite passed all collected tests (5823 per the coder summary). `ruff check` passes.
