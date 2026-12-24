# publisher: publish corrected older episodes, backfill missing ones (list first), #276

Status: open
Created: 2026-12-24
Type: code
Review: full
Route: none
Assigned: coder4 (code-coder4)
Reason: wrote the partial-status change this builds on.
Owns: tools/export_subtitles.py, tools/publish_subtitles.sh, their tests, publishing docs, changelog fragment, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-backfill, branch `feat/publish-backfill`

## Description

Read `/home/xena/work/code/.team/roles/coder.md` and the repo AGENTS.md. Read issue #276's intent here; test first (failing tests in their own commit).
User decision 2026-12-24: (1) an episode made with an older text version is published when a human review changed its text. (2) A one-time backfill of episodes with no .dubtitles.done record that carry a DubTitlerr subtitle track or sidecar. The backfill is opt-in, and its dry run writes a list (show, episode, why, status it would get) without writing or pushing anything; the user reads that list before any real run. Everything published this way is marked partially_reviewed or unreviewed, never reviewed. Subtitles downloaded from elsewhere stay skipped, and a track that cannot be shown to be DubTitlerr's own is skipped and listed. The normal scheduled publish behaves as before apart from (1).

## Acceptance criteria

- [ ] An older-version episode is published only when a human review changed its text.
- [ ] The backfill dry run lists every candidate with its reason and changes nothing on disk or in git.
- [ ] A real backfill publishes only DubTitlerr's own subtitles, never as reviewed.
- [ ] The scheduled publisher does not run the backfill.

## Evidence

## Result
