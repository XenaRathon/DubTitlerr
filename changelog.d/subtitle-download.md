### Added

- **Download a ready-made subtitle for an exact match.** On the review page, **Find shared subtitle** checks the public `XenaRathon/DubTitlerr-subtitles` repository for an entry matching the episode's show, season, release title and running time (within 0.5 seconds), showing the source, review status and runtime difference before an admin downloads the `.ass.xz` or `.srt` beside the video. Existing subtitles, stamps, embedded Dubtitles tracks and human-reviewed episodes are never overwritten; a failed download writes nothing. Entries with `files.ass: null` offer and download only the published `.srt`; no `.ass.xz` name is derived from the title. The delivered file gets a `.dubtitles.done` stamp with `origin: "shared"` and its provenance, so the builder does not transcribe the episode again and the sidecar is never embedded or republished. What the manifest does not verify (publisher-supplied duration and `source`, review status, text fit) is documented in the wiki guide.

### Fixed

- Human-review protection reads `.dubtitles.conf.json` through `common.out_path` so episodes reviewed on `OUTPUT_ROOT` installs are never overwritten. Redirects must stay inside the configured subtitles repository path and may not contain dot segments. The match card lists every published format path, including both `.ass.xz` and `.srt`.

### Contract changes

- New review API routes `GET /api/subtitle` (user) and `POST /api/subtitle/download` (admin, JSON body required).
- Shared-subtitle `.dubtitles.done` stamps carry `origin: "shared"` and a `shared` provenance object; the sidecar stays a sidecar beside the video.
