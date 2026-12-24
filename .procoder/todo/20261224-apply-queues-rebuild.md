# fix(review): Apply queues the rebuild

Status: open
Created: 2026-12-24
Type: code
Review: full
Route: none
Issue: https://github.com/XenaRathon/DubTitlerr/issues/261
Assigned: coder (Freebuff, coders busy)
Reason: the user's review fixes silently never reach the video; rewrites media files.
Owns: review_server.py, review_apply.py, review_requests.py, merge_pass.sh, web/ (message only), tests/, docs/wiki (one line), changelog.d/, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-applyq, branch `fix/apply-queues-rebuild`
User decision (2026-12-23): fix rounds after rejections are pre-approved.

## Description

Read `~/work/code/.team/roles/coder.md`, `AGENTS.md`, `/home/xena/.agents/skills/test-driven-development/SKILL.md`, the issue above. Use the existing run-request queue (review_requests.py) rather than a new mechanism; check what a request of this kind does with LIBRARY_SWEEP=false, MERGE_WINDOW and MERGE_ROOTS. Both the new page and the old review page use handle_apply. Already-applied waiting episodes (loose dubtitle .srt, no stamp, no .ass) need a safe way to be picked up: propose it and implement only if it cannot touch anything else.

Test first. Gate: module and web tests, full suite once, `git diff --name-only origin/main | PATH=<venv>:$PATH procoder check --paths-from -` (venv /home/xena/work/code/DubTitlerr/.venv). One `## Result` heading, leave the evidence section empty, Conventional Commits, no AI trailers, don't push. Then `touch /home/xena/work/code/.team/notes/apply-queue.done`.

Added 2026-12-24 (from a check of the real library): the pick-up of already-applied waiting episodes must SKIP a loose dubtitle .srt that does not belong to the current video (its video is gone or was replaced by another release): never apply an old subtitle to a new release; test that case. A waiting episode whose text happens to match the video already may be rebuilt again (she pressed Apply); say in Result that it is.

## Acceptance criteria

- [ ] Applying an episode queues its rebuild with LIBRARY_SWEEP=false, and the merge pass processes it.
- [ ] The page reports a queued rebuild only when one was queued.
- [ ] Already-applied waiting episodes can be picked up, and a leftover .srt that does not belong to the current video is skipped.

## Evidence

## Result
