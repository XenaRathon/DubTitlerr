# fix(subtitles): subtitle text cleanup

Status: open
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

- [ ] Text is normalized at every entry point the lead named, with a test that failed before for each.
- [ ] Result says, neutrally, whether already processed episodes or existing glossaries change; no version is bumped.
- [ ] `procoder check` and the Python suite pass.

## Evidence

## Result

**Outcome:** text is normalized before subtitles are written and when glossary entries are accepted, with tests. A backslash that is not a formatting code is kept in hard fixes and dialogue (the browser test for it is unchanged); names and phrases still refuse any backslash. Line breaks within a cue are kept, and existing glossary entries can still be renamed or deleted in the editor. `origin/main` is merged. No version bump.

**Checks (after the merge):** `procoder check` 0 blocking; full Python suite three runs of 7914 passed, 1 skipped; `web/`: format check, type check, unit tests, build and browser tests (296 passed).

**Limit:** a literal `\N`, `\n` or `\h` is still treated as a formatting code.

**Existing data:** already processed episodes and existing glossary files are not rewritten; a run that writes an episode again uses the new behaviour.

**Review records:** the local record's subtitle hash is now taken over normalized text, matching the file written to disk. A record holding a line with formatting codes gets a new hash, which can clear its "fully reviewed" mark once.

**Escalation (intermittent test):** the first gate run reported the Python tests red, and a following full run failed only `test_default_backends_keep_outage_like_statuses_unreachable[503-ollama]`. Both ran without `PYTEST_XDIST_AUTO_NUM_WORKERS=8`; the runs capped at 8 workers passed, and the test passed alone three times. The link to the worker count is a correlation only; the cause is unverified.
