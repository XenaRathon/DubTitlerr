# fix(contribute): a takedown also deletes queued submissions for that episode

Status: open
Created: 2026-12-30
Type: code
Assigned: coder (dubtitlerr-coder4), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: tools/submission_job.py, tools/submission_remote.py, their tests, changelog.d/, .procoder/todo/
Review: full
Route: liaison

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-purge, branch fix/takedown-queued (stacked on feat/submission-job). Issue #487, job half. The intake now has job-key routes to list and delete stored submissions: contract in /home/xena/work/dubtitlerr/dubtitlerr.com-intake/worker-share/README.md (read only). When the job removes an episode, it also deletes every stored submission for it; a submission it cannot parse or delete is reported, not silently skipped, and the takedown is not marked done until the deletion succeeded. Dry run writes and deletes nothing. No real network, no push.

## Acceptance criteria

- [ ] Tests with a fake intake: matching queued bodies are deleted across more than one page; other episodes' bodies stay; a failed delete leaves the takedown open; dry run deletes nothing.
- [ ] `procoder check` has no blocking finding and the suite passes.

## Evidence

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
