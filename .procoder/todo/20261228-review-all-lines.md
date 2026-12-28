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

## Result

Added a read-only all-lines view and local fully-reviewed declaration on top of `review_record.py`; nothing is published and no card splitting (#308) was attempted.

- **Show every spoken line and judge non-queued lines.** `plan_lines()` lists every dialogue card (signs/songs excluded) with its effective text, queued flag and fit state; `POST /api/lines` accepts, corrects or removes a non-queued line (queued/stale IDs refused) and the existing restore path brings a removed line back. The page adds **Show all lines** with Accept / Write correction / Remove line, **Removed lines** restore and the drop notice. New Python coverage is `tests/test_review_all_lines.py`; browser flow is `web/tests/browser/review-all-lines.spec.ts`.
- **Declaration and blockers.** `POST /api/declare` (confirmation in the page) is refused with `blocked_reason` while a queued line is open, a saved correction cannot fit its card and is not on screen, or the episode is already declared; otherwise `declare_reviewed()` marks every line checked in one write. `review_record.py` gained `set_checked()`, and the local record lives in the show decision store at `review_records["<show>/<season>/<episode>"]` with the install peer secret in `review_install_secret` beside `DECISIONS_DIR` (documented in `docs/review-api-v1.md` and `docs/wiki/How-To-Guides.md`).
- **Later changes drop the declaration.** Any further line edit or pipeline card change reconciles the record, clears `declared_reviewed`, stores a notice in `review_notices` and renders it on the page until redeclaration; tests cover an edit, a card change and unchanged lines keeping their IDs.
- **Read path stays model-free.** The card-fit check lives in shared `card_fit.py`, imported by both `repair.py` and `review_apply.py`; the review page never imports `repair` (`tests/test_deleted_sidecar.py::test_the_review_action_makes_the_sidecar_again_from_stored_data` regression) and a new test asserts both modules share the same `fits_card` object.
- **Web/docs.** UI styles and responsive layout added in `web/src/app.css` / `web/src/App.svelte`; labels tested in `web/tests/review.test.mjs`; API and how-to docs updated plus `changelog.d/review-all-lines.md`. Screenshots of the blocked, all-lines, declared, dropped and pipeline-change states at 390 and 1440 px are in `.team/review/20261228-review-all-lines/`.

Evidence:

- `.venv/bin/pytest -q tests/test_review_all_lines.py tests/test_review_workspace.py tests/test_review_remove_line.py tests/test_review_restore_line.py tests/test_review_record.py tests/test_decisions.py tests/test_review_apply.py` — passed (exit 0).
- `.venv/bin/pytest -q` — full Python suite passed (exit 0).
- `cd web && npm run format:check && npm run check && npm test && npm run test:bundle` — Prettier clean, svelte-check 0 errors/0 warnings, 128 node tests passed, bundle tests 4 passed.
- `cd web && npm run build && npx playwright test tests/browser/review-all-lines.spec.ts` — 2 passed (desktop 1440 and mobile 390), screenshots saved in `.team/review/20261228-review-all-lines/`.
- `cd web && npx playwright test tests/browser/review-all-lines.spec.ts tests/browser/review.spec.ts tests/browser/review-remove-line.spec.ts tests/browser/review-narrow.spec.ts tests/browser/review-save-error.spec.ts tests/browser/missing-sidecar.spec.ts tests/browser/brand.spec.ts tests/browser/sort.spec.ts` — 40 passed.
- `procoder format` (ruff) on changed Python files and `procoder format` on `docs/review-api-v1.md` and this task file — formatted; `PATH="$PWD/.venv/bin:$PATH" procoder check <all changed paths>` — 0 blocking, 0 unformatted; Python test leg passed.

Follow-up fixes in the same round:

- **No duplicate Correction row.** `App.svelte` shows the correction row only when `line.correction !== line.text`, so accepted repairs and applied corrections no longer repeat the line; unfittable corrections still show the attempted wording alongside the warning. The browser test asserts no row for accepted/effective lines and a row for the differing unfittable correction.
- **Declaration waits for the on-disk .srt.** `review_apply.plan_lines()` checks the existing `.srt` against saved human corrections and removals and reports `unapplied`; `_review_state()` blocks with “Saved corrections or removals are not on disk in the .srt yet; apply saved decisions before declaring”. Tests cover save-without-Apply then Apply → declare for both a correction and a removal. “Episode is already declared fully reviewed” is sentence-cased and asserted.
- **Shared fit check.** `card_fit.py` holds `fits_card`; `repair.py` and `review_apply.py` both import it, and `Dockerfile.builder` copies it. `tests/test_review_all_lines.py::test_repair_and_review_use_the_same_card_fit_check` pins the shared function.
- **Screenshots retaken.** The browser spec neutralises sticky/fixed chrome via CSSOM for the capture and asserts the computed positioning, then rewrites all five screenshot states at 390 and 1440 px in `.team/review/20261228-review-all-lines/`.
