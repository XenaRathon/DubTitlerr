### Added

- **Fish Transcribe 2 Pro entrant for the ASR bake-off.** `--models fish:<model>` runs Fish's hosted speech-to-text model through the shared API transport (OpenRouter for namespaced ids, Fish's own `/v1/asr` for bare ids), with `--fish-arm none|glossary` keyterm arms fitted to Fish's documented limits, word timestamps, tag-stripped scoring with raw tagged text and speaker turns kept for later speaker scoring, and explicit `confidence_source: none`.
