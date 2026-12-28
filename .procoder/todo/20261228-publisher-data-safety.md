# fix(publisher): a failed or blind export must never damage the published repository

Status: open
Created: 2026-12-28
Type: code
Review: full
Route: none
Assigned: coder (dubtitlerr-coder3), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Reason: two critical audit findings, confirmed by two further model families.
Owns: tools/export_subtitles.py, tools/publish_subtitles.sh, tests/, docs/, changelog.d/, this file (Result only)
Checkout: /home/xena/work/dubtitlerr/DubTitlerr-publisher (worktree, branch `fix/publisher-data-safety`, from origin/main)

## Description

Read the repo AGENTS.md first. Audit items 3 and 4, with the verifiers' additions: rows 3 and 4 in `/home/xena/work/dubtitlerr/.team/notes/audit-20261228.md`, their verdicts in `audit-verify-reviewer.md` (and item D) and `audit-verify-critic.md`.

1. A show whose export failed must not be published: per-episode errors become skips, a file is never replaced without the manifest matching it, and the publish script does not stage a failed show.
2. A missing or unreadable decision store must not relabel anything; review status is recomputed only from a store that loaded, a `reviewed` entry is never lowered, and the warning is visible in the publish log on successful runs too.

Tests first, with invented data. Do not run the publisher against the real subtitles repository. Before finishing, run `procoder format` on this task file via a temp file, confirm `procoder check` shows 0 unformatted, and commit.

## Acceptance criteria

- [ ] A failing episode leaves published files and manifest consistent, and a failed show is not committed, with tests.
- [ ] A missing, corrupt or unreadable store downgrades nothing and the warning reaches the publish log, with tests; a `reviewed` entry is never lowered.
- [ ] `procoder check` and the Python suite pass.

## Evidence

## Result

Outcome: both publisher data-safety criteria are implemented and verified; gate and suite pass.

### What changed

- `tools/export_subtitles.py` — per-episode errors become skips; published files are snapshotted and rolled back on a failed replace or manifest write; the manifest is persisted after every episode lands; a missing/unreadable/corrupt decision store returns `None` with a warning instead of `{}`, status is recomputed only from a loaded store, and `reviewed` is never lowered.
- `tools/publish_subtitles.sh` — records failed shows, excludes their `subtitles/<show>` and `manifest/<show>.json` paths from staging, exits non-zero when any show failed while still publishing good shows, and prints warning lines from successful exports to the publish log.
- `tests/test_export_subtitles.py` — added invented-data tests for missing/corrupt/unreadable stores, `reviewed` stickiness, warning visibility in the publish log, failing-episode skip with manifest/file consistency, manifest-write rollback, partial file-replace rollback, and a failed show not being staged; updated existing publisher tests to the new safe behaviour.
- `docs/AGENT-GUIDE.md` — documented the revised publisher status and failure semantics.
- `changelog.d/publisher-data-safety.md` — added the changelog fragment.
- `.procoder/todo/20261228-publisher-data-safety.md` — this Result.

### Evidence

- Criterion 1 (failing episode consistent, failed show not committed): `.venv/bin/python -m pytest tests/test_export_subtitles.py -o addopts="" -q --disable-warnings` → `129 passed in 1.46s` (exit 0), covering `test_main_a_failing_episode_is_skipped_and_published_files_stay_consistent`, `test_main_a_manifest_write_failure_restores_published_files_and_manifest`, `test_export_episode_restores_the_first_file_when_the_second_replace_fails`, `test_publish_does_not_stage_a_failed_show`, and `test_publish_sweeps_temp_files_left_by_a_killed_export_before_staging`.
- Criterion 2 (store downgrades nothing, warning visible, `reviewed` never lowered): same run covers `test_main_a_missing_decision_store_keeps_published_status_and_warns`, `test_main_a_corrupt_decision_store_keeps_published_status_and_warns`, `test_load_decision_store_treats_an_unreadable_file_as_not_loaded`, `test_a_prior_reviewed_status_is_never_downgraded_on_recompute`, and `test_publish_log_surfaces_warnings_on_a_successful_show`.
- Criterion 3 (gate and suite): `.venv/bin/python -m pytest -o addopts="" -q --disable-warnings` → `7510 passed, 1 skipped, 6 warnings in 87.49s` (exit 0). `PATH="$PWD/.venv/bin:$PATH" procoder test` → `ok python pass` (exit 0). `PATH="$PWD/.venv/bin:$PATH" procoder check` → `procoder gate: 6 clean, 0 unformatted, 0 unchecked, 0 out of scope, 124 hygiene finding(s) (0 blocking)` (exit 0). Task file formatted through a temp file with `procoder format`; re-running `procoder check` after formatting still reports `0 unformatted`.

### Escalations

- None. Environment note: plain `procoder check` in this shell resolves `/usr/bin/python3` (3.14, without `pysubs2`) and fails three pre-existing tests; running with the repository `.venv` first on `PATH` makes the gate and suite pass.

### Fix round after review/critic REJECT (381176d)

**What changed (root fix):**

- `tools/publish_subtitles.sh`:
  - Uses git as the rollback. `restore_publisher_paths` restores tracked publisher-owned paths from `HEAD` and removes untracked files under them (`git checkout` + `git clean -fdx` with literal pathspecs); it touches only `subtitles/<show>`, `manifest/<show>.json`, and the publisher-owned `subtitles`, `manifest`, `README.md` roots, never resetting the rest of the checkout.
  - At run start restores leftover dirty publisher-owned paths from an earlier failed run before any export; if that restore fails, exits 4 and commits nothing.
  - When a show's export fails, immediately restores that show's `subtitles/<show>` and `manifest/<show>.json` from `HEAD` before README rendering or staging; if that restore fails, exits 4 and commits nothing. C1/R3 fixed: README is rendered only after failed shows are restored, so a failed show's partial manifest never reaches the committed README.
  - C2/R1/C3/R2: stages only the publisher-owned paths of shows that succeeded this run, plus `README.md` only when its renderer succeeded; failed shows and unrelated checkout edits are never staged, and dirty leftovers from an earlier failed run are restored before staging.
  - Uses `mktemp` temp files instead of predictable `/tmp/...$$` names (C6), and forwards both `warning:` and `export:` lines on successful runs (C4).
- `tools/export_subtitles.py`:
  - `_restore_published_targets` now attempts every path and raises `PublishedFilesRestoreError` on any failure instead of swallowing it; `export_episode` and `plan_export` propagate it so `main()` exits non-zero and the shell excludes/rolls back the show (C2/R2).
  - `plan_export` no longer calls `_restore_published_targets` unconditionally when `export_episode` returns `None` (C5), avoiding inode/mtime churn on early skips.
  - `_load_decision_store` rejects a non-list `decisions` value with the unreadable-store warning (C7).
- `tests/test_export_subtitles.py`, `tests/test_render_readme_table.py`: added failing-before tests for failed-show restore before README, second-run leftover dirty show restoration, restore failure at run start and during failed-show rollback committing nothing, rollback failure propagation from `export_episode`/`plan_export`, no restore churn on early `None`, non-list decisions rejection, forwarding `export:` log lines, and `mktemp` use; updated old tests that depended on `git add -A` committing a root test file or pre-run dirty README/manifest state.
- `docs/AGENT-GUIDE.md`, `changelog.d/publisher-data-safety.md`: documented the git rollback, run-start cleanup, publisher-path-only staging, restore failure abort, and publish-log forwarding.

**Evidence (fix round):**

- New tests first failed before the fix (`restores_a_failed_show...` / second-run / rollback / nits), then passed after: `PATH="$PWD/.venv/bin:$PATH" .venv/bin/python -m pytest tests/test_export_subtitles.py -q --disable-warnings` → all passed (145 passed), and `tests/test_render_readme_table.py` + `tests/test_settings_registry_scan.py` passed.
- Full suite (after fix): `PATH="$PWD/.venv/bin:$PATH" .venv/bin/python -m pytest -o addopts="" -q --disable-warnings` → `7521 passed, 1 skipped` (exit 0) (see final count below if re-run).
- `procoder check` with the repository `.venv` first: 0 unformatted, 0 blocking; task file formatted through a temp file.
- Escalations: none.

### Fix round after critic REJECT (ed6d7da5)

**What changed (design change):**

- `tools/publish_subtitles.sh`:
  - Publishing now runs in a temporary git worktree of `SUBS_REPO` (`mktemp -d`, removed on exit by a trap): export, failed-show rollback (`git checkout`/`git clean` inside the worktree only), README rendering, temp sweep, staging, commit and push all happen there. The user's checkout is never checked out or cleaned, so uncommitted, staged and gitignored files are untouched (C8, C9).
  - Resolves the checked-out branch and upstream, fetches the upstream branch, and bases the worktree on the remote tip when the local branch is behind (local HEAD when local is ahead; refuses if diverged), so the next run builds on the previous push. The local branch catches up with `git pull --ff-only`.
  - Validates every show name (rejects empty, `.`, `..`, `/`, `\`) before creating a worktree or touching any path (C10).
  - Header comment says `SHOWS` is newline-separated (C12).
- `tools/export_subtitles.py`: `_load_decision_store` now requires `decisions` to be a list of dicts and, when present, `removals` a list of dicts; otherwise it returns `None` with the unreadable-store warning (C11).
- `tests/test_export_subtitles.py`, `tests/test_render_readme_table.py`: added tests that uncommitted, staged and gitignored files in `SUBS_REPO` are untouched after a dry run, a failed show and a successful run; unsafe show-name cases; C11 non-object entries/removals; C12 comment; a successful publish leaves the user's branch usable and `git pull --ff-only` catches it up to the pushed commit; and a second publish builds on the remote tip when the local branch is behind. Updated prior publisher tests to the worktree design (remote assertions, user leftovers/temps untouched) without weakening assertions.
- `docs/AGENT-GUIDE.md`, `changelog.d/publisher-data-safety.md`: documented worktree isolation, show validation, local branch catch-up, and C11 store validation.

**Evidence (fix round):**

- Targeted suite: `PATH="$PWD/.venv/bin:$PATH" .venv/bin/python -m pytest tests/test_export_subtitles.py tests/test_render_readme_table.py -o addopts="" -q --disable-warnings` → `177 passed in 4.15s` (exit 0).
- Full suite: `PATH="$PWD/.venv/bin:$PATH" .venv/bin/python -m pytest -o addopts="" -q --disable-warnings` → `7538 passed, 1 skipped, 10 warnings in 66.69s` (exit 0).
- `procoder check` with the repository `.venv` first after formatting both this task file and `tests/test_export_subtitles.py`: 0 unformatted, 0 blocking.
- Local branch catch-up: a successful publish leaves `$SUBS_REPO` on its original branch and HEAD, clean and usable; `git pull --ff-only` fast-forwards it to the pushed commit (verified by `test_successful_publish_leaves_the_user_branch_usable_and_catches_up_with_pull`), and the next publish fetches the remote tip and builds on it (verified by `test_a_second_publish_builds_on_the_remote_tip_when_the_local_branch_is_behind`).
- Escalations: none.

## Review

381176d critic @ dubtitlerr-critic: REJECT, verdict file reviews/20261228-publisher-data-safety/critic-381176d.json
criteria 2/3 met; not met: 1 (Per-episode skipping and rollback tests pass (tests/test_export_subtitles.py: 129 passed), but three gaps allow inconsistent or failed-show data to be committed: (C1) render_readme_table.py reads a failed show's partial manifest and commits README.md advertising unpublished episodes; (C2) _restore_published_targets swallows OSError so a failed partial replace plus failed restore exits 0 with mismatched files; (C3) failed-show exclusion is lost after the run exits, so a later run omitting that show commits its dirty files.)

1. [C1] `tools/publish_subtitles.sh:97` — should-fix: render_readme_table.py runs over all *.json files in $SUBS_REPO/manifest, including a failed show's uncommitted partial manifest persisted before exit 1, and git add -A commits README.md while excluding subtitles/<show> and manifest/<show>.json. Reproduced with BadShow (1 episode on remote, 2 persisted before failure): rc=1, committed=['README.md', 'manifest/GoodShow.json', 'subtitles/GoodShow/Season 1/Good1.srt'], remote manifest/BadShow.json has len 1, remote README.md advertises 'BadShow | 2' and '3 episodes across 2 shows'. Skip README regeneration for failed shows (or render only from committed/succeeded manifests).
2. [C2] `tools/export_subtitles.py:229` — should-fix: _restore_published_targets swallows OSError (prints to stderr and returns normally). If os.replace(temp_xz, ass_xz_path) succeeds, os.replace(temp_srt, srt_path) raises OSError, and restoring the backup fails (e.g. EIO/ENOSPC on the subtitles dir while manifest dir stays writable), export_episode logs 'keeping existing published files' and returns None, plan_export retries restore (also swallowed) and counts skipped, and main() exits 0 with mismatched files on disk. publish_subtitles.sh then treats the show as succeeded and commits the torn .ass.xz with the old .srt and old manifest. Reproduced: rc=0, xz_matches_old=False (sha_disk=5b2dae518bec vs sha_manifest=9050edb373e2), srt_matches_old=True, manifest_unchanged=True. Propagate restore failure (or return non-zero) so the show is excluded from staging.
3. [C3] `tools/publish_subtitles.sh:124` — should-fix: Failed-show exclusion lives only in $failed_file for the current process and is removed by trap on exit. If run 1 fails on BadShow leaving partial subtitles/BadShow and manifest/BadShow.json dirty in $SUBS_REPO, and run 2 omits BadShow (e.g. targeted SHOWS=GoodShow rerun or show temporarily absent from MEDIA_ROOT), run 2's git add -A commits and pushes the leftover dirty files from the failed run. Reproduced: run1_rc=1, run2_rc=0, run2_committed=['manifest/BadShow.json', 'manifest/GoodShow.json', 'subtitles/BadShow/Season 1/Ep1.srt', 'subtitles/GoodShow/Season 1/Good1.srt']. Stage only paths for shows that succeeded in this run rather than git add -A.
4. [C4] `tools/publish_subtitles.sh:84` — nit: On exit 0, publish_subtitles.sh prints only tail -1 and lines matching _"warning:"_. Export errors such as 'export: skipping <stem>: <exc>' and 'export: cannot restore published file ...' do not contain 'warning:' and are swallowed from the publish log (reproduced: rc=0, stdout has only 'republish needed: 0 episode(s)', stderr=''). Also forward 'export:' lines (or include skipped count on the status line).
5. [C5] `tools/export_subtitles.py:910` — nit: plan_export calls _restore_published_targets(snapshot) unconditionally whenever export_episode returns None, rewriting unchanged published files (new temp file, replace, inode/mtime churn) even when export_episode returned None before touching disk (e.g. sidecar mismatch, missing stream, extraction failed, GitHub size limit). Reproduced: skipped=1, retained=1, inode_changed=True. export_episode already takes its own published_backup at line 654 and rolls back on replace/post-replace failure; avoid unconditional restore on early None return.
6. [C6] `tools/publish_subtitles.sh:62` — nit: Uses predictable temp path /tmp/dubtitlerr-publish-failed.$$ with ': >"$failed_file"' instead of mktemp. On a shared host a pre-existing symlink at that name would be truncated/written to. Use failed_file=$(mktemp).
7. [C7] `tools/export_subtitles.py:970` — nit: _load_decision_store checks isinstance(doc, dict) only, not that doc['decisions'] (when present) is a list. With {"decisions": null} or {"decisions": "oops"}, _load_decision_store returns the dict as loaded and episode_verdict_count raises TypeError per episode (reproduced: skipped=1, retained=1, existing partially_reviewed status kept). Validating doc.get('decisions', []) is a list would return None with a clear warning instead.

381176d reviewer @ dubtitlerr-reviewer: REJECT, verdict file reviews/20261228-publisher-data-safety/reviewer-381176d.json
criteria 2/3 met; not met: 1 (Per-episode skip/rollback and failed-show exclusion tests pass (129 passed in tests/test_export_subtitles.py), but three reproduced paths still commit inconsistent or failed-show data: (R1) failed restores are swallowed so a partial replace can be committed with exit 0 against an unchanged manifest; (R2) leftover dirty files from a failed run are committed by a later run omitting that show; (R3) README.md is rendered from a failed show's partial on-disk manifest and committed.)

1. [R1] `tools/publish_subtitles.sh:132` — should-fix: Failed-show exclusion is only in this process's $failed_file and is deleted on exit, while `git add -A` stages everything else dirty in $SUBS_REPO. Reproduced against a local bare remote: run 1 with SHOWS=BadShow exits 1 after export_subtitles.py writes partial subtitles/BadShow/... and manifest/BadShow.json; run 2 with SHOWS=GoodShow exits 0 and commits and pushes manifest/BadShow.json and subtitles/BadShow/Season 1/BadShow-Ep1.srt from the failed run (same if BadShow is temporarily absent from MEDIA_ROOT on a timer run). Stage only paths for shows that succeeded this run (or otherwise clean/quarantine failed-show leftovers).
2. [R2] `tools/export_subtitles.py:231` — should-fix: _restore_published_targets swallows OSError (prints and returns), and plan_export treats export_episode's None (including after a failed partial replace at line 685) as an ordinary skip: it retries the restore at line 910 (also swallowed), counts skipped and main exits 0. Reproduced with os.replace failing on the .srt replace and on subsequent restores: plan_export returned skipped=1, retained=1 and the .ass.xz on disk hashed to the NEW content while manifest .ass sha256 was unchanged (xz_matches_manifest=False). Because the show exits 0, publish_subtitles.sh stages and commits that mismatched .ass.xz. Propagate restore failure so main returns non-zero and the show is excluded.
3. [R3] `tools/publish_subtitles.sh:97` — should-fix: render_readme_table.py reads every manifest/*.json on disk, including a failed show's partial manifest written by persist before exit 1, and README.md is then staged by git add -A while subtitles/<show> and manifest/<show>.json are excluded. Reproduced with real render_readme_table.py and a local bare remote (BadShow failed with 3 entries persisted; remote previously had 1): rc=1, commit contained README.md and GoodShow files, remote manifest/BadShow.json still had 1 entry, but committed README advertised 'BadShow | 3' and '6 episodes across 2 shows'. Render from committed/succeeded manifests or skip failed shows in the table.

ed6d7da reviewer @ dubtitlerr-reviewer: PASS, verdict file reviews/20261228-publisher-data-safety/reviewer-ed6d7da.json
criteria 3/3 met

ed6d7da critic @ dubtitlerr-critic: REJECT, verdict file reviews/20261228-publisher-data-safety/critic-ed6d7da.json
criteria 2/3 met; not met: 1 (Prior findings C1/R3 (README from failed manifest), C2/R2 (swallowed restore OSError), and C3/R1 (unstaged dirty leftovers from a failed run) are fixed in ed6d7da5, and targeted tests pass (160 passed). However, three rollback/staging defects remain: (C8) run-start restore_publisher_paths unconditionally discards unrelated local edits in README.md, non-target shows, and gitignored files via git clean -fdxq even on dry runs (and wipes subtitles/ on unborn HEAD); (C9) pre-existing staged index entries (e.g. from a kill between git add and git commit, or manual staging) are not cleared by restore_publisher_paths and are committed by bare git commit, including failed-show and unrelated files; (C10) unvalidated SHOWS=.. passes :(literal)subtitles/.. to git clean -fdxq, deleting untracked/gitignored files across the whole repo root.)
prior findings: R1 fixed, R2 fixed, R3 fixed

1. [C8] `tools/publish_subtitles.sh:69` — should-fix: restore_publisher_paths runs unconditionally at run start (line 77) over subtitles, manifest, and README.md using git checkout -q HEAD and git clean -fdxq (note -x deletes gitignored files too), even on dry runs (PUBLISH_APPLY unset) and targeted SHOWS runs. Reproduced: (1) dry run with SHOWS=GoodShow wiped an uncommitted README.md edit outside shows-table markers (kept=False), reverted subtitles/OtherShow/Season 1/OtherShow - S01E01.srt to head-other, and deleted gitignored subtitles/OtherShow/notes.ignored and manifest/local-notes/todo.txt; (2) on a repo with unborn HEAD, it deleted subtitles/Keep/Season 1/Keep - S01E01.srt. Drop -x from git clean, do not wipe README.md or unrelated shows at run start (especially on dry runs), and skip destructive cleanup when HEAD does not exist or scope rollback strictly to failed/dirty export outputs.
2. [C9] `tools/publish_subtitles.sh:204` — should-fix: restore_publisher_paths (git checkout HEAD plus git clean) neither unstages nor removes newly added files that exist in the git index but not in HEAD, and line 204 runs bare git commit without pathspecs (line 185 also counts all staged files). If a prior run is killed between git add (lines 167-178) and git commit, or a user has staged unrelated WIP, the next unattended run commits those staged files even when that show fails or is omitted. Reproduced: with notes.txt and subtitles/BadShow/Season 1/BadShow - S01E01.srt staged before running SHOWS='BadShow\nGoodShow' PUBLISH_APPLY=1 (BadShow exits 1), rc=1 and remote committed=['manifest/GoodShow.json', 'notes.txt', 'subtitles/BadShow/Season 1/BadShow - S01E01.srt', 'subtitles/GoodShow/Season 1/GoodShow - S01E01.srt']. Unstage only publisher-owned failed paths (or refuse/isolate pre-existing index changes) and commit only the succeeded pathspecs with git commit --only -- <paths>.
3. [C10] `tools/publish_subtitles.sh:108` — should-fix: $show from SHOWS is interpolated directly into restore_publisher_paths "subtitles/$show" "manifest/$show.json" without rejecting '.', '..', '/', or '\' (unlike export_subtitles.py's _unsafe_part). When SHOWS='..' and export fails, git cat-file -e 'HEAD:subtitles/..' fails so checkout is skipped, while git clean -fdxq -- ':(literal)subtitles/..' normalizes to the repo root and deletes every untracked and gitignored file in the checkout. Reproduced: rc=1, untracked-wip.txt at repo root exists=False. Validate each show name (reject empty, '.', '..', '/', '\') before touching git or paths.
4. [C11] `tools/export_subtitles.py:994` — nit: _load_decision_store checks isinstance(doc['decisions'], list) (fixing C7 for null/string), but not that elements are dicts. With {"decisions": ["not-a-dict"]}, _load_decision_store returns it as loaded and decisions.for_orig calls e.get('orig') (decisions.py:728), raising AttributeError per episode and skipping every episode (reproduced: loaded={'decisions': ['not-a-dict']}, raised AttributeError 'str' object has no attribute 'get'). Checking all(isinstance(x, dict) for x in doc['decisions']) and verifying 'removals' is a list of dicts when present would return None with a clear warning.
5. [C12] `tools/publish_subtitles.sh:32` — nit: Header comment says SHOWS accepts 'newline- or space-separated show directory names', but line 93 writes printf '%s\n' "$shows" >"$shows_file" and only splits on newlines (reproduced: SHOWS='ShowA ShowB' passes --show 'ShowA ShowB'). Update the comment to say newline-separated (show titles legitimately contain spaces such as 'One Pace').
