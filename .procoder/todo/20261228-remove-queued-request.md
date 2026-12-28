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

## Result

Implemented `DELETE /api/requests/<id>` and the Runs-page removal flow.

### What changed

- `review_requests.py`: added `remove()` (single rename of pending `<id>.json` into `removed/`, status `removed`, `removed_by`, `removed_at`, `finished_at`); `mark_running()` now claims with one rename before recording status; `list_requests()` lists `removed/`; `prune()` also prunes `removed/`; `handle()` serves DELETE; `start` exits 2 when the pending file vanished; `next` skips a vanished pending file.
- `review_server.py`: routes `DELETE /api/requests/<id>` through the admin role and writes one audit-log line naming the request and actor.
- `review_auth.py`: registered `("DELETE", "/api/requests/*")` as admin.
- `gen_loop.sh`: a claim that exits 2 (request vanished) logs `vanished ... skipping` and continues to the next request.
- `web/src/pages/Runs.svelte`, `web/src/lib/runs.js`, `web/src/lib/StatusBadge.svelte`: admin-only Remove button on pending rows with confirmation, 409 message, and the `removed` status badge.
- `docs/review-api-v1.md`: documented the DELETE route, race semantics, removed record and 400/404/409 cases.
- `changelog.d/remove-queued-request.md`: added the user-visible changelog fragment.
- `tests/`, `web/tests/`: added API, race-order, prune, audit-log, gen-loop, web unit and browser tests; fixture reset clears the requests tree.

### Evidence

- `DELETE` auth/400/409/pending-removal/audit-log tests: `.venv/bin/python -m pytest tests/test_review_routes_requests.py tests/test_review_auth_roles.py tests/test_review_dispatch.py -q` passed.
- Race and state tests: `.venv/bin/python -m pytest tests/test_review_requests.py -q` passed (pending, running/done/failed 409, malformed 400, claim-then-remove, remove-then-claim, concurrent race one winner, removed prune, DELETE handler).
- gen_loop vanished-request test: `.venv/bin/python -m pytest tests/test_gen_loop_requests.py -q` passed (17 passed).
- Full Python suite: `.venv/bin/python -m pytest -q` exited 0 (all passed).
- Web checks and unit tests: `npm run format:check`, `npm run check` (0 errors, 0 warnings), `npm test` (127 passed), `npm run test:bundle` (4 passed) passed in `web/`.
- Browser tests: `npx playwright test tests/browser/runs.spec.ts tests/browser/roles.spec.ts` passed 44/44 (desktop + mobile) on the alternate port; the full browser run on the alternate port had 284 passed and 2 pre-existing `settings.spec.ts` failures because those tests hardcode port 18842, which was occupied by another worktree's fixture server.
- Gate: `procoder check --paths-from -` over all changed files and this task file reported `0 unformatted`, `0 blocking` (rc 0).

### Escalations

None.
