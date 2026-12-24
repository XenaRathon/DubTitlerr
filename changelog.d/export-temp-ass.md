### Fixed

- **Export temp file is never published.** Extraction uses a private temporary directory in the OS temp area, outside the output checkout, so a hard kill mid-extraction leaves no new file at all in the published tree for `publish_subtitles.sh` to commit; final `.ass.xz`/`.srt` writes stay atomic and older leftover temps are still swept on the next run.
