# feat(runs): per-loop run status, "Now running" on the Runs page, and a heartbeat writer so /healthz is real (#46, #63)

Status: closed 2026-12-14
Created: 2026-12-14
Type: code
Assigned: coder@claude sonnet (code-coder3)
Reason: Claude bench coder that delivered season ranges cleanly on this codebase; spec-sized task across shell, Python and Svelte.
Owns: common.py (heartbeat/status writers only), gen_loop.sh, merge_pass.sh (status writes only), generate.py (status line per episode only), review_server.py (new /api/runs/current route only), web/src/lib/runs.js, web/src/pages/Runs.svelte, web/tests/runs.test.mjs, web/tests/fixture_server.py, tests/test_run_status.py (new), tests/test_healthz_heartbeat.py (new), tests/test_gen_loop__.py and tests/test_merge_pass_.py (additions only), tests/test_review_server.py (healthz tests only, fix round 1), web/tests/browser/runs.spec.ts (fix round 1), .procoder/todo/20261214-run-status-healthz.md (Result only)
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

### Fix round 1 (lead, 2026-12-14, after the first Result)

The lead's answers to the escalations. Part A's "`handle_healthz` stays as it is" is lifted for points 1-2 below only.

1. **/healthz measures liveness, not sweep completion** (escalations 1 and 2). `gen_loop.sh` also writes `alive_at` (epoch seconds) to the heartbeat:
   - at every stage start, through the same failure-swallowed helper;
   - on each check while `wait_for_window` waits, and on the idle wait between passes, at least every 10 minutes.

   `generate.py --sweep-started-at` writes it once per episode. `handle_healthz` treats the builder as stale when `now - max(last_sweep_end, alive_at)` exceeds the existing 3 × `RESCAN_INTERVAL`. A missing `alive_at` falls back to today's `last_sweep_end` rule. The first sweep of a large library is healthy while `alive_at` keeps moving. `roots_readable` and `order_file_present` stay as they are. Update `test_healthz_recent_sweep_start_does_not_rescue_a_stale_sweep_end` (`tests/test_review_server.py:1761`): `last_sweep_start` alone still doesn't rescue, and a recent `alive_at` does. Add tests for a closed window longer than the threshold and for a long first pass.

2. **The heartbeat file is readable by the review container** (escalation 6). `common.heartbeat()` writes with mode 0644, as the status files do, and removes its temp file when the write fails. Test both.
3. **Stale threshold for running rows is 45 minutes, not 15** (escalation 4). ACQUIRE alone can run 30 minutes, and one start-of-stage write must not read as stale. Idle rows are never stale (escalation 3, agreed). Keep the threshold in one named constant.
4. **Browser test** (escalation 9): `web/tests/browser/runs.spec.ts` renders the "Now running" rows from `fixture_server.py` (running and idle at least) and runs its axe check.
5. **Unchanged:** the CLI argument instead of an env var (escalation 5) and no ARC TAGS stage (escalation 7). Escalation 8 needs no change.

Append a "Round 2" part to `## Result`; leave the first round as it is.

### Fix round 2 (lead, 2026-12-14, after critic REJECT at cb19a46)

- **K1 (fix):** when `wait_for_window` finds the window closed, write the generate status as idle (`{state: "idle", updated_at}`), so a closed window never shows a stale running row. Test it with the harness the critic used (a window closing mid-pass).
- **K2 (fix, inside Owns):** at loop start, `gen_loop.sh` and `merge_pass.sh` each write their status as idle before any work, so a row left by a restart or a soft stop is cleared as soon as the loop is back. Don't touch `container_run.sh`. Add a test for each loop.
- **K3:** no change (the default 18 h threshold is safe).

Append a "Round 3" part to `## Result`.

### Fix round 3 (lead, 2026-12-14, CI failure on PR #75)

CI `review-ui` fails one browser test in both runs: `[desktop] tests/browser/shell.spec.ts:133` "no page scrolls sideways on a phone, even with a populated queue" → `#/runs overflows by 3px` (`shell.spec.ts:150`). The other 249 browser tests pass. It passed in your local runs, so CI's fonts or viewport are probably what tip it over; the "Now running" section is the new content on `#/runs`.

- Fix the layout in `web/src/pages/Runs.svelte` so `#/runs` never scrolls sideways at phone width (for example, let the Now running cells wrap long show and episode names, or keep the table within its container). Don't change `shell.spec.ts`.
- Make the failure reproducible locally before the fix if you can (a narrow viewport, a long show or episode name in the fixture or a mocked `/api/runs/current`). Add a test in `web/tests/browser/runs.spec.ts` that a long show and episode name don't overflow at phone width.
- Re-run the full browser suite and paste the result. Append a "Round 4" part to `## Result`.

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

- [x] `gen_loop.sh` writes `last_sweep_start`, `last_sweep_end`, `roots_readable` and `order_file_present` on every pass, including a requests-only pass with `LIBRARY_SWEEP` off, and a heartbeat failure never stops the loop (tests).
- [x] `/healthz` returns 200 after a completed pass and while `alive_at` is recent (a long first pass, a closed schedule window), and 503 when both `last_sweep_end` and `alive_at` are stale or the heartbeat is missing (tests).
- [x] `heartbeat.json` is written with mode 0644 and leaves no temp file on a failed write (tests).
- [x] Each loop writes only its own status file, atomically, at every listed stage, and idle between passes (tests).
- [x] `/api/runs/current` returns both rows with running rows stale after 45 minutes and idle rows never stale, `unknown` for a missing file, `user` role, and no paths (tests).
- [x] The Runs page "Now running" section shows show/episode/stage, idle, unknown and stale for both loops (web tests and a browser test with axe).
- [x] A heartbeat test fails on origin/main 8f63707 and passes on the branch (failing run pasted).
- [x] Gate and suites pass (outputs pasted); `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

<!-- close-gate:begin sha256=332e6f9bca939a618dbf6ce85993d6b1504b3c9009773f636e42591e82655494 -->

Head: ff3122c3fc44dd7249636fc737a3ac317681aba6
Criteria sha256: efaaae60bc0156009b52c62274c0fed5d7960aa8f2948086d755313a459f234b

- reviewer: code-reviewer; review_sha 95cbace148e09ae710fec8cfa4f02f1348da26e6; verdict PASS; file /home/xena/work/code/.team/reviews/20261214-run-status-healthz/reviewer-95cbace.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info
- critic: critic; review_sha 85a775c57428eab07da45eec6cc30e19d2e03b55; verdict PASS; file /home/xena/work/code/.team/reviews/20261214-run-status-healthz/critic-85a775c.json; findings: 0 blocker, 0 should-fix, 1 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check       | Conclusion | URL                                                                                |
| ----------- | ---------- | ---------------------------------------------------------------------------------- |
| lint        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49359454982/job/151902201222 |
| osv-scan    | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49359454982/job/151902200579 |
| review-ui   | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49359454982/job/151902201151 |
| test (3.11) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49359454982/job/151902201077 |
| test (3.13) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49359454982/job/151902201307 |

<!-- close-gate:end -->

## Result

**Outcome:** both gaps are closed on `feat/run-status-healthz` (commits `e98e22a`, `311d99e`, `437c4e8`; nothing pushed). `gen_loop.sh` now writes the heartbeat `/healthz` reads, and each loop writes its own run-status file, served by `GET /api/runs/current` and shown in a "Now running" section on the Runs page. All seven criteria are met; two judgement calls and the two `/healthz` threshold findings are under Escalations.

### What changed

- `common.py`:
  - `heartbeat_main` is the shell entry for `heartbeat()`. It never raises, and a failed write is one stderr line.
  - New `write_run_status`, `write_run_idle`, `run_status_main` and `read_run_status`. A status file is `run-status-gen.json` or `run-status-merge.json`, in the directory of `HEARTBEAT_PATH`. It is written whole: `mkstemp` in that directory, `chmod 0644`, then `os.replace`. There is no read-merge and no lock. A write failure returns False and logs one stderr line.
  - `heartbeat()` itself is untouched.
- `gen_loop.sh`:
  - `gen_heartbeat` and `gen_status` helpers, both `|| true`.
  - At pass start (after `apply_runtime_env`) it writes `last_sweep_start` and `roots_readable`, the latter checked once per pass.
  - After the order-file check it writes `order_file_present` (false on the "no order file, idle 300s" path, true otherwise, including `LIBRARY_SWEEP` off).
  - At sweep end it writes `last_sweep_end`, so a requests-only pass counts too.
  - Status is written at `mine`, `acquire`, `verify` and `generate` (sweep and request paths), and `idle` at pass end, on the missing-order path, and after a drain in the idle wait.
  - generate.py is called with `--sweep-started-at N`.
- `merge_pass.sh`: a `run_status` helper. It writes `repair`, `signs` and `mux` for the episode before each stage call, and `idle` at the end of the pass and on the "nothing to merge" exit.
- `generate.py`: `--sweep-started-at N` is parsed off the argument list. With it, each episode (text tier and transcribe tier) writes `{show, episode, stage: "generate", ...}` before it starts. A hand-run `generate.py` without the flag writes nothing.
- `review_server.py`: `handle_runs_current` plus the route, and a `review_auth.register_routes` entry making it a `user` route. `handle_healthz` is untouched.
- `web/src/lib/runs.js`: `formatEpoch` and `describeRun`.
- `web/src/pages/Runs.svelte`: the "Now running" table (Generate and Merge rows), loaded on mount, on Refresh and on the existing 15 s poll.
- `web/tests/fixture_server.py`: seeds a running generate row (show "Ember Coast") and an idle merge row for the browser tests.
- Tests:
  - New `tests/test_run_status.py` (writers, `generate.py`, `merge_pass.sh`, the route).
  - New `tests/test_healthz_heartbeat.py` (drives `gen_loop.sh` for the heartbeat, `handle_healthz` and the status stages).
  - `web/tests/runs.test.mjs` (additions only).

### Spec points confirmed

- **Settings directory:** `settings_store.py:49` gives `return _env(environ).get("CONFIG_DIR") or "/config"`, and `HEARTBEAT_PATH` defaults to `/config/heartbeat.json` (`common.py:44`). With both at their defaults the status files and settings share `/config`. They are the same directory only while the deployment doesn't set `HEARTBEAT_PATH` or `CONFIG_DIR` apart.
- **`handle_healthz` unchanged:** `git diff origin/main...HEAD -- review_server.py | grep -c '^-[^-]'` prints `0`, so no existing line was removed or changed, and the function is untouched.
- **Files:** only Owns paths changed (`git diff --stat origin/main...HEAD`: 12 files, 1199 insertions, 4 deletions). The 4 deletions are `gen_loop.sh` lines I edited and `Runs.svelte` lines (the Refresh button and the poll).
- **No paths in the route response:** the row is rebuilt from a whitelist of text and number fields (text cut at 300 characters). A test seeds a `path` key and a tmp directory and checks neither appears.

### Criteria, with evidence (all verified)

1. **Heartbeat on every pass; a failure never stops the loop.** `tests/test_healthz_heartbeat.py`:
   - `test_a_sweep_pass_writes_all_four_fields_and_healthz_is_200`.
   - `test_a_requests_only_pass_with_the_sweep_off_counts_as_a_pass`: `LIBRARY_SWEEP=false`, no order file, a request ran, all four fields present, `order_file_present` true.
   - `test_a_pass_with_the_sweep_off_and_nothing_queued_still_ends_with_a_heartbeat`.
   - `test_a_heartbeat_that_cannot_be_written_never_stops_the_loop`: unwritable directory, the whole pass still ran, stderr says so.
   - `test_a_missing_common_module_never_stops_the_loop`.
2. **`/healthz`.**
   - 200 after a pass.
   - 503 for a stale `last_sweep_end` (past 3 × `RESCAN_INTERVAL`) and for a missing heartbeat (`no heartbeat yet`).
   - 503 with `order_file_present is false` on the missing-order path, and 503 with `roots_readable is false` for a missing anime root.
   - These tests call the unchanged `handle_healthz`; the diff for it is empty (above).
3. **Each loop writes only its own file, atomically, at every stage and idle.** `tests/test_run_status.py`:
   - Gen stages: `test_gen_status_has_the_documented_fields_at_every_stage` (mine, acquire, verify, generate), and `test_the_loop_writes_each_stage_for_its_show_then_idle`, which snapshots the real file as the loop enters each stage.
   - Merge stages: `test_merge_status_has_the_documented_fields_at_every_stage`, and `test_merge_pass_writes_each_stage_for_its_episode_and_idle_at_the_end` (repair, signs and mux each saw their own row).
   - Per episode: `test_generate_writes_the_show_and_each_episode_before_it_starts`.
   - Own file only: `test_each_loop_writes_only_its_own_file`, `test_status_and_heartbeat_stay_separate_files`.
   - Atomicity: `test_no_partial_file_is_ever_visible_to_a_reader` (a reader on a 200 kB document through 150 rewrites never sees a torn read), `test_the_write_is_a_temp_file_in_the_same_directory_then_os_replace`, and `test_a_failed_write_leaves_the_previous_document_and_no_temp_file`.
4. **`/api/runs/current`.** `test_the_route_needs_a_login` (401 without a token, 200 with one), the role test (`user`, not open), missing files read `unknown`, a row is stale after 900 s and not at 899 s, and the no-path test.
5. **Runs page.** Node tests in `web/tests/runs.test.mjs` for `describeRun`: running generate (show · episode · stage), running merge (episode · stage for each of repair, signs, mux), idle, unknown (missing, `state: unknown`, null, odd rows), stale ("stale since <time>" plus what it was doing). I also rendered the real page against the fixture server in Chromium: the "Now running" table gave `["Generate\trunning\tEmber Coast · Ember Coast - S01E01 · generate","Merge\tidle\t—"]` and passed the axe check (a temporary spec, deleted; I did not commit one because `web/tests/browser/*` is outside Owns).
6. **A heartbeat test fails on origin/main 8f63707 and passes on the branch.** With `gen_loop.sh` taken from origin/main (`git checkout origin/main -- gen_loop.sh`, then restored), 11 of the 12 tests in `tests/test_healthz_heartbeat.py` fail (the 12th, for the `--sweep-started-at` argument, was added after this run); the first two:
   ```
   FAILED tests/test_healthz_heartbeat.py::test_a_sweep_pass_writes_all_four_fields_and_healthz_is_200
   E   FileNotFoundError: [Errno 2] No such file or directory: '.../config/heartbeat.json'
   FAILED tests/test_healthz_heartbeat.py::test_a_requests_only_pass_with_the_sweep_off_counts_as_a_pass
   E   TypeError: 'NoneType' object is not subscriptable
   ```
   On the branch they pass: `tests/test_run_status.py tests/test_healthz_heartbeat.py` 38 passed (and the whole suite below).
7. **Gate and suites.**
   - `ruff check .` → `All checks passed!`. `ruff format` is clean on every file I changed.
   - `python -m pytest -o addopts=""` (`.venv/bin` first on PATH): `5165 passed in 255.36s`.
   - `procoder check --paths-from <git diff --name-only origin/main...HEAD>`: `procoder gate: 7 clean, 2 unformatted, 2 unchecked, 1 out of scope, 66 hygiene finding(s) (0 blocking)`. The two unformatted files: `gen_loop.sh` (the shell formatter's differences are on lines 144 and 225 to 228, existing code I did not touch; `origin/main`'s copy is unformatted by the same formatter, 16 diff lines) and this task file.
   - In `web/`: `npx prettier --check src/lib/runs.js src/pages/Runs.svelte tests/runs.test.mjs` → "All matched files use Prettier code style!". `npm run check` → `0 ERRORS 0 WARNINGS`. `npm test` → `tests 121, pass 121, fail 0`. `npm run build` → `✓ built`.
   - Browser: `PLAYWRIGHT_CHROMIUM_EXECUTABLE=<chromium-1252> npx playwright test` → `242 passed (2.8m)` (the bundled headless shell is not installed here, so I pointed it at the chromium that is).

### Escalations

1. **(a) A closed schedule window can stop passes for longer than the threshold. Yes.** `handle_healthz` is stale when `now - last_sweep_end > 3 * RESCAN_INTERVAL` (18 h at the default 6 h). A pass ends, the loop idles `RESCAN_INTERVAL`, then `wait_for_window` blocks until the window opens, so the gap between sweep ends is roughly `RESCAN_INTERVAL + closed time + pass length`. With the default `RESCAN_INTERVAL` that exceeds 18 h once the window is closed for about 12 h or more. A window open 1 h a day gives 503 for most of every day, although nothing is wrong. Unchanged, as asked.
2. **(b) One long pass can run longer than that. Yes, two ways.** Before the first pass ends there is no `last_sweep_end`, so `/healthz` answers 503 `stale: no sweep has completed yet` for the whole first sweep of a large library, however long. After that, the age is measured from the previous `last_sweep_end`, so it is `RESCAN_INTERVAL + pass length`, and a pass longer than about 12 h (at the default) turns it 503 mid-sweep. Possible fix for the lead to decide: have `/healthz` also accept a recent `last_sweep_start` while a pass is running (the field now exists for that), or write a progress timestamp per show. The existing test `test_healthz_recent_sweep_start_does_not_rescue_a_stale_sweep_end` currently pins the opposite for `last_sweep_start`.
3. **Judgement: idle rows are never marked stale.** The spec says any row whose `updated_at` is older than 15 minutes carries `stale: true`. An idle loop's `updated_at` is the end of its last pass, and idle lasts hours by design (6 h by default), so marking it stale would show "stale since" on a healthy idle builder. I applied the 15-minute rule to running rows only. If the lead wants it literally, it is one condition in `_run_row` (`review_server.py`).
4. **Judgement: a long stage shows as stale while it is healthy.** `updated_at` is written when a stage or an episode starts, never refreshed mid-stage. A show's ACQUIRE (up to 30 min), VERIFY (up to 20 min), a long transcription, or one repair or mux of a big episode can run past 15 minutes, and the Runs page then says "stale since ...". Fixing it needs a keepalive write inside the stage, which the spec does not ask for and which would touch other stages' code.
5. **The sweep start is a command-line argument, not an environment variable.** My first version exported `RUN_SWEEP_STARTED_AT`, and the existing scan test `tests/test_settings_registry_scan.py::test_every_env_read_is_in_the_registry` failed because it wants every env read in the registry or its `NON_SETTINGS` list (both outside Owns). I changed it to `generate.py --sweep-started-at N` (commit `437c4e8`) rather than edit them. If the lead prefers the env var, `RUN_SWEEP_STARTED_AT` goes into `NON_SETTINGS`.
6. **`common.heartbeat()` writes with mode 0600** (`NamedTemporaryFile`) and leaves its temp file behind if `json.dump` fails. If the review container runs as a different uid from the builder, it cannot read `heartbeat.json` and `/healthz` stays 503. I left it as is, because the task says the heartbeat code path stays. The new status files are written 0644. Worth confirming both containers run as root.
7. **ARC TAGS has no stage.** The stage list is `mine | acquire | verify | generate`; while the opt-in ARC TAGS step runs, the status still reads `acquire`.
8. **Fatal exits leave the last row.** A `FATAL` configuration exit in `merge_pass.sh` or `gen_loop.sh` leaves the last stage row in place, which turns stale after 15 minutes. That seems right (the loop is not idle), but it is unannounced.
9. **No automated test renders the "Now running" states in the browser.** The rendering is a thin shell over `describeRun`, which is fully tested, and I checked the page by hand (above), but `web/tests/browser/runs.spec.ts` is outside Owns. A spec that seeds each state in `fixture_server.py` and asserts the rows would cover it. I chose "Ember Coast" for the fixture show because "Neon Harbor" made `runs.spec.ts` "Refresh picks up a request" fail on a duplicate cell match.
10. **Outside Owns, noticed and not touched:** the 28 files `ruff format --check .` would reformat, and the unformatted `gen_loop.sh` lines above, are on `origin/main` already.

## Round 2 (fix round 1: liveness, heartbeat mode, stale threshold, browser test)

**Outcome:** all five points of the lead's Fix round 1 are done on the same branch (commits `c9d514c`, `3035ca7`, `5415f7c`; nothing pushed). `/healthz` now judges the builder by a sign of life (`alive_at`), the heartbeat file is readable by the review container and cleans up after a failed write, running status rows go stale after 45 minutes, and the Runs page has browser tests for the "Now running" rows.

### What changed

- `common.py`: `heartbeat()` now writes mode 0644 (`mkstemp`, `chmod`, `os.replace`) and removes its temp file if anything fails, keeping the old document. The merge with existing fields is as before.
- `gen_loop.sh`: `gen_alive` writes `alive_at` through the same failure-swallowed helper as the rest.
  - At pass start (the same call that writes `last_sweep_start`).
  - At every stage start (`gen_status`, any stage but idle).
  - On each window check while `wait_for_window` waits. A `SCHEDULE_CHECK_INTERVAL` over 600 s is cut to 600 s for that sleep, so a long interval cannot leave `/healthz` without a sign for more than 10 minutes; the announced line still shows the configured interval.
  - Every 300 s of the idle wait between passes.
- `generate.py`: with `--sweep-started-at`, each episode writes `alive_at` (in process, no extra spawn). A hand-run `generate.py` still writes nothing.
- `review_server.py`:
  - `handle_healthz` is stale when `now - max(last_sweep_end, alive_at)` is over 3 × `RESCAN_INTERVAL`. With no `alive_at` it is the old `last_sweep_end` rule, with the old message; with `alive_at` the reason reads `stale: no sign of life for Ns (threshold Ms)`.
  - A first pass with no `last_sweep_end` is healthy while `alive_at` is recent.
  - A non-numeric or boolean `alive_at` is ignored. `roots_readable` and `order_file_present` are unchanged.
  - `RUN_STATUS_STALE_S = 45 * 60` is the one named constant for running rows; idle rows are still never stale.
  - Against origin/main the only removed lines in `review_server.py` are the three old staleness lines inside `handle_healthz` (`git diff origin/main...HEAD -- review_server.py | grep '^-[^-]'`); the rest of the function is untouched.
- `tests/test_review_server.py` (healthz tests only): the test named in the task keeps its name and now says why `last_sweep_start` alone doesn't rescue; six new healthz tests.
- `tests/test_healthz_heartbeat.py`, `tests/test_run_status.py`: new tests (below); two round-1 tests adjusted (a stale heartbeat now needs a stale `alive_at` too; the heartbeat key set includes `alive_at`; the stale row boundary moved from 15 to 45 minutes).
- `web/tests/browser/runs.spec.ts`: four new tests for the "Now running" rows. Each fixture row comes from the real status files `fixture_server.py` seeds; the other states are served by a mocked `/api/runs/current`, because the fixture server cannot write status files mid-test.

### Criteria, with evidence (all verified)

1. **Heartbeat on every pass, failure never stops the loop.** Unchanged from round 1; all of those tests still pass, with the `alive_at` key now also present.
2. **`/healthz` 200 while `alive_at` is recent, 503 when both are stale or the heartbeat is missing.**
   - `tests/test_review_server.py`:
     - `test_healthz_a_recent_alive_at_rescues_a_stale_sweep_end`: last sweep ended 5000 s ago with `RESCAN_INTERVAL=100`, `alive_at` 30 s ago, 200. This is the closed-window case.
     - `test_healthz_a_long_first_pass_is_healthy_while_alive_at_moves`: no `last_sweep_end` at all, `alive_at` recent, 200.
     - `test_healthz_is_503_when_both_last_sweep_end_and_alive_at_are_stale`.
     - `test_healthz_a_recent_sweep_end_still_counts_without_alive_at`: the old rule and message.
     - `test_healthz_an_unreadable_alive_at_is_ignored_not_trusted`: `"soon"` and `True`.
     - `test_healthz_alive_at_does_not_hide_an_unreadable_root_or_a_missing_order_file`.
     - `test_healthz_recent_sweep_start_does_not_rescue_a_stale_sweep_end`: updated; `last_sweep_start` alone still doesn't rescue.
     - The existing missing-heartbeat test is untouched (`no heartbeat yet`).
   - `tests/test_healthz_heartbeat.py`: `test_healthz_is_503_when_the_heartbeat_is_stale_or_missing` (end-to-end after a real loop pass), and `test_a_first_pass_in_progress_has_alive_at_but_no_last_sweep_end` (the heartbeat file as `generate.py` sees it in a first pass, run through `handle_healthz`: 200).
3. **`heartbeat.json` mode 0644, no temp file on a failed write.** `test_heartbeat_is_world_readable_whatever_the_umask` (umask 077, written twice, mode 0644, merged content), `test_a_failed_heartbeat_write_keeps_the_old_document_and_leaves_no_temp_file` (`os.replace` fails), `test_a_heartbeat_that_cannot_be_serialised_leaves_no_temp_file`.
4. **Each loop writes only its own status file, atomically, at every stage.** Unchanged from round 1 and passing.
5. **`/api/runs/current`: running rows stale after 45 minutes, idle never.** `test_a_row_is_stale_after_45_minutes_and_not_before` (2699 s fresh, 2701 s stale), `test_the_stale_threshold_is_one_named_constant_of_45_minutes` (the constant is 2700 and a 20-minute-old ACQUIRE row is not stale); the idle, unknown, role and no-path tests are unchanged and pass.
6. **Runs page rows.** Node tests unchanged (`describeRun`, 121 pass), plus the browser tests above, all with the axe check: `Now running shows the fixture status files: generate mid-episode, merge idle, and has no accessibility violations`, `Now running reads unknown for a missing status and for a failed request` (a 500 reads unknown), `Now running shows the merge loop mid-stage, and a stale row says since when`, `Now running: Refresh picks up a loop that changed`.
7. **`alive_at` writes in the loop (new tests, `date +%s` replaced by a counter so every write is distinguishable).**
   - `test_alive_at_is_written_at_pass_start_and_at_every_stage_start`: the heartbeat seen at mine, acquire, verify and generate has strictly increasing `alive_at`, the first later than `last_sweep_start`.
   - `test_a_closed_schedule_window_keeps_writing_alive_at_while_it_waits`: with a window closed for the next 2 to 3 hours and four waits, `alive_at` is the fourth write; no pass ever started, nothing ran.
   - `test_a_long_check_interval_is_cut_to_ten_minutes_so_alive_at_keeps_moving`: `SCHEDULE_CHECK_INTERVAL=3600`, the sleeps asked for are `600 600`.
   - `test_the_idle_wait_writes_alive_at_every_five_minutes`: over a 700-step idle wait, `alive_at` is `last_sweep_end` + 2 (at 300 s and 600 s).
   - `test_generate_writes_alive_at_for_each_episode`, `test_a_hand_run_generate_writes_no_alive_at`.
8. **New tests fail without the fix.** With the round-1 sources (`common.py`, `review_server.py`, `gen_loop.sh`, `generate.py`) restored via `git apply -R` of this round's patch (then re-applied), `tests/test_healthz_heartbeat.py tests/test_review_server.py tests/test_run_status.py` give `16 failed, 152 passed`, including `test_heartbeat_is_world_readable_whatever_the_umask`, `test_a_failed_heartbeat_write_keeps_the_old_document_and_leaves_no_temp_file`, `test_a_heartbeat_that_cannot_be_serialised_leaves_no_temp_file`, `test_healthz_a_recent_alive_at_rescues_a_stale_sweep_end`, `test_healthz_a_long_first_pass_is_healthy_while_alive_at_moves`, `test_a_closed_schedule_window_keeps_writing_alive_at_while_it_waits`, `test_the_idle_wait_writes_alive_at_every_five_minutes` and `test_the_stale_threshold_is_one_named_constant_of_45_minutes`. With this round applied they all pass.
9. **Gate and suites.**
   - `ruff check .` → `All checks passed!`; `ruff format` clean on every changed Python file.
   - `python -m pytest -p no:cacheprovider -o addopts=""` (`.venv/bin` first on PATH): `5182 passed in 289.70s`.
   - `procoder check --paths-from <git diff --name-only origin/main...HEAD>`: `procoder gate: 8 clean, 2 unformatted, 3 unchecked, 1 out of scope, 114 hygiene finding(s) (0 blocking)`. The two unformatted files are the same as in round 1: `gen_loop.sh` (the formatter's differences are only at lines 154 and 235 to 238, existing code) and this task file.
   - In `web/`: `npx prettier --check src/lib/runs.js src/pages/Runs.svelte tests/runs.test.mjs tests/browser/runs.spec.ts` → "All matched files use Prettier code style!"; `npm run check` → `0 ERRORS 0 WARNINGS`; `npm test` → `tests 121, pass 121, fail 0`; `npm run build` → `✓ built`.
   - Browser: `PLAYWRIGHT_CHROMIUM_EXECUTABLE=<chromium-1252> npx playwright test` → `247 passed (6.2m)`. Two tests (`review.spec.ts:5`, desktop and mobile) were reported as flaky in that run (they passed on retry); run alone they pass (`2 passed`). They don't touch anything changed here.
   - `git diff --stat origin/main...HEAD` lists 14 files, all in Owns (this round's Owns adds `tests/test_review_server.py` for healthz tests and `web/tests/browser/runs.spec.ts`).

### Notes and escalations

1. **Wedged episode.** A single episode that hangs writes no more `alive_at`, so `/healthz` goes 503 after 3 × `RESCAN_INTERVAL` (18 h by default) without a write. That is the failure the probe is meant to catch, and now it takes a full threshold of silence rather than a long pass.
2. **Extra process per stage.** `gen_status` now makes a second short Python call (`alive_at`) at each stage start, once per stage per show; the cost is tens of milliseconds against stages of minutes.
3. **Window check cadence unchanged for sane values.** Only an interval over 600 s is cut, and only for the sleep, so the window is checked more often, never less.
4. **Flaky browser tests.** `review.spec.ts:5` is outside Owns; it failed once under load and passed on retry and alone.

## Round 3 (fix round 2: critic K1 and K2)

**Outcome:** K1 and K2 are fixed on the same branch (`gen_loop.sh`, `merge_pass.sh` and two test files; nothing pushed). A closed schedule window now shows the Generate row as idle instead of the last show it started, and both loops clear a leftover row to idle before any work. K3 is unchanged, as decided; `container_run.sh` is untouched.

### What changed

- `gen_loop.sh`:
  - `wait_for_window` writes `gen_status idle` the first time it finds the window closed (once per wait, not on every check, so `updated_at` does not creep forward while the window stays shut). The `alive_at` write per check from round 2 is unchanged.
  - `gen_status idle` runs once, just before the main loop, so a row left by a restart or a soft stop is cleared before any work and even when the stop flag is already up.
- `merge_pass.sh`: the `run_status` helper moved up to just after `PYTHONPATH` is exported, and `run_status idle` runs right there, before the stored settings, the configuration checks and any stage. The idle writes at the end of the pass and on the "nothing to merge" exit stay.
- `tests/test_healthz_heartbeat.py` (new tests, plus two small harness options: a stub generate that can close the window, and seeding a leftover row), `tests/test_run_status.py` (one new test).

### Criteria, with evidence (all verified)

- **K1, a closed window never shows a stale running row.**
  - `test_a_window_that_closes_mid_pass_leaves_the_generate_row_idle_not_stale` is the critic's scenario on the real `gen_loop.sh`: the stub generate closes the window while it runs the first show, a second show is queued, and the loop waits on the closed window. The row said `generate` while the show ran (snapshot), and is `idle` once the loop is waiting.
  - `test_booting_straight_into_a_closed_window_shows_idle`: a running row left from before, the window closed at boot, no stage runs; the row ends `idle`.
  - `test_the_idle_row_is_written_once_per_wait_not_on_every_check`: three closed checks, the status file keeps one inode (every write is a rename, so a rewrite would change it).
- **K2, a leftover row is cleared at loop start, for each loop.**
  - `test_the_generate_loop_clears_a_row_left_by_a_restart_before_any_work`: a two-hour-old `verify` row, stop flag already up, so no work runs; the row is `{state, updated_at}` idle afterwards.
  - `test_merge_pass_clears_a_row_left_by_a_restart_before_any_work`: a two-hour-old `mux` row, `OUTPUT_MODE=nonsense` so the pass stops on its configuration error before any stage and writes nothing else; no stage log exists, the exit is 1 with `FATAL`, and the row is idle with a newer `updated_at`. Only the write at the start of the pass can have done that.
- **New tests fail without the fix.** With this round's `gen_loop.sh` and `merge_pass.sh` changes reverted (`git apply -R`, then re-applied), `tests/test_healthz_heartbeat.py tests/test_run_status.py` give `4 failed, 50 passed`: the three K1/K2 generate tests above and the merge K2 test. With the fix: `28 passed` for `tests/test_run_status.py` and 26 for the heartbeat file (all pass). The once-per-wait test passes either way by design: it guards against writing idle on every check.
- **Gate and suites** (the web code and browser tests are unchanged this round):
  - `ruff check .` → `All checks passed!`; `ruff format --check` clean on both test files.
  - `python -m pytest -p no:cacheprovider -o addopts=""` (`.venv/bin` first on PATH): `5187 passed in 272.07s` (run before two comment-only line wraps of the last tests, which I re-ran: `tests/test_healthz_heartbeat.py` 26 passed).
  - `procoder check --paths-from <git diff --name-only origin/main...HEAD>`: `procoder gate: 8 clean, 2 unformatted, 3 unchecked, 1 out of scope, 124 hygiene finding(s) (0 blocking)`; the unformatted files are `gen_loop.sh` (only the old lines the formatter flagged in rounds 1 and 2, now at 161 to 162 and 242 to 245) and this task file. `merge_pass.sh` is formatter-clean.
  - `git diff --stat origin/main...HEAD` lists only Owns files.

### Notes

1. **Idle written before the first stage of a pass.** `merge_pass.sh` now shows `idle` from the moment a pass starts until its first `repair`, `signs` or `mux`; between those, the existing stage rows still apply. A pass that finds nothing to do ends idle, as before.
2. **`gen_status idle` at start does not write `alive_at`.** The first sign of life of a pass is still the pass-start heartbeat, as in round 2.

## Round 4 (fix round 3: `#/runs` overflowed sideways on a phone in CI)

**Outcome:** the "Now running" table now wraps long names, so `#/runs` cannot push the page wider than a phone, and a new browser test pins it. Done on the same branch (commit `fix(runs): Now running wraps long names ...`); nothing pushed. I could not reproduce CI's 3 px with the fixture's short names (the failing `shell.spec.ts:133` passes here, before and after), but I reproduced the same overflow with long names and fixed the cause.

### What changed

- `web/src/pages/Runs.svelte`: `.runs-now th, .runs-now td` get `overflow-wrap: anywhere`, and the status badge inside the table may wrap (`white-space: normal`; the shared `.badge` is nowrap, which made "stale since <date and time>" the widest cell). Nothing else in the page or in `app.css` changed; `shell.spec.ts` is untouched.
- `web/tests/browser/runs.spec.ts`: one new test, `a long show and episode name in Now running wrap instead of scrolling the page sideways on a phone`. It mocks `/api/runs/current` with an 80-character show and a 140-character episode name (and a merge episode with no space to break at), sets a 320 px viewport, and asserts `document.documentElement.scrollWidth - window.innerWidth <= 0`, then runs axe.

### Evidence (verified)

- **Reproduced before the fix:** the new test failed on desktop with `#/runs overflows by 471px`. The cause: the "Now running" table sits outside `.table-scroll` and its cells were unbreakable, so a long name widened the table to 777 px at a 320 px viewport (measured with `getBoundingClientRect`: the table, `right=791`).
- **After the fix:** `npx playwright test runs.spec.ts shell.spec.ts -g "long show|sideways"` → `4 passed` (new test and `shell.spec.ts:133`, desktop and mobile). The browser tests serve `web/dist`, so I ran `npm run build` before them (my first run after the CSS edit still failed for that reason).
- **Web gates:** `npx prettier --check src tests/browser *.ts *.json *.html` → "All matched files use Prettier code style!"; `npm run check` → `0 ERRORS 0 WARNINGS`; `npm test` → `tests 121, pass 121, fail 0`; `npm run build` → `✓ built`.
- **Full browser suite**, three runs with `PLAYWRIGHT_CHROMIUM_EXECUTABLE=<chromium-1252> npx playwright test` (the suite is now 252 tests):
  - run 1: `250 passed, 2 failed` (`nav.spec.ts:36` desktop, `review.spec.ts:5` mobile);
  - run 2: `251 passed, 1 failed` (`review.spec.ts:5` mobile);
  - re-run of `nav.spec.ts review.spec.ts` alone: `21 passed, 1 failed` (`review.spec.ts:5` desktop); and `review.spec.ts --project=desktop --retries=0` alone: `1 passed`.
  - Every run passed `runs.spec.ts` (including the new test) and `shell.spec.ts:133` in both projects.

### Not green, and why I think it is not this change

`review.spec.ts:5` ("human review workspace keeps real workflow semantics") and once `nav.spec.ts:36` fail intermittently on this machine in full runs, in a different project each time, and pass when run alone. The `review.spec.ts` failure I looked at is `getByRole('status')` expecting "1 choice saved" within 5 s on the review inbox, nothing to do with Runs. I also saw it as flaky in round 2, before this change. CI ran the same suite and reported only the `#/runs` failure, so I treat it as a slow-machine flake. I have not run the suite on `origin/main` to prove it.

Not run this round: the Python suite and `procoder check` (no Python or shell file changed since round 3).

## Review

e09e6db reviewer @ code-reviewer: REJECT, verdict file reviews/20261214-run-status-healthz/reviewer-e09e6db.json

- [blocker] `.procoder/todo/20261214-run-status-healthz.md`: `git-ro rev-parse HEAD` returned `a2c5ca463ac8f71d8d8a735e3cbe8b62fc50e0c1` (`chore(todo): 20261214-run-status-healthz round 2 checked by lead, to review`), which does not match the brief's `REVIEW_SHA=e09e6dbd6b6966a39b1a3188947af474b40941e0`. Stopped per `reviewer.md` scope rule (`git diff e09e6dbd6b6966a39b1a3188947af474b40941e0..HEAD` is empty; re-dispatch with `REVIEW_SHA=a2c5ca463ac8f71d8d8a735e3cbe8b62fc50e0c1` if `HEAD` is intended).

34f8275 reviewer @ code-reviewer: PASS, verdict file reviews/20261214-run-status-healthz/reviewer-34f8275.json

cb19a46 critic @ critic: REJECT, verdict file reviews/20261214-run-status-healthz/critic-cb19a46.json

Checked at `cb19a46`: git-ro HEAD matches REVIEW_SHA and the criteria hash matches. The reviewer's PASS is at `34f8275`, which differs from HEAD only in this task file. It has no findings, so there is nothing to confirm or refute. The earlier reviewer REJECT at `e09e6db` was a SHA mismatch, not a finding.

What I ran myself, with HOME in a temp dir (the worktree stayed clean):

- The full Python suite: `python -m pytest` gave 5182 passed, and the temp HOME stayed empty.
- The new and changed Python tests (healthz, run status and heartbeat tests): 66 passed.
- Web: `npm test` gave 121 passed, and prettier is clean on the four changed web files. `tests/browser/runs.spec.ts` gave 26 passed on desktop and mobile, axe checks included.
- Criterion 7, in a scratch copy of HEAD with `gen_loop.sh`, `common.py`, `review_server.py` and `generate.py` taken from `8f63707`: `tests/test_healthz_heartbeat.py` gives 21 failed, 1 passed. On HEAD it all passes.
- Owns: every changed file is in Owns, and the `tests/test_review_server.py` hunks touch only healthz tests.
- Read through: `heartbeat()` (`mkstemp`, `chmod 0644`, `os.replace`, temp file removed on any failure), `_write_json_whole`, `_run_row`, which keeps only whitelisted text and number fields, and `handle_healthz`'s `max(last_sweep_end, alive_at)`.
  - The route is registered as `user`, and auth is decided on the bare path, so a query string doesn't change the role.
  - `merge_pass.sh` exports `PYTHONPATH` before `run_status`, and its soft stop `break`s through to the final idle write.

**Ways I tried to break it**

1. **A schedule window that closes mid-pass:** this shows a stale running row, finding K1 below.
2. **A restart or soft stop mid-stage:** this leaves the old row in place, finding K2.
3. **Torn or unreadable files:** a non-dict, a boolean or a non-numeric `alive_at`/`updated_at` reads as unknown or is ignored. The writes use temp file plus replace in the same directory, and a failed write leaves the old document. No issue found.
4. **Liveness masking:** a hung stage stops writing `alive_at`, so `/healthz` goes 503 after the threshold. `alive_at` can't hide `roots_readable` or `order_file_present`. No issue found, but see K3.

**Findings**

- **K1 (should-fix), `gen_loop.sh:100-111` (`wait_for_window`, called per show at `:378`):** a schedule window that closes mid-pass leaves the Generate row on the show it last started.
  - Reproduced by driving the real `gen_loop.sh` through the test harness. The stub generate closes the window and queues a second show, and the loop then waits on the closed window.
  - The status file then holds `{"show": "Other", "stage": "generate", ...}`.
  - The Runs page reads "running · Other · generate" for 45 minutes, then "stale since …", for as long as the window stays shut. With a nightly window, that is most of every day, on a healthy builder.
  - Fix round 1 changed `/healthz` for exactly this case and set the 45-minute threshold so a healthy state never reads stale. The Runs page should agree.
  - Fix: write `gen_status idle` (or a waiting state) when `wait_for_window` finds the window closed, plus a test.
  - The same write covers a boot straight into a closed window.
- **K2 (info, outside Owns), `container_run.sh`:** status files survive a container restart.
  - After a restart or a soft stop mid-stage, each row shows the stage from before the restart until its loop writes again.
  - For merge that can be up to `MERGE_INTERVAL`, or a whole closed `MERGE_WINDOW`, so it shows "stale since". For generate it lasts until the first stage starts.
  - A boot-time reset of both files to idle or unknown belongs in `container_run.sh`, which is outside Owns. This one is for the lead.
- **K3 (info), `review_server.py`, `handle_healthz`:** the threshold is still 3 × `RESCAN_INTERVAL`, and `alive_at` moves only per episode, per stage, every window check (capped at 600 s) and every 300 s of the idle wait.
  - With a short `RESCAN_INTERVAL` (600 s gives a 30-minute threshold), one long episode goes 503 while it is being transcribed. That could be a CPU-fallback transcription or a film.
  - This coupling predates the branch, and the default of 18 h is safe. It is worth a sentence in the release docs.

**Criteria:** 1 to 8 met by my own runs. REJECT on K1 only.

c08dd54 reviewer @ code-reviewer: PASS, verdict file reviews/20261214-run-status-healthz/reviewer-c08dd54.json

bb27e40 critic @ critic: PASS, verdict file reviews/20261214-run-status-healthz/critic-bb27e40.json

Re-checked at `bb27e40`: git-ro HEAD matches REVIEW_SHA and the criteria hash matches. Since my REJECT the code has changed only in `gen_loop.sh`, `merge_pass.sh` and two test files (`c728791..HEAD`). The reviewer's PASS at `c08dd54` has no findings, and HEAD differs from it only in the task file.

What I ran myself, with HOME in a temp dir (it stayed empty, and the worktree stayed clean):

- The full Python suite: `python -m pytest` gave 5187 passed.
- `tests/test_run_status.py`, `tests/test_healthz_heartbeat.py` and `tests/test_review_server.py`: 173 passed.
- My K1 probe from round 2, unchanged, against the real `gen_loop.sh`: the stub generate closes the window mid-pass and queues a second show. The loop waits three times on the closed window, and the status file now reads `{"state": "idle", "updated_at": …}`.
- The new tests, in a scratch copy of HEAD with `gen_loop.sh` and `merge_pass.sh` taken from `cb19a46`: 4 failed (the three generate K1/K2 tests and the merge K2 test), 50 passed. On HEAD they all pass.

**My round 2 findings**

- **K1 (should-fix): fixed.** `wait_for_window` writes `gen_status idle` once per wait, on the first closed check, and `alive_at` still moves on every check.
  - When the window opens, the next stage write replaces the idle row.
  - A boot straight into a closed window also reads idle, through the same write and through the pre-loop idle write.
- **K2 (info): fixed inside Owns.** `gen_loop.sh` writes idle once before its main loop, and `merge_pass.sh` writes idle at the top of every pass, before the configuration checks.
  - One case is left over, outside Owns and as accepted: with `MERGE_WINDOW` set and closed at boot, `container_run.sh` skips `merge_pass.sh`, so a merge row left mid-stage stays until the window opens. `MERGE_WINDOW` is empty by default.
- **K3 (info):** unchanged, as the lead decided.

**What else I tried**

- **Do the early idle writes go to a different directory?** They run before `apply_runtime_env` and the merge settings export, and `HEARTBEAT_PATH` is a stored setting. But `container_run.sh` exports container-scope stored settings at boot, and `HEARTBEAT_PATH` is in that scope, so the early writes and the stage writes use the same directory. No issue.
- **Does `updated_at` creep forward during a long closed window?** No: the idle row is written once per wait. The inode test pins that, and an idle row is never stale anyway.
- **Does a merge pass show idle before its first stage?** Yes, which is accurate: no stage is running then.

**Findings:** none that block. **Criteria:** 1 to 8 met.

95cbace reviewer @ code-reviewer: PASS, verdict file reviews/20261214-run-status-healthz/reviewer-95cbace.json

85a775c critic @ critic: PASS, verdict file reviews/20261214-run-status-healthz/critic-85a775c.json

Re-checked at `85a775c`: git-ro HEAD matches REVIEW_SHA and the criteria hash matches. Since my PASS at `bb27e40`, the only code change is `web/src/pages/Runs.svelte` (+9) and `web/tests/browser/runs.spec.ts` (+22). The reviewer's PASS at `95cbace` has no findings, and HEAD differs from it only in the task file.

**Is CI's 3 px really fixed?** The coder couldn't reproduce it, so I tried in scratch copies of `bb27e40` and HEAD, with the dist built, at 320 px on `#/runs` with the shell test's queued request. To stand in for CI's narrower font set, I forced DejaVu Sans through a constructed stylesheet; the page's CSP refuses inline styles, which is correct.

- `bb27e40`, default fonts: no overflow, and the Now running table ends at 313 px (7 px of slack).
- `bb27e40`, DejaVu Sans: **overflows by 3 px, with the table ending at 323**, which is exactly CI's failure.
- `bb27e40`, DejaVu Sans with a stale row: overflows by 177 px, because the nowrap "stale since …" badge holds the table open.
- HEAD, in all three cases: no overflow, and the table ends at 306. With `overflow-wrap: anywhere` the cells' min-content width drops, so the table shrinks to fit whatever the font.

So the cause is the one the coder fixed, and CI's 3 px is reproduced and gone.

**Runs on HEAD** (HOME in a temp dir; the worktree stayed clean):

- `runs.spec.ts` and `shell.spec.ts`: 46 passed, desktop and mobile, including `shell.spec.ts:133` and the new test.
- `npm test`: 121 passed. prettier is clean on both files, and `npm run check` reports 0 errors and 0 warnings.
- I didn't rerun the Python suite: no Python or shell file changed since bb27e40, where it gave 5187 passed.

**Findings**

- **N1 (nit), `web/tests/browser/runs.spec.ts:261`:** the new test seeds running rows only, so the `.badge` `white-space: normal` half of the fix is untested. A stale row in that test would pin it; above, that case is the 177 px overflow.

The flaky `review.spec.ts:5` and `nav.spec.ts:36` are outside this change, and both pass in CI.

**Criteria:** 1 to 8 met.
