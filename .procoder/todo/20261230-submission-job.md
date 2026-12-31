# feat(contribute): the job that checks queued submissions and publishes them

Status: closed 2026-12-31
Created: 2026-12-30
Type: code
Assigned: coder (dubtitlerr-coder4), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: a new job under tools/, its tests, docs for its setup, changelog.d/, .procoder/todo/
Review: full
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-job, branch feat/submission-job. Issues #224 and #223. Design with the user's decisions: /home/xena/work/dubtitlerr/.team/research/submission-service-design.md. The intake API it talks to (reviewed, not deployed): /home/xena/work/dubtitlerr/dubtitlerr.com-intake/worker-share/. Build the job that runs on the maintainer's own server: take queued submissions and takedown requests from the intake, run the contribution checks already in this repo (reuse them), and publish what passes into local clones of the shared subtitle and glossary repos. When a file already exists, the one with more human-checked or corrected lines wins; a tie keeps the published one. Submissions are untrusted input from strangers: paths, sizes and formats are validated before anything is written. Publishing is off unless explicitly enabled (dry run by default), and nothing is pushed in tests. Secrets are read from the environment by name only. Test against a fake intake; no real network.

## Acceptance criteria

- [x] Tests cover: accepted, refused by a check, hostile path or oversize input, the more-checked-lines rule including a tie, a takedown, a crash between items (nothing lost or published twice), and dry run writing nothing.
- [x] Setup doc lists what the maintainer must configure, by name.
- [x] `procoder check` has no blocking finding and the suite passes.

## Evidence

<!-- close-gate:begin sha256=243b297b3bc265c2ae41470b8b80bc4999007dde81694ebbafe167b02054c9b3 -->

Head: deb46f98e4d62d22e3da737fcaf834d9dab8e19a
Criteria sha256: 7633eb0f60d38a2f00ee16757aeaac243556ff6d245c3f22c27717cab3fdcec9

- reviewer: dubtitlerr-reviewer; review_sha deb46f98e4d62d22e3da737fcaf834d9dab8e19a; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261230-submission-job/reviewer-deb46f9.json; findings: 0 blocker, 0 should-fix, 1 nit, 1 info
- critic: dubtitlerr-critic; review_sha deb46f98e4d62d22e3da737fcaf834d9dab8e19a; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261230-submission-job/critic-deb46f9.json; findings: 0 blocker, 0 should-fix, 0 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52876044781/job/163692968345 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52876044781/job/163692967924 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52876044781/job/163692967603 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/163693291036                         |
| docs-drift                      | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52876049540/job/163692977969 |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52876049483/job/163692977859 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52876049483/job/163692977545 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52876049483/job/163692977957 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52876049483/job/163692978118 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52876049483/job/163692977970 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52876049483/job/163692977973 |

<!-- close-gate:end -->

## Result

The job is built, committed on `feat/submission-job` and not pushed. All three acceptance criteria hold on Python 3.13. Publishing stays off unless `--publish` is given, and it should not be turned on until the publisher gaps below are closed.

### What changed

- `tools/submission_content.py`: parses a queued body, runs the existing contribution and glossary checks, writes or refuses; takedown removal and blocklist.
- `tools/submission_job.py`: the run loop, pull-request publishing, recovery after a crash, takedown alerts, the `remove` and `takedowns` commands.
- `tools/submission_remote.py`: intake, GitHub and Discord clients.
- `tests/test_submission_content.py`, `tests/test_submission_job.py`, `tests/fixtures/glossary_repo/`: fake intake on 127.0.0.1, fake GitHub over local bare repositories, fake alert.
- `docs/submission-job.md` (setup), `docs/AGENT-GUIDE.md` (file map), `changelog.d/submission-job.md`.

### Checks

| Criterion                    | Where checked                                                                                                                |
| ---------------------------- | ---------------------------------------------------------------------------------------------------------------------------- |
| accepted                     | `test_an_accepted_submission_is_merged_reported_and_its_text_removed`                                                        |
| refused by a check           | `test_a_refusal_publishes_nothing_and_reports_every_reason`                                                                  |
| hostile path, oversize input | `test_hostile_episode_key_is_refused_and_writes_nothing`, `test_hostile_or_oversize_input_is_refused_and_the_queue_moves_on` |
| more-checked lines, tie      | `test_as_many_corrected_lines_keeps_the_published_file`, `test_checked_lines_count_toward_the_published_file`                |
| takedown                     | `test_remove_takes_the_episode_down_and_closes_the_request`                                                                  |
| crash between items          | `test_a_crash_between_steps_loses_nothing_and_publishes_once` (five crash points)                                            |
| dry run writes nothing       | `test_dry_run_writes_nothing`                                                                                                |
| setup doc names the settings | `docs/submission-job.md`, "Configure"                                                                                        |

- Full suite, clean Python 3.13 environment (`pytest`, 8 workers): 9213 passed, 7 skipped, exit 0. This includes the two new test files.
- The two new test files on Python 3.10: 134 passed. They were not run on 3.11.
- `procoder check --paths-from` (this task's files): exit 0, 0 blocking; the hygiene findings are all `info`. `ruff check .`: passed.
- On the system Python 3.14 six tests fail, and the same six fail on the base commit `5ffd3f84`: `test_deeply_nested_json_raises_value_error_not_recursion_error`, `test_deeply_nested_json_returns_400_on_all_routes`, `test_publisher_processes_every_show_when_ffmpeg_reads_stdin`, `test_publish_backfill_dry_run_lists_without_changing_the_checkout_or_git`, `test_publish_backfill_apply_publishes_own_candidates_never_reviewed_and_scheduled_does_not`, `test_publish_backfill_dry_run_fails_when_one_show_cannot_be_listed`.
- Removing the resume lookup, the revert rule or the lost-merge-reply check makes the matching tests fail.
- Trial on throwaway copies of the two shared repositories: three glossary merges passed the repository's own scripts, and a one-line correction was accepted for each of 12 shows and counted as exactly one corrected line.
- GitHub and Discord were never called. The client code follows their documented endpoints and is **unverified** against the real services. The intake Worker was read, not run.

### Escalations

Block going live (all outside `Owns:`):

1. The publisher can replace contributed files: it does not know `origin: "contributed"`.
2. The publisher ignores `blocklist.json`, so it can publish a removed episode again.
3. The publisher does not take the job's lock.

Judgement calls to confirm:

4. "Corrected" means a contribution changed the line's text or timing. Putting back a replaced line does not count, and neither does deleting one, so a deletion-only fix ties and is refused. Shifting every line by a few milliseconds marks the whole file corrected, and later small fixes then lose.
5. Strangers' `hard_fixes`, `initial_prompt` and `wiki` values merge automatically after `validate_shared` and the repository check. The ordinary-word rule covers new `names` only.
6. My choices, to match in the app: glossary payload `{rights_confirmed, show_file, glossary}`; secrets `DISCORD_BOT_TOKEN` and `DISCORD_USER_ID` beside the design's two.
7. `review` submissions are refused as `unsupported_kind` (they need #325).
8. The four secret names are not in `settings_registry.py`. The job reads them through named constants, so the registry scan does not list them. Register them if this job's settings belong on the settings page.

Noticed, not fixed:

9. A correction re-renders the `.srt`: cue count and words stay, but times round to 10 ms and lines re-wrap, so the diff is large (612 lines for one changed line in one trial).
10. Whether the download code (#271) and the site accept the new manifest fields `origin` and `corrections` is **unverified**.
11. The `contribution_checks.py` docstring still says it has no caller.
12. A merge into a glossary that writes a short list on one line also re-wraps that list (3 of the glossaries sampled).
13. `ruff format --check` flags 8 files this task does not touch.
14. A dry run can only look at the oldest queued item, because the intake has no listing route.

## Review

c839805 reviewer @ dubtitlerr-reviewer: PASS, verdict file reviews/20261230-submission-job/reviewer-c839805.json
criteria 3/3 met

1. [missing-or-corrupt-published-file-refuses-sender] `tools/submission_content.py:195` — nit: _published turns a manifest-listed published file that is missing (_read_or_none returns None) or corrupt (LZMAError -> ass=None, lines 198-220) into None, which check_contribution._published_state reports as a sender-side Refused ('published_unverifiable') rather than RepoError; this module's docstring defines Refused as the submission's fault and RepoError as the repository's fault that stops the job. Failure scenario (verified on a temp tree by publishing with apply_lines, deleting the published .srt, then sending a valid correction with the current base_sha256): apply_lines raises Refused ['published_unverifiable: ... the published .srt does not match its recorded hash'], so the job would deliver a final refusal to a valid sender and move the queue on instead of leaving it queued until the repository is fixed. Only occurs on a damaged repository; non-blocking.
2. [queued-bodies-not-deleted-on-takedown] `tools/submission_job.py:271` — info: Design takedown-and-rollback step 'Delete the matching queued bodies' is not performed: remove() (line 341) removes published files/manifest entry and adds blocklist.json, and _deliver only calls intake.delete_body for state == 'published', never for refused (such as blocklist 'removed'). Failure scenario: a submission for episode X is already queued when X is taken down and the maintainer runs remove; the text is not deleted at takedown — it stays queued in intake until a future publishing run processes and refuses it 'removed', after which Worker scheduled cleanup clears refused bodies (REFUSED_KEEP, 1 day), or stays indefinitely while publishing is off/paused. Blocklist prevents publishing it, and the intake API has no route to find queued bodies by episode key, so resolving it spans the intake API and job; acceptance criterion's takedown coverage itself is met. Non-blocking.

c839805 critic @ dubtitlerr-critic: PASS, verdict file reviews/20261230-submission-job/critic-c839805.json
criteria 3/3 met
prior findings: missing-or-corrupt-published-file-refuses-sender confirmed, queued-bodies-not-deleted-on-takedown confirmed

1. [N1] `tools/submission_content.py:402` — nit: apply_glossary sets original = path.read_bytes() if local else None. When an existing glossary file contains '{}' (empty JSON object), bool(local) is False so original is None; verified that a failing build_index.py/check_glossaries.py unlinks the existing file (and Change.new_show reports True). _publish discards the worktree on Refused so nothing is committed to git, but tracking exists = os.path.lexists(path) fixes the rollback directly.
2. [N2] `tools/submission_content.py:336` — nit: _glossary_filename accepts Windows-reserved/special names ('CON.json', 'aux.json', 'Show:1.json', 'Show*.json', 'git~1.json'; verified directly), unlike episode_parts which rejects _GIT_SHORT_NAME. parse() (line 93) also accepts arbitrary non-string app_version and rights_text_version values (e.g. dicts or multi-KB strings). Low risk because check_glossaries.py validates real glossary filenames and payload checks are strict.
3. [N3] `tools/submission_job.py:432` — nit: main() requires DISCORD_BOT_TOKEN and DISCORD_USER_ID whenever --publish is passed for remove, even though remove() never sends a Discord alert; remove() also merges the takedown PR before validating --takedown-id format (a malformed id fails only at mark_takedown after publishing).
4. [I1] `tools/submission_content.py:247` — info: Verified _corrections edge cases: reverting line 0 while editing line 1 alone is refused (before=1, after=1); reverting line 0 while editing lines 1 and 2 is accepted with corrected=2 (reverted line 0 is not counted, matching the documented rule); re-editing line 0 alone is refused (before=1, after=1). Confirmed coder escalation #4: shifting all 40 lines by 20 ms yields score 40/40. Also confirmed apply_glossary rejects ordinary words in both names and exact_only when a full wordlist is present.

deb46f9 reviewer @ dubtitlerr-reviewer: PASS, verdict file reviews/20261230-submission-job/reviewer-deb46f9.json
criteria 3/3 met

1. [missing-or-corrupt-published-file-refuses-sender] `tools/submission_content.py:195` — nit: Carried forward unchanged from reviewer-c839805: a manifest-listed published file that is missing or corrupt is reported as sender-side Refused ('published_unverifiable') rather than RepoError, refusing a valid sender on a damaged repository. Non-blocking; untouched by this test-only change.
2. [queued-bodies-not-deleted-on-takedown] `tools/submission_job.py:271` — info: Carried forward unchanged from reviewer-c839805: remove() does not delete already-queued bodies for the taken-down episode (intake API has no lookup by episode key); blocklist prevents publishing and cleanup removes them once processed. Non-blocking; untouched by this test-only change.
