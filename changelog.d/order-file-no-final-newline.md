### Fixed

- **The last show in `anime_order.txt` is no longer skipped when the file lacks a trailing newline (#377).** `gen_loop.sh` now loops with `while IFS= read -r show || [ -n "$show" ]; do` so a final line without a newline is still processed.
