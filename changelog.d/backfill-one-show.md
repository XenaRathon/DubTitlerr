### Changed

- **The one-time backfill only covers shows with nothing published.** A show with any manifest entry or subtitle file in the repository is left alone. A real run of `publish_subtitles.sh --backfill` now needs `SHOWS` to name the show, refuses when it cannot fetch, and refuses a show name that is not in the library. The dry run reads what is published from git and lists the files each episode would push.

### Contract changes

- `publish_subtitles.sh --backfill` with `PUBLISH_APPLY=1` exits 2 unless `SHOWS` is set.
- The backfill list has a fifth column, `files`.
- `export_subtitles.py --backfill-list` requires `--out` and `--manifest`.
