# fix: rejected names, publisher and acquire speed, status labels

Status: open
Created: 2026-12-29
Type: code
Assigned: coder (dubtitlerr-coder5), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: glossary_acquire.py, tools/export_subtitles.py, tools/publish_subtitles.sh, the status page labelling code, tests/
Review: full
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-batchg, branch fix/gloss-perf-status. Fix GitHub issues #385, #392, #390 and #401 (read each with gh issue view). Do not edit glossary.py, decisions.py, review_server.py, mux.py, repair.py or web/: other open branches change them. Each bug fix lands with a test that fails without it; performance fixes report a before/after timing on a small input.

## Acceptance criteria

- [ ] The four issues are fixed with tests.
- [ ] `procoder check` has no blocking finding.

## Evidence
