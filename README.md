# DubTitlerr

[![Release](https://img.shields.io/github/v/release/XenaRathon/DubTitlerr?sort=semver)](https://github.com/XenaRathon/DubTitlerr/releases/latest)
[![Image](https://img.shields.io/badge/image-ghcr.io%2Fxenarathon%2Fdubtitlerr-blue?logo=docker&logoColor=white)](https://github.com/XenaRathon/DubTitlerr/pkgs/container/dubtitlerr)
[![CI](https://github.com/XenaRathon/DubTitlerr/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/XenaRathon/DubTitlerr/actions/workflows/ci.yml)
[![License: GPL-3.0](https://img.shields.io/github/license/XenaRathon/DubTitlerr)](LICENSE)
![Status: beta](https://img.shields.io/badge/status-beta-orange)

DubTitlerr transcribes English dub audio into subtitles and merges on-screen signs and songs into the same track.

## The problem

The English subtitles shipped with most anime translate the Japanese script, not the English dub, so watching dubbed with them on gives you two scripts at once.
Meanwhile the translated on-screen signs and songs live on a separate track, and most players show only one subtitle track at a time.
DubTitlerr produces one track that carries the dub dialogue with the signs and songs merged in.

![Review inbox: a proposed repair next to the original transcript, with the dub audio one key away](docs/images/review-inbox.png)

<p>
  <img src="docs/images/dashboard.png" alt="Dashboard: pipeline status per episode" width="32%">
  <img src="docs/images/runs.png" alt="Runs: queue a show or season and set the schedule window" width="32%">
  <img src="docs/images/glossary.png" alt="Glossary: per-show name fixes and the show's wiki" width="32%">
</p>

## How it works

```mermaid
flowchart LR
    A[English dub audio] --> B[Transcribe<br/>Whisper]
    B --> C[Reflow<br/>into cards]
    C --> D[Fix names<br/>per-show glossary]
    D --> E[Repair<br/>LLM]
    E --> F[Hallucination<br/>gate]
    F --> G[Merge signs<br/>and songs]
    G --> H[Sidecar file, or mux<br/>+ Plex refresh]
    E -. changed lines .-> R[Review queue<br/>in the web UI]
```

- Transcribe the English dub audio with Whisper (large-v3-turbo by default), then reflow words into clean cards (at most 2 lines, 42 chars, about 17 cps, never shown before spoken).
- Correct names against a per-show glossary (curated hard_fixes plus a guarded fuzzy match, mined from your files and wiki-verified).
- Repair low-confidence and name-suspect lines with an LLM over any OpenAI-compatible endpoint (your own llama.cpp or Ollama with qwen3-4b-instruct by default, or a hosted API), anchored on the embedded fansub dialogue when present.
- Drop hallucinated music, silence, and blocklist lines, collapse runaway repeats, and flag the uncertain for review.
- Merge the on-screen signs and song lyrics into the same subtitle.
- Deliver the result. By default it is saved beside the video as a subtitle file (`.eng.dubtitles.ass`, or `.srt` when there are no signs), and the video is never touched. Set `OUTPUT_MODE=mux` to embed it in the file instead (mp4 episodes are remuxed to mkv) as a default Dubtitles track with the MKV fonts, with a 14-day backup of the original.
- Re-run safely: a version-stamped .dubtitles.done sidecar makes the pipeline idempotent and incremental.

## Features

- Web UI accounts and roles: admins manage settings and keys, users review and submit verdicts.
- Every pipeline setting listed under Settings in nine categories, with the first wave editable in place.
- Connections: named LLM endpoints (llama.cpp, Ollama, OpenAI-compatible) with write-only keys, tested and assigned per stage.
- Run requests for a show, a season or a range of seasons, with a schedule window on the Runs page, a "Now running" status for each loop, and library sweep control.
- A `/healthz` probe for uptime monitors.
- Sonarr, Radarr and Scryer webhooks queue new downloads automatically.
- Review queue with audio previews, word diffs, staged batch saves, and shared-line review (classic page still at /).
- Per-show glossary mined from your files and wiki-verified, with a per-show wiki override.
- Per-episode Plex refresh as each episode finishes.

## Quickstart

```sh
curl -LO https://raw.githubusercontent.com/XenaRathon/DubTitlerr/main/compose.yaml
curl -L -o .env https://raw.githubusercontent.com/XenaRathon/DubTitlerr/main/.env.example
# edit .env: MEDIA_ROOT, ANIME_ROOT, and pin DUBTITLERR_TAG=v0.5.0
docker compose up -d
```

Then open `http://<host>:8842/review/setup` to create the admin account. Finished subtitles appear beside each video as `<video name>.eng.dubtitles.ass` (or `.srt` when there are no signs); your video files are not rewritten unless you set `OUTPUT_MODE=mux`. Repair also needs a model endpoint, either one you run or a hosted API; the full setup, from model server to your first subtitled show, is in [Your first show](https://github.com/XenaRathon/DubTitlerr/wiki/Your-First-Show).

`:latest` follows the project's releases, which land about nightly, so a restart can pull a newer version. To stay on one version, set `DUBTITLERR_TAG=v0.5.0` in `.env` (the variable `compose.yaml` reads; it defaults to `latest`). Moving up from 0.3.0? Read [Upgrading from 0.3.0](#upgrading-from-030) first.

## Requirements

- An NVIDIA GPU with CUDA for transcription; 6 GB is enough for either Whisper model at the default int8.
- Docker with the NVIDIA container runtime (install nvidia-container-toolkit on the host, or transcription falls back to CPU).
- An OpenAI-compatible endpoint for repair: llama.cpp serving qwen3-4b-instruct is the default, or use a hosted API with a key ([Repair with a hosted model](https://github.com/XenaRathon/DubTitlerr/wiki/How-To-Guides#repair-with-a-hosted-model)). A hosted API receives the lines it repairs.
- Everything else (ffmpeg, Python packages) is baked into the image, so there is nothing else to install. The image runs Python 3.10; a source install needs Python 3.11 or newer (until #112).

## Documentation

| Page                                                                                         | What is there                                                             |
| -------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------- |
| [Home](https://github.com/XenaRathon/DubTitlerr/wiki/Home)                                   | Start here: install path, per-episode pipeline, requirements.             |
| [Your first show](https://github.com/XenaRathon/DubTitlerr/wiki/Your-First-Show)             | Full walkthrough: one season from model server to finished subtitle.      |
| [How-to guides](https://github.com/XenaRathon/DubTitlerr/wiki/How-To-Guides)                 | Recipes for one problem each (queue, repair backend, accounts, webhooks). |
| [Reference](https://github.com/XenaRathon/DubTitlerr/wiki/Reference)                         | Every variable, glossary field, sidecar, stage outcome, and route.        |
| [Why it works this way](https://github.com/XenaRathon/DubTitlerr/wiki/Why-It-Works-This-Way) | The reasoning behind the guards, queues, and defaults.                    |
| [Choosing an ASR model](https://github.com/XenaRathon/DubTitlerr/wiki/Choosing-an-ASR-Model) | Measured evidence behind the transcription defaults.                      |
| [Choosing a model](https://github.com/XenaRathon/DubTitlerr/wiki/Choosing-a-Model)           | Measured evidence for picking ASR, repair and decision models.            |
| [Agent guide](docs/AGENT-GUIDE.md)                                                           | Setup, troubleshooting, and contributing in agent-actionable form.        |
| [Contributing](CONTRIBUTING.md)                                                              | Report a bug or feature, find a first task, or make a code change.        |

## Opt-in and experimental setups

### ASR backend

Transcription uses faster-whisper by default (`large-v3-turbo`, or `WHISPER_MODEL`). Set `ASR_BACKEND=audiocpp` (aliases `audio.cpp` and `cohere`) to use the experimental audio.cpp backend for Cohere Transcribe 2 instead. It needs the `audiocpp_cli` binary and a GGUF model: `AUDIOCPP_MODEL` gives the model path (default `MODEL_DIR/cohere-transcribe-2.gguf`), and `AUDIOCPP_CLI_BIN`, `AUDIOCPP_FAMILY`, `AUDIOCPP_BACKEND`, `AUDIOCPP_SAMPLE_RATE`, `AUDIOCPP_CHUNK_BATCH`, `AUDIOCPP_BATCH_SIZE`, `AUDIOCPP_CLI_TIMEOUT` and `AUDIOCPP_EXTRA_ARGS` configure the CLI. `AUDIOCPP_BATCH_SIZE` (default `4`, range 1 to 64) batches that many episodes into one `audiocpp_cli` call and overlaps the next batch's WAV extraction; `1` disables batching (faster-whisper always runs one episode at a time). It is experimental and not the tested default; the model bake-off keeps faster-whisper. Switching the backend or model applies to episodes that still need transcribing (and to cached-words checks), not to episodes with a valid `.dubtitles.done` stamp (the stamp has no model or backend field, as with `WHISPER_MODEL`). To re-transcribe a stamped episode, delete its `.dubtitles.done` stamp and sidecars, as in [Redo an episode from scratch](https://github.com/XenaRathon/DubTitlerr/wiki/How-To-Guides#redo-an-episode-from-scratch); the next sweep re-transcribes it.

### Remote ffmpeg over SSH

If your media lives on an sshfs mount and decoding through the mount is slow, set `FFMPEG_SSH=1` to run `ffmpeg` on the file's own host and stream only the audio or subtitle result back over SSH. It is off by default (unset, `0`, `false`, `no` or `off`) and does not auto-detect sshfs mounts. Map local paths to the remote host with `FFMPEG_SSH_MAP` (`local=host:remote` entries), `FFMPEG_SSH_HOST` with `FFMPEG_SSH_LOCAL_PREFIX`/`FFMPEG_SSH_REMOTE_PREFIX`, or `/proc/mounts` sshfs entries; the longest matching prefix wins. `FFMPEG_SSH_CONNECT_TIMEOUT` sets ssh's `ConnectTimeout` (default 15 seconds). `ffmpeg` must be installed on the remote host, and you must trust that host; host-key checking and keys are left to your own ssh config. This path is not part of the Docker image's tested setup. SSH use and any fallback to local ffmpeg are logged.

## Upgrading from 0.3.0

0.4.0 saves subtitles beside the video by default instead of muxing them in. **If your library relies on muxed subtitles, set `OUTPUT_MODE=mux` before you upgrade:** add `OUTPUT_MODE: mux` to the `environment:` block of your `compose.yaml` (in the 0.4.0 `compose.yaml`, uncomment the `OUTPUT_MODE` line and change its value to `mux`), or pass `-e OUTPUT_MODE=mux` to `docker run`, then pull and restart. A muxed library also re-muxes every video once, keeps a backup of each original for 14 days (about twice the disk for those files), and no longer keeps Dutch tracks by default. That re-mux strips Dutch from every muxed video, so if you want those tracks, add `KEEP_LANGS: eng,en,dut,nld,nl,und,` to the same block first (in the 0.4.0 `compose.yaml`, uncomment the `KEEP_LANGS` line and set its value). Read the [0.4.0 upgrade notes](CHANGELOG.md#040---2026-12-15) first.

## What's new in 0.5.0

0.5.0 adds Gemini as an optional hosted speech service. Nothing changes unless you turn it on: the default is still local faster-whisper, and `TRANSCRIBE_VERSION` (4) and `TEXT_VERSION` (12) stay the same, so existing subtitles and stamps stay valid. If you run the subtitle publisher and are coming from 0.4.7 or earlier, also read the first item of the [0.4.8 notes](CHANGELOG.md#048---2026-12-24).

- **Gemini speech recognition, opt-in.** In Settings > Transcription set **ASR backend** to `gemini`, give it a key in `GEMINI_API_KEY` (or name another variable with `ASR_API_KEY_ENV`) and a short speech clip in `ASR_PROVIDER_TEST_CLIP`. **Your episode audio is sent to Google**, at about $0.07 per 22-minute episode at the paid-tier list price. The service must return word timestamps for the clip before any episode is sent. Steps: [Use Gemini as the speech model](https://github.com/XenaRathon/DubTitlerr/wiki/How-To-Guides#use-gemini-as-the-speech-model).
- **A monthly spending limit.** `ASR_MONTHLY_LIMIT_USD` defaults to $5.00 and `0` turns it off. Each hosted request reserves its estimated cost before it is sent, and a request that would take the month over the limit is refused, as is a service whose price is unknown while the limit is on. With `ASR_FALLBACK_TO_LOCAL` off, hitting the limit stops the sweep; with it on, the rest goes to local faster-whisper.
- **You choose what happens when the hosted service fails.** By default the episode gets no subtitle, is tried again on the next sweep and shows its reason in a new Reason column on the Status dashboard; a reply with no word timestamps stops the show instead. `ASR_FALLBACK_TO_LOCAL=1` transcribes it with local faster-whisper instead; that is logged and recorded with the episode. After three failures that may have been billed, an episode is paused instead of billed again on every sweep; the dashboard names the `.dubtitles.crash.json` to delete to retry, and a changed video or speech setting starts the count over.
- **Switching backend does not redo episodes you already have.** A finished episode keeps its `.dubtitles.done` stamp, and the stamp does not record which backend made it. To redo one, delete its `.dubtitles.done` and both `.eng.dubtitles.ass` and `.eng.dubtitles.srt` if present; with `SKIP_IF_SRT` at its default of `1`, either leftover file makes the sweep skip it.
- **Review: Remove line.** A new verdict, with an optional reason (lyrics, unintelligible, not speech) and a note, drops one line from one episode's rebuilt subtitles. It matches the exact line, never the same text elsewhere. **It has no undo in the review page yet**, so remove only lines you are sure about. A save refused for an invalid removal reason, a missing line time or a stale entry now says why next to **Save**, as 0.4.8 did for a blank correction.
- **Smaller fixes.** Gemini refuses a reply that hides spoken words in brackets (only a short list of sounds such as music, laughter, screams or gunshots may be skipped), a runaway reply can no longer run up the bill, and a last audio piece of up to 300 seconds is folded into the one before it when the two together fit Gemini's 15-minute request limit, so an ending song is usually not sent alone. Published episodes are listed as partially reviewed when any line has been judged, never as fully reviewed. The subtitle publisher now reaches episodes delivered as sidecars (a sidecar `.srt` is published as the `.srt` alone, with `files.ass` null in the manifest) and skips subtitles downloaded from elsewhere. The subtitle publisher never commits a temp file left by a killed export.
- **Groundwork.** `state_store.py`, a SQLite store for episode state, is in the code, but nothing uses it yet.
- **Known issues.** Gemini may log "the tail may be missing" for an episode's last chunk; it often fires on ending songs and other non-dialogue audio, so treat it as a prompt to look, not a fault, and the episode still completes. Review **Apply** writes the corrected subtitle but does not queue the video rebuild, although the page says it does ([#261](https://github.com/XenaRathon/DubTitlerr/issues/261)).

The full list is in the [changelog](CHANGELOG.md#050---2026-12-25).

## Status

Beta: validated end to end on One Pace, Sword Art Online and Digimon. Version stamps may be invalidated without notice during the beta, so pin your image tag (for example `ghcr.io/xenarathon/dubtitlerr:v0.5.0`) instead of `:latest`.

## Roadmap

Planned work lives with the wiki: see the [roadmap](https://github.com/XenaRathon/DubTitlerr/wiki/Home#roadmap). Next up is sharing, so nobody has to build every glossary and subtitle alone. Today, [DubTitlerr-glossaries](https://github.com/XenaRathon/DubTitlerr-glossaries) holds shared glossaries for 20 shows (CC0); you add them by hand, either by mounting a clone as `GLOSSARY_DIR` (`git pull` updates it) or by copying a show's file into your own glossary folder (a file with the same name replaces yours, so keep a copy). Downloading and uploading from inside the app is planned, with a download-first community as the 1.0 goal; it is not available now: 0.4.7 adds the check-and-merge code it will use, which the app does not call yet. After that: a state database (the storage module is in 0.5.0, but nothing uses it yet).

## Reporting problems

Open an issue and pick a form: [bug report or feature request](https://github.com/XenaRathon/DubTitlerr/issues/new/choose). Usage questions go to the docs site, https://dubtitlerr.com.

## License

GPL-3.0; see [LICENSE](LICENSE).

## A note on how this was built

This is 100% vibe-coded slop. I wrote it with Claude driving. But I didn't just say "make the thing with no mistakes." The whole project has specs, epics and stories, adversarial reviews (had other models try to break it), and real test coverage. I've been project managing it like an actual engineering effort, not a prompt-and-pray. I'm sharing it because it fills a gap I couldn't find a solution for, and I thought it might be a useful accessibility tool for people who want dub-matched subtitles without waiting for an official SDH release. This isn't meant to replace human-transcribed SDH subtitle tracks. Those are always going to be better. It's for when they don't exist.
