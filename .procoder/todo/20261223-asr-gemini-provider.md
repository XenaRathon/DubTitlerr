# feat(asr): Gemini as an opt-in hosted speech model

Status: closed 2026-12-24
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

Lead (2026-12-24): Owns also covers spend_ledger.py (needed so billed-then-rejected chunks are recorded; confirmed by both reviews).

## Acceptance criteria

- [x] Gemini can be selected in Settings with a key and produces subtitles through the normal pipeline.
- [x] The setting states that audio is sent to Google and shows an estimated cost per 22-minute episode.
- [x] Looped or truncated replies are detected and handled by the failure setting, never silently written.
- [x] It is not the default for anyone who has not chosen it.

## Evidence

<!-- close-gate:begin sha256=7ac183703d99e2afccd0f3f283d6696d69ae920326ffb26b3f7ab80a0697426e -->

Head: 10c70d6915df703567662ed8bb01702f472dff2e
Criteria sha256: 4b84df471bc51490b471183ee259ec10d5d641b00fcc6a51f3239e5f8767dc68

- reviewer: code-reviewer; review_sha 53a03cf0030e5f516a96b50f76f18b9be466d2d2; verdict PASS; file /home/xena/work/code/.team/reviews/20261223-asr-gemini-provider/reviewer-53a03cf.json; findings: 0 blocker, 0 should-fix, 0 nit, 1 info
- critic: critic; review_sha 606c38642335892680868e41ffaa3191523973e1; verdict PASS; file /home/xena/work/code/.team/reviews/20261223-asr-gemini-provider/critic-606c386.json; findings: 0 blocker, 0 should-fix, 2 nit, 2 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51592176651/job/159459985426 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51592176651/job/159459985450 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51592176651/job/159459985180 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/159460377603                         |
| docs-drift                      | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51592180377/job/159459989866 |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51592180760/job/159459993077 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51592180760/job/159459992366 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51592180760/job/159459992670 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51592180760/job/159459992763 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51592180760/job/159459992883 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51592180760/job/159459992674 |

<!-- close-gate:end -->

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

### Result (critic 56072af fix round)

- **[S1] A multi-chunk episode with an untimed chunk fails as a whole.** In `GeminiProvider.transcribe`, a chunk parsed as untimed while the episode has more than one chunk now raises `ASRProviderError` ("Gemini returned an untimed chunk in a multi-chunk episode; refusing the whole episode because word timestamps are required") before any segment is appended, so it goes through the #206 failure handling and never writes a wordless whole-chunk card. Single-chunk untimed replies keep the existing `ProviderModel`/`ASRWordTimestampsError` refusal. Test-first commit `b66bd60`: `test_an_untimed_chunk_in_a_multi_chunk_episode_fails_the_episode_and_writes_nothing` builds a 700 s two-chunk episode with an untimed 60-line first chunk and a timed second chunk, runs `generate.main()`, and verifies `ERROR ASRProviderError` with "untimed", only two transport calls (clip + first chunk), no `.srt`/`.ass`/words/`.fail`, `crash.json` `ASRProviderError`, and transcribe stage `backend-unreachable`; it failed before the fix by writing the wrong subtitle (`/tmp/gemini3-red.txt`).

- **[S2] A billed chunk that is then rejected records its real usage cost.** `GeminiProvider.transcribe` accumulates `_usage_cost_usd` for every chunk the API answered (including the looped/truncated/empty failing chunk) and attaches that `cost_usd` to the raised `ASRProviderError`. `ASRProviderError` now carries an optional `cost_usd`; `ASRProvider.run` passes it to `spend_ledger.settle(..., failed=True)`, and failed settlement raises `amount_usd` to `max(estimated reservation, reported billed cost)` while keeping status `failed`. Test `test_a_rejected_billed_chunk_records_its_real_usage_cost_in_the_ledger`: first chunk 8,000/800 tokens ($0.016), second looped MAX_TOKENS chunk 15,000/262,144 tokens ($1.98483), total `$2.00083`; asserts `raised.value.cost_usd`, ledger `amount_usd`, and monthly spend are all `$2.00083` and the entry stays `failed` (the old code recorded only the `$0.0328` estimate). `test_a_rejected_chunk_never_records_less_than_the_estimated_reservation` pins the max-with-estimate floor.

- **[N1] 175 output text tokens per minute.** `OUTPUT_TOKENS_PER_MINUTE` is now `175.0` (Google's pricing footnote: 25 audio tokens/s input, 175 text tokens/min output), giving `PRICE_PER_MINUTE_USD = $0.0031875` and `ESTIMATED_COST_22_MIN_USD = $0.070125` (about `$0.07`). Updated the `asr_gemini.py` docstring/constants, `ASR_BACKEND` setting help, `docs/wiki/How-To-Guides.md`, `docs/wiki/Reference.md`, and `changelog.d/asr-gemini-provider.md`; `test_cost_estimate_covers_a_22_minute_episode_and_is_unknown_without_duration` asserts 175 tokens/min, $0.0031875/min, $0.070125 and round to $0.07, and the setting-text test asserts `$0.07` (both failed before the fix).

- **[N2] Redirect refusal is pinned by a test.** `test_a_redirect_is_refused_and_the_target_never_receives_the_key` uses a local `127.0.0.1` server: a POST returning 302 to a second local server must return status 302 from `urllib_transport` and leave the target's request list empty; removing `_NoRedirect` would follow the redirect to the target and fail the test. No live external call is made.

- **Verification:** test-first RED commit `b66bd60` -> 4 failed in `tests/test_asr_gemini.py` (`/tmp/gemini3-red.txt`; S1, S2, N1 setting, N1 estimate); implementation commit `b1957b5`; `tests/test_asr_gemini.py` 39 passed (`/tmp/gemini3-green.txt`); targeted suite (Gemini + provider + spend + failure + settings + Dockerfile) 142 passed (`/tmp/gemini3-green-targeted2.txt`); full suite exit 0 (`/tmp/gemini3-full-suite.txt`); `ruff check` `All checks passed!`; gate: `procoder gate: 12 clean, 0 unformatted, 0 unchecked, 1 out of scope, 87 hygiene finding(s) (0 blocking)`, exit 0 (`/tmp/gemini3-gate.txt`).

### Escalations

- `spend_ledger.py` is outside the task's original `Owns:` list, but failed settlement there discarded `cost_usd` (`actual = None if failed`), so S2 could not be fixed without a small change to `settle()`; the change keeps failed status and raises the amount only to the larger reported cost.

### Result (critic 6e436a6 fix round)

- **[S1] Punctuation and casing differences never refuse a valid chunk.** Added parametrised `test_punctuation_and_casing_differences_between_text_and_words_are_accepted` with 8 cases: missing punctuation (`Hello, world!` vs `Hello` + `world`), uppercase words, curly apostrophe, ellipsis, hyphen split, `$1,000` / `50%` punctuation, unicode ellipsis/music note, and newline in text. `_word_fingerprint` still strips non-alphanumerics and casefolds; replacing it with the punctuation-keeping mutant `' '.join(text.casefold().split())` now fails all 8 cases (`/tmp/gemini4-mutation-punct.txt`), while the unmutated tests pass.

- **[N1] Output-token cap safety factor is pinned.** Added `test_output_token_cap_pins_the_safety_factor_and_margin`: `CHUNK_OUTPUT_TOKEN_SAFETY_FACTOR == 2.0`, margin 256, minimum 512, maximum 8192, `420 s -> 2706`, `600 s -> 3756`, `0.5 s -> 512`, unknown duration -> 8192. Mutating the factor to 1.0 fails the test (`/tmp/gemini4-mutation-cap.txt`).

- **[N2] Bracketed tags and NFC composition no longer refuse an episode.** `_word_fingerprint` now NFC-normalises the text and strips bracketed non-speech tags (`[...]`, `(...)`, `{...}`, `<...>`) before taking the casefolded alphanumeric fingerprint. Added `test_bracketed_non_speech_tags_in_reply_text_are_ignored` (5 cases including `[laughs] Okay.`, `[music] [applause] Hello.`, `(laughs) Okay.`, `{sighs} Fine.`) and `test_nfc_normalised_text_and_words_are_not_refused_for_unicode_composition` (3 NFC/NFD cases including `Café` and `Amélie`); all 8 failed before the fix (`/tmp/gemini4-red.txt`) and pass after. The genuinely missing-word test still refuses `Dont shoot him` with only `Dont` and `him`.

- **Verification:** test-first commit `acafcbe` (17 added tests; 8 failed as expected, `/tmp/gemini4-red.txt`), implementation commit `3cbdce3`; `tests/test_asr_gemini.py` 61 passed (`/tmp/gemini4-green.txt`); targeted suite (Gemini + provider + spend + failure + settings + Dockerfile) 164 passed (`/tmp/gemini4-targeted.txt`); `ruff check asr_gemini.py tests/test_asr_gemini.py` `All checks passed!`; full suite 6675 collected, exit 0 (`/tmp/gemini4-full-suite.txt`); gate: `procoder gate: 14 clean, 0 unformatted, 0 unchecked, 1 out of scope, 96 hygiene finding(s) (0 blocking)`, exit 0 (`/tmp/gemini4-gate.txt`).

### Result (reviewer 1152e01 nit)

- **Tag stripping is single-line, bounded and non-nesting.** Removed `re.DOTALL` from `_NON_SPEECH_TAG_RE` and bounded each bracket body to `[^\[\](){}<>\r\n]{1,24}` so a tag must be short, closed, on one line, and cannot contain another bracket. A multiline stray bracket or a bracket spanning real words is no longer stripped and the missing words are refused.
- **Tests:** test-first commit `4385725` added `test_bracketed_tags_do_not_span_lines_and_hide_missing_words` (2 cases) and `test_a_stray_bracket_does_not_swallow_real_words` (nested and long bracket, 2 cases); all 4 failed before the fix (`/tmp/gemini5-red.txt`, DID NOT RAISE) and pass after; the 5 short-tag acceptance cases still pass.
- **Verification:** implementation commit `809a88f`; `tests/test_asr_gemini.py` 65 passed (`/tmp/gemini5-green.txt`); targeted suite (Gemini + provider + spend + failure + settings + Dockerfile) 168 passed (`/tmp/gemini5-targeted.txt`); `ruff check asr_gemini.py tests/test_asr_gemini.py` `All checks passed!`; full suite 6679 collected, exit 0 (`/tmp/gemini5-full-suite.txt`); gate: `procoder gate: 14 clean, 0 unformatted, 0 unchecked, 1 out of scope, 98 hygiene finding(s) (0 blocking)`, exit 0 (`/tmp/gemini5-gate.txt`).

## Review

155b58c reviewer @ code-reviewer: REJECT, verdict file reviews/20261223-asr-gemini-provider/reviewer-155b58c.json
criteria 4/4 met

1. [S1] `asr_gemini.py:368` — should-fix: _safe_error_message truncates message[:300] (line 368) before calling message.replace(key, '[redacted]') (line 370). If a Gemini API error echoes the key starting at character 290, slicing cuts off the tail of the key, so neither _safe_error_message nor ASRProvider._redact (which both match only the full key) can redact it. Verified by probe: a 24-character dummy key starting at offset 290 leaked its first 10 characters into the returned message. Redact before truncating.
2. [S2] `asr_gemini.py:302` — should-fix: _parse_part silently skips word entries in audioTranscription.words that have non-empty text but lack startOffset or endOffset (line 302: `if start is None or end is None: continue`), while keeping those words in part_text and leaving _ParsedChunk.untimed=False. Verified by probe: words [{'word': 'Dont', 'startOffset': '0.1s', 'endOffset': '0.3s'}, {'word': 'shoot'}, {'word': 'him', 'startOffset': '0.5s', 'endOffset': '0.7s'}] returned untimed=False, segment.text='Dont shoot him', and segment.words=['Dont', 'him'] with no error or warning (tools/asr_bakeoff.py:5222 at least counted unaligned += 1). Flag/refuse chunks that drop non-empty untimed words so untimed replies cannot be partially written silently.
3. [N1] `asr_gemini.py:233` — nit: _duration_value accepts non-finite and negative strings ('nans' -> nan, '-1.0s' -> -1.0), and _parse_part does not reject reversed start > end offsets (verified: ('a', 2.0, 1.5), ('c', nan, 2.5), ('d', -1.0, 0.5) pass straight into ASRWord). Require math.isfinite(v) and v >= 0 (and end >= start) so malformed timestamps cannot poison segment bounds.
4. [N2] `asr_gemini.py:318` — nit: _response_parts (line 318) and _parse_part (line 292) do not verify that content['parts'] and tx['words'] are lists; a malformed JSON string value is iterated character-by-character and silently skipped (caught later only when the audio has speech). Guard with isinstance(..., list).
5. [I1] `` — info: Checks: git-ro HEAD equals 155b58cacd3e3527264ec9a23a41fd3a03f3186d; criteria_sha256 matches 4b84df47...; git-ro status clean; diff feat/asr-failure-setting...HEAD touches 12 files (+1325/-39), all within Owns, with Conventional Commits; test-first commits 5d28bc2 and 75376d1 verified test-only. Targeted tests passed: 127 passed (gemini/provider/spend/failure/settings/dockerfile) + 23 passed (test_settings_registry_scan.py, test_settings_api.py). Attack probes ran offline against asr_gemini.py with no live API calls and no real key read. Full suite and procoder check were not re-run in this sandbox.

d340b41 reviewer @ code-reviewer: PASS, verdict file reviews/20261223-asr-gemini-provider/reviewer-d340b41.json
criteria 4/4 met

1. [N1] `asr_gemini.py:546` — nit: Pre-existing from round 1 (outside the round 2 diff): when a multi-chunk episode has one wholly-untimed chunk and another timed chunk, transcribe() appends ASRSegment(start=offset, end=offset, text=parsed.text) (line 546-549) assuming ProviderModel/check_word_timestamps will refuse the result, but asr_result.has_word_timestamps uses any(...) across all segments and lets the untimed chunk slip through (verified by probe: chunk 1 (0.0, 'UNALIGNED', 0 words) + chunk 2 (420.3, 'timed', 1 word) returned both segments). Consider raising ASRProviderError when parsed.untimed and len(chunks) > 1.
2. [I1] `` — info: Checks: git-ro HEAD equals d340b412555531ecb8827334cdb7a05d321660ff; criteria_sha256 matches 4b84df47...; git-ro status clean; test-first commits d37427c and bd35042 verified test-only (tests/test_asr_gemini.py only). All 4 round 1 items (S1, S2, N1, N2) confirmed fixed and verified to fail against 155b58c:asr_gemini.py (S1 leaked 10-char prefix, S2 returned untimed=False dropping 'shoot', N1 accepted nan and -1.0s, N2 iterated string parts and raised TypeError on words=5). Targeted suite passed (138 passed across gemini/provider/spend/failure/settings/dockerfile). No live API calls made and no key read. Full suite and procoder check were not re-run in this sandbox.

7592096 reviewer @ code-reviewer: PASS, verdict file reviews/20261223-asr-gemini-provider/reviewer-7592096.json
criteria 4/4 met

1. [I1] `spend_ledger.py:247` — info: Coder escalated spend_ledger.py as outside the task's original Owns list; the diff is minimal (8 lines in settle()) and strictly needed for critic S2 so failed settlements record max(estimate, billed cost). Lead should confirm the Owns expansion.
2. [I2] `` — info: Checks: git-ro HEAD equals 75920963b8c12bea3d321cf75e6d1d2d8b6abe53; criteria_sha256 matches 4b84df47...; git-ro status clean; test-first commit b66bd60 verified test-only (tests/test_asr_gemini.py only). All 4 round 3 checks confirmed to fail without the fixes (56072af asr_gemini.py returned 2 segments with untimed chunk 1, dropped looped chunk usage cost, used 125.0 tok/min -> $0.061875; old spend_ledger kept $0.037 instead of $2.00083; default urllib opener followed 302 and sent x-goog-api-key). Targeted suite passed (142 passed). Edge-case probes passed (bad failed cost_usd values keep estimate, 2-chunk loop delta=$2.00083, multi-chunk untimed stops at chunk 1). No live API calls made and no key read. Full suite and procoder check were not re-run in this sandbox.

7592096 critic @ critic: PASS, verdict file reviews/20261223-asr-gemini-provider/critic-7592096.json
criteria 4/4 met
prior findings: 56072af/S1 fixed, 56072af/S2 fixed, 56072af/N1 fixed, 56072af/N2 fixed, 56072af/N3 confirmed, 7592096/I1 confirmed, 7592096/I2 confirmed

1. [N1] `asr_gemini.py:565` — nit: transcribe() attaches billed chunk costs only to ASRProviderError. If a later chunk fails with a network error or timeout, the transport's OSError reaches run()'s generic handler, and the usage of earlier billed chunks is dropped. Probe: chunk 1 answered (usage set high to make the loss visible), then the transport raised OSError on chunk 2. The ledger kept only the $0.069 estimate and cost_usd was None. With realistic usage a normal chunk costs less than the per-episode estimate, so the estimate still covers it; this only matters if Google bills a timed-out request. A broader except (re-raising with cost attached) would close it.
2. [N2] `asr_gemini.py:344` — nit: Carried over from critic 56072af N3, not addressed: a word that is in the part text but absent from words[] is dropped without an error (text 'Dont shoot him', words Dont and him gives untimed=False). Cards are built from words, so 'shoot' disappears. Word timings are force-aligned, so this is unlikely in practice.
3. [I1] `asr_gemini.py:58` — info: The monthly limit is checked with the $0.07 episode estimate, so one looped request can still overshoot it by about $2 (MAX_OUTPUT_TOKENS = 262144) before the limit refuses the next one. Probe: the ledger reached $5.69 against $5.00, then refused. Now that billing is recorded this is bounded, but a lower maxOutputTokens (Google's figure is about 1,750 for a 10-minute chunk) would cap a loop at about $0.08. This is the user's call; it is not needed to pass.
4. [I2] `spend_ledger.py:247` — info: Confirms reviewer I1: the spend_ledger.py change is outside the original Owns list and is needed for the S2 fix. settle() has one production caller (asr_provider.py:185). A failed entry is only ever raised to a larger reported cost, never lowered. A mutation that lets the cost lower the entry fails a test.
5. [I3] `` — info: Checks: git-ro HEAD = 75920963b8c12bea3d321cf75e6d1d2d8b6abe53; criteria hash matches; no live API call, dummy key only. Probes on a scratch copy covered four cases. Untimed chunk first or second: refused. Loop after an OK chunk: recorded at the billed $3.50 sum. Normal two-chunk episode: charged at usage. Monthly limit after the loops: refused. Each of these mutations fails a test (gemini/spend/provider tests): multi-chunk untimed check removed, exc.cost_usd not set, cost counted only after parse, run() dropping the reported cost, settle ignoring it, settle allowed to lower the entry, redirects followed, the old 125 tokens/min rate, re-raise dropping cost_usd. Full suite on a scratch copy: 6651 passed, 1 skipped, 3 warnings in 323.81s.

1152e01 reviewer @ code-reviewer: PASS, verdict file reviews/20261223-asr-gemini-provider/reviewer-1152e01.json
criteria 4/4 met

1. [N1] `asr_gemini.py:342` — nit: _NON_SPEECH_TAG_RE uses re.DOTALL, so a stray unmatched bracket spanning multiple lines (verified: 'Dont [unclosed\nshoot him\n] okay' vs ['Dont', 'okay']) collapses to 'dontokay' and hides the intervening line. Dropping re.DOTALL restricts tag stripping to a single line.
2. [I1] `` — info: Checks: git-ro HEAD equals 1152e019a6aabf0990541465cc48b501abf43cc9; criteria_sha256 matches 4b84df47...; git-ro status clean; test-first commit acafcbe verified test-only (tests/test_asr_gemini.py +77). Verified: punctuation-keeping mutant killed; old 6e436a6 fails all 8 tag/NFC cases; real missing words still refused; cap factor 2.0 pinned. Targeted pytest passed (164 passed across gemini/provider/spend/failure/settings/dockerfile). No live API calls made and no key read. Full suite and procoder check were not re-run in this sandbox.

53a03cf reviewer @ code-reviewer: PASS, verdict file reviews/20261223-asr-gemini-provider/reviewer-53a03cf.json
criteria 4/4 met

1. [I1] `` — info: Checks: git-ro HEAD equals 53a03cf0030e5f516a96b50f76f18b9be466d2d2; criteria_sha256 matches 4b84df47...; git-ro status clean; test-first commit 4385725 verified test-only (tests/test_asr_gemini.py +38). All 4 new cases confirmed to wrongly pass on 1152e01:asr_gemini.py and raise on 53a03cf; short single-line tags still ignored. tests/test_asr_gemini.py passed (65 passed). No live API calls made and no key read.

606c386 critic @ critic: PASS, verdict file reviews/20261223-asr-gemini-provider/critic-606c386.json
criteria 4/4 met
prior findings: critic-6e436a6/S1 fixed, critic-6e436a6/N1 fixed, critic-6e436a6/N2 fixed, reviewer-1152e01/N1 fixed, reviewer-1152e01/I1 confirmed, reviewer-53a03cf/I1 confirmed

1. [N1] `asr_gemini.py:342` — nit: Tag stripping hides a real missing word if the reply puts speech in a short bracket pair. Each of these is accepted, with the bracketed words absent from words[], so they never reach a card: 'Dont [shoot] him' with words [Dont, him]; 'He said (I'll be back) okay' with words [He, said, okay]; 'Run <get down> now'; 'Go {left} now'; a 24-character aside; '(I) (am) (your) (father) Luke' with words [Luke] (any number of tags). Outside brackets a missing word is still refused, a 25-character span is refused, and the multiline stray bracket is refused. This is a deliberate trade-off against refusing every episode with a [laughs] tag. Whether Gemini brackets spoken words (asides, uncertain speech) is not documented, so the residual risk is unlikely but silent. Cheap tightening, per the workspace 'Visible defaults' rule: log each stripped tag that has no matching timed word, and/or strip only a known non-speech vocabulary (laughs, music, applause, inaudible, sighs, crosstalk, ...). The first live smoke run would show which tags Gemini actually emits.
2. [N2] `asr_gemini.py:343` — nit: The angle-bracket alternative is untested: removing '|<{_TAG_BODY}>' from _NON_SPEECH_TAG_RE passes all 65 gemini tests. Its loss would only cause extra refusals, not hidden words.
3. [I1] `asr_gemini.py:63` — info: Carried from critic 6e436a6 N1, now partly addressed: the cap safety factor is pinned (factor 1.0 fails a test). Whether word-timing entries count toward candidatesTokenCount still needs one supervised live run, together with N1's tag question.
4. [I2] `` — info: Checks: git-ro HEAD = 606c38642335892680868e41ffaa3191523973e1; criteria hash matches; no live API call; probes in mktemp -d scratch copies. Killed mutants (gemini tests): NFC removed (3), tag strip removed (5), tag body 200 chars (1), multiline tags (2), nested brackets (1), curly tags removed (1), safety factor 1.0 (1), punctuation-keeping fingerprint (15, so critic 6e436a6 S1 is fixed). Survivor: angle tags removed (N2). Full suite on a scratch copy: 6678 passed, 1 skipped, 2 warnings in 323.92s.
