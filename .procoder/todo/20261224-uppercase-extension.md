# fix: find videos with upper-case extensions, 278

Status: closed 2026-12-25
Created: 2026-12-24
Type: code
Review: full
Route: none
Assigned: coder (code-coder)
Reason: free.
Owns: common.py (video lookup), merge_pass.sh, publish_gate.py, tools/export_subtitles.py, tools/export_reviewed.py, tools/reclaim_orphans.py, their tests, changelog fragment, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-mkv, branch `fix/uppercase-ext`

## Description

Read `/home/xena/work/code/.team/roles/coder.md` and the repo AGENTS.md. Videos whose extension is not lower case (.MKV, .Mp4) are found by the sweep but not by find_video, merge_pass.sh, the publisher or the gate, so they never get a subtitle. Make every lookup case-insensitive through one shared helper. Mux mode writes stem + ".mkv": it must replace the original, never leave two copies or delete the wrong file. Test first (failing test in its own commit). One small change, nothing else.

## Acceptance criteria

- [x] An episode named .MKV is delivered, stamped and published like a .mkv one.
- [x] Mux mode on an upper-case file leaves exactly one video, with the track.

## Evidence

<!-- close-gate:begin sha256=2efa4724725f4e23662a23da7d4073ecc603aaeb814813e284948221d24cc74e -->

Head: f6a624eafffd03a5198d42791bd5869994642640
Criteria sha256: f5fb568d436fa7b16c20f32b631ca7dd316d6b34976d40692f396cd487603bfa

- reviewer: code-reviewer; review_sha 23864a1c6939ff60c89646202c4b2bbdf0d670f9; verdict PASS; file /home/xena/work/code/.team/reviews/20261224-uppercase-extension/reviewer-23864a1.json; findings: 0 blocker, 0 should-fix, 1 nit, 1 info
- critic: critic; review_sha 8e6d0a60ac7016d8b50d90d66ae2bf91d4e7d16b; verdict PASS; file /home/xena/work/code/.team/reviews/20261224-uppercase-extension/critic-8e6d0a6.json; findings: 0 blocker, 0 should-fix, 2 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51719067540/job/159881079439 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51719067540/job/159881079388 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51719067540/job/159881078928 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/159881300540                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51719066062/job/159884486090 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51719066062/job/159884482778 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51719066062/job/159884420726 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51719066062/job/159884489092 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51719066062/job/159884422829 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51719066062/job/159884423366 |

<!-- close-gate:end -->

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

### Result (round 3)

Outcome: hardens the case-only unlink guard for CIFS `noserverino`, logs `samefile`/`listdir` failures with both file names, and brings the status dashboard read budget and its test in line with the mixed-case directory listing.

1. **What changed.**
   - `mux.py`: added `_only_case_differs()`; when cleanup names differ only by case and `os.path.samefile` returns false, `os.listdir(dirname)` must show both exact basenames as separate entries before the old original is removed. A `samefile` `OSError` now logs a `WARNING` naming both files and the error and keeps the original; a `listdir` error or a single directory entry also logs a warning and keeps it.
   - `specs/webui-status-dashboard/spec.md`: both read-budget lines now allow the one `os.listdir` only when the video extension differs in case; the no-`os.walk` rule is unchanged.
   - `tests/test_mux.py`: parametrized the case-insensitive-mount test over `samefile` true and false (`noserverino`), added a `listdir` failure test, a `samefile` `PermissionError` warning/both-files test, and a case-sensitive both-spellings test that still removes the old original.
   - `tests/test_review_status.py`: `test_status_cost_bound` now counts `os.listdir` against the episode directory and adds a mixed-case `.MKV` probe asserting one listing and at most 10 touches, while the lower-case probe stays at zero listings and at most 9 touches.
   - `changelog.d/uppercase-ext.md`: mentions the directory-entry guard and failure warning.
   - Commits: `b7d3f24` tests first; `487d361` fix + spec + budget test + changelog; branch not pushed.

2. **Evidence.**
   - Red phase before the fix: `pytest tests/test_mux.py::test_mux_on_a_case_insensitive_mount_does_not_remove_the_muxed_video tests/test_mux.py::test_case_only_names_keep_orig_when_listdir_cannot_show_both_spellings tests/test_mux.py::test_samefile_error_logs_a_warning_and_keeps_both_videos` -> `3 failed` (the false `samefile` CIFS case and listdir-failure case deleted `ep.MKV`; the samefile error emitted no warning).
   - Targeted after fix: `pytest tests/test_mux.py tests/test_review_status.py tests/test_merge_pass.py tests/test_common.py -o addopts="" -q --disable-warnings` -> `230 passed in 36.78s`, exit 0; `ruff check` and `ruff format --check` clean on the changed Python files.
   - Full suite: `pytest -o addopts="" -q --disable-warnings` -> `6960 passed, 1 skipped, 2 warnings in 407.26s`, exit 0.
   - Gate (`git diff --name-only origin/main | PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -`): exit 0, `19 clean, 0 unformatted, 0 unchecked, 0 out of scope, 280 hygiene finding(s) (0 blocking)`.
   - Reviewer items: (1) case-only names remove the original only when `test_case_only_names_remove_orig_when_listdir_shows_both_spellings` sees both entries; the `samefile-false-cifs-inode` and listdir-failure tests keep the single muxed entry. (2) `test_samefile_error_logs_a_warning_and_keeps_both_videos` asserts the `WARNING` contains `ep.mp4`, `ep.mkv` and the error, and both files remain. (3) spec lines 11 and 67 state the one mixed-case listing, and `test_status_cost_bound` counts that listing (`listings[probed_upper] == 1`, touches <= 10; lower-case listings == 0, touches <= 9).

3. **Escalations.**
   - None.

### Result (round 4)

Outcome: fixes the two critic nits on `ebb2efc`. `common.find_video` no longer returns a dangling symlink from its directory-scan fallback (upper-case or lower-case extension), and `mux.py` keeps the original when `samefile` raises `FileNotFoundError` without a proven final file.

1. **What changed.**
   - `common.py`: the scan fallback now skips a matched name unless `os.path.exists(full)` is true, restoring the lower-case probes' presence rule for dangling video symlinks; valid symlinks still resolve to the link path.
   - `mux.py`: `samefile`'s `FileNotFoundError` branch now sets `same = True` and keeps `orig` instead of falling back to an unproven unlink.
   - `specs/webui-status-dashboard/spec.md`: read-budget lines now allow up to 5 video-lookup touches (the extra presence stat for a scanned name) plus the one mixed-case `os.listdir`.
   - `tests/test_common.py`: parametrized dangling-symlink regression test for `.MKV` and `.mkv`, plus a valid-symlink guard.
   - `tests/test_mux.py`: added a test where `samefile` raises `FileNotFoundError` with the final absent and asserts `orig` stays and no `ep.mkv` is created.
   - `tests/test_review_status.py`: budget assertion updated for the scanned-name presence stat (`<= 11` touches, one listing).
   - `changelog.d/uppercase-ext.md` and this task file updated.
   - Commits: `9568e82` tests first; `bb4a947` fix + spec + budget test + changelog; branch not pushed.

2. **Evidence.**
   - Red phase before the fix: `pytest -q tests/test_common.py::test_find_video_ignores_a_dangling_symlink tests/test_common.py::test_find_video_still_returns_a_valid_symlink tests/test_mux.py::test_samefile_file_not_found_without_final_keeps_orig` -> `3 failed` (both dangling symlinks returned the link path; `orig` was deleted when `final` was absent).
   - Targeted after fix: `pytest -o addopts="" -q --disable-warnings tests/test_common.py tests/test_mux.py tests/test_merge_pass.py tests/test_review_status.py` -> `234 passed in 21.71s`, exit 0; `ruff check` and `ruff format --check` clean on changed Python files.
   - Full suite: `pytest -o addopts="" -q --disable-warnings` -> `6964 passed, 1 skipped, 2 warnings in 351.41s`, exit 0.
   - Gate (`git diff --name-only origin/main | PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -`): exit 0, `19 clean, 0 unformatted, 0 unchecked, 0 out of scope, 282 hygiene finding(s) (0 blocking)`.
   - Critic N2: `test_find_video_ignores_a_dangling_symlink[.MKV]` and `[.mkv]` both return `None`; `test_find_video_still_returns_a_valid_symlink` confirms a working symlink is still returned.
   - Critic N1: `test_samefile_file_not_found_without_final_keeps_orig` keeps `ep.mp4` and creates no `ep.mkv`; existing `test_process_orig_removal_failure_still_removes_sidecars` still passes.
   - Budget: `test_status_cost_bound` counts one mixed-case `os.listdir` and at most 11 touches, matching the updated spec lines 11 and 67.

3. **Escalations.**
   - None.

### Result (round 5)

Outcome: closes the CodeQL path-injection alerts in `common.find_video` by resolving and containing every path before it is touched, and logs the same warning when `samefile` fails because the final vanished. Non-web callers and symlinked libraries keep working, and escaping paths are refused.

1. **What changed.**
   - `common.py`: added `contain_under(root, path)` copied verbatim from `DubTitlerr-applyq/common.py` (realpath + prefix check, dot segments refused, returns the resolved path); `find_video` now validates the episode directory and every candidate with it (optional `root` for callers with an explicit library root), uses only contained paths in `os.path.exists`/`os.listdir`, and returns `None` for escaping paths while preserving the on-disk spelling for valid symlinks.
   - `mux.py`: `samefile`'s `FileNotFoundError` branch now logs the same `WARNING` as the `OSError` branch (both file names and the error) and keeps `orig`.
   - `tests/test_common.py`: added `contain_under` resolution/refusal tests and `find_video` tests for dot segments, a symlinked video escaping its directory, a symlinked library that must still work, and an explicit root.
   - `tests/test_mux.py`: `test_samefile_file_not_found_without_final_keeps_orig` now asserts the warning names both files and the error.
   - `changelog.d/uppercase-ext.md`: records containment and the vanished-final warning.
   - Commits: `abda4bc` tests first; `5750c3f` fix + changelog; branch not pushed.

2. **Evidence.**
   - Red phase before the fix: the 7 targeted tests -> `6 failed, 1 passed` (`contain_under` missing, dot-segment and escaping-symlink paths returned a video, explicit-root keyword rejected, `FileNotFoundError` branch emitted no `WARNING`; the symlinked-library regression passed as a pre-existing-behaviour check).
   - Targeted after fix: `pytest -o addopts="" -q --disable-warnings tests/test_common.py tests/test_mux.py tests/test_review_workspace_audio.py tests/test_export_subtitles.py tests/test_review_status.py tests/test_merge_pass.py tests/test_publish_gate.py tests/test_export_reviewed.py tests/test_reclaim_orphans.py` -> `444 passed in 25.99s`, exit 0; `ruff check` and `ruff format --check` clean on changed Python files.
   - Full suite: `pytest -o addopts="" -q --disable-warnings` -> `6970 passed, 1 skipped, 2 warnings in 345.01s`, exit 0.
   - Helper parity: AST comparison of `contain_under` in `common.py` against `../DubTitlerr-applyq/common.py` -> `identical: True`.
   - Gate (`git diff --name-only origin/main | PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -`): exit 0, `19 clean, 0 unformatted, 0 unchecked, 0 out of scope, 286 hygiene finding(s) (0 blocking)`.
   - CodeQL itself is not installed in this sandbox (unverified); the three sink expressions now consume the resolved paths returned by `contain_under`.

3. **Escalations.**
   - None.

### Result (round 6)

Outcome: fixes the post-scan reviewer S1 on `0b996b27`. `contain_under` is now a lexical containment check (`os.path.abspath` + prefix check, no symlink resolution), so symlinked videos and symlinked season folders (debrid/rclone/*arr libraries) are found again as at `c9694f6`, while dot-dot escapes and paths lexically outside the root are still refused.

1. **What changed.**
   - `common.py`: `contain_under(root, path)` now normalizes with `os.path.abspath` and checks `startswith(abs_root + os.sep)` without `os.path.realpath`, returning the lexical absolute path; dot segments are still refused lexically and `find_video` uses the contained lexical paths for every probe and listing while returning the original on-disk spelling.
   - `tests/test_common.py`: replaced the out-of-folder symlink refusal test with `test_find_video_finds_a_video_symlinked_outside_its_folder` (`.mkv` and `.MKV`), added `test_find_video_finds_a_video_in_a_symlinked_season_folder`, kept `test_find_video_still_serves_a_symlinked_library`, renamed the traversal test to `test_find_video_refuses_a_dot_dot_escape`, and updated the `contain_under` test to assert lexical paths (including a symlink target outside the root).
   - `changelog.d/uppercase-ext.md`: describes lexical containment and symlinked videos/season folders.
   - Commits: `d16cc84` tests first; `06067d7` fix + changelog; branch not pushed.

2. **Evidence.**
   - Red phase before the fix: the 8 targeted tests -> `4 failed, 4 passed` (`contain_under` returned the realpath instead of the lexical link path; out-of-folder video symlinks for `.mkv`/`.MKV` and a symlinked season folder all returned `None`).
   - Targeted after fix: `pytest -o addopts="" -q --disable-warnings tests/test_common.py tests/test_mux.py tests/test_review_workspace_audio.py tests/test_export_subtitles.py tests/test_review_status.py tests/test_merge_pass.py tests/test_publish_gate.py tests/test_export_reviewed.py tests/test_reclaim_orphans.py` -> `446 passed in 26.00s`, exit 0; `ruff check` and `ruff format --check` clean on changed Python files.
   - Full suite: `pytest -o addopts="" -q --disable-warnings` -> `6972 passed, 1 skipped, 2 warnings in 348.84s`, exit 0.
   - Gate (`git diff --name-only origin/main | PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -`): exit 0, `19 clean, 0 unformatted, 0 unchecked, 0 out of scope, 287 hygiene finding(s) (0 blocking)`.
   - Reviewer probes: symlinked video `.mkv`/`.MKV` to another mount returns the in-folder link path; symlinked season folder returns the in-folder path; dot-dot escape returns `None`; symlinked library root remains covered.

3. **Escalations.**
   - `DubTitlerr-applyq/common.py` still has the realpath version of `contain_under` at this checkout; whichever branch merges second should take the lexical version and re-run `test_common`.

### Result (round 7)

Outcome: fixes `contain_under("/", path)` so the prefix is `abs_root` when the root already ends in `os.sep`. Videos directly in a top-level folder such as `/anime/ep.mkv` are found again, and the helper is byte-identical with the Apply branch.

1. **What changed.**
   - `common.py`: `contain_under` computes `prefix = abs_root if abs_root.endswith(os.sep) else abs_root + os.sep` and checks `abs_path.startswith(prefix)`; all other behavior (lexical abspath, no symlink resolution, dot-segment refusal) is unchanged.
   - `tests/test_common.py`: added `test_contain_under_root_slash_accepts_top_level_paths` (`contain_under("/", "/anime")` and `"/anime/episode.mkv"`) and `test_find_video_finds_a_video_directly_in_a_top_level_folder` (`.mkv` and `.MKV` real files in `/tmp`, directly under the filesystem root's top-level folder).
   - Commits: `17c83edf` tests first; `fe6cc257` fix; branch not pushed.

2. **Evidence.**
   - Red phase before the fix: `3 failed` — `contain_under("/", "/anime")` raised `refusing a local path outside the library root` (prefix `//`), and both top-level-folder `find_video` cases returned `None`.
   - Targeted after fix: `449 passed in 28.17s` across the nine affected suites; `ruff check` and `ruff format --check` clean on changed Python files.
   - Full suite: `pytest -o addopts="" -q --disable-warnings` -> `6975 passed, 1 skipped, 2 warnings in 350.41s`, exit 0.
   - Gate (`git diff --name-only origin/main | PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -`): exit 0, `19 clean, 0 unformatted, 0 unchecked, 0 out of scope, 289 hygiene finding(s) (0 blocking)`.
   - Helper parity: AST comparison of `contain_under` in `DubTitlerr-mkv/common.py` against `DubTitlerr-applyq/common.py` after the Apply branch's `95e30005` -> `identical: True`.

3. **Escalations.**
   - None.

## Review

c9694f6 critic @ critic: PASS, verdict file reviews/20261224-uppercase-extension/critic-c9694f6.json
criteria 2/2 met
prior findings: reviewer-0adc382/N1 fixed, reviewer-0adc382/N2 fixed, reviewer-0adc382/I1 confirmed, reviewer-1fd7d5f/N1 fixed, reviewer-1fd7d5f/N2 fixed, reviewer-1fd7d5f/I1 confirmed, reviewer-ebb2efc/I1 confirmed, critic-ebb2efc/N1 fixed, critic-ebb2efc/N2 fixed, critic-ebb2efc/I1 fixed, reviewer-ebfb435/N1 confirmed, reviewer-ebfb435/I1 fixed

1. [N1] `changelog.d/uppercase-ext.md:3` — nit: The changelog says mux cleanup logs a warning when the samefile comparison or the listing fails, but the FileNotFoundError branch (mux.py:1220) keeps orig with no log line: probe with a no-op finalize printed only 'muxed (.mp4->mkv); dropped 0 foreign track(s)' while ep.mp4 stayed and ep.mkv was absent. This is the same gap as reviewer-ebfb435/N1 seen from the changelog side; logging the warning in that branch makes both true. One video remains either way, so it is diagnostic only.
2. [I1] `.procoder/todo/20261224-uppercase-extension.md:119` — info: Checks: git-ro HEAD = c9694f63b0a1819ecd8dabd4ef37a9ec0bef0545 matches REVIEW_SHA; criteria hash f5fb568d... matches; git-ro status clean. Reviewer-ebfb435 reviewed ebfb435; the only change to head is the '## Review' heading added to the task file by c9694f63, which close-gate allows because the head may differ from review_sha only in the task file. That heading lets verdict-render append this block; the earlier reviewer blocks (reviewer-0adc382, reviewer-1fd7d5f, reviewer-ebb2efc, reviewer-ebfb435) were never rendered into the Review section. 428 tests passed on a git-archive copy of head; two mutants killed; probes run. Did not run the full suite, procoder check or ruff.

ebfb435 reviewer @ code-reviewer: PASS, verdict file reviews/20261224-uppercase-extension/reviewer-ebfb435.json
criteria 2/2 met

1. [N1] `mux.py:1220` — nit: The FileNotFoundError branch keeps orig silently. The OSError branch below logs a WARNING naming both files, but FileNotFoundError is caught first, so a vanished final leaves orig with no log line saying why the source stayed. There is only one video either way, so nothing is duplicated; the line just helps explain an odd state. Fix: log the same WARNING in this branch.
2. [I1] `.procoder/todo/20261224-uppercase-extension.md:1` — info: Checks: git-ro HEAD = ebfb4352f2feb97b9f10a1d1efa34d70748b7b19; criteria hash f5fb568d... matches. 9568e82 is tests only, bb4a947 is the fix, ebfb435 is the task file. The task file still has no '## Review' section, so verdict-render cannot append this verdict or the earlier reviewer verdicts (0adc382, 1fd7d5f, ebb2efc).

c9694f6 critic @ critic: PASS, verdict file reviews/20261224-uppercase-extension/critic-c9694f6.json
criteria 2/2 met
prior findings: reviewer-0adc382/N1 fixed, reviewer-0adc382/N2 fixed, reviewer-0adc382/I1 confirmed, reviewer-1fd7d5f/N1 fixed, reviewer-1fd7d5f/N2 fixed, reviewer-1fd7d5f/I1 confirmed, reviewer-ebb2efc/I1 confirmed, critic-ebb2efc/N1 fixed, critic-ebb2efc/N2 fixed, critic-ebb2efc/I1 fixed, reviewer-ebfb435/N1 confirmed, reviewer-ebfb435/I1 fixed

1. [N1] `changelog.d/uppercase-ext.md:3` — nit: The changelog says mux cleanup logs a warning when the samefile comparison or the listing fails, but the FileNotFoundError branch (mux.py:1220) keeps orig with no log line: probe with a no-op finalize printed only 'muxed (.mp4->mkv); dropped 0 foreign track(s)' while ep.mp4 stayed and ep.mkv was absent. This is the same gap as reviewer-ebfb435/N1 seen from the changelog side; logging the warning in that branch makes both true. One video remains either way, so it is diagnostic only.
2. [I1] `.procoder/todo/20261224-uppercase-extension.md:119` — info: Checks: git-ro HEAD = c9694f63b0a1819ecd8dabd4ef37a9ec0bef0545 matches REVIEW_SHA; criteria hash f5fb568d... matches; git-ro status clean. Reviewer-ebfb435 reviewed ebfb435; the only change to head is the '## Review' heading added to the task file by c9694f63, which close-gate allows because the head may differ from review_sha only in the task file. That heading lets verdict-render append this block; the earlier reviewer blocks (reviewer-0adc382, reviewer-1fd7d5f, reviewer-ebb2efc, reviewer-ebfb435) were never rendered into the Review section. 428 tests passed on a git-archive copy of head; two mutants killed; probes run. Did not run the full suite, procoder check or ruff.

0b996b2 reviewer @ code-reviewer: REJECT, verdict file reviews/20261224-uppercase-extension/reviewer-0b996b2.json
criteria 1/2 met; not met: 1 (A plain .MKV in a real folder is still found and delivered: test_common, test_mux, test_merge_pass, test_publish_gate, test_review_status and test_export_subtitles gave 407 passed on a git-archive copy at 0b996b2. But find_video now refuses a video whose realpath leaves its own folder (S1). Every episode whose video is a symlink to another mount, .MKV or .mkv, is no longer found. A delivered one reads as 'work' instead of 'delivered', so it is not handled 'like a .mkv one' was before this round.)

1. [S1] `common.py:1023` — should-fix: find_video contains every candidate with contain_under(search_root, candidate), and search_root defaults to the realpath of the episode's own folder. A video file that is a symlink to another mount resolves outside that folder and is skipped as if absent. That is a symlink-based library (debrid or rclone mounts, *arr symlink imports, cross-seed links), which the brief says must still be served. Probe on a git-archive copy, new versus c9694f6, find_video for: 'Show/Season 1/Linked - S01E02.mkv' -> /mnt/real.mkv: None (was the path); the same as .MKV: None (was the path); 'Season 2' folder symlinked to another disk: None (was the path). A plain file, a flat file in a symlinked root and a relative bare stem are unchanged. Downstream, for a delivered episode (stamp written for the symlinked video, sidecar older than the stamp), common.delivery_state returns 'work' (was 'delivered'), because find_video returns None at common.py:944. The other 14 callers (publish_gate, repair, dub_signs_merge, export_subtitles, review_server, review_status, glossary_acquire) also lose the video, and tools/reclaim_orphans.py:194 reports such stamps as orphans. tests/test_common.py:95 asserts the refusal, so this is deliberate, but find_video has no trust boundary to defend: the stem comes from the library walk, and the old code only called os.path.exists. Fix: contain the stem and scan directory if CodeQL needs it, but do not require the resolved video target to stay inside the folder (check presence on the in-folder spelling, as before). Keep test 105 and replace test 95 with one asserting that an out-of-folder video symlink IS found. If the user wants escaping symlinks refused, that is their decision and needs a visible log, not a silent None.
2. [I1] `common.py:962` — info: common.contain_under is added byte-identically on the applyq branch (f65b8d4), so the merge should be clean, but whichever merges second should re-run test_common. Checks: git-ro HEAD = 0b996b27d43656cec6d2961481393c5316322f83; criteria hash f5fb568d... matches; abda4bc6 is tests first, 5750c3f0 is the fix, 0b996b27 is the task file. Gate on the 6 changed files: 0 blocking.

23864a1 reviewer @ code-reviewer: PASS, verdict file reviews/20261224-uppercase-extension/reviewer-23864a1.json
criteria 2/2 met

1. [N1] `common.py:979` — nit: The one behaviour difference from c9694f6: a stem with a '..' segment now gets None from find_video, because contain_under refuses dot segments before normalizing. Probe: from inside a season folder, find_video('../Season 1/Plain - S01E01') returns the .mkv at c9694f6 and None now, and the same holds for an absolute stem with '/../' in it. The pipeline's own stems never contain '..' (merge_pass walks './...', the server and Docker use absolute roots). But a hand-run 'generate.py ../anime' (os.walk(args[1]) at generate.py:2399) or a relative MERGE_ROOTS such as '../media' would make every episode read as having no video, with nothing saying why. Fix: normalize the stem (abspath) before the dot-segment check, or log the refusal.
2. [I1] `common.py:1009` — info: find_video still returns None for a video directly in '/' (scan_parent == abs_scan_dir). I could not create a file in '/' to probe; I read this from the code. Not a realistic library layout. Checks: git-ro HEAD = 23864a1c6939ff60c89646202c4b2bbdf0d670f9; criteria hash f5fb568d... matches; tests first (d16cc842, 17c83edf), then fixes (06067d7d, fe6cc257).

8e6d0a6 critic @ critic: PASS, verdict file reviews/20261224-uppercase-extension/critic-8e6d0a6.json
criteria 2/2 met
prior findings: reviewer-0adc382/N1 fixed, reviewer-0adc382/N2 fixed, reviewer-0adc382/I1 confirmed, reviewer-1fd7d5f/N1 fixed, reviewer-1fd7d5f/N2 fixed, reviewer-1fd7d5f/I1 confirmed, reviewer-ebb2efc/I1 confirmed, critic-ebb2efc/N1 fixed, critic-ebb2efc/N2 fixed, critic-ebb2efc/I1 fixed, reviewer-ebfb435/N1 fixed, reviewer-ebfb435/I1 fixed, critic-c9694f6/N1 fixed, critic-c9694f6/I1 confirmed, reviewer-0b996b2/S1 fixed, reviewer-0b996b2/I1 confirmed, reviewer-23864a1/N1 confirmed, reviewer-23864a1/I1 confirmed

1. [N1] `tests/test_common.py:92` — nit: contain_under's sibling-prefix boundary has no test. Mutant: replacing common.py:985 with 'prefix = abs_root' (dropping the os.sep) still passes all 96 tests in test_common.py, because the refusal test uses tmp_path/'library' and tmp_path/'outside.mkv', which share no prefix. The shipped code refuses contain_under('/tmp/x/lib', '/tmp/x/lib2/ep') in a probe, and find_video's default search root is the scan directory itself, so the boundary is only reachable through the new root= argument (no production caller today). Add one sibling-prefix case to test_contain_under_refuses_paths_outside_the_root_and_dot_segments.
2. [N2] `common.py:1016` — nit: find_video(stem, root=...) returns None for a relative stem under the given root. Probe on the copy from outside the library: find_video('Show/Season 1/ep', root='<tmp>/anime') -> None, while the same stem with root omitted finds its video, because contain_under resolves the stem against cwd and not against root (common.py:982), and line 1018 then refuses it. The docstring (common.py:1001) does not say the stem must be absolute. No production caller passes root (only tests/test_common.py:150 does, with absolute stems), so this is a latent API footgun; either join relative stems under root or require an absolute stem and say so.
3. [I1] `.procoder/todo/20261224-uppercase-extension.md:1` — info: Judgment of reviewer-23864a1/N1: the behaviour is real (a stem with a '..' segment returns None; find_video('../Season 1/ep') and an absolute '/../' stem both None, where c9694f6 returned the path), but its impact is smaller than the reviewer wrote. generate.py never calls find_video (no reference in the file), and merge_pass.sh cd's into MERGE_ROOTS (merge_pass.sh:118) so a relative MERGE_ROOTS such as '../media' produces './Show/ep' stems that work (probe: './ep' -> './ep.mkv'). The reachable effect is on hand-run tools with a '..' path: reclaim_orphans.find_matches('../lib') reported a stamped .MKV episode with its video present as 'reclaimable' orphan where the absolute root reported none, and --apply renamed nothing (files unchanged); completed_episodes(show, '../lib') would skip every stem. Acceptable as a nit; normalize the stem or log the refusal if wanted. Checks: git-ro HEAD = 8e6d0a60ac7016d8b50d90d66ae2bf91d4e7d16b matches REVIEW_SHA; criteria hash f5fb568d... matches; git-ro status clean; reviewer-23864a1 reviewed 23864a1c6939ff60c89646202c4b2bbdf0d670f9 and head differs only in the task file's rendered reviewer block. 449 tests passed on a git-archive copy of head; three mutants run (one survivor = N1); probes run. Did not run the full suite, procoder check, ruff or CodeQL.

23864a1 reviewer @ code-reviewer: PASS, verdict file reviews/20261224-uppercase-extension/reviewer-23864a1.json
criteria 2/2 met

1. [N1] `common.py:978` — nit: The one behaviour difference from c9694f6: a stem with a '..' segment now gets None from find_video, because contain_under refuses dot segments before normalizing. Probe: from inside a season folder, find_video('../Season 1/Plain - S01E01') returns the .mkv at c9694f6 and None now, and the same holds for an absolute stem with '/../' in it. The pipeline's own stems never contain '..' (merge_pass walks './...', the server and Docker use absolute roots). But a hand-run 'generate.py ../anime' (os.walk(args[1]) at generate.py:2399) or a relative MERGE_ROOTS such as '../media' would make every episode read as having no video, with nothing saying why. Fix: normalize the stem (abspath) before the dot-segment check, or log the refusal.
2. [I1] `common.py:1010` — info: find_video still returns None for a video directly in '/' (scan_parent == abs_scan_dir). I could not create a file in '/' to probe; I read this from the code. Not a realistic library layout. Checks: git-ro HEAD = 23864a1c6939ff60c89646202c4b2bbdf0d670f9; criteria hash f5fb568d... matches; tests first (d16cc842, 17c83edf), then fixes (06067d7d, fe6cc257).

8e6d0a6 critic @ critic: PASS, verdict file reviews/20261224-uppercase-extension/critic-8e6d0a6.json
criteria 2/2 met
prior findings: reviewer-0adc382/N1 fixed, reviewer-0adc382/N2 fixed, reviewer-0adc382/I1 confirmed, reviewer-1fd7d5f/N1 fixed, reviewer-1fd7d5f/N2 fixed, reviewer-1fd7d5f/I1 confirmed, reviewer-ebb2efc/I1 confirmed, critic-ebb2efc/N1 fixed, critic-ebb2efc/N2 fixed, critic-ebb2efc/I1 fixed, reviewer-ebfb435/N1 fixed, reviewer-ebfb435/I1 fixed, critic-c9694f6/N1 fixed, critic-c9694f6/I1 confirmed, reviewer-0b996b2/S1 fixed, reviewer-0b996b2/I1 confirmed, reviewer-23864a1/N1 confirmed, reviewer-23864a1/I1 confirmed

1. [N1] `tests/test_common.py:92` — nit: contain_under's sibling-prefix boundary has no test. Mutant: replacing common.py:985 with 'prefix = abs_root' (dropping the os.sep) still passes all 96 tests in test_common.py, because the refusal test uses tmp_path/'library' and tmp_path/'outside.mkv', which share no prefix. The shipped code refuses contain_under('/tmp/x/lib', '/tmp/x/lib2/ep') in a probe, and find_video's default search root is the scan directory itself, so the boundary is only reachable through the new root= argument (no production caller today). Add one sibling-prefix case to test_contain_under_refuses_paths_outside_the_root_and_dot_segments.
2. [N2] `common.py:1016` — nit: find_video(stem, root=...) returns None for a relative stem under the given root. Probe on the copy from outside the library: find_video('Show/Season 1/ep', root='<tmp>/anime') -> None, while the same stem with root omitted finds its video, because contain_under resolves the stem against cwd and not against root (common.py:982), and line 1018 then refuses it. The docstring (common.py:1001) does not say the stem must be absolute. No production caller passes root (only tests/test_common.py:150 does, with absolute stems), so this is a latent API footgun; either join relative stems under root or require an absolute stem and say so.
3. [I1] `.procoder/todo/20261224-uppercase-extension.md:1` — info: Judgment of reviewer-23864a1/N1: the behaviour is real (a stem with a '..' segment returns None; find_video('../Season 1/ep') and an absolute '/../' stem both None, where c9694f6 returned the path), but its impact is smaller than the reviewer wrote. generate.py never calls find_video (no reference in the file), and merge_pass.sh cd's into MERGE_ROOTS (merge_pass.sh:118) so a relative MERGE_ROOTS such as '../media' produces './Show/ep' stems that work (probe: './ep' -> './ep.mkv'). The reachable effect is on hand-run tools with a '..' path: reclaim_orphans.find_matches('../lib') reported a stamped .MKV episode with its video present as 'reclaimable' orphan where the absolute root reported none, and --apply renamed nothing (files unchanged); completed_episodes(show, '../lib') would skip every stem. Acceptable as a nit; normalize the stem or log the refusal if wanted. Checks: git-ro HEAD = 8e6d0a60ac7016d8b50d90d66ae2bf91d4e7d16b matches REVIEW_SHA; criteria hash f5fb568d... matches; git-ro status clean; reviewer-23864a1 reviewed 23864a1c6939ff60c89646202c4b2bbdf0d670f9 and head differs only in the task file's rendered reviewer block. 449 tests passed on a git-archive copy of head; three mutants run (one survivor = N1); probes run. Did not run the full suite, procoder check, ruff or CodeQL.

23864a1 reviewer @ code-reviewer: PASS, verdict file reviews/20261224-uppercase-extension/reviewer-23864a1.json
criteria 2/2 met

1. [N1] `common.py:978` — nit: The one behaviour difference from c9694f6: a stem with a '..' segment now gets None from find_video, because contain_under refuses dot segments before normalizing. Probe: from inside a season folder, find_video('../Season 1/Plain - S01E01') returns the .mkv at c9694f6 and None now, and the same holds for an absolute stem with '/../' in it. The pipeline's own stems never contain '..' (merge_pass walks './...', the server and Docker use absolute roots). But a hand-run 'generate.py ../anime' (os.walk(args[1]) at generate.py:2399) or a relative MERGE_ROOTS such as '../media' would make every episode read as having no video, with nothing saying why. Fix: normalize the stem (abspath) before the dot-segment check, or log the refusal.
2. [I1] `common.py:1010` — info: find_video still returns None for a video directly in '/' (scan_parent == abs_scan_dir). I could not create a file in '/' to probe; I read this from the code. Not a realistic library layout. Checks: git-ro HEAD = 23864a1c6939ff60c89646202c4b2bbdf0d670f9; criteria hash f5fb568d... matches; tests first (d16cc842, 17c83edf), then fixes (06067d7d, fe6cc257).

8e6d0a6 critic @ critic: PASS, verdict file reviews/20261224-uppercase-extension/critic-8e6d0a6.json
criteria 2/2 met
prior findings: reviewer-0adc382/N1 fixed, reviewer-0adc382/N2 fixed, reviewer-0adc382/I1 confirmed, reviewer-1fd7d5f/N1 fixed, reviewer-1fd7d5f/N2 fixed, reviewer-1fd7d5f/I1 confirmed, reviewer-ebb2efc/I1 confirmed, critic-ebb2efc/N1 fixed, critic-ebb2efc/N2 fixed, critic-ebb2efc/I1 fixed, reviewer-ebfb435/N1 fixed, reviewer-ebfb435/I1 fixed, critic-c9694f6/N1 fixed, critic-c9694f6/I1 confirmed, reviewer-0b996b2/S1 fixed, reviewer-0b996b2/I1 confirmed, reviewer-23864a1/N1 confirmed, reviewer-23864a1/I1 confirmed

1. [N1] `tests/test_common.py:92` — nit: contain_under's sibling-prefix boundary has no test. Mutant: replacing common.py:985 with 'prefix = abs_root' (dropping the os.sep) still passes all 96 tests in test_common.py, because the refusal test uses tmp_path/'library' and tmp_path/'outside.mkv', which share no prefix. The shipped code refuses contain_under('/tmp/x/lib', '/tmp/x/lib2/ep') in a probe, and find_video's default search root is the scan directory itself, so the boundary is only reachable through the new root= argument (no production caller today). Add one sibling-prefix case to test_contain_under_refuses_paths_outside_the_root_and_dot_segments.
2. [N2] `common.py:1016` — nit: find_video(stem, root=...) returns None for a relative stem under the given root. Probe on the copy from outside the library: find_video('Show/Season 1/ep', root='<tmp>/anime') -> None, while the same stem with root omitted finds its video, because contain_under resolves the stem against cwd and not against root (common.py:982), and line 1018 then refuses it. The docstring (common.py:1001) does not say the stem must be absolute. No production caller passes root (only tests/test_common.py:150 does, with absolute stems), so this is a latent API footgun; either join relative stems under root or require an absolute stem and say so.
3. [I1] `.procoder/todo/20261224-uppercase-extension.md:1` — info: Judgment of reviewer-23864a1/N1: the behaviour is real (a stem with a '..' segment returns None; find_video('../Season 1/ep') and an absolute '/../' stem both None, where c9694f6 returned the path), but its impact is smaller than the reviewer wrote. generate.py never calls find_video (no reference in the file), and merge_pass.sh cd's into MERGE_ROOTS (merge_pass.sh:118) so a relative MERGE_ROOTS such as '../media' produces './Show/ep' stems that work (probe: './ep' -> './ep.mkv'). The reachable effect is on hand-run tools with a '..' path: reclaim_orphans.find_matches('../lib') reported a stamped .MKV episode with its video present as 'reclaimable' orphan where the absolute root reported none, and --apply renamed nothing (files unchanged); completed_episodes(show, '../lib') would skip every stem. Acceptable as a nit; normalize the stem or log the refusal if wanted. Checks: git-ro HEAD = 8e6d0a60ac7016d8b50d90d66ae2bf91d4e7d16b matches REVIEW_SHA; criteria hash f5fb568d... matches; git-ro status clean; reviewer-23864a1 reviewed 23864a1c6939ff60c89646202c4b2bbdf0d670f9 and head differs only in the task file's rendered reviewer block. 449 tests passed on a git-archive copy of head; three mutants run (one survivor = N1); probes run. Did not run the full suite, procoder check, ruff or CodeQL.
