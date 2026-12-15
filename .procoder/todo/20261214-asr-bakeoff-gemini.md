# feat(asr-bakeoff): Gemini transcription entrant, two arms, model id as a flag (#68)

Status: closed 2026-12-15
Created: 2026-12-14
Type: code
Assigned: coder@cmd-deepseek (code-coder2)
Reason: user via homelab-lead (2026-12-14): add Google's transcription models to #68; run gemini-transcribe-1 and gemini-3.5-transcribe; the key is in place on homelab as GEMINI_API_KEY.
Issue: XenaRathon/DubTitlerr#68
Owns: tools/asr_bakeoff.py (the new Gemini entrant, a shared silence-cut chunk helper, and the two API-entrant nits below), tests/test_asr_bakeoff.py (additions), docs/asr-bakeoff/README.md (a Gemini section), .procoder/todo/20261214-asr-bakeoff-gemini.md (Result only)
Checkout: /home/xena/work/code/DubTitlerr-gemini, branch `feat/asr-bakeoff-gemini`, from origin/feat/asr-bakeoff-api 11c3b6f (the OpenRouter entrant, merging to main now; the lead will merge main in)

## Description

Add a `gemini:<model>` entrant beside the `api:<model>` entrant you wrote. **Reuse its plumbing**: the urllib transport with redirects refused, backoff, Retry-After, the path-keyed per-chunk cache, not-run rows and key hygiene. Don't duplicate it; factor out what both need.

1. **Docs first:** fetch the live docs, cite them, and don't guess.
   - `ai.google.dev/gemini-api/docs/generate-content/transcribe` (ctx7 has gemini-3.5-transcribe).
   - `gemini-transcribe-1` is newer than ctx7, so read Google's live page for its request shape: `npx ctx7` first, then the live page through any web-fetch you have.
   - The request: `POST /v1beta/models/<model>:generateContent` with `generationConfig.audioTranscriptionConfig` (`word_timestamp`, `diarization`, `custom_vocabulary`, `mode`, language codes).
   - How audio is sent: inline data versus the Files API, the size limits, and the formats accepted.
   - Auth uses the `x-goog-api-key` header (never a URL query, which would land in logs). The key env var defaults to `GEMINI_API_KEY` (`--gemini-key-env`).
2. **The model is a flag:** `--models gemini:gemini-transcribe-1,gemini:gemini-3.5-transcribe`. Batch models only, not the `-live` ones.
3. **Two arms:** the docs say `custom_vocabulary` can't be combined with word timestamps or diarization.
   - `--gemini-arm timing` (a): `word_timestamp` and `diarization` on, with `mode` VERBATIM set explicitly (transcribe-1 requires it for word timestamps).
   - `--gemini-arm vocab` (b): `custom_vocabulary` = the show's glossary terms and names plus the honorifics -san, -kun, -sama, -senpai and -chan, capped at the documented limit (1000), with truncation logged. Find the glossary the way `--qwen-context` and `tools/glossary_asr_bakeoff.py` do (reuse `find_glossary` and `prompt_for`).
   - The report label carries the model and the arm.
4. **Chunking:** a shared helper that splits at the quietest gap inside a window (for example 10-14 min). That catches the eyecatch on a ~23 min episode, and later chunks are offset correctly.
   - Limits per model and arm: below 15 min for transcribe-1 with diarization; at most 30 min for 3.5 with timestamps or diarization; otherwise the documented per-request maximum. Read these limits from the docs.
   - Make the helper usable by the `api:` entrant too, behind a flag that defaults to today's behaviour.
5. **Audio format:** per the docs. Prefer 16 kHz mono FLAC where the size allows, otherwise MP3 at 64-96 kbps. Record the codec in the label, since other entrants get WAV.
6. **Speakers:** keep the per-word or per-segment speaker ids in the report rows, for the later speaker/SDH metric. Don't build the metric.
7. **Nits from the API entrant review, fix both:**
   - N1: add a same-`--out` rerun test with show-a/S01E01.mkv then show-b/S01E01.mkv, covering the episode cache.
   - N2: an auth stop after only error rows should report as ok with error rows, like the rate-limit path, not "did not load".
8. **README:** the two arms and why, the per-model chunk limits, the free-tier limits (user's figures: 30 RPM, 100k TPM, 300 RPD; marked unverified unless the docs confirm them), and a plain privacy note: the free tier may use inputs to improve Google's products.
9. **Tests**, with no network: a stub transport. Cover the request shape per arm and model, the vocabulary build and cap, the chunk planner, the speaker ids, key hygiene (the header, never the query, and no key in output or cache) and redirect refusal. Run them in a CI-only venv. **No live API call.**

## Acceptance criteria

- [x] gemini:<model> entrant with arms timing (word_timestamp+diarization, VERBATIM) and vocab (custom_vocabulary from glossary + honorifics, capped, logged), request shape cited from current/live docs for both models; key via x-goog-api-key from --gemini-key-env (default GEMINI_API_KEY), never in URL/output/cache; reuses the API entrant's transport with redirects refused.
- [x] Shared silence-gap chunker with per-model/arm limits (tests); codec and arm in the label; speaker ids kept in rows; nits N1 and N2 fixed with tests.
- [x] README Gemini section (arms, limits, privacy); tests in .venv and CI-only venv, full suite and gate pass (pasted); no live call; `git diff --stat` against the API branch lists only Owns files.

## Evidence

<!-- close-gate:begin sha256=0309279ee975c2775f9bd638b4cf5eef63c914895286194acce7dc8c33a44149 -->

Head: ff952928f2f12d849a4a6feccbd21f56aa3945a1
Criteria sha256: d776139f3f93ea29c2fef63340bcefb3a9bbfeb9b4938b953baa3390385d97f5

- reviewer: code-reviewer3; review_sha ff952928f2f12d849a4a6feccbd21f56aa3945a1; verdict PASS; file /home/xena/work/code/.team/reviews/20261214-asr-bakeoff-gemini/reviewer-ff95292.json; findings: 0 blocker, 0 should-fix, 0 nit, 1 info
- critic: critic; review_sha ff952928f2f12d849a4a6feccbd21f56aa3945a1; verdict PASS; file /home/xena/work/code/.team/reviews/20261214-asr-bakeoff-gemini/critic-ff95292.json; findings: 0 blocker, 0 should-fix, 0 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| .github/dependabot.yml          | success    | https://github.com/XenaRathon/DubTitlerr/runs/152292633731                         |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49471462301/job/152292641606 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49471462301/job/152292641710 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49471462301/job/152292641277 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/152292840957                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49471470568/job/152292658897 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49471470568/job/152292658471 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49471470568/job/152292658967 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49471470568/job/152292658760 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49471470568/job/152292658952 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49471470568/job/152292658750 |

<!-- close-gate:end -->

## Result

**Outcome: done.** Committed as da5f3e0 on `feat/asr-bakeoff-gemini` (on top of a9b6733), not pushed. No live API call was made from tests or by hand.

**What changed**

- `tools/asr_bakeoff.py`:
  - **Shared plumbing:** factored the retry/backoff/redirect/error loop into `_request_json` (used by both the OpenAI-compatible and Gemini request paths) and the auth-stop episode handling into `_api_auth_stop`; the latter now counts any prior episode row, including error rows, as a reportable run (**N2**). `_ApiCache`, `_redact`/`_error_text`, `_api_default` and `urllib_transport` are reused.
  - **Shared silence chunker:** `chunk_wav(..., min_s=...)` cuts at the centre of the quietest 0.5 s gap in each `[min_s, chunk_s]` window (fixed chunks remain the default when `min_s` is omitted); `run_api` accepts `silence_chunks` and `main` exposes `--api-silence-chunks` (default off = today's fixed chunks).
  - **Gemini entrant:** `gemini:<model>` routes before the other families; `-live` models are rejected. `run_gemini` uses `POST https://generativelanguage.googleapis.com/v1beta/models/<model>:generateContent` with `x-goog-api-key` (key read from `--gemini-key-env`, default `GEMINI_API_KEY`, never in the URL/body/output/cache). Request body: inline base64 audio in `contents[].parts[].inlineData` with `generationConfig.audioTranscriptionConfig`:
    - `--gemini-arm timing` (default, logged): `mode: VERBATIM`, `languageCodes: ["en-US"]`, `wordTimestamp: true`, `diarization: true`.
    - `--gemini-arm vocab`: `mode: VERBATIM`, `languageCodes: ["en-US"]`, `customVocabulary` from the show glossary (names, phrases, hard-fix values, stored-prompt terms via `find_glossary`/`prompt_for`) plus `-san`, `-kun`, `-sama`, `-senpai`, `-chan`, deduplicated and capped at 1000 with a `TRUNCATED` log line; no timestamps/diarization.
  - **Chunking/limits:** default window 10-14 min (`--gemini-chunk-min-s` 600 / `--gemini-chunk-max-s` 840, logged), clamped per model/arm to the documented limits: transcribe-1 timing 14:59 (below 15 min with diarization), transcribe-1 vocab 8 h, 3.5 timing 30 min, 3.5 vocab 1 h; later chunks offset by their cut time.
  - **Audio codec:** encodes 16 kHz mono FLAC first, then MP3 96 kbps, then 64 kbps, picking the first full request under the 20 MB inline cap; records the codec in the request label (`gemini:<model> (arm=..., codec=flac|mp3-96k|mp3-64k)`) and episode/codec report fields.
  - **Response/speakers:** `parse_gemini_response` parses `candidates[0].content.parts[].audioTranscription` (`speakerLabel`, `words[].word/startOffset/endOffset`), handles text-only vocab responses (counting `unaligned_words`), and keeps `speaker` on every word and part segment in the report's `words`/segments rows. `GeminiRun` adds `family: "gemini-transcribe"`, `gemini_arm`, `gemini_codec`; `print_verdict` includes Gemini in the third-party/backoff caveat.
  - **Flags:** added `--gemini-key-env`, `--gemini-arm`, `--gemini-chunk-min-s`, `--gemini-chunk-max-s`, `--glossaries`, `--api-silence-chunks`; `main` rejects `--gemini-arm vocab` without `--glossaries` and never imports `generate` for Gemini.
- `tests/test_asr_bakeoff.py`: 18 new tests: N1 same-`--out` rerun with `show-a/S01E01.mkv` then `show-b/S01E01.mkv` (chunk and episode cache); N2 auth stop after only error rows; silence-chunker quietest gap and later offsets; per-model/arm limits; API silence flag default vs enabled; Gemini timing request shape for both models; vocab request shape/glossary/honorifics; vocabulary cap + truncation log; word/segment speaker ids; multi-chunk offsets; FLAC→MP3 codec fallback; key hygiene (header not query, absent from logs/report/cache); local 302 redirect refused without target receiving the key; live-model rejection; routing/label; report fields/speakers; logged default flags.
- `docs/asr-bakeoff/README.md`: new "Running a Gemini entrant" section: both arms and why, glossary/vocab rules, inline 20 MB/codec choice, limits table, speaker rows, rate limits/retry/resume, unverified free-tier figures (30 RPM, 100k TPM, 300 RPD) and the privacy note.

**Docs read/cited (2026-12-15)**

- Gemini transcription API guide (ctx7 `/websites/ai_google_dev_gemini-api`; live pages redirect to aistudio.google.com): https://ai.google.dev/gemini-api/docs/generate-content/transcribe — `POST /v1beta/models/{model}:generateContent`; `x-goog-api-key`; `generationConfig.audioTranscriptionConfig` (`languageCodes`, `wordTimestamp`, `diarization`, `customVocabulary`, `mode: VERBATIM|SMART`); response `candidates[0].content.parts[].audioTranscription` with `speakerLabel` and `words[].word/startOffset/endOffset`; custom vocabulary up to 1,000 terms (best ~100) and incompatible with diarization/word timestamps; SMART incompatible with timestamps/diarization; diarization up to 8 speakers (3+ experimental); 1 h unary audio, 30 min when diarization or word timestamps are enabled; supported formats include `audio/flac`, `audio/mp3`, `audio/wav`.
- Gemini audio input limits: https://ai.google.dev/gemini-api/docs/audio — inline data max request size 20 MB total (text, system instructions, inline files); larger files require the Files API.
- Gemini Transcribe 1 model page (live fetch): https://docs.cloud.google.com/gemini/platform/models/gemini/transcribe-1 — `gemini-transcribe-1` batch model, `gemini-transcribe-live-1` live-only; up to 8 h transcription and word-level timestamps; up to 15 min with speaker diarization (including combined with word timestamps); force-aligned word timestamps; custom vocabulary up to 1,000; VERBATIM default, SMART incompatible with timestamps/diarization.
- Gemini 3.5 Transcribe model page (ctx7): https://ai.google.dev/gemini-api/docs/models/gemini-3.5-transcribe — unary audio up to 1 h, 30 min with speaker diarization or word-level timestamps; `gemini-3.5-transcribe-live` is Live API only.
- Pricing / data use: https://ai.google.dev/gemini-api/docs/pricing (Gemini 3.5 Transcribe free tier: "Used to improve our products: Yes"; paid: No); https://ai.google.dev/gemini-api/docs/logs-policy (unpaid-services data may be used to improve products and reviewed by humans).
- Rate limits: https://ai.google.dev/gemini-api/docs/rate-limits — RPM/TPM/RPD dimensions described; the model-specific numeric limits (homelab figure 30 RPM / 100k TPM / 300 RPD) were not exposed in the docs read, so README marks them **unverified**.

**Evidence**

- **Red first:** with the 18 tests added before implementation, `.venv/bin/python -m pytest -q tests/test_asr_bakeoff.py` gave 17 failures (N1 already passed on the existing path-keyed cache), covering the missing Gemini symbols, silence chunker kwarg, API silence flag, and N2 verdict.
- **Green (`.venv`):** `.venv/bin/python -m pytest tests/test_asr_bakeoff.py` → `114 passed in 2.59s`.
- **CI-only venv** (`uv venv --python 3.11` + `pytest pysubs2 jellyfish`; `python -c "import numpy"` → `ModuleNotFoundError: No module named 'numpy'`): importing `tools.asr_bakeoff` → `import ok; heavy modules loaded: []`; `pytest -q -rs tests/test_asr_bakeoff.py` → `111 passed, 3 skipped in 2.41s` (the 3 pre-existing skips: 2 faster_whisper, 1 numpy).
- **Full suite** (`.venv/bin` first on PATH): `.venv/bin/python -m pytest -p no:cacheprovider -o addopts="" -q` → `5416 passed in 304.84s`.
- **Gate** (`.venv/bin` first on PATH): `procoder check tools/asr_bakeoff.py tests/test_asr_bakeoff.py docs/asr-bakeoff/README.md` → `procoder gate: 3 clean, 0 unformatted, 0 unchecked, 0 out of scope, 124 hygiene finding(s) (0 blocking)`; `procoder lint` → `0 finding(s) (0 blocking)`.
- `git diff --stat origin/main...HEAD` lists only `tools/asr_bakeoff.py`, `tests/test_asr_bakeoff.py`, `docs/asr-bakeoff/README.md` and this task file (all in Owns). No live API call was made.

### Round 4 (2026-12-15)

**Outcome: done.** Committed as a7d4c25 on `feat/asr-bakeoff-gemini`, not pushed. No live API call was made.

**What changed**

- `tools/asr_bakeoff.py`:
  - **K1 finishReason:** `parse_gemini_response` reads `finishReason` on every candidate and accepts only `STOP`. `MAX_TOKENS`, `CONTINUATION`, `SAFETY`, `RECITATION`, `OTHER` or a missing value raises `ApiIncompleteResponse` (an `ApiError` naming the reason); `run_gemini` skips the cache entirely for that episode, so a rerun retries the chunk.
  - **K2 timeout and re-sends:** added `GEMINI_TIMEOUT_S_DEFAULT = 600.0` and `--gemini-timeout-s` (logged default), threaded through `run_entrant` to `run_gemini` and the shared `_request_json`. Sized at 600 s for a 15-30 min audio chunk: comfortably above the 180 s sized for the OpenAI-compatible endpoint, leaving headroom over upload plus batch transcription of a 30-min chunk without letting a wedged socket run for hours. `_request_json` now takes `timeout` and `ambiguous_timeout_retries`; with the latter set to 1 (Gemini), a read `TimeoutError` after upload is re-sent at most once and logged at `WARNING` as a possible double charge, while connection errors before bytes are sent keep the normal retry count.
  - **I1 chunk offsets:** `_ApiCache` chunk records now store `start` and `end` offsets; `get_chunk` treats a missing or mismatched offset as a miss. Both `run_api` and `run_gemini` compute each chunk's end from its wav frame count (`_chunk_end_s`).
- `tests/test_asr_bakeoff.py`: 16 new test cases (11 test functions, one parametrized over 6 finishReason values: each rejected reason, multi-candidate check, rerun retry; timeout default/flag/CLI wiring, one re-send with WARNING, timeout-then-STOP success, connection-error retries; API and Gemini offset recording and a changed-silence-plan cache miss), plus `finishReason: "STOP"` added to existing Gemini fixtures.
- `docs/asr-bakeoff/README.md`: added a "Completeness and timeouts" bullet covering finishReason, `--gemini-timeout-s`, one ambiguous re-send and offset-checked cache records.

**Evidence**

- **Red first:** the new tests failed before implementation (missing finishReason checks, timeout/re-send behavior, missing `GEMINI_TIMEOUT_S_DEFAULT`, and missing cache offsets).
- **Green:** `.venv/bin/python -m pytest tests/test_asr_bakeoff.py` → `156 passed in 2.61s`.
- **CI-only venv import** (Python 3.11, only pytest/pysubs2/jellyfish; no numpy): `import ok; heavy modules loaded: []`; `tests/test_asr_bakeoff.py` → `153 passed, 3 skipped` (the 3 pre-existing skips: 2 faster_whisper, 1 numpy).
- **Full suite** (`.venv/bin` first on PATH): `.venv/bin/python -m pytest -p no:cacheprovider -o addopts="" -q` → `5473 passed in 310.36s (0:05:10)`.
- **Gate** (`.venv/bin` first on PATH): `procoder check tools/asr_bakeoff.py tests/test_asr_bakeoff.py docs/asr-bakeoff/README.md .procoder/todo/20261214-asr-bakeoff-gemini.md` → `procoder gate: 4 clean, 0 unformatted, 0 unchecked, 0 out of scope, 154 hygiene finding(s) (0 blocking)`.
- `git diff --stat` touches only `tools/asr_bakeoff.py`, `tests/test_asr_bakeoff.py`, `docs/asr-bakeoff/README.md` and this task file (all in Owns).

### Round 5 (2026-12-15)

**Outcome: done.** Committed as 629607c on `feat/asr-bakeoff-gemini`, not pushed. No live API call was made.

**What changed**

- `tools/asr_bakeoff.py`:
  - **K3 post-upload drops:** `_request_json` now treats `URLError` (DNS, connect refused, connect timeout) as pre-send and keeps the normal `API_MAX_RETRIES` retries; any other `OSError` (including `TimeoutError`, `RemoteDisconnected`, `ConnectionResetError`) is ambiguous and shares the single re-send budget with the `WARNING` about a possible double charge. The default budget is 1 for the shared transport, so both `api:` and `gemini:` paid requests stop after one re-send.
  - **I2 legacy fixed caches:** `_ApiCache` takes `allow_legacy_offsets` (true only for fixed-mode `run_api`, false for silence mode and Gemini). An offset-less chunk record is a hit only in fixed mode; silence and Gemini records still require matching start/end offsets.
  - **I3 early stop:** on `ApiIncompleteResponse` (any non-STOP finishReason), `run_gemini` records the reason/episode/chunk on the run (`run.incomplete`), stops all further chunks and episodes (later episodes get `not-run:` rows), leaves finished chunks cached, and `main` prints the STOPPED message to stderr and exits 1.
- `tests/test_asr_bakeoff.py`: new Round 5 tests: URLError causes keep 6 requests (DNS, connect refused, connect timeout); post-upload `RemoteDisconnected` / `ConnectionResetError` / `TimeoutError` share the single re-send (2 requests, WARNING); timeout then drop uses only the one budget; drop then STOP succeeds in 2; API post-upload drop is 2 not 6; offset-less fixed record hits, offset-less silence and Gemini records miss; incomplete response stops after one request at the bad chunk, keeps the earlier chunk cached, marks later episodes not-run; CLI exits non-zero naming reason, episode and chunk and still writes the report.
- `docs/asr-bakeoff/README.md`: updated the completeness/timeouts bullet for post-upload drops, legacy fixed records and early stop.

**Evidence**

- **Red first:** the new Round 5 tests failed before implementation (post-upload OSError retried 5 times, offset-less fixed record missed, incomplete response continued to the next episode, main returned 0).
- **Green:** `.venv/bin/python -m pytest tests/test_asr_bakeoff.py` → `169 passed in 2.64s`.
- **CI-only venv import** (Python 3.11, only pytest/pysubs2/jellyfish; no numpy): `import ok; heavy modules loaded: []`; `tests/test_asr_bakeoff.py` → `166 passed, 3 skipped` (the 3 pre-existing skips: 2 faster_whisper, 1 numpy).
- **Full suite** (`.venv/bin` first on PATH): `.venv/bin/python -m pytest -p no:cacheprovider -o addopts="" -q` → `5486 passed in 319.17s (0:05:19)`.
- **Gate** (`.venv/bin` first on PATH): `procoder check tools/asr_bakeoff.py tests/test_asr_bakeoff.py docs/asr-bakeoff/README.md .procoder/todo/20261214-asr-bakeoff-gemini.md` → `procoder gate: 4 clean, 0 unformatted, 0 unchecked, 0 out of scope, 165 hygiene finding(s) (0 blocking)`.
- `git diff --stat` touches only `tools/asr_bakeoff.py`, `tests/test_asr_bakeoff.py`, `docs/asr-bakeoff/README.md` and this task file (all in Owns).

## Review

7c0177a reviewer @ code-reviewer2: REJECT, verdict file reviews/20261214-asr-bakeoff-gemini/reviewer-7c0177a.json

Checked: HEAD is 7c0177a (matches REVIEW_SHA); criteria hash matches; `git diff --stat origin/main...HEAD` lists only the four Owns files. Verified the cited Google docs via ctx7/live pages: the `POST /v1beta/models/<model>:generateContent`, `x-goog-api-key`, `inlineData`, `generationConfig.audioTranscriptionConfig` (`languageCodes`, `wordTimestamp`, `customVocabulary`, `diarization`, `mode: VERBATIM`) request fields and the `candidates[0].content.parts[].audioTranscription` response shape match; limits per model/arm match the docs (`gemini-transcribe-1` timing 14:59 below the 15-minute diarization limit, vocab 8 h; `gemini-3.5-transcribe` timing 30 min, vocab 1 h; 20 MB inline cap). The key is only in `x-goog-api-key` (no query/URL/body/log/cache), redirects use the shared no-redirect `urllib_transport`, and the api-entrant tests pass unchanged refactor-wise except the intended N2 change. `.venv/bin/python -m pytest tests/test_asr_bakeoff.py` passed; a fresh Python 3.11 CI-only venv (pytest, pysubs2, jellyfish; no numpy) passed with 3 pre-existing skips and `import tools.asr_bakeoff` loads no numpy/torch/transformers/faster_whisper.

- **F1 [should-fix] `tools/asr_bakeoff.py:1478` (with `:1515`) does not include `silence_chunks` in the API cache key.** `run_api` passes only `(out_path, name, base, chunk_s)` to `_ApiCache`, while `silence_chunks=True` changes the chunk boundaries to `[0.8*chunk_s, chunk_s]` quietest-gap cuts. A fixed-chunk run and a `--api-silence-chunks` run against the same `--out` share `base`/`chunk_s`/input-key records, so the silence run resumes fixed chunks and their fixed offsets. Reproduced with 23 s audio, `chunk_s=14`: run 1 fixed caches two chunks at offsets `0.0, 14.0`; run 2 with `silence_chunks=True` logged `mode=silence`, made 0 requests, and returned `[0.0, 14.0]` from the cache instead of cutting at the quiet gap. Include the chunking mode in the cache key (e.g. `base + "|silence"` when enabled, preserving old fixed-chunk keys), and add a same-`--out` resume test covering the flag.
- **F2 [nit] `tools/asr_bakeoff.py:1778-1785` vocabulary extraction has two edge gaps.** The prompt parser splits everything after `Spell names correctly:` on commas and only strips a trailing period, so the repo's `glossaries/One Pace.json` prompt (`... Straw Hat. Attack names: Gum-Gum Pistol.`) yields the junk term `"Straw Hat. Attack names: Gum-Gum Pistol"`. Also the honorifics are appended after glossary terms and then `terms[:max_terms]` cuts from the end: a 1205-term glossary keeps 1000 names and drops all five honorifics (`-san`, `-kun`, `-sama`, `-senpai`, `-chan`). Parse the prompt sentence only and add/reserve the honorifics before the cap (or cap glossary terms to `max_terms - len(honorifics)`).
- **F3 [nit] `tools/asr_bakeoff.py:1728` / `:2159-2194`: per-segment speaker ids stay in the internal `run.segments` and never reach the report.** `run_entrant` serializes `entry["words"]` and `entry["texts"]` (segment text strings) plus per-episode segment counts, not the segment dicts. For the normal timing arm the per-word speaker is copied onto `entry["words"]`, but a response part that carries `speakerLabel` with no timed words (or a later segment-level speaker metric) loses the speaker label in the saved report. Serialize the speaker-bearing segments (or copy the speaker onto the episode/segment rows) in the report.

**Round 2 (reviewer 7c0177a)** — fixes committed as 37e1d21, then `origin/main` (qwen-context, cad9e7a) merged as 160874a; not pushed.

**Fixes**

- **F1 cache key:** `run_api` now builds the `_ApiCache` base as `<base>|chunking=fixed` or `<base>|chunking=silence|min=<0.8*chunk_s>|max=<chunk_s>`; `run_gemini` uses `<url>|arm=<arm>|chunking=silence|min=<min>|max=<max>`. `_ApiCache`'s docstring records the chunking mode/window in the key. Added `test_api_silence_run_does_not_reuse_fixed_chunk_cache` (23 s audio, chunk_s=14, same `--out`: fixed run then silence run makes 2 requests and uses silence offsets instead of cached 14.0) and `test_gemini_cache_key_records_silence_mode_and_window`.
- **F2 prompt parser + honorifics:** `_gemini_prompt_terms` now splits after `Spell names correctly:` at sentence boundaries (`[.!?;]`/newlines) as well as commas and strips a leading `label:` segment, so `One Pace.json` yields `Straw Hat` and `Gum-Gum Pistol` with no junk term. The five honorifics are reserved before the cap (glossary budget = `max_terms - 5`, honorifics appended) and `info` reports `dropped`/`dropped_sample`; the truncation log now names the drop count and first dropped terms. Tests: `test_gemini_vocabulary_parses_one_pace_prompt_into_clean_terms` and extended `test_gemini_vocabulary_caps_at_1000_and_logs_truncation` (1200 names → 1000 terms including all five honorifics; logs `dropped 205` and `Name995`).
- **F3 speakers in report:** `parse_gemini_response` now creates a speaker-bearing segment for a part with `speakerLabel`+text but no timed words, and `timing` counts only timed segments; `run_entrant` serializes `entry["segment_rows"] = run.segments` for Gemini entries. Added `test_gemini_speaker_only_part_keeps_speaker_in_saved_report`, checking both `spk_1` (text-only part) and `spk_2` survive in `json.dumps(entry)`.
- **Qwen context merge:** fetched `origin/main` (`cad9e7a`, PR #121 qwen-context) and merged it. Resolved the conflict in `tools/asr_bakeoff.py`'s `main()` by keeping both the Qwen context resolution (`--qwen-context`, `--glossaries`, `qwen_context_for`) and the Gemini validation/dispatch, merging the duplicate `--glossaries` flag into one shared option and keeping the whisper `import generate` guard excluding both `api:` and `gemini:`.

**Evidence**

- **Red first:** before the fixes, the 5 new regression tests failed (`test_api_silence_run_does_not_reuse_fixed_chunk_cache`, `test_gemini_cache_key_records_silence_mode_and_window`, the two vocabulary tests, and `test_gemini_speaker_only_part_keeps_speaker_in_saved_report`).
- **Green:** `.venv/bin/python -m pytest tests/test_asr_bakeoff.py` → `138 passed in 2.54s` after the Qwen merge (both feature suites together).
- **CI-only venv:** numpy absent; `import tools.asr_bakeoff` → `import ok; heavy modules loaded: []`; `pytest -q -rs tests/test_asr_bakeoff.py` → `135 passed, 3 skipped in 2.42s` (the 3 pre-existing skips: 2 faster_whisper, 1 numpy).
- **Full suite** (`.venv/bin` first on PATH): `.venv/bin/python -m pytest -p no:cacheprovider -o addopts="" -q` → `5455 passed in 306.82s`.
- **Gate** (`.venv/bin` first on PATH): `procoder check tools/asr_bakeoff.py tests/test_asr_bakeoff.py docs/asr-bakeoff/README.md` → `procoder gate: 3 clean, 0 unformatted, 0 unchecked, 0 out of scope, 142 hygiene finding(s) (0 blocking)`; `procoder lint` → `0 finding(s) (0 blocking)`.
- `git diff --stat origin/main...HEAD` lists only `tools/asr_bakeoff.py`, `tests/test_asr_bakeoff.py`, `docs/asr-bakeoff/README.md` and this task file (all in Owns). No live API call was made.

77cbc55 reviewer @ code-reviewer3: REJECT, verdict file reviews/20261214-asr-bakeoff-gemini/reviewer-77cbc55.json

Checked: HEAD is 77cbc55 (matches REVIEW_SHA); criteria hash matches; `git diff --stat origin/main...HEAD` lists only the four Owns files. F1's regression test now separates fixed and silence chunks; F2's One Pace prompt test and 1200-term honorific cap pass; F3's speaker-only part is in `segment_rows` and the saved report; the Qwen/Gemini/API dry paths pass from `main()` and `--help` lists the shared `--glossaries` plus both entrant groups; the CI-only Python 3.11 venv imports `tools.asr_bakeoff` with no numpy/torch/transformers/faster_whisper and runs 135 passed, 3 skipped. `.venv` runs 138 passed; lint is clean.

- **P1 [should-fix] `tools/asr_bakeoff.py:1588`**: the F1 fix builds a fixed-mode cache base as `<base>|chunking=fixed`. Caches written before this change store the old `<base>` value, so an existing fixed-chunk `--out` cache no longer matches and a fixed rerun re-sends every chunk and episode instead of resuming. The prior review explicitly asked to preserve old fixed-chunk keys; use the old base for fixed mode (or migrate old records) and keep the silence-mode suffix only for silence runs.

### Round 3 (2026-12-15)

**P1 fixed:** fixed mode now passes the plain `base` to `_ApiCache` — byte-identical to origin/main's `_ApiCache(out_path, name, base, chunk_s)` — so existing paid-API caches resume with zero requests. Only `silence_chunks=True` appends `|chunking=silence|min=<0.8*chunk_s>|max=<chunk_s>`. The Gemini entrant is new (no pre-existing caches to preserve), so its key stays as round 2 made it (`<url>|arm=<arm>|chunking=silence|min=<min>|max=<max>`).

**What changed**

- `tools/asr_bakeoff.py`: `run_api` cache base is `base` for fixed mode and `f"{base}|chunking=silence|min={silence_min_s:g}|max={chunk_s:g}"` for silence mode (`chunk_mode` removed). `run_gemini` unchanged.
- `tests/test_asr_bakeoff.py`:
  - `test_api_fixed_rerun_reuses_a_pre_change_cache_record` — hand-writes an origin/main-format episode cache record (`base` = plain `API_BASE_DEFAULT`) and runs a fixed rerun with a no-reply transport; asserts zero requests, cached words, and `resumed`.
  - `test_api_silence_run_does_not_reuse_a_pre_change_cache_record` — same pre-change record; a silence run still makes 2 requests and returns silence-cut offsets.
  - `test_api_silence_run_does_not_reuse_fixed_chunk_cache` (round 2 F1 test) — fixed-base assertion updated from `chunking=fixed` to plain `API_BASE_DEFAULT` (and no `chunking=fixed`); silence-suffix and offset assertions unchanged.

**Evidence**

- **Red before fix:** `test_api_fixed_rerun_reuses_a_pre_change_cache_record` failed (1 request sent, `t.calls` non-empty) and `test_api_silence_run_does_not_reuse_fixed_chunk_cache` failed on the old `chunking=fixed` assertion; the pre-change silence test passed.
- **Green:** `.venv/bin/python -m pytest tests/test_asr_bakeoff.py` → `140 passed in 2.93s`.
- **Full suite** (`.venv/bin` first on PATH): `.venv/bin/python -m pytest -p no:cacheprovider -o addopts="" -q` → `5457 passed in 299.90s (0:04:59)`.
- **Gate** (`.venv/bin` first on PATH): `procoder check tools/asr_bakeoff.py tests/test_asr_bakeoff.py .procoder/todo/20261214-asr-bakeoff-gemini.md` → `procoder gate: 3 clean, 0 unformatted, 0 unchecked, 0 out of scope, 144 hygiene finding(s) (0 blocking)`.
- `git diff --stat origin/main...HEAD` lists only the Owns files. No live API call was made.

### Round 3 (reviewer 5e7d7dd)

5e7d7dd reviewer @ code-reviewer2: PASS, verdict file reviews/20261214-asr-bakeoff-gemini/reviewer-5e7d7dd.json

Checked: HEAD is `5e7d7dd...` (matches REVIEW_SHA), tree clean, criteria hash matches; `git diff --stat origin/main...HEAD` lists only the four Owns files. `run_api` now uses the plain `base` for fixed chunks, the same `_ApiCache(out_path, name, base, chunk_s)` call as origin/main; only `silence_chunks=True` appends `|chunking=silence|min=<0.8*chunk_s>|max=<chunk_s>`. The pre-change cache test hand-writes an origin/main-format episode record and resumes with zero transport calls; the pre-change silence test makes the two expected requests and returns silence offsets, so fixed and silence records do not cross-reuse. The round 2 fixes still hold: the One Pace prompt parses to `Straw Hat` and `Gum-Gum Pistol`, the 1200-term vocabulary keeps all five honorifics within the 1000 cap, and the speaker-only part remains in `segment_rows`; the Qwen context/Gemini/API shared `--glossaries` path is intact. `.venv/bin/python -m pytest -q -o addopts= tests/test_asr_bakeoff.py` → `140 passed`; full suite with `.venv/bin` first on PATH → `5457 passed in 299.38s (0:04:59)`; a light-import check loads none of numpy/torch/transformers/faster_whisper/demucs, matching the coder's CI-only import result. No findings; no live API call made.

7ca960a critic @ critic: REJECT, verdict file reviews/20261214-asr-bakeoff-gemini/critic-7ca960a.json

Checked: HEAD is 7ca960a (matches REVIEW_SHA); the criteria hash matches. I probed these with scratch stub-transport tests against a copy of HEAD; no network was used.

- The key goes only in the `x-goog-api-key` header and is redacted from logs and errors.
- Redirects are refused, and a 200 that carries an `error` is not cached.
- A failed chunk raises before `put_chunk`, so an episode that errors partway keeps its earlier chunks, and the rerun re-requests only the failed chunk onward.

- [should-fix] K1 `tools/asr_bakeoff.py:1790` (`parse_gemini_response`) and `:2164` (`put_chunk`): `finishReason` is never read, so a truncated or blocked chunk is scored as complete and cached for good.
  - Gemini's docs (generate-content/long-decode, via ctx7 `/websites/ai_google_dev_gemini-api`) say a non-streaming REST `generateContent` call stops at 32,768 output tokens. It ends with `finish_reason` `CONTINUATION` or `MAX_TOKENS`, with truncated output and a continuation token. A 10-14 min word-timestamp chunk is a plausible size for that, though I haven't measured it.
  - Probe, one-chunk episode with `--out`: a `MAX_TOKENS` or `CONTINUATION` response gives `run.ok`, no episode error, a cached chunk, and a rerun that resumes with 0 requests. The truncated text is scored as the whole chunk, and no rerun can fix it without deleting the cache.
  - A `SAFETY` candidate with empty parts is cached as an empty chunk: that episode reads `empty-transcript` and stays so on every rerun (0 requests). In a multi-chunk episode it would be a silent hole scored as complete.
  - Fix: accept a chunk only when `finishReason` is `STOP` (or absent, if the docs allow that for transcription). Otherwise raise an `ApiError` naming the reason, so nothing is cached and the episode reports an error. Following the continuation token is optional; failing loudly is the requirement. Add tests for MAX_TOKENS, CONTINUATION and SAFETY.
- [should-fix] K2 `tools/asr_bakeoff.py:1397` (`_request_json`) and `:1249`: a socket timeout re-sends the whole paid request.
  - The shared loop treats `TimeoutError`/`OSError` like a 503. My probe with a transport that always times out sent the same chunk 6 times (1 + `API_MAX_RETRIES` 5).
  - A read timeout after the upload is ambiguous: Google may have transcribed and billed the chunk. And `API_TIMEOUT_S = 180` was sized for the OpenAI-compatible endpoint ("the upstream one is 60 s"), not for a 14-30 min Gemini transcription. So a slow model can turn every chunk into up to 6 billed requests. That's unverified against Gemini's latency and billing, but the repo already treats a post-send failure as not safely re-sendable (`repair.py` `not_sent`, #115).
  - Fix: give Gemini a longer, flag-set timeout, and retry a read timeout after the body was sent at most once (or not at all), logging it as a possible double charge. 429 and 5xx retries can stay.
- [info] I1: the chunk cache is keyed by chunk index. If a later run's silence plan differs (for example, a different ffmpeg extraction), cached chunks keep their old offsets beside new chunks. That's unlikely with the same tools; recording each chunk's offset and duration in the record and checking them on resume would close it.

5440058 critic @ critic: REJECT, verdict file reviews/20261214-asr-bakeoff-gemini/critic-5440058.json

Checked: HEAD is 5440058 (matches REVIEW_SHA); the criteria hash matches. Full suite with `.venv/bin` first on PATH: `5473 passed in 302.68s (0:05:02)`. I reran my round-3 probes with stub transports against a copy of HEAD; no network was used.

- **Prior K1 is fixed.**
  - `MAX_TOKENS`, `CONTINUATION`, `SAFETY` and a missing `finishReason` each give `chunk 0: Gemini finishReason <reason>: chunk is incomplete`. The rerun re-sends that chunk (1 request), so nothing was cached; `STOP` caches, and its rerun sends 0.
  - `parse_gemini_response` checks every candidate, not just the first.
- **Prior I1 is fixed.** Chunk records carry `start`/`end`, and `get_chunk` misses on any difference.
- **Rounds 1-3 still hold.** The fixed-mode `api:` cache base is `base`, the same string origin/main builds (origin/main `_ApiCache(out_path, name, base, chunk_s)`; HEAD `cache_base = ... if silence_chunks else base`). The key is still header-only and redacted in the new WARNING and incomplete-response messages.
- **Prior K2 is only partly fixed.** The Gemini timeout is now its own (600 s, `--gemini-timeout-s`), and a `TimeoutError` gets exactly one re-send with a WARNING (2 requests). But:
- [should-fix] K3 `tools/asr_bakeoff.py:1430`: a connection dropped after the upload is classed as "a connection error before bytes are sent" and re-sent 5 more times.
  - I ran `urllib_transport` against a local server that reads the whole body and then fails:
    - a slow reply raises `TimeoutError`;
    - a close raises `http.client.RemoteDisconnected`;
    - a reset raises `ConnectionResetError`.
  - The last two are raw `OSError`s, not `URLError`.
  - A refused connection (truly before send) raises `URLError`, because urllib wraps send-phase errors in `URLError` and lets `getresponse()` errors through raw.
  - Through `run_gemini`, `RemoteDisconnected` and `ConnectionResetError` each sent 6 requests, while `TimeoutError` sent 2.
  - A front end or NAT dropping the connection while Gemini transcribes is exactly the ambiguous, possibly billed case K2 was about. The docstring's "ConnectionError = before send" is wrong for these.
  - Fix (a few lines): in `_request_json`, treat `urllib.error.URLError` as pre-send (normal retries), and any other `OSError` (`TimeoutError`, `RemoteDisconnected`, `ConnectionResetError`, `BrokenPipeError` after upload) as ambiguous, sharing the one-re-send budget and the WARNING. Add tests for `RemoteDisconnected` and `ConnectionResetError`.
- [info] I2: chunk records written by origin/main's code have no `start`/`end`, so `get_chunk` treats them as misses. My probe (main-format records, interrupted second episode) sent 2 requests where 1 was expected. Finished episodes still resume from their episode records, so the cost is only the landed chunks of episodes a quota stop cut off. In fixed mode the offsets are deterministic, so a record without offsets could be accepted there.
- [info] I3: a deterministic `MAX_TOKENS` (chunks too long for the output cap) fails each episode after paying for its first chunk, and every rerun pays again. Stopping the run after the first incomplete response, like the rate-limit stop, would cap that.

### Round 4 (reviewer 5440058)

5440058 reviewer @ code-reviewer2: REJECT, verdict file reviews/20261214-asr-bakeoff-gemini/reviewer-5440058.json

Reviewed the briefed commit `5440058` (HEAD matched at review start; subsequent uncommitted working-tree edits appeared during the review and are not part of this verdict).

- **F1 should-fix — `tools/asr_bakeoff.py:1430`: post-upload `OSError` drops are still retried as before-send connection errors.** `_request_json` only treats `TimeoutError` as ambiguous; `http.client.RemoteDisconnected`, `ConnectionResetError` and `BrokenPipeError` are raw `OSError`s, so the `except OSError` path falls through to the normal `API_MAX_RETRIES` loop. A dropped connection while Gemini is transcribing is the same possibly-billed ambiguity as a read timeout; with the current code it can send the chunk 6 times instead of at most 2. `URLError` is the pre-send class (DNS/connect refused); catch `URLError` as pre-send and route every other `OSError`/`TimeoutError` through the shared one-re-send budget and WARNING.
- **F2 should-fix — `tools/asr_bakeoff.py:1559`: legacy fixed-mode chunk records are now cache misses.** Origin/main's `_ApiCache.put_chunk` records have no `start`/`end`; `get_chunk` returns `None` whenever either is missing, so a partial paid cache from an interrupted episode makes `run_api` re-send every already-cached chunk. Reproduced with an origin/main-format `kind: "chunk"` record (index 0, no offsets): a fixed rerun with a no-reply transport made one request instead of resuming. Accept offset-less records in fixed mode (where offsets are deterministic), while keeping offset mismatches and silence-plan changes as misses.
- **F3 info — `tools/asr_bakeoff.py:2240`: a deterministic incomplete response still lets the run continue.** `ApiIncompleteResponse` sets `cacheable = False` but does not stop the episode loop; with several videos and a deterministic `MAX_TOKENS`, each episode pays for at least its first chunk and every rerun pays again. Stopping the run after the first incomplete response (as the rate-limit path does) would cap the spend.

K1 holds: `parse_gemini_response` requires every candidate's `finishReason == "STOP"`; `MAX_TOKENS`, `CONTINUATION`, `SAFETY`, `RECITATION`, `OTHER` and missing values raise `ApiIncompleteResponse`, cache no chunk/episode, and are re-requested on rerun. K2's Gemini timeout (`600 s`, `--gemini-timeout-s`) and single ambiguous `TimeoutError` re-send with a WARNING work; pre-send `ConnectionRefusedError` retries remain. New chunk records carry offsets and mismatches miss; rounds 1-3 still hold, including the plain fixed-mode `api:` cache base matching origin/main and key redaction in logs/errors. Targeted tests: `156 passed`; full suite with `.venv/bin` first on PATH: `5473 passed in 312.63s (0:05:12)`. No live API call was made.

bd5fec2 critic @ critic: PASS, verdict file reviews/20261214-asr-bakeoff-gemini/critic-bd5fec2.json

Checked: HEAD is bd5fec2 (matches REVIEW_SHA); the criteria hash matches. Full suite with `.venv/bin` first on PATH: `5486 passed in 307.29s (0:05:07)`. I counted requests myself with a scripted stub transport against a copy of HEAD; no network was used.

- **K3 is fixed.** Gemini requests per chunk:

  | Failure                                | Requests           | WARNING lines |
  | -------------------------------------- | ------------------ | ------------- |
  | `URLError` (pre-send)                  | 6 (normal retries) | 0             |
  | `TimeoutError`                         | 2                  | 1             |
  | `RemoteDisconnected`                   | 2                  | 1             |
  | `ConnectionResetError`                 | 2                  | 1             |
  | `BrokenPipeError`                      | 2                  | 1             |
  | timeout then reset (one shared budget) | 2                  | 1             |
  | reset then STOP (succeeds)             | 2                  | 1             |

  The `api:` entrant now gets the same cap (`URLError` 6, `RemoteDisconnected` 2), because the default became 1. That's a sensible tightening. No output line contained the key.

- **I3 is fixed.** Three episodes, two 1-second chunks each, with episode B's chunk 1 returning `MAX_TOKENS`: 4 requests. A is ok; B gets `chunk 1: Gemini finishReason MAX_TOKENS`; C gets `not-run: incomplete response at B.mkv chunk 1`; and `run.incomplete` names the reason, episode and chunk. The rerun sent exactly 3 requests (B's chunk 1 and C's two), with A resumed and B's chunk 0 reused from the cache. `main` returns 1 and prints `STOPPED:` (round-5 test).
- **I2 is fixed.** With offset-less chunk records (origin/main's shape), a fixed-mode `api:` rerun sent 0 requests and a silence-mode rerun sent 2. Gemini caches are built without `allow_legacy_offsets` (default False; round-5 test).
- **Rounds 1-4 still hold.**
  - The fixed-mode cache base is still plain `base`, as origin/main builds it (origin/main `_ApiCache(out_path, name, base, chunk_s)`).
  - Only STOP is accepted, on every candidate.
  - The Gemini timeout is its own (600 s, `--gemini-timeout-s`).
  - The key stays in the `x-goog-api-key` header only.

### Round 5 (reviewer bd5fec2)

bd5fec2 reviewer @ code-reviewer2: PASS, verdict file reviews/20261214-asr-bakeoff-gemini/reviewer-bd5fec2.json

Checked: HEAD is `bd5fec20c67d1a9fcf42585a57ed1ca89969c967` (matches REVIEW_SHA), tree clean at review start, criteria hash matches. Independent counting-stub probe: pre-send `URLError` sends 6 requests (normal `API_MAX_RETRIES`), while post-upload `RemoteDisconnected` and `ConnectionResetError` each send exactly 2 with one WARNING (shared single budget), and a timeout-then-reset sequence also uses 2. Offset-less chunk records hit in fixed `api:` mode (0 requests), miss in silence mode (1 request), and Gemini cache construction disables legacy offsets. A `MAX_TOKENS` response stops after the bad chunk (2 requests for ep1/ep2), keeps the finished chunk cached, sets `run.incomplete` naming reason, episode and chunk, and `main` returns non-zero with the STOPPED message. K1 STOP-only and all-candidate checking, K2 Gemini's own 600 s timeout/flag, rounds 1-4 (including the plain fixed-mode cache base matching origin/main and no key in logs/report/cache) remain intact. Targeted tests: `169 passed`; full suite with `.venv/bin` first on PATH: `5486 passed in 316.22s (0:05:16)`. No findings; no live API call made.

ff95292 critic @ critic: PASS, verdict file reviews/20261214-asr-bakeoff-gemini/critic-ff95292.json

Narrow merge re-check. HEAD is ff95292 and the criteria hash matches.

- `git diff bd5fec2 ff95292 -- tools/asr_bakeoff.py tests/test_asr_bakeoff.py` is empty.
- Outside the README and CHANGELOG, the merge's diff from bd5fec2 is byte-identical to main's own change, and the branch side is intact.
- **`docs/asr-bakeoff/README.md`:** no conflict markers.
  - Lines 1-196 are byte-identical to the branch's README; the merge adds one blank separator line.
  - The Gemini section (line 122) is undamaged.
  - `## Vocal separation for the bake-off` (line 198) to the end is byte-identical to main's.
- `tests/test_asr_bakeoff.py tests/test_separate_vocals.py` with `.venv/bin` first on PATH: `193 passed in 3.33s`.
- [info] I1: `CHANGELOG.md` has no Gemini entry, not even once. The branch never added one: zero `gemini` matches at bd5fec2, on main, and at ff95292. The merge kept the CHANGELOG identical to both parents, so the merge did no damage, but the release notes will need a line for the Gemini entrant.

ff95292 reviewer @ code-reviewer3: PASS, verdict file reviews/20261214-asr-bakeoff-gemini/reviewer-ff95292.json

Narrow merge re-check. HEAD is ff95292 (matches REVIEW_SHA); criteria hash matches. `git diff bd5fec2 ff95292 -- tools/asr_bakeoff.py tests/test_asr_bakeoff.py` is empty. `docs/asr-bakeoff/README.md` has no conflict markers; the Gemini section is intact and the Vocal separation section is appended below it. `CHANGELOG.md` matches main exactly; as the critic noted, no Gemini entry exists on either side, so the merge did no damage. With `.venv/bin` first on `PATH`, `tests/test_asr_bakeoff.py tests/test_separate_vocals.py` → `193 passed in 3.06s`.
