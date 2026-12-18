# feat(release): a "Contract changes" section at the top of every release's notes

Status: closed 2026-12-18
Created: 2026-12-18
Type: code
Review: single
Assigned: coder2 (pi) - wrote the fold-adjacent docs; small script change
Reason: downstream forks and packagers need env-var, stamp, file-name, TEXT_VERSION, default, webhook and image-tag changes called out first in each release; 0.4.4 shipped without such a section.
Owns: scripts/changelog_fold.py, tests/test_changelog_fold.py, changelog.d/README.md, skills/dubtitlerr-documentation/references/release-checklist.md, docs/AGENT-GUIDE.md (PR checklist line only), CONTRIBUTING.md (fragment section only), .procoder/todo/20261218-contract-changes-notes.md (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-contract, branch `feat/contract-changes-notes`, from origin/main bb9e7d3

## Description

Mechanism (decided): a fragment heading `### Contract changes` that `scripts/changelog_fold.py` always places FIRST in the folded version section, before Added/Changed/Fixed/Removed/Security. If no fragment in the release carries it, the fold still writes `### Contract changes` with the single line `- None.` so the section is never omitted. A contract change is: an env var added, renamed or removed; a changed default; stamp or output file names (e.g. `.dubtitles.done`, `OUTPUT_SUFFIX`); `TEXT_VERSION` / `TRANSCRIBE_VERSION`; webhook routes or payloads; image tags.

1. Extend the fold script and its tests (ordering, the `- None.` default, a fragment that carries both a contract line and an Added line, dry-run output).
2. Document it in changelog.d/README.md and CONTRIBUTING's fragment section: a PR that changes any item above adds a `### Contract changes` line in its fragment, besides its normal heading.
3. Add a release-checklist step in skills/dubtitlerr-documentation/references/release-checklist.md: before tagging, read the folded Contract changes section against `git diff <last tag>..HEAD` for settings_registry.py, common.py version constants and stamp names, webhook routes and Dockerfiles; a release without the section is not tagged.
4. AGENT-GUIDE PR checklist: one line pointing at the rule.
5. Add a fragment for this change itself (### Changed) and NOT a contract line (it changes no contract).
   Gate: full suite (`PATH="$PWD/.venv/bin:$PATH" python -m pytest -q; echo EXIT=$?`), procoder check, and `python3 -I scripts/changelog_fold.py --version 0.4.5 --date 2026-12-19 --dry-run` output pasted. Commit with no AI trailer, don't push. Leave the Evidence section empty.

## Acceptance criteria

- [x] The fold places `### Contract changes` first in every folded version section, with `- None.` when no fragment has one; tests cover ordering, the default, a mixed fragment and dry-run.
- [x] changelog.d/README.md, CONTRIBUTING, AGENT-GUIDE and the release checklist describe the rule and what counts as a contract change.
- [x] Full suite and procoder check pass; diff --stat lists only Owns files.

## Evidence

<!-- close-gate:begin sha256=f8d65a19765b7c3d0822e14d7d2db92a8b578fbf4829ec47b0d4233a76df9882 -->

Head: 5e04bca6f6c2523e55761a7e2952a0b497e8b683
Criteria sha256: fd00068216ff2c9173b3cf4784f82854efce449e1517d5eec7aa7952b30e60eb

- reviewer: code-reviewer; review_sha 3cf63092d1152ade6807f83950c2597166d5e074; verdict PASS; file /home/xena/work/code/.team/reviews/20261218-contract-changes-notes/reviewer-3cf6309.json; findings: 0 blocker, 0 should-fix, 2 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50392404621/job/155473573585 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50392404621/job/155473573426 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50392404621/job/155473573073 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/155473944408                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50392415566/job/155473600884 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50392415566/job/155473600358 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50392415566/job/155473600713 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50392415566/job/155473600787 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50392415566/job/155473601113 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50392415566/job/155473600936 |

<!-- close-gate:end -->

## Result

Implemented on `feat/contract-changes-notes` (not pushed).

- `scripts/changelog_fold.py`: added `### Contract changes` as the first section in `SECTION_ORDER`; fragments can now carry multiple `###` section headings; every folded release section includes `### Contract changes` first, with `- None.` when nothing supplies one; fragment files are unlinked once even when they contain several sections; docstring updated.
- `tests/test_changelog_fold.py`: updated existing expectations for the always-present section and added tests for ordering first, the `- None.` default, contract-only and mixed fragments (contract + Added/Changed), and dry-run output; 12 tests pass.
- `changelog.d/README.md`: documents multiple section headings per fragment, the contract-change definition (env vars added/renamed/removed, changed defaults, stamp/output filenames, `TEXT_VERSION`/`TRANSCRIBE_VERSION`, webhook routes/payloads, image tags), the `### Contract changes` section, and the `- None.` default.
- `CONTRIBUTING.md` fragment section: added the Contract changes rule and definition.
- `skills/dubtitlerr-documentation/references/release-checklist.md`: added step 8 auditing the folded Contract changes section against `git diff <last tag>..HEAD` for `settings_registry.py`, `common.py` version constants and stamp names, webhook routes and Dockerfiles; a release without the section is not tagged.
- `docs/AGENT-GUIDE.md` PR checklist: added one line pointing at the contract-change fragment rule.
- `changelog.d/contract-changes.md`: added the fragment for this change under `### Changed` with no contract line (this change adds no contract item).

Dry-run output (`python3 -I scripts/changelog_fold.py --version 0.4.5 --date 2026-12-19 --dry-run`):

```markdown
## 0.4.5 - 2026-12-19

### Contract changes

- None.

### Changed

- **Release notes: a `### Contract changes` section comes first in every folded release.** `scripts/changelog_fold.py` places it at the top of the new release section, writing `- None.` when no fragment supplies one; fragments can carry more than one section heading.
```

Verification: full suite `PATH="$PWD/.venv/bin:$PATH" python -m pytest -q` -> `EXIT=0`; `procoder check` -> `procoder gate: 7 clean, 0 unformatted, 0 unchecked, 0 out of scope, 24 hygiene finding(s) (0 blocking)`. The Evidence section remains empty.

### Review verdicts

- 3cf63092d1152ade6807f83950c2597166d5e074 reviewer @ code-reviewer: PASS
