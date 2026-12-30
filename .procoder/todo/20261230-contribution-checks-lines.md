# feat(contribute): checks for lines-and-timings contributions

Status: open
Created: 2026-12-30
Type: code
Assigned: coder (dubtitlerr-coder5), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: contribution_checks.py, tests/test_contribution_checks.py, Dockerfile.builder, docs/AGENT-GUIDE.md (file map row), changelog.d/
Review: full
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-b224b, branch feat/contribution-checks-lines. It continues .procoder/todo/20261229-contribution-checks.md (GitHub #224), whose whole-file design was replaced by a user decision on 2026-12-30: a contribution carries ONLY spoken lines and their timings; the publisher builds the subtitle file itself. Contributors send no files, styling or signs/songs.

First merge origin/main (it conflicts). Then rework: the input is a structured list of (start, end, text); validate and refuse with a reason (schema, unknown fields, types, ordering, overlaps, limits, control, bidi and markup characters in text, empty or oversized input); render the subtitle from it with the project's own writer; an unreviewed contribution never replaces a human-reviewed entry; a replacement can be rolled back from git history. Delete the whole-file parsing paths this makes dead. See issue #224 and .team/research/checked-lines-format.md for the review record.

## Acceptance criteria

- [ ] Only lines and timings are accepted; anything else is refused with a reason; hostile text cannot add styling, extra cards or hidden characters to the rendered file (tested).
- [ ] An unreviewed contribution never replaces a human-reviewed entry, and `procoder check` has no blocking finding.

## Evidence
