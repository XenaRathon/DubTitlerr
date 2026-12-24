### Fixed

- **Videos with upper-case extensions (`.MKV`, `.Mp4`) are now processed.** `common.find_video` matches video extensions case-insensitively and returns the actual on-disk path, and the merge pass, publish gate, exporters and orphan re-key tool all use it, so such an episode is delivered, stamped and published like a lower-case one. Mux mode still replaces the original with `stem.mkv`.
