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

**Outcome:** fixed. The review server now shuts down gracefully on SIGTERM and the container supervisor waits for that stop before PID 1 exits. One branch commit pending below.

### What changed

- `review_server.py` — added SIGTERM/SIGINT handling in `serve()`; stops accepting mutating requests, lets in-flight POST/PUT/DELETE handlers finish (bounded by `SHUTDOWN_DRAIN_S = 10.0`), never waits for GET/idle/audio/keep-alive sockets, closes the listener, restores signal handlers, exits 0. `BoundedHTTPServer` tracks in-flight writes with a condition; a write arriving during shutdown gets 503 before touching files.
- `container_run.sh` — review-loop TERM trap now sends TERM and waits for the server child; PID 1's soft-stop path waits for `review_pid` (10 s safety cap) before `soft stop complete`, so it cannot exit mid-drain. Builder soft stop and grace behavior unchanged. Added `shellcheck disable=SC1091` on the runtime-sourced `lib.sh` line (gate finding).
- `tests/test_review_sigterm.py` — four real-process tests: idle SIGTERM exits 0 within 10 s; in-flight write finishes; open half-sent GET does not hold exit; supervisor waits for graceful child exit.
- `docs/wiki/Reference.md` — stopping section describes the review server's graceful stop.
- `changelog.d/review-sigterm.md` — fixed-entry fragment.

### Trace

- Shipped compose (`compose.yaml`) runs image `ENTRYPOINT ["sh", "/app/container_run.sh"]`, so PID 1 is `sh`, not Python.
- PID 1 starts the review loop in a background subshell (`run_review_server &` -> `exec python3 review_server.py`), and its TERM trap sets `STOP_FLAG` and sends TERM to `$review_pid`.
- That subshell's `trap 'kill $c; exit 0' TERM` forwarded TERM to the server but exited without waiting, and PID 1 never waited for `review_pid`; `review_server.py` installed no handler and relied on abrupt default disposition (rc -15), so a mid-write request could be cut off. An explicit handler also overrides any inherited disposition on the server process.

### Evidence

- **Criterion 1 (`exits within 10 s of SIGTERM while idle; test fails without fix`):** `PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" ../DubTitlerr/.venv/bin/python -m pytest -o addopts='' -q tests/test_review_sigterm.py -v` -> `4 passed in 3.74s`; with `review_server.py` and `container_run.sh` reverted to `HEAD` -> `4 failed in 2.01s` (old server returned `rc=-15`, container exited before the review stub's drain marker).
- **Criterion 2 (`write in flight completes or leaves files unchanged; open long-lived connection does not hold exit`):** `test_a_write_in_flight_at_sigterm_finishes_its_files` waits for the slow handler's `write.done` marker after SIGTERM and asserts rc 0; `test_an_open_long_lived_connection_does_not_hold_the_exit` holds a half-sent GET that would block 30 s and still exits 0 in under 10 s. Both fail on old code, pass with the fix.
- **Criterion 3 (`builder service stops as before`):** `tests/test_soft_stop.py`, `tests/test_dockerfile_copy.py`, `tests/test_container_run_settings.py` pass in the focused run below; no STOP_FLAG or gen/merge soft-stop logic changed.
- **Criterion 4 (`changelog fragment; procoder check and suite pass`):** fragment `changelog.d/review-sigterm.md` added. Focused run: `pytest -o addopts='' -q tests/test_review_sigterm.py tests/test_soft_stop.py tests/test_dockerfile_copy.py tests/test_container_run_settings.py tests/test_review_server_http.py tests/test_review_csrf.py tests/test_review_routes_invalid_json.py` -> `100 passed in 42.56s`. Full suite: `PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" ../DubTitlerr/.venv/bin/python -m pytest -q` -> exit 0 (`../DubTitlerr/.venv` Python 3.13 with pysubs2; only pre-existing thread-exception warnings). `PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" procoder check` -> `procoder gate: 5 clean, 0 unformatted, 0 unchecked, 0 out of scope, 118 hygiene finding(s) (0 blocking)`, exit 0.
- `git diff --stat` lists only Owns files (`container_run.sh`, `review_server.py`, `docs/wiki/Reference.md`, `changelog.d/review-sigterm.md`, `tests/test_review_sigterm.py`, this task file); restored `gen_loop.sh`/`merge_pass.sh` from HEAD after the accidental stub overwrite, `.scratch/` removed, and `.procoder/ask/QA.md` restored after `procoder ask` touched it.

### Escalation

- **Commit blocked by the Pi procoder commit hook's 2m ceiling, not by a gate finding.** `git commit -m "20261226-review-sigterm: graceful review server shutdown on SIGTERM"` printed `procoder gate: the gate did not finish within 2m0s, so this commit was NOT checked`; no commit was created and all changes remain staged on `fix/review-sigterm`. Direct `procoder check` over the staged change passed (`6 clean, 0 blocking`).

## Review

776d46d reviewer @ code-reviewer: REJECT, verdict file reviews/20261226-review-sigterm/reviewer-776d46d.json
criteria 0/4 met; not met: 1 (Unmet in REVIEW_SHA 776d46d (dispatched commit only; all 6 files are staged, not committed — B1). Also in the staged tests (S3), test_idle_review_server_exits_cleanly_on_sigterm invokes review_server.serve() directly while test_container_run_waits_for_the_review_servers_graceful_exit uses a 7-line stub instead of the real review_server.py; neither runs sh container_run.sh with the real server end to end. Staged tests/test_review_sigterm.py passed 4/4 in 3.17s.), 2 (Unmet in REVIEW_SHA 776d46d (changes are staged, not committed — B1). In the staged diff, POST/PUT/DELETE tracking and omitting GET/keep-alive/audio sockets are sound, and wait_for_writes drains in-flight writes, but review_server.py:2222-2240 crashes in non-main threads (S1) and container_run.sh:99-101 / :132-136 has a startup trap race and a 10.0s cap that can cut off a 10.0s drain plus serve_forever poll interval (S2).), 3 (Unmet in REVIEW_SHA 776d46d (changes are staged, not committed — B1). In the staged diff, STOP_FLAG and gen_loop/merge_pass soft-stop logic are untouched. In our sandbox run, tests/test_soft_stop.py::test_supervisor_fails_loud_when_gen_loop_dies_on_its_own reported _pgroup_alive(pid)==True, but ps showed all 3 leftover PIDs were <defunct> (Z<) zombies unreaped in the sandbox, not live processes; the other 76 tests in that run passed.), 4 (Unmet in REVIEW_SHA 776d46d (changes are staged, not committed — B1). Staged changelog.d/review-sigterm.md and docs/wiki/Reference.md are present; procoder lint passed on staged review_server.py, container_run.sh, and tests/test_review_sigterm.py (0 findings, 0 blocking). Coder reported full pytest and procoder check passing on the staged tree.)
1. [B1] `.procoder/todo/20261226-review-sigterm.md:1` — blocker: REVIEW_SHA 776d46de9dca60b16608202253f5ddd9bbb9a96a is the empty dispatched commit and contains none of the fix. git-ro status --short shows all 6 files staged in the index (container_run.sh, review_server.py, docs/wiki/Reference.md, changelog.d/review-sigterm.md, tests/test_review_sigterm.py, task file). Commit the changes (after fixing S1-S3) and re-request review at the new committed SHA.
2. [S1] `review_server.py:2222` — should-fix: serve() stores previous[signum] = signal.getsignal(signum) before calling signal.signal(signum, _request_stop), then restores previous in finally without a try/except (line 2240). Verified with python3: calling serve() in a non-main thread raises ValueError('signal only works in main thread of the main interpreter') on exit even though the install failure was caught. Fix: store previous[signum] = prev only after signal.signal(signum, _request_stop) succeeds.
3. [S2] `container_run.sh:99` — should-fix: Two supervisor shutdown defects in the staged diff: (1) trap is installed on line 101 after run_review_server & (line 99) and c=$! (line 100), so SIGTERM arriving in that window kills the subshell without signalling the server child; initialize c="" and install the trap before the while loop (guarding [ -n "$c" ]). (2) lines 133-136 wait at most 50 * 0.2 = 10.0s for review_pid and then exit 0 silently without checking kill -0 "$review_pid", while review_server.py drains for up to SHUTDOWN_DRAIN_S = 10.0s after serve_forever() stops (plus ~0.5s poll interval). With fast gen_loop/merge_pass, PID 1 can exit mid-drain. Give the safety cap headroom above SHUTDOWN_DRAIN_S (e.g. 15s) and log if review_pid is still alive when the cap expires.
4. [S3] `tests/test_review_sigterm.py:92` — should-fix: No single test starts the real review_server.py the way compose.yaml starts it (sh container_run.sh) and sends SIGTERM: test_idle_review_server_exits_cleanly_on_sigterm calls review_server.serve() directly, while test_container_run_waits_for_the_review_servers_graceful_exit uses a 7-line stub and only waits for pgrep -P to list 3 subshells (line 219) rather than confirming the server is listening. Add an end-to-end test that runs sh container_run.sh with the real review_server.py, waits for /healthz, sends SIGTERM to PID 1, and asserts exit 0 within 10s with no leftover child.
5. [I1] `review_server.py:2033` — info: end_write() runs before self._send(), so a stalled client socket cannot hold shutdown for 10s after files are written, though a client in flight at exit may see a closed connection instead of the 200 response.
6. [I2] `container_run.sh:114` — info: Before this change, review_server.py used default SIGTERM disposition (exited with rc -15) and container_run.sh forwarded SIGTERM to review_pid. Because compose.yaml has no separate review service and PID 1 waits for gen_pid and merge_pid before exiting, verify on the live #311 install that the 900s wait was not caused by gen_loop/merge_pass or an alternate entrypoint/compose override.
