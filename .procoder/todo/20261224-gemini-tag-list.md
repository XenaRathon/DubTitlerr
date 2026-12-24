# fix(asr): cover common Gemini non-speech tags and name a refused tag

Status: open
Created: 2026-12-24
Type: code
Review: full
Route: none
Issue: follow-up to #250
Assigned: coder4 (code-coder4)
Reason: critic N1/N2 on the bracketed-speech fix; a common dub tag would lose a billed episode and the refusal does not say which tag to add.
Owns: asr_gemini.py, tests/, changelog.d/, this file (Result only)
Checkout: worktree ~/work/code/DubTitlerr-taglist, branch `fix/gemini-tag-list`

## Description

Small follow-up to #250. Add the probe list in `.team/reviews/20261224-gemini-bracketed-speech/critic-bd0a857.json` to `NON_SPEECH_TAGS`, name the offending tag in the refusal (redacted and shortened), and add the two missing tests and tests for the new behaviour. Test first. Commit; do not push. Then `touch ~/work/.team/notes/gemini-taglist.done`.

## Acceptance criteria

- [ ] Common non-speech tags do not refuse a chunk.
- [ ] The refusal names the offending tag, redacted and shortened.
- [ ] The two untested branches have tests.

## Evidence

## Result

### What changed

- `asr_gemini.py` — added the 23 critic probe tags to `NON_SPEECH_TAGS`; added `_unlisted_tag`; the word-check refusal now names the first unlisted bracketed tag, passed through `_redact` before `_short_tag`; `_parse_and_log` supplies the provider's redactor.
- `tests/test_asr_gemini.py` — tests for all 23 common dub non-speech tags, refusal naming (plain, shortened, and redacted before shortening), music-notes-only tags listed as non-speech, and the ASCII `backslashreplace` log fallback.
- `changelog.d/gemini-tag-list.md` — changelog fragment under `### Fixed`.

### Evidence

- **Test first (before the fix):** `PATH="../DubTitlerr/.venv/bin:$PATH" python -m pytest -q --disable-warnings --tb=short tests/test_asr_gemini.py -k 'common_dub_non_speech or refusal_names_the_unlisted or key_inside_a_refused or music_notes_only or ascii_backslashreplace'` -> `27 failed, 4 passed`: all 23 common-tag cases and both refusal-naming cases failed with the generic missing-word refusal; the two redacted-tag cases failed without `[redacted]`; the 3 music-note and ASCII-fallback branch tests passed on the existing branches.
- **Common non-speech tags do not refuse a chunk:** `tests/test_asr_gemini.py::test_common_dub_non_speech_tags_do_not_refuse_a_chunk` is parametrized over every probe tag from `critic-bd0a857.json` and passes; all 23 tags produce a chunk.
- **Refusal names the offending tag, redacted and shortened:** `test_a_refusal_names_the_unlisted_bracketed_tag_shortened` asserts `[I love you]` and the shortened `[abcdefghijklmnopqrst...` appear in the error; `test_a_key_inside_a_refused_tag_is_redacted_before_shortening` asserts 23/24-char keys never appear and `[redacted]` does.
- **The two untested branches have tests:** `test_music_notes_only_tags_are_listed_as_non_speech` asserts `[♪♪]`, `[♪ ♫]` and `(♫)` are non-speech and ignored; `test_chunk_log_uses_ascii_backslashreplace_when_stdout_cannot_encode_it` makes `print` reject non-ASCII and asserts the escaped chunk line is logged.
- **Module tests:** `PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" python -m pytest -q --disable-warnings --tb=short tests/test_asr_gemini.py` -> exit 0 (129 tests collected).
- **Full suite:** `PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" python -m pytest --disable-warnings --tb=no` -> exit 0, `6852 passed, 1 skipped, 1 warning`.
- **Commit:** `5a004fd fix(asr): add common non-speech tags and name refused tag`; no push, no AI trailers.

### Escalations

- None.
