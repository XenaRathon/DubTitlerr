# feat(tools): glossary_asr_bakeoff.py, the run code for the glossary bake-off plan

Status: open
Created: 2026-12-14
Type: code
Assigned: coder@claude (code-coder3)
Reason: the follow-up coding task named in docs/glossary-bakeoff/PLAN.md §6 (plan accepted by the user, 2026-12-14, "a"). Wanted soon so homelab can run it in the same GPU session as the Cohere A/B (#68).
Owns: tools/glossary_asr_bakeoff.py (new), tests/test_glossary_asr_bakeoff.py (new), .procoder/todo/20261214-glossary-asr-bakeoff-tool.md (Result only)
Checkout: /home/xena/work/code/DubTitlerr-glossary-asr, branch `feat/glossary-asr-bakeoff`, from origin/main 7622964

## Description

Build exactly what `docs/glossary-bakeoff/PLAN.md` §6 sizes: one new tool, `tools/glossary_asr_bakeoff.py`, with the subcommands `prep`, `transcribe`, `replay` and `score`, plus `tests/test_glossary_asr_bakeoff.py`. Read the whole plan first. §2–§5 define the data, the metric, the run commands (§4 has the exact CLI) and the decision rule. Re-locate its line citations at 7622964, because `tools/asr_bakeoff.py` changed since the plan was written (#96 merged).

1. **Reuse.** Take these from where they already live; don't copy them:
   - from `tools/asr_bakeoff.py`: `normalise_words`, `edit_distance`, `wer`, `cross_wer` and the lazy GPU import;
   - from production: `mine_glossary.eng_sub_text`, `generate.eng_audio_index`, `generate.extract_wav`, `generate.text_stages`, `glossary.load`, `prompt_for` and `correct`;
   - from `tools/glossary_bakeoff.py`: the resumable JSONL pattern.

   `run_whisper` hard-codes the initial prompt, so write the tool's own transcribe loop, as the plan says.
2. **The Baseline extractor** (`verbatim_terms` / `verbatim_prompt`) is written fresh from §3's description. Cite Verbatim (MIT, © 2026 wastedpadre) in the docstring, and copy no code from it.
3. **Persist incrementally:** every subcommand is resumable and writes as each episode finishes.
4. **The CLI** matches §4's commands exactly, so the run instructions stay true. Any default the code falls back to is logged.
5. **Tests:** the §6 list, all runnable without CUDA, faster_whisper or numpy (CI installs only `pytest pysubs2 jellyfish`; see the Cohere tests' stubs). Include a run in a scratch venv with CI's install set, and paste it.

Not in this task: the run itself (homelab), and the redacted README, which comes after the run.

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

- [ ] `tools/glossary_asr_bakeoff.py` implements prep, transcribe, replay and score as PLAN.md §2-§6 specify, with the §4 CLI; it reuses the named functions instead of copying them; every subcommand is resumable and persists per episode.
- [ ] The Baseline extractor is written fresh from §3 and cites Verbatim (MIT) in its docstring.
- [ ] The §6 test list passes, including in a scratch venv with only CI's packages (run pasted), with a test that fails without each scored metric's code.
- [ ] Gate and suites pass (outputs pasted); `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

## Result
