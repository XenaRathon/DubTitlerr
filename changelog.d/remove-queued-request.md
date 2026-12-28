### Added

- **Queued run requests can be removed before they start (#45).** Administrators can remove a pending request from the Runs page after a confirmation; it is kept with status `removed`, who removed it and when, pruned like done/failed, and logged once. `DELETE /api/requests/<id>` is admin only, refuses a malformed id with 400 and a running, done, failed or already removed request with 409; removal and the worker's claim are each one rename, so exactly one wins. The generate loop logs a request that vanished before its claim and continues to the next.
