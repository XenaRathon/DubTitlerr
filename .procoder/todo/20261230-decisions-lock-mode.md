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

## Result

Done: a second user in the group can now open the decisions lock, and the lock is never wider than the decisions directory. Code commit `b0c7e4c2`, not pushed.

### What changed

- `decisions.py` (`locked()` and `import stat`): the lock mode is `SIDECAR_MODE` cut down to the directory's mode, plus owner read/write. An existing narrower lock is widened by its owner; a non-owner still takes the lock.
- `tests/test_decisions.py`: 6 test cases.
- `changelog.d/decisions-lock-mode.md`: Fixed entry.

### Evidence

- Criterion 1 (verified): before the fix, the directory modes 0775, 0770 and 0755 cases and the existing-0644-lock case failed on the lock mode; all pass after. The 0700 case and `test_a_lock_file_mode_that_cannot_be_changed_is_still_locked` also pass without the fix: they guard against widening and against refusing a non-owner.
- Criterion 2 (verified): `procoder check --paths-from` over the 4 changed paths, with `.venv/bin` on PATH: `4 clean, 0 unformatted ... 21 hygiene finding(s) (0 blocking)`.
- Suite (verified): `.venv/bin/python -m pytest -n 8` gives 8757 passed, 2 skipped. `ruff check .` passes.
- Two users (unverified): the tests check mode bits, not access from a second UID.

### Notes for the lead

- An existing 0644 lock stays closed to the second user until its owner takes it once, or someone changes its mode.
- Escalation: `spend_ledger.py:113` creates its lock file 0644 the same way; it is outside `Owns:`.
- `uv run pytest` in a fresh worktree has no `pytest` in `.venv` and falls back to `/usr/bin/pytest`, which gave 3 false failures. Install the `dev` extra first.
