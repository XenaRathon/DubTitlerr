# fix: transcription must not lose a working subtitle or take the wrong transcript (#369 #368 #394)

Status: open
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

- [ ] Each listed issue is fixed with a test that failed before.
- [ ] Result says for each what changed and whether already processed episodes or existing glossaries are affected; no version is bumped.
- [ ] `procoder check` and the Python suite pass.

## Evidence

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
