# feat(contribute): apply a glossary flag only on a second signal (#232)

Status: open
Created: 2026-12-31
Type: code
Assigned: coder (dubtitlerr-coder5), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: tools/submission_job.py, tools/submission_content.py, a new flags module under tools/ if needed, their tests, docs/submission-job.md, changelog.d/, .procoder/todo/
Review: full
Route: liaison

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-flags, branch feat/glossary-flags. Issue #232: the job accepts a flag on a shared glossary entry; one report alone changes nothing shared; a second independent report, or the show's wiki disagreeing, applies the change, recorded and reversible; human-verified entries are never removed automatically. Design: /home/xena/work/dubtitlerr/.team/research/submission-service-design.md. Independent means different installs as far as the intake can tell; say what that can and cannot prevent. Define the flag payload and write it down in docs/submission-job.md, since the app side (#231) is a later task built on it. The intake is in /home/xena/work/dubtitlerr/dubtitlerr.com-intake/worker-share/ (read only): if it must change to carry a flag, say so under Result. No real network, no push.

## Acceptance criteria

- [ ] Tests: one report changes nothing shared; the same install twice counts once; a second report or a wiki disagreement applies it; a verified entry is never removed; an applied flag can be undone.
- [ ] `procoder check` has no blocking finding and the suite passes.

## Evidence

## Result

Both criteria are met. The job takes a `flag` submission. One report only waits; a report from a second network, or the show's wiki not listing the term, removes the entry. Nothing is pushed, and no real network was used.

### What changed

- `tools/glossary_flags.py` (new): strict payload, removal, restore, protection rules and the wiki check.
- `tools/submission_job.py`: the flag flow, waiting reports in `state.json` (an old file still loads), the `restore` command, and takedowns treat a stored flag as belonging to no episode.
- `tools/submission_content.py`: accepts `kind` `flag`; `removals.jsonl` records removals, and a later glossary share does not add them back.
- `docs/submission-job.md`: the payload, the second signals, what "another network" can and cannot prevent, undo.
- `changelog.d/glossary-flags.md`: fragment.
- `tests/test_glossary_flags.py` (new). `tests/test_submission_job.py`: the fake intake now follows the Worker (unknown `kind` is 400; `waiting_second_install` can become `published` or `refused`).

Commits: `2cab345b`, `41cbf81d`, and the one adding this Result.

### Evidence

Criterion 1, tests in `tests/test_glossary_flags.py` (verified, in the suite run below):

- One report changes nothing: `test_one_report_changes_nothing_shared`.
- Same install twice counts once: `test_the_same_network_twice_counts_once`.
- A second report applies it: `test_a_second_report_applies_it_and_answers_every_reporter`.
- A wiki disagreement applies it: `test_a_wiki_that_disagrees_applies_one_report`.
- A verified entry is never removed: `test_a_verified_entry_is_never_removed`.
- Undo: `test_an_applied_flag_can_be_undone`, `test_restore_undoes_a_removal_once`.

Criterion 2 (verified, run with `PATH="$PWD/.venv/bin:$PATH" PYTEST_XDIST_AUTO_NUM_WORKERS=8`):

- `python -m pytest -n auto -p no:cacheprovider -W ignore`: 9347 passed, 2 skipped.
- `procoder check`: 0 blocking.
- Without `.venv/bin` on `PATH` the gate ran `/usr/bin/pytest` and reported `python tests: FAILED (0 passed, 0 failed)`.

Also verified: on a scratch clone of the shared glossary repository, a removal then a restore passed its real `check_glossaries.py` and `build_index.py`.

### Choices to confirm

- **Protected** means any entry of a `_curated` glossary, or in its `verified` list.
- **Wiki signal** covers `names` and `phrases`, and reads only `SHARED_ONLY_WIKIS` or the shipped glossary's address, never the shared repository's. I copied the five addresses in that list from the local shared-glossaries clone.

### Escalations

1. **Protection covers most of the shared data.** 14 of 20 shared glossaries are `_curated`, so flags can remove nothing in them, including names strangers add later. In `One Pace.json` flags can reach 0 names, 1 phrase and 16 hard_fixes. `verified` is also written by the verify step, so it is not strictly "human-verified". Should protection be `verified` entries only, instead of the whole file?
2. **Wiki false positives (unverified against a live wiki).** A dub spelling the wiki does not list, or a minor character with no page, reads as disagreement, so one report removes it. `restore` undoes it.
3. **Found outside `Owns:`: a marked term cannot be shared.** The shared repository's `scripts/check_glossaries.py` does not know `exact_only`. On a scratch clone, `apply_glossary` with a marked new name was refused: `glossary_check: ... unknown key 'exact_only'`. The test stand-in for that script hides this.
4. **Intake:** no change is required. Flag results omit `kind`, because the Worker's `KINDS` has no `flag`; adding it there is optional.
5. **Waiting flags never expire** and each holds one of the intake's 1,000 open places. Deleting its text at the intake withdraws it.
6. **Abuse limit:** two networks, for example one person with a VPN, can remove any unprotected entry.
7. **For #231:** a removal changes the shared repository only; an install that already merged the entry keeps it.
