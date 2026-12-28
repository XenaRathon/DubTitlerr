### Added

- **Every spoken line can be reviewed, and an episode declared fully reviewed (#270).** The review page's **Show all lines** lists every dialogue card, and a card outside the repair queue can be accepted, corrected or removed (and restored from **Removed lines**). Once no queued line is open, every correction is on screen and saved corrections or removals are in the `.srt` on disk (Apply saved decisions first), a confirmed **Declare fully reviewed** button marks every line checked in the same local `review_record.py` record and writes its declaration; any later edit or pipeline card change drops the declaration and the page says so. The local record lives in the show decision store under `review_records[episode_key]`; nothing is published. The card-fit check moved to the shared `card_fit.py` so repair and the review page cannot drift.

### Contract changes

- New review API routes `POST /api/lines` and `POST /api/declare`; `GET /api/episode` now includes `lines` and `review`, and `GET /api/episodes` includes optional `review_status`. The local review record is stored under `review_records` in `DECISIONS_DIR/<Show>.json`, with the install peer secret in `review_install_secret` beside the decisions directory.
