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
