# test: fix the flaky supervisor loop test (#440)

Status: open
Created: 2026-12-31
Type: code
Assigned: coder (Freebuff), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: the supervisor test and the code it exercises, .procoder/todo/
Review: single
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-440, branch fix/flaky-supervisor-test. Issue #440: test_supervisor_fails_loud_when_gen_loop_dies_on_its_own is flaky (text in /home/xena/work/dubtitlerr/.team/notes/open-issues-20261231.md). Find why it is timing-dependent and make it deterministic without weakening what it checks; if the race is in the code rather than the test, fix the code. Show it passing 50 times in a row, also under `-n auto`. No push.

## Acceptance criteria

- [ ] The cause is stated with file:line.
- [ ] The test passes 50 consecutive runs and still fails if the supervisor stops failing loudly.
- [ ] `procoder check` has no blocking finding.

## Evidence
