# fix(export): review status is "partially reviewed", never complete yet

Status: open
Created: 2026-12-24
Type: code
Review: full
Route: none
Story: follow-up to #258 (sprint 017)
Assigned: coder4 (code-coder4)
Reason: user decision 2026-12-24.
Owns: tools/export_subtitles.py, tools/render_readme_table.py, subtitle_download.py if present, tests/, docs/wiki (one line), changelog.d/, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-partial, branch `fix/partial-review-status`
User decision (2026-12-23): fix rounds after rejections are pre-approved.

## Description

Read `~/work/code/.team/roles/coder.md`, `AGENTS.md`. User: episodes must NOT be marked complete, because unflagged lines may still need fixes; an episode with her review verdicts is "partially reviewed". Full "reviewed" criteria come later, once lines can be manually marked as needing a repair verdict. So: the manifest status the publisher writes is "partially_reviewed" when the episode has at least one human verdict applying to it, else "unreviewed"; nothing writes "reviewed" now (an existing "reviewed" value is downgraded on recompute, and verdict counting is per episode, not only all-lines-done). The README table and any consumer of the status (subtitle download's accepted statuses, if on this base: branch feat/subtitle-download adds STATUSES) must accept and display it; note in Result anything that lands on another branch.

Test first. Gate: module tests, full suite once, `git diff --name-only origin/main | PATH=<venv>:$PATH procoder check --paths-from -` (venv /home/xena/work/code/DubTitlerr/.venv). One `## Result` heading, leave the evidence section empty, Conventional Commits, no AI trailers, don't push. Then `echo done > /home/xena/work/code/.team/notes/partial-status.done`.

## Acceptance criteria

- [ ] An episode with any human verdict publishes as partially reviewed; none publishes as reviewed.
- [ ] The README table and download list show and accept the new status.

## Evidence

## Result

Published manifest entries now say `"partially_reviewed"` when at least one stored human verdict applies to a line queued for that episode, and `"unreviewed"` when none does. Nothing writes `"reviewed"`, and a prior `"reviewed"` value is downgraded on recompute. The README table counts and displays partially reviewed episodes separately instead of promoting them to reviewed.

### What changed

- `tools/export_subtitles.py`: added `episode_verdict_count(stem, store)` as the single rule for "a verdict applies to this episode". A show-wide text-pair decision counts when it matches one of the episode's queued `original_text`/`proposed_text` pairs, so one verdict marks every episode holding that line; an episode-scoped removal counts only for its own episode. `plan_export` writes `partially_reviewed`/`unreviewed` and recomputes both new and unchanged entries, downgrading a prior `reviewed`. CLI help and summary counts updated.
- `tools/render_readme_table.py`: counts `partially_reviewed` separately from complete `reviewed` and renders e.g. `2 of 5 partially reviewed` (or both counts when mixed).
- `changelog.d/partial-review-status.md`: fixed note plus contract change for the new status value.
- `docs/wiki/Home.md:145`: subtitles description now says unreviewed or partially reviewed machine output.
- Tests: `tests/test_export_subtitles.py` covers the counting rule (show-wide pair across episodes, episode-scoped removal, non-matching pair), two queued lines both decided staying partially reviewed, prior `reviewed` downgrade on recompute, and unchanged recompute to `partially_reviewed`; `tests/test_render_readme_table.py` covers partial display and that it is not called reviewed.

### Evidence

- Test-first failing run before implementation: 4 failed, 1 passed (`test_an_unchanged_episode_recomputes_review_status_without_re_extracting` got `reviewed`; `test_episode_verdict_count_counts_show_wide_pairs_and_episode_removals` `AttributeError`; `test_an_episode_with_every_queued_line_decided_is_still_partially_reviewed` got `reviewed`; `test_partially_reviewed_status_is_displayed_as_partial_not_reviewed` missing partial wording). The prior-`reviewed`-downgrade test already passed pre-fix because old recompute returned `unreviewed` without a verdict.
- Module tests after merge: `PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" python -m pytest tests/test_export_subtitles.py tests/test_render_readme_table.py tests/test_review_status.py` -> `147 passed in 1.50s`.
- Full suite after merge: `PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" python -m pytest --disable-warnings --tb=short` -> `6900 passed, 1 skipped, 2 warnings in 348.62s (0:05:48)`.
- Gate: `git diff --name-only origin/main | PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -` -> `procoder gate: 9 clean, 1 unformatted, 0 unchecked, 0 out of scope, 92 hygiene finding(s) (0 blocking)`, exit 1 solely because of the out-of-scope unformatted `.procoder/todo/20261224-publisher-gaps.md` (see Escalations); all 9 owned/changed paths are clean.
- Commits on `fix/partial-review-status` (not pushed): `56af9ce` tests, `4613882` fix, `28da56a` wiki docs, `eda4d34` merge of `origin/main`.

### Escalations

- Out-of-scope branch debt: `fix/partial-review-status` carries prior `fix/publisher-gaps` commits (`52e623f`, `d60758a`, `538c7c8`), so `git diff --name-only origin/main` includes `docs/wiki/Reference.md`, `changelog.d/publisher-gaps.md`, `.procoder/todo/20261224-publisher-gaps.md` and the publisher-gaps test/code changes. That pre-existing `.procoder/todo/20261224-publisher-gaps.md` is the one unformatted path making the gate exit 1. It is outside `Owns:` so I left it untouched; format it or base the task branch on `origin/main` without those commits.
- Other branch `feat/subtitle-download` (not on this base, so untouched): its consumer must accept and display `partially_reviewed`: `subtitle_download.py:69` `STATUSES = ("reviewed", "unreviewed")` currently rejects such manifest entries at `~:402`; `web/src/types.ts:64,96` status unions, `web/src/App.svelte:1009` reviewed/warn tone and status display, and `web/tests/browser/subtitle-download.spec.ts` / `web/tests/fixture_server.py` need the new status too.

## Review

057bd6f reviewer @ reviewer: PASS, verdict file reviews/20261224-partial-review-status/reviewer-057bd6f.json
criteria 2/2 met
1. [N1] `tools/export_subtitles.py:780` — nit: If a library caller invokes plan_export(..., store=None) against an existing manifest entry whose status is 'reviewed', the unchanged fast path skips recompute and keeps 'reviewed'. CLI main() always passes store=decisions.load(...) (a dict), so this does not affect CLI runs.
2. [N2] `tools/render_readme_table.py:75` — nit: The mixed branch when both reviewed > 0 and partially > 0 ('{reviewed} of {total} reviewed, {partially} of {total} partially reviewed') has no direct unit test, though the branch logic is straightforward.
3. [I1] `tools/export_subtitles.py:812` — info: Retained entries (episodes missing from the current run whose published files still exist) keep prior verbatim, so a retained entry with legacy status 'reviewed' stays until re-exported or removed; main() prints the reviewed count only when non-zero. Checked git-ro grep across *.py, *.ts, *.svelte, *.astro: no other code keys on manifest status 'reviewed'/'unreviewed'/'partially_reviewed' on this base (glossary_acquire.py:1693 is unrelated). Note the cross-branch follow-up for feat/subtitle-download (subtitle_download.py, web/src/types.ts, web/src/App.svelte, browser test/fixture).
4. [I2] `tests/test_export_subtitles.py:1780` — info: Checks: git-ro HEAD equals 057bd6ffc4eebe53c2d636a4b8865366ac027af3; criteria_sha256 matches cebc14fb...; git-ro status clean before render. Commit structure: 56af9ce test-only, 4613882 fix (export_subtitles.py, render_readme_table.py, changelog), 28da56a wiki, eda4d34 origin/main merge, 057bd6f docs. Note branch is stacked on fix/publisher-gaps (52e623f, already merge-checked PASS), explaining the publisher-gaps files in origin/main...HEAD. Tests with venv python3 on PATH: test_export_subtitles.py, test_render_readme_table.py, test_review_status.py -> 147 passed in 1.71s (without venv python3 on PATH, test_cli_renders_with_explicit_date fails importing pysubs2). Red-check on a600328: 4 failed, 1 passed (test_a_prior_reviewed_status_is_downgraded_on_recompute already passed pre-fix without a verdict). Mutants killed: drop_recompute (2 failed), drop_partial_readme (1 failed). Full suite and procoder check were not re-run in this review.
