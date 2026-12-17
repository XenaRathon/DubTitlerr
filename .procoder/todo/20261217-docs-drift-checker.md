# feat(docs): adopt a docs drift checker (scripts/check_docs_drift.py) and the dubtitlerr-documentation skill (#160)

Status: open
Created: 2026-12-17
Type: code
Review: single
Assigned: coder2 (pi) for the script and tests; writer seat for the skill text (writing-for-agents pass)
Reason: issue #160; the evaluation in /home/xena/work/code/.team/research/docs-drift-eval.md picked Fo's package as the base (only one with real catches and no false positives on main, a fixture, JSON output). Maintainer approved starting it, 2026-12-17.
Owns: scripts/check_docs_drift.py (new), tests/test_check_docs_drift.py (new), tests/fixtures/docs_drift/ (new), skills/dubtitlerr-documentation/ (new: SKILL.md, references/canonical-facts.md, references/release-checklist.md), docs/AGENT-GUIDE.md (one line pointing at the checker), CHANGELOG.md ([Unreleased], one line), .procoder/todo/20261217-docs-drift-checker.md (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-drift, branch `feat/docs-drift-checker`, from origin/main 5492ddd

## Description

Base: Fo's package at /home/xena/scratch-dubtitlerr-ab/docs-review-packages/fo/ (downloaded, untrusted: read every file before copying; run only with `python3 -I`). Read the evaluation report first; it lists what to take, add and drop.

1. **Script** scripts/check_docs_drift.py from Fo's, stdlib only, Python 3.10-compatible, read-only, same CLI (--app, --site, --version, --subtitles, --wiki, --strict, --json; exit 1 on hard findings, or on warnings with --strict). Changes from the evaluation:
   - stale-mux-framing: replace the single exact phrase with Muse's broader unqualified-mux patterns (writes the result back into the file, muxes the result into, muxed into the file/library/episode, embeds the result/track into the file/video), allowed when OUTPUT_MODE=mux or an opt-in qualifier is within a few lines (use a whole-word "opt-in"/"opt in" match, not the substring "opt"). Cover AGENTS.md, the per-editor copies procoder generates, skills/**/SKILL.md, README, docs/, .env.example.
   - Add Gemini's exact pyproject.toml `version = "X.Y.Z"` check.
   - New rules: bug-template version examples (.github/ISSUE_TEMPLATE/*.yml) must not name a concrete version older than --version (a generic vX.Y.x is fine); the site whats-new page names the release.
   - upgrade-tellings: downgrade to warn (it is sunset-dated) and say so in the message.
   - experimental-labeled: the README heading moved (now "## Opt-in and experimental setups" with "### ASR backend"); match the current structure.
   - No MERGE_ROOTS rule (a known false positive).
2. **Tests** with fixtures: one clean fixture and one dirty case per rule, including the two new ones; the checker must report no hard findings on the current repo at origin/main with --version 0.4.3 against the site at /home/xena/work/code/dubtitlerr.com (run it, paste output; any finding must be judged real or fixed in the rule).
3. **Skill** skills/dubtitlerr-documentation/: Fo's SKILL.md and references, corrected per the evaluation (KEEP_LANGS wording: original-language audio and signs/songs are kept too; glossaries "license undecided" claim removed unless verified; per-editor copies in the release checklist; the README/site quickstart source direction: README is the source copied to the site). The writer seat runs the writing-for-agents skill on these files after you; leave them factual and complete.
4. One AGENT-GUIDE line pointing at the checker and how to run it; one CHANGELOG line. No CI workflow change (that is the maintainer's to push; describe the suggested workflow step in Result).

Gate: full suite (`PATH="$PWD/.venv/bin:$PATH" python -m pytest -q; echo EXIT=$?`) and procoder check. Commit with no AI trailer; don't push. Leave the Evidence section empty.

## Acceptance criteria

- [ ] scripts/check_docs_drift.py implements the base rules plus the listed changes, stdlib only and read-only, with a test per rule (clean and dirty) that fails without the rule, and reports no hard findings on origin/main (output pasted).
- [ ] skills/dubtitlerr-documentation/ holds the corrected SKILL.md and references, and the writing-for-agents skill ran on them (writer seat, per file in Result); AGENT-GUIDE and CHANGELOG each gain one line; no workflow file changed.
- [ ] Full suite and procoder check pass; diff --stat lists only Owns files.

## Evidence

## Result

