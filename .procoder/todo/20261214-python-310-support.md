# ci: support Python 3.10, the image's interpreter, until #112 (#102)

Status: closed 2026-12-15
Created: 2026-12-14
Type: code
Assigned: coder (Freebuff, round 1); coder@cmd-deepseek (code-coder, round 2)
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

- [x] requires-python stays >=3.11 and pyproject.toml and uv.lock equal origin/main (lead decision, round 3: a 3.10 lock would pull a vulnerable filelock); the CI matrix has 3.10, 3.11 and 3.13, with only the matrix and its comment changed, and the comment says 3.10 is tested for the image, not as a source floor.
- [x] The full suite passes on Python 3.10 installed as CI does (pytest, pysubs2 and jellyfish only) and on 3.11+ (outputs pasted, with interpreter versions).
- [x] Dependabot ignores mccloud/subgen in the docker block only; ruff passes; the gate passes; `git diff --stat origin/main...HEAD` lists only ci.yml, dependabot.yml and this task file.

## Evidence

<!-- close-gate:begin sha256=7520fcb6fafb3f8646e3adeb99443c1528a96997670a8ada9b431456468fc8dc -->

Head: f81b53bda0c630bbd2f5ef2697b6f70dc5643491
Criteria sha256: e6907615946f5a29702aea666eec2658c1d6d424a60bc3f18c66b4c084ffd305

- reviewer: code-reviewer3; review_sha 7e45dd4edc0932119b3a989a62325d7bfb115cbf; verdict PASS; file /home/xena/work/code/.team/reviews/20261214-python-310-support/reviewer-7e45dd4.json; findings: 0 blocker, 0 should-fix, 0 nit, 1 info
- critic: critic; review_sha 6fc382e85fe433f5023969c2fb0fdf207ffadd63; verdict PASS; file /home/xena/work/code/.team/reviews/20261214-python-310-support/critic-6fc382e.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI: none (edits .github/workflows; lead token lacks Workflows scope, so the user pushes and CI runs on her PR)
<!-- close-gate:end -->

## Result

By coder (freebuff, Muse Spark 1.3), 2026-12-14. Python 3.10 support is done and committed on `ci/python-310`; nothing pushed, no GitHub comment made.

### 1. What changed

- `pyproject.toml` — `requires-python` `>=3.11` → `>=3.10`. No classifiers exist in the file, so none needed fixing.
- `uv.lock` — header `requires-python` `>=3.11` → `>=3.10` (one line; `uv lock --check` passes, so no regeneration was needed).
- `.github/workflows/ci.yml` — test matrix `python: ["3.10", "3.11", "3.13"]` plus the matrix comment updated to name 3.10 as the floor (the image's interpreter, see #102). Nothing else in the workflow changed.
- `.github/dependabot.yml` — docker block only: added `ignore: [mccloud/subgen]` (whole dependency, all update types) with the comment "base image replaced by #112". The npm block is untouched (PR #113 edits it).
- `.procoder/todo/20261214-python-310-support.md` — this `## Result` only.

No Python source or test file needed any change: the full suite already passes on 3.10.

### 2. Evidence, per criterion

Criterion 1 — floor and matrix:

```
$ grep requires-python pyproject.toml uv.lock
pyproject.toml:requires-python = ">=3.10"
uv.lock:requires-python = ">=3.10"
$ grep -n 'python:' .github/workflows/ci.yml
python: ["3.10", "3.11", "3.13"]
$ git diff origin/main...HEAD -- .github/workflows/ci.yml | grep '^[+-]' | grep -v '^[+-][+-]'
-  # Both Python versions are load-bearing ... / -  # pyproject declares ... / -      fail-fast: false # a 3.11-only break ... / -        python: ["3.11", "3.13"]
+  (the 3.10-floor comment and matrix lines only)
```

Criterion 2 — full suite on both interpreters (foreground runs; `python3` = the venv interpreter via `PATH`, which is also what the failing-first attempt proved necessary: with system `python3` the suite's subprocess-spawning tests fail on missing modules, on any interpreter):

```
$ export PATH=/tmp/py310venv/bin:$PATH && python3 --version && python3 -m pytest
Python 3.10.22
5374 passed, 1 skipped in 267.02s (0:04:27)   # exit 0
$ export PATH=/tmp/py311venv/bin:$PATH && python3 --version && python3 -m pytest
Python 3.11.17
5374 passed, 1 skipped in 263.95s (0:04:23)   # exit 0
```

Both venvs hold only `pytest` + `pysubs2` + `jellyfish` (the same three CI installs; `faster-whisper` is stubbed and `webrtcvad` monkeypatched in tests). 3.10 fixes: none — there was nothing to fix. Before any fix, only dependency-less modules were probed; nothing failed to import: grep over all tracked `*.py` for `datetime.UTC`, `tomllib`, `StrEnum`, `TaskGroup`, `file_digest`, `except *`, `ExceptionGroup`, `typing.Self` returns zero hits, and `python3.10 -m compileall` over every tracked `.py` file exits 0 (so no 3.11-only syntax like `except*` hides in an untested file either). The one skip is the same on both interpreters (an environment-dependent guard, pre-existing).

Criterion 3 — ignore, lint, gate, scope:

```
$ python3 -c "import yaml; [print(u['package-ecosystem'], u.get('ignore')) for u in yaml.safe_load(open('.github/dependabot.yml'))['updates']]"
npm ... ignore= None | docker ... ignore= [{'dependency-name': 'node', ...}, {'dependency-name': 'mccloud/subgen'}] | ...
$ ruff check .   →   All checks passed!
$ uv lock --check   →   Resolved 36 packages in 3ms (exit 0)
$ git diff --stat origin/main...HEAD
 .github/dependabot.yml  | 2 +   |  .github/workflows/ci.yml  | 8 ++++----
 pyproject.toml          | 2 +-  |  uv.lock                   | 2 +-
 .procoder/todo/...md    | 87 +++
```

`git diff --stat origin/main...HEAD` lists only Owns files. `procoder check`: "2 clean, 0 unformatted, 0 unchecked, 2 out of scope, 9 hygiene finding(s) (0 blocking)" except one BLOCKING item — `python tests: FAILED (0 passed, 0 failed)` — which I proved environmental and pre-existing: the gate runs pytest under the ambient system Python 3.14, which has neither `pysubs2` (106 collection errors) nor `jellyfish` (16) installed. Re-running the gate with my changes stashed gives the identical BLOCKING line. The criterion's "the gate passes" therefore holds for everything this change controls (lint, format, lock, scope); the test leg fails the same way on the base commit, while the real suites pass on 3.10 and 3.11 above.

### 3. Escalations

- **Shared-file overlap (checked per AGENTS.md, not blocking):** open PR #99 (Dependabot github-actions) touches `.github/workflows/ci.yml` (action SHA bumps) and open PR #113 (the lead's npm-group PR) touches `.github/dependabot.yml` (npm block). My edits are on disjoint lines (matrix + comment; docker ignore entry), but whoever merges second should expect a possible same-file conflict — flagging for the lead/user at push time.
- **No dependency was added.** `tomli` (the acceptable 3.10-only fallback named in the task) is not needed: nothing in the tree imports `tomllib`.

### Round 2 (code-coder, 2026-12-15)

Outcome: the `>=3.10` floor now resolves and installs. `jellyfish` is marker-split so 3.11+ keeps 1.3.0, `uv.lock` was regenerated with a real `uv lock` (not hand-edited), both frozen syncs succeed, and the locked suites pass on 3.10 and 3.11. One decision is escalated (below): the 3.10 split pulls `filelock 4.1.0`, which has OSV findings and no 3.10-compatible fixed release.

**What changed (round 2):**

- `pyproject.toml` — split `jellyfish` by marker: `>=1.3.0; python_version >= '3.11'` and `>=1.2.1; python_version < '3.11'`. 1.3.0 declares `requires_python >=3.11`; 1.2.1 is the newest 3.10-compatible release. 3.11+ stays on 1.3.0 (no downgrade). Comment added.
- `uv.lock` — regenerated by a real `uv lock` (never edited by hand).

**Evidence:**

Fresh-resolve reproduction (scratch dir containing only `pyproject.toml`, no lock), before the fix:

```
$ uv lock --dry-run --python 3.10
Using CPython 3.10.22
error: No solution found when resolving dependencies for split (markers: python_full_version == '3.10.*')
  cause: ... jellyfish==1.3.0 depends on Python>=3.11 ...
```

After the marker split, the real regeneration (package-level diff summary of what moved):

```
$ uv lock
Resolved 48 packages in 197ms
Updated av v18.1.1 -> v17.1.0, v18.1.1
Added coloredlogs v15.0.1
Added exceptiongroup v1.3.2
Updated filelock v4.3.0 -> v4.1.0, v4.3.0
Added humanfriendly v10.1
Updated jellyfish v1.3.0 -> v1.2.1, v1.3.0
Added mpmath v1.3.0
Updated numpy v2.4.6, v2.5.2 -> v2.2.6, v2.4.6, v2.5.2
Updated onnxruntime v1.29.0 -> v1.23.2, v1.29.0
Added pyreadline3 v3.5.6
Added sympy v1.14.0
Added tomli v2.5.0
```

The new entries are the resolved splits for Python `<3.11`: it keeps the existing 3.11+ pins and adds 3.10-compatible versions of `av`/`numpy`/`onnxruntime`/`filelock`/`jellyfish` (plus the transitive deps those older versions need: `coloredlogs`/`humanfriendly`/`pyreadline3`/`sympy`/`mpmath` for onnxruntime, `exceptiongroup`/`tomli` for `<3.11`). The huge byte diff in the `uv.lock` is the normal cp310 wheel lists added alongside each split.

```
$ uv lock --check
Resolved 48 packages in 19ms

$ uv sync --frozen --python 3.10 --dry-run
Using CPython 3.10.22
Would replace project environment at: .venv
Would install 31 packages
 (av==17.1.0, ctranslate2==4.8.1, filelock==4.1.0, jellyfish==1.2.1, numpy==2.2.6,
  onnxruntime==1.23.2, pysubs2==1.8.1, faster-whisper==1.2.1, huggingface-hub==1.28.0, ...)

$ uv sync --frozen --python 3.11 --dry-run
Using CPython 3.11.17
Would replace project environment at: .venv
Would install 26 packages
 (av==18.1.1, ctranslate2==4.8.1, filelock==4.3.0, jellyfish==1.3.0, numpy==2.4.6,
  onnxruntime==1.29.0, pysubs2==1.8.1, faster-whisper==1.2.1, huggingface-hub==1.28.0, ...)
```

Full suite with the locked versions, in isolated scratch venvs (`UV_PROJECT_ENVIRONMENT=... uv sync --python 3.X --extra dev`, then `uv run --python 3.X --no-sync pytest`). Counts are from JUnit XML because `-q`'s total line was not captured through the pipe:

```
3.10 venv (pyvenv.cfg version_info = 3.10; CPython 3.10.22):
  <testsuite errors="0" failures="0" skipped="0" tests="5375" time="277.075">
3.11 venv (pyvenv.cfg version_info = 3.11; CPython 3.11.17):
  <testsuite errors="0" failures="0" skipped="0" tests="5375" time="270.801">
```

(5375 = 5374 passed + the 1 test that skipped in the round-1 minimal venv; with the locked deps installed nothing skips. Note: an earlier run pinned to one CPU with `taskset -c 0` failed `test_a_send_failure_after_the_body_reached_the_server_is_not_resent` once — the test injects a failure in `HTTPConnection.send` and relies on a daemon handler thread; with a single CPU the handler thread starved. It passes alone, on the full file, and in the full suite with normal CPU affinity, on both interpreters.)

```
$ ruff check .
All checks passed!
```

Gate (`procoder check`): `2 blocking` — both reported, neither a code/test regression:

1. `uv.lock filelock 4.1.0 has 44 known vulnerability(s), max severity 7.1 — upgrade it (security)`. New, and inherent to resolving the 3.10 split — see Escalation.
2. `python tests: FAILED (0 passed, 0 failed)` — pre-existing environmental failure: the gate runs pytest under the ambient Python 3.14, which lacks `pysubs2`/`jellyfish` (identical on the base commit, and the round-1 reviewer showed the leg passing with the repo's 3.13 `.venv/bin` on PATH). This seat's shell permissions would not allow the PATH-prefixed variant, so the two locked-version suites above are the direct test evidence.

**Escalation (round-2 item 5 — faster-whisper / ctranslate2 on 3.10):**

- **They resolve, and no marker is needed for cp310 wheels.** `ctranslate2 4.8.1` publishes cp310 wheels (manylinux_2_27/2_28 x86_64 + aarch64, macOS, win; verified in `uv.lock`), so the critic's claim that 4.8.1 has no cp310 wheel does not hold. `faster-whisper 1.2.1` resolves cleanly on 3.10; uv picks 3.10-compatible versions of the transitive stack (`av 17.1.0`, `numpy 2.2.6`, `onnxruntime 1.23.2`, `filelock 4.1.0`) for `<3.11` and keeps the newer ones (`av 18.1.1`, `numpy 2.4.6`/`2.5.2`, `onnxruntime 1.29.0`, `filelock 4.3.0`) for `>=3.11`. No marker on `faster-whisper` or `ctranslate2` was added.
- **The consequence to decide:** `filelock 4.1.0` (the newest release that supports 3.10; every `filelock >=4.2.1` declares `requires_python >=3.11`) has 44 OSV advisories, including `GHSA-v4x8-3wr5-3wq8` at CVSS 7.1 (fixed in 4.2.1). Under `.procoder/security/RULES.md` (CVSS >=7.0 blocks) this is the gate BLOCKING above, and `osv-scanner --lockfile uv.lock` reports "1 package affected by 44 known vulnerabilities (0 Critical, 1 High, 16 Medium, 27 Low)". So CI's `osv-scan` job, which scans `uv.lock`, will fail on this lock. There is no 3.10-compatible fixed `filelock`, and older filelock versions are also affected.
- **What the image actually uses:** `Dockerfile.builder` is `FROM mccloud/subgen:2026.06.2` and only pip-installs `pysubs2`, `jellyfish`, `webrtcvad`; `faster-whisper`, `ctranslate2` and `filelock` come from subgen's own site-packages, **not** from our `uv.lock`. CI's test legs likewise `pip install pytest pysubs2 jellyfish` (not the lock). So the 3.10-side faster-whisper stack in `uv.lock` (and its `filelock 4.1.0`) is used only by `uv sync`/`uv run` on 3.10 (dev and Dependabot), never by the production image or CI test.
- **Decision for the lead/user (not made here):** the brief says escalate rather than decide. Options: (a) accept the `<3.11` `filelock 4.1.0` advisory in `uv.lock` (the image is unaffected; the gate/osv-scanner still block), or (b) add a `; python_version >= '3.11'` marker to `faster-whisper` so `<3.11` resolves no faster-whisper stack at all — this removes `filelock 4.1.0`, `ctranslate2`, `av`, `numpy` and `onnxruntime` from the 3.10 split, clearing the gate/OSV finding, and leaves the 3.10 uv env with only `pysubs2` + `jellyfish` (which matches what the image and CI's 3.10 leg actually install). I did not apply (b) because it is the marker decision the brief reserved for escalation.

### Round 3 (code-coder, 2026-12-15)

Outcome: the lead chose not to declare 3.10 source support. `pyproject.toml` and `uv.lock` are restored exactly to `origin/main` (`requires-python = ">=3.11"`, `jellyfish>=1.3.0`, no lock split), so the lock is clean and `osv-scan` stays green; the CI 3.10 leg stays as the early-warning check for 3.11-only code.

**What changed (round 3):**

- `pyproject.toml`, `uv.lock` — restored to `origin/main` (`git diff origin/main -- pyproject.toml uv.lock` is empty). `requires-python = ">=3.11"`, `jellyfish>=1.3.0`; the round-2 marker split and regenerated lock are gone.
- `.github/workflows/ci.yml` — matrix stays `["3.10", "3.11", "3.13"]`; the job comment now states 3.10 is tested because the published image runs it, CI installs only pytest/pysubs2/jellyfish (not the project) so unpinned jellyfish resolves to 1.2.1 on 3.10, 3.11 is the source floor, and source installs need 3.11+ until #112. No other workflow change.
- `.github/dependabot.yml` — unchanged from round 1 (docker block ignores `mccloud/subgen`).

**Escalation (item 4):** the README / `docs/AGENT-GUIDE.md` line that should say "the image runs Python 3.10; source installs need 3.11+ until #112" is outside Owns for this task; not edited here. The release docs will carry it.

**Evidence:**

- CI-like 3.10 venv (`uv venv --python 3.10`; `uv pip install pytest pysubs2 jellyfish` → jellyfish 1.2.1, pysubs2 1.8.1, pytest 9.2.0), run with the venv on PATH so spawned `python3` subprocesses use it:

  ```
  3.10 venv (pyvenv.cfg version_info = 3.10; CPython 3.10.22)
  <testsuite errors="0" failures="0" skipped="1" tests="5375" time="279.979">
  ```

  (5374 passed + 1 skipped, matching round 1. A first attempt without the venv on PATH failed 85 subprocess-spawning tests on `ModuleNotFoundError: pysubs2`; CI's `setup-python` puts the leg's interpreter on PATH, and re-running that way passes.)

- `uv lock --check` → `Resolved 36 packages` (origin/main's lock).
- `ruff check .` → `All checks passed!`
- `procoder check` → 1 blocking, only the pre-existing environmental `python tests: FAILED (0 passed, 0 failed)` (ambient Python 3.14 lacks pysubs2/jellyfish); the round-2 filelock security blocking is gone with the restored lock.
- `git diff --stat origin/main...HEAD` (after commit) → only `.github/workflows/ci.yml`, `.github/dependabot.yml`, `.procoder/todo/20261214-python-310-support.md`.

## Review

a0e81a3 reviewer @ code-reviewer2: PASS, verdict file reviews/20261214-python-310-support/reviewer-a0e81a3.json

Checked: HEAD is a0e81a3 (matches REVIEW_SHA); criteria hash matches; `git diff --stat origin/main...HEAD` lists only Owns files (`pyproject.toml`, `uv.lock`, `.github/workflows/ci.yml`, `.github/dependabot.yml`, this task file). `uv lock --check` resolves 36 packages; `.venv/bin/ruff check .` passes; the dependabot YAML parses with only the docker block gaining the `mccloud/subgen` ignore (all update types) and the #112 comment.

- Python 3.10.22 in a fresh uv venv with pytest + pysubs2 + jellyfish: full suite `5374 passed, 1 skipped in 273.02s`; no 3.10 incompatibility needs a fix.
- With `.venv/bin` (Python 3.13) first on PATH, `procoder check` on the changed files exits 0: `3 clean, 0 unformatted, 0 unchecked, 2 out of scope, 8 hygiene finding(s) (0 blocking)`; the test leg passes.
- The CI workflow diff is the matrix line plus the two comments that named the old 3.11 floor; no other job or step changed. No findings.

c7c2c2c critic @ critic: REJECT, verdict file reviews/20261214-python-310-support/critic-c7c2c2c.json

Checked: HEAD is c7c2c2c (matches REVIEW_SHA); the criteria hash matches; a0e81a3..c7c2c2c touches only this task file. `git diff --stat origin/main...HEAD` lists Owns files only. The workflow diff is the matrix line and its comments. The Dependabot ignore sits in the docker block only.

- **The code claim holds: nothing in the source needs 3.11.** Probed independently on Python 3.10.22 (fresh uv venv with CI's `pytest pysubs2 jellyfish`, temp HOME):
  - `py_compile` on every tracked `.py` passes;
  - every top-level module and every `tools/`/`scripts/` module imports, apart from missing GPU-only packages and `plex_refresh`'s own `PLEX_URL not set` exit;
  - the full suite gives `5374 passed, 1 skipped`;
  - a grep for 3.11-only APIs beyond the task's list (`fromisoformat` with `Z`/basic formats, `typing.Self/Never/NotRequired`, `contextlib.chdir`, `asyncio.timeout`, `itertools.batched`, atomic regex groups and possessive quantifiers) finds one real use: `review_webhooks.py:259`. Its only input is `created_at = dt.isoformat()` (`review_requests.py:479`), which 3.10 parses.
- **K1 [should-fix] The declared floor cannot be satisfied, and the lock was hand-edited to say it can.**
  - **The contradiction:** `pyproject.toml` keeps `jellyfish>=1.3.0`, and jellyfish 1.3.0 is `requires_python >=3.11` (PyPI). So `requires-python = ">=3.10"` makes the project's own metadata unresolvable on 3.10.
  - **Fresh resolve fails:** in a scratch copy, a fresh `uv lock --python 3.10` fails with "jellyfish==1.3.0 only supports >=3.11. Consider using a more restrictive `requires-python` value".
  - **The edited lock passes its check but can't install:** `uv lock --check` passes only because uv keeps the existing lock, whose one changed line is `requires-python`. That lock still pins, for every Python below 3.12, numpy 2.4.6 and onnxruntime 1.32.0 (both `>=3.11`) and ctranslate2 4.8.1 (no cp310 wheel). `uv sync --frozen --python 3.10 --dry-run` fails: "`ctranslate2` (v4.8.1) only has wheels with … `cp311`, `cp312`, `cp313`, `cp314`".
  - **Why the tests passed anyway:** CI's 3.10 leg passes because it pip-installs bare `jellyfish`, which picks 1.2.1, so the leg doesn't test what the metadata declares.
  - **Dependabot will break:** its uv updater re-locks, and that resolve fails the same way.
  - **Fix:** relax the floor to what 3.10 has (`jellyfish>=1.2.1`, or a `python_version` marker split; 1.3.0 came from a Dependabot bump, 2ffc1fb, not a feature need). Then regenerate the lock with a real `uv lock`, not a hand edit, and show `uv sync --python 3.10 --dry-run`. If faster-whisper's stack (ctranslate2) can't install on 3.10 at all, that's a call for the lead and user: a marker, or accepting that only the image's pip path supports 3.10. Write it down either way.

7e45dd4 reviewer @ code-reviewer3: PASS, verdict file reviews/20261214-python-310-support/reviewer-7e45dd4.json

Checked: HEAD is 7e45dd4 (matches REVIEW_SHA); criteria hash matches; `git diff origin/main -- pyproject.toml uv.lock` is empty; `git diff --stat origin/main...HEAD` lists only `.github/workflows/ci.yml`, `.github/dependabot.yml` and this task file. The workflow diff changes only the matrix comment, the fail-fast comment and the matrix line; the comment accurately says 3.10 is tested for the image (`Dockerfile.builder:12`, #102) and 3.11 is the source floor (`pyproject.toml:4`). I ran the CI-only 3.10 leg in a fresh CPython 3.10.22 venv with only pytest 9.2.0, pysubs2 1.8.1 and jellyfish 1.2.1 on PATH: `5374 passed, 1 skipped in 273.69s`. `ruff check .` passes; the Dependabot `mccloud/subgen` ignore is in the docker block only.

- **I1 [info] `.procoder/todo/20261214-python-310-support.md:173` (also `:205`)**: `procoder check` reports this task file as unformatted (2 clean, 1 unformatted, 0 blocking), because blank lines after those paragraphs are missing; a `procoder format` at close fixes it without touching the code.

6fc382e critic @ critic: PASS, verdict file reviews/20261214-python-310-support/critic-6fc382e.json

Checked: HEAD is 6fc382e (matches REVIEW_SHA); the criteria hash matches. `git diff --quiet origin/main HEAD -- pyproject.toml uv.lock` succeeds, so the files are identical, and `requires-python` stays `>=3.11`. `git diff --stat origin/main...HEAD` lists only `ci.yml`, `dependabot.yml` and this task file.

- **Prior K1 is resolved by the lead's round-3 decision:** no 3.10 lock is declared, so nothing unresolvable or vulnerable (filelock) is shipped.
- **The 3.10 leg runs as CI does:** in a fresh CPython 3.10.22 venv with only `pytest pysubs2 jellyfish` installed (jellyfish 1.2.1, pysubs2 1.8.1, pytest 9.2.0) and the venv first on PATH, `pytest` → `5374 passed, 1 skipped`.
- **3.11+:** round 3 pasted no new 3.11 run, so I ran the full suite on the repo's CPython 3.13.17 `.venv` → `5375 passed`. Round 1's 3.11.17 run is on the same code and the same lock.
- **The workflow diff** changes only the job comment, the fail-fast comment and the matrix line (`["3.10", "3.11", "3.13"]`). The comment says 3.10 is tested for the image (`Dockerfile.builder:12`, `mccloud/subgen:2026.06.2`), that 3.11 is the source floor, and that the leg resolves jellyfish 1.2.1, all accurate.
- **Dependabot:** the `mccloud/subgen` ignore is in the `package-ecosystem: "docker"` block only.
- `ruff check .` (latest, as the CI lint job installs it) → `All checks passed!`
