# fix: distant repeats must not merge into one card, and a dash change must not drop or double words

Status: open
Created: 2026-12-28
Type: code
Review: full
Route: liaison
Assigned: coder (dubtitlerr-coder), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Reason: both damage subtitles on every run, and a later fix does not repair episodes already made.
Owns: hallucination.py, punctuation.py, tests/, changelog.d/, this file (Result only)
Checkout: /home/xena/work/dubtitlerr/DubTitlerr-cards (worktree, branch `fix/collapse-and-dashes`, from origin/main)

## Description

Read the repo AGENTS.md first. Audit items 15 and 18, both reproduced by a second model: see those rows in `/home/xena/work/dubtitlerr/.team/notes/audit-20261228.md` and `audit-verify-critic.md`.

1. `hallucination.py` around 200-218 (`collapse_runs`): identical consecutive cards are merged with no check on the time between them, so the same short line said at 10 s and 130 s can become one two-minute card. Merge only what is a real repetition loop; choose the gap rule from how the loop hallucinations it exists for actually look, and say why.
2. `punctuation.py` around 142-161 and 243-259: adding or removing a dash changes the token count and words are dropped or doubled. Every input word must come out exactly once, in order.

Tests first, with invented lines. Say whether already processed episodes are affected and whether a TEXT_VERSION bump would be needed to redo them, but do NOT bump it: a bump would reprocess the whole library while its storage is failing. Before finishing, run `procoder format` on this task file via a temp file, confirm `procoder check` shows 0 unformatted, and commit.

## Acceptance criteria

- [ ] Identical cards far apart stay separate, a real repetition loop still collapses, each with a test.
- [ ] A dash added or removed never drops, doubles or reorders a word, shown over many inputs.
- [ ] Result states the effect on existing episodes; no version is bumped.
- [ ] `procoder check` and the Python suite pass.

## Evidence

## Result

### What changed

- `hallucination.py` — added `COLLAPSE_MAX_GAP = 1.0`; `collapse_runs` now extends an identical-card run only while the gap between consecutive cards is at most that. A real repetition loop still collapses (first start, last end); identical cards far apart stay separate. Gap chosen from the saved loop evidence: its consecutive loop cards are packed at 0.083 s (`reflow.MIN_GAP`) with several near-zero-duration cards, while the reported real repeats are minutes apart; 1 s is well above a loop's gap and well below a real repeat's.
- `punctuation.py` — `_apply` now tokenizes both the model answer and each word dict's text with `_split_dashes`, the same dash separators the guard (`accept_restoration`) counts, so an added or removed en/em dash no longer drops, doubles or reorders a word.
- `tests/test_hallucination.py` — tests for far-apart identical cards staying separate, a contiguous loop still collapsing, and a run breaking at a large gap.
- `tests/test_punctuation.py` — tests for an added em-dash, a removed em-dash, and a 300-case deterministic sweep over invented lines, multi-word word dicts, dash-joined originals, and added/removed/moved dashes.
- `changelog.d/collapse-and-dashes.md` — Fixed entries for both bugs.

### Existing episodes and version

Already-processed episodes are not repaired by this change: both fixes live in the text stage, and `TEXT_VERSION` stays 12 (`common.py:447`) because it was not bumped as instructed. Stamped episodes keep their existing output; redoing them would need a `TEXT_VERSION` bump (or a per-episode re-derive), which would mark the whole library text-stale while its storage is failing. No contract change.

### Evidence

- Tests first: before the fixes the new tests failed with 5 failures (far-apart merge, large-gap run, added dash, removed dash, sweep); the contiguous-loop test passed. After the fixes: `.venv/bin/python -m pytest -q tests/test_punctuation.py tests/test_hallucination.py` — all pass.
- Criterion 1: `tests/test_hallucination.py::test_collapse_runs_leaves_identical_cards_far_apart_separate`, `test_collapse_runs_collapses_a_contiguous_repetition_loop`, `test_collapse_runs_breaks_a_run_at_a_large_gap` pass, with all prior collapse/repeat-loop tests. Saved-loop check (`.team/notes/zombie-s01e02` words via `reflow.reflow`): 8 loop cards, all 7 consecutive gaps 0.083 s, durations `[3.297, 0.001, 0.001, 0.001, 0.001, 0.83, 0.83, 0.83]`.
- Criterion 2: `tests/test_punctuation.py::test_added_em_dash_neither_doubles_nor_drops_a_word`, `test_removed_em_dash_neither_doubles_nor_drops_a_word`, and `test_dash_added_or_removed_keeps_every_word_once_in_order_over_many_inputs` (300 generated accepted cases, output word sequence equals input word sequence) pass.
- Criterion 3: `grep -n "^TEXT_VERSION" common.py` → `447:TEXT_VERSION = 12`; no version bump, and only owned files changed.
- Criterion 4: full suite `.venv/bin/python -m pytest -q -o addopts=""` → `7507 passed, 1 skipped, 9 warnings in 119.20s (0:01:59)`.
- Gate: task file formatted with `procoder format` via a temp file; `procoder check` over the changed files reports `0 unformatted`, `0 blocking`.

### Escalations

None.
