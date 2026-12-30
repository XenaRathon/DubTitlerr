# fix(review): a second user must be able to take the decisions lock

Status: open
Created: 2026-12-30
Type: code
Assigned: coder (dubtitlerr-coder4), reviewer: (dubtitlerr-reviewer)
Owns: decisions.py (lock creation only), tests/, changelog.d/
Review: single
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-b473, branch fix/decisions-lock-mode. GitHub #473: the lock file is created 0644; make it usable by a second UID in the same group without widening beyond the directory's own permissions. The unmerged split editor branches also touch review files: keep the edit minimal.

## Acceptance criteria

- [ ] Each fix has a test that fails without it.
- [ ] `procoder check` has no blocking finding.

## Evidence
