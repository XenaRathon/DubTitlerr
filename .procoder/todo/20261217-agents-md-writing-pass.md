# docs: writing-for-agents pass on AGENTS.md and the docs-review skill text

Status: open
Created: 2026-12-17
Type: code
Review: single
Assigned: writer (Claude; the writing-for-agents skill needs the Skill tool)
Reason: maintainer rule (2026-12-17): every agent-facing document gets a writing-for-agents pass. #159 changed AGENTS.md (sidecar default, Jules section removed) without one.
Owns: AGENTS.md, the per-editor copies that `procoder agents --all` regenerates from it (.agents/, .clinerules/, .cursor/, .github/copilot-instructions.md, .kilo/, .kilocode/, .kiro/, .qoder/, .roo/, .windsurf/, skills/procoder/SKILL.md), CHANGELOG.md ([Unreleased], one line), .procoder/todo/20261217-agents-md-writing-pass.md (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-wfa, branch `docs/agents-md-writing-pass`, from origin/main 3804242

## Description

1. Load the writing-for-agents skill with the Skill tool and apply it to the whole of AGENTS.md. Keep every rule and fact; change how it is written, not what it says. Do not add rules. If a rule looks wrong or stale, list it under Result as an escalation instead of changing it.
2. Regenerate the copies with `procoder agents --all` (decline any new files it proposes, such as .codex/AGENTS.md or .procoder/hosts.json) and check they match.
3. One CHANGELOG [Unreleased] line.
Gate: full suite (`PATH="$PWD/.venv/bin:$PATH" python -m pytest -q; echo EXIT=$?`) and procoder check. Commit with no AI trailer; don't push.

## Acceptance criteria

- [ ] The writing-for-agents skill was loaded and applied to AGENTS.md, with each change listed in Result; no rule or fact added, removed or changed in meaning.
- [ ] The per-editor copies are regenerated from the new AGENTS.md and no new files were added; full suite and procoder check pass; diff --stat lists only Owns files.

## Evidence

## Result

