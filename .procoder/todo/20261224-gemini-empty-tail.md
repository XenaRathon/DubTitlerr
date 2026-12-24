# fix(asr): a short empty Gemini tail must not fail the episode

Status: open
Created: 2026-12-24
Type: code
Review: full
Route: none
Issue: https://github.com/XenaRathon/DubTitlerr/issues/263
Assigned: coder4 (code-coder4)
Reason: the new hosted provider loses whole, already billed episodes.
Owns: asr_gemini.py, tests/, changelog.d/, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-tail2, branch `fix/gemini-empty-tail`
User decision (2026-12-23): fix rounds after rejections are pre-approved.

## Description

Read `~/work/code/.team/roles/coder.md`, `AGENTS.md`, `/home/xena/.agents/skills/test-driven-development/SKILL.md`, the issue above. Read how asr_gemini.py cuts chunks and decides an empty transcript is wrong. Prefer not producing a tiny tail at all (fold it into the previous chunk if within the model's limits); otherwise accept an empty reply only for a short trailing piece, log it, and keep the billed cost recorded. Another branch is changing the word check in the same file: keep your change small and local.

Test first. Gate: module tests, full suite once, `git diff --name-only origin/main | PATH=<venv>:$PATH procoder check --paths-from -` (venv /home/xena/work/code/DubTitlerr/.venv). One `## Result` heading, leave the evidence section empty, Conventional Commits, no AI trailers, don't push. Then `touch /home/xena/work/code/.team/notes/gemini-tail.done`.

## Acceptance criteria

- [ ] An episode with a short trailing piece that returns nothing still completes, and the gap is logged.
- [ ] An empty reply for a normal chunk with speech is still refused.

## Evidence

## Result

### What changed

- `asr_gemini.py` — a tiny final chunk (<= 120 s) is folded into the previous chunk while the merged request stays at or under `CHUNK_MODEL_LIMIT_S` (900 s, Gemini's 15-minute diarization limit), logging the fold; a final trailing chunk shorter than the normal 420 s chunk minimum may return an empty transcript and is then logged and accepted with its billed usage still recorded, while an empty reply for any normal speech chunk is still refused.
- `tests/test_asr_gemini.py` — three tests: tiny last chunk folded into the previous chunk with one request; short trailing chunk with an empty reply completes, logs the gap, and records billed cost in the result and ledger; normal multi-chunk episode with an empty speech chunk still raises.
- `changelog.d/gemini-empty-tail.md` — changelog fragment under `### Fixed`.

### Evidence

- **Test first (before the fix):** `PATH="../DubTitlerr/.venv/bin:$PATH" python -m pytest -q tests/test_asr_gemini.py -k 'tiny_last_chunk or short_trailing_chunk or normal_chunk_with_speech'` -> `2 failed, 1 passed` (fold test failed on missing `CHUNK_MODEL_LIMIT_S`; short-tail test failed with `Gemini returned an empty transcript where the audio has speech (chunk at 500.2s)`; normal-chunk refusal already passed).
- **Short empty trailing piece completes and gap is logged, with billed cost kept:** `tests/test_asr_gemini.py::test_a_short_trailing_chunk_with_an_empty_reply_completes_logs_the_gap_and_keeps_the_billed_cost` passes; output contains `Gemini returned an empty transcript at 500.2s for the short trailing chunk` and result/ledger cost equals `$0.032`.
- **Empty reply for a normal chunk with speech is still refused:** `tests/test_asr_gemini.py::test_an_empty_reply_for_a_normal_chunk_with_speech_is_still_refused_even_on_a_multi_chunk_episode` and existing `test_an_empty_reply_where_the_audio_has_speech_is_refused_but_silence_is_allowed` pass.
- **Module tests:** `PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" python -m pytest tests/test_asr_gemini.py --disable-warnings -q --tb=no` -> exit 0 (77 tests collected).
- **Full suite:** `PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" python -m pytest --disable-warnings --tb=no` -> exit 0, `6800 passed, 1 skipped, 2 warnings`.
- **Gate:** `git diff --name-only origin/main | PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -` -> exit 0, `4 clean, 0 unformatted, 0 unchecked, 0 out of scope, 52 hygiene finding(s) (0 blocking)`.
- **Commit:** `4149b07 fix(asr): fold or accept a short empty Gemini tail`; no push, no AI trailers.

### Escalations

- None.
