# fix(asr): bracketed speech cannot be hidden from Gemini's word check

Status: open
Created: 2026-12-24
Type: code
Review: full
Route: none
Issue: #250
Assigned: coder2 (code-coder2)
Reason: silent loss of speech in a paid, hosted transcription.
Owns: asr_gemini.py, tests/, changelog.d/, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-tags, branch `fix/gemini-bracketed-speech`
User decision (2026-12-23): fix rounds after rejections are pre-approved.

## Description

Read `~/work/code/.team/roles/coder.md`, `AGENTS.md`, `/home/xena/.agents/skills/test-driven-development/SKILL.md`, issue #250 with its comments, and `/home/xena/work/code/.team/reviews/20261224-asr-gemini-skip-logging/critic-fdcf5bb.json`. A supervised live run (one episode) logged no tags at all.

Ignore only an explicit list of non-speech tags (for example music, laughter, applause; choose from what transcribers emit and keep it short); any other bracketed text must be present in words[] or the chunk is refused like any other missing word. Cover the angle-bracket form the same way. Also fix the critic's two nits: the chunk log must never raise or change the outcome of a billed chunk, and the no-candidates log line and final redaction need tests.

Test first. Gate: module tests, full suite once, `git diff --name-only origin/main | PATH=<venv>:$PATH procoder check --paths-from -` (venv /home/xena/work/code/DubTitlerr/.venv). One `## Result` heading, leave the evidence section empty, Conventional Commits, no AI trailers, don't push. Then `touch /home/xena/work/code/.team/notes/gemini-tags.done`.

## Acceptance criteria

- [ ] Only listed non-speech tags are ignored; other bracketed speech missing from words[] is refused.
- [ ] A failure inside the chunk log never changes a chunk's outcome.

## Evidence

## Result

Outcome: Gemini's word check now ignores only a short explicit list of non-speech tags; any other bracketed or angle-bracketed text must be present in `words[]` or the chunk is refused like any other missing word. A failure inside the chunk diagnostic log can no longer raise or change a billed chunk's outcome. The no-candidates log line and final key redaction are covered by tests.

### What changed

- `asr_gemini.py`: added `NON_SPEECH_TAGS` (music/laughter/applause/sighs/coughs/gasps/groans/crosstalk/static/inaudible/clears throat/door/footsteps/phone/beep/silence and common variants, with `♪`/`♫` decoration and case/whitespace folding), `_is_non_speech_tag` and `_tag_body`; `_ignored_tags` now returns only listed tags and `_word_fingerprint` strips only listed tags, leaving all other bracketed text in the comparison so it must be present in `words[]` or the chunk is refused. The same rule covers `[...]`, `(...)`, `{...}` and `<...>` forms.
- `asr_gemini.py` `_log_chunk`: diagnostic logging is fully guarded; print failures (`UnicodeError`/`OSError`/`ValueError`) fall back to an ASCII backslash-escaped line, and any unexpected exception is swallowed so logging never raises or changes a billed chunk's outcome.
- `tests/test_asr_gemini.py`: new tests for unlisted bracketed speech refused when missing from `words[]` (all four bracket forms and mixed listed/unlisted), unlisted bracketed speech accepted when present in `words[]`, listed tags ignored case/space-insensitively (including `[♪ música ♪]`), chunk-log failures (`UnicodeEncodeError`/`OSError`/`RuntimeError`) never changing a good chunk's outcome or a refused chunk's reason, the no-candidates chunk log line, and final key redaction in usage field names. The two older log truncation/redaction tests now call `_log_chunk` directly because arbitrary bracketed tags are intentionally no longer ignored as speech.
- `changelog.d/gemini-bracketed-speech.md`: Fixed fragment.

### Evidence

- TDD RED: `tests/test_asr_gemini.py` new cases failed before the fix: all unlisted bracketed speech cases were accepted instead of refused or refused instead of accepted when present in `words[]`, and all three chunk-log failure cases plus the refused-chunk reason case failed (`Gemini request failed after an earlier billed chunk (...)` instead of the chunk result/reason).
- Test-first commit: `f4fed50` (`test(asr): cover bracketed speech refusal and chunk log safety`).
- Fix commit: `ce8eaad` (`fix(asr): refuse unlisted bracketed speech and guard Gemini chunk logging`).
- Module tests: `PATH="$HOME/work/code/DubTitlerr/.venv/bin:$PATH" python -m pytest -q tests/test_asr_gemini.py` -> exit 0 (all passed).
- Full Python suite: `PATH="$HOME/work/code/DubTitlerr/.venv/bin:$PATH" python -m pytest -q` -> exit 0 (`/tmp/gemini-tags-full.log`, 0 failures/errors).
- Gate: `git diff --name-only origin/main | PATH="$HOME/work/code/DubTitlerr/.venv/bin:$PATH" procoder check --paths-from -` -> exit 0, `procoder gate: 4 clean, 0 unformatted, 0 unchecked, 0 out of scope, 57 hygiene finding(s) (0 blocking)` (`/tmp/gemini-tags-gate2.txt`).
- Escalation: issue #250 with its comments could not be read from this seat: `~/work/.team/bin/with-secret GH_TOKEN=GITHUB_PAT -- gh issue view 250 --comments` returned `HTTP 403 permission denied` for `secret/data/vars/GITHUB_PAT`. Implementation follows the task brief and critic verdict; the lead/user can supply the issue comments if they add any constraint.
