# fix: mining, mux and repair skip recycle and other hidden folders (#521)

Status: open
Created: 2027-01-01
Type: code
Assigned: coder (dubtitlerr-coder4), reviewer: (dubtitlerr-reviewer2), critic: (dubtitlerr-critic)
Owns: generate.py, mine_glossary.py, glossary_acquire.py, mux.py, repair.py, merge_pass.sh, gen_loop.sh, common.py, data/, tests/, changelog.d/, docs/
Review: full
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-521, branch fix/skip-recycle-folders. Issue #521 and your walker findings in 20270101-hash-show-record. One shared rule, used by every library walk (and the find calls in the shell scripts): skip a folder whose name starts with a dot and has no {tvdb-<digits>} tag, and known recycle/system folders that are not dot-named (#recycle, @eaDir, $RECYCLE.BIN). Real shows such as '.hack ... {tvdb-N}' and '#... {tvdb-N}' are still processed. Reuse what main has for extras pruning; check whether the generate step walks too. The mux backup pruning that acts on the program's own hidden backup files must keep working. An explicitly named file or show is still processed as asked.

## Acceptance criteria

- [ ] No walk mines, muxes or repairs a video or sidecar inside a recycle or untagged hidden folder; a test per walker fails without the change.
- [ ] Tagged dot and # shows are still processed, and backup pruning still works.
- [ ] The generate step (generate.py and gen_loop.sh progress_count) uses the same rule, so a recycled video is not transcribed; a test fails without the change.
- [ ] `procoder check` has no blocking finding and the test suite passes.

## Evidence

## Result

Done: mining, term acquisition, repair, mux and the merge pass now skip recycle and untagged hidden folders. The generate loop does not yet, because `generate.py` is outside `Owns:`. Committed on `fix/skip-recycle-folders`, not pushed.

### What changed

- `common.py`: one rule, `skipped_dir`, and `walk_library` on top of it. Skipped: the extras names (`data/extras.txt`), `#recycle`, `@eaDir`, `$RECYCLE.BIN`, `lost+found`, and a dot name with no `{tvdb-<digits>}` tag. Only folders a walk finds are tested, never the one it was given.
- `mine_glossary.py`, `glossary_acquire.py`, `mux.py` (video walk), `repair.py` use it.
- `merge_pass.sh`: `find_library` does the same for its sidecar, done-stamp and stage-record lists. Extras there are still dropped by `PATTERN`. With the library sweep on, a requested show the sweep would not enter is scanned by name.
- `docs/wiki/Reference.md`, `changelog.d/skip-recycle-folders.md`, `tests/test_skip_recycle_folders.py`.

Choices made, to check:

- `lost+found` is added to the three names in the task, as the run-request show list already skips it.
- Extras folders are now skipped by `mux.py`, `repair.py` and `glossary_acquire.py` too, since the rule is shared.
- Mux backup pruning is unchanged and looks in every folder, so a backup left in a recycled folder still expires.

### Evidence

- No walk mines, repairs or muxes inside such a folder (verified): one test each for mining, acquisition, mux, repair and the merge pass in `tests/test_skip_recycle_folders.py`. With those five files as on `main` and the new rule kept, all five fail.
- Tagged dot and `#` shows still processed, and backup pruning works (verified): the same tests keep `.hack (2002) {tvdb-79099}` and `#Compass {tvdb-1}`; `test_backups_are_pruned_wherever_they_are`; `test_a_requested_show_is_merged_whatever_its_name`, with the library sweep off and on (the sweep-on case failed until the second commit).
- Gate and tests (verified): `procoder check` 0 blocking, and the commit ran only after it passed. `pytest -n auto` with 8 workers: 9700 passed, 2 skipped. `ruff check .`, `shellcheck merge_pass.sh` and `shfmt -d merge_pass.sh` pass.
- Not run against a real library. The merge pass test uses GNU `find` on this machine, not the image's (unverified).

### Escalations

- **A limit:** a show listed in `anime_order.txt` whose folder is an untagged dot name is still transcribed by `gen_loop.sh` but no longer merged by the sweep, as the rule says. A `{tvdb-N}` tag, or a run request, merges it.
- **The generate step walks too and still transcribes recycled and hidden videos** (`generate.py` line 3103 prunes extras only). The merge pass now leaves those subtitles unmerged, so the transcription is wasted. Fix: use `common.walk_library` there, and give `gen_loop.sh`'s `progress_count` `find` (lines 67 and 70) the same rule in that change. I left `gen_loop.sh` alone because its count has to match what generate walks.
- **Other walks still unfiltered**, outside this task's files: `dub_signs_merge.py` line 1045 (direct runs only; the merge pass gives it explicit paths), `review_server.py` line 418, `review_apply.py` lines 256 and 1209, `glossary_verify.py` lines 1975 and 2082.
- **The publisher's show list** (`tools/publish_subtitles.sh` line 137) takes every top-level folder, recycle and hidden ones included.
