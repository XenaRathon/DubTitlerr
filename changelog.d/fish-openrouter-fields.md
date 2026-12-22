### Fixed

- **Fish OpenRouter route no longer sends fields the service rejects.** The OpenRouter request now omits `diarize` and `keyterms[]`, so verbose_json word timestamps come back instead of falling back to plain text. `--fish-arm glossary` with a namespaced OpenRouter id is now `NOT RUN` before any request and points to the bare direct id `fish:transcribe-2-pro`, which still sends keyterms. The Fish OpenRouter cache key is versioned so text-only chunks and episodes from the old request shape are not reused; other entrants' caches stay valid.
