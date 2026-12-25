# publisher: publish corrected older episodes, backfill missing ones (list first), #276

Status: open
Created: 2026-12-24
Type: code
Review: full
Route: none
Assigned: coder4 (code-coder4)
Reason: wrote the partial-status change this builds on.
Owns: tools/export_subtitles.py, tools/publish_subtitles.sh, their tests, publishing docs, changelog fragment, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-backfill, branch `feat/publish-backfill`

## Description

Read `/home/xena/work/code/.team/roles/coder.md` and the repo AGENTS.md. Read issue #276's intent here; test first (failing tests in their own commit).
User decision 2026-12-24: (1) an episode made with an older text version is published when a human review changed its text. (2) A one-time backfill of episodes with no .dubtitles.done record that carry a DubTitlerr subtitle track or sidecar. The backfill is opt-in, and its dry run writes a list (show, episode, why, status it would get) without writing or pushing anything; the user reads that list before any real run. Everything published this way is marked partially_reviewed or unreviewed, never reviewed. Subtitles downloaded from elsewhere stay skipped, and a track that cannot be shown to be DubTitlerr's own is skipped and listed. The normal scheduled publish behaves as before apart from (1).

## Acceptance criteria

- [ ] An older-version episode is published only when a human review changed its text.
- [ ] The backfill dry run lists every candidate with its reason and changes nothing on disk or in git.
- [ ] A real backfill publishes only DubTitlerr's own subtitles, never as reviewed.
- [ ] The scheduled publisher does not run the backfill.

## Evidence

## Result

Round 3 addresses reviewer-42577d8 (S1). The wording fallback now matches only the delivered sidecar event whose time range overlaps the card the verdict names, so a later or undated verdict no longer qualifies an episode because the wording appears on another sidecar line. Committed on `feat/publish-backfill`, not pushed.

### What changed

- `tools/export_subtitles.py`:
  - Older text tier (`episode_text_changed_by_review(stem, store, stamp=...)`): a changing verdict (`correct`, `force`, changed `accept`, or a matching episode-scoped removal) counts only when it demonstrably reached the published file: its `at` is no later than the stamp's recorded delivery time (`mtime` for mux, `sidecar_mtime` for sidecar) or, for wording verdicts, the delivered sidecar's parsed ASS/SRT event whose time range overlaps the card the verdict names carries the wording (`_delivered_sidecar_events` parses both formats with `pysubs2`; `_delivered_event_matches_wording` strips ASS tags/hard breaks and compares with `decisions.key`, failing closed when the sidecar cannot be parsed or the card has no timing; another line carrying the same wording does not count). Rejections, unmatched removals and verdicts newer than the delivered file without a matching event do not qualify.
  - `.dubtitles.fail`: never published. `completed_episodes`, `export_episode` and `backfill_candidates`/`_backfill_blocked_reason` all skip an episode with the marker and report the reason in the list.
  - Finished-delivery proof for unstamped sidecars (`_backfill_blocked_reason`): no `.dubtitles.fail`, no failed/refused stage (`common.failed_stage`), a `mux: ok` stage record with a timestamp, no own-named sidecar newer than that record (a queued rebuild, checking every configured/default own `.ass`/`.srt`), and no pending unresolved queue entries. An own embedded `Dubtitles` track counts as proof by itself. Anything else is listed with status `skipped` and its reason; `plan_backfill` only exports non-skipped rows and `export_episode` re-checks the proof.
  - N1: skipped-track reason now says DubTitlerr (`DubTitlerr's own (title is not Dubtitles); skipped`).
- `tests/test_export_subtitles.py`: red-first tests for post-dating verdicts, delivered wording matching, post-delivery removal, fail markers with sidecar/track, unfinished stage proof, failed/refused stages, newer rebuild sidecars (including a newer `.srt` beside an older `.ass`), unresolved queues, and the typo; existing older-text and no-stamp fixtures updated to carry real delivered wording/finished stage records. Round 3 adds cross-line wording negative cases (ASS and SRT, dated and undated) and matching-line positive cases, and turns the older-text fixtures into real ASS/SRT events on the named card time range.
- `docs/wiki/Reference.md`, `docs/AGENT-GUIDE.md`, `changelog.d/publish-backfill.md`: document applied-review delivery proof, fail-marker exclusion, and finished-delivery proof for sidecars/embedded tracks.
- `.procoder/todo/20261224-publish-backfill.md`: this Result only, with the typo fixed and the `### Evidence` subheading removed.

### Verification

- Test-first commits: `c0d84b0` and `50d5f65` in round 2; round 3's `974d5a7 test(export): scope delivered wording match to the verdict card line` observed four red failures before implementation, then `f153a06 fix(export): match delivered wording on the verdict's card line` and `020ca55 docs(export): document card-scoped delivered wording proof`. Earlier round commits remain (`4f0da15`, `6f36576`, `549ef72`, `fd640ca`, `8e78f51`, `387dd93`, `c7a8136`, `3574dd3`, `52805d4`). Branch `feat/publish-backfill` is not pushed.
- Criterion 1 (older version only when the published file carries the human change): `test_episode_text_changed_by_review_only_counts_verdicts_that_change_a_line`, `test_an_older_text_version_is_not_published_when_the_verdict_postdates_the_delivered_file`, `test_an_older_text_version_is_published_when_the_delivered_sidecar_carries_the_human_wording`, `test_a_removal_verdict_after_delivery_does_not_publish_an_older_text_version`, `test_wording_on_another_line_does_not_certify_review_for_an_older_text_version` (ASS/SRT, dated/undated), `test_postdated_verdict_wording_on_the_matching_line_certifies_an_older_text_version` (ASS/SRT), `test_an_older_text_version_episode_with_a_fail_marker_is_never_published`, plus the older-text publish/rejection/transcribe-tier tests.
- Criterion 2 (dry run lists and changes nothing): `test_backfill_list_main_prints_the_list_and_writes_nothing`, `test_publish_backfill_dry_run_lists_without_changing_the_checkout_or_git`; skipped reasons now include unfinished/failed/rebuilt sidecars.
- Criterion 3 (only DubTitlerr's own, never reviewed): `test_backfill_candidates_lists_an_own_sidecar_without_a_stamp_and_a_skipped_foreign_track` (asserts the correct proper name and rejects the misspelled one), `test_backfill_sidecar_requires_finished_delivery_proof_and_lists_unfinished`, `test_backfill_sidecar_with_a_finished_mux_stage_is_published`, `test_backfill_sidecar_rewritten_after_delivery_for_rebuild_is_skipped_and_listed`, `test_backfill_skips_a_newer_rebuild_sidecar_even_when_an_older_ass_sidecar_exists`, `test_backfill_sidecar_with_a_failed_or_refused_stage_is_skipped_and_listed` (repair/signs/mux), `test_backfill_never_publishes_a_fail_marker_episode_with_own_sidecar_or_track`, `test_backfill_skips_and_lists_an_unresolved_queue_sidecar`, and the plan/embedded/publish tests proving skipped rows write nothing and entries are never `reviewed`.
- Criterion 4 (scheduled publisher does not run backfill): unchanged `test_publish_backfill_apply_publishes_own_candidates_never_reviewed_and_scheduled_does_not`; `tools/publish_subtitles.sh` has no backfill behavior without `--backfill`.
- Tasked file: `PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" python -m pytest -q tests/test_export_subtitles.py` → exit 0, all dots; `--collect-only -q` reports 155 tests (149 before round 3's six new parametrised cases).
- Full suite: `PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" python -m pytest -o addopts="" -q` → **exit 0**: `6980 passed, 1 skipped, 2 warnings in 349.27s (0:05:49)`.
- Gate: `git diff --name-only origin/main | PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -` → `procoder gate: 7 clean, 0 unformatted, 0 unchecked, 0 out of scope, 109 hygiene finding(s) (0 blocking)`. Non-blocking infos include C901 complexity and missing test docstrings (two more for the round-3 tests).
- I1: task file has one Result heading and no extra subheading under Result; grep confirms the misspelled proper name is absent from code, docs, changelog and this Result (the only occurrence in `tests/test_export_subtitles.py` is the assertion that the misspelling is absent).

### Escalations

- None. The round-3 changes stay inside `Owns`; no outside-Owns file was changed and nothing was pushed.

## Review
