# fix(review): Apply queues the rebuild

Status: open
Created: 2026-12-24
Type: code
Review: full
Route: none
Issue: https://github.com/XenaRathon/DubTitlerr/issues/261
Assigned: coder (Freebuff, coders busy)
Reason: the user's review fixes silently never reach the video; rewrites media files.
Owns: review_server.py, review_apply.py, review_requests.py, merge_pass.sh, web/ (message only), tests/, docs/wiki (one line), changelog.d/, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-applyq, branch `fix/apply-queues-rebuild`
User decision (2026-12-23): fix rounds after rejections are pre-approved.

## Description

Read `~/work/code/.team/roles/coder.md`, `AGENTS.md`, `/home/xena/.agents/skills/test-driven-development/SKILL.md`, the issue above. Use the existing run-request queue (review_requests.py) rather than a new mechanism; check what a request of this kind does with LIBRARY_SWEEP=false, MERGE_WINDOW and MERGE_ROOTS. Both the new page and the old review page use handle_apply. Already-applied waiting episodes (loose dubtitle .srt, no stamp, no .ass) need a safe way to be picked up: propose it and implement only if it cannot touch anything else.

Test first. Gate: module and web tests, full suite once, `git diff --name-only origin/main | PATH=<venv>:$PATH procoder check --paths-from -` (venv /home/xena/work/code/DubTitlerr/.venv). One `## Result` heading, leave the evidence section empty, Conventional Commits, no AI trailers, don't push. Then `touch /home/xena/work/code/.team/notes/apply-queue.done`.

Added 2026-12-24 (from a check of the real library): the pick-up of already-applied waiting episodes must SKIP a loose dubtitle .srt that does not belong to the current video (its video is gone or was replaced by another release): never apply an old subtitle to a new release; test that case. A waiting episode whose text happens to match the video already may be rebuilt again (she pressed Apply); say in Result that it is.

## Acceptance criteria

- [ ] Applying an episode queues its rebuild with LIBRARY_SWEEP=false, and the merge pass processes it.
- [ ] The page reports a queued rebuild only when one was queued.
- [ ] Already-applied waiting episodes can be picked up, and a leftover .srt that does not belong to the current video is skipped.

## Evidence

## Result

1. What changed
   - `review_requests.py`: `queue_rebuild()` now records the exact episode stem relative to the show folder as `episode_path` (validated relative POSIX path, no traversal/control chars) in addition to the anchored episode filter. `_episode_filter_from_stem()` anchors the `SxxEyy` match at a non-word boundary (`(?<!\w)`) and consumes only contiguous multi-episode tokens immediately after the code (`E02`, `-E02`), ignoring title/tag text such as `Code01`, `Episode2`, `[E12]`, `[E1234567]` and `Boss01e02`; a filename with no usable code is refused. New `request_scope()` / `review_requests.py scope` reports whole-show requests as `show` and exact-target requests as `episode`; a malformed exact path is skipped, not widened to the whole show. `create()` dedups on `episode_path` too.
   - `merge_pass.sh`: with `LIBRARY_SWEEP` off it now calls `review_requests.py scope`. Historical show-only requests still scan the show folder; a request with `episode_path` scans only that exact episode's sidecar files (no show-folder walk), so a sibling episode's loose `.srt` is never repaired, signed or muxed. Done counts, stage-failure scan and backup pruning are scoped to the same targets.
   - `review_apply.py`: `--pickup-waiting` now exits `1` when any episode could not be queued (previously always `0`).
   - `review_server.py`: `handle_apply()` queues the exact-episode rebuild request after a successful Apply and returns `queued: true` with `request_id`, or `queued: false` with `queue_error`; a 409 identical pending request counts as queued. The old review page's alert uses `r.queued` so it says "rebuild queued" only when one was queued.
   - `web/src/review.ts`, `web/src/App.svelte` (earlier round): `applySummary()` reports "remux queued" only when the response has `queued: true`; otherwise it says the rebuild was not queued and gives `queue_error`.
   - `changelog.d/apply-queues-rebuild.md`, one line in `docs/wiki/Why-It-Works-This-Way.md`: documented the exact-episode target, anchored filter and CLI exit behaviour.

2. Behaviour with LIBRARY_SWEEP=false, MERGE_WINDOW and MERGE_ROOTS
   - `LIBRARY_SWEEP=false`: `merge_pass.sh` uses `request_scope`; an Apply rebuild request names the exact episode path, so only that episode is processed. A sibling holding an old-release loose `.srt` beside a newer video stays untouched (regression test asserts its bytes and absence of `.ass`, and that the call log contains only the target's repair/signs/mux). An end-to-end test still calls `handle_apply` then the real `merge_pass.sh` with `LIBRARY_SWEEP=false`; repair, signs and mux run for the queued episode.
   - `MERGE_WINDOW`: `container_run.sh` skips merge sweeps outside the window; the request stays queued and the exact episode is merged when the window opens. A done request is listed for 7 days.
   - `MERGE_ROOTS`: `_show_of()` takes the first path component under the matching `MERGE_ROOTS` root; the request is validated against `ANIME_ROOT`, so if roots differ and the show is not under `ANIME_ROOT` the result is `queued: false` with `queue_error`.
   - When `gen_loop.sh` drains the request it runs `prep_show` and `generate.py`; `generate.py` skips the episode as `already-srt` with the default `SKIP_IF_SRT=1`. If `SKIP_IF_SRT=0`, that request would re-transcribe it; this change does not alter that setting.

3. Already-applied waiting episodes
   - `review_apply.py --pickup-waiting ROOT --apply` walks only for loose `.eng.dubtitles.srt` stems and writes run-request JSON files through `review_requests.queue_rebuild()`; it never edits a subtitle, video, stamp or `.ass`.
   - It skips a loose `.srt` that does not belong to the current video: video missing (`no-video`) or newer than the `.srt` (`video-newer`, replaced release) is reported under `stale` and never queued. A waiting episode whose text happens to match its current video may be rebuilt again (the user pressed Apply); that is expected and acceptable.
   - `apply_episode()` also refuses to rewrite a loose `.srt` older than its video.

4. Evidence
   - Test-first round 2 (`9482eef`): new tests failed before the fix — exact `episode_path`/`request_scope` missing, `Code01`/`Episode2`/`[E12]`/`Boss01e02` widened the episode filter, overlong tag case refused, `episode_path` traversal accepted, sibling old-release `.srt` was repaired/signed/muxed, and `--pickup-waiting` returned 0 with an error. Contiguous `S01E01E02` / `S01E01-E02` tests passed before and after.
   - Fix commits: `73d8afe` (exact episode target, anchored parser, scope-aware merge pass, CLI exit), `3f54426` (merge `origin/main`), `acb4091` (test lint tidy).
   - Focused modules: `PATH=<venv>:$PATH python -m pytest -q tests/test_review_requests.py tests/test_review_server.py tests/test_review_apply.py tests/test_review_apply_role.py tests/test_review_routes_requests.py tests/test_merge_pass.py` — exit 0, all passed.
   - Full suite: `PATH=<venv>:$PATH python -m pytest -q` — exit 0 (`/tmp/applyq-full.log`; only pre-existing thread-exception warning in `tests/test_repair_transport_retry.py`).
   - Web: `cd web && npm test` — 127 passed, 0 failed, exit 0.
   - `ruff format --check` and `ruff check` on the changed Python files — clean.
   - Gate: `git diff --name-only origin/main | PATH="$HOME/work/code/DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -` — exit 0: 13 clean, 0 unformatted, 0 unchecked, 1 out of scope, 147 hygiene finding(s) (0 blocking) (`/tmp/applyq-gate3.txt`).

### Round 3 fix (rejection e1464bc)

1. What changed
   - `merge_pass.sh`: `run_prune()` now derives the show folder from the exact target as `./<show>` (first path component after stripping the leading `./`) and skips `.`/`./`, so a queued episode prunes only its show folder, never the library root. The per-episode repair, signs and mux calls remain on the exact episode stem.
   - `review_requests.py`: `_episode_relpath_from_stem()` anchors on the show folder under `anime_root` (passed by `queue_rebuild()`), keeping a subfolder named like the show in `episode_path`; the fallback takes the first show-named component instead of the last.
   - `tests/test_merge_pass.py`: new test records every path each step is called with for a queued episode: `--prune-backups ./Show`, repair `<target>.dubtitles.conf.json`, signs `<target>.eng.dubtitles.srt`, mux `--apply <target>.mkv`; sibling and other-show sidecars are untouched and no sibling `.ass`, `.done` or `.stages.json` appears.
   - `tests/test_review_requests.py`: new test queues an episode under `Show/Season 1/Show/` and asserts `episode_path` is `Season 1/Show/Ep - S01E05` and scope is `Show/Season 1/Show/Ep - S01E05`.
   - `changelog.d/apply-queues-rebuild.md`: noted show-scoped pruning and the nested show-name subfolder.

2. Evidence
   - Test-first commit `212a167` added the two failing tests alone. Before the fix, `PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" python -m pytest -q --disable-warnings --tb=short tests/test_merge_pass.py::test_sweep_off_a_queued_episode_keeps_every_step_path_within_its_episode_or_show tests/test_review_requests.py::test_queue_rebuild_keeps_a_subfolder_named_like_the_show_in_the_episode_path` -> `2 failed`: prune received `['--prune-backups', '.']` instead of `['--prune-backups', './Show']`, and `episode_path` was `Ep - S01E05` instead of `Season 1/Show/Ep - S01E05`.
   - Fix commit `645c7db`: the same two tests pass; the scoping test confirms every recorded invocation is `mux --prune-backups ./Show`, `repair ./Show/Season 1/Show - S01E05.dubtitles.conf.json`, `signs ./Show/Season 1/Show - S01E05.eng.dubtitles.srt`, `mux --apply ./Show/Season 1/Show - S01E05.mkv`, with sibling and other-show files unchanged.
   - Focused modules: `PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" python -m pytest -q --disable-warnings --tb=short tests/test_merge_pass.py tests/test_review_requests.py tests/test_review_apply.py tests/test_review_server.py tests/test_review_routes_requests.py tests/test_merge_pass_runtime_env.py tests/test_merge_pass_app_dir.py` -> exit 0 (289 tests).
   - Full suite: `PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" python -m pytest --disable-warnings --tb=no` -> exit 0, `6826 passed, 1 skipped, 2 warnings`.
   - Web: `cd web && npm test -- --run` -> exit 0, `127 passed, 0 failed`.
   - Merge `origin/main` (`d5b9a7d`, merge commit `3c93b9b`) before the final gate so the branch includes the bracketed-speech files; the worktree root also has an untracked `node_modules` symlink to `web/node_modules` so prettier resolves `prettier-plugin-svelte` when procoder checks the two `web/` paths.
   - Gate: `git diff --name-only origin/main | PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -` -> exit 0, `13 clean, 0 unformatted, 0 unchecked, 1 out of scope, 147 hygiene finding(s) (0 blocking)`.

3. Escalations
   - None.

### Round 4 fix (reviewer 1475d49 N1)

1. What changed
   - `merge_pass.sh`: after collecting exact-target show folders, `run_prune()` returns 0 when no target roots remain (`[ "$#" -gt 0 ] || return 0`), so an empty list never calls `mux.py --prune-backups` with no roots and never falls back to `MUX_ROOTS`.
   - `tests/test_merge_pass.py`: new parametrized test extracts `run_prune()` and runs it with no exact targets and with a vanished target folder; a stub `python3` logs any `mux.py --prune-backups` call, and the test asserts none is made.
   - `changelog.d/apply-queues-rebuild.md`: noted that pruning does nothing when no queued show folder remains.

2. Evidence
   - Test-first commit `a37e35b` added the test alone. Before the fix, `PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" python -m pytest -q --disable-warnings --tb=short tests/test_merge_pass.py::test_run_prune_with_no_collected_targets_does_nothing_and_never_falls_back_to_mux_roots` -> `2 failed`, each recording `.../app/mux.py --prune-backups` with no roots.
   - Fix commit `809219d`: the same test passes and the existing queued-episode scoping test still passes; `--prune-backups` is only called with `./Show`.
   - Focused tests: `PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" python -m pytest -q --disable-warnings --tb=short tests/test_merge_pass.py tests/test_review_requests.py` -> exit 0 (115 tests).
   - Full suite: `PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" python -m pytest --disable-warnings --tb=no` -> exit 0, `6852 passed, 1 skipped, 1 warning`.
   - Web: `cd web && npm test -- --run` -> exit 0, `127 passed, 0 failed`.
   - Gate: `git diff --name-only origin/main | PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -` -> exit 0, `13 clean, 0 unformatted, 0 unchecked, 1 out of scope, 147 hygiene finding(s) (0 blocking)`.

3. Escalations
   - None.

### Round 5 fix (critic 68a5578 S1 + N1)

1. What changed
   - `merge_pass.sh`: new `waiting_state()` (review_apply's own rule) and `is_exact_target()` helpers. In the stem loop, a stem named exactly by a request is skipped with a log line when its loose `.srt` is `video-newer` or `no-video`, so a release replaced between Apply and the merge window never receives the old subtitle. Scoped to exact targets; a library sweep's own stems keep their existing behaviour.
   - `review_apply.py`: `from repair import fits_card` moved inside `apply_episode()`, so `import review_apply` no longer loads the whole repair pipeline. The merge pass's `python3 -c "import review_apply; ..."` needs `waiting_state()` without `repair`, and the test harness's stub `APP_DIR` replaces `repair.py`.
   - `tests/test_merge_pass.py`: new end-to-end test — Apply queues, the video's mtime is moved an hour past the `.srt`, and the `LIBRARY_SWEEP=false` pass must make no repair/signs/mux call, leave the `.srt` bytes unchanged, write no `.ass`, and log the skip.
   - `tests/test_review_requests.py`: two guard tests for the N1 scoping rules — a second encode of the same `SxxEyy` under another name is a new request (201, not 409 `already_queued`), and `request_scope` drops an exact target under a whole-show request.
   - `changelog.d/apply-queues-rebuild.md`: noted the merge-pass re-check.

2. Evidence
   - Test-first commit `e2f54e9`: `test_sweep_off_skips_a_queued_episode_whose_video_was_replaced_after_apply` failed (the pass called `['repair Show - S01E05', 'signs Show - S01E05', 'mux Show - S01E05']`). The two `test_review_requests.py` tests pass on the current code: they pin the `episode_path` comparison and the show-supersedes-target filter that the critic found untested.
   - Fix commit `74edb26`: the replaced-video test passes; the existing `test_sweep_off_processes_an_applied_episode_when_apply_queued_its_rebuild`, the sibling-scoping and runtime-env tests still pass.
   - Focused modules: `test_merge_pass.py test_merge_pass_runtime_env.py test_merge_pass_app_dir.py test_review_requests.py test_review_apply.py test_review_apply_role.py test_review_server.py test_review_routes_requests.py` -> exit 0 (295 tests).
   - Full suite: `PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" python -m pytest -q` -> exit 0 (6931 tests collected, 0 failed).
   - Web: `cd web && npm test` -> 127 passed, 0 failed.
   - `ruff format --check` / `ruff check` clean on `review_apply.py` and the two test files; `sh -n merge_pass.sh` clean.
   - Merged `origin/main` (`4632dea`) before the final gate so the scoped diff no longer lists files this branch never had.
   - Gate: `git diff --name-only origin/main | PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -` -> exit 0, `13 clean, 0 unformatted, 0 unchecked, 1 out of scope, 148 hygiene finding(s) (0 blocking)`.

3. Escalations
   - The critic's S1 note that the same replaced-video gap exists for a library sweep's own loose `.srt` is left as-is: the guard is scoped to exact (Apply-queued) targets, which is the unattended path this change created, and widening it changes existing sweep behaviour.

### Round 6 fix (reviewer 6fb7e7c N1-N3 + brief items 3-4)

1. What changed
   - `merge_pass.sh`: `waiting_state()` now fails closed — an unreadable check returns `unknown` and the stem is skipped with a log line (the `unknown)` case), matching `delivery_state`/`stage_failure`/`has_record`. The request scope is read on every pass, not only with `LIBRARY_SWEEP` off, so `_exact_targets` and the recorded identities are populated for a default library sweep and the guard applies to an Apply-queued episode there too. New `recorded_identity()` looks up the recorded `"size mtime_ns"` for the stem.
   - `review_requests.py`: `queue_rebuild()` records the video's `video_size` and `video_mtime_ns` (validated in `validate()`, persisted in `create()`, accepted keys extended). `request_scope_details()` (used by the `scope` CLI, now three tab-separated fields) carries each exact target's recorded `"size mtime_ns"`; `request_scope()` is unchanged for existing callers. `_video_identity()` imports `common.find_video` lazily so the standalone request CLI does not pull in pysubs2.
   - `review_apply.py`: `waiting_state(stem, expected_size=None, expected_mtime_ns=None)` returns `"replaced"` when both are given and the current video's size or `mtime_ns` differs — a replacement can carry an older mtime, so age alone cannot catch it. Without them (a legacy request) it falls back to the existing video-newer-than-the-.srt check. `queue_waiting()` records the identity when it queues (it goes through `queue_rebuild`).
   - `tests/test_merge_pass.py`: a replaced video is skipped in a default library sweep; a broken `review_apply` import fails closed; a replacement with an older mtime but a different size is skipped; a legacy request without an identity still runs; a legacy request whose video is newer is skipped by the mtime check.
   - `tests/test_review_requests.py` / `tests/test_review_apply.py`: `queue_rebuild` and the pick-up record the identity.
   - `changelog.d/apply-queues-rebuild.md`: updated.

2. Evidence
   - Test-first commit `328dcdc`: the three new merge_pass tests failed (the pass called repair/signs/mux on the replaced episode) and `test_queue_rebuild_records_the_video_identity_for_the_merge_pass` failed with `KeyError: 'video_size'`. The legacy-request tests pass on the current code (guards).
   - Fix commit `857092a`, formatter `5124dda`, merges `6a8705e` and `c909853` (origin/main).
   - Focused modules: `test_merge_pass.py test_merge_pass_runtime_env.py test_merge_pass_app_dir.py test_review_requests.py test_review_apply.py test_review_apply_role.py test_review_server.py test_review_routes_requests.py` -> exit 0 (302 tests).
   - Full suite: `PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" python -m pytest -q` -> exit 0 (6975 tests collected, 0 failed).
   - Web: `cd web && npm test` -> 127 passed, 0 failed.
   - `ruff format --check` / `ruff check` clean on the changed Python files; `procoder format merge_pass.sh` clean; `sh -n merge_pass.sh` clean.
   - Merged `origin/main` (`6a8705e`, then `c909853` as main advanced) before the final gate.
   - Gate: `git diff --name-only origin/main | PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -` -> exit 0, `13 clean, 0 unformatted, 0 unchecked, 1 out of scope, 151 hygiene finding(s) (0 blocking)`.

3. Escalations
   - None.

### Round 7 fix (reviewer 9a8aa4b S1)

1. What changed
   - `review_requests.py`: `_scope_entries` no longer overwrites `identities[target]` in scan order. It ranks each request — a pending/running request (in `requests/`) beats a completed one (in `done/`), and within the same source the newest `created_at` wins — and keeps the best. A finished request can no longer overwrite a newer pending Apply's identity, so a re-Apply after a replacement is no longer silently skipped by an older done request.
   - `tests/test_review_requests.py`: `test_request_scope_prefers_a_pending_identity_over_a_done_one` (parametrized both orders: pending newer, and done newer) and `test_request_scope_uses_the_newest_done_identity_when_no_pending_one_exists`.
   - `changelog.d/apply-queues-rebuild.md`: noted the precedence.

2. Evidence
   - Test-first commit `69dd939`: all three tests failed (the pending+done case returned the done identity `100 111`; the newest-done case returned whichever scandir order came last).
   - Fix commit `2679ba9`.
   - Focused modules: `test_review_requests.py test_review_apply.py test_review_server.py test_merge_pass.py test_merge_pass_runtime_env.py test_merge_pass_app_dir.py` -> exit 0 (296 tests).
   - Full suite: `PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" python -m pytest -q` -> exit 0 (6978 tests collected, 0 failed).
   - `ruff format --check` / `ruff check` clean on `review_requests.py` and the test file.
   - Gate: `git diff --name-only origin/main | PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -` -> exit 0, `13 clean, 0 unformatted, 0 unchecked, 1 out of scope, 152 hygiene finding(s) (0 blocking)`.

3. Escalations
   - The gate's test step runs the full suite. A pre-existing flaky test from origin/main (`tests/test_asr_gemini.py::test_a_redirect_is_refused_and_the_target_never_receives_the_key`) failed once during this round and passed on re-run; it is unrelated to this change and does not touch the reviewed files.

### Round 8 fix (critic 51452b2 S1 + identity siblings)

1. What changed
   - `review_requests.py`: `create()` pending dedup now also compares `video_size` and `video_mtime_ns`, so a repeat Apply on the same video still returns 409 with the existing id while a re-Apply after a release replacement queues a new request carrying the current identity instead of being absorbed by an old pending request whose identity the merge pass skips as `replaced`. Both identity fields are compared independently, and a legacy/missing-identity pending request cannot absorb a new identity-bearing one. `request_scope_details()` gains `include_superseded=True` and the `guard` CLI command reports every exact target with its recorded identity even when a whole-show request covers its show; the default `scope` output still reports the show once. `queue_rebuild()` docstring updated.
   - `review_apply.py`: `queue_waiting()` reads recorded identities (including superseded exact targets) and passes them to `waiting_state()`, so pick-up skips a loose `.srt` whose video no longer matches the identity an earlier request recorded (`replaced`, listed under `stale`) even when the replacement has an older mtime; with no recorded identity it keeps the `video-newer`/`no-video` fallback.
   - `merge_pass.sh`: reads the `guard` scope into `_guarded_targets`/`_exact_identities`, so an Apply-queued stem found while walking a show that also has a whole-show request still gets the recorded-identity check before repair, signs or mux.
   - `changelog.d/apply-queues-rebuild.md`: noted the identity-aware dedup, whole-show guard and pick-up skip.

2. Evidence
   - Test-first commits: `c34b277` (4 new cases failed: re-Apply after older-mtime replacement returned 409 for the old request; changing only `video_size` returned 409; changing only `video_mtime_ns` returned 409; a request with no identity absorbed one with it; and a second `handle_apply` reused the old request id) and `220c52d` (`include_superseded` was an unexpected keyword; pick-up counted the stale episode as `waiting: 1` instead of skipping it; a whole-show request left the exact target unguarded and the merge pass ran repair/signs/mux on the replaced video).
   - Fix commit `db94878`; the added regression cases pass.
   - Focused modules (`test_review_requests.py test_merge_pass.py test_review_apply.py test_review_apply_role.py test_review_server.py test_review_routes_requests.py test_merge_pass_runtime_env.py test_merge_pass_app_dir.py`): `315 passed in 49.34s`.
   - Full suite (`PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" pytest -o addopts="" -q --disable-warnings`): `6996 passed, 1 skipped, 3 warnings in 419.22s`.
   - Web: `cd web && npm test -- --run` -> `127 pass, 0 fail`.
   - `ruff format --check` and `ruff check` clean on the changed Python files; `sh -n merge_pass.sh` clean.
   - Gate (`git diff --name-only origin/main | PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -`): exit 0, `13 clean, 0 unformatted, 0 unchecked, 1 out of scope, 152 hygiene finding(s) (0 blocking)`.

3. Escalations
   - None.

### Round 9 cutback (reviewer f967e07 REJECT: remove replaced-video identity)

1. What changed
   - `review_requests.py`: removed the video identity mechanism from requests. `video_size` and `video_mtime_ns` are no longer accepted (`ALLOWED_BODY_KEYS` and `validate()` reject them), written by `create()`, or compared by pending dedup; `_video_identity()` and its call in `queue_rebuild()` are gone. `_scope_entries()` / `request_scope()` return only `(kind, value)` with no identity, no pending-vs-done identity ranking and no `request_scope_details()`; the `scope` CLI prints two columns, `guard` is gone, and a new read-only `targets` CLI lists exact episode targets (including those superseded by a whole-show request) so merge_pass can apply the non-identity video-vs-srt age check there. Dedup still compares `episode_path` (the N1 scoping fix). Legacy request files still readable with old identity fields are ignored.
   - `review_apply.py`: `waiting_state(stem)` is the mtime/state check only (`waiting`/`not-waiting`/`stamped`/`has-ass`/`no-video`/`video-newer`); the expected size/mtime arguments and the `replaced` result state are deleted. `queue_waiting()` no longer reads recorded identities from requests and never marks a loose `.srt` stale as `replaced`; it keeps the `video-newer`/`no-video` skip and never queues those. `apply_episode()` keeps its refusal to rewrite a `.srt` older than its video.
   - `merge_pass.sh`: removed `_exact_identities`, `_guarded_targets`, `recorded_identity()`, the identity `guard` scope read and the `replaced` log/case branch. It still reads `scope` on every pass, scans exact episode targets only (sibling sidecars untouched), calls `waiting_state "$stem"` as the age check (`video-newer`/`no-video`/`unknown` skip), and loads `targets` so an Apply-queued episode keeps that age check during a default sweep and when a whole-show request covers its show. Pruning and done/stage counting remain scoped as before.
   - `tests/test_review_requests.py`, `tests/test_review_apply.py`, `tests/test_merge_pass.py`: test-first commit `5e1664a` replaced identity expectations with absence/ignored-legacy expectations and S1 regressions: `queue_rebuild` writes no identity keys, repeat Apply after a video replacement dedups (409 same id), legacy identity fields are rejected by `validate()` and ignored by pending dedup/`scope`/`targets`, a legacy done request with an old identity does not skip a fresh `.srt` in `--pickup-waiting`, and fresh `.srt` after a newer replacement is processed by the merge pass while a newer video than `.srt` still skips as `video is newer` (both `LIBRARY_SWEEP=false` and default sweep, and under a whole-show request).
   - `changelog.d/apply-queues-rebuild.md`: removed the identity/replaced paragraphs; describes only exact-episode queuing, scoped pruning, the video-vs-srt age skip and the waiting pick-up. No docs wiki line changed in this cutback (the existing one line already says Apply queues a run request).

2. Identity pieces kept vs removed; probe
   - All identity recording/comparison and the `replaced` state are removed; no identity piece was kept. The one retained related behaviour is the pre-identity video-vs-srt age check (`waiting_state` `video-newer`/`no-video`, added in round 5 for critic-68a5578 S1 and required by acceptance criterion 3: never apply an old subtitle to a newer/missing video). It does not record or compare video identity: `git show origin/main:merge_pass.sh | grep -c waiting_state` is `0`, while the probe test `test_sweep_off_skips_a_queued_episode_whose_video_was_replaced_after_apply` passes with `skip: ... video is newer` and no repair/signs/mux calls. Legacy identity fields in a request are ignored by the same probe region (new tests above), which resolves reviewer S1 without #279's identity design.

3. Evidence
   - Test-first commit `5e1664a` (tests only): `PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" python -m pytest -q --disable-warnings --tb=short tests/test_review_requests.py tests/test_review_apply.py tests/test_merge_pass.py` failed 16 new/updated tests before implementation, including missing `request_scope_details` removal assertion, `scope` still 3 columns, `targets` unknown command, `video_size`/`video_mtime_ns` still recorded/accepted, repeat Apply after replacement returned 201, legacy pending identity did not dedup, pickup skipped fresh `.srt` as `replaced`, merge_pass logged `replaced` instead of `video is newer`, and whole-show/default-sweep/legacy identity tests failed.
   - Fix commit `5c20bfd` (code + changelog): the same focused modules now pass.
   - Focused modules (test_review_requests, test_review_apply, test_review_apply_role, test_review_server, test_review_routes_requests, test_merge_pass, test_merge_pass_runtime_env, test_merge_pass_app_dir): `PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" pytest -o addopts="" -q --disable-warnings tests/...` -> **314 passed in 47.83s**.
   - Full suite: `PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" pytest -o addopts="" -q --disable-warnings` -> **exit 0: 6995 passed, 1 skipped, 2 warnings in 383.68s**.
   - Web: `cd web && npm test -- --run` -> **127 pass, 0 fail**.
   - `shellcheck merge_pass.sh` and `sh -n merge_pass.sh` -> exit 0; `procoder format` clean on `review_apply.py`, `review_requests.py`, `review_server.py`, `merge_pass.sh`.
   - Gate: `git diff --name-only origin/main | PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -` -> exit 0, `13 clean, 0 unformatted, 0 unchecked, 1 out of scope, 153 hygiene finding(s) (0 blocking)`.

4. Escalations
   - None. The branch stays inside `Owns`; not pushed.

### Round 10 CodeQL fix (path containment)

1. What changed
   - `common.py`: added the shared `contain_under(root, path)` helper both this branch and the `.MKV` branch can merge against: it refuses empty paths, dot segments (allowing only a leading `./`) and invalid paths lexically, resolves both root and path with `os.path.realpath`, requires `real_path.startswith(real_root + os.sep)`, and returns the resolved path; outside paths raise `ValueError("refusing a local path outside the library root")`. The other branch was read first; it had no `contain_under` in `common.py` yet, so the helper is defined here under that exact name and signature.
   - `review_apply.py`: `waiting_state(stem, root=None)` now resolves the stem and every `.srt`/stamp/`.ass` path through `common.contain_under` (via `_library_roots`/`_contained_roots`) before `os.path.exists`, `find_video` and `os.path.getmtime`; `root` defaults to configured `MERGE_ROOTS`, then `review_server.ROOTS`, then `/data/Media/Anime Library`. `queue_waiting` passes its `root` and records refused stems under `errors` instead of queueing them; `apply_episode(..., root=None)` passes its root and returns an `error` for a refused path; `main` passes the sweep root (or the target's directory for a single episode).
   - `merge_pass.sh`: waits with `"$ROOT"` as the library root: `waiting_state "$stem" "$ROOT"` calls `review_apply.waiting_state(sys.argv[1], sys.argv[2])`.
   - `tests/test_review_apply.py`, `tests/test_review_remove_line.py`: added tests for a path outside the library, a sidecar symlink resolving outside the library, dot-segment traversal, the queue sweep reporting the refused escape, and `common.contain_under` returning the resolved in-root path; set `MERGE_ROOTS` to each test's `tmp_path` for the pre-existing direct `apply_episode`/`waiting_state` tests.

2. Evidence
   - Test-first commit `cd4eed47` (tests only) failed before the fix: `waiting_state` rejected the new `root` argument with `TypeError`, `queue_waiting` recorded no error for the escaping sidecar symlink (it skipped as `no-video`), and `contain_under` was absent. Fix commit `236df025` made the new tests pass.
   - Targeted tests: `PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" python -m pytest -o addopts="" -q --disable-warnings tests/test_review_apply.py tests/test_review_remove_line.py` -> `78 passed in 0.46s`; `tests/test_review_server.py tests/test_merge_pass.py tests/test_merge_pass_runtime_env.py tests/test_merge_pass_app_dir.py` -> `185 passed in 40.75s`.
   - Full suite: `PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" python -m pytest -q --disable-warnings` -> exit 0; `--collect-only -q` reports 7001 collected (5 added tests on top of the 6995-passed/1-skipped baseline).
   - `procoder format` on `common.py`, `review_apply.py`, `merge_pass.sh` and the changed test files -> clean; `shellcheck merge_pass.sh` and `sh -n merge_pass.sh` -> exit 0.
   - Gate: `git diff --name-only origin/main | PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -` -> exit 0: `15 clean, 0 unformatted, 0 unchecked, 1 out of scope, 174 hygiene finding(s) (0 blocking)`.
   - Unverified locally: CodeQL cannot run in this workspace; the five flagged expressions now operate only on paths returned by `common.contain_under`, matching the realpath-then-prefix guard accepted on the subtitle-download branch (`subtitle_download._contained`).

3. Escalations
   - None. Branch `fix/apply-queues-rebuild` is committed locally and not pushed; untracked `node_modules` symlink remains unstaged.

### Round 11 web formatting fix (CI review-ui)

1. What changed
   - `web/src/App.svelte`: ran Prettier 3.10.3 from the pinned lockfile; it joined the `<del>` and `<ins>` line breaks in the diff view (2 insertions, 4 deletions). No behaviour changes.
   - Verified the worktree's shared `web/node_modules` symlink was stale (Prettier 3.9.10, missing `@fontsource/*`), so ran `npm ci` from `web/package-lock.json` first to match CI before reproducing the format:check failure.

2. Evidence
   - `cd web && npm run format:check && npm run check && npm test && npm run build`: exit 0; Prettier reports all matched files use Prettier style; svelte-check 0 errors/0 warnings; node tests 127 pass, 0 fail; Vite build succeeded in 1.63s.
   - Commit `abd1e953` (`chore(web): format App.svelte with prettier`); not pushed. `procoder check` on the staged file: exit 0 (0 blocking).

### Round 12 symlink containment (lexical helper + root slash)

1. What changed
   - `common.py`: replaced `contain_under(root, path)` with the lexical version from `DubTitlerr-mkv` (`06067d7d`, plus the root-slash fix in `fe6cc257`), byte-identical after `.team/notes/mkv-root.done`: dot segments refused lexically, root and path normalized with `os.path.abspath` (symlinks deliberately not resolved), prefix is `abs_root` when it already ends with `os.sep` (root `/`) else `abs_root + os.sep`, and the normalized path is returned only when it starts with that prefix.
   - `tests/test_review_apply.py`: added symlink tests for a symlinked season folder (waiting state and `apply_episode` reopen), a symlinked video (waiting state), a sidecar symlink inside the library (waiting state and pickup queue), lexical `contain_under` results for symlinks, `contain_under("/", "/anime")` / `/anime/episode.mkv`, and a top-level-folder video under root `/`. The existing outside-path and dot-segment refusal tests remain.
   - Probe before the fix: a symlinked season folder raised `ValueError: refusing a local path outside the library root`; a symlinked video already returned `waiting` on Apply (its `find_video` does not resolve the video symlink); a sidecar symlink was refused. After the lexical helper all pass.

2. Evidence
   - Test-first commits `24856644` and `2433d53a` failed before the helper change: 5 failed (sidecar symlink waiting/queue, lexical helper, symlinked season folder waiting, `apply_episode` through a symlinked season folder) and both root-slash tests failed; the symlinked-video test passed before and after.
   - Fix commit `95e30005`; `contain_under` compared byte-for-byte with `DubTitlerr-mkv/common.py` at HEAD after `.team/notes/mkv-root.done` -> identical.
   - Focused tests: `PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" python -m pytest -o addopts="" -q --disable-warnings tests/test_review_apply.py tests/test_review_remove_line.py tests/test_merge_pass.py tests/test_merge_pass_runtime_env.py tests/test_merge_pass_app_dir.py tests/test_review_server.py` -> `268 passed in 41.04s`.
   - Full suite: `PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" python -m pytest -o addopts="" -q --disable-warnings` -> exit 0, `7005 passed, 1 skipped, 2 warnings in 352.18s`.
   - Web: no web files touched; `cd web && npm run format:check` -> exit 0 (all matched files use Prettier style).
   - Gate: `git diff --name-only origin/main | PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -` -> exit 0: `15 clean, 0 unformatted, 0 unchecked, 1 out of scope, 174 hygiene finding(s) (0 blocking)`.
   - Unverified locally: CodeQL is unavailable in this workspace; the helper is the lexical abspath-then-prefix form shared byte-for-byte with the `.MKV` branch.

3. Escalations
   - Note for the lead: Apply's directory sweeps (`queue_waiting` and `_walk` use `os.walk` without `followlinks`) and `review_webhooks.resolve_show`'s realpath check still skip an episode whose _season folder itself_ is a symlink to another disk; the containment fix makes direct stem lookups (`waiting_state`, `apply_episode`) serve that layout, but a pickup sweep does not discover it. This was pre-existing and is outside the `contain_under` change; if the symlink-library layout is required for sweeps, it needs a separate follow-up.

### Round 13 merge fix/uppercase-ext

1. What changed
   - Merged `fix/uppercase-ext` into `fix/apply-queues-rebuild` in commit `0635ac6a`.
   - `common.py`: resolved the `find_video` conflict by taking the `fix/uppercase-ext` version, which keeps both behaviours (case-insensitive `.MKV`/video lookup with lexical `contain_under` containment, while the Apply paths use the same single `contain_under(root, path)` helper); verified `git diff fix/uppercase-ext -- common.py` is empty, so `contain_under` is byte-identical to the fixed branch.
   - `merge_pass.sh`: auto-merged cleanly, keeping Apply's `waiting_state "$stem" "$ROOT"` call and `fix/uppercase-ext`'s `common.find_video` mux lookup plus uppercase-extension handling.
   - `tests/test_merge_pass.py`: kept both test sets — the Apply sweep/pickup/rebuild tests and the `fix/uppercase-ext` uppercase `.MKV` mux tests — removing the conflict markers and leaving Prettier/Ruff-clean spacing.

2. Evidence
   - `PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" python -m pytest -o addopts="" -q --disable-warnings tests/test_common.py tests/test_common_word_guard.py tests/test_merge_pass.py tests/test_merge_pass_runtime_env.py tests/test_merge_pass_app_dir.py tests/test_mux.py tests/test_mux_backup.py tests/test_mux_sub_source.py tests/test_review_apply.py tests/test_review_apply_role.py tests/test_review_requests.py tests/test_review_server.py tests/test_review_server_http.py` -> `657 passed in 51.51s`.
   - `sh -n merge_pass.sh` and `shellcheck merge_pass.sh` -> exit 0; `procoder format` clean for `common.py` and `tests/test_merge_pass.py`; `git diff --cached --check` clean before commit.
   - Only the requested focused tests were run; no full suite (brief says CI runs it). Merge commit is local and not pushed.

3. Escalations
   - None.

## Review

39fe370 reviewer @ code-reviewer: REJECT, verdict file reviews/20261224-apply-queues-rebuild/reviewer-39fe370.json
criteria 1/3 met; not met: 1 (handle_apply queues a run request and merge_pass.sh processes the episode with LIBRARY_SWEEP=false, but merge_pass.sh walks the entire show folder without filtering by the request's generate_only_re (see B1), and _episode_filter_from_stem can widen episode_re to unrelated episodes from title/tag text (see S1).), 3 (review_apply.queue_waiting() skips video-newer and no-video loose .srt files and writes only run requests, and apply_episode() refuses video-newer. However, once any episode in a show is queued, merge_pass.sh scans the whole show and muxes sibling old-release loose .srt files beside newer videos (verified live in B1).)

1. [B1] `merge_pass.sh:151` — blocker: With LIBRARY_SWEEP=false, merge_pass.sh calls review_requests.py shows (show folder names only) and walks the entire ./$_show directory with no generate_only_re filter and no video-newer guard. Verified live: applying Show - S01E05 while sibling Show - S01E01 holds an old-release loose .srt beside a newer video (no stamp, no .ass) causes merge_pass.sh to run ['repair Show - S01E01', 'signs Show - S01E01', 'mux Show - S01E01', 'repair Show - S01E05', 'signs Show - S01E05', 'mux Show - S01E05'] -- rewriting an unrelated episode's new video with an old-release subtitle. Scope LIBRARY_SWEEP=false merging to the requested episode(s) (or guard loose .srt against video-newer as well) and add a sibling-episode regression test.
2. [S1] `review_requests.py:534` — should-fix: _episode_filter_from_stem uses an unanchored SxxEyy search and then scans every E-number across the entire rest of the filename including title and release tags. Verified by probe: `'Show - S01E05 - Code01'` produces `episode_re=(?:[Ee]0*(?:5|1))(?!\d)` (matches S01E01 too); `'Show - S01E05 - Episode2'` matches S01E02; `'Show - S01E05 - Title [E12]'` matches S01E12; `'Boss01e02 - S02E05'` picks season=1 episodes 2|5; `'Show - S01E05 - Title [E1234567]'` is refused 400. Anchor the SxxEyy match at a non-word boundary and consume only contiguous multi-episode tokens immediately following match.end(), with tests for those cases.
3. [N1] `review_apply.py:293` — nit: The --pickup-waiting CLI always exits 0 even when out['errors'] is non-empty, which can mask failures when scripted.
4. [N2] `web/src/App.svelte:1038` — nit: Unrelated formatter line-wrapping changes on <del> (line 1038) and <ins> (line 1053).
5. [I1] `gen_loop.sh:238` — info: Because queue_rebuild writes a normal generate run request, gen_loop.sh also drains it: it runs prep_show (mine/acquire/verify) for the show and generate.py (which skips as already-srt with SKIP_IF_SRT=1, but would re-transcribe on GPU and overwrite the Apply .srt if SKIP_IF_SRT=0). Also, waiting_state's mtime heuristic cannot detect a replaced video whose mtime was preserved (e.g. cp -p or Sonarr 'Change File Date: None').
6. [I2] `tests/test_merge_pass.py:539` — info: Checks: git-ro HEAD equals 39fe3701d9fae344be0342b01e57ee21066a10c4; criteria_sha256 matches 820d6104...; git-ro status clean. Note: tests and code are combined in commit 2f7bb9e rather than a separate test-first commit. Focused pytest passed 249/249 (23.27s); node --test web/tests/review.test.mjs passed 9/9. Verified against origin/main copies of review_requests.py/review_apply.py/review_server.py: 13 failed, 1 passed, 235 deselected (the 1 pass is test_nothing_to_apply_queues_no_request). Full suite and procoder check were not re-run in this review.

e1464bc reviewer @ code-reviewer: REJECT, verdict file reviews/20261224-apply-queues-rebuild/reviewer-e1464bc.json
criteria 3/3 met

1. [S1] `merge_pass.sh:235` — should-fix: In run_prune(), _showdir="./${_target#./}" followed by _showdir="${*showdir%%/*}" strips from the first '/' and always evaluates to '.' (the entire library root), not './<Show>'. Verified live: with LIBRARY_SWEEP=false and only Show/Season 1/Show - S01E05 queued, merge_pass.sh runs 'mux.py --prune-backups .', pruning expired or low-space .dubtitlerr-orig backups across every other show in the library. Swap to \_showdir="${\_target#./}"; \_showdir="./${\_showdir%%/_}" and add a test asserting --prune-backups receives './Show', not '.'.
2. [N1] `review_requests.py:592` — nit: _episode_relpath_from_stem uses max(indexes) when matching the show folder name in stem. If a subfolder has the same name as the show (e.g. /media/Show/Season 1/Show/Ep - S01E05), it computes 'Ep - S01E05' instead of 'Season 1/Show/Ep - S01E05', so merge_pass.sh would silently miss the sidecar.
3. [I1] `merge_pass.sh:157` — info: Checks: git-ro HEAD equals e1464bcc7fc1fb1a891686cfc22bad14e328c5ae; criteria_sha256 matches 820d6104...; git-ro status clean; test-first commit 9482eef verified test-only (+151). Focused pytest passed 262/262 (24.66s). Verified round 2 review_requests/review_apply tests fail on 39fe370 (10 failed, 96 deselected). state_store.py came purely from origin/main merge 3f54426. Round 1 N2 (App.svelte formatting wrap on <del>/<ins>) remains unchanged as a harmless nit.

1475d49 reviewer @ code-reviewer: PASS, verdict file reviews/20261224-apply-queues-rebuild/reviewer-1475d49.json
criteria 3/3 met

1. [N1] `merge_pass.sh:249` — nit: If every queued exact-target show folder disappeared between line 170 and run_prune(), set -- leaves zero args and mux.py --prune-backups falls back to walking MUX_ROOTS; adding [ "$#" -gt 0 ] || return 0 closes that race.
2. [I1] `merge_pass.sh:235` — info: Checks: git-ro HEAD equals 1475d49145757061c9212bedbf0353deadee0504; criteria_sha256 matches 820d6104...; worktree has untracked node_modules symlink (not committed). Test-first commit 212a167 verified test-only (+87/-1); fix commit 645c7db strictly scoped. pytest test_merge_pass.py test_review_requests.py passed 113/113 (24.83s). Verified test_queue_rebuild_keeps_a_subfolder_named_like_the_show_in_the_episode_path fails on e1464bc:review_requests.py; shell check confirmed run_prune now yields ./Show (and ./Show with spaces) rather than '.' (e1464bc gave '.').

68a5578 reviewer @ code-reviewer: PASS, verdict file reviews/20261224-apply-queues-rebuild/reviewer-68a5578.json
criteria 3/3 met

1. [I1] `merge_pass.sh:255` — info: Checks: git-ro HEAD equals 68a557875630d316b56435d72786704ffd756970; criteria_sha256 matches 820d6104...; worktree has untracked node_modules symlink (not committed). Test-first commit a37e35b verified test-only (+36); fix commit 809219d touches only merge_pass.sh and changelog.d/apply-queues-rebuild.md. Both run_prune_with_no_collected_targets cases pass at HEAD (2 passed in 0.08s) and fail on 1475d49:merge_pass.sh (2 failed in 0.06s).

6fb7e7c reviewer @ reviewer: PASS, verdict file reviews/20261224-apply-queues-rebuild/reviewer-6fb7e7c.json
criteria 3/3 met

1. [N1] `merge_pass.sh:282` — nit: waiting_state() fails open (`|| echo "unknown"`), and the case statement only skips 'video-newer' and 'no-video', so if `import review_apply` fails or errors, the stem proceeds to assemble/mux. That contrasts with stage_failure(), has_record() and delivery_state(), which all fail closed; the comment says delivery_state still applies, but delivery_state() does not compare video-vs-srt mtime when there is no stamp.
2. [N2] `merge_pass.sh:347` — nit: is_exact_target() only matches when LIBRARY_SWEEP=false, because $_exact_targets is never populated when LIBRARY_SWEEP=true (the default). An Apply-queued episode whose video is replaced before a default library sweep is therefore not checked by waiting_state(). This matches critic-68a5578 S1's 'for exact targets (or every stem with no stamp)' option and is noted in the task file's Escalations.
3. [N3] `review_apply.py:120` — nit: merge_pass.sh re-checks review_apply.waiting_state(stem) (comparing video mtime > .srt mtime), not an Apply-time video size+mtime identity stored in the request. A replaced release with an older or equal mtime would still pass waiting_state(). This follows critic-68a5578 S1's suggested fix directly.
4. [I1] `merge_pass.sh:289` — info: Checks: git-ro HEAD equals 6fb7e7c5cf2b07ba268bb4f2301f9b7175bda3d7; criteria_sha256 matches 820d6104...; worktree has only untracked node_modules symlink before render. Commit structure: e2f54e9 test-only (+73), 74edb26 strictly scoped (merge_pass.sh, review_apply.py, changelog, minor formatting in the two test files), 4632dea pure origin/main merge, 6fb7e7c docs. Verified $_exact_targets always carries a trailing newline (line 172) and double-quoted "$1" in case escapes glob characters. sh -n merge_pass.sh exited 0. pytest (test_merge_pass, test_merge_pass_runtime_env, test_merge_pass_app_dir, test_review_requests, test_review_apply): 159 passed in 41.33s. Red-check on 68a5578:merge_pass.sh: test_sweep_off_skips_a_queued_episode_whose_video_was_replaced_after_apply fails calling ['repair Show - S01E05', 'signs Show - S01E05', 'mux Show - S01E05']. Mutants killed: drop_episode_path_dedup (1 failed), drop_show_supersedes (1 failed). Full suite and procoder check were not re-run in this review.

9a8aa4b reviewer @ code-coder2 (acting reviewer): REJECT, verdict file reviews/20261224-apply-queues-rebuild/reviewer-9a8aa4b.json
criteria 2/3 met; not met: 1 (The basic Apply -> queue -> merge pass path still works and the focused tests pass, but a newly queued Apply rebuild is silently skipped when a completed request for the same episode is still in requests/done within 7 days and the video was replaced: _scope_entries overwrites the pending request's recorded video identity with the done request's older identity (see S1).)

1. [S1] `review_requests.py:847` — should-fix: _scope_entries writes identities[target] for every scanned request across both requests/ and requests/done/ in arbitrary scandir order, with done scanned last. A completed request for the same episode therefore overwrites a newer pending request's identity. Concrete state: Apply episode A at 10:00 (request moves to done/ with video identity 100 111); video A is replaced (identity 200 999); user applies A again, creating a pending request with 200 999; scope scans rdir then done and returns ('episode', 'Show/Season 1/Show - S01E05', '100 111') (verified with request_scope_details probe). merge_pass.sh passes 100 111 to waiting_state, which returns 'replaced' against the current 200 999 video and skips the newly queued rebuild, so the Apply fix never reaches the video until the old done request ages out (7 days). Prefer pending/running identities over done identities (and newest request when several done entries match) instead of overwriting; add a pending+done different-identity test.

c5fe4af reviewer @ code-reviewer: PASS, verdict file reviews/20261224-apply-queues-rebuild/reviewer-c5fe4af.json
criteria 3/3 met

1. [I1] `review_requests.py:853` — info: Reviewer-9a8aa4b S1 is fixed as described above. Checks: git-ro HEAD = c5fe4afc86769756857551f9a2ab1bd1066635b2; criteria hash matches 820d6104...; branch commits 69dd939 (tests), 2679ba9 (fix; its test-file edits only reflow two asserts onto one line), bbe7001 and c5fe4af (task file). The merges aa7e94e, e480de2, 6fe2675 and eda4d34 show no combined-diff hunks, so they are clean merges of the already-reviewed partial-review-status work. Gate on the three branch files: 3 clean, 0 unformatted, 0 blocking.

51452b2 critic @ critic: REJECT, verdict file reviews/20261224-apply-queues-rebuild/critic-51452b2.json
criteria 2/3 met; not met: 1 (The normal Apply -> queue -> merge pass path works, and the round-7 precedence fix is real: 305 focused tests pass (42.87s), and reverting the rank logic fails the three round-7 tests. But when an identical pending request already exists with the identity of an earlier video, a second Apply after a release replacement is deduplicated onto that pending request: its old identity stays in scope, merge_pass calls waiting_state and gets 'replaced', and the episode is skipped. So for that sequence the merge pass does not process the rebuild the Apply just queued (S1).)
prior findings: reviewer-6fb7e7c/N1 fixed, reviewer-6fb7e7c/N2 fixed, reviewer-6fb7e7c/N3 fixed, reviewer-6fb7e7c/I1 confirmed, reviewer-9a8aa4b/S1 fixed, reviewer-c5fe4af/I1 confirmed, critic-68a5578/S1 fixed, critic-68a5578/N1 fixed, critic-68a5578/N2 confirmed, critic-68a5578/N3 confirmed, critic-68a5578/I1 confirmed

1. [S1] `review_requests.py:488` — should-fix: create()'s pending dedup compares show, season range, episode_re, episode_path and force but not the recorded video identity, so a pending request from an earlier video absorbs a new Apply for the replaced video and keeps its stale identity. State: Apply episode A (video identity 100 111) creates pending request P1; the release is replaced by one with an older or equal mtime (a normal Sonarr re-download; apply_episode's video-newer check does not block it) with identity 200 999; the user presses Apply again. queue_rebuild computes 200 999, create() finds P1 identical and returns 409 existing_id P1, so P1 keeps 100 111. handle_apply returns queued true already_queued and the page says 'rebuild queued'; request_scope_details reports 100 111; merge_pass passes that to waiting_state, which returns 'replaced' and skips the episode. Probe on a git-archive copy: first queue_rebuild 201, second 409 existing_id; scope ('episode', 'Frieren/Season 1/Frieren - S01E05', '100 ...'); waiting_state 'replaced'; _queue_rebuild returns {'queued': True, 'already_queued': True}. The Apply fix never reaches the video until P1 leaves requests/ (gen_loop drains it to done/ with the same old identity, so the scope still reports 100 111) and the user applies a third time, or the done request ages past 7 days and a default sweep picks the loose .srt up. The round-7 tests cover pending-vs-done precedence and newest done only, not a pending request whose identity predates the current video. Fix: include video_size and video_mtime_ns in the dedup comparison (the new pending request then wins by _scope_entries' newest-pending rank) or refresh the existing pending request's identity under the lock when it differs, and add a test with a pending old-identity request plus a re-Apply after an older-mtime replacement.
2. [I1] `review_requests.py:1` — info: Checks: git-ro HEAD = 51452b21a08284c57924820e2888b0de29c971d8, which is c5fe4af plus 4 task-file lines, so the reviewer's checks on c5fe4af cover the code; status clean apart from the untracked node_modules symlink; criteria hash 820d6104...; 69dd939 is test-only (+40), 2679ba9 changes review_requests.py and only reflows two asserts in the test file, bbe7001/c5fe4af/51452b2 touch the task file/changelog. Merge 9a8aa4b's combined diff is the task file only (its other listed files come from origin/main); aa7e94e, 6fe2675, eda4d34 and e480de2 have no combined-diff hunks. Focused pytest on a git-archive copy (test_review_requests, test_review_apply, test_review_apply_role, test_review_server, test_review_routes_requests, test_merge_pass, test_merge_pass_runtime_env, test_merge_pass_app_dir): 305 passed in 42.87s. node --test web/tests/review.test.mjs: 9 pass. Reverting the rank logic to plain overwrite fails the three round-7 tests. S1 probed as described there. App.svelte still carries the unrelated formatter wrap on the <del>/<ins> lines (reviewer-39fe370/N2, harmless). Full suite, web build and procoder check were not re-run by this critic.

f967e07 reviewer @ code-reviewer: REJECT, verdict file reviews/20261224-apply-queues-rebuild/reviewer-f967e07.json
criteria 3/3 met

1. [S1] `review_apply.py:128` — should-fix: waiting_state returns 'replaced' whenever the current video differs from the recorded identity, however new the .srt is. The recorded identity comes from any request in the last 7 days, done ones included (ranked below pending). So after an Apply's request is done, a subtitle generated fresh for a replacement release is treated as the old leftover. Probe on a git-archive copy: queue_rebuild for Show/Season 1/Show - S01E01 (video 100 bytes), mark_running, finish ok; replace the video (200 bytes, newer mtime); write a new .srt after it. request_scope_details gives '100 1700000000000000000'. waiting_state with that identity returns 'replaced'; without it, 'waiting'. queue_waiting reports it in stale with reason 'replaced' and would_queue is empty. The merge pass's is_exact_target/recorded_identity guard (merge_pass.sh:382-386) does the same during a library sweep: it logs 'video was replaced since Apply queued its rebuild' and skips the new release's subtitle on every pass until the done request is older than 7 days. Nothing wrong is delivered (fail-safe), but a re-downloaded episode goes up to a week without subtitles, and both messages tell the user the subtitle belongs to an old video when it does not. The merge-guard part has been there since round 7 (I passed c5fe4af without catching it). This round extends it to --pickup-waiting and to whole-show-superseded targets. Fix: apply the recorded identity only to a .srt written before the request finished (or before its created_at). A .srt newer than that is a later generate run, so fall back to the plain video-newer check. Or have done requests contribute their identity only while the .srt predates their finished_at. Add a test for this case in both pickup and the merge pass.
2. [N1] `merge_pass.sh:192` — nit: The guard loop appends every exact target to _exact_identities a second time, alongside the scope loop's entries, and skips the scope loop's `[ -d "./$_show" ]` check. Both entries come from the same identities map, so recorded_identity finds the same value whichever it reads first. This is harmless today, but if the two lists ever diverge (say guard gains its own ranking), the first match decides silently. Appending only targets the scope loop did not add would keep one source.
3. [I1] `.procoder/todo/20261224-apply-queues-rebuild.md:1` — info: Checks: git-ro HEAD = f967e073272340a59765fe3c6b279e2af8f5a2e2; criteria hash 820d6104... matches. Commits: c34b277 and 220c52d are tests only, db94878 is the fix, f967e07 is the task file. Sibling cases checked: create (dedup with and without identity, legacy request), scope (pending beats done, newest wins, superseded targets now guarded), pending vs done (rank unchanged), replaced video (older-mtime replacement caught by identity in both the merge pass and pickup). For the lead, from the round-check hook: this task file has 4 REJECT verdicts since the last user decision and 8 review verdicts in all; lead.md sends it to the user and asks for a split. S1 is fail-safe (it delays, it never mis-delivers). Whether to ship tonight with S1 as a follow-up issue is the user's call.

2d292bc reviewer @ code-reviewer: PASS, verdict file reviews/20261224-apply-queues-rebuild/reviewer-2d292bc.json
criteria 3/3 met

1. [N1] `merge_pass.sh:231` — nit: With LIBRARY_SWEEP on (the default), "$@" is '.', and an Apply's exact target is also in _exact_targets. list_done, list_sidecars and list_stages_nul then emit that stem twice: once from find and once from the exact list. list_sidecars is deduplicated by sort -u, but the counts are not. Probe: one ep.dubtitles.done, _exact_targets='./Show/S1/ep', `list_done .` gives 2 lines. So one delivered Apply rebuild logs 'muxed 2 new episode(s)' and MERGE_PASS_DONE new=2 total_done is inflated, and a failed exact target counts twice in 'MERGE PASS INCOMPLETE: N episodes'. Only log numbers are affected; the Plex refresh and COMPLETE/INCOMPLETE outcomes are unchanged. Fix: pipe each list through sort -u (sort -zu for the NUL list), or skip exact targets when "$@" is '.'.
2. [I1] `.procoder/todo/20261224-apply-queues-rebuild.md:1` — info: Checks: git-ro HEAD = 2d292bc4788e2e6e38e97ec1ad0158e4f3c12b90; criteria hash 820d6104... matches. 5e1664a is tests only, 5c20bfd removes the identity, 2d292bc is the task file. My f967e07 S1 (a done request's identity blocking a fresh .srt) is gone with the identity mechanism: waiting_state now compares only the .srt and video mtimes, so a .srt generated after a replacement reads as waiting. The gate lists 2 unchecked and 1 out of scope among the 14 changed files, none blocking.

eb5bf15 critic @ critic: PASS, verdict file reviews/20261224-apply-queues-rebuild/critic-eb5bf15.json
criteria 3/3 met
prior findings: reviewer-39fe370/B1 fixed, reviewer-39fe370/S1 fixed, reviewer-39fe370/N1 fixed, reviewer-39fe370/N2 confirmed, reviewer-39fe370/I1 confirmed, reviewer-39fe370/I2 confirmed, reviewer-e1464bc/S1 fixed, reviewer-e1464bc/N1 fixed, reviewer-e1464bc/I1 confirmed, reviewer-1475d49/N1 fixed, reviewer-1475d49/I1 confirmed, reviewer-68a5578/I1 confirmed, reviewer-6fb7e7c/N1 fixed, reviewer-6fb7e7c/N2 fixed, reviewer-6fb7e7c/N3 confirmed, reviewer-6fb7e7c/I1 confirmed, reviewer-9a8aa4b/S1 fixed, reviewer-c5fe4af/I1 confirmed, reviewer-f967e07/S1 fixed, reviewer-f967e07/N1 fixed, reviewer-f967e07/I1 confirmed, reviewer-2d292bc/N1 confirmed, reviewer-2d292bc/I1 confirmed, critic-68a5578/S1 fixed, critic-68a5578/N1 fixed, critic-68a5578/N2 confirmed, critic-68a5578/N3 confirmed, critic-68a5578/I1 confirmed, critic-51452b2/S1 fixed, critic-51452b2/I1 confirmed

1. [N1] `merge_pass.sh:210` — nit: Confirms reviewer-2d292bc/N1. With LIBRARY_SWEEP on (the default), "$@" is '.' and an Apply's exact target is also in _exact_targets, so list_done and list_stages_nul emit that stem twice. Probe: one ep.dubtitles.done makes list_done . print 2 lines. One delivered Apply rebuild logs 'muxed 2 new episode(s)' (merge_pass.sh:436), and one failed exact target counts twice in the failed-stage scan and in 'MERGE PASS INCOMPLETE: N episodes' (merge_pass.sh:447, 459, 471). list_sidecars is deduplicated by sort -u, so no stage runs twice; only log counts inflate, and COMPLETE/INCOMPLETE is unchanged. Fix: pipe through sort -u (sort -zu for the NUL list), or omit exact targets when "$@" is '.'.
2. [N2] `merge_pass.sh:235` — nit: New, mixed request scope under LIBRARY_SWEEP=false: run_prune returns after pruning "$@" whenever "$@" is non-empty, so the show folders of exact targets in _exact_targets are skipped. Probe on the copy: requests for whole-show ShowA plus exact ShowB/Season 1/ShowB - S01E01; merge_pass pruned ['./ShowA'] only while processing both, so ShowB's expired or low-space .dubtitlerr-orig backups are not pruned on any pass while ShowA's request is in scope (up to 7 days after it finishes). A single exact request does prune its show (test_sweep_off_a_queued_episode_keeps_every_step_path_within_its_episode_or_show passes). Fix: when "$@" is not '.', also add each _exact_targets show folder to the prune roots with the existing _seen dedup. No media is touched.
3. [I1] `.procoder/todo/20261224-apply-queues-rebuild.md:1` — info: Checks: git-ro HEAD = eb5bf156b0f120d4dc5993859c6446e9452e7168 matches REVIEW_SHA; criteria hash 820d6104... matches; git-ro status clean apart from the untracked node_modules symlink; reviewer-2d292bc checked 2d292bc and eb5bf15 adds only task-file lines. Commits since 51452b2: 5e1664a tests only, 5c20bfd identity removal, 2d292bc and eb5bf15 task file. Focused pytest on a git-archive copy (review_requests, review_apply, review_apply_role, review_server, review_routes_requests, merge_pass, merge_pass_runtime_env, merge_pass_app_dir): 314 passed; node --test web/tests/review.test.mjs: 9 passed (after linking the checkout's node_modules into the copy). Probes: pickup waiting/stale/skip classification; mixed show+exact prune; list_done duplicate count. Replaced-video identity is out of scope per the brief decision (#279), so reviewer-6fb7e7c/N3 and the identity part of reviewer-39fe370/I1 remain by design; reviewer-39fe370/N2 (App.svelte <del>/<ins> formatter wrap at 1038/1053) is still present and harmless. Full suite, web build and procoder check were not re-run by this critic; reviewer-2d292bc reports 0 blocking on the changed files and the coder's round-9 run reported 6995 passed, 1 skipped.

2d292bc reviewer @ code-reviewer: PASS, verdict file reviews/20261224-apply-queues-rebuild/reviewer-2d292bc.json
criteria 3/3 met

1. [N1] `merge_pass.sh:210` — nit: With LIBRARY_SWEEP on (the default), "$@" is '.', and an Apply's exact target is also in _exact_targets. list_done, list_sidecars and list_stages_nul then emit that stem twice: once from find and once from the exact list. list_sidecars is deduplicated by sort -u, but the counts are not. Probe: one ep.dubtitles.done, _exact_targets='./Show/S1/ep', `list_done .` gives 2 lines. So one delivered Apply rebuild logs 'muxed 2 new episode(s)' and MERGE_PASS_DONE new=2 total_done is inflated, and a failed exact target counts twice in 'MERGE PASS INCOMPLETE: N episodes'. Only log numbers are affected; the Plex refresh and COMPLETE/INCOMPLETE outcomes are unchanged. Fix: pipe each list through sort -u (sort -zu for the NUL list), or skip exact targets when "$@" is '.'.
2. [I1] `.procoder/todo/20261224-apply-queues-rebuild.md:1` — info: Checks: git-ro HEAD = 2d292bc4788e2e6e38e97ec1ad0158e4f3c12b90; criteria hash 820d6104... matches. 5e1664a is tests only, 5c20bfd removes the identity, 2d292bc is the task file. My f967e07 S1 (a done request's identity blocking a fresh .srt) is gone with the identity mechanism: waiting_state now compares only the .srt and video mtimes, so a .srt generated after a replacement reads as waiting. The gate lists 2 unchecked and 1 out of scope among the 14 changed files, none blocking.

eb5bf15 critic @ critic: PASS, verdict file reviews/20261224-apply-queues-rebuild/critic-eb5bf15.json
criteria 3/3 met
prior findings: reviewer-39fe370/B1 fixed, reviewer-39fe370/S1 fixed, reviewer-39fe370/N1 fixed, reviewer-39fe370/N2 confirmed, reviewer-39fe370/I1 confirmed, reviewer-39fe370/I2 confirmed, reviewer-e1464bc/S1 fixed, reviewer-e1464bc/N1 fixed, reviewer-e1464bc/I1 confirmed, reviewer-1475d49/N1 fixed, reviewer-1475d49/I1 confirmed, reviewer-68a5578/I1 confirmed, reviewer-6fb7e7c/N1 fixed, reviewer-6fb7e7c/N2 fixed, reviewer-6fb7e7c/N3 confirmed, reviewer-6fb7e7c/I1 confirmed, reviewer-9a8aa4b/S1 fixed, reviewer-c5fe4af/I1 confirmed, reviewer-f967e07/S1 fixed, reviewer-f967e07/N1 fixed, reviewer-f967e07/I1 confirmed, reviewer-2d292bc/N1 confirmed, reviewer-2d292bc/I1 confirmed, critic-68a5578/S1 fixed, critic-68a5578/N1 fixed, critic-68a5578/N2 confirmed, critic-68a5578/N3 confirmed, critic-68a5578/I1 confirmed, critic-51452b2/S1 fixed, critic-51452b2/I1 confirmed

1. [N1] `merge_pass.sh:210` — nit: Confirms reviewer-2d292bc/N1. With LIBRARY_SWEEP on (the default), "$@" is '.' and an Apply's exact target is also in _exact_targets, so list_done and list_stages_nul emit that stem twice. Probe: one ep.dubtitles.done makes list_done . print 2 lines. One delivered Apply rebuild logs 'muxed 2 new episode(s)' (merge_pass.sh:436), and one failed exact target counts twice in the failed-stage scan and in 'MERGE PASS INCOMPLETE: N episodes' (merge_pass.sh:447, 459, 471). list_sidecars is deduplicated by sort -u, so no stage runs twice; only log counts inflate, and COMPLETE/INCOMPLETE is unchanged. Fix: pipe through sort -u (sort -zu for the NUL list), or omit exact targets when "$@" is '.'.
2. [N2] `merge_pass.sh:235` — nit: New, mixed request scope under LIBRARY_SWEEP=false: run_prune returns after pruning "$@" whenever "$@" is non-empty, so the show folders of exact targets in _exact_targets are skipped. Probe on the copy: requests for whole-show ShowA plus exact ShowB/Season 1/ShowB - S01E01; merge_pass pruned ['./ShowA'] only while processing both, so ShowB's expired or low-space .dubtitlerr-orig backups are not pruned on any pass while ShowA's request is in scope (up to 7 days after it finishes). A single exact request does prune its show (test_sweep_off_a_queued_episode_keeps_every_step_path_within_its_episode_or_show passes). Fix: when "$@" is not '.', also add each _exact_targets show folder to the prune roots with the existing _seen dedup. No media is touched.
3. [I1] `.procoder/todo/20261224-apply-queues-rebuild.md:1` — info: Checks: git-ro HEAD = eb5bf156b0f120d4dc5993859c6446e9452e7168 matches REVIEW_SHA; criteria hash 820d6104... matches; git-ro status clean apart from the untracked node_modules symlink; reviewer-2d292bc checked 2d292bc and eb5bf15 adds only task-file lines. Commits since 51452b2: 5e1664a tests only, 5c20bfd identity removal, 2d292bc and eb5bf15 task file. Focused pytest on a git-archive copy (review_requests, review_apply, review_apply_role, review_server, review_routes_requests, merge_pass, merge_pass_runtime_env, merge_pass_app_dir): 314 passed; node --test web/tests/review.test.mjs: 9 passed (after linking the checkout's node_modules into the copy). Probes: pickup waiting/stale/skip classification; mixed show+exact prune; list_done duplicate count. Replaced-video identity is out of scope per the brief decision (#279), so reviewer-6fb7e7c/N3 and the identity part of reviewer-39fe370/I1 remain by design; reviewer-39fe370/N2 (App.svelte <del>/<ins> formatter wrap at 1038/1053) is still present and harmless. Full suite, web build and procoder check were not re-run by this critic; reviewer-2d292bc reports 0 blocking on the changed files and the coder's round-9 run reported 6995 passed, 1 skipped.

f65b8d4 reviewer @ code-reviewer: PASS, verdict file reviews/20261224-apply-queues-rebuild/reviewer-f65b8d4.json
criteria 3/3 met

1. [N1] `review_apply.py:357` — nit: The CLI derives root = os.path.dirname(a.target) for a single episode. Run from inside the season folder with a bare name (`review_apply.py 'Show - S01E01' --apply`), dirname is '', _library_roots('') filters it to [], and the Apply is refused with 'refusing a local path outside the library root'. Probe: waiting_state('Show - S01E01', '') from the season folder raises exactly that. Before this round the same command worked. The refusal is logged and counted, so nothing is lost silently, but the message is wrong for the case. Fix: os.path.dirname(os.path.abspath(a.target)).
2. [I1] `merge_pass.sh:291` — info: Not a regression: merge_pass passes the raw $ROOT. With a colon-list MERGE_ROOTS, waiting_state would treat 'a:b' as one root and refuse, so the stem prints 'skip: cannot tell ...'. merge_pass already does cd "$ROOT" (line 118) and cannot run with a multi-root list at all. _library_roots falls back to '/data/Media/Anime Library' without logging when neither MERGE_ROOTS nor review_server is present (only bare library callers). For the lead: the round-check hook reports 5 REJECT verdicts since the last user decision and 13 verdicts in the task file (split it). Checks: git-ro HEAD = f65b8d4e1211c5bd57f7c33171e0d8f055178e39; criteria hash 820d6104... matches; cd4eed47 is tests first, 236df025 is the fix, abd1e953 is the format change.

17a8f42 critic @ critic: PASS, verdict file reviews/20261224-apply-queues-rebuild/critic-17a8f42.json
criteria 3/3 met
prior findings: reviewer-39fe370/B1 fixed, reviewer-39fe370/S1 fixed, reviewer-39fe370/N1 fixed, reviewer-39fe370/N2 fixed, reviewer-39fe370/I1 confirmed, reviewer-39fe370/I2 confirmed, reviewer-e1464bc/S1 fixed, reviewer-e1464bc/N1 fixed, reviewer-e1464bc/I1 confirmed, reviewer-1475d49/N1 fixed, reviewer-1475d49/I1 confirmed, reviewer-68a5578/I1 confirmed, reviewer-6fb7e7c/N1 fixed, reviewer-6fb7e7c/N2 fixed, reviewer-6fb7e7c/N3 confirmed, reviewer-6fb7e7c/I1 confirmed, reviewer-9a8aa4b/S1 fixed, reviewer-c5fe4af/I1 confirmed, reviewer-f967e07/S1 fixed, reviewer-f967e07/N1 fixed, reviewer-f967e07/I1 confirmed, reviewer-2d292bc/N1 confirmed, reviewer-2d292bc/I1 confirmed, critic-68a5578/S1 fixed, critic-68a5578/N1 fixed, critic-68a5578/N2 confirmed, critic-68a5578/N3 confirmed, critic-68a5578/I1 confirmed, critic-51452b2/S1 fixed, critic-51452b2/I1 confirmed, reviewer-f65b8d4/N1 confirmed, reviewer-f65b8d4/I1 confirmed, critic-eb5bf15/N1 confirmed, critic-eb5bf15/N2 confirmed, critic-eb5bf15/I1 confirmed

1. [N1] `common.py:962` — nit: common.py is not in this task's Owns list, and the new contain_under(root, path) is byte-identical to the helper already on fix/uppercase-ext (commit 5750c3f0, now also in fix/stale-republish at common.py:1129). The merge is clean today (fix/stale-republish merged this branch as 4bb1a839), and the helper is what satisfies the CodeQL gate, so this is not a defect; the lead should add common.py to Owns at close and keep one owner for the helper.
2. [I1] `.procoder/todo/20261224-apply-queues-rebuild.md:1` — info: Checks: git-ro HEAD = 17a8f420e17ed3cc1d85ee03cb042313772d7053 matches REVIEW_SHA; criteria hash 820d6104... matches; git-ro status clean apart from the untracked node_modules symlink; reviewer-f65b8d4 checked f65b8d4, and diff f65b8d4..17a8f420 is the task file only (+5). Delta since eb5bf15: cd4eed47 tests only, 236df025 containment (common.py, merge_pass.sh, review_apply.py), abd1e953 prettier (App.svelte), the rest task file. Focused pytest on the git-archive copy: 444 passed in 42.19s. Reviewer-f65b8d4/N1 confirmed: review_apply.py:357 uses os.path.dirname(a.target); for a bare stem os.path.dirname('Show - S01E01') is '', _library_roots('') is [], so a single-episode run from the season folder is refused with 'refusing a local path outside the library root' (logged as REFUSED, CLI still exits 0 as before). Reviewer-f65b8d4/I1 confirmed: relative MERGE_ROOTS adds a second failure mode: merge_pass cd's to "$ROOT" then passes the raw relative "$ROOT", which resolves again inside the library and yields 'refusing a local path outside the library root' -> unknown -> skip for every exact target. common.contain_under('/', path) also refuses everything (real_root + os.sep is '//'), which no deployment config hits. sh -n and shellcheck merge_pass.sh exit 0. Full suite, web npm test, procoder check and CodeQL were not re-run by this critic.

97b2790 reviewer @ code-reviewer: PASS, verdict file reviews/20261224-apply-queues-rebuild/reviewer-97b2790.json
criteria 3/3 met
1. [N1] `review_apply.py:357` — nit: Carried from f65b8d4 and unchanged: the CLI's single-episode root is os.path.dirname(a.target). For a bare name run from the season folder that is '', and waiting_state('E - S01E01', '') still raises 'refusing a local path outside the library root' (probe at 97b2790), so that Apply is refused with a misleading message. Fix: os.path.dirname(os.path.abspath(a.target)).
2. [I1] `.procoder/todo/20261224-uppercase-extension.md:1` — info: The gate lists the merged-in upper-case task file as unformatted (procoder format would rewrite it). It is a task file, not code, and the same file merges to main from the upper-case branch, so format it there or on main. Unchanged from f65b8d4: the colon-string root from merge_pass with a multi-root MERGE_ROOTS is refused (merge_pass cannot run multi-root anyway). Checks: git-ro HEAD = 97b279084c07499dee5235b24417017a9f726209; criteria hash 820d6104... matches.
