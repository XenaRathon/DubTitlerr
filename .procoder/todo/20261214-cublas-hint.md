# fix(generate): a plain fix message when the GPU has no int8 cuBLAS path (Verbatim V4)

Status: open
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

- [ ] The int8 cuBLAS failure logs the plain fix line when COMPUTE is int8, and only then (tests).
- [ ] Other RuntimeErrors behave exactly as before (test).
- [ ] Any copied Verbatim code carries its MIT notice.
- [ ] Gate and suites pass; `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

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
