# fix(asr): log what Gemini's word check ignores, and token counts

Status: closed 2026-12-24
Created: 2026-12-24
Type: code
Review: full
Route: none
Story: #250 (part: logging and the angle-bracket test, before the live run)
Assigned: coder (code-coder)
Reason: a supervised live run must show what was skipped and how tokens are counted.
Owns: asr_gemini.py, tests/, changelog.d/, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-gemlog, branch `fix/gemini-skip-logging`

## Description

Read `~/work/code/.team/roles/coder.md`, `AGENTS.md`, `/home/xena/.agents/skills/test-driven-development/SKILL.md`. Log each ignored bracketed tag (the tag text, truncated, never the key) and, per chunk, the usage counts (candidatesTokenCount and the other usageMetadata numbers) next to the number of timed words. Test the angle-bracket alternative (or remove it). Test first, gate as usual (venv /home/xena/work/code/DubTitlerr/.venv), one `## Result` heading, Conventional Commits, don't push, then `touch /home/xena/work/code/.team/notes/gemini-skip-log.done`.

## Acceptance criteria

- [x] A run logs every ignored tag and each chunk's token counts with its timed word count.
- [x] The angle-bracket alternative has a test or is removed.

## Evidence

<!-- close-gate:begin sha256=8295eb05dbd2df5923989645a4f7ddf914c08bdf8c0a2e51fdc54b46aeed0985 -->

Head: 5ac9274c2820b3b4f18efe4ff07b0666e04f2c51
Criteria sha256: be774180db74602b0c6fe84c234e9d5440c9b69e73e0262b5ef0ea73dd91fc7f

- reviewer: code-reviewer; review_sha 06fbd422edd308d14c6b7a8056848bef0ced749d; verdict PASS; file /home/xena/work/code/.team/reviews/20261224-asr-gemini-skip-logging/reviewer-06fbd42.json; findings: 0 blocker, 0 should-fix, 0 nit, 1 info
- critic: critic; review_sha fdcf5bbb90e1e88d593e97c601d0464ac4bb79ea; verdict PASS; file /home/xena/work/code/.team/reviews/20261224-asr-gemini-skip-logging/critic-fdcf5bb.json; findings: 0 blocker, 0 should-fix, 2 nit, 2 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51602337273/job/159493926745 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51602337273/job/159493926884 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51602337273/job/159493926362 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/159494269397                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51602337161/job/159494056380 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51602337161/job/159494057006 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51602337161/job/159494056969 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51602337161/job/159494056885 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51602337161/job/159494057003 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51602337161/job/159494056774 |

<!-- close-gate:end -->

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

06fbd42 reviewer @ code-reviewer: PASS, verdict file reviews/20261224-asr-gemini-skip-logging/reviewer-06fbd42.json
criteria 2/2 met

1. [I1] `` — info: Checks: git-ro HEAD equals 06fbd422edd308d14c6b7a8056848bef0ced749d; criteria_sha256 matches be774180...; git-ro status clean; test-first commit 2368fde verified test-only (tests/test_asr_gemini.py +68). Confirmed all 4 new cases fail against 2471d82:asr_gemini.py (23/24-char key prefix leaked; MAX_TOKENS and missing-word refusals logged nothing) and pass on 06fbd42 (including no-candidates logging). tests/test_asr_gemini.py passed (74 passed). No live API calls made and no key read.

fdcf5bb critic @ critic: PASS, verdict file reviews/20261224-asr-gemini-skip-logging/critic-fdcf5bb.json
criteria 2/2 met
prior findings: reviewer-2471d82/S1 fixed, reviewer-2471d82/S2 fixed, reviewer-2471d82/I1 confirmed, reviewer-06fbd42/I1 confirmed

1. [N1] `asr_gemini.py:623` — nit: The chunk log can raise and change behaviour. _log_chunk's print is not guarded, so an encode error inside it turns a good, billed chunk into a failure. A refused chunk's reason changes too. Probes through GeminiProvider.run(). A lone surrogate in a tag ('[\ud800] Okay.') on a normal UTF-8 pipe gives 'Gemini request failed after an earlier billed chunk (UnicodeEncodeError)'. A '[♪ música ♪]' tag with stdout forced to ASCII (PYTHONIOENCODING=ascii, or LANG=C with locale coercion and UTF-8 mode turned off) fails the same way. With LANG unset (the container default) Python switches to UTF-8 and the music tag logs fine. generate.py already logs file names that can be non-ASCII (for example generate.py:564), so a non-ASCII stdout would break elsewhere first, and a lone surrogate needs a malformed Google reply. Still, the brief asks that logging cannot raise. Wrapping the print in try/except (OSError, UnicodeError, ValueError), or printing an ascii()/backslashreplace form, would make that hold.
2. [N2] `tests/test_asr_gemini.py:1` — nit: The no-candidates chunk log has no test. Removing both the emit in _parse_response's finish-reason except and the fallback log in _parse_and_log passes all 74 gemini tests. The reviewer checked it by probe only. The final self._redact(message) in _log_chunk is also unpinned (removing it passes), but it is redundant: tags are already redacted before shortening, and the other fields are numbers and field names.
3. [I1] `asr_gemini.py:621` — info: Key leak checks. Dummy keys of 20, 23, 24, 25, 26 and 39 characters, placed as a tag, inside a looped reply and inside a word-mismatch reply: no 6-character or longer fragment of the key reached any log line or error. Redaction now runs before shortening (truncate-then-redact fails 2 tests, so reviewer 2471d82 S1 is fixed). A key of 25 or more characters cannot sit wholly inside a tag (tag body is 1-24 characters), so a tag can hold only a fragment. Redaction matches the full key, so a fragment that the reply itself contains is printed: a 24-character prefix of a 39-character key inside a tag logged 20 characters, and a key fragment used as a usageMetadata field name logged 30. That needs Google's transcript or usage object to contain the key, which travels only in the request header and is never in the audio. The HTTP error path still redacts before cutting at 300 characters (key at offset 290: no fragment).
4. [I2] `` — info: Checks: git-ro HEAD = fdcf5bbb90e1e88d593e97c601d0464ac4bb79ea; criteria hash matches; no live API call, dummy keys only; probes in mktemp -d copies. Transcript text in the log is limited to each tag, shortened to 24 characters (TAG_LOG_LIMIT 2000 fails a test); usage is numbers only. The existing loop message (up to 80 characters of the looped line) is unchanged. Killed mutants (gemini tests): truncate before redact (2), no word-mismatch log (1), no unfinished log (1), tag log limit 2000 (1), angle tags removed (2), timed word count dropped (5), usage numbers dropped (4). Survivors: no-candidates log (N2), final redact (redundant). Reviewer 2471d82 S2 is fixed: refused replies are logged. Full suite on a scratch copy: 6687 passed, 1 skipped, 4 warnings in 341.32s.
