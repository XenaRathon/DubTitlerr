### Fixed

- **Restart grace period (#375).** The supplied `compose.yaml` sets `stop_grace_period: 15m`, so a stop or restart lets the episode in flight finish instead of Docker's 10-second default SIGKILL leaving a `.dubtitles.fail` marker that skips the episode permanently. An operator with their own compose file must add `stop_grace_period: 15m` under the `dubtitlerr` service.
- **Colon-separated `MERGE_ROOTS` (#376).** `merge_pass.sh` walks every root in the list instead of running `cd` on the whole colon-separated string and exiting 1; it stops before the next root on a soft stop and rejects a list that names no root.
- **Last show in an order file without a final newline (#377).** `gen_loop.sh` processes the final line of `anime_order.txt` even when the file does not end with a newline.
- **Plex section default (#403).** `compose.yaml`, `plex_refresh.py` and `watch_queue.py` use the documented section `7` when `PLEX_SECTION` is unset, empty or whitespace-only, instead of requesting `/library/sections//refresh` or filtering Plex history by an empty section.
