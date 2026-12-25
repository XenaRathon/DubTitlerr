# feat(state): census, import, export and prune with byte-exact rollback

Status: open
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

- [ ] Import then export reproduces every file byte for byte, with modification times.
- [ ] An interrupted import resumes; deliverables, backups and recovery markers are never touched.
- [ ] After import and export, no episode is re-transcribed.

## Evidence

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
