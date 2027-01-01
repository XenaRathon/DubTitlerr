# fix(publish): keep the checked-lines record for shows with # or ? (#520), and check the other walkers (#521)

Status: open
Created: 2027-01-01
Type: code
Assigned: coder (dubtitlerr-coder4), reviewer: (dubtitlerr-reviewer2), critic: (dubtitlerr-critic)
Owns: review_record.py, tools/export_subtitles.py, tests/, changelog.d/, docs/
Review: full
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-520, branch fix/hash-show-record. Read issues #520 and #521. (1) The publisher logs "publishing with no checked-lines record: episode_key is not a safe public path" for show folders with # or ? in the name, because review_record.py rejects them; let those shows keep their record without weakening the path-safety checks (no traversal, no escaping the repository; the record's path and any link to it must work on GitHub). (2) Read-only part: find out whether mine_glossary.py, glossary_acquire.py, mux.py and repair.py walk recycle or other hidden folders, and report what you find in the Result; change none of them.

## Acceptance criteria

- [ ] A show with # or ? in its folder name is published with its checked-lines record; a test fails without the change.
- [ ] Unsafe keys are still refused; tests cover them.
- [ ] The Result says, per walker, whether it enters hidden folders, with the line that shows it.
- [ ] `procoder check` has no blocking finding and the test suite passes.

## Evidence
