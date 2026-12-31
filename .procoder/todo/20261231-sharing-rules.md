# fix(share): count deletions, require two flag reports

Status: open
Created: 2026-12-31
Type: code
Assigned: coder (dubtitlerr-coder4), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: tools/submission_job.py, tools/submission_content.py, the glossary flag and publisher comparison code, their tests, docs/, changelog.d/, .procoder/todo/
Review: full
Route: liaison

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-rules, branch fix/sharing-rules. Two decisions by the user. (1) A deletion of a wrong line counts as a correction: wherever contributed and published files are compared by the number of human-checked or corrected lines (submission job and publisher), a removal counts, so a contribution that only deletes a wrong line is no longer a refused tie. Guard against abuse the existing way: a contribution that drops much of the episode is still refused. (2) A flagged shared-glossary entry is removed only on two reports from different networks; the show's wiki not listing the term no longer counts as the second signal. Verified and curated entries still stay. Publishing stays off by default. No real network, no push.

## Acceptance criteria

- [ ] A contribution that only removes a wrong line is accepted over an otherwise equal published file, and the publisher does not overwrite it with the unremoved line.
- [ ] A mass deletion is still refused.
- [ ] One flag report never removes an entry; two from different networks do.
- [ ] `procoder check` has no blocking finding and the suite passes.

## Evidence
