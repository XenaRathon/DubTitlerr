# How-to guides

Recipes. Each solves a single problem and assumes a working install — if you do not have
one, start with [Your first show](Your-First-Show.md).

---

## Turn on unanchored repair for a dub-only show

**Problem:** your copies have an English dub but **no English subtitle track for the Japanese
audio**. The repair stage has nothing to anchor against, refuses every line, and mangled
names stay on screen.

**Check whether this is you.** List an episode's subtitle tracks:

```sh
ffprobe -v error -select_streams s \
  -show_entries stream=index:stream_tags=language,title \
  -of default=noprint_wrappers=1 "Show - S01E01.mkv"
```

An English track carrying full dialogue means you are anchored and should **not** do this. A
_Signs and Songs_ track only counts as no reference.

> Seasons of one show can differ. Check the season you are about to process.

**Do it.** Add one key to that show's glossary file:

```json
{
  "show": "Show Name",
  "unanchored_repair": true,
  "names": ["..."]
}
```

The next repair pass sends glossary-only prompts for unanchored lines instead of skipping
them.

**Know the trade.** Glossary-only repair can fabricate names — measured turning `Oimo` into
`Zoro`. Review the results rather than turning this on and walking away. Reasoning:
[Why it works this way](Why-It-Works-This-Way.md#anchored-and-unanchored-repair).

There is also a global `REPAIR_UNANCHORED` variable. It has been deployed library-wide
on the reference install since 2026-09-06 (see `common.py`'s v10 changelog note) --
every show without an explicit `unanchored_repair` field in its glossary is repaired
unanchored by default there. **Prefer the per-show glossary field for any new
install**: it is committed to git and reviewable, where the global flag is host
configuration that a `git pull` cannot show you. If an unanchored repair ships
something wrong, the recovery is a `reject` verdict recorded with `decisions.record`
followed by `review_apply.py`, not disabling the flag.

---

## Queue a whole library, in watch order

**Problem:** the default order spends hours on seasons you watched years ago before reaching
the arc you are on.

**Choose the shows and their order** in `/config/anime_order.txt`, one folder name per line.
`#` comments and blanks are ignored:

```
One Pace (1999)
Cowboy Bebop (1998)
# Trigun (1998)   <- queued but paused
```

A line starting with `#` is a comment, unless a show folder has exactly that name. A folder whose own name starts with `#` is swept like any other.

**Jump to where you actually are** with `/config/season_priority.txt`:

```
# Show folder name : start season
One Pace (1999):20
```

Seasons at or after the start go first, ascending; earlier ones wrap around after. The same
episodes, resequenced so the next arc lands soonest.

**This file has no default path.** Point at it explicitly:

```yaml
SEASON_PRIORITY_FILE: /config/season_priority.txt
```

Without that variable the log says `watch-order disabled` and the file is never read.
`SEASON_START` is a global fallback for when you have no per-show file.

When you move further along, bump the number and restart the container.

---

## Redo an episode from scratch

Since 0.5.5, a local faster-whisper transcription checks long wordless stretches again and recovers speech it skipped. New episodes need nothing from you. A finished episode keeps its old subtitle until you redo it with the steps below.

The pipeline never reads its own previous output here: stages that look at embedded subtitles skip the track named `Dubtitles`, and in mux mode the mux replaces the old `Dubtitles` track in the same pass that adds the new one, so re-running needs no separate strip step for the old track. In sidecar mode the new file replaces the old one.

Library-wide regeneration follows the pipeline's version stamps, `TRANSCRIBE_VERSION` and `TEXT_VERSION` in `common.py`. When a release raises one, episodes whose stamp records an older version are redone on later sweeps and their subtitle is replaced in place; a failed run leaves the old one untouched. The [CHANGELOG](https://github.com/XenaRathon/DubTitlerr/blob/main/CHANGELOG.md) says which releases changed them.

Delete its sidecars and completion stamp:

```sh
rm "Show - S01E05".dubtitles.done \
   "Show - S01E05".dubtitles.pending.json \
   "Show - S01E05".eng.dubtitles.srt \
   "Show - S01E05".eng.dubtitles.ass \
   "Show - S01E05".dubtitles.conf.json
```

The next sweep re-transcribes it, even though `.dubtitles.words.json` is still there, so this also recovers skipped speech.

Deleting only the delivered subtitle leaves it gone: in sidecar mode the episode stays skipped as done and no merge pass or generate run makes it again on its own. Open the episode's review page and press **Make subtitle again** to restore exactly what was shipped from the stored `.dubtitles.delivered` copy (or, for older deliveries, from stored `conf.json`, repair summary, human rulings/removals and embedded signs) with no GPU transcription or model call. A failed re-delivery leaves no subtitle beside the video. Delete the completion stamp and `conf.json` too (as in the command above) to rebuild from scratch.

**A text-only redo happens on its own.** When a release raises `TEXT_VERSION`, the text tier replays
from the words in `.dubtitles.words.json` without the GPU. Keep that file. A text-only redo does not
recover skipped speech.

**This does not remove a track that an earlier mux put inside the video.** To strip it first:

```sh
mkvmerge -o out.mkv --subtitle-tracks '!<id>' in.mkv
```

---

## Recover an episode that crashed

**Problem:** one episode is skipped every sweep.

A hard crash leaves a poison marker so the pipeline does not loop on it:

```sh
ls  "Show - S01E05".dubtitles.fail
cat "Show - S01E05".dubtitles.crash.json
```

The crash file names the exception. When you have dealt with it — or want to try anyway —
delete the marker:

```sh
rm "Show - S01E05".dubtitles.fail
```

For a hosted speech service, after three failures that may have been billed the episode stays paused and the dashboard names its `.dubtitles.crash.json`; delete that crash file to force a retry (a changed video or speech setting starts the count over). An untimed reply is a billed failure too. A request releases its spending reservation, and counts no failure, only when it cannot have been billed: it never left your machine (connection refused, DNS failure, a local encode failure, the inline size cap, or a missing key or file), or Gemini answered with an HTTP 4xx or 5xx error such as 429 or 503, which [Google does not bill](https://ai.google.dev/gemini-api/docs/billing). Every other failure, including a dropped connection, keeps the estimate and counts. So does a failure after an earlier piece of the same episode was already answered.

From 0.2.2, stopping the container with `docker stop` no longer leaves this marker, so one now
means a real crash. A SIGKILL or a power cut during transcription can still leave one. See
[Stop the container without losing work](#stop-the-container-without-losing-work).

---

## Stop the container without losing work

**Problem:** you stop the container on a schedule or by hand, and an episode that was being
transcribed is skipped from then on.

Before 0.2.2 the entrypoint ignored SIGTERM. `docker stop` waited out its grace period while the
loops kept starting new episodes, then sent SIGKILL. The episode killed mid-transcription kept
its `.dubtitles.fail` marker, so every later sweep skipped it. From 0.2.2 the container stops
softly: it starts no new work, lets the unit already running finish, and exits 0.

1. Set the grace period above your longest single unit of work. That is one episode's
   transcription, or one mux including a cross-device copy. Start with 900 seconds and tune it
   from your logs, using the time between episode start lines and the mux timestamps.

   ```sh
   docker stop -t 900 dubtitle-builder
   ```

   The supplied `compose.yaml` sets `stop_grace_period: 15m` on the `dubtitlerr` service, so `docker compose stop` and `docker compose restart` wait for the unit in flight. If you run your own compose file, add that under the same service:

   ```yaml
   services:
     dubtitlerr:
       stop_grace_period: 15m
   ```

   Compose's default is 10 seconds, which sends SIGKILL mid-transcription and can leave a `.dubtitles.fail` marker.

2. Check how it ended. The exit code is 0 after a soft stop and 137 if the grace ran out and
   SIGKILL landed. The container log ends with `soft stop complete`.

   ```sh
   docker inspect -f '{{.State.ExitCode}}' dubtitle-builder
   ```

If you want the container to run only inside a nightly window, set that up in the web UI: the
**Runs** page has a **Schedule** section (switch, open time, close time, timezone) that opens and
soft-closes the builder on that window. This replaced the `dubtitlerr-window-open`/`-close` systemd
units, which are no longer shipped — there is nothing to install on the host.

Releases up to 0.2.2 check the stop flag only before a glossary step starts, so an acquire step
that is already running ends at its own end or at `ACQUIRE_TIMEOUT`. Set the grace period
accordingly or stop between steps.

---

## Resolve a mux recovery marker

**Problem:** the merge pass reports `recovery pending` for an episode and will not touch it.

For an `.mkv` source, the muxed file replaces the original. When the rename crosses
filesystems, mux falls back to a copy that overwrites the episode in place. If that copy fails
partway, the episode file may be damaged and the temp file may be the only complete copy. Mux
then keeps the temp file as `<episode>.muxtmp.mkv.recovered`, writes
`<episode>.dubtitles.mux-recovery`, and skips that episode on every pass until you resolve it.
Each pass reports `MERGE PASS INCOMPLETE` while the marker exists.

1. Read the marker. The `kept` field is the path of the complete copy.

   ```sh
   cat "Show - S01E05".dubtitles.mux-recovery
   ```

2. Check that the kept file plays and has the tracks you expect.

   ```sh
   ffprobe "<the path from kept>"
   ```

3. Move the kept file over the episode's `.mkv`, then delete the marker.

   ```sh
   mv "<the path from kept>" "Show - S01E05.mkv"
   rm "Show - S01E05".dubtitles.mux-recovery
   ```

If the kept file does not play either, restore the episode from your own copy of the release and
delete the marker. The next pass treats the episode like any other.

---

## See why an episode was not muxed

**Problem:** an episode has an `.srt` but never gets muxed.

Each stage records its outcome beside the video:

```sh
cat "Show - S01E05".dubtitles.stages.json
```

Read the stages in order (`repair`, `signs`, `mux`). The first one with a failed outcome is the
reason mux was skipped. [Stage outcomes](Reference.md#stage-outcomes) lists which outcomes count as
failures. The merge pass log has a matching `skip mux:` line, for example
`skip mux: repair failed (...)`.

Fix the cause. You do not need to delete anything: the merge pass clears a stage's record before
it runs that stage again, and a failed episode is retried on every pass.

---

## Hold a show until you have reviewed it

**Problem:** you do not want unreviewed output written into videos for a show you care about.

```yaml
REVIEW_GATE_SHOWS: "One Pace (1999):Cowboy Bebop (1998)"
```

Colon-separated **directory** names. Those episodes are transcribed and repaired as usual but
are **not muxed** until their review queue is settled.

A hold older than `REVIEW_GATE_STALE_DAYS` (default 7) is reported loudly and **stays held**.
The timer buys a warning, never a release — auto-releasing unreviewed output is the thing
the gate exists to prevent.

Empty by default: an install that has not opted in behaves exactly as before.

---

## Check subtitles before they are delivered

**Problem:** you want to know when a finished subtitle looks wrong (cut short, no punctuation, a known misheard name) before it reaches your player. The publish gate checks each subtitle just before delivery, in sidecar and mux mode.

1. **Leave it on `report` first.** That is the default. Set in the container environment (Settings lists it read-only), `PUBLISH_GATE: report` logs a `publish gate: FAIL` line with the episode and the reasons, saves them in `<video name>.dubtitles.publish_gate.json`, and delivers the subtitle anyway. A passing episode logs `publish gate: ok`.
2. **Read a few findings.** The thresholds come from the SaxxyToo fork, measured on their library, and nobody has tuned them on ours. A show with long cards or little dialogue may fail checks that do not matter to you. Each threshold and its default is in [Publish gate](Reference.md#publish-gate).
3. **Then pick.** To refuse failing subtitles, set `PUBLISH_GATE: enforce`. The episode's `mux` stage then shows `refused` with a detail that starts `publish-gate:`, the video is not touched, and the merge pass leaves the episode alone until its subtitle changes or you change the mode or a threshold. To loosen one check, change its `PUBLISH_GATE_*` value. To stop checking, set `PUBLISH_GATE: off`.

A mistyped mode or threshold stops the merge pass before any stage, with a `FATAL: configuration error` line naming the value.

---

## Fix a repair stage that silently does nothing

**Problem:** the pipeline runs, the log shows repair targets, and every line comes back
unchanged. No errors.

**Check the model is actually replying:**

```sh
curl -s http://127.0.0.1:8090/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -d '{"messages":[{"role":"user","content":"Reply with the word ok"}],"max_tokens":8}' \
  | python3 -m json.tool
```

Look at `choices[0].message`. Two failures look identical from the pipeline's side:

| What you see                              | Cause                                   | Fix                                                                    |
| ----------------------------------------- | --------------------------------------- | ---------------------------------------------------------------------- |
| `content` empty, `reasoning_content` full | The model is thinking and never answers | `--jinja` **and** `--chat-template-kwargs '{"enable_thinking":false}'` |
| `content` empty, nothing else             | The chat template was never applied     | `--jinja`                                                              |

**`--jinja` is required** for `chat_template_kwargs` (specifically `enable_thinking:false`,
which `repair.py` always sends) to take effect at all. Without it the server loads, answers
`/health` with `200`, and a thinking-capable model — `qwen3-4b-instruct`, the default,
included — spends its whole budget on reasoning and returns empty content forever.

Do not use `/health` as a readiness check. It reports `200` while weights are still
loading. Ask for a real completion instead, as above.

---

## Use Gemini as the speech model

**Problem:** you want Google's Gemini speech model to transcribe episodes instead of local Whisper.

**Where your audio goes.** Setting `ASR_BACKEND` to `gemini` sends each episode's English dub audio to
Google's Gemini API (`gemini-transcribe-1`). Paid-tier list price is about **$0.07 per 22-minute
episode** (input audio plus output text tokens; see [Gemini API pricing](https://ai.google.dev/gemini-api/docs/pricing)).
The free tier exists, but Google may use unpaid data to improve its products, so the estimate uses the
paid tier. The `ASR_BACKEND` row in Settings > Transcription states both the Google egress and the
estimate. Read [Gemini audio](https://ai.google.dev/gemini-api/docs/audio) and
[Gemini logs policy](https://ai.google.dev/gemini-api/docs/logs-policy) before pointing a real library at it.

**1. Give the container the key by variable name.** Put your Gemini API key in `GEMINI_API_KEY` on the
host and pass it through. To use a different variable name, set `ASR_API_KEY_ENV` to that name; the key
value itself stays out of config files, command lines and logs.

```yaml
environment:
  GEMINI_API_KEY: ${GEMINI_API_KEY}
```

**2. Select it in Settings > Transcription.** Set **ASR backend** to `gemini` and **Hosted ASR test clip
path** to a short speech WAV inside the container (for example `/config/test-clip.wav`). Leave **Hosted
ASR API key variable** empty to use `GEMINI_API_KEY`, or name another variable. The test clip checks
word timestamps before any episode audio is sent and is cached per provider, clip and decoder identity.
Save; setting changes apply from the next show. The hosted ASR monthly limit (default $5, `0` turns it
off) is enforced before each request; requests that never left your machine release their reservation, while
every other failure keeps the estimate. `ASR_FALLBACK_TO_LOCAL` optionally sends an episode to local
faster-whisper when Gemini fails instead of leaving it for a later sweep.

**3. Run a sweep.** Gemini is never selected unless you choose it; with `ASR_BACKEND` empty the local
default is unchanged. Each episode is cut into silence-cut chunks of roughly 7 to 10 minutes (the last
piece, if it is 5 minutes or less, joins the chunk before it when the two fit Gemini's 15-minute limit),
sent as FLAC audio (MP3 when the request would be too large) without a custom word list (a word list
disables word timestamps), preserving punctuation and returning word timestamps. Billed cost is
reported from the API's token usage to the monthly ledger. A looped reply (`finishReason` other than
`STOP` with a line repeated 6+ times), a truncated reply (`finishReason` other than `STOP`) or an empty
reply where the audio has speech is refused and handled by the failure setting, never written silently. The one exception is a last audio piece of 30 seconds or less that follows an earlier chunk but cannot be folded into it: if Gemini returns an empty transcript for it, the episode completes and the log says so.
**Switching to Gemini does not redo finished episodes.** An episode that already has a `.dubtitles.done` stamp is skipped, because the stamp records versions, size and modification time but not the backend. To redo one, delete its `.dubtitles.done` and both `.eng.dubtitles.ass` and `.eng.dubtitles.srt` if present (a leftover `.srt` is enough to skip it while `SKIP_IF_SRT` is at its default of `1`), as in [Redo an episode from scratch](#redo-an-episode-from-scratch).

**If Gemini fails.** A failed call writes no subtitle and the log says why. Turn on `ASR_FALLBACK_TO_LOCAL` to use local faster-whisper instead; a fallback transcript is judged as local. A request that would take the month over the limit is refused and the log says why.

**Check the end of the episode.** If the final timed word ends at least 10 seconds before the audio
ends and the gap contains sound, the log gives both times in the episode. Play that section to check
for missed dialogue. An ending song or a preview can also produce this note. The episode still completes.

---

## Repair with a hosted model

**Problem:** you have a key for an OpenAI-compatible API and want repair to use it instead of a
model you serve yourself.

**Know where your text goes.** Every repair request carries the dub line, the lines around it,
the glossary names and the overlapping fansub line. All of it goes to the provider. Read the
provider's data terms before you point a real library at it.

**1. Pick a model that answers in one short line.** Repair asks for one corrected line. A model
without reasoning works best, or one whose reasoning you can switch off. A reasoning model that
spends its whole token budget thinking returns empty content, and repair counts that as the
backend being unreachable.

**2. Give the container the key by name.** Put the key in an environment variable on the host
and pass that variable through. `REPAIR_OPENAI_KEY_ENV` holds the variable's _name_; the key
itself stays out of config files, command lines and logs.

```yaml
environment:
  REPAIR_BACKEND: openai
  REPAIR_OPENAI_URL: https://api.example.com/v1/chat/completions
  REPAIR_MODEL: vendor/model-x
  REPAIR_OPENAI_KEY_ENV: EXAMPLE_API_KEY
  EXAMPLE_API_KEY: ${EXAMPLE_API_KEY}
```

Compose fills `${EXAMPLE_API_KEY}` from your shell or from a `.env` file beside `compose.yaml`.

**3. Switch reasoning off if the model reasons.** Put the provider's switch in
`REPAIR_EXTRA_BODY`. The switch differs by provider, so read the provider's documentation. As
one example, LongCat's API accepts `{"thinking":{"type":"disabled"}}`.

**4. Try a few lines before a whole episode.** `tools/bakeoff.py` sends real target lines from
one episode to the model and scores each reply with repair's own gate:

```sh
python3 tools/bakeoff.py --conf "<stem>.dubtitles.conf.json" \
    --glossary "glossaries/<Show>.json" \
    --openai-url https://api.example.com/v1/chat/completions \
    --key-env EXAMPLE_API_KEY \
    --extra-body '{"thinking":{"type":"disabled"}}' \
    --models vendor/model-x --limit 12
```

It ends with a table of results. If most lines come back as `<EMPTY ...>` or `<ERROR ...>`, fix
that first. `<ERROR rate-limited ...>` means the provider is throttling you, and
`<ERROR truncated ...>` means the model ran out of tokens before it answered, so reasoning is
still on or `REPAIR_MAX_TOKENS` is too low.

**5. Run one episode and read the summary.** Queue one show and wait for repair to finish an
episode. Then open `<stem>.dubtitles.repair-summary.json`. Repair worked when `unreachable` is
`0` and `repaired` is above `0`. `llm_empty` counts the targets the model answered with nothing,
and `rejected_4xx` counts the ones the provider refused as a request. `<stem>.dubtitles.stages.json`
shows the stage as `ok`.

**6. If repair refuses an episode.** The stage shows `backend-unreachable` and the `.srt` is
left as it was. The log says why: too many failed targets, too many in a row, or the episode
deadline. [When repair refuses an episode](Reference.md#repair) lists each rule and its
variable. The episode is tried again on the next pass.

---

## Use a decision model for glossary verification

**Problem:** the local model that checks glossary names against the wiki picks wrong titles. On a
rebuild of the One Pace glossary it wrote 106 expansions, 13 of them right. A decision model picks
among the wiki's candidates and reports how confident it is; on the same audit it wrote 87
expansions, 38 of them right. The candidates include whole-word matches from multi-word titles and
redirect aliases, and entity pages rank above disambiguation and episode pages; see
[Reference](Reference.md#glossary-mining-acquisition-and-verification).

**Know where your text goes.** Each decision sends the **show name, the term and the candidate
wiki titles** to the provider; with a local llama.cpp server they stay on your machine. No
dialogue goes. There is no default decision model: choose one on the decision Connection or set
`VERIFY_DECISION_MODEL`; hosted providers may bill per call. Celeris's
`celeris-1.1-decision` uses `CELERIS_API_KEY` and its verify question uses the rule-explicit
wording. For the measured comparisons, see [Choosing a model](Choosing-a-Model.md).

**1. Give the container the key by name.** The key lives in a host environment variable. Config
carries only the variable's name.

```yaml
environment:
  VERIFY_BACKEND: decision
  VERIFY_DECISION_MODEL: typesafe/jev
  COMMANDCODE_API_KEY: ${COMMANDCODE_API_KEY}
```

To use a local llama.cpp decision server instead, set `VERIFY_DECISION_PROVIDER=local`,
`VERIFY_DECISION_MODEL` to the model it reports, and `VERIFY_DECISION_URL` to its `/v1/systemone`
URL; `LOCAL_DECISION_API_KEY` is optional. The local endpoint accepts https to any host or plain
http only to a loopback or private-network address; bad ports are refused.

`VERIFY_DECISION_KEY_ENV` defaults to `COMMANDCODE_API_KEY` for CommandCode models,
`OPENROUTER_JEV_API_KEY` for OpenRouter ones, `CELERIS_API_KEY` for Celeris and
`LOCAL_DECISION_API_KEY` for local. Set it only when you use a different name.

**2. Try it on a copy.** Verify rewrites the glossary it is given.

```sh
cp "/config/glossaries/<Show>.json" /tmp/<Show>.try.json
python3 glossary_verify.py /tmp/<Show>.try.json --force
```

**3. Read the last lines.** Verify prints one summary line,
`decision backend: model=typesafe/jev calls=986 ok=985 failures=1 fallbacks=0 pending=1`. A
failed call leaves its term pending for the next sweep. After five failed terms in a row the run
stops calling the provider (`VERIFY_DECISION_BREAKER`), so an outage costs five requests and not a
night's worth. `VERIFY_DECISION_FALLBACK=local` lets the local model answer instead.

**4. Know what acquisition does.** `glossary_acquire.py` asks a same-entity question. On the
audit set the decision model was worse than the local one at it (47% against 72%), so acquire
stays on the local model when verify uses the decision model. `ACQUIRE_BACKEND=decision` changes that.

---

## Triage the review queue

**Problem:** the review queue is long, and most of it is not worth your time.

**Glossary flags.** Run the review on the glossary and the show folder:

```sh
python3 glossary_acquire.py "/config/glossaries/<Show>.json" "/media/Anime Library/<Show>" --review
```

Without `--apply` it only shows what it would do. Add `--apply` to write your answers. Decisions
come first, in this order: `respelling-needs-review`, `common-word`, `not-in-arc-pages`,
`low-confidence`, `possessive_floor_crossing`. Terms with no wiki candidate are collapsed into one
line, because there is nothing to accept or reject. `--all` lists them, and `--prune-no-match`
removes the stored ones.

If a stage holds the glossary while you answer, your answers wait up to ten minutes, and are then
saved beside the glossary and applied at the next `--review`. An answer is applied only to the
proposal you saw. If the term was flagged again with another canonical in the meantime, the answer
is skipped and the log says so.

**Repair rejections.** The review page lists them. A rejection that changed more than six words is
kept in the file but hidden from the default view, because in a blind sample of 100 real
rejections no acceptable fix needed more than that. Show them with the all-reasons view. Raise
`REPAIR_AUTO_DISMISS_WORDS` to see more by default, or set it to `off` to see all.

**Correcting a line that reads too fast.** A `correct` or `force` wording is not refused for
reading speed (characters per second), because a correction has to say what the audio says.
Line length, line count and the card character limit still apply: a wording over them is split
across two cards when the card's duration allows, and if it cannot be shown the original stays
and the line stays in the review queue as `decision_unfittable`. Machine proposals and `accept`
still obey the reading-speed limit.

**Remove a line.** Choose **Remove line** (shortcut `D`) on a line that should not be in the subtitles at all, such as song lyrics or something that is not speech, pick a reason if you like, add a note, and save. The line leaves that episode's rebuilt subtitles only; the same text in another episode keeps its card. If the line later moves or can no longer be matched to exactly one card, nothing is deleted and the line comes back for you to decide again, unless another verdict already settles that text.

**Restore a removed line.** The episode's review page lists its removed lines under **Removed lines**, each with its time, text and any reason or note. Choose **Restore line** (or press Tab to it and Enter) to take that removal back; the page confirms it and the pending restore is saved in the decision store. Press **Apply saved decisions** on the episode to rebuild its subtitle: the line returns, the completion stamp drops and a rebuild is queued. Restoring adds no text verdict, so other removals in the episode stay in place, including the same text at another time. A restore stays pending across a server restart and a failed Apply until one succeeds.

**Rebuilding and your saved verdicts (0.5.1).** When the model proposes different wording on a rebuild, your ruling keeps the outcome in the episode where you made it (your typed correction, the accepted or forced wording, or the original text for a rejection), and the model's proposal goes to `verdict_stale_proposal` in the all-reasons view. Since 0.5.5, Apply and repair keep a verdict in the episode you gave it in; only a verdict saved with no episode applies across the show. Restoring a deleted subtitle for an episode with no repair summary can still pick up another episode's correction. A correction too long for its card with no legal two-card split keeps the original text: cards the repair loop processes are flagged `decision_unfittable` (default view), and cards repair skipped (no fansub anchor, empty reply or unreachable backend) are flagged `verdict_unfittable` (all-reasons view).

If an episode was already rebuilt on 0.5.0 and lost your wording, upgrading alone leaves it as it is. On 0.5.1 press **Apply decisions to this episode** and let the next merge pass run. That drops the completion stamp and queues a rebuild for that episode. If the page says no rebuild was queued, queue the episode from the **Runs** page (choose the show and put the episode number or a matching filter in **Episode filter**). That works when the file name has no season and episode number, but not when the page said the show folder was not found, because the Runs page checks the same thing. Lines whose review queue row is still resolved to you get their saved ruling back. If a row was reopened or superseded, rule on that line and save again before pressing Apply.

**What to expect.** On the Wano run, about four in five rejections were right, so the queue is
mostly confirming a guard. The ones worth finding are casing, punctuation and single-name
respellings. See [Why the queues are smaller](Why-It-Works-This-Way.md#why-the-queues-are-smaller).

---

## Review every line and declare an episode fully reviewed

**Problem:** the review queue shows only the lines the pipeline doubted, and you want to check the whole episode.

1. Open the episode on the review page. An episode with no queued repair, removal or review record is hidden by default; tick **Include episodes with nothing to review** to list every episode.
2. Settle the queued lines first: choose a verdict for each, then press the save button, which counts your choices (for example **Save 2 choices**).
3. Press **Show all lines**. It lists every spoken line (signs and songs are not included). For a line outside the queue, choose **Accept**, **Write correction** and then **Save correction**, or **Remove line** and then **Remove this line**. These save at once. A queued line is marked **In review queue** and is decided in the queue.
4. Press **Apply saved decisions** to put your corrections and removals into the subtitle.
5. If **Stale saved changes** appears, the pipeline has since changed a card you had saved something for. Read each entry and press **Discard**. Nothing is dropped unless you do.
6. Press **Declare fully reviewed** and confirm. Every spoken line is marked checked.

If **Apply saved decisions** reports that the episode is being rebuilt, your changes are saved: press it again when the rebuild has finished. It also refuses when it cannot write the marker that queues the rebuild, and leaves the subtitle unchanged.

A correction or removal made under **Show all lines** changes that one card. An identical line elsewhere, in this episode or another, stays as it was, including after later rebuilds. A verdict from an episode's queue also stays in that episode; a verdict from the **Shared lines** list covers every episode it lists. To undo a removal, use **Restore line** under **Removed lines**; removing a card also replaces any earlier correction on it, so restoring brings back the original wording.

**If Declare fully reviewed is disabled**, the reason is shown beside it: a queued line is still open, a correction does not fit its card, a stale saved change is listed, a saved change has not been applied yet, or the episode is already declared.

Declaring means you have checked the episode and Apply has covered your saved changes. It does not mean a queued rebuild or mux has finished. A later change to any line (a new transcription, a repair, a glossary pass or an edit) drops the declaration, and the page says so until you declare again. The record stays on your install; nothing is published. See [Decision store](Reference.md#decision-store).

---

## Give a show without arc names a wiki scope

**Problem:** the arc stage names each season's arc from its `season.nfo`. Most shows have no such
name, so the stage has nothing to scope the wiki lookup by.

**1. Pick the rung that fits the wiki.**

| The wiki has                                      | Use           |
| ------------------------------------------------- | ------------- |
| An index page with arcs and their episode numbers | `arc_index`   |
| One page per season                               | `season_page` |
| Little structure, or the show has one season      | `whole_wiki`  |

**2. Add a `wiki_scope` block to the show's glossary.** For Naruto Shippuden:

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

The wiki's table restarts its episode numbers in each part, so `part` is required when the page
has several, and `season_offsets` maps your season's episode numbers to the table's. Library
seasons often do not line up with the wiki's arcs, so the scope is picked by episode number.

**3. Check the file names.** Season and episode scopes read `SxxExx` from the video file names. A
file without one gets no scope.

**4. Tag once by hand and read the result.**

```sh
python3 glossary_verify.py "/config/glossaries/<Show>.json" --tag-arcs
```

The glossary now has `arc_titles` and `arc_coverage`. A scope that failed, came back partial or
could not be parsed stores nothing and appears in `arc_titles_missing`. Fix that before you rely
on the stored titles. Set `GLOSSARY_ARC_TAGS=1` to run the same step every night.

**5. For a show that has arcs but some seasons that are not arcs**, tell the stage what to do with
them. One Pace's `Gaimon` and `Water Seven` seasons are the examples: Gaimon has no wiki arc page,
and Water Seven's page is named `Water 7`.

```json
{
  "arc_aliases": { "Water Seven": "Water 7", "Fishman Island": "Fish-Man Island" },
  "arc_waived": ["Gaimon", "The Adventures of Buggy's Crew", "The Trials of Koby-Meppo"]
}
```

`VERIFY_ARC_GATE=1` stays off until `arc_titles_missing` is empty. On the audit set the gate stopped
45 of 119 wrong writes and 8 of 42 right ones, so it is the weaker of the two write guards.

---

## Choose a quantisation for your card

**Problem:** you want Whisper and the repair model resident at once on one card.

This project runs **Q6_K**. On-disk weights, measured 2026-09-02:

| Quantisation | Size on disk |
| ------------ | ------------ |
| `Q8_0`       | 4.0 GB       |
| **`Q6_K`**   | **3.1 GB**   |
| `Q5_K_M`     | 2.7 GB       |
| `Q4_K_M`     | 2.4 GB       |

On a 6 GB card, Q8_0 leaves roughly 2 GB — tight alongside Whisper, and not necessarily
enough depending on your Whisper model and compute type. Q6_K buys back most of a
gigabyte, which is why it is the one this project settled on.

Options, cheapest first:

1. **A smaller quantisation.** Q5_K_M or Q4_K_M go further still. The quality cost below
   Q6_K is not measured here; the table above is sizes, not quality.
2. **Two cards.** Whisper on one, the repair model on the other. Nothing assumes they share
   a device — the repair stage talks to an HTTP endpoint.
3. **Sequential.** Run the transcription sweep and the merge sweep at different times, one
   model resident at a time. `generate.py` loads Whisper lazily and its process exits between
   shows, so this costs wall-clock rather than quality.

**Check what is actually resident** before blaming the pipeline for an OOM:

```sh
nvidia-smi --query-gpu=memory.used,memory.total --format=csv
```

If another process holds the card, Whisper can CUDA-OOM. The pipeline exits cleanly and the
loop restarts with a fresh context, so it self-heals once VRAM frees — but do not run two
transcriptions on one small card at once.

---

## Sign in and manage accounts

**Problem:** you need to control access to the review workspace, add user accounts, or rotate keys.

**First-run setup.** On a fresh install without accounts, browse to `http://<host>:8842`. The server opens `/review/setup` to create your initial administrator account. Alternatively, set `REVIEW_USERNAME` and `REVIEW_PASSWORD` (or `REVIEW_PASSWORD_FILE`) in `compose.yaml` to seed the admin account once on first boot.

**Sign in and roles.** Sign in with your username and password at `http://<host>:8842/review`.

- **admin:** manages accounts, changes settings, tests connections, and rotates the admin API key.
- **user:** reviews episodes, submits verdicts, and changes their own password.
- Read and write routes both require authentication.

**Manage user accounts.** Signed in as an administrator, open **Settings > General** (`#/settings/general`) and scroll to **Accounts**. You can create accounts, promote or demote users between `admin` and `user`, reset passwords, or delete accounts. The server refuses to delete or demote the last remaining administrator.

**Change your password.** Click your username in the navigation bar and select **Change Password**.

**Automate with the admin API key.** External scripts send the `X-Api-Key` header instead of browser cookies. The key is stored in `/config/apikey`. You can view, copy, or reset it under **Settings > General > Security**.

**Disable authentication.** Set `REVIEW_AUTH=off` in your container environment only if you run DubTitlerr on an isolated, trusted network.

---

## Recover an administrator account

**Problem:** you forgot your administrator password or got locked out of the web UI.

**Run the recovery tool inside the container.** Execute `review_users.py reset-admin` with your administrator username:

```sh
docker compose exec dubtitlerr python3 review_users.py reset-admin <username>
```

The command generates a new 16-character password that stays until changed, prints it to your terminal, and clears existing sessions for that account. Sign in with the new password and update it when you are ready.

If `users.json` is unreadable or corrupt, the tool moves the file aside as `users.json.corrupt-<timestamp>` and creates a fresh administrator account with `<username>`.

---

## Point a show at its wiki

**Problem:** automatic wiki detection picks the wrong wiki or you want to set a custom MediaWiki API endpoint for a show.

**Requirement:** the show must already have a glossary file in `GLOSSARY_DIR`. Shows without a glossary cannot set a wiki URL here yet.

**1. Open the Glossary page.** In the web UI, open **Glossary** (`#/glossary`) and select your show.

**2. Enter the wiki URL.** In the **Wiki** field above the term tables, enter the MediaWiki site or API URL (for example `https://naruto.fandom.com` or `https://naruto.fandom.com/api.php`). Leaving the field empty clears the override and restores automatic detection.

**3. Test the URL.** Click **Test** to verify the endpoint before saving. DubTitlerr queries the siteinfo API and displays the confirmed site name.

**4. Respect URL constraints.** URLs must use `https` unless `WIKI_ALLOW_HTTP=1` is set in the container environment. The server refuses loopback addresses, private network IPs, link-local addresses, and embedded credentials.

**5. Save the glossary.** Click **Save** to write the wiki URL to the show's glossary JSON file.

---

## Run only what you queue

**Problem:** you want DubTitlerr to process only episodes you explicitly queue, instead of sweeping your entire media library continuously.

**1. Turn off library sweep.** In the web UI, open **Settings > Schedule** and set **Sweep the whole library** (`LIBRARY_SWEEP`) to **Off**. You can also set `LIBRARY_SWEEP: "false"` in `compose.yaml`.

**2. Know what changes.**

- The generation loop disables root library walks and only processes requests waiting in the run queue.
- The merge pass only checks show directories with requests that are pending, running, or finished in the last 7 days, leaving the rest of the library untouched.

**3. Queue episodes.** Open the **Runs** page (`#/runs`) to queue a show, a season, a range of seasons, or an episode regex, or trigger runs automatically through the Sonarr, Radarr and Scryer webhooks.

---

## Queue a range of seasons

**Problem:** you want the early arcs of a long show without one request per season.

1. Open the **Runs** page (`#/runs`).
2. Pick the show and enter the first season in **Season**. Enter the last in **to season**. Leave **to season** blank for a single season.
3. Queue it. The table shows a range as `S1–S3`.

A range holds at most 50 seasons, and the first season may not be above the last. Seasons 1 to 3 do not match `S10` or `S13`. Over the API, send `"season": {"from": 1, "to": 3}`; see [Run requests](Reference.md#run-requests).

---

## Remove a queued request

**Problem:** you queued the wrong show or season and it has not started.

1. Sign in as an administrator and open the **Runs** page (`#/runs`).
2. In the **Queue** table, press **Remove** on the pending request and confirm.

The request stays in the table as removed for seven days. A request that is already running, finished or failed cannot be removed.

---

## Check what the builder is doing

**Problem:** you want to know whether DubTitlerr is working, idle, or stuck.

- **Runs page, "Now running":** one row for Generate and one for Merge, with the show, episode and stage, or _idle_, _unknown_ (no status file yet) or _stale since …_ (a running row with no update for 45 minutes). It refreshes every 15 seconds.
- **`/healthz`:** `curl -i http://<host>:8842/healthz` answers 200 while the builder is alive and 503 with the reasons when it is not. A long first sweep is healthy; it is the sign-of-life time that counts. See [Health and run status](Reference.md#health-and-run-status). Point an uptime monitor at it.

---

## Switch between sidecar and mux

**Problem:** you upgraded to 0.4.0 and your library used to be muxed, or you changed your mind.

- **Keep muxing:** **before** you pull 0.4.0, add `OUTPUT_MODE: mux` to the `environment:` block of your `compose.yaml` (in the 0.4.0 `compose.yaml`, uncomment the `OUTPUT_MODE` line and change its value to `mux`), or pass `-e OUTPUT_MODE=mux` to `docker run`, then pull and restart. Compose passes only the variables listed there, and 0.3.0's Settings page has no such setting, so this is the only place that works before the upgrade. Old stamps read as `mux`, so the mode change redelivers nothing. `TEXT_VERSION` 12 still re-muxes each episode once. Once you are on 0.4.0, Settings > Output also sets it.
- **Switch to sidecar:** set `OUTPUT_MODE=sidecar` (the default). Every stamped episode is delivered again as a file beside the video. The old embedded `Dubtitles` track stays inside each already-muxed video, so your player may list both.
- **Switch back to mux:** each episode is muxed again and gets a backup, `.<video name>.dubtitlerr-orig`, kept `MUX_BACKUP_DAYS` days (14). Plan for the backups' disk; `MUX_BACKUP_MIN_FREE_PCT` gives them up when the disk runs low.

0.4.0 also bumps `TEXT_VERSION`, so a muxed library that stays on mux re-muxes every video once, and that re-mux applies the new `KEEP_LANGS` default to all of them. `KEEP_LANGS` no longer keeps Dutch, so a video loses its Dutch tracks in that re-mux. To keep Dutch or other tracks, set `KEEP_LANGS` **before** you upgrade, in the same `environment:` block (`KEEP_LANGS: eng,en,dut,nld,nl,und,`; in the 0.4.0 `compose.yaml`, uncomment the `KEEP_LANGS` line and set its value). Both appear in the [0.4.0 upgrade notes](https://github.com/XenaRathon/DubTitlerr/blob/main/CHANGELOG.md#040---2026-12-15).

---

## Fix a GPU that has no int8 path

**Problem:** transcription stops and the log says "This GPU has no int8 path. Set COMPUTE_TYPE=float16 in Settings and restart." Newer cards (Blackwell, for example) crash in ctranslate2 with a cuBLAS error when `COMPUTE_TYPE` is `int8`, an int8 variant or `auto`.

1. Set `COMPUTE_TYPE` to `float16` in Settings > Transcription, and restart the container.
2. Since 0.4.0 the failing episode keeps no `.dubtitles.fail` marker, and the generate loop stops starting more work for that pass and tries again on the next one. A request you queued goes back in the queue.
3. Markers left by 0.3.0 or earlier stay. Delete them by hand: `find "/media/Anime Library" -name '*.dubtitles.fail' -delete` clears them all. List them first without `-delete` if you are unsure.

`float16` needs more VRAM than `int8`; see [choosing a quantisation](#choose-a-quantisation-for-your-card) for the model sizes.

---

## Connect Sonarr, Radarr and Scryer

**Problem:** you want newly downloaded episodes queued automatically when Sonarr, Radarr or Scryer imports them.

**1. Set the webhook token.** In `compose.yaml` (or in Settings > Connect > Webhook), set `WEBHOOK_TOKEN`:

```yaml
WEBHOOK_TOKEN: your-secret-webhook-token
```

When this variable is unset, webhook routes return 404.

**2. Map remote paths if needed.** If Sonarr, Radarr or Scryer runs with different mount paths, set `REMOTE_PATH_MAPPINGS`:

```yaml
REMOTE_PATH_MAPPINGS: "/data/anime=/media/Anime Library;/downloads=/media/downloads"
```

**3. Add the webhook notification in Sonarr or Radarr.**
Go to **Settings > Connect > Add Notification > Webhook**:

- **URL:** `http://<host>:8842/api/webhook/sonarr` (or `/api/webhook/radarr`)
- **Method:** `POST`
- **Headers:** add `X-Webhook-Token: your-secret-webhook-token` (or append `?token=your-secret-webhook-token` to the URL)
- **Triggers:** enable **On Download** and **On Upgrade**.

Click **Test** in Sonarr or Radarr to confirm the connection.

**4. Add the webhook notification in Scryer.** Point Scryer's webhook plugin at:

`http://<host>:8842/api/webhook/scryer?token=your-secret-webhook-token`

Put the token in the URL: Scryer's plugin cannot send headers. Scryer's `import_complete` event queues a Download, or an Upgrade when `import.upgrade` is true; its `upgrade` event queues an Upgrade. Other Scryer events return 200 and are ignored, with one log line naming the event type and reason. A Scryer test event returns `webhook works, nothing enqueued`.

Unusable payloads on any of the three routes return `200 ignored` with reason `unusable payload`, and failed queue writes return `500` with `queue unavailable`. Both log one line naming only the source and exception class name.

---

## Configure LLM connections

**Problem:** you want to use local or remote LLM backends without restarting the container or editing Compose files.

**1. Open Connections.** In the web UI, go to **Settings > Connections** (`#/settings/connections`).

**2. Add a connection.**

- Enter a name and select a kind (`llama.cpp`, `Ollama`, or `OpenAI-compatible`).
- Set the endpoint URL and model name.
- For OpenAI-compatible providers, enter the API key in the write-only key field. Keys are stored in `secrets.json` (mode 0600) and never returned to the browser.
- Click **Test** to send a probe completion and verify the endpoint.

**3. Assign stages.** Pick which connection runs each stage (Repair, Restore, Verify, Decision, and Acquire). Stages without an assigned connection keep their container environment defaults.

---

## Restart the container from the web UI

**Problem:** you changed a setting marked "Restart required" and want to apply it without terminal access.

**1. Save your changes.** When you save a restart-required setting (such as port, bind address, or webhook paths), DubTitlerr prompts you with two choices:

- **Restart Now:** asks the builder to finish the current episode in flight and exit cleanly. Docker brings the container back up automatically under `restart: unless-stopped`.
- **Restart Later:** keeps running the current process and displays a "Restart pending" banner until the next container restart.

**2. Reconnection.** While the builder restarts, the web UI displays a reconnecting overlay and resumes your session once the new instance answers.

---

## Contribute a glossary or an episode's subtitles

**No public intake is running yet, so there is nowhere to send a contribution.** The buttons stay hidden on a normal install. This section describes what they do once an intake exists.

The Contribute buttons are shown to admins, and only when `CONTRIBUTE_URL` holds the https address of a submission intake (Settings > Connect, then restart). There is no default.

1. Choose **Contribute glossary** on the Glossary page, or **Contribute subtitles** on an open episode in the Review inbox.
2. Read what would be sent: the file it is taken from, every field, and the exact request body. Preparing an episode reads the public subtitle repository on GitHub, which tells GitHub which show you are looking at.
3. Tick the statement and choose **Send**. Keep the link: it shows whether the submission is queued, published or refused. It is also appended to `contributions.jsonl` in the config folder.

Sent: the episode key (show, season, episode), its length, and its spoken lines with their times; or the glossary's shareable terms. A submission with something that looks like a path, an address, an email or a key is refused before anything leaves. If no answer comes back, **Send again** sends the very same bytes.

## Flag a wrong shared-glossary entry

**Problem:** an entry you got from a shared glossary is wrong, and updating the glossary would bring it back.

1. On the Glossary page, choose **Flag** beside the entry. It stops being used here at once, for episodes processed from now on. It moves to **Flagged as wrong** below the list.
2. To use it again, choose **Restore** there. If an update has since removed the entry from your glossary, Restore adds it back.
3. Flagging works on every install and nothing is sent. Reporting a flag needs a submission intake, and no public one is running yet. With `CONTRIBUTE_URL` set, an admin also gets **Send flag**, which shows everything that would be sent and needs the statement ticked.

Sent: the glossary's file name, the list it is in, the entry, and for a hard fix the spelling it writes. Nothing about you. One flag changes nothing in the shared glossary: it is removed after a second report from another network. An entry that is only in your own glossary is answered `not_found`.

The flag is kept in `GLOSSARY_DIR/.flagged/<Show>.json`, so copying a newer shared glossary over your file does not undo it. Keep that folder when you move your glossaries. If the record cannot be read, the show's glossary is not used at all until it is repaired or deleted; the log says `glossary load failed`. Restoring does not take back a flag you already sent.

To correct a flagged hard fix, add the same misheard text with the right replacement. A hard fix that writes a flagged name is a separate entry: flag it too if it is wrong. A flagged name is also taken out of the name list in the transcription prompt; a mention in a prompt you wrote as a sentence stays, so edit that by hand.

## Share your glossaries and verdicts

**Problem:** curated glossaries and reviewed seasons are trapped on one machine.

`GLOSSARY_DIR` and `DECISIONS_DIR` are plain directories of JSON, one file per show, designed
to be committed to git. A `git pull` on the host is what makes them current: the container
reads whatever is in the mount.

```sh
cd ~/dubtitlerr/glossaries && git init && git add . && git commit -m "glossaries"
```

The admin API key is deliberately stored **beside** `DECISIONS_DIR` (at `/config/apikey`), never inside it, so a
credential never rides along with a directory you publish.

Community glossaries live in their own repository with a pull-request path for contributions.

---

## Read or convert the published subtitles

**Problem:** since 0.4.8 the subtitle publisher stores each episode's `.ass` file compressed as `<Episode>.ass.xz` (an episode delivered as a sidecar `.srt` has no `.ass` and publishes the `.srt` alone), so you either need to read one, or you run the publisher and your checkout still holds plain `.ass` files. The `.srt` files stay plain text.

**To read a compressed file** (anyone who downloads from the subtitles repository), unpack it next to itself and use the result in your player or muxing tool:

```sh
xz -dk "Episode.ass.xz"                  # writes Episode.ass and keeps the .xz
xz -dc "Episode.ass.xz" > "Episode.ass"  # or send the unpacked file anywhere
```

A manifest entry for a mux or `.ass` sidecar delivery lists both files under `files`: `files.ass` has the `path`, the `sha256` of the compressed `.ass.xz` and the `uncompressed_sha256` of the unpacked `.ass`; `files.srt` has its `path` and `sha256`. For a sidecar `.srt` delivery `files.ass` is `null` and only `files.srt` is present. `files.srt` is also `null` when the episode's `.dubtitles.conf.json` is unreadable.

**To convert an existing checkout** (only if you run the publish unit; a normal install never does):

1. Update the publisher to 0.4.8 or later first, with the image the publish unit runs (`DUBTITLERR_IMAGE`). Do not run another publish before step 2, or the checkout will mix new `.ass.xz` files with old `.ass` files under an out-of-date README.
2. Run the converter once on the subtitles checkout, mounted the same way the publish unit mounts it:

   ```sh
   docker run --rm --entrypoint python3 \
     -v /path/to/subtitles-checkout:/subs \
     ghcr.io/xenarathon/dubtitlerr:v0.5.8 /app/tools/compress_subtitles.py --repo /subs
   ```

   For every `.ass` it writes a `.ass.xz`, checks that the compressed file unpacks to the original bytes, and only then removes the original. It also updates the manifests and the README (with how to read a compressed file) and prints the largest file against GitHub's 100 MB limit.

3. Look at the last two lines it prints. Exit status `0` with `0 error(s)` means done. Status `1` prints each problem as `error:` or `over GitHub size limit:`; fix it and run the converter again, which is safe to repeat and converts nothing the second time.
4. Let the next scheduled publish commit the converted files, or review `git status` in the checkout first.

---

## Compare speech models (developer tools)

**Problem:** you want to try another speech model on your own episodes before you change `WHISPER_MODEL`. These tools are for people working on DubTitlerr or testing models. A normal install never runs them, and they need their own virtual environment (see `docs/asr-bakeoff/README.md` in the repository).

- **The harness:** `tools/asr_bakeoff.py` runs each model you name over the episodes you give it and writes a metrics report (word error rate against a reference, memory, time). Local models, Cohere Transcribe 2, IBM Granite Speech, an OpenAI-compatible `api:<model>` endpoint, `moss:<model>`, `gemini:<model>`, Fish Transcribe 2 Pro (`fish:<model>`, with `--fish-arm none|glossary`) and CrisperWhisper 2.0 (`nyralabs/CrisperWhisper2.0_*` in its own venv, `--crisper-mode verbatim|intended` default `intended`, weights and outputs non-commercial only) are supported, and `distil-large-v3.5` is the faster-whisper id. Every report records the Python, package, CUDA and GPU versions that produced it (including `crisperwhisper`), so two reports can be checked for a mismatch before you compare them. Speaker and sound-cue tags such as `<|speaker:1|>` and `[swoosh sound]` are stripped from a model's text before it is scored; CrisperWhisper verbatim cut-off tokens such as `th-` are ignored in WER while the raw text stays in the report.
- **Gemini:** put your key in `GEMINI_API_KEY` (or name another variable with `--gemini-key-env`) and run, for example:

  ```sh
  python3 tools/asr_bakeoff.py "$EP1" "$EP2" --models gemini:gemini-3.5-transcribe \
    --gemini-arm timing --out /scratch/gemini/timing.json
  ```

  `--gemini-arm timing` asks for word timestamps and speakers; `--gemini-arm vocab` sends a custom vocabulary built from the show's glossary and needs `--glossaries DIR`. The API refuses both together, so compare them in two runs. **This uploads the episode's dub audio, a commercial recording, to Google.** On the free tier Google may use the audio to improve its products, and people may review it. Run it only on audio you may send, and use a paid project if that is not acceptable. A rerun continues from the chunks already finished.

  `--gemini-max-output-tokens` caps how much text one request may return (default 262144). When Gemini stops a chunk for any reason other than finishing, the response is saved under `failed/` in the cache folder so you can read what it said, the chunk is not cached, and a rerun tries it again.

- **MOSS:** `moss:<model>` talks to a MOSS-Transcribe-Diarize server that you run yourself (SGLang or vLLM). Point `--moss-base` at it (default `http://localhost:8000`); a key is read from the variable `--moss-key-env` names (default `MOSS_API_KEY`), and an empty or unset variable sends none. `--moss-chunk-s` (default 600 seconds) and `--moss-max-new-tokens` (default 65536) tune each request. Speaker ids restart in every chunk, so S01 in one chunk is not S01 in the next.

- **Google Cloud Speech-to-Text:** `gcp:chirp_2` and `gcp:chirp_3` (new in 0.4.8) upload mono 16 kHz FLAC audio of the episode to a Cloud Storage bucket you own and transcribe it with the regional batch API. **This sends the episode's dub audio to Google.** `--gcp-arm glossary` adds the show's glossary as phrase hints (needs `--glossaries DIR`), `--gcp-max-usd` stops a run whose estimated cost goes over the limit (default 10), `--gcp-srt-dir DIR` writes the cards as `.srt` files, and `--cleanup` deletes the uploaded objects afterwards. It needs two extra packages in its own venv and the variables `GOOGLE_APPLICATION_CREDENTIALS`, `GCP_PROJECT_ID` and `GCS_BUCKET`; the steps are in `docs/asr-bakeoff/README.md` in the repository.
- **Long films and memory:** `tools/separate_vocals.py` splits the dub track into overlapping windows, so system RAM follows the window and not the film. `--chunk-min` is the window in minutes (default 10; `0` goes back to one pass) and `--chunk-overlap` the crossfade in seconds (default 5). `--chunk-min` limits system RAM per window; it does not limit GPU memory. If the GPU runs out of memory, lower `--segment` (default 7.8 seconds; `docs/asr-bakeoff/demucs.md` suggests `--segment 4` for a 6 GB card) or use `--device cpu`.
- **Glossary decision models:** `tools/glossary_bakeoff.py` puts the same verify and acquire questions to several decision models (`run --arm <name>`, then `score`), and since 0.4.3 it has a `celeris` arm (key in `CELERIS_API_KEY`), refreshed OpenRouter arms, and `--explain`, which asks Celeris for a one-sentence reason with each answer (it needs its own results file). Since 0.4.4 it also has a `local-decision` arm, configured with `GLOSSARY_BAKEOFF_LOCAL_DECISION_URL` and `GLOSSARY_BAKEOFF_LOCAL_DECISION_MODEL` (optional `LOCAL_DECISION_API_KEY`). `tools/glossary_cc_key.py` builds an answer key for one show from a closed-caption track that you supply by path, and scores each arm against it. The measured comparisons, their caveats and the model choices are on [Choosing a model](Choosing-a-Model.md); one episode is not a general ranking. The plan and arm details are in `docs/glossary-bakeoff/PLAN.md`.
- **Unknown confidence in the bake-off tools:** `tools/model_bakeoff.py` skips unknown segment confidence in its statistics and prints `unknown_conf <n>` when a run has any; `tools/timing_compare.py` puts cards with a missing or `null` `no_speech_prob`/`avg_logprob` into an `unknown` bucket (`kept_in_gap.by_nsp` and `by_lp`); `tools/glossary_asr_bakeoff.py` keeps a real `0.0` word probability, writes unknown confidence as `null`, and records each run's `confidence_source` in its words file; Fish entrants report `confidence_source: none`, and CrisperWhisper carries per-word probabilities as `partial` or reports `none` with the missing fields named. Existing Whisper reports and numbers are unchanged.
- **Results:** [Choosing an ASR model](Choosing-an-ASR-Model.md) has the measured evidence behind today's defaults, including a December 2026 round on one show.

---

## Report a problem or ask for a feature

Open an issue at [github.com/XenaRathon/DubTitlerr/issues](https://github.com/XenaRathon/DubTitlerr/issues) and pick **Bug report** or **Feature request**; each is a short form. A bug report asks for your version or image tag, how you installed, your GPU, `COMPUTE_TYPE` if you changed it, what happened, and your logs (remove paths and keys first). Usage questions go to the docs site, not issues.

For a bug in subtitle quality or repair, include:

1. The **log lines around the failure**.
2. `.dubtitles.repair-summary.json` — it names the model, the rules and the counts.
3. `.dubtitles.crash.json`, if there is one.
4. Whether the show is **anchored or unanchored**, plus the `ffprobe` track listing from the
   first recipe on this page.

Do not include the video.
