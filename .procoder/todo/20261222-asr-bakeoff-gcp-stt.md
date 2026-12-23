# feat(tools): Google Cloud Speech-to-Text V2 entrant for the ASR bake-off

Status: open
Created: 2026-12-22
Type: code
Review: full
Route: none
Assigned: coder@pi OpenDesign 1214 (code-coder), reviewer: (code-reviewer2); critic: Freebuff after a reviewer pass
Review rounds: extra rounds pre-approved by the user (2026-11-20: "extra rounds are fine even if its more than 2-3"); round 3 dispatched on that basis.
Reason: the owner has Google Cloud credit and wants Speech-to-Text measured against the current pipeline on the same audio. It adds a cloud credential, paid requests and two dependencies, hence the full review.
Owns: tools/asr_bakeoff.py, tests/test_asr_bakeoff.py, tests/conftest.py or conftest.py (only the opt-in flag and marker), pyproject.toml (only the marker registration), .gitignore, docs/asr-bakeoff/README.md (a new Google Cloud section only), changelog.d/ (one new fragment), .procoder/todo/20261222-asr-bakeoff-gcp-stt.md (Result section only)
Checkout: worktree /home/xena/work/code/DubTitlerr-gcpstt, branch `feat/asr-bakeoff-gcp-stt`, from origin/main

## Description

Read `~/work/code/.team/roles/coder.md` and `AGENTS.md` first, then the brief `/home/xena/work/code/.team/briefs/20261222-gcp-stt.md`. The repo is public: no project ids, account names, bucket names, key paths or keys anywhere in it.

Checked facts, 2026-12-22 (read the pages again and cite them in the Result):

- `chirp_2` and `chirp_3` need a regional or multi-region endpoint (`<location>-speech.googleapis.com`) and a recognizer in that location. Neither is on `global`. `chirp_2`: us-central1, europe-west4, asia-southeast1. `chirp_3`: regions and multi-regions such as `us`.
- `BatchRecognize` takes long files from Cloud Storage. `chirp_3` with word time offsets takes at most 20 minutes per file, so longer audio must be split at quiet gaps and the offsets shifted back; `chirp_2` takes a full episode.
- Billing is per audio channel: upload mono 16 kHz FLAC only. Standard batch is billed per minute; a cheaper dynamic batching option exists for batch with a longer turnaround (check which models accept it).
- Word confidence from these models is documented as not a true confidence: report it as unknown under the 0.4.5 contract, as the Fish entrant does.
- Docs: https://docs.cloud.google.com/speech-to-text/docs/models/chirp-2 , .../models/chirp-3 , .../batch-recognize , https://cloud.google.com/speech-to-text/pricing

Build an entrant `gcp:<model>` in `tools/asr_bakeoff.py`, following the hosted entrants there (`run_fish`, `run_gemini`): same report, cache and resume, retries, and `NOT RUN` with a clear line when something is missing.

1. Audio: `ffmpeg` to mono 16 kHz FLAC (`-vn -ac 1 -ar 16000 -c:a flac`), upload to `gs://<GCS_BUCKET>/dubtitlerr-stt-tests/`, with `--cleanup` removing the local temp file and the object afterwards, also after a failure or interrupt.
2. Recognition: `google-cloud-speech` V2 `batch_recognize`, `language_codes=["en-US"]`, word time offsets and automatic punctuation on, auto decoding. Project from `GCP_PROJECT_ID`, location from `GCP_STT_LOCATION`, model from the entrant name; defaults that are valid for that model. Results inline for one file, as the docs allow.
3. Credentials only through `GOOGLE_APPLICATION_CREDENTIALS`. Missing variable, project or bucket: `NOT RUN`, naming what is missing and never a path or value from a key. Both Google packages are imported lazily and are not pipeline dependencies; say how to install them in their own venv.
4. Glossary arm: `--gcp-arm none|glossary`, sending the show's names as phrase hints (speech adaptation), with the documented limits, reusing the glossary lookup of the Fish and Granite arms; the arm is in the report label and cache key.
5. Subtitle cues come from the repository's `reflow.py` (it already applies 42 characters, 2 lines, 17 characters a second, 0.83 to 7.0 seconds, sentence and pause splits). Do not write a second grouping. The report gives the cue count, and `--gcp-srt-dir` writes the `.srt` files. If `reflow` cannot meet one of those rules, say which.
6. Cost guard: before uploading, print the minutes and the estimated price; refuse a run whose estimate is above `--gcp-max-usd` (default 10). A finished file is never billed twice on rerun.
7. `.gitignore`: ignore likely service-account key file names (for example `*service-account*.json`, `gcp-key*.json`, `gen-lang-client-*.json`). Do not ignore `*.json`: glossaries and fixtures are tracked JSON.
8. Tests are offline with a fake speech client and storage client: the ffmpeg arguments, offset shifting across split files, cue output through `reflow`, clean skip when each variable is unset, cleanup after failure, the cost guard. One live test behind `--run-gcp-stt` (marker `gcp_live`), skipped by default.

Gate: the new tests, then `PATH="$PWD/.venv/bin:$PATH" pytest` with no Google variables set, then `git diff --name-only origin/main | PATH="$PWD/.venv/bin:$PATH" procoder check --paths-from -`. One commit, no AI trailer, don't push, make no live call. Format this task file. Leave the Evidence section empty and the boxes unticked.

## Acceptance criteria

- [ ] `gcp:chirp_2` and `gcp:chirp_3` build requests for a valid location and endpoint; a long file for `chirp_3` is split and its word times are on the original timeline, shown by tests.
- [ ] Only mono 16 kHz FLAC is uploaded, and `--cleanup` removes the local file and the object even when recognition fails.
- [ ] Missing credentials, project, bucket or packages give `NOT RUN` with no secret or path printed; the default test run is offline and green.
- [ ] Cues come from `reflow.py`; cue count, word times and runtime are in the report; unknown confidence is reported as unknown.
- [ ] The estimate is printed and `--gcp-max-usd` stops a run above it; finished files are not resubmitted on rerun.
- [ ] `.gitignore` covers key files without ignoring `*.json`; README section and one changelog fragment; the diff touches only Owns files.
- [ ] The full suite and `procoder check` on the changed files pass.

## Evidence

## Result

### What changed

- `tools/asr_bakeoff.py`: adds the `gcp:<model>` entrants (`chirp_2`, `chirp_3`) with regional `SpeechClient`/`BatchRecognize` requests (word offsets, automatic punctuation, auto decoding, inline output), mono 16 kHz FLAC encoding/upload under `GCS_BUCKET/dubtitlerr-stt-tests/`, `--cleanup`, quiet-gap splitting and offset shifting for long `chirp_3` audio, `--gcp-arm` speech-adaptation phrase hints from the shared glossary lookup, reflow cues and `--gcp-srt-dir` writing, cue-profile fault reporting, unknown confidence fields, cost estimate/`--gcp-max-usd` guard, JSONL cache/resume keyed with the arm, retries/redaction, and `NOT RUN` handling for missing variables/packages. Adds routing, report fields, verdict caveat and CLI help.
- `tests/test_asr_bakeoff.py`: 35 new test functions (404 tests in the file including parametrised cases), all offline with fake Speech and Storage clients; one `gcp_live` test is skipped by default.
- `conftest.py`: adds the opt-in `--run-gcp-stt` flag and skips `gcp_live` tests unless it is passed.
- `pyproject.toml`: registers the `gcp_live` marker.
- `.gitignore`: ignores `*service-account*.json`, `gcp-key*.json` and `gen-lang-client-*.json` without ignoring `*.json`.
- `docs/asr-bakeoff/README.md`: adds only the new Google Cloud Speech-to-Text section (setup, env names, model/location facts, limits, reflow, cost guard, privacy, live test).
- `changelog.d/gcp-stt-entrant.md` (new): one `### Added` fragment plus the tool-only `### Contract changes` env names.
- `.procoder/todo/20261222-asr-bakeoff-gcp-stt.md`: this Result only; Evidence left empty and boxes unticked.

### Evidence

- Docs re-read 2026-12-22 and cited in the code/README:
  - [Chirp 2](https://docs.cloud.google.com/speech-to-text/docs/models/chirp-2): `BatchRecognize` 1 min–8 hrs; regional only in `us-central1`, `europe-west4`, `asia-southeast1` (not `global`); word timestamps, adaptation and automatic punctuation supported; returned word confidence is said not to be a true confidence score.
  - [Chirp 3](https://docs.cloud.google.com/speech-to-text/docs/models/chirp-3): `BatchRecognize` 1 hr in general, up to 20 min with word-level timestamps; regional or multi-regional endpoint such as `us-speech.googleapis.com`, not `global`; speech adaptation prompt-based (boost ignored) with up to 1,000 phrases; word-level confidence unsupported/not true.
  - [BatchRecognize](https://docs.cloud.google.com/speech-to-text/docs/batch-recognize): audio must be in Cloud Storage; inline output is allowed for one file; dynamic-batching example uses `chirp_3` with a longer turnaround.
  - [Quotas](https://docs.cloud.google.com/speech-to-text/docs/quotas) and [model adaptation](https://docs.cloud.google.com/speech-to-text/docs/model-adaptation): adaptation limits 1,200 phrases/PhraseSet, 5,000/request, 100 chars/phrase, 100,000 chars/request, 1,000 phrases for `chirp_3`.
  - [Pricing](https://cloud.google.com/speech-to-text/pricing): Speech-to-Text V2 standard recognition `$0.016/min` (first tier), dynamic batch `$0.003/min`, billed per second and per audio channel; dynamic-batch list names `chirp` (V2 only), no `chirp_2` claim. The entrant therefore uses standard batch for both models and estimates at `$0.016/min`; mono FLAC is one channel.
- TDD RED: `PATH="$PWD/.venv/bin:$PATH" pytest tests/test_asr_bakeoff.py -q` before implementation failed the new GCP tests (`AttributeError`/missing `GcpRun`, CLI flags, `.gitignore`), exit 1.
- Targeting tests: `PATH="$PWD/.venv/bin:$PATH" pytest tests/test_asr_bakeoff.py` -> `404 passed, 1 skipped in 3.84s`, exit 0. Covers request/endpoint/location shape, ffmpeg FLAC arguments, mono-FLAC-only uploads, quiet-gap split + offset shift, reflow cue/SRT output and named profile faults, unknown confidence, each unset variable, missing packages/lazy imports, redaction, cost guard/default, resume/no double-bill, arm/cache/label, retries, cleanup on success/failure/interrupt, and live-test skip.
- Full suite with no Google variables set: `env -u GOOGLE_APPLICATION_CREDENTIALS -u GCP_PROJECT_ID -u GCP_STT_LOCATION -u GCS_BUCKET PATH="$PWD/.venv/bin:$PATH" pytest` -> `6355 passed, 1 skipped in 342.75s (0:05:42)`, exit 0.
- Acceptance mapping: (1) `gcp:chirp_2`/`gcp:chirp_3` request/location/default endpoint tests and split/offset tests pass; (2) FLAC argv and upload/cleanup success/failure/interrupt tests pass; (3) per-variable unset, missing-package, lazy-import and secret/path-redaction tests pass; (4) reflow spy/SRT/faults and unknown-confidence report tests pass; (5) cost estimate/exit-before-upload and cached-rerun/no-resubmit tests pass; (6) `.gitignore`/README/changelog/diff tests and files pass.
- Diff scope: `git diff --stat origin/main...HEAD` lists only `tools/asr_bakeoff.py`, `tests/test_asr_bakeoff.py`, `conftest.py`, `pyproject.toml`, `.gitignore`, `docs/asr-bakeoff/README.md`, `changelog.d/gcp-stt-entrant.md`, and this task file (all `Owns:` paths).
- Gate: `git diff --name-only origin/main | PATH="$PWD/.venv/bin:$PATH" procoder check --paths-from -` -> exit 0; last line: `procoder gate: 6 clean, 0 unformatted, 0 unchecked, 2 out of scope, 376 hygiene finding(s) (0 blocking)`.

### Escalations

None. No live Google call was made. The GCP environment names are tool-only inputs (read through constants, like the existing hosted key env names) so the pipeline settings-registry scan stays green without adding app settings. Dynamic batching is documented with `chirp_3` (and `chirp` V2-only in pricing) but not with `chirp_2`; it is left off and the estimate uses the standard batch rate.

### Round 2

- **F1 fixed.** `batch_recognize` is called once per chunk and never retried. A pending cache marker is written before the call, updated with the operation name when one is returned, and kept on an ambiguous failure or interrupt; a rerun polls that pending operation through `get_operation` (or reports the pending operation, redacted, when it cannot be resumed) instead of submitting `batch_recognize` again. Only the idempotent upload and `operation.result` polling are retried. `_ApiCache` now persists pending/clear records; a definite non-billable rejection clears the marker.
- **F2 fixed.** `GcpBudget` is created once per invocation in `main`, passed through `run_entrant` to every `gcp:` entrant, and shared across arms. Each entrant adds its estimate to the running invocation total before upload; it is `NOT RUN` if the total would exceed `--gcp-max-usd`. The printed line shows the invocation total and the README now states the invocation-wide ceiling and the no-resubmission/pending-operation rule.
- **F3 fixed.** Added shared `_hosted_arm_label`, `_fit_hosted_terms`, `_hosted_dropped_note`, `_make_hosted_terms_fn` and `_hosted_retry_delay_s`; the Granite, Fish and GCP fit/label/phrase-lookup helpers now delegate to them and the duplicated loops were deleted. GCP retry backoff uses the shared delay policy used by `_request_json`.
- **Tests first.** On `fa15d8a`, the new F1/F2 tests failed first: `test_gcp_never_retries_batch_recognize_after_an_ambiguous_error`, `test_gcp_pending_operation_resumes_without_resubmitting_batch`, `test_gcp_pending_operation_is_reported_when_it_cannot_be_resumed`, `test_gcp_budget_is_shared_across_arms` and `test_gcp_max_usd_budget_covers_the_whole_invocation` failed under `PATH="$PWD/.venv/bin:$PATH" pytest tests/test_asr_bakeoff.py -q -k 'gcp_never_retries or gcp_pending or gcp_budget or gcp_max_usd_budget or gcp_retries_operation'` (exit 1). After the fix, `PATH="$PWD/.venv/bin:$PATH" pytest tests/test_asr_bakeoff.py` -> `410 passed, 1 skipped in 3.59s`, exit 0.
- **Full suite after Round 2:** `env -u GOOGLE_APPLICATION_CREDENTIALS -u GCP_PROJECT_ID -u GCP_STT_LOCATION -u GCS_BUCKET PATH="$PWD/.venv/bin:$PATH" pytest` -> `6361 passed, 1 skipped in 321.40s (0:05:21)`, exit 0.
- **Gate after Round 2:** `git diff --name-only origin/main | PATH="$PWD/.venv/bin:$PATH" procoder check --paths-from -` -> exit 0; last line: `procoder gate: 6 clean, 0 unformatted, 0 unchecked, 2 out of scope, 383 hygiene finding(s) (0 blocking)`.

### Round 3

- **F1 fixed.** `speech_client.batch_recognize(request=request, retry=None)` now explicitly disables SDK-level retries so the client library cannot resubmit a possibly accepted `BatchRecognize` request underneath the pending-marker guard. Checked the published/installed `google-cloud-speech` 2.41.0 source in the local uv cache: `google/cloud/speech_v2/services/speech/client.py:1854-1862` declares `retry: OptionalRetry = gapic_v1.method.DEFAULT`, line 2021 forwards `retry=retry` to the wrapped transport RPC, and `google/cloud/speech_v2/services/speech/transports/base.py:186` wraps `batch_recognize` without a `default_retry`; `retry=None` is the explicit no-retry designation. The fake speech client records the `retry` argument and the new test asserts it is `None`.
- **F2 fixed.** Replaced `ambiguous = code is None or _gcp_retryable(exc)` with a definite-pre-execution whitelist: `GCP_DEFINITE_REJECTION_CODES = {3, 5, 7, 16, 400, 401, 403, 404}`. Only those clear the pending marker and allow resubmission; everything else, including gRPC `CANCELLED`/code 1 and HTTP 499, is ambiguous and keeps the pending marker. `_gcp_code` now also maps the `CANCELLED` name to 1. Tests cover codes 1 and 499 (no resubmission on rerun) and each definite rejection code (marker cleared, rerun allowed).
- **F3 fixed.** Per-episode `pending_objects` tracks objects belonging to a still-pending `BatchRecognize` operation. `--cleanup` skips those objects and logs a `cleanup deferred` line naming the pending BatchRecognize operation, while local temp files are still removed. An object leaves the pending set when its operation completes (`operation.result()` succeeds, including a resumed pending operation) or on a definite pre-execution rejection; a resumed run that completes the operation deletes the kept object under `--cleanup`. Tests cover an ambiguous error, an interrupt during `batch_recognize`, an `operation.result()` failure after the operation name was returned, and a resumed operation completing under `--cleanup`. The README Google Cloud section now states the deferred-cleanup rule, `retry=None`, and the definite-rejection whitelist. (`--cleanup` therefore no longer deletes the object immediately when an interrupt leaves an operation pending; the earlier round-2 interrupt test was updated to the new rule.)
- **F4 fixed.** `budget.commit(total_minutes, estimate_usd)` moved after `ClientOptions`, `SpeechClient` and `storage.Client()` construction succeeds, so a failed client setup does not consume the invocation budget. A test with a failing first `SpeechClient` construction asserts the budget stays at zero and a second run can still spend within it.
- **Tests first (RED).** On `0399ec4`, the new tests failed under `PATH="$PWD/.venv/bin:$PATH" pytest tests/test_asr_bakeoff.py -q -k 'retry_none or cancelled_and_http_499 or definite_pre_execution or cleanup_defers_object or cleanup_deletes_pending_object or client_setup_failure'` (exit 1): `test_gcp_batch_recognize_passes_retry_none_to_disable_sdk_retries` saw the sentinel `retry` default; `test_gcp_cancelled_and_http_499_are_ambiguous_and_not_resubmitted[1]` and `[499]` lacked the not-resubmitting error / cleared pending; `test_gcp_cleanup_defers_object_of_pending_operation_on_interrupt`, `..._after_ambiguous_error`, `..._when_pending_operation_polling_fails` and `..._once_resumed_operation_completes` saw objects deleted while pending; `test_gcp_client_setup_failure_does_not_commit_budget` saw `spent_usd == 0.16`.
- **After fix:** `PATH="$PWD/.venv/bin:$PATH" pytest tests/test_asr_bakeoff.py` -> `425 passed, 1 skipped in 3.65s`, exit 0.
- **Full suite after Round 3:** `env -u GOOGLE_APPLICATION_CREDENTIALS -u GCP_PROJECT_ID -u GCP_STT_LOCATION -u GCS_BUCKET PATH="$PWD/.venv/bin:$PATH" pytest` -> `6376 passed, 1 skipped in 319.90s (0:05:19)`, exit 0.
- **Gate after Round 3:** `git diff --name-only origin/main | PATH="$PWD/.venv/bin:$PATH" procoder check --paths-from -` -> exit 0; last line: `procoder gate: 6 clean, 0 unformatted, 0 unchecked, 2 out of scope, 390 hygiene finding(s) (0 blocking)`.

## Review

fa15d8a reviewer @ code-reviewer2: REJECT, verdict file reviews/20261222-asr-bakeoff-gcp-stt/reviewer-fa15d8a.json
criteria 7/7 met

1. [F1] `tools/asr_bakeoff.py:4010` — should-fix: The GCP retry can double-bill. _gcp_retry_call retries the whole `speech_client.batch_recognize(request=...)` call on any retryable status (including DEADLINE_EXCEEDED 4, ABORTED 10, INTERNAL 13, UNAVAILABLE 14, 5xx), but BatchRecognize is not idempotent: each call creates a new long-running operation, so a retry after the server accepted the first request transcribes the audio again and bills it twice. The existing _request_json guards exactly this with `ambiguous_timeout_retries` (it distinguishes a pre-send failure from a post-send one and allows at most one ambiguous re-send). Fix: do not retry batch_recognize after the request may have reached the server (retry only the upload and operation.result, which are idempotent), or add the same ambiguous-retry limit and say so in the log.
2. [F2] `tools/asr_bakeoff.py:4438` — nit: The cost guard is per entrant and estimates from the media duration, so it does not bound the whole invocation: two `gcp:` entrants (or the none and glossary arms run separately) each pass their own --gcp-max-usd check while the total can be twice the limit, and retries are not included in the estimate. Fix: document that the limit is per entrant, or sum the estimates across the gcp: entrants in the invocation before running.
3. [F3] `tools/asr_bakeoff.py:3830` — nit: About 1,000 lines were added, and parts duplicate the existing hosted entrants: fit_gcp_phrases duplicates fit_granite_keywords/fit_fish_keyterms, gcp_label duplicates granite_label/fish_label, make_gcp_phrases_fn duplicates make_granite_keywords_fn/make_fish_keyterms_fn, and _gcp_retry_call re-implements the retry/backoff policy of _request_json. Fix: factor the term-fitting and arm-label helpers into one shared function (the per-route limits can be parameters) and have the GCP retry call the shared retry policy, so the three hosted entrants stay in step.

0399ec4 reviewer @ code-reviewer: REJECT, verdict file reviews/20261222-asr-bakeoff-gcp-stt/reviewer-0399ec4.json

- **F1 (should-fix) `tools/asr_bakeoff.py:4696`:** `speech_client.batch_recognize(request=request)` omits `retry=None`. In `google-cloud-speech` V2 (`google-api-core`), omitting `retry` uses the client's default retry policy instead of disabling SDK retries, so the SDK can resubmit `BatchRecognize` underneath the pending-marker guard (exact wheel retry table unverified offline). Pass `retry=None` and assert it in the fake client test.
- **F2 (should-fix) `tools/asr_bakeoff.py:4701`:** `ambiguous = code is None or _gcp_retryable(exc)` treats gRPC `CANCELLED` (code `1`) and HTTP `499` as non-ambiguous, clearing the pending marker and allowing resubmission. Verified directly: both `code=1` and `code=499` cleared the pending record on run 1 and resubmitted on run 2 (`batch_calls=2`). Treat `1` and `499` as ambiguous; clear pending only on definite pre-execution rejections (`400`/`401`/`403`/`404` or gRPC `3`/`5`/`7`/`16`).
- **F3 (should-fix) `tools/asr_bakeoff.py:4781`:** `--cleanup` deletes every object in `uploaded` in `finally:` even when a `BatchRecognize` operation is still pending (ambiguous error, interrupt, or `operation.result()` failure after `op_name` was returned). Verified directly: both ambiguous error (`code=14`) and `operation.result()` failure deleted the uploaded FLAC (`uploads=1, deletes=1`), breaking resume and wasting the billable job. Defer deletion for objects tied to active pending operations.
- **F4 (nit) `tools/asr_bakeoff.py:4547`:** `budget.commit()` runs before `ClientOptions`/`SpeechClient`/`storage.Client` initialization; move it after client initialization succeeds.
- **F5 (info) `tools/asr_bakeoff.py:4233`:** `get_operation(request={'name': op_name})` and `gapic_operation.from_gapic(...)` match the documented APIs; runtime check against the installed wheel is unverified offline (`google-cloud-speech` not installed in this sandbox).
- **F6 (info):** F2 (`GcpBudget`) and F3 (differential check vs `fa15d8a`: Granite/Fish/GCP fit, label, and retry-delay helpers match identically) verified; `pytest tests/test_asr_bakeoff.py` passed `410 passed, 1 skipped` offline. Full suite and `procoder check` from Result were not re-run in this sandbox.

37d5914 reviewer @ code-reviewer: PASS, verdict file reviews/20261222-asr-bakeoff-gcp-stt/reviewer-37d5914.json

- **F1 (nit) `tools/asr_bakeoff.py:4652`:** `pending_objects.discard()` (also line 4749) runs right after `operation.result()` returns, before `_gcp_file_transcript()`, `parse_gcp_transcript()`, `cache.put_chunk()`, and `cache.clear_pending()`. Moving `discard()` after `cache.clear_pending()` avoids deleting the object if parsing raises unexpectedly.
- **F2 (info):** Round-2 findings F1–F4 verified fixed and tested (`batch_recognize(..., retry=None)`, definite-rejection whitelist `{3, 5, 7, 16, 400, 401, 403, 404}` keeping `CANCELLED`/1, `499`, and unknown errors pending, `pending_objects` deferring `--cleanup` until completion/resumed completion, and `budget.commit()` moved after client setup). Verified `google-cloud-speech` 2.41.0 source directly in local uv cache (`client.py:1854-1865,2021,2027-2032,3901-3908`, `transports/base.py:186`). `pytest tests/test_asr_bakeoff.py` passed `425 passed, 1 skipped` offline and `ruff check` passed cleanly; full suite (`6376 passed`) and `procoder check` (`0 blocking`) from Result were not re-run in this sandbox.
