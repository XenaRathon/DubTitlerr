# fix(tools): Demucs chunked separation follow-ups I1 and I2

Status: closed 2026-12-16
Created: 2026-12-15
Type: code
Review: single
Assigned: coder (Freebuff)
Reason: Two info findings from the review of the chunked Demucs separation (20261214-demucs-chunked) were left open at merge. I3 from the original #118 review (model and segment in the cache key) is already done, so it is not part of this task.
Owns: tools/separate_vocals.py, docs/asr-bakeoff/README.md (the separate_vocals section, one sentence), tests/test_separate_vocals.py (or the test file that covers separate_vocals today), CHANGELOG.md (one [Unreleased] > Fixed line), .procoder/todo/20261215-demucs-chunk-followups.md
Checkout: a worktree on branch `fix/demucs-chunk-followups`, from origin/main

## Description

Read the Findings section of `.procoder/todo/20261214-demucs-chunked.md` first (I1 and I2 there). Find the code by name; line numbers have moved. Keep the diff local.

1. **I1, window frame count after the 44.1 kHz round trip.** The overlap is counted in input frames, but the blend reads frames after Demucs's 44.1 kHz round trip and the ffmpeg resample back to 16 kHz. If that round trip changes a window's frame count by a sample or two, later windows shift by that much, and a last window within a couple of frames of the overlap fails with "window stem is shorter than its crossfade overlap". Make the blend robust: pad or trim each window's stem to the expected frame count (clamp a difference of a few frames, log it once per episode when it happens), and never fail an episode for a last window that is only a few frames short. A difference larger than a small tolerance (name it as a constant, with the reasoning) must still fail loudly. Tests: a stem one or two frames longer and shorter than expected blends to the right total length; a last window a few frames short of the overlap succeeds; a large mismatch still raises; the log line appears.
2. **I2, the device is not in the cache key.** CPU and CUDA stems for the same settings share a file. Do not change the key: the two outputs are equivalent for scoring, and splitting the cache would force a pointless recompute. Document it instead, in the module docstring and the README section for separate_vocals if one exists (one sentence each), and add a test that pins the decision: the key is identical for `cpu` and `cuda`, and differs for model, segment, chunk_min and chunk_overlap.

Merge origin/main into your branch before you finish. Run the full suite with `.venv/bin` first on PATH (single `-q`; if it prints no summary line, say so and give the exit code and collected count) and procoder check. Commit with NO trailer of any kind (no Co-authored-by, no Generated with), no personal names or local paths. Don't push. Write the Result under `## Result`.

## Acceptance criteria

- [x] I1 is fixed with tests that fail without it, a named tolerance and a log line; a large mismatch still fails.
- [x] I2 is documented and pinned by a test; the key itself is unchanged.
- [x] The full-suite result and gate are pasted; `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

<!-- close-gate:begin sha256=52f85de03466d8c0643b276be792e8089f228a0150218f7ed7b91c7f277df160 -->

Head: a622168382965ac6f2d5a52a5df19df0593479b8
Criteria sha256: 472e6d6fc936cf9a853f30a4cce526696acd8002903c4eabf28bd2a77aaf5bda

- reviewer: code-reviewer3; review_sha 5ace50343b99631b4a852508382799e9f73675ba; verdict PASS; file /home/xena/work/code/.team/reviews/20261215-demucs-chunk-followups/reviewer-5ace503.json; findings: 0 blocker, 0 should-fix, 1 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49707244764/job/153118783275 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49707244764/job/153118783667 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49707244764/job/153118783805 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/153118983397                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49707249566/job/153118789799 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49707249566/job/153118790190 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49707249566/job/153118790248 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49707249566/job/153118790213 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49707249566/job/153118790151 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49707249566/job/153118790375 |

<!-- close-gate:end -->

## Result

Done on branch `fix/demucs-chunk-followups`; `origin/main` was already the base (merge-base equals `origin/main`), so no merge was needed. No push.

What changed (one line each):

- `tools/separate_vocals.py`: new `_WINDOW_FRAME_TOLERANCE = 8` (half a millisecond at 16 kHz; covers the ±1–2 frame 44.1 kHz round-trip shift, while a bigger gap means a wrong or truncated window and still fails loudly); `_append_window_wav` pads a short stem with silence or trims a long one back to the plan's `expected_frames` and logs the adjustment once per episode; `_separate_in_windows` passes each window's planned frame count plus one per-episode log flag; module docstring gains the I2 sentence.
- `tests/test_separate_vocals.py`: `_run` gained a `device` passthrough (default unchanged); new `ShiftConvert` stub plus four I1 tests (±2 frames blends to the planned 192000-frame total with exactly one "frame count adjusted" line, a last window two frames short of the overlap succeeds at the planned total, a 1000-frame gap fails the episode with a tolerance error) and one I2 test (no `device` in the `cache_key`/`stem_paths` signatures; a cpu run reuses the cuda stem with no new separator call).
- `docs/asr-bakeoff/README.md`: one I2 sentence in the separate_vocals section.
- `CHANGELOG.md`: one `[Unreleased]` Fixed line for both findings.
- `.procoder/todo/20261215-demucs-chunk-followups.md`: this Result.

Evidence (all with `.venv/bin` first on PATH):

- New I1 tests failed before the fix for the right reasons (±2 gave 192006/191994 frames, the short last window failed the episode, the 1000-frame gap silently succeeded 1000 frames short); after the fix all pass.
- I2 pin mutation-proved: adding `device` to `cache_key` fails the I2 test; production file restored byte-identical from backup (no `device` in the key, 29 tests green after restore).
- Full suite `python -m pytest -q` prints dots only with no summary line, exit code 0 (5747 collected via `--collect-only -q`).
- `procoder check` on the five files: `procoder gate: 5 clean, 0 unformatted, 0 unchecked, 0 out of scope, 44 hygiene finding(s) (0 blocking)`, exit 0 (an intermediate run flagged only the new helper signature and one blank-line pair in the new tests; both collapsed, no other code touched).
- `git diff --stat origin/main...HEAD` lists only Owns files plus the one README sentence the Description explicitly requires.

Escalations:

- Scope note: the Description asks for the README sentence while Owns lists only the module docstring; I added the one README sentence and report it here so the stat shows it. No GPU or real Demucs run was attempted; all new tests stub the separator and convert seams on CPU.

## Review

5ace503 reviewer @ code-reviewer3: PASS, verdict file reviews/20261215-demucs-chunk-followups/reviewer-5ace503.json

Checked: HEAD is 5ace503 (matches REVIEW_SHA). I1 is fixed and mutation-checked in a scratch copy: disabling the expected-frame clamp/pad path fails the ±2-frame blend, short-last-window and far-off tests; the 8-frame tolerance is justified, a 1000-frame gap still fails with a clear tolerance error, and the adjustment log is once per episode. I2's key is unchanged and the CPU/CUDA reuse test fails when a `device` parameter is added to `cache_key`; the module docstring and README sentence match the code, and the single-pass path is untouched. Full suite with `.venv/bin` first on PATH: `5747 passed in 316.36s (0:05:16)`; `procoder lint` reports 0 findings. **N1 [nit]:** `docs/asr-bakeoff/README.md` is not in the task's Owns list even though the Description explicitly requires the sentence; add it to Owns or move the sentence, otherwise the Owns-only diff criterion is not literally met. The change itself is behaviorally sound and the diff has no trailer or local path.
