# fix(review): show why a save was refused and lead to the blocking line

Status: open
Created: 2026-12-23
Type: code
Review: single
Route: none
Story: #234 (split: the visible-error half ships first; the Remove line button follows separately)
Assigned: coder2 (code-coder2)
Reason: user is reviewing now; a refused save silently holds back the whole batch (user 2026-12-23: ship this half first).
Owns: web/, review_server.py (only if the refusal reason is not already returned), tests/, changelog.d/, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-saveerr, branch `fix/review-visible-save-error`
User decision (2026-12-23): fix rounds after rejections are pre-approved.

## Description

Read `~/work/code/.team/roles/coder.md`, `AGENTS.md` and `/home/xena/.agents/skills/test-driven-development/SKILL.md`.

When Save is refused (for example a corrected line cleared to empty), the review page must show why next to Save and point to the blocking line, and keep every staged choice. Both client-side and server-side refusals. The branch `feat/review-remove-line` (worktree /home/xena/work/code/DubTitlerr-remline) already contains work for this, mixed with the Remove line feature: take only the save-error part (copy or cherry-pick the relevant hunks, not the removal code), and check what its reviews said about it.

Test first: failing tests in their own commit, then the fix. Gate: web unit and browser tests touched, relevant Python tests, full suite once, `git diff --name-only origin/main | PATH=<venv>:$PATH procoder check --paths-from -` (venv /home/xena/work/code/DubTitlerr/.venv). Screenshot at phone width of the error state, sample data only, in /home/xena/work/code/.team/review/save-error/. No AI trailers, don't push. Then `touch /home/xena/work/code/.team/notes/save-error.done`.

## Acceptance criteria

- [ ] A refused save shows the reason next to Save and leads to the blocking line, on phone width too.
- [ ] Both client-side and server-side refusals are shown.
- [ ] No staged choice is lost by a refused save.
- [ ] No Remove line behaviour is included.

## Evidence

## Result
