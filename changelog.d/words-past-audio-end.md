### Fixed

- **Word times past the end of the audio no longer crash an episode.** Reflow clamps out-of-range word timestamps into the media duration without dropping, changing or reordering words, so every card ends inside the audio instead of raising `CascadeInfeasible`. When a clamped tail is squeezed so trailing cards cannot fit, only the trailing cards are merged from the end (never earlier cards); a genuine in-range infeasible cascade still raises. A lone clamped tail word is revealed at most one `MIN_DUR` before the audio end rather than seconds early.
