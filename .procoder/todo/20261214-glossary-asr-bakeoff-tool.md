# feat(tools): glossary_asr_bakeoff.py, the run code for the glossary bake-off plan

Status: closed 2026-12-14
Created: 2026-12-14
Type: code
Assigned: coder@claude (code-coder3)
Reason: the follow-up coding task named in docs/glossary-bakeoff/PLAN.md §6 (plan accepted by the user, 2026-12-14, "a"). Wanted soon so homelab can run it in the same GPU session as the Cohere A/B (#68).
Owns: tools/glossary_asr_bakeoff.py (new), tests/test_glossary_asr_bakeoff.py (new), .procoder/todo/20261214-glossary-asr-bakeoff-tool.md (Result only)
Checkout: /home/xena/work/code/DubTitlerr-glossary-asr, branch `feat/glossary-asr-bakeoff`, from origin/main 7622964

## Description

Build exactly what `docs/glossary-bakeoff/PLAN.md` §6 sizes: one new tool, `tools/glossary_asr_bakeoff.py`, with the subcommands `prep`, `transcribe`, `replay` and `score`, plus `tests/test_glossary_asr_bakeoff.py`. Read the whole plan first. §2–§5 define the data, the metric, the run commands (§4 has the exact CLI) and the decision rule. Re-locate its line citations at 7622964, because `tools/asr_bakeoff.py` changed since the plan was written (#96 merged).

1. **Reuse.** Take these from where they already live; don't copy them:
   - from `tools/asr_bakeoff.py`: `normalise_words`, `edit_distance`, `wer`, `cross_wer` and the lazy GPU import;
   - from production: `mine_glossary.eng_sub_text`, `generate.eng_audio_index`, `generate.extract_wav`, `generate.text_stages`, `glossary.load`, `prompt_for` and `correct`;
   - from `tools/glossary_bakeoff.py`: the resumable JSONL pattern.

   `run_whisper` hard-codes the initial prompt, so write the tool's own transcribe loop, as the plan says.

2. **The Baseline extractor** (`verbatim_terms` / `verbatim_prompt`) is written fresh from §3's description. Cite Verbatim (MIT, © 2026 wastedpadre) in the docstring, and copy no code from it.
3. **Persist incrementally:** every subcommand is resumable and writes as each episode finishes.
4. **The CLI** matches §4's commands exactly, so the run instructions stay true. Any default the code falls back to is logged.
5. **Tests:** the §6 list, all runnable without CUDA, faster_whisper or numpy (CI installs only `pytest pysubs2 jellyfish`; see the Cohere tests' stubs). Include a run in a scratch venv with CI's install set, and paste it.

Not in this task: the run itself (homelab), and the redacted README, which comes after the run.

### House rules

- **Checkout:** the git worktree named in the task, created by the lead from `origin/main` at the commit named there, with `.venv` and `web/node_modules` linked. Commit only on that branch; never push, rebase or switch branches.
- **Commits:** Conventional Commit messages (`feat(...)`, `fix(...)`, `chore(...)`, `docs(...)`, `test(...)`). No `Co-Authored-By` or other AI-attribution trailer, because the repo's procoder gate blocks them.
- **Task file:** write only under `## Result`. Leave the criteria boxes and the close-time section to the lead.
- **Gate before Result:** `procoder check` on your changed files reports 0 BLOCKING; `python -m pytest -q` passes with the worktree's `.venv/bin` first on PATH. For web changes also run, in `web/`: `npx prettier --check <changed files> && npm run check && npm test && npm run build`. Paste each command and its outcome.
- **Bug fixes** land with a test that fails without the fix (show the failing run).
- **Visible defaults:** when code falls back to a default, it logs or reports that it did.
- **No locking:** AGENTS.md:12 — nothing locks across workers. Don't add flock/fcntl/O_EXCL; use rename atomicity and tmp+replace.
- **Docs freeze:** README, `docs/wiki/`, `docs/IMPROVEMENTS.md` and CHANGELOG are out of scope unless the task says otherwise; they go in the 0.4.0 release docs pass.
- **Public repo:** write nothing private in the task file (no secrets, host credentials or personal data).
- **Outside Owns:** anything you notice outside `Owns:` goes in Result as an escalation; don't fix it.

## Acceptance criteria

- [x] `tools/glossary_asr_bakeoff.py` implements prep, transcribe, replay and score as PLAN.md §2-§6 specify, with the §4 CLI; it reuses the named functions instead of copying them; every subcommand is resumable and persists per episode.
- [x] The Baseline extractor is written fresh from §3 and cites Verbatim (MIT) in its docstring.
- [x] The §6 test list passes, including in a scratch venv with only CI's packages (run pasted), with a test that fails without each scored metric's code.
- [x] Gate and suites pass (outputs pasted); `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

<!-- close-gate:begin sha256=af2ffa1feae2d38d894b38e05627bfc2a0051f8bed665f0c9f63fc96753b9d26 -->

Head: 7e511d3bda110a8ff89eb3d4b939ce453c16daee
Criteria sha256: 5f11c59190b4108045aca3823a1554f9dad54dad2314c801fff4a3beb61d528b

- reviewer: code-reviewer; review_sha 1a4bd6f08ec351873cbbcbf6ffa41ea22706eb30; verdict PASS; file /home/xena/work/code/.team/reviews/20261214-glossary-asr-bakeoff-tool/reviewer-1a4bd6f.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info
- critic: critic; review_sha 22bbaf3c14da6d99cd981ae02b06956819af162a; verdict PASS; file /home/xena/work/code/.team/reviews/20261214-glossary-asr-bakeoff-tool/critic-22bbaf3.json; findings: 0 blocker, 0 should-fix, 0 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check       | Conclusion | URL                                                                                |
| ----------- | ---------- | ---------------------------------------------------------------------------------- |
| lint        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49419398144/job/152115504211 |
| osv-scan    | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49419398144/job/152115503636 |
| review-ui   | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49419398144/job/152115504275 |
| test (3.11) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49419398144/job/152115504376 |
| test (3.13) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49419398144/job/152115504333 |

<!-- close-gate:end -->

## Result

**Outcome:** `tools/glossary_asr_bakeoff.py` implements `prep`, `transcribe`, `replay` and `score` with the §4 CLI, and `tests/test_glossary_asr_bakeoff.py` has 47 tests. The full suite, `ruff check .` and the gate pass; the test file also passes in a scratch venv with only CI's packages. Commits on `feat/glossary-asr-bakeoff`, not pushed. Nothing has been run on real media or a GPU: the tool is verified only against fakes (a fake model, stubbed ffprobe, hand-made word lists).

### What changed

- `tools/glossary_asr_bakeoff.py` (new): the extractor (`verbatim_terms`, `verbatim_prompt`, `verbatim_correct`), the four subcommands, the metrics (`name_counts`, `recall`, `false_names`, `relative_wer`, `bootstrap_ci`, `paired`, `noise_floor`) and the markdown/JSON report.
- `tests/test_glossary_asr_bakeoff.py` (new): the §6 list plus transcribe, replay and score coverage.
- Reused, not copied: `asr_bakeoff.normalise_words` and `asr_bakeoff.wer` (which uses `edit_distance`); `mine_glossary.eng_sub_text`; `generate.eng_audio_index`, `extract_wav`, `media_duration`, `audio_start_time`, `_apply_audio_start_offset`, `text_stages`, `GLOSS`; `glossary.load_dict`, `prompt_for`, `correct` (through `text_stages`), `is_english`; `punctuation.restore`; `common.atomic_write`. `generate` is imported only inside `transcribe` and `replay`; a subprocess test proves importing the tool pulls in neither `generate` nor `faster_whisper` nor numpy.
- The Baseline extractor is written fresh from §3 and cites Verbatim (MIT, (c) 2026 wastedpadre) in its docstring. The resumable-JSONL helpers are my own, following the pattern at `tools/glossary_bakeoff.py:754` (latest row per id wins, torn last line skipped, newline repaired before append). I did not import them: that module imports acquire, verify and repair at module scope.

### How each subcommand persists

- `prep` appends one JSONL row per episode with an fsync, skips ids that already have a good row, and retries error rows.
- `transcribe` writes one `<hash>-<name>.words.json` per episode as it finishes (atomic). A re-run skips complete files decoded with the same prompt, redoes error files and files from a different prompt, and does not load the model when nothing is left.
- `replay` writes one `<key>.cards.json` per episode and skips complete ones. It re-does an episode whose cards are partial (words were missing) or hold an error cell.
- `score` is a pure aggregation of those files, so it writes nothing per episode; re-running it is its resume.

### Evidence (verified)

- **Tests, repo venv:** `python -m pytest -p no:cacheprovider -o addopts="" -q tests/test_glossary_asr_bakeoff.py` gives `47 passed`.
- **Scratch venv with CI's install set:** `python3 -m venv civ && civ/bin/pip install pytest pysubs2 jellyfish`, then `civ/bin/python -m pytest tests/test_glossary_asr_bakeoff.py -o addopts="" -p no:cacheprovider -q` gives `47 passed in 0.54s`. The venv's package list: jellyfish 1.3.0, pysubs2 1.9.1, pytest 9.2.0, with no numpy and no faster_whisper (the test file stubs the latter the way `tests/test_generate_cublas_hint.py` does).
- **A test that fails without each scored metric's code:** I mutated the function in place, ran the module, and restored it from a saved copy. The restored run is `47 passed`.

  | Mutation                                   | Failing tests                                                                                                                            |
  | ------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------- |
  | recall: drop the `min(r, h)` cap           | `test_recall_counts_are_capped_by_the_reference_count`                                                                                   |
  | false names: never increment               | `test_a_false_name_is_counted_and_an_ordinary_word_or_known_name_is_not`, `test_false_names_per_100_cards_is_reported_per_card`          |
  | relative WER: no subtraction of None's WER | `test_relative_wer_is_the_arm_minus_none_on_the_same_episode`, `test_score_reports_full_beating_baseline_where_only_full_knows_the_name` |
  | bootstrap: unseeded `random.Random()`      | `test_bootstrap_is_deterministic_for_a_seed_and_brackets_the_mean`                                                                       |

- **Full suite:** `python -m pytest -p no:cacheprovider -o addopts="" -q` (`.venv/bin` first on PATH) gives `5303 passed in 291.92s`.
- **Lint:** `ruff check .` gives `All checks passed!`; `ruff format --check` on both new files gives `2 files already formatted`.
- **Gate:** `procoder check --paths-from <git diff --name-only origin/main...HEAD>` gives `2 clean, 1 unformatted, 0 unchecked, 0 out of scope, 73 hygiene finding(s) (0 blocking)`. The unformatted one was this task file; I formatted it with `procoder format` after writing this section.
- **Scope:** `git diff --stat origin/main...HEAD` lists only the tool, its test and this task file. An accidental `ruff format tools` touched `tools/bakeoff.py` and `tools/glossary_score.py`; I reverted both before committing.
- **CLI:** `python tools/glossary_asr_bakeoff.py transcribe --help` shows `--prep --arm {full,baseline,none} --out [--model] [--compute-type] [--replicate] [--limit]`, matching §4. It needs the repo `.venv` (system python has no pysubs2).

### Decisions where the plan was silent (defaults are logged at run time; please confirm)

1. **Episodes file:** `path` or `path<TAB>S1|S3`. S2 is never listed: `score` derives it from the S1 episodes with the Baseline denied the track (Baseline cell = `none|none`). With no stratum the tool picks S1 if a reference exists, else S3, and logs it.
2. **Episode to glossary:** the first ancestor directory with a `<name>.json` in `--glossaries`, as `repair.glossary_for` does. That directory name is the show passed to `prompt_for` (gen_loop.sh sets `SHOW_NAME` from it). No match gives an error row, not an empty glossary.
3. **Punctuation restoration runs in `transcribe`**, as production does between decoding and saving the word list, with `stem=None` so nothing lands beside the media. It is an LLM call, so the words files record `punctuation_restore: true|false`. If restoration is off (`RESTORE_PUNCTUATION=0` or no endpoint), `transcribe` logs it. Judgement call: if you would rather score the raw decoder output, set `RESTORE_PUNCTUATION=0` for the run.
4. **Words and cards file keys:** an 8-hex hash of the full path plus the readable name, so `S01E01.mkv` of two shows never collide.
5. **Replicates:** `--words` may hold `<arm>-rN` directories (the `full-r2` run). `replay` replays only their diagonal cell into `cards/replicates/<dir>/`. `score` reports the run-to-run spread as the mean absolute per-episode difference in name recall against the first pass, and sets epsilon to the larger of 2 points and that spread. §4 does not spell that reading out. `--replicate N` itself is only recorded in the words file.
6. **`--limit N`** takes the first N episodes round-robin across shows, so a small subset still spreads.
7. **Baseline pass skip:** `transcribe --arm baseline` skips an episode whose Baseline prompt equals the None prompt (no terms, or no reference), and `replay` reads `words/none/` for it. Logged per episode.
8. **Seed:** `--seed` defaults to 0, logged as a default.
9. **Extractor details:** terms are sorted by count then alphabetically (deterministic); the stoplist is my own ~125 function words; a trailing `'` or `-` is trimmed from a term. The Verbatim difflib cell is `baseline|verbatim`: the baseline words, corrected by difflib at cutoff 0.82 against the terms.
10. **False-name guard:** a capitalised token (`[A-Z][a-z]...`) is judged on the part before its first apostrophe, so `Zorbo's` counts as `Zorbo` and `Don't` as `Don`. The absolute rate is approximate; the guard compares arms on the same reference.

### Not done, or needs the lead

- **Absolute WER on a real dub reference** (§3, "only where a real dub reference exists") is not implemented: prep has no field for a dub reference, and §6 does not list it. Only the relative WER is reported.
- **S3 scoring** works only if a reference exists. An S3 episode with no reference is counted under "unscored" in the report. §3 says the human name list is optional and nothing in §4 loads one.
- **Decision rule (§5)** is not coded: the report gives each stratum's means, paired CIs and epsilon, and the decision stays with the lead.
- **Unverified on real inputs:** the real `eng_sub_text` path against actual media (only the muxed-track guard is tested, through a stubbed ffprobe), the GPU decode, and `text_stages` on a full-length word list. `generate.text_stages` is exercised on a four-word list only.
- Escalation, outside Owns: `PLAN.md` §6 says `tools/asr_bakeoff.run_whisper` hard-codes the prompt at line 480; at 7622964 it is at `tools/asr_bakeoff.py:568`. The other line cites in the plan were not re-checked beyond the ones I used (all matched by name).

**Round 2** (critic REJECT at e1abe29: K1 blocker, I1; I2 accepted). Fixed in 9f1b63a on `feat/glossary-asr-bakeoff`, not pushed. Written by code-coder2; round 1 was code-coder3.

**K1: hyphenated names.** `false_names` now judges a card token by its hyphen-separated parts, the same split `ab.normalise_words` uses to build `known`.

- `parts = [p for p in tok.split("'")[0].lower().split("-") if len(p) >= 3]`. The token is **one** false name when any part is unknown and not English, and none when every part is known. Possessives are still judged before the apostrophe; the 3-letter floor now applies per part; counting is still per occurrence. The docstring says this.
- **The critic's repro, with the real `_is_english`** (inventory `Gum-Gum Pistol` and `Luffy`, reference `Gum-Gum Pistol! Luffy-san, wait. Gum-Gum Pistol.`):
  - `Gum-Gum Pistol! Luffy-san, wait.` gives **0** (was 2);
  - `Gum Gum Pistol! Luffy san, wait.` gives 0;
  - `Zorbo-kun, wait.` gives 1.
- **Tests** (`tests/test_glossary_asr_bakeoff.py`):
  - `test_hyphenated_forms_of_the_reference_or_inventory_are_not_false_names`: the repro, both spellings 0, and a hyphenated inventory name known through the inventory alone;
  - `test_a_genuinely_unknown_hyphenated_name_is_still_one_false_name`: `Zorbo-kun` gives 1, an invented honorific `Luffy-kun` gives 1, `Zorbo-san` gives 1, and `Zorbo-kun's … Zorbo-kun!` gives 2;
  - `test_short_parts_of_a_hyphenated_token_are_not_judged`: `Ka-Luffy` gives 0, `Ka-Zorbo` gives 1.

**I1: the methodology line.** `render_markdown`'s opening paragraph now adds: "Inventory terms match whole words, case-insensitively, so a term that is also a common word (`Captain`, `Will`) counts in lowercase speech too; a possessive such as `Luffy's` is its own inventory term, separate from `Luffy`. Both dilute differences between arms rather than favour one." Test: `test_the_report_methodology_names_case_insensitive_matching_and_possessives`.

**Proof**

- **Red at e1abe29 code:** `python -m pytest -q tests/test_glossary_asr_bakeoff.py` gave `3 failed, 48 passed`:
  - `test_hyphenated_forms_of_the_reference_or_inventory_are_not_false_names`
  - `test_short_parts_of_a_hyphenated_token_are_not_judged`
  - `test_the_report_methodology_names_case_insensitive_matching_and_possessives`

  `test_a_genuinely_unknown_hyphenated_name_is_still_one_false_name` passed before and after: it guards the half that already worked, so the fix can't trade one error for the other.

- **Green:** `51 passed in 0.69s`. The full suite, `python -m pytest -p no:cacheprovider -o addopts="" -q` with `.venv/bin` first on PATH, gave **5307 passed in 287.16s**.
- **Gate:** `procoder check tools/glossary_asr_bakeoff.py tests/test_glossary_asr_bakeoff.py` gave "2 clean, 0 unformatted, 0 unchecked, 0 out of scope, 77 hygiene finding(s) (0 blocking)". `ruff check` is clean, and `ruff format --check` gives "2 files already formatted".
- **Diff:** `git diff --name-only origin/main...HEAD` lists the tool, its test and this task file, all in Owns.

**Judgement call, for the lead:** an honorific the reference doesn't contain (`Luffy-kun` when the reference says `Luffy`) now counts as a false name, because `kun` is unknown and not English. That is consistent with how unhyphenated tokens are judged: `Luffy kun` would count `kun` only if it were capitalised, which it isn't, so that spelling counts 0. A capitalised honorific after a hyphen is therefore stricter than the spaced form. I left it, since an arm inventing an honorific is a real deviation from the reference; say if honorifics should be exempt.

## Review

285d53d reviewer @ code-reviewer: PASS, verdict file reviews/20261214-glossary-asr-bakeoff-tool/reviewer-285d53d.json

e1abe29 critic @ critic: REJECT, verdict file reviews/20261214-glossary-asr-bakeoff-tool/critic-e1abe29.json

Checked: HEAD is e1abe29 (matches REVIEW_SHA); the criteria hash matches; 285d53d..e1abe29 touches only this task file. `tests/test_glossary_asr_bakeoff.py` → `47 passed`. `git diff --stat origin/main...HEAD` lists the tool, its test and this task file.

- **Scoring math, read line by line:**
  - **Recall** (`recall`, :700) is Σ min(r, h) / Σ r over the show's inventory, using whole-word case-insensitive regexes. The by-source split uses the same function on key subsets.
  - **Averaging:** each episode counts once (`bootstrap_ci` averages per-episode values).
  - **Paired deltas** (`paired`, :756) resample the per-episode differences, only where both arms have a value. Recall is None for the same episodes in every arm, because `ref_counts` is shared, so the pairs line up.
  - **Bootstrap** (:741): 2,000 resamples from `random.Random(seed)`. The percentile indices are 50 and 1949 of the sorted means, so exactly 50 resample means fall outside on each side.
  - **Relative WER** is `ab.wer(reference, cards)` minus None's on the same episode, with the arguments in the right order.
  - **S2 = S1 with Baseline → `none|none`**, as §2 defines it.
- **K1 [blocker] The false-name guard counts a correctly spelled hyphenated name as invented.**
  - **Cause:** `false_names` (:710) builds the known vocabulary with `ab.normalise_words`, whose `[a-z0-9']+` splits on hyphens, but judges card tokens with `_NAME_TOKEN` (`[A-Z][a-z][A-Za-z'-]*`), which keeps them. A card token like `Gum-Gum` or `Luffy-san` becomes `gum-gum` or `luffy-san`. That form is never in `known`, even when the reference and the glossary hold the same spelling, and `is_english` rejects it.
  - **Repro**, inventory `Gum-Gum Pistol` and `Luffy`, reference `Gum-Gum Pistol! Luffy-san, wait. Gum-Gum Pistol.`:
    - cards `Gum-Gum Pistol! Luffy-san, wait.`, matching the reference exactly → **2 false names**;
    - cards `Gum Gum Pistol! Luffy san, wait.` → **0**.
  - **Why it decides the outcome:** it penalises exactly the arm whose glossary restores hyphenated names and honorifics, which is Full (phrases, `hard_fixes`). §5's guard compares each arm's false-name rate to Full's. An inflated Full rate makes the Baseline pass the guard more easily, so the decision is biased toward "drop the full pipeline". No test has a hyphenated name.
  - **Fix:** judge a hyphenated token by its parts, each part ≥ 3 letters looked up as today, or add the reference's hyphenated forms to `known`. Add a test where cards matching the reference's `Gum-Gum` / `X-san` give 0, and one where an invented `Zorbo-kun` still counts.
- [info] I1: inventory matching is case-insensitive, as §3 specifies. A Baseline term that is also a common word (`Captain`, `Marines`, `Will`) is counted in lowercase speech too, and `verbatim_terms` keeps `Luffy's` as a term separate from `Luffy` (judgement call 9). Both dilute the differences between arms rather than bias them toward one arm. Worth a line in the report, not a blocker.
- [info] I2: the noise floor (judgement call 5, accepted) uses the per-episode spread, not the spread of the mean. It's conservative: it makes ε larger, so "measure more" or "drop" comes out more often than "keep".

1a4bd6f reviewer @ code-reviewer: PASS, verdict file reviews/20261214-glossary-asr-bakeoff-tool/reviewer-1a4bd6f.json

22bbaf3 critic @ critic: PASS, verdict file reviews/20261214-glossary-asr-bakeoff-tool/critic-22bbaf3.json

Checked:

- HEAD is 22bbaf3 (matches REVIEW_SHA); the criteria hash matches. e1abe29..22bbaf3 changes the tool (`false_names` plus the report's methodology line), its tests and this task file.
- `tests/test_glossary_asr_bakeoff.py` → `51 passed`. The same test file against e1abe29's code (`git archive` into a scratch tree) → `3 failed, 48 passed`: the hyphenated-reference test, the short-parts test and the I1 report-line test.
- `ruff check` on both files is clean.

- **K1 (e1abe29) fixed:** `false_names` now splits a card token (before its apostrophe) on `-` and judges each part of 3+ letters against the same `known` set, which `normalise_words` builds from hyphen-split words.
  - Cards that copy the reference's `Gum-Gum` / `Luffy-san` give 0, the same as the unhyphenated spelling.
  - An invented `Zorbo-kun` still counts once per occurrence, as do `Luffy-kun` with an honorific the reference lacks and `Zorbo-san`.
  - The Full arm is no longer penalised for restoring hyphenated names, so §5's guard compares arms fairly.
  - Also checked: `Sea-King` style compounds of English words now count 0 (each part is English), and an `O'Name` token still has no part long enough to judge, as before.
- **I1 addressed:** the report's opening paragraph now states case-insensitive whole-word matching, the common-word effect and possessives as separate terms.
- I2 (noise floor per episode, conservative) stands as an accepted judgement call; nothing to do.
- The rest of the scoring math and the bootstrap are unchanged since my e1abe29 read.
