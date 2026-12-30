# fix(export): parse published subtitles with an explicit format

Status: open
Created: 2026-12-30
Type: code
Assigned: coder (dubtitlerr-coder5), reviewer: (dubtitlerr-reviewer)
Owns: tools/export_subtitles.py, tests/, changelog.d/
Review: single
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-b475, branch fix/published-format. GitHub issue 476: tools/export_subtitles._published_cards autodetects the format; pass format_ explicitly according to which text it was given.

## Acceptance criteria

- [ ] A published .srt with a style-header line parses as srt, and an .ass parses as ass; tests fail without the fix.
- [ ] `procoder check` has no blocking finding.

## Evidence
