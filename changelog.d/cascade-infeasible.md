### Fixed

- **A card that cannot be retimed no longer discards the whole episode (#344).** When a forward steal would run past the audio end, only that card is degraded (shortened, still ordered and non-overlapping), a warning is logged, and the QC sidecar records the card and shift accounting; the episode's subtitle is still written.
