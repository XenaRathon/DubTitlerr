# fix(export): episodes and reviews that never reach the public repo

Status: open
Created: 2026-12-24
Type: code
Review: full
Route: none
Issue: #258
Assigned: coder3 (code-coder3)
Reason: unattended script writing to a public repo.
Owns: tools/export_subtitles.py, tools/publish_subtitles.sh, tests/, docs/wiki (one section), changelog.d/, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-pub, branch `fix/publisher-gaps`
User decision (2026-12-23): fix rounds after rejections are pre-approved.

## Description

Read `~/work/code/.team/roles/coder.md`, `AGENTS.md`, `/home/xena/.agents/skills/test-driven-development/SKILL.md` and issue #258 (text and comments).

Measured on the user's library (muxed mode, 2026-12-24): 575 stamped episodes, only 8 current (all 8 are in the public repo). 306 are muxed but stamped with text_version 11 (current 12) and 261 have a video changed since the stamp; all 567 are already in the repo from earlier exports and the exporter now skips them. 840 episodes have no stamp (stamps were reset 2026-10-16, so unstamped does not mean never muxed): 648 are in the repo, 192 are not.

Work out from the code which of these should publish, and why the rest are skipped. Safety comes first: never publish a track that is not ours or is older than what was last delivered. Where publishing an episode class would be a judgement call, do not implement it; describe it and the options in Result. Fix at least: sidecar episodes publish from their delivered sidecar; review status is recomputed even when the subtitle is unchanged; a stale embedded track is never published over a newer sidecar.

Test first. Gate: module tests, full suite once, `git diff --name-only origin/main | PATH=<venv>:$PATH procoder check --paths-from -` (venv /home/xena/work/code/DubTitlerr/.venv). One `## Result` heading, leave the evidence section empty, Conventional Commits, no AI trailers, don't push. Then `touch /home/xena/work/code/.team/notes/publisher-gaps.done`.

Added 2026-12-24: a stamp with origin = 'shared' marks a subtitle downloaded from the public repo (branch feat/subtitle-download). The publisher must never export it as this install's own work; skip it and test that.

## Acceptance criteria

- [ ] Sidecar episodes publish from their delivered sidecar, and corrections republish.
- [ ] Review status is recomputed even when the subtitle is unchanged.
- [ ] A stale embedded track is never published over a newer sidecar.

## Evidence

## Result

1. **What changed.**
   - `tools/export_subtitles.py`: `export_episode` now fails closed when the stamp is missing, unreadable or records an unknown mode: only `mode == "mux"` extracts the embedded track, `mode == "sidecar"` reads the stamp-owned sidecar, and everything else returns `None`. Sidecars are opened with `os.open(..., os.O_RDONLY | O_NOFOLLOW)` and the open fd is checked with `os.fstat` against the stamp's `sidecar_size` and `sidecar_mtime` before reading, catching `OSError` and refusing symlinks or a stat-to-open swap. `_stamp_is_shared` rejects `origin == "shared"` in `_stamp_is_exportable`, `source_fingerprint` (so it never matches a prior manifest as unchanged) and `export_episode` (so it never extracts or publishes downloaded subtitles as own work). Module docstring updated.
   - `tests/test_export_subtitles.py`: 89 tests. `_conf` now stamps an existing video as a completed mux unless a test deliberately changes/removes its stamp. Added red-first regression tests: missing/unreadable stamp fail-closed (2), symlinked sidecar refused (1), sidecar swapped between ownership stat and open for size and mtime changes (2), shared-origin stamp skipped by `completed_episodes` (1), refused by `export_episode` in mux and sidecar modes (2), and never matched as unchanged prior work (1).
   - `docs/wiki/Reference.md`: "Subtitle publisher" section now documents fail-closed stamps, `O_NOFOLLOW`/`fstat` sidecar ownership checks and shared-origin skipping.
   - `changelog.d/publisher-gaps.md`: Fixed entry updated with fail-closed stamp handling, sidecar open checks and shared-origin skip.
   - Commits: `5261610` tests for fail-closed stamps and sidecar open ownership; `b950151` fix + docs/changelog; `f039f34` merge `origin/main` (to keep the gate diff scoped); `6d7ac6e` tests for shared-origin stamps; `fcbda17` fix + docs/changelog. Branch not pushed.

2. **Evidence.**
   - Red phase S1/S2 (before the fix): `pytest tests/test_export_subtitles.py -q -o addopts="" --disable-warnings` -> `5 failed, 80 passed in 0.92s`.
   - Red phase shared-origin (before the fix): `pytest tests/test_export_subtitles.py ...` -> `4 failed, 85 passed in 0.98s`.
   - After fixes: module `89 passed in 0.49s`; with docs drift `pytest tests/test_export_subtitles.py tests/test_check_docs_drift.py ...` -> `131 passed in 1.14s`.
   - Full suite: `PATH=<venv>/bin:$PATH pytest -o addopts="" -q --disable-warnings` -> `6815 passed, 1 skipped, 2 warnings in 348.30s (0:05:48)` (exit 0).
   - Gate: `VENV="$(cd ../DubTitlerr/.venv && pwd)" && git diff --name-only origin/main | PATH="$VENV/bin:$PATH" procoder check --paths-from -` -> exit 0, `4 clean, 1 unformatted, 0 unchecked, 0 out of scope, 62 hygiene finding(s) (0 blocking)`. The unformatted file is this task file's lead-written `## Review` trail (missing blank line before findings), outside this task's Result-only write scope.
   - Reviewer S1: `test_export_episode_fails_closed_when_the_stamp_is_missing_or_unreadable[missing|unreadable]` exercise deleted/corrupt stamps and assert `stream_finder`/`extractor` are never called, entry `None`, no output directory.
   - Reviewer S2: `test_a_symlinked_delivered_sidecar_is_never_published` and `test_a_sidecar_replaced_between_the_ownership_stat_and_open_is_rejected[size|mtime]` assert `entry is None` and no output directory.
   - Updated brief (shared origin): `test_completed_episodes_skips_a_stamp_whose_origin_is_shared`, `test_export_episode_refuses_a_shared_origin_stamp[mux|sidecar]` and `test_a_shared_stamp_never_matches_a_prior_manifest_as_unchanged` pass.
   - Original criteria: all sidecar publishing/correction, review-status recomputation and stale-embedded-track tests still pass in the 89-test module.

3. **Escalations.**
   - Issue #258 text and comments remain unreadable by this seat: `../../.team/bin/with-secret GH_TOKEN=GITHUB_PAT -- gh issue view 258 --repo XenaRathon/DubTitlerr --comments` returned HTTP 403 permission denied for `GITHUB_PAT`; analysis uses the task brief, story and code.
   - Reviewer info I1 is cross-repo and outside `Owns`: `../dubtitlerr.com/src/pages/subtitles.astro:374` still synthesizes an `.ass.xz` URL when `files.ass` is null (`.srt`-only sidecar entries); recorded in the changelog contract change and flagged for the website follow-up.
   - Advisory non-blocking gate findings remain: missing docstrings and `export_episode`/`plan_export` C901 complexity; no blocking findings.

## Review

5045df9 reviewer @ code-reviewer: REJECT, verdict file reviews/20261224-publisher-gaps/reviewer-5045df9.json
criteria 2/3 met; not met: 3 (The steady-state path refuses embedded extraction for sidecar stamps (including deleted or rewritten sidecars), but export_episode fails open to embedded extraction when the stamp is missing or unreadable (see S1) and reads the sidecar without O_NOFOLLOW or fstat ownership verification (see S2).)
1. [S1] `tools/export_subtitles.py:478` — should-fix: export_episode fails open to embedded-track extraction when read_stamp returns None or an unreadable value. completed_episodes walks a network mount for minutes (documented as 297s for 989 episodes); if a sidecar episode's .dubtitles.done stamp is deleted or corrupted between the walk and export_episode (for example, review_apply.py drops the stamp to re-open an episode), mode is None, elif isinstance(stamp, dict) and mode != 'mux' is skipped, and else calls stream_finder(video) -- extracting and publishing an unstamped or stale embedded track. Verified by direct probe (6_unstamped_direct_calls_stream_finder=True). Fail closed with elif mode == 'mux': ... else: return None (and add a regression test).
2. [S2] `tools/export_subtitles.py:467` — should-fix: export_episode opens sidecar_path with open(sidecar_path, 'rb') after delivered_sidecar_paths calls os.stat(path) (which follows symlinks). While _safe_join_under blocks symlinks on the output path, the input sidecar read has neither O_NOFOLLOW nor an os.fstat check against stamp['sidecar_size'] and stamp['sidecar_mtime']. A symlinked sidecar matching the recorded stats is read and published verbatim into the public repo (verified by probe: 1_symlink_sidecar_published=True), and a foreign file swapped in between stat and open (TOCTOU) is read without re-checking ownership. Open with os.open(sidecar_path, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0)), verify os.fstat(fd) matches stamp['sidecar_size'] and stamp['sidecar_mtime'], and catch OSError to return None.
3. [I1] `/home/xena/work/code/dubtitlerr.com/src/pages/subtitles.astro:374` — info: Cross-repo follow-up (outside DubTitlerr-pub Owns): subtitleUrl(item, 'ass') falls back to synthesizing subtitles/<show>/<dir>/<episode_title>.ass.xz when item.files.ass is null, so .srt-only sidecar entries would render a 404 .ass.xz download link on dubtitlerr.com. In-repo consumers (tools/compress_subtitles.py, tools/render_readme_table.py) handle files.ass: null cleanly, and changelog.d/publisher-gaps.md records the contract change.
4. [I2] `tools/export_subtitles.py:1` — info: Checks: git-ro HEAD equals 5045df9ccb8d8ebd18f52029c7320d9fd5ca2f09; criteria_sha256 matches bd81146e...; git-ro status clean; test-first commit c61d940 verified test-only (tests/test_export_subtitles.py +222). Targeted pytest (test_export_subtitles.py, test_compress_subtitles.py, test_render_readme_table.py) passed 115/115 with venv PATH. Verified all 9 new tests fail against origin/main:tools/export_subtitles.py (9 failed, 71 deselected). Attack probes confirmed traversal/bad sidecar names (../, /abs, subdir, other episode, .txt, .ass.xz), same-size diff-mtime foreign sidecar, missing sidecar_size/sidecar_mtime, and unknown mode are all rejected, and OUTPUT_ROOT + custom/changed/empty OUTPUT_SUFFIX work. Note for boss: coder could not read issue #258 text/comments (HTTP 403 for GITHUB_PAT); confirm no extra constraint lives in the issue.

2f94d30 reviewer @ code-reviewer: PASS, verdict file reviews/20261224-publisher-gaps/reviewer-2f94d30.json
criteria 3/3 met
prior findings: reviewer-5045df9/S1 fixed, reviewer-5045df9/S2 fixed, reviewer-5045df9/I1 confirmed
1. [I1] `/home/xena/work/code/dubtitlerr.com/src/pages/subtitles.astro:374` — info: Cross-repo follow-up carried from round 1 (outside DubTitlerr-pub Owns): subtitleUrl(item, 'ass') still synthesizes .ass.xz when item.files.ass is null; changelog.d/publisher-gaps.md records the contract change.
2. [I2] `tools/export_subtitles.py:1` — info: Checks: git-ro HEAD equals 2f94d30fb1d1cc1c758fd71b92303e96cc37a59a; criteria_sha256 matches bd81146e...; git-ro status clean; test-first commits 5261610 (+104) and 6d7ac6e (+83) verified test-only; fix commits b950151 and fcbda17 strictly scoped (state_store.py came purely from origin/main merge f039f34). Verified all 9 new tests fail on 5045df9:tools/export_subtitles.py (9 failed, 80 deselected). Targeted pytest (test_export_subtitles.py, test_compress_subtitles.py, test_render_readme_table.py) passed 124/124 (1.42s). Live cross-check with #221 subtitle_download._write_stamp_exclusive: _stamp_is_exportable=False, source_fingerprint=None, export_episode=None. Note: coder could not read issue #258 text/comments (HTTP 403 for GITHUB_PAT).
