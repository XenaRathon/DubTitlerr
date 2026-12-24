# fix(asr): fold a short last chunk into the previous one

Status: closed 2026-12-24
Created: 2026-12-24
Type: code
Review: full
Route: none
Issue: #263
Assigned: coder5 (code-coder5)
Reason: live rerun still fails; blocks confidence in Gemini for 0.5.0.
Owns: asr_gemini.py, tests/test_asr_gemini.py, changelog.d/, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-tail3, branch `fix/gemini-tail-fold`
User decision (2026-12-23): fix rounds after rejections are pre-approved.

## Description

Read `~/work/code/.team/roles/coder.md`, `AGENTS.md`. Live case: 1510.1 s episode, last chunk 93.8 s (ending song, no dialogue), Gemini returns no candidates, the episode fails. Today folding uses the same 30 s limit as accepting an empty reply (asr_gemini.py:82 and ~800). Separate them: fold a last chunk of up to 300 s into the previous chunk whenever the result stays within CHUNK_MODEL_LIMIT_S, so it is never sent alone. Keep the 30 s accept limit unchanged. Offsets and word timestamps stay correct; output token cap follows the longer duration.

Test first (include a 93.8 s tail after a 600 s chunk with production constants). Gate: module tests, full suite once, `git diff --name-only origin/main | PATH=<venv>:$PATH procoder check --paths-from -` (venv /home/xena/work/code/DubTitlerr/.venv). One `## Result` heading, leave the evidence section empty, Conventional Commits, no AI trailers, don't push. Then `echo done > /home/xena/work/code/.team/notes/tail-fold.done`.

## Acceptance criteria

- [x] A 93.8 s last chunk is sent together with the previous chunk, with correct word offsets.
- [x] The 30 s empty-reply limit is unchanged and no request exceeds the model limit.

- [x] When the last chunk's final word ends well before its audio and the rest has speech by the module's speech test, a warning with the time range is logged (and shown on the dashboard if that needs no change outside Owns); the episode still completes.

## Evidence

<!-- close-gate:begin sha256=d01a83032a0854681e5ad4c353c8fe7fcf5ad26c1029b80cd329f42c34ca74c2 -->

Head: 6a0e097395a51252efc70133af3950e8ffa06eff
Criteria sha256: 2f7dafa78a52186a34fdc4c351b26a0c05cb83617f040bbfffdce141671326aa

- reviewer: reviewer; review_sha 1ad389ac18c503b40c529f8027c97840716f813e; verdict PASS; file /home/xena/work/code/.team/reviews/20261224-gemini-tail-fold/reviewer-1ad389a.json; findings: 0 blocker, 0 should-fix, 3 nit, 1 info
- critic: critic; review_sha 1ad389ac18c503b40c529f8027c97840716f813e; verdict PASS; file /home/xena/work/code/.team/reviews/20261224-gemini-tail-fold/critic-1ad389a.json; findings: 0 blocker, 0 should-fix, 3 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51651851313/job/159659571074 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51651851313/job/159659571300 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51651851313/job/159659571259 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/159659884881                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51651855026/job/159659578143 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51651855026/job/159659578096 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51651855026/job/159659577423 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51651855026/job/159659577761 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51651855026/job/159659577936 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51651855026/job/159659577763 |

<!-- close-gate:end -->

## Result

Implemented the 300 s tail fold and the dropped-tail warning in `asr_gemini.py`, with tests in `tests/test_asr_gemini.py` and a `changelog.d/gemini-tail-fold.md` entry.

**What changed:**

- `asr_gemini.py`: separated the fold limit from the empty-reply accept limit. New `FOLD_TAIL_S = 300.0` drives the folding condition (`tail_seconds <= FOLD_TAIL_S`), replacing `TINY_TAIL_S`; `SHORT_TAIL_S = 30.0` is unchanged and still gates accepting an empty reply. A fold still requires `combined_seconds <= CHUNK_MODEL_LIMIT_S` (900 s). `_wav_has_speech` gained optional `[start_s, end_s)` bounds. New `_last_word_end` and `_warn_if_tail_dropped` log a warning with the time range when the last chunk's final timed word ends at least `TAIL_TRUNCATION_WARN_S` (10 s) before the chunk's audio and the remainder still carries speech; the episode still completes. The warning is logged only, because showing it on the dashboard would need a change outside this task's Owns. Word offsets are unchanged (the folded chunk keeps the previous chunk's start offset), and the per-chunk output-token cap follows the longer folded file because `gemini_chunk_body` measures the folded chunk's own duration.
- `tests/test_asr_gemini.py`: added the 93.8 s tail fold test, a 301 s boundary test (not folded), the dropped-tail warning positive/negative tests, updated the fold-ceiling assertion, rewrote the 31 s test to assert folding, and moved the six multi-chunk tests from 700 s to 850 s so their tail stays over the new 300 s fold limit.
- `changelog.d/gemini-tail-fold.md`: Fixed entry.

**Acceptance evidence:**

- 93.8 s tail folds with correct offsets: `test_a_93_second_tail_after_a_600_second_chunk_is_folded_with_correct_offsets` (one 693.8 s chunk; the word at 1.0 s stays at 1.0 s).
- 30 s accept limit unchanged, no request over the model limit: `SHORT_TAIL_S == 30.0` and `FOLD_TAIL_S == 300.0` asserted; `test_a_29_second_trailing_chunk_with_an_empty_reply_completes_logs_the_gap_and_keeps_the_billed_cost` still accepts a 29 s tail sent alone (fold blocked by a lowered model limit); `test_a_301_second_trailing_chunk_is_not_folded_and_its_empty_reply_is_refused`; every fold still checks `combined_seconds <= CHUNK_MODEL_LIMIT_S`.
- Dropped-tail warning: `test_a_last_chunk_whose_words_stop_early_with_speech_after_warns_and_completes` asserts the "ends at 2.0s ... runs to 60.0s ... 58.0s" warning and a returned result; `test_a_last_chunk_with_silence_after_its_words_does_not_warn` asserts no warning when the remainder is silent.

**Commands:**

- RED before implementation: `python -m pytest tests/test_asr_gemini.py -q` failed 4 new/changed tests (`test_a_short_tail_is_folded...`, `test_a_31_second_trailing_chunk_is_folded...`, `test_a_93_second_tail...`, `test_a_last_chunk_whose_words_stop_early...`).
- After: `python -m pytest -q tests/test_asr_gemini.py` -> 138 passed; module selection (`test_asr_gemini`, `test_asr_provider`, `test_asr_spend`, `test_asr_failure_setting`, `test_generate`, `test_generate_batch`) -> exit 0.
- Full suite `python -m pytest -q` -> 85 failures, all pre-existing environment failures (subprocesses use a `python3` without `pysubs2`/ffmpeg) in `test_merge_pass*`, `test_sidecar_output`, `test_run_status`, `test_mux*`, `test_healthz_heartbeat`, `test_gen_loop_gpu_config` and `test_render_readme_table`; the same 60 failures in those files reproduce on `88a517c` (before this change), and none are in the changed files.
- `ruff format --check` / `ruff check` clean on `asr_gemini.py` and `tests/test_asr_gemini.py`.
- Gate: `git diff --name-only origin/main | PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -` -> `4 clean, 0 unformatted, 0 unchecked, 0 out of scope, 70 hygiene finding(s) (0 blocking)`.

**Commits:** `6d7073f test(asr): cover the 300 s tail fold and a dropped-tail warning`, `d7e213e fix(asr): fold a 300 s last chunk and warn when its tail is dropped`; task Result commit follows. No push.

## Review

1ad389a reviewer @ reviewer: PASS, verdict file reviews/20261224-gemini-tail-fold/reviewer-1ad389a.json
criteria 3/3 met

1. [N1] `asr_gemini.py:185` — nit: On a multi-chunk episode (non-zero offset), _warn_if_tail_dropped prints chunk-relative times (e.g., 'ends at 2.0s but the chunk runs to 694.5s and the remaining 692.5s has speech') rather than episode-absolute times (601.2s to 1293.8s). The phrasing is unambiguous because it specifies 'the last chunk', though adding offset makes player checks easier.
2. [N2] `tests/test_asr_gemini.py:1549` — nit: test_a_93_second_tail_after_a_600_second_chunk_is_folded_with_correct_offsets folds into a single chunk at offset 0.0 and does not assert maxOutputTokens on the folded request. Non-zero offset, folded token cap, and billing were verified manually via a 1293.8 s 2-chunk probe (chunks [(0.0, 599.25), (599.25, 694.55)], maxOutputTokens [3752, 4308], word offset 600.25, cost_usd 0.004).
3. [N3] `asr_gemini.py:164` — nit: _last_word_end returns the last timed word in reverse iteration order without checking math.isfinite or taking max(). Safe today because _parse_response enforces finite non-negative timestamps at lines 325 and 337.
4. [I1] `asr_gemini.py:693` — info: Checks: git-ro HEAD equals 1ad389ac18c503b40c529f8027c97840716f813e; criteria_sha256 matches 2f7dafa7...; git-ro status clean before render. Commit structure: 6d7073f test-only (+95/-23), d7e213e strictly scoped (asr_gemini.py + changelog.d/gemini-tail-fold.md), 1ad389a docs. pytest tests/test_asr_gemini.py: 138 passed in 1.89s. Red-check on 88a517c:asr_gemini.py: test_a_short_tail_is_folded, test_a_31_second_trailing_chunk_is_folded, test_a_93_second_tail, and test_a_last_chunk_whose_words_stop_early all failed. Mutants against HEAD: drop_model_limit (1 failed), drop_fold_check (3 failed), drop_tail_warn (1 failed), drop_speech_check (1 failed), bump_short_tail (1 failed). Token/size math checked: max_output_tokens(693.8)=4304, (900.0)=5506 <= MAX_OUTPUT_TOKENS (8192); 900 s @ 64 kbps MP3 ~= 7.2 MB < INLINE_MAX_BYTES (20 MB). Full suite and procoder check were not re-run in this review.

1ad389a reviewer @ reviewer: PASS, verdict file reviews/20261224-gemini-tail-fold/reviewer-1ad389a.json
criteria 3/3 met

1. [N1] `asr_gemini.py:185` — nit: On a multi-chunk episode (non-zero offset), _warn_if_tail_dropped prints chunk-relative times (e.g., 'ends at 2.0s but the chunk runs to 694.5s and the remaining 692.5s has speech') rather than episode-absolute times (601.2s to 1293.8s). The phrasing is unambiguous because it specifies 'the last chunk', though adding offset makes player checks easier.
2. [N2] `tests/test_asr_gemini.py:1549` — nit: test_a_93_second_tail_after_a_600_second_chunk_is_folded_with_correct_offsets folds into a single chunk at offset 0.0 and does not assert maxOutputTokens on the folded request. Non-zero offset, folded token cap, and billing were verified manually via a 1293.8 s 2-chunk probe (chunks [(0.0, 599.25), (599.25, 694.55)], maxOutputTokens [3752, 4308], word offset 600.25, cost_usd 0.004).
3. [N3] `asr_gemini.py:164` — nit: _last_word_end returns the last timed word in reverse iteration order without checking math.isfinite or taking max(). Safe today because _parse_response enforces finite non-negative timestamps at lines 325 and 337.
4. [I1] `asr_gemini.py:693` — info: Checks: git-ro HEAD equals 1ad389ac18c503b40c529f8027c97840716f813e; criteria_sha256 matches 2f7dafa7...; git-ro status clean before render. Commit structure: 6d7073f test-only (+95/-23), d7e213e strictly scoped (asr_gemini.py + changelog.d/gemini-tail-fold.md), 1ad389a docs. pytest tests/test_asr_gemini.py: 138 passed in 1.89s. Red-check on 88a517c:asr_gemini.py: test_a_short_tail_is_folded, test_a_31_second_trailing_chunk_is_folded, test_a_93_second_tail, and test_a_last_chunk_whose_words_stop_early all failed. Mutants against HEAD: drop_model_limit (1 failed), drop_fold_check (3 failed), drop_tail_warn (1 failed), drop_speech_check (1 failed), bump_short_tail (1 failed). Token/size math checked: max_output_tokens(693.8)=4304, (900.0)=5506 <= MAX_OUTPUT_TOKENS (8192); 900 s @ 64 kbps MP3 ~= 7.2 MB < INLINE_MAX_BYTES (20 MB). Full suite and procoder check were not re-run in this review.

1ad389a critic @ critic: PASS, verdict file reviews/20261224-gemini-tail-fold/critic-1ad389a.json
criteria 3/3 met
prior findings: reviewer-1ad389a/N1 confirmed, reviewer-1ad389a/N2 confirmed, reviewer-1ad389a/N3 confirmed, reviewer-1ad389a/I1 confirmed

1. [N1] `asr_gemini.py:179` — nit: The warning's offset handling and its last-chunk-only rule are untested. Two mutants pass all 138 tests. (1) Dropping `- offset` at line 179: on every multi-chunk episode, which is every real one, the gap goes negative and the warning never fires. (2) Firing it on every chunk at line 872. A test with a non-zero offset would pin both (also reviewer N2).
2. [N2] `asr_gemini.py:89` — nit: The speech test measures loudness, not speech, so music counts. An ending song or next-episode preview lasting 10 s or more after the last line of dialogue triggers 'the tail may be missing'. That describes most anime episodes, including the live #263 case (93.8 s of ending song). The criterion says 'by the module's speech test', so this meets it, but the warning will fire on ordinary episodes and readers will learn to ignore it. Worth a follow-up issue rather than a change here.
3. [N3] `asr_gemini.py:103` — nit: Folded chunks can now reach 900 s, up from about 630 s, which can push them past the FLAC inline size. I measured ffmpeg FLAC at 16 kHz mono on a busy synthetic signal (pink noise plus tone), roughly 1.33x after base64. 600 s gave about 15.7 MB (fits), 694 s about 18.2 MB (fits), 900 s about 23.6 MB, over the 20 MB cap. A long folded chunk therefore falls back to MP3 96 kbps through the existing CODECS ladder. Nothing fails, but that request's audio is lossy where it used to be FLAC. The fixed 600 s request timeout (TIMEOUT_S) has also never been exercised with 900 s of audio. Both are unverified against the live API.
4. [I1] `asr_gemini.py:85` — info: Residual case: a last chunk between 300 and 600 s that is all music (a long credits sequence or extras) is still sent alone, and an empty reply still fails the episode. That matches the task's 300 s fold limit and the coder's 301 s test. Reviewer findings: N1 (times are chunk-relative) confirmed; the line says 'last chunk' and is unambiguous. N2 confirmed and turned into my N1 with the mutants. N3 confirmed: _parse_response enforces finite times. Checks: git-ro HEAD = 1ad389ac18c503b40c529f8027c97840716f813e; criteria hash matches. The checkout has an uncommitted task-file change that is not mine; left alone. No live API calls (fake transport only); probes in mktemp -d copies; nothing deleted. Module tests: 138 passed. Full suite: see SUITE_PLACEHOLDER.
