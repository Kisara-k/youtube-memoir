# youtube-memoir

YouTube Memoir combines Google Takeout YouTube history exports from several accounts (HTML or JSON)
into one local archive: per-video watch counts, first and last watches, trends over time, search
insights, and an optional archive of video and channel details and images that keeps earlier versions
when they change. Everything runs and stays on your PC.

## Quick start

Prerequisites: Windows, Python 3.13 with [uv](https://docs.astral.sh/uv/) 0.13 or newer, Node.js 20.19
or newer.

From the repository root:

```powershell
uv sync
npm --prefix frontend ci
npm --prefix frontend run build
uv run youtube-memoir serve
```

Then open <http://127.0.0.1:8765> and add your Takeout archives on the Imports page (drop the zip
files, or give the path to a zip or an extracted folder). Data is kept in
`%LOCALAPPDATA%\YouTube Memoir`; `uv run youtube-memoir --library <folder> serve` uses another
folder.

Video and channel details need your own YouTube Data API key; history and insights work without it.
Run `uv run youtube-memoir api-key set` (or put `YOUTUBE_DATA_API_V3_KEY=<key>` in a `.env` file in
the repository root), then use Test key on the Settings page. Downloads only start when you start
them on the Downloads page.

## Documentation

Start at [docs/README.md](docs/README.md): specification, architecture, plan and current status,
development history. Development commands (lint, tests, verify) are in [AGENTS.md](AGENTS.md).
