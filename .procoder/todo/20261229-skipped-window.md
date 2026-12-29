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
