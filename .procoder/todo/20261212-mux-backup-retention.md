# feat(mux): backup retention is a setting, and a free-space floor prunes the oldest backups early

Status: open
Created: 2026-12-12
Type: code
Assigned: coder@claude sonnet (code-coder3)
Reason: built the mux backup in task 1 (PR #72); same files.
Owns: mux.py (backup retention and pruning only), merge_pass.sh (prune call only), settings_registry.py (two new rows), tests/test_mux_backup.py, tests/test_settings_registry.py, tests/test_settings_registry_scan.py, .procoder/todo/20261212-mux-backup-retention.md (Result only)
Checkout: /home/xena/work/code/DubTitlerr-backupret, branch `feat/mux-backup-retention`, from origin/main b80a915

## Description

In mux mode, each muxed video keeps `.<name>.dubtitlerr-orig`, a hardlink to the original, for a fixed 14 days (`BACKUP_KEEP_DAYS`, `mux.py:123`; pruned by `prune_backups`, `mux.py:173`). Once the muxed file replaces the original, that backup holds the original's full size on disk. 0.4.0 bumps `TEXT_VERSION`, so an existing mux library re-muxes once. The user's library is 3.24 TiB on a pool with 3.9 TiB free, so 14 days of backups could fill it, and other services share that pool. User decision (option a): make retention a setting and add a free-space floor.

1. **`MUX_BACKUP_DAYS`:** an integer from 0 to 365, default 14, replacing the constant. `0` means delete the backup as soon as the mux has succeeded and been verified. Pruning keeps backups younger than N days, as today. A bad value is fatal before any stage, as `OUTPUT_MODE` is.
2. **`MUX_BACKUP_MIN_FREE_PCT`:** a number from 0 to 50, default 10; `0` turns it off. At the start of each merge pass (where pruning runs now), and before each new backup is made: when the filesystem holding a backup has less free space than this percentage, delete backups on that filesystem oldest first until it is above the floor, or none are left. Never delete:
   - a backup held by a pending `mux-recovery` marker (today's rule);
   - the backup of the video being muxed right now.

   Log one line per deleted backup, naming why ("below free-space floor"). If the floor still can't be reached, log it once per pass and carry on: the existing `has_room` check already pauses muxing when space runs out.
3. **Settings registry:** add a row for each, with help text that says what is lost: a deleted backup can't restore the original video.
4. **Visible defaults:** the pass logs the effective values once.

Out of scope: sidecar mode (it makes no backups), docs and CHANGELOG (release docs pass), and everything not in Owns.

### House rules

- **Checkout:** the worktree above, with `.venv` and `web/node_modules` linked. Commit only on that branch; never push, rebase or switch branches.
- **Commits:** Conventional Commits. No AI-attribution trailer (the procoder gate blocks it).
- **Task file:** write only under `## Result`.
- **Gate before Result:** `procoder check` on your changed files reports 0 BLOCKING; `python -m pytest -q` passes with `.venv/bin` first on PATH. Paste each outcome.
- **Each behaviour** lands with a test that fails without it (show the failing run).
- **No locking:** AGENTS.md:12. Don't add flock, fcntl or O_EXCL.
- **Public repo:** write nothing private here.
- **Outside Owns:** escalate in Result, don't fix.

## Acceptance criteria

- [ ] `MUX_BACKUP_DAYS` replaces the constant: the default 14 behaves as before, `0` deletes the backup right after a verified mux, and a bad value is fatal before any stage (tests).
- [ ] Below `MUX_BACKUP_MIN_FREE_PCT`, backups on that filesystem are deleted oldest first until it is above the floor, never one held by a recovery marker or the current mux's; each deletion is logged; `0` turns it off (tests, with free space faked).
- [ ] Both settings have registry rows with honest help text, and the effective values are logged once per pass (tests).
- [ ] Gate and full suite pass (paste outputs); `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

## Result

**Outcome:** all four criteria are met on `feat/mux-backup-retention`. Gate: 0 blocking. Full suite: 5106 passed.

### What changed

- `mux.py`: `BACKUP_KEEP_DAYS` is gone. `backup_days()` (`MUX_BACKUP_DAYS`, whole days 0-365, default 14) and `backup_min_free_pct()` (`MUX_BACKUP_MIN_FREE_PCT`, 0-50, default 10, `nan`/`inf` refused) raise `ValueError` on a bad value; `backup_settings_line()` names the effective values and which are defaults. `prune_backups` uses the setting. New `enforce_free_space_floor(roots, protect, report)`; `process()` calls it right before `make_backup` (protecting this video's own slot) and `_drop_backup_if_not_retained` deletes the backup after a successful, verified mux when `MUX_BACKUP_DAYS=0` (after the stamp and finalize, so a failed mux keeps it). `main()` is fatal (exit 2) on a bad value in both the mux run and `--prune-backups`; the prune run logs the values once, then ages out and then floor-prunes.
- `merge_pass.sh`: the `--prune-backups` call now stops the pass (FATAL, exit 1) when `mux.py` exits 2, before any stage; any other failure still only warns.
- `settings_registry.py`: rows `MUX_BACKUP_DAYS` (int 0-365, 14) and `MUX_BACKUP_MIN_FREE_PCT` (float 0-50, 10), both `merge` / `next_merge_pass`, category output. Help says what is lost: a deleted backup can no longer restore the original video.
- Tests: `tests/test_mux_backup.py` (+51 tests), `tests/test_settings_registry.py` (+ rows, help, range tests and the `FIRST_WAVE` list).

### Evidence

- **Suite:** `python -m pytest -p no:cacheprovider -o addopts="" -q` → `5106 passed in 222.09s`, rc=0 (before the final lint-only commit; afterwards `test_mux_backup.py`, `test_mux.py`, `test_settings_registry.py` → `196 passed`).
- **Gate:** `procoder check --paths-from <git diff --name-only origin/main...HEAD>` → `5 clean, 1 unformatted, 0 unchecked, 0 out of scope, 70 hygiene finding(s) (0 blocking)`. The one unformatted file is the task file itself. First run found 2 long lines and an unused variable in my new code; fixed in the last commit.
- **Criterion 1:** default 14 → `test_the_default_14_days_keeps_the_backup_after_a_mux`, `test_prune_keeps_backups_younger_than_the_setting` (30/20 kept, 30/31 and 1/2 and 0/0.001 deleted, 365/364 kept); `0` → `test_days_zero_deletes_the_backup_right_after_a_verified_mux` (the backup exists while the original is replaced, gone after) and `test_days_zero_keeps_the_backup_when_the_mux_does_not_succeed`; bad values → `test_backup_days_rejects_anything_else` (`-1`, `366`, `14.5`, `abc`, `1e2`, `nan`, `0x10`), `test_a_bad_value_is_fatal_for_mux_main_and_the_prune_call`, and `test_a_bad_value_stops_the_merge_pass_before_any_stage` (the real `merge_pass.sh`: rc 1, FATAL, no `### assemble`).
- **Criterion 2** (free space faked through `_fs_free_pct`): oldest first until above the floor (`test_below_the_floor_the_oldest_backups_go_first_until_it_is_cleared`: 4% → 7 → 10, two deleted, log lines name the reason); recovery marker kept; protected current backup kept; a backup still sharing an inode with a live file kept; only the filesystem below the floor touched; `0` off; above the floor nothing; unreachable floor warned once per pass and not by the per-backup call; `test_a_new_backup_makes_room_first_without_touching_its_own_slot` drives `process()` and checks the other video's older-than-newest backup goes while this video's own (older) slot survives and is replaced.
- **Criterion 3:** `test_mux_backup_settings_have_rows_with_honest_help` and `test_mux_backup_settings_validate_their_range`; `test_the_pass_logs_the_effective_values_once` (real `merge_pass.sh`: exactly one `backup retention:` line with the values); `test_the_defaults_are_14_days_and_a_10_percent_floor` (`(default)` marked).
- **Each fails without it:** reverting `mux.py`, `merge_pass.sh`, `settings_registry.py` → `44 failed, 21 passed` in `tests/test_mux_backup.py` (the failures include every new behaviour test); the 2 registry-row tests fail the same way without the rows.
- **Diff scope:** `git diff --name-only origin/main...HEAD` → the task file, `merge_pass.sh`, `mux.py`, `settings_registry.py`, `tests/test_mux_backup.py`, `tests/test_settings_registry.py`: all in Owns. (`tests/test_settings_registry_scan.py` needed no change; it passes.)

### Judgement calls and escalations

1. **A backup with `st_nlink > 1` is never floor-deleted.** It still shares an inode with the live video (a refused or interrupted mux), so deleting it frees nothing and drops the only safety copy. Not in the task text; the criteria allow it ("until above the floor or none are left" counts only backups that free space).
2. **Where the per-backup check looks for backups:** `MERGE_ROOTS` if set, else `MUX_ROOTS` (default `/data/Media/Anime Library`). `merge_pass.sh` runs `mux.py` per episode and does not export its default root, so with `MERGE_ROOTS` unset in the environment the per-backup check can look at the wrong tree and find nothing. The pass-start prune uses the pass's real roots and always works. Exporting `MERGE_ROOTS` in `merge_pass.sh` would fix it but is outside "prune call only" and would also change the defaults of `repair.py` and `dub_signs_merge.py`; your call.
3. **The floor check only walks a root when its filesystem is already below the floor**, so a healthy pool costs one `statvfs` per episode, not a library walk. A root spanning several mounts is judged by its own mount.
4. **Hardlink backups free space only after the mux replaces the original.** The floor therefore counts a backup as reclaimable only once it stands alone. During the first re-mux of a large library the free space still falls by one original per episode until the floor starts deleting the oldest; `has_room` remains the hard stop.
5. `MUX_BACKUP_DAYS=0` also deletes every leftover backup at the next pass start (age is always over 0 days), except those held by a recovery marker.

### Round 2

Lead decision on escalation 2 done; escalations 1, 3, 4, 5 accepted as built.

**What changed:** `merge_pass.sh`: the per-episode call is now `MUX_ROOTS="$ROOT" python3 "$APP/mux.py" --apply "$stem.$ext"`. The variable is set for that one command only; nothing is exported, so `repair.py` and `dub_signs_merge.py` do not see it. (`mux.py`'s `HL_ROOTS`, the only other thing that follows `MUX_ROOTS` by default, is unused elsewhere in the file.) Test: `tests/test_mux_backup.py::test_the_pass_hands_its_root_to_the_per_episode_mux_call_only`.

**Evidence**
- The test runs the real `merge_pass.sh` over a library holding two backups. The app's `mux.py` is a wrapper that removes `MERGE_ROOTS` from its own environment first (the script itself needs `MERGE_ROOTS` to find its root), runs the real prune call, and for the per-episode call runs the real `floor_roots()` and `enforce_free_space_floor()` with free space faked. Result: `floor_roots=[<the pass's root>] deleted=1`, the oldest backup is gone and the newer one kept; `repair.py` and `dub_signs_merge.py` both record `MUX_ROOTS=None`.
- Fails without the change: with the `merge_pass.sh` line reverted, `floor_roots=['/data/Media/Anime Library'] deleted=0` (1 failed).
- Gate: `procoder check --paths-from <git diff --name-only origin/main...HEAD>` → `5 clean, 1 unformatted, 0 unchecked, 0 out of scope, 70 hygiene finding(s) (0 blocking)` (the unformatted file is the task file).
- Touched and neighbouring tests: `tests/test_mux_backup.py tests/test_merge_pass.py tests/test_mux.py tests/test_sidecar_output.py tests/test_merge_pass_app_dir.py` → `294 passed`. I did not rerun the full suite; the change is one environment variable on one command, and the full suite passed (5106) at the previous commit.

**Escalations:** none. A user who sets `MUX_ROOTS` themselves now has it overridden for the per-episode call (per the lead's decision); `mux.py` only reads it there for the floor check, since it is given an explicit video path.
