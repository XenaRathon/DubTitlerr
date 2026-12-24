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

## Result

### What changed

- `tools/export_subtitles.py`: older-text-version stamps (`TRANSCRIBE_VERSION` current) are now eligible when `episode_text_changed_by_review` finds a human verdict that changed an episode line (`correct`, `force`, `accept` of changed wording, or a matching episode removal; rejections and unmatched removals do not qualify). Added `--backfill-list` (read-only `show | episode | why | status` list) and `--backfill` (opt-in export) with helpers `backfill_candidates`, `plan_backfill`, `format_backfill_list`, own-sidecar/track selection; backfilled entries always get `partially_reviewed` or `unreviewed`, never `reviewed`; episodes with any `.dubtitles.done` record, shared-origin downloads, and non-own sidecars are skipped; embedded subtitle tracks whose title is not `Dubtitles` are skipped and listed with status `skipped`.
- `tools/publish_subtitles.sh`: added opt-in `--backfill` argument. With `PUBLISH_APPLY` unset it only prints the backfill list and changes nothing on disk or in git; with `PUBLISH_APPLY=1` it performs the real backfill export/commit/push. The scheduled invocation (no argument) never runs the backfill and retains the normal behavior apart from (1).
- `tests/test_export_subtitles.py`: added 17 tests covering older text versions with text-changing vs non-changing verdicts, removal scoping, transcribe-tier guard, dry-run list output and zero disk/git changes, shared-download/random-sidecar exclusion, foreign-track skip listing, own embedded-track backfill, never-reviewed status, and scheduled vs opt-in publish script behavior; updated the publish test helper to pass script arguments.
- `docs/wiki/Reference.md`, `docs/AGENT-GUIDE.md`, `changelog.d/publish-backfill.md`: documented the older-text-version review rule, the `--backfill` list/apply workflow, status rules, skipped downloaded/foreign subtitles, and that the scheduled unit does not run the backfill.

### Evidence

- Test-first commit: `fd640ca test(export): cover reviewed older text versions and publish backfill` (test-only). Before the implementation, `PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" python -m pytest -q tests/test_export_subtitles.py -k 'older_text_version or episode_text_changed or backfill' --maxfail=20` failed all 17 new tests (missing helpers/CLI flags and an older-text export assertion). Fix commits: `8e78f51`, `387dd93`; docs commit `c7a8136`; branch `feat/publish-backfill`, not pushed.
- Criterion 1 (older version only when human review changed text): `python -m pytest -q tests/test_export_subtitles.py tests/test_render_readme_table.py tests/test_settings_registry_scan.py` → **159 passed**; includes parametrized `correct`/`force`/`accept` publish tests, rejection/other-line/legacy tests, stale transcribe-tier skip, and `plan_export` older-text publication with `partially_reviewed` status.
- Criterion 2 (backfill dry run lists and changes nothing): included tests `test_backfill_candidates_lists_an_own_sidecar_without_a_stamp_and_a_skipped_foreign_track`, `test_backfill_list_main_prints_the_list_and_writes_nothing` (tree snapshot unchanged, no out/manifest created, table columns `show | episode | why | status`), and `test_publish_backfill_dry_run_lists_without_changing_the_checkout_or_git` (checkout/media snapshots unchanged, HEAD unchanged, `git status --porcelain` empty, no global git config write).
- Criterion 3 (real backfill only Dubtiterr-own, never reviewed): included tests `test_backfill_candidates_keeps_downloaded_stamps_and_random_subtitles_skipped`, `test_backfill_candidates_finds_our_own_embedded_track_and_skips_a_track_that_cannot_be_shown_own`, `test_plan_backfill_publishes_only_own_subtitles_and_never_reviewed` (prior `reviewed` entry downgraded; foreign track not written), `test_plan_backfill_exports_an_own_embedded_track_without_a_stamp_and_respects_status`, and `test_publish_backfill_apply_publishes_own_candidates_never_reviewed_and_scheduled_does_not` (real push to bare remote contains manifest status `partially_reviewed`/`unreviewed`, subtitle file, and no `reviewed`).
- Criterion 4 (scheduled publisher does not run backfill): same shell test runs `PUBLISH_APPLY=1` with no `--backfill` and asserts no push/backfill output and remote log remains at the seed commit; `tools/publish_subtitles.sh` only enters backfill mode when `--backfill` is passed.
- Gate: `git diff --name-only origin/main | PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -` → **exit 0**: `procoder gate: 7 clean, 0 unformatted, 0 unchecked, 0 out of scope, 95 hygiene finding(s) (0 blocking)`.
- Full suite: `PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" python -m pytest -q --disable-warnings` → **exit 0** (all tests passed, 100% dots; no failures). `shellcheck tools/publish_subtitles.sh` → exit 0.

### Escalations

- None. (An earlier draft used a `PUBLISH_BACKFILL` env var; `tests/test_settings_registry_scan.py` requires every env read to be registered in `settings_registry.py`, which is outside this task's `Owns`, so the opt-in is a CLI `--backfill` argument on the publish script instead. No outside-Owns files were changed.)
