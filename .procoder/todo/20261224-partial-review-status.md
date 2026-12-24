# fix(export): review status is "partially reviewed", never complete yet

Status: open
Created: 2026-12-24
Type: code
Review: full
Route: none
Story: follow-up to #258 (sprint 017)
Assigned: coder4 (code-coder4)
Reason: user decision 2026-12-24.
Owns: tools/export_subtitles.py, tools/render_readme_table.py, subtitle_download.py if present, tests/, docs/wiki (one line), changelog.d/, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-partial, branch `fix/partial-review-status`
User decision (2026-12-23): fix rounds after rejections are pre-approved.

## Description

Read `~/work/code/.team/roles/coder.md`, `AGENTS.md`. User: episodes must NOT be marked complete, because unflagged lines may still need fixes; an episode with her review verdicts is "partially reviewed". Full "reviewed" criteria come later, once lines can be manually marked as needing a repair verdict. So: the manifest status the publisher writes is "partially_reviewed" when the episode has at least one human verdict applying to it, else "unreviewed"; nothing writes "reviewed" now (an existing "reviewed" value is downgraded on recompute, and verdict counting is per episode, not only all-lines-done). The README table and any consumer of the status (subtitle download's accepted statuses, if on this base: branch feat/subtitle-download adds STATUSES) must accept and display it; note in Result anything that lands on another branch.

Test first. Gate: module tests, full suite once, `git diff --name-only origin/main | PATH=<venv>:$PATH procoder check --paths-from -` (venv /home/xena/work/code/DubTitlerr/.venv). One `## Result` heading, leave the evidence section empty, Conventional Commits, no AI trailers, don't push. Then `echo done > /home/xena/work/code/.team/notes/partial-status.done`.

## Acceptance criteria

- [ ] An episode with any human verdict publishes as partially reviewed; none publishes as reviewed.
- [ ] The README table and download list show and accept the new status.

## Evidence

## Result
