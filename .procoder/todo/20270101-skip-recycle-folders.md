# fix: mining, mux and repair skip recycle and other hidden folders (#521)

Status: closed 2027-01-01
Created: 2027-01-01
Type: code
Assigned: coder (dubtitlerr-coder4), reviewer: (dubtitlerr-reviewer2), critic: (dubtitlerr-critic)
Owns: generate.py, mine_glossary.py, glossary_acquire.py, mux.py, repair.py, merge_pass.sh, gen_loop.sh, common.py, data/, tests/, changelog.d/, docs/
Review: full
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-521, branch fix/skip-recycle-folders. Issue #521 and your walker findings in 20270101-hash-show-record. One shared rule, used by every library walk (and the find calls in the shell scripts): skip a folder whose name starts with a dot and has no {tvdb-<digits>} tag, and known recycle/system folders that are not dot-named (#recycle, @eaDir, $RECYCLE.BIN). Real shows such as '.hack ... {tvdb-N}' and '#... {tvdb-N}' are still processed. Reuse what main has for extras pruning; check whether the generate step walks too. The mux backup pruning that acts on the program's own hidden backup files must keep working. An explicitly named file or show is still processed as asked.

## Acceptance criteria

- [x] No walk mines, muxes or repairs a video or sidecar inside a recycle or untagged hidden folder; a test per walker fails without the change.
- [x] Tagged dot and # shows are still processed, and backup pruning still works.
- [x] The generate step (generate.py and gen_loop.sh progress_count) uses the same rule, so a recycled video is not transcribed; a test fails without the change.
- [x] `procoder check` has no blocking finding and the test suite passes.

## Evidence

<!-- close-gate:begin sha256=3c09379bdd614e9250805530332a3a4e2b890de3f10213e582952dfc399ca1a6 -->

Head: ee88f007e173d7cbcf886f130426fc5402eb479b
Criteria sha256: 48dec9a7fc144e07e4c53fb5d262555dba6227e5381c7829adc517a5a0b964a3

- reviewer: dubtitlerr-reviewer2; review_sha 7761819ccd2e1b11baffbf6f8dee0c0f8b02a7b9; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20270101-skip-recycle-folders/reviewer-7761819.json; findings: 0 blocker, 0 should-fix, 0 nit, 3 info
- critic: dubtitlerr-critic; review_sha 7761819ccd2e1b11baffbf6f8dee0c0f8b02a7b9; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20270101-skip-recycle-folders/critic-7761819.json; findings: 0 blocker, 0 should-fix, 0 nit, 3 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53215129499/job/164792703529 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53215129499/job/164792703397 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53215129499/job/164792703174 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/164792896369                         |
| docs-drift                      | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53215135270/job/164792716334 |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53215135166/job/164792716607 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53215135166/job/164792716084 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53215135166/job/164792716605 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53215135166/job/164792716495 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53215135166/job/164792716665 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53215135166/job/164792716444 |

<!-- close-gate:end -->

## Result

Done: transcription, mining, term acquisition, repair, mux and the merge pass now skip recycle and untagged hidden folders. Committed on `fix/skip-recycle-folders`, not pushed.

### What changed

- `common.py`: one rule, `skipped_dir`, and `walk_library` on top of it. Skipped: the extras names (`data/extras.txt`), `#recycle`, `@eaDir`, `$RECYCLE.BIN`, `lost+found`, and a dot name with no `{tvdb-<digits>}` tag. Only folders a walk finds are tested, never the one it was given.
- `mine_glossary.py`, `glossary_acquire.py`, `mux.py` (video walk), `repair.py` use it.
- `merge_pass.sh`: `find_library` does the same for its sidecar, done-stamp and stage-record lists. Extras there are still dropped by `PATTERN`. With the library sweep on, a requested show the sweep would not enter is scanned by name.
- `generate.py` (`--root` walk) uses `walk_library`. `gen_loop.sh`'s `progress_count` counts through `count_files`, with the same prune list as `merge_pass.sh`.
- `changelog.d/skip-recycle-folders.md` had literal `\n` in place of newlines (reviewer-2aa20b3); it is rewritten, and `scripts/changelog_fold.py --version 0.0.0 --date 2027-01-01 --dry-run` now exits 0.
- `docs/wiki/Reference.md`, `changelog.d/skip-recycle-folders.md`, `tests/test_skip_recycle_folders.py`.

Choices made, to check:

- `lost+found` is added to the three names in the task, as the run-request show list already skips it.
- Extras folders are now skipped by `mux.py`, `repair.py` and `glossary_acquire.py` too, since the rule is shared.
- Mux backup pruning is unchanged and looks in every folder, so a backup left in a recycled folder still expires.

### Evidence

- Generate step and progress count (verified): `test_generate_takes_no_video_from_a_skipped_folder`, `test_the_progress_count_counts_what_generate_walks` and `test_both_scripts_skip_the_same_folders` failed before this change.
- No walk mines, repairs or muxes inside such a folder (verified): one test each for mining, acquisition, mux, repair and the merge pass in `tests/test_skip_recycle_folders.py`. With those five files as on `main` and the new rule kept, all five fail.
- Tagged dot and `#` shows still processed, and backup pruning works (verified): the same tests keep `.hack (2002) {tvdb-79099}` and `#Compass {tvdb-1}`; `test_backups_are_pruned_wherever_they_are`; `test_a_requested_show_is_merged_whatever_its_name`, with the library sweep off and on (the sweep-on case failed until the second commit).
- Gate and tests (verified): `procoder check` 0 blocking, and the commit ran only after it passed. `pytest -n auto` with 8 workers: 9704 passed, 2 skipped. `ruff check .`, `shellcheck` and `shfmt -d` pass on `merge_pass.sh` and `gen_loop.sh`.
- Not run against a real library. The tests use this machine's GNU `find`; the image's is GNU too, as its base installs with `apt-get` (`Dockerfile.builder` lines 12 and 29; read, not run).

### Escalations

- **A limit:** a show listed in `anime_order.txt` whose folder is an untagged dot name is still transcribed by `gen_loop.sh` (that names the show) but not merged by the sweep. A `{tvdb-N}` tag, or a run request, merges it. Also, a request for an episode inside an untagged hidden folder within a show does not transcribe it: requests reach `generate.py` as the show folder plus a filter (`gen_loop.sh` line 335), and the walk prunes first.
- **Other walks still unfiltered**, outside this task's files: `dub_signs_merge.py` line 1045 (direct runs only; the merge pass gives it explicit paths), `review_server.py` line 418, `review_apply.py` lines 256 and 1209, `glossary_verify.py` lines 1975 and 2082.
- **The publisher's show list** (`tools/publish_subtitles.sh` line 137) takes every top-level folder, recycle and hidden ones included.

## Review

7761819 critic @ dubtitlerr-critic: PASS, verdict file reviews/20270101-skip-recycle-folders/critic-7761819.json
criteria 4/4 met
prior findings: extras-count confirmed, changelog-fixed confirmed, env-suite confirmed

1. [N1] `common.py:258` — info: `_TVDB_TAG = re.compile(r"\{tvdb-\d+\}")` and `find_library`'s `-regex` are case-sensitive: a dot-prefixed show with an uppercase `{TVDB-N}` tag would be skipped (verified `skipped_dir('.hack (2002) {TVDB-79099}') == True`). Sonarr/Plex emit lowercase `{tvdb-N}`, so low risk.
2. [N2] `common.py:265` — info: Sharing `EXTRA_DIRS` (`data/extras.txt`) means `mux.py`, `repair.py`, and `glossary_acquire.py` now also skip any folder named `extras`, `other`, `scenes`, `shorts`, `interviews`, `trailers`, `featurettes`, `behind the scenes`, or `deleted scenes` (already skipped by `generate.py`, `mine_glossary.py`, and `merge_pass.sh`). 0 hits in `anime_order.txt` and `glossaries/*.json`.
3. [N3] `common.py:270` — info: Targeted pytest (27 passed), ruff, and shellcheck ran green here; did not re-run the full ~9,704-test suite or procoder check in this sandbox. `reviewer-7761819.json`'s `/tmp/review-run.YIlYnf` log is not present here.
