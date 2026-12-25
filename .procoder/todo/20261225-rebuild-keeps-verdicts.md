# repair: a rebuild keeps human review decisions

Status: open
Created: 2026-12-25
Type: code
Review: full
Route: none
Assigned: coder (code-coder3), reviewer (code-critic), critic (freebuff)
Reason: live bug (#305); data: a rebuild overwrites a human's review decisions.
Owns: repair.py, decisions.py, review_apply.py (docstrings), their tests, changelog.d/, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-verdicts, branch `fix/rebuild-keeps-verdicts`

## Description

Read ~/work/code/.team/roles/coder.md and the repo AGENTS.md. Your diagnosis /home/xena/work/code/.team/research/apply-rerepair.md is the spec. When a line has any human ruling and the exact (original, proposed) lookup misses, the rebuild ships the human outcome, decided before accept_repair runs: correct = the human text; force and accept = the stored approved wording; reject = the original text. The model's new proposal never ships on a ruled line; it is still recorded so the reviewer can see it and rule on it. Latest dated ruling wins when one original has several; an unresolvable case keeps the original text and is queued, never a guess. This replaces the current "superseded reject lets the new proposal through" contract: update that test. TDD. Changelog fragment (fix) in plain words for users. Commit, don't push, then: echo done > /home/xena/work/code/.team/notes/rebuild-verdicts.done

## Acceptance criteria

- [ ] With a model that proposes different wording than at review time, accept, force and correct lines ship the human-approved wording and reject lines ship the original text; the tests fail on origin/main.
- [ ] The new proposal is not shipped on any ruled line and is visible in the review queue.
- [ ] A local offline replay of S35E50 (files in /home/xena/work/code/.team/notes/s35e50/: conf, the 64 decisions, the 2026-12-25 proposals from repair.csv and unresolved.jsonl stubbed as the model output, no model call) ends every ruled line with the human outcome; each line that does not is listed in Result by card index with the reason. Episode text is never committed: the replay script and its data stay under .team/notes, Result gives counts.
- [ ] Lines with no ruling behave as before; the repo tests for the touched files and procoder check pass.

## Evidence

## Result

## Review
