### Added

- **Community glossary validation and additive merge.** `community_glossary.py` validates untrusted shared glossary files with the editor's term rules and the wiki URL guards, merges only missing names, phrases, fixes and settings without overwriting local values or review state, and prepares a share copy that drops ordinary single-word names unless they are verified or curated.
