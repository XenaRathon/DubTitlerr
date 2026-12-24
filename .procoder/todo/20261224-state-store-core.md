# feat(state): core SQLite state store and CLI skeleton (not wired in)

Status: open
Created: 2026-12-24
Type: code
Review: full
Route: none
Story: #255 part 1 (sprint 017)
Assigned: coder3 (code-coder3)
Reason: data store that will hold every episode's state.
Owns: state_store.py, tests/test_state_store*.py, docs/wiki (one short section), changelog.d/, Dockerfiles only if the new module needs a COPY line, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-state, branch `feat/state-store-core`
User decision (2026-12-23): fix rounds after rejections are pre-approved.

## Description

Read `~/work/code/.team/roles/coder.md`, `AGENTS.md`, `/home/xena/.agents/skills/test-driven-development/SKILL.md` and `/home/xena/work/code/.team/research/state-store-design.md` (story 1 and the schema). Stdlib sqlite3, no new dependency. Nothing in the pipeline imports it yet: no behaviour change. Keys are library-root-relative (NFC, no absolute paths or `..`). WAL on local disk only; refuse network or FUSE filesystems with a clear error naming STATE_DB. Credit SaxxyToo/DubTitlerr (GPL-3.0) in the module docstring and changelog fragment.

Test first. Gate: module tests, full suite once, `git diff --name-only origin/main | PATH=<venv>:$PATH procoder check --paths-from -` (venv /home/xena/work/code/DubTitlerr/.venv). One `## Result` heading, leave the evidence section empty, Conventional Commits, no AI trailers, don't push. Then `touch /home/xena/work/code/.team/notes/state-core.done`.

## Acceptance criteria

- [ ] Schema has a version; paths that escape the library are rejected.
- [ ] Park and unpark are single transactions; two processes can write at once without losing data.
- [ ] A corrupt database or a network filesystem fails closed with a clear error.
- [ ] Nothing in the pipeline behaves differently.

## Evidence

## Result

1. **What changed.** Core SQLite state store and CLI skeleton added test-first on branch `feat/state-store-core`; nothing in the pipeline imports it, so existing behaviour is unchanged.
   - `state_store.py` (new): stdlib `sqlite3` store with `PRAGMA user_version=1`, `journal_mode=WAL`, `synchronous=FULL`, `foreign_keys=ON`, `busy_timeout=30000`; canonical NFC library-relative keys rejecting absolute/`..`/non-POSIX paths; closed 12-kind set; `live`/`parked` artifact CRUD with single-transaction `park`/`unpark`/`drop` under `BEGIN IMMEDIATE`; `unresolved` child table with per-episode seq allocation in the same transaction; `episode_leases` and `spend_entries` tables; local-disk check refusing network/FUSE mounts with an error naming `STATE_DB`; fail-closed corrupt/unknown-schema checks; online `backup` verified with `integrity_check`; CLI skeleton `init` and `backup DEST`. Credits SaxxyToo/DubTitlerr (GPL-3.0) in the module docstring.
   - `tests/test_state_store.py` (new): 39 tests covering schema/version, path rejection/NFC, kind set, CRUD, park/unpark rollback and collision, unresolved seq/cascade, foreign keys, corrupt DB, network/FUSE refusal and mountinfo parsing, online backup, thread/process concurrency and busy wait, and CLI.
   - `docs/wiki/Reference.md`: one short "State store" section.
   - `changelog.d/state-store-core.md`: Added and Contract changes (`STATE_DB`), with SaxxyToo/DubTitlerr (GPL-3.0) credit.
   - Dockerfiles untouched: no pipeline entrypoint imports the new module yet, so no COPY line is needed.
   - Merged `origin/main` (PR #254 landed during the task) as `717e202` so the gate stays scoped to this task; code commit is `7c01f03`.

2. **Evidence.**
   - Module tests (watched red before implementation; now green): `pytest tests/test_state_store.py -q -o addopts="" --disable-warnings` -> `39 passed in 0.73s`.
   - Schema version + escape rejection: `test_connect_creates_versioned_schema_and_pragmas`, `test_schema_version_newer_than_this_build_fails_closed`, `test_unversioned_schema_objects_fail_closed`, `test_paths_that_escape_or_are_not_canonical_posix_are_rejected`, `test_resolve_path_stays_under_the_library_root` pass in that run.
   - Single-transaction park/unpark + concurrent writers: `test_park_rolls_back_as_one_transaction_when_a_later_step_fails`, `test_park_and_unpark_move_the_same_row_between_slots`, `test_park_unpark_missing_and_colliding_live_fail_clearly`, `test_two_processes_append_to_one_episode_without_losing_or_duplicating_seq` (50 rows, seq 0..49), `test_two_threads_with_their_own_connections_write_without_losing_rows` (40 rows), `test_second_connection_waits_for_the_first_transaction_instead_of_failing` pass in that run.
   - Corrupt database / network filesystem fail closed: `test_corrupt_database_fails_closed_with_state_db_named`, `test_network_or_fuse_filesystem_is_refused_before_sqlite_opens` (`nfs4`, `cifs`, `fuse.sshfs`), `test_filesystem_type_classifier_blocks_network_and_fuse_but_allows_local`, `test_missing_schema_table_fails_closed_naming_state_db` pass in that run.
   - No pipeline behaviour change: `grep -rn "state_store" --include='*.py' --include='*.sh' . --exclude-dir=tests --exclude-dir=.git --exclude=state_store.py` -> `no pipeline imports`; `grep -n "state_store" Dockerfile*` -> no output; full suite `PATH=<venv>/bin:$PATH pytest -o addopts="" -q --disable-warnings` -> `6773 passed, 1 skipped, 3 warnings in 339.25s (0:05:39)` (exit 0).
   - Gate: `VENV="$(cd ../DubTitlerr/.venv && pwd)" && git diff --name-only origin/main | PATH="$VENV/bin:$PATH" procoder check --paths-from -` -> exit 0, `gate scope: adopted`, `5 clean, 0 unformatted, 0 unchecked, 0 out of scope, 33 hygiene finding(s) (0 blocking)`.
   - Commits: `git log -1 --format='%B' 7c01f03` -> `feat(state): add core SQLite state store and CLI skeleton` with no trailers or AI attribution; branch not pushed.

3. **Escalations.**
   - `STATE_DB` is a contract env var, but I did not add it to `settings_registry.REGISTRY` because `settings_registry.py` and `tests/test_settings_registry_scan.py` are outside this task's `Owns:`. `state_store.py` reads it through `STATE_DB_ENV` (same constant pattern as `spend_ledger.py`'s `MONTHLY_LIMIT_ENV`); registering it is a lead/story-8 follow-up.
   - Advisory non-blocking gate findings on `state_store.py`: `is_network_or_fuse_fstype` and `main` lack docstrings, and `connect` reports complexity 17 (>10). No blocking findings.
