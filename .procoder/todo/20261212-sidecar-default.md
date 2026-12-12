# feat(output): subtitles are delivered as a sidecar by default; mux is opt-in with a backup

Status: closed 2026-12-12
Created: 2026-12-12
Type: code
Assigned: coder@claude sonnet (code-coder3)
Reason: built season ranges on the same files (common.py, merge_pass.sh); Claude coder, DeepSeek near its monthly cap.
Owns: mux.py, common.py (stamp, TEXT_VERSION, sidecar helpers only), merge_pass.sh, generate.py (sidecar re-park only), dub_signs_merge.py (empty-signs return and dialogue font only), settings_registry.py (OUTPUT_MODE, OUTPUT_SUFFIX, KEEP_LANGS, REVIEW_GATE_SHOWS rows only), review_status.py and decisions.py (stamp readers only), tests/test_mux.py, tests/test_dub_signs_merge.py, tests/test_merge_pass.py, tests/test_settings_registry.py, tests/test_settings_registry_scan.py, tests/test_review_status.py, tests/test_reopen_for_signs.py, tests/test_migrate_write_v1_stamps.py, conftest.py (output-mode fixture), tests/test_common.py (TEXT_VERSION pin), gen_loop.sh (OUTPUT_MODE check only), generate.py (text-build marker, round 2), tests/test_sidecar_output.py (new), tests/test_mux_backup.py (new), tests/test_merge_pass_app_dir.py (new), .procoder/todo/20261212-sidecar-default.md (Result only)
Checkout: /home/xena/work/code/DubTitlerr-sidecar, branch `feat/sidecar-default`, from feat/season-ranges 7318697 (PR #69, reviewed and closed, waiting only on a flaky CI test; it merges into main as-is)
Design brief (read it first, all of it): /home/xena/work/code/.team/master-prompt/dubtitlerr/saxxy.md, parts 1-3. Its line numbers are at 98ad3d5; re-locate them at 7318697. Its questions 1-4 are answered below.

## Description

Today DubTitlerr always muxes (rewrites the video with the new subtitle track embedded) and keeps only English, Dutch and undetermined subtitle tracks. Users lose tracks, and a rewrite of a large video is slow and risky. 0.4.0 makes the safe path the default: write the subtitle as a file beside the video (a sidecar), and make mux a setting a user opts into, with a backup of the original video.

Build it from saxxy.md §1c, steps 1-5. Step 6 there ("muxed episodes stay muxed") is replaced by item 4 below. Make one commit per numbered item where you can, so partial work stays usable. Decisions:

1. **Source of the code.** Write it fresh in this branch. Closed PR #65 (`git fetch origin refs/pull/65/head`) and the SaxxyToo fork (`https://github.com/SaxxyToo/DubTitlerr`, GPL-3.0) are reference designs you may read and port ideas from. Where you port a fork commit's logic, name it in the commit body ("Ported from SaxxyToo/DubTitlerr fd2b980"). For a commit that ports a person's code, add a `Co-authored-by:` trailer for that person (SaxxyToo for fork commits, shashikiran797 for PR #67), with the name and email from their original commit (`git log --format='%an <%ae>'`). The gate blocks only AI-attribution trailers.
2. **`OUTPUT_MODE`** = `sidecar` (default) or `mux`. Any other value is fatal before any stage runs, in both `merge_pass.sh` and the Python that reads it. No fallback.
3. **`OUTPUT_SUFFIX`**, default `.eng.dubtitles` for now. Keep the default in one constant: homelab is testing which name Plex and Jellyfin pick up, and the lead changes it after. Validate it with `[.A-Za-z0-9_-]{0,64}`. The extension follows the artifact (`.ass` when signs merged, else `.srt`).
4. **Switching mode re-delivers** (user decision, question 1 = fork semantics). The stamp records `"mode"`. A stamp without one reads as `mux`. A stamp whose mode differs from the current `OUTPUT_MODE` doesn't count as done, so the episode is delivered again in the new mode. In Result, write the upgrade note for an existing muxed library, from the code, not guessed: whether re-delivery reruns repair, signs and the LLM per episode (mux deletes the artifacts after stamping); whether the user ends up with both the embedded track and a new sidecar; and whether extracting the embedded track would be a cheaper re-delivery. Don't build extraction; report it.
5. **Must-have fork fixes:** `fd2b980` (a delivered sidecar is never re-assembled), `c2ae25f` (a foreign subtitle file at the destination is moved to `<dest>.bak`, never overwritten) and `8588d94` (a signs track that keeps zero sign events returns `no-signs` and keeps the `.srt`). `8588d94` changes output, so **bump `TEXT_VERSION`** (user decision, question 4).
6. **Replaced video:** a sidecar whose video was replaced is re-parked and regenerated, never re-assembled against the new file (saxxy.md §1b, "Two traps").
7. **Stamp-version trap** (fork `0ac5f0b`; question 2): an episode built under an older `TEXT_VERSION` must never be stamped as current. Pick PR #65's merge-pass refusal or the fork's text-build marker. Pick the one with less code. Show a test that fails without it.
8. **Mux backup** (saxxy.md §2): hardlink `<dir>/.<basename>.dubtitlerr-orig` right before the final replace; a copy if linking fails and there's room for it; otherwise refuse the mux, with stage `refused`/`backup-failed`, and leave the original untouched. Each merge pass prunes backups older than 14 days under its roots, one log line each. Sidecar mode never makes a backup.
9. **`KEEP_LANGS`** default becomes `eng,en,und,` (Dutch out), in both `mux.py` and `settings_registry.py`.
10. **`REVIEW_GATE_SHOWS`** help text says what it actually does (saxxy.md §1a row).
11. **Fonts:** in sidecar mode, dialogue keeps only safe-set fonts (PR #65's `dub_signs_merge.py` change), since a sidecar `.ass` can't use fonts attached to the MKV.
12. **#39 (`APP_DIR`):** PR #67's hunk and its 2 tests: `APP` defaults to the script's own folder, and a missing `repair.py`, `dub_signs_merge.py` or `mux.py` is fatal before any stage (saxxy.md §3).

Out of scope: `MUX_KEEP_ALL_SUBS`, the fork's publish gate (`60ab8fd`), force re-run, the state DB, run status (task 4), README, wiki and CHANGELOG (release docs pass; put the upgrade note in Result instead), and everything not in Owns.

### House rules

- **Checkout:** the git worktree named in the task, created by the lead from `origin/main` at the commit named there, with `.venv` and `web/node_modules` linked. Commit only on that branch; never push, rebase or switch branches.
- **Commits:** Conventional Commit messages (`feat(...)`, `fix(...)`, `chore(...)`, `docs(...)`, `test(...)`). No AI-attribution trailer (`Co-Authored-By: Claude` and the like): the repo's procoder gate blocks them. Human co-author trailers for ported code are fine (Description item 1).
- **Task file:** write only under `## Result`. Leave the criteria boxes and the close-time section to the lead.
- **Gate before Result:** `procoder check` on your changed files reports 0 BLOCKING; `python -m pytest -q` passes with the worktree's `.venv/bin` first on PATH. Paste each command and its outcome.
- **Bug fixes** land with a test that fails without the fix (show the failing run).
- **Visible defaults:** when code falls back to a default, it logs or reports that it did.
- **No locking:** AGENTS.md:12 says nothing locks across workers. Don't add flock, fcntl or O_EXCL; use rename atomicity and tmp+replace.
- **Public repo:** write nothing private in the task file (no secrets, host credentials or personal data).
- **Outside Owns:** anything you notice outside `Owns:` goes in Result as an escalation; don't fix it.

### Lead addendum (round 2, 2026-12-12)

Escalations 1-3 and 7 settled by the lead:

- **E1:** close item 7 fully. Add the fork's text-build marker (written where the text stage writes its outputs in `generate.py`, read by `write_stamp`), so an episode built under an older TEXT_VERSION and never stamped is not stamped current. Keep the merge-pass refusal too only if the marker doesn't already cover its case; otherwise remove it, and say which in Result. Test that fails without it.
- **E2:** `gen_loop.sh` is fatal on a bad `OUTPUT_MODE` before any work, like `merge_pass.sh` (now in Owns).
- **E3:** `conftest.py` and `tests/test_common.py` are now in Owns; the autouse mux fixture is fine.
- **E4:** keep one slot per video, as built.
- **E7:** the SC1091 suppression is fine.
  Don't build extraction (upgrade note item 5); that's a separate decision.

## Acceptance criteria

- [x] With no settings, a merge pass writes `<video stem>.eng.dubtitles.srt` (or `.ass`) beside the video, never opens or rewrites the video, and stamps `"mode": "sidecar"`; a second pass does nothing for that episode (tests drive the real `merge_pass.sh` with stub tools).
- [x] `OUTPUT_MODE=mux` muxes as before and leaves `.<basename>.dubtitlerr-orig` with the original bytes; link failure falls back to a copy or refuses; backups older than 14 days are pruned; an unknown `OUTPUT_MODE` or a bad `OUTPUT_SUFFIX` is fatal before any stage (tests).
- [x] A mode switch re-delivers; a stamp without a mode reads as mux; a foreign file at the destination becomes `.bak`; a zero-event signs track keeps the `.srt`; a replaced video re-parks; an older-`TEXT_VERSION` build is never stamped current; `TEXT_VERSION` is bumped (tests, each fix shown failing without it).
- [x] `KEEP_LANGS` default has no Dutch in both places; the `REVIEW_GATE_SHOWS` text is fixed; a wrong `APP_DIR` is fatal and no `APP_DIR` uses the script's folder (tests).
- [x] Gate and suite pass (paste outputs); `git diff --stat origin/main...HEAD` lists only Owns files; Result has the upgrade note for an existing muxed library.

## Evidence

<!-- close-gate:begin sha256=aca04c19937aeb1b03b6edbb9c43beaa3bfd9f2a074fad9c4a0c05c8ac61aece -->

Head: 5ca1e608824bbff0c6f869762daea88087feee1b
Criteria sha256: 6d299979cddf9be0245e6e5fece4b14cfedbc3c5b961f7b4067a53aaf7d7fae0

- reviewer: code-coder2; review_sha e439d1c86c9d2652be87e0b48fe432848f6c7407; verdict PASS; file /home/xena/work/code/.team/reviews/20261212-sidecar-default/reviewer-e439d1c.json; findings: 0 blocker, 0 should-fix, 1 nit, 0 info
- critic: critic; review_sha f14c7fa591d1927f996d75ffe98bab28a133c653; verdict PASS; file /home/xena/work/code/.team/reviews/20261212-sidecar-default/critic-f14c7fa.json; findings: 0 blocker, 0 should-fix, 3 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check       | Conclusion | URL                                                                                |
| ----------- | ---------- | ---------------------------------------------------------------------------------- |
| lint        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49040837450/job/150846592519 |
| osv-scan    | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49040837450/job/150846592494 |
| review-ui   | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49040837450/job/150846592221 |
| test (3.11) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49040837450/job/150846592501 |
| test (3.13) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49040837450/job/150846592423 |

<!-- close-gate:end -->

## Result

**Outcome:** all 12 items are done, one commit each, on `feat/sidecar-default`. The gate reports 0 blocking and the full suite passes (5004 tests). Items 7 and 6 share one mechanism, so they share a commit. One case of item 7 stays open (escalation 1). Criteria boxes are left for the lead.

### What changed

| Item                | Commit  | Files, one line each                                                                                                                                                                                                                                           |
| ------------------- | ------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 2 `OUTPUT_MODE`     | 956d92b | `common.py` `output_mode()`/`sidecar_target()`; `mux.py` `deliver_sidecar()`, fatal on a bad mode in `main()`; `merge_pass.sh` fatal `case` before any stage; `settings_registry.py` row; `tests/test_sidecar_output.py` (new)                                 |
| 3 `OUTPUT_SUFFIX`   | b04fc80 | `common.py` `DEFAULT_OUTPUT_SUFFIX` (one constant) and `[.A-Za-z0-9_-]{0,64}` check; `merge_pass.sh` POSIX `case` + length check; registry row; tests                                                                                                          |
| 4 mode in the stamp | 6a317d3 | `common.py` `stamp_mode()`, mode check in `stale_tiers`; `review_status.py` shows the other mode as stale; `conftest.py` starts old suites in mux mode; tests                                                                                                  |
| 5a `fd2b980`        | c19db9e | `common.delivery_state()`; `merge_pass.sh` skips delivered stems (and a stem it cannot check)                                                                                                                                                                  |
| 5b `c2ae25f`        | f512cbb | `mux.py` `_keep_foreign_subtitle()`: `os.replace(dest, dest+".bak")`, "ours" = sidecar stamp with matching size+mtime                                                                                                                                          |
| 5c `8588d94` + bump | a16a2e3 | `dub_signs_merge.py` `if not kept: return "no-signs", 0, 0`; `common.py` `TEXT_VERSION` 11 → 12 with a v12 history entry                                                                                                                                       |
| 6 + 7               | 3964afc | `common.superseded_stamp()`, `delivery_state()` "awaiting-regeneration"; `mux.process` and `merge_pass.sh` refuse it; `generate.py` parks leftovers of a replaced video and re-parks the old `.ass` in the text replay (`park_stale_sidecars(stem, suffixes)`) |
| 8 backup            | b341a73 | `mux.py` `make_backup()` (link, else copy if `has_room`, else `refused`/`backup-failed`), `prune_backups()`, `--prune-backups`; `merge_pass.sh` prunes first; `tests/test_mux_backup.py` (new)                                                                 |
| 9, 10               | 030fb55 | `KEEP_LANGS` default `eng,en,und,` in `mux.py` and the registry; `REVIEW_GATE_SHOWS` help                                                                                                                                                                      |
| 11 fonts            | 6605ab1 | `dub_signs_merge.resolve_dialogue_font`: sidecar mode skips the attachment check                                                                                                                                                                               |
| 12 #39              | 9e5399c | `merge_pass.sh` `APP` default and 3-script check; `tests/test_merge_pass_app_dir.py` (PR #67's 2 tests)                                                                                                                                                        |
| gate                | 1956900 | `ruff format` on `common.py` and `tests/test_settings_registry.py`; a `# shellcheck source=/dev/null` for the run-time `lib.sh`                                                                                                                                |

Ported code is credited in its commit body and trailer: fork `fd2b980`, `c2ae25f`, `8588d94`, `0ac5f0b` (design) and `26ba24a` (delivery step) with the SaxxyToo trailer; PR #67 `3af34f0` with the `shashikiran797` author's trailer (name and email from `git log up/pr/67`). No AI-attribution trailer anywhere.

### Evidence

All commands from `/home/xena/work/code/DubTitlerr-sidecar`, `.venv/bin` first on PATH.

- **Suite:** `python -m pytest -p no:cacheprovider -o addopts="" -q` → `5004 passed in 220.88s`, rc=0.
- **Gate:** `procoder check --paths-from <git diff --name-only 7318697...HEAD>` → `procoder gate: 12 clean, 5 unformatted, 0 unchecked, 0 out of scope, 274 hygiene finding(s) (0 blocking)`. The 5 unformatted files (`dub_signs_merge.py`, `mux.py`, `review_status.py`, `tests/test_dub_signs_merge.py`, `tests/test_mux.py`) were already unformatted at 7318697 (`ruff format --check` on the base blobs); I did not reformat them, to keep the diff reviewable. The 274 are the usual C901 / complexity infos.
- **Default sidecar, real `merge_pass.sh`, stub repair/signs, real `mux.py`:** `tests/test_sidecar_output.py::test_with_no_settings_a_pass_delivers_a_sidecar_beside_an_untouched_video` (video sha256 and mtime unchanged, `.eng.dubtitles.srt` beside it, stamp `"mode": "sidecar"`), `::test_a_second_pass_runs_no_stage_for_a_delivered_episode`, `::test_a_delivered_ass_is_not_assembled_again_either`. `::test_sidecar_delivery_never_opens_the_video_and_stamps_the_mode` also makes `subprocess.run` raise.
- **Mux backup:** `tests/test_mux_backup.py` (14 tests): same inode and bytes after a mux; mp4 original; one slot; link failure → copy; link failure + no room → `refused`/`backup-failed`, original byte-identical, no stamp, no `.muxtmp`; failed copy leaves no partial backup; sidecar mode makes none; prune keeps ≤14 days and removes older with one `pruned backup` line each, through the real `merge_pass.sh` with a faked clock.
- **Fatal config:** `test_an_unknown_output_mode_stops_the_pass_before_any_stage`, `test_a_bad_output_suffix_stops_the_pass_before_any_stage` (7 bad values incl. 65 chars, `é`, `x/y`), `test_mux_main_is_fatal_on_a_bad_mode_before_any_episode`; valid values incl. `""` and 64 chars accepted.
- **Each fix shown failing without it** (code reverted, tests kept):
  - 5a `fd2b980`: reverting the `merge_pass.sh` skip → 3 failed (`test_a_second_pass_runs_no_stage_for_a_delivered_episode`, `test_dropping_the_stamp_reopens_a_delivered_episode_exactly_once`, `test_a_check_that_cannot_run_skips_the_stem_instead_of_assembling_blind`).
  - 5b `c2ae25f`: `_keep_foreign_subtitle` stubbed out → 3 failed (`test_a_foreign_subtitle_at_the_destination_is_moved_to_bak`, `test_the_bak_slot_is_replaced_only_by_the_next_foreign_file`, `test_a_foreign_file_that_cannot_be_kept_blocks_the_delivery`).
  - 5c `8588d94`: reverting `dub_signs_merge.py` → 2 failed (`test_a_loaded_track_with_no_kept_signs_builds_no_ass`, `test_process_one_keeps_the_srt_when_the_track_had_no_kept_signs`). `TEXT_VERSION` is pinned by `tests/test_common.py::test_adoption_constants_do_not_retranscribe_the_library` (== 12, `TRANSCRIBE_VERSION` still 4).
  - 4, 6, 7: before the code, 6 of the new tests failed (replaced video ×3, older-version stamp, the `.ass` rule, generate re-park ×2) and now pass. The item 7 test is `test_an_episode_built_under_an_older_text_version_is_never_stamped_current`; items 4: `test_a_stamp_counts_as_done_only_in_the_mode_that_wrote_it`, `test_a_stamp_without_a_mode_reads_as_mux`.
  - 8: `make_backup` stubbed to a no-op → 6 failed in `tests/test_mux_backup.py`.
  - 9, 10: reverting `mux.py` + registry → `test_keep_langs_default_drops_dutch_in_the_registry_and_in_mux` and `test_review_gate_shows_help_says_it_holds_unreviewed_repairs_not_every_episode` fail.
  - 11: reverting `dub_signs_merge.py` → `test_sidecar_mode_ignores_an_attached_font_the_sidecar_cannot_carry` and `test_sidecar_mode_does_not_even_look_at_the_attachments` fail; `test_mux_mode_still_keeps_an_attached_font` guards mux.
  - 12: restoring the old `merge_pass.sh` → both `tests/test_merge_pass_app_dir.py` tests fail (`WARNING: backup pruning failed (rc=2)`, `skip mux: repair failed (crashed)`).
- **Diff scope:** `git diff --stat origin/main...HEAD` also lists the season-ranges work (`review_requests.py`, `web/…`, `tests/test_season_regex.py`, its task file), because this branch was cut from `feat/season-ranges` (7318697). Against that base, `git diff --stat 7318697...HEAD` lists 17 files, all in Owns except `conftest.py` and `tests/test_common.py` (escalation 3).

### Upgrade note: an existing muxed library moving to 0.4.0 (from the code)

1. **Easiest path: set `OUTPUT_MODE=mux` before upgrading.** A stamp with no `mode` reads as mux (`common.stamp_mode`), so nothing is stale and nothing re-delivers (`test_a_legacy_mux_stamp_is_not_done_in_the_default_sidecar_mode`). The only change is the new backup file beside each newly muxed video.
2. **With the new default (sidecar), every stamped episode becomes text-stale**, because its recorded mode (absent = mux) differs from the current one. `TEXT_VERSION` 12 makes them stale anyway. The video file is never touched.
3. **Does re-delivery rerun repair, signs and the LLM? Yes, all three, per episode.** Mux deletes `.eng.dubtitles.ass`, `.srt` and `.ass.part` after stamping (`mux.process`, the cleanup loop). `delivery_state` then reads the stamp as "awaiting-regeneration", so `merge_pass.sh` skips it until `generate.py` writes a fresh `.srt`. After that, `merge_pass.sh` runs `repair.py` (an Ollama call per low-confidence card; a card a human has ruled on is applied from the verdict store without a call; I found no per-card result cache in `repair.py`), then `dub_signs_merge.py` (one ffprobe/ffmpeg extraction per episode), then delivery.
   - **GPU:** the text tier replays from `words.json` (`process_text`: no GPU, no punctuation LLM). Mux does not delete `words.json`. An episode without a usable `words.json` goes to the transcribe queue instead (`_tier_for_file`), which costs GPU time. The only count in the repo is the v10-era note in `common.py` ("only 366 of those stamps carry a words.json" out of 860), so for a library that old, more than half would need the decoder. **Unverified for the live library**: count `*.dubtitles.words.json` before upgrading.
4. **Both the embedded track and a new sidecar? Yes.** Sidecar mode never opens the video, so the old embedded "Dubtitles" track stays in every already-muxed file, and the new `.eng.dubtitles.srt/.ass` appears beside it. A player can list both (the embedded one has the older text). Removing the embedded track would need a mux, which is the thing sidecar mode avoids; nothing here does it.
5. **Would extracting the embedded track be a cheaper re-delivery? Yes, clearly, and it avoids the version trap.** It would need no `words.json`, no GPU, no repair/LLM, and no signs run: one ffmpeg `-map 0:s` per file, written as the sidecar (`.ass` when the track is ASS). Stamp it with the versions already in the stamp and only flip `"mode"`, so a later `TEXT_VERSION` bump still re-derives it. Cost: it delivers the already-shipped text (with the old `KEEP_LANGS`/font choices), and a mux track carries fonts the sidecar cannot. Not built, as instructed; I'd build it as the migration path, then let normal version bumps do the re-derivation.
6. **Switching back (sidecar → mux)** works the same way in reverse: the stamp's mode differs, so the episode waits for generate's text replay, then muxes with a backup. With a custom `OUTPUT_SUFFIX`, the old sidecar file is left beside the muxed video (nothing deletes it).

### Escalations

1. **Item 7 is only partly closed.** I used the merge-pass refusal (PR #65 style), not the fork's text-build marker, because the marker is written by the text stage in `generate.py` (outside Owns). It stops a stale stamp's leftover subtitle from being re-stamped current. It cannot see an episode that was never stamped and whose artifacts were built under an older `TEXT_VERSION` (generated before the upgrade, delivered after). That one still gets stamped 12. Closing it takes the marker (`write_conf` side + `write_stamp` reading it), about 15 lines in `generate.py`/`common.py`; the lead decides whether to widen Owns.
2. **`gen_loop.sh` is outside Owns**, so a bad `OUTPUT_MODE` is not fatal in the generate loop: `common.current_output_mode()` warns once and skips the mode check (generate never delivers). The merge pass and `mux.py` are fatal as required.
3. **Two files outside the Owns list had to change:** `conftest.py` (an autouse fixture starts every test in mux mode, since sidecar is now the default and many old suites hand-build mode-less stamps) and `tests/test_common.py` (the `TEXT_VERSION == 11` pin, which its own docstring says to update on a bump). Say if you want the first narrowed to per-file fixtures.
4. **Judgement call, backup slot (brief §2):** a re-mux replaces the backup, so re-muxing an already-muxed file overwrites the true original bytes with the previously muxed file. I followed the brief ("one slot per video") and tested it (`test_a_remux_replaces_the_backup_so_there_is_one_slot_per_video`). Keeping the first backup instead is a 3-line change if you prefer it.
5. **`docs/wiki/Reference.md:341` still lists the old `KEEP_LANGS` default** and the docs don't mention sidecar/mux; docs are out of scope here.
6. **Cost of the delivered-stem check (unverified):** `merge_pass.sh` starts one `python3` per stem that has a subtitle beside it, every pass (at the default suffix every delivered episode keeps its file). I did not measure it on a large library; if it matters it can be batched into one call.
7. **Lint:** the gate flagged SC1091 on the pre-existing `. "$APP/shell/lib.sh"` (blocking, and it raised an `ask`). I added `# shellcheck source=/dev/null` because the path is only known at run time; this is a judgement call on a possible false positive. The 5 pre-existing unformatted files are left as they were.

### Round 2

Lead addendum E1, E2, E3 and E7 done; E4 (one slot per video) kept as built. No extraction built.

**What changed**

| Item                   | Commit  | Files                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| ---------------------- | ------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| E2 `gen_loop.sh` fatal | 793be9c | `gen_loop.sh`: `check_output_mode`, called at the end of `apply_runtime_env`, so after the stored settings for every sweep, show and request, before the work they govern. Prints `FATAL: gen_loop: configuration error — OUTPUT_MODE=…` and exits 1.                                                                                                                                                                                                                                                 |
| E1 text-build marker   | f07c369 | `generate.py`: `text_stages` calls `common.write_text_build(stem)` right after it writes the conf. `common.py`: `TEXT_BUILD_SUFFIX` (`.dubtitles.text-build`), `write_text_build`, `read_text_build_version`; `write_stamp` records the marker's version in `version` and `text_version` instead of the current constant. A missing or unreadable marker (or one claiming a version above the current one) keeps the old behaviour, and a marker that differs from the current version logs one line. |
| tests                  | f07c369 | `tests/test_sidecar_output.py`: 9 marker tests and 6 gen_loop tests.                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| gate                   | 2b6ba4f | a long docstring; `case` indentation in `gen_loop.sh`.                                                                                                                                                                                                                                                                                                                                                                                                                                                |

E3: `conftest.py` and `tests/test_common.py` needed no change this round. E7: left as is. Ported from fork `0ac5f0b` (marker + `write_stamp`), credited with the SaxxyToo trailer.

**Refusal vs marker (E1's question): I kept the merge-pass refusal, because the marker does not cover its cases.** The marker records which `TEXT_VERSION` built the cards. It says nothing about which video they were built for or in which mode. So the refusal is still the only thing that stops (a) a sidecar built for a replaced video from being delivered against the new file, and (b) a leftover subtitle from the other mode being re-delivered after a mode switch. For the third case, a stale stamp over an old-version leftover, the marker alone would stamp it with the old version (still stale) and the episode would be delivered twice. The refusal avoids that, so it stays.

**Evidence**

- **Suite:** `python -m pytest -p no:cacheprovider -o addopts="" -q` at f07c369 → `5019 passed in 220.25s`, rc=0. After 2b6ba4f (docstring and shell indentation only) I reran `tests/test_sidecar_output.py`, `test_gen_loop_runtime_env.py`, `test_gen_loop_set_e.py` → `101 passed`.
- **Gate:** `procoder check --paths-from <git diff --name-only 7318697...HEAD>` → `procoder gate: 11 clean, 7 unformatted, 0 unchecked, 0 out of scope, 280 hygiene finding(s) (0 blocking)`. An E501 on a new docstring (line 662 of `tests/test_sidecar_output.py`) was fixed in 2b6ba4f. `gen_loop.sh` is newly in the unformatted list: shfmt differs on its pre-existing `case` blocks (lines ~131 and ~211) that I did not touch; my own block is shfmt-clean. I left the rest, as with the 5 Python files unformatted at the base.
- **E1 fails without it:** reverting `common.py` + `generate.py` (the marker) → 3 failed: `test_the_text_stage_writes_the_marker_beside_the_conf`, `test_a_stamp_records_the_version_that_built_the_cards_not_the_current_one`, `test_an_unstamped_episode_built_before_the_bump_is_not_stamped_current`. The last is the lead's case: marker at `TEXT_VERSION - 1`, no stamp, `mux.process` delivers, and the stamp reads text-stale (`stale_tiers == {"text"}`) and `delivery_state` is "awaiting-regeneration" so generate rebuilds it.
- **E1 other tests:** a current-version marker stamps current; no marker stamps current as before; six unreadable markers (`"x"`, not JSON, `[]`, `0`, `999`, `true`) never block a delivery. `text_stages` is driven for real on 8 words (no stub) and writes the marker next to the conf.
- **E2 fails without it:** reverting `gen_loop.sh` → 5 failed (the 4 bad values `Sidecar`, `embed`, `mux `, `0` run the real script and, without the check, it goes on to loop; plus the accepts-both test). With the check: exit 1, `FATAL` printed, and no `####` step line (no MINE/GENERATE) in the output. Unset, empty, `sidecar` and `mux` pass the extracted function.
- **Diff scope:** `git diff --stat 7318697...HEAD` → 18 files, all in the widened Owns.

**Escalations**

1. A marker written by the text stage is not chowned (the conf next to it is, in `text_stages`); it is a few bytes and readers only read it. Say if you want the chown for consistency.
2. The marker is not in `SIDECAR_SUFFIXES`, so it is not parked with the other leftovers; the next text stage overwrites it. Between a park and the rebuild there is no deliverable subtitle, so a stale marker cannot be used.
3. `.procoder/ask/QA.md` is unchanged; no new question was raised this round.

## Review

89ce093 reviewer @ code-coder2 (Claude Opus): REJECT, verdict file reviews/20261212-sidecar-default/reviewer-89ce093.json

HEAD = REVIEW_SHA (`git-ro rev-parse HEAD` → 89ce0935…). I read the full diff of all 18 files. I checked each of the 12 items and round 2 against the code, the new fatal paths in `merge_pass.sh` and `gen_loop.sh`, and two edge cases by running probe scripts (in a scratch directory; the worktree stays clean). One should-fix: it holds at the default `OUTPUT_SUFFIX` but breaks at any other, and the lead plans to change that default.

### Findings

**R1, should-fix: `mux.py:593` (`deliver_sidecar`) and `generate.py:488` (`park_stale_sidecars`). With a non-default `OUTPUT_SUFFIX`, a delivered sidecar is never parked or removed, so a stale subtitle stays beside the video.**

Sidecar mode renames the artifact to `<stem><OUTPUT_SUFFIX>.<ass|srt>`, but nothing afterwards knows that name:

- `park_stale_sidecars` handles only the pipeline names in `SIDECAR_SUFFIXES` (`generate.py:411`).
- `delivery_state` looks only at `.eng.dubtitles.*`.
- A new delivery overwrites only the same extension.

Reproduced with `OUTPUT_SUFFIX=.en` and the real `mux.deliver_sidecar`, `common.delivery_state` and `generate.park_stale_sidecars`:

1. Deliver `.eng.dubtitles.ass`, which becomes `Show - S01E01.en.ass`.
2. Replace the video with a different file.
3. `delivery_state` is "work", and `park_stale_sidecars` leaves `.en.ass` in place (nothing parked).
4. The new release has no signs, so generate writes `.eng.dubtitles.srt`.
5. Delivery succeeds. The directory ends with both `Show - S01E01.en.ass` (built for the OLD video, so out of sync) and `Show - S01E01.en.srt`.

The effects:

- From the replacement until the re-delivery, the player gets the old video's subtitle against the new file. Item 6 asks that this never happen, and at the default suffix it doesn't, because the artifact is parked.
- After any rebuild that changes the extension (`.ass` → `.srt`, e.g. the new v12 no-signs rule, or a release without a fansub track), two English sidecars stay for good, and one of them is stale.
- A sidecar → mux switch leaves the sidecar beside the muxed video. The Result reports this under upgrade note 6, but nothing handles it.

The tests cover only the default suffix (`test_the_pass_delivers_to_the_configured_suffix…` delivers once and never re-delivers). The Description says the lead will change the default after homelab testing, which would make this the default path.

Suggested fix, inside Owns: when the stamp being superseded says `mode: sidecar`, treat `<stem><OUTPUT_SUFFIX>.ass/.srt` as ours. Park both in `park_stale_sidecars` (the replaced-video and version cases). On delivery, remove our other-extension file, and our file entirely when muxing. Add a test that re-delivers at a custom suffix after a replaced video and after an `.ass` → `.srt` change.

**R2, nit: `mux.py:142-143` (`make_backup`). A second backup of an unchanged original leaves a stray hardlink.**

When the slot already holds a link to the same inode (a backup was made, then `_finalize` failed and the next pass tries again), `os.replace(tmp, dest)` is a no-op under POSIX `rename(2)` and leaves `tmp` behind. Reproduced: a second `make_backup` on the same file leaves `.Ep.mkv.<pid>.dubtitlerr-orig` next to `.Ep.mkv.dubtitlerr-orig`. It's the same inode, so it costs no space and is pruned at the same time. It's still clutter, one per retry. Fix: `os.remove(tmp)` when `os.path.samefile(tmp, dest)`.

**R3, nit: `mux.py:577` (`_keep_foreign_subtitle`). Our own earlier sidecar for a replaced video counts as foreign.**

The "ours" test requires the stamp's size and mtime to match the current video, so after a replacement our own old `<stem><suffix>.ass` is moved to `.ass.bak` rather than overwritten. That's harmless (players ignore `.bak`), but the file is ours and the log line calls it an existing subtitle "kept". It goes away once R1 parks our file first.

### Items and fatal paths (verified by reading the code; the tests named in the Result cover each)

- **2, 3: mode and suffix.**
  - `common.output_mode/output_suffix` raise on bad values. `mux.main` exits 2 before the walk, and the prune is the only thing that runs before it.
  - `merge_pass.sh` checks `APP`, then `OUTPUT_MODE`, then `OUTPUT_SUFFIX` (the POSIX `case` and a 64-character limit), all after the stored-settings `eval` (it emits `export` lines, so the children see the same values) and before ffmpeg, the prune and any stage.
  - Unset values log the default they fall back to.
  - The suffix default lives in one constant, `common.DEFAULT_OUTPUT_SUFFIX`. The registry repeats the literal as the row default, and `test_the_default_suffix_lives_in_one_constant` pins them together.
- **4: mode in the stamp.**
  - `stamp_mode` reads a missing mode as mux, and `stale_tiers` adds "text" on a mismatch. The episode re-delivers through the text tier, as `test_generate_sends_a_mode_switch_to_the_text_tier…` checks.
  - `review_status` shows a mode mismatch as stale.
  - `current_output_mode` never crashes a reader and warns once.
- **5a: `delivery_state`.** "delivered" means `stamp_valid` holds, which includes the mode. "awaiting-regeneration" means a superseded stamp and the artifact is not newer than it. The shell skips both, and fails closed on "gate-error".
- **5b: foreign file.** It moves to `.bak`, and a failed move blocks delivery. See R3.
- **5c and the version bump.** A track with no kept signs returns `"no-signs", 0, 0`. `TEXT_VERSION` is 12, with a history entry, and is pinned by `test_common`.
- **6 and 7: replaced video and old builds.**
  - `superseded_stamp` drives generate's re-park, both the full re-park and the `.ass`-only one in the text replay.
  - The text-build marker is written right after the conf in `text_stages` and read by `write_stamp`, which logs when it differs from the current version.
  - A marker that is unreadable or above the current version falls back to the current version without blocking. Keeping the merge-pass refusal is argued correctly in round 2: the marker carries no video or mode identity.
  - Correct at the default suffix; see R1 for any other.
- **8: backup.**
  - The link, copy and refuse order is right: the backup is made after the source-changed check and right before `_finalize`.
  - On refusal, the stamp written against `out` is removed and `out` is deleted, so the original is untouched.
  - The prune uses ctime: correct for hardlinks, where the inode's mtime is the download time. It runs at the start of every pass with one line per file, and sidecar mode never makes a backup.
  - See R2.
- **9 to 12.**
  - The `KEEP_LANGS` default is `eng,en,und,` in both `mux.py` and the registry.
  - The `REVIEW_GATE_SHOWS` help is rewritten.
  - In sidecar mode, dialogue fonts skip the attachment check and keep only the safe set; mux is unchanged.
  - `APP` defaults to the script's own folder, and a missing stage script is fatal before any stage.
- **E2: `gen_loop.sh`.** `check_output_mode` runs at the end of `apply_runtime_env`. The main loop calls that before any request, mine or generate work (`gen_loop.sh:309`, after the window wait), and the request and show paths call it again.

### Criteria

1. **Met:** the real `merge_pass.sh` tests listed in the Result, and the `sidecar_target` and `deliver_sidecar` code.
2. **Met:** `tests/test_mux_backup.py` (14 tests), the fatal-config tests, and the code paths above.
3. **Met as specified and tested, at the default suffix.** R1 is the non-default-suffix gap in "a replaced video re-parks".
4. **Met:** the registry and `mux.py` defaults, the help text, and `tests/test_merge_pass_app_dir.py`.
5. **Met:**
   - Suite (my run at `89ce093`, `.venv/bin` first on PATH): `python -m pytest -q -p no:cacheprovider -o addopts=""` → `5019 passed in 223.17s`, rc 0. `git status --short` was empty afterwards.
   - Gate: `procoder check --paths-from <the 17 non-task files of git diff --name-only origin/main...HEAD>` → `11 clean, 6 unformatted, 0 unchecked, 0 out of scope, 280 hygiene finding(s) (0 blocking)`.
   - Scope: `git diff --stat origin/main...HEAD` → 18 files, all in the widened Owns.
   - The Result has the upgrade note. Its claims match the code: a legacy stamp reads as mux, the text tier replays from `words.json`, and sidecar mode never opens the video, so the old embedded track stays.

### Round 3

Reviewer rejection at 89ce093: R1 and R2 fixed, R3 covered by R1. Code commit: (`fix(output): a delivered sidecar at any OUTPUT_SUFFIX is parked, replaced and removed; no stray backup link`), gate fix `2a15b82`.

**What changed**

- **Stamp records its delivery** (`common.py`): `write_stamp(..., sidecar=<basename>)` stores `"sidecar": "ep.en.ass"`; `delivered_sidecar_paths(stem, stamp)` returns that one file (only for a sidecar-mode stamp, only a plain basename belonging to this episode). Only the recorded name counts as ours: a file that merely has the current suffix may be Bazarr's, and the recorded name stays right after `OUTPUT_SUFFIX` changes.
- **R1, parking** (`generate.py`): `park_stale_sidecars` also parks the recorded file (same "not newer than the stamp" rule, never narrowed by `suffixes`, so the text replay parks it too), and `drop_parked_sidecars` clears its `.stale` copy. A replaced video or a rebuild therefore no longer leaves the old video's `.en.ass` beside the new file. This is the same behaviour the default suffix already had.
- **R1, never both** (`mux.py`): after a sidecar delivery succeeds, `_remove_old_deliveries` removes the previously recorded file when it is a different name (`.ass` → `.srt`, or a changed `OUTPUT_SUFFIX`). A mux removes it too, which covers the sidecar → mux switch the reviewer noted (upgrade note 6 no longer applies: nothing is left behind).
- **R3** (`mux.py`): `_keep_foreign_subtitle` trusts the recorded name when the stamp has one, so our own file for a replaced video is replaced in place, not moved to `.bak`. A stamp with no recorded name still uses the old size+mtime rule. R1's parking removes the file first anyway; this is the belt for the case where nothing parked it.
- **R2** (`mux.py`): `make_backup` removes its temp link when `os.path.samefile(tmp, dest)` (a retry after a failed finalize), so one slot, no stray file per retry.

**Evidence**

- **Reviewer's reproduction, as a test:** `test_a_replaced_video_parks_the_custom_suffix_sidecar_and_the_new_build_leaves_one_sidecar` — `OUTPUT_SUFFIX=.en`, deliver `.ass`, replace the video: `generate.process` parks `ep.en.ass` → `ep.en.ass.stale`; the new no-signs `.srt` is delivered; only `ep.en.srt` remains (no `.en.ass`, no `.bak`), and the stamp says `"sidecar": "ep.en.srt"`.
- Other new tests: `test_the_stamp_records_which_file_it_delivered`; `test_drop_parked_clears_the_parked_custom_suffix_file`; `test_an_extension_change_at_redelivery_removes_the_old_one_even_when_nothing_parked_it` (same video, `.ass` → `.srt`); `test_a_changed_output_suffix_does_not_strand_the_previous_delivery` (`.en` → `.eng`); `test_somebody_elses_file_at_the_current_suffix_is_never_taken_for_ours` (a foreign `.en.srt` is kept as `.bak`, not deleted or overwritten); `test_our_own_sidecar_for_a_replaced_video_is_not_treated_as_foreign` (R3); in `tests/test_mux_backup.py`: `test_a_retry_leaves_no_stray_temp_link_when_the_slot_already_holds_this_inode` (R2) and `test_muxing_removes_the_sidecar_a_previous_sidecar_delivery_left`.
- **Fail without the fix:** reverting `common.py`, `generate.py` and `mux.py` → 9 failed (the 7 above in `tests/test_sidecar_output.py` plus the 2 in `tests/test_mux_backup.py`); with the fix 295 pass in the touched files.
- **Suite:** `python -m pytest -p no:cacheprovider -o addopts="" -q` at the R1/R2 commit → `5028 passed in 221.09s`, rc=0. After the gate-fix commit (an unused variable, a docstring line wrap) I reran `test_sidecar_output.py`, `test_mux_backup.py`, `test_generate.py`, `test_common.py` → `295 passed`.
- **Gate:** `procoder check --paths-from <git diff --name-only 7318697...HEAD>` → `13 clean, 6 unformatted, 2 unchecked, 0 out of scope, 282 hygiene finding(s) (0 blocking)`. It first found an unused variable (`generate.py:492`, left by my edit) and a 132-char docstring line (`common.py:451`); both fixed in `2a15b82`. The 2 unchecked are `web/tests/browser/accounts.spec.ts` and `helpers.ts` from the origin/main merge (prettier cannot find `prettier-plugin-svelte` in this checkout), not files I touched. The 6 unformatted are the files unformatted at the base plus `gen_loop.sh` (round 2).

**Escalations**

1. A sidecar delivered before this round has no recorded name (none exist outside this branch's tests, since nothing has shipped). Such a stamp falls back to the old size+mtime rule and its file is not parked or removed. If the lead has already delivered sidecars on the homelab with a custom suffix from an earlier build of this branch, those need removing by hand.
2. Parking a custom-suffix sidecar on a version bump (as the default-suffix one is) means the player has no subtitle between the park and the re-delivery. I kept it consistent with the default behaviour, as the reviewer suggested; say if you prefer to park only for a replaced video.

f135084 reviewer @ code-coder2 (Claude Opus, re-review after round 3): PASS, verdict file reviews/20261212-sidecar-default/reviewer-f135084.json

HEAD = REVIEW_SHA (`git-ro rev-parse HEAD` → f135084b…). I read the full diff `89ce093..HEAD`: `common.py`, `generate.py`, `mux.py` and the two test files. The rest is the round 3 result and my earlier Review.

### R1 to R3 (verified)

**R1 is fixed for suffixes that start with a dot.**

- The stamp now records the delivered basename (`"sidecar"`), and `delivered_sidecar_paths` returns it only for a sidecar-mode stamp, a plain name and this episode.
- `park_stale_sidecars` parks that file under the same "not newer than the stamp" rule, and is never narrowed by `suffixes`. At the default suffix the name is also in `SIDECAR_SUFFIXES`; the second visit then fails `getmtime` and is skipped, which is harmless.
- `drop_parked_sidecars` clears the parked copy. It runs in the same generate run, before the new delivery rewrites the stamp, so it still sees the old name.
- `deliver_sidecar` reads the previous stamp before writing the new one, then `_remove_old_deliveries(keep=dest)` removes the old file.
- On mux, `previous` is bound before `write_stamp` (`mux.py:834`) and the old file is removed after the replace, so a sidecar → mux switch leaves nothing behind.
- **My reproduction, re-run with the real functions at `OUTPUT_SUFFIX=.en`:** I delivered the `.ass` and replaced the video. `park_stale_sidecars` moved `Show - S01E01.en.ass` to `.en.ass.stale`, and the new `.srt` was delivered as `.en.srt`. Nothing is left beside the new video but the `.en.srt` (and a `.stale` copy that the real generate run drops before delivery). No `.bak` either.

**R2 is fixed.** `make_backup` now removes the temporary link when `samefile(tmp, dest)`. Re-running my probe, a second `make_backup` on an unchanged file leaves only `.Ep.mkv.dubtitlerr-orig`.

**R3 is fixed.** When the stamp names a file, only that file counts as ours, so our own file for a replaced video is replaced in place. A stamp without a name keeps the old size+mtime rule, and a foreign file at the current suffix still goes to `.bak` (`test_somebody_elses_file_at_the_current_suffix_is_never_taken_for_ours`).

### Findings

**R4, nit: `common.py:492`. A suffix that doesn't start with a dot still has the R1 behaviour.**

The guard `name.startswith(os.path.basename(stem) + ".")` rejects the recorded name when `OUTPUT_SUFFIX` doesn't begin with a dot. Values like `_en` or `-dub` pass the `[.A-Za-z0-9_-]{0,64}` validation. Re-running my reproduction at `OUTPUT_SUFFIX=_en`: `Show - S01E01_en.ass` is not parked after the video is replaced, and the final directory holds both `_en.ass` (built for the old video) and `_en.srt`.

I rate it a nit, not should-fix, because players want `<name>.<lang>.<ext>`, so a real `OUTPUT_SUFFIX` will almost certainly start with a dot. Two possible fixes, both small:

- drop the `+ "."` from the guard (the name is the stamp's own, built as stem + suffix + extension);
- or require a leading dot in the suffix validation, in `common.OUTPUT_SUFFIX_RE`, `merge_pass.sh` and the registry pattern.

**Escalations 1 and 2 of round 3 are the lead's.** On escalation 2: parking a delivered sidecar on a version bump leaves no subtitle until re-delivery. That already happens at the default suffix, so it's consistent.

### Criteria and gate

All five criteria stay met, as at `89ce093`. R1 was the gap in criterion 3, and it's closed for dot suffixes.

- **Suite** (my run at `f135084`, `.venv/bin` first on PATH): `python -m pytest -q -p no:cacheprovider -o addopts=""` → `5028 passed in 222.65s`, rc 0. `git status --short` was empty afterwards.
- **Gate:** `procoder check --paths-from <the non-task files of git diff --name-only origin/main...HEAD>` → `12 clean, 5 unformatted, 0 unchecked, 0 out of scope, 282 hygiene finding(s) (0 blocking)`.
- **Scope:** `git diff --stat origin/main...HEAD` → 18 files, the same set as before, all in Owns.
- **Fail without the fix:** the coder reports 9 new tests failing on revert. I didn't redo the revert; my own reproduction is the independent check.

### Round 4

R4 (lead decision): `OUTPUT_SUFFIX` must be empty or start with a dot. `_en` is fatal like the other bad values.

**What changed**

- `common.py`: `OUTPUT_SUFFIX_RE` is now `(?:\.[.A-Za-z0-9_-]{0,63})?` (empty, or a dot plus up to 63 more, 64 in all); `output_suffix()` message and docstring updated. This also makes `mux.main` fatal on it.
- `merge_pass.sh`: a second `case` after the character check refuses a non-empty value that does not start with `.` (FATAL before any stage); comment updated.
- `settings_registry.py`: the `OUTPUT_SUFFIX` pattern, `pattern_help` and help text say the same.
- `gen_loop.sh` does not read `OUTPUT_SUFFIX` (grep: no match), so it needed nothing.
- Tests: `_en`, `en`, `-x`, 64 chars with no dot, and a dot plus 64 chars added to both bad-value tests in `tests/test_sidecar_output.py` (`mux.main` and the real `merge_pass.sh`); the good list now has `.`+63 chars and `._a-b.C9`; two registry tests in `tests/test_settings_registry.py` (accepts, refuses).

**Evidence**

- Fail without it: reverting `common.py`, `merge_pass.sh` and `settings_registry.py` → 11 failed, 114 passed in those two files; with the change `206 passed` across `test_sidecar_output.py`, `test_settings_registry.py`, `test_settings_registry_scan.py`, `test_common.py`.
- Suite: `python -m pytest -p no:cacheprovider -o addopts="" -q` → `5048 passed in 219.80s`, rc=0 (run before the final commit, which only wrapped two comment/docstring lines; the touched tests above were rerun after it).
- Gate: `procoder check --paths-from <git diff --name-only 7318697...HEAD>` → `13 clean, 6 unformatted, 2 unchecked, 0 out of scope, 284 hygiene finding(s) (0 blocking)`. Three E501 line-length findings on my new lines were fixed in 118906a; the 2 unchecked and 6 unformatted are as in round 3.

**Escalation:** none. A stored `OUTPUT_SUFFIX` that was valid before (no leading dot) now makes the pass fatal with a message naming the value; nothing has shipped, so none are expected.

b763a57 critic @ critic: REJECT, verdict file reviews/20261212-sidecar-default/critic-b763a57.json

HEAD = REVIEW_SHA (`git-ro rev-parse HEAD` → b763a57d…), and the criteria hash matches.

- **Suite (critic run):** `python -m pytest -q -p no:cacheprovider -o addopts=""` → **5048 passed in 221.00s**, rc 0. The worktree is clean afterwards.
- **Reviewer findings:**
  - R1–R3 are confirmed fixed for dot suffixes.
  - R4 is fixed: a non-dot `OUTPUT_SUFFIX` is fatal.
- **Criteria 1, 3, 4 and 5 are met.** Criterion 2 is not, on the mergerfs path (S1).

**Should-fix findings.** I probed each with the real functions in a scratch directory.

- **S1 (`mux.py:678`, `_finalize`): the backup holds the muxed bytes on the EXDEV path.**
  - The backup is a hardlink to the original's inode. When the final rename fails cross-device, `shutil.move` copies into `dst` with `open(dst, 'wb')`, which rewrites that shared inode.
  - Probe, with EXDEV injected on that move: the backup's sha256 went from the original's to the muxed file's. If the copy fails partway, the original and the backup are both damaged.
  - Fix: unlink `dst` before the cross-device copy, and test it with EXDEV injected. Also don't prune a backup while its stem has a `.dubtitles.mux-recovery` marker.
- **S2 (`mux.py:583`, `_keep_foreign_subtitle` / `_remove_old_deliveries`): a user's subtitle at our recorded name is overwritten or deleted.**
  - Ownership is decided only by the name recorded in the stamp. Probe at `OUTPUT_SUFFIX=.en`:
    1. we deliver `Show - S01E01.en.srt`;
    2. Bazarr writes its own sub to the same name;
    3. the next re-delivery overwrites it, with no `.bak`;
    4. after a suffix change to `.eng`, it is deleted.
  - A sidecar → mux switch deletes it the same way. Generate's park is safe, because of its mtime rule.
  - It can't happen at the default name, but the planned Plex/Jellyfin name is the Bazarr name space.
  - Fix: record the delivered file's size and mtime in the stamp, and count the file as ours only while they still match.

**Nit:**

- S3 (`mux.py:590`): `os.replace(dest, dest + ".bak")` clobbers an earlier `.bak`, which destroys a first foreign file's backup. Use a free name.

**For the release-docs pass (S4, info):** after a 0.3.x upgrade at the default mode, the whole library re-delivers. Each episode runs a text replay (or a transcribe, where `words.json` is missing), repair (the LLM), signs and a sidecar, and the old embedded track stays. It converges with no loop. The notes must open with "set `OUTPUT_MODE=mux` before upgrading" for a muxed library.

**Checked and holding:**

- sidecar mode never opens the video (stat and rename only);
- the merge pass skips delivered stems, and holds `awaiting-regeneration` until generate writes a newer subtitle, so there is no re-delivery loop;
- the prune touches only `.*.dubtitlerr-orig` files, by ctime;
- the copy-fallback backup is unaffected by S1;
- a legacy stamp stays valid in mux mode.

### Round 5

Critic rejection at b763a57: S1, S2, S3 fixed. Code commit `fix(mux): the EXDEV copy never writes into the backup's inode; …`, gate fix `chore(gate): import order`.

**What changed**

- **S1** (`mux.py`): `_finalize(tmp, dst, keep=None)` unlinks `dst` before the cross-device copy, so the copy lands in a new inode and the hardlinked backup keeps the original bytes. If the copy fails, the partial file is removed and `keep` (the backup) is linked back into place, so `dst` is the original again; it still raises `FinalizeCopyError`, so the recovery marker and the kept complete copy work as before (the existing marker tests are unchanged apart from their `_finalize` stubs accepting `**kw`). `prune_backups` now holds a backup while `<stem>.dubtitles.mux-recovery` exists, with a log line.
- **S2** (`common.py`, `mux.py`, `generate.py`): `write_stamp` records `sidecar_size` and `sidecar_mtime` of the delivered file. `delivered_sidecar_paths` returns the file only while it still matches them (a stamp without them vouches for nothing). `_keep_foreign_subtitle`: once a stamp names a file, a file at that name that no longer matches is foreign and goes to a backup; `_remove_old_deliveries` (changed suffix, `.ass` → `.srt`, mux) leaves such a file alone; `generate.park_stale_sidecars` also skips it. `drop_parked_sidecars` clears the parked copy by the recorded name.
- **S3** (`mux.py`): a foreign file goes to the first free `.bak`, `.bak.1`, `.bak.2`, …; none is ever replaced (`os.rename` after a `lexists` check).

**Evidence**

- S1 tests (`tests/test_mux_backup.py`), EXDEV injected on both `os.replace` and `os.rename` for the `.muxtmp.mkv` (so `shutil.move` really copies): `test_the_exdev_copy_fallback_leaves_the_backup_holding_the_original_bytes` (backup bytes == original, different inode from the new file); `test_a_failed_exdev_copy_leaves_the_original_intact_and_the_backup_too` (video == original bytes, backup == original, the complete new copy and the recovery marker kept); `test_prune_keeps_a_backup_while_a_recovery_marker_is_pending`.
- S2 tests (`tests/test_sidecar_output.py`), the critic's Bazarr probe: deliver `ep.en.srt`, Bazarr rewrites it → `test_a_redelivery_never_overwrites_a_file_bazarr_wrote_at_our_name` (new build delivered, Bazarr's file in `.bak`), `test_a_changed_suffix_does_not_delete_…`, `test_a_mux_does_not_delete_…`, `test_the_stamp_records_the_size_and_mtime_of_what_it_delivered`, `test_a_stamp_without_a_recorded_size_does_not_vouch_for_the_file`.
- S3: `test_a_second_foreign_file_never_replaces_the_first_one_s_backup`, `test_backups_never_replace_each_other` (`.bak`, `.bak.1`, `.bak.2`).
- Fail without the fix: reverting `common.py`, `mux.py`, `generate.py` → 10 failed in `test_mux_backup.py` and `test_sidecar_output.py`, then the 2 S1 success/failure tests re-checked after I added the `os.rename` injection (without it the success test passed for the wrong reason: `shutil.move` renamed instead of copying) → 3 failed in `test_mux_backup.py`.
- Existing tests changed: `tests/test_sidecar_output.py` helper `_delivered_at` now backdates the artifact before delivery (the stamp records its mtime); the old "bak slot replaced" test now asserts the opposite; the `.bak` refusal test injects on `os.rename`; 3 `_finalize` stubs in `tests/test_mux.py` accept `**kw`.
- Suite: `python -m pytest -p no:cacheprovider -o addopts="" -q` → `5057 passed in 219.58s`, rc=0. After the import-order commit I reran `test_mux.py`, `test_mux_backup.py`, `test_sidecar_output.py` → `218 passed`.
- Gate: `procoder check --paths-from <git diff --name-only 7318697...HEAD>` → `13 clean, 6 unformatted, 2 unchecked, 0 out of scope, 293 hygiene finding(s) (0 blocking)` (first run flagged an import-sort in `mux.py`, fixed).

**Escalations**

1. The recovery-marker warning text still says "the original may be damaged" even when `_finalize` restored it from the backup (the log line just above it says so). I did not reword the pre-existing message.
2. A stamp delivered by an earlier build of this branch has no size/mtime, so its file counts as foreign: it is moved to `.bak` on the next re-delivery and never parked or removed (nothing has shipped, so none are expected).
3. S4 (info): noted; the 0.4.0 release notes should open with "set `OUTPUT_MODE=mux` before upgrading to keep a muxed library as is" (docs are out of scope here).

f14c7fa critic @ critic (round 5): PASS, verdict file reviews/20261212-sidecar-default/critic-f14c7fa.json

HEAD = REVIEW_SHA (`git-ro rev-parse HEAD` → f14c7fa5…), and the criteria hash matches.

- **Suite (critic run):** `python -m pytest -q -p no:cacheprovider -o addopts=""` → **5057 passed in 223.48s**, rc 0. The worktree is clean afterwards.
- **All five criteria are met.**

**S1–S3, re-probed with the real functions:**

- **S1 fixed.** EXDEV was injected on `os.replace` and `os.rename` for the muxtmp, so `shutil.move` really copies.
  - (A) Copy succeeds: dst = the muxed bytes, and the backup keeps the original.
  - (B) Copy fails (ENOSPC in `shutil.copyfile`): `FinalizeCopyError`, the original is linked back at dst, and the backup is intact.
  - The prune holds a backup while a mux-recovery marker exists.
- **S2 fixed.** Bazarr probe at `.en`: re-delivery moved Bazarr's rewritten `.en.srt` to `.en.srt.bak` and delivered ours. After Bazarr wrote again and the suffix changed to `.eng`, Bazarr's `.en.srt` was left alone.
- **S3 fixed:** `.bak`, `.bak.1`, … and none is ever replaced.

**Nits:**

- T1 (`mux.py:704`): with a copy backup (the filesystem won't hardlink) and a failed EXDEV copy, `os.link(keep, dst)` fails too, so dst is missing at its name. Probe C: the original is safe in the hidden backup, and the marker and prune hold keep it. But the warning says "may be damaged" and doesn't name the backup. Fall back to a copy, or name the backup path.
- T2 (`mux.py:695`): unlinking dst before a multi-GB cross-device copy leaves the video missing for the length of the copy. Plex (auto-update plus "empty trash after every scan", on by default) or Sonarr can react to that. It is an acceptable price for opt-in mux on mergerfs; mention it in the 0.4.0 notes.
- T3 (`common.py:489`): `sidecar_mtime` is compared exactly. Network-mount jitter would make our own file read as foreign. That fails safe (a `.bak`, never lost); the 1 s tolerance `_source_unchanged` uses would be consistent.

**S4** (release-notes item) stands as before.

e439d1c reviewer @ code-coder2 (Claude Opus, final pass after rounds 4 and 5): PASS, verdict file reviews/20261212-sidecar-default/reviewer-e439d1c.json

HEAD = REVIEW_SHA (`git-ro rev-parse HEAD` → e439d1c8…). I read the full code diff `f135084..HEAD`: `common.py`, `generate.py`, `merge_pass.sh`, `mux.py` and `settings_registry.py`, plus the test changes.

### Rounds 4 and 5 (verified by reading the code; one probe)

- **Round 4: `OUTPUT_SUFFIX` must be empty or start with a dot. This closes my R4.**
  - `common.OUTPUT_SUFFIX_RE` is `(?:\.[.A-Za-z0-9_-]{0,63})?`, and the registry pattern is identical.
  - `merge_pass.sh` adds an empty-or-`.*` case next to the existing character check and 64-character limit.
  - All three agree on the total length (at most 64), and the dot rule now matches the `<stem>.` guard in `recorded_sidecar_path`.
- **S1: EXDEV.** `_finalize` unlinks `dst` before the cross-device copy, so the copy makes a new inode and never writes into the backup's. If the copy fails, it unlinks the partial file and links the backup back. For an `.mkv` source this restores the original: my probe shows `Ep.mkv` back on the backup's inode with its original bytes. See R5 for an mp4 source.
- **S2: ownership.** `write_stamp` records `sidecar_size` and `sidecar_mtime` after the rename (`os.replace` keeps the mtime). `delivered_sidecar_paths` claims the file only while both still match, so a stamp from before round 5 claims nothing. That fails safe: the file goes to `.bak` and is never deleted. `drop_parked_sidecars` correctly goes by the recorded name only.
- **S3: free `.bak` names.** The `.bak`, `.bak.1`, … loop never replaces an existing backup, and no lock is added (AGENTS.md).
- **Prune hold.** A backup whose `<stem>.dubtitles.mux-recovery` marker exists is kept and logged. The marker name is derived correctly for `.mkv`, `.mp4` and dotted stems.

### Findings

**R5, nit: `mux.py:933` (`_finalize(out, final, keep=backup_path(orig))`). For an mp4 source, a failed cross-device copy creates a second video.**

For an mp4, `final` is `<stem>.mkv` and `orig` is `<stem>.mp4`. If the EXDEV copy fails, the restore links the mp4's backup in as `<stem>.mkv`, and the log says "the original is back in place".

Reproduced with the real `make_backup` and `_finalize`, `os.replace` faked to EXDEV and the copy faked to ENOSPC: the result is `Epmp4.mp4` and `Epmp4.mkv` sharing one inode, both holding the mp4's bytes.

Before round 5, the same failure left a partial `.mkv` there, so this is no worse. But the library now holds two copies of the episode, one with the wrong extension, and the recovery log tells the human resolving the marker the wrong thing.

It needs two failures in a row (EXDEV, then a failed copy) on an mp4 under opt-in mux, so I rate it a nit. The fix is one line: pass `keep` only when `final == orig`. A test for it would cover the mp4 branch. The critic's T1 to T4 overlap this area: T1 (a copy backup can't be relinked) and T2 (the video is missing during the copy).

### Criteria and gate

All five criteria stay met.

- **Suite** (my run at `e439d1c`, `.venv/bin` first on PATH): `python -m pytest -q -p no:cacheprovider -o addopts=""` → `5057 passed in 225.31s`, rc 0. `git status --short` was empty afterwards.
- **Gate:** `procoder check --paths-from <the non-task files of git diff --name-only origin/main...HEAD>` → `12 clean, 5 unformatted, 0 unchecked, 0 out of scope, 292 hygiene finding(s) (0 blocking)`.
- **Scope:** `git diff --stat origin/main...HEAD` → 18 files, the same set, all in Owns.
