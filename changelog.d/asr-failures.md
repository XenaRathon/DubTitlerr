### Fixed

- **audio.cpp failures are classified by real GPU error phrases, not backend-name substrings (#371).** A startup line mentioning CUDA, or words like "room" or "ship", no longer turns an ordinary per-episode failure into a batch-wide GPU error; out-of-memory, device-lost and CUDA/cuBLAS/cuDNN errors still stop the batch for a clean context.
- **Hosted speech retries and unbilled requests are accounted for correctly (#372).** An untimed episode records a billed strike and pauses after three attempts instead of being re-sent every sweep, and failures the provider layer classifies as never billed release their spending reservation so they do not use up the monthly limit; unknown-cost failures still keep their estimate.
- **`lastrun.json` now reports the words-cache counters (#404).** `words_missing`, `words_version_mismatch` and `words_reused` are accumulated from both the text and transcription tiers (single and batched runs) instead of always being zero.
