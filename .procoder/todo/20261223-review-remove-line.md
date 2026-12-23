# fix(review): remove a subtitle line, and show why a save was refused

Status: open
Created: 2026-12-23
Type: code
Review: full
Route: none
Story: #234 (bug; the user chose to fix it now, 2026-12-23)
Assigned: coder (code-coder)
Reason: she is working her repair backlog and a refused save silently holds back every choice in the batch.
Owns: web/, review_server.py, review_apply.py, decisions.py and their tests, changelog.d/, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-remline, branch `fix/review-remove-line`

## Description

Read `~/work/code/.team/roles/coder.md`, `AGENTS.md`, `/home/xena/.agents/skills/test-driven-development/SKILL.md` and `gh`-free: the issue text is in /home/xena/work/.team/handoffs/homelab-to-code-2026-12-23-issue-review-remove-line.md.

Today a correction with empty text is refused (`blank()` in web/src/review.ts, `save()` in web/src/App.svelte, review_server.py around lines 700 and 775), no verdict means "remove this line", and the error is not visible from the Save button.

1. A **Remove line** verdict with an optional reason (lyrics, unintelligible, not speech, free note), kept in the audit trail, reversible like other verdicts. It removes that line **in that episode only**: it is never applied show-wide or to the same text elsewhere. Applying rebuilds the episode's subtitles without the line; no other card changes its text or timing. Older stores and verdicts keep working.
2. A refused save says why next to the Save button and takes the user to the blocking line, on phone and desktop. Staged choices are not lost.
Saving the valid part of a batch is out of scope.

Test first: commit failing tests alone, record the failing run, then implement. Gate: web unit, bundle and Playwright tests, the Python review and apply tests, the full suite once, `git diff --name-only origin/main | PATH=<venv>:$PATH procoder check --paths-from -` (venv /home/xena/work/code/DubTitlerr/.venv). Screenshots of both new states at 390 and 1440 (sample data only) into /home/xena/work/code/.team/review/review-remove-line/. No AI trailers, don't push. Then `touch /home/xena/work/code/.team/notes/review-remove-line.done`.

## Acceptance criteria

- [ ] A line marked Remove is absent from the rebuilt subtitles, every other card is unchanged, and undoing it restores the line.
- [ ] Removal never affects the same text in another line or episode.
- [ ] A refused save shows its reason at the Save button and leads to the blocking line, with staged choices kept, covered by a browser test.

## Evidence

## Result
