# feat(glossary): possessives match glossary names; name-part fixes the reviewer can overrule (port 6 of #117)

Status: open
Created: 2026-12-14
Type: code
Assigned: coder@cmd-deepseek (code-coder2)
Reason: #117 port order, item 6, from the SaxxyToo fork.
Issue: XenaRathon/DubTitlerr#117
Owns: glossary.py, repair.py (the name-part fix path only), tests/test_glossary.py (additions), tests/test_repair_name_parts.py (new, or additions to the existing repair tests), tests/fixtures/ (one new possessives fixture), CHANGELOG.md (one [Unreleased] line), .procoder/todo/20261214-possessive-name-fixes.md (Result only)
Checkout: /home/xena/work/code/DubTitlerr-possessive, branch `feat/possessive-name-fixes`, from origin/main 1336100

## Description

**Source:** the fork's commits `64b318b` (token hard_fixes match possessives: `glossary.py` +29, fixture `frieren_s01e27_possessives.ass`, `test_glossary.py` +134), `d42b50a` (fork #66) and `58ff2bb` (name-part review fixes, `test_repair_name_parts.py` +81). Fetch with `git fetch --no-tags https://github.com/SaxxyToo/DubTitlerr main`; never create or keep a tag. Freebuff's map is in `/home/xena/work/code/DubTitlerr-saxxy-research/.procoder/todo/20261214-fork-port-map.md`, item 2.

Today ours only strips possessives and evidence. Reimplement on our main; don't copy their layout:
1. **Possessives match:** a glossary hard fix for `Frieren` also fixes the ASR form in `Frieren's`, `Frierens'` and `Frieren’s` (curly apostrophe), keeping the suffix exactly as written. No match inside a longer word.
2. **Name-part fixes:** when a fix touches part of a multi-word name, the review UI or decision can overrule it, as in the fork. Fit our existing review and decision model; read how `repair.py` and the review server record decisions today, and cite file:line.
3. **Tests:** port the fork's cases (with the possessives fixture, under our fixtures layout), plus our own:
   - curly and straight apostrophes;
   - a plural possessive;
   - no false match inside a longer word;
   - an overrule that sticks across a re-run.
4. **Credit:** commit trailer `Co-authored-by: SaxxyToo` with their GitHub noreply address if their commits use one (otherwise the name only, and say so), and one CHANGELOG [Unreleased] line naming the fork.

Run the full suite and the gate with `.venv/bin` first on PATH. Commit on the branch, and don't push.

## Acceptance criteria

- [ ] Hard fixes match possessive forms (straight/curly apostrophe, plural possessive) keeping the suffix, never inside longer words (tests); fork test cases ported with the fixture.
- [ ] Name-part fixes are overrulable through our existing decision model, and an overrule persists across re-runs (tests; file:line of the decision path cited).
- [ ] SaxxyToo credited; full suite and gate pass (pasted); `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

## Result
