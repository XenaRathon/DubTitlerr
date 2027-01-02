# fix: the last four walks skip recycle and hidden folders (#525)

Status: open
Created: 2027-01-01
Type: code
Assigned: coder (dubtitlerr-coder4), reviewer: (dubtitlerr-reviewer2), critic: (dubtitlerr-critic)
Owns: review_server.py, review_apply.py, glossary_verify.py, dub_signs_merge.py, common.py, tests/, changelog.d/, docs/
Review: full
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-525, branch fix/remaining-walks. Read issue #525. Use main's common.skipped_dir / walk_library (#524) in the four remaining walks. A path the user names explicitly is still processed, and a review decision or queue row already stored for an episode must not be lost or orphaned silently because its folder is now skipped: check what reads those walks and say so in the Result.

## Acceptance criteria

- [ ] None of the four walks enters a recycle or untagged hidden folder; a test per walk fails without the change.
- [ ] Tagged dot and # shows are still processed.
- [ ] `procoder check` has no blocking finding and the test suite passes.

## Evidence
