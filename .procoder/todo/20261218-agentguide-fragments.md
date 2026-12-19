# docs(agent-guide): describe multi-heading changelog fragments and the Contract changes section correctly

Status: open
Created: 2026-12-18
Type: code
Review: single
Assigned: coder (pi OpenDesign Go DeepSeek V4.1 Flash 1214) - core coder seat, idle; small docs edit
Reason: PR #179 (merge 8ad856f) added the `### Contract changes` section to changelog fragments, but the conventions bullet in `docs/AGENT-GUIDE.md` still describes a fragment as starting with one `###` section and does not say where a second heading goes or that Contract changes comes first when folded. This was the reviewer's nit F2 on #179.
Owns: docs/AGENT-GUIDE.md, .procoder/todo/20261218-agentguide-fragments.md (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-agentguide, branch `docs/agent-guide-fragments`, from origin/main 8ad856f

## Description

Edit one bullet in `/home/xena/work/code/DubTitlerr-agentguide/docs/AGENT-GUIDE.md`: the conventions bullet that starts "Put user-visible changes in a `changelog.d/<short-slug>.md` fragment" (about line 187).

Sources for what is true now, in the same checkout:

- `changelog.d/README.md`: the fragment rules as #179 wrote them.
- `scripts/changelog_fold.py`: how the fold orders sections (read the code that orders the headings; `### Contract changes` is placed first inside a release section).
- `changelog.d/contract-changes.md` and the closed task file `.procoder/todo/20261218-contract-changes-notes.md`: the intent of #179.
- The PR checklist item that is already in the guide, a few lines below the bullet: "A change to an env var, default, stamp or output filename, `TEXT_VERSION`/`TRANSCRIBE_VERSION`, webhook route or payload, or image tag has a `### Contract changes` section in its changelog fragment."

The bullet must say, in the guide's present plain style:

1. A fragment holds one or more `###` sections; the ordinary ones are `### Added`, `### Changed`, `### Fixed`, `### Security` and `### Removed`.
2. A change listed in the PR checklist item above (a contract change) also gets a `### Contract changes` section in the same fragment, beside its normal heading. When no fragment in a release supplies one, the fold itself writes that heading with the single line `- None.`, so a fragment never needs to write a None line.
3. Each section is followed by its bullet line(s) exactly as they should appear in the CHANGELOG.
4. When a release folds the fragments, `### Contract changes` is written first in the release section.
5. `CHANGELOG.md` is not edited directly (keep that sentence as it is).

Read `changelog.d/README.md` first and make every statement agree with it and with the fold script. If the README and the script disagree, or the README already covers something differently from points 1 to 4, follow the README and the script and say so in the Result. Change nothing outside that bullet except where a statement in it is now false.

Do not touch `CHANGELOG.md`, `changelog.d/*`, `scripts/*`, or any other file. No changelog fragment is needed for a docs-only correction of the guide.

Gate, from the checkout: `PATH="$PWD/.venv/bin:$PATH" procoder check` and any docs check the repo's AGENTS.md names (look for a drift or docs check and run it; if there is none that covers this file, say so). Paste the outputs in the Result. Commit as one `docs(agent-guide): ...` commit with no AI trailer. Do not push. Leave the Evidence section and the criteria boxes untouched.

## Acceptance criteria

- [ ] The conventions bullet in `docs/AGENT-GUIDE.md` states that a fragment can hold more than one `###` section and names the Contract changes section and what changes need it.
- [ ] The bullet says that the fold writes `### Contract changes` first in a release section, matching `scripts/changelog_fold.py`.
- [ ] Every statement in the edited bullet agrees with `changelog.d/README.md` and the fold script; the Result names any place where they were followed instead of the brief.
- [ ] `procoder check` passes and the diff touches only `docs/AGENT-GUIDE.md` and the task file.

## Evidence

## Result
