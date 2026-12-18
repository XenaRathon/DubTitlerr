# feat(tools): name-level scoring for the repair bake-off (names fixed vs broken against the reference subtitle track)

Status: closed 2026-12-18
Created: 2026-12-17
Type: code
Review: single
Assigned: coder (pi) - free after the Celeris provider; knows the decision and repair code
Reason: the 2026-12-17 repair bake-off (One Piece, DeepSeek v4.1-flash and local qwen3-4b) showed WER against a CC track cannot judge repair: almost every accepted repair is a name edit, and the CC track often spells names differently, so a correct name fix can score as an error. Maintainer approved adding a name-level lens, 2026-12-17.
Owns: tools/bakeoff.py (scoring additions only), a new tools/repair_name_score.py if a separate module is cleaner, tests/test_bakeoff*.py or a new tests/test_repair_name_score.py, docs/AGENT-GUIDE.md (one line), CHANGELOG.md ([Unreleased], one line), .procoder/todo/20261217-repair-name-scoring.md (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-namescore, branch `feat/repair-name-scoring`, from origin/main 5492ddd

## Description

Read tools/bakeoff.py first (its anchored modes, the refs file and how each arm's repaired lines are written), plus repair.py's glossary-name helpers, and reuse them; no new dependency.

Add a name-level score per arm, computed offline from what a bake-off run already writes (the anchored refs from the reference subtitle track, the glossary, and each arm's original and repaired lines):

1. For each target line, find the glossary names (any alias, case- and punctuation-insensitive, whole-word) present in the reference subtitle line for that target, in the original ASR line, and in the repaired line.
2. Per arm count, over all targets: **fixed** (name in the reference, missing or misspelled in the ASR line, present after repair), **broken** (present in the ASR line and the reference, gone or changed after repair), **inserted** (in the repaired line but in neither the ASR line nor the reference: a hallucinated name), **missed** (in the reference, missing in the ASR line, still missing after repair), and **unchanged-correct**. Report net = fixed - broken - inserted.
3. Output: a table per arm in the existing report format (markdown + JSON), next to the WER numbers, with the counts only (no line text in the summary; the per-line detail file may hold text as bake-off reports already do, since they stay local).
4. A CLI flag or subcommand to score an existing run's output directory without re-calling any model, so homelab can rescore the One Piece runs already done.

Tests: synthetic glossary and lines (invented names only, no real subtitle or dub text) covering each count, alias matching, a name the reference spells differently from the glossary (counts against the glossary, say how in the docstring), and a run with no glossary names (all zero, no crash). Each test fails without the code.

Gate: full suite (`PATH="$PWD/.venv/bin:$PATH" python -m pytest -q; echo EXIT=$?`) and procoder check. Commit with no AI trailer; don't push. Leave the Evidence section empty.

## Acceptance criteria

- [x] The bake-off reports fixed, broken, inserted, missed, unchanged-correct and net name counts per arm, from existing run output with no model calls, in markdown and JSON.
- [x] Tests with invented names cover every count, alias matching, a reference spelling that differs from the glossary, and an empty case; each fails without the change.
- [x] Full suite and procoder check pass; diff --stat lists only Owns files; AGENT-GUIDE and CHANGELOG each gain one line.

## Evidence

<!-- close-gate:begin sha256=b0b751b3502e3240c9ffb3ee2b6b89d2c400700fc6c4ac564caa02ec61029175 -->

Head: 5598c75a90be41e5213b3ad3225aca2e44d5e9ab
Criteria sha256: 1d818bb81853eacc9295aaa7bad1c3bb7006dd77e69d176bd1a95dab788e756d

- reviewer: coder2; review_sha 30866e0a502201b8a1180f6b1473ebae93256ef4; verdict PASS; file /home/xena/work/code/.team/reviews/20261217-repair-name-scoring/reviewer-30866e0.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50190533229/job/154786433585 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50190533229/job/154786433303 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50190533229/job/154786433735 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/154786703500                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50190537546/job/154786440789 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50190537546/job/154786441191 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50190537546/job/154786441235 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50190537546/job/154786441225 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50190537546/job/154786441127 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50190537546/job/154786441042 |

<!-- close-gate:end -->

## Result

Implemented on branch `feat/repair-name-scoring`: name-level scoring for the repair bake-off, computed offline from existing run output.

### What changed

- `tools/repair_name_score.py` (new): glossary alias identity builder (names, phrases, and both sides of `hard_fixes`/`token_fixes`/`phrase_fixes`), case- and punctuation-insensitive whole-word presence matching, per-line classification into fixed/broken/inserted/missed/unchanged-correct and `net = fixed - broken - inserted`, run-directory loader (current `--json` `{arm: rows}` files, bare row-list files, JSONL rows, and `--dump-refs` files; rows with their own `ref` or refs matched by original text), markdown table and JSON report output, optional per-line JSONL detail. Error/empty markers count as no change. The module docstring explains that matching is glossary-driven, so a reference spelling absent from the glossary is invisible and counts against the glossary.
- `tools/bakeoff.py`: added `--name-score DIR` offline mode (with `--glossary`, optional `--refs`, `--json` summary, `--markdown` file, `--detail` JSONL), returning before card/model loading so no model or network call is made; anchored `--refs` runs also print the name-score markdown table after the existing report.
- `tests/test_repair_name_score.py` (new): invented-name tests for each count and net, alias/case/punctuation/whole-word matching, a reference spelling different from the glossary, an empty glossary, and the offline CLI over an existing run directory with model/network calls patched to fail.
- `docs/AGENT-GUIDE.md`: one line on the `tools/bakeoff.py` row describing `--name-score`.
- `CHANGELOG.md`: one `[Unreleased] > Added` line for name-level scoring.

### Evidence

- RED first: `python -m pytest -q tests/test_repair_name_score.py` failed at collection with `ModuleNotFoundError: No module named 'tools.repair_name_score'` before the module and CLI existed; after implementation the same file passed (5 tests).
- Full suite: `PATH="$PWD/.venv/bin:$PATH" python -m pytest -q` -> `EXIT=0` (output reached `[100%]`; repo `pyproject.toml` adds a second `-q`).
- Gate: `PATH="$PWD/.venv/bin:$PATH" procoder check` -> `EXIT=0`, `procoder gate: 5 clean, 0 unformatted, 0 unchecked, 0 out of scope, 31 hygiene finding(s) (0 blocking)`.
- Scope: only Owns files changed (`tools/bakeoff.py`, `tools/repair_name_score.py`, `tests/test_repair_name_score.py`, `docs/AGENT-GUIDE.md`, `CHANGELOG.md`, this task file).

### Escalations

None.

### Review verdicts

- fc396051e2d50029af25b6a0eb5366dcbda3226b reviewer @ freebuff: REJECT
- 90d1cfa419c720e60b319abda3ff8f5a7568fdd2 reviewer @ freebuff: PASS
- 30866e0a502201b8a1180f6b1473ebae93256ef4 reviewer @ coder2: PASS

### Round 2

- `tools/repair_name_score.py`: `load_run_dir` accepts only result rows carrying `out` and rejects rows marked `name_score_detail` or carrying `names`/`counts`; `write_outputs` marks every detail row with `name_score_detail: true`; module docstring notes detail rows are ignored as input.
- `tests/test_repair_name_score.py`: added `test_rescoring_a_run_dir_that_holds_its_detail_file_gives_the_same_counts`, writing `--detail` inside the run directory, rescoring twice, and asserting identical counts.
- Target tests: `.venv/bin/python -m pytest -q tests/test_repair_name_score.py` -> 6 passed, EXIT=0.
- Full suite (allowed form): `.venv/bin/python -m pytest -q` -> EXIT=1; failures are environment-only (subprocess `python3` on PATH lacks `pysubs2`, e.g. `tests/test_sidecar_output.py`), not the name-score tests.
- Blocked command (refused by seat shell rules, not run; lead to run): `PATH=/home/xena/work/code/DubTitlerr/.venv/bin:$PATH procoder check`. Plain `procoder check` reached 2 clean, 0 unformatted, 0 unchecked, 0 out of scope, with 1 blocking finding (`python tests: FAILED`, 0 passed, 0 failed from the same Python environment).
