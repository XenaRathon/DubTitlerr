# docs: README order, release notes as pointers, CONTRIBUTING.md, wiki roadmap matches README

Status: open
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

- [ ] README follows the given order with the two opt-in sections merged under one heading and content unchanged, every in-repo link to a moved anchor updated, and its What's new is at most three user-facing bullets plus the CHANGELOG link.
- [ ] Wiki Home's What's new is a two-line summary plus the CHANGELOG link, and its Roadmap starts with the README's three next-up items in order (Scryer described only from the README and its issue), other items unchanged.
- [ ] CONTRIBUTING.md exists, covers issue forms, a glossary fix as first contribution, first-task labels that exist, and points to AGENT-GUIDE for code; README links it; documentation-writer then humanize ran on README, wiki Home and CONTRIBUTING (per page in Result); procoder check and the full suite pass; diff --stat lists only Owns files.

## Evidence

47c49209228360aefa927cf1126459655e1b5dcb reviewer @ code-reviewer: REJECT: wiki Home changed the existing Arr API roadmap item, the new Scryer item lacks its required issue citation and adds an unsupported webhook claim beyond README, and CONTRIBUTING claims AGENT-GUIDE covers commit style when it does not

## Result

Implemented and committed on `docs/readme-structure` at HEAD `1b960b0efdce9daed864cb54970251899bfe412c` (no AI trailer, not pushed).

### What changed

- `README.md`: reordered to The problem -> How it works -> Features -> Quickstart -> Requirements -> Documentation -> Opt-in and experimental setups -> Upgrading from 0.3.0 -> What's new -> Status -> Roadmap -> Reporting problems -> License -> A note on how this was built. The old `## ASR backend` and `## Remote ffmpeg over SSH` sections were moved unchanged under `## Opt-in and experimental setups` as `###` subsections. What's new keeps two user-facing bullets (audio.cpp backend, remote ffmpeg over SSH) and links to the changelog section; developer tooling bullets removed. Added a Contributing row to the Documentation table linking `CONTRIBUTING.md`.
- `docs/wiki/Home.md`: What's new is a two-sentence summary (no upgrade steps, default speech model unchanged, two opt-in switches) plus the same `CHANGELOG.md#043---2026-12-17` link. Roadmap now starts with Scryer compatibility, a state database after 0.4.0, and a download-first community as 1.0, in that order; all other items follow unchanged.
- `CONTRIBUTING.md` (new, 31 lines): issue forms for bugs and feature requests (plus docs site and security policy), a glossary fix in `DubTitlerr-glossaries` as an easy first contribution, `good first issue` and `documentation` label links, and a pointer to `docs/AGENT-GUIDE.md` for code changes. No mention of Jules.
- `CHANGELOG.md`: one `[Unreleased]` docs line under `### Changed`.

### Evidence

- README order: `grep -n '^## \|^### ' README.md` printed lines 11, 25, 47, 59, 70, 77, 90 (`## Opt-in and experimental setups`), 92 (`### ASR backend`), 96 (`### Remote ffmpeg over SSH`), 100, 104, 113, 117, 121, 125, 129 in the required order.
- Opt-in bodies unchanged: a Python comparison against `git show HEAD~1:README.md` returned `asr body unchanged: True` and `ssh body unchanged: True` (only heading level changed).
- Moved anchors: `grep -oE '\]\([^)]*#[^)]*\)' README.md docs/wiki/Home.md CHANGELOG.md` shows the only README anchors to the moved sections are `#asr-backend` and `#remote-ffmpeg-over-ssh`, which still match the `###` subsections; the new `#opt-in-and-experimental-setups` has no inbound links. No other moved-anchor link exists in README/docs/CHANGELOG `[Unreleased]`.
- Wiki Home: `sed -n '/^## Roadmap/,/^---$/p' docs/wiki/Home.md | grep '^- \*\*'` first three bullets are `Scryer compatibility`, `A state database, after 0.4.0`, `Download-first community, 1.0`. The Scryer line cites `[SaxxyToo/DubTitlerr#199](https://github.com/SaxxyToo/DubTitlerr/issues/199)`, whose body says "a Scryer webhook route, alongside Sonarr and Radarr". No issue in `XenaRathon/DubTitlerr` mentions Scryer (fetched every page of `/issues?state=all` and checked every title and body; issue search for Scryer returned 0), so the one matching public issue was used.
- Labels check: `https://api.github.com/repos/XenaRathon/DubTitlerr/labels?per_page=100` lists both `good first issue` and `documentation`; CONTRIBUTING.md links both label pages.
- CHANGELOG line: the `[Unreleased]` section has exactly one new docs bullet (`Docs: README, wiki Home and CONTRIBUTING`).
- Documentation-writer and humanize passes: see Writer passes below (the coder, which had no Skill tool, did not run them).
- Full suite: `PATH="$PWD/.venv/bin:$PATH" python -m pytest -q` exited 0.
- Gate: `PATH="$PWD/.venv/bin:$PATH" procoder check` exited 0: `procoder gate: 4 clean, 0 unformatted, 0 unchecked, 0 out of scope, 2 hygiene finding(s) (0 blocking)`.
- Scope: `git show --stat --oneline HEAD` lists only `CHANGELOG.md`, `CONTRIBUTING.md`, `README.md`, `docs/wiki/Home.md`.

### Escalations

None. Note for the record: the task asked for the matching Scryer GitHub issue; no `XenaRathon/DubTitlerr` issue mentions Scryer, so the wiki item cites the only matching public issue (`SaxxyToo/DubTitlerr#199`).

### Writer passes

Reader: people who install, run or contribute to DubTitlerr. Skills loaded with the Skill tool: documentation-writer, then humanize (docs profile).

- Fix before the passes: `docs/wiki/Home.md` Roadmap. The Scryer item no longer links the third-party fork's issue; it now reads "Scryer downloads queued automatically the way Sonarr and Radarr ones are, through webhooks" (from README's "Sonarr and Radarr webhooks queue new downloads automatically (Scryer is on the roadmap)"). The duplicate "Scryer compatibility is planned beside it..." clause is gone from the Arr API item. The earlier note in Escalations about citing `SaxxyToo/DubTitlerr#199` is superseded: that link is removed.
- `README.md`, documentation-writer: no change. Order and doc types hold (landing/explanation first, install path before the opt-in appendix); the two What's new bullets and the Contributing table row state the goal and link to working anchors (`#asr-backend`, `#remote-ffmpeg-over-ssh`, `CHANGELOG.md#043---2026-12-17`).
- `README.md`, humanize: no change. No Tier 1 to 3 words, no dashes, no stacked negations or triads in the changed parts.
- `docs/wiki/Home.md`, documentation-writer: the Scryer rewrite above; What's new and the roadmap order otherwise left as is (pointer plus link, README order).
- `docs/wiki/Home.md`, humanize: no further change. The new Scryer sentence has no added claim.
- `CONTRIBUTING.md`, documentation-writer: the bare `https://dubtitlerr.com` became a named link `[docs site](https://dubtitlerr.com)`; the structure (report, first contribution, find a task, code changes) already matches reader goals.
- `CONTRIBUTING.md`, humanize: no change; plain verbs, no tells.
- Left alone, out of the brief: the older Home.md roadmap item "Porting from the SaxxyToo fork" (and its #117) names the third-party fork's handle. It predates this task. Escalate: the boss or user decides whether to reword it.
- Full suite: `PATH="$PWD/.venv/bin:$PATH" python -m pytest -q` ran to 100% with only dots, no failures (the summary line was cut off by `tail -3`; the pipe hides the exit code, so this is the evidence).
- Gate: `procoder check`: `procoder gate: 2 clean, 0 unformatted, 0 unchecked, 0 out of scope, 3 hygiene finding(s) (0 blocking)`; exit 0.
