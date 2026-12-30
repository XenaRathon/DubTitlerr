### Added

- **`tools/derive_published_srt.py` repairs already-published subtitles (#475).** It rebuilds each published `.srt` from the published `.ass.xz` and updates the manifest hashes. It only reports unless `--apply` is given, and leaves an episode untouched and lists it with the reason when its `.ass` dialogue no longer holds every `.srt` cue (sung lines the `.ass` leaves out included), its `.ass` is empty, its files do not match the manifest, or it is reviewed.
