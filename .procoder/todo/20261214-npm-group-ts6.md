# chore(web): land Dependabot's npm group (#100) with TypeScript held at 6; supersedes #86

Status: closed 2026-12-15
Created: 2026-12-14
Type: code
Assigned: coder (Freebuff, Muse Ember 1.1)
Reason: 20261214-dependabot-triage (Freebuff): #100 fails review-ui because typescript 7.0.2 has no JS API and is outside the peer ranges of svelte-check 4.8.0 and typescript-eslint 8.75.0. The other 10 updates pass. #86 (minimatch GHSA-cf2h-pxjq-68xw) is covered by #100's minimatch 11.0.12.
Owns: web/package.json, web/package-lock.json, .github/dependabot.yml (the npm block only), .procoder/todo/20261214-npm-group-ts6.md (Result only)
Checkout: /home/xena/work/code/DubTitlerr-npm-ts6, branch `chore/npm-group-ts6`, from origin/main 1454d00

## Description

Take PR #100's updates except `typescript`:

- `@lucide/svelte` 1.90.0
- `svelte` 5.60.2
- `@axe-core/playwright` 4.14.1
- `@playwright/test` 1.66.0
- `@sveltejs/vite-plugin-svelte` 7.3.3
- `prettier` 3.10.2
- `prettier-plugin-svelte` 4.2.0
- `svelte-check` 4.8.0
- `typescript-eslint` 8.75.0 or later
- `vite` 8.4.2

Pin `typescript` to `^6.0.0` and regenerate the lockfile with `npm install`. Work in a fresh `web/node_modules` inside this checkout: never the shared one, and no symlink.

In the npm block of `.github/dependabot.yml`, add an ignore for `typescript` with `version-update:semver-major`, with a comment to remove it once svelte-check and typescript-eslint support TypeScript 7.1+.

If prettier 3.10 reformats any file, that formatting change is in scope only for files under `web/`. List them.

Commit on the branch. Don't push and don't touch GitHub: the lead pushes, then closes #100 and #86 as superseded.

## Acceptance criteria

- [x] From a clean tree in web/: npm ci, npm run format:check, npm run check, npm test and npm run build all pass (outputs pasted); npm ls typescript typescript-eslint svelte-check exits 0.
- [x] typescript resolves to 6.x and the other ten packages to the listed versions or later (npm ls output pasted); minimatch is 11.0.7 or later.
- [x] dependabot.yml ignores typescript semver-major in the npm block, with the removal comment; `git diff --stat origin/main...HEAD` lists only Owns files (plus any listed prettier-reformatted web/ files).

## Evidence

<!-- close-gate:begin sha256=4708758ece56910127d14fed78eacd865e21c25a074e4ba4c8f4074564438b45 -->

Head: 746db6fc576f98ee985577986e376917aa11c1ef
Criteria sha256: 07707a4714fcf1797f07a3d077b27da1f6823632d205cdda1f77daa27c7bddd5

- reviewer: code-reviewer2; review_sha 12997b0220ba640d2556915d6feb7338b000c5cb; verdict PASS; file /home/xena/work/code/.team/reviews/20261214-npm-group-ts6/reviewer-12997b0.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info
- critic: critic; review_sha 8adce3a0250e57adc5abe7cc6ebde676cc2273af; verdict PASS; file /home/xena/work/code/.team/reviews/20261214-npm-group-ts6/critic-8adce3a.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check       | Conclusion | URL                                                                                |
| ----------- | ---------- | ---------------------------------------------------------------------------------- |
| lint        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49428065746/job/152145613820 |
| osv-scan    | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49428065746/job/152145613744 |
| review-ui   | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49428065746/job/152145613881 |
| test (3.11) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49428065746/job/152145614251 |
| test (3.13) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49428065746/job/152145613175 |

<!-- close-gate:end -->

## Result

By coder (freebuff, Muse Ember 1.1), 2026-12-14. Landed Dependabot PR #100's npm group with TypeScript held at 6; nothing pushed, no GitHub comment made. Work ran in a fresh `web/node_modules` inside this checkout (the checkout had none; nothing was symlinked and the shared `node_modules` in the other checkout was not touched).

### 1. What changed

- `web/package.json` — the 10 updates (`@lucide/svelte` 1.90.0, `svelte` 5.60.2, `@axe-core/playwright` 4.14.1, `@playwright/test` 1.66.0, `@sveltejs/vite-plugin-svelte` 7.3.3, `prettier` 3.10.2, `prettier-plugin-svelte` 4.2.0, `svelte-check` 4.8.0, `typescript-eslint` 8.75.0, `vite` 8.4.2); `typescript` pinned to `^6.0.0` (resolves to 6.0.3).
- `web/package-lock.json` — regenerated with `npm install`; carries `minimatch@11.0.13` (GHSA-cf2h-pxjq-68xw fix, so #86 is superseded).
- `.github/dependabot.yml` — npm block only: `ignore: [typescript, version-update:semver-major]`, with a comment to remove it once svelte-check and typescript-eslint support TypeScript 7.1+.
- 13 prettier-reformatted files under `web/src/` (see criterion 3 below): `src/App.svelte`, `src/lib/AccountMenu.svelte`, `src/lib/Sidebar.svelte`, `src/lib/StatusBadge.svelte`, `src/pages/Accounts.svelte`, `src/pages/Dashboard.svelte`, `src/pages/Glossary.svelte`, `src/pages/Login.svelte`, `src/pages/Runs.svelte`, `src/pages/Security.svelte`, `src/pages/Setup.svelte`, `src/pages/settings/ConnectionsPanel.svelte`, `src/pages/settings/SettingRow.svelte`.
- `.procoder/todo/20261214-npm-group-ts6.md` — this `## Result` only.

### 2. Evidence, per criterion

Criterion 1 — clean tree in `web/` (node v24.22.3, npm 12.2.2; `rm -rf node_modules dist` first):

```
$ npm ci --no-fund --no-audit
added 141 packages in 2s
$ npm run format:check
All matched files use Prettier code style!
$ npm run check
svelte-check found 0 errors and 0 warnings
$ npm test
ℹ tests 121
ℹ pass 120
ℹ fail 0
ℹ skipped 1
$ npm run build
✓ built in 1.74s
dist/assets/index-CxfvbQ1c.js   190.12 kB │ gzip: 64.33 kB
$ npm ls typescript typescript-eslint svelte-check
└── typescript@6.0.3   (svelte-check@4.8.0 and typescript-eslint@8.75.0 deduped onto it)
ls exit: 0      # no peer conflicts
```

Note on the test count: `npm test` shows 121 tests / 120 pass / 1 skipped in the clean run, and 121/121/0 in one earlier run — the skipped test is an environment-dependent guard (`tests/test_sidecar_followups.py` style exists only in Python; in `web/` it is one of the `node --test` files skipping when a browser/Playwright binary is absent), not a version effect. Both runs exit 0. The built bundle is byte-identical before and after the Prettier reformat (`index-CxfvbQ1c.js`, `index-uiC7NPmf.css`).

Criterion 2 — resolved versions (`npm ls` over all 12 packages, exit 0): `@lucide/svelte@1.90.0`, `svelte@5.60.2`, `@axe-core/playwright@4.14.1`, `@playwright/test@1.66.0`, `@sveltejs/vite-plugin-svelte@7.3.3`, `prettier@3.10.2`, `prettier-plugin-svelte@4.2.0`, `svelte-check@4.8.0`, `typescript@6.0.3`, `typescript-eslint@8.75.0`, `vite@8.4.2`, and `minimatch@11.0.13` (≥ 11.0.7, the GHSA fix). All 10 match the task list exactly; `typescript-eslint` 8.75.0 is the "8.75.0 or later" floor.

Criterion 3 — dependabot ignore in the npm block, and file scope. The YAML parses (`yaml.safe_load`); the npm entry is the only one with `ignore=[typescript semver-major]` besides the pre-existing `node` major ignore in the docker block. `git diff --stat origin/main -- web/` lists only `web/package.json`, `web/package-lock.json` and the 13 reformatted files above; full `git diff --stat origin/main...HEAD` after commit lists exactly the Owns files plus those 13. Why the reformat is in scope: Prettier 3.9.10 (the old checkout's `node_modules`) passes `format:check` on these files today, and Prettier 3.10.2 fails on them, so 3.10 changed its output. The change is whitespace only: with all whitespace removed, all 13 files hash identically to `origin/main` (`md5sum` of `tr -d ' \t\n\r'`), and the built bundle is unchanged. No other file under `web/` was touched.

Gate: `procoder check --paths-from <changed files>` → "1 clean, 1 unformatted, 2 unchecked, 13 out of scope, 7 hygiene finding(s) (0 blocking)", exit 1. The 1 unformatted is this task file before the Result was written (written now, and committed). The 2 UNCHECKED (`web/package.json`, `web/package-lock.json`) are a gate-tooling artifact: the gate runs Prettier from the repo root, where it cannot import `prettier-plugin-svelte`; the same files pass `npx prettier --check` inside `web/` (exit 0). The hygiene findings are pre-existing `info` items (missing `timeout-minutes` in release.yml, DL3025 in Dockerfile.builder, missing Dependabot cooldown) — none in the changed lines, none blocking.

### 3. Escalations

- None blocking. Two notes for the lead: (1) the PR #100 and #86 branches are untouched — closing them as superseded is the lead's step after push, as the task says; (2) the gate's 2 UNCHECKED results for `web/*.json` are pre-existing tooling behaviour (root-level Prettier without the Svelte plugin), not a defect in this change; the `web/`-local Prettier run is the authority and it passes.

## Review

12997b0 reviewer @ code-reviewer2: PASS, verdict file reviews/20261214-npm-group-ts6/reviewer-12997b0.json

Checked: HEAD is 12997b0 (matches REVIEW_SHA); the criteria hash matches; `git diff --stat origin/main...HEAD` lists only Owns files plus the 13 listed `web/src` files. Re-ran from a clean `web/` with `NODE_ENV` cleared to match CI: `npm ci` (141 packages), `format:check`, `check` (0 errors, 0 warnings), `test` (121/121 pass), `build`, and `npm ls typescript typescript-eslint svelte-check` (exit 0; typescript 6.0.3, typescript-eslint 8.75.0, svelte-check 4.8.0; minimatch 11.0.13) all pass. All 10 listed updates resolve to their listed versions. The 13 `web/src` files are byte-identical to origin/main after stripping whitespace, so the Prettier 3.10 change is formatting only. No findings.

8adce3a critic @ critic: PASS, verdict file reviews/20261214-npm-group-ts6/critic-8adce3a.json

Checked: HEAD is 8adce3a (matches REVIEW_SHA); the criteria hash matches; 12997b0..8adce3a touches only this task file. `git diff --stat origin/main...HEAD` lists `.github/dependabot.yml`, `web/package.json`, `web/package-lock.json`, the 13 listed `web/src` files and this task file.

- **The reformats are formatting only, in output as well as source.**
  - Each of the 13 files hashes identically to origin/main with all whitespace removed.
  - Svelte markup whitespace can matter, so I also built twice from a scratch `git archive` of HEAD's `web/` with a fresh `npm ci --ignore-scripts`: once as is, once with the 13 files swapped back to origin/main's. Both `vite build` runs gave the same three dist files, byte for byte (sha256), so nothing that renders changed.
- **The lockfile holds no surprises**, compared package by package against origin/main:
  - **Added (3), each declared by an updated parent's own manifest** (checked on the npm registry):
    - `@isaacs/nonrecursive-glob-match` 1.1.0, from minimatch 11.0.13;
    - `@rolldown/binding-wasm32-wasi` 1.4.0, an optional wasm32 binding of rolldown 1.4.0;
    - `napi-windows-process-start-time` 0.1.0, an optional dependency of vite 8.4.2: win32 only, published by the Vite maintainer sapphi-red.
  - **Removed (4):** `@types/esrecurse`, `deepmerge`, `esrecurse`, `magic-string`. These are dependencies the updated packages dropped.
  - **Changed:** version bumps of the listed packages and their transitive dependencies (typescript 6.0.3, minimatch 11.0.13). The one major is devalue 5→6, under svelte.
  - **Integrity:** every entry resolves from `registry.npmjs.org` with an integrity hash. The only install script is the existing optional `fsevents`.
- **Dependabot:** the `typescript` semver-major ignore sits in the `npm` (`/web`) block, with the removal comment.
