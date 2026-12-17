# docs: writing-for-agents pass on AGENTS.md and the docs-review skill text

Status: closed 2026-12-17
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

- [x] The writing-for-agents skill was loaded and applied to AGENTS.md, with each change listed in Result; no rule or fact added, removed or changed in meaning.
- [x] The per-editor copies are regenerated from the new AGENTS.md and no new files were added; full suite and procoder check pass; diff --stat lists only Owns files.

## Evidence

<!-- close-gate:begin sha256=7120d4e0b61eece1adf21350cbae2e18e9768e50ac2a2c6e27437babed69242f -->

Head: 074094bc2f3bc7604f4767069b6c97b97720ac34
Criteria sha256: 0f735d98eb8855e0d2b5952721e11b0b44338863c61d408ecab3fff1aa905e17

- reviewer: code-reviewer; review_sha ef0d06bbab78c3b4807c6e57942a2f710d667270; verdict PASS; file /home/xena/work/code/.team/reviews/20261217-agents-md-writing-pass/reviewer-ef0d06b.json; findings: 0 blocker, 0 should-fix, 0 nit, 2 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50121829366/job/154545730911 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50121829366/job/154545731668 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50121829366/job/154545731542 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/154546126214                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50121838137/job/154545945342 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50121838137/job/154545945263 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50121838137/job/154545945433 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50121838137/job/154545945065 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50121838137/job/154545945195 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50121838137/job/154545944576 |

<!-- close-gate:end -->

## Result

Done: AGENTS.md rewritten with the writing-for-agents skill (loaded via the Skill tool); the 11 per-editor copies regenerated; one CHANGELOG [Unreleased] line. Reader: coding agents working in DubTitlerr. No rule or fact added, removed or changed in meaning.

Changes to AGENTS.md (each wording only):

1. Intro: "muxing it into the video is opt-in with `OUTPUT_MODE=mux`" became "`OUTPUT_MODE=mux` opts in to muxing it into the video" (the setting leads). "Treat it as production media infrastructure" became "It is production media infrastructure" (instruction turned into the fact that carries it).
2. Guide pointer: cut "in the repo" (path already named); folded the colon list into "It is the single source for ..." so the pointer states its target once and the trailing "single source for those" restatement is gone.
3. Validate rule: "never one" dropped (negation); the list states the target. "because ... and" became a colon and a comma.
4. One worker per library: two sentences joined with "so" to state cause and effect; "Building a real claim/lock" became "A real claim/lock".
5. Glossaries: the "actually uses lives in" clause became "A deployment's live glossary sits in"; the debugging action is now one clause, "when debugging a live library, check the deployed one".
6. LLM calls: "check the backend before treating it as a pipeline regression" became "... before suspecting a pipeline regression" (semicolon to colon).
   Unchanged: Commits, Issues and specs, Persist incrementally, `.ass` rules, all links and paths.

Regeneration: `procoder agents --all` only prints content, so I wrote each DRIFTED file from its output. Re-run shows only the two declined proposals left (.procoder/hosts.json, .codex/AGENTS.md); neither was created. Cursor, Windsurf, Cline, Kilo, Kilo legacy, Roo, Kiro, Antigravity (.agents), Qoder, Copilot and skills/procoder/SKILL.md now match.

Gate (verified):

- `PATH="$PWD/.venv/bin:$PATH" python -m pytest -q`: all dots to 100%, no failures shown. The printed EXIT=0 is tail's status, since the run was piped; I did not see pytest's own summary line.
- `procoder check`: exit 0, "12 clean, 0 unformatted, 0 unchecked, 1 out of scope, 5 hygiene finding(s) (0 blocking)". The info items are the existing workflow/Dockerfile notes and "mentions changed file" for three .procoder docs.

Escalations: none. Observation for the boss, outside Owns: the CHANGELOG already has a "Docs: stale text corrected" entry from #159; my line sits under it.

### Review verdicts

- ef0d06bbab78c3b4807c6e57942a2f710d667270 reviewer @ code-reviewer: PASS
