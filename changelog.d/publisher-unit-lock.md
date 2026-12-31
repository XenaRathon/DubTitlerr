### Added

- **The publish unit can share the submission job's lock.** Set the job's state directory in `/etc/default/dubtitlerr-publish` and the publisher and the job take turns. Without it the unit publishes as before.

### Contract changes

- Added env var `SUBMISSION_STATE_DIR` (default empty) for `deploy/dubtitlerr-publish.service`.
