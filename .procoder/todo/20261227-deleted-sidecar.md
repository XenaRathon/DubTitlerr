# fix: a deleted sidecar subtitle is made again (#280)

Status: open
Created: 2026-12-27
Type: code
Review: full
Route: none
Assigned: coder2 (code-coder2), reviewer: (code-critic), critic: (code-critic2)
Reason: approved overnight run (user 2026-12-26).
Owns: generate.py, merge_pass.sh and the delivery code they call, their tests, docs, changelog.d/, this file (Result only)
Checkout: /home/xena/work/code/DubTitlerr-sidecar (worktree, branch `fix/deleted-sidecar`)

## Description

Read the repo AGENTS.md first. Issue #280 (https://github.com/XenaRathon/DubTitlerr/issues/280): found by code reading, not reproduced. Write a failing test first; if it does not reproduce, change nothing and show why. Re-deliver only from data already stored for the episode: never start a transcription or a model call because a file is missing, and never for more than the episodes whose sidecar is gone. Under Result, say what a user who deleted a subtitle on purpose would see.

## Acceptance criteria

- [ ] A test that fails on main shows a deleted sidecar is delivered again in sidecar mode.
- [ ] No transcription or model call is triggered by it, and mux mode is unchanged (tests).
- [ ] A `changelog.d/` fragment is added and `procoder check` and the tests of the touched files pass.

## Evidence

## Result

## Result

Outcome: reproduced #280 and fixed it. In sidecar mode a deleted delivered subtitle now comes back on the next merge pass, rebuilt only from data already stored for that episode (no transcription, no model call). Episodes whose sidecar still exists and mux mode are unchanged.

**What a user who deleted a subtitle on purpose sees:** in sidecar mode the next merge pass logs `rebuilt the missing sidecar of <ep>` and `sidecar kept: <file>` and writes the subtitle back beside the video. It keeps returning as long as the `.dubtitles.done` stamp and readable stored data remain. If `.dubtitles.conf.json` cannot be read, the pass instead logs `WARNING: cannot re-deliver <ep>: ...` each pass and leaves the subtitle gone, still without starting a transcription or model call. Deleting the completion stamp and `conf.json` too (the documented "redo from scratch" path) still queues a normal regeneration; there is no per-episode opt-out for deletion.

### What changed

- `common.py`: added `missing_delivered_sidecar()` and a `delivery_state()` answer `redeliver` for a valid sidecar stamp whose recorded delivered file is gone; stamps with no recorded sidecar and files someone else rewrote are not treated as missing.
- `merge_pass.sh`: in sidecar mode enumerates `.dubtitles.done` stamps and feeds only `redeliver` stems into the loop; a `redeliver` stem skips the repair/signs assemble block and goes straight to mux delivery.
- `mux.py`: `process()` detects the deleted sidecar before its stamp skip, rebuilds the source artifact from stored `conf.json` (replaying stored `repair-summary.json` replacements, decision-store removals and deterministic card splits), and for a former `.ass` delivery runs the deterministic `dub_signs_merge.build` signs merge; then normal sidecar delivery stamps and records the new file. Draft run reports a plan only. No repair import/model call and no transcription path.
- `tests/test_deleted_sidecar.py`: 7 tests covering merge-pass re-delivery with no stage calls, scope to only the missing-sidecar episode, generate not queueing/loading a model, stored repair replay, `.ass` signs rebuild, and mux mode unchanged.
- `docs/wiki/{Reference,How-To-Guides,Why-It-Works-This-Way}.md` and `changelog.d/deleted-sidecar.md`: documented the re-delivery behavior and what an intentional deletion sees.

### Evidence

- **Red first (fails on main):** `pytest -p no:cacheprovider -o addopts="" -q tests/test_deleted_sidecar.py` on the unmodified copy gave `5 failed, 2 passed`: merge-pass delete/re-deliver tests had no sidecar recreated, direct `mux.process` returned `no-sub`, and the `.ass` rebuild failed. After the fix: `7 passed in 6.30s`.
- **Acceptance 1 (deleted sidecar delivered again):** `test_a_deleted_sidecar_is_delivered_again_without_running_repair_or_signs` delivers, deletes the `.srt`, runs the real `merge_pass.sh` again, and asserts the sidecar is back with the conf text and `MERGE PASS COMPLETE`; `test_a_deleted_sidecar_is_rebuilt_from_stored_repairs_without_a_model` asserts stored repaired text returns after deletion.
- **Acceptance 2 (no transcription/model call; mux unchanged):** the merge-pass test resets the stub call log and asserts `calls == []` on re-delivery; `test_generate_does_not_queue_or_load_a_model_for_a_deleted_sidecar` asserts `needs_work`/tier stay done and `_load_model` is never called; `test_a_deleted_ass_sidecar_is_rebuilt_with_the_signs_stage` blocks `repair` import and uses only `dub_signs_merge.build`; `test_only_the_episode_whose_sidecar_is_gone_is_touched` leaves the sibling sidecar byte/mtime-identical with no stage calls; `test_mux_mode_never_rebuilds_a_sidecar` and `test_mux_mode_merge_pass_leaves_a_muxed_episode_alone` assert mux mode creates no subtitle and runs no stage.
- **Acceptance 3 (changelog + gate + touched tests):** `changelog.d/deleted-sidecar.md` added. Touched/related suites: `pytest ... tests/test_deleted_sidecar.py tests/test_sidecar_output.py tests/test_sidecar_followups.py tests/test_sidecar_readers.py tests/test_stale_republish.py tests/test_merge_pass.py tests/test_merge_pass_app_dir.py tests/test_merge_pass_runtime_env.py tests/test_mux.py tests/test_mux_backup.py tests/test_common.py` -> `551 passed in 102.80s`. Full suite with repo venv (Python 3.13): `python -m pytest -p no:cacheprovider -o addopts="" -q` -> `7220 passed, 1 skipped, 1 warning in 386.16s`. `procoder format` clean on changed Python files; `procoder check --paths-from /tmp/deleted-sidecar-paths.txt` -> `gate: 9 clean, 0 unformatted, 0 unchecked, 0 out of scope, 29 hygiene finding(s) (0 blocking)`.
- **Not run / environment note:** a system-Python (3.14) full run had 3 unrelated environment failures (a recursion-depth JSON test and two subprocess tests without `pysubs2`); the repo venv run above is the passing one.

### Escalations

- None.
