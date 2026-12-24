# fix(asr): Gemini billing gaps and a silently dropped word

Status: closed 2026-12-24
Created: 2026-12-24
Type: code
Review: single
Route: none
Story: #245 (follow-up to #207, sprint 016)
Assigned: coder (code-coder)
Reason: the spending limit is vital to the user; fix before the speech features ship.
Owns: asr_gemini.py (the Gemini provider module), asr_provider.py, spend_ledger.py, tests/, changelog.d/, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-gembill, branch `fix/asr-gemini-billing`, stacked on `feat/asr-gemini`

## Description

Read `~/work/code/.team/roles/coder.md`, `AGENTS.md`, `/home/xena/.agents/skills/test-driven-development/SKILL.md`, and the two nits plus the overshoot note in /home/xena/work/code/.team/reviews/20261223-asr-gemini-provider/critic-7592096.json.

Test first: failing tests in their own commit, then fix. Gate: module tests and callers', full suite once, `git diff --name-only feat/asr-gemini | PATH=<venv>:$PATH procoder check --paths-from -` (venv /home/xena/work/code/DubTitlerr/.venv). One `## Result` heading, Conventional Commit subjects. No AI trailers, don't push. Then `touch /home/xena/work/code/.team/notes/gemini-billing.done`.

## Acceptance criteria

- [x] Output tokens per chunk are capped to what the chunk length can need, so one bad reply cannot overshoot the limit by more than cents.
- [x] Costs of already billed chunks are recorded when a later chunk fails with a network error or timeout.
- [x] A word present in the reply text but missing from the timed words is not silently lost.

## Evidence

<!-- close-gate:begin sha256=d0bb172bedaf0d2d31302df37646b97fb35df453e22281a78bf44044192a76f9 -->

Head: fec3911db4a9f013e0cc07a487be3ce004849729
Criteria sha256: 6312138e633cc337fbfb90da5bc133df9456cb75c8eabaedd6310dbb2a578a3c

- reviewer: code-reviewer; review_sha fec3911db4a9f013e0cc07a487be3ce004849729; verdict PASS; file /home/xena/work/code/.team/reviews/20261224-asr-gemini-billing-gaps/reviewer-fec3911.json; findings: 0 blocker, 0 should-fix, 0 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI: none (stacked branch; CI runs on the Gemini PR that carries it)
<!-- close-gate:end -->

## Result

**Outcome.** Fixed all three #245 gaps in `asr_gemini.py`: per-chunk output-token caps replace the 262144 ceiling, earlier billed chunk usage is kept when a later chunk fails with a network error or timeout, and reply text words missing from the timed `words` list are refused instead of dropped. No live API call was made and no key was read.

**What changed.**

- `asr_gemini.py`: `MAX_OUTPUT_TOKENS` is now the 8192 hard ceiling; `max_output_tokens_for_seconds()` computes twice Google's 175 output tokens/min for the chunk length plus a 256-token margin, bounded to 512..8192; `gemini_chunk_body()` uses it when no explicit cap is given. The `transcribe()` loop now catches non-provider exceptions after a billed chunk, raises `ASRProviderError(..., cost_usd=billed_cost)` so `run()` records the known cost on failed settlement, and the docstring describes the cap. `_word_fingerprint()` checks that reply text and timed words match apart from case/punctuation; a mismatch raises a refusal before any partial segment is returned.
- `tests/test_asr_gemini.py`: added/updated tests covering per-chunk caps (direct bounds, 700 s two-chunk request scaling, existing request-body check), network `OSError`/`TimeoutError` after a billed chunk, and a missing text word; updated the repeated-line STOP test to include six timed words.
- `changelog.d/asr-gemini-billing-gaps.md`: changelog fragment for the fixes.
- `asr_provider.py` and `spend_ledger.py` needed no further change: the existing `ASRProviderError.cost_usd` and failed-settlement max logic from the previous round carry this round's values.

**Evidence per criterion.**

- **Output tokens per chunk are capped to what the chunk length can need.** `max_output_tokens_for_seconds(600.0)` returns 3756 tokens (2 x 10 min x 175 + 256), `max_output_tokens_for_seconds(60.0)` returns 606, and the hard ceiling is 8192 tokens ($0.061 output at list price; total under about $0.08 including input). Test-first commit `3d881d6`: `test_max_output_tokens_for_seconds_is_bounded_by_chunk_length`, `test_each_chunk_request_is_capped_by_its_own_duration` and the updated request-body assertion failed against the old 262144 default (`/tmp/gembill-red.txt`); all pass after `7435a54` (44 gemini tests).
- **Costs of already billed chunks are recorded when a later chunk fails with a network error or timeout.** In `transcribe()`, `billed_cost` is accumulated before parsing each replied chunk; if a later `_transport` call raises `OSError` or `TimeoutError`, the new handler raises `ASRProviderError("Gemini request failed after an earlier billed chunk (OSError|TimeoutError)", cost_usd=billed_cost)` and `run()` settles the failed reservation with that cost. `test_costs_of_earlier_billed_chunks_are_recorded_when_a_later_chunk_fails[OSError]` and `[TimeoutError]` use a 700 s two-chunk episode where chunk 1 costs $0.76 and chunk 2 fails; both assert `raised.value.cost_usd == 0.76`, ledger `status == failed`, `amount_usd == 0.76`, and monthly spend $0.76 (the old ledger kept only the $0.037 estimate); both failed before the fix and pass after.
- **A word present in the reply text but missing from the timed words is not silently lost.** `_parse_response` compares the text and timed-word letter fingerprints for each timed part; text `"Dont shoot him"` with only `Dont` and `him` now raises `ASRProviderError("Gemini reply text has words missing from the timed words; refusing a partial transcript")` instead of returning words missing `shoot`. `test_a_word_in_reply_text_missing_from_timed_words_is_refused_not_dropped` failed before the fix (no error) and passes after; punctuation-only differences remain accepted because non-alphanumerics are ignored.
- **Verification:** test-first commit `3d881d6` -> 6 failed (`/tmp/gembill-red.txt`); implementation `7435a54`; module + callers (`test_asr_gemini.py`, `test_asr_provider.py`, `test_asr_spend.py`, `test_asr_failure_setting.py`) 103 passed (`/tmp/gembill-targeted2.txt`); `tests/test_asr_gemini.py` 44 passed (`/tmp/gembill-green.txt`); `ruff check asr_gemini.py tests/test_asr_gemini.py` `All checks passed!`; full suite 6657 collected, exit 0 (`/tmp/gembill-full-suite.txt`); gate: `procoder gate: 4 clean, 0 unformatted, 0 unchecked, 0 out of scope, 37 hygiene finding(s) (0 blocking)`, exit 0 (`/tmp/gembill-gate.txt`).

### Escalations

- None. Branch `fix/asr-gemini-billing` is local-only and not pushed; no live Google API call was made and no key was read.

## Review

4ce7eb9 reviewer @ code-reviewer: PASS, verdict file reviews/20261224-asr-gemini-billing-gaps/reviewer-4ce7eb9.json
criteria 3/3 met

1. [N1] `asr_gemini.py:368` — nit: The _word_fingerprint mismatch check runs before `if unfinished is not None:` (line 368). If a MAX_TOKENS loop truncates mid-word so the trailing text word is missing from words[], the raised ASRProviderError reports 'reply text has words missing from the timed words' instead of the 'repetition loop: ... (finishReason MAX_TOKENS, ...)' diagnostic (verified by probe). Refusal and billing are unaffected because both raise ASRProviderError with billed_cost attached; running the check after `if unfinished is not None:` would keep the sharper diagnostic.
2. [I1] `` — info: Checks: git-ro HEAD equals 4ce7eb92a87b978a8602ecb42d717f4c6ed7e838; criteria_sha256 matches 6312138e...; git-ro status clean; diff feat/asr-gemini...HEAD touches 4 files (+163/-4), all within Owns, with Conventional Commits; test-first commit 3d881d6 verified test-only (tests/test_asr_gemini.py). All 3 fixes confirmed to fail against feat/asr-gemini:asr_gemini.py (262144 cap, silent 'shoot' drop, bare OSError dropping billed_cost). Targeted pytest passed (103 passed across gemini/provider/spend/failure). No live API calls made and no key read. Full suite and procoder check were not re-run in this sandbox.

4ce7eb9 reviewer @ code-reviewer: PASS, verdict file reviews/20261224-asr-gemini-billing-gaps/reviewer-4ce7eb9.json
criteria 3/3 met

1. [N1] `asr_gemini.py:368` — nit: The _word_fingerprint mismatch check runs before `if unfinished is not None:` (line 368). If a MAX_TOKENS loop truncates mid-word so the trailing text word is missing from words[], the raised ASRProviderError reports 'reply text has words missing from the timed words' instead of the 'repetition loop: ... (finishReason MAX_TOKENS, ...)' diagnostic (verified by probe). Refusal and billing are unaffected because both raise ASRProviderError with billed_cost attached; running the check after `if unfinished is not None:` would keep the sharper diagnostic.
2. [I1] `` — info: Checks: git-ro HEAD equals 4ce7eb92a87b978a8602ecb42d717f4c6ed7e838; criteria_sha256 matches 6312138e...; git-ro status clean; diff feat/asr-gemini...HEAD touches 4 files (+163/-4), all within Owns, with Conventional Commits; test-first commit 3d881d6 verified test-only (tests/test_asr_gemini.py). All 3 fixes confirmed to fail against feat/asr-gemini:asr_gemini.py (262144 cap, silent 'shoot' drop, bare OSError dropping billed_cost). Targeted pytest passed (103 passed across gemini/provider/spend/failure). No live API calls made and no key read. Full suite and procoder check were not re-run in this sandbox.
