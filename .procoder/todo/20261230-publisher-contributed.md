# fix(publish): the publisher respects contributed and removed files, and shares the job's lock

Status: open
Created: 2026-12-30
Type: code
Assigned: coder (dubtitlerr-coder5), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: the publisher (tools/export_subtitles.py and its publish script), its tests, changelog.d/, .procoder/todo/
Review: full
Route: liaison

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-pubgap, branch fix/publisher-contributed (stacked on feat/submission-job, which added tools/submission_job.py). Design with the user's decisions: /home/xena/work/dubtitlerr/.team/research/submission-service-design.md. Three gaps, listed under Escalations in .procoder/todo/20261230-submission-job.md: (1) the publisher can replace a published file whose manifest entry has origin "contributed": the file with more human-checked or corrected lines wins, a tie keeps the published one; (2) the publisher ignores blocklist.json and can publish a removed episode again; (3) it does not take the job's lock. Reuse the job's rules and lock rather than writing second ones. The keep-published-cues rule for .srt and .ass stays as it is. A skipped episode is reported with its reason. No push.

## Acceptance criteria

- [ ] Tests: a contributed file with more corrected lines is not replaced; one with fewer is; a blocklisted episode is not published; the publisher waits for or refuses on a held lock.
- [ ] `procoder check` has no blocking finding and the suite passes.

## Evidence
