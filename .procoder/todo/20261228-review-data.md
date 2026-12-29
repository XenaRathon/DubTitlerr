# fix(review): never lose saved review work (#354 #355 #356)

Status: open
Created: 2026-12-28
Type: code
Review: full
Route: none
Assigned: coder (dubtitlerr-coder), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Reason: the two critical audit items about losing review work, wanted before 0.6.0.
Owns: decisions.py, unresolved.py, review_server.py, review_apply.py, review_auth.py, review_record.py, common.py, tests/, changelog.d/, docs/wiki/, this file (Result only)
Checkout: /home/xena/work/dubtitlerr/DubTitlerr-reviewdata (worktree, from origin/main, which includes #270)

## Description

Read the repo AGENTS.md first. Fix GitHub issues #354, #355 and #356 on XenaRathon/DubTitlerr. The details are the matching rows of `/home/xena/work/dubtitlerr/.team/notes/audit-20261228.md` and the two checks beside it (`audit-verify-reviewer.md`, `audit-verify-critic.md`), which correct some rows. #270 just added card rulings, card removals and Apply records to the decision store: the same protection must cover them. Invariants: a store or queue that cannot be read is never treated as empty or overwritten (keep the damaged file and say so to the reviewer); no row appended by the pipeline is lost when the page saves. Fix at the shared read/write helpers, not per caller. Tests first, with invented names and lines. Commit messages may say "Fixes #N". Before finishing, run `procoder format` on this task file via a temp file, confirm `procoder check` shows 0 unformatted, and commit (leave staged if the hook times out).

## Acceptance criteria

- [ ] Each listed issue is fixed with a test that failed before.
- [ ] Result says for each what changed and whether existing stores or queues are affected; no version is bumped.
- [ ] `procoder check` and the Python suite pass.

## Evidence
