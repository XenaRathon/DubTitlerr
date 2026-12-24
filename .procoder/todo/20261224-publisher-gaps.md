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

## Acceptance criteria

- [ ] Sidecar episodes publish from their delivered sidecar, and corrections republish.
- [ ] Review status is recomputed even when the subtitle is unchanged.
- [ ] A stale embedded track is never published over a newer sidecar.

## Evidence

## Result

1. **What changed.**
   - `tools/export_subtitles.py`: eligibility and source selection now follow the stamp's recorded delivery mode instead of the publisher's own `OUTPUT_MODE` (the publish service does not set it). A `mux` stamp reads the video's embedded `Dubtitles` track as before; a `sidecar` stamp reads only the delivered sidecar that the stamp owns by recorded name, size and mtime. A delivered `.ass` is compressed and accompanied by the dialogue `.srt`; a delivered `.srt` is published as the `.srt` alone (`files.ass` null, stale `.ass.xz` removed). A missing/replaced/foreign sidecar publishes nothing and never falls back to an older embedded track. `source_fingerprint` now includes the recorded sidecar name/size/mtime so a corrected sidecar republishes. Review `status` is recomputed from the decision store even on the unchanged fast path; a status-only change rewrites the manifest and counts as `updated`. The module docstring describes the new source contract.
   - `tests/test_export_subtitles.py`: 80 tests total; added red-first coverage for sidecar eligibility across publisher modes, publishing a delivered `.ass` and `.srt` sidecar, never publishing a stale embedded track, never falling back when the delivered sidecar was deleted/rewritten, sidecar correction republishing, and review-status recomputation on an unchanged episode.
   - `docs/wiki/Reference.md`: one new "Subtitle publisher" section stating source selection, eligibility/skips and review-status recomputation.
   - `changelog.d/publisher-gaps.md`: Fixed entry plus Contract changes (`files.ass` null for `.srt`-only sidecar deliveries).
   - `tools/publish_subtitles.sh`: unchanged; it already passes the stamp-aware exporter the show, media root, manifest and decisions directory.
   - Commits: `c61d940` (tests first), `ec28a63` (fix + docs + changelog); branch not pushed.

2. **Evidence.**
   - Failing tests first: before implementation, `pytest tests/test_export_subtitles.py -q -o addopts="" --disable-warnings` -> `8 failed, 71 passed in 0.98s`.
   - After fix: `pytest tests/test_export_subtitles.py -q -o addopts="" --disable-warnings` -> `80 passed in 0.83s`; with docs drift, `pytest tests/test_export_subtitles.py tests/test_check_docs_drift.py ...` -> `122 passed in 0.85s`.
   - Full suite: `PATH=<venv>/bin:$PATH pytest -o addopts="" -q --disable-warnings` -> `6761 passed, 1 skipped, 2 warnings in 343.09s (0:05:43)` (exit 0).
   - Gate: `VENV="$(cd ../DubTitlerr/.venv && pwd)" && git diff --name-only origin/main | PATH="$VENV/bin:$PATH" procoder check --paths-from -` -> exit 0, `5 clean, 0 unformatted, 0 unchecked, 0 out of scope, 56 hygiene finding(s) (0 blocking)`.
   - Criterion "sidecar episodes publish from delivered sidecar, corrections republish": `test_export_episode_publishes_a_sidecar_episode_from_its_delivered_sidecar`, `test_export_episode_publishes_a_delivered_srt_sidecar_without_inventing_an_ass`, `test_a_sidecar_correction_republishes_the_episode`, `test_completed_episodes_accepts_a_sidecar_stamp_independently_of_the_publisher_mode`, and the mux-stamp-under-sidecar-env test pass.
   - Criterion "review status recomputed even when subtitle unchanged": `test_an_unchanged_episode_recomputes_review_status_without_re_extracting` passes (entry status `reviewed`, `updated=1`, extractor not called).
   - Criterion "stale embedded track never published over newer sidecar": `test_a_stale_embedded_track_is_never_published_over_a_newer_sidecar` and both `test_a_sidecar_stamp_whose_sidecar_is_not_ours_never_falls_back_to_the_embedded_track` cases pass.

3. **Result analysis of the measured library classes and escalations.**
   - **8 current stamped episodes (all already in the repo):** eligible on both build tiers and matching video. With an unchanged manifest source they stay `unchanged`/`rederived` (no churn); their review status is now recomputed, so a confirmed review updates the manifest entry. If a manifest entry or file is missing they publish from their stamp's recorded mode.
   - **306 muxed episodes stamped text_version 11 (current 12):** skipped as stale in the text tier; not re-extracted. Since all are already in the public repo, `plan_export` retains their existing manifest entries while their files exist. **Judgement call, not implemented:** options are (a) keep leaving superseded-text output out of new exports while retaining what is already published (implemented; safest, avoids presenting old text as current); (b) add an explicit opt-in flag to publish older-tier stamps when content hash differs; (c) backfill only missing repo entries in an operator-approved one-off. Recommend (a).
   - **261 episodes whose video changed since the stamp:** rejected because stamp size/mtime no longer describes the video; the embedded track may belong to the old video or a replaced one and cannot be proven current/ours. Existing repo entries are retained while files exist. Safety requires skipping; no automatic publication implemented.
   - **840 unstamped episodes (648 already in repo, 192 not):** the 648 are retained while their published files exist; the 192 are skipped because without a stamp there is no proof the track/sidecar is ours rather than a foreign file (Bazarr/user edit) or current. **Judgement call, not implemented:** options are (a) skip until re-delivered/stamped (implemented; safest); (b) an operator-approved legacy backfill that probes for a `Dubtitles`-titled track and writes/reconstructs a stamp before export; (c) an explicit allowlist/trust setting for known pre-reset episodes with manual review. Recommend (a) until a verified backfill exists.
   - **Issue #258 text and comments were not readable by this seat:** `../../.team/bin/with-secret GH_TOKEN=GITHUB_PAT -- gh issue view 258 --repo XenaRathon/DubTitlerr --comments` returned HTTP 403 permission denied for `GITHUB_PAT`. This analysis uses the task description, `.procoder/backlog/stories/20261224-publisher-sidecar-and-review-status.md`, and the code; the boss/user should supply the issue text if it adds constraints.
   - **Advisory non-blocking gate findings:** missing docstrings in existing/new test functions and `export_episode`/`plan_export` complexity C901 (>10). No blocking findings.

## Review

5045df9 reviewer @ code-reviewer: REJECT, verdict file reviews/20261224-publisher-gaps/reviewer-5045df9.json
criteria 2/3 met; not met: 3 (The steady-state path refuses embedded extraction for sidecar stamps (including deleted or rewritten sidecars), but export_episode fails open to embedded extraction when the stamp is missing or unreadable (see S1) and reads the sidecar without O_NOFOLLOW or fstat ownership verification (see S2).)
1. [S1] `tools/export_subtitles.py:478` — should-fix: export_episode fails open to embedded-track extraction when read_stamp returns None or an unreadable value. completed_episodes walks a network mount for minutes (documented as 297s for 989 episodes); if a sidecar episode's .dubtitles.done stamp is deleted or corrupted between the walk and export_episode (for example, review_apply.py drops the stamp to re-open an episode), mode is None, elif isinstance(stamp, dict) and mode != 'mux' is skipped, and else calls stream_finder(video) -- extracting and publishing an unstamped or stale embedded track. Verified by direct probe (6_unstamped_direct_calls_stream_finder=True). Fail closed with elif mode == 'mux': ... else: return None (and add a regression test).
2. [S2] `tools/export_subtitles.py:467` — should-fix: export_episode opens sidecar_path with open(sidecar_path, 'rb') after delivered_sidecar_paths calls os.stat(path) (which follows symlinks). While _safe_join_under blocks symlinks on the output path, the input sidecar read has neither O_NOFOLLOW nor an os.fstat check against stamp['sidecar_size'] and stamp['sidecar_mtime']. A symlinked sidecar matching the recorded stats is read and published verbatim into the public repo (verified by probe: 1_symlink_sidecar_published=True), and a foreign file swapped in between stat and open (TOCTOU) is read without re-checking ownership. Open with os.open(sidecar_path, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0)), verify os.fstat(fd) matches stamp['sidecar_size'] and stamp['sidecar_mtime'], and catch OSError to return None.
3. [I1] `/home/xena/work/code/dubtitlerr.com/src/pages/subtitles.astro:374` — info: Cross-repo follow-up (outside DubTitlerr-pub Owns): subtitleUrl(item, 'ass') falls back to synthesizing subtitles/<show>/<dir>/<episode_title>.ass.xz when item.files.ass is null, so .srt-only sidecar entries would render a 404 .ass.xz download link on dubtitlerr.com. In-repo consumers (tools/compress_subtitles.py, tools/render_readme_table.py) handle files.ass: null cleanly, and changelog.d/publisher-gaps.md records the contract change.
4. [I2] `tools/export_subtitles.py:1` — info: Checks: git-ro HEAD equals 5045df9ccb8d8ebd18f52029c7320d9fd5ca2f09; criteria_sha256 matches bd81146e...; git-ro status clean; test-first commit c61d940 verified test-only (tests/test_export_subtitles.py +222). Targeted pytest (test_export_subtitles.py, test_compress_subtitles.py, test_render_readme_table.py) passed 115/115 with venv PATH. Verified all 9 new tests fail against origin/main:tools/export_subtitles.py (9 failed, 71 deselected). Attack probes confirmed traversal/bad sidecar names (../, /abs, subdir, other episode, .txt, .ass.xz), same-size diff-mtime foreign sidecar, missing sidecar_size/sidecar_mtime, and unknown mode are all rejected, and OUTPUT_ROOT + custom/changed/empty OUTPUT_SUFFIX work. Note for boss: coder could not read issue #258 text/comments (HTTP 403 for GITHUB_PAT); confirm no extra constraint lives in the issue.
