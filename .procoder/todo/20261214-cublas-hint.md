# fix(generate): a plain fix message when the GPU has no int8 cuBLAS path (Verbatim V4)

Status: open
Created: 2026-12-14
Type: code
Assigned: coder@claude sonnet (code-coder3)
Reason: warm on generate.py from task 4 (run-status-healthz, merged as PR #75); small fix.
Owns: generate.py (the error path at ~line 1255-1266 and the COMPUTE_TYPE comment at ~line 28 only), THIRD_PARTY_NOTICES (if code is copied), tests/test_generate_cublas_hint.py (new), .procoder/todo/20261214-cublas-hint.md (Result only)
Checkout: /home/xena/work/code/DubTitlerr-cublas, branch `fix/cublas-int8-hint`, from origin/main 5ece7e3

## Description

The default `COMPUTE_TYPE` is `int8` (`generate.py:108`). Newer cards (Blackwell, sm_120; #38 mentions one) crash in ctranslate2 with a cuBLAS error that has no int8 path. Today that RuntimeError hits the GPU branch at `generate.py:~1258-1266`: it logs, then `sys.exit(3)`. The loop relauncher restarts it and it crashes again on every episode, with no hint of the fix.

1. Before the GPU branch exits, detect the int8 cuBLAS failure. Match the message of the ctranslate2 RuntimeError (look up the real message in Verbatim `backend/app/pipeline/transcribe.py:33-48` and the ctranslate2 docs; record both sources in Result). When the active `COMPUTE` is `int8`, log one plain line: "This GPU has no int8 path. Set COMPUTE_TYPE=float16 (or int8_float16) in Settings and restart."
2. Decide whether to stop the endless restart. **Recommendation:** for this one error, exit with a distinct code that `gen_loop.sh` treats as "configuration error: stop relaunching and report". That changes `gen_loop.sh`, which is outside Owns, so put it in Result as an escalation; the lead decides it.
3. If any Verbatim code is copied, keep its MIT notice (`Copyright (c) 2026 wastedpadre` plus the permission text) in `THIRD_PARTY_NOTICES`.

Tests: the matching message with COMPUTE=int8 logs the hint; the same message with float16 doesn't; an unrelated RuntimeError (OOM) takes today's path unchanged.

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

- [ ] The int8 cuBLAS failure logs the plain fix line when COMPUTE is int8, and only then (tests).
- [ ] Other RuntimeErrors behave exactly as before (test).
- [ ] Any copied Verbatim code carries its MIT notice.
- [ ] Gate and suites pass; `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

## Result
