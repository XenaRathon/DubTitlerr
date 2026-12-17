# docs: a "Choosing a decision model" wiki page with the bake-off numbers

Status: open
Created: 2026-12-17
Type: code
Review: single
Assigned: coder2 (pi) drafts; writer seat runs documentation-writer and humanize after
Reason: maintainer, 2026-12-17: "all cloud based choices should be up to the user with whatever api key they have. we can list recommendations in the docs based on our bake-off results with the numbers to support each suggestion." The hosted decision default is being removed (OpenRouter withdrew inception/mercury-decide:free) in the Celeris provider PR; this page is where people choose.
Owns: docs/wiki/Choosing-a-Decision-Model.md (new), docs/wiki/Home.md (one link in its page list only), README.md (one row in the Documentation table only), CHANGELOG.md ([Unreleased], one line), .procoder/todo/20261217-choosing-a-decision-model.md (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-dmpage, branch `docs/choosing-a-decision-model`, from origin/main 3804242. Merges after the Celeris provider PR (it documents Celeris as a provider).

## Description

Model it on docs/wiki/Choosing-an-ASR-Model.md (same register and structure). Sources, and only these: /home/xena/work/code/.team/research/board-audit-input/152-full.md (issue #152 and its result comments: the One Piece closed-caption answer key results, the @rule results), docs/glossary-bakeoff/PLAN.md, glossary_decision.py and decision_client.py at origin/main, and the Celeris task file /home/xena/work/code/DubTitlerr-celprov/.procoder/todo/20261217-celeris-decision-provider.md for the provider/key names it adds (CELERIS_API_KEY, celeris-1.1-decision).

The page covers:
1. What the decision model does (verify and acquire questions), that it is opt-in through the verify/acquire Connection, and that the default is local (VERIFY_MODEL qwen3:8b through a local backend). No hosted model is chosen for you; bring whichever key you have.
2. The providers that work and the key variable each reads: OpenRouter (OPENROUTER_JEV_API_KEY), CommandCode (COMMANDCODE_API_KEY, typesafe/jev), Celeris (CELERIS_API_KEY, celeris-1.1-decision, uses the rule-explicit question).
3. A results table from the 108-item One Piece answer key: accuracy, attested names of 34, plain words of 74, for every arm with published numbers, with the +-9 point uncertainty stated plainly (they are statistically tied), and the @rule finding (helps Celeris, hurts Jev). Recommendations each backed by a number: e.g. Celeris with the rule question for the fewest false matches and lowest cost; Jev for the most names caught. Name the test date and say models rotate (Mercury was withdrawn in December 2026).
4. A short "local models" note: a comparison of small open-weight decision models is planned; until then the local default stands.
No real subtitle or dub lines, no personal data, no local paths. Facts only: every number must appear in the sources.

Gate: full suite (`PATH="$PWD/.venv/bin:$PATH" python -m pytest -q; echo EXIT=$?`, repo-hygiene tests read the wiki) and procoder check. Commit with no AI trailer; don't push.

## Acceptance criteria

- [ ] docs/wiki/Choosing-a-Decision-Model.md exists, says no hosted model is chosen by default, lists each working provider with its key variable, and gives the One Piece key results table with every number traceable to the sources and the uncertainty stated.
- [ ] Each recommendation cites a number from the table; Home and README link the page; documentation-writer and humanize ran on it (writer seat, per page in Result); full suite and procoder check pass; diff --stat lists only Owns files.

## Evidence

## Result

