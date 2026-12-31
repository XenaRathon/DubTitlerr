# feat(tools): score repair and decision models against review verdicts, counts only (#238)

Status: open
Created: 2026-12-31
Type: code
Assigned: coder (dubtitlerr-coder5), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: tools/verdict_bakeoff.py, its tests, docs/, changelog.d/, .procoder/todo/
Review: single
Route: liaison

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-238, branch fix/verdict-scoring, from main. Issue #238 (text and acceptance points in /home/xena/work/dubtitlerr/.team/notes/open-issues-20261231.md). Triage says: tools/verdict_bakeoff.py:71-90 has verdict-kind buckets only with no change-kind summary, :157-167 writes subtitle text into rows and JSON although the issue wants counts only, and only the llamacpp prompt path exists. Verify each against the issue text and close what is missing. A developer tool: no user-visible feature. No real or paid model calls (stub them), no library data in the repo, no push.

## Acceptance criteria

- [ ] Every acceptance point of #238 is met, or named as not met with the reason.
- [ ] No output file or console line carries subtitle text.
- [ ] `procoder check` has no blocking finding and the suite passes.

## Evidence
