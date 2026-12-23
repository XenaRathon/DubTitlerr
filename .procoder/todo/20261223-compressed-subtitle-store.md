# feat(publish): store shared subtitles compressed

Status: open
Created: 2026-12-23
Type: code
Review: full
Route: none
Story: #219 (epic #218, sprint 016)
Assigned: coder2 (code-coder2)
Reason: the public subtitles repo is near GitHub's size limits; the user chose compressed .ass in the same repo (2026-12-23).
Owns: tools/export_subtitles.py, tools/export_reviewed.py (only if it shares the layout), a new conversion script under tools/, tests/, changelog.d/, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-xz, branch `feat/compressed-subtitle-store`

## Description

Read `~/work/code/.team/roles/coder.md`, `AGENTS.md` and `/home/xena/.agents/skills/test-driven-development/SKILL.md`.

The publishing tool writes `.ass` as `.ass.xz` (stdlib lzma, deterministic so republishing an unchanged episode changes nothing), keeps `.srt` readable, and the manifest records both (with a hash of the uncompressed .ass). A one-off conversion script converts an existing checkout of XenaRathon/DubTitlerr-subtitles: verifies every file decompresses to the original bytes before removing the original, updates manifests and the README (how to get a readable file). It only works on the directory it is given; do NOT run it on, push to or clone-and-commit the public repo (trying it on a copy in /tmp is fine and expected). Anything in the app or other tools that reads the old layout must keep working: search and say what reads it.

Test first: failing tests in their own commit, record the failing run, then implement. Gate: module tests and callers', full suite once, `git diff --name-only origin/main | PATH=<venv>:$PATH procoder check --paths-from -` (venv /home/xena/work/code/DubTitlerr/.venv). No AI trailers, don't push. Then `touch /home/xena/work/code/.team/notes/compressed-store.done`.

## Acceptance criteria

- [ ] The publishing tool writes compressed .ass, readable .srt and a manifest recording both, and republishing an unchanged episode changes nothing.
- [ ] The conversion script verifies every file round-trips to the original bytes before removing it, and is safe to run twice.
- [ ] No output file exceeds GitHub's 100 MB limit, checked and reported.
- [ ] The README written by the tool says how to get a readable file.

## Evidence

## Result
