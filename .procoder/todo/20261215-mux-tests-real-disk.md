# fix(tests): mux tests stop reading the host's real free disk space (#125)

Status: closed 2026-12-15
Created: 2026-12-15
Type: code
Assigned: coder (code-coder2)
Reason: tests/test_mux.py::test_process_remuxes_a_file_that_already_has_a_dubtitles_track returned 'skip-no-room' when the host's /tmp tmpfs was briefly full, and that blocked a close. The free-space floor (MUX_BACKUP_MIN_FREE_PCT, default 10) reads the real filesystem under tmp_path.
Issue: XenaRathon/DubTitlerr#125
Owns: tests/test_mux.py, tests/conftest.py (only if a shared fixture is the cleanest fit), any other tests/ file that exercises the free-space floor (list each one in the Result), .procoder/todo/20261215-mux-tests-real-disk.md (Result only)
Checkout: /home/xena/work/code/DubTitlerr-mux-disk, branch `fix/mux-tests-real-disk`, from origin/main 6b0efef

## Description

1. Find every test that reaches mux's free-space check (grep for the floor function and `disk_usage`/`statvfs`), and cite each one by file:line.
2. Tests that aren't about the floor get a stubbed free-space reading that is always ample, through an autouse fixture or the narrowest seam. No production change, unless the seam doesn't exist; if so, stop and escalate.
3. Tests that are about the floor set the free space explicitly, both above and below the limit, so they never depend on the host.
4. **Proof:** the fix must fail without it. Simulate a near-full disk by patching the real `shutil.disk_usage`, or whatever the code calls, to report 5% free. On origin/main the named test fails; with the fix, the whole mux suite passes.
5. Run the full suite with .venv/bin first on PATH (paste the summary line exactly) and procoder check. Commit on the branch, and don't push.

## Acceptance criteria

- [x] No mux test outside the floor's own tests depends on the host's free space; floor tests set it explicitly (file:line list).
- [x] With the real disk reported at 5% free, origin/main fails the named test and the branch passes the mux suite (both outputs pasted).
- [x] Full-suite summary line and gate pasted exactly; `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

<!-- close-gate:begin sha256=5bd5636ed5f097a81ade0a97d3a3223062b6e3577491c27a1cf9b2d8aef44baf -->

Head: 72d777df887c275825b1883e7d88fcba398bfe08
Criteria sha256: f51d51d36a36a763f4326a18d87e234e2a0f1f9e6806fa109d365d749c917f8c

- reviewer: code-reviewer3; review_sha b413784575c2939530103ea925d81fee14bac92d; verdict PASS; file /home/xena/work/code/.team/reviews/20261215-mux-tests-real-disk/reviewer-b413784.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info
- critic: critic; review_sha b413784575c2939530103ea925d81fee14bac92d; verdict PASS; file /home/xena/work/code/.team/reviews/20261215-mux-tests-real-disk/critic-b413784.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49466812532/job/152277158563 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49466812532/job/152277157763 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49466812532/job/152277158050 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/152277393273                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49466815692/job/152277161024 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49466815692/job/152277161512 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49466815692/job/152277161536 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49466815692/job/152277161403 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49466815692/job/152277161427 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49466815692/job/152277161405 |

<!-- close-gate:end -->

## Result

**Fix (tests only; no production code changed).**

- `conftest.py:53-65`: added autouse `_ample_free_space_for_mux` fixture that patches `mux.os.statvfs` to report a 100%-free faked filesystem. Both free-space seams use `os.statvfs`: `_fs_space` (`mux.py:253`, for `enforce_free_space_floor`) and `_free_bytes` (`mux.py:852`, for `has_room`, including `mux.py:194` backup-copy and `mux.py:1033` mux preflight). Floor tests override `mux._fs_space`, `mux._free_bytes`, or `mux.os.statvfs` explicitly after this fixture, so their readings stay their own.
- `tests/test_mux_backup.py:617-619`: the generated `mux.py` wrapper used by the end-to-end pass test now gives the pass-start prune an explicit ample reading (`1_000_000 / 1_000_000`) and the per-episode check an explicit below-floor reading (`96_000 / 1_000_000`); neither reads the host.
- `tests/test_mux_backup.py:244-245` (`_merge_pass` helper) and `tests/test_sidecar_output.py:231-232` (`_pass` helper): subprocess mux runs that are not about the floor set `MIN_FREE_GB=0` and `MUX_BACKUP_MIN_FREE_PCT=0` so they cannot return `skip-no-room` because of the host disk.
- Other tests files exercising the mux free-space path: `tests/test_mux_backup.py`, `tests/test_sidecar_output.py` (both in Owns' "any other tests/" allowance). `tests/test_mux.py` itself needed no edit because the shared fixture covers it.

**Tests reaching the free-space check (file:line of test function).**

Production seams cited above: `mux.py:253` (`_fs_space`, `os.statvfs`), `mux.py:852` (`_free_bytes`, `os.statvfs`), `mux.py:259` (`enforce_free_space_floor`, calls `_fs_space` at `mux.py:278`), `mux.py:194` (`make_backup` calls `has_room(_free_bytes(...))`), `mux.py:1033` (`process` calls `has_room(_free_bytes(...))`).

- `tests/test_mux.py`: `:274` test_process_remuxes_a_file_that_already_has_a_dubtitles_track; `:288` test_process_remuxes_a_file_whose_stamp_is_from_an_older_pipeline_version; `:317` test_process_reports_a_failed_stamp_write_and_keeps_the_sidecar; `:341` test_mp4_stamp_write_failure_keeps_orig_and_creates_no_final; `:392` test_mkv_stamp_write_failure_never_deletes_the_only_copy; `:405` test_mp4_stamp_write_failure_leaves_orig_and_no_mkv; `:418` test_stamp_written_from_the_temp_file_matches_the_final_file; `:458` test_failed_cross_device_copy_keeps_temp_output_and_drops_stamp; `:491` test_finalize_failure_removes_the_stamp_written_this_run; `:506` test_failure_after_a_completed_rename_keeps_the_valid_stamp; `:564` test_failed_finalize_rename_fails_marker_blocks_next_sweep; `:585` test_failed_finalize_rename_succeeds_marker_blocks_next_sweep; `:603` test_normal_mux_and_stamp_failure_write_no_recovery_marker; `:615` test_recovery_marker_wins_over_a_valid_stamp; `:624` test_plain_rename_failure_takes_no_recovery_path_and_retries; `:650` test_mp4_recovery_warning_says_original_is_intact; `:660` test_unwritable_recovery_marker_log_is_accurate; `:684` test_mkv_source_never_removes_orig; `:710` test_process_records_verification_failure_as_mux_build_error; `:769` test_genuinely_signs_free_episode_muxes_normally; `:1006` test_a_gated_show_holds_an_episode_with_a_pending_accepted_repair; `:1024` test_a_gate_holds_only_on_accepted_repairs_not_on_guard_rejections; `:1102` test_an_opted_in_operator_is_told_when_a_show_cannot_be_resolved; `:1119` test_the_unresolved_warning_is_not_repeated_per_episode; `:1134` test_a_listed_show_that_never_matches_anything_is_reported; `:1154` test_a_queued_line_that_already_has_a_verdict_does_not_hold_the_episode; `:1182` test_an_entry_orphaned_by_a_version_bump_does_not_hold_the_episode; `:1249` test_process_records_unexpected_mux_exception_as_crashed; `:1278` test_process_post_stamp_cleanup_failure_still_records_ok; `:1306` test_process_orig_removal_failure_still_removes_sidecars; `:1340` test_process_post_stamp_cleanup_removes_a_stale_ass_part; `:1402` test_source_changed_mid_mux_is_not_overwritten; `:1424` test_two_concurrent_mux_runs_loser_returns_already_muxed; `:1452` test_two_concurrent_mux_runs_both_outcomes_muxed_and_already_muxed; `:1489` test_race_interleaving_second_check_keeps_winner_stamp; `:1521` test_process_cleans_up_old_unique_temps_for_stem.
- `tests/test_mux_backup.py`: `:66` test_a_mux_leaves_a_hardlink_with_the_original_inode_and_bytes; `:77` test_an_mp4_original_keeps_its_own_name_in_the_backup; `:84` test_a_dry_run_makes_no_backup; `:98` test_a_remux_replaces_the_backup_so_there_is_one_slot_per_video; `:108` test_a_link_failure_falls_back_to_a_copy_when_there_is_room; `:123` test_a_link_failure_with_no_room_refuses_the_mux_and_leaves_the_original_untouched; `:144` test_a_failed_copy_refuses_too; `:199` test_main_prune_backups_flag; `:278` test_muxing_removes_the_sidecar_a_previous_sidecar_delivery_left; `:317` test_the_exdev_copy_fallback_leaves_the_backup_holding_the_original_bytes; `:326` test_a_failed_exdev_copy_leaves_the_original_intact_and_the_backup_too; `:423` test_days_zero_deletes_the_backup_right_after_a_verified_mux; `:440` test_days_zero_keeps_the_backup_when_the_mux_does_not_succeed; `:449` test_the_default_14_days_keeps_the_backup_after_a_mux; `:491` test_below_the_floor_the_oldest_backups_go_first_until_it_is_cleared; `:502` test_above_the_floor_nothing_is_deleted; `:510` test_floor_zero_turns_it_off; `:518` test_a_backup_held_by_a_recovery_marker_is_never_deleted; `:528` test_the_backup_of_the_video_being_muxed_is_protected; `:536` test_a_backup_that_still_shares_an_inode_with_a_live_file_frees_nothing_and_is_kept; `:549` test_an_unreachable_floor_is_reported_once_by_the_pass_and_not_by_the_per_backup_call; `:561` test_only_the_filesystem_below_the_floor_is_touched; `:573` test_a_new_backup_makes_room_first_without_touching_its_own_slot; `:587` test_the_pass_hands_its_root_to_the_per_episode_mux_call_only; `:673` test_a_sigkill_mid_copy_leaves_a_marker_and_every_delete_path_keeps_the_backup; `:695` test_the_marker_is_gone_once_the_copy_has_succeeded_and_been_verified; `:702` test_a_short_copy_is_a_failed_copy_and_keeps_the_marker; `:710` test_a_same_device_rename_writes_no_marker_at_all; `:722` test_a_renamed_or_sidecar_redelivered_episodes_backup_ages_out; `:783` test_the_floor_measures_once_and_pays_the_deficit_with_each_deleted_backups_allocated_size; `:798` test_a_filesystem_that_cannot_be_measured_is_reported_once_per_pass_and_nothing_is_deleted.
- `tests/test_sidecar_output.py`: `:342` test_mux_redelivers_a_legacy_stamp_in_sidecar_mode_and_a_sidecar_stamp_in_mux_mode; `:409` test_a_stamp_for_the_other_mode_does_not_skip_the_episode (subprocess `_pass` with `OUTPUT_MODE=mux` at `:414`/`:419`).

**Floor tests set free space explicitly (above/below, never host).**

- `tests/test_mux.py:68` test_has_room_boundary: pure `has_room` values above and below (`10 GB` and `2 GB` against a `1 GB` source; no disk read).
- `tests/test_mux_backup.py:108` (`_free_bytes` ample at `:116`), `:123` (`_free_bytes` ample then zero at `:132`), `:144` (`_free_bytes` ample at `:156`).
- `tests/test_mux_backup.py:491` below floor (`_fake_free` at `:494`); `:502` at/above floor (`:505`); `:510` floor off with below-floor reading (`:513`); `:518` below floor (`:522`); `:528` below floor (`:531`); `:536` below floor (`:544`); `:549` unreachable below floor (`:552`); `:561` one root above, one below (`:568`); `:573` below floor (`:580`); `:587` subprocess prune ample at `:617` and per-episode below floor at `:619`; `:673` below floor (`:689`); `:722` below floor (`:740`); `:783` below floor (`:792`); `:798` unmeasurable `statvfs` (`:805`).
- `tests/test_sidecar_output.py:342` skip-no-room via explicit `has_room` false at `:355`; `:409` subprocess mux with `MIN_FREE_GB=0` / `MUX_BACKUP_MIN_FREE_PCT=0` from `_pass` at `:231-232`.
- `tests/test_mux_backup.py` `_merge_pass` helper (`:211`) sets `MIN_FREE_GB=0` and `MUX_BACKUP_MIN_FREE_PCT=0` at `:244-245` for the age/prune subprocess tests.

**5%-free proof.**

Simulated disk: `os.statvfs` patched to total 1,000,000,000 bytes with 50,000,000 free (5%). Ran from a detached temporary worktree of `origin/main` (6b0efef).

`origin/main`, named test:

```
FAILED tests/test_mux.py::test_process_remuxes_a_file_that_already_has_a_dubtitles_track
E       AssertionError: assert 'skip-no-room' == 'plan'
tests/test_mux.py:279: AssertionError
  skip (low disk): ep.mkv
1 failed in 0.42s
```

Fixed branch, full mux suite (`tests/test_mux.py tests/test_mux_backup.py tests/test_mux_sub_source.py tests/test_sidecar_output.py`), same 5%-free patch:

```
305 passed in 19.24s
```

**Verification.**

- Full suite (`.venv/bin` first on PATH): `5445 passed in 316.60s (0:05:16)`
- `procoder lint conftest.py tests/test_mux_backup.py tests/test_sidecar_output.py`: `procoder lint: 0 finding(s) (0 blocking)`
- `procoder check` (`.venv/bin` first on PATH): `procoder gate: 3 clean, 0 unformatted, 0 unchecked, 0 out of scope, 103 hygiene finding(s) (0 blocking)`
- `git diff --stat origin/main...HEAD` after this commit (Owns files only): `conftest.py`, `tests/test_mux_backup.py`, `tests/test_sidecar_output.py`, `.procoder/todo/20261215-mux-tests-real-disk.md` (the pre-existing dispatch commit plus this Result). No production file changed.

### Round 2 (reviewer N1)

- `conftest.py:53-61`: `_ample_free_space_for_mux` now patches `mux._fs_space` and `mux._free_bytes` directly with ample values; it no longer touches stdlib `os.statvfs`, so non-mux tests see the real `os.statvfs`.
- `tests/test_mux_backup.py:798-807`: the unmeasurable-filesystem floor test now patches `mux._fs_space` explicitly at `:801` (`lambda path: None`) instead of `mux.os.statvfs`. All other floor tests keep overriding `_fs_space`/`_free_bytes` explicitly in their bodies, so their readings stay above or below the limit as written.
- `tests/test_mux_backup.py:810-814`: added `test_ample_disk_fixture_does_not_patch_os_statvfs`, asserting `os.statvfs` is still the object captured at collection time (fails under the old `mux.os.statvfs` patch).
- 5%-free proof re-run with the new direct seam stubs: `origin/main` (`bb3bbf4`) named test `1 failed in 0.18s` (`assert 'skip-no-room' == 'plan'`); fixed branch full mux suite `306 passed in 18.09s` (306 includes the new tiny test).
- Full suite (`.venv/bin` first on PATH): `5446 passed in 297.22s (0:04:57)`
- `procoder lint conftest.py tests/test_mux_backup.py tests/test_sidecar_output.py`: `procoder lint: 0 finding(s) (0 blocking)`
- `procoder check` (`.venv/bin` first on PATH): `procoder gate: 2 clean, 0 unformatted, 0 unchecked, 0 out of scope, 54 hygiene finding(s) (0 blocking)`
- `git diff --stat origin/main...HEAD` still lists only Owns files: `conftest.py`, `tests/test_mux_backup.py`, `tests/test_sidecar_output.py`, and this task file; no production file changed.

### Round 3 (critic K1, I1)

- `tests/test_mux_backup.py`: K1 — `test_a_filesystem_that_cannot_be_measured_is_reported_once_per_pass_and_nothing_is_deleted` now restores the real `_fs_space` (captured at module import as `_REAL_FS_SPACE`, before the autouse fixture) and makes `mux.os.statvfs` raise via monkeypatch, so the real `statvfs` error path (`_fs_space` → `None`, floor off) is exercised again. I1 — added direct unit tests against a fake `statvfs`: `_fs_space` reads `f_bavail`/`f_blocks` × `f_frsize` (None on OSError or `f_blocks == 0`), and `_free_bytes` reads `f_bavail` (`float("inf")` on OSError); `_REAL_FREE_BYTES` is captured at module import too.
- Proof by mutation (production code restored after each):
  - `_fs_space` `except OSError: return (0, 1)`: `test_a_filesystem_that_cannot_be_measured…` FAILED (`assert 1 == 0` — it pruned `.a.mkv.dubtitlerr-orig` at 0.0% free).
  - `_free_bytes` `except OSError: return 0`: `test_free_bytes_reads_f_bavail_and_returns_infinity_when_unmeasurable` FAILED (`assert 0 == inf`).
  - `_fs_space` free from `f_blocks` instead of `f_bavail`: `test_fs_space_reads_f_bavail_and_f_blocks_with_the_fragment_size` FAILED (`(100000, 100000) != (5000, 100000)`).
  - `_free_bytes` `f_bfree` instead of `f_bavail`: `test_free_bytes_reads_f_bavail_and_returns_infinity_when_unmeasurable` FAILED (`assert 99000 == 7000`).
- Targeted: `.venv/bin` first on PATH, `python -m pytest -o addopts="" -q tests/test_mux_backup.py` → `90 passed in 2.72s`.
- `ruff check` → `All checks passed!`; `ruff format --check` → `1 file already formatted`.
- Full suite (`.venv/bin` first on PATH, `python -m pytest`): `5449 passed in 317.44s (0:05:17)`.
- Gate (`.venv/bin` first on PATH, `procoder check tests/test_mux_backup.py .procoder/todo/20261215-mux-tests-real-disk.md`): `procoder gate: 2 clean, 0 unformatted, 0 unchecked, 0 out of scope, 52 hygiene finding(s) (0 blocking)`.
- `git diff --stat origin/main...HEAD` lists only Owns files.

## Review

fb01113 reviewer @ code-reviewer4: PASS, verdict file reviews/20261215-mux-tests-real-disk/reviewer-fb01113.json

Checked: HEAD is fb01113 (matches REVIEW_SHA). Only `conftest.py`, `tests/test_mux_backup.py`, `tests/test_sidecar_output.py` and this task file changed; no production file changed. The root `conftest.py` is the right home for the fixture: it already holds the shared autouse fixtures (word list, wiki cache, accounts, output mode) and there is no `tests/conftest.py`. The fixture patches the two actual seams (`mux.os.statvfs`, used by `mux._fs_space` and `mux._free_bytes`); every floor test overrides `_fs_space`/`_free_bytes` (or `statvfs` in the unmeasurable case) in the test body after the autouse fixture, so mutating `has_room` or `enforce_free_space_floor` still fails those assertions. Subprocess helpers either patch `_fs_space` explicitly (`test_mux_backup.py:617-619`) or set `MIN_FREE_GB=0` / `MUX_BACKUP_MIN_FREE_PCT=0` (`test_mux_backup.py:244-245`, `test_sidecar_output.py:231-232`). The 5%-free proof mechanism is sound: with no fixture on origin/main, `_free_bytes` sees 5% free and `has_room` rejects before `plan`; on this branch the fixture and zero floors bypass the host reading. Result pastes the full-suite line `5445 passed in 316.60s (0:05:16)` and gate `3 clean, 0 unformatted, 0 unchecked, 0 out of scope, 103 hygiene finding(s) (0 blocking)`.

- **N1 [nit] `conftest.py:65`: `monkeypatch.setattr(mux.os, "statvfs", ...)` patches the shared stdlib `os` module for every test, not just mux.** No current non-mux code or test calls `os.statvfs`/`shutil.disk_usage` (grep across the repo), so nothing is hidden today; but a future or non-mux test touching disk usage would silently see ~4 TB free and could hide a disk-full bug. Patch `mux._fs_space` and `mux._free_bytes` directly instead (and make `tests/test_mux_backup.py:805` patch `_fs_space`), or scope the fixture to mux tests.

f69102f reviewer @ code-reviewer3: PASS, verdict file reviews/20261215-mux-tests-real-disk/reviewer-f69102f.json

Checked: HEAD is f69102f (matches REVIEW_SHA); criteria hash matches; `git diff --stat origin/main...HEAD` lists only `conftest.py`, `tests/test_mux_backup.py`, `tests/test_sidecar_output.py` and this task file, with no production change. The autouse fixture now patches `mux._fs_space` and `mux._free_bytes` directly, and `test_ample_disk_fixture_does_not_patch_os_statvfs` passes. In a scratch copy I disabled the floor condition in `enforce_free_space_floor` and the below-floor/measure-once/one-filesystem tests failed; disabling `has_room` made `test_has_room_boundary` and the no-room backup test fail. With `os.statvfs` patched to 5% free, the named test on origin/main fails with `skip-no-room == plan` while the branch mux suite passes `306 passed`. Full suite with `.venv/bin` first on `PATH`: `5446 passed in 311.03s`; `procoder lint` reports 0 findings.

29b574b critic @ critic: REJECT, verdict file reviews/20261215-mux-tests-real-disk/critic-29b574b.json

Checked: HEAD is 29b574b (matches REVIEW_SHA); the criteria hash matches. `git diff --stat origin/main...HEAD` lists `conftest.py`, `tests/test_mux_backup.py`, `tests/test_sidecar_output.py` and this task file. The autouse fixture patches only `mux._fs_space` and `mux._free_bytes` through monkeypatch, so they're restored after every test, and `os.statvfs` is untouched. Importing `mux` in the root fixture adds nothing at full-suite collection, where test modules import it already.

Mutation run, `tests/test_mux_backup.py tests/test_mux.py tests/test_sidecar_output.py` against scratch copies of origin/main and HEAD, with `.venv/bin` first on PATH:

| Mutation in `mux.py`                                                                                    | origin/main | HEAD       |
| ------------------------------------------------------------------------------------------------------- | ----------- | ---------- |
| A: `_fs_space` returns `(0, 1)` (unmeasurable reads as full) instead of `None` when `os.statvfs` raises | 1 failed    | 286 passed |
| B: `_free_bytes` returns 0 instead of `inf` when `os.statvfs` raises                                    | 285 passed  | 286 passed |
| C: the floor check `free >= total * floor / 100` inverted                                               | 10 failed   | 10 failed  |
| D: `_fs_space` reports total blocks as free                                                             | 285 passed  | 286 passed |

- [should-fix] K1 `tests/test_mux_backup.py:801`: the floor's "cannot be measured" test now stubs `_fs_space` itself, and the autouse fixture stubs it everywhere else. So the real `_fs_space` error path (`os.statvfs` raising leads to `None`, and the floor is off) is no longer exercised by any test.
  - On main, mutation A was killed by that test. Here it survives.
  - That path decides whether an unmeasurable disk deletes backups, so losing its only test is a real coverage regression, not a vacuous pass.
  - Fix: keep this test at the real seam. Capture the real `mux._fs_space` at module import (before the fixture runs, as `_REAL_OS_STATVFS` does), restore it in this one test, and make `os.statvfs` raise through `monkeypatch.setattr(mux.os, "statvfs", ...)`. That patch is scoped to the test and undone after it, unlike the global stub N1 removed. Then mutation A fails it again.
- [info] I1: mutations B and D survive on both main and HEAD. Neither the real `_free_bytes` (unmeasurable means unlimited) nor the `f_bavail` versus `f_blocks` choice in `_fs_space` has a direct test. This was already the case, but now that both seams are stubbed suite-wide, a direct unit test of each against a fake `statvfs` result would be the only guard.

b413784 reviewer @ code-reviewer3: PASS, verdict file reviews/20261215-mux-tests-real-disk/reviewer-b413784.json

Checked: HEAD is b413784 (matches REVIEW_SHA); criteria hash matches; `git diff --stat origin/main...HEAD` lists only `conftest.py`, `tests/test_mux_backup.py`, `tests/test_sidecar_output.py` and this task file, with no production change. K1 is fixed: the unmeasurable-filesystem test restores the real `_fs_space` and patches `mux.os.statvfs` to raise, exercising the real error path. In a scratch copy I mutated `_fs_space` to return `(0, 1)` instead of `None` and both that test and the direct `_fs_space` test failed; mutating `_free_bytes` from `f_bavail` to `f_bfree` made the direct test fail, and changing its OSError return from `inf` to `0` made it fail again. Full suite with `.venv/bin` first on `PATH`: `5499 passed in 339.64s`.

b413784 critic @ critic: PASS, verdict file reviews/20261215-mux-tests-real-disk/critic-b413784.json

Checked: HEAD is b413784 (matches REVIEW_SHA); the criteria hash matches. Full suite with `.venv/bin` first on PATH: `5499 passed in 323.02s (0:05:23)`.

- **The merge is clean.** Our three files (`conftest.py`, `tests/test_mux_backup.py`, `tests/test_sidecar_output.py`) carry exactly the changed lines of 35e320e. Main's side has the same stat (14 files, +5016/-12) as main's own change.
- **Prior K1 is fixed.** The unmeasurable-filesystem floor test restores the real `_fs_space`, captured at module import before the autouse fixture runs, and makes `mux.os.statvfs` raise through a test-scoped monkeypatch.
- **Prior I1 is fixed.** There are direct unit tests of both helpers against a fake statvfs.
- **Mutation run.** For each mutation of `mux.py` below, `tests/test_mux_backup.py tests/test_mux.py tests/test_sidecar_output.py` was run against a scratch copy of HEAD (baseline 289 passed):

  | Mutation                                                           | Result    |
  | ------------------------------------------------------------------ | --------- |
  | `_fs_space` returns `(0, 1)` instead of `None` when statvfs raises | 2 failed  |
  | `_fs_space` returns a tuple when `f_blocks` is 0                   | 1 failed  |
  | `_fs_space` uses `f_bfree` for free space                          | 1 failed  |
  | `_free_bytes` uses `f_bfree`                                       | 1 failed  |
  | `_free_bytes` returns 0 instead of `inf` on error                  | 1 failed  |
  | floor check inverted                                               | 10 failed |
