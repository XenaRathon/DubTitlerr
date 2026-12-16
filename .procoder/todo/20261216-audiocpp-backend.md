# feat: audio.cpp (Cohere Transcribe 2) ASR backend behind ASR_BACKEND

Status: open
Created: 2026-12-16
Type: code
Review: single
Assigned: coder
Reason: an outside contributor offered a working audio.cpp backend for Cohere Transcribe 2. We take it in three steps: this task is the backend alone (step 1); batching (step 2) and optional SSH extraction (step 3) follow as separate tasks. Credit: the contributor, by their public noreply address only if one is known, otherwise "an outside contributor" (no handles in the public trail).
Owns: asr_audiocpp.py (new), tests/test_asr_audiocpp.py (new), generate.py (the backend switch only: imports, model construction, `_model_version`, the MODEL fallback), Dockerfile.builder (the COPY line only), tests/test_dockerfile_copy.py (only if the drift test needs the new file), settings_registry.py and its docs/tests only if env vars must be registered, README.md and docs/wiki/Reference.md (one short section on ASR_BACKEND), CHANGELOG.md (one [Unreleased] > Added line), .procoder/todo/20261216-audiocpp-backend.md
Checkout: a worktree on branch `feat/audiocpp-backend`, from origin/main

## Description

The contributor's patch is at ~/work/code/.team/inbox/audiocpp-contrib.patch (read all of it; it applies cleanly to origin/main). Take ONLY these parts of it:

- `asr_audiocpp.py` and `tests/test_asr_audiocpp.py` as written, then review them yourself (subprocess calls stay list-form with no shell; timeouts; error mapping to RuntimeError for GPU errors and ValueError otherwise; leaving temp dirs clean).
- A minimal backend switch in `generate.py`: `ASR_BACKEND` unset or any other value keeps faster-whisper exactly as now (same import, same default model, same behaviour); `ASR_BACKEND=audiocpp` (accept the aliases `audio.cpp` and `cohere`) uses `asr_audiocpp.AudioCppModel`. Import audiocpp lazily, only when selected, and keep the faster-whisper import failure behaviour unchanged.
- `_model_version()` returns the backend's version when audiocpp is selected.
- `Dockerfile.builder` COPY line gains `asr_audiocpp.py` (the drift test in tests/test_dockerfile_copy.py must pass).

Do NOT take: anything about whisper.cpp or `asr_whispercpp` (that module does not exist here), the SSH code in `common.py` and `generate.py`, the `process()` split, `process_batch`/`_prepare_batch`, the threaded batch loop, and `hallucination.strip_word_repeat_loops` (it does not exist here). Leave `process()` as it is.

Rules:

1. Visible defaults: when the audiocpp backend is selected, log one line naming the backend, the model path and where the model came from (env var or default). The MODEL used for the stamp/cache key must reflect the backend and model, so switching backends re-transcribes (read how MODEL feeds the stamp in generate.py and common.py and make sure of it with a test). Do not change the default model or the default backend.
2. Env vars (`AUDIOCPP_*`) follow the repo's rules for registering and documenting settings; find out whether a registry or docs test requires it and do what it requires.
3. Tests: no network and no real binary: fake `audiocpp_cli` via a stub script or monkeypatched subprocess. Cover backend selection (unset, aliases, unknown value), faster-whisper path unchanged, the log line, the stamp changing with backend, command construction, and the GPU-error versus other-error mapping.
4. Docs: README and wiki Reference get a short ASR_BACKEND section (what it is, env vars, that Cohere Transcribe 2 via audio.cpp is experimental and not the tested default; the verdict from the bake-off keeps faster-whisper). CHANGELOG one line.
5. Full suite with `.venv/bin` first on PATH (single -q, paste the summary line exactly), `procoder check`, paste the gate line. Commit with NO trailer, no personal names or local paths. Do not push. Report the HEAD sha.

## Acceptance criteria

- [ ] `ASR_BACKEND=audiocpp` (and its aliases) runs `generate.py` through `asr_audiocpp.AudioCppModel`; with it unset or any other value, behaviour, default model and imports are unchanged; both are tested.
- [ ] The selected backend, model path and its source are logged once; switching backend changes the stamp/cache key (tested); `asr_audiocpp.py` is in the Dockerfile COPY line and the drift test passes.
- [ ] The ASR_BACKEND/AUDIOCPP_* variables are registered and documented as the repo requires, README and wiki Reference have the section and CHANGELOG the line; nothing from the "Do NOT take" list is in the diff; the full suite and `procoder check` pass.

## Evidence

## Result

1. What changed

- `asr_audiocpp.py` (new): audio.cpp (`audiocpp_cli`) backend. `AudioCppModel` implements `.transcribe()` / `.transcribe_batch()`; subprocess calls are list-form with no shell and a per-call timeout, GPU failures map to `RuntimeError` and other CLI failures to `ValueError`, and every temp directory is a `TemporaryDirectory` (removed on success, failure and timeout).
- `tests/test_asr_audiocpp.py` (new): the contributor's backend tests plus tests for backend selection (unset/unknown, `audiocpp`/`audio.cpp`/`cohere` aliases, faster-whisper arguments unchanged), command construction, list-form/no-shell and timeout, GPU vs non-GPU error mapping, missing output and timeout handling, temp-dir cleanup, the visible-default log line, and the decoder identity/cache key changing with the backend (`read_words` rejects the other decoder's words).
- `generate.py`: minimal switch. `ASR_BACKEND` unset or any other value keeps the existing `from faster_whisper import WhisperModel` import, default model and behaviour. `ASR_BACKEND=audiocpp` (aliases `audio.cpp`, `cohere`) lazily imports `asr_audiocpp` inside `_load_model()` and builds `AudioCppModel`; `_model_version()` returns `asr_audiocpp.__version__` when selected. The audio.cpp model path is `AUDIOCPP_MODEL` or the default `MODEL_DIR/cohere-transcribe-2.gguf`; `MODEL` becomes `audiocpp:<path>` so the decoder identity (the `words.json` cache key and lastrun model) differs by backend; `main()` logs one line naming the backend, model path and its source (`env AUDIOCPP_MODEL` or `default`). `process()` is untouched.
- `Dockerfile.builder`: COPY line gains `asr_audiocpp.py`; the drift test passes unchanged.
- `settings_registry.py`: registered `ASR_BACKEND` and the eight `AUDIOCPP_*` settings (read-only transcription entries).
- `README.md`, `docs/wiki/Reference.md`, `CHANGELOG.md`: short ASR_BACKEND sections/rows and one Unreleased Added line (experimental, not the tested default; the bake-off keeps faster-whisper).

2. Evidence

- `tests/test_asr_audiocpp.py tests/test_dockerfile_copy.py tests/test_settings_registry_scan.py tests/test_settings_registry.py tests/test_generate_asr_device.py`: `68 passed in 1.42s`.
- `ruff check` → `All checks passed!`; `ruff format --check` → `4 files already formatted`.
- Full suite (`.venv/bin` first on PATH, `python -m pytest`): `5769 passed in 313.39s (0:05:13)`.
- `procoder check` (`.venv/bin` first on PATH, changed files listed above): `procoder gate: 9 clean, 0 unformatted, 0 unchecked, 1 out of scope, 40 hygiene finding(s) (0 blocking)`.
- Excluded contributor parts verified absent from the diff; `process()` is unchanged.
- `git diff --stat origin/main...HEAD` lists only the Owns files.

3. Escalations

- Note for review: `MODEL` feeds `decoder_identity()`/`words.json` `model` (the transcript cache key) and the lastrun `model` field, and now changes with the backend/model. `common.write_stamp` itself has no model field and `common.py` is outside Owns, so a backend switch invalidates cached words (text-tier replay re-transcribes) rather than invalidating an already-valid `.dubtitles.done` stamp. Confirm whether a stamp-level field is wanted as a follow-up.
