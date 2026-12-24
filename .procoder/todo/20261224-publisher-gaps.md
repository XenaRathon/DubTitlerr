# fix(export): episodes and reviews that never reach the public repo

Status: open
Created: 2026-12-24
Type: code
Review: full
Route: none
Issue: #258
Assigned: coder3 (code-coder3)
Reason: unattended script writing to a public repo.
Owns: tools/export_subtitles.py, tools/publish_subtitles.sh, tests/, docs/wiki (one section), changelog.d/, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-pub, branch `fix/publisher-gaps`
User decision (2026-12-23): fix rounds after rejections are pre-approved.

## Description

Read `~/work/code/.team/roles/coder.md`, `AGENTS.md`, `/home/xena/.agents/skills/test-driven-development/SKILL.md` and issue #258 (text and comments).

Measured on the user's library (muxed mode, 2026-12-24): 575 stamped episodes, only 8 current (all 8 are in the public repo). 306 are muxed but stamped with text_version 11 (current 12) and 261 have a video changed since the stamp; all 567 are already in the repo from earlier exports and the exporter now skips them. 840 episodes have no stamp (stamps were reset 2026-10-16, so unstamped does not mean never muxed): 648 are in the repo, 192 are not.

Work out from the code which of these should publish, and why the rest are skipped. Safety comes first: never publish a track that is not ours or is older than what was last delivered. Where publishing an episode class would be a judgement call, do not implement it; describe it and the options in Result. Fix at least: sidecar episodes publish from their delivered sidecar; review status is recomputed even when the subtitle is unchanged; a stale embedded track is never published over a newer sidecar.

Test first. Gate: module tests, full suite once, `git diff --name-only origin/main | PATH=<venv>:$PATH procoder check --paths-from -` (venv /home/xena/work/code/DubTitlerr/.venv). One `## Result` heading, leave the evidence section empty, Conventional Commits, no AI trailers, don't push. Then `touch /home/xena/work/code/.team/notes/publisher-gaps.done`.

## Acceptance criteria

- [ ] Sidecar episodes publish from their delivered sidecar, and corrections republish.
- [ ] Review status is recomputed even when the subtitle is unchanged.
- [ ] A stale embedded track is never published over a newer sidecar.

## Evidence

## Result
