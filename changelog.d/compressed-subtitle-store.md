### Changed

- **Shared subtitles store `.ass` compressed.** The publisher writes deterministic `.ass.xz` (stdlib lzma) beside the readable `.srt`, and every manifest entry records both files plus the compressed and uncompressed `.ass` hashes. `tools/compress_subtitles.py --repo <checkout>` converts an existing checkout, verifies every compressed file round-trips to the original bytes before removing the original, updates manifests and the README with how to get a readable `.ass`, and reports the largest output file against GitHub's 100 MB limit. When upgrading an existing publisher, run the converter on the server's subtitles checkout as part of the upgrade (before the next publish) so the repository does not mix re-exported `.ass.xz` files with legacy `.ass` files under an outdated README; the exporter and converter also sweep leftover temp files at the start of a run.

### Contract changes

- The public subtitle export now writes `<Episode>.ass.xz` instead of `<Episode>.ass`; `.srt` stays plain. Manifest entries gain a `files` object with `ass` (`path`, `sha256`, `uncompressed_sha256`) and `srt` (`path`, `sha256`).
