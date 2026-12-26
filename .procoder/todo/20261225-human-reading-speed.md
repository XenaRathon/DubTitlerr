# fix: a person's wording is not refused for reading speed (#309)

Status: open
Created: 2026-12-25
Type: code
Review: full
Route: liaison
Assigned: coder@pi OpenDesign 1214 (code-coder), reviewer: (code-critic), critic: (code-critic2)
Reason: core coder, fresh since the 18:40 restart. Full review: it changes what the unattended repair run writes into subtitles. Ships as 0.5.2; merge only after the v0.5.1 tag exists.
Owns: repair.py, card_split.py, review_apply.py, reflow.py, generate.py, review_server.py, decisions.py (comments only), their tests, docs/wiki/Reference.md, docs/wiki/How-To-Guides.md, docs/AGENT-GUIDE.md, changelog.d/, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-cps, branch `fix/human-reading-speed` (from origin/main)

## Description

Issue #309. The user's decision (2026-12-25): wording a person typed or forced (`correct`, `force`) may exceed the reading-speed limit (`reflow.MAX_CPS`). A correction has to say what the audio says, so it cannot be shortened. The line length, line count and card character limits stay.

Today `repair.fits_card` refuses such wording, `card_split.find_legal_split` cannot help (splitting does not lower reading speed), and the original, wrong text stays on screen flagged `decision_unfittable` or `verdict_unfittable`.

Real case, to mirror with your own sentence in the test: a 1.797 s card holding 34 characters (already over the limit, 18.9 cps) gets a `correct` wording of 38 characters on one line (21.1 cps). The next card starts at the minimum gap.

Start from the callers of `fits_card`, `find_legal_split` and `reflow.layout_faults` (`repair.py`, `review_apply.py`, `generate.py`, `review_server.py`). Edit only the files the trace shows need it. Open PRs #291 and #294 also touch `review_apply.py` / `review_server.py`, so keep the change there small.

Untouched: card timing, machine proposals, `accept` and `reject` handling, `TEXT_VERSION`, `TRANSCRIBE_VERSION`.

## Acceptance criteria

- [ ] A `correct` or `force` wording that fails only on reading speed ships verbatim on its card, without a split, from every writer of the shipped subtitle (`repair.process` verdict path, both `apply_human_text` paths, `review_apply.apply_episode`), and no unfittable entry is recorded for it. A test for this fails without the fix.
- [ ] Line length, line count and card character limits still apply: a too-long wording is split in two, the halves are not refused for reading speed, a split that passes every limit is still preferred (cards that split today produce the same output), and with no split passing length and `MIN_DUR` the original stays and is flagged as before.
- [ ] Machine proposals, `accept` and `reject` behave as before, shown by tests.
- [ ] Nothing downstream refuses, retimes or drops a card shipped this way (publish gate, QC, mux, publisher), and a second rebuild writes the same output. Result names what was traced.
- [ ] The wiki, agent guide and code comments that say nothing overrides the card fit are corrected, and a `changelog.d/` fragment is added.
- [ ] `procoder check` and the test suite pass.

## Evidence

## Result
