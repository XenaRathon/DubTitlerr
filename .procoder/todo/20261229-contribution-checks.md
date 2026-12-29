# feat: automatic contribution checks (#224)

Status: open
Created: 2026-12-29
Type: code
Assigned: coder (dubtitlerr-coder4), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: contribution_checks.py (new), tests/test_contribution_checks.py (new), Dockerfile.builder, docs/AGENT-GUIDE.md (file map row), this file (Result only)
Review: full
Route: none

## Description

Checkout `DubTitlerr-b224`, branch `feat/contribution-checks`. GitHub issue #224 and its decision comment of 2026-12-27: subtitle contributions, new files and corrections alike, publish automatically once they pass the checks; the contributor confirms they may share the file.

Build the checks as a standalone module with no network and no service, for the submission service (#223) and the publisher to call later. It takes a submission and what is published for that episode, and returns a verdict. It writes nothing. Reuse `review_record.py` for the record, status and replacement guard. A product decision the issue leaves open is listed under Result, not decided.

## Acceptance criteria

- [ ] A passing new contribution is accepted as `unreviewed` with no manual step: the verdict carries the files, record, status and content hash a publisher needs.
- [ ] A failing format, safety or timing check refuses the contribution with a code and a reason; hostile input never raises.
- [ ] A contribution never replaces a reviewed file, nor changes what is on screen during a checked line; published state that cannot be verified refuses.
- [ ] An accepted replacement names the version it replaces (content and record hashes), so the publisher can roll it back from history; a stale base is refused.
- [ ] The checks are run over the published subtitle repository and the refusal rate per rule is reported.
- [ ] Tests written first; the test suite and `procoder check` have no blocking finding.

## Evidence
