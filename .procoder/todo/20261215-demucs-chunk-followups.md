# fix(tools): Demucs chunked separation follow-ups I1 and I2

Status: open
Created: 2026-12-15
Type: code
Review: single
Assigned: coder (Freebuff)
Reason: Two info findings from the review of the chunked Demucs separation (20261214-demucs-chunked) were left open at merge. I3 from the original #118 review (model and segment in the cache key) is already done, so it is not part of this task.
Owns: tools/separate_vocals.py, tests/test_separate_vocals.py (or the test file that covers separate_vocals today), CHANGELOG.md (one [Unreleased] > Fixed line), .procoder/todo/20261215-demucs-chunk-followups.md
Checkout: a worktree on branch `fix/demucs-chunk-followups`, from origin/main

## Description

Read the Findings section of `.procoder/todo/20261214-demucs-chunked.md` first (I1 and I2 there). Find the code by name; line numbers have moved. Keep the diff local.

1. **I1, window frame count after the 44.1 kHz round trip.** The overlap is counted in input frames, but the blend reads frames after Demucs's 44.1 kHz round trip and the ffmpeg resample back to 16 kHz. If that round trip changes a window's frame count by a sample or two, later windows shift by that much, and a last window within a couple of frames of the overlap fails with "window stem is shorter than its crossfade overlap". Make the blend robust: pad or trim each window's stem to the expected frame count (clamp a difference of a few frames, log it once per episode when it happens), and never fail an episode for a last window that is only a few frames short. A difference larger than a small tolerance (name it as a constant, with the reasoning) must still fail loudly. Tests: a stem one or two frames longer and shorter than expected blends to the right total length; a last window a few frames short of the overlap succeeds; a large mismatch still raises; the log line appears.
2. **I2, the device is not in the cache key.** CPU and CUDA stems for the same settings share a file. Do not change the key: the two outputs are equivalent for scoring, and splitting the cache would force a pointless recompute. Document it instead, in the module docstring and the README section for separate_vocals if one exists (one sentence each), and add a test that pins the decision: the key is identical for `cpu` and `cuda`, and differs for model, segment, chunk_min and chunk_overlap.

Merge origin/main into your branch before you finish. Run the full suite with `.venv/bin` first on PATH (single `-q`; if it prints no summary line, say so and give the exit code and collected count) and procoder check. Commit with NO trailer of any kind (no Co-authored-by, no Generated with), no personal names or local paths. Don't push. Write the Result under `## Result`.

## Acceptance criteria

- [ ] I1 is fixed with tests that fail without it, a named tolerance and a log line; a large mismatch still fails.
- [ ] I2 is documented and pinned by a test; the key itself is unchanged.
- [ ] The full-suite result and gate are pasted; `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

## Result
