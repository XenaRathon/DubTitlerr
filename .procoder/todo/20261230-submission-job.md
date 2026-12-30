# feat(contribute): the job that checks queued submissions and publishes them

Status: open
Created: 2026-12-30
Type: code
Assigned: coder (dubtitlerr-coder4), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: a new job under tools/, its tests, docs for its setup, changelog.d/, .procoder/todo/
Review: full
Route: liaison

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-job, branch feat/submission-job. Issues #224 and #223. Design with the user's decisions: /home/xena/work/dubtitlerr/.team/research/submission-service-design.md. The intake API it talks to (reviewed, not deployed): /home/xena/work/dubtitlerr/dubtitlerr.com-intake/worker-share/. Build the job that runs on the maintainer's own server: take queued submissions and takedown requests from the intake, run the contribution checks already in this repo (reuse them), and publish what passes into local clones of the shared subtitle and glossary repos. When a file already exists, the one with more human-checked or corrected lines wins; a tie keeps the published one. Submissions are untrusted input from strangers: paths, sizes and formats are validated before anything is written. Publishing is off unless explicitly enabled (dry run by default), and nothing is pushed in tests. Secrets are read from the environment by name only. Test against a fake intake; no real network.

## Acceptance criteria

- [ ] Tests cover: accepted, refused by a check, hostile path or oversize input, the more-checked-lines rule including a tie, a takedown, a crash between items (nothing lost or published twice), and dry run writing nothing.
- [ ] Setup doc lists what the maintainer must configure, by name.
- [ ] `procoder check` has no blocking finding and the suite passes.

## Evidence

## Result

The job is built, committed on `feat/submission-job` and not pushed. All three acceptance criteria hold on Python 3.13. Publishing stays off unless `--publish` is given, and it should not be turned on until the publisher gaps below are closed.

### What changed

- `tools/submission_content.py`: parses a queued body, runs the existing contribution and glossary checks, writes or refuses; takedown removal and blocklist.
- `tools/submission_job.py`: the run loop, pull-request publishing, recovery after a crash, takedown alerts, the `remove` and `takedowns` commands.
- `tools/submission_remote.py`: intake, GitHub and Discord clients.
- `tests/test_submission_content.py`, `tests/test_submission_job.py`, `tests/fixtures/glossary_repo/`: fake intake on 127.0.0.1, fake GitHub over local bare repositories, fake alert.
- `docs/submission-job.md` (setup), `docs/AGENT-GUIDE.md` (file map), `changelog.d/submission-job.md`.

### Evidence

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
