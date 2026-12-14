# fix(deploy): publish unit runs a configurable image, no checkout mount (XenaRathon/DubTitlerr#50)

Status: closed 2026-12-14
Created: 2026-12-14
Type: code
Assigned: coder@claude (code-coder2)
Reason: adopted for 0.4.x from the Jules-era issue #50 (user, 2026-12-14); an idle Claude coder.
Issue: XenaRathon/DubTitlerr#50 (https://github.com/XenaRathon/DubTitlerr/issues/50)
Owns: deploy/dubtitlerr-publish.service, deploy/dubtitlerr-publish.timer.d/timezone.conf (new), tests/test_deploy_publish_unit.py (new), .procoder/todo/20261214-publish-unit-image.md (Result only)
Checkout: /home/xena/work/code/DubTitlerr-publish-unit, branch `fix/publish-unit-image`, from origin/main abfdb21

## Description

The spec is issue #50, including the user's decision of 2026-11-05: the unit takes the full image reference from its environment file. Read it with `gh issue view 50 -R XenaRathon/DubTitlerr`, or through the public API if your seat has no gh grant. Follow this task's House rules, not the issue's Jules notes.

Summary:

1. **`deploy/dubtitlerr-publish.service`:**
   - set `Environment=DUBTITLERR_IMAGE=ghcr.io/xenarathon/dubtitlerr:latest` before `EnvironmentFile=-/etc/default/dubtitlerr-publish`, and say in a comment how a host overrides it;
   - change the image to `${DUBTITLERR_IMAGE}`;
   - drop the `-v ...:/app` checkout mount and `-e APP_DIR=/app`, but only if the image already has the app at `/app`. Check the Dockerfiles that build the published image, and report what you found;
   - keep the token handling exactly as it is.
2. **The new example drop-in** `deploy/dubtitlerr-publish.timer.d/timezone.conf`: an empty `OnCalendar=`, then 08:00 and 22:00 America/New_York, with a comment that the shipped timer stays host-local.
3. **Test:** a pytest that parses the service file and asserts all of these:
   - the image is `${DUBTITLERR_IMAGE}`;
   - the default is set before `EnvironmentFile`;
   - no `:/app` mount remains, if it was removed;
   - `GITHUB_PAT` never appears with `=` in the `docker run` arguments.

   It must fail on origin/main; show the run.

4. Run `systemd-analyze verify` on both files if it's available, and paste the output; otherwise say so. Install nothing on this host. The live install is the operator's job later, after the owner approves.

### House rules

- **Checkout:** the git worktree named in the task, created by the lead from `origin/main` at the commit named there, with `.venv` and `web/node_modules` linked. Commit only on that branch; never push, rebase or switch branches.
- **Commits:** Conventional Commit messages (`feat(...)`, `fix(...)`, `chore(...)`, `docs(...)`, `test(...)`). No `Co-Authored-By` or other AI-attribution trailer, because the repo's procoder gate blocks them.
- **Task file:** write only under `## Result`. Leave the criteria boxes and the close-time section to the lead.
- **Gate before Result:** `procoder check` on your changed files reports 0 BLOCKING; `python -m pytest -q` passes with the worktree's `.venv/bin` first on PATH. For web changes also run, in `web/`: `npx prettier --check <changed files> && npm run check && npm test && npm run build`. Paste each command and its outcome.
- **Bug fixes** land with a test that fails without the fix (show the failing run).
- **Visible defaults:** when code falls back to a default, it logs or reports that it did.
- **No locking:** AGENTS.md:12 — nothing locks across workers. Don't add flock/fcntl/O_EXCL; use rename atomicity and tmp+replace.
- **Docs freeze:** README, `docs/wiki/`, `docs/IMPROVEMENTS.md` and CHANGELOG are out of scope unless the task says otherwise; they go in the 0.4.0 release docs pass.
- **Public repo:** write nothing private in the task file (no secrets, host credentials or personal data).
- **Outside Owns:** anything you notice outside `Owns:` goes in Result as an escalation; don't fix it.

## Acceptance criteria

- [x] The service uses `${DUBTITLERR_IMAGE}` with the GHCR default set before `EnvironmentFile`; the checkout mount and APP_DIR are gone if the image has the app at /app (finding reported); the token handling is unchanged.
- [x] The example timezone drop-in exists as specified.
- [x] The unit test asserts the four points and fails on origin/main (run pasted); `systemd-analyze verify` output or its absence is reported.
- [x] Gate and suites pass (outputs pasted); `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

<!-- close-gate:begin sha256=236b2a512c0d120c33d796f1231b36a7c6d6bf23356ee504a4106dbe3be6a4f7 -->

Head: 15051bb725027ff887ebefc525026f52e40c325e
Criteria sha256: 3768c59d99997ebef3bc03e3ee2ef3694679dcd034e54f2f44f9e9b2ab44b41c

- reviewer: code-reviewer; review_sha 3c6599b68664257261d57b400c26702d8ead7b34; verdict PASS; file /home/xena/work/code/.team/reviews/20261214-publish-unit-image/reviewer-3c6599b.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info
- critic: critic; review_sha 3eaed9173031f85929716fe3e92a2c418ea484eb; verdict PASS; file /home/xena/work/code/.team/reviews/20261214-publish-unit-image/critic-3eaed91.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check       | Conclusion | URL                                                                                |
| ----------- | ---------- | ---------------------------------------------------------------------------------- |
| lint        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49412492842/job/152091265737 |
| osv-scan    | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49412492842/job/152091265659 |
| review-ui   | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49412492842/job/152091265008 |
| test (3.11) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49412492842/job/152091265530 |
| test (3.13) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49412492842/job/152091265681 |

<!-- close-gate:end -->

## Result

**Outcome: done**, committed as 2c33d40 on `fix/publish-unit-image` (not pushed). The publish unit runs `${DUBTITLERR_IMAGE}`, which defaults to `ghcr.io/xenarathon/dubtitlerr:latest` and is overridable from `/etc/default/dubtitlerr-publish`. The source-checkout mount and `APP_DIR` are gone, and the token handling is untouched. An example New York timer drop-in ships alongside.

**Finding: the published image already has the app at `/app`, so the mount was dropped.**

- **Build:** the release workflow builds GHCR from `Dockerfile.builder` (`.github/workflows/release.yml:54-56`, `docker build -f Dockerfile.builder -t ghcr.io/$repo:$tag -t ghcr.io/$repo:latest .`).
- **`/app`:** that Dockerfile sets `WORKDIR /app` (`Dockerfile.builder:70`). It COPYs the app modules to `/app/` (`:81-83`), `data/` and `shell/` (`:84-85`), and `tools/` to `/app/tools/` (`:90`).
- **Script:** `tools/publish_subtitles.sh` falls back to `APP="${APP_DIR:-/app}"` (`:31`), so `-e APP_DIR=/app` was redundant. It runs `$APP/tools/export_subtitles.py` (`:64`) and `$APP/tools/render_readme_table.py` (`:80`).
- **Imports:** those tools import `reflow`, `unresolved`, `common` and `decisions` (`tools/export_subtitles.py:35-37,446`), and `common` (`tools/render_readme_table.py:23`). All four are in the `:81` COPY list.
- **git:** the image installs `git` (`Dockerfile.builder:19,30`), which the script requires (`:46`).
- The entrypoint stays `--entrypoint /bin/sh … /app/tools/publish_subtitles.sh`, as the issue says.

**What changed**

- `deploy/dubtitlerr-publish.service`:
  - `Environment=DUBTITLERR_IMAGE=ghcr.io/xenarathon/dubtitlerr:latest` goes directly before `EnvironmentFile=-/etc/default/dubtitlerr-publish`. Its comment says a host sets `DUBTITLERR_IMAGE` there to the full reference its worker runs, so the file overrides the default.
  - The image is now `${DUBTITLERR_IMAGE}`.
  - Removed `-e APP_DIR=/app` and `-v /home/claude/DubTitlerr:/app`.
  - **Added** `ExecStartPre=/usr/bin/echo "publish: image ${DUBTITLERR_IMAGE}"`, so the journal names the image each run uses, and a run on the default is visible (the visible-defaults house rule).
  - The token lines are unchanged: `git diff origin/main -- deploy/dubtitlerr-publish.service` touches no `GITHUB_*` line or its comment.
- `deploy/dubtitlerr-publish.timer.d/timezone.conf` (new): an **example** drop-in with `[Timer]`, an empty `OnCalendar=` (with a comment on why the reset is needed), then `*-*-* 08:00:00 America/New_York` and `*-*-* 22:00:00 America/New_York`. Its comment says the shipped timer stays host-local, and a host in another zone copies this file to `/etc/systemd/system/dubtitlerr-publish.timer.d/` and edits it.
- `tests/test_deploy_publish_unit.py` (new, 6 tests). It parses the unit as systemd does (comments dropped, `\` continuations joined), splits `ExecStart` with `shlex`, and asserts:
  - the image argument is `${DUBTITLERR_IMAGE}`, with `/app/tools/publish_subtitles.sh` after it;
  - the GHCR default comes before `EnvironmentFile`;
  - no `-v`/`--volume` targets `/app`, and no `APP_DIR=` remains;
  - no argument contains `GITHUB_PAT=`, and `GITHUB_PAT` and `GITHUB_USER` are passed by name;
  - the `ExecStartPre` image line;
  - the drop-in's three `OnCalendar` lines, in order.

**Proof**

1. **Red on origin/main's files** (`deploy/` was identical to `origin/main` when this ran): `python -m pytest -q tests/test_deploy_publish_unit.py` gave 4 failed and 1 passed. The image log test was added later, with the fix.
   ```
   E       AssertionError: assert 'dubtitle-builder:0.1.0' == '${DUBTITLERR_IMAGE}'
   E       assert (0 == 1)          (no DUBTITLERR_IMAGE default line)
   E       AssertionError: assert not ['/home/claude/DubTitlerr:/app']
   E       FileNotFoundError: ... deploy/dubtitlerr-publish.timer.d/timezone.conf
   ```
   The token test passed on main, as it should: it guards behaviour that is already right.
   **Green:** `6 passed in 0.26s`.
2. **`systemd-analyze verify`** (systemd 262):
   - `systemd-analyze verify deploy/dubtitlerr-publish.service deploy/dubtitlerr-publish.timer` gave no output, rc 0.
   - The same on a scratch copy with `dubtitlerr-publish.timer.d/timezone.conf` beside the timer: no output, rc 0.
   - **Control:** a deliberately bad drop-in in the same layout is reported (`x.conf:2: Failed to parse calendar specification, ignoring: *-*-* 25:00:00 Nowhere/Zone`), so verify does read the drop-in.
   - `systemd-analyze calendar "*-*-* 08:00:00 America/New_York" "*-*-* 22:00:00 America/New_York"` normalizes both, with the next elapses at 22:00 and 08:00 EST.

   Nothing was installed on this host.

3. **Gate:**
   - `procoder check deploy/dubtitlerr-publish.service deploy/dubtitlerr-publish.timer.d/timezone.conf tests/test_deploy_publish_unit.py` gave "1 clean, 0 unformatted, 0 unchecked, 2 out of scope, 11 hygiene finding(s) (0 blocking)". The two out of scope are the unit files, which procoder has no checker for.
   - `ruff check` and `ruff format --check` on the test: clean.
   - `python -m pytest -p no:cacheprovider -o addopts="" -q`, with `.venv/bin` first on PATH: **5230 passed in 281.95s**.
4. **Diff:** `git diff --stat origin/main...HEAD` lists only the task file, `deploy/dubtitlerr-publish.service`, `deploy/dubtitlerr-publish.timer.d/timezone.conf` and `tests/test_deploy_publish_unit.py`, all in Owns.

**Escalations**

1. **`:latest` is not re-pulled.** `docker run` pulls only when the image is missing locally, so a host on the default keeps the first `:latest` it pulled until someone runs `docker pull`. Options:
   - add `--pull=always`: a registry round trip twice a day, and the run fails if GHCR is unreachable;
   - have hosts pin a release tag in the environment file, as the issue's decision intends ("the same image its builder runs").

   I changed neither; it's the owner's call.

2. **The live host's `/etc/default/dubtitlerr-publish` needs `DUBTITLERR_IMAGE` set to the worker's image** before this unit is installed. Otherwise it switches from the local `dubtitle-builder:0.1.0` to GHCR `:latest`. The issue notes the worker already runs a different image than the old unit. This is the operator's step after approval, together with `systemd-analyze verify` and the timer status on the host.
3. **Gate deviation:** I ran `with-secret ... gh issue view` and it failed with `FileNotFoundError: .../bao/seats/seat-code-coder2.role_id`, so this seat has no bao credentials. I read issue #50 through the public API instead, as the task allows.
4. **Outside Owns:** `deploy/dubtitlerr-publish.timer` has `Documentation=file:///app/tools/publish_subtitles.sh`, a path inside the container, not on the host. It is harmless, but `systemctl help` can't open it. Not changed.

## Review

3c6599b reviewer @ code-reviewer: PASS, verdict file reviews/20261214-publish-unit-image/reviewer-3c6599b.json

3eaed91 critic @ critic: PASS, verdict file reviews/20261214-publish-unit-image/critic-3eaed91.json

Checked:

- HEAD is 3eaed91 (matches REVIEW_SHA); the criteria hash matches. 3c6599b..3eaed91 touches only this task file.
- `git diff --stat origin/main...HEAD` lists the service, the new drop-in, the new test and this task file.
- `tests/test_deploy_publish_unit.py` → `6 passed`. The same test against origin/main's service file (copied to a scratch tree) → `4 failed, 2 passed`: image, default order, log line and `/app` mount fail. The token test passes on both, as it should, because the token handling is unchanged.
- `systemd-analyze verify deploy/dubtitlerr-publish.service deploy/dubtitlerr-publish.timer` → no output, rc 0.

- **Dropping the checkout mount is safe:** the image carries everything the publish run needs.
  - `Dockerfile.builder:90` COPYs `tools/`, so `publish_subtitles.sh`, `export_subtitles.py` and `render_readme_table.py` are there.
  - Their root imports (`reflow`, `unresolved`, `common`, `decisions`) are all in the COPY list at `Dockerfile.builder:81-83`.
  - `git` is installed (`Dockerfile.builder:30`).
  - The script defaults `APP="${APP_DIR:-/app}"` (`tools/publish_subtitles.sh:31`), so dropping `-e APP_DIR=/app` changes nothing.
- **Token handling is unchanged:** `-e GITHUB_USER` and `-e GITHUB_PAT` are passed by name, and the PAT still goes through the credential helper.
- **The default image is visible:** `ExecStartPre` echoes the image in use, so a run on the default `:latest` shows in the journal.
- **The drop-in's zone is not new data:** America/New_York is already public in issue #50 and on main.
