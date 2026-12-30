### Fixed

- **A stale repair rejection no longer carries over** with the Ollama and llama.cpp backends.
- **`merge_pass.sh` found on `PATH` finds itself again.** `bash merge_pass.sh` from another directory now locates its stages and can walk several `MERGE_ROOTS`.
- **Batch transcription without a batch call:** GPU errors and the hosted spending limit stop the run again, each episode is marked in flight while it is transcribed, and a successful episode's subtitle is never replaced by the parked old one.
- **The status page says why an episode is skipped** when hosted speech keeps returning an empty transcript.
