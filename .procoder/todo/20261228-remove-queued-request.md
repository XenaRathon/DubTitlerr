# feat(requests): remove a queued request before it starts (#45)

Status: closed 2026-12-28
Created: 2026-12-28
Type: code
Review: full
Route: none
Assigned: coder (dubtitlerr-coder), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Reason: approved 0.5.x batch; it waited for #107 and #251, both merged.
Owns: review_requests.py, review_server.py, review_auth.py, gen_loop.sh, web/src/, web/tests/, tests/, docs/review-api-v1.md, changelog.d/, this file (Result only)
Checkout: /home/xena/work/dubtitlerr/DubTitlerr-unqueue (worktree, branch `feat/remove-queued-request`, from origin/main)

## Description

Read the repo AGENTS.md first. The specification is GitHub issue #45: `gh issue view 45 -R XenaRathon/DubTitlerr` (if `gh` is not authorised, the decisions are: `DELETE /api/requests/<id>`, admin only; only a pending `<id>.json` can be removed, running/done/failed give 409, a malformed id gives 400; no new locking: removal and the worker's claim are each one rename and whichever runs first wins; a removed request is kept with status `removed`, who and when, pruned like done/failed, with one audit-log line; `gen_loop.sh` logs and skips a request that vanished and goes on to the next; the Runs page shows Remove with a confirmation on pending rows for admins only). Its line numbers are old; find the code. Its "docs freeze" note is out of date: update the API doc and add a changelog fragment. Tests first.

Before finishing, run `procoder format` on this task file via a temp file, confirm `procoder check` shows 0 unformatted, and commit.

## Acceptance criteria

- [x] `DELETE /api/requests/<id>` removes only pending requests, admin only, with the 400, 403 and 409 cases tested.
- [x] The claim and the removal are each a single rename; a test shows each order of the race ends with exactly one winner and no lost or duplicated request.
- [x] `gen_loop.sh` logs and skips a removed request and still runs the next one, with a test.
- [x] The Runs page shows Remove on pending rows for admins only, confirms, and shows the removed status, with web tests.
- [x] `procoder check`, the Python suite and the web checks and tests pass.

## Evidence

<!-- close-gate:begin sha256=c89b14b01eac009d3952d415a10eca2b1211f43b5e7a61b546a6c9f48e7df147 -->

Head: adbf34269d4aeb65ee586ea3e0fad48e5f18a910
Criteria sha256: aeaba3aed5865602b2bb3ea248e6f7904cd045d0adf57c9e23841c38ed981ce3

- reviewer: dubtitlerr-reviewer; review_sha adbf34269d4aeb65ee586ea3e0fad48e5f18a910; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261228-remove-queued-request/reviewer-adbf342.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info
- critic: dubtitlerr-critic; review_sha adbf34269d4aeb65ee586ea3e0fad48e5f18a910; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261228-remove-queued-request/critic-adbf342.json; findings: 0 blocker, 0 should-fix, 1 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52331446951/job/161851330318 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52331446951/job/161851330838 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52331446951/job/161851330933 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/161851673660                         |
| docs-drift                      | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52331453763/job/161851347794 |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52331453747/job/161851347437 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52331453747/job/161851347911 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52331453747/job/161851347913 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52331453747/job/161851347927 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52331453747/job/161851348044 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52331453747/job/161851347996 |

<!-- close-gate:end -->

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

### Fix round (2026-12-28)

- `review_requests.py`: request ids are validated with `_REQUEST_ID_RE.fullmatch()` against the exact `YYYYmmddTHHMMSS.ffffffZ-hex8` form create produces; anything else (including `preflight`, short ids, uppercase hex and a trailing newline) is 400. `remove()` now finds the pending file from a `REQUESTS_DIR` directory listing and builds every path from that listing's entry name/path, not from the request input (CodeQL path-expression fix, no suppression comment). If writing/replacing the removed record fails after the claim rename, the tmp file is removed and the file is renamed back to pending so the queue never shows a false pending record in `removed/` and a retry works.
- `gen_loop.sh`: CLI `finish` exits 2 when the request vanished; the missing-show-directory branch logs `vanished ... skipping` and continues the drain instead of stopping.
- `web/src/pages/Runs.svelte`: all Remove buttons are disabled while one removal is in flight (`removing !== null`), matching `removeRequest()`'s guard.
- `review_requests.py`: `list_requests()` docstring now includes `removed/`.
- `docs/review-api-v1.md`: states the exact accepted request-id form.
- Tests: added/updated Python tests for the exact-id 400 cases (including `preflight`, old short ids and trailing newline), rollback on failed write/replace, and the missing-show `next`→`finish` removal race; added a browser test that a removal disables every Remove button and asserts removal completes.
- Evidence: TDD RED (new exact-id cases, rollback and gen-loop race tests failed before the fix). GREEN: full Python suite `.venv/bin/python -m pytest -o addopts= -q` -> `7443 passed, 1 skipped, 6 warnings in 120.72s`, EXIT=0; targeted `tests/test_review_requests.py tests/test_review_routes_requests.py tests/test_gen_loop_requests.py` -> `155 passed in 8.85s`; `ruff check`/`ruff format --check` clean on changed Python files. Web: `npm run format:check`, `npm run check` (0 errors/0 warnings), `npm test` (127 passed), `npm run test:bundle` (4 passed), and `npx playwright test tests/browser/runs.spec.ts` -> `36 passed` (desktop + mobile). Gate (`.venv/bin` on PATH so pytest uses the repo venv): `procoder check` -> `8 clean, 0 unformatted, 0 unchecked, 1 out of scope, 221 hygiene finding(s) (0 blocking)`, EXIT=0.

## Review

64a7046 reviewer @ dubtitlerr-reviewer: PASS, verdict file reviews/20261228-remove-queued-request/reviewer-64a7046.json
criteria 5/5 met

64a7046 critic @ dubtitlerr-critic: PASS, verdict file reviews/20261228-remove-queued-request/critic-64a7046.json
criteria 5/5 met

1. [N1] `review_requests.py:993` — nit: _REQUEST_ID_RE uses '$' with .match(), which in Python accepts a trailing newline. Verified: remove('abc\n', ...) returns 404 'request not found' instead of 400 'invalid request id'. Use .fullmatch() or '\Z'.
2. [N2] `review_requests.py:1060` — nit: If writing tmp_path or calling os.replace(tmp_path, removed_path) fails after os.rename(pending_path, removed_path) (e.g. disk full), removed/<id>.json stays on disk with status 'pending', so list_requests() still shows it as pending while a retry of DELETE returns 409.
3. [N3] `web/src/pages/Runs.svelte:426` — nit: disabled={removing === req.id} disables only the clicked row's button while removeRequest() silently ignores clicks on other rows via `if (removing) return;` (line 169); using `disabled={removing !== null}` matches the guard.
4. [N4] `review_requests.py:641` — nit: list_requests() docstring still lists only requests_dir, done/, and failed/ and omits removed/.
5. [I1] `gen_loop.sh:284` — info: Reviewer verdict reviewer-64a7046.json confirmed against REVIEW_SHA 64a704602c4d90f0ebd9924fc6f6f649cc8eb077 and criteria_sha256; it carried 0 findings so prior is empty. Note: if a show directory is missing and an admin removes that request between `next` and `finish` at line 284, finish exits 1 and stops the drain until the next pass.

adbf342 reviewer @ dubtitlerr-reviewer: PASS, verdict file reviews/20261228-remove-queued-request/reviewer-adbf342.json
criteria 5/5 met

adbf342 critic @ dubtitlerr-critic: PASS, verdict file reviews/20261228-remove-queued-request/critic-adbf342.json
criteria 5/5 met

1. [N1] `review_requests.py:1028` — nit: find_file() iterates os.scandir(directory) without a `with` statement, relying on garbage collection to close the directory file descriptor. Use `with os.scandir(directory) as entries:`.
2. [I1] `review_requests.py:1026` — info: Reviewer verdict reviewer-adbf342.json confirmed against REVIEW_SHA adbf34269d4aeb65ee586ea3e0fad48e5f18a910 and criteria_sha256; it carried 0 findings so prior is empty. All five prior critic-64a7046 findings (N1-N4, I1) are verified fixed.
