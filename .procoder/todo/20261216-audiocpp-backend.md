# feat: audio.cpp (Cohere Transcribe 2) ASR backend behind ASR_BACKEND

Status: closed 2026-12-16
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

- [x] `ASR_BACKEND=audiocpp` (and its aliases) runs `generate.py` through `asr_audiocpp.AudioCppModel`; with it unset or any other value, behaviour, default model and imports are unchanged; both are tested.
- [x] The selected backend, model path and its source are logged once; switching backend changes the stamp/cache key (tested); `asr_audiocpp.py` is in the Dockerfile COPY line and the drift test passes.
- [x] The ASR_BACKEND/AUDIOCPP_* variables are registered and documented as the repo requires, README and wiki Reference have the section and CHANGELOG the line; nothing from the "Do NOT take" list is in the diff; the full suite and `procoder check` pass.

## Evidence

<!-- close-gate:begin sha256=cd50e2d31f8598e9fad87d58e81c6b2b792b4ed87c5f8754c948613690d6dafb -->

Head: b5d7699db5e7b58b20fdb94e13b1519783338325
Criteria sha256: b1d6e57bd8dda6bfb2dda7f395c50099068cc82dbe0a57bc2e0c2bb9a5242448

- reviewer: code-reviewer3; review_sha 70e1ccc86fc0bcf2033027b8fbcf63867aeb93a6; verdict PASS; file /home/xena/work/code/.team/reviews/20261216-audiocpp-backend/reviewer-70e1ccc.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49859566994/job/153640411690 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49859566994/job/153640411802 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49859566994/job/153640410958 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/153640763063                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49859569647/job/153640406243 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49859569647/job/153640405304 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49859569647/job/153640405801 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49859569647/job/153640406153 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49859569647/job/153640406312 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49859569647/job/153640406932 |

<!-- close-gate:end -->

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

### Round 2

1. What changed

- `README.md`, `docs/wiki/Reference.md` (K1): the ASR_BACKEND text now states that switching the backend or model applies to episodes that still need transcribing and to cached-words checks, not to episodes with a valid `.dubtitles.done` stamp (the stamp has no model/backend field, as with `WHISPER_MODEL`). It documents the existing way to force a re-transcribe: delete the episode's `.dubtitles.done` stamp and sidecars (as in How-To-Guides "Redo an episode from scratch"); the next sweep re-transcribes it.
- `tests/test_asr_audiocpp.py` (K1): `test_a_valid_done_stamp_is_kept_when_the_backend_changes` pins `process()` returning `already-muxed` and the nested `needs_work()` returning false with a valid stamp while the backend/model differs, with a comment pointing at the docs. No stamp-format or `common.py` change.
- `asr_audiocpp.py` (K2): `_env_int()` parses each of `AUDIOCPP_CLI_TIMEOUT` (1..86400), `AUDIOCPP_SAMPLE_RATE` (1..384000) and `AUDIOCPP_CHUNK_BATCH` (1..64) once in `AudioCppModel.__init__`, validating the registry's min/max and raising `ValueError` naming the variable; `transcribe()` reuses `self.chunk_batch`. Tests cover non-int, zero, negative, fractional and over-max values plus the accepted bounds.
- `asr_audiocpp.py` (N1): the quiet-window search now uses `n_wins = len(region) // win` and, in the pure-Python fallback, `range(0, region_len - win + 1, win)`, so the final full 100 ms analysis window is included. `test_plan_quiet_energy_chunks_includes_the_last_analysis_window` puts the quiet point in the last 100 ms and runs both the numpy and fallback paths.

2. Evidence

- Targeted: `tests/test_asr_audiocpp.py tests/test_dockerfile_copy.py tests/test_settings_registry_scan.py tests/test_settings_registry.py tests/test_generate_asr_device.py` → `87 passed in 1.48s`.
- `ruff check` → `All checks passed!`; `ruff format --check` → `2 files already formatted`.
- Full suite (`.venv/bin` first on PATH, `python -m pytest`): `5788 passed in 309.12s (0:05:09)`.
- `procoder check` (`.venv/bin` first on PATH, changed files listed above): `procoder gate: 5 clean, 0 unformatted, 0 unchecked, 0 out of scope, 32 hygiene finding(s) (0 blocking)`.
- `git diff --stat origin/main...HEAD` lists only the Owns files.

## Review

d53c5b08ffba1a1b6d52fef94efd08970056e01e reviewer @ code-reviewer3: REJECT

- **K1 [blocker] `generate.py:1259` / `generate.py:1022` / `common.py:613`:** the backend/model does not invalidate an already-valid `.dubtitles.done` stamp. `needs_work()` returns false and `process()` returns `already-muxed` from `stamp_valid()` before `decoder_identity()` or `read_words()` is consulted; `common.write_stamp` records no model/backend field. A probe with a real stamp and `MODEL=audiocpp:/models/cohere-transcribe-2.gguf` gave `stamp_valid: True` and `process: already-muxed`, so switching from faster-whisper to audiocpp on a stamped library never re-transcribes it. The coder's escalation describes this; `test_backend_switches_the_decoder_identity_and_model_key` only checks `decoder_identity`, and `test_switching_backend_rejects_cached_words...` only calls `read_words`; neither covers `needs_work()`/`process()`/the stamp. Add a backend/model field to the stamp or deliberately invalidate it (the task's Owns list needs to include the common.py/task change, or a follow-up task must be accepted).
- **K2 [should-fix] `asr_audiocpp.py:267-268` and `:423`:** `AUDIOCPP_CLI_TIMEOUT`, `AUDIOCPP_SAMPLE_RATE` and `AUDIOCPP_CHUNK_BATCH` are parsed with bare `int()` and bypass the registry's min/max checks. `AUDIOCPP_SAMPLE_RATE=0` is accepted and then divides by zero in `parse_audiocpp_words` (`:184`); `AUDIOCPP_CLI_TIMEOUT=not-an-int` raises `ValueError: invalid literal for int()` without naming the variable; `AUDIOCPP_CHUNK_BATCH=0` silently disables chunking. Parse each once with range validation and a clear error naming the variable, and add tests for invalid/zero values.
- **N1 [nit] `asr_audiocpp.py:105` and `:114`:** the quiet-window search drops the final full analysis window. `n_wins = (len(region) - win + win - 1) // win` is `(len - 1) // win` (49 instead of 50 for an 80,000-sample/1,600-window search), and the Python fallback's `upper = length - win` with `range(0, upper, win)` has the same omission. A quiet point in the last 100 ms is ignored; the test only places it at 32 s. Use `len // win` / `range(0, length - win + 1, win)` and add a boundary test.

**Evidence:** targeted tests `tests/test_asr_audiocpp.py tests/test_dockerfile_copy.py tests/test_settings_registry_scan.py tests/test_settings_registry.py tests/test_generate_asr_device.py`: 68 passed. Full suite (`.venv/bin` first on PATH, `python -m pytest -q`): all collected tests passed, 5769 tests per the coder's summary. `ruff check` on the changed code: All checks passed. The diff contains only the nine Owns files and no excluded whisper.cpp/SSH/process-split/batch-loop/strip_word_repeat_loops code.

70e1ccc86fc0bcf2033027b8fbcf63867aeb93a6 reviewer @ code-reviewer3: PASS

- **K1:** the new README/Reference sentence is true: `needs_work()` and `process()` keep a valid `.dubtitles.done` stamp, the stamp has no model/backend field (the same as a `WHISPER_MODEL` change), and deleting the stamp plus the listed sidecars makes the next sweep re-transcribe; the linked "Redo an episode from scratch" section gives those exact steps. `test_a_valid_done_stamp_is_kept_when_the_backend_changes` pins `already-muxed` and false from the nested `needs_work()`.
- **K2:** `_env_int` parses `AUDIOCPP_CLI_TIMEOUT`, `AUDIOCPP_SAMPLE_RATE` and `AUDIOCPP_CHUNK_BATCH` once with the registry ranges (1..86400, 1..384000, 1..64), names the variable in each error, and `transcribe()` uses `self.chunk_batch`. The tests cover non-int, zero, negative, fractional, over-max and accepted bounds.
- **N1:** `n_wins = len(region) // win` and the fallback `range(0, region_len - win + 1, win)` include the last window; the new test covers both the numpy and fallback paths.

The fix diff is limited to the task file, README, asr_audiocpp.py, Reference and the backend tests. Targeted tests: 87 passed. Full suite (`.venv/bin` first on PATH): all collected tests passed, 5788 per the coder's summary; ruff check passes.
