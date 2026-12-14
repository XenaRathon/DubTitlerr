# chore(github): issue forms so bug reports carry version, install, GPU and logs

Status: open
Created: 2026-12-14
Type: code
Assigned: coder (first free seat)
Reason: phase 1 of the 2026-12-14 automation plan (user: a); the most common triage reply is needs-info asking for these fields.
Owns: .github/ISSUE_TEMPLATE/ (bug_report.md may be replaced), .procoder/todo/20261214-issue-forms.md (Result only)
Checkout: /home/xena/work/code/DubTitlerr-issue-forms, branch `chore/issue-forms`, from origin/main d49f293

## Description

Replace `.github/ISSUE_TEMPLATE/bug_report.md` with GitHub issue forms (read GitHub's current issue-forms syntax docs first and cite them):

1. **`bug.yml`.** Required fields:
   - DubTitlerr version or image tag;
   - install method, a dropdown: Docker compose, docker run, bare metal;
   - GPU or CPU, with the GPU model as text;
   - `COMPUTE_TYPE` if changed;
   - what happened, and the steps to reproduce;
   - a logs textarea (`render: shell`), with a note to redact paths and keys.

   Optional: media server (Plex, Jellyfin, Emby, Kodi, other) and show type (dub with fansub track, dub only, other). Label it `bug`.
2. **`feature_request.yml`:** states the scope up front (English dubs, self-hosted, GPL-3.0), then asks for the problem, the proposal and alternatives. Label `enhancement`.
3. **`config.yml`:** `blank_issues_enabled: false`, and contact links to the Discord (take the link from README) and to the docs site https://dubtitlerr.com for usage questions. Use a URL from the repo; don't invent one.
4. Keep the existing bug template's useful prompts; drop nothing that matters.

**Checks:**
- every file parses as YAML and validates against the SchemaStore schema for GitHub issue forms (`uvx check-jsonschema`);
- every label used exists (`gh label list`; if the seat has no gh auth, list them in Result for the lead to check).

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

- [ ] `bug.yml` has the required fields listed (version, install method, GPU/CPU, what happened, steps, logs) and labels `bug`; `feature_request.yml` states the scope; `config.yml` disables blank issues and links Discord and the docs site from repo sources.
- [ ] All three validate against the issue-forms and config schemas (outputs pasted); the GitHub docs used are cited.
- [ ] Gate passes (output pasted); `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

## Result
