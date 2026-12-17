# DubTitlerr (fixture)

DubTitlerr transcribes English dub audio into subtitles and merges on-screen signs and songs into the same track.

## Quickstart

```sh
curl -LO https://raw.githubusercontent.com/XenaRathon/DubTitlerr/main/compose.yaml
curl -L -o .env https://raw.githubusercontent.com/XenaRathon/DubTitlerr/main/.env.example
# edit .env: MEDIA_ROOT, ANIME_ROOT, and pin DUBTITLERR_TAG=v0.4.3
docker compose up -d
```

By default the finished subtitle is saved beside the video as a subtitle file, and the video files are not rewritten. Requirements: an NVIDIA GPU, an OpenAI-compatible repair endpoint, and pin the image tag.

## Opt-in and experimental setups

### ASR backend

Transcription uses faster-whisper by default. Set `ASR_BACKEND=audiocpp` to use the experimental audio.cpp backend for Cohere Transcribe 2 instead. It is experimental and not the tested default.

### Remote ffmpeg over SSH

Set `FFMPEG_SSH=1` to run ffmpeg on the media host. It is off by default.

## Upgrading from 0.3.0

If your library relies on muxed subtitles, set `OUTPUT_MODE=mux` before you upgrade.

## What's new in 0.4.3

The fixture release.
