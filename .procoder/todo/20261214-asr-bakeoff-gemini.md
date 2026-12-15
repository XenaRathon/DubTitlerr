# feat(asr-bakeoff): Gemini transcription entrant, two arms, model id as a flag (#68)

Status: open
Created: 2026-12-14
Type: code
Assigned: coder@cmd-deepseek (code-coder2)
Reason: user via homelab-lead (2026-12-14): add Google's transcription models to #68; run gemini-transcribe-1 and gemini-3.5-transcribe; the key is in place on homelab as GEMINI_API_KEY.
Issue: XenaRathon/DubTitlerr#68
Owns: tools/asr_bakeoff.py (the new Gemini entrant, a shared silence-cut chunk helper, and the two API-entrant nits below), tests/test_asr_bakeoff.py (additions), docs/asr-bakeoff/README.md (a Gemini section), .procoder/todo/20261214-asr-bakeoff-gemini.md (Result only)
Checkout: /home/xena/work/code/DubTitlerr-gemini, branch `feat/asr-bakeoff-gemini`, from origin/feat/asr-bakeoff-api 11c3b6f (the OpenRouter entrant, merging to main now; the lead will merge main in)

## Description

Add a `gemini:<model>` entrant beside the `api:<model>` entrant you wrote. **Reuse its plumbing**: the urllib transport with redirects refused, backoff, Retry-After, the path-keyed per-chunk cache, not-run rows and key hygiene. Don't duplicate it; factor out what both need.

1. **Docs first:** fetch the live docs, cite them, and don't guess.
   - `ai.google.dev/gemini-api/docs/generate-content/transcribe` (ctx7 has gemini-3.5-transcribe).
   - `gemini-transcribe-1` is newer than ctx7, so read Google's live page for its request shape: `npx ctx7` first, then the live page through any web-fetch you have.
   - The request: `POST /v1beta/models/<model>:generateContent` with `generationConfig.audioTranscriptionConfig` (`word_timestamp`, `diarization`, `custom_vocabulary`, `mode`, language codes).
   - How audio is sent: inline data versus the Files API, the size limits, and the formats accepted.
   - Auth uses the `x-goog-api-key` header (never a URL query, which would land in logs). The key env var defaults to `GEMINI_API_KEY` (`--gemini-key-env`).
2. **The model is a flag:** `--models gemini:gemini-transcribe-1,gemini:gemini-3.5-transcribe`. Batch models only, not the `-live` ones.
3. **Two arms:** the docs say `custom_vocabulary` can't be combined with word timestamps or diarization.
   - `--gemini-arm timing` (a): `word_timestamp` and `diarization` on, with `mode` VERBATIM set explicitly (transcribe-1 requires it for word timestamps).
   - `--gemini-arm vocab` (b): `custom_vocabulary` = the show's glossary terms and names plus the honorifics -san, -kun, -sama, -senpai and -chan, capped at the documented limit (1000), with truncation logged. Find the glossary the way `--qwen-context` and `tools/glossary_asr_bakeoff.py` do (reuse `find_glossary` and `prompt_for`).
   - The report label carries the model and the arm.
4. **Chunking:** a shared helper that splits at the quietest gap inside a window (for example 10-14 min). That catches the eyecatch on a ~23 min episode, and later chunks are offset correctly.
   - Limits per model and arm: below 15 min for transcribe-1 with diarization; at most 30 min for 3.5 with timestamps or diarization; otherwise the documented per-request maximum. Read these limits from the docs.
   - Make the helper usable by the `api:` entrant too, behind a flag that defaults to today's behaviour.
5. **Audio format:** per the docs. Prefer 16 kHz mono FLAC where the size allows, otherwise MP3 at 64-96 kbps. Record the codec in the label, since other entrants get WAV.
6. **Speakers:** keep the per-word or per-segment speaker ids in the report rows, for the later speaker/SDH metric. Don't build the metric.
7. **Nits from the API entrant review, fix both:**
   - N1: add a same-`--out` rerun test with show-a/S01E01.mkv then show-b/S01E01.mkv, covering the episode cache.
   - N2: an auth stop after only error rows should report as ok with error rows, like the rate-limit path, not "did not load".
8. **README:** the two arms and why, the per-model chunk limits, the free-tier limits (user's figures: 30 RPM, 100k TPM, 300 RPD; marked unverified unless the docs confirm them), and a plain privacy note: the free tier may use inputs to improve Google's products.
9. **Tests**, with no network: a stub transport. Cover the request shape per arm and model, the vocabulary build and cap, the chunk planner, the speaker ids, key hygiene (the header, never the query, and no key in output or cache) and redirect refusal. Run them in a CI-only venv. **No live API call.**

## Acceptance criteria

- [ ] gemini:<model> entrant with arms timing (word_timestamp+diarization, VERBATIM) and vocab (custom_vocabulary from glossary + honorifics, capped, logged), request shape cited from current/live docs for both models; key via x-goog-api-key from --gemini-key-env (default GEMINI_API_KEY), never in URL/output/cache; reuses the API entrant's transport with redirects refused.
- [ ] Shared silence-gap chunker with per-model/arm limits (tests); codec and arm in the label; speaker ids kept in rows; nits N1 and N2 fixed with tests.
- [ ] README Gemini section (arms, limits, privacy); tests in .venv and CI-only venv, full suite and gate pass (pasted); no live call; `git diff --stat` against the API branch lists only Owns files.

## Evidence

## Result
