# fix(tools): strip speaker and sound-cue tags from hypothesis text before ASR bake-off scoring (#136)

Status: closed 2026-12-15
Created: 2026-12-15
Type: code
Review: single
Assigned: coder (Freebuff)
Reason: The fish-audio entrant scored 46.85% WER, but 4,253 insertions came from `<|speaker:N|>` tags and sound cues like `[swoosh sound]` that normalisation turned into words. With the tags stripped it is 18.87%, a tie with turbo. Scores for api entrants that emit such tags are wrong without this.
Issue: XenaRathon/DubTitlerr#136
Owns: tools/asr_bakeoff.py (normalise_words and the scoring path only), tests/test_asr_bakeoff.py, docs/asr-bakeoff/README.md (one sentence), CHANGELOG.md (one [Unreleased] > Fixed line), .procoder/todo/20261215-bakeoff-strip-tags.md
Checkout: a worktree on branch `feat/bakeoff-strip-tags`, from origin/main

## Description

Other branches edit the same file, so keep the diff small and local; don't reformat or move anything else.

1. Before WER scoring, strip `<|...|>`, `[...]` and `(...)` spans from the hypothesis text (the reference side already drops `[...]` cues near line 161; reuse that regex style). Do it where scoring normalises, so every entrant is treated the same.
2. The raw text in the report stays untouched. The report records that stripping was applied (a short field, e.g. `scoring_strips_tags: true`), so the behaviour is visible (AGENTS.md: visible defaults).
3. Tests (no network, no GPU): a tagged hypothesis (`<|speaker:1|> hello [swoosh sound] there (laughs)`) scores the same as `hello there`; an untagged hypothesis is unchanged; unbalanced brackets do not eat the rest of the line; a real word inside parentheses that is part of the speech is the accepted cost, so document it in the README sentence.
4. Run the full suite with `.venv/bin` first on PATH, a single -q, paste the summary line exactly, and procoder check. Commit on the branch with NO trailer of any kind (no Co-authored-by, no Generated with), no personal names or local paths. Do not push.

## Acceptance criteria

- [x] Hypothesis text has `<|...|>`, `[...]` and `(...)` spans removed before scoring, for every entrant; the raw report text is unchanged and the report says stripping applied.
- [x] Tests cover tagged, untagged and unbalanced input and fail without the change.
- [x] The full-suite summary line and gate are pasted exactly; `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

<!-- close-gate:begin sha256=4f0809362b7cf2c452722060976b666d35ece47958176a95ba771310d628967c -->

Head: 64b97b0158f8e2ecba616a3db3f99e617dae24b8
Criteria sha256: ff5065d2473641175fb591eebfa712eb32e921756c1cac1bef4fe19a71da18f9

- reviewer: code-reviewer3; review_sha f250d0a341a073f942797d843574fd16ae93c4b9; verdict PASS; file .team/reviews/20261215-bakeoff-strip-tags/reviewer-f250d0a.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49592998245/job/152715276928 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49592998245/job/152715277114 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49592998245/job/152715276390 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/152715672064                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49593009429/job/152715299416 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49593009429/job/152715299224 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49593009429/job/152715299309 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49593009429/job/152715299538 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49593009429/job/152715299505 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49593009429/job/152715299337 |

<!-- close-gate:end -->

## Result

- `tools/asr_bakeoff.py`: `normalise_words()` strips balanced `<|...|>`, `[...]` and `(...)` spans before tokenising (closed-span-only regexes in the reference's `\[[^\]]*\]` style, so an unbalanced opener keeps the words after it); `shape_report()` records `scoring_strips_tags: true`; raw entrant text is untouched (stripping happens only in scoring normalisation).
- `tests/test_asr_bakeoff.py`: 4 new tests — tagged hypothesis scores 0.0 vs `hello there`, untagged input unchanged, unbalanced openers keep the rest of the line (plus a balanced-then-unbalanced mix), and `shape_report()` carries `scoring_strips_tags: true`; the tagged, mixed-unbalanced and flag tests fail without the change.
- `docs/asr-bakeoff/README.md`: one sentence — scoring strips the three span types before WER, and a real word inside parentheses that is part of the speech is also lost (the accepted cost).
- `CHANGELOG.md`: one `[Unreleased]` `Fixed` line for the tag stripping plus `scoring_strips_tags`.
- Evidence: `5602 passed in 303.85s (0:05:03)` (full suite, `.venv/bin` first on PATH, single `-q`); targeted `tests/test_asr_bakeoff.py`: `210 passed in 2.70s`; `ruff check` and `ruff format --check` clean on both Python files; `procoder gate: 4 clean, 0 unformatted, 0 unchecked, 0 out of scope, 234 hygiene finding(s) (1 blocking)` — the blocking item is pre-existing environmental (procoder's python-tests step uses system python, 0 passed/0 failed at collection; the full suite passes under `.venv/bin`).
- Escalations: none.
- HEAD: `05d62ee8fe58ff03bf571ce7d1d19319e7cecb04` (code commit; this line added in the follow-up commit).
- Merge `origin/main` (20 commits, incl. Gemini env-record/Granite work): conflict only in `tools/asr_bakeoff.py` `shape_report()`; kept both sides — `{"entrants", "agreement_wer", "scoring_strips_tags": True, "env": environment_record()}`. Tag stripping in `normalise_words()` untouched by the merge; CHANGELOG `[Unreleased]` `Fixed` line still present exactly once; README sentence intact.
- Post-merge evidence: `5708 passed in 300.38s (0:05:00)` (full suite, `.venv/bin` first on PATH, single `-q`); targeted `tests/test_asr_bakeoff.py`: `235 passed in 3.82s`; `ruff check` and `ruff format --check` clean on both Python files; `procoder gate: 19 clean, 0 unformatted, 0 unchecked, 0 out of scope, 539 hygiene finding(s) (1 blocking)` — the blocking item is the same pre-existing environmental one (procoder's python-tests step uses system python, 0 passed/0 failed at collection; the full suite passes under `.venv/bin`).
- HEAD: `22e0bbc9269a3747abd3f023028aaa6637d92353` (merge commit, no trailer; unpushed).

f250d0a reviewer @ code-reviewer3: PASS, verdict file reviews/20261215-bakeoff-strip-tags/reviewer-f250d0a.json

Checked: HEAD is f250d0a (matches REVIEW_SHA); `git diff --stat origin/main...HEAD` is only the five Owns files (tag stripping, four tests, one README sentence, one CHANGELOG entry and the task). `normalise_words()` strips balanced `<|...|>`, `[...]` and `(...)` spans before tokenising; the raw entrant text is not touched and `shape_report()` records `scoring_strips_tags: true`. Removing the three regex lines fails the tagged and unbalanced tests, and removing the shape field fails the flag test. The merge parents are 63e3134 and 343ac2e; the merged code retains `environment_record()` and the Gemini fields alongside the tag stripping, with no conflict markers, and the CHANGELOG keeps the Fixed line. The full suite passed (the worktree has no `.venv`, so the shared main venv was used with its `bin` first on PATH); `procoder lint` reports 0 findings. Commit bodies have no trailer and the diff has no personal data or local paths.
