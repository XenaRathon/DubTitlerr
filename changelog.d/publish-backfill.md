### Fixed

- **Corrected older-text-version episodes publish after human review.** A stamp behind only `TEXT_VERSION` is now exported when a human verdict changed one of the episode's lines (`correct`, `force`, an `accept` of changed wording, or a matching episode removal); a rejection keeps the original text and does not qualify, and a stamp behind `TRANSCRIBE_VERSION` still skips. Exported entries are marked `partially_reviewed` or `unreviewed`, never `reviewed`.

### Added

- **Opt-in one-time backfill of unstamped episodes (list first).** `tools/export_subtitles.py --backfill-list` and `tools/publish_subtitles.sh --backfill` (with `PUBLISH_APPLY` unset) print every unstamped episode carrying our own suffix-named sidecar or an embedded track titled `Dubtitles` as `show | episode | why | status`, without writing or pushing anything. `--backfill` / `PUBLISH_APPLY=1 tools/publish_subtitles.sh --backfill` exports only those Dubtiterr-owned subtitles, marks them `partially_reviewed` or `unreviewed` (never `reviewed`) even when a prior manifest entry was reviewed, and retains existing published entries. Episodes with any `.dubtitles.done` record (including shared-origin downloads) stay skipped, an embedded subtitle track that cannot be shown to be ours is skipped and listed with status `skipped`, and the scheduled publisher passes no `--backfill` argument so it never runs the backfill.

### Contract changes

- Added `tools/export_subtitles.py` flags `--backfill` and `--backfill-list`, and the opt-in `--backfill` argument on `tools/publish_subtitles.sh` (not passed by the scheduled unit).
