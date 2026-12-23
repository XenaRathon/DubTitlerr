### Fixed

- **Word times past the end of the audio no longer crash an episode.** Reflow clamps out-of-range word timestamps into the media duration without dropping, changing or reordering words, so every card ends inside the audio instead of raising `CascadeInfeasible`. When a clamped tail leaves a short last card that an earlier card's forward steal cannot fit before the audio end, the tail cards are truncated inside the audio instead of raising.
