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

The widened recovery replaces d2473720's exact 30 s detector and is committed on `fix/skipped-window-wide` (not pushed), with the follow-up ranking, cap and strict-gate changes (realrun2) also committed there. Callers are unchanged; qc schema stays 6.

### What changed

- `generate.py`: `skipped_window_gaps()` flags every stretch with no words at least 10 s long: before the first segment, between consecutive segments (using segment spans), and after the last segment to the audio end when that duration is known. `_rank_skipped_window_gaps()` orders candidates by how likely they hide speech skipped by a decoder window: first a stretch whose next segment starts 30-34 s after a short previous segment (at most 10 s), then 30-34 s after any previous segment, then other bounded stretches of 20 s or more, then shorter bounded stretches. A stretch longer than 34 s cannot come from one 30 s window and is not attempted (counted `capped`). `_recover_skipped_windows()` transcribes each attempted stretch from the same wav with the same options plus `clip_timestamps`, one attempt per gap, no recursion, capped at `SKIP_WINDOW_MAX_RECOVERIES = 2` slices and `SKIP_WINDOW_MAX_AUDIO_SECONDS = 60.0` seconds of audio per episode; gaps over either cap are counted `capped`.
- `generate.py`: `_merge_recovered_segments()` keeps a recovered segment only when it passes strict gates in `_recovered_segment_usable()`: non-empty real words (segments whose tokens are all non-lexical filler/grunts are dropped, repeated letters folded; repeated single-token filler such as a tripled interjection is dropped), plausible timing (span at most 2.5 s per word), the normal hallucination drop rules (blocklist, CJK in the English dub, repetition), and recovery-only gates: confidence limits (`no_speech_prob > 0.6`, `avg_logprob < -1.0`, `compression_ratio > 2.4`; unknown values do not fire), non-English subtitle credits, non-Latin script, and the current show's title line (show name from `SHOW_NAME` or the glossary). Merge carries `compression_ratio`, drops recovered words overlapping existing segments (including wordless ones), recovered segments or each other, clamps to the gap and sorts by time. Wired into `_transcribe_wav`, `_transcribe_local_wav` (hosted fallback) and `_transcribe_batch_wavs`; provider and audio.cpp results skip it.
- `hallucination.py`: new helpers used by the recovered-slice gate only: `has_foreign_script()` / `FOREIGN_SCRIPT`, `is_credit_line()` / `CREDIT_TEXT` (English and localized subtitle-credit wording), `is_repeated_filler()`, and `is_show_title_line()`. `drop_reason()` and the normal card gate are unchanged.
- `asr_result.py`: `ASRSegment` carries an optional `compression_ratio=None`; the adapter reads it from faster-whisper segments, so the recovery code can gate on it.
- `qc.py`: unchanged schema 6 (`skip_window_gaps`, `skip_window_recovered`, `skip_window_empty`, `skip_window_capped`, `skip_window_failed`); a slice whose recovered segments are all rejected by the strict gates counts as `empty` and adds nothing.
- `tests/test_skipped_window.py`: 28 tests with invented data; adds ranking and cap cases, the strict gates (no_speech_prob, avg_logprob, compression_ratio, localized credits, foreign script, repeated filler, title line), and keeps the 33.8 s recovery, threshold/leading/trailing, grunt, blocklist, overlap and budget cases.
- `changelog.d/skipped-window.md`: updated fixed entry.

### Threshold and cap evidence

Measured 2026-12-29 on `.team/notes/issue441/new/*.words.json` (274 segments, 2318 words, audio 1421.408 s): stretches >= 10 s: 11 (including 220.14-244.08 at 23.94 s); >= 12 s: 9; >= 15 s: 7; >= 20 s: 6. The leading stretch is 5.02 s and the trailing stretch 8.27 s, so neither adds a candidate. `.team/notes/issue441/gapscan-library.txt` (348 episodes, 16 shows, old signature): 94 gaps in 84 episodes; smallest 11.12 s; 93/94 >= 12 s; 90/94 >= 20 s; median 27.5 s. Chosen threshold 10.0 s: below the smallest library gap (11.12 s), so it covers all 94 old-signature gaps and wider seeks like the real run's 31.72 s gap (33.8 s start to start), while 11 candidates in a 24-minute episode is the scale the cap must bound (30 at 5 s). The detector on the issue words returns 11 gaps including (220.14, 244.08); the 33.8 s geometry returns (220.52, 252.24).

Cap and ranking (realrun2, 2026-12-29): 11-17 stretches of 10 s or more were detected per episode; the earlier 4-slice/120 s cap took them in time order, spent 32.1-52.5 GPU s extra per episode (8.0-13.1 GPU s per attempted slice), and capped real stretches that the earlier narrow build had recovered. The 4-slice attempts were mostly songs and silence. Ranking now puts the window-skip geometry (next segment starts 30-34 s after a short one; measured 30.00 s and 33.8 s start-to-start) first. The cap is 2 slices and 60 s of audio per episode. At the measured 8.0-13.1 GPU s per attempted slice, two slices add about 16-26 GPU s, 18-29% of a 24-minute episode's normal ~89 s GPU (GTX 1060 bakeoff, large-v3-turbo int8; `/docs/asr-bakeoff/gtx1060-6gb.json` records 88.8 s wall for the 24-minute episode), against 36-59% for the old 4-slice cap; the worst measured rate (0.63 GPU s per audio second) over 60 s is 38 s (43%). The 60 s budget fits the two real stretches in one real-run episode (27.16 + 31.8 = 58.96 s) and the 33.8 s case; the known real stretches are 22.4-31.8 s. Two song stretches in another episode (34.16 s and 36.02 s) exceed the 34 s single-window bound and are not attempted. On the issue words the latest run would attempt the window-skip stretch first (its 30.0 s geometry), then the other bounded candidates; gaps beyond the caps count as `capped`.

### Strict gate thresholds and realrun2 calculation

- Confidence gates (recovered slices only): `no_speech_prob` above 0.6 (faster-whisper's default no-speech threshold; the main pass keeps 0.9 to preserve quiet speech), `avg_logprob` below -1.0 (the real recovered lines measured -0.36 to -0.42; the main decode log-prob threshold is -2.0), and `compression_ratio` above 2.4 (whisper's default compression-ratio threshold). Unknown values do not fire. Measured real recovered lines in `realrun2.txt` with values in `rerun.txt` had `no_speech_prob` 0.00 and `avg_logprob` -0.36 to -0.42, so all pass these limits.
- Text gates: the normal `hallucination.drop_reason` (blocklist, CJK, repetition) plus recovery-only localized subtitle credits, non-Latin script, repeated single-token filler, and the show title line. On the 15 recovered lines listed in `realrun2.txt`, the text and timing gates keep 12 and drop 3: 1 non-English subtitle credit, 1 show-title line, and 1 repeated-filler line. The confidence gates keep all 9 lines that have measured confidence values in `rerun.txt`; `compression_ratio` was not recorded in the notes, so that gate is not evaluated on the real lines; the other 6 lines have no confidence values in the notes. One remaining 2-word suspected song line passes every gate (0.33 s per word, no text signal). The long narration (69 words in 21.82 s, 0.32 s per word) stays.

### Checks

- Red first: before the follow-up implementation, 13 of the new or updated tests failed on the a8a1d303 files in a /tmp copy (ranking, cap, audio budget, confidence gates, localized credits, foreign script, repeated filler, title line); 28 pass on the new code.
- `PYTEST_XDIST_AUTO_NUM_WORKERS=8 /home/xena/work/dubtitlerr/DubTitlerr/.venv/bin/pytest -q -n 8 tests/test_skipped_window.py tests/test_qc.py tests/test_hallucination.py tests/test_asr_result.py`: exit 0 (123 passed; `test_skipped_window.py` alone collects 28).
- `PYTEST_XDIST_AUTO_NUM_WORKERS=8 /home/xena/work/dubtitlerr/DubTitlerr/.venv/bin/pytest -q -n 8` (full suite, Python 3.13): exit 0, reached 100% (log `/tmp/skipwide2-full.log`).
- `PYTEST_XDIST_AUTO_NUM_WORKERS=8 procoder check --paths-from -` over the six changed files with `.venv/bin` on `PATH`: `6 clean, 0 unformatted, 0 unchecked, 0 out of scope, 43 hygiene finding(s) (0 blocking)`, exit 0 (log `/tmp/skipwide2-check.log`).
- `ruff check generate.py hallucination.py asr_result.py tests/test_skipped_window.py` and `ruff format --check`: clean.
- Unverified: no GPU or real-audio re-run was made from this worktree; the new gates were tested with a fake model and invented data, and the thresholds were chosen from the notes, not measured on new audio. `compression_ratio` on the real recovered lines was not recorded.

### TRANSCRIBE_VERSION

Stays 4 (not bumped). `common.py`'s rule bumps for decoder-affecting changes; the widened pass and the ranking/gates use the same decoder options (only `clip_timestamps` adds a slice range) and change no model, beam, compute type, threshold, VAD or prompt. A bump would force all 576 stamps (about 2 GPU-days) to re-transcribe. Existing episodes keep their old words until their stamp is deleted or a rebuild is forced.

### Judgement calls

- Leading and trailing stretches are included: a long silence before the first segment or after the last is attempted and rejected by the gates if it is music or noise. The cap bounds that cost.
- The ranking cut-offs (next segment 30-34 s after a short previous segment of at most 10 s; candidate stretches 20 s or more; a stretch over 34 s not attempted) come from the measured window seek (30.00 s and 33.8 s start-to-start) and the real-run stretch lengths; a stretch longer than one 30 s window is treated as song, silence or action and counted `capped` rather than given a new qc counter.
- The strict timing gate rejects a recovered segment averaging more than 2.5 s per word. The earlier real-run suspicious segment was 10.46 s for three words (3.49 s/word); ordinary recovered lines in the same run were 0.28-0.38 s/word.
- The non-lexical filler list is deliberately small; a segment is dropped only when every token is a known vocalisation (after folding repeated letters), so a real line that starts with an interjection stays. Repeated single-token filler drops only a line made solely of one interjection repeated (for example a tripled "yeah"); a real line using the same word once stays.
- The recovery-only gates are not applied to normal transcription: the normal path's gates stay conservative (ADR 0002), and the new helpers live in `hallucination.py` without changing `drop_reason()`.
- Title-line matching uses `SHOW_NAME` (or the glossary's show name) with the year and TVDB suffix stripped; a sentence that merely mentions the show name stays.
- Merge protects whole existing segment spans, not only their words, so recovered words can never be inserted inside an existing segment (which would also break word order for wordless or sparse segments).
- No qc schema bump: rejected slices count as `empty`, and stretches longer than the single-window bound count as `capped`; a separate counter would require schema 7 and is not needed for the recovery totals.

### Offline tuning (2026-12-29, on top of 7a050fc0)

**One change:** a recovered segment that is only "thank you", "you" or "the end" is now rejected (`generate.py`, `SKIP_WINDOW_STOCK_PHRASES`, new parametrised test, changelog). Ranking, the 2-slice / 60 s cap and every threshold are unchanged. The GPU cost stated above (16-26 s) is superseded by the figures below.

**Method:** a throwaway replay outside the repo ran the module's own ranking and merge gates on the raw captured segments of 7 episodes (E0-E6, in capture filename order). The held-out captures were not opened. 259 segments were labelled from text alone, with no audio: 17 clear speech, 73 unsure, 169 non-speech (lyrics, theme lines, sign-offs, credits, grunts, gibberish). Recall is against speech the captures surfaced, not all speech in the episodes.

**Gates, every stretch attempted:**

|        | clear | unsure | non-speech | precision / recall, unsure excluded | precision / recall, unsure as speech |
| ------ | ----- | ------ | ---------- | ----------------------------------- | ------------------------------------ |
| before | 17    | 25     | 24         | 0.41 / 1.00                         | 0.64 / 0.47                          |
| after  | 17    | 25     | 5          | 0.77 / 1.00                         | 0.89 / 0.47                          |

- The 5 that still pass are 3 song-lyric segments, 1 theme-song line and 1 bare "goodbye". No gate tried removes the lyrics without costing speech.
- `avg_logprob` swept from -1.0 to -0.45: clear speech survives to -0.5, but from -1.0 to -0.6 (with the phrase gate) it removes 19 unsure segments and only 2 non-speech ones. Kept at -1.0.
- `no_speech_prob` was about 1e-9 or lower on every captured segment, so that gate never fires here. Tighter compression-ratio limits removed at most 1 more non-speech segment and lost 5 unsure ones; seconds-per-word limits gave no gain.
- The phrase list does not change if any one episode is left out: each of "thank you" and "you" occurs in at least two.

**Cap and ranking, after the gate change.** The captures hold no main-pass segments. Geometry comes from two other notes: real neighbours for E4 (its live words file), and the library gap scan's 30.0 s start-to-start stretches for all seven episodes (9 stretches, ranked top tier here). The scan read library words files, whose run can differ from the capture run, and it cannot show a 30.1-34 s geometry. GPU seconds are the captured per-slice figures, extra per episode.

| slices | clear speech of 17, other stretches by length | if other speech stretches have the geometry | mean GPU s | worst GPU s |
| ------ | --------------------------------------------- | ------------------------------------------- | ---------- | ----------- |
| 1      | 7                                             | 8                                           | 17         | 74          |
| 2      | 7                                             | 7 to 15                                     | 28         | 79          |
| 3      | 7                                             | 16                                          | 36         | 83          |
| 4      | 7                                             | 16                                          | 45         | 93          |
| 6      | 8                                             | 16                                          | 65         | 109         |

All stretches up to 34 s, with no slice limit, give 17 of 17 at a mean of 190 s and a worst case of 597 s. The GPU columns are for the "by length" order.

- At 2 slices: clear 7 (E4 and E5, both ranked first), unsure 2, non-speech 1.
- **Known risk, E1:** its three speech stretches (10 clear lines) are not in the library scan, and one of its 2 slices goes to a listed stretch that yields nothing. 9 of those lines sit in two stretches of about 20 s. If neither has the geometry, all 10 are lost at 2 or 3 slices. If they do, a 3rd slice recovers 9 of them for about 8 s more mean GPU. **Unverified** which; the cap of 2 is left for the lead to decide.
- Tried and not adopted: ranking by closeness to a target stretch length. It looked good fitted on all episodes (12 of 17 at 2 slices without geometry, half the GPU), but leave-one-episode-out gave 3 of 17. There are only 5 speech-bearing stretches, too few to fit an order. Trying leading and trailing stretches last made no material difference.
- Budget 60/90/120 s and maximum length 34/36/50 s did not improve on 60 s and 34 s.
- A real "thank you" that stands alone as its own segment inside a recovered slice is now lost. Main-pass lines are unaffected.
- "The end" is precautionary: every captured one was already rejected by the confidence or timing gates.

**Checks for this change**

- Red first: the 3 cases of `test_a_bare_stock_phrase_is_dropped_but_a_sentence_containing_it_is_kept` failed before the gate and pass after it; `tests/test_skipped_window.py` now has 31 tests, all passing.
- `PYTEST_XDIST_AUTO_NUM_WORKERS=8 pytest -q -n 8` (full suite): exit 0.
- `procoder check --paths-from -` over the four changed files: exit 0, 0 blocking.
- `ruff check` and `ruff format --check` on the changed Python files: clean.

**Escalations**

- To settle the cap: capture the main-pass segments for E1 (and ideally the other five).
- Idea only, not implemented: slice cost varies widely (up to 74 s for one slice), probably from temperature fallback (unverified). Limiting it on recovery slices would break the "same options" requirement, so it needs a decision.
- `hallucination.py` and `asr_result.py` were changed by earlier commits on this branch but are outside `Owns:`. This change does not touch them.
