# fix: find videos with upper-case extensions, 278

Status: open
Created: 2026-12-24
Type: code
Review: single
Route: none
Assigned: coder (code-coder)
Reason: free.
Owns: common.py (video lookup), merge_pass.sh, publish_gate.py, tools/export_subtitles.py, tools/export_reviewed.py, tools/reclaim_orphans.py, their tests, changelog fragment, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-mkv, branch `fix/uppercase-ext`

## Description

Read `/home/xena/work/code/.team/roles/coder.md` and the repo AGENTS.md. Videos whose extension is not lower case (.MKV, .Mp4) are found by the sweep but not by find_video, merge_pass.sh, the publisher or the gate, so they never get a subtitle. Make every lookup case-insensitive through one shared helper. Mux mode writes stem + ".mkv": it must replace the original, never leave two copies or delete the wrong file. Test first (failing test in its own commit). One small change, nothing else.

## Acceptance criteria

- [ ] An episode named .MKV is delivered, stamped and published like a .mkv one.
- [ ] Mux mode on an upper-case file leaves exactly one video, with the track.

## Evidence

## Result
