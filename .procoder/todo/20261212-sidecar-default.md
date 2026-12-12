# feat(output): subtitles are delivered as a sidecar by default; mux is opt-in with a backup

Status: open
Created: 2026-12-12
Type: code
Assigned: coder@claude sonnet (code-coder3)
Reason: built season ranges on the same files (common.py, merge_pass.sh); Claude coder, DeepSeek near its monthly cap.
Owns: mux.py, common.py (stamp, TEXT_VERSION, sidecar helpers only), merge_pass.sh, generate.py (sidecar re-park only), dub_signs_merge.py (empty-signs return and dialogue font only), settings_registry.py (OUTPUT_MODE, OUTPUT_SUFFIX, KEEP_LANGS, REVIEW_GATE_SHOWS rows only), review_status.py and decisions.py (stamp readers only), tests/test_mux.py, tests/test_dub_signs_merge.py, tests/test_merge_pass.py, tests/test_settings_registry.py, tests/test_settings_registry_scan.py, tests/test_review_status.py, tests/test_reopen_for_signs.py, tests/test_migrate_write_v1_stamps.py, tests/test_sidecar_output.py (new), tests/test_mux_backup.py (new), tests/test_merge_pass_app_dir.py (new), .procoder/todo/20261212-sidecar-default.md (Result only)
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

## Acceptance criteria

- [ ] With no settings, a merge pass writes `<video stem>.eng.dubtitles.srt` (or `.ass`) beside the video, never opens or rewrites the video, and stamps `"mode": "sidecar"`; a second pass does nothing for that episode (tests drive the real `merge_pass.sh` with stub tools).
- [ ] `OUTPUT_MODE=mux` muxes as before and leaves `.<basename>.dubtitlerr-orig` with the original bytes; link failure falls back to a copy or refuses; backups older than 14 days are pruned; an unknown `OUTPUT_MODE` or a bad `OUTPUT_SUFFIX` is fatal before any stage (tests).
- [ ] A mode switch re-delivers; a stamp without a mode reads as mux; a foreign file at the destination becomes `.bak`; a zero-event signs track keeps the `.srt`; a replaced video re-parks; an older-`TEXT_VERSION` build is never stamped current; `TEXT_VERSION` is bumped (tests, each fix shown failing without it).
- [ ] `KEEP_LANGS` default has no Dutch in both places; the `REVIEW_GATE_SHOWS` text is fixed; a wrong `APP_DIR` is fatal and no `APP_DIR` uses the script's folder (tests).
- [ ] Gate and suite pass (paste outputs); `git diff --stat origin/main...HEAD` lists only Owns files; Result has the upgrade note for an existing muxed library.

## Evidence

## Result
