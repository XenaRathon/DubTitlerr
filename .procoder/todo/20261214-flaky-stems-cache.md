# fix(tests): test_known_stems_only_finds_episodes_under_the_configured_roots reads a stale cache (#120)

Status: closed 2026-12-15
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

- [x] Polluter identified and the flake reproduced (failure rate pasted); root cause stated (test isolation vs production cache keying, with file:line).
- [x] Fix at the right layer (production keying with a test if the cache ignores roots; else a fixture reset); 0 failures over the loop (pasted).
- [x] Full suite and gate pass (pasted); `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

<!-- close-gate:begin sha256=e317f60c58bb3c116727f9e1e54e7217c0c87cfe0f4b65019272e30d64c71737 -->

Head: 559cb38e774ef22c8159110e8fcfa281267c5a0d
Criteria sha256: e5a2cb24109a6ca9562dbb0f06ccbc36783ac9a56443b2da1ca892317ad040c9

- reviewer: code-reviewer3; review_sha 00df9cd39c26a206946ad6c4e23a49dafb6b09e7; verdict PASS; file /home/xena/work/code/.team/reviews/20261214-flaky-stems-cache/reviewer-00df9cd.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info
- critic: critic; review_sha 9e16ef484093b35eb2d632f84835d271feb960bd; verdict PASS; file /home/xena/work/code/.team/reviews/20261214-flaky-stems-cache/critic-9e16ef4.json; findings: 0 blocker, 0 should-fix, 0 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49454183722/job/152234905205 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49454183722/job/152234904948 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49454183722/job/152234905401 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/152235121815                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49454191791/job/152234926308 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49454191791/job/152234925778 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49454191791/job/152234926246 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49454191791/job/152234926177 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49454191791/job/152234926409 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49454191791/job/152234926338 |

<!-- close-gate:end -->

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

### Round 2 (code-coder, 2026-12-15)

Reviewer N1: `_stems_cache_key` also keys on `common.MEDIA_ROOT` and `common.OUTPUT_ROOT` (`review_server.py:318`), but only the `ROOTS` change was tested. Added one test per field; each is proven by mutation (drop that field from the key, the test fails).

**What changed:** `tests/test_review_server.py` only — two tests after the existing `ROOTS` test. No production change; `review_server.py` is back to HEAD's key.

- `test_changing_output_root_does_not_serve_stems_from_the_previous_walk` — `MEDIA_ROOT` fixed, `ROOTS` under it; the first `known_stems()` walks `out1` via `common.out_path(root)`, then `OUTPUT_ROOT` changes to `out2` and the second call must return `out2`'s stem, not the cached `out1` one.
- `test_changing_media_root_does_not_serve_stems_from_the_previous_walk` — `OUTPUT_ROOT` fixed and `ROOTS` under both roots; a mirrored stem is mapped back through `MEDIA_ROOT`, so changing it must re-walk (outer path → inner path variant).

**Mutation proof** (each dropped field fails its test, field then restored):

- dropped `common.OUTPUT_ROOT`: `assert ['.../media/show/a'] == ['.../media/show/b']` → FAILED (cached `a` served).
- dropped `common.MEDIA_ROOT`: `assert ['.../lib/anime/show/a'] == ['.../lib/anime/show/b']` → FAILED (cached `a` served).
- restored the full key: both tests pass (`..`).

**Evidence:**

- New tests: `2 passed`; `tests/test_review_server.py` with `.venv/bin` first on PATH: `122 passed`.
- Full suite (`PATH="$PWD/.venv/bin:$PATH" python -m pytest`): JUnit `<testsuite errors="0" failures="0" skipped="0" tests="5416" time="310.686">` (5414 + the 2 new; round 1 was 5414).
- `ruff check tests/test_review_server.py` → `All checks passed!`.
- Gate (`PATH="$PWD/.venv/bin:$PATH" procoder check tests/test_review_server.py .procoder/todo/20261214-flaky-stems-cache.md`): `procoder gate: 2 clean, 0 unformatted, 0 unchecked, 0 out of scope, 39 hygiene finding(s) (0 blocking)` (the test leg needs the venv on PATH, as in round 1; without it, the ambient interpreter has no `pysubs2`).
- `git diff --stat origin/main...HEAD` lists only `tests/test_review_server.py` and this task file.

**Pre-existing, reported not fixed (out of Owns):** `pytest tests/test_review*.py` (shell glob) fails `test_an_unset_token_is_generated_persisted_0600_and_required`, because the locale glob order runs `test_review_server_http.py` before `test_review_server.py`, and `test_review_server_http.py:127` calls `resolve_token()` without resetting `review_server._GENERATED`; the global then short-circuits persistence in the next test. Under pytest's own collection order (`test_review_server.py` before `_http`) and in the full suite it passes. `tests/test_review_server_http.py` is outside this task's Owns.

## Review

b1fa7d5 reviewer @ code-reviewer4: PASS, verdict file reviews/20261214-flaky-stems-cache/reviewer-b1fa7d5.json

Checked: HEAD is b1fa7d5 (matches REVIEW_SHA). `known_stems` walks `ROOTS` and `common.out_path(root)` (`review_server.py:334-358`); `_stems_cache_key` (`review_server.py:316-318`) covers `tuple(ROOTS)`, `common.MEDIA_ROOT` and `common.OUTPUT_ROOT`, and `_StemsCache` keeps the 3-tuple shape plus `.key`, so `review_status._extract_stems`, `_next_warm_delay` and the 3-item unpacking keep working. The TTL check (`now < cache[0]`) and `_stems_ttl` are unchanged; the new test at `tests/test_review_server.py:327-343` changes `ROOTS` and exercises the key miss. All callers of `_STEMS_CACHE` in the repo tolerate the subclass; the polluter path (`tests/test_review_apply_role.py:17` -> `/api/apply` -> `_resolve` -> `known_stems`) now misses on key mismatch.

- **N1 [nit] `tests/test_review_server.py:327-343` only changes `ROOTS`; `_stems_cache_key` also keys on `common.MEDIA_ROOT` and `common.OUTPUT_ROOT` (`review_server.py:318`), and no test changes either, so dropping those fields from the key would stay green. Add a mirror-config case (monkeypatch `common.OUTPUT_ROOT`/`MEDIA_ROOT`, call `known_stems()` twice) to pin the whole key.**

9e16ef4 critic @ critic: PASS, verdict file reviews/20261214-flaky-stems-cache/critic-9e16ef4.json

Checked: HEAD is 9e16ef4 (matches REVIEW_SHA); the criteria hash matches. `git diff --stat origin/main...HEAD` lists `review_server.py`, `tests/test_review_server.py` and this task file. `tests/test_review_server.py` → `122 passed`.

- **Root cause confirmed in production.** On origin/main, the polluter followed by the target (`test_review_apply_role.py::test_a_user_can_post_apply`, then `test_known_stems_only_finds_episodes_under_the_configured_roots`) fails deterministically (`1 failed, 1 passed`). At HEAD the same pair gives 0 failures in 20 runs.
- **The key covers everything the walk reads.** The walk reads `ROOTS`, plus `common.out_path` (`common.py:405-410`, which uses only `MEDIA_ROOT` and `OUTPUT_ROOT`) and the mirror mapping, which uses the same two; `CONF_SUFFIX` is a constant. So `(tuple(ROOTS), MEDIA_ROOT, OUTPUT_ROOT)` is complete.
- **The key swaps atomically.** It lives on the cached tuple itself (`_StemsCache`), so it is assigned in one step with the list. Readers that index the cache (`review_server.py:1127`, `_next_warm_delay`) still get a tuple.
- **N1 is fixed, and each field is mutation-proven.** I dropped each key field in turn in a scratch copy, and each mutation fails exactly one of the three tests (`1 failed, 2 passed` each time). All three new tests fail against origin/main's `review_server.py` (`3 failed`).
- [info] I1: a cache seeded as a plain tuple, with no key, is still served regardless of roots (`getattr(..., "key", key)`). Only tests seed it that way, and production always writes a `_StemsCache`, so this keeps the existing seeded tests working without reopening the bug.

00df9cd reviewer @ code-reviewer3: PASS, verdict file reviews/20261214-flaky-stems-cache/reviewer-00df9cd.json

Checked: HEAD is 00df9cd (matches REVIEW_SHA); criteria hash matches; `git diff --stat origin/main...HEAD` lists only `review_server.py`, `tests/test_review_server.py` and this task file, and since b1fa7d5 only the two new tests plus the task file changed. The two new tests pass on HEAD. In a scratch copy I dropped `common.OUTPUT_ROOT` from `_stems_cache_key` and the output-root test failed with the cached `a` instead of `b`; restoring the key and dropping `common.MEDIA_ROOT` made the media-root test fail the same way. Both are sound. Full suite with `.venv/bin` first on `PATH`: `5416 passed in 294.99s`.
