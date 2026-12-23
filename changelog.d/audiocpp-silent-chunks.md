### Fixed

- **audio.cpp backend no longer fails an episode on a silent chunk.** A silent chunk or file (empty transcript, no words JSON) yields zero segments instead of failing the run, later chunk timestamps stay unchanged, and the log reports how many chunks were silent. Missing output for a request that produced text or had no empty-transcript evidence still fails, and exit-0 missing-output failures are no longer misreported as GPU errors.
