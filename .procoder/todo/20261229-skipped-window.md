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

Recovery is now gated by the speech detector, with no slice or second limit (user decision, 2026-12-29). Committed on `fix/skipped-window-wide` as `b3b6f7d9`, not pushed. No run on real audio was made with this build. **On the captures, this setting misses 6 accepted segments in 3 stretches, not the one line the brief expects.**

### What changed

- `generate.py`: every word-free stretch of 10 s or more is read from the extracted (already filtered) 16 kHz wav and given to `faster_whisper.vad.get_speech_timestamps` (CPU, `threshold=0.3`, other options at their defaults). A stretch with speech is re-transcribed whole, once, in time order; the rest are skipped. The ranking, both caps and the 34 s limit are removed. A transcript with no segments now counts as one stretch. The recovered-slice gates and the no-duplicate merge are unchanged.
- `qc.py` (schema stays 6, which is not released yet): `skip_window_checked`, `_redone`, `_skipped`, `_recovered`, `_empty`, `_failed`, `_detect_failed`. `checked = redone + skipped + detect_failed`; `redone = recovered + empty + failed`. `_gaps` and `_capped` are gone. Each episode with a stretch logs checked, redone, skipped and recovered.
- `tests/test_skipped_window.py`: 33 tests with invented data and a fake detector; the cap, budget and ranking tests are replaced.
- `changelog.d/skipped-window.md`: updated.

### What the setting misses

Replay of the 7 captures (holdout not opened) through this build's gates with the show-title gate on, against `vad.jsonl` setting `filtered_t0.3`: 47 segments pass, 41 in stretches the detector hears speech in.

| Capture | Stretch (s)   | Missed                                       |
| ------- | ------------- | -------------------------------------------- |
| E2      | 195.34-205.34 | 4 one-word segments, the same word each time |
| E3      | 67.76-86.96   | 1 segment of 7 words (reads as a theme song) |
| E6      | 63.72-86.94   | 1 one-word exclamation                       |

- **Why (verified):** the detector reports no speech for these three stretches in all four recorded settings (0.5 and 0.3, raw and filtered), so neither the threshold nor the audio filter explains it, and the whole stretch is skipped.
- **Unverified:** why Silero hears nothing there (short shouts or singing over music would fit), and which of these the brief meant by "one accepted line"; nothing found identifies it.

### GPU cost

From the captured per-stretch times: 99 of 148 stretches are redone, a mean of 146 s of extra GPU per episode and a worst case of 467 s (all 148: mean 215 s). The repo's bakeoff records about 89 s for a normal 24-minute episode. The detector itself took 1.1-7.8 CPU s per episode in `vad.jsonl`.

### Checks

- Red first: 14 new or updated tests failed before the change.
- `PYTEST_XDIST_AUTO_NUM_WORKERS=8 pytest -q` (full suite, `DubTitlerr/.venv`): exit 0.
- `procoder check` on the four changed files: exit 0, 0 blocking. `ruff check .`: clean.
- Real Silero (faster-whisper 1.2.1), end to end: synthesised speech (`espeak-ng`) at 100 s in a silent file, written by `extract_wav` with the default audio filter, then `_stretch_has_speech`: `True` for 90-120 s, `False` for 30-60 s and 130-160 s.
- **Unverified:** that the helper reproduces the `vad.jsonl` spans on library audio; no media was read.

### TRANSCRIBE_VERSION

Stays 4. The decoder options and model are unchanged; only which stretches are re-transcribed changes. A bump would force every stamped episode to re-transcribe. Existing episodes keep their words until their stamp is deleted or a rebuild is forced.

### Judgement calls

- Stretches are measured between segment spans, not between words (unchanged from before), so a silent hole inside one long segment is not checked.
- If the detector fails on a stretch, the stretch is left alone, logged and counted; the episode does not fail.
- CI installs neither `numpy` nor `faster-whisper`, so the one test of the real helper is skipped there.

### Escalations

- **Check the image before release:** `faster_whisper.vad` needs `onnxruntime`. `faster-whisper` declares it (`uv.lock`), but `Dockerfile.builder` takes `faster-whisper` from the `mccloud/subgen` base image, which I did not inspect. Without it every stretch counts as `detect_failed` and recovery is off. Check: `python3 -c "import faster_whisper.vad, onnxruntime"` in the built image.
- The GPU cost above now has no upper bound per episode.
- `hallucination.py` and `asr_result.py` were changed by earlier commits on this branch and are outside `Owns:`. This change does not touch them.
