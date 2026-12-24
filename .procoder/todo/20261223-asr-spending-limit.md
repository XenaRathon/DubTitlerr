# feat(asr): monthly spending limit and cost estimate for hosted speech services

Status: open
Created: 2026-12-23
Type: code
Review: full
Route: none
Story: #205 (epic #202, sprint 016)
Assigned: coder (code-coder)
Reason: the user: "a spending limit setting is vital to avoid surprise bills"; must land before Gemini (#207).
Owns: asr_provider.py, a new spend-ledger module, generate.py, settings_registry.py, web/ and review_server.py (only to show the estimate), Dockerfile.builder (COPY line), tests/, changelog.d/, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-spend, branch `feat/asr-spending-limit`
User decision (2026-12-23): fix rounds after rejections are pre-approved.

## Description

Read `~/work/code/.team/roles/coder.md`, `AGENTS.md`, `/home/xena/.agents/skills/test-driven-development/SKILL.md`, and the merged seam (`asr_provider.py`: `pre_request`, `estimate_cost`, `ASRResult.cost_usd`; note `cost_usd` is currently dropped after `_transcribe_wav`).

A monthly limit on hosted speech spending, on by default at $5, that each user sets in Settings (raise, lower or turn off). The estimated cost is shown before a large sweep, with how many episodes fit under the limit. No request is sent that would take the month's estimated spend over the limit; the ledger survives restarts and is safe with concurrent loops; retries and failed requests that may be billed count, including the setup test clip. A service with no known price says the limit cannot be enforced and requires the user to turn the limit off to use it. Local backends are unaffected.

Test first: failing tests in their own commit, record the failing run, then implement. Gate: module tests and callers', web tests if touched, full suite once, `git diff --name-only origin/main | PATH=<venv>:$PATH procoder check --paths-from -` (venv /home/xena/work/code/DubTitlerr/.venv). Keep one `## Result` heading. No AI trailers, don't push. Then `touch /home/xena/work/code/.team/notes/spending-limit.done`.

## Acceptance criteria

- [ ] Settings has a monthly limit a user can change or turn off; the default is $5.
- [ ] No request is sent once it would take the month's estimated spend over the limit, including after restarts and across concurrent loops; retries and billed failures count.
- [ ] Before a sweep the dashboard or log shows the estimated cost and how many episodes fit under the limit.
- [ ] Local turbo and audio.cpp behaviour is unchanged.

## Evidence

## Result
