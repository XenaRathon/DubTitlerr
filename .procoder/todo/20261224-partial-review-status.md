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

Published manifest entries now mark an episode `"partially_reviewed"` whenever the episode contains a line a human has judged, whether queued, settled before queueing, or never opened. Nothing writes `"reviewed"`, prior `reviewed` downgrades on recompute, and the README counts only exact known statuses (`reviewed`, `partially_reviewed`). Round 2 fixes the critic's S1 and N1/N2 findings.

1. **What changed.**
   - Merged `origin/main` first (`6fe2675`); the branch no longer drags the old publisher-gaps diff.
   - `tools/export_subtitles.py`: `episode_verdict_count` now applies show-wide verdicts by ORIGINAL line text through `decisions.for_orig` across both the episode's `conf.json` cards and queued lines, so a settled unqueued line and an episode never opened both count; episode-scoped removals still count only for the episode they name. Added `_episode_card_texts` and `_load_decision_store`: an existing unreadable/corrupt decision store still falls back to `{}` but now logs a stderr warning naming the file instead of silently publishing every episode as unreviewed. Updated the module docstring.
   - `tools/render_readme_table.py`: `reviewed` counts only exact `"reviewed"`; unknown values (`Reviewed`, `complete`, `partially-reviewed`, etc.) count as unreviewed, while exact `partially_reviewed` remains separate.
   - `changelog.d/partial-review-status.md`: describes the any-judged-line rule, exact README statuses and unreadable-store warning.
   - Test-first commits: `6979f9c` (judged-card count, case/whitespace queue matching, removal scoping, README unknown-status test), `b56c7da` (unreadable decision store warning). Fix commit: `2fa2821`. Not pushed.

2. **Evidence.**
   - Test-first failures before implementation: `6979f9c` tests gave 3 failed/2 passed (`episode_verdict_count` returned 0 where the judged card/different proposal should count 1; README rendered `4 of 6 reviewed` instead of `1 of 6 reviewed, 1 of 6 partially reviewed`). `b56c7da` failed with empty stderr before the warning existed.
   - Module tests after the fix: `PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" python -m pytest --disable-warnings --tb=short tests/test_export_subtitles.py tests/test_render_readme_table.py tests/test_review_status.py` -> `152 passed in 0.80s`.
   - Full suite after merge and fix: `python -m pytest --disable-warnings --tb=short` -> `6942 passed, 1 skipped, 4 warnings in 338.04s (0:05:38)`.
   - Gate after formatting the task file: `git diff --name-only origin/main | PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -` -> exit 0, `7 clean, 0 unformatted, 0 unchecked, 0 out of scope, 100 hygiene finding(s) (0 blocking)`.
   - Commits on `fix/partial-review-status`: `6fe2675` merge origin/main, `6979f9c` tests, `b56c7da` warning test, `2fa2821` fix.

3. **Escalations.**
   - Other branch `feat/subtitle-download` (not present on this base): `subtitle_download.py` `STATUSES` and its web types/UI/tests still need to accept/display `partially_reviewed` before this merges with that branch.
   - Out-of-scope critic I1 notes remain for the lead: the public subtitles README prose outside the table markers and dubtitlerr.com hard-coded `status: unreviewed` copy still say every episode is unreviewed; the publish service still does not set `OUTPUT_ROOT`.

## Review

057bd6f reviewer @ reviewer: PASS, verdict file reviews/20261224-partial-review-status/reviewer-057bd6f.json
criteria 2/2 met

1. [N1] `tools/export_subtitles.py:780` — nit: If a library caller invokes plan_export(..., store=None) against an existing manifest entry whose status is 'reviewed', the unchanged fast path skips recompute and keeps 'reviewed'. CLI main() always passes store=decisions.load(...) (a dict), so this does not affect CLI runs.
2. [N2] `tools/render_readme_table.py:75` — nit: The mixed branch when both reviewed > 0 and partially > 0 ('{reviewed} of {total} reviewed, {partially} of {total} partially reviewed') has no direct unit test, though the branch logic is straightforward.
3. [I1] `tools/export_subtitles.py:812` — info: Retained entries (episodes missing from the current run whose published files still exist) keep prior verbatim, so a retained entry with legacy status 'reviewed' stays until re-exported or removed; main() prints the reviewed count only when non-zero. Checked git-ro grep across *.py, *.ts, *.svelte, *.astro: no other code keys on manifest status 'reviewed'/'unreviewed'/'partially_reviewed' on this base (glossary_acquire.py:1693 is unrelated). Note the cross-branch follow-up for feat/subtitle-download (subtitle_download.py, web/src/types.ts, web/src/App.svelte, browser test/fixture).
4. [I2] `tests/test_export_subtitles.py:1780` — info: Checks: git-ro HEAD equals 057bd6ffc4eebe53c2d636a4b8865366ac027af3; criteria_sha256 matches cebc14fb...; git-ro status clean before render. Commit structure: 56af9ce test-only, 4613882 fix (export_subtitles.py, render_readme_table.py, changelog), 28da56a wiki, eda4d34 origin/main merge, 057bd6f docs. Note branch is stacked on fix/publisher-gaps (52e623f, already merge-checked PASS), explaining the publisher-gaps files in origin/main...HEAD. Tests with venv python3 on PATH: test_export_subtitles.py, test_render_readme_table.py, test_review_status.py -> 147 passed in 1.71s (without venv python3 on PATH, test_cli_renders_with_explicit_date fails importing pysubs2). Red-check on a600328: 4 failed, 1 passed (test_a_prior_reviewed_status_is_downgraded_on_recompute already passed pre-fix without a verdict). Mutants killed: drop_recompute (2 failed), drop_partial_readme (1 failed). Full suite and procoder check were not re-run in this review.
