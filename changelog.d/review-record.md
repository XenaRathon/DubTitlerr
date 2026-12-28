### Added

- **Per-episode checked-lines review record format (#326).** `review_record.py` defines the strict `*.review.json` schema, random and split-derived line IDs, deterministic legacy bootstrap IDs, reconciliation, confirmed declarations, two-install pending proposals, per-episode peer tokens and derived manifest status, with a replacement guard that never silently loses checks.

### Contract changes

- New public `.review.json` checked-lines record format (`dubtitlerr-review-lines`, version 1) with an optional manifest `review` pointer; no new manifest status values, and files without the pointer remain valid legacy entries.
