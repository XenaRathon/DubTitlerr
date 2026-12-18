---
title: Getting started
---

## Quickstart

```sh
curl -LO https://raw.githubusercontent.com/XenaRathon/DubTitlerr/main/compose.yaml
curl -L -o .env https://raw.githubusercontent.com/XenaRathon/DubTitlerr/main/.env.example
# edit .env: MEDIA_ROOT, ANIME_ROOT, and pin DUBTITLERR_TAG=v0.4.3
docker compose up -d
```

By default the finished subtitle is saved beside the video, and your video files are not rewritten. You need an NVIDIA GPU, an OpenAI-compatible repair endpoint, and to pin the image tag.

:::caution[Upgrading from 0.3.0 with a muxed library]
If your library relies on muxed subtitles, set `OUTPUT_MODE=mux` before you upgrade.
:::
