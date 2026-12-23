# Automatic checks that publish contributions

Status: open
Created: 2026-12-23
Epic: community-sharing
Sprint: -
Issue: #224

## Description

Contributions that pass format, safety and timing checks are merged without manual review, including replacements.

Code is written test first: a failing test for each criterion before the code.

## Acceptance criteria

- [ ] A passing contribution is published as unreviewed with no manual step.
- [ ] A failing one is refused with the reason.
- [ ] An unreviewed file never replaces a human-reviewed one.
- [ ] Any replacement can be rolled back from history.

## Evidence
