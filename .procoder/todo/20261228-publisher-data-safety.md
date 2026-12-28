# fix(publisher): a failed or blind export must never damage the published repository

Status: open
Created: 2026-12-28
Type: code
Review: full
Route: none
Assigned: coder (dubtitlerr-coder), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Reason: two critical audit findings, confirmed by two further model families.
Owns: tools/export_subtitles.py, tools/publish_subtitles.sh, tests/, docs/, changelog.d/, this file (Result only)
Checkout: /home/xena/work/dubtitlerr/DubTitlerr-publisher (worktree, branch `fix/publisher-data-safety`, from origin/main)

## Description

Read the repo AGENTS.md first. Audit items 3 and 4, with the verifiers' additions: rows 3 and 4 in `/home/xena/work/dubtitlerr/.team/notes/audit-20261228.md`, their verdicts in `audit-verify-reviewer.md` (and item D) and `audit-verify-critic.md`.

1. A show whose export failed must not be published: per-episode errors become skips, a file is never replaced without the manifest matching it, and the publish script does not stage a failed show.
2. A missing or unreadable decision store must not relabel anything; review status is recomputed only from a store that loaded, a `reviewed` entry is never lowered, and the warning is visible in the publish log on successful runs too.

Tests first, with invented data. Do not run the publisher against the real subtitles repository. Before finishing, run `procoder format` on this task file via a temp file, confirm `procoder check` shows 0 unformatted, and commit.

## Acceptance criteria

- [ ] A failing episode leaves published files and manifest consistent, and a failed show is not committed, with tests.
- [ ] A missing, corrupt or unreadable store downgrades nothing and the warning reaches the publish log, with tests; a `reviewed` entry is never lowered.
- [ ] `procoder check` and the Python suite pass.

## Evidence

## Result

Outcome: both publisher data-safety criteria are implemented and verified; gate and suite pass.

### What changed

- `tools/export_subtitles.py` — per-episode errors become skips; published files are snapshotted and rolled back on a failed replace or manifest write; the manifest is persisted after every episode lands; a missing/unreadable/corrupt decision store returns `None` with a warning instead of `{}`, status is recomputed only from a loaded store, and `reviewed` is never lowered.
- `tools/publish_subtitles.sh` — records failed shows, excludes their `subtitles/<show>` and `manifest/<show>.json` paths from staging, exits non-zero when any show failed while still publishing good shows, and prints warning lines from successful exports to the publish log.
- `tests/test_export_subtitles.py` — added invented-data tests for missing/corrupt/unreadable stores, `reviewed` stickiness, warning visibility in the publish log, failing-episode skip with manifest/file consistency, manifest-write rollback, partial file-replace rollback, and a failed show not being staged; updated existing publisher tests to the new safe behaviour.
- `docs/AGENT-GUIDE.md` — documented the revised publisher status and failure semantics.
- `changelog.d/publisher-data-safety.md` — added the changelog fragment.
- `.procoder/todo/20261228-publisher-data-safety.md` — this Result.

### Evidence

- Criterion 1 (failing episode consistent, failed show not committed): `.venv/bin/python -m pytest tests/test_export_subtitles.py -o addopts="" -q --disable-warnings` → `129 passed in 1.46s` (exit 0), covering `test_main_a_failing_episode_is_skipped_and_published_files_stay_consistent`, `test_main_a_manifest_write_failure_restores_published_files_and_manifest`, `test_export_episode_restores_the_first_file_when_the_second_replace_fails`, `test_publish_does_not_stage_a_failed_show`, and `test_publish_sweeps_temp_files_left_by_a_killed_export_before_staging`.
- Criterion 2 (store downgrades nothing, warning visible, `reviewed` never lowered): same run covers `test_main_a_missing_decision_store_keeps_published_status_and_warns`, `test_main_a_corrupt_decision_store_keeps_published_status_and_warns`, `test_load_decision_store_treats_an_unreadable_file_as_not_loaded`, `test_a_prior_reviewed_status_is_never_downgraded_on_recompute`, and `test_publish_log_surfaces_warnings_on_a_successful_show`.
- Criterion 3 (gate and suite): `.venv/bin/python -m pytest -o addopts="" -q --disable-warnings` → `7510 passed, 1 skipped, 6 warnings in 87.49s` (exit 0). `PATH="$PWD/.venv/bin:$PATH" procoder test` → `ok python pass` (exit 0). `PATH="$PWD/.venv/bin:$PATH" procoder check` → `procoder gate: 6 clean, 0 unformatted, 0 unchecked, 0 out of scope, 124 hygiene finding(s) (0 blocking)` (exit 0). Task file formatted through a temp file with `procoder format`; re-running `procoder check` after formatting still reports `0 unformatted`.

### Escalations

- None. Environment note: plain `procoder check` in this shell resolves `/usr/bin/python3` (3.14, without `pysubs2`) and fails three pre-existing tests; running with the repository `.venv` first on `PATH` makes the gate and suite pass.
