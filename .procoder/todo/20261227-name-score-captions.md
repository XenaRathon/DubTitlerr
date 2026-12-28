# fix(tools): caption labels and neighbouring lines must not count as missed names (#229)

Status: closed 2026-12-28
Created: 2026-12-27
Type: code
Review: single
Route: none
Assigned: coder (dubtitlerr-coder3), reviewer: (dubtitlerr-reviewer)
Reason: the first real run of tools/name_accuracy.py scores caption artefacts as missed names, so its figure cannot set a target.
Owns: tools/name_accuracy.py, tools/repair_name_score.py, their tests, changelog.d/, this file (Result only)
Checkout: /home/xena/work/dubtitlerr/DubTitlerr-namefix (worktree, branch `fix/name-score-captions`, from origin/main)

## Description

Read the repo AGENTS.md first. The first run's output is in `/home/xena/work/dubtitlerr/.team/notes/name-run-1/` (`detail.jsonl`, one row per card). It holds real dialogue: read it, and keep every line of it out of the repo, tests and this file. Use invented lines in tests.

Two causes of false misses:

1. Caption reference tracks carry speaker labels and sound cues (`[NAME]`, `[NAME laughing]`, `(sighs)`, `NAME:` at the start of a line). They are not spoken and must not count. About a third of the first run's misses are names that appear only inside brackets.
2. A card is scored against every reference line that overlaps it in time, so a name from the previous or next line counts against it. Count each spoken name in the reference once, against the cards that could hold it taken together; it is right if any of them has it. "Added but not spoken" needs the same care: a name the card has and a neighbouring reference line has is not invented.

Also make the reference-spelling mismatch check quiet enough to read: it currently pairs ordinary words with unrelated names (`Damn` with a short name, `HOME` with another), flagging every source.

Scoring changes must not alter any model request, so a rerun with the same saved replies calls nothing. Reports from before and after are not comparable; the report says which scoring version made it, and `compare` refuses two different versions.

Before finishing, run `procoder format` on this task file via a temp file, then confirm `procoder check` shows 0 unformatted. If `git commit` is refused by the gate time limit, leave the changes staged and say so.

## Acceptance criteria

- [x] Speaker labels and sound cues never count as spoken names, with tests written first.
- [x] A name spoken once counts once, not against each overlapping card; a neighbouring line's name is neither a miss nor an invention.
- [x] A rerun over saved replies makes no model call, the report carries a scoring version, and `compare` refuses mixed versions.
- [x] Result gives the before and after figures recomputed from the first run's `detail.jsonl` where possible, without quoting any line.

## Evidence

<!-- close-gate:begin sha256=74bc32e07b99de964d67187ebc515b10b53610ba078a821539cc8a1c3dcd97b1 -->

Head: 78851b267541a50ed2d987e76089a2e4c409537d
Criteria sha256: ee3f49dc04f120345bba6a39ac164f712a10b5ab6ed8ce654970ad20b4806580

- reviewer: dubtitlerr-reviewer; review_sha 38ff68526935958db1e8e6dbb0464574acae6eee; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261227-name-score-captions/reviewer-38ff685.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52205755580/job/161437753269 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52205755580/job/161437752884 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52205755580/job/161437752597 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/161437951127                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52205758746/job/161441872219 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52205758746/job/161441882550 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52205758746/job/161441833937 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52205758746/job/161441835756 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52205758746/job/161441886604 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52205758746/job/161441836695 |

<!-- close-gate:end -->

## Result

**What changed**

- `tools/repair_name_score.py`: added `spoken_text()` to strip caption speaker labels and sound cues (`[...]`, `(...)`, `{...}`, leading `NAME:`); `classify_line()` scores the cleaned reference text.
- `tools/name_accuracy.py`: added `SCORING_VERSION = 2` and report field `scoring_version`, shown in markdown; `compare_reports()` refuses differing versions (a report without the field is legacy version 1). Scoring now strips captions, counts each spoken name in a reference line once against the overlapping cards taken together, and does not count an added name as invented when a neighbouring reference line has it. Prompts and request keys are unchanged. The reference-spelling mismatch check ignores captions, ordinary/lowercase-evidenced words, and loose coincidences; variants must share the first letter, be at least five letters, have similar length, stay within one edit per three letters, and not just be a plural.
- `tests/test_repair_name_score.py`, `tests/test_name_accuracy.py`: added captions/cues, leading speaker label, overlapping-card grouping, neighbouring-line insertion, scoring-version/compare refusal, and quiet-mismatch tests with invented data only.
- `changelog.d/name-score-captions.md`: fixed entry for #229.
- `.procoder/todo/20261227-name-score-captions.md`: this Result.

**Evidence**

- TDD RED: the new tests failed before implementation (7 failures: missing `spoken_text`, missing `scoring_version`, caption misses, overlap double-count, neighbour insertion, loose mismatch pairing).
- TDD GREEN: `.venv/bin/python -m pytest -o addopts= -q tests/test_repair_name_score.py tests/test_name_accuracy.py` -> `24 passed in 0.49s`, EXIT=0. Full suite: `.venv/bin/python -m pytest -o addopts= -q` -> `7395 passed, 1 skipped, 4 warnings in 499.50s`, EXIT=0.
- Criterion 1: tests `test_caption_labels_and_sound_cues_never_count_as_spoken_names`, `test_spoken_text_strips_brackets_parentheses_and_a_leading_speaker_label`, `test_caption_labels_and_sound_cues_do_not_count_in_measurement`, `test_mismatch_check_ignores_ordinary_words_and_caption_labels` pass.
- Criterion 2: tests `test_overlapping_reference_line_counts_a_spoken_name_once_across_the_cards`, `test_a_neighbouring_reference_lines_name_is_not_an_insertion` pass.
- Criterion 3: test `test_report_carries_a_scoring_version_and_compare_refuses_mixed_versions` passes, plus existing saved-reply tests. Offline rerun over `.team/notes/name-run-1/replies.jsonl` with the same manifest/settings and a missing key env var -> EXIT=0, report `scoring_version: 2`, `replies: {reused: 808, called: 0}`; a cache miss would have failed on the missing key, so no model call was made.
- Criterion 4 figures (no line from the first run quoted):
  - Before, from the first-run `detail.jsonl` per-card counts: pooled names right 140, names wrong 455, added-not-spoken 7, net 25; fixed 32, broken 0, inserted 7, missed 455, unchanged-correct 108.
  - Detail-only re-score with captions stripped (detail has no timings, so overlap grouping is not possible from it alone): right 138, wrong 307, added-not-spoken 8, net 23.
  - Exact after, offline rerun over the same saved replies with the reference intervals: pooled names right 203, names wrong 181, added-not-spoken 6, net 35; fixed 41, broken 0, inserted 6, missed 181, unchanged-correct 162.
  - Per-source names right / wrong / added-not-spoken / net, before -> after: chainsmoker-cat-s01e01 6/12/1/2 -> 9/3/1/4; jojo-s01e01 39/81/0/2 -> 80/74/0/4; marriagetoxin-s01e01 17/22/0/3 -> 17/11/0/3; one-pace-s01e01 29/102/0/7 -> 50/17/0/13; one-piece-s23e01 32/58/3/6 -> 32/21/2/7; frieren-s01e19 11/53/0/7 -> 11/19/0/7; fire-force-s02e01 6/127/3/-2 -> 4/36/3/-3.
  - Reference-spelling mismatch details 384 -> 26; sources flagged 7 -> 4.
- Gate: `procoder check` on the formatted tree -> `gate: 6 clean, 0 unformatted, 0 unchecked, 0 out of scope, 50 hygiene finding(s) (0 blocking)`, EXIT=0. The task file was formatted through a temp file and the gate reports 0 unformatted.

**Escalations**

- `docs/AGENT-GUIDE.md` still carries its earlier one-line description of `tools/name_accuracy.py` (outside `Owns:`); `procoder check` mentions the changed tool as an info-level docs note. No blocking findings remain.
- Commit: `git commit` was refused by the gate's 2-minute time limit (`procoder gate: the gate did not finish within 2m0s, so this commit was NOT checked`); the direct `procoder check` above is clean (0 blocking, 0 unformatted), and all changes are left staged.

## Review

38ff685 reviewer @ dubtitlerr-reviewer: PASS, verdict file reviews/20261227-name-score-captions/reviewer-38ff685.json
criteria 4/4 met
