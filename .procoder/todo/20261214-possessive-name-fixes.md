# feat(glossary): possessives match glossary names; name-part fixes the reviewer can overrule (port 6 of #117)

Status: closed 2026-12-15
Created: 2026-12-14
Type: code
Assigned: coder@cmd-deepseek (code-coder2)
Reason: #117 port order, item 6, from the SaxxyToo fork.
Issue: XenaRathon/DubTitlerr#117
Owns: glossary.py, repair.py (the name-part fix path only), tests/test_glossary.py (additions), tests/test_repair_name_parts.py (new, or additions to the existing repair tests), tests/fixtures/ (one new possessives fixture), CHANGELOG.md (one [Unreleased] line), .procoder/todo/20261214-possessive-name-fixes.md (Result only)
Checkout: /home/xena/work/code/DubTitlerr-possessive, branch `feat/possessive-name-fixes`, from origin/main 1336100

## Description

**Source:** the fork's commits `64b318b` (token hard_fixes match possessives: `glossary.py` +29, fixture `frieren_s01e27_possessives.ass`, `test_glossary.py` +134), `d42b50a` (fork #66) and `58ff2bb` (name-part review fixes, `test_repair_name_parts.py` +81). Fetch with `git fetch --no-tags https://github.com/SaxxyToo/DubTitlerr main`; never create or keep a tag. Freebuff's map is in `/home/xena/work/code/DubTitlerr-saxxy-research/.procoder/todo/20261214-fork-port-map.md`, item 2.

Today ours only strips possessives and evidence. Reimplement on our main; don't copy their layout:

1. **Possessives match:** a glossary hard fix for `Frieren` also fixes the ASR form in `Frieren's`, `Frierens'` and `Frieren’s` (curly apostrophe), keeping the suffix exactly as written. No match inside a longer word.
2. **Name-part fixes:** when a fix touches part of a multi-word name, the review UI or decision can overrule it, as in the fork. Fit our existing review and decision model; read how `repair.py` and the review server record decisions today, and cite file:line.
3. **Tests:** port the fork's cases (with the possessives fixture, under our fixtures layout), plus our own:
   - curly and straight apostrophes;
   - a plural possessive;
   - no false match inside a longer word;
   - an overrule that sticks across a re-run.
4. **Credit:** commit trailer `Co-authored-by: SaxxyToo` with their GitHub noreply address if their commits use one (otherwise the name only, and say so), and one CHANGELOG [Unreleased] line naming the fork.

Run the full suite and the gate with `.venv/bin` first on PATH. Commit on the branch, and don't push.

## Acceptance criteria

- [x] Hard fixes match possessive forms (straight/curly apostrophe, plural possessive) keeping the suffix, never inside longer words (tests); fork test cases ported with the fixture.
- [x] Name-part fixes are overrulable through our existing decision model, and an overrule persists across re-runs (tests; file:line of the decision path cited).
- [x] SaxxyToo credited; full suite and gate pass (pasted); `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

<!-- close-gate:begin sha256=74c7034d2a61bdd0393cc5911daea844383ea8c9ecfb54e2c527f0f721f88291 -->

Head: d750771ed5f3bbc6f06f5e2d4a6e45a03c5d0e35
Criteria sha256: 8cf62d2b31764cf5f4fba358c8b69d75b53e541b0f6a797c4443b51fb8e40175

- reviewer: code-reviewer3; review_sha 215d57f1caa1445ca187c35a99935621f401d359; verdict PASS; file /home/xena/work/code/.team/reviews/20261214-possessive-name-fixes/reviewer-215d57f.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info
- critic: critic; review_sha 4d4c66b30f94a4eacbfe1cd6665a3f06acfe7e06; verdict PASS; file /home/xena/work/code/.team/reviews/20261214-possessive-name-fixes/critic-4d4c66b.json; findings: 0 blocker, 0 should-fix, 1 nit, 2 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49446491905/job/152208897398 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49446491905/job/152208896849 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49446491905/job/152208897269 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/152209100604                         |
| github-advanced-security        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49446501516/job/152208932937 |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49446496260/job/152208905056 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49446496260/job/152208905358 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49446496260/job/152208905436 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49446496260/job/152208905528 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49446496260/job/152208905343 |

<!-- close-gate:end -->

## Result

**Outcome: done.** Committed as b01ac04 on `feat/possessive-name-fixes`, not pushed. Fork commits inspected after `git fetch --no-tags https://github.com/SaxxyToo/DubTitlerr main` (no tags created or kept): `64b318b` (possessive token hard_fixes), `d42b50a` (merge PR #66), `58ff2bb` (name-part review fixes; already an ancestor of our `origin/main`, so its code and tests were present).

**What changed**

- `glossary.py`: added `_POSSESSIVE_RE` and `_fix_possessive` (`glossary.py:340,343`) and taught `_fix_token` (`glossary.py:376`) to try the exact-token map first, then match singular/plural possessive forms (`'s`, `’s`, `s'`, `s’`) and reattach the suffix byte-for-byte; no bare plural or match inside a longer word.
- `tests/test_glossary.py`: ported the fork's possessive cases (straight and curly apostrophes, plural possessive, case-insensitive stem, surrounding punctuation/quotes, bare plural/longer-word guards, exact-token and phrase-fix behaviour) and the E27 fixture replay. The fork's `publish_gate.glossary_mishears` assertion was adapted to assert the raw fixture lines carry `Freeran`/`Zeria` and the corrected lines do not, because `publish_gate.py` is not on `origin/main` yet (separate port item 1).
- `tests/fixtures/frieren_s01e27_possessives.ass`: new byte-for-byte fixture from the fork's three S01E27 lines.
- `tests/test_repair_name_parts.py`: added `test_a_name_part_overrule_is_recorded_by_the_review_server_and_sticks_across_reruns`, driving the real decision path: first repair queues `rejected_name_part`; `review_server.handle_decide(..., "force")` records the verdict; two further repair runs ship the forced wording without re-queueing it.
- `CHANGELOG.md`: one `[Unreleased] Fixed` line naming the SaxxyToo fork and `64b318b`.

**Name-part decision path (no `repair.py` change needed; 58ff2bb is already in main)**

- `repair.py:1447` loads the show's decision store per episode; `repair.py:1620` consults `decisions.lookup(orig, new)` before `accept_repair`; `repair.py:1707-1709` records a name-part refusal as `rejected_name_part`; `repair.py:1691` lets an applying verdict (`accept`/`correct`/`force`) bypass the judgement gate; `repair.py:1782` suppresses re-queueing when a human ruling exists; `repair.py:1325` rescues a forced/corrected card that the loop skips.
- Review UI/decision model: `review_server.py:155` offers `("force", "reject", "correct")` for `("repair", "rejected_name_part")`; `review_server.py:754` enforces the offered set; `review_server.py:764` records via `decisions.record` (`decisions.py:72`) and `review_server.py:773` saves (`decisions.py:303`); shared-page path `review_server.py:692`.
- `decisions.py:147` `lookup` matches the exact `(orig, proposed)` pair; `decisions.py:216` `forced_text` recovers the forced wording; `decisions.py:72/303` record/save it durably.

**Credit**

- Commit trailer: `Co-authored-by: SaxxyToo <198826566+SaxxyToo@users.noreply.github.com>` (noreply address from fork commit `64b318b`; the merge commit `d42b50a` used a personal address, so the noreply one is used).
- `CHANGELOG.md` `[Unreleased]` line names the SaxxyToo fork (`64b318b`).

**Evidence**

- **Red first:** `.venv/bin/python -m pytest -q tests/test_glossary.py tests/test_repair_name_parts.py` before the `glossary.py` edit → 7 failed possessive/fixture tests; the new persistence test passed (confirming 58ff2bb's decision plumbing was already live).
- **Green:** `.venv/bin/python -m pytest tests/test_glossary.py tests/test_repair_name_parts.py` → `86 passed in 0.38s`.
- **Full suite** (`.venv/bin` first on PATH): `.venv/bin/python -m pytest -p no:cacheprovider -o addopts="" -q` → `5425 passed in 302.72s`.
- **Gate** (`.venv/bin` first on PATH): `procoder check glossary.py tests/test_glossary.py tests/test_repair_name_parts.py tests/fixtures/frieren_s01e27_possessives.ass CHANGELOG.md` → `4 clean, 0 unformatted, 0 unchecked, 1 out of scope, 66 hygiene finding(s) (0 blocking)`, exit 0 (the out-of-scope item is the new fixture under the Owns line's `tests/fixtures/` directory). `procoder lint glossary.py repair.py tests/test_glossary.py tests/test_repair_name_parts.py` → `0 finding(s) (0 blocking)`.
- `git diff --stat origin/main...HEAD` lists only `glossary.py`, `tests/test_glossary.py`, `tests/test_repair_name_parts.py`, `tests/fixtures/frieren_s01e27_possessives.ass`, `CHANGELOG.md` and this task file (all in Owns).
- `git status` clean; `git log -1 --format=%B` carries the SaxxyToo co-author trailer.

**Escalations:** the fork's `test_e27_fixture_clears_the_gates_mishear_check` needs `publish_gate.py`, which is not yet on `origin/main` (separate port task 1); the fixture and corrected-mishear assertion are in place and the gate half can be added when `publish_gate` lands. `repair.py` needed no edit because `58ff2bb` is already in main history.

## Review

e50764e reviewer @ code-reviewer3: REJECT, verdict file reviews/20261214-possessive-name-fixes/reviewer-e50764e.json

Checked: HEAD is e50764e (matches REVIEW_SHA); criteria hash matches; `git diff --stat origin/main...HEAD` lists only Owns files. The possessive regex at `glossary.py:340` rejects longer words and bare plurals (tests at `tests/test_glossary.py:400-508` pass; 86 passed across that file and `tests/test_repair_name_parts.py`). The fork cases and E27 fixture are ported faithfully, with the `publish_gate` assertion adapted as described (no `publish_gate.py` on main). The name-part overrule path is live on main (`repair.py:1620`, `review_server.py:155,754`, `decisions.py:147,216`) and the new persistence test passes. `procoder lint` reports 0 findings.

- **P1 [should-fix] `.procoder/todo/20261214-possessive-name-fixes.md:56`**: commit `4cd5f5d`'s diff still contains a personal email address for the SaxxyToo credit, even though HEAD (`e50764e`) removes it from the current file. Because the branch history retains it, pushing or merging the branch would publish it; rewrite/squash the unpushed commits so the address is absent from every commit, keeping the SaxxyToo noreply trailer.

215d57f reviewer @ code-reviewer3: PASS, verdict file reviews/20261214-possessive-name-fixes/reviewer-215d57f.json

Re-checked: HEAD is 215d57f (matches REVIEW_SHA); criteria hash matches; `git log -p origin/main..HEAD | grep -ci 'saxlab\|michael'` is 0; history is b01ac04 plus 215d57f (task file only), so the reviewed code is unchanged. Targeted tests give 86 passed and `procoder lint` reports 0 findings. P1 is fixed.

4d4c66b critic @ critic: PASS, verdict file reviews/20261214-possessive-name-fixes/critic-4d4c66b.json

Checked: HEAD is 4d4c66b (matches REVIEW_SHA); the criteria hash matches; 215d57f..4d4c66b touches only this task file. `tests/test_glossary.py tests/test_repair_name_parts.py` → `86 passed`.

- **No personal data in history.**
  - The old commit 4cd5f5d is not an ancestor of HEAD, and no local or remote branch contains it.
  - `git log -p origin/main..HEAD` has no email address other than the GitHub noreply ones (author, and the SaxxyToo `Co-authored-by` trailer on b01ac04), and no IP or tailnet name.
  - The only private-looking strings are the `/home/...` checkout paths in the lead-written dispatch part of this task file, the same pattern as 35 task files already on main (I2).
- **False matches, probed directly** with `_fix_token` and keys `freeran`, `stork` and `it`:
  - `Freeran's`, `Freerans'`, `Freeran’s`, `Freeran's,` and `(Freeran's)` are fixed with the suffix kept.
  - Left alone: `Freeranish's` (longer word), bare `Freerans`, `Freeran's's`, `Freeran-'s`, `o'Freeran's`, `Freeran''s` and `Freeran’s’`.
  - The possessive path runs only after the exact-token lookup and only on a stem already in `token_fixes`. So a key can only fire on a possessive if it already rewrites the bare word, and contractions (`it's` with key `it`) add no new false-match class.
- [nit] N1 `glossary.py:340`: the `s'`/`s’` alternative also accepts a bare plural that ends a single-quoted span. With key `stork`, `‘storks’` becomes `‘Starks’`, though bare `storks` is correctly left alone, so the comment's "never a bare plural" doesn't hold at a closing quote. It's narrow (ASR text seldom single-quotes a plural of a hard-fix key), but a test pinning the chosen behaviour would document it.
- [info] I1: an all-caps possessive (`FREERAN'S`) is not fixed, because the suffix must be a lowercase `s`; the exact-token path is case-insensitive. This is a miss, not a false match.
- [info] I2: the dispatch part of this task file carries local `/home/...` checkout paths in a public repo's history. It isn't from this branch's code, and there's precedent on main, but it's the lead's call under the public-task-file rule.
