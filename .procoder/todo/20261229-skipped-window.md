# fix: recover speech skipped by a whole decode window

Status: open
Created: 2026-12-29
Type: code
Assigned: coder (freebuff), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: generate.py, common.py, qc.py, hallucination.py, asr_result.py, tests/, changelog.d/
Review: full
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-skipwin, branch fix/skipped-window. GitHub issue #441. faster-whisper can advance a full 30 s window after a window that yields one short segment, so the rest of that window is never decoded. Analysis: /home/xena/work/dubtitlerr/.team/notes/issue441/findings.md; confirmation: notes/issue441/rerun.txt; detector: notes/issue441/gapscan.py. Do not copy transcript text or library names into the repo (tests use invented data).

Implement in the local faster-whisper path (single and batch): after transcription, detect a skipped tail (next segment starts 30.0 s ±0.1 after segment S starts, or S ends more than 5 s before that point; include the last segment before end of audio), transcribe only that slice from the same wav with the same options, and merge the recovered segments and word timestamps (offset correctly, no duplicates, no overlap with existing words) before the words file is written. Bound it: one recovery attempt per gap, no recursion, a cap per episode, and count recoveries in qc output. A slice that yields nothing (real music or silence) changes nothing and must not add hallucinated filler: apply the same hallucination gates. State in Result whether TRANSCRIBE_VERSION must change (common.py's rule) and what that would force to re-run; do NOT bump it without saying so, and prefer not forcing a library-wide re-run.

**Superseded head:** d2473720 failed on real audio (the case it targets was not detected). No verdict on it may be used to merge; the widened version replaces it.

## Acceptance criteria

- [ ] A fake model that skips a window has its speech recovered with correct timestamps; music-only slices add nothing; both covered by tests that fail without the fix.
- [ ] `procoder check` has no blocking finding.

## Evidence

## Result

Critic findings C2-C9 on `4ea68115` are fixed, with origin/main merged first. Code is committed on `fix/skipped-window-wide` as `00b68119`, not pushed. **The real-audio holdout was not re-run on this head.** The reviewer's file on `4ea68115` is a PASS with one info finding (the edge repeat, C3 below).

### What changed in this round

- `generate.py`, C3: a recovered segment is dropped when it starts (or ends) within 0.1 s of a neighbouring line and only repeats that line's last (or first) words.
- `generate.py`, C4: recovery into an empty transcript now reports the confidence source of the recovered segments, not `none`.
- `generate.py`, C5: a timestamp that is NaN or infinite is treated as unusable.
- `generate.py`, C6: recovery stats are popped before the `video-changed` return.
- `generate.py`, C7: the duplicated admission logic is now `_admitted_span` and `_admitted_segment`; `procoder check` no longer flags the merge function's complexity.
- `generate.py`, C8: a segment that loses words takes its text from the words kept.
- `generate.py`, C9: the batch path reuses the measured durations and gets no slice call for an already adapted result.
- `tests/`: 13 new test cases in `test_skipped_window.py`; one stub in `test_asr_failure_setting.py` takes the new `durations` argument.
- `changelog.d/skipped-window.md`: mentions the edge repeat.
- C2: `hallucination.py` and `asr_result.py` added to `Owns:`. The recovered-slice gates need the credit, foreign-script, repeated-filler and show-title helpers in the first and the `compression_ratio` field in the second (commit `7a050fc0`).

### Checks

- Red first: 11 of the new cases fail against the code before this round and pass with it; the other 2 guard lines that must still be kept.
- `PYTEST_XDIST_AUTO_NUM_WORKERS=8 pytest -q` with `DubTitlerr/.venv/bin` on `PATH`: exit 0 on the second run. The first failed `test_openai_does_not_follow_a_redirect_and_never_forwards_the_key` (`test_bakeoff.py`) and `test_a_redirect_is_refused_and_the_target_never_receives_the_key` (`test_asr_gemini.py`).
- `procoder check --paths-from` on the 8 changed code, test and changelog files: 0 blocking. `ruff check .`: clean; `ruff format --check` on the changed Python files: clean.

### Carried over from the earlier rounds

- Recovery runs on every word-free stretch of 10 s or more where the Silero detector (threshold 0.3) hears speech, with no limit on count or length (user decision, 2026-12-29).
- Replay of 7 captures: the setting misses 6 accepted segments in 3 stretches where the detector hears no speech in any recorded setting.
- Extra GPU on the holdout run: 70-173 s per episode against a 139-181 s base.
- `TRANSCRIBE_VERSION` stays 4: decoder options and model are unchanged, and a bump would re-transcribe every stamped episode. The QC schema is 6; origin/main is still at 5.
- Stretches are measured between segment spans, so a silent hole inside one long segment is not checked.
- If the detector fails on a stretch, that stretch is left alone and counted; the episode does not fail.
- CI installs neither `numpy` nor `faster-whisper`, so the test of the real detector helper is skipped there.

### Judgement calls

- C3 trade-off: a real immediate repeat that touches a stretch edge is now dropped. The reviewer had judged keeping it correct for that reason.
- C3 covers a segment that is entirely an echo. An echoed word at the start of a longer recovered segment is kept.

### Escalations

- The two redirect tests above, outside this change: they failed in one full run, then passed in a second full run and in a `-n0` run of their two files. I did not read the failure output; the cause is **unverified**.
- `ruff format --check .` reports 8 files it would reformat, none of them the 7 Python files this branch changes.
- The earlier `onnxruntime` image check is closed: critic C11 reports `skipped>0` on all 5 holdout runs in image v0.5.4, so the detector ran there.
- C1 is for the lead: record a reviewer verdict for the new head before closing.
