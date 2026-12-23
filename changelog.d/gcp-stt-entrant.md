### Added

- **Google Cloud Speech-to-Text V2 entrant for the ASR bake-off.** `--models gcp:chirp_2` and `gcp:chirp_3` transcribe through regional `BatchRecognize` from Cloud Storage after uploading mono 16 kHz FLAC, split long `chirp_3` audio at quiet gaps with offset shifting, can send the show's glossary as speech-adaptation phrase hints (`--gcp-arm glossary`), derive cues from `reflow.py` and write `.srt` files with `--gcp-srt-dir`, report cue counts and unknown confidence, print a cost estimate and enforce `--gcp-max-usd`, resume finished files from cache, and take `--cleanup` to remove uploaded objects.

### Contract changes

- Added the opt-in `gcp:` bake-off entrants; the tool reads `GOOGLE_APPLICATION_CREDENTIALS`, `GCP_PROJECT_ID`, `GCP_STT_LOCATION` and `GCS_BUCKET` and has no pipeline dependency or new app setting.
