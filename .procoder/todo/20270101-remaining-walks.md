# fix: the last four walks skip recycle and hidden folders (#525)

Status: open
Created: 2027-01-01
Type: code
Assigned: coder (dubtitlerr-coder4), reviewer: (dubtitlerr-reviewer2), critic: (dubtitlerr-critic)
Owns: review_server.py, review_apply.py, glossary_verify.py, dub_signs_merge.py, common.py, tests/, changelog.d/, docs/
Review: full
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-525, branch fix/remaining-walks. Read issue #525. Use main's common.skipped_dir / walk_library (#524) in the four remaining walks. A path the user names explicitly is still processed, and a review decision or queue row already stored for an episode must not be lost or orphaned silently because its folder is now skipped: check what reads those walks and say so in the Result.

## Acceptance criteria

- [ ] None of the four walks enters a recycle or untagged hidden folder; a test per walk fails without the change.
- [ ] Tagged dot and # shows are still processed.
- [ ] `procoder check` has no blocking finding and the test suite passes.

## Evidence

## Result

Done: the walks in all four files now use `common.walk_library` (six walk sites). Committed on `fix/remaining-walks`, not pushed.

### What changed

- `common.py`: `walk_library` takes `on_skip`; new `report_skipped` logs each skipped folder once per process, except `@eaDir`.
- `review_server.py`, `review_apply.py` (sweep and `--pickup-waiting`), `dub_signs_merge.py` (direct runs): walk through it and report skips.
- `glossary_verify.py` (`arcs_in_show`, `scopes_in_show`): walk through it. No per-episode review state is stored there, so nothing is reported.
- `docs/wiki/Reference.md`, `changelog.d/remaining-walks.md`, `tests/test_remaining_walks.py`.

### Evidence

- No recycle or untagged hidden folder is entered, a test per walk: six walk tests in `tests/test_remaining_walks.py` failed with only the `common.py` helper in place and pass with the walk changes (verified).
- Tagged dot and `#` shows are still processed: the same tests assert `.hack (2002) {tvdb-79099}` and `#Compass (2025) {tvdb-1}` are kept (verified).
- A path named explicitly is still processed: `test_a_file_or_folder_named_explicitly_is_still_processed` (verified).
- `pytest -n auto`: 9743 passed, 2 skipped. `ruff check .` clean. `procoder check`: exit 0, 0 blocking (verified).

### What reads these walks (stored decisions and queue rows)

Read from the code (verified); no walk result is used to delete or rewrite anything stored.

- Review page: the list is `known_stems()`, the allow-list for every episode route, the index, shared rows and the status page. An episode in a skipped folder drops from all of them, and its routes refuse it. Its queue file and the show's decision store stay on disk.
- `review_apply.py` sweep: stored decisions are not applied there; naming the episode or its folder still applies them.
- `review_apply.py --pickup-waiting`: a waiting episode there is no longer queued.
- `dub_signs_merge.py` direct run: a loose `.srt` there is left as it is; naming the file still merges it.
- Arc and scope discovery: arcs and seasons found only in a skipped folder are no longer counted.

### Escalation

- The log names a skipped folder but not whether it holds review work, because finding out means entering it. Extras folders are skipped by the same rule, so an episode transcribed there by hand also leaves the review page. If you want a count of stored queue rows per skipped folder, that is a look inside and your call.
