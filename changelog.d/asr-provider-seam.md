### Added

- **Hosted speech-provider seam.** `ASR_BACKEND` can select a registered hosted speech provider; providers implement one interface, verify word timestamps on a short test clip before episode audio is sent, expose a per-request cost and pre-request hook, and surface failures as one typed error without falling back to another model. A passing clip check is cached under CONFIG_DIR (never GLOSSARY_DIR) by provider, clip content hash and decoder identity so later sweeps do not resend it; the first untimed episode result drops that cached pass and stops the show with exit 2 instead of re-billing episodes. A legitimately empty episode transcript is committed once like the local backends rather than retried every sweep.

### Contract changes

- Added env vars `ASR_PROVIDER_TEST_CLIP` (default empty) and `ASR_API_KEY_ENV` (default empty).
- `ASR_BACKEND` now accepts a registered hosted provider name as well as the built-in faster-whisper (`faster-whisper`, `whisper`) and audio.cpp aliases; an unknown or unregistered value is refused with a clear error instead of falling back to faster-whisper.
