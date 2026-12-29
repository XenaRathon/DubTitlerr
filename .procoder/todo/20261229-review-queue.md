# fix: review queue and server correctness

Status: open
Created: 2026-12-29
Type: code
Assigned: coder (dubtitlerr-coder5), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: unresolved.py, review_server.py, decisions.py, web/, tests/
Review: full
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-batcha, branch fix/review-queue (stacked on fix/review-data, which is merging to main). Fix GitHub issues #364, #365, #378 and #381 (read each with gh issue view). Each fix lands with a test that fails without it. Do not edit files outside Owns. Do not tick acceptance boxes.

## Acceptance criteria

- [ ] The issues are fixed with tests.
- [ ] `procoder check` has no blocking finding.

## Evidence

## Result

#364, #365, #378 and #381 are fixed on `fix/review-queue`, each with tests. The full suite and the procoder gate pass. Nothing is pushed.

### What changed

- `review_server.py`: `text`, `note` and `reason` must be strings or null on all four verdict paths (batch, single, shared, all-lines); the episode page takes rows and indexes from one read; declare and all-lines re-read the episode's queue; `/api/audio` accepts `line_start` to name the card.
- `decisions.py`: a huge integer `line_start` is a per-item error, not an `OverflowError`.
- `unresolved.py`: `--review` stores each answer or leaves the row pending; verdicts carry episode and line start; `row_starts` holds the scoping rule that the page and the CLI now share.
- `web/src/review.ts`, `web/src/App.svelte`: a staged Remove decides which occurrence is shown and played; accepted choices are unstaged after Save; Listen sends the card's start.
- Tests: `test_review_field_types.py`, `test_review_queue_changed.py`, `test_unresolved_cli_verdicts.py`, an addition to `test_review_workspace_audio.py`, `review.test.mjs`, `browser/review-occurrences.spec.ts`.

### Evidence

Issues fixed with tests (verified):

- Each new test was run and seen to fail before its fix. The "Listen after removing the first occurrence" browser spec was checked by disabling the `line_start` parameter: it failed on desktop and mobile.
- `uv run --frozen --extra dev pytest -n 8`: 7767 passed, 1 skipped.
- In `web/`: `npm test` 131 pass, `npm run check` 0 errors and 0 warnings, `npm run format:check` clean, `npx playwright test` 302 passed (run before the last Python-only commit).

No blocking gate finding (verified):

- `procoder check --paths-from <changed files>` with `.venv/bin` on `PATH`: 0 blocking, 57 hygiene findings, none blocking.
- Bare `procoder check` reported "no changed files". With the system pytest on `PATH` the `--paths-from` run blocked on "python tests: FAILED (0 passed, 0 failed)".
- Without `--extra dev`, two tests failed in a `tests/test_review*.py` subset, also on the dispatch commit: `test_an_unset_token_is_generated_persisted_0600_and_required` and `test_deeply_nested_json_returns_400_on_all_routes`. Both pass in the full run above.

### Judgement calls

- #365: `verdict_owed` and punctuation `rejected_guard` rows now stay pending in `--review`, which has no way to clear them.
- #365: on a stale-proposal row, `k` keeps the earlier approved wording (stored as `correct`), or stores `reject` when there was none; `f` stores `force` on the new proposal. On `verdict_unfittable`, both answers store `reject`, as for `decision_unfittable`.
- #378: the issue also proposes dropping the cached queue when the file's mtime or size changes. Not done: the note above `_QUEUE_CACHE` records that a stat per episode costs about as much as the read. Episode-list counts can lag until the next walk or until the episode is opened.
- #381: the Listen/`line_start` change goes slightly past the issue: the page's occurrence numbers skip removed cards, so Listen played the wrong card after a removal.

### Escalations

- **Overwritten files:** the full Playwright run rewrote 38 untracked screenshots in the team folder `review/20261228-review-all-lines/` (`review-all-lines.spec.ts` writes there on every run). git cannot restore them.
- `settings_registry.py` (outside Owns) still calls `math.isfinite` on an unbounded integer, the same `OverflowError` #364 mentions.
- `changelog.d/` is outside Owns. Proposed `changelog.d/review-queue-correctness.md`:

  ```
  ### Fixed
  - The review API refuses a non-string `text`, `note` or `reason` instead of storing it as text.
  - `unresolved.py --review` no longer marks a row resolved without storing the answer.
  - An episode page loads after the pipeline changes its queue.
  - Removing one occurrence of a repeated line shows and plays the occurrence it removes, and leaves nothing staged after Save.

  ### Contract changes
  - `/api/decide`, `/api/shared` and `/api/lines` return a per-item error for a non-string `text`, `note` or `reason`.
  - `/api/audio` accepts an optional `line_start`.
  ```

- The API docs (outside Owns) may need the two contract changes above.
- `ruff format --check` reports eight files this branch does not touch.
- This seat has no grant for the GitHub token (HTTP 403), so the issues were read from the public API without a credential.
