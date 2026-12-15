# chore(web): land Dependabot's npm group (#100) with TypeScript held at 6; supersedes #86

Status: open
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

- [ ] From a clean tree in web/: npm ci, npm run format:check, npm run check, npm test and npm run build all pass (outputs pasted); npm ls typescript typescript-eslint svelte-check exits 0.
- [ ] typescript resolves to 6.x and the other ten packages to the listed versions or later (npm ls output pasted); minimatch is 11.0.7 or later.
- [ ] dependabot.yml ignores typescript semver-major in the npm block, with the removal comment; `git diff --stat origin/main...HEAD` lists only Owns files (plus any listed prettier-reformatted web/ files).

## Evidence

## Result
