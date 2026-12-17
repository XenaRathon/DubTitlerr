# feat(glossary): Celeris as a production decision provider, with the rule-explicit verify framing

Status: open
Created: 2026-12-17
Type: code
Review: single
Assigned: coder (pi)
Reason: the glossary bake-off (#152) found celeris@rule the best-balanced decision arm on the One Piece CC answer key (75.0 %, 31/34 names, cheapest and fastest; the rule framing helped Celeris and hurt Jev). Maintainer, 2026-12-17: "switch to celeris@rule now". Production cannot use Celeris today: glossary_decision.settings() picks only commandcode or openrouter, and settings_connections allows only openrouter.ai, api.commandcode.ai or loopback.
Owns: glossary_decision.py, settings_connections.py, settings_registry.py, decision_client.py (only if needed), tools/glossary_bakeoff.py (import the shared constant only), web/ files that render the decision Connection (only if needed), tests/ (new or changed tests for these), docs/wiki/Reference.md (decision settings rows), .env.example (decision key line only), CHANGELOG.md ([Unreleased]), .procoder/todo/20261217-celeris-decision-provider.md (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-celprov, branch `feat/celeris-decision-provider`, from origin/main e4346ad

## Description

decision_client.py already speaks Celeris (provider "celeris", CELERIS_URL, CELERIS_MODELS {celeris-1.1-decision}, strict validator, fail closed). tools/glossary_bakeoff.py has the `@rule` framing and its frozen RULE_INSTRUCTION (tests/test_glossary_bakeoff.py:1602 pins the text). Production work:

1. **Provider:** glossary_decision.settings() derives provider "celeris" when the model is in decision_client.CELERIS_MODELS (keep the disjoint id sets; a model id still picks exactly one provider). DEFAULT_KEY_ENV gains celeris -> CELERIS_API_KEY. The decision Connection (settings_connections.py and whatever the Settings > Connections page uses) accepts the Celeris host (inference.celeris.ai, https only) and offers Celeris as a provider choice; settings_registry gains a CELERIS_API_KEY secret row like COMMANDCODE_API_KEY (read by name, never stored or echoed). Read how OpenRouter/CommandCode are wired end to end and follow the same pattern, including any allow-list error message text.
2. **Rule framing for verify:** verify_question() uses the rule-explicit instruction when the provider is celeris, and framing v1 otherwise (the bake-off showed the rule hurts Jev). Move the instruction text into glossary_decision as the single source (a module constant with exactly the bake-off's RULE_INSTRUCTION text) and have tools/glossary_bakeoff.py import it rather than duplicate it, keeping the bake-off's existing tests passing unchanged. Acquire questions are unchanged.
3. **Defaults:** VERIFY_DECISION_MODEL's default stays inception/mercury-decide:free (it works with only an OpenRouter key; Celeris needs its own key). Celeris is chosen by setting the decision Connection to Celeris.
4. **Tests (must fail without the change):** settings() picks celeris + CELERIS_API_KEY for celeris-1.1-decision; the Connection accepts the Celeris host and rejects a non-https or other host; verify_question carries the rule text for celeris and the v1 text for openrouter/commandcode; an adjudicate_verify round trip through a stub Celeris transport maps answers as before (no network).
5. **Docs:** Reference rows for the decision provider/key; .env.example names CELERIS_API_KEY (commented, no value); one CHANGELOG [Unreleased] Added line. Facts only.

Gate: full suite (.venv/bin first on PATH, `python -m pytest -q; echo EXIT=$?`, paste the summary line and EXIT) and procoder check. Commit with no AI trailer; don't push.

## Acceptance criteria

- [ ] With the decision model set to celeris-1.1-decision, production verify calls Celeris with key variable CELERIS_API_KEY by default, and the Connections setting accepts https inference.celeris.ai (plus the existing hosts) and rejects other hosts, with tests that fail without the change.
- [ ] The Celeris verify question uses the rule-explicit instruction, byte-identical to the bake-off's, from one shared constant; other providers keep framing v1; acquire is unchanged; the bake-off tests pass unchanged.
- [ ] Default model unchanged; Reference, .env.example and CHANGELOG updated with facts only; full suite and procoder check pass; diff --stat lists only Owns files.

## Evidence

## Result

