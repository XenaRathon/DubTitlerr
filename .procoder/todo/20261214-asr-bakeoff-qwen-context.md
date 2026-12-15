# feat(asr-bakeoff): per-show context and hotwords for the Qwen3-ASR entrant (#68)

Status: closed 2026-12-15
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

- [x] run_qwen takes --qwen-context none|glossary|glossary+baseline (default none, logged), built from the reused glossary lookup and prompt_for / verbatim_terms, passed the way Qwen3-ASR's docs say (cited), truncated to the documented limit.
- [x] The report label carries the context mode; none is unchanged (tests); CI-only venv run pasted.
- [x] README note; gate and suites pass (outputs pasted); `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

<!-- close-gate:begin sha256=3b89917b00c4e7e4716f059194cd73934fbd29a236c2f5cb49abc5b629b2e28b -->

Head: 31cd6391e0dc0f49579d69beae2b7449d3a83b41
Criteria sha256: fc749ec73af172f7cce55204bac0e6867b155b6977089ffe2c65f3a1faae9cad

- reviewer: code-reviewer3; review_sha e7667e4135d7fa7951a1d11081151243d82522c6; verdict PASS; file /home/xena/work/code/.team/reviews/20261214-asr-bakeoff-qwen-context/reviewer-e7667e4.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info
- critic: critic; review_sha 177c8bd32b54e77d7a943bc8cbb0fc41918f55ac; verdict PASS; file /home/xena/work/code/.team/reviews/20261214-asr-bakeoff-qwen-context/critic-177c8bd.json; findings: 0 blocker, 0 should-fix, 0 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49441963961/job/152193403026 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49441963961/job/152193403433 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49441963961/job/152193403265 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/152193652804                         |
| github-advanced-security        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49441975469/job/152193444805 |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49441967999/job/152193411628 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49441967999/job/152193411587 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49441967999/job/152193411188 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49441967999/job/152193411803 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49441967999/job/152193411548 |

<!-- close-gate:end -->

## Result

1. What changed

- `tools/asr_bakeoff.py`: added `--qwen-context {none,glossary,glossary+baseline}` (default `none`, logged) and `--glossaries`; `make_qwen_context_fn` reuses `tools/glossary_asr_bakeoff.py`'s `find_glossary`/`verbatim_terms` and production `glossary.prompt_for`; `fit_qwen_context` truncates deterministically and logs what was kept/dropped; `run_qwen` passes `context=` per chunk (no `context` argument at all when none/empty) and records `context_chars`; `qwen_label` carries `ctx=<mode>` in the report label. Commit 35d6085 rewords the context comment to clear the gate's generic-api-key false positive.
- `tests/test_asr_bakeoff.py`: GPU-free tests for context building in each mode, truncation, labels, `none` unchanged, CLI logging/validation, and the real `glossary_asr_bakeoff` lookup/extractor.
- `docs/asr-bakeoff/README.md`: Qwen3-ASR per-show context note and run command.
- `.procoder/todo/20261214-asr-bakeoff-qwen-context.md`: this Result only.

2. Evidence

- Qwen3-ASR citation (fetched 2026-12-15): `QwenLM/Qwen3-ASR`, `qwen_asr/inference/qwen3_asr.py` — https://github.com/QwenLM/Qwen3-ASR/blob/main/qwen_asr/inference/qwen3_asr.py — `Qwen3ASRModel.transcribe(audio, context="", language=None, return_time_stamps=False)`. A scalar `context` is broadcast to the batch, and `_build_messages` emits `{"role": "system", "content": context or ""}` ahead of the user audio message; `_build_text_prompt` applies the chat template. There is no separate hotword argument in `transcribe` (or the model card/README), so hotwords are terms written into `context`; the forced aligner takes no context. The model card/README states no context-string limit; the text model window is `max_position_embeddings=65536` positions shared with audio and `max_new_tokens`, so the harness caps context at 1500 chars (truncation is deterministic and logged).
- Targeted tests, scratch CI venv (`Python 3.11.17`; `pytest 9.2.0`, `pysubs2 1.8.1`, `jellyfish 1.3.0`; `import numpy` → `ModuleNotFoundError: No module named 'numpy'`): `python -m pytest -o addopts="" -q tests/test_asr_bakeoff.py` → `90 passed, 3 skipped in 0.78s`.
- Full suite, same CI-only venv: `python -m pytest` → `5374 passed, 1 skipped in 257.38s (0:04:17)`.
- Full suite, worktree `.venv/bin` first on PATH: `PATH="$PWD/.venv/bin:$PATH" python -m pytest` → `5375 passed in 336.32s (0:05:36)`.
- Gate: `procoder check tools/asr_bakeoff.py tests/test_asr_bakeoff.py docs/asr-bakeoff/README.md .procoder/todo/20261214-asr-bakeoff-qwen-context.md` → `procoder gate: 4 clean, 0 unformatted, 0 unchecked, 0 out of scope, 94 hygiene finding(s) (0 blocking)`.
- Diff scope: `git diff --stat origin/main...HEAD` lists only the four Owns files (`tools/asr_bakeoff.py`, `tests/test_asr_bakeoff.py`, `docs/asr-bakeoff/README.md`, `.procoder/todo/20261214-asr-bakeoff-qwen-context.md`), 434 insertions, 5 deletions.

3. Escalations

- Outside Owns, existing flake: `tests/test_repair_transport_retry.py::test_a_send_failure_after_the_body_reached_the_server_is_not_resent` failed in two full CI-venv runs (`received == 0` at the assertion) and passed when rerun alone (`37 passed`) and in the final clean CI-only run. The loopback handler thread can apparently miss the assertion/shutdown race; not touched.

4. Merge with main

- Merged `origin/main` (#114, the `api:` entrant) into the branch at `9abfa9f`; resolved conflicts in `tools/asr_bakeoff.py` (kept `qwen_context`/`qwen_context_for` and `api_base`/`api_key_env`/`api_chunk_s`/`out_path` in `run_entrant`, both sets of CLI flags and dispatch kwargs, and the Qwen context setup before the api-aware whisper guard), `tests/test_asr_bakeoff.py` (kept both the Qwen context and API test blocks), and `docs/asr-bakeoff/README.md` (kept both the Qwen and API sections).
- Re-ran after the merge: `.venv` targeted `tests/test_asr_bakeoff.py` → `116 passed in 1.67s`; CI-only venv targeted → `113 passed, 3 skipped in 1.55s`; full `.venv` suite → `5418 passed in 337.17s (0:05:37)`; full CI-only venv suite → `5417 passed, 1 skipped in 284.89s (0:04:44)`; gate → `procoder gate: 3 clean, 1 unformatted, 0 unchecked, 0 out of scope, 121 hygiene finding(s) (0 blocking)` (the unformatted file is the task file; one earlier gate attempt hit the `test_known_stems...` cache flake and the retry passed). `git diff --stat origin/main...HEAD` still lists only the four Owns files.
- Escalation: `tests/test_review_server.py::test_known_stems_only_finds_episodes_under_the_configured_roots` intermittently reads a stale `_STEMS_CACHE` in a full run and passes alone; outside Owns, not touched.

## Review

e7667e4 reviewer @ code-reviewer3: PASS, verdict file reviews/20261214-asr-bakeoff-qwen-context/reviewer-e7667e4.json

177c8bd critic @ critic: PASS, verdict file reviews/20261214-asr-bakeoff-qwen-context/critic-177c8bd.json

Checked: HEAD is 177c8bd (matches REVIEW_SHA); the criteria hash matches; e7667e4..177c8bd touches only this task file. `git diff --stat origin/main...HEAD` lists the harness, its tests, the README and this task file. `tests/test_asr_bakeoff.py` → `116 passed`.

- **The citation holds** against `QwenLM/Qwen3-ASR` main, `qwen_asr/inference/qwen3_asr.py`:
  - `transcribe(self, audio, context: Union[str, List[str]] = "", language=None, return_time_stamps=False)` (:300-306);
  - a scalar context is broadcast and a list must match the batch (:341-345);
  - `_build_messages` puts `{"role": "system", "content": context or ""}` before the audio (:448-452);
  - no hotword parameter exists, and the README says nothing about context or hotwords.
  - So "one free-text string in the system message, hotwords written into it" is accurate. The 1500-char cap is correctly labelled as the harness's own budget, not a documented limit.
- **The merge with #114 is clean:** against origin/main the harness diff has only 5 removed lines, all in Qwen code (the `run_qwen` signature, a docstring line, the `transcribe` call and the Qwen dispatch). The API entrant's dispatch, flags and routing guard are intact, and `run_entrant` passes both sets of kwargs.
- **`none` is unchanged:** `none`, or an empty context, passes no `context` kwarg at all (`kwargs = {"context": ctx} if ctx else {}`), and `qwen_label` returns the label untouched.
- **Context building:** it runs once per episode, not per chunk. `fit_qwen_context` is deterministic: the glossary text is cut at a word boundary (1499 chars for a 1800-char input), and baseline terms are dropped from the least-frequent end.
- [info] I1: in `glossary+baseline`, a show with no glossary returns an empty context before the baseline terms are built. That episode then runs with no context at all while the label says `ctx=glossary+baseline`. It's logged per episode, so it's visible, but a reader of the merged report should know those episodes are effectively `none`. Separately, with an empty glossary text the baseline line starts with a space, which is cosmetic.
