### Fixed

- **`state_store export` dry run matches `--apply` for unreadable and differing destinations:** destinations that differ or cannot be read are reported as skipped and exit non-zero unless `--force` is passed, instead of reporting they would be written.
- **Unbound state databases with only `spend_entries` rows no longer auto-bind on `import --apply`** and now require explicit `state_store bind`.
