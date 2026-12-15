# fix(tests): make test_a_send_failure_after_the_body_reached_the_server_is_not_resent deterministic (#115)

Status: open
Created: 2026-12-14
Type: code
Assigned: coder@cmd-deepseek (code-coder3)
Reason: you found it flaking on the Qwen context task (received == 0 in two full runs).
Issue: XenaRathon/DubTitlerr#115
Owns: tests/test_repair_transport_retry.py, .procoder/todo/20261214-flaky-send-failure-test.md (Result only)
Checkout: /home/xena/work/code/DubTitlerr-flaky115, branch `fix/flaky-send-failure-test`, from origin/main c9968ef

## Description

Find the race: the loopback handler thread versus the assertion or the server shutdown. Make the test wait on a real signal, a `threading.Event` set by the handler or a join, never a sleep, and keep what it asserts unchanged.

If the race is in production code (`repair_http` or its transport) rather than in the test, stop and escalate: that's outside Owns.

**Prove it:**
1. Reproduce the flake before the fix. Run the test in a loop (for example `pytest --count` if available, or a shell loop of 200 runs), and under CPU load (for example `stress` or parallel loops), and paste the failure rate.
2. After the fix, paste 0 failures over the same loop.

## Acceptance criteria

- [ ] The race is identified (file:line), and the flake is reproduced before the fix with a failure rate pasted.
- [ ] The test waits on a real synchronisation, not a sleep, and what it asserts is unchanged; 0 failures over the same loop after the fix (pasted).
- [ ] Full suite and gate pass (pasted); `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

## Result
