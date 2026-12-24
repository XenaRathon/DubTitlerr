# fix(export): never commit a temp file from a killed export

Status: open
Created: 2026-12-24
Type: code
Review: full
Route: none
Issue: #242 (reopened)
Assigned: coder (code-coder)
Reason: unattended publishing script writing to a public repo.
Owns: tools/publish_subtitles.sh, tools/export_subtitles.py, tests/, changelog.d/, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-exkill2, branch `fix/publish-temp-files`

## Description

Read `~/work/code/.team/roles/coder.md`, `AGENTS.md`, and the rejection `/home/xena/work/code/.team/reviews/20261223-export-temp-ass/critic-retro.json` (both cases, reproduced there). The publish step must not commit any temp file: guard right before `git add`, whatever failed earlier, including the README's atomic-write temp name. Do not delete anything that is not one of our temp files. Test first with scratch git repos. Full gate (venv /home/xena/work/code/DubTitlerr/.venv), one `## Result` heading, leave `## Evidence` empty, Conventional Commits, don't push, then `touch /home/xena/work/code/.team/notes/publish-temp.done`.

## Acceptance criteria

- [ ] A temp file left by a killed export is never committed by the publish script.
- [ ] Real published files and unrelated files are untouched.

## Evidence

## Result
