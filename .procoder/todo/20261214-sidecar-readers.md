# fix: stage and repair-summary sidecars are read from where they are written (XenaRathon/DubTitlerr#48)

Status: closed 2026-12-14
Created: 2026-12-14
Type: code
Assigned: coder@claude sonnet (code-coder2)
Reason: an idle Claude coder; adopted for 0.4.0 from Jules-era issue #48 (user, 2026-12-14), because the sidecar default makes OUTPUT_ROOT setups more likely.
Issue: XenaRathon/DubTitlerr#48 (https://github.com/XenaRathon/DubTitlerr/issues/48)
Owns: common.py (path helpers; round 2 also read_text_build_version, read_stages/_stages_path read side, failed_stage), spec.md (the status read-budget line only, round 2), review_status.py, mux.py (sidecar readers only), repair.py (sidecar readers only), tests/test_sidecar_readers.py (new), tests/test_review_status*.py (additions only), .procoder/todo/20261214-sidecar-readers.md (Result only)
Checkout: /home/xena/work/code/DubTitlerr-sidecar-readers, branch `fix/sidecar-readers`, from origin/main d49f293

## Description

The spec is issue #48. Its line numbers are from 2026-11-05, so re-locate every one at d49f293 before you change anything. Read the issue with `gh issue view 48 -R XenaRathon/DubTitlerr`, but follow this task's House rules, not the issue's Jules notes.

1. **Readers use the writer's path.** The stage sidecar and the repair summary are written through `common.out_for()` (`_stages_path`; repair's summary writer) but read from the bare `stem + suffix` path:
   - in `review_status.py` (stages);
   - in `mux.py` (`_stages_ran`, the repair summary);
   - in `repair.py`.

   With `OUTPUT_ROOT` set, those reads miss. Make every reader use the same path function as its writer, adding a small `common` helper for the repair-summary path if none exists. Also check the other sidecar kinds the 0.4.0 work added (mux backup markers, run status) for the same mismatch, and list what you checked in Result.

2. **`review_status` stops re-implementing `common`.** Call `common.stale_tiers` and `common.failed_stage` instead of the local copies (which miss `muxed` and the size+mtime checks). If the status view deliberately differs anywhere, keep the difference explicit and say why in Result.
3. **Tests:**
   - with `OUTPUT_ROOT` set to a temp dir, sidecars written through the writers are found by each reader. This must fail on origin/main; show the run.
   - a status test for an episode whose stamp is stale only by size or mtime.

Out of scope: atomic JSON writes (#47, a later task) and anything else in `mux.py` or `repair.py`.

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

- [x] Every stage-sidecar and repair-summary reader resolves the same path as its writer; with `OUTPUT_ROOT` set, each reader finds what the writer wrote (test fails on origin/main, run pasted).
- [x] `review_status` uses `common.stale_tiers` and `common.failed_stage` (or documents a deliberate difference); a size/mtime-only stale stamp shows as stale (test).
- [x] The other 0.4.0 sidecar kinds were checked for the same mismatch (listed in Result).
- [x] Gate and suites pass (outputs pasted); `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

<!-- close-gate:begin sha256=1a22c6d578e4a2772efc15d008ae628379c2d402081cd8279948cd3e34c329c7 -->

Head: 0c4cdc83902bbdaa33e58d266b94a6445e078e1a
Criteria sha256: 0fdce1e4082f3192e004d2cc69675ced8e01c0dee4e743a662742b5f36f5cb0e

- reviewer: code-reviewer; review_sha 47e2197546bda4eb7df57cac8b886c9ab5cee451; verdict PASS; file /home/xena/work/code/.team/reviews/20261214-sidecar-readers/reviewer-47e2197.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info
- critic: critic; review_sha 4698f6909eabae11b829df365695be0907088a0d; verdict PASS; file /home/xena/work/code/.team/reviews/20261214-sidecar-readers/critic-4698f69.json; findings: 0 blocker, 0 should-fix, 0 nit, 2 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check       | Conclusion | URL                                                                                |
| ----------- | ---------- | ---------------------------------------------------------------------------------- |
| lint        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49394074297/job/152025801050 |
| osv-scan    | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49394074297/job/152025800319 |
| review-ui   | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49394074297/job/152025800920 |
| test (3.11) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49394074297/job/152025801057 |
| test (3.13) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49394074297/job/152025801043 |

<!-- close-gate:end -->

## Result

**Outcome: done.** Every stage-sidecar, repair-summary and qc reader now uses its writer's path. `review_status` decides staleness with `common.stale_tiers` and failure with `common.failed_stage`, with two documented differences. Commits on `fix/sidecar-readers`, not pushed:

- 8ba839f: tests first;
- 2bebfec: the fix.

**What changed**

- `common.py` (path helpers only):
  - `out_path(p)` maps a path onto OUTPUT_ROOT without creating anything; `out_for` now calls it and still creates the directory.
  - `REPAIR_SUMMARY_SUFFIX` and `repair_summary_path(stem, create=False)`: the writer passes `create=True` (out_for), and readers use out_path.
- `repair.py` (sidecar paths only):
  - the summary writer (`process`, formerly `out_for(stem + ".dubtitles.repair-summary.json")`) and the reader `prior_repairs` both use `repair_summary_path`.
- `mux.py` (`_stages_ran` only): the repair-summary check uses `repair_summary_path`. The qc read uses `out_path`, because `generate.py:681` writes qc through `out_for`; this was the same bug in the same function.
- `review_status.py`:
  - stages come from `common.read_stages` (the `_stages_path` writer path);
  - the repair summary comes from `common.repair_summary_path`;
  - failure comes from `common.failed_stage`;
  - staleness comes from `common.stale_tiers` when the video is found.
- `tests/test_sidecar_readers.py` (new, 6 tests). `MEDIA_ROOT`/`OUTPUT_ROOT` are patched on the module, because they are read at import time. Each test checks that the file landed under OUTPUT_ROOT and not beside the video, then asks the reader: status (stages and summary), `repair.prior_repairs`, and `mux._stages_ran` (summary and qc). It also checks the helper paths, that the read side creates no directory, and that nothing changes with OUTPUT_ROOT empty.
- `tests/test_review_status.py` (additions only, 3 tests): a real video plus a `common.write_stamp` stamp gives "muxed" (positive control). Changing only the size, or only the mtime (+5 s), gives "stale".

**Proof, per criterion**

1. **Readers use the writer's path.** On origin/main code, with the tests committed first, `python -m pytest -p no:cacheprovider -o addopts="" -q tests/test_sidecar_readers.py tests/test_review_status.py`:
   ```
   E       AssertionError: assert ('transcribed', 'unknown') == ('failed', 'b...-unreachable')
   E       AssertionError: assert ('transcribed', None) == ('repaired', 'm-1')
   E       AssertionError: assert 0 == 3
   E       AssertionError: assert {'repair': Fa..._merge': True} == {'repair': Tr...uation': True}
   E       AttributeError: module 'common' has no attribute 'repair_summary_path'
   E       AttributeError: module 'common' has no attribute 'repair_summary_path'
   E       AssertionError: assert 'muxed' == 'stale'
   E       AssertionError: assert 'muxed' == 'stale'
   FAILED tests/test_sidecar_readers.py::test_status_reads_the_stage_sidecar_where_write_stage_put_it
   FAILED tests/test_sidecar_readers.py::test_status_reads_the_repair_summary_where_repair_wrote_it
   FAILED tests/test_sidecar_readers.py::test_repair_prior_repairs_reads_its_own_summary
   FAILED tests/test_sidecar_readers.py::test_mux_stages_ran_sees_the_repair_summary_and_the_qc_sidecar
   FAILED tests/test_sidecar_readers.py::test_repair_summary_path_is_the_writers_path_and_the_read_side_creates_no_directory
   FAILED tests/test_sidecar_readers.py::test_without_output_root_every_reader_keeps_the_path_beside_the_video
   FAILED tests/test_review_status.py::test_a_stamp_stale_only_by_size_shows_as_stale
   FAILED tests/test_review_status.py::test_a_stamp_stale_only_by_mtime_shows_as_stale
   8 failed, 13 passed in 0.34s
   ```
   - The reader failures are the misses themselves: status reads `('transcribed', 'unknown')` where `write_stage` recorded `backend-unreachable`.
   - The two helper tests fail with `AttributeError` because the helpers didn't exist yet.
   - After the fix, the same command gives `21 passed`.
2. **`review_status` uses common.** `common.failed_stage` and `common.stale_tiers` replace the local copies. The size-only and mtime-only stale tests failed before the fix (`assert 'muxed' == 'stale'`) and pass now. The deliberate differences, all in code comments:
   - **No video found, or a stamp without numeric size/mtime:** the view keeps the version/mode answer rather than stale_tiers' "stale in both tiers". The view lists cached stems, and a missing video is no evidence the subtitle is out of date. The generate and mux passes, which act on staleness, still call stale_tiers. The existing `test_status_stages` fixtures have no video and expect "muxed", and that test may only be added to.
   - **A stamp already behind on a version or the mode** is stale without touching the video; stale_tiers gives the same answer.
   - **A stages sidecar holding a non-dict record** is not passed to `common.failed_stage`, which raises on one (see escalation 2), so the episode shows as unknown. This matches the existing `test_status_stages_file_with_a_non_dict_stage_value_is_just_an_unknown_stage`.
3. **Other sidecar kinds checked** (writer path → reader path):

   | Sidecar                 | Writer                       | Reader                         | Verdict                    |
   | ----------------------- | ---------------------------- | ------------------------------ | -------------------------- |
   | stages                  | `_stages_path` (out_for)     | status, read_stages            | fixed / match              |
   | repair summary          | out_for                      | status, mux, repair            | fixed                      |
   | qc                      | out_for (`generate.py:681`)  | mux `_stages_ran`              | fixed                      |
   | words                   | out_for                      | `read_words` (out_for)         | match                      |
   | conf                    | out_for                      | `unresolved.py` (out_for)      | match                      |
   | mux backup              | `mux.py:168`                 | `mux.py:229`, `:286`           | raw both sides             |
   | mux-recovery marker     | `mux.py:916`                 | `:234`, `:304`, `:740`, `:940` | raw both sides             |
   | stamp `.dubtitles.done` | `mux.py:954`                 | callers                        | raw both sides             |
   | `.dubtitles.fail`       | `generate.py:961`            | status, generate               | raw both sides             |
   | run status              | `common.run_status_path`     | same                           | match                      |
   | heartbeat               | `HEARTBEAT_PATH`             | same                           | match                      |
   | crash.json              | out_for (`generate.py:1276`) | none in the repo               | n/a                        |
   | text-build marker       | out_for (`common.py:546`)    | raw (`common.py:553`)          | **mismatch, escalation 1** |
   - **Raw both sides:** the mux backup sits next to the video. The mux-recovery marker, the `.dubtitles.done` stamp and `.dubtitles.fail` all use `stem + suffix`. `generate.py:482` documents raw paths as deliberate: "mux reads these same raw paths".
   - **Run status and heartbeat:** both sides use `common.run_status_path` and `HEARTBEAT_PATH`.
   - **crash.json:** nothing in the repo reads it back.

4. **Gate and suites:**
   - `PATH=$PWD/.venv/bin:$PATH procoder check common.py mux.py repair.py review_status.py tests/test_sidecar_readers.py tests/test_review_status.py` gave "6 clean, 0 unformatted, 0 unchecked, 0 out of scope, 39 hygiene finding(s) (0 blocking)".
   - `python -m pytest -p no:cacheprovider -o addopts="" -q` gave **5196 passed in 280.79s**.
   - `ruff check` and `ruff format` are clean.
   - `git diff --stat origin/main...HEAD` lists only Owns files: `.procoder/todo/20261214-sidecar-readers.md`, `common.py`, `mux.py`, `repair.py`, `review_status.py`, `tests/test_review_status.py` and `tests/test_sidecar_readers.py`.

**Escalations**

1. **Text-build marker mismatch, outside Owns.** `read_text_build_version` (`common.py:553`) reads `stem + TEXT_BUILD_SUFFIX` raw, while `write_text_build` (`common.py:546`) writes through `out_for`. With OUTPUT_ROOT set, the marker is never found, and `write_stamp` records the current TEXT_VERSION instead of the build's version. The fix is a one-line `out_path(...)` in a reader that isn't a path helper.
2. **`common.failed_stage` raises `AttributeError` on a non-dict stage record** (`recs[stage].get`), and on a non-dict top level. mux and merge callers would crash on such a sidecar. Outside Owns.
3. **Status read budget vs size/mtime, a spec point.** spec.md:11 caps the view at 5 reads per stem, and `test_status_cost_bound` enforces 5 touches.
   - Before this change the view used exactly 5, because the test counts `os.path.exists` twice: it calls `os.stat` inside.
   - With `common.failed_stage` (one more read of stages), the fail-marker check is now a single direct `os.stat`. That is the same one syscall, so the count is 5 and the unchanged test passes.
   - Checking size and mtime needs the video. For an episode whose stamp is otherwise current, that adds 2 to 4 real syscalls (`find_video` probes `.mkv`/`.mp4`/`.m4v`, then a stat). That episode costs 7 to 9 calls, over spec.md:11's 5. The cost test doesn't see it because its stamps carry no size or mtime.
   - The lead or user decides: accept 7–9 for the episodes that reach that check, or drop the video comparison from the status view (criterion 2 asks for it).
4. **Readers that go through `out_for` create directories under OUTPUT_ROOT.** `common.read_stages` and `failed_stage` use `_stages_path` → `out_for`, which calls `makedirs`. The status view now inherits that. With OUTPUT_ROOT unset nothing happens. If it is set but not writable from the review server, the read quietly returns `{}`.
   - The new readers here (summary, qc) use the non-creating `out_path`.
   - Pointing `read_stages` at `out_path` is outside "path helpers only".
5. **Task header:** it says "coder@claude sonnet"; this seat ran Opus.

**Round 2** (lead decisions on escalations 1–4). Commits on `fix/sidecar-readers`, not pushed:

- 1061896: tests first;
- cded292: the fix.

**What changed**

- `common.py`:
  - **Text-build marker:** `read_text_build_version` reads `out_path(stem + TEXT_BUILD_SUFFIX)`, the path `write_text_build` writes.
  - **`_stages_path(stem, create=True)`:** writers keep `out_for`. `read_stages` passes `create=False` (`out_path`), and `failed_stage` reads through `read_stages`, so neither creates a directory.
  - **`failed_stage`:** keeps only dict records, and a non-dict top level becomes `{}`. A malformed record is "no failure recorded", and a real failure beside one is still found.
- `review_status.py`:
  - **Malformed-record special case dropped.** `common.failed_stage` is called whenever any well-formed record exists.
  - **Video lookup:** `_find_video` is `common.find_video` with one `os.stat` per extension. `os.path.exists` is that same stat, but the cost test counts it twice, and the new bound is in real calls.
- `specs/webui-status-dashboard/spec.md`: the read budget says 5, plus up to 4 (extension probes and a stat) for an episode whose stamp is otherwise current and carries size/mtime. The cap appears twice, in the criterion at line 11 and the cost line at line 67, so I changed both; changing one would leave the spec contradicting itself.
- `tests/test_sidecar_readers.py`: 8 new tests:
  - the text-build marker;
  - `failed_stage` on five malformed shapes;
  - a real failure beside a malformed record;
  - no directory created by a status listing with OUTPUT_ROOT set.
- `tests/test_review_status.py`: `test_status_cost_bound` is extended with an episode stamped by `common.write_stamp` whose video has the last extension probed (the worst case). It asserts "muxed" and at most 9 touches.

**Proof**

- **Red, on the round-1 code with the round-2 tests:** `python -m pytest -p no:cacheprovider -o addopts="" -q tests/test_sidecar_readers.py tests/test_review_status.py` gave `9 failed, 20 passed`:
  - text-build: `assert None == 12`;
  - `failed_stage`: `AttributeError: 'str' object has no attribute 'get'`, and `TypeError` on the list, string and None top levels;
  - the beside-a-real-failure case: `AttributeError`;
  - no-mkdir: `assert not True` (the OUTPUT_ROOT directory existed after the listing);
  - cost bound: `exceeded the video-lookup budget with 12 touches`, from `find_video`'s `os.path.exists` counted twice per probe.
- **Green:** the same tests plus `tests/test_review_status_route.py` gave `40 passed`. The worst-case episode counts exactly 9.
- **Full suite:** `PATH=$PWD/.venv/bin:$PATH python -m pytest -p no:cacheprovider -o addopts="" -q` gave **5204 passed in 281.00s**.
- **Gate:** `procoder check common.py review_status.py specs/webui-status-dashboard/spec.md tests/test_sidecar_readers.py tests/test_review_status.py` gave "4 clean, 1 unformatted, 0 unchecked, 0 out of scope, 29 hygiene finding(s) (0 blocking)".
  - The unformatted file is `spec.md`. The formatter wants to re-pad its tables (lines 45–54 and others), which I didn't touch.
  - `origin/main`'s copy is unformatted in the same way (`git show origin/main:specs/webui-status-dashboard/spec.md | procoder format` differs). I left it, because Owns covers the budget line only.
- `git diff --stat origin/main...HEAD` lists only Owns files: the task file, `common.py`, `mux.py`, `repair.py`, `review_status.py`, `specs/webui-status-dashboard/spec.md`, `tests/test_review_status.py` and `tests/test_sidecar_readers.py`.

**Remaining escalations**

1. **`clear_stage` still resolves its path with `out_for`, which creates the directory.** It returns early when the sidecar is missing, but only after `out_for` has run. It is a write-side function, so I left it with the writers.
2. **`spec.md` table formatting** predates this branch (see the gate note).

## Review

47e2197 reviewer @ code-reviewer: PASS, verdict file reviews/20261214-sidecar-readers/reviewer-47e2197.json

4698f69 critic @ critic: PASS, verdict file reviews/20261214-sidecar-readers/critic-4698f69.json

Checked: HEAD is 4698f69 (matches REVIEW_SHA); the criteria hash matches; 47e2197..4698f69 touches only this task file, so the reviewer's PASS at 47e2197 (no findings) covers the same code. Full suite at HEAD (`.venv/bin` first, temp HOME): `5204 passed`; `ruff check` clean on the changed Python files; `git diff --name-only origin/main...HEAD` lists only Owns files. The spec.md text change is the budget line in both places; the rest of that file's diff is the lead's table-padding commit 47e2197.

Tried and held:

- **Every stages, repair-summary, qc and text-build reader** in `common`, `mux`, `repair` and `review_status` resolves through the writer's mapping (`out_path` = `out_for` minus the mkdir). A repo-wide grep finds no other runtime reader of those suffixes outside `tools/` (I2).
- **The read side creates nothing:** `read_stages` → `_stages_path(create=False)`, and `failed_stage` goes through `read_stages`.
- **`failed_stage` on malformed sidecars:** it is now tolerant, and the mux and merge callers only gain from that.
- **The status view's deliberate differences from `stale_tiers`** (no video, or no numeric size/mtime) are documented in `_stamp_is_stale` and keep the existing fixtures' answers.

- [info] I1 `generate.py:482` (outside Owns): `park_stale_sidecars` parks raw `stem + suffix` paths, and its docstring justifies that with "mux reads these same raw paths". For qc that is no longer true: mux now reads `out_path(stem + ".dubtitles.qc.json")` (`mux.py:533`). Under OUTPUT_ROOT, a superseded qc.json is therefore never parked, and mux can read a previous run's `restore_runs_sent` until generate rewrites it. Before this branch mux never found that file at all, so this isn't a regression, but the docstring is now wrong. Worth a follow-up that parks through `out_path`.
- [info] I2 `tools/reclaim_orphans.py:214` (outside Owns, not in the Result's table): the re-key loop renames raw `stem + suffix` paths for sidecars written through `out_for` (repair summary, qc, conf, words). Under OUTPUT_ROOT those files don't follow a renamed video, so the new stem regenerates and re-repairs. It predates this branch; same follow-up.
