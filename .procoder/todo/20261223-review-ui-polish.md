# fix(web): review UI polish after the redesign

Status: open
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

- [ ] At 320-650px the dashboard and runs pages have readable rows and no sideways page scroll, including a long stale badge, covered by a browser test.
- [ ] The episode pill's number or label is true for an episode with applied, refused and decided lines, covered by a test.
- [ ] Inter is served by the app with its licence, the v0.1 footer and `.brand-ver` are gone, and no external request is made.

## Evidence

## Result
