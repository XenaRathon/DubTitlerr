# fix(tools): duplicated and offset caption cues must not count as missed names (#229)

Status: closed 2026-12-28
Created: 2026-12-27
Type: code
Review: single
Route: none
Assigned: coder (dubtitlerr-coder3), reviewer: (dubtitlerr-reviewer)
Reason: a hand check of the rescored run found the figure still understated by scoring faults.
Owns: tools/name_accuracy.py, tools/repair_name_score.py, their tests, changelog.d/, this file (Result only)
Checkout: /home/xena/work/dubtitlerr/DubTitlerr-namecue (worktree, branch `fix/name-score-cues`, stacked on `fix/name-score-captions`)

## Description

Read the repo AGENTS.md first. The hand check is in `/home/xena/work/dubtitlerr/.team/notes/name-run-2/` (`handcheck.md`, `sample-classification.json`, `detail.jsonl`). Those files hold or point at real dialogue: keep every line out of the repo, tests and this file; use invented lines.

Fix:

1. A reference track with identical cues at the same times (one episode has 291 exact duplicates) counts each spoken name twice.
2. A reference track can sit a fixed time away from the video (one is about 11 s off). A source may state that offset; the report says which offset each source used. Do not guess it silently: if the script can detect that a track does not line up, it says so.
3. The sampled faults from spacing, plural and possessive forms of a listed name (not nicknames: those belong in the name list's aliases).

Scoring changes must not alter any model request: a rerun over saved replies calls nothing. Raise the scoring version. Before finishing, run `procoder format` on this task file via a temp file and confirm `procoder check` shows 0 unformatted. If `git commit` is refused by the gate time limit, leave the changes staged and say so.

## Acceptance criteria

- [x] Identical duplicate cues count once, a stated offset is applied and reported, and the listed form variants match, each with a test written first.
- [x] A rerun over the saved replies makes no model call; Result states the new pooled and per-episode figures and the offset used.

## Evidence

<!-- close-gate:begin sha256=33cec253e1cac44c3451be7d91398c1f02cb756d83c666c0a82ceeb6e2b4baf1 -->

Head: 5daf826339005b1fcc6f14ea340bb99b5605b54b
Criteria sha256: c68afaec5f2c75696269befd425cf65c815885e32c286d9e25609af4de60bec0

- reviewer: dubtitlerr-reviewer; review_sha 579d1b744fb0559ecbf0419ef308e4a616f700d6; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261227-name-score-cues/reviewer-579d1b7.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52293775769/job/161723473752 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52293775769/job/161723473939 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52293775769/job/161723473510 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/161723710041                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52293780540/job/161723481262 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52293780540/job/161723481219 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52293780540/job/161723481184 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52293780540/job/161723481041 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52293780540/job/161723481162 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52293780540/job/161723480647 |

<!-- close-gate:end -->

## Result

**What changed**

- `tools/repair_name_score.py`: `present_indices()` now matches spacing, plural and possessive forms of each listed name/alias (`Beast Folk` for `Beastfolk`, `Joestars` for `Joestar`, `Joestar's`/`Joestars'`); nicknames and other listed characters' names are not aliased.
- `tools/name_accuracy.py`: `SCORING_VERSION = 3`; exact duplicate reference cues at the same times count once; a manifest `reference_offset_s` (positive = reference cues later than cards) is subtracted from reference cue times for scoring only and reported per source; a shared-word correlation detects a misaligned track and reports it instead of guessing (unshifted fire-force gives detected +10.75 s and `reference_misaligned: true`). Model prompts and request keys are untouched. Detail `ref` now shows the deduplicated/offset reference text.
- `tests/test_repair_name_score.py`, `tests/test_name_accuracy.py`: tests written first for spacing/plural/possessive matches (including no nickname aliasing), duplicate cues, offset application/reporting and misalignment detection, and end-to-end form variants.
- `changelog.d/name-score-cues.md`: fixed entry for #229.
- `.procoder/todo/20261227-name-score-cues.md`: this Result.

**Evidence**

- TDD RED: 4 new tests failed first (variant match, duplicate cues, offset/reporting, end-to-end variants). After implementation: `.venv/bin/python -m pytest -o addopts= -q tests/test_repair_name_score.py tests/test_name_accuracy.py` -> `28 passed in 0.47s`, EXIT=0. Full suite: `.venv/bin/python -m pytest -o addopts= -q` -> `7399 passed, 1 skipped, 3 warnings in 432.75s`, EXIT=0.
- Criterion 1: `test_spacing_plural_and_possessive_listed_name_forms_match`, `test_identical_duplicate_reference_cues_count_once`, `test_reference_offset_is_applied_reported_and_misalignment_is_detected`, `test_name_list_form_variants_match_in_the_finished_text` pass.
- Criterion 2: offline rerun over `.team/notes/name-run-2/replies.jsonl` with the key env var `NAME_SCORE_CUES_MISSING` unset and a temporary manifest copy adding `fire-force-s02e01.reference_offset_s = 11.0` -> EXIT=0, report `scoring_version: 3`, `replies: {reused: 808, called: 0}` (any cache miss would have failed on the missing key; no model call).
- Offset used: `fire-force-s02e01` 11.0 s (detected 10.75 s, aligned); all other sources 0.0 s (detected -1.0, 0.75, -0.5, 1.25, -0.5, 1.25 s, all aligned). Report contains `reference_offset_s`, `reference_detected_offset_s`, `reference_misaligned`, `reference_alignment_note`, and markdown table `## Reference track timing`.
- New figures (scoring v3): per episode, `names right / wrong / added not spoken / net`:
  - chainsmoker-cat-s01e01: 11 / 1 / 1 / 4 (fixed 5, broken 0, inserted 1, missed 1, unchanged 6)
  - fire-force-s02e01: 38 / 11 / 1 / 1 (fixed 3, broken 1, inserted 1, missed 10, unchanged 35)
  - frieren-s01e19: 11 / 19 / 0 / 7 (fixed 7, broken 0, inserted 0, missed 19, unchanged 4)
  - jojo-s01e01: 65 / 49 / 0 / 3 (fixed 3, broken 0, inserted 0, missed 49, unchanged 62)
  - marriagetoxin-s01e01: 18 / 10 / 0 / 3 (fixed 3, broken 0, inserted 0, missed 10, unchanged 15)
  - one-pace-s01e01: 50 / 16 / 0 / 13 (fixed 13, broken 0, inserted 0, missed 16, unchanged 37)
  - one-piece-s23e01: 32 / 21 / 2 / 7 (fixed 9, broken 0, inserted 2, missed 21, unchanged 23)
  - pooled: 225 / 127 / 4 / 38 (fixed 43, broken 1, inserted 4, missed 126, unchanged 182). Before (scoring v2): pooled 203 / 181 / 6 / 35.
- Gate: `procoder check` on the formatted tree -> `5 clean, 0 unformatted, 0 unchecked, 0 out of scope, 0 blocking`, EXIT=0; task file formatted through a temp file.

**Escalations**

- `.team/notes/name-lists/sources.json` is outside `Owns:` and was not edited; the offline figures use a temp manifest with the fire-force offset stated above. A run on the unmodified manifest will score fire-force at offset 0 and report it as misaligned (detected 10.75 s), by design.
- `docs/AGENT-GUIDE.md` still carries its earlier description of `tools/name_accuracy.py` (outside `Owns:`).
- Two remaining inserted counts are irregular ASR spelling variants, not spacing/plural/possessive forms; those belong in the name list aliases rather than fuzzy name matching, so they stay as inserted.
- Commit: `git commit` was refused by the gate's 2-minute time limit (`procoder gate: the gate did not finish within 2m0s, so this commit was NOT checked`); direct `procoder check` is clean (0 blocking, 0 unformatted), and all changes are left staged.

## Review

579d1b7 reviewer @ dubtitlerr-reviewer: PASS, verdict file reviews/20261227-name-score-cues/reviewer-579d1b7.json
criteria 2/2 met
