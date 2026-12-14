# fix: park and re-key out_for-written sidecars at their real paths under OUTPUT_ROOT (#48 follow-ups)

Status: closed 2026-12-14
Created: 2026-12-14
Type: code
Assigned: coder@claude (code-coder2)
Reason: follow-ups the critic found on #48 (PR #95, critic I1/I2); same seat that fixed #48.
Owns: generate.py (park_stale_sidecars, and in round 2 parked_sidecars and drop_parked_sidecars), tools/reclaim_orphans.py (the sidecar re-key only), common.py (clear_stage path only), tests/test_sidecar_followups.py (new), other tests (additions only), .procoder/todo/20261214-sidecar-followups.md (Result only)
Checkout: /home/xena/work/code/DubTitlerr-sidecar-followups, branch `fix/sidecar-followups`, from origin/main 7622964

## Description

#48 (PR #95) made readers use `common.out_path` / `repair_summary_path` for sidecars written through `out_for`. Three places still use raw `stem + suffix` paths for those sidecars, so they misbehave when `OUTPUT_ROOT` is set:

1. **`generate.park_stale_sidecars`** parks raw paths "because mux reads these same raw paths". That's no longer true for qc, which mux now reads via `out_path`. So under `OUTPUT_ROOT` a superseded `qc.json` is never parked, and mux may read the last run's `restore_runs_sent`.
   - Park every sidecar at the path its writer uses.
   - Keep raw paths for the sidecars that really are raw on both sides (mux backup, recovery marker, `.dubtitles.done`, `.dubtitles.fail`).
   - Update the comment.
2. **`tools/reclaim_orphans.py`'s re-key** renames raw `stem + suffix` paths for the `out_for`-written sidecars (repair summary, qc, conf, words). Under `OUTPUT_ROOT` those don't follow a renamed video. Re-key each sidecar at its writer's path.
3. **`common.clear_stage`** resolves its path with `out_for`, which creates the directory even when it then returns early because the sidecar is missing. Resolve with `out_path` first, and create nothing when there's nothing to clear.

**Tests:** with `OUTPUT_ROOT` set to a temp dir, each of the three behaves correctly. Each test must fail on origin/main; show the run. Nothing changes with `OUTPUT_ROOT` empty (test).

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

- [x] park_stale_sidecars parks each out_for-written sidecar at its writer's path (raw-both-sides sidecars unchanged); test fails on origin/main.
- [x] reclaim_orphans re-keys out_for-written sidecars at their writer's paths; test fails on origin/main.
- [x] clear_stage creates no directory when there is nothing to clear; behaviour with OUTPUT_ROOT empty unchanged (tests).
- [x] Gate and suites pass (outputs pasted); `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

<!-- close-gate:begin sha256=a572972a8eb2dba41f95e3d37921132beb12583a562699ddbd04b623766a454d -->

Head: e7312f88a6b241a4939c9e403408b9dbf6c1eccb
Criteria sha256: 438f9ebd4363debe54c258dac2710e1931b6946d744c3f94d9a96aac0e2593db

- reviewer: code-reviewer; review_sha 21ac6d193f1aa3fe44fdbc23ccff605f4c53967f; verdict PASS; file /home/xena/work/code/.team/reviews/20261214-sidecar-followups/reviewer-21ac6d1.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info
- critic: critic; review_sha 7dde9b04710b214050283b8dee5ff46d0ea1b16d; verdict PASS; file /home/xena/work/code/.team/reviews/20261214-sidecar-followups/critic-7dde9b0.json; findings: 0 blocker, 0 should-fix, 0 nit, 2 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check       | Conclusion | URL                                                                                |
| ----------- | ---------- | ---------------------------------------------------------------------------------- |
| lint        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49416403647/job/152105004667 |
| osv-scan    | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49416403647/job/152105004665 |
| review-ui   | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49416403647/job/152105004262 |
| test (3.11) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49416403647/job/152105004747 |
| test (3.13) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49416403647/job/152105004469 |

<!-- close-gate:end -->

## Result

**Outcome: done.** Committed as 5f986da (tests) and 8852da1 (fix) on `fix/sidecar-followups`, not pushed. Under `OUTPUT_ROOT`:

- `park_stale_sidecars` parks, and `reclaim_orphans` re-keys, each `out_for`-written sidecar at its writer's path;
- `clear_stage` creates nothing when there's nothing to clear.

With `OUTPUT_ROOT` empty, nothing changes (tested).

**Which sidecars are `out_for`-written** (checked at each writer):

- words: `generate.py:448`
- conf and srt: `generate.py:852-853`, `repair.py:1842`
- qc: `generate.py:682`
- ass: `dub_signs_merge.py:688`
- repair summary: `common.repair_summary_path(create=True)`
- unresolved: `unresolved.path_for`, `out_for`

Raw on both sides: the stamp `.dubtitles.done`, `.dubtitles.mux.log` (`mux.py:1104`), `.dubtitles.fail`, and the delivered file.

**What changed**

- `generate.py` `park_stale_sidecars`:
  - Each suffix is parked at `common.out_path(stem + s)`, the writer's path. All five `SIDECAR_SUFFIXES` are `out_for`-written.
  - **Then at the raw path too, when it differs.** A copy written before `OUTPUT_ROOT` was set is just as stale. On a mergerfs pool where both paths are one file, the second rename finds nothing and is skipped by the existing `except OSError`. This is a superset of origin/main's behaviour, so nothing that was parked before stops being parked.
  - The stamp mtime check and the delivered-file paths are unchanged, and the stale docstring note ("Raw paths, not out_for()...") is replaced.
- `tools/reclaim_orphans.py`:
  - New `OUT_FOR_WRITTEN` and `_rekey_pairs()`: the `out_for`-written suffixes move from `out_path(old)` to `out_path(new)`, then the raw pair when it differs. The stamp and `mux.log` stay raw.
  - The destination's folder is created just before a real rename, because a renamed video in a new season folder has no folder under `OUTPUT_ROOT` yet. A dry run creates nothing (tested).
  - Never overwriting and `NEVER_REKEY` are unchanged.
- `common.py` `clear_stage`: resolves its path with `_stages_path(stem, create=False)`, which is `out_path`. A sidecar that exists already has its directory, so nothing needs creating. The docstring says so.
- `tests/test_sidecar_followups.py` (new, 11 tests). `MEDIA_ROOT` and `OUTPUT_ROOT` are separate temp dirs, patched on `common` as `test_sidecar_readers.py` does.
  - **park:** all five parked at their writer's paths with the stamp untouched; this run's newer sidecar left alone; a raw-path leftover parked too; `OUTPUT_ROOT` empty, where the directory listing is exactly as before.
  - **re-key:** all seven `out_for` suffixes re-keyed under `OUTPUT_ROOT` into a new season folder, with the stamp and `mux.log` re-keyed raw; never overwriting live output and never moving `.dubtitles.fail` under `OUTPUT_ROOT`; `OUTPUT_ROOT` empty; a dry run that creates nothing.
  - **clear_stage:** no directory created; clears the record where `write_stage` put it; `OUTPUT_ROOT` empty.

**Proof**

1. **Red on origin/main** (`git diff --quiet origin/main -- generate.py common.py tools/reclaim_orphans.py` was true): `python -m pytest -q tests/test_sidecar_followups.py` gave `4 failed, 7 passed`. Each fix has at least one failing test; the 7 that passed are the unchanged-behaviour and guard tests.
   ```
   FAILED test_park_moves_each_sidecar_where_its_writer_put_it_under_output_root   (.eng.dubtitles.ass not parked)
   FAILED test_park_still_parks_a_leftover_at_the_raw_path_under_output_root       (out/Show/ep03.dubtitles.qc.json not parked)
   FAILED test_rekey_moves_out_for_sidecars_at_their_writers_paths_under_output_root (.dubtitles.words.json not re-keyed under OUTPUT_ROOT)
   FAILED test_clear_stage_creates_no_directory_when_there_is_nothing_to_clear      (out/Show/Season 9 exists)
   ```
2. **Green:** the new file plus `test_reclaim_orphans.py`, `test_sidecar_output.py` and `test_sidecar_readers.py` gave `138 passed`. The full suite, `python -m pytest -p no:cacheprovider -o addopts="" -q` with `.venv/bin` first on PATH, gave **5267 passed in 290.30s**.
3. **Gate:** `procoder check generate.py common.py tools/reclaim_orphans.py tests/test_sidecar_followups.py` gave "4 clean, 0 unformatted, 0 unchecked, 0 out of scope, 34 hygiene finding(s) (0 blocking)". `ruff check` is clean, and `ruff format --check` gives "4 files already formatted".
4. **Diff:** `git diff --stat origin/main...HEAD` lists `common.py`, `generate.py`, `tools/reclaim_orphans.py`, `tests/test_sidecar_followups.py` and this task file, all in Owns. Within the source files, only `park_stale_sidecars`, the re-key (plus its two new helpers beside it) and `clear_stage` changed.

**Escalations**

1. **`generate.parked_sidecars` and `generate.drop_parked_sidecars` still use raw paths** (`generate.py`, just below `park_stale_sidecars`; outside Owns, which says "park_stale_sidecars only"). Under `OUTPUT_ROOT`, what is now parked at the writer's path is:
   - never dropped once this run writes its replacement, so `.stale` files pile up under `OUTPUT_ROOT`;
   - not named in the "previous output kept as …" log line.

   Both need the same `out_path`-then-raw treatment. I recommend a follow-up task, or widening Owns for this one; the lead decides.

2. **mux reads the `.ass`/`.srt` at the raw path, but their writers use `out_for` (verified).** `mux.sub_source` (`mux.py:696-702`) checks `os.path.exists(stem + suff)`, while the writers are `dub_signs_merge.py:688`, `generate.py:852` and `repair.py:1842`. Under an `OUTPUT_ROOT` that is not a branch of the same mergerfs view as `MEDIA_ROOT`, mux never finds the subtitle it should embed. #48 fixed only the qc read (`mux.py:533`). This is outside Owns and unchanged; it would be a separate issue.

**Round 2** (lead decision on escalation 1; Owns widened to `parked_sidecars` and `drop_parked_sidecars`). Done, committed as deb25d0 (tests) and 0908cc0 (fix), not pushed. Escalation 2 (`mux.sub_source`) is the lead's separate issue and is untouched.

**What changed**

- `generate.py`: new `_sidecar_paths(stem, suffixes=None)`. It returns the writer's path (`common.out_path`) for each sidecar, then the raw path where it differs, which is exactly the list round 1 built inline in `park_stale_sidecars`. All three functions now use it, so parking and restoring can't disagree under `OUTPUT_ROOT`:
  - `park_stale_sidecars` walks `_sidecar_paths(stem, suffixes) + delivered`. Its behaviour is the same as round 1.
  - `parked_sidecars` lists `<name>.stale` wherever it was parked. It returns **each basename once**: a copy parked at both the writer's and the raw path is one sidecar, and the list only feeds the "previous output kept as …" log line.
  - `drop_parked_sidecars` removes `.stale` at every path from that list, plus the recorded delivered file as before.
- `tests/test_sidecar_followups.py` (additions, 12 test cases):
  - `test_park_find_and_drop_agree_under_output_root`, parametrized over all five `SIDECAR_SUFFIXES` (ass, srt, conf, qc, words): park at the writer's path, `parked_sidecars` finds it, `drop_parked_sidecars` removes it.
  - `test_find_and_drop_cover_a_raw_leftover_and_list_each_name_once_under_output_root`: qc parked at both paths is listed once, and both copies are dropped.
  - `test_drop_leaves_this_runs_own_output_under_output_root`: the parked old srt is dropped, and the new srt at the same writer's path is kept.
  - `test_park_find_and_drop_without_output_root_is_unchanged`, for the five suffixes: same find and drop, and the directory ends holding only the stamp.

**Proof**

- **Red on the round-1 code** (HEAD 06452a2, `generate.py` as round 1 left it): `python -m pytest -q tests/test_sidecar_followups.py` gave `7 failed, 16 passed`. The failures are all five `test_park_find_and_drop_agree_under_output_root[...]` cases, `..._list_each_name_once_under_output_root` and `test_drop_leaves_this_runs_own_output_under_output_root`. The five `OUTPUT_ROOT`-empty cases passed, as they should: nothing changes there.
- **Green:** `tests/test_sidecar_followups.py`, `tests/test_sidecar_output.py` and `tests/test_generate*.py` gave `262 passed`. The full suite, `python -m pytest -p no:cacheprovider -o addopts="" -q` with `.venv/bin` first on PATH, gave **5279 passed in 292.45s**.
- **Gate:** `procoder check generate.py tests/test_sidecar_followups.py` gave "2 clean, 0 unformatted, 0 unchecked, 0 out of scope, 30 hygiene finding(s) (0 blocking)". `ruff check` is clean, and `ruff format --check` gives "2 files already formatted".
- **Diff:** `git diff --name-only origin/main...HEAD` lists the task file, `common.py`, `generate.py`, `tests/test_sidecar_followups.py` and `tools/reclaim_orphans.py`, all in Owns. In `generate.py` only `_sidecar_paths` (new) and the three named functions changed.

**Escalation (minor, outside Owns):** the log line in `process()` reads "previous output kept as <names> -- drop the .stale suffix to recover it" (`generate.py`, where `parked_sidecars` is called). It names the files but not their folder. Under `OUTPUT_ROOT` they sit there, not next to the video, so an operator recovering by hand has to know to look under `OUTPUT_ROOT`. Not changed.

## Review

21ac6d1 reviewer @ code-reviewer: PASS, verdict file reviews/20261214-sidecar-followups/reviewer-21ac6d1.json

7dde9b0 critic @ critic: PASS, verdict file reviews/20261214-sidecar-followups/critic-7dde9b0.json

Checked: HEAD is 7dde9b0 (matches REVIEW_SHA); the criteria hash matches; 21ac6d1..7dde9b0 touches only this task file. `git diff --stat origin/main...HEAD` lists `common.py`, `generate.py`, `tools/reclaim_orphans.py`, the new test and this task file.

- **Tests:** `tests/test_sidecar_followups.py tests/test_sidecar_output.py tests/test_reclaim_orphans.py` → `136 passed`. The new test file run against origin/main's code (`git archive` into a scratch tree) → `10 failed, 13 passed`. Every OUTPUT_ROOT case fails there (park, raw leftover, re-key, clear_stage, and park/find/drop per suffix); the 13 that pass are the OUTPUT_ROOT-empty cases, as intended.
- **Writer paths checked one by one:**
  - every suffix in `SIDECAR_SUFFIXES` and in reclaim's `OUT_FOR_WRITTEN` goes through `out_for`: srt and conf at `generate.py:867-868`, qc at `generate.py:697`, ass at `dub_signs_merge.py:688`, unresolved via `unresolved.path_for`, plus words and the repair summary;
  - the stamp and `mux.log` stay raw, and `.fail`, `.stale` and `.muxtmp.mkv` are still never re-keyed;
  - mux reads qc at `out_path` (`mux.py:533`), so parking at the writer's path closes the stale `restore_runs_sent` read.
- **Park, find and drop agree:** `_sidecar_paths` gives the writer's path, then the raw path when it differs. `park_stale_sidecars`, `parked_sidecars` and `drop_parked_sidecars` all use it, so a sidecar parked under OUTPUT_ROOT is also found and dropped there. With OUTPUT_ROOT empty the list is the old raw list.
- **Re-key:** it creates the new video's folder under OUTPUT_ROOT only right before a rename, and still never overwrites a live file.
- **clear_stage** resolves with `out_path` (`_stages_path(create=False)`), so it creates nothing on the no-op path.
- [info] I1, outside Owns and pre-existing: reclaim's `REKEY_SUFFIXES` has no stage sidecar (`STAGES_SUFFIX`), so stage records stay on the old stem after a re-key. Harmless (the new stem just has no records), but worth a line if anyone extends the re-key.
- [info] I2: the "previous output kept as …" log (`generate.py:801`) names parked files by basename only. Under OUTPUT_ROOT the operator has to know they're in the OUTPUT_ROOT tree.
