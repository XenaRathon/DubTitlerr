# fix(tests): flaky state-migrate and SIGTERM tests (#343, #340)

Status: closed 2026-12-28
Created: 2026-12-28
Type: code
Review: single
Route: none
Assigned: coder (dubtitlerr-coder2), reviewer: (dubtitlerr-reviewer)
Reason: they have failed CI on unrelated pull requests.
Owns: tests/, state_store.py and review_server.py (where a flake is a real bug; scope widened by the lead 2026-12-28), changelog.d/, this file (Result only)
Checkout: /home/xena/work/dubtitlerr/DubTitlerr-flaky (worktree, branch `fix/flaky-tests`, from origin/main)

## Description

Read the repo AGENTS.md first, then issues #343 and #340. Two tests in `tests/test_state_store_migrate.py` have failed with `JSONDecodeError` on empty output (3.13 and 3.10), and `tests/test_review_sigterm.py::test_a_write_in_flight_at_sigterm_finishes_its_files` failed once. Find why the output can be empty (stderr and the exit code of the subprocess are the first things to surface) and whether it is a test fault or a real defect. Fix the cause; do not add retries or skips. Stress the tests under load to show the failure and the fix (for example many repetitions, in parallel).

Before finishing, run `procoder format` on this task file via a temp file, confirm `procoder check` shows 0 unformatted, and commit.

## Acceptance criteria

- [x] The cause of each flake is stated with evidence, or said to be not reproduced, with what was tried.
- [x] Fixed causes have no retry or skip, and the tests pass repeatedly under load.

## Evidence

<!-- close-gate:begin sha256=875cbcf9e6d21429ef15695784e8fa99dc77342a0783925489764425caa45015 -->

Head: 367e7fa07e2f3cf7d189363d6794806a74e52bfc
Criteria sha256: 691c95dab1b110fc7fb838738b0651cbefe653dc64dafaeb2f2a021d718603b9

- reviewer: dubtitlerr-reviewer; review_sha ffbfc6d0a743efbdc5f149afa3ded8d871b0f7ec; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261228-flaky-tests/reviewer-ffbfc6d.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52355300330/job/161933092318 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52355300330/job/161933092961 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52355300330/job/161933092809 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/161933426267                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52355311559/job/161933123915 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52355311559/job/161933123974 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52355311559/job/161933124014 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52355311559/job/161933123939 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52355311559/job/161933124037 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52355311559/job/161933123590 |

<!-- close-gate:end -->

## Result

### What changed

- `tests/test_review_server.py`: `test_serve_uses_the_bounded_server` now monkeypatches `review_server._warm_cache_forever` to a no-op, so calling real `serve()` no longer leaves the daemon cache-warm thread running after the test; added `test_server_log_gate_waits_for_the_line_in_progress_then_drops_later_ones` for the shutdown log gate.
- `tests/test_review_sigterm.py`: added deterministic `test_a_write_in_flight_at_sigterm_finishes_its_response`; existing warm-thread test double now accepts the `serve()` kwargs.
- `review_server.py`: `Handler._with_body` keeps the write tracked through `_send`; added per-server `log_line`/`close_logs` gate used by handler logging, refusal logging, cache warm and the stopping watcher; the warm thread takes `log_fn` and a stop event, and `serve()` stops it and closes the log gate after draining.
- `changelog.d/review-server-sigterm-drain.md`: user-visible fix fragment for the SIGTERM abort.

### Evidence

**#343 state-store `JSONDecodeError` — test fault (leaked background log line), fixed.**

- Cause: `tests/test_review_server.py::test_serve_uses_the_bounded_server` called the real `review_server.serve(port=1)`, which started the daemon `_warm_cache_forever` thread. That thread calls `common.log(...)` (`common.py:454` -> `print(..., flush=True)`), emitting `review server: cache warm — 0 episodes in 0s` to stdout and repeating every 30 s (`STEMS_TTL` floor). The test returned without stopping it, so in a later test's `capsys` window the leaked line preceded the JSON. The state_store tests run in-process, not as a subprocess; the captured text was not empty but started with the warm line.
- Reproduction on unmodified code: `REVIEW_STEMS_TTL=0.05 .venv/bin/pytest -p no:xdist -q tests/test_review_server.py::test_serve_uses_the_bounded_server tests/test_state_store_migrate.py` -> `FAILED tests/test_state_store_migrate.py::test_import_skips_an_episode_leased_mid_run_and_continues`, captured `s = 'review server: cache warm — 0 episodes in 0s\n{"already": 0, ...}'`, `json.decoder.JSONDecodeError: Expecting value: line 1 column 1 (char 0)`.
- Probe across the 28 server/thread test files (`probe_plugin` enumerating leftover daemon threads at teardown) found only this test leaked a thread that prints to stdout; after the fix, probing `test_serve_uses_the_bounded_server` shows only the silent `shutdown` watcher thread.
- After the fix, the same reproduction command ran 48 times (12 parallel x 4 rounds) with `REVIEW_STEMS_TTL=0.05`: 48/48 exit 0, 0 failures; no parsing loosened, no retry or skip added.

**#340 SIGTERM write-in-flight — real defect in `review_server.py`, fixed.**

- Cause: reproducing `test_a_write_in_flight_at_sigterm_finishes_its_files` under load (24 parallel pytest processes x 10 rounds) failed 15/240 runs with `Fatal Python error: _enter_buffered_busy: could not acquire lock for <_io.BufferedWriter name='<stdout>'> at interpreter shutdown, possibly due to daemon threads` and `returncode == -6`. `Handler._with_body` called `self.server.end_write()` before `self._send(...)`, so the shutdown drain (`wait_for_writes`) returned as soon as the route finished; the process finalized stdout while the daemon handler thread was still logging the response.
- The same fatal error also showed up in a full-file run of `tests/test_review_sigterm.py` for `test_review_server_as_pid_1_exits_on_sigterm` (rc=-11 there), from the daemon cache-warm / shutdown-watcher logging during interpreter finalization.
- Fix: `_send` now runs before `end_write()` in the same `try`; `BoundedHTTPServer.log_line`/`close_logs` gate all server logging from request/background threads so `serve()` waits for an in-progress line then drops later ones; the warm thread is stoppable and uses `log_fn`; `serve()` sets `warm_stop` and calls `close_logs()` after the write drain.
- Regression test: `test_a_write_in_flight_at_sigterm_finishes_its_response` fails on the old ordering (`assert send_done.exists(), "shutdown did not wait for the in-flight response to finish"`) and passes with the fix.
- After the fix: the four SIGTERM tests (`test_a_write_in_flight_at_sigterm_finishes_its_files`, `test_a_write_in_flight_at_sigterm_finishes_its_response`, `test_review_server_as_pid_1_exits_on_sigterm`, `test_idle_review_server_exits_cleanly_on_sigterm`) ran 128 times under load (16 parallel x 8 rounds): 128/128 exit 0, 0 failures. Earlier combined stress of both flaky files passed 60/60 runs.

**Gate and suite.**

- `procoder format` on this task file via temp file: `already formatted`; `procoder check` on the changed files and task file with venv on `PATH`: `procoder gate: 5 clean, 0 unformatted, 0 unchecked, 0 out of scope, 49 hygiene finding(s) (0 blocking)`.
- `procoder lint`: `0 finding(s) (0 blocking)`.
- `procoder test`: `ok python pass (0 test(s))` (procoder's python leg reports zero tests here); direct repo suite `.venv/bin/pytest -q` ran the full suite to completion: exit 0, 0 FAILED lines.
- Targeted files `.venv/bin/pytest -p no:xdist -q tests/test_review_server.py tests/test_review_sigterm.py tests/test_state_store_migrate.py`: exit 0.

### Escalations

- **Out-of-Owns production edit:** `review_server.py` is not in the task's `Owns:` list. Both reproduced causes are real defects in `review_server.py` (the drain ending before `_send`, and daemon warm/shutdown logging racing interpreter finalization); there is no honest test-only fix that keeps the `returncode == 0` assertion. Flagging for the lead/reviewer to confirm scope; `state_store.py` was not changed.
- **Other silent test-thread leaks (not fixed, not printing):** `tests/test_repair_transport_retry.py` CountingServer threads, `tests/test_settings_api_connections.py` HTTP server threads, `tests/test_wiki_url_guard.py` watch/serve sockets, and the `shutdown` watcher left by `test_serve_from_a_non_main_thread_restores_only_handlers_it_installed` stay alive after their tests but do not write to stdout and are not the #343 leak.
- **Issue access unavailable:** `gh issue view 343/340` returned HTTP 401 (unauthenticated), and `with-secret GH_TOKEN=GITHUB_PAT` failed with missing `/home/xena/.config/bao/seats/seat-coder.role_id`; worked from the task text and reproduced CI failures locally.

### Fix round (critic 6976f81)

- C1: `test_a_write_in_flight_at_sigterm_finishes_its_response` now joins the `_post` thread (5 s), asserts it finished and that its captured exception list is empty before checking `statuses == [200]`.
- C2: `warm_cache`/`_warm_cache_forever` default `log_fn=None` and resolve `log` at call time; pinned by `test_warm_cache_resolves_the_log_sink_at_call_time`.
- C3: `serve()` wraps `sys.stdout`/`sys.stderr` in `_ShutdownStreamGate` and closes it after the drain, so the remaining `review_server`/`review_webhooks`/`review_auth` log calls and `BaseServer.handle_error` tracebacks from background threads are dropped before interpreter finalization; pinned by `test_shutdown_stream_gate_waits_for_an_active_write_then_drops_background_writes`.
- C4: `close_logs()` now no-ops when `_log_lock` is absent (checked on a `__new__` instance in the log-gate test).
- C5: the closer test waits `closer.join(0.05)` before asserting `is_alive()`.
- Re-verified after this round: 128/128 SIGTERM stress runs under load, 36/36 state-store/serve runs with `REVIEW_STEMS_TTL=0.05`, targeted three-file run exit 0, full `.venv/bin/pytest -q` exit 0 with 0 FAILED lines, `procoder lint` 0 findings.

### Narrowing round (critic 56035ae)

- Removed `_ShutdownStreamGate` (the `sys.stdout`/`sys.stderr` replacement) and the per-server log gate entirely; their tests were deleted. Kept the #343 test-leak fix (`test_serve_uses_the_bounded_server` stubs `_warm_cache_forever`) and the #340 `_send`-before-`end_write` fix.
- Interpreter-shutdown crash: `serve()` passes a stop event to `_warm_cache_forever` and bounded-joins the warm and shutdown threads it starts (1 s each) before returning; `__main__` flushes stdout/stderr and calls `os._exit(0)`, so the production script entry does not finalize under daemon threads. No global stream wrapping.
- Residual risk left under #340: handler threads, especially untracked GETs, can still write to stdio during finalization in non-`__main__` invocations, and the bounded join cannot cancel a long cache walk. Not closed here because closing them would either wrap global streams (rejected) or make a long-lived GET hold shutdown.
- Load reproduction after narrowing: 240/240 batches (24 parallel x 10 rounds of the four SIGTERM tests) passed with no fatal -6; 36/36 state-store/serve batches with `REVIEW_STEMS_TTL=0.05`; `_wait_file`'s marker bound was raised 5 s -> 15 s after one 5 s startup-wait timeout under that 24-way load (not a fatal crash). Full `.venv/bin/pytest -q` exit 0 with 0 FAILED; targeted three-file run exit 0; `procoder lint` 0 findings; changelog fragment updated to the narrowed behavior.

## Review

df39235 reviewer @ dubtitlerr-reviewer: PASS, verdict file reviews/20261228-flaky-tests/reviewer-df39235.json
criteria 2/2 met

1. [F1] `review_server.py:2308` — info: review_server.py is outside the task's Owns list; the coder flagged this in the Result escalations for lead sign-off. Reviewer verified the production fix and its regression coverage; lead to confirm the scope expansion at close.

6976f81 critic @ dubtitlerr-critic: REJECT, verdict file reviews/20261228-flaky-tests/critic-6976f81.json
criteria 2/2 met
prior findings: F1 fixed

1. [C1] `tests/test_review_sigterm.py:227` — should-fix: test_a_write_in_flight_at_sigterm_finishes_its_response never joins the daemon _post client thread before assert statuses == [200]. Because the server writes send.done and exits right after sending the HTTP response, proc.communicate(timeout=10) can return before _post executes statuses.append(response.status), flaking with [] == [200] under load; _post also swallows exceptions silently. Call thread.join(timeout=5) and assert not thread.is_alive() before reading statuses.
2. [C2] `review_server.py:2407` — nit: warm_cache(log_fn=log) and _warm_cache_forever(log_fn=log, stop_event=None) (line 2455) bind common.log at definition time; monkeypatching review_server.log and calling warm_cache() prints to real stdout instead of the patch (verified: seen == []). Default to log_fn=None and resolve log at call time.
3. [C3] `review_server.py:2358` — nit: close_logs() only gates Handler.log_message, process_request refusals, _warm_cache_forever, and _watch_stop. Direct common.log calls remain in review_server.py:1185 (handle_redeliver), review_server.py:1520 (DELETE /api/requests/), review_webhooks.py:480,553,586 (reachable if wait_for_writes times out after SHUTDOWN_DRAIN_S), and review_auth.py:321,325,407,488,493 (reachable on untracked GETs that wait_for_writes never waits for). BaseServer.handle_error also prints tracebacks to stderr ungated. Not hit by #340's test path; consider a process-wide shutdown gate on common.log if full finalization safety is wanted.
4. [C4] `review_server.py:2358` — nit: close_logs() accesses self._log_lock directly without the getattr guard that log_line() has for BoundedHTTPServer instances created via **new**, raising AttributeError (verified).
5. [C5] `tests/test_review_server.py:1001` — nit: assert closer.is_alive() runs immediately after closer.start() without waiting briefly (e.g. closer.join(0.05)), so a slow thread start could pass even if close_logs() did not block on _log_lock.

56035ae reviewer @ dubtitlerr-reviewer: PASS, verdict file reviews/20261228-flaky-tests/reviewer-56035ae.json
criteria 2/2 met
prior findings: F1 fixed, C1 fixed, C2 fixed, C3 fixed, C4 fixed, C5 fixed

56035ae critic @ dubtitlerr-critic: REJECT, verdict file reviews/20261228-flaky-tests/critic-56035ae.json
criteria 2/2 met
prior findings: F1 fixed, C1 fixed, C2 fixed, C3 fixed, C4 fixed, C5 fixed

1. [C6] `review_server.py:2599` — should-fix: serve() replaces sys.stdout and sys.stderr with _ShutdownStreamGate and only calls gate.close() in finally (line 2630) without restoring, reusing, or tracking the caller thread. Two verified failures: (1) calling serve() a second time in-process nests _ShutdownStreamGate around the already-closed gate from the first call, silently dropping all background-thread writes (warm cache, handler access/auth/webhook/error logs) for the entire second server run (reproduced: serve1 saw bg log True, serve2 saw bg log False); (2) calling serve() from a non-main thread (supported by test_serve_from_a_non_main_thread_restores_only_handlers_it_installed) leaves sys.stdout/sys.stderr permanently closed to that calling thread too, because _may_write() checks threading.main_thread() instead of the caller (reproduced: post-serve print from the calling thread dropped while returning len 23). Current tests miss both because _Fake has no log_line. Do not naively restore raw sys.stdout/sys.stderr in finally (that re-exposes the raw streams to daemon threads still alive at interpreter exit); reuse/reopen an existing _ShutdownStreamGate instead of nesting (and/or allow the serve() caller thread in _may_write()).
2. [C7] `review_server.py:2344` — nit: _ShutdownStreamGate only overrides write() and flush(); **getattr** forwards writelines() and .buffer directly to self._stream, bypassing _cond, _writing, and _may_write() (reproduced: both writelines and buffer.write wrote to the underlying stream from a background thread after close()). Verified no caller in review_server.py, review_webhooks.py, review_auth.py, common.py, logging.StreamHandler.emit, or traceback.print_exc uses writelines or .buffer, so this is a nit; override writelines (and guard .buffer if needed) if full stream gating is claimed.
3. [C8] `review_server.py:2599` — nit: _ShutdownStreamGate(sys.stdout) wraps None when stdout/stderr is None (e.g. detached process or pythonw). Unlike None (where print() silently no-ops), the wrapper is truthy, so print() calls gate.write() -> None.write() and raises AttributeError (reproduced). Skip wrapping when a stream is None.

ffbfc6d reviewer @ dubtitlerr-reviewer: PASS, verdict file reviews/20261228-flaky-tests/reviewer-ffbfc6d.json
criteria 2/2 met

ffbfc6d critic @ dubtitlerr-critic: PASS, verdict file reviews/20261228-flaky-tests/critic-ffbfc6d.json
criteria 2/2 met
prior findings: F1 fixed, C1 fixed, C2 fixed, C3 confirmed, C4 fixed, C5 fixed, C6 fixed, C7 fixed, C8 fixed

1. [C9] `review_server.py:2545` — nit: In the **main** block, sys.stdout.flush() and sys.stderr.flush() run unguarded before os._exit(0). Previously, when stdout or stderr is None (detached process or pythonw), print() silently no-opped and exit was 0; now None.flush() raises AttributeError and exits 1 (reproduced: rc=1, AttributeError: 'NoneType' object has no attribute 'flush'). Guard with if sys.stdout is not None / if sys.stderr is not None. Docker runs with pipes, so this is a nit (same class as removed C8).
2. [C10] `review_server.py:2535` — info: Residual tradeoff documented in Result: serve() only bounded-joins warm_thread (1.0s) and watch_thread (1.0s if stopping.is_set()), and only **main** calls os._exit(0). Non-**main** callers (including tests/test_review_sigterm.py) still run interpreter finalization, so a daemon thread writing to stdio after serve() returns (untracked GET, handle_error, or warm_cache exceeding 1.0s) can still trigger -6 (verified mechanism: 20/20 -6 on normal exit with daemon stdout spam vs 0/20 with os._exit(0)). Also, a SIGTERM arriving in finally after line 2537 skips joining watch_thread. Accepted after rejecting global stream wrapping; 64/64 SIGTERM stress runs passed at ffbfc6d0.
