# fix: review queue and server correctness

Status: closed 2026-12-29
Created: 2026-12-29
Type: code
Assigned: coder (dubtitlerr-coder5), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: unresolved.py, review_server.py, decisions.py, web/, tests/
Review: full
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-batcha, branch fix/review-queue (stacked on fix/review-data, which is merging to main). Fix GitHub issues #364, #365, #378 and #381 (read each with gh issue view). Each fix lands with a test that fails without it. Do not edit files outside Owns. Do not tick acceptance boxes.

## Acceptance criteria

- [x] The issues are fixed with tests.
- [x] `procoder check` has no blocking finding.

## Evidence

<!-- close-gate:begin sha256=234765771ac2d66791fbf5b69c15633a46b9b80ccec3b36c4add90745fb311c5 -->

Head: 0b7e1e60f579ff61fd37989250d0456023e8154c
Criteria sha256: 29ffd58e0f43c6a64147ae7f8fe9b8c9720d15f7ac1c6e5169d7b670fde7b34d

- reviewer: dubtitlerr-reviewer; review_sha 0b7e1e60f579ff61fd37989250d0456023e8154c; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261229-review-queue/reviewer-0b7e1e6.json; findings: 0 blocker, 0 should-fix, 1 nit, 1 info
- critic: dubtitlerr-critic; review_sha 0b7e1e60f579ff61fd37989250d0456023e8154c; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261229-review-queue/critic-0b7e1e6.json; findings: 0 blocker, 0 should-fix, 3 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52578619310/job/162689342180 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52578619310/job/162689342492 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52578619310/job/162689341780 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/162689589327                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52578623511/job/162689345360 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52578623511/job/162689345779 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52578623511/job/162689345975 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52578623511/job/162689345649 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52578623511/job/162689345767 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52578623511/job/162689345777 |

<!-- close-gate:end -->

## Result

#364, #365, #378 and #381 are fixed on `fix/review-queue`, each with tests. The critic's two should-fix findings on 5242b704 (C1, C2) are fixed in a757f4b5 and the commit after it. The full Python suite and the procoder gate pass. Nothing is pushed.

### What changed

- `review_server.py`: `text`, `note` and `reason` must be strings or null on all four verdict paths (batch, single, shared, all-lines); the episode page takes rows and indexes from one read; declare and all-lines re-read the episode's queue; `/api/audio` accepts `line_start` to name the card.
- `decisions.py`: a huge integer `line_start` is a per-item error, not an `OverflowError`.
- `unresolved.py`: `--review` stores each answer or leaves the row pending; verdicts carry episode and line start; `row_starts` holds the scoping rule that the page and the CLI now share.
- `web/src/review.ts`, `web/src/App.svelte`: a staged Remove decides which occurrence is shown and played; accepted choices are unstaged after Save; Listen sends the card's start.
- Tests: `test_review_field_types.py`, `test_review_queue_changed.py`, `test_unresolved_cli_verdicts.py`, an addition to `test_review_workspace_audio.py`, `review.test.mjs`, `browser/review-occurrences.spec.ts`.

### Critic fixes

- C1: a queue row with source timing that matches no card now stays pending, in `--review` (`unresolved.py`, new `is_timed`) and in `/api/decide` (`review_server.py`, per-item error). This covers a timed row whose cards are all removed. A row with no timing still takes a verdict with no `line_start`.
- `test_queue_timing_that_matches_no_card_does_not_spill_onto_twins` asserted the old behaviour (an unmatched timed row saved with no `line_start`, which reaches both twins). It now asserts an error and a pending row.
- C2: clearing or replacing a staged Remove drops the clip when the shown occurrence changes (`web/src/App.svelte`, `releaseAudio`). A save already dropped it through the `stopAudio()` at the end of `save()`, but not when the reload after it failed; `save()` now releases it before the reload.
- `/api/shared` still records a verdict with no `line_start` for an episode with no matching card: a shared verdict covers every occurrence.
- C3 (queue cache filled outside the write lock) and C4 (`line_start=True` on a direct call, not reachable over HTTP) are unchanged.
- Verified: `tests/test_review_timed_row_scope.py` had 30 failing cases before the fix (its case for a row whose cards are all removed was added after it); the three new specs in `review-occurrences.spec.ts` failed on desktop and mobile before their fixes.
- Verified: `uv run --frozen --extra dev pytest -n 8`: 7798 passed, 1 skipped.
- Verified: in `web/`, `npm test` 131 pass, `npm run check` 0 errors and 0 warnings, `npm run format:check` clean, `npx playwright test` on every spec except `review-all-lines.spec.ts` (it overwrites the team screenshots): 300 passed. So `review-all-lines.spec.ts` has not run against these `App.svelte` changes.
- Verified: `procoder check --paths-from <files changed since 5242b704>`: 0 blocking, 0 unformatted.

### Evidence (first round)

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

- **Open question: how should a reviewer clear a timed row that matches no card?** The page fills a row's occurrences by text alone (`_decorate`, `card_starts`), so such a row can still show a text twin's cards. Accept, reject, force and correct are now refused for it; only Remove goes through. It stays open, and can keep an opted-in review hold in place until the queue is rebuilt.
- **Overwritten files:** the full Playwright run rewrote 38 untracked screenshots in the team folder `review/20261228-review-all-lines/` (`review-all-lines.spec.ts` writes there on every run). git cannot restore them.
- `settings_registry.py` (outside Owns) still calls `math.isfinite` on an unbounded integer, the same `OverflowError` #364 mentions.
- `changelog.d/` is outside Owns. Proposed `changelog.d/review-queue-correctness.md`:

  ```
  ### Fixed
  - The review API refuses a non-string `text`, `note` or `reason` instead of storing it as text.
  - `unresolved.py --review` no longer marks a row resolved without storing the answer.
  - An episode page loads after the pipeline changes its queue.
  - Removing one occurrence of a repeated line shows and plays the occurrence it removes, and leaves nothing staged after Save.
  - A queued line whose timing matches no card stays pending instead of taking a verdict for the whole episode.

  ### Contract changes
  - `/api/decide`, `/api/shared` and `/api/lines` return a per-item error for a non-string `text`, `note` or `reason`.
  - `/api/audio` accepts an optional `line_start`.
  - `/api/decide` returns a per-item error for a timed queue row that matches no card and has no `line_start`.
  ```

- The API docs (outside Owns) may need the two contract changes above.
- `ruff format --check` reports eight files this branch does not touch.
- This seat has no grant for the GitHub token (HTTP 403), so the issues were read from the public API without a credential.
