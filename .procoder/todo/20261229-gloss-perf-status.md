# fix: rejected names, publisher and acquire speed, status labels

Status: closed 2026-12-29
Created: 2026-12-29
Type: code
Assigned: coder (dubtitlerr-coder5), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: glossary_acquire.py, tools/export_subtitles.py, tools/publish_subtitles.sh, the status page labelling code, tests/
Review: full
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-batchg, branch fix/gloss-perf-status. Fix GitHub issues #385, #392, #390 and #401 (read each with gh issue view). Do not edit glossary.py, decisions.py, review_server.py, mux.py, repair.py or web/: other open branches change them. Each bug fix lands with a test that fails without it; performance fixes report a before/after timing on a small input.

## Acceptance criteria

- [x] The four issues are fixed with tests.
- [x] `procoder check` has no blocking finding.

## Evidence

<!-- close-gate:begin sha256=cbb2e5c88d3c222e5f357ff1ea7ec147f46f19d3d6164c1ab3409982cc7582f1 -->

Head: a4703409624910aaa4b85d3b2b1ff085940a9f60
Criteria sha256: fc5471caa553e13b075904bbf16d461c09dab1633fa9ae352643491259a862a4

- reviewer: dubtitlerr-reviewer; review_sha a4703409624910aaa4b85d3b2b1ff085940a9f60; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261229-gloss-perf-status/reviewer-a470340.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info
- critic: dubtitlerr-critic; review_sha a4703409624910aaa4b85d3b2b1ff085940a9f60; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261229-gloss-perf-status/critic-a470340.json; findings: 0 blocker, 0 should-fix, 0 nit, 2 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52575176748/job/162677379121 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52575176748/job/162677379705 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52575176748/job/162677379530 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/162677783801                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52575180298/job/162677382209 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52575180298/job/162677382269 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52575180298/job/162677381817 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52575180298/job/162677383017 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52575180298/job/162677382433 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52575180298/job/162677382223 |

<!-- close-gate:end -->

## Result

**Outcome:** all four issues are fixed and tested on this branch. #390 and #401 are this branch's own changes. #385 and most of #392 had meanwhile landed on `main` through PR #435 (`dbd352b0`, `98aad5d5`), merged in here from `origin/main` at `1e2d7b12` (`5e7345bb`, no conflicts). #392 still had a lines x terms cost there, fixed here. The critic's C1 on `d497653d` is fixed in `297af283`.

### What changed

- `glossary_acquire.py`: `context_lines` counts the unfilled terms. The merged code rescanned every filled term after each line, so one rare term late in the list brought back the lines x terms cost (#392).
- `tools/export_subtitles.py`: `completed_episodes` walks only the show's own folder (#390).
- `review_status.py`: under a `MERGE_ROOTS` entry the show is the first folder, and a flat episode has an empty season (#401). The episode path is normalised as the roots are, so a root written with `//` or `/./` still matches (critic C1).
- `tests/test_export_subtitles.py`, `tests/test_review_status.py`: tests for both.
- `tests/test_glossary_acquire.py`: a test for that case, which failed before the fix (1.8 s against a 0.7 s limit). The merged timing test now uses rare terms: as merged it failed on the old code by only 3.9 s against a 3.0 s limit; it now fails at 16.9 s and passes in 0.16 s.
- `changelog.d/publish-walk-status-label.md`: two Fixed entries (outside `Owns:`; the agent guide requires a fragment). #385 and #392 have theirs in `changelog.d/glossary-tools.md`.

### Verification

- **#385 and #392 fail without PR #435:** in a copy of the merged tree with `glossary_acquire.py`, `mine_glossary.py` and `review_glossary.py` taken from `999e58e6` (just before that fix), the tests below fail, on behaviour assertions. They pass on the branch.
  - #385: a rejected term was flagged again (`test_acquire_tier_b_skips_a_rejected_settled_term`), another producer's flag was replaced (`..._does_not_replace_another_producers_flag`), and a deleted name was mined again (`test_a_name_deleted_on_the_glossary_page_is_not_re_mined`).
  - #392: `test_context_lines_scales_with_lines_plus_terms`.
- **#392 timing**, `context_lines` on 20,000 synthetic lines, before PR #435 and now: 100 terms 0.072 s and 0.012 s; 1,000 terms 1.217 s and 0.027 s; 4,000 terms 12.669 s and 0.082 s. Both returned the same number of context lines.
- **#392 late rare term**, 3,999 terms that fill and one that never occurs: 2.149 s on the merged code, 0.070 s now.
- **Same output:** on 3,000 random inputs (apostrophes, hyphens, multiple words, prefixes, limits 0 to 4) `context_lines` returned exactly what the original one-regex-per-term loop returns.
- **#390:** `test_completed_episodes_visits_only_the_shows_own_folder` failed before the fix. Synthetic library of 100 shows, one call per show: 0.217 s and 30100 directory visits before, 0.003 s and 300 after (measured before the merge; the merge does not touch this file).
- **#401:** the flat-episode, longest-root and loose-film tests failed before the fix.
- **Critic C1:** `test_status_label_with_an_unnormalised_library_root` (trailing `//`, trailing `/./`, interior `//`; stems from a real `os.walk`; one nested and one flat episode) failed in all three cases without the `normpath` line and passes with it.
- **Suite** on the final code: `PYTEST_XDIST_AUTO_NUM_WORKERS=8 .venv/bin/python -m pytest -n 8`: 7793 passed, 1 skipped, 15 warnings.
- **Gate:** `procoder check --paths-from` over the 7 code, test and changelog files that differ from `origin/main`: exit 0, 7 clean, 0 unformatted, 0 unchecked, 277 hygiene findings, 0 blocking. That run had a logging wrapper around `.venv/bin/pytest` on `PATH`; it ran `pytest -q . tests tools`, which exited 0. The unwrapped pass is the commit hook on `297af283`.
- **Not merged:** `origin/main` commits newer than `1e2d7b12`, PR #434 among them, are not in this branch and were not tested here. `git merge-tree` against `origin/main` at `3002d692` reports no conflict.

### Behaviour notes

- **Deeper layouts (#401):** for `<root>/<category>/<Show>/<Season>/<episode>` the status page names the category as the show, as the issue proposes. The documented `MERGE_ROOTS` values point at the folder that holds the shows (`compose.yaml:46`, `.env.example:23-24`, `docs/wiki/Your-First-Show.md:113`).
- **Root `.` (#401):** with `MERGE_ROOTS=.`, a flat episode gets the two-folders-above label. No documented setup uses it.
- **Nested shows (#390):** `--show X` no longer finds a folder `X` nested below another top-level folder. The publish script lists only top-level folders.
- **Episode reads (#392):** an `--apply` run now reads episode texts twice (harvest, then one shared read for context), not once per context call.

### Escalations

- **Outside `Owns:`, seen in the full run:** `tests/test_repair_transport_retry.py:267` raises `IndexError` in its server thread and pytest reports it as a warning.
- **This seat's `gh` login is rejected** (HTTP 401); the issues were read from the public API.
- **Gate test step not reliably green here:** three earlier `procoder check` runs on 2026-12-29 reported `python tests: FAILED (0 passed, 0 failed)` without naming a test: two without `.venv` on `PATH` (system `pytest`) and one with it. That one's message, `IndexError: list index out of range`, is the `test_repair_transport_retry.py:267` thread warning above, which also appears in passing runs, so it does not identify the failure. A fourth failed run was caused by my own wrapper merging stderr into stdout and is not counted. Later runs passed, as did three direct runs of `.venv/bin/pytest -q . tests tools`. Cause **unverified**; a flaky test under load is possible.
