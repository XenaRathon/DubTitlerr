# fix: shared JSON files are written atomically; ruff targets Python 3.11 (XenaRathon/DubTitlerr#47)

Status: closed 2026-12-14
Created: 2026-12-14
Type: code
Assigned: coder@claude (code-coder3)
Reason: adopted for 0.4.x from the Jules-era issue #47 (user, 2026-12-14); an idle Claude coder.
Issue: XenaRathon/DubTitlerr#47 (https://github.com/XenaRathon/DubTitlerr/issues/47)
Owns: (round 2, lint-only edits for the py311 ruff findings) review_requests.py, review_webhooks.py, review_glossary.py, review_server.py, repair.py, reflow.py, punctuation.py, review_apply.py, dub_signs_merge.py, wiki_scope.py, tools/render_readme_table.py, tools/timing_compare.py, tools/model_bakeoff.py, tools/bakeoff.py, tools/asr_bakeoff.py, tests/ (lint-only); common.py (write_json_atomic and the stage-sidecar writers), generate.py (the lastrun write only), glossary_verify.py (the JSON writes only), mine_glossary.py (the glossary write only), pyproject.toml (ruff target-version only), tests/test_write_json_atomic.py (new), other tests (additions only), .procoder/todo/20261214-atomic-json.md (Result only)
Checkout: /home/xena/work/code/DubTitlerr-atomic-json, branch `fix/atomic-json`, from origin/main 3c95b84

## Description

The spec is issue #47. Read it with `gh issue view 47 -R XenaRathon/DubTitlerr`, but follow this task's House rules, not the issue's Jules notes. Its line numbers date from November and #48 has since changed `common.py`'s sidecar code (merged or merging), so re-locate every site at 3c95b84.

1. **The helper.** Add `common.write_json_atomic(path, obj, **dump_kwargs)`. It writes to a unique temp file in the target's directory, then flushes, fsyncs, closes and calls `os.replace`. If anything fails, it removes the temp file. Each caller keeps its current JSON formatting, so the output bytes don't change.
2. **The call sites.** Use the helper at:
   - the stage-sidecar writers (the fixed `.tmp` name goes);
   - the `lastrun.json` write in `generate.py`;
   - the `glossary_verify.py` writes;
   - the `mine_glossary.py` glossary write, keeping its lock.

   Add no new locks (AGENTS.md:12). Search for any other `json.dump(..., open(..., "w"))` on a shared file and list it in Result. Don't convert anything else.

3. **`pyproject.toml`:** set ruff `target-version = "py311"`. Fix only mechanical findings inside Owns files, and list the rest.

**Tests:**

- the helper writes and replaces, leaves no temp file, and leaves the old file intact when serialisation raises;
- each converted writer produces byte-identical output to origin/main for a fixture;
- two writers to the same stage sidecar no longer share a temp name.

Out of scope: the heartbeat, and any other file.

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

- [x] `common.write_json_atomic` exists and every site in #47 (re-located) uses it; caller formatting is unchanged (byte-identical tests), no fixed temp names remain, no new locks.
- [x] Helper tests: replace, no leftover temp, old file intact on a serialisation error (tests pasted, including a run that fails without the change).
- [x] ruff targets py311; findings handled or listed; other non-atomic shared JSON writes are listed in Result.
- [x] Gate and suites pass (outputs pasted); `git diff --stat origin/main...HEAD` lists only Owns files.

## Evidence

<!-- close-gate:begin sha256=a8e972a93a0efbceb2c86bd456c6769b63dce0535f2730f0bfdda552c6ab6db1 -->

Head: 3a91c9c74354128f93d600513ce1d10026483b97
Criteria sha256: bf7e626864320b0359b5d9253eee3f07bd7b392b6baf59565cd99e7071fa9f33

- reviewer: code-reviewer; review_sha feef66b93c669e5eb8009799fd831f510da4def8; verdict PASS; file /home/xena/work/code/.team/reviews/20261214-atomic-json/reviewer-feef66b.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info
- critic: critic; review_sha 5c3197e08da21305444c0bb44e58a5c4d0f7dc2c; verdict PASS; file /home/xena/work/code/.team/reviews/20261214-atomic-json/critic-5c3197e.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check       | Conclusion | URL                                                                                |
| ----------- | ---------- | ---------------------------------------------------------------------------------- |
| lint        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49419020027/job/152114195824 |
| osv-scan    | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49419020027/job/152114196148 |
| review-ui   | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49419020027/job/152114196058 |
| test (3.11) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49419020027/job/152114196133 |
| test (3.13) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49419020027/job/152114196207 |

<!-- close-gate:end -->

## Result

**Outcome:** done. `common.write_json_atomic` exists and is used at every #47 site, re-located at 3c95b84; ruff targets py311. Three commits on `fix/atomic-json` (16da5e9 and two follow-ups); not pushed. Two things need your eye: Escalation 1 (a changed permission default) and the list of other non-atomic writers (Escalation 2). My seat has no grant for the GitHub token (`with-secret GH_TOKEN=GITHUB_AI_PAT` gave 403 for my seat), so I read issue #47 through the public API instead.

### What changed

- `common.py`:
  - **`write_json_atomic(path, obj, *, mode=None, trailing_newline=False, **dump_kwargs)`.** It uses `tempfile.mkstemp` in the target's directory (a unique name), `json.dump(obj, f, **dump_kwargs)`, flush, `os.fsync`, close, chmod, `os.replace`. Any failure, serialisation included, removes the temp file and leaves the old file untouched. The file is UTF-8 (the old writers' output was ASCII, or already UTF-8 for the `ensure_ascii=False` ones). `trailing_newline` is for the glossary. `mode` defaults to the target's current permission, else 0644.
  - **`write_stage` and `clear_stage`** (the stage sidecar, previously the fixed `path + ".tmp"`) now call it with `mode=SIDECAR_MODE`.
- `generate.py`: the `<show>.lastrun.json` write (`indent=2`, inside its existing `try/except OSError`).
- `glossary_verify.py`: the four cache writes (`fetch_episode_titles`, `fetch_titles`, and the two arc caches), each in its existing error handling. Plus one ruff finding at the new target, listed below.
- `mine_glossary.py`: the glossary write (`indent=2, ensure_ascii=False`, `trailing_newline=True`), still inside `glossary_lock.locked`, which is untouched. No new lock anywhere.
- `pyproject.toml`: ruff `target-version = "py311"`.
- `tests/test_write_json_atomic.py` (new, 19 tests).

### Sites in #47 (re-located)

| #47 said                                                     | now                                                                                                                                  |
| ------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------ |
| `common.py:525-535`, `555-565` (stage sidecar, fixed `.tmp`) | `write_stage` and `clear_stage` in `common.py`                                                                                       |
| `generate.py:1257` (lastrun)                                 | `generate.py` `main()`, the `lastrun.json` write                                                                                     |
| `glossary_verify.py:1079, 1223, 1336, 1421`                  | `fetch_episode_titles`, `fetch_titles`, `fetch_arc_titles_cached`, `fetch_scope_cached` (the four `json.dump(..., open(path, "w"))`) |
| `mine_glossary.py:400`                                       | `_mine`, under the lock                                                                                                              |

`grep -nE 'open\(.*"w"' common.py generate.py glossary_verify.py mine_glossary.py` (pasted): the only hits are `generate.py:762` and `:999` (the empty `.fail` marker), `generate.py:1310` (the crash record, see Escalation 2), and two comment lines in `common.py`; no JSON write of a shared file remains in these files.

### Evidence (verified)

- **Helper tests**, `python -m pytest tests/test_write_json_atomic.py` → `19 passed in 0.28s`. They cover: new file written, an existing one replaced, no `.tmp` left; the bytes equal `json.dumps(obj, **kwargs)` for four formatting combinations, and the trailing-newline case; a serialisation error that fails after part of the output is written leaves the old file intact and no temp; no file is created if there was none; a failed `os.replace` removes the temp; fsync happens before the replace; permissions (default 0644, an existing file's mode kept, an explicit mode); two writes to one path never share a temp name (a nested write runs while the outer temp exists); `write_stage`/`clear_stage` bytes equal `json.dumps` of the expected document, with `SIDECAR_MODE`, and two stage writers get different temp names; `generate`'s lastrun bytes equal `json.dumps(lastrun, indent=2)`; `mine_glossary._mine` writes `json.dumps(cfg, indent=2, ensure_ascii=False)` plus one newline; `glossary_verify`'s `fetch_titles` and `fetch_episode_titles` cache files equal the old bytes (their two arc-cache siblings use the same helper call shape and are covered by the existing `test_glossary_arcs` suite and the helper byte tests, not by a byte test of their own); and a grep-style test that none of the four Owns files still has an in-place JSON dump or a fixed `path + ".tmp"`.
- **Fails without the change:** with the four source files reverted (`git apply -R`, re-applied after) the file gives `15 failed, 4 passed` (the helper is missing, and the stage-sidecar temp-name test fails on the old fixed name).
- `ruff check .` at py311 (one finding in Owns, fixed; see below) and the Owns files are clean: `All checks passed!` on `glossary_verify.py`, `common.py`, `generate.py`, `mine_glossary.py`, the new test. `ruff format --check` clean on the changed files except `mine_glossary.py`, which is also unformatted on `origin/main` (verified by formatting its `origin/main` copy), so I left it.
- `python -m pytest -p no:cacheprovider -o addopts="" -q` (`.venv/bin` first on PATH) → `5226 passed in 290.11s`.
- `procoder check --paths-from <git diff --name-only origin/main...HEAD>` → `procoder gate: 4 clean, 2 unformatted, 0 unchecked, 1 out of scope, 46 hygiene finding(s) (0 blocking)`; the unformatted files are this task file and `mine_glossary.py` (pre-existing). Before the `zip` fix below the gate had 1 blocking.
- `git diff --stat origin/main...HEAD`: `common.py`, `generate.py`, `glossary_verify.py`, `mine_glossary.py`, `pyproject.toml`, `tests/test_write_json_atomic.py` and this task file.

### ruff at py311

`ruff check .` now reports 57 findings, all in files outside Owns except one. **Fixed (Owns):** `glossary_verify.py:1641` B905 (`zip(terms, adjudications)` gets `strict=True`; `adjudications` comes from `ex.map` over `terms`, so the lengths are equal by construction; this finding was `BLOCKING` in the gate, hence the fix even though B905's autofix is "unsafe"). **Listed, not fixed (outside Owns):** UP017 `datetime.UTC` (review_requests.py 8, review_webhooks.py 2, review_glossary.py 2, review_server.py 1, tools/render_readme_table.py 1, tests/test_review_requests.py 9, tests/test_review_webhooks.py 1, tests/test_gen_loop_requests.py 1), B905 (repair.py 4, reflow.py 2, punctuation.py 1, review_apply.py 1, dub_signs_merge.py 1, tools/timing_compare.py 2, tools/model_bakeoff.py 1, tools/bakeoff.py 1, tools/asr_bakeoff.py 1, tests: test_reflow_properties 5, test_reflow 4, test_timing_compare 2, test_review_server 2, test_resumable_verify 1), UP035 (wiki_scope.py:53), UP041 (tests/test_repair_transport_retry.py 2). 28 are auto-fixable, 29 only with unsafe fixes. They will fail CI's `ruff check` for anyone's next branch from this one, so someone needs to fix them in a follow-up or the CI target should not move yet (Escalation 3).

### Escalations

1. **Permission behaviour changed slightly, on purpose.** The old stage-sidecar writes created the file with the process umask (`open(tmp, "w")`); the helper writes it with `SIDECAR_MODE` (0664, group-writable), as `common.atomic_write` does for every other sidecar and as its comment says every sidecar must be. For the caches and lastrun the helper keeps an existing file's mode and gives a new one 0644 (the old files got umask defaults, 0644 under the usual umask 022, or 0664 under the container's 002 per the `common.py:34` comment). Decide if you want the caches and lastrun at the umask-default as before; it would mean reading the umask, which I avoided because `os.umask` is not thread-safe.
2. **Other non-atomic or fixed-name shared JSON writes** (found by `grep` over `json.dump(` and `.tmp`; listed, not converted):
   - `generate.py:1310` the per-episode `<stem>.dubtitles.crash.json` (in place; diagnostic, one writer);
   - `glossary_acquire.py:1155` `_write_json`: atomic, but with a fixed `path + ".tmp"` (the pattern #47 called right); `glossary_verify.py` calls it and cleans up `gloss_path + ".tmp"` after a failure, and `glossary_verify.py` does so in two places; two writers to one glossary share that temp name;
   - `review_requests.py:701` and `:734` (the pending and running request files): fixed `.tmp` names, written by the review server and `gen_loop.sh`'s helper, so two writers can collide;
   - `mux.py:841` and `:1124` (the recovery marker, in place, small);
   - `tools/glossary_doctor.py:145` rewrites a glossary in place; `tools/reapply_glossary.py:149` rewrites an episode's conf (the cards) through a fixed `.tmp`; `scripts/migrate_write_v1_stamps.py:85` (a one-off script, in place).
   - Already atomic with unique temps: `acquire_cache.py`, `qc.py`, `decisions.py`, `repair.py` (`atomic_write`), and `common.atomic_write` itself. The heartbeat and run-status writers (`common.py`) have their own unique-temp code and were out of scope.
3. **`target-version = "py311"` is now live for CI.** If `ruff check .` is a CI step, it will fail on the 56 findings above until they are fixed; I did not look at the CI config for that. The lead decides whether the follow-up (one task, mostly `--fix`) lands before or with this.
4. `mine_glossary.py` was already unformatted on `origin/main`, so the gate lists it as unformatted; I did not reformat it (that would put a 1-line change into a larger diff).

## Round 2 (py311 lint, lead decisions)

**Outcome:** `ruff check .` is clean at `target-version = "py311"`, the full suite passes, and the gate has 0 blocking. All 57 py311 findings from round 1 are fixed, lint-only and behaviour-preserving. Commit `28d9d7e` on `fix/atomic-json`; not pushed. Escalation 1 is accepted as is, so nothing changed there.

### What changed

- **UP017 (`datetime.timezone.utc` to `datetime.UTC`), UP035 (`typing.Callable` to `collections.abc.Callable`), UP041 (`socket.timeout` to `TimeoutError`):** `ruff --fix`. All three are aliases of the same objects on Python 3.11 (`datetime.UTC is datetime.timezone.utc`, `socket.timeout is TimeoutError`), so nothing behaves differently. Files: `review_requests.py`, `review_webhooks.py`, `review_glossary.py`, `review_server.py`, `tools/render_readme_table.py`, `wiki_scope.py` (the UP035 fix also needed its import block re-sorted, I001, done by ruff), and the tests `test_review_requests.py`, `test_review_webhooks.py`, `test_gen_loop_requests.py`, `test_repair_transport_retry.py`.
- **B905 (28 `zip()` calls without `strict=`):** `strict=False` (today's behaviour) by default; `strict=True` only where equal length is provable from the code right there. The 8 `strict=True` sites:
  - `dub_signs_merge.py:455`: guarded by `if len(words_p) == len(words_s) >= 2` on the line above.
  - `punctuation.py:161`: `if len(a) != len(b): return False` on the line above.
  - `repair.py:990` (`gaps(old_words)` vs `gaps(new_words)`): `gaps` returns `len(words) + 1` items, and `len(old_words) != len(new_words)` returns earlier in the same function.
  - `repair.py:1002` (`zip(old_words, new_words)`): the same length check, same function.
  - `tests/test_reflow_properties.py:193` and `:221` (`zip(cards, groups)`): `assert len(cards) == len(groups)` earlier in the same test.
  - `tests/test_resumable_verify.py:18` (`dict(zip(TERMS, TITLES))`): two literal lists of five items each.
  - `tests/test_review_server.py:978` (`zip(cards, props)`): two literal lists of three items each.
    The other 20 are `strict=False`, because the lengths are not provable on the spot or are deliberately unequal: the adjacent-pair idiom `zip(times, times[1:])` (`tests/test_reflow.py` x3, `test_reflow_properties.py` x2), `reflow.py:409` (`st`/`en` are built to the same length, but cascades run between that and the zip) and `:612` (`times` comes from `time_cards`), `repair.py:624` and `:1027` (layout metrics tuples and a slack tuple, whose arity the code does not state), `review_apply.py:77` (`rows` vs `texts`, from the caller), `tools/timing_compare.py:325` and `:332`, `tools/asr_bakeoff.py:210`, `tools/model_bakeoff.py:99`, `tools/bakeoff.py:1116`, `tests/test_reflow.py:702`, `test_reflow_properties.py:232`, `test_timing_compare.py:718-719`, `test_review_server.py:2088`.
- **Two more lint-only edits the above caused:** `tests/test_review_server.py:2088` went over 130 characters with `strict=False`, so the tuple of four timestamps is now a local `stamps` (same values, same order); `tests/test_review_glossary.py`'s frozen-clock module fake had only `timezone`, and `review_glossary` now reads `datetime.UTC`, so the fake gets `UTC = real_dt.UTC` (the test failed once without it: `test_two_writes_in_the_same_clock_tick_keep_distinct_backups`).

### Evidence (verified)

- `ruff check .` → `All checks passed!` (before: `Found 57 errors`).
- `python -m pytest -p no:cacheprovider -o addopts="" -q` (`.venv/bin` first on PATH) → `5226 passed in 285.32s`. The first full run after the lint edits had `1 failed, 5225 passed` (the clock-fake test above); fixed, then re-run green.
- `procoder check --paths-from <git diff --name-only origin/main...HEAD>` (32 files) → `procoder gate: 21 clean, 10 unformatted, 0 unchecked, 1 out of scope, 512 hygiene finding(s) (0 blocking)`. Nine of the ten unformatted files were already unformatted on `origin/main` (checked by formatting their `origin/main` copies: `dub_signs_merge.py`, `mine_glossary.py`, `review_requests.py`, `review_webhooks.py`, `tools/bakeoff.py` and four test files), so I left them: reformatting them would bury the lint change. The tenth is this task file, which I formatted with `procoder format` (it also re-aligned the table and added blank lines in round 1's Result; no wording changed).
- The Owns list in the header covers every file touched; `git diff --stat origin/main...HEAD` otherwise lists round 1's files.

### Notes

1. `strict=True` on a zip that cannot be proven equal would turn a silent truncation into a `ValueError`; that is the reason for `False` as the default, and it is today's behaviour. The 20 `False` sites are candidates for `True` if anyone wants the extra check later, with a test per site.
2. No other file in those lists was edited, and none of the round 1 writers was touched.

## Round 3 (py310 target, critic K1)

**Outcome:** the critic's K1 is fixed with option (a). `ruff` now targets `py310`, every `datetime.UTC` is back to `datetime.timezone.utc`, and the 3.10-safe round 2 fixes stay. Commit `9f3e937` on `fix/atomic-json`; not pushed. `ruff check .` is clean, the full suite passes, the gate has 0 blocking, and every changed module imports under Python 3.10.22.

### What changed

- `pyproject.toml`: `target-version` `py311` to `py310`. UP017 only fires from py311, so no ignore entry is needed.
- UP017 reverted (`datetime.UTC` to `datetime.timezone.utc`) in `review_glossary.py`, `review_requests.py`, `review_server.py`, `review_webhooks.py`, `tools/render_readme_table.py`, and the tests `test_review_requests.py`, `test_review_webhooks.py`, `test_gen_loop_requests.py`, `test_review_glossary.py`. In `test_review_glossary.py` I also removed the `UTC = real_dt.UTC` line from the frozen-clock fake, which only existed for the UTC change.
- Kept: the B905 `strict=` edits (3.10), UP035 `collections.abc.Callable` (3.9), and UP041 `socket.timeout` to `TimeoutError` (alias since 3.10; it changed only `tests/test_repair_transport_retry.py`, so nothing outside tests needed reverting).
- Left alone, as instructed: the `requires-python` versus image mismatch (#102).

### Evidence (verified)

- No `.UTC` attribute remains: `grep -rn "\.UTC\b" --include=*.py .` returns nothing.
- Python 3.10: `uv venv --python 3.10` (3.10.22) with pysubs2 and jellyfish, a stub `faster_whisper`. Importing every changed non-test module printed `ok` for `common`, `dub_signs_merge`, `generate`, `glossary_verify`, `mine_glossary`, `punctuation`, `reflow`, `repair`, `review_apply`, `review_glossary`, `review_requests`, `review_server`, `review_webhooks`, `wiki_scope`, `tools.asr_bakeoff`, `tools.bakeoff`, `tools.model_bakeoff`, `tools.render_readme_table` and `tools.timing_compare`, with no failure. The critic's repro path, `review_glossary._write(path, b'{"a":1}\n')`, returned `g.json.bak-20261214T225918815306Z` instead of an `AttributeError`, and `common.write_json_atomic` ran.
- `ruff check .` gives `All checks passed!`; `ruff format --check` on the nine reverted files gives `9 files already formatted`.
- `python -m pytest -p no:cacheprovider -o addopts="" -q` (`.venv/bin` first on PATH) gives `5226 passed in 287.59s`.
- `procoder check --paths-from <git diff --name-only origin/main...HEAD>` gives `27 clean, 0 unformatted, 0 unchecked, 1 out of scope, 436 hygiene finding(s) (0 blocking)`.

### Notes

CI still tests only 3.11 and 3.13, so it cannot catch a 3.11-only call the way the 3.10 import run above did. That belongs with #102.

## Review

50c116f reviewer @ code-reviewer: PASS, verdict file reviews/20261214-atomic-json/reviewer-50c116f.json

390c59f critic @ critic: REJECT, verdict file reviews/20261214-atomic-json/critic-390c59f.json

Checked: HEAD is 390c59f (matches REVIEW_SHA); the criteria hash matches; 50c116f..390c59f touches only this task file, so the reviewer's PASS at 50c116f covers the same code. `ruff check .` → `All checks passed!`; `tests/test_write_json_atomic.py tests/test_review_glossary.py` → `142 passed`.

- **Round 1 (atomic JSON) holds:** `common.write_json_atomic` uses `mkstemp` in the target's directory, then fsync, chmod and `os.replace`, and removes the temp on any failure. All four #47 site groups call it with their old dump kwargs, and the glossary write stays under `glossary_lock.locked`. No new lock, no fixed `.tmp` left in the four files. The `glossary_verify` `zip(..., strict=True)` over `ex.map(_one, terms)` is safe. Spot-checked round 2's `strict=True` sites in `repair.py` (both guarded by the length check above them).
- **K1 [blocker] UP017 breaks the shipped container.** The image runs Python 3.10, not 3.11. `Dockerfile.builder:12` is `FROM mccloud/subgen:2026.06.2`, and the amd64 config of that tag (registry history) is `nvidia/cuda` 12.3.2 on `org.opencontainers.image.version=22.04`, with `python3` from apt. That is Ubuntu 22.04's Python 3.10. `datetime.UTC` is new in 3.11, and round 2 put it in four files the image COPYs (`Dockerfile.builder:81-83`): `review_glossary.py`, `review_requests.py`, `review_server.py`, `review_webhooks.py`.
  - Repro on Python 3.10.22, with `git archive` of the source tree plus pysubs2 and jellyfish: `review_glossary._write(path, b'{"a":1}\n')` → origin/main `ok`, HEAD `AttributeError module 'datetime' has no attribute 'UTC'`. That is the glossary save on the review page. The other sites are request and webhook timestamps.
  - CI tests only 3.11 and 3.13 (`.github/workflows/ci.yml:22`), so CI cannot catch it.
  - The other round 2 rewrites are 3.10-safe: `zip(strict=)` is 3.10, `socket.timeout is TimeoutError` since 3.10, `collections.abc.Callable` since 3.9.
  - Fix, the lead's or the user's call (escalate): (a) revert the UP017 edits, including the `UTC = real_dt.UTC` line in `tests/test_review_glossary.py`, and target ruff at `py310` to match the runtime image. UP017 only fires from py311, so no ignore is needed. (b) Keep `py311` and move the image to a Python 3.11+ base first. (c) Keep `py311` and add `UP017` to ruff's ignore list with a comment naming the image. Recommended: (a). `requires-python = ">=3.11"` in `pyproject.toml` already disagrees with the image. That mismatch predates this branch, so it is an escalation, not part of K1.
- Escalation 1 (sidecar mode 0664 / caches 0644) was accepted by the lead; nothing to add.

feef66b reviewer @ code-reviewer: PASS, verdict file reviews/20261214-atomic-json/reviewer-feef66b.json

5c3197e critic @ critic: PASS, verdict file reviews/20261214-atomic-json/critic-5c3197e.json

Checked:

- HEAD is 5c3197e (matches REVIEW_SHA); the criteria hash matches. 390c59f..5c3197e changes `pyproject.toml` (`target-version = "py310"`), puts `datetime.timezone.utc` back in the four runtime files, `tools/render_readme_table.py` and four test files, and drops the test fake's `UTC` line.
- `git grep "datetime.UTC"` at HEAD → no hits. `ruff check .` → `All checks passed!`.
- `git diff --stat origin/main...HEAD` is round 2's Owns list, unchanged.

- **K1 (390c59f) fixed:** in a fresh Python 3.10 venv with only CI's `pytest pysubs2 jellyfish`, temp HOME, the **full suite** gives `5226 passed in 267.72s`, the same count as the coder's 3.11 run. So no 3.11-only API remains anywhere the tests reach. Round 2's other rewrites (`zip(strict=)`, `TimeoutError`, `collections.abc.Callable`) are 3.10-valid.
- Round 1's atomic-JSON work is unchanged since my 390c59f read, so my checks there stand.
- The `requires-python = ">=3.11"` vs 3.10-image mismatch is pre-existing and stays an escalation for the lead (390c59f review).
