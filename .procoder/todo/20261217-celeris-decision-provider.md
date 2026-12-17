# feat(glossary): Celeris as a production decision provider, with the rule-explicit verify framing

Status: closed 2026-12-17
Created: 2026-12-17
Type: code
Review: single
Assigned: coder (pi)
Reason: the glossary bake-off (#152) found celeris@rule the best-balanced decision arm on the One Piece CC answer key (75.0 %, 31/34 names, cheapest and fastest; the rule framing helped Celeris and hurt Jev). Maintainer, 2026-12-17: "switch to celeris@rule now". Production cannot use Celeris today: glossary_decision.settings() picks only commandcode or openrouter, and settings_connections allows only openrouter.ai, api.commandcode.ai or loopback.
Owns: glossary_decision.py, docs/wiki/How-To-Guides.md (decision model lines only), docs/AGENT-GUIDE.md (the bake-off arm line only), settings_connections.py, settings_registry.py, decision_client.py (only if needed), tools/glossary_bakeoff.py (import the shared constant only), web/ files that render the decision Connection (only if needed), tests/ (new or changed tests for these), docs/wiki/Reference.md (decision settings rows), .env.example (decision key line only), CHANGELOG.md ([Unreleased]), .procoder/todo/20261217-celeris-decision-provider.md (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-celprov, branch `feat/celeris-decision-provider`, from origin/main e4346ad

## Description

decision_client.py already speaks Celeris (provider "celeris", CELERIS_URL, CELERIS_MODELS {celeris-1.1-decision}, strict validator, fail closed). tools/glossary_bakeoff.py has the `@rule` framing and its frozen RULE_INSTRUCTION (tests/test_glossary_bakeoff.py:1602 pins the text). Production work:

1. **Provider:** glossary_decision.settings() derives provider "celeris" when the model is in decision_client.CELERIS_MODELS (keep the disjoint id sets; a model id still picks exactly one provider). DEFAULT_KEY_ENV gains celeris -> CELERIS_API_KEY. The decision Connection (settings_connections.py and whatever the Settings > Connections page uses) accepts the Celeris host (inference.celeris.ai, https only) and offers Celeris as a provider choice; settings_registry gains a CELERIS_API_KEY secret row like COMMANDCODE_API_KEY (read by name, never stored or echoed). Read how OpenRouter/CommandCode are wired end to end and follow the same pattern, including any allow-list error message text.
2. **Rule framing for verify:** verify_question() uses the rule-explicit instruction when the provider is celeris, and framing v1 otherwise (the bake-off showed the rule hurts Jev). Move the instruction text into glossary_decision as the single source (a module constant with exactly the bake-off's RULE_INSTRUCTION text) and have tools/glossary_bakeoff.py import it rather than duplicate it, keeping the bake-off's existing tests passing unchanged. Acquire questions are unchanged.
3. **Defaults (changed 2026-12-17, maintainer chose "no hosted default"):** OpenRouter has removed `inception/mercury-decide:free` (a live call returns HTTP 404), so the shipped default is dead. VERIFY_DECISION_MODEL gets NO default: empty in settings_registry and glossary_decision (drop DEFAULT_MODEL). The decision backend is already opt-in through the verify/acquire Connection; when it is selected with no model, settings() raises ConfigError with a plain message that names the setting and the supported providers (fail visibly before any call; no silent fallback). The Connections page must require a model when the decision provider is chosen. Remove `inception/mercury-decide:free` from decision_client.ALLOWED_MODELS (and its dated-id handling only if it exists solely for Mercury) and from the bake-off's arm list, moving the tests that used it to a live id such as `upstage/solar-decide-flash`. Update every docs row that names Mercury as the default (docs/wiki/Reference.md, docs/wiki/How-To-Guides.md, glossary_decision.py docstring) and add a CHANGELOG [Unreleased] Fixed line saying the old default was withdrawn by OpenRouter and the decision model must now be chosen.
4. **Tests (must fail without the change):** settings() picks celeris + CELERIS_API_KEY for celeris-1.1-decision; the Connection accepts the Celeris host and rejects a non-https or other host; verify_question carries the rule text for celeris and the v1 text for openrouter/commandcode; an adjudicate_verify round trip through a stub Celeris transport maps answers as before (no network).
5. **Docs:** Reference rows for the decision provider/key; .env.example names CELERIS_API_KEY (commented, no value); one CHANGELOG [Unreleased] Added line. Facts only.

Gate: full suite (.venv/bin first on PATH, `python -m pytest -q; echo EXIT=$?`, paste the summary line and EXIT) and procoder check. Commit with no AI trailer; don't push.

## Acceptance criteria

- [x] With the decision model set to celeris-1.1-decision, production verify calls Celeris with key variable CELERIS_API_KEY by default, and the Connections setting accepts https inference.celeris.ai (plus the existing hosts) and rejects other hosts, with tests that fail without the change.
- [x] The Celeris verify question uses the rule-explicit instruction, byte-identical to the bake-off's, from one shared constant; other providers keep framing v1; acquire is unchanged; the bake-off tests pass unchanged.
- [x] VERIFY_DECISION_MODEL has no default: the decision backend without a model fails with a clear ConfigError before any call, Mercury is gone from the allow-list, arm list, docs and default, with tests; Reference, .env.example and CHANGELOG updated with facts only; full suite and procoder check pass; diff --stat lists only Owns files.

## Evidence

<!-- close-gate:begin sha256=566f362f227672db70c5a9ec933bfa5c28a645418e1cdcfc9be2e3f47af9c30c -->

Head: 98a081e05d85ee4326f6d43d7583d668ef625528
Criteria sha256: 2da94d68573dac899a617285f51704cb4ea6a773f4bf9eceab4a762f8257d710

- reviewer: freebuff; review_sha 88bcf69f7dc30bf12ecf4951d39cf9eeab3ef93f; verdict PASS; file /home/xena/work/code/.team/reviews/20261217-celeris-decision-provider/reviewer-88bcf69.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50156610390/job/154668103236 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50156610390/job/154668103267 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50156610390/job/154668102131 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/154668438220                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50156606274/job/154668077939 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50156606274/job/154668078229 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50156606274/job/154668078486 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50156606274/job/154668078465 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50156606274/job/154668078502 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50156606274/job/154668078325 |

<!-- close-gate:end -->

## Result

Implemented and committed on `feat/celeris-decision-provider`: content commit `977b95d7744d80966d63bd404459f83382e4e929`, follow-up AGENT-GUIDE fix commit `74ebd473d6c0496358985abb1399252e22abcd0b` (new HEAD at authoring; this Result is committed on top). No AI trailer, not pushed.

### What changed

- `glossary_decision.py`: `DEFAULT_KEY_ENV` gains `celeris -> CELERIS_API_KEY`; `settings()` derives provider `celeris` from `decision_client.CELERIS_MODELS`; `DEFAULT_MODEL` dropped and an empty model raises `ConfigError` naming `VERIFY_DECISION_MODEL` and OpenRouter/CommandCode/Celeris; `RULE_INSTRUCTION` is the single source and `verify_question(..., provider="celeris")` uses it, while other providers keep framing v1; `adjudicate_verify` passes `provider=s.provider`; docstring updated.
- `decision_client.py`: removed `inception/mercury-decide:free` from `ALLOWED_MODELS`. `_same_model` dated/free-tag handling is shared by Span and Jev and stays.
- `tools/glossary_bakeoff.py`: `RULE_INSTRUCTION = glossary_decision.RULE_INSTRUCTION` (shared constant); removed the `mercury-decide` arm.
- `settings_connections.py`: decision stage error text now lists `inference.celeris.ai` and requires https on the default port for non-loopback decision hosts.
- `settings_registry.py`: added the `CELERIS_API_KEY` bootstrap secret row; `VERIFY_DECISION_MODEL` default is now empty.
- `docs/wiki/Reference.md`: decision model/key rows updated (no default; Celeris provider/key; allowed decision hosts include `inference.celeris.ai` and https only).
- `docs/wiki/How-To-Guides.md`: decision-model section no longer names Mercury as a default, states there is no default model, and names Celeris and `CELERIS_API_KEY`.
- `docs/AGENT-GUIDE.md`: the bake-off arm line no longer names the removed `mercury-decide` arm, and names `celeris` and `celeris@rule` (key `CELERIS_API_KEY`) correctly.
- `.env.example`: commented `# CELERIS_API_KEY=` line.
- `CHANGELOG.md`: one `[Unreleased] Added` line for Celeris production support and one `[Unreleased] Fixed` line for the withdrawn Mercury default and no default model.
- Tests updated/added in `tests/test_glossary_decision.py`, `tests/test_decision_client.py`, `tests/test_glossary_bakeoff.py`, `tests/test_glossary_judge.py`, `tests/test_settings_connections.py`, `tests/test_settings_api_connections.py`, `tests/test_settings_registry.py`, `tests/test_resumable_verify.py`, `tests/test_resumable_acquire.py`, `tests/test_acquire_backend.py`; Mercury-using tests moved to `upstage/solar-decide-flash`.

### Evidence

- RED first: the new rule/provider/connection/preflight tests failed before implementation with the expected missing behavior (e.g. `celeris@rule` invalid choice, `verify_question` TypeError without provider, non-https Celeris decision accepted, missing `CELERIS_API_KEY` registry row). After the lead update, the no-default tests failed with `DID NOT RAISE ConfigError`, registry default still Mercury, Mercury still in `ALLOWED_MODELS`, and Mercury still in `gb.ARMS`; all now pass.
- Provider/rule tests: `python -m pytest -q tests/test_glossary_decision.py tests/test_decision_client.py tests/test_glossary_bakeoff.py` passed, covering `celeris-1.1-decision` -> `celeris`/`CELERIS_API_KEY`, rule text only for Celeris, stub Celeris `adjudicate_verify` round trip, Mercury rejection/removal, and bake-off arms without Mercury.
- Connections tests: `python -m pytest -q tests/test_settings_connections.py tests/test_settings_api_connections.py tests/test_settings_registry.py` passed; https Celeris decision connection accepted, plain http/other host refused, decision connection requires a model, registry row/default verified.
- Full suite (exact command): `PATH="$PWD/.venv/bin:$PATH" python -m pytest -q` -> `EXIT=0`; output ended at `[100%]` (the repo's `pyproject.toml` adds a second `-q`, so pytest prints no summary line).
- Gate: `PATH="$PWD/.venv/bin:$PATH" procoder check` -> `EXIT=0`, `procoder gate: 19 clean, 0 unformatted, 0 unchecked, 1 out of scope, 508 hygiene finding(s) (0 blocking)`.
- Scope: `git show --stat --oneline 977b95d` lists 19 files, all under Owns; follow-up commit `74ebd47` changes only `docs/AGENT-GUIDE.md`; the Result commit adds only `.procoder/todo/20261217-celeris-decision-provider.md`.

### Escalations

- `docs/glossary-bakeoff/PLAN.md:457` still mentions the removed `mercury-decide` arm; left alone per the lead's instruction that it is a dated plan.
- The Connections page has no separate provider dropdown today; Celeris is selected the same way as OpenRouter and CommandCode, by setting the decision Connection's model to `celeris-1.1-decision` with the Celeris URL. If a distinct Celeris kind in the Connections UI was intended, that is a follow-up.

### Review verdicts

- 731f8c5af8228f44003a1a52dde4f19020b5a856 reviewer @ freebuff: REJECT
- 119e61aa5be5d4b5d42d21c89d5e44f33e9b1cd1 reviewer @ freebuff: REJECT
- 88bcf69f7dc30bf12ecf4951d39cf9eeab3ef93f reviewer @ freebuff: PASS
- dcfb288c0cdd4eda51e48c7e946f4759381e12da reviewer @ coder2: PASS

### Round 2 (F1 from reviewer-731f8c5)

- `settings_connections.py`: `validate_stages` now catches `ValueError` from `parts.port` and returns the `must be https ... default https port` field error for a malformed or out-of-range port instead of crashing.
- Tests: added malformed-port cases (non-numeric `:abc` and out-of-range `:99999`) through `validate_stages` (`tests/test_settings_connections.py`), PUT `/api/settings` returning 400 with `stages.decision` field error (`tests/test_settings_api_connections.py`), and `settings_store.load()` not raising while dropping the stage with a note (`tests/test_settings_store.py`).
- Evidence: RED first with six failures (`ValueError: Port could not be cast to integer value as 'abc'` / `Port out of range 0-65535`) before the catch; all three test files pass after the fix. Full suite `PATH="$PWD/.venv/bin:$PATH" python -m pytest -q` -> `EXIT=0`. Gate `PATH="$PWD/.venv/bin:$PATH" procoder check` -> `EXIT=0`, `procoder gate: 4 clean, 0 unformatted, 0 unchecked, 0 out of scope, 86 hygiene finding(s) (0 blocking)`.

### Round 3 (F2 and F3 from reviewer-119e61a)

- Added `settings_registry.url_port(parts_or_url)` -> `(port, why)`, turning `urllib.parse`'s `ValueError` into `(None, "unparseable port")`; used at every unguarded `parts.port` read in this task's Owns files:
  - `settings_connections.py:110` `check_test_target`: malformed port returns `(None, [], "unparseable port")`; `POST /api/settings/test` now returns `ok: false` with that error instead of crashing.
  - `settings_connections.py:238` `validate_stages` decision branch: malformed port returns the `must be https ... default https port` field error.
  - `decision_client.py:422` `decide`: malformed port raises `DecisionError("the {provider} endpoint must be https on the default port")`; `glossary_decision.problem()` reports it as a refusal.
- Whole-repo `parts.port` audit (production sites):
  - Fixed above: `settings_connections.py:110`, `settings_connections.py:238`, `decision_client.py:422`.
  - Already guarded, unchanged (outside Owns): `glossary_verify.py:852` catches `ValueError` in `_wiki_url_problem` and returns `"unparseable port"`; `settings_store.py:75` catches `ValueError` in `redact_url` and returns `"[unparseable url]"`.
  - Unguarded and outside Owns, escalated for a follow-up: `common.py:1428` (`_post_json`, user-supplied model URL; callers often catch `Exception`, but direct calls can raise), `repair.py:520` (`_post_json`, user-supplied repair URL), `review_requests.py:897` (`_strip_url_userinfo`, constructed netloc; `parts.port` sits outside the `urlsplit` try).
  - `settings_api.py:468,491` read `self.port` on an `http.client` connection object, not a parsed user URL, so they are not port-parse sites.
- Tests added for `:abc` and `:99999` at each path: `check_test_target` direct and `POST /api/settings/test` (`tests/test_settings_connections.py`, `tests/test_settings_api_connections.py`); `validate_stages` and API PUT decision error (already from round 2); `decision_client.decide` (`tests/test_decision_client.py`) and `glossary_decision.problem()` (`tests/test_glossary_decision.py`).
- Evidence: RED first showed `ValueError: Port could not be cast to integer value as 'abc'` / `Port out of range 0-65535` escaping these paths; focused tests, full suite `PATH="$PWD/.venv/bin:$PATH" python -m pytest -q` -> `EXIT=0`, and gate `PATH="$PWD/.venv/bin:$PATH" procoder check` -> `EXIT=0`, `procoder gate: 7 clean, 0 unformatted, 0 unchecked, 0 out of scope, 219 hygiene finding(s) (0 blocking)`.
