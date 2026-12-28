# fix: one card that cannot be retimed must not poison the whole episode (#344)

Status: open
Created: 2026-12-28
Type: code
Review: full
Route: liaison
Assigned: coder (dubtitlerr-coder3), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Reason: seen in last night's run; an affected episode gets no subtitle at all.
Owns: generate.py and the module that raises the error, their tests, changelog.d/, this file (Result only)
Checkout: /home/xena/work/dubtitlerr/DubTitlerr-cascade (worktree, branch `fix/cascade-infeasible`, from origin/main)

## Description

Read the repo AGENTS.md first. The error: `cascade infeasible at card N: Xs of a Ys steal will not fit before Zs -- no subtitle written, episode poisoned`. The failing episode's marker, words and QC files are in `/home/xena/work/dubtitlerr/.team/notes/zombie-s01e02/`. They hold real dialogue: read them to reproduce, and keep every line out of the repo, tests and this file; write tests with invented lines.

Find why one steal grows to seconds and cannot fit. Fix the cause if it is a bug. Where a card truly cannot be retimed, degrade that card only (keep the episode, keep timing order and no overlaps), and log it and record it in QC, instead of writing no subtitle. Say whether existing outputs change (and so whether a version bump is needed) and whether an episode already marked `.fail` is retried. Test first: a failing test that reproduces the poisoning.

Before finishing, run `procoder format` on this task file via a temp file, confirm `procoder check` shows 0 unformatted, and commit.

## Acceptance criteria

- [ ] A test with invented words reproduces the poisoning before the fix and passes after it.
- [ ] A card that cannot be retimed is degraded alone, with a logged warning and a QC record; the other cards are unchanged and do not overlap.
- [ ] The saved failing episode produces a subtitle from its words file (checked, not committed).
- [ ] `procoder check` and the Python suite pass.

## Evidence

## Result

### What changed

- `reflow.py` — `time_cards()` now times with a degrading path: when a forward steal cannot fit before `audio_duration`, the asking card is shortened to its feasible slot (`_degrade_card()`; can push its successor by at most one SRT tick plus `MIN_GAP` when there is no positive room at all), the partial cascade is rolled back so other cards stay put, timing order and non-overlap hold, and a `forward_steal_infeasible` record (`unfixable=True, degraded=True`) carries the shift accounting and blocked hop. Feasible input takes the identical existing path.
- `generate.py` — the episode-poisoning `_cascade_infeasible()` path and its `text_stages()` catch are gone; `_record_cascades()` counts each degraded card in the existing `cascade_infeasible` counter, emits a priority `cascade_infeasible` QC event with `degraded=True`, card index, blocked hop and shift accounting, and logs a warning; srt, conf and QC are written normally.
- `tests/test_reflow.py`, `tests/test_generate.py` — invented-words poisoning repros and the new contract tests (degrade-only card, warning, QC record, no `.fail` marker, version-bump replacement).
- `changelog.d/cascade-infeasible.md` — Fixed entry for #344.

### Why one steal grew to seconds

The saved words file's final segment contains a repeated-token hallucination loop (112 tokens, 110 identical, 90 of them zero-duration at the same timestamp 1413.8 s). Grouping splits that cluster into 7 cards in about 0.5 s, each ~55 visible characters with no slack. The first steal is 0.913 s (card 411 needs `MIN_DUR`), but each of the 7 cards has no surplus, so every hop needs its own `MIN_DUR + MIN_GAP`; the cumulative request grows to 8.93 s and hits the 1417.088 s audio end at card 415. That is the cascade rule doing what it documents, not a bug in the rule; the input is collapsed ASR timestamps on a hallucination loop that the downstream hallucination gate would drop, but reflow raised before that gate ran. The fix therefore degrades the blocked card instead of poisoning the episode; on the saved file the repeated loops are then dropped by the normal hallucination gate.

### Existing outputs and version bump

No existing successful output changes: cards that used to time cleanly take the unchanged path (byte-identical), and only inputs that previously raised `CascadeInfeasible` (and wrote no subtitle) now produce subtitles. No `TEXT_VERSION`/`TRANSCRIBE_VERSION` bump is needed. `cascade_infeasible` in QC now counts degraded cards rather than a poisoned episode (same counter, existing event reason, new `degraded` field).

### Already marked `.fail`

An episode with an existing `.dubtitles.fail` marker is still skipped (`skip-prior-crash` in `_preflight_video()`, `None` tier in `_tier_for_file()`); this change does not clear or retry existing markers. The operator removes the marker to retry; this path no longer creates one for cascade failures.

### Acceptance criteria

- [x] A test with invented words reproduces the poisoning before the fix and passes after it — `tests/test_reflow.py::test_infeasible_forward_steal_degrades_only_the_blocked_card` and `tests/test_generate.py::test_infeasible_forward_steal_writes_a_subtitle_with_one_degraded_card`: before the fix the run failed with `CascadeInfeasible: card 1: 0.763s ...` and `process == "cascade-infeasible"`; after the fix both pass.
- [x] A card that cannot be retimed is degraded alone, with a logged warning and a QC record; other cards are unchanged and do not overlap — covered by `test_infeasible_cascade_degrades_one_card_instead_of_failing_the_episode`, `test_infeasible_forward_steal_degrades_only_the_blocked_card` (card 0 shortened to 0.067 s, card 1 stays at 0.15 s with `MIN_GAP` and audio bound), `test_degraded_card_leaves_no_crash_record_and_logs_a_warning`, `test_degraded_card_sidecar_has_the_shift_accounting`, and the property suite `tests/test_reflow_properties.py`.
- [x] The saved failing episode produces a subtitle from its words file (checked, not committed) — ran `generate.text_stages()` in a TemporaryDirectory on `.team/notes/zombie-s01e02/...words.json`: status `ok`, wrote `ep.eng.dubtitles.srt`, `ep.dubtitles.conf.json`, `ep.dubtitles.qc.json`; 404 cards after 15 hallucination drops; 4 degraded-card warnings (cards 411–414) and `cascade_infeasible=4`; no file from that check is in the repo (`git status` shows only the task-owned files).
- [x] `procoder check` and the Python suite pass — `.venv/bin/python -m pytest -q` passed the full suite (100%, 0 failures; Python 3.13.17 venv). Gate output recorded below after task-file formatting.

### Gate output

After formatting this task file through a temp `.md` copy (`procoder format`: already formatted):

```text
$ PATH="$PWD/.venv/bin:$PATH" procoder check --paths-from <changed paths>
gate scope: adopted (.procoder/ is here)
procoder gate: 6 clean, 0 unformatted, 0 unchecked, 0 out of scope, 124 hygiene finding(s) (0 blocking)
```
