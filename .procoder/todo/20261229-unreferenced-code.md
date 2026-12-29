# chore: remove unreferenced code

Status: closed 2026-12-29
Created: 2026-12-29
Type: code
Assigned: coder (dubtitlerr-coder5), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: common.py, decisions.py, generate.py, glossary_acquire.py, settings_connections.py, review_users.py, review_auth.py, publish_gate.py, review_requests.py, tests/
Review: full
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-b409, branch chore/unreferenced-code from origin/main. Fix GitHub issue #409 (remove unreferenced code). Recheck every name against current main, and keep anything used by the branches feat/subtitle-download (#271), the community glossary work (#293) or feat/publish-backfill (#294). Do not push. Do not tick acceptance boxes.

## Acceptance criteria

- [x] High-confidence items with no caller on main or on those branches are removed, and the test suite passes.
- [x] Each medium item is removed or annotated.
- [x] `review_users.py reset-admin` still works.

## Evidence

<!-- close-gate:begin sha256=0be25834f2b0946645eb25bc73435c9a0bcb77f0f2f56387584471965407d01e -->

Head: ae746b8a738279ff261a65dd7e2b9dd9835130ea
Criteria sha256: 8c528b2ecfb62829145ec196278dc111f56bc3056a0425ea1265d3cb3db1e381

- reviewer: dubtitlerr-reviewer; review_sha ae746b8a738279ff261a65dd7e2b9dd9835130ea; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261229-unreferenced-code/reviewer-ae746b8.json; findings: 0 blocker, 0 should-fix, 1 nit, 0 info
- critic: dubtitlerr-critic; review_sha ae746b8a738279ff261a65dd7e2b9dd9835130ea; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261229-unreferenced-code/critic-ae746b8.json; findings: 0 blocker, 0 should-fix, 2 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52617184793/job/162822130988 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52617184793/job/162822130700 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52617184793/job/162822131227 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/162822473423                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52617189318/job/162822138426 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52617189318/job/162822139046 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52617189318/job/162822139182 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52617189318/job/162822138978 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52617189318/job/162822139254 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52617189318/job/162822138962 |

<!-- close-gate:end -->

## Result

Done on `f4b15b40`, not pushed. One name in issue #409 has gained a caller and stays; the rest of the high-confidence list is removed. No behaviour change is intended.

### What changed

- `common.py`: removed `built_subtitle_exists` and `stale_version_stamp`; dropped the mention of the latter in `superseded_stamp`.
- `generate.py`: removed `_stored_words_usable` and `parked_sidecars`; docstrings updated.
- `settings_connections.py`: removed `NAT64_PREFIX` (`NAT64_PREFIXES` stays).
- `review_users.py`: removed the unreachable fallback in `_set_password`.
- `review_auth.py`: removed `Forbidden`.
- `decisions.py`, `glossary_acquire.py`: removed `promote` and its mention in `_is_curated`.
- `publish_gate.py`: kept `_FAIL_RULES` / `_finding` / `fail_findings` / `regressions`, with a comment that they are for a re-pass stage and only tests call them.
- `review_requests.py`: kept `request_shows` and `shows`, with a comment that it is an operator command.
- `tests/test_common.py`, `tests/test_decisions.py`: removed the tests of the removed functions; the `record(promoted=...)` test now passes literal values.
- `tests/test_sidecar_followups.py`: the park and drop tests check the parked files on disk instead of calling `parked_sidecars`.

### Kept, against the issue's list

- `decisions.removal_matches_card`: called at `review_server.py:1624` on main (**verified**).

`parked_sidecars` goes although `feat/subtitle-download` (#271) still has a call at `generate.py:1258`. The branch inherited that line from older main and did not add it; `975dab96` removed it from main. A test merge (`git merge-tree --write-tree origin/main <ref>`) of the local and origin branch leaves only the definition (**verified**).

### Why `promote` went rather than being annotated

No code calls it, and no code outside tests passes `promoted=` to `decisions.record` (**verified**: `git grep -nw promoted -- '*.py' '*.sh' '*.ts' '*.svelte' ':!tests'`). Show-wide fixes are edited on the Glossary page (`review_glossary.py:201`). That this supersedes the planned promotion is my judgement.

### Evidence

- Callers: whole-word grep of main, `feat/subtitle-download` and `feat/publish-backfill` (local and origin), `feat/glossary-download`, `feat/glossary-names`, `research/community-sharing-design`, `plan/epic-community-sharing`; then the added lines of every unmerged local and origin branch for the removed names. No branch adds a call to a removed name.
- Project venv (Python 3.13), `PYTEST_XDIST_AUTO_NUM_WORKERS=8 python -m pytest -q`: exit 0.
- `python -m pytest -q tests/test_review_users_cli.py` (`reset-admin`): 10 passed.
- `ruff check .` passed; `ruff format --check` passed on the changed files.
- `procoder check --paths-from <(git diff --name-only origin/main)`: 0 blocking.
- Committed with hooks on.

### Escalations

1. My seat has no grant for `GITHUB_PAT` (403). I read #409 and #293 from the public API without a token.
2. `decisions.record` still takes `promoted`, which now has no producer. Left in place: stored decisions carry the field, and removing the parameter is beyond #409.
3. The full run prints a thread warning from `tests/test_repair_transport_retry.py:267` (`IndexError` in the test's fake server). The run still passes; this change does not touch that file.
4. No `changelog.d` fragment: nothing a user would see changes.
