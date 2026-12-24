### Added

- **Review: remove a subtitle line.** A `Remove line` verdict with an optional reason (lyrics, unintelligible, not speech) and free note removes that line from the rebuilt subtitles for that episode only, keeps the reason in the audit trail, never touches the same text elsewhere, and is restored by recording another verdict. Removing one occurrence of a repeated line keeps the review question open for identical occurrences still in the episode.

### Fixed

- A review save refused by the client or by the server (blank correction, invalid removal reason, missing line time, stale entry) now says why next to the Save button and scrolls to the blocking line, keeping every staged choice on desktop and phone instead of only raising the general banner.
- A `Remove line` verdict now follows its line through a reflow/retranscribe time shift and punctuation changes without matching a different line; removals that match no card are warned about, recorded in the repair summary, and counted as pending review on the status dashboard.
