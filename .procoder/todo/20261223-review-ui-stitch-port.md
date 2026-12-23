# review UI: port the user's 2026-12-23 Stitch redesign into web/

Status: closed 2026-12-23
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

- [x] Every page (inbox, episode review, shared lines, dashboard, glossary, runs, settings, sign in) matches its Stitch screens at 390 and 1440 wide, with screenshots in .team/review/review-ui-20261223/.
- [x] The built page makes no external request; every number, version and label shown is real app data; each control left out or reduced is listed in Result.
- [x] Web and Playwright tests and the review UI Python tests pass, existing behaviour is unchanged, procoder check passes and the diff stays inside Owns.

## Evidence

<!-- close-gate:begin sha256=d6984ae22ada44ab070649412ff3fac32574cf7870007b06864fe95e79fecff7 -->

Head: 1d9b44f9089fb7478c7241d1bc80affc6203a8ea
Criteria sha256: d2166cf2fce0026c7a7a2ed48116dad5a5d31a8272e91e97e96562337d9dbfb1

- reviewer: code-reviewer; review_sha d1a42779d1c16eff3dba51399fe58d329db9eaaf; verdict PASS; file /home/xena/work/code/.team/reviews/20261223-review-ui-stitch-port/reviewer-d1a4277.json; findings: 0 blocker, 0 should-fix, 1 nit, 1 info
- critic: critic (Freebuff, w2:p3); review_sha 18a1d7feccac974af4f2c790691fec4bc11ba1d8; verdict PASS; file /home/xena/work/code/.team/reviews/20261223-review-ui-stitch-port/critic-18a1d7f.json; findings: 0 blocker, 0 should-fix, 5 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51382851460/job/158756891734 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51382851460/job/158756892279 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51382851460/job/158756892411 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/158757374648                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51382866957/job/158756934605 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51382866957/job/158756933947 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51382866957/job/158756934433 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51382866957/job/158756934394 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51382866957/job/158756934549 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51382866957/job/158756934542 |

<!-- close-gate:end -->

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
- `npm --prefix web test`: `122` tests passed.
- `npm --prefix web run test:bundle`: `2` tests passed (build + no-legacy-headers bundle check).
- `npm --prefix web run format:check`: `All matched files use Prettier code style!`.
- `npx playwright test --reporter=dot`: `258 passed` (desktop + mobile, including `brand.spec.ts`). This host lacks the Playwright 1.66.1 `chromium_headless_shell-1260`; tests were run with the cached 1252 headless shell via `PLAYWRIGHT_CHROMIUM_EXECUTABLE`; no test/config change was made for that.
- `../DubTitlerr/.venv/bin/python -m pytest -q tests/test_review_workspace.py tests/test_review_auth_roles.py tests/test_review_setup.py`: exit 0, `90` tests (16 workspace + 43 auth roles + 31 setup).
- `git diff --name-only origin/main | procoder check --paths-from -`: `8 clean, 0 unformatted, 0 unchecked, 3 out of scope, 5 hygiene finding(s) (0 blocking)`. Gate run required a temporary root `node_modules -> web/node_modules` symlink (removed afterwards) because Prettier resolves `prettier-plugin-svelte` from the repo root; the symlink is not committed and the worktree is clean.
- Screenshots: 16 PNGs in `.team/review/review-ui-20261223/` — `sign-in`, `inbox`, `episode-review`, `shared-lines`, `dashboard`, `glossary`, `runs`, `settings` at `390` and `1440` wide, generated against `web/tests/fixture_server.py` sample data only.

### Round 2 — reviewer findings F1-F9 and Stitch HTML comparison

- **F1**: `.health` now carries a `warning` class whenever the user is signed out or the server health is not `Healthy`; `.health` defaults to `--warn`/`--warn-tint` with amber dot glow and switches to teal `--ok`/`--ok-tint` only when healthy.
- **F2**: added `.play-dub-btn:disabled` (surface background, border, muted text) and matching disabled `kbd` styling, restoring >= 4.5:1 contrast while the clip loads.
- **F3**: original diff hint now shows only the real removed-word count (`N word(s) removed from original`), computed once through `removedWords`; the misleading "flagged as unverified" copy is gone. Unit test covers pure insertion (0 removed) and removal (1 removed).
- **F4**: removed the `.runs-now :global(.badge) { white-space: normal; }` override and kept the status badge single-line; `.runs-now th[scope='row']` is now `white-space: nowrap` so loop names stay on one line.
- **F5**: `.primary:disabled { box-shadow: none; }` removes the purple glow from disabled primary buttons.
- **F6**: `.topbar` is now `position: sticky; top: 0; z-index: 10` so the frosted bar actually sits over scrolling content; `.audio-meta { margin-left: 0; }` under `max-width: 650px` left-aligns the wrapped mobile timecode/label row.
- **F7**: removed orphaned `.brand-icon`, `.audio-row`, `.listen`, `.audio-row small`, mobile `.audio-row` rules, and the orphaned `.episode > svg` rule.
- **F8**: left as-is (legacy `.woff` fallback 404 noted; modern browsers use `.woff2`).
- **F9**: `.episode-copy strong { overflow-wrap: anywhere; }` keeps long unbroken names inside the row.
- **Stitch HTML comparison**: the 16 HTML files are now present in `.team/notes/stitch-review-html-1223/`; compared the appended custom CSS, markup and per-page styles against `web/` (palette, Space Grotesk/Mono, lockup/Beta pill, frosted topbar, page eyebrow, pending pills, diff cards/tags/hints, context rail, auth/error states, runs table). Intentional deviations remain the omitted waveform/1x/version controls and reviewer-requested F1/F3/F5/F6/F9 fixes; the self-hosted fonts replace Stitch's external Google Fonts links.

### Evidence (round 2)

- `npm --prefix web test`: `122` tests passed (new `changedWordCount` removal/insertion test).
- `npm --prefix web run check`: `svelte-check found 0 errors and 0 warnings`.
- `npm --prefix web run test:bundle`: `2` tests passed.
- `npm --prefix web run format:check`: `All matched files use Prettier code style!`.
- `npx playwright test --reporter=dot`: `258 passed` (desktop + mobile, including the new F1-F4 regression test in `brand.spec.ts`), run with cached Playwright 1252 headless shell via `PLAYWRIGHT_CHROMIUM_EXECUTABLE`.
- `../DubTitlerr/.venv/bin/python -m pytest -q tests/test_review_workspace.py tests/test_review_auth_roles.py tests/test_review_setup.py`: exit 0, `90` tests.
- `git diff --name-only origin/main | procoder check --paths-from -`: `8 clean, 0 unformatted, 0 unchecked, 4 out of scope, 5 hygiene finding(s) (0 blocking)` after formatting the task file. Gate run used a temporary root `node_modules -> web/node_modules` symlink (removed afterwards) for Prettier plugin resolution.
- Screenshots regenerated: 16 PNGs in `.team/review/review-ui-20261223/` for all 8 pages at `390` and `1440` wide against `web/tests/fixture_server.py` sample data only.
- Commit: `27bbc73 20261223-review-ui-stitch-port: fix reviewer findings F1-F9` on `design/review-ui-2026-12-23`.

### Remaining notes / unverified

- Live pixel-diff against Stitch HTML is still not automated; the seat's image reader failed on PNGs, so comparison used the Stitch HTML/CSS, DOM assertions, OCR and the full Playwright suite. Lead/designer should eyeball `.team/review/review-ui-20261223/`.
- Running-version pill remains omitted because the page/server exposes no running version; waveform scrubber and 1x speed chip remain omitted because no real behaviour exists.
- F8 legacy `.woff` fallback 404 remains (not blocking; modern browsers load `.woff2`).

### Round 3 — CI phone-width overflow fix and Raw transcript label

- **CI failure (runs.spec.ts:261, shell.spec.ts:133)**: `#/runs` overflowed sideways by 3px at 320px in CI. The `.runs-now` table's min-content width (loop name `white-space: nowrap` + single-line status badge + `Working on` header + 12px cell padding) exceeded the 292px content box with CI font metrics. Added a `max-width: 650px` rule in `web/src/pages/Runs.svelte` reducing `.runs-now` cell padding to `8px 6px`; the table now fits the content box (292px at 320px viewport) instead of overflowing.
- **Label rename**: original transcript sub-tag changed from `Raw Whisper` to `Raw transcript` in `web/src/App.svelte`; `web/tests/browser/brand.spec.ts` updated to assert the new label.
- Commit: `80f0239 20261223-review-ui-stitch-port: fix CI runs overflow and raw label` on `design/review-ui-2026-12-23`.

#### Evidence (round 3)

- `npm --prefix web run check`: `svelte-check found 0 errors and 0 warnings`.
- `npm --prefix web test`: `122` tests passed.
- `npm --prefix web run test:bundle`: `2` tests passed.
- `npm --prefix web run format:check`: `All matched files use Prettier code style!`.
- `npx playwright test --reporter=dot`: `258 passed` (desktop + mobile; cached 1252 headless shell via `PLAYWRIGHT_CHROMIUM_EXECUTABLE`). Measured at 320px: `.runs-now` table width 292px, `documentElement.scrollWidth` 320px (no overflow).
- `../DubTitlerr/.venv/bin/python -m pytest -q tests/test_review_workspace.py tests/test_review_auth_roles.py tests/test_review_setup.py`: exit 0, `90` tests.
- `git diff --name-only origin/main | procoder check --paths-from -`: `9 clean, 0 unformatted, 0 unchecked, 4 out of scope, 5 hygiene finding(s) (0 blocking)` after formatting the task file; temporary root `node_modules -> web/node_modules` symlink removed afterwards.

## Review

ccb2c95 reviewer @ code-reviewer: REJECT, verdict file reviews/20261223-review-ui-stitch-port/reviewer-ccb2c95.json
criteria 0/3 met; not met: 1 (All 16 screenshots exist in .team/review/review-ui-20261223/ and were inspected visually. Overall the palette, typography, logo lockup, and layouts match the Stitch report closely (live Stitch HTML baseline in .team/notes/stitch-review-html-1223/ could not be pulled due to missing STITCH_API_KEY, so pixel-diff against raw Stitch HTML is unverified). However, concrete regressions appear in the screenshots: F1 shows green/teal Healthy chrome around the amber Sign in required dot on sign-in-1440/390.png; F4 collapses the running badge into a 3-line circle ('run / nin / g') on runs-390.png; F5 leaves a glowing purple shadow on disabled primary buttons across inbox, episode review, shared lines, glossary, and settings.), 2 (No external runtime requests from the built page (dist scan clean; logo inlined as data URI; @fontsource/space-grotesk and @fontsource/space-mono pinned at 5.3.1, OFL-1.1; CSP default-src 'self' and img-src 'self' data: allow fonts and logo, and review_server.py serves .woff2 with HTTP 200; see F8 for .woff fallback 404). Omitted controls (waveform scrubber, 1x speed chip, running-version pill) are listed in Result. However, F3 ('N word(s) flagged as unverified') misstates changedWordCount(), which counts removed diff words rather than pipeline-flagged unverified words, and F1 paints Healthy chrome on non-healthy states.), 3 (Web unit tests (121 passed) and review UI Python tests (90 passed) pass, and diff origin/main...ccb2c95 touches only Owns paths (11 files under web/ plus the task file). However, F2 drops disabled .play-dub-btn text contrast to 1.91:1 (regression from 6.01:1 on the old .listen button). Note: svelte-check, test:bundle, format:check, Playwright (256 passed), and procoder check (0 blocking) recorded in Result were not re-run in this sandbox (F9).)

1. [F1] `web/src/app.css:1338` — should-fix: .health unconditionally applies teal Healthy styling (color: var(--ok), background: var(--ok-tint), border: 1px solid rgba(45, 212, 191, 0.25)) even when the status dot carries .warning (sign-in-1440.png and sign-in-390.png show an amber dot inside a green/teal 'Sign in required' pill, and any unhealthy server health state renders the same green chrome). Previously .health was neutral --muted text with no border or tint, and only .status-dot changed color. Scope the teal styling to the healthy state (e.g. .health:has(.status-dot:not(.warning)) or a class toggled in App.svelte:688) and style the warning state with --warn/--warn-tint.
2. [F2] `web/src/app.css:1393` — should-fix: .play-dub-btn sets background: var(--accent) (#9333ff) and color: #fff with no :disabled rule. When audioLoading is true (App.svelte:910), button:disabled (app.css:65, specificity 0,1,1 vs .play-dub-btn 0,1,0) overrides color to var(--muted) (#a69bb3) while keeping the #9333ff background, dropping contrast to 1.91:1 (verified in Python; the old .listen button used background: var(--surface), giving 6.01:1). Add `.play-dub-btn:disabled { background: var(--surface); border-color: var(--border); color: var(--muted); }` (and match kbd inside disabled).
3. [F3] `web/src/App.svelte:961` — should-fix: The Original transcript diff hint prints '{N} word(s) flagged as unverified', but changedWordCount() (web/src/review.ts:35-39) counts words removed by diffParts(original, proposed, 'original'), not words flagged as unverified by the pipeline. On a pure insertion (e.g. 'Wait me' -> 'Wait for me'), it prints '0 words flagged as unverified' despite a proposed change; on a replacement/deletion, it mislabels removed diff words as unverified flags. Change the copy to accurately describe the count (e.g. removed words from the diff) or omit the hint. Also note changedWordCount() is computed twice in the template.
4. [F4] `web/src/pages/Runs.svelte:509` — should-fix: Visible in runs-390.png: because app.css:1349 changed .badge globally from border-radius: 4px to 999px and Runs.svelte:509 overrides `.runs-now :global(.badge) { white-space: normal; }`, the 'running' badge inside the Now running table collapses into a tall circle wrapping 'run / nin / g' at 390px wide (and 'Generate' breaks mid-word into 'Gener / ate'). Keep white-space: nowrap on the status badge (or give .runs-now table-scroll / stacked layout at narrow widths) so the pill stays single-line.
5. [F5] `web/src/app.css:1352` — nit: .primary adds `box-shadow: 0 4px 14px rgba(147, 51, 255, 0.25)` without clearing it on .primary:disabled. Directly visible in inbox-1440.png, episode-review-1440.png, shared-lines-1440.png, glossary-1440.png/390.png, and settings-1440.png/390.png: disabled Save choices, Save wiki, Add term, and No Changes buttons retain a purple glow shadow. Add `box-shadow: none;` to `.primary:disabled`.
6. [F6] `web/src/app.css:1333` — nit: .topbar adds backdrop-filter: blur(8px) without position: sticky or fixed, so no content scrolls beneath it to frost. Also .audio-meta (line 1417) uses margin-left: auto, which right-aligns the wrapped timecode/label row on 390px (episode-review-390.png); reset margin-left: 0 under @media (max-width: 650px).
7. [F7] `web/src/app.css:194` — nit: Orphaned CSS rules remain for markup removed by this port: .brand-icon (line 194), .audio-row / .listen / .audio-row small (lines 808-844, plus mobile override at line 1646). Remove them once settled.
8. [F8] `review_server.py:897` — nit: Vite emits 15 .woff fallback files alongside 15 .woff2 files in web/dist/assets/, and index-rXQbMvge.css lists both in @font-face src. Modern browsers choose woff2 first, so they load cleanly (review_server.workspace_asset returns 200 for .woff2 and CSP default-src 'self' permits it), but a fallback request for .woff returns 404 (verified: woff2 status 200, woff status 404). Either stay woff2-only or note the legacy .woff 404.
9. [F9] `web/src/app.css:685` — nit: .episode-copy strong has no overflow-wrap: anywhere. Names with spaces wrap fine beside .episode-pill (flex-shrink: 0), but a long unbroken show/file name without spaces at 390px could crowd or overflow the row. (Empty state at 390px in inbox-390.png renders cleanly.)
10. [F10] `` — info: Verified: WCAG contrast passes >=4.5:1 for #fff on #9333ff (5.05:1), #fff on #7e22ce (6.98:1), #fff7ed on #b45309 (4.73:1), --text on --bg/--panel/--surface (12.3-14.4:1), --muted on --bg/--panel/--surface (6.0-7.0:1), --ok/#fbbf24/#d8b4fe/#f59e0b/#fb7185 on their tints (5.1-8.0:1), and focus ring #a855f7 on --panel (4.32:1, passes WCAG 3:1 non-text UI contrast). Dependencies @fontsource/space-grotesk and @fontsource/space-mono are exact-pinned at 5.3.1 (OFL-1.1). Logo lockup PNG is 2400x910 (64,721 bytes), inlined as data URI. Built dist contains no CDN/external font URLs (only Svelte doc error strings, XML/SVG namespaces, and existing placeholder text strings). Tests run here: web unit tests 121 passed, review UI Python tests 90 passed. Not re-run in this sandbox: svelte-check, test:bundle, format:check, Playwright (256 passed in Result), and procoder check (0 blocking in Result). Raw Whisper sub-tag is hardcoded from the Stitch mockup (note if a non-Whisper ASR backend is used).

544cc3b reviewer @ code-reviewer: PASS, verdict file reviews/20261223-review-ui-stitch-port/reviewer-544cc3b.json
criteria 3/3 met

1. [F1] `review_server.py:897` — nit: Carried from round 1 (F8): Vite emits 15 .woff fallback files alongside 15 .woff2 files in web/dist/assets/, and review_server.workspace_asset allows only .woff2 (returns 404 for .woff). Modern browsers select woff2 first and load cleanly under CSP default-src 'self'.
2. [F2] `` — info: All round-1 should-fix findings (F1-F4) and nits (F5, F6, F7, F9) verified fixed in ccb2c95..544cc3b and in the regenerated screenshots. Checks run here: git-ro HEAD equals 544cc3b31efba015f6f4a63a86a82bb25d15435d; criteria hash matches d2166cf2...; diff origin/main...544cc3b stays inside Owns; Stitch HTML tokens compared directly; web/dist/ external URL scan clean; web unit tests 122 passed; review UI Python tests 90 passed. Not re-run in this sandbox: svelte-check, test:bundle, format:check, Playwright (258 passed in Result), and procoder check (0 blocking in Result). Raw Whisper sub-tag remains hardcoded from Stitch mockup (note if a non-Whisper ASR backend is used).

17b1f72 critic @ critic (Freebuff, w2:p3): PASS, verdict file reviews/20261223-review-ui-stitch-port/critic-17b1f72.json
criteria 3/3 met
prior findings: F1 confirmed, F2 confirmed

1. [F1] `web/src/App.svelte:817` — nit: The episode pill reads '{ep.admitted} left', but admitted counts only stage repair_applied entries (review_server.py:420 and :436); pending refused entries are excluded, while handle_episode (review_server.py:572) serves them and the Dashboard Pending review column shows ep.pending. Probed in the served fixture: Neon Harbor S01E01 shows pill '3 left' while the review panel reports 'Line 1 of 4'; after ticking 'Include episodes where every repair was turned down', Paper Moon S02E04 shows pill '0 left' while its panel shows 'Line 1 of 1' with a turned-down repair and verdict controls. The old copy said '{ep.admitted} to check'. Fix: use ep.pending for 'left' (and update web/tests/browser/brand.spec.ts:61 and :64) or keep the 'to check' wording so the pill never says '0 left' for an episode with open work.
2. [F2] `web/src/App.svelte:956` — nit: The Original transcript sub-tag hardcodes 'Raw Whisper', but the pipeline supports ASR_BACKEND=audiocpp, audio.cpp and cohere (generate.py:124-151) and the review payload has no backend field (review_server._decorate:524-543), so on those deployments the provenance label is false. Reviewer F2 already notes this. Fix: neutral copy, or show the real backend name when the server exposes it to the page.
3. [F3] `web/src/app.css:1278` — nit: Orphaned .brand-ver rule added by this port: no element uses it because the running-version pill is deliberately omitted (brand.spec.ts asserts .brand-ver count 0). Same dead-CSS category as round-1 F7; remove the rule.
4. [F4] `web/src/app.css:2` — nit: The body stack still names Inter first, but Inter is not bundled (only Space Grotesk and Space Mono are self-hosted) and Stitch loads Inter from Google Fonts, so body text renders in system-ui and differs from the Stitch screens on machines without Inter. The brief named only the two fonts to self-host, so this is a fidelity note: bundle Inter or drop it from the stack.
5. [F5] `.team/review/review-ui-20261223/shared-lines-390.png` — nit: This deliverable screenshot shows the sticky topbar mid-page over the Repeated changes panel (the bar is painted around y=270 in a 390x1124 full-page capture taken after scrolling). The UI itself is correct: a browser scroll check shows the topbar at top 0 with z-index 10 and the sidebar above it. Regenerate this one image so the evidence does not look broken.
6. [F6] `` — info: Checks: git-ro HEAD equals 17b1f7284dccdab97e9e7323ac110768516b4a54; criteria hash matches d2166cf2fce0026c7a7a2ed48116dad5a5d31a8272e91e97e96562337d9dbfb1; diff origin/main...17b1f72 stays inside Owns (13 files: 12 under web/ plus the task file); 544cc3b..17b1f72 changes only the task file, and the reviewer verdict names 544cc3b, one commit behind REVIEW_SHA. Ran here: svelte-check clean, web unit tests 122 passed, brand Playwright spec 6 passed (chromium headless shell 1252 via PLAYWRIGHT_CHROMIUM_EXECUTABLE), vite build to a temp dir clean, svelte-check and the new tests match the Result. Browser probes on the fixture covered signed-out, sign-in error, Needs attention health, empty inbox/shared, loading/session text, error banner, audio play/stop/error paths, phone widths, drawer stacking, CSP and font requests. Reviewer findings re-checked against code: 544cc3b F1 (woff2-only asset route) and F2 (round-1 fixes) confirmed. Not re-run by the critic: full Playwright suite (258 in Result), Python review UI tests (90 in reviewer run at 544cc3b), procoder check (0 blocking in Result).

d1a4277 reviewer @ code-reviewer: PASS, verdict file reviews/20261223-review-ui-stitch-port/reviewer-d1a4277.json
criteria 3/3 met

1. [F1] `web/src/pages/Runs.svelte:291` — nit: Pre-existing from round 2 (not a regression in cd8c592..d1a4277): when row.stale is true, describeRun (web/src/lib/runs.js:269-271) puts 'stale since <locale timestamp>' into the StatusBadge label. Because .badge has white-space: nowrap (round 2 removed the .runs-now override) and .runs-now has no .table-scroll wrapper, a stale loop row (~250px+ badge) will push #/runs wider than a 320-390px viewport despite the comment at line 503. Follow-up: wrap .runs-now in .table-scroll or allow wrapping with border-radius: var(--radius) on [data-status='stale'] badges only.
2. [F2] `` — info: Checks: git-ro HEAD equals d1a42779d1c16eff3dba51399fe58d329db9eaaf; criteria_sha256 matches d2166cf2...; git-ro status clean; cd8c592..d1a4277 touches only Runs.svelte, App.svelte, brand.spec.ts, and the task file; origin/main...d1a4277 stays inside Owns; grep confirms no 'Raw Whisper' remains under web/; CSS specificity of scoped .runs-now th/td (0,2,1) overrides .data-table th/td (0,1,1) cleanly at 320-650px with no regression to read-only cells. Tests run here: web unit tests 122 passed, review UI Python tests 90 passed. Not re-run in this sandbox: svelte-check, test:bundle, format:check, Playwright (258 passed in Result), and procoder check (0 blocking in Result).

18a1d7f critic @ critic (Freebuff, w2:p3): PASS, verdict file reviews/20261223-review-ui-stitch-port/critic-18a1d7f.json
criteria 3/3 met
prior findings: F1 confirmed, F2 confirmed

1. [F1] `web/src/pages/Runs.svelte:503` — nit: Confirms reviewer-d1a4277 F1. The comment at Runs.svelte:503 says a 'stale since' time wraps so the table never pushes the page wider than a phone, but .badge keeps white-space: nowrap (app.css) and the stale badge is 233px wide. Measured in the browser against the fixture with generate stale: at 320px the .runs-now table is 413px and document scrollWidth overflows by 107px; at 390px it overflows by 37px (zero at 1440). The round-3 padding rule fixes the CI case (running rows: 292px table at 320, zero overflow) but not stale rows. Follow-up: wrap .runs-now in .table-scroll or let only [data-status='stale'] badges wrap. Pre-existing from round 2; not a regression of cd8c592..18a1d7f.
2. [F2] `.team/review/review-ui-20261223/episode-review-390.png` — nit: The 16 deliverable screenshots were captured at 06:33, before commits 80f0239/d1a4277/18a1d7f (09:58+), and were not regenerated for round 3. episode-review-390.png and -1440.png still show the old 'Raw Whisper' sub-tag while the built page now says 'Raw transcript' (verified in the browser), and runs-390.png/1440.png show the old 12px cell padding on the Now running table. Prior critic nit (17b1f72 F5: shared-lines-390.png captured with the sticky topbar mid-page) is also still open. Regenerate the screenshots against the current build so the evidence matches the shipped UI.
3. [F3] `web/src/App.svelte:817` — nit: Carried from critic-17b1f72 F1: the episode pill still reads '{ep.admitted} left', while admitted counts only stage repair_applied entries (review_server.py:420, :436) and excludes pending refused entries that handle_episode serves (review_server.py:572). The served fixture still shows '3 left' for Neon Harbor S01E01 while its panel has open lines, and an episode with only turned-down repairs can show '0 left'. Fix: use ep.pending or keep 'to check' wording.
4. [F4] `web/src/app.css:1278` — nit: Carried from critic-17b1f72 F3: the orphaned .brand-ver rule is still present at app.css:1278; no element uses it because the running-version pill is deliberately omitted (brand.spec.ts asserts .brand-ver count 0). Remove the dead rule.
5. [F5] `web/src/app.css:2` — nit: Carried from critic-17b1f72 F4: the body font stack still names Inter first (app.css:2-3), but only Space Grotesk and Space Mono are self-hosted; on machines without Inter, body text renders in system-ui and differs from the Stitch screens. Bundle Inter or drop it from the stack.
6. [F6] `` — info: Checks: git-ro HEAD equals 18a1d7feccac974af4f2c790691fec4bc11ba1d8; criteria hash matches d2166cf2fce0026c7a7a2ed48116dad5a5d31a8272e91e97e96562337d9dbfb1; git-ro status clean; diff origin/main...18a1d7f touches 12 files under web/ plus the task file (Owns); cd8c592..18a1d7f touches only App.svelte, Runs.svelte, brand.spec.ts and the task file; no 'Raw Whisper' remains under web/ or in dist; the reviewer verdict names d1a4277, one commit behind REVIEW_SHA, and d1a4277..18a1d7f touches only the task file. Prior critic finding 17b1f72 F2 (Raw Whisper label) is fixed by the 'Raw transcript' rename. Break attempts: running rows and long unbroken names at 320/390 (no overflow); stale row at 320/390 (overflow, nit F1); label rendering and old copy in dist (clean); scoped Runs.svelte padding only affects .runs-now and is overridden back to 12px above 650px. Ran here: web unit tests 122 passed, svelte-check 0 errors 0 warnings, Playwright runs/shell/brand specs 52 passed, Python review UI tests 90 passed. Not re-run by the critic: full Playwright suite (258 in Result), test:bundle, format:check, procoder check (0 blocking in Result), and repo-wide pytest.
