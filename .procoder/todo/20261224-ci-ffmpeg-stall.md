# ci: review-ui no longer hangs installing ffmpeg

Status: open
Created: 2026-12-24
Type: code
Review: single
Route: none
Issue: #267
Assigned: coder3 (code-coder3)
Reason: the hang has blocked three merges today.
Owns: .github/workflows/pr-checks.yml (or the workflow holding review-ui), this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-ci, branch `ci/review-ui-ffmpeg`

## Description

Read `~/work/code/.team/roles/coder.md`, `AGENTS.md`, issue #267. The review-ui job stalls in `sudo apt-get update && sudo apt-get install -y ffmpeg` until the 15-minute job timeout. Make that step bounded and resilient (step timeout with a retry, --no-install-recommends, skip if ffmpeg is already on the runner, or a pinned static binary with a checksum); keep what the tests need. Keep action pins and permissions as they are. Gate: procoder check on the changed files; say in Result how you verified the YAML. One `## Result` heading, leave the evidence section empty, commit, don't push. Then `echo done > /home/xena/work/code/.team/notes/ci-ffmpeg.done`.

## Acceptance criteria

- [ ] A stalled package install is cut off and retried well inside the job timeout.
- [ ] The job still has a working ffmpeg for the browser tests.

## Evidence

## Result
