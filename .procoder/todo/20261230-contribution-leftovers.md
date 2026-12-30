# fix(contribute): leftover gaps in the contribution checks

Status: open
Created: 2026-12-30
Type: code
Assigned: coder (dubtitlerr-coder5), reviewer: (dubtitlerr-reviewer)
Owns: contribution_checks.py, review_record.py (episode key only), tests/, changelog.d/
Review: single
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-b477, branch fix/contribution-leftovers. GitHub #477 (details in /home/xena/work/dubtitlerr/.team/reviews/20261230-contribution-checks-lines/critic-1790399.json, C6-C8). Stacked on feat/contribution-checks-lines.

## Acceptance criteria

- [ ] Each fix has a test that fails without it.
- [ ] `procoder check` has no blocking finding.

## Evidence

## Result

Done: the three gaps from #477 are closed, in `05ff713a`. Committed on `fix/contribution-leftovers`, not pushed.

### What changed

- `contribution_checks.py`: drawing tags with leading zeros (`\p01`), `\clip` and `\iclip` count as typesetting (C6); the link check folds the ideographic full stops to `.` (C7).
- `review_record.py`: episode keys and record paths refuse private-use characters, line and paragraph separators, and characters that show nothing (C8). The set of the latter moved here as `BLANK_CHARS` and `contribution_checks.py` reuses it.
- `tests/test_contribution_checks.py`, `tests/test_review_record.py`: new cases.
- `changelog.d/episode-key-characters.md`: changelog fragment.

### Evidence

- Criterion 1 (verified): 24 new cases failed before the fix (4 typesetting, 3 link, 8 episode-key, 9 record-path). Two guard tests passed from the start and prove no fix.
- Criterion 2 (verified): `procoder check` on the changed files reports 0 blocking; `pytest` gives 8895 passed, 2 skipped.
- A first `uv run pytest` had 3 failures in untouched tests; with `DubTitlerr/.venv/bin` on PATH the suite passes.
- Effect on published episodes (verified): `record_path` over all 1,811 manifest entries of the subtitles repository's `origin/master` `3e916bd` refuses none for these characters. It refuses 4 (JoJo 2012 Season 00, `#` in the title, no record) under the rule that was already there.

### Effects to know

- An episode whose name holds one of these characters (an emoji variation selector, for example) is published without a checked-lines record. One that already had a record would stop updating; none exists in `3e916bd`.

### Escalations

- `contribution_checks._cards` and `_dialogue_style` still use the old `DIALOGUE_STYLE in subs.styles` rule. The exporter's `_dialogue_events` (branch `fix/export-srt-source`) replaces it there, so these need aligning once both branches merge.
