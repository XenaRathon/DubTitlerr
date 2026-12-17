# feat(tools): a CC-track answer key for the glossary bake-off

Status: closed 2026-12-17
Created: 2026-12-16
Type: code
Review: single
Assigned: freebuff
Reason: the Celeris vs Jev glossary comparison (issue #152) has no gold labels, and model judges disagree. One Piece S23E09 has an embedded human English CC track whose spellings of names can serve as an answer key for the One Piece verify items whose term occurs in that episode. The maintainer's rule (recorded on #152): a term that is a name part of a candidate (given name, surname, one word of a longer title) or a spelling variant of it counts as a match; a common word or a truncated prefix that is not a name part does not.
Owns: tools/glossary_cc_key.py, tests/test_glossary_cc_key.py, docs/glossary-bakeoff/PLAN.md (one short paragraph), CHANGELOG.md (one line)
Checkout: a worktree on branch `feat/cc-answer-key`, from origin/main

## Description

Two subcommands in a new `tools/glossary_cc_key.py`, reading `items.jsonl` (from `glossary_bakeoff build-set`) and a CC subtitle file given by path:

- `derive --items items.jsonl --cc FILE.srt --show-prefix "One Piece" --out gold-cc.jsonl --unsure unsure.jsonl`: for each verify item of that show that has candidates and is not a no-call control, decide from the CC text only. Clean the CC first (drop `<i>` and other tags, music-note and bracketed sound-effect lines). A candidate is _attested_ when its full title, or one of its name parts (a word of 3+ letters that starts with a capital), occurs capitalised in the CC and the lowercase form of that word is not the way the CC mostly uses it. Then: exactly one candidate attested -> gold = that candidate (accepted set = every attested candidate); the term occurs in the CC only as an ordinary lowercase word and no candidate is attested -> gold = `none`; anything else (several conflicting candidates, only a sentence-initial capital, the term not in the CC at all, a near spelling variant with no attested candidate) -> `unsure`, written with the reason, never guessed. Every gold row records its basis (which CC word attested it) so it can be checked by hand.
- `score --items items.jsonl --gold gold-cc.jsonl --results FILE [FILE ...]`: for each arm in the results, over the gold items it answered: correct, wrong title, missed (said none where a title was right), over-matched (picked a title where none was right), n, and rates with Wilson 95% intervals; an arm's failed or missing rows count as a miss and are listed. Use the same row shape and canonical-answer convention as `glossary_bakeoff score` (reuse its helpers, do not copy them). Results files may contain explain-mode rows (an extra `explanation` field): ignore it.

The tool takes the CC path as an argument. IMPORTANT, public repo: never commit any real subtitle text, real episode lines or real CC content; tests use tiny synthetic fixtures only (made-up names and lines). The task file and the docs carry no local paths or personal data.

## Acceptance criteria

- [x] `derive` produces a gold row (accepted titles and a recorded basis) only when exactly the rules above hold, `none` gold for a term used only as an ordinary word, and writes every other case to the unsure file with a reason; it never guesses.
- [x] A name part or spelling variant of an attested candidate counts as a match (given name, surname, one word of a longer title); a common word or a truncated prefix that is not a name part does not; there are tests for each of these with synthetic names.
- [x] CC cleaning drops tags, music-note lines and bracketed sound cues before matching, and handles a sentence-initial capital without treating it as attestation on its own.
- [x] `score` reports correct / wrong / missed / over-matched per arm with Wilson intervals over the gold items, counts failed or missing rows as misses, and ignores an `explanation` field.
- [x] Tests first with RED lines; the full suite, `procoder check` and ruff pass; no real subtitle text anywhere in the diff.

## Evidence

<!-- close-gate:begin sha256=ad27237ae0c634198f8149a995009c3ec963c2d544e3c34048a4761ef08710c7 -->

Head: 3d578b50336e43d82f1f6942db9a2bd879ed9a1b
Criteria sha256: 0843265b8c766cd6315b220774c1a86d82957702e19e86bad0e1a1a910056d00

- reviewer: code-reviewer4; review_sha bc55c453594708338aad105f7a4e5a63ff83bb7c; verdict PASS; file /home/xena/work/code/.team/reviews/20261216-cc-answer-key/reviewer-bc55c45.json; findings: 0 blocker, 0 should-fix, 1 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49991986196/job/154097594434 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49991986196/job/154097594558 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49991986196/job/154097594039 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/154097828499                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49991991566/job/154097606738 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49991991566/job/154097607136 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49991991566/job/154097607139 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49991991566/job/154097607049 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49991991566/job/154097607273 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49991991566/job/154097607034 |

<!-- close-gate:end -->

## Result

1. What changed:

- `tools/glossary_cc_key.py`: new `derive` and `score` subcommands. `derive` cleans the CC track given by path (tags removed; music-note and bracket-only sound-cue cues dropped), selects the show-prefix verify items with candidates that are not no-call controls, attests candidates from full titles or 3+-letter capitalised name parts (capitalised away from sentence start, lowercase not the majority usage), applies the maintainer match rule (equal, name part, or spelling variant; common lowercase words and truncated prefixes do not match), writes gold rows with `gold_accept` and the attesting CC word in `basis`, writes gold `none` for an ordinary lowercase-only term, and writes every other case to the unsure file with its reason. `score` reuses `glossary_score`'s `load_items`, `load_results`, `row_pick` and `wilson`, ignores an `explanation` field, reports correct / wrong title / missed / over-matched counts and Wilson 95% interval rates per arm, and counts failed or missing rows as misses and lists them.
- `tests/test_glossary_cc_key.py`: 13 tests with synthetic names and lines only for CC cleaning, each match-rule case (given name, surname, word of longer title, spelling variant, truncated prefix, common word), lowercase majority, sentence-initial capital, conflicts, unsure reasons, selection filters, and scoring (failed/missing rows listed, explain field ignored).
- `docs/glossary-bakeoff/PLAN.md`: one short paragraph on the CC-track answer key.
- `CHANGELOG.md`: one line under `[Unreleased] > Added`.

2. Evidence:

- RED before implementation (stub module): `pytest tests/test_glossary_cc_key.py -q` -> 13 failed, one per test:
  `test_clean_cc_strips_tags_and_drops_music_and_bracketed_sound_cue_lines`, `test_music_and_bracket_lines_never_attest_a_candidate`, `test_full_title_or_given_name_or_surname_or_word_of_longer_title_is_a_match`, `test_spelling_variant_of_an_attested_candidate_is_a_match`, `test_truncated_prefix_that_is_not_a_name_part_is_not_a_match`, `test_common_lowercase_word_is_not_a_match`, `test_term_used_only_as_an_ordinary_lowercase_word_gives_gold_none`, `test_lowercase_majority_blocks_attestation`, `test_a_sentence_initial_capital_alone_is_not_attestation`, `test_several_attested_candidates_conflict_and_go_to_unsure`, `test_term_not_in_cc_and_near_variant_only_go_to_unsure`, `test_derive_skips_items_off_the_show_or_without_candidates_or_no_call_controls`, `test_score_counts_correct_wrong_missed_overmatched_and_lists_failed_or_missing` (all `NotImplementedError`).
- Focused tests: `PATH="$PWD/.venv/bin:$PATH" pytest tests/test_glossary_cc_key.py` -> `13 passed in 0.08s`.
- Full suite (`.venv/bin` first on PATH, single `-q`): `PATH="$PWD/.venv/bin:$PATH" pytest` -> `5951 passed in 312.16s (0:05:12)`.
- `procoder check` (with `.venv/bin` first on PATH): `procoder gate: 4 clean, 0 unformatted, 0 unchecked, 0 out of scope, 26 hygiene finding(s) (0 blocking)`, exit 0.
- Ruff: `PATH="$PWD/.venv/bin:$PATH" ruff check .` -> `All checks passed!`; `ruff format --check tools/glossary_cc_key.py tests/test_glossary_cc_key.py` -> `2 files already formatted`. (The whole-repo `ruff format --check .` still lists 17 pre-existing unformatted files outside this diff.) `git diff --check` clean.
- No real subtitle text in the diff: tests use made-up names and lines; the CC file is a path argument.

3. Escalations: none. No push made.

### Round 2 (review round 1 fixes F1-F7)

1. What changed:

- `tools/glossary_cc_key.py`: attestation is now about the term only: a candidate is attested when the term (or a safe spelling variant) occurs capitalised at a non-sentence-initial position in the CC with lowercase not the majority, and the term (or that variant) is a whole word of the title or the whole title (F2: no generic title word attests). Safe spelling variant (F1, F5): 6+ letters on both sides, edit distance at most 1 (at most 2 when both are 9+), in either direction; short words match only exactly. Multiple attested candidates all enter `gold_accept` with the best by candidate order as `gold` (F3). Gold `none` now also requires zero capitalised non-sentence-initial occurrences (F4). SRT parsing splits cues on timecode lines and drops cue index lines (F6). The near-variant scan skips function words and sentence-initial-only words (F7). Module docstring updated to the new rule.
- `tests/test_glossary_cc_key.py`: updated the old variant/lowercase-majority/conflict/common-word tests to the new rule and added synthetic tests for F1-F7 (unrelated near variants, generic title word, all attested candidates accepted, gold none with a mid-sentence capital, short variant Miroh/Miro, malformed SRT without blank lines plus empty CC, function-word near-variant scan), plus a 6+ safe-variant positive test.

2. Evidence:

- RED before implementation (`pytest tests/test_glossary_cc_key.py -q` on the old tool): 9 failed — `test_safe_spelling_variant_of_six_plus_letters_is_a_match`, `test_truncated_prefix_that_is_not_a_name_part_is_not_a_match`, `test_common_lowercase_word_is_not_a_match`, `test_all_attested_candidates_are_accepted`, `test_unrelated_near_variants_do_not_produce_gold`, `test_a_generic_title_word_does_not_attest_a_candidate`, `test_gold_none_requires_no_capitalised_mid_sentence_occurrence`, `test_short_spelling_variants_under_six_letters_are_not_gold`, `test_malformed_srt_without_blank_separators_does_not_join_cues_and_empty_cc`. The final F7 test also fails on the old tool (`derive` for Tomo with "Too late, he said." gave reason "near spelling variant 'Too' with no attested candidate").
- Focused tests: `PATH="$PWD/.venv/bin:$PATH" pytest tests/test_glossary_cc_key.py` -> `19 passed in 0.11s`.
- Full suite (`.venv/bin` first on PATH, single `-q`): `PATH="$PWD/.venv/bin:$PATH" pytest` -> `5957 passed in 311.74s (0:05:11)`.
- `procoder check` (with `.venv/bin` first on PATH): `procoder gate: 2 clean, 0 unformatted, 0 unchecked, 0 out of scope, 32 hygiene finding(s) (0 blocking)`, exit 0.
- Ruff: `PATH="$PWD/.venv/bin:$PATH" ruff check tools/glossary_cc_key.py tests/test_glossary_cc_key.py` -> `All checks passed!`; `ruff format --check tools/glossary_cc_key.py tests/test_glossary_cc_key.py` -> `2 files already formatted`; `git diff --check` clean.
- F5 note: under the lead's 6+ rule the review's short Miroh/Miro pair is unsure with a near-variant reason (both under 6 letters); the safe-variant fix is covered by the 6+ Marlowe/Marlow test.

3. Escalations: none. No push made.

### Round 3 (review round 2 fixes F8-F11)

1. What changed:

- `tools/glossary_cc_key.py`: the gold `none` branch now also requires `basis_word is None`, so a capitalised mid-sentence safe variant of the term goes to unsure instead of gold none (F8); when the attested basis is a variant that is not a name part of any candidate, the unsure reason names the variant. `_srt_blocks` marks any standalone numeric line before a timecode (also across blank lines) as a cue index and drops it from cue bodies (F10).
- `docs/glossary-bakeoff/PLAN.md`: the CC-track answer key paragraph now describes term-only attestation (the term or a safe 6+/9+ variant, a name part or the whole title; a generic title word never attests), all-attested acceptance, and gold none only when the term has no capitalised non-initial occurrence and no variant attestation (F9).
- `tests/test_glossary_cc_key.py`: added four synthetic tests: F8 gold none with a capitalised variant, F10 blank line between index and timecode, F11 5-letter pair Kirah/Kiran rejected both ways, F11 9+ pair Marlborough/Marlbrugh accepted both ways.

2. Evidence:

- RED before the fix (`pytest tests/test_glossary_cc_key.py -q`): 21 passed, 2 failed — `test_gold_none_requires_no_safe_variant_capitalised_occurrence` (emitted gold none for Marlowe) and `test_blank_line_between_index_and_timecode_drops_the_index` (cleaned to `['I saw Kira 2', 'Vance ran.']`). The two F11 tests passed on the unmutated code and are proven by mutation below.
- F11 mutation checks: changing `na < 6 or nb < 6` to `< 5` made `test_five_letter_pairs_are_not_safe_variants_on_either_side` fail (mutant emitted gold for Kirah/Kiran); changing `limit = 2 if (na >= 9 and nb >= 9) else 1` to `limit = 1` made `test_nine_letter_plus_pair_with_edit_distance_two_is_a_safe_variant` fail (Marlborough/Marlbrugh went unsure). Both mutations reverted.
- Focused tests: `PATH="$PWD/.venv/bin:$PATH" pytest tests/test_glossary_cc_key.py` -> `23 passed in 0.32s`.
- Full suite (`.venv/bin` first on PATH, single `-q`): `PATH="$PWD/.venv/bin:$PATH" pytest` -> `5961 passed in 312.43s (0:05:12)`.
- Ruff: `PATH="$PWD/.venv/bin:$PATH" ruff check tools/glossary_cc_key.py tests/test_glossary_cc_key.py` -> `All checks passed!`; `ruff format --check tools/glossary_cc_key.py tests/test_glossary_cc_key.py` -> `2 files already formatted`; `git diff --check` clean.
- `procoder check` (with `.venv/bin` first on PATH): `procoder gate: 3 clean, 1 unformatted, 0 unchecked, 0 out of scope, 36 hygiene finding(s) (0 blocking)`, exit 0. The one unformatted file is the task file's original Description line (`*attested*` vs `_attested_`), outside `## Result`, so it was left unchanged.

3. Escalations: none. No push made.

### Round 4 (CodeQL + merge)

1. What changed:

- `tools/glossary_cc_key.py`: replaced the nested-quantifier `_BRACKET_LINE_RE` with `_BRACKET_GROUP_RE = re.compile(r"\[[^\]]*\]|\([^)]*\)")` and `_is_sound_cue`, which removes the bracket/parenthesis groups with one non-nested substitution and drops a line only when at least one group was removed and what remains is whitespace and trailing `.!?…`. Other regexes checked: `_TAG_RE` has no nested quantifier; `_WORD_RE` repeats a non-letter separator before the letters, so the classes do not overlap; `_find_occurrences`, the whitespace collapse and `_letters` have no nested quantifiers.
- `tests/test_glossary_cc_key.py`: added `test_bracketed_sound_cue_lines_are_dropped_only_when_nothing_but_punctuation_remains` (sound cues dropped, lines with words outside the brackets kept) and `test_pathological_bracket_groups_clean_in_linear_time` (`"[] " * 5000 + "x"` and `"[ ()" * 5000`, `time.perf_counter` bound 1.0 s).
- Merge: `git merge origin/main` into `feat/cc-answer-key`; conflicts only in `CHANGELOG.md` and `docs/glossary-bakeoff/PLAN.md`, resolved by keeping both sides (main's OpenRouter line and paragraph, this branch's CC-key line and paragraph). No other file changed by the conflict resolution; no force-push or rebase. Fix commit `0945a6b`, merge commit `bc55c45`.

2. Evidence:

- RED before the fix: `timeout 10 pytest tests/test_glossary_cc_key.py -k "bracketed_sound_cue or pathological" -q` on the old code -> exit 124 (killed after 10 s on the pathological test; the old nested regex backtracked exponentially, `"[] " * 16 + "x"` took 4.86 ms and doubled per repeat). The behaviour test passed on the old code and on the new code (same drop/keep cases).
- Focused tests: `PATH="$PWD/.venv/bin:$PATH" pytest tests/test_glossary_cc_key.py` -> `25 passed in 0.13s`. Both 5000-repeat pathological lines clean in under 1 s on the new code (measured ~0.03 s worst).
- Full suite (`.venv/bin` first on PATH, single `-q`): `PATH="$PWD/.venv/bin:$PATH" pytest` -> `5979 passed in 320.24s (0:05:20)`.
- Ruff: `PATH="$PWD/.venv/bin:$PATH" ruff check .` -> `All checks passed!`; `ruff format --check tools/glossary_cc_key.py tests/test_glossary_cc_key.py` -> `2 files already formatted`; `git diff --check` clean.
- Merge check: `git diff origin/main..HEAD -- CHANGELOG.md docs/glossary-bakeoff/PLAN.md` adds only the CC-key line and paragraph (1 and 15 lines); main's OpenRouter line and paragraph remain.
- `procoder check tools/glossary_cc_key.py tests/test_glossary_cc_key.py` (with `.venv/bin` first on PATH) -> `procoder gate: 2 clean, 0 unformatted, 0 unchecked, 0 out of scope, 35 hygiene finding(s) (0 blocking)`, exit 0. The default `procoder check` on the dirty worktree reports only the task file's pre-existing unformatted Description line (`*attested*` vs `_attested_`, outside `## Result`, left unchanged as in round 3) and exits 1 because the task file is the only uncommitted file.

3. Escalations: none. No push made.

## Review

e1ac7100ddbf3634021e7af25e198cf1f867e9cf reviewer @ code-reviewer4: REJECT, verdict file reviews/20261216-cc-answer-key/reviewer-e1ac710.json

Real-data check: derive produced 112 gold rows (43 with a title, 69 none) and 1143 unsure rows (932 term not in the CC, 106 near spelling variant, 35 only a sentence-initial capital, 28 term does not match the attested candidate, 24 conflicting candidates, 13 term capitalised but no candidate attested, 5 common lowercase word). Of 15 random gold rows sampled by recorded basis, 7 of 15 look right. Not right (item ids only): verify:One Piece (the One Pace edit):Whitebeard, verify:One Piece (the One Pace edit):Thriller Bark, verify:One Piece (the One Pace edit):Hawkins, verify:One Piece (1999) {tvdb-81797}:Kong, verify:One Piece (the One Pace edit):Shoujou, verify:One Piece (the One Pace edit):Lock, verify:One Piece (the One Pace edit):Manager, verify:One Piece (the One Pace edit):Donquixote.

Findings, most severe first:

- F1 (blocker) tools/glossary_cc_key.py:168 - _variant accepts any pair with similarity >= 0.85 with no length guard, so unrelated names and ordinary words match as spelling variants. Concrete: term Manager / candidate Ange, CC "We saw Ange." emits gold Ange (0.857); Lock/Loki (0.887), Kong/King (0.870), Rifle/Ripley, Triple/Ripley, Change/Ange, Pangaea/Ange, Hazard/Harald also pass. Real run: 13 of 43 titled gold rows match only by variant; 11 are not spelling variants. Confirm lead note finding 1.
- F2 (blocker) tools/glossary_cc_key.py:138 - _name_parts accepts every capitalised 3+-letter title word, including generic common words. Synthetic: term Marlo, candidate Marlo Crew, CC "The Crew arrived." -> basis Crew attests Marlo Crew although Marlo never occurs in the CC. Real run: a single generic suffix word is the basis for 13 of 43 titled gold rows (incl. Bellamy, Hawkins, Shoujou, Caribou, Thriller Bark, Whitebeard) and 5 of the 15 sampled rows fail on this. A common word must not attest.
- F3 (should-fix) tools/glossary_cc_key.py:263,254 - gold runs only for len(attested) == 1 and gold_accept is always one title; multiple compatible attested titles go to unsure. Synthetic: term Kira, candidates Kira and Kira Vance, CC "I saw Kira Vance today." -> unsure "several conflicting candidates" instead of gold accepting every attested candidate. For the real Bellamy/Hawkins rows the bare name is not attested at all (term absent from CC), so F2 is the root cause there; lead note finding 2 partially confirmed.
- F4 (should-fix) tools/glossary_cc_key.py:268 - gold none emitted whenever lower > cap even when the term also occurs capitalised mid-sentence. Synthetic: term Kira, candidates Marlo, CC "kira ran. / kira waved. / We saw Kira." -> gold none instead of unsure. Require cap_non_initial == 0. Lead note 3 judgment: the lowercase-only fragments (Government etc.) had cap=0 in the real CC, so none follows the written rule; keep them none unless the rule is changed.
- F5 (should-fix) tools/glossary_cc_key.py:166 - symmetric prefix rejection blocks longer spelling variants. Synthetic: term Miroh, candidate Miro, CC "I saw Miro." -> unsure instead of gold (Miroh is longer than Miro); real unsure rows Angel/Ange and Oharan/Ohara are rejected here.
- F6 (should-fix) tools/glossary_cc_key.py:59 - malformed SRT without blank-line separators joins cues (index numbers left in the body): "1 / timecode / I saw Kira / 2 / timecode / Vance ran." cleans to "I saw Kira 2 Vance ran." and attests title Kira Vance across the cue boundary, emitting gold. No test covers malformed SRT or empty CC; direct checks showed empty CC gives unsure "term not in the CC", a no-candidate item is skipped, and duplicate result rows resolve to the latest row.
- F7 (nit) tools/glossary_cc_key.py:199 - _near_variant scans sentence-initial function words with the loose variant threshold; 106 of 1143 real unsure reasons name a common function word as a near variant. Reason quality only (all unsure).

Other checks: diff has no real subtitle text (tests synthetic), no local paths or personal data; score reuses glossary_score helpers, counts failed/missing as misses and lists them, ignores explanation, duplicate result rows last-wins; focused tests 13 passed; full suite with .venv/bin first on PATH exit 0; ruff check . passed. Mutation checks: removing the lowercase-majority guard failed test_lowercase_majority_blocks_attestation; forcing sentence-initial detection False failed test_a_sentence_initial_capital_alone_is_not_attestation. procoder check in the clean worktree reports no changed files (coder reported 4 clean, 26 non-blocking hygiene findings).

064de2e069d1b76a7e24889fcf22153b786115df reviewer @ code-reviewer4: REJECT, verdict file reviews/20261216-cc-answer-key/reviewer-064de2e.json

Reviewed HEAD 064de2e069d1b76a7e24889fcf22153b786115df (matches REVIEW_SHA); round-2 diff is tools/glossary_cc_key.py, tests/test_glossary_cc_key.py and the task file. Round-1 F1-F7 are fixed on my own synthetic probes: Manager/Ange, Lock/Loki, Kong/King, Rifle/Ripley, Triple/Ripley, Change/Ange, Pangaea/Ange and Hazard/Harald produce no gold; Marlo / Marlo Crew with "The Crew arrived." produces no gold and basis Marlo with "We saw Marlo today."; Kira with Kira and Kira Vance under "I saw Kira Vance today." gives gold Kira accepting both titles; the Kira lowercase-plus-mid-sentence-capital case goes unsure, not gold none; Miroh/Miro goes unsure (both under 6 letters) while the 6+ Marlowe/Marlow variant matches in both directions; malformed SRT without blank separators cleans to separate cues and empty CC gives unsure "term not in the CC"; Tomo/Maribe with "Too late, he said." gives "term not in the CC" without a variant reason.

Real-data derive run outside the repo (the given items and CC, outputs under /tmp/reviewer-cckey2, no subtitle lines in the trail): 108 gold rows (34 with a title, 74 none) and 1147 unsure rows (1054 term not in the CC, 71 near spelling variant, 9 only a sentence-initial capital, 13 term does not match any candidate). 15 of 15 look right in the 15 random titled gold rows sampled by recorded basis; the round-1 false keys are gone.

Mutation checks: removing the lowercase-majority guard (`len(lower) <= len(cap)`) makes test_common_lowercase_word_is_not_a_match fail (mutant emits gold Pirate King); removing `tu["cap_non_initial"] == 0` from the gold none guard makes test_gold_none_requires_no_capitalised_mid_sentence_occurrence fail (mutant emits gold none). Focused tests 19 passed; full suite with .venv/bin first on PATH and single -q: 5957 passed in 318.52s; ruff check . passed and ruff format --check on both files passed; procoder check 0 blocking, procoder lint 0 findings, git diff --check clean.

Findings, most severe first:

- F8 (should-fix) tools/glossary_cc_key.py:300 - the gold none branch checks only the exact term's cap_non_initial and ignores a safe-variant attestation already found in basis_word. Concrete: item term Marlowe, candidates Kira Vance, cleaned CC ["marlowe ran.", "We saw Marlow."] -> attestation finds the safe variant Marlow (basis_word = "Marlow") with no candidate carrying the term, yet derive emits gold none (basis "marlowe") instead of unsure. The rules make a safe variant of the term count as the term, so a capitalised non-sentence-initial variant means the term is not "only lowercase"; require basis_word is None (or zero variant capitalised occurrences) before gold none. Add a test.
- F9 (should-fix) docs/glossary-bakeoff/PLAN.md:458 - the shipped paragraph still says a candidate is attested when its full title or a 3+-letter capitalised name part occurs, and that exactly one attested candidate yields gold (lines 457-461). That contradicts the round-2 rule and code: synthetic Marlo / Marlo Crew with "The Crew arrived." is gold under the doc text but unsure in the tool, and the Kira / [Kira, Kira Vance] case accepts both candidates rather than one. Update the paragraph to describe term-only attestation, the 6+/9+ safe-variant rule, and all-attested acceptance.
- F10 (nit) tools/glossary_cc_key.py:72 - _srt_blocks drops a cue index only when it is immediately before the timecode line; with a blank line between index and timecode ("I saw Kira\n\n2\n\n00:..." style) clean_cc yields ["I saw Kira 2", "Vance ran."], leaking the index into the previous cue body instead of dropping it. No checked-in malformed-SRT test covers that shape; drop standalone numeric index lines outside cue bodies too.
- F11 (nit) tests/test_glossary_cc_key.py:109 - the safe-variant boundary cases from the design are untested: mutating tools/glossary_cc_key.py:184 `na < 6 or nb < 6` to `< 5`, and separately mutating tools/glossary_cc_key.py:186 `limit = 2 if (na >= 9 and nb >= 9) else 1` to `limit = 1`, both leave all checked-in tests green while changing behaviour (5/5 pairs Kirah/Kiran become gold; 9+ distance-2 Marlborough/Marlbrugh stops matching). Add a 5-letter both-sides rejection test and a 9+ distance-2 acceptance test.

d9aa907cd2bfab9d16c1e8bffad93770cc6b5ff2 reviewer @ code-reviewer4: PASS, verdict file reviews/20261216-cc-answer-key/reviewer-d9aa907.json

Reviewed HEAD d9aa907cd2bfab9d16c1e8bffad93770cc6b5ff2 (matches REVIEW_SHA). Round-3 fixes verified with my own synthetic probes: F8 term Marlowe, candidates Kira Vance, CC "marlowe ran." and "We saw Marlow." gives unsure (reason: spelling variant 'Marlow' not a name part of any candidate), not gold none; F9 the PLAN.md paragraph at lines 457-463 now matches the shipped rule (term-only attestation, 6+/9+ safe variant, all attested candidates accepted, gold none only when lowercase with no capitalised non-initial occurrence and no variant attestation); F10 the blank-line index shape "I saw Kira / blank / 2 / blank / timecode / Vance ran." cleans to ["I saw Kira", "Vance ran."] and derive leaves it unsure; F11 mutating `na < 6 or nb < 6` to `< 5` makes `test_five_letter_pairs_are_not_safe_variants_on_either_side` fail (mutant emits gold Kiran), and mutating `limit = 2 if (na >= 9 and nb >= 9) else 1` to `limit = 1` makes `test_nine_letter_plus_pair_with_edit_distance_two_is_a_safe_variant` fail (Marlborough/Marlbrugh goes unsure); both mutations were reverted and the tree is clean.

Real-data derive run outside the repo (the given items and CC, outputs under /tmp/reviewer-cckey3, no subtitle lines in the trail): 108 gold rows (34 with a title, 74 none) and 1147 unsure rows (1054 term not in the CC, 71 near spelling variant, 9 only a sentence-initial capital, 13 term not a name part of any candidate). 15 of 15 look right in the 15 random titled gold rows sampled by recorded basis.

New tests: 23 passed. Full suite with .venv/bin first on PATH and single -q: exit 0 (all passed). `ruff check .` passed and `ruff format --check tools/glossary_cc_key.py tests/test_glossary_cc_key.py` passed; `procoder check` reports no changed files in the clean worktree; `git diff --check` clean.

Findings, most severe first:

- F12 (nit) tools/glossary_cc_key.py:72 - the new backward scan in `_srt_blocks` treats the last nonblank line before a timecode as a cue index whenever it is all digits, even when that line is the last dialogue line of the previous cue and the next cue has no index line. Concrete malformed SRT: `1\n00:00:01,000 --> 00:00:02,000\nThe count was\n42\n\n00:00:02,500 --> 00:00:03,500\nVance ran.\n` cleans to `['The count was', 'Vance ran.']`, dropping the numeric dialogue line `42` (round 2 kept it). Only affects malformed SRT where the next cue lacks an index and the previous cue ends with a digits-only line; no gold effect for word terms, but text is lost. A numeric line should count as an index only when it is immediately before the timecode or preceded by a blank line/start of file, not merely the last nonblank line across a blank; add a regression case.

bc55c453594708338aad105f7a4e5a63ff83bb7c reviewer @ code-reviewer4: PASS, verdict file reviews/20261216-cc-answer-key/reviewer-bc55c45.json

Reviewed HEAD bc55c453594708338aad105f7a4e5a63ff83bb7c (matched REVIEW_SHA when the review started; commit f53485b later landed in the worktree adding only the round-4 task note, and git diff bc55c45..f53485b touches only .procoder/todo/20261216-cc-answer-key.md, with tools, tests and docs identical to the reviewed SHA). Round-4 code delta is commit 0945a6b (tools/glossary_cc_key.py, tests/test_glossary_cc_key.py) plus merge bc55c45.

Sound-cue check: my old-regex emulation and the new clean_cc agree exactly on the brief's probe lines [music], (sighs), [laughs] (gasps), [a] and words, ( unbalanced, [x]! and a real-words line, and on a timecoded SRT carrying those cue types. The pathological probes "[] " * 50000 + "x" and "[ ()" * 20000 both clean in linear time (the whole probe file, including both plus four checks, took 0.54 s). Other regexes in the file: _TAG_RE has no nested quantifier; _WORD_RE's nested * / + use disjoint classes ([A-Za-z] vs the separator); _find_occurrences, the whitespace collapse and _letters have no nested quantifier over overlapping classes.

Mutation proof: replacing _is_sound_cue with the old nested-quantifier regex made test_pathological_bracket_groups_clean_in_linear_time run past a 15 s timeout; I restored the file from a copy and confirmed with diff and git diff --stat that the tree is identical to the coder's.

Merge: git diff d9aa907..bc55c45 -- . ':!tools' ':!tests' shows CHANGELOG.md adding only main's OpenRouter line (this branch's CC-key line retained), docs/glossary-bakeoff/PLAN.md adding only main's OpenRouter paragraph (this branch's CC paragraph retained), main's decision_client.py allowed models and openrouter task file; no branch doc addition dropped and nothing of main's lost. From the other side, git diff 5d88368..bc55c45 -- CHANGELOG.md docs/glossary-bakeoff/PLAN.md adds only this branch's CC-key line and paragraph, and git diff 0945a6b..bc55c45 -- CHANGELOG.md docs/glossary-bakeoff/PLAN.md adds only main's OpenRouter line and paragraph. Grep found no conflict markers in either file.

Checks: focused tests 25 passed in 0.13 s. Full suite with .venv/bin first on PATH and single -q: 5979 passed in 331.83 s (0:05:31). ruff check . all checks passed; ruff format --check tools/glossary_cc_key.py tests/test_glossary_cc_key.py 2 files already formatted; procoder lint tools/glossary_cc_key.py tests/test_glossary_cc_key.py 0 findings; procoder check on the clean worktree reports no changed files; git diff --check clean.

Findings, most severe first:

- F12 (nit) tools/glossary_cc_key.py:72 - carried over unchanged from d9aa907: the backward scan in `_srt_blocks` treats the last nonblank line before a timecode as a cue index whenever it is all digits, even when that line is the last dialogue line of the previous cue and the next cue has no index line. Concrete malformed SRT: `1\n00:00:01,000 --> 00:00:02,000\nThe count was\n42\n\n00:00:02,500 --> 00:00:03,500\nVance ran.\n` cleans to `['The count was', 'Vance ran.']`, dropping the numeric dialogue line `42` (round 2 kept it).
- F13 (info) tools/glossary_cc_key.py:87 - the new `_is_sound_cue` is not identical to the old regex for contrived punctuation adjacent to bracket groups: `clean_cc` now drops `![a]`, `[a].[b]` and `.[a]` where the old regex kept them, because `rest.lstrip()` followed by an all-punctuation test accepts punctuation before or between removed groups, not only trailing punctuation after them. Every realistic cue line in the brief and a timecoded SRT match the old regex; checking the remainder against whitespace-plus-trailing-punctuation only would restore exact equivalence.
