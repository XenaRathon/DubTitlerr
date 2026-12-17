# DubTitlerr

**Dubtitles for anime: subtitles that say what the English dub actually says.**

Most anime already ships an English subtitle track, but it is a translation of the _Japanese_
audio — different wording, sometimes different meaning. Watching a dub with it on gives you
two scripts at once. DubTitlerr transcribes the dub audio itself, corrects the proper nouns,
and writes the result beside the video as a sidecar subtitle file your player picks up (embedding it in the file as a subtitle track is opt-in with `OUTPUT_MODE=mux`).

It runs as one container, per episode, incrementally.

> **This is a beta.** It is validated end to end on One Pace, Sword Art Online and Digimon. Other shows
> work and are also where the bugs are found. Version stamps may be invalidated without
> notice: pin your image tag.
> If you have pulled a newer image but are not ready to re-transcribe, stop the container until you are.

---

## Start here

| I want to…                                  | Go to                                                                                     |
| ------------------------------------------- | ----------------------------------------------------------------------------------------- |
| Get it running on one show, start to finish | **[Your first show](Your-First-Show.md)**                                                 |
| Solve one specific problem                  | **[How-to guides](How-To-Guides.md)**                                                     |
| Look up a variable, a filename, a schema    | **[Reference](Reference.md)**                                                             |
| Understand why it behaves the way it does   | **[Why it works this way](Why-It-Works-This-Way.md)**                                     |
| Pick a transcription model for your GPU     | **[Choosing an ASR model](Choosing-an-ASR-Model.md)**                                     |
| Pick a model: speech, repair or decisions   | **[Choosing a model](Choosing-a-Model.md)**                                               |
| Point an AI agent at the project            | **[Agent guide](https://github.com/xenarathon/DubTitlerr/blob/main/docs/AGENT-GUIDE.md)** |

---

## What it does, per episode

1. **Transcribe** the English dub audio with Whisper, then reflow it into readable cards —
   sentence-split, at most two lines, timed to the spoken onset.
2. **Correct names** against a per-show glossary that is mined from your own files and
   checked against the show's wiki.
3. **Repair** the low-confidence and name-suspect lines with a small language model, local or a hosted API,
   anchored on the existing subtitle track where you have one.
4. **Gate** the result — drop hallucinated music and silence lines, collapse runaway
   repetition, and flag what it is unsure about for you to read.
5. **Merge** the on-screen signs and song lyrics back in.
6. **Deliver** the finished track. By default it is saved beside the video as
   `<video name>.eng.dubtitles.ass` (or `.srt`), and the video is never touched. If you set
   `OUTPUT_MODE=mux`, it is written into the file as the default `Dubtitles` track with the
   original fonts instead, so signs render in their real typeface, and the original video is
   kept as a backup for 14 days.

Then it stops and waits for you. The lines it was unsure about are queued at
**http://localhost:8842**, and a verdict you give there applies to that line everywhere in
the show.

---

## What it does not do

- It does not translate. It transcribes English audio.
- It does not proofread. The review queue holds the lines the pipeline **doubted** — the ones
  it was confident about were never shown to anyone, and some are wrong.
- It does not redeliver an episode because you saved a verdict. That is a separate button, on
  purpose.
- It does not rewrite your videos unless you set `OUTPUT_MODE=mux`.

---

## Requirements

- An NVIDIA card with CUDA for transcription. 6 GB works; see
  [choosing a quantisation](How-To-Guides.md#choose-a-quantisation-for-your-card).
- Docker with the NVIDIA container runtime.
- An OpenAI-compatible endpoint for repair: a small GGUF model you serve yourself, or a hosted
  API with a key (see [Repair with a hosted model](How-To-Guides.md#repair-with-a-hosted-model)).
- A library with English dub audio, laid out as `Show Name (Year)/Season 01/…S01E01…`.

**Image:** `ghcr.io/xenarathon/dubtitlerr`. Pin a release tag such as `v0.4.3` rather than
`:latest`; [Your first show](Your-First-Show.md) shows where. Upgrading from 0.3.0? Read the
[0.4.0 upgrade notes](https://github.com/XenaRathon/DubTitlerr/blob/main/CHANGELOG.md#040---2026-12-15) first:
the default output changed from muxing to a sidecar file.

---

## What's new in 0.4.3

0.4.3 needs no upgrade steps, and the default speech model is unchanged: faster-whisper `large-v3-turbo` at int8, beam 7.

- **Experimental audio.cpp backend.** `ASR_BACKEND=audiocpp` transcribes with Cohere Transcribe 2 instead. It is opt-in and experimental, and you supply the `audiocpp_cli` binary and model. See the [Reference](Reference.md#transcription) settings.
- **Remote ffmpeg over SSH.** `FFMPEG_SSH=1` runs `ffmpeg` on the machine that holds your files, for libraries on a slow sshfs mount.
- **Developer tools.** The Gemini loop that 0.4.2 listed as a known issue is now detected and retried in the speech bake-off. The glossary bake-off gained a Celeris arm, refreshed OpenRouter arms and an answer-key tool. See [Compare speech models (developer tools)](How-To-Guides.md#compare-speech-models-developer-tools).

The [changelog](https://github.com/XenaRathon/DubTitlerr/blob/main/CHANGELOG.md#043---2026-12-17) has the full list.

---

## Roadmap

- **Arr API and poster library view** - connect directly to Sonarr and Radarr APIs to present a poster grid with status bars, replacing filesystem walks and letting you set a show's wiki URL before its glossary exists. Scryer compatibility is planned beside it; today only the Sonarr and Radarr webhooks exist.
- **A state database, after 0.4.0** - progress and delivery state live in sidecar files and stamps beside each video. A database would answer "what is done" without walking the library.
- **Run a show again from the Runs page** - a show that already ran is skipped. Queueing it again
  will ask whether you want to run it again or cancel, so you don't redo one by mistake. Run again
  redoes only that show and season. This helps after a new version changes the output.
- **Remove a queued request** - queued requests can be added but not withdrawn yet. The Runs page
  should let you remove one before it starts.
- **Wiki scope for more shows** - the scoped wiki lookup is built and tested live against Naruto,
  Pokémon and two one-season shows. What is left is trying it on each show's real library and
  writing the `wiki_scope` block for the shows people actually run.
- **Reference lines from a published subtitle file** - repair anchors on the English subtitle track
  embedded in the video. Dub re-cuts made from another release carry none, so repair works from the
  glossary alone. The idea is to match each dub line, by its words, to a published English subtitle
  file for the same scene, allowing the timing offset to change partway through an episode. A
  first blind test on three episodes of one arc preferred the referenced output over the
  glossary-only output on 34 of 65 contested lines, against 7 the other way. It needs a wider test
  and a spot-check before it is built.
- **Download-first community, 1.0** - 1.0 is the point where you can download a community glossary
  and finished subtitles instead of building everything yourself. The glossary repository
  below is the first piece, and community glossary sync is tracked in
  [#81](https://github.com/XenaRathon/DubTitlerr/issues/81).
- **The repair and decision backend as a setting, with no bundled model** - choose the endpoint and
  model yourself in Settings, and the image ships none (#112).
- **Porting from the SaxxyToo fork** - bring over more of the fork's changes (#117). Sidecar output
  and its safety fixes are in 0.4.0; the publish gate and possessive name fixes are in 0.4.1. The glossary audit (`glossary_audit.py`) is in 0.4.2.
- **Community glossary repo** - [XenaRathon/DubTitlerr-glossaries](https://github.com/XenaRathon/DubTitlerr-glossaries)
  is the shared repository of per-show glossaries. Planned for v1.0.0 or a later 1.x release:
  downloading glossaries from it and uploading yours back, from inside the app. Downloads will
  never overwrite your own fixes or a wiki you set. Today it is a `git clone` into your
  `GLOSSARY_DIR` and a `git pull` to update, which `decisions.py` already documents as the
  intended flow.

  **This repository's `glossaries/` directory is a snapshot**, used by the tests and by the
  examples in these docs. The pipeline reads whatever is mounted at `GLOSSARY_DIR` and never
  the copy in its own source tree, so the shared repository is the one to install.

---

## Related repositories

- **Glossaries** — community per-show name dictionaries, pulled into `GLOSSARY_DIR`.
- **Subtitles** — finished dubtitle files published straight from the pipeline:
  unreviewed machine output (see that repository's README).
