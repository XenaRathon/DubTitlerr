# docs: README order, release notes as pointers, CONTRIBUTING.md, wiki roadmap matches README

Status: closed 2026-12-17
Created: 2026-12-17
Type: code
Review: single
Assigned: coder (pi); documentation-writer and humanize passes by the writer seat afterwards
Reason: the external docs review (2026-12-17, medium-term items) found the README puts opt-in material before the install path, release notes are hand-copied into five places, there is no human contributor door, and the README and wiki disagree on what is next. Maintainer: go ahead; "the readme is the correct up-next" (2026-12-17).
Owns: README.md, docs/wiki/Home.md, CONTRIBUTING.md (new), CHANGELOG.md ([Unreleased], one line), .procoder/todo/20261217-docs-readme-structure.md (Result only)
Checkout: a worktree of this repo, branch `docs/readme-structure`, from origin/main e4346ad

## Description

Structure only: move and trim, do not add product claims. Every sentence you keep or write must already be true in the code and docs at this commit.

1. **README order:** The problem → How it works → Features → Quickstart → Requirements → Documentation → **Opt-in and experimental setups** (the current "ASR backend" and "Remote ffmpeg over SSH" sections under one heading, as two subsections, content unchanged) → Upgrading from 0.3.0 → What's new → Status → Roadmap → Reporting problems → License → A note on how this was built. Fix every in-repo link to the moved anchors (grep README, docs/, CHANGELOG [Unreleased] only; links pinned to a release tag stay as they are).
2. **Release notes as pointers:** the README "What's new in 0.4.3" becomes at most three short bullets (user-facing changes only; developer tooling is not listed) plus a link to the CHANGELOG section; wiki Home's "What's new" becomes a two-line summary plus the same link. The CHANGELOG stays the full record. Do not touch the site.
3. **Wiki Home roadmap matches the README:** the README's "Next up" (Scryer compatibility, a state database after 0.4.0, a download-first community as 1.0) is correct. Reorder wiki Home's Roadmap so those three come first in that order; add a Scryer item if there is none, described only with what the README and the matching GitHub issue say (find it; cite it), and keep every other existing item after them unchanged.
4. **CONTRIBUTING.md (new, about 20-30 lines, for humans):** how to report a bug or request a feature (the issue forms), the easiest first contribution (a glossary fix for a show you watch, in the DubTitlerr-glossaries repository), how to find a first task (the `good first issue` and `documentation` labels, if they exist: check), and for code changes a pointer to docs/AGENT-GUIDE.md for setup, tests, commit style and the PR checklist (do not copy its content). Link it from README's Reporting problems or Documentation section. No mention of Jules.
5. CHANGELOG [Unreleased]: one docs line.

Gate: procoder check and the full test suite (.venv/bin first on PATH, single -q; the repo-hygiene tests read README and the wiki). Commit with no AI trailer; don't push. The writer seat then runs documentation-writer and humanize on the changed pages before review.

## Acceptance criteria

- [x] README follows the given order with the two opt-in sections merged under one heading and content unchanged, every in-repo link to a moved anchor updated, and its What's new is at most three user-facing bullets plus the CHANGELOG link.
- [x] Wiki Home's What's new is a two-line summary plus the CHANGELOG link, and its Roadmap starts with the README's three next-up items in order (Scryer described only from the README and its issue), other items unchanged.
- [x] CONTRIBUTING.md exists, covers issue forms, a glossary fix as first contribution, first-task labels that exist, and points to AGENT-GUIDE for code; README links it; documentation-writer then humanize ran on README, wiki Home and CONTRIBUTING (per page in Result); procoder check and the full suite pass; diff --stat lists only Owns files.

## Evidence

<!-- close-gate:begin sha256=86536b308d1c7994cecde83d6662b0df7f9f6e9fadeaf9b489eb25d669273758 -->

Head: 6753717636dae320dfb83f3b93324b8dbbf50a65
Criteria sha256: 5c1767e1d440aa5a99680a4ca31569517df9fec107060e7579042f7fce7c5f2d

- reviewer: code-reviewer; review_sha 0aae95e222f810a2a558635ddcbc8a9090ddeec7; verdict PASS; file /home/xena/work/code/.team/reviews/20261217-docs-readme-structure/reviewer-0aae95e.json; findings: 0 blocker, 0 should-fix, 0 nit, 2 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50121828229/job/154545724711 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50121828229/job/154545725348 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50121828229/job/154545725399 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/154546190680                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50121827770/job/154545712897 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50121827770/job/154545713753 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50121827770/job/154545713637 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50121827770/job/154545713470 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50121827770/job/154545713790 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50121827770/job/154545713681 |

<!-- close-gate:end -->

## Result

Round 2 (fixes for the reviewer's REJECT of 47c4920). Work is on branch `docs/readme-structure`; HEAD is the commit that contains this file (its sha is in the writer's report and `git log -1`), no AI trailer, not pushed.

### What changed (whole task, against origin/main e4346ad)

- `README.md`: sections in the required order, with ASR backend and Remote ffmpeg over SSH as `###` subsections under `## Opt-in and experimental setups` (bodies unchanged). What's new has two user-facing bullets plus the changelog link. A Contributing row in the Documentation table links `CONTRIBUTING.md`.
- `docs/wiki/Home.md`: What's new is a two-sentence summary plus the same changelog link. The Roadmap starts with Scryer compatibility, a state database after 0.4.0, and a download-first community as 1.0; every other item, including "Arr API and poster library view", is byte-identical to e4346ad. The Scryer item reads "planned beside the Arr API work; today only the Sonarr and Radarr webhooks exist.", wording already on main, with no link.
- `CONTRIBUTING.md` (new): issue forms, a glossary fix in `DubTitlerr-glossaries`, the `good first issue` and `documentation` labels, and a pointer to `docs/AGENT-GUIDE.md` for setup, tests, conventions and the PR checklist. Commit style points to `AGENTS.md` (Conventional Commits). No mention of Jules.
- `CHANGELOG.md`: one `[Unreleased]` docs line.

### Evidence

- Arr API item: `git diff e4346ad -- docs/wiki/Home.md` shows the Arr API line unchanged (only the new Scryer line is added at the top of the roadmap).
- Scryer wording: every word of the new line comes from the removed sentence on main ("Scryer compatibility is planned beside it; today only the Sonarr and Radarr webhooks exist."). No XenaRathon/DubTitlerr issue mentions Scryer, so no issue is cited, and no third-party fork link is in the three pages.
- CONTRIBUTING pointers: `docs/AGENT-GUIDE.md` has section 2 "Set up and run", section 4 "Contribute" with the pytest/ruff commands, the conventions list and "PR checklist:"; it has no commit-style text. Commit style is at `AGENTS.md:9` (Conventional Commits), so CONTRIBUTING now says so.
- README anchors `#asr-backend` and `#remote-ffmpeg-over-ssh` resolve to the `###` subsections; `CHANGELOG.md#043---2026-12-17` exists.
- Labels: `good first issue` and `documentation` exist on XenaRathon/DubTitlerr (GitHub labels API, round 1).
- Full suite: `PATH="$PWD/.venv/bin:$PATH" python -m pytest -q; echo EXIT=$?` printed progress dots to `[100%]` and `EXIT=0`. This repo's pytest config prints no "N passed" summary line under `-q`, so the last line is `...............   [100%]` followed by `EXIT=0`.
- Gate: `procoder check` printed `procoder gate: 2 clean, 0 unformatted, 0 unchecked, 0 out of scope, 3 hygiene finding(s) (0 blocking)` and exited 0. The three infos are the old commit-subject length and two unrelated CI/Dockerfile notes.
- Scope: `git diff --stat e4346ad` lists only `CHANGELOG.md`, `CONTRIBUTING.md`, `README.md`, `docs/wiki/Home.md` and this task file.

### Writer passes

Skills loaded with the Skill tool: documentation-writer, then humanize (docs profile). Reader: people who install, run or contribute to DubTitlerr. The coder (no Skill tool) did not run them.

- `README.md`: documentation-writer, no change (order and anchors hold; install path sits before the opt-in appendix). humanize, no change (no flagged words, dashes or stacked patterns in the changed parts).
- `docs/wiki/Home.md`: documentation-writer, no change in round 2 beyond the roadmap restore above. humanize, no change.
- `CONTRIBUTING.md`: documentation-writer changed the bare `https://dubtitlerr.com` into `[docs site](https://dubtitlerr.com)`. humanize, no change.

### Escalations

- The older Home.md roadmap item "Porting from the SaxxyToo fork" (#117) names a third-party fork's handle. It is on main already and outside this task, so it is untouched; the boss or user decides whether to reword it.

### Review verdicts

- 47c49209228360aefa927cf1126459655e1b5dcb reviewer @ code-reviewer: REJECT
- 0aae95e222f810a2a558635ddcbc8a9090ddeec7 reviewer @ code-reviewer: PASS
- 0206d2679d95f17d32fd5cd463de543b70a59c81 reviewer @ code-reviewer: PASS
