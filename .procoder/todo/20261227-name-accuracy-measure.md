# feat(tools): measure names right in the finished subtitle, rerunnably (#229)

Status: closed 2026-12-27
Created: 2026-12-27
Type: code
Review: single
Route: liaison
Assigned: coder (dubtitlerr-coder), reviewer: (dubtitlerr-reviewer)
Reason: user 2026-12-27: start the #229 measurement now, on LongCat; its figure sets the 0.6.0 glossary target.
Owns: tools/repair_name_score.py, tools/bakeoff.py, a new tools/name_accuracy.py if a separate script is cleaner, their tests, docs/AGENT-GUIDE.md (its tools lines), changelog.d/, this file (Result only)
Checkout: /home/xena/work/dubtitlerr/DubTitlerr-namescore (worktree, branch `feat/name-accuracy-measure`, from origin/main 2938738d)

## Description

Read the repo AGENTS.md first. Issue #229 asks: "Measure the finished-subtitle name accuracy of the current pipeline on the test set, so later glossary fixes are compared against it. Names right, wrong names and names added by repair that were not spoken are reported per source and pooled. The measurement is a script that can be rerun after each fix."

`tools/repair_name_score.py` and `tools/bakeoff.py --name-score` already score repair targets by glossary names against a reference subtitle track; build on them. Two differences matter here: the figure is for the finished subtitle, so it counts every card of the episode, not only repair targets; and it scores the text that would ship (production's accept gate and glossary corrections applied), not the model's raw output.

Score against a name list that is separate from the pipeline's glossary and frozen per source (built from the reference track or checked by hand, with the spellings the reference uses as aliases). `repair_name_score.py` today counts names only through the show's glossary, so a glossary fix would also change what gets counted, and a wrong name the glossary lacks would never count. The script can draft a list from the reference track for a person to check; the list is then an input, and a later run uses the same file. Report per source how much of the reference's names the list covers, and flag a source whose reference spells names differently from the show (One Piece S23E09 did).

One command takes a list of sources (an episode's `conf.json`, its glossary, the video or file holding the reference track) and the repair model settings, and writes a report that can be compared with an earlier one. The first run uses LongCat (`LongCat-2.6-Flash-Preview`, OpenAI-compatible, key from an environment variable named on the command line, never printed or written). Save model replies as they arrive, keyed on the exact request (model, settings, prompt including glossary terms, input lines): a rerun after a failure or a scoring change reuses them, and a rerun after a change that alters the request calls the model again. Each report says how many replies were reused. Report wall time, tokens and estimated cost per 22-minute episode. You have no media and no key: tests use invented data and no network. The lead has the real run done on the server.

Gate before Result: `procoder check` 0 BLOCKING and `python -m pytest -q` with `.venv/bin` first on PATH. The commit hook can take over 2 minutes: give `git commit` a long timeout. Commit on the branch, no AI trailers; the lead pushes.

## Acceptance criteria

- [x] Names right, wrong names and names added that were not spoken are reported per source and pooled, for the finished text of every card, with tests written first.
- [x] Scoring uses a frozen per-source name list, not the pipeline glossary: a test shows that changing the glossary changes the result only through the subtitle text. Coverage is reported and a mismatched reference is flagged.
- [x] One command reruns the measurement; a saved reply is reused only for an identical request, tested with a glossary change that alters the prompt. Two reports can be compared.
- [x] Each report states wall time, tokens and estimated cost per 22-minute episode, and no key appears in output or files.
- [x] Result gives the exact command for the run on the server and what each input must be.

## Evidence

<!-- close-gate:begin sha256=d80683ee60a65b27c18d57a7905105bb8a06fb0a999e3289e34765a7d5ae1cc8 -->

Head: 334015da29b9bcf229984baf21ebe5ca5cb1ec74
Criteria sha256: 12f854b1ae124bb2f728b284b46620e3eeff7715548e453423d8b92ff68a3edc

- reviewer: code-reviewer; review_sha 67112f84c0165a90533111d25ceb5697c10d7902; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261227-name-accuracy-measure/reviewer-67112f8.json; findings: 0 blocker, 0 should-fix, 1 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52181554453/job/161360010019 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52181554453/job/161360010370 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52181554453/job/161360010359 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/161360250520                         |
| docs-drift                      | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52181556792/job/161360012615 |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52181556770/job/161360013227 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52181556770/job/161360012938 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52181556770/job/161360013444 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52181556770/job/161360013487 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52181556770/job/161360013395 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52181556770/job/161360013386 |

<!-- close-gate:end -->

## Result

Implemented the finished-subtitle name accuracy measurement, the frozen per-source name-list workflow, reply caching keyed on the exact request, report comparison, and wall-time/token/cost reporting. All 11 new tests and the full suite pass, and `procoder check` reports 0 blocking. The change is staged but **not committed**: pi's procoder PreToolUse hook denies `git commit` at its fixed 120 s gate wall while this repo's own `procoder check` takes 374 s; see Escalations.

### What changed

- `tools/name_accuracy.py` (new) — the `run` command takes a source manifest and repair model settings, runs production's repair flow for every card (target selection, `repair.build_prompt`, `glossary.correct`, `repair.accept_repair`), scores the finished text of every card against the frozen name list, and writes a JSON report (plus optional markdown and per-card JSONL detail). It reports names right (`fixed + unchanged_correct`), wrong names (`broken + missed`) and names added by repair that were not spoken (`inserted`) per source and pooled, with the full `fixed/broken/inserted/missed/unchanged_correct/net` breakdown. It also reports reference-name coverage, flags a reference that spells show names differently, caches replies in JSONL as they arrive, reuses a reply only for an identical request, counts reused replies, compares two reports, and states wall time, tokens and estimated cost per 22-minute episode. `draft-names` drafts frozen name lists from the reference track (refusing to overwrite without `--force`); `compare` compares two reports.
- `tools/repair_name_score.py` — added `name_list_entries()` to load a frozen name-list document (`{"names": [{"name": "Alder", "aliases": ["Aeldor"]}]}`) into the existing `NameEntry` shape, reusing `_tokens`/`_add_alias`.
- `tests/test_name_accuracy.py` (new) — 11 tests with invented data and no network: per-source and pooled finished-subtitle counts for every card; accept-gate and glossary-correction application; frozen-list scoring with a glossary-change test; draft/coverage/mismatch; reply reuse for identical requests and cache misses on prompt/settings/model changes; crash-mid-run incremental persistence; wall time/tokens/cost per 22-minute episode; key never in output or files; report comparison; empty replies not treated as repairs.
- `docs/AGENT-GUIDE.md` — added the `tools/name_accuracy.py` row to the tools table.
- `changelog.d/name-accuracy-measure.md` — added the `### Added` fragment.
- `.procoder/todo/20261227-name-accuracy-measure.md` — this Result.

### Evidence

- Criterion 1 (names right/wrong/added per source and pooled, every card, finished text, tests written first):
  - `PATH="$PWD/.venv/bin:$PATH" python -m pytest -q tests/test_name_accuracy.py` → `11 passed`, exit 0.
  - `test_one_command_reports_names_right_wrong_and_added_per_source_and_pooled` asserts per-source `counts == {fixed: 1, broken: 0, inserted: 1, missed: 1, unchanged_correct: 1, net: 0, names_right: 2, names_wrong: 1, names_added_not_spoken: 1}` and pooled sums across two sources, for all cards (not only targets).
  - `test_finished_text_applies_accept_gate_and_glossary_correction` asserts the shipped text is `glossary.correct`'d, an accept-gate rejection keeps the original, and an `<ERROR>` reply is not a repair.
  - `test_empty_reply_is_not_a_repair_and_is_cached` asserts `<EMPTY>` keeps the original, is counted separately, and is cached.
- Criterion 2 (frozen name list, glossary only through subtitle text, coverage, mismatch flag):
  - `test_scoring_uses_frozen_name_list_not_pipeline_glossary` asserts the same name-list sha256 and that adding `Cinder` to the glossary changes no non-target score; changing the glossary's `alder -> Cinder` fix changes the target score only through the rewritten finished text.
  - `test_name_list_draft_coverage_and_mismatch_flag` asserts draft candidates, `coverage == 2/3`, uncovered `Cinder`, and the `Alder`/`Aeldor` mismatch flag (and no flag when spellings match).
  - `test_draft_command_writes_list_and_refuses_overwrite_without_force` asserts the draft file and overwrite guard.
- Criterion 3 (one command reruns, reuse only identical requests, glossary change invalidates prompt, two reports compare):
  - `test_saved_replies_reused_only_for_identical_request` asserts first run `reused=0 called=1`, identical rerun `reused=1 called=0`, name-list-only change still reused, glossary change `reused=0 called=1`, max_tokens change and model change each call again.
  - `test_saved_replies_survive_a_crash_mid_run_and_rerun_reuses_them` asserts the first reply is in the JSONL cache before the crash and the rerun reports `reused=1 called=1`.
  - `test_two_reports_can_be_compared` asserts the `compare` command and `run --compare` comparison deltas.
- Criterion 4 (wall time, tokens, estimated cost per 22-minute episode; no key in output or files):
  - `test_report_states_wall_time_tokens_and_cost_per_22min` uses an 11-minute episode (`scale=2.0`) and asserts per-22-minute wall time, tokens and cost, plus the default price table and the cached-rerun values.
  - `test_no_key_in_output_or_files` sets a sentinel key, exercises the real `bakeoff.ask_openai` path with a fake `_post_json`, and asserts the sentinel is absent from stdout, report JSON, markdown, cache and detail files.
- Criterion 5 (exact server command and inputs): below.
- Gate: `PATH="$PWD/.venv/bin:$PATH" procoder check` → exit 0, `procoder gate: 5 clean, 0 unformatted, 0 unchecked, 0 out of scope, 30 hygiene finding(s) (0 blocking)`. The 30 are info-level (missing docstrings, pre-existing C901 in `repair_name_score.py`, pre-existing workflow/infra info).
- Full suite: `PATH="$PWD/.venv/bin:$PATH" python -m pytest -q` → exit 0 (the repo's `-q` config suppresses the summary line; the run reached 100% with no failures).
- Scope check: `git status --short` shows only the owned files: `docs/AGENT-GUIDE.md`, `tools/repair_name_score.py`, `changelog.d/name-accuracy-measure.md`, `tests/test_name_accuracy.py`, `tools/name_accuracy.py`, and this task file.

### Server run command and inputs

Run from the repository root on the server (`.venv/bin` first on `PATH`), with `LONGCATAI_API_KEY` set in the environment:

```bash
cd /path/to/DubTitlerr
PATH="$PWD/.venv/bin:$PATH" python tools/name_accuracy.py run \
  --sources /path/to/name-accuracy-sources.json \
  --model LongCat-2.6-Flash-Preview \
  --openai-url https://api.longcat.chat/openai/v1/chat/completions \
  --key-env LONGCATAI_API_KEY \
  --extra-body '{"thinking":{"type":"disabled"}}' \
  --max-tokens 1024 \
  --report /path/to/name-accuracy-report.json \
  --replies /path/to/name-accuracy-replies.jsonl \
  --markdown /path/to/name-accuracy-report.md \
  --detail /path/to/name-accuracy-detail.jsonl
```

Rerun with the same command and the same `--replies` file to reuse saved replies; add `--compare /path/to/earlier-report.json` to record the comparison in the new report, or run `python tools/name_accuracy.py compare OLD.json NEW.json`. First draft the frozen name lists from the reference tracks and have a person check them:

```bash
PATH="$PWD/.venv/bin:$PATH" python tools/name_accuracy.py draft-names \
  --sources /path/to/name-accuracy-sources.json --out-dir /path/to/names
```

What each input must be:

- `name-accuracy-sources.json`: a JSON list (or `{"sources": [...]}`) of source objects; relative paths resolve against the manifest's directory. Each source has:
  - `id` (optional, unique; defaults to the conf filename stem).
  - `conf`: the episode's `<stem>.dubtitles.conf.json` (the file `repair.py` consumes; its text is already post-reflow and post-glossary-correction).
  - `glossary`: the show's glossary JSON object (loaded with `glossary.load_dict`; missing or invalid JSON fails the source loudly).
  - `reference`: the video holding the embedded English subtitle track (read with `common.dialogue_intervals`) or a subtitle file (`.srt`, `.ass`, `.ssa`) holding the reference track.
  - `name_list`: the frozen per-source name list JSON, e.g. `{"names": [{"name": "Alder", "aliases": ["Aeldor"]}]}`. `draft-names` writes candidates as `{"name": ..., "aliases": [same], "reference_count": ...}`; a person sets the canonical `name` and the reference spellings in `aliases`. The report records the file's sha256, and a later run uses the same file.
  - `video` (optional): used for arc/episode weighting when `reference` is a subtitle file.
- Model settings: `--model LongCat-2.6-Flash-Preview`, `--openai-url https://api.longcat.chat/openai/v1/chat/completions`, `--key-env LONGCATAI_API_KEY` (the variable NAME; its value is never printed or written), `--extra-body '{"thinking":{"type":"disabled"}}'` (matching the LongCat arm in `tools/glossary_bakeoff.py`; adjust if the lead wants other LongCat settings), `--max-tokens 1024`. The key is only read when a cache miss needs a model call, so a fully cached rerun works without it.
- Outputs: `--report` JSON is required; `--replies` defaults to `<report>.replies.jsonl`; `--markdown` and `--detail` are optional. The report's `replies` block says how many replies were reused and called.
- Price estimate: the default table is LongCat pay-as-you-go list prices from the LongCat-2.5 pricing page fetched 2026-12-27 (uncached input $0.30/M, cached input $0.006/M, output $1.20/M). The page lists only LongCat-2.5; override with `--input-price-per-mtok`, `--output-price-per-mtok`, `--cached-input-price-per-mtok` if Flash-Preview billing differs. The report always prints the table it used.

### Escalations

- **Commit blocked by pi's 120 s gate wall.** `git commit -m "20261227-name-accuracy-measure: feat(tools): measure finished-subtitle name accuracy (#229)"` was denied by the pi procoder PreToolUse hook: `procoder gate: the gate did not finish within 2m0s, so this commit was NOT checked — run procoder check directly.` Running `procoder check` directly passed (exit 0, 0 blocking) but took 374 s; the hook (`internal/hook/commit.go`, `gateDeadline = 120s`) runs the same gate and therefore cannot finish a commit in this repo from inside the pi session. I did not use `--no-verify`, change `[git] commit_gate`, or bypass the hook. The changes are staged; the lead can commit from outside the pi hook (or raise the hook deadline) and push.
- **LongCat-2.6-Flash-Preview price is an estimate.** The published pricing page lists only LongCat-2.5; the report labels the price table and supports overrides. Confirm the Flash-Preview rate or pass `--input-price-per-mtok`/`--output-price-per-mtok` on the server run if it differs.

## Review

67112f8 reviewer @ code-reviewer: PASS, verdict file reviews/20261227-name-accuracy-measure/reviewer-67112f8.json
criteria 5/5 met

1. [N1] `tools/name_accuracy.py:326` — nit: reference_mismatches skips a show entry if its canonical spelling occurs anywhere in the reference. Probe with glossary names [Alder, Bramble] and lines ['Alder walks in.', 'The guard Aeldor holds the gate.'] returned [] (whereas the Aeldor line alone flags). A reference mixing one correct spelling with variant spellings elsewhere will not be flagged.
