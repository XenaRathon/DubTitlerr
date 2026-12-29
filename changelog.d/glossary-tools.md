### Fixed

- **Rejected or deleted glossary names stay gone (#385).** Glossary acquire's tier B skips terms a person already rejected or acquired and never replaces a flag another producer owns; deleting a name on the glossary page records it in `deleted_names`, which `mine_glossary.py` no longer re-adds.
- **Glossary acquire context lookup is linear in lines plus terms (#392).** `context_lines` matches tokens through one trie walk per line instead of one regex per term per line, and an acquire run reuses one episode-text read across its lookups.
- **`glossary_audit --fix` and `glossary_doctor --fix` write safely (#397).** Both hold the glossary lock for the read-modify-write, keep numbered backups (`.bak`, `.bak.1`, ...) instead of overwriting the original, and the doctor writes atomically like the audit. `no-match` still reports junk names, but a name the wiki titles in full as a whole word is protected.
- **A yes on a flagged non-wiki respelling is refused (#417).** `glossary_acquire.accept_effect` refuses a `not-a-wiki-candidate` canonical instead of turning it into a show-wide `hard_fixes` entry.
