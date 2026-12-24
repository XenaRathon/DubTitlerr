# feat(glossary): download a show's shared glossary in the app

Status: open
Created: 2026-12-24
Type: code
Review: full
Route: none
Story: #81 (epic #218, sprint 017)
Assigned: coder2 (code-coder2)
Reason: top community feature; designed and the merge/validation code is merged (#197).
Owns: glossary_share.py and related app code, review_server.py, web/, settings_registry.py, tests/, docs/wiki (one section), changelog.d/, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-gloss, branch `feat/glossary-download`
User decision (2026-12-23): fix rounds after rejections are pre-approved.

## Description

Read `~/work/code/.team/roles/coder.md`, `AGENTS.md`, `/home/xena/.agents/skills/test-driven-development/SKILL.md`, `/home/xena/work/code/.team/research/community-sharing-design.md` (with its lead corrections), and the merged `glossary_share.py`. Source: the public repo XenaRathon/DubTitlerr-glossaries (its index).

On the Glossary page a user fetches the show's shared glossary, sees a preview of exactly what would be added, and applies it. A download only adds: it never changes or removes local entries, fixes or review state. A failed or invalid download leaves files untouched. Size limits and checksum from the index; fixed host only. This also fixes the two critic nits recorded on #197 if still open (check the merged code and the review files under .team/reviews/*glossary*).

Test first with a fake index server; no real network in tests. Gate: module and web tests, Playwright for the page, full suite once, `git diff --name-only origin/main | PATH=<venv>:$PATH procoder check --paths-from -` (venv /home/xena/work/code/DubTitlerr/.venv). Screenshots at 390 and 1440 with sample data into /home/xena/work/code/.team/review/glossary-download/. One `## Result` heading, Conventional Commits, leave `## Evidence` empty. No AI trailers, don't push. Then `touch /home/xena/work/code/.team/notes/glossary-download.done`.

## Acceptance criteria

- [ ] A preview shows exactly what would be added before anything is written.
- [ ] Applying adds only; existing names, fixes and review state are unchanged.
- [ ] A failed or invalid download leaves local files untouched.

## Evidence

## Result
