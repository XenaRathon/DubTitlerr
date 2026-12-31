# chore(tests): make the slowest tests fast enough that CI stops timing out

Status: open
Created: 2026-12-30
Type: code
Assigned: coder (dubtitlerr-coder5), reviewer: (dubtitlerr-reviewer)
Owns: tests/, changelog.d/, .procoder/todo/
Review: single
Route: liaison

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-speed, branch chore/test-speed. CI runs the suite serially (`pytest`, no xdist) under a 15-minute limit; the Python 3.10 job now takes 11 to 15+ minutes and is being cancelled. The workflow file cannot be changed here. Measure with --durations, then make the slowest tests and fixtures faster (shared setup, smaller inputs, fewer subprocesses and sleeps) without dropping any behaviour they assert. Report serial time before and after. No push.

## Acceptance criteria

- [ ] Serial suite time is cut by at least a quarter, measured before and after on the same machine.
- [ ] No assertion or test case is removed; the suite passes.

## Evidence
