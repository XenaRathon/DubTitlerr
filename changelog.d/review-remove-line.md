### Added

- **Review: remove a subtitle line.** A `Remove line` verdict with an optional reason (lyrics, unintelligible, not speech) and free note removes that line from the rebuilt subtitles for that episode only, keeps the reason in the audit trail, never touches the same text elsewhere, and is restored by recording another verdict. Removing one occurrence of a repeated line keeps the review question open for identical occurrences still in the episode.

### Fixed

- A review save refused by the client or by the server (blank correction, invalid removal reason, missing line time, stale entry) now says why next to the Save button and scrolls to the blocking line, keeping every staged choice on desktop and phone instead of only raising the general banner.
- A `Remove line` verdict applies only to the exact line it was made on: matching normalised text and a start within 0.25 s, and only when that picks a single card; ambiguous or larger shifts delete nothing and surface the removal as needing a decision again, reopening its review queue entry so the line is held and shown in the inbox unless a human decision (accept, reject, correct, force) or a superseded note already settles that pair. Verdicts on a repeated line's twin no longer clear the other occurrence's removal. The single-verdict `/api/decide` route forwards `line_start` and rejects a non-numeric one instead of dropping it, and an omitted `line_start` targets the first occurrence not already removed.
