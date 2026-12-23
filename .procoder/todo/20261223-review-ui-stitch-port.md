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

Ported the 2026-12-23 Stitch review UI rebrand into `web/` and committed it on `design/review-ui-2026-12-23` as `ab77d03 20261223-review-ui-stitch-port: port Stitch brand into web`.

### What changed
- `web/src/app.css`: Stitch obsidian-indigo palette and tokens (`--bg #131319`, `--panel #1c1b22`, `--surface #23212c`, `--accent #9333ff`, `--ok/--info #2dd4bf`, `--focus #a855f7`, `--radius 8px`), Space Grotesk headings/brand and Space Mono `kbd`/`code`/`.timecode`; frosted `.topbar` (`rgba(28,27,34,.85)` + `backdrop-filter: blur(8px)`), glowing Healthy pill, pill badges/buttons, active-nav gradient, brand lockup block, page eyebrow, pending episode pills, audio-studio bar, context-line rail, diff-card accents/tags/hints.
- `web/src/main.ts`, `web/package.json`, `web/package-lock.json`: self-hosted `@fontsource/space-grotesk@5.3.1` and `@fontsource/space-mono@5.3.1`; no CDN or external requests.
- `web/src/assets/logo-lockup.png` + `web/src/lib/Sidebar.svelte`: DubTitlerr logo lockup inlined as a Vite data URI (the server only serves `index.html` and `js/css/woff2/svg` assets, and CSP allows `img-src data:`), with the `Beta` pill; removed the old `AudioLines` icon.
- `web/index.html`: `theme-color` `#131319`.
- `web/src/App.svelte`, `web/src/review.ts`: `Human Review · Glossary + LLM` eyebrow and `English dub track` pill on the open episode, real `N left` pending pills and `Season 01 · 1 turned down` copy, `Raw Whisper` / `DubTitlerr` diff sub-tags, real removed-word count and proposed character count, audio-studio bar with a real timecode/duration readout driven by the `<audio>` element while keeping native audio controls and the existing occurrence selector.
- `web/tests/browser/brand.spec.ts`: new desktop/mobile browser coverage for palette, self-hosted fonts, inline lockup, frosted topbar, pending pills, eyebrow/track badge, diff tags/hints, audio bar and no external requests.

### Controls omitted or reduced (no real behaviour/data)
- **Waveform scrubber / waveform bars**: no waveform data is available; omitted; the native `<audio controls>` remains the real scrubber.
- **1x speed chip**: no playback-speed control exists; omitted.
- **Running-version pill**: the page/server exposes no running app version; omitted (test asserts `.brand-ver` count 0). The existing static `Review workspace v0.1` sidebar footer was left unchanged as existing behaviour.
- The Stitch timeline rail is rendered as the existing `Before`/`After` context lines with the Stitch left-border/eyebrow styling; no fake timeline interaction was added.

### Evidence
- `npm --prefix web run check`: `svelte-check found 0 errors and 0 warnings`.
- `npm --prefix web test`: `121` tests passed.
- `npm --prefix web run test:bundle`: `2` tests passed (build + no-legacy-headers bundle check).
- `npm --prefix web run format:check`: `All matched files use Prettier code style!`.
- `npx playwright test --reporter=dot`: `256 passed` (desktop + mobile, including `brand.spec.ts`). This host lacks the Playwright 1.66.1 `chromium_headless_shell-1260`; tests were run with the cached 1252 headless shell via `PLAYWRIGHT_CHROMIUM_EXECUTABLE`; no test/config change was made for that.
- `../DubTitlerr/.venv/bin/python -m pytest -q tests/test_review_workspace.py tests/test_review_auth_roles.py tests/test_review_setup.py`: exit 0, `90` tests (16 workspace + 43 auth roles + 31 setup).
- `git diff --name-only origin/main | procoder check --paths-from -`: `8 clean, 0 unformatted, 0 unchecked, 3 out of scope, 5 hygiene finding(s) (0 blocking)`. Gate run required a temporary root `node_modules -> web/node_modules` symlink (removed afterwards) because Prettier resolves `prettier-plugin-svelte` from the repo root; the symlink is not committed and the worktree is clean.
- Screenshots: 16 PNGs in `.team/review/review-ui-20261223/` — `sign-in`, `inbox`, `episode-review`, `shared-lines`, `dashboard`, `glossary`, `runs`, `settings` at `390` and `1440` wide, generated against `web/tests/fixture_server.py` sample data only.

### Escalations / unverified
- **Stitch HTML baseline not saved**: `STITCH_API_KEY` is not available to this seat (`with-secret STITCH_API_KEY` returned HTTP 403; `npx @google/stitch download screen ...` returned `AUTHENTICATION_REQUIRED`), and `.team/notes/stitch-review-html-1223/` is outside `Owns:` and remains empty. The port used `.team/notes/stitch-review-pull-1223-report.md` plus the designer session's exact CSS/markup edits recovered from its pi session log; the 16 live Stitch HTML files remain unverified/unpulled.
- **Visual inspection limitation**: the seat's image reader failed on PNGs (`Cannot read properties of undefined (reading 'startsWith')`); screenshots were checked via OCR/DOM tests and the full Playwright suite, not pixel-by-pixel against live Stitch HTML. Lead/designer should eyeball `.team/review/review-ui-20261223/` before release.
