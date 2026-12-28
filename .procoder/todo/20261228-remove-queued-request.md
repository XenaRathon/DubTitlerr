# feat(requests): remove a queued request before it starts (#45)

Status: open
Created: 2026-12-28
Type: code
Review: full
Route: liaison
Assigned: coder (dubtitlerr-coder), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Reason: approved 0.5.x batch; it waited for #107 and #251, both merged.
Owns: review_requests.py, review_server.py, review_auth.py, gen_loop.sh, web/src/, web/tests/, tests/, docs/review-api-v1.md, changelog.d/, this file (Result only)
Checkout: /home/xena/work/dubtitlerr/DubTitlerr-unqueue (worktree, branch `feat/remove-queued-request`, from origin/main)

## Description

Read the repo AGENTS.md first. The specification is GitHub issue #45: `gh issue view 45 -R XenaRathon/DubTitlerr` (if `gh` is not authorised, the decisions are: `DELETE /api/requests/<id>`, admin only; only a pending `<id>.json` can be removed, running/done/failed give 409, a malformed id gives 400; no new locking: removal and the worker's claim are each one rename and whichever runs first wins; a removed request is kept with status `removed`, who and when, pruned like done/failed, with one audit-log line; `gen_loop.sh` logs and skips a request that vanished and goes on to the next; the Runs page shows Remove with a confirmation on pending rows for admins only). Its line numbers are old; find the code. Its "docs freeze" note is out of date: update the API doc and add a changelog fragment. Tests first.

Before finishing, run `procoder format` on this task file via a temp file, confirm `procoder check` shows 0 unformatted, and commit.

## Acceptance criteria

- [ ] `DELETE /api/requests/<id>` removes only pending requests, admin only, with the 400, 403 and 409 cases tested.
- [ ] The claim and the removal are each a single rename; a test shows each order of the race ends with exactly one winner and no lost or duplicated request.
- [ ] `gen_loop.sh` logs and skips a removed request and still runs the next one, with a test.
- [ ] The Runs page shows Remove on pending rows for admins only, confirms, and shows the removed status, with web tests.
- [ ] `procoder check`, the Python suite and the web checks and tests pass.

## Evidence
