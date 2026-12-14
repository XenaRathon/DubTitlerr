# research: Cohere Transcribe 2 against Whisper: facts, fit, and an A/B plan for tools/asr_bakeoff.py (#68)

Status: closed 2026-12-14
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

- [x] `docs/asr-bakeoff/cohere-transcribe-2.md` answers questions 1-6, each with a dated source or marked unverified.
- [x] It states plainly whether Cohere Transcribe 2 can run locally on a 6 GB and an 8 GB card, and which pipeline features (word timestamps, confidence, name prompt) it lacks compared with the Whisper path.
- [x] The follow-up coding task for the `asr_bakeoff.py` entrant is sized (files, tests), and the A/B plan has commands, a GPU-time estimate and a decision rule.
- [x] `git diff --stat origin/main...HEAD` lists only Owns files; `procoder check` on the new doc reports 0 BLOCKING.

## Evidence

Checked by the lead on 2026-12-14 (research route: worker → lead).

- **Citations:** `tools/asr_bakeoff.py:773-790` routes any name that is neither whisper nor qwen to `run_nemo` (so a `CohereLabs/...` name would go to NeMo), and `:920` calls `generate.load_glossary()` unconditionally; both re-read by the lead.
- **Model facts:** `curl https://huggingface.co/api/models/CohereLabs/cohere-transcribe-2.0` (lead, 2026-12-14): sha `e7a14c4`, `gated: false`, `license:apache-2.0`, matching the doc.
- **Scope:** `git diff --stat origin/main...HEAD` lists only the task file and `docs/asr-bakeoff/cohere-transcribe-2.md`.
- **Thresholds:** accepted by the user as written on 2026-12-14 (2-point WER margin, at most 2% unaligned words, at most 2x wall time; a default switch also needs a confidence replacement).
- **Open:** VRAM fit, fp16 quality and token-score access stay unverified until the homelab run.

## Result

**Outcome: done.** `docs/asr-bakeoff/cohere-transcribe-2.md` answers questions 1-6, committed on `docs/cohere-transcribe-research`. Every `path:line` in it was re-read with `sed -n` before the commit, and three ranges were tightened.

**Answers in brief**

- **Q1, what it is.** Open weights, Apache 2.0, not gated; Apache 2.0 code is compatible with a GPL-3.0 app.
  - Sizes, from the Hugging Face API (no auth, read 2026-12-14):
    - 2B: 2,147,302,279 BF16 parameters, a 4.29 GB `model.safetensors`, commit `e7a14c4`;
    - Nano: 456,018,823 parameters, 0.91 GB, commit `d99838e`.
  - 14 languages. The model card claims an English WER of 4.97 (Open ASR 9-set average) against Whisper large-v3's 8.24.
  - The same leaderboard also ranks Qwen3-ASR-1.7B above Whisper (6.15), yet Qwen lost to Whisper on our dub audio (`docs/wiki/Choosing-an-ASR-Model.md:19-27`).
- **Q2, local fit (a plain answer).** Neither card has native bf16, so the model would be cast to fp16. Whether quality holds at fp16 is **unverified**.
  - **6 GB:** the 2B model is borderline but plausible with pre-chunking. The closest measured analogue, Qwen3-ASR-1.7B with its 0.6B aligner (~2.3B parameters), ran at a 4,599 MiB peak on the 1060 (`docs/asr-bakeoff/gtx1060-6gb.json`). NeMo canary-1b-v2 ran out of memory there, which points at NeMo's loading, not size. Nano likely fits.
  - **8 GB:** the 2B model plausibly fits; Nano fits.
  - All VRAM figures are **unverified** until the run.
  - Long audio: clips over 35 s are split automatically at quiet points (model card line 148). The harness should still pre-chunk, because of the earlier Qwen out-of-memory lesson (`tools/asr_bakeoff.py:633-641`).
- **Q3, what is lost against `generate.py:1002-1013`:**
  - the name prompt: "No unstructured prompting… custom vocabulary lists are not supported" (model card line 436);
  - per-word probability, `avg_logprob` and `no_speech_prob`. Token scores are probably reachable through `output_scores`, but that is **unverified**;
  - beam search whenever word timestamps are on: timestamps need greedy decoding (model card line 181; the transformers source raises `ValueError` otherwise).
  - **Kept:** 10 ms word timestamps. **Gained:** built-in silence robustness (HushBench 0.00%).
- **Q4, harness fit.** Today `run_entrant` would misroute `CohereLabs/...` to NeMo (`tools/asr_bakeoff.py:773-790`).
  - Follow-up task: `is_cohere_name`, `CohereRun`, `run_cohere` (lazy transformers import, fp16, `chunk_wav`, `align_word_timestamps`) and a pure `parse_cohere_words`.
  - About 250 lines of tool plus 7-9 tests (~140 lines) in `tests/test_asr_bakeoff.py`, none importing a GPU library.
  - Two more parts:
    - **faster-whisper in the Cohere venv,** or importing `generate` only for whisper entrants: `main()` calls `generate.load_glossary()` unconditionally (`tools/asr_bakeoff.py:920`), and `generate` imports faster_whisper (`generate.py:54`).
    - **A `--report-only` merge of several reports,** so Whisper↔Cohere agreement is computed across the two venvs.
  - A separate venv for transformers ≥ 5.27; whether it actually conflicts with the existing pins is **unverified**.
- **Q5, the A/B plan.**
  - **Phase A:** the September set (Solo Leveling S02E04, Fate/Zero S01E01, the Kaguya movie with its real dub reference) on both cards. Whisper has to be re-run, because the September transcripts were stripped before commit.
  - **Phase B:** the validated-show spread from the glossary plan, with Whisper run both neutral and with the glossary prompt.
  - Commands are in the doc.
  - GPU time is an **estimate** by analogy with measured Qwen3-ASR `wall_s`: Phase A takes about 1.6 h on the 2070S and 4.3 h on the 1060.
  - The decision rule (drop / offer as an option / switch the default) is in the doc. Switching the default also needs a replacement for the confidence signals.
- **Q6, coolcoder613eb's patches.**
  - No public DubTitlerr fork or branch: `repos/coolcoder613eb/DubTitlerr` returns "Not Found", and the three forks of the repo belong to others.
  - In issue #68 they offered to send patches privately, so none are public.
  - Their `audio.cpp` fork has two OmniVoice Latin commits and nothing about Cohere. Upstream `audio.cpp` is a listed Cohere runtime; whether their patches use it is **unverified**.

**How the sources were read**

- `gh` returned HTTP 401 with no token. The issue, comments, repos, forks and gists were read through the unauthenticated GitHub REST API with `curl`; no token was used and nothing was posted.
- The model card and Cohere blog were first read by a web-fetch subagent. The decisive facts (license, gating, sizes, timestamps, prompting, chunking, greedy-only alignment) were re-read first-hand: the Hugging Face model API, the raw model card at the pinned sha, and the transformers `cohere_asr_v2` source via ctx7 (2 calls).
- Blog-only details (API pricing, the curl example) were not re-read, and are marked **unverified** or left out.
- The GPL-3.0 compatibility of Apache-2.0 was read from the FSF license list (gnu.org, 2026-12-14).
- **Corrections before closing.** A final review caught two errors in my first commit (`a5d18e8`), fixed in the next commit:
  - the 6 GB verdict for the 2B model ("very likely won't fit") contradicted the doc's own Qwen3-ASR-1.7B analogue;
  - the Cohere venv command would crash on the `generate` import.
- No model download, no GPU run, no push.

**Proof**

- `procoder check docs/asr-bakeoff/cohere-transcribe-2.md`: "1 clean, 0 unformatted, 0 unchecked, 0 out of scope, 2 hygiene finding(s) (0 blocking)". Both are pre-existing infos, in `release.yml` and `Dockerfile.builder`.
- `git diff --stat origin/main...HEAD` lists only the task file and `docs/asr-bakeoff/cohere-transcribe-2.md`; see the commit log on the branch.

**Escalations (for the lead or user)**

- The decision-rule thresholds (2-point WER margin, 2% unaligned words, 2× wall time) are proposals; confirm them before the run.
- A Cohere venv means a new requirements file outside this task's Owns list. The follow-up task decides where it goes.
- The maintainer may receive coolcoder613eb's patches privately on Discord. If they arrive, they could replace or speed up the follow-up coding task.
- Outside `Owns:`: the task header says "scout@claude sonnet"; this seat ran Opus.
