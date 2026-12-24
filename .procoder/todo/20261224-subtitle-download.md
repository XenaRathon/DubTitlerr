# feat(subtitles): download ready-made subtitles for an exact match

Status: open
Created: 2026-12-24
Type: code
Review: full
Route: none
Story: #221 (epic #218, sprint 017)
Assigned: coder (code-coder)
Reason: saves users a whole transcription; writes files beside their media from a public repo.
Owns: a new module for subtitle download, review_server.py, review_auth.py, web/, tests/, docs/wiki (one section), changelog.d/, Dockerfiles only if the new module needs a COPY line, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-subdl, branch `feat/subtitle-download`
User decision (2026-12-23): fix rounds after rejections are pre-approved.

## Description

Read `~/work/code/.team/roles/coder.md`, `AGENTS.md`, `/home/xena/.agents/skills/test-driven-development/SKILL.md` and `/home/xena/work/code/.team/research/community-sharing-design.md` (with its lead corrections). Source: the public repo XenaRathon/DubTitlerr-subtitles (branch master; `.ass.xz` and `.srt` plus per-show manifests; read the real layout first).

User decision: a match is trusted on show, episode, release name and running time. **Exact matches only** in this story; near matches wait for retiming (#222). From the review page a user checks an episode for a ready-made subtitle, sees what was found, and downloads it beside the video. Never overwrite an existing subtitle or anything a human reviewed. Fixed host; reject path dot segments, encoded or not, and redirects off the host; size and time limits (including decompressed size); verify what the manifest lets you verify, and say in Result what it does not let you verify. A downloaded subtitle must never be republished as this install's own work. A failed download leaves files untouched. Decide how the pipeline treats an episode that now has a downloaded subtitle (it must not re-transcribe over it) and say so in Result.

#81 is in flight on another branch and changes `community_glossary.py`, `review_server.py`, `review_auth.py`, `repair.py` and the Glossary page: keep your edits to shared files small and put your logic in your own module. You will rebase once #81 merges.

Test first with a fake server; no real network in tests. Gate: module and web tests, Playwright for the page, full suite once, `git diff --name-only origin/main | PATH=<venv>:$PATH procoder check --paths-from -` (venv /home/xena/work/code/DubTitlerr/.venv). Screenshots at 390 and 1440 with sample data into /home/xena/work/code/.team/review/subtitle-download/. One `## Result` heading, leave the evidence section empty, Conventional Commits, no AI trailers, don't push. Then `touch /home/xena/work/code/.team/notes/subtitle-download.done`.

Added 2026-12-24: a manifest entry may have `files.ass` = null (`.srt`-only entries, coming with #258). Offer the `.srt` for those, never build an `.ass.xz` name from the title, and test it.

## Acceptance criteria

- [ ] Only an exact match (show, episode, release, running time) is offered.
- [ ] A download never overwrites an existing or reviewed subtitle, and a failed one leaves files untouched.
- [ ] A downloaded subtitle is not re-transcribed over and not republished as the user's own.

## Evidence

## Result

Outcome: implemented ready-made subtitle lookup and download for exact matches from the review page. An exact match on show folder, season folder, episode code, full release title and running time within 0.5 s is offered; near matches, unknown durations and ambiguous duplicates are refused. An admin can download the manifest-verified `.ass.xz` or `.srt` beside the video with a stamp recording `origin: "shared"` and provenance. Existing subtitles, stamps, embedded Dubtitles tracks and human-reviewed episodes are refused before writing; any failure leaves files untouched. `files.ass: null` entries offer only the `.srt` and never derive an `.ass.xz` path from the title. The pipeline treats the episode as delivered and does not transcribe it again; the sidecar is never embedded or republished as this install's own work.

#### What changed

- `subtitle_download.py` (new module): `lookup(stem)` matches only exact show, season, episode code, published release title and `abs(duration_seconds - local) <= 0.5` (unknown local duration or more than one exact entry gives no match). `download(stem, fmt)` fetches, verifies, writes exclusively (`mkstemp` + fsync + `os.link`, so a collision is 409) and rolls the subtitle back if the stamp write fails. Fixed origin from `BASE_URL` (`https://raw.githubusercontent.com/XenaRathon/DubTitlerr-subtitles/master/`), `ProxyHandler({})`, same-origin-only redirect handler, dot-segment rejection at four decoding depths and after URL parsing, manifest 8 MiB / compressed 16 MiB / decompressed ASS 32 MiB / SRT 16 MiB caps, and a 15 s wall-clock deadline. Manifest parsing validates UTF-8 JSON list shape, entry types, finite positive duration, status, safe relative `subtitles/...` paths ending `.ass.xz` or `.srt`, and lowercase SHA-256 strings. ASS downloads verify both the compressed `.ass.xz` sha256 and the unpacked `.ass` sha256; SRT downloads verify the `.srt` sha256; xz decompression is capped and rejects truncation/trailing bytes. No archive members are extracted or executed. `files.ass: null` is accepted as an SRT-only entry; the ASS path is never synthesized from the title. Stamps are written through `common.write_stamp` (mode recorded, sidecar basename/size/mtime recorded) with `origin: "shared"` and a `shared` provenance object (`repo`, `ref`, `manifest`, `manifest_sha256`, `entry`, `format`, `path`, `sha256`, `uncompressed_sha256`, `source_stamp`, `offset_s: 0`, `verified_at`).
- `review_server.py`: registers `GET /api/subtitle` as `user` and `POST /api/subtitle/download` as `admin`; adds the POST to `_JSON_REQUIRED`; adds `handle_subtitle_lookup` / `handle_subtitle_download` returning 404 for an unknown stem, `SubtitleDownloadError.status` on failure, and dispatches both in `_route`. Kept edits in shared files small.
- `Dockerfile.builder`: added `subtitle_download.py` to the builder image COPY line.
- `web/src/App.svelte`, `web/src/types.ts`, `web/src/app.css`: a Shared subtitle panel under the open episode's title with **Find shared subtitle**, showing source repo/ref/manifest, show/season/release/running time and delta, the repository's `reviewed`/`unreviewed` status badge, and admin-only **Download .ass (signs and songs)** / **Download .srt (dialogue only)** buttons offered only for the formats the entry has. Shows success, blocked-reason and no-match messages; the panel passes axe.
- `web/tests/fixture_server.py`: a local `/subs/` repository stub (no real network) with an exact Neon Harbor entry, a runtime-near entry and a Paper Moon `files.ass: null` SRT-only entry; `/__test/reset` removes downloaded sidecars/stamps.
- `web/tests/browser/subtitle-download.spec.ts`: desktop and mobile browser tests for exact match source/status/download plus overwrite refusal on re-check, near-match refusal, and SRT-only entry offering only the `.srt` download.
- `tests/test_subtitle_download.py` (54 tests) and `tests/test_subtitle_routes.py` (8 tests): fake-server unit and route tests covering matching boundaries, overwrite/human-review refusals, failed downloads, manifest validation, path/redirect/size/timeout safety, both stamp modes, no republish, and `files.ass: null` lookup/download/refusal.
- `docs/wiki/How-To-Guides.md`: one section **Download a ready-made subtitle from the review page** covering steps, exact-match/refusal rules, null-ASS SRT-only entries, what is verified, what is not verified, and pipeline treatment.
- `changelog.d/subtitle-download.md`: feature and contract-change notes.

#### Verification evidence

- Test-first commit `a1ddd33` (`test(subtitles): cover ready-made subtitle download and exact matching`); implementation commit `be0088f` (`feat(subtitles): download ready-made subtitles for an exact match`); no push, no AI trailer.
- Targeted final run: `PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" python -m pytest tests/test_subtitle_download.py tests/test_subtitle_routes.py -q` → exit 0, 62 tests collected/passing (54 module + 8 route; `/tmp/sd-nullass-all.txt`, run after the null-ASS changes).
- Full Python suite after final changes: `python -m pytest -q` → exit 0 (`/tmp/sd-full-final.txt`).
- Ruff: `ruff check subtitle_download.py review_server.py tests/test_subtitle_download.py tests/test_subtitle_routes.py web/tests/fixture_server.py` → `All checks passed!`.
- Web: `svelte-check --tsconfig ./tsconfig.json --fail-on-warnings` → 0 errors, 0 warnings; `npm run build` → `✓ built`; `npm test` → `126 pass, 0 fail`; Playwright subtitle spec → `6 passed` (`/tmp/sd-browser-srtonly.txt`); full Playwright suite run earlier → `280 passed` (`/tmp/sd-browser-all.txt`).
- Gate: `origin/main` advanced to `1dc4b80` after this branch's base and its unfiltered diff also names upstream files not in this branch (`state_store.py`, upstream task, missing story path), so the gate was scoped to this task's changed paths: `procoder check --paths-from /tmp/sd-gate-paths3.txt` (13 task files, with the worktree's `web/node_modules` resolution in place) → `11 clean, 0 unformatted, 0 unchecked, 2 out of scope, 70 hygiene finding(s) (0 blocking)`, exit 0 (`/tmp/sd-gate-final.txt`). The temporary root `node_modules` symlink was removed and is not committed.
- Screenshots (fixture sample data, 1440x1000 and 390x844, match and post-download states): `.team/review/subtitle-download/subtitle-download-1440-match.png`, `-1440-downloaded.png`, `-390-match.png`, `-390-downloaded.png`.

#### Acceptance criteria

- [x] Only an exact match (show, episode, release, running time) is offered. Verified by `test_exact_show_episode_release_and_runtime_offers_both_formats`, the parametrized `test_only_an_exact_match_is_offered` (show, season, title, duration + 2 s), `test_a_running_time_difference_at_the_tolerance_boundary_is_exact_enough_but_over_is_not` (+0.5 accepted, +0.51 refused), `test_unknown_local_running_time_is_not_trusted`, `test_a_local_release_with_trailing_tags_matches_its_published_title`, `test_a_same_episode_code_with_a_different_release_title_is_not_offered`, ambiguous/no-manifest cases, and `test_srt_only_entry_offers_only_srt` / `test_a_null_ass_entry_downloads_only_srt_and_never_asks_for_an_ass_file`.
- [x] A download never overwrites an existing or reviewed subtitle, and a failed one leaves files untouched. Verified by `test_an_existing_subtitle_is_never_overwritten`, `test_an_existing_other_players_subtitle_or_stamp_is_never_overwritten`, `test_a_human_reviewed_episode_is_never_overwritten` (resolved unresolved JSONL, `decisions.record_removal`, `decisions.for_orig`), `test_a_recorded_line_removal_counts_as_human_review`, `test_a_failed_hash_verification_leaves_every_file_untouched`, `test_a_corrupt_decompressed_ass_is_refused_even_when_the_compressed_hash_matches`, `test_a_stamp_write_failure_rolls_back_the_new_subtitle`, `test_asking_for_ass_on_a_null_ass_entry_is_refused_without_writing`, the unsafe-path/redirect/size/timeout tests, and the browser re-check overwrite-refusal test. Exclusive `os.link` also turns a race into 409.
- [x] A downloaded subtitle is not re-transcribed over and not republished as the user's own. The stamp is valid for `common.stamp_valid` and `delivery_state` returns `delivered`, so `generate.py` (`_preflight_video`, `needs_work`) and `merge_pass.sh` skip the episode in the running `OUTPUT_MODE`; covered by `test_downloaded_subtitle_is_stamped_as_shared_and_not_retranscribed` (both `sidecar` and `mux` modes). The sidecar is never embedded, and `tools.export_subtitles.plan_export` returns no entry for it (`test_downloaded_subtitle_is_never_republished_as_own_work`). Downloaded files are refused if a Dubtitles track or review evidence already exists (`test_download_refuses_a_video_that_already_carries_a_dubtitles_track`).

#### Manifest verification and limits

- Verified: manifest UTF-8/JSON list and entry schema; fixed host and same-origin redirects only; dot-segment/control/unsafe-path rejection; manifest, compressed, decompressed and SRT byte caps; 15 s deadline; exact SHA-256 of `.ass.xz`, of the unpacked `.ass` against `uncompressed_sha256`, and of `.srt`; XZ truncation/trailing-data integrity; manifest content SHA-256 recorded in the stamp and lookup source.
- Not verified: the manifest's `duration_seconds` is supplied by the publishing host's video and is trusted as given; the manifest's `source` is the publisher's `size:mtime` fingerprint and is never used to match, so it cannot prove this video is the same encode/install as the publisher's; `status` (`reviewed`/`unreviewed`) is the repository's label, not a human check by this install; the subtitle text's fit to this episode's audio/cues is not checked (retiming and ASR-window text verification are story #222); the manifest comes from a mutable branch (`master`), not a pinned commit, so only the captured `manifest_sha256` records what was fetched; subtitle text is untrusted content (rendered escaped in the UI) and no malware/content moderation scan is performed; TLS is Python urllib's default trust for the fixed HTTPS host.

#### Pipeline decision and notes

- Pipeline treatment: the shared subtitle is delivered as a normal sidecar beside the video and stamped as valid/current for `OUTPUT_MODE` and the current tier versions, so generation and the merge pass skip transcription and delivery. The file is not embedded, so publish/export finds no Dubtitles track and does not republish it. As with our own deliveries, a later `OUTPUT_MODE` switch or tier version bump makes the stamp stale by design; a permanent `origin == "shared"` guard in `generate.py`/`common.py`/export is a separate follow-up outside this task's owned paths.
- The `files.ass: null` manifest case (brief update 2026-12-24) is implemented, tested at module level and covered in the browser fixture/spec.
- `#81` is still in flight on `community_glossary.py`, `review_server.py`, `review_auth.py`, `repair.py` and the Glossary page. My shared-file edits are limited to the small `review_server.py` route/import/JSON-required/handler additions; rebase once #81 merges, expecting possible conflicts around the same route table and imports.
