# chore(release): changelog fragments so PRs stop conflicting on CHANGELOG.md

Status: closed 2026-12-18
Created: 2026-12-17
Type: code
Review: single
Assigned: coder (pi) - free, knows the repo's tooling
Reason: every PR adds a line under CHANGELOG [Unreleased], so whichever merges second conflicts and needs a merge commit and a re-review (six times on 2026-12-17). Maintainer chose fragments (option A), 2026-12-17.
Owns: changelog.d/ (new: README.md and .gitkeep), scripts/changelog_fold.py (new), tests/test_changelog_fold.py (new), CONTRIBUTING.md (changelog paragraph), docs/AGENT-GUIDE.md (PR checklist / changelog lines), AGENTS.md (only if it mentions CHANGELOG lines; then regenerate the per-editor copies with procoder agents), .github/PULL_REQUEST_TEMPLATE.md (if it exists; the changelog line), .procoder/todo/20261217-changelog-fragments.md (Result only). NOT CHANGELOG.md itself, NOT .github/workflows/, NOT scripts/check_docs_drift.py.
Checkout: worktree /home/xena/work/code/DubTitlerr-clfrag, branch `feat/changelog-fragments`, from origin/main c467ae6

## Description

1. **Fragments.** A PR adds one file `changelog.d/<short-slug>.md` instead of editing CHANGELOG.md. Format: first line is the section (`### Added`, `### Changed`, `### Fixed`, `### Removed`, `### Security`, matching the headings CHANGELOG.md already uses; read it), then the bullet line(s) exactly as they would appear in the CHANGELOG. changelog.d/README.md explains it in a few lines with an example. Unique file names mean two PRs never touch the same file.
2. **Fold script** `scripts/changelog_fold.py`, stdlib only: `--version X.Y.Z --date YYYY-MM-DD` moves the current [Unreleased] entries plus every fragment into a new `## X.Y.Z - date` section (the exact heading format CHANGELOG.md uses today), grouped under their `###` headings in the order the file already uses, leaves an empty [Unreleased], and deletes the folded fragments. `--dry-run` prints the new section and changes nothing. A fragment with an unknown heading or empty body is an error naming the file (exit 1, nothing written). Idempotent on no fragments and empty [Unreleased] (prints that there is nothing to fold).
3. **Docs.** CONTRIBUTING.md and the AGENT-GUIDE PR checklist say: add a changelog.d fragment, do not edit CHANGELOG.md. If AGENTS.md mentions CHANGELOG lines, update it and regenerate the copies (`procoder agents`).
4. Report in Result the one-line change the lead should make to the nightly release procedure (it lives outside the repo): run `scripts/changelog_fold.py --version X.Y.Z --date <today>` before tagging.

Tests (invented entries only): fold with [Unreleased] lines only, fragments only, both, several headings, an unknown heading (error, nothing written), empty fragment (error), dry-run writes nothing, no fragments (no-op), and the output heading matches the existing section format. Each fails without the code.

Gate: full suite (`PATH="$PWD/.venv/bin:$PATH" python -m pytest -q; echo EXIT=$?`) and procoder check. Commit with no AI trailer; don't push. Leave the Evidence section empty.

## Acceptance criteria

- [x] changelog.d/ with a README and the fragment format; scripts/changelog_fold.py folds [Unreleased] plus fragments into a dated version section, deletes folded fragments, supports --dry-run, and refuses bad fragments without writing.
- [x] Tests cover every case listed and fail without the code; CONTRIBUTING and the AGENT-GUIDE checklist point PRs at fragments (and AGENTS.md plus copies if it mentioned CHANGELOG).
- [x] Full suite and procoder check pass; diff --stat lists only Owns files; CHANGELOG.md and workflows untouched.

## Evidence

<!-- close-gate:begin sha256=581ead156552346217b5e4c0a74833dc164aa770b41efdace95047c1982956d9 -->

Head: f3483c95606105fbaf2f8e3c55a9b78e0825d67f
Criteria sha256: 07294e1947e4e3b35888acab619c65c5b0c77b20a8777153f8a661531c1d0b28

- reviewer: freebuff; review_sha a186db1d7514ffb45e97807826c2d2a510d231ad; verdict PASS; file /home/xena/work/code/.team/reviews/20261217-changelog-fragments/reviewer-a186db1.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50193953095/job/154798070392 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50193953095/job/154798069931 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50193953095/job/154798070530 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/154798459678                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50193957415/job/154798078001 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50193957415/job/154798078066 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50193957415/job/154798077577 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50193957415/job/154798078142 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50193957415/job/154798078280 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50193957415/job/154798078050 |

<!-- close-gate:end -->

## Result

Implemented on branch `feat/changelog-fragments`.

### What changed

- `changelog.d/README.md` and `.gitkeep`: fragment directory and format (first line `### Added|Changed|Fixed|Security|Removed`, then the bullet line(s) exactly as they should appear).
- `scripts/changelog_fold.py`: stdlib-only `--version X.Y.Z --date YYYY-MM-DD [--dry-run]` folder; validates every fragment before touching anything (unknown heading or empty body -> exit 1 naming the file, nothing written), moves `[Unreleased]` entries plus sorted fragments into a `## X.Y.Z - YYYY-MM-DD` section grouped in the order `CHANGELOG.md` uses (`Added`, `Changed`, `Fixed`, `Security`, `Removed`), leaves `[Unreleased]` empty, writes atomically, deletes folded fragment `.md` files (keeps `README.md`/`.gitkeep`), and no-ops with `nothing to fold` when both are empty.
- `tests/test_changelog_fold.py`: invented-entry tests for `[Unreleased]` only, fragments only, both, several headings/order, unknown heading, empty fragment, `--dry-run`, no-op, and heading format.
- `CONTRIBUTING.md`, `docs/AGENT-GUIDE.md` (convention and PR checklist), `.github/PULL_REQUEST_TEMPLATE.md`: point PRs at `changelog.d/<short-slug>.md` instead of editing `CHANGELOG.md` directly. Also updated `.procoder/github/PULL_REQUEST_TEMPLATE.md`, the procoder gate's master copy required to sync `.github/PULL_REQUEST_TEMPLATE.md`.
- `AGENTS.md` was not changed: it does not mention CHANGELOG lines, so no per-editor copies were regenerated. `CHANGELOG.md`, `.github/workflows/`, and `scripts/check_docs_drift.py` were not touched.

### Evidence

- RED first: `PATH="$PWD/.venv/bin:$PATH" python -m pytest -q tests/test_changelog_fold.py` failed at collection with `ModuleNotFoundError: No module named 'scripts.changelog_fold'`; after implementation the same file passed (8 tests).
- Full suite: `PATH="$PWD/.venv/bin:$PATH" python -m pytest -q` -> `EXIT=0` (output reached `[100%]`).
- Gate: `PATH="$PWD/.venv/bin:$PATH" procoder check` -> `EXIT=0`, `procoder gate: 6 clean, 0 unformatted, 0 unchecked, 1 out of scope, 15 hygiene finding(s) (0 blocking)`.
- Scope: `git status` shows only `changelog.d/`, `scripts/changelog_fold.py`, `tests/test_changelog_fold.py`, `CONTRIBUTING.md`, `docs/AGENT-GUIDE.md`, `.github/PULL_REQUEST_TEMPLATE.md`, `.procoder/github/PULL_REQUEST_TEMPLATE.md`, and this task file.

### Nightly release procedure change (one line)

Before tagging, run: `scripts/changelog_fold.py --version X.Y.Z --date <today>` (e.g. `python3 scripts/changelog_fold.py --version X.Y.Z --date 2026-12-17`) to fold the fragments and `[Unreleased]` entries into the dated release section.

### Escalations

None.

### Review verdicts

- a186db1d7514ffb45e97807826c2d2a510d231ad reviewer @ freebuff: PASS
