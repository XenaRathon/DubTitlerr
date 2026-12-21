# feat(tools): Fish Transcribe 2 Pro entrant for the ASR bake-off (scorecard 2026-12-21)

Status: open
Created: 2026-12-21
Type: code
Assigned: coder@pi OpenDesign 1214 (code-coder), reviewer: (code-reviewer2); critic: Freebuff after a reviewer pass
Reason: The office owns the bake-off; the 2026-12-21 scorecard lists Fish Transcribe 2 Pro as unrun, and its free windows end 2026-12-31 (Vercel AI Gateway) so it goes first. Homelab runs it after merge.
Owns: tools/asr_bakeoff.py, tests/test_asr_bakeoff.py, docs/asr-bakeoff/README.md (a new Fish section only), changelog.d/ (one new fragment), .procoder/todo/20261221-asr-bakeoff-fish.md
Checkout: /home/xena/work/code/DubTitlerr-fish, branch `feat/asr-bakeoff-fish`, from origin/main ba1bd74

## Description

Read `~/work/code/.team/roles/coder.md` and `AGENTS.md` first. Another entrant for `tools/asr_bakeoff.py`. The repo is public: no personal names, local paths or keys anywhere.

Fish Transcribe 2 Pro (model `transcribe-2-pro`) is a hosted speech-to-text model. Checked facts (read the pages again before you rely on them and cite them in the Result; do not build from memory):

- Fish's own API: `POST https://api.fish.audio/v1/asr`, multipart, header `model: transcribe-2-pro`. Fields include `keyterms` (up to 128 words or short phrases, each at most 50 characters and 8 words, 1024 tokens in total), `ignore_timestamps` (default true; set false for word-level `segments` of `{text, start, end}` in seconds), `tag_audio_events` (default true; disable with false), and speaker turns as inline `<|speaker:N|>` markers and a `speaker_turns` array. Recordings up to 60 minutes. Docs: https://docs.fish.audio/features/speech-to-text and https://docs.fish.audio/api-reference/endpoint/openapi-v1/speech-to-text
- OpenRouter route: model `fish-audio/transcribe-2-pro:free` on `POST https://openrouter.ai/api/v1/audio/transcriptions` (listed fields: `response_format`, `timestamp_granularities`, `diarize`, `keyterms`, `prompt`). Free-variant limits: 20 requests per minute, 1,000 per day with at least 9 credits purchased. Docs: https://openrouter.ai/fish-audio/transcribe-2-pro:free/llms.txt and https://openrouter.ai/docs/api_reference/limits
- Fish does not document per-word confidence. Whatever the response lacks must surface as unknown under the 0.4.5 contract (`confidence_source: none`), never as clean.
- The free tier is non-commercial per Fish's terms (https://fish.audio/terms/); say so in the README section.

Build:

1. **Transport.** Reuse the existing `api:` entrant's HTTP path (`run_api`, chunking, caching of finished chunks) where the endpoint is OpenAI-shaped (the OpenRouter route). If Fish's own `/v1/asr` needs a different request shape, add the smallest separate path. The entrant takes the base URL and the NAME of the environment variable holding the key (existing flags); the key is read from the environment, never printed, logged, cached or put in the report. A failed chunk is named in the report with the server's error; HTTP 429 is retried with backoff and logged, not hidden.
2. **Two arms.** (a) no key terms; (b) `keyterms` from the show's glossary names, reusing the glossary lookup and the inventory the Granite biasing path uses (`fit_granite_keywords` style fitting to the 128-term, 50-character, 8-word limits; log what was dropped). Labels carry the arm, as the Granite entrant does.
3. **Word timestamps on**, and the entrant reports whether word-level times came back.
4. **Tags.** Speaker markers and audio-event cues (`<|speaker:N|>`, `[laughter]`, bracketed emotion cues, any language) must never count as words. Strip them before WER the way the #136 stripping does; add a test that proves each tag type cannot be scored as a word. Keep the raw tagged text and the speaker turns in the report in the shape the Granite and Gemini entrants use, so #134 can use them later. Do not build a speaker metric here.
5. **Confidence.** Unknown: the report and the episode records say so explicitly.
6. **Tests.** No network and no real key: stub the HTTP seam with recorded-shape fixtures (OpenRouter shape and Fish shape if you add it). Cover key-term fitting and limits, 429 backoff, the failed-chunk report, tag stripping, the missing-confidence case, the key never appearing in any output, and the CI-only import (no heavy modules).
7. Merge origin/main into your branch before you finish.

Out of scope: running the entrant (homelab does, after the user approves the key and the audio leaving the host), any pipeline change, any default change. The changelog line goes in `changelog.d/` as a fragment, not in CHANGELOG.md.

Run the full suite with `.venv/bin` first on PATH and `procoder check`; paste the exact outcome in the Result. Commit on the branch with NO trailer of any kind and no personal names or local paths. Don't push.

## Acceptance criteria

- [ ] A Fish entrant runs through the existing API transport (OpenRouter route) with a no-key-terms arm and a glossary key-terms arm, word timestamps on, and every doc claim cited in the Result.
- [ ] Speaker and audio-event tags cannot reach WER text (a test per tag type); confidence is reported as unknown; the key never appears in any output (a test).
- [ ] Tests need no network or key; the CI-only import loads no heavy module; the full-suite outcome and gate are pasted exactly; `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

## Result
