# feat(asr-bakeoff): per-show context and hotwords for the Qwen3-ASR entrant (#68)

Status: open
Created: 2026-12-14
Type: code
Assigned: coder@claude (code-coder3)
Reason: user request relayed by homelab-lead (2026-12-14): try every open-weight candidate, with an optional SDH mode in mind. Item 1: the 09-04 Qwen3-ASR run used the aligner but no context (WER 0.24 vs large-v3 0.18-0.19).
Issue: XenaRathon/DubTitlerr#68
Owns: tools/asr_bakeoff.py (run_qwen and its CLI flags only), tests/test_asr_bakeoff.py (additions), docs/asr-bakeoff/README.md (a Qwen context note only), .procoder/todo/20261214-asr-bakeoff-qwen-context.md (Result only)
Checkout: /home/xena/work/code/DubTitlerr-qwen-context, branch `feat/asr-bakeoff-qwen-context`, from origin/main 084bb8f

## Description

`run_qwen` (`tools/asr_bakeoff.py`, Qwen/Qwen3-ASR-1.7B with Qwen/Qwen3-ForcedAligner-0.6B) passes no context today. Give it per-show context and hotwords. Read Qwen3-ASR's current docs or model card first, and cite how it takes context and hotwords: a prompt, a context argument, or something else. Don't guess.

1. **The flag:** `--qwen-context {none,glossary,glossary+baseline}`, defaulting to `none` so earlier runs stay reproducible, and logged.
   - `glossary`: the show's glossary terms. Locate the glossary the way `tools/glossary_asr_bakeoff.py` does (first ancestor directory with `<name>.json` in `--glossaries`; reuse that function, don't copy it) and build the terms with production's `glossary.prompt_for`.
   - `glossary+baseline`: also the reference-track terms from `glossary_asr_bakeoff.verbatim_terms`.
   - Respect the model's documented context length. Truncate deterministically and log it.
2. **The report label** carries the context mode, e.g. `Qwen/Qwen3-ASR-1.7B (fp16, ctx=glossary)`, so runs with and without context sit side by side in one merged report.
3. **Tests**, without a GPU (stub the model as the existing Qwen tests do):
   - the context is built and passed for each mode;
   - truncation;
   - the label;
   - `none` unchanged;
   - a CI-only-packages run, pasted.

Add a short README note on how to run it.

Coordination: code-coder2 is adding an API entrant in the same file on another branch. Keep your diff inside `run_qwen` and its flags, so the merge is clean.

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

- [ ] run_qwen takes --qwen-context none|glossary|glossary+baseline (default none, logged), built from the reused glossary lookup and prompt_for / verbatim_terms, passed the way Qwen3-ASR's docs say (cited), truncated to the documented limit.
- [ ] The report label carries the context mode; none is unchanged (tests); CI-only venv run pasted.
- [ ] README note; gate and suites pass (outputs pasted); `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

## Result
