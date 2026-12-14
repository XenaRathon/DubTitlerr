# fix(generate): a plain fix message when the GPU has no int8 cuBLAS path (Verbatim V4)

Status: closed 2026-12-14
Created: 2026-12-14
Type: code
Assigned: coder@claude sonnet (code-coder3)
Reason: warm on generate.py from task 4 (run-status-healthz, merged as PR #75); small fix.
Owns: generate.py (the error path at ~line 1255-1266 and the COMPUTE_TYPE comment at ~line 28 only), THIRD_PARTY_NOTICES (if code is copied), tests/test_generate_cublas_hint.py (new), gen_loop.sh (generate.py exit-code handling only, fix round 1), tests/test_gen_loop_*.py (additions only, fix round 1), .procoder/todo/20261214-cublas-hint.md (Result only)
Checkout: /home/xena/work/code/DubTitlerr-cublas, branch `fix/cublas-int8-hint`, from origin/main 5ece7e3

## Description

The default `COMPUTE_TYPE` is `int8` (`generate.py:108`). Newer cards (Blackwell, sm_120; #38 mentions one) crash in ctranslate2 with a cuBLAS error that has no int8 path. Today that RuntimeError hits the GPU branch at `generate.py:~1258-1266`: it logs, then `sys.exit(3)`. The loop relauncher restarts it and it crashes again on every episode, with no hint of the fix.

1. Before the GPU branch exits, detect the int8 cuBLAS failure. Match the message of the ctranslate2 RuntimeError (look up the real message in Verbatim `backend/app/pipeline/transcribe.py:33-48` and the ctranslate2 docs; record both sources in Result). When the active `COMPUTE` is `int8`, log one plain line: "This GPU has no int8 path. Set COMPUTE_TYPE=float16 (or int8_float16) in Settings and restart."
2. Decide whether to stop the endless restart. **Recommendation:** for this one error, exit with a distinct code that `gen_loop.sh` treats as "configuration error: stop relaunching and report". That changes `gen_loop.sh`, which is outside Owns, so put it in Result as an escalation; the lead decides it.
3. If any Verbatim code is copied, keep its MIT notice (`Copyright (c) 2026 wastedpadre` plus the permission text) in `THIRD_PARTY_NOTICES`.

Tests: the matching message with COMPUTE=int8 logs the hint; the same message with float16 doesn't; an unrelated RuntimeError (OOM) takes today's path unchanged.

### Fix round 1 (lead, 2026-12-14, after the first Result)

Your escalation 1 is worse than endless restarts. A GPU `RuntimeError` keeps the episode's `.dubtitles.fail` marker (`generate.py:~1258-1266`), and that marker means the episode is never tried again (`generate.py:1200`, "poison marker wins"). `gen_loop.sh` (~lines 412-430) re-runs a show while new `.fail` files appear (up to 40 passes), so a card with no int8 path marks every episode of every show failed, one at a time. Once the user sets `float16`, those episodes stay marked until someone clears them by hand.

1. In `generate.py`, when the cuBLAS-int8 hint applies: remove the current episode's `.dubtitles.fail` marker (the same way the non-GPU path at ~line 1291 does), log the hint, and exit with **78** (configuration error, as `mux.py` uses). Name the code as a constant. Other GPU errors keep exit 3 and their marker.
2. In `gen_loop.sh`, at both `generate.py` call sites (the request path ~line 293 and the sweep ~line 418): on `rc=78`, log one line ("GENERATE stopped: GPU configuration error, see the hint above; fix COMPUTE_TYPE in Settings"), and stop starting more shows and requests for this pass. The pass then ends as usual (heartbeat `last_sweep_end`, status idle, idle wait), so the next pass tries again after `RESCAN_INTERVAL`, picking up a fixed setting. A queued request that hit 78 goes back to the queue, not to failed; reuse how the request path already requeues, and say in Result how you did it.
3. **Tests:**
   - `generate.py`: exit 78 with no `.fail` left behind for the int8 cuBLAS case; exit 3 with the marker kept for other GPU errors.
   - `gen_loop.sh`, driven like `tests/test_gen_loop_library_sweep.py`: with a stub `generate.py` that exits 78, the second show is never started, no `.fail` is created, and the pass still writes `last_sweep_end`. Do the same for the request path.
   - Show each new test failing without the fix.

Append a "Round 2" part to `## Result`.

### Fix round 2 (lead, 2026-12-14, after critic REJECT at b0701a5)

- **K1 (fix):** the hint recommends **float16 only**. Drop "(or int8_float16)" from `CUBLAS_INT8_HINT`, the `COMPUTE_TYPE` docstring (`generate.py:28-29`) and the tests. int8_float16 is what ctranslate2 advertises on these cards before the first matmul dies, and your own matcher fires for it. The "(or int8_float16)" was the lead's wording in this task; it was wrong.
- **K2 (fix):** treat `COMPUTE_TYPE=auto` like an int8 type for the hint and exit 78. It can resolve to int8_float16 on such a card, and the hint (set float16) is right for it too. `default` stays as it is. Add test cases for `auto`.

Append a "Round 4" part to `## Result`.

### House rules

- **Checkout:** the git worktree named in the task, created by the lead from `origin/main` at the commit named there, with `.venv` and `web/node_modules` linked. Commit only on that branch; never push, rebase or switch branches.
- **Commits:** Conventional Commit messages (`feat(...)`, `fix(...)`, `chore(...)`, `docs(...)`, `test(...)`). No `Co-Authored-By` or other AI-attribution trailer, because the repo's procoder gate blocks them.
- **Task file:** write only under `## Result`. Leave the criteria boxes and the close-time section to the lead.
- **Gate before Result:** `procoder check` on your changed files reports 0 BLOCKING; `python -m pytest -q` passes with the worktree's `.venv/bin` first on PATH. For web changes also run, in `web/`: `npx prettier --check <changed files> && npm run check && npm test && npm run build`. Paste each command and its outcome.
- **Bug fixes** land with a test that fails without the fix (show the failing run).
- **Visible defaults:** when code falls back to a default, it logs or reports that it did.
- **No locking:** AGENTS.md:12 — nothing locks across workers. Don't add flock/fcntl/O_EXCL; use rename atomicity and tmp+replace.
- **Docs freeze:** README, `docs/wiki/`, `docs/IMPROVEMENTS.md` and CHANGELOG are out of scope unless the task says otherwise; they go in the 0.4.0 release docs pass.
- **Public repo:** write nothing private in the task file (no secrets, host credentials or personal data).
- **Outside Owns:** anything you notice outside `Owns:` goes in Result as an escalation; don't fix it.

## Acceptance criteria

- [x] The int8 cuBLAS failure logs the plain fix line when COMPUTE is int8, and only then (tests).
- [x] Other RuntimeErrors behave exactly as before (test).
- [x] Any copied Verbatim code carries its MIT notice.
- [x] Gate and suites pass; `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

<!-- close-gate:begin sha256=320f4f91a0cda37e2c0847157f718ac34c1761f660c211b49e5be79f9b216a80 -->

Head: fb2ce7c9b0e07701593f43655bd7e349843c0f6f
Criteria sha256: 5959515169776aa434e1bfff7d8c816f33c95b3050a18f98e8bb5d47ce2aaea4

- reviewer: code-reviewer; review_sha e6dd5566f8235b9ea084050ac76eb2cfca4c29d7; verdict PASS; file /home/xena/work/code/.team/reviews/20261214-cublas-hint/reviewer-e6dd556.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info
- critic: critic; review_sha 4412907de0f8decb67dc0016d0901941fb7097a9; verdict PASS; file /home/xena/work/code/.team/reviews/20261214-cublas-hint/critic-4412907.json; findings: 0 blocker, 0 should-fix, 0 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check       | Conclusion | URL                                                                                |
| ----------- | ---------- | ---------------------------------------------------------------------------------- |
| lint        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49388682716/job/152006597199 |
| osv-scan    | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49388682716/job/152006597168 |
| review-ui   | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49388682716/job/152006596405 |
| test (3.11) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49388682716/job/152006596902 |
| test (3.13) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49388682716/job/152006596958 |

<!-- close-gate:end -->

## Result

**Outcome:** when a GPU whose cuBLAS has no int8 path crashes ctranslate2, `generate.py` now logs one plain fix line before it exits, only for an int8 compute type. Everything else is as before, including the exit code (3). Branch `fix/cublas-int8-hint`, commit `fix(generate): say how to fix a GPU with no int8 cuBLAS path`; nothing pushed.

### What changed

- `generate.py`:
  - New `cublas_int8_hint(exc, compute)` and the constant `CUBLAS_INT8_HINT`. It returns the hint when `"CUBLAS"` is in the upper-cased message and `"int8"` is in the lower-cased compute type, else `None`.
  - In the GPU branch of `main()` (a `RuntimeError` from `process`), after the existing "CUDA/GPU error ... exiting" line and before `sys.exit(3)`, it logs `  This GPU has no int8 path. Set COMPUTE_TYPE=float16 (or int8_float16) in Settings and restart.` when the hint applies. The branch and the exit code are untouched.
  - The `COMPUTE_TYPE` comment in the module docstring (line 28) now names float16 or int8_float16 for cards with no int8 cuBLAS path.
- `tests/test_generate_cublas_hint.py` (new, 11 test cases, driving the real `main()` with a failing `process`): the cuBLAS message with each of `int8`, `int8_float16`, `int8_float32`, `int8_bfloat16` logs the hint exactly once and exits 3; the same message with `float16`, `float32`, `bfloat16`, `default` logs no hint and takes today's path; an out-of-memory `RuntimeError` with `int8` logs the existing line, no hint, exit 3; a lower-case spelling still matches; a `ValueError` that mentions cuBLAS neither hints nor exits (the existing C15 rule that only the exception type decides a GPU error).

### Sources for the message (the task asks for both)

1. **Verbatim `backend/app/pipeline/transcribe.py` at commit `52a72a4`** (read with `gh api repos/wastedpadre/verbatim/contents/backend/app/pipeline/transcribe.py?ref=52a72a4`). Its `_explain_cuda` rewrites a failure when `"CUBLAS" in str(exc).upper()` and `"int8" in config.COMPUTE_TYPE`, and its comment says ctranslate2 lists int8 types as supported on Blackwell, "then the first matmul dies", with no cheap way to preflight. Verified.
2. **ctranslate2 docs** (`ctx7 docs /opennmt/ctranslate2`, `docs/quantization.md`): documents int8 support as "NVIDIA GPU with Compute Capability >= 7.0 or 6.1", which is why the library reports int8 as available. The docs I got do not quote the cuBLAS error text. The text `cuBLAS failed with status CUBLAS_STATUS_NOT_SUPPORTED` in my tests is from memory of ctranslate2's own error message and bug reports and is **unverified** against a real Blackwell card. The match only needs `CUBLAS` in the message, as Verbatim's does, so it holds for any cuBLAS status name.

### Criteria, with evidence (verified)

- **Hint when int8, only then:** the first two test groups above.
- **Other RuntimeErrors unchanged:** `test_an_unrelated_runtime_error_takes_todays_path_unchanged` (exact existing log line, exit 3, no hint) and the float-type group (existing line, exit 3).
- **Copied Verbatim code carries its MIT notice:** no Verbatim code is copied (the idea and the matching condition are described in my own words, and the docstring cites Verbatim, MIT, © 2026 wastedpadre), so there is no `THIRD_PARTY_NOTICES` to change; the repo has no such file. If the lead counts the one-line condition as copied, the notice file would need creating, outside what the repo has today.
- **Fails without the fix:** with `generate.py` restored from origin/main (`git checkout origin/main -- generate.py`, then back), `tests/test_generate_cublas_hint.py` gives `5 failed, 6 passed`: the four int8 compute types of the first test and the case-insensitive one fail on `assert out.count(HINT) == 1` (`0 == 1`). The six passing ones are the unchanged-behaviour tests, which should pass on both.
- **Gate and suites:** `ruff check .` → `All checks passed!`; `ruff format --check` clean on both files; `python -m pytest -p no:cacheprovider -o addopts=""` (`.venv/bin` first on PATH) → `5198 passed in 276.64s`; `procoder check --paths-from <git diff --name-only origin/main...HEAD>` → `procoder gate: 3 clean, 0 unformatted, 0 unchecked, 0 out of scope, 17 hygiene finding(s) (0 blocking)`; `git diff --name-only origin/main...HEAD` lists `generate.py`, the new test file and this task file only.

### Escalations

1. **Stopping the endless restart (task point 2, the lead decides).** Today the loop relaunches `generate.py` after exit 3 and the same card crashes on the next episode, forever; the hint is logged on every restart but nothing stops it. The recommendation stands: exit with a distinct code for this one error (for example 78, the "configuration error" code `mux.py` already uses for bad backup settings), and have `gen_loop.sh` treat it as "stop relaunching and report". `gen_loop.sh`'s crash-resume loop and `container_run.sh` are outside Owns, and I did not look at how the relauncher reads exit codes beyond `gen_loop.sh` treating any nonzero as a crash, so the change needs checking there. The test file pins exit 3 for now (`assert code == 3  # ... a distinct code is for the lead to decide`); it changes in one line if the lead picks another code.
2. **The hint names "Settings".** Whether `COMPUTE_TYPE` is editable in the web Settings page I did not check (the task text says it is; I wrote the line as given).

## Round 2 (fix round 1: no poison marker, exit 78, stop the pass)

**Outcome:** the int8 cuBLAS failure now removes the episode's `.dubtitles.fail` marker, logs the hint and exits 78 (`EXIT_GPU_CONFIG`). `gen_loop.sh` stops starting shows and requests for the rest of that pass on rc 78, puts a queued request back in the queue, and ends the pass as usual. Other GPU errors still exit 3 and keep their marker. Same branch, nothing pushed.

### What changed

- `generate.py`: the named constant `EXIT_GPU_CONFIG = 78`. In the GPU branch, when `cublas_int8_hint` applies: remove `<stem>.dubtitles.fail` (same `os.remove` pattern as the non-GPU path), log the hint, `sys.exit(78)`. Otherwise the existing line and `sys.exit(3)` with the marker kept.
- `gen_loop.sh` (exit-code handling only): a per-pass flag `_gpu_config_stop` (reset at the top of each pass).
  - At both `generate.py` call sites (request path and sweep), on `rc=78`: log `GENERATE stopped: GPU configuration error, see the hint above; fix COMPUTE_TYPE in Settings`, set the flag, and leave the crash-resume loop (so no "stalled" or "crashed" lines and no re-run).
  - The flag is checked at the top of `drain_requests` (no further requests), at the top of each show of the sweep (no further shows, including after a 78 on a request earlier in the same pass) and in the idle-wait request poll (so the idle wait does not re-run the request every minute).
  - **Requeue:** after the request's generate loop, a flagged request goes through the same call a soft stop uses, `review_requests.py requeue "$req_path"`, then breaks the drain; it is never `finish ... fail`. Log line: `gen_loop: request <path> goes back to the queue`.
  - The pass then ends as before: `last_sweep_end` heartbeat, status idle, `SWEEP COMPLETE`, idle wait of `RESCAN_INTERVAL`; the next pass resets the flag, so a fixed `COMPUTE_TYPE` is picked up.
- `tests/test_generate_cublas_hint.py`: the int8 cases now expect exit 78; new `test_the_int8_cublas_case_exits_78_and_leaves_no_fail_marker` and `test_other_gpu_errors_exit_3_and_keep_the_marker` (OOM with int8 and the cuBLAS message with float16 both exit 3 and keep a marker the stub `process` created).
- `tests/test_gen_loop_gpu_config.py` (new, driven like the library-sweep tests, with a stub `generate.py` that exits `RC`, default 78): a sweep with three shows starts only the first, creates no `.fail`, and `heartbeat.json` has `last_sweep_end` (a second pass after `RESCAN_INTERVAL` tries the first show again, which is the "next pass picks up a fixed setting" behaviour); a queued request that gets 78 stays `pending` in the queue (not failed), the sweep's show never starts, `last_sweep_end` is written; guards: rc 3 still moves on to the next show, and a request failing with rc 3 is still finished as failed.

### Evidence (verified)

- **New tests fail without the fix:** with this round's `gen_loop.sh` and `generate.py` changes reverted (`git apply -R`, re-applied after), `tests/test_gen_loop_gpu_config.py tests/test_generate_cublas_hint.py` give `8 failed, 9 passed`: the two loop tests (sweep and request) and the six generate tests expecting 78 or no marker. With the fix: all 17 pass.
- **A bug the request test caught in my first version:** after a request got 78, the same pass still started the first sweep show (`['Frieren|S01E01', 'Alpha|']`). Fixed by checking the flag at the top of each sweep show.
- `ruff check .` → `All checks passed!`; `ruff format --check` clean on the changed Python files; `sh -n gen_loop.sh` OK.
- `python -m pytest -p no:cacheprovider -o addopts=""` (`.venv/bin` first on PATH) → `5204 passed in 280.62s`. An earlier full run showed 2 failures from my new marker tests: `tests/test_generate.py` installs a `WhisperModel` guard that fires if the module's `WhisperModel` is not patched; the tests passed alone. I patched it in the new helper and the full run is green.
- `procoder check --paths-from <git diff --name-only origin/main...HEAD>` → `procoder gate: 4 clean, 1 unformatted, 0 unchecked, 0 out of scope, 25 hygiene finding(s) (0 blocking)`. The unformatted file is `gen_loop.sh`, and the formatter diffs are only old lines I did not touch (161 to 162, 244 to 247).
- `git diff --name-only origin/main...HEAD` lists only Owns files.

### Notes

1. **A request that always hits 78 is retried every pass.** It stays at the front of the queue, so each pass (`RESCAN_INTERVAL`, default 6 h) loads the model, fails on the first episode and stops; sweeps are held back for as long as the setting is wrong, which is the intent ("stop and report"), but the user sees no Runs-page message beyond the log line.
2. **The idle-wait skip is mine, beyond the written spec:** without it the idle wait would re-run the pending request every `REQUEST_POLL_INTERVAL` seconds with the same result.
3. **Other `.fail` markers from before this fix remain:** episodes already marked failed by the old behaviour on an int8-less card still need clearing by hand; I did not touch them (outside Owns, and deletion needs a look at the target).

## Round 3 (reviewer F1: a request drained mid-sweep that hits 78)

**Outcome:** F1 is fixed. A request drained by the per-show `drain_requests` inside the sweep that hits 78 now stops the pass before the show that was next. Same branch, nothing pushed.

### What changed

- `gen_loop.sh`: one line pair after the per-show `drain_requests` in the sweep loop: `[ "$_gpu_config_stop" -eq 0 ] || break`, with a comment. The check at the top of the iteration stays (it covers a 78 from the pass-start drain or from the previous show). The break lands in the same place as the other 78 exits, so the pass ends as usual (`last_sweep_end`, idle, idle wait), and the request was already requeued by `drain_requests`.
- `tests/test_gen_loop_gpu_config.py`: new `test_a_request_that_arrives_mid_sweep_and_hits_78_stops_the_show_that_was_next` (the stub generate queues a request while the first show runs, so the per-show drain finds it; the request then gets 78).

### Evidence (verified)

- **Test fails without the fix:** with the `gen_loop.sh` change reverted (`git apply -R`, re-applied after): `1 failed, 4 passed`, `['Alpha|', 'Frieren|S01E01', 'Beta|'] == ['Alpha|', 'Frieren|S01E01', 'Frieren|S01E01']` (Beta started after the request's 78). With the fix: `5 passed`. My first draft of the test asserted only the first two calls and passed without the fix; I tightened it to the full call order, which pins "Beta never starts" and "pass 2 opens with the requeued request".
- The request stays `pending` and no `.dubtitles.fail` exists (asserted in the test).
- `ruff check .` → `All checks passed!`; `ruff format` clean.
- `python -m pytest -p no:cacheprovider -o addopts=""` (`.venv/bin` first on PATH) → `5205 passed in 311.46s`.
- `procoder check --paths-from <git diff --name-only origin/main...HEAD>` → `procoder gate: 4 clean, 1 unformatted, 0 unchecked, 0 out of scope, 28 hygiene finding(s) (0 blocking)` (the only unformatted file is `gen_loop.sh`, on old lines 161 to 162 and 244 to 247, unchanged from round 2).

## Round 4 (critic K1 and K2)

**Outcome:** the hint now recommends float16 only, and `COMPUTE_TYPE=auto` gets the hint and exit 78 like an int8 type. `default` is unchanged. Same branch, nothing pushed.

### What changed

- `generate.py`: `CUBLAS_INT8_HINT` is now `This GPU has no int8 path. Set COMPUTE_TYPE=float16 in Settings and restart.`; the `COMPUTE_TYPE` docstring (lines 28 to 29) says to use float16 on such a card and that int8 types and auto log a hint and exit 78; new helper `_is_int8ish(compute)` (an `int8` substring, or `auto`, case-insensitive) used by `cublas_int8_hint`, so the exit-78 and marker-removal branch covers `auto` too.
- `tests/test_generate_cublas_hint.py`: the expected hint text drops "(or int8_float16)"; the int8 cases add `auto` and `AUTO`; the exit-78 and no-marker test runs for `int8` and `auto`; `default` stays in the no-hint float group.

### Evidence (verified)

- **Fail without the fix:** with `generate.py` reverted to the previous commit: `8 failed, 7 passed` in `tests/test_generate_cublas_hint.py` (the hint text no longer matched in the six int8/auto cases and the case-insensitive one, plus the exit-78 test on `auto`). With the fix all pass.
- `grep int8_float16` in `generate.py` and the test file now finds only the `_is_int8ish` docstring and the parametrized compute type that must still trigger the hint, not the advice text.
- `ruff check .` → `All checks passed!`; `ruff format` clean.
- `python -m pytest -p no:cacheprovider -o addopts=""` (`.venv/bin` first on PATH) → `5207 passed in 292.07s`.
- `procoder check --paths-from <git diff --name-only origin/main...HEAD>` → `procoder gate: 4 clean, 1 unformatted, 0 unchecked, 0 out of scope, 30 hygiene finding(s) (0 blocking)`.

## Review

f450b3a reviewer @ code-reviewer: REJECT, verdict file reviews/20261214-cublas-hint/reviewer-f450b3a.json

- [should-fix] `gen_loop.sh:410`: `drain_requests` inside the sweep loop has no `_gpu_config_stop` check after it. If a request is queued while an earlier sweep show runs (or while `wait_for_window` waits) and hits `rc=78` at `gen_loop.sh:298-318`, `drain_requests` sets `_gpu_config_stop=1`, requeues the request, and returns to `gen_loop.sh:411`, which proceeds to run `prep_show "$show"` (`mine`/`acquire`/`verify`) and `generate.py` on the next sweep show instead of stopping the pass. Add `[ "$_gpu_config_stop" -eq 0 ] || break` after `drain_requests` at `gen_loop.sh:410` and a test covering a mid-sweep queued request returning 78.

382911b reviewer @ code-reviewer: PASS, verdict file reviews/20261214-cublas-hint/reviewer-382911b.json

b0701a5 critic @ critic: REJECT, verdict file reviews/20261214-cublas-hint/critic-b0701a5.json

Checked: HEAD is b0701a5 (matches REVIEW_SHA); the criteria hash matches; 382911b..b0701a5 touches only this task file, so the reviewer's PASS at 382911b covers the same code. Full suite at HEAD (`.venv/bin` first, temp HOME): `5205 passed`; `ruff check` clean on the changed Python files; `git diff --name-only origin/main...HEAD` lists only Owns files. Reviewer F1 (f450b3a, mid-sweep request) is fixed: `gen_loop.sh:412` breaks after the per-show drain, and `test_a_request_that_arrives_mid_sweep_and_hits_78_stops_the_show_that_was_next` pins it. The reviewer's PASS at 382911b had no findings. Tried and held: `set -u`/`set -e` with the new flag (set at `gen_loop.sh:346` before any `drain_requests` call); the idle-wait drain (`gen_loop.sh:477-481`, guarded); a cuBLAS failure at model load (the `WhisperModel` call at `generate.py:1239` sits outside the try, but Verbatim's comment says the load succeeds and the first matmul dies, so it lands in `process`).

- [should-fix] K1 `generate.py:1146` (and the docstring at `generate.py:28-29`, and `HINT` in `tests/test_generate_cublas_hint.py:15`): the fix line tells the user to "Set COMPUTE_TYPE=float16 (or int8_float16)". The source the task names says int8_float16 is exactly the type that fails: Verbatim `backend/app/pipeline/transcribe.py` at 52a72a4, "get_supported_compute_types("cuda") lists int8_float16 on Blackwell, then the first matmul dies", and its own hint says "Set precision to float16" only. This branch agrees: `cublas_int8_hint` fires for int8_float16 too (the test pins that). Failure: a user follows the alternative, sets int8_float16, and the next pass (after RESCAN_INTERVAL, 6 h by default) dies again and prints the same line recommending int8_float16 again. The wording came from the task text, so this is a spec point for the lead; the fix is to drop "(or int8_float16)" from the constant, the docstring and the test.
- [nit] K2 `generate.py:1156`: the match needs "int8" in the configured COMPUTE_TYPE, but Settings also offers `auto` (`settings_registry.py:87`), which ctranslate2 documents as "the fastest computation type that is supported on this system and device". Verbatim says int8_float16 is reported as supported on Blackwell, so `auto` there likely picks it, crashes, gets no hint, exits 3 and keeps the marker (the old behaviour). It's unverified on hardware and isn't a regression. One option: also treat `auto` as a candidate, or match on the model's resolved type.

e6dd556 reviewer @ code-reviewer: PASS, verdict file reviews/20261214-cublas-hint/reviewer-e6dd556.json

4412907 critic @ critic: PASS, verdict file reviews/20261214-cublas-hint/critic-4412907.json

Checked: HEAD is 4412907 (matches REVIEW_SHA); the criteria hash matches; e6dd556..4412907 touches only this task file, so the reviewer's PASS at e6dd556 (no findings) covers the same code. Full suite at HEAD (`.venv/bin` first, temp HOME): `5207 passed`; `ruff check` clean on the changed Python files; `git diff --name-only origin/main...HEAD` lists only Owns files.

- K1 (b0701a5) fixed: `generate.py:1146` and the docstring at `generate.py:28-29` now say float16 only, matching Verbatim's own hint; `HINT` in the test follows. int8_float16 still triggers the hint (correct, it is the type that fails).
- K2 (b0701a5) fixed: `_is_int8ish` (`generate.py:1149`) counts `auto` (case-insensitive), so `auto` gets the hint, exit 78 and no marker; `default` stays on the exit-3 path. Tests cover `auto` and `AUTO`, and the exit-78/no-marker test runs for `auto`.
- Tried this round: `default` with the cuBLAS message (no hint, exit 3, as specified); a value with odd spacing (Settings validates COMPUTE_TYPE against its enum, `settings_registry.py:87`, so it can't reach generate.py through Settings); a cuBLAS error that is not the missing int8 path under an int8 type or `auto`, for example CUBLAS_STATUS_ALLOC_FAILED.
- [info] K3 `generate.py:1162`: the match is any "CUBLAS" text, as in Verbatim, so an unrelated cuBLAS failure under an int8 type or `auto` (for example CUBLAS_STATUS_ALLOC_FAILED when another process holds the GPU) gets the float16 hint and exit 78 instead of exit 3. The episode is then retried next pass instead of being marked failed for good, so the result is no worse than before; only the hint can mislead. No change needed.
