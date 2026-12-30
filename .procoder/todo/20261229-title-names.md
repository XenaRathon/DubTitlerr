# fix: repair adds no name the line's audio does not support (#174)

Status: closed 2026-12-30
Created: 2026-12-29
Type: code
Review: single
Route: none
Assigned: coder (dubtitlerr-coder4)
Reviewer: (dubtitlerr-reviewer)
Owns: repair.py, tests/test_repair_added_name.py, tests/test_repair.py and tests/test_name_accuracy.py (stub the new guard where a test needs an unheard name to ship), docs/wiki/Reference.md (guard list), changelog.d/repair-added-name.md, .procoder/todo/20261229-title-names.md (Result only)
Checkout: worktree DubTitlerr-b174, branch `fix/dashboard-title-names`, from origin/main

## Description

GitHub issue #174: repair inserts names that were not said. Add a deterministic check to the accept gate so a repair cannot bring in a glossary name the original line does not support.

## Acceptance criteria

- [x] A failing test reproduces an invented name.
- [x] Repair output adds no name absent from the original line and its audio evidence on the test set.

## Evidence

<!-- close-gate:begin sha256=1b592e850b9b14723911a891d45263dc13eaee9b79e9f73febe27f4b1e3b4e8e -->

Head: 6d4dddd901b1892f08a38a060c6cbb6e8d153365
Criteria sha256: d19e988e416490d3339372190e99a8b555959b0593e8f83da53cd6d863f87a15

- reviewer: dubtitlerr-reviewer; review_sha 6d4dddd901b1892f08a38a060c6cbb6e8d153365; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261229-title-names/reviewer-6d4dddd.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52662932459/job/162975519268 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52662932459/job/162975518831 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52662932459/job/162975519084 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/162975788872                         |
| docs-drift                      | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52662935245/job/162975521900 |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52662935332/job/162975522902 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52662935332/job/162975522455 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52662935332/job/162975522836 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52662935332/job/162975522883 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52662935332/job/162975522898 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52662935332/job/162975522726 |

<!-- close-gate:end -->

## Result

Done, with decisions for the maintainer below. On the saved replies for the issue's two episodes, the local default model's added names drop from 6 to 0 behind the current gate, with all 8 name fixes kept. This is a replay of saved replies, not a new model run.

### What changed

- `repair.py`: new guard `added_name` (`adds_unheard_name`). A repair may bring in a glossary name only where it replaces words of the line, and either the fansub reference names it or it sounds like what it replaced and that was not already a known name. A pure insertion is refused, even when the reference has the name. Growing a name the line already said is still left to `name_part` and `REPAIR_KEEP_NAME_PARTS`.
- `tests/test_repair_added_name.py`: new tests.
- `tests/test_repair.py` (3 tests), `tests/test_name_accuracy.py` (2 tests): stub the new guard. They test verdict scoping and scoring and need an unheard name to ship. In the scoping tests, `spondum` -> `Spandine` (similarity 0.69, reference does not name it) is now refused.
- `docs/wiki/Reference.md`: `added_name` added to the guard list. `changelog.d/repair-added-name.md`: fragment.

### Review fixes (reviewer REJECT of 14e4a08b)

- F1 (curly apostrophes): the guard no longer tokenises with `glossary._TOKEN_RE`. Every run of letters and digits is a word, and U+2019 reads as `'`. The same cause also let an added name through next to an em-dash or an ellipsis, or inside single quotes; all are fixed. New tests: 5 of their cases failed before the fix; the rest pin behaviour that already held.
- N1 (table padding): `docs/wiki/Reference.md` re-formatted with `procoder format`; only table padding changed.
- Found while checking the new tokeniser: it split a dotted name (`U.A.`, `A.I.`, `No.6`) into pieces that then counted as names, so adding an ordinary "A", "I" or "No" was refused. Fixed where the name set is built, with tests that failed first. A one-letter name that is a whole entry (`L`) is still guarded. The repo glossaries hold no dotted names; a deployed one might.
- After the fixes: full suite (8 workers) passed; `ruff check .` and `ruff format --check` on the changed Python files clean. The full suite with the Debian word list has 32 failures, all of which also fail on `origin/main` (d8dfa3a3). Both saved-reply scorings below were re-run and are unchanged.

### Evidence

- Criterion 1 (a failing test reproduces an invented name): the new tests were run before the code and failed with the guard returning `None`.
- Criterion 2 (no added name absent from the line and its audio evidence, on the test set): name-level scoring of the saved replies for Frieren S01E19 and Fire Force S02E01 (verified, scorer `tools/repair_name_score.py`):

| arm (fixed / broken / inserted) | raw replies | current gate | with `added_name` |
| ------------------------------- | ----------- | ------------ | ----------------- |
| local qwen3-4b                  | 15 / 0 / 12 | 8 / 0 / 6    | 8 / 0 / 0         |
| DeepSeek flash                  | 17 / 0 / 1  | 13 / 0 / 0   | 13 / 0 / 0        |
| LongCat 2.5                     | 18 / 0 / 5  | 11 / 0 / 3   | 11 / 0 / 0        |

The raw column matches the table in the issue. The drop in fixes from 15 to 8 comes from the existing gate, not from this change.

- A wider saved LongCat 2.6 run (7 episodes, 242 admitted rewrites): 41 to 42 now refused, depending on the word list. Broken names 1 -> 0, inserted 4 -> 2, fixed 46 -> 43. The 2 remaining "inserted" are spelling fixes the scorer counts as added. The 3 lost fixes are on two lines that also carried a junk name (`Harada Danny`, `Shanks, you Vent me`).
- `pytest -q` (8 workers): exit 0. `ruff check .`: clean. `ruff format --check` on the changed Python files: clean. `procoder check` with the venv on PATH: 0 blocking. Without the venv on PATH it reports the Python tests as failed.
- The new tests and the measurements were also run with the Debian `wamerican` list. The full suite with that list has 32 failures, the same set as on `origin/main`.

### For the maintainer

1. **Default repair model (question 1 of the issue): not decided here.** With this guard the local model adds no names on these two episodes and fixes 8, against 13 for DeepSeek flash and 11 for LongCat.
2. **Pure insertions are refused even when the reference has the name**, because the reference is a translation, not the audio. Say if the reference should be enough.
3. **Known limit:** a name the reference has can still get in when it is added next to another changed word, because the two read as one replacement.
4. **Brief mismatch:** the branch and task file are named "title-names" (`fix/dashboard-title-names`), but #174 is about repair adding names. The work follows the issue. If a dashboard title bug was meant, it is a different task.

### Escalations

- **Missing word list corrupts text and may depress name scores.** Without `/usr/share/dict/american-english`, `glossary.correct` rewrites ordinary words to glossary names (`She brought grapes.` -> `She brought Corps.`; with the list the line is unchanged, verified on three lines). The saved 7-episode run contains many such rewrites, and this scoring machine has no list. Re-running that score with the list set is advisable before judging it against the 80% target. That the earlier run lacked the list is inferred from its output, not verified. Outside this task's files.
- The coder seat has no GitHub token grant (403), so the issue was read from the public API.

- The older `name_part` guard has the same curly-apostrophe gap (verified: `changes_name_parts` returns False for `Zoro\u2019s here.` -> `Roronoa Zoro\u2019s here.`, True with a straight apostrophe). It predates this change and is left as is.

### Overlap

- No file shared with PR #449 (glossary names).
- Open PRs that touch the same files: #293 (`repair.py`, `tests/test_repair.py`), #410 (`repair.py`), #411, #428, #429 (`docs/wiki/Reference.md`).

Not pushed.
