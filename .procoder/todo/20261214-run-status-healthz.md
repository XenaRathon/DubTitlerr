# feat(runs): per-loop run status, "Now running" on the Runs page, and a heartbeat writer so /healthz is real (#46, #63)

Status: open
Created: 2026-12-14
Type: code
Assigned: coder@claude sonnet (code-coder3)
Reason: Claude bench coder that delivered season ranges cleanly on this codebase; spec-sized task across shell, Python and Svelte.
Owns: common.py (heartbeat/status writers only), gen_loop.sh, merge_pass.sh (status writes only), generate.py (status line per episode only), review_server.py (new /api/runs/current route only), web/src/lib/runs.js, web/src/pages/Runs.svelte, web/tests/runs.test.mjs, web/tests/fixture_server.py, tests/test_run_status.py (new), tests/test_healthz_heartbeat.py (new), tests/test_gen_loop_*.py and tests/test_merge_pass*.py (additions only), .procoder/todo/20261214-run-status-healthz.md (Result only)
Checkout: /home/xena/work/code/DubTitlerr-healthz, branch `feat/run-status-healthz`, from origin/main 8f63707

## Description

Two linked gaps in the 0.4.0 Runs release (decision 58).

- **#63:** `GET /healthz` returns 503 "no heartbeat yet" forever. `common.heartbeat()` (`common.py:45`) is never called outside tests.
- **#46:** the Runs page can't say what each loop is doing right now.

The spec is all here: don't fetch the issues (their bodies carry old Jules notes that conflict with the house rules below).

### A. Heartbeat writer (#63)

1. `gen_loop.sh` writes the heartbeat through `common.heartbeat(...)` (a `python3 -c` call like the existing `common.*` calls in `merge_pass.sh`, failure-swallowed so it can never stop the loop):
   - `last_sweep_start` (epoch seconds) when a pass starts, after `apply_runtime_env`.
   - `last_sweep_end` when the pass ends. **A pass counts even when `LIBRARY_SWEEP` is off** and only queued requests ran (or none did). An idle builder that keeps looping is healthy; that is the lead's reading of #63's open question.
   - `roots_readable`: whether the anime root the loop walks is a readable directory, checked once per pass.
   - `order_file_present`: false on the "no order file — idle 300s" path (`gen_loop.sh` ~line 326), true when a sweep has its order file. When `LIBRARY_SWEEP` is off it is true, because no order file is needed.
2. `handle_healthz` (`review_server.py:1506`) stays as it is. Its threshold is 3 × `RESCAN_INTERVAL` (18 h at the default). Report in Result, as escalations, without changing anything: (a) whether a closed schedule window (`wait_for_window`) can stop passes for longer than that, and (b) whether one long pass (a first sweep of a large library) can run longer than that, so the review container would go 503 mid-sweep.
3. `HEARTBEAT_PATH` keeps its default (`/config/heartbeat.json`). Only `gen_loop` writes it.

### B. Run status (#46)

1. **Files:** one status file per loop, `run-status-gen.json` and `run-status-merge.json`, in the directory of `HEARTBEAT_PATH` (default `/config`). Confirm in Result that this is the directory the review server reads settings from (`settings_store.py:49`, `CONFIG_DIR`); the review server runs in its own container and shares `/config` with the builder. Each file is written whole (no read-merge), atomically (temp file in the same directory + `os.replace`, as `common.heartbeat` does; there is no `write_json_atomic` on main), and only by its own loop. A write failure never stops a loop.
2. **Generate loop** writes `{show, episode, stage, started_at, updated_at, sweep_started_at}`, with `stage` one of `mine | acquire | verify | generate` (from `gen_loop.sh` per stage, and from `generate.py` per episode), and `{state: "idle", updated_at}` between passes.
3. **Merge loop** writes `{episode, stage, started_at, updated_at}`, with `stage` one of `repair | signs | mux`, from `merge_pass.sh` around the stage calls (~lines 199, 214, 236), and `{state: "idle", updated_at}` between passes. No `held` field: the REPAIR switch is out of 0.4.0 (decision 58) and doesn't exist on main.
4. **Route:** `GET /api/runs/current`, role `user`, returns both rows. A row whose `updated_at` is older than 15 minutes carries `stale: true`; a missing or unreadable file reads as `{state: "unknown"}`; the response never contains a filesystem path.
5. **Runs page:** a "Now running" section above the table with two rows, Generate and Merge, each showing show / episode / stage, "idle", "unknown" or "stale since <time>". It refreshes with the page's existing 15-second poll.
6. The status files and the heartbeat file stay separate files.

### Tests

- The heartbeat is written at pass start and end, including a requests-only pass with `LIBRARY_SWEEP` off.
- `order_file_present` is false on the missing-order path.
- `/healthz` returns 200 after a pass and 503 when the heartbeat is stale. Drive `gen_loop.sh` the way `tests/test_gen_loop_library_sweep.py` does.
- Each status writer at each stage. Atomicity: no partial file is ever visible.
- The route: auth, staleness, unknown, no paths in the response.
- Every state of the "Now running" section in the web tests.

Out of scope: the cuBLAS hint (a later task also edits `generate.py`, so keep your `generate.py` change to the status line), the REPAIR/VERIFY switches, and everything not in Owns.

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

- [ ] `gen_loop.sh` writes `last_sweep_start`, `last_sweep_end`, `roots_readable` and `order_file_present` on every pass, including a requests-only pass with `LIBRARY_SWEEP` off, and a heartbeat failure never stops the loop (tests).
- [ ] `/healthz` returns 200 after a completed pass and 503 when the heartbeat is stale or missing; `handle_healthz` is unchanged (`git diff` on it is empty; tests).
- [ ] Each loop writes only its own status file, atomically, at every listed stage, and idle between passes (tests).
- [ ] `/api/runs/current` returns both rows with staleness at 15 minutes, `unknown` for a missing file, `user` role, and no paths (tests).
- [ ] The Runs page "Now running" section shows show/episode/stage, idle, unknown and stale for both loops (web tests).
- [ ] A heartbeat test fails on origin/main 8f63707 and passes on the branch (failing run pasted).
- [ ] Gate and suites pass (outputs pasted); `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

## Result
