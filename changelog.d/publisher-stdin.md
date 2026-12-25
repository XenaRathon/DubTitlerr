### Fixed

- **The publisher no longer loses shows to ffmpeg reading the show list (#303).** The publisher's per-show loop runs its export with stdin closed, and its ffprobe/ffmpeg probes and extraction calls use `stdin=subprocess.DEVNULL`. Every shell `while read` loop that runs media stages was swept (`tools/publish_subtitles.sh`, `merge_pass.sh`, and `gen_loop.sh`), so commands in their loop bodies no longer inherit the loop's stdin.
