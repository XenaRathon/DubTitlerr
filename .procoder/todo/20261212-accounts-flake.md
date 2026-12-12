# test(web): the accounts browser test no longer fails on an ambiguous Password label

Status: open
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

- [ ] No ambiguous Password locator remains in the accounts test or the helpers it uses (show the grep).
- [ ] `--repeat-each=10` on accounts.spec.ts passes on desktop and mobile (paste it); the web gate passes.
- [ ] Result explains why the test passed on some runs; `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

## Result
