### Fixed

- **A decisions folder that cannot be locked is reported, not crashed on.** The review page and `unresolved.py --review` now name the lock file they could not take, and the line stays pending.
- **The review queue's lock file is group-writable.** A restrictive umask no longer leaves it unusable for another user in the group.
- **`state_store export` dry run matches the real run.** A destination that differs or cannot be read is listed as skipped, not as a file it would write; `--force` overwrites it.
- **A database that holds only spend entries is not bound implicitly** by `state_store import --apply`.
