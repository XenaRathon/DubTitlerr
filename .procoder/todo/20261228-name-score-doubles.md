# fix(tools): two caption tracks and singular/plural entries must count a name once (#229)

Status: closed 2026-12-28
Created: 2026-12-28
Type: code
Review: single
Route: liaison
Assigned: coder (dubtitlerr-coder2), reviewer: (dubtitlerr-reviewer)
Reason: the accuracy baseline is frozen before glossary fixes are measured against it; these two faults distort it.
Owns: tools/name_accuracy.py, tools/repair_name_score.py, their tests, changelog.d/, /home/xena/work/dubtitlerr/.team/notes/name-run-4/, this file (Result only)
Checkout: /home/xena/work/dubtitlerr/DubTitlerr-namedbl (worktree, branch `fix/name-score-doubles`, from origin/main)

## Description

Read the repo AGENTS.md first. The findings are under Escalations in `/home/xena/work/dubtitlerr/DubTitlerr/.procoder/todo/20261228-name-run-recheck.md` and in `.team/notes/name-run-3/handcheck.md`. Those files point at real dialogue: keep every line out of the repo, tests and this file.

1. A video with two English dialogue tracks gets both merged as reference, so a name counts twice (case variants survive the exact-duplicate dedupe). Count each spoken name once; say in the report which track or tracks were used.
2. When singular and plural forms are separate name-list entries, one occurrence matches both. Count it once.

Scoring changes must not alter any model request. Raise the scoring version. Then rescore the saved replies (`name-run-3/replies.jsonl`, `name-lists/sources.json`) into `name-run-4/` with no model call and no key set; this is the frozen baseline. One episode's mkv is on a slow share and may time out: if so, say how its rows were obtained. Before finishing, run `procoder format` on this task file via a temp file, confirm `procoder check` shows 0 unformatted, and commit.

## Acceptance criteria

- [x] Each of the two faults has a test written first and is fixed.
- [x] `name-run-4/` holds a report with no model calls, with pooled and per-episode figures stated in Result.

## Evidence

<!-- close-gate:begin sha256=1649ea4036c80363a28152d07b0a5f2f6830bd921eaf96a1fe18d01f82138bf9 -->

Head: 4802c535eb5a31baad84269098e8e9a4f21b4513
Criteria sha256: 6771c679557bb17f380250e1fb65c3c1359fcbe0523dc42d98859d048504fc60

- reviewer: dubtitlerr-reviewer; review_sha 3559cf87b9ef10bb1abf92901e3a62edba512e09; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261228-name-score-doubles/reviewer-3559cf8.json; findings: 0 blocker, 0 should-fix, 1 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52332631845/job/161855357090 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52332631845/job/161855357640 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52332631845/job/161855357800 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/161856223449                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52332639235/job/161855373796 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52332639235/job/161855373508 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52332639235/job/161855374012 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52332639235/job/161855373941 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52332639235/job/161855373961 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52332639235/job/161855373989 |

<!-- close-gate:end -->

## Result

**Outcome:** Both scoring faults are fixed with tests written first; scoring version is 4
and the frozen no-model-call baseline is in `.team/notes/name-run-4/` (pooled 199 names
right / 115 wrong / 4 added-not-spoken / net 37; 808 replies reused, 0 called).

**What changed**

- `tools/name_accuracy.py`: `SCORING_VERSION = 4`. `load_reference_tracks()` records the
  reference track index/title used per source in `reference_tracks_used` (and a
  `## Reference tracks used` markdown section) while still passing the same merged
  reference intervals to the prompt path, so model requests are unchanged.
  `dedupe_reference_intervals()` keys cues by start/end and caption-stripped tokens
  (case- and punctuation-insensitive), collapsing a video's case-variant duplicate
  English tracks to one counted line.
- `tools/repair_name_score.py`: `present_indices()` resolves overlapping matches from
  singular/plural name-list entries to one entry per occurrence (direct token match
  over spacing variant, exact listed form over derived plural).
- `tests/test_name_accuracy.py`, `tests/test_repair_name_score.py`: tests written first
  for two English dialogue tracks with case-variant cues (count once + report tracks)
  and singular/plural entries (count once end-to-end and in `present_indices`).
- `changelog.d/name-score-doubles.md`: fixed entry for #229.
- `.team/notes/name-run-4/`: `report.json`, `report.md`, `detail.jsonl`, `replies.jsonl`
  (copied from `name-run-3/replies.jsonl`, sha256
  `4149d0099320908d0e4e3c747190b0af392adec48c9443c7c6f5557382356e8e`, unchanged).
- `.procoder/todo/20261228-name-score-doubles.md`: this Result.

**Evidence**

- TDD RED: the three new tests failed first: `present_indices` returned both
  `Joestar`/`Joestars` for one occurrence; the two-track video test scored `missed == 2`
  instead of 1; the singular/plural end-to-end test scored `missed == 2` instead of 1.
- GREEN: `.venv/bin/python -m pytest -o addopts= -q tests/test_name_accuracy.py
tests/test_repair_name_score.py tests/test_repair_name_parts.py` -> `61 passed in 1.21s`,
  EXIT=0. Full suite: `.venv/bin/python -m pytest -o addopts= -q` -> `7416 passed,
1 skipped, 7 warnings in 58.43s`, EXIT=0. `ruff check` / `ruff format --check` on the
  four changed Python files: `All checks passed`, `4 files already formatted`.
- Criterion 1: the new tests `test_video_with_two_english_dialogue_tracks_counts_a_name_once_and_reports_tracks`,
  `test_singular_and_plural_name_list_entries_count_one_spoken_name_once` and
  `test_singular_and_plural_entries_match_one_occurrence_once` pass. The reported
  `reference_tracks_used` lists jojo's `#2 inid4c + SFX` and `#3 Some-Stuff+SFX`
  (and chainsmoker #3/#4/#5, marriage #2/#3, one-pace #2/#3/#4, one-piece #3/#4,
  frieren/fire-force `cc.srt`); jojo duplicate rows now count a name once (detail rows
  for the hand-checked duplicates moved from 2 missed names to 1).
- Criterion 2: rescore command run with `env -u LONGCATAI_API_KEY` (no key set):
  `tools/name_accuracy.py run --sources sources.json --model LongCat-2.6-Flash-Preview
--openai-url https://api.longcat.chat/openai/v1/chat/completions --key-env
LONGCATAI_API_KEY --extra-body '{"thinking":{"type":"disabled"}}' ... --replies
../.team/notes/name-run-4/replies.jsonl`. Any cache miss would have stopped on the unset
  key; result reports `scoring_version: 4`, `replies: {reused: 808, called: 0}`.
  Because the kernel r520-pool mount stalled during the run, the four r520-pool
  sources (`chainsmoker-cat-s01e01`, `jojo-s01e01`, `marriagetoxin-s01e01`,
  `one-pace-s01e01`) were rescored from NFS-lib mirror copies (`nfs-cat`, sizes matching
  the remote files; one-pace's local `season.nfo` mirror preserved its arc) and the final
  report's `conf`/`reference` paths were restored to the originals from `sources.json`.
  `one-piece-s23e01`'s mkv read timed out; its block and 358 detail rows are carried
  unchanged from `name-run-3`. That source's frozen name list has no singular/plural
  pair, and its stored reference rows contain no repeated 6-token sequence under
  case-insensitive normalization, so the v4 scoring changes are no-ops there.
- Pooled (scoring v4): names right 199, names wrong 115, added-not-spoken 4, fixed 42,
  broken 1, inserted 4, missed 114, unchanged-correct 157, net 37, coverage 66/151
  (43.7%). Per episode (names right / wrong / added / net): chainsmoker-cat-s01e01 11/1/1/4;
  fire-force-s02e01 37/11/1/1; frieren-s01e19 11/19/0/7; jojo-s01e01 40/37/0/2;
  marriagetoxin-s01e01 18/10/0/3; one-pace-s01e01 50/16/0/13; one-piece-s23e01 32/21/2/7.
  Pooled names-right share 199/(199+115) = 63.4% (was 63.9% in v3; jojo dropped from
  65/49 to 40/37 after its duplicate tracks were counted once, and fire-force's
  singular/plural entry pair changed right from 38 to 37).
- `procoder format` on this task file via a temp file and `procoder check --paths-from`
  over the changed files: `6 clean, 0 unformatted, 0 unchecked, 0 out of scope, 49 hygiene
finding(s) (0 blocking)`, EXIT=0.

**Escalations**

- `one-piece-s23e01`'s mkv could not be read during this task (r520-pool NFS stalled;
  timed out), so its rows are carried unchanged from `name-run-3` as stated above.
- The kernel `r520-pool` mount was stalled; NFS-lib copies were used only in `/tmp` scratch
  to produce the report, and no repository files reference those scratch paths.
- No dialogue line is quoted in this Result or in `name-run-4/`.

## Review

af050cc reviewer @ dubtitlerr-reviewer: REJECT, verdict file reviews/20261228-name-score-doubles/reviewer-af050cc.json
criteria 2/2 met

1. [F1] `.procoder/todo/20261228-name-score-doubles.md:96` — should-fix: Gate is red and the Result is uncommitted: `review-run --summary DubTitlerr-namedbl procoder check` exits 1 with 1 unformatted file (this task file), `git status --short` shows ` M .procoder/todo/20261228-name-score-doubles.md` (HEAD's committed task file has no Result at all), and the promised gate line after final check is absent from line 96's reference. Also `fix/name-score-doubles` has no upstream branch or PR (workspace rule: branch + PR). Failure scenario: closing or merging at af050cc3 ships a task file with no Result and fails the workspace gate-before-Result and close-gate checks; Description's explicit format/check/commit step is unmet.

863516a reviewer @ dubtitlerr-reviewer: REJECT, verdict file reviews/20261228-name-score-doubles/reviewer-863516a.json
criteria 2/2 met

1. [F1] `.procoder/todo/20261228-name-score-doubles.md:9` — should-fix: Branch fix/name-score-doubles is not pushed to origin and still has no pull request (prior F1's PR half unaddressed). Verified: `git ls-remote https://github.com/XenaRathon/DubTitlerr.git refs/heads/fix/name-score-doubles` returns empty; branch -vv shows no upstream (`[origin/main: ahead 3]`); public GitHub PR API lists no open or recent closed PR for this branch or head commits af050cc3/863516ac. Workspace AGENTS.md requires work on a branch and an open PR. Failure scenario: merging/closing this task via the PR route is impossible from origin because the reviewed commits (including result commit 863516ac) exist only in this local worktree.
2. [F2] `.procoder/todo/20261228-name-score-doubles.md:96` — nit: Result still promises 'see gate line appended after final check' at lines 96-97, but no gate line was appended after the final check (also noted in prior F1). The gate itself now passes and the Result is committed, so replace the dangling pointer with the actual final procoder check result (and re-run format/check after editing the task file).

3559cf8 reviewer @ dubtitlerr-reviewer: PASS, verdict file reviews/20261228-name-score-doubles/reviewer-3559cf8.json
criteria 2/2 met

1. [F1] `.procoder/todo/20261228-name-score-doubles.md:96` — nit: Reviewed commit 3559cf87 (task-file-only change adding the final gate line and prior verdicts) is still local-only: origin/fix/name-score-doubles and PR #349 head are 863516ac (branch status: ahead 1). Push the branch before merging PR #349 if the merged task file should include the recorded final gate line; close-gate also permits head to differ from review_sha when only the task file differs.
