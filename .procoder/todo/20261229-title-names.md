# fix: repair adds no name the line's audio does not support (#174)

Status: open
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

- [ ] A failing test reproduces an invented name.
- [ ] Repair output adds no name absent from the original line and its audio evidence on the test set.

## Evidence
