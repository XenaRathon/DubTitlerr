### Fixed

- **Export temp file is never published.** Extraction always writes to a hidden `.dubtitlerr-extract-*.ass` temp file, so a hard kill mid-extraction leaves no partial `<Episode>.ass` at the published path; the next run's sweep removes any leftover temp before the publisher commits.
