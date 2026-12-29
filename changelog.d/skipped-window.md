### Fixed

- **Speech skipped by a whole decoder window is recovered (#441).** When faster-whisper advances a full 30 s window after a short segment, the skipped tail is transcribed again from the same wav with the same options and merged before the words file is written. Silent or music-only slices add nothing and the normal hallucination gates still apply; the QC sidecar counts skipped-window gaps, recoveries, empty slices, the per-episode cap and failures. Existing words files and stamped episodes are not re-transcribed automatically: delete an episode's stamp to regenerate it.
