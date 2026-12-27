# feat: recognise fansub fonts by their family name (#40)

Status: open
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

### Acceptance criteria

- [ ] Implemented as described with the tests listed; the full suite passes.

## Acceptance criteria

- [ ] A fansub font attached under an unrelated file name is kept when its family name matches the style, and a missing or unreadable font still falls back to the default (tests).
- [ ] A `changelog.d/` fragment is added, user docs are updated where behaviour changes, and `procoder check` and the tests of the touched files pass.

## Evidence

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
