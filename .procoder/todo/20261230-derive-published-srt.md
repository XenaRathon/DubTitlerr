# feat(tools): one-off rebuild of published .srt files from the published .ass

Status: open
Created: 2026-12-30
Type: code
Assigned: coder (dubtitlerr-coder4), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: a new tool under tools/, its tests, changelog.d/
Review: full
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-b478, branch feat/derive-published-srt. GitHub #475, step 3 of /home/xena/work/dubtitlerr/.team/notes/srt-ass.md (read it): a one-off offline tool that derives each published .srt from its .ass.xz (reuse the dub-event and SRT writer code in tools/recover_dub_srt.py; fail closed when it yields nothing) and updates files.srt.sha256 and the entry sha256. Dry run by default; writing needs an explicit flag and writes atomically. It must skip the 11 truncated or empty episodes listed in that note (detect them by rule, not by name) and report them, and handle a partially_reviewed entry explicitly (never silently). Do NOT change tools/export_subtitles.py (another task owns it). Run the dry run on a read-only copy of /home/xena/work/dubtitlerr/DubTitlerr-subtitles and report counts; change no published file.

## Acceptance criteria

- [ ] A test with a pre-repair .srt and a repaired .ass ends with the .srt matching the .ass dialogue and correct hashes.
- [ ] A truncated .ass leaves both published files untouched and is reported.
- [ ] `procoder check` has no blocking finding.

## Evidence
