# feat(tools): MOSS-Transcribe-Diarize entrant for the ASR bake-off (#68)

Status: open
Created: 2026-12-15
Type: code
Review: single
Assigned: coder (Freebuff)
Reason: The user wants MOSS-Transcribe-Diarize 0.9B (Apache-2.0, joint transcription, speaker labels and timestamps) in the #68 bake-off. It is the last open-weight candidate; homelab's GPU kit waits for the merge sha.
Issue: XenaRathon/DubTitlerr#68
Owns: tools/asr_bakeoff.py, tests/test_asr_bakeoff.py, docs/asr-bakeoff/README.md (the MOSS section only), CHANGELOG.md (one [Unreleased] line), .procoder/todo/20261215-asr-bakeoff-moss.md
Checkout: this repo, branch `feat/asr-bakeoff-moss`, from origin/main

## Description

Another entrant for tools/asr_bakeoff.py.

**Read the current docs first.** Fetch the model card (Hugging Face `OpenMOSS-Team/MOSS-Transcribe-Diarize`) and the serving notes (SGLang or vLLM, OpenAI-compatible `/v1/audio/transcriptions`). Cite what you rely on in the Result; don't build from memory.

Reuse the existing `api:` entrant's transport (`run_api`, the stdlib HTTP path to a `<base>/audio/transcriptions` endpoint). MOSS is served by the operator, so the entrant takes a base URL and model name; it loads no model in-process and imports no heavy module.

1. **Entrant:** send audio in chunks sized to the model's documented limit (cite it), with `response_format=verbose_json` if the server returns parsed speaker segments, else parse the canonical `[start][Sxx] text [end]` text yourself. Produce the harness's common run result: words or segments with timestamps (say which timing source you used) and speaker ids per segment.
2. **Parser:** handle `[Sxx]` ids, a missing speaker tag, an unclosed segment, and timestamps that go backwards. A line the parser can't read is counted and logged, never dropped silently.
3. **Speaker data:** emit speaker turns and chunk spans in the same shape the Granite and Gemini entrants emit, so the speaker metric in #134 can use them later. Speaker ids are per chunk and not comparable across chunks; say so in the report. Don't build the metric here.
4. **Scoring:** score text through the harness's existing normalisation. Speaker tags and timestamps must not reach the WER text (the #136 stripping covers `[...]`; add a test that proves a `[S01]` tag cannot count as a word).
5. **Report and CLI:** the label carries the model name and settings, as the other entrants do. A failed chunk is named in the report with the server's error, and finished chunks are cached as each one completes.
6. **Tests:** no network and no real model; stub the HTTP seam with recorded-shape fixtures (verbose_json and plain text). Cover the parser cases above, the speaker-tag-not-a-word case, the failed-chunk report, and the CI-only import with no heavy modules.
7. Merge origin/main into your branch before you finish. Resolve conflicts keeping both sides.

No credit lines are required. Run the full suite with `.venv/bin` first on PATH (single `-q`, paste the summary line exactly) and procoder check. Commit on the branch with NO trailer of any kind (no Co-authored-by, no Generated with), no personal names or local paths. Don't push.

## Acceptance criteria

- [ ] A MOSS entrant runs through the existing API transport with a parser for `[start][Sxx] text [end]` output, speaker turns emitted for #134, and each doc claim cited.
- [ ] Speaker tags and timestamps cannot reach WER text; a test proves it.
- [ ] Tests need no network or model; the CI-only import loads no heavy module; the full-suite summary line and gate are pasted exactly; `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

## Result
