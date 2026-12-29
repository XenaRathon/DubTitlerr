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

### PR #424 browser CI fix and stale-Discard treatment

- **Cause:** `web/tests/fixture_server.py` (from #270) created the extra `Neon Harbor - S01E03` "nothing to review" episode at server startup, so the dashboard fixture listed 5 episodes instead of its documented 4. All dashboard/shell `toHaveCount(4)` checks (table list, warming index, show filter, accessibility, scroll) received 5 and failed.
- **Fix:** the fixture server now creates S01E03 on demand through `POST /__test/empty-episode`, used only by the review-all-lines empty-toggle test, and reset removes it and clears `_STEMS_CACHE`. The dashboard fixture stays four episodes; dashboard and shell tests are unchanged.
- **Discard button:** `web/src/App.svelte` uses the existing design-system destructive class (`class="secondary danger discard-button"`, colour `var(--bad)`), so the stale-change Discard button is red on phone and desktop with no hardcoded colour. The stale-list browser flow now runs an axe WCAG 2.1 AA scan with the stale panel open and asserts no violations (contrast passes).

Evidence:

- `cd DubTitlerr-alllines/web && npx playwright test` — `296 passed (3.5m)` (desktop + mobile, includes dashboard, shell, review, review-all-lines).
- `cd DubTitlerr-alllines/web && npm run format:check && npm run check && npm test && npm run test:bundle && npm run build` — Prettier clean, svelte-check 0 errors/0 warnings, 129 node tests passed, bundle tests passed, build succeeded (exit 0).
- Screenshots `review-stale-1440.png` and `review-stale-390.png` refreshed in `.team/review/20261228-review-all-lines/` by the browser flow.

## Review

bc4dca2 reviewer @ dubtitlerr-reviewer: PASS, verdict file reviews/20261228-review-all-lines-2/reviewer-bc4dca2.json
criteria 5/5 met

1. [R1] `docs/review-api-v1.md:158` — nit: Stale doc sentence contradicts the phase-2 Discard behaviour and the doc's own earlier paragraph: lines 157-158 still read 'Discarding the last saved change also clears a stale Apply record for the episode so declaring is unblocked', whereas line 82 now says discarding never touches the Apply record and handle_discard (review_server.py:1759) leaves review_applies intact. Failure scenario: a reader of the stale-changes section expects the last Discard to clear review_applies and unblock declaring, but with another unapplied change still present declaring stays blocked and review_applies is unchanged. Rewrite lines 157-158 to say Discard removes only the named stale entry and declaring unblocks only once no stale entries remain and the saved changes matching a card are covered by the last Apply.
2. [R2] `tests/test_review_all_lines.py:337` — info: Removed or weakened tests audit (branch vs origin/main and phase 1 vs phase 2). Removed: none. No test file was deleted and no test function present on origin/main was removed (AST comparison: tests/test_bakeoff.py and tests/test_review_remove_line.py have 0 removed functions; tests/test_review_all_lines.py is new with 54 top-level test functions at bc4dca2; web/tests/review.test.mjs and browser spec only add cases). Modified pre-existing tests vs origin/main (not weakened): tests/test_bakeoff.py:1331 moves a fixture row from -0.1..2.0 to 6.5..8.0 so it does not collide with a duplicate start now refused by card_start_problem; tests/test_review_remove_line.py:931 extends twin_text to verdict in ('correct','accept') for the intentional C6 accept fix. Changed since 57655d4e (phase 2): no test function removed; 4 branch-internal tests had expectations updated — two Apply-after-card-change tests (lines 337 and 908) changed from expecting can_declare False to can_declare True after an unrelated pipeline card change when saved changes still match the last Apply (still assert declared_reviewed is None, i.e. the declaration drops; this is the intended new contract documented in docs and changelog), and K1(1)-(3) switched the asserted blocker text from 'last Apply' to 'discard before declaring' while keeping can_declare is False and handle_declare()['declared'] is False assertions.

bc4dca2 critic @ dubtitlerr-critic: PASS, verdict file reviews/20261228-review-all-lines-2/critic-bc4dca2.json
criteria 5/5 met
prior findings: R1 confirmed, R2 confirmed

1. [C1] `decisions.py:340` — nit: record_removal() calls _clear_card_rulings() unconditionally even though its docstring (decisions.py:597-600) says a non-card-scoped removal never runs it. Queue-side remove (review_server.py:1300) omits line_end, so _clear_card_rulings returns early at decisions.py:607. Reproduced live: correcting a non-queued card via Show all lines ('Yes.' -> 'Yes, sir.'), having a later run queue that same card, removing it from the repair queue, and restoring it brings 'Yes, sir.' back instead of 'Yes.' (and leaves a hidden card_ruling). Either guard line 340 with `if card_scoped:` to match the docstring, or pass the matched card's line_end from handle_decide_batch so M4 also covers queue removals.
2. [C2] `tests/test_review_all_lines.py:337` — info: Independent AST audit of removed or weakened tests agrees with R2's conclusion with one count correction (5 updated branch-internal tests, not 4). Against origin/main: no test file deleted, 0 test functions removed from tests/test_bakeoff.py or tests/test_review_remove_line.py (the two modified lines adjust a duplicate-start fixture row and include 'accept' for the C6 fix); tests/test_review_all_lines.py is new with 54 top-level test functions; web/tests/review.test.mjs only adds 2 tests. Against 57655d4e (phase 2): 0 test functions removed, 7 new tests added in tests/test_review_all_lines.py; 5 branch-internal tests had expectations updated — lines 337 and 908 flip can_declare from False to True on an unrelated pipeline card change when saved changes still match the last Apply (keeping declared_reviewed is None), and the 3 K1 tests (lines 941-1000) switch the asserted blocker substring from 'last Apply' to 'discard before declaring' (keeping can_declare is False and handle_declare()['declared'] is False).
3. [C3] `review_apply.py:479` — info: Phase 2 changes changes_sha256 in _apply_signature() from hashing raw expectation dicts to hashing _canonical_saved_changes(changes) strings. Reproduced live: a phase-1 review_applies record with no saved_changes list and non-empty expectations mismatches and blocks with 'not in the last Apply yet' until one Apply writes the new saved_changes format (safe, and phase 1 was never merged to main). Also note docs/review-api-v1.md:157-158 (confirmed R1) contradicts line 82 and handle_discard, and docs/wiki/How-To-Guides.md:501 could mention that discarding the last stale entry unblocks declaring only when saved changes match the last Apply.
