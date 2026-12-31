# test: fix the flaky supervisor loop test (#440)

Status: open
Created: 2026-12-31
Type: code
Assigned: coder (Freebuff), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: the supervisor test and the code it exercises, .procoder/todo/
Review: single
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-440, branch fix/flaky-supervisor-test. Issue #440: test_supervisor_fails_loud_when_gen_loop_dies_on_its_own is flaky (text in /home/xena/work/dubtitlerr/.team/notes/open-issues-20261231.md). Find why it is timing-dependent and make it deterministic without weakening what it checks; if the race is in the code rather than the test, fix the code. Show it passing 50 times in a row, also under `-n auto`. No push.

## Acceptance criteria

- [ ] The cause is stated with file:line.
- [ ] The test passes 50 consecutive runs and still fails if the supervisor stops failing loudly.
- [ ] `procoder check` has no blocking finding.

## Evidence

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
