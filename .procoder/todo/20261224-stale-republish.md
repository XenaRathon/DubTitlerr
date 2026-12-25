# fix: an old subtitle is never republished as current, #279

Status: open
Created: 2026-12-24
Type: code
Review: full
Route: none
Assigned: coder (code-coder)
Reason: wrote the design.
Owns: common.py, generate.py, mux.py, merge_pass.sh, review_apply.py, tools/reapply_glossary.py, tools/reopen_for_signs.py, review_status.py, their tests, docs, changelog fragment, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-stale, branch `fix/stale-republish` (stacked on `fix/uppercase-ext`)

## Description

Read `/home/xena/work/code/.team/roles/coder.md` and the repo AGENTS.md. Implement /home/xena/work/code/.team/research/279-design.md, tests first. One gap in it must be closed: at upgrade, an episode caught between generate and merge (sidecar, no stamp, no marker) must not be held forever or silently. Either prove from records already on disk that it belongs to the current video and deliver it, or park it and rebuild from stored words; if something must be held, the status page and log say why and what to do. No mass re-transcription. Before finishing, merge the latest `fix/uppercase-ext` into your branch.

Correction to the design (it overrides 279-design.md "Consuming the marker"): write the stamp FIRST, clear the pending marker AFTER, so a crash in between never strands a fresh subtitle. A valid stamp wins over a leftover marker, and any pass that sees a valid stamp deletes the marker, so a later stamp removal cannot republish. Test a process death between the two writes for both sidecar and mux delivery.

## Acceptance criteria

- [ ] A replaced video or removed stamp never gets the old subtitle delivered and stamped as current.
- [ ] Review verdicts, reapply_glossary and reopen_for_signs still deliver exactly once.
- [ ] Delivered libraries are untouched by the upgrade and nothing is re-transcribed in bulk.
- [ ] No episode is left held without a visible reason.

## Evidence

## Result

Outcome: implemented the #279 pending-delivery guard, closed the generate→merge upgrade gap from stored words with visible holds when words are missing, and merged the latest `fix/uppercase-ext`.

1. **What changed.**
   - `common.py`: added `.dubtitles.pending.json` (`PENDING_SUFFIX`) helpers `write_pending`, `read_pending`, `pending_matches`, `clear_pending`; `delivery_state` now grants work only for a valid stamp (which clears any leftover marker) or a pending marker matching the current video, otherwise holds an existing sidecar as `awaiting-regeneration`; added `delivery_hold_reason` with why/action wording.
   - `mux.py`: sidecar delivery writes the stamp, stage and cleanup before clearing the marker; mux delivery clears the marker only after finalize succeeds; a valid stamp clears any leftover marker; the hold log includes the reason/action.
   - `generate.py`: fresh transcription and text replay write the pending marker only on `ok`; `park_stale_sidecars` is marker-owned, not mtime-owned; `needs_work`/`_tier_for_file` skip fresh pending work; an unstamped unmarked sidecar rebuilds from stored words on the CPU tier when usable and otherwise is held with a `HELD` log line stating why and what to do.
   - `review_apply.py`, `tools/reapply_glossary.py`, `tools/reopen_for_signs.py`: write the marker bound to the video the old stamp described before dropping the stamp; `reapply_glossary.py` also removes a stale `.ass`.
   - `review_status.py`: an unverified sidecar or stale stamp with a stale sidecar shows `stage: stale` with the hold reason/action in `last_outcome`; a matching pending marker is not called held.
   - `merge_pass.sh`: the `awaiting-regeneration` skip line prints `delivery_hold_reason` (why and what to do).
   - `docs/wiki/{Reference,How-To-Guides,Why-It-Works-This-Way}.md`, `changelog.d/stale-republish.md`: documented the marker, ordering, upgrade gap, held reason/actions and contract change.
   - Tests: new `tests/test_stale_republish.py` covers marker identity/validation, old sidecar holds, replaced-video newer leftover, exactly-once delivery, stamp-first/marker-after crashes for sidecar and mux, failed stamp write, upgrade word replay and visible holds, delivered-library no-op, all three rework tools, status and merge-pass log; updated existing fixtures/tests that assumed mtime-only freshness or stamped-current reopen on manual stamp deletion.

2. **Evidence (per acceptance criterion).**
   - Red first: before implementation `pytest tests/test_stale_republish.py` failed (collection `AttributeError` for the new helper, then 23 failing tests); tests committed first in `ff9c23a`, fix in `7471a62`.
   - Criterion 1 (replaced video / removed stamp never delivers old subtitle current): `test_an_old_sidecar_without_stamp_or_marker_is_held[srt|ass]`, `test_a_replaced_video_with_a_leftover_newer_than_the_stamp_is_held`, `test_a_fresh_pending_sidecar_is_delivered_exactly_once[srt|ass]` (remove stamp after delivery -> held again), `test_a_valid_stamp_wins_over_a_leftover_marker_and_any_pass_clears_it`, and `tests/test_sidecar_output.py::test_dropping_the_stamp_without_marking_new_work_never_republishes` pass. Correction ordering: `test_process_death_between_sidecar_stamp_and_marker_clear_is_recovered` and `test_process_death_between_mux_stamp_and_marker_clear_is_recovered` simulate a process death between the stamp and marker clear for both delivery paths, then the next pass clears the leftover marker and a later stamp removal holds again; `test_a_failed_sidecar_stamp_write_keeps_the_pending_marker` passes.
   - Criterion 2 (review verdicts, reapply_glossary, reopen_for_signs deliver exactly once): `test_review_verdict_delivers_exactly_once_and_binds_the_old_video`, `test_reapply_glossary_writes_marker_removes_stale_ass_and_delivers_once`, `test_reopen_for_signs_writes_marker_and_delivers_once` pass; their existing suites pass.
   - Criterion 3 (delivered libraries untouched, no bulk re-transcription): `test_a_delivered_library_is_untouched_and_nothing_is_rebuilt_in_bulk` verifies stamps/sidecars byte- and mtime-identical and no words read; `test_the_upgrade_gap_rebuilds_from_stored_words_without_gpu` verifies a stale unstamped sidecar is parked and replayed text-only; `test_a_fresh_pending_sidecar_is_not_counted_as_generate_work` and `test_an_unstamped_sidecar_without_words_is_held_visibly_and_never_transcribed` prove no GPU work is queued for held/pending episodes. `TRANSCRIBE_VERSION`/`TEXT_VERSION`/stamp schema unchanged.
   - Criterion 4 (held episodes have visible reason/action): `test_status_shows_why_an_unverified_sidecar_is_held` asserts stage `stale` and action text in `last_outcome`; `test_an_unstamped_sidecar_without_words_is_held_visibly_and_never_transcribed` asserts the `HELD` log with reason/action; `test_merge_pass_log_explains_a_held_episode` asserts the real merge_pass skip line includes the reason/action.
   - Merge requirement: latest `fix/uppercase-ext` (`ebb2efc`) merged into `fix/stale-republish` in `052990b`.
   - Full suite: `python -m pytest -o addopts="" -q --disable-warnings` -> `6987 passed, 1 skipped, 2 warnings in 364.61s` (exit 0, foreground).
   - Ruff: `ruff check` clean on changed Python files; `procoder format` run on every changed file.
   - Gate: `git diff --name-only origin/main > /tmp/stale-paths.txt; procoder check --paths-from /tmp/stale-paths.txt` -> `34 clean, 0 unformatted, 0 unchecked, 0 out of scope, 487 hygiene finding(s) (0 blocking)`, exit 0.
   - Branch not pushed. Commits: `ff9c23a` tests first; `7471a62` fix/docs/changelog; `052990b` merge `fix/uppercase-ext`.

3. **Escalations.**
   - None. The task file's corrected Description paragraph was already present uncommitted in the worktree and is included with this Result.

### Result (round 2)

Outcome: closed reviewer finding S1 — rework callers never infer a pending-marker identity from the current video; they use the old stamp, else an existing marker, else write no marker so the episode stays held for generate to rebuild from words or show a visible reason.

1. **What changed.**
   - `common.py`: `write_pending` no longer calls `find_video(stem)`. Identity order is old-stamp identity, explicit `video` (the generate path only), then an existing pending marker's identity for rework callers with no stamp identity; with none it logs a warning and writes nothing.
   - `review_apply.py`, `tools/reapply_glossary.py`, `tools/reopen_for_signs.py`: comments state the marker binds the old stamp or an existing marker, never a freshly statted replacement; callers unchanged (`write_pending(stem, stamp=read_stamp(stamp))`) and now inherit the fixed identity rules.
   - `docs/wiki/Reference.md`, `changelog.d/stale-republish.md`: document that rework with no recorded identity writes no marker and leaves the episode held/rebuilt.
   - `tests/test_stale_republish.py`: added common fallback tests (`write_pending` never stats an implicit video; inherits an existing marker when the stamp has no identity), second-Apply-after-replacement probes for all three callers, and no-stamp-identity tests for all three callers asserting no marker, `awaiting-regeneration`, mux refusal, visible hold reason, and the generate rebuild path when stored words are usable. Existing tests stayed green.

2. **Evidence.**
   - Red tests first in `a2f0bcb`: before the fix `pytest tests/test_stale_republish.py` -> `7 failed` (`test_write_pending_never_falls_back_to_an_implicit_video`, `test_write_pending_inherits_an_existing_marker_when_the_stamp_has_no_identity`, `test_review_apply_second_apply_after_replacement_keeps_the_old_marker`, `test_review_apply_without_stamp_identity_writes_no_marker_and_holds`, `test_reapply_glossary_second_apply_after_replacement_keeps_the_old_marker`, `test_reapply_glossary_without_stamp_identity_writes_no_marker_and_holds`, `test_reopen_for_signs_without_stamp_identity_writes_no_marker_and_holds`; `test_reopen_for_signs_second_apply_after_replacement_keeps_the_old_marker` added as the third caller's second-Apply coverage). The replacement probes showed the old marker rebound from video A (20 bytes) to replacement B (37 bytes) in review_apply and reapply_glossary.
   - After fix `d2b3d8d` (fix + docs + changelog): `pytest tests/test_stale_republish.py -o addopts="" -q --disable-warnings` -> `34 passed in 0.52s`; targeted existing suites `tests/test_review_apply.py tests/test_reapply_glossary.py tests/test_reopen_for_signs.py tests/test_sidecar_output.py tests/test_review_status.py tests/test_generate.py` passed.
   - Full suite: `python -m pytest -o addopts="" -q --disable-warnings` -> `6995 passed, 1 skipped, 3 warnings in 343.71s` (exit 0, foreground).
   - Gate: `git diff --name-only origin/main > /tmp/stale-r2-paths.txt; procoder check --paths-from /tmp/stale-r2-paths.txt` -> `34 clean, 0 unformatted, 0 unchecked, 0 out of scope, 495 hygiene finding(s) (0 blocking)`, exit 0.
   - S1 proof: a second Apply after video A→B keeps the marker's A size/mtime in all three callers; `pending_matches(B)` is false and `delivery_state` stays `awaiting-regeneration`; with no identity recorded, no marker is written and the episode is held visibly (`delivery_hold_reason`/`_held_unverified_reason` include `remove the sidecar`) or routed to generate's text tier when stored words exist.
   - Branch not pushed. Commits: `a2f0bcb` tests first; `d2b3d8d` fix/docs/changelog.

3. **Escalations / Apply interactions (I2, for the upcoming main merge).**
   - None blocking. Noted from the verdict's last note: after the Apply branch (`DubTitlerr-applyq`, `2d292bc`) merges to main, (1) `--pickup-waiting` leftovers (loose `.srt`, no stamp, no marker) are `awaiting-regeneration` here, so they wait for generate's text rebuild from stored words or stay visibly held — merge_pass alone will not deliver them; (2) `applyq`'s `apply_episode` must keep this branch's `write_pending` call. Both need the combined suite after the main merge.

## Review
