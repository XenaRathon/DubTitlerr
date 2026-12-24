# fix(asr): Gemini billing gaps and a silently dropped word

Status: open
Created: 2026-12-24
Type: code
Review: single
Route: none
Story: #245 (follow-up to #207, sprint 016)
Assigned: coder (code-coder)
Reason: the spending limit is vital to the user; fix before the speech features ship.
Owns: asr_gemini.py (the Gemini provider module), asr_provider.py, spend_ledger.py, tests/, changelog.d/, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-gembill, branch `fix/asr-gemini-billing`, stacked on `feat/asr-gemini`

## Description

Read `~/work/code/.team/roles/coder.md`, `AGENTS.md`, `/home/xena/.agents/skills/test-driven-development/SKILL.md`, and the two nits plus the overshoot note in /home/xena/work/code/.team/reviews/20261223-asr-gemini-provider/critic-7592096.json.

Test first: failing tests in their own commit, then fix. Gate: module tests and callers', full suite once, `git diff --name-only feat/asr-gemini | PATH=<venv>:$PATH procoder check --paths-from -` (venv /home/xena/work/code/DubTitlerr/.venv). One `## Result` heading, Conventional Commit subjects. No AI trailers, don't push. Then `touch /home/xena/work/code/.team/notes/gemini-billing.done`.

## Acceptance criteria

- [ ] Output tokens per chunk are capped to what the chunk length can need, so one bad reply cannot overshoot the limit by more than cents.
- [ ] Costs of already billed chunks are recorded when a later chunk fails with a network error or timeout.
- [ ] A word present in the reply text but missing from the timed words is not silently lost.

## Evidence

## Result
