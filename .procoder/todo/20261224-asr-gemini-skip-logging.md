# fix(asr): log what Gemini's word check ignores, and token counts

Status: open
Created: 2026-12-24
Type: code
Review: single
Route: none
Story: #250 (part: logging and the angle-bracket test, before the live run)
Assigned: coder (code-coder)
Reason: a supervised live run must show what was skipped and how tokens are counted.
Owns: asr_gemini.py, tests/, changelog.d/, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-gemlog, branch `fix/gemini-skip-logging`

## Description

Read `~/work/code/.team/roles/coder.md`, `AGENTS.md`, `/home/xena/.agents/skills/test-driven-development/SKILL.md`. Log each ignored bracketed tag (the tag text, truncated, never the key) and, per chunk, the usage counts (candidatesTokenCount and the other usageMetadata numbers) next to the number of timed words. Test the angle-bracket alternative (or remove it). Test first, gate as usual (venv /home/xena/work/code/DubTitlerr/.venv), one `## Result` heading, Conventional Commits, don't push, then `touch /home/xena/work/code/.team/notes/gemini-skip-log.done`.

## Acceptance criteria

- [ ] A run logs every ignored tag and each chunk's token counts with its timed word count.
- [ ] The angle-bracket alternative has a test or is removed.

## Evidence

## Result

### What changed

- `asr_gemini.py`: track bracketed tags stripped by the word check (`_ParsedChunk.ignored_tags`, `_ignored_tags`), log one line per parsed chunk with the timed-word count, every numeric `usageMetadata` field (including nested token details and `candidatesTokenCount`), and every ignored tag (`_short_tag` truncates to 24 chars, `_usage_numbers` formats all numbers, whole line passed through `self._redact` so the API key can never appear). Logging runs before the empty/untimed checks so rejected chunks that still parsed are visible.
- `tests/test_asr_gemini.py`: added 3 logging tests (one chunk with tags and nested usage, two chunks with separate counts, key redaction plus tag truncation) and 2 angle-bracket acceptance cases (`<laughs>`, `<soft music>`).
- `changelog.d/asr-gemini-skip-logging.md`: changelog fragment for the new logging.

### Evidence

- **Ignored tags and per-chunk token/word counts:** test-first commit `4878b97` added the logging tests; before the fix the module run had 3 failed logging tests (`/tmp/gemlog-red.txt`: no output / `DID NOT RAISE`, no `timed words=`, no `[redacted]`). After implementation commit `d21f40e`, the output contains `timed words=2`, `candidatesTokenCount=56`, `promptTokenCount=1234`, `totalTokenCount=1290`, `thoughtsTokenCount=7`, `cachedContentTokenCount=89`, `tokenCount=1200`, `[laughs]`, `[soft music]`; a two-chunk run has 2 lines with `timed words=1` / `promptTokenCount=8000` / `candidatesTokenCount=800` and `timed words=3` / `promptTokenCount=9000` / `candidatesTokenCount=900`. A tag containing the key logs `[redacted]` and the key never appears; a 24-char tag logs truncated as `[abcdefghijklmnopqrst...`.
- **Angle-bracket alternative:** `test_bracketed_non_speech_tags_in_reply_text_are_ignored` now includes `<laughs> Okay.` and `<soft music> Hello.`; both pass while the 5 existing bracket cases still pass.
- `tests/test_asr_gemini.py`: 70 passed (`/tmp/gemlog-green.txt`); targeted suite (Gemini + provider + spend + failure + settings + Dockerfile): 173 passed (`/tmp/gemlog-targeted.txt`); `ruff check asr_gemini.py tests/test_asr_gemini.py`: `All checks passed!`; full suite: 6684 collected, exit 0 (`/tmp/gemlog-full-suite.txt`); gate: `procoder gate: 4 clean, 0 unformatted, 0 unchecked, 0 out of scope, 46 hygiene finding(s) (0 blocking)`, exit 0 (`/tmp/gemlog-gate.txt`).

### Escalations

None.

### Result (reviewer 2471d82 fix round)

- **[S1] Redact tags before truncating them.** `_log_chunk` now calls `self._redact(tag)` before `_short_tag`, and still redacts the complete line. A 23- or 24-character key inside brackets is fully replaced with `[redacted]` before the 24-character tag cap; the new parametrised test `test_a_long_key_inside_a_tag_is_redacted_before_truncation` failed on the previous code at both lengths (`marker[:20]` leaked, `/tmp/gemlog2-red.txt`) and passes now.
- **[S2] Log refused chunks before raising.** `_parse_response` accepts a `log_chunk` callback and emits the chunk line with the timed-word count, ignored tags and all numeric `usageMetadata` fields before raising on a missing-word mismatch, a loop/`MAX_TOKENS` refusal, or no candidates; `GeminiProvider._parse_and_log` logs a fallback line with 0 timed words and no tags if parsing fails before emitting, so every chunk produces exactly one line. The new `test_a_refused_truncated_reply_still_logs_tags_usage_and_timed_words` and `test_a_refused_missing_word_reply_still_logs_tags_usage_and_timed_words` failed on the previous code with empty output and pass now, including `timed words=2`, `[laughs]`, `promptTokenCount=15000`, `candidatesTokenCount=262144` on the missing-word refusal.
- **Verification:** test-first commit `2368fde` (4 failed cases, `/tmp/gemlog2-red.txt`); implementation commit `c3725a8`; `tests/test_asr_gemini.py` 74 passed (`/tmp/gemlog2-green.txt`); targeted suite 177 passed (`/tmp/gemlog2-targeted.txt`); `ruff check asr_gemini.py tests/test_asr_gemini.py` `All checks passed!`; full suite 6688 collected, exit 0 (`/tmp/gemlog2-full-suite.txt`); gate: `procoder gate: 4 clean, 0 unformatted, 0 unchecked, 0 out of scope, 49 hygiene finding(s) (0 blocking)`, exit 0 (`/tmp/gemlog2-gate.txt`).
- **Escalations:** none.

## Review

2471d82 reviewer @ code-reviewer: REJECT, verdict file reviews/20261224-asr-gemini-skip-logging/reviewer-2471d82.json
criteria 1/2 met; not met: 1 (Normal parsed chunks log timed words, nested numeric usageMetadata (incl. candidatesTokenCount), and ignored tags. However, _short_tag truncates before self._redact (leaking a 20-char prefix of a 23- or 24-char key inside brackets: S1), and chunks rejected inside _parse_response (MAX_TOKENS, truncation, word-check mismatch) never emit the chunk log line (S2).)

1. [S1] `asr_gemini.py:606` — should-fix: _log_chunk calls _short_tag(tag) (line 606, limit 24) before self._redact(message) (line 608). Because _TAG_BODY matches up to 24 chars inside brackets (total tag length up to 26), a 23- or 24-char key inside brackets is sliced to tag[:21]+'...' before _redact runs, defeating full-string replacement. Verified by probe: both 23- and 24-char dummy keys printed their first 20 characters verbatim ('ignored tags: [MARKER_KEY_23_CHAR_L...'). The existing test only used a 14-char key (total tag len 16 <= 24), so it missed the boundary. Redact each tag before calling _short_tag, and test a 23- or 24-char dummy marker.
2. [S2] `asr_gemini.py:626` — should-fix: _log_chunk runs after _parse_response(document, offset) (line 625-626). When _parse_response raises on MAX_TOKENS/truncation or on a _word_fingerprint mismatch, no 'Gemini chunk at ...' line is printed at all (verified by probe: both MAX_TOKENS and missing-word refusal printed zero chunk log lines). Those are the exact failure modes a supervised live run needs usageMetadata and ignored tags for. Emit the chunk usage/tag log before raising inside _parse_response (or catch/log in transcribe() before re-raising).
3. [I1] `` — info: Checks: git-ro HEAD equals 2471d825427d0d395c443f16627aa1863aff109b; criteria_sha256 matches be774180...; git-ro status clean; test-first commit 4878b97 verified test-only (tests/test_asr_gemini.py +86); diff touches only Owns files (asr_gemini.py, tests/test_asr_gemini.py, changelog.d/asr-gemini-skip-logging.md, task file). tests/test_asr_gemini.py passed (70 passed). _usage_numbers safely skips bools and recurses dicts/lists. No live API calls made and no key read.

06fbd42 reviewer @ code-reviewer: PASS, verdict file reviews/20261224-asr-gemini-skip-logging/reviewer-06fbd42.json
criteria 2/2 met
1. [I1] `` — info: Checks: git-ro HEAD equals 06fbd422edd308d14c6b7a8056848bef0ced749d; criteria_sha256 matches be774180...; git-ro status clean; test-first commit 2368fde verified test-only (tests/test_asr_gemini.py +68). Confirmed all 4 new cases fail against 2471d82:asr_gemini.py (23/24-char key prefix leaked; MAX_TOKENS and missing-word refusals logged nothing) and pass on 06fbd42 (including no-candidates logging). tests/test_asr_gemini.py passed (74 passed). No live API calls made and no key read.

06fbd42 reviewer @ code-reviewer: PASS, verdict file reviews/20261224-asr-gemini-skip-logging/reviewer-06fbd42.json
criteria 2/2 met
1. [I1] `` — info: Checks: git-ro HEAD equals 06fbd422edd308d14c6b7a8056848bef0ced749d; criteria_sha256 matches be774180...; git-ro status clean; test-first commit 2368fde verified test-only (tests/test_asr_gemini.py +68). Confirmed all 4 new cases fail against 2471d82:asr_gemini.py (23/24-char key prefix leaked; MAX_TOKENS and missing-word refusals logged nothing) and pass on 06fbd42 (including no-candidates logging). tests/test_asr_gemini.py passed (74 passed). No live API calls made and no key read.
