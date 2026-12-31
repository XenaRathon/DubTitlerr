### Fixed

- **The publisher respects contributions and takedowns.** A file the submission job published is replaced only by an export with more human-checked, corrected or removed lines, and an episode on `blocklist.json` is not published again. Each skipped episode is reported with its reason.

### Contract changes

- `tools/publish_subtitles.sh` takes `--state-dir DIR`, the submission job's state directory, and then holds the job's lock while it publishes. A host that runs both must pass it.
