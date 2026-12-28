### Fixed

- **State-store export keeps a differing destination unless `--force` is passed (#386).** `export --apply` skips and reports a file whose bytes differ from the row instead of overwriting it, and exits non-zero; a database is bound to one library root so import, export and prune refuse another root, and `prune` skips a video it cannot inspect instead of deleting its rows.
- **Re-open and glossary re-apply keep a hand-edited subtitle as `.bak` (#387).** Both tools move a `.ass` the delivered stamp no longer vouches for to a free `.bak` name instead of deleting it, while still rebuilding and delivering the `.srt`.
- **`reapply_glossary` wraps cues and resolves any show layout (#398).** Rebuilt cues use the same wrapping as `recreate_srt`, and the glossary lookup walks ancestors for the show so flat, season and arc layouts resolve; an unresolved lookup is logged.
