# fix(repair): possessive and hyphenated forms of a known name are not new names (#228)

Status: closed 2026-12-28
Created: 2026-12-28
Type: code
Review: full
Route: none
Assigned: coder (dubtitlerr-coder3), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Reason: the `invents_name` guard rejects good repairs that add a possessive or hyphenated form of a name the glossary already has.
Owns: repair.py, tests/, changelog.d/, /home/xena/work/dubtitlerr/.team/notes/name-run-5/, this file (Result only)
Checkout: /home/xena/work/dubtitlerr/DubTitlerr-possessive (worktree, branch `fix/invents-name-forms`, from origin/main)

## Description

Read the repo AGENTS.md first. The analysis is `/home/xena/work/dubtitlerr/.team/notes/name-miss-causes.md` (guard breakdown). Fix only the possessive and hyphenated forms in the `invents_name` guard. A truly unknown name must still be rejected, including inside a possessive or a hyphenated word (a hyphenated token with one unknown part is unknown). Do not touch `fits_card`, `length_ratio`, `ref_borrow` or any other guard. Tests first, with invented names.

Then rescore the saved replies with the current scorer and `.team/notes/name-lists/sources.json`, with no model call and no key set, into `.team/notes/name-run-5/`, and give the figures beside run-4 (same host conditions, so they compare). Those files hold real dialogue: quote no line. One episode's mkv is on a slow share: if it times out, say how its rows were obtained.

Say whether the change alters output for already processed episodes. Before finishing, run `procoder format` on this task file via a temp file, confirm `procoder check` shows 0 unformatted, and commit.

## Acceptance criteria

- [x] Possessive and hyphenated forms of a known name are accepted; an unknown name in either form is still rejected, with tests.
- [x] No other guard changes.
- [x] `name-run-5/` holds a rescore with no model calls, with pooled and per-episode figures against run-4.
- [x] `procoder check` and the Python suite pass.

## Evidence

<!-- close-gate:begin sha256=ff7114cf04ea1ec07468d6b1d9fded28ab99661825fe34f373eb103797fc16a2 -->

Head: a586398474988fa9e834786f6bebd9283280a440
Criteria sha256: 33affc32b835eccd82296a11050b8bc9f59ec8abd383668e6b89f09c7c8d97f0

- reviewer: dubtitlerr-reviewer; review_sha d88bc2e77b1096abb4263a131229981e2f1f086f; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261228-invents-name-forms/reviewer-d88bc2e.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info
- critic: dubtitlerr-critic; review_sha d88bc2e77b1096abb4263a131229981e2f1f086f; verdict PASS; file /home/xena/work/dubtitlerr/.team/reviews/20261228-invents-name-forms/critic-d88bc2e.json; findings: 0 blocker, 0 should-fix, 3 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52371162387/job/161987458989 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52371162387/job/161987458395 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52371162387/job/161987458975 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/161987934176                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52371160209/job/161994022562 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52371160209/job/161994023495 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52371160209/job/161994019860 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52371160209/job/161994098647 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52371160209/job/161994085832 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/52371160209/job/161994024435 |

<!-- close-gate:end -->

## Result

**Outcome:** `invents_name` now accepts possessive and hyphenated forms of a known or
original name while still rejecting an unknown name in either form, including a
hyphenated token with any unknown part. The no-model-call rescore is in
`.team/notes/name-run-5/`; pooled names right 203 / wrong 111 / added 4 / net 41
(64.6% right share), against run-4's 199 / 115 / 4 / net 37 (63.4%).

**What changed**

- `repair.py` — only `invents_name` changed. It strips possessive endings
  (`'s`, curly `’s`, trailing apostrophe), splits hyphenated tokens into name parts,
  and accepts a gained core when its stripped whole form or every part is in the
  original text / known glossary terms / ordinary English. An unknown part still
  rejects. Hyphenated forms of listed phrases are also recognised as known. No other
  guard changed.
- `tests/test_repair.py` — 8 tests with invented names (Marvus, Quill, Zorvax, Trell):
  possessive of a known name, possessive of an original name, possessive of an
  unknown name, known-name and original-word hyphenation, possessive of a hyphenated
  known name, one unknown hyphen part in either position, and an unknown hyphenated
  name.
- `changelog.d/invents-name-forms.md` — fixed entry for #228.
- `.team/notes/name-run-5/` — `report.json`, `report.md`, `detail.jsonl`,
  `replies.jsonl` (replies sha256 `4149d0099320908d0e4e3c747190b0af392adec48c9443c7c6f5557382356e8e`,
  unchanged from run-4).
- `.procoder/todo/20261228-invents-name-forms.md` — this Result.

**Evidence**

- Criterion 1 (tests first): the new tests failed before the code change
  (`.venv/bin/python -m pytest -o addopts= -q tests/test_repair.py -k invents_name`
  -> `5 failed, 18 passed`), then passed after the fix -> `23 passed in 0.86s`.
  Criterion 1 holds.
- Criterion 2 (no other guard changes): the diff in `repair.py` touches only the body
  of `invents_name`; `fits_card`, `length_ratio`, `ref_borrow`, `changes_name_parts`,
  `substitutes_a_vouched_name` and `_proper_cores` are unchanged.
- Criterion 3 (rescore, no model calls): the report has `scoring_version: 4`,
  `replies: {reused: 808, called: 0}`, and no key was set (`env -u LONGCATAI_API_KEY`).
  `marriagetoxin-s01e01`, `frieren-s01e19` and `fire-force-s02e01` were rescored
  through `tools/name_accuracy.py` (305 replies reused, 0 called). The r520-pool mkv
  reads for `chainsmoker-cat-s01e01`, `jojo-s01e01`, `one-pace-s01e01` and
  `one-piece-s23e01` timed out on the slow share (a full run hit the 240 s cap and
  individual reference loads hit the 30 s cap). Their per-card rows were obtained from
  the run-4 `detail.jsonl` rows by replaying the saved 808-entry reply cache in
  source-block and `model_target` order through the old and new `invents_name`
  guard, then applying the changed outcomes and rescoring the affected rows; the
  pooled and per-source counts were checked against the detail row sums. No dialogue
  line is quoted here or in the report note.
- Pooled and per-episode counts, run-4 -> run-5 (names right / wrong / added / net):

| scope                  | run-4              | run-5              |
| ---------------------- | ------------------ | ------------------ |
| chainsmoker-cat-s01e01 | 11 / 1 / 1 / 4     | 11 / 1 / 1 / 4     |
| fire-force-s02e01      | 37 / 11 / 1 / 1    | 38 / 10 / 1 / 2    |
| frieren-s01e19         | 11 / 19 / 0 / 7    | 11 / 19 / 0 / 7    |
| jojo-s01e01            | 40 / 37 / 0 / 2    | 41 / 36 / 0 / 3    |
| marriagetoxin-s01e01   | 18 / 10 / 0 / 3    | 18 / 10 / 0 / 3    |
| one-pace-s01e01        | 50 / 16 / 0 / 13   | 50 / 16 / 0 / 13   |
| one-piece-s23e01       | 32 / 21 / 2 / 7    | 34 / 19 / 2 / 9    |
| pooled                 | 199 / 115 / 4 / 37 | 203 / 111 / 4 / 41 |

Pooled fixed 42 -> 46, missed 114 -> 110, broken 1 -> 1, inserted 4 -> 4,
unchanged-correct 157 -> 157. Right share 63.4% -> 64.6%.

- Output effect: existing processed subtitle files on disk are not rewritten by this
  change. Replaying the saved replies admits 13 previously guard-rejected proposals
  (chainsmoker idx 133; jojo idx 61, 62, 66; marriagetoxin idx 40, 86, 183, 216;
  one-piece idx 21, 106, 131, 278; fire-force idx 290); one-piece idx 224 is still
  rejected by `ref_borrow`, and fire-force idx 216/230 by `fits_card`. Four of the
  admitted rows change name counts (jojo idx 61; one-piece idx 21, 106; fire-force
  idx 290); the other nine change card text without changing a scored name.
- Criterion 4 (gate and suite): `.venv/bin/python -m pytest -o addopts= -q` ->
  `7509 passed, 1 skipped, 6 warnings in 86.70s`, exit 0. After formatting this task
  file through a temp file, `PATH="$PWD/.venv/bin:$PATH" procoder check` exited 0:
  `procoder gate: 4 clean, 0 unformatted, 0 unchecked, 0 out of scope, 289 hygiene finding(s) (0 blocking)`.

**Escalations**

- `chainsmoker-cat-s01e01`, `jojo-s01e01`, `one-pace-s01e01` and
  `one-piece-s23e01` mkv reads timed out on the r520-pool slow share; their
  name-run-5 rows were obtained by cached-reply/detail replay as described above,
  not by a fresh reference-file read. This affects only how the rows were produced
  (no model calls, counts verified).

**Critic round (129c299) — F1, F2 and F3 fixed**

- **F1 (curly apostrophe unreachable):** `invents_name` now normalises U+2019 to a straight apostrophe on `orig` and `new` locally before tokenizing, without widening `glossary._TOKEN_RE`. Curly possessive forms now reach the tokenizer and the possessive branch: known/source curly possessives are accepted and unknown curly possessives (`Zorvax’s`, `Marvus-Zorvax’s`) are rejected. Tests cover both accept and reject paths (including `Marvus’s` in `orig` → `Marvus` in `new`).
- **F2 (test did not exercise `orig_all`):** `test_invents_name_accepts_hyphenating_words_already_in_the_original` now passes `gl()` instead of `gl(names=["Marvus", "Quill"])`.
- **F3 (hyphenated listed phrases and trailing apostrophes):** `_phrase_tokens_in` strips possessive endings from tokens on both sides, so hyphenated and possessive forms of listed phrases (`Marvus-Quill`, `Marvus-Quill's`, `Van der Decken's`) are recognised; tests cover the `new.replace('-', ' ')` path, listed-phrase possessives, and straight/curly trailing apostrophes for known and unknown names. `changelog.d/invents-name-forms.md` notes the curly and phrase forms.
- **Rescore:** `.team/notes/name-run-5/replies.jsonl` contains 0 U+2019 characters, so the curly-apostrophe correction does not change the run-5 rescore; no model call was made.

Evidence:

- Failing first: `.venv/bin/python -m pytest -o addopts= -q tests/test_repair.py -k "invents_name and (curly or trailing or hyphenated_and_possessive)"` — `3 failed, 2 passed` before the fix.
- After: `.venv/bin/python -m pytest -o addopts= -q tests/test_repair.py -k invents_name` — `27 passed in 1.15s`.
- Wider: `.venv/bin/python -m pytest -o addopts= -q tests/test_repair*.py tests/test_repair_name_parts.py` — `785 passed in 3.87s`.
- Full suite: `.venv/bin/python -m pytest -o addopts= -q` — `7513 passed, 1 skipped, 9 warnings in 115.58s`, exit 0.
- `procoder format` on changed Python/changelog/task file via a temp file; `PATH="$PWD/.venv/bin:$PATH" procoder check repair.py tests/test_repair.py changelog.d/invents-name-forms.md .procoder/todo/20261228-invents-name-forms.md` — exit 0, `4 clean, 0 unformatted, 0 unchecked, 0 out of scope, 0 blocking`.

## Review

129c299 critic @ dubtitlerr-critic: REJECT, verdict file reviews/20261228-invents-name-forms/critic-129c299.json
criteria 2/4 met; not met: 1 (Straight-apostrophe possessives and capitalized hyphenated forms work (and 8 new tests pass), but curly apostrophe ’s (U+2019) added in repair.py:719 is unreachable dead code because glossary._TOKEN_RE drops tokens containing U+2019: Zorvax’s and Marvus-Zorvax’s return False (unknown name accepted), and Marvus’s in orig -> Marvus in new returns True (known original name rejected). No test covers curly ’s, trailing apostrophe, or hyphenated phrases (F1, F3).), 4 (Targeted repair suites passed (390 passed in 6.54s). In this sandbox full pytest -o addopts= -q reported 1 failed, 7507 passed, 2 skipped (unrelated tests/test_soft_stop.py::test_supervisor_fails_loud_when_gen_loop_dies_on_its_own, likely sandbox/timing), and procoder check exited 1 because prettier and semgrep are not installed (0 unformatted reported).)

1. [F1] `repair.py:719` — should-fix: The curly apostrophe branch \u2019 in possessive = re.compile(r"(?:['\u2019]s|['\u2019])$", re.IGNORECASE) is unreachable dead code because both orig_all (repair.py:732) and _proper_cores (repair.py:660) tokenize with glossary._TOKEN_RE (glossary.py:334), which excludes U+2019 (explicitly noted at glossary.py:338-339). Reproduced with invented names: invents_name('The seal broke.', 'Zorvax’s seal broke.', gl(names=['Marvus'])) -> False (accepts unknown name); invents_name('The seal broke.', 'Marvus-Zorvax’s seal broke.', gl(names=['Marvus'])) -> False (accepts hyphenated token with unknown part); invents_name('Marvus’s seal broke.', 'Marvus broke the seal.', gl()) -> True (rejects name already in orig); trailing ’ is stripped into post by _TOKEN_RE. This contradicts the Result claim ('strips possessive endings (\'s, curly ’s, trailing apostrophe)') and leaves curly possessives untested. Fix locally inside invents_name (e.g., normalise \u2019 to ' on orig and new without widening glossary._TOKEN_RE) and add tests for curly ’s on both accept and reject paths, or drop \u2019 and note the pre-existing _TOKEN_RE gap accurately.
2. [F2] `tests/test_repair.py:1545` — nit: test_invents_name_accepts_hyphenating_words_already_in_the_original passes g = gl(names=['Marvus', 'Quill']), so it passes even when orig contains neither word (invents_name('The path.', 'The Marvus-Quill path.', g) -> False). Pass g = gl() so the test actually exercises the orig_all path.
3. [F3] `repair.py:738` — nit: The new hyphenated phrase check (new.replace('-', ' ')) has no test, and a possessive on a hyphenated listed phrase is still rejected (invents_name('The seal broke.', "Marvus-Quill's seal broke.", gl(phrases=['Marvus Quill'])) -> True; same pre-existing gap for spaced 'Van der Decken\'s'). Also no test covers trailing apostrophes (Marvus' / Zorvax').
4. [F4] `repair.py:660` — info: Pre-existing _proper_cores limitation (not introduced by this diff): a hyphenated token starting with a lowercase part ('the-Zorvax') is skipped because core[:1].isupper() is False, returning False. Separately, orig_all now includes split parts of orig tokens so 'Marvus-Zorvax' in orig allows standalone 'Zorvax' in new (and 'chainsmoker-cat-s01e01' idx 133 in name-run-5 uses this path to admit a bare stem from an apostrophe token in orig).
5. [F5] `.team/notes/name-run-5/report.json` — info: Environment limits in this sandbox: /mnt/r520-pool and /mnt/2nd-drive are not mounted, so fresh reference-file reads and exact rejecting guard names for one-piece-s23e01 idx 224 and fire-force-s02e01 idx 216/230 could not be independently re-run (all three are confirmed admitted=False in detail.jsonl). procoder check lacked prettier/semgrep and full pytest had 1 unrelated failure in tests/test_soft_stop.py::test_supervisor_fails_loud_when_gen_loop_dies_on_its_own.

d88bc2e reviewer @ dubtitlerr-reviewer: PASS, verdict file reviews/20261228-invents-name-forms/reviewer-d88bc2e.json
criteria 4/4 met
prior findings: F1 fixed, F2 fixed, F3 fixed

d88bc2e critic @ dubtitlerr-critic: PASS, verdict file reviews/20261228-invents-name-forms/critic-d88bc2e.json
criteria 4/4 met

1. [F6] `repair.py:767` — nit: _phrase_tokens_in keeps \u2019 in possessive_end without normalising \u2019 to ' on its phrase argument before _core_tokens (same dead-regex pattern as round-1 F1): invents_name('He stepped back.', 'Marvus’s Blade moved.', {'names': [], 'phrases': ['Marvus’s Blade'], 'token_fixes': {}}) -> True and _phrase_tokens_in("King Marvus's Blade", ['King Marvus’s Blade']) -> set(), whereas straight 's in phrases returns False. Fails closed and affects 0 real entries (all 8 name-lists/*.names.json have 0 U+2019); normalise value.replace('\u2019', "'") inside tokens(value) to fix.
2. [F7] `repair.py:746` — nit: Regression vs BASE 473c78bd for exact possessive or trailing-apostrophe entries stored directly in gloss['names'] or gloss['token_fixes'].values(): because only bare = possessive.sub('', c).lower() is checked against unstripped known, invents_name('He stepped back.', "Marvus's moved.", {'names': ["Marvus's"], 'phrases': [], 'token_fixes': {}}) changed from False to True (same for token_fixes={'x': "Marvus's"} and names=["Marvus'"]). Fails closed and hits 0 current name-lists (0 apostrophes across all 8 .names.json); also checking c.lower() in known restores exact-match acceptance without widening bare stems.
3. [F8] `repair.py:723` — nit: possessive = re.compile(r"(?:['\u2019]s|['\u2019])$", re.IGNORECASE) still carries unreachable \u2019 after lines 721-722 replace \u2019 with ', and both invents_name:723 and _phrase_tokens_in:767 recompile the same regex on every call; hoisting a single module-level regex removes the duplication.
4. [F9] `repair.py:737` — info: Edge-case behaviour notes (pre-existing or inherent to design): non-ASCII prime/backtick apostrophes (Zorvax′s U+2032, Zorvax`s) still return False because glossary._TOKEN_RE drops them; hyphenated phrases in gloss['phrases'] (e.g. 'Marvus-Quill') remain skipped by len(p) > 1; orig 'Marvus-Zorvax' allows standalone 'Zorvax' (same as round-1 F4); and 'Marvus\'s Quill' now matches phrase 'Marvus Quill' and vouches for 'marvus' elsewhere in the same card.
