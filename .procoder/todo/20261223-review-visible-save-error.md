# fix(review): show why a save was refused and lead to the blocking line

Status: closed 2026-12-24
Created: 2026-12-23
Type: code
Review: single
Route: none
Story: #234 (split: the visible-error half ships first; the Remove line button follows separately)
Assigned: coder2 (code-coder2)
Reason: user is reviewing now; a refused save silently holds back the whole batch (user 2026-12-23: ship this half first).
Owns: web/, review_server.py (only if the refusal reason is not already returned), tests/, changelog.d/, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-saveerr, branch `fix/review-visible-save-error`
User decision (2026-12-23): fix rounds after rejections are pre-approved.

## Description

Read `~/work/code/.team/roles/coder.md`, `AGENTS.md` and `/home/xena/.agents/skills/test-driven-development/SKILL.md`.

When Save is refused (for example a corrected line cleared to empty), the review page must show why next to Save and point to the blocking line, and keep every staged choice. Both client-side and server-side refusals. The branch `feat/review-remove-line` (worktree /home/xena/work/code/DubTitlerr-remline) already contains work for this, mixed with the Remove line feature: take only the save-error part (copy or cherry-pick the relevant hunks, not the removal code), and check what its reviews said about it.

Test first: failing tests in their own commit, then the fix. Gate: web unit and browser tests touched, relevant Python tests, full suite once, `git diff --name-only origin/main | PATH=<venv>:$PATH procoder check --paths-from -` (venv /home/xena/work/code/DubTitlerr/.venv). Screenshot at phone width of the error state, sample data only, in /home/xena/work/code/.team/review/save-error/. No AI trailers, don't push. Then `touch /home/xena/work/code/.team/notes/save-error.done`.

## Acceptance criteria

- [x] A refused save shows the reason next to Save and leads to the blocking line, on phone width too.
- [x] Both client-side and server-side refusals are shown.
- [x] No staged choice is lost by a refused save.
- [x] No Remove line behaviour is included.

## Evidence

<!-- close-gate:begin sha256=73a08b63ad0951ad72bde5e1347b91e5489377ed5bd1219957bb0271990942b4 -->

Head: 051eae531f319a3d1e6d1ce3aa9c50a8db48e021
Criteria sha256: 3b7b3e746901a8120ed87c10a8e88d4297a5a33c9798ae898c392b15ba31fd50

- reviewer: code-reviewer; review_sha bc67d6c1750b0fe6a7863bdc09eab0331e13b620; verdict PASS; file /home/xena/work/code/.team/reviews/20261223-review-visible-save-error/reviewer-bc67d6c.json; findings: 0 blocker, 0 should-fix, 2 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51494911988/job/159139426709 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51494911988/job/159139426326 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51494911988/job/159139426713 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/159139789213                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51494915776/job/159139431624 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51494915776/job/159139431323 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51494915776/job/159139431633 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51494915776/job/159139431526 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51494915776/job/159139431512 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51494915776/job/159139431634 |

<!-- close-gate:end -->

## Result

### What changed

- `web/src/review.ts`: added `blockingCorrection()` to identify the first staged correction with invisible-only text.
- `web/src/App.svelte`: added `saveError` state and `evidenceEl`; client-side blank-correction refusal now shows the reason in the sticky save bar, clears any filter hiding the blocking row, selects it, scrolls it into view and focuses the correction textarea. Server `result.errors` are mapped back to rows by `id` or `index`; the reasons show in the save bar and the first blocked row is revealed the same way. Staged drafts are preserved on refusal, and the error clears when the choice is edited, cleared, or the episode/view changes. No Remove line verdict, button, shortcut, reason field, or apply-warning change was included.
- `web/src/app.css`: made `.save-bar` sticky, switched `.review-panel` to `overflow-x: clip; overflow-y: visible` with child border radii so sticky works, added `.save-actions`/`.save-error` layout and phone-width wrapping.
- `changelog.d/review-visible-save-error.md`: recorded the user-visible fix.
- `web/tests/browser/review-save-error.spec.ts`: browser tests for client-side and server-side refusals on both desktop and mobile projects.
- `web/tests/review.test.mjs`: unit test for `blockingCorrection()`.

### Evidence

- **Test-first commit:** `b341365` (`test(review): failing tests for visible refused-save guidance`), tests only. RED: `npm test` failed because `blockingCorrection` was missing (`tests/review.test.mjs` failed), and `npx playwright test tests/browser/review-save-error.spec.ts` failed 4/4 with `locator('.save-bar [role="alert"]')` not found on desktop and mobile.
- **Implementation commit:** `bd2cace` (`fix(review): show refused save reason next to Save and lead to the blocking line`), 4 files, no push.
- **Web checks:** `npm run format:check` → all matched files use Prettier code style; `npm run check` → `svelte-check found 0 errors and 0 warnings`; `npm test` → `125 pass, 0 fail`; `npm run build` → built.
- **Full browser suite:** `PATH=... npx playwright test --reporter=line` → `268 passed (2.4m)`, exit 0 (`/tmp/saveerr-playwright.log`), including the 4 new desktop/mobile refusal tests.
- **Python full suite:** `PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" python -m pytest -q` → exit 0 (all tests passed). No `review_server.py` change was needed: refusals already return per-entry reasons with `index`/`id`.
- **Gate:** `git diff --name-only origin/main | PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -` with temporary root `node_modules -> web/node_modules` symlink (removed afterwards) → `6 clean, 0 unformatted, 0 unchecked, 1 out of scope, 6 hygiene finding(s) (0 blocking)`, exit 0 (`/tmp/saveerr-gate.txt`). Hygiene findings are info-only.
- **Phone screenshots (390x844 CSS px, 780x1688 PNG, synthetic fixture data):** `.team/review/save-error/save-error-client-phone.png` and `.team/review/save-error/save-error-server-phone.png`.

### Escalations / notes

- No Remove line behavior is present in this branch's diff; the only source changes are the save-error guidance, sticky save bar/layout, helper, changelog, and tests.
- No escalation items outside `Owns:`.

## Review

bc67d6c reviewer @ code-reviewer: PASS, verdict file reviews/20261223-review-visible-save-error/reviewer-bc67d6c.json
criteria 4/4 met

1. [F1] `web/src/App.svelte:507` — nit: blockedRow is matched against pre-reload `rows`; if the server refused a row because it is stale and `loadEpisode()` removed it, revealBlockingLine() sets activeId to a row no longer in `entries`. Checking `live.has(r.id)` before choosing blockedRow (falling back to the general error banner) avoids activating a removed row.
2. [F2] `web/src/App.svelte:504` — nit: When result.saved === 0 and result.errors is non-empty, the pre-existing `message` line still displays '0 choices saved. Apply is a separate step; media was not rewritten.' alongside the saveError alert.
3. [F3] `` — info: Checks: git-ro HEAD equals bc67d6c1750b0fe6a7863bdc09eab0331e13b620; criteria_sha256 matches 3b7b3e74...; git-ro status clean; diff origin/main...HEAD stays inside Owns (7 files, Conventional Commits); test-first commit b341365 verified test-only (web/tests/browser/review-save-error.spec.ts, web/tests/review.test.mjs, +118/-1); web unit tests passed via review-run (PASS, exit 0); both phone screenshots visually inspected. Playwright (268 passed), svelte-check, format:check, npm run build, full Python suite, and procoder check from Result were not re-run in this sandbox.

bc67d6c reviewer @ code-reviewer: PASS, verdict file reviews/20261223-review-visible-save-error/reviewer-bc67d6c.json
criteria 4/4 met

1. [F1] `web/src/App.svelte:507` — nit: blockedRow is matched against pre-reload `rows`; if the server refused a row because it is stale and `loadEpisode()` removed it, revealBlockingLine() sets activeId to a row no longer in `entries`. Checking `live.has(r.id)` before choosing blockedRow (falling back to the general error banner) avoids activating a removed row.
2. [F2] `web/src/App.svelte:504` — nit: When result.saved === 0 and result.errors is non-empty, the pre-existing `message` line still displays '0 choices saved. Apply is a separate step; media was not rewritten.' alongside the saveError alert.
3. [F3] `` — info: Checks: git-ro HEAD equals bc67d6c1750b0fe6a7863bdc09eab0331e13b620; criteria_sha256 matches 3b7b3e74...; git-ro status clean; diff origin/main...HEAD stays inside Owns (7 files, Conventional Commits); test-first commit b341365 verified test-only (web/tests/browser/review-save-error.spec.ts, web/tests/review.test.mjs, +118/-1); web unit tests passed via review-run (PASS, exit 0); both phone screenshots visually inspected. Playwright (268 passed), svelte-check, format:check, npm run build, full Python suite, and procoder check from Result were not re-run in this sandbox.
