### Added

- **Name accuracy measurement (`tools/name_accuracy.py`, #229).** Measures names right, wrong names and names added by repair that were not spoken in the finished subtitle of every card, per source and pooled, using a frozen per-source name list. It drafts name lists from the reference track, reports list coverage and flags references whose spelling differs from the show, caches model replies by exact request so a rerun after a failure or a scoring change reuses them, compares two reports, and states wall time, tokens and estimated cost per 22-minute episode.
