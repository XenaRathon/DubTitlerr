# fix(publish): the backfill list treats a hidden folder as a show (#276)

Status: closed 2027-01-01
Created: 2027-01-01
Type: code
Assigned: coder (dubtitlerr-coder5), reviewer: (dubtitlerr-reviewer2), critic: (dubtitlerr-critic)
Owns: tools/, tests/, changelog.d/
Review: single
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-hidden, branch fix/backfill-hidden-dirs. A dry run on a real library listed `.scryer-recycle` (a recycle folder) as a show. tools/publish_subtitles.sh --backfill and tools/export_subtitles.py must skip folders whose name starts with a dot, in the list and in a real run. Check whether the scheduled publisher walks them too, and apply the same rule there if it does. Show folders starting with `#` must still be processed.

Change 2027-01-01 (lead): a folder whose name starts with a dot is skipped only when it carries no TVDB tag ({tvdb-<digits>}); real shows such as the .hack series are tagged and must still be processed.

## Acceptance criteria

- [x] A hidden folder is neither listed nor published; a test fails without the change.
- [x] A `#` folder, and a dot folder with a {tvdb-N} tag, are still listed.
- [x] `procoder check` has no blocking finding and the test suite passes.

## Evidence

<!-- close-gate:begin sha256=3374a975e0fc532e347dd648f628a0f4c16bcfd6a46390b66e32a19953c3287d -->

Head: c88c665fc5ddd5af0d855c4228f2ea982c762003
Criteria sha256: 2f2ff34613d6bbda8809a798e910274d4aee8834e034ad40e09fc126e3a775af

- reviewer: dubtitlerr-reviewer2; review_sha c88c665fc5ddd5af0d855c4228f2ea982c762003; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20270101-backfill-hidden-dirs/reviewer-c88c665.json; findings: 0 blocker, 0 should-fix, 0 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53208577372/job/164771890905 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53208577372/job/164771890876 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53208577372/job/164771890562 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/164772072432                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53208580927/job/164771895513 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53208580927/job/164771895041 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53208580927/job/164771895359 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53208580927/job/164771895373 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53208580927/job/164771895382 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53208580927/job/164771895335 |

<!-- close-gate:end -->

## Result

Done. A dot folder is skipped only when it has no `{tvdb-<digits>}` tag; tagged dot folders and `#` folders are listed and published. Commits `65fe12c5`, `e02e4465`, `9cb9bfc5` and `4bdb9a79` on `fix/backfill-hidden-dirs`, not pushed.

The scheduled publisher did walk hidden folders: the unit runs `publish_subtitles.sh` with no argument, which built its show list from every top-level folder. The same rule applies there.

### What changed

- `tools/publish_subtitles.sh`: the show list leaves out top-level dot folders with no tag.
- `tools/export_subtitles.py`: an untagged dot `--show` (also one named in `SHOWS`) is skipped with `hidden folder, skipped`, and neither walk enters an untagged dot folder inside a show.
- `tests/test_hidden_folders.py`: tests for both sides of the rule.
- `changelog.d/hidden-folders.md`: a Fixed entry stating the rule.

### Evidence

- Hidden folder neither listed nor published, test fails without the change: before the first fix, 5 tests failed (dry-run list, real backfill naming the folder, scheduled run, a hidden folder inside a show for each walk).
- `#` folder and tagged dot folder still listed: before the tag rule, the 3 tagged-folder tests failed (backfill list and real backfill, scheduled run, tagged folder inside a show); now all 12 tests in the file pass. The `#` assertions are a regression guard.
- A tagged dot show whose episode files also start with a dot (named after the series) is published by the backfill and the scheduled run, and its manifest entry reaches the remote (`4bdb9a79`, tests only). After it, the hidden-folder and export tests passed again.
- Near-miss tags stay hidden (`{tvdb-}`, `{tvdb-1x}`, `tvdb-1` without braces), in the publisher's list and when named in `SHOWS`. These passed before the tag rule too: they guard against loosening it.
- The publisher's own filter is pinned: with it replaced by a pass-through, 5 tests fail; restored afterwards.
- Gate and tests: `python -m pytest -n auto` with 8 workers gave 9689 passed, 2 skipped, exit 0. After that run only comment lines in `publish_subtitles.sh` moved; the hidden-folder, export, contributed-publisher and publish-gate tests were run again and passed. `ruff check .` passed. `procoder check` on the four changed files: 4 clean, 0 unformatted, 0 blocking.

### Escalations

Items 1 and 2 are files under `tools/`. I left them: the Description does not name them, and both limits existed before this change.

1. **Community contributions are refused for a tagged dot show.** `tools/submission_content.py` (`_part_is_safe`) rejects any key part starting with a dot: `episode_parts` on such a key answers `bad_episode_key`. It is a guard on untrusted input, so relaxing it is a separate decision.
2. **`tools/derive_published_srt.py` does not see a dot show's manifest.** It lists `manifest/*.json` with `glob`, which leaves out dot files (confirmed with a scratch file). The publisher and the README table do read them.
3. **An untagged show whose real name starts with a dot is skipped**, as the Description says. Without `SHOWS`, that top-level skip is silent.
4. **`#` shows are published without a checked-lines record** (existing behaviour): `review_record.py:373` rejects `#` and `?` in a record path. That file is outside `Owns:`.
5. **Anything already published from a hidden folder stays in the public repository.** Removing it is a deletion; I did not look for any or remove any.
6. **Other library walkers were not changed or checked**, for example `mine_glossary.py:500`, `glossary_acquire.py:233`, `mux.py:244` and `repair.py:2474`. Whether the pipeline processes recycle folders is unverified.
