# Publisher: sidecar episodes and confirmed reviews reach the public repo

Status: open
Created: 2026-12-24
Sprint: -
Carried: 017-use-what-others-already-made — issue #258 closed; story still to be closed in the backlog
Issue: #258

## Description

The exporter reads only muxed tracks and never rechecks review status for unchanged subtitles.

## Acceptance Criteria

- [ ] Sidecar episodes publish from their delivered sidecar, and corrections republish.
- [ ] Review status is recomputed even when the subtitle is unchanged.
- [ ] A stale embedded track is never published over a newer sidecar.
