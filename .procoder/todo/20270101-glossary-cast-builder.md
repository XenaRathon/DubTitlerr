# feat(tools): build a show's glossary from its wiki, and the next batch (#321)

Status: closed 2027-01-01
Created: 2027-01-01
Type: code
Assigned: coder (dubtitlerr-coder5), reviewer: (dubtitlerr-reviewer2), critic: (dubtitlerr-critic)
Owns: tools/, tests/, changelog.d/
Review: full
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-321, branch feat/glossary-cast-builder. Read issue #321. The first batches were built with a throwaway driver (tools/wiki_terms.py drops character pages): character pages plus wiki_terms' fetch and select(), limited to pages linked from the wiki's anime episode pages; see /home/xena/work/dubtitlerr/.team/notes/task-321.md and the notes.md files under .team/notes/glossaries-321*/ for the rules that ended up applied (which main-cast names stay exact_only, cleaning with tools/clean_glossaries.py). Turn that into a tested tool under tools/, test first, with no network in the tests. Then use it for the next 10 well-documented shows without a shared glossary and write the files to /home/xena/work/dubtitlerr/.team/notes/glossaries-321-batch4/ (private; library names never go into any repo). Also use the glossaries the user's install already built and checked with the decision model (read-only copies in /home/xena/work/dubtitlerr/.team/notes/glossaries-321-install/): for each batch show that has one, compare it with the wiki build, add names it has that the wiki build misses, and list disagreements in notes.md; prefer the spelling heard in the dub. The tool takes such a file as an optional input. No new model calls are needed (if one is, the user has OK'd the cost of the decision model). Publish nothing, push nothing.

## Acceptance criteria

- [x] The tool builds a glossary from a show's wiki; tests cover character-page selection and cleaning without network.
- [x] Batch files pass the shared repository's check_glossaries.py and clean_glossary removes nothing more from them.
- [x] `procoder check` has no blocking finding and the test suite passes.

## Evidence

<!-- close-gate:begin sha256=2c564eea9d554dfa4ab06aa325f2a27a5860af62f67383efc24eeadd77342e4f -->

Head: 84d49a093cca4e97d519fc5561231ccbc84bddec
Criteria sha256: b2499994cb1e434776ba6c5f344eea25806d54099f762e8a75aefcd9bc4b3b20

- reviewer: dubtitlerr-reviewer2; review_sha 3dd537fa96e08fa5b8ea8794ab38e43c497842b5; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20270101-glossary-cast-builder/reviewer-3dd537f.json; findings: 0 blocker, 0 should-fix, 1 nit, 2 info
- critic: dubtitlerr-critic; review_sha 3dd537fa96e08fa5b8ea8794ab38e43c497842b5; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20270101-glossary-cast-builder/critic-3dd537f.json; findings: 0 blocker, 0 should-fix, 0 nit, 2 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53198369948/job/164739557068 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53198369948/job/164739557298 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53198369948/job/164739557291 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/164739742378                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53198371943/job/164739559454 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53198371943/job/164739559680 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53198371943/job/164739559773 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53198371943/job/164739559694 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53198371943/job/164739559756 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53198371943/job/164739559740 |

<!-- close-gate:end -->

## Result

The tool is `tools/build_glossary.py` and the ten shows of batch 4 are built in the private `.team/notes/glossaries-321-batch4/` (read `notes.md` there first). Nothing published or pushed, no model calls.

**What changed**

- `tools/build_glossary.py`: builds a glossary from a per-show config: cast from character pages the anime episode pages link, terms through `wiki_terms.select`, published-glossary cleaning, `exact_only` rules, optional `--install` merge, per-show report.
- `tests/test_build_glossary.py`: 40 tests against a faked wiki, no network, invented names.
- `changelog.d/glossary-cast-builder.md`: one "Added" entry.

**Test-first:** not for the first version (`23bd2682`), where tool and tests were written together. I mutation-checked it afterwards (22 mutations; the 5 that survived led to tighter tests, which then caught all 5 and one real bug). Later behaviour changes had their failing tests first.

**Evidence, per criterion**

1. Tool and tests (verified): `pytest tests/test_build_glossary.py` gives 40 passed. Character-page selection, cleaning and the install merge are covered without network.
2. Batch files (verified), on a temporary copy of the shared repository's `origin/master` plus the ten: `check_glossaries.py` gives `ok (39 file(s))`, `build_index.py --check` gives `ok (39 entries)`, `clean_glossary` removes nothing from any file, `validate_shared` (without `verified`) reports no problem. With the production word list, `glossary.correct` changed none of the sampled ordinary-word sentences and no listed spelling.
3. Gate and suite (verified): `ruff check .` passes; `procoder check` on the three changed files: 0 unformatted, 0 blocking (hygiene findings are advisory); `python -m pytest -n auto`: 9656 passed, 2 skipped.

Two shows of the reviewed third revision were rebuilt for comparison: both get the same names open to correction. One misses a few minor characters and terms (6 names) and has 2 extra; the other misses 4 and has 9 extra.

**Escalations**

1. The minor-character rule (taken until the cast's names reach 600 characters) is the earlier throwaway driver's, read from its session log; the task's notes do not state it.
2. The batch is not checked against dub audio. One show's spelling family was changed on transcript variant counts plus my recollection (unverified); name order, romanisation and a few near-duplicates need a person before publishing.
3. Install `hard_fixes` are listed and not taken; some look right, some wrong.
4. Judgement calls made per show in the private configs: `drop` of group and title words, `add` of names the wiki files elsewhere or rarely links, Western name order for one show's main cast.
5. The branch's earlier unpushed commits (`23bd2682` to `25548fd4`) have tests naming characters of shows in the private library. The current tree does not. I did not rewrite history; squash on merge, or tell me to rewrite, before this is pushed.
6. Outside `Owns:`: `docs/` has no entry for the new tool (usage is in its module docstring).

## Review

3dd537f critic @ dubtitlerr-critic: PASS, verdict file reviews/20270101-glossary-cast-builder/critic-3dd537f.json
criteria 3/3 met
prior findings: private-names confirmed, dangling-private-names confirmed, stale-result-escalation confirmed

1. [N1] `tools/build_glossary.py:1` — info: Private-library leak check: scanned the entire diff origin/main..HEAD and commit messages (328ee4a3, 3dd537fa) against 98 private-library show titles gathered from .team/notes/glossaries-321-batch4/, .team/notes/glossaries-321-install/, and .team/notes/backfill-list-20261227.txt: 0 title hits. Verified old commits 23bd2682 and 25548fd4 are not ancestors of HEAD (`git merge-base --is-ancestor` returned 1 for both).
2. [N2] `tools/build_glossary.py:467` — info: `if Path(show).name != show:` rejects path separators and `..` traversal segments cleanly (a literal `.` or `..` would only produce `..json` inside `--out`, harmless). Did not re-run the full suite or procoder check in this sandbox.
