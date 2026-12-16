# feat: opt-in remote ffmpeg over SSH for sshfs-mounted libraries (step 3 of the audio.cpp contribution)

Status: closed 2026-12-16
Created: 2026-12-16
Type: code
Review: single
Assigned: coder
Reason: step 3 of an outside contribution. The contributor runs DubTitlerr outside Docker against media on sshfs mounts; decoding over the mount is slow, so ffmpeg runs on the file's own host and only the audio or subtitle stream comes back over SSH. The original patch turns this on by default whenever a path is on an sshfs mount; here it is OFF by default and explicit, because it executes commands on another machine. Credit: an outside contributor (no handles in the public trail).
Owns: common.py (the SSH resolution and subtitle extraction helpers and the one hook in extract_sub only), generate.py (extract_wav and its SSH helper only), settings_registry.py (the new FFMPEG_SSH* settings only), tests/test_ffmpeg_ssh.py (new), README.md and docs/wiki/Reference.md (a short section), CHANGELOG.md (one [Unreleased] > Added line), .procoder/todo/20261216-ffmpeg-ssh.md
Checkout: a worktree on branch `feat/ffmpeg-ssh`; first `git fetch origin` and `git merge origin/main` (the batching PR may have landed; only generate.py's process() area changes, you do not touch it)

## Description

Read the contributor's patch ~/work/code/.team/inbox/audiocpp-contrib.patch: `resolve_ssh_remote`, `_unescape_mount_field`, `extract_sub_ssh` in common.py and `_extract_wav_ssh` in generate.py, with the hooks in `extract_sub` and `extract_wav`. Port them with these changes:

1. **Off by default, explicit opt-in.** `FFMPEG_SSH` unset or `0/false/no/off` means no SSH at all, exactly today's behaviour. Turn it on with `FFMPEG_SSH=1`. There is no silent auto-detection: a path on an sshfs mount triggers SSH only when FFMPEG_SSH is on. Keep the three mapping methods (FFMPEG_SSH_MAP, FFMPEG_SSH_HOST + prefixes, /proc/mounts sshfs), longest-prefix wins.
2. **Host and path hardening.** Reject an ssh host that starts with `-` or contains whitespace or control characters (option injection such as `-oProxyCommand=...`), from every source including /proc/mounts and the env vars; pass the host after `--` or otherwise make injection impossible; keep the remote command as `shlex.join` of a list; add `-o ConnectTimeout=` (a sane value, configurable) and `BatchMode=yes`; never set StrictHostKeyChecking or any key option (host-key trust stays the user's own ssh config); never log more than host and a shortened path.
3. **Visible, not silent.** When SSH is used, log once per episode `ffmpeg over ssh on <host>`. When the SSH attempt fails and the code falls back to local ffmpeg, log that fallback with the reason (exit code and a short stderr tail), and count it so the fallback is not invisible.
4. **No whole-stream memory blow-up.** The patch captures all PCM in memory (capture_output). Stream stdout to the output file instead (subprocess with stdout to a file handle, or a chunked read), still writing a proper WAV header for the audio case, and still removing a partial file on failure. State in your Result what peak memory is now.
5. Register the settings (`FFMPEG_SSH`, `FFMPEG_SSH_MAP`, `FFMPEG_SSH_HOST`, `FFMPEG_SSH_LOCAL_PREFIX`, `FFMPEG_SSH_REMOTE_PREFIX`, plus the connect timeout) like other settings, with validation errors that name the variable.
6. Tests with no real ssh: fake `ssh` on PATH (a stub script) or monkeypatched subprocess. Cover: off by default (no ssh call even on an sshfs path), on with each mapping method, longest-prefix, malicious host values rejected (`-oProxyCommand=x`, whitespace, newline), quoting of a remote path with spaces and shell metacharacters, fallback to local ffmpeg with the log line, partial file removed on failure, streaming output equals the PCM written, /proc/mounts octal-escape decoding.
7. Docs: README and wiki Reference get a short section: what it does, that it runs `ffmpeg` on the remote host (so it must be installed there and you must trust that host), that it is off by default and not part of the Docker image's tested path, and that host-key checking is your own ssh config.
8. Do NOT touch process(), the batch code, or the audio.cpp backend. Full suite with `.venv/bin` first on PATH (single -q, paste the summary line exactly), ruff, `procoder check` with the gate line. Commit with NO trailer, no personal names or local paths. Do not push. Report the HEAD sha.

## Acceptance criteria

- [x] With `FFMPEG_SSH` unset or off, no `ssh` is ever run and extract_wav/extract_sub behave exactly as on main (tested, including on a path under an sshfs mount); with it on, the three mapping methods work and the longest prefix wins.
- [x] A host value that could be read as an ssh option, or that contains whitespace or control characters, is rejected from every source; remote paths with spaces and shell metacharacters are quoted safely; all tested.
- [x] SSH use and every fallback to local ffmpeg are logged (with the reason), output is streamed to disk without holding the whole stream in memory, partial files are removed on failure, settings are registered and documented, and the full suite and `procoder check` pass.

## Evidence

<!-- close-gate:begin sha256=01201175d750da0cd876aa74a106f8f63936b58fd3ee730af5538e04f8713bba -->

Head: 965ad3540c03e37c95e46468fd0190744e06974b
Criteria sha256: cb4812f816f3e08740c3dd43afb1932013c0a82c62ec9fb3b293d7b47f53ffc0

- reviewer: code-reviewer3; review_sha 6746c098562738c519c29714342b830d578869b2; verdict PASS; file /home/xena/work/code/.team/reviews/20261216-ffmpeg-ssh/reviewer-6746c09.json; findings: 0 blocker, 0 should-fix, 0 nit, 0 info

Tree equality: the head equals each reviewed commit outside the task file.

CI source: gh api XenaRathon/DubTitlerr

| Check                           | Conclusion | URL                                                                                |
| ------------------------------- | ---------- | ---------------------------------------------------------------------------------- |
| Analyze (actions)               | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49917191891/job/153845963804 |
| Analyze (javascript-typescript) | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49917191891/job/153845963919 |
| Analyze (python)                | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49917191891/job/153845963166 |
| CodeQL                          | success    | https://github.com/XenaRathon/DubTitlerr/runs/153846282463                         |
| lint                            | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49917196832/job/153845968159 |
| osv-scan                        | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49917196832/job/153845968814 |
| review-ui                       | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49917196832/job/153845967336 |
| test (3.10)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49917196832/job/153845967949 |
| test (3.11)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49917196832/job/153845967841 |
| test (3.13)                     | success    | https://github.com/XenaRathon/DubTitlerr/actions/runs/49917196832/job/153845967877 |

<!-- close-gate:end -->

## Result

Ported the opt-in remote ffmpeg over SSH path.

- **Opt-in and resolution (`common.py`):** `ssh_enabled()` treats `FFMPEG_SSH` unset or `0/false/no/off` as off and only `1/true/yes/on` as on; any other value raises a `ValueError` naming `FFMPEG_SSH`. When off, `resolve_ssh_remote()` returns immediately without reading `/proc/mounts` or validating other settings, so `extract_wav`/`extract_sub` take the unchanged local path. `resolve_ssh_remote()` considers all three methods (`FFMPEG_SSH_MAP`, `FFMPEG_SSH_HOST` + `FFMPEG_SSH_LOCAL_PREFIX`/`FFMPEG_SSH_REMOTE_PREFIX`, and `fuse.sshfs` `/proc/mounts` entries with octal `\ooo` decoding) and picks the longest matching local prefix, with map > host > mounts as the tie-break.
- **Hardening:** hosts starting with `-` or containing whitespace or control characters are rejected from `FFMPEG_SSH_HOST` and `FFMPEG_SSH_MAP` with a `ValueError` naming the variable, skipped from `/proc/mounts`, and rejected again by `ssh_command()`/`extract_sub_ssh()`/`_extract_wav_ssh()`. The ssh argv is `["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=<n>", "--", host, shlex.join(remote_cmd)]`; `FFMPEG_SSH_CONNECT_TIMEOUT` is parsed once per command (1..300, default 15) with a named `ValueError`, and no host-key or key options are set. Remote paths are passed through `shlex.join` of the remote list, so spaces and shell metacharacters stay one quoted argument.
- **Visible use and fallback:** `log_ssh_use()` logs `ffmpeg over ssh on <host>` once per episode (deduplicated by the episode's real path across audio and subtitle extraction) and never logs the path. A failed SSH attempt that falls back to local ffmpeg logs `ffmpeg ssh fallback on <host> (exit N): <short stderr tail>; falling back to local ffmpeg (fallbacks=K)` with the remote path shortened to its basename in the tail, and increments `common.SSH_FALLBACK_COUNT`. `extract_sub` tries copy then re-encode over SSH before falling back once; `extract_wav` falls back after its single SSH attempt.
- **Streaming, no full-stream buffering:** `common.run_ssh_to_file()` runs ssh with `stdout` pointed at an open file and `stderr` at a `TemporaryFile`, reading back only the last 2000 bytes of stderr for the reason. `extract_sub_ssh` streams stdout straight into the subtitle file; `_extract_wav_ssh` streams raw `s16le` PCM into the WAV path after a 44-byte placeholder, truncates an odd trailing byte, then writes the RIFF/WAVE header in place. Partial output is removed on non-zero exit, timeout, empty/short output, and write errors before falling back. Python-side peak memory is now a fixed few KiB (the 44-byte header, a small stderr tail, and stdio buffers) instead of holding the whole PCM stream in `capture_output`.
- **Settings and docs:** registered `FFMPEG_SSH` (bool, default off), `FFMPEG_SSH_MAP`, `FFMPEG_SSH_HOST` (pattern rejects leading `-`/whitespace/control), `FFMPEG_SSH_LOCAL_PREFIX`, `FFMPEG_SSH_REMOTE_PREFIX` and `FFMPEG_SSH_CONNECT_TIMEOUT` (int 1..300, default 15) in `settings_registry.py`; added the README and wiki Reference sections and the `[Unreleased] > Added` CHANGELOG line, including that ffmpeg must be installed on and trusted on the remote host, that host-key checking stays in the user's ssh config, and that this is not part of the Docker image's tested path.
- **Scope:** `process()`, the batching code and the audio.cpp backend were left as on main; only `generate.py`'s `extract_wav` and its `_extract_wav_ssh` helper changed there, plus the `extract_sub` hook in `common.py`.

Tests (`tests/test_ffmpeg_ssh.py`): off by default (including on an sshfs path, no ssh call), each mapping method and cross-method longest-prefix, octal escape decoding, malicious hosts from env/map/mounts and the helper, host after `--`, no StrictHostKeyChecking, connect-timeout parsing/validation, remote path quoting for audio and subtitles, streamed PCM/WAV header (including odd trailing byte), streamed subtitle bytes, partial-file removal on failure and timeout, fallback reason/count/once-per-episode logging, and registry registration/validation.

Evidence:

- Full suite (`.venv/bin` first on `PATH`): `5837 passed in 313.03s (0:05:13)`.
- `ruff check` and `ruff format --check` clean on changed Python files.
- `procoder check`: `procoder gate: 8 clean, 0 unformatted, 0 unchecked, 0 out of scope, 242 hygiene finding(s) (0 blocking)`.

## Review

3e3c3ff4fce5049abaa433bf1b01ae7190e1201a reviewer @ code-reviewer3: REJECT

- **K1 [blocker] `common.py:1263` / `common.py:1264`:** `run_ssh_to_file` writes the 44-byte WAV placeholder through a buffered `fh` and passes `fh` to `subprocess.run` without flushing. A real child writes at file offset 0; on close, Python flushes the placeholder at the current offset, so the file becomes `PCM + 44 zero bytes`. `_extract_wav_ssh` then treats `size - 44` as the data length and overwrites the first 44 PCM bytes with the WAV header. An end-to-end probe with a real `sh`-backed command returned `ok: True`, size 2044, `pcm_is_XY: False` (last 44 bytes zero). The fake tests bypass this by calling `kwargs["stdout"].write(pcm)` on the Python file object rather than a real fd. Flush (or open unbuffered) before spawning, and add a real-subprocess test.
- **N1 [nit] `common.py:1265` / `common.py:1266`:** on a real `subprocess.TimeoutExpired`, stderr was redirected to the temporary file so `e.stderr` is `None`; `run_ssh_to_file` returns an empty tail and the fallback log loses the stderr reason. A real timeout probe returned `tail: b''`; the test's fake `TimeoutExpired(stderr=b"ssh timed out")` hides this. Read the temp stderr tail on timeout.
- **N2 [nit] `common.py:1286` / `common.py:1319`:** if both SSH subtitle attempts exit 0 with empty output, `_extract_sub_ssh_attempt` returns `(False, 0, tail)` and `extract_sub` logs `note_ssh_fallback(..., 0, ...)`, reporting `(exit 0)` instead of an empty-output reason. Treat empty output as its own reason and cover it in tests.

**Evidence:** SSH tests (`tests/test_ffmpeg_ssh.py` and related) pass; full suite (`.venv/bin` first on PATH, `python -m pytest -q`) passed all collected tests, 5837 per the coder's summary; `ruff check` passes. Neutering `_safe_ssh_host` made 11 host-validation tests fail, confirming the host check is exercised. The diff is limited to the eight Owns files and contains no excluded code; off-by-default local paths are unchanged.

### Round 2 (review fix)

- **K1:** Removed the 44-byte placeholder write. `run_ssh_to_file()` now streams stdout to a headerless file with no `initial` bytes. `_extract_wav_ssh()` streams raw PCM to a sibling `<wav>.pcm`, trims an odd trailing byte, then writes the WAV file (RIFF/WAVE header with the true length followed by the exact PCM bytes) and removes the raw file; partial files (both) are removed on failure. Added `test_extract_wav_ssh_with_a_real_child_writes_header_after_streamed_pcm`: a real python child writes 2048 known bytes; the test checks the header, exact PCM, `wave` frame count, and that no raw temp file remains. Checked the diff for other buffered handles passed to a child: none.
- **N1:** On `subprocess.TimeoutExpired`, `run_ssh_to_file()` now reads the stderr temp-file tail (new `_stderr_tail()` helper) instead of `e.stderr` (which is `None` when stderr is a file). Replaced the fake `TimeoutExpired` test with `test_extract_wav_ssh_removes_partial_on_real_timeout_and_logs_stderr_tail`, a real child that writes stderr, writes stdout, and sleeps; it asserts the stderr tail appears in the fallback log.
- **N2:** `_extract_sub_ssh_attempt()` now returns the reason string `"empty output"` when ssh exits 0 but produces no bytes; `extract_sub()` logs that instead of `(exit 0)`. Added `test_extract_sub_logs_empty_output_when_both_ssh_attempts_exit_zero_with_no_output` (real child exiting 0 with no output for both SSH modes) asserting `(empty output)` and no `exit 0` in the log.
- Evidence: `tests/test_ffmpeg_ssh.py` 29 passed; full suite `5839 passed in 307.80s (0:05:07)` (`.venv/bin` first on PATH, `python -m pytest -o addopts= -q`); `ruff check` and `ruff format --check` clean on `common.py`, `generate.py`, `tests/test_ffmpeg_ssh.py`.
- `procoder check`: `procoder gate: 4 clean, 0 unformatted, 0 unchecked, 0 out of scope, 46 hygiene finding(s) (0 blocking)`.

6746c098562738c519c29714342b830d578869b2 reviewer @ code-reviewer3: PASS, verdict file reviews/20261216-ffmpeg-ssh/reviewer-6746c09.json

No blocker or should-fix findings. K1/N1/N2 fixes verified with a real `sh`-backed end-to-end probe: final WAV is the 44-byte header plus the exact 2048 PCM bytes, readable with `wave` (1024 frames, no zero-byte tail, no `.pcm` left); a real timeout kept the stderr tail in the fallback log; empty SSH output logged `(empty output)` rather than `(exit 0)`. The three new tests are real-subprocess tests and all three failed against the round-1 code (3 failed, 26 passed in a scratch copy) and pass now (29 passed). Host-validation subset 13 passed; full suite `5839 passed in 325.10s` with `.venv/bin` first on PATH. Partial files are removed on failure (WAV and `.pcm` on timeout, subtitle output on failure), and no other buffered-handle write to a child remains in the round-2 diff.
