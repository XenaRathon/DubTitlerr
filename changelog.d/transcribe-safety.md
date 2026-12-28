### Fixed

- **Re-transcription no longer removes a working subtitle before a replacement exists (#369).** A zero-cue result is a failed stage that writes no subtitle and drops no parked copy; a failed or replaced-video attempt restores the previous sidecars, so the episode keeps its working subtitle until a complete replacement lands.
- **A video replaced while it is being transcribed no longer binds the old transcript to the new file (#368).** The video's size and mtime are recorded before extraction and checked again before commit; if they changed, the result is discarded, the in-flight marker is cleared and the next sweep transcribes the replacement.
- **A sweep whose only files have no English audio no longer loads the speech model (#394).** The decoder loads lazily on the first file that passes preflight, for both the single and batched paths.
