### Fixed

- **Videos with upper-case extensions (`.MKV`, `.Mp4`) are now processed.** `common.find_video` matches video extensions case-insensitively and returns the actual on-disk path, and the merge pass, publish gate, exporters, orphan re-key tool and status dashboard all use it, so such an episode is delivered, stamped and published like a lower-case one. Mux mode still replaces the original with `stem.mkv`, and the cleanup now checks `os.path.samefile` before unlinking the source so manual mux on a case-insensitive mount cannot delete the freshly muxed video.
