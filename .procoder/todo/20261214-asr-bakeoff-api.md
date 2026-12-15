# feat(asr-bakeoff): OpenAI-compatible transcription API entrant (#68)

Status: closed 2026-12-15
Created: 2026-12-14
Type: code
Assigned: coder@claude (code-coder2)
Reason: user request relayed by homelab-lead (2026-12-14): add OpenRouter fish-audio/transcribe-2-pro:free to the #68 ASR tests, "since we'll be adding asr openai compatible api". Same seat that wrote the Cohere entrant.
Issue: XenaRathon/DubTitlerr#68
Owns: tools/asr_bakeoff.py, tests/test_asr_bakeoff.py (additions), docs/asr-bakeoff/README.md (a new section only), .procoder/todo/20261214-asr-bakeoff-api.md (Result only)
Checkout: /home/xena/work/code/DubTitlerr-asr-api, branch `feat/asr-bakeoff-api`, from origin/main 34dcd3b

## Description

Add an entrant that transcribes through any OpenAI-compatible audio transcription endpoint. The first target is OpenRouter `fish-audio/transcribe-2-pro:free`. Other models listed there, which the same entrant should handle by name alone:

- `cohere/transcribe-2` and `cohere/transcribe-2-nano`, hosted;
- `openai/whisper-large-v3`;
- `mistralai/voxtral-*-transcribe-3-0`;
- `nvidia/nemotron-3.5-transcribe`;
- `google/gemini-3.5-transcribe`.

**Read the docs first and cite them in Result:**

- OpenRouter's current API docs for audio transcription: endpoint, request shape, size and duration limits, response format, whether word or segment timestamps come back, and the rate limits for `:free`;
- OpenAI's audio transcription API reference, for the compatible shape.

Use `npx ctx7@latest` or the official pages, as AGENTS.md says. Don't guess the request shape.

1. **Config by flags:** `--api-base` (default `https://openrouter.ai/api/v1`, logged as a default), `--api-key-env` (default `OPENROUTER_API_KEY`), and the model through `--models`, e.g. an `api:<model>` prefix or another clear marker. The key is read from the environment only, never logged or written to a report.
2. **Chunking:** episodes run 25 to 142 minutes. Split the audio into chunks under the provider's documented size and duration limits, reusing the harness's existing audio extraction. Put chunk times back on one timeline, as the Cohere entrant does.
3. **Rate limits:** exponential backoff with jitter on 429 and 5xx, honouring `Retry-After`; a capped retry count; each retry logged. A chunk that finally fails is an error row for that episode, never a guess.
4. **Report fields:** the same as the other entrants, including per-episode wall time. Use word timestamps if the API returns them, otherwise segment timings, and say which in the report. Count `unaligned_words` the way the Cohere entrant does when only text comes back.
5. **Persist** each episode's result as it finishes (resumable, as the harness already is).
6. **Stdlib HTTP or an existing dependency only.** Keep the harness import-light: it must still import without torch, transformers or numpy.

**Tests** use a fake HTTP server or an injected transport, with no network:

- request shape;
- chunk offsets merged in order;
- 429 then success, honouring Retry-After;
- a final failure becomes an error row;
- the key never appears in logs or the report;
- a CI-only-packages run, pasted.

Add a short README section on how to run it. Make **no live API call** from tests or by hand. Homelab runs it after merge.

**Privacy note for the README:** the episode audio is sent to a third-party provider, and free tiers may log inputs. Say so plainly.

### House rules

- **Checkout:** the git worktree named in the task, created by the lead from `origin/main` at the commit named there, with `.venv` and `web/node_modules` linked. Commit only on that branch; never push, rebase or switch branches.
- **Commits:** Conventional Commit messages (`feat(...)`, `fix(...)`, `chore(...)`, `docs(...)`, `test(...)`). No `Co-Authored-By` or other AI-attribution trailer, because the repo's procoder gate blocks them.
- **Task file:** write only under `## Result`. Leave the criteria boxes and the close-time section to the lead.
- **Gate before Result:** `procoder check` on your changed files reports 0 BLOCKING; `python -m pytest -q` passes with the worktree's `.venv/bin` first on PATH. For web changes also run, in `web/`: `npx prettier --check <changed files> && npm run check && npm test && npm run build`. Paste each command and its outcome.
- **Bug fixes** land with a test that fails without the fix (show the failing run).
- **Visible defaults:** when code falls back to a default, it logs or reports that it did.
- **No locking:** AGENTS.md:12 — nothing locks across workers. Don't add flock/fcntl/O_EXCL; use rename atomicity and tmp+replace.
- **Docs freeze:** README, `docs/wiki/`, `docs/IMPROVEMENTS.md` and CHANGELOG are out of scope unless the task says otherwise; they go in the 0.4.0 release docs pass.
- **Public repo:** write nothing private in the task file (no secrets, host credentials or personal data).
- **Outside Owns:** anything you notice outside `Owns:` goes in Result as an escalation; don't fix it.

## Acceptance criteria

- [x] An OpenAI-compatible API entrant (base URL, model, key env name by flag; defaults logged) transcribes chunked audio within the documented provider limits and merges chunk times; docs for each limit and the request shape are cited.
- [x] 429/5xx backoff with Retry-After and a retry cap; final failure is an error row; the key never reaches logs or reports (tests).
- [x] Report fields match the other entrants (wall time, timing source, unaligned words); results persist per episode; harness stays import-light (CI-only venv run pasted).
- [x] README section with run steps and the privacy note; gate and suites pass (outputs pasted); `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

<!-- close-gate:begin sha256=7029cdcdd4aaf2c964e24122cd2a4cd539dc4a3899f40e737aa2ae875fb49f30 -->

Head: 4300d2eddccdee05e41e29060425034e3a3610e6
Criteria sha256: 59f4ea89e310c8cad8bf6c25b77139dd35ffad1e9b25426448fa0260d66ed063

- reviewer: code-reviewer2; review_sha b754f1a6ced57ecb6a2cd3e23226fc923642ff25; verdict PASS; file /home/xena/work/code/.team/reviews/20261214-asr-bakeoff-api/reviewer-b754f1a.json; findings: 0 blocker, 0 should-fix, 2 nit, 0 info
- critic: critic; review_sha 04a1856176009df5d37597c054b67b597b7976dc; verdict PASS; file /home/xena/work/code/.team/reviews/20261214-asr-bakeoff-api/critic-04a1856.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check       | Conclusion | URL                                                                                |
| ----------- | ---------- | ---------------------------------------------------------------------------------- |
| lint        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49431431323/job/152157296451 |
| osv-scan    | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49431431323/job/152157296295 |
| review-ui   | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49431431323/job/152157296429 |
| test (3.11) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49431431323/job/152157296475 |
| test (3.13) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49431431323/job/152157296419 |

<!-- close-gate:end -->

## Result

**Outcome: done.** Committed as c338fa6 on `feat/asr-bakeoff-api`, not pushed. `--models api:<model>` runs any OpenAI-compatible transcription endpoint (OpenRouter by default), in stdlib only: chunked, with backoff, persisted per chunk and per episode, and with the key kept out of every output. No live API call was made, from the tests or by hand.

**Docs read** (cited in the code comment above the `API_*` constants):

- **OpenRouter STT guide**, https://openrouter.ai/docs/guides/overview/multimodal/stt (page and ctx7 `/websites/openrouter_ai`):
  - **Endpoint:** `POST /api/v1/audio/transcriptions`.
  - **Request shape**, section "OpenAI-Compatible Multipart Requests": fields `file`, `model`, `language`, `response_format` (`json` default, or `verbose_json`), `timestamp_granularities[]`; "`text`, `srt`, and `vtt` are rejected with a 400". The guide's primary form is a JSON body with base64 `input_audio`. **I used multipart**, because it is the shape OpenAI's own endpoint takes, so it is the portable one.
  - **Size:** "Multipart uploads are limited to 25 MB, the same cap OpenAI enforces … about 13 minutes at 16 kHz mono" WAV. Base64 past that cap works only on OpenAI and Groq models.
  - **Duration:** "upstream providers time out after 60 seconds per request". There is no documented maximum audio length beyond that.
  - **Response:** `text`, plus with `verbose_json` `segments` (`start`, `end`, `text`) and, with `"word"` requested, `words` (`word`, `start`, `end`). "Which of these fields are present varies by provider." "Providers that do not return structured output reject `verbose_json` with a 400."
- **OpenRouter limits**, https://openrouter.ai/docs/api_reference/limits:
  - `:free` allows 20 requests a minute, and 50 a day (fewer than 10 credits purchased) or 1,000 a day (at least 10).
  - On 429: "Retry with exponential backoff … Honor the `Retry-After` header when present". It is sent "When every attempted provider returned a retry hint".
- **OpenAI reference**, "Create transcription" (ctx7 `/websites/developers_openai_api`, https://developers.openai.com/api/reference/resources/audio/subresources/transcriptions/methods/create): a multipart `file` and `model`; `timestamp_granularities` needs `response_format=verbose_json`, default `["segment"]`.
- **Unverified:**
  - `fish-audio/transcribe-2-pro:free`'s own capabilities: whether it accepts `verbose_json`, returns words, and how fast it processes. Reading them needs `GET /api/v1/audio/transcriptions/models/...`, which counts as a live API call. The entrant handles all three outcomes (word, segment, text).
  - The `Retry-After` HTTP-date form is handled per RFC 9110, not from OpenRouter's docs.

**What changed**

- `tools/asr_bakeoff.py`, a new section above the entrant list:
  - **Routing:** `is_api_name` / `api_model`. `run_entrant` checks the `api:` prefix **first**: `api:openai/whisper-large-v3` would otherwise go to faster-whisper (`is_whisper_name` matches `whisper`), and `api:cohere/transcribe-2` to NeMo. `main` skips `import generate` for `api:` names, so an API-only run needs no faster_whisper.
  - **Flags:** `--api-base` (default `https://openrouter.ai/api/v1`), `--api-key-env` (the **name** of the variable, default `OPENROUTER_API_KEY`) and `--api-chunk-s` (default 300, 1..779). Each default prints `--<flag> unset: using the default …`.
  - **Request:** the key comes from `os.environ` only. Each chunk is multipart with `model`, `language=en`, `response_format=verbose_json` and `timestamp_granularities[]` sent as `word` and as `segment`, through `urllib`, with a 180 s socket timeout. A request body over 25 MB is refused before sending.
  - **Chunking:** reuses `_extract_dub_wav` and `chunk_wav`, the Cohere entrant's path. Chunk times are shifted onto one timeline by their offset.
  - **Max chunk:** 779 s, which is (25,000,000 − 64 KiB headroom) / 32,000 B/s.
  - **Default chunk:** 300 s, which is 9.6 MB and keeps a free day's quota at about ten 24-minute episodes.
  - **Retries:** `api_request_chunk` retries 429, 5xx and network errors up to `API_MAX_RETRIES = 5`.
    - **Backoff:** `min(120, 2·2^n)` scaled by a jitter factor in [0.5, 1]. `Retry-After` (seconds or HTTP-date) is used when present.
    - **Logging:** each retry prints `retry n/5 in Xs (HTTP 429: …)`.
    - **Stops the entrant:** a `Retry-After` over 300 s, or a 429 that outlasts the retries. The remaining episodes read `not-run: rate limited …`, so the quota isn't spent on them.
    - **401, 402 or 403:** an entrant-level error, after one request.
    - **Any other 4xx:** that episode's error.
  - **`verbose_json` refused (400):** logged, and the request is resent as `json` for the rest of the run. If `json` is also refused, it is a real error.
  - **Parsing:** `parse_api_response` maps `words[].word` to the harness's `text`, plus the offset. A word without times counts in `unaligned_words`, as Cohere's do. Segments are timed. With text only, every word counts as unaligned. Per episode `timing` is `word`, `segment` or `text`, the coarsest across its chunks.
  - **A chunk that finally fails** makes the episode an error row (`chunk N: …`) with no text: never a partial transcript.
  - **Per episode** the run records `wall_s`, `retries` and `wait_s`, where `wall_s` includes the backoff. Each entrant reports `family: "openai-compatible-api"`, `api_base`, `timing_source`, the `unaligned_words` total, and `has_word_timestamps` (true only for real word timings).
  - **`print_verdict`:** shows the timing source ("words", "segment timings" or "text only"), and adds a caveat: audio sent to a third party, and wall time not comparable with a local GPU's.
  - **Persistence:** `_ApiCache` appends to `<out>.<model>.jsonl`, keyed by base URL and chunk length. It writes one line per finished chunk and per finished episode. A re-run reuses finished episodes (`"resumed": true`) and finished chunks, and re-sends only what's missing. A torn last line is skipped. With no `--out`, it logs that nothing is persisted.
  - **Key hygiene:** `_redact` replaces the key in every error text, log line and cache record. The key appears only in the `Authorization` header.
- `tests/test_asr_bakeoff.py` (additions, 19 tests). A scripted `_Transport`, an injected `sleep` and a seeded RNG. `urllib.request.urlopen` is patched to raise in every API test, so none can reach the network. `torch` and `numpy` are blocked on the API path.
- `docs/asr-bakeoff/README.md`, new section "Running an API entrant (OpenAI-compatible transcription)": run steps, flags, the request-budget arithmetic, retry, resume and timing behaviour, and the privacy note ("uploads the episode's dub audio, a commercial recording, to a third-party provider … Free tiers may log or keep the inputs").

**Proof, per criterion**

1. **Entrant, flags, chunking, docs:**
   - `test_api_names_route_to_the_api_runner_even_when_they_look_like_whisper_or_cohere`, `test_an_api_only_run_never_imports_generate` (with `sys.modules["generate"] = None`).
   - `test_the_request_is_openai_compatible_multipart`: the body is parsed with stdlib `email`. It checks the URL, `Bearer` header and fields in order, the repeated `timestamp_granularities[]`, and `file` as `chunk_000.wav`, `audio/wav`, 44 + 32,000 bytes.
   - `test_chunks_are_merged_in_order_on_one_timeline`: the second chunk's word starts at 1.2 s; one untimed word is unaligned.
   - `test_segment_timings_are_used_when_no_words_come_back`.
   - `test_a_model_without_verbose_json_falls_back_to_text_once_and_counts_every_word_unaligned`.
   - `test_unset_flags_fall_back_to_logged_defaults`, `test_a_chunk_over_the_multipart_cap_is_refused`.
2. **Backoff, error rows, key:**
   - `test_429_then_success_honours_retry_after_and_logs_the_retry`: sleeps `[7.0]`, `retries == 1`, `wait_s == 7.0`, and "retry 1/" is logged.
   - `test_retry_after_as_an_http_date_is_honoured`.
   - `test_5xx_backs_off_exponentially_with_jitter_and_a_final_failure_is_an_error_row`: 5 sleeps, each in [step/2, step]. The episode is an error with no `text`, and the next episode still runs.
   - `test_a_final_429_stops_the_entrant_so_the_quota_is_not_spent_on_every_episode`, `test_a_retry_after_beyond_the_cap_fails_at_once_without_sleeping`.
   - `test_an_auth_error_fails_the_entrant_after_one_request`, `test_a_missing_key_fails_the_entrant_naming_the_variable_and_sends_nothing`.
   - `test_the_key_never_reaches_logs_reports_or_the_persisted_results`: a sentinel key, and an error body that **echoes the key**. Checked absent from stdout, stderr, the report entry JSON and the persisted JSONL; the error row shows `***`.
3. **Report fields, persistence, import-light:**
   - `test_run_entrant_reports_the_api_base_and_timing_source`, `test_print_verdict_names_the_timing_source_and_the_third_party_caveat`.
   - `test_results_persist_per_chunk_and_a_rerun_resumes_without_resending`: run 1 lands episode a and chunk 0 of b, then fails b's chunk 1. Run 2 makes **exactly 1 request**, and the words come back in order `a0 a1 b0 b1`.
   - **CI-only venv** `/tmp/…/scratchpad/nonumpy` (`uv venv --python 3.11` plus `pytest pysubs2 jellyfish`, CI's install set):
     - `python -c "import numpy"` gives `ModuleNotFoundError: No module named 'numpy'`.
     - Importing `tools.asr_bakeoff` there: `import ok; heavy modules loaded: []` (none of numpy, torch, transformers, faster_whisper or urllib.request).
     - `python -m pytest -q -rs tests/test_asr_bakeoff.py` gives `89 passed, 3 skipped`. The skips are pre-existing: 2 need faster_whisper and 1 needs numpy.
     - The 13 tests selected by `-k "api or retry or 429 or 5xx or chunk_over or key or persist or verdict_names_the"` pass there.
4. **Gate:**
   - **Red:** with the tests added first, `python -m pytest -q tests/test_asr_bakeoff.py` gave `19 failed, 73 passed`.
   - **Green:** `92 passed`. The full suite, `python -m pytest -p no:cacheprovider -o addopts="" -q` with `.venv/bin` first on PATH, gave **5281 passed in 287.12s**.
   - `procoder check tools/asr_bakeoff.py tests/test_asr_bakeoff.py docs/asr-bakeoff/README.md` gave "3 clean, 0 unformatted, 0 unchecked, 0 out of scope, 99 hygiene finding(s) (0 blocking)".
   - `ruff check` is clean. `ruff format --check` gives "2 files already formatted". `npx prettier --check docs/asr-bakeoff/README.md` gives "All matched files use Prettier code style!".
   - `git diff --stat origin/main...HEAD` lists the task file, `docs/asr-bakeoff/README.md`, `tests/test_asr_bakeoff.py` and `tools/asr_bakeoff.py`, all in Owns.

**Escalations**

1. **The task's premise "resumable, as the harness already is" is false.** The harness writes its report once, at the end (`main`), and none of the GPU entrants persists per episode (`grep -n -i "resum\|partial\|checkpoint\|jsonl\|persist" tools/asr_bakeoff.py` found nothing). I added persistence for the API entrant only, per chunk, so a quota cut mid-film resumes without re-spending requests. The local entrants are unchanged; adding it there is a separate change.
2. **The free quota limits the bake-off.** At 50 requests a day, about ten 24-minute episodes fit, and one 142-minute film takes 29. The README gives the arithmetic. Buying 10 credits raises it to 1,000 a day; that's the user's call.
3. **Chunk length versus the 60 s upstream timeout is unknown for fish-audio.** The default of 300 s is justified by the 25 MB cap and the quota, not by measured speed. If homelab's first run logs timeouts that retry, rerun with a smaller `--api-chunk-s`; the cache is keyed by chunk length, so the first run's chunks aren't reused.
4. **Privacy:** the audio of a commercial dub goes to a third party. The README says so plainly. Whether to run it on all three bake-off episodes is the user's call.
5. **Label:** the report label is the bare `api:<model>` with no base URL, so the same model through two bases would collide in `merge_reports`, which refuses duplicate labels. `api_base` is in the entry. Fine for one provider; a label suffix is easy if two are ever compared.

**Self-review fix, before handing in** (0d287ba). After a rate-limit stop, the `not-run` rows had no `wall_s`, but `run_entrant` still marked the entrant `ok`. So `print_verdict` raised `KeyError: 'wall_s'`, reproduced with a one-entry report. The live run would end in a traceback after writing its report, and every later `--report-only` on that report, including the merge with the local entrants, would crash the same way.

- **Fix:** not-run rows now carry `wall_s=0.0, retries=0, wait_s=0.0`, the same fields as every episode row.
- **Test:** `test_a_rate_limit_stop_still_prints_and_re_reads_as_a_report` drives a final 429 through `run_entrant`, `shape_report` and `print_verdict`, writes the report, and checks that `main(["--report-only", "--out", path])` returns 0. It was red before the fix: the row lacked the fields.
- **Updated numbers:**
  - `tests/test_asr_bakeoff.py`: `93 passed` in `.venv`, and `90 passed, 3 skipped` in the CI-only venv;
  - full suite **5282 passed in 284.77s**;
  - `procoder check` on the three files gives "3 clean, 0 unformatted, 0 unchecked, 0 out of scope, 100 hygiene finding(s) (0 blocking)";
  - `ruff format --check`: "2 files already formatted";
  - `git diff --name-only origin/main...HEAD` lists only Owns files.
- **Known cost, left as is:** `response_format` starts at `verbose_json` on every run. For a model that refuses it, each resumed run spends one request on the 400 before switching to `json`. That is one request of the 50 a day per run.

## Review

0d23f99 reviewer @ code-reviewer: PASS, verdict file reviews/20261214-asr-bakeoff-api/reviewer-0d23f99.json

7d252b1 critic @ critic: REJECT, verdict file reviews/20261214-asr-bakeoff-api/critic-7d252b1.json

Checked: HEAD is 7d252b1 (matches REVIEW_SHA); the criteria hash matches; 0d23f99..7d252b1 touches only this task file. `tests/test_asr_bakeoff.py` → `93 passed`. `git diff --stat origin/main...HEAD` lists the harness, its tests, the README and this task file.

- **Key:** read from the named env var only. It goes into the `Authorization` header and nowhere else; the startup log names the variable, not the value. Every error text that reaches a log, an error row, `run.error` or the cache passes `_redact` first (HTTP error bodies, network errors, generic exceptions, auth stop, rate-limit stop).
- **Backoff:** 429, 5xx and network errors retry up to `API_MAX_RETRIES` (5), each with a logged line. The step is `min(120, 2·2^n)` with jitter in [step/2, step]. A `Retry-After` (delta-seconds or HTTP-date) replaces the step. A `Retry-After` over 300 s, or a 429 past the cap, raises `ApiRateLimited`. 400 on `verbose_json` falls back once to `json`, and a second 400 is an error, so there is no loop. 401/402/403 stop the entrant.
- **Resume after a quota stop:** each finished chunk is appended to the per-entrant JSONL cache, keyed by base and chunk length. The stopped episode gets an error row and is cached as an error, so a rerun redoes it but takes its finished chunks from the cache. Episodes after the stop are `not-run` rows with `wall_s` and are not cached. A torn last line is skipped.
- **K1 [should-fix] urllib follows a redirect with the key.**
  - **Cause:** `urllib_transport` (`tools/asr_bakeoff.py:1141`) uses `urllib.request.urlopen`. Its default redirect handler turns a POST answered 301/302/303 into a GET to the `Location` host and **copies the `Authorization` header**, whatever the host.
  - **Repro** with two local servers, no network: a POST to `127.0.0.1:<a>` answered `302 Location: http://localhost:<b>/elsewhere` → server b received the `Authorization` header (`got auth: True`). The transport also returned that GET's `200 {"text":"x"}` as if it were the chunk's transcript.
  - **Exposure:** a provider, proxy or mistyped `--api-base` that redirects hands the key to another origin, and a redirect page can be scored as a transcript.
  - **Fix:** build the opener with a redirect handler whose `redirect_request` returns None, so a 3xx comes back as a status and becomes a non-retried `ApiError`. Add a transport-level test with a local 302.
- [info] I1: the chunk and episode cache is keyed by the episode's basename (`ep["episode"]`). Two inputs with the same file name in different folders (`S01E01.mkv` of two shows) would share cached chunks, and the second would silently reuse the first's transcript. The harness already keys its report by basename, so it's consistent, but here the cost is wrong data rather than a confusing table. A path hash in the key would fix it.
- [info] I2: an auth stop (`ApiAuthError`) sets `run.error`, so the entrant's verdict reads "did not load" even when earlier episodes finished. The finished episodes stay in the cache for a rerun.

**Round 2 (critic 7d252b1)** — committed as 9f4ec26 on `feat/asr-bakeoff-api`, not pushed.

**What changed**

- `tools/asr_bakeoff.py`:
  - **K1:** `urllib_transport` builds an opener with a redirect handler whose `redirect_request` returns None, so urllib never replays the request at a `Location` host. `api_request_chunk` turns any 3xx into a non-retried `ApiError(f"HTTP {status}: redirect refused")` — names the status, omits the body, `Location`/query and key.
  - **I1:** `_ApiCache` keys chunks and episodes by `sha256(os.path.abspath(v))`, recorded as `input`, instead of the episode basename. Old basename-keyed cache lines are ignored (a resumed run from round 1 re-sends its chunks once).
  - **I2:** `ApiAuthError` now records the auth-failed episode as an error row (with `retries`, `wait_s`, `wall_s`) and, if at least one prior episode finished cleanly, leaves `run.error` unset and sets `stopped` so later videos get `not-run:` rows. An auth failure on the first episode still fails the entrant as before.
- `tests/test_asr_bakeoff.py`:
  - `test_a_redirect_is_refused_and_the_target_never_receives_the_key`: two local 127.0.0.1 servers, a 302 with `?token=QUERYSENTINEL` to the target; asserts status 302 error, no sleep, no key/query in the error, target received nothing. `_no_network` now also patches `OpenerDirector.open`.
  - `test_two_same_named_inputs_do_not_share_cached_chunks`: `show-a/S01E01.mkv` and `show-b/S01E01.mkv` get distinct transcripts and 2 requests.
  - `test_an_auth_stop_after_finished_episodes_reports_them_and_marks_the_rest_stopped`: first episode ok, second 401, third `not-run:`; verdict is not `did not load`.

**Proof**

- **Red first** (before the fix): `test_a_redirect_is_refused_and_the_target_never_receives_the_key` failed `DID NOT RAISE ApiError`; `test_two_same_named_inputs_do_not_share_cached_chunks` failed `['first', 'first'] == ['first', 'second']`; `test_an_auth_stop_after_finished_episodes_reports_them_and_marks_the_rest_stopped` failed `'did not load' != 'did not load'`.
- **Green:** `.venv/bin/python -m pytest -q tests/test_asr_bakeoff.py` → `96 passed`.
- **CI-only venv** (rebuilt with `uv venv --python 3.11` + `pytest pysubs2 jellyfish`): `python -c "import numpy"` → `ModuleNotFoundError: No module named 'numpy'`; importing `tools.asr_bakeoff` → `import ok; heavy modules loaded: []`; `pytest -q -rs tests/test_asr_bakeoff.py` → `93 passed, 3 skipped` (same pre-existing skips: 2 faster_whisper, 1 numpy).
- **Full suite** (`.venv/bin` first on PATH): `.venv/bin/python -m pytest -p no:cacheprovider -o addopts="" -q` → `5285 passed in 296.18s`.
- **Gate** (`.venv/bin` first on PATH): `procoder check tools/asr_bakeoff.py tests/test_asr_bakeoff.py docs/asr-bakeoff/README.md` → `procoder gate: 3 clean, 0 unformatted, 0 unchecked, 0 out of scope, 103 hygiene finding(s) (0 blocking)`. `procoder lint tools/asr_bakeoff.py tests/test_asr_bakeoff.py` → `0 finding(s) (0 blocking)`.
- `git diff --stat origin/main...HEAD` lists only `tools/asr_bakeoff.py`, `tests/test_asr_bakeoff.py`, `docs/asr-bakeoff/README.md` and this task file (all in Owns).

b754f1a reviewer @ code-reviewer2: PASS, verdict file reviews/20261214-asr-bakeoff-api/reviewer-b754f1a.json

Checked: HEAD is b754f1a (matches REVIEW_SHA); criteria hash matches; 9f4ec26 changes only `tools/asr_bakeoff.py` and `tests/test_asr_bakeoff.py`, and b754f1a only this task file. `git diff --stat origin/main...HEAD` lists only the 4 Owns files. `.venv/bin/python -m pytest -q tests/test_asr_bakeoff.py -o addopts=` → 96 passed. `procoder check` on the three files lists 3 clean, 0 unformatted, 0 unchecked and only info findings; its bundled test step fails in this seat without `.venv/bin` first on PATH.

- **K1 fixed:** `urllib_transport` builds its opener with `_NoRedirect` whose `redirect_request` returns None, and `api_request_chunk` raises a non-retried `ApiError(f"HTTP {status}: redirect refused")` for any 3xx. `test_a_redirect_is_refused_and_the_target_never_receives_the_key` uses real local redirect and target servers (not the network blocker fixture), asserts the 302 becomes `ApiError.status == 302` with no sleep and no key/query in the message, and asserts `received == []` on the target: no request, and therefore no `Authorization` header, reaches the target. That assertion would fail if urllib followed the redirect.
- **I1 fixed:** `_ApiCache` keys chunks and episodes by `sha256(os.path.abspath(v))` (recorded as `input`), ignores old basename-keyed lines, and `test_two_same_named_inputs_do_not_share_cached_chunks` gets two transcripts from two requests for `show-a/S01E01.mkv` and `show-b/S01E01.mkv`.
- **I2 fixed:** after an `ApiAuthError` following a clean episode, the failed episode becomes an error row with `retries`/`wait_s`/`wall_s`, `run.error` stays unset, `stopped` turns later episodes into `not-run:` rows, and the entrant verdict is not "did not load"; first-episode auth failure still sets `run.error`.
- [nit] `tests/test_asr_bakeoff.py:1191`: the same-name test exercises only the chunk cache within one run (`_ApiCache.episodes` is loaded from disk only at construction), so reverting just the episode-cache key at `tools/asr_bakeoff.py:1353`/`:1440` would stay green; a rerun in the same `--out` with `show-a/S01E01.mkv` then `show-b/S01E01.mkv` is the case that would collide.
- [nit] `tools/asr_bakeoff.py:1409`: if earlier episodes all ended in error rows (not cleanly), `run.clean_episodes()` is empty and an auth stop still sets `run.error`, so `run_entrant` says "did not load" although episodes were processed; the rate-limit stop path already reports such runs as ok with error rows.

04a1856 critic @ critic: PASS, verdict file reviews/20261214-asr-bakeoff-api/critic-04a1856.json

Checked: HEAD is 04a1856 (matches REVIEW_SHA); the criteria hash matches; 9f4ec26 changes `tools/asr_bakeoff.py` and its tests, and the later commits touch only this task file. `tests/test_asr_bakeoff.py` → `96 passed`. `git diff --stat origin/main...HEAD` lists Owns files only.

- **K1 (7d252b1) fixed:** `urllib_transport` builds its opener with a redirect handler whose `redirect_request` returns None. A 3xx now comes back as its status, and `api_request_chunk` raises a non-retried `ApiError("HTTP 3xx: redirect refused")`.
  - My two-server repro, rerun for 301, 302, 303, 307 and 308: each returns its 3xx status, and the Location server never receives `Authorization` (`target got auth: False`). The redirected 200 is no longer read as a transcript.
  - `test_a_redirect_is_refused_and_the_target_never_receives_the_key` pins this at the transport level.
- **I1 fixed:** the chunk and episode cache keys are now the SHA-256 of the input's absolute path. Rows without an `input` key (round-1 caches) are ignored rather than misread.
  - `test_two_same_named_inputs_do_not_share_cached_chunks` covers chunks. The reviewer's N1 is right that the episode-level key has no test of its own, but it uses the same `input_key` variable, so this is a nit.
- **I2 fixed:** an auth stop after at least one clean episode records the failing episode's error row, marks the rest `not-run`, and leaves `run.error` unset, so finished episodes are reported. With no clean episode yet it still stops as "did not load" (the reviewer's N2), which is right when nothing usable came back.
- Backoff, Retry-After, `_redact` and quota-stop resume are unchanged since my 7d252b1 read.
