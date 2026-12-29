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

**Outcome:** text is normalized before subtitles are written and when glossary entries are accepted, with tests. Line breaks within a cue are kept, and existing glossary entries can still be renamed or deleted in the editor. The full Python suite and `procoder check` pass. No version bump.

**Existing data:** already processed episodes and existing glossary files are not rewritten; a run that writes an episode again uses the new behaviour.
