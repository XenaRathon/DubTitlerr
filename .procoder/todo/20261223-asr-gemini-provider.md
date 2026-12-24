# feat(asr): Gemini as an opt-in hosted speech model

Status: open
Created: 2026-12-23
Type: code
Review: full
Route: none
Story: #207 (epic #202, sprint 016)
Assigned: coder (code-coder)
Reason: the user's own default speech model; best names in the bake-off (851/1338).
Owns: a new provider module, asr_provider.py (registration only), generate.py, settings_registry.py, web/ and review_server.py (settings notice only), requirements and Dockerfile.builder, docs/wiki (one setup section), tests/, changelog.d/, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-gemini, branch `feat/asr-gemini`, stacked on `feat/asr-failure-setting` (#205 and #206, reviewed, merge first)
User decision (2026-12-23): fix rounds after rejections are pre-approved.

## Description

Read `~/work/code/.team/roles/coder.md`, `AGENTS.md`, `/home/xena/.agents/skills/test-driven-development/SKILL.md`, the merged seam (`asr_provider.py`, `asr_spend.py`), the bake-off's Gemini runner under `tools/` (chunking, loop and truncation handling that worked) and current Google docs for `gemini-transcribe-1` (cite them). Run no live API call and read no key.

Offer `gemini-transcribe-1` as a hosted speech provider: key by env var name, no word list (with one it returns no word timestamps), punctuation preserved, short chunks as in the second bake-off run, billed cost reported from usage so the spending limit works, a price estimate per 22-minute episode. Looped, truncated or empty-where-speech replies are detected and go to the failure handling; nothing wrong is written silently. The setting states that episode audio is sent to Google and shows the estimated cost. Never the default for anyone who has not chosen it.

Test first with recorded-shape fake responses: failing tests in their own commit, then implement. Gate: module tests and callers', web tests if touched, full suite once, `git diff --name-only feat/asr-failure-setting | PATH=<venv>:$PATH procoder check --paths-from -` (venv /home/xena/work/code/DubTitlerr/.venv). One `## Result` heading, Conventional Commit subjects. No AI trailers, don't push. Then `touch /home/xena/work/code/.team/notes/gemini-provider.done`.

## Acceptance criteria

- [ ] Gemini can be selected in Settings with a key and produces subtitles through the normal pipeline.
- [ ] The setting states that audio is sent to Google and shows an estimated cost per 22-minute episode.
- [ ] Looped or truncated replies are detected and handled by the failure setting, never silently written.
- [ ] It is not the default for anyone who has not chosen it.

## Evidence

## Result

**Outcome.** Added `gemini-transcribe-1` as an opt-in hosted ASR provider registered in `asr_provider.py` as `gemini` (`asr_gemini.py`). Selecting `ASR_BACKEND=gemini` in Settings > Transcription (with the key read by env var name, default `GEMINI_API_KEY` or the name in `ASR_API_KEY_ENV`, and a test clip in `ASR_PROVIDER_TEST_CLIP`) transcribes episodes through the normal pipeline. Requests send no custom word list, preserve punctuation, and carry word timestamps. Audio is cut into 420-600 s silence-cut chunks, encoded FLAC with MP3 96/64 kbps fallback under the 20 MB inline cap, and billed cost is computed from `usageMetadata` tokens and settled in the monthly spending ledger. Looped, truncated, empty-where-speech and untimed-text replies raise typed provider errors and go to the #206 failure setting; no wrong transcript is written. Gemini is registered but never selected unless `ASR_BACKEND=gemini`.

### Evidence per criterion

- **Gemini can be selected in Settings with a key and produces subtitles through the normal pipeline.** Test-first commit `5d28bc2` (26 failing tests, `/tmp/gemini-red.txt`), then implementation `ddcd844`. `tests/test_asr_gemini.py::test_gemini_is_registered_and_can_be_selected_through_the_settings_api` saves `ASR_BACKEND=gemini`, `ASR_API_KEY_ENV=MY_GEMINI_KEY` and `ASR_PROVIDER_TEST_CLIP=/config/clip.wav` through `PUT /api/settings` and reads them back as source `ui`; `ASR_BACKEND`, `ASR_PROVIDER_TEST_CLIP` and `ASR_API_KEY_ENV` are now editable first-wave rows (non-advanced) in `settings_registry.py`. `test_gemini_produces_subtitles_through_the_normal_pipeline` runs `generate.main()` with recorded-shape fake responses: the test clip is checked first, the episode is transcribed, `<stem>.eng.dubtitles.srt` is written with `Hello, world!` punctuation intact, and `words.json` records `backend: gemini`, `model: provider:gemini`. Key-by-name tests prove `GEMINI_API_KEY` is the default and `ASR_API_KEY_ENV` overrides it; the key is read only from the environment, sent only in the `x-goog-api-key` header (never the URL/body), and no key value appears in logs, errors or files (`test_the_key_is_read_from_the_named_env_var_and_never_echoed_in_errors`). No new Python dependency: urllib + stdlib `wave` + existing ffmpeg; `Dockerfile.builder` COPY now includes `asr_gemini.py` (`tests/test_dockerfile_copy.py` passes).

- **The setting states that audio is sent to Google and shows an estimated cost per 22-minute episode.** `settings_registry.REGISTRY["ASR_BACKEND"]["help"]` states "gemini uses Google's hosted Gemini speech model (gemini-transcribe-1): the episode audio is sent to Google and costs about $0.06 per 22-minute episode at paid-tier list price (the monthly hosted ASR limit applies)." `tests/test_asr_gemini.py::test_the_setting_states_google_egress_and_the_22_minute_estimate_and_is_editable` asserts the Google egress wording, "22-minute" and "$0.06"; the existing schema-driven `SettingRow.svelte` renders that help text in Settings (no `web/` source change was needed). The estimate is `PRICE_PER_MINUTE_USD = 25 audio tokens/s * 60 * $1.25/1M + 125 output tokens/min * $7.50/1M = $0.0028125/min`, giving `ESTIMATED_COST_22_MIN_USD = $0.061875` (`test_cost_estimate_covers_a_22_minute_episode_and_is_unknown_without_duration`); `docs/wiki/How-To-Guides.md` has the setup section with Google egress, cost and pricing/docs links. Billed cost uses `usageMetadata.promptTokenCount` and `candidatesTokenCount` (`test_billed_cost_comes_from_usage_and_settles_the_spending_ledger`); missing usage leaves `cost_usd=None` so the ledger keeps the reservation instead of under-counting (`test_missing_usage_keeps_the_estimated_reservation_instead_of_zero`), and the monthly limit refuses a request before transport (`test_the_monthly_limit_refuses_a_gemini_request_before_it_is_sent`).

- **Looped or truncated replies are detected and handled by the failure setting, never silently written.** `tests/test_asr_gemini.py` covers: looped `MAX_TOKENS` reply with a line repeated 6+ times (`repetition loop: Forever repeated 6 times ...`, `test_a_looped_reply_is_detected_and_never_returned`), truncated `MAX_TOKENS` without a loop (`test_a_truncated_reply_is_detected_and_never_returned`), empty reply where audio has speech (`test_an_empty_reply_where_the_audio_has_speech_is_refused_but_silence_is_allowed`), and text without word timestamps (`test_text_without_word_timestamps_is_refused_instead_of_made_empty`; second test-first commit `75376d1`, RED `/tmp/gemini-untimed-red.txt`). A `STOP` reply with repeated lines is kept as speech (`test_a_repeated_line_on_a_stop_reply_is_kept_as_speech`), matching the bake-off's loop rule. Integration tests prove the #206 failure setting: `test_a_bad_gemini_reply_gets_no_subtitle_and_shows_its_reason` (loop/truncated/empty) leaves no `.srt`/`.ass`/words file, clears `.fail` for a later sweep, writes crash.json and a failed `transcribe` stage `backend-unreachable` with the reason; `test_the_fallback_setting_handles_a_bad_gemini_reply_and_never_writes_it` (with `ASR_FALLBACK_TO_LOCAL=1`) transcribes with local faster-whisper and writes only `Local line.`, not the bad reply, recording `fallback.provider == "gemini"` and the reason. No internal retry is done: the typed error is raised directly to the failure setting, preserving the seam's no-retry contract.

- **It is not the default for anyone who has not chosen it.** `ASR_BACKEND` default remains empty (`settings_registry.REGISTRY["ASR_BACKEND"]["default"] == ""`); `test_an_unselected_gemini_is_never_the_default_even_with_a_key` sets `GEMINI_API_KEY` but with `ASR_BACKEND` unset, and proves `generate._provider_name() is None`, `_backend_name() == "faster-whisper"`, `_model_identity_value()` is the local `WHISPER_MODEL`, and `generate._load_model()` constructs local `WhisperModel` (not the provider). The built-in provider is only reachable through `register_provider("gemini", ...)` and selection via `ASR_BACKEND`.

### Verification commands

- Test-first RED: `python -m pytest tests/test_asr_gemini.py tests/test_settings_registry.py tests/test_asr_provider.py -q` -> 26 failed (`/tmp/gemini-red.txt`); untimed-text test -> 1 failed (`/tmp/gemini-untimed-red.txt`).
- Targeted suite (new tests + provider/settings/failure/spend/Dockerfile): `127` tests exit 0 (`/tmp/gemini-green5.txt`); `ruff check` on changed Python files: `All checks passed!`.
- Full Python suite: `python -m pytest -q --disable-warnings` exit 0 (`/tmp/gemini-full-suite2.txt`; 6,637 collected, 1 skipped).
- Web unit tests (`cd web && npm test`, after restoring the worktree's temporary `web/node_modules -> ../../DubTitlerr/web/node_modules` symlink): 123 pass, 0 fail, 2 skipped.
- Gate on `git diff --name-only feat/asr-failure-setting`: `procoder gate: 11 clean, 0 unformatted, 0 unchecked, 1 out of scope, 78 hygiene finding(s) (0 blocking)`, exit 0 (`/tmp/gemini-gate-final.txt`; temporary `web/node_modules` symlink removed afterwards).

### Escalations

- None. No live Google API call was made and no key was read; the branch is local-only and not pushed. No web source change was made because the schema-driven settings page already renders the setting notice from `ASR_BACKEND`'s help text.

### Result (reviewer 155b58c fix round)

- **[S1] Key redacted before truncation.** `_safe_error_message` now replaces the full API key with `[redacted]` before applying the 300-character limit, on both the JSON error path and the raw-body fallback. Before this change a 24-character dummy key starting at character 290 leaked its first 10 characters into the raised error. Test-first commit `d37427c`: `test_a_key_crossing_the_error_truncation_boundary_is_redacted_before_truncation` failed with the old slice-then-redact order (`/tmp/gemini2-red.txt`); it now passes with `1747f36` (dummy marker changed to a non-secret token in `bd35042` so gitleaks generic-api-key does not flag the test). The test asserts the full key and its first 10 characters are absent and `[redacted]` is present.

- **[S2] Words missing/invalid offsets are refused, never silently dropped.** `_parse_part` now returns an `untimed` flag, set when a non-empty word lacks `startOffset`/`endOffset` or has an invalid pair; `_parse_response` propagates that flag. A mixed timed+untimed reply raises `ASRProviderError` ("Gemini returned untimed text alongside timed words; refusing a partial transcript"), and a wholly untimed reply returns a text-only segment so `ProviderModel` raises `ASRWordTimestampsError`. `test_a_word_with_invalid_offsets_is_refused_never_silently_dropped` covers 8 bad cases (missing both, missing start, missing end, reversed, NaN, negative, infinity, negative end); all failed before the fix and pass after.

- **[N1] Finite, non-negative, ordered offsets.** `_duration_value` rejects non-finite values (NaN/±inf) and negative values as `None`; `_parse_part` also rejects `end < start` and marks the chunk untimed. `test_duration_value_requires_finite_non_negative_numbers` checks the coercion rules, and the parametrized failure test above covers nan/inf/negative/reversed timestamps.

- **[N2] List type guards.** `_response_parts` only extends when `content["parts"]` is a list, and `_parse_part` only iterates `tx["words"]` when it is a list. `test_malformed_parts_and_words_types_are_guarded_not_iterated` asserts `_response_parts` ignores a string `parts` value and that a malformed integer `words` value reaches the normal empty-transcript refusal instead of a `TypeError` iteration failure.

- **Verification:** test-first RED 11 failed in `tests/test_asr_gemini.py` (`/tmp/gemini2-red.txt`); after fix `tests/test_asr_gemini.py` 35 passed (`/tmp/gemini2-green.txt`); targeted suite (Gemini + provider + settings + failure + spend + Dockerfile) 138 passed (`/tmp/gemini2-green-targeted.txt`); full suite `6648` collected, exit 0 (`/tmp/gemini2-full-suite.txt`); `ruff check asr_gemini.py tests/test_asr_gemini.py` `All checks passed!`; gate: `procoder gate: 11 clean, 0 unformatted, 0 unchecked, 1 out of scope, 82 hygiene finding(s) (0 blocking)`, exit 0 (`/tmp/gemini2-gate2.txt`).

## Review

155b58c reviewer @ code-reviewer: REJECT, verdict file reviews/20261223-asr-gemini-provider/reviewer-155b58c.json
criteria 4/4 met

1. [S1] `asr_gemini.py:368` — should-fix: _safe_error_message truncates message[:300] (line 368) before calling message.replace(key, '[redacted]') (line 370). If a Gemini API error echoes the key starting at character 290, slicing cuts off the tail of the key, so neither _safe_error_message nor ASRProvider._redact (which both match only the full key) can redact it. Verified by probe: a 24-character dummy key starting at offset 290 leaked its first 10 characters into the returned message. Redact before truncating.
2. [S2] `asr_gemini.py:302` — should-fix: _parse_part silently skips word entries in audioTranscription.words that have non-empty text but lack startOffset or endOffset (line 302: `if start is None or end is None: continue`), while keeping those words in part_text and leaving _ParsedChunk.untimed=False. Verified by probe: words [{'word': 'Dont', 'startOffset': '0.1s', 'endOffset': '0.3s'}, {'word': 'shoot'}, {'word': 'him', 'startOffset': '0.5s', 'endOffset': '0.7s'}] returned untimed=False, segment.text='Dont shoot him', and segment.words=['Dont', 'him'] with no error or warning (tools/asr_bakeoff.py:5222 at least counted unaligned += 1). Flag/refuse chunks that drop non-empty untimed words so untimed replies cannot be partially written silently.
3. [N1] `asr_gemini.py:233` — nit: _duration_value accepts non-finite and negative strings ('nans' -> nan, '-1.0s' -> -1.0), and _parse_part does not reject reversed start > end offsets (verified: ('a', 2.0, 1.5), ('c', nan, 2.5), ('d', -1.0, 0.5) pass straight into ASRWord). Require math.isfinite(v) and v >= 0 (and end >= start) so malformed timestamps cannot poison segment bounds.
4. [N2] `asr_gemini.py:318` — nit: _response_parts (line 318) and _parse_part (line 292) do not verify that content['parts'] and tx['words'] are lists; a malformed JSON string value is iterated character-by-character and silently skipped (caught later only when the audio has speech). Guard with isinstance(..., list).
5. [I1] `` — info: Checks: git-ro HEAD equals 155b58cacd3e3527264ec9a23a41fd3a03f3186d; criteria_sha256 matches 4b84df47...; git-ro status clean; diff feat/asr-failure-setting...HEAD touches 12 files (+1325/-39), all within Owns, with Conventional Commits; test-first commits 5d28bc2 and 75376d1 verified test-only. Targeted tests passed: 127 passed (gemini/provider/spend/failure/settings/dockerfile) + 23 passed (test_settings_registry_scan.py, test_settings_api.py). Attack probes ran offline against asr_gemini.py with no live API calls and no real key read. Full suite and procoder check were not re-run in this sandbox.
