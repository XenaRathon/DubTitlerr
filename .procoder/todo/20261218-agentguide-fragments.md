# docs(agent-guide): describe multi-heading changelog fragments and the Contract changes section correctly

Status: closed 2026-12-19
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

- [x] The conventions bullet in `docs/AGENT-GUIDE.md` states that a fragment can hold more than one `###` section and names the Contract changes section and what changes need it.
- [x] The bullet says that the fold writes `### Contract changes` first in a release section, matching `scripts/changelog_fold.py`.
- [x] Every statement in the edited bullet agrees with `changelog.d/README.md` and the fold script; the Result names any place where they were followed instead of the brief.
- [x] `procoder check` passes and the diff touches only `docs/AGENT-GUIDE.md` and the task file.

## Evidence

<!-- close-gate:begin sha256=82c2384a5cd71a51732f29d54e1f0d1d04c57feb92568a27e43eeefb0e265ce1 -->

Head: 32a41e59915738969ad0b8b4716e79a71df86120
Criteria sha256: 94c923bd831fabb706be56b28810de290752ef1e45112a84fcf34e615a84fcb8

- reviewer: reviewer @ freebuff Muse Spark 1.3; review_sha 3c7771fc417a08da3c4e65de56fdcbdd2fac8d77; verdict PASS; file /home/xena/work/code/.team/reviews/20261218-agentguide-fragments/reviewer-3c7771f.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50420011892/job/155567675408 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50420011892/job/155567675046 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50420011892/job/155567675340 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/155567983470                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50420014905/job/155567680485 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50420014905/job/155567680768 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50420014905/job/155567680815 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50420014905/job/155567680666 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50420014905/job/155567680859 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50420014905/job/155567680823 |

<!-- close-gate:end -->

## Result

- `docs/AGENT-GUIDE.md`: rewrote the single changelog-fragment conventions bullet. It now says a fragment holds one or more `###` sections (ordinary headings `### Added`, `### Changed`, `### Fixed`, `### Security`, `### Removed`), each followed by its bullet line(s) exactly as they should appear in `CHANGELOG.md`, and keeps "do not edit `CHANGELOG.md` directly". It defines a contract change (env var added/renamed/removed, changed default, stamp or output filenames, `TEXT_VERSION`/`TRANSCRIBE_VERSION`, webhook route/payload, image tag), says the fragment also gets a `### Contract changes` section beside its normal heading, says a fragment never needs to write a `- None.` line because the fold writes that heading with `- None.` when no fragment supplies one, and says the fold writes `### Contract changes` first in the release section. Read `changelog.d/README.md` and `scripts/changelog_fold.py`: they agree with points 1–4 and with each other, so no README/script statement was followed instead of the brief (the only nuance is that the script returns nothing to fold for a completely empty release, so no section is written then; the bullet's wording matches that).
- Docs check: `AGENTS.md` names no drift/docs check; `docs/AGENT-GUIDE.md` names `scripts/check_docs_drift.py`, which scans `docs/**/*.md` (including `docs/AGENT-GUIDE.md`) for drift rules, though none checks changelog-fragment wording. Ran `python3 -I scripts/check_docs_drift.py --app . --site ../dubtitlerr.com --version 0.4.4` -> exit 0, `OK: no drift found.`
- Gate: `PATH="$PWD/.venv/bin:$PATH" procoder check` -> exit 0, `procoder gate: 1 clean, 0 unformatted, 0 unchecked, 0 out of scope, 2 hygiene finding(s) (0 blocking)` (two info findings in `.github/workflows/release.yml` and `Dockerfile.builder`, pre-existing, non-blocking). `procoder format docs/AGENT-GUIDE.md` -> already formatted.
- Diff touches only `docs/AGENT-GUIDE.md` and this task file. Commit has no AI trailer; not pushed.
- Em-dash follow-up: replaced the two em dashes in the changelog-fragment conventions bullet with parentheses, changing nothing else. `PATH="$PWD/.venv/bin:$PATH" procoder check` exit 0 (`procoder gate: 1 clean, 0 unformatted, 0 unchecked, 0 out of scope, 3 hygiene finding(s) (0 blocking)`); `python3 -I scripts/check_docs_drift.py --app . --site ../dubtitlerr.com --version 0.4.4` exit 0 (`OK: no drift found.`); `grep -c '—' docs/AGENT-GUIDE.md` printed `0` (exit 1, no matches).

### Review verdicts

3c7771f reviewer @ freebuff Muse Spark 1.3: PASS, verdict file reviews/20261218-agentguide-fragments/reviewer-3c7771f.json

### Review request at 3c7771f

Single-pass review (docs-only, no critic). The code head is 3c7771f (the em-dash follow-up on top of e2fda42).

- REVIEW_SHA=3c7771fc417a08da3c4e65de56fdcbdd2fac8d77
- CRITERIA_SHA256=94c923bd831fabb706be56b28810de290752ef1e45112a84fcf34e615a84fcb8
- VERDICT_FILE=/home/xena/work/code/.team/reviews/20261218-agentguide-fragments/reviewer-3c7771f.json
- Checkout: /home/xena/work/code/DubTitlerr-agentguide (branch docs/agent-guide-fragments at REVIEW_SHA, `.venv` linked). Diff: `git diff 8ad856f 3c7771f -- . ':(exclude).procoder'`.
- What to check: every statement in the edited bullet agrees with `changelog.d/README.md` and `scripts/changelog_fold.py` (fold writes `### Contract changes` first, writes `- None.` itself when no fragment supplies it); the contract-change list matches the PR checklist item a few lines below; nothing outside that bullet changed; no em dashes. Run `PATH="$PWD/.venv/bin:$PATH" procoder check` and `python3 -I scripts/check_docs_drift.py --app . --site ../dubtitlerr.com --version 0.4.4`.
- Write the verdict JSON to VERDICT_FILE with `criteria_sha256` equal to `~/work/.team/bin/close-gate --criteria-hash --task /home/xena/work/code/DubTitlerr-agentguide/.procoder/todo/20261218-agentguide-fragments.md`; look at the #180 verdict at /home/xena/work/code/.team/reviews/20261218-asr-result-confidence/reviewer-b454813.json for the schema.
- Read-only everywhere else: no edits to the checkout, no commit, no push. Under `### Review verdicts` above add one line: `3c7771f reviewer @ <your harness and model>: PASS or REJECT, verdict file reviews/20261218-agentguide-fragments/reviewer-3c7771f.json`.
