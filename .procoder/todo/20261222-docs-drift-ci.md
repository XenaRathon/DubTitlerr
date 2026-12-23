# ci: run the docs drift checker on pull requests

Status: closed 2026-12-23
Created: 2026-12-22
Type: code
Review: single
Route: none
Assigned: coder@pi OpenDesign 1214 (code-coder2), reviewer: (code-reviewer2)
Reason: the checker was merged without a CI step (task 20261217-docs-drift-checker suggested one); the owner asked for it on 2026-12-22.
Owns: .github/workflows/docs-drift.yml (new), changelog.d/ (one new fragment), .procoder/todo/20261222-docs-drift-ci.md (Result section only)
Checkout: worktree /home/xena/work/code/DubTitlerr-driftci, branch `ci/docs-drift`, from origin/main

## Description

Read `~/work/code/.team/roles/coder.md` and `AGENTS.md` first. Then the "Suggested workflow step" in `.procoder/todo/20261217-docs-drift-checker.md`, `scripts/check_docs_drift.py` and `.github/workflows/ci.yml`.

Add `.github/workflows/docs-drift.yml`:

- Trigger on `pull_request` only, with the path filter from the suggestion plus the workflow file itself. No schedule: on main the site is updated after the release tag, so a scheduled run would fail every release night.
- Release pull requests (head branch `release/*`) bump the version before the site is updated and would always fail: skip the job for them, and say so in a comment.
- Check out the app, shallow-clone the public `XenaRathon/dubtitlerr.com` and `XenaRathon/DubTitlerr-subtitles` beside it, read the version from `pyproject.toml`, and run the checker with `--app`, `--site`, `--version`, `--subtitles`. No `--strict`.
- `permissions: contents: read`, no secrets, `pull_request` (never `pull_request_target`), actions pinned to the same commit SHAs `ci.yml` uses, `persist-credentials: false`, a timeout, and a concurrency group like `ci.yml`.

Verify locally that the exact command the job runs reports no failure for current main against the current site and subtitles repos, using shallow clones in a temporary directory; paste the output. If it does fail on main, stop and report what drifted; do not edit docs.

Gate: `git diff --name-only origin/main | PATH="$PWD/.venv/bin:$PATH" procoder check --paths-from -`. Changelog fragment under `### Added`. One commit, no AI trailer, don't push. Format this task file. Leave the Evidence section empty and the boxes unticked.

## Acceptance criteria

- [x] The workflow runs on pull requests that touch docs or the checker, skips `release/*` branches, needs no secret and has read-only permissions.
- [x] The job's command passes locally on current main with the current public site and subtitles repos (output pasted).
- [x] Actions are pinned by commit SHA; one changelog fragment; the diff touches only Owns files; `procoder check` on the changed files passes.

## Evidence

<!-- close-gate:begin sha256=0d4a3d5ab2ca92f9edf2808c8217e0d9283d2e137650ddf2dfccad4a3c66915c -->

Head: 53d65f0af353ab2e0169dd5acd768d979043baa3
Criteria sha256: 667b56bfd5d3fa25efb09828755359d74bfc9ca53d2a22c72297cb4631f76eb0

- reviewer: code-reviewer2; review_sha a444a3a44aa96c48f54527374b168137464ae648; verdict PASS; file /home/xena/work/code/.team/reviews/20261222-docs-drift-ci/reviewer-a444a3a.json; findings: 0 blocker, 0 should-fix, 2 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51213807041/job/158186772383 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51213807041/job/158186772476 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51213807041/job/158186772096 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/158187027959                         |
| docs-drift                      | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51213810407/job/158186776649 |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51213810260/job/158186776696 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51213810260/job/158186776705 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51213810260/job/158186776689 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51213810260/job/158186776600 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51213810260/job/158186776916 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51213810260/job/158186776254 |

<!-- close-gate:end -->

## Result

### What changed

- `.github/workflows/docs-drift.yml` (new) — pull-request-only docs-drift workflow path-filtered for docs, issue templates, checker rules and itself; skips `release/*` in a job condition with a comment explaining why; read-only permissions, SHA-pinned checkout/setup-python actions matching `ci.yml`, `persist-credentials: false`, timeout and ci-style concurrency; shallow-clones the site and subtitles repos beside the app, reads the version from `pyproject.toml`, and runs `scripts/check_docs_drift.py` with `--app`, `--site`, `--version`, `--subtitles` (no `--strict`).
- `changelog.d/docs-drift-ci.md` (new) — one `### Added` changelog fragment.
- `.procoder/todo/20261222-docs-drift-ci.md` — Result section only.

### Evidence

- `actionlint .github/workflows/docs-drift.yml` → exit 0.
- Local run of the job command with shallow clones in a temporary directory; app `2767cc1`, site `501cb6d`, subtitles `4f2395f`, version `0.4.6`:

  ```
  python3 scripts/check_docs_drift.py --app . --site ../dubtitlerr.com --version "$version" --subtitles ../DubTitlerr-subtitles
  OK: no drift found.
  EXIT=0
  ```

- Full test suite: `PATH="$PWD/.venv/bin:$PATH" python -m pytest -q; echo EXIT=$?` → `EXIT=0`.
- Gate: `git diff --name-only origin/main | PATH="$PWD/.venv/bin:$PATH" procoder check --paths-from -` → exit 0: `procoder gate: 3 clean, 0 unformatted, 0 unchecked, 0 out of scope, 2 hygiene finding(s) (0 blocking)` (the 2 info findings are pre-existing in `release.yml` and `Dockerfile.builder`).
- The Evidence section stays empty and the acceptance boxes stay unticked.

### Escalations

None.

## Review

a444a3a reviewer @ code-reviewer2: PASS, verdict file reviews/20261222-docs-drift-ci/reviewer-a444a3a.json
criteria 3/3 met

1. [F1] `.github/workflows/docs-drift.yml:5` — nit: The path filter omits pyproject.toml, which the checker reads for the version (rule_version_pinned collects pyproject.toml and requires `version = "<v>"`). A pull request that changes only pyproject.toml would not run the workflow. This matches the suggestion in .procoder/todo/20261217-docs-drift-checker.md, so it is a suggestion-level gap; a version bump PR also changes README/CHANGELOG/docs, so the workflow still triggers in practice. Fix: add "pyproject.toml" to the paths list.
2. [F2] `.github/workflows/docs-drift.yml:1` — nit: A contributor's docs pull request that changes the README Quickstart (or the version) fails the checker until the public site is updated, and the contributor cannot fix that in the app PR: quickstart-parity compares the app README block with the site's install block, and the site is a separate repository updated after the release tag. Typical docs edits (typos, new sections) do not trip the rules, so this is narrow, but such a PR is blocked for a reason outside the contributor's control. Fix: document the limitation in the workflow comment or the contributing docs, or scope the site-dependent rules to release PRs.
