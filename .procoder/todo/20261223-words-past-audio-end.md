# fix(reflow): word times past the end of the audio must not crash the episode

Status: open
Created: 2026-12-23
Type: code
Review: full
Route: none
Story: #216 (epic #202, sprint 016)
Assigned: coder2 (code-coder2)
Reason: pulled into sprint 016 to land before Gemini (#207); coder2 found the cause.
Owns: reflow.py, generate.py (only if needed), tests/, changelog.d/, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-tail, branch `fix/words-past-audio-end`

## Description

Read `~/work/code/.team/roles/coder.md`, `AGENTS.md` and `/home/xena/.agents/skills/test-driven-development/SKILL.md`. Your finding from the Fish one-off: `reflow.time_cards()` assumes word starts are inside `audio_duration`; its tail clamp is skipped when `st[-1] >= audio_duration`, and `_cascade()` raises `CascadeInfeasible`. A speech backend can return such times. Fix it in the pipeline. Your reviewer's findings on the one-off apply here too: keep word order and monotonic times, and move only what needs moving. In-range input must produce byte-identical output.

Test first: commit the failing tests alone, record the failing run in Result, then fix and commit. Gate: the module's tests and callers', the full suite once, `git diff --name-only origin/main | PATH=<venv>:$PATH procoder check --paths-from -` (venv /home/xena/work/code/DubTitlerr/.venv). No AI trailers, don't push. Then `touch /home/xena/work/code/.team/notes/words-past-end.done`.

## Acceptance criteria

- [ ] A failing test reproduces the crash before the fix.
- [ ] Word times past the audio end are handled without dropping, changing or reordering words, and every card ends inside the audio.
- [ ] Output for input already inside the audio is unchanged.

## Evidence

## Result

### What changed

- `reflow.py` — added `_clamp_words_to_audio`, `_clamp_groups_to_audio` and `_spread_tail_suffix`. Reflow now clamps word times past `audio_duration` (and zero-duration words at the exact audio end) into the media window before grouping, and `time_cards()` applies the same guard to its groups so direct callers are covered too. Out-of-range times are clamped, overlaps resolved in order, and a trailing zero-duration run is spread over available space; when the last non-zero word already ends at the audio end, it walks backward to find space and redistributes that suffix monotonically up to the audio end. Word text, count and order are unchanged; in-range words return untouched.
- `tests/test_reflow.py` — six tests: crash reproduction from out-of-range tail words, tail clamping without moving earlier source windows, exact-audio-end zero-duration word, direct `time_cards()` group starts past the audio end, out-of-range tail word order/cards inside audio, and byte-identical output for in-range input with `audio_duration`.
- `changelog.d/words-past-audio-end.md` — changelog fragment under `### Fixed`.
- No `generate.py` change was needed.

### Failing run before the fix

- Test-only commit: `dc75383 20261223-words-past-audio-end: failing tests for word times past audio end`.
- `../DubTitlerr/.venv/bin/python -m pytest -q tests/test_reflow.py -k 'past_audio_end or out_of_range_tail or in_range_words_with_audio_duration or word_starts_past_audio_end'` → `4 failed, 1 passed` (the in-range byte-identical guard passed as expected).
  - Crash test: `reflow.CascadeInfeasible: card 2: 0.913s of a 0.913s forward steal does not fit before the end of the audio (5.0s)`.
  - Tail clamp test: last card end `6.03` exceeded `5.0 + EPS`.
  - Direct `time_cards()` test: last card end `6.83` exceeded `5.0 + EPS`.
  - Out-of-range tail test: card end `5.78` exceeded `5.0 + EPS`.
- The later exact-audio-end test failed first against the initial fix (`card end 5.83 > 5.0 + EPS`) and passed after treating zero-duration words at `audio_duration` as needing tail handling.

### Evidence per criterion

- **A failing test reproduces the crash before the fix:** see the failing run above; the synthetic tail reproduces the same `CascadeInfeasible` card/requested/residual shape as the Fish vm102 failure.
- **Out-of-range word times handled without dropping/changing/reordering words, every card inside audio:**
  - `../DubTitlerr/.venv/bin/python -m pytest -q tests/test_reflow.py tests/test_reflow_properties.py` → exit 0 (94 + 242 tests collected, all green).
  - Saved Fish replies replay through current `reflow.reflow(words, segments, audio_duration=1415.808)`: 507 cards, max card end `1415.808`, all cards inside `[0, 1415.808]`, last card `1414.212–1415.808`; before the fix the same input raised `CascadeInfeasible card 508: 0.913s of a 0.913s steal ...`.
  - Word-level check on that replay: only 12 of 2359 word timings changed (first changed index 2347, the trailing suffix), all 2359 word texts unchanged, times non-decreasing, no overlaps.
  - Existing cascade tests for genuinely in-range dense chains still raise `CascadeInfeasible` as before.
- **Output for in-range input unchanged:** `test_reflow_in_range_words_with_audio_duration_are_byte_identical` asserts the exact pre-change card list (source/display times, text, confidence, no_speech_prob, orphan); `test_reflow.py` and `test_reflow_properties.py` remain green.
- **Gate and full suite:**
  - `PATH="$HOME/work/code/DubTitlerr/.venv/bin:$PATH" python -m pytest -q` → exit 0 (6499 tests collected, full suite green).
  - `git diff --name-only origin/main | PATH="$HOME/work/code/DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -` → `4 clean, 0 unformatted, 0 unchecked, 0 out of scope, 69 hygiene finding(s) (0 blocking)` (hygiene are existing docstring/CI/Dockerfile infos; no blocking findings).
- **Commits:** `dc75383` (failing tests), `103f89e 20261223-words-past-audio-end: clamp out-of-range word times to audio`; no AI trailers, no push.

### Escalations

- None.
