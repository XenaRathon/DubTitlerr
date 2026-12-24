# fix(publish): a killed export never leaves a plain .ass in the published tree

Status: open
Created: 2026-12-23
Type: code
Review: single
Route: none
Story: #242 (follow-up to #219)
Assigned: coder (code-coder)
Reason: found by homelab's critic; the public repo is now compressed, so every export extracts to the published path.
Owns: tools/export_subtitles.py, tests/, changelog.d/, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-exkill, branch `fix/export-partial-ass-on-kill`

## Description

Read `~/work/code/.team/roles/coder.md`, `AGENTS.md` and `/home/xena/.agents/skills/test-driven-development/SKILL.md`.

`tools/export_subtitles.py` (around line 429) extracts straight to the published `<episode>.ass` path when no legacy `.ass` exists there. A hard kill leaves a partial plain `.ass` that `sweep_stale_temp_files` does not remove and the publish script commits. Always extract to a private temp name the sweep recognises.

Test first: a failing test in its own commit (kill simulated mid-extraction), then the fix. Gate: module tests and callers', full suite once, `git diff --name-only origin/main | PATH=<venv>:$PATH procoder check --paths-from -` (venv /home/xena/work/code/DubTitlerr/.venv). No AI trailers, don't push. Then `touch /home/xena/work/code/.team/notes/export-temp.done`.

## Acceptance criteria

- [ ] An export killed mid-extraction leaves no published-looking .ass file.
- [ ] Any leftover temp file is removed by the next run's sweep and never committed by the publisher.
- [ ] Published output for successful exports is unchanged.

## Evidence

## Result
