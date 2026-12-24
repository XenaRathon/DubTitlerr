# fix(review): Apply queues the rebuild

Status: open
Created: 2026-12-24
Type: code
Review: full
Route: none
Issue: https://github.com/XenaRathon/DubTitlerr/issues/261
Assigned: coder (Freebuff, coders busy)
Reason: the user's review fixes silently never reach the video; rewrites media files.
Owns: review_server.py, review_apply.py, review_requests.py, merge_pass.sh, web/ (message only), tests/, docs/wiki (one line), changelog.d/, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-applyq, branch `fix/apply-queues-rebuild`
User decision (2026-12-23): fix rounds after rejections are pre-approved.

## Description

Read `~/work/code/.team/roles/coder.md`, `AGENTS.md`, `/home/xena/.agents/skills/test-driven-development/SKILL.md`, the issue above. Use the existing run-request queue (review_requests.py) rather than a new mechanism; check what a request of this kind does with LIBRARY_SWEEP=false, MERGE_WINDOW and MERGE_ROOTS. Both the new page and the old review page use handle_apply. Already-applied waiting episodes (loose dubtitle .srt, no stamp, no .ass) need a safe way to be picked up: propose it and implement only if it cannot touch anything else.

Test first. Gate: module and web tests, full suite once, `git diff --name-only origin/main | PATH=<venv>:$PATH procoder check --paths-from -` (venv /home/xena/work/code/DubTitlerr/.venv). One `## Result` heading, leave the evidence section empty, Conventional Commits, no AI trailers, don't push. Then `touch /home/xena/work/code/.team/notes/apply-queue.done`.

Added 2026-12-24 (from a check of the real library): the pick-up of already-applied waiting episodes must SKIP a loose dubtitle .srt that does not belong to the current video (its video is gone or was replaced by another release): never apply an old subtitle to a new release; test that case. A waiting episode whose text happens to match the video already may be rebuilt again (she pressed Apply); say in Result that it is.

## Acceptance criteria

- [ ] Applying an episode queues its rebuild with LIBRARY_SWEEP=false, and the merge pass processes it.
- [ ] The page reports a queued rebuild only when one was queued.
- [ ] Already-applied waiting episodes can be picked up, and a leftover .srt that does not belong to the current video is skipped.

## Evidence

## Result

1. What changed
   - `review_requests.py`: `queue_rebuild()` creates a run request scoped to the episode from its `SxxEyy` filename (specials S00 and multi-episode names handled); a filename with no usable `SxxEyy` is refused instead of queueing the whole show.
   - `review_server.py`: `handle_apply()` queues a rebuild request for the episode's show after a successful Apply and returns `queued: true` with `request_id`, or `queued: false` with `queue_error`. The old review page's alert uses `r.queued` so it says "rebuild queued" only when one was queued; a 409 identical pending request counts as queued.
   - `review_apply.py`: `waiting_state()` and `queue_waiting()` back `review_apply.py --pickup-waiting ROOT [--apply]`. It queues already-applied waiting episodes (loose `.eng.dubtitles.srt`, no stamp, no `.ass`) and writes only run requests; it skips a loose `.srt` whose video is missing (`no-video`) or newer than the subtitle (`video-newer`). `apply_episode()` also refuses to rewrite a loose `.srt` older than its video.
   - `web/src/review.ts`, `web/src/App.svelte`: `applySummary()` reports "remux queued" only when the response has `queued: true`; otherwise it says the rebuild was not queued and gives `queue_error`.
   - `changelog.d/apply-queues-rebuild.md` and one line in `docs/wiki/Why-It-Works-This-Way.md`.

2. Behaviour with LIBRARY_SWEEP=false, MERGE_WINDOW and MERGE_ROOTS
   - `LIBRARY_SWEEP=false`: `merge_pass.sh` scans only shows with a request pending, running, or done in the last 7 days (`request_shows`). The new request names the show and the episode (`generate_only_re`), so the merge pass visits the show and processes the re-opened sidecar. An end-to-end test calls `handle_apply` and then the real `merge_pass.sh` with `LIBRARY_SWEEP=false`; repair, signs and mux all run for that episode.
   - `MERGE_WINDOW`: `container_run.sh` skips merge sweeps outside the window; the request stays in the queue and the show is merged when the window opens. A done request is listed for 7 days, so a merge window shut longer than 7 days after the request finished could outlive it.
   - `MERGE_ROOTS`: `_show_of()` takes the first path component under the matching `MERGE_ROOTS` root (the folder `merge_pass.sh` scans). The request is validated against `ANIME_ROOT` (what `gen_loop.sh` checks), so if the roots differ and the show is not under `ANIME_ROOT`, the result is `queued: false` with `queue_error` instead of queueing a request `gen_loop.sh` will fail.
   - When `gen_loop.sh` drains the request it runs `prep_show` and `generate.py`; `generate.py` skips the episode as `already-srt` with the default `SKIP_IF_SRT=1`. If `SKIP_IF_SRT=0`, that request would re-transcribe it; this change does not alter that setting.

3. Already-applied waiting episodes
   - Proposed and implemented as the `review_apply.py --pickup-waiting ROOT --apply` command. It only walks for loose `.eng.dubtitles.srt` stems and writes run-request JSON files through `review_requests.queue_rebuild()`; it never edits a subtitle, video, stamp or `.ass`.
   - It skips a loose `.srt` that does not belong to the current video: video missing or video newer than the `.srt` (replaced by another release) is reported under `stale` and never queued. A waiting episode whose text happens to match its current video may be rebuilt again (the user pressed Apply); that is expected and acceptable.

4. Evidence
   - Test-first: the new tests failed before the code (`queue_rebuild` missing, `--pickup-waiting` unrecognised, `KeyError: queued`, old page message missing `r.queued`, web `applySummary` import failed).
   - Focused modules: `PATH=<venv>:$PATH python -m pytest tests/test_review_requests.py tests/test_review_server.py tests/test_review_apply.py tests/test_review_apply_role.py tests/test_review_routes_requests.py tests/test_merge_pass.py -q` — all passed.
   - Full suite: `PATH=<venv>:$PATH python -m pytest -q` — exit 0 (100% dots; only existing thread-exception warnings).
   - Web: `cd web && npm test` — 125 passed, 2 skipped (127 tests); `npm run check` — 0 errors, 0 warnings; `npm run format:check` — clean.
   - `ruff format --check` and `ruff check` on the changed Python files — clean.
   - `git diff --name-only origin/main | PATH=<venv>:$PATH procoder check --paths-from -` — exit 0: 12 clean, 0 unformatted, 0 unchecked, 1 out of scope, 141 hygiene findings (0 blocking).
   - Browser Playwright tests were not run: `web/node_modules` is a symlink to the main checkout and `npm run build` fails there on a missing `@fontsource/space-grotesk/500.css`, which is unrelated to this change.

## Review

39fe370 reviewer @ code-reviewer: REJECT, verdict file reviews/20261224-apply-queues-rebuild/reviewer-39fe370.json
criteria 1/3 met; not met: 1 (handle_apply queues a run request and merge_pass.sh processes the episode with LIBRARY_SWEEP=false, but merge_pass.sh walks the entire show folder without filtering by the request's generate_only_re (see B1), and _episode_filter_from_stem can widen episode_re to unrelated episodes from title/tag text (see S1).), 3 (review_apply.queue_waiting() skips video-newer and no-video loose .srt files and writes only run requests, and apply_episode() refuses video-newer. However, once any episode in a show is queued, merge_pass.sh scans the whole show and muxes sibling old-release loose .srt files beside newer videos (verified live in B1).)
1. [B1] `merge_pass.sh:151` — blocker: With LIBRARY_SWEEP=false, merge_pass.sh calls review_requests.py shows (show folder names only) and walks the entire ./$_show directory with no generate_only_re filter and no video-newer guard. Verified live: applying Show - S01E05 while sibling Show - S01E01 holds an old-release loose .srt beside a newer video (no stamp, no .ass) causes merge_pass.sh to run ['repair Show - S01E01', 'signs Show - S01E01', 'mux Show - S01E01', 'repair Show - S01E05', 'signs Show - S01E05', 'mux Show - S01E05'] -- rewriting an unrelated episode's new video with an old-release subtitle. Scope LIBRARY_SWEEP=false merging to the requested episode(s) (or guard loose .srt against video-newer as well) and add a sibling-episode regression test.
2. [S1] `review_requests.py:534` — should-fix: _episode_filter_from_stem uses an unanchored re.search(r'[Ss](\d+)[Ee](\d+)', name) and re.findall(r'[Ee](\d+)', name[match.end():]) across the entire rest of the filename including title and release tags. Verified by probe: 'Show - S01E05 - Code01' produces episode_re=(?:[Ee]0*(?:5|1))(?!\d) (matches S01E01 too); 'Show - S01E05 - Episode2' matches S01E02; 'Show - S01E05 - Title [E12]' matches S01E12; 'Boss01e02 - S02E05' picks season=1 episodes 2|5; 'Show - S01E05 - Title [E1234567]' is refused 400. Anchor the SxxEyy match at a non-word boundary and consume only contiguous multi-episode tokens immediately following match.end(), with tests for those cases.
3. [N1] `review_apply.py:293` — nit: The --pickup-waiting CLI always exits 0 even when out['errors'] is non-empty, which can mask failures when scripted.
4. [N2] `web/src/App.svelte:1038` — nit: Unrelated formatter line-wrapping changes on <del> (line 1038) and <ins> (line 1053).
5. [I1] `gen_loop.sh:238` — info: Because queue_rebuild writes a normal generate run request, gen_loop.sh also drains it: it runs prep_show (mine/acquire/verify) for the show and generate.py (which skips as already-srt with SKIP_IF_SRT=1, but would re-transcribe on GPU and overwrite the Apply .srt if SKIP_IF_SRT=0). Also, waiting_state's mtime heuristic cannot detect a replaced video whose mtime was preserved (e.g. cp -p or Sonarr 'Change File Date: None').
6. [I2] `tests/test_merge_pass.py:539` — info: Checks: git-ro HEAD equals 39fe3701d9fae344be0342b01e57ee21066a10c4; criteria_sha256 matches 820d6104...; git-ro status clean. Note: tests and code are combined in commit 2f7bb9e rather than a separate test-first commit. Focused pytest passed 249/249 (23.27s); node --test web/tests/review.test.mjs passed 9/9. Verified against origin/main copies of review_requests.py/review_apply.py/review_server.py: 13 failed, 1 passed, 235 deselected (the 1 pass is test_nothing_to_apply_queues_no_request). Full suite and procoder check were not re-run in this review.
