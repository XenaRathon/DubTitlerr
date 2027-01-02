# Reference

Information-oriented. Values, shapes and filenames, looked up rather than read.

Every default below is the value in the code, not the value in a compose example. Where a
default differs between modules, that is stated rather than smoothed over.

---

## Container

**Image:** `ghcr.io/xenarathon/dubtitlerr`

**Tags:** the git tag of a release (for example `v0.5.8`), plus `latest` pointing at the most recent
release. `latest` never tracks `main`.

**Entrypoint:** `container_run.sh`, which starts three loops in one container:

| Loop     | Script             | Cadence                                   | Work                                                  |
| -------- | ------------------ | ----------------------------------------- | ----------------------------------------------------- |
| Generate | `gen_loop.sh`      | continuous, then `RESCAN_INTERVAL` idle   | GPU: mine, acquire, verify, transcribe                |
| Merge    | `merge_pass.sh`    | every `MERGE_INTERVAL`                    | CPU + LLM: repair, merge signs, deliver, Plex refresh |
| Review   | `review_server.py` | restarts after `REVIEW_RESTART` s on exit | HTTP review UI                                        |

**Stage order within `gen_loop.sh`:** `watch_queue.py` → `mine_glossary.py` →
`glossary_acquire.py` → `glossary_verify.py` → `generate.py`

A run request filtered by season or episode runs the miner with `--reuse`: a video it has already
counted, and that has not changed since, is taken from `GLOSSARY_DIR/.mined/<show>.jsonl` instead of
being read again. The sweep and whole-show requests read every unsubtitled video. Deleting
`.mined/` is safe: the next mine reads the videos again.

**Stage order within `merge_pass.sh`:** `repair.py` → `dub_signs_merge.py` → `mux.py` (delivery:
a sidecar by default, a mux with `OUTPUT_MODE=mux`) → `plex_refresh.py`

A failed repair or signs stage skips delivery for that episode. The episode is retried on the next
pass. See [Stage outcomes](#stage-outcomes).

**Stopping:** the entrypoint traps SIGTERM and SIGINT and does not forward them to the work. It
creates the stop flag file (`STOP_FLAG`, default `/tmp/dubtitlerr.stop`) and prints
`soft stop requested`. While the flag exists, no loop starts a new show, episode, glossary step
or mux. The review server is the exception: the entrypoint sends it SIGTERM, and the server
stops accepting connections, gives a write already in its handler up to 10 seconds to finish,
does not wait for idle or long-lived read connections, and exits 0. The entrypoint kills it if it
is still running after 13 seconds, and waits for it to be gone before printing
`soft stop complete` and exiting 0. This also covers a review-only container started with `--entrypoint python3 /app/review_server.py`, where Python
is PID 1 and an unhandled SIGTERM would otherwise be dropped by the kernel. The flag is
deleted at startup, so a stopped container that you start again runs normally. `docker stop`
sends SIGKILL once its `-t` grace period is over (10 seconds by
default), so set `-t` above your longest single unit of work. With the default, a long write on
the Review page can also be cut off. The supplied `compose.yaml` sets
`stop_grace_period: 15m` on the `dubtitlerr` service, which `docker compose stop` and `docker compose
restart` honour; an operator with their own compose file must add `stop_grace_period: 15m` under that
service. Inside the glossary steps,
`mine_glossary.py`, `glossary_acquire.py` and `glossary_verify.py` also check the flag between
episodes, terms and escalation pairs. Releases up to 0.2.2 check it only before a glossary step
starts, so an acquire step runs to its end or to `ACQUIRE_TIMEOUT`.

The container runs as **root**, so `generate.py` can chown into the media tree. `Dockerfile.builder` is the image; build from it and only from it.

---

## Per-episode files

All are written beside the video, sharing its basename, unless `OUTPUT_ROOT` is set (see [Output root](#output-root)). In the default sidecar mode the delivered subtitle stays beside the video as `<video name><OUTPUT_SUFFIX>.ass` or `.srt` (default suffix `.eng.dubtitles`). It is the file your player loads, so it keeps the working name unless you change `OUTPUT_SUFFIX`. If the sidecar came from subgen with `SKIP_IF_EXTERNAL_SUBTITLES_EXIST`, replacing the `.srt` with the merged `.ass` does not trigger a re-transcribe loop. Deleting the delivered sidecar while its `.dubtitles.done` stamp stays does not start a transcription or a model call, and no merge pass or generate run brings it back on its own. The episode's review page reports the missing sidecar and offers **Make subtitle again** (`POST /api/redeliver`, the same user role as the other write actions): it restores the byte-exact `.dubtitles.delivered` copy kept at delivery time, or for a delivery from before that copy existed re-renders from the episode's stored `conf.json`, stored repair summary replacements, decision-store human rulings/removals and the video's embedded signs for an `.ass`, refusing when the repair summary is missing or unreadable, when the stored copy does not match the stamp's recorded bytes, or when the rebuilt byte size differs from the stamp. A failed re-delivery leaves no new file beside the video. A user who deletes a subtitle on purpose sees it stay gone until they press that button; without the stored data (or the copy) it is refused with a warning instead. Episodes whose sidecar is still present and mux mode are unchanged.

| Suffix                           | Written by                                                   | Read by                                      | Contents                                                                                                                                                                                                                                                                                                                                                                         |
| -------------------------------- | ------------------------------------------------------------ | -------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `.eng.dubtitles.srt`             | `generate.py`, `repair.py`, `review_apply.py`                | `dub_signs_merge.py`, `mux.py`               | The dialogue transcript from the dub audio                                                                                                                                                                                                                                                                                                                                       |
| `.eng.dubtitles.ass`             | `dub_signs_merge.py`, `review_apply.py`                      | `mux.py`                                     | Dialogue plus signs, songs and credits                                                                                                                                                                                                                                                                                                                                           |
| `.dubtitles.conf.json`           | `generate.py`, `repair.py`                                   | `repair.py`, `glossary_acquire.py`, `mux.py` | Per-cue `avg_logprob` and `no_speech_prob`, `null` when the speech backend gives no confidence                                                                                                                                                                                                                                                                                   |
| `.dubtitles.delivered`           | `mux.py` (sidecar delivery)                                  | `mux.py`                                     | Byte-exact copy of the subtitle sidecar delivery shipped (beside `conf.json` under `OUTPUT_ROOT`), restored when that file is deleted and **Make subtitle again** is requested on the review page; parked with the other sidecars on a replaced video and removed after a mux succeeds                                                                                           |
| `.dubtitles.words.json`          | `generate.py` (words), `mux.py` (refreshes identity)         | `generate.py`                                | Per-word confidences, audio duration, `backend`, `confidence_source`, `confidence_missing_fields`, and the `video_size`/`video_mtime` of the video they were decoded from (plus `audiocpp_model`/`audiocpp_family` for audio.cpp); lets a text-tier re-run skip the GPU only for that video. After our own mux rewrites the video it moves a matching identity to the muxed file |
| `.dubtitles.done`                | `common.py`, `mux.py`                                        | `generate.py`, `mux.py`                      | Completion stamp: delivery mode, size, mtime, tier versions. A stamp with no mode (written before 0.4.0) reads as `mux`                                                                                                                                                                                                                                                          |
| `.dubtitles.text-build`          | `generate.py`                                                | `common.py`                                  | The `TEXT_VERSION` that built the cards, so an episode built before a bump is not stamped current                                                                                                                                                                                                                                                                                |
| `.dubtitles.pending.json`        | `generate.py`, `review_apply.py`, rework tools               | `common.py`, `mux.py`, `merge_pass.sh`       | Pending-delivery marker: the size and mtime of the video a freshly built or reworked sidecar belongs to. Delivery requires it (or a valid stamp) and clears it after writing the stamp                                                                                                                                                                                           |
| `.dubtitles.fail`                | `generate.py`                                                | `generate.py`                                | Poison marker after a hard crash. Delete it to retry. Stopping the container no longer leaves one (0.2.2 and later)                                                                                                                                                                                                                                                              |
| `.dubtitles.stages.json`         | `repair.py`, `dub_signs_merge.py`, `mux.py`, `merge_pass.sh` | `merge_pass.sh`, `mux.py`                    | One outcome per stage (repair, signs, mux). See [Stage outcomes](#stage-outcomes)                                                                                                                                                                                                                                                                                                |
| `.dubtitles.mux-recovery`        | `mux.py`                                                     | `mux.py`                                     | Written when a failed cross-device copy may have damaged the episode. While it exists, mux refuses that episode                                                                                                                                                                                                                                                                  |
| `.muxtmp.mkv.recovered`          | `mux.py`                                                     | you                                          | The complete muxed file that failed copy kept. The marker names its path                                                                                                                                                                                                                                                                                                         |
| `.dubtitles.crash.json`          | `generate.py`                                                | -                                            | Exception type, message and time from that crash                                                                                                                                                                                                                                                                                                                                 |
| `.dubtitles.qc.json`             | `generate.py`                                                | `mux.py`                                     | Quality counters, cps quantiles, layout violations, and duration flags (schema version 6: overlong and drip_chain, plus skipped-speech counts)                                                                                                                                                                                                                                   |
| `.dubtitles.repair.csv`          | `repair.py`                                                  | -                                            | Audit trail: original, repaired, reference, latency                                                                                                                                                                                                                                                                                                                              |
| `.dubtitles.repair-summary.json` | `repair.py`                                                  | `mux.py`                                     | Targets, repaired, skipped, latency, model, rules                                                                                                                                                                                                                                                                                                                                |
| `.dubtitles.episode.lock`        | `repair.py`, `review_apply.py`                               | `repair.py`, `review_apply.py`               | Keeps **Apply saved decisions** from writing while repair rebuilds the episode                                                                                                                                                                                                                                                                                                   |
| `.dubtitles.unresolved.jsonl`    | `unresolved.py`                                              | `unresolved.py`, `review_server.py`          | Rejections awaiting human triage (the review queue)                                                                                                                                                                                                                                                                                                                              |
| `.<video name>.dubtitlerr-orig`  | `mux.py`                                                     | `mux.py`                                     | Mux mode only: a hidden hardlink to the original video, made right before the replace. Pruned after `MUX_BACKUP_DAYS`                                                                                                                                                                                                                                                            |
| `<sidecar name>.bak`             | `mux.py`                                                     | you                                          | A different subtitle file that was already at the sidecar's destination, moved aside instead of overwritten                                                                                                                                                                                                                                                                      |
| `.dubtitles.publish_gate.json`   | `publish_gate.py`                                            | `publish_gate.py`                            | What the publish gate found: its mode, the reasons, the thresholds and a checksum of the subtitle. An `enforce` refusal holds while these still match                                                                                                                                                                                                                            |
| `.dubtitles.mux.log`             | `mux.py`                                                     | -                                            | Tracks dropped, defaults set                                                                                                                                                                                                                                                                                                                                                     |

Two files the web UI writes are not per episode: `GLOSSARY_DIR/.flagged/<Show>.json` holds the glossary entries flagged as wrong on this install, and `contributions.jsonl` in the config folder lists what was sent with the Contribute buttons.

Two status files are not per episode: `run-status-gen.json` and `run-status-merge.json` sit in the directory of
`HEARTBEAT_PATH` (`/config` by default), and each loop rewrites only its own. See [Run status](#run-status).

A `.stale` suffix is appended to prior-version output during a version upgrade, e.g.
`.eng.dubtitles.srt.stale`. The `.dubtitles.done` stamp is the only already-done signal: an embedded Dubtitles track alone does not count, so episodes muxed before stamps existed regenerate on the first sweep.

A sidecar is delivered as fresh work only when a valid `.dubtitles.done` stamp describes it, or a `.dubtitles.pending.json` marker names the current video's size and mtime. An old leftover with no stamp or marker, a removed stamp, a replaced video, or a newer file beside a stale stamp is held as `awaiting regeneration` instead of being stamped current. When the video was replaced under an old stamp, `generate.py` parks the sidecar and transcribes that one episode again. Otherwise it rebuilds the subtitle from `.dubtitles.words.json` when those words are usable (a text-tier replay, no GPU); when they are missing it leaves the sidecar held, logs `HELD`, and the status page shows why and what to do (`remove the sidecar to re-transcribe`). Delivered libraries need no migration: a valid stamp wins over any leftover marker and clears it. A rework tool writes the marker bound to the video the old stamp described, or to the identity in an existing marker when the stamp is gone; a fresh marker that already matches the current video wins over an old stamp. With neither identity it writes no marker, so the episode stays held for a rebuild from words or a visible reason instead of binding old subtitles to a replacement. Then it drops the stamp; mux writes the new stamp first and clears the marker after it.

Words record the size and mtime of the video they were decoded from (`video_size`/`video_mtime`), with the same 1 s mtime tolerance as the stamp. When the current video differs, `common.read_words` rejects the cache (`words_video_mismatch`) and generate re-transcribes that one episode instead of rebuilding its subtitle from a previous video's words; an old `.dubtitles.pending.json` marker for another video also forces re-transcription. After our own mux rewrites the video (mkv in place or mp4 to mkv), it retargets a words cache whose recorded identity matched the pre-mux file to the muxed file, so the next `TEXT_VERSION` bump rebuilds a mux-mode library on the CPU text tier instead of re-transcribing it; a foreign replacement still mismatches and is re-transcribed. Words written before those fields existed, or with only one half present, are legacy unknown (`words_video_unknown`) and stay usable, so upgrading does not re-transcribe the library in bulk; the next fresh transcription records the identity. Video paths used to check the words identity and the pending marker are contained lexically under the episode's directory (symlinked libraries, season folders and videos keep working in their in-folder spelling; out-of-folder or dot-segment paths are refused), and a words-identity refresh that cannot locate its output warns and leaves the completed mux successful. `SKIP_IF_SRT=0` forces a fresh transcription of an unverified `.srt` sidecar instead of replaying words or holding it.

## State store

`state_store.py` (not yet imported by the pipeline) is the SQLite episode-state store for
[#255](https://github.com/XenaRathon/DubTitlerr/issues/255), a fresh stdlib reimplementation
credited to SaxxyToo/DubTitlerr (GPL-3.0). It lives at `STATE_DB` (default `$CONFIG_DIR/state.db`)
and refuses a network or FUSE filesystem, a corrupt database, or an unknown schema version with an
error naming `STATE_DB`. Keys are canonical NFC POSIX paths relative to the library root (no
absolute paths or `..`); paths resolving through a symlink outside the library root are refused.
Schema version 1 holds `episodes`, `artifacts` (the twelve sidecar kinds, each in a `live` or
`parked` slot), `unresolved`, `spend_entries` and `episode_leases`. The CLI provides `init`,
`backup DEST` and `bind ROOT`, plus the migration commands `census ROOT`, `import ROOT`,
`export ROOT` and `prune ROOT` (all take `--db`; `import`/`export`/`prune` are dry-run unless
`--apply` is given, `export` accepts `--kind` and `--force`, `prune` accepts `--force`, and
`--json` prints a machine-readable result). A database is bound to one library root in
`store_meta`: `import --apply` binds an unbound empty database and `bind ROOT` binds any database
explicitly; import, export and prune refuse a different root, and every command refuses an unbound
database that still holds episodes or artifacts rather than guessing which root owns them, so one
root can never read, write or prune another root's rows. Stop the container (generate and merge loops) before `import --apply` or `export --apply`:
until the pipeline reads the store it still reads the sidecar files that import moves out of the
tree, and removing `.done` stamps can start re-transcription. The apply commands refuse to
start if any affected episode has an unexpired row in `episode_leases`; a still-running or
hard-killed migration can leave its `state-migrate` row behind, so a rerun refuses for up to
`MIGRATION_LEASE_TTL` (300 s) naming the other migration run (still running or crashed) and
when it expires -- wait for it to finish or expire, or delete that row to retry immediately.
Otherwise they take each episode's
migration lease row only when the loop reaches that episode, renew and re-check its token
immediately before the destructive action (unlink, export write or prune delete), and release it
when the episode is done; a long run across episodes therefore does not fail when the lease TTL
passes. If another owner holds or replaces an episode's lease mid-run, that episode is skipped
and reported, the rest complete, and the command exits non-zero. Import commits each row before
unlinking its legacy file, verifies the file's
inode, size and mtime and re-reads its current bytes to confirm the imported payload before
unlinking, imports dependencies first with `.dubtitles.done` last, resumes after a crash, stops on
a conflict with a newer or different file, and never touches deliverables, mux backups, recovery
markers or foreign `.bak`/`.tmp` files; symlinked state files and symlinked directories are
reported as skipped, names that are not valid UTF-8 are skipped rather than crashing,
unreadable directories are reported as skipped (and make `census`/`import` exit non-zero),
and a file that vanishes before its read is recorded as an error while the run continues with
the rest. Export
restores every moved sidecar byte for byte at its original path spelling (including NFD names)
with its recorded modification time, mode and ownership, and restores parent directory mtimes;
a destination whose bytes differ from the row or cannot be read is skipped and listed so the
command exits non-zero, and is only overwritten with `--force`. `prune` drops episodes whose video is gone, matching
extensions case-insensitively and NFD/NFC names, reporting paths that escape the library root or
videos it cannot inspect as skipped instead of pruning them (and exiting non-zero when any
episode is skipped), and refusing to run when no episode video is found or more than 10% of
episodes would be removed unless `--force` is passed. Dry-run planning opens an idle WAL
database with SQLite's `immutable` flag so it creates no `-wal`/`-shm` sidecars and works on a
read-only config directory; if a writer has left uncheckpointed WAL bytes it falls back to
`mode=ro` and may create the shared-memory sidecar, and it refuses a network or FUSE `STATE_DB`
like `connect`. Nothing in the pipeline reads or writes the store yet, so sidecar files and all
existing behaviour stay unchanged. `state_store.py` is copied into the container image so
`census`/`import`/`export`/`prune` can run there.

Per **show** rather than per episode: `.lastrun.json` (cards, staleness census and the `words_missing`, `words_version_mismatch` and `words_reused` words-cache counters) and the glossary's `.acquire-cache.json`.

Beside each glossary: `<glossary>.json.lock` (an advisory lock; the file is harmless to delete),
`<glossary>.json.review-pending` (answers a human gave while a stage held the lock, applied at the next `--review`)
and `<glossary>.json.review-pending.bad` (a pending file that did not parse; kept, never trusted).

### Review queue entries

`.dubtitles.unresolved.jsonl` holds one JSON object per line. Entries stay in the file after they
are resolved; the review view filters them. Keys: `stage`, `reason`, `original_text`,
`proposed_text`, `avg_logprob`, `resolved`, and since this release `guard` (the check that refused
a repair) and, for dismissed entries, `dismissed` and `changes`.

| Reason                   | Stage       | Meaning                                                                                                                                                                                                                                                                                                                                                            |
| ------------------------ | ----------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `no_reference`           | repair      | No fansub anchor overlapped the card. Not in the primary view                                                                                                                                                                                                                                                                                                      |
| `rejected_guard`         | repair      | The model proposed an edit and `accept_repair` refused it. `guard` names the check: `length_ratio`, `fits_card` (a card already over the reading-speed limit still takes a fix that only corrects a glossary name), `invents_name`, `vouched_name`, `added_name` (a glossary name the line gives no audio evidence for), `ref_borrow`, `terminal_punct` and others |
| `rejected_name_invented` | repair      | The model substituted a proper noun that is in neither the glossary nor the original                                                                                                                                                                                                                                                                               |
| `rejected_name_part`     | repair      | The repair added or dropped part of a multi-word name the line already had a piece of                                                                                                                                                                                                                                                                              |
| `decision_unfittable`    | repair      | Saved wording for a card the model re-proposed does not fit the card and has no legal split. Original text stands; shown in the default view                                                                                                                                                                                                                       |
| `verdict_unfittable`     | repair      | Saved wording for a card repair skipped (no fansub anchor, empty or unreachable reply) does not fit the card and has no legal split. Original text stands; all-reasons view only                                                                                                                                                                                   |
| `verdict_owed`           | repair      | Repair skipped a card that has a stored verdict it could not apply here (for example a `reject` or `accept` outside the episode's resolved queue, or an unresolved ruling). All-reasons view                                                                                                                                                                       |
| `verdict_stale_proposal` | repair      | The repair model proposed different wording from a saved human ruling. The human outcome ships; the new proposal is queued for review (all-reasons view only)                                                                                                                                                                                                      |
| `llm_empty`              | repair      | The model answered with nothing                                                                                                                                                                                                                                                                                                                                    |
| `rejected_guard`         | punctuation | The punctuation-restore stage's own guard refused a proposal                                                                                                                                                                                                                                                                                                       |

For a human `correct`/`force` wording, in 0.5.1 reading speed was also refused. Since 0.5.2 reading speed alone does not refuse it; line length, line count and the card character limit still apply. A wording over those limits is split across two cards when the card's timing allows, and otherwise the original text stands and the refusal is recorded as `decision_unfittable` or `verdict_unfittable`. Machine proposals and `accept` satisfy the full card profile, reading speed included, with one exception: a card already over the limit takes a change that only corrects a glossary name.

A rejected repair that changes more than `REPAIR_AUTO_DISMISS_WORDS` words carries
`"dismissed": true` and a `changes` count. The review page's default view and
`unresolved.pending(primary_only=True)` skip it; the all-reasons view and the command-line `--all`
show it. A stored human verdict is looked up before any guard runs, so dismissing never overrides one.

---

## Stage outcomes

`<stem>.dubtitles.stages.json` holds one record per stage (`repair`, `signs`, `mux`). Each
record has an `outcome` and a `detail`. For example, an episode that mux refused because of a
recovery marker has this mux record (the other stages are left out):

```json
{"mux": {"outcome": "crashed", "detail": "recovery-pending"}}
```

A stage writes its record when it returns. `merge_pass.sh` clears a stage's record before it
runs that stage again, so an old failure never stands in for a new result. A run that dies
mid-stage leaves a `crashed` record.

| Outcome                                                                                   | Counts as | Meaning                                                                                                                                                                                                                                                                                                                                                                                      |
| ----------------------------------------------------------------------------------------- | --------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `ok`                                                                                      | passed    | The stage finished                                                                                                                                                                                                                                                                                                                                                                           |
| `no-video`                                                                                | passed    | There is no media file for the stem                                                                                                                                                                                                                                                                                                                                                          |
| `no-reference`                                                                            | passed    | Older records only. Nothing writes it any more                                                                                                                                                                                                                                                                                                                                               |
| `refused`                                                                                 | failed    | Repair declined to overwrite repairs that already shipped (the `.srt` on disk is raw speech recognition), or, on the `mux` record with a detail that starts `publish-gate:`, `PUBLISH_GATE=enforce` refused to deliver (see [Publish gate](#publish-gate)). A `mux` detail of `target-exists` means a different `.mkv` of the same name is already there, so an `.mp4` was not muxed over it |
| `stopped`                                                                                 | failed    | Repair saw a soft stop between two targets and quit before it rewrote the `.srt`. The next pass runs repair again                                                                                                                                                                                                                                                                            |
| `crashed`, `timeout`, `unwritable`, `backend-unreachable`, `extract-error`, `build-error` | failed    | The stage failed for the reason in its name                                                                                                                                                                                                                                                                                                                                                  |

A failed outcome blocks mux for that episode. The merge pass prints a `skip mux:` line for each
episode it holds back and reports `MERGE PASS INCOMPLETE` at the end. That includes an episode
repair stopped for a soft stop: the next pass clears the `stopped` record and repairs it again.

`llm-empty` is a name in the code's outcome list, but repair never writes it. When a model
answers a target with nothing, repair counts it as `llm_empty` in the repair summary, queues the
line for review, and the stage still records `ok`.

---

## Environment variables

### Paths and roots

| Var              | Default                     | Meaning                                                                                 |
| ---------------- | --------------------------- | --------------------------------------------------------------------------------------- |
| `MEDIA_ROOT`     | `/media`                    | Media mount                                                                             |
| `OUTPUT_ROOT`    | _(empty)_                   | Write generated files here instead of beside the video; see [Output root](#output-root) |
| `ANIME_ROOT`     | `/media/Anime Library`      | Root the generate loop walks                                                            |
| `MERGE_ROOTS`    | `/data/Media/Anime Library` | Roots the merge pass walks (colon-separated)                                            |
| `MUX_ROOTS`      | `/data/Media/Anime Library` | Roots `mux.py` walks                                                                    |
| `ANIME_ORDER`    | `/config/anime_order.txt`   | Show order file                                                                         |
| `GLOSSARY_DIR`   | `/config/glossaries`        | Per-show glossaries                                                                     |
| `DECISIONS_DIR`  | `/config/decisions`         | Per-show verdict stores                                                                 |
| `WIKI_CACHE_DIR` | `/config/wiki_cache`        | Cached Fandom wiki responses                                                            |
| `MODEL_DIR`      | `/subgen/models`            | Whisper model directory                                                                 |

**Folders the walks skip.** Transcription, mining, term acquisition, repair, mux, the merge pass, the review page, `review_apply.py`
sweeps, arc and wiki-scope discovery and direct `dub_signs_merge.py` runs do not enter extras folders
(`data/extras.txt`), `#recycle`, `@eaDir`, `$RECYCLE.BIN`, `lost+found`, or a folder whose name starts with a dot, unless
that name has a `{tvdb-N}` tag. A folder you point them at, or a show you request, is scanned whatever its name; the review page is the exception, and
does not list a show in a hidden folder without the tag even after you request it. A request for one
episode does not reach into a skipped folder inside the show when it is transcribed. Pruning old mux backups looks everywhere.
The review page, `review_apply.py` and `dub_signs_merge.py` log each folder they skip once (not `@eaDir`): review work stored
there stays on disk, but the review page does not list it until the folder is renamed or moved back, and a sweep does not
apply it unless you name the episode or its folder to `review_apply.py`.

If you rename a show folder, for example to add its `{tvdb-N}` tag, rename what is named after it to match: its glossary in
`GLOSSARY_DIR`, its store in `DECISIONS_DIR`, its line in `anime_order.txt`, and its folder under `OUTPUT_ROOT` if you set one.

> **`ANIME_ROOT` and `MERGE_ROOTS` have different defaults.** The generate loop defaults to
> `/media/Anime Library` and the merge pass to `/data/Media/Anime Library`. Set both
> explicitly; do not rely on either default lining up with the other.

### Output

| Var                       | Default          | Meaning                                                                                                                                                                                                                                                                                                                                             |
| ------------------------- | ---------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `OUTPUT_MODE`             | `sidecar`        | `sidecar` leaves the finished subtitle beside the video and never opens the video for writing. `mux` embeds it as the default `Dubtitles` track and keeps a backup. Any other value is fatal: the generate and merge loops print `FATAL ... configuration error` and exit before any work. Changing it delivers every episode again in the new mode |
| `OUTPUT_SUFFIX`           | `.eng.dubtitles` | Sidecar file name after the video name; the extension (`.ass` when signs and songs were merged, else `.srt`) follows the artifact. Empty, or a dot plus up to 63 characters from `A-Z a-z 0-9 . _ -`                                                                                                                                                |
| `MUX_BACKUP_DAYS`         | `14`             | Mux mode: days a `.dubtitlerr-orig` backup is kept, 0 to 365. `0` deletes it once the mux is verified                                                                                                                                                                                                                                               |
| `MUX_BACKUP_MIN_FREE_PCT` | `10`             | Mux mode: when the disk holding backups has less free space than this percent (0 to 50, `0` is off), the oldest backups are deleted first. A deleted backup cannot restore the original                                                                                                                                                             |

A bad `OUTPUT_MODE`, `MUX_BACKUP_DAYS` or `MUX_BACKUP_MIN_FREE_PCT` is fatal before any stage runs, with no fallback.
`OUTPUT_MODE` and `OUTPUT_SUFFIX` are first-wave settings under Settings > Output.

#### Output root

`OUTPUT_ROOT` redirects the files the pipeline writes (the stage record, repair summary, quality counters, words, pending markers, `conf.json` and the `.srt`/`.ass` it builds) onto a mirror of `MEDIA_ROOT`, which may be a separate disk or mount rather than another branch of a pooled filesystem, so they land on a disk with space. The video, the `.dubtitles.done` stamp, the `.dubtitles.fail` poison marker, mux backups and the delivered subtitle in sidecar mode stay beside the video at the media path. A file found under `OUTPUT_ROOT` maps back to its media path before the video and stamp are looked up, and every reader follows the writers across both trees.

- Reads follow writes for the built sidecars listed above. When a sidecar is delivered from `OUTPUT_ROOT` onto another filesystem, it is moved with a copy that keeps its owner and mode, then an atomic replace.
- The "awaiting regeneration" hold checks both the built subtitle under `OUTPUT_ROOT` and the delivered subtitle beside the video, so a leftover build is held and never delivered or stamped current after a version bump. A leftover build is never silently deleted.
- Files left beside the video from before `OUTPUT_ROOT` was set are still read as legacy fallbacks: a reader uses them when the mirrored file does not exist yet, writes new builds under `OUTPUT_ROOT`, and leaves the old file in place. Generate parks stale or replaced sidecars as `.stale`; a held leftover is not delivered until it is proven fresh.

### Transcription

| Var                                  | Default          | Meaning                                                                                                                                                                                                                                                                                                                     |
| ------------------------------------ | ---------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `WHISPER_MODEL`                      | `large-v3-turbo` | Whisper model. `large-v3` scores higher; see [Choosing an ASR model](Choosing-an-ASR-Model.md)                                                                                                                                                                                                                              |
| `COMPUTE_TYPE`                       | `int8`           | Precision. On Pascal cards `float16` does not load at all — this is not a quality knob there                                                                                                                                                                                                                                |
| `WHISPER_BEAM_SIZE`                  | `7`              | Beam width                                                                                                                                                                                                                                                                                                                  |
| `REQUIRE_ENG`                        | `1`              | Skip episodes with no English audio track                                                                                                                                                                                                                                                                                   |
| `SKIP_IF_SRT`                        | `1`              | Skip an episode that already has a dubtitle sidecar; turn off (`0`) to force a fresh transcription even when the sidecar has no valid stamp or usable words                                                                                                                                                                 |
| `SHOW_NAME`                          | _(empty)_        | Override the show name derived from the path                                                                                                                                                                                                                                                                                |
| `GLOSSARY_FILE`                      | _(empty)_        | Override the glossary resolved from the show                                                                                                                                                                                                                                                                                |
| `FFMPEG_TIMEOUT` / `FFPROBE_TIMEOUT` | `1800` / `60`    | Seconds                                                                                                                                                                                                                                                                                                                     |
| `FFMPEG_SSH`                         | `0`              | `1` opts into running ffmpeg on the media host over SSH for mapped paths                                                                                                                                                                                                                                                    |
| `FFMPEG_SSH_MAP`                     | _(unset)_        | comma-separated `local=host:remote` mappings; longest prefix wins                                                                                                                                                                                                                                                           |
| `FFMPEG_SSH_HOST`                    | _(unset)_        | ssh host for paths under `FFMPEG_SSH_LOCAL_PREFIX`                                                                                                                                                                                                                                                                          |
| `FFMPEG_SSH_LOCAL_PREFIX`            | `/`              | local path prefix mapped to `FFMPEG_SSH_REMOTE_PREFIX` on `FFMPEG_SSH_HOST`                                                                                                                                                                                                                                                 |
| `FFMPEG_SSH_REMOTE_PREFIX`           | `/`              | remote path prefix paired with `FFMPEG_SSH_LOCAL_PREFIX`                                                                                                                                                                                                                                                                    |
| `FFMPEG_SSH_CONNECT_TIMEOUT`         | `15`             | ssh `ConnectTimeout` in seconds (1..300)                                                                                                                                                                                                                                                                                    |
| `ASR_BACKEND`                        | _(unset)_        | `audiocpp`/`audio.cpp`/`cohere`: experimental audio.cpp backend; `gemini`: hosted Gemini provider (episode audio sent to Google, about $0.07 per 22-minute episode); a registered hosted provider's name selects it (only `gemini` ships); unset, `faster-whisper` or `whisper`: faster-whisper. Any other value is refused |
| `ASR_PROVIDER_TEST_CLIP`             | _(unset)_        | Path to a short speech clip; required when `ASR_BACKEND` names a hosted provider. The provider must return word timestamps for it before any episode audio is sent                                                                                                                                                          |
| `ASR_API_KEY_ENV`                    | _(unset)_        | Name of the environment variable that holds the hosted provider's API key (the name, never the key)                                                                                                                                                                                                                         |
| `ASR_MONTHLY_LIMIT_USD`              | `5.0`            | Monthly spending limit for hosted speech services, in US dollars; `0` turns the limit off. A provider with no known price or a zero estimate is refused while the limit is on; requests that never left your machine release their reservation, while every other failure keeps the estimate                                |
| `ASR_FALLBACK_TO_LOCAL`              | `0`              | `1` transcribes with local faster-whisper (`WHISPER_MODEL`, default `large-v3-turbo`) when a hosted service fails; off by default: a failed hosted call writes no subtitle and the log says why                                                                                                                             |
| `AUDIOCPP_MODEL`                     | _(default path)_ | GGUF model path for `ASR_BACKEND=audiocpp`; default is `MODEL_DIR/cohere-transcribe-2.gguf`                                                                                                                                                                                                                                 |
| `AUDIOCPP_CLI_BIN`                   | `audiocpp_cli`   | `audiocpp_cli` binary name or path                                                                                                                                                                                                                                                                                          |
| `AUDIOCPP_FAMILY`                    | `cohere_asr2`    | model family passed to `audiocpp_cli --family`                                                                                                                                                                                                                                                                              |
| `AUDIOCPP_BACKEND`                   | _(by device)_    | compute backend passed to `audiocpp_cli --backend` (cpu when `ASR_DEVICE=cpu`, else cuda)                                                                                                                                                                                                                                   |
| `AUDIOCPP_SAMPLE_RATE`               | `16000`          | sample rate used to convert word sample offsets to seconds                                                                                                                                                                                                                                                                  |
| `AUDIOCPP_CHUNK_BATCH`               | `8`              | chunks per batch call for long files; `1` disables chunked calls                                                                                                                                                                                                                                                            |
| `AUDIOCPP_BATCH_SIZE`                | `4`              | episodes per batch call; `1` disables episode batching                                                                                                                                                                                                                                                                      |
| `AUDIOCPP_CLI_TIMEOUT`               | `7200`           | seconds one `audiocpp_cli` invocation may take                                                                                                                                                                                                                                                                              |
| `AUDIOCPP_EXTRA_ARGS`                | _(unset)_        | extra CLI flags, shell-split without running a shell                                                                                                                                                                                                                                                                        |

`ASR_BACKEND=audiocpp` selects the experimental Cohere Transcribe 2 backend through audio.cpp; it is not the tested default, and the bake-off keeps faster-whisper. Switching the backend or model applies to episodes that still need transcribing (and to cached-words checks), not to episodes with a valid `.dubtitles.done` stamp (the stamp has no model or backend field, as with `WHISPER_MODEL`). To re-transcribe a stamped episode, delete its `.dubtitles.done` stamp and sidecars (see [Redo an episode from scratch](How-To-Guides.md#redo-an-episode-from-scratch)); the next sweep re-transcribes it. A silent chunk or file (empty transcript, no words) yields no words instead of failing the episode, and the log line `audiocpp: silent chunks=N of M` reports the count; a missing result for a request that did have text still fails.

**Skipped speech (0.5.5, local faster-whisper only).** After transcribing, every wordless stretch of 10 s or more, including one at the start or end of the audio, is checked with the Silero speech detector. A stretch with speech is transcribed again, and a recovered line is kept only if it passes stricter hallucination and timing checks. The log and `.dubtitles.qc.json` count the stretches checked, re-transcribed, skipped and recovered. There is no setting for it, and finished episodes are not re-transcribed automatically (see [Redo an episode from scratch](How-To-Guides.md#redo-an-episode-from-scratch)).

`FFMPEG_SSH=1` opts into running `ffmpeg` on the media host over SSH for paths matched by `FFMPEG_SSH_MAP`, `FFMPEG_SSH_HOST` + prefixes, or `/proc/mounts` sshfs mounts (longest prefix wins). It is off by default and does not auto-detect sshfs. `ffmpeg` must be installed on the remote host and you must trust that host; host-key checking and keys stay in your own ssh config. This is not part of the Docker image's tested path. SSH use and every fallback to local ffmpeg are logged.

#### Speech confidence

Each speech backend hands the pipeline a transcription result with an explicit `confidence_source`: `whisper` (segment `avg_logprob` and `no_speech_prob` and per-word `prob` all present), `partial` (some present) or `none` (none). Missing confidence is `null`, never 0.0 or 1.0; faster-whisper's legacy word-probability coercion below is the one exception.

- **Whisper:** its cards, `conf.json`, repair targets and low-confidence flags are unchanged, including the legacy rule that a 0.0 or missing word probability counts as 1.0. Existing Whisper `words.json` caches stay valid.
- **audio.cpp:** missing confidence stays `null`. A pre-change audio.cpp `words.json` cache (no confidence metadata) replays as unknown confidence: its placeholder values are discarded and the transcript is kept without retranscribing.
- **What you see:** when the source is not `whisper`, generate logs one line per episode, `confidence: backend=<name> source=<partial|none> missing=<fields>`. The episode log adds `unknown-conf=<n>`, the QC sidecar and lastrun record `unknown_conf`, and `conf.json` holds `null` for an unknown value.
- **Downstream:** unknown is neither low nor confident. A card with unknown `no_speech_prob` is not excluded from repair, an unknown `avg_logprob` does not trigger the low-confidence rule, and the hallucination gate records `rule_low_conf_unknown` instead of marking the card clean.
- **Decoder identity and stamps:** `decoder_identity()` includes the backend, and the audio.cpp model path and family, so switching backends or audio.cpp models does not reuse another decoder's cached transcript. `TRANSCRIBE_VERSION` stays 4 and `TEXT_VERSION` stays 12.

### Repair

| Var                                  | Default                                            | Meaning                                                                                                                                                                                                                                                                                                             |
| ------------------------------------ | -------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `REPAIR_MODEL`                       | `qwen3-4b-instruct`                                | Repair model                                                                                                                                                                                                                                                                                                        |
| `REPAIR_BACKEND`                     | `llamacpp`                                         | `llamacpp`, `ollama` or `openai` (any OpenAI-compatible chat API; see the rows below)                                                                                                                                                                                                                               |
| `REPAIR_LLAMACPP_URL`                | `http://127.0.0.1:8090/v1/chat/completions`        | llama.cpp chat endpoint. The server behind it **must** be started with `--jinja`, or `chat_template_kwargs.enable_thinking=false` is silently ignored and a thinking-capable model burns its whole budget on reasoning and returns empty content                                                                    |
| `OLLAMA_URL`                         | `http://127.0.0.1:11434/api/generate`              | Ollama endpoint                                                                                                                                                                                                                                                                                                     |
| `REPAIR_MODEL_SECONDARY`             | _(same as primary)_                                | Second-opinion model for name changes                                                                                                                                                                                                                                                                               |
| `REPAIR_UNANCHORED`                  | `0` (off; `1` on the 2026-09-06 reference install) | Global override; per-show glossary field preferred for new installs (see How-To-Guides.md)                                                                                                                                                                                                                          |
| `DECISIONS_APPLY`                    | `1`                                                | Apply stored human verdicts during repair                                                                                                                                                                                                                                                                           |
| `REPAIR`                             | `1` (on)                                           | Run repair in the merge pass; off holds episodes before repair, signs and mux, writing no stage record or stamp, and logs the held count at the end of the pass (Settings > Repair, admin-only)                                                                                                                     |
| `LOGPROB_MIN`                        | `-0.4`                                             | Below this average logprob, a line is a repair target                                                                                                                                                                                                                                                               |
| `NSP_MAX`                            | `0.5`                                              | Above this no-speech probability, a line is skipped                                                                                                                                                                                                                                                                 |
| `LEN_RATIO_MIN` / `LEN_RATIO_MAX`    | `0.6` / `1.5`                                      | Accepted length change                                                                                                                                                                                                                                                                                              |
| `MAX_REF_BORROW`                     | `3`                                                | Words a repair may take from the reference                                                                                                                                                                                                                                                                          |
| `REPAIR_PHONETIC_MIN`                | `0.75`                                             | Phonetic similarity floor for a name correction                                                                                                                                                                                                                                                                     |
| `REPAIR_TIMEOUT_CONNECT` / `_READ`   | `10` / `120`                                       | Seconds. `_READ` applies to each socket read, not to the whole request; see `REPAIR_REQUEST_DEADLINE`                                                                                                                                                                                                               |
| `REPAIR_OPENAI_URL`                  | _(unset)_                                          | Full chat-completions URL of an OpenAI-compatible API. Used when `REPAIR_BACKEND=openai`                                                                                                                                                                                                                            |
| `REPAIR_OPENAI_KEY_ENV`              | _(unset)_                                          | The **name** of the environment variable that holds the API key. The key is read at call time, a trailing CR or LF is stripped, and its value is never logged                                                                                                                                                       |
| `REPAIR_MAX_TOKENS`                  | `1024`                                             | `max_tokens` for the `openai` backend. A reasoning model that spends all of it thinking returns empty content, which repair counts as the backend being unreachable. A value that is not a number logs a warning and uses the default                                                                               |
| `REPAIR_EXTRA_BODY`                  | _(unset)_                                          | JSON object merged into the request body, for provider options such as `{"enable_thinking": false}`. It cannot replace `model` or `messages`. A value that is not a JSON object makes every call fail as unreachable                                                                                                |
| `REPAIR_OPENAI_RETRIES`              | `2`                                                | Retries after HTTP 429 or 5xx, so three attempts in all. Each waits the `Retry-After` value (at most 30 s), or 2 s and then 4 s when there is none                                                                                                                                                                  |
| `REPAIR_RETRY_SLEEP_BUDGET`          | `600`                                              | Seconds of retry waiting allowed per episode. Once spent, each remaining target gets one attempt                                                                                                                                                                                                                    |
| `REPAIR_REQUEST_DEADLINE`            | `300`                                              | Seconds one HTTP request may take in total, connect plus response (minimum 10). A server that trickles bytes defeats `REPAIR_TIMEOUT_READ`, so this caps the whole request                                                                                                                                          |
| `REPAIR_EPISODE_DEADLINE`            | `3600`                                             | Seconds repair may spend on one episode; `0` turns it off. Past it, the episode is refused like an outage. The slowest of 1,631 production episodes took 897 s                                                                                                                                                      |
| `REPAIR_UNREACHABLE_REFUSE_PCT`      | `10`                                               | Refuse an episode when the backend failed this percent (1 to 100) or more of the targets that reached it                                                                                                                                                                                                            |
| `REPAIR_MAX_CONSECUTIVE_UNREACHABLE` | `5`                                                | This many failures in a row count as an outage and end the episode                                                                                                                                                                                                                                                  |
| `REPAIR_TRANSPORT_RETRIES`           | `2` (0 to 5)                                       | Retries on the `openai` backend after a failure that is known to happen before the request is sent: connection refused, DNS, connect timeout. A read timeout or a dropped connection after sending is never retried, because the provider may already have the request. `0` turns it off                            |
| `REPAIR_KEEP_NAME_PARTS`             | `1`                                                | A name said alone stays alone, and a full name stays full. Repair refuses a proposal that adds or drops a name part next to a name the line already has, and adds one sentence about it to the prompt when the glossary lists names. `0` turns both off. See [stored verdicts](#stored-verdicts-and-prompt-changes) |
| `REPAIR_AUTO_DISMISS_WORDS`          | `6`                                                | A repair a guard refused that changes more than this many words is still written to the queue file, marked `dismissed`, but the primary review view skips it. `off` turns it off. Words added plus words dropped are counted, so re-spacing a known phrase counts as no change                                      |
| `REPAIR_ACCEPT_PUNCT_CASE_ONLY`      | _(off)_                                            | `1` lets a proposal that only **adds** a `.` or `,` (and makes a safe case change) skip the "one more visible character" layout check. It never accepts removed or changed punctuation. Added commas can still change meaning, so audit a sample before you rely on it                                              |
| `REPAIR_GUARD_TERMINAL_PUNCT`        | _(off)_                                            | `1` refuses a proposal that adds or removes a terminal `?`, swaps `!` and `?`, or turns a trailing ellipsis into `.` or `!`. On 451 real pairs it refused 21, and most of those were corrections, so it is off                                                                                                      |

**Repair targets.** A card is sent to repair when it passes the speech gate (`no_speech_prob` at or below `NSP_MAX`, default 0.5) and at least one of: `avg_logprob` is below `LOGPROB_MIN` (default -0.4); a per-word probability is below `LOW_WORD_PROB` (0.25); or `glossary.name_suspect` finds a near glossary name or an unknown capitalised token. Unknown confidence is neither non-speech nor low confidence, but the name check still applies. Straight-apostrophe English contractions (`It's`, `That's`, `You're`, `I'll`, `Let's`, `He's`, `We've`, `Don't`, `Aren't`, `Won't`, `Can't`) and possessives of English words or exact glossary names (`King's`, `Gyro's`) are not name suspects, while apostrophe names (`O'Brien`) and unknown-name possessives (`Zorblax's`) still flag. The check uses the word list at `WORDLIST_PATH` (`wamerican` in the image). A card that passes the speech gate is also sent when its overlapping reference cues carry a glossary name that the line lacks, and a word of the line is spelled like a word of that name (difflib ratio 0.5 or more). Caption speaker labels and sound cues do not count, a name made only of ordinary words is ignored, one part of a multi-word name already in the line counts as the name being there, and the rule is off (and logs it) when the word list cannot be read.

**When repair refuses an episode.** Repair leaves the `.srt` as it was, records
`backend-unreachable`, and retries the episode on a later pass when:

- the backend failed `REPAIR_UNREACHABLE_REFUSE_PCT` percent or more of the targets that reached it,
- `REPAIR_MAX_CONSECUTIVE_UNREACHABLE` failures came in a row, or
- the episode ran past `REPAIR_EPISODE_DEADLINE`.

A failure is a connection error, a timeout, HTTP 401, 403, 408, 429 or 5xx, a missing or
malformed key, or (on the `openai` backend) an empty reply that hit the token limit. HTTP 400,
404, 409, 413 and 422 mean the model rejected that one request: the line keeps its transcript text
and is queued like an empty reply, with no retry. If every request of an episode is rejected that
way, the episode is refused, because the model id or the URL is probably wrong. These rules apply
to every backend, not only `openai`.

#### Stored verdicts and prompt changes

Every stored verdict is keyed on the pair of original line and proposed text. New rulings from
the episode review page also record the episode and the line start of each card they cover (one
entry per occurrence); an entry has no line start only when the line's card start could not be found.

When a rebuild proposes different wording for a line in an episode whose own review queue still
has a resolved row for that line, `decisions.ruling_for` ships the newest dated ruling that applies
there: the typed `correct` text, the stored `accept` or `force` wording, or the original text after
`reject`. A line-specific entry only breaks an exact tie at the newest date. The differing proposal
is recorded as `verdict_stale_proposal` (all-reasons view) and never ships on that line. If rulings
cannot be ordered (for example undated ties) or lack verbatim approved wording, the original text
stays and the line is queued.

A verdict stored by an older release with no episode applies only when a resolved queue row in that
episode (at that card's `source_start`, when the row records one) names the verdict's `(original, proposal)` pair; an episode-scoped
ruling with no line start covers every occurrence of that line in that episode. Lines in episodes
whose own queue has not resolved that original fall back to the exact `(original, proposed)` lookup.

Applying saved wording still has to pass `fits_card` or have a legal two-card split (`repair.py`
and `review_apply.py`). When neither fits, the original text stays and `repair.py` records
`decision_unfittable` (default view) for a card the model re-proposed, or `verdict_unfittable`
(all-reasons view) for a card repair skipped in `apply_human_text` (`repair.py:1329`).

`REPAIR_KEEP_NAME_PARTS=1` adds a sentence to the repair prompt whenever the glossary lists names,
so the first repair of an already-reviewed episode can produce proposals that differ from the ones
you approved. It does not make a stamped episode repair again: the `.dubtitles.done` stamp holds
version numbers and never the prompt. Only an episode repaired again for another reason sees the
new wording. Set `REPAIR_KEEP_NAME_PARTS=0` to restore the old prompt.

### Punctuation restore

| Var                   | Default                            | Meaning                                    |
| --------------------- | ---------------------------------- | ------------------------------------------ |
| `RESTORE_PUNCTUATION` | `1`                                | Enable the punctuation-restore stage       |
| `RESTORE_MODEL`       | _(falls back to `REPAIR_MODEL`)_   | Model for this stage                       |
| `RESTORE_BACKEND`     | _(falls back to `REPAIR_BACKEND`)_ | Backend for this stage                     |
| `RESTORE_MIN_RUN`     | `2`                                | Minimum run of unpunctuated cues to act on |
| `RESTORE_MAX_TOKENS`  | `2048`                             | Generation cap                             |

### Glossary mining, acquisition and verification

| Var                  | Default                            | Meaning                                                                                                  |
| -------------------- | ---------------------------------- | -------------------------------------------------------------------------------------------------------- |
| `MINE_MIN_COUNT`     | `3`                                | Occurrences before a mined term is kept                                                                  |
| `ACQUIRE`            | `1`                                | Run the acquisition step (`gen_loop.sh`)                                                                 |
| `ACQUIRE_APPLY`      | `True`                             | Apply acquired proper nouns by default; explicit 0, false, no, off, or dry-run enables dry-run mode      |
| `VERIFY`             | `True`                             | Run per-show glossary verify; off skips it and logs VERIFY off. Arc tags keep own switch (admin-only)    |
| `ACQUIRE_MIN_COUNT`  | `3`                                | Occurrences before a candidate is considered                                                             |
| `ACQUIRE_MIN_SHARE`  | `0.80`                             | Share of occurrences that must agree                                                                     |
| `ACQUIRE_MIN_SIM`    | `0.72`                             | Similarity floor for a candidate match                                                                   |
| `ACQUIRE_UNSEEN_SIM` | `0.98`                             | Similarity above which a term counts as already known                                                    |
| `ACQUIRE_GROWTH_MAX` | `2`                                | Cap on glossary growth per pass                                                                          |
| `ACQUIRE_NO_CACHE`   | _(unset)_                          | Bypass the acquire cache on dry runs                                                                     |
| `VERIFY_MODEL`       | `qwen3:8b`                         | Adjudication model for wiki verification                                                                 |
| `VERIFY_BACKEND`     | _(unset)_                          | Backend for verification and acquisition. See [Decision backend](#decision-backend) for what unset means |
| `VERIFY_WORKERS`     | `4`                                | Concurrent wiki lookups                                                                                  |
| `WIKI_HTTP_TIMEOUT`  | `20`                               | Seconds                                                                                                  |
| `WIKI_CACHE_TTL`     | `2592000`                          | 30 days, in seconds                                                                                      |
| `WORDLIST_PATH`      | `/usr/share/dict/american-english` | The real-English-word gate                                                                               |

Verify and acquire build candidates from the cached wiki index. Alongside fuzzy matches on the heard term, they add up to four pages whose multi-word title or redirect alias contains the term as a whole word (`Black` → `Black Cat Pirates`, `Sunday` → `Nico Robin` through `Miss All Sunday`). A page's wiki categories mark it as a character, place, organisation or other: entity pages rank above disambiguation, episode, ship and other non-entity pages, and a page for the name itself ranks first (`Luffy` → `Monkey D. Luffy` before `Luffy, Law`). The wiki cache stores redirect aliases and page types beside the titles; if either lookup fails, or an older cache lacks them, those parts are skipped and logged and candidates rank by title alone until the cache refreshes after `WIKI_CACHE_TTL` (or is cleared).

### Glossary write guards and the review queue

Verify turns a model's pick into one of three outcomes: a name written to the glossary, a flag
for a human, or a record that nobody sees. These variables choose which. The first two guards
were measured on 163 blind-judged writes from a rebuild of the One Pace glossary: unguarded, the
Jev decision backend wrote 87 expansions of which 45% were right; with both guards it wrote 29,
86% right, and sent 58 to the queue.

| Var                               | Default | Meaning                                                                                                                                                                                                                                                                                                                    |
| --------------------------------- | ------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `VERIFY_WRITE_WHOLE_WORD`         | `1`     | An expansion (`Zoro` → `Roronoa Zoro`) is written only when the term is a whole word of the title and has at least two letters. Anything else is flagged `respelling-needs-review`. `0` restores the older substring rule, which wrote `Usop` → `Usopp` and `Burn` → `Coburn`                                              |
| `VERIFY_SKIP_COMMON_WORDS`        | `1`     | A one-word term that `WORDLIST_PATH` spells in lowercase (`castle`, `government`) is flagged `common-word` instead of written. Names the list capitalises (`Hancock`) are not affected. If the list cannot be read, the guard falls back to a 228-word list, logs it once, and the verify report shows `wordlist: missing` |
| `VERIFY_COMMON_WORD_ARC_RESCUE`   | _(off)_ | `1` lifts a common-word block when the title is on an arc page. On the audit set it let 58 of 99 wrong writes back in, because ordinary words sit on arc pages, so it stays off                                                                                                                                            |
| `VERIFY_QUEUE_NO_MATCH`           | `0`     | A term with no wiki candidate is recorded in `verified` and counted (`no_match` in the report) but not flagged. `1` flags each one. On the One Pace rebuild this removed 578 of 687 queue items, none of which carried a decision                                                                                          |
| `VERIFY_QUEUE_BLOCKED_EXPANSIONS` | `1`     | `0` records an expansion a guard blocked, when the title has **more tokens** than the term, without queuing it. A same-length respelling such as `Usop` → `Usopp` is always queued, because it is a spelling fix and not an added name part                                                                                |
| `VERIFY_REFUSE_EXIT`              | _(off)_ | `1` makes a refused `--tag-arcs`, verify or acquire run exit 2 instead of 0. `gen_loop.sh` treats any non-zero exit except 124 as "continuing", so inside the loop it only shows up in the log                                                                                                                             |

Two settings undo each other's work. `VERIFY_ARC_GATE=1` together with
`VERIFY_QUEUE_BLOCKED_EXPANSIONS=0` hides every name that misses an arc page from every human.
Setting `REPAIR_AUTO_DISMISS_WORDS` below 4 hides fixes a human would have accepted.

### Decision backend

With `VERIFY_BACKEND=decision`, verify asks a decision model to pick among the wiki candidates
instead of asking a chat model to write JSON. Each call sends the **show name, the term and the
candidate titles** to the provider; no dialogue leaves the machine. Acquire stays on the local
model unless you set `ACQUIRE_BACKEND=decision`.

| Var                             | Default                                                                                                                                                  | Meaning                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
| ------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `VERIFY_BACKEND`                | _(unset)_                                                                                                                                                | `llamacpp`, `ollama`, `openai` or `decision`. Unset follows `REPAIR_BACKEND` only when that is `llamacpp` or `ollama`; with `REPAIR_BACKEND=openai` the stage **refuses** until you set it                                                                                                                                                                                                                                                                                                                          |
| `ACQUIRE_BACKEND`               | _(unset)_                                                                                                                                                | Backend for acquire's LLM calls. Unset, acquire follows `VERIFY_BACKEND`, except that when that is `decision` it uses the local backend: the decision model scored 47% against the local model's 72% on the blind acquire pairs. `ACQUIRE_BACKEND=decision` opts acquire in                                                                                                                                                                                                                                         |
| `VERIFY_DECISION_PROVIDER`      | _(unset)_                                                                                                                                                | `openrouter`, `commandcode`, `celeris` or `local`; empty derives the provider from the model id. `local` is a self-hosted llama.cpp `/v1/systemone` server and requires both a URL and a model                                                                                                                                                                                                                                                                                                                      |
| `VERIFY_DECISION_MODEL`         | _(unset)_                                                                                                                                                | Decision model. There is no default: choose a model or configure a decision Connection. The model id selects its provider: OpenRouter ids, `typesafe/jev` on CommandCode, or `celeris-1.1-decision` on Celeris (verify uses the rule-explicit wording for Celeris only). With provider `local` any id is accepted (no allow-list) and must match the model the server echoes. Hosted providers may bill per call; no hosted model is chosen by default. Span models are refused: they score one candidate at a time |
| `VERIFY_DECISION_URL`           | _(the provider's endpoint)_                                                                                                                              | Override the endpoint. For hosted providers it must be https on the provider's host. For `local`, https to any host, or plain http only to a loopback or private-network address (RFC 1918 / unique-local IPv6); bad ports are refused                                                                                                                                                                                                                                                                              |
| `VERIFY_DECISION_KEY_ENV`       | `OPENROUTER_JEV_API_KEY` for OpenRouter models, `COMMANDCODE_API_KEY` for CommandCode, `CELERIS_API_KEY` for Celeris, `LOCAL_DECISION_API_KEY` for local | The **name** of the variable that holds the key, never the key. Read at call time, never logged. Optional for `local`                                                                                                                                                                                                                                                                                                                                                                                               |
| `CELERIS_API_KEY`               | _(unset)_                                                                                                                                                | Key variable read by name for Celeris models when the decision stage uses the container environment; never logged                                                                                                                                                                                                                                                                                                                                                                                                   |
| `LOCAL_DECISION_API_KEY`        | _(unset)_                                                                                                                                                | Optional bearer key variable read by name for the local decision provider when set; never logged                                                                                                                                                                                                                                                                                                                                                                                                                    |
| `VERIFY_DECISION_TAU`           | `0.5` (0 to 1)                                                                                                                                           | A pick at or above this confidence is `high` and may be written; below it, it is flagged                                                                                                                                                                                                                                                                                                                                                                                                                            |
| `ACQUIRE_DECISION_TAU`          | `0.8` (0.5 to 1)                                                                                                                                         | The same threshold for acquire's same-entity question                                                                                                                                                                                                                                                                                                                                                                                                                                                               |
| `VERIFY_DECISION_FALLBACK`      | `none`                                                                                                                                                   | `none`: a failed call leaves the term pending for the next sweep. `local`: the local model decides instead                                                                                                                                                                                                                                                                                                                                                                                                          |
| `VERIFY_DECISION_LOCAL_BACKEND` | `REPAIR_BACKEND` if that is `llamacpp` or `ollama`, else `ollama`                                                                                        | The local backend the fallback uses                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| `VERIFY_DECISION_BREAKER`       | `5` (0 to 1000)                                                                                                                                          | After this many failed terms in a row the provider is not called again this run. `0` turns the breaker off                                                                                                                                                                                                                                                                                                                                                                                                          |
| `VERIFY_DECISION_WORKERS`       | `1` (1 to 16)                                                                                                                                            | Concurrent decisions. One keeps a rate limit from multiplying                                                                                                                                                                                                                                                                                                                                                                                                                                                       |
| `VERIFY_DECISION_RETRIES`       | `0` (0 to 5)                                                                                                                                             | Retries after a 429 or 5xx inside one call. The next sweep retries anyway                                                                                                                                                                                                                                                                                                                                                                                                                                           |
| `VERIFY_OPENAI_URL`             | _(unset)_                                                                                                                                                | Chat-completions URL for `VERIFY_BACKEND=openai`                                                                                                                                                                                                                                                                                                                                                                                                                                                                    |
| `VERIFY_OPENAI_KEY_ENV`         | _(unset, no default name)_                                                                                                                               | The name of the variable that holds that key                                                                                                                                                                                                                                                                                                                                                                                                                                                                        |
| `VERIFY_OPENAI_EXTRA_BODY`      | _(unset)_                                                                                                                                                | JSON object merged into the request body                                                                                                                                                                                                                                                                                                                                                                                                                                                                            |

At the end of a run verify prints one line, for example
`decision backend: model=typesafe/jev calls=986 ok=985 failures=1 fallbacks=0 pending=1`.

### Arc tags and wiki scope

The arc stage fetches the wiki pages for each arc (or, for shows with no arc names, a scope you
configure) and stores the titles in the glossary. Names are then tagged with their arcs, which
puts the current arc's names first in the repair prompt, and the titles can gate verify's writes.
See [Glossary file](#glossary-file) for the stored keys.

| Var                 | Default                     | Meaning                                                                                                                                                                                                                                                             |
| ------------------- | --------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `GLOSSARY_ARC_TAGS` | `0` (read by `gen_loop.sh`) | `1` runs `glossary_verify.py --tag-arcs` for each show, between acquire and verify                                                                                                                                                                                  |
| `ARC_TAGS_TIMEOUT`  | `600`                       | Seconds one `--tag-arcs` run may take                                                                                                                                                                                                                               |
| `ARC_MIN_TITLES`    | `10`                        | An arc with fewer wiki titles counts as missing. The smallest real One Piece arc has 38                                                                                                                                                                             |
| `VERIFY_ARC_GATE`   | _(off)_                     | `1` flags a would-be write whose title is on no arc page (`not-in-arc-pages`). It does nothing, and says so once, unless every arc of the show has stored titles with finished redirects. On the audit set it blocked 45 of 119 wrong writes and 8 of 42 right ones |
| `WIKI_HOST_ALLOW`   | _(default allowlist)_       | Extra wiki hosts (fandom.com and bulbapedia.bulbagarden.net always allowed); `*` opts into any public https host (resolved, vetted, pinned)                                                                                                                         |
| `WIKI_ALLOW_HTTP`   | _(unset)_                   | `1` lets `glossary_verify` fetch an `http://` wiki, for tests. `wiki_scope` is always https                                                                                                                                                                         |

Every wiki fetch is https-only. A redirect to another scheme is refused before the request is made.

### Glossary locks

| Var                              | Default | Meaning                                                                                                                                                            |
| -------------------------------- | ------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `GLOSSARY_LOCK_WAIT`             | `5`     | Seconds an unattended stage waits for a busy glossary. After that it logs `glossary busy: <stage> skipped` and exits 0, so the nightly loop never waits on a human |
| `GLOSSARY_LOCK_WAIT_INTERACTIVE` | `600`   | Seconds a human's `--review`, `--revert` or `--prune-no-match` waits for the final write. On a timeout the answers are saved and applied at the next `--review`    |

### Mux

| Var                       | Default              | Meaning                                                                                                                                                                                                                  |
| ------------------------- | -------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `KEEP_LANGS`              | `eng,en,und,`        | Mux mode: audio and subtitle languages kept (Dutch was dropped from the default in 0.4.0)                                                                                                                                |
| `SUB_LANGS`               | `eng,en,und,`        | Subtitle languages considered as a reference                                                                                                                                                                             |
| `MIN_FREE_GB`             | `5`                  | Skip a mux below this free space rather than failing                                                                                                                                                                     |
| `DUR_TOL`                 | `2`                  | Seconds of duration mismatch tolerated                                                                                                                                                                                   |
| `DUB_SUFFIX`              | `.eng.dubtitles.srt` | Sidecar the merge step looks for                                                                                                                                                                                         |
| `DUB_FANSUB_FONT`         | `1`                  | Reuse the fansub dialogue font on the merged `Dubtitles` style when the font is in the safe set, or (mux mode only) an attachment's filename or real family name matches; `0` forces `Trebuchet MS` and the default look |
| `DUB_FANSUB_LOOK`         | `1`                  | When the fansub font is used, carry its bold/italic flags and its `PlayResY`-scaled, clamped font size; outline, shadow, colours and margins stay as the dub defaults. `0` keeps the default look                        |
| `REVIEW_GATE_SHOWS`       | _(empty)_            | Show folder names whose episodes are held back from delivery while repairs wait for review                                                                                                                               |
| `REVIEW_GATE_STALE_DAYS`  | `7`                  | A hold older than this is reported loudly and **stays held**. It buys a log line, never a release                                                                                                                        |
| `MEDIA_UID` / `MEDIA_GID` | `1000` / `100`       | Ownership set on written files                                                                                                                                                                                           |

Mux mode only: the muxed `Dubtitles` track is appended last and flagged default, so the relative order of the other subtitle tracks is unchanged while players pick it up through the default flag. An MP4 or M4V source is removed only after the remuxed MKV verifies and the stamp writes. If the stamp write itself fails, the new MKV is rolled back and the original file is left untouched, so a failed run always leaves something complete on disk. Plex reads `.ass` sidecars and renders styling and positioning on direct-play clients; transcoding clients burn them in.

### Publish gate

Set in the container environment. Settings lists `PUBLISH_GATE` and its thresholds read-only. The merge pass validates them once at the start, and a bad value stops the pass before any stage.

| Var                              | Default  | Meaning                                                                                                           |
| -------------------------------- | -------- | ----------------------------------------------------------------------------------------------------------------- |
| `PUBLISH_GATE`                   | `report` | `off` skips the gate; `report` logs and records findings and delivers anyway; `enforce` refuses a failing episode |
| `PUBLISH_GATE_MIN_COVER`         | `0.9`    | Last cue's end, as a share of the episode's length                                                                |
| `PUBLISH_GATE_MIN_CARDS_PER_MIN` | `6`      | Fewest cards per minute of episode                                                                                |
| `PUBLISH_GATE_MAX_LINE`          | `46`     | Longest single line, in characters                                                                                |
| `PUBLISH_GATE_MAX_CHARS`         | `88`     | Most characters in a card once its lines are joined                                                               |
| `PUBLISH_GATE_MAX_DUR`           | `7.5`    | Longest card, in seconds                                                                                          |
| `PUBLISH_GATE_MIN_PUNCT_ENDED`   | `0.5`    | Share of sentence-final cards that must end on punctuation                                                        |
| `PUBLISH_GATE_MAX_ORPHAN`        | `0.15`   | Largest share of cards that start lowercase right after a sentence ended                                          |
| `PUBLISH_GATE_MIN_NAME_LEN`      | `3`      | Shortest glossary key checked as a known mishearing                                                               |

The gate also fails a subtitle whose first cue starts after 290 seconds, and one with no cues or no dialogue cards. The coverage and cards-per-minute checks count every cue, song cards included; the checks on lines, cards, punctuation, lowercase starts, the first cue and mishearings read dialogue cards only, so song lyrics are left out of them. It checks the assembled subtitle in both output modes. The episode's length is the video's in mux mode and the one recorded when it was transcribed in sidecar mode; with no recorded length the coverage and density checks are skipped and the log says so.

**The thresholds are the SaxxyToo fork's values, measured on their library and not tuned on ours.** In `report` mode a finding is a log line, `publish gate: FAIL` followed by the episode and the reasons, plus the record `<video name>.dubtitles.publish_gate.json`; a `FAIL` line does not stop delivery. In `enforce` mode the `mux` stage record becomes `refused` with a detail that starts `publish-gate:`, the video is not touched, and the merge pass skips the episode (no repair or signs re-run) until the subtitle's bytes, the mode or a threshold change. A missing record means the gate never ran on that episode, not that it passed.

### Review server

| Var                     | Default                | Meaning                                                                                                                                                        |
| ----------------------- | ---------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `REVIEW_PORT`           | `8842`                 | Listen port. Editable in Settings > General; requires container restart                                                                                        |
| `REVIEW_BIND`           | `0.0.0.0`              | Listen address. Editable in Settings > General; requires container restart                                                                                     |
| `FEEDBACK_PROMPT`       | `true`                 | Show the feedback card once per minor release, from 0.6.0. Editable in Settings > General; requires restart                                                    |
| `CONTRIBUTE_URL`        | _(empty)_              | Intake address for the Contribute buttons (https only). Empty: not shown, nothing sent. No public intake yet. Editable in Settings > Connect; requires restart |
| `REVIEW_TOKEN`          | _(retired for web UI)_ | Retired for browser access. On initial startup without an API key file, an existing value is imported once into `/config/apikey` and then retired              |
| `REVIEW_AUTH`           | _(unset)_              | Set to `off` to disable authentication entirely (see Authentication)                                                                                           |
| `REVIEW_MAX_CONCURRENT` | `16`                   | Concurrent request cap                                                                                                                                         |
| `REVIEW_STEMS_TTL`      | `30`                   | Seconds an episode listing is cached                                                                                                                           |
| `REVIEW_RESTART`        | `15`                   | Seconds before restarting the server after an exit                                                                                                             |

### Ordering and watch queue

| Var                                        | Default                     | Meaning                                                                                                                                                                                                                   |
| ------------------------------------------ | --------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `LIBRARY_SWEEP`                            | `True`                      | When True (default), loops sweep the whole library. When False, generator processes only queued requests and merge pass covers shows with requests pending, running, or finished in the last 7 days (Settings > Schedule) |
| `SEASON_START`                             | `0`                         | Global watch-order start season                                                                                                                                                                                           |
| `SEASON_PRIORITY_FILE`                     | _(unset)_                   | Per-show start seasons                                                                                                                                                                                                    |
| `WATCH_QUEUE_WINDOW_DAYS`                  | _(unset: step skipped)_     | Days of watch history to consider                                                                                                                                                                                         |
| `WATCH_QUEUE_PIN`                          | _(unset)_                   | Always queue this show first, watched or not                                                                                                                                                                              |
| `WATCHSTATE_URL` / `WATCHSTATE_API_KEY`    | _(empty)_                   | WatchState source                                                                                                                                                                                                         |
| `PLEX_URL` / `PLEX_TOKEN` / `PLEX_SECTION` | _(empty)_ / _(empty)_ / `7` | Plex refresh and watch source                                                                                                                                                                                             |
| `PLEX_PATH`                                | _(empty)_                   | Path prefix Plex sees, if it differs                                                                                                                                                                                      |

**How a watched show finds its folder:** by the show's TVDB id first — WatchState's
`parent.guid_tvdb`, or the `tvdb://` Guid on the Plex show — against the `{tvdb-N}` in the
folder name. Without an id it falls back to the title: exact, then with the `(YYYY)` kept,
then with it stripped, then case/punctuation-insensitive. A title two folders share (e.g.
`JoJo's Bizarre Adventure` for both the 1993 and 2012 series) is reported as unmatched, never
guessed — so name your folders `Title (YYYY) {tvdb-N}` and the id settles it.

### Loop cadence

| Var                                        | Default                | Meaning                                                                                                                                                  |
| ------------------------------------------ | ---------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `MERGE_INTERVAL`                           | `600`                  | Seconds between merge passes                                                                                                                             |
| `MERGE_WINDOW`                             | _(empty, always)_      | Hours a merge sweep may run, `HH:MM-HH:MM`. May cross midnight. The end is exclusive. Set it when the repair backend is only up part of the day          |
| `STOP_FLAG`                                | `/tmp/dubtitlerr.stop` | File the entrypoint creates on SIGTERM or SIGINT. While it exists, loops stop starting work. Deleted at startup. Unset (manual runs), nothing ever stops |
| `RESCAN_INTERVAL`                          | `21600`                | Idle seconds after a full generate sweep                                                                                                                 |
| `ACQUIRE_TIMEOUT`                          | `1800`                 | Seconds                                                                                                                                                  |
| `VERIFY_TIMEOUT`                           | `1200`                 | Seconds                                                                                                                                                  |
| `LLM_TIMEOUT_CONNECT` / `LLM_TIMEOUT_READ` | `10` / `120`           | Seconds                                                                                                                                                  |

---

## Settings pages

Every environment variable the pipeline reads has a row under **Settings** in the web UI, in nine categories: General, Library, Transcription, Glossary, Repair, Connections, Output, Schedule and Connect. `#/settings` shows one card per category. `#/settings/<category>` shows the rows of that category.

The first-wave rows are editable. Every other row shows its value and why it cannot be changed here: "Set in the container environment" for the values the container fixes, "Set through a Connection", "Retired: no longer read", or "edit in a later release". For a signed-in user who is not an admin, the rows that would be editable are read-only and say "Only an admin can change settings". **Show Advanced** in the toolbar reveals the rows that rarely change. The bootstrap values always list, under General.

Where a value comes from, in order: what you saved in the UI (**Set here**), else the container's environment (**From the container**), else the built-in default (**Default**). A saved value that hides an environment value reads "Overrides the container value". Resetting a row removes your saved value, so the container value or the default applies again.

Saved values live in `$CONFIG_DIR/settings.json` (values, Connections and stage choices) and `$CONFIG_DIR/secrets.json` (the secrets, mode 0600). Each save keeps one `.prev` copy of each file and writes one log line that names the keys and never a secret value.

| A row says       | The change applies                                                                                                                                                                                                                                                                        |
| ---------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| nothing special  | at the next show, sweep or merge pass, never in the middle of an episode                                                                                                                                                                                                                  |
| Restart required | after the builder restarts. The rows you can change that need one are the web port and address, the merge interval and window, the webhook token and path mappings. The read-only rows carry the same badge, for example the sign-in values, the container paths and the tool thresholds. |

After a save that changed a restart-only row the page offers **Restart Now** and **Restart Later**. Restart Now asks the builder to finish the episode in flight and stop. Restart Later leaves a "Restart pending" banner until the next start. The banner appears whenever a saved restart-only value is not running yet. The container comes back only with a restart policy of `unless-stopped` or `always`, and the supplied `compose.yaml` sets `unless-stopped`.

**Connections** are named LLM servers: a kind (llama.cpp, Ollama, OpenAI-compatible or local decision), a URL, a model, a second model for repair, an extra request body and connect and read timeouts. Each stage (repair, restore, verify, decision, acquire) picks one. A stage with no Connection keeps the container's own settings. Only an admin can save them or run Test.

Rules a saved Connection obeys:

- The URL must not carry a query or a fragment. Tokens belong in a secret field.
- Addresses in 169.254.0.0/16 and fe80::/10 are refused, and so are the cloud metadata addresses 100.100.100.200 and fd00:ec2::254. Loopback and LAN addresses are fine.
- An API key is write-only. You can set it or clear it, and nothing ever shows it again. It is 8 to 512 characters on one line. Only an OpenAI-compatible Connection holds one, and it is only sent over https, or to a loopback host.
- The extra request body is write-only too. The page shows Set or Not set and a Replace body field. Only an OpenAI-compatible Connection carries one.
- Changing a URL or a kind clears the stored key unless you enter the key in the same save.
- The decision stage accepts only https URLs on the hosts the decision client calls: openrouter.ai, api.commandcode.ai, inference.celeris.ai, or loopback. A `local` decision Connection accepts https to any host, or plain http only to a loopback or private-network address (RFC 1918 / unique-local IPv6).
- **Test** asks the server to probe a saved Connection with its own timeouts.

Secrets (the Plex token, the WatchState key, the webhook token and Connection keys) are entered only by a signed-in admin. Until login is enabled the page shows "available after login is enabled" and a plain set or not set.

The first start after the upgrade imports the keys an existing `runtime.env` carried: `REPAIR_MODEL`, `VERIFY_BACKEND`, `VERIFY_DECISION_MODEL`, `REQUIRE_ENG` and `ACQUIRE_APPLY`. A `REPAIR_PROFILE` choice becomes the repair stage. The old `RUNTIME_VERIFY_BACKENDS` and `RUNTIME_DECISION_MODELS` opt-in filter still applies to what is imported. The file is renamed `runtime.env.migrated`, or an empty one is written so the import runs once. Under its own `profiles.migrated` marker, each `REPAIR_PROFILES` entry becomes a Connection. `REPAIR_PROFILES`, `RUNTIME_VERIFY_BACKENDS` and `RUNTIME_DECISION_MODELS` are retired: nothing reads them after that, and General lists them while they are still set.

---

## Glossary file

`$GLOSSARY_DIR/<Show folder name>.json`. Keys not listed here are ignored on load. The wiki-verifier is reusable on its own: it makes any mined or community-submitted glossary as accurate as a hand-curated one.

```json
{
  "show": "One Piece",
  "wiki": "https://onepiece.fandom.com/api.php",
  "initial_prompt": "This is One Piece. Spell names correctly: Luffy, Zoro, ...",
  "unanchored_repair": false,
  "names": ["Luffy", "Zoro", "Spandam"],
  "phrases": ["Enies Lobby", "Water 7"],
  "hard_fixes": { "ruffy": "Luffy", "spondum": "Spandam" },
  "verified": ["Luffy", "Zoro"],
  "flagged": { "Raftel": { "reason": "respelling-needs-review", "canonical": "Ratel" } }
}
```

| Key                  | Type   | Meaning                                                                                                                                                                   |
| -------------------- | ------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `show`               | string | Display name, used in prompts                                                                                                                                             |
| `wiki`               | string | MediaWiki API URL override (editable on the Glossary page with admin Test verification; empty auto-detects)                                                               |
| `initial_prompt`     | string | Passed to Whisper. **Measured to make no difference** to output; kept for compatibility                                                                                   |
| `unanchored_repair`  | bool   | `true` when your copies of this show carry no English subtitles for the Japanese audio                                                                                    |
| `names`              | list   | Proper nouns                                                                                                                                                              |
| `exact_only`         | list   | Names that are recognised when spelled exactly but are never a fuzzy or phonetic correction target                                                                        |
| `phrases`            | list   | Multi-word terms                                                                                                                                                          |
| `hard_fixes`         | object | Exact replacements. A key containing a space is matched as a phrase, otherwise as a token. Keys are lowercased on load                                                    |
| `verified`           | list   | Verifier bookkeeping                                                                                                                                                      |
| `flagged`            | object | Terms a human still has to decide, or that the verifier could not confirm. Each value is a reason string or an object `{"reason", "canonical", ...}`. See the table below |
| `deleted_names`      | list   | Names you deleted on the Glossary page. The miner does not add them again                                                                                                 |
| `known`              | list   | Terms a human marked correct as they stand                                                                                                                                |
| `acquired`           | object | Provenance of each name acquisition or a human review wrote                                                                                                               |
| `arc_titles`         | object | Arc name (or `scope:<rung>:<season>`) to the wiki titles stored for it. Written by `--tag-arcs`                                                                           |
| `arc_coverage`       | object | Per arc: how many titles, whether redirects finished, whether it is waived or stale. The gate trusts this                                                                 |
| `arc_titles_missing` | list   | Arcs whose fetch came back empty, partial or under `ARC_MIN_TITLES`. While it is non-empty the arc gate does nothing                                                      |
| `arc_tags`           | object | Lower-cased name to the arcs it belongs to                                                                                                                                |
| `arc_aliases`        | object | `{"Water Seven": "Water 7"}`: the wiki page to fetch for a season whose arc has another name. You write it                                                                |
| `arc_waived`         | list   | Seasons you accept as covered with no wiki titles, such as seasons that are not arcs. You write it                                                                        |
| `wiki_scope`         | object | Scope for a show with no arc names. See [Wiki scope](#wiki-scope)                                                                                                         |

**Flag reasons.** What a human sees in `glossary_acquire.py --review`:

| Reason                      | What it asks                                                                                                    | `y` does                            |
| --------------------------- | --------------------------------------------------------------------------------------------------------------- | ----------------------------------- |
| `respelling-needs-review`   | The model picked a different spelling, or a same-length expansion the whole-word guard refused                  | Writes the fix                      |
| `common-word`               | An ordinary one-word term the model wants to expand                                                             | Writes the expansion to `phrases`   |
| `not-in-arc-pages`          | The title is on no arc page (only with `VERIFY_ARC_GATE=1`)                                                     | Writes the expansion to `phrases`   |
| `expansion-guarded`         | An expansion a guard blocked, shown only when `VERIFY_QUEUE_BLOCKED_EXPANSIONS=1` and the title has more tokens | Writes the expansion to `phrases`   |
| `low-confidence`            | The model had a candidate and was not sure                                                                      | Accepts the candidate               |
| `possessive_floor_crossing` | A possessive form that crossed the mining floor                                                                 | Keeps both forms                    |
| `no-match`                  | No candidate. Not queued unless `VERIFY_QUEUE_NO_MATCH=1`                                                       | Marks the term correct as it stands |

`--review` lists decisions first, in that order, and collapses the no-match terms into one line;
`--review --all` lists them too, and `--review --prune-no-match` removes the stored ones.
An answer is applied only to the proposal the human saw: if the term was flagged again with a
different canonical before the answer could be written, the answer is skipped and logged.

### Wiki scope

A show whose seasons carry no arc names (Naruto, Pokémon, a one-season show) gets its spelling
universe from a `wiki_scope` block in its glossary. `--tag-arcs` resolves one scope per library
season, or one for the whole show, and stores only **complete** results: a failed request, a
partial listing or an unparseable table stores nothing. The library files need an `SxxExx` tag in
their names for the season and episode scopes.

| Rung          | Reads                                                                                                                                       | Use for                                           |
| ------------- | ------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------- |
| `arc_index`   | An index page with one table per part (arc, chapters, episodes). Library episodes are mapped to the table's numbering with `season_offsets` | Naruto, Naruto Shippuden                          |
| `season_page` | One wiki page per season, with episode codes and episode titles dropped                                                                     | Pokémon (`S01` to `S25` on Bulbapedia)            |
| `whole_wiki`  | Every page of the wiki, with chapter, volume and episode pages dropped                                                                      | One-season shows (Marriagetoxin, Chainsmoker Cat) |

```json
{
  "wiki_scope": {
    "rung": "arc_index",
    "wiki": "https://naruto.fandom.com/api.php",
    "index_page": "Plot of Naruto",
    "part": "Part II",
    "season_offsets": { "2": 32, "3": 53 }
  }
}
```

A whole-wiki scope tags no names and is left out of the arc gate's universe, because it contains
every page verify could propose. Do not rely on a wiki's `Category:Characters`: Chainsmoker Cat's
has one member of 33. The full key list is in the docstring of `wiki_scope.py`.

`glossary_verify.py` can be run by hand:

```sh
python3 glossary_verify.py "/config/glossaries/<Show>.json" [--wiki URL] [--force]
```

`glossary_audit.py` checks a glossary for junk names. It reports by default. It is not in the image, so run it from a source checkout (Python 3.11 or newer), with `WIKI_CACHE_DIR` pointing at a copy of the wiki cache:

```sh
python3 glossary_audit.py [--fix] [--titles FILE] "<Show>.json"
```

It flags a name in `names` for one of two reasons, and says which: verify gave it a junk flag (`english-word`, `sentence-initial-only`, `common-word`, `below-floor` or `no-match`), or it is a capitalised ordinary word with no exact wiki page. A name with an exact wiki page is never reported. A name that appears as a whole word in a wiki title is also kept when `no-match` is its only junk reason and it is not an ordinary word. A lowercase entry is never reported as an ordinary word. `--fix` removes the reported names under the glossary lock, writes the file atomically and keeps numbered backups beside it (`.bak`, `.bak.1`, ...). It exits 1 if the glossary is busy. The audit never fetches the wiki: it reads the cached titles in `WIKI_CACHE_DIR` (or the JSON list in `--titles`), and with none it removes nothing and lists the names as `unevaluated`. No stage runs it. The exit code is 2 when a glossary or the titles file could not be read. Otherwise, without `--fix` it is 1 when it found junk or left names `unevaluated`, and 0 when it found neither. With `--fix` it is 1 only when junk was found and nothing was removed, so `--fix` with no cached titles exits 0 even though the flagged names are still in the file: read the `unevaluated` list in its output.

---

## Subtitle publisher

`tools/export_subtitles.py` (run by `tools/publish_subtitles.sh`) takes each episode's source
from its `.dubtitles.done` stamp, not from the publisher's own `OUTPUT_MODE`:

- `mode: mux` publishes the merged `.ass` extracted from the video's own `Dubtitles` track
  plus a dialogue `.srt` derived from that track's spoken lines.
- `mode: sidecar` publishes the delivered sidecar the stamp owns (recorded name, size and
  mtime). A delivered `.ass` also gets a dialogue `.srt` derived from it; a delivered `.srt` is
  published as the `.srt` alone with `files.ass` null. A missing, replaced or foreign sidecar
  publishes nothing and never falls back to an older embedded track.

A stamp is eligible when it describes the current video, records a delivery mode, and is
current in both build tiers. A stamp behind **only** the text tier is still eligible when a
human verdict changed one of that episode's lines and the delivered file actually carries
that change: the verdict's recorded time is no later than the stamp's video `mtime` (or
`sidecar_mtime` for sidecar deliveries), or the human wording is on the delivered sidecar
event whose time range overlaps the card the verdict names. Another sidecar line carrying
the same wording does not qualify. A verdict scoped to another episode neither qualifies nor
marks this episode `partially_reviewed`; legacy verdicts with no `episode` field keep their
show-wide text match. A rejection keeps the original text and does not qualify;
a stamp behind the transcribe tier, a changed video, an absent stamp, or an episode with a `.dubtitles.fail`
marker is skipped. A stamp carrying any `origin` field (for example `origin: "shared"` for a subtitle
downloaded from the public repo) is skipped too and never exported as this install's own work.
At export time a stamp that is
missing, unreadable or records an unknown mode also fails closed instead of extracting the
embedded track; a sidecar is opened without following symlinks and its open file must still
match the stamp's recorded size and mtime.
Manifest entries whose published files still exist are retained even when the episode is
skipped now. The `source` fingerprint includes the delivered sidecar's recorded identity so
a correction republishes.

The `.srt` is never rebuilt from `.dubtitles.conf.json`, which holds the text from before repair
and review. Its cues are in time order, and a track with no dialogue publishes nothing.

**A published file is replaced only by a complete track.** Any error ffmpeg reports while
extracting counts as a failure. The new track's dialogue has to cover at least half of every
published cue's duration, apart from lines a reviewer removed. A track with a transcribed line
after its last dialogue line, or an unreadable `conf.json`, is also refused. In each case the
episode is reported and the published files are kept.

**Contributed files and takedowns.** A file the submission job published
(`origin: "contributed"`) is replaced only by an export with more human-checked, corrected or removed
lines, and an episode on the subtitle repository's `blocklist.json` is not published again. Each
skipped episode is reported with its reason.

**A host that also runs the [submission job](https://github.com/XenaRathon/DubTitlerr/blob/main/docs/submission-job.md)**
must pass `tools/publish_subtitles.sh --state-dir DIR`, the job's state directory, so the two take
turns on the job's lock. For the publish unit, set `SUBMISSION_STATE_DIR` in
`/etc/default/dubtitlerr-publish` (default empty: no lock).

**Repairing files already published.** `tools/derive_published_srt.py --repo <checkout>` rebuilds
each published `.srt` from the published `.ass.xz` and updates the manifest hashes. It only
reports unless you add `--apply`; run it while the publisher is not running. An episode is left
as it is, and listed with the reason, when it does not publish both an `.ass` and an `.srt`, the
rebuild would lose a cue, the `.ass` has no dialogue or cannot be parsed, the `.srt` has no
readable cues, the files do not match the manifest, it is reviewed or has a checked-lines record,
or processing it raises an error.

Sung lines that the `.ass` leaves out make a rebuild lose cues. `--drop-uncovered <file>` allows
that for the episodes the file lists, one `<show>/<season>/<episode title>` per line as the tool
prints them. Only a cue that is at least half inside a song event of the `.ass` and does not end
after its last dialogue line may go, and each dropped cue is printed. If an episode has any other
uncovered cue, it is left as it is and those cues are named. `--approved-cues <file>` also excuses
single cues: one per line, the episode, the start in milliseconds and the text, separated by tabs.
It needs `--drop-uncovered`, and every episode it names must be on that list.

### Checked-lines records and review status

Each exported episode has a record beside its subtitles, `<episode>.review.json`, and its
manifest entry points to it: `"review": {"path": "subtitles/<show>/<season>/<episode>.review.json",
"sha256": "..."}`. The path is the file's name in the repository, as written: percent-encode each part to put it in a link,
since a name may hold `#` or `?`. The record lists the spoken lines (the merged `.ass` dialogue, or the `.srt`
when that is all there is; signs and songs are left out) with an ID, timing, a text hash and a
`checked` flag, and it is written before the manifest entry that names it.

`status` comes from the record: `reviewed` only with a declaration and every line checked,
`partially_reviewed` with any checked line, `unreviewed` otherwise. A scheduled export checks a
line when the published text is what a human verdict says it should read (the corrected,
forced or accepted wording, or the original for a rejection). A verdict that is not in the
published text, names only a queued line, or removes a line checks nothing. A verdict recorded
after publishing checks its line on the next run, without re-extracting the subtitle.

Only the verdict in force on a line counts, here and when deciding whether an older-text episode
is published: a ruling made on that card comes first, then one scoped to the episode, then a
legacy verdict with no episode. Within one of those the newest wins, and a tie at the newest date
decides nothing. Undated verdicts decide nothing either, except legacy ones whose wording agrees.

A status is never lowered. The published files and entry are kept, and the run prints
`export: <episode>: keeping the published files: <reason>`, when a new export would:

- lose or change a checked line, or drop a declaration;
- differ at all from an entry that is `reviewed`;
- replace a `partially_reviewed` entry with output that has no checked line;
- replace an entry whose record is missing or does not match its recorded hash.

An entry published before records existed has no `review` pointer and stays valid; it gets a
record the next time it is exported, unless it is `reviewed`, which stays without one. An episode whose name the record format cannot express
(for example one containing an invisible or private-use character such as an emoji
variation selector) is published without a pointer. A manifest that exists
but cannot be parsed stops that show, so nothing it protected is overwritten.

The publisher never lists or publishes a folder whose name starts with a dot and has no
`{tvdb-<digits>}` tag, such as a recycle bin, whether it is at the top of the library or inside a
show. This holds for the scheduled run and the backfill, even when `SHOWS` names the folder.

### One-time backfill

The backfill is only for a show with nothing published. A show with any manifest entry or any
file under `subtitles/<show>` is left alone, whatever its status. A real run of the script needs
`SHOWS` to name the show or shows, and refuses when it cannot fetch the remote. Start with one
show. A show name with no folder in the library is refused.

`tools/publish_subtitles.sh --backfill` with `PUBLISH_APPLY` unset (or, directly,
`tools/export_subtitles.py --backfill-list` with `--show`, `--media-root`, `--out` and
`--manifest`, all required) lists every unstamped episode that carries our own
sidecar (`<stem><OUTPUT_SUFFIX>.ass`/`.srt`) or an embedded subtitle track titled
`Dubtitles`: one `show | episode | why | status | files` row per candidate. The list runs the
real export into a throwaway directory, so `files` names what a real run would push, and an
episode the export would refuse is `skipped` with the reason. It changes nothing in the library
or the repository and needs no network or credential. The script reads what is published from
git (the newer of the checkout's `HEAD` and its last fetched remote branch, which it does not
fetch) and prints that commit. A real run (`--backfill`, or `tools/publish_subtitles.sh --backfill` with
`PUBLISH_APPLY=1`) exports and pushes only what is provably a finished DubTitlerr delivery:
an embedded `Dubtitles` track in the video counts by itself unless the episode has a
`.dubtitles.fail` or pending-delivery marker; a sidecar requires no `.dubtitles.fail` marker,
no pending-delivery marker for the current video, no failed or refused stage, a finished
`mux: ok` stage record that is not older than the sidecar (a newer sidecar is a queued
rebuild), and no pending unresolved queue entries. Anything else, including a
`.dubtitles.fail` marker on any episode, is skipped and listed with its reason (status
`skipped`). Every entry published this way is marked
`partially_reviewed` or `unreviewed`, never `reviewed`, and its new record starts with no line
checked. The backfill never replaces an entry that is `reviewed` or `partially_reviewed`, has a
checked line, or has a record that cannot be verified: the list shows it as `skipped` with the
reason. Other existing manifest entries whose files exist are retained. Subtitles downloaded from elsewhere (shared `origin` stamps) and
episodes with a `.dubtitles.done` record stay skipped; an embedded subtitle track whose
title cannot show it is ours is skipped and listed with status `skipped`. The scheduled
publish unit invokes `tools/publish_subtitles.sh` with no `--backfill` argument, so it never
runs the backfill.

## Decision store

`$DECISIONS_DIR/<Show folder name>.json`. One store per show, intended to be committed to
git.

Each entry is matched on the **normalised text pair**; entries saved from the episode review page
also carry `episode` and the line start of each card the ruling covered (one entry per occurrence,
written with `line_start`; only when no card start is found is `line_start` omitted). A Shared lines
verdict likewise writes one entry per episode and occurrence it lists. `record` replaces an
existing entry only when the pair, episode and `line_start` all match (within 0.001 s), so one
`(orig, proposed)` pair can have several entries. Among the rulings that apply to a line in an
episode, `ruling_for` picks the newest `at` (a single line-specific entry breaks an exact tie, and
unresolved ties or missing approved text keep the original and queue); `lookup` for an exact pair
also picks the newest `at` (later file entry on a tie):

```json
{
  "orig": "dothamingo's coming",
  "proposed": "doflamingo's coming",
  "verdict": "correct",
  "text": "Doflamingo's coming.",
  "run": "review",
  "at": 1756600000.0
}
```

**Verdicts:** `accept`, `reject`, `correct`, `force`, `remove`.

Writes through the review server's decision routes (`/api/decide`, `/api/shared`, `/api/lines`, `/api/declare`, `/api/restore`, `/api/discard`), Apply record saves and `unresolved.py --review` load the store strictly: an absent file starts empty, but a file that exists and cannot be read or parsed refuses the save with an error and is left byte-for-byte unchanged. Readers keep the tolerant `load()` and log the damaged store to stderr. Each successful save fsyncs the new bytes and keeps the previous file as `<Show folder name>.json.prev` beside it, and writers hold the per-show lock around the load-modify-save.

`force` admits a repair the mechanical gate refused. It overrides the judgement checks, and a
human's `correct` or `force` wording may also exceed the reading-speed limit (`MAX_CPS`): a
correction has to say what the audio says, so it is not shortened or refused for reading speed.
The line length, line count and card character limits still apply; a wording over them is split
across two cards when the card's timing allows, and otherwise the original stays and the refusal
is recorded. Card timing is immutable. Machine proposals and `accept` satisfy the full card
profile, reading speed included, with one exception: a card already over the limit takes a change
that only corrects a glossary name.

`remove` (Remove line, new in 0.5.0) is not keyed on the text pair. It is stored under a separate `removals` list in the same file, for one episode and one line occurrence (the same normalised text with a start within 0.25 s), with an optional `reason` (`lyrics`, `unintelligible` or `not_speech`) and `note`. The same text in another episode or at another time keeps its card. A removal that no longer matches exactly one card deletes nothing and reopens the line for review, unless another verdict already settles that text.

The per-episode review queue (`<stem>.dubtitles.unresolved.jsonl`) is read line by line as bytes, so a tail cut inside a multi-byte character skips only that line instead of failing readers for the whole library. `record`, `resolve`, `reopen` and `resolve_many` take one cross-process lock file (`<stem>.dubtitles.unresolved.jsonl.lock`) beside the queue, so a pipeline append during a page save is kept rather than replaced.

Restoring a removed line is named by the removal's stable id (a hash of its episode tail, normalised text pair and line start, never a list position) via `POST /api/restore`. It removes that one entry from `removals` and records a pending restore in a separate `restores` list in the same store; it adds nothing to `decisions`. The next Apply (`review_apply.apply_episode`) counts the restored line as changed, writes it back, and clears the pending restore only after the successful write, so a restore survives a server restart and a failed Apply. Episodes whose only stored activity is a removal or a pending restore are listed by `/api/episodes` with unchanged `pending`/`admitted`/`refused` counts.

The review page's **Show all lines** view and **Declare fully reviewed** add these keys to the same file:

- `card_rulings`: corrections made under **Show all lines**, keyed by episode, card timing and text. Each changes that card only, and show-wide lookups never read them. For its own card, a ruling here comes before any other verdict, including when the exporter decides whether the published line counts as checked. A removal made there goes to `removals` and matches its exact card window.
- `review_applies`: what the last Apply of each episode covered. Declaring compares the current saved changes with it, so it still works after mux mode deletes the `.srt`.
- `review_records`: the checked lines and declaration per episode, under `<show>/<season>/<episode>`, in the [review record format](https://github.com/XenaRathon/DubTitlerr/blob/main/docs/review-record-format.md). The per-install secret is `review_install_secret`, beside the decisions directory and never inside it.
- `review_notices`: why a declaration was dropped.

**Normalisation for matching:** case and runs of whitespace are folded; the curly apostrophe
`'` is folded to `'`. **Punctuation is otherwise kept** — it is part of a line's identity.

---

## Review server routes

The review server is started by `container_run.sh` and listens on `REVIEW_BIND` and `REVIEW_PORT` (default `0.0.0.0:8842`).
Access is controlled by `ROUTE_ROLES`. Every route requires a specific role: `public`, `user`, or `admin`. Unlisted routes fail closed and require `admin`.

| Method | Path                      | Role      | Purpose                                                                                                      |
| ------ | ------------------------- | --------- | ------------------------------------------------------------------------------------------------------------ |
| GET    | `/healthz`                | `public`  | Health probe: 200 `{"ok": true}`, or 503 with `reasons`. See [Health and run status](#health-and-run-status) |
| GET    | `/api/feedback`           | `admin`   | Whether to show the feedback card, and its GitHub issue link                                                 |
| POST   | `/api/feedback`           | `admin`   | Dismiss the feedback card: `later` or `never`                                                                |
| GET    | `/api/auth-mode`          | `public`  | Return setup_required and accounts_ok status                                                                 |
| POST   | `/api/login`              | `public`  | Authenticate with username and password; sets session cookie                                                 |
| POST   | `/api/setup`              | `public`  | Create initial administrator account (409 if already set up)                                                 |
| GET    | `/review`, `/review/*`    | `public`  | Single-page application assets and review workspace                                                          |
| POST   | `/api/webhook/sonarr`     | `public`* | Sonarr webhook receiver (*requires `WEBHOOK_TOKEN` header or query)                                          |
| POST   | `/api/webhook/radarr`     | `public`* | Radarr webhook receiver (*requires `WEBHOOK_TOKEN` header or query)                                          |
| POST   | `/api/webhook/scryer`     | `public`* | Scryer webhook receiver (*requires `WEBHOOK_TOKEN` via `?token=`, because its plugin cannot send headers)    |
| GET    | `/`, `/index.html`        | `user`    | Classic review page; `?stem=<episode>` filters to one episode                                                |
| GET    | `/shared`                 | `user`    | Lines appearing in two or more episodes                                                                      |
| GET    | `/api/audio`              | `user`    | Audio dialogue clip playback for cue review                                                                  |
| GET    | `/api/episodes`           | `user`    | List episodes with something to review; `?all=1` adds episodes with nothing to review                        |
| GET    | `/api/shows`              | `user`    | List library shows                                                                                           |
| GET    | `/api/episode`            | `user`    | One episode's queue in decision order                                                                        |
| POST   | `/api/decide`             | `user`    | Record human verdicts on episode cues                                                                        |
| GET    | `/api/shared`             | `user`    | Repair pairs occurring across multiple episodes                                                              |
| POST   | `/api/shared`             | `user`    | Record verdicts on shared lines                                                                              |
| POST   | `/api/restore`            | `user`    | Restore one removed line by its stable id; the next apply brings it back                                     |
| POST   | `/api/lines`              | `user`    | Accept, correct or remove spoken lines that are not in the queue                                             |
| POST   | `/api/discard`            | `user`    | Drop one stale saved change by its id                                                                        |
| POST   | `/api/declare`            | `user`    | Declare an episode fully reviewed                                                                            |
| POST   | `/api/redeliver`          | `user`    | Make a deleted delivered sidecar again                                                                       |
| POST   | `/api/apply`              | `user`    | Rewrite subtitle, drop done stamp for re-mux and queue its rebuild                                           |
| GET    | `/api/requests`           | `user`    | List queued and recent run requests                                                                          |
| GET    | `/api/schedule`           | `user`    | Read schedule window configuration                                                                           |
| GET    | `/api/settings`           | `user`    | Read effective settings values                                                                               |
| GET    | `/api/settings/schema`    | `user`    | Read settings registry schema metadata                                                                       |
| GET    | `/api/status`             | `user`    | Read builder status, active sweeps, and heartbeat                                                            |
| GET    | `/api/runs/current`       | `user`    | What the generate and merge loops are doing now                                                              |
| GET    | `/api/glossary`           | `user`    | List glossary shows or read one show glossary                                                                |
| POST   | `/api/glossary`           | `user`*   | Add, update, delete, flag or restore glossary terms (*editing `wiki` requires `admin`)                       |
| GET    | `/api/me`                 | `user`    | Return authenticated username and role                                                                       |
| PUT    | `/api/me/password`        | `user`    | Self-service password change for currently signed-in user                                                    |
| POST   | `/api/logout`             | `user`    | End session and revoke session token                                                                         |
| POST   | `/api/glossary/wiki-test` | `admin`   | Probe MediaWiki siteinfo for a wiki URL override                                                             |
| GET    | `/api/contribute`         | `admin`   | Whether the Contribute buttons are on (`CONTRIBUTE_URL` set)                                                 |
| POST   | `/api/contribute/preview` | `admin`   | What would be sent for one episode, glossary or flag                                                         |
| POST   | `/api/contribute/send`    | `admin`   | Send a previewed submission; needs the statement confirmed                                                   |
| POST   | `/api/requests`           | `admin`   | Enqueue a new run request                                                                                    |
| DELETE | `/api/requests/*`         | `admin`   | Remove a pending run request                                                                                 |
| PUT    | `/api/schedule`           | `admin`   | Update schedule window settings                                                                              |
| PUT    | `/api/settings`           | `admin`   | Save setting values, connections, and stage assignments                                                      |
| POST   | `/api/settings/reset`     | `admin`   | Reset settings to environment or built-in defaults                                                           |
| POST   | `/api/settings/test`      | `admin`   | Test an LLM connection endpoint                                                                              |
| POST   | `/api/system/restart`     | `admin`   | Trigger a soft stop and restart of the builder container                                                     |
| GET    | `/api/apikey`             | `admin`   | Retrieve current administrator API key                                                                       |
| POST   | `/api/apikey/reset`       | `admin`   | Rotate administrator API key                                                                                 |
| GET    | `/api/users`              | `admin`   | List user accounts and roles                                                                                 |
| POST   | `/api/users`              | `admin`   | Create a new user account                                                                                    |
| PUT    | `/api/users/*`            | `admin`   | Update a user's role or password                                                                             |
| DELETE | `/api/users/*`            | `admin`   | Delete a user account                                                                                        |

**Webhooks:** the three webhook routes accept `POST` only. Sonarr's `Download` and `Upgrade` and Radarr's `Download` events enqueue a request; so do Scryer's `import_complete` (Download, or Upgrade when `import.upgrade` is true) and `upgrade` events. A `Test` (Sonarr, Radarr) or `test` / `is_test: true` (Scryer) event returns `200` with `webhook works, nothing enqueued`. Unusable payloads on any of the three routes return `200 ignored` with reason `unusable payload`, failed queue writes return `500` with `queue unavailable`, and deeply nested JSON returns `400`; the guard and queue-failure log lines name only the source and exception class name.

### Health and run status

`/healthz` reads the heartbeat file (`HEARTBEAT_PATH`, default `/config/heartbeat.json`) that `gen_loop.sh` writes: `last_sweep_start`, `last_sweep_end`, `alive_at`, `roots_readable` and `order_file_present`. A pass counts even when `LIBRARY_SWEEP` is off. It answers 503 when there is no heartbeat yet, when `roots_readable` or `order_file_present` is false, or when `max(last_sweep_end, alive_at)` is older than three times `RESCAN_INTERVAL` (18 hours by default). `alive_at` moves at every stage, every episode, and while the loop waits for its schedule window, so a long first sweep or a closed window is healthy. The response never contains a filesystem path.

#### Run status

`GET /api/runs/current` (role `user`) returns one row per loop, `generate` and `merge`, read from `run-status-gen.json` and `run-status-merge.json` in the heartbeat file's directory. A running row has the show (generate only), episode, stage and times. Generate stages are `mine`, `acquire`, `verify` and `generate`; merge stages are `repair`, `signs` and `mux`. A loop between passes reads `{"state": "idle"}`, an unreadable or missing file reads `{"state": "unknown"}`, and a running row not updated for 45 minutes carries `"stale": true`. The Runs page shows the same rows under "Now running".

### Run requests

`POST /api/requests` (role `admin`) takes `season` as `null`, a positive integer, or `{"from": a, "to": b}` with `1 <= a <= b` and `b - a <= 49`. The request document stores `season_from` and `season_to`; an older document with only `season` reads as one season. Two pending requests are duplicates only when the show, season range, episode pattern and `force` all match. A request file that is not a JSON object is moved to `failed/` and recorded in `failed/rejected.log`. A range never matches the wrong season: 1 to 3 matches S01 to S03 and not S10 or S13.

`DELETE /api/requests/<id>` (role `admin`) removes a pending request. It is kept with status `removed`, `removed_by` and `removed_at`, and pruned with done and failed requests after seven days. A malformed id answers 400, an unknown one 404, and a request that is running, done, failed or already removed 409.

### Authentication and security

Authentication uses role-based access control with two roles: `admin` and `user`.

- **User sessions:** Browsers authenticate against scrypt password hashes in `$CONFIG_DIR/users.json`. A successful login sets an HttpOnly, SameSite=Strict session cookie backed by `$CONFIG_DIR/sessions.json`.
- **CSRF protection:** Browser state-changing requests (POST, PUT, DELETE) must provide an `X-DubTitlerr-Request: 1` header. Origin headers are validated against Host and X-Forwarded-Host headers.
- **Admin API key:** Automation scripts send the `X-Api-Key` header instead of browser cookies. The key is stored with mode 0600 at `$CONFIG_DIR/apikey`.
- **First-run setup:** When no accounts exist, unauthenticated requests to protected routes return 409, directing browsers to `/review/setup`. Setting `REVIEW_USERNAME` and `REVIEW_PASSWORD` (or `REVIEW_PASSWORD_FILE`) automatically creates the initial admin account at first boot.
- **Disabling authentication:** Setting `REVIEW_AUTH=off` disables role checks on all routes and treats all requests as administrator. Only use this on a private, trusted network.
- **Audit logging:** Actions that modify settings, connections, accounts, glossaries, or trigger container restarts write log lines that explicitly name the acting user or API key principal.
