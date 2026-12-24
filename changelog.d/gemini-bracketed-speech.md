### Fixed

- **Bracketed speech can no longer be hidden from Gemini's word check.** Only a short explicit list of non-speech tags (music, laughter, applause, sighs, coughs, and similar) is ignored in `[...]`, `(...)`, `{...}` and `<...>` forms; any other bracketed or angle-bracketed text must be present in `words[]` or the chunk is refused like any other missing word. A failure inside the chunk diagnostic log can no longer raise or change a billed chunk's outcome, and the no-candidates log line and final key redaction are pinned by tests.
