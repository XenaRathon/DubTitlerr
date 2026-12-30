### Added

- **Feedback card on the review page (#146).** From 0.6.0, once an episode has been processed, admins see a card once per minor release that opens a GitHub feedback form with only the version filled in. Nothing is sent by the app. "Not now" asks again next minor release, "Don't ask again" stops it, and `FEEDBACK_PROMPT=false` turns it off.

### Contract changes

- Added env var `FEEDBACK_PROMPT` (default `true`).
- New state files in the config volume: `feedback_processed.json` and `feedback_prompt.json`.
