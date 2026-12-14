# research: plan the glossary bake-off, the full glossary pipeline against a simple per-episode baseline (decision 55)

Status: open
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

- [ ] `docs/glossary-bakeoff/PLAN.md` answers questions 1-5, each with `file:line` evidence or marked unverified.
- [ ] The plan names the validated shows and episode count, the metric, the per-arm commands, the GPU-time estimate and the decision rule.
- [ ] The missing code is listed as a sized follow-up task (files under `tools/`, tests).
- [ ] `git diff --stat origin/main...HEAD` lists only Owns files; `procoder check` on the plan reports 0 BLOCKING.

## Evidence

## Result
