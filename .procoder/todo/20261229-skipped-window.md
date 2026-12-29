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

**Superseded head:** d2473720 failed on real audio (the case it targets was not detected). No verdict on it may be used to merge; the widened version replaces it.

## Acceptance criteria

- [ ] A fake model that skips a window has its speech recovered with correct timestamps; music-only slices add nothing; both covered by tests that fail without the fix.
- [ ] `procoder check` has no blocking finding.

## Evidence

## Result

The widened recovery replaces d2473720's exact 30 s detector and is committed on `fix/skipped-window-wide` (not pushed). Callers are unchanged; qc schema stays 6.

### What changed

- `generate.py`: `skipped_window_gaps()` now flags every stretch with no words at least 10 s long: before the first segment, between consecutive segments (using segment spans), and after the last segment to the audio end when that duration is known. `_recover_skipped_windows()` transcribes each stretch from the same wav with the same options plus `clip_timestamps`, one attempt per gap, no recursion, capped at `SKIP_WINDOW_MAX_RECOVERIES = 4` slices and `SKIP_WINDOW_MAX_AUDIO_SECONDS = 120.0` seconds of audio per episode; gaps that would exceed either cap are counted `capped`.
- `generate.py`: `_merge_recovered_segments()` keeps a recovered segment only when it passes strict gates in `_recovered_segment_usable()`: non-empty real words (segments whose tokens are all non-lexical filler/grunts are dropped, repeated letters folded), plausible timing (span at most 2.5 s per word), and the normal hallucination drop rules (blocklist, CJK in the English dub, repetition). Merge drops recovered words overlapping existing segments (including wordless ones), recovered segments or each other, clamps to the gap and sorts by time. Wired into `_transcribe_wav`, `_transcribe_local_wav` (hosted fallback) and `_transcribe_batch_wavs`; provider and audio.cpp results skip it.
- `qc.py`: unchanged schema 6 (`skip_window_gaps`, `skip_window_recovered`, `skip_window_empty`, `skip_window_capped`, `skip_window_failed`); a slice whose recovered segments are all rejected by the strict gates counts as `empty` and adds nothing.
- `tests/test_skipped_window.py`: 16 tests with invented data; adds the 33.8 s case end-to-end and as a detector case, threshold/leading/trailing detector cases, leading stretch recovery, a grunt-and-slow-timing invented slice that must add nothing (the suspicious pattern from the real run), a grunt dropped while real dialogue in the same slice is kept, the blocklist phrase rejected before merge, and the 120 s audio budget cap.
- `changelog.d/skipped-window.md`: updated fixed entry.

### Threshold and cap evidence

Measured 2026-12-29 on `.team/notes/issue441/new/*.words.json` (274 segments, 2318 words, audio 1421.408 s): stretches >= 10 s: 11 (including 220.14-244.08 at 23.94 s); >= 12 s: 9; >= 15 s: 7; >= 20 s: 6. The leading stretch is 5.02 s and the trailing stretch 8.27 s, so neither adds a candidate. `.team/notes/issue441/gapscan-library.txt` (348 episodes, 16 shows, old signature): 94 gaps in 84 episodes; smallest 11.12 s; 93/94 >= 12 s; 90/94 >= 20 s; median 27.5 s. Chosen threshold 10.0 s: below the smallest library gap (11.12 s), so it covers all 94 old-signature gaps and wider seeks like the real run's 31.72 s gap (33.8 s start to start), while 11 candidates in a 24-minute episode is the scale the cap must bound (30 at 5 s). The detector on the issue words returns 11 gaps including (220.14, 244.08); the 33.8 s geometry returns (220.52, 252.24).

Cap: at most 4 slices and 120 s of audio per episode. The real-run recovery pass used 8.7 GPU s for a 22.4 s slice and 18.5 GPU s for a 29.18 s slice (0.39-0.63 GPU s per audio second), so 120 s bounds the worst measured extra GPU to about 76 s per episode. On the issue words the first four gaps total 61.2 s and fit; the remaining 7 count as `capped`. A gap longer than the remaining budget is skipped and counted `capped`.

### Checks

- Red first: before the implementation, 7 of the new or updated tests failed on the old code (33.8 s detection and recovery, threshold cases, grunt/slow-timing slice, blocklist rejection, audio budget).
- `PYTEST_XDIST_AUTO_NUM_WORKERS=8 /home/xena/work/dubtitlerr/DubTitlerr/.venv/bin/pytest -q tests/test_skipped_window.py tests/test_qc.py`: 47 passed.
- `PYTEST_XDIST_AUTO_NUM_WORKERS=8 /home/xena/work/dubtitlerr/DubTitlerr/.venv/bin/pytest -q -n 8` (full suite, Python 3.13): exit 0, reached 100%.
- `PYTEST_XDIST_AUTO_NUM_WORKERS=8 procoder check --paths-from -` over the three changed files with `.venv/bin` on `PATH`: `3 clean, 0 unformatted, 0 unchecked, 0 out of scope, 34 hygiene finding(s) (0 blocking)`, exit 0.
- `ruff check generate.py tests/test_skipped_window.py` and `ruff format --check`: clean.
- Unverified: no GPU or real-audio re-run was made from this worktree; the strict gates were tested with a fake model and invented data, and the threshold was measured from the stored issue words, not by re-transcribing audio.

### TRANSCRIBE_VERSION

Stays 4 (not bumped). `common.py`'s rule bumps for decoder-affecting changes; the widened pass uses the same decoder options (only `clip_timestamps` adds a slice range) and changes no model, beam, compute type, threshold, VAD or prompt. A bump would force all 576 stamps (about 2 GPU-days) to re-transcribe. Existing episodes keep their old words until their stamp is deleted or a rebuild is forced.

### Judgement calls

- Leading and trailing stretches are included: a long silence before the first segment or after the last is attempted and rejected by the gates if it is music or noise. The cap bounds that cost.
- The strict timing gate rejects a recovered segment averaging more than 2.5 s per word. The real-run suspicious segment was 10.46 s for three words (3.49 s/word); ordinary recovered lines in the same run were 0.28-0.38 s/word.
- The non-lexical filler list is deliberately small; a segment is dropped only when every token is a known vocalisation (after folding repeated letters), so a real line that starts with an interjection stays.
- Merge protects whole existing segment spans, not only their words, so recovered words can never be inserted inside an existing segment (which would also break word order for wordless or sparse segments).
- No qc schema bump: rejected slices count as `empty`; a separate counter would require schema 7 and is not needed for the recovery totals.
