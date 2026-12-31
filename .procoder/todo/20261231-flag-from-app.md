# feat(app): flag a bad shared glossary entry from the app (#231)

Status: open
Created: 2026-12-31
Type: code
Assigned: coder (dubtitlerr-coder4), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: the glossary page and contribute client code, their tests, docs/, changelog.d/, .procoder/todo/
Review: full
Route: liaison

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-flagapp, branch feat/flag-from-app (stacked on feat/contribute-send, with origin/main merged). Issue #231: on the Glossary page a user flags an entry that came from a shared glossary; it stops being used locally at once, survives later syncs of the shared glossary, can be undone, and the flag is sent through the same preview-and-confirm Contribute route. Flag payload contract: docs/submission-job.md (the job side of #232). With no CONTRIBUTE_URL configured, hiding locally still works and nothing is sent or offered to send. No personal data or paths in what is sent. Follow the existing web design; save screenshots of each new state at 390 and 1440 wide to /home/xena/work/dubtitlerr/.team/review/20261231-flag-from-app/. No real network, no push.

## Acceptance criteria

- [ ] A flagged entry is no longer used locally, including after the shared glossary syncs again, and can be restored.
- [ ] The preview shows exactly what is sent, with no personal data, and the job's parser accepts it (test).
- [ ] The user needs no GitHub account; nothing is sent without an address and confirmation.
- [ ] `procoder check` has no blocking finding and the suite passes.

## Evidence
