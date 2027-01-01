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

## Result

On a container stop the review server now gets 13 s after TERM, up from 8 s, so its 10 s drain of writes in flight can finish. The merge loop still gets 8 s. Committed on `fix/review-drain-grace`; not pushed.

### What changed

- `container_run.sh`: `kill_child` waits `kill_ticks` (default 40); the review loop sets 65. Comments updated. The supervisor's 75-tick (15 s) safety net and the rest of the stop path are unchanged.
- `tests/test_soft_stop.py`: new drain test; the deaf-child test now asserts a lower and upper bound per loop, and is renamed because the review cases exceed 10 s.
- `tests/test_review_sigterm.py`: fails if the review loop's 13 s no longer exceeds `SHUTDOWN_DRAIN_S` and the exit around it.
- `changelog.d/review-drain-grace.md`: the fragment, under `### Changed`. The 8 s cut-off came with #511 and was never released, so the release owner may drop the line.

13 s is above the server's longest exit by reading `review_server.serve()`: 0.5 s poll, 10 s drain, two thread joins of 1 s each.

### Evidence

1. A server needing 10.5 s after TERM is not killed: `test_supervisor_lets_the_review_server_finish_its_drain_on_a_container_stop`, failing before the change.
2. A review server that ignores TERM is killed and the supervisor exits in 12 to 15 s, on container stop (rc 0) and when `gen_loop` dies (rc 7). Both failed before the change on the lower bound.
3. A merge child that ignores TERM is still killed in 7.5 to 10 s.
4. `pytest -n auto`: 9616 passed, 2 skipped; `test_soft_stop.py` and `test_review_sigterm.py` three more times: 34 passed each; `procoder check`: 0 blocking; `shellcheck` and `shfmt -d container_run.sh` clean.

### Escalations

1. **Docker's default 10 s stop grace is still shorter than the drain** (by reading, not run). Under a plain `docker stop`, or any compose file or host template without a longer grace, Docker kills the container at 10 s, so a write that needs the full drain can still be cut off. The supplied `compose.yaml` sets `stop_grace_period: 15m`. This also means a review server that ignores TERM now outlasts the default grace (13 s, was 8 s); #440's 10 s test bound no longer holds for the review cases.
