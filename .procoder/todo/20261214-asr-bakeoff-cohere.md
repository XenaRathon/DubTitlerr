# feat(asr-bakeoff): Cohere Transcribe 2 entrant, cross-report merge, and its own venv (#68)

Status: open
Created: 2026-12-14
Type: code
Assigned: coder@claude sonnet (code-coder2)
Reason: wrote the Cohere research (the spec for this task) and the glossary bake-off plan; code-coder3 is busy on 20261214-cublas-hint.
Owns: tools/asr_bakeoff.py, tests/test_asr_bakeoff.py, tools/requirements-cohere.txt (new), docs/asr-bakeoff/README.md (a "Running the Cohere entrant" section only), docs/asr-bakeoff/cohere-transcribe-2.md (corrections only, if the build proves a claim wrong), .procoder/todo/20261214-asr-bakeoff-cohere.md (Result only)
Checkout: /home/xena/work/code/DubTitlerr-cohere-entrant, branch `feat/asr-bakeoff-cohere`, from 562cc12 (the research branch head; it carries `docs/asr-bakeoff/cohere-transcribe-2.md`)

## Description

The user approved the A/B of Cohere Transcribe 2 against Whisper as written in `docs/asr-bakeoff/cohere-transcribe-2.md`. Section 4 of that doc is the spec for this task, and section 5's commands must work once you're done. Thresholds are fixed (section 5), so don't change the decision rule.

1. **Routing:** `is_cohere_name` (the `coherelabs/` org prefix, case-insensitive), checked in `run_entrant` before the NeMo fallback (`tools/asr_bakeoff.py:773-790`).
2. **`CohereRun` and `run_cohere`,** following `run_qwen`'s shape (`:665-742`):
   - lazy `torch`/`transformers` import;
   - timed load, with a failed load recorded as the result;
   - fp16 on cuda;
   - `chunk_wav` at `COHERE_CHUNK_S` (default 35, logged when the default is used);
   - word timestamps with offsets, and `unaligned_words` counted per episode;
   - the VRAM peak, and a proven offload.

   The label is `"<name> (fp16)"` on cuda. Check the transformers API you call against current docs (`npx ctx7@latest`), and cite it in Result.
3. **`parse_cohere_words`:** a pure function, as the doc describes.
4. **Token scores:** optional, behind a flag, only if the API path checks out in the docs. Otherwise leave it out and say so.
5. **Venv imports:** import `generate` only when a whisper entrant runs (`:920`), so the Cohere venv needs no faster-whisper. Keep the glossary behaviour for whisper entrants the same.
6. **Cross-report merge:** `--report-only` accepts several `--out` JSONs and merges their entrants, so `pairwise_agreement` (`:181`) compares Whisper and Cohere across two venvs' reports.
7. **`tools/requirements-cohere.txt`,** and a short "Running the Cohere entrant" section in `docs/asr-bakeoff/README.md`. The section gives the venv commands from the doc's section 5, and the bf16→fp16 and greedy-only caveats. Don't edit the wiki.

**Tests** (all with no GPU import; check through `sys.modules`):
- routing for Cohere, NeMo and Qwen names;
- `parse_cohere_words`: offsets, `None` timestamps, empty chunks;
- the chunk merge keeps order;
- the `(fp16)` label;
- importing the tool doesn't import `transformers`;
- a stubbed failed load is recorded as "did not load";
- the multi-report merge;
- a whisper-free run doesn't import `generate`.

No model download and no GPU run: that's the homelab's step after this merges.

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

- [ ] A `CohereLabs/...` entrant routes to `run_cohere`; NeMo and Qwen names route as before (tests).
- [ ] `run_cohere` follows the harness rules (lazy GPU imports, failed load recorded, chunking with offsets, unaligned-word count, VRAM peak, offload); the transformers calls are cited from current docs.
- [ ] `--report-only` merges several reports, and agreement is computed across them (test).
- [ ] A run with no whisper entrant does not import `generate` or faster-whisper (test).
- [ ] `tools/requirements-cohere.txt` and the README section let the homelab run section 5's commands.
- [ ] Gate and suites pass (outputs pasted); `git diff --stat 562cc12...HEAD` lists only Owns files.

## Evidence

## Result
