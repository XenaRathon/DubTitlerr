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

Outcome: reproduced #280 and fixed it. In sidecar mode a deleted delivered subtitle now comes back on the next merge pass, rebuilt only from data already stored for that episode (no transcription, no model call). Episodes whose sidecar still exists and mux mode are unchanged.

**What a user who deleted a subtitle on purpose sees:** in sidecar mode the next merge pass logs `rebuilt the missing sidecar of <ep>` and `sidecar kept: <file>` and writes the subtitle back beside the video. It keeps returning as long as the `.dubtitles.done` stamp and readable stored data remain. If `.dubtitles.conf.json` cannot be read, the pass instead logs `WARNING: cannot re-deliver <ep>: ...` each pass and leaves the subtitle gone, still without starting a transcription or model call. Deleting the completion stamp and `conf.json` too (the documented "redo from scratch" path) still queues a normal regeneration; there is no per-episode opt-out for deletion.

### What changed

- `common.py`: added `missing_delivered_sidecar()` and a `delivery_state()` answer `redeliver` for a valid sidecar stamp whose recorded delivered file is gone; stamps with no recorded sidecar and files someone else rewrote are not treated as missing.
- `merge_pass.sh`: in sidecar mode enumerates `.dubtitles.done` stamps and feeds only `redeliver` stems into the loop; a `redeliver` stem skips the repair/signs assemble block and goes straight to mux delivery.
- `mux.py`: `process()` detects the deleted sidecar before its stamp skip, rebuilds the source artifact from stored `conf.json` (replaying stored `repair-summary.json` replacements, decision-store removals and deterministic card splits), and for a former `.ass` delivery runs the deterministic `dub_signs_merge.build` signs merge; then normal sidecar delivery stamps and records the new file. Dry run reports a plan only. No repair import/model call and no transcription path.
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

## Review

4d2aed6 reviewer @ code-critic: REJECT, verdict file reviews/20261227-deleted-sidecar/reviewer-4d2aed6.json
criteria 3/3 met
1. [B1] `mux.py:925` — blocker: The rebuild loses a reviewer's stored correction and ships raw ASR in its place, without any warning. _rebuild_deleted_sidecar replays only the repair summary's repaired_lines and the decision store's removals. But repair.py:1984 records in repaired_lines only the repairs that went through the model loop. A human 'correct', 'force' or 'accept' wording applied to a ruled card that is not a model target (repair.py:2050-2085) is not in that list, and neither is a skipped card rescued by apply_human_text (repair.py:1342-1418, the verdict_rescued count). Yet that wording is what repair.py shipped. Reproduced at 4d2aed6 with the coder's own test helpers. conf.json holds 'hello again raw'; the store holds decisions.record(store, 'hello again raw', '', 'correct', text='Hello again, Zoro.'); the delivered .srt said 'Hello again, Zoro.'; the summary has repaired_lines=[] and verdict_rescued=1. After deleting the .srt, mux.process(video, apply=True) returns 'sidecar' and writes 'hello again raw'. The episode ends up worse than what was delivered, and the stamp now marks it as delivered and current, so nothing ever repairs it. Fix: the easiest exact fix is to keep a copy of the delivered file at delivery time, beside conf.json under out_path, and restore that copy; it is also byte-exact for an .ass. Otherwise, apply the stored human rulings the way repair.py's render pass does (_card_ruling, corrected_text, forced_text) instead of re-implementing a subset of it. Add this scenario as a test.
2. [N1] `merge_pass.sh:230` — nit: list_redeliver drops errors without a trace: the per-stem 'except Exception: pass' and the '2>/dev/null' on the python3 call. If common fails to import, or a stamp cannot be read, deleted sidecars are silently never re-delivered and the pass still prints MERGE PASS COMPLETE. The workspace rule is that a fallback logs that it happened. Print one line to stderr per stem that fails, and leave stderr visible.

### Result (round 2)

Outcome: resolved reviewer B1 and N1. Re-delivery now restores a byte-exact copy of what sidecar delivery shipped, or for a pre-copy delivery re-renders from stored data (including human rulings and rescued skipped cards) and refuses with a warning unless its byte size matches the stamp — so raw ASR is never shipped over delivered text. `list_redeliver` reports one stderr line per stem that fails and no longer discards stderr.

#### What changed

- `common.py`: added `DELIVERED_COPY_SUFFIX = ".dubtitles.delivered"` and `delivered_copy_path()` (beside `conf.json`, writer through `out_for`, reader through `out_path`).
- `mux.py`: sidecar delivery stores a byte-exact copy of the shipped file (`_store_delivered_copy`), mux success removes it (`_remove_delivered_copy`), and deleted-sidecar recovery restores that copy first (`_revive_stored_copy`). For a legacy delivery without the copy, the rebuild now replays `DECISIONS_APPLY` human rulings via `decisions.ruling_for` / `corrected_text` / `forced_text` (covering ruled cards outside model targets and rescued skipped cards) plus summary repairs and removals; after rebuilding it compares the artifact's size to the stamp's `sidecar_size` and refuses with a clear log line (removing the rebuilt file) on mismatch.
- `merge_pass.sh`: `list_redeliver` catches `common` import failures and per-stem exceptions, prints one `redeliver check failed for <stem>: ...` line to stderr each, and keeps stderr visible (removed `2>/dev/null`).
- `generate.py`: added `DELIVERED_COPY_SUFFIX` to `SIDECAR_SUFFIXES` so a replaced video's leftover copy is parked/dropped with the other sidecars.
- `tests/test_deleted_sidecar.py`: added the two B1 red-first tests (ruled card outside model targets, rescued skipped card, both with the stored copy removed to exercise legacy replay), a legacy no-copy byte-mismatch refusal test, and an N1 stderr-per-stem test; updated prior re-delivery tests to assert exact bytes.
- `docs/wiki/{Reference,How-To-Guides,Why-It-Works-This-Way}.md`, `docs/AGENT-GUIDE.md`, `changelog.d/deleted-sidecar.md`: updated for the delivered copy, exact restoration, size-checked refusal and stderr reporting.

#### Evidence (B1/N1)

- **Red first:** on the previous code, `tests/test_deleted_sidecar.py` with the two human-ruling tests + legacy refusal test gave `3 failed, 7 passed` (ruled card and rescued card both shipped `hello again raw`; legacy delivery shipped raw ASR as `sidecar` instead of refusing).
- **B1 fixed:** final `pytest -p no:cacheprovider -o addopts="" -q tests/test_deleted_sidecar.py` (repo venv, temp copy, touched test file only) -> `11 passed in 5.24s`. `test_a_ruled_card_outside_the_model_targets_keeps_its_human_wording_after_deletion` and `test_a_skipped_rescued_card_keeps_its_human_wording_after_deletion` assert the re-delivered file is byte-identical to what was shipped; `test_a_legacy_delivery_without_a_stored_copy_refuses_to_ship_different_bytes` asserts `no-stored-subtitle`, no file written, and the `refusing to deliver a different subtitle` warning.
- **N1 fixed:** `test_list_redeliver_reports_a_failure_per_stem_on_stderr` runs the real merge pass with a broken `common.py` and two stamps, asserting two `redeliver check failed for ...: cannot import common` stderr lines.
- **Format/syntax:** `procoder format` clean on `common.py`, `mux.py`, `generate.py`, `tests/test_deleted_sidecar.py`; `py_compile` and `sh -n merge_pass.sh` clean. Full suite and gate not rerun per instruction to run only the touched test files.

#### Escalations

- None.
