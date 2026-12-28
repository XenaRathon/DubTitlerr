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

**Image:** `ghcr.io/xenarathon/dubtitlerr`. `:latest` follows the project's
releases, which land about nightly, so a restart can pull a newer version. To stay on one version, pin a
release tag such as `v0.5.3` with `DUBTITLERR_TAG` in `.env`; [Your first show](Your-First-Show.md)
shows where. Upgrading from 0.3.0? Read the
[0.4.0 upgrade notes](https://github.com/XenaRathon/DubTitlerr/blob/main/CHANGELOG.md#040---2026-12-15) first:
the default output changed from muxing to a sidecar file.

---

## What's new in 0.5.3

0.5.3 is a patch release. `TRANSCRIBE_VERSION` (4) and `TEXT_VERSION` (12) are unchanged, so existing subtitles and stamps stay valid. Coming from an older version? Read the [0.5.2](https://github.com/XenaRathon/DubTitlerr/blob/main/CHANGELOG.md#052---2026-12-27), [0.5.1](https://github.com/XenaRathon/DubTitlerr/blob/main/CHANGELOG.md#051---2026-12-26) and [0.5.0](https://github.com/XenaRathon/DubTitlerr/blob/main/CHANGELOG.md#050---2026-12-25) notes too.

- **Make a deleted subtitle again.** If you delete a subtitle saved beside a video, it stays deleted until you press **Make subtitle again** on the episode's review page. No transcription or model call is needed ([#280](https://github.com/XenaRathon/DubTitlerr/issues/280)).
- **Undo a removed line.** The episode's review page lists removed lines. Press **Restore line**, then **Apply saved decisions**, to put one back ([#251](https://github.com/XenaRathon/DubTitlerr/issues/251)).
- **Switch off verify or repair.** Two admin toggles in Settings. With repair off, episodes wait and nothing is delivered until you turn it back on ([#44](https://github.com/XenaRathon/DubTitlerr/issues/44)).
- **Closer to the fansub look.** When the fansub font is reused, its bold, italic and size come with it. In mux mode the font is also found by its family name. Sidecar mode still keeps only fonts every player has ([#40](https://github.com/XenaRathon/DubTitlerr/issues/40)).
- **Generated files can live in their own folder tree.** `OUTPUT_ROOT` no longer has to be part of the same pooled filesystem as your media ([#107](https://github.com/XenaRathon/DubTitlerr/issues/107)). Read the [upgrade notes](https://github.com/XenaRathon/DubTitlerr/blob/main/CHANGELOG.md#053---2026-12-28) first if you use a separate tree.
- **Better glossary suggestions.** Names that are one word of a longer wiki page title or alias are now offered ([#166](https://github.com/XenaRathon/DubTitlerr/issues/166), [#167](https://github.com/XenaRathon/DubTitlerr/issues/167)).

The [0.5.3 changelog](https://github.com/XenaRathon/DubTitlerr/blob/main/CHANGELOG.md#053---2026-12-28) has the full list.

## Roadmap

- **Community sharing, first** - [XenaRathon/DubTitlerr-glossaries](https://github.com/XenaRathon/DubTitlerr-glossaries)
  is the shared repository of per-show glossaries (CC0): 20 shows today. You add them by hand, either
  by mounting a clone as `GLOSSARY_DIR` (`git pull` updates it, as `decisions.py` documents) or by copying
  a show's file into your own glossary folder (a file with the same name replaces yours, so keep a copy).
  Planned: downloading glossaries from it and uploading yours back, from inside the app, never
  overwriting your own fixes or a wiki you set; subtitle sharing follows. 0.4.7 adds the check-and-merge
  code that download will use, but the app does not call it yet, so in-app download is not available.
  Community glossary sync is tracked in [#81](https://github.com/XenaRathon/DubTitlerr/issues/81).

  **This repository's `glossaries/` directory is a snapshot**, used by the tests and by the
  examples in these docs. The pipeline reads whatever is mounted at `GLOSSARY_DIR` and never
  the copy in its own source tree, so the shared repository is the one to install.

- **A state database** - progress and delivery state live in sidecar files and stamps beside each video. A database would answer "what is done" without walking the library. The storage module and `state_store.py` commands to import and export the existing files are there, but the pipeline does not use the database yet.
- **Download-first community, 1.0** - 1.0 is the point where you can download a community glossary
  and finished subtitles instead of building everything yourself. The glossary repository
  above is the first piece.
- **Arr API and poster library view** - connect directly to Sonarr and Radarr APIs to present a poster grid with status bars, replacing filesystem walks and letting you set a show's wiki URL before its glossary exists.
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
- **The repair and decision backend as a setting, with no bundled model** - choose the endpoint and
  model yourself in Settings, and the image ships none (#112).
- **Porting from the SaxxyToo fork** - bring over more of the fork's changes (#117). Sidecar output
  and its safety fixes are in 0.4.0; the publish gate and possessive name fixes are in 0.4.1. The glossary audit (`glossary_audit.py`) is in 0.4.2.

---

## Related repositories

- **Glossaries** — community per-show name dictionaries, pulled into `GLOSSARY_DIR`.
- **Subtitles** — finished dubtitle files published straight from the pipeline:
  unreviewed or partially reviewed machine output (see that repository's README). Since 0.4.8 each `.ass` is stored
  compressed as `.ass.xz`; the `.srt` stays plain text.
