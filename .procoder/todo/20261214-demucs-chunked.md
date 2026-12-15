# feat(tools): separate_vocals.py separates long audio in overlapping chunks, so a 142-min film fits a 6 GiB RAM cap (#68)

Status: open
Created: 2026-12-14
Type: code
Assigned: coder (code-coder3)
Reason: Homelab's GPU kit skips the 142-min Kaguya film because Demucs at default settings needs about 15 GiB of host RAM, and Garudamon is capped at 6 GiB (Plex runs there). This was critic note I1 on Demucs part 1 (#118).
Issue: XenaRathon/DubTitlerr#68
Owns: tools/separate_vocals.py, tests/test_separate_vocals.py, tools/README or docs/asr-bakeoff/README.md (the separate_vocals section only), CHANGELOG.md (one [Unreleased] line), .procoder/todo/20261214-demucs-chunked.md (Result only)
Checkout: /home/xena/work/code/DubTitlerr-demucs-chunk, branch `feat/demucs-chunked`, from origin/main cad9e7a

## Description

1. **Chunked separation:** process the input in windows (default 10 min, flag `--chunk-min`), each with an overlap (default 5 s, flag), read from disk one window at a time.
   - Never load the whole waveform or the whole stem into RAM: stream each window's vocals into the output file.
   - Join windows with a linear crossfade across the overlap.
   - Audio shorter than one window takes the current single-pass path unchanged; the cache output is byte-identical for it (test).
2. **Peak RAM bounded by the window, not by the film:**
   - Measure the peak RSS (`resource.getrusage` or tracemalloc) on a synthetic long input, with a stub model on CPU, and show it stays flat as the length doubles (test).
   - Log the window count and the measured peak.
3. **The cache key** includes the chunking parameters, so a chunked stem never reuses an unchunked one or the reverse. While you're there, include the model and segment too; that was critic I3 on #118, if not already done.
4. **Seams:** a test shows the crossfade leaves no discontinuity, with a sine wave across a window boundary that stays continuous within a tolerance.
5. **Temp files** from each window are removed on success and on failure (test).

No network or real model in tests: stub the Demucs call seam. Prove the full suite with `.venv/bin` first on PATH, and paste its summary line exactly, plus the gate. Commit on the branch, and don't push.

## Acceptance criteria

- [ ] Long audio is separated in overlapping windows streamed to disk with a crossfade; short audio keeps the single-pass output byte-identical; --chunk-min and overlap flags exist.
- [ ] A test shows peak RAM stays flat as input length doubles; seam continuity and temp-file cleanup are tested; the cache key covers chunking, model and segment.
- [ ] Full-suite summary line and gate pasted exactly; `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

## Result
