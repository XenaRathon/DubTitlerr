# fix(export): episodes and reviews that never reach the public repo

Status: closed 2026-12-24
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

- [x] Sidecar episodes publish from their delivered sidecar, and corrections republish.
- [x] Review status is recomputed even when the subtitle is unchanged.
- [x] A stale embedded track is never published over a newer sidecar.

## Evidence

<!-- close-gate:begin sha256=fa25465e1f63163b3759f55bfceb534c07cbe46a25fb4a01aa4eb95788144e91 -->

Head: 54e9a03a56898f883e47174047ace003ed750baa
Criteria sha256: bd81146e2d860c7a369533ac1136a503d46e8dc63011aaed5fd8d352f9a91f14

- reviewer: code-reviewer; review_sha 52e623f26d9bfd9ef6a69bbd5f6d10e300a822dc; verdict PASS; file /home/xena/work/code/.team/reviews/20261224-publisher-gaps/reviewer-52e623f.json; findings: 0 blocker, 0 should-fix, 0 nit, 1 info
- critic: critic; review_sha 52e623f26d9bfd9ef6a69bbd5f6d10e300a822dc; verdict PASS; file /home/xena/work/code/.team/reviews/20261224-publisher-gaps/critic-52e623f.json; findings: 0 blocker, 0 should-fix, 0 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51648064199/job/159646877358 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51648064199/job/159646877659 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51648064199/job/159646876842 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/159647170604                         |
| docs-drift                      | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51648070470/job/159646890829 |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51648070392/job/159646890667 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51648070392/job/159646890180 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51648070392/job/159646890740 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51648070392/job/159646890570 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51648070392/job/159646890712 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51648070392/job/159646890563 |

<!-- close-gate:end -->

## Result

Outcome: the publisher now re-validates each episode's stamp at export time, refuses every stamp carrying an `origin` field (including any spelling/value, not just `origin: "shared"`), and keeps the three original acceptance criteria green: sidecar episodes publish from their stamp-owned delivered sidecar and corrections republish; review status is recomputed on unchanged episodes; a stale embedded track is never published over a newer sidecar.

1. **What changed.**
   - `tools/export_subtitles.py`: `export_episode` now calls `_stamp_is_exportable(stamp, video)` on its freshly read stamp, re-checking the video size/mtime match, both version tiers, the known delivery mode and absence of `origin` before selecting the source; a stamp that fails any check (or is missing/unreadable) returns `None` before extraction or sidecar publication. `_stamp_is_shared` now fails closed on `"origin" in stamp` for any origin value/spelling, blocking it in `completed_episodes`, `source_fingerprint` and `export_episode`. Sidecar path branch uses `if not paths`. Module docstring updated for any origin field and export-time revalidation.
   - `tests/test_export_subtitles.py`: 110 tests (was 89). Added export-time recheck tests for a video replaced after `completed_episodes` and for both version tiers, completed-walk version-tier tests for `text_version` and `transcribe_version` using `current - 1` (they fail if the gate is removed or off by one), stale `.ass.xz` removal when a delivered `.srt` publishes, unknown-extension sidecar refusal (`.vtt`), and 7 origin values each for `completed_episodes` and `export_episode` (`"Shared"`, `"shared "`, `["shared"]`, `"local"`, `""`, `0`, `None`).
   - `docs/wiki/Reference.md`: "Subtitle publisher" wording now says any stamp with an `origin` field is skipped and never exported as own work.
   - `changelog.d/publisher-gaps.md`: Fixed entry updated to any `origin` field and export-time stamp revalidation.
   - Commits: `42d6b89` tests first; `a8ccf1f` fix + docs/changelog; `d2dccc3` merge `origin/main` (to keep gate scope to this task); branch not pushed.

2. **Evidence.**
   - Red phase before implementation: `pytest tests/test_export_subtitles.py -q -o addopts="" --disable-warnings` -> `17 failed, 93 passed in 1.28s` (3 S1 export recheck failures: replaced video and two version tiers; 14 any-origin failures across completed_episodes and export_episode). The S2 completed-walk version tests and N2 stale-`.ass.xz`/`.vtt` tests pass on current code as regression guards and fail under the mutations described in the findings.
   - After fix: `pytest tests/test_export_subtitles.py -q -o addopts="" --disable-warnings` -> `110 passed in 0.85s`, exit 0.
   - Full suite after final merge: `PATH=<venv>/bin:$PATH pytest -o addopts="" -q --disable-warnings` -> `6860 passed, 1 skipped, 3 warnings in 360.94s (0:06:00)`, exit 0.
   - Gate: `VENV="$(cd ../DubTitlerr/.venv && pwd)" && git diff --name-only origin/main | PATH="$VENV/bin:$PATH" procoder check --paths-from -` -> exit 0, `4 clean, 1 unformatted, 0 unchecked, 0 out of scope, 69 hygiene finding(s) (0 blocking)`. The unformatted file is this task file's lead-written `## Review` trail missing a blank line before findings, outside the Result-only write scope.
   - Critic S1 verified by `test_export_episode_rechecks_the_video_match_after_the_completed_walk` and `test_export_episode_rechecks_either_version_tier[text_version-12|transcribe_version-4]`.
   - Critic S2 verified by `test_completed_episodes_excludes_a_stamp_behind_in_either_version_tier[text_version-12|transcribe_version-4]` (a removed gate or `< current - 1` admits the `current - 1` stamp and fails both) plus the export-time version tests.
   - Critic N1 verified by `test_completed_episodes_skips_any_stamp_with_an_origin_key[...]` and `test_export_episode_refuses_any_stamp_with_an_origin_key[...]` across all 7 values, and the existing shared-origin tests.
   - Critic N2 verified by `test_publishing_a_delivered_srt_removes_a_stale_published_ass_xz` and `test_a_delivered_sidecar_with_an_unknown_extension_is_refused`; `len(paths) != 1` simplified to `if not paths`.
   - Original criteria 1-3 remain verified by the 110-test module (sidecar publish/correction, review-status recompute and stale-embedded-track tests all pass).

3. **Escalations.**
   - Issue #258 text and comments remain unreadable by this seat: `../../.team/bin/with-secret GH_TOKEN=GITHUB_PAT -- gh issue view 258 --repo XenaRathon/DubTitlerr --comments` returned HTTP 403 permission denied for `GITHUB_PAT`; analysis uses the task brief, story and code.
   - Critic info I1 remains pre-existing/accepted and was not changed: a malformed stamp `mtime` (null or string) can raise `TypeError` in the version/video equality expression during a walk, matching `common.stamp_valid`; the size+mtime ownership model accepts a same-size sidecar with restored mtime.
   - Cross-repo info I1 from the prior review remains outside `Owns`: `../dubtitlerr.com/src/pages/subtitles.astro:374` still synthesizes an `.ass.xz` URL when `files.ass` is null.
   - Advisory non-blocking gate findings: missing docstrings and `export_episode`/`plan_export` C901 complexity; no blocking findings.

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

538c7c8 reviewer @ code-reviewer: PASS, verdict file reviews/20261224-publisher-gaps/reviewer-538c7c8.json
criteria 3/3 met

1. [I1] `/home/xena/work/code/dubtitlerr.com/src/pages/subtitles.astro:374` — info: Cross-repo follow-up carried from earlier rounds (outside DubTitlerr-pub Owns): subtitleUrl(item, 'ass') still synthesizes .ass.xz when item.files.ass is null; changelog.d/publisher-gaps.md records the contract change.
2. [I2] `tools/export_subtitles.py:201` — info: Checks: git-ro HEAD equals 538c7c8a78f84d2e2c28c52c309535a7b145d80f; criteria_sha256 matches bd81146e...; git-ro status clean; test-first commit 42d6b89 verified test-only (+167/-8); fix commit a8ccf1f strictly scoped. pytest tests/test_export_subtitles.py passed 110/110 (1.02s). Red-check on 2f94d30: 17 failed, 93 deselected. Mutants killed: drop_version_gate (2 failed), off_by_one_version (2 failed), drop_stale_xz_remove (1 failed), drop_ext_check (1 failed). Note: coder still could not read issue #258 text/comments (HTTP 403 for GITHUB_PAT).

538c7c8 reviewer @ code-reviewer: PASS, verdict file reviews/20261224-publisher-gaps/reviewer-538c7c8.json
criteria 3/3 met

1. [I1] `/home/xena/work/code/dubtitlerr.com/src/pages/subtitles.astro:374` — info: Cross-repo follow-up carried from earlier rounds (outside DubTitlerr-pub Owns): subtitleUrl(item, 'ass') still synthesizes .ass.xz when item.files.ass is null; changelog.d/publisher-gaps.md records the contract change.
2. [I2] `tools/export_subtitles.py:201` — info: Checks: git-ro HEAD equals 538c7c8a78f84d2e2c28c52c309535a7b145d80f; criteria_sha256 matches bd81146e...; git-ro status clean; test-first commit 42d6b89 verified test-only (+167/-8); fix commit a8ccf1f strictly scoped. pytest tests/test_export_subtitles.py passed 110/110 (1.02s). Red-check on 2f94d30: 17 failed, 93 deselected. Mutants killed: drop_version_gate (2 failed), off_by_one_version (2 failed), drop_stale_xz_remove (1 failed), drop_ext_check (1 failed). Note: coder still could not read issue #258 text/comments (HTTP 403 for GITHUB_PAT).

538c7c8 critic @ critic: PASS, verdict file reviews/20261224-publisher-gaps/critic-538c7c8.json
criteria 3/3 met
prior findings: critic-2f94d30/S1 fixed, critic-2f94d30/S2 fixed, critic-2f94d30/N1 fixed, critic-2f94d30/N2 fixed, critic-2f94d30/I1 confirmed, critic-2f94d30/I2 confirmed, reviewer-538c7c8/I1 confirmed, reviewer-538c7c8/I2 confirmed

1. [N1] `tools/export_subtitles.py:505` — nit: An export-time refusal for a replaced video or a stale version prints nothing; only the origin case logs. plan_export counts it as skipped, so the summary moves, but the operator cannot see which episode or why. One stderr line, like the other refusals in export_episode, would match the workspace's visible-defaults rule.
2. [I1] `` — info: Round-2 findings, verified by probe and mutant. S1 is fixed (above). S2 is fixed: the version gate is now tested (removing it fails 4, an off-by-one fails 4, dropping the transcribe tier fails 2, removing the video match fails 2). N1 is fixed: any origin key is refused in the walk and at export. Probes with origin 'Shared', 'shared ' and None were all refused, and the exact-'shared' mutant fails 14. Nothing in this repo's stamp writer (common.write_stamp) writes origin, so our own episodes are unaffected. N2 is fixed: the stale .ass.xz removal and the extension check are now tested (each mutant fails 1); `len(paths) != 1` was simplified to `not paths`. Manifest: an episode refused at export leaves its key unclaimed, and the prior entry is retained while its files exist (unchanged). I1 from round 2 (a null mtime crashes the walk) is pre-existing and still present. The site subtitleUrl follow-up (reviewer I1) is outside Owns and still open. Checks: git-ro HEAD = 538c7c8a78f84d2e2c28c52c309535a7b145d80f; criteria hash matches. The checkout has an uncommitted task-file change that is not mine; left alone. Probes in mktemp -d copies; nothing deleted. Full suite on a git-archive copy: 6860 passed, 1 skipped, 2 warnings in 348.65s.

52e623f reviewer @ code-reviewer: PASS, verdict file reviews/20261224-publisher-gaps/reviewer-52e623f.json
criteria 3/3 met

1. [I1] `tools/export_subtitles.py:1` — info: Checks: git-ro HEAD equals 52e623f26d9bfd9ef6a69bbd5f6d10e300a822dc; criteria_sha256 matches bd81146e...; git-ro status clean. git-ro diff --stat 538c7c8..52e623f touches only origin/main merge files (.procoder/todo/20261224-gemini-tag-list.md, asr_gemini.py, changelog.d/gemini-tag-list.md, tests/test_asr_gemini.py) and .procoder/todo/20261224-publisher-gaps.md (+16 review trail). pytest tests/test_export_subtitles.py: 110 passed in 1.18s. No code or task files edited; verdict-render not run per brief.

52e623f critic @ critic: PASS, verdict file reviews/20261224-publisher-gaps/critic-52e623f.json
criteria 3/3 met
prior findings: critic-538c7c8/N1 confirmed, critic-538c7c8/I1 confirmed

1. [I1] `` — info: Merge d60758a brings in only #266 (gemini tag list): asr_gemini.py, tests/test_asr_gemini.py, changelog.d/gemini-tag-list.md and its task file. 52e623f adds only the review trail to this task file. Nothing in tools/, common.py or deploy/ changed, and the publisher modules do not import asr_gemini. On a git-archive copy of 52e623f, the export, compress, README table, deploy publish unit and asr_gemini tests passed together (280 passed in 2.76s). Checks: git-ro HEAD = 52e623f26d9bfd9ef6a69bbd5f6d10e300a822dc; criteria hash matches. The 538c7c8 nit (silent export-time refusal) and the open follow-ups (a null-mtime stamp crashing the walk; site subtitleUrl, outside Owns) carry forward unchanged. Full suite not re-run: the merged code is #266's, which passed its own full suite.
