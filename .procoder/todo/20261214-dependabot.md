# chore(deps): Dependabot version updates for uv, npm, Docker and GitHub Actions

Status: open
Created: 2026-12-14
Type: code
Assigned: coder@claude sonnet (code-coder2)
Reason: an idle Claude coder; config-only task that needs current docs read carefully.
Owns: .github/dependabot.yml (new), .procoder/todo/20261214-dependabot.md (Result only)
Checkout: /home/xena/work/code/DubTitlerr-dependabot, branch `chore/dependabot`, from origin/main d49f293

## Description

DubTitlerr has no Jules any more, so dependency bumps come from Dependabot from now on (user, 2026-12-14). Dependabot alerts, malware alerts and security updates are already on in the repo settings. Grouped security updates are off, so security PRs arrive one at a time and at once. This task adds the version-update config only.

1. Read the current Dependabot docs first: the `dependabot.yml` reference on docs.github.com, or `npx ctx7@latest` for it. Cite them in Result: the ecosystem name for uv, the `groups` syntax, and `schedule`.
2. Write `.github/dependabot.yml` with one `updates` entry per manifest:
   - **uv:** `pyproject.toml` + `uv.lock`, at `/`.
   - **npm:** `web/package.json` + its lock, at `/web`.
   - **docker:** `Dockerfile.builder`. Check whether Dependabot finds a non-default Dockerfile name. If it doesn't, say so in Result and don't rename anything.
   - **docker-compose:** `compose.yaml`, if the docs support that ecosystem. Otherwise say so.
   - **github-actions:** at `/`.

   Each entry:
   - runs **weekly on Monday** (before the lead's Monday triage);
   - groups all version updates of that ecosystem into **one PR** (`groups` with `applies-to: version-updates`, `patterns: ["*"]`);
   - uses Conventional Commit prefixes (`commit-message.prefix: chore(deps)`, plus `prefix-development` where the ecosystem has dev deps);
   - keeps `open-pull-requests-limit` small.

   Security updates stay ungrouped (the repo setting).
3. Validate the file: YAML parses, and every directory and manifest it names exists in the repo (show the command). If GitHub's schema is available offline, validate against it. Otherwise say it was checked against the docs only.

`.github/workflows` is not touched: the lead's token can't push workflow changes.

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

- [ ] `.github/dependabot.yml` covers uv, npm (`/web`), docker, docker-compose (or says why not) and github-actions, weekly on Monday, one grouped version-update PR per ecosystem, `chore(deps)` commit prefixes.
- [ ] Ecosystem names and grouping syntax are cited from current Dependabot docs.
- [ ] The YAML parses and every directory it names exists (command and output pasted).
- [ ] `procoder check` on the changed files reports 0 BLOCKING; `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

## Result
