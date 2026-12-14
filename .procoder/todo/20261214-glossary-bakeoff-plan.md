# research: plan the glossary bake-off, the full glossary pipeline against a simple per-episode baseline (decision 55)

Status: closed 2026-12-14
Created: 2026-12-14
Type: research
Assigned: scout@claude sonnet (code-coder2)
Reason: an idle Claude seat with Opus advisor, because this needs judgement on measurement design; the pi scout fabricated citations this month.
Owns: docs/glossary-bakeoff/PLAN.md (new), .procoder/todo/20261214-glossary-bakeoff-plan.md (Result only)
Checkout: /home/xena/work/code/DubTitlerr-bakeoff, branch `docs/glossary-bakeoff-plan`, from origin/main 8f63707

## Description

Decision 55: before any more glossary work, measure how much the full glossary pipeline adds over a simple baseline. If the baseline comes within a few points, about 6,800 lines of glossary code could go. This task plans the measurement and runs nothing heavy: the runs need a GPU and the real library, which a later homelab task will provide.

**Arms to compare:**

- **Full:** today's per-show glossary prompt (mine → acquire → arc tags → verify; `gen_loop.sh` ~lines 101-170; `generate.py:146` `glossary.prompt_for(GLOSS, show)`).
- **Baseline:** Verbatim-style per-episode prompting. Take the capitalised words from that episode's English sub track: drop sentence-first words, use a stoplist, need at least 2 occurrences, keep the top 120. The prompt is "Names and terms used in this episode: …", capped at 60 terms for Whisper's 224-token prompt limit. This is Verbatim (github.com/wastedpadre/verbatim, MIT, © 2026 wastedpadre, read at commit 52a72a4) `backend/app/pipeline/glossary.py:43-86`; read it with `gh api repos/wastedpadre/verbatim/contents/backend/app/pipeline/glossary.py?ref=52a72a4` or a shallow clone into /tmp. Describe it, don't copy it yet.
- **None:** no prompt, as a floor.

**Questions the plan must answer, each with `file:line` evidence:**

1. **The existing tool:** what `tools/glossary_bakeoff.py` measures today (LLM adjudication arms for verify/acquire, not ASR output), and whether any part of it is reusable here. Its docstring names `specs/glossary-decision-bakeoff/spec.md`; say whether that file exists.
2. **Data:** which shows count as "validated" (have curated glossaries or ground-truth subtitles), where their ground truth lives, and how many episodes are enough.
3. **Metric:** name accuracy is the point. Propose a score, for example recall and precision of glossary names in the ASR output against the ground-truth sub, plus overall WER as a guard. Say how `tools/asr_bakeoff.py` and `docs/asr-bakeoff/` already compute WER, and reuse that.
4. **The run:** the exact commands a homelab operator would run, the GPU time per arm (estimate from `docs/asr-bakeoff/*.json`, marked as an estimate), and the code the run needs that doesn't exist yet. Size that code for a follow-up coding task, and put it under `tools/`.
5. **The decision rule:** what result means "drop the full pipeline", "keep it", or "measure more".

**Constraints:** read-only except `docs/glossary-bakeoff/PLAN.md`. No GPU or model runs, no network beyond `gh` and a clone of Verbatim, no edits to code. Commit the plan on the branch; never push. Mark anything you could not check as **unverified**.

## Acceptance criteria

- [x] `docs/glossary-bakeoff/PLAN.md` answers questions 1-5, each with `file:line` evidence or marked unverified.
- [x] The plan names the validated shows and episode count, the metric, the per-arm commands, the GPU-time estimate and the decision rule.
- [x] The missing code is listed as a sized follow-up task (files under `tools/`, tests).
- [x] `git diff --stat origin/main...HEAD` lists only Owns files; `procoder check` on the plan reports 0 BLOCKING.

## Evidence

Checked by the lead on 2026-12-14 at ca21e80 (research route: worker → lead; no reviewer or critic).

- **Citations:** spot-checked `mine_glossary.py:394-398` (mine writes `initial_prompt` from the top 30 names), `generate.py:146` (`glossary.prompt_for`), `README.md:90` (One Pace, SAO, Digimon validated), `tools/asr_bakeoff.py:480` (prompt hard-coded to `generate.INITIAL_PROMPT`), and `glossary_acquire.py:863-870` / `glossary_verify.py:707` (`initial_prompt` passed through untouched). All match.
- **Scope:** `git diff --stat origin/main...HEAD` lists only the task file and `docs/glossary-bakeoff/PLAN.md` (lead re-ran).
- **Thresholds:** accepted by the user as written on 2026-12-14 (epsilon = max(2 points, run-to-run noise), 32-64 episodes, 1-point WER guard, per stratum).
- **Gate:** the seat's `procoder check docs/glossary-bakeoff/PLAN.md` at 73d7e69 reports 0 blocking; CI on PR #74 is checked before merge.
- **Open:** the SAO and Digimon deployed glossaries and the homelab Whisper model are unverified; step R0 of the plan records them before the run.

## Result

**Outcome: done.** `docs/glossary-bakeoff/PLAN.md` (commit 31e5394) answers questions 1-5. Every `path:line` in it was re-read with `sed -n` before the commit. Six wrong line numbers were found and corrected, and the claims that could not be checked are marked **unverified**.

**The finding that reshapes the bake-off.**

- The glossary reaches Whisper only through the `initial_prompt` string: `glossary.py:296-301` and `:308-311`, used at `generate.py:146` and `:1013`.
- Only mining writes that string, and only once. When a glossary has no prompt, mine builds one from its top 30 names (`mine_glossary.py:394-398`) and never rewrites it later.
  - Acquire and verify never write it: `glossary_acquire.py:868-872`, `glossary_verify.py:707`.
  - None of the 15 repo prompts uses mine's template; they look hand-written.
  - The deployed SAO and Digimon glossaries are probably mine-written (**unverified**). Step R0 records this per show.
- So "full prompt vs Verbatim prompt" alone measures at most one first-pass output of mining. Most of the ~6,800 lines act after decoding:
  - `glossary.correct` at `generate.py:813-817`;
  - the repeat-loop exemption at `generate.py:807`;
  - repair targeting at `repair.py:320-325`.
- The plan therefore uses two layers:
  - a GPU pass per prompt (full, Verbatim-style, neutral);
  - a CPU replay of `text_stages` with the correction glossary swapped (`generate.py:789`, the path `process_text` uses at `:939-962`).
  - The off-diagonal cells separate the prompt's effect from the correction's.
- Scoring is at card level, after correction and before repair. Anchored repair reads the fansub reference (`repair.py:21-22`), so scoring after repair would score the reference against itself.
- **Correction made before closing.** My first draft said nothing in the glossary pipeline writes the prompt. That claim rested on a grep cut short by `head -40`. The final review caught it, and a full grep (`grep -n initial_prompt mine_glossary.py glossary_verify.py glossary_acquire.py tools/glossary_doctor.py …`) found the writer at `mine_glossary.py:398`, plus a hand-run editor at `tools/glossary_doctor.py:77-100`. §0 and step R0 were rewritten to match.

**Per question**

1. **The existing tool.** `tools/glossary_bakeoff.py` measures LLM adjudication for verify and acquire (`:4-8`), not ASR output.
   - Only the resumable-JSONL pattern (`:754-770`) and the error-row rule (`:54`) are reusable.
   - `specs/glossary-decision-bakeoff/spec.md` does not exist (`ls`: "No such file or directory").
2. **Data.**
   - Validated shows per `README.md:90`: One Pace, SAO and Digimon. The repo has **no SAO or Digimon glossary**; their deployed copies are **unverified** and get frozen at step R0.
   - The reference is the fansub track via `mine_glossary.eng_sub_text` (`:84`), which skips our own muxed track (`:85-90`).
   - Three strata: fansub; simulated no-fansub (CPU only); real no-fansub (needs a human name list).
   - At least 32 episodes, grown until the paired CI is within ±2 points, capped at 64.
3. **Metric.**
   - Primary: name recall with min-capped counts against the reference.
   - Guards: a false-name rate, and WER relative to the None arm using `tools/asr_bakeoff.py:140-178`. Absolute WER against a fansub is invalid, because the fansub is not the dub script.
4. **The run.** R0 to R3 with exact commands.
   - GPU estimate (**an estimate**, from `docs/asr-bakeoff/*.json` `wall_s`): about 4.3 h with turbo, 8.7 h with large-v3, on the 1060 for the minimum set.
   - Which model the homelab runs is **unverified** (`generate.py:85-88`).
5. **The decision rule.** Drop, keep or measure more, per stratum, with margin ε = max(2 points, the run-to-run noise from step R2).

**Missing code**, sized as a follow-up task:

- One tool, `tools/glossary_asr_bakeoff.py`, with `prep`, `transcribe`, `replay` and `score`: about 600 lines, plus `tests/test_glossary_asr_bakeoff.py` at about 300 lines.
- It can't reuse `asr_bakeoff.run_whisper` as is, because that hard-codes the prompt (`tools/asr_bakeoff.py:480`).
- Verbatim (`52a72a4`, `backend/app/pipeline/glossary.py:43-86`) is described in the plan, not copied.

**Proof**

- `procoder check docs/glossary-bakeoff/PLAN.md`: "1 clean, 0 unformatted, 0 unchecked, 0 out of scope, 3 hygiene finding(s) (0 blocking)", run at 73d7e69. All three are info: two pre-existing (`release.yml`, `Dockerfile.builder`) and one about a 79-character commit subject on 31e5394.
- `git diff --stat origin/main...HEAD` lists only `.procoder/todo/20261214-glossary-bakeoff-plan.md` and `docs/glossary-bakeoff/PLAN.md`.
- No GPU, model, network or code change. The only network access was `gh api` plus a clone of Verbatim into the session scratchpad. Nothing pushed.

**Escalations (judgement calls for the lead or user)**

- Confirm ε (2 points), the 64-episode cap, the 1-point WER guard and the "material no-fansub share" before the run, so the rule can't bend to the result.
- The plan scores Baseline with DubTitlerr's `glossary.correct()` on a terms-only glossary, the post-cut shape, and not Verbatim's own difflib 0.82 (`clean.py:175-211`). Verbatim's correction is a secondary cell.
- The 6,800 / "12 modules" figure comes from the master-prompt report (`report.md:65,269`), which doesn't list the modules. My `wc -l` of 11 obvious modules gives 6,526.
- Outside `Owns:`: the task header says "scout@claude sonnet"; this seat ran Opus.
