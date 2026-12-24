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
