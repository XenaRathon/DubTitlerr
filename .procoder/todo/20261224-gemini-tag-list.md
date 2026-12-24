# fix(asr): cover common Gemini non-speech tags and name a refused tag

Status: closed 2026-12-24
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

- [x] Common non-speech tags do not refuse a chunk.
- [x] The refusal names the offending tag, redacted and shortened.
- [x] The two untested branches have tests.

## Evidence

<!-- close-gate:begin sha256=48afe24d2b0574431760e9013220a30391d47e6071715b02a417b8718924d232 -->

Head: fa7c924516e0b5f78eb34a28d200366c9cf11876
Criteria sha256: d43313ef01a32079c87a589a62fdfa745b473ce94feb26e8ad3f833ff854a7c8

- reviewer: code-reviewer; review_sha 6eedff582a35bf0c0136cd26ed054ba6eae3d4b4; verdict PASS; file /home/xena/work/code/.team/reviews/20261224-gemini-tag-list/reviewer-6eedff5.json; findings: 0 blocker, 0 should-fix, 1 nit, 1 info
- critic: critic; review_sha 6eedff582a35bf0c0136cd26ed054ba6eae3d4b4; verdict PASS; file /home/xena/work/code/.team/reviews/20261224-gemini-tag-list/critic-6eedff5.json; findings: 0 blocker, 0 should-fix, 3 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51638494723/job/159615043911 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51638494723/job/159615043374 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51638494723/job/159615043746 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/159615297463                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51638498906/job/159615050515 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51638498906/job/159615050540 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51638498906/job/159615050520 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51638498906/job/159615050532 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51638498906/job/159615050066 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51638498906/job/159615050567 |

<!-- close-gate:end -->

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

## Review

6eedff5 reviewer @ code-reviewer: PASS, verdict file reviews/20261224-gemini-tag-list/reviewer-6eedff5.json
criteria 3/3 met

1. [N1] `asr_gemini.py:522` — nit: If a reply contains an unlisted bracketed tag that IS present in words[] (e.g. '[Okay] Wait.') alongside a separate missing non-bracketed word ('Wait'), _unlisted_tag still reports '[Okay]' as the offending tag. Harmless diagnostic wording.
2. [I1] `asr_gemini.py:351` — info: Checks: git-ro HEAD equals 6eedff582a35bf0c0136cd26ed054ba6eae3d4b4; criteria_sha256 matches d43313ef...; git-ro status clean. pytest tests/test_asr_gemini.py passed 129/129 (1.63s). Killed mutants: no_music_notes (3 failed), no_ascii_fallback (1 failed), truncate_before_redact (2 failed), origin/main (27 failed). Note: commit 5a004fd combines tests and code rather than a separate test-first commit.

6eedff5 reviewer @ code-reviewer: PASS, verdict file reviews/20261224-gemini-tag-list/reviewer-6eedff5.json
criteria 3/3 met

1. [N1] `asr_gemini.py:522` — nit: If a reply contains an unlisted bracketed tag that IS present in words[] (e.g. '[Okay] Wait.') alongside a separate missing non-bracketed word ('Wait'), _unlisted_tag still reports '[Okay]' as the offending tag. Harmless diagnostic wording.
2. [I1] `asr_gemini.py:351` — info: Checks: git-ro HEAD equals 6eedff582a35bf0c0136cd26ed054ba6eae3d4b4; criteria_sha256 matches d43313ef...; git-ro status clean. pytest tests/test_asr_gemini.py passed 129/129 (1.63s). Killed mutants: no_music_notes (3 failed), no_ascii_fallback (1 failed), truncate_before_redact (2 failed), origin/main (27 failed). Note: commit 5a004fd combines tests and code rather than a separate test-first commit.

6eedff5 critic @ critic: PASS, verdict file reviews/20261224-gemini-tag-list/critic-6eedff5.json
criteria 3/3 met
prior findings: critic-bd0a857/N1 fixed, critic-bd0a857/N2 fixed, reviewer-6eedff5/N1 confirmed, reviewer-6eedff5/I1 confirmed

1. [N1] `asr_gemini.py:412` — nit: Common variants of listed tags are still refused (probe through run()): yelling, shouting, growls, sniffs, whimpers, scoffs, chuckling, gasping, coughing, sighing, music stops, ominous music, tense music, phone rings, knocking, doorbell, sobs, cries, scream, laugh, speaking Spanish, in Japanese, speaks Japanese, groaning, grunting, pants, breathes heavily, siren, no audio, sound effect. Many are verb-form siblings of listed entries (coughs/coughing, sighs/sighing, screams/scream, groans/groaning). The refusal now names the tag, so an operator can add each as it shows up. That is the intended loop, so a nit and not a blocker. A second batch of the -ing and singular forms would save a few refused, rebilled chunks.
2. [N2] `asr_gemini.py:524` — nit: _redact replaces only the whole key value, so a key fragment inside a tag is named verbatim. With a fake 39-char key, '[<first 24 chars>]', '[<first 10>]' and '<<last 20>>' each put a fragment of 6 or more key characters into the refusal message. Not reachable in practice: the key is sent only in the x-goog-api-key header (asr_gemini.py:697) and the model never sees it, so it cannot echo it. If the refusal is ever stored somewhere public, a fragment-aware redaction (any run of 6 or more key characters) would close it.
3. [N3] `asr_gemini.py:436` — nit: The listed-tag skip in _unlisted_tag is untested. If it always returns the first bracketed span, all 129 tests pass. Then '[music] Dont [shoot] him' would be refused naming '[music]', pointing the operator at a tag that is already accepted. A test with a listed tag before the unlisted one would pin it. Related to reviewer-6eedff5/N1 (a present bracketed span named while a plain word is the one missing).
4. [I1] `asr_gemini.py` — info: Speech hidden by a listed tag. '[Explosion] is my move!', '[whispering] Run now' and 'Do not [crying] go' are accepted when the bracketed word is missing from words[]. That is by design for any listed phrase. The new entries 'foreign language' and 'speaking japanese' let untranslated original-language lines go without text, which is the intended result for an English dub. Checks: git-ro HEAD = 6eedff582a35bf0c0136cd26ed054ba6eae3d4b4; criteria hash matches. The checkout has an uncommitted task-file change that is not mine; left alone. No live API call; dummy key; probes in mktemp -d copies; nothing deleted.
