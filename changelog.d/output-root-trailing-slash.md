### Fixed

- **Review page works when `OUTPUT_ROOT` has a trailing slash (#379).** `review_server.known_stems()` now maps mirrored paths back through `common.media_path()` instead of slicing by `len(common.OUTPUT_ROOT)`, so a trailing separator on `OUTPUT_ROOT` no longer drops the path separator and hides episodes from `/api/episodes`.
