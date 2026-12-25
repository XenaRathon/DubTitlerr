# publisher: ffmpeg must not eat the show list

Status: closed 2026-12-25
Created: 2026-12-25
Type: code
Review: full
Route: none
Assigned: coder (code-coder), reviewer (code-critic), critic (freebuff)
Reason: live bug (#303); full review because the publisher runs unattended.
Owns: tools/publish_subtitles.sh, tools/export_subtitles.py, any other ffmpeg/ffprobe call reachable from a shell read loop, their tests, changelog.d/, this file (Result only)
Checkout: worktree /home/xena/work/code/DubTitlerr-pubstdin, branch `fix/publisher-stdin`

## Description

Read ~/work/code/.team/roles/coder.md and the repo AGENTS.md. tools/publish_subtitles.sh loops `echo "$shows" | while read -r show`; export_subtitles.py runs ffmpeg (extract_ass) with the loop's stdin, which swallows the rest of the list: shows are skipped and a truncated name is processed as a show. Fix at both levels: the ffmpeg/ffprobe calls get stdin=subprocess.DEVNULL (or -nostdin), and the loop body cannot read the list. Then sweep the repo for the same shape (every shell `while read` loop whose body runs ffmpeg directly or through python, e.g. merge_pass.sh, gen_loop.sh) and fix each; list what you checked in Result. TDD: a test that drives the publisher loop with at least three shows and a stand-in ffmpeg that reads stdin, and fails on origin/main. Add a changelog.d fragment (fix). Commit, don't push, then: echo done > /home/xena/work/code/.team/notes/publisher-stdin.done

## Acceptance criteria

- [x] With an ffmpeg that reads its stdin, every show in the list is processed; the test fails on origin/main and passes on the branch.
- [x] Every ffmpeg or ffprobe call reachable from a shell read loop cannot consume the loop's input, and Result lists the loops checked.
- [x] The repo test suite for the touched files and procoder check pass.

## Evidence

<!-- close-gate:begin sha256=b0c93288dfc13a62f561c0e2ed28d4019ddf060e202aefcd2d78c0a6e9cdbcc7 -->

Head: 5b4c9f5800811ceee929a14e9c7a9836d5befa89
Criteria sha256: 553ee329dacb0d5899b332ecd3b5be0091c055db6eda5e86ce30ea21a11408af

- reviewer: code-reviewer; review_sha 8f4e41a49bc9f37fc2ae5c34bcce5f3b69b13f79; verdict PASS; file /home/xena/work/code/.team/reviews/20261225-publisher-stdin/reviewer-8f4e41a.json; findings: 0 blocker, 0 should-fix, 1 nit, 1 info
- critic: critic; review_sha 8f4e41a49bc9f37fc2ae5c34bcce5f3b69b13f79; verdict PASS; file /home/xena/work/code/.team/reviews/20261225-publisher-stdin/critic-8f4e41a.json; findings: 0 blocker, 0 should-fix, 2 nit, 1 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51803994950/job/160153478770 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51803994950/job/160153479156 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51803994950/job/160153479284 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/160153704232                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51803997373/job/160153481239 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51803997373/job/160153481317 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51803997373/job/160153481224 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51803997373/job/160153481288 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51803997373/job/160153480943 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/51803997373/job/160153481199 |

<!-- close-gate:end -->

## Result

Outcome: closed the publisher stdin bug at both levels — every ffprobe/ffmpeg call reachable from the publisher's loop uses `stdin=subprocess.DEVNULL`, and the per-show loop body no longer receives the show list on stdin. Swept every shell `while read` loop in the repo and fixed the missing stdin redirects.

1. **What changed.**
   - `tools/export_subtitles.py`: `probe_duration_seconds`, `dubtitles_stream_index`, and `extract_ass` pass `stdin=subprocess.DEVNULL` to their `ffprobe`/`ffmpeg` `subprocess.run` calls.
   - `tools/publish_subtitles.sh`: the per-show `python3 tools/export_subtitles.py` command gets `</dev/null` inside the loop body; the README renderer after the loop also gets `</dev/null`.
   - `gen_loop.sh`: added `</dev/null` to the `review_settings_write.py` export/snapshot, `review_requests.py window-open`, and `review_requests.py next`/`unpack` commands reachable from the show read loop (and the idle poll); `procoder format` also normalised unrelated case indentation in this file. All commands in the per-show loop now close stdin.
   - `publish_gate.py`: `video_duration`'s `ffprobe` call (reachable from the `merge_pass.sh` per-stem loop) gets `stdin=subprocess.DEVNULL`.
   - `tests/test_export_subtitles.py`: added red-first `test_export_ffmpeg_and_ffprobe_wrappers_keep_stdin_off_a_shell_read_loop`, `test_publisher_processes_every_show_when_ffmpeg_reads_stdin` (drives `publish_subtitles.sh` with three shows and a stand-in `ffmpeg` that drains stdin), and `test_publisher_loop_body_cannot_read_the_show_list` (a fake export script reading stdin; only works when the loop body's stdin is closed). `tests/test_publish_gate.py`: `test_video_duration_probes_an_upper_case_extension` now asserts `stdin is subprocess.DEVNULL`.
   - `changelog.d/publisher-stdin.md`: Fixed entry.
   - Commits: `e803fb83` tests first; `f410a7f8` fix + changelog (not pushed).

2. **Evidence.**
   - Red first (`e803fb83`): the five new/updated tests failed before the fix: `test_export_ffmpeg_and_ffprobe_wrappers_keep_stdin_off_a_shell_read_loop` saw `stdin` absent; `test_video_duration_probes_an_upper_case_extension[.MKV|.Mp4]` saw `stdin` absent; `test_publisher_processes_every_show_when_ffmpeg_reads_stdin` processed only Show A; `test_publisher_loop_body_cannot_read_the_show_list` logged only Show A. Command: `pytest -q -o addopts="" --disable-warnings tests/test_export_subtitles.py::test_export_ffmpeg_and_ffprobe_wrappers_keep_stdin_off_a_shell_read_loop tests/test_export_subtitles.py::test_publisher_processes_every_show_when_ffmpeg_reads_stdin tests/test_export_subtitles.py::test_publisher_loop_body_cannot_read_the_show_list tests/test_publish_gate.py::test_video_duration_probes_an_upper_case_extension` -> `5 failed in 0.72s`.
   - After fix: the same four tests -> `5 passed in 0.73s`; `pytest -q -o addopts="" --disable-warnings tests/test_export_subtitles.py tests/test_publish_gate.py tests/test_render_readme_table.py` -> `190 passed in 4.39s`; broader touched-suite run including `tests/test_deploy_publish_unit.py`, all `tests/test_gen_loop_*.py`, and `tests/test_merge_pass.py` -> `290 passed in 79.85s`.
   - Syntax: `sh -n tools/publish_subtitles.sh` and `sh -n gen_loop.sh` exit 0; `ruff check publish_gate.py tools/export_subtitles.py tests/test_export_subtitles.py tests/test_publish_gate.py` -> `All checks passed!`.
   - Gate: `git diff --name-only origin/main > /tmp/pubstdin-paths.txt; procoder check --paths-from /tmp/pubstdin-paths.txt` -> `8 clean, 0 unformatted, 0 unchecked, 0 out of scope, 114 hygiene finding(s) (0 blocking)`, exit 0.
   - Shell loops swept (every `while ... read` in `*.sh`):
     - `tools/publish_subtitles.sh`: per-show loop line 62 (`echo "$shows" | while IFS= read -r show`); body runs `export_subtitles.py` -> `</dev/null` added; its three ffprobe/ffmpeg wrappers now use stdin DEVNULL. Tested by the three-show fake-ffmpeg test and the fake-export stdin-drain test.
     - `merge_pass.sh`: request-scope loop line 168 (shell-only `case`); target loops `list_sidecars`/`list_done`/`list_stages_nul`/`run_prune` lines 200/214/226/241 (shell-only; `run_prune`'s `mux.py` call has `</dev/null`); per-stem loop line 327: every python command in its body already has `</dev/null` (`delivery_state`, `waiting_state`, `publish_gate`, `common`, `repair.py`, `dub_signs_merge.py`, `mux.py`, `run_status`), and the modules they call use stdin DEVNULL or `-nostdin`: `common.py` (`eng_sub_tracks`, `extract_sub`, `run_ssh_to_file`), `dub_signs_merge.py` (mkvmerge/ffprobe), `mux.py` (mkvmerge/ffprobe/muxer), `publish_gate.py` (fixed `video_duration` ffprobe), `repair.py` (no direct ffmpeg); `review_apply.py` has no ffmpeg.
     - `gen_loop.sh`: settings parse loop line 242 (shell-only); per-show loop line 398 (`done <"$ORDER"`): added missing `</dev/null` to `review_settings_write.py export`, `review_requests.py window-open`, and `review_requests.py next`/`unpack` (plus idle poll `next`); already present on `generate.py`, `mine_glossary.py`, `glossary_acquire.py`, `glossary_verify.py`, `review_requests.py` control calls, `watch_queue.py`, `gen_status`, and `gen_heartbeat`. Reachable ffmpeg/ffprobe calls audited: `generate.py` all probes/extraction (`stdin=subprocess.DEVNULL`/`-nostdin`), `mine_glossary.py` both (`stdin=subprocess.DEVNULL`), `common.py`, `asr_gemini.py` (`-nostdin` + stdin DEVNULL), `asr_audiocpp.py` (`stdin=subprocess.DEVNULL`).
     - `container_run.sh`, `shell/lib.sh`, `tools/sync_wiki.sh`: no `while ... read` loops.
   - Acceptance criteria: (1) publisher loop test with three shows and stdin-reading stand-in ffmpeg fails on origin/main (only Show A) and passes on the branch; (2) loop/ffmpeg audit above, every loop body is stdin-isolated; (3) touched tests and gate pass.

3. **Escalations.**
   - None.

## Review

8f4e41a critic @ critic: PASS, verdict file reviews/20261225-publisher-stdin/critic-8f4e41a.json
criteria 3/3 met
prior findings: reviewer-8f4e41a/N1 confirmed, reviewer-8f4e41a/I1 confirmed

1. [N1] `tools/publish_subtitles.sh:62` — nit: The header at line 26 says SHOWS is 'newline- or space-separated', but the loop splits on newline only. Ran the branch script with SHOWS='Show A Show B': one export ran for the single name 'Show A Show B' and neither show was exported; with a newline both were exported. Pre-existing, not caused by the stdin fix, and the timer leaves SHOWS unset (the find path is newline-separated). Fix the comment or split on whitespace.
2. [N2] `tools/publish_subtitles.sh:62` — nit: The show list is carried through 'echo "$shows"'. Under dash a first name of '-n' makes echo print nothing, so the whole list is skipped: sh -c 'x=-n; echo "$x" | wc -l' gives 0. 'printf "%s\n" "$shows"' avoids it; backslash names are kept as-is by dash. Pre-existing and unlikely, only reachable with a directory literally named -n; it is the only remaining skip path I found.
3. [I1] `tools/publish_subtitles.sh:62` — info: Checks at 8f4e41a: git-ro HEAD equals the brief SHA and the SHA the reviewer verdict names; criteria hash 553ee329... matches; checkout clean; base origin/main is 23a599e6. Answer to the publisher question: with the loop stdin closed and the three export wrappers on DEVNULL, ffmpeg/ffprobe cannot read the list and no other command in a loop body reads stdin, so no show is skipped or seen under a truncated name on this path. Not verified: the gen_loop.sh and merge_pass.sh redirects are audit-only (no test asserts '</dev/null' in those test files); a run in the real container was not possible on this seat. export_subtitles.py still exits 0 with 'exported 0 of 0' for a show name with no directory, so a mistyped name is silent, pre-existing.

8f4e41a reviewer @ code-reviewer: PASS, verdict file reviews/20261225-publisher-stdin/reviewer-8f4e41a.json
criteria 3/3 met

1. [N1] `gen_loop.sh:161` — nit: The diff re-indents two case blocks (gen_loop.sh:161-162 in prep_show, 245-248 in drain_requests). The Result says procoder format did this. It is whitespace only, and sh -n and the gen_loop tests pass, but it adds unrelated churn to a fix PR, so git blame on those lines now points here. Fine to keep, since the formatter would otherwise flag the file.
2. [I1] `tools/publish_subtitles.sh:62` — info: Checks: git-ro HEAD = 8f4e41a49bc9f37fc2ae5c34bcce5f3b69b13f79; criteria hash 553ee329... matches. Base origin/main = 23a599e6 (the v0.5.0 tag commit).
