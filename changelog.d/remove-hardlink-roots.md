### Removed

- Removed the unused `HARDLINK_ROOTS` setting (`HL_ROOTS` and `_partners_cache` in `mux.py`, its `settings_registry.py` row, and its wiki entry); existing stored values are ignored cleanly on load and export.

### Contract changes

- Removed env var `HARDLINK_ROOTS` (previously unused; existing stored `HARDLINK_ROOTS` values in `settings.json` are ignored on load and omitted from export).

