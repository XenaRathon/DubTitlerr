# fix: review_server stops on SIGTERM (#311)

Status: closed 2026-12-27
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

- [x] The review server, started the way the shipped compose file starts it, exits within 10 s of SIGTERM while idle; a test that fails without the fix covers it.
- [x] A write request in flight at SIGTERM completes or leaves its files unchanged, and an open long-lived connection (audio or a kept-alive socket) does not hold the exit.
- [x] The builder service stops as before.
- [x] A `changelog.d/` fragment is added, and `procoder check` and the test suite pass.

## Evidence

<!-- close-gate:begin sha256=8aebbfac5014a3bfaa5f289284f3c674e98b0b6d554524bc281c248a9053bd88 -->

Head: d41cbb2ec72a53cec6ab409fcdbfbbf015607fef
Criteria sha256: 3588c2c10b9fea48f5bc6bf0ddc88fc47ee59aeada1638c4f795d7b9685e19a0

- reviewer: code-reviewer; review_sha 1327064b23956d790bfd424ef6b3663fd7c45651; verdict PASS; file /home/xena/work/code/.team/reviews/20261226-review-sigterm/reviewer-1327064.json; findings: 0 blocker, 0 should-fix, 0 nit, 1 info
- critic: code-critic2; review_sha 773036ea820ffc4ab4a9cdcf7f4b305a2b8b76f6; verdict PASS; file /home/xena/work/code/.team/reviews/20261226-review-sigterm/critic-773036e.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52053569396/job/160950039337 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52053569396/job/160950039610 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52053569396/job/160950039630 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/160950204009                         |
| docs-drift                      | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52053572285/job/160950044974 |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52053572141/job/160952953326 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52053572141/job/160952952938 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52053572141/job/160953003288 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52053572141/job/160953009481 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52053572141/job/160952953852 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52053572141/job/160952951637 |

<!-- close-gate:end -->

## Result

**Outcome:** fixed, including the 542c6b1 review follow-up (S2, N1, S1, N3, N2). The review server now installs SIGTERM/SIGINT handlers before any startup work, shuts down gracefully when it is PID 1 or a child of the container supervisor, and the supervisor waits long enough for its drain.

### What changed

- `review_server.py` — `serve()` installs SIGTERM/SIGINT handlers at the very start, before token/auth/bind; handlers record the previous handler only when `signal.signal` succeeds (uses its return value), so a non-main-thread `serve()` never fails in restore. On signal it stops accepting mutating requests, lets in-flight POST/PUT/DELETE handlers finish (bounded by `SHUTDOWN_DRAIN_S = 10.0`), never waits for GET/idle/audio/keep-alive sockets, closes the listener, restores only its own handlers, exits 0.
- `container_run.sh` — review-loop TERM trap now sits before `run_review_server &` on every iteration and signals `$!`, closing the launch/restart orphan window. PID 1's soft-stop wait for `review_pid` is now 15 s (`75 x 0.2 s`, above `SHUTDOWN_DRAIN_S` 10 s + the 0.5 s `serve_forever` poll) and logs `review server still alive after 15s — continuing soft stop` if it expires. Builder soft-stop behaviour/grace unchanged. Added `shellcheck disable=SC1091` on the runtime-sourced `lib.sh` line.
- `tests/test_review_sigterm.py` — seven regression tests: idle direct-process SIGTERM exits 0 in <10 s; in-flight write finishes; half-sent GET does not hold exit; real PID-1 server under `unshare --user --pid --fork --map-root-user` (skipped where unavailable) with SIGTERM during startup; non-main-thread `serve()` restore; container trap-before-launch + cap headroom/log shape; supervisor waits for graceful child drain.
- `docs/wiki/Reference.md` and `changelog.d/review-sigterm.md` — name the real PID-1 cause and the supervisor wait.

### Trace

- **The reported 900 s hang is a review-only container started with `--entrypoint python3 /app/review_server.py`:** Python is PID 1, and the kernel discards SIGTERM for a PID-1 process at the default disposition (`SIG_DFL`). `serve()` installed no handler, so the stop signal was dropped and the container waited out the whole grace period. Installing the handler at the start of `serve()` closes that, including the previous startup window before the bind/serve loop.
- **The shipped compose path** runs `sh /app/container_run.sh` as PID 1; it starts the review server in a restart-loop subshell (`run_review_server &` -> `exec python3 review_server.py`). That path was already stopping quickly pre-fix (reviewer measured 0.77 s, rc 0, no leftover), but its subshell trap was installed after the launch and PID 1 stopped waiting at 10 s while the server could drain for 10 s plus poll time (S2). The trap is now installed before launch, and PID 1 waits up to 15 s and logs expiry, so an in-flight write is not cut off.

### Evidence

- **Reviewer follow-up regressions (verified in a temporary copy with files reverted to `542c6b1`):** `tests/test_review_sigterm.py` -> `2 failed, 4 passed`: `test_review_server_as_pid_1_exits_on_sigterm` timed out (PID-1 SIGTERM dropped in the startup window) and `test_serve_from_a_non_main_thread_restores_only_handlers_it_installed` raised `ValueError('signal only works in main thread...')`. With the fixes all 7 pass. On the pre-fix 5ce99fc/542c6b1 baseline the original four SIGTERM behavior tests also fail (`4 failed in 2.01s` at initial round).
- **Focused tests (temporary copy with `__pycache__` excluded):** `pytest -o addopts='' -q tests/test_review_sigterm.py tests/test_soft_stop.py tests/test_dockerfile_copy.py tests/test_container_run_settings.py tests/test_review_server_http.py tests/test_review_csrf.py tests/test_review_routes_invalid_json.py -v` -> `103 passed in 44.96s`.
- **Full suite (temporary copy, `../DubTitlerr/.venv/bin/python -m pytest -q`):** exit 0, only pre-existing thread-exception warnings.
- **Gate:** `PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" procoder check` (temporary copy) -> `procoder gate: 6 clean, 0 unformatted, 0 unchecked, 0 out of scope, 119 hygiene finding(s) (0 blocking)` after formatting this task file; `procoder test` -> `ok python pass (0 test(s))`.
- `git diff --cached --stat` lists only Owns files; harnesses ran on temporary copies, so no repo test files were overwritten.

### Escalation

- **Commit blocked by the Pi procoder commit hook's 2m ceiling, not by a gate finding.** Both `git commit` attempts printed `procoder gate: the gate did not finish within 2m0s, so this commit was NOT checked`; no commit was created. Direct `procoder check` passes; all changes remain staged on `fix/review-sigterm` for the lead to commit.

## Review

776d46d reviewer @ code-reviewer: REJECT, verdict file reviews/20261226-review-sigterm/reviewer-776d46d.json
criteria 0/4 met; not met: 1 (Unmet in REVIEW_SHA 776d46d (dispatched commit only; all 6 files are staged, not committed — B1). Also in the staged tests (S3), test_idle_review_server_exits_cleanly_on_sigterm invokes review_server.serve() directly while test_container_run_waits_for_the_review_servers_graceful_exit uses a 7-line stub instead of the real review_server.py; neither runs sh container_run.sh with the real server end to end. Staged tests/test_review_sigterm.py passed 4/4 in 3.17s.), 2 (Unmet in REVIEW_SHA 776d46d (changes are staged, not committed — B1). In the staged diff, POST/PUT/DELETE tracking and omitting GET/keep-alive/audio sockets are sound, and wait_for_writes drains in-flight writes, but review_server.py:2222-2240 crashes in non-main threads (S1) and container_run.sh:99-101 / :132-136 has a startup trap race and a 10.0s cap that can cut off a 10.0s drain plus serve_forever poll interval (S2).), 3 (Unmet in REVIEW_SHA 776d46d (changes are staged, not committed — B1). In the staged diff, STOP_FLAG and gen_loop/merge_pass soft-stop logic are untouched. In our sandbox run, tests/test_soft_stop.py::test_supervisor_fails_loud_when_gen_loop_dies_on_its_own reported _pgroup_alive(pid)==True, but ps showed all 3 leftover PIDs were <defunct> (Z<) zombies unreaped in the sandbox, not live processes; the other 76 tests in that run passed.), 4 (Unmet in REVIEW_SHA 776d46d (changes are staged, not committed — B1). Staged changelog.d/review-sigterm.md and docs/wiki/Reference.md are present; procoder lint passed on staged review_server.py, container_run.sh, and tests/test_review_sigterm.py (0 findings, 0 blocking). Coder reported full pytest and procoder check passing on the staged tree.)

1. [B1] `.procoder/todo/20261226-review-sigterm.md:1` — blocker: REVIEW_SHA 776d46de9dca60b16608202253f5ddd9bbb9a96a is the empty dispatched commit and contains none of the fix. git-ro status --short shows all 6 files staged in the index (container_run.sh, review_server.py, docs/wiki/Reference.md, changelog.d/review-sigterm.md, tests/test_review_sigterm.py, task file). Commit the changes (after fixing S1-S3) and re-request review at the new committed SHA.
2. [S1] `review_server.py:2222` — should-fix: serve() stores previous[signum] = signal.getsignal(signum) before calling signal.signal(signum, _request_stop), then restores previous in finally without a try/except (line 2240). Verified with python3: calling serve() in a non-main thread raises ValueError('signal only works in main thread of the main interpreter') on exit even though the install failure was caught. Fix: store previous[signum] = prev only after signal.signal(signum, _request_stop) succeeds.
3. [S2] `container_run.sh:99` — should-fix: Two supervisor shutdown defects in the staged diff: (1) trap is installed on line 101 after run_review_server & (line 99) and c=$! (line 100), so SIGTERM arriving in that window kills the subshell without signalling the server child; initialize c="" and install the trap before the while loop (guarding [ -n "$c" ]). (2) lines 133-136 wait at most 50 * 0.2 = 10.0s for review_pid and then exit 0 silently without checking kill -0 "$review_pid", while review_server.py drains for up to SHUTDOWN_DRAIN_S = 10.0s after serve_forever() stops (plus ~0.5s poll interval). With fast gen_loop/merge_pass, PID 1 can exit mid-drain. Give the safety cap headroom above SHUTDOWN_DRAIN_S (e.g. 15s) and log if review_pid is still alive when the cap expires.
4. [S3] `tests/test_review_sigterm.py:92` — should-fix: No single test starts the real review_server.py the way compose.yaml starts it (sh container_run.sh) and sends SIGTERM: test_idle_review_server_exits_cleanly_on_sigterm calls review_server.serve() directly, while test_container_run_waits_for_the_review_servers_graceful_exit uses a 7-line stub and only waits for pgrep -P to list 3 subshells (line 219) rather than confirming the server is listening. Add an end-to-end test that runs sh container_run.sh with the real review_server.py, waits for /healthz, sends SIGTERM to PID 1, and asserts exit 0 within 10s with no leftover child.
5. [I1] `review_server.py:2033` — info: end_write() runs before self._send(), so a stalled client socket cannot hold shutdown for 10s after files are written, though a client in flight at exit may see a closed connection instead of the 200 response.
6. [I2] `container_run.sh:114` — info: Before this change, review_server.py used default SIGTERM disposition (exited with rc -15) and container_run.sh forwarded SIGTERM to review_pid. Because compose.yaml has no separate review service and PID 1 waits for gen_pid and merge_pid before exiting, verify on the live #311 install that the 900s wait was not caused by gen_loop/merge_pass or an alternate entrypoint/compose override.

542c6b1 reviewer @ code-reviewer: REJECT, verdict file reviews/20261226-review-sigterm/reviewer-542c6b1.json
criteria 3/4 met; not met: 2 (The write drain works: test_a_write_in_flight_at_sigterm_finishes_its_files passes, and only non-GET requests are tracked, so an audio or kept-alive GET does not hold the exit (test passes). Not met on the shipped container_run.sh path because of S2: PID 1 gives up after 10.0 s while the server may still be draining for up to 10.0 s plus the 0.5 s serve_forever poll, so PID 1 can exit mid-write.)

1. [S2] `container_run.sh:133` — should-fix: Prior S2 still stands at 542c6b1. (1) The safety cap is 50 x 0.2 s = 10.0 s, and after it PID 1 prints 'soft stop complete' and exits 0 without checking or logging that review_pid is still alive. review_server.py drains for up to SHUTDOWN_DRAIN_S = 10.0 s, and that drain starts only after serve_forever returns (up to 0.5 s poll). Scenario: the builder is idle, so gen/merge exit at once, and a POST that takes more than about 9.5 s is still writing; PID 1 exits, the container is torn down, and the write is cut off, which criterion 2 forbids. Raise the cap above the drain (for example 15 s) and log when it expires. (2) container_run.sh:101 installs the subshell trap only after 'run_review_server &' (99). A TERM that lands in that window, on start or on any restart, kills the subshell without signalling the server, so the server is orphaned and gets SIGKILL at teardown.
2. [N1] `changelog.d/review-sigterm.md:3` — should-fix: The changelog, docs/wiki/Reference.md and the Result trace all give the container_run.sh supervisor as the cause. Measured: the pre-fix supervisor with the real review_server.py stops in 0.77 s, rc 0, no leftover. Per the lead's brief, the reported 900 s hang is a review container started with entrypoint python3 /app/review_server.py, where Python is PID 1 and the kernel drops SIGTERM while it is at SIG_DFL. The fix does cover that case, but the fragment never names it. A user who runs the review-only container cannot tell this release fixes their hang, and the next maintainer will think the supervisor was broken. Reword the fragment (and the Result trace) to name the PID-1 start.
3. [N2] `tests/test_review_sigterm.py:92` — nit: Does the PID-1 case need its own test? Not strictly. The rc == 0 assertion in test_idle_review_server_exits_cleanly_on_sigterm already fails whenever serve() installs no SIGTERM handler, and a missing handler is exactly the PID-1 failure. But no test runs the server as PID 1, and the docstring says 'started the way compose starts it', which is wrong for both the shipped compose and the user's PID-1 start. Suggest a test that runs the server under 'unshare --user --pid --fork --map-root-user' and is skipped where user namespaces are unavailable, and a corrected docstring. Prior S3 is refuted: the test it asks for, container_run.sh with the real server, cannot fail without the fix, because the pre-fix stop was measured at 0.77 s with rc 0. Prior B1 is fixed (the change is committed at 542c6b1). Prior I2 is confirmed and answered by the PID-1 start in N1.
4. [S1] `review_server.py:2222` — nit: Prior S1, confirmed but downgraded. Running serve() off the main thread and then shutting it down raises ValueError('signal only works in main thread of the main interpreter') from the restore at :2240, because previous[signum] is recorded before signal.signal fails. I reproduced it with the venv Python. No in-repo caller runs review_server.serve off the main thread (the threaded 'serve' targets in tests are local servers), so it does not affect production. One-line fix: record previous[signum] only after signal.signal succeeds.
5. [D1] `review_server.py:2189` — info: The required docker check did not run. In this seat, /var/run/docker.sock and /run/docker.sock are both character device 1,3 (/dev/null), even with the sandbox disabled ('Cannot connect to the Docker daemon'). I did not work around that. The lead should time 'docker stop -t 30' twice on a throwaway container with no published port, using ghcr.io/xenarathon/dubtitlerr:v0.5.1 and '--entrypoint python3 ... /app/review_server.py': once unmodified (expected to wait about 30 s) and once with this branch's review_server.py mounted over /app/review_server.py (expected a few seconds, exit 0). Code reasoning predicts that result: before the fix, SIGTERM to PID 1 at SIG_DFL is dropped; after it, serve() installs _request_stop, which ends serve_forever, drains, and returns 0.
6. [N3] `review_server.py:2222` — info: Under PID 1 the handler goes in only after resolve_token(), startup_auth() (one scrypt) and the bind, so a SIGTERM during that short start window is still dropped. This is minor; installing the handlers first in serve() would close it.
7. [I1] `review_server.py:2034` — info: Prior I1 confirmed. end_write() runs before _send(), so a client whose write lands just before exit may see a closed connection instead of the 200 response, even though its files were written.

1327064 reviewer @ code-reviewer: PASS, verdict file reviews/20261226-review-sigterm/reviewer-1327064.json
criteria 4/4 met

1. [I1] `container_run.sh:101` — info: Prior findings at 542c6b1: S1 fixed (previous[] holds only handlers that were installed; new non-main-thread test), S2 fixed, N1 fixed, N2 fixed (the PID-1 test exists and catches both the base hang and the late-handler gap), N3 fixed (handlers go in before startup work; shutdown() racing ahead of serve_forever() is safe in socketserver). The 'docker stop -t 30' timing from the earlier brief still has not run, because this seat cannot reach the Docker socket. The unshare-based PID-1 test gives the same kernel evidence locally. Residual, accepted: the trap now uses $!, which, after a server crash and during the restart sleep, names the dead server's PID. A TERM then could, in principle, hit a process that has reused that PID. That needs PID wrap-around inside the container plus a stop landing in that sleep.

773036e critic @ code-critic2: PASS, verdict file reviews/20261226-review-sigterm/critic-773036e.json
criteria 4/4 met
prior findings: I1 confirmed
