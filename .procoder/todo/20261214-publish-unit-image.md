# fix(deploy): publish unit runs a configurable image, no checkout mount (XenaRathon/DubTitlerr#50)

Status: open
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

- [ ] The service uses `${DUBTITLERR_IMAGE}` with the GHCR default set before `EnvironmentFile`; the checkout mount and APP_DIR are gone if the image has the app at /app (finding reported); the token handling is unchanged.
- [ ] The example timezone drop-in exists as specified.
- [ ] The unit test asserts the four points and fails on origin/main (run pasted); `systemd-analyze verify` output or its absence is reported.
- [ ] Gate and suites pass (outputs pasted); `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

## Result
