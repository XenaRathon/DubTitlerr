# fix(reflow): word times past the end of the audio must not crash the episode

Status: closed 2026-12-24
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

User decision (2026-12-23, away: "keep going with the sprints"; earlier 11-20: extra review rounds are fine): fix rounds after rejections are pre-approved.

## Acceptance criteria

- [x] A failing test reproduces the crash before the fix.
- [x] Word times past the audio end are handled without dropping, changing or reordering words, and every card ends inside the audio.
- [x] Output for input already inside the audio is unchanged.

## Evidence

<!-- close-gate:begin sha256=08fb224b6bde069b68a4be9ea2956f372734cb5910eefc6c93996c8e5fd90b92 -->

Head: 294bfc538f7b815c63d88fa33b492a515d296070
Criteria sha256: 65ee362c0d4173e8e358af5b2d671b93099385c7d1eda289fca1df1176fa8d2e

- reviewer: code-reviewer; review_sha e4d9beb11d3eaeb0dc3884dae30714d99eb9005d; verdict PASS; file /home/xena/work/code/.team/reviews/20261223-words-past-audio-end/reviewer-e4d9beb.json; findings: 0 blocker, 0 should-fix, 1 nit, 1 info
- critic: critic; review_sha f976c2ec403beee890fbba3ee009a7f81ba1a290; verdict PASS; file /home/xena/work/code/.team/reviews/20261223-words-past-audio-end/critic-f976c2e.json; findings: 0 blocker, 0 should-fix, 2 nit, 2 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51483380448/job/159101185248 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51483380448/job/159101185543 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51483380448/job/159101185624 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/159101385902                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51483382396/job/159101186879 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51483382396/job/159101187220 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51483382396/job/159101187204 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51483382396/job/159101187433 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51483382396/job/159101187136 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51483382396/job/159101187166 |

<!-- close-gate:end -->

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

### Critic fix (round 3)

- **F1 fixed in `reflow.py`:** a clamped out-of-range tail can leave a short last card whose predecessor's forward steal would cross the audio end; `_cascade` used to raise `CascadeInfeasible` before the tail clamp ran. `time_cards` now detects a word starting at/past `audio_duration` (`_tail_starts_at_or_past_audio_end`; `reflow()` passes that flag explicitly because it clamps words before grouping), and if a forward steal still raises with a clamped tail, it truncates the cards before the next start/audio end (`_truncate_tail_cards`) and records short cards as `audio_truncated_tail` / `unfixable`, instead of failing the episode. The fallback is accepted only when every card stays positive, ordered and at least `MIN_GAP` apart inside the audio; otherwise the original `CascadeInfeasible` is re-raised. In-range inputs keep `tail_clamped=False` and the existing path, so their output is unchanged; genuinely in-range dense chains still raise.
- **Regression tests in `tests/test_reflow.py`:** `test_reflow_short_card_before_out_of_range_tail_does_not_raise_cascade` (critic's exact `[Hi. 4.7-4.8, Tail. 5.5-5.6]` at 5.0s), `test_reflow_clamped_tail_after_short_cards_does_not_raise_cascade` (larger `[Yes., Hi., A longer sentence., More words here. 5.0-5.6]` at 2.0s), and `test_time_cards_direct_short_card_before_out_of_range_tail_does_not_raise` for direct `time_cards()` callers. All assert word order, positive cards, ends inside the audio, and `MIN_GAP` between cards.
- **Failing run before the fix:** test-only commit `7909d6c 20261223-words-past-audio-end: failing tests for tail cascade`; `PATH="$HOME/work/code/DubTitlerr/.venv/bin:$PATH" python -m pytest -q tests/test_reflow.py -k 'short_card_before_out_of_range_tail or clamped_tail_after_short_cards or time_cards_direct_short_card'` -> `3 failed` (both reflow repros raised `CascadeInfeasible card 3: 1.089s of a 2.928s forward steal ...` / `card 1: 0.813s of a 0.813s forward steal ...`, and direct `time_cards` raised `CascadeInfeasible card 1: 0.813s ...`).
- **Fix commit:** `8fe3b8d 20261223-words-past-audio-end: truncate clamped tail cards instead of raising`; changelog updated.
- **After fix:** `tests/test_reflow.py` + `tests/test_reflow_properties.py` all pass (including the existing in-range byte-identical guard and bounded-audio property tests); targeted callers `tests/test_generate.py`, `tests/test_generate_batch.py`, `tests/test_glossary_asr_bakeoff.py` all pass. Full suite `PATH="$HOME/work/code/DubTitlerr/.venv/bin:$PATH" python -m pytest -q` -> all passed (0 failures, 1 skip as before).
- **Gate:** `git diff --name-only origin/main | PATH="$HOME/work/code/DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -` -> `5 clean, 0 unformatted, 19 unchecked, 0 out of scope, 75 hygiene finding(s) (0 blocking)` (the 19 UNCHECKED are backlog files present on `origin/main` but absent from this branch's older base; no blocking findings).

### Critic fix (round 5)

Outcome: fixed critic `f389d3c` S1 and both behaviour nits N1/N2. Failing tests were committed alone first (`dd8432f`), implementation is `398141d`; no push, no AI trailers.

- **S1 (only tail cards are merged):** added `test_squeezed_tail_merge_touches_only_the_trailing_cards` asserting the full result is `Opening one.`, `Opening two.`, `Hi.`, `Yes. Tail.`, that every card before the merged tail equals the prefix-only `reflow()` output (`cards[:-1] == prefix_cards[:-1]`), and that the merged card holds the last prefix card's words plus the clamped tail word. Extended `test_random_out_of_range_tails_do_not_raise_and_keep_cards_ordered_inside_audio` to compare against prefix-only `reflow()`: every card before the first card containing a clamped tail word must keep the prefix-only grouping, and the remaining prefix tokens (if absorbed) plus all tail tokens must follow in order.
  - Mutation check: temporarily changing `_merge_trailing_group` to merge the FIRST two cards made `test_squeezed_tail_merge_touches_only_the_trailing_cards` fail (`['Opening one. Opening two. Hi. Yes.', 'Tail.']`) and the random-tail property test fail (seed 3: opening card `['A', 'longer', 'sentence.', 'More.', 'A', 'longer', 'sentence.', 'Yes.']` instead of prefix-only `['A', 'longer', 'sentence.']`).
- **N1 (genuine in-range cascade still raises with a past-end word):** added `_word_start_before_audio_end` and `_raise_if_prefix_cascade_infeasible`; `reflow()` now times the in-range prefix (words with start `< audio_duration - EPS`) with the same grouping/merge pass and re-raises its `CascadeInfeasible` before using the tail fallback. `time_cards()` does the same prefix check for direct callers (when `tail_clamped` is inferred from the supplied groups). New tests `test_time_cards_genuine_in_range_cascade_still_raises_with_a_clamped_tail` and `test_reflow_genuine_in_range_cascade_still_raises_with_a_word_past_end` (30 dense five-word sentences, 0.3s apart; prefix raises at card 10 both with and without a trailing word past the end).
- **N2 (lone clamped tail word not spread seconds early):** `_spread_tail_suffix` now spreads the trailing run over at most `len(suffix) * MIN_DUR` ending at `audio_duration` (`window_start = max(prev_end, hi - len(suffix) * MIN_DUR)`), so `[('Hi.', 0-1s), ('End.', 5.0-5.0s)]` at 5.0s gives `End.` at `4.17-5.0` instead of `1.0-5.0`; short gaps still use the whole gap. New test `test_reflow_lone_clamped_tail_word_is_not_spread_back_over_the_whole_silence`.
- **Changelog:** `changelog.d/words-past-audio-end.md` now says squeezed trailing cards merge from the end only, genuine in-range cascades still raise, and a lone clamped tail word starts at most one `MIN_DUR` early.

**Failing run before the fix:** test-only commit `dd8432f` (`20261223-words-past-audio-end: failing tests for tail-only merge, cascade and spread`); `PATH="$HOME/work/code/DubTitlerr/.venv/bin:$PATH" python -m pytest -q tests/test_reflow.py tests/test_reflow_properties.py` -> `3 failed, 349 passed` (N2 `cards[1]["start"] == 1.0` < `5.0 - MIN_DUR`; N1 `time_cards` and `reflow` returned truncated cards instead of raising `CascadeInfeasible`). The S1 unit and property tests passed on baseline and were verified against the first-two merge mutant as above.

**After fix:**

- `python -m pytest -q tests/test_reflow.py tests/test_reflow_properties.py` -> all 352 passed.
- `python -m pytest -q tests/test_reflow.py tests/test_reflow_properties.py tests/test_generate.py tests/test_generate_batch.py tests/test_glossary_asr_bakeoff.py` -> all passed.
- Full suite `PATH="$HOME/work/code/DubTitlerr/.venv/bin:$PATH" python -m pytest -q` -> exit 0, all tests passed (1 skip as before).
- Gate: `git diff --name-only origin/main | PATH="$HOME/work/code/DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -` -> `5 clean, 0 unformatted, 0 unchecked, 0 out of scope, 89 hygiene finding(s) (0 blocking)`.
- Marker: `~/work/code/.team/notes/words-past-end5.done` touched.

## Review

111b339 reviewer @ code-reviewer: REJECT, verdict file reviews/20261223-words-past-audio-end/reviewer-111b339.json
criteria 2/3 met; not met: 2 (F1 (reflow.py:445): _spread_tail_suffix() aborts whenever any earlier zero-duration word sits immediately before an out-of-range tail, leaving the last word pinned at start==end==audio_duration and producing a final card ending 0.83s past audio_duration (reproduced on sorted, non-overlapping input: [mk('Hello.', 0.0, 4.0, 0), mk('mid.', 4.1, 4.1, 1), mk('End.', 6.0, 6.0, 2)] at audio_duration=5.0 -> cards[1].end == 5.83). Otherwise word text, count, order, and monotonic clamping hold across 2000 property trials.)

1. [F1] `reflow.py:445` — should-fix: _spread_tail_suffix() walks idx backward over all trailing zero-duration words regardless of their timestamp, then returns early at line 448 if any word in run has start != hi. Any zero-duration word before an out-of-range tail (e.g. a normal short ASR word or an overlapped word clamped to zero duration) silently disables tail spreading, leaves the tail word pinned at start == end == audio_duration, skips time_cards()'s tail clamp (line 394 requires audio_duration > st[-1] + EPS), and emits a card ending 0.83s past audio_duration. Reproduced on sorted, non-overlapping input: [mk('Hello.', 0.0, 4.0, 0), mk('mid.', 4.1, 4.1, 1), mk('End.', 6.0, 6.0, 2)] with audio_duration=5.0 yields cards[1] = {'source_start': 5.0, 'source_end': 5.0, 'start': 5.0, 'end': 5.83, 'text': 'End.'} (also hit in 4/500 randomized reflow() trials). Fix: add `and abs(out[idx]['start'] - hi) <= EPS` to the first while loop (line 445) so run collects only trailing zero-duration words pinned at hi, and add a regression test with a zero-duration word before the out-of-range tail.
2. [F2] `reflow.py:495` — nit: When audio_duration <= 0 (e.g. -1.0), `min(max(st, 0.0), hi)` clamps start and end to -1.0 (cards[-1] = [-1.0, -0.17]). Return words unchanged when hi <= 0.0 so non-positive durations never synthesize negative timestamps.
3. [F3] `` — info: Checks: git-ro HEAD equals 111b339d3771e797085ea82a915a0fb742c7a710; criteria_sha256 matches 65ee362c...; git-ro status clean; origin/main...111b339 lists only the 4 Owns files; dc75383 verified test-only and failing 4/5 before fix; test_reflow.py + test_reflow_properties.py passed (336 tests); 2000-trial property test on _clamp_words_to_audio verified in-range identity and clamped bounds/monotonicity/order (1188 clamped runs). Full suite (6499 tests) and procoder check (0 blocking) from Result were not re-run in this sandbox.

### Review fix (round 2)

- F1 fixed in `reflow.py`: `_spread_tail_suffix()` now collects only trailing zero-duration words pinned at `hi` (`and abs(out[idx]["start"] - hi) <= EPS`), so a zero-duration word before an out-of-range tail no longer disables spreading. Regression test: `test_reflow_zero_duration_word_before_out_of_range_tail_keeps_cards_inside_audio`.
- F2 fixed in `reflow.py`: `_clamp_words_to_audio()` returns words unchanged when `audio_duration <= 0.0`, so non-positive durations never synthesize negative timestamps. Regression tests: `test_clamp_words_to_audio_non_positive_duration_returns_input_unchanged` and `test_reflow_non_positive_audio_duration_does_not_synthesize_negative_times` (`-1.0`, `0.0`).
- Failing tests committed first: `0140542 20261223-words-past-audio-end: failing tests for tail review fixes` — targeted run was `4 failed` (F1 cards end `5.83` past audio; F2 both non-positive cases raised `CascadeInfeasible` and helper returned negative-clamped copies).
- Fix commit: `918a171 20261223-words-past-audio-end: fix tail review findings`.
- After fix: `pytest -q tests/test_reflow.py tests/test_reflow_properties.py` → exit 0; full suite `PATH="$HOME/work/code/DubTitlerr/.venv/bin:$PATH" python -m pytest -q` → exit 0 (6499 tests collected).

6103da6 reviewer @ code-reviewer: PASS, verdict file reviews/20261223-words-past-audio-end/reviewer-6103da6.json
criteria 3/3 met

1. [F1] `` — info: Checks: git-ro HEAD equals 6103da65c5efef25ecb08dab791f1d885b747e3d; criteria_sha256 matches 65ee362c...; git-ro status clean; origin/main...6103da6 lists only the 4 Owns files; 0140542 verified failing 4/4 before 918a171; round-1 F1 and F2 verified fixed; test_reflow.py + test_reflow_properties.py passed (340 tests); 2000-trial property test clean. Full suite (6499 tests) from Result was not re-run in this sandbox.

5565d41 reviewer @ code-reviewer: REJECT, verdict file reviews/20261223-words-past-audio-end/reviewer-5565d41.json
criteria 2/3 met; not met: 2 (F1 (reflow.py:474): the critic's two exact repros now pass without dropping or reordering words, and non-raising outputs stay inside audio_duration with MIN_GAP. However, when clamping puts an out-of-range tail word within < MIN_GAP (0.083s) of the previous card's start, _truncate_tail_cards() cannot separate them, _fallback_times_valid() returns False, and CascadeInfeasible is re-raised — crashing episodes whose in-range prefix alone succeeds (559/10000 random trials with a single tail word; 1553/10000 with 1-3 tail words).)

1. [F1] `reflow.py:474` — should-fix: Clamped out-of-range tails still raise CascadeInfeasible when less than MIN_GAP (0.083s) remains per trailing card. Because _truncate_tail_cards() keeps every group at its clamped start, any squeezed pair with st[j+1] - st[j] < MIN_GAP fails _fallback_times_valid() and re-raises CascadeInfeasible. Reproduced on valid prefixes where reflow(prefix, ..., audio_duration=hi) succeeds alone: (a) single tail word — [('Hi.', 7.994, 8.734), ('Yes.', 9.876, 9.958), ('Tail.', 10.3, 10.6)] at audio_duration=10.0s raises CascadeInfeasible('card 2: 0.831s of a 0.831s forward steal does not fit before the end of the audio (10.0s)') (559/10000 random trials with 1 tail word); (b) multi-word tail — [('Hi.', 1.686, 1.774), ('More.', 2.084, 2.495), ('Tail.', 2.657, 3.120), ('End.', 3.222, 3.614)] at audio_duration=2.0s spreads 3 tail words over 0.226s (0.0753s each < 0.083s) and raises CascadeInfeasible('card 1: 0.825s of a 0.825s forward steal does not fit before the end of the audio (2.0s)') (1553/10000 random trials with 1-3 tail words). Fix: when tail_clamped is True and _fallback_times_valid() fails, merge squeezed trailing groups into the preceding card (or move squeezed starts earlier inside the available tail space) before timing, keeping all words in order, positive durations, MIN_GAP spacing, and ends <= audio_duration.
2. [F2] `reflow.py:381` — nit: In _truncate_tail_cards(), `if end <= start + EPS: end = min(audio_duration, start + MIN_GAP)` does not clamp against st[j + 1] (only caught downstream when _fallback_times_valid() rejects the overlap and re-raises).
3. [F3] `` — info: Checks: git-ro HEAD equals 5565d412a5694c5e079e87698b3a1508dfa8d326; criteria_sha256 matches 65ee362c...; git-ro status clean; diff origin/main...HEAD touches only the 4 Owns files; test-first commit 7909d6c verified test-only (tests/test_reflow.py). Both critic F1 repros verified fixed (small: [('Hi.', 4.7, 4.717), ('Tail.', 4.8, 5.0)]; larger: [('Yes.', 0.05, 0.217), ('Hi.', 0.3, 0.617), ('A longer sentence.', 0.7, 1.617), ('More words here.', 1.7, 2.0)]). EPS is 1e-6 so start >= hi - EPS will not false-trigger on normal in-range cascades. In-range dense cascade still raises as expected. test_reflow.py + test_reflow_properties.py passed (343 passed). Full suite and procoder check from Result were not re-run in this sandbox.

### Review fix (round 4: merge squeezed clamped tail cards)

- **Approach changed from `_truncate_tail_cards`-only fallback to merging trailing cards until the clamped tail is feasible** (`reflow.py`):
  - `_tail_clamp_record` factors the unfixable tail record used by all short-card paths.
  - `_truncate_tail_cards` now also clamps a degenerate fallback end against the next-card `limit` (reviewer 5565d41 F2 nit), not just `audio_duration`.
  - `_time_cards_once` holds the existing timing/cascade logic for already-clamped groups.
  - `_merge_trailing_group` merges the last card into its predecessor, creating new lists so caller-owned groups are never mutated.
  - `_fit_tail_groups_to_audio` retries `_time_cards_once` and, whenever a clamped tail still raises or fails `_fallback_times_valid` (positive durations, `MIN_GAP` gaps, ends inside the media), merges the last card into the previous one and retries. Every iteration reduces the group count by one, so it terminates at one card at worst; every word stays in order and no earlier in-range card is touched until the tail cannot fit without it.
  - `_repair_single_tail_times` guarantees the final surviving tail card is positive and inside `[0, audio_duration]` and records it as unfixable when short.
  - `time_cards()` applies the merge only when a word starts at/past the audio end (`tail_clamped`, positive duration), and documents that direct callers can receive fewer timings than input groups for a squeezed clamped tail. `reflow()` uses the same fitted groups before assembling cards/source windows so merged text keeps every word in order.
  - In-range inputs keep the existing path byte-for-byte; genuine in-range dense cascades still raise `CascadeInfeasible` (existing tests `test_infeasible_cascade_raises_rather_than_emitting_junk`, `test_reflow_threads_audio_duration_into_the_cascade`, `test_a_successful_steal_records_only_what_it_can_measure` remain green).
- **Tests (failing tests committed first in `9706fd6`):**
  - `tests/test_reflow.py`: `test_reflow_squeezed_clamped_tail_merges_trailing_cards_instead_of_raising` with both reviewer-5565d41 F1 repros (single tail word at 10.0s and multi-word tail at 2.0s), and `test_time_cards_direct_squeezed_tail_merges_trailing_groups` asserting no caller-group mutation, fewer timings, and valid spacing/ends.
  - `tests/test_reflow_properties.py`: `test_random_out_of_range_tails_do_not_raise_and_keep_cards_ordered_inside_audio` (200 seeded random out-of-range tails: no raise, every word preserved in order, non-empty cards with `start < end`, non-negative starts, ends `<= audio_duration + EPS`, strictly ordered starts and `MIN_GAP` gaps) and `test_random_in_range_inputs_with_audio_duration_match_unbounded_output` (in-range parity).

**Failing run before the fix:** test-only commit `9706fd6` (`20261223-words-past-audio-end: failing tests for squeezed tail merging`):

- `python -m pytest -q tests/test_reflow.py -k 'squeezed_clamped_tail or direct_squeezed_tail'` -> `3 failed` (`CascadeInfeasible` card 2 at 10.0s, card 1 at 2.0s, and direct `time_cards` card 2 at 10.0s).
- `python -m pytest -q tests/test_reflow_properties.py -k 'random_out_of_range or random_in_range'` -> `1 failed, 1 passed` (property failed with `CascadeInfeasible` card 4 at 2.989s).

**Evidence after the fix:**

- `python -m pytest -q tests/test_reflow.py tests/test_reflow_properties.py` -> `348 passed`.
- `python -m pytest -q tests/test_reflow.py tests/test_reflow_properties.py tests/test_generate.py` -> `464 passed`.
- Full suite `PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" python -m pytest -q` -> exit 0.
- Scratch verification against origin/main: 9,996 random in-range cases with `audio_duration` matched origin/main output except the documented exact-audio-end zero-duration boundary; 20,000 sorted out-of-range-tail trials with feasible prefixes produced no raise and satisfied all output invariants.
- `ruff check reflow.py tests/test_reflow.py tests/test_reflow_properties.py` -> `All checks passed!`; `procoder format` clean on all changed files.
- Gate: `git diff --name-only origin/main | PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -` -> `5 clean, 0 unformatted, 0 unchecked, 0 out of scope, 84 hygiene finding(s) (0 blocking)`, exit 0 (`/tmp/tail-gate2.txt`)
- Commits: `9706fd6` (failing tests), `4928728` (`20261223-words-past-audio-end: merge squeezed clamped tail cards until the tail fits`), `dde66b7` (merge `origin/main` to keep the branch current for the gate scope); no push, no AI trailers.

### Escalations

- None. Reviewer 5565d41 F1 and F2 nit are addressed; no production files outside `Owns:` changed.

8dfd248 reviewer @ code-reviewer: PASS, verdict file reviews/20261223-words-past-audio-end/reviewer-8dfd248.json
criteria 3/3 met

1. [F1] `reflow.py:867` — nit: reflow() calls _fit_tail_groups_to_audio() and then calls time_cards(..., tail_clamped=tail_clamped), which calls _fit_tail_groups_to_audio() a second time. Harmless because the second call is idempotent on already-fitted groups, just redundant.
2. [F2] `reflow.py:475` — info: Card-limit breach report from the 20,000-trial random out-of-range tail attack (69,286 total cards, MAX_DUR=7.0, MAX_CHARS=84, MAX_CPS=17.0, MIN_DUR=0.83): over_dur=0; over_card_chars=3,507 (max 219 chars when up to 6 long trailing phrases are crammed into the tail); over_cps=36,324 (max 175,000.0 cps on synthetic hi=0.05s; 80.6 cps on the 10.0s single-tail repro); under_min_dur=31,003 (recorded as audio_truncated_tail / unfixable: True). These breaches are unavoidable when preserving every word inside [0, audio_duration] without dropping text.
3. [F3] `` — info: Checks: git-ro HEAD equals 8dfd2485cedc55e17122902c0c6a77aa0436f2b6; criteria_sha256 matches 65ee362c...; git-ro status clean; diff origin/main...HEAD stays inside Owns (5 files); round-3 F2 nit fixed (reflow.py:400 clamps degenerate end against limit); test-first commit 9706fd6 verified test-only (tests/test_reflow.py, tests/test_reflow_properties.py); test_reflow.py + test_reflow_properties.py passed (348 passed). Full suite and procoder check from Result were not re-run in this sandbox.

e4d9beb reviewer @ code-reviewer: PASS, verdict file reviews/20261223-words-past-audio-end/reviewer-e4d9beb.json
criteria 3/3 met

1. [F1] `reflow.py:581` — nit: When time_cards() is called directly with explicit tail_clamped=True, it skips _raise_if_prefix_cascade_infeasible() because inferred_tail is False (intended for reflow(), which already ran the prefix check on pre-clamped words). Direct callers should leave tail_clamped=None unless they already ran the prefix check.
2. [F2] `` — info: Checks: git-ro HEAD equals e4d9beb11d3eaeb0dc3884dae30714d99eb9005d; criteria_sha256 matches 65ee362c...; git-ro status clean; diff origin/main...HEAD stays inside Owns (5 files); test-first commit dd8432f verified test-only (+90/-1); test_reflow.py + test_reflow_properties.py passed (352 passed). S1 mutation probe (merge first two cards) caught by both test_squeezed_tail_merge_touches_only_the_trailing_cards (AssertionError) and test_random_out_of_range_tails_do_not_raise_and_keep_cards_ordered_inside_audio (AssertionError). Lone clamped tail word verified at 4.17-5.0s. Note on random-tail probe: 93/4610 trials differed in final-card grouping from prefix-only because _spread_tail_suffix() redistributed the trailing zero-duration suffix (splitting the last prefix card into individual word slots, never merging opening cards). Full suite and procoder check from Result were not re-run in this sandbox.

f976c2e critic @ critic: PASS, verdict file reviews/20261223-words-past-audio-end/critic-f976c2e.json
criteria 3/3 met
prior findings: F1 confirmed, F2 confirmed

1. [N3] `` — nit: Branch commits are still titled '20261223-words-past-audio-end: ...', not Conventional Commits; a conventional squash-merge title fixes this. Carried over from the previous critic round.
2. [N4] `reflow.py:641` — nit: Residual, pre-existing behaviour reduced (not introduced) this round: _spread_tail_suffix() walks back over words that end at audio_duration and redistributes them together with the clamped tail, so an in-range-start word whose end was clamped to the audio end can be re-timed earlier. [('Hi.', 0-1), ('Okay.', 4.5-5.2), ('Tail.', 6.0-6.0)] at 5.0 s now gives 'Okay.' 3.34-4.17 and 'Tail.' 4.253-5.0 (f389d3c gave 'Okay.' 1.0-2.917), 1.16 s before 'Okay.' is spoken. Words, order and bounds stay valid. Reviewer e4d9beb F2 noted the same spread effect.
3. [I1] `` — info: Checks: git-ro HEAD equals f976c2ec403beee890fbba3ee009a7f81ba1a290; git-ro status clean; origin/main...f976c2e touches only the 5 Owns files; f389d3c..f976c2e touches reflow.py, tests/test_reflow.py, tests/test_reflow_properties.py, changelog.d and the task file; e4d9beb..f976c2e is the task file only (reviewer e4d9beb checked the same code). Reviewer F1 nit stands: time_cards() called directly with explicit tail_clamped=True skips the prefix check (reflow() runs it itself); direct callers should pass tail_clamped=None unless they already ran it. Full suite and procoder check from Result were not re-run here (the previous critic round ran the full suite on f389d3c: 6510 passed, 1 skipped); the round-5 diff is confined to reflow.py and its tests.
4. [I2] `` — info: All break attempts kept word text and order and every card inside [0, audio_duration] with MIN_GAP spacing and positive duration: dense random tails, direct time_cards groups, realistic episodes, tiny audio_duration, and in-range parity against origin/main. Mutation probes: merge-first-two mutant caught by both S1 tests; prefix-check-disabled mutant caught by both N1 tests; spread restored to the pre-N2 window caught by the N2 test.
