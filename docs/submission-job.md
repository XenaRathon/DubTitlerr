# The submission job

`tools/submission_job.py` runs on the maintainer's own server. It takes queued submissions from the intake Worker, runs the contribution checks, and publishes what passes into the shared subtitle and glossary repositories by pull request. Nobody who only uses DubTitlerr needs it.

**Read [Before going live](#before-going-live) before you turn on `--publish`.**

## What it needs

- Python 3.11 or newer with `pysubs2` and `jellyfish`, and `git`.
- A full word list, or glossary submissions stop the job: `/usr/share/dict/american-english` (package `wamerican`), or set `WORDLIST_PATH`.
- A local clone of each shared repository, with an `https` `origin`. The job only fetches into them and uses temporary worktrees; their checkouts are not touched.
- The intake Worker deployed, with its own setup done.

## Configure

Secrets are read from the environment, by these names. Put them in a file only the job's account can read; never on the command line.

| Name                  | What it is                                                                                             | Needed      |
| --------------------- | ------------------------------------------------------------------------------------------------------ | ----------- |
| `SUBMIT_JOB_KEY`      | The same value as the Worker's secret of this name                                                     | always      |
| `SUBMIT_GITHUB_TOKEN` | Fine-grained token with Contents and Pull requests write on the two shared repositories, nothing else  | `--publish` |
| `DISCORD_BOT_TOKEN`   | Token of the bot that sends the takedown alerts                                                        | `--publish` |
| `DISCORD_USER_ID`     | The numeric id of the person the bot sends a direct message to (they must share a server with the bot) | `--publish` |
| `WORDLIST_PATH`       | Another word list (not a secret)                                                                       | no          |

On GitHub, both repositories must allow merge commits, and no rule or branch protection on their publish branch may require a review or a status check: the job merges its own pull request at once. (The glossary repository has a check workflow; do not make it required.) If GitHub will not merge, the job stops and leaves that one pull request open.

Options:

| Option              | Default                                    |
| ------------------- | ------------------------------------------ |
| `--intake-url`      | required; `https` only                     |
| `--subs-repo`       | required: clone of the subtitle repository |
| `--glossary-repo`   | required: clone of the glossary repository |
| `--state-dir`       | required: a folder outside both clones     |
| `--subs-slug`       | `XenaRathon/DubTitlerr-subtitles`          |
| `--glossary-slug`   | `XenaRathon/DubTitlerr-glossaries`         |
| `--subs-branch`     | `master`                                   |
| `--glossary-branch` | `master`                                   |
| `--pause-file`      | none; while this file exists, nothing runs |
| `--publish`         | off: a dry run                             |

## Run

```sh
python3 tools/submission_job.py --intake-url https://<your hostname> \
  --subs-repo ~/DubTitlerr-subtitles --glossary-repo ~/DubTitlerr-glossaries --state-dir ~/submission-state
```

Without `--publish` it reports how many takedown requests are open and what it would do with the oldest queued item, and writes nothing. It can only look at that one item, because an item leaves the queue only when a result is posted.

With `--publish` it handles every new takedown and every queued item, then exits. Run it every few minutes from a systemd timer or cron. Exit code 0 means everything was handled; 1 means something stopped it (the reason is printed, and the item stays queued for the next run); 2 means it is not configured. Only one run works at a time.

If the same item stops every run, read the message: the repository or a service needs attention. To stop everything, create the pause file.

## Takedowns

A request never removes anything by itself. The job sends one direct message with the show, episode and reason (no contact details). Then:

```sh
python3 tools/submission_job.py takedowns <the same options>   # the requests, with contact details
python3 tools/submission_job.py remove <the same options> --key "<show>/<season>/<episode>" --takedown-id <id> --publish
```

`remove` deletes the episode's files, record and manifest entry, adds the key to `blocklist.json` in the subtitle repository and closes the request. It also deletes every submission for the episode whose text the intake still holds, including one that was never published; an episode that is only queued can be removed this way too. If a stored text cannot be read or deleted, `remove` exits 1 and the request stays open: run the same command again, and look in the intake at any item it names as unreadable. Without `--publish` it only prints what it would change and delete. Git history keeps the old text.

## What is accepted

A body is `{"schema": 1, "kind", "app_version", "rights_text_version", "payload"}`.

- `lines`: the payload of `contribution_checks.check_contribution`. When the episode is already published, the new version must have more checked, corrected or removed lines, or the published one stays. See [What counts](#what-counts). The manifest entry gets `origin: "contributed"` and `corrections`.
- `glossary`: `{"rights_confirmed": true, "show_file": "<Show> (Year) {tvdb-N}.json", "glossary": <share copy>}`. It only adds. An ordinary word among the new names is left out by the rule `tools/clean_glossaries.py` uses, and the job's log and dry run list each one. For a real name such as `Smoker`, add it to both `names` and `verified` in the published glossary. `verified` alone adds nothing: it only lets a later submission of that name through. A sender cannot set it, and `_curated` does not cover new names. The repository's `check_glossaries.py` and `build_index.py` run, without the job's secrets.
- `flag`: one entry of a shared glossary is wrong. See [Flags](#flags).
- `review` is refused (`unsupported_kind`) until it has its own checks.

A network may add at most three new shows a day.

### What counts

- **A cue** must hold a letter or a digit to keep, rewrite, correct or restore a line, and last at least 200 ms; for a line that is itself shorter, half as long as it.
- **Kept:** a published line is kept by a cue with the same text that lasts at least half as long, or else by cues that each overlap it more than any other line and together last at least half as long as it. A cue stands for one line only.
- **Corrected:** the text changed, or a start or end moved by more than 250 ms. A cue where nothing was published counts when it lasts at least 200 ms.
- **Removed:** nothing keeps the line and no such cues hold half of its time. A line merged or stretched over, or one an earlier contribution corrected, is gone without counting.
- **Put back:** putting back a line an earlier contribution replaced or removed does not count, even retimed. A gone line is forgotten only when a cue stands for it, as for a published line; short or partial cues leave it gone.
- **Mass removal:** a version is refused (`mass_removal`) when more than 20% of the episode's lines are gone, counting earlier contributions. Lines that hold words and last at least 200 ms are counted, against the number the episode had when first published or first contributed to (`corrections.baseline`). Losing that many lines net is refused too, however they went.

**The publisher compares counts.** An export with more human-checked, corrected or removed lines than the contributed file replaces it, even when it still has a line a contribution removed.

## Flags

A flag says that one entry of a shared glossary is wrong. It travels like every submission; only the payload differs:

```json
{"schema": 1, "kind": "flag", "app_version": "0.6.0", "rights_text_version": "1",
 "payload": {"show_file": "<Show> (Year) {tvdb-N}.json", "field": "names", "entry": "Quorra"}}
```

| Payload field | What it is                                                            |
| ------------- | --------------------------------------------------------------------- |
| `show_file`   | The glossary's file name in the shared repository                     |
| `field`       | `names`, `phrases` or `hard_fixes`                                    |
| `entry`       | The entry, up to 200 characters; for `hard_fixes`, the heard spelling |
| `value`       | `hard_fixes` only, and required there: the spelling the entry writes  |

No other field is accepted: no free text and nothing about the sender. `show_file` must be exact; capitals and Unicode form of `entry` and `value` do not matter when two flags are compared. A flag asks for removal only; to change an entry, flag it and share the right one.

**One flag changes nothing.** The job answers `waiting_second_install`, keeps the text at the intake and remembers the report in its state. The entry is removed when a second flag of the same entry arrives from another network. The show's wiki has no say.

Then every waiting report of the entry is answered `published` with the pull request. A flag of an entry that cannot be removed is refused at once: `not_found`, `already_removed`, `protected`, `restored` or `bad_flag`.

**Never removed by flags:** any entry of a glossary marked `_curated`, and any entry in its `verified` list (for a hard_fix, either spelling). `verified` is also written by the verify step, not only by a person, so this protects more than what a person checked.

**What "another network" can and cannot prevent.** The intake knows a sender only by a keyed hash of its IPv4 address or IPv6 /64; there is no install id. The same household, however many installs or retries, counts once. The same person with a VPN, a phone connection or a second address counts twice, and two people behind one carrier-grade NAT count once. So two addresses are enough to remove any unprotected entry: it is a brake on mistakes, not on someone who means to do it. The remedy is `restore`.

To withdraw a waiting report, delete its text at the intake (`DELETE /v1/queue/{id}/body`): it no longer counts. A waiting report does not expire and holds one of the intake's 1,000 open places.

### Removals and undo

Each removal is one line of `removals.jsonl` in the glossary repository: the show, field, entry (and value), why it was removed (`second_install`; an older record may say `wiki`) and the ids of the reports. No address or hash is written there. A later `glossary` submission does not add a removed entry back.

```sh
python3 tools/submission_job.py restore <the same options> \
  --show-file "<Show> (Year) {tvdb-N}.json" --field names --entry Quorra --publish
```

A removed hard_fix also needs `--value`. Without `--publish` it only says what it would do. A restored entry can no longer be removed by flags. A removal changes the shared repository only: an install that already merged the entry keeps it until its user flags it on the Glossary page.

## Before going live

- A publisher that runs too needs an image with the checks for contributed files and `blocklist.json`, and the job's state directory: see [The publisher on the same host](#the-publisher-on-the-same-host). An older image can replace a contributed file or publish a removed episode again, without an error.

## The publisher on the same host

`tools/publish_subtitles.sh` writes to the same subtitle repository. Where both run, give it the job's state directory, so that the two take turns. If you run the script yourself, pass `--state-dir DIR`. With the shipped `deploy/dubtitlerr-publish.service`, add one line to `/etc/default/dubtitlerr-publish`:

```sh
SUBMISSION_STATE_DIR=/home/you/submission-state
```

- Use the job's `--state-dir`, as a full path. The directory must exist before the publisher runs.
- Install the current unit file and run `systemctl daemon-reload`.
- The image in `DUBTITLERR_IMAGE` must have a `publish_subtitles.sh` that knows `--state-dir`. An older one stops with `unknown argument`.

The publisher waits up to 30 minutes for a running job. The job does not wait: while a publish holds the lock, a job run or `remove` exits 1. Run `remove` again afterwards.
