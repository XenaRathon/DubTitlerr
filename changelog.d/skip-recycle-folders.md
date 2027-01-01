### Fixed

- **Transcription, mining, repair, mux and the merge pass no longer work on recycled files.** They skip recycle and system folders (`#recycle`, `@eaDir`, `$RECYCLE.BIN`, `lost+found`) and hidden folders, except a hidden folder with a `{tvdb-N}` tag, which is a show (#521). Extras folders are now skipped by all of them too. A show you request is still processed, and so is a file you name outside an extras folder, and old mux backups are still pruned everywhere.
