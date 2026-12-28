### Fixed

- **Name accuracy counts a spoken name once across duplicate English subtitle tracks and singular/plural list entries (#229).** `tools/name_accuracy.py` deduplicates reference cues at the same times by spoken words ignoring case and punctuation, reports the reference tracks used per source, and raises `scoring_version` to 4; `tools/repair_name_score.py` resolves overlapping singular/plural matches to one listed entry per occurrence. Scoring changes do not alter model requests.
