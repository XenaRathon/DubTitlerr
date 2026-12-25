# publisher: ffmpeg must not eat the show list

Status: open
Created: 2026-12-25
Type: code
Review: full
Route: none
Assigned: coder (code-coder), reviewer (code-critic), critic (freebuff)
Reason: live bug (#303); full review because the publisher runs unattended.
Owns: tools/publish_subtitles.sh, tools/export_subtitles.py, any other ffmpeg/ffprobe call reachable from a shell read loop, their tests, changelog.d/, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-pubstdin, branch `fix/publisher-stdin`

## Description

Read ~/work/code/.team/roles/coder.md and the repo AGENTS.md. tools/publish_subtitles.sh loops `echo "$shows" | while read -r show`; export_subtitles.py runs ffmpeg (extract_ass) with the loop's stdin, which swallows the rest of the list: shows are skipped and a truncated name is processed as a show. Fix at both levels: the ffmpeg/ffprobe calls get stdin=subprocess.DEVNULL (or -nostdin), and the loop body cannot read the list. Then sweep the repo for the same shape (every shell `while read` loop whose body runs ffmpeg directly or through python, e.g. merge_pass.sh, gen_loop.sh) and fix each; list what you checked in Result. TDD: a test that drives the publisher loop with at least three shows and a stand-in ffmpeg that reads stdin, and fails on origin/main. Add a changelog.d fragment (fix). Commit, don't push, then: echo done > /home/xena/work/code/.team/notes/publisher-stdin.done

## Acceptance criteria

- [ ] With an ffmpeg that reads its stdin, every show in the list is processed; the test fails on origin/main and passes on the branch.
- [ ] Every ffmpeg or ffprobe call reachable from a shell read loop cannot consume the loop's input, and Result lists the loops checked.
- [ ] The repo test suite for the touched files and procoder check pass.

## Evidence

## Result
