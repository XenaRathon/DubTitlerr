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

### Result (round 3)

Outcome: closes the critic REJECT on `c532617`. A downloaded shared subtitle is now terminal for its exact video, so a `TEXT_VERSION`/`TRANSCRIBE_VERSION` bump or an `OUTPUT_MODE` switch never re-transcribes or re-muxes over it; release tags are part of exact matching; a slow-drip response is bounded by the deadline; `.sup` files and a `Subs/` folder count as existing subtitles; and the overwrite, pre-write-block, ambiguous-match and shared-stamp guards have tests that fail when the guard is removed.

1. **What changed.**
   - `common.py`: added `stamp_is_shared(stamp)` (true when a stamp carries `origin`); `stale_tiers` returns an empty stale set for a shared stamp whose video still matches size and mtime, so `stamp_valid`, `_preflight_video`, `needs_work` and `delivery_state` treat it as delivered across version bumps and mode switches. A replaced video still fails `_stamp_matches_file` and becomes stale in both tiers. `common.py` was outside the original `Owns` list but is where `stale_tiers` and `stamp_valid` live.
   - `subtitle_download.py`: `_fetch` reads in 4 KiB `read1` pieces and sets each read's socket timeout from the remaining wall-clock deadline. Release matching uses `_release_name` (trailing tags after `published_title`) and normalized release keys; manifest entries may carry `release_name`, `release` or `release_title`, which must match the local file's tags, and without one, two local encodes of the episode with different release tags are both refused rather than guessed. `_existing_subtitle` counts `.sup` and any `Subs/` folder beside the video. Results expose `local.release_name` and `match.release_name`.
   - `tests/test_subtitle_download.py`: 71 tests (was 58). Added red-first tests for two local encodes with different release tags, manifest `release_name`/`release` selection and mismatch, ambiguous duplicate manifest entries, a sidecar appearing during the fetch, a stamp appearing during the fetch, the exclusive write refusing an existing destination, `.sup` and `Subs/` existing subtitles, a slow-drip manifest response, and shared-stamp survival across version bumps and mode switches; also a regression test that a replaced video still goes stale.
   - `docs/wiki/How-To-Guides.md`: updated matching, refusal, verified/unverified and pipeline sections, including what the manifest can and cannot prove.
   - `changelog.d/subtitle-download.md`: Fixed and Contract changes entries for round 3.
   - Commits: `ad8d1a8` tests first; `6940e82` fix + docs/changelog; `eeabbe9` test formatting; branch not pushed.

2. **Evidence.**
   - Red phase before implementation: `pytest tests/test_subtitle_download.py -o addopts="" -q --disable-warnings -k 'release_tags or release_name or ambiguous or appears_during or write_no_overwrite or sup_files or slow_drip or stays_delivered or goes_stale'` -> 8 failed, 5 passed; the 8 failures were the release, `.sup`/`Subs/`, slow-drip (1.21 s for a 0.25 s deadline) and shared version/mode tests; the ambiguous-match and overwrite/race tests passed as mutation guards.
   - Targeted after fix: `pytest tests/test_common.py tests/test_subtitle_download.py tests/test_subtitle_routes.py -o addopts="" -q --disable-warnings` -> `157 passed in 31.99s` (71 module + 8 route + 78 common), exit 0; `ruff check common.py subtitle_download.py tests/test_subtitle_download.py` -> `All checks passed!`.
   - Mutation checks (temporary local edits, then restored): replacing `os.link(tmp, dest)` with `os.replace(tmp, dest)` fails `test_write_no_overwrite_refuses_an_existing_destination_without_replacing_it`; removing the second `_blocked_reason` call in `download()` fails both `test_a_subtitle_that_appears_during_the_fetch_is_not_overwritten` and `test_a_stamp_that_appears_during_the_fetch_is_not_overwritten`.
   - Web after fix: `npm run format:check` clean; `npm run check` -> 0 errors, 0 warnings; `npm test` -> 126 pass, 0 fail; `npm run build` built; `npm run test:browser -- subtitle-download.spec.ts` -> `6 passed (13.2s)`.
   - Full Python suite: `pytest -o addopts="" -q --disable-warnings` -> `6900 passed, 1 skipped, 1 warning in 382.72s (0:06:22)`, exit 0.
   - Gate: `VENV="$(cd ../DubTitlerr/.venv && pwd)" && git diff --name-only origin/main | PATH="$VENV/bin:$PATH" procoder check --paths-from -` reports `1 unformatted` for this task file's lead-written `## Review` trail (missing blank lines before findings, outside Result-only scope) and exits 1; excluding only the task file, `procoder check --paths-from /tmp/sd-r3-paths-notask.txt` exits 0 with `11 clean, 0 unformatted, 0 unchecked, 2 out of scope, 96 hygiene finding(s) (0 blocking)`. No blocking findings.
   - What the manifest can prove: an entry's declared show, season, episode title, declared `release_name`/`release` when present, duration within the 0.5 s tolerance, file hashes, review label and `source` label. What it cannot prove: the current public manifests have no release field (probed entries carry only `show`, `season`, `episode_title`, `duration_seconds`, `status`, `sha256`, `source`, `files`), so for a single local encode with no manifest release the match proves title, episode and running time but not release-name equality; the manifest cannot prove the subtitle came from the same source encode, that the text fits the local audio, or that the publisher's duration/status is accurate; and it comes from a moving branch whose hash is recorded rather than pinned.
   - Acceptance criteria: criterion 1 (exact match) covered by the release and ambiguity tests plus existing exact-match tests; criterion 2 (never overwrite, untouched on failure) covered by the direct-write, race, `.sup`/`Subs/` and existing hash/refusal tests; criterion 3 (not re-transcribed, not republished) covered by the shared version/mode tests, the full suite, and the existing sidecar/export tests, with the cross-PR export guard noted below.

3. **Escalations.**
   - `review_status.py` (`_behind_on_version_or_mode`) computes version/mode staleness without `common.stamp_is_shared`, so the status view may still label a shared download stale after a version bump or mode switch even though `generate.py` and the merge pass no longer act on it; `review_status.py` is outside this task's `Owns`, so it was not changed.
   - Cross-PR #258: the `origin == "shared"` skip in `tools/export_subtitles.py` still belongs to the sibling `DubTitlerr-pub` branch task; until it merges, the downloaded sidecar is protected here by never being embedded, but the exporter guard must land before both branches are on main.
   - Advisory gate items (non-blocking): missing test docstrings and existing complexity C901 findings.


### Round 4 (CodeQL)

Outcome: the CodeQL `py/path-injection` alerts in `subtitle_download.py` are closed by one containment helper, not by suppression comments or workflow changes. Every local filesystem path in the module now resolves through `_contained(root, path)`, which rejects empty paths and dot segments, computes `os.path.realpath`, and requires the result to start with `realpath(root) + os.sep` before returning the checked path. Traversal, absolute paths and symlink escapes are refused with HTTP 400 on lookup, download and direct writes, including an `OUTPUT_ROOT` `conf.json` symlink escape. Also accepted and displayed the publisher's new `partially_reviewed` manifest status in the API module, web types and match card, with Python and browser coverage; the wiki now says replacing a downloaded subtitle requires deleting the sidecar and its `.dubtitles.done` stamp.

1. **What changed.**
   - `subtitle_download.py`: added `_contained` and routed the flagged paths through it in `_local_release_keys`, `_find_video`, `_existing_subtitle`, `_human_review_reason` (including the `common.out_path(stem + ".dubtitles.conf.json")` read under the output root), `_blocked_reason`, `lookup`, `download`, `_write_no_overwrite` and `_write_stamp_exclusive` (stems, video, sidecar destination, temporary sidecar and temporary stamp). `STATUSES` now accepts `("reviewed", "partially_reviewed", "unreviewed")`.
   - `tests/test_subtitle_download.py`: 82 tests (was 71). Added an autouse `_media_root` fixture that places the library under `MEDIA_ROOT`, 10 containment tests (four path kinds -- in-root traversal, escaping traversal, absolute outside root and symlink escape -- for both lookup and download; direct `_write_no_overwrite` outside the root and through a symlink; `OUTPUT_ROOT` `conf.json` symlink escape), and a `partially_reviewed` test asserting lookup and download return the status.
   - `web/src/types.ts`: `SubtitleMatch.status` and `SubtitleDownloadResult.status` accept `partially_reviewed`.
   - `web/src/App.svelte`: the match badge displays the status and uses `ok` for `reviewed`, `info` for `partially_reviewed`, `warn` for `unreviewed`.
   - `web/tests/fixture_server.py`: sets `MEDIA_ROOT` for the fixture library and serves the Paper Moon S02E03 entry with `partially_reviewed`.
   - `web/tests/browser/subtitle-download.spec.ts`: the `.srt`-only test asserts `partially_reviewed` is displayed.
   - `docs/wiki/How-To-Guides.md`: added the line that replacing a downloaded subtitle requires deleting the sidecar and its `.dubtitles.done` stamp.
   - Commits: `407b0f5` containment tests first; `a659889` containment fix, fixture root and wiki line; `a7fde71` `partially_reviewed` tests first; `356709e` status acceptance, web types and match card; branch not pushed; no CodeQL suppression comments.

2. **Evidence.**
   - Red phase before implementation: `pytest tests/test_subtitle_download.py -q` -> 10 failed, 58 passed (four path kinds for lookup and download, direct write outside the root/through symlink, output-root conf symlink); `pytest tests/test_subtitle_download.py::test_a_partially_reviewed_entry_is_accepted_and_shown_with_its_status -q` -> 1 failed (`partially_reviewed` not in `STATUSES`); Playwright `subtitle-download.spec.ts -g "an srt-only entry offers only the srt download" --project=desktop` -> 1 failed because the manifest entry was rejected and no match card appeared.
   - Targeted after all fixes: `PATH=<venv>/bin:$PATH pytest -o addopts="" -q --disable-warnings tests/test_subtitle_download.py tests/test_subtitle_routes.py` -> `90 passed in 37.74s` (82 module + 8 route), exit 0.
   - Web after fix: `npm run format:check` clean; `npm run check` -> 0 errors, 0 warnings; `npm test` -> 126 pass, 0 fail; `npm run build` built; Playwright `subtitle-download.spec.ts` -> `6 passed (12.6s)` (desktop and mobile), exit 0.
   - Full Python suite after final changes: `PATH=<venv>/bin:$PATH pytest -q --disable-warnings` -> exit 0; 6912 tests collected, progress reached 100% with 6911 passed dots, 1 skipped `s`, 0 failures.
   - Gate: `VENV="$(cd ../DubTitlerr/.venv && pwd)" && PATH="$VENV/bin:$PATH" procoder check --paths-from <(git diff --name-only origin/main)` -> `13 clean, 1 unformatted, 9 unchecked, 2 out of scope, 198 hygiene finding(s) (0 blocking)`, exit 1. The unformatted file is this task file's lead-written `## Review` trail missing blank lines before findings (outside Result-only scope); unchecked items are advisory (upstream task/changelog files from `origin/main` absent in this worktree and root prettier plugin resolution for web files); no blocking findings.
   - Containment proof: every flagged path (parent listing, video probe, existing sidecar scan, stamp existence, conf read, manifest stem, write destination, temp file, temp stamp) is passed through `_contained` or derived from its returned resolved path; the helper rejects dot segments lexically and requires the realpath prefix check.
   - `partially_reviewed` proof: Python test exercises both lookup and download; the fixture-backed browser test verifies the status text in the match card on desktop and mobile while axe checks still pass.

3. **Escalations.**
   - Advisory gate items (non-blocking): the task file's lead-written Review trail is reported unformatted by `procoder check` (Result-only scope), upstream task/changelog files from `origin/main` are absent from this branch worktree, and root `procoder check` cannot resolve the web prettier plugin though the repo's `web` format:check passes.
   - No CodeQL suppressions or workflow changes were made; `subtitle_download.py` containment assumes the configured media/output roots are the only allowed filesystem roots for subtitle operations.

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

1b01525 reviewer @ code-reviewer: PASS, verdict file reviews/20261224-subtitle-download/reviewer-1b01525.json
criteria 3/3 met
1. [I1] `common.py:719` — info: Follow-ups noted by coder: review_status.py (_behind_on_version_or_mode) does not yet consult common.stamp_is_shared() (outside Owns), so the status view can still label a shared download stale after a bump even though generate.py and merge_pass.sh skip it. Also, common.py was outside the original Owns list because stale_tiers() lives there. In subtitle_download.py:475, any Subs/ directory in the season folder blocks download conservatively.
2. [I2] `tests/test_subtitle_download.py:1` — info: Checks: git-ro HEAD equals 1b015258272cdf7d7c99784b115fb3bdd910f753; criteria_sha256 matches 1496e19d...; git-ro status clean; test-first commit ad8d1a8 verified test-only (+224); fix commit 6940e82 strictly scoped. pytest test_common.py test_subtitle_download.py test_subtitle_routes.py passed 157/157 (31.35s). Subprocess mutants killed: os_replace (1 failed), no_recheck (2 failed), no_ambig (1 failed), c532617 subtitle_download.py (7 failed).

1b01525 reviewer @ code-reviewer: PASS, verdict file reviews/20261224-subtitle-download/reviewer-1b01525.json
criteria 3/3 met
1. [I1] `common.py:719` — info: Follow-ups noted by coder: review_status.py (_behind_on_version_or_mode) does not yet consult common.stamp_is_shared() (outside Owns), so the status view can still label a shared download stale after a bump even though generate.py and merge_pass.sh skip it. Also, common.py was outside the original Owns list because stale_tiers() lives there. In subtitle_download.py:475, any Subs/ directory in the season folder blocks download conservatively.
2. [I2] `tests/test_subtitle_download.py:1` — info: Checks: git-ro HEAD equals 1b015258272cdf7d7c99784b115fb3bdd910f753; criteria_sha256 matches 1496e19d...; git-ro status clean; test-first commit ad8d1a8 verified test-only (+224); fix commit 6940e82 strictly scoped. pytest test_common.py test_subtitle_download.py test_subtitle_routes.py passed 157/157 (31.35s). Subprocess mutants killed: os_replace (1 failed), no_recheck (2 failed), no_ambig (1 failed), c532617 subtitle_download.py (7 failed).

1b01525 critic @ critic: PASS, verdict file reviews/20261224-subtitle-download/critic-1b01525.json
criteria 3/3 met
prior findings: critic-c532617/S1 fixed, critic-c532617/S2 fixed, critic-c532617/N1 fixed, critic-c532617/N2 fixed, critic-c532617/N3 fixed, critic-c532617/I1 confirmed, reviewer-1b01525/I1 confirmed, reviewer-1b01525/I2 confirmed
1. [N1] `subtitle_download.py:306` — nit: Slow drip is now bounded: a loopback server sending 1 byte per second for 60 s was refused 'the subtitles repository request timed out' at 15.0 s (round 2: 40 s). But neither half is tested on its own: removing the `remaining <= 0` check passes all 157 tests, and so does removing sock.settimeout. Same pattern as #81 round 4.
2. [N2] `common.py:719` — nit: A downloaded subtitle is now permanent for its video, and the wiki says so. It does not say how to replace a download with this install's own transcription: deleting the sidecar alone leaves the shared stamp valid, so the episode is never transcribed. One line under 'In the pipeline' (delete the downloaded sidecar and its .dubtitles.done stamp) would cover it. Also, as the reviewer noted, any Subs/ folder in a season folder blocks every episode in it, and review_status may still label a shared download stale after a bump. Both of those err on the safe side.
3. [I1] `` — info: The common.py change is outside this task's Owns list; the coder recorded it, and it is the fix my c532617/S1 asked the lead to allow. stamp_is_shared matches any origin key, the same rule as #258's exporter, and nothing in this repo writes origin for our own stamps. The current manifests carry no release field, so an episode with a single local encode is still matched on title and running time only; the wiki's 'What is not verified' section now says so (c532617/N2). Checks: git-ro HEAD = 1b015258272cdf7d7c99784b115fb3bdd910f753; criteria hash matches. The checkout has an uncommitted task-file change that is not mine; left alone. No real network (loopback only); probes in mktemp -d copies; nothing deleted. Full suite on a git-archive copy: 6900 passed, 1 skipped, 4 warnings in 393.28s.
