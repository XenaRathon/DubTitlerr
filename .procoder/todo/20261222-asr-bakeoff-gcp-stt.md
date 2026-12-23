# feat(tools): Google Cloud Speech-to-Text V2 entrant for the ASR bake-off

Status: open
Created: 2026-12-22
Type: code
Review: full
Route: none
Assigned: coder@pi OpenDesign 1214 (code-coder), reviewer: (code-reviewer2); critic: Freebuff after a reviewer pass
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
