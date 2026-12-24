# feat(subtitles): download ready-made subtitles for an exact match

Status: open
Created: 2026-12-24
Type: code
Review: full
Route: none
Story: #221 (epic #218, sprint 017)
Assigned: coder (code-coder)
Reason: saves users a whole transcription; writes files beside their media from a public repo.
Owns: a new module for subtitle download, review_server.py, review_auth.py, web/, tests/, docs/wiki (one section), changelog.d/, Dockerfiles only if the new module needs a COPY line, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-subdl, branch `feat/subtitle-download`
User decision (2026-12-23): fix rounds after rejections are pre-approved.

## Description

Read `~/work/code/.team/roles/coder.md`, `AGENTS.md`, `/home/xena/.agents/skills/test-driven-development/SKILL.md` and `/home/xena/work/code/.team/research/community-sharing-design.md` (with its lead corrections). Source: the public repo XenaRathon/DubTitlerr-subtitles (branch master; `.ass.xz` and `.srt` plus per-show manifests; read the real layout first).

User decision: a match is trusted on show, episode, release name and running time. **Exact matches only** in this story; near matches wait for retiming (#222). From the review page a user checks an episode for a ready-made subtitle, sees what was found, and downloads it beside the video. Never overwrite an existing subtitle or anything a human reviewed. Fixed host; reject path dot segments, encoded or not, and redirects off the host; size and time limits (including decompressed size); verify what the manifest lets you verify, and say in Result what it does not let you verify. A downloaded subtitle must never be republished as this install's own work. A failed download leaves files untouched. Decide how the pipeline treats an episode that now has a downloaded subtitle (it must not re-transcribe over it) and say so in Result.

#81 is in flight on another branch and changes `community_glossary.py`, `review_server.py`, `review_auth.py`, `repair.py` and the Glossary page: keep your edits to shared files small and put your logic in your own module. You will rebase once #81 merges.

Test first with a fake server; no real network in tests. Gate: module and web tests, Playwright for the page, full suite once, `git diff --name-only origin/main | PATH=<venv>:$PATH procoder check --paths-from -` (venv /home/xena/work/code/DubTitlerr/.venv). Screenshots at 390 and 1440 with sample data into /home/xena/work/code/.team/review/subtitle-download/. One `## Result` heading, leave the evidence section empty, Conventional Commits, no AI trailers, don't push. Then `touch /home/xena/work/code/.team/notes/subtitle-download.done`.

Added 2026-12-24: a manifest entry may have `files.ass` = null (`.srt`-only entries, coming with #258). Offer the `.srt` for those, never build an `.ass.xz` name from the title, and test it.

## Acceptance criteria

- [ ] Only an exact match (show, episode, release, running time) is offered.
- [ ] A download never overwrites an existing or reviewed subtitle, and a failed one leaves files untouched.
- [ ] A downloaded subtitle is not re-transcribed over and not republished as the user's own.

## Evidence

## Result

Outcome: ready-made subtitle lookup/download remains exact-match only and refuses existing subtitles, stamps, embedded Dubtitles tracks and human review evidence. This fix round closes the reviewer REJECT: review protection reads `conf.json` through `common.out_path` so `OUTPUT_ROOT` installs keep human-reviewed episodes protected; same-origin redirects must stay inside the configured repository path and carry no dot segments; the match card lists every published format path.

1. **What changed.**
   - `subtitle_download.py`: `_human_review_reason` opens `common.out_path(stem + ".dubtitles.conf.json")` instead of the bare media path. `_RedirectGuard` now takes the base URL path and refuses redirects whose resolved or raw `Location` path has dot segments (raw or percent-encoded) or falls outside the configured repository path prefix; `_fetch` passes that prefix and preserves the specific redirect refusal message.
   - `tests/test_subtitle_download.py`: 58 tests (was 54). Added red-first coverage for an OUTPUT_ROOT conf decision counting as human review, same-origin redirect to another repo refused, same-origin dot-segment redirect refused, and a redirect inside the fixed repository path still followed.
   - `web/src/App.svelte`: match card now renders every entry in `match.formats` as its own path line instead of only the first format.
   - `web/tests/browser/subtitle-download.spec.ts`: exact-match browser test asserts both `.ass.xz` and `.srt` paths are shown; keeps desktop and mobile axe checks.
   - `docs/wiki/How-To-Guides.md`: refusal section notes OUTPUT_ROOT review evidence, fixed repository redirect scope and dot-segment redirect refusal.
   - `changelog.d/subtitle-download.md`: added Fixed section for the three corrections.
   - Commits: `3159f38` tests first; `28342da` fix + docs/changelog; `7d46a62` merge `origin/main` (to keep the gate diff scoped to this task); branch not pushed.

2. **Evidence.**
   - Red phase before implementation: `pytest tests/test_subtitle_download.py -q` -> 3 failed, 55 passed (OUTPUT_ROOT human review, redirect to another repo, dot-segment redirect); positive within-repo redirect passed. Before rebuilding, Playwright `subtitle-download.spec.ts` -> 2 failed, 4 passed (desktop and mobile exact-match test missing the `.srt` path).
   - Python targeted after fix: `pytest tests/test_subtitle_download.py tests/test_subtitle_routes.py -o addopts="" -q` -> `66 passed in 25.46s` (58 module + 8 route), exit 0.
   - Web after fix: `npm run format:check` clean; `npm run check` -> 0 errors, 0 warnings; `npm test` -> 126 pass, 0 fail; `npm run build` -> built; `npm run test:browser -- subtitle-download.spec.ts` -> `6 passed (13.3s)`, exit 0.
   - Full Python suite after final changes (with merged origin/main): `PATH=<venv>/bin:$PATH pytest -o addopts="" -q --disable-warnings` -> `6863 passed, 1 skipped, 2 warnings in 380.77s (0:06:20)`, exit 0.
   - Gate: `VENV="$(cd ../DubTitlerr/.venv && pwd)" && git diff --name-only origin/main | PATH="$VENV/bin:$PATH" procoder check --paths-from -` -> exit 0, `9 clean, 1 unformatted, 5 unchecked, 2 out of scope, 120 hygiene finding(s) (0 blocking)`. The unformatted file is this task file's lead-written `## Review` trail missing a blank line before findings (outside Result-only scope); unchecked findings are advisory (root prettier plugin resolution for web files and upstream task paths), no blocking findings.
   - Reviewer S1 verified by `test_a_recorded_decision_under_output_root_counts_as_human_review` plus existing overwrite/refusal tests in the 66-test run.
   - Reviewer N1 verified by `test_a_same_origin_redirect_to_another_repo_is_refused`, `test_a_same_origin_redirect_with_dot_segments_is_refused`, `test_a_redirect_within_the_fixed_repository_is_followed`, and the existing off-host redirect test.
   - Reviewer N2 verified by the exact-match browser test asserting both published paths (`6 passed` desktop + mobile) while `expectNoAxeViolations` still passes.
   - Acceptance criteria 1 and 3 remain covered by the full 66-test targeted run and 6863-test suite; the accepted null-ASS SRT-only path and stamp/export behavior are unchanged.

3. **Escalations.**
   - Reviewer info I1 (cross-PR #221/#258): the `origin == "shared"` skip guard belongs in `tools/export_subtitles.py` on the sibling #258 branch, outside this worktree's `Owns`; the sibling `fix/publisher-gaps` task implements and tests that guard (`_stamp_is_shared` in eligibility, fingerprint and export). Keep the merge-order note: #258's guard must be present before downloaded stamps can be seen as sidecar deliveries by the exporter.
   - Advisory gate items (non-blocking): missing docstrings/complexity C901 in existing modules; root `procoder check` cannot resolve web prettier plugins (the repo's own `web` format:check passes).

## Review

83b6cb9 reviewer @ code-reviewer: REJECT, verdict file reviews/20261224-subtitle-download/reviewer-83b6cb9.json
criteria 2/3 met; not met: 2 (Existing subtitles, stamps, embedded Dubtitles tracks, failed hashes, xz bombs/truncation/trailing bytes, and stamp-write rollbacks are properly guarded via exclusive os.link. However, _human_review_reason() opens stem + '.dubtitles.conf.json' without common.out_path(), so when OUTPUT_ROOT is set it misses stored decisions.for_orig() verdicts (see S1).)
1. [S1] `subtitle_download.py:416` — should-fix: _human_review_reason opens stem + '.dubtitles.conf.json' directly instead of common.out_path(stem + '.dubtitles.conf.json'). When OUTPUT_ROOT is set (issue #48), generate.py writes conf.json under OUTPUT_ROOT, so this open hits OSError, falls back to cards = [], and silently misses every decisions.for_orig(store, text) verdict for the episode. Verified live: with OUTPUT_ROOT set and a saved decision matching a card in out_for(stem + '.dubtitles.conf.json'), _human_review_reason(stem, 'Show') returned ''. Use common.out_path(stem + '.dubtitles.conf.json') and add an OUTPUT_ROOT regression test.
2. [N1] `subtitle_download.py:211` — nit: _RedirectGuard validates scheme/host/port (refusing off-origin redirects and https->http downgrades), but allows same-origin redirects to a different repo or dot-segment path on raw.githubusercontent.com (verified by probe: redirect to https://raw.githubusercontent.com/evil/repo/x.json allowed). File downloads still verify manifest SHA-256, but manifest fetches have no pinned hash; consider checking the redirect target path prefix and dot segments too.
3. [N2] `web/src/App.svelte:1021` — nit: The match card prints only subtitleLookup.match.formats[0].path instead of all available format paths when both .ass and .srt are offered (How-To-Guides.md says 'the published paths').
4. [I1] `tools/export_subtitles.py:1` — info: Cross-PR merge warning (#221 + #258): _write_stamp_exclusive writes mode=sidecar with sidecar/sidecar_size/sidecar_mtime and origin='shared'. Verified live against the #258 branch (/home/xena/work/code/DubTitlerr-pub/tools/export_subtitles.py): export_pub._stamp_is_exportable(stamp, video) returned True and common.delivered_sidecar_paths returned the downloaded sidecar. Before both #221 and #258 land on main, tools/export_subtitles.py must skip stamps where stamp.get('origin') == 'shared' so downloaded subtitles are never republished as the user's own work.
5. [I2] `subtitle_download.py:1` — info: Checks: git-ro HEAD equals 83b6cb9d65cc86fcf3decde88a922460967012bf; criteria_sha256 matches 1496e19d...; git-ro status clean; test-first commit a1ddd33 verified test-only (+831); subtitle_download.py does not exist on origin/main. pytest tests/test_subtitle_download.py tests/test_subtitle_routes.py passed 62/62 (26.23s). Verified route auth: GET /api/subtitle is 'user', POST /api/subtitle/download is 'admin' and in _JSON_REQUIRED. Full suite, web build, and Playwright were not re-run in this review.

c532617 reviewer @ code-reviewer: PASS, verdict file reviews/20261224-subtitle-download/reviewer-c532617.json
criteria 3/3 met
1. [I1] `subtitle_download.py:211` — info: Round 1 findings resolved: S1 fixed via common.out_path() at line 431; N1 fixed in _RedirectGuard(origin, base_path) checking raw Location and resolved target paths for raw/percent-encoded dot segments and confining redirects to base_path (ending with '/'); N2 fixed in web/src/App.svelte:1021 rendering every format.path.
2. [I2] `tests/test_subtitle_download.py:458` — info: Checks: git-ro HEAD equals c532617adf31d479879a1b85c4bb2e6b453a44ba; criteria_sha256 matches 1496e19d...; git-ro status clean; test-first commit 3159f38 verified test-only (+81); fix commit 28342da strictly scoped. pytest tests/test_subtitle_download.py tests/test_subtitle_routes.py passed 66/66 (25.29s). Verified round 2 negative tests fail on 83b6cb9:subtitle_download.py (3 failed, 1 passed, 54 deselected; the 1 pass is the positive within-repo redirect). Full suite, web build, and Playwright were not re-run in this review.
