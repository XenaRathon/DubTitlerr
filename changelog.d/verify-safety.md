### Fixed

- **Glossary verify leaves terms pending when the model backend cannot answer (#383).** A connection failure, empty reply, or reply with no decodable JSON object no longer marks the term verified or flags it as a no-match.
- **Glossary verify auto-writes only a normalised wiki candidate (#384).** A canonical that is not one of the term's offered wiki candidates is flagged `not-a-wiki-candidate` instead of written, and a raw wiki disambiguator or subpage is stripped rather than added to names or phrases.
- **Glossary verify does not cache a title list whose redirect aliases failed (#396).** A failed or partial alias fetch still serves titles and hands its partial aliases and page types to the current run, but the cache stays unwritten so the next run retries; a cached index with no alias map is refreshed.
