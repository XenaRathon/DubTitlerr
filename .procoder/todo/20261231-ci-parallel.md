# ci: run tests in parallel

Status: open
Created: 2026-12-31
Type: code
Assigned: coder (Freebuff), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: .github/workflows/ci.yml, .procoder/todo/
Review: single
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-cipar, branch ci/parallel-tests. In .github/workflows/ci.yml add pytest-xdist to the test install line and run pytest with `-n auto`. Change nothing else. Confirm locally: PYTEST_XDIST_AUTO_NUM_WORKERS=8 /home/xena/work/dubtitlerr/DubTitlerr/.venv/bin/python -m pytest -n auto -q passes. Commit on the branch, no push (the user pushes workflow files).

## Acceptance criteria

- [ ] Every CI job that runs the suite runs it in parallel.
- [ ] The suite passes locally in parallel.

## Evidence
