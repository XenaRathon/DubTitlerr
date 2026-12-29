# fix(tools): delivery and recovery tools must not lose or strand files (#373 #388 #389 #399)

Status: closed 2026-12-29
Created: 2026-12-28
Type: code
Review: full
Route: none
Assigned: coder (dubtitlerr-coder5), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Reason: audit fixes wanted before 0.6.0.
Owns: mux.py, tools/ (not publish_subtitles.sh or export_subtitles.py), recover_dub_srt.py, recreate_srt.py, reclaim_orphans.py, review_requests.py, tests/, changelog.d/, docs/wiki/, this file (Result only)
Checkout: /home/xena/work/dubtitlerr/DubTitlerr-delivery (worktree, from origin/main)

## Description

Read the repo AGENTS.md first. Fix GitHub issues #373, #388, #389 and #399 on XenaRathon/DubTitlerr. The details are the matching rows of `/home/xena/work/dubtitlerr/.team/notes/audit-20261228.md` and the two checks beside it (`audit-verify-reviewer.md`, `audit-verify-critic.md`), which correct some rows. No existing video or subtitle is overwritten or removed without a backup or an explicit flag. Other open branches own `review_server.py`, `review_apply.py`, `repair.py`, `generate.py`, `glossary*.py` and `web/`: escalate in Result if a fix needs them. Tests first, invented names. Write everything under Result; leave the Evidence section empty and tick no boxes. Commit; if the commit hook times out leave it staged and say so, never --no-verify.

## Acceptance criteria

- [x] Each listed issue is fixed with a test that failed before.
- [x] Result says for each what changed and whether already processed episodes are affected; no version is bumped.
- [x] `procoder check` and the Python suite pass.

## Evidence

<!-- close-gate:begin sha256=d232620c0da7610a84f8fd8033e529533f3253da27750485d6960fbe3d3b1643 -->

Head: 687f9be7dcfe32cce5b16a84374f2bf0664d5783
Criteria sha256: 1551c5c4e6c95dca6e73f93c2eda09e880fee2ec135c130678107411f8d306a0

- reviewer: dubtitlerr-reviewer; review_sha 687f9be7dcfe32cce5b16a84374f2bf0664d5783; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261228-delivery-tools/reviewer-687f9be.json; findings: 0 blocker, 0 should-fix, 1 nit, 0 info
- critic: dubtitlerr-critic; review_sha 687f9be7dcfe32cce5b16a84374f2bf0664d5783; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261228-delivery-tools/critic-687f9be.json; findings: 0 blocker, 0 should-fix, 1 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52549114216/job/162586499850 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52549114216/job/162586500509 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52549114216/job/162586500396 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/162586830893                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52549125120/job/162586525189 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52549125120/job/162586524483 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52549125120/job/162586525362 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52549125120/job/162586525268 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52549125120/job/162586525298 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52549125120/job/162586525000 |

<!-- close-gate:end -->

## Result

All four issues are fixed with tests that fail on the base commit. The full Python suite exits 0 and `procoder check` reports 0 blocking. No version bumped, no box ticked.

### Changes and effect on processed episodes

- **#373** (`mux.py`, `tests/test_mux.py`): mux mode refuses (`refused`, `target-exists`) when `<stem>.mkv` is a different file from the source, before the delivery-state check and again just before the replace. Already processed episodes: not changed by this fix; an `.mkv` that was already overwritten is not restored. The `refused` stage is recorded on the stem both videos share.
- **#388** (`recreate_srt.py`, `tools/recover_dub_srt.py`, `tests/test_delivery_after_rebuild.py`): both tools write the `.srt` atomically, write the pending marker and drop the stamp; an older `.ass` or recorded sidecar is kept as `.bak`. Already processed episodes: files stranded by earlier runs stay stranded, because both tools skip an existing `.srt`. To requeue one, move that `.srt` aside and rerun the tool.
- **#389** (`tools/reclaim_orphans.py`, `tests/test_reclaim_orphans.py`): the recorded sidecar and delivered copy follow the rename, the stamp records the new name, and a refused run exits 1. Already processed episodes: a stamp the old tool already moved is no longer an orphan, so a rerun does not find it; a subtitle left under the old name needs a manual rename.
- **#399** (`review_requests.py`, `tests/test_review_requests.py`): a request file that is valid JSON but not an object moves to `failed/` and is logged in `failed/rejected.log`; the readers of the request folders tolerate it (tested). Already processed episodes: none affected.
- `changelog.d/delivery-tools.md`: one entry per issue.

### Verification

All commands ran with `PYTEST_XDIST_AUTO_NUM_WORKERS=6`, except two full-suite runs started before that instruction arrived (one finished, one I stopped).

- Red (criterion 1): the four changed test files, copied into a detached worktree of the base commit, fail for each of the four issues; the controls pass there.
- The `recreate_srt` tests fail on the base partly because `main()` did not exist. Checked separately: the base script leaves the episode `delivered` with no pending marker.
- Green (criteria 1 and 3): the four files pass; `python -m pytest -q` (in `.venv`) exits 0.
- Gate (criterion 3): `PATH="$PWD/.venv/bin:$PATH" procoder check`: exit 0, 0 blocking.

### Escalations

- `gh` returned HTTP 401, so the issue texts were not read. Worked from rows 21, 37, 38 and 48 of the audit and the two verification files.
- Outside `Owns:`: `common.find_video` resolves a stem to one video, so `ep.mp4` and `ep.mkv` still share stamp, marker and stage records.
- `procoder check` without `.venv/bin` on PATH reported `python tests: FAILED`; I did not read the cause.
- Seen in a full run, unverified whether it predates this branch: `tests/test_repair_transport_retry.py:267` raises `IndexError` in a server thread (a warning, not a failure).
