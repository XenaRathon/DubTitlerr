# chore: remove unreferenced code

Status: open
Created: 2026-12-29
Type: code
Assigned: coder (dubtitlerr-coder5), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: common.py, decisions.py, generate.py, glossary_acquire.py, settings_connections.py, review_users.py, review_auth.py, publish_gate.py, review_requests.py, tests/
Review: full
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-b409, branch chore/unreferenced-code from origin/main. Fix GitHub issue #409 (remove unreferenced code). Recheck every name against current main, and keep anything used by the branches feat/subtitle-download (#271), the community glossary work (#293) or feat/publish-backfill (#294). Do not push. Do not tick acceptance boxes.

## Acceptance criteria

- [ ] High-confidence items with no caller on main or on those branches are removed, and the test suite passes.
- [ ] Each medium item is removed or annotated.
- [ ] `review_users.py reset-admin` still works.

## Evidence
