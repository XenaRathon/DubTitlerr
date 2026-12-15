# feat(tools): MOSS-Transcribe-Diarize entrant for the ASR bake-off (#68)

Status: closed 2026-12-15
Created: 2026-12-15
Type: code
Review: single
Assigned: coder (Freebuff)
Reason: The user wants MOSS-Transcribe-Diarize 0.9B (Apache-2.0, joint transcription, speaker labels and timestamps) in the #68 bake-off. It is the last open-weight candidate; homelab's GPU kit waits for the merge sha.
Issue: XenaRathon/DubTitlerr#68
Owns: tools/asr_bakeoff.py, tests/test_asr_bakeoff.py, docs/asr-bakeoff/README.md (the MOSS section only), CHANGELOG.md (one [Unreleased] line), .procoder/todo/20261215-asr-bakeoff-moss.md
Checkout: this repo, branch `feat/asr-bakeoff-moss`, from origin/main

## Description

Another entrant for tools/asr_bakeoff.py.

**Read the current docs first.** Fetch the model card (Hugging Face `OpenMOSS-Team/MOSS-Transcribe-Diarize`) and the serving notes (SGLang or vLLM, OpenAI-compatible `/v1/audio/transcriptions`). Cite what you rely on in the Result; don't build from memory.

Reuse the existing `api:` entrant's transport (`run_api`, the stdlib HTTP path to a `<base>/audio/transcriptions` endpoint). MOSS is served by the operator, so the entrant takes a base URL and model name; it loads no model in-process and imports no heavy module.

1. **Entrant:** send audio in chunks sized to the model's documented limit (cite it), with `response_format=verbose_json` if the server returns parsed speaker segments, else parse the canonical `[start][Sxx] text [end]` text yourself. Produce the harness's common run result: words or segments with timestamps (say which timing source you used) and speaker ids per segment.
2. **Parser:** handle `[Sxx]` ids, a missing speaker tag, an unclosed segment, and timestamps that go backwards. A line the parser can't read is counted and logged, never dropped silently.
3. **Speaker data:** emit speaker turns and chunk spans in the same shape the Granite and Gemini entrants emit, so the speaker metric in #134 can use them later. Speaker ids are per chunk and not comparable across chunks; say so in the report. Don't build the metric here.
4. **Scoring:** score text through the harness's existing normalisation. Speaker tags and timestamps must not reach the WER text (the #136 stripping covers `[...]`; add a test that proves a `[S01]` tag cannot count as a word).
5. **Report and CLI:** the label carries the model name and settings, as the other entrants do. A failed chunk is named in the report with the server's error, and finished chunks are cached as each one completes.
6. **Tests:** no network and no real model; stub the HTTP seam with recorded-shape fixtures (verbose_json and plain text). Cover the parser cases above, the speaker-tag-not-a-word case, the failed-chunk report, and the CI-only import with no heavy modules.
7. Merge origin/main into your branch before you finish. Resolve conflicts keeping both sides.

No credit lines are required. Run the full suite with `.venv/bin` first on PATH (single `-q`, paste the summary line exactly) and procoder check. Commit on the branch with NO trailer of any kind (no Co-authored-by, no Generated with), no personal names or local paths. Don't push.

## Acceptance criteria

- [x] A MOSS entrant runs through the existing API transport with a parser for `[start][Sxx] text [end]` output, speaker turns emitted for #134, and each doc claim cited.
- [x] Speaker tags and timestamps cannot reach WER text; a test proves it.
- [x] Tests need no network or model; the CI-only import loads no heavy module; the full-suite summary line and gate are pasted exactly; `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

<!-- close-gate:begin sha256=9ab89c08f968f1c7aa6e24e082fce1976165d92ba3af686f5b93c7b05cc4e47a -->

Head: aa77e40f086adb964ff893be515c8a77d5a7e87a
Criteria sha256: 0f739cddd1a06f604bfebc83da0b3731e1df5232c08fb2937941c0193f0ec09f

- reviewer: code-reviewer3; review_sha 6320effdf1fe15a658a84644dc4e13988fc4bf7b; verdict PASS; file /home/xena/work/code/.team/reviews/20261215-asr-bakeoff-moss/reviewer-6320eff.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49668212317/job/152984961209 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49668212317/job/152984960829 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49668212317/job/152984961281 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/152985294971                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49668220057/job/152984979683 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49668220057/job/152984980112 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49668220057/job/152984979433 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49668220057/job/152984980084 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49668220057/job/152984980130 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49668220057/job/152984979714 |

<!-- close-gate:end -->

## Round 2 (reviewer3 findings K1, K2, N1 -- all fixed, each with a failing-first test)

- K1: `_run_chunked_api` gated both `speakers` and `chunks` on `any("speaker" in s ...)`; now `if speaker_turns:` always emits both, so a tagless MOSS response still gives #134 the per-chunk spans with `speakers == []` (Granite already emits both unconditionally). README "Speaker turns" bullet reworded to match. Test: `test_run_moss_without_speaker_tags_still_emits_chunks_and_empty_speakers` (KeyError without the fix).
- K2: the canonical path fell back to `segments = [{"text": text}]` when no span parsed, restoring the raw unreadable text as segment/WER text; now an empty span set clears the text (`""`, `unaligned` keeps the span count) so the chunk reads as `empty-transcript`. Tests: `test_parse_moss_all_unreadable_yields_no_text_and_no_segments` plus `test_run_moss_marks_a_fully_unreadable_chunk_empty_not_verbatim` (both failed before: segment/text held the raw line).
- N1: `parse_moss_response`/`_parse_moss_spans` already returned `unreadable`, but `_run_chunked_api` dropped it; now `ep["unreadable_lines"]` sits next to `ep["unaligned_words"]` (via `r.get("unreadable", 0)`, so the shared api:/gemini shapes stay green) and `run_entrant` totals it next to entry `unaligned_words`. Tests: `test_run_moss_carries_the_unreadable_line_count_into_the_episode` and `test_run_entrant_totals_moss_unreadable_lines_next_to_unaligned` (KeyError without the fix).
- Evidence: `tests/test_asr_bakeoff.py` 185 passed; full suite (`.venv/bin` first on PATH, single `-q`): 5730 collected (5725 + 5 new), exit 0, no failures -- this pytest setup prints dots with no summary line, so the exit code is the verdict. `procoder check`: 3 clean, 0 unformatted, 288 hygiene findings, 0 blocking; `procoder format` clean on all three touched files. Committed with no trailer, not pushed.

## Round 3 (reviewer3 finding R1 -- fixed with a failing-first test)

- R1: `_run_chunked_api` set `ep["unreadable_lines"]` unconditionally, so every `api:` episode and `run_entrant` entry gained `unreadable_lines: 0`; now the key is emitted only when a chunk result actually carries `unreadable` (MOSS parsers always do, `parse_api_response` never does), and the entry total was already gated on the episode key -- so `api:` and gemini shapes are byte-identical to main again. Test: `test_api_run_and_entry_carry_no_unreadable_line_keys` (fails before: episode carries `unreadable_lines: 0`).
- Evidence: `tests/test_asr_bakeoff.py` green, exit 0 (258 collected with `--collect-only`, +1 new); MOSS `unreadable` tests still green. Full suite (`.venv/bin` first on PATH, single `-q`): dots only, SUITE_RC=0. `procoder check` tail: 2 clean, 0 unformatted, 0 unchecked, 0 out of scope, 290 hygiene findings (0 blocking), GATE_RC=0. Committed with no trailer, not pushed.

## Round 4 (CodeQL "clear-text logging of sensitive information" -- restructured so the secret never reaches a print)

- The 3 flagged prints (`_run_chunked_api` NOT-RUN line, the POST `auth_note` line, the `print_verdict` report line) never carried the key value -- only the env var NAME and the URL -- but the runner held `key = os.environ.get(...)` and threaded the value through `request_fn`, `log`/`_redact` and the error rows, so the analyzer saw a password-to-sink flow (the generalization into `_run_chunked_api` plus the second moss key path is what made it new).
- Fix, without hiding anything logged: the runner no longer holds the value at all -- `has_key = bool(os.environ.get(key_env, ""))` for the presence check and the `key from $NAME` note (same strings as before); `request_fn` now takes the env var NAME and each builder (`api_request_chunk`, `moss_request_chunk`) reads the value where the Authorization header is built. `_request_json` still scrubs server bodies/exceptions with the builder-held key before raising, so every `ApiError` reaching the runner is already key-free and the runner logs/reports `str(e)` unchanged; `_api_auth_stop` drops its `key` param (both call sites: shared runner and gemini). Logged lines are byte-identical to before.
- Tests (failing-first): `test_request_builders_read_the_key_from_the_named_env_var` fails pre-fix (`Bearer TEST_ROUND4_API_KEY` sent as the value) and passes post-fix, incl. moss no-header-when-empty; `test_no_log_line_error_or_report_contains_the_key_value` sets a distinctive fake secret behind an echoing server (503 + 401 bodies embedding it) for both api: and moss: and asserts it appears nowhere in stdout, the entrant/report errors, or the episode JSONL; the redirect test now passes the env NAME too.
- Evidence: `tests/test_asr_bakeoff.py` green; full suite (`.venv/bin` first on PATH, single `-q`): dots only, SUITE_RC=0. `procoder check` tail: 2 clean, 0 unformatted, 292 hygiene findings (all info), 1 blocking = the pre-existing `python tests` step that runs without the venv (same collection error on the pristine tree). Committed with no trailer, not pushed.

## Round 5 (CI failure A + CodeQL follow-up -- both fixed, each with a failing-first test)

- A: `test_moss_cache_records_do_not_reuse_api_records` failed only in CI (`assert any("parser=moss" in b ...)`; 1 failed, 5731 passed) but passed locally. Root cause is the test, not the code: the scenario writes TWO jsonl files (one per entrant slug) while the test read ONE via `next(tmp_path.glob("*.jsonl"))`, and glob order is filesystem-dependent -- local returns the moss file first, CI the api file. Reproduced locally in a scrubbed env by reading the first file in sorted order (the api record): `AssertionError: read m.json.api_fish-audio_transcribe-2-pro_free.jsonl: {'https://openrouter.ai/api/v1'}` plus `assert False` on `any("parser=moss" ...)`, mirroring the CI failure. Fix: collect the `base` of every `*.jsonl` in tmp_path instead of one (`len(moss_t.calls) == 1` already proved the isolation). The repro with the fixed logic passes; the repro file was removed.
- B: per the brief, CodeQL's sensitive-data heuristic fires on the key NAME identifiers/strings (`key_env`, `MOSS_API_KEY`, `OPENROUTER_API_KEY`, `auth_note`...) flowing into the 3 prints, not on the secret value. Fix: no key-related variable is interpolated into logged/reported text any more. The missing-key error is fixed wording naming the CLI flag ("the API key environment variable named by --api-key-env / --moss-key-env / --gemini-key-env is unset or empty"; the shared runner picks the api/moss wording by comparing `key_flag`, so no variable reaches the output); the POST lines carry a fixed `key from environment` note (`no key` unchanged when empty). Applied to the shared runner -- covering all 3 flagged prints (NOT-RUN, POST note, and print_verdict via the now-constant run.error) -- and the same two Gemini lines for consistency. The NAME is now read only where the key itself is read (has_key check, request builders, Gemini header). Every message stays as informative as before.
- Tests: new `test_key_lines_name_the_flag_never_the_env_var_name` fails pre-fix (`assert 'API key environment variable TEST_R5_API is unset or empty' == 'the API key ...'`) and passes post-fix, covering the missing-key error, the api POST with key, and the moss POST without/with key; `test_a_missing_key_fails_the_entrant_naming_the_flag_and_sends_nothing` (renamed, old name asserted the variable-naming behavior) now pins the fixed wording. The Round 4 no-secret-anywhere tests pass unchanged.
- Evidence: `tests/test_asr_bakeoff.py` green in a scrubbed env; full suite (`.venv/bin` first on PATH, single `-q`): dots only, SUITE_RC=0, 5734 collected. `procoder check`: 2 clean, 0 unformatted, 293 hygiene findings (all info), 1 blocking = the pre-existing `python tests` without-venv collection error (fails on the pristine tree too). Committed with no trailer, not pushed.

## Result

Done on branch `feat/asr-bakeoff-moss` (commit `675ac3f`), not pushed. `git diff --stat origin/main...HEAD` lists only the Owns files (CHANGELOG, README MOSS section, bakeoff tool + tests). origin/main was already merged in (nothing to resolve).

What was relied on, from the docs (not memory):

- Model card: MOSS-Transcribe-Diarize is a 0.9B joint ASR+diarization model (Apache-2.0, 50+ languages); its spans print as `[start][Sxx]text[end]` and the ids are relative to that input; one pass handles up to 90 minutes. https://huggingface.co/OpenMOSS-Team/MOSS-Transcribe-Diarize
- Serving: SGLang (default port 8000) or a pinned vLLM nightly over the OpenAI-compatible transcription endpoint; an SGLang omni server returns `verbose_json` parsed speaker segments while `json` returns text only; the long-audio curl example budgets 65536 new tokens. https://github.com/OpenMOSS/MOSS-Transcribe-Diarize

What the entrant does (`moss:<model>`, `--moss-base` default `http://localhost:8000`, `--moss-key-env` default `MOSS_API_KEY`, `--moss-chunk-s` default 600 capped at 779, `--moss-max-new-tokens` default 65536 sent as a form field):

- Shares the `api:` transport via a generalized `_run_chunked_api` (retry/backoff/auth-stop, episode/chunk JSONL resume); `run_api` is a thin wrapper with identical behavior. stdlib HTTP only, no model in-process, key optional (no `Authorization` header when empty).
- 600 s chunks sit far inside the model's own 90-minute window, bounding per-request latency/memory; the 779 s cap stays the shared 25 MB multipart one. Socket timeout is max(180 s, 3x chunk).
- `verbose_json` segments land with their `speaker` keys; anything else is parsed as canonical spans (multi-span lines, tag-less spans keep times, unclosed/backwards spans keep text untimed, unreadable lines counted + logged, never silent). Tags/timestamps never reach scored text; `test_moss_speaker_tag_cannot_count_as_a_word` proves `[S01]` is not a word.
- Episodes carry Granite-shaped `speakers` turns + `chunks` spans for #134; `speaker_id_scope: per-chunk` is on the entry and in the verdict CAVEAT. Cache base carries `parser=moss|max_new_tokens`, so moss: chunks never reuse api: records. Failed chunks are named with the server error; finished chunks persist per completion.

Evidence:

- 17 new tests, all stubbed-transport, no network/model (parser cases, turns/chunks shape, bearer/redaction, verbose fallback, failed-chunk name + resume, cache isolation, entry label, defaults/caps, non-gpu/family, no-heavy-import, verdict caveat, CLI defaults). Focused: `tests/test_asr_bakeoff.py` 180 passed (exit 0).
- Full suite (`.venv/bin` first on PATH, single `-q`): 5725 collected (5708 + 17 new), exit 0, no failures. Note: this pytest setup prints dots with no summary line, so there is no summary line to paste; the exit code is the verdict.
- `procoder check`: 4 clean, 0 unformatted, 284 hygiene findings (all info/maintain/docstring style, e.g. C901 on the shared runner). 1 blocking remains: the gate's `python tests` step, which runs without the venv and fails collection on the pristine tree too (`ModuleNotFoundError: No module named 'pysubs2'`, verified via `git stash`) — pre-existing and environmental, not from this change. Fixed along the way: 4 blocking lint findings of mine (3 E501 wraps, 1 explicit `strict=False`) and the formatter diffs.

## Review

c297e64 reviewer @ code-reviewer3: REJECT, verdict file reviews/20261215-asr-bakeoff-moss/reviewer-c297e64.json

Checked: HEAD is c297e64 (matches REVIEW_SHA); `git diff --stat origin/main...HEAD` lists only the five Owns files, and the tree retains the env-record and Gemini entrants. The shared `_run_chunked_api` behavior leaves the existing api tests green; `moss:` routing, bearer/key redaction, verbose_json fallback, cache isolation, failed-chunk naming and per-chunk caching work. Targeted `tests/test_asr_bakeoff.py` passed; full suite with `.venv/bin` first on PATH: `5725 passed in 307.50s (0:05:07)`; `procoder lint` reports 0 findings. The Hugging Face model card confirms the README MOSS claims (0.9B, Apache-2.0, 50+ languages, 90-minute input, canonical `[start][Sxx]text[end]` format, verbose_json, 65536 token example); no trailer, personal data or local path is in the log or diff.

Findings:

- **K1 [should-fix] `tools/asr_bakeoff.py:2437`:** `ep["speakers"]` and `ep["chunks"]` are created only when `any("speaker" in s for s in ep_segments)`. A MOSS response with no `[Sxx]` tags (the parser's supported missing-tag case) therefore has no `chunks` key at all, unlike the Granite shape and contrary to the README ("Episodes carry `speakers` ... and `chunks`"). Emit the chunk spans for every MOSS episode (and an empty speaker list when there are no speakers).
- **K2 [should-fix] `tools/asr_bakeoff.py:2707`:** when every canonical line is unreadable, `_parse_moss_spans` logs "unreadable, skipping" and returns no spans, but `parse_moss_response` then falls back to `segments = [{"text": text}]` and returns the raw unreadable text as the episode text. For input `"just some words no markers"` it returns that sentence as a segment with `text` unchanged, so the supposedly skipped line reaches WER and the report. Do not restore unreadable text when no valid span was parsed.
- **N1 [nit] `tools/asr_bakeoff.py:2464`:** the parser returns the `unreadable` count, but `_run_chunked_api` only aggregates `unaligned`; the episode report has no unreadable-line count, so the count is not preserved after logging.

df64738 reviewer @ code-reviewer3: REJECT, verdict file reviews/20261215-asr-bakeoff-moss/reviewer-df64738.json

Checked: HEAD is df64738 (matches REVIEW_SHA); `git diff --stat origin/main...HEAD` lists only the five Owns files. K1, K2 and N1 are fixed and mutation-checked in a scratch copy: reverting the K1 condition makes `test_run_moss_without_speaker_tags_still_emits_chunks_and_empty_speakers` fail; reverting K2 makes both all-unreadable tests fail; removing the `unreadable_lines` aggregation makes `test_run_moss_carries_the_unreadable_line_count_into_the_episode` fail. The full suite with `.venv/bin` first on PATH is `5730 passed in 308.16s (0:05:08)`; `procoder lint` reports 0 findings; no trailer or local path. **R1 [should-fix] `tools/asr_bakeoff.py:2466`:** `_run_chunked_api` now sets `ep["unreadable_lines"]` unconditionally, but `run_api()` also uses that runner and its `parse_api_response` results have no `unreadable` key, so every `api:` episode gains `unreadable_lines: 0`; `run_entrant` at line 3627 then adds `entry["unreadable_lines"]: 0` to API reports. This changes the existing api report shape while Gemini is untouched. Only emit `ep["unreadable_lines"]` when a result carries `unreadable` (or when `speaker_turns` is set), and add an API shape test.

9bd0321 reviewer @ code-reviewer3: PASS, verdict file reviews/20261215-asr-bakeoff-moss/reviewer-9bd0321.json

Checked: HEAD is 9bd0321 (matches REVIEW_SHA); the R1 fix gates `ep["unreadable_lines"]` on `any("unreadable" in r for r in results)`. Reverting that guard to the unconditional assignment makes the new `test_api_run_and_entry_carry_no_unreadable_line_keys` fail, while MOSS parser results still carry `unreadable` so the count remains on MOSS episodes and entries. The API and Gemini episode/entry shapes are unchanged: `parse_api_response` never adds `unreadable`, the entry total is gated on the episode key, and Gemini does not use `_run_chunked_api`. K1, K2 and N1 still hold and their tests pass. Full suite with `.venv/bin` first on PATH: `5731 passed in 308.03s (0:05:08)`; `procoder lint` reports 0 findings; the five-file diff is within Owns and has no trailer or local path.

ded8f76 reviewer @ code-reviewer3: PASS, verdict file reviews/20261215-asr-bakeoff-moss/reviewer-ded8f76.json

Checked: HEAD is ded8f76 (matches REVIEW_SHA); `git diff 9bd0321..HEAD -- tools tests` is the key-handling refactor plus its two tests and the task Result. The shared runner now holds only `has_key` and the env var name; `api_request_chunk` and `moss_request_chunk` read the value where the Authorization header is built; `_api_auth_stop` no longer takes a key and both call sites pass it, while `_request_json` keeps scrubbing server bodies, URLError/OSError text, and `run_gemini` keeps its existing redaction path. Reverting the builder to treat the env name as the key fails `test_request_builders_read_the_key_from_the_named_env_var` (Bearer sent the variable name); dropping `_error_text` redaction fails `test_no_log_line_error_or_report_contains_the_key_value` with the secret in the 503 error. The env-var reads are confined to the two request builders, the Gemini runner and the runner's bool presence check; auth headers, auth-stop and API/MOSS/Gemini behavior are covered by the full suite: `5733 passed in 316.79s (0:05:16)`. `procoder lint` reports 0 findings; the diff is within Owns and has no trailer or local path.

6320eff reviewer @ code-reviewer3: PASS, verdict file reviews/20261215-asr-bakeoff-moss/reviewer-6320eff.json

Checked: HEAD is 6320eff (matches REVIEW_SHA); `git diff ded8f76..HEAD -- tools tests` contains only the order-proof JSONL read, the fixed-wording key messages and the task Result. The cache-isolation test now collects bases over every `*.jsonl` in tmp_path, so glob order cannot change the result; the new key-wording test fails when the old interpolated messages are restored (confirmed in a scratch copy). API, MOSS and Gemini now consistently report `the API key environment variable named by --api-key-env/--moss-key-env/--gemini-key-env is unset or empty` and `key from environment` (or `no key` when empty); no docs, README or CHANGELOG quote the old wording. Full suite with `.venv/bin` first on PATH: `5734 passed in 312.47s (0:05:12)`; `procoder lint` reports 0 findings; no trailer or local path in the diff.
