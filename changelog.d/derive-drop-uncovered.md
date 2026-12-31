### Added

- **`tools/derive_published_srt.py --drop-uncovered <file>` rebuilds listed episodes that have sung `.srt` lines the `.ass` lacks (#475).** The file names one `show/season/episode title` per line. Only those episodes may lose uncovered cues, and only cues that fall at least half inside a song event of the `.ass` and do not end after its last dialogue line. Each dropped cue is printed. An episode with any other uncovered cue is left untouched and those cues are named.
