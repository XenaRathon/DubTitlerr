### Changed

- **Gemini skipped-tag and token logging.** Each Gemini chunk now logs its number of timed words, every numeric `usageMetadata` field (including `candidatesTokenCount`), and every ignored bracketed non-speech tag with the tag text truncated and API keys redacted. A supervised run therefore shows what the word check skipped and how tokens were counted without exposing the key.
