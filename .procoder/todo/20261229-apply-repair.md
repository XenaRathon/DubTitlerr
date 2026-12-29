# fix: apply and repair correctness

Status: open
Created: 2026-12-29
Type: code
Assigned: coder (dubtitlerr-coder4), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: review_apply.py, repair.py, tests/
Review: full
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-batchd, branch fix/apply-repair (stacked on fix/review-data, which is merging to main). Fix GitHub issues #361, #362, #363 and #366 (read each with gh issue view). Each fix lands with a test that fails without it. Do not edit files outside Owns. Do not tick acceptance boxes.

## Acceptance criteria

- [ ] The issues are fixed with tests.
- [ ] `procoder check` has no blocking finding.

## Evidence

## Result

#361, #363 and #366 meet their issues' criteria. #362 meets its criterion for the repair window only: an Apply between repair and mux can still race (escalation 1). Not pushed, no PR.

### What changed

- `review_apply.py`: one rule for which rulings reach a card (`text_visible_store`, `episode_card_ruling`), used by Apply and the page plan (#361); the pending marker is written before anything is changed, and again after the stamp is dropped (#363); per-episode lock, Apply refuses while it is held (#362).
- `repair.py`: the skipped-card fallback uses the same rule (#361); repair holds the episode lock (#362); a re-run that judged nothing no longer rewrites the srt (#366).
- `tests/test_apply_repair_correctness.py`: new tests for all four.
- Existing tests with a reversed expectation: the queue-correction test in `test_review_all_lines.py` (a sibling episode now stays unchanged; renamed), and the no-stamp-identity test in `test_stale_republish.py` (Apply now refuses).
- Other existing fixtures gained the video identity or pending marker that a delivered or generated episode has.

### Evidence

New tests seen failing before their fix (**verified**):

| Issue | Commit                 | Failed first                                                        |
| ----- | ---------------------- | ------------------------------------------------------------------- |
| #361  | `08f8b7ff`             | 4 (Apply and repair, `correct` and `force`)                         |
| #363  | `06d3dde0`, `68fe1683` | 3, then 1 for the marker being cleared mid-Apply                    |
| #362  | `df9cbcd7`             | 2 (Apply called from inside repair's model call; unlockable folder) |
| #366  | `e68831b5`             | 2 (all empty; empty plus no reference)                              |

- The page shows the Apply error: `test_the_review_page_gets_the_marker_error_from_apply`, and `web/src/App.svelte:255-256` throws on any `result.error`.
- Suite: `PYTEST_XDIST_AUTO_NUM_WORKERS=8 pytest` gave 7726 passed, 1 skipped.
- Gate: `procoder check --paths-from <branch diff>` gave 10 clean, 0 blocking. A bare `procoder check` saw no changed files after the commits.
- `ruff check .` passed, and `ruff format --check` passed on the changed files.

### Escalations (all outside `Owns:`)

1. **#362 is partly open.** The signs and mux steps do not take the lock; that needs `merge_pass.sh` / `mux.py`, including the issue's second guard on stamping. Keep #362 open or file a follow-up.
2. **`mux.py:1180` still has the #361 leak:** re-delivering a deleted sidecar with no repair summary uses unscoped `corrected_text` / `forced_text`.
3. `tools/export_subtitles.py:797` and `tools/export_reviewed.py:68` still match by text alone, so they can count another episode's scoped ruling here (**unverified**, from reading the matching lines only).
4. **Docs now wrong:** `docs/review-api-v1.md:99` and `docs/wiki/How-To-Guides.md:511` say queue verdicts stay show-wide. Check `docs/wiki/Why-It-Works-This-Way.md:230` and `web/src/App.svelte:1738` too.
5. **A `changelog.d` fragment is needed:** queue verdicts no longer reach other episodes, and leaked corrections revert on the next rebuild; two new Apply refusals; a new `<stem>.dubtitles.episode.lock` file beside each episode's outputs (perhaps under Contract changes).
6. **A refused #366 re-run repeats queue rows:** two runs on one all-empty episode gave 1 then 2 `llm_empty` entries (**verified** by script).
