# fix: one card that cannot be retimed must not poison the whole episode (#344)

Status: closed 2026-12-28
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

- [x] A test with invented words reproduces the poisoning before the fix and passes after it.
- [x] A card that cannot be retimed is degraded alone, with a logged warning and a QC record; the other cards are unchanged and do not overlap.
- [x] The saved failing episode produces a subtitle from its words file (checked, not committed).
- [x] `procoder check` and the Python suite pass.

## Evidence

<!-- close-gate:begin sha256=321294eb0ba10ff2619366fe66200c85d0889b36911db440e4756d1a56096a06 -->

Head: 8afcc26e728f03e77c41fe1a6851d709ea9ce252
Criteria sha256: 49405aa0cd9c4aafb1669690009a6003427708cfaae253e26870e90c975a8603

- reviewer: dubtitlerr-reviewer; review_sha ca5026fab1f88bf0663d77337da2059528e40783; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261228-cascade-infeasible/reviewer-ca5026f.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info
- critic: dubtitlerr-critic; review_sha ca5026fab1f88bf0663d77337da2059528e40783; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261228-cascade-infeasible/critic-ca5026f.json; findings: 0 blocker, 0 should-fix, 2 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52332622241/job/161855325550 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52332622241/job/161855326058 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52332622241/job/161855326163 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/161855638575                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52332628866/job/161855337859 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52332628866/job/161855338761 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52332628866/job/161855338361 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52332628866/job/161855338486 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52332628866/job/161855338336 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52332628866/job/161855338560 |

<!-- close-gate:end -->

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

### Fix round (R1)

- `reflow.py` — added `_fit_degraded_groups()`: it times with degradation and merges trailing cards backward until every timing is positive, ordered, inside `audio_duration` and at least `MIN_GAP` apart. `reflow()` and `time_cards()` both use it, so dense degraded cards squeezed against the audio end are merged instead of overlapping; every word stays in order.
- Tests added first and failing before the fix: `tests/test_reflow.py::test_several_degraded_cards_at_the_audio_end_never_overlap` and `...through_reflow_never_overlap`; property coverage over many inputs in `tests/test_reflow_properties.py::test_degraded_cards_at_the_audio_end_never_overlap_across_random_inputs` (300 seeds) and `...through_reflow_keep_words_and_gaps` (120 seeds). Both the direct example and the property tests now pass, as do the full Python suite and `procoder check` (0 unformatted, 0 blocking).

## Review

975dab9 reviewer @ dubtitlerr-reviewer: REJECT, verdict file reviews/20261228-cascade-infeasible/reviewer-975dab9.json
criteria 3/4 met; not met: 2 (Degraded card is logged and recorded in QC (verified in generate._record_cascades and on the saved episode, which logged 4 warnings and returned status ok), and a single-card degrade keeps order. However _degrade_card (reflow.py:437-447) clamps its pushed successor target to audio_duration - DEGRADED_MIN_DUR and then forces en[j] = max(floor, ...) (and the last card en[j] = max(end, floor)), so dense cards near the audio end can be given identical or overlapping (start, end) spans — see finding R1. Reproduced through reflow.reflow() itself (two consecutive cards both (4.999, 5.0)).)

1. [R1] `reflow.py:444` — blocker: Degraded cards near audio_duration can overlap each other, violating the criterion that the degraded card's neighbours do not overlap (and the brief's no-overlaps requirement). In _degrade_card, when the successor is pushed and target is capped at max_next = audio_duration - DEGRADED_MIN_DUR (lines 437-440), limit = st[j+1] - MIN_GAP is below floor so en[j] = max(floor, min(need, limit)) sets en[j] = floor anyway (line 444); subsequent degraded cards near the end are all given floor = audio_duration - 0.001, ending at audio_duration (lines 445-447 and the tail clamp at line 559). Concrete in-range input (words inside [0, 10], tail_clamped False): time_cards on 3 single-word groups of 11-char-token text with starts [9.915, 9.93, 9.99] and audio_duration=10.0 returns [(9.915, 9.916), (9.999, 10.0), (9.999, 10.0)] — cards 1 and 2 fully overlap. Also reproduced through the full reflow.reflow() grouping pipeline (consecutive cards both (4.999, 5.0), and repeated gap deficits below MIN_GAP in ~12% of dense-tail random trials). Needs a non-overlapping degradation for cards squeezed against audio_duration (e.g. merging cards that cannot each hold even one tick inside the remaining window, or pulling the asking card's end back without forcing floor above its slot).

ca5026f reviewer @ dubtitlerr-reviewer: PASS, verdict file reviews/20261228-cascade-infeasible/reviewer-ca5026f.json
criteria 4/4 met

ca5026f critic @ dubtitlerr-critic: PASS, verdict file reviews/20261228-cascade-infeasible/critic-ca5026f.json
criteria 4/4 met

1. [N1] `reflow.py:676` — nit: When time_cards() invokes _fit_degraded_groups() and trailing cards merge, it discards _groups and returns fewer timings than input groups (verified: 3 groups -> 2 timings on R1 input; 7 -> 6 on a mid-episode dense cluster). reflow() calls _fit_degraded_groups() directly and no other non-test caller calls time_cards(), so production is safe; documenting that len(times) <= len(groups) prevents future zip(groups, times) callers from dropping trailing words.
2. [N2] `reflow.py:576` — nit: When an infeasible dense cluster sits in the middle of an episode before normal tail cards, _fit_degraded_groups() merges the trailing card backward until timings validate (verified: 5 zero-duration cards at 1.0s + 2 cards at 1.2s/1.31s merged the last card). Timings stay valid, non-overlapping, and word-preserving, so this is non-blocking.
3. [I1] `reflow.py:1` — info: Reviewer verdict reviewer-ca5026f.json confirmed against REVIEW_SHA ca5026fab1f88bf0663d77337da2059528e40783 and criteria_sha256; it carried 0 findings so prior is empty.
