# feat(tools): rule-explicit question framing (@rule) for the glossary bake-off decision arms

Status: closed 2026-12-17
Created: 2026-12-17
Type: code
Review: single
Assigned: coder (pi)
Reason: the CC-track answer key showed Celeris misses partial names and spelling variants and the Jev-style arms over-match common words. The maintainer's rule (2026-12-16): a given or partial name of a candidate counts as a match; a common word or a truncated prefix that is not a name part does not. This framing states that rule in the question, to measure whether the arms follow it when told (maintainer request, 2026-12-17).
Owns: tools/glossary_bakeoff.py, tests/test_glossary_bakeoff*.py, docs/glossary-bakeoff/PLAN.md (one short paragraph), CHANGELOG.md ([Unreleased], one line), .procoder/todo/20261217-glossary-rule-framing.md (Result only)
Checkout: a worktree of this repo, branch `feat/glossary-rule-framing`, from origin/main 055c9f2

## Description

Add a third framing next to v1 and `@v2`: `<decision arm>@rule` (for example `celeris@rule`, `jev@rule`, `jev-openrouter@rule`), built like `@v2` in `resolve_arm` / `ARM_CHOICES`, framing value `"rule"`, rows carrying the full arm name and `"framing": "rule"`.

1. **Question shape = v1, not v2.** The verify question is v1's: one `choice` over the candidate titles c1.. PLUS the `none` option (`glossary_decision.NONE_OPTION`), parsed exactly as v1 parses it (none -> canonical ""). Only the instruction text changes. Do not touch `glossary_decision.py` (production's v1 question stays as it is).
2. **Frozen instruction** (a module constant `RULE_INSTRUCTION`, used verbatim, formatted with show and term):
   'A term was mined from the English dub of "{show}". Pick the candidate wiki page that the term "{term}" names. The term names a candidate when it is that candidate's full name, a part of it (a given name, a surname, or one word of a longer name or title), or a spelling variant of one of those. A common word that only appears in or resembles a candidate's name does not name it, and neither does a shortened word that is not itself a name part. Choose "none" if the term names no candidate.'
3. **Scope:** verify items only, decision arms only (choice arms; a Span-style arm with `@rule` is refused with a clear argparse error, like `--explain` on non-Celeris arms). Acquire items under `@rule` are skipped and counted, as `@v2` does. `--explain` works with `celeris@rule`.
4. **Resume:** `@rule` rows never collide with v1 or v2 rows for the same item (different arm name; check the resume key).
5. **Tests (RED first):** `resolve_arm("celeris@rule")` and `"jev@rule"`; the request body for one verify item has the v1 criteria including none and exactly the frozen instruction; a none answer parses to canonical ""; a non-decision base and a span arm are refused; acquire items are skipped; resume keys differ from v1. Use the existing fake decision client in the tests; no network.
6. Docs: one paragraph in docs/glossary-bakeoff/PLAN.md (what @rule is, that it is reported next to v1, not instead); one CHANGELOG [Unreleased] line.

Gate: the full suite (.venv/bin first on PATH, single -q), ruff, procoder check. Commit with no AI trailer; don't push.

## Acceptance criteria

- [x] `<decision arm>@rule` resolves for choice decision arms, asks the v1 verify question (candidates plus none) with exactly RULE_INSTRUCTION, parses as v1, and is refused for span and non-decision arms.
- [x] Acquire items are skipped under @rule, --explain works with celeris@rule, and @rule rows never resume from v1 or v2 rows.
- [x] Tests written RED first cover the above with no network; the full suite, ruff and procoder check pass; glossary_decision.py is unchanged; PLAN.md and CHANGELOG each get their short entry.

## Evidence

<!-- close-gate:begin sha256=156d2bf7602605f3a4b1db1efe52cd40710ff27b4fc214cc9034bb6a01d45f68 -->

Head: 835410ceae45147b6c6bf672a7d7435893d10da5
Criteria sha256: 00e2157b9ae2e1fd66f3f408dc13dc76c28f03b91879b22e4f36e1c74ce19379

- reviewer: freebuff; review_sha 5618920b96cc2e3c5eb53b6a61d0ae15d96c353d; verdict PASS; file /home/xena/work/code/.team/reviews/20261217-glossary-rule-framing/reviewer-5618920.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50096267479/job/154455717864 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50096267479/job/154455718646 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50096267479/job/154455718616 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/154456313498                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50096349223/job/154455979586 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50096349223/job/154455981327 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50096349223/job/154455980627 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50096349223/job/154455980073 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50096349223/job/154455980518 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50096349223/job/154455980248 |

<!-- close-gate:end -->

## Result

Implemented and committed on `feat/glossary-rule-framing` at HEAD `73d1dcbf757097f200fcd7a2cc7251775749f1d3` (no AI trailer, not pushed).

### What changed

- `tools/glossary_bakeoff.py`: added `RULE_SUFFIX` / frozen `RULE_INSTRUCTION`; `resolve_arm` builds `<choice decision arm>@rule` with framing `"rule"`, refuses Span and non-decision arms; `@rule` uses the v1 verify question (candidates + `none`) with only the instruction replaced and parses exactly as v1; acquire items are skipped and counted as not applicable; `--explain` works on `celeris@rule`; rows carry the full arm name and `"framing": "rule"` (distinct resume key from v1/v2).
- `tests/test_glossary_bakeoff.py`: new tests for `@rule` resolution, refusals, frozen question with none, none -> canonical `""`, acquire skipping, resume non-collision with v1/v2, and `--explain` on `celeris@rule` (existing fake clients, no network).
- `docs/glossary-bakeoff/PLAN.md`: one paragraph on `@rule`, reported next to v1 and `@v2`.
- `CHANGELOG.md`: one `[Unreleased]` entry for the `@rule` framing.

### Evidence

- RED first: `PATH="$PWD/.venv/bin:$PATH" python -m pytest tests/test_glossary_bakeoff.py -q -k "rule or RULE"` failed 7 new tests before implementation (`SystemExit: 2` invalid choice `celeris@rule`); after implementation the same selection passed 13 tests.
- Full suite: `PATH="$PWD/.venv/bin:$PATH" python -m pytest -q` exited 0.
- Ruff: `PATH="$PWD/.venv/bin:$PATH" ruff format --check tools/glossary_bakeoff.py tests/test_glossary_bakeoff.py` -> `2 files already formatted`; `ruff check ...` -> `All checks passed!`.
- Gate: `PATH="$PWD/.venv/bin:$PATH" procoder check` -> `procoder gate: 4 clean, 0 unformatted, 0 unchecked, 0 out of scope, 168 hygiene finding(s) (0 blocking)` (exit 0).
- `git status` showed only the four owned files changed; `glossary_decision.py` is untouched.
- Commit: `73d1dcbf757097f200fcd7a2cc7251775749f1d3` — `20261217-glossary-rule-framing: rule-explicit @rule framing for choice decision arms`.

### Escalations

None.

## Review

5618920 reviewer @ freebuff: PASS

No findings.
