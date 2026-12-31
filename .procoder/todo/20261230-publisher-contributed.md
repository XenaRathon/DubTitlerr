# fix(publish): the publisher respects contributed and removed files, and shares the job's lock

Status: closed 2026-12-31
Created: 2026-12-30
Type: code
Assigned: coder (dubtitlerr-coder5), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: the publisher (tools/export_subtitles.py and its publish script), its tests, changelog.d/, .procoder/todo/
Review: full
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-pubgap, branch fix/publisher-contributed (stacked on feat/submission-job, which added tools/submission_job.py). Design with the user's decisions: /home/xena/work/dubtitlerr/.team/research/submission-service-design.md. Three gaps, listed under Escalations in .procoder/todo/20261230-submission-job.md: (1) the publisher can replace a published file whose manifest entry has origin "contributed": the file with more human-checked or corrected lines wins, a tie keeps the published one; (2) the publisher ignores blocklist.json and can publish a removed episode again; (3) it does not take the job's lock. Reuse the job's rules and lock rather than writing second ones. The keep-published-cues rule for .srt and .ass stays as it is. A skipped episode is reported with its reason. No push.

## Acceptance criteria

- [x] Tests: a contributed file with more corrected lines is not replaced; one with fewer is; a blocklisted episode is not published; the publisher waits for or refuses on a held lock.
- [x] `procoder check` has no blocking finding and the suite passes.

## Evidence

<!-- close-gate:begin sha256=95bded646d1da1d2e28683a6ca3f402e1f82358750e63a21d505f3ce31562f9f -->

Head: 919e8ce73f76ce46fb2f59a599ab0b089cc386ef
Criteria sha256: 6ed63b4c148cd29fff4f20059434b0c35541993b40e68ee1c8c27664a32f8e49

- reviewer: dubtitlerr-reviewer; review_sha 6589ef1294f578757211a679d8e9fb59b309e47a; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261230-publisher-contributed/reviewer-6589ef1.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info
- critic: dubtitlerr-critic; review_sha 6589ef1294f578757211a679d8e9fb59b309e47a; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261230-publisher-contributed/critic-6589ef1.json; findings: 0 blocker, 0 should-fix, 0 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52881962270/job/163712614550 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52881962270/job/163712614622 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52881962270/job/163712614201 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/163712857984                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52881963837/job/163712615810 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52881963837/job/163712616313 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52881963837/job/163712615543 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52881963837/job/163712615851 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52881963837/job/163712615803 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52881963837/job/163712615872 |

<!-- close-gate:end -->

## Result

All three gaps are closed and both acceptance criteria hold. Committed on `fix/publisher-contributed` (97fd9975, ba52b6e4), not pushed. **The lock does nothing in the current deployment** until escalation 1 is done.

### What changed

- `tools/export_subtitles.py`: a `contributed` file is replaced only by an export with more checked or corrected lines; blocklisted episodes are not published or backfilled; each is reported with its reason.
- `tools/publish_subtitles.sh`: `--state-dir DIR` takes the job's `job.lock` before the fetch and holds it until exit, waiting up to 30 minutes. Without it the script says it takes no lock.
- `tests/test_publisher_contributed.py`: 24 tests.
- `changelog.d/publisher-contributed.md`: fix and contract change.

The job's own rules are reused: its blocklist reader, its name folding, its count of a published file's checked or corrected lines, and its lock file. The keep-published-cues rule is unchanged.

### Evidence

| Criterion                           | Test                                                                                                               |
| ----------------------------------- | ------------------------------------------------------------------------------------------------------------------ |
| more corrected lines, not replaced  | `test_a_contributed_file_with_as_many_or_more_corrected_lines_is_not_replaced` (also the tie)                      |
| fewer, replaced                     | `test_a_contributed_file_with_fewer_corrected_lines_is_replaced`                                                   |
| blocklisted, not published          | `test_a_blocklisted_episode_is_not_published` and the three blocklist tests after it                               |
| waits for or refuses on a held lock | `test_the_publish_script_waits_for_the_jobs_lock`, `test_the_publish_script_refuses_without_the_lock_it_was_given` |

- The tests failed before the code was written; the two added for the second commit failed on the first one.
- Full suite, clean Python 3.13 environment, 8 workers: 9244 tests, 0 failures, 0 errors, 7 skipped.
- `test_publisher_contributed.py`, `test_export_subtitles.py` and `test_submission_content.py` on Python 3.10, the oldest in CI: 370 passed.
- `procoder check --paths-from` (this task's files): 0 blocking. `ruff check .` passed; `shellcheck tools/publish_subtitles.sh` clean.

### Escalations

Blocks going live (outside `Owns:`):

1. `deploy/dubtitlerr-publish.service` neither mounts the job's state directory nor passes `--state-dir`, so the publisher takes no lock there.

Outside `Owns:`:

2. `docs/submission-job.md`, "Before going live", still lists the three gaps as open, and no doc yet tells the maintainer to pass `--state-dir`.
3. The job does not wait for the lock: while a publish holds it, job runs and `remove` exit 1, so a takedown has to be run again.
4. In the shared `DubTitlerr/.venv`, `test_hostile_or_oversize_input_is_refused_and_the_queue_moves_on` errors with `Argument list too long: 'git'`, also on the base commit. It did not happen in the clean environment. The likely cause is its very long test id (unverified).

Judgement calls to confirm:

5. A line counts for your own export only when a human verdict checks it, or when it is one of the contribution's corrected lines, unchanged. New machine wording counts for nothing.
6. `--backfill` never replaces a contributed file, whatever your verdicts: backfilled records start with no checked line.
7. A kept contributed episode is extracted and reported again on every run.

Unverified or not covered:

8. That the publisher image has `flock` is unverified. Without it a run given `--state-dir` refuses (exit 3).
9. The `--backfill` list without `PUBLISH_APPLY` reads the local checkout, so it can miss a takedown or contribution not yet pulled. A real run reads the fetched branch.
10. The publisher finds a contributed entry by exact name. A contribution whose name differs only in case from your file's would get a second copy beside it, not be replaced.

## Review

fcac494 reviewer @ dubtitlerr-reviewer: PASS, verdict file reviews/20261230-publisher-contributed/reviewer-fcac494.json
criteria 2/2 met

fcac494 critic @ dubtitlerr-critic: PASS, verdict file reviews/20261230-publisher-contributed/critic-fcac494.json
criteria 2/2 met

1. [N1] `tools/publish_subtitles.sh:187` — nit: When job.lock does not exist yet, `(umask 0 && : >>"$lock_file")` creates a world-writable 0666 file (explicitly asserted by test_the_publish_script_holds_the_jobs_lock_while_it_exports so the job account can open a root-created file) and follows a symlink if one sits at that path. If state_dir is world-traversable rather than 0700/0750, any local user can hold flock on job.lock and stall both the publisher and the submission job. Ensure state_dir stays restricted, or share a group with mode 0660.
2. [N2] `tools/export_subtitles.py:1819` — nit: blocklist.json is enforced in plan_export, backfill_candidates, and plan_backfill, but not inside export_episode itself (verified '_blocked_keys' and '_is_blocked' do not appear in export_episode). Every current publisher path goes through plan_export or plan_backfill, so this is non-blocking, but a future direct caller of export_episode could bypass the blocklist.
3. [I1] `tools/export_subtitles.py:829` — info: Verified safety checks: (a) a symlink at blocklist.json raises RepoError via _safe_join_under; (b) NFD blocklisted key matches NFC uppercase candidate; (c) non-iterable corrections.lines raises _KeepPublished (fails closed); (d) _check_published_lines does not mutate disk when computing the contributed file's score; (e) deploy/dubtitlerr-publish.service not yet passing --state-dir, docs/submission-job.md drift, and exact-case prior lookup are already escalated under Result.

6589ef1 reviewer @ dubtitlerr-reviewer: PASS, verdict file reviews/20261230-publisher-contributed/reviewer-6589ef1.json
criteria 2/2 met
