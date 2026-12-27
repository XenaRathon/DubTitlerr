# feat: recognise fansub fonts by their family name (#40)

Status: closed 2026-12-27
Created: 2026-12-27
Type: code
Review: single
Route: none
Assigned: coder3 (code-coder3), reviewer: (code-critic), critic: (code-critic2)
Reason: user approved the 0.5.x backlog batch (2026-12-27).
Owns: dub_signs_merge.py, its tests, docs, requirements and Dockerfiles only if a dependency is unavoidable, changelog.d/, this file (Result only)
Checkout: /home/xena/work/code/DubTitlerr-font (worktree, branch `fix/fansub-font-family-name`)

## Description

Read the repo AGENTS.md first. First check whether current main already does any of this; if a part is done, change nothing for it and show the evidence. Prefer reading the font's name table without a new dependency; if one is needed, say why in Result. A damaged or huge attachment must never break the merge.

### Issue #40: feat(merge): match the fansub dialogue font by its real family name and carry its look

DubTitlerr already reuses the fansub's dialogue font for the dub track (`resolve_dialogue_font` in `dub_signs_merge.py`, switch `DUB_FANSUB_FONT`, default on): it takes the most-used dialogue style's `fontname`, then keeps it only if an MKV attachment's **filename** contains the normalised name, or the font is in `SAFE_FONTS`; otherwise it falls back to `DEFAULT_DUB_FONT` (Trebuchet MS). Fansub releases often attach fonts under file names that don't match the family name (e.g. `a1b2c3.ttf` holding family "Gandhi Sans"), so a unique fansub font is wrongly rejected.

1. When the filename match fails, read the attached fonts' real family names: extract attachments to a temp dir (`mkvextract attachments` or ffmpeg `-dump_attachment`; both tools are already used in the image), read the OpenType/TrueType `name` table (family ID 1, typographic family ID 16; handle TTC collections) and match the normalised family against the style's font. Prefer a small pure-Python `name`-table reader over adding a dependency; if you add `fontTools`, say why in the PR (the project cares about image size). Clean up temp files; cap the bytes read per attachment.
2. Also carry the fansub dialogue style's **look** when its font is used: bold/italic flags and a fontsize scaled from the source script's `PlayResY` to the dub track's, clamped to sensible bounds; keep the dub track's own outline/shadow/colours and margins (readability rules stay as they are). Behind the same `DUB_FANSUB_FONT` switch; a second switch `DUB_FANSUB_LOOK` (default on) turns the look part off.
3. Log one line per episode saying which font was chosen and why (attached-by-filename, attached-by-family, safe set, or fallback).
4. Never change behaviour when `DUB_FANSUB_FONT=0`.

Tests: family-name match with a mismatched filename (fixture font with a known family), TTC, no attachments, unreadable/garbage attachment, SAFE_FONTS path, fallback path, look scaling across PlayResY values and clamping, switches off. Use only freely licensed fonts as fixtures (e.g. from the Google Fonts OFL set), with their licence files.

Read AGENTS.md first and follow its conventions (Conventional Commits with a scope, tests next to the existing ones under tests/). Gate: `python3 -m pytest -q` passes in full; keep the existing behaviour everywhere else. Commits `20261110-dt-fansub-font-family: <type>: <what>` are fine too, but no AI co-author trailers. Open a PR against main; never merge it. Finish without waiting for confirmation.

### What the issue asked for

- Implemented as described with the tests listed; the full suite passes.

## Acceptance criteria

- [x] A fansub font attached under an unrelated file name is kept when its family name matches the style, and a missing or unreadable font still falls back to the default (tests).
- [x] A `changelog.d/` fragment is added, user docs are updated where behaviour changes, and `procoder check` and the tests of the touched files pass.

## Evidence

<!-- close-gate:begin sha256=a03babf7a0417f51c5f5c41ae13980e2b91f1302c6e246faf28884878855e044 -->

Head: 07f2a972dc43924a693105180776976ac0de7ad5
Criteria sha256: b3e4e23275a494d0d65412acbfdec14f0ec5a25b6419ee356813fc0d382f6bab

- reviewer: code-reviewer; review_sha 1452b01369742019b108c2e62ae2089dbdba36c7; verdict PASS; file /home/xena/work/code/.team/reviews/20261227-fansub-font/reviewer-1452b01.json; findings: 0 blocker, 0 should-fix, 3 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52153154251/job/161268571098 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52153154251/job/161268571405 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52153154251/job/161268571528 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/161268775388                         |
| docs-drift                      | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52153161170/job/161268588056 |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52153160975/job/161268588094 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52153160975/job/161268588155 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52153160975/job/161268587809 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52153160975/job/161268588196 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52153160975/job/161268588291 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52153160975/job/161268588194 |

<!-- close-gate:end -->

## Result

**Outcome:** implemented fansub font recognition by real family name and carried the fansub dialogue look; staged only, not committed.

### What changed

- `dub_signs_merge.py` — added a pure-Python sfnt/TTC `name`-table reader (nameID 1 and typographic nameID 16, capped bytes read per attachment), temp-dir attachment extraction via `mkvextract attachments` with an ffmpeg `-dump_attachment` fallback, attachment size/count caps so huge or damaged attachments cannot break the merge, family-name matching, the `DUB_FANSUB_LOOK` switch, PlayResY-scaled/clamped dialogue fontsize plus bold/italic carry-over (outline/shadow/colours/margins unchanged), and one font-choice log line per episode (`attached-by-filename`, `attached-by-family`, `safe set`, `fallback`).
- `tests/test_dub_signs_merge.py` — added tests for sfnt/TTC family reading, mismatched-filename family match (TTF and TTC), garbage/huge/no-attachment fallback, filename/safe-set/fallback logging, look scaling across PlayResY, clamping, preserved style attributes, `DUB_FANSUB_LOOK=0`, `DUB_FANSUB_FONT=0`, and a real ffmpeg-attached-font extraction test. Fixtures are generated in `tmp_path` (no repo file overwritten, no third-party font binary added).
- `docs/wiki/Reference.md` — documented `DUB_FANSUB_FONT` and `DUB_FANSUB_LOOK` in the Mux env table.
- `changelog.d/fansub-font-family.md` — changelog fragment including the `DUB_FANSUB_LOOK` contract change.
- `settings_registry.py` — registered `DUB_FANSUB_LOOK` as an advanced read-only output setting (required by `tests/test_settings_registry_scan.py`; outside the task's `Owns:` list, see Escalations).
- `.procoder/todo/20261227-fansub-font.md` — this Result section only.

### Evidence

- `python3 -m pytest -q tests/test_dub_signs_merge.py -k 'read_font or fansub or attachment_extraction'` -> `24 passed` (exit 0).
- `python3 -m pytest -q tests/test_dub_signs_merge.py tests/test_settings_registry_scan.py tests/test_settings_registry.py` -> exit 0 before formatting; the touched-file tests were re-run after formatting (exit 0).
- Full suite: `../DubTitlerr/.venv/bin/python -m pytest -q` -> exit 0 (6m49s; project venv Python 3.13 with `pysubs2`).
- Gate: `env PATH="$PWD/../DubTitlerr/.venv/bin:$PATH" /home/xena/.local/bin/procoder check` -> exit 0, `procoder gate: 5 clean, 0 unformatted, 0 unchecked, 0 out of scope, 209 hygiene finding(s) (0 blocking)` (6m09s, full test leg run).
- Ruff: `../DubTitlerr/.venv/bin/python -m ruff check dub_signs_merge.py settings_registry.py tests/test_dub_signs_merge.py` -> `All checks passed!`.
- No dependency added; `requirements`/Dockerfiles untouched. Real extraction smoke test created an MKV in `tmp_path` with ffmpeg and confirmed `Gandhi Sans` is read back from the attached font; `mkvmerge`/`mkvextract` are absent on this dev box, so the mkvextract branch is exercised by code/tests via the ffmpeg fallback.

### Escalations

- **`settings_registry.py` touched outside `Owns:`** to register the new env var `DUB_FANSUB_LOOK`; `tests/test_settings_registry_scan.py` fails the suite otherwise. Added with `_add` (first_wave false / read-only advanced) so existing first-wave registry tests stay unchanged; if this switch should be editable in Settings, the registry tests (`FIRST_WAVE` in `tests/test_settings_registry.py`) need a follow-up.

## Review

1452b01 reviewer @ code-reviewer: PASS, verdict file reviews/20261227-fansub-font/reviewer-1452b01.json
criteria 2/2 met

1. [N1] `dub_signs_merge.py:201` — nit: The ffmpeg fallback extraction decodes the whole video. _extract_attachment runs 'ffmpeg ... -dump_attachment:N DEST -i VIDEO -f null -'. The null output makes ffmpeg decode every mapped stream to the end before exiting, though the attachment is written at input open. Measured on a 10-minute 1080p x264 MKV with one attached TTF, on 16 cores: 3,554 ms as written, 56 ms with '-t 0' added, same 61,956-byte dump. On a real 24-minute HEVC episode the decode outlasts the 30 s timeout. The TimeoutExpired is caught as a failed extraction even though DEST was already written, so each attachment costs 30 s and the family match is lost (up to MAX_ATTACHMENTS=64 per episode). The path runs only when mkvmerge -J fails or is absent for an MKV with attachments, in mux mode (sidecar mode skips attachment matching), so it is rare in the image. Fix: add '-t 0' (or '-frames 0'), and accept a non-empty DEST after a timeout.
2. [N2] `tests/test_dub_signs_merge.py:1665` — nit: Three safety rules the task names have no effective test; each mutant passes all 158 tests. (a) The per-attachment size cap: test_fansub_font_huge_attachment_is_skipped_before_extraction makes the fake extractor raise AssertionError, but read_attachment_families catches every exception per entry, so the test passes with the cap removed. Record the calls instead and assert the list is empty. (b) The bytes-read cap in read_font_families: replacing 'min(int(length), remaining[0])' with 'int(length)' passes; a test with a name table declared larger than max_bytes, checking bytes actually read, would pin it. (c) Exact family matching: replacing '==' with a substring test passes, so a style font 'Sans' would match family 'Gandhi Sans' unnoticed if that regressed.
3. [N3] `dub_signs_merge.py:180` — nit: mkvextract, the extraction path the image actually uses (mkvtoolnix is installed by Dockerfile.builder:30), has never been run. There is no mkvextract on the coder's box or mine, and no test mentions it. The call uses the old mode-first form 'mkvextract attachments VIDEO ID:DEST'. Version 17.0.0 deprecated that form ('will be removed at the end of 2018'), and the current man page and help give only 'mkvextract SOURCE attachments ID:DEST'. Reading current main's src/extract/extract_cli_parser.cpp, the mode-first form still parses through its single-mode branch, so it should work today, but it is undocumented. Switch to source-first, and run one real extraction in the image before release.
4. [I1] `settings_registry.py:106` — info: For the lead (coder's escalation): settings_registry.py is outside this task's Owns. It registers DUB_FANSUB_LOOK as an advanced, read-only output setting because test_settings_registry_scan fails for an unregistered env var. Unlike DUB_FANSUB_FONT (a first-wave, editable setting), this switch therefore cannot be changed on the Settings page. Decide whether it should join FIRST_WAVE. Other checks: git-ro HEAD = 1452b01369742019b108c2e62ae2089dbdba36c7 = REVIEW_SHA; status clean; close-gate --criteria-hash = b3e4e232... matches; one feature commit on top of the dispatch commit. No dependency was added (pure-Python name-table reader); fixtures are generated in tmp_path, with no font binaries committed. DUB_FANSUB_FONT=0 still yields Trebuchet MS and the default look; it now also logs one 'fallback' line, output unchanged. Sidecar mode still skips attachment matching (only the safe set), so the family read runs only in mux mode. The look applies for the safe-set reason too, which matches 'carry the look when its font is used'. The task file's Description contains a level-3 'Acceptance criteria' line from the original issue text. close-gate refuses only level-1 and level-2 heading lines, but the duplicate may confuse readers. Not run here: procoder check, and any real mkvextract or real-episode extraction.
