# fix(review): Apply success hidden by a failed refresh; show-all-lines leftovers (#337, #425)

Status: open
Created: 2026-12-31
Type: code
Assigned: coder (dubtitlerr-coder4), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: web/src/App.svelte and its tests, decisions.py, review_server.py, their tests, docs/, changelog.d/, .procoder/todo/
Review: full
Route: liaison

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-337, branch fix/review-leftovers, from main. Two issues (texts in /home/xena/work/dubtitlerr/.team/notes/open-issues-20261231.md). #337: in web/src/App.svelte (apply(), save(), restoreRemoved(), around :590-692 and :818-845) a failed refresh after a successful write hides that the write succeeded; report the success and the failed refresh separately. #425 code leftovers: decisions.py:348 calls _clear_card_rulings() unconditionally although its docstring (:605-608) says a non-card-scoped ruling never runs it; the queue-side remove at review_server.py:1393-1403 omits line_end. Verify each is still true first. No push.

## Acceptance criteria

- [ ] A write that succeeds with a failed refresh says both, for Apply, Save and restore.
- [ ] A non-card-scoped ruling does not clear card rulings, and a queue-side remove carries the line end.
- [ ] `procoder check` has no blocking finding and the Python and web suites pass.

## Evidence

## Result

All three criteria are met. Committed on `fix/review-leftovers`, not pushed.

### Changed

- `web/src/App.svelte`: `apply()`, `save()` and `restoreRemoved()` show the success message first; a failed reload adds its own alert.
- `web/tests/browser/review-failed-refresh.spec.ts` (new): one test for each of the three, desktop and mobile.
- `decisions.py`: `record_removal()` clears card corrections only for a card-scoped removal; a removal that now has a line end replaces the one stored for that start without it.
- `review_server.py`: the queue-side remove stores the card's end, when exactly one card has that text and start.
- `tests/test_review_remove_line.py`: tests for both, including apply, declare and restore after a queue-side remove.
- `docs/review-api-v1.md`, `changelog.d/review-leftovers.md`.

### Checked before changing

- #337 still true: the three new browser tests failed, with no success message, before the fix.
- #425 both code items still true in the code. The unconditional call did no harm yet: without a line end `_clear_card_rulings()` returned early, so a queue removal already kept the correction. The guard is needed now that the end is passed.
- #425 docs item already fixed: `docs/review-api-v1.md` says "Discarding never changes the Apply record".

### Evidence

- Apply, Save, restore say both: `review-failed-refresh.spec.ts`, 6 passes.
- Card corrections kept, line end stored: `pytest tests/test_review_remove_line.py`, 52 passed; the new tests failed before the change.
- `procoder check`: 0 blocking. `pytest -n auto`: 9578 passed, 2 skipped. Web: `playwright test` 348 passed, `npm test` 132 pass, `npm run check` 0 errors, prettier clean.
- The browser suite ran on port 18861 through temporary copies of the config and fixture server (deleted afterwards): 18842 was held by a process I did not start. That run had the final `decisions.py`, `review_server.py` and `App.svelte`.

### Escalations

- `lineAction()`, `discardStale()` and `declareReviewed()` in `App.svelte` have the same #337 pattern: a failed reload hides a successful write, and `lineAction()` leaves its form open, which invites a resend. Not changed: the task names Apply, Save and restore.
