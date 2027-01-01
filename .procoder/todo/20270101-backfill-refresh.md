# chore(publish): bring the one-time backfill up to date with main (#276)

Status: closed 2027-01-01
Created: 2027-01-01
Type: code
Assigned: coder (dubtitlerr-coder5), reviewer: (dubtitlerr-reviewer2), critic: (dubtitlerr-critic)
Owns: tools/, tests/, changelog.d/, docs/
Review: full
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-backfill, branch feat/publish-backfill (reviewed 2026-12-24 as 20261224-publish-backfill, unmerged by design, now 444 commits behind origin/main). Read issue #276 and its comment: before 0.6.0 the backfill runs once, only for shows that have nothing published yet, after a quality sample, starting with one show. Merge origin/main and keep every protection main has since gained in the exporter and publisher (#475 and later: no published line lost, contributed and downloaded files not republished as the user's own). Make the run limitable to one named show that has nothing published, with a dry run that lists what would be pushed and needs no network or credential. The code stays unmerged. No push, and do not run it against any real library or repository. In your Result give the exact dry-run command for the host that has the library.

## Acceptance criteria

- [x] The branch contains origin/main and the test suite passes.
- [x] A show that already has anything published is skipped; a test covers it.
- [x] Backfilled entries are partially_reviewed or unreviewed, never reviewed.
- [x] A dry run writes nothing and lists per episode what would be pushed.

## Evidence

<!-- close-gate:begin sha256=6bdc3c950333e1942d477f1af4ffecf1162e3a9bc25d2393c4b976aff420b9f8 -->

Head: e6226ffda855254b64b0957af65b2ee1d5a8010c
Criteria sha256: cc08748af25da2806724110a359e35cb23ce260eb3e3046fecb54e446be72a54

- reviewer: dubtitlerr-reviewer2; review_sha 14e22ce7a9e45e77c1a4a9dc76e6f13062ad0b01; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20270101-backfill-refresh/reviewer-14e22ce.json; findings: 0 blocker, 0 should-fix, 0 nit, 1 info
- critic: dubtitlerr-critic; review_sha 14e22ce7a9e45e77c1a4a9dc76e6f13062ad0b01; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20270101-backfill-refresh/critic-14e22ce.json; findings: 0 blocker, 0 should-fix, 0 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53196577274/job/164733879855 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53196577274/job/164733880013 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53196577274/job/164733879638 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/164734007037                         |
| docs-drift                      | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53196580082/job/164733882833 |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53196580051/job/164733882797 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53196580051/job/164733882592 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53196580051/job/164733882821 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53196580051/job/164733882964 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53196580051/job/164733882822 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53196580051/job/164733882956 |

<!-- close-gate:end -->

## Result

Done. `origin/main` (`eb3bf1fc`) is merged and the backfill is now limited to shows with nothing published. Commits `318c72ed` (merge), `10eade54`, `0b6432ee` and the review fix; nothing pushed. No run against a real library or repository.

**Main already contains the backfill.** PR #294 merged this branch on 2026-12-29 (`d7e7a1fa`), so "the code stays unmerged" is true only of today's changes. `main`'s protections (contributed, blocked, reviewed and downloaded files) came with the merge unchanged.

### What changed

- `tools/export_subtitles.py`: a show with any manifest entry or any file under `subtitles/<show>` is left alone (names compared as the submission job compares them); a show with no library folder is refused; the list runs the real export into a temporary directory and shows the files each episode would push, or why the export refuses it.
- `tools/publish_subtitles.sh`: a real backfill needs `SHOWS` and refuses when it cannot fetch; the dry run reads the repository from git (the newer of `HEAD` and the fetched remote branch), not from the checked-out files. The scheduled run is unchanged.
- `tests/test_export_subtitles.py`: new cases for the above. The shared export helper now switches the show-level check off for backfill runs, so the older per-entry protection tests still reach that layer.
- `docs/wiki/Reference.md`, `changelog.d/backfill-one-show.md` (with `### Contract changes`).

### Review fixes (reviewer-1395712)

- F1: `--backfill-list` now requires `--out` and `--manifest` and exits 2 without them, listing nothing. Before, it listed a published show's episodes as candidates and did not check what the export would refuse. `test_backfill_list_refuses_to_list_what_it_cannot_check` (neither, `--out` only, `--manifest` only) failed without the fix.
- N1: the list always has the `files` column. `test_backfill_list_has_the_files_column_when_nothing_would_be_pushed` (no candidates, all skipped) failed without the fix.
- The `--backfill-list` help now says it needs `--out` and `--manifest` (`08179cad`).
- Two older tests were updated: one now passes both options, one reads the status cell instead of the line's end.

### Evidence

- Branch contains `origin/main`, suite passes: `python -m pytest -n auto`, 8 workers: 9637 passed, 2 skipped (after the review fix). `ruff check .`, `shellcheck` and `shfmt -d` on the script pass (the script is unchanged by the review fix). `procoder check` on the changed code, test and doc files: 0 blocking. On the later help-text commit alone it reported `python tests: FAILED (0 passed, 0 failed)`: it ran `pytest -q tools`, a folder with no tests, which exits 5. The full suite passes with that line in place.
- A published show is skipped: `test_backfill_leaves_a_show_with_anything_published` (8 cases), `test_publish_backfill_apply_makes_no_commit_for_a_published_show`, `test_publish_backfill_dry_run_judges_published_by_what_git_holds_not_the_checked_out_files`.
- Never `reviewed`: `test_plan_backfill_publishes_only_own_subtitles_and_never_reviewed` and `test_publish_backfill_apply_publishes_own_candidates_never_reviewed_and_scheduled_does_not` pass.
- Dry run writes nothing and lists per episode: `test_backfill_list_names_the_files_a_real_run_would_push_and_what_it_would_refuse`, `test_publish_backfill_dry_run_lists_without_changing_the_checkout_or_git`.
- The 15 first new test cases failed before the change. Two later cases also failed first: an older git refusing another user's checkout (simulated with a `git` wrapper), and a skipped show pushing a README-only commit.

### Dry run on the host with the library

Not run there, and not run in the container image, so the container path is unverified. Paths are the ones in `deploy/dubtitlerr-publish.service`. The released image lacks today's changes, so mount a copy of this branch.

1. Copy the branch over (it is not pushed), from this machine:

   `git -C ~/work/dubtitlerr/DubTitlerr-backfill archive feat/publish-backfill | ssh <host> 'mkdir -p ~/dubtitlerr-backfill && tar -x -C ~/dubtitlerr-backfill'`

2. Optional, on the host, so "published" is current (needs network): `git -C /home/claude/DubTitlerr-subtitles fetch`

3. On the host, replacing `SHOW FOLDER NAME` with the show's folder name:

```sh
docker run --rm --network none \
  -e "MEDIA_ROOT=/media/Anime Library" -e DECISIONS_DIR=/config/decisions -e SUBS_REPO=/subs \
  -e APP_DIR=/branch -e "SHOWS=SHOW FOLDER NAME" \
  -v "/mnt/r520-media-full/Anime Library:/media/Anime Library:ro" \
  -v /home/claude/dubtitle-config:/config:ro \
  -v /home/claude/DubTitlerr-subtitles:/subs:ro \
  -v "$HOME/dubtitlerr-backfill:/branch:ro" \
  --entrypoint /bin/sh ghcr.io/xenarathon/dubtitlerr:latest /branch/tools/publish_subtitles.sh --backfill
```

Use the image the worker runs if `/etc/default/dubtitlerr-publish` sets `DUBTITLERR_IMAGE`, and add `-e OUTPUT_SUFFIX=...` if the worker sets one. Without `SHOWS` the dry run lists every show in the library, which is a way to find the unpublished ones.

### Worth knowing

- Judgement call: a real run accepts several names in `SHOWS`; it only refuses an unnamed whole-library run.
- The backfill covers only episodes with no `.dubtitles.done` record. An episode with an outdated record is neither backfilled nor listed.
- The dry run extracts embedded tracks to check them, so a long show takes a while.
- The quality sample the decision asks for is not part of this change.
- Downloaded files stay out because their record carries an `origin` field. `rg` finds nothing in this tree that downloads subtitles into the library or writes that field, so a download that lost its `.dubtitles.done` record is not tested.

### Escalations

- **The gate reports a false test failure for a change that touches only `tools/`** (the `pytest -q tools` exit 5 above). It comes from procoder, not this repo, so it is left alone.
- **`main` still backfills without these limits.** `publish_subtitles.sh --backfill` with `PUBLISH_APPLY=1` on the released code covers the whole library and every show whose entries are `unreviewed`. Whether these guards should merge to `main` is the user's decision. Until then, run the backfill only from this branch.

## Review

1395712 reviewer @ dubtitlerr-reviewer: REJECT, verdict file reviews/20270101-backfill-refresh/reviewer-1395712.json
criteria 3/4 met; not met: 4 (publish_subtitles.sh --backfill (PUBLISH_APPLY unset) is read-only and lists the previewed per-episode files, but the documented direct dry run tools/export_subtitles.py --backfill-list without --out/--manifest neither skips published shows nor previews files (finding F1).)

1. [F1] `tools/export_subtitles.py:2333` — should-fix: The documented direct dry run `tools/export_subtitles.py --backfill-list` still allows omitting `--out`/`--manifest` (line 2321), and both `show_has_published` (line 2333) and `preview_backfill` (line 2353) run only when both are given. Reproduced: with a manifest entry already published for One Pace and one valid sidecar plus one empty-dialogue sidecar in the library, `--backfill-list` without `--out`/`--manifest` printed a 4-column header (`show | episode | why | status`) and listed the published show's episode and the no-dialogue episode both as `unreviewed` (rc 0); the same command with `--out` and `--manifest` skipped the published show, and on an unpublished show marked the no-dialogue row `skipped` with the refusal reason. Yet the updated docs/wiki/Reference.md presents `tools/export_subtitles.py --backfill-list` as listing the fifth `files` column of what a real run would push and leaving published shows alone. Require `--out` and `--manifest` for `--backfill-list` (updating help and Reference.md) or make the published check and preview work without them, so a dry run never lists what a real run would refuse.
2. [N1] `tools/export_subtitles.py:2138` — nit: format_backfill_list adds the `files` header only when at least one row already carries a `files` key, which preview_backfill sets only on successfully previewed rows. A dry run where every candidate is skipped (for example only foreign subtitle tracks, or an empty candidate list) therefore prints the old 4-column header without `files`, while changelog.d/backfill-one-show.md states the list has a fifth column `files`. Always emit the `files` column on the CLI backfill list.

14e22ce reviewer @ dubtitlerr-reviewer2: PASS, verdict file reviews/20270101-backfill-refresh/reviewer-14e22ce.json
criteria 4/4 met

1. [prior-fixed] `tools/export_subtitles.py:2322` — info: reviewer-1395712's F1 and N1 are fixed. F1: --out and --manifest are now required in every mode (main:2322 parser.error), so `--backfill-list` without them exits 2 and lists nothing; reproduced directly (`export_subtitles.py --show 'One Pace' --media-root /tmp --backfill-list` -> exit 2, '--out and --manifest are required', no rows), and with both the published check and the per-episode preview run. N1: format_backfill_list always emits the five-column header; reproduced directly on a show folder with no candidates -> 'show | episode | why | status | files' then 'backfill: no candidates'. The Result's claim that the two new tests failed before the fix is consistent with the base code (no such guard, and the header only added a files cell when a row had one).

14e22ce critic @ dubtitlerr-critic: PASS, verdict file reviews/20270101-backfill-refresh/critic-14e22ce.json
criteria 4/4 met
prior findings: prior-fixed confirmed

1. [N1] `tools/export_subtitles.py:2321` — info: Targeted pytest (290 passed), ruff, and shellcheck ran green here; did not re-run the full 9,637-test suite or procoder check in this sandbox. `reviewer-14e22ce.json`'s `/tmp/review-run.CE6lTT` log is not present here.
