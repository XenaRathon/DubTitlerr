# feat(tools): Fish Transcribe 2 Pro entrant for the ASR bake-off (scorecard 2026-12-21)

Status: closed 2026-12-21
Created: 2026-12-21
Type: code
Review: full
Route: none
Assigned: coder@pi OpenDesign 1214 (code-coder), reviewer: (code-reviewer2); critic: Freebuff after a reviewer pass
Reason: The office owns the bake-off; the 2026-12-21 scorecard lists Fish Transcribe 2 Pro as unrun, and its free windows end 2026-12-31 (Vercel AI Gateway) so it goes first. Homelab runs it after merge.
Owns: tools/asr_bakeoff.py, tests/test_asr_bakeoff.py, docs/asr-bakeoff/README.md (a new Fish section only), changelog.d/ (one new fragment), .procoder/todo/20261221-asr-bakeoff-fish.md
Checkout: /home/xena/work/code/DubTitlerr-fish, branch `feat/asr-bakeoff-fish`, from origin/main ba1bd74

## Description

Read `~/work/code/.team/roles/coder.md` and `AGENTS.md` first. Another entrant for `tools/asr_bakeoff.py`. The repo is public: no personal names, local paths or keys anywhere.

Fish Transcribe 2 Pro (model `transcribe-2-pro`) is a hosted speech-to-text model. Checked facts (read the pages again before you rely on them and cite them in the Result; do not build from memory):

- Fish's own API: `POST https://api.fish.audio/v1/asr`, multipart, header `model: transcribe-2-pro`. Fields include `keyterms` (up to 128 words or short phrases, each at most 50 characters and 8 words, 1024 tokens in total), `ignore_timestamps` (default true; set false for word-level `segments` of `{text, start, end}` in seconds), `tag_audio_events` (default true; disable with false), and speaker turns as inline `<|speaker:N|>` markers and a `speaker_turns` array. Recordings up to 60 minutes. Docs: https://docs.fish.audio/features/speech-to-text and https://docs.fish.audio/api-reference/endpoint/openapi-v1/speech-to-text
- OpenRouter route: model `fish-audio/transcribe-2-pro:free` on `POST https://openrouter.ai/api/v1/audio/transcriptions` (listed fields: `response_format`, `timestamp_granularities`, `diarize`, `keyterms`, `prompt`). Free-variant limits: 20 requests per minute, 1,000 per day with at least 9 credits purchased. Docs: https://openrouter.ai/fish-audio/transcribe-2-pro:free/llms.txt and https://openrouter.ai/docs/api_reference/limits
- Fish does not document per-word confidence. Whatever the response lacks must surface as unknown under the 0.4.5 contract (`confidence_source: none`), never as clean.
- The free tier is non-commercial per Fish's terms (https://fish.audio/terms/); say so in the README section.

Build:

1. **Transport.** Reuse the existing `api:` entrant's HTTP path (`run_api`, chunking, caching of finished chunks) where the endpoint is OpenAI-shaped (the OpenRouter route). If Fish's own `/v1/asr` needs a different request shape, add the smallest separate path. The entrant takes the base URL and the NAME of the environment variable holding the key (existing flags); the key is read from the environment, never printed, logged, cached or put in the report. A failed chunk is named in the report with the server's error; HTTP 429 is retried with backoff and logged, not hidden.
2. **Two arms.** (a) no key terms; (b) `keyterms` from the show's glossary names, reusing the glossary lookup and the inventory the Granite biasing path uses (`fit_granite_keywords` style fitting to the 128-term, 50-character, 8-word limits; log what was dropped). Labels carry the arm, as the Granite entrant does.
3. **Word timestamps on**, and the entrant reports whether word-level times came back.
4. **Tags.** Speaker markers and audio-event cues (`<|speaker:N|>`, `[laughter]`, bracketed emotion cues, any language) must never count as words. Strip them before WER the way the #136 stripping does; add a test that proves each tag type cannot be scored as a word. Keep the raw tagged text and the speaker turns in the report in the shape the Granite and Gemini entrants use, so #134 can use them later. Do not build a speaker metric here.
5. **Confidence.** Unknown: the report and the episode records say so explicitly.
6. **Tests.** No network and no real key: stub the HTTP seam with recorded-shape fixtures (OpenRouter shape and Fish shape if you add it). Cover key-term fitting and limits, 429 backoff, the failed-chunk report, tag stripping, the missing-confidence case, the key never appearing in any output, and the CI-only import (no heavy modules).
7. Merge origin/main into your branch before you finish.

Out of scope: running the entrant (homelab does, after the user approves the key and the audio leaving the host), any pipeline change, any default change. The changelog line goes in `changelog.d/` as a fragment, not in CHANGELOG.md.

Run the full suite with `.venv/bin` first on PATH and `procoder check`; paste the exact outcome in the Result. Commit on the branch with NO trailer of any kind and no personal names or local paths. Don't push.

## Acceptance criteria

- [x] A Fish entrant runs through the existing API transport (OpenRouter route) with a no-key-terms arm and a glossary key-terms arm, word timestamps on, and every doc claim cited in the Result.
- [x] Speaker and audio-event tags cannot reach WER text (a test per tag type); confidence is reported as unknown; the key never appears in any output (a test).
- [x] Tests need no network or key; the CI-only import loads no heavy module; the full-suite outcome and gate are pasted exactly; `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

<!-- close-gate:begin sha256=a6057c824ed1dee8e4952b2fca7f97fff4a21e4f15b46ff0090948e4fcf071f5 -->

Head: 45da7679eac41c9ccb68c6b926547e90b24048fa
Criteria sha256: ecf3bc9f68c750486e0d78d835db2a3103145c7624b9f7fa7c1a0bddbd900c2a

- reviewer: code-reviewer2; review_sha 6230345618abf1a138383dd97c65fd656c89b6a4; verdict PASS; file /home/xena/work/code/.team/reviews/20261221-asr-bakeoff-fish/reviewer-6230345.json; findings: 0 blocker, 0 should-fix, 3 nit, 0 info
- critic: critic (Freebuff); review_sha 6230345618abf1a138383dd97c65fd656c89b6a4; verdict PASS; file /home/xena/work/code/.team/reviews/20261221-asr-bakeoff-fish/critic-6230345.json; findings: 0 blocker, 0 should-fix, 1 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50921430350/job/157190881156 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50921430350/job/157190881345 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50921430350/job/157190881213 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/157191255555                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50921435913/job/157190891305 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50921435913/job/157190891205 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50921435913/job/157190890697 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50921435913/job/157190891162 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50921435913/job/157190891082 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50921435913/job/157190891350 |

<!-- close-gate:end -->

## Result

Outcome: a Fish Transcribe 2 Pro entrant (`fish:<model>`) is implemented, tested and committed on `feat/asr-bakeoff-fish` at HEAD `409de2f` (no trailer; not pushed). It uses the shared API transport on both routes: namespaced `fish:fish-audio/transcribe-2-pro:free` runs through the OpenAI-shaped OpenRouter route (`_run_chunked_api` with `run_api` flags, chunking, caching, retries), and bare `fish:transcribe-2-pro` runs through the smallest separate Fish `/v1/asr` request path (header model, `audio` multipart field, repeated `keyterms`). No network or real key was used.

1. What changed:

- `tools/asr_bakeoff.py`: added the `fish:` router/runner (`FishRun`, `run_fish`, `is_fish_name`, `fish_model`, `fish_is_direct`, `fish_label`), OpenRouter and Fish request builders, Fish/OpenRouter response parsers; `--fish-arm none|glossary` reusing the Granite glossary lookup/inventory with `fit_fish_keyterms` (128 terms, 50 chars, 8 words, forbidden chars/prefixes, case/width dedup, dropped terms counted and logged; the 1024-token total is documented in the README/code comment and reported by the server 400); word timestamps on both routes and `has_word_timestamps`/`timing_source` reporting; raw tagged text kept in the report while `strip_scoring_tags`/`normalise_words` strip `<|...|>`, `[...]`, `(...)` before WER and word parsing drops tag-only words; raw speaker turns plus Granite-shaped `episode.speakers`/`episode.chunks` and Gemini-style speaker ids on words/segments; `confidence_source: none` on the Fish report entry and every episode record, with `confidence_missing_fields` on the report entry; shared `_run_chunked_api` gained `endpoint_path`, per-episode kwargs/cache-salt and raw `speaker_turns` passthrough; `_error_text` also reads Fish `{message, code}` errors; `_multipart` accepts the Fish `audio` field name; Fish family added to the router, non-GPU/fatal-CUDA checks, verdict caveat and CLI help.
- `tests/test_asr_bakeoff.py`: 27 Fish tests plus helpers (route dispatch, arm labels, keyterm fitting/limits/drops, OpenRouter and Fish request shapes, word-timestamp reporting, raw-tag/speaker-turn preserving, per-tag WER tests for `<|speaker:N|>`, `[laughter]`, `[高兴]`, `[悲しい]`, `(laughs)`, unknown-confidence report/episode fields, 429 backoff logging, failed-chunk server error, key never in logs/report/cache for both routes, no torch/numpy/transformers on the run path, CI-only fresh-import check, CLI default/glossary validation).
- `docs/asr-bakeoff/README.md`: one new Fish section only (both routes, flags, two arms and limits, word timestamps, tags/speaker turns, unknown confidence, non-commercial free-tier terms, OpenRouter limits and upload/privacy note).
- `changelog.d/asr-bakeoff-fish.md`: one new fragment under `### Added`.

2. Evidence (all commands run from the checkout with `.venv/bin` first on PATH where noted):

- Targeted Fish tests: `PATH="$PWD/.venv/bin:$PATH" pytest tests/test_asr_bakeoff.py -k fish` -> `27 passed, 282 deselected in 0.42s`.
- All bake-off tests: `PATH="$PWD/.venv/bin:$PATH" pytest tests/test_asr_bakeoff.py` -> `309 passed in 3.48s`.
- Full suite (exact outcome): `PATH="$PWD/.venv/bin:$PATH" pytest` -> `6244 passed in 339.95s (0:05:39)`.
- Gate (exact outcome, rc 0): `PATH="$PWD/.venv/bin:$PATH" procoder check` -> `procoder gate: 4 clean, 0 unformatted, 0 unchecked, 0 out of scope, 341 hygiene finding(s) (0 blocking)`. Hygiene items are pre-existing info findings (missing test/docstrings and complexity); none blocking.
- Ruff: `PATH="$PWD/.venv/bin:$PATH" ruff check tools/asr_bakeoff.py tests/test_asr_bakeoff.py` -> `All checks passed!`; `ruff format --check` on both -> `2 files already formatted`.
- Merge origin/main: `git fetch origin && git merge origin/main` -> `Already up to date.` (origin/main `ba1bd74` already in branch).
- Diff scope: `git diff --stat origin/main...HEAD` lists only Owns files: `.procoder/todo/20261221-asr-bakeoff-fish.md`, `changelog.d/asr-bakeoff-fish.md`, `docs/asr-bakeoff/README.md`, `tests/test_asr_bakeoff.py`, `tools/asr_bakeoff.py` (5 files). The task file is included because the dispatch commit adds it; this Result is a follow-up commit.
- Commit: `409de2f feat(tools): Fish Transcribe 2 Pro entrant for the ASR bake-off`, no trailer (verified `git log --format='%h %s%n%b' -1` prints only subject and blank body).
- Doc claims re-read 2026-12-21 and cited:
  - https://docs.fish.audio/features/speech-to-text and https://docs.fish.audio/api-reference/endpoint/openapi-v1/speech-to-text: `POST https://api.fish.audio/v1/asr` multipart; model in exact lowercase header `model: transcribe-2-pro` (body model ignored); `audio` field; `ignore_timestamps=false` for word-level `segments` `{text,start,end}` and `speaker_turns`; `tag_audio_events` default true (bracketed emotion/vocal cues such as `[laughter]`/`[高兴]`), false removes them; `keyterms` up to 128 terms, each at most 50 characters and 8 words, 1024 tokens across the list, no ASCII comma, `\ < > [ ] { }`, control/invisible chars (ZWNJ/ZWJ excepted), no `style:`/`format:`/`verbatim:`/`tags:`/`language hint:`/`glossary:` prefix, repeated multipart field; up to 60 minutes; 429/5xx retry with exponential backoff (429 has no Retry-After); response fields `text,duration,segments,speaker_turns,language,language_code,request_id` with no confidence field.
  - https://openrouter.ai/fish-audio/transcribe-2-pro:free/llms.txt: model `fish-audio/transcribe-2-pro:free` on `POST https://openrouter.ai/api/v1/audio/transcriptions`; OpenAI-compatible multipart fields `model`, `response_format`, `timestamp_granularities` (`word`/`segment`), `diarize` (speaker labels on words), `keyterms` repeated `keyterms[]`, `prompt`; verbose_json response can return language/duration/segments/words/speaker labels; free variant limits 20 requests/minute and 1,000/day (50/day below the credit threshold).
  - https://openrouter.ai/docs/api_reference/limits: page read 2026-12-21 says less than 10 credits = 20 req/min, 50/day; at least 10 credits = 20 req/min, 1,000/day. Note the brief said "at least 9 credits"; the current page says 10, and the README uses the page's 10.
  - https://fish.audio/terms/: free services are licensed for internal, personal, non-commercial use; commercial use requires Paid Services. Stated in the README section.
- No real API call was made; all tests use scripted transports and the existing `_no_network` urlopen refusal fixture, with sentinel keys only.

3. Escalations: none.

Verification: full suite and gate ran in the foreground over the committed change; no push made.

### Round 2

Outcome: both reviewer findings fixed on `feat/asr-bakeoff-fish`; F1 formatted this task file so the gate is clean on all five changed files while keeping the reviewer's `## Review` section; F2 skips Fish `speaker_turns` entries with no speaker to match `granite_speaker_turns`. No push.

1. What changed:

- `tools/asr_bakeoff.py`: the `speaker_turns` passthrough now drops a turn whose `speaker` is missing, null or empty, matching `granite_speaker_turns` (which never emits a speakerless row); chunk spans still land on the episode.
- `tests/test_asr_bakeoff.py`: added `test_fish_speaker_turns_passthrough_skips_turns_without_a_speaker` (failed before the fix: `episode.speakers` contained a null-speaker row); Fish subset now 28 tests.
- `.procoder/todo/20261221-asr-bakeoff-fish.md`: formatted with `procoder format` through a temp file; reviewer's `## Review` section kept; this Round 2 added under `## Result`.

2. Evidence:

- RED before F2 fix: `PATH="$PWD/.venv/bin:$PATH" pytest tests/test_asr_bakeoff.py -k speaker_turns_passthrough_skips` -> `1 failed, 309 deselected in 0.79s` (null-speaker row reached `episode.speakers`).
- Targeted Fish tests after fix: `PATH="$PWD/.venv/bin:$PATH" pytest tests/test_asr_bakeoff.py -k fish` -> `28 passed, 282 deselected in 0.18s`.
- Ruff: `PATH="$PWD/.venv/bin:$PATH" ruff check tools/asr_bakeoff.py tests/test_asr_bakeoff.py` -> `All checks passed!`; `ruff format --check` -> `2 files already formatted`.
- Full suite (exact): `PATH="$PWD/.venv/bin:$PATH" pytest` -> `6245 passed in 348.19s (0:05:48)`.
- Gate (exact, all five changed files, exit 0): `git diff --name-only origin/main | PATH="$PWD/.venv/bin:$PATH" procoder check --paths-from -` -> `procoder gate: 5 clean, 0 unformatted, 0 unchecked, 0 out of scope, 295 hygiene finding(s) (0 blocking)`.
- Commit: no trailer, not pushed.

3. Escalations: none.

### Round 3

Outcome: all six critic findings fixed on `feat/asr-bakeoff-fish`, each code fix with a test that failed before it; criteria unchanged; no push.

1. What changed:

- `tools/asr_bakeoff.py`: the direct Fish route now requires the exact `transcribe-2-pro` model header (`FISH_DIRECT_MODELS`) and returns NOT RUN before any request for any other bare id; `run_fish` passes `timeout_s=max(API_TIMEOUT_S, 3.0 * eff_chunk)` (900 s at the 300 s default); a 400 naming `keyterms` is no longer classified as a verbose_json refusal, and `response_format` resets to `verbose_json` at every episode start; `FishRun` report entries now carry `speaker_id_scope: per-chunk`; `--api-silence-chunks` help now says `api:/fish: entrants`.
- `tests/test_asr_bakeoff.py`: added tests for the exact direct-model header (4 refused names, no request sent), the transport timeout at 300/779/1 s chunks (900/2337/180 s), a keyterms 400 leaving the next episode on verbose_json, a verbose_json fallback resetting on the next episode, and the `--help` silence-chunks wording; extended the Fish report test with `speaker_id_scope: per-chunk`.
- `docs/asr-bakeoff/README.md`: added the sentence that shared chunking splits conversations, Fish speaker ids reset per chunk, and Fish recommends whole recordings up to 60 minutes.
- `.procoder/todo/20261221-asr-bakeoff-fish.md`: reworded the original Result lines on the 1024-token total and `confidence_missing_fields` to match the code; formatted the task file; criteria untouched.

2. Evidence:

- RED before fixes (combined selection): `PATH="$PWD/.venv/bin:$PATH" pytest tests/test_asr_bakeoff.py -k "non_exact_model or keyterms_400 or response_format_resets or silence_chunks_for_fish or marks_unknown_confidence"` -> `8 failed, 312 deselected in 0.98s`. Timeout test reverted separately: `2 failed, 1 passed, 317 deselected in 0.20s` (300 s and 779 s cases failed without `timeout_s`).
- Targeted Fish tests after fixes: `PATH="$PWD/.venv/bin:$PATH" pytest tests/test_asr_bakeoff.py -k fish` -> `38 passed, 282 deselected in 0.15s`.
- Ruff: `PATH="$PWD/.venv/bin:$PATH" ruff check tools/asr_bakeoff.py tests/test_asr_bakeoff.py` -> `All checks passed!`; `ruff format --check` -> `2 files already formatted`.
- Full suite (exact): `PATH="$PWD/.venv/bin:$PATH" pytest` -> `6255 passed in 317.37s (0:05:17)`.
- Gate (exact, all five changed files, exit 0): `git diff --name-only origin/main | PATH="$PWD/.venv/bin:$PATH" procoder check --paths-from -` -> `procoder gate: 5 clean, 0 unformatted, 0 unchecked, 0 out of scope, 300 hygiene finding(s) (0 blocking)`.
- Commit: no trailer, not pushed.

3. Escalations: none.

## Review

2df6e33 reviewer @ code-reviewer2: REJECT, verdict file reviews/20261221-asr-bakeoff-fish/reviewer-2df6e33.json

- [SPEC] .procoder/todo/20261221-asr-bakeoff-fish.md:48 — the commit gate is not clean at HEAD. `procoder check` over the five changed files reports `4 clean, 1 unformatted, 0 unchecked, 0 out of scope` and exits 1, naming this task file: the Result commit 2df6e33 wrote the Result without `procoder format`, and prettier wants a blank line after "1. What changed:" (line 48) and after the bullet list (line 54). The Result's pasted gate (`4 clean, 0 unformatted ... rc 0`) is from the code commit 409de2f, before the Result existed, so it does not describe the final state. Fix: `procoder format .procoder/todo/20261221-asr-bakeoff-fish.md` and re-run the gate; the code itself needs no change.
- [NIT] tools/asr_bakeoff.py:2516 — the Fish `speaker_turns` passthrough appends a turn whose `speaker` is null, while the Granite path (`granite_speaker_turns`) drops a speakerless word and never emits such a row. A Fish response whose `speaker_turns` entry has no speaker therefore produces an `episode.speakers` row the Granite entrant never produces, for the #134 consumer. Fix: skip a turn with no speaker, as the Granite path does.

Unverified: the Fish and OpenRouter doc claims (field names, the 128/50/8 and 1024-token limits, the 20 req/min and 50/1000 per day free limits, the non-commercial terms) are taken from the Result's citations; I did not re-fetch the pages. The live routes were not exercised (no key, by design).

b7cd507 reviewer @ code-reviewer2: PASS, verdict file reviews/20261221-asr-bakeoff-fish/reviewer-b7cd507.json

Round 2 re-review. Both round 1 findings are fixed and the round 1 focus areas still hold; no new findings.

- F1 (gate): `procoder check` over the five changed files now reports `5 clean, 0 unformatted, 0 unchecked, 0 out of scope, 296 hygiene finding(s) (0 blocking)` and exits 0; the coder's `git diff --name-only origin/main | procoder check --paths-from -` reproduces it. The task file is formatted and the round 1 section is kept.
- F2 (speakerless turns): the passthrough now skips a turn whose speaker is missing, null or empty, and `test_fish_speaker_turns_passthrough_skips_turns_without_a_speaker` fails without the fix (verified by reverting the fix in a scratch copy: `assert all(turn.get("speaker") ...)` fails) and passes with it.

Re-run of the round 1 focus, unchanged code apart from the F2 fix: key never in output/cache/log (sentinel-key test, both routes), tag stripping per tag type (`<|speaker:0|>`, `<|speaker:12|>`, `[laughter]`, `[高兴]`, `[悲しい]`, `(laughs)`), unknown confidence (`confidence_source: none` + `confidence_missing_fields`), 429 backoff, key-term limits (128/50/8, forbidden chars/prefixes, dedup, drops), scope exactly the five Owns files. Full suite 6245 passed; ruff and procoder lint clean.

Unverified: the Fish and OpenRouter doc claims are taken from the Result's citations; I did not re-fetch the pages. The live routes were not exercised (no key, by design).

6230345 reviewer @ code-reviewer2: PASS, verdict file reviews/20261221-asr-bakeoff-fish/reviewer-6230345.json
criteria 3/3 met

1. [F1] `tools/asr_bakeoff.py:2418` — nit: The per-episode response_format reset also applies to the api: and moss: entrants that share _run_chunked_api. A provider that always refuses verbose_json now makes one extra failed request per episode (and logs 'verbose_json refused' per episode), where before the fallback was sticky for the whole run. Verified: with the reset, an api: run whose first verbose_json request 400s sends [verbose_json, json, verbose_json] across two episodes; without it, [verbose_json, json, json]. Fix: scope the reset to the Fish route (or reset only when the refusal was not a keyterms error), or accept the extra request and note it.
2. [F2] `tests/test_asr_bakeoff.py:4763` — nit: test_fish_timeout_covers_slow_long_chunks pins 300/779/1 s chunks but not the cases the brief names: chunk_s=None, an invalid chunk_s, and --api-silence-chunks. I verified those directly (None and silence give 900 s; an invalid chunk_s raises ValueError before any request), so the code is correct but the cases are unpinned. Fix: add a None case (expect 900 s) and a silence-chunks case to the parametrisation.
3. [F3] `tools/asr_bakeoff.py:2143` — nit: The guard is an unanchored substring test: any 400 whose body contains 'keyterms' anywhere is treated as a keyterms error, so a genuine verbose_json refusal that mentions keyterms (e.g. 'verbose_json is not supported for keyterms requests') is not downgraded and the chunk fails; conversely a keyterms 400 that does not name keyterms is treated as a verbose_json refusal and retried as json. Both directions fail loud (a chunk error, not a wrong result), so this is a robustness nit, not a correctness bug. Fix: match the provider's error code or a tighter pattern (e.g. 'keyterms[' or keyterms as a field name) instead of a bare substring.

6230345 critic @ critic (Freebuff): PASS, verdict file reviews/20261221-asr-bakeoff-fish/critic-6230345.json
criteria 3/3 met
prior findings: F1 confirmed, F2 confirmed, F3 confirmed

1. [F1] `tools/asr_bakeoff.py:2143` — nit: The guard uses an unanchored substring test, "keyterms" not in reason.casefold(), on the whole 400 reason. A real verbose_json refusal whose error text happens to mention keyterms (for example 'verbose_json is not supported with keyterms', or a provider error that echoes the request fields including keyterms[]) is raised as a plain ApiError instead of ApiVerboseRejected, so _run_chunked_api does not retry it as plain json and the chunk fails. Concrete fix: match the Fish keyterms validation signature (Fish names the parameter position, for example 'keyterms[') or pass an explicit flag from the Fish OpenRouter builder for the keyterms-error case, and add a test where a verbose_json refusal message mentions keyterms and still falls back to json.
