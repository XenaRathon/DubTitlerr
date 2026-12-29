# fix: a waiting proposal cannot block a checked line for ever

Status: closed 2026-12-29
Created: 2026-12-29
Type: code
Assigned: coder (dubtitlerr-coder5), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: review_record.py, tests/, changelog.d/
Review: full
Route: none

## Description

Checkout the DubTitlerr-b360 worktree, branch fix/waiting-proposals from origin/main. Fix GitHub issue #360. The fix lands with a test that fails without it. Do not edit files outside Owns. Do not push. Do not tick acceptance boxes.

## Acceptance criteria

- [x] The issue is fixed with tests.
- [x] `procoder check` has no blocking finding.

## Evidence

<!-- close-gate:begin sha256=2051cc3ddf97ffc944fae2a58220eecc8abbddfec19fdf051f5520ecdc290548 -->

Head: 24f98a44258c1f3e89523ab363ae2d88c38d75a7
Criteria sha256: 5a9ef29f850d354e3cfda0b8a2b9bc1d1789ab073075552ad70079a7e6c32621

- reviewer: dubtitlerr-reviewer; review_sha 24f98a44258c1f3e89523ab363ae2d88c38d75a7; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261229-waiting-proposals/reviewer-24f98a4.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info
- critic: dubtitlerr-critic; review_sha 24f98a44258c1f3e89523ab363ae2d88c38d75a7; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261229-waiting-proposals/critic-24f98a4.json; findings: 0 blocker, 0 should-fix, 1 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52634032992/job/162879246069 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52634032992/job/162879245737 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52634032992/job/162879246209 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/162879502370                         |
| docs-drift                      | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52634037542/job/162879255183 |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52634037629/job/162879255783 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52634037629/job/162879256050 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52634037629/job/162879256153 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52634037629/job/162879256308 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52634037629/job/162879256123 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52634037629/job/162879256212 |

<!-- close-gate:end -->

## Result

**Critic REJECT of `313711c7` (C1, C2, N3) is fixed in `60547de5`.** The 1 MiB limit is now measured on the serialized file (`dumps_record()` bytes), so `validate_record` refuses any record that could not be written, and old-base proposals are dropped when an unchecked edit, a new proposal, `reconcile` or `declare_reviewed` would overfill it. This supersedes the `review_record.py` statements in the older text below. Not pushed.

- **verified:** 5 new tests fail against `313711c7:review_record.py` and pass now: C1 and N3 `test_stale_proposals_are_dropped_when_the_written_file_would_be_too_large`; C2 `test_an_unchecked_edit_drops_stale_proposals_that_no_longer_fit`; also the `reconciliation`, `declaring` and `cannot_be_written_to_the_file_is_refused` tests.
- **verified:** full suite exit 0 (`PYTEST_XDIST_AUTO_NUM_WORKERS=8`, the known `test_repair_transport_retry.py` thread warning). `ruff check .` passed. `procoder check` on the four changed files, with the `DubTitlerr-alllines` venv on `PATH`: 0 blocking.
- The confirmation path is unchanged: confirming removes a proposal larger than what it adds, so the file only shrinks.
- `docs/review-record-format.md` (outside `Owns:`, as before): the one old-base bullet now matches the behaviour.

All four of #360's criteria are met. Reviewer findings F1, N1 and N2 are fixed in commit `6dabd7d7`; `review_record.py` is unchanged since `2828bbd9`. The issue asked for a decision and none was recorded, so the rule below is my choice and needs confirming. Not pushed, no PR.

| #360 criterion                                    | State                                                                                                                                                                  |
| ------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Rule written into the record's spec               | `docs/review-record-format.md`, section "Waiting proposals"                                                                                                            |
| Stale or abandoned proposal cannot block for ever | `test_an_abandoned_proposal_stops_blocking_its_line_after_it_expires`, `test_a_proposal_dated_in_the_future_does_not_block`, the two clock-skew boundary tests         |
| One peer cannot use up the pending capacity       | `test_one_peer_cannot_take_the_whole_pending_queue`, `test_one_peer_cannot_fill_the_record_with_large_proposals`, `test_one_peers_proposals_are_limited_in_total_size` |
| Tests for blocked-line and full-record cases      | The expiry test above, `test_a_record_full_of_expired_proposals_accepts_a_new_one`, `test_a_record_full_of_stale_proposals_accepts_a_new_one`                          |

### What changed

- `review_record.py`: a pending proposal is live for 30 days; an expired or future-dated one neither blocks nor can be confirmed; 16 live proposals and 64 KiB per peer (`PendingLimitError`); old-base proposals are dropped when the record is full; `prune_stale_pending(record, at)` also drops expired ones. No new record field. The rule is written in the module docstring.
- `tests/test_review_record.py`: 12 new test cases, 4 of them added for N1 and N2.
- `docs/review-record-format.md`: the waiting-proposal rule and its numbers; three older sentences corrected to match.
- `changelog.d/waiting-proposals.md`: one `### Fixed` entry.

### Evidence

- **verified:** the first 8 tests failed before the fix.
- **verified:** N1: with the skew allowance replaced by `timedelta(0)`, both `test_a_proposal_dated_within_the_clock_skew_still_blocks` cases fail. N2: with `[*own, entry]` replaced by `[entry]`, `test_one_peers_proposals_are_limited_in_total_size` fails. Code restored; `git diff bae99a29 --stat` lists no change to `review_record.py`.
- **verified:** full suite, `PYTEST_XDIST_AUTO_NUM_WORKERS=8 python -m pytest -q` with the Python venv of the `DubTitlerr-alllines` worktree, exit 0. It printed the known thread warning from `tests/test_repair_transport_retry.py`, which this change does not touch.
- **verified:** `procoder check` on the staged files: 2 clean, 0 unformatted, 0 blocking.
- **verified:** `ruff check .` and `ruff format --check` on the two Python files passed.

### Escalations

1. **Confirm the rule and its numbers:** expiry (30 days) plus per-peer limits (16, 64 KiB), rather than withdrawal or competing proposals. The format has no record owner to override with, and the format research recommends one pending proposal per line. Tradeoff: a wrong first proposal still blocks a different fix to that line for up to 30 days, including the proposer correcting their own typo. The choices are 30 days, a shorter expiry, or also letting a proposer replace their own proposal (not implemented).
2. **Design note outside `Owns:`.** The published spec is updated. `.team/research/checked-lines-format.md` still lacks the rule; the section "Waiting proposals" in `docs/review-record-format.md` can be copied into it.
3. **For the future caller:** `at` must come from the publisher's clock. A contributor-supplied time could expire other people's proposals.
4. **Limit of the fix:** peer tokens are cheap to mint, so someone using several can still fill the record, or resubmit after expiry, until relay rate limits exist.
5. **Access:** this seat has no grant for `GITHUB_PAT` (403); the public issue was read through the unauthenticated API.
6. **Task header:** `Owns:` in this file does not list `docs/review-record-format.md`; I edited it on the brief's instruction that it had been added.
