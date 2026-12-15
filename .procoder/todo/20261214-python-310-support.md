# ci: support Python 3.10, the image's interpreter, until #112 (#102)

Status: open
Created: 2026-12-14
Type: code
Assigned: coder (Freebuff, Muse Spark 1.3)
Reason: user OK (2026-12-14) to the lead's stopgap for #102: the image (mccloud/subgen 2026.06.2) runs Python 3.10 while pyproject says >=3.11. #112 (own Python 3.12 base) settles it for good later.
Issue: XenaRathon/DubTitlerr#102
Owns: pyproject.toml (requires-python, classifiers), uv.lock (only if uv requires regenerating it), .github/workflows/ci.yml (the test matrix only), .github/dependabot.yml (the docker block only), Python source and tests only where needed for 3.10 compatibility, .procoder/todo/20261214-python-310-support.md (Result only)
Checkout: /home/xena/work/code/DubTitlerr-py310, branch `ci/python-310`, from origin/main 1454d00

## Description

1. **pyproject:** set `requires-python = ">=3.10"`, and fix any classifiers to match.
2. **CI:** add 3.10 to the test matrix in `.github/workflows/ci.yml`, keeping 3.11 and 3.13. Change nothing else in the workflow.
3. **Run the full suite under Python 3.10** (`uv python install 3.10` or the system's). Fix whatever uses 3.11+ features, for example:
   - `datetime.UTC`, `tomllib`, `typing.Self` / `StrEnum` / `ExceptionGroup`, `except*`;
   - `asyncio.TaskGroup`, `hashlib.file_digest`, `enum.verify`.
   - Fix each the smallest way: a stdlib alternative, `timezone.utc`, or a conditional import with a fallback that works on 3.10.
   - Don't add a dependency unless there's no stdlib route, and say so if you do (`tomli` for `tomllib` on 3.10 is acceptable, as a 3.10-only marker dependency).
   - #47 already fixed the files it touched (ruff target py310).
4. **Dependabot:** in the docker block of `.github/dependabot.yml`, ignore `mccloud/subgen` entirely, commented "base image replaced by #112". Another branch (chore/npm-group-ts6) edits the npm block of the same file; touch only the docker block.
5. **Imports:** report every module that fails to import, or that a test fails on, under 3.10 before your fixes, with the fix for each.

Commit on the branch. Don't push: this edits a workflow file, which the lead's token can't push, so the user will push it.

## Acceptance criteria

- [ ] requires-python is >=3.10; the CI matrix has 3.10, 3.11 and 3.13 and nothing else in the workflow changed.
- [ ] The full suite passes under Python 3.10 and under 3.11+ (both outputs pasted, with interpreter versions); every 3.10 fix is listed with its file:line and the 3.11 feature it replaced.
- [ ] Dependabot ignores mccloud/subgen in the docker block only; ruff passes; the gate passes; `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

## Result
