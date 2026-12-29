# fix: review server request dir, classic pages and list performance

Status: open
Created: 2026-12-29
Type: code
Assigned: coder (dubtitlerr-coder5), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: review_server.py, review_requests.py, tests/
Review: full
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-reviewperf, branch fix/review-server-perf (from fix/review-queue). Fix GitHub issues #400, #402, #391 and #393 (read each with gh issue view). Each fix lands with a test that fails without it; performance fixes report a before/after timing on a small input. Do not edit files outside Owns. Do not tick acceptance boxes.

## Acceptance criteria

- [ ] The issues are fixed with tests.
- [ ] `procoder check` has no blocking finding.

## Evidence
