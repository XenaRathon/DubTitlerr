### Fixed

- **Apply decisions now queues the rebuild.** Pressing Apply re-opens the episode and adds a run request scoped to that episode's show and episode, so the merge pass picks it up even with `LIBRARY_SWEEP` off (at the next `MERGE_WINDOW`). The page reports a queued rebuild only when the request was made. `review_apply.py --pickup-waiting <root> --apply` queues episodes left waiting by an earlier Apply (a loose `.eng.dubtitles.srt`, no stamp, no `.ass`), and skips any whose loose subtitle is older than its video or whose video is gone.
