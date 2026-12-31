# feat(app): contribute a show's glossary or subtitles from the app (#223)

Status: open
Created: 2026-12-31
Type: code
Assigned: coder (dubtitlerr-coder4), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: app/, web/, the client code it needs, their tests, docs/, changelog.d/, .procoder/todo/
Review: full
Route: liaison

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-send, branch feat/contribute-send. Issue #223: a Contribute action that shows exactly what will be sent, then submits to the intake and gives the user a link to the submission. Design with the user's decisions: /home/xena/work/dubtitlerr/.team/research/submission-service-design.md. Intake contract (reviewed, not deployed): /home/xena/work/dubtitlerr/dubtitlerr.com-intake/worker-share/ (read only). The receiving job is tools/submission_job.py; its payloads are the contract (read it, do not edit it). The intake address has no default: with none configured the action is not shown and nothing is ever sent. Nothing leaves without the user's explicit confirmation including the rights statement. No local paths, keys, addresses or personal data in what is sent. Follow the existing web design; save screenshots of each new state at 390 and 1440 wide to /home/xena/work/dubtitlerr/.team/review/20261231-contribute-send/. No real network in tests, no push.

## Acceptance criteria

- [ ] The preview lists every file and field sent, and the request body matches it exactly (test).
- [ ] Tests show no local path, key or personal data can be included, and nothing is sent without an address or confirmation.
- [ ] A payload built by the app is accepted by the job's parser (test).
- [ ] `procoder check` has no blocking finding and the suite passes.

## Evidence
