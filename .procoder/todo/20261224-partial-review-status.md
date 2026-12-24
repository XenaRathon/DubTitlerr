# fix(export): review status is "partially reviewed", never complete yet

Status: closed 2026-12-24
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

- [x] An episode with any human verdict publishes as partially reviewed; none publishes as reviewed.
- [x] The README table and download list show and accept the new status.

## Evidence

<!-- close-gate:begin sha256=cb2e6b7cce5ae462199cb4493ee70fac470f23dfa7e90e86c340cc22e376e319 -->

Head: f2846eea31e43375376cc518be1c21a8e2a6f2d1
Criteria sha256: cebc14fb3a5f4dbbe7ab10df529b3b63d145fe9f690eeca789591c501d6dd993

- reviewer: code-coder2 (acting reviewer); review_sha 28f29092b0c9c81caa59eff9a9536860cc1835cf; verdict PASS; file /home/xena/work/code/.team/reviews/20261224-partial-review-status/reviewer-28f2909.json; findings: 0 blocker, 0 should-fix, 1 nit, 0 info
- critic: critic; review_sha 28f29092b0c9c81caa59eff9a9536860cc1835cf; verdict PASS; file /home/xena/work/code/.team/reviews/20261224-partial-review-status/critic-28f2909.json; findings: 0 blocker, 0 should-fix, 1 nit, 2 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51666707071/job/159708833166 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51666707071/job/159708833618 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51666707071/job/159708833566 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/159709103820                         |
| docs-drift                      | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51666710393/job/159708838326 |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51666710322/job/159708838493 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51666710322/job/159708838547 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51666710322/job/159708838077 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51666710322/job/159708838507 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51666710322/job/159708838465 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51666710322/job/159708838449 |

<!-- close-gate:end -->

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

28f2909 reviewer @ code-coder2 (acting reviewer): PASS, verdict file reviews/20261224-partial-review-status/reviewer-28f2909.json
criteria 2/2 met

1. [N1] `tools/export_subtitles.py:729` — nit: _load_decision_store only validates that the store's top level is a JSON object, so a structurally corrupt store such as {"decisions": ["not-a-dict"]} is returned without warning; episode_verdict_count then calls decisions.for_orig, whose list comprehension calls e.get('orig') on the string and raises AttributeError, aborting the whole export. Before this change the old exporter skipped non-dict decision entries with isinstance(entry, dict), so this is a small robustness regression for malformed stores. Guard non-dict entries or validate the decisions/removals lists in _load_decision_store and fall back with the warning.

28f2909 reviewer @ code-coder2 (acting reviewer): PASS, verdict file reviews/20261224-partial-review-status/reviewer-28f2909.json
criteria 2/2 met

1. [N1] `tools/export_subtitles.py:729` — nit: _load_decision_store only validates that the store's top level is a JSON object, so a structurally corrupt store such as {"decisions": ["not-a-dict"]} is returned without warning; episode_verdict_count then calls decisions.for_orig, whose list comprehension calls e.get('orig') on the string and raises AttributeError, aborting the whole export. Before this change the old exporter skipped non-dict decision entries with isinstance(entry, dict), so this is a small robustness regression for malformed stores. Guard non-dict entries or validate the decisions/removals lists in _load_decision_store and fall back with the warning.

28f2909 critic @ critic: PASS, verdict file reviews/20261224-partial-review-status/critic-28f2909.json
criteria 2/2 met
prior findings: reviewer-28f2909/N1 confirmed, critic-057bd6f/S1 fixed, critic-057bd6f/N1 fixed, critic-057bd6f/N2 fixed, critic-057bd6f/I1 confirmed

1. [N1] `tools/export_subtitles.py:699` — nit: Two new paths have no test. (1) Replacing out_path(stem + CONF_SUFFIX) with the bare path in _episode_card_texts passes all 152 module tests. An install with OUTPUT_ROOT set would then miss every card and fall back to queue-only counting, which is the round-1 bug. A probe with OUTPUT_ROOT set shows the current code counts correctly (1). (2) Disabling the 'not a JSON object' warning branch in _load_decision_store also passes all tests; only the parse-error branch is tested.
2. [I1] `tools/export_subtitles.py:729` — info: The 'any judged line' rule is the S1 fix I offered, and it now applies to whole episodes, so the lead and the user should see what it means in practice. (1) One verdict on a common short line marks every episode that contains it. Probe: record 'Yeah.' -> 'Yeah!' as reject, and three episodes that each contain 'yeah.' all count 1 and publish as partially_reviewed. (2) A verdict counts even when it was given against a different proposal, so the repair actually shipped in this episode may be unreviewed. The new test codifies this ('judging the line counts even against a different proposal'). Both follow for_orig's documented meaning ('has a human ruled on this line at all') and the task's 'at least one human verdict applying to it'. Never 'reviewed' still holds. If 'partially reviewed' should mean more than that, the user would have to set a stricter rule, such as a minimum count or verdicts given in this episode only.
3. [I2] `` — info: Checks: git-ro HEAD = 28f29092b0c9c81caa59eff9a9536860cc1835cf; the criteria hash matches. Non-merge diff reviewed (6fe2675..28f2909: tools, tests, changelog). Mutants killed: warning removed (1 failed), old README rule (1). Surviving mutants: see N1. Full suite on a git-archive copy: 6942 passed, 1 skipped, 2 warnings in 377.95s. Reviewer N1 confirmed, and it stays a nit. Probe: main() on a store of {"decisions": ["x"]} raises AttributeError, and null or dict values raise as well. But publish_subtitles.sh:64-72 catches a failed export, logs "publish: FAILED for <show>" and goes on to the next show, so the failure is loud and never publishes a wrong status. decisions.lookup raises on the same store, so generation is already broken by it. Prior critic findings: S1, N1 and N2 fixed. I1's outside-Owns items are still recorded in Result for the lead (subtitles README prose, dubtitlerr.com copy, OUTPUT_ROOT on the publish service). Probes ran in mktemp -d copies; nothing deleted; no network. The checkout's uncommitted task-file change is not mine and was left alone.
