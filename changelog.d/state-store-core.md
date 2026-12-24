### Added

- **Core SQLite state store module (`state_store.py`), not wired into the pipeline yet.** Implements schema version 1 (`episodes`, `artifacts` with `live`/`parked` slots for the twelve sidecar kinds, `unresolved`, `spend_entries`, `episode_leases`) with NFC library-root-relative keys, single-transaction park/unpark, concurrent writes under WAL with `BEGIN IMMEDIATE` and `busy_timeout`, online backups verified by `integrity_check`, and a small CLI skeleton (`init`, `backup`). A fresh stdlib reimplementation credited to SaxxyToo/DubTitlerr (GPL-3.0). While no pipeline module imports it, no existing behaviour changes.

### Contract changes

- Added env var `STATE_DB` (default `$CONFIG_DIR/state.db`) read by `state_store.py`; the store refuses network/FUSE paths and corrupt or unknown-version databases with an error naming `STATE_DB`.
