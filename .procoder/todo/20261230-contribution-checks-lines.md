# feat(contribute): checks for lines-and-timings contributions

Status: closed 2026-12-30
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

- [x] Only lines and timings are accepted; anything else is refused with a reason; hostile text cannot add styling, extra cards or hidden characters to the rendered file (tested).
- [x] An unreviewed contribution never replaces a human-reviewed entry, and `procoder check` has no blocking finding.

## Evidence

<!-- close-gate:begin sha256=30325499564a5d94072d50f64ec43a3944c4b7d4ff8d79e4583ce59cb5395650 -->

Head: 1790399ef7b06879a5b50286cb7c209e95bb351e
Criteria sha256: fd26d13400feedac849fa8f347ac113ae2270223c1b225b2e7198b878cd8fa9e

- reviewer: dubtitlerr-reviewer; review_sha 1790399ef7b06879a5b50286cb7c209e95bb351e; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261230-contribution-checks-lines/reviewer-1790399.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info
- critic: dubtitlerr-critic; review_sha 1790399ef7b06879a5b50286cb7c209e95bb351e; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261230-contribution-checks-lines/critic-1790399.json; findings: 0 blocker, 0 should-fix, 2 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52802368879/job/163442854395 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52802368879/job/163442854317 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52802368879/job/163442853900 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/163443185801                         |
| docs-drift                      | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52802374584/job/163442866096 |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52802367735/job/163453227504 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52802367735/job/163453226884 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52802367735/job/163453227745 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52802367735/job/163453227456 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52802367735/job/163453227651 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52802367735/job/163453227484 |

<!-- close-gate:end -->

## Result

`contribution_checks.py` now takes only spoken lines and their timings, and builds the subtitle itself. It is committed on `feat/contribution-checks-lines` and not pushed: `17c11d99` merges `origin/main`, `a3346549` is the rework `b75c57c5` closes a review-guard hole, and `7aa7087e` fixes the critic's five findings on `83cb8ab1` (below). Nothing calls it yet. Acceptance boxes are left for close.

### What changed

- `contribution_checks.py`: rewritten around `lines: [{start_ms, end_ms, text}]`. The whole-file parsing paths are deleted.
- `tests/test_contribution_checks.py`: rewritten for the new input, 180 cases, invented text only.
- `Dockerfile.builder`: merge conflict resolved; main's new files and `contribution_checks.py` are both copied.
- `docs/AGENT-GUIDE.md`: file map row.
- `changelog.d/contribution-checks.md`: new.

### How it behaves

- **Refused, never cleaned:** unknown fields; braces, angle brackets, backslashes and HTML entities; line breaks, control, text-direction, zero-width and other invisible characters (emoji variation selectors included); empty text; links, email addresses and local paths. Each rendered file is read back and must hold exactly the lines sent.
- **Limits:** no time past 9:59:59.99 (the latest an `.ass` can hold), 10,000 lines, 1,000 characters a line, 128 KiB of text, 20 ms minimum per line. The longest published line is 890 characters and the longest episode about 46k.
- **Timing:** order, no overlap, past-end by at most 0.5 s, 90% coverage, 6 lines a minute.
- **Output:** a new episode gets a `.srt` only. A correction keeps the published formats. In a published `.ass` only the spoken events are replaced, as a text edit, so signs, styles and headers stay as written and an unchanged line keeps its own event.
- **Which events are speech:** the `Dubtitles` style, else the only style a dialogue-only file uses (663 published `.ass` files are like this). Anything else is refused as `unsupported_published`, as is a drawing or positioned event under the speech style; no published episode hit this. An event with no words stays as written.
- **Human review:** a reviewed episode is never replaced; a checked line cannot be changed, moved, removed or covered; a `partially_reviewed` entry whose record names no checked line is refused. Unchecked lines may change, and the status stays `partially_reviewed`.
- **Rollback:** an accepted replacement names the content hash, record hash and files it replaces.

### Critic findings on `83cb8ab1`

Run against the `83cb8ab1` module, 36 of the 46 new cases fail (4 of them the parity test, only because `_cards` did not exist). The other 10 already passed and are guards: the 8 `.ass` replacement cases, the accented dialogue, and `evil\u0301.com`.

- **C1:** the module now reads cards itself with the format pinned (`_cards`), for the old and new files, and refuses with `render_failed` unless the cards are exactly the lines sent. A parity test holds it to the exporter's selection on ordinary files.
- **C2:** times are limited to pysubs2's `MAX_REPRESENTABLE_TIME`.
- **C3:** typesetting under the speech style is refused; wordless events are kept. A drawing's canonical text is not empty, so skipping empty text alone would not have covered it.
- **C4:** link detection decomposes the text (NFKD) and drops combining marks.
- **C5:** a submission without `base_sha256` is `bad_submission`; `null` is still how a new episode is sent.

### Evidence, per criterion

1. **Only lines and timings; hostile text refused:** `test_a_line_that_is_not_start_end_and_text_is_refused`, `test_hostile_text_is_refused_not_cleaned`, `test_text_a_reader_takes_for_a_timing_line_is_refused`, `test_random_text_never_adds_a_card_or_changes_a_word`.
2. **Human review kept, no blocking finding:** the `human review is never replaced` tests. `PATH=$PWD/.venv/bin:$PATH procoder check --paths-from` over the five changed files: exit 0, 0 blocking, 64 hygiene findings (missing docstrings, `_check` over the complexity guide, two CI/Dockerfile notes). Without `.venv` on `PATH` its Python tests fail, because a publish-script test then runs the system Python, which has no `pysubs2`.

- **Tests:** written first and seen failing. Full suite with 8 workers (`uv run --extra dev pytest -n auto`): 8869 passed, 2 skipped. `ruff check` and `ruff format --check` on the two Python files: clean.
- **Published corpus** (`XenaRathon/DubTitlerr-subtitles` at `3e916bd`, 1,811 episodes, lines taken from the published files):

  | Run                             | Accepted | Refused by rule                                                                                                                       |
  | ------------------------------- | -------- | ------------------------------------------------------------------------------------------------------------------------------------- |
  | As a new contribution           | 1,794    | `low_coverage` 10, `too_few_cards` 5, `bad_episode_key` 4, `link_or_email` 2, `no_dialogue` 1                                         |
  | One line reworded, against live | 1,793    | the same, and `published_unverifiable` 1 (One Pace S35E50 is `partially_reviewed` with no record). Every accepted one changed one row |

### Escalations

**Decisions for the lead**

- **The published `.srt` and `.ass` often differ.** In 1,383 of 1,811 episodes the `.srt` has wording the `.ass` lacks (25,668 lines). A correction is built from the sent lines and the record from the `.ass`, so today a one-line fix also rewrites every differing `.srt` line, lines only in the `.srt` are dropped, and sending the `.ass` lines to repair a stale `.srt` is refused as `unchanged`. #223 must give contributors the `.ass` lines where an `.ass` exists.
- **Published `.ass` headers are kept**, including the Aegisub lines with paths from the source authors that are already public.
- **No correction is possible** for: the 2 episodes with a link in the dialogue, and the 4 whose title cannot form a record path.
- **A long line can fill the screen.** 1,000 visible characters are allowed, and stacked combining marks are not limited.

**Outside `Owns:`**

- `tools/export_subtitles._published_cards` still guesses the format. A published `.srt` with a cue such as `[V4+ Styles]` reads there as no cards or raises, so a later export could record no lines for it; `Life With an Ordinary Guy` S01E04's `.ass` raises today. The fix is to pass `format_="ass"` or `"srt"` by which text it was given; `contribution_checks._cards` could then be replaced by it.

- `.procoder/todo/20261229-contribution-checks.md` still describes the replaced whole-file design.

**For #223 and the publisher:** `published=None` must mean verified absent, and keys must be looked up ignoring case and Unicode form.
