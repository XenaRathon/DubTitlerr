### Fixed

- **Review shortcuts ignore held modifiers (#380).** Shortcut keys with Ctrl, Cmd or Alt no longer stage an accept, reject, correct or remove choice; plain A, R, C and D still work.
- **Settings conflict reload keeps the other editor's Connections, keys and stage picks (#382).** After a 409 the page re-seeds Connections and stage picks from the server while keeping unapplied setting-row edits, so saving again no longer replaces the other editor's saved Connections or clears their keys.
- **A failed glossary show switch no longer shows the previous show's terms (#405).** The detail lists, version and wiki are cleared before a non-quiet load, so a failed load shows the error with no terms from the other show.
- **Connections can be named with a saved name as a prefix (#406).** Only rows seeded from the server are read-only, so typing `local2` into a new Connection when `local` is saved works; stage pickers list a shared live name once while it is being typed.
