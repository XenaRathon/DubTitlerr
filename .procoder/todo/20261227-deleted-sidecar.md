# fix: a deleted sidecar subtitle is made again (#280)

Status: open
Created: 2026-12-27
Type: code
Review: full
Route: none
Assigned: coder2 (code-coder2), reviewer: (code-critic), critic: (code-critic2)
Reason: approved overnight run (user 2026-12-26).
Owns: generate.py, merge_pass.sh, mux.py and the delivery code they call, review_server.py, web/, their tests, docs, changelog.d/, this file (Result only)
Checkout: /home/xena/work/code/DubTitlerr-sidecar (worktree, branch `fix/deleted-sidecar`)

## Description

Read the repo AGENTS.md first. Issue #280 (https://github.com/XenaRathon/DubTitlerr/issues/280): found by code reading, not reproduced. Write a failing test first; if it does not reproduce, change nothing and show why. Re-deliver only from data already stored for the episode: never start a transcription or a model call because a file is missing, and never for more than the episodes whose sidecar is gone. Under Result, say what a user who deleted a subtitle on purpose would see.

User decision 2026-12-27: a deleted subtitle is made again ONLY when asked for on the review page, never automatically. This replaces the automatic re-delivery built earlier on this branch; keep what still serves the on-request action and remove the rest. Findings to fix: /home/xena/work/code/.team/reviews/20261227-deleted-sidecar/critic-fe86ca6.json. Reuse the existing button and request patterns in web/; no new visual style.

## Acceptance criteria

- [ ] No pass re-delivers a deleted sidecar on its own (test).
- [ ] The review page shows that an episode's delivered sidecar is missing and offers an action to make it again, behind the same login and role as other write actions; it delivers from stored data with every human correction (tests).
- [ ] No transcription or model call is triggered by it, and mux mode is unchanged (tests).
- [ ] A failed re-delivery leaves no new file beside the video, and a stale stored copy or a size-only match never ships text that lacks a correction (tests; critic-fe86ca6.json S1, N1, N2).
- [ ] A `changelog.d/` fragment is added and `procoder check` and the tests of the touched files pass.

## Evidence

## Result

Outcome: reworked #280 so a deleted delivered sidecar is made again ONLY when requested on the review page (user decision 2026-12-27); the automatic re-delivery from earlier on this branch is removed.

**What a user who deleted a subtitle on purpose sees:** the subtitle stays gone. No merge pass or generate run recreates it, starts a transcription or calls a model; the episode remains skipped as done. On that episode's review page the page reports that the delivered subtitle is missing and offers **Make subtitle again** (`POST /api/redeliver`, same login and `user` role as the other write actions). Pressing it restores the subtitle from data already stored for that episode (byte-exact `.dubtitles.delivered` copy, else `conf.json` with repair summary, human rulings/removals and embedded signs), never with a transcription or model call. If that stored data cannot prove the shipped text (missing/unreadable repair summary, stale copy, byte-size mismatch), the action refuses and leaves no new file beside the video. Mux mode is unchanged.

### What changed

- `merge_pass.sh`: reverted to no automatic re-delivery; deleted sidecars are no longer enumerated or fed to mux.
- `common.py`: `delivery_state()` returns `delivered` for a valid stamp even when the sidecar is gone; kept `missing_delivered_sidecar()` for the review page; stamps now also record `sidecar_sha256` for the delivered file.
- `mux.py`: added public on-request `redeliver_deleted_sidecar()` and made `process(..., redeliver=True)` internal to it, so no pass or plain `process()` call re-delivers. Fixed critic S1 (cleanup on every failed `.ass`/import/build/delivery return, including the intermediate `.srt` and `.part`), N1 (write the delivered copy before the stamp, remove any previous copy when the copy write fails, and verify the stored copy against the stamp's hash), and N2 (refuse a legacy size-only rebuild when the repair summary is missing, corrupt, or inconsistent; replay every stored human correction and refusal otherwise).
- `review_server.py`: `/api/episode` reports `missing_sidecar` and `missing_sidecar_name`; added `POST /api/redeliver` (`user` role, same auth/CSRF as `/api/apply`) and `handle_redeliver()`, calling `mux.redeliver_deleted_sidecar`; classic episode page shows the missing sidecar notice and **Make subtitle again** button reusing the existing post button pattern.
- `web/src/App.svelte`: episode view shows an existing `notice info-notice` when the delivered sidecar is missing, with a `secondary` **Make subtitle again** button calling `/api/redeliver`; no new visual style.
- `tests/test_deleted_sidecar.py`, `tests/test_review_apply_role.py`: new tests for no automatic pass/process re-delivery, missing-sidecar page/API/role, stored-data action, human correction replay, no transcription/model call, mux mode unchanged, and S1/N1/N2 failure cases.
- `docs/wiki/{Reference,How-To-Guides,Why-It-Works-This-Way}.md`, `docs/AGENT-GUIDE.md`, `changelog.d/deleted-sidecar.md`: documented on-request behavior and honest refusal rules.

### Evidence

- **Acceptance 1 (no pass re-delivers on its own):** `tests/test_deleted_sidecar.py::test_no_merge_pass_redelivers_a_deleted_sidecar_on_its_own` runs the real `merge_pass.sh` before/after deletion and asserts no sidecar, zero stage calls, no `rebuilt`/`sidecar kept`; `test_mux_process_does_not_redeliver_a_deleted_sidecar_without_a_request` asserts plain `mux.process` returns `no-sub`.
- **Acceptance 2 (review page + action + every human correction):** `test_the_review_page_reports_the_missing_sidecar_and_offers_make_it_again`, `test_the_review_action_makes_the_sidecar_again_from_stored_data`, `test_redeliver_refuses_an_episode_whose_sidecar_is_present`, `test_a_ruled_card_outside_the_model_targets_keeps_its_human_wording_on_request`, `test_a_skipped_rescued_card_keeps_its_human_wording_on_request`, `test_redelivery_replays_stored_summary_repairs_without_a_model`; role test `test_a_user_can_post_redeliver` asserts `POST /api/redeliver` is `user`, 401 without login, and works for a session user. `python3 -m pytest -p no:cacheprovider -o addopts="" -q tests/test_deleted_sidecar.py tests/test_review_apply_role.py` -> `24 passed in 2.07s`.
- **Acceptance 3 (no transcription/model call; mux unchanged):** `test_generate_does_not_queue_or_load_a_model_for_a_deleted_sidecar`, `test_redelivery_replays_stored_summary_repairs_without_a_model`, `test_redelivery_of_a_deleted_ass_rebuilds_signs_deterministically_without_repair` (blocks `repair` import, deterministic signs only), `test_mux_mode_refuses_redelivery_and_merge_pass_leaves_it_alone`, `test_mux_mode_episode_never_offers_or_rebuilds_a_sidecar`.
- **Acceptance 4 (failed re-delivery leaves no new file; S1/N1/N2):** `test_a_failed_ass_rebuild_leaves_no_new_file_beside_the_video` (build-error removes `.srt`/`.ass`/`.part`), `test_a_failed_rebuild_when_signs_cannot_be_imported_leaves_no_new_file`, `test_a_failed_delivery_leaves_no_new_file_beside_the_video`, `test_a_failed_copy_write_removes_the_old_copy_instead_of_restoring_stale_text`, `test_a_stale_stored_copy_with_wrong_bytes_is_refused`, `test_a_size_only_match_never_ships_an_unreplayed_correction` (missing/corrupt/inconsistent summary all refuse), `test_a_legacy_delivery_without_a_stored_copy_refuses_to_ship_different_bytes`.
- **Related Python suites:** `python3 -m pytest -p no:cacheprovider -o addopts="" -q tests/test_review_apply_role.py tests/test_review_server.py tests/test_review_classic_pages.py tests/test_review_dispatch.py tests/test_sidecar_output.py tests/test_sidecar_followups.py tests/test_sidecar_readers.py tests/test_stale_republish.py tests/test_merge_pass.py tests/test_merge_pass_app_dir.py tests/test_merge_pass_runtime_env.py tests/test_mux.py tests/test_mux_backup.py tests/test_common.py` -> `701 passed in 84.04s`.
- **Web:** `npm run check` -> 0 errors/warnings; `npm test` -> 125 passed, 2 skipped; `npm run test:bundle` -> 4 passed; `npm run format:check` -> clean.
- **Lint/gate:** `ruff check common.py mux.py review_server.py tests/test_deleted_sidecar.py tests/test_review_apply_role.py` -> All checks passed. `PATH=/tmp/testbin:$PATH procoder check --paths-from /tmp/final-paths-all.txt` (venv pytest on PATH) -> `gate: 12 clean, 0 unformatted, 0 unchecked, 1 out of scope, 54 hygiene finding(s) (0 blocking)`, exit 0; the out-of-scope file is `web/src/App.svelte`, checked separately by `npm run check` and the Vite build. Full suite: `python -m pytest -p no:cacheprovider -o addopts="" -q .` -> `7238 passed, 1 skipped, 2 warnings in 393.95s`.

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

fe86ca6 reviewer @ code-critic: PASS, verdict file reviews/20261227-deleted-sidecar/reviewer-fe86ca6.json
criteria 3/3 met

1. [N1] `mux.py:924` — nit: A failed copy write leaves the previous delivery's copy in place, and the warning text is wrong about what happens next. _store_delivered_copy runs after the new stamp is written; on OSError it only logs 'a later delete will use stored data'. In fact the stale copy is restored if its size equals the new stamp's. Reproduced with dummy text: v1 'Zolo.' is delivered and copied; v2 'Zoro.' is delivered while the copy write raises OSError; after deleting the .srt, mux.process returns 'sidecar' and ships 'Zolo.'. This needs a copy write that fails after an earlier one worked (for example a disk filling up), so it is rare. Fix: on failure, remove the old copy, so the legacy rebuild and its size check run instead, or write the copy before the stamp.
2. [N2] `mux.py:1160` — nit: The legacy rebuild (deliveries from before this change, which is every existing install's library) proves it matches the shipped file by byte size alone. Most subtitle fixes keep the length: a name respelled ('Zolo' to 'Zoro'), a case change, a swapped punctuation mark. So a rebuild that misses a shipped correction of the same length still passes. Old stamps record only size and mtime, so nothing stronger is available for them. But the changelog's 'raw ASR is never shipped over what was delivered' claims more than the check proves; say 'refuses when the size differs' instead.
3. [I1] `mux.py:1160` — info: Not measured: how often the legacy rebuild of an already-delivered episode matches the stamped size on a real library. Episodes whose repair returned 'clean' shipped the .srt that generate wrote, not repair's render, so they may always be refused. The outcome is safe (a logged refusal, no subtitle), but for existing libraries #280 may only partly go away until each episode is delivered again. Worth one dry run on her library after release.

fe86ca6 critic @ code-critic2: REJECT, verdict file reviews/20261227-deleted-sidecar/critic-fe86ca6.json
criteria 3/3 met
prior findings: N1 confirmed, N2 confirmed, I1 refuted

1. [S1] `mux.py:1153` — should-fix: A failed legacy .ass rebuild leaves its intermediate dialogue-only .srt beside the video even though re-delivery reports failure. In _rebuild_deleted_sidecar, srt_out is removed on the success path (line 1129) and on the final size mismatch (line 1161), but the early returns when dub_signs_merge cannot be imported (line 1114) or returns non-ok/build-error (line 1153) leave stem.eng.dubtitles.srt in place. Reproduced at fe86ca6: legacy .ass delivery (stored copy removed), delete the .ass, dub_signs_merge.build returns ('build-error', 0, 0) -> mux.process returns 'no-stored-subtitle' and logs a WARNING, yet <stem>.eng.dubtitles.srt exists beside the video (and .ass does not). Players/Bazarr can pick that file up as the episode's English subtitle -- the demoted dialogue-only .srt outcome mux.py's own signs-regression guard (line 1345) exists to prevent -- and it sits there on every failing retry. Fix: remove srt_out (and any part file) on those early failure returns too, as the size-mismatch refusal already does.
2. [N1] `mux.py:924` — nit: Confirmed reviewer N1 by independent reproduction: _store_delivered_copy runs after write_stamp and leaves the old copy on OSError. Delivered v1 ('Zolo.'), re-delivered same-length v2 ('Zoro.') with the copy write raising OSError('disk full'), deleted the .srt, and mux.process restored 'Zolo.' from the stale copy (its byte size equals the new stamp's sidecar_size). Removing the old copy on failure or writing it before the stamp fixes both the stale restore and the misleading warning text.
3. [N2] `mux.py:1160` — nit: Confirmed reviewer N2 and made the missed-correction case concrete: on a legacy rebuild where repair-summary.json is unreadable/corrupt, the model repair is not replayed, yet a same-length correction ('Zolo is here.' shipped as 'Zoro is here.') passes the byte-size check and delivers 'Zolo is here.' (reproduced: mux.process returned 'sidecar' and wrote the raw text). The changelog's closing claim 'so raw ASR is never shipped over what was delivered' overstates what a size-only check proves; reword to say it refuses when the size differs.
