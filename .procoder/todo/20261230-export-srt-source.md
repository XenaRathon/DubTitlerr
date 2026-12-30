# fix(export): publish .srt from the delivered track and refuse truncated exports

Status: open
Created: 2026-12-30
Type: code
Assigned: coder (dubtitlerr-coder5), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: tools/export_subtitles.py, tests/, changelog.d/
Review: full
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-b475x, branch fix/export-srt-source (stacked on fix/published-format). GitHub #475; read /home/xena/work/dubtitlerr/.team/notes/srt-ass.md, "Recommendation" steps 1 and 2: (1) extract_ass fails on a premature-end or read error in ffmpeg's stderr, and export_episode refuses when conf.json has more than a handful of non-song cards after the last .ass cue, keeping published files or publishing nothing; (2) derive the published .srt from the .ass (Dubtitles events, or all events when every style is Default), failing closed when empty. The one-off repair of already published files is another task (do not add it here). Sidecar-mode delivery of real bytes stays as is.

## Acceptance criteria

- [ ] conf.json text differing from the track yields a published .srt equal to the .ass dialogue.
- [ ] A track ending far before conf.json leaves published files untouched and reports it.
- [ ] `procoder check` has no blocking finding.

## Evidence
