# docs: name-level repair results on the Choosing a Model page

Status: closed 2026-12-18
Created: 2026-12-18
Type: code
Review: single
Assigned: coder2 (pi) - wrote the page's repair section
Reason: the name-level rescoring (PR #172 tool) gives the first real verdict on repair; the page's repair section currently says the name-level score is pending.
Owns: docs/wiki/Choosing-a-Model.md (repair section only), changelog.d/repair-name-results.md (new fragment), .procoder/todo/20261218-repair-name-results.md (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-repnames, branch `docs/repair-name-results`, from origin/main 262a998

## Description

In the repair section of docs/wiki/Choosing-a-Model.md, replace the "name-level score is being added" note with the name-level results below, keep the existing WER table, and explain the two lenses in one or two sentences each (WER cannot reward a correct name the captions spell differently; the name lens counts names against the episode's reference subtitle track and glossary). Numbers only: no provider is named as a recommendation or default (maintainer rule). Mention the tool: `tools/bakeoff.py --name-score`.

Name-level results (fixed / broken / inserted / net, net = fixed - broken - inserted; three sources with a glossary and an English ASS reference track):

- Frieren S01E19: local qwen3-4b 6/0/5/+1; DeepSeek v4.1-flash (reasoning off) 7/0/0/+7; LongCat-2.5 (thinking off) 7/0/3/+4.
- Fire Force S02E01: local 9/0/7/+2; DeepSeek flash 10/0/1/+9; LongCat 11/0/2/+9.
- One Piece S23E09: local 1/0/9/-8; DeepSeek flash 2/0/9/-7; LongCat 4/0/10/-6. Caveat: this episode's caption track spells almost none of the glossary names the glossary way, so its rows can't credit correct repairs; treat them as uninformative.
- Pooled, Frieren + Fire Force: local 15/0/12/+3; DeepSeek flash 17/0/1/+16; LongCat 18/0/5/+13.
- No model broke a correct name in any episode.
  Also add LongCat-2.5 to the WER table: One Piece 17.34 % / 10.59 %; Frieren 7.31 %; Fire Force 13.71 %; and the Frieren and Fire Force WER rows for all arms: Frieren baseline 6.99, local 6.79, DeepSeek flash 6.71, LongCat 7.31; Fire Force baseline 13.62, local 13.85, DeepSeek flash 13.22, LongCat 13.71 (pooled WER: every arm ties no repair). Timing per episode: local 15-18 s, DeepSeek flash 70-90 s (about $0.002-0.003), LongCat 3-4.5 min.
  Add a fragment changelog.d/repair-name-results.md (format in changelog.d/README.md), under ### Changed.

Gate: full suite (`PATH="$PWD/.venv/bin:$PATH" python -m pytest -q; echo EXIT=$?`) and procoder check. Commit with no AI trailer; don't push. Leave the Evidence section empty.

## Acceptance criteria

- [x] The repair section shows the WER table with all four arms on the three sources and the name-level table exactly as given, explains both lenses and the One Piece caveat, and names no provider as a recommendation or default.
- [x] A changelog.d fragment is added; CHANGELOG.md is untouched.
- [x] Full suite and procoder check pass; diff --stat lists only Owns files.

## Evidence

<!-- close-gate:begin sha256=e3aee7201713e56b962bed79f905076eafd7927fcf08495f15cd49ec8935d8ef -->

Head: 339a9c918d8ddf89368cead450fe1359f6ae97dc
Criteria sha256: 54e290f60a41afcc5b5c57fba336a3944dc04aea00e43534382b616cdcd38352

- reviewer: freebuff; review_sha 5603ce33086e2c08ac373461668ff3945b5519db; verdict PASS; file /home/xena/work/code/.team/reviews/20261218-repair-name-results/reviewer-5603ce3.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50203671307/job/154830857189 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50203671307/job/154830856740 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50203671307/job/154830857190 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/154831049416                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50203672922/job/154830857860 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50203672922/job/154830857526 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50203672922/job/154830858569 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50203672922/job/154830858192 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50203672922/job/154830857731 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50203672922/job/154830857973 |

<!-- close-gate:end -->

## Result

Updated the repair section of `docs/wiki/Choosing-a-Model.md` only:

- Kept the existing repair comparison table and the reasoning-off/truncation instructions; expanded the WER results to Frieren S01E19, Fire Force S02E01 and One Piece S23E09 for the baseline, local qwen3-4b-instruct, DeepSeek v4.1-flash (reasoning off), DeepSeek v4.1-flash (reasoning on, max_tokens 1024) and LongCat-2.5 (thinking off), with the given WER values, pooled tie, and per-episode timings/costs.
- Replaced the pending name-level note with the name-level results table (fixed/broken/inserted/net), explained the WER and name lenses and the `tools/bakeoff.py --name-score` tool, included the One Piece caveat and "No model broke a correct name in any episode", and named no provider as a recommendation or default.
- Added `changelog.d/repair-name-results.md` under `### Changed`; `CHANGELOG.md` untouched.
- Verification: `PATH="$PWD/.venv/bin:$PATH" python -m pytest -q` → `EXIT=0`; `procoder check` → `procoder gate: 2 clean, 0 unformatted, 0 unchecked, 0 out of scope, 2 hygiene finding(s) (0 blocking)`; `git diff --stat` lists only Owns files. The Evidence section remains empty.

### Review verdicts

- 5603ce33086e2c08ac373461668ff3945b5519db reviewer @ freebuff: PASS
