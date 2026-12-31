# feat(share): keep ordinary words out of contributed glossaries (#230)

Status: open
Created: 2026-12-31
Type: code
Assigned: coder (dubtitlerr-coder5), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: tools/submission_content.py, tools/submission_job.py, the glossary clean tool it reuses, their tests, docs/, changelog.d/, .procoder/todo/
Review: full
Route: liaison

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-clean230, branch feat/contrib-clean, from main. Issue #230 asks that shared glossaries hold no ordinary words. A one-off clean tool exists (PR #470) and the submission job (PR #486, #488) now accepts contributed glossaries. Check whether a contributed term that is an ordinary word can get through the job into the shared glossary. If it can, make the job apply the same rule the clean tool uses (one shared implementation, not a copy): drop or refuse those terms, report which ones and why in the job's log and dry run, and keep protected real names. Do not change what #493 is about (free-text fields). Publishing stays off by default. No real network, no push.

## Acceptance criteria

- [ ] An ordinary word in a contributed glossary never reaches the published glossary, and the job says which and why.
- [ ] Real names that are also ordinary words, as protected by the clean tool, still get through.
- [ ] The job and the clean tool share one rule.
- [ ] `procoder check` has no blocking finding and the suite passes.

## Evidence
