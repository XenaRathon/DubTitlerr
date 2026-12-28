# fix: transcription must not lose a working subtitle or take the wrong transcript (#369 #368 #394)

Status: closed 2026-12-28
Created: 2026-12-28
Type: code
Review: full
Route: none
Assigned: coder (dubtitlerr-coder), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Reason: audit fixes wanted before 0.6.0.
Owns: generate.py, tests/, changelog.d/, this file (Result only)
Checkout: /home/xena/work/dubtitlerr/DubTitlerr-transcribe (worktree, from origin/main)

## Description

Read the repo AGENTS.md first. Fix audit items 17 (#369, do this first: re-transcription removes the working subtitle before a replacement exists), 16 (#368, a video replaced during transcription gets the old transcript) and 43 (#394, a file with no English audio loads the speech model on every sweep). The details are the matching rows of `/home/xena/work/dubtitlerr/.team/notes/audit-20261228.md` and the two checks beside it (`audit-verify-reviewer.md`, `audit-verify-critic.md`), which correct some rows. Tests first, with invented names and lines. Commit messages may say "Fixes #N". Before finishing, run `procoder format` on this task file via a temp file, confirm `procoder check` shows 0 unformatted, and commit.

## Acceptance criteria

- [x] Each listed issue is fixed with a test that failed before.
- [x] Result says for each what changed and whether already processed episodes or existing glossaries are affected; no version is bumped.
- [x] `procoder check` and the Python suite pass.

## Evidence

<!-- close-gate:begin sha256=2d66b69fba1e849b7cd4403b502c1948c60d2d85a3b54e9f63ad0b12f158005e -->

Head: 1e3d461b373fc1c589c657d00defa17cc340e455
Criteria sha256: 210a603270ce2d581210d690132a157b734779c302737b6596a5972878388b66

- reviewer: dubtitlerr-reviewer; review_sha 1e3d461b373fc1c589c657d00defa17cc340e455; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261228-transcribe-safety/reviewer-1e3d461.json; findings: 0 blocker, 0 should-fix, 1 nit, 0 info
- critic: dubtitlerr-critic; review_sha 1e3d461b373fc1c589c657d00defa17cc340e455; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261228-transcribe-safety/critic-1e3d461.json; findings: 0 blocker, 0 should-fix, 4 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52406766444/job/162108587696 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52406766444/job/162108588045 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52406766444/job/162108588059 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/162108958975                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52406769850/job/162108592084 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52406769850/job/162108591893 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52406769850/job/162108591511 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52406769850/job/162108592125 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52406769850/job/162108591960 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52406769850/job/162108592079 |

<!-- close-gate:end -->

## Result

1. **What changed**
   - `generate.py`:
     - #369: `text_stages()` treats zero cues as a failed stage before writing any sidecar and before dropping parked copies. A failed single/batch/text-tier attempt restores the sidecars it parked (`restore_parked_sidecars`); same-file version bumps park only after preflight passes, so `no-eng-dub`/capped/failed attempts keep the working subtitle. Old-video/mismatched sidecars are still parked before the stale-version skip guards.
     - #368: `process()` and the batch path capture the video's size/mtime before extraction and discard the transcript as `video-changed` if the file changed during extraction/ASR, removing the in-flight `.fail` marker and restoring parked sidecars without writing words, sidecars or a pending marker.
     - #394: `main()` defers `_load_model()` to the first file that passes preflight via `_ACTIVE_MODEL_LOADER`; single and batch paths call `_ensure_model_loaded()` only when work survives preflight, so a sweep whose only files are `no-eng-dub` performs no model load.
   - `tests/test_generate.py`, `tests/test_generate_batch.py`, `tests/test_asr_provider.py`, `tests/test_asr_result.py`: new tests for replaced-video discard (extract and ASR timing, single and batch), failed-run restore after version bump and text replay, zero-cue failure, and no-model-load no-English sweep; updated old tests that pinned empty-srt acceptance or pre-preflight parking.
   - `changelog.d/transcribe-safety.md`: fixed entries for #369, #368, #394.
   - **Effects:** already processed episodes are not forced to re-transcribe; no version is bumped (`TRANSCRIBE_VERSION`/`TEXT_VERSION` unchanged). A failed re-run now leaves the previous subtitle usable instead of only `.stale`; a zero-cue run fails and retries rather than delivering an empty subtitle. Existing glossaries are unaffected; no glossary file changed.

2. **Evidence**
   - Tests first: `python -m pytest tests/test_generate.py -k 'video_replaced or failed_rerun_restores or zero_cue or text_stages_refuses or failed_text_replay or only_no_english' -q` -> 7 failed before the fix; after the fix the same selection passed (7 passed), later extended with the batch-item test.
   - Targeted suites: `python -m pytest tests/test_generate.py tests/test_generate_batch.py tests/test_stale_republish.py tests/test_sidecar_followups.py tests/test_sidecar_output.py tests/test_asr_provider.py tests/test_asr_failure_setting.py tests/test_deleted_sidecar.py -q` -> all passed.
   - Full suite: `python -m pytest -q` -> all tests passed except 3 unrelated environment/Python-3.14 failures in untouched tests (`tests/test_community_glossary.py::test_deeply_nested_json_raises_value_error_not_recursion_error`, `tests/test_review_webhooks.py::test_deeply_nested_json_returns_400_on_all_routes`, `tests/test_export_subtitles.py::test_publisher_processes_every_show_when_ffmpeg_reads_stdin`; tracebacks show Python 3.14 nested-JSON behavior and a subprocess missing user-site `pysubs2`, neither touching changed paths).
   - `procoder check` -> `procoder gate: 7 clean, 0 unformatted, 0 unchecked, 0 out of scope`; the only blocking finding was `python tests: FAILED`, caused by the same three unrelated full-suite failures above (no formatter, conflict-marker, junk, secret or attribution findings).

3. **Escalations**
   - None for these issues. The three full-suite failures above are outside the #369/#368/#394 changes and left untouched.

### Fix round after critic REJECT (82ab548)

1. **What changed**
   - `generate.py`:
     - C1 (blocker): a hosted provider's empty/zero-cue transcript still fails (no 0-byte `.srt`, no empty words cache) but now records a billed hosted strike via `_record_hosted_empty_strike()` into the existing `.dubtitles.crash.json` retry record, so sweeps stop after `HOSTED_RETRY_LIMIT` (3) instead of re-sending forever. `_commit_transcription()` clears that retry record only when the status is `ok`, and parked sidecars are restored on the failed status, keeping the old working subtitle. No dependency on a new state file.
     - C2: `_commit_transcription()` now takes the video `identity` captured before extraction, re-checks it after `punctuation.restore()` (the LLM-call window) and returns `video-changed` without writing words/pending/sidecars; `write_words()` accepts `video_identity=` and `common.write_pending()` gets the captured `size`/`mtime` via its `stamp=` argument, so neither re-stats the video at commit time.
     - C3: `_prepare_batch()` restores parked sidecars for every already-ready item and the current stem on both `RuntimeError` and `BaseException` exits before cleaning its temp dir.
     - C4: the batch fallback for a model with neither `transcribe_batch` nor `transcribe` now passes the prepared WAV tuple to `process(v, prepared=item)` so each WAV is extracted once; `use_batch` uses `hasattr(WMODEL, "transcribe_batch")` whenever a model is already known and falls back to the backend check only while the model is still lazy-loaded.
     - C5: hosted provider creation and `_log_asr_sweep_estimate()` moved into the lazy model loader, so a hosted sweep whose files are all `no-eng-dub` neither creates the provider nor logs an estimate (no audio sent before either).
     - C6 (info): a first-run zero-cue failure no longer writes an empty `words.json` (`write_words` is skipped when the decoded word list is empty); the accepted 1 s size/mtime identity tolerance and identity=None skip remain unchanged (the tolerance matches `common._stamp_matches_file`'s accepted default).
   - Tests:
     - `tests/test_asr_provider.py`: restored the regression test removed in `438b41ee` (same name `test_an_empty_transcript_is_accepted_and_not_resent_or_rebilled_on_the_next_sweep`). Its assertions were changed only because the task's #369 fix makes zero cues a failed stage instead of accepting an empty transcript: it now asserts `failed` + no empty sidecar/words/pending/fail, a crash-record strike per attempt, `failed` twice more up to `HOSTED_RETRY_LIMIT`, total provider requests capped at clip + 3 episodes, then `hosted-retry-capped` and `_preflight_video() == "hosted-retry-capped"`. Added `test_a_hosted_empty_transcript_keeps_the_old_working_subtitle` and `test_a_hosted_sweep_of_only_no_english_audio_never_creates_the_provider`.
     - `tests/test_generate.py`: added replaced-during-punctuation discard/restore test.
     - `tests/test_generate_batch.py`: added parked-sidecar restore tests for `RuntimeError` and `KeyboardInterrupt`, and a test that a model without `transcribe_batch`/`transcribe` extracts each WAV once; updated the existing fallback test's fake `process` signature to accept the prepared argument (assertions unchanged).
     - `tests/test_stale_republish.py`: added tests for captured video identity passed to `write_words` and `write_pending`.
     - `tests/test_asr_spend.py`: the estimate test's fake `process` now calls `_ensure_model_loaded()` (as real `process()` does after preflight) because provider setup/estimate moved to the lazy loader; all assertions unchanged.
   - `changelog.d/transcribe-safety.md`: noted the hosted empty-transcript strike/cap.

2. **Evidence**
   - New/regression tests first: targeted new tests failed before the fix (C3/C4 failures shown: parked ep0 stayed `.stale`, WAVs extracted four times); after the fix all added/restored tests passed (`9 passed`).
   - Targeted suites: `python3 -m pytest tests/test_generate.py tests/test_generate_batch.py tests/test_stale_republish.py tests/test_sidecar_followups.py tests/test_sidecar_output.py tests/test_asr_provider.py tests/test_asr_failure_setting.py tests/test_deleted_sidecar.py tests/test_asr_result.py tests/test_asr_spend.py -q` -> all passed.
   - Full suite: `python3 -m pytest -q` -> the same 3 pre-existing environment/Python-3.14 failures in untouched tests (`tests/test_community_glossary.py::test_deeply_nested_json_raises_value_error_not_recursion_error`, `tests/test_export_subtitles.py::test_publisher_processes_every_show_when_ffmpeg_reads_stdin`, `tests/test_review_webhooks.py::test_deeply_nested_json_returns_400_on_all_routes`; tracebacks show Python 3.14 nested-JSON behavior and a subprocess missing user-site `pysubs2`).
   - `procoder check`: run after formatting; 0 unformatted findings, only blocking finding is `python tests: FAILED` from those same 3 unrelated full-suite failures.

3. **Escalations**
   - None.

## Review

82ab548 critic @ dubtitlerr-critic: REJECT, verdict file reviews/20261228-transcribe-safety/critic-82ab548.json
criteria 2/3 met; not met: 1 (Targeted suites passed and base 438b41ee lacks _video_identity, _ensure_model_loaded, and zero-cue rejection (old text_stages([]) returned 'ok' and wrote empty .srt). However, the zero-cue fix regresses hosted empty-transcript billing protection (C1, blocker), _commit_transcription leaves an unguarded identity window across punctuation.restore() (C2, should-fix), and _prepare_batch strands already-parked sidecars on RuntimeError/BaseException (C3, should-fix).)

1. [C1] `generate.py:1927` — blocker: Empty transcript from a hosted provider is now rejected as 'failed' after _commit_transcription removes .fail (line 1874) and clears the retry record via _clear_hosted_retry_record (line 1927), so every subsequent sweep re-sends and re-bills the episode forever with no cap. This also reverses the regression test removed from tests/test_asr_provider.py (438b41ee:493-524). Reproduced with FakeProvider(empty_episode=True): 3 sweeps returned ('failed', 'failed', 'failed'), sent 3 episode requests (excluding test clip), crash_record=False, fail=False. Keep an empty-transcript strike/pause or terminal record for hosted backends without shipping a 0-byte .srt or dropping parked sidecars.
2. [C2] `generate.py:1982` — should-fix: process() checks _video_identity_matches(video, identity) at line 1971 before calling _commit_transcription() at line 1982, without passing identity in. Inside _commit_transcription(), punctuation.restore() (line 1888, LLM HTTP calls) runs before write_words(..., video=video) (line 1910, re-stats at line 929) and common.write_pending(stem, video) (line 1926, re-stats video). Reproduced by replacing ep.mkv (1000B -> 9999B) inside punctuation.restore(): process() returned 'ok' and wrote words.json video_size=9999 and pending.json size=9999, binding the old transcript to the replacement video. Pass identity into _commit_transcription(), re-check before commit, and record the captured identity instead of re-statting.
3. [C3] `generate.py:2030` — should-fix: _prepare_batch() does not restore already-parked sidecars in ready when a later item raises RuntimeError (line 2019 restores only the failing item's stem) or BaseException (lines 2029-2031 only call td.cleanup()). Reproduced: ep0.mkv had a stale working .eng.dubtitles.srt parked and appended to ready; extract_wav on ep1.mkv raised RuntimeError; ep0 left srt_exists=False and srt.stale_exists=True. Restore all parked items in ready (and the current stem) on abnormal exit.
4. [C4] `generate.py:2599` — nit: In _batch_transcribe(), when an audiocpp model has neither transcribe_batch nor transcribe, the fallback restores parked sidecars and calls process(v) after _prepare_batch already extracted WAVs, extracting every WAV twice (reproduced with WMODEL=object(): ['ep0.mkv', 'ep1.mkv', 'ep0.mkv', 'ep1.mkv']). Also line 2820 narrowed use_batch from hasattr(WMODEL, 'transcribe_batch') to _asr_backend() in AUDIOCPP_BACKENDS.
5. [C5] `generate.py:2749` — nit: For a hosted provider, main() still calls asr_provider.create_provider() and _log_asr_sweep_estimate() before preflight even when every file in transcribe_todo is no-eng-dub (verified at lines 2747-2750 and probe). The model/test-clip load itself is deferred, so no audio is sent.
6. [C6] `generate.py:1948` — info: _video_identity_matches() uses size + abs(mtime_diff) < 1.0 (matching common._stamp_matches_file's accepted default at common.py:1070-1073) and skips the check when pre-extract stat returned None (probed: same-size sub-second replacement returned True; identity=None committed 'ok'). First-run zero-cue failure also leaves an empty words.json (state='unusable', next sweep still picks 'transcribe').
