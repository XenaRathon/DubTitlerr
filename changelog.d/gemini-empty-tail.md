### Fixed

- **Gemini lines at the end of an episode.** A final audio piece of at most 30 seconds is folded into the previous chunk when the combined request stays within `gemini-transcribe-1`'s 15-minute limit; if such a short tail still has to be sent alone and returns an empty transcript, it is accepted and logged instead of failing the whole episode, with its billed cost still recorded. An empty reply for a longer trailing chunk or a normal speech chunk is still refused.
