# fix: repair keeps a name fix on a dense card and offers the relevant names (#452, #451)

Status: open
Created: 2026-12-29
Type: code
Review: full
Route: none
Assigned: coder (dubtitlerr-coder4), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: repair.py, card_fit.py, review_apply.py, tools/name_accuracy.py, tests/test_repair_name_limits.py, docs/wiki/Reference.md, changelog.d/repair-name-limits.md, .procoder/todo/20261229-repair-name-limits.md (Result only)
Checkout: worktree DubTitlerr-b452, branch `fix/repair-name-limits`, stacked on `fix/dashboard-title-names`

## Description

GitHub issue #452: the fits-card check refuses a repair that adds a letter or two to a card already over the reading-speed limit. Allow it when the only change is a glossary name correction; line length and line count limits still apply.

GitHub issue #451: the names sent to the repair model are capped at 1000 characters in list order. Offer the names relevant to the line and episode first.

## Acceptance criteria

- [ ] A test fails without the #452 fix, and no other wording change gets through the exception.
- [ ] A test fails without the #451 fix.
- [ ] Both are measured on the saved replies.

## Evidence

## Result
