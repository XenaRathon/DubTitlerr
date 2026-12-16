# feat: opt-in remote ffmpeg over SSH for sshfs-mounted libraries (step 3 of the audio.cpp contribution)

Status: open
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

- [ ] With `FFMPEG_SSH` unset or off, no `ssh` is ever run and extract_wav/extract_sub behave exactly as on main (tested, including on a path under an sshfs mount); with it on, the three mapping methods work and the longest prefix wins.
- [ ] A host value that could be read as an ssh option, or that contains whitespace or control characters, is rejected from every source; remote paths with spaces and shell metacharacters are quoted safely; all tested.
- [ ] SSH use and every fallback to local ffmpeg are logged (with the reason), output is streamed to disk without holding the whole stream in memory, partial files are removed on failure, settings are registered and documented, and the full suite and `procoder check` pass.

## Evidence

## Result
