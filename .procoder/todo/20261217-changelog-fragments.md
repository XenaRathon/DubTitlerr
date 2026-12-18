# chore(release): changelog fragments so PRs stop conflicting on CHANGELOG.md

Status: open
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

- [ ] changelog.d/ with a README and the fragment format; scripts/changelog_fold.py folds [Unreleased] plus fragments into a dated version section, deletes folded fragments, supports --dry-run, and refuses bad fragments without writing.
- [ ] Tests cover every case listed and fail without the code; CONTRIBUTING and the AGENT-GUIDE checklist point PRs at fragments (and AGENTS.md plus copies if it mentioned CHANGELOG).
- [ ] Full suite and procoder check pass; diff --stat lists only Owns files; CHANGELOG.md and workflows untouched.

## Evidence

## Result

