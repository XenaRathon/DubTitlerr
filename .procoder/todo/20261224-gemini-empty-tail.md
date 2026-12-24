# fix(asr): a short empty Gemini tail must not fail the episode

Status: closed 2026-12-24
Created: 2026-12-24
Type: code
Review: full
Route: none
Issue: https://github.com/XenaRathon/DubTitlerr/issues/263
Assigned: coder4 (code-coder4)
Reason: the new hosted provider loses whole, already billed episodes.
Owns: asr_gemini.py, tests/, changelog.d/, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-tail2, branch `fix/gemini-empty-tail`
User decision (2026-12-23): fix rounds after rejections are pre-approved.

## Description

Read `~/work/code/.team/roles/coder.md`, `AGENTS.md`, `/home/xena/.agents/skills/test-driven-development/SKILL.md`, the issue above. Read how asr_gemini.py cuts chunks and decides an empty transcript is wrong. Prefer not producing a tiny tail at all (fold it into the previous chunk if within the model's limits); otherwise accept an empty reply only for a short trailing piece, log it, and keep the billed cost recorded. Another branch is changing the word check in the same file: keep your change small and local.

Test first. Gate: module tests, full suite once, `git diff --name-only origin/main | PATH=<venv>:$PATH procoder check --paths-from -` (venv /home/xena/work/code/DubTitlerr/.venv). One `## Result` heading, leave the evidence section empty, Conventional Commits, no AI trailers, don't push. Then `touch /home/xena/work/code/.team/notes/gemini-tail.done`.

## Acceptance criteria

- [x] An episode with a short trailing piece that returns nothing still completes, and the gap is logged.
- [x] An empty reply for a normal chunk with speech is still refused.

## Evidence

<!-- close-gate:begin sha256=a95979f78ec1a896b6d05bfaf44344d7339780ff6705d46fffbbcb331758f83c -->

Head: b6ade0ab60269c8ae813c62434e591daa8026982
Criteria sha256: 144160909d40add337142a878e6e7b24861eb83e89e94fb9067a61909953ec75

- reviewer: code-reviewer; review_sha cb39d7dac73c440651b69e9daa83d531925284b0; verdict PASS; file /home/xena/work/code/.team/reviews/20261224-gemini-empty-tail/reviewer-cb39d7d.json; findings: 0 blocker, 0 should-fix, 0 nit, 1 info
- critic: critic; review_sha cb39d7dac73c440651b69e9daa83d531925284b0; verdict PASS; file /home/xena/work/code/.team/reviews/20261224-gemini-empty-tail/critic-cb39d7d.json; findings: 0 blocker, 0 should-fix, 2 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51643792907/job/159632677434 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51643792907/job/159632677098 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51643792907/job/159632677531 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/159632960967                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51643797535/job/159632686631 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51643797535/job/159632686566 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51643797535/job/159632686195 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51643797535/job/159632686601 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51643797535/job/159632686684 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51643797535/job/159632686742 |

<!-- close-gate:end -->

## Result

### What changed

- `asr_gemini.py` — a tiny final chunk (<= 120 s) is folded into the previous chunk while the merged request stays at or under `CHUNK_MODEL_LIMIT_S` (900 s, Gemini's 15-minute diarization limit), logging the fold; a final trailing chunk shorter than the normal 420 s chunk minimum may return an empty transcript and is then logged and accepted with its billed usage still recorded, while an empty reply for any normal speech chunk is still refused.
- `tests/test_asr_gemini.py` — three tests: tiny last chunk folded into the previous chunk with one request; short trailing chunk with an empty reply completes, logs the gap, and records billed cost in the result and ledger; normal multi-chunk episode with an empty speech chunk still raises.
- `changelog.d/gemini-empty-tail.md` — changelog fragment under `### Fixed`.

### Evidence

- **Test first (before the fix):** `PATH="../DubTitlerr/.venv/bin:$PATH" python -m pytest -q tests/test_asr_gemini.py -k 'tiny_last_chunk or short_trailing_chunk or normal_chunk_with_speech'` -> `2 failed, 1 passed` (fold test failed on missing `CHUNK_MODEL_LIMIT_S`; short-tail test failed with `Gemini returned an empty transcript where the audio has speech (chunk at 500.2s)`; normal-chunk refusal already passed).
- **Short empty trailing piece completes and gap is logged, with billed cost kept:** `tests/test_asr_gemini.py::test_a_short_trailing_chunk_with_an_empty_reply_completes_logs_the_gap_and_keeps_the_billed_cost` passes; output contains `Gemini returned an empty transcript at 500.2s for the short trailing chunk` and result/ledger cost equals `$0.032`.
- **Empty reply for a normal chunk with speech is still refused:** `tests/test_asr_gemini.py::test_an_empty_reply_for_a_normal_chunk_with_speech_is_still_refused_even_on_a_multi_chunk_episode` and existing `test_an_empty_reply_where_the_audio_has_speech_is_refused_but_silence_is_allowed` pass.
- **Module tests:** `PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" python -m pytest tests/test_asr_gemini.py --disable-warnings -q --tb=no` -> exit 0 (77 tests collected).
- **Full suite:** `PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" python -m pytest --disable-warnings --tb=no` -> exit 0, `6800 passed, 1 skipped, 2 warnings`.
- **Gate:** `git diff --name-only origin/main | PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -` -> exit 0, `4 clean, 0 unformatted, 0 unchecked, 0 out of scope, 52 hygiene finding(s) (0 blocking)`.
- **Commit:** `4149b07 fix(asr): fold or accept a short empty Gemini tail`; no push, no AI trailers.

### Escalations

- None.

### Result (round 2)

Addressed reviewer B1 (`SHORT_TAIL_S` was 420 s): an empty transcript is now accepted only for a final trailing chunk of at most 30 seconds when folding it into the previous chunk was not possible, and a tail of at most 30 seconds is folded into the previous chunk whenever the combined request fits `CHUNK_MODEL_LIMIT_S` (900 s) so it is never sent alone. Anything longer with speech is refused. Also merged `origin/main` (`75ed085`, including the bracketed-speech change) so the branch carries the latest `asr_gemini.py` and the gate diff is clean.

### What changed (round 2)

- `asr_gemini.py` — `SHORT_TAIL_S = 30.0`, `TINY_TAIL_S = SHORT_TAIL_S` (was 120 s), and the empty-reply acceptance check uses `chunk_seconds <= SHORT_TAIL_S`; folding, gap logging, and billed-cost accounting are unchanged.
- `tests/test_asr_gemini.py` — test-first commit `a35a89f`: an exact 29.0 s tail (599.25 s chunk + 29.0 s tail, wav 628.25 s) folds into the previous chunk within the model limit; with `CHUNK_MODEL_LIMIT_S` lowered to 600 s so that fold cannot happen, a 29.0 s trailing chunk with an empty speech reply completes, logs the gap, and records both chunks' usage cost; a 31.0 s trailing chunk empty speech reply is refused; a 400.0 s final chunk empty speech reply is refused; the existing normal multi-chunk refusal test remains.
- `changelog.d/gemini-empty-tail.md` — updated to state the 30 second fold/accept boundary and that longer trailing speech chunks are still refused.
- `.procoder/todo/20261224-gemini-empty-tail.md` — this round-2 Result only.

### Evidence (round 2)

- **Test first (red):** `PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" python -m pytest tests/test_asr_gemini.py -q --disable-warnings -k 'short_tail or 29_second or 31_second or 400_second or normal_chunk_with_speech'` before the fix -> `3 failed, 2 passed` (the fold test failed on `SHORT_TAIL_S == 30.0` with `420.0 == 30.0`; the 31 s test failed `DID NOT RAISE` after logging `Gemini tail at 599.2s (31.0s) folded into the previous chunk`; the 400 s test failed `DID NOT RAISE` after logging `accepting the gap` for the 400.0 s chunk); the 29 s acceptance test passed before and after because the old threshold was larger.
- **After the fix:** the same targeted command -> `5 passed`; after merging `origin/main`, `PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" python -m pytest -o addopts="" tests/test_asr_gemini.py --disable-warnings -q` -> `103 passed in 1.49s`; full suite `PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" python -m pytest --disable-warnings --tb=short` -> exit 0, `6826 passed, 1 skipped, 2 warnings in 349.39s` (`/tmp/tail2-full2.txt`).
- **Gate:** `git diff --name-only origin/main | PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -` -> exit 0, `4 clean, 0 unformatted, 0 unchecked, 0 out of scope, 61 hygiene finding(s) (0 blocking)` (`/tmp/tail2-gate3.txt`).
- **Commits:** `a35a89f test(asr): bound the empty Gemini tail acceptance at 30 seconds`, `bc07ef8 fix(asr): accept only a 30 second empty Gemini tail`, `75ed085 Merge remote-tracking branch 'origin/main' into fix/gemini-empty-tail`; task Result commit follows. No push, no AI trailers.

### Escalations (round 2)

- None.

## Review

89676c4 reviewer @ code-reviewer: REJECT, verdict file reviews/20261224-gemini-empty-tail/reviewer-89676c4.json
criteria 1/2 met; not met: 2 (SHORT_TAIL_S = CHUNK_MIN_S = 420.0 (7 minutes) accepts a completely empty transcript with speech on any final chunk up to 419.9 s. Verified live on a 1310 s (~21.8 min) episode whose final chunk is 399.5 s (6m 40s, 30.5% of the episode) with _wav_has_speech=True: the episode completes silently with that entire ending dropped (see B1).)

1. [B1] `asr_gemini.py:82` — blocker: SHORT_TAIL_S = CHUNK_MIN_S (420.0 s = 7 minutes) is far too large for silently accepting an empty transcript on speech audio. Ordinary 22-24 min anime episodes routinely end with a 200-419 s final chunk; verified live on a 1310 s episode producing chunks [(0.0, 490.2), (490.2, 420.2), (910.5, 399.5)] with _wav_has_speech=True on the 399.5 s tail -- transcribe() logs 'accepting the gap' and completes with 30.5% of the episode missing. Even the new test accepts a 200 s (3m 20s) empty speech tail. Note also that since every previous chunk is <= CHUNK_MAX_S (600 s) and CHUNK_MODEL_LIMIT_S is 900 s, any tail <= TINY_TAIL_S (120 s) already folds into the previous chunk (<= 720 s <= 900 s). Tighten SHORT_TAIL_S to a genuinely short trailing piece (or fold up to CHUNK_MODEL_LIMIT_S - prev_len and accept empty only when a truly short piece <= ~60-120 s cannot be folded), and add a test refusing an empty 200-400 s final speech chunk.
2. [I1] `asr_gemini.py:550` — info: Folding and billing checks passed: _silence_chunk_wav keeps chunks[-1][0] unchanged when overwriting chunks[-1][1], so word offsets stay exact; max_output_tokens_for_seconds returns 4456 for 720 s and 5506 for 900 s (both below MAX_OUTPUT_TOKENS=8192); billed_cost and total_cost both include the empty tail's usage. Note: commit 4149b07 combines tests and code rather than a separate test-first commit.
3. [I2] `tests/test_asr_gemini.py:686` — info: Checks: git-ro HEAD equals 89676c488fcacb4d9feec6e4739f085538d0a98c; criteria_sha256 matches 14416090...; git-ro status clean. pytest tests/test_asr_gemini.py passed 77/77 (1.44s). Verified against origin/main:asr_gemini.py: 2 failed, 1 passed, 74 deselected (the 1 pass is the existing normal-chunk refusal test).

cb39d7d reviewer @ code-reviewer: PASS, verdict file reviews/20261224-gemini-empty-tail/reviewer-cb39d7d.json
criteria 2/2 met

1. [I1] `asr_gemini.py:82` — info: Checks: git-ro HEAD equals cb39d7dac73c440651b69e9daa83d531925284b0; criteria_sha256 matches 14416090...; git-ro status clean; test-first commit a35a89f verified test-only; fix commit bc07ef8 touches only asr_gemini.py and changelog.d/gemini-empty-tail.md (bracketed-speech changes came purely from origin/main merge 75ed085). pytest tests/test_asr_gemini.py passed 103/103 (1.55s). Verified against 89676c4:asr_gemini.py: 3 failed, 2 passed, 98 deselected (the 2 passes are the 29 s acceptance test under the old 420 s cap and the existing normal-chunk refusal test).

cb39d7d reviewer @ code-reviewer: PASS, verdict file reviews/20261224-gemini-empty-tail/reviewer-cb39d7d.json
criteria 2/2 met

1. [I1] `asr_gemini.py:82` — info: Checks: git-ro HEAD equals cb39d7dac73c440651b69e9daa83d531925284b0; criteria_sha256 matches 14416090...; git-ro status clean; test-first commit a35a89f verified test-only; fix commit bc07ef8 touches only asr_gemini.py and changelog.d/gemini-empty-tail.md (bracketed-speech changes came purely from origin/main merge 75ed085). pytest tests/test_asr_gemini.py passed 103/103 (1.55s). Verified against 89676c4:asr_gemini.py: 3 failed, 2 passed, 98 deselected (the 2 passes are the 29 s acceptance test under the old 420 s cap and the existing normal-chunk refusal test).

cb39d7d critic @ critic: PASS, verdict file reviews/20261224-gemini-empty-tail/critic-cb39d7d.json
criteria 2/2 met
prior findings: reviewer-89676c4/B1 fixed, reviewer-89676c4/I1 confirmed, reviewer-89676c4/I2 confirmed, reviewer-cb39d7d/I1 confirmed

1. [N1] `asr_gemini.py:612` — nit: The fold threshold is tied to the accept threshold (TINY_TAIL_S = SHORT_TAIL_S = 30 s). Tails between 30 s and roughly 300 s are still sent alone, although folding them would keep the request within CHUNK_MODEL_LIMIT_S: a previous chunk is at most 600 s, against a 900 s limit. Probe: 640 s audio gave chunks [598.2, 41.8]. If Gemini returns nothing for a 31-60 s tail of credits music or a preview, the speech check refuses it, and the whole already-billed episode fails and is billed again on every sweep. That is the failure #263 describes, one size up. Folding any tail while the combined length is 900 s or less, and keeping the 30 s bound only for accepting an empty reply, would remove most lone tails without hiding any speech.
2. [N2] `asr_gemini.py:762` — nit: With the production constants, the accept-empty-short-tail branch cannot be reached through chunk_wav. A tail of 30 s or less always folds, because 600 + 30 is below 900. The tests reach it only by lowering CHUNK_MODEL_LIMIT_S. Its 'last chunk only' condition is also untested: removing `chunk_index == len(chunks) - 1` passes all 103 tests. That is harmless today, since non-tail chunks are 420-600 s. A one-frame offset in the fold (prev_start_frame + 1) also passes; only whole-second losses are caught. My byte-equality probe shows the code is exact today. Consider asserting the folded chunk's frames equal the source slice.
3. [I1] `` — info: Checks: git-ro HEAD = cb39d7dac73c440651b69e9daa83d531925284b0; criteria hash matches. The checkout has an uncommitted task-file change that is not mine; left alone. Billing: the tail cost is added before parsing, and a folded tail is sent once, inside the previous chunk; neither lost nor doubled. Reviewer 89676c4 B1 (the 420 s acceptance) is fixed: the threshold is 30 s, and 31 s and 400 s final chunks are refused. No live API call; probes in mktemp -d copies at 2 kHz; nothing deleted. Full suite on a git-archive copy: 6826 passed, 1 skipped, 1 warning in 351.84s.
