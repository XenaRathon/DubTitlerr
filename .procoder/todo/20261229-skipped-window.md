# fix: recover speech skipped by a whole decode window

Status: open
Created: 2026-12-29
Type: code
Assigned: coder (freebuff), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: generate.py, common.py, qc.py, tests/, changelog.d/
Review: full
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-skipwin, branch fix/skipped-window. GitHub issue #441. faster-whisper can advance a full 30 s window after a window that yields one short segment, so the rest of that window is never decoded. Analysis: /home/xena/work/dubtitlerr/.team/notes/issue441/findings.md; confirmation: notes/issue441/rerun.txt; detector: notes/issue441/gapscan.py. Do not copy transcript text or library names into the repo (tests use invented data).

Implement in the local faster-whisper path (single and batch): after transcription, detect a skipped tail (next segment starts 30.0 s ±0.1 after segment S starts, or S ends more than 5 s before that point; include the last segment before end of audio), transcribe only that slice from the same wav with the same options, and merge the recovered segments and word timestamps (offset correctly, no duplicates, no overlap with existing words) before the words file is written. Bound it: one recovery attempt per gap, no recursion, a cap per episode, and count recoveries in qc output. A slice that yields nothing (real music or silence) changes nothing and must not add hallucinated filler: apply the same hallucination gates. State in Result whether TRANSCRIBE_VERSION must change (common.py's rule) and what that would force to re-run; do NOT bump it without saying so, and prefer not forcing a library-wide re-run.

## Acceptance criteria

- [ ] A fake model that skips a window has its speech recovered with correct timestamps; music-only slices add nothing; both covered by tests that fail without the fix.
- [ ] `procoder check` has no blocking finding.

## Evidence

## Result

### What changed

- `generate.py`: `skipped_window_gaps()` detects a skipped whole 30 s window (next segment 30.0 s ±0.1 after S starts and S ends more than 5 s before it, plus the last segment when audio end is 30.0 s ±0.1 after its start). `_recover_skipped_windows()` re-transcribes only the skipped tail from the same wav with the same options plus `clip_timestamps`, one attempt per gap, no recursion, cap `SKIP_WINDOW_MAX_RECOVERIES = 4` per episode; `_merge_recovered_segments()` merges recovered segments/words before the words file is written, drops overlapping or duplicate words, clamps to the gap and sorts by time. Wired into `_transcribe_wav`, `_transcribe_local_wav` (hosted fallback) and `_transcribe_batch_wavs`; provider and audio.cpp results skip it.
- `qc.py`: schema 6 adds `skip_window_gaps`, `skip_window_recovered`, `skip_window_empty`, `skip_window_capped`, `skip_window_failed`; `_commit_transcription` records the recovery stats. `tests/test_qc.py` updated to schema 6.
- `tests/test_skipped_window.py`: 10 tests with invented data (recovery timestamps, music-only slice, hallucination gate, overlap/duplicates, cap, last segment, negative detector cases, batch path, local fallback, provider guard).
- `changelog.d/skipped-window.md`: fixed entry for #441 and the QC counters.

### Evidence

- Failing first: the new recovery tests were run before the implementation and failed on the missing behavior.
- `PYTEST_XDIST_AUTO_NUM_WORKERS=8 /home/xena/work/dubtitlerr/DubTitlerr/.venv/bin/pytest -q` (Python 3.13, full suite): exit 0.
- `PYTEST_XDIST_AUTO_NUM_WORKERS=8 procoder check` with `.venv/bin` on `PATH`: `5 clean, 0 unformatted, 0 unchecked, 0 out of scope, 213 hygiene finding(s) (0 blocking)`, exit 0.
- `ruff check generate.py qc.py tests/test_skipped_window.py tests/test_qc.py`: all checks passed.
- Detector on the issue #441 words segments returns exactly `[(220.14, 244.08)]`.
- System Python 3.14 with user site packages had four unrelated environment failures in the full run (missing `pysubs2` in subprocess, recursion handling for deeply nested JSON); the project venv run above is the gate result.

### TRANSCRIBE_VERSION

Stays 4 (not bumped). `common.py` says `TRANSCRIBE_VERSION` covers audio -> words and bumps for decoder-affecting changes; the recovery pass changes the words written for affected episodes, but changes no decoder setting (model, beam, compute type, thresholds, VAD, initial_prompt are unchanged). A bump would force every stamped episode (576 stamps, about 2 GPU-days per `common.py`) to re-transcribe. Existing affected episodes keep their old transcript until re-transcribed (delete the stamp or force a rebuild).

### Judgement calls

- The last-segment check requires the end of audio to be 30.0 s ±0.1 after the segment start; a shorter final window whose tail was skipped is not flagged, to avoid flagging an ordinary short final segment.
- Recovery uses faster-whisper's `clip_timestamps` on the same wav, so recovered timestamps are absolute episode times; the merge still drops any word overlapping existing words before clamping.
- Hallucination gates are not duplicated: recovered words pass through the normal `text_stages()` reflow and hallucination gates, and a slice with no segments adds nothing.
