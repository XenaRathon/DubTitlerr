### Fixed

- **The subtitle publisher reaches sidecar episodes and confirmed reviews, and never publishes a stale embedded track.** `tools/export_subtitles.py` now chooses each episode's source from its stamp's recorded delivery mode rather than the publisher's own `OUTPUT_MODE`: a `sidecar` stamp publishes from its delivered sidecar (validated by recorded name, size and mtime) and never extracts from the video; a missing or rewritten sidecar skips the episode instead of falling back to an older embedded track. Sidecar corrections republish because the source fingerprint includes the delivered sidecar's recorded identity. A delivered `.srt` sidecar is published as the `.srt` alone. Review status is recomputed from the decision store even when the subtitle bytes are unchanged, so a confirmed review updates the manifest without re-extracting. Stamps stale in a tier, describing a changed video, or absent remain skipped, and existing manifest entries whose files still exist remain retained.

### Contract changes

- Public manifest entries for an episode whose delivered sidecar is `.srt` carry `"ass": null` and the `.srt` file record; mux and `.ass` sidecar deliveries keep both files.
