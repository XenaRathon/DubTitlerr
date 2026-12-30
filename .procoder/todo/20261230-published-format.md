# fix(export): parse published subtitles with an explicit format

Status: closed 2026-12-30
Created: 2026-12-30
Type: code
Assigned: coder (dubtitlerr-coder5), reviewer: (dubtitlerr-reviewer)
Owns: tools/export_subtitles.py, tests/, changelog.d/
Review: single
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-b475, branch fix/published-format. GitHub issue 476: tools/export_subtitles._published_cards autodetects the format; pass format_ explicitly according to which text it was given.

## Acceptance criteria

- [x] A published .srt with a style-header line parses as srt, and an .ass parses as ass; tests fail without the fix.
- [x] `procoder check` has no blocking finding.

## Evidence

<!-- close-gate:begin sha256=cdf0955c4315de0ada38c4ec74abdf8e8a46b24d25a2c223296dd0d634eb1fe9 -->

Head: 6e08bc9ae38d49f34595a6dfd2ccb54460ef9043
Criteria sha256: 3ce93ad0aa48672e5a42a737165a236008e13f5d243b4f2a98d0ea9df3b55c0a

- reviewer: dubtitlerr-reviewer; review_sha 6e08bc9ae38d49f34595a6dfd2ccb54460ef9043; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261230-published-format/reviewer-6e08bc9.json; findings: 0 blocker, 0 should-fix, 1 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52810943455/job/163472231242 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52810943455/job/163472231743 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52810943455/job/163472231837 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/163472498385                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52810946353/job/163472231491 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52810946353/job/163472232053 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52810946353/job/163472231969 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52810946353/job/163472231866 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52810946353/job/163472232050 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52810946353/job/163472231923 |

<!-- close-gate:end -->

## Result

Both criteria hold: `_published_cards` now names the format from the text it was given. Committed as `c9f51115`, not pushed.

### What changed

- `tools/export_subtitles.py`: parses with `format_="ass"` or `format_="srt"`. Empty or junk text, which autodetection refused, is still refused: a named format would otherwise read it as zero lines.
- `tests/test_export_subtitles.py`: seven new cases.
- `changelog.d/published-format.md`: a `### Fixed` entry.

### Evidence

Explicit format, tests fail without the fix:

- Before the fix, `pytest tests/test_export_subtitles.py -k "published_srt_quoting or published_ass_that or holding_no_subtitles"`: 7 failed.
- Four of those show the bug: the three `.srt` style-header cases (`[V4+ Styles]` gave no lines; `V4+ Styles` and `V4 Styles` raised) and the `.ass` case (raised as both `ass` and `ttml`).
- The three no-subtitle cases were red only because the old exception was not a `ValueError`. They guard the refusal against the change of format handling.
- After the fix they pass as part of the full suite.

Suite and gate, in a worktree `.venv` made with `uv sync --extra dev`:

- First run, venv not on `PATH`: 3 failed, 8729 passed, 2 skipped, and `procoder check` had 1 blocking finding (python tests). The publish-script tests start `python3` from `PATH`, which had no `pysubs2`.
- With `.venv/bin` on `PATH`: `pytest -n 8` gave 8732 passed, 2 skipped; `procoder check` gave 0 blocking.

**Unverified:** the issue says one published episode's `.ass` raises today. The test reproduces that kind of failure with a synthetic file; the real episode was not available.

### Escalations

- `_delivered_sidecar_events` in `tools/export_subtitles.py` still autodetects. A delivered `.srt` quoting a style header can give no events, so a wording verdict may not be seen as delivered. It is outside this task's function; suggest a follow-up issue.
