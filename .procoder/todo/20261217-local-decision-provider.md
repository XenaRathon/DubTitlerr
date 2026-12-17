# feat(glossary): a "local" decision provider for a self-hosted decision model (llama.cpp server)

Status: open
Created: 2026-12-17
Type: code
Review: single
Assigned: coder (pi) - wrote the Celeris provider this builds on
Reason: maintainer asked for open-weight decision models people can run locally instead of a cloud decision API (2026-12-17); shortlist in /home/xena/work/code/.team/research/local-decision-shortlist-v2.md. Queued until the Celeris provider merged (now merged at c8c04b8).
Owns: decision_client.py, glossary_decision.py, settings_connections.py, settings_registry.py (decision rows only), tools/glossary_bakeoff.py (the local-decision arm only), tests for these (new or existing test files for decision_client, glossary_decision, settings_connections, glossary_bakeoff), docs/wiki/Reference.md (decision settings rows), CHANGELOG.md ([Unreleased], one line), .procoder/todo/20261217-local-decision-provider.md (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-localdec, branch `feat/local-decision-provider`, from origin/main c8c04b8

## Description

Add provider "local" to the decision stage, alongside celeris and jev:

1. **Endpoint and shape.** The user sets the URL and model id; no allow-list of models. The request and response follow llama.cpp server's decision endpoint as the shortlist describes (`/v1/systemone`). Verify the exact request and response fields against llama.cpp's server README (fetch current docs: `npx ctx7@latest library llama.cpp "server systemone endpoint"`, three calls at most), including whether the `model` body field is accepted; cite what you read in Result. If the docs don't describe that endpoint, stop and escalate in Result instead of guessing a shape.
2. **URL safety.** https to any host; plain http only to loopback or private-network addresses (RFC 1918, unique-local IPv6, link-local excluded unless loopback). Parse ports with the existing `settings_registry.url_port` helper so a bad port is a refusal, never a crash. A redirect is not followed (match the other providers).
3. **Key.** None required; an optional key env name (e.g. `LOCAL_DECISION_API_KEY`) sent as a bearer token when set. Never log the key.
4. **Settings.** `glossary_decision.settings()` and the decision Connection offer "local" with URL and model fields; an empty URL or model with provider local is a config error with a clear message, like the empty-model case.
5. **Prompt framing.** The celeris rule instruction (`RULE_INSTRUCTION`) stays Celeris-only; local uses the plain v1 framing.
6. **Bake-off.** `tools/glossary_bakeoff.py` gains a `local-decision` arm with URL and MODEL env overrides, replacing the alias workaround homelab uses today.
7. **Docs.** Reference rows for the new settings and one CHANGELOG line. Do NOT edit docs/wiki/Choosing-a-Model.md (another open task owns it; the lead adds the local section after).

Tests: request shape, response parsing (including a malformed reply → refusal, not crash), http refused for a public host and allowed for loopback/private, bad port refused, optional key header present only when set, config errors, the bake-off arm wiring. Each fails without the change. No real subtitle text in tests.

Gate: full suite (`PATH="$PWD/.venv/bin:$PATH" python -m pytest -q; echo EXIT=$?`) and procoder check. Commit with no AI trailer; don't push. Leave the Evidence section empty.

## Acceptance criteria

- [ ] Provider "local" sends the documented llama.cpp decision request to a user-set URL and model, parses the reply, and refuses malformed replies, unsafe http hosts and bad ports without crashing; the optional key is sent only when set and never logged.
- [ ] Settings and the decision Connection offer it with clear config errors; Celeris rule framing is unchanged; the bake-off has a local-decision arm with env overrides.
- [ ] Tests cover each behaviour and fail without the change; full suite and procoder check pass; diff --stat lists only Owns files; Reference and CHANGELOG updated.

## Evidence

## Result

