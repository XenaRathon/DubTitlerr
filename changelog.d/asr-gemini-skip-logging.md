### Changed

- **Gemini skipped-tag and token logging.** Each Gemini chunk now logs its number of timed words, every numeric `usageMetadata` field (including `candidatesTokenCount`), and every ignored bracketed non-speech tag with API keys redacted before the tag text is truncated. This includes chunks whose reply is then refused (truncation, loop, missing-word or untimed reply), so a supervised run shows what the word check skipped and how tokens were counted without exposing the key.
