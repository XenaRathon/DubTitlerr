# feat(mux): backup retention is a setting, and a free-space floor prunes the oldest backups early

Status: closed 2026-12-13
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

- [x] `MUX_BACKUP_DAYS` replaces the constant: the default 14 behaves as before, `0` deletes the backup right after a verified mux, and a bad value is fatal before any stage (tests).
- [x] Below `MUX_BACKUP_MIN_FREE_PCT`, backups on that filesystem are deleted oldest first until it is above the floor, never one held by a recovery marker or the current mux's; each deletion is logged; `0` turns it off (tests, with free space faked).
- [x] Both settings have registry rows with honest help text, and the effective values are logged once per pass (tests).
- [x] Gate and full suite pass (paste outputs); `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

<!-- close-gate:begin sha256=4159e3432c232c039ed2a388287a7d3bd01fed3bdae39645c528fdff2ee3846c -->

Head: b5d23d677c56e3d9b0e0b2a04b6313e8d93101f6
Criteria sha256: 03aaa9058187a1d9af78aca8617bc233a3cab4bbf3834369ea3f27f6a8dc22a9

- reviewer: code-coder2; review_sha 2ce4a89490c24a2e012aa3d488526c0d0a19fb86; verdict PASS; file /home/xena/work/code/.team/reviews/20261212-mux-backup-retention/reviewer-2ce4a89.json; findings: 0 blocker, 0 should-fix, 1 nit, 1 info
- critic: critic; review_sha 2ce4a89490c24a2e012aa3d488526c0d0a19fb86; verdict PASS; file /home/xena/work/code/.team/reviews/20261212-mux-backup-retention/critic-2ce4a89.json; findings: 0 blocker, 0 should-fix, 1 nit, 4 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check       | Conclusion | URL                                                                                |
| ----------- | ---------- | ---------------------------------------------------------------------------------- |
| lint        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49073215196/job/150951296254 |
| osv-scan    | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49073215196/job/150951296064 |
| review-ui   | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49073215196/job/150951296173 |
| test (3.11) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49073215196/job/150951296277 |
| test (3.13) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49073215196/job/150951296233 |

<!-- close-gate:end -->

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

## Review

6e00117 reviewer @ code-coder2 (Claude Opus): REJECT, verdict file reviews/20261212-mux-backup-retention/reviewer-6e00117.json

HEAD = REVIEW_SHA (`git-ro rev-parse HEAD` → 6e00117e…). I read the full diff of `mux.py`, `merge_pass.sh` and `settings_registry.py`, and the test changes. I probed the delete paths with the real functions in a scratch directory; the worktree stayed clean.

### Findings

**B1, should-fix: `mux.py:240` (age prune at `MUX_BACKUP_DAYS=0`) and `mux.py:258` (`enforce_free_space_floor`). Both delete a backup that is the only good copy of the original after a crash in the middle of a cross-device finalize.**

How it happens:

- On mergerfs EXDEV, `_finalize` unlinks the video (`mux.py:821`) before a multi-GB `shutil.move`.
- The `mux-recovery` marker is written only in the exception handler after a failure, so a SIGKILL, OOM or container restart during the copy leaves no marker.
- What's left is a partial (or missing) video in a new inode, and the backup with `st_nlink == 1` holding the only intact original.
- The stamp in place was written against `out` before the finalize, so it doesn't match the partial video.

Neither new path can tell this backup from one whose mux finished:

- **The age prune:** at `MUX_BACKUP_DAYS=0`, `age > 0` holds for every backup, so the next pass start deletes it. Before this change the window was 14 days; now it's the next pass.
- **The floor:** it skips only marker-held, protected and `nlink > 1` backups, so it deletes this one whenever the pool is below the floor. That is likely during exactly the large re-mux this setting is for.

Reproduced with the real `make_backup`, `prune_backups` and `enforce_free_space_floor`. I made a link backup, then simulated the crash by unlinking the video and writing a partial file in its place (backup `nlink 1`, no marker):

- `MUX_BACKUP_DAYS=0` → `prune_backups` deleted it ("0 days old, kept 0").
- `MUX_BACKUP_DAYS=14`, floor 10%, free space faked at 5% → `enforce_free_space_floor` deleted it ("below free-space floor").

In both, the original is gone. The task says `0` deletes the backup once "the mux has succeeded and been verified", and the lead's focus asks that no path delete the only copy. The pass-start prune at 0 and the floor verify nothing.

Suggested fix, within retention and pruning: delete a backup early (at `DAYS=0` in the pass-start prune, and in the floor) only when its mux is verified done. That means the stamp beside it is valid for the video now at the final path (`stamp_valid(read_stamp(stamp), video)`). Otherwise keep it and log why. A partial video fails the stamp's size check, so this case is kept. A stronger fix, outside this task's Owns: write the recovery marker before `_finalize` unlinks the video, and remove it on success. Add a test for the crash state above in both paths.

**B2, nit: `merge_pass.sh` prune call.** Any exit 2 from `mux.py --prune-backups` is reported as "bad MUX_BACKUP_DAYS or MUX_BACKUP_MIN_FREE_PCT" and stops the pass. argparse also exits 2 on bad arguments, so a usage error would be mislabelled. That's harmless today, since the call's arguments are fixed.

**B3, nit: `mux.py` `backup_days()`.** `int()` accepts `1_4` (→ 14) and non-ASCII digits (`٣` → 3) from the environment. Both are within range, so nothing breaks, but `^\d+$` with `re.ASCII` would match the "whole number" the help promises.

### What holds (verified by reading the code)

- **Current mux:** `process()` calls the floor right before `make_backup` with `protect=[backup_path(orig)]`. This video's own slot (a previous backup about to be replaced) is never deleted by it. The backup made after it is newer than everything the floor saw.
- **Recovery marker:** held in both the age prune (round 5) and the floor, with the same name derivation.
- **`nlink > 1`:** the floor skips a backup that still shares the live video's inode. Deleting it would free nothing.
- **`MUX_BACKUP_DAYS=0` after a mux:** `_drop_backup_if_not_retained` runs only on the success path, after the finalize and stamp, so a failed mux keeps its backup (tested).
- **Bad values are fatal before any stage:**
  - `merge_pass.sh` exits 1 on the prune call's exit 2. That call runs after the `OUTPUT_MODE`/`OUTPUT_SUFFIX` checks and before the stem loop.
  - `mux.main` validates both settings with the mode, before the walk.
  - The parsers reject `nan`, `inf`, ranges outside the limits and non-numbers. See B3 for odd forms they accept.
- **Floor walk:**
  - A root is walked only when its filesystem is already below the floor; above it, the cost is one `statvfs`.
  - Backups are grouped by `st_dev` and deleted oldest first by ctime, and free space is re-measured before each deletion.
  - `report=True` logs "floor not reached" once per filesystem per pass, and the per-episode call stays quiet.
  - Round 2 scopes `MUX_ROOTS="$ROOT"` to the one per-episode `mux.py` command.
- **Registry and logging:** both rows say that a deleted backup can't restore the original. `backup_settings_line` logs the effective values once per pass and marks defaults.

### Criteria

1. **Not met.** "`0` deletes the backup right after a verified mux" holds on the mux path, but the pass-start prune at 0 also deletes backups with no verified mux (B1). The default 14 days and the fatal bad values are met.
2. **Not met** for "never one held by … the current mux's" in spirit. The floor can delete the only copy of an original whose mux was interrupted (B1). Oldest-first order, logging and `0` turning it off are met.
3. **Met:** registry rows, honest help, and one settings line per pass (tests).
4. **Met:**
   - Suite (my run at `6e00117`, `.venv/bin` first on PATH): `python -m pytest -q -p no:cacheprovider -o addopts=""` → `5107 passed in 222.15s`. `git status --short` was empty afterwards.
   - Gate: `procoder check --paths-from <the non-task files of git diff --name-only origin/main...HEAD>` → `5 clean, 0 unformatted, 0 unchecked, 0 out of scope, 70 hygiene finding(s) (0 blocking)`.
   - Scope: `git diff --stat origin/main...HEAD` → 6 files, all in Owns.

### Round 3

Reviewer REJECT at 6e00117 fixed: B1 at its root, B2 and B3.

**What changed**

- `mux.py`: new `backup_releasable(backup)`. A backup may be deleted only when the episode's video exists at its name (`<stem>.mkv`; a `.mp4` original's backup maps to the same `.mkv`) and its stamp says `muxed`, mode `mux`, and matches the video's current size and mtime (`_stamp_matches_file`). All three delete paths ask it: `prune_backups` (age), `_drop_backup_if_not_retained` (`MUX_BACKUP_DAYS=0`) and `enforce_free_space_floor`. Otherwise the backup stays with one log line (`kept backup …: the video is not a verified mux result, so this may be the only good copy`). This covers the SIGKILL mid-copy (video unlinked, partial copy, no stamp, no marker) and any other half-finished state: video absent, partial, stamp stale after truncation, or a sidecar-mode stamp.
- B2: a bad `MUX_BACKUP_*` value now exits `EXIT_BAD_BACKUP_SETTING = 78` (`--prune-backups` and the mux run); `merge_pass.sh` stops the pass only on 78, so argparse's 2 is a normal "pruning failed" warning.
- B3: `backup_days()` accepts `[0-9]{1,4}` and `backup_min_free_pct()` plain ASCII decimals only (no `1_4`, `１４`, `١٤`, `+14`, `1e1`, `nan`).
- `tests/test_mux_backup.py`: existing prune/floor tests now set up a verified mux result (`_mux_result`); new tests below.

**Evidence**

- B1: `test_no_delete_path_removes_the_only_good_copy[partial|absent|stale-stamp|sidecar-stamp]` runs all three paths (age far past retention, `DAYS=0`, floor with free space faked) and asserts the backup survives with its original bytes and the log line; `test_the_same_backup_goes_once_the_video_is_the_verified_mux_result` and `test_a_backup_of_an_mp4_original_is_released_by_the_mkv_result` show the release side.
- B2: `test_an_argparse_usage_error_is_not_reported_as_a_bad_backup_setting` (real `merge_pass.sh`, `mux.py` exits 2: warning only, no FATAL); the bad-value tests now assert 78 and the pass-stops test still passes.
- B3: `test_backup_days_takes_ascii_digits_only`, `test_backup_min_free_pct_takes_plain_ascii_numbers_only`.
- Fail without the change: reverting `mux.py` and `merge_pass.sh` → `15 failed, 5 passed` among the new tests.
- Gate: `procoder check --paths-from <git diff --name-only origin/main...HEAD>` → `5 clean, 1 unformatted, 0 unchecked, 0 out of scope, 76 hygiene finding(s) (0 blocking)` (the unformatted file is the task file).
- Full suite: `python -m pytest -p no:cacheprovider -o addopts="" -q` → `5126 passed in 223.91s`, rc=0.

**Escalations / notes**

- A backup whose episode was never stamped as mux by this pipeline (for example a leftover from before stamps, or one whose stamp was deleted) is now kept indefinitely rather than aged out; a human removes it. That is the intended trade for "only good copy stays".
- With `MUX_BACKUP_DAYS=0`, a mux whose stamp write fails keeps its backup (logged) instead of deleting it.

d0e319f reviewer @ code-coder2 (Claude Opus, re-review after round 3): REJECT, verdict file reviews/20261212-mux-backup-retention/reviewer-d0e319f.json

HEAD = REVIEW_SHA (`git-ro rev-parse HEAD` → d0e319f9…). I read the full diff `6e00117..HEAD` (`backup_releasable`, its three callers, exit 78 and the parsers). Then I ran one scratch probe with the real `mux.process`, `prune_backups`, `enforce_free_space_floor` and `backup_releasable`; only `mkvmerge`, `verify`, `identify` and `chown` were stubbed, as in `tests/test_mux_backup.py`. The worktree stayed clean.

### B1 to B3 and the lead's question (verified)

- **B1 is fixed.** I re-ran the SIGKILL scenario: a link backup, then a stamp written from the pre-finalize file, the video unlinked and a 2-byte partial in a new inode, and no marker. The result: `backup_releasable` returns False, the age prune at `MUX_BACKUP_DAYS=0` deletes 0, and the floor at 5% free (floor 10%) deletes 0. Both log "kept backup … may be the only good copy", and the backup exists.
- **A normal mux still releases its backup.** These are real `process()` runs at `MUX_BACKUP_DAYS=0` on an episode with a 400-day-old mtime:
  - **(a) Atomic finalize:** `muxed`, "backup removed", and only `ep.mkv` and the stamp files are left.
  - **(b) Finalize forced through the EXDEV `shutil.move` copy:** the same result.

  The stamp is written from `out` before the finalize. `os.replace` keeps the inode, and `copy2` keeps the mtime, within `_stamp_matches_file`'s 1-second tolerance. So the stamp describes the final `ep.mkv` and the backup is released. `test_days_zero_deletes_the_backup_right_after_a_verified_mux` covers (a) in the suite.

- **B2 is fixed:** a bad backup setting now exits 78 (EX_CONFIG) in both `mux.main` paths, and `merge_pass.sh` is fatal only on 78.
- **B3 is fixed:** the ASCII-only patterns reject `1_4` and `٣` (checked), and still accept `0` and `14`.

### Findings

**C1, should-fix: `mux.py:217` (`backup_releasable`). A backup whose episode was renamed or removed, or re-delivered as a sidecar, is now never deleted: not by age, not by the floor.**

Round 3 makes every deletion require "a mux stamp matching `<stem>.mkv` now". That is right for the early paths, `MUX_BACKUP_DAYS=0` and the floor, where B1 lived. It also stops the ordinary age prune, which before this task (and on main today) deleted every backup after 14 days.

Two common states can never pass the check again:

- **(d) An upgrade renamed or removed the episode.** Sonarr and Radarr names usually carry the release group and quality, so an upgrade changes the name, and `.ep.mkv.dubtitlerr-orig` has no `ep.mkv` any more. Probe: a standalone backup, the video removed, the age prune at now + 30 days with `DAYS=14`, and the floor at 5% → 0 deleted, the backup still exists.
- **(e) A switch from mux to sidecar.** The re-delivery writes a `mode: sidecar` stamp for the untouched muxed video, so `stamp_mode == "mux"` fails. Probe: the age prune at now + 30 days → 0 deleted.

Each such backup holds the original's full size (nlink 1). It stays until a human deletes it, which is the disk pressure this task exists to relieve. It also logs a "kept backup" line on every pass, which hides the real case C1 must protect.

Without a marker, state (d) is indistinguishable on disk from the SIGKILL state, where the video is gone and nothing is in flight. So one check can't serve both. Options for the lead:

1. **The robust fix (needs `_finalize`, outside this task's Owns):** write the `mux-recovery` marker before the EXDEV unlink and remove it on success. Then the marker alone protects an in-flight copy, and a backup that isn't verified but isn't marked can follow the age rule again, as before. The early paths would still require verification.
2. **Within Owns:** keep the verification requirement for the early paths only (`DAYS=0` and the floor). Let the age prune delete an unverified backup only after `max(MUX_BACKUP_DAYS, 14)` days, so the SIGKILL case keeps the same 14-day window it had before this task.
3. **For (e):** accept a stamp of either mode that matches the video at `<stem>.mkv`. Sidecar delivery never touches the video, so it is still the verified mux result.

Add a test for each of (d) and (e).

### Criteria

1. **Met:** the default 14 days, `0` after a verified mux (re-checked end to end, both finalize paths), and fatal bad values.
2. **Met** for the floor's rules, including B1. The C1 leak is in the age path; see below.
3. **Met.**
4. **Met:**
   - Suite (my run at `d0e319f`, `.venv/bin` first on PATH): `python -m pytest -q -p no:cacheprovider -o addopts=""` → `5126 passed in 224.09s`, rc 0. `git status --short` was empty afterwards.
   - Gate: `procoder check --paths-from <the non-task files of git diff --name-only origin/main...HEAD>` → `5 clean, 0 unformatted, 0 unchecked, 0 out of scope, 76 hygiene finding(s) (0 blocking)`.
   - Scope: the same 6 files, all in Owns.

C1 breaks the Description's "Pruning keeps backups younger than N days, as today" for the renamed, removed and mode-switched cases, so it stands as a should-fix and the verdict is REJECT.

### Round 4

Reviewer REJECT at d0e319f (C1) fixed the lead's way: the dangerous window is explicit (a marker), not inferred.

**What changed**

- `mux.py` `_finalize(tmp, dst, keep, marker)`: in the cross-device branch it writes the mux-recovery marker BEFORE it unlinks dst, and removes it only after `shutil.move` returned and `dst`'s size equals `tmp`'s. A short copy counts as a failed copy (marker stays, as the failure path already did). A same-device rename writes no marker. `process()` passes the episode's marker.
- `backup_releasable` and its video/stamp checks are gone. The age prune, `MUX_BACKUP_DAYS=0` (`_drop_backup_if_not_retained`, which now checks the marker) and the floor delete any backup that no pending marker holds; the floor also skips this mux's own backup and nlink > 1, as before. B2 (exit 78) and B3 (ASCII digits) are kept.
- `tests/test_mux_backup.py`: replaced the round-3 verification tests with the ones below.

**Evidence**

- SIGKILL: `test_a_sigkill_mid_copy_leaves_a_marker_and_every_delete_path_keeps_the_backup` kills `process()` mid-copy (a `BaseException` from `shutil.move` after a partial write): it asserts the marker existed during the copy, the video is the partial copy, the backup is the only original (nlink 1), then that the age prune, the `DAYS=0` drop and pass-start prune, and the floor all keep it.
- Marker lifecycle: `test_the_marker_is_gone_once_the_copy_has_succeeded_and_been_verified`, `test_a_short_copy_is_a_failed_copy_and_keeps_the_marker`, `test_a_same_device_rename_writes_no_marker_at_all`.
- C1 probe: `test_a_renamed_or_sidecar_redelivered_episodes_backup_ages_out` (backup of `old.mkv`, video is `new.mkv` with a sidecar stamp, 30 days on: deleted; also deleted by `DAYS=0` and by the floor).
- Fail without it: with `mux.py` back at the round-3 commit, 3 of those 5 fail (SIGKILL, short copy, C1); the other 2 hold in both.
- Gate: `procoder check --paths-from <git diff --name-only origin/main...HEAD>` → `5 clean, 1 unformatted, 0 unchecked, 0 out of scope, 80 hygiene finding(s) (0 blocking)`.
- Full suite: `python -m pytest -p no:cacheprovider -o addopts="" -q` → `5125 passed in 224.09s`, rc=0.

**Escalations / notes**

1. If the marker cannot be written before the copy, `_finalize` logs a WARNING and copies without it (the failure path in `process()` still reports it). Refusing the copy would be safer, but `tests/test_mux.py::test_unwritable_recovery_marker_log_is_accurate` (outside Owns) pins today's behaviour; your call.
2. The age prune does not require nlink 1 (it never did): a backup still hardlinked to the live video is deleted when old, which loses nothing. The floor skips it, as it frees no space.
3. After a SIGKILL the marker's `fallback` is the temp file, which is still whole; a human resolves it as for any marker. Its `kept` name (`<tmp>.recovered`) is only moved to by the existing failure path, not by the kill.

6fd3cdf reviewer @ code-coder2 (Claude Opus, re-review after round 4): PASS, verdict file reviews/20261212-mux-backup-retention/reviewer-6fd3cdf.json

HEAD = REVIEW_SHA (`git-ro rev-parse HEAD` → 6fd3cdf5…). I read the full diff `d0e319f..HEAD`: `backup_releasable` is removed, the marker is moved into `_finalize`, and the `DAYS=0` drop now checks the marker. I then re-ran my probes with the real `mux.process`, `_finalize`, `prune_backups` and `enforce_free_space_floor`, stubbing only `mkvmerge`, `verify`, `identify` and `chown` as the test module does. The worktree stayed clean.

### What I checked (verified)

- **The design, in the code.** For a cross-device copy, `_finalize` writes `<stem>.dubtitles.mux-recovery` before it unlinks the video. It removes the marker only after `shutil.move` succeeds and the copied size equals the temp file's. `marker` is bound in `process()` (`mux.py:904`) before the call, and an existing marker already makes `process()` return `recovery-pending`. All three delete paths (age prune, floor, `DAYS=0` drop) skip a marker-held backup. The marker is derived from the same stem, so `.ep.mp4.dubtitlerr-orig` maps to `ep.dubtitles.mux-recovery` as well.
- **SIGKILL scenario, re-run.** I forced the copy path with `os.replace` raising EXDEV, and simulated the kill as a non-`OSError` exception from inside `shutil.move` after a 2-byte partial write, so no handler ran.
  - Left behind: the backup, the `.muxtmp.mkv`, the marker and the partial `ep.mkv`.
  - The age prune at `MUX_BACKUP_DAYS=0` deleted 0, and the floor at 5% free deleted 0. Both log "a mux-recovery marker is pending".
  - The backup still holds the original bytes, and the next `process()` returns `recovery-pending`.
- **A normal cross-device mux:** `process()` at `DAYS=0` returns `muxed`, the marker is gone and the backup is removed. Only `ep.mkv` and the stamp files are left.
- **C1 is fixed.** Both cases are re-probed:
  - (d) a backup whose episode was renamed by an upgrade, 30 days past with `DAYS=14`: pruned ("30 days old, kept 14");
  - (e) a mux → sidecar re-delivery (sidecar stamp), 30 days past: pruned;
  - and the floor reclaims an orphan backup at 5% free.
- **B2 and B3 hold:** exit 78, and the ASCII-only parsers are unchanged.
- **Escalation 1 (a failed marker write warns and copies anyway)** is accepted by the lead and noted here only.

### Findings

None blocking.

**Info:** the marker is not fsynced before the unlink, so after a power loss (as opposed to a SIGKILL) the filesystem may persist the unlink and lose the marker. The window and the risk are small, it's the same class as escalation 1, and it's noted for the lead only.

### Criteria

All four are met.

1. **Met:** the default 14 days; `0` after a verified mux, over both the atomic and the cross-device finalize; bad values exit 78 and stop the pass.
2. **Met:** the floor deletes oldest first and logs each deletion; it never deletes a marker-held backup (including the in-flight copy), the current video's slot or an `nlink > 1` backup; `0` turns it off.
3. **Met:** the registry rows and the once-per-pass settings line are unchanged.
4. **Met:**
   - Suite (my run at `6fd3cdf`, `.venv/bin` first on PATH): `python -m pytest -q -p no:cacheprovider -o addopts=""` → `5125 passed in 225.64s`, rc 0. `git status --short` was empty afterwards.
   - Gate: `procoder check --paths-from <the non-task files of git diff --name-only origin/main...HEAD>` → `5 clean, 0 unformatted, 0 unchecked, 0 out of scope, 80 hygiene finding(s) (0 blocking)`.
   - Scope: `git diff --stat origin/main...HEAD` → 6 files, all in Owns.

6e20d09 critic @ critic (Claude Opus + Fable advisor): REJECT, verdict file reviews/20261212-mux-backup-retention/critic-6e20d09.json

### Checks (verified)

- **Head:** `git-ro rev-parse HEAD` → `6e20d09f…` = REVIEW_SHA. `git diff --stat 6fd3cdf..HEAD` → only the task file, so the reviewer's PASS head and this one differ only there. `close-gate --criteria-hash` → `03aaa905…a9`, matching the brief.
- **Suite** (my run at `6e20d09`, `.venv/bin` first on PATH): `python -m pytest -q -p no:cacheprovider -o addopts=""` → `5125 passed in 224.04s`, rc 0. `git status --short` was empty afterwards.
- **Gate:** `procoder check --paths-from <the non-task files of git diff --name-only origin/main...HEAD>` → `5 clean, 0 unformatted, 0 unchecked, 0 out of scope, 80 hygiene finding(s) (0 blocking)`.
- **Scope:** `git diff --stat origin/main...HEAD` → 6 files, all in Owns.

### Prior findings

- **B1 fixed.** The marker in `_finalize` (`mux.py:826-837`) is written before the unlink and removed only after the size check (`mux.py:860-864`). All three delete paths skip a marker-held backup: `mux.py:234`, `mux.py:292` and `mux.py:728`. The SIGKILL test runs in the suite and passes.
- **B2 fixed.** `MUX_BACKUP_DAYS=x mux.py --prune-backups` → rc 78, and `mux.py --bogus` → rc 2. `merge_pass.sh:157-162` is fatal only on 78.
- **B3 fixed.** `backup_days()` raises ValueError for `1_4` and for `٣` (run).
- **C1 fixed.** By reading the code: the age prune now checks only the marker (`mux.py:229-243`), so a renamed, upgraded or sidecar-redelivered episode's backup ages out after `MUX_BACKUP_DAYS`. `test_a_renamed_or_sidecar_redelivered_episodes_backup_ages_out` passes.
- **I1 confirmed (info).** After a power loss the unlink can survive while the marker does not. If the video was unlinked and the copy had not started, nothing re-muxes the episode, and the backup (the only original) ages out after `MUX_BACKUP_DAYS=2`. Nothing orders the marker's creation before the unlink on disk: on mergerfs the marker and the video can land on different branches, which are separate filesystems (reasoning, not tested). The window is still small. `os.fsync` on the marker and its directory before the unlink would close it.

### Break attempts

1. **The last good copy (marker window, `DAYS=0` timing, mp4 → mkv, stray `.<pid>` backups):** held. A stray private backup never holds the only copy: a crash during `make_backup` leaves the original in place. `DAYS=0` deletes the backup only after the finalize, the stamp and the size-checked copy (`mux.py:1083`).
2. **Backups that pile up** (Sonarr rename or upgrade, sidecar re-delivery, stale markers, ctime): they age out, apart from K3 and K5 below.
3. **The floor on mergerfs:** K1 and K2 below. Probed with the real `enforce_free_space_floor` and a faked `_fs_free_pct`. The mergerfs docs (statfs.md, via ctx7) say `statfs=base`, the default, sums every branch; `statfs=full` counts only the branches where the path exists; `cache.statfs` applies only to mergerfs's own placement policies.

### New findings

**K1, should-fix: `mux.py:283-287`.** The floor checks free space at one directory per `st_dev` group (`probe`, the first backup the walk found), and re-measures it before each deletion. **It deletes every eligible backup whenever freed space shows up late, and on btrfs it does.**

- (a) **Late freed space.** btrfs counts the space an unlink frees as free only once the transaction commits, by default within 30 seconds (documented btrfs behaviour; not run here). The loop deletes and re-measures within milliseconds, sees no change, and keeps going until none is left. Probe with a faked reading that lags by 3 deletions: one deletion would clear the floor → 4 deleted, 2 left. With a reading that never moves inside the loop, every backup goes.
- (b) **Under mergerfs `statfs=full` (or `statfs_ignore`), `probe` sees fewer branches than the root check does.** Probe: the root reads 9.6% against a 10% floor; one show's branch is at 2%, and the first backup the walk found sits on a branch at 40%. Measured `['.', 'show2', 'show2']` → 0 deleted and **no "floor not reached" warning**.

**The deployment hits (a):** the lead's homelab notes show the library pool's branches are btrfs, and its mount sets no `statfs` option, so it uses `base`. Details are in the verdict JSON, not in this public file. In the 0.4.0 re-mux the floor is likely to trip. When it does, the pass-start prune (or the next per-episode call) deletes every rollback copy on the pool that no marker holds, all at once, instead of the oldest until the pool is back above the floor. That breaks criterion 2 in practice. It never deletes a marker-held, protected or `nlink > 1` backup, so no last good copy is lost. (b) does not apply to the deployment; it is listed for completeness.

**Fix, inside Owns:** take one `statvfs` reading at the root, turn the shortfall below the floor into bytes, and delete oldest first until the `st_blocks*512` of the deleted `nlink == 1` backups covers it. A later re-measure may stop the loop early, but must not be what keeps it going. This fixes (a) and (b). Test: a faked reading that never changes inside the call → only as many backups are deleted as the byte deficit needs.

**K2, info, for the user: `mux.py:248-254`.** On mergerfs the floor is a pool percentage.

- **Path-preserving create policies:** a hardlink backup stays on its original's branch, and with a policy such as `epmfs` the new mux lands on that branch too, so one branch can fill while the pool still reads above the floor. The deployment's create policy does not preserve paths (checked; JSON), so this is unlikely there.
- **No-create branches:** with mergerfs's default `statfs_ignore=none`, the pool's free space includes branches that take no new files (`=NC`/`=RO`). The deployment has such branches (JSON), so the floor's 10% can overstate the space new muxes can use. The user might want `statfs_ignore=nc` on the pool, or a higher floor.
- **Hardlinked library:** if the library videos are hardlinked from a download or seed directory, a backup keeps `nlink > 1` after the replace and the floor skips it. The re-mux then needs the library's full size in new space, whatever the backup settings.

**Questions for the user:** are the anime library's videos hardlinked from elsewhere? Is the NC branches' free space a concern for the floor?

**K3, info, predates this branch: `merge_pass.sh:155`.** The prune and the pass-start floor get `"$@"`. With `LIBRARY_SWEEP` off, that is only the shows with a request in the 7-day window, and with no request the pass exits at line 128, before the prune. So with `MUX_BACKUP_DAYS` over 7, a show's backups outlive its window and are never aged out by the pass. main has the same scoping (`origin/main:merge_pass.sh:152`). It does not apply at `DAYS=2` or with the sweep on (the default). One possible fix is to pass `"$ROOT"` to the prune call. Escalated.

**K4, info, predates this branch: `mux.py:171-186`.** By design, one slot per video. The 0.4.0 re-mux replaces each backup slot with a link to the current video, which is the 0.3.x mux. An episode muxed within its retention window therefore loses its pristine original (with the foreign tracks the mux dropped) at the re-mux. Escalated so the user knows before the re-mux starts.

**K5, info: `mux.py:229-235` and the `prune_backups` docstring.**

- A pending marker holds its backup forever, also after Sonarr renames the episode, and logs once per pass until a human resolves it. That is intended.
- Age is ctime, so an external `chown -R` / `chmod -R` permissions job on the library, run more often than `MUX_BACKUP_DAYS`, keeps every backup from ageing out. The floor is then the only bound.

**K6, nit: `mux.py:253-254`.** `_fs_free_pct` returns 100 when `statvfs` fails and logs nothing, which silently turns the floor off. That breaks the workspace's visible-defaults rule. Rare on a directory that exists.

**Process note, outside Owns:** seats.md names agy Gemini as the reviewer seat, but this task's reviewer was Claude Opus (code-coder2), the same family as this critic seat.

### Criteria

1. **Met:** 14 behaves as before; `0` deletes only after a verified mux; a bad value exits 78 and stops the pass (rc checked, tests pass).
2. **Not met in practice:** the rules (oldest first, never a marker-held backup or the current one, each deletion logged, `0` off) hold in the tests with faked free space. But on btrfs, the deployment's branch filesystem, the floor does not stop at the floor; it deletes every eligible backup (K1).
3. **Met:** the registry rows and help text (`settings_registry.py:107-108`) and one settings line per pass (test).
4. **Met:** suite, gate and scope as above.

### Round 5

Critic REJECT at 6e20d09: K1 and K6 fixed; K5 not changed (see below).

**What changed** (`mux.py`, `tests/test_mux_backup.py`)

- K1: `enforce_free_space_floor` measures each filesystem once (`_fs_space(path)` → free and total bytes, replacing `_fs_free_pct`), computes the deficit in bytes (`total * floor / 100 - free`), and deletes oldest first while subtracting each deleted backup's allocated size (`st_blocks * 512`, taken when the walk stats it) until the deficit is covered. It never re-measures, so a filesystem that releases space late no longer makes it delete every eligible backup. Skips are unchanged (marker, current mux's backup, nlink > 1). The deletion log line now says the bytes freed.
- K6: when `statvfs` fails for a root, the pass-start call (`report=True`) logs once `WARNING: free-space floor is off for <root>: its free space could not be measured`; the per-backup call stays quiet. Nothing is deleted there.

**Evidence**

- K1: `test_the_floor_measures_once_and_pays_the_deficit_with_each_deleted_backups_allocated_size`: five backups of 1, 3, 1, 1, 1 blocks and a fake that never shows freed space, 4196 bytes short: exactly the oldest two go (4096 is not enough, 4096 + 12288 is), three stay. The other floor tests now use the same never-freeing fake (`_fake_free(short=…)`), including the real `merge_pass.sh` one.
- K6: `test_a_filesystem_that_cannot_be_measured_is_reported_once_per_pass_and_nothing_is_deleted` (real `os.statvfs` raising): one line with the path, quiet on the per-backup call, no deletion.
- Fail without it: with the round-4 `mux.py`, both new tests fail (2 failed).
- Gate: `procoder check --paths-from <git diff --name-only origin/main...HEAD>` → `5 clean, 1 unformatted, 0 unchecked, 0 out of scope, 82 hygiene finding(s) (0 blocking)`.
- Full suite: `python -m pytest -p no:cacheprovider -o addopts="" -q` → `5127 passed in 225.06s`, rc=0.

**K5 (not changed, your call):** the age prune uses **ctime**, and mtime cannot replace it. A mux backup is a hardlink of the original video's inode, so its mtime is the video's mtime (often years old): every fresh backup would read as expired at once (`test_prune_age_is_ctime_not_mtime` pins this). The mtime cannot be set to the backup time without changing the video's mtime, which the stamp matches. The risk the critic names is real but runs the safe way: an external chown or any inode change moves ctime forward, so a backup lives longer, never shorter (the code comment already says so). A fix needs a separate recorded backup time (for example in the marker-free stamp), which is outside Owns.

2ce4a89 critic @ critic (Claude Opus + Fable advisor, re-critique after round 5): PASS, verdict file reviews/20261212-mux-backup-retention/critic-2ce4a89.json

### Checks (verified)

- **Head:** `git-ro rev-parse HEAD` → `2ce4a894…` = REVIEW_SHA. `git diff --stat 6e20d09..HEAD` → `mux.py`, `tests/test_mux_backup.py` and the task file. `close-gate --criteria-hash` → `03aaa905…a9`, matching the brief.
- **Suite** (my run at `2ce4a89`, `.venv/bin` first on PATH): `python -m pytest -q -p no:cacheprovider -o addopts=""` → `5127 passed in 224.52s`, rc 0. `git status --short` was empty afterwards.
- **Gate:** `procoder check --paths-from <the non-task files of git diff --name-only origin/main...HEAD>` → `5 clean, 0 unformatted, 0 unchecked, 0 out of scope, 82 hygiene finding(s) (0 blocking)`.
- **Scope:** `git diff --stat origin/main...HEAD` → 6 files, all in Owns.
- **The new tests fail without the fix:** in a scratch `git archive` of HEAD with `mux.py` taken from `6e20d09`, the two new tests → `2 failed`. With HEAD's `mux.py` → `2 passed`.

### Prior findings

- **K1 fixed.** `enforce_free_space_floor` reads each filesystem once (`_fs_space`, `mux.py:248`) and works out the shortfall in bytes (`mux.py:296`). It subtracts each deleted backup's `st_blocks * 512` and never measures again. I re-ran my lag probe against the real function, with a fake reading that never changes (the worst case for btrfs releasing space late). The fake was 100,000 bytes short of the floor, and the backups were 64 KiB each → **2 deleted, 4 kept**, exactly the deficit. At `6e20d09` every eligible backup went. Statement (b), the `statfs=full` probe mismatch, is gone with the single root reading.
- **K6 fixed.** With an unmeasurable filesystem (`_fs_space` → None), the pass-start call logs `WARNING: free-space floor is off for <root>…` once and deletes nothing. The per-episode call logs nothing (probe).
- **K5:** accepted by the lead as built. No change.
- **K2, K3, K4:** info items for the user, unchanged. They still stand for the lead.

### New findings

**N1, nit: `mux.py:283-315`.** A filesystem below the floor that holds **no** backup under the roots never reaches `by_dev`, so the pass logs no "floor not reached" line. Probe: an empty library below the floor → 0 deleted, no warning. A filesystem holding only `nlink > 1` backups does warn (probe). The task says to log an unreachable floor once per pass. This gap has existed since round 1, and nothing is deleted wrongly because of it. Fix: create the `by_dev` entry at the root's measurement, not at the first backup found.

**N2, info.** On btrfs, deleting a file whose extents a snapshot or a reflink also holds frees less than `st_blocks * 512`. The floor then stops too early. This errs toward keeping backups, and the next pass measures again and continues.

### Criteria

1. **Met:** unchanged since 6e20d09, re-checked by the suite.
2. **Met:** oldest first, until the deficit in bytes is covered (lag probe above), never a marker-held, protected or `nlink > 1` backup, each deletion logged, `0` off.
3. **Met:** the registry rows and one settings line per pass.
4. **Met:** suite, gate and scope as above.
