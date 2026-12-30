### Fixed

- **The public export's `.srt` now matches its `.ass`.** It was rebuilt from the transcription record, so it carried the text from before repair and review. It is now derived from the delivered track's dialogue, and a track with no dialogue publishes nothing. Sung lines that the `.ass` leaves out are gone from the `.srt` too.
- **A cut-short track no longer replaces a complete published one.** An extraction where ffmpeg reports a premature end or a read error counts as failed, and an episode whose track stops well before its transcribed lines do is left as published.
