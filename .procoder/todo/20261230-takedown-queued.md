# fix(contribute): a takedown also deletes queued submissions for that episode

Status: open
Created: 2026-12-30
Type: code
Assigned: coder (dubtitlerr-coder4), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: tools/submission_job.py, tools/submission_remote.py, their tests, changelog.d/, .procoder/todo/
Review: full
Route: liaison

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-purge, branch fix/takedown-queued (stacked on feat/submission-job). Issue #487, job half. The intake now has job-key routes to list and delete stored submissions: contract in /home/xena/work/dubtitlerr/dubtitlerr.com-intake/worker-share/README.md (read only). When the job removes an episode, it also deletes every stored submission for it; a submission it cannot parse or delete is reported, not silently skipped, and the takedown is not marked done until the deletion succeeded. Dry run writes and deletes nothing. No real network, no push.

## Acceptance criteria

- [ ] Tests with a fake intake: matching queued bodies are deleted across more than one page; other episodes' bodies stay; a failed delete leaves the takedown open; dry run deletes nothing.
- [ ] `procoder check` has no blocking finding and the suite passes.

## Evidence
