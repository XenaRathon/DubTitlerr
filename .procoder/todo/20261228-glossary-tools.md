# fix(glossary): rejected names stay rejected, safe audit and doctor writes (#385 #392 #397 #417)

Status: open
Created: 2026-12-28
Type: code
Review: full
Route: none
Assigned: coder (dubtitlerr-coder2), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Reason: audit fixes wanted before 0.6.0.
Owns: mine_glossary.py, glossary_acquire.py, tools/glossary_audit.py, tools/glossary_doctor.py, glossary_audit.py, glossary_doctor.py, tests/, changelog.d/, this file (Result only)
Checkout: /home/xena/work/dubtitlerr/DubTitlerr-glosstools (worktree, from origin/main)

## Description

Read the repo AGENTS.md first. Fix GitHub issues #385, #392, #397 and #417 on XenaRathon/DubTitlerr. The details are the matching rows of `/home/xena/work/dubtitlerr/.team/notes/audit-20261228.md` and the two checks beside it (`audit-verify-reviewer.md`, `audit-verify-critic.md`), which correct some rows. For #417 an explicit yes on a respelling that was not a wiki candidate is refused, like the expansion case. Do not edit `decisions.py`, `unresolved.py`, `review_server.py` or `review_apply.py` (another branch owns them); escalate in Result if a fix needs them. Tests first, with invented names and lines. Commit messages may say "Fixes #N". Before finishing, run `procoder format` on this task file via a temp file, confirm `procoder check` shows 0 unformatted, and commit.

## Acceptance criteria

- [ ] Each listed issue is fixed with a test that failed before.
- [ ] Result says for each what changed and whether already processed episodes or existing glossaries are affected; no version is bumped.
- [ ] `procoder check` and the Python suite pass.

## Evidence
