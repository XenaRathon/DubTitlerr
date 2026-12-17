# feat(tools): name-level scoring for the repair bake-off (names fixed vs broken against the reference subtitle track)

Status: open
Created: 2026-12-17
Type: code
Review: single
Assigned: coder (pi) - free after the Celeris provider; knows the decision and repair code
Reason: the 2026-12-17 repair bake-off (One Piece, DeepSeek v4.1-flash and local qwen3-4b) showed WER against a CC track cannot judge repair: almost every accepted repair is a name edit, and the CC track often spells names differently, so a correct name fix can score as an error. Maintainer approved adding a name-level lens, 2026-12-17.
Owns: tools/bakeoff.py (scoring additions only), a new tools/repair_name_score.py if a separate module is cleaner, tests/test_bakeoff*.py or a new tests/test_repair_name_score.py, docs/AGENT-GUIDE.md (one line), CHANGELOG.md ([Unreleased], one line), .procoder/todo/20261217-repair-name-scoring.md (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-namescore, branch `feat/repair-name-scoring`, from origin/main 5492ddd

## Description

Read tools/bakeoff.py first (its anchored modes, the refs file and how each arm's repaired lines are written), plus repair.py's glossary-name helpers, and reuse them; no new dependency.

Add a name-level score per arm, computed offline from what a bake-off run already writes (the anchored refs from the reference subtitle track, the glossary, and each arm's original and repaired lines):

1. For each target line, find the glossary names (any alias, case- and punctuation-insensitive, whole-word) present in the reference subtitle line for that target, in the original ASR line, and in the repaired line.
2. Per arm count, over all targets: **fixed** (name in the reference, missing or misspelled in the ASR line, present after repair), **broken** (present in the ASR line and the reference, gone or changed after repair), **inserted** (in the repaired line but in neither the ASR line nor the reference: a hallucinated name), **missed** (in the reference, missing in the ASR line, still missing after repair), and **unchanged-correct**. Report net = fixed - broken - inserted.
3. Output: a table per arm in the existing report format (markdown + JSON), next to the WER numbers, with the counts only (no line text in the summary; the per-line detail file may hold text as bake-off reports already do, since they stay local).
4. A CLI flag or subcommand to score an existing run's output directory without re-calling any model, so homelab can rescore the One Piece runs already done.

Tests: synthetic glossary and lines (invented names only, no real subtitle or dub text) covering each count, alias matching, a name the reference spells differently from the glossary (counts against the glossary, say how in the docstring), and a run with no glossary names (all zero, no crash). Each test fails without the code.

Gate: full suite (`PATH="$PWD/.venv/bin:$PATH" python -m pytest -q; echo EXIT=$?`) and procoder check. Commit with no AI trailer; don't push. Leave the Evidence section empty.

## Acceptance criteria

- [ ] The bake-off reports fixed, broken, inserted, missed, unchanged-correct and net name counts per arm, from existing run output with no model calls, in markdown and JSON.
- [ ] Tests with invented names cover every count, alias matching, a reference spelling that differs from the glossary, and an empty case; each fails without the change.
- [ ] Full suite and procoder check pass; diff --stat lists only Owns files; AGENT-GUIDE and CHANGELOG each gain one line.

## Evidence

## Result

