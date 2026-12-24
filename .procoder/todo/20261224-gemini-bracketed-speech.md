# fix(asr): bracketed speech cannot be hidden from Gemini's word check

Status: closed 2026-12-24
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

- [x] Only listed non-speech tags are ignored; other bracketed speech missing from words[] is refused.
- [x] A failure inside the chunk log never changes a chunk's outcome.

## Evidence

<!-- close-gate:begin sha256=bc4d7206fbe939dec3d5319ae0d764b7e05328fddcd275fd9ad8657e86c07455 -->

Head: c539df72fa61530f90b4e97dae5cbeca4fe28540
Criteria sha256: d45eb2bdf2e51e6baef6dab10867918b50b7ba1fc87b0334040038d2e290face

- reviewer: code-reviewer; review_sha bd0a8578834c80c80578526468a3aefebab3993e; verdict PASS; file /home/xena/work/code/.team/reviews/20261224-gemini-bracketed-speech/reviewer-bd0a857.json; findings: 0 blocker, 0 should-fix, 0 nit, 2 info
- critic: critic; review_sha bd0a8578834c80c80578526468a3aefebab3993e; verdict PASS; file /home/xena/work/code/.team/reviews/20261224-gemini-bracketed-speech/critic-bd0a857.json; findings: 0 blocker, 0 should-fix, 2 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51630615159/job/159588719280 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51630615159/job/159588718863 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51630615159/job/159588719319 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/159589031025                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51630620173/job/159588727460 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51630620173/job/159588727980 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51630620173/job/159588727792 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51630620173/job/159588728205 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51630620173/job/159588727973 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51630620173/job/159588727809 |

<!-- close-gate:end -->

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

## Review

bd0a857 reviewer @ code-reviewer: PASS, verdict file reviews/20261224-gemini-bracketed-speech/reviewer-bd0a857.json
criteria 2/2 met

1. [I1] `asr_gemini.py:347` — info: NON_SPEECH_TAGS is intentionally short and covers common non-speech tags (music/musica/música/soft music/background music/upbeat music/music playing, laughter/laughs/chuckle/snickers, applause/cheering, sighs, coughs, gasps, groans, breathing, crosstalk, static, inaudible, unintelligible, clears throat, door sounds, footsteps, phone ringing, beep, silence, noise) plus note-only tags. Probes confirmed [music.], [laughs!], [sfx], [screaming] and [grunts] are currently not ignored; acceptable given the supervised live episode logged no tags and the list can grow if live logs show real non-speech misses.
2. [I2] `asr_gemini.py:1` — info: Checks: git-ro HEAD equals bd0a8578834c80c80578526468a3aefebab3993e; criteria_sha256 matches d45eb2bd...; git-ro status clean; test-first commit f4fed50 verified test-only (tests/test_asr_gemini.py +140). pytest tests/test_asr_gemini.py passed 98/98 (1.45s). Verified against origin/main:asr_gemini.py: 17 failed, 7 passed, 74 deselected (the 7 passes are the 5 listed_non_speech_tags cases already ignored on origin/main plus the 2 previously unpinned log tests for critic fdcf5bb N2). Note: coder could not read issue #250 comments (HTTP 403 for GITHUB_PAT).

bd0a857 reviewer @ code-reviewer: PASS, verdict file reviews/20261224-gemini-bracketed-speech/reviewer-bd0a857.json
criteria 2/2 met

1. [I1] `asr_gemini.py:347` — info: NON_SPEECH_TAGS is intentionally short and covers common non-speech tags (music/musica/música/soft music/background music/upbeat music/music playing, laughter/laughs/chuckle/snickers, applause/cheering, sighs, coughs, gasps, groans, breathing, crosstalk, static, inaudible, unintelligible, clears throat, door sounds, footsteps, phone ringing, beep, silence, noise) plus note-only tags. Probes confirmed [music.], [laughs!], [sfx], [screaming] and [grunts] are currently not ignored; acceptable given the supervised live episode logged no tags and the list can grow if live logs show real non-speech misses.
2. [I2] `asr_gemini.py:1` — info: Checks: git-ro HEAD equals bd0a8578834c80c80578526468a3aefebab3993e; criteria_sha256 matches d45eb2bd...; git-ro status clean; test-first commit f4fed50 verified test-only (tests/test_asr_gemini.py +140). pytest tests/test_asr_gemini.py passed 98/98 (1.45s). Verified against origin/main:asr_gemini.py: 17 failed, 7 passed, 74 deselected (the 7 passes are the 5 listed_non_speech_tags cases already ignored on origin/main plus the 2 previously unpinned log tests for critic fdcf5bb N2). Note: coder could not read issue #250 comments (HTTP 403 for GITHUB_PAT).

bd0a857 critic @ critic: PASS, verdict file reviews/20261224-gemini-bracketed-speech/critic-bd0a857.json
criteria 2/2 met
prior findings: critic-606c386/N1 fixed, critic-fdcf5bb/N1 fixed, critic-fdcf5bb/N2 fixed, reviewer-bd0a857/I1 confirmed, reviewer-bd0a857/I2 confirmed

1. [N1] `asr_gemini.py:490` — nit: Ordinary non-speech tags not on the list are refused, and the refusal does not say which tag caused it. Refused in probes: [laughing], [screams], [screaming], [grunts], [panting], [crying], [sobbing], [sniffles], [dramatic music], [indistinct chatter], [explosion], [gunshot], [thunder], [whispering], [humming], [speaking Japanese], [foreign language], [music continues], [birds chirping], [laughs nervously], [sighs heavily], [music ends], [clapping]. Dubbed anime is heavy on screams, grunts and panting. If Gemini emits such tags without matching words, the episode goes to the failure setting and is billed again on every sweep until the list grows; the spend ledger records this and the monthly limit caps it. The one supervised run logged no tags, so whether Gemini emits them is still unknown. The error is the generic 'Gemini reply text has words missing from the timed words', and the chunk log lists only ignored tags, so an operator cannot see which bracketed text to add. Cheap fix: put the first unmatched bracketed span (shortened to TAG_LOG_LIMIT and redacted) in the refusal reason or the chunk log line. Optionally add the common dub tags above.
2. [N2] `asr_gemini.py:401` — nit: Two branches are untested. Removing the music-notes-only rule (body made only of ♪/♫ is non-speech) passes all 98 tests, though without it '[♪♪] Okay' would be refused. Removing the ASCII backslashreplace fallback in _log_chunk also passes; the outer guard still protects the outcome, but the line would no longer be logged when stdout cannot encode it.
3. [I1] `` — info: Checks: git-ro HEAD = bd0a8578834c80c80578526468a3aefebab3993e; criteria hash matches. The checkout shows an uncommitted task-file change that is not mine; left alone. No live API call; dummy key; probes in mktemp -d copies; nothing deleted. A listed tag can still hide speech only when the speech itself is one of the listed phrases, such as a character literally saying 'music' in brackets; that is accepted by design. Full suite on a git-archive copy: 6821 passed, 1 skipped, 2 warnings in 362.08s.
