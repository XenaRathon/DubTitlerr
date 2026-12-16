# feat: batch several episodes through one audio.cpp call (step 2 of the audio.cpp contribution)

Status: closed 2026-12-16
Created: 2026-12-16
Type: code
Review: single
Assigned: coder
Reason: step 2 of an outside contribution (step 1, the backend, is merged as #147). The contribution batches several episodes into one `audiocpp_cli --batch-audio-dir` call so the model loads once per batch, and overlaps WAV extraction with transcription. Credit: an outside contributor (no handles in the public trail).
Owns: generate.py (the preflight/commit split of process(), process_batch, _prepare_batch, and the main-loop batching only), asr_audiocpp.py (transcribe_batch fixes only), settings_registry.py (AUDIOCPP_BATCH_SIZE only), tests/test_generate_batch.py (new), tests/test_asr_audiocpp.py, README.md and docs/wiki/Reference.md (one short paragraph / one row), CHANGELOG.md (one [Unreleased] > Added line), .procoder/todo/20261216-audiocpp-batch.md
Checkout: a worktree on branch `feat/audiocpp-batch`, from origin/main

## Description

Read the contributor's patch ~/work/code/.team/inbox/audiocpp-contrib.patch, the generate.py hunks: `_preflight_video`, `_segs_to_words`, `_commit_transcription`, `_prepare_batch`, `process_batch` and the main-loop batching with a one-worker ThreadPoolExecutor. Port them onto current main, which already has the backend (#147).

Rules:

1. **Behaviour must not change for anything but audiocpp with batch size > 1.** With faster-whisper (no `transcribe_batch`) or `AUDIOCPP_BATCH_SIZE=1`, the main loop calls `process()` exactly as now. `process()` after the split must do the same thing as today for every existing test (the split is a pure refactor; all current tests stay green untouched).
2. `AUDIOCPP_BATCH_SIZE` (default from the patch, 4; min 1): register and document it like the other `AUDIOCPP_*` settings; parse once with range validation and an error that names the variable; log the batch size in use, and that it came from the default or the env var.
3. Per-episode failure isolation: one episode failing to extract or transcribe must not lose the others in the batch; each episode keeps its own crash marker (`fail` file), result status and words.json write exactly as in the single path. A whole-batch GPU error behaves like the single path's GPU error (read what `process()` does with `FatalCudaError`/RuntimeError and match it).
4. Persist incrementally: each episode's words.json and text stages are committed as soon as its transcription is available, not at the end of the batch.
5. Temp WAVs: cleaned up on every path (success, failure, exception), including the prefetched next batch when the loop stops early (soft stop, Ctrl-C). Test it.
6. The watch/queue behaviour (stop requests, `seen` lists, ordering) must be identical; read the main loop and say in the Result how you kept it.
7. Do NOT take `strip_word_repeat_loops` (does not exist on main; separate task), whisper.cpp references, or any SSH code.
8. Tests (no GPU, no binary): batch of N with one extract failure, one transcription failure, success ordering, cleanup on early stop, size 1 and faster-whisper fall back to `process()`, env var validation and the log line.
9. Full suite with `.venv/bin` first on PATH (single -q, paste the summary line exactly), ruff, `procoder check` with the gate line. Commit with NO trailer, no personal names or local paths. Do not push. Report the HEAD sha.

## Acceptance criteria

- [x] With audiocpp and `AUDIOCPP_BATCH_SIZE` > 1 the main loop transcribes episodes in batches through one `transcribe_batch` call each; with faster-whisper or size 1 it calls `process()` as before, and every existing test passes unchanged.
- [x] A failure in one episode of a batch leaves the others committed; each commit happens as soon as that episode's transcription is available; temp WAVs are removed on success, failure and early stop; all tested.
- [x] `AUDIOCPP_BATCH_SIZE` is registered, validated with an error naming the variable, logged with its source, and documented; nothing from rule 7 is in the diff; the full suite and `procoder check` pass.

## Evidence

<!-- close-gate:begin sha256=d637df03bbe8b68ddaebeb8df4d91b086ba053e5ad2b062b8824af1a4ec08559 -->

Head: 10a6c533d1a7cc832b4ba8b5d154dc42544b8523
Criteria sha256: b7247f08383e7da5ea2f03356529af558e24e615afb9c5e60bd798d6bfd07d2a

- reviewer: code-reviewer3; review_sha 9e5ed79276f3efc288a9e191be5896a4ed82ad07; verdict PASS; file /home/xena/work/code/.team/reviews/20261216-audiocpp-batch/reviewer-9e5ed79.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49887824881/job/153740429414 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49887824881/job/153740429606 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49887824881/job/153740428901 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/153740818519                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49887833405/job/153740447560 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49887833405/job/153740448344 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49887833405/job/153740448164 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49887833405/job/153740448187 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49887833405/job/153740448480 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49887833405/job/153740448322 |

<!-- close-gate:end -->

## Result

Ported the episode batching onto current main.

- `generate.py`: split `process()` into `_preflight_video`, `_transcribe_wav`, `_segs_to_words` and `_commit_transcription` (plus `_record_episode_failure` shared with the single loop), so the single path is the same sequence of checks, extraction, transcription and commit. Added `_prepare_batch` (up-front preflight/extraction into a `TemporaryDirectory`), `process_batch` (one `transcribe_batch` call, committing each episode as soon as its result is read), and `_batch_transcribe` (ordered slices of `transcribe_todo` with a one-worker `ThreadPoolExecutor` prefetching the next batch's WAVs).
- `AUDIOCPP_BATCH_SIZE`: `_batch_size()` parses once against 1..64, defaults to 4 and raises a `ValueError` naming the variable on bad input; registered in `settings_registry.py` (int, default 4, min 1, max 64) and documented in `README.md`, `docs/wiki/Reference.md` and `CHANGELOG.md`. Main logs `asr batch size=N source=default` or `source=env AUDIOCPP_BATCH_SIZE`; invalid values log `FATAL: AUDIOCPP_BATCH_SIZE ...` and exit 2.
- Isolation: extraction failures are per-episode statuses in `_prepare_batch` and never enter the model call. A whole-batch GPU `RuntimeError` is re-raised to the batch loop's single-path handling (exit 3, in-flight markers kept; cuBLAS int8 hint exits 78 and drops the batch's markers). Any other batch transcription failure falls back to one episode at a time using the already-extracted WAVs: healthy episodes commit, the failing episode gets `status=error`, its `.fail` marker is removed and its `.dubtitles.crash.json` written exactly as the single path. Commit failures are isolated per episode the same way.
- Incremental persistence: each episode's `_commit_transcription` (words.json then text stages) runs immediately after its result is available, inside the batch loop, and `_BATCH_STATS` snapshots `_LAST_STATS` per episode so `lastrun.json` totals stay correct when several episodes commit in one batch.
- Temp WAVs: `process_batch` cleans its temp dir in `finally` on success, failure and GPU exceptions; `_batch_transcribe` cleans a prefetched next batch (including a still-running `_prepare_batch` future) on stop, exception and `finally`, and `_prepare_batch` cleans up if extraction/preflight raises.
- Watch/queue behaviour: `partition_todo`, `needs_work` and the text loop are untouched. The batch path takes consecutive slices of the same ordered `transcribe_todo`, so episode order is identical; `common.stop_requested()` is checked before starting each batch and before submitting each prefetch (single path checks before each episode), logging the same `stop requested: not starting` line for the first episode of the skipped batch and cleaning the prefetch; each episode still gets its `→ <basename>` line and `_run_status(v, sweep)` call. There is no `seen` state in `generate.py`; none was added or changed.
- Fallbacks: batching requires `WMODEL` to have `transcribe_batch`, batch size > 1 and at least two transcribe episodes; otherwise the existing `process()` loop runs unchanged. Artifact/status handling uses `_BATCH_STATS` only inside batch mode.
- `asr_audiocpp.py` needed no `transcribe_batch` changes for this step; its existing batch entry point is used as-is.

Tests (`tests/test_generate_batch.py`, 19 cases): batch of three with one extract failure, a batch transcription failure isolating one episode (crash record and markers checked), GPU error cleanup and exit 3/78 in main, early-stop cleanup of the prefetched batch's temp WAVs, main batching order and one `transcribe_batch` per batch, size 1 and no-`transcribe_batch` fallbacks to `process()`, default/env log lines, `_batch_size()` bounds/default and invalid-value errors naming the variable.

Evidence:

- Full suite (`.venv/bin` first on `PATH`): `5806 passed in 306.58s (0:05:06)`.
- `ruff check` and `ruff format --check` clean on changed Python files.
- `procoder check`: `procoder gate: 7 clean, 0 unformatted, 0 unchecked, 0 out of scope, 148 hygiene finding(s) (0 blocking)`.

Commit: feat(asr): batch episodes through one audiocpp call (no trailer, not pushed).

### Round 2

- **K1:** `_prepare_batch` now catches a preflight/extraction/`media_duration` exception per episode and mirrors the single path: non-GPU exceptions log `ERROR`, call `_record_episode_failure` (crash record, no fail marker), set that episode's status to `error`, and leave the rest of the batch ready. `RuntimeError` is re-raised and `_batch_transcribe` catches it around both `next_future.result()` and `process_batch`, routing to the shared `_abort_batch_gpu_error` (exit 3, or exit 78 for the cuBLAS int8 hint) just as `main` does for `process()`.
- **K2:** the non-GPU fallback in `process_batch` first clears every ready episode's `.fail` marker, then sets one marker immediately before each episode's own attempt. An episode that commits clears it; an episode whose attempt raises `RuntimeError` keeps its marker; episodes later in the batch were never marked. A whole-batch GPU error keeps markers only for the episodes in the attempted batch (all were passed to the one `transcribe_batch` call); prefetched or skipped batches never get markers. The early-stop and GPU-error tests assert marker presence on attempted episodes and absence on unattempted ones.
- **N1:** added tests for `extract_wav` raising `subprocess.TimeoutExpired` on episode 1 of 2, a `_preflight_video` raising `OSError` on episode 1 of 2, the fallback with ep0 committed / ep1 `RuntimeError` / ep2 unattempted (markers `[False, True, False]`, exit 3), a prepare-time `RuntimeError` exiting 3 with no markers, and marker assertions on the early-stop and whole-batch GPU paths.

Evidence:

- Full suite (`.venv/bin` first on `PATH`): `5810 passed in 307.34s (0:05:07)`.
- `ruff check` and `ruff format --check` clean on changed Python files.
- `procoder check`: `procoder gate: 3 clean, 0 unformatted, 0 unchecked, 0 out of scope, 134 hygiene finding(s) (0 blocking)`.

## Review

6d6869555bd351ecd9c551f6255d123ab7606421 reviewer @ code-reviewer3: REJECT

- **K1 [blocker] `generate.py:1213` / `generate.py:1435`:** a single episode's preflight or `extract_wav` exception aborts the whole batch. `_prepare_batch` catches `BaseException`, cleans its temp dir, and re-raises; the worker's future then raises out of `prepared = next_future.result()` in `_batch_transcribe`, with no per-episode handling, so the other episodes in that batch (and the show) are lost. The single path in main catches an `extract_wav` exception per episode and continues. A probe with `extract_wav` raising `subprocess.TimeoutExpired` on episode 1 of 2 confirmed `_prepare_batch` raises for the whole batch. Catch per-episode exceptions in `_prepare_batch`, record their per-episode status/crash record, and keep the rest of the batch; add a test for this path.
- **K2 [blocker] `generate.py:1266` / `generate.py:1244`:** the one-at-a-time fallback poisons unattempted episodes. `process_batch` sets a `.fail` marker for every ready episode before the batch call. If the batch call raises a non-GPU error, `_transcribe_one_batch_item` re-raises a per-episode `RuntimeError` immediately; the later episodes never run but keep the `.fail` markers, and `_batch_transcribe` exits 3 without clearing them unless the cuBLAS hint matches. A probe with three ready episodes (ep0 succeeds, ep1 raises `RuntimeError`) produced fail markers `[False, True, True]`: ep2 was never attempted and will be skipped as `skip-prior-crash` on the next sweep. The single path only marks the episode it is actually processing. Clear the markers for episodes not yet attempted when aborting, or set them only when the episode is actually attempted; add a test for a `RuntimeError` in the fallback.
- **N1 [nit] `tests/test_generate_batch.py:87` and `:104`:** the tests inject only `extract_wav` returning False and a batch `ValueError`; neither of the exception paths above (an extract exception or a per-episode `RuntimeError` in fallback) is covered, so both defects pass the suite.

**Evidence:** targeted `tests/test_generate_batch.py tests/test_generate.py tests/test_asr_audiocpp.py tests/test_settings_registry_scan.py tests/test_settings_registry.py` passed; full suite (`.venv/bin` first on PATH, `python -m pytest -q`) passed all collected tests, 5806 per the coder's summary; `ruff check` on the changed code passes. The diff is limited to the seven Owns files and contains no `strip_word_repeat_loops`, whisper.cpp, SSH or unrelated code. `process()` refactor and the batching-off path match main, and the batch-size setting/log/docs and temp-dir cleanup on the tested paths are correct.

9e5ed79276f3efc288a9e191be5896a4ed82ad07 reviewer @ code-reviewer3: PASS

- **K1:** `_prepare_batch` now isolates per-episode preflight/extract/`media_duration` exceptions: non-GPU exceptions log, call `_record_episode_failure` (crash record, no fail marker), set that episode to `error`, and keep the rest ready; RuntimeError follows the single-path GPU exit through `_abort_batch_gpu_error`. Re-probing `extract_wav` raising `TimeoutExpired` on ep1 left ep0 ready and ep1 `error`.
- **K2:** fallback now clears the stored `.fail` markers first and sets each marker just before that episode's attempt. The re-probe produced `[False, True, False]` (ep0 committed, ep1 RuntimeError, ep2 unattempted), and the early-stop/whole-batch GPU/prepare-GPU tests assert attempted versus unattempted markers correctly.
- **N1:** the new tests cover the extract/preflight exception paths, fallback RuntimeError marker state, early-stop markers and prepare-time GPU error. Mutation check: reverting `generate.py` to round 1 made four new tests fail (`extract exception`, `preflight exception`, `fallback RuntimeError`, `prepare GPU`); restored cleanly.

The fix diff is limited to `generate.py`, `tests/test_generate_batch.py` and the task file; no unrelated code or new temp-dir leak. Targeted tests pass; full suite (`.venv/bin` first on PATH) passed all collected tests, 5810 per the coder's summary; ruff check passes.
