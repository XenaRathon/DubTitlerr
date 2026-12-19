# fix(tools): offline tools stop treating unknown ASR confidence as clean (#112 follow-up to #180)

Status: closed 2026-12-19
Created: 2026-12-19
Type: code
Review: single
Assigned: coder (pi OpenDesign Go DeepSeek V4.1 Flash 1214) - core coder seat, idle; knows asr_result.py from #180 only by its task file, so the brief names every anchor
Reason: PR #180 (merge 4041c19) added `asr_result.py` with an explicit `confidence_source` (`whisper`, `partial`, `none`) and made production code treat unknown confidence as unknown. Three offline tools still read confidence with the old neutral defaults, so a backend without confidence looks clean in their reports. This is the follow-up #180 listed in its Result.
Owns: tools/glossary_asr_bakeoff.py, tools/model_bakeoff.py, tools/timing_compare.py, tests/test_offline_tools_confidence.py (new), changelog.d/offline-tools-confidence.md (new), .procoder/todo/20261219-offline-tools-confidence.md (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-offlinetools, branch `chore/offline-tools-confidence`, from origin/main 4041c19 (`.venv` is linked)

## Description

Read `/home/xena/work/code/DubTitlerr-offlinetools/asr_result.py` first (the module #180 added: `ASRWord`, `ASRSegment`, `ASRResult`, `from_faster_whisper`, `from_audiocpp`, `detect_confidence_source`, `missing_confidence_fields`, `confidence_from_dicts`), then the closed task file `/home/xena/work/code/DubTitlerr-asrresult/.procoder/todo/20261218-asr-result-confidence.md` (its Result, "Offline tools outside Owns" line). Unknown confidence is `None`, never a neutral number: a card is not marked clean and not dropped because of it, and the gap is counted and shown.

Three places still use the old defaults. Line numbers are on origin/main 4041c19 and may have moved; find them by the quoted code.

1. `tools/model_bakeoff.py` near line 172: the loop `for s in segs:` does `nsps.append(float(s.no_speech_prob))` and `lps.append(float(s.avg_logprob))`. A segment from a backend without those fields (the audio.cpp adapter reports them unknown) must not become a number. Skip unknown values for the statistics, count the segments with unknown values, and show that count wherever the tool prints or writes those statistics (summary and JSON).
2. `tools/timing_compare.py` near line 810: `by_nsp[bucket_nsp(c.get("no_speech_prob", 0.0))]` and `by_lp[bucket_lp(c.get("avg_logprob", 0.0))]` put a card with missing values into the cleanest bucket. Add an `unknown` bucket (in the same report shape as the existing buckets, markdown and JSON) and send cards whose value is missing or `None` there; keep the existing buckets and their numbers unchanged for cards that have values.
3. `tools/glossary_asr_bakeoff.py`: its `_Seg` adapter builds segments and words from a words file (around lines 361 to 403: `"prob": getattr(w, "probability", 1.0) or 1.0` and `"prob": min(1.0, math.exp(s.avg_logprob))`). A missing probability becomes 1.0 and a probability of 0.0 is turned into 1.0 by the `or`. Make it read confidence the way `asr_result.py` does (use its adapter or helpers rather than a second copy; no new dependency), write unknown as `None`, keep a real 0.0 as 0.0, and record the `confidence_source` of the run in the words file or report next to the existing metadata, so a later reader can tell Whisper confidence from none.

Out of scope: production code outside Owns (`generate.py`, `reflow.py`, `repair.py`, `hallucination.py`, `asr_result.py`), any new env var, Docker or image change, and any change to the numbers these tools print for Whisper input. Those numbers must stay byte-identical for input that has confidence; add a test that proves it for each tool.

Tests: new `tests/test_offline_tools_confidence.py`, one red-then-green test per item above with invented data (no real subtitle or dub text), plus the byte-identical Whisper-input checks. Each test must fail on origin/main without your change; run it first and paste the failure.

Changelog: one fragment `changelog.d/offline-tools-confidence.md` with a single `### Changed` line starting "Developer tools:". It is not a contract change (no env var, default, stamp, filename, route or image tag changes), so it gets no `### Contract changes` section; say so in the Result if you think otherwise.

Gate, from the checkout: `PATH="$PWD/.venv/bin:$PATH" python -m pytest -q tests/test_offline_tools_confidence.py`, then the full suite `PATH="$PWD/.venv/bin:$PATH" python -m pytest -o cache_dir=/tmp/pytest-cache-offlinetools` (the cache dir keeps a full /home from failing the run), then `PATH="$PWD/.venv/bin:$PATH" procoder check`. Paste exit codes and the last summary line of each in the Result. Commit as one `fix(tools): ...` commit with no AI trailer. Do not push. Leave the Evidence section, Status and the criteria boxes untouched.

## Acceptance criteria

- [x] `tools/model_bakeoff.py` no longer turns a segment without `no_speech_prob` or `avg_logprob` into a number, and reports how many segments had unknown values.
- [x] `tools/timing_compare.py` puts cards with missing `no_speech_prob` or `avg_logprob` into a separate `unknown` bucket in its markdown and JSON output, and its existing buckets are unchanged for cards that have values.
- [x] `tools/glossary_asr_bakeoff.py` writes unknown word confidence as `None`, keeps a real 0.0 as 0.0, and records the run's `confidence_source`.
- [x] Output for input that has confidence is byte-identical to before, shown by a test per tool; every new test fails on origin/main without the change.
- [x] The full suite and `procoder check` pass, and the diff touches only files listed under Owns.

## Evidence

<!-- close-gate:begin sha256=88d152bfa27fc547e2c23ee2fcdaa284942c1b5e35082a29b92ae1e147daf013 -->

Head: 60893f3bf85cb5c798ff3f2e9cf5a9deb2d10ea9
Criteria sha256: ac602c10d37f8d57777289538b16007ae4e564170890546468dd793c06799939

- reviewer: reviewer @ freebuff Muse Spark 1.3; review_sha 9b36b5caffc6cf279095421ecfe080079f67f75b; verdict PASS; file /home/xena/work/code/.team/reviews/20261219-offline-tools-confidence/reviewer-9b36b5c.json; findings: 0 blocker, 0 should-fix, 1 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50436100905/job/155621007122 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50436100905/job/155621006843 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50436100905/job/155621007255 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/155621140256                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50436101721/job/155621005236 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50436101721/job/155621005203 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50436101721/job/155621005100 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50436101721/job/155621005179 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50436101721/job/155621004922 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/50436101721/job/155621005235 |

<!-- close-gate:end -->

## Result

- `tools/model_bakeoff.py`: `run_model` reads `no_speech_prob`/`avg_logprob` with `None` for missing fields instead of `float(...)`; `summarise` skips `None` values in every statistic, counts segments with an unknown field as `unknown_confidence_segments` (only when non-zero, so confident Whisper JSON stays byte-identical), and `main` prints `unknown_conf <n>` in the summary for such runs; confident runs keep the exact old summary line and JSON keys.
- `tools/timing_compare.py`: `bucket_nsp`/`bucket_lp` return `"unknown"` for `None`; `build_episode_report` sends cards whose `no_speech_prob`/`avg_logprob` is missing or `None` to an `unknown` key in `kept_in_gap.by_nsp`/`by_lp` (only present when non-zero), leaving the existing buckets, their numbers and confident JSON byte-identical.
- `tools/glossary_asr_bakeoff.py`: `_decoded_words` now uses `asr_result`'s shared non-coercing `_adapt_segments` helper (not production's `from_faster_whisper`, which intentionally coerces 0.0/missing probability to 1.0 for #180 byte-identity), so a real 0.0 stays 0.0 and missing confidence becomes `None`; the no-word-timestamp fallback is `None` when `avg_logprob` is `None`; the words file records `confidence_source` next to `model`/`compute_type`/`beam_size`/`punctuation_restore`.
- `tests/test_offline_tools_confidence.py` (new): five tests with invented data, covering unknown handling in all three tools plus byte-identical confident/Whisper checks (model summary JSON + summary line, timing report JSON golden, glossary words/segments JSON goldens + `confidence_source`).
- `changelog.d/offline-tools-confidence.md` (new): one `### Changed` bullet starting "Developer tools:"; no `### Contract changes` section because this changes no env var, default, stamp, filename, route or image tag (only developer-tool reports for unknown confidence).
- Note: `tools/timing_compare.py` in this checkout has no markdown renderer or markdown output (it writes the JSON report via `--out` and prints the headline summary; spec-v3 also specifies JSON + printed summary), so the `unknown` bucket is in the JSON report shape (`kept_in_gap.by_nsp`/`by_lp`) and there was no markdown surface to update.

**Verification**

- Red on origin/main 4041c19: `PATH="$PWD/.venv/bin:$PATH" python -m pytest -q tests/test_offline_tools_confidence.py` -> exit 1; all 5 tests failed: `TypeError: '>' not supported between instances of 'NoneType' and 'float'` in `model_bakeoff.summarise`, `assert 1 == 2` in the `run_model` test, `TypeError: '<=' not supported between instances of 'NoneType' and 'float'` in `timing_compare.bucket_nsp`, `AttributeError: '_NoConfSeg' object has no attribute 'no_speech_prob'` in `glossary_asr_bakeoff._decoded_words`, and `KeyError: 'confidence_source'` in the glossary Whisper test.
- Targeted tests: `PATH="$PWD/.venv/bin:$PATH" python -m pytest tests/test_offline_tools_confidence.py` -> exit 0; `5 passed in 0.09s`.
- Full suite: `PATH="$PWD/.venv/bin:$PATH" python -m pytest -o cache_dir=/tmp/pytest-cache-offlinetools` -> exit 0; `6187 passed in 328.75s (0:05:28)`.
- Gate: `PATH="$PWD/.venv/bin:$PATH" procoder check` -> exit 0; `procoder gate: 5 clean, 0 unformatted, 0 unchecked, 0 out of scope, 74 hygiene finding(s) (0 blocking)`.
- `PATH="$PWD/.venv/bin:$PATH" python scripts/changelog_fold.py --version 0.4.5 --date 2026-12-19 --dry-run` -> exit 0; the fragment folded under `### Changed` without a contract line. Diff touches only Owns files; no push, no AI trailer.

### Review verdicts

9b36b5c reviewer @ freebuff Muse Spark 1.3: PASS, verdict file reviews/20261219-offline-tools-confidence/reviewer-9b36b5c.json (one nit: glossary_asr_bakeoff imports the private helper asr_result._adapt_segments; accepted, a public non-coercing adapter can follow with the next asr_result change)

### Review request at 9b36b5c

Single-pass review (developer tools only, no production code, no critic). REVIEW_SHA=9b36b5caffc6cf279095421ecfe080079f67f75b, CRITERIA_SHA256=ac602c10d37f8d57777289538b16007ae4e564170890546468dd793c06799939, VERDICT_FILE=/home/xena/work/code/.team/reviews/20261219-offline-tools-confidence/reviewer-9b36b5c.json, checkout /home/xena/work/code/DubTitlerr-offlinetools. Brief: /home/xena/work/code/.team/briefs/review-offline-tools.md.
