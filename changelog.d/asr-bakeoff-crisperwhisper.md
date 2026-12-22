### Added

- **CrisperWhisper 2.0 entrant and Distil-Whisper large-v3.5 routing in the ASR bake-off.** `nyralabs/CrisperWhisper2.0_*` runs on the `crisperwhisper` transformers backend in its own venv with `--crisper-mode verbatim|intended` (default `intended`), no hotwords, the package longform path, word timestamps, carried word confidence or explicit `confidence_source: none`, and tag-stripped scoring; `distil-large-v3.5` is documented as the faster-whisper id.
