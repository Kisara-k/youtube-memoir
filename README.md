# youtube-memoir

YouTube Memoir combines Google Takeout YouTube history exports from several accounts (HTML or JSON)
into one local archive: per-video watch counts, first and last watches, trends over time, search
insights, and an optional archive of video and channel details and images that keeps earlier versions
when they change.

Status: early (milestone M1).

## Quick start

Prerequisites: Windows, Python 3.13 with [uv](https://docs.astral.sh/uv/) 0.13 or newer, Node.js 20.19
or newer. Install, run and test commands are kept in one place: the Commands list in
[AGENTS.md](AGENTS.md).

Data lives in a library folder, by default `%LOCALAPPDATA%\YouTube Memoir`. Video and channel details
need your own YouTube Data API key (Settings page); everything else works without it.

## Documentation

Start at [docs/README.md](docs/README.md): specification, architecture, plan, current state and
development history.
