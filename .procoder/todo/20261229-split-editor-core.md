# feat: split editor core (part 1 of 3)

Status: closed 2026-12-29
Created: 2026-12-29
Type: code
Assigned: coder (dubtitlerr-coder4), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: split_edit.py (new), tests/test_split_edit.py (new), Dockerfile.builder, Dockerfile, changelog.d/
Review: full
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-split, branch feat/split-editor-core. GitHub issue #308 with all its decision comments (gh issue view 308 --comments). Part 1 is pure logic in a new module; part 2 (storage, apply, API) and part 3 (page) come later. Do not edit review_apply.py, review_server.py, repair.py, decisions.py (open branches change them); read them to match how cards, card limits (line length, line count, characters per card; a person's correction may exceed reading speed) and word timings are represented.

Provide: (1) split one card into two or more parts, each with its own text and times, using the card's time plus the silent gap on either side, never overlapping a neighbour; split points and times prefilled from word timings and caller-adjustable. (2) Move a word or two from a card to the previous or next card; the time boundary between those two cards moves with the words, no other card changes, and the joined card must still meet the limits. (3) Validation that returns which rule fails, for the page to show. In Result, propose how part 2 should store these edits (keyed like removals and one-card corrections, by episode, card timing and text), how they survive a re-run, and how they interact with the "fully reviewed" mark. A new module must be listed in the Dockerfiles that copy modules.

## Acceptance criteria

- [x] Split and word-move functions with tests covering gaps, neighbours, limits and missing word timings.
- [x] `procoder check` has no blocking finding.

## Evidence

<!-- close-gate:begin sha256=2a4482be35337a1b52d3865a04ff97d298e333da8f6d6c514b64fafcfe5dfab5 -->

Head: 8d81e98249f5cf3e25e9259a6cedbf8d4afae494
Criteria sha256: 9fa85c1b626641479c7a0d0f6f2af297d0730799d3b963f50ee395e71246138c

- reviewer: dubtitlerr-reviewer; review_sha 8d81e98249f5cf3e25e9259a6cedbf8d4afae494; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261229-split-editor-core/reviewer-8d81e98.json; findings: 0 blocker, 0 should-fix, 1 nit, 0 info
- critic: dubtitlerr-critic; review_sha 8d81e98249f5cf3e25e9259a6cedbf8d4afae494; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261229-split-editor-core/critic-8d81e98.json; findings: 0 blocker, 0 should-fix, 2 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52604781133/job/162779603627 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52604781133/job/162779603705 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52604781133/job/162779603342 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/162779992789                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52604786732/job/162779619861 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52604786732/job/162779620121 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52604786732/job/162779620246 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52604786732/job/162779620422 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52604786732/job/162779620242 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52604786732/job/162779620247 |

<!-- close-gate:end -->

## Result

The split and word-move core is in place and committed on `feat/split-editor-core` (not pushed), with the findings of both reviews of `af84aa49` addressed in `19a93b4b`. Nothing calls it yet. The acceptance boxes are left for close.

### What changed

- `split_edit.py` (new): `window`, `split_card` and `move_words` (prefills), `check_split` and `check_move` (which rule fails, and on which part).
- `tests/test_split_edit.py` (new): 88 cases.
- `Dockerfile.builder`: `split_edit.py` added to the module `COPY`.

### Interface for parts 2 and 3

- `split_card(card, previous, following, words=, text=, cuts=, audio_duration=)` returns `{parts, window, timing}`. `timing` is `words` or `proportional` (estimated by character count), so the page can say which.
- `move_words(left, right, count, "next"|"previous", words=)` returns `{cards, failures, timing}`.
- Failure rules: `empty_text`, `bad_time`, `under_min_dur`, `over_line_len`, `over_chars`, `parts_overlap`; split also `too_few_parts`, `overlaps_previous`, `overlaps_next`; move also `over_max_dur`, `outer_time_changed`. Reading speed is never a failure. `over_lines` is reserved: text is rewrapped to two lines first, so it is never returned.
- A request that cannot be built or checked raises `EditError` with `rule` `bad_cut`, `bad_count`, `bad_direction` or `bad_time` (a card or bound given as it stands has no finite number for a time). Bad times on submitted parts are returned as `bad_time` failures.

### Evidence

- **Split and word-move tests (gaps, neighbours, limits, missing word timings):** tests written first and seen failing (the 1 ms short card and the no-room-anywhere split passed before the review fixes and are regression guards); `python -m pytest tests/test_split_edit.py` gives 88 passed. Full suite on `19a93b4b` with `PYTEST_XDIST_AUTO_NUM_WORKERS=8`: 8106 passed, 1 skipped, exit 0. It prints a thread-exception warning from `tests/test_repair_transport_retry.py:267`, a file this branch does not touch.
- **`procoder check`:** `printf 'split_edit.py\ntests/test_split_edit.py\nDockerfile.builder\n' | PATH=../DubTitlerr/.venv/bin:$PATH PYTEST_XDIST_AUTO_NUM_WORKERS=8 procoder check --paths-from -` exits 0: 2 clean, 0 unformatted, 0 unchecked, 1 out of scope (`Dockerfile.builder`), 0 blocking. A logging shim on `semgrep` showed the gate calling it on the three files, exit 0 (semgrep 1.182.0). Without the `.venv/bin` entry the same command fails with `python tests: FAILED`, so the Python tests are part of this run.
- **Randomised check** (throwaway script, 150,000 splits and 150,000 estimated moves on millisecond times, weighted to exact minimum room and very short cards): no short or inverted part where the card had room, nothing outside the window, no outer-time change, and no inverted card on a move where the pair spanned over 90 ms.
- **Unverified:** word matching against a real conf/words pair; the repo has no such fixture. The case found by reading (conf source times are rounded to ms, `generate.py:1396`; word times are not) is tested.

### Proposal for part 2

1. **Store:** a new `card_edits` list in the show store, apart from `decisions`. One entry per edited group of raw conf.json cards (one for a split, two for a move): `{episode, sources: [{orig, line_start, line_end}], results: [{start, end, text}], at}`. Match each source by `decisions.card_identity` (episode, text, start, end).
2. **Re-edit** (split, then move on a part): replace the group's entry with the final results. A move that joins two groups merges them into one entry.
3. **Re-run:** apply at subtitle write time in both `repair.py` and `review_apply.apply_episode`; never write conf.json. If any source has no unique match, apply nothing from the entry and reopen it, as unmatched removals do.
4. **Precedence:** the edit carries the final text, so at apply time `card_edits` override both earlier one-card corrections on its sources (clear their `card_rulings`) and show-wide `decisions` entries. A later removal or correction of one result updates that entry.
5. **Validation at apply:** build neighbours from the cards as they will ship (after other edits and removals), recompute `window()` and re-run the checks. Do not trust bounds sent by the page. Otherwise two splits can claim the same gap.
6. **Fully reviewed:** `review_record.reconcile` matches lines on start, end and text, so new parts get new IDs, start unchecked and drop the declaration. I propose keeping that for part 2: the person can declare again. If parts should inherit "checked", use the existing `split` / `move_words` op shapes and child IDs, but not `submit_proposal`, which holds a change to a checked line until a second peer confirms.
7. **Work needed in existing code:** `review_apply._missing_on_disk` joins every cue overlapping the original card's time, so after a move or a split into a gap it would report the edit as missing; it needs one expectation per result card. `plan_lines` must list parts as separate cards. The two subtitle writers already loop over any number of pieces (`repair.py:2141`, `review_apply.py:106`).

### Escalations

- **Judgement call:** I added `over_max_dur` for a joined card longer than 7 s (a move across a long silence), which is not one of the three card limits in the task. Split parts that use a long gap have no such rule.
- **Judgement call:** the card giving up words is not blamed for a text limit it already broke; `under_min_dur` is always checked.
- **Outside `Owns:`:** `card_split.card_words` callers pass times straight from conf.json, so the same rounding can drop an edge word there (read from the code, not reproduced).
- **Review environment:** this worktree has no `.venv`, so a seat that runs the gate without the main checkout's `.venv/bin` on `PATH` gets `python tests: FAILED`; the critic also reported semgrep missing from its `PATH`.
- **Access:** `with-secret GH_TOKEN=GITHUB_PAT` returned 403 for this seat. I read issue #308 and its comments through GitHub's public API without a token.
- There is no plain `Dockerfile` in the repo, only `Dockerfile.builder`.
- No `changelog.d/` fragment: nothing is user-visible until the page exists.
