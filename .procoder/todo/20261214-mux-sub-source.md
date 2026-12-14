# fix(mux): sub_source finds .ass/.srt where the writers put them under OUTPUT_ROOT (XenaRathon/DubTitlerr#105)

Status: closed 2026-12-14
Created: 2026-12-14
Type: code
Assigned: coder@claude (code-coder3)
Reason: found while fixing the #48 follow-ups; filed as #105 by the lead.
Issue: XenaRathon/DubTitlerr#105 (https://github.com/XenaRathon/DubTitlerr/issues/105)
Owns: mux.py (sub_source and other raw subtitle reads), review_server.py and tools/publish_subtitles.sh or its Python helpers (subtitle reads only, if they have the same bug), tests/test_mux_sub_source.py (new), other tests (additions only), .procoder/todo/20261214-mux-sub-source.md (Result only)
Checkout: /home/xena/work/code/DubTitlerr-mux-subsource, branch `fix/mux-sub-source`, from origin/main 34dcd3b

## Description

`mux.sub_source` checks `os.path.exists(stem + suff)` for the `.ass`/`.srt` it embeds. The writers (`dub_signs_merge.py`, `generate.py`, `repair.py`) write through `common.out_for`. So when `OUTPUT_ROOT` is set and isn't the same mergerfs view as `MEDIA_ROOT`, mux never finds the subtitle. #48 (PR #95) fixed only mux's qc read.

1. **`sub_source`** resolves each candidate through `common.out_path`, the path its writer used. Re-locate the writers at 34dcd3b and confirm each one.
2. **Other raw subtitle reads.** Check every place that reads the generated subtitle by the raw stem (review server, publish, anything else `grep` finds) and list each in Result. Fix those that read a file written through `out_for`. Leave the ones that are deliberately raw, saying why.
3. **Tests:**
   - with `OUTPUT_ROOT` set to a temp dir, mux finds the subtitle each writer wrote. This must fail on origin/main; show the run.
   - nothing changes with `OUTPUT_ROOT` empty.

### House rules

- **Checkout:** the git worktree named in the task, created by the lead from `origin/main` at the commit named there, with `.venv` and `web/node_modules` linked. Commit only on that branch; never push, rebase or switch branches.
- **Commits:** Conventional Commit messages (`feat(...)`, `fix(...)`, `chore(...)`, `docs(...)`, `test(...)`). No `Co-Authored-By` or other AI-attribution trailer, because the repo's procoder gate blocks them.
- **Task file:** write only under `## Result`. Leave the criteria boxes and the close-time section to the lead.
- **Gate before Result:** `procoder check` on your changed files reports 0 BLOCKING; `python -m pytest -q` passes with the worktree's `.venv/bin` first on PATH. For web changes also run, in `web/`: `npx prettier --check <changed files> && npm run check && npm test && npm run build`. Paste each command and its outcome.
- **Bug fixes** land with a test that fails without the fix (show the failing run).
- **Visible defaults:** when code falls back to a default, it logs or reports that it did.
- **No locking:** AGENTS.md:12 — nothing locks across workers. Don't add flock/fcntl/O_EXCL; use rename atomicity and tmp+replace.
- **Docs freeze:** README, `docs/wiki/`, `docs/IMPROVEMENTS.md` and CHANGELOG are out of scope unless the task says otherwise; they go in the 0.4.0 release docs pass.
- **Public repo:** write nothing private in the task file (no secrets, host credentials or personal data).
- **Outside Owns:** anything you notice outside `Owns:` goes in Result as an escalation; don't fix it.

## Acceptance criteria

- [x] mux.sub_source finds each writer's subtitle under OUTPUT_ROOT (test fails on origin/main, run pasted); unchanged with OUTPUT_ROOT empty (test).
- [x] Every other raw subtitle read is listed in Result, fixed where its writer uses out_for, or justified.
- [x] Gate and suites pass (outputs pasted); `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

<!-- close-gate:begin sha256=9245936c6007a3381721799d5d64bbbdecad4af5cd487b5683f5cb584a0838c7 -->

Head: 5ee0d368e0497794f1317fd48bd76b262cda2612
Criteria sha256: 0334254d6e3a7f4577dca2634526cb65d36851ddc1c03c45fbefcb0504e9480d

- reviewer: code-reviewer; review_sha 3f05041a91c1f1b318035bf7717ef623d0a10ce4; verdict PASS; file /home/xena/work/code/.team/reviews/20261214-mux-sub-source/reviewer-3f05041.json; findings: 0 blocker, 0 should-fix, 1 nit, 0 info
- critic: critic; review_sha 7f8bb6f96ea2d0fc10b478e297b3cc2b1e4af7d6; verdict PASS; file /home/xena/work/code/.team/reviews/20261214-mux-sub-source/critic-7f8bb6f.json; findings: 0 blocker, 0 should-fix, 1 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check       | Conclusion | URL                                                                                |
| ----------- | ---------- | ---------------------------------------------------------------------------------- |
| lint        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49419918505/job/152117341987 |
| osv-scan    | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49419918505/job/152117341809 |
| review-ui   | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49419918505/job/152117341393 |
| test (3.11) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49419918505/job/152117341996 |
| test (3.13) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49419918505/job/152117342272 |

<!-- close-gate:end -->

## Result

**Outcome:** `mux.sub_source` now finds the `.ass`/`.srt` where the writers put them under `OUTPUT_ROOT`, and delivery works from there. The same bug is fixed in the two other in-Owns readers (review server, publish export). Several readers outside Owns share it and are listed below as escalations. Commit on `fix/mux-sub-source`, not pushed.

### What changed

- `mux.py`:
  - `sub_source` resolves each candidate through `common.out_path`, the reader's twin of the `out_for` the writers use. It returns the real location, which may not be beside the video. With `OUTPUT_ROOT` empty, or a stem outside `MEDIA_ROOT`, `out_path` is the identity, so nothing changes.
  - The subtitle is delivered beside the video, so `deliver_sidecar` now moves it through a new `_move_into_place`: `os.replace`, and on `EXDEV` (output tree on another filesystem) a copy to a temp name in the destination directory, `os.replace`, then drop the source. The rollback path uses it too.
  - The post-mux cleanup that deleted `stem + .ass/.srt/.ass.part` is now `drop_built_subtitles`, which removes them from where the writers put them.
- `review_server.py`:
  - `known_stems` also walks `out_path(root)` when it differs. A stem found there is mapped back to its MEDIA path, the key every route and `unresolved.py` use. Stems are de-duplicated.
  - `handle_apply` reads `conf.json` from `out_path(stem + CONF_SUFFIX)`, and its allow-list accepts the mirrored root as well. conf.json is the subtitle source written by `generate.py` through `out_for`; before this, a review-server run with `OUTPUT_ROOT` set saw no episodes.
- `tools/export_subtitles.py` (publish helper): `dialogue_srt` reads `conf.json` through `out_path`.
- `tests/test_mux_sub_source.py` (new, 20 tests).

### Writers re-located at 34dcd3b (each confirmed to write through `out_for`)

- `generate.py:852` `srt = out_for(stem + SUFFIX)`; also `:853` conf.json, `:682` qc, `:448` words.
- `repair.py:1842` `srt_out = out_for(srt)`, then `atomic_write(srt_out, ...)` at `:1863`.
- `dub_signs_merge.py:688` `out_ass = out_for(stem + ".eng.dubtitles.ass")`, and its `.part` beside it.

A test per module greps the source for that call, so a writer that stops using `out_for` fails the suite instead of making the lookup wrong. The generate test runs the real `generate.text_stages`; the `.ass` and repair cases write with `common.out_for` the way those writers do, because their real entry points need a video with signs streams and an LLM.

### Every other raw subtitle read

Fixed (in Owns): `mux.py` `sub_source` and the post-mux cleanup; `review_server.py` `known_stems` and the conf read; `tools/export_subtitles.py:85`.

Deliberately raw, left alone:

- The stamp (`.dubtitles.done`), the video, `.dubtitles.mux.log`, the recovery marker, `cleanup_old_temps`, and the delivered sidecar (`sidecar_target`, `_remove_old_deliveries`, `_keep_foreign_subtitle`): all beside the video by design, and no writer uses `out_for` for them.
- `tools/export_subtitles.py:322,350` read the export directory, not the library.
- `tools/publish_subtitles.sh` has no subtitle path of its own (it calls `export_subtitles.py`).

Same bug, outside Owns (escalations; not examined end to end):

- `common.py:919` `delivery_state` tests the artifact with `os.path.exists(stem + s)`. mux calls it, so with `OUTPUT_ROOT` set the "awaiting-regeneration" hold never fires: a stale stamp is read as "work" and last version's subtitle can be re-delivered.
- `repair.py:1411` / `:1420`: `_process_episode` takes `srt = stem + SRT_SUFFIX` and returns "skip"/`no-srt` if it is not beside the video, though it rewrites it through `out_for` at `:1842`. Under `OUTPUT_ROOT` repair skips every episode.
- `dub_signs_merge.py:737` removes the raw `srt` after installing the `.ass`, and `:754` finds `.srt` files by walking the roots, so under `OUTPUT_ROOT` it does not find them and does not delete the redundant `.srt`.
- `generate.py:955, :983, :985, :1214, :1216`: the "already assembled / SKIP_IF_SRT" checks use raw `stem + ...`; `SIDECAR_SUFFIXES` (`:412`) and `park_stale_sidecars` work on the raw stem.
- `merge_pass.sh:177, :205, :227` (find and test on `$stem.eng.dubtitles.*`) and `gen_loop.sh:292-296, :432-438` (the stall detector counts `*.eng.dubtitles.srt` under `$ANIME`).
- `mine_glossary.py:370`, `glossary_acquire.py:233`, `recreate_srt.py:21`, `tools/reapply_glossary.py:153`: raw reads or writes of the `.srt`.

Behaviour choice: with `OUTPUT_ROOT` set, `sub_source` looks only where the writers write. A subtitle left beside the video from before `OUTPUT_ROOT` was set is not picked up (a fallback could prefer a stale file over a fresh one). Say if you want the fallback.

### Evidence (verified)

- Without the fix: I reverse-applied my `mux.py`/`review_server.py`/`export_subtitles.py` diff and ran `pytest tests/test_mux_sub_source.py`: `10 failed, 10 passed`. The failures are `sub_source_finds_the_srt_generate_wrote`, `..._ass_dub_signs_merge_wrote`, `..._srt_repair_rewrote`, `the_ass_is_still_preferred_over_the_srt`, `sidecar_delivery_moves_the_subtitle_from_output_root...`, `sidecar_delivery_survives_a_cross_device_move`, `mux_mode_cleanup_removes_the_output_root_subtitles_too`, `mux_process_reports_no_sub_only_when_there_is_none`, `review_server_discovers_episodes...` and `publish_export_reads_the_conf_json_from_output_root`. The ten passes include all the `OUTPUT_ROOT`-empty tests. With the fix re-applied: `20 passed`.
- `python -m pytest -p no:cacheprovider -o addopts="" -q` (`.venv/bin` first on PATH): `5282 passed in 291.67s`.
- `ruff check .`: `All checks passed!`.
- `procoder check --paths-from <git diff --name-only origin/main...HEAD>`: `5 clean, 0 unformatted, 0 unchecked, 0 out of scope, 38 hygiene finding(s) (0 blocking)`.
- `git diff --stat origin/main...HEAD` lists `mux.py`, `review_server.py`, `tools/export_subtitles.py`, the new test file and this task file.

## Review

3f05041 reviewer @ code-reviewer: PASS, verdict file reviews/20261214-mux-sub-source/reviewer-3f05041.json

- [nit] F1 `mux.py:732-734, :824-827`: in `deliver_sidecar`, `os.chown(src, st.st_uid or MEDIA_UID, st.st_gid or MEDIA_GID)` runs before `_move_into_place(src, dest)`. When `OUTPUT_ROOT` is on another filesystem (`EXDEV`), `shutil.copyfile(src, tmp)` creates `dest` owned by the running process (e.g. `root` inside the container) rather than `st.st_uid:st.st_gid` (`shutil.copyfile` copies data only). Non-blocking (umask keeps the file readable, and `chown` itself is best-effort), worth fixing in a cleanup if non-pool cross-device `OUTPUT_ROOT` permissions matter.

7f8bb6f critic @ critic: PASS, verdict file reviews/20261214-mux-sub-source/critic-7f8bb6f.json

Checked:

- HEAD is 7f8bb6f (matches REVIEW_SHA); the criteria hash matches. 3f05041..7f8bb6f touches only this task file.
- `git diff --stat origin/main...HEAD` lists `mux.py`, `review_server.py`, `tools/export_subtitles.py`, the new test and this task file.
- `tests/test_mux_sub_source.py tests/test_mux*.py tests/test_review_server.py tests/test_sidecar_output.py` → `424 passed`. The new test file against origin/main's code (`git archive` into a scratch tree) → `10 failed, 10 passed`, matching the coder's red run; the passes are the OUTPUT_ROOT-empty cases.

- **sub_source:** it resolves `.ass` then `.srt` through `out_path`, matching the writers (`out_for` in generate, repair and dub_signs_merge, each pinned by a test). With OUTPUT_ROOT empty, `out_path` returns the path unchanged.
- **Delivery and cleanup:**
  - `deliver_sidecar` moves from the writer's path with `_move_into_place`: `os.replace`, or on EXDEV only a copy to a temp name in dest's directory, then replace. A half-written dest is never visible, and the rollback uses the same helper.
  - `drop_built_subtitles` cleans up at the writers' paths.
- **review_server:** `known_stems` also walks `out_path(root)` and maps each stem back to its MEDIA path. The symlink guard is per walked root, and stems are de-duplicated. `preview_audio`'s allow-list accepts the mirrored root only for the conf read.
- **export_subtitles:** `dialogue_srt` reads conf through `out_path`.
- [nit] F1 (reviewer's) concurred: on the EXDEV path `shutil.copyfile` gives dest the mux process's owner and default mode, so the `chown` done on `src` just before is lost. `shutil.copy2` plus a `chown` of the temp file would keep it.
- [info] I1, out of scope (#107) but the order matters:
  - **The mismatch:** mux's "awaiting-regeneration" hold (`mux.py:1023`, `common.delivery_state`, `common.py:919`) still looks for the artifact at the raw path, while `sub_source` now looks only at `out_path`.
  - **The failing case:** under OUTPUT_ROOT, a built subtitle left at the writer's path after a stamped mux (`drop_built_subtitles` swallows a failed delete) is not seen by the hold after a version bump. `sub_source` would then deliver it and stamp it current, which is the exact case the hold exists for.
  - **Likelihood:** narrow, since it needs a failed delete.
  - **Recommendation:** #107 should fix `delivery_state` first, or with this PR's release.
