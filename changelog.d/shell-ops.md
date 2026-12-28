### Fixed

- **Restart grace period (#375).** The supplied `compose.yaml` sets `stop_grace_period: 15m`, so a stop or restart lets the episode in flight finish instead of Docker's 10-second default SIGKILL leaving a `.dubtitles.fail` marker that skips the episode permanently. An operator with their own compose file must add `stop_grace_period: 15m` under the `dubtitlerr` service.
- **Colon-separated `MERGE_ROOTS` (#376).** `merge_pass.sh` walks every root in the list instead of running `cd` on the whole colon-separated string and exiting 1.
- **Last show in an order file without a final newline (#377).** `gen_loop.sh` processes the final line of `anime_order.txt` even when the file does not end with a newline.
- **Plex section default (#403).** `compose.yaml` and `plex_refresh.py` use the documented section `7` when `PLEX_SECTION` is unset or empty, instead of requesting `/library/sections//refresh`.
