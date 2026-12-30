# feat(contribute): the job that checks queued submissions and publishes them

Status: open
Created: 2026-12-30
Type: code
Assigned: coder (dubtitlerr-coder4), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: a new job under tools/, its tests, docs for its setup, changelog.d/, .procoder/todo/
Review: full
Route: liaison

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-job, branch feat/submission-job. Issues #224 and #223. Design with the user's decisions: /home/xena/work/dubtitlerr/.team/research/submission-service-design.md. The intake API it talks to (reviewed, not deployed): /home/xena/work/dubtitlerr/dubtitlerr.com-intake/worker-share/. Build the job that runs on the maintainer's own server: take queued submissions and takedown requests from the intake, run the contribution checks already in this repo (reuse them), and publish what passes into local clones of the shared subtitle and glossary repos. When a file already exists, the one with more human-checked or corrected lines wins; a tie keeps the published one. Submissions are untrusted input from strangers: paths, sizes and formats are validated before anything is written. Publishing is off unless explicitly enabled (dry run by default), and nothing is pushed in tests. Secrets are read from the environment by name only. Test against a fake intake; no real network.

## Acceptance criteria

- [ ] Tests cover: accepted, refused by a check, hostile path or oversize input, the more-checked-lines rule including a tie, a takedown, a crash between items (nothing lost or published twice), and dry run writing nothing.
- [ ] Setup doc lists what the maintainer must configure, by name.
- [ ] `procoder check` has no blocking finding and the suite passes.

## Evidence
