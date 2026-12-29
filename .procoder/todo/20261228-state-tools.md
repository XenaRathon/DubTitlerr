# fix(tools): state export and requeue tools must not destroy work (#386 #387 #398)

Status: closed 2026-12-29
Created: 2026-12-28
Type: code
Review: full
Route: none
Assigned: coder (dubtitlerr-coder3), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Reason: audit fixes wanted before 0.6.0.
Owns: state_store.py, tools/reopen_for_signs.py, tools/reapply_glossary.py, reopen_for_signs.py, reapply_glossary.py, tests/, changelog.d/, docs/wiki/, this file (Result only)
Checkout: /home/xena/work/dubtitlerr/DubTitlerr-statetools (worktree, from origin/main)

## Description

Read the repo AGENTS.md first. Fix GitHub issues #386, #387 and #398 on XenaRathon/DubTitlerr. The details are the matching rows of `/home/xena/work/dubtitlerr/.team/notes/audit-20261228.md` and the two checks beside it (`audit-verify-reviewer.md`, `audit-verify-critic.md`), which correct some rows. A hand-edited subtitle is never deleted or overwritten without an explicit flag. Do not edit `tools/publish_subtitles.sh`, `tools/export_subtitles.py`, `review_server.py`, `review_apply.py`, `decisions.py` or `repair.py` (other branches own them); escalate in Result if a fix needs them. Tests first, with invented names and lines. Commit messages may say "Fixes #N". Before finishing, run `procoder format` on this task file via a temp file, confirm `procoder check` shows 0 unformatted, and commit.

**User pre-approval (2026-11-20, standing):** extra review rounds are approved, past two rejections too.

## Acceptance criteria

- [x] Each listed issue is fixed with a test that failed before.
- [x] Result says for each what changed and whether existing state or subtitles are affected; no version is bumped.
- [x] `procoder check` and the Python suite pass.

## Evidence

<!-- close-gate:begin sha256=2065244e9827b6fac1ba43a04c4cf0907d3eac183b714817a0aef79a1c126ce6 -->

Head: ee5932f3014a00cf60eb7bec27b6c01482c1cee9
Criteria sha256: 35deadd6034d98a01d54bc4a6c86374625526491049a5ad26a871c7f1991d9fa

- reviewer: dubtitlerr-reviewer; review_sha bdf9c2312cc63a2821b1ba2256f54cec0c4deb88; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261228-state-tools/reviewer-bdf9c23.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info
- critic: dubtitlerr-critic; review_sha bdf9c2312cc63a2821b1ba2256f54cec0c4deb88; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261228-state-tools/critic-bdf9c23.json; findings: 0 blocker, 0 should-fix, 1 nit, 2 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52428786269/job/162182791871 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52428786269/job/162182791480 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52428786269/job/162182791819 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/162183074419                         |
| docs-drift                      | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52428790701/job/162182801562 |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52428790649/job/162182924600 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52428790649/job/162182924041 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52428790649/job/162182924841 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52428790649/job/162182924582 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52428790649/job/162182924525 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52428790649/job/162182924791 |

<!-- close-gate:end -->

## Review

23fd2a2 reviewer @ dubtitlerr-reviewer: REJECT, verdict file reviews/20261228-state-tools/reviewer-23fd2a2.json
criteria 2/3 met; not met: 1 (All 8 new tests fail on origin/main sources and pass on HEAD (verified via review-run full suite exit 0 and a temp-tree run against origin/main versions of the 3 changed modules); export conflict/--force, uninspectable-video skip, stamp-vouched .ass backup, wrapping and show_for lookup work. Not fully met for #386 cross-root isolation on pre-existing unbound databases: see R1.)

1. [R1] `state_store.py:1614` — should-fix: Cross-root prune/export still succeeds on the first --apply against a pre-upgrade (unbound) database. _check_or_bind_root auto-binds whenever store_meta has no library_root, without checking whether the DB already holds rows from another root. Reproduced on HEAD: created a v1 DB holding episode/artifact rows for rootA's ShowA/Ep01, dropped store_meta to simulate a DB imported before this change, then ran `state_store.main(['--db', db, 'prune', rootB, '--apply', '--force'])` where rootB contains only ShowB/Ep02.mkv. It bound store_meta.library_root to rootB and printed `REMOVED ShowA/Ep01`, deleting rootA's rows (rc=0) and leaving the DB locked to rootB. Likewise `export rootB --apply` on that unbound DB binds to rootB and writes rootA's artifacts under rootB. Bind only where root provenance is established (import --apply, or an explicit bind command/flag), and refuse to auto-bind an unbound DB that already contains episodes/artifacts during prune/export.
2. [R2] `state_store.py:1813` — nit: `prune` CLI still exits 0 when videos could not be inspected and were skipped (main returns `1 if result['lease_skips'] else 0`), unlike export/import/census which exit non-zero on their skip categories. Concrete case: run `state_store prune ROOT --apply` on a DB whose video entry raises PermissionError in is_file(); rows are correctly kept and the run reports `SKIPPED ...: cannot inspect video ...`, but the process exit status is 0, so a cron/operator wrapper cannot tell inspection was incomplete.

ace30f3 reviewer @ dubtitlerr-reviewer: PASS, verdict file reviews/20261228-state-tools/reviewer-ace30f3.json
criteria 3/3 met

ace30f3 critic @ dubtitlerr-critic: REJECT, verdict file reviews/20261228-state-tools/critic-ace30f3.json
criteria 2/3 met; not met: 1 (Verified #387 (stamp-vouched .ass removal vs .bak backup with matching/mismatched/absent sha256, existing .bak collision to .bak.1) and #398 (render_srt matches recreate_srt byte-for-byte, flat/season/arc show_for resolution, missing glossary logged). Verified R1 is fixed for prune/export and R2 is fixed for prune exit status (rc 1 on skipped). Not met for #386 because two destructive paths remain without an explicit flag: import --apply silently binds an unbound pre-upgrade DB that already holds rows to another root (C1), and export --apply without --force overwrites an unreadable existing destination file and exits 0 (C2). Test audit: no tests were removed or weakened; the only removed assertion changed prune symlink-escape rc from == 0 to == 1, test_prune_skips_a_video_it_cannot_inspect_instead_of_pruning_it was strengthened to assert CLI rc != 0, and test_show_for_matches_the_name_gen_loop_uses added temp glossary fixture setup without changing its assertion.)
prior findings: R1 fixed, R2 fixed

1. [C1] `state_store.py:579` — should-fix: `_check_or_bind_root` checks `if action == 'import'` before `if _has_state_rows(conn)`, so `import --apply` still silently binds an unbound pre-upgrade database that already holds state from another root (the remaining gap beside R1). Reproduced: created a DB with `ShowA/Ep01` rows, dropped `store_meta`, ran `state_store import rootB --apply` (where rootB holds `ShowB/Ep02.mkv` + words sidecar) -> rc=0, `store_meta.library_root` became rootB and DB held `['ShowA/Ep01', 'ShowB/Ep02']`; a subsequent `prune rootB --apply --force` exited 0 and printed `REMOVED ShowA/Ep01`, deleting rootA's rows. Check `_has_state_rows(conn)` before allowing `import --apply` to auto-bind, and require explicit `state_store bind` for any populated unbound database (add a regression test alongside the prune/export unbound-DB test).
2. [C2] `state_store.py:1511` — should-fix: `export_library(..., apply=True, force=False)` only protects `state == 'different'` and silently overwrites an existing unreadable destination file (`state == 'unreadable'` from `_export_file_state` at line 1346) without `--force`, exiting 0. Reproduced: imported `ShowD/Ep01.dubtitles.words.json` (`{"v": 1}`), replaced it on disk with `{"v": 2}` and `chmod 000` (e.g. a newer hand-edited file owned by another UID in a writable dir), then ran `export rootD --apply --json` without `--force` -> rc=0, `skipped: []`, `written: 1`, file replaced with `{"v": 1}` at mode `0o664`. Treat `state == 'unreadable'` like `state == 'different'` during apply (skip and list unless `--force`, exiting non-zero).
3. [C3] `state_store.py:1503` — nit: `export_library` records `parent_restores[parent_dir]` before checking whether the row is skipped for differing content without `--force`, so a skipped `export --apply` still runs `os.utime` on the parent directory even when nothing was written there. Reproduced: parent mtime reverted from `1750000000000000000` to `1700000000000000000` despite `written: 0` and `SKIPPED`. Populate `parent_restores` only inside the apply branch that writes the file.
4. [C4] `tools/reapply_glossary.py:217` — nit: When `OUTPUT_ROOT` is set, `_vouched_path(out_path(stem + ASS_SUFFIX), stem, old_stamp)` compares the mirror path against `delivered_sidecar_paths(stem, old_stamp)`, which returns the media-dir path. Even an unmodified pipeline-built `.ass` under `OUTPUT_ROOT` fails the check and is renamed to `.ass.bak` with the misleading log `NOTE: kept the edited ...` (reproduced). No data is lost (it is a conservative backup), only a spurious backup and log line in mirror-output setups.

bdf9c23 reviewer @ dubtitlerr-reviewer: PASS, verdict file reviews/20261228-state-tools/reviewer-bdf9c23.json
criteria 3/3 met

bdf9c23 critic @ dubtitlerr-critic: PASS, verdict file reviews/20261228-state-tools/critic-bdf9c23.json
criteria 3/3 met
prior findings: C1 fixed, C2 fixed, C3 fixed, C4 fixed

1. [C5] `state_store.py:1497` — nit: `export` dry-run (`apply=False`) does not treat `state == 'unreadable'` like `state == 'different'`: for a chmod-000 file or a directory at the destination, dry-run reports `would_write: 1`, `mismatched: 0`, `skipped: []`, `action: 'unreadable'` and exits 0 (reproduced), whereas `export --apply` skips it and exits 1. Non-destructive since dry-run writes nothing, but reporting it as skipped or mismatched on dry-run would match `--apply` and the docs.
2. [C6] `tools/reapply_glossary.py:85` — info: `_vouched_path` is duplicated verbatim in `tools/reapply_glossary.py:85` and `tools/reopen_for_signs.py:71` (35 lines each). Keeping it in both tools respected `Owns:` since `common.py` is owned elsewhere; consider lifting it into `common.py` in a follow-up.
3. [C7] `state_store.py:555` — info: `_has_state_rows` checks `episodes` and `artifacts` only, not `spend_entries` (which has no FK to `episodes` and is not root-scoped), so an unbound database holding only `spend_entries` rows still auto-binds on `import --apply` (reproduced). Matches the docstring wording and poses no episode-row destruction risk.

## Result

- **R1 fixed (`state_store.py`, `docs/wiki/Reference.md`, `changelog.d/state-tools.md`).** `_check_or_bind_root` binds an unbound database only on `import --apply` when it is empty; `prune` and `export` refuse an unbound database that holds episodes or artifacts (both dry-run and apply) instead of binding it to the requested root. A new explicit `bind ROOT` command establishes the root for a pre-upgrade database that already holds state and refuses to rebind a database bound to another root. Existing state: a pre-upgrade unbound database with rows is no longer mutated by `prune --apply` or `export --apply`; its rows and sidecar files stay untouched and no `store_meta` binding is written, while an operator can establish the root with `bind ROOT`. Tests added in `tests/test_state_store_migrate.py` failed before the fix (unbound prune deleted rootA rows and bound rootB, unbound export wrote rootA state under rootB, and `bind` was missing) and pass now.
- **R2 fixed (`state_store.py`, `docs/wiki/Reference.md`).** `prune` CLI now exits non-zero whenever any episode was skipped (an inspect-failed or unreadable video, or a path escaping the library root) while still keeping the rows, matching the skip exit statuses of export, import and census. The unreadable-video test now runs the CLI and asserts the non-zero status; it failed before the fix with rc 0 and passes now.
- **C1 fixed (`state_store.py`, `docs/wiki/Reference.md`, `changelog.d/state-tools.md`, `tests/test_state_store_migrate.py`).** `_check_or_bind_root` checks `_has_state_rows(conn)` before `action == "import"`, so an unbound database holding episodes or artifacts refuses import too; empty unbound `import --apply` still binds, and any populated unbound database needs explicit `bind ROOT`. Three existing import tests that populated a test DB before importing now bind that test DB to its root in setup (assertions unchanged). Regression test `test_unbound_pre_upgrade_database_refuses_import_for_another_root` failed before the fix (rc 0, DB bound to rootB, sidecar unlinked) and passes now. Existing state: a populated pre-upgrade database is never implicitly bound or merged into another root; its rows and the other root's files stay untouched.
- **C2 fixed (`state_store.py`, `docs/wiki/Reference.md`, `changelog.d/state-tools.md`, `tests/test_state_store_migrate.py`).** `export_library` now treats `state == "unreadable"` like `state == "different"` during `--apply`: the destination is skipped and listed, the command exits non-zero, and it is overwritten only with `--force`. Regression test `test_export_apply_refuses_to_overwrite_an_unreadable_file_and_honours_force` failed before the fix (rc 0, unreadable file silently overwritten) and passes now, including the explicit `--force` overwrite. Existing files: an unreadable destination keeps its bytes and mode untouched unless the operator passes `--force`.
- **C3 fixed (`state_store.py`, `tests/test_state_store_migrate.py`).** `export_library` records `parent_restores[parent_dir]` only inside the apply branch immediately before `_write_export_file`, so a skipped row never runs `os.utime` on its parent directory. Regression test `test_export_apply_skip_leaves_the_parent_directory_mtime_alone` failed before the fix (parent mtime reverted to the recorded metadata despite `written: 0`) and passes now. Existing files: only directories where an export actually wrote a file have their mtime restored.
- **C4 fixed (`tools/reapply_glossary.py`, `tools/reopen_for_signs.py`, `tests/test_reapply_glossary.py`, `tests/test_reopen_for_signs.py`).** `_vouched_path` now resolves the stamp's sidecar name through `recorded_sidecar_path` and accepts both the media-dir and `OUTPUT_ROOT` mirror path spellings, verifying the recorded bytes when a sha256 is stored and otherwise the delivered/size+mtime ownership. An unmodified pipeline-built `.ass` under `OUTPUT_ROOT` is removed without a spurious `.bak` or misleading log, while an edited file still becomes `.bak`. Regression tests in both tool test files failed before the fix (spurious backup and `NOTE: kept the edited ...`) and pass now. Existing subtitles: only output-root `.ass` files the stamp owns change (removed instead of renamed); unowned or edited subtitles are still kept as `.bak`.
- **Verification.** `.venv/bin/python -m pytest -q tests/test_state_store_migrate.py tests/test_state_store.py tests/test_reopen_for_signs.py tests/test_reapply_glossary.py --disable-warnings` passed; full `.venv/bin/python -m pytest -q --disable-warnings` exited 0 (the same unrelated `tests/test_repair_transport_retry.py:267` background-thread `IndexError` printed during the run while the suite passed). `ruff check` and `ruff format --check` passed on all changed Python files. `procoder check` over the changed files with `.venv/bin` on PATH reports 9 clean, 0 unformatted, 0 blocking; no version is bumped and no files outside `Owns:` were edited. The commit hook timed out at 2m0s (`procoder gate: the gate did not finish within 2m0s, so this commit was NOT checked`), so the change is left staged for the lead to commit after the direct clean check above.
