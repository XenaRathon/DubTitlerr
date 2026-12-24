# fix(asr): a short empty Gemini tail must not fail the episode

Status: open
Created: 2026-12-24
Type: code
Review: full
Route: none
Issue: https://github.com/XenaRathon/DubTitlerr/issues/263
Assigned: coder4 (code-coder4)
Reason: the new hosted provider loses whole, already billed episodes.
Owns: asr_gemini.py, tests/, changelog.d/, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-tail2, branch `fix/gemini-empty-tail`
User decision (2026-12-23): fix rounds after rejections are pre-approved.

## Description

Read `~/work/code/.team/roles/coder.md`, `AGENTS.md`, `/home/xena/.agents/skills/test-driven-development/SKILL.md`, the issue above. Read how asr_gemini.py cuts chunks and decides an empty transcript is wrong. Prefer not producing a tiny tail at all (fold it into the previous chunk if within the model's limits); otherwise accept an empty reply only for a short trailing piece, log it, and keep the billed cost recorded. Another branch is changing the word check in the same file: keep your change small and local.

Test first. Gate: module tests, full suite once, `git diff --name-only origin/main | PATH=<venv>:$PATH procoder check --paths-from -` (venv /home/xena/work/code/DubTitlerr/.venv). One `## Result` heading, leave the evidence section empty, Conventional Commits, no AI trailers, don't push. Then `touch /home/xena/work/code/.team/notes/gemini-tail.done`.

## Acceptance criteria

- [ ] An episode with a short trailing piece that returns nothing still completes, and the gap is logged.
- [ ] An empty reply for a normal chunk with speech is still refused.

## Evidence

## Result
