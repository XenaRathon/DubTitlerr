# ci: run tests in parallel

Status: closed 2027-01-01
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

<!-- close-gate:begin sha256=ad0401e22395ba52fe5bad1ff0bbb3c1e94def441b879e2e97e6ac7c1db3c09c -->

Head: c434505d6838ec1004db26a34557e31c978b84aa
Criteria sha256: e5e13b120cee0f237c5c60dd2753031aa9c86e6951e9bf0055e62e7fd0494cde

- reviewer: dubtitlerr-reviewer; review_sha 069c3f337edafd3042251d7e88e3e910abe2be99; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261231-ci-parallel/reviewer-069c3f3.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53196960066/job/164735076469 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53196960066/job/164735076748 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53196960066/job/164735076712 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/164735268693                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53196964358/job/164735085614 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53196964358/job/164735085304 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53196964358/job/164735085578 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53196964358/job/164735085504 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53196964358/job/164735085674 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53196964358/job/164735085563 |

<!-- close-gate:end -->

## Result

1. Changed `.github/workflows/ci.yml` lines 38 and 40: `pip install pytest pytest-xdist pysubs2 jellyfish` and `pytest -n auto`. Nothing else changed.
2. Evidence: see the criteria above. The suite passes locally in parallel when the venv bin is first on PATH.
3. Escalation: none.

- `.github/workflows/ci.yml`: the `test` job is the only job that runs the Python suite; its install line now includes `pytest-xdist` and its test step is `pytest -n auto`.
- `PATH=/home/xena/work/dubtitlerr/DubTitlerr/.venv/bin:$PATH PYTEST_XDIST_AUTO_NUM_WORKERS=8 /home/xena/work/dubtitlerr/DubTitlerr/.venv/bin/python -m pytest -n auto -q`: exit 0, all passed.
- `PYTEST_XDIST_AUTO_NUM_WORKERS=8 /home/xena/work/dubtitlerr/DubTitlerr/.venv/bin/python -m pytest -n auto -q` (exact command, without the venv on PATH): exit 1, 3 failures in `tests/test_export_subtitles.py` whose subprocess calls `python3` (the system one lacks `pysubs2`). They also fail serially; not caused by this change.
- `ruff check .`: all checks passed.
- `procoder check .github/workflows/ci.yml`: 1 clean, 0 blocking.

## Review

069c3f3 reviewer @ dubtitlerr-reviewer: PASS, verdict file reviews/20261231-ci-parallel/reviewer-069c3f3.json
criteria 2/2 met
