# Webhook fixtures (hand-written, not captured)

These payloads are hand-written for `tests/test_review_webhooks.py`. They were not
captured from a live Sonarr/Radarr instance. Field names follow the spec
(`specs/arr-webhooks/spec.md`) and the Sonarr v4 / Radarr v5 Connect > Webhook shape
(`eventType`, `isUpgrade`, `series{title,path,tvdbId}`,
`episodes[]{seasonNumber,episodeNumber}`, `episodeFiles[]{relativePath,path}` or the
older singular `episodeFile{}`, `movie{title,folderPath,tmdbId}`,
`movieFile{relativePath,path}`), with a few realistic extras (`quality`,
`downloadClient`, `release`) that the receiver ignores.

- `sonarr_download.json` — Download of One Pace S31E05 (plural `episodeFiles`).
- `sonarr_upgrade.json` — Upgrade of a two-episode file `S01E01E02` (singular `episodeFile`).
- `sonarr_rename.json` — Rename; must enqueue nothing.
- `sonarr_test.json` — Test; must answer that the hook works and enqueue nothing.
- `sonarr_health.json` — Health; must enqueue nothing.
- `radarr_download.json` — Movie Download under the anime root.
- `radarr_test.json` — Test; must answer that the hook works and enqueue nothing.
- `sonarr_v5_download.json` — Sonarr v5 Download: the v4 Download plus `series{malIds,
aniListIds,originalCountry}`, `episodes[].finaleType`, and `indexerFlags` on the
  release and the file. Must enqueue exactly like the v4 one.
- `sonarr_v5_upgrade.json` — Sonarr v5 Upgrade: the v4 Upgrade plus the same new fields.
- `radarr_v6_download.json` — Radarr v6 Download: the v5 Download plus `indexerFlags`.
  Radarr's upstream webhook payload classes did not change between v5.28 and v6.4.4,
  so the shape is otherwise identical and must enqueue exactly like the v5 one.

## Scryer fixtures

The `scryer_*.json` payloads are hand-written from the Scryer webhook plugin SDK shape
(`schema_version: 1`, snake_case event names, `file.primary_path`,
`episodes[].media_file_path`, string `season_number`/`episode_number`), not captured from a live
Scryer instance. They use synthetic library paths, fake ids and no tokens.

- `scryer_import_complete.json` - `import_complete` with `import.upgrade: false`; Download of
  One Pace S01E01, with `title.path`, `episode.display`, `file.primary_path` and `media_files[]`.
- `scryer_import_complete_upgrade.json` - `import_complete` with `import.upgrade: true`; old path
  deleted and new path created, `primary_path` at the new path; must enqueue Upgrade.
- `scryer_upgrade.json` - `upgrade` with a new `primary_path` and no `import` block; must enqueue
  Upgrade using the file path fallback.
- `scryer_import_complete_multi_episode.json` - one `S01E01E02` file with two `episodes[]` entries
  sharing `media_file_path`; one request covering episodes 1 and 2.
- `scryer_movie_import.json` - `import_complete` for a `title.facet: "movie"`; Download with null
  season and `episode_re`.
- `scryer_import_complete_display_fallback.json` - file name without `SxxEyy`, with
  `episode.display: "S02E03"` and string season/episode numbers; parses from display and numbers.
- `scryer_test.json` - `event_type: "test"`, `is_test: true`; test message, nothing enqueued.
- `scryer_download_failed.json` - failed `download` event; ignored with 200, proving it is not an
  import.
- `scryer_rename.json` - `rename` event with title and file fields; ignored with 200.
- `scryer_import_complete_outside_library.json` - import whose path is outside `ANIME_ROOT`; ignored
  with 200 and no queue entry.

## Golden base outputs

`sonarr_radarr_base_b925a96.json` is the compatibility oracle for the 10 existing
Sonarr/Radarr fixtures plus the differential mutation corpus. It was generated once from
`git show b925a96:review_webhooks.py` by calling `build_request` on each case and storing the
return value, or a `base_raised: true` marker where base raised. Do not regenerate it from
head; the differential test compares head against this checked-in snapshot.
