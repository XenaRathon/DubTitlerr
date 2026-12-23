# review UI: port the user's 2026-12-23 Stitch redesign into web/

Status: open
Created: 2026-12-23
Type: code
Review: full
Route: none
Assigned: coder code-coder2 (tonight's release waits on this)
Reason: nightly step 0: the user rebranded all 16 screens of her Stitch project to match dubtitlerr.com.
Owns: web/** (sources, tests, package.json and lock), .procoder/todo/20261223-review-ui-stitch-port.md (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-revui, branch `design/review-ui-2026-12-23`, from origin/main d9bae8f

## Description

Read /home/xena/work/code/.team/notes/stitch-review-pull-1223-report.md (what changed, screen ids). Pull the 16 screens' HTML from Stitch project 12974120590913484710 (`npx --yes @google/stitch download screen <id> --project 12974120590913484710 --html`, or MCP get_screen + download_file), save them in /home/xena/work/code/.team/notes/stitch-review-html-1223/ (keep them: they are the next baseline), and change nothing in Stitch. Port them FAITHFULLY into `web/`: the Stitch screens are the intended look (layout, palette, type, icons, logo lockup, pills, frosted topbar, diff-card accents). Desktop and mobile screens of a page become one responsive page.

Only delivery changes: no CDN, web font links or other external requests (self-host Space Grotesk and Space Mono, e.g. @fontsource; inline or bundle the logo). Never invent behaviour or data: the version pill shows the running version from a real source (if the app exposes none to the page, leave the pill out and say so), counts come from the existing API, and a control the app cannot do today (the waveform scrubber, the 1x speed control, anything else) is left out or shown only as far as real behaviour supports, and listed in Result for the user. Keep existing behaviour, focus states, keyboard use and contrast.

Gate: the web tests and Playwright tests of web/ (see web/package.json), the Python review UI tests that assert on the served page, and `git diff --name-only origin/main | PATH="$PWD/.venv/bin:$PATH" procoder check --paths-from -`. Screenshots of every page at 390 and 1440 wide into /home/xena/work/code/.team/review/review-ui-20261223/, made with sample data only; look at them and fix what differs from the Stitch screens. Commit on the branch, no AI trailers, no personal names, addresses or local paths, don't push. If something needs a file outside Owns, say so and stop. Write only in Result. When done, `touch /home/xena/work/code/.team/notes/review-ui-port-1223.done`.

## Acceptance criteria

- [ ] Every page (inbox, episode review, shared lines, dashboard, glossary, runs, settings, sign in) matches its Stitch screens at 390 and 1440 wide, with screenshots in .team/review/review-ui-20261223/.
- [ ] The built page makes no external request; every number, version and label shown is real app data; each control left out or reduced is listed in Result.
- [ ] Web and Playwright tests and the review UI Python tests pass, existing behaviour is unchanged, procoder check passes and the diff stays inside Owns.

## Evidence

## Result
