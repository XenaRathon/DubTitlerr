### Fixed

- **The public export's `.srt` now matches its `.ass`.** It was rebuilt from the transcription record, so it carried the text from before repair and review. It is now derived from the delivered track's dialogue, and a track with no dialogue publishes nothing. Sung lines that the `.ass` leaves out are gone from the `.srt` too.
- **A cut-short track no longer replaces a complete published one.** An extraction where ffmpeg reports a premature end or a read error counts as failed, an episode whose track stops well before its transcribed lines do is left as published, and so is one whose `conf.json` cannot be read. When there is no usable `conf.json` to check against, a track with fewer lines than the published copy, or an earlier end, does not replace it.
