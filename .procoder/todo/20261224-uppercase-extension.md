# fix: find videos with upper-case extensions, 278

Status: open
Created: 2026-12-24
Type: code
Review: single
Route: none
Assigned: coder (code-coder)
Reason: free.
Owns: common.py (video lookup), merge_pass.sh, publish_gate.py, tools/export_subtitles.py, tools/export_reviewed.py, tools/reclaim_orphans.py, their tests, changelog fragment, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-mkv, branch `fix/uppercase-ext`

## Description

Read `/home/xena/work/code/.team/roles/coder.md` and the repo AGENTS.md. Videos whose extension is not lower case (.MKV, .Mp4) are found by the sweep but not by find_video, merge_pass.sh, the publisher or the gate, so they never get a subtitle. Make every lookup case-insensitive through one shared helper. Mux mode writes stem + ".mkv": it must replace the original, never leave two copies or delete the wrong file. Test first (failing test in its own commit). One small change, nothing else.

## Acceptance criteria

- [ ] An episode named .MKV is delivered, stamped and published like a .mkv one.
- [ ] Mux mode on an upper-case file leaves exactly one video, with the track.

## Evidence

## Result

Outcome: video lookup is case-insensitive through `common.find_video`, which returns the actual on-disk path. Videos named `.MKV`, `.Mp4` or other mixed-case extensions are found by the merge pass, publish gate, subtitle exporters and orphan re-key tool, and mux mode on an upper-case MKV leaves exactly one `.mkv` carrying the track.

1. **What changed.**
   - `common.py`: `find_video` keeps the lowercase fast path, then scans the episode directory for an exact stem plus any `VIDEO_EXTS` suffix ignoring extension case, returning the actual filename in deterministic `VIDEO_EXTS` order.
   - `merge_pass.sh`: replaced the lowercase `mkv mp4 m4v` loop with `common.find_video`, passing the real path (including upper-case extension) to `mux.py`.
   - `publish_gate.py`, `tools/export_subtitles.py`, `tools/export_reviewed.py`: replaced their local extension loops and duplicate `VIDEO_EXTS`/`find_video` definitions with the shared `common.find_video` helper.
   - `tools/reclaim_orphans.py`: scans videos with `fn.lower().endswith(common.VIDEO_EXTS)` and uses `common.find_video` for the "video still exists" check.
   - `tests/test_common.py`, `tests/test_merge_pass.py`, `tests/test_publish_gate.py`, `tests/test_export_subtitles.py`, `tests/test_export_reviewed.py`, `tests/test_reclaim_orphans.py`: added upper-case extension coverage for lookup, merge pass invocation, mux-mode single-video delivery, gate probing, export/completed_episodes, reviewed manifest duration and orphan matching; the merge-pass stub now parses upper-case video paths and requires the mux path to exist.
   - `changelog.d/uppercase-ext.md`: Fixed entry.
   - Commits: `8b4669e` tests first; `eb614bd` fix + changelog; branch not pushed.

2. **Evidence.**
   - Red phase before implementation: targeted new tests -> `10 failed, 1 passed` (common lookup three extensions, merge-pass upper-case mux invocation, gate `.MKV`/`.Mp4` probing, export/completed_episodes, reviewed manifest duration, orphan existing-video and orphan re-key checks; the direct mux-mode `.MKV` guard passed as a pre-existing-behaviour check).
   - Targeted after fix: `pytest tests/test_common.py tests/test_merge_pass.py tests/test_publish_gate.py tests/test_export_subtitles.py tests/test_export_reviewed.py tests/test_reclaim_orphans.py -o addopts="" -q --disable-warnings` -> `305 passed in 29.28s`, exit 0; `ruff check` and `ruff format --check` on the changed Python files passed.
   - Full suite: `pytest -o addopts="" -q --disable-warnings` -> `6954 passed, 1 skipped, 3 warnings in 424.96s`, exit 0.
   - Gate: `git diff --name-only origin/main | PATH=<venv>/bin:$PATH procoder check --paths-from -` -> `14 clean, 0 unformatted, 0 unchecked, 0 out of scope, 221 hygiene finding(s) (0 blocking)`, exit 0.
   - Criterion 1 proof: `test_find_video_matches_video_extensions_case_insensitively[.MKV|.Mp4|.m4V]`, `test_merge_pass_muxes_a_video_with_an_upper_case_extension`, `test_video_duration_probes_an_upper_case_extension`, `test_completed_episodes_and_export_episode_handle_an_upper_case_extension`, `test_qualifying_episode_finds_an_upper_case_video_for_its_duration`, and the orphan tests cover lookup, delivery, gate probing and publication; direct `mux.process` on `.MKV` returns `muxed` and stamps it.
   - Criterion 2 proof: `test_mux_mode_on_an_upper_case_video_leaves_one_muxed_video` runs `mux.process("ep.MKV", apply=True)` with `OUTPUT_MODE=mux`, asserts the only video left is `ep.mkv` with the muxed bytes, and asserts the `.dubtitles.done` stamp validates against it. `test_find_video_does_not_match_a_different_base_name` guards against matching a neighbouring episode.

3. **Escalations.**
   - `review_status.py::_find_video` (outside `Owns`) still loops `common.VIDEO_EXTS` directly, so the status view may not see an upper-case-extension video by this lookup even though delivery, stamping and publishing work; left untouched as outside this task's paths.

### Result (round 2)

Outcome: fixes the two reviewer nits on `0adc382`. The status dashboard now uses the shared `common.find_video` lookup, so an upper-case-extension video is seen when deciding staleness, and mux cleanup checks `os.path.samefile(orig, final)` before unlinking the source, so manual mux on a case-insensitive mount no longer deletes the freshly muxed video.

1. **What changed.**
   - `review_status.py`: `_find_video` now delegates to `common.find_video` instead of probing only the lower-case extensions; the docstring records the extra directory listing for mixed-case names.
   - `mux.py`: before removing `orig` after a finalize whose final name differs only by extension, compare `orig` and `final` with `os.path.samefile`; a missing `final` keeps the old unlink path, and any other stat error skips the unlink rather than risk deleting the muxed video.
   - `tests/test_review_status.py`: added the failing upper-case stale test; fixed the cost-bound wrapper so `os.path.exists` probes are not double-counted with the `os.stat` they call.
   - `tests/test_mux.py`: added the failing case-insensitive-mount test that simulates the shared directory entry and fakes `os.path.samefile`; no production mux behavior was broken for the existing stubbed-finalize tests.
   - `changelog.d/uppercase-ext.md`: mentions the status dashboard lookup and the samefile unlink guard.
   - Commits: `e5469e5` tests first; `5d1bde9` fix + changelog + test instrumentation; branch not pushed.

2. **Evidence.**
   - Red phase before the fix: `pytest tests/test_review_status.py::test_a_stamp_stale_only_by_size_shows_as_stale_for_an_upper_case_extension tests/test_mux.py::test_mux_on_a_case_insensitive_mount_does_not_remove_the_muxed_video` -> `2 failed` (status stayed `muxed` instead of `stale`; mux deleted `ep.MKV` and lost the muxed payload).
   - Targeted after fix: `pytest tests/test_review_status.py tests/test_mux.py tests/test_merge_pass.py tests/test_common.py -o addopts="" -q --disable-warnings` -> `226 passed in 26.26s`, exit 0; `ruff check` and `ruff format --check` clean on the four changed files.
   - Full suite: `pytest -o addopts="" -q --disable-warnings` -> `6956 passed, 1 skipped, 4 warnings in 408.45s`, exit 0.
   - Gate: `git diff --name-only origin/main` -> `18 clean, 0 unformatted, 0 unchecked, 0 out of scope, 279 hygiene finding(s) (0 blocking)`, exit 0.
   - N1 proof: `test_a_stamp_stale_only_by_size_shows_as_stale_for_an_upper_case_extension` passes and `test_status_cost_bound` still passes after the wrapper adjustment, so the lower-case fast path remains within the existing touch budget.
   - N2 proof: `test_mux_on_a_case_insensitive_mount_does_not_remove_the_muxed_video` passes with the faked `samefile` returning true for `ep.MKV`/`ep.mkv`; existing `test_process_orig_removal_failure_still_removes_sidecars` and `test_process_post_stamp_cleanup_removes_a_stale_ass_part` still pass, covering the real mp4 unlink path.

3. **Escalations.**
   - None. The previous escalation about `review_status.py::_find_video` is resolved; both files were touched under the reviewer-fix brief's permission.
