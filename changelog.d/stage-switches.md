### Added

- **Runtime switches for the verify and repair stages.** `VERIFY` (default on) skips the per-show glossary verification when off; arc tagging keeps its own switch and skipped names stay pending for the next run. `REPAIR` (default on) holds episodes before repair, signs and mux when off, writing no stage record or stamp, and logs the held count until it is turned back on. Both are admin-only Settings toggles that take effect at the next show or merge pass.

### Contract changes

- Added env vars `VERIFY` (default `on`) and `REPAIR` (default `on`).
