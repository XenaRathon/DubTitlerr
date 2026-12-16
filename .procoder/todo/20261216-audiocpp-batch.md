# feat: batch several episodes through one audio.cpp call (step 2 of the audio.cpp contribution)

Status: open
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

- [ ] With audiocpp and `AUDIOCPP_BATCH_SIZE` > 1 the main loop transcribes episodes in batches through one `transcribe_batch` call each; with faster-whisper or size 1 it calls `process()` as before, and every existing test passes unchanged.
- [ ] A failure in one episode of a batch leaves the others committed; each commit happens as soon as that episode's transcription is available; temp WAVs are removed on success, failure and early stop; all tested.
- [ ] `AUDIOCPP_BATCH_SIZE` is registered, validated with an error naming the variable, logged with its source, and documented; nothing from rule 7 is in the diff; the full suite and `procoder check` pass.

## Evidence

## Result
