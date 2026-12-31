# feat(contribute): apply a glossary flag only on a second signal (#232)

Status: open
Created: 2026-12-31
Type: code
Assigned: coder (dubtitlerr-coder5), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: tools/submission_job.py, tools/submission_content.py, a new flags module under tools/ if needed, their tests, docs/submission-job.md, changelog.d/, .procoder/todo/
Review: full
Route: liaison

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-flags, branch feat/glossary-flags. Issue #232: the job accepts a flag on a shared glossary entry; one report alone changes nothing shared; a second independent report, or the show's wiki disagreeing, applies the change, recorded and reversible; human-verified entries are never removed automatically. Design: /home/xena/work/dubtitlerr/.team/research/submission-service-design.md. Independent means different installs as far as the intake can tell; say what that can and cannot prevent. Define the flag payload and write it down in docs/submission-job.md, since the app side (#231) is a later task built on it. The intake is in /home/xena/work/dubtitlerr/dubtitlerr.com-intake/worker-share/ (read only): if it must change to carry a flag, say so under Result. No real network, no push.

## Acceptance criteria

- [ ] Tests: one report changes nothing shared; the same install twice counts once; a second report or a wiki disagreement applies it; a verified entry is never removed; an applied flag can be undone.
- [ ] `procoder check` has no blocking finding and the suite passes.

## Evidence
