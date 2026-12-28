# fix(repair): possessive and hyphenated forms of a known name are not new names (#228)

Status: open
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

- [ ] Possessive and hyphenated forms of a known name are accepted; an unknown name in either form is still rejected, with tests.
- [ ] No other guard changes.
- [ ] `name-run-5/` holds a rescore with no model calls, with pooled and per-episode figures against run-4.
- [ ] `procoder check` and the Python suite pass.

## Evidence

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
