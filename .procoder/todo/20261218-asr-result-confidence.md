# feat(asr): an ASRResult shape with an explicit confidence source, so a backend without confidence never fails silently

Status: open
Created: 2026-12-18
Type: code
Review: single
Assigned: coder (pi) - core coder seat; cross-module refactor with tests
Reason: first slice of #112 (endpoint speech backend). Only Whisper emits per-word prob, avg_logprob and no_speech_prob; other backends get neutral defaults that silently switch off confidence-gated repair and low-confidence flagging. Every non-Whisper backend needs this contract first.
Owns: asr_result.py (new), generate.py, asr_audiocpp.py, reflow.py, hallucination.py, repair.py, tests/test_asr_result.py (new), tests touching those modules, changelog.d/asr-result-confidence.md, docs/wiki/Configuration.md (only if a log/report line is documented there), .procoder/todo/20261218-asr-result-confidence.md (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-asrresult, branch `feat/asr-result-confidence`, from origin/main bb9e7d3

## Description

Read the research first: /home/xena/work/code/.team/research/112-endpoint-asr-inputs.md, sections 1 and 3 (every reader of prob / avg_logprob / no_speech_prob with file:line and today's behaviour when missing).

Build, in a new module `asr_result.py`:
1. A small typed shape for a transcription result: segments (start, end, text, optional avg_logprob, optional no_speech_prob) and words (word, start, end, optional prob), plus a REQUIRED `confidence_source` field: `"whisper"` (all three fields real), `"partial"` (some present), or `"none"` (backend gives no confidence). `None` means unknown, never zero and never full confidence.
2. Adapters: faster-whisper segments -> ASRResult with source "whisper" (values unchanged); `asr_audiocpp` -> ASRResult with its real per-word confidence where it has one and `None` for the segment fields, source "partial" or "none" as the data says. Replace the neutral defaults (prob 1.0, nsp 0.0, avg_logprob 0.0) with `None` at the adapter boundary.
3. Consumers treat unknown as "unknown, do not reject and do not mark clean": generate.py (`_segs_to_words` 1175-1188, conf rows 1019-1026, 1054, 1072, `_card_word_probs` 565), reflow.py (`card_confidence` 415-418, 628-629), hallucination.py:179, repair.py (318, 324, 326, and the review records). A card whose confidence is unknown is neither excluded from repair (today a missing no_speech_prob reads as 1.0 and drops it) nor treated as confident; it stays eligible through the rules that do not need confidence (e.g. the glossary name check) and is counted.
4. Visible defaults: when a run has unknown confidence, log once per episode which fields were missing and from which backend, and add a counter to the existing per-episode summary/log line. No silent fallback anywhere.
5. `decoder_identity()` becomes backend-aware: it includes the backend (and the audio.cpp model/family for that backend). For the default faster-whisper backend the identity and the words.json cache must stay valid: an existing Whisper words.json is NOT invalidated by this change (test it). Do not bump TEXT_VERSION; bump TRANSCRIBE_VERSION only if the Whisper path's output changes, and say in the Result why you did or did not.
6. Behaviour lock for Whisper: on the default backend, cards, conf.json, repair targets and low_conf flags are byte-identical before and after (golden test on a fixture built from synthetic segments, no real subtitle or dub text).
7. Fragment `changelog.d/asr-result-confidence.md`: `### Changed` line, plus a `### Contract changes` line if words.json or conf.json gain or change a field (the contract-changes heading may not exist on main yet; if the fold script on main does not know it, put the contract note inside the Changed line and say so in the Result).

Out of scope: no endpoint backend, no new env var, no Docker or image change, offline tools/ (list any needed follow-up in the Result).

Gate: full suite (`PATH="$PWD/.venv/bin:$PATH" python -m pytest -q; echo EXIT=$?`) and `procoder check`, outputs pasted. Test wide: Whisper fixture, audio.cpp fixture with and without per-word confidence, a segment-only result, an empty result. Commit with no AI trailer, don't push. Leave the Evidence section empty.

## Acceptance criteria

- [ ] `asr_result.py` defines the result shape with a required confidence_source; both backends produce it, and unknown confidence is `None`, not a neutral number.
- [ ] No consumer rejects, drops or marks clean a card because confidence is unknown; unknown is logged once per episode and counted in the episode summary.
- [ ] Default faster-whisper behaviour is unchanged: golden test shows identical cards, conf.json, repair targets and low_conf flags, and existing Whisper words.json caches stay valid.
- [ ] `decoder_identity()` names the backend; the Result says whether TRANSCRIBE_VERSION changed and why.
- [ ] Full suite and procoder check pass; diff --stat lists only Owns files.

## Evidence

## Result

