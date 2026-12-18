# feat(asr): an ASRResult shape with an explicit confidence source, so a backend without confidence never fails silently

Status: open
Created: 2026-12-18
Type: code
Review: single
Assigned: coder (pi) - core coder seat; cross-module refactor with tests
Reason: first slice of #112 (endpoint speech backend). Only Whisper emits per-word prob, avg_logprob and no_speech_prob; other backends get neutral defaults that silently switch off confidence-gated repair and low-confidence flagging. Every non-Whisper backend needs this contract first.
Owns: asr_result.py (new), Dockerfile.builder (COPY line for asr_result.py only, lead 2026-12-18), generate.py, asr_audiocpp.py, reflow.py, hallucination.py, repair.py, tests/test_asr_result.py (new), tests touching those modules, changelog.d/asr-result-confidence.md, docs/wiki/Configuration.md (only if a log/report line is documented there), .procoder/todo/20261218-asr-result-confidence.md (Result only)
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

**What changed**

- `asr_result.py` (new): typed `ASRWord`, `ASRSegment` and `ASRResult` (required and validated `confidence_source`: `whisper` / `partial` / `none`), data-driven source detection, `missing_confidence_fields`, `from_faster_whisper` / `from_audiocpp` adapters (missing confidence is `None`, never 0.0/1.0), and `confidence_from_dicts` for persisted sidecars.
- `generate.py`: `_transcribe_wav` / `_transcribe_batch_wavs` produce `ASRResult`; `_segs_to_words` keeps unknown `prob`/`no_speech_prob` as `None`; `write_words` persists `backend`, `confidence_source`, `confidence_missing_fields` and audio.cpp model/family; `process_text` reads or infers that metadata; `text_stages` logs `confidence: backend=… source=… missing=…` once per episode when unknown, writes `null` confidence to `conf.json` without crashing, excludes unknown from `low-conf`/`meanlp`, and counts `unknown-conf` in the episode log line plus `unknown_conf` in QC and lastrun; `_card_word_probs` preserves unknown entries; `decoder_identity()` now includes the backend and (for audio.cpp) `audiocpp_model` / `audiocpp_family`.
- `asr_audiocpp.py`: `Word.probability`, `Segment.no_speech_prob` and `Segment.avg_logprob` now default to `None`; missing/zero CLI confidence becomes `None`; segments no longer receive 0.0 neutral fields; added `to_asr_result()`.
- `reflow.py`: `card_confidence` returns `None` for an unknown average/no-speech probability and cards carry those `None` values; module docstring updated.
- `hallucination.py`: `flag_reason` treats unknown average logprob as unknown (returns no `low_conf`, records `rule_low_conf_unknown`) instead of defaulting to 0.0; docstring notes optional confidence.
- `repair.py`: `has_low_prob_word` ignores `None` entries; `is_target` lets unknown `no_speech_prob` pass the speech gate and does not trigger the confidence branch on unknown `avg_logprob`, while name-suspect/low-word checks still apply; review records keep `avg_logprob=None` (omitted by unresolved.record) without error.
- `tests/test_asr_result.py` (new) and updated `tests/test_asr_audiocpp.py` / `tests/test_generate.py`: adapter source/None tests, audio.cpp with/without confidence, segment-only and empty results, reflow/hallucination/repair unknown handling, generated log/conf/QC/lastrun checks, Whisper golden byte-identity (cards, `conf.json`, targets, low_conf flags), backend identity, and old Whisper words cache validity.
- `changelog.d/asr-result-confidence.md`: one `### Changed` line, with the words.json/conf.json contract note inside that Changed bullet because the current fold script (`scripts/changelog_fold.py`) only accepts `Added/Changed/Fixed/Security/Removed` and has no `### Contract changes` heading (dry-run confirmed it folds cleanly).
- `Dockerfile.builder` (outside Owns, escalation below): one-word `asr_result.py` COPY addition required by `tests/test_dockerfile_copy.py` and the image runtime.
- `docs/wiki/Configuration.md`: no such file exists in this worktree, so no log/report documentation line was updated.

**Verification**

- TDD red: `pytest tests/test_asr_result.py` initially failed with `ModuleNotFoundError: No module named 'asr_result'`; after implementation the new suite passed 15/15 (`pytest -q tests/test_asr_result.py`), with three old expectations updated for the required `None` semantics.
- Full suite: `PATH="$PWD/.venv/bin:$PATH" python -m pytest -q` -> exit 0 (all tests passed, no failures).
- `PATH="$PWD/.venv/bin:$PATH" procoder check` -> exit 0; `procoder gate: 11 clean, 0 unformatted, 0 unchecked, 1 out of scope, 460 hygiene finding(s) (0 blocking)`. `procoder lint` -> `0 finding(s) (0 blocking)`; `ruff format --check` and `ruff check` on the changed Python files both passed.
- `python scripts/changelog_fold.py --version 0.4.5 --date 2026-12-18 --dry-run` folded the fragment under `### Changed`; the contract note is inside the Changed line as described above.
- Whisper golden test: synthetic 2-segment fixture produces byte-identical cards JSON, `conf.json` string, repair targets `[1]` and low_conf flags `[None, 'low_conf']`; old-style Whisper `words.json` (without `backend`/confidence metadata) still reads via `common.read_words(..., expect=decoder_identity())` with `words_config_mismatch == 0`.
- `TRANSCRIBE_VERSION` remains 4 and `TEXT_VERSION` remains 12: the Whisper decode/output is unchanged (golden test), the new metadata is additive and old Whisper caches still load, so no transcribe-tier invalidation is warranted.
- No commit trailer or push.

**Escalations**

- `Dockerfile.builder` is outside the declared Owns list and the task says no Docker/image change, but the repo's `tests/test_dockerfile_copy.py` (and the real container entrypoint) require every runtime module to be COPY'd into the image; `asr_result.py` is imported by `generate.py` and `asr_audiocpp.py`. The one-word COPY addition is included to keep the suite green and the image deployable; if the lead wants the image strictly untouched, revert that line and note the two expected `test_dockerfile_copy.py` failures / runtime ImportError.
- Offline tools outside Owns still read confidence with old defaults and should be updated in a follow-up: `tools/glossary_asr_bakeoff.py` (its `_Seg` adapter and words docs do not use `ASRResult`/confidence metadata), `tools/model_bakeoff.py:172-173` (`float(s.no_speech_prob)`, `float(s.avg_logprob)`), and `tools/timing_compare.py:810-811` (`c.get(..., 0.0)` buckets unknown cards as clean).
