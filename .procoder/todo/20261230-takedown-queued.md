# fix(contribute): a takedown also deletes queued submissions for that episode

Status: closed 2026-12-31
Created: 2026-12-30
Type: code
Assigned: coder (dubtitlerr-coder4), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: tools/submission_job.py, tools/submission_remote.py, their tests, changelog.d/, .procoder/todo/
Review: full
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-purge, branch fix/takedown-queued (stacked on feat/submission-job). Issue #487, job half. The intake now has job-key routes to list and delete stored submissions: contract in /home/xena/work/dubtitlerr/dubtitlerr.com-intake/worker-share/README.md (read only). When the job removes an episode, it also deletes every stored submission for it; a submission it cannot parse or delete is reported, not silently skipped, and the takedown is not marked done until the deletion succeeded. Dry run writes and deletes nothing. No real network, no push.

## Acceptance criteria

- [x] Tests with a fake intake: matching queued bodies are deleted across more than one page; other episodes' bodies stay; a failed delete leaves the takedown open; dry run deletes nothing.
- [x] `procoder check` has no blocking finding and the suite passes.

## Evidence

<!-- close-gate:begin sha256=5374cb51acbff1e8c153da01206b6225b3a067e4504128910f3b048a44a2568c -->

Head: fb40cbe61d29589690e7db77616952e58cfaf664
Criteria sha256: d102ed850383dfc20741099aa86bca90aa790eeb591db3b4a84e5aa4d0615d77

- reviewer: dubtitlerr-reviewer; review_sha fb40cbe61d29589690e7db77616952e58cfaf664; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261230-takedown-queued/reviewer-fb40cbe.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info
- critic: dubtitlerr-critic; review_sha fb40cbe61d29589690e7db77616952e58cfaf664; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261230-takedown-queued/critic-fb40cbe.json; findings: 0 blocker, 0 should-fix, 0 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52886137760/job/163726664958 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52886137760/job/163726665332 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52886137760/job/163726665406 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/163727076656                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52886135667/job/163740714813 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52886135667/job/163740715597 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52886135667/job/163740773840 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52886135667/job/163740713590 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52886135667/job/163740715471 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52886135667/job/163740715905 |

<!-- close-gate:end -->

## Result

Done: `submission_job.py remove` now also deletes every stored submission for the episode, and closes the request only when all of them are certainly gone. Nothing was pushed, and no real network was used by the tests.

### What changed

- `tools/submission_job.py`: after the removal and blocklist entry are published, under the same lock, `remove` walks the stored texts, matches `payload.episode_key` (NFC and case-folded, BOM allowed, envelope not required) and deletes the matches. A dry run lists the ids it would delete.
- `tools/submission_remote.py`: `Intake.stored()` (all pages, sharing the takedown list's paging guards) and `Intake.stored_body()` (404 means already gone).
- `tests/test_submission_job.py`: the fake intake gained the stored list, deletes and injected failures; new purge tests; short ids for the two 1 MiB cases, which errored under xdist.
- `changelog.d/takedown-queued.md`: new fragment.

Two behaviours go beyond the task text:

- An episode that is only queued, never published, can now be taken down. It used to be refused as `not_found`, so its submissions could never be purged. A key with nothing published and nothing queued is still refused.
- A pull request that an interrupted run left open for a matching submission is closed before its text is deleted. Once the text is gone the intake never hands the item out again, so nothing else would close it.

### Evidence

- Criterion 1, verified: `pytest -p no:cacheprovider -n auto tests/test_submission_job.py tests/test_submission_content.py` gave 156 passed. Matches across several pages of two are deleted and other episodes and a glossary stay (`test_a_takedown_deletes_every_stored_submission_for_the_episode`); a failed read or delete leaves the takedown open (`test_a_failed_read_or_delete_leaves_the_takedown_open`); a dry run sends only GETs (`test_a_dry_run_takedown_deletes_nothing`). 20 of the 22 new cases failed before the change; the other two (text already gone, failed lookup for an unpublished key) passed before it and guard against regressions. And the open-pull-request test fails again with the `_settle` call removed.
- Criterion 2, verified: `procoder check --paths-from <files changed since 798d8395>` exited 0 with 0 blocking (68 hygiene notes). Full suite, `python -m pytest -p no:cacheprovider -n auto`: 9240 passed, 2 skipped.
- How it was run: with the main checkout's `.venv` linked in temporarily and `PYTEST_XDIST_AUTO_NUM_WORKERS=8`. Without it the gate's serial test run hits its 10-minute limit, and plain `python3` lacks `pysubs2`. The link is removed.

### Escalations

- **Judgement call:** a stored text that cannot be read as a submission (not JSON, duplicate keys, no string `episode_key`, over 1 MiB) is reported by id and keeps the takedown open, because the intake's contract says it has not been ruled out. So junk sent by anyone can delay closing a takedown until the junk is refused and cleaned up, or deleted by hand.
- **Outside `Owns:`:** `docs/submission-job.md` does not mention the purge. Suggested text after the `remove` paragraph under Takedowns: "`remove` also deletes every submission for the episode whose text the intake still holds, which needs the intake unpaused. It exits 1 and leaves the request open if any could not be deleted or any stored text could not be read; run the same command again, after looking at the ids it named."

### Review round (ed0842d)

- **C1, fixed, verified:** the purge now uses `_close_open`, which closes leftover pull requests and never merges one; one that will not close keeps the text and the takedown. `test_a_leftover_pull_request_is_never_merged_by_a_takedown` reproduced the merge with `master` unmoved, and failed before the fix, as did the two does-not-close cases. This replaces the `_settle` call named in the evidence above.
- **N1, fixed, verified:** each stored text is downloaded once per `remove` (`test_an_episode_that_is_only_queued_can_be_taken_down`, which failed before). The list is still read afresh after the removal, so later arrivals are seen.
- **I1:** information only, no change.
- Rerun: the two submission test files, 159 passed; full suite, 9243 passed and 2 skipped; `procoder check` on the changed files, 0 blocking.

## Review

ed0842d reviewer @ dubtitlerr-reviewer: PASS, verdict file reviews/20261230-takedown-queued/reviewer-ed0842d.json
criteria 2/2 met

ed0842d critic @ dubtitlerr-critic: REJECT, verdict file reviews/20261230-takedown-queued/critic-ed0842d.json
criteria 1/2 met; not met: 1 (Verified 156/156 passed in tests/test_submission_job.py and tests/test_submission_content.py under PYTEST_XDIST_AUTO_NUM_WORKERS=8 (multi-page deletion, keeping other episodes, failed GET/DELETE leaving takedown open, dry run GET-only). However, _purge calls _settle (tools/submission_job.py:394) instead of unconditionally closing open PRs: when HEAD has not moved since a leftover PR was built (e.g. re-running remove for an already-blocked episode), _purge MERGES the taken-down episode's PR, re-publishes its .srt, deletes the intake body, closes the takedown request, and exits 0 (see C1).)

1. [C1] `tools/submission_job.py:394` — should-fix: _purge calls _settle(cfg, cfg.subs, state, name) with the comment 'so what a run left open is closed now', but _settle merges an open PR whenever built['base'] == _remote_head(repo) (lines 221-222). Reproduced via World in tests/test_submission_job.py: when episode KEY is already removed and in blocklist.json (so remove's _publish returns None and HEAD stays at B1) and an open PR contrib/<id10> exists built on B1, calling job.remove(cfg, KEY, takedown_id) returns 0, reports 'stored submission deleted', sets takedown state to 'closed', and MERGES PR contrib/<id10>—re-publishing 'subtitles/<KEY>.srt' onto master. test_a_pull_request_left_open_for_a_deleted_submission_is_closed missed this only because that test's remove() pushed a new blocklist commit and moved HEAD. Make _purge close open PRs unconditionally (e.g. close_only=True on _settle or a dedicated close helper) and add a test with HEAD unchanged.
2. [N1] `tools/submission_job.py:411` — nit: When removing an episode that is only queued (not yet published), remove() calls _stored_for(cfg, key) inside apply() (and again on any _publish conflict retry) and once more inside _purge(), downloading every stored submission body multiple times per takedown.
3. [I1] `tools/submission_job.py:341` — info: Verified _is_for and Intake._pages against the intake README contract: UTF-8 BOM, NFC/casefold matching, missing/wrong envelope fields, glossary with show_file left alone, glossary carrying episode_key matched and deleted, duplicate keys/constants/>1 MiB returning None (keeping takedown open), 404 body treated as already gone, and RemoteError on incomplete paging leaving takedown open.

ea8b35c reviewer @ dubtitlerr-reviewer: PASS, verdict file reviews/20261230-takedown-queued/reviewer-ea8b35c.json
criteria 2/2 met

1. [N2] `tools/submission_job.py:384` — nit: The seen cache misses on unreadable texts because _is_for returns None and seen.get(item_id) is also None when the id is absent. Concrete state: an episode only queued with one matching readable submission and one unparseable one (e.g. b'nonsense'): remove() downloads the unparseable body twice (once in apply and once in _purge) instead of once per run, though the takedown correctly stays open and the matching body is still downloaded once. Verified by running that scenario against World: matching body GET count 1, unparseable body GET count 2.

fb40cbe reviewer @ dubtitlerr-reviewer: PASS, verdict file reviews/20261230-takedown-queued/reviewer-fb40cbe.json
criteria 2/2 met
