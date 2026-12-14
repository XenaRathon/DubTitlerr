# fix: shared JSON files are written atomically; ruff targets Python 3.11 (XenaRathon/DubTitlerr#47)

Status: open
Created: 2026-12-14
Type: code
Assigned: coder@claude (code-coder3)
Reason: adopted for 0.4.x from the Jules-era issue #47 (user, 2026-12-14); an idle Claude coder.
Issue: XenaRathon/DubTitlerr#47 (https://github.com/XenaRathon/DubTitlerr/issues/47)
Owns: common.py (write_json_atomic and the stage-sidecar writers), generate.py (the lastrun write only), glossary_verify.py (the JSON writes only), mine_glossary.py (the glossary write only), pyproject.toml (ruff target-version only), tests/test_write_json_atomic.py (new), other tests (additions only), .procoder/todo/20261214-atomic-json.md (Result only)
Checkout: /home/xena/work/code/DubTitlerr-atomic-json, branch `fix/atomic-json`, from origin/main 3c95b84

## Description

The spec is issue #47. Read it with `gh issue view 47 -R XenaRathon/DubTitlerr`, but follow this task's House rules, not the issue's Jules notes. Its line numbers date from November and #48 has since changed `common.py`'s sidecar code (merged or merging), so re-locate every site at 3c95b84.

1. **The helper.** Add `common.write_json_atomic(path, obj, **dump_kwargs)`. It writes to a unique temp file in the target's directory, then flushes, fsyncs, closes and calls `os.replace`. If anything fails, it removes the temp file. Each caller keeps its current JSON formatting, so the output bytes don't change.
2. **The call sites.** Use the helper at:
   - the stage-sidecar writers (the fixed `.tmp` name goes);
   - the `lastrun.json` write in `generate.py`;
   - the `glossary_verify.py` writes;
   - the `mine_glossary.py` glossary write, keeping its lock.

   Add no new locks (AGENTS.md:12). Search for any other `json.dump(..., open(..., "w"))` on a shared file and list it in Result. Don't convert anything else.
3. **`pyproject.toml`:** set ruff `target-version = "py311"`. Fix only mechanical findings inside Owns files, and list the rest.

**Tests:**
- the helper writes and replaces, leaves no temp file, and leaves the old file intact when serialisation raises;
- each converted writer produces byte-identical output to origin/main for a fixture;
- two writers to the same stage sidecar no longer share a temp name.

Out of scope: the heartbeat, and any other file.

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

- [ ] `common.write_json_atomic` exists and every site in #47 (re-located) uses it; caller formatting is unchanged (byte-identical tests), no fixed temp names remain, no new locks.
- [ ] Helper tests: replace, no leftover temp, old file intact on a serialisation error (tests pasted, including a run that fails without the change).
- [ ] ruff targets py311; findings handled or listed; other non-atomic shared JSON writes are listed in Result.
- [ ] Gate and suites pass (outputs pasted); `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

## Result
