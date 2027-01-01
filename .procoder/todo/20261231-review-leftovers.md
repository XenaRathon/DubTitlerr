# fix(review): Apply success hidden by a failed refresh; show-all-lines leftovers (#337, #425)

Status: closed 2026-12-31
Created: 2026-12-31
Type: code
Assigned: coder (dubtitlerr-coder4), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: web/src/App.svelte and its tests, decisions.py, review_server.py, their tests, docs/, changelog.d/, .procoder/todo/
Review: full
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-337, branch fix/review-leftovers, from main. Two issues (texts in /home/xena/work/dubtitlerr/.team/notes/open-issues-20261231.md). #337: in web/src/App.svelte (apply(), save(), restoreRemoved(), around :590-692 and :818-845) a failed refresh after a successful write hides that the write succeeded; report the success and the failed refresh separately. #425 code leftovers: decisions.py:348 calls _clear_card_rulings() unconditionally although its docstring (:605-608) says a non-card-scoped ruling never runs it; the queue-side remove at review_server.py:1393-1403 omits line_end. Verify each is still true first. No push.

## Acceptance criteria

- [x] A write that succeeds with a failed refresh says both, for Apply, Save and restore.
- [x] A non-card-scoped ruling does not clear card rulings, and a queue-side remove carries the line end.
- [x] `procoder check` has no blocking finding and the Python and web suites pass.

## Evidence

<!-- close-gate:begin sha256=5e2a2b2f17954b87b6b1ff27f3aba121f26f6a03a55567d49d7998be60b90386 -->

Head: e8dc1f8b1e155bc6fe65012c63aaae5a6821feaa
Criteria sha256: 1a1442ae3fc60bcb43fad18a4b1c75eefba6ca6cd27724aafbfc02bdf8106a8b

- reviewer: dubtitlerr-reviewer; review_sha 647ba7b1ea7e33261e6c2ac0d73d2b128109da00; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261231-review-leftovers/reviewer-647ba7b.json; findings: 0 blocker, 0 should-fix, 0 nit, 1 info
- critic: dubtitlerr-critic; review_sha 647ba7b1ea7e33261e6c2ac0d73d2b128109da00; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261231-review-leftovers/critic-647ba7b.json; findings: 0 blocker, 0 should-fix, 1 nit, 3 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53020779821/job/164173217969 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53020779821/job/164173217886 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53020779821/job/164173217606 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/164173406361                         |
| docs-drift                      | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53020783462/job/164173223544 |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53020783458/job/164173224212 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53020783458/job/164173223789 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53020783458/job/164173224193 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53020783458/job/164173224187 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53020783458/job/164173224195 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53020783458/job/164173224185 |

<!-- close-gate:end -->

## Result

All three criteria are met. Committed on `fix/review-leftovers`, not pushed.

### Changed

- `web/src/App.svelte`: `apply()`, `save()` and `restoreRemoved()` show the success message first; a failed reload adds its own alert.
- `web/tests/browser/review-failed-refresh.spec.ts` (new): one test for each of the three, desktop and mobile.
- `decisions.py`: `record_removal()` clears card corrections only for a card-scoped removal; a removal that now has a line end replaces the one stored for that start without it.
- `review_server.py`: the queue-side remove stores the card's end, when exactly one card has that text and start.
- `tests/test_review_remove_line.py`: tests for both, including apply, declare and restore after a queue-side remove.
- `docs/review-api-v1.md`, `changelog.d/review-leftovers.md`.

### Checked before changing

- #337 still true: the three new browser tests failed, with no success message, before the fix.
- #425 both code items still true in the code. The unconditional call did no harm yet: without a line end `_clear_card_rulings()` returned early, so a queue removal already kept the correction. The guard is needed now that the end is passed.
- #425 docs item already fixed: `docs/review-api-v1.md` says "Discarding never changes the Apply record".

### Evidence

- Apply, Save, restore say both: `review-failed-refresh.spec.ts`, 6 passes.
- Card corrections kept, line end stored: `pytest tests/test_review_remove_line.py`, 52 passed; the new tests failed before the change.
- `procoder check`: 0 blocking. `pytest -n auto`: 9578 passed, 2 skipped. Web: `playwright test` 348 passed, `npm test` 132 pass, `npm run check` 0 errors, prettier clean.
- The browser suite ran on port 18861 through temporary copies of the config and fixture server (deleted afterwards): 18842 was held by a process I did not start. That run had the final `decisions.py`, `review_server.py` and `App.svelte`.

### Escalations

- `lineAction()`, `discardStale()` and `declareReviewed()` in `App.svelte` have the same #337 pattern: a failed reload hides a successful write, and `lineAction()` leaves its form open, which invites a resend. Not changed: the task names Apply, Save and restore.

## Review

647ba7b reviewer @ dubtitlerr-reviewer: PASS, verdict file reviews/20261231-review-leftovers/reviewer-647ba7b.json
criteria 3/3 met

1. [I1] `web/src/App.svelte:572` — info: Escalated by coder and confirmed outside the task's named scope: lineAction(), discardStale() and declareReviewed() still run their reload inside the main try block so a failed reload hides that their write succeeded (and lineAction leaves its form open). The task criteria name only Apply, Save and restore, so this does not block this PASS; worth a follow-up issue if not already tracked.

647ba7b critic @ dubtitlerr-critic: PASS, verdict file reviews/20261231-review-leftovers/critic-647ba7b.json
criteria 3/3 met
prior findings: I1 confirmed

1. [N1] `decisions.py:373` — nit: Now that review_server.py:1407 passes line_end on queue-side removals, a queue removal whose (episode, orig, proposed, line_start, line_end) matches an existing card_scoped=True removal (possible when orig == proposed) hits same_card() and replaces the entry with card_scoped=False, switching matching from exact four-part card identity to 0.25 s tolerant start matching (probed: a shifted card at +0.1 s / end 2.1 s went from unmatched=1 to removed={0}). This follows existing record_removal replacement semantics rather than violating the criteria, but preserving card_scoped when downgrading is worth considering if strict identity is desired.
2. [N2] `decisions.py:373` — info: Asymmetric dedup persists in the reverse direction (pre-existing): if a removal with line_end already exists and a later queue removal falls back to line_end=None (e.g. unreadable conf.json or len(ends) != 1), record_removal appends a second entry and match_removals_to_cards reports it in unmatched. Similarly, a card_scoped removal (orig==prop) and a queue removal (orig!=prop) on the same card remain distinct entries (pair-keyed dedup).
3. [N3] `web/src/App.svelte:856` — info: apply() calls loadIndex() before loadEpisode(selected) inside a single refreshFailure callback, so if /api/episodes fails while /api/episode would succeed, the open episode view is not refreshed (same call order as before this PR). save() and restoreRemoved() reload the open episode first.
4. [N4] `review_server.py:1395` — info: Queue-side ends lookup uses strict decisions.key() equality on card text vs orig, whereas decisions._removal_candidates uses punctuation-tolerant _tolerant_removal_text(). On punctuation drift between the queue row and conf.json, ends is empty and line_end falls back safely to None.
