---
name: dubtitlerr-documentation
description: >-
  Keep DubTitlerr's documentation and website consistent with the released
  DubTitlerr. Use this skill when changing README.md, CHANGELOG.md, AGENTS.md,
  docs/wiki/*, the docs site (dubtitlerr.com), or when preparing a release,
  writing release notes, or checking whether the surfaces have drifted apart.
license: GPL-3.0
metadata:
  category: documentation
  author: XenaRathon
---

# DubTitlerr documentation

DubTitlerr's product facts live on several surfaces that are edited by hand: the
app repo's README, CHANGELOG, AGENTS.md and its generated per-editor copies,
docs/wiki/*, and the dubtitlerr.com repo (homepage + docs pages). They agree
only because someone keeps agreeing them. This skill is that someone's
procedure.

## The rules

1. **Released facts only on public surfaces.** A claim on README, the wiki, or
   dubtitlerr.com must hold for the latest _released_ tag, not for main. Work
   that exists only on main stays off every public surface until it is released.
   This is the site repo's AGENTS.md "facts rule"; it governs all surfaces.
2. **Label experimental work.** Anything opt-in and not the tested default
   (ASR_BACKEND=audiocpp, FFMPEG_SSH) is written as experimental, off by
   default, with what the _default_ does stated. Never present it as the
   pipeline's behavior.
3. **No invented facts.** No user counts, no accuracy figures, no timings, no
   player-support claims, no testimonials. If a number would help, open an
   issue describing what to measure and how.
4. **One claim, one canonical home.** Before you restate a fact on another
   surface, check `references/canonical-facts.md` for the home the fact already
   has. Restate only with a link to the home, or as an exact copy that the
   release checklist keeps in sync (quickstart block, upgrade caution).
5. **Update the canonical facts first.** When a release changes a default, a
   filename, a threshold, or a behavior, edit `references/canonical-facts.md`
   in the same PR, then propagate.

## Where things live

| Surface   | Path                            | Role                                                                                                                                                                                                                                                                                                                                                                                          |
| --------- | ------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| App repo  | `README.md`                     | Pitch, install, quickstart, upgrade notes, what's new; its Quickstart block is the source copied verbatim to the site                                                                                                                                                                                                                                                                         |
| App repo  | `CHANGELOG.md`                  | Full release record (the source of release notes)                                                                                                                                                                                                                                                                                                                                             |
| App repo  | `AGENTS.md` + per-editor copies | Agent-facing notes; `procoder agents` regenerates `.agents/rules/procoder.md`, `.clinerules/procoder.md`, `.cursor/rules/procoder.mdc`, `.github/copilot-instructions.md`, `.kilo/rules/procoder.md`, `.kilocode/rules/procoder.md`, `.kiro/steering/procoder.md`, `.qoder/rules/procoder.md`, `.roo/rules/procoder.md`, `.windsurf/rules/procoder.md` and `skills/procoder/SKILL.md` from it |
| App repo  | `docs/wiki/*.md`                | Mirrors of the live GitHub wiki; edit here, then sync to the wiki                                                                                                                                                                                                                                                                                                                             |
| App repo  | `docs/AGENT-GUIDE.md`           | Agent setup, CI checks, PR checklist, sign-off list                                                                                                                                                                                                                                                                                                                                           |
| Site repo | `src/pages/index.astro`         | Homepage; the `install` const copies the README Quickstart verbatim                                                                                                                                                                                                                                                                                                                           |
| Site repo | `src/content/docs/docs/*.md`    | Getting started, What's new, Configuration, Links; getting-started copies the README Quickstart verbatim                                                                                                                                                                                                                                                                                      |
| Companion | `DubTitlerr-subtitles`          | Published files; every file is unreviewed machine output — say so wherever you mention it                                                                                                                                                                                                                                                                                                     |

## On every change

- If you touch a fact that appears on more than one surface, update every
  surface in the same PR and run `scripts/check_docs_drift.py` (see
  `references/release-checklist.md` for the command).
- The install/quickstart block has one source: `README.md`. It is copied
  verbatim to site getting-started and the homepage `install` const. Change all
  three or none.
- The 0.3.0 upgrade caution exists in four tellings (README full steps, site
  whats-new full steps, site getting-started condensed, wiki Home condensed).
  They must agree; the checker watches them as sunset-dated warnings.
- If `AGENTS.md` changes, regenerate every per-editor copy and
  `skills/procoder/SKILL.md` from it with `procoder agents`; do not hand-edit
  the copies.

## On every release

Follow `references/release-checklist.md` end to end, then run the drift
checker with the new version before the tag is cut. Release tags wait for the
maintainer's approval; the docs work does not.

## Terminology

- **Dubtitle** — the project's word for dub-matching subtitles. Use it.
- **Reference track** — the show's own English subtitle track that repair
  anchors on. Until the surfaces agree on this name, match whatever wording the
  surface already uses and do not introduce a new synonym.
- **Sidecar** — the default delivery: the subtitle beside the video, the video
  untouched. Mux is the opt-in exception and is always described as such.
