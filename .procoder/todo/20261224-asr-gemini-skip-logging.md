# fix(asr): log what Gemini's word check ignores, and token counts

Status: open
Created: 2026-12-24
Type: code
Review: single
Route: none
Story: #250 (part: logging and the angle-bracket test, before the live run)
Assigned: coder (code-coder)
Reason: a supervised live run must show what was skipped and how tokens are counted.
Owns: asr_gemini.py, tests/, changelog.d/, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-gemlog, branch `fix/gemini-skip-logging`

## Description

Read `~/work/code/.team/roles/coder.md`, `AGENTS.md`, `/home/xena/.agents/skills/test-driven-development/SKILL.md`. Log each ignored bracketed tag (the tag text, truncated, never the key) and, per chunk, the usage counts (candidatesTokenCount and the other usageMetadata numbers) next to the number of timed words. Test the angle-bracket alternative (or remove it). Test first, gate as usual (venv /home/xena/work/code/DubTitlerr/.venv), one `## Result` heading, Conventional Commits, don't push, then `touch /home/xena/work/code/.team/notes/gemini-skip-log.done`.

## Acceptance criteria

- [ ] A run logs every ignored tag and each chunk's token counts with its timed word count.
- [ ] The angle-bracket alternative has a test or is removed.

## Evidence

## Result
