### Added

- **Download a ready-made subtitle for an exact match.** On the review page, **Find shared subtitle** checks the public `XenaRathon/DubTitlerr-subtitles` repository for an entry matching the episode's show, season, release title and running time (within 0.5 seconds), showing the source, review status and runtime difference before an admin downloads the `.ass.xz` or `.srt` beside the video. Existing subtitles, stamps, embedded Dubtitles tracks and human-reviewed episodes are never overwritten; a failed download writes nothing. Entries with `files.ass: null` offer and download only the published `.srt`; no `.ass.xz` name is derived from the title. The delivered file gets a `.dubtitles.done` stamp with `origin: "shared"` and its provenance, so the builder does not transcribe the episode again and the sidecar is never embedded or republished. What the manifest does not verify (publisher-supplied duration and `source`, review status, text fit) is documented in the wiki guide.

### Fixed

- Human-review protection reads `.dubtitles.conf.json` through `common.out_path` so episodes reviewed on `OUTPUT_ROOT` installs are never overwritten. Redirects must stay inside the configured subtitles repository path and may not contain dot segments. The match card lists every published format path, including both `.ass.xz` and `.srt`.
- A downloaded subtitle's shared-origin stamp is terminal for its exact video: `TEXT_VERSION` and `TRANSCRIBE_VERSION` bumps and `OUTPUT_MODE` switches no longer make it stale or re-transcribe over it. Replacing the video still invalidates the stamp. A slow-drip response is bounded by the request deadline, and `.sup` files and a `Subs/` folder beside the video count as existing subtitles.
- Release tags are part of exact matching. A manifest entry that names a release (`release_name` or `release`) must match the local file; when it does not name one and the episode has several local encodes with different release tags, both are refused instead of offering the same entry. Ambiguous duplicate manifest entries are refused and tested, and race tests cover a sidecar or stamp appearing between the check and the write plus the exclusive no-overwrite write itself.

### Contract changes

- New review API routes `GET /api/subtitle` (user) and `POST /api/subtitle/download` (admin, JSON body required).
- Shared-subtitle `.dubtitles.done` stamps carry `origin: "shared"` and a `shared` provenance object; the sidecar stays a sidecar beside the video. Stamps carrying `origin` are valid as long as the video's size and mtime still match, regardless of tier versions or `OUTPUT_MODE`.
- Subtitle manifest entries may carry an optional `release_name` (or `release`) string; lookup results expose `local.release_name` and `match.release_name`.
