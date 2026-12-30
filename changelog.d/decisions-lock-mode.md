### Fixed

- **A second user in the group can take the decisions lock.** The lock file follows the decisions folder's permissions, up to group-writable, instead of being created `0644`. An existing lock file is corrected the next time its owner takes it.
