# fix: rejected names, publisher and acquire speed, status labels

Status: open
Created: 2026-12-29
Type: code
Assigned: coder (dubtitlerr-coder5), reviewer: (dubtitlerr-reviewer), critic: (dubtitlerr-critic)
Owns: glossary_acquire.py, tools/export_subtitles.py, tools/publish_subtitles.sh, the status page labelling code, tests/
Review: full
Route: none

## Description

Checkout /home/xena/work/dubtitlerr/DubTitlerr-batchg, branch fix/gloss-perf-status. Fix GitHub issues #385, #392, #390 and #401 (read each with gh issue view). Do not edit glossary.py, decisions.py, review_server.py, mux.py, repair.py or web/: other open branches change them. Each bug fix lands with a test that fails without it; performance fixes report a before/after timing on a small input.

## Acceptance criteria

- [ ] The four issues are fixed with tests.
- [ ] `procoder check` has no blocking finding.

## Evidence

## Result

**Outcome:** #390 and #401 are fixed and tested on this branch. **#385 and #392 are not changed here**, so the first criterion is not met on this branch alone. The unmerged branch `fix/glossary-tools` (task `20261228-glossary-tools`, `dbd352b0` to `98aad5d5`) already fixes both, including the miner half of #385. A second version here would conflict in `glossary_acquire.py`.

### What changed

- `tools/export_subtitles.py`: `completed_episodes` walks `<media_root>/<show>` only. A symlinked show folder, `..` or a missing folder yields nothing, as the library walk did. `tools/publish_subtitles.sh` needed no change.
- `review_status.py`: under a `MERGE_ROOTS` entry the show is the first folder and an episode with no season folder has an empty season. A film loose in the root is its own show. Paths outside every root keep the old labelling.
- `tests/test_export_subtitles.py`, `tests/test_review_status.py`: tests for both.
- `changelog.d/publish-walk-status-label.md`: two Fixed entries (outside `Owns:`; the agent guide requires a fragment).

### Verification

- **#390:** `test_completed_episodes_visits_only_the_shows_own_folder` failed before the fix and passes now. The flat-episode and does-not-leave-the-library tests passed before and after: they pin unchanged behaviour.
- **#390 timing**, synthetic library of 100 shows (301 directories) on local disk, one call per show: before 0.217 s and 30100 directory visits; after 0.003 s and 300.
- **#401:** the flat-episode, longest-root and loose-film tests failed before the fix and pass now. `web/src/pages/Dashboard.svelte:290` prints the season as plain text, so an empty one is a blank cell (read, not run in a browser).
- **Suite:** `.venv/bin/python -m pytest -n auto`: 7711 passed, 1 skipped, 18 warnings.
- **Gate:** `procoder check` with `.venv/bin` first on `PATH`: 0 blocking, 167 hygiene findings. Without that `PATH` it reports the Python tests as failed (`0 passed, 0 failed`).
- **#385, #392:** nothing run here. The other task's Result reports its own tests and a 17x speedup for #392.

### Behaviour notes

- **Deeper layouts (#401):** for `<root>/<category>/<Show>/<Season>/<episode>` the status page now names the category as the show, as the issue's proposal and the webhook resolver do. The shipped and documented `MERGE_ROOTS` values point at the folder that holds the shows (`compose.yaml:46`, `.env.example:23-24`, `docs/wiki/Your-First-Show.md:113`), so the normal layout is unaffected; a root set one level higher would label every show with the library folder.
- **Nested shows (#390):** `--show X` no longer finds a folder `X` nested below another top-level folder. The publish script lists only top-level folders, so this affects only a hand-set `SHOWS` naming a nested one.

### Escalations

- **Lead decision, #385 and #392:** merge `fix/glossary-tools` first and close them against it, or re-scope this task.
- **Outside `Owns:`, seen in the full run:** `tests/test_repair_transport_retry.py:267` raises `IndexError` in its server thread and pytest reports it as a warning. `ruff format --check .` also lists 7 files this branch does not touch, among them `tests/test_acquire_cache.py`.
