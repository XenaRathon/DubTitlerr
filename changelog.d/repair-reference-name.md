### Added

- **Repair also checks a line whose reference names someone it does not.** A line is now sent to repair when a glossary name is in its reference subtitle but not in the line, and a word of the line is spelled like it, even when the transcription was confident. Expect about 6 more repair calls per 22-minute episode (#459).

### Changed

- **The name accuracy tool stops without the word list.** `tools/name_accuracy.py run` no longer measures on the small bundled list, where line selection differs from production. `--allow-missing-wordlist` runs anyway and marks the report.
