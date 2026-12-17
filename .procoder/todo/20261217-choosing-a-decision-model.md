# docs: a "Choosing a model" wiki page (speech, repair, decision) with the bake-off numbers

Status: closed 2026-12-17
Created: 2026-12-17
Type: code
Review: single
Assigned: coder2 (pi) drafts; writer seat runs documentation-writer and humanize after
Reason: maintainer, 2026-12-17: "all cloud based choices should be up to the user with whatever api key they have. we can list recommendations in the docs based on our bake-off results with the numbers to support each suggestion." The hosted decision default is being removed (OpenRouter withdrew inception/mercury-decide:free) in the Celeris provider PR; this page is where people choose.
Owns: docs/wiki/Choosing-a-Model.md (new; replaces the planned Choosing-a-Decision-Model.md, which must not be added), docs/wiki/Home.md (one link in its page list only), README.md (one row in the Documentation table only), CHANGELOG.md ([Unreleased], one line), .procoder/todo/20261217-choosing-a-decision-model.md (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-dmpage, branch `docs/choosing-a-decision-model`, from origin/main 3804242. Merges after the Celeris provider PR (it documents Celeris as a provider).

## Description

**Changed 2026-12-17 (maintainer): one page for choosing any model, with subsections for ASR (speech), repair and decision.** Name it docs/wiki/Choosing-a-Model.md. The existing docs/wiki/Choosing-an-ASR-Model.md stays as it is (many pages link to it): the ASR section of the new page summarises the speech choice and its numbers and links there for the detail. Add the One Piece and pooled ASR results from /home/xena/work/.team/handoffs/homelab-to-code-2026-12-17-onepiece-bakeoff-results.md and /home/xena/work/.team/handoffs/homelab-to-code-2026-12-17-pooled-lyricsfree.md (metrics only; the default faster-whisper large-v3-turbo int8 beam 7 stays; every alternative tied or lost; cloud speech backends are the user's choice with their own key). The repair section covers the repair backends and models DubTitlerr supports, the local default (REPAIR_BACKEND llamacpp, REPAIR_MODEL qwen3-4b-instruct) and any measured repair comparison in the repo (search docs/, the wiki and CHANGELOG; if there are no numbers, say what has been measured and that cloud choices are the user's, without inventing figures). The decision section is the content described below. README Documentation table and Home link the new page (replace the planned decision-page link).

Model it on docs/wiki/Choosing-an-ASR-Model.md (same register and structure). Sources, and only these: /home/xena/work/code/.team/research/board-audit-input/152-full.md (issue #152 and its result comments: the One Piece closed-caption answer key results, the @rule results), docs/glossary-bakeoff/PLAN.md, glossary_decision.py and decision_client.py at origin/main, and the Celeris task file /home/xena/work/code/DubTitlerr-celprov/.procoder/todo/20261217-celeris-decision-provider.md for the provider/key names it adds (CELERIS_API_KEY, celeris-1.1-decision).

The page covers:

1. What the decision model does (verify and acquire questions), that it is opt-in through the verify/acquire Connection, and that the default is local (VERIFY_MODEL qwen3:8b through a local backend). No hosted model is chosen for you; bring whichever key you have.
2. The providers that work and the key variable each reads: OpenRouter (OPENROUTER_JEV_API_KEY), CommandCode (COMMANDCODE_API_KEY, typesafe/jev), Celeris (CELERIS_API_KEY, celeris-1.1-decision, uses the rule-explicit question).
3. A results table from the 108-item One Piece answer key: accuracy, attested names of 34, plain words of 74, for every arm with published numbers, with the +-9 point uncertainty stated plainly (they are statistically tied), and the @rule finding (helps Celeris, hurts Jev). Recommendations each backed by a number: e.g. Celeris with the rule question for the fewest false matches and lowest cost; Jev for the most names caught. Name the test date and say models rotate (Mercury was withdrawn in December 2026).
4. A short "local models" note: a comparison of small open-weight decision models is planned; until then the local default stands.
   No real subtitle or dub lines, no personal data, no local paths. Facts only: every number must appear in the sources.

Gate: full suite (`PATH="$PWD/.venv/bin:$PATH" python -m pytest -q; echo EXIT=$?`, repo-hygiene tests read the wiki) and procoder check. Commit with no AI trailer; don't push.

## Acceptance criteria

- [x] docs/wiki/Choosing-a-Model.md exists with ASR, repair and decision sections (ASR linking the existing ASR page, which is unchanged), and its decision section says no hosted model is chosen by default, lists each working provider with its key variable, and gives the One Piece key results table with every number traceable to the sources and the uncertainty stated.
- [x] Each recommendation cites a number from the table; Home and README link the page; documentation-writer and humanize ran on it (writer seat, per page in Result); full suite and procoder check pass; diff --stat lists only Owns files.

## Evidence

<!-- close-gate:begin sha256=07efc1da28e114f8cf57d830108b7559a18dee97980199471455d08c2d7a55cf -->

Head: d1c9a1fa71a9933c8ac07efa452d5b5531118e22
Criteria sha256: 6aa477b1a076b4c932b3dd8dfaa5232d84080b9c5bfa7ef75c2da8cc4711d51c

- reviewer: coder3; review_sha 5146f8fec009b0f5fba47ff586a74e21de021ecf; verdict PASS; file /home/xena/work/code/.team/reviews/20261217-choosing-a-decision-model/reviewer-5146f8f.json; findings: 0 blocker, 0 should-fix, 0 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50175539861/job/154734569535 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50175539861/job/154734569456 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50175539861/job/154734569194 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/154734843705                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50175545277/job/154734581583 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50175545277/job/154734580955 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50175545277/job/154734581618 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50175545277/job/154734581551 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50175545277/job/154734581575 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50175545277/job/154734581509 |

<!-- close-gate:end -->

## Result

Content commit: 26e5b5c7eda055fbd807866235640c1ada246644 (branch `docs/choosing-a-decision-model`, not pushed). Draft complete; the writer seat's documentation-writer and humanize passes remain for the writer.

### What changed

- `docs/wiki/Choosing-a-Model.md` (new) — one understanding-oriented page with an at-a-glance table and sections for speech recognition (ASR), repair, and glossary decisions. Covers the One Piece S23E09 and pooled Kaguya + One Piece ASR results, the repair backends/models and the 107-verdict repair comparison plus the 2026-09-01 anchored bake-off, and all decision-model content from the earlier draft; `Choosing-a-Decision-Model.md` was not added. Links `Choosing-an-ASR-Model.md`, which is unchanged.
- `docs/wiki/Home.md` — one row in the Start here page list linking `Choosing-a-Model.md`.
- `README.md` — one row in the Documentation table linking the wiki `Choosing-a-Model` page.
- `CHANGELOG.md` — one line under `[Unreleased]` → `### Added` naming the page.
- Task file — carried the maintainer's updated Description and applied `procoder format` (mechanical); this Result added.

### Evidence

- **ASR facts.** One Piece S23E09 results (exact full/lyrics-free WER, bootstrap verdicts, 510 cues / 2,394 words / 49 song cues / 307 words / 2,087 lyrics-free words, Gemini addendum) from the 2026-12-17 One Piece S23E09 ASR handoff. Pooled lyrics-free and full tables (13,563 / 16,081 words, 2,000 paired resamples, exact errors/WER/diffs, Kaguya lyrics-free figures, caveats) from the 2026-12-17 pooled lyrics-free handoff. No numbers added beyond those two files; no transcript or subtitle text copied.
- **Repair facts.** Local default `REPAIR_BACKEND=llamacpp`, `REPAIR_MODEL=qwen3-4b-instruct` at `repair.py:171,177`; the 107-verdict One Pace table (Q8_0, all models, hit/trap/wrong/s per line) and the three unjudged candidates from `docs/superpowers/specs/2026-08-31-public-beta-design.md:342-371`; the 2026-09-01 anchored bake-off (four candidates, zero hallucinations / drops / verbatim imports) and the 59/90 vs 43/90 unanchored result from `repair.py:158-171`; test-before-switch tooling from `docs/wiki/How-To-Guides.md:311-345`. No measured hosted-repair comparison exists in the repo, and the page says so.
- **Decision facts.** 108-item One Piece key table and caveats (`34`/`74`, ±9 points, 50/50/9, 7 arms, 404 arms, $0.004/$0.042 and latency) and `@rule` table/findings from `research/board-audit-input/152-full.md:59-96`; the 400-item run figures from `152-full.md:5-25,48-57`; verify/acquire questions, defaults and sent fields from `glossary_decision.py:9-30,63-97,162-163,265-274`; providers/key variables/model ids from `decision_client.py:47-70` and the Celeris task file lines 16-27; Celeris usage sentence added per the lead note and cited as **maintainer's Celeris usage dashboard, 2026-12-17**; PLAN.md for the Celeris/answer-key background.
- **Verification.** `PATH="$PWD/.venv/bin:$PATH" python -m pytest -q` (full suite) → `EXIT=0`; `procoder check` → `procoder gate: 5 clean, 0 unformatted, 0 unchecked, 0 out of scope, 2 hygiene finding(s) (0 blocking)`; no `Choosing-a-Decision-Model` references remain. `git diff --stat` lists only Owns files.

### Writer passes

Reader: a DubTitlerr user choosing a speech, repair or decision model. Page type: explanation. Applied to `docs/wiki/Choosing-a-Model.md`; the README and Home link rows were checked and left as they are (one row each, link target `Choosing-a-Model`).

- **documentation-writer:** kept the page's structure (at-a-glance table, ASR, repair, decisions). Split the long Celeris recommendation into the accuracy comparison plus separate cost and speed sub-bullets, so the dollar and latency figures can be found at a glance. Added a "Still being measured" subsection under repair with the DeepSeek placeholder, and rewrote the Local models subsection in the decision section to carry the open-weight placeholder (Kev-4B, h2o-lightning-4b, d1-2B, Laya, Clef-Flash, Wald-4B). No number, caveat, source or link was removed or added.
- **humanize:** docs profile. Removed the bold lead-in and the dash splice in the One Piece small-episode paragraph and the pooled caveats paragraph (the dash now a comma pair), and changed the three backend list separators from dashes to colons. Tables and the bold-term provider bullets were left alone. No claims added.
- **Review nits (reviewer-6a9f03a):** F1 the one-cent figure is now attributed to the maintainer's Celeris usage dashboard (about 1,070 requests, 230,000 tokens, about one cent); F2 "lowest published cost" and "lowest cost" now read "lowest cost among the paid arms"; F3 the "inside the ±9-point interval" sentence now says the 95% intervals overlap and no arm is significantly better than another. Wording only.
- **Review nit (reviewer-b9e55c7 F1):** the dashboard sentence now reports the balance at $4.99 of $5.00 (rounded to the cent) with about 1,070 requests and 230,000 tokens, and the roughly $0.001 cost at the published price (about a tenth of a cent per 1,000 decisions). Wording only.

### Escalations

- None. Criterion for documentation-writer and humanize is left for the writer seat as instructed.

### Review verdicts

- 6a9f03adc0f6aa53c7fc6e2c1a93597919e2eeb0 reviewer @ code-reviewer: PASS
- b9e55c7fcc6cccf717b3e9023ba3e7e741c30e38 reviewer @ code-reviewer: REJECT
- 8d150a51ee947b80a83d84faa6388f43c1797859 reviewer @ code-reviewer: PASS
- c1022954d0d8c105d2ef556c95050250699c0b91 reviewer @ freebuff: REJECT
- 5146f8fec009b0f5fba47ff586a74e21de021ecf reviewer @ coder3: PASS

### Round 4

- Merged `origin/main` (Celeris production provider) and resolved `CHANGELOG.md` keeping both sides' `[Unreleased]` lines (Celeris provider entry and the "Choosing a model" page entry); no conflict markers. Merge commit: 433fdeadd41213ca22e7288f29fda2a55807309c.
- Checked the page against main: no hosted decision-model default, Celeris via `CELERIS_API_KEY`/`celeris-1.1-decision` with the rule-explicit verify question, Mercury gone, Jev kept. No statement needed changing.
- Filled the repair results at the One Piece closed-caption section: baseline 17.21% / 10.45% (105 targets); DeepSeek v4.1-flash reasoning off 17.54% / 10.83% (+0.33 pt, 95% interval above 0; 24/27 accepted, 0 failures, about $0.003, 70 s); reasoning on 53% failed at max_tokens 1024 and 17% still failed at 8192 (about $0.14, 23 min, same tie); local qwen3-4b-instruct 17.67% / 10.97% (+0.46 pt; 23/24 accepted, 0 failures, 15 s); stated that no repair model beats no repair on this measure and why, that a name-level score is being added, and the `REPAIR_EXTRA_BODY` reasoning-off fields with the `repair.py` truncation log message. No provider recommended.
- Left the local decision-model "results pending" line as it was.
- Verification: full suite `PATH="$PWD/.venv/bin:$PATH" python -m pytest -q; echo EXIT=$?` → `EXIT=0`; `procoder check` → `procoder gate: 2 clean, 0 unformatted, 0 unchecked, 0 out of scope, 5 hygiene finding(s) (0 blocking)`; the Evidence section is empty.

### Round 5

- Fixed reviewer F1 at `docs/wiki/Choosing-a-Model.md` lines 118-119: replaced "the repository has no measured comparison of hosted repair models" with "the One Piece comparison below includes a hosted model", keeping the cloud-choice wording and naming no recommended provider or default. Checked the rest of the page for sentences the One Piece table contradicts; none remained.
- Verification: full suite `PATH="$PWD/.venv/bin:$PATH" python -m pytest -q` → `EXIT=0`; `procoder check` → 0 blocking; the Evidence section is empty.
