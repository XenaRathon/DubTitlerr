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

## Result

