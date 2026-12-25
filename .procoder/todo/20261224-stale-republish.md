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

### Result (round 3a)

Outcome: merged the latest local `fix/uppercase-ext`, closed critic findings S1, N1 and N2, and closed reviewer I1 by binding stored words to the video they were decoded from. No `TRANSCRIBE_VERSION` or `TEXT_VERSION` bump.

1. **What changed.**
   - Merge: `d724229c` merges local `fix/uppercase-ext` at `5750c3f0` (after `abda4bc6`). The only conflict was `common.py`, resolved by keeping both `delivery_hold_reason` and the uppercase branch's `contain_under` + `find_video(stem, root=None)` containment changes.
   - `common.py`: `read_words(stem, rec=None, expect=None, video=None)` validates `video_size`/`video_mtime` recorded in `.dubtitles.words.json` against the current video (`video` or `find_video(stem)`, same 1 s mtime tolerance as the stamp). A recorded mismatch returns `None` and counts `words_video_mismatch`; missing or partial identity is legacy unknown (`words_video_unknown`) and stays usable, documented in the docstring and wiki. `write_pending` prefers an existing marker that matches the current video over an old stamp, so a rework run during the merge window cannot overwrite generate's fresh marker (N2); an explicit `video` (generate) still wins, and a stamp or stale existing marker is still preserved for the no-identity S1 case.
   - `generate.py`: `write_words` accepts `video` (production passes the exact video from `_commit_transcription`; direct callers fall back to `find_video(stem)`) and records `video_size`/`video_mtime`. `_stored_words_state` distinguishes `usable` / `mismatch` / `unusable`; `_marker_for_another_video` spots an old pending marker. A words mismatch or old marker in `_tier_for_file` / `needs_work` sends only that episode to `transcribe`; `_preflight_video` parks its stale sidecars; `process_text` refuses replay (`no-words`); `_held_unverified_reason` no longer calls an auto-re-transcribed mismatch held. Legacy words still replay on the text tier (no bulk re-transcription). `SKIP_IF_SRT=0` now forces fresh transcription of an unverified sidecar in `_tier_for_file` and `needs_work`, matching the existing `settings_registry.py` description (N1). `_commit_transcription` passes `video` to `write_words`.
   - Tests (committed first in `a47fcba7`): `tests/test_mux.py` S1 fixture writes a pending marker for its fresh `.mp4`; `tests/test_generate.py` covers explicit/fallback identity recording, size and mtime mismatch rejection, tolerance, legacy/partial unknown acceptance, mismatch sending one episode to transcribe (with `process_text` `no-words` and preflight parking), legacy text replay, and the adjusted zero-offset byte comparison/source-shape assertions; `tests/test_stale_republish.py` covers N2 fresh marker vs old stamp, N1 `SKIP_IF_SRT=0`, `_commit_transcription` passing the video, the rework→replacement gap probe never replaying old words, and an old pending marker blocking legacy-word replay.
   - Docs: `docs/wiki/Reference.md` (words identity fields, mismatch/legacy rule, old-marker rule, `SKIP_IF_SRT=0`), `docs/wiki/Why-It-Works-This-Way.md` (why words carry video identity and legacy unknown is accepted), `changelog.d/stale-republish.md` updated.

2. **Evidence.**
   - Merge: latest local `fix/uppercase-ext` is `5750c3f0`; branch merge commit `d724229c` includes it (parent `5750c3f0`).
   - Red first:
     - S1 before the fixture fix: `pytest tests/test_mux.py::test_samefile_file_not_found_without_final_keeps_orig -q` -> `FAILED ... assert 'awaiting-regeneration' == 'muxed'`.
     - New tests before the fix failed on the missing behavior (`write_pending_prefers_a_fresh_marker...`, `skip_if_srt_0...`, `commit_transcription_records...`, `replacement_after_rework...`, `old_pending_marker...`; new `test_generate.py` tests failed with unexpected `video=` / missing rejection).
   - After fix `17460c09` (tests are `a47fcba7`):
     - `pytest tests/test_stale_republish.py -o addopts="" -q --disable-warnings` -> `39 passed in 0.77s`.
     - New `test_generate.py` identity/legacy/mismatch tests -> `10 passed in 0.38s`.
     - `pytest tests/test_mux.py::test_samefile_file_not_found_without_final_keeps_orig -q` -> passed.
     - Full suite: `python -m pytest -o addopts="" -q --disable-warnings` -> `7020 passed, 1 skipped, 3 warnings in 352.78s` (exit 0, foreground).
     - Gate: `git diff --name-only origin/main > /tmp/stale-r3a-paths.txt; procoder check --paths-from /tmp/stale-r3a-paths.txt` -> `34 clean, 0 unformatted, 0 unchecked, 0 out of scope, 518 hygiene finding(s) (0 blocking)`, exit 0.
   - S1: latest uppercase merged; merged test fixture now writes `common.write_pending` for its fresh sidecar; test passes.
   - N1: unstamped `.srt`, no words, `SKIP_IF_SRT=0` -> `_tier_for_file == "transcribe"`, `needs_work is True`, `_preflight_video` returns a work tuple (no `already-srt`).
   - N2: video A stamp saved, video replaced by B, fresh marker B written, `write_pending(stem, stamp=old_A)` keeps marker B (`pending_matches(B)` true, `delivery_state == "work"`, mux delivers once and stamps valid B).
   - I1: words written with video A record `video_size`/`video_mtime`; after replacing with B, `read_words` returns `None` (`words_video_mismatch`), `_tier_for_file == "transcribe"`, `process_text == "no-words"`, `_preflight_video` parks the old sidecar; rework→replacement probe writes no fresh marker for B. Legacy words without both fields read as usable (`words_video_unknown`) and stay on the text tier after replacement (no bulk re-transcription). `TRANSCRIBE_VERSION`/`TEXT_VERSION` unchanged.
   - Branch not pushed. Commits: `d724229c` merge, `a47fcba7` tests first, `17460c09` fix/docs/changelog, plus the result/format commit.

3. **Escalations / notes.**
   - Formatted the merged `.procoder/todo/20261224-uppercase-extension.md` (outside this task's Owns) because the repo gate flagged its newly merged Review section as unformatted; only blank lines were added before the generated review items. `docs/wiki/Reference.md` formatting was table alignment caused by the longer words-cell text.
   - The Apply-branch interaction noted in the prior Result (I2) still applies after `DubTitlerr-applyq` merges: its `apply_episode` must keep this branch's `write_pending` call, and `--pickup-waiting` loose `.srt` leftovers remain `awaiting-regeneration` for generate's text rebuild; run the combined suite after both are on main.

## Review

1d072bd reviewer @ code-reviewer: PASS, verdict file reviews/20261224-stale-republish/reviewer-1d072bd.json
criteria 4/4 met

1. [I1] `generate.py:1440` — info: Carried from round 1 and unchanged: a held episode after a replacement is rebuilt from stored words, and the words cache is not tied to the video's identity. After probe (a), generate's text tier can rebuild from the OLD video's words and mark the new video. The rebuilt text then comes from A's audio, not from A's reviewed cards, and is delivered as fresh for B. That needs a replacement between Apply and the merge window, and it is within the user's chosen 'rebuild from stored words' option. Recording the video size and mtime in the words sidecar, and refusing a mismatch, would close it as a follow-up. Checks: git-ro HEAD = 1d072bd354137101e149e02363087da28e9047c1; criteria hash fe04d158... matches. a2f0bcb3 is tests first, d2b3d8d2 is the fix, eaf60021 and 1d072bd3 are the task file (it now has a Review section).

62611b0 reviewer @ code-reviewer: REJECT, verdict file reviews/20261224-stale-republish/reviewer-62611b0.json
criteria 3/4 met; not met: 1 (The two paths in the issue are closed. common.delivery_state grants 'work' to an existing sidecar only through a valid stamp or a pending marker matching the current video's size and mtime; artifact age no longer counts (common.py:1036-1049). A removed stamp, or a replaced video with a newer leftover, is held as awaiting-regeneration by both merge_pass and mux.process (tests in test_stale_republish.py:111-147). park_stale_sidecars now parks any unmarked leftover. A rework with a stamp binds the marker to the old stamp's video, so a replacement is not stamped current (test at 364). But a rework run when no stamp exists binds the marker to whatever video is there now, so old cards are delivered onto a replacement and stamped as current (S1).)

1. [S1] `common.py:649` — should-fix: write_pending(stem, stamp=read_stamp(...)) falls back to statting the CURRENT video when there is no stamp identity (common.py:647-654). The three rework callers (review_apply.py:184, tools/reapply_glossary.py:173, tools/reopen_for_signs.py:101) therefore bind old cards to a replacement whenever the stamp is already gone. Probes on a git-archive copy, real code, sidecar mode. (a) Second Apply: episode stamped for video A; Apply #1 drops the stamp and writes marker A. Sonarr replaces A with B before the merge window, so the state is 'awaiting-regeneration', which is correct. Apply #2 (another verdict) finds no stamp and writes marker B: pending_matches B is True, state 'work', mux.process returns 'sidecar', and the stamp is valid for B. A's conf and srt are now delivered as current for B. (b) In-flight episode: generate built the srt for A (marker A), A is replaced with B, then a review Apply writes marker B and mux delivers the A-derived srt onto B. Both break criterion 1 ('a replaced video ... never gets the old subtitle delivered and stamped as current'). With LIBRARY_SWEEP off the merge window can be hours away, so the gap is real. Fix: give rework callers no fallback to the current video. Use the stamp's identity, else an existing marker's identity (read_pending), else write nothing so the episode stays held with its reason. Keep the stat-the-video path only for generate, which passes the video it just transcribed. Add tests for (a) and (b).
2. [I1] `generate.py:1440` — info: Residual risk, within the user's chosen option ('rebuild from stored words'): the words cache (common.read_words) checks the transcribe version and decoder identity but not the video's size and mtime. So a legacy unstamped sidecar whose video was replaced while it was in flight before the upgrade is rebuilt from the OLD video's words and marked for the new one. This needs a replacement inside the pre-upgrade in-flight window, which is rare. Recording the video identity in the words sidecar, and refusing a mismatch, would close it later.
3. [I2] `review_apply.py:184` — info: For the lead: this branch and the Apply branch (DubTitlerr-applyq, 2d292bc) both ship tonight and both edit review_apply.apply_episode and merge_pass.sh. Whichever merges second needs the combined suite run. Two interactions to check after the merge. First, applyq's --pickup-waiting targets pre-upgrade Apply leftovers (loose .srt, no stamp, no marker). Here those are 'awaiting-regeneration', so they wait for generate's text rebuild from stored words (or stay held if no words). The queued request's episode filter lets generate reach them, but the merge pass alone will not deliver them. Second, applyq's apply_episode must keep this branch's write_pending call. Checks: git-ro HEAD = 62611b0dc9fe5545547da54d953b811388f05dc6; criteria hash fe04d158... matches. Commits: ff9c23a tests first, 7471a62 fix, 052990b merges fix/uppercase-ext, 62611b0 task file.

2dad8bd critic @ critic: REJECT, verdict file reviews/20261224-stale-republish/critic-2dad8bd.json
criteria 4/4 met
prior findings: I1 confirmed

1. [S1] `tests/test_mux.py:1438` — should-fix: The task required merging the latest fix/uppercase-ext before finishing; the branch merged ebb2efc and is 4 commits behind (9568e826, bb4a9474, ebfb4352, c9694f63). I merged 2dad8bd and c9694f63 in a temp clone: git merges cleanly, but the full suite then gives 1 failed, 6998 passed, 1 skipped. The failure is tests/test_mux.py::test_samefile_file_not_found_without_final_keeps_orig (added on the uppercase branch at c9694f63:1422; assert at c9694f63:1438, merged line 1450): it builds a fresh .mp4 plus .srt with no stamp and no marker and asserts mux.process returns 'muxed'; #279 now correctly returns 'awaiting-regeneration'. Fix: add common.write_pending(str(tmp_path / 'ep'), str(v)) in that test, as this branch did in the neighbouring test (tests/test_mux.py:1438 in 2dad8bd). I patched the merged copy and the test passed. Also the Result says the latest fix/uppercase-ext (ebb2efc) was merged, which is not the latest.
2. [N1] `generate.py:2477` — nit: SKIP_IF_SRT=0 no longer forces a fresh transcription when an unstamped sidecar exists: needs_work now returns _stored_words_usable(stem) for any sidecar instead of True. Probe: unstamped srt, no words, SKIP_IF_SRT=0 -> _tier_for_file None, episode held until the sidecar is removed. settings_registry.py:81 still says 'turn off to force a fresh transcription'. Either update that description or keep an explicit SKIP_IF_SRT=0 path.
3. [N2] `common.py:655` — nit: write_pending takes the old stamp's identity before an existing marker's. Probe: after an A->B replacement, generate writes a fresh marker for B; then a rework tool calls write_pending(stem, stamp=old A stamp) and overwrites the marker, so pending_matches(B) becomes False and delivery_state is awaiting-regeneration. The next generate sweep sees a superseded stamp (stale_tiers returns both tiers for a replaced video) and sends B to the transcribe tier, so that episode is transcribed a second time. Needs a rework tool run between a fresh transcription of the replacement and its merge. Prefer an existing matching marker over the old stamp, or let rework skip while a fresh marker exists.
