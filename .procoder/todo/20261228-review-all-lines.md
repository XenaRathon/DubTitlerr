# feat(review): show every line, and declare an episode fully reviewed (#270)

Status: open
Created: 2026-12-28
Type: code
Review: full
Route: none
Assigned: coder (dubtitlerr-coder), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Reason: step 1 of the approved 0.6.0 order (#320).
Owns: review_server.py, review_auth.py, review_apply.py, decisions.py, review_record.py (only if a gap needs it), web/src/, web/tests/, tests/, docs/review-api-v1.md, docs/wiki/How-To-Guides.md, changelog.d/, this file (Result only)
Checkout: /home/xena/work/dubtitlerr/DubTitlerr-alllines (worktree, branch `feat/review-all-lines`, from origin/main)

## Description

Read the repo AGENTS.md first, then issue #270 and its comments, `review_record.py` and `docs/review-record-format.md` (from #326). Today only lines the repair stage selected can be judged.

The user's decisions (binding):
- Every spoken line can be listed ("Show all lines") and judged, not only queued ones: the user can accept it or type a correction, and remove or restore it as for queued lines. Signs and songs are not part of this.
- Once no queued line is open, a button declares the episode fully reviewed and corrected, with a confirmation popup. No ticking lines one by one: declaring marks every line checked in the same write.
- The button stays blocked while any correction is not on screen (for example one that does not fit its card and was not applied), and says why.
- Any later change to a card (new transcription, repair, glossary pass, a further edit) drops the declaration.

Use `review_record.py` for the record and its rules rather than inventing a second one; say where the local record lives and how export (#294, not merged) would pick it up. Nothing is published by this task. Splitting cards (#308) is out of scope. Keep the page usable on a phone (390 px) as well as desktop; save screenshots of the new states at 390 and 1440 px (invented data only) into `/home/xena/work/dubtitlerr/.team/review/20261228-review-all-lines/`.

Tests first. Before finishing, run `procoder format` on this task file via a temp file, confirm `procoder check` shows 0 unformatted, and commit.

## Acceptance criteria

- [ ] All spoken lines of an episode can be listed and a non-queued line can be corrected, removed and restored, with API and web tests.
- [ ] The declare button confirms, is blocked with a reason while a queued line is open or a correction is not on screen, and marks every line checked.
- [ ] A later card change drops the declaration, shown on the page, with tests for an edit and for a pipeline change.
- [ ] A browser test covers the flow at 390 and 1440 px and screenshots are saved.
- [ ] `procoder check`, the Python suite and the web checks and tests pass.

## Evidence
