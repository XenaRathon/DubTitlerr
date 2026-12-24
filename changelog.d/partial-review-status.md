### Fixed

- **Published episodes are partially reviewed, never marked complete.** Manifest entries now use `"status": "partially_reviewed"` when at least one stored human verdict applies to a line queued for that episode, and `"unreviewed"` otherwise; a show-wide text-pair verdict can mark several episodes, while a removal applies only to its episode. Nothing writes `"reviewed"` now, and an existing `"reviewed"` value is downgraded when the status is recomputed. The README table counts and displays partially reviewed episodes separately.

### Contract changes

- Manifest `status` gained the value `partially_reviewed`; `reviewed` is no longer written. Consumers that accept status values (for example subtitle download's `STATUSES`) must accept `partially_reviewed`.
