### Added

- **Download a show's community glossary from the Glossary page.** The new **Community glossaries** panel lists the shared repository's index, marks the glossary that matches this show (TVDB id first, then title/year and aliases), and previews exactly what would be added, skipped, kept local on conflict, or rejected before anything is written. Applying is admin-only, adds only missing entries under the glossary lock with a backup, never changes or removes local entries, fixes or review state, and records the applied source id and sha256 in the local-only `_community` key. Shared hard fixes that would change how an existing local name, phrase, hard-fix value or longer phrase comes out, or that target an ordinary single English word, are skipped and shown in the preview with the reason. A failed or invalid download (offline, HTTP error, oversized, bad checksum, bad schema) returns a plain message and leaves local files untouched.

### Contract changes

- New authenticated web routes: `GET /api/community/glossaries` (`user`, index and optional `show`/`entry` preview) and `POST /api/community/glossaries/apply` (`admin`, body `{show, entry, expected_version, expected_sha256}`; 409 when the remote sha256 changed since the preview). Preview and apply reports include `skipped_reasons` for shared hard fixes skipped because they would change a local entry or ordinary English word.
- Applied shared glossaries store a local-only `_community` object (`id`, `sha256`, `slug`, `title`, `file`) in the show's glossary JSON; the share copy still drops it.
