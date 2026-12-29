# fix: a separate OUTPUT_ROOT is read and written at the right paths (#107)

Status: closed 2026-12-27
Created: 2026-12-27
Type: code
Review: full
Route: liaison
Assigned: coder (dubtitlerr-coder2), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Reason: user approved the 0.5.x backlog batch (2026-12-27); full review because a wrong path can re-deliver an old subtitle and the scripts run unattended.
Owns: common.py, repair.py, dub_signs_merge.py, generate.py, mux.py, merge_pass.sh, gen_loop.sh, mine_glossary.py, glossary_acquire.py, recreate_srt.py, review_apply.py, review_status.py, tools/reapply_glossary.py, tools/reopen_for_signs.py, tools/recover_dub_srt.py, tools/timing_compare.py, their tests, docs/AGENT-GUIDE.md, docs/wiki/Reference.md, changelog.d/, this file (Result only)
Checkout: /home/xena/work/dubtitlerr/DubTitlerr-outroot (worktree, branch `fix/output-root-paths`, from origin/main 2938738d)

## Description

User decision (2026-12-27, recorded on issue #107): a separate `OUTPUT_ROOT` tree, outside a pooled filesystem, is supported. docs/wiki/Reference.md "Output root" still describes a pooled filesystem only; rewrite it to match.

Read the repo AGENTS.md first, then issue #107 and its comment. Several places still read or write `stem + suffix` beside the video while the writers use `common.out_for`.

Start by listing every such place on the current branch. The issue's list is from 2026-12-14: some may be fixed since, and newer code (the pending-delivery marker from #279, the deleted-sidecar handling from #280, the stage switches from #318) may have added more. For each, show whether it is wrong under a separate `OUTPUT_ROOT`; change only the wrong ones, through shared helpers. The `awaiting-regeneration` hold in `common.delivery_state` comes first. Also the comment's nit: the cross-filesystem copy in `mux.deliver_sidecar` keeps owner and mode.

Do not swap every raw path for `common.out_path`. Two different questions look alike: "is there a build?" (the output tree) and "has this episode already been subtitled?" (the delivered subtitle, which `mux.sidecar_target` puts beside the video). Getting the second wrong re-mines or re-transcribes a whole delivered library (`mine_glossary.py`, `generate._has_sidecar` and the skip checks). A path found under `OUTPUT_ROOT` must map back to the media path before the video and stamp are looked up (`merge_pass.sh` derives the stem from it). `review_apply.py` reads `conf.json` and writes `.srt`/`.ass` at raw paths; its `waiting_state` is the age guard `merge_pass.sh` relies on, so both must agree. Apply drops the stamp, and the stamp is how mux recognises its own earlier delivery: without care our own subtitle is renamed to `.bak` or left beside a second one.

With `OUTPUT_ROOT` empty (the default) behaviour stays exactly as it is. An install that already has files left beside the video from the old behaviour must still be handled safely: show what happens to them.

Gate before Result: `procoder check` 0 BLOCKING and `python -m pytest -q` with `.venv/bin` first on PATH. The commit hook can take over 2 minutes: give `git commit` a long timeout. Commit on the branch, no AI trailers; the lead pushes.

## Acceptance criteria

- [x] Each reader or writer found is listed with its verdict; every wrong one is fixed with a test that fails on 2938738d.
- [x] Under a separate `OUTPUT_ROOT`, a leftover built subtitle is held as awaiting regeneration and is not delivered after a version bump.
- [x] With separate trees, a second sweep over a delivered library does no mining, transcription or repair.
- [x] With separate trees, Apply on a delivered episode leaves exactly one current DubTitlerr subtitle and no `.bak` of our own file; a Bazarr or hand-made subtitle beside the video stays byte-identical or is kept as `.bak`.
- [x] A leftover build is never delivered or silently deleted; `.ass` and `.srt`, and a custom `OUTPUT_SUFFIX`, are covered.
- [x] An end-to-end test with `OUTPUT_ROOT` in a separate tree passes, and the existing tests pass with `OUTPUT_ROOT` empty.
- [x] The docs describe a separate `OUTPUT_ROOT` tree as supported and no longer call #107 an open gap, a `changelog.d/` fragment is added, and `procoder check` and the full test suite pass.

## Evidence

<!-- close-gate:begin sha256=d818de4a3696ce105ab3cbb518b8b74cc8a5c0cea5779776eaf1aa7cf69a49b7 -->

Head: e2dd4a77020ad5e2cd448f6d144a973f85ec1641
Criteria sha256: d099ff66096599d3a83a2be590b35666895940aa9599f6baa24187b6382f8f86

- reviewer: dubtitlerr-reviewer; review_sha 87472d3efa85ceb6102582244703cfab52676dc7; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261227-output-root-paths/reviewer-87472d3.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info
- critic: dubtitlerr-critic; review_sha 87472d3efa85ceb6102582244703cfab52676dc7; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261227-output-root-paths/critic-87472d3.json; findings: 0 blocker, 0 should-fix, 0 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52187248810/job/161378414024 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52187248810/job/161378413718 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52187248810/job/161378414073 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/161378628734                         |
| docs-drift                      | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52187251695/job/161378418005 |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52187251643/job/161378417635 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52187251643/job/161378418002 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52187251643/job/161378418057 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52187251643/job/161378418019 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52187251643/job/161378418127 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52187251643/job/161378418282 |

<!-- close-gate:end -->

## Result

### Outcome

A separate `OUTPUT_ROOT` tree is supported end to end. Commits `b3741a74` (initial) and `87472d3e` (`20261227-output-root-paths: address review findings`) on branch `fix/output-root-paths`. `procoder check` is clean (0 blocking) and the full suite passes with `.venv/bin` first on `PATH`.

### Verdict list (every reader/writer found)

Fixed (wrong under a separate `OUTPUT_ROOT`; each has a test in `tests/test_output_root_paths.py` that exercises the separated tree):

- `common.delivery_state` / `common.delivery_hold_reason`: checked only the raw `.eng.dubtitles.ass`/`.srt` beside the video, so a leftover build under `OUTPUT_ROOT` read as `work` and could be delivered after a version bump. Now uses `common.existing_subtitle_sidecar`, covering the built writer path, raw legacy path, and the delivered sidecar beside the video (current `OUTPUT_SUFFIX` and the stamp's recorded name).
- `common.out_path` prefix match: `p.startswith(MEDIA_ROOT)` also redirected `/media2` for `/media`. Replaced with `_swap_root` (root-boundary match, trailing-slash safe) and added the inverse `common.media_path`.
- `common.read_text_build_version`: read only the `OUTPUT_ROOT` marker. Now falls back to a pre-`OUTPUT_ROOT` raw marker beside the video.
- `repair._process_episode` / `repair.main`: read `conf.json`/`.srt` raw and skipped every episode; main walked only `ROOTS`. Now resolves the writer paths through `out_path`, falls back to legacy raw conf/srt, and walks both trees mapping found stems back to the media path (deduped).
- `dub_signs_merge.process_one` / `main`: looked for the redundant `.srt` raw and walked only `ROOTS`. Now prefers the `OUTPUT_ROOT` copy, falls back to a raw legacy copy, and walks both trees mapping stems to media (deduped so a legacy + mirrored copy is one episode).
- `generate._has_sidecar` / `_tier_for_file` / `_held_unverified_reason` / `_preflight_video` skip checks (`already-ass`, `already-srt`, `needs_work`): raw built-name checks missed delivered sidecars at a custom `OUTPUT_SUFFIX` and output-root builds. Now uses shared `common.subtitle_sidecar_paths` / `has_subtitle_sidecar` (built writer path, raw legacy, delivered current/recorded suffix).
- `merge_pass.sh`: `find`/tests used raw names; the output tree was invisible and output paths were never mapped to media stems. Now scans media + `OUTPUT_ROOT`, maps found paths to media stems (`media_rel_of`), uses `out_path_for` for built `.ass`/`.srt` checks, converts to absolute media paths for Python readers only when `OUTPUT_ROOT` differs (empty `OUTPUT_ROOT` behavior unchanged), dedupes stage scans, and passes the media root to `waiting_state`.
- `gen_loop.sh`: crash-resume progress count walked `$ANIME` only, so a crash after writing a built `.srt` under `OUTPUT_ROOT` looked stalled. `progress_count` now counts built `.srt` files under both media and `OUTPUT_ROOT` (plus `.dubtitles.fail` beside media).
- `mine_glossary._mine`: raw `.eng.dubtitles.srt` existence check re-mined a delivered library. Now uses `has_subtitle_sidecar(stem, read_stamp(...))`, covering custom/recorded delivered names.
- `glossary_acquire._iter_episode_texts`: walked only the media show dir. Now walks both trees, maps stems to media, keeps one source per stem with conf preferred over srt.
- `recreate_srt.recreate`: raw conf/srt paths. Now reads `OUTPUT_ROOT` conf first, falls back to legacy raw conf, and writes the srt through `out_for`.
- `review_apply.waiting_state` / `queue_waiting` / `apply_episode` / `_walk` / CLI target: raw conf/srt/ass paths and media-only walks. Now maps stems via `media_path`, reads conf from output or raw fallback, writes `.srt` through `out_for`, removes `.ass` via `out_path`, removes our own stamp-vouched delivered sidecar before dropping the stamp, and walks both trees.
- `review_status._inspect_episode`: raw artifact probe missed output-root leftovers. Now uses `existing_subtitle_sidecar`, so the status page reports the awaiting-regeneration hold.
- `tools/reapply_glossary.py`: `find_confs`/`process` used raw paths. Now walks both trees, maps stems to media, reads output conf (raw fallback), writes output conf/srt, removes output `.ass`, writes pending, removes own delivered sidecar, drops the raw stamp last.
- `tools/reopen_for_signs.py`: same raw walk/conf/ass issues. Now walks both trees, resolves conf/srt/ass through `out_path` (legacy fallback), removes the output stale `.ass`, writes pending, removes own delivered sidecar, drops the stamp.
- `tools/recover_dub_srt.py`: wrote the recovered `.srt` raw. Now writes through `out_for`.
- `tools/timing_compare.py`: read raw conf. Now reads `out_path` conf with raw legacy fallback.
- `mux.sub_source`: checked only `out_path` built names, missing a delivered sidecar beside the video at a custom/recorded suffix after a version bump (reported `no-sub` instead of `awaiting-regeneration`). Now checks built writer paths first, then delivered current/recorded paths, then raw legacy.
- `mux._move_into_place` cross-device copy: `shutil.copyfile` dropped mode and the preceding chown. Now `shutil.copy2` plus `os.chown` of the temp file to the source owner/mode before atomic replace.
- `mux._keep_foreign_subtitle`: now also recognises a file matching the stored `.dubtitles.delivered` bytes as our own earlier delivery when a tool dropped the stamp, preventing a self `.bak`; Bazarr/hand-made files with different bytes are still kept as `.bak`.
- `tests/test_mux_sub_source.py`: updated three legacy tests that expected delivery of an unstamped built sidecar to write the pending marker (required by the existing #279 contract once `delivery_state` sees the output tree correctly).

Already correct / intentionally raw (no change needed):

- `generate.SIDECAR_SUFFIXES` parking (`generate._sidecar_paths`) already mapped `out_path` + raw legacy before this branch.
- `mux.held_for_review` conf existence already checked `out_path(conf)` or raw.
- `mux` raw-by-design files: `.dubtitles.done`, `.dubtitles.fail`, `.dubtitles.mux.log`, `.dubtitles.mux-recovery`, mux backups, and the delivered sidecar in sidecar mode stay beside the video per the existing contract and docs.
- `common` pending/text-build/stage/repair-summary/delivered-copy helpers, `mux.drop_built_subtitles`, `review_server` stem cache/conf lookup, and `publish_gate.py` already used `out_path`/`out_for` (outside this task's `Owns`, left untouched).

Old files left beside the video from the old single-tree behavior:

- Readers prefer the `OUTPUT_ROOT` mirror and fall back to a legacy raw file when the mirror is absent (`repair`, `dub_signs_merge`, `recreate_srt`, `reapply_glossary`, `reopen_for_signs`, `review_apply`, `timing_compare`, `mux.sub_source`).
- Writes always go to the mirror under `OUTPUT_ROOT`; the old raw file is left in place (never silently deleted). Generate parks stale/replaced sidecars as `.stale`; merge_pass holds a leftover raw build as `awaiting-regeneration` unless a pending marker or valid stamp proves it is fresh. A pre-`OUTPUT_ROOT` raw build with a fresh pending marker remains deliverable; an old raw `.ass` beside a new output `.srt` is not preferred over the output build and is not deleted.

### Review findings addressed (commit 87472d3e)

- [C1] `review_apply.py`, `tools/reapply_glossary.py`, `tools/reopen_for_signs.py`: drop the stamp BEFORE `remove_own_delivered_sidecar` (old stamp already held in a local). A failed `os.remove(stamp)` now leaves the valid stamp and the delivered sidecar intact instead of deleting the subtitle and later reporting delivered. Tests: `test_apply_stamp_removal_failure_keeps_the_delivered_sidecar`, `test_reapply_glossary_stamp_removal_failure_keeps_the_delivered_sidecar`, `test_reopen_for_signs_stamp_removal_failure_keeps_the_delivered_sidecar`.
- [C2] `recreate_srt.py`: `recreate()` now checks `common.out_path(stem + CONF_SUFFIX)` first, then the passed conf, then the raw legacy conf. A stale legacy `conf.json` beside the video can no longer overwrite a newer `OUTPUT_ROOT` `.srt`. Test: `test_recreate_srt_prefers_the_output_root_conf_over_a_stale_legacy_raw_one`.
- [C3] `merge_pass.sh`: assembly now runs when either the writer-path `.srt` OR a legacy raw `.srt` exists (with no writer-path `.ass`). A pre-`OUTPUT_ROOT` raw `.srt` with a fresh pending marker goes through repair and signs before mux delivers it. Test: `test_merge_pass_assembles_a_legacy_raw_srt_with_a_fresh_pending_marker`.
- [C4] `generate._preflight_video`: skip checks now use `built_subtitle_paths` plus ownership-vouched `delivered_sidecar_paths`, never unvouched current-suffix candidates. Pre-#280 custom-suffix sidecar stamps no longer deadlock after a version bump, and Bazarr/hand-made files at `OUTPUT_SUFFIX=""` or player suffixes (`.en`) no longer return `already-ass`/`already-srt`. `common.subtitle_sidecar_paths` / `has_subtitle_sidecar` also drop unvouched current-suffix candidates, so `delivery_state` and `mine_glossary` do not treat Bazarr files as ours. Tests: `test_generate_does_not_deadlock_on_a_pre_280_custom_suffix_sidecar_stamp`, `test_generate_does_not_skip_a_bazarr_subtitle_at_a_player_suffix`, `test_mine_glossary_does_not_skip_a_bazarr_subtitle_at_a_player_suffix`, `test_mine_glossary_skips_our_delivered_custom_suffix_sidecar_recorded_in_the_stamp`.
- [C5] `review_apply.waiting_state`: checks only the writer-path `.ass` (`common.out_path(stem + ASS_SUFFIX)`), matching `merge_pass.sh`. A leftover legacy raw `.ass` no longer hides a newer video behind `has-ass`; the age guard still refuses `video-newer`. Test: `test_waiting_state_ignores_a_legacy_raw_ass_when_the_output_srt_is_older_than_the_video`.
- [C6] Removed the ambiguously named `delivered_subtitle_paths` candidate helper. `subtitle_sidecar_paths` is now explicitly built paths plus the stamp-claimed recorded delivery; `delivered_sidecar_paths` remains the size+mtime ownership check. `mux.sub_source` uses built paths, the stamp-recorded path, then raw legacy, not current-suffix candidates.
- [C7] `publish_gate.py:192` is outside this task's `Owns` and was not changed; see Escalations.

### Evidence

- `PATH="$PWD/.venv/bin:$PATH" procoder check` → rc 0, `procoder gate: 1 clean, 0 unformatted, 0 unchecked, 0 out of scope, 2 hygiene finding(s) (0 blocking)`.
- `PATH="$PWD/.venv/bin:$PATH" python -m pytest -q -o addopts=""` → `7377 passed, 1 skipped, 3 warnings in 411.48s` (run after review fixes, before the Result text edit).
- `PATH="$PWD/.venv/bin:$PATH" python -m pytest -q tests/test_output_root_paths.py` → `40 passed` (covers all prior cases plus C1–C5 regression tests).
- Commits: `b3741a74` initial implementation (21 files); `87472d3e` review fixes (9 files).

### Escalations

- [C7] `publish_gate.py:192` (`artifact_names`, called by `load_cues` at line 257) still checks raw `stem + ".eng.dubtitles.{srt,ass}"` and raw `stem + suffix + ext` without `common.out_path`. It is outside this task's `Owns`, so it was left unchanged; the lead/user should open or route a follow-up.

## Review

582d82f reviewer @ dubtitlerr-reviewer: PASS, verdict file reviews/20261227-output-root-paths/reviewer-582d82f.json
criteria 7/7 met

582d82f critic @ dubtitlerr-critic: REJECT, verdict file reviews/20261227-output-root-paths/critic-582d82f.json
criteria 4/7 met; not met: 1 (Re-ran tests/test_output_root_paths.py and tests/test_mux_sub_source.py (51 passed) and inspected all changed files. Three owned-file path bugs remain: recreate_srt.py:25 prefers legacy raw conf.json over OUTPUT_ROOT, merge_pass.sh:496-498 skips repair/signs for a legacy raw .srt with a fresh pending marker, and review_apply.py:172 disagrees with merge_pass.sh on a legacy raw .ass.), 4 (Happy path passes, but review_apply.py:365, tools/reapply_glossary.py:197, and tools/reopen_for_signs.py:117 call remove_own_delivered_sidecar BEFORE os.remove(stamp). Verified with live repros: when os.remove(stamp) fails with OSError, the delivered sidecar is deleted while the valid stamp remains and the next common.delivery_state call clears pending and reports delivered.), 5 (Leftover builds are held without delivery/deletion for .ass, .srt, and custom OUTPUT_SUFFIX. However, generate._preflight_video (generate.py:1638-1641) treats unvouched delivered_subtitle_paths as already-ass/already-srt: verified live repros show a pre-#280 custom-suffix stamp deadlocks permanently after a version bump, and OUTPUT_SUFFIX="" with a Bazarr ep02.srt returns already-srt.)

1. [C1] `review_apply.py:365` — should-fix: remove_own_delivered_sidecar(stem, old_stamp) runs BEFORE os.remove(stamp) in review_apply.py:365, tools/reapply_glossary.py:197, and tools/reopen_for_signs.py:117. If os.remove(stamp) fails (or the process dies between the two calls), the delivered sidecar beside the video is deleted while the valid stamp stays on disk; on the next sweep common.delivery_state sees the valid stamp, clears the pending marker, and returns 'delivered' with no subtitle beside the video and the rebuilt .srt orphaned under OUTPUT_ROOT. old_stamp is already in a local variable, so drop the stamp before calling remove_own_delivered_sidecar (if a crash happens between those two, mux._keep_foreign_subtitle still matches delivered_copy_path bytes and avoids a .bak).
2. [C2] `recreate_srt.py:25` — should-fix: conf_path prefers the passed conf path over common.out_path(stem + CONF_SUFFIX). Because tools/reopen_for_signs.py:71 find_confs maps every found conf to media_path(...), when both a legacy pre-OUTPUT_ROOT conf.json beside the video and a newer OUTPUT_ROOT conf.json exist (kept per the never-silently-delete policy), recreate_srt silently resurrects the stale legacy conf.json and overwrites OUTPUT_ROOT .srt with pre-migration text. Verified with a live repro ('STALE LEGACY' won over 'FRESH OUTPUT'). Match repair.py/review_apply.py/reapply_glossary.py/timing_compare.py by checking out_path first and falling back to the raw path.
3. [C3] `merge_pass.sh:496` — should-fix: Assembly checks only _built_ass/_built_srt under out_path_for(). When a pre-OUTPUT_ROOT legacy raw .srt with a fresh pending marker sits beside the video and OUTPUT_ROOT is now set, list_sidecars finds it and delivery_state returns 'work', but _built_srt does not exist yet so merge_pass.sh skips repair.py and dub_signs_merge.py completely and mux.py delivers and stamps the unrepaired, signs-less raw .srt via sub_source's legacy fallback. Verified with a live subprocess repro (stages called: [], stamp written, SUMMARY {'sidecar': 1}).
4. [C4] `generate.py:1638` — should-fix: _preflight_video checks common.subtitle_sidecar_paths(stem, stamp), which includes unvouched delivered_subtitle_paths (any file matching current OUTPUT_SUFFIX with .ass/.srt, no ownership check). Two concrete failures verified with live repros: (a) on a version bump with a pre-#280 sidecar stamp (no sidecar_size/sidecar_mtime) and custom OUTPUT_SUFFIX='.dub.en', superseded_stamp is True, park_stale_sidecars refuses to park the unvouched file, and _preflight_video returns 'already-ass' permanently (deadlock); (b) with OUTPUT_SUFFIX='' (allowed by OUTPUT_SUFFIX_RE) or a player suffix like '.en', a pre-existing Bazarr/hand-made subtitle on an untouched episode returns 'already-srt' (and mine_glossary skips it, delivery_state holds it).
5. [C5] `review_apply.py:172` — should-fix: waiting_state checks common.built_subtitle_exists(safe_stem, ASS_SUFFIX) (both OUTPUT_ROOT and raw legacy .ass), disagreeing with merge_pass.sh:496 which checks only out_path_for .ass. When an OUTPUT_ROOT .srt is older than a replaced video and a leftover legacy raw .ass sits beside the video, waiting_state returns 'has-ass' instead of 'video-newer', bypassing apply_episode's own video-newer refusal guard (review_apply.py:343) and merge_pass.sh's exact-target age guard (merge_pass.sh:440), and causing queue_waiting to skip it as {'has-ass': 1}. Verified with a live repro.
6. [C6] `common.py:315` — nit: Two similarly named helpers have opposite ownership guarantees: delivered_subtitle_paths (line 315) returns candidate names for the current OUTPUT_SUFFIX plus recorded name with no ownership check, while delivered_sidecar_paths (line 997) returns the recorded path only when size and mtime match. Naming makes misuse easy (see C4).
7. [C7] `publish_gate.py:192` — info: Out of this task's Owns: the Result lists publish_gate.py as already using out_path/out_for, which is true for current_artifact (line 201), but artifact_names (lines 189-199, called by load_cues at line 257) still checks raw stem + '.eng.dubtitles.{srt,ass}' and stem + suffix + ext without common.out_path.

87472d3 reviewer @ dubtitlerr-reviewer: PASS, verdict file reviews/20261227-output-root-paths/reviewer-87472d3.json
criteria 7/7 met

87472d3 critic @ dubtitlerr-critic: PASS, verdict file reviews/20261227-output-root-paths/critic-87472d3.json
criteria 7/7 met

1. [C7] `publish_gate.py:192` — info: Out of this task's Owns (carried from 582d82f): artifact_names (used by load_cues at line 257) still checks raw stem + '.eng.dubtitles.{srt,ass}' and stem + suffix + ext without common.out_path.
