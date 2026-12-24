### Added

- **Choose what happens when a hosted speech service fails mid-run.** By default an episode whose hosted ASR provider fails, is out of credit or is refused by the monthly spending limit gets no subtitle, keeps a failed `transcribe` stage record and crash record, is retried on the next sweep and shows its failure reason on the Status dashboard. The new editable setting `ASR_FALLBACK_TO_LOCAL` (default off) turns on a fallback to local faster-whisper using `WHISPER_MODEL` (default `large-v3-turbo`) for that episode; the fallback is logged, recorded in the episode's `words.json` metadata (`fallback`) and QC sidecar (`asr_fallback`), and a successful retry clears the earlier failed stage record. A different model is never used without the setting on, and local faster-whisper/audio.cpp behaviour is unchanged. The Status dashboard adds a Reason column fed by `/api/status`'s new `failure_reason` field.

### Contract changes

- Added editable env var `ASR_FALLBACK_TO_LOCAL` (bool, default off, scope `gen`, applies `next_show`).
- `GET /api/status` episode objects now include `failure_reason` (string or `null`).
