# fix(asr): stop re-billing an episode that keeps failing

Status: open
Created: 2026-12-24
Type: code
Review: full
Route: none
Issue: #264
Assigned: coder (first free)
Reason: repeated billing of the user's money; must be in 0.5.0 (user decision 2026-12-24).
Owns: generate.py, common.py, review_server.py and web/ only if needed to retry from the page, tests/, docs/wiki (one line), changelog.d/, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-retry, branch `fix/hosted-retry-cap`
User decision (2026-12-23): fix rounds after rejections are pre-approved.

## Description

Read `~/work/code/.team/roles/coder.md`, `AGENTS.md`, `/home/xena/.agents/skills/test-driven-development/SKILL.md`, issue #264. A failed hosted-speech episode is retried every sweep with no cap. Smallest fix: count consecutive failures of the hosted provider per episode (keyed so a changed video or changed speech settings start over), and after a small number (3) leave the episode, with a clear dashboard reason, until the user forces a retry. Say how the user forces it. Do not count failures that billed nothing (limit reached, service unreachable) as strikes; verify which those are in the code. Reusing billed chunks is out of scope. Local transcription behaviour is unchanged.

Test first. Gate: module tests, full suite once, `git diff --name-only origin/main | PATH=<venv>:$PATH procoder check --paths-from -` (venv /home/xena/work/code/DubTitlerr/.venv). One `## Result` heading, leave the evidence section empty, Conventional Commits, no AI trailers, don't push. Then `touch /home/xena/work/code/.team/notes/retry-cap.done`.

## Acceptance criteria

- [ ] After three billed failures an episode is not sent to the hosted service again until the user retries it.
- [ ] A changed video or speech setting starts the count over, and unbilled failures do not count.
- [ ] The reason is visible on the dashboard.

## Evidence

## Result
