# fix(subtitles): subtitle text cleanup

Status: closed 2026-12-29
Created: 2026-12-28
Type: code
Review: full
Route: none
Assigned: coder (dubtitlerr-coder), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Reason: wanted before 0.6.0.
Owns: review_glossary.py, community_glossary.py, glossary.py, repair.py, the subtitle writer, tests/, changelog.d/, this file (Result only)
Checkout: /home/xena/work/dubtitlerr/DubTitlerr-textnorm (worktree, from origin/main)

## Description

Read the repo AGENTS.md first. Subtitle text cleanup: the lead gives the details outside the repository. Keep commit messages, the changelog fragment and this file to "normalize text before writing subtitles". Another open branch also edits `repair.py`: keep the change there small. Tests first.

## Acceptance criteria

- [x] Text is normalized at every entry point the lead named, with a test that failed before for each.
- [x] Result says, neutrally, whether already processed episodes or existing glossaries change; no version is bumped.
- [x] `procoder check` and the Python suite pass.

## Evidence

<!-- close-gate:begin sha256=35177a5ff133c75a101e7819c0aa9a8a0504a2ed406c05740d852460ca5ef2ce -->

Head: 748f5e7bcd90b60b6037694ad0676aa619c97e97
Criteria sha256: b11e8d45b99c869d62806b199f79712928f1d74adacf5b9933c0abf72cfd638a

- reviewer: dubtitlerr-reviewer; review_sha 748f5e7bcd90b60b6037694ad0676aa619c97e97; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261228-text-normalize/reviewer-748f5e7.json; findings: 0 blocker, 0 should-fix, 0 nit, 1 info
- critic: dubtitlerr-critic; review_sha 748f5e7bcd90b60b6037694ad0676aa619c97e97; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261228-text-normalize/critic-748f5e7.json; findings: 0 blocker, 0 should-fix, 3 nit, 2 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52573791723/job/162672488307 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52573791723/job/162672488158 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52573791723/job/162672487806 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/162672766150                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52573798417/job/162672504714 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52573798417/job/162672505552 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52573798417/job/162672505875 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52573798417/job/162672505581 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52573798417/job/162672505749 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52573798417/job/162672505673 |

<!-- close-gate:end -->

## Result

**Outcome:** text is normalized before subtitles are written and when glossary entries are accepted, with tests. A backslash that is not a formatting code is kept in hard fixes and dialogue (the browser test for it is unchanged); names and phrases still refuse any backslash. Line breaks within a cue are kept, and existing glossary entries can still be renamed or deleted in the editor. `origin/main` is merged. No version bump.

**Checks (after the merge):** `procoder check` 0 blocking; full Python suite three runs of 7914 passed, 1 skipped; `web/`: format check, type check, unit tests, build and browser tests (296 passed).

**Limit:** a literal `\N`, `\n` or `\h` is still treated as a formatting code.

**Existing data:** already processed episodes and existing glossary files are not rewritten; a run that writes an episode again uses the new behaviour.

**Review records:** the local record's subtitle hash is now taken over normalized text, matching the file written to disk. A record holding a line with formatting codes gets a new hash, which can clear its "fully reviewed" mark once.

**Escalation (intermittent test):** the first gate run reported the Python tests red, and a following full run failed only `test_default_backends_keep_outage_like_statuses_unreachable[503-ollama]`. Both ran without `PYTEST_XDIST_AUTO_NUM_WORKERS=8`; the runs capped at 8 workers passed, and the test passed alone three times. The link to the worker count is a correlation only; the cause is unverified.
