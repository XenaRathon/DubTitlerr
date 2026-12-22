# fix(tools): the Fish OpenRouter route sends a field the service rejects, and offers an arm it cannot run

Status: open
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

- [ ] The OpenRouter Fish request sends neither `diarize` nor `keyterms[]`, and word timestamps from a verbose_json reply appear in the report.
- [ ] The glossary arm on a namespaced id sends no request and is recorded NOT RUN with the reason and the direct id.
- [ ] A rerun does not reuse text-only records from the old request shape; other entrants' caches are unaffected.
- [ ] The direct Fish route is unchanged; the README says what each route supports; one changelog fragment; the diff touches only Owns files.
- [ ] The full suite and `procoder check` on the changed files pass.

## Evidence

## Result

(worker fills)
