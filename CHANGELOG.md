# Changelog

Format loosely follows [Keep a Changelog](https://keepachangelog.com/). This file starts at
the public beta. `TRANSCRIBE_VERSION`/`TEXT_VERSION` in `common.py` are the pipeline's own
version history (they say what changed in the _output_, and only a stamp bump puts the fix into
already-processed files); the entries below summarize that history alongside everything else
that shipped since.

## [Unreleased]

## 0.5.8 - 2027-01-02

`TRANSCRIBE_VERSION` (4) and `TEXT_VERSION` (12) are unchanged, so existing subtitles and stamps stay valid and need no migration.

What most installs will notice: files in recycle and hidden folders are now left alone. If a show folder's name starts with a dot and has no `{tvdb-N}` tag, add one so it is still processed. Then rename what is named after the folder to match: its glossary and decisions files, its line in `anime_order.txt`, and its folder under `OUTPUT_ROOT` if you set one. The other changes concern the subtitle publisher, maintainer tools and CI.

### Contract changes

- `publish_subtitles.sh --backfill` with `PUBLISH_APPLY=1` exits 2 unless `SHOWS` is set.
- The backfill list has a fifth column, `files`.
- `export_subtitles.py --backfill-list` requires `--out` and `--manifest`.

### Added

- **Build a glossary from a show's wiki.** `python -m tools.build_glossary` reads the character, episode and term pages of a show's wiki, applies the cleaning and `exact_only` rules of the shared set, and can compare the result with a glossary an install already built. It is a maintainer tool (#321); a normal install does not run it.

### Changed

- **The one-time backfill only covers shows with nothing published.** A show with any manifest entry or subtitle file in the repository is left alone. A real run of `publish_subtitles.sh --backfill` now needs `SHOWS` to name the show, refuses when it cannot fetch, and refuses a show name that is not in the library. The dry run reads what is published from git and lists the files each episode would push.
- **CI runs the tests in parallel** (`pytest -n auto`, with `pytest-xdist`).

### Fixed

- **Transcription, mining, repair, mux and the merge pass no longer work on recycled files.** They skip recycle and system folders (`#recycle`, `@eaDir`, `$RECYCLE.BIN`, `lost+found`) and hidden folders, except a hidden folder with a `{tvdb-N}` tag, which is a show (#521). Extras folders are now skipped by all of them too. A show you request is still processed, as is a file you name outside an extras folder. Old mux backups are still pruned everywhere.
- **The review page, review apply, arc discovery and direct signs-merge runs skip recycle and hidden folders too (#525).** They follow the same rule as transcription. Episodes in a skipped folder are no longer listed for review or applied; the log names each skipped folder except `@eaDir`, and the stored review work stays on disk.
- **The publisher no longer treats a hidden folder as a show (#276).** A folder whose name starts with a dot and has no `{tvdb-<digits>}` tag, such as a recycle bin, is not listed or published by the scheduled run or the backfill, whether it is at the top of the library or inside a show. A show whose name starts with a dot, such as the `.hack` series, is published when its folder carries the tag.
- **A show with `#` or `?` in its name keeps its checked-lines record.** Such shows were published without one, so their human-checked lines were not recorded publicly (#520). An episode already published gets its record the next time it is rebuilt, or on the next export run if a saved verdict checks one of its lines. The submission checks accept these names too; no public intake is running yet.

## 0.5.7 - 2027-01-01

`TRANSCRIBE_VERSION` (4) and `TEXT_VERSION` (12) are unchanged, so existing subtitles and stamps stay valid and nothing needs migrating.

What most installs will notice: a run request for one episode or season no longer reads the whole show again, and the review page says when a change was saved but the page could not be refreshed. No public intake is running, so the sharing changes below are not available to install users yet. The 0.2.0 and 0.2.1 entries further down now carry dated corrections.

### Contract changes

- The miner keeps what it read from each episode in `GLOSSARY_DIR/.mined/`. The folder can be deleted; the next mine reads the videos again.
- Manifest entries published by the submission job hold `removed`, `dropped` and `baseline` in `corrections`, and the job can refuse a `lines` submission as `mass_removal`.

### Added

- **`tools/derive_published_srt.py --drop-uncovered <file>` rebuilds listed episodes that have sung `.srt` lines the `.ass` lacks (#475).** The file names one `show/season/episode title` per line. Only those episodes may lose uncovered cues, and only cues that fall at least half inside a song event of the `.ass` and do not end after its last dialogue line. Each dropped cue is printed. An episode with any other uncovered cue is left untouched and those cues are named. `--approved-cues <file>` additionally lets single cues of listed episodes go: each line names the episode, the start in milliseconds and the text, separated by tabs, and only that cue is excused.

### Changed

- **Deleting a wrong line counts as a correction.** The submission job and the publisher count removed lines with checked and corrected ones, so a contribution that only removes a wrong line is accepted and an export that still has it does not replace the file on a tie. A version that lacks more than 20% of an episode's lines, counting earlier removals, is refused; see "What counts" in `docs/submission-job.md`.
- **A shared-glossary entry needs two reports to be removed.** They must come from different networks. The show's wiki not listing the term no longer counts as the second signal.
- **`tools/verdict_bakeoff.py`, the developer tool that scores models against review verdicts, does more (#238).** It now compares several repair models and prompts, asks decision models, and without any model reports accepted, corrected, rejected and forced repairs by kind of change (`--queue` adds how often a refused repair was wanted). Its output holds counts only, with no subtitle text.

### Fixed

- **A run request for some episodes no longer reads the whole show again.** The miner now keeps what each episode yielded in `GLOSSARY_DIR/.mined/`, and a request filtered by season or episode reads only videos that are new or changed. The other unsubtitled episodes are still counted, so the glossary comes out the same. A show is read in full once, until the first mine after this update has recorded it. The sweep and whole-show requests read every unsubtitled video, as before (#351).
- **Stopping the container is cleaner.** If the generate loop dies, the merge and review loops are now stopped and waited for before the container exits. A child that ignores the stop signal is killed after 8 seconds. The review server gets longer: it has up to 10 seconds to finish a save or Apply in progress, and is killed if it is still running after 13. `docker stop` waits only 10 seconds by default, which can still cut a long write off, so keep the grace period longer (the supplied `compose.yaml` sets 15 minutes).
- **A failed refresh no longer hides that Apply, Save or restore succeeded.** The review page reports the success and the failed refresh separately (#337).
- **A line removed from the repair queue now stores its end time** (#425).
- **`compose.yaml` and Settings describe the stage switches and fansub font correctly.** `compose.yaml` now has commented lines for `VERIFY`, `REPAIR` and `DUB_FANSUB_LOOK`, and the help for **Match the fansub font** says it styles the dub dialogue, not the signs. Pulling a new image does not update your own `compose.yaml`. The 0.5.3 notes said `DUB_FANSUB_LOOK` can be set in Settings; Settings only shows it, so set it in `compose.yaml` (#339).

## 0.5.6 - 2026-12-31

`TRANSCRIBE_VERSION` (4) and `TEXT_VERSION` (12) are unchanged, so existing subtitles and stamps stay valid and nothing needs migrating. New episodes get the repair fixes with no action from you. A finished episode keeps its subtitle until you redo it.

What most installs will notice: a **Flag** button on the Glossary page, better name repair (with a few more repair calls per episode), more names in the shipped glossaries, and show folders starting with `#` being processed again.

### Contract changes

- Added env var `CONTRIBUTE_URL` (default empty: nothing is offered or sent).
- Added a per-show flag record, `.flagged/<Show>.json` under `GLOSSARY_DIR`. Keep it with the glossaries when you move or back them up.
- `GET /api/glossary?show=` now returns `flagged`; `POST /api/glossary` takes `op: flag` and `op: restore`; `POST /api/contribute/preview` takes `kind: flag`.
- The job takes submissions of `kind` `flag`, and the glossary repository may hold a `removals.jsonl`.
- `tools/publish_subtitles.sh` takes `--state-dir DIR`, the submission job's state directory, and then holds the job's lock while it publishes. A host that runs both must pass it.
- Added env var `SUBMISSION_STATE_DIR` (default empty) for `deploy/dubtitlerr-publish.service`.
- Removed env var `HARDLINK_ROOTS` (previously unused; existing stored `HARDLINK_ROOTS` values in `settings.json` are ignored on load and omitted from export).
- The submission job reads `SUBMIT_JOB_KEY`, `SUBMIT_GITHUB_TOKEN`, `DISCORD_BOT_TOKEN` and `DISCORD_USER_ID`. Nothing else reads them.
- Manifest entries published by the job carry `origin: "contributed"` and `corrections`, and the subtitle repository may hold a `blocklist.json`.

### Added

- **Flag a wrong shared-glossary entry from the Glossary page.** A flagged entry stops being used on this install at once, for episodes processed from now on, stays unused after the glossary file is updated or replaced, and can be restored. Admins with `CONTRIBUTE_URL` set can send the flag through the same preview and confirmation as other contributions; no public intake is running yet (#231).
- **Repair also checks a line whose reference names someone it does not.** A line is now sent to repair when a glossary name is in its reference subtitle but not in the line, and a word of the line is spelled like it, even when the transcription was confident. Expect about 6 more repair calls per 22-minute episode (#459).
- **Creature, place, item and technique names in the shipped glossaries.** Terms from each show's wiki are added to 13 of the 15 glossaries, so repair sees their spelling. They are exact-match only: a misspelling is not automatically rewritten to them. A glossary already in your config volume does not pick them up by itself.
- **A cleaner for glossaries you share.** `python -m tools.clean_glossaries` lists the ordinary words a glossary would carry to other users, removes them with `--write`, or writes a contribution's share copy with `--share-to DIR`. Verified names and curated glossaries keep every word. It needs the word list (`wamerican` or `WORDLIST_PATH`) and stops without it.
- **`tools/derive_published_srt.py` repairs already-published subtitles (#475).** It rebuilds each published `.srt` from the published `.ass.xz` and updates the manifest hashes. It only reports unless `--apply` is given, and leaves an episode untouched and lists it with the reason when it does not publish both files, its `.ass` dialogue no longer holds every `.srt` cue (sung lines the `.ass` leaves out included), its `.ass` is empty or cannot be parsed, its `.srt` has no readable cues, its files do not match the manifest, it is reviewed or has a checked-lines record, or processing it raises an error.

Groundwork for sharing. No public intake is running, so none of this is available to install users yet; the job is a maintainer tool.

- **Contribute from the app.** Admins can send a show's glossary or an episode's subtitle lines to a submission intake, after seeing every field and the exact request and confirming a rights statement. Hidden until `CONTRIBUTE_URL` is set, and there is no public intake to point it at yet (#223).
- **Checks for subtitle contributions.** A contribution is spoken lines and their timings only. The checks refuse unsafe or badly timed lines and build the subtitle files from the rest, keeping published signs and human review. The Contribute action and the submission job run them (#224).
- **The submission job.** `tools/submission_job.py` checks queued subtitle and glossary submissions on the maintainer's server and publishes what passes by pull request. It is a dry run unless `--publish` is given; see `docs/submission-job.md` (#223, #224). It names the ordinary words it leaves out of a contributed glossary and keeps a name the published glossary lists as `verified` (#230). Its `remove` command takes down an episode, including submissions still queued for it (#487).
- **Glossary flags.** The submission job takes a flag on a shared glossary entry. One report changes nothing; a second report from another network, or the show's wiki not listing the term, removes the entry. Verified and curated entries stay, and `restore` undoes a removal; see `docs/submission-job.md` (#232).
- **The publish unit can share the submission job's lock.** Set the job's state directory in `/etc/default/dubtitlerr-publish` and the publisher and the job take turns. Without it the unit publishes as before.

### Changed

- **The publisher respects contributions and takedowns.** A file the submission job published is replaced only by an export with more human-checked or corrected lines, and an episode on `blocklist.json` is not published again. Each skipped episode is reported with its reason.
- **Stricter episode keys for checked-lines records.** A show, season or episode name with an invisible or private-use character (an emoji variation selector, for example) no longer gets a checked-lines record.
- **The name accuracy tool stops without the word list.** `tools/name_accuracy.py run` no longer measures on the small bundled list, where line selection differs from production. `--allow-missing-wordlist` runs anyway and marks the report.

### Fixed

- An appended subtitle and a competing edit to the last checked line now conflict in either submission order.
- **A second user in the group can take the decisions lock.** The lock file follows the decisions folder's permissions, up to group-writable, instead of being created `0644`. An existing lock file is corrected the next time its owner takes it.
- **The public export's `.srt` now matches its `.ass`.** It was rebuilt from the transcription record, so it carried the text from before repair and review. It is now derived from the delivered track's dialogue, and a track with no dialogue publishes nothing. Sung lines that the `.ass` leaves out are gone from the `.srt` too.
- **A cut-short or damaged track no longer replaces a complete published one.** Any error ffmpeg reports while extracting counts as failed. A published file (`.srt`, `.ass.xz`, `.ass`) is replaced only when the new track's dialogue still covers at least half of every published cue's duration, apart from lines a reviewer removed. Otherwise the episode is reported and the files are kept; this also holds back an older `.srt` with sung lines the track does not carry, and a rebuild that moved or dropped lines. An episode with a transcribed line after the track's last dialogue line, or an unreadable `conf.json`, is also left as published.
- **The `.srt` is well formed.** Cues are in time order, none holds a blank line, and none ends before it starts.
- Show folders whose names start with `#` are swept again; only order-file comment lines that do not match a directory are skipped.
- `publish_gate.artifact_names` now checks paths under `OUTPUT_ROOT` via `common.out_path` before falling back to paths beside the video, so the command-line audit (`load_cues`) finds built subtitles when `OUTPUT_ROOT` is separate from `MEDIA_ROOT` (#331).
- **The public export reads each published subtitle in its own format.** An `.srt` line quoting a style header, or an `.ass` line that resembled another format, no longer loses the episode's checked-lines record.
- **Repair no longer writes the wrong form of a name over a misheard word.** When another name in the glossary fits the heard word better than the one the model chose, or two different words would become the same name twice in a row, the line is left as it was unless the reference has that name (#482).
- **A name fix is no longer lost on a fast line.** A card already over the reading-speed limit now takes a repair that only corrects a glossary name, even if the name is a little longer. Line length and line count limits still apply, and a repair that changes anything else is refused as before (#452).
- **A large glossary now offers the repair model the names that matter.** When the name list is too long for the prompt, the names in or spelled like the line and its reference go first, then names seen elsewhere in the episode (#451).
- **A decisions folder that cannot be locked is reported, not crashed on.** The review page and `unresolved.py --review` now name the lock file they could not take, and the line stays pending.
- **The review queue's lock file is group-writable.** A restrictive umask no longer leaves it unusable for another user in the group.
- **`state_store export` dry run matches the real run.** A destination that differs or cannot be read is listed as skipped, not as a file it would write; `--force` overwrites it.
- **A database that holds only spend entries is not bound implicitly** by `state_store import --apply`.
- **A stale repair rejection no longer carries over** with the Ollama and llama.cpp backends.
- **`merge_pass.sh` found on `PATH` finds itself again.** `bash merge_pass.sh` from another directory now locates its stages and can walk several `MERGE_ROOTS`.
- **Batch transcription without a batch call:** GPU errors and the hosted spending limit stop the run again, each episode is marked in flight while it is transcribed, and a successful episode's subtitle is never replaced by the parked old one.
- **The status page says why an episode is skipped** when hosted speech keeps returning an empty transcript.

### Removed

- Removed the unused `HARDLINK_ROOTS` setting (`HL_ROOTS` and `_partners_cache` in `mux.py`, its `settings_registry.py` row, and its wiki entry); existing stored values are ignored cleanly on load and export.
- Removed the obsolete `scripts/migrate_write_v1_stamps.py` script, its test, and the stale wiki recommendation (`v1` stamps are behind current tier versions and no longer prevent regeneration).

## 0.5.5 - 2026-12-30

`TRANSCRIBE_VERSION` (4) and `TEXT_VERSION` (12) are unchanged, so existing subtitles and stamps stay valid and nothing needs migrating. New episodes get the fixes to speech and subtitle text with no action from you. To recover skipped speech in a finished episode, redo it (see Fixed). Wording an episode picked up from another episode's verdict reverts at its next rebuild.

### Contract changes

- A new lock file, `<episode>.dubtitles.episode.lock`, is written beside each episode's outputs.
- Added env var `FEEDBACK_PROMPT` (default `true`, also in Settings > General). It has no visible effect before 0.6.0.
- New state files in the config volume: `feedback_processed.json`, written when an episode is delivered, and `feedback_prompt.json`, written by `POST /api/feedback`.
- New glossary key `deleted_names`, written when you delete a name on the Glossary page.
- New optional glossary key `exact_only`: a list of names that are never a fuzzy or phonetic correction target.
- Manifest entries gain an optional `review` pointer (`path`, `sha256`). Entries without it stay valid.
- Review `status` now comes from the record: a verdict marks an episode `partially_reviewed` only when a published line reads what the verdict says. A verdict on a queued line alone, or a removal, no longer does.
- Added `tools/export_subtitles.py` flags `--backfill` and `--backfill-list`, and the opt-in `--backfill` argument on `tools/publish_subtitles.sh` (not passed by the scheduled unit).
- `/api/decide`, `/api/shared` and `/api/lines` return a per-item error for a non-string `text`, `note` or `reason`.
- `/api/decide` returns a per-item error for a timed queue line that matches no card.
- `/api/audio` accepts an optional `line_start`.
- The review server's defaults for `REQUESTS_DIR` and `SCHEDULE_FILE` are now `$CONFIG_DIR/requests` and `$CONFIG_DIR/schedule.json` (before: `/config/requests` and `/config/schedule.json`), and an empty value counts as unset. Nothing changes if `CONFIG_DIR` is `/config`. Otherwise files already under `/config` are not moved: check the schedule on the Runs page and save it again.

### Added

- **More character, place and term names in all 15 shipped glossaries (#353).** The new names are exact-match only: a correct spelling is recognised and protected, but a misspelling is not automatically rewritten to them. A glossary already in your config volume does not pick them up by itself.
- **Opt-in one-time backfill of unstamped episodes (list first).** `tools/export_subtitles.py --backfill-list` and `tools/publish_subtitles.sh --backfill` (with `PUBLISH_APPLY` unset) print every unstamped episode carrying our own suffix-named sidecar or an embedded track titled `Dubtitles` as `show | episode | why | status`, without writing or pushing anything, and exit non-zero when a show could not be listed. A sidecar counts only as a finished delivery: no `.dubtitles.fail` marker, no pending-delivery marker for the current video, no failed or refused stage, a `mux: ok` stage record not older than the sidecar, and no pending unresolved queue entries; an embedded `Dubtitles` track counts by itself unless the episode has a `.dubtitles.fail` or pending-delivery marker; every other case is skipped and listed with its reason. Never is an episode with a `.dubtitles.fail` marker published. `--backfill` / `PUBLISH_APPLY=1 tools/publish_subtitles.sh --backfill` exports only those DubTitlerr-owned subtitles, marks them `partially_reviewed` or `unreviewed` (never `reviewed`), and never replaces a published entry that is reviewed or partially reviewed, has checked lines, or has a record that cannot be verified. Episodes with any `.dubtitles.done` record (including shared-origin downloads) stay skipped, an embedded subtitle track that cannot be shown to be ours is skipped and listed with status `skipped`, and the scheduled publisher passes no `--backfill` argument so it never runs the backfill.

- **Checked-lines records.** Every exported episode gets `<episode>.review.json` beside its subtitles, listing its spoken lines and which are checked (an older `reviewed` entry that never had one stays without). A published status is never lowered, and an export that would lose human review keeps the published files and says why.

### Changed

- **Ordinary words removed from the shipped glossaries' names:** Black and Syndicate (Cowboy Bebop), Association and Hunters (Reborn as a Vending Machine), Academy, Princess and Thorn (Spy x Family), and Millions (both Trigun shows).

### Fixed

- **A verdict stays in its own episode (#361).** A verdict given in one episode no longer changes a card in another, even when the text is the same; a Shared lines verdict still covers every episode it lists. This covers Apply and repair. One known exception: restoring a deleted subtitle for an episode with no repair summary can still pick up another episode's correction. An episode that took another episode's wording drops it the next time it is rebuilt. Verdicts saved with no episode still apply across the show.
- **Apply is refused when it cannot finish safely (#362, #363).** Apply saved decisions now stops with a message, and leaves your changes saved, while repair is rebuilding that episode, or when the marker that queues the rebuild cannot be written. The signs and mux steps are not covered by this check.
- **A re-run that judged nothing keeps the repairs already shipped (#366).** When the repair model is unreachable or returns nothing for every line, or there is no reference to check against, the existing subtitle is not rewritten.
- **audio.cpp failures are classified by real GPU error phrases, not backend-name substrings (#371).** A startup line mentioning CUDA, or words like "room" or "ship", no longer turns an ordinary per-episode failure into a batch-wide GPU error; out-of-memory, device-lost and CUDA/cuBLAS/cuDNN errors still stop the batch for a clean context.
- **Hosted speech retries and unbilled requests are accounted for correctly (#372).** An untimed episode records a billed strike and pauses after three attempts instead of being re-sent every sweep, and a request that cannot have been billed releases its spending reservation and counts no failure: one that never left your machine (connection refused, DNS failure, local encode or size cap), or an HTTP 4xx or 5xx reply from Gemini. Every other failure, including a dropped connection, keeps its estimate and counts toward the three.
- **`lastrun.json` now reports the words-cache counters (#404).** `words_missing`, `words_version_mismatch` and `words_reused` are accumulated from both the text and transcription tiers (single and batched runs) instead of always being zero.
- **Muxing an `.mp4` no longer replaces a different `.mkv` of the same name (#373).** `mux.py` refuses the episode (`mux` stage `refused`, `target-exists`) and leaves both files untouched.
- **Subtitles rebuilt by `recreate_srt` and `recover_dub_srt` are now delivered (#388).** Both write the `.srt` atomically, mark it for the next merge pass and drop the stamp; an older `.ass` or delivered sidecar is kept as `.bak`.
- **`reclaim_orphans` moves the delivered subtitle with the video (#389).** The stamp-recorded sidecar and the delivered copy follow the rename, and a run refused because the pipeline is live exits non-zero.
- **A request file that is not a JSON object no longer stops the request queue (#399).** It is moved to `failed/` and recorded in `failed/rejected.log`.
- **Rejected or deleted glossary names stay gone (#385).** Glossary acquire's tier B skips terms a person already rejected or acquired and never replaces a flag another producer owns; deleting a name on the glossary page records it in `deleted_names`, which `mine_glossary.py` no longer re-adds. A malformed non-list `deleted_names` value is ignored instead of being split into characters.
- **Glossary acquire context lookup is linear in lines plus terms (#392).** `context_lines` matches tokens through one trie walk per line instead of one regex per term per line, and an acquire run reuses one episode-text read across its lookups.
- **`glossary_audit --fix` and `glossary_doctor --fix` write safely (#397).** Both hold the glossary lock for the read-modify-write, keep numbered backups (`.bak`, `.bak.1`, ...) instead of overwriting the original, and the doctor writes atomically like the audit. Both exit non-zero when a glossary is busy or a write fails. `no-match` still reports junk names, but a name the wiki titles in full as a whole word is protected only when `no-match` is its sole junk reason and it is not an ordinary word.
- **A yes on a flagged non-wiki respelling is refused (#417).** `glossary_acquire.accept_effect` refuses a `not-a-wiki-candidate` canonical instead of turning it into a show-wide `hard_fixes` entry.
- **Corrected older-text-version episodes publish after human review.** A stamp behind only `TEXT_VERSION` is now exported when a human verdict changed one of the episode's lines (`correct`, `force`, an `accept` of changed wording, or a matching episode removal) and the delivered file carries that change (the verdict predates the delivered file's recorded `mtime`/`sidecar_mtime`, or the wording is on the delivered sidecar event whose time range overlaps the card the verdict names, never another line); a rejection keeps the original text and does not qualify, a verdict newer than the delivered file with absent wording does not qualify, and a stamp behind `TRANSCRIBE_VERSION` or an episode with a `.dubtitles.fail` marker still skips. A correction made on the all-lines review page counts too. Only the verdict in force on a line counts, so a superseded correction does not qualify. The export never creates a `reviewed` status.
- **A verdict scoped to one episode no longer marks another `partially_reviewed`** when the two share a line's text. Legacy verdicts without an episode field keep their show-wide text match.
- **The publisher no longer walks the whole library once per show.** Each show's export reads only that show's folder.
- **The status page labels an episode with no season folder with its own title,** not the library folder's name, and the show filter finds it.
- **Repair no longer adds a character name nobody said.** A repaired line is refused when it brings in a glossary name that the transcribed line gives no evidence for (#174). The refusal is queued for review as `added_name`.
- **Review data safety.** A decision store that exists but cannot be read or parsed is never treated as empty and overwritten by a verdict, card ruling, removal, restore, Apply record or `unresolved.py --review`: write paths load strictly, refuse the save with an error and leave the file byte-for-byte unchanged, while readers keep the tolerant load and log the damage to stderr. `decisions.save()` fsyncs the new file and keeps the previous one as `.prev`. `unresolved.items()` decodes each queue line separately, so a tail cut inside a multi-byte character skips only that line and no longer breaks `/api/episodes`, `/api/shared`, repair or publishing. The pipeline's `record`, `resolve`, `reopen` and `resolve_many` hold one cross-process lock file beside the queue, so an append during a page save is kept instead of replaced.
- **`unresolved.py --review` stores each answer, or leaves the line waiting (#365).** It no longer marks a line resolved without saving the verdict. A queued line whose timing matches no card also stays waiting on the review page, where only Remove goes through.
- **An episode page loads after the pipeline changes its queue (#378).**
- **Removing one copy of a repeated line shows and plays the copy it removes (#381),** and leaves nothing staged after Save.
- **The review API refuses a `text`, `note` or `reason` that is not a string (#364)** instead of saving it as text.
- **The episode list is faster (#391, #393).** It stays quick with many saved verdicts, and requests no longer wait for a library scan while the list refreshes. A new episode appears on the next refresh.
- **The classic pages work again (#402).** Save works on `/shared`, and a file name that is not valid UTF-8 no longer breaks the index at `/`.
- **The review page uses the same request queue and schedule file as the pipeline when `CONFIG_DIR` is not `/config` (#400).**
- **Speech skipped by a decoder window, such as just after a song, is recovered (#441).** Any wordless stretch of 10 s or more, before the first words, between segments or after the last words to the end of the audio, is checked again from the same wav with the same options and merged before the words file is written. Before re-transcribing one, the Silero speech detector (CPU, threshold 0.3) listens to it; every stretch with speech is re-transcribed, with no limit on count or length, and the rest are skipped. A recovered segment is kept only when it passes strict gates: real words (non-lexical grunts and repeated filler dropped), plausible timing (at most 2.5 s per word), the normal hallucination drop rules (blocklist, Japanese script in the English dub, repetition), plus recovery-only confidence limits (no_speech_prob at most 0.6, avg_logprob at least -1.0, compression ratio at most 2.4), non-English subtitle credits, non-Latin script, the current show's title line, and a segment that is only "Thank you", "You" or "The End". Silent, music-only, grunt-only or hallucinated slices add nothing, and neither does a recovered line that only repeats the words of the line it touches. Each episode logs, and the QC sidecar counts, the stretches checked, re-transcribed and skipped, plus recoveries, empty results and failures. This applies to local faster-whisper, not Gemini or audio.cpp. New episodes need no action. Finished episodes are not re-transcribed automatically; to redo one, delete its completion stamp and subtitles as in [Redo an episode from scratch](https://github.com/XenaRathon/DubTitlerr/wiki/How-To-Guides#redo-an-episode-from-scratch).
- **Subtitle text cleanup.** Glossary entries are checked more strictly and dialogue text is normalized before it is written. Existing glossary files and subtitles are not rewritten until edited or rebuilt.
- **A waiting correction no longer blocks its line for ever.** In the checked-lines record a
  pending proposal expires after 30 days, and one install can hold at most 16 waiting
  proposals (64 KiB) per episode, so it cannot fill the record.
- **Review shortcuts ignore held modifiers (#380).** Shortcut keys with Ctrl, Cmd or Alt no longer stage an accept, reject, correct or remove choice; plain A, R, C and D still work.
- **Settings conflict reload keeps the other editor's Connections, keys and stage picks (#382).** After a 409 the page re-seeds Connections and stage picks from the server while keeping unapplied setting-row edits, so saving again no longer replaces the other editor's saved Connections or clears their keys.
- **A failed glossary show switch no longer shows the previous show's terms (#405).** The detail lists, version and wiki are cleared before a non-quiet load, so a failed load shows the error with no terms from the other show.
- **Connections can be named with a saved name as a prefix (#406).** Only rows seeded from the server are read-only, so typing `local2` into a new Connection when `local` is saved works; stage pickers list a shared live name once while it is being typed.

## 0.5.4 - 2026-12-29

`TRANSCRIBE_VERSION` (4) and `TEXT_VERSION` (12) are unchanged, so existing subtitles and stamps stay valid and nothing needs migrating. Fixes to subtitle text and timing reach new episodes and episodes you rebuild or redo. If you run your own compose file, add `stop_grace_period: 15m` under the `dubtitlerr` service before you upgrade.

### Contract changes

- `TRANSCRIBE_VERSION` stays 4 and `TEXT_VERSION` stays 12.
- The supplied `compose.yaml` now sets `stop_grace_period: 15m` (Compose's own default is 10 seconds) and defaults `PLEX_SECTION` to `7` (it was empty).
- New route `DELETE /api/requests/<id>` (admin role), and a new request status `removed`.
- Repeated dialogue lines: an open queue entry now marks only its own card occurrence (by `source_start`/`source_end`, or the first matching card for legacy rows) instead of every card with the same text, so duplicate lines keep their review actions and are accepted by `POST /api/lines`. A correction, removal or restore made from **Show all lines** is card-scoped (`card_rulings` for corrections, `removals` for removals, keyed by episode, card timing and text) and changes only that card, in the same episode and other episodes of the show, across Apply and repair/mux rebuilds; show-wide readers and exports never see `card_rulings`, and repair-queue verdicts stay show-wide by text as before. Show-all-lines removals match the exact card window; legacy removals keep their tolerant start window, removals and restores match by text plus timing, and the Apply record keeps each covered correction/removal with its card identity.
- New review API routes `POST /api/lines`, `POST /api/declare` and `POST /api/discard`. A review conf whose cards share a start time is refused and reported rather than guessed at (reflow and card_split never produce duplicate starts), and Apply does not refresh its Apply record while a saved removal, restore or correction is unmatched or missing from the `.srt`. `GET /api/episode` now includes `stale_changes`, `lines` and `review`; a saved correction, removal or pending restore whose card no longer exists is listed there with its old text, time and saved change and is dropped only by `POST /api/discard`. Declaring stays blocked until the list is empty, and discarding never removes the Apply record (declaring compares the saved changes that still match a card with what the last Apply covered). `GET /api/episodes` includes optional `review_status` and accepts `all=1` (or `include_empty=1`) to add zero-work episodes. Apply records `review_applies[episode_key]` (`saved_changes`, `cards_sha256`, `changes_sha256`, `applied_at`) in the show decision store. The local review record is stored under `review_records` in `DECISIONS_DIR/<Show>.json`, with the install peer secret in `review_install_secret` beside the decisions directory.
- New public `.review.json` checked-lines record format (`dubtitlerr-review-lines`, version 1) with an optional manifest `review` pointer; no new manifest status values, and files without the pointer remain valid legacy entries.

### Added

- **Queued run requests can be removed before they start (#45).** Administrators can remove a pending request from the Runs page after a confirmation; it is kept with status `removed`, who removed it and when, pruned like done/failed, and logged once. `DELETE /api/requests/<id>` is admin only, refuses a malformed id with 400 and a running, done, failed or already removed request with 409; removal and the worker's claim are each one rename, so exactly one wins. The generate loop logs a request that vanished before its claim and continues to the next.
- **Every spoken line can be reviewed, and an episode declared fully reviewed (#270).** The review page's **Show all lines** lists every dialogue card, and a card outside the repair queue can be accepted, corrected or removed (and restored from **Removed lines**). Episodes with no queued repair, removal or review record are now reachable through the off-by-default **Include episodes with nothing to review** toggle beside the turned-down toggle, and a just-declared episode stays visible in the list while open. Once no queued line is open, every correction is on screen and the saved changes that still match a card equal what the last **Apply saved decisions** covered (the Apply record in the show decision store survives mux deleting the `.srt`; a new, re-worded or reverted change blocks until another Apply), a confirmed **Declare fully reviewed** button marks every line checked in the same local `review_record.py` record and writes its declaration; any later edit or pipeline card change drops the declaration and the page says so. Removing a card supersedes any earlier card-scoped correction on it. The local record lives in the show decision store under `review_records[episode_key]`; nothing is published. The card-fit check moved to the shared `card_fit.py` so repair and the review page cannot drift.
- **Per-episode checked-lines review record format (#326).** `review_record.py` defines the strict `*.review.json` schema, random and split-derived line IDs, deterministic legacy bootstrap IDs, reconciliation, confirmed declarations, two-install pending proposals, per-episode peer tokens and derived manifest status, with a replacement guard that never silently loses checks.

### Fixed

- **A card that cannot be retimed no longer discards the whole episode (#344).** When a forward steal would run past the audio end, only that card is degraded (shortened, still ordered and non-overlapping), a warning is logged, and the QC sidecar records the card and shift accounting; the episode's subtitle is still written.
- **Identical cards far apart are no longer merged into one long card.** `collapse_runs` extends a run only while consecutive cards of the same loop are at most 2 s apart (the measured real loop gaps run 0.083 to 1.64 s), so a real repetition loop still collapses while the same line said minutes apart stays separate.
- **Punctuation restoration no longer drops or duplicates words when the model adds or removes a dash.** The apply step and the guard share one tokenizer, so every word comes out once, in order. Dashes inside a word record survive (including a changed dash), while a dash the model adds between separate word records stays an alignment separator and is not written back.
- **Possessive and hyphenated forms of a known name no longer trip the invented-name guard (#228).** `repair.invents_name` checks the bare name parts of a gained token, stripping straight and curly apostrophe possessives and trailing apostrophes and splitting hyphenated words, so a known name in either form is accepted while an unknown name or an unknown part of a hyphenated word is still rejected. Hyphenated and possessive forms of listed phrases are recognised too. No other repair guard changes.
- **Name accuracy scoring deduplicates cues, applies a stated reference offset, and matches listed name forms (#229).** `tools/name_accuracy.py` counts exact duplicate reference cues once, applies an optional per-source `reference_offset_s` to scoring only (never to model requests), reports the offset used, and flags a detectable mismatch without guessing; `scoring_version` is raised to 3. `tools/repair_name_score.py` matches spacing, plural and possessive forms of a listed name, without aliasing nicknames.
- **Name accuracy counts a spoken name once across duplicate English subtitle tracks and singular/plural list entries (#229).** `tools/name_accuracy.py` deduplicates reference cues at the same times by spoken words ignoring case and punctuation, reports the reference tracks used per source, and raises `scoring_version` to 4; `tools/repair_name_score.py` resolves overlapping singular/plural matches to one listed entry per occurrence. Scoring changes do not alter model requests.
- **The last show in `anime_order.txt` is no longer skipped when the file lacks a trailing newline (#377).** `gen_loop.sh` now loops with `while IFS= read -r show || [ -n "$show" ]; do` so a final line without a newline is still processed.
- **Review page works when `OUTPUT_ROOT` has a trailing slash (#379).** `review_server.known_stems()` now maps mirrored paths back through `common.media_path()` instead of slicing by `len(common.OUTPUT_ROOT)`, so a trailing separator on `OUTPUT_ROOT` no longer drops the path separator and hides episodes from `/api/episodes`.
- **Publisher data safety.** Publishing runs in a temporary git worktree of the subtitles checkout, removed on exit: export, failed-show rollback, README rendering, staging, commit and push all happen there, so the user's checkout and its uncommitted, staged and gitignored files are never checked out or cleaned. A failed show's `subtitles/<show>` folder and `manifest/<show>.json` are restored inside the worktree before README rendering or staging, only succeeded shows' paths and the README are staged, a failed restore aborts the run without committing, and show names are validated before any worktree is created. The worktree starts from the fetched remote branch tip when the local branch is behind (the local branch catches up with `git pull --ff-only`); fetch uses the `GITHUB_PAT` credential helper when set, `SUBS_REPO` is canonicalized to an absolute path, and cleanup removes only this run's worktree entry without pruning other linked worktrees. Export warnings and skipped-episode errors reach the publish log. A per-episode error becomes a skip that leaves published files and manifest entry consistent, the manifest is persisted as each episode lands, and a missing or unreadable decision store (including a non-list `decisions` or `removals` value or a non-object entry) no longer relabels published episodes: review status is recomputed only from a loaded store, `reviewed` is never lowered, and the warning is printed on successful publish runs too.
- **A review server stopped with SIGTERM exits cleanly instead of aborting (#340).** The shutdown drain now covers the in-flight write's response and access log, `serve()` stops and bounded-joins the background threads it starts, and the `__main__` entry flushes stdio and exits without interpreter finalization; previously a daemon thread printing while the interpreter finalized stdout aborted the process with status -6.
- **Restart grace period (#375).** The supplied `compose.yaml` sets `stop_grace_period: 15m`, so a stop or restart lets the episode in flight finish instead of Docker's 10-second default SIGKILL leaving a `.dubtitles.fail` marker that skips the episode permanently. An operator with their own compose file must add `stop_grace_period: 15m` under the `dubtitlerr` service.
- **Colon-separated `MERGE_ROOTS` (#376).** `merge_pass.sh` walks every root in the list instead of running `cd` on the whole colon-separated string and exiting 1; it stops before the next root on a soft stop and rejects a list that names no root.
- **Plex section default (#403).** `compose.yaml`, `plex_refresh.py` and `watch_queue.py` use the documented section `7` when `PLEX_SECTION` is unset, empty or whitespace-only, instead of requesting `/library/sections//refresh` or filtering Plex history by an empty section.
- **State-store export keeps a differing or unreadable destination unless `--force` is passed (#386).** `export --apply` skips and reports a file whose bytes differ from the row or cannot be read instead of overwriting it, and exits non-zero; a database is bound to one library root (`import --apply` on an empty database, or the new `bind ROOT`) so import, export and prune refuse another root, and any command refuses an unbound pre-upgrade database that already holds state instead of guessing its root; `prune` skips a video it cannot inspect instead of deleting its rows and exits non-zero when any episode is skipped.
- **Re-open and glossary re-apply keep a hand-edited subtitle as `.bak` (#387).** Both tools move a `.ass` the delivered stamp no longer vouches for to a free `.bak` name instead of deleting it, while still rebuilding and delivering the `.srt`.
- **`reapply_glossary` wraps cues and resolves any show layout (#398).** Rebuilt cues use the same wrapping as `recreate_srt`, and the glossary lookup walks ancestors for the show so flat, season and arc layouts resolve; an unresolved lookup is logged.
- **Re-transcription no longer removes a working subtitle before a replacement exists (#369).** A zero-cue result is a failed stage that writes no subtitle and drops no parked copy; a failed or replaced-video attempt restores the previous sidecars, so the episode keeps its working subtitle until a complete replacement lands. A hosted provider's empty transcript counts as a billed strike and pauses after the retry cap instead of being re-sent and re-billed every sweep.
- **A video replaced while it is being transcribed no longer binds the old transcript to the new file (#368).** The video's size and mtime are recorded before extraction and checked again before commit; if they changed, the result is discarded, the in-flight marker is cleared and the next sweep transcribes the replacement.
- **A sweep whose only files have no English audio no longer loads the speech model (#394).** The decoder loads lazily on the first file that passes preflight, for both the single and batched paths.
- **An unreadable glossary or a failed subtitle probe no longer loses data.** `mine_glossary.py` leaves an existing glossary that fails to load untouched, logs why, and skips mining that show instead of overwriting it with a fresh dictionary. The signs stage now distinguishes a failed or timed-out ffprobe/ffmpeg from a genuinely empty subtitle track list: the failure is recorded as a build error and retried later instead of marking the episode signs-free.
- **Glossary verify leaves terms pending when the model backend cannot answer (#383).** A connection failure, empty reply, or reply with no decodable JSON object no longer marks the term verified or flags it as a no-match.
- **Glossary verify auto-writes only a normalised wiki candidate (#384).** A canonical that is not one of the term's offered wiki candidates is flagged `not-a-wiki-candidate` instead of written, and a raw wiki disambiguator or subpage is stripped rather than added to names or phrases.
- **Glossary verify does not cache a title list whose redirect aliases failed (#396).** A failed or partial alias fetch still serves titles and hands its partial aliases and page types to the current run, but the cache stays unwritten so the next run retries; a cached index with no alias map is refreshed.

## 0.5.3 - 2026-12-28

`TRANSCRIBE_VERSION` (4) and `TEXT_VERSION` (12) are unchanged, so existing subtitles and stamps stay valid. Episodes with a current `.dubtitles.done` stamp are left alone, and there is nothing to migrate. Before you upgrade:

- **A separate `OUTPUT_ROOT` now works.** If `OUTPUT_ROOT` is another branch of the same pooled filesystem as your media, or is empty, there is nothing to change. If it is a separate folder tree or disk, the merge pass now looks there for built subtitles. For an episode without a current stamp, a build marked as waiting for this video is delivered. A leftover without that mark is held as `awaiting regeneration`: `generate.py` rebuilds it from stored words when they are usable, and otherwise the log says `HELD`.
- **A deleted subtitle stays deleted** until you press **Make subtitle again** on the episode's review page.
- **To set `VERIFY`, `REPAIR` or `DUB_FANSUB_LOOK`**, use Settings, or add the line to the `environment:` block of `compose.yaml`. A line in `.env` alone does not reach the container.

### Contract changes

- `TRANSCRIBE_VERSION` stays 4 and `TEXT_VERSION` stays 12.
- Added env vars `VERIFY` (default `on`) and `REPAIR` (default `on`).
- Added env var `DUB_FANSUB_LOOK` (default on). `0` keeps the default `Dubtitles` look while still choosing the fansub font. `DUB_FANSUB_FONT=0` still turns off both font and look reuse.
- `OUTPUT_ROOT` may be a separate tree, not only another branch of `MEDIA_ROOT`. The video, `.dubtitles.done`, `.dubtitles.fail`, mux backups and the delivered sidecar in sidecar mode stay beside the video. Built subtitles and the pipeline's JSON files go to the matching folder under `OUTPUT_ROOT`.
- Sidecar delivery now keeps a byte-exact `<stem>.dubtitles.delivered` copy beside `conf.json`.
- Added the review server routes `POST /api/redeliver` and `POST /api/restore` (both user role).
- `GET /api/episode` now includes `removals`, and the episode list adds `removed` and `restoring` counts.
- The decision store (`$DECISIONS_DIR/<Show>.json`) gains a `restores` list for restores that wait for the next Apply.

### Added

- **Restore a removed line (#251).** The episode's review page lists its removed lines and offers **Restore line**. Press **Apply saved decisions** afterwards to write the line back and queue a rebuild. Other removals in the episode stay, and a pending restore survives a server restart or a failed Apply. Restoring adds no text verdict.
- **Verify and repair can be switched off (#44).** With `VERIFY` off, the per-show glossary check is skipped and unchecked names stay pending for a later run; arc tagging has its own switch. With `REPAIR` off, episodes are held before repair, signs and mux, no stage record or stamp is written, and the log counts the held episodes. Both are admin-only toggles in Settings and apply from the next show or merge pass.
- **Fansub fonts are found by their family name and keep their look (#40).** In mux mode, a dialogue font attached under an unrelated filename is now matched by the family name inside the font file, including `.ttc` collections. A very large or damaged attachment is skipped. In either mode, when the fansub font is used, `Dubtitles` also takes its bold and italic settings and its size, scaled to the output and limited to a readable range. Outline, shadow, colours and margins do not change. Sidecar mode still keeps only fonts every player has. The log says which font was chosen and why.
- **Commands to move pipeline state into the database (`state_store.py census|import|export|prune`).** The pipeline does not read the database yet. **Do not run `import --apply` on a library you are using:** it deletes each state file once it is in the database, including `.dubtitles.done`, so episodes can be transcribed again. `census` only reads. `import` moves the per-episode state files into `STATE_DB`, `export` writes them back byte for byte, and `prune` drops entries whose video is gone. `import`, `export` and `prune` change nothing without `--apply`. Stop the container before `import --apply` or `export --apply`.

### Changed

- **For contributors.** `tools/name_accuracy.py` measures how many names are right in finished subtitles (#229); it ignores caption labels when scoring. With `pytest-xdist` installed (now in the dev extra), the tests run across CPU cores.

### Fixed

- **A deleted sidecar subtitle can be made again (#280).** Deleting the delivered subtitle while its `.dubtitles.done` stamp stays leaves the episode skipped as done. The episode's review page now says the subtitle is missing and offers **Make subtitle again**, which needs no transcription and no model call. It restores the stored `.dubtitles.delivered` copy. Episodes delivered before 0.5.3 have no copy, so the subtitle is rebuilt from stored data and your review decisions; if that data is missing or the result does not match the stamp, it is refused and nothing is written. Mux mode is unchanged.
- **A separate `OUTPUT_ROOT` is read and written at the right paths (#107).** The merge pass, generate, repair, glossary tools and review page now agree on where each file is. A cross-disk delivery keeps the file's owner and mode. Files left beside the video by the old behaviour are still read and are never silently deleted.
- **Glossary candidates for multi-word wiki pages and aliases (#166, #167).** A name that is one whole word of a longer page title or alias now offers that page, and character, place and organisation pages rank above disambiguation and episode pages.
- **`state_store.py` safety fixes.** It refuses links that lead to a network or FUSE filesystem or outside the library, checks a database's integrity before changing it, handles filenames that are not valid UTF-8, and `prune --apply` fails when the database is missing.

## 0.5.2 - 2026-12-27

`TRANSCRIBE_VERSION` (4) and `TEXT_VERSION` (12) are unchanged, so existing subtitles and stamps stay valid. Before you upgrade: a subtitle beside a replaced video, or one whose stamp was removed, is no longer delivered as current. It is held as `awaiting regeneration` until `generate.py` replaces it. A replaced video is transcribed again, for that one episode only. A sidecar with no stamp is rebuilt from stored words when they are usable (no GPU, nothing re-transcribed in bulk). When there are no usable words, the episode stays held, the log says `HELD`, and the status page says to remove the sidecar so the episode is transcribed again. Delivered libraries need no migration.

### Contract changes

- Added per-episode `.dubtitles.pending.json` pending-delivery marker. Existing stamps, `TRANSCRIBE_VERSION`, `TEXT_VERSION` and delivered libraries need no migration.

### Fixed

- **A person's wording is no longer refused for reading speed (#309).** A `correct` or `force` wording may exceed the reading-speed limit (`MAX_CPS`), because a correction has to say what the audio says; it ships verbatim on its card. Line length, line count and the card character limit still apply: a too-long wording is split across two cards when the card timing allows (without refusing the halves for reading speed, while still preferring a split that passes every limit), and otherwise the original stays and the refusal is recorded. Machine proposals and `accept` verdicts are unchanged.
- **The review server stops on SIGTERM (#311), including when it runs as PID 1.** A review-only container started with `--entrypoint python3 /app/review_server.py` has Python as PID 1, where the kernel drops a SIGTERM the process has no handler for, so it ignored the stop and waited out the whole grace period. `serve()` now installs SIGTERM/SIGINT handlers before startup work, stops accepting connections, lets a write already in its handler finish (bounded at 10 seconds), does not wait for idle or long-lived read connections, and exits 0. The shipped all-in-one container stops it cleanly in about a second and waits for that exit before PID 1 finishes.
- **An old subtitle is never republished as current (#279).** A sidecar beside a replaced video, a removed or stale stamp, or an old leftover newer than its stamp is no longer delivered and stamped as current. Freshly built or reworked subtitles carry a pending-delivery marker bound to the video's size and mtime; mux writes the stamp first and clears the marker after it, and any pass that sees a valid stamp clears a leftover marker so a later stamp removal cannot republish the subtitle. `generate.py` rebuilds an unstamped sidecar from stored words when they are usable (no GPU, nothing re-transcribed in bulk); when they are missing the episode is held visibly with `HELD` in the log and the reason and action (`remove the sidecar to re-transcribe`) on the status page. Review verdicts, `tools/reapply_glossary.py` and `tools/reopen_for_signs.py` still deliver exactly once, and `reapply_glossary.py` now removes a stale `.ass` that would otherwise win over the corrected `.srt`. A rework tool takes the marker's video identity from the old stamp or an existing marker and never guesses it from whatever video is present, so a second Apply after a replacement cannot bind old cards to the new video; with no recorded identity the episode stays held for a rebuild from stored words or a visible reason. A fresh marker that already matches the current video wins over an old stamp, so a rework run during the merge window cannot discard the replacement's fresh work and trigger a second transcription. `.dubtitles.words.json` now records the size and mtime of the video it was decoded from (`video_size`/`video_mtime`); a mismatch rejects the cache and re-transcribes that one episode instead of rebuilding a replacement from the old video's words. Words without a recorded identity (legacy files, or one half missing) are treated as unknown and stay usable, so upgrading never re-transcribes the library in bulk; the next fresh transcription records the identity. After our own mux replaces the video, it retargets a words cache whose recorded identity matched the pre-mux file to the muxed file, so a mux-mode library takes the CPU text replay at the next `TEXT_VERSION` bump; a foreign replacement still mismatches and is re-transcribed. `SKIP_IF_SRT=0` again forces a fresh transcription of an unverified `.srt` sidecar. Video paths checked for the words identity and pending marker are contained lexically under the episode's directory (symlinked libraries and videos keep working), and a words-identity refresh that cannot locate its output warns and never turns a completed mux into an error.
- **The effective-env report redacts URLs it cannot parse or rebuild instead of crashing or echoing credentials (#164).** A malformed or out-of-range port, a bracketed bad host, an empty host, or a URL-shaped value carrying user info without `scheme://` now yields `[unparseable url]`; plain non-URL values stay readable and no user name or password is reported.

## 0.5.1 - 2026-12-26

`TRANSCRIBE_VERSION` (4) and `TEXT_VERSION` (12) are unchanged, so existing subtitles and stamps stay valid.

### Contract changes

- Decision store (`$DECISIONS_DIR/<Show>.json`): verdict entries may carry `episode` and `line_start`, and one `(original, proposed)` pair can appear more than once. The newest applicable `at` timestamp wins among the rulings for a line; code that reads or writes `decisions` must match on episode and line start too, not replace entries by `(original, proposed)` alone.

### Fixed

- **The publisher no longer loses shows to ffmpeg reading the show list (#303).** The publisher's per-show loop runs its export with stdin closed, and its ffprobe/ffmpeg probes and extraction calls use `stdin=subprocess.DEVNULL`. Commands in shell `while read` loops that run media stages (`tools/publish_subtitles.sh`, `gen_loop.sh`) also no longer inherit the loop's stdin.
- **Rebuilding an episode keeps human review decisions (#305).** When the repair model proposes different wording for a line a reviewer already ruled on, a rebuild in that episode now ships the human outcome instead: the typed correction, the forced or accepted wording, or the original text after a rejection. The new wording is saved in the review queue as `verdict_stale_proposal` so the reviewer can see and rule on it (in the all-reasons view, not the default view). The newest dated ruling wins when a line has several; when rulings cannot be ordered or approved wording is missing, the original text stays and the line stays queued. When the model proposes different wording, a ruling applies only in the episode whose own review queue resolved that line, and a Shared lines ruling applies in the episodes and occurrences it lists. An exact match of the ruled `(original, proposed)` pair still applies across the show as before. New review decisions record their episode and the line start of each card they cover.
- **A correction too long for its card keeps the original and is flagged.** If a correction or other saved wording is too long for its card's timing and has no legal two-card split, the original text stays on screen. Cards the repair loop processes record `decision_unfittable` (default review view); cards skipped by repair (no fansub anchor, or an empty or unreachable model reply) record `verdict_unfittable` (all-reasons view).
- **After a rebuild on 0.5.0.** Upgrading does not change episodes already rebuilt on 0.5.0. Their `.dubtitles.done` stamp keeps them from being repaired again. To put your choices back in one, press **Apply decisions to this episode** on the 0.5.1 review page and wait for the merge pass. Apply drops the stamp and queues a rebuild, and `repair.py` then ships your saved rulings for the lines this episode's review queue still has marked resolved. If a line's queue row was reopened or superseded, save your verdict on that line again first. If the page reports that no rebuild was queued, queue the episode from the **Runs** page (that works unless the show folder was not found, which the Runs page refuses too). A ruling stored without an episode applies through a resolved queue row for its recorded `(original, proposal)` pair.

## 0.5.0 - 2026-12-25

The first release where a hosted speech service ships: Gemini, opt-in and off by default. Speech recognition stays on local faster-whisper unless you turn Gemini on, and `TRANSCRIBE_VERSION` (4) and `TEXT_VERSION` (12) are unchanged, so existing subtitles and stamps stay valid. If you turn Gemini on, read these first. Your episode audio is sent to Google, at about $0.07 per 22-minute episode at the paid-tier list price, and you set a short speech clip that the service must pass before any episode is sent. A monthly spending limit (default $5.00) refuses a request that would take the month over it, and the log says why. A failed hosted call writes no subtitle and the log says why; `ASR_FALLBACK_TO_LOCAL` (default off) transcribes with local faster-whisper instead. Episodes that already carry a `.dubtitles.done` stamp are not transcribed again when you switch backend, because the stamp records versions, size and modification time but not the backend. To redo one, delete its `.dubtitles.done` and both `.eng.dubtitles.ass` and `.eng.dubtitles.srt` if present (while `SKIP_IF_SRT` is at its default of `1`, either leftover file makes the sweep skip it). The review page also gains `Remove line`, which has no undo yet, a SQLite state store module lands that nothing calls yet, and the subtitle publisher now publishes sidecar episodes (a sidecar `.srt` goes out alone, with `files.ass` null in its manifest entry).

### Contract changes

- `TRANSCRIBE_VERSION` stays 4 and `TEXT_VERSION` stays 12.
- Added editable env var `ASR_FALLBACK_TO_LOCAL` (bool, default off, scope `gen`, applies `next_show`).
- `GET /api/status` episode objects now include `failure_reason` (string or `null`).
- Added the built-in hosted ASR provider name `gemini` (`gemini-transcribe-1`).
- `ASR_BACKEND`, `ASR_PROVIDER_TEST_CLIP` and `ASR_API_KEY_ENV` are now editable in Settings > Transcription.
- New editable setting `ASR_MONTHLY_LIMIT_USD` (float, default 5.0, minimum 0, scope `gen`, applies `next_show`).
- Added env var `STATE_DB` (default `$CONFIG_DIR/state.db`) read by `state_store.py`; the store refuses network/FUSE paths and corrupt or unknown-version databases with an error naming `STATE_DB`.
- `<stem>.dubtitles.crash.json` gains `consecutive_failures` and `retry_key` for hosted-provider failures; deleting the crash record clears the hosted retry cap.
- Public manifest entries for an episode whose delivered sidecar is `.srt` carry `files.ass` as `null` and only the `files.srt` record; mux and `.ass` sidecar deliveries keep both files (`files.srt` is null when the episode's `.dubtitles.conf.json` is unreadable).
- Manifest `status` gained the value `partially_reviewed`; `reviewed` is no longer written. Anything that reads manifest statuses must accept `partially_reviewed`.

### Added

- **Choose what happens when a hosted speech service fails.** A failed hosted call writes no subtitle and the log says why. The new editable setting `ASR_FALLBACK_TO_LOCAL` (default off) transcribes with local faster-whisper (`WHISPER_MODEL`, default `large-v3-turbo`) instead. The fallback is logged and recorded in the episode's `words.json` metadata (`fallback`) and QC sidecar (`asr_fallback`), and the transcript counts as local for the cache and QC. A different model is never used without the setting on, and local faster-whisper and audio.cpp behaviour is unchanged.
- **Gemini as an opt-in hosted speech provider.** Set `ASR_BACKEND=gemini` in Settings > Transcription (with `GEMINI_API_KEY`, or the variable named by `ASR_API_KEY_ENV`, and a short speech clip in `ASR_PROVIDER_TEST_CLIP`) to transcribe episodes with Google's `gemini-transcribe-1` through the normal pipeline. Audio is sent to Google in silence-cut chunks, with no custom vocabulary (a word list disables word timestamps) and word timestamps required. The setting states that episode audio is sent to Google and that the paid-tier list price is about $0.07 per 22-minute episode; billed cost goes to the monthly spending ledger. A reply that loops, is cut off, or is empty for audio that has speech is refused, so nothing wrong is written (one short final piece is the exception, see the end-of-episode entry below). Gemini is never the default.
- **Monthly spending limit for hosted speech services.** `ASR_MONTHLY_LIMIT_USD` is editable in Settings (default $5.00; set 0 to turn it off). Every hosted request, including the setup test clip, reserves its estimated cost in a persistent monthly ledger under `CONFIG_DIR` before it is sent, and a request that would take the month's estimated spend over the limit is refused and the log says why. A provider with no known price is refused while the limit is on, and the error says to set `ASR_MONTHLY_LIMIT_USD=0` to use it. Before a sweep the builder logs the estimated cost and how many episodes fit under the limit. Local faster-whisper and audio.cpp do not use the ledger.
- **Review: remove a subtitle line.** A `Remove line` verdict with an optional reason (lyrics, unintelligible, not speech) and free note removes that line from the rebuilt subtitles for that episode only, keeps the reason in the audit trail and never touches the same text elsewhere. There is no undo for it in the review page yet (tracked as #251), so remove only lines you are sure about. Removing one occurrence of a repeated line keeps the review question open for identical occurrences still in the episode.
- **Core SQLite state store module (`state_store.py`), not wired into the pipeline yet.** Implements schema version 1 (`episodes`, `artifacts` with `live`/`parked` slots for the twelve sidecar kinds, `unresolved`, `spend_entries`, `episode_leases`) with NFC library-root-relative keys, single-transaction park/unpark, concurrent writes under WAL with `BEGIN IMMEDIATE` and `busy_timeout`, online backups verified by `integrity_check`, and a small CLI skeleton (`init`, `backup`). A fresh stdlib reimplementation credited to SaxxyToo/DubTitlerr (GPL-3.0). While no pipeline module imports it, no existing behaviour changes.

### Changed

- **Gemini skipped-tag and token logging.** Each Gemini chunk now logs its number of timed words, every numeric `usageMetadata` field (including `candidatesTokenCount`), and every ignored bracketed non-speech tag with API keys redacted before the tag text is truncated. This includes chunks whose reply is then refused (truncation, loop, missing-word or untimed reply), so a supervised run shows what the word check skipped and how tokens were counted without exposing the key.

### Fixed

- **Gemini billing gaps and dropped words.** Each Gemini request now caps the length of the reply, so one looped reply can overshoot the monthly limit by only cents. Billed usage from chunks already answered is recorded when a later chunk fails with a network error or timeout. A reply whose text contains words missing from the timed `words` list is refused as a partial transcript instead of silently dropping those words from the subtitle.
- **Bracketed speech can no longer be hidden from Gemini's word check.** Only a short explicit list of non-speech tags (music, laughter, applause, sighs, coughs, and similar) is ignored in `[...]`, `(...)`, `{...}` and `<...>` forms; any other bracketed or angle-bracketed text must be present in `words[]` or the chunk is refused like any other missing word. A failure inside the chunk diagnostic log can no longer raise or change a billed chunk's outcome, and the no-candidates log line and final key redaction are pinned by tests.
- **Publish never commits a killed export's temp file.** Before staging, `publish_subtitles.sh` removes only temp names our exporters and README renderer can leave anywhere in the subtitle checkout (including `manifest/` and the non-hidden `README.md.<random>.tmp` atomic-write name) and stages with a `*.tmp` / `.dubtitlerr-extract-*` exclusion as a second guard. Real published files and unrelated files are left untouched.
- A `Remove line` verdict applies only to the exact line it was made on: matching normalised text and a start within 0.25 s, and only when that picks a single card; ambiguous or larger shifts delete nothing and surface the removal as needing a decision again, reopening its review queue entry so the line is held and shown in the inbox unless a human decision (accept, reject, correct, force) or a superseded note already settles that pair. Verdicts on a repeated line's twin no longer clear the other occurrence's removal. The single-verdict `/api/decide` route forwards `line_start` and rejects a non-numeric one instead of dropping it, and an omitted `line_start` targets the first occurrence not already removed.
- **Gemini lines at the end of an episode.** A final audio piece of at most 30 seconds that cannot be folded into the previous chunk and returns an empty transcript is accepted and logged instead of failing the whole episode, with its billed cost still recorded (the fold rule is in the Gemini fold entry below). An empty reply for a longer trailing chunk or a normal speech chunk is still refused.
- **Gemini non-speech tags and refused-tag detail.** Common dub non-speech tags such as `[screams]`, `[grunts]`, `[panting]`, `[crying]`, `[explosion]`, `[gunshot]`, `[thunder]`, `[whispering]`, `[foreign language]`, `[music continues]` and `[clapping]` no longer refuse a chunk as missing dialogue, and a word-check refusal for an unlisted bracketed tag names the first offending tag, redacted and shortened.
- **Gemini folds a short last chunk and warns when the tail is dropped.** A final audio piece of up to 300 seconds is folded into the previous chunk when the two together fit Gemini's 15-minute request limit, so an ending song is usually not sent alone. When the last chunk's final timed word ends well before its audio while the remainder still carries speech, the provider logs a "tail may be missing" warning and the episode still completes.
- **Hosted speech stops re-billing an episode that keeps failing.** `generate.py` counts consecutive hosted-provider failures per episode, keyed by the video (size and mtime) and the speech settings (provider/model, prompt, audio filter, compute/beam and API key variable name). After three failures that may have billed, the episode is skipped on later sweeps, the transcribe stage detail on the Status dashboard says it is paused and names the `<stem>.dubtitles.crash.json` to delete to retry, and any changed video or speech setting starts the count over. A hosted result whose provider reports no cost (`cost_usd=None`) also counts as billed unless the episode fell back to local transcription; an explicit `0.0` cost does not. Spending-limit refusals and unreachable-service or pre-request failures that billed nothing do not count as strikes. Local transcription behaviour is unchanged.
- **The subtitle publisher reaches sidecar episodes and confirmed reviews, and never publishes a stale embedded track.** `tools/export_subtitles.py` now chooses each episode's source from its stamp's recorded delivery mode rather than the publisher's own `OUTPUT_MODE`: a `sidecar` stamp publishes from its delivered sidecar (validated by recorded name, size and mtime) and never extracts from the video; a missing or rewritten sidecar skips the episode instead of falling back to an older embedded track. Sidecar corrections republish because the source fingerprint includes the delivered sidecar's recorded identity. A delivered `.srt` sidecar is published as the `.srt` alone. A missing or unreadable stamp at export time also fails closed rather than extracting the embedded track, and the delivered sidecar is opened with `O_NOFOLLOW` and verified with `fstat` against the stamp's recorded size and mtime so a symlink or late replacement is refused. Stamps carrying any `origin` field (for example `origin: "shared"` for subtitles downloaded from the public repo) are skipped and never exported as this install's own work. Review status is recomputed from the decision store even when the subtitle bytes are unchanged, so a confirmed review updates the manifest without re-extracting. Stamps stale in a tier, describing a changed video, or absent remain skipped, and existing manifest entries whose files still exist remain retained.
- **Published episodes are partially reviewed, never marked complete.** An episode with any line a human has judged is published as `partially_reviewed`, any other as `unreviewed`, and an old `reviewed` value is downgraded when the episode is exported again. The README table of a subtitles repository counts partially reviewed episodes separately.
- **Videos with upper-case extensions (`.MKV`, `.Mp4`) are now processed (#278, #282).** Such an episode is delivered, stamped and published like one with a lower-case extension. Manual mux on a case-insensitive mount can no longer delete the freshly muxed video.
- **Apply now queues the rebuild (#261).** Pressing Apply on the review page re-opens that episode and queues its rebuild, as the page says. The page reports a queued rebuild only when one was made. Episodes left waiting by an earlier Apply are queued with `docker compose exec dubtitlerr python3 review_apply.py --pickup-waiting <root> --apply`, which you need when `LIBRARY_SWEEP` is off; with it on, the next sweep delivers them.

### Known issues

- Gemini may log "the tail may be missing" for an episode's last chunk. It often fires on ending songs and other non-dialogue audio, so treat it as a prompt to look, not as a fault; the episode still completes.
- An old subtitle can be delivered as current after a video is replaced or its completion stamp is removed ([#279](https://github.com/XenaRathon/DubTitlerr/issues/279); a fix is planned for a patch release).

## 0.4.8 - 2026-12-24

A patch release on 0.4.7. The review page now says why a save was refused and takes you to the line that blocks it, and an episode no longer fails when word times run past the end of the audio. If you run the subtitle publisher, there is one step to take: it now writes the shared `.ass` files compressed as `.ass.xz`, and the converter has to run once on your existing checkout before the next publish. The release also adds the groundwork for hosted speech providers (none ships, and `ASR_BACKEND` now refuses a name it does not know) and a Google Cloud Speech-to-Text entrant for the developer bake-off tool. `TRANSCRIBE_VERSION` stays 4 and `TEXT_VERSION` stays 12, so existing subtitles and stamps stay valid.

### Contract changes

- Added env vars `ASR_PROVIDER_TEST_CLIP` (default empty) and `ASR_API_KEY_ENV` (default empty).
- `ASR_BACKEND` now accepts a registered hosted provider name as well as the built-in faster-whisper (`faster-whisper`, `whisper`) and audio.cpp aliases; an unknown or unregistered value is refused with a clear error instead of falling back to faster-whisper.
- The public subtitle export now writes `<Episode>.ass.xz` instead of `<Episode>.ass`; `.srt` stays plain. Manifest entries gain a `files` object with `ass` (`path`, `sha256`, `uncompressed_sha256`) and `srt` (`path`, `sha256`).
- Added the opt-in `gcp:` bake-off entrants; the tool reads `GOOGLE_APPLICATION_CREDENTIALS`, `GCP_PROJECT_ID`, `GCP_STT_LOCATION` and `GCS_BUCKET` and has no pipeline dependency or new app setting.

### Added

- **Hosted speech-provider seam.** `ASR_BACKEND` can select a registered hosted speech provider; providers implement one interface, verify word timestamps on a short test clip before episode audio is sent, expose a per-request cost and pre-request hook, and surface failures as one typed error without falling back to another model. A passing clip check is cached under CONFIG_DIR (never GLOSSARY_DIR) by provider, clip content hash and decoder identity so later sweeps do not resend it; the first untimed episode result drops that cached pass and stops the show with exit 2 instead of re-billing episodes. A legitimately empty episode transcript is committed once like the local backends rather than retried every sweep.
- **Google Cloud Speech-to-Text V2 entrant for the ASR bake-off.** `--models gcp:chirp_2` and `gcp:chirp_3` transcribe through regional `BatchRecognize` from Cloud Storage after uploading mono 16 kHz FLAC, split long `chirp_3` audio at quiet gaps with offset shifting, can send the show's glossary as speech-adaptation phrase hints (`--gcp-arm glossary`), derive cues from `reflow.py` and write `.srt` files with `--gcp-srt-dir`, report cue counts and unknown confidence, print a cost estimate and enforce `--gcp-max-usd`, resume finished files from cache, and take `--cleanup` to remove uploaded objects.

### Changed

- **Shared subtitles store `.ass` compressed.** The publisher writes deterministic `.ass.xz` (stdlib lzma) beside the readable `.srt`, and every manifest entry records both files plus the compressed and uncompressed `.ass` hashes. `tools/compress_subtitles.py --repo <checkout>` converts an existing checkout, verifies every compressed file round-trips to the original bytes before removing the original, updates manifests and the README with how to get a readable `.ass`, and reports the largest output file against GitHub's 100 MB limit. When upgrading an existing publisher, run the converter on the server's subtitles checkout as part of the upgrade (before the next publish) so the repository does not mix re-exported `.ass.xz` files with legacy `.ass` files under an outdated README; the exporter and converter also sweep leftover temp files at the start of a run.
- **Review UI polish.** The inbox episode pill now counts every undecided line in the episode, dashboard rows stack as readable cards on phones, and Inter is self-hosted as Latin woff2 for body text.

### Fixed

- **Export temp file is never published.** Extraction uses a private temporary directory in the OS temp area, outside the output checkout, so a hard kill mid-extraction leaves no new file at all in the published tree for `publish_subtitles.sh` to commit; final `.ass.xz`/`.srt` writes stay atomic and older leftover temps are still swept on the next run.
- Long "stale since" badges on the Runs page wrap on phone widths instead of widening the page.
- **Refused review saves explain at the Save button and lead to the blocking line.** A client-side refusal (a correction cleared to invisible text) or a server-side refusal (a rejected entry) now shows the reason in the sticky save bar next to Save, clears any filter hiding the line, selects it and brings it into view, and keeps every staged choice. The save bar stays visible while scrolling the review evidence, including on phone width.
- **Word times past the end of the audio no longer crash an episode.** Reflow clamps out-of-range word timestamps into the media duration without dropping, changing or reordering words, so every card ends inside the audio instead of raising `CascadeInfeasible`. When a clamped tail is squeezed so trailing cards cannot fit, only the trailing cards are merged from the end (never earlier cards); a genuine in-range infeasible cascade still raises. A lone clamped tail word is revealed at most one `MIN_DUR` before the audio end rather than seconds early.

### Removed

- Removed the stale "Review workspace v0.1" sidebar footer and its unused version badge style.

## 0.4.7 - 2026-12-23

A patch release on 0.4.6. The review web UI is restyled to match dubtitlerr.com, with the same controls. With the audio.cpp backend (opt-in), a silent chunk no longer fails the whole episode, and the web UI and tooling dependencies are updated. It also adds, for later use, the code that checks and merges community glossaries; nothing in the app calls it yet, so there is no in-app download. No upgrade steps are needed: `TRANSCRIBE_VERSION` stays 4, `TEXT_VERSION` stays 12, and existing output and stamps stay valid.

### Contract changes

- None.

### Added

- **Community glossary validation and additive merge, not yet used by the app** (#197). `community_glossary.py` validates untrusted shared glossary files with the editor's term rules and the wiki URL guards, merges only missing names, phrases, fixes and settings without overwriting local values or review state, and prepares a share copy that drops ordinary single-word names unless they are verified or curated. No route, setting or screen calls it yet, so glossaries still reach a library only by being copied into the glossary folder.
- **Docs drift checks run on pull requests** (#196). The new `docs-drift` workflow runs `scripts/check_docs_drift.py` against shallow clones of the public site and subtitles repositories whenever docs, the checker, or the per-editor rule copies change; release PRs are skipped until the site is updated. No secrets are used and the job is read-only.

### Changed

- **Review web UI restyled to the dubtitlerr.com look** (#198). Every page (sign-in, inbox, episode review, shared lines, dashboard, glossary, runs, settings) uses the site's dark indigo palette, Space Grotesk and Space Mono fonts served from the app itself with no outside requests, a frosted top bar and the DubTitlerr logo with a Beta pill. It adds no new controls: the audio player keeps its native controls, and the pending counts and removed-word counts shown are real. The original-transcript label now reads "Raw transcript".
- **Dependency updates** (#187, #188, #189). The web UI build moves `svelte` to 5.61.1 and `@lucide/svelte` to 1.94.0 (plus dev tooling `vite`, `prettier`, `svelte-check`, `typescript-eslint`, `@playwright/test`); the dev linter `ruff` moves to 0.17.8; CI's OSV scan action moves to v2.8.0. No Python runtime dependency changes.

### Fixed

- **audio.cpp backend no longer fails an episode on a silent chunk** (#195). A silent chunk or file (empty transcript, no words JSON) yields zero segments instead of failing the run, later chunk timestamps stay unchanged, and the log reports how many chunks were silent. Missing output for a request that produced text or had no empty-transcript evidence still fails, and exit-0 missing-output failures are no longer misreported as GPU errors.
- **Developer tool: the Fish OpenRouter route no longer sends fields the service rejects** (#194). The OpenRouter request now omits `diarize` and `keyterms[]`, so verbose_json word timestamps come back instead of falling back to plain text. `--fish-arm glossary` with a namespaced OpenRouter id is now `NOT RUN` before any request and points to the bare direct id `fish:transcribe-2-pro`, which still sends keyterms. The Fish OpenRouter cache key is versioned so text-only chunks and episodes from the old request shape are not reused; other entrants' caches stay valid.

## 0.4.6 - 2026-12-22

A patch release on 0.4.5. It sends fewer lines to the repair stage, because English contractions and possessives no longer look like unknown names, and adds two speech-model entrants to the developer-only bake-off tool. No upgrade steps are needed: `TRANSCRIBE_VERSION` stays 4, `TEXT_VERSION` stays 12, and existing output and stamps stay valid.

### Contract changes

- None.

### Added

- **Developer tool: Fish Transcribe 2 Pro entrant for the ASR bake-off.** `--models fish:<model>` runs Fish's hosted speech-to-text model through the shared API transport (OpenRouter for namespaced ids, Fish's own `/v1/asr` for bare ids), with `--fish-arm none|glossary` keyterm arms fitted to Fish's documented limits, word timestamps, tag-stripped scoring with raw tagged text and speaker turns kept for later speaker scoring, and explicit `confidence_source: none`.
- **Developer tool: CrisperWhisper 2.0 entrant and Distil-Whisper large-v3.5 routing in the ASR bake-off.** `nyralabs/CrisperWhisper2.0_*` runs on the `crisperwhisper` transformers backend in its own venv with `--crisper-mode verbatim|intended` (default `intended`), no hotwords, the package longform path, word timestamps, carried word confidence or explicit `confidence_source: none`, and tag-stripped scoring; its weights and outputs are non-commercial only, and `distil-large-v3.5` is documented as the faster-whisper id.

### Fixed

- **Repair sends fewer lines: English contractions and possessives are not unknown names.** `glossary.name_suspect` no longer treats common contractions such as `It's`, `That's`, `You're`, `I'll`, `Let's`, `He's`, `We've`, `Don't`, `Aren't`, `Won't` and `Can't`, or possessives of English words and exact glossary names such as `Gyro's`, as unknown proper names; apostrophe names such as `O'Brien` and possessives of unknown names such as `Zorblax's` are still flagged, so the repair stage is sent fewer lines. This was measured as line selection only, with no repair model run (664 of 3,645 cards selected in the study, against 1,150 before). Output and stamps are unchanged.

## 0.4.5 - 2026-12-19

A patch release on 0.4.4. It adds the Scryer webhook receiver and makes unknown ASR confidence explicit instead of a silent 0.0/1.0 default. No upgrade steps are needed: `TRANSCRIBE_VERSION` stays 4, `TEXT_VERSION` stays 12, and existing faster-whisper `words.json` caches and output stay valid.

### Contract changes

- **Speech confidence metadata.** `words.json` now records `backend`, `confidence_source` (`whisper`, `partial` or `none`) and `confidence_missing_fields`, plus `audiocpp_model` and `audiocpp_family` for audio.cpp. Non-Whisper `words.json` and `conf.json` confidence values can be `null` when unknown. A pre-change audio.cpp `words.json` cache (no confidence metadata) is read as unknown confidence: its placeholder `prob`/`no_speech_prob` values become `null` and its transcript is kept without retranscribing. Existing Whisper `words.json` caches stay valid and unchanged.
- **New public webhook route.** `POST /api/webhook/scryer` accepts Scryer's webhook notification plugin (`?token=`, or `X-Webhook-Token` for relays), listed next to the Sonarr and Radarr routes in the route-role table. Scryer's `import_complete` queues a Download, or an Upgrade when `import.upgrade` is true; `upgrade` queues an Upgrade.
- **Webhook payload handling changed on all three routes.** Unusable payloads return `200 ignored` with reason `unusable payload`, failed queue writes return `500` with `queue unavailable`, and deeply nested JSON returns `400`. Those guard and queue-failure log lines name only the source and exception class name.

### Added

- **Scryer webhook receiver.** `POST /api/webhook/scryer` accepts Scryer's `import_complete` and `upgrade` notifications and queues Download or Upgrade requests through the same queue, validation, dedup and path confinement as Sonarr and Radarr. Scryer authenticates with `?token=` because its plugin cannot send headers; ignored Scryer events return 200 and log one line with the event type and reason. Hand-written fixtures live under `tests/fixtures/webhooks/`.

### Changed

- **Unknown ASR confidence is explicit instead of a silent 0.0/1.0 default.** `asr_result.py` adds an `ASRResult` with a required `confidence_source` (`whisper`, `partial` or `none`), and the faster-whisper and audio.cpp adapters carry a confidence source. audio.cpp keeps missing confidence as `null` rather than treating it as full confidence; the faster-whisper path keeps its legacy coercion of a 0.0 or missing word probability to 1.0, so Whisper cards, `conf.json`, repair targets and low-confidence flags stay byte-identical. Downstream reflow, the hallucination gate, repair and the SRT/conf summary treat unknown as unknown: a missing `no_speech_prob` no longer excludes a card from repair, a missing average logprob is not treated as low or confident, and unknown cards are logged once per episode with the backend and missing fields and counted as `unknown-conf`/`unknown_conf` in the summary, QC and lastrun. `decoder_identity()` now records the backend (and the audio.cpp model and family).
- **Release notes: a `### Contract changes` section comes first in every folded release, and fragments can hold more than one section.** `scripts/changelog_fold.py` places `### Contract changes` at the top of the new release section, writing `- None.` when no fragment supplies one; the agent guide, fragment README and CONTRIBUTING describe the multi-heading fragment and Contract changes rules.
- **Developer tools: unknown confidence is reported, not counted as clean.** `model_bakeoff.py` skips unknown segment confidence in its statistics and prints `unknown_conf` (and writes `unknown_confidence_segments` in JSON); `timing_compare.py` puts cards with a missing or `null` `no_speech_prob`/`avg_logprob` into a separate `unknown` bucket; `glossary_asr_bakeoff.py` keeps a real `0.0` word probability, writes unknown confidence as `null`, and records each run's `confidence_source` in its words file.

### Fixed

- **Webhook receiver fail-closed handling.** Deeply nested JSON returns 400, Scryer overlong season/episode digit groups are ignored as missing episode numbers, unusable payload fields on any webhook route return 200 ignored, and failed queue writes return 500 queue unavailable; guard and queue-failure log lines name only the source and exception class.

## 0.4.4 - 2026-12-18

A patch release on 0.4.3. It adds optional decision-model providers and measured guidance for choosing models; the default speech model and sidecar output are unchanged. The shipped decision-model default (`inception/mercury-decide:free`) was withdrawn by OpenRouter (HTTP 404) and removed, so `VERIFY_DECISION_MODEL` has no default and verification needs a chosen provider (see the [Choosing a model](https://github.com/XenaRathon/DubTitlerr/wiki/Choosing-a-Model) page).

### Added

- **Celeris as a production glossary decision provider.** Set `VERIFY_DECISION_MODEL=celeris-1.1-decision` (or configure a decision Connection with Celeris's URL and `celeris-1.1-decision`) and verification uses Celeris's OpenAI Decisions API with the key named by `CELERIS_API_KEY` by default. Verify uses the rule-explicit wording from the bake-off for Celeris only; OpenRouter and CommandCode keep the v1 wording. The decision Connection accepts the Celeris host over https.
- **Local llama.cpp decision provider.** Set `VERIFY_DECISION_PROVIDER=local` with `VERIFY_DECISION_MODEL` and `VERIFY_DECISION_URL` (or configure a `local` decision Connection) to send the documented `POST /v1/systemone` request to a self-hosted llama.cpp decision server. It uses plain v1 verify framing, accepts https to any host or plain http only to a loopback or private-network address (bad ports are refused), and sends the optional bearer key named by `LOCAL_DECISION_API_KEY` only when that variable is set. The bake-off gains a `local-decision` arm with `GLOSSARY_BAKEOFF_LOCAL_DECISION_URL` / `_MODEL` overrides.
- **Developer tool: rule-explicit `@rule` framing in the glossary bake-off.** `tools/glossary_bakeoff.py run --arm <choice decision arm>@rule` (for example `celeris@rule`, `jev@rule`) asks the v1 verify question with a frozen rule instruction; it is refused for Span and non-decision arms, skips acquire items, and its rows carry the full arm name and `"framing": "rule"`.
- **Developer tool: name-level scoring in the repair bake-off.** `tools/bakeoff.py --name-score DIR --glossary FILE` rescores an existing run directory offline, reporting fixed, broken, inserted, missed, unchanged-correct and net glossary-name counts per arm in markdown and JSON (optional per-line detail), with no model calls.
- **Docs: "Choosing a model" wiki page.** One page for choosing the speech, repair and decision models, with the bake-off numbers, the rule-explicit decision question, each provider's key variable, and why no hosted model is chosen by default.
- **Docs drift checker and documentation skill.** `scripts/check_docs_drift.py` checks versions, the quickstart, sidecar wording, experimental labels, issue-template examples and other cross-surface facts; `skills/dubtitlerr-documentation/` holds the canonical facts and release checklist.

### Changed

- **Changelog fragments for pull requests.** User-visible changes now add a `changelog.d/<slug>.md` fragment instead of editing `CHANGELOG.md`; `scripts/changelog_fold.py` folds the fragments and the `[Unreleased]` section into the dated release section. CONTRIBUTING, the pull request template and the agent guide point at fragments.
- **Docs: README, wiki Home, CONTRIBUTING and wording.** The README puts the install path before the opt-in setups, adds [CONTRIBUTING.md](CONTRIBUTING.md), and its What's new is pointer-sized; wiki Home's What's new matches, and its Roadmap starts with Scryer compatibility, a state database and a download-first community. The 0.4.3 documentation wording pass is included.
- **Docs: name-level and three-source repair results on the "Choosing a model" page.** The repair section now reports WER and glossary-name results for Frieren, Fire Force and One Piece, explains both lenses, and names `tools/bakeoff.py --name-score`.
- **Dependency updates.** GitHub Actions are updated to `actions/checkout` v7.0.1, `actions/setup-python` v7.1.0, `actions/setup-node` v7.2.0 and `google/osv-scanner-action` v2.7.1. The optional Cohere bake-off requirements raise `transformers[torch,audio]` from `>=5.27.0` to `>=5.27.1`; the runtime dependencies are unchanged.

### Fixed

- **The shipped decision-model default was withdrawn.** OpenRouter withdrew `inception/mercury-decide:free` (HTTP 404), so it has been removed from the decision allow-list and the bake-off arms. `VERIFY_DECISION_MODEL` has no default and verification needs a chosen provider or decision Connection (see the [Choosing a model](https://github.com/XenaRathon/DubTitlerr/wiki/Choosing-a-Model) page).
- **Docs: stale text and agent notes.** AGENTS.md and the per-editor copies regenerated from it now describe the sidecar default with mux as opt-in, drop the retired Jules instructions, and are rewritten for agent readers with the same rules and facts; the wiki Home page, `.env.example`, the README Quickstart and the bug report form no longer describe pre-0.4.0 behaviour or pin ageing examples.

## 0.4.3 - 2026-12-17

A patch release on 0.4.2. Two opt-in features for people with unusual setups, and no upgrade notes: both are off by default, nothing in 0.4.3 changes where your files go or bumps `TEXT_VERSION`, and the default speech model is unchanged (faster-whisper `large-v3-turbo`, int8, beam 7). The rest is developer tooling for comparing speech and glossary models that a normal install never runs.

### Added

- **Experimental audio.cpp backend for transcription.** `ASR_BACKEND=audiocpp` (aliases `audio.cpp` and `cohere`) transcribes with Cohere Transcribe 2 through the `audiocpp_cli` binary instead of faster-whisper. The image does not ship that binary, so you supply it and a GGUF model (`AUDIOCPP_MODEL`, default `MODEL_DIR/cohere-transcribe-2.gguf`). `AUDIOCPP_CLI_BIN`, `AUDIOCPP_FAMILY`, `AUDIOCPP_BACKEND`, `AUDIOCPP_SAMPLE_RATE`, `AUDIOCPP_CHUNK_BATCH`, `AUDIOCPP_CLI_TIMEOUT` and `AUDIOCPP_EXTRA_ARGS` configure the CLI. `AUDIOCPP_BATCH_SIZE` (default `4`, range 1 to 64) sends that many episodes through one `audiocpp_cli` call and extracts the next batch's audio while the current one runs; `1` turns batching off. The log names the backend, the model path and the batch size at the start of a pass. It is experimental and not the tested default; the speech-model bake-off still uses faster-whisper. Switching backends does not redo episodes that already have a `.dubtitles.done` stamp. Contributed by an outside contributor.
- **Opt-in remote ffmpeg over SSH.** `FFMPEG_SSH=1` runs `ffmpeg` on the machine that holds the files and streams only the audio or subtitle result back, which helps when a library sits on an sshfs mount and decoding through the mount is slow. Map paths with `FFMPEG_SSH_MAP` (`local=host:remote`), with `FFMPEG_SSH_HOST` plus `FFMPEG_SSH_LOCAL_PREFIX` and `FFMPEG_SSH_REMOTE_PREFIX`, or let `/proc/mounts` sshfs entries supply them; the longest matching prefix wins. `FFMPEG_SSH_CONNECT_TIMEOUT` (default 15 seconds) is ssh's connect timeout. It is off by default and does not detect sshfs on its own. The remote host needs `ffmpeg` and has to be one you trust; host-key checking stays in your ssh config. SSH use and every fallback to local ffmpeg are logged. This is not part of the Docker image's tested path. Contributed by an outside contributor.
- **Developer tool: the Celeris decision arm in the glossary bake-off.** `tools/glossary_bakeoff.py run --arm celeris` (and `celeris@v2`) runs `celeris-1.1-decision` next to `jev` on the same items, with the key in `CELERIS_API_KEY` and no fallback to another provider. A 429 streak stops the run through the existing breaker (exit 3), and a 402 stops it cleanly at that row (exit 4). The score report now adds tokens in and out per arm, an estimated cost where a price is known, and latency. `--explain` is opt-in for the Celeris arms: it asks for one sentence per answer, stores it (capped at 500 characters, control characters removed) on the row, keeps the answer if the reply has no explanation, and is refused for other arms. Plain and explain runs need separate results files.
- **Developer tool: refreshed OpenRouter decision arms.** New arms `pplx-decider-1.3-free`, `pplx-decider-1.2` and `jev-openrouter`. `mercury-decide` and `pplx-decider` stay selectable and their old results still score, but they are marked retired: a run says so up front and stops at the first HTTP 404 (exit 5) instead of retrying a dead model id for every item.
- **Developer tool: a CC-track answer key.** `tools/glossary_cc_key.py derive` builds gold labels for one show's verify items from an English closed-caption track you supply by path, and writes anything it cannot decide to an unsure file with the reason. `score` then reports correct, wrong-title, missed and over-matched picks per arm with Wilson 95% intervals; failed or missing rows count as misses. The glossary bake-off plan (`docs/glossary-bakeoff/PLAN.md`) describes the arms and the key.

### Fixed

- **Developer tool: the Gemini `gemini-transcribe-1` repetition loop is detected and retried.** A chunk response that did not finish normally and repeats one line six or more times now fails by name (`repetition loop: <line> repeated <n> times (finishReason <reason>, <tokens> output tokens)`) instead of reporting only `MAX_TOKENS`. The timing arm retries the chunk once, starting 5 seconds earlier and under its own cache offsets, and trims the overlap so no words are counted twice; the vocab arm does not retry. A response that ends normally and repeats a line is a chant in the audio and parses as before. The original looping response is kept under `failed/`. This closes [#140](https://github.com/XenaRathon/DubTitlerr/issues/140), which the 0.4.2 docs listed as a known issue.

## 0.4.2 - 2026-12-16

A patch release on 0.4.1. The one change a running install can notice is in how glossary tools fetch wikis: they are stricter about which addresses they will contact, and `WIKI_HOST_ALLOW=*` is a new opt-in. A new `glossary_audit.py` reports junk names. Everything else is developer tooling for comparing speech models (`tools/asr_bakeoff.py`, `tools/separate_vocals.py`) that a normal install never runs. There are no upgrade notes: nothing in 0.4.2 changes where your files go, bumps `TEXT_VERSION`, or needs a setting changed first.

### Added

- **`glossary_audit.py` reports junk names in a glossary.** `python3 glossary_audit.py [--fix] <glossary.json>...` lists names that an older intake left in `names` and says which rule flagged each: a junk flag from verify, or a capitalised ordinary word with no exact wiki page. A name that has an exact page on the show's wiki is never reported. Without `--fix` it only reports; with `--fix` it removes the reported names, writes atomically and keeps a `.bak` beside the file. If no wiki titles are cached it removes nothing and lists the names as unevaluated, and it never fetches the wiki itself. It reads the wiki cache (`WIKI_CACHE_DIR`), no stage runs it and the image does not contain it, so run it from a source checkout. Page URLs are refused by the `wiki_scope` validator and normalized to `api.php` by the per-show `wiki` field. Ported from the SaxxyToo fork. Thank you, SaxxyToo.
- **`WIKI_HOST_ALLOW=*` lets glossary tools use any public https MediaWiki.** The default list is unchanged (`fandom.com`, `bulbapedia.bulbagarden.net`, plus whatever `WIKI_HOST_ALLOW` names). With `*`, the host is resolved, every address must be public, and the connection is pinned to the address that was checked. Arc probing still only tries Fandom.
- **Developer tool: more entrants and a richer report in `tools/asr_bakeoff.py`.**
  - An IBM Granite Speech 4.1 2B Plus entrant: two documented prompt passes per 3.5 minute chunk, an optional glossary keyword arm (`--granite-biasing glossary`), and no-punctuation scoring.
  - A `moss:<model>` entrant for a MOSS-Transcribe-Diarize server that you run yourself (SGLang or vLLM) over the OpenAI-compatible transcription endpoint. Flags: `--moss-base` (default `http://localhost:8000`), `--moss-key-env` (default `MOSS_API_KEY`; unset or empty sends no key), `--moss-chunk-s` (default 600) and `--moss-max-new-tokens` (default 65536). It reads `verbose_json` speaker segments where the server returns them and otherwise the model's `[start][Sxx]text[end]` spans. Speaker ids restart in every chunk, and the report says so.
  - Every report now carries an `env` block (Python, OS, package versions, CUDA, GPU), and a merged `--report-only` report flags the same package at different versions across its inputs in one line. It records no environment variables, host names, user names or paths.
  - The Gemini entrant sends `generationConfig.maxOutputTokens` (`--gemini-max-output-tokens`, default 262144, logged and recorded in the report). When a response does not end normally, its `finishReason`, `usageMetadata` and text are written to `<cache dir>/failed/<episode>-chunk<N>-<UTC timestamp>.json`, the chunk is not cached, and a rerun retries it.

### Changed

- **Glossary wiki fetches are stricter.** Every wiki URL, and every redirect hop, must be https on port 443, with no user name or password and no IP-address host, and must end in `api.php` (a path such as `/w/api.php` is kept). A fetch that fails part way, or that returns an API error or a reply of the wrong shape, stores and caches nothing, so a term is never marked verified because a fetch broke. The `WIKI_HOST_ALLOW` description in Settings now says that `*` is allowed.

### Fixed

- **Developer tool: bake-off scores no longer count tags as words.** `tools/asr_bakeoff.py` strips speaker and sound-cue tags (`<|...|>`, `[...]`, `(...)`) from hypothesis text before it scores word error rate, and records `scoring_strips_tags: true` in the report. A real word inside parentheses is lost too, which is the accepted cost. This corrects the scores of any entrant that emits such tags: one scored 46.85% before the fix and 18.87% after.
- **Developer tool: bake-off fault handling.** A fatal CUDA error inside the Cohere aligner is reported once and no longer wrapped twice. An alignment class count that cannot be read now turns the aligner off once, with a logged line. A fatal entrant's report label matches its normal label, so a later report for the same model merges with it.
- **Developer tool: chunked vocal separation.** `tools/separate_vocals.py` pads or trims a window's stem back to the planned length when the 44.1 kHz round trip leaves it a few frames off, and logs one line per episode, instead of failing the episode. A larger mismatch still fails. CPU and CUDA runs share one cache file on purpose, and that is now documented.

## 0.4.1 - 2026-12-15

A patch release on 0.4.0. It adds an optional publish gate that checks a subtitle before it is delivered, fixes possessive names such as `Freeran's`, and extends the optional tools for comparing speech models. There are no upgrade notes: nothing in 0.4.1 changes where your files go, bumps `TEXT_VERSION`, or needs a setting changed first, and the publish gate only reports by default.

### Added

- **Publish gate.** Before a subtitle is delivered, in sidecar and mux mode alike, the merge pass can check it. `PUBLISH_GATE` is `report` (the default), `enforce` or `off`:
  - `report` logs each finding (`publish gate: FAIL` with the episode and the reasons, or `ok`), writes a record beside the episode (`<video name>.dubtitles.publish_gate.json`) and delivers anyway.
  - `enforce` also refuses to deliver a subtitle that fails: the episode's mux stage records `refused` with a detail that starts `publish-gate:`, the video is untouched, and the refusal holds, with no repair or signs re-run, until the subtitle changes or you change the mode or a threshold.
  - `off` skips the check.
  - Any other value, or a threshold that is not a number, stops the merge pass before any stage.
  - The checks: the last cue's end, as a share of the episode's length, must reach `PUBLISH_GATE_MIN_COVER` (0.9), and there must be at least `PUBLISH_GATE_MIN_CARDS_PER_MIN` (6) cards a minute (both count every cue, song cards included); then, on dialogue cards only, no line over `PUBLISH_GATE_MAX_LINE` (46) characters or card over `PUBLISH_GATE_MAX_CHARS` (88) or `PUBLISH_GATE_MAX_DUR` (7.5) seconds, at least `PUBLISH_GATE_MIN_PUNCT_ENDED` (0.5) of sentence-final cards ending on punctuation, no more than `PUBLISH_GATE_MAX_ORPHAN` (0.15) lowercase cards after a sentence end, a first cue no later than 290 s, and no known mishearing from the show's glossary (keys of at least `PUBLISH_GATE_MIN_NAME_LEN`, default 3, characters). The remaining checks leave song lyrics out.
  - **The thresholds are the SaxxyToo fork's values, measured on their library and not tuned on ours.** Run in `report` mode first and read the findings before you switch to `enforce`. Set the gate in the container environment: the Settings page lists it read-only.
  - Ported from SaxxyToo's fork. Thank you, SaxxyToo.
- **Gemini entrant for the speech-model bake-off.** `tools/asr_bakeoff.py --models gemini:<model>` transcribes through Gemini's `generateContent` endpoint, with the key read from `GEMINI_API_KEY` (or the variable `--gemini-key-env` names). `--gemini-arm` picks `timing` (word timestamps and speakers) or `vocab` (a custom vocabulary from the show glossary, which needs `--glossaries DIR`). **It uploads the episode's dub audio to Google**; on the free tier Google may use it to improve its products and have people review it. A developer tool, not part of the pipeline. See `docs/asr-bakeoff/README.md`.
- `--api-silence-chunks` lets the `api:` entrant cut its chunks at the quietest gap instead of at fixed lengths (off by default).
- `tools/separate_vocals.py` separates long audio in overlapping windows (`--chunk-min`, default 10, with `0` for the old single pass; `--chunk-overlap`, default 5 seconds), so peak system RAM follows the window and not the film (GPU memory is still set by `--segment`). Cache keys now include the model, segment and chunking settings, and the cost file records `peak_rss_bytes`, `chunk_min`, `chunk_overlap` and `windows`.

### Changed

- CI also tests on Python 3.10, the version the image runs. Source installs still need 3.11 or newer (`requires-python >=3.11`) until [#112](https://github.com/XenaRathon/DubTitlerr/issues/112) replaces the base image. Dependabot ignores the old base image meanwhile.
- The mux tests no longer read the host's real free disk space, so they pass on a nearly full disk. A test-only change; mux itself behaves as before.

### Fixed

- **Glossary hard fixes now match possessive forms.** A token fix for `Frieren` also fixes `Freeran's`, `Freerens'` and their curly-apostrophe forms, and keeps the suffix exactly as written. A bare plural or a match inside a longer word is left alone. Ported from the SaxxyToo fork (`64b318b`). `TEXT_VERSION` stays 12, so an episode that is already built keeps its old wording until it is rebuilt.
- **A flaky test is fixed** (#120). The review server's cached episode list is now keyed on the configured roots, so a test that failed depending on the order the tests ran in passes every time. A running install reads its roots once at startup, so nothing changes for it.
- **The bake-off survives faults** (`tools/asr_bakeoff.py`). The Cohere entrant keeps a chunk's text when its aligner fails (counting the words as `unaligned_words` and recording `align_errors`), checks the alignment tokenizer against the model's class count and retries or turns the aligner off with a reported reason, and a fatal CUDA error stops the remaining GPU entrants while the report, written after every entrant, keeps finished work and `api:` and `gemini:` entrants still run.

## 0.4.0 - 2026-12-15

The sidecar release. DubTitlerr now leaves the finished subtitle beside the video by default and rewrites a video only when you ask it to. This release also adds season ranges and a live status line to the Runs page, a working `/healthz`, a backup and free-space policy for mux mode, and optional tools for comparing speech models.

### Upgrade notes

Read these before you pull 0.4.0.

- **Set `OUTPUT_MODE=mux` before you upgrade if your library relies on muxed subtitles.** Before you pull 0.4.0 and restart, add `OUTPUT_MODE: mux` to the `environment:` block of your `compose.yaml` (in the 0.4.0 `compose.yaml`, uncomment the `OUTPUT_MODE` line and change its value to `mux`), or pass `-e OUTPUT_MODE=mux` to `docker run`. Compose passes only the variables listed in that block, and 0.3.0's Settings page has no such setting, so this is the only place that works before the upgrade. 0.4.0 defaults to `OUTPUT_MODE=sidecar`: it writes `<video name>.eng.dubtitles.ass` (or `.srt`) beside the video and never opens the video for writing. A stamp written before 0.4.0 carries no mode and reads as `mux`, so with `OUTPUT_MODE=mux` set before the upgrade the mode change itself re-delivers nothing. `TEXT_VERSION` 12 (next note) still re-muxes every episode once. Without `OUTPUT_MODE=mux`, every stamped episode counts as not delivered in the new mode.
- **`TEXT_VERSION` is now 12.** Every episode's text tier is stale, so a muxed library re-muxes each episode once, and that re-mux applies the new `KEEP_LANGS` default (next note) to every muxed video: text replays from the saved word list (no GPU), repair, signs and mux run again, and an episode with no usable word list goes back through transcription.
- **Mux mode now keeps a backup.** Each re-muxed video leaves a hidden hardlink, `.<video name>.dubtitlerr-orig`, for 14 days (`MUX_BACKUP_DAYS`). Once the muxed file replaces the original, that link holds the original's full size, so plan for about twice the disk for the files that re-mux. `MUX_BACKUP_MIN_FREE_PCT` (default 10) deletes the oldest backups early when the disk runs low, and a deleted backup cannot restore the original. Sidecar mode makes no backups.
- **`KEEP_LANGS` no longer keeps Dutch, and the forced re-mux strips it from every muxed video.** The default is now `eng,en,und,`. If you want Dutch or other tracks kept, set `KEEP_LANGS` the same way as `OUTPUT_MODE`, before you upgrade: for Dutch, add `KEEP_LANGS: eng,en,dut,nld,nl,und,` to the `environment:` block (in the 0.4.0 `compose.yaml`, uncomment the `KEEP_LANGS` line and set its value), or pass `-e KEEP_LANGS=...`. After the re-mux has run, the stripped tracks are only in the `.dubtitlerr-orig` backup, for 14 days.
- **Old `.dubtitles.fail` markers stay.** If you ran on a GPU with no int8 path (for example a Blackwell card) and episodes were marked failed, set `COMPUTE_TYPE=float16` and delete those `<episode>.dubtitles.fail` markers by hand. New runs of that error no longer leave a marker.
- **Moving an already-muxed library to sidecar mode** leaves the old embedded `Dubtitles` track in each video, and a new sidecar appears beside it. Your player may list both.

### Added

- **Sidecar output, the new default.** `OUTPUT_MODE` is `sidecar` or `mux`; any other value stops the merge and generate loops before any work, with no fallback. `OUTPUT_SUFFIX` (default `.eng.dubtitles`) names the sidecar file, and the extension follows the artifact: `.ass` when signs and songs were merged, else `.srt`. The stamp records the mode, so switching modes delivers each episode again. A delivered sidecar is never rebuilt, a different subtitle file already at the destination is moved to `<name>.bak` instead of being overwritten, and a sidecar built for a replaced video is parked and regenerated. In sidecar mode dialogue keeps only fonts that exist on any player, since a sidecar `.ass` cannot use fonts attached to the MKV. Sidecar mode, the guard against subtitle-track loss and several of the delivery fixes come from SaxxyToo's work (commit 26ba24a and the fork behind it), ported with credit in the commit history. Thank you, SaxxyToo.
- **Mux backups and retention.** In mux mode the original video is hardlinked to `.<name>.dubtitlerr-orig` right before the final replace (a copy if linking fails and there is room; otherwise the mux is refused with `refused`/`backup-failed` and the original is untouched). `MUX_BACKUP_DAYS` (0 to 365, default 14; 0 deletes the backup once the mux is verified) and `MUX_BACKUP_MIN_FREE_PCT` (0 to 50, default 10; 0 turns it off) set how long backups live. The pass logs the effective values and each deletion, and never deletes the backup of a video being muxed or one a recovery marker still needs.
- **Season ranges in run requests.** A request's `season` takes a positive integer as before, or `{"from": a, "to": b}` with `a <= b` and at most 50 seasons. The Runs form has an optional "to season" field, and the table shows a range as `S1-S3`. A range never matches the wrong season (1 to 3 does not match S10 or S13), and an old single-season request still reads as one.
- **What the loops are doing now.** The Runs page has a "Now running" section with a Generate row and a Merge row (show, episode and stage, or idle, unknown, or stale). It reads `GET /api/runs/current` (signed-in users), and a running row shows as stale after 45 minutes without an update. Each loop writes its own `run-status-gen.json` or `run-status-merge.json` next to the heartbeat file, whole and atomically.
- **`/healthz` works.** The generate loop now writes the heartbeat it was always meant to: a pass start and end (a pass counts even with `LIBRARY_SWEEP` off), `roots_readable`, `order_file_present`, and an `alive_at` sign of life at every stage, every episode, and while it waits for its schedule window. `/healthz` reports unhealthy when nothing has moved for three rescan intervals, so a long first sweep or a closed window is no longer a false alarm.
- **Run from the image, not a checkout.** The publish unit (`deploy/dubtitlerr-publish.service`) takes the full image reference from `DUBTITLERR_IMAGE` (default `ghcr.io/xenarathon/dubtitlerr:latest`, overridable in `/etc/default/dubtitlerr-publish`) and no longer mounts a source checkout. An example drop-in, `deploy/dubtitlerr-publish.timer.d/timezone.conf`, shows how to run the timer in a fixed time zone.
- **Issue forms.** Bug reports and feature requests are GitHub forms that ask for the version, install method, GPU and logs. Blank issues are off, and usage questions point to the docs site.
- **A missing app file is fatal.** `merge_pass.sh` finds the app next to itself when `APP_DIR` is unset (`gen_loop.sh` and `container_run.sh` still default to `/app`), and a missing `repair.py`, `dub_signs_merge.py` or `mux.py` stops the run before any stage.
- **A cuBLAS int8 hint.** When a GPU with no int8 path (a new card such as Blackwell) hits the ctranslate2 cuBLAS error with `COMPUTE_TYPE` `int8`, an int8 variant or `auto`, generate logs "This GPU has no int8 path. Set COMPUTE_TYPE=float16 in Settings and restart.", removes the episode's failure marker, and exits with code 78. `gen_loop.sh` stops starting more work for that pass, puts a queued request back in the queue, and tries again on the next pass.
- **Dependabot** runs on Mondays for uv, npm, Docker, Compose and Actions, one grouped pull request per ecosystem, with TypeScript held at 6.
- **Vocal separation for the bake-off.** `tools/separate_vocals.py` runs Demucs on each episode's dub track and caches a 16 kHz vocal stem with a per-episode cost file (timing and VRAM), so the bake-off can judge whether separation earns its cost. Optional, and Demucs is not a project dependency; see `docs/asr-bakeoff/demucs.md`.
- **Optional speech-model bake-off tools** (developer tools, not part of the pipeline): `tools/asr_bakeoff.py` gains a Cohere Transcribe 2 runner and an `api:<model>` runner for any OpenAI-compatible transcription endpoint (OpenRouter by default); `tools/glossary_asr_bakeoff.py` has `prep`, `transcribe`, `replay` and `score` for comparing a full-glossary prompt against a per-episode one. Research notes are under `docs/asr-bakeoff/` and `docs/glossary-bakeoff/`.
- **Settings rows say when a change takes effect** ("Takes effect from the next show", and so on) for every setting except restart-only and container-managed ones.
- **Contributor files.** `AGENTS.md` records the maintainers' working rules, and the root notes `IMPROVEMENTS.md`, `REVIEW.md` and the two issue write-ups moved under `docs/`.

### Changed

- `OUTPUT_MODE` defaults to `sidecar`, and the `TEXT_VERSION` is 12 (see the upgrade notes). A signs track that keeps zero sign events now returns `no-signs` and keeps the `.srt`, which changed output and is why the version moved.
- `KEEP_LANGS` defaults to `eng,en,und,` (Dutch dropped), in `mux.py` and the settings registry.
- The `REVIEW_GATE_SHOWS` help text says what the setting actually does: it holds an episode of a listed show back from delivery, in sidecar and mux mode, while it has repairs awaiting review.
- The glossary bake-off measures `LongCat-2.5` (the preview-suffixed model id is gone and the older entry is dropped), and the compose repair example pins the same model on the same endpoint and key variable.
- Ruff now targets Python 3.10, the version the image runs (`target-version = "py310"`), and the files it touched were reformatted.
- Faster glossary term matching: sets are built once per call, and lower-casing is cached.

### Fixed

- **`OUTPUT_ROOT` readers and writers agree.** The stage record, repair summary, quality counters and text-build marker are read where they were written. Mux finds the `.ass` or `.srt` under `OUTPUT_ROOT`. Parking superseded sidecars, re-keying a renamed video in `tools/reclaim_orphans.py`, and clearing a stage record no longer miss the redirected paths or create empty directories. The status view uses the same stale and failure checks as the pipeline, including size and modification time.
- **A stale stamp cannot look current.** The text stage writes a marker with the `TEXT_VERSION` that built the cards, so an episode built before a bump and delivered after it is not stamped current.
- **Sidecar delivery** copies to a temporary name and replaces atomically when the sidecar sits on a different filesystem than its destination.
- **Atomic JSON writes.** Stage records, `lastrun.json`, the glossary files that verify and mine write, now go through one helper: a unique temporary file in the same directory, then `os.replace`, so a crash leaves the previous file intact. The heartbeat keeps its own atomic write; it is now readable by the review container and its temporary file is removed on failure.
- A negative timestamp now clamps to zero in `ts_srt` instead of printing a malformed time.
- Two flaky tests are fixed: the web accounts suite waits for the sign-in form before signing in, and the repair transport retry test waits for its loopback handler instead of racing it.
- The Runs page's "Now running" row wraps long names so the page never scrolls sideways on a phone, and a closed schedule window clears a leftover running row.
- Secret-shaped test fixtures are marked for the secret scanner, and the gate's blocking findings on four files were cleared.

### Security

- Bump transitive `filelock` 3.32.4 → 4.2.10 and `setuptools` 84.0.0 → 84.2.1 in `uv.lock` to clear the osv-scan advisories.
- Bump transitive `filelock` 4.2.10 → 4.3.0 in `uv.lock` to clear 30 osv-scan advisories (for example GHSA-22wc-j8c9-7gxg).
- Bump `av` 18.1.0 → 18.1.1 (the 18.1.0 release is yanked for a double free on custom channel layouts) in `uv.lock`, and dev-only `cross-spawn` 7.0.6 → 7.1.2 in `web/package-lock.json`.
- Bump `certifi` to 2026.10.19 for GHSA-6q48-6c7w-9gw2.
- Grouped version updates of the uv and npm dependencies (three Python packages; the web toolchain, with TypeScript held at 6).
- The bake-off API runner refuses redirects, reads its key from the environment only, and never logs or writes it.

### Removed

- The `X-Review-Token` header alias is completely removed; send `X-Api-Key` instead. Note that the audit-log operator for callers passing a key changes from `alias:<name>` to `key:<name>`.
- Dead helpers (`review_server.authorised` and the unused `admin_token` parameter, `glossary_acquire.best_title`, and the unchecked variants in `glossary_verify`), the retired root `Dockerfile` and the four `deploy/dubtitlerr-window-*` units.

## 0.3.0 - 2026-10-16

The web UI release. Sign-in with admin and user accounts replaces the shared token, every setting the pipeline
reads is listed in the web UI (the first wave editable), and run requests and a per-show wiki override join the
Runs and Glossary pages.

### Settings in the web UI

- Every setting the pipeline reads is listed under Settings, in nine category pages, with where its value comes from. The first-wave settings are editable; the rest are read-only until a later release.
- Saved values are stored in `settings.json` and `secrets.json` in the config volume and reach the builder at its existing boundaries; a reset takes effect without a restart. Settings that need one say "Restart required" and offer Restart Now.
- Connections: named LLM servers (llama.cpp, Ollama, OpenAI-compatible) with write-only API keys, picked per stage, with a Test button.
- Migration on first start: `runtime.env` becomes `runtime.env.migrated`, `REPAIR_PROFILES` entries become Connections, and `REPAIR_PROFILES`, `RUNTIME_VERIFY_BACKENDS` and `RUNTIME_DECISION_MODELS` are retired.
- The generate step now loads Whisper on `ASR_DEVICE` (default `cuda`).

### Added

- **Web UI authentication and user accounts:** Role-based authentication (`admin` and `user`) using scrypt password hashes in `users.json`, server-side sessions in `sessions.json`, HttpOnly SameSite=Strict cookies, and `X-DubTitlerr-Request: 1` CSRF validation. Includes self-service password changes (`PUT /api/me/password`) and user administration under Settings > General (`#/settings/general`) (`GET/POST /api/users`, `PUT/DELETE /api/users/<name>`).
- **First-run setup wizard:** Initial administrator account setup flow at `/review/setup` (`POST /api/setup`) with optional one-time automated seed from `REVIEW_USERNAME` and `REVIEW_PASSWORD` (or `REVIEW_PASSWORD_FILE`).
- **Admin API key:** Administrator API key stored with mode 0600 at `CONFIG_DIR/apikey` and passed via `X-Api-Key` header (with deprecated `X-Review-Token` alias). You can copy or reset it under Settings > General > Security.
- **Administrator recovery CLI:** `review_users.py reset-admin <name>` to reset passwords, generate temporary one-time credentials, and revoke sessions for locked-out administrators.
- **Full Settings UI:** Nine settings categories (`#/settings`, `#/settings/<category>`) covering General, Library, Transcription, Glossary, Repair, Connections, Output, Schedule, and Connect. Includes editable first-wave settings, provenance badges ("Set here", "From the container", "Default"), write-only secret fields for API tokens, and a Show Advanced toolbar toggle stored in browser `localStorage`.
- **Settings persistence store:** Atomic writes to `CONFIG_DIR/settings.json` and mode 0600 `CONFIG_DIR/secrets.json` with `.prev` backups. Setting precedence: UI store > container environment > code defaults.
- **Container soft restart:** Soft restart prompt on saving restart-required settings with Restart Now (`POST /api/system/restart`) and Restart Later options, a pending restart banner, and a reconnect overlay polling container `boot_id`.
- **LLM Connections:** Named LLM server configurations (llama.cpp, Ollama, OpenAI-compatible) with SSRF protection, write-only keys, connection testing probes, and stage pickers for repair, restore, verify, decision, and acquire.
- **Run requests and scheduling:** Request queue (`CONFIG_DIR/requests/`), schedule window (`CONFIG_DIR/schedule.json`, `PUT /api/schedule`), priority ordering, and Runs page (`#/runs`).
- **Sonarr and Radarr webhook receiver:** Webhook routes at `POST /api/webhook/sonarr` and `POST /api/webhook/radarr` using `WEBHOOK_TOKEN` (`X-Webhook-Token` header or `?token=` query) and path translation through `REMOTE_PATH_MAPPINGS`.
- **Review workspace:** Interactive review interface at `/review` with audio dialogue clip playback (`GET /api/audio`), sortable episode queue and library show picker (`GET /api/shows`), staged batch saves, and stale-tab collision protection.
- **Duration QC detector:** Subtitle duration issue detection in `qc.py` (schema version 5 in `.dubtitles.qc.json`) recording overlong cards and drip chains (`REASON_OVERLONG`, `REASON_DRIP_CHAIN`).
- **Glossary Wiki override and test probe:** Per-show MediaWiki API URL override on the Glossary page with an admin-only Test button (`POST /api/glossary/wiki-test`) enforcing https (unless `WIKI_ALLOW_HTTP=1`) and blocking internal network addresses.
- **Audit logging:** Audit log lines explicitly naming the acting user or API key principal on settings updates, settings reset, container restart, user account administration, and glossary term/wiki edits.

### Changed

- **Default proper noun acquisition (`ACQUIRE_APPLY`):** `ACQUIRE_APPLY` now defaults to `True`. Acquisition writes discovered names by default; only explicit `0`, `false`, `no`, `off`, or `dry-run` enables dry-run mode.
- **Configurable Whisper device (`ASR_DEVICE`):** The generate step loads Faster-Whisper on `ASR_DEVICE` (default `cuda`), configurable under Settings > Transcription.
- **Library sweep control (`LIBRARY_SWEEP`):** Added `LIBRARY_SWEEP` setting (default `True` under Schedule). When set to `false`, the periodic generate loop disables root library walks and processes only queued requests; merge passes cover only shows with requests that are pending, running, or finished in the last 7 days.
- **Startup settings migration:** Existing `runtime.env` files are imported to `settings.json` and renamed to `runtime.env.migrated`. `REPAIR_PROFILES` entries are migrated to Connections under `profiles.migrated`.

### Fixed

- **Run request scoping regex:** `derive_generate_only_re` matches file basenames without prepending show folder names, preventing folder tags like `{tvdb-76894}` from filtering out all episodes.
- **Hallucination 1-token loop suppression:** Filter runs of single-token loop cards in `hallucination.py` unless the token is a registered glossary name.
- **Review inbox on narrow screens:** under 960px wide the episode list is capped in height and choosing an episode scrolls its repairs into view, instead of the editor rendering below every episode row.

### Removed

- **Retired environment variables:** `REVIEW_ADMIN_TOKEN`, `REPAIR_PROFILES`, `RUNTIME_VERIFY_BACKENDS`, and `RUNTIME_DECISION_MODELS` are retired in favor of web UI accounts, Connections, and settings. Legacy `REVIEW_TOKEN` is retired for web UI sessions.

### Optional flags (the one list; every default read from the code)

With all of them unset, the defaults decided on 2026-10-09 apply (below); setting a variable to its old value restores the old behaviour. Variables are read per call unless noted.

| Name                              | Default                                                                                  | What it does                                                                                                                                                 | Recommended                         | Caution                                                                                                                                                                                                                                                     |
| --------------------------------- | ---------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------ | ----------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `VERIFY_BACKEND`                  | unset: follows `REPAIR_BACKEND`                                                          | Backend of the glossary stages: `llamacpp`, `ollama`, `openai` or `decision`                                                                                 | `decision` for verify               | Unset, it inherits only `llamacpp`/`ollama` (and `ollama` when `REPAIR_BACKEND` is unset); with `REPAIR_BACKEND=openai` (or any other value) the stage is REFUSED until `VERIFY_BACKEND` is set; acquire does NOT follow `decision` (see `ACQUIRE_BACKEND`) |
| `ACQUIRE_BACKEND`                 | unset: follows `VERIFY_BACKEND`, but the LOCAL backend when that is `decision`           | Backend of acquire's LLM calls (term pick and pair merge): `llamacpp`, `ollama`, `openai` or `decision`                                                      | unset (local)                       | `decision` opts acquire into the decision model (47% against the local model's 72% on the blind acquire pairs); hosted choices need the same URL/key/model as verify and print the same egress notice; the report says `backend`                            |
| `VERIFY_DECISION_MODEL`           | `inception/mercury-decide:free`                                                          | Decision model for verify, and for acquire only with `ACQUIRE_BACKEND=decision`                                                                              | `typesafe/jev`                      | Span models are refused; Jev (the 2026-10-08 lock-in) is paid and needs `COMMANDCODE_API_KEY`                                                                                                                                                               |
| `VERIFY_DECISION_URL`             | the provider's endpoint                                                                  | Override the decision endpoint                                                                                                                               | unset                               | https on the provider's host; loopback is also accepted                                                                                                                                                                                                     |
| `VERIFY_DECISION_KEY_ENV`         | `OPENROUTER_JEV_API_KEY` (OpenRouter models), `COMMANDCODE_API_KEY` (CommandCode models) | NAME of the env var that holds the key                                                                                                                       | default names                       | A name, never the key itself                                                                                                                                                                                                                                |
| `VERIFY_DECISION_TAU`             | `0.5` (0 to 1)                                                                           | Confidence at or above which a pick is `high` and may be written                                                                                             | default                             | Lower writes more                                                                                                                                                                                                                                           |
| `ACQUIRE_DECISION_TAU`            | `0.8` (0.5 to 1)                                                                         | Same, for acquire's same-entity question                                                                                                                     | default                             |                                                                                                                                                                                                                                                             |
| `VERIFY_DECISION_FALLBACK`        | `none`                                                                                   | `none`: a failed call leaves the term pending; `local`: the local model decides                                                                              | `none`                              | `local` sends terms to the local model after a provider outage                                                                                                                                                                                              |
| `VERIFY_DECISION_LOCAL_BACKEND`   | `REPAIR_BACKEND` if `llamacpp`/`ollama`, else `ollama`                                   | Local backend for the fallback                                                                                                                               |                                     | Only `llamacpp` or `ollama`                                                                                                                                                                                                                                 |
| `VERIFY_DECISION_BREAKER`         | `5` (0 to 1000)                                                                          | Consecutive failed terms after which the provider is not called again this run (0 = off)                                                                     | default                             |                                                                                                                                                                                                                                                             |
| `VERIFY_DECISION_WORKERS`         | `1` (1 to 16)                                                                            | Concurrent adjudications with the decision backend                                                                                                           | default                             | The provider's rate limit applies                                                                                                                                                                                                                           |
| `VERIFY_DECISION_RETRIES`         | `0` (0 to 5)                                                                             | Retries after a 429 or 5xx within one call                                                                                                                   | 0                                   | The next sweep retries anyway                                                                                                                                                                                                                               |
| `VERIFY_OPENAI_URL`               | unset                                                                                    | Chat-completions endpoint for `VERIFY_BACKEND=openai`                                                                                                        |                                     | Required with that backend; checked at start                                                                                                                                                                                                                |
| `VERIFY_OPENAI_KEY_ENV`           | unset (no default name)                                                                  | NAME of the env var that holds its key                                                                                                                       |                                     | Required with that backend; also needs `VERIFY_MODEL`                                                                                                                                                                                                       |
| `VERIFY_OPENAI_EXTRA_BODY`        | unset                                                                                    | JSON object merged into the request body                                                                                                                     |                                     | Must be a JSON object                                                                                                                                                                                                                                       |
| `WIKI_HOST_ALLOW`                 | unset                                                                                    | Extra hosts wiki fetches may reach (built in: `fandom.com`, `bulbapedia.bulbagarden.net`); `*` allows any public https host                                  |                                     | A wider list widens what a glossary can make the container fetch                                                                                                                                                                                            |
| `WIKI_ALLOW_HTTP`                 | unset                                                                                    | `1` lets `glossary_verify` fetch `http://` wikis                                                                                                             | tests only                          | `wiki_scope` is always https and ignores it (stricter, harmless)                                                                                                                                                                                            |
| `GLOSSARY_ARC_TAGS`               | `0` (read by `gen_loop.sh`)                                                              | Run `glossary_verify --tag-arcs` for each show                                                                                                               | per show                            | Fetches wiki pages; cached for `WIKI_CACHE_TTL` (30 days by default)                                                                                                                                                                                        |
| `ARC_TAGS_TIMEOUT`                | `600` s (`gen_loop.sh`)                                                                  | Time limit of one `--tag-arcs` run                                                                                                                           | default                             |                                                                                                                                                                                                                                                             |
| `ARC_MIN_TITLES`                  | `10`                                                                                     | An arc with fewer wiki titles counts as missing                                                                                                              | default                             | Takes effect at the next `--tag-arcs`                                                                                                                                                                                                                       |
| `VERIFY_ARC_GATE`                 | off                                                                                      | Flag a would-be write whose canonical is on no arc page (`not-in-arc-pages`)                                                                                 | only when the arc evidence is whole | A logged no-op until every stored arc has titles                                                                                                                                                                                                            |
| `VERIFY_COMMON_WORD_ARC_RESCUE`   | off                                                                                      | A common-word block is lifted when the canonical is on an arc page                                                                                           | off                                 | Needs `VERIFY_ARC_GATE=1`; measured to let back 58 of 99 wrong writes                                                                                                                                                                                       |
| `VERIFY_WRITE_WHOLE_WORD`         | on                                                                                       | An expansion must contain the term as a whole word to be auto-written; `0` restores the substring rule                                                       | default                             | Other canonicals (`Usop` -> `Usopp`) are flagged for review                                                                                                                                                                                                 |
| `VERIFY_SKIP_COMMON_WORDS`        | on                                                                                       | An ordinary one-word term is flagged `common-word` instead of written; `0` turns the guard off                                                               | default                             | Needs the `wamerican` word list; without it the guard runs on the 228-word bundled list, prints one `unreadable` line per run and the report says `wordlist: missing`                                                                                       |
| `WORDLIST_PATH`                   | `/usr/share/dict/american-english`                                                       | The word list behind the common-word guard (and the fuzzy tiers)                                                                                             | the `wamerican` package             | Read at start; unreadable means the 228-word bundled list and one `unreadable` log line per process                                                                                                                                                         |
| `VERIFY_QUEUE_NO_MATCH`           | `0`                                                                                      | `1`: a term with no candidate is queued (the legacy behaviour). By default it is verified and counted (`no_match`) but not queued                            | default                             |                                                                                                                                                                                                                                                             |
| `VERIFY_QUEUE_BLOCKED_EXPANSIONS` | `1`                                                                                      | `0`: a blocked expansion with MORE tokens than the term is verified and counted, not queued                                                                  | `0`                                 | Same-token-count fixes and respellings are always queued                                                                                                                                                                                                    |
| `VERIFY_REFUSE_EXIT`              | off                                                                                      | `1`: a refused run (`--tag-arcs`, verify, acquire) exits 2 instead of 0                                                                                      |                                     | `gen_loop.sh` treats any non-zero code except 124 as `verify failed (continuing)`, so in the loop it is informational                                                                                                                                       |
| `REPAIR_KEEP_NAME_PARTS`          | on                                                                                       | A name said alone stays alone and a full name stays full; adds a rule to the repair prompt when the glossary has names; `0` turns the check and the rule off | default                             | See the deploy note: the prompt text changes, stored verdicts may go stale for lines that are repaired again                                                                                                                                                |
| `REPAIR_AUTO_DISMISS_WORDS`       | `6`                                                                                      | A rejected proposal with more than N word changes is recorded but kept out of the primary review queue; `off` disables it                                    | default                             | Below 4 it hides acceptable fixes; an unusable value is logged once and means off; empty means the default                                                                                                                                                  |
| `REPAIR_ACCEPT_PUNCT_CASE_ONLY`   | off                                                                                      | Punctuation ADDITIONS (`.` `,`) and meaning-safe case changes get a relaxed layout check                                                                     | off                                 | Added commas can change meaning; audit about 50 pairs first                                                                                                                                                                                                 |
| `REPAIR_GUARD_TERMINAL_PUNCT`     | off                                                                                      | Refuse a repair that adds or removes a terminal `?`, swaps `!` and `?`, or converts a trailing ellipsis to or from `.`/`!`                                   | off until audited                   | Refused 21 of 320 accepted repairs on the 451 real Wano pairs                                                                                                                                                                                               |
| `REPAIR_TRANSPORT_RETRIES`        | `2` (0 to 5)                                                                             | Retry the openai repair backend after a failure known to happen before the request starts sending (refused, DNS, connect timeout); `0` is the single attempt | default                             | Never retries a read timeout; draws on the `REPAIR_OPENAI_RETRIES` allowance                                                                                                                                                                                |
| `REPAIR_OPENAI_RETRIES`           | `2` (0 to 5)                                                                             | Retries after HTTP 429 or 5xx (and transport retries) per line                                                                                               | default                             | `0` also disables transport retries                                                                                                                                                                                                                         |
| `GLOSSARY_LOCK_WAIT`              | `5` s                                                                                    | How long an unattended stage waits for a busy glossary before skipping it (`glossary busy: <stage> skipped`, exit 0)                                         | default                             |                                                                                                                                                                                                                                                             |
| `GLOSSARY_LOCK_WAIT_INTERACTIVE`  | `600` s                                                                                  | How long a human's `--review`, `--revert` or `--prune-no-match` waits for the final write                                                                    | default                             | `--review` answers are saved to `<glossary>.json.review-pending` on timeout                                                                                                                                                                                 |
| `SIGNS_CROSS_TRACK_DEDUP`         | `1`                                                                                      | Multi-fansub signs/songs de-duplication: drop secondary-track events matching primary track; `0` restores byte-identical-only dedup                          | default                             | Stacked intra-track events and secondary-only signs are preserved                                                                                                                                                                                           |
| `DUB_FANSUB_FONT`                 | `1`                                                                                      | Match generated Dubtitles dialogue font to fansub's dialogue style if attached in video or in safe set; `0` forces Trebuchet MS (was Arial)                  | default                             | Safe set without attachment: Arial, Arial Black, Verdana, Tahoma, Trebuchet MS, Georgia, Times New Roman, Calibri, Segoe UI, Open Sans, Roboto                                                                                                              |
| `GENERATE_ONLY_RE`                | unset                                                                                    | Filter video files during `generate.py --root` walk by regex match on basename; invalid regex fails closed (exit non-zero)                                   | unset                               | Applies only to `--root` sweeps; explicit file args are not filtered                                                                                                                                                                                        |

**Decided defaults (2026-10-09).** Three guards are ON unless set to `0`: `VERIFY_WRITE_WHOLE_WORD`, `VERIFY_SKIP_COMMON_WORDS` and
`REPAIR_KEEP_NAME_PARTS`. Three defaults changed: `VERIFY_QUEUE_NO_MATCH` is `0` (a term with no candidate is not queued),
`REPAIR_AUTO_DISMISS_WORDS` is `6` (`off` disables it; whole numbers still work) and `REPAIR_TRANSPORT_RETRIES` is `2`. Unchanged and still
opt-in: `VERIFY_BACKEND=decision`, `GLOSSARY_ARC_TAGS`, `VERIFY_ARC_GATE`, `VERIFY_COMMON_WORD_ARC_RESCUE`, `REPAIR_ACCEPT_PUNCT_CASE_ONLY`,
`REPAIR_GUARD_TERMINAL_PUNCT`, `VERIFY_REFUSE_EXIT`; `VERIFY_QUEUE_BLOCKED_EXPANSIONS` stays `1`. Each flag has one default in the code
(`repair.KEEP_NAME_PARTS_DEFAULT`, `unresolved.DEFAULT_DISMISS_WORDS`, and the helpers in `glossary_verify`), and `tests/test_default_flags.py`
pins both the new default and the `0`/old value.

- **No episode is re-repaired because of these defaults.** `TEXT_VERSION` (`common.py`, pinned by `tests/test_common.py`) is a literal; the
  `.dubtitles.done` stamp records tier version numbers only, never the prompt or an environment variable, so changing a default does not make
  a stamped episode stale. Only an episode that is repaired again for another reason sees the new behaviour.
- **Stored human verdicts.** A verdict is keyed on the (original line, proposed text) pair. `REPAIR_KEEP_NAME_PARTS` adds one rule to the repair
  prompt when the glossary has names, so the model can propose different text for a line that is repaired again. For such a line an APPROVED
  verdict whose proposal no longer matches is not applied; the line is recorded as `verdict_stale_proposal` and the new proposal is judged on
  its own merits (and may now be refused as `rejected_name_part`). Rejected verdicts stay stored but stop suppressing a line whose proposal has changed. Approved and `correct` verdicts that still
  match keep applying, including when the name-part check would refuse them. Set `REPAIR_KEEP_NAME_PARTS=0` before repairing again to keep the old prompt.
- **Missing word list.** With `VERIFY_SKIP_COMMON_WORDS` on by default, an image without `wamerican` still runs verify: the guard falls back to
  the bundled list, one `word list ... unreadable` line is printed per process, and the report carries `common_word: {"wordlist": "missing"}`.
  The guard blocks far fewer wrong writes on the bundled list (6 of 119 instead of 99), so install `wamerican` or set `WORDLIST_PATH`.
- **Stored no-match flags stay.** `VERIFY_QUEUE_NO_MATCH=0` only stops NEW no-match entries: the 1,702 already stored across 11 glossaries
  (One Pace 982) stay in the queue. `glossary_acquire.py <glossary> <showdir> --review --prune-no-match` clears them.
- **Glossary verify and acquire survive a hard interruption.** Every completed adjudication (verify: one per term; acquire: one per
  tier-C pair and per tier-B term) is appended to a journal (`<WIKI_CACHE_DIR>/<show>.verify.journal.jsonl`, and
  `<glossary>.acquire.journal.jsonl` beside the glossary) as soon as it exists: one fsynced line each, safe against two writers and
  a torn last line. A rerun reuses them without calling the model and asks only what is left, and its report and glossary equal an
  uninterrupted run's. Each line records what the answer depended on (show, term, candidate-list or context hashes, backend, model,
  prompt version, the server URL (hashed; never a key), the openai `extra_body`, and for the decision model its threshold and
  `DECISION_CLIENT_VERSION`); a line whose inputs changed is ignored, not deleted. `max_tokens` is not part of it. Unavailable
  answers (nothing returned, or a reply no JSON could be decoded from), failed decision calls and the local fallback's answers are
  never journaled. A clean apply compacts the file (latest line per key). The `decision` counters in a resumed run count only the
  calls it actually made.
  - **Lifetime:** a stored answer is served for 30 days; compaction drops older lines.
  - **Busting a bad stored answer:** `glossary_verify.py --force` asks the model again for every term (the journal is not read; the
    fresh answers replace the old ones). `VERIFY_NO_JOURNAL=1` / `ACQUIRE_NO_CACHE=1` neither read nor write it. Or delete the
    file: `<WIKI_CACHE_DIR>/<show, non-alphanumerics as _>.verify.journal.jsonl` for verify. For acquire delete BOTH
    `<glossary without .json>.acquire.journal.jsonl` AND the older `<glossary without .json>.acquire-cache.json` next to it (or set
    `ACQUIRE_NO_CACHE=1`): `escalate()` consults that older cache before the journal, so an old cache shadows a fresher journal.
  - **Wiki drift:** the candidate list is keyed by the TITLES offered, so a wiki edit that keeps every title identical (a changed
    redirect target or page body) can serve an older answer until it ages out or someone runs `--force`.
- **A re-verify that affirms a term keeps its earlier proposal in the queue.** `verify --force` revisits verified terms; if the new
  answer is the term itself, an older `respelling-needs-review` flag for it (say `Raftel -> Ratel`) is left in the review queue, not
  cleared, so accepting it later would still write that hard fix. This is deliberate for now (a fresh answer must not erase another
  stage's evidence), but the queue does not show the conflict; check the term before accepting an old flag after a forced re-verify.
- **More respellings are flagged.** `VERIFY_WRITE_WHOLE_WORD` on means a canonical that only contains the term as a substring (`Usop` -> `Usopp`)
  is flagged `respelling-needs-review` instead of written, so the review queue gains those entries and the written count falls.
- **`tools/glossary_consequences.py` defaults to production-policy mode** (`classify()` and `tally()` default to `policy="production"`, calling the real guard path `glossary_verify.write_decision` / `apply_results` and reporting per-outcome counts `WRITTEN`, `QUEUED`, `RECORDED-NOT-QUEUED`), while keeping the old substring rule reachable with `policy="legacy"`. Added `--policy {production,legacy}` CLI flags in `glossary_consequences.py` and `glossary_bakeoff.py score`, passed through in `glossary_score.py` and labeled in markdown output.

Combinations to avoid:

- `VERIFY_ARC_GATE=1` with `VERIFY_QUEUE_BLOCKED_EXPANSIONS=0` hides names that miss an arc page from every human: they are neither
  written nor queued.
- `REPAIR_AUTO_DISMISS_WORDS` below 4 hides acceptable fixes from the primary queue (they stay in the sidecar and under `--all`).
- `VERIFY_QUEUE_NO_MATCH=0` together with `VERIFY_QUEUE_BLOCKED_EXPANSIONS=0` means the glossary queue only ever shows real
  decisions: a candidate to accept or reject, or a respelling. That is the point, but nothing else is ever surfaced.

**Deploy note.** `compose.yaml` passes an explicit environment allowlist, so none of the variables above reaches the container
until they are added to its `environment:` block (and to the second half of the nightly window, the cron host, if it runs these
stages).

- **Mux temp files are unique per run.** `mux.py` now uses `<stem>.<pid>.<token>.muxtmp.mkv` to prevent collision between concurrent writers, verifies the source file is unchanged (size and mtime within a 1-second tolerance, dropping unstable inode/device checks; a same-size same-mtime replacement is an accepted blind spot) before replacing the original, and updates recovery/sweep checks to match both legacy and new temp files.

- **Multi-fansub releases: cross-track signs de-duplication & dialogue font matching.**
  - **Cross-track de-duplication (`SIGNS_CROSS_TRACK_DEDUP`, default `1`):** Releases with multiple English fansub subtitle tracks (e.g. JoJo 2012) previously doubled up signs and song lyrics because different groups typeset the same signs with slightly different positions, sizes, or fonts. The track with the most kept sign/song events is now treated as primary; for secondary tracks, events are dropped when overlapping a primary event in time (>= 50% of the shorter duration) and matching the kind (karaoke/song-family, drawings, or matching normalized plaintext). Signs typeset only by the secondary group and stacked intra-track events are kept. `SIGNS_CROSS_TRACK_DEDUP=0` opts out and restores the legacy byte-identical-only behavior.
  - **Dialogue font matching (`DUB_FANSUB_FONT`, default `1`):** The generated "Dubtitles" style uses the fansub primary track's regular-dialogue font (stripping leading `@`), verified against video font attachments (probed via `mkvmerge -J` or `ffprobe`) or permitted safe-set fonts (Arial, Arial Black, Verdana, Tahoma, Trebuchet MS, Georgia, Times New Roman, Calibri, Segoe UI, Open Sans, Roboto), falling back cleanly to `DEFAULT_DUB_FONT` (`Trebuchet MS`, was `Arial`; players without it substitute their own sans font) if unattached and exotic. `DUB_FANSUB_FONT=0` opts out to always use `DEFAULT_DUB_FONT` (`Trebuchet MS`).
  - **Merge-stage impact:** These changes affect only the `dub_signs_merge.py` merge stage. Shows already merged and muxed are not automatically re-processed (mux is not affected directly); existing episodes must be reopened using `tools/reopen_for_signs.py` if someone wants the new de-duplication and font matching behaviour.

- **A saved review answer applies only to the proposal you saw.** Pending answers now carry the canonical (and the reason) of the
  flag you answered; on replay one whose flag now proposes a different canonical (after `--revert` and a new verify) is skipped and
  logged (`the proposal changed since you answered`), as is an entry from an older pending file that has no canonical to check.

- **`REPAIR_GUARD_TERMINAL_PUNCT=1` (default off) refuses the punctuation changes that change tone or meaning.** A repair that adds or
  removes a terminal `?` (question <-> statement, `!` <-> `?`), or turns a trailing ellipsis (`...`, `…`) into `.` or `!` or the
  reverse (`Damn...` -> `Damn!`), is refused with the guard name `terminal_punct`; the summary counts them as
  `rejected_terminal_punct` while the flag is on. Comma <-> period, `.` <-> `!` and `?!` -> `?` still pass. On the 451 real Wano
  pairs it would refuse 21 of the 320 repairs the ordinary guards accept (6.6%); a general "no removed or substituted punctuation"
  guard would refuse about half. Also: the card-initial capital rule is now tested through `repair.process`, and the glossary
  case rule gives no leniency when the word list is missing (it used to fall back to a 228-word list and let `rain` -> `Rain` ship).

- **Saved review answers are safe to replay.** An answer saved while the glossary was busy is applied only to a term that is still
  flagged; one decided meanwhile is skipped and logged, and `record_decision` leaves an unflagged term alone, so a stale `n` or `y`
  can no longer delete a hard fix or add the term to `known`. Answers are written to `<glossary>.json.review-pending` before the
  wait and removed after the glossary is written, so a kill while waiting loses nothing, and every read-modify-write of that file
  holds a small lock (`<glossary>.json.review-pending.lock`).

- **`REPAIR_ACCEPT_PUNCT_CASE_ONLY` now covers punctuation ADDITIONS only.** A word-identical proposal gets the relaxed layout check
  only when the punctuation between its words differs from the original's by added `.` and `,` (the old marks all survive, in order;
  nothing removed, replaced or reordered, hyphens, brackets, quotes, `?`, `!` and musical notes included; an added `...` or `…` is not
  an addition). Anything else meets the ordinary guards. Case changes: a glossary spelling is lenient only for a single-word entry
  that is not an ordinary word (`luffy` -> `Luffy`, not `law` -> `Law`) or when the changed words complete a whole multi-word entry in
  sequence (`devil fruit` -> `Devil Fruit`, not a lone `line` -> `Line`); the card's first word counts as a sentence start only when
  the previous card ended in `.`, `!` or `?` (or there is none), and `...`/`…` never end a sentence.
  **Known limit of the ordinary guards (flag off, today):** a critic's list of 60 meaning-changing punctuation and case edits had 33
  that the guards admit (`Let's eat, Grandma.` -> `Let's eat Grandma.`, `.` -> `?`, removed hyphens, possessive apostrophes, brackets,
  quotes, ellipses). Whether the gate should refuse removed or substituted punctuation for everyone is a decision for the maintainer.

- **Glossary review answers survive a busy glossary; wiki redirects are guarded.** `glossary_acquire --review --apply`, `--revert` and
  `--prune-no-match` wait up to `GLOSSARY_LOCK_WAIT_INTERACTIVE` seconds (default 600) for the glossary, printing `waiting for
<stage> to finish...`. If it stays busy, your `--review` answers are saved atomically to `<glossary>.json.review-pending` and
  applied at the start of the next `--review`; the summary's `pending` is read from the file on disk, plus `saved` when answers
  are waiting. The lock now names its holder, is documented as not reentrant, and an unwritable glossary directory logs once that the
  stage runs unlocked. A wiki redirect to a scheme that is not allowed (https to http or ftp) is refused before the request is made.
- **`REPAIR_TRANSPORT_RETRIES` no longer re-sends a request the server already has.** Only failures before the request is out
  (connection refused, DNS, a connect timeout, a reset while connecting or sending) are retried; a read timeout, RemoteDisconnected
  or IncompleteRead is not, since the provider is usually still generating (and billing) it. The backoff is spent from
  `REPAIR_RETRY_SLEEP_BUDGET`, the retries stop at the episode deadline, and transport retries share the `REPAIR_OPENAI_RETRIES`
  allowance (at most that many plus one POSTs per line).
- **`VERIFY_QUEUE_BLOCKED_EXPANSIONS=0` only drops real expansions.** A blocked canonical with more tokens than the term (`D` ->
  `Monkey D. Luffy`, `Castle` -> `Hancock Castle`) is verified and counted but not queued; a canonical with the same number of tokens
  (`Usop` -> `Usopp`, `Burn` -> `Coburn`) is a spelling fix and is always queued under its legacy reason.

- **`REPAIR_ACCEPT_PUNCT_CASE_ONLY` is safer, still off by default.** "Only case and punctuation changed" now compares the words as a
  sequence (a reorder is a change); the relaxed layout check lets an already-bad card grow by at most 2 characters (and the matching
  cps), so a 70-character over-cps card cannot become 82; and only case changes that cannot change meaning count: a sentence or card
  start, `i` -> `I`, `ok` -> `OK`, and a glossary spelling (narrowed again by the additions-only entry above). `us` -> `US`, `march` -> `March` and `turkey` -> `Turkey` count
  as word changes. An unusable `REPAIR_AUTO_DISMISS_WORDS` (`abc`, `4.0`, `-1`) is logged once instead of silently turning the rule
  off, and only the three rejection reasons can be dismissed from the queue.

  **Limit of the repair gate, flag on or off:** it does not guard punctuation that changes MEANING. `Let's eat, Grandma` ->
  `Let's eat Grandma`, a moved comma, or `?` -> `.` all pass. Keep `REPAIR_ACCEPT_PUNCT_CASE_ONLY` off unless a human audits a sample
  first: take the episodes' `accepted_punct_case_only` repairs (the summary counts them), read about 50 old/new pairs side by side, and
  turn the flag on only if none of them changes who is doing what to whom.

- **Fewer glossary flags, and a repair transport retry (both opt-in).** `VERIFY_QUEUE_BLOCKED_EXPANSIONS=0` (default `1`) leaves an
  expansion that a write guard blocked (common-word, not-in-arc-pages, or the whole-word guard) out of `flagged` when its canonical
  has MORE tokens than the term (`D` -> `Monkey D. Luffy`, `Castle` -> `Hancock Castle`): it is still verified and counted
  (`blocked_expansions`, `blocked_expansions_by_reason`). Every same-token-count fix (`Usop` -> `Usopp`, `Burn` -> `Coburn`) and every
  real respelling (`Raftel` -> `Ratel`) is always queued. Expansions are additive (the short form stays), and on the audited writes
  about 75% of what the guards send to review was wrong. `REPAIR_TRANSPORT_RETRIES=N` (default `0`, at most 5; **recommended 2**)
  retries the openai repair backend only after a failure BEFORE the request was sent (a refused connection, DNS, a connect timeout, a
  reset while connecting or sending), with a 0.5 s, 1 s, ... backoff; a read timeout, RemoteDisconnected or IncompleteRead is never
  retried, and HTTP answers keep their own retry rules (see the later entry). The summary counts `transport_retries`.
  A tool fix: the scorer no longer calls rule (d) "within noise" for an arm far below a perfect floor.

  **Recommended write profile** (nothing here is on by default): `VERIFY_BACKEND=decision`, `VERIFY_WRITE_WHOLE_WORD=1`,
  `VERIFY_SKIP_COMMON_WORDS=1`, `VERIFY_QUEUE_NO_MATCH=0`, `VERIFY_QUEUE_BLOCKED_EXPANSIONS=0`, and `REPAIR_TRANSPORT_RETRIES=2` for
  the repair stage.

- **Glossary hardening.** Wiki fetches speak https only (`WIKI_ALLOW_HTTP=1` allows http, for tests): a glossary's `wiki` value or an
  override such as `file:///...` or `ftp://...` is refused instead of reaching `urlopen`, and `normalize_api` returns None for it.
  Every stage that rewrites a glossary (verify, `--tag-arcs`, `acquire --apply`, `mine_glossary`, `--review --apply`, `--revert
--apply`) takes one advisory lock, `<glossary>.json.lock`; a stage that finds it busy (waits `GLOSSARY_LOCK_WAIT`, default 5 s)
  logs `glossary busy: <stage> skipped` and exits 0, so a manual run during the nightly pass no longer loses one side's updates.
  `--review --apply` applies your decisions to the freshly re-read file. A malformed adjudication (a list, a non-string canonical)
  is a counted no-match (`malformed` in the verify report); the common-word guard ignores punctuation around a term. A
  `no-match` flag that carries a candidate is no longer collapsed in `--review`, and `glossary_acquire --review --prune-no-match
[--apply]` removes the stored candidate-less no-match flags of verified terms.

- **A smaller repair review queue (both opt-in).** `REPAIR_AUTO_DISMISS_WORDS=N` (unset = off) marks a rejected repair whose
  proposal changed more than N words (added plus dropped, case and punctuation ignored) as `dismissed: large_change`. It is still
  written to the sidecar (the audit trail, with `changes`), but the review page and `unresolved.py` skip it; the page's
  all-reasons view and `unresolved.py --all` show it, and the repair summary counts `dismissed_large_change`. Measured on a blind
  sample of 100 rejected Wano repairs judged by two models: with N=6 it dismisses 24 and loses none that either judge would
  accept (N=4 loses one). **Recommended: N=6.** `REPAIR_ACCEPT_PUNCT_CASE_ONLY=1` lets a proposal that changes only case or
  punctuation past the "nothing changed" and card-fit guards when it creates no NEW kind of layout fault (7 of the 100 rejected
  proposals changed no word; the guard was `fits_card`: one added period makes an already over-cps card "worse"); the summary
  counts `accepted_punct_case_only`. Every other guard still applies. New rejected entries record the `guard` that fired
  (empty, unchanged, invents_name, name_part, vouched_name, length_ratio, fits_card, ref_borrow).

- **A smaller glossary review queue.** On a One Pace rebuild verify flagged 687 terms, 578 of them `no-match`: nothing to accept or
  reject. `VERIFY_QUEUE_NO_MATCH=0` (default `1`, the old behaviour) leaves such a term out of `flagged`; it is still marked
  verified and counted in the report as `no_match`. `glossary_acquire.py --review` now lists the entries that carry a decision
  first (respelling-needs-review, common-word, not-in-arc-pages, low-confidence, possessive_floor_crossing, then the rest) and
  prints one line for the stored `no-match` entries; `--review --all` walks those too. (109 items instead of 687 on that rebuild.)
  Glossary flags are not shown on the review page, which lists the repair queue only.

  **Recommended profile for a hosted-decision-model rebuild** (nothing here is on by default): `VERIFY_BACKEND=decision`,
  `VERIFY_WRITE_WHOLE_WORD=1`, `VERIFY_SKIP_COMMON_WORDS=1`, `VERIFY_QUEUE_NO_MATCH=0`, and `VERIFY_ARC_GATE=1` only for a show
  whose arcs are all covered (`GLOSSARY_ARC_TAGS=1` first; One Pace needs `arc_aliases` / `arc_waived` before the gate can turn
  on, see the arc entry below).

- **Shows without arc names get a wiki scope (opt-in).** A glossary with a `wiki_scope` block (see `wiki_scope.py` for the shape
  and the Naruto / Pokemon / whole-wiki examples) makes `--tag-arcs` (`GLOSSARY_ARC_TAGS=1`) resolve one scope per library season,
  or one for the whole wiki, and store the titles beside the arc titles under `scope:<rung>:<season or all>`, only when the
  result is complete. The verify gate's universe is the union of the arc and scope titles, still a logged no-op unless every
  expected scope is covered; a whole-wiki scope is left out of it (it would contain every page verify can propose) and tags no
  names. `arc_index` reads the index page per part (`part` / `season_parts`; each part numbers its own episodes from 1) and
  needs an SxxExx tag in the video file names. No new environment variable.

- **The arc gate only turns on when its evidence is whole.** `VERIFY_ARC_GATE=1` is a logged no-op unless every stored arc has a
  coverage record (a glossary tagged by an older version needs `--tag-arcs` again), no arc's redirect step is unfinished and no
  arc is missing. An arc with fewer than `ARC_MIN_TITLES` (default 10) titles counts as missing. The arc cache is versioned
  (version-1 files are ignored). Two hand-edited, per-glossary keys close gaps the code must not guess: `arc_aliases`
  (`{"Water Seven": "Water 7"}`: the wiki page to fetch for a season's arc) and `arc_waived` (`["Gaimon"]`: seasons accepted as
  covered by the other arcs). Without them the gate cannot turn on for One Pace; nothing is added to any glossary by code.
- **Arc tags and an arc gate for verify (both opt-in).** `GLOSSARY_ARC_TAGS=1` makes `gen_loop.sh` run
  `glossary_verify.py <glossary> --tag-arcs <show dir>` before VERIFY: one cached wiki fetch per distinct `season.nfo` arc tags
  the glossary's names (repair weights its prompt by them) and stores each arc's page titles (links normalised to page titles,
  redirect targets included). Only COMPLETE fetches are stored or cached; the arcs that returned nothing are recorded in
  `arc_titles_missing`. `VERIFY_ARC_GATE=1` then flags a would-be auto-write whose canonical is on no arc page as
  `not-in-arc-pages`; it does nothing (and says so once) unless every arc of the show has stored titles. The gate covers verify's
  auto-writes only: acquire's own writes (`ACQUIRE_APPLY`) are not gated. `--tag-arcs` exits 0 whatever happened (the `note` in
  its JSON line is the signal) unless `VERIFY_REFUSE_EXIT=1`, which makes a load failure, an unresolved wiki or a failed write
  exit 2.

- **Repair can keep names as the dub says them (opt-in).** `REPAIR_KEEP_NAME_PARTS=1` makes the repair stage refuse a
  repair that adds or removes a part of a multi-word glossary name next to a name token the line already had
  (`Momonosuke` -> `Kouzuki Momonosuke`, `Zorro` -> `Roronoa Zoro`, and back). Misheard single tokens (`Kojuki` ->
  `Kouzuki`, `Odin` -> `Oden`) are still fixed. A refusal is queued as `rejected_name_part` (visible in the review page, with
  force / reject / correct) and counted in the repair summary. Off by default until a live measurement exists. The repair
  prompt also gained one rule (write each name exactly as the line says it), only when the glossary has reference
  spellings and only while the flag is on. **Changing the prompt changes model output**: on the next repair of an episode,
  stored human accept / correct / force verdicts (keyed on the original and the model's proposal) will no longer match and come
  back as `verdict_stale_proposal` entries, the same effect a `REPAIR_MODEL` change has. With the flag unset nothing changes.
- **A common-word guard for verify (opt-in).** `VERIFY_SKIP_COMMON_WORDS=1` flags a single-token term for review, instead of
  writing its expansion, when the system word list spells it in lowercase (`castle`, `government`; names such as `Hancock` are
  capitalised in the list and are not words). On the 163 blind-audited writes it blocks 99 of 119 wrong ones and 11 of 42
  correct ones. `VERIFY_COMMON_WORD_ARC_RESCUE=1` (needs `VERIFY_ARC_GATE=1`) lets the ones on an arc page through. A missing
  word list is logged once and shows as `common_word.wordlist: missing` in the verify report. In `glossary_acquire --review`, a
  `y` on a flagged expansion (`common-word`, `not-in-arc-pages`, `respelling-needs-review`) now writes it, as verify would have.

- **Repair and the bake-off can call any OpenAI-compatible chat API.** `REPAIR_BACKEND=openai`
  (with `REPAIR_OPENAI_URL`, `REPAIR_OPENAI_KEY_ENV` naming the env var that holds the key,
  `REPAIR_MAX_TOKENS`, optional `REPAIR_EXTRA_BODY` JSON) works against OpenRouter, Kilo,
  CommandCode, NVIDIA, Cerebras and the like. Only `message.content` is read, never
  `reasoning_content`; a missing key or a transport failure counts as unreachable and the key
  value is never logged. `tools/bakeoff.py` gains `--openai-url`, `--key-env` and `--extra-body`,
  reports HTTP 429 as rate-limited (one retry, `Retry-After` capped at 60 s) instead of an empty
  reply, takes `--delay SECONDS` (a pause between consecutive calls in every mode, outside the recorded
  latency, and the floor of the 429 retry wait) so a rate-limited free tier doesn't score its own throttling as
  model failures, and writes token counts to `--json`. The default llamacpp/ollama paths are unchanged.
  A malformed `REPAIR_EXTRA_BODY` is checked on each call, not at import: the stage logs the
  variable name and reports the backend unreachable, so nothing ships and the run is retried.
  The key is stripped of a trailing CR/LF (CRLF `.env` files) and a key with spaces or control
  characters is a config error that names only the variable; failures log a fixed text with the
  exception class or HTTP status, never the exception text or response body. An empty reply that hit
  `max_tokens` (`finish_reason=length`) counts as unreachable, not "no repair", so raw ASR is not
  shipped silently. An unreachable second-pass model is counted as `unreachable_secondary` (the
  first-pass repair stands, as before). The bake-off refuses redirects, only trusts a `Retry-After`
  of 0 to 60 s (else 5 s), no longer counts the sleep as model latency, tolerates odd `usage`
  shapes, takes `--max-tokens`, and refuses `--openai-url` without an explicit `--models`.
- **Bake-off can test the anchored prompt.** `tools/bakeoff.py --dump-refs OUT.json --video V`
  (no model calls) records each target's fansub reference, chosen the way `repair.process` does;
  `--refs OUT.json` then runs the models with those references and neighbouring lines, scores each
  target against its own reference, skips targets with no reference (as production does, unless
  `--include-unanchored` or the glossary sets `unanchored_repair`), and adds a `borrow` column for
  outputs that copy words from the fansub. The dump uses the raw conf text exactly as
  `repair.process` does (no glossary pass) and records the episode key and arc, so `--refs` prompts
  are identical to production's (a differential test runs the real `process` to prove it); `--refs`
  needs `--glossary` and exits on a refs file that is for another conf, has a different card count,
  a retimed card, a duplicate or bad `idx`, or changed text (`--allow-conf-mismatch` for a renamed
  conf). Model replies are now passed through `glossary.correct` before the ship gate, as
  production does, so glossary-only scores change slightly with this fix (a reply that only needed
  a glossary fix is no longer penalised).
- **Repair refuses an episode when the backend is down for a meaningful share of it.** If the
  backend failed `REPAIR_UNREACHABLE_REFUSE_PCT` percent (default 10) or more of the targets that
  reached it (cards skipped for want of a fansub line don't count), or `REPAIR_MAX_CONSECUTIVE_UNREACHABLE`
  (default 5) in a row, the episode is refused with `backend-unreachable` and the shipped srt is
  kept, instead of being rebuilt from raw ASR. A stray bad line (a few percent) still ships. A run
  of consecutive failures stops the loop early. `REPAIR_RETRY_SLEEP_BUDGET` (default 600 s) caps the
  total retry sleep per episode; once it is spent each remaining target gets one attempt.
- **Repair honours the soft stop.** Between targets it checks the stop flag; when set it leaves the
  srt untouched, records the new failed stage outcome `stopped`, and exits 0. The failed outcome keeps
  `merge_pass.sh` from assembling or muxing the episode, and the next pass re-runs repair.
- **Failure handling applies to every backend, the default llamacpp/ollama ones included.** The
  failure-rate refusal, the consecutive-failure cut-off and the narrowed (reached-the-backend-only)
  refusal replace the old "every target unreachable" test for all of them. An episode whose backend
  failed 10% or more of its targets (or 5 in a row) is refused with `backend-unreachable` and the
  shipped srt is kept; the loop stops as soon as the refusal is certain. A stray bad line still ships.
  HTTP 400/404/409/413/422 from the openai backend are per-line (no repair for that line, counted as
  `rejected_4xx`, queued as `llm_empty`); if 3 or more requests are all rejected that way the episode is
  refused as a wrong model id or URL (at any episode size, so a wrong model id can no longer rebuild a
  small episode as raw ASR). The same request-scoped statuses are treated per line on the llamacpp and
  ollama backends too, so llama.cpp answering 400 "context size exceeded" on one line of a small
  episode no longer refuses it on every pass; 401/403/408/429/5xx and transport errors still count as
  the backend being down. `REPAIR_REQUEST_DEADLINE` bounds one HTTP request in total
  (a trickling server no longer holds it open) and `REPAIR_EPISODE_DEADLINE` bounds an episode. The
  3600 s default is measured: across 1631 production episodes the median repair took 52 s, p99 256 s,
  max 897 s, so it is about 4x the slowest real episode. The refusal log gives the elapsed seconds, how many targets were reached and
  the limit, and the secondary-model call is skipped once the deadline has passed. A soft stop also ends retries at once.
- **New stage outcome `stopped`** (a failed outcome): repair honoured the soft stop, left the srt alone,
  and `merge_pass.sh` holds the episode back until the next pass re-runs repair.
- **Environment variables added (defaults):** `REPAIR_OPENAI_URL`, `REPAIR_OPENAI_KEY_ENV`,
  `REPAIR_EXTRA_BODY` (none); `REPAIR_MAX_TOKENS` 1024; `REPAIR_OPENAI_RETRIES` 2;
  `REPAIR_UNREACHABLE_REFUSE_PCT` 10; `REPAIR_MAX_CONSECUTIVE_UNREACHABLE` 5;
  `REPAIR_RETRY_SLEEP_BUDGET` 600 (s); `REPAIR_REQUEST_DEADLINE` 300 (s, min 10);
  `REPAIR_EPISODE_DEADLINE` 3600 (s, 0 disables). All are documented in the header of `repair.py`.
- **The openai backend retries HTTP 429 and 5xx** up to `REPAIR_OPENAI_RETRIES` times (default 2),
  waiting a finite `Retry-After` (at most 30 s) or 2 s then 4 s, then reports the backend
  unreachable. Other 4xx errors do not retry.
  Each retry is logged (status only), retry sleeps are not counted in the latency stats, and a
  refused redirect is a clean `HTTP 3xx` failure. A bad `REPAIR_MAX_TOKENS` (or
  `REPAIR_OPENAI_RETRIES`) logs one warning naming the variable and falls back to the default
  instead of crashing `import repair`. `--refs` also exits if a card's source window moved or the
  glossary file differs from the one the refs were cut with (`--allow-glossary-mismatch`).
- **mux verification measures the video track itself.** When the video stream carries neither a
  duration nor a DURATION tag, `video_duration()` now takes the end of the last video packet
  (scanning the final minute) instead of the container duration, which in Matroska is the longest
  track. Three episodes whose dropped foreign subtitle tracks made the remux look 11-31 s short, and
  so failed verification on every pass, will now mux. A truly truncated output is still rejected.
- **README shows table is generated at publish time.** New `tools/render_readme_table.py` rewrites
  the region between `<!-- shows-table:start -->` and `<!-- shows-table:end -->` from the
  `manifest/` files (counts, sorted, `{tvdb-N}` stripped); no markers means no change.
  The table (and its date) changes only when the numbers or rows change, so publishing makes no
  daily noise commit; with no loadable manifest it leaves the README alone. A missing or odd
  `status` counts as unreviewed. `tools/publish_subtitles.sh` calls it before the change check,
  and a failure there never blocks publishing.
- **README table lead line reworded.** It now reads "Last updated <date>: ... this table is rebuilt
  from `manifest/` with each update" instead of calling itself a snapshot. A block still holding the
  old "As of" wording is rewritten once; after that only a change in the numbers rewrites it.
- **Glossary steps stop between units on a soft stop.** `mine_glossary.py` (between episodes),
  `glossary_verify.py` (between terms) and `glossary_acquire.py` (between escalation pairs, tier-B
  terms and admission episodes) check the stop flag, log `stop requested: leaving <step> after <n>
<unit>s` and exit 0 instead of running past the docker stop grace into a SIGKILL. Verify writes
  its completed terms atomically; acquire keeps finished escalation pairs in its cache; mine and
  acquire write nothing on a stop.

## 0.2.2 - 2026-10-08

Hardening pass from a whole-repository review of `main`: no failed stage is muxed and stamped as done any
more, no failure path deletes the only copy of an episode, and the nightly `docker stop` no longer kills the
container mid-transcription. 0.2.1 was prepared (its entry is below) but never tagged or published; everything
in it ships in this release. Every change below was written test first and has run in production.

### Fixed

- The container now exits softly on SIGTERM. `container_run.sh` stays as a supervisor instead of handing PID 1 to a bare `sh`, which ignored the signal: on `docker stop` it only raises a stop flag, the generate, merge and review loops start no new episode, the one in flight finishes, and the container exits 0. Before, the container kept starting new episodes for the whole stop grace period and was then killed mid-transcription.
- That nightly kill used to poison episodes: a transcription killed part-way leaves a permanent `.dubtitles.fail` marker and the episode is skipped forever (seven were affected). The stop flag is only ever read between episodes, so no marker is written by a stop. A stop also skips the per-show MINE, ACQUIRE and VERIFY steps that have not started yet, and a merge pass cut short by a stop now says `MERGE PASS STOPPED` instead of `COMPLETE`.
- `mux.py`: a failed stamp write on an `.mkv` episode deleted the only copy of the episode
  (the rollback removed the freshly replaced file, which was also the original). The stamp
  is now written from the temp file before it replaces the episode, so a stamp failure
  leaves the original untouched and the next sweep retries. A stamp is only removed again
  if the rename into place did not complete.
- `mux.py`: when the cross-device copy in `_finalize` fails partway, the complete temp
  output is kept as `<episode>.muxtmp.mkv.recovered` (not deleted, and not touched by later
  sweeps) and mux writes `<episode>.dubtitles.mux-recovery`. It then refuses to re-mux that
  episode (`recovery-pending`; the stage stays `crashed`, so the pass reports INCOMPLETE)
  until a human restores the kept file over the episode and deletes the marker. A plain
  rename failure (for example a permission error) does NOT trigger this: nothing was
  copied, so the stamp and temp output are removed and the next sweep retries.
- `mux.py`: known remaining limitation (tracked separately): the cross-device fallback
  still overwrites the original in place.
- `mux.py`: failures in the post-stamp cleanup (removing the old mp4 link, writing
  `.dubtitles.mux.log`) no longer record the episode as `crashed`. The episode is already
  muxed and stamped, and the next sweep returns `already-muxed` before any stage write, so
  the bogus record was never cleared and `merge_pass.sh` reported MERGE PASS INCOMPLETE
  forever. Cleanup errors now log a warning and the stage records `ok`.
- Changelog: the 0.2.1 entry for `merge_pass.sh` wrongly says the episode stem is passed
  via an environment variable; it is actually passed as argv (`sys.argv[1]`, `sys.argv[2]`).
- `merge_pass.sh` no longer runs mux after a failed repair or a failed signs step. The
  episode is skipped with a `skip mux: ... failed (<outcome>)` line and retried next pass.
  Records from older runs are cleared before repair and before mux, and an episode that
  already has its `.ass` is muxed as before whatever old records say.
- A refused repair (it would have overwritten repairs already shipped with raw ASR) is now
  recorded as `refused`, which counts as a failure, instead of the passing `no-reference`.
- A missing `conf.json` (or `.srt`) is no longer recorded as `no-video`. It is recorded as
  `ok` with detail `no-conf` / `no-srt`; `no-video` now means there is no video.
- A failed signs build no longer leaves an `.ass` behind for `merge_pass.sh` to trust and mux
  to prefer. The build goes to `<episode>.eng.dubtitles.ass.part` and replaces the `.ass`
  only when it succeeds, so a good earlier `.ass` also survives a failed rebuild. If every
  English subtitle stream fails to extract, signs is now `build-error` / `extract-failed`
  instead of "no signs".
- A broken failed-stage scan at the end of `merge_pass.sh` no longer prints `MERGE PASS
COMPLETE`. It prints `MERGE PASS INCOMPLETE: failed-stage scan error`. Counts from several
  scan batches are now added up instead of breaking the comparison.
- `common.failed_stage` reads stages in pipeline order (repair, signs, mux) as its docstring
  says, not in file order, and takes an optional `only=` list of stages.
- The `.dubtitles.done` stamp and repair's `.srt`, audit `.csv` and summary `.json` are now
  written through a temp file and renamed into place (`common.atomic_write`, shared with
  `generate.py`). A crash mid-write no longer truncates the previous stamp, which used to
  trigger a re-mux of the episode on every sweep, or the shipped `.srt`.
- A failing ffmpeg no longer produces a truncated transcription: `extract_wav` now checks the
  exit code, deletes the partial wav and reports `extract-failed`, so the episode is retried
  instead of getting subtitles for only part of the audio.
- The publish unit (`deploy/dubtitlerr-publish.service`) no longer puts the GitHub token on
  the docker command line, where `ps`, the journal and `systemctl status` showed it. It now
  passes `-e GITHUB_USER -e GITHUB_PAT` without values. Copying the unit to the host is a
  manual step.
- `merge_pass.sh` no longer runs mux when repair or signs crashed and the crash record could
  not be written either (for example an unwritable stage file): that stem is skipped as
  `<stage> crashed (no record)`. A crash after a stage already recorded `ok` does not block it.
- A stale `<episode>.eng.dubtitles.ass.part` (left if the pipeline was killed while installing
  the signs file) is now removed when the episode is muxed.

### Added

- `deploy/dubtitlerr-window-{open,close}.{service,timer}`: the nightly window units, until now only on the
  host, with `tests/test_deploy_units.py`, which parses them, unescapes the `ExecStart` lines the way systemd
  does and runs the muxtmp sweep against a fake library. The close unit stops the container with
  `docker stop -t 900` (the soft exit needs the grace period to cover the longest single episode or mux),
  logs the container's exit code (0 is a soft exit, 137 is a SIGKILL) and its sweep skips any stem that has a
  `.dubtitles.mux-recovery` marker. Copy the units to `/etc/systemd/system/` and run `systemctl daemon-reload`;
  raise the stop grace only together with this release's image, because an older image ignores SIGTERM and
  would simply keep working for the longer grace.

## 0.2.1 - 2026-09-24

**Correction (2026-11-05):** not tagged; these fixes first shipped in v0.2.2.

Release-integrity and fail-closed hardening driven by the v0.2.0 adversarial release review
(findings B1–B9; the original review file is missing — a labeled reconstruction plus a
post-review evidence log in `docs/Adversarial Reviews/` document the findings and this
remediation).

### Fixed

- `mux.py`: every failure exit path now writes a real stage record using an outcome from
  `common.STAGE_OUTCOMES`. Mux verification failures record `build-error` with a
  `verify:<reason>` detail, signs-regression refusals are recorded as a visible failure
  instead of a silent return, and unexpected exceptions record a sanitized `crashed`
  detail. Previously these paths wrote no record (or an invalid one), so `failed_stage()`
  could not see the failure and the episode could look current.
- `merge_pass.sh`: the crash-classification fallbacks receive the episode stem via an
  environment variable instead of inline `'$stem'` interpolation — stems containing
  apostrophes (e.g. `JoJo's Bizarre Adventure`) no longer raise `SyntaxError` or write
  bogus crash records.

### Changed

- `release.yml`: image build/push is gated behind a reusable `ci-gate` workflow that
  re-runs the CI matrix for the tagged commit and skips the image job on any red
  conclusion — image push cannot follow failed CI (proven on a disposable failed-tag
  run, see Verification).
- `uv.lock` resynced to the `pyproject.toml` version; the sprint-015 retro carries a
  dated correction (the upstream `azrtydxb/procoder#301` issue now exists); stale
  CHANGELOG sentences and test docstrings fixed.

### Verification

Sanitized evidence recorded 2026-09-24/25 (no secrets; no live mutation accompanied it):

- **CI gate proof (release integrity):** a disposable failed-tag run (temporary branch
  and annotated tag, both deleted afterwards) went red on the Python 3.11/3.13 tests
  while lint and osv-scan passed, and the image job was **skipped** as designed. No
  image build/push or release publication followed the red CI conclusion. The public
  `v0.2.0` tag was not moved.
- **Deployment host, read-only audit:** the worker container runs
  `dubtitle-builder:0.1.3` while the deployed publish service pins `0.1.0` — a pin
  mismatch is observed, its causal effect unproven, and alignment is tracked separately.
  Representative media (One Pace S33, sampled 5 of 39 episodes) all carry nonempty
  `.done` stamps and mux logs with no fail stamps, exactly one default SubRip
  `Dubtitles` stream each, no external subtitle sidecars, and the sampled episodes
  decoded cleanly with hundreds of positive subtitle packets and none empty. A full
  39-file sweep is not proven; conclusions are limited to the sample.
- **Known open item:** the owner-reported playback symptom (One Pace S33 dubtitle tracks
  render nothing) is **not root-caused**. Ranked hypotheses and the smallest safe next
  diagnostic (a bounded read-only probe on the actual player/server host) are recorded
  in the homelab documentation vault; no causation is claimed.

## 0.2.0 - 2026-09-23

Scope boundary for the v0.2.0 hardening pass, set 2026-09-21. The scope ids S-1 through
S-22 are defined in `.procoder/specs/v0-2-0-hardening.md`; the tasks that deliver them are
in `.procoder/plans/v0-2-0-hardening.md` (sprints 010-015).

### Included

- S-1 through S-5 (sprint 010, Ground truth): get main's CI green again (ruff check . was
  failing on tests/test_gen_loop_set_e.py since 2026-09-05); commit compose.yaml and
  .env.example for the first time and fix the review server's auth default so an empty
  REVIEW_TOKEN no longer silently disables auth; clear the untracked/modified hygiene
  ledger; take a read-only production snapshot; this scope declaration.
- S-6 through S-9 (sprint 011, Fail closed): a durable per-episode stage-status artifact
  with typed outcomes so a failed repair/signs/mux stage can never produce a
  current-looking .done stamp; merge_pass.sh captures and classifies exit codes; a
  transient signs-extraction failure is distinguished from a genuinely signs-free episode;
  the MP4-to-MKV conversion's stamp-before-remove ordering gets crash/failure tests and a
  documented recovery policy.
- S-10 through S-13 (sprint 012, Provenance and policy): words.json schema v2 persists
  compute_type and beam_size and read_words() compares model/initial_prompt/compute_type/
  beam_size against the current config, counting mismatches instead of only checking
  transcribe_version (S-10); the unanchored-repair rollout is reconciled against the
  3-episode human review that justified it, including the 4 outstanding S31 verdicts
  recorded through the actual decision store (S-11); the phonetic-name-guard issue is
  closed as resolved by a different design (S-12); the REPAIR_BACKEND_SECONDARY
  recommendation is retired from IMPROVEMENTS.md and REVIEW.md (S-13).
- S-14 through S-16 (sprint 013, Posture and liveness): every data surface of the review
  server — the /api/ routes and the rendered pages — is gated behind the same token as
  writes, and REQUIRE_TOKEN=1 hard-fails startup if auth ends up disabled anyway (S-14);
  a real-socket HTTP integration test covers auth, slow reads and the concurrency bound
  (S-15); a heartbeat file, a GET /healthz route and a Docker HEALTHCHECK let liveness be
  checked without inferring it from an idle-looking container (S-16).
  - **Correction (2026-12-31):** the heartbeat helper, `/healthz` route and HEALTHCHECK shipped,
    but no pipeline loop wrote the heartbeat, so `/healthz` reported 503. Fixed in 0.4.0.
- S-17 through S-20 (sprint 014, Measurement): tools/timing_compare.py's real-media
  validation (T12) runs on 3 representative shows with a written go/no-go report, and
  specs/timing-compare/tasks.md's stale checklist is reconciled with what already shipped
  on main (S-17); the queue/publish operational checklist (timers, order-file drift,
  manifest policy) is verified live (S-18); the storage/host checklist is closed and
  FFMPEG_TIMEOUT's default is raised from 600 s to 1800 s, measured too short against a
  556 MB episode on the production NFS mount (S-19); the signs/songs-extraction prototype
  (tools/sns_extract.py) is built read-only with a false-positive inventory (S-20).
  - **Correction (2026-11-05):** the three-show T12 run and go/no-go report did not happen. It is
    folded into the reference-lines real-media test.
- S-21 and S-22 (sprint 015, Release): the osv-scanner/pyproject extractor gap is
  tracked and the uv.lock scanning decision recorded (S-21); the 0.2.0 release itself
  (S-22).

### Deferred

Carried forward from the 2026-09-21 weekly plan's "Beyond v0.2.0 / visible backlog" — not
silently promoted into this release:

- Web UI dashboard expansion, glossary editor, community glossary auto-fetch/push.
- Full decoder/config fingerprint migration if not taken as S-10 through S-13 this release.
- Full cross-host locking/claim mechanism beyond the current "never run two workers"
  operational rule.
- Full ASS coordinate transformation for mismatched PlayResX/PlayResY; the current
  timing/signs work only warns.
- Card splitting as a broader automatic feature; card_split.py stays deliberately limited
  to human corrections.
- Automatic subtitle-repository reopen sweep; the beta design explicitly chose manual
  reopen.
- Full CI/workflow consolidation if the current GitHub beta workflows are green; do not
  relitigate launch mechanics unless a concrete failure is found.
- V1/V2 polish backlog items: style-collision logs, WrapStyle audit, font MIME warnings,
  mux.partners() optimization, extra data-file extraction, and broad observability
  polish, unless promoted by evidence from post-beta checks.
- Phase-1 timing gating (using the timing-compare signal to drop/flag/snap cards): a
  separate spec, written only if S-17's go/no-go says GO.

### Fixed

- `gen_loop.sh`: a verify pass that ran past `VERIFY_TIMEOUT` (1200s) took the container
  down with exit code 124. The wrapper `timeout ...; rc=$?` was a _standalone_ command under
  "verify TIMED OUT … (continuing)" message that was already written to handle exactly this
  case — the message's `[ $rc -eq 124 ] && echo …` never got a chance to run because the
  shell had already exited. Same `&& rc=0 || rc=$?` pattern `generate.py` (line 96) already
  uses to keep crash-resume alive: the compound's last subcommand is always 0, so `set -e`
  cannot trip on the `timeout`'s 124, and the real rc is captured for the message. Measured
  on vm102 across the 14h ending 2026-09-05 14:00 EDT: every container restart in the
  window exited with code 124 (journal-confirmed via `journalctl -u docker … exitCode=124`),
  and `VERIFY_TIMEOUT` firing on One Pace (the WATCH_QUEUE_PIN show, run first) lands
  within 2s of every measured exit. After the fix, a timed-out verify logs the existing
  "verify TIMED OUT … (continuing; terms stay unverified)" line and the sweep continues.
- `gen_loop.sh`: the ACQUIRE `timeout` (line 64) was already guarded with `|| echo …`, so
  it was never the trigger — kept the existing wording and added a one-line cross-reference
  comment so the next reader does not "fix" the asymmetry by removing the ACQUIRE guard.

- `export_subtitles`: the public repository publishes `Show - SxxExx - Episode Title`, not
  the media filename. The encode's provenance (`[WEBDL-1080p][8bit][AAC 2.0][x264]-VARYG`,
  and the unbracketed `1080p 6ch x265` shape) is meaningful in a library and is noise on a
  subtitle download. Measured against the production library: 386 of 845 completed episodes
  are renamed, 459 already matched and are untouched — including all 48 episodes already
  published, so nothing in the repository moves for this.
- `export_subtitles`: an episode this run could not export is not thereby unpublished. The
  manifest was rebuilt from what a single run managed to export, so a library gone stale
  against a `TEXT_VERSION` bump qualified nothing and emptied a manifest describing 48
  episodes whose 96 files were sitting untouched beside it -- reached the public repository
  on 2026-09-04 and was reverted. An entry is now carried forward while its files are still
  in the repository, and dropped only once they are gone.
- `export_subtitles`: a show that publishes nothing no longer has a manifest file created
  for it. The file's existence is the claim "this show is published", and the publish script
  runs the exporter over every directory in the library -- 95 of them on 2026-09-04, all
  with nothing to ship. An existing manifest is still rewritten, so a set that shrinks to
  zero is recorded rather than left stale.
- `publish_subtitles.sh`: `GITHUB_PAT`/`GITHUB_USER`, when the deployment supplies them,
  authenticate the push through a credential helper that reads them from the environment.
  The token is never written into the checkout's remote URL and never passed as an
  argument, so it cannot leak through `.git/config` or `ps`. Unset, the push uses whatever
  credentials the environment already carries.
- `publish_subtitles.sh`: the subtitle checkout is declared a safe directory before it is
  read. It is a bind mount into a container running as root, so git refused the host-owned
  repository as "dubious ownership" -- verified on the real deployment, where every
  scheduled run would have died at `git status`. The missing-git check also moved to the
  top of the script: the library walk takes minutes, and a run that discovers its missing
  tool at the end has already spent them.
- `publish_subtitles.sh`: an environment without `git` is refused (exit 3) instead of
  reading as "nothing changed - no commit". Observed 2026-09-04 on vm102: the container
  image carried no git, so a full library sweep reported success and published nothing.
  `git` is now installed in `Dockerfile.builder`, which is where the publish path runs.
- `export_subtitles`: two encodes of one episode (they differ only by a release tag, e.g. a
  `[JA+EN]` re-release — 19 titles across 38 files in the library) now publish once and are
  counted as `duplicate-encode`. Previously the second silently overwrote the first's files
  and the manifest carried two entries under one key, which republished the pair on every
  sweep as the winner alternated.

## 0.1.0 - 2026-09-04

The first public beta. Everything below shipped before the first tag; the pipeline's own
output versions (v2-v8) are listed at the end, since they are what decides whether an
episode already in your library is stale.

### Added

- Per-show glossary acquisition, arc/episode-scoped: wiki-mined proper nouns admitted per
  episode rather than per franchise, with per-token provenance and a repair-weighting pass
  by episode/arc tags.
- Review page: user-selectable sort order (chronological, queue order, longest-first,
  alongside the measured risk-first default) on both the episode and shared-lines pages.
- `tools/export_reviewed.py` / `tools/export_subtitles.py` — publish dubtitles to a public
  subtitle repository, gated on full human review or (separately) on pipeline completion.
- `docs/wiki/` — the wiki content lives in this repository now and mirrors to both GitHub
  and the self-hosted Forgejo wiki via `tools/sync_wiki.sh`.
- [XenaRathon/DubTitlerr-glossaries](https://github.com/XenaRathon/DubTitlerr-glossaries) —
  the community glossary repository.
- `decisions.locked()` — a cross-process file lock around a show's decision-store
  load-modify-save, closing a race between the review server and the `unresolved.py` CLI.
- `tools/asr_bakeoff.py` — the ASR bakeoff harness: runs faster-whisper, NeMo (Parakeet,
  Canary) and Qwen3-ASR entrants over the same episodes on one card, and scores them against
  a real reference transcript rather than against each other. Measured results for a 6GB
  GTX 1060 and an 8GB RTX 2070 Super are in `docs/asr-bakeoff/`, and the reasoning behind the
  `WHISPER_MODEL`/`COMPUTE_TYPE` defaults is now written down in the wiki's
  _Choosing an ASR model_ rather than assumed.

### Fixed

- `dub_signs_merge`: a style-name guess (e.g. a style named like a dialogue track) now
  yields to an unambiguous keep-tag (positioned, karaoke, drawing, animated) — previously
  such signs/song events were silently dropped from the merged track.
- `dub_signs_merge`: whisper's transcription of a sung OP/ED is dropped from the dub track
  and the fansub's own song translation is kept instead. Whisper does not transcribe
  Japanese singing, it hallucinates over it (`avg_logprob` -1.7 to -4.1 against -0.3/-0.7
  for ordinary dialogue), and the fansub translation it displaced was being discarded. A
  song's Kanji/Japanese/English sibling styles are now recognised by their shared
  `Opening-`/`ED<N>-` prefix rather than by keyword, so half of each song's on-screen text
  is no longer missing. Only releases whose signs track carries song-family styles are
  affected; a track without them is untouched. Measured 2026-09-02 against the production
  library: SAO, JUJUTSU KAISEN, SPY x FAMILY and Reborn as a Vending Machine as expected,
  and also One Pace seasons 17 and 27 (25-26 dropped cards per S27 episode), which earlier
  notes in this repository wrongly described as having no OP/ED at all. Most other One Pace
  seasons do produce no spans.
  **Forward-only, with a targeted re-open.** This changes the merge stage, not the words or
  the text, so `TEXT_VERSION` does not cover it and an already-muxed episode has no sidecar
  left for the merge to rebuild — it keeps its hallucinated song cards. To correct an
  existing library, point `tools/reopen_for_signs.py` at the shows that have an OP/ED
  (dry run first) and let the next `merge_pass.sh` sweep re-merge and re-mux them. A
  `TEXT_VERSION` bump would also work and would re-mux every episode in the library,
  including the many with no song styles at all.
- `generate.py`: a delayed audio stream's start offset is now carried onto the video
  timeline (measured up to +1745ms on one show), instead of shipping every cue early by
  that delay. **Forward-only.** The offset is applied to the word timestamps before they
  are persisted, so an episode transcribed before this fix has the uncorrected times baked
  into its `words.json` and no text-tier rebuild can recover them — only a re-transcribe
  can, which is why `TRANSCRIBE_VERSION` was deliberately NOT bumped (it would put the
  whole library back through the GPU). Episodes already in your library keep the old
  timing; new ones get the fix.
- `repair.py`: a card the repair stage skips (no fansub anchor, or an unreachable LLM
  backend) no longer discards a human's stored `correct`/`force` verdict for that line —
  it ships the human's text instead of reverting to raw ASR.
- `repair.py`: a merge pass that would strip every repair from an already-repaired episode
  (e.g. a misconfigured backend) now aborts that episode instead of silently reverting it.
- `review_apply`: saving a verdict against an already-muxed episode now re-opens it so the
  correction actually reaches the video, instead of only updating the decision store.
- `export_subtitles`: no manifest entry is written for an episode whose `.ass` extraction
  failed.
- Docs: the `COMPUTE_TYPE` reference row claimed `float16` was the quality setting. The
  bakeoff disproved it — on Pascal cards `float16` does not load at all, and where both load
  the transcripts are equivalent. Precision is a compatibility knob here, not a quality one.

### Pipeline output-version history (see `common.py` for the authoritative log)

- **v9** (2026-09-02) — the hallucination gate drops a card carrying Japanese script: in an
  English dub that is whisper falling back to the Japanese it heard under a song, not a
  low-confidence English line. 1,240 of 395,671 cards across 24 shows, every sampled one an
  OP/ED lyric. Unlike the signs-track song drop, this reaches releases that caption no song
  lyrics at all — and unlike that fix, a `TEXT_VERSION` bump DOES carry it into episodes
  already in your library, on CPU, without re-transcribing.
- **v8** (2026-08-29) — two reflow character-welding fixes (thousands separators, decimal
  points wrongly joined to the previous word).
- **v7** (2026-08-26) — the phonetic name guard widens from substitutions to any gained
  (fabricated) name.
- **v6** (2026-08-26) — repair gains the phonetic name guard: rejects an LLM repair that
  substitutes a proper noun found in neither the glossary nor the original.
- **v5** (2026-08-24) — the single version splits into `TRANSCRIBE_VERSION`/`TEXT_VERSION`,
  so a text-only fix no longer forces a full re-transcribe.
- **v4** (2026-08-21) — hyphenated words no longer ship with a stray space
  ("Gas -Gas" → "Gas-Gas"); 9 One Pace glossary hard-fixes added.
- **v3** (2026-08-20) — sub-`MIN_DUR` cards repaired, multi-line cue wrapping restored,
  sentence punctuation restored before card splitting.
- **v2** (2026-07-27) — fixed a signs-merge bug that rendered captions as solid black
  and duplicated signs across tracks.

[0.2.1]: https://github.com/XenaRathon/DubTitlerr/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/XenaRathon/DubTitlerr/compare/v0.1.0...v0.2.0
[0.3.0]: https://github.com/XenaRathon/DubTitlerr/compare/v0.2.2...v0.3.0
[0.2.2]: https://github.com/XenaRathon/DubTitlerr/compare/v0.2.1...v0.2.2
[Unreleased]: https://github.com/XenaRathon/DubTitlerr/compare/v0.3.0...HEAD
