# Store shared subtitles compressed

Status: closed 2026-12-24
Created: 2026-12-23
Epic: community-sharing
Sprint: 016-gemini-usable-behind-a-spending-limit
Issue: #219

## Description

The subtitles repository would soon pass GitHub's size limits. Store .ass files compressed, keep .srt files readable, change the publishing tool to write that layout and convert the existing files. Compressing existing files does not shrink the history; rewriting history is a separate decision.

Code is written test first: a failing test for each criterion before the code.

## Acceptance criteria

- [ ] The publishing tool writes compressed .ass, readable .srt and a manifest that records both, and republishing an unchanged episode changes nothing.
- [ ] Every existing file is converted and verified to decompress to the original bytes.
- [ ] No file exceeds GitHub's size limit.
- [ ] The repository README says how to get a readable file.

## Evidence
