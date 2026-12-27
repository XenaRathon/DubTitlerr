# feat(state): census, import, export and prune with byte-exact rollback

Status: closed 2026-12-27
Created: 2026-12-24
Type: code
Review: full
Route: none
Story: #255 part 2 (sprint 017)
Assigned: coder2 (code-coder2)
Reason: moves every episode's state; must be reversible.
Owns: state_store.py (or a new CLI module), tests/, docs/wiki (one section), changelog.d/, Dockerfiles only if needed, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-state2, branch `feat/state-store-migrate`
User decision (2026-12-23): fix rounds after rejections are pre-approved.

## Description

Read `~/work/code/.team/roles/coder.md`, `AGENTS.md`, `/home/xena/.agents/skills/test-driven-development/SKILL.md`, `/home/xena/work/code/.team/research/state-store-design.md` (Migration and story 2) and the critic nits comment on #255 (fix those that matter before anything writes through the store: dangling-symlink filesystem check, corruption surfacing, lexical containment). Off by default: the pipeline still reads and writes files. All destructive commands are dry-run unless told to apply. User decision: proven on a copy of a real library before any switch-over.

Test first. Gate: module tests, full suite once, `git diff --name-only origin/main | PATH=<venv>:$PATH procoder check --paths-from -` (venv /home/xena/work/code/DubTitlerr/.venv). One `## Result` heading, leave the evidence section empty, Conventional Commits, no AI trailers, don't push. Then `echo done > /home/xena/work/code/.team/notes/state-migrate.done`.

## Acceptance criteria

- [x] Import then export reproduces every file byte for byte, with modification times.
- [x] An interrupted import resumes; deliverables, backups and recovery markers are never touched.
- [x] After import and export, no episode is re-transcribed.

## Evidence

<!-- close-gate:begin sha256=282a2feb300450f0aa2be74ccd3fb5a57a4a586d4644e36ba54f877ec85479fa -->

Head: ce03feccfd3caf6e85cb443f199b7945662ed166
Criteria sha256: fd356b2bc26cbb20ac8f5887f2a0301f04a42476520b426898fe893a60dee150

- reviewer: code-reviewer; review_sha 4c0a526293c7370ac5fea5fdbf62fd6a44660e96; verdict PASS; file /home/xena/work/code/.team/reviews/20261224-state-store-migrate/reviewer-4c0a526.json; findings: 0 blocker, 0 should-fix, 0 nit, 2 info
- critic: critic; review_sha 4c0a526293c7370ac5fea5fdbf62fd6a44660e96; verdict PASS; file /home/xena/work/code/.team/reviews/20261224-state-store-migrate/critic-4c0a526.json; findings: 0 blocker, 0 should-fix, 2 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52142538062/job/161234607968 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52142538062/job/161234608385 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52142538062/job/161234608464 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/161234824439                         |
| docs-drift                      | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52142539290/job/161234606660 |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52142539431/job/161234606990 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52142539431/job/161234606734 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52142539431/job/161234607004 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52142539431/job/161234607117 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52142539431/job/161234606970 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52142539431/job/161234606997 |

<!-- close-gate:end -->

## Result

Implemented the state-store migration CLI in `state_store.py` (commits `a4d3b79` tests, `3c3582a` implementation, `1caf85d` docs/changelog, `7b71886` literal busy_timeout fix), still off by default and not imported by the pipeline.

- `census ROOT [--json]` inventories the twelve sidecar kinds and parked `.stale` sidecars without creating or touching `STATE_DB`.
- `import ROOT [--apply] [--json]` is dry-run by default; with `--apply` it imports each episode's dependencies first and `.dubtitles.done` last, commits each row before unlinking its verified legacy file, resumes an interrupted import from committed rows, and stops with a conflict error instead of overwriting a newer or different file. Deliverables, mux backups, recovery markers and foreign `.bak`/`.tmp` files are never touched.
- `export ROOT [--apply] [--kind K] [--json]` is dry-run by default and restores rows byte for byte with their recorded mtime and mode; `--kind` limits the export to one kind.
- `prune ROOT [--apply] [--json]` is dry-run by default and drops episodes whose video is gone.
- Critic safety nits fixed: dangling `STATE_DB` symlinks resolving onto network/FUSE are refused, SQLite page corruption is surfaced with `STATE_DB` at connect time without enabling WAL, and `resolve_path` refuses symlinks escaping the library root while allowing internal symlinks.
- `docs/wiki/Reference.md` state-store section and `changelog.d/state-store-migrate.md` updated.

### Evidence

- `tests/test_state_store_migrate.py` (new, committed first at `a4d3b79`): round trip byte/mtime/mode, safety files untouched, no re-transcription after export (`common.stamp_valid` + `generate.partition_todo`), dry-run no-write for census/import/export/prune, `--kind words` export, idempotency and conflict, interrupted import resume with `.done` imported last, prune candidates/apply, dangling symlink, page corruption, missing-table WAL refusal, symlink containment. Initially failed on the missing `census`/`import`/`export`/`prune` commands.
- `PATH="$HOME/work/code/DubTitlerr/.venv/bin:$PATH" python -m pytest -q tests/test_state_store.py tests/test_state_store_migrate.py`: 56 passed.
- `PATH="$HOME/work/code/DubTitlerr/.venv/bin:$PATH" python -m pytest -q`: exit 0 (`/tmp/state-migrate-full2.log`; only the pre-existing `tests/test_repair_transport_retry.py:267` thread `IndexError` warning).
- `ruff format --check` and `ruff check state_store.py tests/test_state_store_migrate.py`: clean.
- `git diff --name-only origin/main | PATH="$HOME/work/code/DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -`: exit 0, `5 clean, 0 unformatted, 0 unchecked, 0 out of scope, 20 hygiene finding(s) (0 blocking)` (`/tmp/state-migrate-gate-final.txt`).

### Round 2 fixes

Fixed the reviewer findings from `reviewer-ccda942.json` (commits `9ec32b9` tests first, `d74451d` implementation, `841a587` docs/changelog, `ed25b30` merge of `origin/main`).

- S1: `prune` now matches video extensions case-insensitively in the episode's parent directory and skips/reports paths that resolve outside the library root (`InvalidRelpath`) instead of treating them as missing and deleting their rows.
- S2: `connect` now runs `_check_integrity` before `_enable_wal` on an existing schema version 1 database, so a refused corrupt database keeps its original journal mode.
- N1: added same-size, same-mtime, different-bytes conflict tests, including one with no checksum metadata so the direct payload comparison is exercised.
- N2: `prune --apply` on a missing `STATE_DB` now exits 1 naming `STATE_DB` as not found, matching `export --apply`.
- N3: added a DELETE-mode tail-data-page corruption test that requires `quick_check` to surface the error and asserts the on-disk journal mode stays DELETE with no `-wal` file.

#### Round 2 Evidence

- Failing tests committed first at `9ec32b9`; before the fix they failed on prune candidates/rows, the missing-database exit code, and the WAL switch after corruption.
- `PATH="$HOME/work/code/DubTitlerr/.venv/bin:$PATH" python -m pytest -q tests/test_state_store.py tests/test_state_store_migrate.py`: 65 passed (after merge of `origin/main`).
- `PATH="$HOME/work/code/DubTitlerr/.venv/bin:$PATH" python -m pytest -q`: exit 0 (`/tmp/state-migrate2-full.log`; only the pre-existing `tests/test_repair_transport_retry.py:267` thread `IndexError` warning).
- `ruff format --check` and `ruff check state_store.py tests/test_state_store_migrate.py`: clean.

- `git diff --name-only origin/main | PATH="$HOME/work/code/DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -`: exit 0, `5 clean, 0 unformatted, 0 unchecked, 0 out of scope, 26 hygiene finding(s) (0 blocking)` (`/tmp/state-migrate2-gate.txt`).

### Round 3 fixes

Fixed the critic findings from `critic-c40d7ed.json` (commits `033fa6e` tests first, `2179568` implementation, `8935308` docs/changelog, `e025bce` merge of `origin/main`).

- B1: export writes each row back at the original path spelling recorded in `meta.legacy_path` (so NFD show and episode names round-trip byte for byte and no NFC duplicate folder appears); `prune` locates directories component by component matching NFC-normalised names on both sides and matches video names after NFC and casefolding. Names that are not valid UTF-8 are skipped and reported as skipped by census/import, and `canonical_relpath` rejects them with `InvalidRelpath` so export/prune cannot bind surrogates to SQLite.
- S1: `prune` refuses to plan or apply when no episode video is found at all or more than 10% of episodes would be removed, with `--force` to override, guarding an unmounted library.
- S2: `_unlink_verified` now re-checks inode, size and mtime before unlinking and keeps the file on any change; apply commands refuse while an unexpired `episode_leases` row is held; the wiki now tells operators to stop the container before `import --apply` or `export --apply`.
- S3: invalid UTF-8 names no longer raise uncaught `UnicodeEncodeError`; the CLI catches SQLite/Unicode errors and prints a `state_store: error:` line without a traceback.
- N1: added tests for skipping a symlinked state file, keeping a file replaced between read and unlink, and reporting a symlinked show folder in census skipped output. Also restored parent directory mtimes and recorded/restored file uid/gid where permitted.

#### Round 3 Evidence

- Failing tests committed first at `033fa6e`; before the fix they failed on NFD round trip/prune, invalid UTF-8 skip/rejection, prune missing-library and >10% guards, append-before-unlink, symlinked show folder reporting, and active-lease refusal.
- `PATH="$HOME/work/code/DubTitlerr/.venv/bin:$PATH" python -m pytest -q tests/test_state_store.py tests/test_state_store_migrate.py`: 75 passed (after merge of `origin/main`).
- `PATH="$HOME/work/code/DubTitlerr/.venv/bin:$PATH" python -m pytest -q`: exit 0 (`/tmp/state-migrate3-full.log`; only the pre-existing `tests/test_repair_transport_retry.py:267` thread `IndexError` warning).
- `ruff format --check` and `ruff check state_store.py tests/test_state_store_migrate.py`: clean.

- `git diff --name-only origin/main | PATH="$HOME/work/code/DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -`: exit 0, `5 clean, 0 unformatted, 0 unchecked, 0 out of scope, 41 hygiene finding(s) (0 blocking)` (`/tmp/state-migrate3-gate.txt`).

### Round 4 fixes

Fixed the reviewer findings from `reviewer-213d1e0.json` (failing tests first at `f5f0929`, fix at `a96c03c`, merged `origin/main` at `02dbb22`).

- **A (migration lease for the whole apply):** all apply commands (`import`, `export`, `prune`) now acquire a migration lease row in `episode_leases` for every affected episode at the start of `--apply`, with owner `state-migrate`, a unique token and a 300 s expiry. The row is renewed before each file and before export/prune row work; if another owner replaces or expires the lease, the command raises `StateStoreError` and leaves the remaining legacy files and rows in place. Active leases still refuse the command before acquisition, expired leases for the affected episodes are replaced, and the lease rows are released in a `finally` block. A pipeline lease acquisition now conflicts with the migration lease for the whole run instead of racing a one-time check.
- **B (verify current bytes before unlink):** `_unlink_verified` now receives the imported bytes, opens the file with `O_NOFOLLOW`, checks dev/inode/size/mtime with `fstat`, reads the current bytes and compares them with the imported payload, then re-checks `lstat` identity before unlinking. A same-size, same-mtime in-place overwrite is kept and reported as changed.
- **C (export exit on skipped rows):** `export` exits 1 whenever `result["skipped"]` is non-empty (dry-run or `--apply`) as well as on a dry-run mismatch, so a scripted rollback cannot mistake a skipped row for a successful restore.
- Docs and changelog updated for migration leases, byte verification and export exit status.

#### Round 4 Checks

- Failing tests committed first at `f5f0929`; before the fix they failed on missing migration lease rows, same-size/same-mtime rewrite before unlink, external lease replacement mid-import, export lease rows and export skipped exit status.
- `PATH="$HOME/work/code/DubTitlerr/.venv/bin:$PATH" python -m pytest -o addopts="" -q --disable-warnings --tb=short tests/test_state_store_migrate.py tests/test_state_store.py` -> 80 passed.
- Full suite after merging `origin/main`: `PATH="$HOME/work/code/DubTitlerr/.venv/bin:$PATH" python -m pytest -o addopts="" -q --disable-warnings --tb=short` -> 6977 passed, 1 skipped, 2 warnings in 423.36s (`/tmp/state-migrate4-full2.log`).
- `ruff format --check` and `ruff check state_store.py tests/test_state_store_migrate.py`: clean.
- Gate: `git diff --name-only origin/main | PATH="$HOME/work/code/DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -` -> exit 0, `5 clean, 0 unformatted, 0 unchecked, 0 out of scope, 49 hygiene finding(s) (0 blocking)` (`/tmp/state-migrate4-gate2.txt`).

### Round 5 fixes

Fixed reviewer-`c7dd898` S1 and N1 (failing tests first at `d17e0d4`, fix at `fa89dfe`).

- **S1 (per-episode leases for long runs):** the up-front refusal now checks only affected episodes. Import and export take each episode's lease when the loop reaches that episode's entries/rows; prune takes it when the delete loop reaches each candidate. The lease token is re-checked and renewed immediately before the destructive action (import unlink, export write, prune `DELETE`) and released after the episode. Expiry alone no longer aborts: if token and owner still match, the row is renewed so runs past the 300 s TTL finish. A changed token or owner raises `MigrationLeaseLost`, skips that episode, reports it in `skipped` and `lease_skips`, completes the rest, and exits non-zero.
- **N1 (lease re-check tests):** added tests for the import re-check just before `_unlink_verified`, prune's token re-check just before `DELETE`, a fake clock past the TTL for import/export/prune, per-episode lease scope, and mid-run takeover for each command.
- `docs/wiki/Reference.md` and `changelog.d/state-store-migrate.md` describe the per-episode lease behaviour.

#### Round 5 Checks

- Failing tests committed first at `d17e0d4`; before the fix the fake-clock import/export runs failed at E02, prune held all episode leases during scan, and the mid-run takeover tests failed on missing JSON/aborted runs.
- `PATH="$HOME/work/code/DubTitlerr/.venv/bin:$PATH" python -m pytest -o addopts="" -q tests/test_state_store_migrate.py tests/test_state_store.py` -> 89 passed in 0.96s.
- Full suite: `PATH="$HOME/work/code/DubTitlerr/.venv/bin:$PATH" python -m pytest -o addopts="" -q --disable-warnings` -> 6986 passed, 1 skipped, 2 warnings in 410.99s (`/tmp/state-r5-full.log`).
- `ruff format --check` and `ruff check state_store.py tests/test_state_store_migrate.py`: clean.
- Gate: `git diff --name-only origin/main | PATH="$HOME/work/code/DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -` -> exit 0, `5 clean, 0 unformatted, 0 unchecked, 0 out of scope, 58 hygiene finding(s) (0 blocking)` (`/tmp/state-r5-gate.txt`).

### Round 6 fixes

Fixed the container gap and the newest critic verdict findings on `b210e81`.

- **Container image:** added `state_store.py` to the `Dockerfile.builder` `COPY` list so `census`/`import`/`export`/`prune` run in the container; added a root-module copy test in `tests/test_dockerfile_copy.py` with explicit exceptions `conftest.py` (pytest harness) and `glossary_audit.py` (standalone admin CLI).
- **N1 (crashed migration lease):** `_refuse_active_leases` now names a crashed `state-migrate` lease and the wait/delete remedy (e.g. "wait for up to 300 s ... or delete the state-migrate row"), and `docs/wiki/Reference.md` documents the 300 s delay and immediate retry by deleting the row.
- **N2 (dry-run readonly):** `_open_readonly` now calls `_check_local_filesystem` and opens an idle WAL database with `immutable=1` (falling back to `mode=ro` only when uncheckpointed WAL bytes exist), so dry-run planning creates no `-wal`/`-shm` sidecars and works in a read-only config directory; `Reference.md` notes the fallback sidecar behavior.
- **N3 (unreadable directories):** `_scan_legacy` passes an `onerror` handler to `os.walk` and reports unreadable directories in `skipped`; `Reference.md` updated.
- **N4 (vanished file):** `import_library` now records a `_read_legacy` failure in `errors` and continues in apply mode instead of aborting the whole import; `Reference.md` and the changelog updated.
- **I1/open reviewer N1:** added `test_import_renews_its_own_expired_lease_and_finishes` (one file read advances the fake clock past `MIGRATION_LEASE_TTL`, the run still finishes and releases the lease).

#### Round 6 Checks

- Failing tests committed first at `874e44a`: `7 failed, 1 passed` (root module copy missing `state_store.py`, crashed-lease refusal text, dry-run sidecars, read-only config dir, network `STATE_DB` dry-run refusal, unreadable directory skip, vanished-file apply continue; the expiry-renewal test passed as a pre-existing-behaviour check).
- Module tests: `PATH="$HOME/work/code/DubTitlerr/.venv/bin:$PATH" python -m pytest -o addopts="" -q --disable-warnings tests/test_dockerfile_copy.py tests/test_state_store_migrate.py tests/test_state_store.py` -> `105 passed in 1.45s`.
- Full suite: `pytest -o addopts="" -q --disable-warnings` -> `6994 passed, 1 skipped, 3 warnings in 334.76s`, exit 0.
- `ruff check` and `ruff format --check` clean on `state_store.py` and both test files.
- Gate (`git diff --name-only origin/main...HEAD | PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -`): exit 0, `6 clean, 0 unformatted, 0 unchecked, 1 out of scope, 68 hygiene finding(s) (0 blocking)`.
- Commits: `874e44a` tests first; `75d6e08` fix + docs/changelog; branch not pushed.

#### Escalations

- None.

### Round 7 fixes

Fixed reviewer-f96f0a3 N1 and N2.

- **N1 (unreadable directory exit code):** added `_has_unreadable_skip`; `census` and `import` now exit 1 whenever `skipped` contains an `unreadable directory` entry, so a partial scan/migration cannot look complete. `docs/wiki/Reference.md` updated; census test now expects rc 1 and a new `import` test covers dry-run and `--apply`.
- **N2 (lease refusal wording):** a `state-migrate` lease refusal now says it is from another migration run (still running, or crashed) and states when it expires; it suggests waiting for it to finish or expire, then deleting the state-migrate row. `Reference.md` updated to match.

#### Round 7 Checks

- Failing tests committed first at `b0c9c6a`: `3 failed` (refusal wording missing "another migration run"/"still running"/"expires"; census returned 0 for unreadable directory; import dry-run returned 0 for unreadable directory).
- Module tests: `106 passed in 1.53s` (`tests/test_dockerfile_copy.py`, `tests/test_state_store_migrate.py`, `tests/test_state_store.py`).
- Full suite: `6995 passed, 1 skipped, 1 warning in 348.18s`, exit 0.
- `ruff check` and `ruff format --check` clean on `state_store.py` and the changed test file.
- Gate (`git diff --name-only origin/main...HEAD | PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -`): exit 0, `6 clean, 0 unformatted, 0 unchecked, 1 out of scope, 69 hygiene finding(s) (0 blocking)`.
- Commits: `b0c9c6a` tests first; `9bad513` fix + docs; branch not pushed.

#### Escalations

- None.

## Review

ccda942 reviewer @ reviewer: REJECT, verdict file reviews/20261224-state-store-migrate/reviewer-ccda942.json
criteria 3/3 met

1. [S1] `state_store.py:1079` — should-fix: prune() treats both InvalidRelpath (symlink resolving outside root) and case-variant video extensions (e.g. .MKV, .MP4, .M4V) as missing videos and deletes their DB rows on --apply. Verified in mktemp -d probes: (1) with root/Show symlinked to outside/ containing Ep01.mkv, resolve_path raises InvalidRelpath, prune() continues with present=False, and returns candidates=['Show/Ep01']; (2) with Show/Ep01.MKV (which generate.py:2156 recognizes via fn.lower().endswith(VIDEO_EXTS)), checking only lowercase ('.mkv', '.mp4', '.m4v') on Linux returns candidates=['Show/Ep01']. Either case causes irreversible row deletion (and re-transcription) under prune --apply. Skip/report InvalidRelpath entries instead of pruning them, and match video extensions case-insensitively inside the parent directory (or check case-folded directory entries).
2. [S2] `state_store.py:438` — should-fix: connect() runs _enable_wal() before _check_integrity() on an existing schema version 1 database. Verified in a mktemp -d probe: a DELETE-mode user_version=1 DB with valid schema tables and a zeroed 500-byte tail data page raises StateStoreError from quick_check, but its on-disk journal_mode is mutated from DELETE to 'wal' before the error is raised. Run _check_integrity(conn, target) before _enable_wal(conn, target) when version == SCHEMA_VERSION so a refused corrupt database is not modified.
3. [N1] `state_store.py:831` — nit: The conflict test (tests/test_state_store_migrate.py:284) changes payload, size and mtime_ns together, so the drop_conflict_check mutant removing 'if row["payload"] != data:' still passes all 11 tests. Add a same-size, same-mtime, different-bytes conflict case so payload comparison is covered directly.
4. [N2] `state_store.py:1066` — nit: prune --apply on a missing STATE_DB silently exits 0 with removed=0, whereas export --apply exits 1 with 'STATE_DB=... not found'. Verified via CLI subprocess.
5. [N3] `tests/test_state_store_migrate.py:130` — nit: In test_a_page_corrupt_database_is_refused_at_connect_naming_state_db, mutating page 2 triggers SQLite's own DatabaseError even when _check_integrity's quick_check assertion is disabled (drop_corrupt_quick_check mutant passed 11/11). Adding a DELETE-mode tail-data-page corruption test verifies both quick_check surfacing and that journal_mode stays DELETE (see S2).
6. [I1] `state_store.py:1155` — info: Checks: git-ro HEAD equals ccda942fe30fce6ded511b30e21083a4aed1f38e; criteria_sha256 matches fd356b2b...; git-ro status clean before render. Off-by-default verified via git-ro grep state_store -- '_.py' '_.sh' (only state_store.py and tests/test_state_store*.py). common.VIDEO_EXTS == ('.mkv', '.mp4', '.m4v'). Tests: test_state_store.py + test_state_store_migrate.py 56/56 (0.77s). CLI subprocess checks: export dry-run mismatch exits 1 with mismatched=1. Mutants against HEAD: drop_mtime_restore, drop_mode_restore, done_first failed 1 test each; drop_conflict_check and drop_corrupt_quick_check passed 11/11 (N1, N3). Full suite and procoder check were not re-run in this review.

c40d7ed reviewer @ reviewer: PASS, verdict file reviews/20261224-state-store-migrate/reviewer-c40d7ed.json
criteria 3/3 met

1. [I1] `state_store.py:1057` — info: Round 1 findings resolved: S1 (prune InvalidRelpath skip + case-insensitive video extension matching via os.scandir), S2 (connect checks integrity before _enable_wal on schema v1 DBs), N1 (same-size/same-mtime different-payload tests, with and without sha256 meta), N2 (prune --apply raises StateStoreError on missing STATE_DB), and N3 (DELETE-mode tail-page corruption test verifies header bytes 18:20 stay \x01\x01 and no -wal file is created). Note: _episode_video_state uses entry.is_file() (follows symlinks) and catches OSError as skipped, so a dangling symlink is prunable while an unreadable dir or valid symlinked video is kept.
2. [I2] `tests/test_state_store_migrate.py:404` — info: Checks: git-ro HEAD equals c40d7ed95984005154aa4f188e534b51f2105c0e; criteria_sha256 matches fd356b2b...; git-ro status clean before render. Commit structure: 9ec32b9 test-only (+148), d74451d strictly scoped (state_store.py +45/-16), 841a587 docs (+6/-4), ed25b30/0249f75 pure origin/main merges, c40d7ed docs. pytest test_state_store.py + test_state_store_migrate.py: 65 passed in 0.86s. Red-check on ccda942:state_store.py: symlink skip, all 4 uppercase extensions (.MKV/.MP4/.M4V/.Mkv), missing-DB prune --apply, and delete_mode tail-page WAL check all fail. Mutants against HEAD: drop_conflict_check (1 failed), drop_corrupt_quick_check (1 failed), wal_before_integrity (1 failed), lowercase_only_prune (4 failed). Full suite and procoder check were not re-run in this review.

213d1e0 reviewer @ code-coder3 (acting reviewer): REJECT, verdict file reviews/20261224-state-store-migrate/reviewer-213d1e0.json
criteria 3/3 met

1. [A] `state_store.py:993` — should-fix: The active-lease refusal is a single check at the start of import/export/prune (also lines 1164 and 1332) and no migration lease or lock is acquired. Probe in a mktemp -d library: pre-create the episodes row for Show/Ep, start import --apply with no lease, then insert an unexpired episode_leases row while the first _read_legacy is running; import never re-checks, returns 0, imports both words and done, and unlinks both files while the lease is held. A pipeline starting mid-apply is neither refused nor locked, so it can still race sidecar writes or lose its .done stamps.
2. [B] `state_store.py:933` — should-fix: _unlink_verified compares only dev/inode, size and mtime_ns; it never verifies the current bytes. Probe: give Ep.dubtitles.words.json payload AAAA with a fixed mtime, overwrite it in place with BBBB (same size) and restore the same mtime between _read_legacy and unlink; the fresh lstat matches, so import returns 0, commits the old AAAA payload, and deletes the file now holding BBBB. This drops the changed state the safeguard is meant to keep (for example on a coarse-mtime media filesystem or any writer restoring mtime); compare current bytes or a hash, or hold an exclusive lock, before unlinking.
3. [C] `state_store.py:1183` — should-fix: export_library catches InvalidRelpath for a row, appends it to skipped, and main returns 0 for every apply run regardless of skipped (line 1499; dry-run also ignores skipped). Probe: import Show/Ep, then replace the Show directory with a symlink to an outside directory and run export --apply --json; it returns exit 0 with written 0, files [], and both rows skipped, restoring no files (the previous behavior raised StateStoreError and exited 1). A scripted rollback sees success while the .done stamp is missing and the pipeline re-transcribes.

c7dd898 reviewer @ code-reviewer: REJECT, verdict file reviews/20261224-state-store-migrate/reviewer-c7dd898.json
criteria 1/2 met; not met: 2 (The round-3 safety findings are fixed: the byte check before unlink (B), the non-zero export exit on skips (C), and lease refusal for the whole run instead of a one-time check (A). But the lease scheme makes any import or export apply that runs longer than MIGRATION_LEASE_TTL (300 s) fail partway (S1). Migrating a real library, the purpose of this story, is then not reliable in one run.)

1. [S1] `state_store.py:1035` — should-fix: _acquire_migration_leases gives every affected episode a lease expiring at start + 300 s. _verify_migration_lease renews only the lease of the episode it is about to touch, and raises 'migration lease for <ep> expired; leaving legacy files in place' when that episode's lease has already expired. Every episode not reached within the first 300 s therefore has an expired lease when the loop gets to it, and the run aborts. Probe on a git-archive copy: a three-episode library, with a fake clock advancing 30 s per legacy file read (450 s per episode). import --apply returns 1 after E01 with 'migration lease for Show/Season 1/Show - S01E02 expired', leaving all 30 legacy files of E02 and E03 in place. export --apply on the same store also returns 1 at E02, the same way. In real use the trigger is total elapsed time, not slow files. A library of 1,362 published episodes with about 6 to 12 sidecars each is several thousand files, each needing a read, an artifact commit, a lease UPDATE commit and an unlink. That passes 300 s easily, and certainly on the sshfs media mounts the README describes. Every apply then stops after about five minutes with an error that blames a lost lease. Resuming works, so the operator has to rerun import N times; rolling back with export stops halfway with exit 1. The export error message also says 'leaving legacy files in place', which is wrong for export. Fix: renew all of this run's leases at once (UPDATE episode_leases SET renewed_at=?, expires_at=? WHERE token=?), or check the token and owner and treat expiry as a takeover only when the token changed. Add a test that advances the clock past MIGRATION_LEASE_TTL across episodes.
2. [N1] `state_store.py:1114` — nit: Two of the new lease checks have no test. (1) Deleting the second _verify_migration_lease call in import (the one just before _unlink_verified) still passes all 35 migrate tests; only the call before the read is exercised. So a lease taken over during put_artifact would not be caught by any test if that line regressed. (2) Replacing prune's token re-check before DELETE (line 1467) with 'if False' also passes all tests. The B fix (byte comparison) and the C fix (exit 1 on skipped) each fail a test when reverted.
3. [I1] `.procoder/todo/20261224-state-store-migrate.md:1` — info: Checks: git-ro HEAD = c7dd8982b212c95d5f54b6a943ef768f0bada481; criteria hash matches fd356b2b...; the branch's own commits since 213d1e0 are f5f0929 (tests), a96c03c (fix: state_store.py, changelog fragment, Reference.md) and c7dd898 (task file); the rest arrive through origin/main merges 02dbb22 and e480de2. Reviewer-213d1e0 findings: A fixed (apply holds an episode_leases row per affected episode and re-checks the token; test 845 covers a takeover); B fixed (_unlink_verified re-reads the bytes through an O_NOFOLLOW fd and compares them, and test 820 fails when the comparison is removed); C fixed (main returns 1 when export has skipped rows, and a test fails on the old exit). episode_leases cascades on episodes delete (schema line 133), so prune's deletes do not trip the foreign key.

1bda8af reviewer @ code-reviewer: PASS, verdict file reviews/20261224-state-store-migrate/reviewer-1bda8af.json
criteria 3/3 met

1. [N1] `state_store.py:1052` — nit: The 'expiry alone is not a takeover' renewal is untested. Mutant: making check_and_renew also raise when the stored expires_at <= now (the old abort-on-expiry rule) passes all 44 migrate tests. The new TTL tests advance 80 s per file, and the lease is renewed before every file, so no single episode ever sees an expired lease. My probe shows the current code handles a 400 s file correctly. Add a test where one file read (or write) takes longer than MIGRATION_LEASE_TTL and the run still finishes, so a regression to abort-on-expiry is caught.
2. [I1] `.procoder/todo/20261224-state-store-migrate.md:111` — info: For the lead: the Result has '#### Round 4 Evidence' (line 95) and '#### Round 5 Evidence' (line 111) subheadings. Evidence-like heading lines can make close-gate refuse the task file at close. The round-check hook also reports 3 REJECT verdicts since the last user decision. Checks: git-ro HEAD = 1bda8af6658e022c898c2e30b7dd646fefaf72a9; criteria hash fd356b2b... matches. d17e0d44 is tests first, fa89dfe7 is the fix, 1bda8af6 is the task file. Design note, not a defect: _refuse_active_leases still refuses the whole run up front when any affected episode is leased at the start; only leases taken after the start are skipped per episode.

b210e81 critic @ critic: PASS, verdict file reviews/20261224-state-store-migrate/critic-b210e81.json
criteria 3/3 met
prior findings: reviewer-ccda942/S1 fixed, reviewer-ccda942/S2 fixed, reviewer-ccda942/N1 fixed, reviewer-ccda942/N2 fixed, reviewer-ccda942/N3 fixed, reviewer-ccda942/I1 confirmed, reviewer-c40d7ed/I1 confirmed, reviewer-c40d7ed/I2 confirmed, reviewer-213d1e0/A fixed, reviewer-213d1e0/B fixed, reviewer-213d1e0/C fixed, reviewer-c7dd898/S1 fixed, reviewer-c7dd898/N1 fixed, reviewer-c7dd898/I1 confirmed, reviewer-1bda8af/N1 confirmed, reviewer-1bda8af/I1 fixed

1. [N1] `state_store.py:1124` — nit: A hard-killed import leaves its own migration lease row, and _refuse_active_leases (state_store.py:988) then refuses the whole rerun for up to MIGRATION_LEASE_TTL (300 s) with 'STATE_DB=... has 1 active episode lease(s) (state-migrate); stop the pipeline or clear leases before import'. Probe: after a completed import I restored one committed legacy file and inserted an episode_leases row with owner state-migrate expiring now+300 (the state a SIGKILL mid-import leaves); `import ROOT --apply` exited 1 with that message, and dry-run `import ROOT` at line 1124 also exited 1. The message blames a pipeline that is not running, there is no CLI way to clear a lease, and docs/wiki/Reference.md:97 and :105 say the commands 'refuse to start if any affected episode has an unexpired row' and 'resumes after a crash' without saying a crashed run's own lease delays the resume by up to 5 minutes. Fail-closed and self-healing, so not blocking: suggest naming the crashed migration lease and the wait in the refusal text (or saying to delete the row), and adding one sentence to the state-store section of Reference.md.
2. [N2] `state_store.py:854` — nit: _open_readonly has two gaps against the dry-run promises. (1) The DB created by import --apply stays in WAL mode, so a dry-run export/prune/import using mode=ro makes SQLite create state.db-wal (0 bytes) and state.db-shm (32768 bytes) in the STATE_DB directory: probe confirmed both files appear while the state.db hash is unchanged, and with the config dir mode 0555 dry-run export and prune fail with 'STATE_DB=... is not a usable SQLite database: attempt to write a readonly database' instead of planning. (2) It skips _check_local_filesystem, so a dry-run does not refuse a STATE_DB on a network/FUSE mount as the module docstring and Reference.md promise (connect() at line 485 does). Suggest calling _check_local_filesystem in _open_readonly and noting the -shm/-wal sidecars (or opening immutable when no writer is active).
3. [N3] `state_store.py:785` — nit: _scan_legacy uses os.walk(root_abs, followlinks=False) with no onerror, so os.walk silently skips a directory it cannot read. Probe as uid 1000: a library with Show/E1.dubtitles.done, Show/E1.dubtitles.words.json and Show/Locked (mode 000)/E2.dubtitles.done gives `census ROOT --json` exit 0 with files 2, episodes 1, skipped [], dropping E2 with no error or skip entry. An operator inventory before import can then under-count the migration scope while the skipped list implies full coverage. Suggest passing an onerror that appends the directory to skipped with the OSError text, the way symlinked directories are reported at line 791.
4. [N4] `state_store.py:1150` — nit: In apply mode a legacy file that disappears between the scan and its read raises StateStoreError from _read_legacy and aborts the whole import instead of being reported and skipped. Probe: two simultaneous `import ROOT --apply` runs on a three-file library; the first imported 3 files and exited 0, the second exited 1 with 'cannot read legacy state file .../Show/E1.dubtitles.done: [Errno 2] No such file or directory'; artifacts rows were 3 and no leases were left, so nothing was lost. Not the reverse order (the leases stop the unlink side), but a vanished file (another run, or a manual cleanup) could be recorded as skipped and the run continue, like the dry-run branch at line 1150 already does.
5. [I1] `.procoder/todo/20261224-state-store-migrate.md:1` — info: Checks: git-ro HEAD = b210e81e67bcfd25e663580fb116f28b4db47693 matches REVIEW_SHA; close-gate --criteria-hash matches fd356b2b...; the checkout was clean before render. Reviewer-1bda8af reviewed 1bda8af6; diff 1bda8af6..HEAD is the task file only (the two h4 verification subheadings renamed to Checks, plus the rendered reviewer block). diff origin/main...HEAD is 5 files: state_store.py +1098/-14, tests/test_state_store_migrate.py new (1276 lines), docs/wiki/Reference.md, changelog.d/state-store-migrate.md, task file. Tests on the git-archive copy at HEAD: `pytest -q tests/test_state_store_migrate.py tests/test_state_store.py` 89 passed in 1.27s. Probes run: round trip and safety files, dry-run library unchanged, crashed-writer WAL read-only read (2 rows visible, exit 0), active-lease refusal and expiry, concurrent imports, chmod 000 dir, read-only config dir, crashed-lease resume. Prior reviewer findings: ccda942 S1/S2/N1/N2/N3 fixed, 213d1e0 A/B/C fixed, c7dd898 S1/N1 fixed, 1bda8af/N1 still open (expiry-alone renewal test absent; code handles a 400 s file per reviewer probe and my reading of _verify_migration_lease at line 1036), 1bda8af/I1 fixed for the h4 headings; the remaining h3/h4 lines named Evidence in the Result are allowed by close-gate (only h1/h2 heading-shaped lines refuse). Did not re-run the full test suite or procoder check in this review.

f96f0a3 reviewer @ code-reviewer: PASS, verdict file reviews/20261224-state-store-migrate/reviewer-f96f0a3.json
criteria 3/3 met

1. [N1] `state_store.py:1738` — nit: An unreadable directory is only a SKIPPED line: import exits 0 (and the census test asserts rc == 0). Probe: with the only season folder unreadable, 'import --apply' prints 'imported: 0 ... SKIPPED Show/Season 1: unreadable directory: Permission denied' and returns 0, so a script or operator that checks the exit code takes the migration as complete while that folder was never imported. Nothing is lost, because the legacy files stay in place, but before a later story reads state only from STATE_DB this should count as a failure: put unreadable directories under errors, or exit 1 when any skip has that reason.
2. [N2] `state_store.py:1026` — nit: The new refusal says the state-migrate lease is 'from a crashed migration run' and offers 'delete the state-migrate row' even when that run is alive. Probe: a second import started while the first is mid-run gets exactly this message, and the first then finishes with rc 0. Deleting the row is safe, since the live run's _verify_migration_lease raises MigrationLeaseLost and skips that episode, but the advice is wrong for the common case of two runs started by mistake. Say 'from another migration run (still running, or crashed)' and suggest waiting first.
3. [I1] `state_store.py:878` — info: immutable=1 tells SQLite the file cannot change. If a writer checkpoints into the main database while a dry run reads it, the dry run can see a torn page and fail with a malformed-database error, or plan from mixed data. It is a dry run only, a non-empty -wal falls back to mode=ro, and the pipeline does not write STATE_DB yet, so this is acceptable now; revisit when a live writer exists. Checks: git-ro HEAD = f96f0a3abd0681bb182abe80b409f1228eae5c25; criteria hash fd356b2b... matches; 874e44a3 is tests first, 75d6e085 is the fix.

d49c215 reviewer @ code-reviewer: PASS, verdict file reviews/20261224-state-store-migrate/reviewer-d49c215.json
criteria 3/3 met

1. [I1] `state_store.py:854` — info: _has_unreadable_skip matches on the reason text's prefix 'unreadable directory', which ties the exit code to the wording in walk_error. A later rewording would silently bring back exit 0, though the census and import exit tests would catch it. A skip 'kind' field would be sturdier. Checks: git-ro HEAD = d49c215f2e9cd3d0b81feb55506ecf6da91eb5b5; criteria hash fd356b2b... matches; b0c9c6a4 is tests first, 9bad5130 is the fix.

6865828 critic @ critic: PASS, verdict file reviews/20261224-state-store-migrate/critic-6865828.json
criteria 3/3 met
prior findings: reviewer-d49c215/I1 confirmed

1. [N1] `state_store.py:789` — nit: walk_error records every os.walk error with the reason 'unreadable directory: <strerror>', so a failure other than a permission error is also classified as unreadable and forces census/import exit 1. Probe: an onerror(FileNotFoundError(2, 'No such file or directory', 'Show/Gone')) call, the state a directory removed during the walk produces, makes `census ROOT --json` exit 1 with skipped {'path': 'Show/Gone', 'reason': 'unreadable directory: No such file or directory'}. On a library being curated, a show or season folder removed mid-scan then yields a misleading reason and a non-zero exit. Fail-closed, so nit: suggest keeping the 'unreadable directory' reason for EACCES/EPERM and naming a vanished directory differently.
2. [N2] `state_store.py:1763` — nit: prune's exit code still ignores its skipped list, so round 7's unreadable-directory rule covers census and import only. Probe (uid 1000): after import of an episode whose season folder is then chmod 000, `prune ROOT --json` and `prune ROOT --apply --json` both exit 0 with skipped [{'relpath': 'Show/Season 1/Show - S01E01', 'reason': 'cannot scan parent directory: [Errno 13] Permission denied ...'}] and removed 0. Rows are kept (safe) and the skip is printed in text and JSON, but a script that checks the exit code takes the prune as complete while an episode directory could not be inspected. Suggest exit 1 when skipped holds an unreadable or cannot-scan reason, as census and import now do.
3. [I1] `.procoder/todo/20261224-state-store-migrate.md:1` — info: Checks: git-ro HEAD = 68658282ad295221a0f34bd1a860390f8cff0b5b matches REVIEW_SHA; close-gate --criteria-hash on the task file gives fd356b2b... matching the brief; checkout clean before render. Reviewer-d49c215 reviewed d49c215f; d49c215f is an ancestor of 68658282 and diff d49c215f..68658282 is the 4-line rendered reviewer block in the task file. diff b210e81..68658282 is 7 files: Dockerfile.builder (+1 line, state_store.py in the COPY), tests/test_dockerfile_copy.py (+16, new root-module copy test with conftest.py and glossary_audit.py exceptions), state_store.py (+53/-14), tests/test_state_store_migrate.py (+171), docs/wiki/Reference.md, changelog.d/state-store-migrate.md, task file. The three areas the brief names: image list includes state_store.py, whose imports are stdlib only, and the new copy test fails when a root module is added or state_store.py is dropped from COPY; census/import exit 1 on an unreadable directory (also when the root itself is chmod 000, skip path '.') while a symlinked-directory skip keeps exit 0; the refusal says 'from another migration run (still running, or crashed) and expires in up to N s ... delete the state-migrate row' for import, export and prune, drops the expiry clause for a NULL expiry, and falls back to the pipeline wording when owners include a non-migration lease. Commits b0c9c6a and 874e44a are tests first; red-check at b0c9c6a fails the 3 round-7 tests. Mutants at HEAD each fail tests: _has_unreadable_skip forced False (2), lease wording branch disabled (1), vanished-file raise restored (1), state_store.py dropped from Dockerfile COPY (1), extra root .py file (1), immutable flag removed (2), network filesystem check removed (1). Dry-run export on an idle WAL database created no -wal/-shm sidecars; a database with a pending -wal opened through the mode=ro fallback and then hit the active-lease refusal as designed. ruff check and ruff format --check clean on the 3 changed Python files. Did not run the full suite, an image build, or procoder check.

9fbe75f reviewer @ code-reviewer: PASS, verdict file reviews/20261224-state-store-migrate/reviewer-9fbe75f.json
criteria 3/3 met

1. [I1] `web/src/review.ts:1` — info: The gate over the 40 files the merge brought in reports 1 blocking item: web/src/review.ts 'NOT checked - typescript-eslint is not installed', because my git-archive copy has no node_modules. That is release code already on main, not this branch's, and it is unverified here. Checks: git-ro HEAD = 9fbe75fe1dbc5ef9b6e3eff8ad7877a29e9a406e; criteria hash fd356b2b... matches.

7c24281 critic @ critic: PASS, verdict file reviews/20261224-state-store-migrate/critic-7c24281.json
criteria 3/3 met
prior findings: reviewer-9fbe75f/I1 confirmed

1. [N1] `state_store.py:789` — nit: Carried over from critic-6865828/N1, still open because state_store.py is unchanged since 68658282: walk_error records every os.walk error with the reason 'unreadable directory: <strerror>', so a failure other than a permission error is also classified as unreadable and forces census/import to exit 1. An onerror(FileNotFoundError) call, the state a directory removed during the walk produces, yields skipped {'path': 'Show/Gone', 'reason': 'unreadable directory: No such file or directory'} and a non-zero exit on a library being curated. Fail-closed, so nit: suggest keeping the 'unreadable directory' reason for EACCES/EPERM and naming a vanished directory differently.
2. [N2] `state_store.py:1763` — nit: Carried over from critic-6865828/N2, re-confirmed at HEAD: prune's exit code ignores its skipped list. Probe (uid 1000) on the archive copy: import one episode, chmod 000 its season folder, `prune ROOT --apply --json` returns rc 0 with removed 0 and skipped [{'relpath': 'Show/Season 1/Show - S01E01', 'reason': 'cannot scan parent directory: [Errno 13] Permission denied ...'}]. Rows are kept and the skip is printed in text and JSON, but a script that checks the exit code takes the prune as complete while an episode directory could not be inspected. Suggest exit 1 when skipped holds an unreadable or cannot-scan reason, as census and import now do.
3. [I1] `.procoder/todo/20261224-state-store-migrate.md:1` — info: Checks: git-ro HEAD = 7c24281edccfec285420e9eabaf814d275020a5e matches REVIEW_SHA; close-gate --criteria-hash gives fd356b2b... matching the brief; checkout clean before render. Reviewer-9fbe75f reviewed 9fbe75fe, and diff 9fbe75fe..7c24281e is the 11-line task-file reviewer block only. Merge 9fbe75fe of origin/release/v0.5.0 (b50477dc) has true merge base e480de29; the only file both sides changed is docs/wiki/Reference.md, merged with no conflict and no manual resolution (show --remerge-diff is empty), and the merged file keeps both the release hunks and the branch's State store section (lines 81-126). diff b50477dc..7c24281e is the branch's 7 files. state_store.py imports only the stdlib, so the release's common.py changes (contain_under, find_video root and case handling) do not touch it; common.stamp_valid and generate.partition_todo are unchanged. Tests on a git-archive copy at 7c24281e: tests/test_state_store_migrate.py tests/test_state_store.py tests/test_dockerfile_copy.py tests/test_common.py -> 202 passed in 1.58s. Probes on that copy: (P1) round trip and safety files as in the criteria entries; (P2) unreadable folder makes census and import exit 1; (P3) state-migrate lease refusal names another migration run and expiry; (P4) prune skips a show folder symlinked outside the root; (P5) census skips it as a symlinked directory. Reviewer-9fbe75f/I1 confirmed: no web/node_modules in the archive copy and web/src/review.ts changed only in release commit 2f7bb9e1; with the main repo's node_modules symlinked into the copy, node --test tests/review.test.mjs passed 9/9 and svelte-check reported 0 errors and 0 warnings, but the typescript-eslint gate was not run with the pinned 8.76.0. Did not re-run the full Python suite or procoder check.

4c0a526 reviewer @ code-reviewer: PASS, verdict file reviews/20261224-state-store-migrate/reviewer-4c0a526.json
criteria 3/3 met

1. [I1] `state_store.py:39` — info: For the lead, on the pr295-refresh escalation: main added .dubtitles.pending.json, which KINDS/KIND_SUFFIXES (state_store.py:39-72) and Reference.md:99 ('the twelve sidecar kinds') do not cover. Today that is safe. Census, import, export and prune ignore the marker, so it stays in the media tree, and the probe round trip is byte- and mtime-exact with delivery states unchanged. Between import and export, an episode with a sidecar and a matching marker reads as 'work' to merge_pass, while delivered episodes read as 'awaiting-regeneration' with no words to replay, so they are held, not re-transcribed. The gap matters only when a later story makes STATE_DB the source of truth: the marker would be the one per-episode state file left in the tree. Recommend recording that as an issue against the switch-over story rather than widening this PR's schema now.
2. [I2] `.procoder/todo/20261224-state-store-migrate.md:1` — info: Checks: git-ro HEAD = 4c0a526293c7370ac5fea5fdbf62fd6a44660e96 = REVIEW_SHA; status clean; close-gate --criteria-hash = fd356b2b... matches. Since 7c24281 the first-parent history is two origin/main merges (6d761b84, 4c0a5262) plus task-file commits. show --remerge-diff shows no hunk resolution in either merge (only the pr295-refresh task file differs). Reference.md keeps the branch's State store section (line 91) beside main's pending-marker rows, with no conflict markers. diff origin/main HEAD is the branch's 8 files. Full suite on the merged head with the project venv: 7266 passed, 1 skipped, 402 s. procoder check was not re-run here; it hung on the two reviews before this one today, and the refresh coder's commit hook also timed out at 2 min. The refresh coder's own gate run on a temporary copy reported 0 blocking. Open critic-7c24281 nits N1 (walk_error reason for a vanished directory) and N2 (prune exit code ignores skips) are unchanged and still open.

4c0a526 critic @ critic: PASS, verdict file reviews/20261224-state-store-migrate/critic-4c0a526.json
criteria 3/3 met
prior findings: reviewer-4c0a526/I1 confirmed, reviewer-4c0a526/I2 confirmed

1. [N1] `state_store.py:789` — nit: Carry-over of critic-7c24281/N1, still open (state_store.py unchanged): walk_error labels every os.walk error, including FileNotFoundError for a directory removed mid-walk, as 'unreadable directory' and forces census/import exit 1. Fail-closed; naming a vanished directory separately would avoid confusing exits during library curation.
2. [N2] `state_store.py:1763` — nit: Carry-over of critic-7c24281/N2, still open (state_store.py unchanged): prune exits 0 even when skipped entries report unreadable or cannot-scan parent directories, so an exit-code check treats an incomplete scan as complete. Suggest exit 1 when skipped holds scan/permission failures.
