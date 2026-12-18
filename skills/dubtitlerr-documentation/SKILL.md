---
name: dubtitlerr-documentation
description: >-
  Use when editing README.md, CHANGELOG.md, AGENTS.md, docs/wiki/*, or the
  dubtitlerr.com site, and before every release, to keep every public surface
  agreeing with the latest released tag. Check drift with
  `python3 scripts/check_docs_drift.py --app . --site ../dubtitlerr.com --version X.Y.Z`.
license: GPL-3.0
metadata:
  category: documentation
  author: XenaRathon
---

# DubTitlerr documentation

DubTitlerr's product facts live on several hand-edited surfaces: the app
repo's README, CHANGELOG, AGENTS.md (plus its generated per-editor copies) and
docs/wiki/\*, and the dubtitlerr.com repo (homepage and docs pages). They agree
only while someone keeps them agreeing. You are that someone.

## Rules

1. **Released facts only.** A claim on README, the wiki or dubtitlerr.com must
   hold for the latest _released_ tag. Work that exists only on main stays off
   every public surface until release. This is the site repo's AGENTS.md
   "facts rule"; it governs all surfaces.
2. **Label experimental work.** Anything opt-in and not the tested default
   (`ASR_BACKEND=audiocpp`, `FFMPEG_SSH`) reads as experimental and off by
   default, with the _default_ behavior stated beside it.
3. **Invent nothing.** User counts, accuracy figures, timings, player-support
   claims and testimonials need a measurement. If a number would help, open an
   issue describing what to measure and how.
4. **One home per claim.** Look the fact up in `references/canonical-facts.md`
   before restating it. Restate it as a link to its home, or as an exact copy
   the release checklist keeps in sync (quickstart block, upgrade caution).
5. **Canonical facts first.** When a release changes a default, filename,
   threshold or behavior, edit `references/canonical-facts.md` in the same PR,
   then propagate.

## Surfaces

| Surface   | Path                            | Role                                                                                                                                                                                                                                                                                                                                                                                    |
| --------- | ------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| App repo  | `README.md`                     | Pitch, install, quickstart, upgrade notes, what's new. Its Quickstart block is the source the site copies verbatim.                                                                                                                                                                                                                                                                     |
| App repo  | `CHANGELOG.md`                  | Full release record; source of release notes                                                                                                                                                                                                                                                                                                                                            |
| App repo  | `AGENTS.md` + per-editor copies | Agent notes. `procoder agents` regenerates `.agents/rules/procoder.md`, `.clinerules/procoder.md`, `.cursor/rules/procoder.mdc`, `.github/copilot-instructions.md`, `.kilo/rules/procoder.md`, `.kilocode/rules/procoder.md`, `.kiro/steering/procoder.md`, `.qoder/rules/procoder.md`, `.roo/rules/procoder.md`, `.windsurf/rules/procoder.md` and `skills/procoder/SKILL.md` from it. |
| App repo  | `docs/wiki/*.md`                | Mirrors of the live GitHub wiki; edit here, then sync to the wiki                                                                                                                                                                                                                                                                                                                       |
| App repo  | `docs/AGENT-GUIDE.md`           | Agent setup, CI checks, PR checklist, sign-off list                                                                                                                                                                                                                                                                                                                                     |
| App repo  | `pyproject.toml`                | Package version equal to the release tag (checker); `uv.lock` carries it too                                                                                                                                                                                                                                                                                                            |
| App repo  | `.github/ISSUE_TEMPLATE/*.yml`  | Issue forms; version examples stay generic or current, never a concrete version older than the release (checker)                                                                                                                                                                                                                                                                        |
| Site repo | `src/pages/index.astro`         | Homepage; the `install` const copies the README Quickstart verbatim                                                                                                                                                                                                                                                                                                                     |
| Site repo | `src/content/docs/docs/*.md`    | Getting started (copies the README Quickstart verbatim), What's new, Configuration, Links                                                                                                                                                                                                                                                                                               |
| Companion | `DubTitlerr-subtitles`          | Published files; every file is unreviewed machine output, so say so wherever you mention it                                                                                                                                                                                                                                                                                             |

## On every change

- A fact on more than one surface changes on every surface in the same PR.
  Then run the checker (command in `references/release-checklist.md`, step 7).
- The quickstart block has one source, `README.md`, copied verbatim to site
  getting-started and the homepage `install` const. Change all three or none.
- The 0.3.0 upgrade caution has four tellings (README full, site whats-new
  full, site getting-started condensed, wiki Home condensed). Keep them
  agreeing; the checker reports them as sunset-dated warnings.
- After editing `AGENTS.md`, run `procoder agents` to regenerate every
  per-editor copy and `skills/procoder/SKILL.md`; the copies are generated
  output.

## On every release

Work `references/release-checklist.md` end to end, then run the drift checker
with the new version before the tag is cut. Release tags wait for the
maintainer's approval; the docs work does not.

## Terminology

- **Dubtitle**: the project's word for dub-matching subtitles.
- **Reference track**: the show's own English subtitle track that repair
  anchors on. Surfaces do not yet agree on this name; reuse the wording the
  surface you are editing already has, and coin no synonym.
- **Sidecar**: the default delivery, the subtitle beside the untouched video.
  Mux is the opt-in exception; always describe it as such.
