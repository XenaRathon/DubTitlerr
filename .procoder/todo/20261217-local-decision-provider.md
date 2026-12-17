# feat(glossary): a "local" decision provider for a self-hosted decision model (llama.cpp server)

Status: closed 2026-12-17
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

- [x] Provider "local" sends the documented llama.cpp decision request to a user-set URL and model, parses the reply, and refuses malformed replies, unsafe http hosts and bad ports without crashing; the optional key is sent only when set and never logged.
- [x] Settings and the decision Connection offer it with clear config errors; Celeris rule framing is unchanged; the bake-off has a local-decision arm with env overrides.
- [x] Tests cover each behaviour and fail without the change; full suite and procoder check pass; diff --stat lists only Owns files; Reference and CHANGELOG updated.

## Evidence

<!-- close-gate:begin sha256=255059cabc97c989c4e21a82f7d73051c067650cc337bc4cc1695c44a8b201de -->

Head: 830a6e2c619da4fb55b0a543bf2b1e786fbad321
Criteria sha256: c7fb63477c9bc10bf9821084bcde440dec22474dd55fd0982fdcbadbfe43e3ea

- reviewer: coder2; review_sha 28355f0b5f8e59e19c8e0f0044b62c38959f3c09; verdict PASS; file /home/xena/work/code/.team/reviews/20261217-local-decision-provider/reviewer-28355f0.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50180689069/job/154752470321 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50180689069/job/154752469525 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50180689069/job/154752469953 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/154752746772                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50180693053/job/154752476568 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50180693053/job/154752476623 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50180693053/job/154752476169 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50180693053/job/154752476553 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50180693053/job/154752476656 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50180693053/job/154752476598 |

<!-- close-gate:end -->

## Result

Implemented on branch `feat/local-decision-provider`.

### Docs read for the `/v1/systemone` shape

`npx ctx7@latest library llama.cpp "server systemone endpoint"` returned `Monthly quota exceeded`, so I read the current `ggml-org/llama.cpp` `tools/server/README.md` raw on `master` (`https://raw.githubusercontent.com/ggml-org/llama.cpp/master/tools/server/README.md`, 2793 lines).

- `### POST /v1/systemone: TypeSafe-compatible System One API` starts at line 1974. Its documented options are `state` (string/object/array), optional `files` (lines 1984-1986, with `images`/`audio` aliases lines 1988-1990), and `questions` (lines 1990-2004; `type`, `instructions`, `criteria`, plus model-specific extras). No `model` body field is listed for `/v1/systemone`, and the request examples (lines 2076+ and 2123+) omit it. The router section says POST endpoints (chat/completions, completions, infill, etc.) route by the JSON body `model` field (lines 2283-2292); whether single-model `/v1/systemone` ignores or accepts an extra `model` is not documented, so the local provider sends the documented `{state, questions}` body and validates the response's `model` echo against the configured model id.
- Response fields: `model`, `answers` (per-question `choice` with `choice`/`probabilities`/`confidence`, `noul` with `noul`, `score` etc.), and `usage` (`input_tokens`, `output_tokens` always 0) at lines 2037-2067. `validate_response` already accepts that shape, so malformed or mismatched replies raise `DecisionError` (no guessed pick).

### What changed

- `decision_client.py`: added provider `local` (`PROVIDERS["local"] = ("", None)`); arbitrary model ids (no allow-list); documented `{state, questions}` request and existing strict response validation; `local_endpoint_problem()` enforces https to any host, plain http only for loopback/private ranges (RFC 1918, unique-local IPv6; link-local/metadata refused), parses ports with `settings_registry.url_port` (bad ports are `DecisionError`, never crashes), rejects userinfo, and uses the existing non-redirecting transport; optional bearer key sent only when the named env var is set and never logged.
- `glossary_decision.py`: `VERIFY_DECISION_PROVIDER` (openrouter/commandcode/celeris/local; empty derives from model id); provider `local` requires both `VERIFY_DECISION_URL` and `VERIFY_DECISION_MODEL` with clear `ConfigError`s; `DEFAULT_KEY_ENV["local"] = "LOCAL_DECISION_API_KEY"`; local keeps the plain v1 `verify_question` framing (Celeris-only rule text unchanged); docs string updated.
- `settings_connections.py`: Connection kind `local` accepted for the decision stage, offered in `rules()`/stage kinds; local decision Connection requires URL and model and validates URL safety via the shared `local_endpoint_problem` (bad ports refused); key storage allowed for local https/loopback-private; `_stage_env` exports `VERIFY_DECISION_PROVIDER=local` for local decision Connections (empty for hosted kinds).
- `settings_registry.py`: added `VERIFY_DECISION_PROVIDER` connection-managed row and `LOCAL_DECISION_API_KEY` bootstrap secret row.
- `tools/glossary_bakeoff.py`: added `local-decision` decision arm (`provider="local"`, `key_env="LOCAL_DECISION_API_KEY"`, `third_party=False`) with `GLOSSARY_BAKEOFF_LOCAL_DECISION_URL` / `_MODEL` overrides, a clear preflight when either is missing, local startup line, and quote-less acquire safety.
- `docs/wiki/Reference.md`: decision rows for provider, URL/model rules, key-env default, local key; connection kind and decision host bullets updated.
- `CHANGELOG.md`: one `[Unreleased] Added` line.
- Tests added in `tests/test_decision_client.py`, `tests/test_glossary_decision.py`, `tests/test_settings_connections.py`, `tests/test_settings_api_connections.py`, `tests/test_settings_registry.py`, `tests/test_glossary_bakeoff.py`.

### Evidence

- RED first: local tests failed before implementation (unknown provider `local`, missing registry rows, Connection kind `local` rejected, missing `local-decision` arm); after implementation focused suites passed.
- Full suite: `PATH="$PWD/.venv/bin:$PATH" python -m pytest -q` -> `EXIT=0` (output reached `[100%]`; repo `pyproject.toml` adds a second `-q`).
- Gate: `PATH="$PWD/.venv/bin:$PATH" procoder check` -> `EXIT=0`, `procoder gate: 13 clean, 0 unformatted, 0 unchecked, 0 out of scope, 457 hygiene finding(s) (0 blocking)`.
- Scope: `git diff --stat` lists only Owns files; `docs/wiki/Choosing-a-Model.md` was not edited.

### Escalations

None.

### Review verdicts

- e7018722610dafd4dea2a13c3965801e32f9fc14 reviewer @ coder2: REJECT
- b405893888e6cc8b62af092ebdf8c4383240aab0 reviewer @ coder2: REJECT
- 28355f0b5f8e59e19c8e0f0044b62c38959f3c09 reviewer @ coder2: PASS

### Round 2 (F1 and F2 from reviewer-e701872)

- `decision_client.py` F1: `local_endpoint_problem()` catches `ValueError` from `urllib.parse.urlsplit` and returns `must be a valid URL`; `decide()` turns that into `DecisionError`, `glossary_decision.settings()` validates the local URL and raises `ConfigError` (so `problem()` returns the refusal without a traceback), and `settings_connections.validate_connection()` catches `ValueError` from its own `urlsplit`, while `validate_stages()`/`key_problem()` go through `local_endpoint_problem`. Tests cover all three F1 examples (`http://[::1`, `http://[::ffff:127.0.0.1]@evil.com/x`, `http://[v1]/x`) on decide, settings/problem, Connection validation and API PUT.
- `decision_client.py` F2: `_local_address_problem()` now classifies an IPv4-mapped, 6to4 or NAT64 address by its unwrapped IPv4 candidate (private mapped/6to4 accepted; link-local/metadata/public rejected). Tests cover mapped/6to4 private acceptance and mapped/6to4 public/link-local refusal through both `decide()` and Connection validation.
- F3 (plain http to a hostname) left as the reviewer's design note, no change.
- Evidence: RED before the fix (F1 raised `ValueError`/wrong refusal, F2 over-refused mapped/6to4 private URLs); after the fix full suite `PATH="$PWD/.venv/bin:$PATH" python -m pytest -q` -> `EXIT=0`, and `procoder check` -> `EXIT=0`, `procoder gate: 7 clean, 0 unformatted, 0 unchecked, 0 out of scope, 240 hygiene finding(s) (0 blocking)`.

### Round 3 (F1 blocker from reviewer-b405893)

- `decision_client.py`: replaced the any-candidate rule with a prefix-correct, fail-closed classifier. `_meaningful_ips` unwraps IPv4-mapped, 6to4 and NAT64 wrappers to the address actually reached; `_nat64_ipv4` computes RFC 6052 embedded IPv4 from bytes 12-15 for `64:ff9b::/96` and from bytes 6-7 + 9-10 for `64:ff9b:1::/48` (the wrong low-32 suffix candidate is gone); `_local_address_problem` allows plain http only when every meaningful candidate is loopback/private, after refusing any link-local or metadata candidate. Chose correct RFC 6052 computation + every-candidate check rather than refusing NAT64 outright.
- Tests: the reviewer's exact example `http://[64:ff9b:1:808:8:800:a00:1]:8080/v1/systemone` (public embedded 8.8.8.8, private suffix 10.0.0.1) is now refused through `decide()`, `glossary_decision.settings()`/`problem()`, Connection `validate_stages()` and the settings API; existing mapped/6to4/NAT64 private cases still pass.
- Evidence: RED before the fix (`64:ff9b:1:808:8:800:a00:1` was accepted through `decide`, settings and API); after the fix full suite `PATH="$PWD/.venv/bin:$PATH" python -m pytest -q` -> `EXIT=0`, and `procoder check` -> `EXIT=0`, `procoder gate: 5 clean, 0 unformatted, 0 unchecked, 0 out of scope, 224 hygiene finding(s) (0 blocking)`.
