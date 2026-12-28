# feat(review): show all lines and declare reviewed, phase 2 (#270)

Status: open
Created: 2026-12-28
Type: code
Review: full
Route: none
Assigned: coder (dubtitlerr-coder2), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Reason: step 1 of the approved 0.6.0 order (#320).
Owns: mux.py, card_fit.py, repair.py and Dockerfile.builder (the shared fit check; approved by the lead 2026-12-28), review_server.py, review_auth.py, review_apply.py, decisions.py, review_record.py (only if a gap needs it), web/src/, web/tests/, tests/, docs/review-api-v1.md, docs/wiki/How-To-Guides.md, changelog.d/, this file (Result only)
Checkout: /home/xena/work/dubtitlerr/DubTitlerr-alllines (worktree, branch `feat/review-all-lines`, from origin/main)

## Description

Continues `.procoder/todo/20261228-review-all-lines.md`, which holds the description, the user's binding decisions, the 2026-12-28 stale-change decision and the earlier review history. Read it and the repo AGENTS.md first. This phase finishes the branch from 57655d4e: fix findings M1-M4 of `.team/reviews/20261228-review-all-lines/critic-57655d4.json`. Discard only deletes the stale entry; `can_declare` is computed in one place from the saved changes that still match a card compared with what was last applied.

**User pre-approval (2026-11-20, standing):** extra review rounds are approved, past two rejections too.

## Acceptance criteria

- [ ] All spoken lines of an episode can be listed and a non-queued line can be corrected, removed and restored, with API and web tests.
- [ ] The declare button confirms, is blocked with a reason while a queued line is open or a correction is not on screen, and marks every line checked.
- [ ] A later card change drops the declaration, shown on the page, with tests for an edit and for a pipeline change.
- [ ] A browser test covers the flow at 390 and 1440 px and screenshots are saved.
- [ ] `procoder check`, the Python suite and the web checks and tests pass.

## Evidence

## Result

Fixed critic findings M1-M4 from commit 57655d4e on `feat/review-all-lines`; phase 1's all-lines listing, declaration, browser flow and screenshots still pass unchanged.

- **M1 — one `can_declare` rule, Discard only deletes the stale entry.** `POST /api/discard` no longer pops `review_applies`; it only removes the stale saved change. `plan_lines()` computes the declaration blocker in one place: it compares the saved corrections/removals that still match a card with the `saved_changes` list (kind, episode, original text, start/end, saved text) stored by the last Apply, ignoring applied entries whose card vanished; the on-disk `.srt` stays the fallback for older installs with no record. A new/re-worded/reverted change (including a later show-wide decision) blocks with "not in the last Apply yet" and clears only after Apply; a plain card change drops the declaration without blocking when no saved change differs. Tests cover stale correction and removal discard on a reverted show-wide decision (Apply record kept, blocker kept until Apply), removing a corrected card after Apply, and a later show-wide edit on a card with and without a card-scoped ruling.
- **M2 — source timing fallback shared.** `repair._card_ruling()` now takes `source_start=decisions.card_source_times(c)[0]`, matching `mux.py` for cards with explicit `source_start: null`; covered by a repair/mux agreement test.
- **M3 — stale blocker grammar.** The message now reads "1 stale saved change no longer matches a card" (plural "2 stale saved changes no longer match a card"); covered by a test.
- **M4 — removal supersedes its card-scoped correction.** `decisions.record_removal()` clears earlier `card_rulings` on the same card, so removing a corrected card leaves no hidden ruling, a later pipeline change lists only the removal as stale, and restoring a card that never changed shows its original text; covered by two tests.
- **Docs and changelog.** `docs/review-api-v1.md`, `docs/wiki/How-To-Guides.md` and `changelog.d/review-all-lines.md` document the `saved_changes` Apply record comparison, that Discard never removes the Apply record, and that removal supersedes a card-scoped correction.

Evidence:

- `cd DubTitlerr-alllines && .venv/bin/python -m pytest -o addopts= -q` — 7601 passed, 1 skipped in 85.43s (exit 0).
- `cd DubTitlerr-alllines && .venv/bin/python -m pytest -o addopts= -q tests/test_review_all_lines.py` — 57 passed (exit 0); related review/decisions files: 278 passed (exit 0).
- `cd DubTitlerr-alllines && PATH="$PWD/.venv/bin:$PATH" procoder check decisions.py review_apply.py review_server.py repair.py tests/test_review_all_lines.py docs/review-api-v1.md docs/wiki/How-To-Guides.md changelog.d/review-all-lines.md .procoder/todo/20261228-review-all-lines.md .procoder/todo/20261228-review-all-lines-2.md` — gate exit 0: 10 clean, 0 unformatted, 0 unchecked, 0 out of scope, 0 blocking hygiene findings (70 info).
- `cd DubTitlerr-alllines/web && npm run format:check && npm run check && npm test && npm run test:bundle && npm run build` — Prettier clean, svelte-check 0 errors/0 warnings, 129 node tests passed, bundle tests passed, build succeeded (exit 0).
- `cd DubTitlerr-alllines/web && npx playwright test tests/browser/review-all-lines.spec.ts` — 8 passed at desktop 1440 and mobile 390 px; screenshots refreshed in `.team/review/20261228-review-all-lines/`.

M5 (info) is left as the binding user decision describes. M6 (info) audit was not changed.
