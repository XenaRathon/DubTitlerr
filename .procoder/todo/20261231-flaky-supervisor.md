# test: fix the flaky supervisor loop test (#440)

Status: closed 2026-12-31
Created: 2026-12-31
Type: code
Assigned: coder (dubtitlerr-coder4), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: the supervisor test and the code it exercises, .procoder/todo/
Review: full
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-440, branch fix/flaky-supervisor-test. Issue #440: test_supervisor_fails_loud_when_gen_loop_dies_on_its_own is flaky (text in /home/xena/work/dubtitlerr/.team/notes/open-issues-20261231.md). Find why it is timing-dependent and make it deterministic without weakening what it checks; if the race is in the code rather than the test, fix the code. Show it passing 50 times in a row, also under `-n auto`. No push.

## Acceptance criteria

- [x] The cause is stated with file:line.
- [x] The test passes 50 consecutive runs and still fails if the supervisor stops failing loudly.
- [x] `procoder check` has no blocking finding.

## Evidence

<!-- close-gate:begin sha256=d286878ba02565500763c9a13caf10a6925adc2db83844d705e8737c18ec50da -->

Head: de2bee55febcbd8e6f66ebd662d039387fc17227
Criteria sha256: f76476a8803ca990ef94943426267c42362668d3f2006df5af54aac7551d409f

- reviewer: dubtitlerr-reviewer; review_sha aa8fb6a8116353bbe1a12b7d4b03063baa5466f9; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261231-flaky-supervisor/reviewer-aa8fb6a.json; findings: 0 blocker, 0 should-fix, 0 nit, 1 info
- critic: dubtitlerr-critic; review_sha aa8fb6a8116353bbe1a12b7d4b03063baa5466f9; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261231-flaky-supervisor/critic-aa8fb6a.json; findings: 0 blocker, 0 should-fix, 0 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53035064637/job/164220588411 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53035064637/job/164220588771 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53035064637/job/164220588816 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/164220812296                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53035069688/job/164220599738 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53035069688/job/164220598892 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53035069688/job/164220599387 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53035069688/job/164220599257 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53035069688/job/164220599294 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53035069688/job/164220599228 |

<!-- close-gate:end -->

## Result

Done on `fix/flaky-supervisor-test`, not pushed.

### Cause

`container_run.sh:147` killed only the two loop subshells (`kill "$merge_pid" "$review_pid"`) and exited at once, without waiting for them. Each loop shell was blocked on a foreground child — `sh "$APP_DIR/merge_pass.sh"` (`container_run.sh:69`), `sleep_unless_stopped` (`container_run.sh:71`) or the review loop's restart sleep (`container_run.sh:106`). Killing the shell orphaned that child in the supervisor's process group, and the supervisor never reaped the loop shells either. They became unreaped zombies under PID 1. `_pgroup_alive()` (`tests/test_soft_stop.py:234`) uses `killpg(pgid, 0)`, which counts a zombie as alive. Pass or fail depended on how fast the environment's PID 1 reaps (slow in the sandboxed review run) and on scheduling phase, so `tests/test_soft_stop.py:282` was timing-dependent. The review loop's `trap` at `container_run.sh:101` only named `$!`, so it too lost its `sleep` on a restart-sleep kill.

### Fix

- `container_run.sh`: the merge and review loops run each unit (`merge_pass.sh`, the window check, the review server, and the sleep) as a tracked background child (`start_child`/`run_child`/`sleep_in_loop`) and wait for it. A TERM trap (`on_term`/`kill_child`) kills and reaps that child, with a `launching` guard so a TERM between fork and `$!` cannot slip past. `sleep_in_loop` keeps `sleep_unless_stopped`'s behaviour (5 s steps, early return on the stop flag, non-integer fall back to plain sleep). The die path waits for `merge_pid` and `review_pid` before `exit "$rc"`, so the supervisor reaps both loops.
- `tests/test_soft_stop.py`: the test runs inside `_child_subreaper()` (Linux `PR_SET_CHILD_SUBREAPER`). An orphan the supervisor leaves is reparented to the test process and stays visible to `_pgroup_alive()` instead of depending on PID 1, so the check is deterministic. The assertions are unchanged apart from the message; the test still requires exit code 7 and no "soft stop complete".

### Checks run

- `pytest -q tests/test_soft_stop.py` passes; related `tests/test_dockerfile_copy.py` and `tests/test_container_run_settings.py` pass; `shellcheck container_run.sh` clean.
- 50 consecutive runs of `test_supervisor_fails_loud_when_gen_loop_dies_on_its_own`: 50 passed.
- 50 consecutive runs of `pytest -n auto -q tests/test_soft_stop.py` (8 xdist workers): 50 passed.
- With `container_run.sh` restored to HEAD and the new test, the test fails every time: `AssertionError: merge/review loops must be killed and reaped too`.
- `procoder check`: 2 clean, 0 unformatted, 0 blocking (63 info findings). Its `pytest -q tests` run passed.

### After the critic's reject of 2b50e0c (F1, N2, N3)

Fixed in `347e13d0`, not pushed. The tests were written first and all four failed against `2b50e0c`.

- F1: `kill_child` in `container_run.sh` polls for up to 8 s after TERM, then sends KILL. Both loops get it, so the die path's two `wait`s are bounded too, and a review server that ignores TERM is killed on `docker stop`.
- N2: `run_review_server` traps TERM, so a TERM during the secrets export waits for the export, then exits before the server starts.
- N3: `_reap()` in `tests/test_soft_stop.py` reaps the supervisor's process group after killing it.
- Tests: `test_supervisor_exits_within_the_stop_grace_when_a_child_ignores_term` (die with a deaf merge pass, die and stop with a deaf review server; exit under 10 s, nothing left in the group) and `test_supervisor_leaves_no_secrets_export_behind_when_gen_loop_dies`.
- Fail-loud test: 50/50 sequential runs, and 50/50 runs of `pytest -n auto tests/test_soft_stop.py` (8 workers). With the die path changed to `exit 0` it fails.
- `pytest -n auto`: 9533 passed, 2 skipped. `shellcheck -s sh` and `bash --posix -n` clean. `procoder check`: 0 blocking.
- Deaf-child test: its clock now starts when the gen_loop stub dies, not when the die file is written; 10/10 `pytest -n auto tests/test_soft_stop.py` runs passed after that change.
- One later `procoder check` on the timing change reported 1 blocking Python test failure without naming the test. A serial `pytest -q tools tests`, a second `procoder check` on the same files (0 blocking) and 15 serial runs of the supervisor tests all passed. Load average was 7 to 10. Which test failed is unknown.
- **Unverified:** the image's `sh` (`Dockerfile.builder:12` builds on `mccloud/subgen:2026.06.2`, so probably `dash`). Neither `dash` nor a Docker daemon is available here; `sh` in these tests is bash.

Escalations:

- A healthy review server may drain for 10 s plus 2 s of joins (`review_server.py:3170`, `:3231`). It is now killed 8 s after TERM, also where `compose.yaml` allows 15 min. That is the price of exiting inside Docker's 10 s default.
- Soft stop still waits for the episode or merge pass in flight, by design; the 8 s bound covers only signalled children.
- A merge pass's own children (`repair.py`, `dub_signs_merge.py`) are still not signalled on the die path (reviewer R1); the container's exit ends them.
- No changelog fragment: `changelog.d/` is outside `Owns:`.

## Review

2b50e0c reviewer @ dubtitlerr-reviewer: PASS, verdict file reviews/20261231-flaky-supervisor/reviewer-2b50e0c.json
criteria 3/3 met

1. [R1] `container_run.sh:70` — info: Residual limits of the fail-loud cleanup (verified live against 2b50e0c with stub loops): kill_child sends SIGTERM only to the direct child pid (`sh merge_pass.sh`), not its process group. A real foreground python child of merge_pass.sh (repair.py, dub_signs_merge.py) is not signalled and finishes on its own, while the supervisor's `wait "$merge_pid"` returns as soon as the merge loop subshell exits after seeing merge_pass.sh die — my live probe had supervisor exit rc=7 with an orphaned python3 child of merge_pass.sh still alive in the process group (and in the fail-loud case the loop shell exits before the orphaned child finishes, so `killpg(pgid, 0)` would still see the group for non-child-sleep shapes). In production Docker restarts the container on PID 1 exit (which kills the remaining processes), and the loop's test stub merge_pass.sh spawns no grandchildren so the criterion's test is deterministic and passes. Separately, `wait "$child_pid"` in kill_child has no timeout: a child that ignores SIGTERM would hang the loop's TERM trap and thus the supervisor's wait.

2b50e0c critic @ dubtitlerr-critic: REJECT, verdict file reviews/20261231-flaky-supervisor/critic-2b50e0c.json
criteria 3/3 met
prior findings: R1 confirmed

1. [F1] `container_run.sh:213` — should-fix: Unbounded wait regression on the unattended fail-loud path (also `wait "$child_pid"` in kill_child at line 72). Before this change, origin/main:container_run.sh ran `kill "$merge_pid" "$review_pid"; exit "$rc"` so PID 1 always exited promptly when gen_loop died and Docker restarted the container. Now `wait "$merge_pid"` and `wait "$review_pid"` block with no timeout and no SIGKILL fallback. Reproduced live: (1) with a stub merge_pass.sh ignoring SIGTERM, gen_loop exited 7 and the supervisor hung past 3.00 s; (2) with a stub review_server.py ignoring SIGTERM, gen_loop exited 7 and the supervisor hung past 2.50 s. Even a healthy review_server.py drains for up to SHUTDOWN_DRAIN_S=10.0 s plus 2 s of thread joins on SIGTERM (review_server.py:3170, 3231). Contrast soft stop in the same file (lines 193-201), which caps waiting for review_pid at 15 s so a stuck child cannot wedge PID 1. Fix: bound the fail-loud wait (e.g. poll loop with a short grace window matching soft stop), send SIGKILL to any still-alive loop/child after the deadline (reaping it), then exit "$rc".
2. [N3] `tests/test_soft_stop.py:295` — nit: _child_subreaper() restores PR_SET_CHILD_SUBREAPER in finally without reaping any orphaned grandchildren adopted during a failing run or mutation test (e.g. `os.waitpid(-1, os.WNOHANG)`). Restoring the flag does not reparent already-adopted children, leaving zombie children on the pytest worker when the test fails.
3. [N1] `container_run.sh:93` — info: POSIX sh TOCTOU PID-reuse window between `wait "$child_pid"` returning (which reaps the child and frees its PID) and `child_pid=` in run_child() (lines 93-95) and the review loop (lines 167-168). If SIGTERM arrives in that window, on_term -> kill_child sends SIGTERM to an already-reaped PID that could have been reassigned. Inherent POSIX sh limitation without an external wait helper; noted because killing a non-owned PID was specifically audited.
4. [N2] `container_run.sh:150` — info: run_review_server() runs `python3 review_settings_write.py export --scope server --secrets-only` before `exec python3 review_server.py`. If SIGTERM arrives during that window, kill_child kills the subshell and leaves review_settings_write.py running (reproduced live: supervisor exited rc=7 in 0.56 s while writer pid=54 stayed alive). Same direct-child-only pattern as R1; short-lived in practice and killed on Docker PID 1 exit.

aa8fb6a reviewer @ dubtitlerr-reviewer: PASS, verdict file reviews/20261231-flaky-supervisor/reviewer-aa8fb6a.json
criteria 3/3 met

1. [I1] `container_run.sh:76` — info: Trade-offs escalated by the coder and noted for the lead: (1) a review server that is still draining at 8 s on SIGTERM is SIGKILLed so fail-loud and default-grace docker stop exit inside 10 s, cutting short review_server.py's 10 s drain budget (whereas soft stop on a merge pass still allows in-flight merge work to finish). (2) A merge pass's own grandchildren (python children of `sh merge_pass.sh`) are still not signalled directly by kill_child on the die path and exit with the container restart in Docker. (3) dash is not installed in this environment so tests ran under `sh` = bash; coder flagged this unverified item in Result.

aa8fb6a critic @ dubtitlerr-critic: PASS, verdict file reviews/20261231-flaky-supervisor/critic-aa8fb6a.json
criteria 3/3 met
prior findings: I1 confirmed, F1 fixed, N2 fixed, N3 fixed, N1 confirmed

1. [D1] `container_run.sh:76` — info: Unverified dash behaviour in the image: under bash (`sh` here, including `bash --posix`), exited background children are reaped before `kill -0 "$child_pid"` runs, so normal fail-loud exits in 0.26 s (Probe A). Under raw POSIX `kill(2)`, an unreaped zombie still returns 0 (verified via Python `os.kill(zombie, 0)` -> True). Because dash is unavailable in this environment (flagged in the coder's Result and reviewer I1), whether dash in `mccloud/subgen:2026.06.2` auto-reaps before `kill -0` or polls the full 8 s on every child exit is unverified.
