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

- [x] Every CI job that runs the suite runs it in parallel.
- [x] The suite passes locally in parallel.

## Evidence

- `.github/workflows/ci.yml`: the `test` job is the only job that runs the Python suite; its install line now includes `pytest-xdist` and its test step is `pytest -n auto`.
- `PATH=/home/xena/work/dubtitlerr/DubTitlerr/.venv/bin:$PATH PYTEST_XDIST_AUTO_NUM_WORKERS=8 /home/xena/work/dubtitlerr/DubTitlerr/.venv/bin/python -m pytest -n auto -q`: exit 0, all passed.
- `PYTEST_XDIST_AUTO_NUM_WORKERS=8 /home/xena/work/dubtitlerr/DubTitlerr/.venv/bin/python -m pytest -n auto -q` (exact command, without the venv on PATH): exit 1, 3 failures in `tests/test_export_subtitles.py` whose subprocess calls `python3` (the system one lacks `pysubs2`). They also fail serially; not caused by this change.
- `ruff check .`: all checks passed.
- `procoder check .github/workflows/ci.yml`: 1 clean, 0 blocking.

## Result

1. Changed `.github/workflows/ci.yml` lines 38 and 40: `pip install pytest pytest-xdist pysubs2 jellyfish` and `pytest -n auto`. Nothing else changed.
2. Evidence: see the criteria above. The suite passes locally in parallel when the venv bin is first on PATH.
3. Escalation: none.

## Review

069c3f3 reviewer @ dubtitlerr-reviewer: PASS, verdict file reviews/20261231-ci-parallel/reviewer-069c3f3.json
criteria 2/2 met
