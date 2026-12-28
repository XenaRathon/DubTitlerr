### Fixed

- **Name accuracy scoring deduplicates cues, applies a stated reference offset, and matches listed name forms (#229).** `tools/name_accuracy.py` counts exact duplicate reference cues once, applies an optional per-source `reference_offset_s` to scoring only (never to model requests), reports the offset used, and flags a detectable mismatch without guessing; `scoring_version` is raised to 3. `tools/repair_name_score.py` matches spacing, plural and possessive forms of a listed name, without aliasing nicknames.
