# fix: apply and repair correctness

Status: closed 2026-12-29
Created: 2026-12-29
Type: code
Assigned: coder (dubtitlerr-coder4), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: review_apply.py, repair.py, tests/
Review: full
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-batchd, branch fix/apply-repair (stacked on fix/review-data, which is merging to main). Fix GitHub issues #361, #362, #363 and #366 (read each with gh issue view). Each fix lands with a test that fails without it. Do not edit files outside Owns. Do not tick acceptance boxes.

## Acceptance criteria

- [x] The issues are fixed with tests.
- [x] `procoder check` has no blocking finding.

## Evidence

<!-- close-gate:begin sha256=d86f94bab1db9b0901c6fbe3631b376fa3c7a37676bfbc382997fce7fa7155d9 -->

Head: ee323e6078e2269ff9629780bf3403d3a7808187
Criteria sha256: 29ffd58e0f43c6a64147ae7f8fe9b8c9720d15f7ac1c6e5169d7b670fde7b34d

- reviewer: dubtitlerr-reviewer; review_sha ee323e6078e2269ff9629780bf3403d3a7808187; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261229-apply-repair/reviewer-ee323e6.json; findings: 0 blocker, 0 should-fix, 2 nit, 1 info
- critic: dubtitlerr-critic; review_sha ee323e6078e2269ff9629780bf3403d3a7808187; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261229-apply-repair/critic-ee323e6.json; findings: 0 blocker, 0 should-fix, 2 nit, 4 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52599564075/job/162761651199 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52599564075/job/162761651290 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52599564075/job/162761650833 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/162761992877                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52599573519/job/162761672296 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52599573519/job/162761672359 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52599573519/job/162761671806 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52599573519/job/162761672734 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52599573519/job/162761672909 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52599573519/job/162761672570 |

<!-- close-gate:end -->

## Result

#361, #363 and #366 meet their issues' criteria. #362 meets its criterion for the repair window only: an Apply between repair and mux can still race (escalation 1). Not pushed, no PR.

### What changed

- `review_apply.py`: one rule for which rulings reach a card (`text_visible_store`, `episode_card_ruling`, `episode_store`), used by Apply and the page plan (#361); the pending marker is written before anything is changed, and again after the stamp is dropped (#363); per-episode lock, Apply refuses while it is held (#362).
- `repair.py`: the run drops other episodes' rulings when it loads the store, and the skipped-card fallback uses the same rule (#361); repair holds the episode lock (#362); a re-run that judged nothing no longer rewrites the srt (#366).
- `tests/test_apply_repair_correctness.py`: new tests for all four.
- Review fix `46c2268c` (reviewer F1): an episode-scoped ruling no longer reaches another episode through a queue row naming the same pair. Also fixed, not in the review: repair's model loop matched by text and ignored scope (`decisions.lookup`, `for_orig`), so another episode's `correct`, `force` or `reject` reached this card.
- Existing tests with a reversed expectation: the queue-correction test in `test_review_all_lines.py` (a sibling episode now stays unchanged; renamed), and the no-stamp-identity test in `test_stale_republish.py` (Apply now refuses).
- Also reversed: B3 in `test_repair.py` (`71a06e6b`, an earlier review round) required a third episode to take another episode's ruling; it now takes neither. The brief's "a scoped ruling must never reach another episode's card" overrides it. My own `test_an_exact_pair_in_this_episodes_queue_applies...`, which encoded F1, is replaced.
- Other existing fixtures gained the video identity or pending marker that a delivered or generated episode has.
- Critic C1, `1bf20e26`: the #366 guard counts every target the model did not judge (no anchor, empty reply, backend unreachable), whichever bucket a ruling then puts it in (rescued, unfittable, owed). `03426b45` updates the older comment above it.
- One exception to C1: a run where **every** target was rescued still rewrites. No target falls back to raw ASR, and refusing would hold back the reviewer's wording (`test_an_unjudged_rerun_whose_every_target_has_human_wording_still_rewrites`).
- Critic C2, `1bf20e26`: a pending marker lost on the second write is now a `warning` on the Apply result. The CLI now logs Apply warnings, so it also prints the unmatched-removal and unmatched-restore ones it used to drop.
- Critic C3, `1bf20e26`: `plan_lines` judges rulings against the queue it is given.

### Evidence

New tests seen failing before their fix (**verified**):

| Issue         | Commit                 | Failed first                                                        |
| ------------- | ---------------------- | ------------------------------------------------------------------- |
| #361          | `08f8b7ff`             | 4 (Apply and repair, `correct` and `force`)                         |
| #361 (review) | `46c2268c`             | 7 in `test_apply_repair_correctness.py`, plus the reversed B3 test  |
| #363          | `06d3dde0`, `68fe1683` | 3, then 1 for the marker being cleared mid-Apply                    |
| #362          | `df9cbcd7`             | 2 (Apply called from inside repair's model call; unlockable folder) |
| #366          | `e68831b5`             | 2 (all empty; empty plus no reference)                              |

Critic fix `1bf20e26`, seen failing before the change (**verified**): 8 tests (6 ruled-card cases, 1 unreachable among empty replies, 1 lost marker), and the C3 test separately once its fixture used a show-wide ruling. The two "still rewrites" tests are guards on the new condition, not regression tests.

- The page shows the Apply error: `test_the_review_page_gets_the_marker_error_from_apply`, and `web/src/App.svelte:255-256` throws on any `result.error`.
- Suite on the project venv (Python 3.13): `PATH=/home/xena/work/dubtitlerr/DubTitlerr/.venv/bin:$PATH PYTEST_XDIST_AUTO_NUM_WORKERS=8 python -m pytest -q` exited 0 (rerun on the final tree).
- On system Python 3.14, 3 tests fail and pass on the venv: `test_deeply_nested_json_raises_value_error_not_recursion_error`, `test_deeply_nested_json_returns_400_on_all_routes`, `test_publisher_processes_every_show_when_ffmpeg_reads_stdin`.
- Gate: the same `PATH` and worker prefix on `procoder check --paths-from <(git diff --name-only 1b92bebc -- '*.py')` gave 11 clean, 0 blocking, exit 0 on `03426b45`. A bare `procoder check` sees no changed files after the commits.
- `ruff check .` passed, and `ruff format --check` passed on the changed files.

### Escalations (1-5 and 7 outside `Owns:`)

1. **#362 is partly open.** The signs and mux steps do not take the lock; that needs `merge_pass.sh` / `mux.py`, including the issue's second guard on stamping. Keep #362 open or file a follow-up.
2. **A scoped ruling can still reach another episode through `mux.py:1180`:** re-delivering a deleted sidecar with no repair summary uses unscoped `corrected_text` / `forced_text`. "Never" holds for Apply, the page plan and repair, not for this path.
3. `tools/export_subtitles.py:797` and `tools/export_reviewed.py:68` still match by text alone, so they can count another episode's scoped ruling here (**unverified**, from reading the matching lines only).
4. **Docs now wrong:** `docs/review-api-v1.md:99` and `docs/wiki/How-To-Guides.md:511` say queue verdicts stay show-wide. The `corrected_text` docstring (`decisions.py:1120`) says the same. Check `docs/wiki/Why-It-Works-This-Way.md:230` and `web/src/App.svelte:1738` too.
5. **A `changelog.d` fragment is needed:** queue verdicts no longer reach other episodes, and leaked corrections revert on the next rebuild; two new Apply refusals; a new `<stem>.dubtitles.episode.lock` file beside each episode's outputs (perhaps under Contract changes).
6. **A refused #366 re-run repeats queue rows** (inside `Owns:`, not fixed; critic C5): two runs on one all-empty episode gave 1 then 2 `llm_empty` entries (**verified** by script). `verdict_owed` and `verdict_unfittable` rows are recorded before the guard too (**unverified**, from reading the code).
7. **This worktree has no `.venv`,** so a gate run here without the `PATH` prefix uses system Python 3.14 and blocks on the 3 tests above.
8. **The wider #366 guard can hold a correction back:** an episode with prior repairs, no anchor, and a mix of ruled and unruled targets is now refused on every pass. The human wording is not delivered through repair until an anchor exists or `unanchored_repair` is set. This follows from counting ruled targets.
9. **Rest of critic C2:** between the stamp removal and the second marker write, `common.delivery_state` can still read the episode as awaiting regeneration. Closing that needs `common.py` (outside `Owns:`).
10. **Critic C4, not fixed:** Apply on a nonexistent stem under `OUTPUT_ROOT` leaves a new folder and an empty lock file (the critic's finding, not re-run here).

### CI after merging `main`

- Cause (**verified**): fixtures, not Apply. `test_review_apply_srt_write_normalizes_override_syntax` wrote a stamp with no `size`/`mtime`, and `web/tests/fixture_server.py` wrote neither a stamp nor a pending marker. Apply refuses both since #363. `common.write_stamp` and `scripts/migrate_write_v1_stamps.py` both record the identity.
- Fix: the two fixtures gained a delivery identity; no product code changed.
- After the fix: `python -m pytest -q` (project venv) exit 0; `npm run format:check`, `check`, `test`, `build` passed; `npm run test:browser` 318 passed (12 failed before); `ruff check .` clean; `procoder check` on the branch's Python files, 0 blocking.
