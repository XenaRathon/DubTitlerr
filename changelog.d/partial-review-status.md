### Fixed

- **Published episodes are partially reviewed, never marked complete.** Manifest entries now use `"status": "partially_reviewed"` when the episode contains any line a human has judged (including a verdict settled before queueing, or a show-wide verdict on an episode never opened), and `"unreviewed"` otherwise; a removal applies only to its episode. Nothing writes `"reviewed"` now, and an existing `"reviewed"` value is downgraded when the status is recomputed. The README table counts and displays partially reviewed episodes separately, and only exact known statuses (`reviewed`, `partially_reviewed`) count as reviewed. An unreadable decision store logs a warning instead of silently publishing every episode as unreviewed.

### Contract changes

- Manifest `status` gained the value `partially_reviewed`; `reviewed` is no longer written. Consumers that accept status values (for example subtitle download's `STATUSES`) must accept `partially_reviewed`.
