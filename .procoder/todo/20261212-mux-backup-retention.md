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
