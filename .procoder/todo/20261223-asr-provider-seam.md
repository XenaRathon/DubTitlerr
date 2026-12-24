# feat(asr): one plug-in point for hosted speech services, refusing any without word timestamps

Status: closed 2026-12-24
Created: 2026-12-23
Type: code
Review: full
Route: none
Story: #204 (epic #202, sprint 016)
Assigned: coder (code-coder)
Reason: first story of sprint 016; #205 (spending limit), #206 (failure setting) and #207 (Gemini) build on it.
Owns: a new module for the provider interface, generate.py, asr_result.py, settings_registry.py, web/ (only if the settings page needs it), tests/, changelog.d/, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-seam, branch `feat/asr-provider-seam`

## Description

Read `~/work/code/.team/roles/coder.md`, `AGENTS.md` and `/home/xena/.agents/skills/test-driven-development/SKILL.md` first.

Hosted speech services must plug into the pipeline through one interface, so each provider (Gemini next, then Fish, Google, any OpenAI-compatible endpoint) is added without touching pipeline code. Today `ASR_BACKEND` picks faster-whisper or `asr_audiocpp.AudioCppModel` in `generate.py`; `tools/asr_bakeoff.py` already has request and parsing code for Gemini, Fish and Google that later stories will reuse.

Decisions already made by the user:

- A service that returns no word timestamps is refused with a message saying why, before anything is billed, checked with a short test clip when it is set up. (A local alignment model for such services is a later story; do not build it.)
- No real provider is added in this story. Use a fake provider in tests.
- Story #205 will add a monthly spending limit and cost estimate: give the interface a place for per-request cost and a pre-request check, without implementing the limit.
- Story #206 will add failure handling: a provider failure must surface as one typed error the pipeline can act on; no silent fallback to another model.
- If you have no license-clean speech clip for the test, make the check take a clip path and say what you need in Result.

Test first: write the failing tests, commit them alone, run them and record the failing output in Result; then implement and commit. Gate: the module's tests and their callers', the full Python suite once, `git diff --name-only origin/main | PATH=<venv>:$PATH procoder check --paths-from -` (venv /home/xena/work/code/DubTitlerr/.venv). No AI trailers, no personal names or local paths, don't push. Then `touch /home/xena/work/code/.team/notes/asr-provider-seam.done`.

User decision (2026-12-23, away: "keep going with the sprints"; earlier 11-20: extra review rounds are fine): fix rounds after rejections are pre-approved.

## Acceptance criteria

- [x] A provider is added by implementing one interface; a test registers a fake provider and runs it through the generate stage with no change to pipeline code.
- [x] Selecting a provider whose test clip returns no word timestamps fails with a clear message and no episode audio is sent.
- [x] API keys are read by environment variable name and never logged or written to subtitle, stamp or cache files.
- [x] Provider failures raise one typed error and never fall back to another model.
- [x] Local turbo and audio.cpp behaviour is unchanged.

## Evidence

<!-- close-gate:begin sha256=5430267f447ad43c96646757cb3d7d0c3188345ff34b08ac631e732fe3f57cc1 -->

Head: babdb4d886ec1853a459f48dd147126d2870a06b
Criteria sha256: 878d23604df4b27f54c9b391320a058239b3e8082b8a159847e57443996c17ad

- reviewer: code-reviewer; review_sha 5daf83600791629de99db9bd997b6d35249617db; verdict PASS; file /home/xena/work/code/.team/reviews/20261223-asr-provider-seam/reviewer-5daf836.json; findings: 0 blocker, 0 should-fix, 1 nit, 1 info
- critic: critic; review_sha 704be3bf08110bdd14b8ad999459ff4ff277f6cb; verdict PASS; file /home/xena/work/code/.team/reviews/20261223-asr-provider-seam/critic-704be3b.json; findings: 0 blocker, 0 should-fix, 3 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51474545524/job/159071822025 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51474545524/job/159071822253 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51474545524/job/159071822338 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/159072087589                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51474549175/job/159071829067 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51474549175/job/159071829322 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51474549175/job/159071828579 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51474549175/job/159071828942 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51474549175/job/159071829124 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51474549175/job/159071828952 |

<!-- close-gate:end -->

## Result

Done. Hosted speech providers plug into the generate stage through one interface; a fake provider is registered and runs through `generate._load_model` / `generate.process` with no change to pipeline code. No real provider, no network and no live billing calls were added. Tests were committed first (red commit `f1cbfd5`), then the implementation (commit `2b4480c`). The branch was rebased onto current `origin/main` (`a2620f8`) and is not pushed.

### What changed

- `asr_provider.py` (new): `ASRProvider` ABC with abstract `transcribe(request)`, shared `run(request)` error boundary, `pre_request(request)` spending-limit hook (no limit implemented), `estimate_cost(request)` cost hook, `api_key_env_name()` / `api_key()` reading the key from an environment-variable name, `check_word_timestamps(clip_path)`, and `_redact` for key-safe messages. Adds `ASRRequest`, `ASRProviderError` (`ProviderError` alias), `ProviderModel` (WhisperModel-shaped adapter returning `ASRResult` directly), and the provider registry (`register_provider`, `unregister_provider`, `is_registered`, `create_provider` / `get_provider`, `normalize_provider_name`).
- `asr_result.py`: added optional `ASRResult.cost_usd: float | None = None` for per-request cost and `has_word_timestamps(result)`.
- `generate.py`: `ASR_BACKEND` now selects a registered hosted provider after checking word timestamps; `_backend_name`, `decoder_identity`, `write_words`, `_model_version` and `build_lastrun` record a provider-safe identity (`provider:<name>`, no key); `_transcribe_wav` accepts `ASRResult` directly from `ProviderModel`; setup `ASRProviderError` logs `FATAL` and exits 2 before episode extraction; provider failures propagate as `ASRProviderError` and never rebuild another model.
- `settings_registry.py`: widened `ASR_BACKEND` validation/help for registered provider names; added `ASR_PROVIDER_TEST_CLIP` and `ASR_API_KEY_ENV` (both transcription, gen, next_show, advanced).
- `tests/test_asr_provider.py` (new): fake provider, setup/timestamp refusal, missing clip, typed failure/no fallback, key handling and redaction, hook ordering, cost field, settings registration.
- `changelog.d/asr-provider-seam.md`: Added and Contract changes entries for the new env vars and provider selection.
- `Dockerfile.builder`: added `asr_provider.py` to the runtime COPY line so the image test stays true.

### Test-first evidence

RED commit `f1cbfd5` (`20261223-asr-provider-seam: failing tests for hosted provider seam`) alone on top of dispatch; before implementation, `PATH=../DubTitlerr/.venv/bin:$PATH pytest -q tests/test_asr_provider.py` failed collection with `ModuleNotFoundError: No module named 'asr_provider'` (exit 2). Final targeted run: `PATH=../DubTitlerr/.venv/bin:$PATH python -m pytest tests/test_asr_provider.py` -> `10 passed in 0.33s`.

### Acceptance evidence

- **One interface, fake provider through generate:** `test_a_registered_fake_provider_runs_through_generate_without_pipeline_changes`, `test_a_fake_provider_result_flows_through_generate_process`, `test_the_pre_request_hook_runs_before_every_provider_transcribe_call` pass; the fake is registered with `register_provider("fake", provider)`, selected with `ASR_BACKEND=fake`, loaded via `generate._load_model()` / `ProviderModel`, and `generate.process()` commits its result; `WhisperModel` is patched to raise if constructed.
- **No word timestamps refused before episode audio:** `test_selecting_a_provider_whose_test_clip_has_no_word_timestamps_fails_before_episode_audio` asserts the clip is the only request, `extract_wav` is never called, `SystemExit(2)` and the message says `word timestamps` / `before any episode audio`; `test_a_missing_test_clip_setting_is_refused_before_contacting_the_provider` asserts `ASR_PROVIDER_TEST_CLIP` is required before any provider request.
- **API keys by env name, never logged or persisted:** `test_api_key_is_read_by_environment_variable_name` sets `ASR_API_KEY_ENV=FAKE_ASR_KEY` and checks the provider reads the key value from `FAKE_ASR_KEY`; `test_provider_api_key_is_never_logged_or_written_to_cache_stamp_or_crash_files` leaks the key in an underlying exception text and asserts it is absent from stdout/stderr, every file under the run directory (crash/lastrun), `decoder_identity()`, and the words cache. `ASRProvider.run` redacts `ASRProviderError` messages and discards underlying exception text, replacing it with the exception type only.
- **One typed error, no fallback:** `test_provider_failure_raises_one_typed_error_and_never_falls_back_to_another_model` runs `generate.process()` with a provider whose clip check passes and episode request fails; `ASRProviderError` is raised and `WhisperModel` is never instantiated. `main()` catches setup `ASRProviderError` as `FATAL` exit 2 and episode failures as `ERROR ASRProviderError` without reloading another backend.
- **Local turbo and audio.cpp unchanged:** existing `tests/test_asr_result.py`, `tests/test_asr_audiocpp.py`, `tests/test_generate.py` and `tests/test_generate_batch.py` pass unchanged; targeted command `PATH=../DubTitlerr/.venv/bin:$PATH python -m pytest tests/test_asr_provider.py tests/test_asr_result.py tests/test_asr_audiocpp.py tests/test_generate.py tests/test_generate_batch.py` -> `218 passed in 2.34s`. Full suite: `PATH=../DubTitlerr/.venv/bin:$PATH python -m pytest` -> `6502 passed, 1 skipped in 326.66s`, exit 0.
- **Gate:** `git diff --name-only origin/main | PATH=../DubTitlerr/.venv/bin:$PATH procoder check --paths-from -` -> exit 0, 0 blocking findings (only non-blocking hygiene/info findings listed).

### Escalations / notes

- **Outside listed Owns:** `Dockerfile.builder` was edited (one token in the existing `COPY` line: `asr_provider.py`) because `tests/test_dockerfile_copy.py` failed with `not COPY'd into the image but imported at runtime: {'asr_provider.py': ['generate.py']}`; without it the runtime image would ImportError on startup. Revert/relocate if the merge owner prefers a different packaging fix.
- **Test clip:** no license-clean speech clip was available, so the check takes a clip path (`ASR_PROVIDER_TEST_CLIP`); tests use a temporary dummy file because the fake provider only needs the path. Deployment needs a short license-clean English speech clip (the provider sends it for the word-timestamp check) and must set `ASR_PROVIDER_TEST_CLIP` to its path.
- **Key configuration:** a provider may set a fixed `api_key_env` class attribute (the environment variable name) or rely on the generic `ASR_API_KEY_ENV` setting; the value is never logged or written.

### Critic fix (round 3)

Fixed both should-fix findings and the requested nits; `settings_registry.py` was not changed (the provider-name validation pattern stays as the critic asked).

- **K1 (typed provider error redaction):** added `test_a_providers_own_typed_error_message_is_redacted`, which raises `ASRProviderError` from a provider with the API key in the message and asserts the key is absent and `[redacted]` is present. The code already redacted this branch; the new test is the regression guard the critic asked for (it passes on the prior commit and fails if `self._redact(str(exc))` is removed).
- **K2 (legitimately empty transcript):** `ProviderModel.transcribe` now refuses only a result that carries transcript text without timed words (`_result_has_text`); an empty result is returned normally and flows through `generate.process` -> `_commit_transcription`, which writes `words.json` and the empty sidecar/conf once. `test_provider_model_accepts_an_empty_transcript_but_refuses_text_without_word_timestamps` covers both halves (fails if the check is removed); `test_an_empty_transcript_is_accepted_and_not_resent_or_rebilled_on_the_next_sweep` runs `generate.process` with an empty episode result, asserts `words.json`/empty conf, then asserts the next sweep returns `already-srt` with no further provider request.
- **N1 (test-clip billing cache):** `generate._load_model` now caches a passing clip check in `<GLOSSARY_DIR>/.asr_provider_check.json`, keyed by provider name, SHA-256 of the clip bytes, and the decoder identity with the per-show `initial_prompt` excluded. `test_a_provider_test_clip_pass_is_cached_per_provider_clip_and_identity` asserts a second load does not resend the clip, and that a changed clip or changed decoder identity does.
- **N2 (signature introspection):** removed `_accepts_duration_seconds`/`inspect`; `_transcribe_wav` passes `duration_seconds` only when `isinstance(WMODEL, asr_provider.ProviderModel)`. `test_transcribe_wav_passes_duration_seconds_only_to_a_provider_model` proves a non-provider model accepting `**kwargs` never receives the keyword while a `ProviderModel` does.
- **N3 (empty-word condition):** added `test_has_word_timestamps_rejects_timed_empty_text_words` and `test_a_clip_with_only_timed_empty_text_words_is_refused`; both guard `word.word.strip()` (they pass on the prior code and fail if the strip condition is dropped).
- **Changelog:** updated `changelog.d/asr-provider-seam.md` with the clip-check cache and empty-transcript behaviour.

TDD/failing run: tests committed alone first as `9c000d9 20261223-asr-provider-seam: failing tests for critic findings`. Before implementation `PATH="$HOME/work/code/DubTitlerr/.venv/bin:$PATH" python -m pytest -q tests/test_asr_provider.py tests/test_asr_result.py` -> `4 failed, 39 passed`: the cache test, the empty-transcript direct test, the empty-transcript process/sweep test, and the duration-keyword test failed; the K1/N3 tests passed on the prior commit as regression guards for already-correct code. Implementation commit: `9fc1c9a 20261223-asr-provider-seam: fix critic findings and cache clip check`.

Verification after fix: `PATH="$HOME/work/code/DubTitlerr/.venv/bin:$PATH" python -m pytest -q tests/test_asr_provider.py tests/test_asr_result.py` -> all 43 passed. Callers `python -m pytest -q tests/test_asr_provider.py tests/test_asr_result.py tests/test_asr_audiocpp.py tests/test_generate.py tests/test_generate_batch.py tests/test_glossary_asr_bakeoff.py tests/test_dockerfile_copy.py` -> all 294 passed. Full suite `python -m pytest -q` -> all passed (0 failures; one skip as before). Gate `git diff --name-only origin/main | PATH="$HOME/work/code/DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -` -> `procoder gate: 10 clean, 0 unformatted, 19 unchecked, 1 out of scope, 94 hygiene finding(s) (0 blocking)` (the 19 UNCHECKED are backlog files present on `origin/main` but absent from this branch's older base; the 1 out-of-scope is the previously accepted `Dockerfile.builder` one-token COPY edit). Gate over only the changed files (including this task file) -> `6 clean, 0 unformatted, 0 unchecked, 0 out of scope, 58 hygiene finding(s) (0 blocking)`.

### Critic fix (round 4)

Fixed both should-fix findings from critic `9d7a238`; `settings_registry.py` was not changed.

- **R1 (cached pass must not re-bill a provider that stops returning timed words):** added `ASRWordTimestampsError(ASRProviderError)` in `asr_provider.py`, raised by `ProviderModel.transcribe` for an untimed non-empty episode result (and by `check_word_timestamps`). `generate._transcribe_wav` catches it and invalidates the cached clip pass (`_invalidate_provider_check_cache` drops the provider/clip/identity key from the cache file). `generate.main` now treats it as a setup failure: it drops the cache entry, removes the episode's `.fail` marker, logs `FATAL: ...` and exits 2 instead of `_record_episode_failure` and retrying every sweep.
- **R2 (cache must not be listed as a glossary):** the check cache moved out of `GLOSSARY_DIR` to `<CONFIG_DIR>/.asr_provider_check.json` (`CONFIG_DIR` is the registered config-folder setting; default `/config`). `review_glossary.list_shows` therefore never sees it; no change to `review_glossary.py` was needed.
- **N1 (failed check not cached):** added `test_a_failed_test_clip_check_is_not_cached`, which fails the clip check, asserts the cache is empty, then flips the provider to passing and asserts the next load re-checks the clip. (The code already did not cache failures; this is the regression guard.)
- **Tests:** `test_an_untimed_episode_after_a_cached_clip_pass_invalidates_the_pass_and_stops` primes a cached pass, flips the provider to untimed, runs `generate.main()` twice and asserts: first sweep bills one episode, exits 2, clears `.fail`, and drops the cache entry; second sweep re-checks the clip, exits 2 before any more episode audio, and never bills another episode. `test_the_provider_check_cache_is_not_listed_as_a_glossary` asserts `review_glossary.list_shows(gloss_dir) == []`, no `*.json` in the glossary directory, and the cache exists under `CONFIG_DIR`. The autouse fixture now isolates both `CONFIG_DIR` and `GLOSS_DIR`.
- **Failing run before the fix:** test-only commit `6405e20 20261223-asr-provider-seam: failing tests for cache invalidation and location`; `PATH="$HOME/work/code/DubTitlerr/.venv/bin:$PATH" python -m pytest -q tests/test_asr_provider.py` -> `2 failed, 44 passed` (R1 did not exit / did not invalidate; R2 saw `list_shows == ['.asr_provider_check']`). The N1 failed-check test passed on the prior commit as intended.
- **Fix commit:** `3622678 20261223-asr-provider-seam: invalidate clip cache on untimed result and move it out of glossaries`; changelog updated.
- **After fix:** `tests/test_asr_provider.py` + `tests/test_asr_result.py` -> all 46 passed. Callers `test_asr_audiocpp.py`, `test_generate.py`, `test_generate_batch.py`, `test_glossary_asr_bakeoff.py`, `test_dockerfile_copy.py`, `test_review_glossary.py` -> all passed. Full suite `python -m pytest -q` -> all passed (0 failures, 1 skip as before).
- **Gate:** `git diff --name-only origin/main | PATH="$HOME/work/code/DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -` -> `10 clean, 0 unformatted, 19 unchecked, 1 out of scope, 99 hygiene finding(s) (0 blocking)` (the 19 UNCHECKED are backlog files present on `origin/main` but absent from this branch's older base; the 1 out-of-scope is the previously accepted `Dockerfile.builder` one-token COPY edit). Changed-files-only gate -> `4 clean, 0 unformatted, 0 unchecked, 0 out of scope, 44 hygiene finding(s) (0 blocking)`.

## Review

f5bff67 reviewer @ code-reviewer: REJECT, verdict file reviews/20261223-asr-provider-seam/reviewer-f5bff67.json
criteria 4/5 met; not met: 4 (F1 (generate.py:150, settings_registry.py:392): settings_registry.validate('ASR_BACKEND', 'gemini') (or a typo like 'gemni') now succeeds, whereas _provider_name() returns None for any unregistered name, so _load_model() silently falls back to local WhisperModel('large-v3-turbo') instead of raising ASRProviderError. Reproduced directly: _provider_name()==None, _backend_name()=='faster-whisper', _model_identity_value()=='large-v3-turbo', WhisperModel called once.)

1. [F1] `generate.py:150` — should-fix: Silent fallback to local faster-whisper for unregistered or typo'd ASR_BACKEND values. settings_registry.py:392 widened ASR_BACKEND's pattern to `(?:[a-z0-9][a-z0-9._-]{0,63})?` (previously only empty/audiocpp/audio.cpp/cohere), so operators can now save 'gemini' (before #207 registers it) or a typo like 'gemni'. Because generate._provider_name() returns None whenever `asr_provider.is_registered(backend)` is False, _backend_name() reports 'faster-whisper', _model_identity_value() reports 'large-v3-turbo', and _load_model() silently builds local WhisperModel instead of failing with ASRProviderError (verified directly: validate('ASR_BACKEND', 'gemini') == 'gemini', _load_model() calls WhisperModel once). Note tests/test_asr_audiocpp.py:320 explicitly expects unknown backends ('whisper.cpp', 'something-else') to build faster-whisper — so either tighten settings_registry.py to accept only built-in local names plus registered provider names (if preserving that test contract is desired), or fail fast in generate._load_model() on unknown non-empty ASR_BACKEND and update that test (preferred for criterion 4 / #206).
2. [F2] `generate.py:1342` — nit: _transcribe_wav() does not pass duration_seconds to WMODEL.transcribe(), and check_word_timestamps() passes ASRRequest(audio_path=path) without duration_seconds. For #205 (spending limit), either forward duration_seconds from process()/_transcribe_wav() or note that #205 must measure WAV duration inside pre_request()/estimate_cost().
3. [F3] `asr_provider.py:35` — nit: _RESERVED_NAMES only lists ('audiocpp', 'audio.cpp', 'cohere'), not 'faster-whisper' or 'whisper'. Add them so a plugin cannot shadow the built-in default backend name.
4. [F4] `generate.py:1913` — info: Seam readiness for #205/#206/#207: ASRResult.cost_usd and ASRProvider.pre_request()/estimate_cost() provide clean hooks for #205; ASRProviderError (ProviderError alias) propagates out of ProviderModel.transcribe() and is caught in main() as a non-RuntimeError (clears .fail and logs retry record) — #206 will add an explicit `except asr_provider.ASRProviderError:` branch to apply the configured failure policy. Dockerfile.builder one-token COPY addition accepted per brief.
5. [F5] `` — info: Checks: git-ro HEAD equals f5bff670eac7165ae92041258eb71aa8544a4858; criteria_sha256 matches 878d2360...; git-ro status clean; test-first commit f1cbfd5 verified test-only and failing collection (EXIT: 2, ModuleNotFoundError: No module named 'asr_provider'); targeted tests passed (262 passed across test_asr_provider.py, test_asr_result.py, test_asr_audiocpp.py, test_generate.py, test_generate_batch.py, test_dockerfile_copy.py, test_settings_registry.py). Full suite (6502 passed, 1 skipped) and procoder check (0 blocking) from Result were not re-run in this sandbox.

### Review fix (round 2)

- F1 fixed in `generate.py`: `_provider_name()` now raises `ASRProviderError` for any non-empty `ASR_BACKEND` that is neither a built-in local backend (`faster-whisper`, `whisper`, `audiocpp`, `audio.cpp`, `cohere`) nor a registered hosted provider. The message names the backend, says it is unregistered/mistyped, lists the built-ins, and says it refuses to fall back to faster-whisper. `main()` catches this at startup and exits `2` with `FATAL: ...`. `_backend_name()`, `_model_identity_value()`, `_model_version()` and `decoder_identity()` also fail through the same path instead of reporting faster-whisper.
- F2 fixed: `generate._transcribe_wav(wav, duration_seconds=...)` forwards the measured duration to `WMODEL.transcribe` when the model accepts `duration_seconds` (the `ProviderModel` adapter does; local faster-whisper is not given an unknown kwarg), and `process()` / batch-item fallback pass `audio_duration`. `asr_provider.ASRProvider.check_word_timestamps()` measures a readable WAV test clip with stdlib `wave` and passes `duration_seconds` on the clip's `ASRRequest` (optional explicit override supported).
- F3 fixed in `asr_provider.py`: `_RESERVED_NAMES` now includes `faster-whisper` and `whisper`, so neither can be registered as a hosted provider; both are accepted explicit local `ASR_BACKEND` aliases.
- `settings_registry.validate("ASR_BACKEND", ...)` still accepts provider-shaped names (so future providers can be configured before registration); the runtime fail-fast is in `generate._load_model` / `_provider_name`, the reviewer's preferred option.
- Failing tests committed first: `7846e4a 20261223-asr-provider-seam: failing tests for review findings` — targeted run was `12 failed` across `tests/test_asr_provider.py` and `tests/test_asr_audiocpp.py`: unknown/mistyped backends fell back instead of raising, main did not exit FATAL, reserved names registered successfully, clip/process requests had `duration_seconds is None`, and `_model_identity("something-else")` returned the faster-whisper identity.
- Fix commit: `aa673ea 20261223-asr-provider-seam: reject unknown backends and pass durations`.
- After fix: `PATH="$HOME/work/code/DubTitlerr/.venv/bin:$PATH" python -m pytest -q tests/test_asr_provider.py tests/test_asr_audiocpp.py tests/test_glossary_asr_bakeoff.py` → exit 0; full suite `PATH="$HOME/work/code/DubTitlerr/.venv/bin:$PATH" python -m pytest -q` → exit 0.

83689f3 reviewer @ code-reviewer: PASS, verdict file reviews/20261223-asr-provider-seam/reviewer-83689f3.json
criteria 5/5 met

1. [F1] `` — info: Checks: git-ro HEAD equals 83689f36d107cbc24482ca1fea6afed39a7fec6c; criteria_sha256 matches 878d2360...; git-ro status clean; origin/main...83689f3 stays inside Owns (plus accepted 1-token Dockerfile.builder edit); test-first commit 7846e4a verified failing before aa673ea (EXIT: 1); round-1 F1, F2, and F3 verified fixed; targeted tests passed (272 passed across test_asr_provider.py, test_asr_result.py, test_asr_audiocpp.py, test_generate.py, test_generate_batch.py, test_dockerfile_copy.py, test_settings_registry.py). Full suite from Result was not re-run in this sandbox.

45f4e59 reviewer @ code-reviewer: PASS, verdict file reviews/20261223-asr-provider-seam/reviewer-45f4e59.json
criteria 5/5 met

1. [F1] `generate.py:328` — nit: _provider_check_key() uses decoder_identity() minus initial_prompt, where model is currently 'provider:<name>' (no provider-internal model ID yet). When #207 adds real hosted providers whose model can change under the same ASR_BACKEND name (e.g. flash to pro), changing that model will hit the old cache entry unless the provider's model ID is included in decoder_identity() or the cache key.
2. [F2] `tests/test_asr_provider.py:443` — nit: test_a_provider_test_clip_pass_is_cached_per_provider_clip_and_identity asserts cache hit, changed clip bytes, and changed WHISPER_BEAM_SIZE, but does not directly assert that a failed check is not cached, that a second provider name rechecks, or that the cache file omits the API key (all three hold in the code and were verified directly by probe).
3. [F3] `` — info: Checks: git-ro HEAD equals 45f4e595bbdfc0f7df3dad17c05b812c4f464468; criteria_sha256 matches 878d2360...; git-ro status clean; diff origin/main...45f4e59 stays inside Owns (plus previously accepted 1-token Dockerfile.builder COPY edit); test-first commit 9c000d9 verified test-only (tests/test_asr_provider.py, tests/test_asr_result.py). Targeted tests passed with project venv (294 passed across test_asr_provider.py, test_asr_result.py, test_asr_audiocpp.py, test_generate.py, test_generate_batch.py, test_glossary_asr_bakeoff.py, test_dockerfile_copy.py). Direct probes verified: K1 and N3 tests fail when _redact / word.strip() are removed; failed check is not cached (failed_calls: 2, cache_exists: False); pass is cached without key (p1_calls: 1, key_in_cache: False); different provider rechecks (p2_calls: 1); corrupt cache JSON safely rechecks (after_corrupt_p1_calls: 2). Full suite and procoder check from Result were not re-run in this sandbox.

5daf836 reviewer @ code-reviewer: PASS, verdict file reviews/20261223-asr-provider-seam/reviewer-5daf836.json
criteria 5/5 met

1. [F1] `generate.py:2027` — nit: Both _transcribe_wav() (line 1463) and main() (line 2027) call _invalidate_provider_check_cache() when ASRWordTimestampsError propagates. Harmless because the second call finds the key already removed and skips writing, just redundant.
2. [F2] `` — info: Checks: git-ro HEAD equals 5daf83600791629de99db9bd997b6d35249617db; criteria_sha256 matches 878d2360...; git-ro status clean; diff origin/main...HEAD stays inside Owns (plus previously accepted 1-token Dockerfile.builder COPY edit); test-first commit 6405e20 verified test-only (tests/test_asr_provider.py, +85/-1). Cache location verified: CONFIG_DIR defaults to /config (settings_registry.py:144, generate.py:315), mounted read-write in compose.yaml (${CONFIG_ROOT:-./dubtitlerr-config}:/config), and neither review_glossary.list_shows() (scans GLOSSARY_DIR) nor review_requests.list_shows() (scans _anime_root()) lists /config. Batch mode requires hasattr(WMODEL, 'transcribe_batch'), which ProviderModel lacks, so episodes never bypass the main() ASRWordTimestampsError handler. Targeted tests passed (420 passed in 4.27s across 8 modules including test_review_glossary.py). Mutation probes verified R1 and R2 tests fail when their fixes are reverted. Full suite and procoder check from Result were not re-run in this sandbox.

704be3b critic @ critic: PASS, verdict file reviews/20261223-asr-provider-seam/critic-704be3b.json
criteria 5/5 met
prior findings: R1 fixed, R2 fixed, F1 confirmed, F2 confirmed

1. [N1] `generate.py:2027` — nit: A provider that returns timed words for the short test clip but untimed text for full episodes still bills one clip and one episode per show per sweep. Each show's run re-checks the clip (it passes and is cached again), bills its first episode, is refused and exits 2. gen_loop then moves on to the next show and does the same. That is bounded (one episode per show every RESCAN_INTERVAL) and every run logs FATAL, so it is not the unbounded loop from R1. To end it, write a provider-refused marker and stop the pass, as gen_loop already does for exit 78 (_gpu_config_stop), until the settings change.
2. [N2] `settings_registry.py:392` — nit: Carried from b33a9b1 N4: the settings page still saves a mistyped ASR_BACKEND, which then stops every show with exit 2.
3. [N3] `` — nit: Carried: the branch commits are not Conventional Commits; a conventional squash-merge title fixes this.
