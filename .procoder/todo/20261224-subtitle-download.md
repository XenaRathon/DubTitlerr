# feat(subtitles): download ready-made subtitles for an exact match

Status: open
Created: 2026-12-24
Type: code
Review: full
Route: none
Story: #221 (epic #218, sprint 017)
Assigned: coder (code-coder)
Reason: saves users a whole transcription; writes files beside their media from a public repo.
Owns: a new module for subtitle download, review_server.py, review_auth.py, web/, tests/, docs/wiki (one section), changelog.d/, Dockerfiles only if the new module needs a COPY line, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-subdl, branch `feat/subtitle-download`
User decision (2026-12-23): fix rounds after rejections are pre-approved.

## Description

Read `~/work/code/.team/roles/coder.md`, `AGENTS.md`, `/home/xena/.agents/skills/test-driven-development/SKILL.md` and `/home/xena/work/code/.team/research/community-sharing-design.md` (with its lead corrections). Source: the public repo XenaRathon/DubTitlerr-subtitles (branch master; `.ass.xz` and `.srt` plus per-show manifests; read the real layout first).

User decision: a match is trusted on show, episode, release name and running time. **Exact matches only** in this story; near matches wait for retiming (#222). From the review page a user checks an episode for a ready-made subtitle, sees what was found, and downloads it beside the video. Never overwrite an existing subtitle or anything a human reviewed. Fixed host; reject path dot segments, encoded or not, and redirects off the host; size and time limits (including decompressed size); verify what the manifest lets you verify, and say in Result what it does not let you verify. A downloaded subtitle must never be republished as this install's own work. A failed download leaves files untouched. Decide how the pipeline treats an episode that now has a downloaded subtitle (it must not re-transcribe over it) and say so in Result.

#81 is in flight on another branch and changes `community_glossary.py`, `review_server.py`, `review_auth.py`, `repair.py` and the Glossary page: keep your edits to shared files small and put your logic in your own module. You will rebase once #81 merges.

Test first with a fake server; no real network in tests. Gate: module and web tests, Playwright for the page, full suite once, `git diff --name-only origin/main | PATH=<venv>:$PATH procoder check --paths-from -` (venv /home/xena/work/code/DubTitlerr/.venv). Screenshots at 390 and 1440 with sample data into /home/xena/work/code/.team/review/subtitle-download/. One `## Result` heading, leave the evidence section empty, Conventional Commits, no AI trailers, don't push. Then `touch /home/xena/work/code/.team/notes/subtitle-download.done`.

## Acceptance criteria

- [ ] Only an exact match (show, episode, release, running time) is offered.
- [ ] A download never overwrites an existing or reviewed subtitle, and a failed one leaves files untouched.
- [ ] A downloaded subtitle is not re-transcribed over and not republished as the user's own.

## Evidence

## Result
