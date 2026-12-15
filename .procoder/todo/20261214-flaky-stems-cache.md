# fix(tests): test_known_stems_only_finds_episodes_under_the_configured_roots reads a stale cache (#120)

Status: open
Created: 2026-12-14
Type: code
Assigned: coder@cmd-deepseek (code-coder3)
Reason: you found it in full runs on the Qwen task.
Issue: XenaRathon/DubTitlerr#120
Owns: tests/test_review_server.py, tests/conftest.py (only if a shared fixture is the right home), review_server.py (only the _STEMS_CACHE keying, and only if the cache is wrong in production too; then say so), .procoder/todo/20261214-flaky-stems-cache.md (Result only)
Checkout: /home/xena/work/code/DubTitlerr-flaky120, branch `fix/flaky-stems-cache`, from origin/main 28c9f31

## Description

1. **Find the polluting test.** Run the suite in the failing order, or bisect with `pytest -p no:randomly` and `--lf`, to find which earlier test fills `review_server._STEMS_CACHE`. Paste the reproduction and its failure rate.
2. **Decide where the bug is.**
   - If the cache key ignores the configured roots, that's a production bug too: a roots change at runtime would serve stale stems. Then fix the keying in `review_server.py` and test it.
   - Otherwise reset the cache in a fixture.
3. **Prove it:** 0 failures over a loop of the reproduction (50 runs or more), then the full suite and the gate.

## Acceptance criteria

- [ ] Polluter identified and the flake reproduced (failure rate pasted); root cause stated (test isolation vs production cache keying, with file:line).
- [ ] Fix at the right layer (production keying with a test if the cache ignores roots; else a fixture reset); 0 failures over the loop (pasted).
- [ ] Full suite and gate pass (pasted); `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

## Result
