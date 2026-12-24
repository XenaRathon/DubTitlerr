### Added

- **Gemini as an opt-in hosted speech provider.** Set `ASR_BACKEND=gemini` in Settings > Transcription (with `GEMINI_API_KEY`, or the variable named by `ASR_API_KEY_ENV`, and a short speech clip in `ASR_PROVIDER_TEST_CLIP`) to transcribe episodes with Google's `gemini-transcribe-1` through the normal pipeline. Audio is sent to Google in 420-600 s silence-cut chunks encoded as FLAC (MP3 96/64 kbps fallback when the 20 MB inline cap requires it), with no custom vocabulary (a word list disables word timestamps), punctuation preserved and word timestamps required. The setting states that episode audio is sent to Google and that the paid-tier list price is about $0.06 per 22-minute episode; the provider reports billed cost from `usageMetadata` to the monthly spending ledger. Looped replies (`finishReason` other than `STOP` with a line repeated 6+ times), truncated replies and empty replies where the audio has speech raise the typed provider error, so the failure setting handles them (no subtitle by default; local fallback only when `ASR_FALLBACK_TO_LOCAL` is on) and nothing wrong is written. Gemini is never the default.

### Contract changes

- Added the built-in hosted ASR provider name `gemini` (`gemini-transcribe-1`).
- `ASR_BACKEND`, `ASR_PROVIDER_TEST_CLIP` and `ASR_API_KEY_ENV` are now editable in Settings > Transcription.
