# feat(asr): choose what happens when a hosted service fails mid-run

Status: open
Created: 2026-12-23
Type: code
Review: full
Route: none
Story: #206 (epic #202, sprint 016)
Assigned: coder2 (code-coder2)
Reason: user decision: a setting; by default leave the episode and retry later, optional local turbo fallback.
Owns: generate.py, asr_provider.py, asr_spend.py, settings_registry.py, web/ and review_server.py (only to show the reason), tests/, changelog.d/, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-fail, branch `feat/asr-failure-setting`, stacked on `feat/asr-spending-limit` (#205, reviewed, merges first)
User decision (2026-12-23): fix rounds after rejections are pre-approved.

## Description

Read `~/work/code/.team/roles/coder.md`, `AGENTS.md`, `/home/xena/.agents/skills/test-driven-development/SKILL.md`. First merge origin/main into this branch and resolve.

When a hosted speech service is busy, errors, is out of credit or the spending limit is hit: by default the episode gets no subtitle, is retried on a later sweep and the reason is visible (dashboard or log). A setting turns on a fallback to local faster-whisper, and the output records that it was used (stamp/metadata), so it is visible. A different model is never used without the setting. Local backends are unaffected.

Test first: failing tests in their own commit, then implement. Gate: module tests and callers', web tests if touched, full suite once, `git diff --name-only origin/main | PATH=<venv>:$PATH procoder check --paths-from -` (venv /home/xena/work/code/DubTitlerr/.venv). One `## Result` heading. No AI trailers, don't push. Then `touch /home/xena/work/code/.team/notes/failure-setting.done`.

## Acceptance criteria

- [ ] By default a failed episode gets no subtitle, is retried on a later sweep and its reason is visible.
- [ ] With the fallback setting on, the episode is transcribed with local turbo and records that it was.
- [ ] A different model is never used without the setting being on.
- [ ] Local backend behaviour is unchanged.

## Evidence

## Result
