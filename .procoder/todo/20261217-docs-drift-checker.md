# feat(docs): adopt a docs drift checker (scripts/check_docs_drift.py) and the dubtitlerr-documentation skill (#160)

Status: closed 2026-12-17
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

- [x] scripts/check_docs_drift.py implements the base rules plus the listed changes, stdlib only and read-only, with a test per rule (clean and dirty) that fails without the rule, and reports no hard findings on origin/main (output pasted).
- [x] skills/dubtitlerr-documentation/ holds the corrected SKILL.md and references, and the writing-for-agents skill ran on them (writer seat, per file in Result); AGENT-GUIDE and CHANGELOG each gain one line; no workflow file changed.
- [x] Full suite and procoder check pass; diff --stat lists only Owns files.

## Evidence

<!-- close-gate:begin sha256=6063826a437840a5f1d76d00a930aacee95e0972a33b652f28e976eadb005a32 -->

Head: bb69437e828a5f127f1a1b805686311f4c791629
Criteria sha256: 7b97839380e8711bfdbe5cc81a7a52b3afeab6f6d6d8833a860c849988074045

- reviewer: freebuff; review_sha c8d459e2681f19bdb16f2e177e68111671b5618a; verdict PASS; file /home/xena/work/code/.team/reviews/20261217-docs-drift-checker/reviewer-c8d459e.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50165638369/job/154699981834 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50165638369/job/154699981926 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50165638369/job/154699981246 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/154700409853                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50165644519/job/154699993206 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50165644519/job/154699993299 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50165644519/job/154699992769 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50165644519/job/154699993176 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50165644519/job/154699993417 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50165644519/job/154699993310 |

<!-- close-gate:end -->

## Result

Content commit: 67b00e30eb20b38b72a7c897f56a181f1555a356 (branch `feat/docs-drift-checker`, not pushed). The Evidence section is left empty.

### What changed

- `scripts/check_docs_drift.py` (new) — stdlib-only, read-only, Python 3.10-compatible checker based on Fo's package, same CLI (`--app`, `--site`, `--version`, `--subtitles`, `--wiki`, `--strict`, `--json`; exit 1 on hard findings or on warnings with `--strict`). Rules: `version-pinned` (README/site get-started/homepage pins, CHANGELOG heading, wiki Home tag example, plus the new exact `pyproject.toml` `version = "X.Y.Z"` check), `quickstart-parity`, `stale-mux-framing` (Muse's four broader unqualified-mux patterns, line-window qualifier `OUTPUT_MODE=mux` or whole-word `opt-in`/`opt in`, covering `AGENTS.md`, the 10 per-editor copies `procoder agents` generates, `skills/**/SKILL.md`, README, `docs/**/*.md`, `.env.example`, and site surfaces), `required-landing-content` (Muse's README/site-getting-started/homepage checks), `experimental-labeled` (new README shape `## Opt-in and experimental setups` → `### ASR backend`), `bug-template-version` (new; concrete versions in `.github/ISSUE_TEMPLATE/*.yml` older than `--version` fail, generic `vX.Y.x` is allowed), `site-whats-new-release` (new; site whats-new must name the release), `site-facts-rule`, `env-example-current`, `upgrade-tellings` (all warnings now, messages say sunset-dated), `subtitle-count-drift`, `wiki-subtitles-honesty`. No MERGE_ROOTS rule.
- `tests/test_check_docs_drift.py` (new) — 36 tests: clean fixture has no findings, at least one dirty case per rule, qualifier/window and whole-word `opt-in` cases, CLI exit codes, `--strict`, `--json`, and wrong-version failure. All 36 pass with `.venv`.
- `tests/fixtures/docs_drift/` (new) — clean app/site/subtitles fixture with current README heading structure, all per-editor copies, pyproject version, generic issue-template version, site whats-new naming 0.4.3, and quickstart blocks.
- `skills/dubtitlerr-documentation/` (new) — corrected Fo skill files: `SKILL.md` (README is the source of the quickstart copied to the site; per-editor copies listed and regenerated with `procoder agents`), `references/canonical-facts.md` (`KEEP_LANGS` row corrected: original-language audio and signs/songs/`mul` subtitle tracks are kept too, old Dubtitles tracks replaced; glossary companion row no longer claims a license or CI-gate fact that could not be verified; install-pin source direction explicit), `references/release-checklist.md` (per-editor copies in step 5 and the telling inventory; site whats-new names the release; `procoder agents` regeneration). Factual and complete; **writing-for-agents pass on these three files remains for the writer seat**.
- `docs/AGENT-GUIDE.md` — one line in section 3 pointing at `scripts/check_docs_drift.py` and how to run it.
- `CHANGELOG.md` — one line under `[Unreleased]` → `### Added`.

### Verification

- Full suite: `PATH="$PWD/.venv/bin:$PATH" python -m pytest -q; echo EXIT=$?` → `EXIT=0`.
- `procoder check` → `procoder gate: 27 clean, 0 unformatted, 0 unchecked, 4 out of scope, 52 hygiene finding(s) (0 blocking)` (run before the Result commit; only the Result commit changed after).
- Checker run on current `origin/main` worktree against the site checkout at `--version 0.4.3` (from outside the repo with `python3 -I`), output pasted:

  ```
  OK: no drift found.
  ```

  exit 0; no hard or warn findings to judge.

- `git diff --stat` for the content commit lists only Owns files; the Evidence section is untouched.

### Suggested workflow step (no workflow file changed)

Add a docs-drift job to `.github/workflows/ci.yml` (or a separate `docs-drift.yml`) on `pull_request` paths `README.md`, `CHANGELOG.md`, `AGENTS.md`, `docs/**`, `skills/**`, `.env.example`, `.github/ISSUE_TEMPLATE/**`, `scripts/check_docs_drift.py` and the per-editor rule files: checkout the app, shallow-clone the public site repo (and optionally the subtitles repo) into sibling directories, read the release version from `pyproject.toml`, and run `python3 scripts/check_docs_drift.py --app . --site ../dubtitlerr.com --version "$VER" --subtitles ../DubTitlerr-subtitles`. Run the same command from a scheduled/nightly job against main before a tag; do not use `--strict` until the sunset-dated upgrade-tellings warning is retired.

### Writer passes

Reader: an agent (or maintainer) editing docs or cutting a release. writing-for-agents pass; every fact, command and rule kept.

- `skills/dubtitlerr-documentation/SKILL.md` — description rewritten as a trigger pointer (editing README/CHANGELOG/AGENTS/wiki/site, before every release) carrying the exact checker command; body is now imperative ("You are that someone"), rules tightened, negations turned positive (hand-edit ban -> "the copies are generated output"), surface table and per-editor list unchanged, `procoder format` applied.
- `skills/dubtitlerr-documentation/references/canonical-facts.md` — stamp paragraph reworded (update first, add with source before restating); table and sunset notices untouched.
- `skills/dubtitlerr-documentation/references/release-checklist.md` — intro shortened; steps 5, 7, 8, 10 reworded with completion criteria ("Done when it exits 0 and prints OK", anchors "land on a heading"); inventory table untouched.
- `docs/AGENT-GUIDE.md` — the one new line is already a command plus pointer; unchanged.
- Spot-checked against README: sidecar filenames `.eng.dubtitles.ass`/`.srt`, image Python 3.10 vs source 3.11+. Escalations: none.

### Review verdicts

- 5733a3d1fbd9e8de8f0292498a0b239cf86e8d4b reviewer @ freebuff: PASS
- 2b8882e3983eca0c0d8a473eb71845bb05102921 reviewer @ code-reviewer: REJECT
- c8d459e2681f19bdb16f2e177e68111671b5618a reviewer @ freebuff: PASS
- 9a2c71335954e156f8caa2b99e0b1c8fb7b1173a reviewer @ freebuff: PASS

### Round 2 (reviewer findings F1-F6)

Content commit: 37f8c156eca58fe9102c313545602e07bbc4ae8a.

- **F1 fixed.** `VERSION_START`/`VERSION_END` now allow a sentence-ending period and reject a fourth numeric component, used by both `site-whats-new-release` and `bug-template-version`; tests cover "Release 0.4.3." passing and "Release 0.4.3.1." failing.
- **F2 fixed.** `CONCRETE_VERSION_RE` uses the same boundary; the dirty bug-template test now uses `v0.3.0.` and a four-part `v0.3.0.1` test asserts no finding.
- **F3 fixed.** `--wiki` is passed into `rule_version_pinned`, so it takes effect without `--subtitles`; both `version-pinned` and `wiki-subtitles-honesty` report a missing wiki Home under `--wiki` instead of falling back to `docs/wiki/Home.md`. Tests cover `--wiki` without `--subtitles`, missing Home no-fallback, and the CLI path.
- **F4 fixed.** Result now refers to the Evidence section in words; no literal level-2 heading text remains in Result (the section itself stays empty).
- **F5 fixed.** The `experimental-labeled` word test edits only the ASR paragraph and asserts on the ASR-subsection finding.
- **F6 fixed.** `canonical-facts.md` now carries the `pyproject.toml`/`uv.lock` package-version fact and the `.github/ISSUE_TEMPLATE/*.yml` version-example fact; `SKILL.md` surfaces and the release checklist name both surfaces.
- **Verification.** `tests/test_check_docs_drift.py`: 42 tests pass (`EXIT=0`). Full suite: `PATH="$PWD/.venv/bin:$PATH" python -m pytest -q; echo EXIT=$?` → `EXIT=0`. Real-repo checker run at 0.4.3 against the site checkout: `OK: no drift found.` exit 0. `procoder check` → 0 blocking; the Evidence section is empty.
