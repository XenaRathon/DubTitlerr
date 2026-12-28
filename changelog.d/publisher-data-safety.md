### Fixed

- **Publisher data safety.** A failed show is no longer staged or committed, a per-episode error becomes a skip that leaves published files and manifest entry consistent, and the manifest is persisted as each episode lands (rolling the episode's files back if that write fails). A missing or unreadable decision store no longer relabels published episodes: review status is recomputed only from a store that loaded, `reviewed` is never lowered, and the warning is printed on successful publish runs too.
