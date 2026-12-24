### Added

- **State-store migration CLI (`state_store.py census|import|export|prune`), not wired into the pipeline yet.** `census` inventories legacy sidecars without writing; `import` moves the twelve sidecar kinds into `STATE_DB` dependency-first with `.dubtitles.done` last, committing each row before unlinking its file, resuming after interruption, and stopping on conflicts; `export` restores every row byte for byte with its recorded mtime and mode (with `--kind` filtering); `prune` drops episodes whose video disappeared. Every destructive command is dry-run by default and prints JSON with `--json`. Deliverables, mux backups, recovery markers and foreign `.bak`/`.tmp` files are never touched.

### Fixed

- `state_store.py` now refuses a dangling symlink resolving onto a network or FUSE filesystem, surfaces SQLite page corruption with `STATE_DB` at connect time without enabling WAL, and refuses a symlinked path that escapes the library root while still allowing symlinks inside it.
