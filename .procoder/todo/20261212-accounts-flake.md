# test(web): the accounts browser test no longer fails on an ambiguous Password label

Status: closed 2026-12-12
Created: 2026-12-12
Type: code
Assigned: coder@claude sonnet (code-coder2)
Reason: small test-only fix; code-coder2 is the free Claude coder.
Owns: web/tests/browser/accounts.spec.ts, web/tests/browser/ helpers it imports (the Password locator only), .procoder/todo/20261212-accounts-flake.md (Result only)
Checkout: /home/xena/work/code/DubTitlerr-flake, branch `fix/accounts-test-flake`, from origin/main 863a334

## Description

CI's `review-ui` job fails intermittently. It failed 2 times out of 4 runs on 2026-12-12, on PRs #69 and #70. Both failures were in `tests/browser/accounts.spec.ts:35` ("an admin sees Security and Accounts, adds a user, and that user sees neither"), with:

`locator.fill: Error: strict mode violation: getByLabel('Password') resolved to 6 elements` (desktop; 8 on mobile).

That is, a `getByLabel('Password')` without `exact` also matches "New password", "Current password" and similar fields when the page holding them is rendered. Find every ambiguous Password locator the test reaches, including any sign-in helper it imports. Scope each one to the field it means: `exact: true`, or a locator inside the sign-in form. Then work out why it passes on some runs, and say so in Result: timing, or which page is mounted when the locator runs.

Test-only. Don't change app code. If the app itself has two fields with the same accessible name on one screen, that's a real accessibility bug: escalate it, don't fix it.

### House rules

- **Checkout:** the git worktree named above, with `.venv` and `web/node_modules` linked. Commit only on that branch; never push, rebase or switch branches.
- **Commits:** Conventional Commits; no AI-attribution trailer (the procoder gate blocks it).
- **Task file:** write only under `## Result`.
- **Gate before Result:** in `web/`, run `npx prettier --check <changed files> && npm run check && npm test`, then `npx playwright test tests/browser/accounts.spec.ts --repeat-each=10`, which must pass all runs on both projects. Paste the outcomes. Show the strict-mode failure on the unfixed code if you can reproduce it.
- **Public repo:** write nothing private here.

## Acceptance criteria

- [x] No ambiguous Password locator remains in the accounts test or the helpers it uses (show the grep).
- [x] `--repeat-each=10` on accounts.spec.ts passes on desktop and mobile (paste it); the web gate passes.
- [x] Result explains why the test passed on some runs; `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

<!-- close-gate:begin sha256=37f3d826be0a4951a678788bd3c49de4b0a370ee999076394c7bb6769c079fb5 -->

Head: aaa24aefed09412980227a14d7f3a71149254b5e
Criteria sha256: a7033d88749b85664e56eaf3bbba77d4850006ab1594842c40b8d1ece7db5ca3

- reviewer: code-reviewer2; review_sha 1b4e5db047141ef3e83d38fd8fc09ffa02995176; verdict PASS; file /home/xena/work/code/.team/reviews/20261212-accounts-flake/reviewer-1b4e5db.json; findings: 0 blocker, 0 should-fix, 1 nit, 0 info
- critic: code-critic; review_sha 4409ab2458e44b4d14791581c9879181d598b055; verdict PASS; file /home/xena/work/code/.team/reviews/20261212-accounts-flake/critic-4409ab2.json; findings: 0 blocker, 0 should-fix, 0 nit, 2 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check       | Conclusion | URL                                                                                |
| ----------- | ---------- | ---------------------------------------------------------------------------------- |
| lint        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49026298929/job/150799493961 |
| osv-scan    | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49026298929/job/150799493918 |
| review-ui   | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49026298929/job/150799493905 |
| test (3.11) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49026298929/job/150799493857 |
| test (3.13) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49026298929/job/150799493681 |

<!-- close-gate:end -->

## Result

**Done at `2ceb037`: test-only fix. `accounts.spec.ts` passes 140 of 140 under `--repeat-each=10` on desktop and mobile (it failed 19 of 20 before). The web gate passes.**

### What was wrong and why it sometimes passed (verified)

**The cause:** at `accounts.spec.ts:48` the test called `signIn` straight after `signOut`, and `signOut` only clicks "Sign out". The app keeps the workspace mounted until `POST /api/logout` answers (`App.svelte:590-610`: `await endSession()`, then `authenticated = false`). Until then the settings page is still on screen, with the account menu open because `signOut` opened it.

**Two locators in `signIn` ran against that page** (`helpers.ts:16-17`):

- `getByLabel('Username')` is a substring match, so it found one element, the Accounts "New username" field, and filled the new user's name into the admin page.
- `getByLabel('Password')` matched every password field.

**Proof from the unfixed run:** the strict-mode error lists 8 elements:

- the account menu's Current, New and Confirm new password fields;
- the Accounts "New password" field;
- the "New password for <user>" fields, one per account.

The sign-in form's own `#password` is not among them, so the sign-in form wasn't mounted yet. The count grows with each repeat (8 up to 17 in my run) because every repeat adds a user row. That explains CI's 6 on desktop and 8 on mobile.

**Why it passed on some runs:** timing, nothing else. It passes when the logout round trip and the re-render finish before Playwright resolves the locator in `helpers.ts:17`. On CI that was roughly half the runs, 2 failures in 4. On this host it was 1 run in 20, because Playwright resolves locators faster here than the logout completes. I didn't measure the logout latency itself: my direct `POST /api/logout` probe got a 403, presumably the origin check, and I didn't chase it. So "the round trip loses the race" is inferred from the element list, not timed.

**Why `exact: true` alone wasn't enough (verified):** with only the helper's Password locator fixed, all 10 runs (5 repeats on each project) failed at the next step with "wrong username or password". The exact locator waited for the sign-in form, but by then the name had gone into the admin's "New username" field, so the sign-in form's username was empty.

**A related gap:** I added a check that the new user is really signed in. Without it, a failed sign-in still passes the two `toHaveCount(0)` checks, because the sign-in page has neither heading.

### Change (`git diff --stat origin/main...HEAD`)

```
 web/tests/browser/accounts.spec.ts | 8 ++++++++
 web/tests/browser/helpers.ts       | 2 +-
```

The task file changes too, in this section only. Both code files are in Owns, and the `helpers.ts` change is the Password locator only.

- `helpers.ts:17`: `getByLabel('Password', { exact: true })`.
- `accounts.spec.ts`, after `signOut`: wait for the "Open your review workspace" heading. That's the same wait that `accounts.spec.ts:32`, `login.spec.ts:63` and `review.spec.ts:147` already make after `signOut`.
- `accounts.spec.ts`, after `signIn`: open the account menu and expect it to name the new user. After `goto`, wait for the account menu before the two `toHaveCount(0)` checks.

### Ambiguous Password locators: grep after the fix

```
$ grep -rn "getByLabel('Password'" web/tests/browser/accounts.spec.ts web/tests/browser/helpers.ts
web/tests/browser/helpers.ts:17:  await page.getByLabel('Password', { exact: true }).fill(password);
```

`accounts.spec.ts` itself has no Password-label locator. Its "New password" locators already use `exact: true` (lines 22, 27, 45), and its "Current password" and "Confirm new password" labels are unique.

### Gate (in `web/`, at `2ceb037`)

- `npx prettier --check tests/browser/accounts.spec.ts tests/browser/helpers.ts` → "All matched files use Prettier code style!", rc 0.
- `npm run check` → `svelte-check … 0 ERRORS 0 WARNINGS`, rc 0.
- `npm test` → tests 110, pass 110, fail 0.
- `npx playwright test tests/browser/accounts.spec.ts --repeat-each=10`, all 7 tests on both projects → **`140 passed (1.3m)`**, rc 0.
- `procoder check web/tests/browser/accounts.spec.ts web/tests/browser/helpers.ts` → 0 blocking. Both files are UNCHECKED, the same prettier-plugin noise as on other web files.

**Unfixed code, `-g "an admin sees Security" --repeat-each=10`** → `19 failed, 1 passed`, every failure being `locator.fill: Error: strict mode violation: getByLabel('Password') resolved to N elements` at `helpers.ts:17`, called from `accounts.spec.ts:49`.

**Local setup, not committed:**

- I built `web/dist`, which is git-ignored. Without it the fixture server answers 503 and Playwright's `webServer` times out.
- I put `../.venv/bin` on PATH.
- I set `PLAYWRIGHT_CHROMIUM_EXECUTABLE` to the installed headless shell 1252, because this host lacks `chromium_headless_shell-1248`. The config already honours that variable.

### Escalations

1. **Possible accessibility bug, app code, not fixed.** With the account menu open on `#/settings/general`, two fields share the accessible name "New password": the account menu's `#pw-new` (`AccountMenu.svelte:66`) and the Accounts form's `#new-password` (`Accounts.svelte:94`). They're in different named regions ("Account" and "Accounts"), so this may be acceptable, but it's the case the task asks me to escalate. One option is "New account's password" on the Accounts form.
2. **Outside Owns: `helpers.ts:16` `getByLabel('Username')` isn't exact.** It's harmless once callers wait for the sign-in form, as all of them now do, but it would mis-fill again if a caller didn't. Making it `{ exact: true }` is a one-word follow-up.
3. **Outside Owns:** `nav.spec.ts:7`, `review.spec.ts:24-33,150-155` and `login.spec.ts:12` use a non-exact `getByLabel('Password')`, but only on a page that shows just the sign-in form, so they're not ambiguous today.
4. **Local environment:** this host's Playwright cache lacks the browsers that `@playwright/test` 1.64 expects (headless shell 1248; 1252 is installed). `npx playwright install chromium` would fix it. Not done, since it's outside the worktree.

## Review

1b4e5db reviewer @ critic (Claude Opus, standing in for code-reviewer2): PASS, verdict file reviews/20261212-accounts-flake/reviewer-1b4e5db.json

HEAD = REVIEW_SHA (`git-ro rev-parse HEAD` → 1b4e5db0…), and the criteria hash matches. Every criterion and every changed hunk was checked.

- **Criteria:**
  1. **Met.** The grep finds only `helpers.ts:17`, which is exact. The New/Current/Confirm password locators in the spec are already exact or unique.
  2. **Met.**
     - Re-run in `web/`: `npx playwright test tests/browser/accounts.spec.ts --repeat-each=5` → **70 passed** (7 tests × 5 repeats × desktop and mobile).
     - The other `signIn` users pass with the stricter helper: login, roles and glossary specs → 60 passed.
     - Prettier is clean.
     - `npm run check`, `npm test`, the ×10 run (140 passed) and the unfixed 19/20 failures are taken from Result.
  3. **Met.**
     - The race explanation holds: `signOut` only clicks, the workspace stays mounted until the logout answers, and the 8-element list has no sign-in `#password`.
     - The diff stat lists only the two Owns files plus the task file.
- **Findings (none blocking):**
  - info: the heading wait after `signOut` matches the existing pattern (`accounts.spec.ts:32`). The new "signed in as the new user" check closes a real false pass, where both `toHaveCount(0)` checks also passed on the sign-in page.
  - info: the coder's escalation 2 is confirmed. `getByLabel('Username')` (`helpers.ts:16`) is still non-exact, but every current caller signs in on a sign-in-only page, so it is harmless today. Outside Owns.
- **Run setup:** headless shell 1252 through `PLAYWRIGHT_CHROMIUM_EXECUTABLE`, `.venv/bin` on PATH, and the coder's git-ignored `web/dist`. Nothing in the worktree changed.

1b4e5db reviewer @ code-reviewer2: PASS, verdict file reviews/20261212-accounts-flake/reviewer-1b4e5db.json

HEAD is REVIEW_SHA (`git rev-parse HEAD` -> 1b4e5db047141ef3e83d38fd8fc09ffa02995176); the criteria hash recomputes to a7033d88749b85664e56eaf3bbba77d4850006ab1594842c40b8d1ece7db5ca3. Both match the brief. This is the reviewer seat's own pass and it confirms the stand-in's PASS above. Every criterion and every changed hunk was checked.

- Criterion 1: met. `grep -rn "getByLabel('Password'" web/tests/browser/accounts.spec.ts web/tests/browser/helpers.ts` returns only `helpers.ts:17`, with `{ exact: true }`. The spec's New password locators are already exact, and Current password / Confirm new password are unique, so the login page's one exact Password label is the only match.
- Criterion 2: met. Re-run in `web/` at HEAD: `npx playwright test tests/browser/accounts.spec.ts --repeat-each=5` -> 70 passed (7 tests x 5 repeats x desktop and mobile), 41.9 s, rc 0. `npm test` -> 110 passed, 0 failed; `npm run check` -> 0 errors, 0 warnings; `npx prettier --check` on both changed files clean. The seat's shell rules deny env prefixes, so the run used an out-of-repo scratch config mirroring `playwright.config.ts` (repo `.venv/bin/python3` for the fixture server, headless shell 1252); the suite and projects are unchanged.
- Criterion 3: met. The race explanation holds: `logout()` awaits `endSession()` before `authenticated = false` (`App.svelte:598,609`), so the workspace and its New password fields stay mounted; the non-exact Username filled the Accounts New username field, and Password matched every password field until the sign-in form replaced the workspace. Pass versus fail is the logout round trip winning or losing that race. The actual `git diff --stat origin/main...HEAD` lists only `accounts.spec.ts`, `helpers.ts` and the task file, all in Owns.
- Findings, most severe first:
  - nit: `.procoder/todo/20261212-accounts-flake.md:65` quotes `git diff --stat origin/main...HEAD` as two lines, but that is the 2ceb037 fix-commit stat; the same command at HEAD 1b4e5db also lists the task file (104 lines). Running the quoted command does not reproduce the quoted output. No code consequence, since both are in Owns.
