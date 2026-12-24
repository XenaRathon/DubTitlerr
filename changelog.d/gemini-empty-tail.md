### Fixed

- **Gemini lines at the end of an episode.** A tiny final audio piece is folded into the previous chunk when the combined request stays within `gemini-transcribe-1`'s 15-minute limit, and a short trailing piece that still returns an empty transcript is accepted and logged instead of failing the whole episode; its billed cost is still recorded. An empty reply for a normal speech chunk is still refused.
