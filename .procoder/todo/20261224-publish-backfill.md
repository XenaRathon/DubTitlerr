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

### Merge with origin/release/v0.5.0

- What changed: merged `origin/release/v0.5.0` (fetched first) into `feat/publish-backfill` in commit `1e2d4d8b`, keeping both behaviours in the three conflicted files:
  - `docs/AGENT-GUIDE.md`: combined the publish-unit bullets, keeping the backfill/`--backfill` documentation and the release's `:v0.5.0` pin, `partially_reviewed` downgrade rule, `files.ass: null` sidecar-only manifest note.
  - `tools/export_subtitles.py`: unioned the `common` imports (`TRACK_NAME`, `find_video` from release plus `failed_stage`, `is_our_track`, `read_stages`, `DEFAULT_OUTPUT_SUFFIX`, `output_suffix` from backfill), kept `FAIL_SUFFIX`/`VIDEO_EXTS`, and dropped the branch-local `find_video` in favour of the release's `common.find_video` uppercase-extension lookup; removed the release's now-unused `TRACK_NAME` import (`is_our_track` covers the predicate). Both the backfill proofs and uppercase-video handling remain.
  - `tests/test_export_subtitles.py`: kept all backfill/older-text tests and the release's `test_completed_episodes_and_export_episode_handle_an_upper_case_extension`.
- Verification: full suite `PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" python -m pytest -o addopts="" -q --disable-warnings` -> exit 0, `7076 passed, 1 skipped, 3 warnings in 364.17s`; `tests/test_export_subtitles.py` -> `156 passed in 1.02s` after dropping the unused import; `procoder format` clean and `git diff --check` clean on the three conflicted files. Not pushed.
- Escalations: None.

### CI flake fix (test 3.10, 20261225)

- Cause: not a merge resolution and not a Python 3.10 language difference. GitHub check-runs for commit `7a8d5b38` show two `test (3.10)` runs on the same SHA, one failing and one passing. The test calls `decisions.record(...)` (records `at = time.time()`) and then `_redeliver_old_sidecar()` immediately, which writes the same sidecar and records its filesystem mtime; the manual comparison is `at <= delivered_time + 1e-6`. Under Python 3.10.22 locally, 200 repetitions measured `sidecar_mtime - at` at only 8-23 microseconds, and coarse/rounded filesystem mtime on CI can put it below `at`, so the removal verdict's timestamp-only proof (line 2288) flips false. (The isolated test passed 10/10 under 3.10 locally; the server filesystem clock is the variable.)
- Fix in `tests/test_export_subtitles.py` (commit `32c0266f`): `_write_sidecar` gained an optional `mtime` parameter, and `_redeliver_old_sidecar` advances the redelivered sidecar mtime one second past wall-clock now before writing the stamp, so the fixture deterministically simulates delivery after the verdict. The stamp records the matching `sidecar_size`/`sidecar_mtime`; production timestamp rules are unchanged (strict, fail closed).
- Verification: `tests/test_export_subtitles.py` -> `156 passed in 0.95s` under the local Python 3.10.22 venv (`/tmp/py310-backfill`, with pytest/pysubs2/jellyfish) and `156 passed in 1.09s` under Python 3.13; the 18 older-text/review-change tests -> `18 passed in 0.25s` under Python 3.10. `procoder format` clean on the changed file. Not pushed; full suite not re-run for this test-only change.

## Review

cadba93 reviewer @ code-reviewer: PASS, verdict file reviews/20261224-publish-backfill/reviewer-cadba93.json
criteria 4/4 met

1. [N1] `tools/export_subtitles.py:1031` — nit: Nothing tests the exact-equality rule. Mutant: changing 'decisions.key(cleaned) == key' to 'key in decisions.key(cleaned)' passes all 155 export tests. Under that regression, a post-dated verdict whose wording is a fragment ('Spandam') would qualify any episode where the overlapping event merely contains it, which is the round-2 false positive at line scale. Add a case where the overlapping event contains the wording plus other text and expect False. The other mutants are killed: ignoring the overlap fails 4 tests, and dropping the fallback fails 4.
2. [I1] `tools/export_subtitles.py:1027` — info: Residual, acceptable: the overlap test uses conf card times, so after a large retime a NEIGHBOURING delivered event could overlap the card and, only if its text equals the wording exactly, certify it. A mismatch in the other direction (a delivered line split or merged differently from the card) gives False, which fails closed and is not published. Checks: git-ro HEAD = cadba931b656ca5241db5a1a9fbce48a5eb6bd13; criteria hash 0440829f... matches; 974d5a7c is tests first, f153a06a is the fix, 020ca552 is docs, cadba931 is the task file (now with a Review section).

42577d8 reviewer @ code-reviewer: REJECT, verdict file reviews/20261224-publish-backfill/reviewer-42577d8.json
criteria 3/4 met; not met: 1 (My r1 S2 is fixed for its main case. A verdict now qualifies an older-text episode only when its `at` is no later than the delivered file's recorded time (sidecar_mtime for a sidecar stamp, mtime for mux), or when its wording appears in the delivered sidecar text (_verdict_applies, tools/export_subtitles.py:984-1005). Removals use the timestamp only. A .dubtitles.fail episode is never exported (completed_episodes and export_episode). But the wording fallback searches the whole delivered file, so a later verdict whose wording appears on any other line still qualifies (S1).)

1. [S1] `tools/export_subtitles.py:971` — should-fix: _delivered_contains_wording checks whether the folded wording is a substring of the WHOLE delivered sidecar, not of the line the verdict names. A verdict recorded after delivery therefore still qualifies an older-text episode whenever its wording occurs anywhere in the file. That is the round-1 S2 case again, and it is the common case for name corrections, because names recur through an episode. Concrete case: E05 was delivered at TEXT_VERSION 11. Its line 'I saw spondum' was never corrected, but 'Spandam' appears correctly on another line. On Dec 20 a show-wide verdict corrects 'spondum' to 'Spandam'. Its `at` is later than E05's sidecar_mtime, so the time rule refuses, but 'spandam' is a substring of E05's sidecar, so E05 is published as partially_reviewed with unchanged text. Probe on a git-archive copy: an old-text episode whose sidecar has a Dialogue 'Yes' on the second card, plus an accept verdict 'Hello world' -> 'Yes' with at = now+1h. episode_text_changed_by_review returns True, although the 'Hello world' line was delivered unchanged. Verdicts without `at` (legacy) rely on this fallback alone. Fix: match the wording on the delivered event whose time range overlaps the card the verdict names (parse the ASS or SRT events by start and end), or drop the fallback and treat a later or undated verdict as unproven. Tests relying on the current fallback: test_episode_text_changed_by_review_only_counts_verdicts_that_change_a_line and test_an_older_text_version_is_published_when_the_delivered_sidecar_carries_the_human_wording. Add a case where the wording appears only on another line.
2. [I1] `.procoder/todo/20261224-publish-backfill.md:42` — info: Checks: git-ro HEAD = 42577d834af6e0c815c8248b4d3666fdb5eed699; criteria hash 0440829f... matches. Commits: c0d84b01 and 50d5f658 tests first, 4f0da158 fix, 6f36576f docs, 549ef725 test cleanup, 42577d83 task file. The Result's subheading is now '### Verification', so the Evidence-like heading I flagged in round 1 is gone. Mutant: replacing the wording fallback with False fails exactly the 2 tests named in S1, and nothing else depends on it.

3f99e17 critic @ critic: PASS, verdict file reviews/20261224-publish-backfill/critic-3f99e17.json
criteria 4/4 met
prior findings: reviewer-52805d4/S1 fixed, reviewer-52805d4/S2 fixed, reviewer-52805d4/N1 fixed, reviewer-52805d4/I1 fixed, reviewer-42577d8/S1 fixed, reviewer-42577d8/I1 confirmed, reviewer-cadba93/N1 confirmed, reviewer-cadba93/I1 confirmed

1. [N1] `tools/export_subtitles.py:1116` — nit: The backfill dry run writes empty directories when OUTPUT_ROOT is set. unresolved.path_for (unresolved.py:128) returns out_for(...), which calls os.makedirs whenever OUTPUT_ROOT is set and the path is under MEDIA_ROOT. --backfill-list reaches it through _backfill_status -> episode_verdict_count -> unresolved.items (line 880) for every embedded-track candidate and through unresolved.pending (line 1248) for sidecar candidates. Probe at 3f99e17 with OUTPUT_ROOT and MEDIA_ROOT under a temp dir: --backfill-list on an unstamped episode with an own embedded Dubtitles track returned 0 and created outroot, outroot/One Pace and outroot/One Pace/Season 31. With the default OUTPUT_ROOT empty nothing is created and both dry-run tests pass, so this is limited to the optional OUTPUT_ROOT configuration; the fix is to read the queue through a non-creating path (out_path) in the list path.
2. [I1] `tools/export_subtitles.py:1029` — info: Checks at 3f99e17: git-ro rev-parse HEAD = 3f99e17b9264aab44007d7fa8e48c26d742de95c, matches the brief; close-gate --criteria-hash prints 0440829f...; reviewer verdict is for cadba93 and cadba93..3f99e17 changes only the task file. Focused pytest on a git-archive copy at 3f99e17: tests/test_export_subtitles.py, test_deploy_publish_unit.py, test_render_readme_table.py and test_decisions.py give 216 passed. Mutant check for reviewer N1 reproduced: replacing 'decisions.key(cleaned) == key' with 'key in decisions.key(cleaned)' at line 1029 leaves all 155 export tests passing. Not rerun by the critic: the full suite, procoder check, CodeQL, web tests.
