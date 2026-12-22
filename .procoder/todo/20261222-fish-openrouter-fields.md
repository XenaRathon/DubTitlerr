# fix(tools): the Fish OpenRouter route sends a field the service rejects, and offers an arm it cannot run

Status: closed 2026-12-22
Created: 2026-12-22
Type: code
Review: single
Route: none
Assigned: coder@pi OpenDesign 1214 (code-coder), reviewer: (code-reviewer2)
Reason: first real run of the v0.4.6 Fish entrant. Bake-off tool only; homelab waits on it to rerun while the free route lasts (until 2026-12-31).
Owns: tools/asr_bakeoff.py, tests/test_asr_bakeoff.py, docs/asr-bakeoff/README.md (the Fish section only), changelog.d/ (one new fragment), .procoder/todo/20261222-fish-openrouter-fields.md (Result section only)
Checkout: worktree /home/xena/work/code/DubTitlerr-fishfix, branch `fix/fish-openrouter-fields`, from origin/main fd53d1e

## Description

Read `~/work/code/.team/roles/coder.md` and `AGENTS.md` first. The repo is public: no personal names, local paths or keys.

Probes against the live free route `fish-audio/transcribe-2-pro:free` on 2026-12-22 (one short clip each, no `diarize` field unless said):

- `response_format=json`: 200, text and usage only.
- `response_format=verbose_json` with `timestamp_granularities[]=word` and `segment`: 200, word start and end times come back; one segment with no per-segment words.
- the same with `diarize=true` (what `fish_openrouter_request_chunk` sends today): 400, "model does not support diarize". The tool then falls back to plain json, so every run has no timestamps.
- `json` or `verbose_json` with `keyterms[]`: 400 "The selected model does not support keyterms." The glossary arm therefore cannot run on this route. It can on Fish's own endpoint (bare id `fish:transcribe-2-pro`).

Fix:

1. Stop sending `diarize` on the OpenRouter route. Speaker markers still arrive inside the text as `<|speaker:N|>` tags, which scoring already strips. Keep the direct Fish route unchanged.
2. `--fish-arm glossary` with a namespaced (OpenRouter) id is `NOT RUN` before any request, with a line that says the route refuses keyterms and names the bare direct id. No keyterms are ever sent on the OpenRouter route.
3. Resume cache: a rerun must not reuse chunks or episodes cached from the old request shape (text only). Read `_ApiCache` and how `input_key` is built; if the old records would be reused, version the key for the Fish OpenRouter route only, so other entrants' caches stay valid.
4. README Fish section: what each route supports (timestamps yes on both; keyterms only on Fish's endpoint), the glossary example moved to the direct route, and no claim of speaker labels from the OpenRouter `words`.
5. Changelog fragment `changelog.d/fish-openrouter-fields.md` under `### Fixed`.

The code that reads a 400 naming `keyterms` as not a verbose_json refusal (added in round 3 of the entrant) stays for the direct route; say in the Result whether it still has a reason to exist after this change, and do not remove it without saying why.

Tests: the OpenRouter request carries no `diarize` and no `keyterms[]`; the glossary arm on a namespaced id sends nothing and is NOT RUN; word timestamps from a verbose_json response are reported; the direct route still sends what it sends today; an old-shape cache record is not reused while another entrant's is. Each new test must fail on origin/main; paste that failure. No network, no real key.

Gate: `PATH="$PWD/.venv/bin:$PATH" pytest tests/test_asr_bakeoff.py -q`, then the full suite, then `git diff --name-only origin/main | PATH="$PWD/.venv/bin:$PATH" procoder check --paths-from -`. Paste exit codes and last lines. One commit, no AI trailer, don't push. Format this task file. Leave the Evidence section empty and the boxes unticked.

## Acceptance criteria

- [x] The OpenRouter Fish request sends neither `diarize` nor `keyterms[]`, and word timestamps from a verbose_json reply appear in the report.
- [x] The glossary arm on a namespaced id sends no request and is recorded NOT RUN with the reason and the direct id.
- [x] A rerun does not reuse text-only records from the old request shape; other entrants' caches are unaffected.
- [x] The direct Fish route is unchanged; the README says what each route supports; one changelog fragment; the diff touches only Owns files.
- [x] The full suite and `procoder check` on the changed files pass.

## Evidence

<!-- close-gate:begin sha256=04c692c74c275f6338c44e5c1aa1fc6fabe8d2fcaa02ccdb86c79820caee227f -->

Head: 2144aa0071b787bdecfa68cdc440846cd273939b
Criteria sha256: b0d370c76ecbfb47475464925d165d83b95982b64ebe6265869c4ce86e8965eb

- reviewer: code-reviewer2; review_sha a87973d12f5f682c1042fddaae3e24e09092ede1; verdict PASS; file /home/xena/work/code/.team/reviews/20261222-fish-openrouter-fields/reviewer-a87973d.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51183381273/job/158083412006 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51183381273/job/158083411571 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51183381273/job/158083411051 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/158083731191                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51183385244/job/158083414860 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51183385244/job/158083414756 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51183385244/job/158083414448 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51183385244/job/158083414714 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51183385244/job/158083414961 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51183385244/job/158083414859 |

<!-- close-gate:end -->

## Result

Outcome: the OpenRouter Fish route now sends neither `diarize` nor `keyterms[]`, so verbose_json word timestamps come back; `--fish-arm glossary` with a namespaced OpenRouter id is `NOT RUN` before any request and points to the bare direct id `fish:transcribe-2-pro`. The direct Fish route is unchanged, and the OpenRouter cache key is versioned so old text-only records are not reused. Not pushed.

1. What changed:

- `tools/asr_bakeoff.py`: removed the `diarize` field and the `keyterms[]` loop from `fish_openrouter_request_chunk` (and its `keyterms` parameter); `run_fish` refuses `--fish-arm glossary` on the namespaced OpenRouter route before any request with `the OpenRouter route refuses keyterms` and `fish:transcribe-2-pro`; only the direct route passes per-episode keyterms; the OpenRouter cache suffix is versioned with `|shape=no-diarize-v1` while the direct suffix and other entrants' cache keys stay unchanged; `main` builds glossary keyterms only when a direct Fish id is present; Fish source comments/README describe the probed route support. The 400-naming-`keyterms` guard at `tools/asr_bakeoff.py:2376` is kept unchanged.
- `tests/test_asr_bakeoff.py`: updated the OpenRouter request test to assert no `diarize`, no `keyterms[]`, and reported word timestamps; added tests that a namespaced glossary arm is `NOT RUN` with no request (with and without a keyterms provider) and that an old OpenRouter cache shape (chunk and episode) is not reused while a generic API cache record is; direct-route request and glossary tests are unchanged.
- `docs/asr-bakeoff/README.md`: Fish section only: route support summary (timestamps on both, keyterms/diarize rejected on OpenRouter, speaker markers inline in text), glossary example moved to the bare direct route, two-arms note and speaker-turn wording corrected so OpenRouter `words` are not claimed to carry speaker labels.
- `changelog.d/fish-openrouter-fields.md`: one new fragment under `### Fixed`.
- `.procoder/todo/20261222-fish-openrouter-fields.md`: this Result only; Evidence and criteria were left untouched.

2. Evidence:

- RED on origin/main before the fix (four new/updated tests): `FAILED tests/test_asr_bakeoff.py::test_fish_openrouter_request_omits_diarize_and_keyterms_and_reports_word_times`, `FAILED ...::test_fish_openrouter_glossary_arm_is_not_run_before_any_request[None]` and `[<lambda>]`, `FAILED ...::test_fish_openrouter_old_shape_cache_is_not_reused_and_other_entrant_cache_stays_valid`; examples: glossary arm `assert not run.ok` -> `assert not True`, and old cache `assert len(t.calls) == 1` -> `assert 0 == 1` after `resumed from ...jsonl`.
- Targeted tests (exact command): `PATH="$PWD/.venv/bin:$PATH" pytest tests/test_asr_bakeoff.py -q` -> exit 0; same file without the extra `-q` -> `365 passed in 3.51s`.
- Full suite (exact): `PATH="$PWD/.venv/bin:$PATH" pytest` -> `6316 passed in 323.74s (0:05:23)`, exit 0.
- Gate on the five changed files: `git diff --name-only origin/main | PATH="$PWD/.venv/bin:$PATH" procoder check --paths-from -` -> `procoder gate: 5 clean, 0 unformatted, 0 unchecked, 0 out of scope, 328 hygiene finding(s) (0 blocking)`, exit 0.
- Keyterms-400 guard: the check at `tools/asr_bakeoff.py:2376` (`verbose_json_on_400 and "keyterms" not in reason.casefold()`) stays. After this change no Fish route reaches it (OpenRouter sends no keyterms; the direct route passes `verbose_json_on_400=False`), so it has no live call path on Fish today; it remains as the shared request-layer guard for any future OpenAI-shaped request that sends keyterms, and was not removed.
- Diff touches only Owns files: `tools/asr_bakeoff.py`, `tests/test_asr_bakeoff.py`, `docs/asr-bakeoff/README.md`, `changelog.d/fish-openrouter-fields.md`, `.procoder/todo/20261222-fish-openrouter-fields.md`.
- Commit: no AI trailer, not pushed.

3. Escalations: none.

## Review

a87973d reviewer @ code-reviewer2: PASS, verdict file reviews/20261222-fish-openrouter-fields/reviewer-a87973d.json
criteria 5/5 met
