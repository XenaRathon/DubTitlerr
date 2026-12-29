# fix: a waiting proposal cannot block a checked line for ever

Status: open
Created: 2026-12-29
Type: code
Assigned: coder (dubtitlerr-coder5), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: review_record.py, tests/, changelog.d/
Review: full
Route: none

## Description

Checkout the DubTitlerr-b360 worktree, branch fix/waiting-proposals from origin/main. Fix GitHub issue #360. The fix lands with a test that fails without it. Do not edit files outside Owns. Do not push. Do not tick acceptance boxes.

## Acceptance criteria

- [ ] The issue is fixed with tests.
- [ ] `procoder check` has no blocking finding.

## Evidence

## Result

Three of #360's four criteria are met in commit `2828bbd9`; the spec criterion waits on the lead adding escalation 2 to the spec file. The issue asked for a decision and none was recorded, so the rule below is my choice and needs confirming. Not pushed, no PR.

| #360 criterion                                    | State                                                                                                                                         |
| ------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------- |
| Rule written into the record's spec               | Module docstring only; spec file pending                                                                                                      |
| Stale or abandoned proposal cannot block for ever | `test_an_abandoned_proposal_stops_blocking_its_line_after_it_expires`, `test_a_proposal_dated_in_the_future_does_not_block`                   |
| One peer cannot use up the pending capacity       | `test_one_peer_cannot_take_the_whole_pending_queue`, `test_one_peer_cannot_fill_the_record_with_large_proposals`                              |
| Tests for blocked-line and full-record cases      | The expiry test above, `test_a_record_full_of_expired_proposals_accepts_a_new_one`, `test_a_record_full_of_stale_proposals_accepts_a_new_one` |

### What changed

- `review_record.py`: a pending proposal is live for 30 days; an expired or future-dated one neither blocks nor can be confirmed; 16 live proposals and 64 KiB per peer (`PendingLimitError`); old-base proposals are dropped when the record is full; `prune_stale_pending(record, at)` also drops expired ones. No new record field. The rule is written in the module docstring.
- `tests/test_review_record.py`: 8 new tests.
- `changelog.d/waiting-proposals.md`: one `### Fixed` entry.

### Evidence

- **verified:** all 8 new tests failed before the fix; `pytest -q tests/test_review_record.py` passes after it.
- **verified:** full suite, project venv (Python 3.13), `PYTEST_XDIST_AUTO_NUM_WORKERS=8 python -m pytest -q`, exit 0. It printed a thread warning from `tests/test_repair_transport_retry.py`, which this change does not touch.
- **verified:** `procoder check` before the commit: 4 clean, 0 blocking, exit 0. `submit_proposal` is listed as complex (14 > 10), not blocking.
- **verified:** `ruff check .` and `ruff format --check` on the two Python files passed.

### Escalations

1. **Confirm the rule and its numbers:** expiry (30 days) plus per-peer limits (16, 64 KiB), rather than withdrawal or competing proposals. The format has no record owner to override with, and the format research recommends one pending proposal per line. Tradeoff: a wrong first proposal still blocks a different fix to that line for up to 30 days, including the proposer correcting their own typo. The choices are 30 days, a shorter expiry, or also letting a proposer replace their own proposal (not implemented).
2. **Spec file outside `Owns:`.** For `.team/research/checked-lines-format.md`: "A pending proposal is live for 30 days from its first confirmation, by the publisher's clock; after that, or if dated over 5 minutes ahead, it neither blocks nor can be confirmed. One peer may have 16 live proposals and 64 KiB of them per episode. Proposals on an old base are dropped when the record is full."
3. **For the future caller:** `at` must come from the publisher's clock. A contributor-supplied time could expire other people's proposals.
4. **Limit of the fix:** peer tokens are cheap to mint, so someone using several can still fill the record, or resubmit after expiry, until relay rate limits exist.
5. **Access:** this seat has no grant for `GITHUB_PAT` (403); the public issue was read through the unauthenticated API.
