### Fixed

- **An old subtitle is never republished as current (#279).** A sidecar beside a replaced video, a removed or stale stamp, or an old leftover newer than its stamp is no longer delivered and stamped as current. Freshly built or reworked subtitles carry a pending-delivery marker bound to the video's size and mtime; mux writes the stamp first and clears the marker after it, and any pass that sees a valid stamp clears a leftover marker so a later stamp removal cannot republish the subtitle. `generate.py` rebuilds an unstamped sidecar from stored words when they are usable (no GPU, nothing re-transcribed in bulk); when they are missing the episode is held visibly with `HELD` in the log and the reason and action (`remove the sidecar to re-transcribe`) on the status page. Review verdicts, `tools/reapply_glossary.py` and `tools/reopen_for_signs.py` still deliver exactly once, and `reapply_glossary.py` now removes a stale `.ass` that would otherwise win over the corrected `.srt`.

### Contract changes

- Added per-episode `.dubtitles.pending.json` pending-delivery marker. Existing stamps, `TRANSCRIBE_VERSION`, `TEXT_VERSION` and delivered libraries need no migration.
