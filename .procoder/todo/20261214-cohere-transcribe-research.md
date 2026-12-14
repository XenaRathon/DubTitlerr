# research: Cohere Transcribe 2 against Whisper: facts, fit, and an A/B plan for tools/asr_bakeoff.py (#68)

Status: open
Created: 2026-12-14
Type: research
Assigned: scout@claude sonnet (code-coder2)
Reason: an idle Claude seat with an Opus advisor; it wrote the glossary bake-off plan (PR #74) and knows the bake-off tools.
Owns: docs/asr-bakeoff/cohere-transcribe-2.md (new), .procoder/todo/20261214-cohere-transcribe-research.md (Result only)
Checkout: /home/xena/work/code/DubTitlerr-cohere, branch `docs/cohere-transcribe-research`, from origin/main 5ece7e3

## Description

Issue #68 (by coolcoder613eb) asks us to test Cohere Transcribe 2 as a Whisper replacement. The user wants an A/B test. `tools/asr_bakeoff.py` already A/Bs Whisper large-v3-turbo against NeMo and Qwen3-ASR on the same episodes, loading models one at a time and recording VRAM, load and wall time. Results from 2026-09-04 on a GTX 1060 6 GB and an RTX 2070 Super 8 GB are in `docs/asr-bakeoff/`, and the narrative is in `docs/wiki/Choosing-an-ASR-Model.md`. Read the issue with `gh issue view 68 -R XenaRathon/DubTitlerr --comments`.

Answer, each with a source (official docs, model card or repo, with a URL and the date read) or marked **unverified**:

1. **What it is:**
   - open weights or API-only;
   - license, and whether it fits a GPL-3.0 self-hosted app whose users run it at home;
   - parameter count and size on disk;
   - languages, and English quality claims (with any published WER and the benchmark).
2. **Running it locally:** the inference stack (transformers, vLLM or its own package), the precisions it supports, the VRAM needed and whether it fits 6 GB and 8 GB cards, and long-audio handling (a 24-minute episode).
3. **Features the pipeline needs:**
   - word-level timestamps, which reflow needs;
   - per-word or per-segment confidence, which the production judge uses;
   - a text prompt or vocabulary hint for names, which the glossary uses;
   - voice-activity detection or silence handling.

   Compare each with what the Whisper path uses today (`generate.py`), and say what is lost.
4. **Fit in `tools/asr_bakeoff.py`:** how the existing NeMo and Qwen entrants plug in (cite `file:line`), and what a Cohere entrant needs (a loader, transcribe, word timestamps, VRAM recording). Size it as a follow-up coding task with tests that import no GPU library, the same rule the tool's docstring states.
5. **The A/B plan:**
   - which episodes and cards (reuse the September set if the report says which);
   - the metrics: the harness's existing ones, plus name recall as defined in `docs/glossary-bakeoff/PLAN.md`;
   - exact commands for the homelab run, and an estimate of GPU time;
   - a decision rule for "switch, offer as an option, or drop".
6. **coolcoder613eb's patches:** look for a public fork or branch of DubTitlerr by coolcoder613eb (`gh api repos/coolcoder613eb/DubTitlerr` and their repo list) and summarise any Cohere-related changes. Read only; no comments or contact.

**Constraints:** write only `docs/asr-bakeoff/cohere-transcribe-2.md` and your Result. No model downloads or GPU runs, and no network beyond `gh`, the ctx7 docs CLI and reading web pages for sources. Never post anything anywhere. Commit on the branch and never push.

## Acceptance criteria

- [ ] `docs/asr-bakeoff/cohere-transcribe-2.md` answers questions 1-6, each with a dated source or marked unverified.
- [ ] It states plainly whether Cohere Transcribe 2 can run locally on a 6 GB and an 8 GB card, and which pipeline features (word timestamps, confidence, name prompt) it lacks compared with the Whisper path.
- [ ] The follow-up coding task for the `asr_bakeoff.py` entrant is sized (files, tests), and the A/B plan has commands, a GPU-time estimate and a decision rule.
- [ ] `git diff --stat origin/main...HEAD` lists only Owns files; `procoder check` on the new doc reports 0 BLOCKING.

## Evidence

## Result
