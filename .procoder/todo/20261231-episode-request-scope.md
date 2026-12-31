# fix: an episode run request reads every unsubtitled video of the show (#351)

Status: open
Created: 2026-12-31
Type: code
Assigned: coder (dubtitlerr-coder5), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: gen_loop.sh, mine_glossary.py, their tests, docs/, changelog.d/, .procoder/todo/
Review: single
Route: liaison

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-351, branch fix/episode-request-scope, from main. Issue #351 (text in /home/xena/work/dubtitlerr/.team/notes/open-issues-20261231.md): a request for one episode drains through prep_show (gen_loop.sh around :162 and :312), which runs mine_glossary.py over the whole show (os.walk at mine_glossary.py:392) before generate is filtered to the episode. Verify it is still true, then make a single-episode request stop paying for the whole show, without making the show's glossary worse: say what a whole-show mine gives the episode (names learned from other episodes) and keep that, for example by reusing an existing mined result. A full sweep behaves as before. No push.

## Acceptance criteria

- [ ] A one-episode request does not read every unsubtitled video of the show when the show was already mined.
- [ ] The glossary used for that episode is no worse than before, and a full sweep is unchanged.
- [ ] `procoder check` has no blocking finding and the suite passes.

## Evidence

## Result

Done. The issue was still true. A run request filtered by season or episode now reads only videos that are new or changed since the last mine, and builds the same glossary as before. Commit `856d56e3`; nothing pushed.

### What a whole-show mine gives the episode

The floor (`MINE_MIN_COUNT`) and the lowercase-word gate apply to the tally over all unsubtitled episodes. A name seen once in this episode can qualify because of the others, and an ordinary word can be rejected because of them. Mining the requested episode alone would lose both. So the miner keeps each episode's counts and adds them up as before.

### What changed

- `mine_glossary.py`: saves each episode's counts to `GLOSSARY_DIR/.mined/<show>.jsonl` as it goes. With `--reuse`, an unchanged video (same size and modification time) comes from there. A failed probe or extraction is never saved, and a sweep that cannot read keeps the good records.
- `gen_loop.sh`: a request with an episode or season filter passes `--reuse`. The sweep and whole-show requests do not. The formatter also re-indented the order file's `case` block, which I did not otherwise change.
- `tests/test_mine_glossary.py`, `tests/test_gen_loop_requests.py`: new tests.
- `docs/wiki/Reference.md`, `changelog.d/episode-request-scope.md`.

### Evidence

- Criterion 1: `test_reuse_reads_only_the_new_episode_and_counts_the_others_too`, `test_reuse_does_not_reprobe_an_episode_with_no_fansub_track`, `test_only_a_scoped_request_lets_the_miner_reuse_its_last_read`. With real `ffmpeg` on a four-video show, the second `--reuse` run took 3 from the last mine and read only the corrupt one.
- Criterion 2: `test_reuse_writes_the_same_glossary_as_reading_everything` compares the two files, including the lowercase gate and the review queue. Without `--reuse` every video is read, as before. `glossary_acquire.py` reads transcripts and `glossary_verify.py` reads names, so neither opens videos.
- Criterion 3: `python -m pytest -n auto`, 8 workers: 9590 passed, 2 skipped. `ruff check .` passes. `procoder check --paths-from` on the 6 changed files: 0 unformatted, 0 blocking.
- TDD: the new behaviour's tests failed before the code.

### Limits

- A show with no record yet, including one mined before this update, is read in full once.
- A video that keeps failing is tried again on each request, as before.
- A video replaced with the same size and modification time keeps its old counts until a sweep reads it. With `LIBRARY_SWEEP` off no sweep does; deleting `.mined/` forces a re-read.
- Not tried on slow or failing storage.
