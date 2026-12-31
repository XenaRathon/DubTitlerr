### Added

- **Flag a wrong shared-glossary entry from the Glossary page.** A flagged entry stops being used on this install at once, stays unused after the glossary file is updated or replaced, and can be restored. Admins with `CONTRIBUTE_URL` set can send the flag through the same preview and confirmation as other contributions (#231).

### Contract changes

- Added a per-show flag record, `.flagged/<Show>.json` under `GLOSSARY_DIR`. Keep it with the glossaries when you move or back them up.
- `GET /api/glossary?show=` now returns `flagged`; `POST /api/glossary` takes `op: flag` and `op: restore`; `POST /api/contribute/preview` takes `kind: flag`.
