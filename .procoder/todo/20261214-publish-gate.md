# feat: publish gate, report-only by default (port 1 of #117, from the SaxxyToo fork)

Status: open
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

- [ ] PUBLISH_GATE off|report|enforce, default report (logged), invalid value refused; enforce refuses delivery and records it; report delivers and records findings.
- [ ] Checks reimplemented on our layout with thresholds as registry settings (fork defaults, documented as untuned); fork test cases ported plus mode tests; SaxxyToo credited (commit trailer, CHANGELOG line).
- [ ] Full suite and gate pass (pasted, .venv on PATH); `git diff --stat origin/main...HEAD` lists only Owns files (+ the one CHANGELOG line).

## Evidence

## Result
