### Fixed

- **Muxing an `.mp4` no longer replaces a different `.mkv` of the same name (#373).** `mux.py` refuses the episode (`mux` stage `refused`, `target-exists`) and leaves both files untouched.
- **Subtitles rebuilt by `recreate_srt` and `recover_dub_srt` are now delivered (#388).** Both write the `.srt` atomically, mark it for the next merge pass and drop the stamp; an older `.ass` or delivered sidecar is kept as `.bak`.
- **`reclaim_orphans` moves the delivered subtitle with the video (#389).** The stamp-recorded sidecar and the delivered copy follow the rename, and a run refused because the pipeline is live exits non-zero.
- **A request file that is not a JSON object no longer stops the request queue (#399).** It is moved to `failed/` and recorded in `failed/rejected.log`.
