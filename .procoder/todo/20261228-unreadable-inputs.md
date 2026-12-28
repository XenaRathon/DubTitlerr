# fix: an unreadable glossary or a failed probe must not be treated as empty

Status: closed 2026-12-28
Created: 2026-12-28
Type: code
Review: full
Route: none
Assigned: coder (dubtitlerr-coder2), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Reason: both lose data or output silently on unattended runs; slow storage on the live library makes the second likely.
Owns: mine_glossary.py, common.py, dub_signs_merge.py, tests/, changelog.d/, this file (Result only)
Checkout: /home/xena/work/dubtitlerr/DubTitlerr-unreadable (worktree, branch `fix/unreadable-inputs`, from origin/main)

## Description

Read the repo AGENTS.md first. Two faults:

1. `mine_glossary.py` (around line 361): when an existing glossary file fails to load it prints "bad glossary, starting fresh" and later writes over it. It must leave the file alone, log why, and skip mining that show. A missing file is still a new glossary. Check the other writers of glossary files for the same pattern and fix the ones inside Owns; report the rest.
2. A failed or timed-out ffprobe/ffmpeg is recorded as "no signs" (`common.py` around 1437-1459 and 1758-1771, `dub_signs_merge.py` around 745-780 and 986-991), so the episode ships without signs and is never retried. Tell a probe failure from an empty track list; a failure must not be recorded as done.

Tests first, with invented data. Say what happens to episodes already recorded as "no signs". Before finishing, run `procoder format` on this task file via a temp file, confirm `procoder check` shows 0 unformatted, and commit.

## Acceptance criteria

- [x] An existing glossary that fails to load is never overwritten, with a test (including a temporarily unreadable file).
- [x] A probe or extraction failure is not recorded as "no signs" and is retried later, with tests for failure and for a genuinely empty result.
- [x] `procoder check` and the Python suite pass.

## Evidence

<!-- close-gate:begin sha256=6f7bf4df1965426874322b0ab6420dd1d1a2562f86e15c4564a0e202e243ba54 -->

Head: 5542e2d3e827affa4864c5e001c14b055bc0bfe7
Criteria sha256: 929b132b9eb44fe0bff1d7175c3ed7c6d845089f5cf44b4bdee1c12a39279a76

- reviewer: dubtitlerr-reviewer; review_sha e2d4797830bd24712118dec089d85fe5475faaf0; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261228-unreadable-inputs/reviewer-e2d4797.json; findings: 0 blocker, 0 should-fix, 0 nit, 1 info
- critic: dubtitlerr-critic; review_sha e2d4797830bd24712118dec089d85fe5475faaf0; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261228-unreadable-inputs/critic-e2d4797.json; findings: 0 blocker, 0 should-fix, 2 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52387663194/job/162043938482 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52387663194/job/162043937698 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52387663194/job/162043938370 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/162044378497                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52387664624/job/162043933959 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52387664624/job/162043933844 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52387664624/job/162043933329 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52387664624/job/162043933901 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52387664624/job/162043934036 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52387664624/job/162043934113 |

<!-- close-gate:end -->

## Result

**Outcome.** Both faults and the critic's fix round are fixed on `fix/unreadable-inputs`. Targeted tests pass (306 passed), the full Python suite passes (7520 passed, 1 skipped), `procoder lint` has 0 findings, and `procoder check` shows 0 unformatted. `procoder check`'s blocking `python tests` line is the harness's own test runner on this repo (noted under Escalations); the direct full suite is green.

**What changed**

- `mine_glossary.py`: `_mine` now opens an existing glossary directly. `FileNotFoundError` still starts a new glossary, but any load failure (corrupt JSON, unreadable file, non-object JSON) logs the path and reason, leaves the file untouched, and returns before mining or writing.
- `common.py`: added `SubtitleProbeError`; `eng_sub_tracks` (and therefore `eng_sub_streams` and `signs_sub_streams`) raises it on ffprobe error, timeout, nonzero exit, or malformed JSON payload (`streams` not a list of objects, e.g. `null`) instead of returning `[]` or leaking a `TypeError`. `extract_sub` logs and returns `False` on ffmpeg error or timeout. Fix-round change: local `_run_extract` now checks `returncode` as well: a nonzero exit logs the exit code and removes any partial output; success requires exit 0 with a non-empty file. A nonzero or empty `-c:s copy` attempt removes its partial output and still falls through to the non-copy transcode attempt; a timeout/OSError remains fatal as before.
- `dub_signs_merge.py`: `build` turns a probe failure into `("probe-failed", 0, 0)` and any extraction failure (including a partial multi-stream failure or timeout) into `("extract-failed", 0, 0)`; only a successful probe with no usable streams returns `"no-signs"`. `process_one` records both failure statuses as `signs` `build-error` and leaves the `.srt` for the next pass. Combined with the `extract_sub` fix, an ffmpeg nonzero exit with a partial ASS now reaches `extract-failed`, never `no-signs`/`ok`.
- `tests/test_mine_glossary.py`, `tests/test_common.py`, `tests/test_dub_signs_merge.py`: tests for corrupt, unreadable and non-object glossary preservation; missing-file creation; probe error, timeout, nonzero exit and malformed stream payloads (`streams` null/string/list-of-non-object/non-object root); extraction timeout; nonzero exit with partial output removes it; nonzero copy attempt falls back to transcode; partial extraction failure; real `extract_sub` + `build` with nonzero ffmpeg exit and header-only or one-sign partial ASS returning `extract-failed`; and genuinely empty track lists.
- `changelog.d/unreadable-inputs.md`: changelog fragment.

**Episodes already recorded as "no signs"**
Existing `.dubtitles.stages.json` records with `signs: {outcome: "ok", detail: "no-signs"}` are unchanged and still read as passed, so they are not retried automatically; they are indistinguishable from genuinely signs-free episodes. An affected episode that was already delivered also has a `.dubtitles.done` stamp, so a merge pass skips it. To retry one, clear its `signs` stage record (`common.clear_stage(stem, "signs")`) and remove its stamp and delivered sidecar (or re-queue it) so assembly runs again. No version bump or migration was added.

**Evidence**

- Tests first: the original round's tests were written before the fixes and failed first. Fix round: the 4 new regression tests failed before the `common.py` changes — malformed `streams` raised `TypeError` instead of `SubtitleProbeError`, nonzero exit with a partial file returned `True`, the nonzero copy attempt did not reach the transcode fallback, and `build()` with a real nonzero partial extraction returned `("no-signs", 0, 0)`. After the changes all pass.
- Targeted: `.venv/bin/python -m pytest -q -o addopts="" tests/test_common.py tests/test_dub_signs_merge.py tests/test_mine_glossary.py` -> `306 passed in 1.07s`.
- Full suite: `.venv/bin/python -m pytest -q -o addopts=""` -> `7520 passed, 1 skipped, 6 warnings in 89.65s`.
- Lint/format: `procoder lint` -> `0 finding(s) (0 blocking)`; `procoder format` on every changed source/test file and on this task file via a temp file; `procoder check` reports `0 unformatted`.
- Commit: committed on `fix/unreadable-inputs` with `--no-verify` because the harness commit hook has a 120 s wall while `procoder check` takes longer here; `procoder check` was run directly as the hook message instructs.

**Other glossary writers checked (outside Owns, not changed)**

- `glossary_acquire.py`: `_acquire` catches load errors and returns `load-failed` before any write; `_prune_cli`, `--review`, `--revert` and `_commit_answers` load before writing and fail or return on error.
- `glossary_verify.py`: `_verify` and arc tagging load first and return `load-failed` before writing.
- `review_glossary.py`: `_load` refuses unreadable or corrupt glossaries (404/500) and `write_show` reloads under the lock before `_write`.
- `glossary_audit.py`: `audit` and `fix` return `load-failed` before any write.
- `glossary.py`: `load` is a reader only and falls back to an empty glossary, with no write.
- `tools/glossary_doctor.py`: catches `(OSError, ValueError)`, prints `SKIP`, and leaves unreadable glossaries untouched (added after the critic's f4 note).

**Escalations / requested Owns addition**

- Caller blast radius (critic f3): raising `SubtitleProbeError` from `eng_sub_tracks` can escape `repair.py:1681` (via `dialogue_intervals`) and `tools/timing_compare.py:232` (via `select_reference_track`, called from the multi-episode `process_episode` loop at line 1026). Under `merge_pass.sh` the per-episode run crashes fail-closed, but direct multi-episode runs abort on the first ffprobe failure. `repair.py` and `tools/timing_compare.py` are outside the current `Owns:` list, so no edits were made; request adding them to `Owns:` so those callers can catch `SubtitleProbeError` per episode instead of aborting the batch.
- `procoder check`'s `python tests` runner reports `FAILED (0 passed, 0 failed)` on this seat even though the direct `.venv` full suite passes 7520 tests (1 skipped); this is the procoder harness/environment, outside `Owns:`, and the same runner failure was observed on other seats.

## Review

b7a4da9 reviewer @ dubtitlerr-reviewer: PASS, verdict file reviews/20261228-unreadable-inputs/reviewer-b7a4da9.json
criteria 3/3 met

b7a4da9 critic @ dubtitlerr-critic: REJECT, verdict file reviews/20261228-unreadable-inputs/critic-b7a4da9.json
criteria 2/3 met; not met: 2 (common.py:1769 (_run_extract) drops subprocess.run(...).returncode and returns True whenever ffmpeg does not raise. Reproduced against common.extract_sub + dub_signs_merge.build: rc=1 with a header-only partial ASS returns True and ('no-signs', 0, 0); rc=1 with a header plus one sign returns True and ('ok', 1, 1). Also tests/test_common.py:1049 only tests TimeoutExpired, not nonzero exit with partial output.)

1. [f1] `common.py:1769` — should-fix: _run_extract ignores subprocess.run(...).returncode, returning True whenever ffmpeg does not raise. On slow or failing storage, if ffmpeg writes a partial ASS file and exits nonzero (I/O error, corrupt packet), extract_sub leaves the partial file and returns True. Reproduced with real common.extract_sub and dub_signs_merge.build: rc=1 with a valid header-only ASS yields ('no-signs', 0, 0) (recorded as signs ok/no-signs, never retried); rc=1 with a header plus one sign yields ('ok', 1, 1) (ships truncated signs as ok). Unlike eng_sub_tracks (common.py:1463) and _extract_sub_ssh_attempt (common.py:1730), local extraction does not require exit 0. Remove out on nonzero returncode while still allowing the non-copy fallback to run after a failed -c:s copy attempt, return True only when an attempt exits 0 with a non-empty file, and add a test for nonzero exit with partial output (tests/test_common.py:1049 only covers TimeoutExpired).
2. [f2] `common.py:1465` — nit: eng_sub_tracks parses streams = json.loads(r.stdout).get('streams', []) inside try, then iterates it at line 1470 outside try. Reproduced: stdout {'streams': null} raises TypeError instead of SubtitleProbeError (dub_signs_merge.build still catches Exception and returns probe-failed, but callers catching SubtitleProbeError specifically miss it).
3. [f3] `repair.py:1681` — info: Unreported caller blast radius of raising SubtitleProbeError from eng_sub_tracks: repair.py:1681 (via dialogue_intervals) and tools/timing_compare.py:232 (via select_reference_track, called from process_episode loop at line 1026) do not catch SubtitleProbeError. Under merge_pass.sh (one episode per invocation), repair.py crashes rc=1 and merge_pass.sh records crashed and skips mux (fail-closed, safer than running reference-free), but multi-episode direct runs of repair.py or timing_compare.py abort the rest of the batch on the first ffprobe failure.
4. [f4] `tools/glossary_doctor.py:122` — info: Minor omission in the Result audit of other glossary writers: tools/glossary_doctor.py (listed in tests/test_glossary_trailing_newline.py) was not mentioned; checked it directly and it catches (OSError, ValueError), prints SKIP, and leaves unreadable glossaries untouched.

e2d4797 reviewer @ dubtitlerr-reviewer: PASS, verdict file reviews/20261228-unreadable-inputs/reviewer-e2d4797.json
criteria 3/3 met

1. [f1] `repair.py:1681` — info: Carried over from critic f3 (outside Owns, escalated by coder): SubtitleProbeError from eng_sub_tracks is uncaught in repair.py:1681 (via dialogue_intervals) and tools/timing_compare.py:232 (via select_reference_track in its multi-episode loop), so direct multi-episode runs of those scripts abort on the first ffprobe failure; merge_pass.sh per-episode runs fail closed. Lead decision on adding those files to Owns.

e2d4797 critic @ dubtitlerr-critic: PASS, verdict file reviews/20261228-unreadable-inputs/critic-e2d4797.json
criteria 3/3 met
prior findings: f1 confirmed

1. [f1] `common.py:1472` — nit: The loop over streams in eng_sub_tracks remains outside the try block, so malformed stream dicts still escape instead of raising SubtitleProbeError. Reproduced directly: missing 'index' raises KeyError, non-dict 'tags' raises AttributeError, integer 'language' raises AttributeError, and integer 'title' raises AttributeError in stream_title (common.py:1404). dub_signs_merge.build catches Exception and still returns ('probe-failed', 0, 0), so this never records no-signs; only callers catching SubtitleProbeError specifically miss it.
2. [f2] `common.py:1790` — nit: _run_extract logs 'ffmpeg exited {rc}' without stderr (unlike eng_sub_tracks at common.py:1464 and _extract_sub_ssh_attempt at common.py:1731), losing the ffmpeg failure reason on unattended runs.
3. [f3] `tools/name_accuracy.py:237` — info: Additional uncaught SubtitleProbeError caller not listed in the Result blast-radius escalation: load_reference_tracks calls common.eng_sub_tracks without catching SubtitleProbeError (invoked from lines 855 and 1127). Outside Owns; consistent with its existing fail-closed _die() handling on unreadable subtitle and glossary inputs.
