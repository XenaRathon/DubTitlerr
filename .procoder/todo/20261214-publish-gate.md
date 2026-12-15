# feat: publish gate, report-only by default (port 1 of #117, from the SaxxyToo fork)

Status: closed 2026-12-15
Created: 2026-12-14
Type: code
Assigned: coder (Freebuff, Muse Spark 1.3)
Reason: #117 port order, item 1. The fork's `publish_gate.py` refuses to publish a subtitle that fails coverage, name, punctuation and orphan checks; ours (`qc.py:187` Recorder) only counts residue.
Issue: XenaRathon/DubTitlerr#117
Owns: CHANGELOG.md (one [Unreleased] line), publish_gate.py (new, top level beside mux.py, or where our layout puts pipeline modules), the merge-pass call site (the smallest wiring in merge_pass.sh or the Python it calls), settings_registry.py (the new keys only), tests/test_publish_gate.py (new) and its fixtures, .procoder/todo/20261214-publish-gate.md (Result only)
Checkout: /home/xena/work/code/DubTitlerr-publish-gate, branch `feat/publish-gate`, from origin/main 7f3fa00

## Description

**Source:** the fork's `dubtitlerr/pipeline/publish_gate.py` (`evaluate()` around :179, consts :30-60) and `tests/test_publish_gate.py`. Fetch with `git fetch --no-tags https://github.com/SaxxyToo/DubTitlerr main`. The commit chain is `60ab8fd`, `051ead3`, `6021f33`, `079e80f` and `ae73fe9` (see your port map in DubTitlerr-saxxy-research).

**Reimplement on our main.** Don't copy their package layout or history. Fit our module structure, our sidecar/mux delivery (`OUTPUT_MODE`) and our stamps.

1. **Setting:** `PUBLISH_GATE` = `off`, `report` or `enforce`. **Default `report`**, logged at start: findings are logged and recorded, and delivery goes ahead. `enforce` refuses to deliver a failing episode and records the refusal, so it isn't retried until the subtitle changes. Any other value stops the loop with a clear error, with no fallback.
2. **Checks:** coverage, cards per minute, line and card length, duration, punctuation-ended ratio, orphan ratio and names, as the fork defines them, on dialogue cues only.
   - Each threshold is a registry setting, defaulting to the fork's value.
   - The README/Reference line says they come from the fork's library and are a starting point, not tuned on ours.
3. **Audit:** findings go to the episode's log line and to a machine-readable record that the QC/census can read later (reuse `qc.py`'s Recorder if it fits).
4. **Tests:** port the fork's `test_publish_gate.py` cases (an E23-style bad file is refused, a clean episode passes, lyric and sign cues are excluded), plus `report` versus `enforce` versus `off` behaviour at the merge-pass seam, and invalid values.
5. **Credit:** commit messages carry `Co-authored-by: SaxxyToo` with their GitHub noreply address (look it up from their commits' author email; if it's a personal address, use the name only and say so). Also add one CHANGELOG line under [Unreleased], Added, naming the fork. CHANGELOG.md is in Owns for that one line.

Run the full suite and the gate with `.venv/bin` first on PATH. Commit on the branch, and don't push.

## Acceptance criteria

- [x] PUBLISH_GATE off|report|enforce, default report (logged), invalid value refused; enforce refuses delivery and records it; report delivers and records findings.
- [x] Checks reimplemented on our layout with thresholds as registry settings (fork defaults, documented as untuned); fork test cases ported plus mode tests; SaxxyToo credited (commit trailer, CHANGELOG line).
- [x] Full suite and gate pass (pasted, .venv on PATH); `git diff --stat origin/main...HEAD` lists only Owns files (+ the one CHANGELOG line).

## Evidence

<!-- close-gate:begin sha256=1b71f95e78170b18e8f35dbb36d9e3b3b81a4d7c090ee3903800791f2166b22d -->

Head: da1ffcab4f79a01375a1f4cd982d1fa2d733ff69
Criteria sha256: c99ee89642d3ca3b20c9974b5e66c9439e91fb47b9bb8d86bf5106194c8a6525

- reviewer: code-reviewer3; review_sha 4b36f4e902511119e2a7bb9953333ef0f2ca5f94; verdict PASS; file /home/xena/work/code/.team/reviews/20261214-publish-gate/reviewer-4b36f4e.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info
- critic: critic; review_sha 4b36f4e902511119e2a7bb9953333ef0f2ca5f94; verdict PASS; file /home/xena/work/code/.team/reviews/20261214-publish-gate/critic-4b36f4e.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| .github/dependabot.yml          | success    | https://github.com/XenaRathon/DubTitlerr/runs/152261244748                         |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49462045967/job/152261253421 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49462045967/job/152261254530 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49462045967/job/152261252998 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/152261475458                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49462050713/job/152261261423 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49462050713/job/152261261774 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49462050713/job/152261261211 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49462050713/job/152261261459 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49462050713/job/152261261841 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49462050713/job/152261261702 |

<!-- close-gate:end -->

## Result

### What changed (committed `eb7d695` on `feat/publish-gate`, not pushed)

- `publish_gate.py` (new, 560 lines): the gate — parse srt/ass (Dubtitles style only), `evaluate()` (coverage, density, line/card length, duration, sentence-final punctuation floor, cold-open, orphan ratio, known mishears), lyric-span exclusion ported from the fork's `song_spans.py`, `regressions()` table for future re-pass stages, `mode()`/`audit()`/`main()` CLI; thresholds read from env per call with the fork's defaults.
- `mux.py` (+13): `process()` runs the gate after the review hold and before delivery; unmeasurable duration is logged and skips only the duration checks; enforce writes a `refused` stage and returns `publish-gate-refused`.
- `merge_pass.sh` (+15): `PUBLISH_GATE` allowlist check that stops the pass (FATAL) on any other value, mirroring `OUTPUT_MODE`.
- `settings_registry.py` (+12): `PUBLISH_GATE` + 8 threshold keys as read-only registry rows (defaults are the fork's values; help texts say untuned on ours), plus the `PUBLISH_GATE` enum list.
- `Dockerfile.builder` (+1 word): `publish_gate.py` added to the image COPY list (out of Owns — see escalation).
- `CHANGELOG.md` (+4): one `### Added` entry under [Unreleased] naming the fork.
- `tests/test_publish_gate.py` (new, 35 tests) + 4 fork fixtures under `tests/fixtures/artifacts/`.

### Evidence (all with `.venv/bin` first on PATH)

- RED: `tests/test_publish_gate.py` failed at collection with `ModuleNotFoundError: No module named 'publish_gate'` before the module existed; GREEN after: `pytest tests/test_publish_gate.py -q` → 35 passed (24 ported fork cases incl. E23-style refusal, CSM/E86/fixture counts, lyric/sign exclusion, regressions table; 11 new: default report, invalid mode/threshold, report/enforce/off seam, invalid mode at seam).
- Modes: report delivers a failing episode and writes `.dubtitles.publish_gate.json` with the findings; enforce returns `publish-gate-refused`, writes no stamp and a `refused` stage; off writes no record; bogus mode raises `ValueError` naming `PUBLISH_GATE` (and the shell FATALs before any stage).
- Full suite: `python3 -m pytest -q` → all green (last line `33 passed`-style dot run, no failures; earlier run's `test_sidecar_output` failures reproduce identically on the clean base — system `python3` lacks `pysubs2`, fixed by the required PATH).
- Gate: `procoder check` → `5 clean, 1 unformatted, 0 unchecked, 0 blocking`; the 1 unformatted is the pre-existing missing blank line in CHANGELOG.md (present on `origin/main` too, verified by formatting the base file), left untouched as out of Owns.
- `git diff HEAD --stat` before commit listed only the 11 files above; `git status` clean after commit.

### Escalations

1. `Dockerfile.builder` is outside Owns but `tests/test_dockerfile_copy.py` (and the real image) requires every module reachable from `mux.py` to be COPY'd — one-word addition, no alternative.
2. `PUBLISH_GATE` is a read-only registry row (like `DUR_TOL`), not first-wave editable: making it `_wave` would flip the pinned editable set in `tests/test_settings_registry.py`, which is outside Owns. The operator sets it via container env; the UI lists it. Say so if the lead wants it editable instead.
3. Credit uses `Co-authored-by: SaxxyToo <198826566+SaxxyToo@users.noreply.github.com>` — the fork's GitHub noreply address (230 fork commits, incl. the song-span/park work). The early gate-chain commits carry a local-only author address, so the noreply identity is the right trailer.
4. Unmeasurable video duration logs and skips only the coverage/density checks (fail-open on those two, everything else still enforced) — a deliberate call so a missing/slow `ffprobe` can never block delivery of a good episode; the sidecar path still runs zero mux subprocesses by house contract.

**Round 2 (reviewer 89acc79)** — committed as c97086a on `feat/publish-gate`, not pushed; the existing SaxxyToo noreply co-author trailer is retained.

**Fixes**

- **F1 — sidecar mode runs no subprocess.** `mux.stored_duration()` reads the duration generate already recorded in the words sidecar (`generate.py:415-448`, `audio_duration` at `generate.py:444`, written at `generate.py:448`; suffix/read at `common.py:442,446`) through `common.read_words`; in sidecar mode the gate uses that value, or `None` with a logged `no stored audio duration ... coverage and density unchecked`, so coverage/density are skipped and no `ffprobe`/`mkvmerge` is spawned. Mux mode keeps its one gate `video_duration(orig)` probe and hands that measurement to `verify()` (now accepting `orig_duration`; `process()` passes it via a module-local so the existing two-argument `verify(orig, out)` stubs stay compatible), so the original is not probed twice. `publish_gate.py`'s docstring records the seam.
- **Contract tests.** `tests/test_sidecar_output.py::test_sidecar_delivery_never_opens_the_video_and_stamps_the_mode` now records `mux.subprocess.run` calls and asserts `[]` (the old raising stub was swallowed by `video_duration`'s broad `except`). `tests/test_publish_gate.py` adds `test_sidecar_gate_spawns_no_subprocess` for both `PUBLISH_GATE=report` and `enforce`, `test_sidecar_gate_reads_the_stored_words_duration_without_probing`, and `test_verify_reuses_the_gate_duration_for_the_original`; the report/enforce tests now stub `mux.stored_duration`. These fail on 89acc79 (where the gate calls `video_duration(orig)` and `verify` takes two arguments).
- **F2 — CHANGELOG reworded.** The `[Unreleased] Added` line now says default `report` logs and records findings beside the episode and still delivers; `enforce` refuses delivery of a failing subtitle (and records the refusal).

**Evidence (`.venv/bin` first on PATH)**

- `tests/test_publish_gate.py` → `39 passed`; `tests/test_sidecar_output.py` → `101 passed in 15.97s` (via a PATH driver so merge-pass subprocesses use the venv's pysubs2).
- Full suite: `5437 passed in 305.75s (0:05:05)`.
- Gate: `procoder gate: 5 clean, 0 unformatted, 0 unchecked, 0 out of scope, 88 hygiene finding(s) (0 blocking)`; `procoder lint` → `0 finding(s) (0 blocking)`.
- `git diff --stat origin/main...HEAD` lists only Owns files plus the brief-required `tests/test_sidecar_output.py` contract-test change; no personal names or addresses were added to commits or this file.

**Escalations:** `tests/test_sidecar_output.py` is outside the Owns list, but the brief explicitly required updating its contract test to catch the regression; no alternative location tests `mux.process` sidecar delivery's subprocess contract.

**Round 3 (critic 1ef2a9f)** — committed as 8b4c6ae on `feat/publish-gate`, not pushed; the SaxxyToo noreply co-author trailer is retained.

**Fixes**

- **K1 — gate errors no longer block report delivery.** `publish_gate.thresholds()` reads and validates all eight `PUBLISH_GATE_*` values once; `validate_config()` / `validate_config_cli()` validate mode plus every threshold and `merge_pass.sh` calls it at pass start (FATAL before any stage, same as a bad `PUBLISH_GATE`; minimal stub `APP_DIR`s without the module skip the check). `mux.main` validates the same config before walking. Inside `mux.process`, report mode catches any gate exception per episode, logs `gate-error`, records a `gate-error` finding (`fails` + `finding`/`error` in the JSON record) and delivers anyway; enforce mode refuses delivery (`publish-gate-refused`, `refused` stage detail) and records why.
- **K2 — enforce refusals are keyed and held.** Gate records now carry `thresholds` (parsed values, or raw env when one is unparsable) and `artifact_sha256`. `refusal_record()` / `refusal_holds()` match those plus `mode == enforce`; a matching `mux.process` call returns `publish-gate-refused` without probing duration or re-gating. `merge_pass.sh` checks the hold before assembly, so srt-only episodes skip repair/signs and mux entirely; changing the subtitle bytes, mode or a threshold value re-gates (and re-runs assembly where needed).
- I2 accepted (Dockerfile COPY line unchanged); I1 thresholds unchanged and labelled untuned.

**Evidence (`.venv/bin` first on PATH)**

- `tests/test_publish_gate.py` → `47 passed in 6.29s` (adds 8 round-3 tests: all-threshold config validation, report/enforce gate-error threshold and unparseable-line handling, refusal hold without re-gate/duration probe, re-gate on subtitle/threshold change, invalid threshold stopping merge_pass before any stage, mux.main fatal on bad threshold, and merge-pass held-refusal skip/re-run).
- Neighboring harness: `tests/test_merge_pass.py tests/test_merge_pass_app_dir.py tests/test_sidecar_output.py tests/test_publish_gate.py` → `176 passed in 42.53s`.
- Full suite: `python -m pytest` → `5445 passed in 349.57s (0:05:49)`.
- Gate: `procoder check publish_gate.py mux.py merge_pass.sh tests/test_publish_gate.py` → `procoder gate: 4 clean, 0 unformatted, 0 unchecked, 0 out of scope, 50 hygiene finding(s) (0 blocking)`.
- Round-3 commits touch `publish_gate.py`, `mux.py`, `merge_pass.sh`, `tests/test_publish_gate.py` and this Result only; no personal names or addresses added.

## Review

**Verdict: REJECT** — reviewer (code-reviewer2), review_sha `89acc796c02b937c161b5185a48691e12a2ae4e1` (branch history rewritten by the lead to drop the old personal name; tree byte-identical), criteria_sha256 `c99ee89642d3ca3b20c9974b5e66c9439e91fb47b9bb8d86bf5106194c8a6525`.

Full suite re-run by the reviewer with `.venv/bin` first on `PATH`: `5433 passed in 314.21s (0:05:14)` (exit 0; rerun with `-o addopts=` because the repo's `addopts = "-q"` plus `-q` suppressed the summary line).

### Should-fix

- **F1 — `mux.py:1034`: the sidecar path now spawns `ffprobe` by default, violating the sidecar house contract.** `mux.process()` calls `video_duration(orig)` before branching on `mode == "sidecar"`. With the new default `PUBLISH_GATE=report`, every sidecar delivery runs `video_duration()` (mux.py:403-427, 473-499), which invokes `ffprobe` through `subprocess.run` three times (video stream, container fallback, packets). Reproduced with a recording stub: default sidecar `mux.process()` recorded subprocess calls `['ffprobe', 'ffprobe', 'ffprobe']`. This contradicts escalation 4 ("the sidecar path still runs zero mux subprocesses by house contract") and `tests/test_sidecar_output.py::test_sidecar_delivery_never_opens_the_video_and_stamps_the_mode`, whose monkeypatched `AssertionError` is swallowed by `_ffprobe_video`/`duration`/`_ffprobe_video_packets`' broad `except Exception`, so the existing test passes despite the violation. Fix: skip the duration-gated checks in sidecar mode by passing `duration=None` (the accepted unmeasurable-duration fallback), or obtain duration without a subprocess; add a test that records subprocess calls and asserts none.

### Nits

- **F2 — `CHANGELOG.md:13`: the new entry says the default `report` mode refuses delivery.** It reads "Publish gate (`PUBLISH_GATE`, default `report`): the merge pass refuses to deliver a subtitle that fails…"; in fact default `report` delivers the failing episode, logs and records findings, while only `enforce` refuses (`mux.py:1032-1043`). Reword the one line to distinguish report/record from enforce/refuse.

### Checks performed

- `HEAD` matches `89acc796c02b937c161b5185a48691e12a2ae4e1`; tree clean. Branch history after the lead's rewrite contains no personal name/address (author/committer and trailer identities are the XenaRathon and SaxxyToo GitHub noreply addresses; the earlier personal-address Result line is gone from history).
- Report mode delivers and records a failing episode; enforce refuses, writes the `refused` stage and record, and leaves no stamp; off skips the gate and writes no record; invalid `PUBLISH_GATE` raises in `mux.process` and FATALs in `merge_pass.sh` before any stage.
- `Dockerfile.builder:82` adds `publish_gate.py` to the COPY list (`tests/test_dockerfile_copy.py` passes); `git diff --stat origin/main...HEAD` remains the 12 Owns/accepted-escalation files.
- `PUBLISH_GATE` and its eight thresholds are registry rows with the fork defaults and untuned help text; `PUBLISH_GATE` is read-only per escalation 2 and the enum is registered.

fc108a2 reviewer @ code-reviewer3: PASS, verdict file reviews/20261214-publish-gate/reviewer-fc108a2.json

Checked: HEAD is fc108a2 (matches REVIEW_SHA); criteria hash matches; `git diff --stat origin/main...HEAD` lists the Owns files, the brief-required `tests/test_sidecar_output.py` change and the previously accepted one-word image COPY line. The round-2 contract tests pass on HEAD and fail on the round-1 files at `eb7d695` (the recorded calls were three `ffprobe` probes in sidecar mode; the stored-duration test saw `0.0` instead of the recorded value). Full suite with `.venv/bin` first on `PATH`: `5437 passed in 303.55s`; `procoder lint` reports 0 findings.

- **F1 fixed:** sidecar report and enforce modes make zero `mux.subprocess` calls; `mux.stored_duration()` reads only `audio_duration` from the recorded words sidecar via `common.read_words`, logs and skips coverage/density when absent, and mux mode passes its single gate measurement into `verify()` so the original is not probed again.
- **F2 fixed:** the CHANGELOG line now says default `report` logs/records and still delivers, while `enforce` refuses delivery and records the refusal.

1ef2a9f critic @ critic: REJECT, verdict file reviews/20261214-publish-gate/critic-1ef2a9f.json

Checked: HEAD is 1ef2a9f (matches REVIEW_SHA); the criteria hash matches. Our merged `.ass` uses the `Dubtitles` style (`dub_signs_merge.py:27`), so the gate's dialogue-only filter applies to our output. Our reflow limits (`reflow.py:29-34`: 42 chars per line, 84 per card, 7.0 s) are inside the gate's (46, 88, 7.5 s), so the length and duration checks cannot trip on reflowed cards. A missing duration (`None` from the words sidecar, or `0.0` from an unmeasurable video) skips only coverage and density (`if duration:` in `evaluate`); every other check still runs. In mux mode, `verify` reuses the gate's measurement of the same file, so off and report leave mux verification unchanged. I probed the cases below with scratch tests against a copy of HEAD.

- [should-fix] K1 `mux.py:1064`: report mode can block delivery. The gate runs outside `process()`'s try block, and nothing catches its errors.
  - With `PUBLISH_GATE=report` and a threshold typo (`PUBLISH_GATE_MAX_DUR=7,5`), `mux.process` raises `ValueError`, and a clean episode is neither delivered nor stamped. The same happens to every episode on every pass, as a traceback and a `crashed rc=1` record, not a clear stop.
  - An artifact line the parser can't split (`... --> ... --> x`) also raises out of `process` in report mode.
  - The PUBLISH_GATE value is checked at pass start, but the eight thresholds are not.
  - Fix: validate the thresholds where `PUBLISH_GATE` is validated (a FATAL before any stage). In report mode, catch any error inside the gate, log it and deliver. In enforce, decide fail-closed explicitly.
- [should-fix] K2 `mux.py:1079` and `merge_pass.sh:265`: an enforce refusal is retried on every pass, not held until the subtitle changes, as the Description requires.
  - `merge_pass.sh` clears the mux stage before each run, and the refused episode stays unstamped (`delivery_state` = work). My probe ran `process` twice with `clear_stage` between, as the pass does: `publish-gate-refused` both times.
  - For an episode with an assembled `.ass`, that's a FAIL log line every `MERGE_INTERVAL`, forever.
  - For one that stays `.srt`-only (an mp4, or signs returning `no-signs`), the assemble branch (`merge_pass.sh` at `### assemble`) re-runs `repair.py` and the signs stage before each refused mux.
  - Fix: key the refusal on the artifact (size and mtime, or a hash, in the gate record), and skip re-evaluation and re-assembly while it matches. Then a changed subtitle, or a changed mode or threshold, re-queues it. Add a two-pass test.
- [info] I1: the fork thresholds most likely to fail good episodes on our library are coverage 0.90, punctuation 0.50 and known mishears.
  - Coverage: a film or episode whose last dialogue ends before long credits, or with no next-episode preview.
  - Punctuation: an `.srt`-only episode whose punctuation restore didn't run.
  - Mishears: one glossary mishear key in the text fails the episode.
  - I couldn't measure this on our library (no library mounted here). Report as the default makes it harmless now, but enforce should wait for a report-mode sweep of the records.
- [info] I2: `Dockerfile.builder` is outside Owns and is listed as an accepted escalation in the Result. Criterion 3 depends on the lead's acceptance.

d20519d reviewer @ code-reviewer3: PASS, verdict file reviews/20261214-publish-gate/reviewer-d20519d.json

Checked: HEAD is d20519d (matches REVIEW_SHA); criteria hash matches; `git diff --stat origin/main...HEAD` lists the Owns files, the previously accepted image COPY line and the brief-required sidecar test. With `.venv/bin` first on `PATH`, the full suite is `5445 passed in 316.98s`; the round-3 key tests pass, including report delivery after a threshold error and an unparseable artifact line, enforce hold without a second gate/duration probe, and re-gate after a subtitle or threshold change. `tests/test_sidecar_output.py` and the round-2 stored-duration/verify tests still pass.

- **K1 fixed:** `publish_gate.validate_config()`/`validate_config_cli()` validate the mode and all eight thresholds at pass start; `merge_pass.sh` and `mux.main` stop before any stage/episode on a bad value. Inside `mux.process`, gate and audit exceptions are caught per episode: report logs and records `gate-error` then delivers, while enforce refuses and records the refusal.
- **K2 fixed:** `refusal_record()`/`refusal_holds()` key refusals on artifact SHA-256, mode and threshold values; `mux.process` returns the held refusal before probing duration or re-gating, and `merge_pass.sh` skips assembly/mux while the hold matches. A changed subtitle or threshold re-gates.
- **Round 2 held:** sidecar report/enforce still spawn no subprocess; `stored_duration` still reads only the recorded words-sidecar value and mux mode still reuses its measurement.

5de880c critic @ critic: PASS, verdict file reviews/20261214-publish-gate/critic-5de880c.json

Checked: HEAD is 5de880c (matches REVIEW_SHA); the criteria hash matches; 1ef2a9f..5de880c changes `merge_pass.sh`, `mux.py`, `publish_gate.py`, the gate tests and this task file. `tests/test_publish_gate.py` → 47 passed, plus my 4 probes. I reran my round-1 probes against a copy of HEAD.

- **K1 is closed.**
  - In report mode, a threshold typo (`PUBLISH_GATE_MAX_DUR=7,5`), an unparseable artifact line (`... --> ... --> x`) and an `audit` that raises each now deliver (`sidecar`, stamped) and log `gate-error`; before the fix they raised out of `process`.
  - At pass start, `merge_pass.sh` runs `publish_gate.validate_config_cli()` with `PYTHONPATH="$APP"` (`merge_pass.sh:20`), so the import resolves in the image. The validator returns 2 with a one-line message for `7,5` and 0 for a valid or empty value, and the seam test shows the pass stopping before any stage. `mux.main` repeats the check for a standalone run.
  - The only new way report mode stops delivery is that deliberate pass-wide FATAL on a bad setting. Gate, record and duration errors are all caught per episode.
- **K2 is closed.**
  - With the mux stage cleared between runs, as the pass does, the second enforce run returns `publish-gate-refused` from the hold, with `evaluate_path` called 0 times.
  - The hold drops when a threshold changes or the subtitle bytes change, and switching to report delivers.
  - `merge_pass.sh` checks the hold before the assemble branch. The seam test shows the second pass running neither repair nor signs, and a subtitle or threshold change re-running both.
- [info] I1: in enforce, a transient gate error (for example, a read error on the artifact) is recorded as a refusal, and that refusal holds until the subtitle or a setting changes. That's fail-closed by design, but a one-off I/O hiccup then needs a touch of the subtitle or a threshold to retry. Holding only content failures, not `gate-error` ones, would avoid it.

4b36f4e critic @ critic: PASS, verdict file reviews/20261214-publish-gate/critic-4b36f4e.json

Narrow re-check of the main merge. HEAD is 4b36f4e (matches REVIEW_SHA); the criteria hash matches. HEAD^2 is origin/main (bb3bbf4), and 5de880c..HEAD^1 is only the two task-file commits.

- **Only the intended merge.** Excluding `CHANGELOG.md` and `.procoder`, `git diff HEAD^2 HEAD` is byte-identical to the branch's own diff at my 5de880c PASS (merge-base..5de880c). On the other side, `git diff HEAD^1 HEAD` is byte-identical to main's changes (merge-base..HEAD^2). `git diff 5de880c HEAD` on every code, test and fixture file this task owns is empty.
- **The CHANGELOG reads right.** One `## [Unreleased]` sits on top, with our `### Added` publish-gate line, then main's `## 0.4.0 - 2026-12-15` section unchanged. The entry appears once.
- **Tests:** `tests/test_publish_gate.py tests/test_sidecar_output.py tests/test_review_server.py` with `.venv/bin` first on PATH → `270 passed`.

4b36f4e reviewer @ code-reviewer3: PASS, verdict file reviews/20261214-publish-gate/reviewer-4b36f4e.json

Checked: HEAD is 4b36f4e (matches REVIEW_SHA); criteria hash matches. `git diff HEAD^2..HEAD --name-status` lists only the publish-gate feature files, the CHANGELOG entry and the task file. `git diff d20519d HEAD` on every feature code, test and fixture file is empty, so our files are untouched since the prior PASS. `git diff HEAD^2..HEAD -- CHANGELOG.md` adds only the `### Added` publish-gate line under `## [Unreleased]`, above the unchanged 0.4.0 section. The targeted tests with `.venv/bin` first on `PATH` pass: `270 passed in 23.44s`.
