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

1. What changed
- `review_server.py`: `_STEMS_CACHE` now carries the roots/config key that produced it (`_StemsCache`, a 3-tuple subclass keeping the existing `(expiry, stems, filled_at)` unpack and snapshot shape); `_stems_cache_key()` keys on `(tuple(ROOTS), common.MEDIA_ROOT, common.OUTPUT_ROOT)`; `known_stems()` only returns the cache when the key still matches.
- `tests/test_review_server.py`: added `test_changing_roots_does_not_serve_stems_from_the_previous_walk`, which failed before the fix (`first/a` served after `ROOTS` changed to `second`) and passes after.

2. Polluter and root cause
- Polluter: `tests/test_review_apply_role.py:9-17` (`test_a_user_can_post_apply`, line 17) calls `rs.route("POST", "/api/apply", {"stem": "no-such-stem"}, ...)` with no `ROOTS`/`_STEMS_CACHE` isolation. The route reaches `handle_apply` -> `_resolve` -> `known_stems()`, which fills `_STEMS_CACHE` with `[]` for the default nonexistent root and a 30s TTL.
- Root cause is production cache keying, not just test isolation: `review_server.py` `known_stems()` returned `_STEMS_CACHE` whenever it was unexpired without checking `ROOTS` (or the output/mirror config the walk depends on), so a roots change at runtime would serve stale stems until the TTL expired (and the stale default-root entry leaked into `tests/test_review_server.py:310-324`, which changes `ROOTS` and calls `known_stems()`).
- Reproduction: running the polluter then the target (`pytest -q tests/test_review_apply_role.py::test_a_user_can_post_apply tests/test_review_server.py::test_known_stems_only_finds_episodes_under_the_configured_roots`) failed `50 failures / 50 runs in 17.9s` before the fix: the target saw `[]` instead of `[inside/a]`.

3. Evidence
- Regression test before fix: `test_changing_roots_does_not_serve_stems_from_the_previous_walk` failed with `['.../first/a'] == ['.../second/b']` (1 failed in 0.23s).
- Pair loop after fix: `0 failures / 50 runs in 9.9s`.
- Targeted review tests after fix: `132 passed in 0.33s`; `ruff check review_server.py tests/test_review_server.py` → `All checks passed!`.
- Full suite: `PATH="$PWD/.venv/bin:$PATH" python -m pytest` → `5414 passed in 329.90s (0:05:29)`.
- Gate: `procoder check review_server.py tests/test_review_server.py .procoder/todo/20261214-flaky-stems-cache.md` → `procoder gate: 3 clean, 0 unformatted, 0 unchecked, 0 out of scope, 45 hygiene finding(s) (0 blocking)`.
- Diff scope: `git diff --stat origin/main...HEAD` lists only `review_server.py`, `tests/test_review_server.py`, and `.procoder/todo/20261214-flaky-stems-cache.md`.

4. Escalations
- None. No shared fixture was added: the polluting test is outside Owns and the production cache key fix removes the cross-roots leak; a seeded plain tuple in older tests remains usable as-is.
