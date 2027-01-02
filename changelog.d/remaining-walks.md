### Fixed

- **The review page, review apply, arc discovery and direct signs-merge runs skip recycle and hidden folders too (#525).** They follow the same rule as transcription. Episodes in a skipped folder are no longer listed for review or applied; the log names each skipped folder except `@eaDir`, and the stored review work stays on disk.
