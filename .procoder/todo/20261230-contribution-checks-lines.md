# feat(contribute): checks for lines-and-timings contributions

Status: open
Created: 2026-12-30
Type: code
Assigned: coder (dubtitlerr-coder5), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: contribution_checks.py, tests/test_contribution_checks.py, Dockerfile.builder, docs/AGENT-GUIDE.md (file map row), changelog.d/
Review: full
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-b224b, branch feat/contribution-checks-lines. It continues .procoder/todo/20261229-contribution-checks.md (GitHub #224), whose whole-file design was replaced by a user decision on 2026-12-30: a contribution carries ONLY spoken lines and their timings; the publisher builds the subtitle file itself. Contributors send no files, styling or signs/songs.

First merge origin/main (it conflicts). Then rework: the input is a structured list of (start, end, text); validate and refuse with a reason (schema, unknown fields, types, ordering, overlaps, limits, control, bidi and markup characters in text, empty or oversized input); render the subtitle from it with the project's own writer; an unreviewed contribution never replaces a human-reviewed entry; a replacement can be rolled back from git history. Delete the whole-file parsing paths this makes dead. See issue #224 and .team/research/checked-lines-format.md for the review record.

## Acceptance criteria

- [ ] Only lines and timings are accepted; anything else is refused with a reason; hostile text cannot add styling, extra cards or hidden characters to the rendered file (tested).
- [ ] An unreviewed contribution never replaces a human-reviewed entry, and `procoder check` has no blocking finding.

## Evidence

## Result

`contribution_checks.py` now takes only spoken lines and their timings, and builds the subtitle itself. It is committed on `feat/contribution-checks-lines` and not pushed: `17c11d99` merges `origin/main`, `a3346549` is the rework and `b75c57c5` closes a review-guard hole. Nothing calls it yet. Acceptance boxes are left for close.

### What changed

- `contribution_checks.py`: rewritten around `lines: [{start_ms, end_ms, text}]`. The whole-file parsing paths are deleted.
- `tests/test_contribution_checks.py`: rewritten for the new input, 134 cases, invented text only.
- `Dockerfile.builder`: merge conflict resolved; main's new files and `contribution_checks.py` are both copied.
- `docs/AGENT-GUIDE.md`: file map row.
- `changelog.d/contribution-checks.md`: new.

### How it behaves

- **Refused, never cleaned:** unknown fields; braces, angle brackets, backslashes and HTML entities; line breaks, control, text-direction, zero-width and other invisible characters (emoji variation selectors included); empty text; links, email addresses and local paths. Each rendered file is read back and must hold exactly the lines sent.
- **Limits:** 10,000 lines, 1,000 characters a line, 128 KiB of text, 20 ms minimum per line. The longest published line is 890 characters and the longest episode about 46k.
- **Timing:** order, no overlap, past-end by at most 0.5 s, 90% coverage, 6 lines a minute.
- **Output:** a new episode gets a `.srt` only. A correction keeps the published formats. In a published `.ass` only the spoken events are replaced, as a text edit, so signs, styles and headers stay as written and an unchanged line keeps its own event.
- **Which events are speech:** the `Dubtitles` style, else the only style a dialogue-only file uses (663 published `.ass` files are like this). Anything else is refused as `unsupported_published`; no published episode hit this.
- **Human review:** a reviewed episode is never replaced; a checked line cannot be changed, moved, removed or covered; a `partially_reviewed` entry whose record names no checked line is refused. Unchecked lines may change, and the status stays `partially_reviewed`.
- **Rollback:** an accepted replacement names the content hash, record hash and files it replaces.

### Evidence, per criterion

1. **Only lines and timings; hostile text refused:** `test_a_line_that_is_not_start_end_and_text_is_refused`, `test_hostile_text_is_refused_not_cleaned`, `test_text_a_reader_takes_for_a_timing_line_is_refused`, `test_random_text_never_adds_a_card_or_changes_a_word`.
2. **Human review kept, no blocking finding:** the `human review is never replaced` tests. `procoder check --paths-from` over the changed files: 0 blocking, 53 hygiene findings (missing test docstrings, and `_check` over the complexity guide).

- **Tests:** written first and seen failing. Full suite with 8 workers: 8823 passed, 2 skipped. `ruff check` and `ruff format --check`: clean.
- **Published corpus** (`XenaRathon/DubTitlerr-subtitles` at `3e916bd`, 1,811 episodes, lines taken from the published files):

  | Run                             | Accepted | Refused by rule                                                                                                                       |
  | ------------------------------- | -------- | ------------------------------------------------------------------------------------------------------------------------------------- |
  | As a new contribution           | 1,793    | `low_coverage` 10, `too_few_cards` 5, `bad_episode_key` 4, `link_or_email` 2, `no_dialogue` 1, unreadable 1                           |
  | One line reworded, against live | 1,792    | the same, and `published_unverifiable` 1 (One Pace S35E50 is `partially_reviewed` with no record). Every accepted one changed one row |

### Escalations

**Decisions for the lead**

- **The published `.srt` and `.ass` often differ.** In 1,383 of 1,811 episodes the `.srt` has wording the `.ass` lacks (25,668 lines). A correction is built from the sent lines and the record from the `.ass`, so today a one-line fix also rewrites every differing `.srt` line, lines only in the `.srt` are dropped, and sending the `.ass` lines to repair a stale `.srt` is refused as `unchanged`. #223 must give contributors the `.ass` lines where an `.ass` exists.
- **Published `.ass` headers are kept**, including the Aegisub lines with paths from the source authors that are already public.
- **No correction is possible** for: the 2 episodes with a link in the dialogue, the 4 whose title cannot form a record path, and `Life With an Ordinary Guy` S01E04, whose `.ass` the exporter's reader cannot autodetect (`check_failed`; the limit is in `tools/export_subtitles._published_cards`, outside `Owns:`).
- **A long line can fill the screen.** 1,000 visible characters are allowed, and stacked combining marks are not limited.

**Outside `Owns:`**

- `.procoder/todo/20261229-contribution-checks.md` still describes the replaced whole-file design.

**For #223 and the publisher:** `published=None` must mean verified absent, and keys must be looked up ignoring case and Unicode form.
