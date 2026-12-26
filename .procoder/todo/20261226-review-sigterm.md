# fix: review_server stops on SIGTERM (#311)

Status: open
Created: 2026-12-26
Type: code
Review: full
Route: liaison
Assigned: coder@pi OpenDesign (code-coder), reviewer: (code-critic), critic: (code-critic2)
Reason: live downtime on the user's install. Full review: shutdown of an unattended service that writes files. Patch, for the 05:30 release if it merges in time.
Owns: review_server.py, container_run.sh, docker-compose*.yml, Dockerfile*, their tests, docs, changelog.d/, this file (Result only)
Checkout: /home/xena/work/code/DubTitlerr-sigterm (worktree, branch `fix/review-sigterm` from origin/main)

## Description

Issue #311. The review server does not exit on SIGTERM. Seen on a 0.5.1 upgrade: `docker compose stop` waited the whole 900 s grace period, then sent SIGKILL, and the review page was down for 15 minutes.

Trace how the review service is started (entrypoint, shell wrappers, which process is PID 1) and why the signal is lost, then fix that cause. A request that is writing files finishes, or leaves the files as they were before. Do not change the builder service's soft-stop behaviour or its grace period. Open PRs #291 and #294 also touch `review_server.py`, so keep the change there small. Edit only the files the trace shows need it.

## Acceptance criteria

- [ ] The review server, started the way the shipped compose file starts it, exits within 10 s of SIGTERM while idle; a test that fails without the fix covers it.
- [ ] A write request in flight at SIGTERM completes or leaves its files unchanged, and an open long-lived connection (audio or a kept-alive socket) does not hold the exit.
- [ ] The builder service stops as before.
- [ ] A `changelog.d/` fragment is added, and `procoder check` and the test suite pass.

## Evidence

## Result
