# fix(publish): the backfill list treats a hidden folder as a show (#276)

Status: open
Created: 2027-01-01
Type: code
Assigned: coder (dubtitlerr-coder5), reviewer: (dubtitlerr-reviewer2), critic: (dubtitlerr-critic)
Owns: tools/, tests/, changelog.d/
Review: single
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-hidden, branch fix/backfill-hidden-dirs. A dry run on a real library listed `.scryer-recycle` (a recycle folder) as a show. tools/publish_subtitles.sh --backfill and tools/export_subtitles.py must skip folders whose name starts with a dot, in the list and in a real run. Check whether the scheduled publisher walks them too, and apply the same rule there if it does. Show folders starting with `#` must still be processed.

## Acceptance criteria

- [ ] A hidden folder is neither listed nor published; a test fails without the change.
- [ ] A `#` folder is still listed.
- [ ] `procoder check` has no blocking finding and the test suite passes.

## Evidence
