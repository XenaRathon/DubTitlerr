### Added

- **Download a show's community glossary from the Glossary page.** The new **Community glossaries** panel lists the shared repository's index, marks the glossary that matches this show (TVDB id first, then title/year and aliases), and previews exactly what would be added, skipped, kept local on conflict, or rejected before anything is written. Applying is admin-only, adds only missing entries under the glossary lock with a backup, never changes or removes local entries, fixes or review state, and records the applied source id and sha256 in the local-only `_community` key. A failed or invalid download (offline, HTTP error, oversized, bad checksum, bad schema) returns a plain message and leaves local files untouched.

### Contract changes

- New authenticated web routes: `GET /api/community/glossaries` (`user`, index and optional `show`/`entry` preview) and `POST /api/community/glossaries/apply` (`admin`, body `{show, entry, expected_version, expected_sha256}`; 409 when the remote sha256 changed since the preview).
- Applied shared glossaries store a local-only `_community` object (`id`, `sha256`, `slug`, `title`, `file`) in the show's glossary JSON; the share copy still drops it.
