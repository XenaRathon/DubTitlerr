### Added

- **A cleaner for glossaries you share.** `python -m tools.clean_glossaries` lists the ordinary words a glossary would carry to other users, removes them with `--write`, or writes a contribution's share copy with `--share-to DIR`. Verified names and curated glossaries keep every word. It needs the word list (`wamerican` or `WORDLIST_PATH`) and stops without it.
