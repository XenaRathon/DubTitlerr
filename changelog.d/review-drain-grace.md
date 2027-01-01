### Changed

- **On a container stop, the review server has up to 10 s to finish a save or Apply in progress, and is killed if it is still running after 13 s.** This needs a stop grace period longer than that; the supplied `compose.yaml` sets 15 minutes.
