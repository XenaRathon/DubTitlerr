### Fixed

- **An unreadable glossary or a failed subtitle probe no longer loses data.** `mine_glossary.py` leaves an existing glossary that fails to load untouched, logs why, and skips mining that show instead of overwriting it with a fresh dictionary. The signs stage now distinguishes a failed or timed-out ffprobe/ffmpeg from a genuinely empty subtitle track list: the failure is recorded as a build error and retried later instead of marking the episode signs-free.
