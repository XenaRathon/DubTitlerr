# fix(run): give the review server its full drain on a container stop

Status: open
Created: 2027-01-01
Type: code
Assigned: coder (dubtitlerr-coder4: free, knows the supervisor from #440), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: container_run.sh, tests/ (soft-stop tests), changelog.d/review-drain-grace.md
Review: full
Route: liaison

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-drain, branch fix/review-drain-grace (from origin/main). Since PR #511, `kill_child` in container_run.sh SIGKILLs a child 8 s (40 ticks) after TERM. The review server drains in-flight writes for up to `SHUTDOWN_DRAIN_S` = 10.0 s (review_server.py:3177, :3238), so a save or Apply still running at 8 s is now cut off. In v0.5.6 the soft-stop path let that drain finish (it waited up to 75 s for review_pid). This blocks the 0.5.7 release.

Fix: the review server loop gets a kill deadline comfortably above its drain; the other loops keep theirs. Keep the guarantee #440 added: a child that ignores TERM is still killed and the supervisor exits. Change nothing else in the stop path. Do not edit docs/ or CHANGELOG.md (the release branch owns the wording); add a changelog fragment only.

## Acceptance criteria

- [ ] On a container stop, a review server that needs 10 s after TERM to exit is not killed; a test fails without the fix.
- [ ] A review server child that ignores TERM is still killed and the supervisor exits, within a bound the test asserts.
- [ ] The other loops' kill deadline is unchanged.
- [ ] `procoder check` has no blocking finding and the soft-stop tests pass.

## Evidence
