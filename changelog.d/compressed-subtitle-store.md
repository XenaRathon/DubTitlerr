### Changed

- **Shared subtitles store `.ass` compressed.** The publisher writes deterministic `.ass.xz` (stdlib lzma) beside the readable `.srt`, and every manifest entry records both files plus the compressed and uncompressed `.ass` hashes. `tools/compress_subtitles.py --repo <checkout>` converts an existing checkout, verifies every compressed file round-trips to the original bytes before removing the original, updates manifests and the README with how to get a readable `.ass`, and reports the largest output file against GitHub's 100 MB limit.

### Contract changes

- The public subtitle export now writes `<Episode>.ass.xz` instead of `<Episode>.ass`; `.srt` stays plain. Manifest entries gain a `files` object with `ass` (`path`, `sha256`, `uncompressed_sha256`) and `srt` (`path`, `sha256`).
