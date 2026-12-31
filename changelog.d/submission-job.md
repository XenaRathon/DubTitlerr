### Added

- **The submission job.** `tools/submission_job.py` checks queued subtitle and glossary submissions on the maintainer's server and publishes what passes by pull request. Deleting a wrong line counts as a correction; a version that lacks more than 20% of an episode's lines is refused. It is a dry run unless `--publish` is given; see `docs/submission-job.md` (#223, #224).

### Contract changes

- The submission job reads `SUBMIT_JOB_KEY`, `SUBMIT_GITHUB_TOKEN`, `DISCORD_BOT_TOKEN` and `DISCORD_USER_ID`. Nothing else reads them.
- Manifest entries published by the job carry `origin: "contributed"` and `corrections` (`lines`, `replaced`, `removed`, `dropped` and `baseline`), and the subtitle repository may hold a `blocklist.json`.
