# fix(mux): sub_source finds .ass/.srt where the writers put them under OUTPUT_ROOT (XenaRathon/DubTitlerr#105)

Status: open
Created: 2026-12-14
Type: code
Assigned: coder@claude (code-coder3)
Reason: found while fixing the #48 follow-ups; filed as #105 by the lead.
Issue: XenaRathon/DubTitlerr#105 (https://github.com/XenaRathon/DubTitlerr/issues/105)
Owns: mux.py (sub_source and other raw subtitle reads), review_server.py and tools/publish_subtitles.sh or its Python helpers (subtitle reads only, if they have the same bug), tests/test_mux_sub_source.py (new), other tests (additions only), .procoder/todo/20261214-mux-sub-source.md (Result only)
Checkout: /home/xena/work/code/DubTitlerr-mux-subsource, branch `fix/mux-sub-source`, from origin/main 34dcd3b

## Description

`mux.sub_source` checks `os.path.exists(stem + suff)` for the `.ass`/`.srt` it embeds. The writers (`dub_signs_merge.py`, `generate.py`, `repair.py`) write through `common.out_for`. So when `OUTPUT_ROOT` is set and isn't the same mergerfs view as `MEDIA_ROOT`, mux never finds the subtitle. #48 (PR #95) fixed only mux's qc read.

1. **`sub_source`** resolves each candidate through `common.out_path`, the path its writer used. Re-locate the writers at 34dcd3b and confirm each one.
2. **Other raw subtitle reads.** Check every place that reads the generated subtitle by the raw stem (review server, publish, anything else `grep` finds) and list each in Result. Fix those that read a file written through `out_for`. Leave the ones that are deliberately raw, saying why.
3. **Tests:**
   - with `OUTPUT_ROOT` set to a temp dir, mux finds the subtitle each writer wrote. This must fail on origin/main; show the run.
   - nothing changes with `OUTPUT_ROOT` empty.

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

- [ ] mux.sub_source finds each writer's subtitle under OUTPUT_ROOT (test fails on origin/main, run pasted); unchanged with OUTPUT_ROOT empty (test).
- [ ] Every other raw subtitle read is listed in Result, fixed where its writer uses out_for, or justified.
- [ ] Gate and suites pass (outputs pasted); `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

## Result
