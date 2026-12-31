# docs: compose.yaml and settings help for stage switches and fansub font (#339)

Status: closed 2026-12-31
Created: 2026-12-31
Type: code
Assigned: coder (dubtitlerr-writer), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: compose.yaml, the settings help text, README.md, docs/, changelog.d/, .procoder/todo/
Review: single
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-339, branch docs/settings-help. Issue #339: compose.yaml and the settings help miss details of the stage switches and fansub font. Read the issue with: the copy in /home/xena/work/dubtitlerr/.team/notes/open-issues-20261231.md. First check each point is still true in the code, then fix what is. No behaviour change. No push.

## Acceptance criteria

- [x] Every point of #339 that is still true is fixed, and each already-fixed point is named with its proof.
- [x] `procoder check` has no blocking finding and the settings tests pass.

## Evidence

<!-- close-gate:begin sha256=8bc5557bb0fdb3f199cb3fd59dcfa50bcadeb4555cf903ef2eeaf7006339b210 -->

Head: eaca077918e3cbf4f7638b0a622acd2eea92291f
Criteria sha256: 2b00d8212e026f89cac4361068f9b71d77782bc51ab925b04f818ba46c139115

- reviewer: dubtitlerr-reviewer; review_sha 4a3745dbb7774f59a73c73cff61946916acf132c; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261231-compose-settings-help/reviewer-4a3745d.json; findings: 0 blocker, 0 should-fix, 0 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53016430583/job/164158651739 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53016430583/job/164158652116 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53016430583/job/164158652133 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/164158938927                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53016433084/job/164158655120 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53016433084/job/164158654747 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53016433084/job/164158655236 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53016433084/job/164158655343 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53016433084/job/164158655231 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/53016433084/job/164158655101 |

<!-- close-gate:end -->

## Result

Three of the four points of #339 are fixed. The fourth, the 0.5.3 CHANGELOG line, needs the lead: `CHANGELOG.md` is outside `Owns:`. All four were still true at `ae2930f9`; none had been fixed already. No behaviour change. Not pushed. Reader: a self-hosting user editing `compose.yaml` or reading Settings.

1. **No `compose.yaml` lines for `VERIFY`, `REPAIR`, `DUB_FANSUB_LOOK`** (verified: none in the `environment:` block at `ae2930f9`). Added three commented lines. `VERIFY` and `REPAIR` sit in their own "stage switches" block, because `REPAIR: "0"` stops delivery and the "optional flags" header calls `"0"` the old behaviour.
2. **`DUB_FANSUB_FONT` help said "merged signs"** (`settings_registry.py:108`). The font goes on the `Dubtitles` dialogue style (`dub_signs_merge.py`, `_resolve_dialogue_font_choice` and `base.styles["Dubtitles"]`). New help says so, with the limit: common fonts, plus fonts attached to the video in mux mode, otherwise Trebuchet MS.
3. **`compose.yaml:28` example `DUBTITLERR_TAG=v0.4.7`.** Now `vX.Y.Z` from the Releases page, so it cannot go stale.
4. **The 0.5.3 CHANGELOG says `DUB_FANSUB_LOOK` can be set in Settings** (`CHANGELOG.md:198`). It is registered with `_add`, and its registry entry has `editable: False`. The correction is in `changelog.d/settings-help.md`.

**For the lead:** edit `CHANGELOG.md:198` if the old entry should be corrected in place. Suggested text:

> - **To set `VERIFY` or `REPAIR`**, use Settings, or add the line to the `environment:` block of `compose.yaml`. `DUB_FANSUB_LOOK` can only be set in `compose.yaml`. A line in `.env` alone does not reach the container.

Also outside `Owns:`: `skills/dubtitlerr-documentation/references/canonical-facts.md:12` still says the Quickstart pins `v0.4.7`.

Checks:

- Parsed `compose.yaml` is identical before and after. With the three new lines uncommented, each reads as `"1"` under `services.dubtitlerr.environment`.
- A value saved in Settings overrides the compose line: `review_settings_write.py`, `export_assignments` exports stored values over the container environment.
- Settings tests with the compose and retired-admin tests: 291 passed.
- Full suite, `python -m pytest -n auto`: 9529 passed, 2 skipped.
- documentation-writer and humanize passes: re-read the added lines after the first commit and reworded two `compose.yaml` comments. The 9529-test run came before that comment-only edit; the parsed comparison, the uncomment check and the settings tests were repeated after it.
- `procoder check --paths-from` on the four changed files: 4 clean, 0 unformatted, 0 blocking (info findings only: four in files or lines this task did not change, plus two commit subjects over 72 characters).

## Review

4a3745d reviewer @ dubtitlerr-reviewer: PASS, verdict file reviews/20261231-compose-settings-help/reviewer-4a3745d.json
criteria 2/2 met

1. [I1] `CHANGELOG.md:198` — info: Point 4 of #339 (CHANGELOG.md:198 wrongly saying DUB_FANSUB_LOOK is editable in Settings) is not fixed in CHANGELOG.md itself because CHANGELOG.md is outside Owns:. The coder supplied the corrected fragment and the exact suggested line for the lead to apply, so this passes review for the writer's scope, but the lead should apply the suggested edit to CHANGELOG.md:198 before closing or consider point 4 handled only in changelog.d.
