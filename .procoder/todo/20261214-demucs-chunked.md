# feat(tools): separate_vocals.py separates long audio in overlapping chunks, so a 142-min film fits a 6 GiB RAM cap (#68)

Status: closed 2026-12-15
Created: 2026-12-14
Type: code
Assigned: coder (code-coder3)
Reason: Homelab's GPU kit skips the 142-min Kaguya film because Demucs at default settings needs about 15 GiB of host RAM, and Garudamon is capped at 6 GiB (Plex runs there). This was critic note I1 on Demucs part 1 (#118).
Issue: XenaRathon/DubTitlerr#68
Owns: tools/separate_vocals.py, docs/asr-bakeoff/demucs.md (cache key and chunking flags), tests/test_separate_vocals.py, tools/README or docs/asr-bakeoff/README.md (the separate_vocals section only), CHANGELOG.md (one [Unreleased] line), .procoder/todo/20261214-demucs-chunked.md (Result only)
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

- [x] Long audio is separated in overlapping windows streamed to disk with a crossfade; short audio keeps the single-pass output byte-identical; --chunk-min and overlap flags exist.
- [x] A test shows peak RAM stays flat as input length doubles; seam continuity and temp-file cleanup are tested; the cache key covers chunking, model and segment.
- [x] Full-suite summary line and gate pasted exactly; `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

<!-- close-gate:begin sha256=a69287d261ba030b1984bc1ac3a8f91706fbdde514023aacf28ee34d767f3ffd -->

Head: 8c876aab606d96f0489a649d87224a121d216a58
Criteria sha256: f5ed1768f321a1b875856aba7948f87b5b02099176e1ea723c20c5be61eca504

- reviewer: code-reviewer3; review_sha 6c0a6521d92f3e107e220bed6b26cd2e508af66a; verdict PASS; file /home/xena/work/code/.team/reviews/20261214-demucs-chunked/reviewer-6c0a652.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info
- critic: critic; review_sha 6c0a6521d92f3e107e220bed6b26cd2e508af66a; verdict PASS; file /home/xena/work/code/.team/reviews/20261214-demucs-chunked/critic-6c0a652.json; findings: 0 blocker, 0 should-fix, 0 nit, 2 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49465218324/job/152271878186 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49465218324/job/152271877797 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49465218324/job/152271878050 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/152272089456                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49465221400/job/152271881455 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49465221400/job/152271881498 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49465221400/job/152271881682 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49465221400/job/152271881241 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49465221400/job/152271881446 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49465221400/job/152271881316 |

<!-- close-gate:end -->

## Result

1. What changed

- `tools/separate_vocals.py`: long inputs are separated in `--chunk-min` windows (default 10 min, `0` = unchunked) with a `--chunk-overlap`/`--overlap` crossfade (default 5 s); windows are copied from the extracted wav one at a time and each 16 kHz mono window stem is streamed into the output with a linear crossfade; short inputs keep the unchanged single-pass path. Cache keys now cover the path, model, segment and both chunking settings; cost files log/record `windows`, `chunk_min`, `chunk_overlap` and `peak_rss_bytes`.
- `tests/test_separate_vocals.py`: added/updated tests for byte-identical short-audio single-pass output, chunked window counts/streaming, sine seam continuity, flat traced-memory peak as length doubles, per-window temp cleanup on success/failure, and cache-key settings.
- `docs/asr-bakeoff/README.md`: added the separate_vocals section for the chunking flags and cache-key behavior.
- `CHANGELOG.md`: one [Unreleased] Changed line for the chunked separation.

2. Evidence

- Targeted tests: `python -m pytest -o addopts="" -q tests/test_separate_vocals.py` → `21 passed in 0.76s`.
- The tests cover: short audio uses one whole-file separator call and byte-identical output (`test_short_audio_takes_the_single_pass_path_byte_for_byte`); `chunk_min=0` stays single-pass; 12 s at 6 s windows/1 s overlap calls the separator on `[96000, 96000, 32000]`-frame windows and writes a 192000-frame stem; the sine seam stays within 2 samples of the source and no adjacent step exceeds 1000; `tracemalloc` peak grows <2 MiB when the input doubles from 300 s to 600 s; all per-window temp paths are gone on success and on failure.
- `ruff check tools/separate_vocals.py tests/test_separate_vocals.py` → `All checks passed!`; `ruff format --check` on both files → `2 files already formatted`.
- Full suite with the worktree `.venv/bin` first on PATH: `python -m pytest` → `5439 passed in 375.06s (0:06:15)`.
- Gate: `procoder check tools/separate_vocals.py tests/test_separate_vocals.py docs/asr-bakeoff/README.md CHANGELOG.md .procoder/todo/20261214-demucs-chunked.md` → `procoder gate: 4 clean, 1 unformatted, 0 unchecked, 0 out of scope, 37 hygiene finding(s) (0 blocking)`. The one unformatted file is `CHANGELOG.md`; `procoder format` wants a blank line after the pre-existing `### Removed` heading, outside this task's one-line CHANGELOG edit (left untouched).
- Diff scope: `git diff --stat origin/main...HEAD` lists only `tools/separate_vocals.py`, `tests/test_separate_vocals.py`, `docs/asr-bakeoff/README.md`, `CHANGELOG.md`, and this task file.

3. Escalations

- Resolved: `docs/asr-bakeoff/demucs.md` now documents the chunking flags and new cache key, with the peak-RAM note (~18.3 MiB per default window; CPU-stub test <2 MiB growth from 300 s to 600 s; a real 6 GiB run remains unverified).
- No real Demucs/GPU run was attempted; per the task, the model seam is stubbed on CPU. The chunked path uses Demucs's own per-window separator call, unchanged from the single-pass call.

### Round 2 — reviewer REJECT at 7e8237b, fixes F1–F4

1. What changed

- `docs/asr-bakeoff/demucs.md` (F1): the Peak RAM paragraph now uses htdemucs's 44.1 kHz stereo float32 rate — one
  default 10-minute window is 201.9 MiB of input tensor plus 807.5 MiB for the four stems (≈1.0 GiB of tensor bytes
  before activations) — and marks the model-activation share unverified. Tensor bytes scale at ~101 MiB per
  window-minute, so the default probably fits the 6 GiB cap; `--chunk-min 2` (≈202 MiB of tensor bytes) is the
  fallback if the GPU host runs out of memory, and a real run there will confirm the peak via the cost file.
- `tools/separate_vocals.py` (F2): `chunk_plan` and `main` now reject `2 * overlap > window` with a clear message
  ("at most half the window (2 x overlap <= window)"), so `--chunk-min 0.1 --chunk-overlap 5` fails before any
  window runs instead of mid-episode. Audited `_separate_in_windows` for F1: `separated` is rebound every iteration
  and the carry is PCM overlap only, so one window's tensors are alive at a time — no code change needed.
- `tests/test_separate_vocals.py` (F2, F3): new tests for the half-window rejection (`chunk_plan` raises,
  exactly-half passes, `main` exits 2); replaced the sine seam test with alternating `+8000`/`-8000` window tones
  through a real pure-Python 44.1 kHz stereo to 16 kHz mono convert, asserting the 50/50 blend at both overlap
  midpoints, the seam starts, and step continuity; the convert step asserts every window arrived as 44.1 kHz stereo.
- This task file (F4): formatted with `procoder format`; the evidence below is the rerun on the final tree.

2. Evidence

- RED: both half-window tests failed before the fix (`DID NOT RAISE SystemExit`, reached the Demucs import); the new
  crossfade test was proven by mutation — with `_crossfade` sabotaged to a hard cut, the midpoint assertion fails.
- Targeted: `python -m pytest -o addopts="" -q tests/test_separate_vocals.py` → `23 passed in 0.65s`.
- `ruff check tools/separate_vocals.py tests/test_separate_vocals.py` → `All checks passed!`; `ruff format --check` →
  `2 files already formatted`.
- Full suite with the worktree `.venv/bin` first on PATH: `python -m pytest` → `5441 passed in 299.05s (0:04:59)`.
- Gate: `procoder gate: 5 clean, 1 unformatted, 0 unchecked, 0 out of scope, 41 hygiene finding(s) (0 blocking)` (the one unformatted file is the pre-existing `CHANGELOG.md` blank line; this task file is clean).
- No real Demucs/GPU run was attempted; the model seam stays stubbed per the task.

3. Escalations

- `CHANGELOG.md` is still reported unformatted by the gate (the pre-existing missing blank line after `### Removed`,
  outside this task's one-line edit); left untouched.

### Round 3 — reviewer REJECT at 9bcf75d, fix F1

1. What changed

- `tools/separate_vocals.py`: `_separate_in_windows` now indexes the separator return (`separated = separator.separate_audio_file(win_in)[1]`, so the origin tensor is never bound) and deletes `separated` in a `finally` right after `save_audio(separated["vocals"], ...)` writes the stem, before `convert` and the next window's separator call. The round-2 audit saying `separated` was rebound each iteration was wrong (Python evaluates the RHS before rebinding the local); corrected.
- `tests/test_separate_vocals.py`: `test_previous_window_stems_are_collected_before_the_next_separator_call` — a separator records weakrefs to the origin and all four returned stems for every window, checks at the start of each call that the previous window's objects have been collected, and the test asserts no leaks and all refs dead at the end.
- `docs/asr-bakeoff/demucs.md`: the Peak RAM paragraph now states each window's returned stems (and origin tensor) are released as soon as the vocals stem is written, before the next separator call.

2. Evidence

- RED: the new test failed before the fix with `leaks == [5, 5]` (origin + four stems alive when each next call started).
- GREEN: `python -m pytest -o addopts="" -q tests/test_separate_vocals.py` → `24 passed in 0.65s`.
- `ruff check` → `All checks passed!`; `ruff format --check` → `2 files already formatted`.
- Full suite (`.venv/bin` first on PATH, `python -m pytest`): `5442 passed in 298.18s (0:04:58)`.
- Gate (`PATH=$PWD/.venv/bin:$PATH procoder check tools/separate_vocals.py tests/test_separate_vocals.py docs/asr-bakeoff/demucs.md .procoder/todo/20261214-demucs-chunked.md`): `procoder gate: 4 clean, 0 unformatted, 0 unchecked, 0 out of scope, 42 hygiene finding(s) (0 blocking)`.
- `git diff --stat origin/main...HEAD` lists only Owns files.

## Review

7e8237b reviewer @ code-reviewer2: REJECT, verdict file reviews/20261214-demucs-chunked/reviewer-7e8237b.json

- **F1 should-fix — `docs/asr-bakeoff/demucs.md:64`: the 18.3 MiB figure is source PCM, not the peak RAM; the arithmetic is off by roughly an order of magnitude.** The extracted wav is 16 kHz mono s16, so a 10-minute window is 600 s × 16,000 × 2 bytes = 18.3 MiB **of input**, but Demucs consumes the window at its own 44.1 kHz, two-channel float32 rate (`separate_vocals.py:15`, and htdemucs returns four stems). A 10-minute input tensor is 600 × 44,100 × 2 × 4 = 211,680,000 B = 201.9 MiB, and the four returned stems are about 807.5 MiB together before model activations. The `test_peak_traced_memory...` stub only holds the window bytes in a Python object and measures `tracemalloc`; it never allocates torch tensors, so it cannot show that a real window fits 6 GiB. Correct the arithmetic and caveat (or lower the default window and measure real RSS); otherwise the task's headline RAM claim is unsupported.
- **F2 should-fix — `tools/separate_vocals.py:597`: `--chunk-overlap` is accepted up to just under the window, but `_append_window_wav` requires 2 × overlap ≤ the window for every intermediate window.** `main` only rejects `chunk_overlap >= chunk_min * 60`; `_append_window_wav` (line 246) then raises when `frames < head + tail`. Scenario: `--chunk-min 0.1 --chunk-overlap 5` (6 s windows, default 5 s overlap) is accepted, but a 12 s input yields full intermediate windows and the second window has 5 + 5 > 6 s, so the episode fails with "window stem is shorter than its crossfade overlap". Validate `2 * overlap <= window` (or reduce/merge the overlap) and add a test.
- **F3 nit — `tests/test_separate_vocals.py:561`: the seam test cannot detect a broken crossfade.** `PassThroughSeparator` returns the exact source window and `copy_convert` copies it, so adjacent windows contain identical samples; wrong weights (including 0/1 or no blending at all) still reproduce the expected sine. Add a separator whose adjacent window tails/heads differ, assert the weighted midpoint at the overlap, and cover the real 44.1 kHz → 16 kHz resample path.
- **F4 nit — `.procoder/todo/20261214-demucs-chunked.md:48`: the gate evidence is not reproducible.** The Result says `4 clean, 1 unformatted`, but a rerun with `.venv/bin` first on PATH over the same five files reports `3 clean, 2 unformatted` (CHANGELOG and this task file) with `0 blocking`. Format the task file or correct the evidence; the code findings are unaffected.

Checks performed: `HEAD` is `7e8237b5fbf57222fae0be28ffe398385c540f5d` and the tree was clean before the review append. The targeted file passes (`21` tests), the full suite with `.venv/bin` first on `PATH` passes (`5439 passed in 316.65s (0:05:16)`), and the short-audio path remains the unchanged `write_vocals_wav` call; the chunked path streams each window and its carry only, temp files are removed on success and failure, and the cache key covers path, model, segment, `chunk_min` and `chunk_overlap`. A `.venv`-PATH gate rerun reports `0 blocking` but `3 clean, 2 unformatted` (the second is this task file; the coder's Result said one unformatted), so the gate evidence is not exactly reproducible even though it does not block.

### Round 2 (reviewer 9bcf75d)

9bcf75d reviewer @ code-reviewer2: REJECT, verdict file reviews/20261214-demucs-chunked/reviewer-9bcf75d.json

- **F1 should-fix — `tools/separate_vocals.py:295`: the previous window's `separated` dict is still alive while the next `separator.separate_audio_file(win_in)` runs.** Python evaluates the RHS of `_, separated = ...` before rebinding the local, so the prior `separated` (all four stems) stays referenced during the next call. At the default 10-minute window that holds the previous window's output tensors (~807 MiB of stems) alongside the new window's input/working tensors instead of one window's tensors. Clear the reference before the next separator call (`separated = None`/`del`) or scope each window in a helper, and update `docs/asr-bakeoff/demucs.md:68-69` and the Result note that says `separated` is rebound each iteration. The revised arithmetic itself is right and the activation share is marked unverified.
- **F2/F3/F4 verified fixed:** `chunk_plan` and `main` now reject `2 × overlap > window` with the half-window message (exactly half still works); 23 targeted tests pass; mutating `_crossfade` to a hard cut and to reversed weights both make the new alternating-tone test fail; the task file is formatted and the gate rerun matches the Result (`5 clean, 1 unformatted, 0 unchecked, 0 out of scope, 41 hygiene finding(s) (0 blocking)`). Full suite with `.venv/bin` first on `PATH`: `5441 passed in 301.10s (0:05:01)`.

### Round 3 (reviewer 4baba7e)

4baba7e reviewer @ code-reviewer2: PASS, verdict file reviews/20261214-demucs-chunked/reviewer-4baba7e.json

Checked: HEAD is `4baba7e...` (matches REVIEW_SHA), tree clean, criteria hash matches. `_separate_in_windows` drops the origin tensor by indexing the returned pair and deletes `separated` in a `finally` immediately after `save_audio`, before `convert` and the next separator call. The new weakref test records origin plus all four stems for every window; with the old reference-holding behavior restored it fails with `leaks == [5, 5]`, so it is not trivial. Scratch exception tests (a `save_audio` failure and a second-call separator failure) leave all recorded weakrefs dead after the episode finishes, so tracebacks do not retain the tensors. The 24 targeted tests pass, including the short-path byte-identical and crossfade tests; full suite with `.venv/bin` first on PATH: `5442 passed in 314.20s (0:05:14)`. No findings.

6c0a652 reviewer @ code-reviewer3: PASS, verdict file reviews/20261214-demucs-chunked/reviewer-6c0a652.json

Checked: HEAD is 6c0a652 (matches REVIEW_SHA); criteria hash matches. `git diff HEAD^2..HEAD` lists only the separate_vocals feature files, CHANGELOG and the task file; `git diff 4baba7e HEAD` on `tools/separate_vocals.py`, `tests/test_separate_vocals.py`, `docs/asr-bakeoff/demucs.md` and `docs/asr-bakeoff/README.md` is empty, so our files are untouched since the prior PASS. The CHANGELOG has both `[Unreleased]` Added entries (publish gate and the separate_vocals chunking line) above the unchanged 0.4.0 section. With `.venv/bin` first on `PATH`, `tests/test_separate_vocals.py tests/test_publish_gate.py` pass: `71 passed in 4.25s`.

6c0a652 critic @ critic: PASS, verdict file reviews/20261214-demucs-chunked/critic-6c0a652.json

Checked: HEAD is 6c0a652 (matches the updated REVIEW_SHA); the criteria hash matches.

- **The merge is clean.** Excluding `CHANGELOG.md` and this task file, `git diff HEAD^2 HEAD` is byte-identical to the branch diff at 15edde7, and `git diff HEAD^1 HEAD` is byte-identical to main's changes. `tools/separate_vocals.py`, `tests/test_separate_vocals.py` and `docs/asr-bakeoff` are unchanged since 15edde7. The CHANGELOG has one `[Unreleased]` with our line added.
- `tests/test_separate_vocals.py` → `24 passed`.

- **The crossfade is exact at every edge.** I ran `_separate_in_windows` with an identity separator, `save_audio` and convert, on random 16 kHz input (0.6 s windows, 0.1 s overlap), at total lengths:
  - W+1, so the last window is O+1 frames, the shortest the plan can make;
  - W+O and W+O+1;
  - a 4-window case whose last window is O+1;
  - 5W+123.

  Each output was byte-identical to the input, with the same frame count, and nothing was left in the temp dir. The planner's last window is always longer than the overlap: the loop stops only once a window reaches the end, so the last start is at most total-O-1.

- **Nothing holds the whole file or stem.** Windows are copied from the extracted wav in 65,536-frame reads, the stem is streamed into one temp file, and only an overlap-sized carry (5 s at 16 kHz) is kept. The tracemalloc test holds peak traced memory flat as the input doubles, and the weakref test shows each window's stems freed before the next call.
- **The cache key** covers path, model, segment, `chunk_min` and `chunk_overlap`. Dropping the chunk fields fails a test.
- **Cleanup on failure:** per-window files are unlinked in a `finally`, the output temp is unlinked unless it was replaced, and the extraction dir is a `TemporaryDirectory`. Removing the output-temp unlink fails a test.
- **The short-audio path is unchanged:** `plan is None` runs main's single-pass code verbatim. Only the file name (the new key) and the new cost fields differ.
- Mutations: crossfade weight forced to 1 → 1 failed; key without chunking → 1 failed; output temp kept on failure → 1 failed. Reading each window in one call instead of 64k blocks passes, but that's still bounded by the window, so it isn't a RAM regression.
- [info] I1 `tools/separate_vocals.py:247`: the overlap is counted in input frames, but the blend reads frames after Demucs's 44.1 kHz round trip and ffmpeg's resample back to 16 kHz. If that round trip changes a window's frame count by a sample or two, later windows shift by that much (inaudible), and a last window within a couple of frames of the overlap would hit "window stem is shorter than its crossfade overlap" and fail the episode. That's vanishingly unlikely and not measured with real Demucs here; it could be clamped with a padded or trimmed head.
- [info] I2 `tools/separate_vocals.py:75`: the new key means stems made by main's version (key = path hash only) are recomputed (GPU time only; the CHANGELOG says keys changed). The device isn't in the key, so CPU and CUDA stems for the same settings share a file.
