# fix(web): review UI polish after the redesign

Status: closed 2026-12-23
Created: 2026-12-23
Type: code
Review: single
Route: none
Assigned: coder2 (code-coder2)
Reason: the user picked "fix all four and bundle Inter" (2026-12-23) after PR #198.
Owns: web/, review_server.py and its tests (only for item 2), changelog.d/ (one fragment), this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-uipolish, branch `fix/review-ui-polish`

## Description

Read `~/work/code/.team/roles/coder.md` and `AGENTS.md` first. Screenshots of today's state: /home/xena/work/code/.team/review/review-ui-20261223/. Stitch screens: /home/xena/work/code/.team/notes/stitch-review-html-1223/.

1. Phone dashboard (390px): the episode name wraps to four lines and the table is tight at the right edge. Make rows readable at 320-650px with no sideways page scroll; desktop unchanged.
2. The inbox episode pill "N left" counts only applied repairs (`review_server.py` around 420-436). Find what the inbox summary and Dashboard call pending, and make the pill say something true: same count as the lines still needing a decision in that episode, or a label that states what it counts. Explain the choice in Result.
3. Runs page on phones: a "stale since <time>" badge is `white-space: nowrap` and can push the page sideways; let it wrap.
4. Sidebar footer "Review workspace v0.1" is stale: remove it. Remove the orphaned `.brand-ver` CSS too.
5. Self-host Inter for body text like the other two fonts (OFL; keep its licence file beside it), no external requests; Latin subset, woff2 only.

Tests: web unit, bundle and full Playwright suite, the Python review UI tests, and `git diff --name-only origin/main | PATH=<venv>:$PATH procoder check --paths-from -` (venv: /home/xena/work/code/DubTitlerr/.venv). Screenshots of dashboard, inbox and runs at 390 and 1440 (sample data only) into /home/xena/work/code/.team/review/review-ui-polish/, and look at them. Commit, no AI trailers, don't push. Then `touch /home/xena/work/code/.team/notes/review-ui-polish.done`.

## Acceptance criteria

- [x] At 320-650px the dashboard and runs pages have readable rows and no sideways page scroll, including a long stale badge, covered by a browser test.
- [x] The episode pill's number or label is true for an episode with applied, refused and decided lines, covered by a test.
- [x] Inter is served by the app with its licence, the v0.1 footer and `.brand-ver` are gone, and no external request is made.

## Evidence

<!-- close-gate:begin sha256=5775cab0ab93c8ba6ae35aba3e683b05eae09e732c83fa449bd02ef9c6d3425a -->

Head: 1cd6a9d49b4c2b24c46897ea1ae00ceae69aadda
Criteria sha256: 3dadf1c8cfb975116c5d38277a0ba09378171a4fee73527f48ac751744e9ce32

- reviewer: code-reviewer; review_sha c25b3df77ad0c38e6406d340ffe39512763bc319; verdict PASS; file /home/xena/work/code/.team/reviews/20261223-review-ui-polish/reviewer-c25b3df.json; findings: 0 blocker, 0 should-fix, 2 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51428360750/job/158914474949 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51428360750/job/158914474521 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51428360750/job/158914475132 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/158914850809                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51428368438/job/158914489830 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51428368438/job/158914490799 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51428368438/job/158914490487 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51428368438/job/158914490298 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51428368438/job/158914490551 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51428368438/job/158914490747 |

<!-- close-gate:end -->

## Result

### What changed

- `web/src/pages/Dashboard.svelte` — at max-width 650px the status table becomes labelled episode cards (2-column grid, full-width Show/Episode/Updated), with `data-label` labels; desktop keeps the 860px table unchanged.
- `web/src/App.svelte` — inbox episode pill now renders `{ep.pending} left` instead of `{ep.admitted} left`.
- `web/src/pages/Runs.svelte` — at max-width 650px, stale badges (`data-status="stale"`) wrap (`white-space: normal`, `overflow-wrap: anywhere`); running badges stay nowrap.
- `web/src/lib/Sidebar.svelte`, `web/src/app.css` — removed the "Review workspace v0.1" footer and the orphaned `.version-line` and `.brand-ver` styles.
- `web/src/fonts.css`, `web/src/main.ts`, `web/src/assets/fonts/` — self-hosted Inter 400/500/600/700 Latin woff2 files (copied from pinned `@fontsource/inter@5.3.2`) with `OFL-Inter.txt` beside them; only woff2 `@font-face` sources.
- `web/package.json`, `web/package-lock.json` — added pinned `@fontsource/inter@5.3.2`; `test:bundle` now runs `tests/fonts.test.mjs` too.
- Tests: `web/tests/browser/dashboard.spec.ts`, `brand.spec.ts`, `runs.spec.ts`, new `web/tests/fonts.test.mjs`.
- `changelog.d/review-ui-polish.md` — one changelog fragment.
- Screenshots: `.team/review/review-ui-polish/{dashboard,inbox,runs}-{390,1440}.png` (fixture/sample data only), captured and inspected.

### Pill count choice (item 2)

- `/api/episodes` (`review_server.handle_index`) returns `pending` = all live undecided primary entries (applied + refused), `admitted`, and `refused`. Dashboard `pending_review_count` (`review_status._pending_count`) uses that same all-live count. The inbox summary line counts admitted repairs as needing a decision and names refused repairs separately; the episode panel lists both applied and refused undecided lines.
- Chose `{ep.pending} left` so the pill equals the lines still needing a decision in that episode, the episode panel's undecided entries, and Dashboard's Pending review column. No `review_server.py` change was needed because `pending` was already exposed.
- Fixture S01E01 has 3 applied + 1 refused = `4 left`; after deciding one line the test sees `3 left` (2 applied + 1 refused; 1 decided line gone). This is covered in `brand.spec.ts`.

### Evidence per criterion

- **Phone dashboard and runs (320–650, no sideways page scroll, covered by browser tests):**
  - `dashboard.spec.ts` new test sets 320, 390 and 650px; asserts document overflow <= 0, `.table-scroll` inner overflow <= 1px, first row inside viewport, episode cell `Neon Harbor - S01E01` wraps to <= 2 lines, and no axe violations. Failed before the change (`table region overflows by 690px` at 320px), passes after.
  - `runs.spec.ts` new test at 320/390/650 with a long show and stale timestamp asserts stale badge `whiteSpace === 'normal'`, document overflow <= 0 and no axe violations. `brand.spec.ts` still asserts the running badge stays `nowrap` at 390px.
- **Episode pill true for applied + refused + decided lines:** `brand.spec.ts` new test opens S01E01 (`4 left`), keeps one line original, saves, navigates back to inbox and asserts `3 left`; `brand.spec.ts` fixture pill test expects `4 left` for S01E01 and `2 left` for S01E02.
- **Inter self-hosted with licence, footer/`.brand-ver` gone, no external requests:**
  - `fonts.test.mjs` asserts pinned `@fontsource/inter`, `web/src/assets/fonts/OFL-Inter.txt` contains the SIL Open Font License 1.1 text, four Latin woff2 files exist, no woff/ttf/otf files exist in `src/assets/fonts`, and the built bundle has Inter Latin woff2 faces with no Inter `.woff` fallback.
  - `brand.spec.ts` asserts all HTTP requests share the app origin, at least one `.woff2` request and no `.woff` request occur, `getComputedStyle(document.body).fontFamily` contains `Inter`, `document.fonts.check('400 14px Inter')` is true, and `.brand-ver`, `.version-line` and "Review workspace v0.1" are absent.
- **Test commands (all foreground):**
  - `npm --prefix web run check` → `svelte-check found 0 errors and 0 warnings`.
  - `npm --prefix web run format:check` → all matched files use Prettier code style.
  - `npm --prefix web test` → `124 passed`.
  - `npm --prefix web run test:bundle` → `4 passed` (fonts + legacy-header checks).
  - Full Playwright suite (with the cached headless shell via `PLAYWRIGHT_CHROMIUM_EXECUTABLE` and the DubTitlerr venv on `PATH`) → `264 passed` (2.4m).
  - Python review UI tests (`tests/test_review_workspace.py tests/test_review_auth_roles.py tests/test_review_setup.py`) → 90 passed.
  - `git diff --name-only origin/main | PATH="$HOME/work/code/DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -` → `11 clean, 0 unformatted, 0 unchecked, 9 out of scope, 2 hygiene finding(s) (0 blocking)` (hygiene: existing release.yml timeout and Dockerfile CMD warnings).
- **Commit:** `1dc58aa 20261223-review-ui-polish: polish phone layouts, pill count, Inter`; no push; no AI trailers.

### Escalations

- None for the task. Note: running all 36 `tests/test_review*.py` files in one process hit one pre-existing order-dependent failure in `tests/test_review_server.py::test_an_unset_token_is_generated_persisted_0600_and_required` (passes alone; no Python files were changed by this task).

## Review

c25b3df reviewer @ code-reviewer: PASS, verdict file reviews/20261223-review-ui-polish/reviewer-c25b3df.json
criteria 3/3 met

1. [F1] `web/src/app.css:1544` — nit: All three 390px screenshots in .team/review/review-ui-polish/ (dashboard-390.png, inbox-390.png, runs-390.png) show the left ~25-30px covered by the mobile sidebar drawer mid-transition. That matches .sidebar's 0.2s translateX(-100%) transition when the capture script resizes from 1440px to 390px without waiting (or opening a fresh 390px viewport), not a layout bug. Re-capture after the transition completes (or at 390px directly) if using these PNGs as visual sign-off.
2. [F2] `web/src/pages/Dashboard.svelte:455` — nit: On phone cards (dashboard-390.png), nth-child(1) Show, nth-child(3) Episode, and nth-child(10) Updated span both columns, leaving nth-child(2) Season alone in the left half with empty space on the right. Span Season full width or pair Season with Stage/Status for tighter vertical rhythm.
3. [F3] `` — info: Checks: git-ro HEAD equals c25b3df77ad0c38e6406d340ffe39512763bc319; criteria_sha256 matches 3dadf1c8...; git-ro status clean; diff origin/main...c25b3df stays inside Owns (20 files: web/, changelog.d/review-ui-polish.md, task file); review_server.workspace_asset returns 200 for all 4 Inter woff2 files; dist external URL scan clean; fonts.test.mjs + noLegacyHeaders.test.mjs passed (4/4); web unit tests passed (124/124); review UI Python tests passed (90/90). Not re-run in this sandbox: svelte-check, format:check, Playwright (264 passed in Result), and procoder check (0 blocking in Result).
