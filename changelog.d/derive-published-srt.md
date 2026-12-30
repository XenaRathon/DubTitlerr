### Added

- **`tools/derive_published_srt.py` repairs already-published subtitles (#475).** It rebuilds each published `.srt` from the published `.ass.xz` and updates the manifest hashes. It only reports unless `--apply` is given, and leaves an episode untouched when its `.ass` is cut short or empty, its files do not match the manifest, or it is reviewed.
